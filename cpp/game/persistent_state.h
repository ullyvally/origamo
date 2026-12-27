#pragma once
#include "gameplay_ui.h"
#include "navigation.h"
#include <array>
#include <cstdint>
#include <string>
#include <vector>

struct PlayerDirectory {
  std::vector<uint8_t> bytes;
  std::vector<std::string> names;
  std::array<LevelStatistics,113> statistics{};
};

struct PersistentModeState {
  Difficulty difficulty=Difficulty::Unset;
  int16_t score=0;
  uint16_t field_04=0,field_06=0,field_08=0;
  uint16_t current_room=0,auxiliary_room=0,synchronized_room=0;
  std::array<uint16_t,113> completion{};
};

struct PlayerPersistentState {
  std::vector<uint8_t> bytes;
  uint16_t lives=0;
  PlayMode selected_mode=PlayMode::Basic;
  std::array<PersistentModeState,4> modes{};
  // The DOS file ends before Adventure record 49's state word.  It remains
  // part of the full runtime table, but is deliberately not serialized.
  uint16_t adventure_final_record_state=2;
};

PlayerDirectory load_player_directory(const std::string& path);
PlayerDirectory initialize_player_directory();
PlayerDirectory load_or_initialize_player_directory(const std::string& path);
void save_player_directory(const std::string& path,const PlayerDirectory& directory);
unsigned append_player(PlayerDirectory& directory,const std::string& name);
bool valid_player_name(const std::string& name);

PlayerPersistentState load_player_state(const std::string& path);
void save_player_state(const std::string& path,const PlayerPersistentState& state);
PlayerPersistentState initialize_player_state(const std::string& original_root);
void select_mode(PlayerPersistentState& state,PlayMode mode);
void initialize_mode_difficulty(PlayerPersistentState& state,Difficulty difficulty);
BasicNavigationState navigation_state(const PlayerPersistentState& state,PlayMode mode);
void store_navigation_state(PlayerPersistentState& state,PlayMode mode,const BasicNavigationState& navigation);
void store_gameplay_state(PlayerDirectory& directory,PlayerPersistentState& player,const GameplayState& gameplay);
void store_gameplay_outcome(PlayerDirectory& directory,PlayerPersistentState& player,const GameplayState& gameplay,int result);
void reset_exhausted_adventure(PlayerPersistentState& state,const std::string& original_root);
void reset_completed_mode_navigation(PlayerPersistentState& state,PlayMode mode,const std::string& original_root);
bool award_adventure_extra_life(PlayerPersistentState& state,int& score_floor);
int adventure_initial_score_floor(int16_t score);
