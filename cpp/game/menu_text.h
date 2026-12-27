#pragma once

enum class MenuTextId { Settings,Music,MusicVolume,Sound,SoundVolume,ScreenSize,Language,Accept,English,Spanish,Russian };
const char* menu_text_key(MenuTextId id);
const char* menu_text_english(MenuTextId id);
