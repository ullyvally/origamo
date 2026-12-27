#pragma once
// Developer-only AI preview window model (platform neutral).
//
// The AI preview used to paint a small HUD over the puzzle, which covered part
// of the board.  It now reports its details through a separate, plain technical
// window instead: the host creates a concrete AiDevWindow (see
// win32_ai_dev_window.cpp), the game fills an AiDevSnapshot every frame, and
// polls AiDevCommand values back.  When no window is available (or creation
// fails) the controller falls back to the old indexed overlay, so no platform
// loses the feature and ordinary play is never affected.
#include <cstdint>
#include <functional>
#include <memory>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

// A single user interaction requested from the dev window.  All of these are
// inspection controls; they cannot change scoring, saves, or normal flow.
enum class AiDevCommandType { TogglePause, Step, SpeedDelta, SetSpeed, ExitPreview };
struct AiDevCommand {
  AiDevCommandType type=AiDevCommandType::TogglePause;
  int value=0;
  AiDevCommand()=default;
  AiDevCommand(AiDevCommandType t,int v):type(t),value(v){}
};

// Everything the dev window shows for one AI preview.  It is rebuilt from live
// game state every frame, so the AI side stays the single source of truth.
struct AiDevSnapshot {
  // Puzzle identity.
  unsigned ordinal=0;
  std::string level_title;
  int difficulty=0;
  int mode=0;
  // Random number state: the seed the puzzle started with and its live value.
  uint32_t start_seed=0;
  uint32_t rng=0;
  // Simulation progress.
  unsigned ticks=0;
  unsigned dumped=0;
  bool completed=false;
  bool failed=false;
  bool ended=false;
  // Model + bridge.
  std::string model;
  std::string status;
  // True while the bridge is still loading the model; the level is frozen at
  // its starting tick and no AI decision has been made yet.
  bool loading=false;
  // True after an unrecoverable bridge failure (bad model, dropped link).  The
  // level stays frozen and the window stays open so the error is visible.
  bool fatal=false;
  std::vector<std::pair<std::string,std::string>> params;
  // Decision and action counters.
  unsigned decisions=0;
  unsigned primitives=0;
  unsigned picks=0;
  unsigned rotates=0;
  unsigned places=0;
  unsigned dumps=0;
  unsigned waits=0;
  unsigned wait_ticks=0;
  int last_kind=-1;
  std::string last_family;
  double last_q=0.0;
  int last_outcome=0;
  bool last_aborted=false;
  // Inspection control state.
  bool paused=false;
  int speed_percent=100;
};

inline const char* ai_candidate_kind_name(int kind){
  switch(kind){
    case 0:return "TRY";
    case 1:return "PICK_ONLY";
    case 2:return "PICK_DUMP";
    case 3:return "WAIT";
    case 4:return "TRY_SELECTED";
    case 5:return "DUMP";
    default:return "-";
  }
}
inline const char* ai_outcome_display_name(int outcome){
  switch(outcome){
    case 1:return "picked";
    case 2:return "rotated";
    case 3:return "accepted";
    case 4:return "rejected";
    case 5:return "dump started";
    case 6:return "dump blocked";
    case 7:return "invalid";
    default:return "none";
  }
}
inline const char* ai_difficulty_name(int difficulty){
  switch(difficulty){
    case 0:return "Standard";
    case 1:return "Easy";
    case 2:return "Expert";
    default:return "Unset";
  }
}
inline const char* ai_mode_name(int mode){
  switch(mode){
    case 0:return "Basic";
    case 1:return "Master";
    case 2:return "Adventure";
    case 3:return "Random";
    default:return "-";
  }
}

