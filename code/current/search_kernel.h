#pragma once
#include "profile_capture.h"
#include "Algorithm/heuristic.h"
#include "group/group.h"
#include <cmath>
#include <cstdint>
#include <limits>
#include <chrono>
#include "bounded_joint.h"
namespace search_kernel {
constexpr int64_t EXACT_LIMIT=1LL<<24;
inline bool small_integer(double x){return std::isfinite(x)&&x>=0&&x<=EXACT_LIMIT&&std::floor(x)==x;}
inline bool safe_sum(double g,double h){return small_integer(g)&&small_integer(h)&&int64_t(g)+int64_t(h)<=EXACT_LIMIT;}
inline long long gate_groups=0,gate_retained=0,gate_edges=0;
inline long long exact_calls=0,budget_calls=0,skipped_components=0,configurations=0;
inline int max_component_groups=0;inline double profile_us=0,solve_us=0;
struct Result{COST_TYPE h;int64_t matching=0;bool fallback=true;std::string reason;std::vector<int64_t>matrix;};
// Call after the author's pathmax, before g+h/queue construction, w=1 only.
// Failure preserves the supplied old h; no numeric value from a failed group
// computation is allowed to reach pruning. No state is cached or changed.
inline Result compute(const std::shared_ptr<Graph>&graph,const std::shared_ptr<std::vector<COST_TYPE>>&L,const std::shared_ptr<std::vector<std::shared_ptr<std::map<int,COST_TYPE>>>>&R,const std::shared_ptr<GroupManager>&manager,COST_TYPE g,COST_TYPE old_h,int mode,double astar_weight=1){
 auto clock_start=std::chrono::steady_clock::now();Result out;out.h=old_h;auto fail=[&](const char*s){out.reason=s;out.matrix.clear();return out;};
 if(astar_weight!=1||!safe_sum(g,old_h))return fail("unsupported_old_key_or_weight");
 int K=graph->get_num_agents(),V=graph->get_num_states();std::vector<int>goals(K);int64_t exact_g=0;
 for(int a=0;a<K;a++){goals[a]=graph->get_global_state_id(a,graph->get_num_states(a)-1);if(!small_integer((*L)[goals[a]]))return fail("goal_not_small_integer");exact_g+=int64_t((*L)[goals[a]]);}
 if(exact_g>EXACT_LIMIT||exact_g!=int64_t(g))return fail("base_float_sum_mismatch");
 struct Profiles{int raw=-1,reverse=-1;std::vector<int64_t>F,B;};std::map<int,Profiles>profiles;

 struct Gate {int raw=-1,reverse=-1;bool fclear=true,bclear=true;};std::map<int,Gate>gates;
 struct EdgeRef { int u,v,raw,reverse; }; std::vector<EdgeRef> edge_refs;
 for(int u=0;u<V;u++)for(int v:graph->switchable_type2_edges->get_out_neighbor_global_ids(u)){
  if(u<=0||v+1>=V||DEFAULT_EDGE_COST!=1||graph->edge_manager->get_edge(u,v).cost!=1)return fail("gate_type2_domain");
  int raw=manager->get_group_id(u,v),rev=manager->get_group_id(v+1,u-1);if(raw<0||rev<0)return fail("gate_group_domain");
  edge_refs.push_back({u,v,raw,rev}); auto &gate=gates[std::min(raw,rev)];if(gate.raw<0){gate.raw=raw;gate.reverse=rev;}else if(gate.raw!=raw||gate.reverse!=rev)return fail("gate_group_polarity");
  gate.fclear=gate.fclear&&(int64_t((*L)[u])+1<=int64_t((*L)[v]));
  gate.bclear=gate.bclear&&(int64_t((*L)[v+1])+1<=int64_t((*L)[u-1]));gate_edges++;
 }
 gate_groups+=gates.size();for(auto &row:gates)gate_retained+=!row.second.fclear&&!row.second.bclear;
 for(const auto& edge:edge_refs){ int u=edge.u,v=edge.v;
  if(u<=0||v+1>=V||DEFAULT_EDGE_COST!=1||graph->edge_manager->get_edge(u,v).cost!=1)return fail("unsupported_type2");
  auto a=graph->get_agent_state_id(u),prev=graph->get_agent_state_id(u-1),b=graph->get_agent_state_id(v),next=graph->get_agent_state_id(v+1);if(prev.first!=a.first||prev.second+1!=a.second||next.first!=b.first||next.second!=b.second+1)return fail("reverse_endpoint");
  int raw=edge.raw,reverse=edge.reverse;if(raw<0||reverse<0)return fail("missing_group");auto gate_it=gates.find(std::min(raw,reverse));if(gate_it->second.fclear||gate_it->second.bclear)continue;auto& P=profiles[std::min(raw,reverse)];if(P.raw<0){P.raw=raw;P.reverse=reverse;P.F.assign(K,0);P.B.assign(K,0);}else if(P.raw!=raw||P.reverse!=reverse)return fail("mixed_group_polarity");
  for(int direction=0;direction<2;direction++){int src=direction?v+1:u,dst=direction?u-1:v;auto& values=direction?P.B:P.F;for(auto x:*(*R)[dst]){int64_t path=int64_t((*L)[src])+1+int64_t(x.second);if(path>EXACT_LIMIT)return fail("path_sum_out_of_exact_range");values[x.first]=std::max(values[x.first],std::max<int64_t>(0,path-int64_t((*L)[goals[x.first]])));}}
 }

 profile_capture::update(profiles);
 profile_us+=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-clock_start).count();
 auto solve_start=std::chrono::steady_clock::now();int64_t wide=0;bool use_pair=mode==1;
 if(mode==2){std::vector<int>P;P.reserve(profiles.size()*2*K);
  for(auto&row:profiles){for(auto x:row.second.F)P.push_back(int(x));for(auto x:row.second.B)P.push_back(int(x));}
  auto answer=bounded_joint::solve(P,K);wide=answer.value;configurations+=answer.configurations;max_component_groups=std::max(max_component_groups,answer.max_groups);
  skipped_components+=answer.skipped;if(answer.skipped){budget_calls++;use_pair=true;}else exact_calls++;
 }
 if(use_pair){
 out.matrix.assign(size_t(K)*K,0);for(auto &entry:profiles){auto&P=entry.second;if(std::none_of(P.F.begin(),P.F.end(),[](int64_t x){return x>0;})||std::none_of(P.B.begin(),P.B.end(),[](int64_t x){return x>0;}))continue;for(int a=0;a<K;a++)if(P.F[a]>0)for(int b=0;b<K;b++)if(a!=b&&P.B[b]>0){auto value=std::min(P.F[a],P.B[b]);out.matrix[a*K+b]=out.matrix[b*K+a]=std::max(out.matrix[a*K+b],value);}}
 std::vector<bool>used(K,false);int64_t pair_wide=0;while(true){int a=-1,b=-1;int64_t best=0;for(int i=0;i<K;i++)if(!used[i])for(int j=i+1;j<K;j++)if(!used[j]&&out.matrix[i*K+j]>best){best=out.matrix[i*K+j];a=i;b=j;}if(a<0)break;pair_wide+=best;used[a]=used[b]=true;}

 wide=std::max(wide,pair_wide);
 }
 solve_us+=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-solve_start).count();
 int64_t final=std::max<int64_t>(int64_t(old_h),wide);if(!safe_sum(g,double(final)))return fail("final_g_plus_h_out_of_exact_range");
 out.h=COST_TYPE(final);out.matching=wide;out.fallback=false;out.reason="small_integer_exact_or_covering_fallback";return out;
}
}
// end shared search_kernel namespace
