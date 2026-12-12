import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parent
rows = [json.loads(line) for line in (root / 'trials.jsonl').read_text(encoding='utf-8').splitlines()]
reported = json.loads((root / 'summary.json').read_text(encoding='utf-8'))
cases = {row['case_id'] for row in rows}
assert len(cases) == 288
assert Counter((row['case_id'], row['mode'], row['repeat']) for row in rows) == Counter(
    (case, mode, repeat) for case in cases for mode in ('lazy', 'eager') for repeat in (1, 2)
)
costs = {}
solved_sets = {}
for mode in ('lazy', 'eager'):
    sample = [row for row in rows if row['mode'] == mode]
    successful = [row for row in sample if row['status'] == 'optimal']
    for row in successful:
        assert row['elapsed'] <= 16 and row['validation']['valid']
        assert row['termination'] in ('optimal_terminal', 'optimal_exhausted')
        assert row['cost'] == row['validation']['cost']
        assert costs.setdefault(row['case_id'], row['cost']) == row['cost']
    counts = Counter(row['case_id'] for row in successful)
    solved_sets[mode] = {case for case, count in counts.items() if count == 2}
    solved = len(solved_sets[mode])
    capped = mean(row['elapsed'] if row['status'] == 'optimal' else 16 for row in sample)
    assert solved == reported[mode]['solved_all']
    assert abs(capped - reported[mode]['mean_capped_seconds']) < 1e-9
    print(mode, len(sample), solved, format(capped, '.9f'))

common = solved_sets['lazy'] & solved_sets['eager']
with (root / 'verified-results.csv').open(encoding='utf-8-sig') as stream:
    for expected in csv.DictReader(stream):
        mode = expected['mode']
        paired = [row for row in rows if row['mode'] == mode and row['case_id'] in common]
        assert len(solved_sets[mode] - common) == int(expected['only'])
        assert sum(row['pilot_stats']['calls'] for row in paired) == int(expected['calls'])
        assert sum(row['stats']['explored_node'] for row in paired) == int(expected['expanded'])
        assert sum(row['lazy_stats']['reinserted'] for row in paired) == int(expected['requeued'])
        profile = sum(row['joint_stats']['profile_us'] for row in paired) / 1e6
        assert abs(profile - float(expected['profile'])) < 1e-8
print('Paired counts verified on', len(common), 'inputs')
