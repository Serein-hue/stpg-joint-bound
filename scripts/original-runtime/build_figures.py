"""Rebuild the paper figures from the included de-identified evidence tables."""
import csv
import re
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
import numpy as np

here=Path(__file__).resolve().parent
data=here/'data'
out=here/'figures'
out.mkdir(exist_ok=True)
plt.rcParams.update({'font.size':8.5,'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
colors=['#245f85','#c15218','#267058']
def rows(name):
    with (data/name).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
def save(fig,name):
    fig.savefig(out/(name+'.pdf'),bbox_inches='tight',pad_inches=.04)
    fig.savefig(out/(name+'.png'),bbox_inches='tight',pad_inches=.04,dpi=175)
    plt.close(fig)

fig,(ax,b)=plt.subplots(1,2,figsize=(5.9,2.03),gridspec_kw={'width_ratios':[1,1.5]},layout='constrained')
for i,line in enumerate((data/'toy.path').read_text().splitlines()):
    coords=[tuple(map(int,p)) for p in re.findall(r'\((\d+),(\d+)\)',line)]
    ys,xs=zip(*coords)
    ax.plot(xs,ys,color=colors[i],ls=['-','--','-.'][i],lw=2,zorder=2,label='ABC'[i])
    ax.plot(xs[0],ys[0],'o',color=colors[i],ms=5)
    ax.plot(xs[-1],ys[-1],marker='s',color=colors[i],ms=5)
ax.scatter([1,2],[1,1],s=85,facecolors='none',edgecolors='black',zorder=5)
ax.set(xlim=(-.4,5.4),ylim=(5.4,-.4),aspect='equal',xticks=range(6),yticks=range(6),xlabel='Column',ylabel='Row')
ax.grid(color='.88'); ax.set_axisbelow(True)
ax.legend(ncol=3,loc='lower center',bbox_to_anchor=(.5,1),frameon=False,handlelength=1.3,columnspacing=.7)
b.axis('off'); b.set_xlim(0,1); b.set_ylim(0,1)
for y,t,heavy in [(0.93,'Required increases in finish time',True),(.76,'A–B:  A ≥ 2   or   B ≥ 2',False),(.62,'A–C:  A ≥ 3   or   C ≥ 1',False),(.40,'Pair sums allow (2, 0, 0).',False),(.26,'Neither A–C direction permits it.',False),(.06,'Total bound:   15 + 2   →   15 + 3',True)]:
    b.text(.01,y,t,fontweight='bold' if heavy else 'normal',va='center',fontsize=9)
save(fig,'route')

records=rows('events.csv')
fig,axs=plt.subplots(1,2,figsize=(6.6,2.35),sharey=True,layout='constrained')
for ax,batch,modes,names,title in zip(axs,['main','bound'],[['igses','path_limit'],['pair','joint']],[['Reference IGSES','Joint, conflict trigger'],['Pair greedy','Joint, eligible']],['Historical system comparison','Controlled evaluator comparison']):
    for j,(mode,label) in enumerate(zip(modes,names)):
        times=sorted(float(r['both_by_s']) for r in records if r['batch']==batch and r['mode']==mode and r['both_by_s'])
        ax.step([0]+times+[16],[0]+list(range(1,len(times)+1))+[len(times)],where='post',ls=['--','-'][j],color=colors[j],lw=1.6,label=label)
    ax.set(title=title,xlim=(0,16),ylim=(0,288),xlabel='Elapsed time (s)',xticks=[0,4,8,12,16]); ax.grid(axis='y',alpha=.2);ax.legend(loc='lower right',frameon=False,fontsize=8)
axs[0].set_ylabel('Inputs finished in both runs')
save(fig,'completion')

samples=rows('root-structure-and-outcomes.csv')
fig,axes=plt.subplots(2,2,figsize=(6.6,3.65),sharey=True,layout='constrained')
for ax,m,title in zip(axes.flat,['Paris_1_256','lak303d','random-32-32-10','warehouse-10-20-10-2-1'],['Paris','lak303d','Random','Warehouse']):
    subset=sorted((x for x in samples if x['map']==m),key=lambda x:x['case_id'])
    assert len(subset)==12
    for i,r in enumerate(subset):
        ok=r['pair_solved']=='True' and r['joint_solved']=='True'
        if not r['gap']:
            ax.scatter(i,-2,marker='s' if ok else 'x',s=28,color='.5'); continue
        ax.vlines(i,0,float(r['gap']),color='.74',lw=1)
        ax.scatter(i,float(r['gap']),marker='o' if ok else 'x',s=30,color=colors[0] if ok else colors[1])
    ax.set_title(title,fontsize=9); ax.axhline(0,color='.6',lw=.5)
    ax.set(xticks=[0,5,11],xticklabels=['1','6','12']);ax.grid(axis='y',alpha=.15)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True,nbins=4))
axes[0,0].set_ylabel('Root bound gain');axes[1,0].set_ylabel('Root bound gain')
fig.supxlabel('Input within map (fixed identifier order)',fontsize=8)
fig.legend(handles=[Line2D([],[],ls='',marker='o',color=colors[0],label='Both solved'),Line2D([],[],ls='',marker='x',color=colors[1],label='Both timed out'),Line2D([],[],ls='',marker='s',color='.5',label='Gray below zero: root unavailable')],loc='outside upper center',ncol=3,fontsize=7,frameon=False)
save(fig,'roots')
