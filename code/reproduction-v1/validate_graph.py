from pathlib import Path
import json, collections
q=Path(__file__).resolve().parent/"references"
def validate(file,identity,cost):
 full=json.loads(file.read_text());ref=json.loads((q/identity/'graphs.json').read_text());V=ref['vertices'];assert full['vertices']==V and full['node_agent_state']==ref['node_agent_state'] and full['goals']==ref['goals'];E={(u,v):w for u,v,w in full['edges']};assert len(E)==len(full['edges']);root={(e[0],e[1]):e[2] for e in ref['root_edges']};assert all(E.get(e)==w for e,w in root.items());allowed=set(root);bits={}
 for e in ref['full_edges']:
  u,v,w=e[:3]
  if (u,v) in root:continue
  a=E.get((u,v))==w;b=E.get((v+1,u-1))==w;assert a!=b;allowed|={(u,v),(v+1,u-1)};gid=min(e[4],e[5]);bit=int(b)
  if gid in bits:assert bits[gid]==bit
  bits[gid]=bit
 assert set(E)<=allowed;adj=[[] for _ in range(V)];degree=[0]*V;L=[0]*V
 for (u,v),w in E.items():assert w==int(w);adj[u].append((v,int(w)));degree[v]+=1
 queue=collections.deque(i for i in range(V) if not degree[i]);visited=0
 while queue:
  u=queue.popleft();visited+=1
  for v,w in adj[u]:
   L[v]=max(L[v],L[u]+w);degree[v]-=1
   if not degree[v]:queue.append(v)
 assert visited==V and sum(L[v] for v in full['goals'])==cost
 return dict(valid=True,vertices=V,edges=len(E),whole_groups=len(bits),cost=cost)
