#include "search_pilot.h"
#include "lazy_dispatch.h"
// Custom runner invoking the unmodified author search implementation.
#include "graph/generate_graph.h"
#include "Algorithm/Astar.h"
#include "Algorithm/graph_algo.h"
#include <fstream>
#include <cassert>
#include <queue>
extern int research_termination;
int main(int argc,char** argv) {
  std::cout.setf(std::ios::unitbuf);
  if(argc<2 || argc>4) return 2;
  const int limit = argc==4 ? std::stoi(argv[3]) : 16;
  pilot::mode=std::getenv("PILOT_MODE")?std::stoi(std::getenv("PILOT_MODE")):0;
  if(pilot::mode<0||pilot::mode>3)return 2;
  if(policy_features::policy=="cheap")pilot::mode=0;
  if (const char* mode = std::getenv("CUT_MODE")) hybrid_backend::mode = std::stoi(mode);
  pilot::numeric_check();
  auto graph=construct_graph(argv[1]);
  // Match simulate.cpp: grouping is constructed on the original, fixed plan.
  auto group_graph=graph->copy(); group_graph->make_switchable();
  auto groups=std::make_shared<GroupManager>(group_graph,*group_graph->curr_states,"all");
  if(argc>=3 && std::string(argv[2])!="-") {
    std::ifstream f(argv[2]); nlohmann::json j; f>>j;
    auto states=j.at("states").get<std::vector<int>>();
    auto ints=j.at("delay_steps").get<std::vector<int>>();
    std::vector<COST_TYPE> delays(ints.begin(),ints.end());
    graph->update_curr_states(states); graph->delay(delays);
  }
  if (!pilot::reuse_root) pilot::certify(graph,groups);
  Astar solver(limit,true,"conflict","wcg_greedy",true,true,1.0,1.0,-1,groups,0);
  auto solution=solver.solve(graph);
  if(!solution) { std::cout<<"status=timeout_or_failure\n"; return 3; }
  std::vector<size_t> degree(solution->get_num_states()); std::queue<int> q;
  for (int i=0;i<solution->get_num_states();++i) {
    degree[i]=solution->get_in_degree(i); if(!degree[i]) q.push(i);
  }
  int visited=0;
  while(!q.empty()) { int v=q.front();q.pop();++visited;
    for(int w:solution->get_out_neighbor_global_ids(v)) if(--degree[w]==0) q.push(w);
  }
  if(visited!=solution->get_num_states()) { std::cout<<"status=cycle\n";return 4; }
  if(solution->get_num_switchable_edges()!=0) { std::cout<<"status=unsettled\n";return 5; }
  int n=0,p=0,s=0; std::vector<std::pair<int,int>> fixed;
  auto distances=compute_longest_paths(nullptr,solution,fixed,false,n,p,s);
  float cost=0;
  for(int i=0;i<solution->get_num_agents();++i)
    cost+=(*distances)[solution->get_global_state_id(i,solution->get_num_states(i)-1)];
  nlohmann::json stats;solver.write_stats(stats);
  pilot::save_complete(solution);
  pilot::report();strong_pair_bridge::report();
  std::cout << "profile_filter=" << nlohmann::json({{"skipped_directions", indexed_kernel::skipped_directions}}).dump() << '\n';
  std::cout << "cut_stats=" << nlohmann::json({{"candidates", hybrid_backend::candidates},
    {"cuts", hybrid_backend::cuts}, {"witnessed", hybrid_backend::witnessed}}).dump() << '\n';
  lazy_dispatch::report();
  const char* reason = research_termination==1 ? "optimal_terminal" : research_termination==2 ? "optimal_exhausted" : research_termination==3 ? "timeout_feasible" : "unknown";
  std::cout<<"termination="<<reason<<"\nstatus=feasible\nacyclic_nodes="<<visited<<"\nremaining_switchable=0\ncost="<<cost<<"\nstats="<<stats.dump()<<"\n";
}
