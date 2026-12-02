#pragma once
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
#include "nlohmann/json.hpp"
namespace policy_features {
using Clock=std::chrono::steady_clock;
inline std::string policy=std::getenv("BOUND_POLICY")?std::getenv("BOUND_POLICY"):"always";
inline long long seen=0,eligible=0,invoked=0,cheap_pruned=0,skipped=0;
inline long long observed=0,positive_pairs=0,active_vertices=0,max_degree=0;
inline long long eligible_coupled=0,eligible_close=0;
inline double feature_us=0,decision_us=0;
// Observe an ALREADY BUILT author WCG, before the expensive group profile.
// Only the coupling policy pays for this O(K^2) non-mutating inspection.
template<class T> inline void observe(const std::vector<T>&w,int k){
 if(policy!="coupling")return;
 auto start=Clock::now(); positive_pairs=0;active_vertices=0;max_degree=0;
 for(int i=0;i<k;i++){int deg=0;for(int j=0;j<k;j++)if(j!=i&&w[i*k+j]>0)deg++;
  positive_pairs+=deg;active_vertices+=deg>0;max_degree=std::max<long long>(max_degree,deg);}
 positive_pairs/=2;observed++;
 feature_us+=std::chrono::duration<double,std::micro>(Clock::now()-start).count();
}
inline bool decide(double g,double h,double ub,int remaining_edges){
 auto start=Clock::now();seen++;bool yes=false;
 if(policy=="always")yes=true;
 else if(policy=="cheap")yes=false;
 else if(g+h>=ub){cheap_pruned++;}
 else {
  eligible++;double gap=ub-g-h;bool close=gap<=std::max(1.0,h);
  eligible_close+=close;eligible_coupled+=max_degree>=2;
  if(policy=="never")yes=false;
  else if(policy=="prune")yes=true;
  else if(policy=="fixed4")yes=(eligible-1)%4==0;
  else if(policy=="gap")yes=close;
  else if(policy=="coupling")yes=max_degree>=2;
  else throw std::runtime_error("unknown bound policy");
 }
 invoked+=yes;skipped+=!yes;
 decision_us+=std::chrono::duration<double,std::micro>(Clock::now()-start).count();
 return yes;
}
inline void report(){
 std::cout<<"policy_stats="<<nlohmann::json({{"policy",policy},{"seen",seen},
 {"eligible",eligible},{"invoked",invoked},{"skipped",skipped},{"cheap_pruned",cheap_pruned},
 {"eligible_close",eligible_close},{"eligible_coupled",eligible_coupled},
 {"observed",observed},{"feature_us",feature_us},{"decision_us",decision_us}}).dump()<<std::endl;
}
}
