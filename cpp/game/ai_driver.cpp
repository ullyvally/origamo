#include "ai_driver.h"
#include "puzzle_game.h"

#include <algorithm>
#include <sstream>

namespace {
// One gameplay tick per primitive mirrors the simulator's semantic_step, which
// applies the click and then advances exactly one tick.  WAIT spans `parameter`
// ticks with no click, so the belt keeps moving just like the simulator.
const int kDumpClickX=500,kDumpClickY=260;
enum PrimitiveKind { PRIM_PICK=0,PRIM_ROTATE=1,PRIM_PLACE=2,PRIM_DUMP=3,PRIM_WAIT=4 };
}

void AiDriver::reset_session(){
  active_=true;ended_=false;paused_=false;step_pending_=false;
  loading_=true;fatal_=false;connecting_=false;
  have_outcome_=false;last_aborted_=false;last_native_outcome_=AI_OUTCOME_NONE;
  awaiting_decision_=true;
  primitives_.clear();cursor_=0;wait_ticks_=0;option_count_=0;
  primitive_count_=picks_=rotates_=places_=dumps_=waits_=wait_tick_total_=0;
  last_option_=AiOption();
}

bool AiDriver::begin(const std::string& host,int port,const std::string& model,std::string& error,
                     const BridgeStarter& bridge_starter){
  // Only the socket setup happens here (immediate on loopback).  The greeting
  // and the model load are polled by poll(), so the caller is never blocked.
  if(client_.open(host,port,error)){
    if(!client_.start_use(model,error)){client_.close();return false;}
    reset_session();
    status_=model.empty()?"AI: connecting to bridge ...":"AI: loading model "+model+" ...";
    return true;
  }
  if(!bridge_starter)return false;

  // The bridge is not listening.  Ask the host to launch it once, then let
  // poll() retry the socket while the preview window is already on screen.
  const std::string connect_error=error;
  std::string start_error;
  if(!bridge_starter(start_error)){
    std::ostringstream message;
    message<<"AI bridge not reachable at "<<host<<":"<<port;
    if(!start_error.empty())message<<"; automatic start failed: "<<start_error;
    error=message.str();
    return false;
  }
  reset_session();
  connecting_=true;
  target_host_=host;target_port_=port;target_model_=model;
  last_connect_error_=connect_error;
  next_connect_attempt_=Clock::now();
  connect_deadline_=Clock::now()+std::chrono::seconds(30);
  status_="AI: starting bridge ...";
  return true;
}

void AiDriver::poll(){
  if(!active_||ended_)return;
  if(connecting_){
    const Clock::time_point now=Clock::now();
    if(now<next_connect_attempt_)return;
    std::string error;
    if(client_.open(target_host_,target_port_,error)){
      connecting_=false;
      if(!client_.start_use(target_model_,error)){
        loading_=false;
        fail(error);
        return;
      }
      status_=target_model_.empty()?"AI: connecting to bridge ...":
                                    "AI: loading model "+target_model_+" ...";
    }else{
      last_connect_error_=error;
      if(now>=connect_deadline_){
        loading_=false;
        fail(last_connect_error_+" (automatic bridge start timed out; see _bridge.log)");
        return;
      }
      status_="AI: waiting for bridge ...";
      next_connect_attempt_=now+std::chrono::milliseconds(100);
      return;
    }
  }
  if(!loading_)return;
  std::string error;
  AiBridgeClient::Handshake result=client_.poll_handshake(error);
  if(result==AiBridgeClient::Handshake::Waiting)return;
  loading_=false;
  if(result==AiBridgeClient::Handshake::Ready){
    status_="AI: "+client_.model_name()+" ready";
  }else{
    // Keep the client open so the window can still name the model that failed.
    fatal_=true;ended_=true;
    status_="AI bridge error: "+error;
  }
}

void AiDriver::toggle_pause(){
  if(!active_||ended_)return;
  paused_=!paused_;
  if(!paused_)step_pending_=false;
}

void AiDriver::adjust_speed(int delta){
  set_speed(speed_percent_+delta);
}

void AiDriver::set_speed(int percent){
  speed_percent_=std::max(10,std::min(400,percent));
}

