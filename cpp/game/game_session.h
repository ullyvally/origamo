#pragma once

#include "app_settings.h"
#include "ai_bridge_launch.h"
#include "ai_dev_window.h"
#include "ai_driver.h"
#include "front_end.h"
#include "navigation.h"
#include "puzzle_session.h"
#include "random_prelaunch.h"
#include "game_input.h"
#include "indexed_frame.h"
#include "audio_backend.h"

#include <cstdint>
#include <functional>
#include <memory>
#include <string>

enum class GameSessionScreen { MainMenu, Navigation, BasicNavigation, RandomPrelaunch, Puzzle };
enum class GameSessionIdleAction { None, QueueRandomPrelaunch, UpdateNavigation };
enum class RandomOutcomeTransition { RetryCurrent, SelectNext, ReturnToFront };

inline RandomOutcomeTransition random_outcome_transition(int result){
  return result==1?RandomOutcomeTransition::SelectNext:
         result==-3?RandomOutcomeTransition::ReturnToFront:
                    RandomOutcomeTransition::RetryCurrent;
}

// Pure policy used after front/prompt/puzzle processing.  Random has no
// NavigationGame, so it must be considered before navigation availability.
inline GameSessionIdleAction game_session_idle_action(bool random_active,bool has_navigation){
  return random_active?GameSessionIdleAction::QueueRandomPrelaunch:
         has_navigation?GameSessionIdleAction::UpdateNavigation:GameSessionIdleAction::None;
}

class GameSession {
public:
  GameSession(const PuzzleSessionOptions&,uint32_t gameplay_seed,uint32_t background_seed,
              const AppSettings&,const PuzzleSession::TraceSink&);
  void set_audio_backend(AudioBackend* audio){audio_=audio;}

  void update(double seconds,double puzzle_tick_hz);
  void launch_console_preview(unsigned ordinal);
  // Connects to the AI bridge and starts an unrecorded preview of `ordinal`.
  // `seed` (when >= 0) reproduces an archived win's exact starting RNG and
  // `difficulty` (when >= 0) pins the level difficulty; negative values keep the
  // session defaults.  Returns false with `error` set and leaves the main menu
  // untouched.
  bool launch_ai_preview(unsigned ordinal,const std::string& model,long long seed,int difficulty,std::string& error);
  bool ai_active()const{return ai_&&ai_->active();}
  AiDriver* ai(){return ai_.get();}
  const AiDriver* ai()const{return ai_.get();}
  // Fills the developer-window snapshot for the running AI preview.
  void fill_ai_snapshot(AiDevSnapshot& snapshot)const;
  // Applies an inspection command coming from the developer window.
  void apply_ai_command(const AiDevCommand& command);
  void set_settings(const AppSettings& settings);
  void key_down(const GameKey&);
  void text_input(char);
  void mouse_move(int x,int y);
  void left_click(bool mapped,int x,int y,uint64_t performance_click_id=0);
  void right_click(bool mapped,int x,int y);
  GameCloseAction request_close();
  IndexedFrameView render_indexed_frame();

  FrontEndGame* front(){return front_.get();}
  NavigationGame* navigation(){return navigation_.get();}
  PuzzleSession* puzzle(){return puzzle_.get();}
  RandomPrelaunch* random_prompt(){return random_prompt_.get();}
  const FrontEndGame* front()const{return front_.get();}
  const NavigationGame* navigation()const{return navigation_.get();}
  const PuzzleSession* puzzle()const{return puzzle_.get();}
  const RandomPrelaunch* random_prompt()const{return random_prompt_.get();}
  const PlayerDirectory& directory()const{return directory_;}
  const PlayerPersistentState& persistent()const{return persistent_;}
  unsigned player_index()const{return player_index_;}
  uint32_t seed()const{return seed_;}
  bool has_active_presentation()const{
    return bool(front_)||bool(navigation_)||bool(random_prompt_)||bool(puzzle_->game());
  }
  bool take_screen_request(GameSessionScreen& screen);

private:
  void begin_console_preview(unsigned ordinal,int difficulty_override=-1);
  void launch_puzzle(unsigned ordinal,const GameplayState& state);
  void queue_random_prompt(unsigned ordinal,const GameplayState& state);
  void queue_random_continuation();
  void return_to_front();
  void update_front(double seconds);
  void update_navigation(double seconds);
  void update_puzzle(double seconds,double tick_hz);
  void process_puzzle_outcome();
  bool start_ai_bridge(std::string& error);

  std::string root_;
  bool trace_=false;
  uint8_t color_key_=255;
  uint32_t seed_=1;
  uint32_t ai_start_seed_=0;
  AppSettings settings_;
  std::string ai_models_dir_,ai_package_dir_,ai_python_,ai_device_="cpu";
  bool ai_bridge_autostart_=true;
  std::string ai_bridge_host_;
  int ai_bridge_port_=8752;
  AiBridgeProcess ai_bridge_process_;
  AudioBackend* audio_=nullptr;
  PlayerDirectory directory_,console_directory_;
  PlayerPersistentState persistent_,console_persistent_;
  unsigned player_index_=0,console_player_index_=0;
  std::unique_ptr<FrontEndGame> front_;
  std::unique_ptr<NavigationGame> navigation_;
  std::unique_ptr<PuzzleSession> puzzle_;
  std::unique_ptr<RandomPrelaunch> random_prompt_;
  std::unique_ptr<AiDriver> ai_;
  bool random_active_=false,console_direct_active_=false;
  unsigned random_level_=0;
  uint16_t random_tries_=1;
  int adventure_score_floor_=0;
  double puzzle_accumulator_=0,navigation_accumulator_=0,elapsed_=0;
  bool screen_pending_=false;
  GameSessionScreen pending_screen_=GameSessionScreen::MainMenu;
};
