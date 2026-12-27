#pragma once
#include "app_settings.h"
#include "gameplay_ui.h"
#include "menu_text.h"
#include <memory>
#include <string>

class MenuTranslation {
public:
  MenuTranslation(const std::string& root,AppLanguage selected);
  std::string text(MenuTextId id)const;
  const BitmapFont* font()const{return font_.get();}
  bool translated()const{return bool(font_);}
private:
  std::string texts_[11];
  std::unique_ptr<BitmapFont> font_;
};
