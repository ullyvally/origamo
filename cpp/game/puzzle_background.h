#pragma once
#include "level_definition.h"
#include "resources.h"
#include <array>
#include <cstdint>
#include <string>
#include <vector>

struct BackgroundRect { int x=0,y=0,width=0,height=0; BackgroundRect(){} BackgroundRect(int px,int py,int w,int h):x(px),y(py),width(w),height(h){} };

struct PuzzleBackground {
  int origin_x=0,origin_y=0,width=0,height=0;
  std::vector<uint8_t> indexed_pixels;
  std::array<std::array<uint8_t,3>,256> palette{};
  BackgroundRect rect()const{return BackgroundRect{origin_x,origin_y,width,height};}
};

PuzzleBackground compose_level_background_picture(const std::array<Image,3>& bands,const std::vector<uint8_t>& backing,const std::array<std::array<uint8_t,3>,256>& palette);
PuzzleBackground load_puzzle_background(const std::string& root,const LevelDefinition& definition);
std::vector<uint8_t> puzzle_background_rgb(const PuzzleBackground& background);
