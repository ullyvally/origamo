#pragma once
// Developer-only AI preview driver.
//
// Owns the bridge client and turns the model's option choices into real puzzle
// clicks, one primitive per gameplay tick, so the user can watch the trained
// policy play.  It only ever acts through PuzzleGame's existing click path and
// never participates in scoring, saving, or normal navigation, so it cannot
// change any shipped game logic.
#include "ai_bridge.h"
#include "ai_dev_window.h"

#include <chrono>
#include <functional>
#include <string>
#include <vector>

class PuzzleGame;

class AiDriver {
public:
  // Invoked at most once when the initial socket connect fails.  It should
  // arrange for the bridge to start and return immediately; the driver keeps
  // retrying the socket from poll() so the game never blocks on Python startup.
  using BridgeStarter=std::function<bool(std::string&)>;

  AiDriver(){}
  ~AiDriver(){}

  // Opens the connection and queues `model` (empty keeps the loaded one).  The
  // socket connects immediately, but the greeting and the model load are only
  // polled later via poll(), so the caller can launch the level and its window
  // right away.  If the socket cannot be opened and `bridge_starter` is set,
  // the starter is asked to launch the local bridge and the connect is retried
  // from poll() until a short deadline.  Returns false with `error` set only
  // when the connection cannot be opened and no bridge can be launched; the
  // caller then leaves normal play untouched.
  bool begin(const std::string& host,int port,const std::string& model,std::string& error,
             const BridgeStarter& bridge_starter=BridgeStarter());
  // Advances the non-blocking handshake.  Called once per frame; while loading,
  // the puzzle stays frozen at its starting tick.
  void poll();

  bool active()const{return active_;}
  bool ended()const{return ended_;}
  // True until the bridge has finished announcing (loading) the model.
  bool loading()const{return loading_;}
  // True after an unrecoverable bridge failure; the episode stops but the
  // preview stays on screen so the error is visible.
  bool fatal()const{return fatal_;}
  const std::string& model_name()const{return client_.model_name();}
  const std::string& status()const{return status_;}
  bool paused()const{return paused_;}
  // True while the puzzle must not advance: during the model load, after a
  // fatal bridge error, or when the player asked for a pause (and is not
  // single-stepping).  The session freezes the puzzle exactly like a dialog
  // pause while this holds.
  bool frozen()const{return loading_||fatal_||(paused_&&!step_pending_);}
  int speed_percent()const{return speed_percent_;}
  void toggle_pause();
  void step_once(){step_pending_=true;}
  void adjust_speed(int delta);
  void set_speed(int percent);

  // Called once per gameplay tick, and only while the puzzle is advancing.
  void tick(PuzzleGame& game);

  // Fills the AI-side fields of a developer-window snapshot (identity, model,
  // counters, last decision).  The session adds the puzzle and RNG fields.
  void fill_snapshot(AiDevSnapshot& snapshot)const;

  // HUD / diagnostics.
  int option_count()const{return option_count_;}
  unsigned decision_count()const{return option_count_;}
  unsigned primitive_count()const{return primitive_count_;}
  const AiOption& last_option()const{return last_option_;}
  int last_kind()const{return last_option_.kind;}
  const std::string& last_family()const{return last_option_.family;}
  double last_q()const{return last_option_.q;}
  int last_outcome()const{return last_native_outcome_;}
  bool last_aborted()const{return last_aborted_;}

private:
  using Clock=std::chrono::steady_clock;
  struct Primitive { int kind; unsigned object_id; unsigned parameter; };
  void reset_session();
  void build_plan(const AiOption& option);
  void advance(PuzzleGame& game);
  void decide(PuzzleGame& game);
  void finish_option(int outcome,bool aborted);
  void fail(const std::string& error);
  static AiObservation observe(const PuzzleGame& game);

  AiBridgeClient client_;
  bool active_=false,ended_=false,paused_=false,step_pending_=false;
  bool loading_=false,fatal_=false,connecting_=false;
  bool have_outcome_=false,last_aborted_=false;
  int last_native_outcome_=AI_OUTCOME_NONE;
  std::string status_;
  std::string target_host_,target_model_,last_connect_error_;
  int target_port_=0;
  Clock::time_point next_connect_attempt_,connect_deadline_;
  std::vector<Primitive> primitives_;
  std::size_t cursor_=0;
  int wait_ticks_=0;
  bool awaiting_decision_=true;
  int speed_percent_=100;
  AiOption last_option_;
  int option_count_=0;
  unsigned primitive_count_=0,picks_=0,rotates_=0,places_=0,dumps_=0,waits_=0,wait_tick_total_=0;
};
