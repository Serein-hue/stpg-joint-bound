"""Build publication tables from one row per trial. Run without arguments to replay."""
import argparse,csv,gzip,json,statistics
from pathlib import Path
from collections import defaultdict,Counter

here=Path(__file__).resolve().parent
data=here/'data'
def write(name,rows):
    with (data/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def read(path):
    with (gzip.open if path.suffix=='.gz' else open)(path,'rt',encoding='utf-8') as f:
        return [json.loads(l) for l in f if l.strip()]
def load_archives(repo,supp):
    source=dict(main=repo/'experiments/2026-11-20-STPG主测试/results/trials.jsonl',
                bound=repo/'experiments/2026-11-24-STPG下界与调用消融/results/bound.jsonl.gz',
                policy=repo/'experiments/2026-11-24-STPG四配置调用对照/results/full/trials.jsonl')
    for tag in ['strong-48','critical','newmaps']:
        source[tag]=supp/tag/'trials.jsonl'
    if (here/'direct-results/trials.jsonl').exists():source['direct']=here/'direct-results/trials.jsonl'
    with (repo/'data/2026-11-20-STPG主测试集/cases.csv').open(encoding='utf-8-sig') as f:
        info={x['case_id']:x for x in csv.DictReader(f)}
    result=[]
    for batch,p in source.items():
        for x in read(p):
            case=x['case_id']; m=info.get(case,{})
            result.append(dict(batch=batch,case=case,path_group='/'.join(str(m.get(k,'')) for k in ['map','instance','agents']),
                               map=m.get('map',''),mode=x['mode'],repeat=x['repeat'],status=x['status'],seconds=x['elapsed'],
                               verified=int(x.get('validation',{}).get('valid') is True),cost=x.get('cost',''),
                               expanded=x.get('stats',{}).get('explored_node','')))
    write('trial-measurements.csv',result)
def summarize():
    groups=defaultdict(list)
    with (data/'trial-measurements.csv').open() as f:
        for x in csv.DictReader(f):groups[x['batch'],x['mode'],x['case']].append(x)
    events=[]; buckets=defaultdict(list); known={}; lookup={}
    for (batch,mode,cid),rs in groups.items():
        n={'strong-48':2,'critical':5,'newmaps':3}.get(batch,2)
        assert sorted(int(r['repeat']) for r in rs)==list(range(1,n+1))
        times=[]; statuses=[]
        for r in rs:
            ok=r['status']=='optimal'
            if ok:
                assert r['verified']=='1' and float(r['seconds'])<=16
                assert known.setdefault(cid,float(r['cost']))==float(r['cost'])
            times.append(float(r['seconds']) if ok else 16)
            statuses.append(ok)
        finish=max(times) if all(statuses) else ''
        events.append(dict(batch=batch,mode=mode,case=cid,both_by_s=finish))
        buckets[batch,mode].append((all(statuses),statistics.mean(times)))
        lookup[batch,mode,cid]=(all(statuses),statistics.mean(times),rs[0]['path_group'])
    write('events.csv',events)
    write('verified-tables.csv',[dict(batch=b,mode=m,n=len(xs),solved=sum(x[0] for x in xs),
            capped_mean_s=statistics.mean(x[1] for x in xs)) for (b,m),xs in buckets.items()])
    out=[]
    for batch,ref,method in [('main','igses','path_limit'),('bound','pair','joint'),('direct','reference','eligible')]:
        ds=defaultdict(int); scores=[]; cnt=Counter()
        for (b,m,c),(good,t,g) in lookup.items():
            if b!=batch or m!=ref:continue
            ok,v,_=lookup[b,method,c]; ds[g]+=int(ok)-int(good)
            cnt['both' if ok and good else 'only_reference' if good else 'only_joint' if ok else 'neither']+=1
            if ok and good:scores.append(v/t)
        if ds:out.append(dict(batch=batch,better_paths=sum(d>0 for d in ds.values()),tied_paths=sum(d==0 for d in ds.values()),worse_paths=sum(d<0 for d in ds.values()),common=cnt['both'],only_reference=cnt['only_reference'],only_joint=cnt['only_joint'],neither=cnt['neither'],common_median_ratio=statistics.median(scores),gain_excluding_warehouse=sum(d for g,d in ds.items() if not g.startswith('warehouse'))))
    write('paired-summary.csv',out)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--import-archives',nargs=2,type=Path);a=p.parse_args()
    if a.import_archives:load_archives(*a.import_archives)
    summarize()