void AiDriver::tick(PuzzleGame& game){
  if(!active_||ended_||loading_||fatal_)return;
  if(paused_&&!step_pending_)return;
  step_pending_=false;
  if(awaiting_decision_){
    decide(game);
    // The bridge round-trip does not advance the game.  Play the first
    // primitive of the chosen option in this same tick so the option's start
    // state and its first tick match the simulator exactly.
    if(!active_||ended_||awaiting_decision_)return;
  }
  advance(game);
}

void AiDriver::build_plan(const AiOption& option){
  primitives_.clear();
  switch(option.kind){
    case AI_TRY:
      primitives_.push_back({PRIM_PICK,unsigned(option.piece_id),0});
      break;
    case AI_TRY_SELECTED:
      break;
    case AI_PICK_ONLY:
      primitives_.push_back({PRIM_PICK,unsigned(option.piece_id),0});
      break;
    case AI_PICK_DUMP:
      primitives_.push_back({PRIM_PICK,unsigned(option.piece_id),0});
      break;
    case AI_DUMP:
      primitives_.push_back({PRIM_DUMP,0,0});
      return;
    case AI_WAIT:
      primitives_.push_back({PRIM_WAIT,0,unsigned(std::max(1,option.duration))});
      return;
    default:
      return;
  }
  for(int i=0;i<option.rotation;++i)primitives_.push_back({PRIM_ROTATE,0,0});
  if(option.kind==AI_TRY||option.kind==AI_TRY_SELECTED)primitives_.push_back({PRIM_PLACE,unsigned(option.target_id),unsigned(option.anchor)});
  else if(option.kind==AI_PICK_DUMP)primitives_.push_back({PRIM_DUMP,0,0});
}

void AiDriver::advance(PuzzleGame& game){
  if(cursor_>=primitives_.size()){finish_option(AI_OUTCOME_NONE,false);return;}
  if(wait_ticks_==0){
    const Primitive& primitive=primitives_[cursor_];
    if(primitive.kind==PRIM_WAIT){
      wait_ticks_=int(primitive.parameter);
      if(wait_ticks_<=0)wait_ticks_=1;
      ++waits_;
      wait_tick_total_+=unsigned(wait_ticks_);
      ++primitive_count_;
    }else{
      ++primitive_count_;
      int outcome=AI_OUTCOME_INVALID;
      bool aborted=false;
      if(primitive.kind==PRIM_PICK){
        ++picks_;
        int x=0,y=0;
        if(!game.ai_pickup_point(primitive.object_id,x,y)){
          aborted=true;
        }else{
          game.left_click(x,y);
          outcome=game.last_click_kind()==PuzzleClickKind::Pickup?AI_OUTCOME_PICKED:AI_OUTCOME_INVALID;
          if(outcome!=AI_OUTCOME_PICKED)aborted=true;
        }
      }else if(primitive.kind==PRIM_ROTATE){
        ++rotates_;
        game.right_click();
        outcome=game.selection_active()?AI_OUTCOME_ROTATED:AI_OUTCOME_INVALID;
        if(outcome!=AI_OUTCOME_ROTATED)aborted=true;
      }else if(primitive.kind==PRIM_PLACE){
        ++places_;
        int x=0,y=0;
        if(!game.ai_place_position(primitive.object_id,primitive.parameter,x,y)){
          aborted=true;
        }else{
          game.left_click(x,y);
          PuzzleClickKind click=game.last_click_kind();
          outcome=click==PuzzleClickKind::PlacementAccepted?AI_OUTCOME_PLACEMENT_ACCEPTED:
                  click==PuzzleClickKind::PlacementRejected?AI_OUTCOME_PLACEMENT_REJECTED:AI_OUTCOME_INVALID;
          if(outcome==AI_OUTCOME_INVALID)aborted=true;
        }
      }else if(primitive.kind==PRIM_DUMP){
        ++dumps_;
        game.left_click(kDumpClickX,kDumpClickY);
        outcome=game.selection_active()?AI_OUTCOME_DUMP_BLOCKED:AI_OUTCOME_DUMP_STARTED;
      }
      ++cursor_;
      if(aborted||cursor_>=primitives_.size())finish_option(outcome,aborted);
      return;
    }
  }
  --wait_ticks_;
  if(wait_ticks_==0){
    ++cursor_;
    if(cursor_>=primitives_.size())finish_option(AI_OUTCOME_NONE,false);
  }
}

