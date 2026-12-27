#include "quest_translation.h"
#include "translation_font.h"
#include <cctype>
#include <fstream>
#include <map>
#include <set>
#include <stdexcept>

namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
std::string trim(const std::string&s){size_t a=0,b=s.size();while(a<b&&std::isspace((unsigned char)s[a]))++a;while(b>a&&std::isspace((unsigned char)s[b-1]))--b;return s.substr(a,b-a);}
bool known_key(const std::string& key){for(int i=1;i<=16;++i)if(key==quest_text_key(QuestTextId(i)))return true;return false;}

}
QuestTranslation::QuestTranslation(const std::string&root,AppLanguage selected):selected_(selected){
  if(selected==AppLanguage::English)return;
  try{
    std::ifstream f(join(root,"enhance/translation/quests.txt"));if(!f)throw std::runtime_error("missing quests");
    std::map<std::string,std::string> values;std::set<std::string> seen;std::string section,line;unsigned line_number=0;
    const std::string wanted=selected==AppLanguage::Spanish?"es":"ru";
    while(std::getline(f,line)){++line_number;if(line_number==1&&line.size()>=3&&(unsigned char)line[0]==0xef&&(unsigned char)line[1]==0xbb&&(unsigned char)line[2]==0xbf)line.erase(0,3);std::string t=trim(line);if(t.empty()||t[0]=='#')continue;if(t.front()=='['&&t.back()==']'){section=t.substr(1,t.size()-2);if(section!="es"&&section!="ru")throw std::runtime_error("bad section");continue;}size_t eq=t.find('=');if(eq==std::string::npos||section.empty())throw std::runtime_error("bad translation line");std::string key=trim(t.substr(0,eq)),value=trim(t.substr(eq+1));std::string composite=section+"\n"+key;if(key.empty()||value.empty()||!known_key(key)||!seen.insert(composite).second)throw std::runtime_error("bad translation key");if(section==wanted)values[key]=value;}
    for(int i=0;i<16;++i){QuestTextId id=QuestTextId(i+1);auto it=values.find(quest_text_key(id));if(it==values.end()||!encode_translation_text(selected,it->second,texts_[i]))throw std::runtime_error("incomplete translation");}
    font_=try_load_translation_font(root,selected);if(!font_)throw std::runtime_error("missing translation font");for(const auto&text:texts_)for(unsigned char ch:text)if(!font_->glyph_width(ch))throw std::runtime_error("missing translation glyph");
  }catch(...){font_.reset();for(auto&t:texts_)t.clear();}
}
std::string QuestTranslation::text(QuestTextId id)const{int i=int(id)-1;if(font_&&i>=0&&i<16)return texts_[i];return quest_text_english(id);}
