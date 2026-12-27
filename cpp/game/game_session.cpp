#include "game_session.h"

#include "audio_resources.h"
#include "developer_console.h"
#include "level_definition.h"

#include <algorithm>
#include <cassert>
#include <stdexcept>

GameSession::GameSession(const PuzzleSessionOptions& options,uint32_t gameplay_seed,
                         uint32_t background_seed,const AppSettings& settings,
                         const PuzzleSession::TraceSink& trace_sink)
  :root_(options.root),trace_(options.trace),color_key_(options.color_key),seed_(gameplay_seed),
   settings_(settings),ai_models_dir_(options.ai_models_dir),ai_package_dir_(options.ai_package_dir),
   ai_python_(options.ai_python),ai_device_(options.ai_device),
   ai_bridge_autostart_(options.ai_bridge_autostart),
   ai_bridge_host_(options.ai_bridge_host),ai_bridge_port_(options.ai_bridge_port),
   front_(new FrontEndGame(root_,settings_,trace_)),
   puzzle_(new PuzzleSession(options,background_seed,[this](unsigned event,const char* source){
     if(!audio_)return;
     if(event==9||event==10)audio_->stop_music(event==9?"loss":"completion");
     audio_->play(event,source);
   },trace_sink)){}

void GameSession::set_settings(const AppSettings& settings){settings_=settings;if(navigation_)navigation_->set_language(settings.language);}

void GameSession::key_down(const GameKey& key){
  unsigned legacy=legacy_game_key(key);if(!legacy)return;
  if(random_prompt_){if(key.code==GameKeyCode::Enter||key.code==GameKeyCode::Escape)random_prompt_->key_down(legacy);return;}
  if(puzzle_->game()){
    bool ai=ai_&&ai_->active()&&!ai_->ended();
    if(puzzle_->game()->dialog_active())puzzle_->game()->dialog_key(legacy);
    else if(key.code==GameKeyCode::Escape)puzzle_->game()->request_exit();
    else if(ai&&key.code==GameKeyCode::Character){
      // Inspection controls never overlap the shipped puzzle keys.
      if(key.character==' '||key.character=='p'||key.character=='P')ai_->toggle_pause();
      else if(key.character=='.'||key.character=='n'||key.character=='N')ai_->step_once();
      else if(key.character=='+'||key.character=='=')ai_->adjust_speed(25);
      else if(key.character=='-'||key.character=='_')ai_->adjust_speed(-25);
    }
  }else if(navigation_)navigation_->key_down(legacy);
  else if(front_)front_->key_down(legacy);
}
void GameSession::text_input(char ch){if(!puzzle_->game()&&!navigation_&&front_)front_->text_input(ch);}
void GameSession::mouse_move(int x,int y){
  if(random_prompt_)return;
  if(puzzle_->game())puzzle_->game()->mouse_move(x,y);
  else if(navigation_)navigation_->mouse_move(x,y);else if(front_)front_->mouse_move(x,y);
}
void GameSession::left_click(bool mapped,int x,int y,uint64_t click_id){
  if(random_prompt_){random_prompt_->mouse_button();return;}
  if(puzzle_->game()){
    if(puzzle_->game()->dialog_active()){
      if(puzzle_->performance()&&puzzle_->performance()->enabled())puzzle_->performance()->classify_click(click_id,PerformanceTrace::ClickType::Dialog);
      puzzle_->game()->dialog_mouse(true);
    }else if(mapped)puzzle_->game()->left_click(x,y,click_id);
    else if(puzzle_->performance()&&puzzle_->performance()->enabled())puzzle_->performance()->classify_click(click_id,PerformanceTrace::ClickType::Other);
  }else if(mapped&&navigation_)navigation_->left_click(x,y);
  else if(mapped&&front_)front_->left_click(x,y);
}
void GameSession::right_click(bool mapped,int x,int y){
  if(random_prompt_){random_prompt_->mouse_button();return;}
  if(puzzle_->game()){
    if(puzzle_->game()->dialog_active())puzzle_->game()->dialog_mouse(false);else puzzle_->game()->right_click();
  }else if(navigation_)navigation_->right_click();
  else if(front_){if(mapped)front_->mouse_move(x,y);front_->right_click();}
}
GameCloseAction GameSession::request_close(){
  if(puzzle_->game()){puzzle_->game()->request_exit();return GameCloseAction::KeepRunning;}
  if(random_prompt_)return GameCloseAction::CloseImmediately;
  if(navigation_)navigation_->key_down(27);else if(front_)front_->key_down(27);
  return GameCloseAction::KeepRunning;
}
IndexedFrameView GameSession::render_indexed_frame(){
  if(puzzle_->game()){puzzle_->game()->render();return {&puzzle_->game()->pixels(),&puzzle_->game()->palette()};}
  if(random_prompt_){random_prompt_->render();return {&random_prompt_->pixels(),&random_prompt_->palette()};}
  if(navigation_){navigation_->render();return {&navigation_->pixels(),&navigation_->palette()};}
  if(!front_)throw std::runtime_error("no active indexed presentation");
  front_->render();return {&front_->pixels(),&front_->palette()};
}