// Renders the snapshot as the plain text block shown in the dev window.  Kept
// here (and free of any platform API) so it stays easy to test and reuse.
inline std::string ai_dev_snapshot_text(const AiDevSnapshot& snapshot){
  std::ostringstream out;
  out<<"Origamo AI preview - developer window\r\n\r\n";
  out<<"Puzzle     "<<(snapshot.level_title.empty()?std::string("(unknown)"):snapshot.level_title)
     <<"   ordinal "<<snapshot.ordinal<<" (#"<<(snapshot.ordinal+1)<<")\r\n";
  out<<"Difficulty "<<ai_difficulty_name(snapshot.difficulty)<<" ("<<snapshot.difficulty<<")"
     <<"   mode "<<ai_mode_name(snapshot.mode)<<"\r\n\r\n";
  out<<"RNG seed at start  "<<snapshot.start_seed<<" (0x";
  out<<std::hex<<snapshot.start_seed<<std::dec<<")\r\n";
  out<<"RNG now            "<<snapshot.rng<<" (0x";
  out<<std::hex<<snapshot.rng<<std::dec<<")\r\n\r\n";
  out<<"Simulated ticks "<<snapshot.ticks<<"   dumped "<<snapshot.dumped<<"\r\n";
  out<<"State           "
     <<(snapshot.loading?"loading (level paused at tick 0)":
        snapshot.fatal?"error (level paused)":
        snapshot.completed?"completed":snapshot.failed?"failed":snapshot.ended?"ended":"running")<<"\r\n\r\n";
  out<<"Model "<<(snapshot.model.empty()?(snapshot.loading?"(loading)":"(none)"):snapshot.model)<<"\r\n";
  if(snapshot.loading){
    out<<"LOADING - waiting for the bridge to finish loading the model;\r\n";
    out<<"          the level stays paused at tick 0 until it is ready.\r\n";
  }
  if(!snapshot.status.empty())out<<"Status "<<snapshot.status<<"\r\n";
  if(!snapshot.params.empty()){
    out<<"AI parameters:\r\n";
    for(std::size_t i=0;i<snapshot.params.size();++i)
      out<<"  "<<snapshot.params[i].first<<" = "<<snapshot.params[i].second<<"\r\n";
  }
  out<<"\r\n";
  out<<"Policy decisions "<<snapshot.decisions<<"\r\n";
  out<<"Primitive actions "<<snapshot.primitives<<"\r\n";
  out<<"  picks "<<snapshot.picks<<"   rotates "<<snapshot.rotates<<"   places "<<snapshot.places<<"\r\n";
  out<<"  dumps "<<snapshot.dumps<<"   waits "<<snapshot.waits<<" ("<<snapshot.wait_ticks<<" ticks)\r\n\r\n";
  out<<"Last decision "<<ai_candidate_kind_name(snapshot.last_kind);
  if(!snapshot.last_family.empty())out<<" ("<<snapshot.last_family<<")";
  out<<"   q="<<snapshot.last_q<<"\r\n";
  out<<"Last outcome  "<<ai_outcome_display_name(snapshot.last_outcome)
     <<"   aborted "<<(snapshot.last_aborted?"yes":"no")<<"\r\n\r\n";
  out<<"Pause "<<(snapshot.loading?"n/a (loading)":
                  snapshot.fatal?"n/a (error)":
                  snapshot.ended?"n/a (ended)":snapshot.paused?"PAUSED":"running")
     <<"   speed "<<snapshot.speed_percent<<"%\r\n";
  return out.str();
}

// Host-provided view of one dev window.  The game never owns the concrete
// window; it holds a borrowed pointer while its preview is running.
class AiDevWindow {
public:
  virtual ~AiDevWindow(){}
  // Pushes the latest snapshot (updates labels/buttons text and enabled state).
  virtual void refresh(const AiDevSnapshot& snapshot)=0;
  // Non-blocking: returns false when no user command is pending.
  virtual bool take_command(AiDevCommand& command)=0;
  // The preview finished: disable all controls but keep the window (and its
  // final numbers) open so the developer can compare it with a later preview.
  virtual void abandon()=0;
  // False once the user closed the window; the controller then drops it.
  virtual bool alive()const=0;
};

using AiDevWindowFactory=std::function<std::unique_ptr<AiDevWindow>()>;
