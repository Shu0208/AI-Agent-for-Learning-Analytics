"""Read-only teacher assistant. LLM proposes a tool and teaching advice, not grades."""
import json
import re
from urllib import request
from classroom import diagnosis, MODEL, URL, STATUS, group, summary, jobs_for, load, text, save, uid, stamp

TOOLS=['overview','common','assistance','review','student','case','confirmed','outside']
NAMES=dict(zip(TOOLS,["班級概況","常錯測試","學習協助","待複核","個別作業","測試案例","已確認成績","範圍外"]))

TOOLS.extend(["compare","lesson"])
NAMES.update(compare="逐份比較",lesson="課堂練習")

def ask_model(system,data,schema):
    payload=dict(model=MODEL,stream=False,format={"type":"object","properties":schema,
        "required":list(schema),"additionalProperties":False},
        options={"temperature":0,"seed":42,"num_ctx":4096,"num_predict":280},
        messages=[{"role":"system","content":system},
                  {"role":"user","content":json.dumps(data,ensure_ascii=False)}])
    req=request.Request(URL.rstrip('/')+'/api/chat',data=json.dumps(payload).encode(),
                        headers={"Content-Type":"application/json"})
    with request.urlopen(req,timeout=75) as resp:
        obj=json.loads(json.load(resp)['message']['content'])
    if not isinstance(obj,dict) or not all(isinstance(obj.get(k),str) for k in schema):
        raise ValueError("Invalid response")
    return obj

def choose(q,previous):
    recent=[{"question":m["question"],"tool":m["tool"],"target":m["target"]} for m in previous[-4:]]
    prompt="""你是 Python 課程查詢助理。依本輪問題的意思選一個唯讀工具。歷史只用於釐清代詞。
overview：班級概況、通過率、平均功能分。common：最常錯的測試。assistance：需要學習協助的名單。
review：教師需複核的作業。confirmed：正式確認的成績。student：以學生代碼查個別作業、錯誤、引導或追問。
case：查 T 開頭的測試。compare：比較上一輪同一測試的不同輸出。lesson：備課或設計練習。outside：無關話題或要求改分。
如「哪幾份值得優先關心」用 assistance，「這批交得怎樣」用 overview，「S12 怎麼改」用 student。"""
    return ask_model(prompt,dict(history=recent,current_question=q),
                     {"tool":{"type":"string","enum":TOOLS}})

def resolve(q,rows,previous,plan):
    lookup={r["name"].casefold():r["name"] for r in rows}
    last=previous[-1] if previous else {}
    # Explicit IDs and unambiguous requests override an invalid small-model choice.
    if re.search('天氣|股票|新聞|改成.*分|加.*分數|更改成績',q):
        return 'outside',''
    student=next((name for name in lookup.values() if re.search(
        r'(?<![a-zA-Z0-9_-])'+re.escape(name)+r'(?![a-zA-Z0-9_-])',q,re.I)),None)
    test=re.search(r'(?<![a-zA-Z0-9])T\d{2}(?!\d)',q,re.I)
    if student:
        return "student",student
    if test:
        return "case",test[0].upper()
    if last.get("tool") in ("common","case") and re.search("一樣|相同|逐一|分別|各自|差異|比較|哪些人|哪幾位",q):
        return "compare",last.get("target","")
    if re.search(r'(?i)S\d{2,}',q):
        return "student",re.search(r'(?i)S\d{2,}',q)[0].upper()
    for pattern,key in [('備課|課堂練習|教學活動|設計練習','lesson'),('待確認|複核|覆核|待評|暫定|補評','review'),('已確認|正式成績','confirmed'),
                        ('最常|最多|常錯|常見|普遍','common'),('協助|哪些人|需要幫忙|輔導|關心','assistance'),
                        ('平均|班級概況|班上|全班|整體|幾份|通過率','overview')]:
        if re.search(pattern,q):
            return key,''
    if last.get("tool") in ("student","case") and re.search('他|她|這|該|怎麼|那|為什麼|原因|建議|如果|回饋|重測',q):
        return last['tool'],last['target']
    key=plan.get("tool","outside")
    if key=="compare" and last.get("tool") not in ("common","case"):
        return "outside",""
    if key in ("case","student","compare") and last.get("tool")==key:
        return key,last['target']
    return (key if key in TOOLS else 'outside'),''

