"""Recompute four-mode tables from raw records, including incomplete snapshots."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import mean, median

NAMES=['reference','pair','strong','joint']
LABELS=['原版 IGSES','同代码成对 greedy','预算强成对整数模型','联合方向下界']

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    args=parser.parse_args()
    root=args.folder
    rows=[json.loads(p.read_text(encoding='utf-8')) for p in sorted((root/'trials').glob('*/*/record.json'))]
    if not rows and (root/'trials.jsonl').exists():
        rows=[json.loads(s) for s in (root/'trials.jsonl').read_text(encoding='utf-8').splitlines()]
    protocol=json.loads((root/'protocol.json').read_text(encoding='utf-8'))
    ids=protocol['ids']; index={(x['case_id'],x['mode'],x['repeat']):x for x in rows}
    assert len(index)==len(rows)
    complete=[cid for cid in ids if all((cid,m,r) in index for m in NAMES for r in (1,2))]
    costs={}
    for row in rows:
        if row['status']=='optimal':
            assert row['validation']['valid'] and row['elapsed']<=16
            assert costs.setdefault(row['case_id'],row['cost'])==row['cost']
    summary=[]
    maps={cid:cid.split('-i')[0] for cid in ids}
    for scope in ['all']+sorted(set(maps.values())):
        chosen=[cid for cid in complete if scope=='all' or maps[cid]==scope]
        if not chosen:continue
        for mode,label in zip(NAMES,LABELS):
            selected=[index[cid,mode,r] for cid in chosen for r in (1,2)]
            solved=sum(all(index[cid,mode,r]['status']=='optimal' for r in (1,2)) for cid in chosen)
            summary.append(dict(scope=scope,mode=mode,label=label,inputs=len(chosen),solved=solved,
                capped_mean_seconds=mean(x['elapsed'] if x['status']=='optimal' else 16 for x in selected),
                optimal_runs=sum(x['status']=='optimal' for x in selected),
                watchdog_runs=sum(x['status']=='watchdog' for x in selected)))
    paired=[]
    for control in NAMES[:-1]:
        counts=Counter(); ratios=[]
        for cid in complete:
            a=[index[cid,control,r] for r in (1,2)]
            b=[index[cid,'joint',r] for r in (1,2)]
            key=('both' if all(x['status']=='optimal' for x in a+b) else
                 'control_only' if all(x['status']=='optimal' for x in a) else
                 'joint_only' if all(x['status']=='optimal' for x in b) else 'neither')
            counts[key]+=1
            if key=='both':ratios.append(mean(x['elapsed'] for x in b)/mean(x['elapsed'] for x in a))
        paired.append(dict(control=control,outcomes=dict(counts),common_median_wall_ratio=median(ratios) if ratios else None))
    if summary:
        with (root/'table.csv').open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(summary[0]));writer.writeheader();writer.writerows(summary)
    output=dict(records=len(rows),expected=2304,complete_inputs=len(complete),summary=summary,paired=paired)
    (root/'recomputed.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    text=['# 288输入四配置同批对照','',
          '状态：%d / 2304条记录，%d / 288输入完成四配置两轮。'%(len(rows),len(complete)),'',
          '| 配置 | 两轮均解出 | 封顶平均墙时（秒） |','|---|---:|---:|']
    for row in summary:
        if row['scope']=='all':text.append('| %s | %d/%d | %.4f |'%(row['label'],row['solved'],row['inputs'],row['capped_mean_seconds']))
    text.extend(['','中期仅统计四配置均完成的输入，不能替代最终全量结果。原IGSES为外部系统参照，后三种共用同一可执行程序。预算强成对的20毫秒仅为求解器预算，建模和初始化计入完整墙时。','',
                 '逐地图结果见table.csv，双向得失与共同成功配对耗时见recomputed.json。'])
    (root/'结果.md').write_text('\n'.join(text)+'\n',encoding='utf-8')
    print(json.dumps(dict(records=len(rows),complete_inputs=len(complete),overall=[x for x in summary if x['scope']=='all']),ensure_ascii=False))

if __name__=='__main__':main()
