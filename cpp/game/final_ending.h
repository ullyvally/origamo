#pragma once
#include "resources.h"
#include <array>
#include <cstdint>
#include <string>
#include <vector>

struct FinalEndingBall { unsigned image=0; int x=0,y=0; };

// Isolated implementation of FUN_13c9_0aac.  It deliberately does not use
// NavigationPresentationPattern or any ordinary navigation-event counters.
class FinalEnding {
public:
  FinalEnding(const std::string& root,uint32_t seed);
  void reset_rng(uint32_t seed);
  void tick();
  void render(std::vector<uint8_t>& framebuffer)const;
  bool accepts_key(unsigned key)const{return key==13||key==0x20||key==27;}
  unsigned win_frame()const{return win_frame_;}
  bool balls_active()const{return balls_active_;}
  unsigned active_ball_count()const{return balls_active_?8u:0u;}
  const std::array<FinalEndingBall,8>& balls()const{return balls_;}
  unsigned recycled_batches()const{return recycled_batches_;}
  uint32_t rng_state()const{return rng_;}
  static constexpr unsigned slot_count(){return 8;}
  static constexpr unsigned wait_argument(){return 10;}
  static constexpr int left(){return 220;} static constexpr int top(){return 150;}
  static constexpr int width(){return 220;} static constexpr int height(){return 200;}
private:
  uint32_t random(unsigned modulus);
  static void blit_clipped(std::vector<uint8_t>&,const Image&,int,int,int);
  std::vector<Image> win_;
  std::vector<Image> ball_;
  uint32_t rng_=1;
  unsigned counter_=0,win_frame_=0,rise_=0,recycled_batches_=0;
  bool balls_active_=false;
  bool balls_visible_=false;
  int batch_delta_=0;
  std::array<int,8> position_{{10,10,10,10,10,10,10,10}};
  std::array<FinalEndingBall,8> balls_{};
};
