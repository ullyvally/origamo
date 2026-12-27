#pragma once
#include "app_settings.h"
#include "gameplay_ui.h"
#include <memory>
#include <string>

bool encode_translation_text(AppLanguage language,const std::string& utf8,std::string& encoded);
std::unique_ptr<BitmapFont> try_load_translation_font(const std::string& root,AppLanguage language);
const char* translation_font_member(AppLanguage language);
