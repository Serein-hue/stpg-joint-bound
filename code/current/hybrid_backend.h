#pragma once
#include "joint_core.h"
#include "bounded_joint.h"

#include <fstream>
#include <iostream>
#include <random>
#include <limits>
namespace hybrid_backend {
using I=joint_core::I;
struct Result { I value=0; int cuts=0, fallback=0, guard_fallback=0; };
inline bool safe_cut(const joint_core::Core& c,const joint_core::Component& part){
 // Conservative limits for this offline diagnostic, not a runtime guarantee.
 const uint64_t g=part.groups.size(), a=part.goals.size();
 if(!g||!a||g>10000||a>10000||g*a>10000 || g>256) return false;
 I upper=1; for(int goal:part.goals){int largest=0;for(int group:part.groups){const auto& row=c.groups[group];largest=std::max(largest,std::max(row.f[goal],row.b[goal]));}
  if(upper>std::numeric_limits<I>::max()/4-largest)return false;upper+=largest;}
 return true;
}
inline const bool capture_frontier = std::getenv("HYBRID_CAPTURE") != nullptr;
inline double frontier = -1, incumbent = -1;
inline int mode = 0;  // 0: enumerate; 1: cut; 2: cut with equality witness
inline long long candidates = 0, cuts = 0, witnessed = 0;

inline I covering_bound(const joint_core::Core& core, const joint_core::Component& part,
                        int* anchor = nullptr, I* forward = nullptr, I* reverse = nullptr) {
 I bound = -1;
 for (int g : part.groups) {
  I f = 0, b = 0;
  for (int a : part.goals) { f += core.groups[g].f[a]; b += core.groups[g].b[a]; }
  if (std::min(f, b) > bound) {
   bound = std::min(f, b);
   if (anchor) { *anchor = g; *forward = f; *reverse = b; }
  }
 }
 return bound;
}

inline bool covers(const joint_core::Core& core, const joint_core::Component& part,
                   const std::vector<int>& caps) {
 for (int g : part.groups) {
  bool forward = true, reverse = true;
  for (int a : part.goals) {
   forward = forward && core.groups[g].f[a] <= caps[a];
   reverse = reverse && core.groups[g].b[a] <= caps[a];
  }
  if (!forward && !reverse) return false;
 }
 return true;
}

inline Result hybrid(const std::vector<int>& P, int K, I budget=2000000, int cap=12, long long cut_us=2000) {
 if (K <= 0 || P.size() % (2 * size_t(K)) != 0 || std::any_of(P.begin(), P.end(), [](int x){return x < 0;}))
  throw std::invalid_argument("invalid_profile");
 const auto call_deadline = std::chrono::steady_clock::now() + std::chrono::microseconds(cut_us);
 auto core = joint_core::normalize(P, K);
 Result result;
 I work = 0, count = 0;
 for (int q : core.q) result.value += q;
 for (const auto& part : core.components) {
  const int n = part.groups.size(), a = part.goals.size();
  const I cost = n <= cap ? (I(1) << n) * n * a : budget + 1;
  if (n <= cap && cost <= budget - work) {
   result.value += joint_core::enumerate(core, part, count);
   work += cost;
   continue;
  }
  I lower = -1;
  if (mode && part.balanced && safe_cut(core, part)) {
   ++candidates;
   if (mode == 2) {
    int anchor; I forward, reverse;
    lower = covering_bound(core, part, &anchor, &forward, &reverse);
    const auto& group = core.groups[anchor];
    if ((forward == lower && covers(core, part, group.f)) ||
        (reverse == lower && covers(core, part, group.b))) {
     result.value += lower;
     ++witnessed;
     continue;
    }
   }
   try {
    joint_core::deadline = call_deadline;
    joint_core::timing_enabled = true;
    const I value = joint_core::mincut(core, part);
    joint_core::timing_enabled = false;
    result.value += value;
    ++result.cuts;
    ++cuts;
    continue;
   } catch (const std::exception&) {
    joint_core::timing_enabled = false;
    ++result.guard_fallback;
   }
  }
  result.value += lower >= 0 ? lower : covering_bound(core, part);
  ++result.fallback;
 }
 return result;
}
}
