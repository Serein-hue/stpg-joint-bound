"""Detached completion queue; no local computer or chat connection required."""
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('revision2', ROOT/'campaign_revision2.py')
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
def save(state, **fields):
    (ROOT/'completion-state.json').write_text(json.dumps(dict(stage=state,time=time.time(),**fields),indent=2))
    print(state,fields,flush=True)
try:
    save('preparing-corrected-pbs-backend',sipp=False,k_robust=1)
    with ThreadPoolExecutor(max_workers=1) as pool:
        generated=pool.submit(c.prepare_corrected_maps)
        deadline=time.monotonic()+10800
        while not (ROOT/'external-gses/finished').exists():
            if time.monotonic()>deadline:raise TimeoutError('External comparison did not complete in three hours')
            state=json.loads((ROOT/'state.json').read_text())
            if state['stage']=='failed':raise RuntimeError('Prior campaign failed: '+state.get('message',''))
            time.sleep(10)
        cases=generated.result()
    if not cases:raise RuntimeError('Corrected PBS produced no legal inputs; do not claim completion')
    save('corrected-newmaps-search',available=len(cases))
    protocol=json.loads((c.UNIFIED/'protocol.json').read_text())
    known,_=c.u.r.verify_archive()
    c.a.stage(c.u,str(ROOT/'newmaps-r2'),cases,{k:protocol['configs'][k] for k in ('reference','pair','joint')},2,known)
    save('collecting')
    subprocess.run([sys.executable,str(ROOT/'collect.py')],check=True,cwd=ROOT)
    save('complete')
    (ROOT/'all-finished').write_text('complete\n')
except BaseException as error:
    save('failed',error=type(error).__name__,message=str(error))
    raise
