#pragma once
#include "joint_core.h"
namespace bounded_joint {
using I=joint_core::I;
struct Answer {I value=0,configurations=0,work=0;int components=0,skipped=0,max_groups=0;};
// Skip an entire component before enumeration. Its single-group bound covers
// every orientation; a minimum of only the visited orientations would not.
inline Answer solve(const std::vector<int>&P,int K,I budget=2000000,int cap=12){
 auto c=joint_core::normalize(P,K);Answer r;for(int q:c.q)r.value+=q;
 for(const auto&part:c.components){
  int n=part.groups.size(),A=part.goals.size();r.components++;r.max_groups=std::max(r.max_groups,n);
  I cost=n<=cap?(I(1)<<n)*n*A:budget+1;
  if(n<=cap&&cost<=budget-r.work){r.value+=joint_core::enumerate(c,part,r.configurations);r.work+=cost;}
  else {I lower=0;for(int g:part.groups){I f=0,b=0;for(int a:part.goals){f+=c.groups[g].f[a];b+=c.groups[g].b[a];}lower=std::max(lower,std::min(f,b));}r.value+=lower;r.skipped++;}
 }
 return r;
}
}
