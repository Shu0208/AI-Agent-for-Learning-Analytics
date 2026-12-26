"""Check a complete HW4 batch against teacher-only records. No server needed."""
import argparse
import csv
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
def collect(folder):
    latest={}
    for path in folder.glob("*.json"):
        d=json.loads(path.read_text(encoding="utf-8"))
        if d.get("version")=="hw4-web" and d.get("finished"):
            k=d["task"],d["language"],d["submission"]
            if k not in latest or latest[k]["started"]<d["started"]:
                latest[k]=d
    return list(latest.values())
from grade import read_json


def verify(folder, lang):
    matrix = read_json(HERE/"cases.json")
    expected = [(task, name) for task, names in matrix.items() for name in names]
    traces = {(r["task"], r["submission"][:-3]): r for r in collect(folder) if r["language"] == lang}
    assert set(expected) <= traces.keys(), "Missing evaluation samples"
    rows, observations, flags, decisions = [], Counter(), Counter(), Counter()
    for n, (task, name) in enumerate(expected, 1):
        trace = traces[task,name]
        base = ROOT/"grading_lab"/lang/task
        source = (base/"submissions"/(name+".py")).read_text(encoding="utf-8")
        assert trace["source"] == source and trace["sha256"] == hashlib.sha256(source.encode()).hexdigest()
        key = next(row for row in read_json(ROOT/"grading_lab"/"teacher_only"/lang/(task+".json"))
                   if row["submission"] == name)
        oracle = {r["case_id"]: r for r in key["results"]}
        tests = read_json(base/"official_tests.json")
        original = {r["case_id"]: r for r in tests + read_json(base/"diagnostic_tests.json")}
        actual = {r["case_id"]:r for r in trace["test_results"]}
        assert len(actual) == len(trace["test_results"])
        formal = [actual[t["case_id"]] for t in tests]
        assert len(formal)==10
        for uid, item in actual.items():
            assert item["status"] == oracle[uid]["status"], (name, uid, item)
            assert all(item[k] == original[uid][k] for k in ("stdin","expected_stdout"))
            if "actual_stdout" in oracle[uid]:
                assert item["actual_stdout"] == oracle[uid]["actual_stdout"]
        observations.update(t["status"] for t in formal)
        fail = [t["case_id"] for t in formal if t["status"]!="pass"]
        result = trace["result"]
        assert result["official_passes"] == key["official_passes"] == 10-len(fail)
        assert result["functional_points"] == key["functional_points"] == 6*(10-len(fail))
        parts = result.get("dimensions", {})
        refs = set(actual)|{f"L{i}" for i in range(1,len(source.splitlines())+1)}
        for k, part in parts.items():
            assert part["evidence"] in refs and part["reason"].strip()
            assert 0 <= part["points"] <= dict(main_algorithm=15,boundary=10,specification=10,readability=5)[k]
        issues = result.get("flags", [])
        flags.update(f["code"] for f in issues)
        assert all(f["evidence"] in refs and f["detail"] for f in issues)
        status = result["status"]
        if status in ("proposed","tentative"):
            assert len(parts)==4 and bool(issues) == (status == "tentative")
            assert result["total"] == result["functional_points"]+sum(p["points"] for p in parts.values())
        else:
            assert status in ("partial","needs_review","pending") and "total" not in result
        events = trace["trace"]
        decisions.update(e["decision"]["action"] for e in events if e.get("event")=="review_decision")
        tools = [e for e in events if e["type"]=="tool_call"]
        assert tools[0]["name"]=="run_official" and len(tools)<=1+trace["max_checks"]
        assert all(e["name"] in ("inspect_case","run_probe") for e in tools[1:])
        calls = sum(e.get("event")=="model_call" for e in events)
        elapsed = (datetime.fromisoformat(trace["finished"])-datetime.fromisoformat(trace["started"])).total_seconds()
        rows.append(dict(ID=f"C{n:02}",task=task,sample=name,diagnosis=key["diagnosis"],
                         expected=key["functional_points"],actual=result["functional_points"],
                         failed=" ".join(fail),verified="PASS",status=status,total=result.get("total",""),
                         flags=" ".join(f["code"] for f in issues),seconds=round(elapsed,3),calls=calls,
                         extra=len(tools)-1,run=trace["run_id"]))
    times = [r["seconds"] for r in rows]
    summary = dict(count=len(rows),outcomes=observations,states=Counter(r["status"] for r in rows),
                   flags=flags,reviews=decisions,model_calls=sum(r["calls"] for r in rows),
                   extra_tools=sum(r["extra"] for r in rows),mean_s=round(statistics.mean(times),2),
                   median_s=round(statistics.median(times),2),min_s=min(times),max_s=max(times))
    return rows, summary


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O to enable verification.")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path,nargs="?",default=HERE/"raw")
    parser.add_argument("--lang",default="zh-Hant",choices=["en","zh-Hant"])
    parser.add_argument("--write",type=Path,help="Write cases.csv and summary.json here")
    args=parser.parse_args()
    rows,summary=verify(args.folder,args.lang)
    text=json.dumps(summary,ensure_ascii=False,indent=2)+"\n"
    print(text)
    if args.write:
        args.write.mkdir(parents=True,exist_ok=True)
        with (args.write/"cases.csv").open("w",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        (args.write/"summary.json").write_text(text,encoding="utf-8")
    elif args.folder==HERE/"raw":
        assert summary==read_json(HERE/"summary.json")
        with (HERE/"cases.csv").open(encoding="utf-8-sig",newline="") as stream:
            assert list(csv.DictReader(stream))==[{k:str(v) for k,v in r.items()} for r in rows]
        print("Verified teacher keys, traces, totals, CSV and summary.")
