"""Local-only HTTP interface. The browser submits inputs and displays server results."""
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from classroom import (ROOT, MODEL, STATUS, builtin, custom, text, require, save, load, group, jobs_for,
                       summary, init, queue_loop, csv_export, schedule, confirm, detail, retry, uid)
from teacher import chat

def state(task_id):
    task=load('task',task_id)
    rows=jobs_for(task_id)
    thread=task.get('thread','start')
    return dict(task=task,rows=rows,summary=summary(rows),thread=thread,
                chat=[m for m in group('chat',task_id) if m["thread"]==thread][-20:])

def post(path,data):
    if path=='/api/tasks':
        if data.get('task')=='custom':
            info=custom(data)
        else:
            info=builtin(data["task"],data['language'])
            info["title"]=text(data['title'],60)
        return save('task',info)['id']
    if path=='/api/confirm':
        return confirm(data)
    if path=='/api/retry':
        return retry(data['id'])
    task=load('task',data['id'])
    if path=='/api/upload':
        return schedule(task,data['files'])
    if path=='/api/chat':
        require(data['thread']==task.get('thread','start'),"對話已切換，請重新整理。")
        return chat(task,data['question'],data['thread'])
    if path=='/api/reset':
        task["thread"]=uid()
        return save('task',task)['thread']
    raise ValueError("不支援的操作。")

class Handler(BaseHTTPRequestHandler):
    def send(self,value,kind="application/json; charset=utf-8",status=200,filename=None):
        body=value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",kind)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header("Content-Length",str(len(body)))
        if filename:
            self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def route(self):
        host=self.headers.get('Host','')
        require(re.fullmatch(r'(localhost|127\.0\.0\.1)(:\d+)?',host),"請由本機開啟。")
        url=urlsplit(self.path)
        path=url.path
        key=parse_qs(url.query).get('id',[''])[0]
        if self.command=='POST':
            require(self.headers.get("Origin","http://"+host)=="http://"+host and
                self.headers.get_content_type()=="application/json","僅限同源 JSON 請求。")
            size=int(self.headers.get("Content-Length","0"))
            require(0<size<=2*1024*1024,"請求過大。")
            return self.send(post(path,json.loads(self.rfile.read(size))))
        if path=='/health':
            group('meta')
            from rpc import call
            call('runner',source='pass',stdin='')
            return self.send(dict(status="ok",model=MODEL))
        if path=='/api/tasks':
            return self.send(dict(tasks=[{k:t[k] for k in ('title','id','language')} for t in group('task')],
                                  statuses=STATUS,model=MODEL))
        if path=='/api/state':
            return self.send(state(key))
        if path=='/api/item':
            return self.send(detail(load('job',key)))
        if path=='/api/csv':
            return self.send(csv_export(load('task',key)),"text/csv; charset=utf-8",filename="grades.csv")
        if path=='/api/export':
            task=load("task",key)
            rows=[dict(detail(j),prior=group('prior',j['id'])) for j in group('job',key)]
            return self.send(dict(task=task,rows=rows,chat=group('chat',key)),filename='evidence.json')
        if path in ('/','/ui.js','/style.css'):
            name=path.strip('/') or 'index.html'
            kind={"index.html":"text/html","style.css":"text/css","ui.js":"text/javascript"}[name]
            return self.send((ROOT/'web'/name).read_bytes(),kind+'; charset=utf-8')
        self.send({},status=404)
    def do_GET(self):
        try:
            self.route()
        except (ValueError,TypeError,KeyError,AttributeError,IndexError) as e:
            self.send(dict(error=str(e)),status=400)
        except (OSError,RuntimeError) as e:
            self.send(dict(error="服務暫時無法使用。"+str(e)),status=503)
    do_POST=do_GET

if __name__=="__main__":
    init()
    threading.Thread(target=queue_loop,daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0',8080),Handler).serve_forever()
