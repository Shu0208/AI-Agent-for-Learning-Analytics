"""Dedicated private database service. Only accepts record operations, never SQL."""
import sqlite3
import json
from rpc import serve

def run():
    db=sqlite3.connect('/data/classroom.db')
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("""CREATE TABLE IF NOT EXISTS records(
        kind TEXT, id TEXT, parent TEXT, value TEXT NOT NULL, PRIMARY KEY(kind,id))""")
    db.execute("CREATE INDEX IF NOT EXISTS group_idx ON records(kind,parent)")

    def handle(op,kind,key=None,parent=None,value=None):
        with db:
            if op=="get":
                row=db.execute("SELECT value FROM records WHERE kind=? AND id=?",(kind,key)).fetchone()
                return json.loads(row[0]) if row else None
            if op=="list":
                q="SELECT value FROM records WHERE kind=?"
                args=[kind]
                if parent is not None:
                    q+=" AND parent=?"
                    args.append(parent)
                return [json.loads(r[0]) for r in db.execute(q+" ORDER BY rowid",args)]
            if op=="save":
                db.execute("""INSERT INTO records VALUES(?,?,?,?)
                        ON CONFLICT(kind,id) DO UPDATE SET value=excluded.value,parent=excluded.parent""",
                        (kind,key,parent,json.dumps(value,ensure_ascii=False)))
                return True
            if op=="insert":
                db.executemany("INSERT INTO records VALUES(?,?,?,?)",
                    [(kind,r['id'],parent,json.dumps(r,ensure_ascii=False)) for r in value])
                return True
            raise ValueError('Unknown database operation')
    serve("db",handle)

if __name__=='__main__':
    run()
