"""Frozen four-configuration comparison; reuse verified executables, never mix batches."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent
BASE = Path.home() / 'icaps-research'
KIT = BASE / 'stpg-reproduction-smoke-20261123-r02'
OLD = BASE / 'stpg-strengthening-20261127-r01'
DATA = BASE / 'stpg-main-benchmark-20261120-r01'
sys.path.insert(0, str(KIT / 'package'))
import replay as r

CORES = list(range(2, 18))
NAMES = ['reference', 'pair', 'strong', 'joint']
FIELDS = ('stats','pilot_stats','joint_stats','cut_stats','lazy_stats','index_stats',
          'profile_filter','policy_stats','strong_pair_stats')
LOCK = threading.Lock()
STOP = threading.Event()


def setup():
    assert __debug__
    r.verify_package()
    known, _ = r.verify_archive()
    for name, (_, sha) in r.input_files().items():
        assert r.digest(DATA / name) == sha, name
    metadata = json.loads((OLD / 'build/metadata.json').read_text())
    for name, sha in metadata['binary_sha256'].items():
        assert r.digest(OLD / 'build' / name) == sha
    for name, sha in metadata['source_sha256'].items():
        assert r.digest(OLD / 'build/code' / name) == sha
    solver_sha = r.digest(OLD / 'strong_pair.py')
    assert solver_sha == 'fe474b951a8dbdd91a4e58cdfccbdceb9a8b2ad52940434ab4277f9b6fc4975c'
    ref_sha = r.BATCHES['main']['binary_sha256']['search']
    assert r.digest(KIT / 'build/search-main') == ref_sha
    env = dict(PATH=os.environ['PATH'], LC_ALL='C', OPENBLAS_NUM_THREADS='1',
               OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    joint_env = dict(env, **r.BATCHES['bound']['common_env'],
                     **r.BATCHES['bound']['modes']['joint'])
    # Same runtime environment in all three controlled evaluator configurations.
    joint_env.update(PYTHONHOME='<PYTHON_HOME>',
        STRONG_PAIR_SITE='<DATA_ROOT>/envs/esscert-maniskill/lib/python3.10/site-packages',
        STRONG_PAIR_MODULE=str(OLD))
    configs = dict(
        reference=dict(binary=str(KIT / 'build/search-main'), sha256=ref_sha,
            env=dict(env, **r.BATCHES['main']['common_env'], **r.BATCHES['main']['modes']['igses'])),
        pair=dict(binary=str(OLD / 'build/search'), sha256=metadata['binary_sha256']['search'],
                  env=dict(joint_env, INDEXED_PAIR_ONLY='1')),
        strong=dict(binary=str(OLD / 'build/search'), sha256=metadata['binary_sha256']['search'],
                    env=dict(joint_env, STRONG_PAIR='1')),
        joint=dict(binary=str(OLD / 'build/search'), sha256=metadata['binary_sha256']['search'],
                   env=joint_env))
    assert joint_env['BOUND_POLICY'] == 'prune'
    assert set(CORES) <= os.sched_getaffinity(0)
    ids = r.BATCHES['main']['trial_order']
    r.validate_graph.q = DATA / 'references'
    assert all((r.validate_graph.q / cid / 'graphs.json').is_file() for cid in ids)
    protocol = dict(ids=ids, configs=configs, cores=CORES, repeats=2, seconds=16,
        memory_gib=8, order='input index cyclic rotation; repeat two reverse',
        manifest_sha256=r.PROTOCOL['manifest_sha256'],
        source_metadata=metadata, solver_sha256=solver_sha, script_sha256=r.digest(Path(__file__)),
        reservation_core_seconds=288*4*2*16,
        strong_budget='20ms solver-only; initialization/conversion/modeling charged to 16s wall',
        comparison='three evaluators share executable; reference IGSES is external system control')
    destination = ROOT / 'protocol.json'
    if destination.exists():
        assert json.loads(destination.read_text()) == protocol, 'Protocol changed'
    else:
        destination.write_text(json.dumps(protocol, indent=2), encoding='utf-8')
    return ids, configs, known


def one_case(index, ids, configs, known):
    cid = ids[index]
    c = r.CASES[cid]
    case = dict(c, path=str(DATA / c['path']), input=str(DATA / c['input']))
    cpu = CORES[index % len(CORES)]
    first = NAMES[index % 4:] + NAMES[:index % 4]
    for repeat, order in enumerate((first, first[::-1]), 1):
        for position, mode in enumerate(order):
            if STOP.is_set():
                return
            folder = ROOT / 'trials' / cid / ('r%d-%s' % (repeat, mode))
            record = folder / 'record.json'
            if record.exists():
                row = json.loads(record.read_text())
            else:
                cfg = configs[mode]
                row = r.run_trial(case, folder, Path(cfg['binary']), mode, repeat, cpu, cfg['env'])
                row.update(cpu=cpu, position=position, loadavg=list(os.getloadavg()),
                           binary_sha256=cfg['sha256'])
                values = dict(line.split('=',1) for line in (folder/'stdout.txt').read_text().splitlines() if '=' in line)
                for field in FIELDS:
                    if field in values:
                        row[field] = json.loads(values[field])
                record.write_text(json.dumps(row), encoding='utf-8')
            if row['status'] not in {'optimal','watchdog','solver_timeout_or_failure','timeout_feasible'}:
                STOP.set()
                raise ValueError((cid, mode, row['status']))
            with LOCK:
                r.checked_cost(known, row)
                with (ROOT / 'events.jsonl').open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps(dict(case_id=cid, mode=mode, repeat=repeat,
                                                status=row['status'], elapsed=row['elapsed']))+'\n')
            if row.get('strong_pair_stats',{}).get('errors',0):
                STOP.set()
                raise ValueError(('Strong pair bridge error', cid))
    with LOCK:
        print(index, cid, 'complete', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', help='Run one frozen input, retained in the formal batch')
    args = parser.parse_args()
    ids, configs, known = setup()
    if args.case:
        one_case(ids.index(args.case), ids, configs, known)
        return
    def worker(offset):
        try:
            for index in range(offset,len(ids),len(CORES)):
                one_case(index,ids,configs,known)
        except BaseException:
            STOP.set()
            raise
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=len(CORES)) as pool:
        list(pool.map(worker, range(len(CORES))))
    rows = [json.loads(p.read_text()) for p in sorted((ROOT/'trials').glob('*/*/record.json'))]
    assert len(rows) == 2304
    assert len({(x['case_id'],x['mode'],x['repeat']) for x in rows}) == 2304
    (ROOT/'trials.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in rows),encoding='utf-8')
    summary = dict(overall=r.summarize(rows,NAMES,ids,16), elapsed_seconds=time.monotonic()-started)
    (ROOT/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    (ROOT/'finished').write_text('complete\n',encoding='utf-8')
    print(json.dumps(summary),flush=True)


if __name__ == '__main__':
    main()
