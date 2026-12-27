#pragma once
#include "resources.h"
#include <array>
#include <string>

struct PuzzleArt {
  std::array<Image,28> pieces;
  std::array<std::string,28> piece_keys;
  std::array<Image,30> outlines;
  std::array<Image,5> crystals;
};

PuzzleArt load_puzzle_art(const std::string& root);
