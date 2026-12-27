#include "menu_text.h"
namespace { struct Entry{MenuTextId id;const char*key;const char*text;};const Entry entries[]={
{MenuTextId::Settings,"settings","SETTINGS"},{MenuTextId::Music,"music","MUSIC"},{MenuTextId::MusicVolume,"music_volume","MUSIC VOLUME"},{MenuTextId::Sound,"sound","SOUND"},{MenuTextId::SoundVolume,"sound_volume","SOUND VOLUME"},{MenuTextId::ScreenSize,"screen_size","SCREEN SIZE"},{MenuTextId::Language,"language","LANGUAGE"},{MenuTextId::Accept,"accept","ACCEPT"},{MenuTextId::English,"english","English"},{MenuTextId::Spanish,"spanish","Espanol"},{MenuTextId::Russian,"russian","Russian"}};}
const char* menu_text_key(MenuTextId id){for(const auto&e:entries)if(e.id==id)return e.key;return "";}
const char* menu_text_english(MenuTextId id){for(const auto&e:entries)if(e.id==id)return e.text;return "";}
