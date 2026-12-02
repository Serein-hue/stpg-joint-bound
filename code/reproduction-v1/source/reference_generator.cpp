#include "graph/generate_graph.h"
#include "Algorithm/graph_algo.h"
#include "group/group.h"

#include "nlohmann/json.hpp"
#include <fstream>
#include <chrono>
using J=nlohmann::json;
void require(bool b,const char*s){if(!b)throw std::runtime_error(s);}
std::shared_ptr<Graph>restore(const J&task,std::shared_ptr<GroupManager>&groups){
 auto graph=construct_graph(task["path"].get<std::string>().c_str());auto gg=graph->copy();gg->make_switchable();groups=std::make_shared<GroupManager>(gg,*gg->curr_states,"all");std::ifstream sf(task["input"].get<std::string>());J sit;sf>>sit;graph->update_curr_states(sit["states"].get<std::vector<int>>());graph->delay(sit["delay_steps"].get<std::vector<COST_TYPE>>());graph->make_switchable();
 if(task["snapshot"]=="-")return graph;
 std::ifstream f(task["snapshot"].get<std::string>());J node;f>>node;std::map<std::pair<int,int>,float>fixed;std::map<std::pair<int,int>,J>sw;for(auto e:node["fixed"])fixed[{e[0],e[1]}]=e[2];for(auto e:node["switches"])sw[{e[0],e[1]}]=e;
 if(task["mode"]=="snapshot"){
  std::map<int,std::vector<std::pair<int,int>>>pending;std::map<int,bool>reverse;
  for(int u=0;u<graph->get_num_states();u++)for(int v:graph->switchable_type2_edges->get_out_neighbor_global_ids(u)){if(sw.count({u,v}))continue;bool a=fixed.count({u,v}),b=fixed.count({v+1,u-1});require(a!=b,"direction missing/ambiguous");int g=groups->get_group_id(u,v);if(reverse.count(g))require(reverse[g]==b,"restore polarity");reverse[g]=b;pending[g].push_back({u,v});}
  for(auto x:pending)graph->fix_switchable_type2_edges(x.second,reverse[x.first],true);
 }
 std::map<std::pair<int,int>,float>actual;std::map<std::pair<int,int>,J>asw;
 for(int u=0;u<graph->get_num_states();u++){require(J(graph->get_agent_state_id(u))==node["node_agent_state"][u],"node map");for(int v:graph->get_out_neighbor_global_ids(u))actual[{u,v}]=graph->edge_manager->get_edge(u,v).cost;for(int v:graph->switchable_type2_edges->get_out_neighbor_global_ids(u))asw[{u,v}]=J::array({u,v,graph->edge_manager->get_edge(u,v).cost,groups->get_group_id(u,v),groups->get_group_id(v+1,u-1)});}
 require(actual==fixed&&asw==sw,"full graph mismatch");return graph;
}
int main(int argc,char**argv){try{std::ifstream f(argv[1]);J d;f>>d;int idx=0;for(auto c:d["cases"]){J t={{"path",c["path"]},{"input",c["input"]},{"snapshot","-"}};std::shared_ptr<GroupManager> groups;auto g=restore(t,groups);J r={{"vertices",g->get_num_states()},{"goals",J::array()},{"node_agent_state",J::array()},{"root_edges",J::array()},{"full_edges",J::array()}};for(int a=0;a<g->get_num_agents();a++)r["goals"].push_back(g->get_global_state_id(a,g->get_num_states(a)-1));for(int u=0;u<g->get_num_states();u++){r["node_agent_state"].push_back(g->get_agent_state_id(u));for(int v:g->get_out_neighbor_global_ids(u))r["root_edges"].push_back({u,v,g->edge_manager->get_edge(u,v).cost});for(int v:g->switchable_type2_edges->get_out_neighbor_global_ids(u))r["full_edges"].push_back({u,v,g->edge_manager->get_edge(u,v).cost,0,groups->get_group_id(u,v),groups->get_group_id(v+1,u-1)});}std::ofstream out(std::string(argv[2])+"/"+std::to_string(idx++)+".json");out<<r.dump();}std::cout<<"REFERENCES "<<idx<<std::endl;}catch(const std::exception&e){std::cerr<<e.what()<<std::endl;return 1;} }