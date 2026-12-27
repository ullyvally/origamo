#pragma once
#include "persistent_state.h"
#include "resources.h"
#include "app_settings.h"
#include "menu_leaves.h"
#include <array>
#include <string>
#include <vector>

enum class FrontEndStage { PlayerSelect, NameEntry, CreateConfirm, ResetConfirm, ModeSelect, RandomLevelEntry, RandomLevelError, DifficultySelect, Ready, ExitConfirm, Exit };
enum class NameEntryOrigin { PlayerSelect, ModeSelect };
class FrontEndGame {
public:
  FrontEndGame(const std::string& root,bool trace=false);
  FrontEndGame(const std::string& root,const AppSettings&,bool trace=false);
  FrontEndGame(const std::string& root,const PlayerDirectory& directory,const PlayerPersistentState& persistent,unsigned selected_player,bool trace=false);
  FrontEndGame(const std::string& root,const PlayerDirectory& directory,const PlayerPersistentState& persistent,unsigned selected_player,const AppSettings&,bool trace=false);
  void render();
  void tick(double seconds);
  void key_down(unsigned key);
  void text_input(char ch);
  void mouse_move(int x,int y){mouse_x_=x;mouse_y_=y;}
  void left_click(int x,int y);
  void right_click();
  const std::vector<uint8_t>& pixels()const{return framebuffer_;}
  const std::array<std::array<uint8_t,3>,256>& palette()const{return palette_;}
  FrontEndStage stage()const{return stage_;}
  bool ready()const{return stage_==FrontEndStage::Ready;}
  bool exit_requested()const{return stage_==FrontEndStage::Exit;}
  unsigned player_index()const{return player_index_;}
  bool has_player()const{return has_player_;}
  const PlayerDirectory& directory()const{return directory_;}
  const PlayerPersistentState& persistent_state()const{return persistent_;}
  const std::string& entry_name()const{return entry_name_;}
  int take_random_level(){int value=random_level_;random_level_=-1;return value;}
  int selected_row()const{return selected_row_;}
  const MenuLeaves& menu_leaves()const{return leaves_;}
  MenuLeaves& menu_leaves(){return leaves_;}
  static uint8_t score_label_background(){return 8;}
  static uint8_t score_label_text(){return 0x1f;}
  bool take_settings_request(){bool value=settings_requested_;settings_requested_=false;return value;}
  bool take_hiscore_request(){bool value=hiscore_requested_;hiscore_requested_=false;return value;}
  const Image& f1_tone_icon()const{return f1_tone_icon_;}
  static int f1_icon_x(){return 468;} static int f2_icon_x(){return 536;}
  static int icon_y(){return 22;} static int icon_width(){return 64;} static int icon_height(){return 54;}
  static int icon_visible_x(){return 0;} static int icon_visible_y(){return 0;}
  static int icon_visible_width(){return 56;} static int icon_visible_height(){return 54;}
  static int icon_group_center(){return (f1_icon_x()+icon_visible_x()+f2_icon_x()+icon_visible_x()+icon_visible_width())/2;}
  static bool mode_control_hit(int x,int y){return x>=30&&x<=162&&y>=68&&y<=98;}
  static bool mode_upper_hit(int x,int y){return x>=146&&x<=162&&y>=68&&y<=82;}
  int score_label_x()const;
  void begin_name_entry(NameEntryOrigin origin=NameEntryOrigin::PlayerSelect);
private:
  void select_existing();
  void accept_name();
  void select_mode(PlayMode mode);
  void play();
  void accept_difficulty(Difficulty difficulty);
  void persist_selected();
  void blit(const Image&,int,int,int key=255);
  void draw_panel(int x,int y,int w,int h);
  void draw_f2_icon();
  bool mode_click(int x,int y);
  std::string root_;
  bool trace_=false;
  PlayerDirectory directory_;
  PlayerPersistentState persistent_;
  FrontEndStage stage_=FrontEndStage::PlayerSelect;
  unsigned player_index_=0;
  bool has_player_=false;
  bool settings_requested_=false,hiscore_requested_=false;
  NameEntryOrigin name_origin_=NameEntryOrigin::PlayerSelect;
  FrontEndStage exit_cancel_stage_=FrontEndStage::PlayerSelect;
  int selected_row_=0,difficulty_row_=0,mouse_x_=0,mouse_y_=0;
  std::string entry_name_;
  std::string random_entry_;
  std::string random_error_;
  int random_level_=-1;
  BitmapFont font_;
  MenuLeaves leaves_;
  std::array<Image,4> background_;
  std::array<Image,4> mode_buttons_;
  Image play_button_,new_button_,quit_button_,f1_tone_icon_;
  std::array<std::array<uint8_t,3>,256> palette_{};
  std::vector<uint8_t> framebuffer_;
};
