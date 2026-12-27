#pragma once
#include "level_generator.h"
#include "puzzle_core.h"
#include <string>
#include <vector>

struct CustomLevelInfo {
  unsigned ordinal = 0;
  std::string title;
  std::string file_path;
  // Resolved values used by the existing CEP/XMI presentation path.  For an
  // enhanced background this is a CEP fallback; for enhanced/none music it is
  // empty.  The explicit enhanced selections are kept below for the optional
  // enhanced runtime paths.
  std::string graphics_setup;
  std::string music_member;
  bool enhanced_background = false;
  std::string enhanced_background_path;
  bool background_none = false;
  bool enhanced_music = false;
  std::string enhanced_music_path;
  bool music_none = false;
  bool has_background_rect = false;
  int background_rect_x = 14;
  int background_rect_y = 10;
  int background_rect_w = 448;
  int background_rect_h = 287;
  int grid = 32;
  int grid_origin_x = 14;
  int grid_origin_y = 10;
  int score = 300;
  int belt = 0;
  int speed = 0;
  int spacing = 80;
  std::vector<RuntimeItem> items;
};

std::vector<CustomLevelInfo> load_custom_levels(const std::string& root);
const std::vector<CustomLevelInfo>& cached_custom_levels(const std::string& root);
// Appends an in-memory generated level to the cached custom-level list and
// returns its runtime ordinal.  Used by the F12 `goto random` command; no file
// is written.
unsigned append_generated_custom_level(const std::string& root, const GeneratedLevel& generated);
const CustomLevelInfo* find_custom_level(const std::vector<CustomLevelInfo>& levels, unsigned ordinal);
