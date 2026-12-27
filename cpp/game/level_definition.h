#pragma once
#include "custom_level.h"
#include "gameplay_ui.h"
#include <string>
#include <vector>

struct TuneEntry { int score=0,belt=0,speed=0,spacing=0; };
struct LevelDefinition {
  unsigned ordinal=0;
  std::string title,itm_member,music_member,graphics_setup;
  int score=0,belt=0,speed=0,spacing=0,runtime_speed=0,runtime_spacing=0,movement=1;
  bool custom=false;
  // Optional editor-level selections.  For an enhanced background the CEP
  // graphics_setup above is only a fallback for the indexed presenter.
  bool enhanced_background=false;
  std::string enhanced_background_path;
  bool background_none=false;
  bool enhanced_music=false;
  std::string enhanced_music_path;
  bool music_none=false;
  bool has_background_rect=false;
  int background_rect_x=14,background_rect_y=10,background_rect_w=448,background_rect_h=287;
  std::vector<RuntimeItem> custom_items;
  std::vector<std::string> background_members()const;
};

TuneEntry load_tune_entry(const std::string& root,unsigned ordinal);
LevelDefinition build_custom_level_definition(const CustomLevelInfo& info,Difficulty difficulty);
LevelDefinition resolve_level_definition(const std::string& root,unsigned ordinal,Difficulty difficulty=Difficulty::Standard);

struct LevelValidation { unsigned passed=0,total=0; std::vector<std::string> failures; };
LevelValidation validate_common_levels(const std::string& root);
