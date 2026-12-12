"""Capture and compare exactly one root per input from the frozen benchmark."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import csv
import hashlib
import json
import os
import resource
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parent
PREVIOUS = ROOT.parent / 'stpg-strengthening-20261127-r01'
INPUTS = ROOT.parent / 'stpg-main-benchmark-20261120-r01'
CAPTURE_SECONDS = 16
MODEL_SECONDS = 2
ADDRESS_LIMIT = 8 * 2**30


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    pending = path.with_suffix('.pending')
    pending.write_text(json.dumps(value, indent=2) + '\n')
    pending.replace(path)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    original = PREVIOUS / 'capture-build'
    meta = read(original / 'metadata.json')
    for name, sha in meta['source_sha256'].items():
        if digest(original / 'code' / name) != sha:
            raise RuntimeError('Archived source mismatch: ' + name)
    target = ROOT / 'build'
    code = target / 'code'
    shutil.copytree(original / 'code', code, dirs_exist_ok=True)
    shutil.copyfile(ROOT / 'capture_root.h', code / 'capture_root.h')
    runner = code / 'search_runner.cpp'
    source = runner.read_text()
    boundary = '  if (!pilot::reuse_root) pilot::certify(graph,groups);'
    if source.count(boundary) != 1:
        raise RuntimeError('Previous runner changed')
    runner.write_text('#include "search_pilot.h"\n#include "capture_root.h"\n' + source.replace(
        boundary,
        '''  if (const char* output = std::getenv("DIAGNOSTIC_ROOT_OUTPUT")) {
    try { capture_root(graph, groups, output); }
    catch (const std::exception& error) { std::cerr << error.what() << '\\n'; return 44; }
    return 42;
  }
''' + boundary,
    ))
    binary = target / 'capture-root'
    command = [arg.replace(str(original / 'code'), str(code))
               .replace(str(original / 'search-capture'), str(binary))
               for arg in meta['command']]
    with (target / 'compile.log').open('wb') as log:
        subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    save(target / 'metadata.json', {
        'command': command, 'binary_sha256': digest(binary),
        'source_sha256': {p.name: digest(p) for p in code.iterdir() if p.is_file()}
    })
    return binary


def run_case(case, binary, known):
    import strong_pair

    identity = case['case_id']
    folder = ROOT / 'roots' / identity
    folder.mkdir(parents=True, exist_ok=True)
    record = folder / 'record.json'
    if record.exists():
        return read(record)
    path = INPUTS / case['path']
    snapshot = INPUTS / case['input']
    for file, key in ((path, 'path_sha256'), (snapshot, 'input_sha256')):
        if digest(file) != case[key]:
            raise RuntimeError('Input hash mismatch: ' + identity)

    profile_file = folder / 'profile.json'
    env = dict(os.environ, DIAGNOSTIC_ROOT_OUTPUT=str(profile_file), PILOT_MODE='2',
               ROOT_GROUP_INDEX='1', COMPACT_CERTIFICATE='1', PATH_CERTIFICATE='1',
               REUSE_SEARCH_ROOT='1')
    row = {
        'case_id': identity, 'map': case['map'], 'cpu': next(iter(os.sched_getaffinity(0))),
        'calibration': identity in known, 'path_sha256': case['path_sha256'],
        'input_sha256': case['input_sha256'],
    }
    start = time.monotonic()
    with (folder / 'stdout.txt').open('wb') as out, (folder / 'stderr.txt').open('wb') as err:
        try:
            run = subprocess.run([str(binary), str(path), str(snapshot), str(CAPTURE_SECONDS)],
                                 cwd=folder, env=env, stdout=out, stderr=err,
                                 timeout=CAPTURE_SECONDS)
            row['capture_exit'] = run.returncode
            row['status'] = 'capture_failed'
        except subprocess.TimeoutExpired:
            row['status'] = 'capture_timeout'
    row['capture_seconds'] = time.monotonic() - start
    if row.get('capture_exit') == 42:
        data = read(profile_file)
        flat = [x for group in data['groups'] for side in ('F', 'B') for x in group[side]]
        row.update({k: data[k] for k in ('base', 'vertices', 'switchable_edges',
                                        'online_certified', 'online_certificate_reason')})
        row.update(profile_sha256=digest(profile_file), groups=len(data['groups']))
        start = time.monotonic()
        pair, pair_status, build_s, solve_s = strong_pair.evaluate(flat, data['K'], MODEL_SECONDS)
        joint = strong_pair.joint_milp(flat, data['K'], MODEL_SECONDS)
        row.update(pair_status=pair_status, pair_value=pair if pair_status == 0 else None,
                   pair_build_seconds=build_s, pair_solve_seconds=solve_s, joint=joint,
                   model_seconds=time.monotonic() - start, status='model_incomplete')
        if pair_status == 0 and joint['status'] == 0:
            row.update(gap=joint['value'] - pair, status='comparable')
            if row['gap'] < 0:
                save(record, dict(row, status='invalid_model_order'))
                raise RuntimeError('Joint smaller than pair-sum: ' + identity)
    save(record, row)
    print(identity, row['status'], row.get('pair_value'), row.get('joint', {}).get('value'), flush=True)
    return row


def shard(cpu, tasks, binary, known):
    os.sched_setaffinity(0, {cpu})
    resource.setrlimit(resource.RLIMIT_AS, (ADDRESS_LIMIT, ADDRESS_LIMIT))
    return [run_case(case, binary, known) for case in tasks]


def execute(cases, cores, binary, known):
    with ProcessPoolExecutor(len(cores)) as pool:
        futures = [pool.submit(shard, cpu, cases[i::len(cores)], binary, known)
                   for i, cpu in enumerate(cores)]
        return [row for future in futures for row in future.result()]


def verify_calibration(rows, known):
    for row in rows:
        old = known[row['case_id']]
        if (row['status'] != 'comparable' or row['pair_value'] != old['pair_value']
                or row['joint']['value'] != old['joint']['value']):
            raise RuntimeError('Archived root value check failed: ' + row['case_id'])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cores', nargs='+', type=int, default=[2, 4, 6, 8])
    cores = parser.parse_args().cores
    if len(set(cores)) != 4 or not set(cores) <= os.sched_getaffinity(0):
        raise ValueError('Specify four distinct cores available to the process')
    cases = read(ROOT / 'manifest.json')['cases']
    if len({c['case_id'] for c in cases}) != 288 or len(cases) != 288:
        raise RuntimeError('Expected complete original 288-input manifest')
    original_rows = read(ROOT / 'old-roots.json')['rows']
    known = {r['case_id']: r for r in original_rows if r.get('gap') is not None}
    if len(known) != 37:
        raise RuntimeError('Expected 37 previously comparable cases')
    calibration = [c for c in cases if c['case_id'] in known]
    if len(calibration) != len(known):
        raise RuntimeError('Calibration inputs do not match manifest')
    protocol = dict(inputs=288, start_cores=cores, calibration_inputs=len(known),
                    capture_seconds=CAPTURE_SECONDS, per_model_seconds=MODEL_SECONDS,
                    manifest_sha256=digest(ROOT / 'manifest.json'),
                    archived_result_sha256=digest(ROOT / 'old-roots.json'),
                    model_source_sha256=digest(ROOT / 'strong_pair.py'),
                    capture_source_sha256=digest(ROOT / 'capture_root.h'),
                    queue_source_sha256=digest(ROOT / 'run_roots.py'))
    if (ROOT / 'protocol.json').exists() and protocol != read(ROOT / 'protocol.json'):
        raise RuntimeError('Existing run protocol differs')
    save(ROOT / 'protocol.json', protocol)
    save(ROOT / 'state.json', dict(stage='building'))
    binary = build()
    save(ROOT / 'state.json', dict(stage='calibration', total=37))
    calibrated = execute(calibration, cores, binary, known)
    verify_calibration(calibrated, known)
    save(ROOT / 'state.json', dict(stage='remaining', calibrated=37, total=288))
    rows = calibrated + execute([c for c in cases if c['case_id'] not in known], cores, binary, known)
    order = {c['case_id']: i for i, c in enumerate(cases)}
    rows.sort(key=lambda r: order[r['case_id']])
    if any(r['status'] == 'invalid_model_order' for r in rows):
        raise RuntimeError('Invalid model-order result in archived records')
    with (ROOT / 'trials.jsonl').open('w') as out:
        for row in rows:
            out.write(json.dumps(row) + '\n')
    maps = {}
    for name in sorted({r['map'] for r in rows}):
        maps[name] = dict(Counter(
            ('strict' if row['gap'] else 'equal') if row['status'] == 'comparable' else row['status']
            for row in rows if row['map'] == name
        ))
    with (ROOT / 'table.csv').open('w', newline='') as out:
        columns = ['strict', 'equal', 'capture_timeout', 'capture_failed', 'model_incomplete']
        writer = csv.DictWriter(out, fieldnames=['map', 'inputs'] + columns)
        writer.writeheader()
        for name, counts in maps.items():
            writer.writerow(dict(map=name, inputs=sum(counts.values()),
                                 **{field: counts.get(field, 0) for field in columns}))
    save(ROOT / 'summary.json', dict(total=len(rows), calibration_passed=37, maps=maps))
    save(ROOT / 'state.json', dict(stage='complete', recorded=len(rows)))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        save(ROOT / 'state.json', dict(stage='failed', error=str(error)))
        raise