bool GameSession::take_screen_request(GameSessionScreen& screen){
  if(!screen_pending_)return false;
  screen=pending_screen_;screen_pending_=false;return true;
}

void GameSession::launch_puzzle(unsigned ordinal,const GameplayState& state){
  puzzle_->launch(ordinal,state,seed_,[this](const LevelDefinition& definition){
    if(!audio_)return;
    if(definition.enhanced_music)audio_->set_music(enhanced_music_selection(definition.enhanced_music_path));
    else audio_->set_music(definition.music_member);
  },[this](){if(audio_)audio_->start_music();});
  elapsed_=puzzle_accumulator_=0;
  pending_screen_=GameSessionScreen::Puzzle;screen_pending_=true;
}

void GameSession::queue_random_prompt(unsigned ordinal,const GameplayState& state){
  LevelDefinition definition=resolve_level_definition(root_,ordinal,state.difficulty);
  if(audio_)audio_->stop_music("random-prelaunch");
  random_prompt_.reset(new RandomPrelaunch(root_,definition,state,color_key_));
  pending_screen_=GameSessionScreen::RandomPrelaunch;screen_pending_=true;
}

void GameSession::queue_random_continuation(){
  GameplayState state=load_original_gameplay_state(root_,player_index_,random_level_);
  const auto& active=persistent_.modes[3];
  state.mode=PlayMode::Random;state.difficulty=active.difficulty;state.score=active.score;
  state.lives=persistent_.lives;state.random_tries=random_tries_;
  queue_random_prompt(random_level_,state);
}

void GameSession::return_to_front(){
  navigation_.reset();random_prompt_.reset();
  front_.reset(new FrontEndGame(root_,directory_,persistent_,player_index_,settings_,trace_));
  if(audio_){audio_->set_music(front_end_music_member());audio_->start_music();}
  pending_screen_=GameSessionScreen::MainMenu;screen_pending_=true;
}

void GameSession::begin_console_preview(unsigned ordinal,int difficulty_override){
  console_directory_=front_->directory();console_persistent_=front_->persistent_state();
  console_player_index_=front_->player_index();directory_=console_directory_;
  persistent_=console_persistent_;player_index_=console_player_index_;
  GameplayState state=console_preview_gameplay(root_,player_index_,ordinal,persistent_);
  // `goto <level> ai <model> <seed> <difficulty>` pins the difficulty a win was
  // archived under so the preview reproduces that exact puzzle.
  if(difficulty_override>=0)state.difficulty=Difficulty(difficulty_override);
  console_direct_active_=true;front_.reset();launch_puzzle(ordinal,state);
}

void GameSession::launch_console_preview(unsigned ordinal){
  if(!front_)return;
  ai_.reset();
  begin_console_preview(ordinal);
}

bool GameSession::start_ai_bridge(std::string& error){
  if(ai_bridge_process_.running())return true;
  AiBridgeLaunchConfig config;
  config.python=ai_python_;
  config.package_dir=ai_package_dir_;
  config.models_dir=ai_models_dir_;
  config.host=ai_bridge_host_;
  config.port=ai_bridge_port_;
  config.device=ai_device_;
  config.log_path=ai_bridge_log_path(ai_models_dir_);
  return ai_bridge_process_.start(config,error);
}

bool GameSession::launch_ai_preview(unsigned ordinal,const std::string& model,long long seed,int difficulty,std::string& error){
  if(!front_){error="AI preview must start from the main menu";return false;}
  std::unique_ptr<AiDriver> driver(new AiDriver());
  AiDriver::BridgeStarter starter;
  const std::string bridge_host=ai_bridge_host_.empty()?"127.0.0.1":ai_bridge_host_;
  // On-demand startup only makes sense for a local bridge.  A remote --ai-host
  // must already be running, so keep the old "not reachable" error there.
  const bool local_host=bridge_host=="127.0.0.1"||bridge_host=="localhost";
  if(ai_bridge_autostart_&&local_host)starter=[this](std::string& start_error){
    return start_ai_bridge(start_error);
  };
  // begin() opens the socket and queues the model; if nothing is listening it
  // starts the local bridge and retries in the background.  The level and its
  // window come up immediately either way.
  if(!driver->begin(bridge_host,ai_bridge_port_,model,error,starter))return false;
  // Reproduce an archived win: a supplied seed becomes this preview's gameplay
  // seed, so PuzzleRuntime starts at exactly the archived RNG state.
  if(seed>=0)seed_=uint32_t(seed);
  ai_start_seed_=seed_;
  ai_=std::move(driver);
  begin_console_preview(ordinal,difficulty);
  return true;
}