def facts(task,rows,key,target):
    s=summary(rows)
    join=lambda seq:'、'.join(seq) or '無'
    if key=="outside":
        return '我只能查詢本次作業的測試、成績與學習情況。要調整分數，請使用教師覆核。',[],False
    if not rows:
        return "這份作業還沒有學生程式，請先匯入。",[],False
    if key=="student":
        row=next((r for r in rows if r['name']==target),None)
        if not row:
            return '查無這個代碼，請輸入清單內完整的作業代碼。',[],False
        if not row.get("valid"):
            return target+" 的正式測試尚未完整，請查看批改狀態。",[target],False
        report=load("report",row["id"])
        note=f'{target} 通過 {row["passes"]}/10，功能分 {row["points"]}/{task["per_case"]*10}。{STATUS[row["status"]]}'+(f' {row["total"]}/100。' if row.get("total") is not None else '，目前沒有總分。')
        if row.get('history'):
            note+='\n教師回饋：'+row["history"][-1]["comment"][:260]
        if row['failed']:
            t=next(t for t in report["test_results"] if t["case_id"]==row['failed'][0])
            actual=t.get('actual_stdout',t.get('detail',t['status']))
            note+=f'\n未通過 {join(row["failed"])}。以 {t["case_id"]} 為例，輸入 {t["stdin"][:90]!r}，預期 {t["expected_stdout"][:90]!r}，實際 {actual[-140:]!r}。'
            note+="\n"+diagnosis(task,report)
        return note,[target],True
    if key=="compare":
        if target not in s["counts"]:
            target=max(s["counts"],key=lambda k:len(s["counts"][k]),default="")
        if not target:
            return "這次沒有可比較的失敗紀錄。",[],False
        names=s["counts"][target]
        evidence=[]
        for r in rows:
            if r["name"] in names[:10]:
                trials=load("report",r["id"])["test_results"]
                t=next(t for t in trials if t["case_id"]==target)
                item=t.get("actual_stdout",t["status"]).strip()
                evidence.append(r["name"]+" → "+repr(item[:100]))
        return target+" 預期 "+repr(t["expected_stdout"].strip()[:100])+"。以下列出前十份以內的實際結果，請逐欄核對。\n"+"\n".join(evidence),names[:10],False
    if key=="case":
        t=next((t for t in task['official'] if t['case_id']==target),None)
        if not t:
            return "請指定一個正式案例代碼，例如 T03。",[],False
        names=s['counts'].get(target,[])
        return f'{target} 輸入 {t["stdin"][:180]!r}，預期 {t["expected_stdout"][:180]!r}。{s["valid"]} 份完整測試中有 {len(names)} 份未通過。名單為 {join(names)}。',names,True
    if key=='review':
        return f'待核對或處理共 {len(s["waiting"])} 份。{join(s["waiting"])}。',s['waiting'],True
    if key=='assistance':
        names=s['help']
        reason=[r['name']+'（'+join(r['failed'])+'）' for r in rows if r.get("help")]
        return f'建議先關心 {len(names)} 份作業，條件為至少三案失敗或執行中斷。\n{join(reason)}。',names,True
    if key=='confirmed':
        vals=[r for r in rows if r.get("status")=="confirmed"]
        return f'已確認 {len(vals)} 份，平均總分 {s["mean_final"] if vals else "尚無資料"}。'+join([r['name']+' '+str(r['total']) for r in vals]),[r['name'] for r in vals],bool(vals)
    if not s['valid']:
        return '目前沒有完整的正式測試。',[],False
    if key=='lesson':
        counts=s['counts']
        if not counts:
            return "目前沒有失敗案例。請學生另寫一個有效的邊界輸入，先預測輸出再執行。",[],True
        chosen=max(sorted(counts),key=lambda k:len(counts[k]))
        case=next(t for t in task["official"] if t["case_id"]==chosen)
        return (f'可以從 {chosen} 開始，這一案有 {len(counts[chosen])} 份未通過。'
                f'\n先給全班輸入 {case["stdin"][:100]!r}，請大家寫下預測，再公布預期輸出 {case["expected_stdout"][:100]!r}。'
                '接著一次只改動一個輸入條件，讓學生說明哪個輸出會跟著改變。'),counts[chosen],True
    if key=='common':
        count=max((len(v) for v in s["counts"].values()),default=0)
        if not count:
            return "完整測試中沒有失敗案例。",[],True
        winners={k:v for k,v in s['counts'].items() if len(v)==count}
        return '最多人未通過的是 '+join([k+'（'+join(v)+'）' for k,v in winners.items()])+f'，每案各 {count}/{s["valid"]} 份。相同失敗案例可能有不同原因。',sorted(set(sum(winners.values(),[]))),True
    passed=sum(r.get('passes')==10 for r in rows)
    return f'共有 {s["count"]} 份作業，完整測試 {s["valid"]} 份，平均功能分 {s["mean"]}/{10*task["per_case"]}。十案全過 {passed} 份（{passed/s["valid"]:.1%}），已確認 {s["confirmed"]} 份。',[],True

