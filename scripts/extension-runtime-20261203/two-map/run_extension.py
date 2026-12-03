"""Bounded two-map check using the existing frozen server evaluators."""
import csv
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
BASE = Path.home() / 'icaps-research'
PREVIOUS = BASE / 'stpg-experiment-audit-20261202-r01'
spec = importlib.util.spec_from_file_location('previous_campaign', PREVIOUS / 'campaign_revision2.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
c.a.ROOT = ROOT
c.a.CORES = list(range(2, 10))
MAPS = ['den520d', 'warehouse-20-40-10-2-1']


def state(stage, **extra):
    c.save(ROOT / 'state.json', dict(stage=stage, time=time.time(), **extra))
    print(stage, json.dumps(extra), flush=True)


def assets():
    folder = ROOT / 'assets'
    folder.mkdir(exist_ok=True)
    records = []
    for name in MAPS:
        for suffix in ['.map.zip', '.map-scen-random.zip']:
            url = 'https://movingai.com/benchmarks/mapf/' + name + suffix
            file = folder / (name + suffix)
            if not file.exists():
                request = urllib.request.Request(url, headers={'User-Agent': 'STPG-research/1.0'})
                with urllib.request.urlopen(request, timeout=45) as response:
                    payload = response.read()
                with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                    if archive.testzip() is not None:
                        raise ValueError('Invalid benchmark archive')
                file.write_bytes(payload)
            records.append(dict(url=url, sha256=c.sha(file), bytes=file.stat().st_size))
    c.freeze(folder / 'sources.json', records)
    return folder


def prepare():
    folder = ROOT / 'data'
    folder.mkdir(exist_ok=True)
    manifest = folder / 'manifest.json'
    if manifest.exists():
        return json.loads(manifest.read_text())['cases']
    source = assets()
    pbs = PREVIOUS / 'robust-newmaps-r02/pbs'
    generator = c.u.OLD / 'build/seeded-generate'
    selection = dict(maps=MAPS, scenarios=[1, 2], agents=[60, 100, 140],
                     probabilities=[.002, .01, .03], snapshots=2, root_seed=20261203,
                     pbs_seconds=60, k_robust=1, sipp=0, expected=72,
                     pbs_sha256=c.sha(pbs), generator_sha256=c.sha(generator))
    c.freeze(ROOT / 'selection.json', selection)
    cases, preparation = [], []
    for name in MAPS:
        map_file = folder / (name + '.map')
        with zipfile.ZipFile(source / (name + '.map.zip')) as archive:
            member = next(n for n in archive.namelist() if n.endswith(name + '.map'))
            map_file.write_bytes(archive.read(member))
        with zipfile.ZipFile(source / (name + '.map-scen-random.zip')) as archive:
            for scene in selection['scenarios']:
                filename = name + '-random-%d.scen' % scene
                member = next(n for n in archive.namelist() if n == filename or n.endswith('/' + filename))
                scenario = folder / filename
                scenario.write_bytes(archive.read(member))
                for agents in selection['agents']:
                    identity = '%s-i%d-n%d' % (name, scene, agents)
                    state('preparing-path', identity=identity)
                    path = folder / (identity + '.path')
                    result_file = folder / (identity + '-pbs.json')
                    if result_file.exists():
                        result = json.loads(result_file.read_text())
                    else:
                        result = c.run_command([pbs, '-m', map_file, '-a', scenario, '-k', agents,
                            '-t', 60, '--kRobust', 1, '--sipp', 0, '--outputPaths', path],
                            folder / (identity + '-pbs.log'), 60)
                        c.save(result_file, result)
                    preparation.append(dict(identity=identity, **result))
                    if result['exit'] or not path.exists():
                        continue
                    checked = c.check_path(path)
                    c.save(folder / (identity + '-path-check.json'), checked)
                    if not checked['one_robust']:
                        raise ValueError('Independent path check failed: ' + identity)
                    for probability in selection['probabilities']:
                        key = identity + '-p' + str(probability)
                        sit = folder / key
                        sit.mkdir(exist_ok=True)
                        seed = int.from_bytes(hashlib.sha256(('20261203|' + key).encode()).digest()[:4], 'big') % (2**32 - 98)
                        log = folder / (key + '-generate.json')
                        if log.exists():
                            result = json.loads(log.read_text())
                        else:
                            result = c.run_command([generator, path, 2, probability, 10, 20, sit, seed],
                                                   folder / (key + '-generate.log'), 30)
                            c.save(log, result)
                        preparation.append(dict(identity=key, **result))
                        if result['exit']:
                            continue
                        for snapshot in [0, 1]:
                            inp = sit / (path.stem + '_sit_%d.json' % snapshot)
                            if inp.exists():
                                cases.append(dict(case_id=key + '-s%d' % snapshot, map=name,
                                    agents=agents, instance=scene, delay_probability=probability,
                                    situation=snapshot, seed=seed + 97*snapshot,
                                    path=str(path), input=str(inp), path_sha256=c.sha(path),
                                    input_sha256=c.sha(inp), map_sha256=c.sha(map_file),
                                    scenario_sha256=c.sha(scenario), k_robust=1))
    c.save(manifest, dict(expected=72, available=len(cases), cases=cases,
                         preparation=preparation, no_replacement=True))
    return cases


def main():
    state('verify-frozen-binaries')
    prior = json.loads((c.UNIFIED / 'protocol.json').read_text())
    configs = {m: prior['configs'][m] for m in ['reference', 'pair', 'strong', 'joint']}
    # Reuse the resolved server environment from the already completed map runs.
    map_prior = json.loads((PREVIOUS / 'newmaps-r2/protocol.json').read_text())
    for mode in ['pair', 'strong', 'joint']:
        configs[mode]['env'] = dict(configs[mode]['env'])
        configs[mode]['env']['PYTHONHOME'] = map_prior['configs']['joint']['env']['PYTHONHOME']
    for config in configs.values():
        if c.sha(Path(config['binary'])) != config['sha256']:
            raise ValueError('Frozen binary mismatch')
    solver = c.u.OLD / 'strong_pair.py'
    if c.sha(solver) != prior['solver_sha256']:
        raise ValueError('Frozen strong-pair solver mismatch')
    cases = prepare()
    state('data-frozen', available=len(cases))
    if not cases:
        state('no-prepared-inputs')
        return
    known, _ = c.u.r.verify_archive()
    c.a.stage(c.u, 'search', cases, configs, 2, known)
    rows = [json.loads(line) for line in (ROOT / 'search/trials.jsonl').read_text().splitlines()]
    table = []
    for name in ['All'] + MAPS:
        for mode in configs:
            selected = [r for r in rows if r['mode'] == mode and
                        (name == 'All' or r['case_id'].startswith(name + '-'))]
            by_input = {}
            for row in selected:
                by_input.setdefault(row['case_id'], []).append(row)
            solved = sum(len(v) == 2 and all(t['status'] == 'optimal' for t in v)
                         for v in by_input.values())
            mean = sum(min(r['elapsed'], 16) if r['status'] == 'optimal' else 16
                       for r in selected) / len(selected) if selected else None
            table.append(dict(map=name, mode=mode, inputs=len(by_input), solved=solved,
                              trials=len(selected), capped_mean_seconds=mean))
    c.save(ROOT / 'results.json', table)
    with (ROOT / 'table.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    state('complete', records=len(rows), results=table)


if __name__ == '__main__':
    try:
        main()
    except BaseException as error:
        state('failed', error=type(error).__name__, message=str(error))
        raise
