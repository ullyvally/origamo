#pragma once
#include <cstdint>
#include <string>
#include <vector>

// One target outline cell.  group/variant are the original ITM field_02/field_00
// values; x/y are logical 640x400 pixels.
struct GeneratedLevelCell {
  uint8_t group = 0;
  uint8_t variant = 0;
  int16_t x = 0;
  int16_t y = 0;
};

struct GeneratedLevel {
  uint32_t seed = 1;
  int fill_percent = 30;
  int group_count = 3;
  std::string name;
  // Always original assets: a CEP graphics-setup basename and an XMI member.
  std::string background;
  std::string music;
  int score = 300;
  int belt = 0;
  int speed = 0;
  int spacing = 80;
  std::vector<GeneratedLevelCell> cells;
};

struct LevelGenerateOptions {
  uint32_t seed = 1;
  int fill_percent = 30;  // clamped to [5, 85]
  int groups = 3;         // clamped to [1, 6]
};

// Deterministic for a given (seed, fill_percent, groups).  The generator uses a
// symmetric template library plus a seeded growth/cleanup pass, then partitions
// the silhouette into contiguous colour groups and chooses the square/triangle
// tile variant from local cell occupancy.
GeneratedLevel generate_level(const LevelGenerateOptions& options);
