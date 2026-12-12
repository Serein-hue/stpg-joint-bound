"""Audit saved root results. Add --solve to rerun both MILPs from archived profiles."""
import csv, hashlib, json, sys, tarfile
from collections import Counter
from pathlib import Path
from statistics import median

here = Path(__file__).resolve().parent
def read(name):
    return json.loads((here / name).read_bytes())

def check(ok, label):
    if not ok:
        raise ValueError(label)

manifest = '../../benchmarks/main-288/manifest.json'
cases = {r['case_id']: r for r in read(manifest)['cases']}
old = {r['case_id']: r for r in read('../historical-supplement/root-profiles/summary.json')['rows']
       if r.get('gap') is not None}
rows = [json.loads(s) for s in (here / 'trials.jsonl').read_bytes().splitlines()]
check(len(rows) == len(cases) == 288 and len(old) == 37 and
      {r['case_id'] for r in rows} == set(cases), 'coverage')
protocol = read('protocol.json')
check((protocol['inputs'] == 288), 'protocol')
counts = {m: Counter() for m in read('summary.json')['maps']}
out = []
with tarfile.open(here / 'profiles.tar.gz') as archive:
    check(len(archive.getmembers()) == 288, 'profile count')
    for r in rows:
        i = r['case_id']
        check(all(cases[i][k] == r[k] for k in ('map','input_sha256','path_sha256')), i)
        b = archive.extractfile('roots/'+i+'/profile.json').read()
        check(hashlib.sha256(b).hexdigest() == r['profile_sha256'], i)
        p = json.loads(b)
        check(p['base'] == r['base'] and p['online_certified'] == r['online_certified'], i)
        hp, hj = r['pair_value'], r['joint']['value']
        check(r['status']=='comparable' and r['pair_status']==r['joint']['status']==0
              and hj-hp==r['gap']>=0, i)
        check((i in old)==r['calibration'], i)
        if i in old:
            check((hp,hj)==(old[i]['pair_value'],old[i]['joint']['value']), i)
        if '--solve' in sys.argv:
            import strong_pair as sp
            a = [x for g in p['groups'] for side in ('F','B') for x in g[side]]
            v, status, *_ = sp.evaluate(a,p['K'],2)
            j = sp.joint_milp(a,p['K'],2)
            check((status,v,j['status'],j.get('value'))==(0,hp,0,hj),i)
        counts[r['map']]['strict' if hj>hp else 'equal'] += 1
        out.append([i,r['map'],r['base'],hp,hj,hj-hp,int(r['online_certified']),r['online_certificate_reason']])
check(counts == read('summary.json')['maps'], 'summary')
with (here/'roots.csv').open('w',newline='',encoding='utf8') as f:
    w = csv.writer(f,lineterminator='\n')
    w.writerow('case_id map C0 HP HJ gap online_certified reason'.split())
    w.writerows(sorted(out))
print(counts, 'median gap',median(x[5] for x in out))
print('certificate, strict',Counter((x[6],x[5]>0) for x in out))
print('Checked',len(rows),'roots and',len(old),'historical pairs')
