"""Teacher workflows: assignments, queued grading, evidence and human revisions."""
import csv
import io
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from grade import ROOT, process, read_json, execute, DEFAULT_URL
from rpc import call
from app.agent import EDGE_CASES

MODEL=os.getenv("GRADER_MODEL","llama3.2:3b")
URL=os.getenv("GRADER_OLLAMA_URL",DEFAULT_URL)
NAMES={"01_scores":"成績統計","02_parking":"停車費試算","03_words":"最高詞頻"}
KEYS=["main_algorithm","boundary","specification","readability"]
LABELS=["主要演算法","邊界處理","題目規格","可讀性"]
STATUS={"queued":"排隊中","running":"批改中","pending":"待重試","needs_review":"待補評",
        "partial":"部分評分","proposed":"建議","tentative":"暫定","confirmed":"已確認"}
LOCK=threading.RLock()
wake=threading.Event()

def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def uid():
    return uuid.uuid4().hex

def store(op,kind,key=None,parent=None,value=None):
    return call("db",op=op,kind=kind,key=key,parent=parent,value=value)

def save(kind,obj,parent=None):
    store('save',kind,obj['id'],parent,obj)
    return obj

def load(kind,key):
    data=store('get',kind,key)
    if not data:
        raise ValueError("找不到此筆紀錄。")
    return data

def group(kind,parent=None):
    return store("list",kind,parent=parent)

def require(ok,message):
    if not ok:
        raise ValueError(message)

def text(value,limit=500):
    require(isinstance(value,str) and 0<len(value.strip())<=limit,"文字空白或超過長度上限。")
    return value.strip()

def builtin(task,lang):
    require(task in NAMES and lang in ("en","zh-Hant"),"題目或語言不存在。")
    base=ROOT/"grading_lab"/lang/task
    return dict(id=uid(),title=NAMES[task],task=task,language=lang,per_case=6,
        limits=dict(zip(KEYS,[15,10,10,5])),assignment=(base/"assignment.md").read_text(),
        reference=(base/"reference.py").read_text(),rubric=read_json(base/"rubric.json"),
        official=read_json(base/"official_tests.json"),probes=read_json(base/"diagnostic_tests.json"),
        edges=list(EDGE_CASES[task]),created=stamp())

def custom(data):
    points=data["weights"]
    require(len(points)==5 and all(type(x)==int and 1<=x<=90 for x in points)
        and sum(points)==100 and points[0]%10==0,"配分須為正整數，總和 100，功能分須可平分為十案。")
    guide=text(data["guidance"],1200)
    task=dict(id=uid(),title=text(data["title"],60),task="custom",language="zh-Hant",
              assignment=text(data["assignment"],3000),reference=data.get("reference",""),
              per_case=points[0]//10,limits=dict(zip(KEYS,points[1:])),created=stamp(),
              official=[],edges=[],probes=[],rubric=[dict(criterion=k,points=v,guidance=guide if i else "正式測試計分")
                for i,(k,v) in enumerate(zip(["功能正確性"]+LABELS,points))])
    require(isinstance(task["reference"],str) and len(task["reference"].encode())<=16384,"參考解超過 16 KiB。")
    cases=data["cases"]
    require(10<=len(cases)<=13,"請輸入十筆正式測試，另可加最多三筆補測。")
    for i,row in enumerate(cases):
        no=f"T{i+1:02}" if i<10 else f"D{i-9:02}"
        case=dict(case_id=no,stdin=row["stdin"],expected_stdout=row["expected_stdout"])
        require(all(isinstance(v,str) and len(v.encode())<=4096 for v in case.values()),"每個欄位最多 4096 bytes。")
        if task["reference"].strip():
            result=execute(task["reference"],case)
            require(result["status"]=="pass",no+" 參考解未通過，請檢查輸入、預期輸出與程式。")
        if i<10 and row.get("edge"):
            task["edges"].append(no)
        (task["official"] if i<10 else task["probes"]).append(case)
    return task

