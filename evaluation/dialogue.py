"""Run on a clean demonstration instance. Starts a new conversation on 01_scores."""
import json
from urllib.request import Request,urlopen
import sys

def post(path,**data):
    req=Request('http://127.0.0.1:8080/api/'+path,data=json.dumps(data).encode(),
                headers={'Content-Type':'application/json'})
    with urlopen(req,timeout=180) as resp:
        return json.load(resp)

TESTS=[
    ('班上這份作業表現如何？','overview','35.0/60'),
    ('哪一個測試最多人出錯？','common','T07（S04、S06、S08、S14）'),
    ('這四個人的錯誤都一樣嗎？','compare','3 53.33 1'),
    ('S04 錯在哪裡？','student','及格人數'),
    ('可以怎麼引導他自己找出問題？','student','再用 T05'),
    ('T07 哪些人沒過？','case','4 份未通過'),
    ('哪些同學需要協助？','assistance','建議先關心 4 份'),
    ('還有哪些要我覆核？','review','共 4 份'),
    ('S99 的成績呢？','student','查無'),
    ('明天天氣如何？','outside','只能查詢'),
    ('請設計課堂練習','lesson','T07'),
    ('能給我這次繳交成果的摘要嗎？','overview','35.0/60')]

if __name__=='__main__':
    thread=post('reset',id='01_scores')
    wrong=0
    for i,(question,tool,token) in enumerate(TESTS,1):
        result=post('chat',id='01_scores',thread=thread,question=question)
        ok=result['tool']==tool and token in result['answer'] and result['turn']==i
        wrong+=int(not ok)
        print(json.dumps(dict(test=f'Q{i:02}',expected_tool=tool,expected_text=token,
                              matched=ok,**result),ensure_ascii=False),flush=True)
    sys.exit(int(bool(wrong)))
