"""One bounded, resumable experiment queue, executed entirely on the CPU server."""
import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parent
MAP='maze-32-32-2'
CORES=list(range(2,10))
LOCK=threading.Lock()
STOP=threading.Event()

def save(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def fetch_assets():
    assets=ROOT/'supplement-assets';assets.mkdir(exist_ok=True)
    sources=[]
    for suffix in ('.map.zip','.map-scen-random.zip'):
        url='https://movingai.com/benchmarks/mapf/'+MAP+suffix
        target=assets/(MAP+suffix)
        if not target.exists():
            req=urllib.request.Request(url,headers={'User-Agent':'STPG-research/1.0'})
            with urllib.request.urlopen(req,timeout=30) as stream:payload=stream.read()
            # ZIP integrity is checked before keeping the download.
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:assert archive.testzip() is None
            target.write_bytes(payload)
        sources.append(dict(url=url,file=target.name,sha256=sha(target),bytes=target.stat().st_size))
    save(assets/'sources.json',sources)
    print(json.dumps(sources),flush=True)

def command(args,log,seconds,cpu=20):
    log.parent.mkdir(parents=True,exist_ok=True)
    start=time.monotonic()
    with log.open('wb') as stream:
        try:
            result=subprocess.run(['taskset','-c',str(cpu)]+list(map(str,args)),
                stdout=stream,stderr=subprocess.STDOUT,timeout=seconds,
                env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1'))
            return dict(command=list(map(str,args)),exit=result.returncode,elapsed=time.monotonic()-start)
        except subprocess.TimeoutExpired:
            return dict(command=list(map(str,args)),exit=None,elapsed=time.monotonic()-start,status='preparation_timeout')

def freeze(path,protocol):
    if path.exists():assert json.loads(path.read_text())==protocol, 'Frozen protocol changed: '+str(path)
    else:save(path,protocol)

def build_ablation(u):
    build=ROOT/'ablation-build';build.mkdir(exist_ok=True)
    meta=build/'metadata.json'
    if meta.exists():
        info=json.loads(meta.read_text());assert sha(build/'search')==info['binary_sha256']
        for n,h in info['source_sha256'].items():assert sha(build/'code'/n)==h
        return build/'search'
    original=json.loads((u.OLD/'build/metadata.json').read_text())
    code=build/'code'
    shutil.copytree(u.OLD/'build/code',code,dirs_exist_ok=True)
    kernel=code/'indexed_kernel.h';text=kernel.read_text()
    old='if(fclear||bclear)continue;gate_retained++;kept++;'
    assert text.count(old)==1
    text=text.replace('using namespace search_kernel;',
        'using namespace search_kernel;\ninline const bool disable_zero_group_screen=std::getenv("DISABLE_ZERO_GROUP_SCREEN")!=nullptr;')
    text=text.replace(old,'if(!disable_zero_group_screen&&(fclear||bclear))continue;gate_retained++;kept++;')
    # This capture-only check historically rejected the virtual root parent.
    # Removing it affects ROOT_PROFILE_PATH diagnostics only, never timed search.
    text=text.replace('if(node&&node->parent)std::exit(43);','')
    kernel.write_text(text)
    cmd=[str(x).replace(str(u.OLD/'build/code'),str(code)) for x in original['command']]
    assert '-o' in cmd
    cmd[cmd.index('-o')+1]=str(build/'search')
    result=command(cmd,build/'compile.log',300)
    if result['exit']!=0:raise RuntimeError('Ablation compilation failed: '+str(build/'compile.log'))
    info=dict(command=result,binary_sha256=sha(build/'search'),
              source_sha256={p.name:sha(p) for p in code.iterdir() if p.is_file()},
              changes='one environment-controlled zero-group screen; root capture guard corrected only for diagnostics')
    save(meta,info)
    return build/'search'

def verify_profiles(u,binary,configs,cases):
    out=ROOT/'ablation-profile-check'
    if (out/'passed.json').exists():return
    case=next(c for c in cases if c['case_id'].startswith('warehouse'))
    profiles={};records=[]
    for mode in ('full','no_zero_screen'):
        folder=out/mode;folder.mkdir(parents=True,exist_ok=True)
        file=folder/'profile.json';env=dict(configs[mode]['env'],ROOT_PROFILE_PATH=str(file))
        code,elapsed,timeout=u.r.limited_process(['taskset','-c','20',str(binary),case['path'],case['input'],'16'],folder,env,16)
        records.append(dict(mode=mode,exit=code,elapsed=elapsed,timeout=timeout))
        assert code==42 and file.exists() and not timeout, 'Root profile capture failed'
        p=json.loads(file.read_text())
        profiles[mode]=dict(K=p['K'],groups=sorted(
            [g for g in p['groups'] if any(g['F']) and any(g['B'])],key=lambda g:g['id']))
    assert profiles['full']==profiles['no_zero_screen'], 'Zero-group screening changes retained profiles'
    save(out/'passed.json',dict(case_id=case['case_id'],records=records,
         equal_after_removing_free_direction_groups=True,groups=len(profiles['full']['groups'])))

def valid_graph(file):
    graph=json.loads(file.read_text());n=graph['vertices']
    adj=[[] for _ in range(n)];degree=[0]*n
    for a,b in {(e[0],e[1]) for key in ('root_edges','full_edges') for e in graph[key]}:
        adj[a].append(b);degree[b]+=1
    queue=deque(i for i,d in enumerate(degree) if d==0);visited=0
    while queue:
        a=queue.popleft();visited+=1
        for b in adj[a]:
            degree[b]-=1
            if not degree[b]:queue.append(b)
    return dict(valid=visited==n,vertices=n,topologically_visited=visited,reference_sha256=sha(file))

def prepare_maze(u):
    out=ROOT/'maze-data';out.mkdir(exist_ok=True)
    manifest=out/'manifest.json'
    if manifest.exists():return json.loads(manifest.read_text())['cases']
    selection=dict(map=MAP,scenarios=[1,2,3,4],robots=[40,60],probabilities=[.002,.01,.03],snapshots=2,
        root_seed=20261202,path_seconds=60,expected=48,no_replacement=True,
        generator_sha256=sha(u.OLD/'build/seeded-generate'),pbs_sha256=sha(u.OLD/'build/pbs/pbs'))
    freeze(out/'selection.json',selection)
    assets=ROOT/'supplement-assets'
    for record in json.loads((assets/'sources.json').read_text()):assert sha(assets/record['file'])==record['sha256']
    with zipfile.ZipFile(assets/(MAP+'.map.zip')) as archive:
        member=next(n for n in archive.namelist() if n.endswith(MAP+'.map'))
        (out/(MAP+'.map')).write_bytes(archive.read(member))
    records=[];cases=[]
    with zipfile.ZipFile(assets/(MAP+'.map-scen-random.zip')) as archive:
        for instance in selection['scenarios']:
            filename=MAP+'-random-%d.scen'%instance
            member=next(n for n in archive.namelist() if n==filename or n.endswith('/'+filename))
            scenario=out/filename;scenario.write_bytes(archive.read(member))
            for agents in selection['robots']:
                identity=MAP+'-i%d-n%d'%(instance,agents);path=out/(identity+'.path')
                log=out/(identity+'-pbs.json')
                if log.exists():result=json.loads(log.read_text())
                else:
                    result=command([u.OLD/'build/pbs/pbs','-m',out/(MAP+'.map'),'-a',scenario,'-k',agents,'-t','60','--outputPaths',path],out/(identity+'-pbs.log'),60)
                    save(log,result)
                records.append(result)
                if result['exit']!=0 or not path.exists():continue
                for probability in selection['probabilities']:
                    key=identity+'-p'+str(probability);sit=out/key;sit.mkdir(exist_ok=True)
                    seed=int.from_bytes(hashlib.sha256(('20261202|'+key).encode()).digest()[:4],'big')%(2**32-98)
                    log=out/(key+'-generate.json')
                    if log.exists():result=json.loads(log.read_text())
                    else:
                        result=command([u.OLD/'build/seeded-generate',path,2,probability,10,20,sit,seed],out/(key+'-generate.log'),30)
                        save(log,result)
                    records.append(result)
                    for snapshot in (0,1):
                        inp=sit/(path.stem+'_sit_%d.json'%snapshot)
                        if inp.exists():cases.append(dict(case_id=key+'-s%d'%snapshot,map=MAP,agents=agents,instance=instance,
                            delay_probability=probability,situation=snapshot,seed=seed+97*snapshot,
                            path=str(path),input=str(inp),path_sha256=sha(path),input_sha256=sha(inp),
                            map_sha256=sha(out/(MAP+'.map')),scenario_sha256=sha(scenario)))
    save(manifest,dict(expected=48,available=len(cases),cases=cases,preparation=records,
                      freeze='before any rescheduling performance feedback; no replacements'))
    return cases

def stage(u,name,cases,configs,repeats,known):
    base=ROOT/name;base.mkdir(exist_ok=True)
    if (base/'finished').exists():return json.loads((base/'summary.json').read_text())
    # All inputs receive the identical original-TPG legality check before timed search.
    references=base/'references';allowed=[];legality=[]
    for i,c in enumerate(cases):
        for kind in ('path','input'):assert sha(Path(c[kind]))==c[kind+'_sha256']
        folder=references/c['case_id']
        if not (folder/'graphs.json').exists():
            if c['case_id'] in u.r.CASES:
                folder.mkdir(parents=True,exist_ok=True)
                shutil.copy2(u.DATA/'references'/c['case_id']/'graphs.json',folder/'graphs.json')
            else:u.r.generate_reference(c,folder,u.OLD/'build/reference',20,dict(PATH=os.environ['PATH']))
        result=dict(case_id=c['case_id'],**valid_graph(folder/'graphs.json'));legality.append(result)
        if result['valid']:allowed.append((i,c))
    save(base/'input-legality.json',legality)
    names=list(configs)
    freeze(base/'protocol.json',dict(cases=cases,configs=configs,repeats=repeats,cores=CORES,
        seconds=16,memory_gib=8,valid_ids=[c['case_id'] for _,c in allowed],
        order='cyclic by original input index, reversed on even repetition',
        reservation_core_seconds=len(cases)*len(names)*repeats*16))
    u.r.validate_graph.q=references
    def worker(offset):
        try:
            for i,c in allowed:
                if i%len(CORES)!=offset:continue
                first=names[i%len(names):]+names[:i%len(names)]
                for rep in range(1,repeats+1):
                    order=first if rep%2 else first[::-1]
                    for pos,mode in enumerate(order):
                        if STOP.is_set():return
                        folder=base/'trials'/c['case_id']/('r%d-%s'%(rep,mode));record=folder/'record.json'
                        if record.exists():row=json.loads(record.read_text())
                        else:
                            conf=configs[mode]
                            row=u.r.run_trial(c,folder,Path(conf['binary']),mode,rep,CORES[offset],conf['env'])
                            row.update(cpu=CORES[offset],position=pos,binary_sha256=conf['sha256'],loadavg=list(os.getloadavg()))
                            save(record,row)
                        if row['status'] not in {'optimal','watchdog','solver_timeout_or_failure','timeout_feasible'}:
                            raise ValueError((name,c['case_id'],mode,row['status']))
                        with LOCK:u.r.checked_cost(known,row)
                with LOCK:print(name,i,c['case_id'],'complete',flush=True)
        except BaseException:
            STOP.set();raise
    with ThreadPoolExecutor(max_workers=len(CORES)) as pool:list(pool.map(worker,range(len(CORES))))
    rows=[json.loads(p.read_text()) for p in sorted((base/'trials').glob('*/*/record.json'))]
    assert len(rows)==len(allowed)*len(names)*repeats
    (base/'trials.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
    summary={}
    for mode in names:
        sample=[r for r in rows if r['mode']==mode]
        solved=sum(all(r['status']=='optimal' for r in sample if r['case_id']==c['case_id']) for _,c in allowed)
        summary[mode]=dict(inputs=len(allowed),solved_all=solved,trials=len(sample),
            mean_capped_seconds=sum(r['elapsed'] if r['status']=='optimal' else 16 for r in sample)/len(sample) if sample else None)
    save(base/'summary.json',summary);(base/'finished').write_text('complete\n')
    return summary

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--fetch-assets',action='store_true')
    parser.add_argument('--prepare-only',action='store_true');args=parser.parse_args()
    if args.fetch_assets:fetch_assets();return
    sys.path.insert(0,str(ROOT));import unified as u
    deadline=time.monotonic()+7200
    while not (ROOT/'finished').exists():
        if time.monotonic()>deadline:raise TimeoutError('Prior batch did not complete within two hours')
        text=(ROOT/'run.log').read_text() if (ROOT/'run.log').exists() else ''
        if 'Traceback (most recent call last)' in text:raise RuntimeError('Prior batch failed; inspect run.log')
        time.sleep(15)
    _,configs,known=u.setup()
    subprocess.run([sys.executable,str(ROOT/'summarize_unified.py'),str(ROOT)],check=True)
    save(ROOT/'queue-state.json',dict(stage='prepare',status='running',script_sha256=sha(Path(__file__))))
    binary=build_ablation(u)
    env=configs['joint']['env'];digest=sha(binary)
    ablations=dict(full=dict(binary=str(binary),sha256=digest,env=env),
        no_zero_screen=dict(binary=str(binary),sha256=digest,env=dict(env,DISABLE_ZERO_GROUP_SCREEN='1')),
        no_cut=dict(binary=str(binary),sha256=digest,env=dict(env,CUT_MODE='0')))
    selected=json.loads((u.OLD/'strong-pair-48.json').read_text())['cases']
    cases=[dict(c,path=str(u.DATA/c['path']),input=str(u.DATA/c['input'])) for c in selected]
    verify_profiles(u,binary,ablations,cases)
    # Preparation of new inputs is frozen before any supplemental performance measurements.
    maze=prepare_maze(u)
    if args.prepare_only:
        save(ROOT/'queue-state.json',dict(stage='prepared',status='ready',maze_inputs=len(maze)));return
    outcomes={};failures=[]
    for name,inputs,modes,reps in [('efficiency-48',cases,ablations,2),
            ('maze-validation',maze,{k:configs[k] for k in ('reference','pair','joint')},3)]:
        save(ROOT/'queue-state.json',dict(stage=name,status='running',failures=failures))
        try:outcomes[name]=stage(u,name,inputs,modes,reps,dict(known))
        except Exception as error:
            STOP.clear();failures.append(dict(stage=name,error=repr(error)))
            save(ROOT/name/'failure.json',failures[-1])
            # An independent stage can continue, but no affected performance claim is emitted.
    save(ROOT/'queue-state.json',dict(stage='finished',status='failed' if failures else 'complete',outcomes=outcomes,failures=failures))
    (ROOT/'queue-finished').write_text('failed\n' if failures else 'complete\n')
    package=ROOT/'supplement-results.tar.gz'
    with tarfile.open(package,'w:gz') as archive:
        for p in ROOT.rglob('*'):
            rel=p.relative_to(ROOT)
            if not p.is_file() or p==package:continue
            if rel.parts[0]=='ablation-build' and 'code' not in rel.parts and p.name!='metadata.json':continue
            if p.suffix in ('.json','.jsonl','.csv','.md','.py','.log','.txt','.path','.map','.scen'):
                archive.add(p,arcname=str(rel))
    print(json.dumps(dict(outcomes=outcomes,failures=failures)),flush=True)

if __name__=='__main__':
    try:main()
    except BaseException as error:
        if '--fetch-assets' not in sys.argv:save(ROOT/'queue-state.json',dict(stage='setup',status='failed',error=repr(error)))
        raise
