"""Collect completed experiment evidence; keeps originals and removes host paths."""
import csv
import hashlib
import io
import json
from pathlib import Path
import tarfile

ROOT=Path(__file__).resolve().parent
assert all((ROOT/s/'finished').exists() for s in ('external-gses','critical-final','newmaps-r2')), 'A required stage is incomplete'
summary=[]
def clean(data):
    text=data.decode('utf-8')
    substitutions=[(str(Path.home()/'icaps-research'),'<RESEARCH_ROOT>'),
                   ('<DATA_ROOT>','<DATA_ROOT>'),(str(Path.home()),'<USER_HOME>'),
                   ('<PYTHON_HOME>','<PYTHON_HOME>')]
    for before,after in substitutions:text=text.replace(before,after)
    return text.encode('utf-8')

for stage in ('external-gses','critical-final','newmaps-r2'):
    folder=ROOT/stage
    protocol=json.loads((folder/'protocol.json').read_text())
    rows=[json.loads(s) for s in (folder/'trials.jsonl').read_text().splitlines()]
    expected=len(protocol['valid_ids'])*len(protocol['configs'])*protocol['repeats']
    assert len(rows)==expected
    index={(r['case_id'],r['mode'],r['repeat']):r for r in rows}
    assert len(index)==len(rows)
    goals={}
    for r in rows:
        if r['status']=='optimal':
            assert r['validation']['valid'] and r['elapsed']<=16
            assert goals.setdefault(r['case_id'],r['cost'])==r['cost']
    table=[]
    for mode in protocol['configs']:
        rr=[r for r in rows if r['mode']==mode]
        solved=sum(all(index[cid,mode,rep]['status']=='optimal' for rep in range(1,protocol['repeats']+1))
                   for cid in protocol['valid_ids'])
        table.append(dict(stage=stage,mode=mode,inputs=len(protocol['valid_ids']),repeats=protocol['repeats'],
            solved_all=solved,successful_runs=sum(r['status']=='optimal' for r in rr),trials=len(rr),
            mean_capped_seconds=sum(r['elapsed'] if r['status']=='optimal' else 16 for r in rr)/len(rr) if rr else None))
    with (folder/'recomputed-table.csv').open('w',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=list(table[0]));writer.writeheader();writer.writerows(table)
    (folder/'recomputed.json').write_text(json.dumps(dict(expected=expected,records=len(rows),rows=table),indent=2))
    summary.extend(table)
(ROOT/'recomputed-all.json').write_text(json.dumps(summary,indent=2))

# Read-only copy for collaboration. Source measurements and graphs are retained.
archive=ROOT/'experiment-audit-20261202.tar.gz'
files=[]
with tarfile.open(archive,'w:gz',compresslevel=6) as tar:
    for p in sorted(ROOT.rglob('*')):
        if not p.is_file() or p==archive or '__pycache__' in p.parts:continue
        relative=p.relative_to(ROOT)
        if p.suffix not in ('.json','.jsonl','.log','.py','.cpp','.h','.hpp','.csv','.path','.map','.scen','.md','.gz'):
            continue
        # The public source dependency archive is small and version-pinned.
        raw=p.read_bytes()
        try: distributed=clean(raw) if p.suffix!='.gz' else raw
        except UnicodeDecodeError:continue
        info=tarfile.TarInfo(str(relative));info.size=len(distributed);info.mode=0o644
        tar.addfile(info,io.BytesIO(distributed))
        files.append(dict(file=str(relative),source_sha256=hashlib.sha256(raw).hexdigest(),
                          distributed_sha256=hashlib.sha256(distributed).hexdigest(),bytes=len(distributed)))
    data=json.dumps(files,indent=2).encode()
    info=tarfile.TarInfo('archive-files.json');info.size=len(data);info.mode=0o644
    tar.addfile(info,io.BytesIO(data))
metadata=dict(file=archive.name,bytes=archive.stat().st_size,
              sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),files=len(files),
              state='all stages complete and saved successful costs agree; archive paths de-identified')
(ROOT/'archive.json').write_text(json.dumps(metadata,indent=2))
print(json.dumps(dict(summary=summary,archive=metadata)),flush=True)
