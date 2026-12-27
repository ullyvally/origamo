#pragma once
#include "../game/gameplay_ui.h"
#include "../game/puzzle_core.h"
#include "../game/puzzle_assets.h"
#include "../game/level_definition.h"
#include "../game/level_generator.h"
#include "../game/puzzle_runtime.h"
#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>
namespace origamo {
class SimulationBatch;
enum class ActionKind:uint8_t { NoOp,LeftClick,RightClick };
struct Action {ActionKind kind=ActionKind::NoOp;int x=0,y=0;static Action noop(){return {};}static Action left(int x,int y){Action a;a.kind=ActionKind::LeftClick;a.x=x;a.y=y;return a;}static Action right(){Action a;a.kind=ActionKind::RightClick;return a;}};
enum class EpisodeStatus:uint8_t {InProgress,Completed,Failed,Truncated};
struct ReplayAction {uint64_t tick=0;uint32_t order=0;Action action;};
struct Replay {uint32_t version=1;unsigned level=0;Difficulty difficulty=Difficulty::Standard;uint32_t seed=1;uint64_t duration_ticks=0;std::vector<ReplayAction>actions;};
struct LevelResources {std::array<LevelDefinition,3>definitions;std::vector<RuntimeItem>initial_items;};
class SimulationResources {
public:
 explicit SimulationResources(const std::string&);
 // Appends one generated level after the 113 original levels.  Its ordinal is
 // level_count()-1 (113 for the first generated level).
 void append_generated_level(const GeneratedLevel&);
 const LevelResources&level(unsigned)const;
 unsigned level_count()const{return unsigned(levels_.size());}
 const std::array<PuzzlePieceGeometry,28>&pieces()const{return pieces_;}
 size_t memory_bytes()const;
private:
 std::string root_;std::shared_ptr<const PuzzleArt>art_;std::array<PuzzlePieceGeometry,28>pieces_;std::vector<LevelResources>levels_;
};
struct SelectedObservation {bool active=false;unsigned type=0,orientation=0;};
struct AgentObservation {unsigned level=0;std::vector<RuntimeItem>targets;std::vector<PuzzleMovingObject>visible_pieces;SelectedObservation selected;unsigned dump_count=0;uint64_t ticks=0;EpisodeStatus status=EpisodeStatus::InProgress;};
struct DiagnosticState {std::vector<RuntimeItem>items;std::array<PuzzleMovingObject,49>moving{};SelectedObservation selected;uint32_t rng=0;int countdown=0,queued_type=-1;uint64_t ticks=0;unsigned dump_count=0;bool completed=false,failed=false,truncated=false;bool operator==(const DiagnosticState&)const;};
struct StepResult {EpisodeStatus status=EpisodeStatus::InProgress;uint64_t ticks=0;bool completion_time_defined=false;uint64_t completion_ticks=0;};
enum class SemanticActionKind:uint8_t {Pick,Rotate,Place,Dump,Wait};
enum class SemanticOutcome:uint8_t {None,Picked,Rotated,PlacementAccepted,PlacementRejected,DumpStarted,DumpBlocked,Invalid};
struct SemanticAction {SemanticActionKind kind=SemanticActionKind::Wait;uint32_t object_id=0;uint32_t parameter=1;};
struct SemanticStepResult {EpisodeStatus status=EpisodeStatus::InProgress;SemanticOutcome outcome=SemanticOutcome::None;uint64_t ticks=0;};
class SimulationInstance {
public:
 explicit SimulationInstance(std::shared_ptr<const SimulationResources>);
 void reset(unsigned,uint32_t,Difficulty,uint64_t max_ticks=0);
 StepResult step(const Action&);void act(const Action&);void advance_ticks(uint32_t);
 SemanticStepResult semantic_step(const SemanticAction&);
 AgentObservation observe()const;DiagnosticState debug_state()const;EpisodeStatus status()const;
 bool completed()const{return runtime_.state().completed;}bool failed()const{return runtime_.state().failed;}uint64_t ticks()const{return runtime_.state().ticks;}
 void set_recording(bool enabled){recording_=enabled;}const Replay&replay()const{return replay_;}void play_replay(const Replay&);
 void diagnostic_complete_group(uint16_t group);
 size_t mutable_memory_bytes()const;
private:
 friend class SimulationBatch;
 void tick_once();void truncate_if_needed();
 std::shared_ptr<const SimulationResources>resources_;const LevelResources*level_=nullptr;const LevelDefinition*definition_=nullptr;unsigned ordinal_=0;PuzzleRuntime runtime_;uint64_t max_ticks_=0;bool truncated_=false,replaying_=false,recording_=false;uint32_t replay_order_=0;Replay replay_;
};
}
