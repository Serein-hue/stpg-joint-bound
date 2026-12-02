#pragma once
#include "policy_features.h"
#include "reference_v2.h"
#include "search_kernel.h"
#include "indexed_kernel.h"
#include "full_search_kernel.h"
#include "Algorithm/graph_algo.h"
#include <queue>
#include <iterator>
namespace {
// Called only on privately restored objects in this single-threaded executable.
// It is an offline per-state admission, NOT a root-only search-session API.
int64_t admit(const std::shared_ptr<Graph>& graph) {
 const int V=graph->get_num_states(), K=graph->get_num_agents();
 if(int64_t(V)*V-1>2147483647LL)throw std::runtime_error("edge encoding domain");
 std::map<std::pair<int,int>,int64_t> allowed;
 std::vector<int> degree(V);std::queue<int> queue;
 auto add=[&](int u,int v,double w){
  if(u<0||v<0||u>=V||v>=V||!std::isfinite(w)||w<1||w>16777216||std::floor(w)!=w)throw std::runtime_error("positive integer edge domain");
  auto key=std::make_pair(u,v);auto it=allowed.find(key);
  if(it!=allowed.end()&&it->second!=int64_t(w))throw std::runtime_error("conflicting edge weight");
  allowed[key]=int64_t(w);
 };
 for(int u=0;u<V;u++){
  degree[u]=graph->get_in_degree(u);if(!degree[u])queue.push(u);
  for(int v:graph->get_out_neighbor_global_ids(u))add(u,v,graph->edge_manager->get_edge(u,v).cost);
  for(int v:graph->switchable_type2_edges->get_out_neighbor_global_ids(u)){
   if(u<=0||v+1>=V)throw std::runtime_error("reverse endpoint");
   auto a=graph->get_agent_state_id(u),b=graph->get_agent_state_id(u-1),c=graph->get_agent_state_id(v),d=graph->get_agent_state_id(v+1);
   if(a.first!=b.first||a.second!=b.second+1||c.first!=d.first||d.second!=c.second+1)throw std::runtime_error("reverse endpoint mapping");
   double w=graph->edge_manager->get_edge(u,v).cost;if(w!=1)throw std::runtime_error("Type2 weight");if(graph->edge_manager->get_edge(v+1,u-1).cost!=1)throw std::runtime_error("reverse weight");add(u,v,w);add(v+1,u-1,1);
  }
 }
 int visited=0;while(!queue.empty()){int u=queue.front();queue.pop();visited++;for(int v:graph->get_out_neighbor_global_ids(u))if(--degree[v]==0)queue.push(v);}
 if(visited!=V)throw std::runtime_error("cyclic fixed graph");
 int64_t B=0;for(auto e:allowed){if(B>16777216-e.second)throw std::runtime_error("B domain");B+=e.second;}
 const int64_t Q=2*B+1,M=int64_t(K)*Q,F=int64_t(K)*B+M;
 if(Q>16777216||F>16777216)throw std::runtime_error("key domain");return F;
}

// The certificate uses the same edge union, degree test and integer limit.
// Store the adjacency once and deduplicate weighted edges in a flat vector.
int64_t admit_compact(const std::shared_ptr<Graph>& graph, bool use_path_limit=false) {
 const int vertices = graph->get_num_states(), robots = graph->get_num_agents();
 constexpr int64_t limit = 16777216;
 if (int64_t(vertices)*vertices-1>2147483647LL) throw std::runtime_error("edge encoding domain");
 struct Edge { uint64_t key; int weight; };
 std::vector<Edge> allowed;
 allowed.reserve(size_t(vertices) + graph->get_num_non_switchable_edges() + 2*size_t(graph->get_num_switchable_edges()));
 std::vector<int> degree(vertices), offsets(vertices+1), fixed;
 fixed.reserve(size_t(vertices) + graph->get_num_non_switchable_edges());
 std::queue<int> ready;
 auto add = [&](int u,int v,double weight) {
  if (u<0 || v<0 || u>=vertices || v>=vertices || !std::isfinite(weight) || weight<1 || weight>limit || std::floor(weight)!=weight)
   throw std::runtime_error("positive integer edge domain");
  allowed.push_back({(uint64_t(u)<<32) | uint64_t(v),int(weight)});
 };
 for (int u=0;u<vertices;++u) {
  degree[u]=graph->get_in_degree(u);
  if (!degree[u]) ready.push(u);
  const auto& fixed_type2=graph->non_switchable_type2_edges->get_out_neighbor_global_ids(u);
  const auto& type1=graph->type1_edges->get_out_neighbor_global_ids(u);
  std::set_union(fixed_type2.begin(),fixed_type2.end(),type1.begin(),type1.end(),std::back_inserter(fixed));
  offsets[u+1]=fixed.size();
  for (int j=offsets[u];j<offsets[u+1];++j) add(u,fixed[j],graph->edge_manager->get_edge(u,fixed[j]).cost);
  for (int v:graph->switchable_type2_edges->get_out_neighbor_global_ids(u)) {
   if (u<=0 || v+1>=vertices) throw std::runtime_error("reverse endpoint");
   const auto a=graph->get_agent_state_id(u), b=graph->get_agent_state_id(u-1);
   const auto c=graph->get_agent_state_id(v), d=graph->get_agent_state_id(v+1);
   if (a.first!=b.first || a.second!=b.second+1 || c.first!=d.first || d.second!=c.second+1)
    throw std::runtime_error("reverse endpoint mapping");
   if (graph->edge_manager->get_edge(u,v).cost!=1) throw std::runtime_error("Type2 weight");
   if (graph->edge_manager->get_edge(v+1,u-1).cost!=1) throw std::runtime_error("reverse weight");
   add(u,v,1);
   add(v+1,u-1,1);
  }
 }
 std::sort(allowed.begin(),allowed.end(),[](const Edge& a,const Edge& b){ return a.key<b.key; });
 int64_t total=0, excess=0;
 for (size_t i=0;i<allowed.size();++i) {
  const auto edge=allowed[i];
  if (i && edge.key==allowed[i-1].key) {
   if (edge.weight!=allowed[i-1].weight) throw std::runtime_error("conflicting edge weight");
  } else {
   if (total>limit-edge.weight) throw std::runtime_error("B domain");
   total+=edge.weight;
   excess+=edge.weight-1;
  }
 }
 int visited=0;
 while (!ready.empty()) {
  const int u=ready.front(); ready.pop(); ++visited;
  for (int j=offsets[u];j<offsets[u+1];++j)
   if (--degree[fixed[j]]==0) ready.push(fixed[j]);
 }
 if (visited!=vertices) throw std::runtime_error("cyclic fixed graph");
 // Any simple path uses at most vertices-1 edges, and the excess over
 // unit weights on its distinct edges is at most the excess of their union.
 const int64_t path_limit=use_path_limit && vertices>0 ? std::min(total,int64_t(vertices)-1+excess) : total;
 const int64_t q=2*path_limit+1, f=int64_t(robots)*(path_limit+q);
 if (q>limit || f>limit) throw std::runtime_error("key domain");
 return f;
}
}


