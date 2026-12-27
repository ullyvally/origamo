#include "app_controller.h"
#include "audio_resources.h"
#include <algorithm>
#include <sstream>
std::string game_screen_title(GameSessionScreen s){if(s==GameSessionScreen::Navigation)return u8"Origamo — Navigation";if(s==GameSessionScreen::BasicNavigation)return u8"Origamo — Basic Navigation";if(s==GameSessionScreen::RandomPrelaunch)return u8"Origamo — Random";if(s==GameSessionScreen::Puzzle)return u8"Origamo — Puzzle";return u8"Origamo — Main Menu";}
AppController::AppController(const PuzzleSessionOptions&o,uint32_t seed,uint32_t bg,const AppSettings&s,const std::vector<int>&scales,const PuzzleSession::TraceSink&t):root_(o.root),trace_(o.trace),settings_(s),session_(new GameSession(o,seed,bg,s,t)),settings_overlay_(root_,scales),console_(root_,o.ai_models_dir),hiscore_(root_){ending_palette_=load_palette(Archive(root_+"/GL00_PAL.000"),"EGYPT.PAL");ending_pixels_.resize(640*400);ai_pixels_.resize(640*400);}

namespace {
unsigned palette_luminance(const IndexedPalette&p,unsigned index){return unsigned(p[index][0])+p[index][1]+p[index][2];}
uint8_t palette_dark(const IndexedPalette&p){unsigned best=0,score=~0u;for(unsigned i=0;i<256;++i){unsigned value=palette_luminance(p,i);if(value<score){score=value;best=i;}}return uint8_t(best);}
uint8_t palette_bright(const IndexedPalette&p){unsigned best=0,score=0;for(unsigned i=0;i<256;++i){unsigned value=palette_luminance(p,i);if(value>score){score=value;best=i;}}return uint8_t(best);}
const char* ai_outcome_name(int outcome){
  switch(outcome){
    case AI_OUTCOME_PICKED:return "picked";
    case AI_OUTCOME_ROTATED:return "rotated";
    case AI_OUTCOME_PLACEMENT_ACCEPTED:return "accepted";
    case AI_OUTCOME_PLACEMENT_REJECTED:return "rejected";
    case AI_OUTCOME_DUMP_STARTED:return "dump started";
    case AI_OUTCOME_DUMP_BLOCKED:return "dump blocked";
    case AI_OUTCOME_INVALID:return "invalid";
    default:return "none";
  }
}
}