def chat(task,question,thread):
    q=text(question,350)
    previous=group('chat',task['id'])
    previous=[m for m in previous if m["thread"]==thread]
    rows=jobs_for(task['id'])
    calls=1
    model_ok=True
    try:
        plan=choose(q,previous)
    except (OSError,ValueError,KeyError,TypeError):
        plan={}
        model_ok=False
    key,target=resolve(q,rows,previous,plan)
    answer,names,advise=facts(task,rows,key,target)
    hint=""
    if advise and model_ok and key in ("student","lesson","case","common"):
        calls+=1
        context=dict(question=q,assignment=task["title"])
        if key=="student" and names:
            student=next(r for r in rows if r["name"]==names[0])
            context["focus"]=diagnosis(task,load("report",student["id"]))
        elif key=="common":
            context["focus"]="許多作業在同一個測試失敗，請引導比較不同的實際輸出，不要預設原因相同。"
        else:
            context["focus"]=answer[:300].split("名單為")[0]
        try:
            prompt="你是程式設計老師。只依 focus 的觀察寫一句讓學生推理的繁體中文提問，最後要有問號。不可以虛構學生表現、成績或數字，不提供解答或程式碼。"
            if "及格人數" in context["focus"]:
                prompt+="引導學生思考等於及格門檻時的判斷結果。"
            value=ask_model(prompt,context,{"suggestion":{"type":"string"}})["suggestion"].strip()
            numbers=set(re.findall(r"\d+",answer+task["assignment"]))
            if (re.search("[一-鿿]",value) and "？" in value and len(value)<=110
                    and not re.search(r"總分|得分|[0-9]人|[0-9]份|百分比|[ST]\d+",value)
                    and all(n in numbers for n in re.findall(r"\d+",value))):
                hint=value
            if "及格人數" in context["focus"] and not re.search("門檻|及格|判斷|條件|60",hint):
                hint=""
        except (OSError,ValueError,KeyError,TypeError):
            model_ok=False
    if key=="student" and advise and previous and previous[-1].get("target")==target and previous[-1]["tool"]=="student":
        row=next(r for r in rows if r['name']==target)
        report=load('report',row['id'])
        failed=[t for t in report["test_results"] if t["case_id"] in row["failed"]]
        if len(failed)>1:
            t=failed[1]
            observed=t.get('actual_stdout',t["status"])
            answer+=f'\n再用 {t["case_id"]} 交叉檢查。輸入 {t["stdin"][:90]!r}，預期 {t["expected_stdout"][:90]!r}，實際 {observed[:90]!r}。'
    record=dict(id=uid(),thread=thread,question=q,tool=key,target=target,label=NAMES[key],
                answer=answer,links=names,suggestion=hint,model=MODEL,model_ok=model_ok,
                proposal=plan,calls=calls,turn=len(previous)+1,created=stamp())
    if key=="common" and names:
        counts=summary(rows)["counts"]
        if sum(len(v)==len(names) for v in counts.values())==1:
            record["target"]=max(counts,key=lambda k:len(counts[k]))
    return save('chat',record,task['id'])