def brief(report):
    res=report['result']
    trials=[r for r in report["test_results"] if r["case_id"].startswith("T")]
    fails=[r for r in trials if r["status"]!="pass"]
    valid=len(trials)==10 and "functional_points" in res
    return dict(status=res["status"],points=res.get("functional_points"),total=res.get("total"),
        passes=res.get("official_passes"),failed=[r["case_id"] for r in fails],
        help=valid and (len(fails)>=3 or any(r["status"]!="wrong_output" for r in fails)),
        valid=valid,flags=len(res.get("flags",[])),run=report["run_id"])

def finish(item,report):
    store("save","report",item["id"],item["parent"],report)
    item.update(brief(report))
    save("job",item,item["parent"])

def init():
    for i in range(30):
        try:
            group("task")
            break
        except OSError:
            time.sleep(.25)
    raw=sorted((ROOT/"evaluation/raw").glob("*.json"))
    if not store('get','meta','seed') and raw:
        for task in NAMES:
            info=builtin(task,"zh-Hant")
            info.update(id=task,title=NAMES[task]+" · 示範")
            save("task",info)
        for path in raw:
            r=read_json(path)
            item=dict(id=r["run_id"],parent=r["task"],name=r["submission"][:-3],created=r["started"])
            finish(item,r)
        save('meta',dict(id='seed'))
    for item in group('job'):
        if item['status']=='running':
            item['status']='queued'
            save("job",item,item["parent"])

def schedule(task,files):
    require(isinstance(files,list) and 1<=len(files)<=40,"每批請上傳 1 至 40 份 .py 檔。")
    with LOCK:
        existing={j["name"] for j in group('job',task["id"])}
        jobs=[]
        for f in files:
            name=f["name"]
            require(isinstance(name,str) and re.fullmatch(r'[\w-]{1,48}\.py',name),"請以英數字、中文、底線或連字號命名 .py 檔。")
            require(name[:-3] not in existing,"同一作業已有 "+name+"，請改用新代碼或建立另一份作業。")
            existing.add(name[:-3])
            src=f["source"]
            require(isinstance(src,str) and 0<len(src.encode())<=16384 and '\0' not in src,"程式必須為非空 UTF-8，至多 16 KiB。")
            jobs.append(dict(id=uid(),parent=task["id"],name=name[:-3],source=src,
                             status="queued",created=stamp(),attempt=1))
        store('insert','job',parent=task['id'],value=jobs)
        wake.set()
        return [j['id'] for j in jobs]

def grade_job(item):
    task=load('task',item['parent'])
    job={k:task[k] for k in ("task","language","assignment","rubric","per_case","limits","edges")}
    job.update(model=MODEL,max_checks=2,source=item["source"],probe_ids=[p["case_id"] for p in task["probes"]])
    args=SimpleNamespace(task=task["task"],lang=task["language"],ollama_url=URL,model=MODEL,max_checks=2)
    return process(args,job,item["name"]+".py",*[{c["case_id"]:c for c in task[k]}
        for k in ("official","probes")],live=True)

def queue_loop():
    while True:
        try:
            jobs=[j for j in group("job") if j["status"]=="queued"]
            if not jobs:
                wake.wait(5)
                wake.clear()
                continue
            item=jobs[0]
            item["status"]="running"
            save("job",item,item["parent"])
            try:
                report=grade_job(item)
            except Exception as e:
                report=dict(run_id=uid(),source=item["source"],test_results=[],trace=[],
                    result={"status":"pending","reason":str(e)[:500]})
            with LOCK:
                finish(item,report)
        except Exception as e:
            print("Queue:",e,flush=True)
            time.sleep(2)

def retry(job_id):
    with LOCK:
        item=load("job",job_id)
        require(item["status"] in ("pending","partial","needs_review") and "source" in item,
                "只能重試未完成的上傳作業。")
        store("save","prior",item["run"],job_id,load('report',job_id))
        new={k:item[k] for k in ('id','name','source','parent','created')}
        new.update(status="queued",attempt=item['attempt']+1)
        save("job",new,item["parent"])
        wake.set()
        return True

def jobs_for(task_id):
    rows=group("job",task_id)
    for j in rows:
        j.pop('source',None)
    return rows