void AppController::draw_ai_overlay(const IndexedPalette& palette){
  const AiDriver* ai=session_->ai();
  if(!ai)return;
  if(!ai_font_)ai_font_.reset(new BitmapFont(load_dcl_file(root_+"/NTOPAZ11.FNP")));
  const uint8_t dark=palette_dark(palette),bright=palette_bright(palette);
  std::ostringstream speed;speed<<"AI "<<ai->model_name()<<(ai->paused()?"  PAUSED":"  running")<<"  speed "<<ai->speed_percent()<<"%";
  std::ostringstream action;action<<"options "<<ai->option_count()<<"  last "<<(ai->last_kind()>=0?ai->last_family():"-")<<"  q="<<ai->last_q()<<"  outcome "<<ai_outcome_name(ai->last_outcome());
  const std::string lines[]={speed.str(),action.str(),"space pause   . step   +/- speed   esc exit",ai->status()};
  const int line_height=ai_font_->height()+2,top=6,left=8;
  int width=0;for(const std::string&line:lines)width=std::max(width,ai_font_->text_width(line));
  width=std::min(width+12,640-2*left);
  const int height=line_height*int(sizeof(lines)/sizeof(lines[0]))+8;
  for(int y=top;y<top+height&&y<400;++y)
    for(int x=left;x<left+width&&x<640;++x)ai_pixels_[std::size_t(y)*640+x]=dark;
  for(unsigned i=0;i<sizeof(lines)/sizeof(lines[0]);++i)
    ai_font_->draw(ai_pixels_,640,400,left+6,top+4+int(i)*line_height,lines[i],bright);
}
void AppController::set_audio_backend(AudioBackend*a){audio_=a;session_->set_audio_backend(a);}
void AppController::set_ai_window_factory(AiDevWindowFactory factory){ai_window_factory_=std::move(factory);}
void AppController::create_ai_window(){
  ai_window_used_=false;
  if(!ai_window_factory_||!session_->ai_active())return;
  std::unique_ptr<AiDevWindow> window;
  try{window=ai_window_factory_();}catch(...){window.reset();}
  if(!window||!window->alive())return;  // fall back to the indexed overlay
  active_ai_window_=window.get();
  ai_window_used_=true;
  ai_windows_.push_back(std::move(window));
}
void AppController::update_ai_windows(){
  if(active_ai_window_&&(!session_->ai_active()||!active_ai_window_->alive())){
    if(active_ai_window_->alive())active_ai_window_->abandon();
    active_ai_window_=nullptr;
  }
  if(active_ai_window_&&session_->ai_active()){
    AiDevSnapshot snapshot;
    session_->fill_ai_snapshot(snapshot);
    active_ai_window_->refresh(snapshot);
  }
  for(auto it=ai_windows_.begin();it!=ai_windows_.end();)
    it=(*it&&(*it)->alive())?it+1:ai_windows_.erase(it);
}
void AppController::open_settings(){auto f=session_->render_indexed_frame();settings_overlay_.open(settings_,*f.pixels,*f.palette);modal_=1;}
void AppController::open_hiscore(){PlayerDirectory d=session_->front()?session_->front()->directory():session_->directory();PlayMode mode=PlayMode::Basic;unsigned current=d.names.size();PlayerPersistentState live;const PlayerPersistentState*lp=nullptr;if(session_->puzzle()->game()){mode=session_->puzzle()->game()->gameplay_state().mode;live=session_->persistent();live.modes[unsigned(mode)].score=session_->puzzle()->game()->gameplay_state().score;current=session_->player_index();lp=&live;}else if(session_->random_prompt()){mode=PlayMode::Random;live=session_->persistent();live.modes[3].score=session_->random_prompt()->state().score;current=session_->player_index();lp=&live;}else if(session_->navigation()){mode=session_->navigation()->player().mode;live=session_->persistent();live.modes[unsigned(mode)].score=session_->navigation()->player().score;current=session_->player_index();lp=&live;}else if(session_->front()&&session_->front()->has_player()){mode=session_->front()->persistent_state().selected_mode;current=session_->front()->player_index();live=session_->front()->persistent_state();lp=&live;}std::vector<PlayerPersistentState>states;for(unsigned i=0;i<d.names.size();++i)states.push_back(load_player_state(root_+"/"+std::to_string(i)));hiscore_.set(mode,rank_leaderboard(d,states,current,lp,mode));modal_=2;}
void AppController::close_ending(){ending_.reset();if(audio_){audio_->stop_music("developer-ending");audio_->set_music(front_end_music_member());audio_->start_music();}}
void AppController::key_down(const GameKey&k,bool repeat){if(ending_){if(ending_->accepts_key(legacy_game_key(k)))close_ending();return;}if(console_active_){if(k.code==GameKeyCode::F12&&!repeat)console_.key_down(123);else if(k.code==GameKeyCode::Escape||k.code==GameKeyCode::Enter||k.code==GameKeyCode::Backspace||k.code==GameKeyCode::PageUp||k.code==GameKeyCode::PageDown||k.code==GameKeyCode::Left||k.code==GameKeyCode::Up||k.code==GameKeyCode::Right||k.code==GameKeyCode::Down)console_.key_down(legacy_game_key(k));return;}if(modal_==1){if(k.code==GameKeyCode::F2)return;if(k.code==GameKeyCode::F1){if(!repeat){settings_overlay_.cancel();modal_=0;}return;}if(k.code==GameKeyCode::Escape){settings_overlay_.cancel();modal_=0;}else settings_overlay_.key_down(legacy_game_key(k));return;}if(modal_==2){if(k.code==GameKeyCode::Escape||(k.code==GameKeyCode::F2&&!repeat))modal_=0;return;}if(suppress_repeated_global_key(k,repeat))return;if(k.code==GameKeyCode::F1){open_settings();return;}if(k.code==GameKeyCode::F2){open_hiscore();return;}if(k.code==GameKeyCode::F12){if(session_->front()&&session_->front()->stage()==FrontEndStage::ModeSelect&&!session_->puzzle()->game()&&!session_->navigation()&&!session_->random_prompt()){console_.clear_close_request();console_active_=true;}return;}session_->key_down(k);}
void AppController::paste_text(const std::string& text){if(console_active_)console_.paste(text);}
void AppController::text_input(char c){if(console_active_){if(c>=32&&c<=126)console_.character(c);}else if(!modal_&&!ending_)session_->text_input(c);}
void AppController::mouse_move(int x,int y){if(!modal_&&!console_active_&&!ending_)session_->mouse_move(x,y);}
void AppController::left_click(bool m,int x,int y,uint64_t id){if(ending_){close_ending();return;}if(console_active_){if(m)console_.left_click(x,y);return;}if(modal_==1){if(m)settings_overlay_.left_click(x,y);return;}if(modal_)return;session_->left_click(m,x,y,id);}
void AppController::right_click(bool m,int x,int y){if(ending_){close_ending();return;}if(console_active_)return;if(modal_){settings_overlay_.cancel();modal_=0;return;}session_->right_click(m,x,y);}
void AppController::mouse_wheel(int n){if(console_active_)console_.mouse_wheel(n);}
GameCloseAction AppController::request_close(){if(modal_){if(modal_==1)settings_overlay_.cancel();modal_=0;return GameCloseAction::KeepRunning;}return session_->request_close();}
void AppController::update(double dt,double hz){if(active_ai_window_&&session_->ai_active()){AiDevCommand command;while(active_ai_window_->take_command(command))session_->apply_ai_command(command);}if(console_active_){session_->front()->tick(dt);console_.tick(dt);unsigned ai_level=0;std::string ai_model;long long ai_seed=-1;int ai_difficulty=-1;if(console_.take_ai_request(ai_level,ai_model,&ai_seed,&ai_difficulty)){console_.clear_close_request();std::string error;if(session_->launch_ai_preview(ai_level,ai_model,ai_seed,ai_difficulty,error)){console_active_=false;create_ai_window();}else console_.report(error);}else{int level=console_.take_level_request();if(level>=0){console_active_=false;console_.clear_close_request();session_->launch_console_preview(unsigned(level));}else if(console_.take_ending_request()){console_active_=false;console_.clear_close_request();ending_.reset(new FinalEnding(root_,session_->seed()));if(audio_){audio_->set_music("FINISH.XMI");audio_->start_music();}ending_acc_=0;}else if(console_.close_requested()){console_active_=false;console_.clear_close_request();}}}else if(ending_){session_->front()->tick(dt);ending_acc_+=std::min(dt,.25);if(ending_acc_>=1/navigation_event_tick_hz()){ending_->tick();ending_acc_=0;}}else if(!modal_){session_->update(dt,hz);}AppSettings accepted;if(settings_overlay_.take_accepted(accepted)){modal_=0;if(accepted.screen_scale!=settings_.screen_scale)resize_request_=accepted.screen_scale;settings_=accepted;session_->set_settings(settings_);if(audio_)audio_->apply_settings(settings_);save_app_settings(root_+"/setting.ini",settings_);}if(session_->front()&&session_->front()->take_settings_request())open_settings();if(session_->front()&&session_->front()->take_hiscore_request())open_hiscore();GameSessionScreen screen;if(session_->take_screen_request(screen))title_request_=game_screen_title(screen);if(session_->front()&&session_->front()->exit_requested())close_requested_=true;update_ai_windows();}
AppIndexedPresentation AppController::render_indexed(){AppIndexedPresentation p;if(modal_==1){settings_overlay_.render();p.frame={&settings_overlay_.pixels(),&settings_overlay_.palette()};}else if(modal_==2){hiscore_.render();p.frame={&hiscore_.pixels(),&hiscore_.palette()};}else{p.frame=session_->render_indexed_frame();if(ending_){ending_pixels_=*p.frame.pixels;ending_->render(ending_pixels_);p.frame.pixels=&ending_pixels_;p.alternate={FinalEnding::left(),FinalEnding::top(),FinalEnding::width(),FinalEnding::height(),&ending_palette_};p.has_alternate=true;}else if(console_active_){console_.render(*p.frame.pixels,*p.frame.palette);p.frame={&console_.pixels(),&console_.palette()};}else if(ai_overlay_needed()){ai_pixels_=*p.frame.pixels;draw_ai_overlay(*p.frame.palette);p.frame.pixels=&ai_pixels_;}}return p;}
bool AppController::take_resize_request(int&s){if(!resize_request_)return false;s=resize_request_;resize_request_=0;return true;}bool AppController::take_title_request(std::string&s){if(title_request_.empty())return false;s=title_request_;title_request_.clear();return true;}
