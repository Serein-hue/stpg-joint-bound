"""Frozen experiment-only supplement: provenance, final stability and GSES.

Reuses verified evaluators. Does not edit manuscripts or tune algorithms.
Worst search reservation: 7.68 + 2.56 + 0.534 core hours; preparation separate.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import time

ROOT = Path(__file__).resolve().parent
BASE = Path.home() / 'icaps-research'
UNIFIED = BASE / 'stpg-unified-20261202-r01'
sys.path.insert(0, str(UNIFIED))
import unified as u
import auto_supplement as a
a.CORES = list(range(2, 18))

def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + '\n', encoding='utf-8')

def freeze(path, obj):
    if path.exists():
        assert json.loads(path.read_text()) == obj, 'Changed frozen protocol: ' + str(path)
    else:
        save(path, obj)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def state(stage, **extra):
    save(ROOT / 'state.json', dict(stage=stage, time=time.time(), **extra))
    print(stage, json.dumps(extra), flush=True)

def run_command(command, log, seconds, cpu=20):
    log.parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    with log.open('wb') as out:
        try:
            cp = subprocess.run(['taskset', '-c', str(cpu)] + list(map(str, command)),
                stdout=out, stderr=subprocess.STDOUT, timeout=seconds,
                env=dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1'))
            code = cp.returncode
        except subprocess.TimeoutExpired:
            code = 124
    return dict(command=list(map(str, command)), exit=code, elapsed=time.monotonic()-start)

def check_path(path):
    paths = [[tuple(map(int, x)) for x in re.findall(r'\((-?\d+),\s*(-?\d+)\)', line)]
             for line in path.read_text().splitlines()]
    paths = [p for p in paths if p]
    assert paths, 'No parsed paths: ' + str(path)
    counts = dict(vertex=0, following=0, nonlocal_move=0)
    witness = []
    prev = {}
    for t in range(max(map(len, paths))):
        current = {}
        for agent, p in enumerate(paths):
            loc = p[min(t, len(p)-1)]
            for other in current.get(loc, []):
                counts['vertex'] += 1
                if len(witness) < 8: witness.append(dict(type='vertex', t=t, agents=[other, agent], loc=loc))
            for other in prev.get(loc, []):
                if other != agent:
                    counts['following'] += 1
                    if len(witness) < 8: witness.append(dict(type='following', t=t, agents=[other, agent], loc=loc))
            current.setdefault(loc, []).append(agent)
            if t and t < len(p) and sum(abs(p[t][i]-p[t-1][i]) for i in (0,1)) > 1:
                counts['nonlocal_move'] += 1
        prev = current
    return dict(file=path.name, sha256=sha(path), agents=len(paths), counts=counts,
                one_robust=not any(counts.values()), witnesses=witness)

def audit_existing():
    groups = {}
    for name, manifest in [('random-room', u.OLD/'new-data/manifest.json'),
                            ('maze', UNIFIED/'maze-data/manifest.json')]:
        data = json.loads(manifest.read_text())
        paths = sorted({c['path'] for c in data['cases']})
        groups[name] = [check_path(Path(p)) for p in paths]
    # A small source-data check validates the parsing convention against author paths.
    first = {}
    for cid in u.r.BATCHES['main']['trial_order']:
        c = u.r.CASES[cid]
        first.setdefault(c['map'], c)
    groups['author-control'] = [check_path(u.DATA/c['path']) for c in first.values()]
    save(ROOT/'existing-path-audit.json', groups)
    return groups

def build_gses():
    out = ROOT/'gses-build'; out.mkdir(exist_ok=True)
    meta = out/'metadata.json'
    if meta.exists():
        data=json.loads(meta.read_text()); assert sha(out/'gses')==data['binary_sha256']
        return out/'gses'
    common=u.KIT/'package/source/common'
    text=(common/'search_runner.cpp').read_text()
    old='auto group_graph=graph->copy(); group_graph->make_switchable();\n  auto groups=std::make_shared<GroupManager>(group_graph,*group_graph->curr_states,"all");'
    assert text.count(old)==1
    text=text.replace(old, 'std::shared_ptr<GroupManager> groups(nullptr);')
    text=text.replace('if (!pilot::reuse_root) pilot::certify(graph,groups);', '// No strengthened evaluator in GSES.')
    old='Astar solver(limit,true,"conflict","wcg_greedy",true,true,1.0,1.0,-1,groups,0);'
    assert text.count(old)==1
    text=text.replace(old, 'Astar solver(limit,true,"default","zero",true,false,1.0,1.0,-1,groups,0);')
    runner=out/'gses_runner.cpp'; runner.write_text(text)
    author=BASE/'2026-11-01-envelope-r01/author'
    boost=author.parent/'deps/boost_1_85_0'
    cmd=['g++','-O2','-std=c++17','-I'+str(common),'-I'+str(author/'inc'),'-I'+str(boost),
         runner,common/'Astar_search.cpp',common/'heuristic_observed.cpp']
    cmd += [author/'src'/p for p in u.r.AUTHOR_FILES]
    cmd += ['-o',out/'gses']
    result=run_command(cmd,out/'compile.log',300)
    save(out/'compile-result.json',result)
    if result['exit']: raise RuntimeError('GSES build failed; inspect compile.log')
    save(meta,dict(binary_sha256=sha(out/'gses'),runner_sha256=sha(runner),command=result,
        configuration=['search','default','none','zero','true','false',1.0],
        upstream_commit=u.r.PROTOCOL['author_commit'],
        source_configuration='script/run_exps.py GBS in pinned author STPG commit',
        instrumentation='same archive output/termination instrumentation, evaluator disabled'))
    return out/'gses'

def prepare_corrected_maps():
    out=ROOT/'robust-newmaps-r02'; out.mkdir(exist_ok=True)
    manifest=out/'manifest.json'
    if manifest.exists(): return json.loads(manifest.read_text())['cases']
    archive=ROOT/'author-robust-pbs.tar.gz'
    source=ROOT/'robust-pbs-source'; source.mkdir(exist_ok=True)
    with tarfile.open(archive) as ar:
        for member in ar.getmembers():
            if not member.isfile(): continue
            relative=Path(*Path(member.name).parts[1:])
            target=(source/relative).resolve()
            assert source.resolve() in target.parents
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(ar.extractfile(member).read())
    binary=out/'pbs'
    if not binary.exists():
        author=BASE/'2026-11-01-envelope-r01/author'
        boost=author.parent/'deps/boost_1_85_0'
        libraries=sorted((u.OLD/'build/boost-program-options').glob('*/src/*.cpp'))
        assert libraries
        cmd=['g++','-O2','-std=c++14','-I'+str(source/'inc'),'-I'+str(boost)]
        cmd+=sorted((source/'src').glob('*.cpp'))+libraries+['-o',binary]
        result=run_command(cmd,out/'pbs-build.log',360)
        save(out/'pbs-build.json',result)
        if result['exit']: raise RuntimeError('Pinned robust PBS build failed')
    # Preserve exactly the previous map/scenario/scale coverage, including Maze.
    specs=[('random-32-32-20',[1,2]),('room-32-32-4',[1,2]),('maze-32-32-2',[1,2,3,4])]
    protocol=dict(maps=specs,agents=[40,60],probabilities=[.002,.01,.03],snapshots=2,
        k_robust=1,low_level_sipp=False,root_seed=20261202,path_seconds=60,expected=96,no_replacement=True,
        pbs_commit='f1e08e104c0cb575d6f9ed8b26344c0b982f422d',
        pbs_archive_sha256=sha(archive),pbs_binary_sha256=sha(binary),
        delay_generator_sha256=sha(u.OLD/'build/seeded-generate'))
    freeze(out/'selection.json',protocol)
    cases=[]; preparation=[]
    for map_name, scenes in specs:
        asset=UNIFIED/'maze-data' if map_name.startswith('maze') else u.OLD/'new-data'
        map_file=asset/(map_name+'.map'); assert map_file.exists()
        for scene in scenes:
            scenario=asset/(map_name+'-random-%d.scen'%scene); assert scenario.exists()
            for agents in (40,60):
                identity='%s-i%d-n%d'%(map_name,scene,agents)
                path=out/(identity+'.path'); log=out/(identity+'-pbs.json')
                if log.exists(): result=json.loads(log.read_text())
                else:
                    result=run_command([binary,'-m',map_file,'-a',scenario,'-k',agents,'-t',60,
                        '--kRobust',1,'--sipp',0,'--outputPaths',path],out/(identity+'-pbs.log'),60)
                    save(log,result)
                preparation.append(result)
                if result['exit'] or not path.exists(): continue
                checked=check_path(path); save(out/(identity+'-path-check.json'),checked)
                if not checked['one_robust']: raise RuntimeError('Pinned PBS output failed independent 1-robust check')
                for probability in (.002,.01,.03):
                    key=identity+'-p'+str(probability); sit=out/key; sit.mkdir(exist_ok=True)
                    seed=int.from_bytes(hashlib.sha256(('20261202|'+key).encode()).digest()[:4],'big')%(2**32-98)
                    log=out/(key+'-generate.json')
                    if log.exists(): result=json.loads(log.read_text())
                    else:
                        result=run_command([u.OLD/'build/seeded-generate',path,2,probability,10,20,sit,seed],out/(key+'-generate.log'),30)
                        save(log,result)
                    preparation.append(result)
                    for snapshot in (0,1):
                        inp=sit/(path.stem+'_sit_%d.json'%snapshot)
                        if inp.exists(): cases.append(dict(case_id='r1-'+key+'-s%d'%snapshot,map=map_name,
                            agents=agents,instance=scene,delay_probability=probability,situation=snapshot,
                            seed=seed+97*snapshot,path=str(path),input=str(inp),
                            path_sha256=sha(path),input_sha256=sha(inp),map_sha256=sha(map_file),
                            scenario_sha256=sha(scenario),k_robust=1))
    save(manifest,dict(expected=96,available=len(cases),cases=cases,preparation=preparation,
        freeze='source paths checked before any rescheduling feedback; no failed inputs replaced'))
    return cases

def main():
    assert __debug__
    ROOT.mkdir(exist_ok=True)
    state('setup')
    # Reuse the frozen environment literally; a new SSH login can have a different PATH.
    protocol=json.loads((UNIFIED/'protocol.json').read_text())
    ids,configs=protocol['ids'],protocol['configs']
    u.r.verify_package()
    known,_=u.r.verify_archive()
    for config in configs.values():
        assert sha(Path(config['binary']))==config['sha256']
    for name,(_,digest) in u.r.input_files().items():
        assert sha(u.DATA/name)==digest
    audit_existing()
    rows=[json.loads(s) for s in (UNIFIED/'trials.jsonl').read_text().splitlines()]
    candidates={r['case_id'] for r in rows if r['status']=='optimal' and 12<=r['elapsed']<=16}
    critical=sorted(candidates,key=lambda x:hashlib.sha256(x.encode()).hexdigest())[:12]
    freeze(ROOT/'critical-selection.json',dict(source_sha256=sha(UNIFIED/'trials.jsonl'),ids=critical,
        rule='any of four modes has a successful 12-16s run; SHA256(case_id) order; at most 12'))
    def cases_for(chosen):
        return [dict(u.r.CASES[cid],path=str(u.DATA/u.r.CASES[cid]['path']),
            input=str(u.DATA/u.r.CASES[cid]['input'])) for cid in chosen]
    gses=build_gses()
    baseline=dict(binary=str(gses),sha256=sha(gses),env=configs['reference']['env'])
    baseline['env']=dict(baseline['env'],PILOT_MODE='0',BOUND_POLICY='cheap',LAZY_BOUND='0')
    # Map preparation uses CPU20, disjoint from all timed comparisons on CPU2-17.
    with ThreadPoolExecutor(max_workers=1) as preparation:
        future=preparation.submit(prepare_corrected_maps)
        state('final-configuration-stability',inputs=len(critical))
        a.stage(u,str(ROOT/'critical-final'),cases_for(critical),
                {k:configs[k] for k in ('reference','joint')},5,known)
        state('external-gses',inputs=288)
        a.stage(u,str(ROOT/'external-gses'),cases_for(ids),
                dict(gses=baseline,reference=configs['reference'],joint=configs['joint']),2,known)
        state('wait-for-frozen-newmaps')
        cases=future.result()
    state('corrected-newmaps',available=len(cases))
    if not cases: raise RuntimeError('No valid generated inputs; keep preparation failures')
    a.stage(u,str(ROOT/'newmaps-r2'),cases,{k:configs[k] for k in ('reference','pair','joint')},2,known)
    state('complete')
    (ROOT/'finished').write_text('complete\n')

if __name__=='__main__':
    try:main()
    except BaseException as error:
        state('failed',error=type(error).__name__,message=str(error))
        raise