#include "nlohmann/json.hpp"
#include <fstream>
#include <chrono>
#include <cstdlib>
namespace pilot{
using J=nlohmann::json;using Clock=std::chrono::steady_clock;inline auto epoch=Clock::now();inline int mode=0;inline long long calls=0,fallback=0,raised=0,changed=0;inline double group_us=0;inline std::string last_reason;
inline double now(){return std::chrono::duration<double>(Clock::now()-epoch).count();}
inline void numeric_check(){int64_t g=(1LL<<24)+1;float rounded=float(g);if(!(g>(1LL<<24)&&g==16777217&&int64_t(rounded)==16777216&&!group_reference::safe_sum(16777216,1)&&group_reference::safe_sum(16777215,1)))throw std::runtime_error("numeric boundary");}
inline void event(const char*name,float g,float f,size_t open){std::cout<<"pilot_event="<<J({{"event",name},{"seconds",now()},{"g",g},{"f",f},{"open",open},{"calls",calls},{"fallback",fallback},{"raised",raised},{"changed_initUB_test",changed},{"group_us",group_us}}).dump()<<std::endl;}

// This executable owns all inputs; no external Graph/L/R API or concurrent mutation.
inline const bool path_certificate = std::getenv("PATH_CERTIFICATE") != nullptr;
inline const bool compact_certificate = std::getenv("COMPACT_CERTIFICATE") != nullptr;
inline const bool audit_certificate = std::getenv("AUDIT_CERTIFICATE") != nullptr;
inline long long certificate_checks = 0;
inline bool certificate_mismatch = false;
inline const bool reuse_root = std::getenv("REUSE_SEARCH_ROOT") && std::string(std::getenv("REUSE_SEARCH_ROOT")) == "1";
inline const bool defer_preparation = std::getenv("DEFER_JOINT") != nullptr;
inline std::shared_ptr<Graph> pending_input, pending_root;
inline bool certified=false;inline const void* owner_paths=nullptr;
inline const void* owner_costs=nullptr;inline const void* owner_states=nullptr;
inline const void* owner_groups=nullptr;inline int64_t certified_F=0;
inline double certificate_us=0;inline std::string certificate_reason="not_requested";
inline void certify(const std::shared_ptr<Graph>&input,const std::shared_ptr<GroupManager>&groups,const std::shared_ptr<Graph>& search_root=nullptr){
 if(!mode)return;auto begin=Clock::now();
 try{
  auto root = search_root ? search_root : input->copy();
  if (!search_root) root->make_switchable();
  if (audit_certificate) {
   auto outcome = [&](bool compact) -> std::pair<int64_t,std::string> {
    try { return {compact ? admit_compact(root) : admit(root), ""}; }
    catch (const std::exception& e) { return {-1,e.what()}; }
   };
   ++certificate_checks;
   const auto old = outcome(false), replacement = outcome(true);
   // The rejection reason can differ on input violating multiple checks.
   if (old.first != replacement.first) {
    certificate_mismatch = true;
    throw std::runtime_error("certificate result mismatch");
   }
   if (replacement.first<0) throw std::runtime_error(replacement.second);
   certified_F=replacement.first;
  } else {
   certified_F=compact_certificate ? admit_compact(root,path_certificate) : admit(root);
  }
  if (!search_root) {
   // Historical initialization, retained for the control configuration.
   std::vector<std::pair<int,int>> none; int n=0,a=0,b=0;
   auto L=compute_longest_paths(nullptr,root,none,false,n,a,b);
   auto R=compute_reverse_longest_paths(nullptr,L,root,none,false,n,a,b);
   float g=0;
   for(int k=0;k<root->get_num_agents();k++)g+=(*L)[root->get_global_state_id(k,root->get_num_states(k)-1)];
  }
  owner_paths=input->paths.get();owner_costs=input->edge_manager.get();
  owner_states=input->curr_states.get();owner_groups=groups.get();
  certified=true;certificate_reason="positive_integer_closed_session";
  if(root_group_index::enabled)root_group_index::build(root,groups);
 }catch(const std::exception&e){certificate_reason=e.what();certified=false;}
 certificate_us=std::chrono::duration<double,std::micro>(Clock::now()-begin).count();
}
inline void prepare(const std::shared_ptr<Graph>& input,
                    const std::shared_ptr<GroupManager>& groups,
                    const std::shared_ptr<Graph>& root) {
 if (!mode) return;
 if (defer_preparation && root) {
  pending_input = input;
  pending_root = root;
  certificate_reason = "not_used";
 } else {
  certify(input, groups, root);
 }
}
inline void finish_preparation() {
 pending_input.reset();
 pending_root.reset();
}
inline bool shadow=std::getenv("SCREEN_SHADOW")&&std::string(std::getenv("SCREEN_SHADOW"))=="1";inline long long shadow_checked=0;
inline void bound(const std::shared_ptr<Graph>&graph,const std::shared_ptr<std::vector<COST_TYPE>>&L,const std::shared_ptr<std::vector<std::shared_ptr<std::map<int,COST_TYPE>>>>&R,const std::shared_ptr<GroupManager>&manager,COST_TYPE g,COST_TYPE&h,COST_TYPE ub,const SearchNode* node=nullptr){
 if(!mode)return; if(!policy_features::decide(g,h,ub,graph->get_num_switchable_edges()))return;
 if (pending_root) {
  certify(pending_input, manager, pending_root);
  finish_preparation();
 }
 auto start=Clock::now();float old=h;bool before=g+h<ub;if(!certified||graph->paths.get()!=owner_paths||graph->edge_manager.get()!=owner_costs||graph->curr_states.get()!=owner_states||manager.get()!=owner_groups){calls++;fallback++;last_reason="uncertified_or_foreign_session";return;}
 search_kernel::Result result;if(mode==1||mode==3){auto plain=full_search_kernel::compute(graph,L,R,manager,g,h,mode==3?2:1);result.h=plain.h;result.matching=plain.matching;result.fallback=plain.fallback;result.reason=plain.reason;result.matrix=std::move(plain.matrix);}else if(root_group_index::enabled)result=indexed_kernel::compute(graph,L,R,manager,g,h,mode,1,node);else result=search_kernel::compute(graph,L,R,manager,g,h,mode);
 if(shadow){auto truth=full_search_kernel::compute(graph,L,R,manager,g,h,mode==3?2:mode);if(result.fallback||truth.fallback||result.h!=truth.h||result.matching!=truth.matching||(mode==1&&result.matrix!=truth.matrix))throw std::runtime_error("SCREEN_SHADOW_MISMATCH");shadow_checked++;}
 if(root_group_index::enabled&&root_group_index::shadow){auto coefficients=profile_capture::last;auto original=search_kernel::compute(graph,L,R,manager,g,h,mode);if(coefficients!=profile_capture::last||original.h!=result.h||original.matching!=result.matching||original.fallback!=result.fallback||original.matrix!=result.matrix){std::ofstream("index-shadow-error.json")<<J({{"new_h",result.h},{"old_h",original.h},{"new_value",result.matching},{"old_value",original.matching},{"new_fallback",result.fallback},{"old_fallback",original.fallback},{"new_coefficients",coefficients.size()},{"old_coefficients",profile_capture::last.size()}}).dump();throw std::runtime_error("INDEX_VALUE_MISMATCH");}root_group_index::checked++;}
 h=result.h;calls++;fallback+=result.fallback;raised+=h>old;changed+=(before!=(g+h<ub));last_reason=result.reason;group_us+=std::chrono::duration<double,std::micro>(Clock::now()-start).count();}
inline void report(){root_group_index::report();policy_features::report();std::cout<<"screen_stats="<<J({{"shadow",shadow},{"shadow_checked",shadow_checked},{"groups",search_kernel::gate_groups},{"retained",search_kernel::gate_retained},{"edges",search_kernel::gate_edges}}).dump()<<std::endl;std::cout<<"joint_stats="<<J({{"exact_calls",(mode==3?full_search_kernel::exact_calls:search_kernel::exact_calls)},{"budget_calls",(mode==3?full_search_kernel::budget_calls:search_kernel::budget_calls)},{"skipped_components",(mode==3?full_search_kernel::skipped_components:search_kernel::skipped_components)},{"configurations",(mode==3?full_search_kernel::configurations:search_kernel::configurations)},{"max_component_groups",(mode==3?full_search_kernel::max_component_groups:search_kernel::max_component_groups)},{"profile_us",((mode==1||mode==3)?full_search_kernel::profile_us:search_kernel::profile_us)},{"solve_us",((mode==1||mode==3)?full_search_kernel::solve_us:search_kernel::solve_us)}}).dump()<<std::endl;std::cout<<"pilot_stats="<<J({{"mode",mode},{"certified",certified},{"certificate_us",certificate_us},{"certificate_F",certified_F},{"certificate_reason",certificate_reason},{"certificate_checks",certificate_checks},{"certificate_mismatch",certificate_mismatch},{"calls",calls},{"fallback",fallback},{"raised",raised},{"changed_initUB_test",changed},{"group_us",group_us},{"last_reason",last_reason},{"seconds",now()}}).dump()<<std::endl;}
inline void save_complete(const std::shared_ptr<Graph>&g){J out={{"vertices",g->get_num_states()},{"edges",J::array()},{"node_agent_state",J::array()},{"goals",J::array()}};for(int a=0;a<g->get_num_agents();a++)out["goals"].push_back(g->get_global_state_id(a,g->get_num_states(a)-1));for(int u=0;u<g->get_num_states();u++){out["node_agent_state"].push_back(g->get_agent_state_id(u));for(int v:g->get_out_neighbor_global_ids(u))out["edges"].push_back({u,v,g->edge_manager->get_edge(u,v).cost});}std::ofstream f("complete.json");f<<out.dump();f.flush();}
}
