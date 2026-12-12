import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parent
rows = [json.loads(line) for line in (root / "trials.jsonl").read_text(encoding="utf-8").splitlines()]
reported = json.loads((root / "summary.json").read_text(encoding="utf-8"))
cases = {row["case_id"] for row in rows}
modes = ("full", "no_zero_screen", "no_cut")
assert len(cases) == 288
assert Counter((r["case_id"], r["mode"], r["repeat"]) for r in rows) == Counter(
    (case, mode, repeat) for case in cases for mode in modes for repeat in (1, 2))
success = {m: set() for m in modes}
costs = {}
table = []
for m in modes:
    sample = [r for r in rows if r["mode"] == m]
    done = [r for r in sample if r["status"] == "optimal"]
    for r in done:
        assert r["elapsed"] <= 16 and r["validation"]["valid"]
        assert r["termination"] in ("optimal_terminal", "optimal_exhausted")
        assert r["cost"] == r["validation"]["cost"]
        assert costs.setdefault(r["case_id"], r["cost"]) == r["cost"]
    success[m] = {case for case, n in Counter(r["case_id"] for r in done).items() if n == 2}
    capped = mean(r["elapsed"] if r["status"] == "optimal" else 16 for r in sample)
    assert len(success[m]) == reported[m]["solved_all"]
    assert abs(capped - reported[m]["mean_capped_seconds"]) < 1e-9
    table.append(dict(mode=m, inputs=len(cases), solved_both=len(success[m]), capped_seconds=round(capped, 6),
                      statuses=dict(Counter(r["status"] for r in sample))))
common = set.intersection(*success.values())
for t in table:
    m = t["mode"]
    t["both_vs_full"] = len(success[m] & success["full"])
    t["only_full"] = len(success["full"] - success[m])
    t["only_variant"] = len(success[m] - success["full"])
    s = [r for r in rows if r["mode"] == m and r["case_id"] in common]
    t["common_all_three"] = len(common)
    t["common_expanded"] = sum(r["stats"]["explored_node"] for r in s)
    t["common_profile_seconds"] = round(sum(r["joint_stats"]["profile_us"] for r in s)/1e6, 3)
    t["common_evaluation_seconds"] = round(sum(r["joint_stats"]["solve_us"] for r in s)/1e6, 3)
    t["common_cuts"] = sum(r["cut_stats"]["cuts"] for r in s)
with (root / "verified-results.csv").open("w", newline="", encoding="utf-8") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(table[0]))
    writer.writeheader()
    writer.writerows(table)
print(json.dumps(table, indent=2))