void GameSession::fill_ai_snapshot(AiDevSnapshot& snapshot)const{
  snapshot.start_seed=ai_start_seed_;
  if(ai_)ai_->fill_snapshot(snapshot);
  const PuzzleGame* game=puzzle_->game();
  if(!game)return;
  snapshot.ordinal=game->definition().ordinal;
  snapshot.level_title=game->definition().title;
  snapshot.difficulty=int(game->gameplay_state().difficulty);
  snapshot.mode=int(game->gameplay_state().mode);
  snapshot.rng=game->rng_state();
  snapshot.ticks=game->diagnostic_tick_number();
  snapshot.dumped=game->dumped_count();
  snapshot.completed=game->completed();
  snapshot.failed=game->failed();
  snapshot.ended=snapshot.ended||snapshot.completed||snapshot.failed;
}

void GameSession::apply_ai_command(const AiDevCommand& command){
  if(!ai_||!ai_->active())return;
  switch(command.type){
    case AiDevCommandType::TogglePause:ai_->toggle_pause();break;
    case AiDevCommandType::Step:ai_->step_once();break;
    case AiDevCommandType::SpeedDelta:ai_->adjust_speed(command.value);break;
    case AiDevCommandType::SetSpeed:ai_->set_speed(command.value);break;
    case AiDevCommandType::ExitPreview:
      // End the preview immediately (the developer window's own "Exit"
      // button), instead of raising the in-game confirmation dialog that
      // would need keyboard focus back on the puzzle window.
      if(puzzle_->game()){
        puzzle_->game()->request_exit();
        puzzle_->game()->dialog_key('Y');
      }
      break;
  }
}

void GameSession::update_front(double seconds){
  front_->tick(seconds);
  if(!front_->ready())return;
  directory_=front_->directory();persistent_=front_->persistent_state();player_index_=front_->player_index();
  PlayMode mode=persistent_.selected_mode;const PersistentModeState& active=persistent_.modes[unsigned(mode)];
  if(mode==PlayMode::Random){
    int requested=front_->take_random_level();
    random_level_=requested>=0?unsigned(requested):random_level_ordinal(seed_);random_tries_=1;
    GameplayState state=load_original_gameplay_state(root_,player_index_,random_level_);
    state.mode=mode;state.difficulty=active.difficulty;state.score=active.score;
    state.lives=persistent_.lives;state.random_tries=random_tries_;random_active_=true;
    front_.reset();queue_random_prompt(random_level_,state);return;
  }
  GameplayState player=load_original_gameplay_state(root_,player_index_,14);
  player.mode=mode;player.difficulty=active.difficulty;player.score=active.score;player.lives=persistent_.lives;
  adventure_score_floor_=adventure_initial_score_floor(persistent_.modes[2].score);
  navigation_.reset(new NavigationGame(root_,player,navigation_state(persistent_,mode),trace_,settings_.language));
  navigation_->set_presentation_rng_state(seed_);front_.reset();
  if(audio_)audio_->stop_music("front-end-exit");
  pending_screen_=GameSessionScreen::Navigation;screen_pending_=true;
}

void GameSession::update_navigation(double seconds){
  navigation_->tick();
  std::string music=navigation_->take_presentation_music_request();
  if(music=="__STOP__"){if(audio_)audio_->stop_music("navigation-story-end");}
  else if(!music.empty()&&audio_){audio_->set_music(music);audio_->start_music();}
  if(navigation_->take_final_ending_persistence_request()){
    PlayMode mode=navigation_->player().mode;
    if(navigation_->take_completed_game_request()){
      reset_completed_mode_navigation(persistent_,mode,root_);
      save_player_state(root_+"/"+std::to_string(player_index_),persistent_);
      save_player_directory(root_+"/SAVE.DAT",directory_);return_to_front();return;
    }
    store_navigation_state(persistent_,mode,navigation_->state());
    save_player_state(root_+"/"+std::to_string(player_index_),persistent_);
    save_player_directory(root_+"/SAVE.DAT",directory_);
  }
  navigation_accumulator_+=std::min(seconds,.25);
  if(navigation_accumulator_>=1/navigation_event_tick_hz()){
    navigation_->event_timer_tick();navigation_accumulator_=0;
  }
  int ordinal=navigation_->take_selected_level();
  if(ordinal>=0){
    GameplayState state=load_original_gameplay_state(root_,player_index_,unsigned(ordinal));
    state.mode=navigation_->player().mode;state.difficulty=navigation_->player().difficulty;
    state.score=navigation_->player().score;state.lives=persistent_.lives;
    state.room_index=uint16_t(navigation_->state().current);state.room_title=navigation_->current_room_title();
    launch_puzzle(unsigned(ordinal),state);return;
  }
  if(navigation_&&navigation_->return_to_parent_requested()){
    store_navigation_state(persistent_,navigation_->player().mode,navigation_->state());return_to_front();
  }
}

