#pragma once
#include <cstdint>
#include <string>
#include <vector>

enum class AppLanguage { English, Spanish, Russian };
const char* app_language_code(AppLanguage language);
const char* app_language_label(AppLanguage language);
AppLanguage next_app_language(AppLanguage language);

struct AppSettings {
  bool music_enable=true;
  int music_volume=9;
  bool sound_enable=true;
  int sound_volume=9;
  int screen_scale=1;
  AppLanguage language=AppLanguage::English;
  bool menu_leaves_enable=true;
  int menu_leaves_speed=5;
  std::vector<std::string> preserved_lines;
};

bool same_audio_settings(const AppSettings&,const AppSettings&);
AppSettings load_app_settings(const std::string& path);
void save_app_settings(const std::string& path,const AppSettings& settings);
uint8_t scale_u8_sample(uint8_t sample,int volume);
int16_t scale_s16_sample(int16_t sample,int volume);
