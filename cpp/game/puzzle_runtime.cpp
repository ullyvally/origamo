#include "puzzle_runtime.h"
#include <algorithm>
#include <stdexcept>

namespace {
constexpr int belt_y=344,spawn_x=650,dump_x=480,dump_y=260,dump_exit=641;
constexpr int screen_width=640,screen_height=400;
}

void PuzzleRuntime::reset(const LevelDefinition&definition,const std::vector<RuntimeItem>&items,const std::array<PuzzlePieceGeometry,28>*pieces,uint32_t seed){
  if(!pieces)throw std::runtime_error("null puzzle geometry");
  definition_=&definition;pieces_=pieces;state_=PuzzleRuntimeState();state_.items=items;state_.rng=seed;
  for(int n=0;n<definition_->belt;++n){auto&o=state_.moving[allocate()];o.active=true;o.type=random15()%7;o.x=14+70*n;o.y=belt_y;o.previous_x=o.x;o.previous_y=o.y;}
}
uint32_t PuzzleRuntime::random15(){return puzzle_rng_step(state_.rng);}
int PuzzleRuntime::allocate(){for(size_t i=0;i<state_.moving.size();++i)if(!state_.moving[i].active){if(i+1>state_.pool_high_water)state_.pool_high_water=unsigned(i+1);return int(i);}throw std::runtime_error("moving-object pool exceeded recovered 49-entry bound");}
void PuzzleRuntime::spawn(){auto&o=state_.moving[allocate()];bool queued=state_.queued_type>=0;o=PuzzleMovingObject();o.active=true;o.type=queued?unsigned(state_.queued_type):random15()%7;state_.queued_type=-1;o.x=spawn_x;o.y=belt_y;state_.countdown=pieces_->at(o.type*4).width+definition_->runtime_spacing;}
bool PuzzleRuntime::moving_hit(const PuzzleMovingObject&o,int x,int y,bool strict)const{if(!o.active)return false;const auto&im=pieces_->at(o.type*4+o.selector);if(x<o.x||x>=o.x+im.width||y<o.y||y>=o.y+im.height)return false;unsigned q=kActionTable[o.type][o.selector][x>o.x+32?1:0];return !strict?(q>=1&&q<=5):(q==1||q==2||q==5||(q==4&&y<o.y+16)||(q==3&&y>=o.y+16));}
int PuzzleRuntime::hit(int x,int y,bool strict)const{for(size_t i=0;i<state_.moving.size();++i)if(moving_hit(state_.moving[i],x,y,strict))return int(i);return -1;}
int PuzzleRuntime::pickup(int x,int y)const{int original=hit(x,y,false);if(original<0)return -1;const auto&first=state_.moving[original];if(first.y!=belt_y)return original;auto opaque=[&](const PuzzleMovingObject&o){const auto&im=pieces_->at(o.type*4+o.selector);int sx=x-(o.x-im.origin_x),sy=y-(o.y-im.origin_y);return sx>=0&&sx<im.width&&sy>=0&&sy<im.height&&im.opaque[size_t(sy)*im.width+sx];};if(opaque(first))return original;for(size_t i=0;i<state_.moving.size();++i)if(int(i)!=original&&state_.moving[i].y==belt_y&&moving_hit(state_.moving[i],x,y,false)&&opaque(state_.moving[i]))return int(i);return original;}
bool PuzzleRuntime::pickup_point(unsigned object_id,int&x,int&y)const{
  if(object_id>=state_.moving.size())return false;
  const auto&o=state_.moving[object_id];
  if(!o.active||o.y!=belt_y)return false;
  const auto&im=pieces_->at(o.type*4+o.selector);
  // Search only input coordinates reachable on the actual 640x400 game screen.
  // Spawned belt pieces initially sit at x=650; raw mouse/replay APIs remain
  // unchanged, but semantic PICK must never select them while off-screen.
  const int start_x=std::max(0,o.x),end_x=std::min(screen_width,o.x+im.width);
  const int start_y=std::max(0,o.y),end_y=std::min(screen_height,o.y+im.height);
  for(int py=start_y;py<end_y;++py)
    for(int px=start_x;px<end_x;++px)
      if(pickup(px,py)==int(object_id)){x=px;y=py;return true;}
  return false;
}
bool PuzzleRuntime::blocked(const PuzzleMovingObject&o)const{unsigned q=kActionTable[o.type][o.selector][0];int x=o.x-1;if(q==1||q==3||q==4)return hit(x,o.y,true)>=0||hit(x,o.y+30,true)>=0;if(q==2)return hit(x,o.y+30,true)>=0;if(q==5)return hit(x,o.y,true)>=0;return true;}
bool PuzzleRuntime::dump_occupied()const{for(const auto&o:state_.moving)if(o.active&&o.y!=belt_y)return true;return false;}
void PuzzleRuntime::retire(PuzzleTransition&t){for(unsigned count=0;count<10;++count){int found=-1,best=0x244;for(size_t i=0;i<state_.moving.size();++i)if(state_.moving[i].active&&state_.moving[i].y==belt_y&&state_.moving[i].x<best){best=state_.moving[i].x;found=int(i);}if(found<0)break;state_.moving[found].active=false;t.retired[t.retired_count++]=unsigned(found);}}
PuzzleTransition PuzzleRuntime::tick(){PuzzleTransition t;if(state_.completed||state_.failed)return t;++state_.ticks;if(--state_.countdown<1)spawn();bool moving_inside=false,stopped_outside=false;for(const auto&o:state_.moving)if(o.active&&o.y==belt_y){if(!o.stationary&&o.x<0x280)moving_inside=true;if(o.stationary&&o.x>0x280)stopped_outside=true;}if(stopped_outside&&!moving_inside){state_.failed=true;t.loss=PuzzleLossReason::BlockedBelt;t.sound(9);}for(auto&o:state_.moving)if(o.active){if(o.y!=belt_y){o.x+=definition_->movement;if(o.x>=dump_exit){state_.queued_type=int(o.type);o.active=false;++state_.dumped;t.sound(7);if(state_.dumped>=50&&!state_.failed){state_.failed=true;t.loss=PuzzleLossReason::DumpLimit;t.sound(9);}}continue;}if(o.x>=15&&!blocked(o))o.x-=definition_->movement;}for(auto&o:state_.moving)if(o.active){o.stationary=o.x==o.previous_x&&o.y==o.previous_y;o.previous_x=o.x;o.previous_y=o.y;}return t;}
PuzzleTransition PuzzleRuntime::finish_action(const ActionResult&a,unsigned type,unsigned orientation){PuzzleTransition t;t.action=a;t.piece_type=type;t.piece_orientation=orientation;t.click=a.accepted?PuzzleClickKind::PlacementAccepted:PuzzleClickKind::PlacementRejected;if(!a.accepted)return t;t.groups=evaluate_action_groups(state_.items,a.matched);for(uint16_t group:t.groups.completed){(void)group;t.sound(3);retire(t);}state_.completed=t.groups.global_complete;if(state_.completed)t.sound(10);return t;}
PuzzleTransition PuzzleRuntime::left_click(int x,int y){PuzzleTransition t;if(state_.completed||state_.failed)return t;if(!state_.selected){int i=pickup(x,y);if(i>=0&&state_.moving[i].y==belt_y){state_.selected=true;state_.selected_type=state_.moving[i].type;state_.selected_orientation=state_.moving[i].selector;state_.moving[i].active=false;t.click=PuzzleClickKind::Pickup;t.piece_type=state_.selected_type;t.sound(8);}else{t.click=PuzzleClickKind::Miss;t.sound(5);}return t;}if(x>0x1df&&y>0xa9&&y<0x146){t.click=PuzzleClickKind::Dump;if(!dump_occupied()){auto&o=state_.moving[allocate()];o=PuzzleMovingObject();o.active=true;o.dumped=true;o.x=dump_x;o.y=dump_y;o.type=state_.selected_type;o.selector=state_.selected_orientation;while(pieces_->at(o.type*4+o.selector).height>32){o.selector=(o.selector+1)%4;++t.dump_rotations;t.sound(6);}t.piece_type=o.type;t.piece_orientation=o.selector;state_.selected=false;t.sound(4);}return t;}unsigned type=state_.selected_type,orientation=state_.selected_orientation;const auto&im=pieces_->at(type*4+orientation);SnapPoint origin=action_origin(x,y,im.width,im.height);t.sound(0,PuzzleSoundSource::PlacementPrequery);ActionResult action=apply_action(state_.items,type,orientation,origin.x,origin.y);t.sound(action.accepted?1:0,action.accepted?PuzzleSoundSource::PlacementAccepted:PuzzleSoundSource::PlacementRejected);PuzzleTransition post=finish_action(action,type,orientation);PuzzleTransition result=post;result.sound_count=0;for(unsigned i=0;i<t.sound_count;++i)result.sound(t.sounds[i],t.sound_sources[i]);for(unsigned i=0;i<post.sound_count;++i)result.sound(post.sounds[i],post.sound_sources[i]);if(action.accepted)state_.selected=false;return result;}
PuzzleTransition PuzzleRuntime::right_click(){PuzzleTransition t;if(state_.selected&&!state_.completed&&!state_.failed){t.click=PuzzleClickKind::None;t.piece_type=state_.selected_type;t.piece_orientation=state_.selected_orientation;state_.selected_orientation=(state_.selected_orientation+1)%4;t.sound(6);}return t;}
PuzzleTransition PuzzleRuntime::diagnostic_complete_group(uint16_t group){ActionResult a;a.accepted=true;for(size_t i=0;i<state_.items.size();++i)if(state_.items[i].active()&&state_.items[i].field_02==group){state_.items[i].field_08=uint16_t(state_.items[i].field_00+1);if(a.matched.empty())a.matched.push_back(unsigned(i));}if(a.matched.empty())throw std::runtime_error("diagnostic group has no active records");return finish_action(a,0,0);}
