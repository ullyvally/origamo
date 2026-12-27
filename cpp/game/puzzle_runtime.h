#pragma once
#include "level_definition.h"
#include "puzzle_core.h"
#include <array>
#include <cstdint>
#include <vector>

struct PuzzlePieceGeometry {
  int width=0,height=0,origin_x=0,origin_y=0;
  std::vector<uint8_t> opaque;
};

enum class PuzzleClickKind : uint8_t { None,Miss,Pickup,Dump,PlacementAccepted,PlacementRejected };
enum class PuzzleLossReason : uint8_t { None,BlockedBelt,DumpLimit };
enum class PuzzleSoundSource : uint8_t { Gameplay,PlacementPrequery,PlacementAccepted,PlacementRejected };

struct PuzzleTransition {
  PuzzleClickKind click=PuzzleClickKind::None;
  PuzzleLossReason loss=PuzzleLossReason::None;
  unsigned piece_type=0,piece_orientation=0,dump_rotations=0;
  ActionResult action;
  GroupResult groups;
  std::array<unsigned,10> retired{};
  unsigned retired_count=0;
  std::array<unsigned,8> sounds{};
  std::array<PuzzleSoundSource,8> sound_sources{};
  unsigned sound_count=0;
  void sound(unsigned event,PuzzleSoundSource source=PuzzleSoundSource::Gameplay){sounds.at(sound_count)=event;sound_sources.at(sound_count++)=source;}
};

struct PuzzleRuntimeState {
  std::vector<RuntimeItem> items;
  std::array<PuzzleMovingObject,49> moving{};
  bool selected=false;
  unsigned selected_type=0,selected_orientation=0;
  uint32_t rng=1;
  int countdown=5,queued_type=-1;
  unsigned ticks=0,dumped=0,pool_high_water=0;
  bool completed=false,failed=false;
};

class PuzzleRuntime {
public:
  void reset(const LevelDefinition&,const std::vector<RuntimeItem>&,const std::array<PuzzlePieceGeometry,28>*,uint32_t);
  PuzzleTransition tick();
  PuzzleTransition left_click(int x,int y);
  PuzzleTransition right_click();
  PuzzleTransition diagnostic_complete_group(uint16_t group);
  bool pickup_point(unsigned object_id,int&x,int&y)const;
  const PuzzleRuntimeState& state()const{return state_;}
  PuzzleRuntimeState& state(){return state_;}
  bool dump_occupied()const;
private:
  uint32_t random15();
  int allocate();
  void spawn();
  bool moving_hit(const PuzzleMovingObject&,int,int,bool)const;
  int hit(int,int,bool)const;
  int pickup(int,int)const;
  bool blocked(const PuzzleMovingObject&)const;
  void retire(PuzzleTransition&);
  PuzzleTransition finish_action(const ActionResult&,unsigned,unsigned);
  const LevelDefinition*definition_=nullptr;
  const std::array<PuzzlePieceGeometry,28>*pieces_=nullptr;
  PuzzleRuntimeState state_;
};
