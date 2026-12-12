"""Run the three component configurations over the original, frozen 288 inputs."""

import fcntl
import json
import os
from pathlib import Path
import sys
import time
import traceback


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'components-288'
TOTAL_TRIALS = 288 * 3 * 2


def state(status, **fields):
    payload = dict(status=status, expected_trials=TOTAL_TRIALS, **fields)
    temporary = ROOT / 'state.pending.json'
    temporary.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
    temporary.replace(ROOT / 'state.json')
    print(json.dumps(payload), flush=True)


def preserve_interrupted_trials():
    """Keep incomplete attempts out of the way of the archived run_trial helper."""
    for folder in sorted((RESULTS / 'trials').glob('*/*')):
        if not folder.is_dir() or (folder / 'record.json').is_file():
            continue
        target = ROOT / 'interrupted' / str(time.time_ns()) / folder.parent.name / folder.name
        target.parent.mkdir(parents=True)
        folder.rename(target)


def run():
    import auto_supplement as ablation
    import unified as main_batch

    state('preparing')
    ablation.ROOT = ROOT
    main_batch.ROOT = ROOT / 'bootstrap'
    main_batch.ROOT.mkdir(exist_ok=True)
    ids, upstream, known = main_batch.setup()
    if len(ids) != 288 or len(set(ids)) != 288:
        raise RuntimeError('The original main manifest must contain 288 unique inputs')

    cases = []
    for case_id in ids:
        case = main_batch.r.CASES[case_id]
        reference = main_batch.DATA / 'references' / case_id / 'graphs.json'
        if not ablation.valid_graph(reference)['valid']:
            raise RuntimeError(f'Unexpected invalid reference in frozen main set: {case_id}')
        cases.append(dict(case, path=str(main_batch.DATA / case['path']),
                          input=str(main_batch.DATA / case['input'])))

    binary = ablation.build_ablation(main_batch)
    digest = ablation.sha(binary)
    env = upstream['joint']['env']
    if env.get('LAZY_BOUND') != '1' or env.get('CUT_MODE') != '1':
        raise RuntimeError('Unexpected settings in the archived full Joint configuration')
    configs = {
        'full': dict(binary=str(binary), sha256=digest, env=env),
        'no_zero_screen': dict(binary=str(binary), sha256=digest,
                               env=dict(env, DISABLE_ZERO_GROUP_SCREEN='1')),
        'no_cut': dict(binary=str(binary), sha256=digest, env=dict(env, CUT_MODE='0')),
    }
    ablation.verify_profiles(main_batch, binary, configs, cases)
    preserve_interrupted_trials()
    state('running', inputs=len(cases), configurations=list(configs), repeats=2,
          binary_sha256=digest, cores=ablation.CORES)
    summary = ablation.stage(main_batch, RESULTS.name, cases, configs, 2, known)
    for mode in configs:
        entry = summary[mode]
        if entry['inputs'] != 288 or entry['trials'] != 576:
            raise RuntimeError(f'Unexpected result count for {mode}: {entry}')
    state('complete', completed_trials=TOTAL_TRIALS, summary=summary)


def main():
    with (ROOT / 'run.lock').open('a', encoding='utf-8') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit('This queue already holds the run lock')
        try:
            run()
        except Exception as error:
            state('failed', error=repr(error))
            traceback.print_exc()
            raise SystemExit(1)


if __name__ == '__main__':
    main()
