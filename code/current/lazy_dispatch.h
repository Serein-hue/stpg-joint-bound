#pragma once
#include "Algorithm/SearchNode.h"
#include <unordered_map>
namespace lazy_dispatch {
inline bool enabled=std::getenv("LAZY_BOUND")&&std::string(std::getenv("LAZY_BOUND"))=="1";
struct Meta {bool evaluated=false;long long pairs=0,active=0,degree=0;};
inline std::unordered_map<const void*,Meta> states;
inline long long evaluated=0,reinserted=0,discarded=0;
inline void generated(const void* p){if(enabled)states[p]={false,policy_features::positive_pairs,policy_features::active_vertices,policy_features::max_degree};}
enum Action {Expand,Requeue,Discard};
// Called only after removal from OPEN; never mutate an in-heap key.
inline Action evaluate(const std::shared_ptr<SearchNode>&node,const std::shared_ptr<GroupManager>&manager,COST_TYPE ub){
 if(!enabled)return Expand;
 auto it=states.find(node.get());if(it==states.end())throw std::runtime_error("missing lazy metadata");
 auto &m=it->second;
 if(m.evaluated){states.erase(it);return Expand;}
 m.evaluated=true;evaluated++;
 policy_features::positive_pairs=m.pairs;policy_features::active_vertices=m.active;policy_features::max_degree=m.degree;
 auto old_f=node->f;
 pilot::bound(node->graph,node->longest_path_lengths,node->reverse_longest_path_lengths,manager,node->g,node->h,ub,node.get());
 node->f=node->g+node->h;
 if(node->f>=ub){states.erase(it);discarded++;return Discard;}
 if(node->f>old_f){reinserted++;return Requeue;}
 states.erase(it);return Expand;
}
inline void report(){std::cout<<"lazy_stats="<<nlohmann::json({{"enabled",enabled},{"evaluated",evaluated},{"reinserted",reinserted},{"discarded",discarded},{"pending_metadata",states.size()}}).dump()<<std::endl;}
}
