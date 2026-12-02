#pragma once
#include "root_group_index.h"
#include "hybrid_backend.h"
#include <nlohmann/json.hpp>
#include <fstream>
namespace indexed_kernel {
using namespace search_kernel;
inline const bool skip_satisfied = std::getenv("SKIP_SATISFIED") != nullptr;
inline const bool verify_skips = std::getenv("VERIFY_SKIPS") != nullptr;
inline const bool pair_only = std::getenv("INDEXED_PAIR_ONLY") != nullptr;
inline const bool trace_bounds = std::getenv("TRACE_INDEXED_BOUNDS") != nullptr;
inline long long skipped_directions = 0;

template<class Profiles, class Matrix>
int64_t pair_bound(const Profiles& profiles, int agents, Matrix& matrix) {
 matrix.assign(size_t(agents) * agents, 0);
 for (const auto& entry : profiles) {
  const auto& profile = entry.second;
  if (std::none_of(profile.F.begin(), profile.F.end(), [](int64_t x) { return x > 0; }) ||
      std::none_of(profile.B.begin(), profile.B.end(), [](int64_t x) { return x > 0; })) continue;
  for (int a = 0; a < agents; ++a) {
   if (profile.F[a] <= 0) continue;
   for (int b = 0; b < agents; ++b) {
    if (a == b || profile.B[b] <= 0) continue;
    const auto value = std::min(profile.F[a], profile.B[b]);
    matrix[a * agents + b] = matrix[b * agents + a] =
        std::max(matrix[a * agents + b], value);
   }
  }
 }
 std::vector<bool> used(agents, false);
 int64_t total = 0;
 while (true) {
  int first = -1, second = -1;
  int64_t best = 0;
  for (int a = 0; a < agents; ++a) {
   if (used[a]) continue;
   for (int b = a + 1; b < agents; ++b) {
    if (used[b] || matrix[a * agents + b] <= best) continue;
    first = a;
    second = b;
    best = matrix[a * agents + b];
   }
  }
  if (first < 0) return total;
  total += best;
  used[first] = used[second] = true;
 }
}

inline Result compute(const std::shared_ptr<Graph>&graph,const std::shared_ptr<std::vector<COST_TYPE>>&L,const std::shared_ptr<std::vector<std::shared_ptr<std::map<int,COST_TYPE>>>>&R,const std::shared_ptr<GroupManager>&manager,COST_TYPE g,COST_TYPE old_h,int mode,double astar_weight=1,const SearchNode* node=nullptr){
 auto clock_start=std::chrono::steady_clock::now();Result out;out.h=old_h;auto fail=[&](const char*s){out.reason=s;out.matrix.clear();return out;};
 if(astar_weight!=1||!safe_sum(g,old_h))return fail("unsupported_old_key_or_weight");
 int K=graph->get_num_agents(),V=graph->get_num_states();std::vector<int>goals(K);int64_t exact_g=0;
 for(int a=0;a<K;a++){goals[a]=graph->get_global_state_id(a,graph->get_num_states(a)-1);if(!small_integer((*L)[goals[a]]))return fail("goal_not_small_integer");exact_g+=int64_t((*L)[goals[a]]);}
 if(exact_g>EXACT_LIMIT||exact_g!=int64_t(g))return fail("base_float_sum_mismatch");
 struct Profiles{int raw=-1,reverse=-1;std::vector<int64_t>F,B;};std::map<int,Profiles>profiles;


 if(!root_group_index::built||root_group_index::vertices!=V)return fail("root_index_unavailable");
 long long expected_edges=0;int kept=0;
 const bool marked = root_group_index::mark_removed(node);
 if (marked) ++root_group_index::indexed_nodes;
 else if (root_group_index::ancestry) ++root_group_index::fallback_nodes;
 for(size_t pos=0; pos<root_group_index::groups.size(); ++pos){
  const auto& item = root_group_index::groups[pos];
  const auto first = item.edges.front();
  bool active = marked ? root_group_index::removed[pos] != root_group_index::generation :
      graph->switchable_type2_edges->get_out_neighbor_global_ids(first.u).count(first.v)!=0;
  if (marked && root_group_index::audit_ancestry) {
   for (const auto edge : item.edges) {
    bool actual = graph->switchable_type2_edges->get_out_neighbor_global_ids(edge.u).count(edge.v)!=0;
    if (actual != active) throw std::runtime_error("Ancestry marked an incorrect active group");
   }
   ++root_group_index::checked_groups;
  }
  if(root_group_index::shadow)for(auto e:item.edges){bool actual=graph->switchable_type2_edges->get_out_neighbor_global_ids(e.u).count(e.v)!=0;if(actual!=active)throw std::runtime_error("PARTIAL_ROOT_GROUP");}
  if(!active)continue;expected_edges+=item.edges.size();gate_groups++;gate_edges+=item.edges.size();
  bool fclear=true,bclear=true;
  for(auto e:item.edges){fclear=fclear&&(int64_t((*L)[e.u])+1<=int64_t((*L)[e.v]));bclear=bclear&&(int64_t((*L)[e.v+1])+1<=int64_t((*L)[e.u-1]));}
  if(fclear||bclear)continue;gate_retained++;kept++;
  auto &P=profiles[item.key];P.raw=item.raw;P.reverse=item.reverse;P.F.assign(K,0);P.B.assign(K,0);
  for(auto e:item.edges)for(int d=0;d<2;d++){
   int src=d?e.v+1:e.u,dst=d?e.u-1:e.v;auto&values=d?P.B:P.F;
   const bool satisfied = skip_satisfied && int64_t((*L)[src])+1 <= int64_t((*L)[dst]);
   if (satisfied) {
    ++skipped_directions;
    // Compare against the unfiltered contribution in separate diagnostic runs.
    if (verify_skips) for (auto x : *(*R)[dst]) {
     if (x.first < 0 || x.first >= K || !small_integer(x.second) ||
         int64_t((*L)[src])+1+int64_t(x.second) > int64_t((*L)[goals[x.first]]))
       throw std::runtime_error("Skipped direction had a positive or invalid contribution");
    }
    continue;
   }
   for(auto x:*(*R)[dst]){
    if(x.first<0||x.first>=K||!small_integer(x.second))return fail("indexed_R_domain");
    int64_t path=int64_t((*L)[src])+1+int64_t(x.second);if(path>EXACT_LIMIT)return fail("path_sum_out_of_exact_range");
    values[x.first]=std::max(values[x.first],std::max<int64_t>(0,path-int64_t((*L)[goals[x.first]])));
   }
  }
 }
 if(expected_edges!=graph->get_num_switchable_edges())return fail("root_group_partition_changed");
 if(!kept)root_group_index::empty_retained++;
 profile_capture::update(profiles);

 profile_us+=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-clock_start).count();
 auto solve_start=std::chrono::steady_clock::now();int64_t wide=0;bool use_pair=mode==1||pair_only;
 if(mode==2&&!pair_only){std::vector<int>P;P.reserve(profiles.size()*2*K);
  for(auto&row:profiles){for(auto x:row.second.F)P.push_back(int(x));for(auto x:row.second.B)P.push_back(int(x));}
  try {auto answer=hybrid_backend::hybrid(P,K);wide=answer.value;use_pair=!(std::getenv("PAIR_ABLATE") && std::string(std::getenv("PAIR_ABLATE"))=="1") || answer.fallback;
   if(std::getenv("HYBRID_CAPTURE")){std::ofstream f("hybrid-profile.jsonl",std::ios::app);f<<nlohmann::json({{"K",K},{"P",P},{"hybrid",answer.value},{"fallback",answer.fallback},{"cuts",answer.cuts},{"old_h",old_h},{"g",g},{"frontier",hybrid_backend::frontier},{"incumbent",hybrid_backend::incumbent}}).dump()<<"\n";}
   skipped_components+=answer.fallback;if(answer.fallback)budget_calls++;else exact_calls++;
  } catch(const std::exception&){return fail("hybrid_exception_preserve_old_h");}
 }
 int64_t pair = use_pair ? pair_bound(profiles, K, out.matrix) : -1;
 wide = std::max(wide, pair);
 solve_us+=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-solve_start).count();
 int64_t final=std::max<int64_t>(int64_t(old_h),wide);if(!safe_sum(g,double(final)))return fail("final_g_plus_h_out_of_exact_range");
 if (trace_bounds && !pair_only && mode == 2) {
  if (!use_pair) {
   decltype(out.matrix) trace_matrix;
   pair = pair_bound(profiles, K, trace_matrix);
  }
  static std::ofstream trace("indexed-bounds.jsonl");
  trace << nlohmann::json{{"g", g}, {"groups", kept}, {"old_h", old_h},
                         {"pair_h", std::max(int64_t(old_h), pair)}, {"joint_h", final}}.dump() << '\n';
 }
 out.h=COST_TYPE(final);out.matching=wide;out.fallback=false;out.reason="small_integer_exact_or_covering_fallback";return out;
}
}
