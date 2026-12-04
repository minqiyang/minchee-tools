# ci_timing.py —— 在仓库目录下运行：python ci_timing.py
import json, subprocess, statistics
from collections import defaultdict
from datetime import datetime

def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None

wait, total, steps = defaultdict(list), defaultdict(list), defaultdict(list)
for rid in open("runs.txt").read().split():
    out = subprocess.check_output(
        ["gh", "api", f"repos/{{owner}}/{{repo}}/actions/runs/{rid}/jobs?per_page=100"])
    for j in json.loads(out)["jobs"]:
        c, s, e = ts(j["created_at"]), ts(j["started_at"]), ts(j["completed_at"])
        if not (c and s and e):
            continue
        wait[j["name"]].append((s - c).total_seconds())
        total[j["name"]].append((e - s).total_seconds())
        for st in j.get("steps", []):
            a, b = ts(st.get("started_at")), ts(st.get("completed_at"))
            if a and b:
                steps[(j["name"], st["name"])].append((b - a).total_seconds())

med = statistics.median
for name in sorted(total, key=lambda n: -med(total[n])):
    print(f"{name}: wait {med(wait[name]):.0f}s, run {med(total[name]):.0f}s (n={len(total[name])})")
for (job, step), v in sorted(steps.items(), key=lambda kv: -med(kv[1]))[:25]:
    print(f"  {med(v):6.0f}s  {job} / {step}")
