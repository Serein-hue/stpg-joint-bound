#pragma once
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <functional>
#include <limits>
#include <queue>
#include <stdexcept>
#include <utility>
#include <vector>
namespace joint_core {
using I=int64_t;
inline thread_local bool timing_enabled=false;
inline thread_local std::chrono::steady_clock::time_point deadline;
inline void check_deadline(){if(timing_enabled && std::chrono::steady_clock::now()>=deadline)throw std::runtime_error("cut_soft_timeout");}
struct Group{int id;std::vector<int>f,b;};
struct Component{std::vector<int>groups,goals;bool balanced=true;};
struct Core{int K;std::vector<int>q;std::vector<Group>groups;std::vector<int>color;std::vector<Component>components;};
struct Answer{I value=0;int core_groups=0,components=0,cuts=0,fallbacks=0,max_component_groups=0;I configurations=0;};
inline Core normalize(const std::vector<int>&P,int K){
 Core c;c.K=K;c.q.assign(K,0);int G=P.size()/(2*K);std::vector<int>active;
 for(int g=0;g<G;g++){bool hasf=false,hasb=false;for(int a=0;a<K;a++){
  int f=P[2*g*K+a],b=P[(2*g+1)*K+a];c.q[a]=std::max(c.q[a],std::min(f,b));hasf|=f>0;hasb|=b>0;}
  if(hasf&&hasb)active.push_back(g);}
 for(int g:active){Group row;row.id=g;row.f.resize(K);row.b.resize(K);bool hasf=false,hasb=false;
  for(int a=0;a<K;a++){row.f[a]=std::max(0,P[2*g*K+a]-c.q[a]);row.b[a]=std::max(0,P[(2*g+1)*K+a]-c.q[a]);
   if(row.f[a]&&row.b[a])throw std::runtime_error("both residual signs");hasf|=row.f[a]>0;hasb|=row.b[a]>0;}
  if(hasf&&hasb)c.groups.push_back(std::move(row));}
 int M=c.groups.size();std::vector<std::vector<std::pair<int,int>>>adj(M+K);
 for(int g=0;g<M;g++)for(int a=0;a<K;a++)if(c.groups[g].f[a]||c.groups[g].b[a]){
  int sign=c.groups[g].b[a]>0;adj[g].push_back({M+a,sign});adj[M+a].push_back({g,sign});}
 c.color.assign(M+K,-1);
 for(int root=0;root<M;root++)if(c.color[root]<0){Component part;std::vector<int>queue{root};c.color[root]=0;
  for(size_t i=0;i<queue.size();i++){int u=queue[i];if(u<M)part.groups.push_back(u);else part.goals.push_back(u-M);
   for(auto edge:adj[u]){int v=edge.first,want=c.color[u]^edge.second;if(c.color[v]<0){c.color[v]=want;queue.push_back(v);}else if(c.color[v]!=want)part.balanced=false;}}
  c.components.push_back(std::move(part));}
 return c;
}
inline I enumerate(const Core&c,const Component&part,I&count){
 int n=part.groups.size(),A=part.goals.size();if(n>20)throw std::runtime_error("enumeration diagnostic guard");
 std::vector<int>f(n*A),b(n*A);
 for(int g=0;g<n;g++)for(int a=0;a<A;a++){f[g*A+a]=c.groups[part.groups[g]].f[part.goals[a]];b[g*A+a]=c.groups[part.groups[g]].b[part.goals[a]];}
 I best=std::numeric_limits<I>::max();
 for(uint64_t mask=0;mask<(uint64_t(1)<<n);mask++){I value=0;count++;
  for(int a=0;a<A;a++){int maximum=0;for(int g=0;g<n;g++)maximum=std::max(maximum,((mask>>g)&1)?f[g*A+a]:b[g*A+a]);value+=maximum;}
  best=std::min(best,value);}
 return best;
}
struct FlowEdge{int to,rev;I cap;};
struct Flow{
 std::vector<std::vector<FlowEdge>>adj;
 explicit Flow(int n):adj(n){}
 void edge(int u,int v,I cap){check_deadline();int a=adj[u].size(),b=adj[v].size();adj[u].push_back({v,b,cap});adj[v].push_back({u,a,0});}
 I solve(int s,int t){I result=0;
  while(true){check_deadline();std::vector<int>level(adj.size(),-1),queue{s};level[s]=0;
   for(size_t i=0;i<queue.size();i++)for(auto e:adj[queue[i]])if(e.cap&&level[e.to]<0){level[e.to]=level[queue[i]]+1;queue.push_back(e.to);}
   if(level[t]<0)return result;std::vector<int>next(adj.size(),0);
   std::function<I(int,I)>dfs=[&](int u,I amount)->I{check_deadline();if(u==t)return amount;
    for(int&i=next[u];i<int(adj[u].size());i++){auto&e=adj[u][i];if(e.cap&&level[e.to]==level[u]+1){I f=dfs(e.to,std::min(amount,e.cap));if(f){e.cap-=f;adj[e.to][e.rev].cap+=f;return f;}}}return 0;};
   while(I f=dfs(s,std::numeric_limits<I>::max()/4))result+=f;
  }
 }
};
inline I mincut(const Core&c,const Component&part){check_deadline();
 int M=c.groups.size(),K=c.K;std::vector<std::vector<int>>levels(K),ids(K);std::vector<int>group_id(M,-1);int N=2;
 for(int g:part.groups)group_id[g]=N++;
 for(int a:part.goals){check_deadline();for(int g:part.groups){auto&row=c.groups[g];int x=row.f[a]?row.f[a]:row.b[a];if(x)levels[a].push_back(x);}
  auto&v=levels[a];std::sort(v.begin(),v.end());v.erase(std::unique(v.begin(),v.end()),v.end());for(size_t i=0;i<v.size();i++)ids[a].push_back(N++);}
 I hard=1;for(int a:part.goals)hard+=levels[a].back();Flow flow(N);
 for(int a:part.goals){int prior=0;for(int j=0;j<int(levels[a].size());j++){
  int node=ids[a][j],weight=levels[a][j]-prior;prior=levels[a][j];
  if(c.color[M+a]==0)flow.edge(node,1,weight);else flow.edge(0,node,weight);
  if(j){if(c.color[M+a]==0)flow.edge(node,ids[a][j-1],hard);else flow.edge(ids[a][j-1],node,hard);}
 }}
 for(int g:part.groups)for(int a:part.goals){auto&row=c.groups[g];int coefficient=row.f[a]?row.f[a]:row.b[a];if(!coefficient)continue;
  int j=std::lower_bound(levels[a].begin(),levels[a].end(),coefficient)-levels[a].begin();
  int x=(row.f[a]>0)^c.color[g],y=c.color[M+a];if(x==y)throw std::runtime_error("non-submodular term");
  if(x)flow.edge(group_id[g],ids[a][j],hard);else flow.edge(ids[a][j],group_id[g],hard);
 }
 return flow.solve(0,1);
}
inline Answer solve(const std::vector<int>&P,int K,int method){
 auto c=normalize(P,K);Answer r;r.core_groups=c.groups.size();r.components=c.components.size();for(int x:c.q)r.value+=x;
 for(auto&part:c.components){r.max_component_groups=std::max(r.max_component_groups,int(part.groups.size()));
  if(method==1&&part.balanced){r.value+=mincut(c,part);r.cuts++;}
  else{r.value+=enumerate(c,part,r.configurations);if(method==1)r.fallbacks++;}}
 return r;
}
inline I brute_all(const std::vector<int>&P,int K){int G=P.size()/(2*K);I best=std::numeric_limits<I>::max();
 if(G>15)throw std::runtime_error("small algebra guard");
 for(uint64_t mask=0;mask<(uint64_t(1)<<G);mask++){I sum=0;for(int a=0;a<K;a++){int v=0;for(int g=0;g<G;g++)v=std::max(v,P[(2*g+((mask>>g)&1))*K+a]);sum+=v;}best=std::min(best,sum);}return best;
}
} // namespace joint_core
