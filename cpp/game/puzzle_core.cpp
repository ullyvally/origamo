#include "puzzle_core.h"
#include <cstdlib>
#include <ostream>
const uint16_t kActionTable[7][4][4]={
 {{1,0,0,0},{1,0,0,0},{1,0,0,0},{1,0,0,0}},
 {{2,0,0,0},{3,0,0,0},{4,0,0,0},{5,0,0,0}},
 {{2,3,0,0},{3,0,4,0},{5,4,0,0},{2,0,5,0}},
 {{2,4,0,0},{3,0,5,0},{2,4,0,0},{3,0,5,0}},
 {{5,3,0,0},{2,0,4,0},{5,3,0,0},{2,0,4,0}},
 {{2,1,0,0},{3,0,1,0},{1,4,0,0},{1,0,5,0}},
 {{1,3,0,0},{1,0,4,0},{5,1,0,0},{2,0,1,0}}
};
uint32_t puzzle_rng_step(uint32_t&s){s=s*0x343fdu+0x269ec3u;return(s>>16)&0x7fffu;}
std::vector<RuntimeItem> make_runtime(const std::vector<std::array<uint16_t,6>>&d){std::vector<RuntimeItem>v;v.reserve(d.size());for(auto&r:d)v.push_back({r[0],r[1],(int16_t)(r[2]<<1),(int16_t)(r[3]<<1),0,r[5]});return v;}
int query_item(const std::vector<RuntimeItem>&v,int x,int y,uint16_t code,std::ostream*t,unsigned qn){
  if(t)*t<<"q"<<qn<<" requested=("<<x<<","<<y<<") code="<<code<<"\n";
  for(size_t i=0;i<v.size();++i){const auto&r=v[i];if(!r.active())continue;int dx=int(r.x)-x,dy=int(r.y)-y;if(std::abs(dx)>=16||std::abs(dy)>=16)continue;
    if(t)*t<<" candidate index="<<i<<" record=("<<r.x<<","<<r.y<<") dx="<<dx<<" dy="<<dy<<" f00="<<r.field_00<<" f02="<<r.field_02<<" f08="<<r.field_08<<" f0a="<<r.field_0a;
    bool ok=false;if(r.field_08==0)ok=(r.field_00==0||uint16_t(r.field_00+1)==code);else if(r.field_08!=1&&r.field_00==0)ok=(code==2&&r.field_08==4)||(code==3&&r.field_08==5)||(code==4&&r.field_08==2)||(code==5&&r.field_08==3);
    if(t)*t<<(ok?" result=accepted-candidate":" result=terminal-rejection")<<"\n";
    return ok?int(i):-1; // ORIGAMOU 12dc:0054..00a2: nearby mismatch terminates.
  }if(t)*t<<"q"<<qn<<" result=none\n";return -1;
}
bool evaluate_completion(const std::vector<RuntimeItem>&v){for(auto&r:v)if(r.active()&&uint16_t(r.field_00+1)!=r.field_08)return false;return true;}
ActionResult apply_action(std::vector<RuntimeItem>&v,unsigned outer,unsigned inner,int x,int y,std::ostream*t){
  ActionResult out;if(outer>=7||inner>=4)return out;static const int dx[4]={0,32,0,32},dy[4]={0,0,32,32};auto&q=kActionTable[outer][inner];
  if(t)*t<<"action-table outer="<<outer<<" inner="<<inner<<" codes="<<q[0]<<","<<q[1]<<","<<q[2]<<","<<q[3]<<" origin=("<<x<<","<<y<<")\n";
  for(unsigned i=0;i<4;++i){if(!q[i]){if(t)*t<<"q"<<i<<" suppressed\n";continue;}int n=query_item(v,x+dx[i],y+dy[i],q[i],t,i);if(n<0){if(t)*t<<"action result=rejected at q"<<i<<"\n";return out;}out.matched.push_back(unsigned(n));out.codes.push_back(q[i]);}
  size_t m=0;for(unsigned i=0;i<4;++i)if(q[i]){auto&r=v[out.matched[m++]];uint16_t old=r.field_08;r.field_08=r.field_08?1:q[i];if(t)*t<<"mutation record="<<out.matched[m-1]<<" old="<<old<<" new="<<r.field_08<<"\n";}
  out.accepted=true;out.complete=evaluate_completion(v);if(t)*t<<"action result=accepted completion="<<out.complete<<"\n";return out;
}
ActionResult apply_action_with_sound(std::vector<RuntimeItem>&v,unsigned outer,unsigned inner,int x,int y,const SoundEventSink&sound,std::ostream*t){
  // FUN_12dc_01c4 calls 188f:02ee(0) at 0249 before its queries, then
  // calls event 1 at 03a9 on acceptance or event 0 at 0399 on rejection.
  if(sound)sound(0,"placement-prequery");
  ActionResult out=apply_action(v,outer,inner,x,y,t);
  if(sound)sound(out.accepted?1u:0u,out.accepted?"placement-accepted":"placement-rejected");
  return out;
}
GroupResult evaluate_action_groups(const std::vector<RuntimeItem>&v,const std::vector<unsigned>&matched){
  GroupResult out;if(matched.empty())return out;
  // ORIGAMOU 12dc:0467..049d processes the first two compact query results,
  // but processes equal field_02 values only once. The action table has at
  // most two non-zero entries.
  out.touched.push_back(v.at(matched[0]).field_02);
  if(matched.size()>1&&v.at(matched[1]).field_02!=out.touched[0])out.touched.push_back(v.at(matched[1]).field_02);
  for(uint16_t group:out.touched){bool done=true;for(const auto&r:v)if(r.active()&&r.field_02==group&&uint16_t(r.field_08-r.field_00)!=1){done=false;break;}if(done)out.completed.push_back(group);}
  // 12dc:050e..0549 performs the global scan only on a completed-group path.
  out.global_complete=!out.completed.empty()&&evaluate_completion(v);return out;
}
SnapPoint action_origin(int x,int y,int w,int h){SnapPoint p;p.x=x-(w>>1);p.y=y-(h>>1);return p;}
SnapPoint snap_placement(const RuntimeItem&r,int ox,int oy,int mx,int my){SnapPoint p;p.x=r.x-ox-mx;p.y=r.y-oy-my;return p;}
