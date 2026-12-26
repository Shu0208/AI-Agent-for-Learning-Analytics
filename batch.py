"""Run one assignment at a time or reproduce the bundled evaluation."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import time

from grade import ROOT, read_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=["01_scores", "02_parking", "03_words"])
    parser.add_argument("--folder", type=Path, help="Folder of UTF-8 student .py files, requires --task")
    parser.add_argument("--lang", choices=["en", "zh-Hant"], default="zh-Hant")
    parser.add_argument("--out", type=Path, default=Path("/tmp/runs"))
    parser.add_argument("--resume", action="store_true", help="Skip completed matching files")
    args = parser.parse_args()
    if args.folder and not args.task:
        parser.error("Specify --task for a folder.")
    cases = read_json(ROOT / "evaluation/cases.json")
    jobs = []
    for task, names in cases.items():
        if args.task and args.task != task:
            continue
        folder = ROOT / "grading_lab" / args.lang / task / "submissions"
        files = sorted(args.folder.glob("*.py")) if args.folder else [folder / (n+".py") for n in names]
        jobs.extend((task, f) for f in files if f.is_file())
    if not jobs:
        parser.error("No .py files.")
    done = set()
    if args.resume:
        for path in args.out.glob("*.json"):
            r = read_json(path)
            if r.get("version") == "hw4-web" and r["result"]["status"] in ("proposed","tentative"):
                done.add((r["task"], r["language"], r["submission"], r["sha256"]))
    start = time.monotonic()
    errors = 0
    for i, (task, src) in enumerate(jobs, 1):
        print(f"[{i}/{len(jobs)}] {task} {src.name}", flush=True)
        if done and src.stat().st_size <= 16384:
            digest = hashlib.sha256(src.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")).hexdigest()
            if (task, args.lang, src.name, digest) in done:
                print("已有完整分項，略過。")
                continue
        code = subprocess.call([sys.executable, str(ROOT/"grade.py"), "--task", task, "--lang", args.lang,
                                "--file", str(src), "--out", str(args.out)])
        errors += int(code != 0)
    print(f"批次耗時 {time.monotonic()-start:.2f} 秒，執行失敗或待重試 {errors} 份。")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
