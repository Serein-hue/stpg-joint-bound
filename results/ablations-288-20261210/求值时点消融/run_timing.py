"""Run the two evaluation timings over the original, frozen 288 inputs."""

import fcntl
import json
import os
from pathlib import Path
import sys
import time
import traceback


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'evaluation-timing-288'
TOTAL_TRIALS = 288 * 2 * 2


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


def build_timing(ablation, main_batch):
    import shutil

    base = ablation.build_ablation(main_batch)
    original = base.parent / 'code'
    destination = ROOT / 'timing-build'
    source = destination / 'code'
    shutil.copytree(original, source, dirs_exist_ok=True)
    file = source / 'Astar_search.cpp'
    content = file.read_text()
    early = '  if(!lazy_dispatch::enabled)pilot::bound(graph,longest_path_lengths,reverse_longest_path_lengths,group_manager,g,h,init_cost);\n'
    before_push = '    lazy_dispatch::generated(child_node.get());'
    assert content.count(early) == content.count(before_push) == 1
    content = content.replace(early, '').replace(before_push, '''    if (!lazy_dispatch::enabled) {
      pilot::bound(child_node->graph, child_node->longest_path_lengths,
                   child_node->reverse_longest_path_lengths, group_manager,
                   child_node->g, child_node->h, init_cost, child_node.get());
      child_node->f = child_node->g + child_node->h;
      if (child_node->f >= init_cost) return;
    }
''' + before_push)
    file.write_text(content)
    metadata = json.loads((base.parent / 'metadata.json').read_text())
    binary = destination / 'search'
    cmd = [arg.replace(str(original), str(source)) for arg in metadata['command']['command']]
    cmd[cmd.index('-o') + 1] = str(binary)
    result = ablation.command(cmd, destination / 'compile.log', 300)
    if result['exit'] != 0:
        raise RuntimeError('Timing build failed')
    (destination / 'metadata.json').write_text(json.dumps(dict(
        command=result, binary_sha256=ablation.sha(binary),
        source_sha256={p.name: ablation.sha(p) for p in source.iterdir() if p.is_file()})))
    return binary


def verify_timing(u, binary, configs, cases, known):
    case = next(c for c in cases if c['case_id'] == 'warehouse-10-20-10-2-1-i14-n110-p002-s0')
    u.r.validate_graph.q = u.DATA / 'references'
    for mode, conf in configs.items():
        folder = ROOT / 'timing-smoke' / str(time.time_ns())
        row = u.r.run_trial(case, folder, binary, mode, 1, 2, conf['env'])
        assert row['status'] == 'optimal' and row['validation']['valid'], row
        assert row['pilot_stats']['calls'] > 0 and row['pilot_stats']['certified'], row
        assert row['lazy_stats']['enabled'] == (mode == 'lazy'), row
        u.r.checked_cost(known, row)
        print(json.dumps(dict(smoke=mode, cost=row['cost'], calls=row['pilot_stats']['calls'])), flush=True)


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

    binary = build_timing(ablation, main_batch)
    digest = ablation.sha(binary)
    env = upstream['joint']['env']
    if env.get('LAZY_BOUND') != '1' or env.get('CUT_MODE') != '1':
        raise RuntimeError('Unexpected settings in the archived full Joint configuration')
    configs = {
        'lazy': dict(binary=str(binary), sha256=digest, env=env),
        'eager': dict(binary=str(binary), sha256=digest, env=dict(env, LAZY_BOUND='0')),
    }
    verify_timing(main_batch, binary, configs, cases, known)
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
