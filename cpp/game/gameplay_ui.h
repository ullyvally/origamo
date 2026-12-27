#pragma once
#include <cstdint>
#include <string>
#include <vector>

enum class PlayMode : uint16_t { Basic=0,Master=1,Adventure=2,Random=3 };
enum class Difficulty : int16_t { Unset=-1,Standard=0,Easy=1,Expert=2 };

struct LevelStatistics {
  uint16_t completions=0,average_seconds=0,total_seconds=0,top_seconds=0,top_player=0;
  LevelStatistics(){}
  LevelStatistics(uint16_t c,uint16_t a,uint16_t t,uint16_t top,uint16_t p):completions(c),average_seconds(a),total_seconds(t),top_seconds(top),top_player(p){}
};
struct GameplayState {
  uint16_t selected_player=0,selected_level=14,room_index=0,lives=0,random_tries=1;
  std::string player_name,room_title,level_title,top_player_name;
  PlayMode mode=PlayMode::Basic;
  Difficulty difficulty=Difficulty::Standard;
  int16_t score=0;
  LevelStatistics statistics;
};
struct PanelLine { int x=8,y=0; std::string text; PanelLine(){} PanelLine(int px,int py,const std::string&t):x(px),y(py),text(t){} };

class BitmapFont {
public:
  explicit BitmapFont(std::vector<uint8_t> bytes);
  int height()const{return height_;}
  int glyph_width(uint8_t ch)const;
  int text_width(const std::string& text)const;
  void draw(std::vector<uint8_t>& pixels,int stride,int surface_height,int x,int y,const std::string& text,uint8_t color)const;
  void draw_scaled(std::vector<uint8_t>& pixels,int stride,int surface_height,int x,int y,const std::string& text,uint8_t color,int scale,int clip_top=0,int clip_bottom=-1)const;
private:
  std::vector<uint8_t> bytes_; int fixed_width_=0,height_=0; bool proportional_=false;
};

GameplayState load_original_gameplay_state(const std::string& root,unsigned player,unsigned ordinal);
int16_t adjusted_score_value(int base,Difficulty difficulty);
void apply_success(GameplayState&,uint16_t elapsed,int16_t points);
void apply_failure(GameplayState&,int16_t points);
unsigned random_level_ordinal(uint32_t& rng_state);
std::vector<std::string> random_outcome_messages(const std::string& root,bool success,uint16_t tries,uint32_t& rng_state);
std::vector<PanelLine> gameplay_panel_lines(const GameplayState&);
std::vector<std::string> wrap_original_dialog(const std::string& text);
void render_gameplay_panel(std::vector<uint8_t>& framebuffer,const BitmapFont&,const GameplayState&,std::vector<uint8_t>* coverage=nullptr);
void render_gameplay_dialog(std::vector<uint8_t>& framebuffer,const BitmapFont&,const std::string& text,bool exit_prompt,int extra_height=0,std::vector<uint8_t>* coverage=nullptr);