void AiDriver::decide(PuzzleGame& game){
  AiObservation observation=observe(game);
  AiOption option;
  std::string error;
  if(!client_.request(observation,have_outcome_,last_native_outcome_,last_aborted_,option,error)){
    fail(error);
    return;
  }
  // The bridge consumes the previous outcome with this request.
  have_outcome_=false;last_aborted_=false;
  if(!option.valid()){
    // Terminal state or no candidates: stop issuing actions and let the normal
    // puzzle outcome flow finish the preview.
    ended_=true;
    status_="AI: episode finished";
    return;
  }
  last_option_=option;
  ++option_count_;
  build_plan(option);
  cursor_=0;wait_ticks_=0;
  awaiting_decision_=false;
  if(primitives_.empty()){
    ended_=true;
    status_="AI: empty option plan";
    return;
  }
}

void AiDriver::finish_option(int outcome,bool aborted){
  have_outcome_=true;
  last_native_outcome_=outcome;
  last_aborted_=aborted;
  awaiting_decision_=true;
  primitives_.clear();
  cursor_=0;
  wait_ticks_=0;
  if(aborted)status_="AI: option aborted";
}

void AiDriver::fail(const std::string& error){
  // Do not drop the preview: it stays frozen on screen with the error visible
  // until the developer closes it with the window's Exit button.
  fatal_=true;
  ended_=true;
  status_="AI bridge error: "+error;
}

void AiDriver::fill_snapshot(AiDevSnapshot& snapshot)const{
  snapshot.model=client_.model_name();
  snapshot.status=status_;
  snapshot.params=client_.model_params();
  snapshot.decisions=option_count_;
  snapshot.primitives=primitive_count_;
  snapshot.picks=picks_;
  snapshot.rotates=rotates_;
  snapshot.places=places_;
  snapshot.dumps=dumps_;
  snapshot.waits=waits_;
  snapshot.wait_ticks=wait_tick_total_;
  snapshot.last_kind=last_option_.kind;
  snapshot.last_family=last_option_.family;
  snapshot.last_q=last_option_.q;
  snapshot.last_outcome=last_native_outcome_;
  snapshot.last_aborted=last_aborted_;
  snapshot.paused=paused_;
  snapshot.speed_percent=speed_percent_;
  snapshot.ended=ended_;
  snapshot.loading=loading_;
  snapshot.fatal=fatal_;
}

AiObservation AiDriver::observe(const PuzzleGame& game){
  AiObservation observation;
  observation.level=int(game.definition().ordinal);
  // The simulator reports the requested Difficulty enum value, not the index
  // used to select a level definition.
  observation.difficulty=int(game.gameplay_state().difficulty);
  observation.ticks=int(game.diagnostic_tick_number());
  observation.dumped=int(game.dumped_count());
  observation.status=game.completed()?1:game.failed()?2:0;
  observation.selected_active=game.selection_active();
  observation.selected_type=int(game.diagnostic_selected_type());
  observation.selected_orientation=int(game.diagnostic_selected_orientation());
  const std::vector<RuntimeItem>& items=game.items();
  observation.targets.reserve(items.size());
  for(std::size_t i=0;i<items.size();++i){
    const RuntimeItem& item=items[i];
    AiTargetRecord target;
    target.id=int(i);           // board object_id is the runtime item index
    target.x=item.x;target.y=item.y;
    target.kind=item.field_00;target.state=item.field_08;
    target.group=item.field_02;target.variant=item.field_0a;
    observation.targets.push_back(target);
  }
  const std::array<PuzzleMovingObject,49>& moving=game.moving();
  for(unsigned i=0;i<moving.size();++i){
    const PuzzleMovingObject& piece=moving[i];
    if(!piece.active)continue;  // visible pieces only, as the simulator
    AiPieceRecord record;
    record.id=int(i);           // piece object_id is the moving array index
    record.type=int(piece.type);
    record.orientation=int(piece.selector);
    record.x=piece.x;record.y=piece.y;
    record.area=piece.y==344?0:1;
    observation.pieces.push_back(record);
  }
  return observation;
}
