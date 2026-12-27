#pragma once
#include "puzzle_core.h"
#include "resources.h"
#include "gameplay_ui.h"
#include <array>
#include <cstdint>
#include <string>
#include <vector>

struct MovingObject {
  bool active=false, dumped=false;
  unsigned type=0, selector=0;
  int x=0, y=344, previous_x=0, previous_y=0;
  bool stationary=false;
};

class ShoeGame {
public:
  ShoeGame(const std::string& root,uint32_t seed,uint8_t color_key,bool trace,bool trace_accept=false,bool trace_state=false,int watch_record=-1,bool trace_palette=false,bool freeze_palette=false,bool trace_dump=false,bool trace_loss=false,const SoundEventSink& sound_sink=SoundEventSink(),const GameplayState* initial_state=nullptr);
  void tick();
  void set_elapsed_seconds(uint32_t seconds){elapsed_seconds_=seconds;}
  void mouse_move(int x,int y); void left_click(int x,int y); void right_click();
  void render();
  bool completed()const{return completed_;} bool failed()const{return failed_;}
  bool dialog_active()const{return !dialog_messages_.empty();}
  bool exit_prompt()const{return exit_prompt_;}
  bool outcome_acknowledged()const{return outcome_acknowledged_;}
  int navigation_result()const{return completed_?1:failed_?-1:exited_?-3:0;}
  void request_exit(); bool dialog_key(unsigned key); void dialog_mouse(bool left);
  const std::vector<uint8_t>& pixels()const{return framebuffer_;}
  const std::array<std::array<uint8_t,3>,256>& palette()const{return palette_;}
  void dump_state()const; void write_ppm(const std::string&)const;
  void write_static_stages(const std::string& prefix);
  static uint32_t rng_step(uint32_t& state);
  static void cycle_palette(std::array<std::array<uint8_t,3>,256>&,unsigned amount);
  static bool blocked_belt_loss(const std::array<MovingObject,49>&);
  // UNVERIFIED / PROVISIONAL: DOS interrupt-to-seconds conversion remains unknown.
  static constexpr double default_tick_hz(){return 60.0;}
  const std::vector<RuntimeItem>& items()const{return items_;}
  const std::array<MovingObject,49>& moving()const{return moving_;}
  SnapPoint canonical_snap(unsigned record,unsigned type,unsigned selector)const;
  bool dump_occupied()const; bool selection_active()const{return selected_.active;}
  int queued_type()const{return queued_type_;} uint32_t elapsed_seconds()const{return elapsed_seconds_;}
  const std::string& moving_key(unsigned type,unsigned selector)const{return moving_keys_.at(type*4+selector);}
  void diagnostic_complete_group(uint16_t group);
  std::vector<unsigned> take_sound_events(){std::vector<unsigned> out;sound_events_.swap(out);return out;}
  int penalty()const{return penalty_;} int score()const{return score_;} unsigned dumped_count()const{return dumped_count_;}
  const GameplayState& gameplay_state()const{return gameplay_state_;}
private:
  struct SelectedPiece { bool active=false; unsigned type=0,selector=0; };
  struct DrawRegistration { bool outline=false; unsigned image=0; int x=0,y=0; };
  uint32_t random15(); int allocate_moving(); void spawn();
  int hit_moving(int x,int y,bool movement_query)const;
  bool movement_blocked(const MovingObject&)const;
  const Image& moving_image(unsigned,unsigned)const;
  std::vector<unsigned> retire_belt_records();
  void process_post_action(const ActionResult&,const std::vector<uint16_t>&,unsigned,unsigned);
  void animate_palette(unsigned amount);
  void sound_event(unsigned event,const char* source="gameplay");
  void trigger_loss(const char* reason);
  void queue_dialog(const std::string& text); void dismiss_dialog();
  void blit(const Image&,int,int,int transparent_index);
  void render_static(unsigned background_bands,bool include_gameplay_static);
  std::vector<RuntimeItem> items_;
  Image conveyor_edge_;
  BitmapFont font_;
  Image dump_rail_;
  std::array<Image,10> digits_;
  std::array<Image,30> outlines_;
  std::array<Image,5> crystals_;
  std::array<Image,28> moving_images_;
  std::array<std::string,28> moving_keys_;
  std::array<Image,4> border_;
  std::array<Image,3> background_;
  std::array<std::array<uint8_t,3>,256> palette_{};
  std::vector<uint8_t> framebuffer_;
  std::array<MovingObject,49> moving_{};
  std::vector<DrawRegistration> dynamic_draws_;
  std::vector<unsigned> sound_events_;
  SoundEventSink sound_sink_;
  GameplayState gameplay_state_;
  GameplayState panel_state_;
  std::vector<std::string> dialog_messages_;
  SelectedPiece selected_;
  int mouse_x_=0,mouse_y_=0,countdown_=5;
  uint32_t rng_; uint8_t key_; int queued_type_=-1;
  uint32_t elapsed_seconds_=0; bool trace_,trace_accept_,trace_state_,trace_palette_,freeze_palette_,trace_dump_,trace_loss_; int watch_record_; unsigned action_number_=0,tick_number_=0,dumped_count_=0,pool_high_water_=0; int penalty_=0,score_=0; bool completed_=false,failed_=false,exited_=false,exit_prompt_=false,outcome_acknowledged_=false;
};
