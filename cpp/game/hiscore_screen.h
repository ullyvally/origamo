#pragma once
#include "persistent_state.h"
#include "resources.h"
#include <array>
#include <string>
#include <vector>

struct LeaderboardEntry { unsigned player_index=0; std::string name; int16_t score=0; };
std::vector<LeaderboardEntry> rank_leaderboard(const PlayerDirectory&,const std::vector<PlayerPersistentState>&,unsigned current_player,const PlayerPersistentState* current_state,PlayMode mode);

class HiscoreScreen {
public:
  explicit HiscoreScreen(const std::string& root);
  void set(PlayMode mode,const std::vector<LeaderboardEntry>& entries);
  void render();
  PlayMode mode()const{return mode_;}
  const std::vector<LeaderboardEntry>& entries()const{return entries_;}
  const std::vector<uint8_t>& pixels()const{return pixels_;}
  const std::array<std::array<uint8_t,3>,256>& palette()const{return palette_;}
  const std::array<Image,4>& bands()const{return bands_;}
private:
  BitmapFont font_; PlayMode mode_=PlayMode::Basic;
  std::vector<LeaderboardEntry> entries_; std::array<Image,4> bands_;
  std::array<std::array<uint8_t,3>,256> palette_{}; std::vector<uint8_t> pixels_;
};
