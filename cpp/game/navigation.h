#pragma once
#include "gameplay_ui.h"
#include "resources.h"
#include "navigation_presentations.h"
#include "final_ending.h"
#include "quest_translation.h"
#include <array>
#include <cstdint>
#include <string>
#include <memory>
#include <vector>

enum class NavDirection : uint8_t { Up=0x01, Down=0x02, Right=0x04, Left=0x08 };

struct NavigationRecord {
  uint16_t left=0,right=0,up=0,down=0,color=0,level=0,aux=0,state=0;
};

struct BasicNavigationState {
  // DOS globals: DS:9ade is the transient current/destination record,
  // DS:9b3c is persisted but has no navigation-loop role yet proven, and
  // DS:76cc is the last synchronized traversal record used by 13c9:2812.
  uint16_t current=0,auxiliary_record=0,synchronized_record=0;
  std::array<NavigationRecord,50> records{};
  std::array<uint16_t,119> completion{};
};

struct LevelResource {
  unsigned ordinal=0;
  std::string title,itm,music;
  LevelResource()=default;
  LevelResource(unsigned o,std::string t,std::string i,std::string m):ordinal(o),title(std::move(t)),itm(std::move(i)),music(std::move(m)){};
};

struct EventAnimationFrame {
  std::string key;
  Image image;
  int x=0,y=0;
};

struct EventAnimationDefinition {
  std::string member;
  std::vector<EventAnimationFrame> frames;
  unsigned initial_delay=0,subsequent_delay=0;
  int clear_x=0,clear_y=0,clear_width=0,clear_height=0;
};

BasicNavigationState load_basic_navigation_state(const std::string& root,unsigned player);
BasicNavigationState load_initial_basic_navigation(const std::string& root);
uint16_t navigation_target(const NavigationRecord&,NavDirection);
bool navigate(BasicNavigationState&,NavDirection);
std::vector<unsigned> chooser_candidates(const BasicNavigationState&);
LevelResource resolve_level_resource(const std::string& root,unsigned ordinal);
void apply_puzzle_return(BasicNavigationState&,int result,int selected_ordinal=-1);
// Models the persistent-record write performed by FUN_13c9_1880 while
// entering one invocation of the DOS navigation loop.  This is deliberately
// not a per-movement arrival hook.
bool apply_navigation_outer_entry_effect(BasicNavigationState&,unsigned room);
bool all_puzzles_completed(const BasicNavigationState& state);
struct NavigationEvent { uint16_t id,message_pointer; QuestTextId text_id; const char* message; bool restores_resume; NavigationEvent(uint16_t i,uint16_t p,QuestTextId t,bool r):id(i),message_pointer(p),text_id(t),message(quest_text_english(t)),restores_resume(r){} };
const NavigationEvent* navigation_event(uint16_t id);
EventAnimationDefinition load_event6_animation(const std::string& root);
constexpr double navigation_event_tick_hz(){return (1193182.0/0x26d7)/5.0;}

