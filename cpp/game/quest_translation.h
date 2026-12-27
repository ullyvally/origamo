#pragma once
#include "app_settings.h"
#include "gameplay_ui.h"
#include "quest_text.h"
#include <memory>
#include <string>

class QuestTranslation {
public:
  QuestTranslation(const std::string& root,AppLanguage selected);
  std::string text(QuestTextId id)const;
  const BitmapFont* font()const{return font_.get();}
  bool translated()const{return bool(font_);}
  AppLanguage selected_language()const{return selected_;}
private:
  AppLanguage selected_=AppLanguage::English;
  std::string texts_[16];
  std::unique_ptr<BitmapFont> font_;
};
