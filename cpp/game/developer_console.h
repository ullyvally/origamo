#pragma once
#include "persistent_state.h"
#include <array>
#include <cstdint>
#include <string>
#include <vector>

class DeveloperConsole {
public:
  DeveloperConsole(const std::string& root,const std::string& ai_models_dir=std::string(),
                   const std::string& history_path=std::string());
  // Persisted command history lives in <root>/console.log (or the explicit
  // history_path).  Tests disable it so they never touch the user's data
  // directory; a missing or unwritable file is always treated as an empty
  // history and never prevents the console opening.
  static void set_history_persistence(bool enabled);
  static constexpr int x(){return 48;} static constexpr int y(){return 30;}
  static constexpr int width(){return 544;} static constexpr int height(){return 340;}
  static constexpr size_t scrollback_limit(){return 1024;}
  void character(char ch);
  // Text caret position inside input(); left/right arrows move it and typed or
  // pasted text is inserted there.  Always in [0, input().size()].
  size_t cursor()const{return cursor_;}
  // Appends clipboard text as if typed: only printable ASCII is kept and the
  // input length cap still applies.  Used for Ctrl+V in the developer console.
  void paste(const std::string& text);
  void key_down(unsigned key);
  void mouse_wheel(int steps);
  void left_click(int x,int y);
  void tick(double seconds);
  void render(const std::vector<uint8_t>& base,const std::array<std::array<uint8_t,3>,256>& palette);
  int take_level_request(){int value=level_request_;level_request_=-1;return value;}
  // Consumes a `goto <level> ai <model> [seed] [difficulty]` request.  The level
  // request is part of this result, so callers must not also call
  // take_level_request() for it.  `seed` and `difficulty` are optional outputs:
  // when the command omitted them they are reported as -1 so the caller keeps
  // its own defaults (and an unspecified seed still means "current gameplay
  // seed").  Passing nullptr retrieves neither.
  bool take_ai_request(unsigned& level,std::string& model,long long* seed=nullptr,int* difficulty=nullptr){
    if(!ai_requested_)return false;
    level=unsigned(level_request_);level_request_=-1;
    ai_requested_=false;model=ai_model_;ai_model_.clear();
    if(seed)*seed=ai_seed_;
    if(difficulty)*difficulty=ai_difficulty_;
    ai_seed_=-1;ai_difficulty_=-1;return true;
  }
  bool take_ending_request(){bool value=ending_request_;ending_request_=false;return value;}
  void report(const std::string& line){append(line);}
  bool close_requested()const{return close_requested_;}
  void clear_close_request(){close_requested_=false;}
  const std::string& input()const{return input_;}
  const std::vector<std::string>& lines()const{return lines_;}
  size_t scroll_offset()const{return scroll_offset_;}
  size_t maximum_input_characters()const{return 256;}
  const std::vector<uint8_t>& pixels()const{return pixels_;}
  const std::array<std::array<uint8_t,3>,256>& palette()const{return palette_;}
private:
  void execute();
  void load_history();
  void save_history();
  void remember_command(const std::string& command);
  void recall_history(int direction);
  void append(const std::string& line);
  size_t visible_line_count()const;
  size_t maximum_scroll_offset()const;
  void scroll_lines(int lines);
  std::string clipped(const std::string& text,int pixels,bool keep_end)const;
  static std::string trim(const std::string& text);
  static std::string lower(const std::string& text);
  static uint8_t nearest(const std::array<std::array<uint8_t,3>,256>& palette,int r,int g,int b);
  std::string root_,input_,ai_models_dir_,ai_model_,history_path_;
  size_t cursor_=0;
  bool ai_requested_=false;
  long long ai_seed_=-1;int ai_difficulty_=-1;
  BitmapFont font_;
  std::vector<std::string> lines_;
  std::vector<std::string> history_;
  size_t history_index_=0;
  std::string history_draft_;
  size_t scroll_offset_=0;
  double cursor_elapsed_=0;
  bool cursor_visible_=true,close_requested_=false,ending_request_=false;
  int level_request_=-1;
  std::vector<uint8_t> pixels_;
  std::array<std::array<uint8_t,3>,256> palette_{};
};

GameplayState console_preview_gameplay(const std::string& root,unsigned player,unsigned ordinal,const PlayerPersistentState& persistent);
