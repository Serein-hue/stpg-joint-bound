"""Recompute the two completed extension batches without running solvers."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'results/extensions-20261203'
MODES = ['reference', 'pair', 'strong', 'joint']


def recompute(folder):
    rows = [json.loads(line) for line in (folder/'search/trials.jsonl').read_text(encoding='utf-8').splitlines()]
    protocol = json.loads((folder/'search/protocol.json').read_text(encoding='utf-8'))
    manifest = json.loads((folder/'data/manifest.json').read_text(encoding='utf-8'))
    cases = {c['case_id']: c for c in manifest['cases']}
    ids = set(protocol['valid_ids'])
    expected = {(cid, mode, rep) for cid in ids for mode in MODES for rep in (1, 2)}
    index = {(r['case_id'], r['mode'], r['repeat']): r for r in rows}
    assert len(index) == len(rows) and set(index) == expected
    costs = defaultdict(set)
    for row in rows:
        assert row['binary_sha256'] == protocol['configs'][row['mode']]['sha256']
        if row['status'] == 'optimal':
            assert row['elapsed'] <= 16 and row['validation']['valid']
            assert row['validation']['cost'] == row['cost']
            costs[row['case_id']].add(row['cost'])
    assert all(len(values) == 1 for values in costs.values())
    table = []
    for map_name in ['All'] + sorted({cases[cid]['map'] for cid in ids}):
        selected = ids if map_name == 'All' else {cid for cid in ids if cases[cid]['map'] == map_name}
        for mode in MODES:
            runs = [index[cid, mode, rep] for cid in selected for rep in (1, 2)]
            solved = sum(all(index[cid, mode, rep]['status'] == 'optimal' for rep in (1, 2)) for cid in selected)
            mean = sum(min(r['elapsed'], 16) if r['status'] == 'optimal' else 16 for r in runs)/len(runs)
            table.append(dict(map=map_name, mode=mode, inputs=len(selected), solved=solved,
                              trials=len(runs), capped_mean_seconds=mean))
    saved = {(r['map'], r['mode']): r for r in json.loads((folder/'results.json').read_text())}
    for row in table:
        original = saved[row['map'], row['mode']]
        assert all(row[k] == original[k] for k in ['inputs', 'solved', 'trials'])
        assert abs(row['capped_mean_seconds'] - original['capped_mean_seconds']) < 1e-10
    return dict(records=len(rows), valid_inputs=len(ids), saved_validation_flags_pass=True,
                optimal_costs_agree=True, statuses=dict(Counter(r['status'] for r in rows)),
                graph_structures_independently_rechecked=False, results=table)


def verify_archive(path):
    meta = json.loads((DATA/'archive.json').read_text(encoding='utf-8'))
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            h.update(block)
    assert path.stat().st_size == meta['bytes'] and h.hexdigest() == meta['sha256']
    with tarfile.open(path, 'r:gz') as archive:
        manifest = {r['path']: r for r in json.load(archive.extractfile('manifest-sha256.json'))}
        seen = set()
        for member in archive:
            if member.name == 'manifest-sha256.json':
                continue
            assert member.isfile() and member.name in manifest and member.name not in seen
            expected = manifest[member.name]
            h = hashlib.sha256()
            with archive.extractfile(member) as stream:
                for block in iter(lambda: stream.read(1048576), b''):
                    h.update(block)
            assert member.size == expected['bytes'] and h.hexdigest() == expected['sha256']
            seen.add(member.name)
        assert seen == set(manifest)
    return dict(archive_sha256_pass=True, member_sha256_pass=True, files=len(seen))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--archive', type=Path)
    args = parser.parse_args()
    report = {name: recompute(DATA/name) for name in ['two-map', 'room']}
    if args.archive:
        report['archive'] = verify_archive(args.archive)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
