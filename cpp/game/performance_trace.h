#pragma once
#include <chrono>
#include <cstdint>
#include <deque>
#include <string>
#include <vector>

struct PerformanceFramePhases {
  double render_ms=0,palette_ms=0,upload_ms=0,draw_ms=0,swap_ms=0;
  double enhanced_layers_ms=0,base_conversion_ms=0,foreground_conversion_ms=0,video_upload_ms=0,background_advance_ms=0;
};

class PerformanceTrace {
public:
  using Clock=std::chrono::steady_clock;
  enum class ClickType { Other,Pickup,AcceptedPlacement,RejectedPlacement,Dump,Dialog };
  explicit PerformanceTrace(bool enabled=false):enabled_(enabled){}
  bool enabled()const{return enabled_;}
  void reset();
  uint64_t begin_click(int x,int y,bool selected);
  void set_click_coordinates(uint64_t id,int x,int y,double coordinate_ms);
  void classify_click(uint64_t id,ClickType type,bool group_complete=false,bool global_complete=false);
  void add_click_phase(uint64_t id,const char* phase,double milliseconds);
  void set_dynamic_draws(uint64_t id,size_t before_size,size_t before_capacity,size_t after_size,size_t after_capacity);
  void set_action_number(uint64_t id,unsigned action_number);
  void end_wndproc(uint64_t id,double milliseconds);
  void record_audio_play(double stop_ms,double start_ms,double total_ms);
  void record_blit(size_t source_pixels,double milliseconds);
  void present(const PerformanceFramePhases& phases,unsigned ordinal,int scale,bool enhanced,Clock::time_point completed=Clock::now());
  void summary(unsigned ordinal);
  static bool absolute_hitch(double frame_ms){return frame_ms>=50.0;}
  static bool relative_hitch(double frame_ms,double recent_median){return frame_ms>=30.0&&recent_median>0&&frame_ms>=recent_median*3.0;}
  static double median(std::vector<double> values);
private:
  struct Click {
    uint64_t id=0;Clock::time_point start;int x=0,y=0;bool selected=false,group=false,global=false,reallocated=false;ClickType type=ClickType::Other;
    double coordinate=0,wndproc=0,left_click=0,mouse_move=0,hit=0,image_action=0,state_copy=0,action=0,post=0,sound=0;
    size_t draws_before=0,capacity_before=0,draws_after=0,capacity_after=0;unsigned action_number=0;
  };
  struct Aggregate {double total=0,max=0;uint64_t count=0;void add(double value){total+=value;max=value>max?value:max;++count;}double average()const{return count?total/count:0;}};
  Click* find_click(uint64_t id);
  static const char* click_name(ClickType type);
  bool enabled_=false;uint64_t next_click_=0,frames_=0,hitches_=0,relative_hitches_=0;
  Clock::time_point first_present_{},last_present_{};
  std::deque<std::pair<Clock::time_point,double> > recent_frames_;
  std::deque<Click> pending_clicks_;Click last_click_;bool have_last_click_=false;
  double worst_frame_=0,min_instant_fps_=0,worst_click_=0,worst_pickup_=0,worst_accepted_=0,worst_rejected_=0,worst_group_=0;
  uint64_t pickups_=0,accepted_=0,rejected_=0,dumps_=0,dialogs_=0,groups_=0,globals_=0;
  Aggregate render_,palette_,upload_,draw_,swap_,layers_,base_conversion_,foreground_conversion_,video_upload_,background_advance_;
  Aggregate blit_;uint64_t blit_source_pixels_=0;
  double max_wndproc_=0,max_left_click_=0,max_action_=0,max_post_=0,max_sound_=0,max_audio_play_=0,max_audio_stop_=0,max_audio_start_=0;
};
