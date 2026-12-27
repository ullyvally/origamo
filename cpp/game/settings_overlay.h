#pragma once
#include "app_settings.h"
#include "gameplay_ui.h"
#include "menu_translation.h"
#include <array>
#include <memory>
#include <string>
#include <vector>

class SettingsOverlay {
public:
  explicit SettingsOverlay(const std::string& root,int maximum_scale=2);
  SettingsOverlay(const std::string& root,const std::vector<int>& available_scales);
  void open(const AppSettings&,const std::vector<uint8_t>& frozen,const std::array<std::array<uint8_t,3>,256>& palette);
  void cancel();
  void key_down(unsigned key);
  void left_click(int x,int y);
  bool active()const{return active_;}
  bool take_accepted(AppSettings&);
  const AppSettings& draft()const{return draft_;}
  void render();
  const std::vector<uint8_t>& pixels()const{return pixels_;}
  const std::array<std::array<uint8_t,3>,256>& palette()const{return palette_;}
  bool translated()const{return menu_&&menu_->translated();}
  static int slider_value(int x);
  static bool volume_controls_draw_numerals(){return false;}
  int maximum_scale()const{return maximum_scale_;}
  const std::vector<int>& available_scales()const{return available_scales_;}
  int scale_option_x(int scale)const;
  static int label_right(){return 270;}
  static int control_center_x(){return 405;}
  static int switch_x(){return control_center_x()-35;}
  static int slider_x(){return control_center_x()-108;}
  static int language_x(){return control_center_x()-60;}
  static int music_y(){return 65;}
  static int music_volume_y(){return 109;}
  static int sound_y(){return 153;}
  static int sound_volume_y(){return 197;}
  static int screen_size_y(){return 241;}
  static int language_y(){return 285;}
  static int accept_y(){return 337;}
private:
  void refresh_translation();
  const BitmapFont& active_font()const;
  std::string text(MenuTextId id)const;
  void build_palette();
  void fill(int x,int y,int w,int h,uint8_t color);
  void bevel(int x,int y,int w,int h,uint8_t body);
  void draw_switch(int x,int y,bool enabled);
  void draw_slider(int y,int value);
  void centered(int y,const std::string&,uint8_t color);
  void label(int y,const std::string&,uint8_t color);
  std::string root_;
  BitmapFont font_;
  std::unique_ptr<MenuTranslation> menu_;
  bool active_=false,accepted_=false;
  AppSettings draft_;
  std::vector<uint8_t> pixels_;
  std::array<std::array<uint8_t,3>,256> palette_{};
  int maximum_scale_=1;
  std::vector<int> available_scales_;
};
