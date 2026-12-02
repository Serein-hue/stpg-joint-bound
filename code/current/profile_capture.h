#pragma once
#include <vector>
#include <cstdint>
#include <cstdlib>
#include <string>
namespace profile_capture {
inline bool enabled=std::getenv("PROFILE_CAPTURE")&&std::string(std::getenv("PROFILE_CAPTURE"))=="1";
inline std::vector<int64_t> last;
template<class T>inline void update(const T&profiles){
 if(!enabled)return;last.clear();
 for(auto&row:profiles){last.push_back(row.first);last.push_back(row.second.F.size());for(auto x:row.second.F)last.push_back(x);for(auto x:row.second.B)last.push_back(x);}
}
}