class NavigationGame {
public:
  NavigationGame(const std::string& root,const GameplayState& player,bool trace=false,AppLanguage language=AppLanguage::English);
  NavigationGame(const std::string& root,const GameplayState& player,const BasicNavigationState& state,bool trace=false,AppLanguage language=AppLanguage::English);
  void set_language(AppLanguage language);
  void render();
  void mouse_move(int x,int y){mouse_x_=x;mouse_y_=y;}
  void left_click(int x,int y);
  void right_click();
  void key_down(unsigned key);
  void tick();
  void event_timer_tick();
  int take_selected_level(){int n=selected_level_;selected_level_=-1;return n;}
  void puzzle_return(int result);
  const std::vector<uint8_t>& pixels()const{return framebuffer_;}
  const std::array<std::array<uint8_t,3>,256>& palette()const{return palette_;}
  const BasicNavigationState& state()const{return state_;}
  const GameplayState& player()const{return player_;}
  std::string current_room_title()const{return room_title(state_.current);}
  void update_player(const GameplayState& state){player_=state;}
  void show_message(const std::string& text){dialog_kind_=3;dialog_text_=text;translated_dialog_=false;}
  bool chooser_active()const{return chooser_;}
  bool chooser_adjacent_available()const;
  bool dialog_active()const{return dialog_kind_!=0;}
  // A true result is FUN_13c9_284a's return-to-coordinator result 1, not an
  // application-termination request.
  bool return_to_parent_requested()const{return exit_requested_;}
  bool exit_requested()const{return return_to_parent_requested();}
  const std::string& dialog_text()const{return dialog_text_;}
  bool event_animation_active()const{return event_animation_active_;}
  unsigned event_animation_frame()const{return event_animation_frame_;}
  unsigned event_animation_countdown()const{return event_animation_countdown_;}
  const std::vector<unsigned>& presentation_layers()const{return presentation_layers_;}
  const NavigationPresentationDefinition* active_presentation()const{return presentation_index_>=0?&presentations_[unsigned(presentation_index_)]:nullptr;}
  const std::vector<NavigationPresentationDefinition>& presentations()const{return presentations_;}
  std::string take_presentation_music_request(){std::string value=presentation_music_request_;presentation_music_request_.clear();return value;}
  bool take_final_ending_persistence_request(){bool value=final_ending_persistence_request_;final_ending_persistence_request_=false;return value;}
  bool take_completed_game_request(){bool value=completed_game_request_;completed_game_request_=false;return value;}
  void set_presentation_rng_state(uint32_t state){presentation_rng_=state;if(final_ending_)final_ending_->reset_rng(state);}
  const FinalEnding* final_ending()const{return final_ending_.get();}
private:
  int hotspot_at(int x,int y)const;
  void move(NavDirection direction);
  void open_chooser();
  void finish_chooser_zero();
  uint16_t final_ending_return_room()const;
  void choose_current();
  void dispatch_room_event();
  void start_presentation(const NavigationPresentationDefinition&);
  void start_outer_entry_presentation();
  void start_final_ending(const NavigationPresentationDefinition&);
  void finish_final_ending();
  void finish_presentation();
  void blit(const Image&,int,int,int key=-1);
  std::string room_title(unsigned room)const;
  std::string root_;
  GameplayState player_;
  BasicNavigationState state_;
  BitmapFont font_;
  std::unique_ptr<QuestTranslation> translation_;
  std::array<Image,4> background_;
  EventAnimationDefinition event6_animation_;
  std::vector<NavigationPresentationDefinition> presentations_;
  std::array<std::array<uint8_t,3>,256> palette_{};
  std::vector<uint8_t> framebuffer_;
  bool trace_=false,chooser_=false,blink_=false,exit_requested_=false;
  unsigned blink_ticks_=0;
  int mouse_x_=0,mouse_y_=0,chooser_row_=-1,selected_level_=-1,launched_level_=-1,dialog_kind_=0;
  int event_extra_height_=0;
  bool event_animation_active_=false;
  unsigned event_animation_frame_=0,event_animation_countdown_=0;
  int presentation_index_=-1,pending_unlock_target_=-1;
  unsigned presentation_frame_=0,presentation_wait_units_=0,presentation_elapsed_units_=0,presentation_cycles_=0;
  bool presentation_started_=false;
  std::vector<unsigned> presentation_layers_;
  std::array<unsigned,6> presentation_tracks_{{0,0,0,0,0,0}};
  uint32_t presentation_rng_=1;
  std::unique_ptr<FinalEnding> final_ending_;
  // Room 49 has no ordinary links.  Live traversal records its predecessor;
  // old saves already synchronized at 49 have no transient predecessor.
  int final_ending_return_room_=-1;
  bool final_ending_persistence_request_=false;
  bool completed_game_request_=false;
  std::string dialog_text_;
  bool translated_dialog_=false;
  std::string presentation_music_request_;
};
