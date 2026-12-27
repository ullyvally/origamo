#pragma once
#include "resources.h"
#include <array>
#include <cstdint>
#include <string>
#include <vector>

struct MenuLeaf {
  bool active=false,splashing=false;
  int x=0,y=0,velocity=1,frame=0,display_frame=-1,group=1;
};

class MenuLeaves {
public:
  MenuLeaves(const std::string& root,bool enabled=true,int speed=5,uint32_t seed=0x4f524947u);
  void tick(double seconds);
  void draw(std::vector<uint8_t>& pixels)const;
  const std::array<MenuLeaf,13>& leaves()const{return leaves_;}
  const std::array<Image,5>& frames()const{return frames_;}
  const std::vector<Image>& resolved_frames()const{return resolved_frames_;}
  static const std::vector<std::string>& recovered_keys();
  static bool is_water_landing(int x,int y);
  void activate_for_test(unsigned index,int x,int y,int velocity=1,int group=1,int frame=0);
private:
  unsigned random(unsigned bound);
  void step();
  bool enabled_; int speed_; double accumulator_=0; uint32_t rng_;
  std::array<Image,5> frames_; std::vector<Image> resolved_frames_; std::array<MenuLeaf,13> leaves_{};
};
