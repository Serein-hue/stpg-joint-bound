"""Verify the supplemental archive and import small experiment evidence.

Usage: python scripts/import_audit_package.py /path/to/experiment-audit-20261202.tar.gz
Only imports measurements/protocols/scripts, never paper files or full graphs.
"""
import hashlib
import csv
import json
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results' / 'audit-20261202'
archive = Path(sys.argv[1])
meta = json.loads((OUT / 'archive.json').read_text(encoding='utf-8'))
digest = hashlib.sha256()
with archive.open('rb') as stream:
    for block in iter(lambda: stream.read(1024 * 1024), b''):
        digest.update(block)
assert archive.stat().st_size == meta['bytes']
assert digest.hexdigest() == meta['sha256']
stages = ('external-gses', 'critical-final', 'newmaps-r2')
measurements = {}
actual = {}
manifest = None
selected = {'existing-path-audit.json', 'critical-selection.json',
            'robust-newmaps-r02/manifest.json', 'robust-newmaps-r02/selection.json',
            'gses-build/metadata.json'}
runtime = {'campaign.py', 'campaign_revision2.py', 'finish_queue.py', 'collect.py',
           'gses-build/gses_runner.cpp'}
for stage in stages:
    selected.update(stage + '/' + name for name in (
        'trials.jsonl', 'protocol.json', 'input-legality.json', 'recomputed.json',
        'recomputed-table.csv', 'summary.json'))
with tarfile.open(archive, 'r|gz') as tar:
    for entry in tar:
        assert entry.isfile(), entry.name
        raw = tar.extractfile(entry).read()
        if entry.name == 'archive-files.json':
            manifest = json.loads(raw)
            continue
        actual[entry.name] = (len(raw), hashlib.sha256(raw).hexdigest())
        if entry.name in selected:
            target = OUT / entry.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        if entry.name in runtime:
            target = ROOT / 'scripts' / 'audit-runtime-20261202' / entry.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        if any(entry.name == s + '/trials.jsonl' for s in stages):
            measurements[entry.name.split('/')[0]] = [json.loads(s) for s in raw.splitlines()]
assert manifest is not None and len(manifest) == meta['files'] == len(actual)
for row in manifest:
    assert actual[row['file']] == (row['bytes'], row['distributed_sha256']), row['file']
report = {'archive_sha256': digest.hexdigest(), 'verified_members': len(actual), 'stages': {}}
for stage in stages:
    folder = OUT / stage
    p = json.loads((folder / 'protocol.json').read_text(encoding='utf-8'))
    rows = measurements[stage]
    idx = {(r['case_id'], r['mode'], r['repeat']): r for r in rows}
    assert len(idx) == len(rows) == len(p['valid_ids']) * len(p['configs']) * p['repeats']
    costs = {}
    for r in rows:
        if r['status'] == 'optimal':
            assert r['validation']['valid'] and r['elapsed'] <= 16
            assert costs.setdefault(r['case_id'], r['cost']) == r['cost']
    independent = {}
    for mode in p['configs']:
        rr = [r for r in rows if r['mode'] == mode]
        solved = sum(all(idx[cid, mode, rep]['status'] == 'optimal'
                         for rep in range(1, p['repeats'] + 1)) for cid in p['valid_ids'])
        mean = sum(r['elapsed'] if r['status'] == 'optimal' else 16 for r in rr) / len(rr)
        saved = next(r for r in json.loads((folder / 'recomputed.json').read_text())['rows'] if r['mode'] == mode)
        assert solved == saved['solved_all'] and abs(mean - saved['mean_capped_seconds']) < 1e-10
        independent[mode] = {'solved_all': solved, 'mean_capped_seconds': mean}
    report['stages'][stage] = independent
    strata = []
    for map_name in sorted({cid.split('-i')[0] for cid in p['valid_ids']}):
        ids = [cid for cid in p['valid_ids'] if cid.split('-i')[0] == map_name]
        for mode in p['configs']:
            rr = [r for r in rows if r['case_id'] in ids and r['mode'] == mode]
            solved = sum(all(idx[cid, mode, rep]['status'] == 'optimal'
                             for rep in range(1, p['repeats'] + 1)) for cid in ids)
            strata.append(dict(map=map_name, mode=mode, inputs=len(ids), solved_all=solved,
                mean_capped_seconds=sum(r['elapsed'] if r['status'] == 'optimal' else 16 for r in rr) / len(rr)))
    with (folder / 'map-strata.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(strata[0]))
        writer.writeheader()
        writer.writerows(strata)
report['coverage'] = 'archive member hashes, complete record counts, saved validation flags, successful costs and aggregates; no independent full graph revalidation'
(OUT / 'local-verification.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report))
