"""Compile the archived sources in a fresh directory and validate four-map smoke."""
from pathlib import Path
import json,os,sys
base=Path.home()/'icaps-research'
kit=base/'stpg-reproduction-smoke-20261123-r02'
out=base/'stpg-direct-20261201-r01/clean-check'
sys.path.insert(0,str(kit/'package'))
import replay as r
author=base/'2026-11-01-envelope-r01/author'
boost=author.parent/'deps/boost_1_85_0'
r.verify_package()
r.build(author,boost,out/'build','g++')
known,_=r.verify_archive()
r.validate_graph.q=base/'stpg-main-benchmark-20261120-r01/references'
rows=[]
for cid in r.PROTOCOL['smoke_cases']:
    c=r.CASES[cid]
    data=base/'stpg-main-benchmark-20261120-r01'
    case=dict(c,path=str(data/c['path']),input=str(data/c['input']))
    for mode,batch,key,binary in [('reference','main','igses','search-main'),('eligible','bound','joint','search-control')]:
        env=dict(PATH=os.environ['PATH'],LC_ALL='C',**r.BATCHES[batch]['common_env'],**r.BATCHES[batch]['modes'][key])
        row=r.run_trial(case,out/cid/mode,out/'build'/binary,mode,1,20,env)
        r.checked_cost(known,row)
        assert row['status']=='optimal', row
        rows.append(row)
(out/'validation.json').write_text(json.dumps(dict(status='passed',runs=rows),indent=2))
print('CLEAN BUILD AND EIGHT VALIDATIONS PASSED',flush=True)
