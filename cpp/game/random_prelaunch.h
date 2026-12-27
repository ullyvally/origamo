#pragma once
#include "gameplay_ui.h"
#include "level_definition.h"
#include "resources.h"
#include <array>
#include <string>
#include <vector>

class RandomPrelaunch {
public:
  RandomPrelaunch(const std::string& root,const LevelDefinition& definition,const GameplayState& state,uint8_t color_key=255);
  void render();
  void key_down(unsigned key);
  void mouse_button(){ready_=true;}
  bool ready()const{return ready_;}
  unsigned ordinal()const{return definition_.ordinal;}
  const GameplayState& state()const{return state_;}
  const std::string& text()const{return text_;}
  const std::vector<uint8_t>& pixels()const{return pixels_;}
  const std::array<std::array<uint8_t,3>,256>& palette()const{return palette_;}
private:
  void blit(const Image&,int,int,int key);
  LevelDefinition definition_;
  GameplayState state_;
  BitmapFont font_;
  std::array<Image,4> border_;
  std::array<Image,3> background_;
  std::array<std::array<uint8_t,3>,256> palette_{};
  std::vector<uint8_t> pixels_;
  std::string text_;
  uint8_t key_;
  bool ready_=false;
};
