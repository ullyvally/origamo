#pragma once
#include "puzzle_core.h"
#include "puzzle_runtime.h"
#include "resources.h"
#include "gameplay_ui.h"
#include "level_definition.h"
#include "puzzle_background.h"
#include "performance_trace.h"
#include <array>
#include <cstdint>
#include <string>
#include <vector>

struct EnhancedPuzzleLayers { BackgroundRect rect; std::vector<uint8_t> base,foreground,foreground_alpha; };

class PuzzleGame {
public:
  PuzzleGame(const std::string& root,const LevelDefinition& definition,const GameplayState& state,uint32_t seed,uint8_t color_key,bool trace=false,bool trace_accept=false,bool trace_state=false,int watch_record=-1,bool trace_palette=false,bool freeze_palette=false,bool trace_dump=false,bool trace_loss=false,const SoundEventSink& sound_sink=SoundEventSink(),PerformanceTrace* performance=nullptr);
  void tick();
  void set_elapsed_seconds(uint32_t seconds){elapsed_seconds_=seconds;}
  void mouse_move(int x,int y); void left_click(int x,int y,uint64_t performance_click_id=0); void right_click();
  void render();
  EnhancedPuzzleLayers render_enhanced_layers(const BackgroundRect& rect);
  bool completed()const{return runtime_.state().completed;} bool failed()const{return runtime_.state().failed;}
  bool dialog_active()const{return !dialog_messages_.empty();}
  bool exit_prompt()const{return exit_prompt_;}
  bool outcome_acknowledged()const{return outcome_acknowledged_;}
  int navigation_result()const{return runtime_.state().completed?1:runtime_.state().failed?-1:exited_?-3:0;}
  void request_exit(); bool dialog_key(unsigned key); void dialog_mouse(bool left);
  const std::vector<uint8_t>& pixels()const{return framebuffer_;}
  const std::array<std::array<uint8_t,3>,256>& palette()const{return palette_;}
  void dump_state()const; void write_ppm(const std::string&)const;
  void write_static_stages(const std::string& prefix);
  static uint32_t rng_step(uint32_t& state);
  static void cycle_palette(std::array<std::array<uint8_t,3>,256>&,unsigned amount);
  static bool blocked_belt_loss(const std::array<PuzzleMovingObject,49>&);
  static bool image_pixel_opaque(const Image&,int anchor_x,int anchor_y,int x,int y,uint8_t transparent_index);
  static constexpr unsigned pit_divisor(){return 0x26d7;}
  static constexpr unsigned gameplay_wait_count(){return 5;}
  static constexpr unsigned counter_increments_per_pit(){return 2;}
  static constexpr unsigned pit_interrupts_per_update(){return 3;}
  static constexpr double pit_input_hz(){return 1193182.0;}
  static constexpr double original_pit_hz(){return pit_input_hz()/pit_divisor();}
  static constexpr double default_tick_hz(){return original_pit_hz()/pit_interrupts_per_update();}
  const std::vector<RuntimeItem>& items()const{return runtime_.state().items;}
  const std::array<PuzzleMovingObject,49>& moving()const{return runtime_.state().moving;}
  SnapPoint canonical_snap(unsigned record,unsigned type,unsigned selector)const;
  bool dump_occupied()const; bool selection_active()const{return runtime_.state().selected;}
  int queued_type()const{return runtime_.state().queued_type;} uint32_t elapsed_seconds()const{return elapsed_seconds_;}
  const std::string& moving_key(unsigned type,unsigned selector)const{return moving_keys_.at(type*4+selector);}
  // Developer-only helpers for the AI preview driver.  They expose the exact
  // semantic mapping the native simulator uses (PICK pickup point and PLACE
  // anchor geometry) plus the kind of the most recent click, and never alter
  // any normal gameplay path.
  bool ai_pickup_point(unsigned object_id,int&x,int&y)const{return runtime_.pickup_point(object_id,x,y);}
  bool ai_place_position(unsigned object_id,unsigned anchor,int&x,int&y)const;
  PuzzleClickKind last_click_kind()const{return last_click_kind_;}
  void diagnostic_complete_group(uint16_t group);
  std::vector<unsigned> take_sound_events(){std::vector<unsigned> out;sound_events_.swap(out);return out;}
  int penalty()const{return penalty_;} int score()const{return score_;} unsigned dumped_count()const{return runtime_.state().dumped;}
  const GameplayState& gameplay_state()const{return gameplay_state_;}
  const LevelDefinition& definition()const{return definition_;}
  uint32_t rng_state()const{return runtime_.state().rng;}
  int diagnostic_countdown()const{return runtime_.state().countdown;} unsigned diagnostic_tick_number()const{return runtime_.state().ticks;}
  unsigned diagnostic_selected_type()const{return runtime_.state().selected_type;} unsigned diagnostic_selected_orientation()const{return runtime_.state().selected_orientation;}
  int movement()const{return definition_.movement;} int spacing()const{return definition_.runtime_spacing;}
private:
  struct DrawRegistration { bool outline=false; unsigned image=0; int x=0,y=0; };
  const Image& moving_image(unsigned,unsigned)const;
  void process_transition(const PuzzleTransition&,const std::vector<uint16_t>&,uint64_t performance_click_id=0);
  void animate_palette(unsigned amount);
  void sound_event(unsigned event,const char* source="gameplay");
  void trigger_loss(const char* reason);
  void queue_dialog(const std::string& text); void dismiss_dialog();
  void blit(const Image&,int,int,int transparent_index);
  void render_static(unsigned background_bands,bool include_gameplay_static);
  void render_gameplay_foreground();
  void render_dynamic_foreground();
  LevelDefinition definition_;
  std::string root_;
  Image conveyor_edge_;
  BitmapFont font_;
  Image dump_rail_;
  std::array<Image,10> digits_;
  std::array<Image,30> outlines_;
  std::array<Image,5> crystals_;
  std::array<Image,28> moving_images_;
  std::array<PuzzlePieceGeometry,28> piece_geometry_;
  PuzzleRuntime runtime_;
  std::array<std::string,28> moving_keys_;
  std::array<Image,4> border_;
  std::array<Image,3> background_;
  std::array<std::array<uint8_t,3>,256> palette_{};
  std::vector<uint8_t> framebuffer_;
  std::vector<uint8_t>*render_target_=&framebuffer_;
  std::vector<uint8_t>*coverage_target_=nullptr;
  std::vector<DrawRegistration> dynamic_draws_;
  std::vector<unsigned> sound_events_;
  SoundEventSink sound_sink_;
  PerformanceTrace*performance_=nullptr;uint64_t performance_click_id_=0;
  GameplayState gameplay_state_;
  GameplayState panel_state_;
  std::vector<std::string> dialog_messages_;
  int mouse_x_=0,mouse_y_=0;
  uint8_t key_;
  uint32_t elapsed_seconds_=0; bool trace_,trace_accept_,trace_state_,trace_palette_,freeze_palette_,trace_dump_,trace_loss_; int watch_record_; unsigned action_number_=0; int penalty_=0,score_=0; bool exited_=false,exit_prompt_=false,outcome_acknowledged_=false;PuzzleClickKind last_click_kind_=PuzzleClickKind::None;
};