def summary(rows):
    valid=[r for r in rows if r.get('valid')]
    confirmed=[r for r in rows if r['status']=='confirmed']
    counts={}
    for row in valid:
        for key in row["failed"]:
            counts.setdefault(key,[]).append(row['name'])
    waiting=[r['name'] for r in rows if r['status'] in ('tentative','partial','needs_review','pending')]
    return dict(count=len(rows),valid=len(valid),confirmed=len(confirmed),waiting=waiting,
        busy=sum(r['status'] in ('running','queued') for r in rows),
        mean=round(sum(r['points'] for r in valid)/len(valid),2) if valid else None,
        mean_final=round(sum(r['total'] for r in confirmed)/len(confirmed),2) if confirmed else None,
        help=[r["name"] for r in valid if r["help"]],counts=counts)

def diagnosis(task,report):
    t=next((t for t in report['test_results'] if t['case_id'].startswith("T") and t['status']!='pass'),None)
    if not t:
        return "正式測試全數通過。可再設計一個不同的輸入，核對程式是否仍符合題意。" if len(report["test_results"])>=10 else ""
    prefix=t["case_id"]+" · "
    issue={"timeout":"請追蹤迴圈或讀取輸入的過程，確認每一步都能接近結束條件。",
           "runtime_error":"程式在這筆輸入發生例外。先看錯誤訊息最後一行，再核對拋出例外的運算。",
           "syntax_error":"請先依錯誤位置核對括號和語法，修正後再執行。",
           "output_limit":"先檢查是否有重複列印或沒有結束的迴圈。"}
    if t["status"] in issue:
        return prefix+issue[t["status"]]
    expected=t["expected_stdout"].split()
    actual=t.get("actual_stdout","").split()
    if expected==actual:
        return prefix+"各欄內容一致，請比對空白及換行。"
    if task['task']=="01_scores" and len(actual)==len(expected)==3:
        labels=["筆數","平均值的計算及小數格式","及格人數（剛好 60 分也要計入）"]
        return prefix+"請優先核對"+"、".join(label for label,a,b in zip(labels,expected,actual) if a!=b)+"。"
    if task["task"]=="03_words" and t["case_id"] in ("T05","T09"):
        return prefix+"先統一大小寫，詞頻相同時檢查字母排序。"
    if task['task']=="02_parking":
        return prefix+"請依停車分鐘數逐段核算費用，確認是否須進位或套用上限。"
    return prefix+"請逐欄比較預期與實際輸出，找出第一個差異。"

def detail(row):
    info=dict(item={k:v for k,v in row.items() if k!='source'})
    if row['status'] not in ("queued","running"):
        report=load('report',row['id'])
        info.update(report=report,history=row.get('history',[]),
                    hint=diagnosis(load('task',row['parent']),report))
    return info

def confirm(data):
    with LOCK:
        row=load("job",data['id'])
        require(row.get('valid'),"正式測試尚未完成。")
        history=row.setdefault("history",[])
        require(data.get('revision')==len(history) and data.get("run")==row["run"],"資料已更新，請重新整理。")
        task=load("task",row["parent"])
        scores=data["points"]
        require(len(scores)==4 and all(type(x)==int and 0<=x<=task["limits"][k] for x,k in zip(scores,KEYS)),"分項超出配分。")
        total=row["points"]+sum(scores)
        history.append(dict(date=stamp(),points=scores,total=total,comment=text(data["comment"],3000),
                            why=text(data["why"],500)))
        row.update(status="confirmed",total=total)
        save("job",row,row["parent"])
        return total

def csv_export(task):
    buf=io.StringIO()
    writer=csv.writer(buf)
    writer.writerow(["作業","代碼","狀態","功能分",*LABELS,"總分","回饋","覆核理由","執行編號"])
    def safe(v):
        if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")):
            return "'"+v
        return v
    for row in jobs_for(task["id"]):
        h=(row.get("history") or [{}])[-1]
        res=detail(row).get('report',{}).get('result',{})
        points=h.get("points",[res.get("dimensions",{}).get(k,{}).get("points") for k in KEYS])
        writer.writerow(map(safe,[task["title"],row["name"],STATUS[row["status"]],row.get("points"),
            *points,row.get("total"),h.get('comment',res.get("feedback")),h.get("why"),row.get("run")]))
    return ('\ufeff'+buf.getvalue()).encode()
