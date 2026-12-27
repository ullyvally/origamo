#pragma once
#include <array>
#include <cstdint>
#include <functional>
#include <iosfwd>
#include <vector>
struct RuntimeItem { uint16_t field_00,field_02; int16_t x,y; uint16_t field_08,field_0a; bool active()const{return field_0a!=0xffff;} };
struct PuzzleMovingObject {bool active=false,dumped=false;unsigned type=0,selector=0;int x=0,y=344,previous_x=0,previous_y=0;bool stationary=false;};
struct ActionResult { bool accepted=false,complete=false; std::vector<unsigned> matched; std::vector<uint16_t> codes; };
struct GroupResult { std::vector<uint16_t> touched,completed; bool global_complete=false; };
extern const uint16_t kActionTable[7][4][4];
uint32_t puzzle_rng_step(uint32_t& state);
std::vector<RuntimeItem> make_runtime(const std::vector<std::array<uint16_t,6>>&);
int query_item(const std::vector<RuntimeItem>&,int x,int y,uint16_t code,std::ostream* trace=nullptr,unsigned query_number=0);
ActionResult apply_action(std::vector<RuntimeItem>&,unsigned outer,unsigned inner,int x,int y,std::ostream* trace=nullptr);
using SoundEventSink=std::function<void(unsigned,const char*)>;
ActionResult apply_action_with_sound(std::vector<RuntimeItem>&,unsigned outer,unsigned inner,int x,int y,const SoundEventSink&,std::ostream* trace=nullptr);
bool evaluate_completion(const std::vector<RuntimeItem>&);
GroupResult evaluate_action_groups(const std::vector<RuntimeItem>&,const std::vector<unsigned>&);
struct SnapPoint { int x=0,y=0; bool operator==(const SnapPoint&o)const{return x==o.x&&y==o.y;} };
SnapPoint action_origin(int mouse_x,int mouse_y,int image_width,int image_height);
SnapPoint snap_placement(const RuntimeItem& matched,int outline_origin_x,int outline_origin_y,int moving_origin_x,int moving_origin_y);
