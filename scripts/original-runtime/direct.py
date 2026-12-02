"""Paired reference IGSES / eligible joint experiment using the frozen replay kit."""
import concurrent.futures
import json
import os
import platform
import sys
import threading
from pathlib import Path

root = Path.home() / 'icaps-research'
kit = root / 'stpg-reproduction-smoke-20261123-r02'
data = root / 'stpg-main-benchmark-20261120-r01'
sys.path.insert(0, str(kit / 'package'))
import replay as r

out = Path(__file__).resolve().parent
assert __debug__
r.verify_package()
known, _ = r.verify_archive()
for name, (_, sha) in r.input_files().items():
    assert r.digest(data / name) == sha, name
ids = r.BATCHES['main']['trial_order']
modes = {'reference': ('main', 'igses', 'search-main'), 'eligible': ('bound', 'joint', 'search-control')}
configs = {}
for key, (batch, mode, name) in modes.items():
    settings = r.BATCHES[batch]
    expected = settings['binary_sha256']
    expected = expected['search'] if isinstance(expected, dict) else expected
    assert r.digest(kit / 'build' / name) == expected
    configs[key] = dict(binary=name, sha256=expected, env={**settings['common_env'], **settings['modes'][mode]})
assert configs['eligible']['env']['BOUND_POLICY'] == 'prune'
r.validate_graph.q = data / 'references'
assert all((r.validate_graph.q / cid / 'graphs.json').is_file() for cid in ids)
cores = list(range(2,18))
assert set(cores) <= os.sched_getaffinity(0)
protocol = dict(configs=configs, cores=cores, manifest_sha256=r.PROTOCOL['manifest_sha256'],
                cases=ids, order='rotate by input, reverse in repeat two', seconds=16,
                address_space_gib=8, repeats=2, machine=platform.uname().machine,
                kernel=platform.release(), script_sha256=r.digest(Path(__file__)))
prior=out/'protocol.json'
if prior.exists():
    assert json.loads(prior.read_text()) == protocol
else:
    prior.write_text(json.dumps(protocol,indent=2))
lock=threading.Lock()
stop=threading.Event()
def worker(offset):
    cpu=cores[offset]
    for index in range(offset,len(ids),len(cores)):
        cid=ids[index]
        c=r.CASES[cid]
        case=dict(c,path=str(data/c['path']),input=str(data/c['input']))
        first=['reference','eligible'] if index%2==0 else ['eligible','reference']
        for rep, order in enumerate((first,first[::-1]),1):
            for pos, mode in enumerate(order):
                if stop.is_set(): return
                folder=out/'trials'/cid/('r%d-%s'%(rep,mode))
                record=folder/'record.json'
                if record.exists():
                    row=json.loads(record.read_text())
                else:
                    conf=configs[mode]
                    env=dict(PATH=os.environ['PATH'], LC_ALL='C', **conf['env'])
                    row=r.run_trial(case,folder,kit/'build'/conf['binary'],mode,rep,cpu,env)
                    row.update(position=pos,cpu=cpu)
                    record.write_text(json.dumps(row))
                try:
                    if row['status'] not in {'optimal','watchdog','solver_timeout_or_failure','timeout_feasible'}:
                        raise ValueError((cid,mode,row['status']))
                    r.checked_cost(known,row)
                except BaseException:
                    stop.set()
                    raise
        with lock: print(index,cid,flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=len(cores)) as pool:
    list(pool.map(worker,range(len(cores))))
rows=[json.loads(f.read_text()) for f in sorted((out/'trials').glob('*/*/record.json'))]
assert len(rows)==1152 and len({(x['case_id'],x['repeat'],x['mode']) for x in rows})==1152
(out/'trials.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in rows))
(out/'summary.json').write_text(json.dumps(r.summarize(rows,list(modes),ids,16),indent=2))
print((out/'summary.json').read_text(), flush=True)
