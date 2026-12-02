#pragma once
#include "search_kernel.h"
#include "Algorithm/SearchNode.h"
#include "nlohmann/json.hpp"
namespace root_group_index {
struct Edge{int u,v;};
struct Group{int key=-1,raw=-1,reverse=-1;std::vector<Edge>edges;};
inline bool enabled=std::getenv("ROOT_GROUP_INDEX")&&std::string(std::getenv("ROOT_GROUP_INDEX"))=="1";
inline bool shadow=std::getenv("ROOT_GROUP_SHADOW")&&std::string(std::getenv("ROOT_GROUP_SHADOW"))=="1";
inline const bool ancestry = std::getenv("ANCESTOR_GROUPS") != nullptr;
inline const bool audit_ancestry = std::getenv("AUDIT_ANCESTRY") != nullptr;
inline std::vector<int> positions;
inline std::vector<uint64_t> removed;
inline uint64_t generation = 0;
inline long long indexed_nodes = 0, fallback_nodes = 0, checked_groups = 0;
inline bool built=false;inline int vertices=0;inline std::vector<Group>groups;
inline double init_us=0;inline long long checked=0,empty_retained=0;
inline void build(const std::shared_ptr<Graph>&root,const std::shared_ptr<GroupManager>&manager){
 auto start=std::chrono::steady_clock::now();std::map<int,Group>temporary;
 for(int u=0;u<root->get_num_states();u++)for(int v:root->switchable_type2_edges->get_out_neighbor_global_ids(u)){
  if(u<=0||v+1>=root->get_num_states()||root->edge_manager->get_edge(u,v).cost!=1)throw std::runtime_error("index unit edge domain");
  auto a=root->get_agent_state_id(u),b=root->get_agent_state_id(u-1),c=root->get_agent_state_id(v),d=root->get_agent_state_id(v+1);
  if(a.first!=b.first||a.second!=b.second+1||c.first!=d.first||d.second!=c.second+1)throw std::runtime_error("index reverse endpoints");
  int raw=manager->get_group_id(u,v),rev=manager->get_group_id(v+1,u-1);if(raw<0||rev<0)throw std::runtime_error("index group domain");
  auto&g=temporary[std::min(raw,rev)];if(g.raw<0){g.key=std::min(raw,rev);g.raw=raw;g.reverse=rev;}else if(g.raw!=raw||g.reverse!=rev)throw std::runtime_error("index polarity");
  g.edges.push_back({u,v});
 }
 groups.clear();for(auto&g:temporary)groups.push_back(std::move(g.second));vertices=root->get_num_states();built=true;
 if (ancestry) {
  positions.assign(manager->groups.size(), -1);
  removed.assign(groups.size(), 0);
  for (size_t pos=0; pos<groups.size(); ++pos) positions.at(groups[pos].key)=int(pos);
 }
 init_us=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count();
}
// At each step, one complete root group was fixed. If the chain cannot
// certify that fact, the caller uses the original graph membership queries.
inline bool mark_removed(const SearchNode* node) {
 if (!ancestry || !node) return false;
 ++generation;
 for (auto current = node; current && current->parent && current->parent->graph;
      current = current->parent.get()) {
  const int key = current->selected_group_id;
  if (key < 0 || size_t(key) >= positions.size() || positions[key] < 0) return false;
  const auto position = positions[key];
  const int edge_delta = current->parent->graph->get_num_switchable_edges() - current->graph->get_num_switchable_edges();
  if (removed[position] == generation || edge_delta != int(groups[position].edges.size())) return false;
  removed[position] = generation;
 }
 return true;
}

inline void report(){std::cout<<"index_stats="<<nlohmann::json({{"enabled",enabled},{"built",built},{"groups",groups.size()},{"init_us",init_us},{"shadow_checked",checked},{"empty_retained",empty_retained},{"indexed_nodes",indexed_nodes},{"fallback_nodes",fallback_nodes},{"checked_groups",checked_groups}}).dump()<<std::endl;}
}