void GameSession::process_puzzle_outcome(){
  int result=puzzle_->game()->navigation_result();
  if(audio_)audio_->stop(result==1?"completion":result==-1?"loss":"quit");
  seed_=puzzle_->game()->rng_state();GameplayState updated=puzzle_->game()->gameplay_state();
  if(puzzle_->performance())puzzle_->performance()->summary(puzzle_->game()->definition().ordinal);
  puzzle_->clear();
  ai_.reset();
  if(console_direct_active_){directory_=console_directory_;persistent_=console_persistent_;
    player_index_=console_player_index_;console_direct_active_=false;return_to_front();return;}
  store_gameplay_outcome(directory_,persistent_,updated,result);
  if(random_active_){
    random_tries_=updated.random_tries;
    RandomOutcomeTransition transition=random_outcome_transition(result);
    if(transition==RandomOutcomeTransition::SelectNext){
      random_tries_=1;random_level_=random_level_ordinal(seed_);
    }else if(transition==RandomOutcomeTransition::ReturnToFront){
      random_active_=false;return_to_front();return;
    }
    // The host renders immediately after update(), so never expose the
    // puzzle-cleared intermediate state. This is the old main-loop `continue`
    // plus next-iteration prelaunch construction made atomic.
    queue_random_continuation();
    return;
  }
  bool extra=result==1&&updated.mode==PlayMode::Adventure&&
             award_adventure_extra_life(persistent_,adventure_score_floor_);
  if(extra)updated.lives=persistent_.lives;
  navigation_->update_player(updated);navigation_->puzzle_return(result);
  if(extra)navigation_->show_message("Congratulations!  You win an extra life.");
  if(updated.mode==PlayMode::Adventure&&updated.lives==0){
    reset_exhausted_adventure(persistent_,root_);return_to_front();
  }else{
    store_navigation_state(persistent_,updated.mode,navigation_->state());
    pending_screen_=GameSessionScreen::BasicNavigation;screen_pending_=true;
  }
}

void GameSession::update_puzzle(double seconds,double tick_hz){
  puzzle_->advance_background(seconds);
  // Advance the (non-blocking) bridge handshake every frame, even while the
  // puzzle is frozen, so the model load state is always up to date.
  if(ai_&&ai_->active())ai_->poll();
  bool ai_freeze=ai_&&ai_->active()&&ai_->frozen();
  bool paused=puzzle_->game()->dialog_active()||puzzle_->game()->completed()||puzzle_->game()->failed()||ai_freeze;
  if(!paused)elapsed_+=seconds;
  puzzle_->game()->set_elapsed_seconds(uint32_t(elapsed_));
  if(!paused)puzzle_accumulator_+=std::min(seconds,.25);
  // Speed scales the wall-clock tick rate only, never the simulated tick
  // sequence, so the checkpoint sees exactly the states it was trained on.
  double hz=tick_hz;
  if(ai_&&ai_->active())hz=hz*ai_->speed_percent()/100.0;
  if(hz<1)hz=1;
  if(!paused&&puzzle_accumulator_>=1/hz){
    if(ai_&&ai_->active())ai_->tick(*puzzle_->game());
    puzzle_->game()->tick();puzzle_accumulator_=0;
  }
  puzzle_->game()->take_sound_events();
  if(puzzle_->game()->outcome_acknowledged())process_puzzle_outcome();
}

void GameSession::update(double seconds,double tick_hz){
  if(random_prompt_){if(random_prompt_->ready()){unsigned ordinal=random_prompt_->ordinal();
    GameplayState state=random_prompt_->state();random_prompt_.reset();launch_puzzle(ordinal,state);}return;}
  if(front_){update_front(seconds);return;}
  if(puzzle_->game()){
    update_puzzle(seconds,tick_hz);
    assert(has_active_presentation());
    return;
  }
  switch(game_session_idle_action(random_active_,bool(navigation_))){
    case GameSessionIdleAction::QueueRandomPrelaunch:{
      // Defensive recovery for an invalid externally interrupted state. Normal
      // Random outcomes queue their prompt synchronously before update returns.
      queue_random_continuation();break;
    }
    case GameSessionIdleAction::UpdateNavigation:update_navigation(seconds);break;
    case GameSessionIdleAction::None:break;
  }
}
