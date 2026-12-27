#pragma once
#include <cstddef>
#include <cstdint>

struct OriginalLevelData {
  const char* graphics_setup;
  const char* itm_base;
  const char* title;
  const char* music_member;
};

struct OriginalNavigationRecord {
  uint16_t left,right,up,down,color,level,aux,state;
};

std::size_t original_level_data_count();
const OriginalLevelData& original_level_data(unsigned ordinal);
std::size_t original_navigation_record_count();
const OriginalNavigationRecord& original_navigation_record(unsigned index);
std::size_t original_room_title_count();
const char* original_room_title(unsigned room);
