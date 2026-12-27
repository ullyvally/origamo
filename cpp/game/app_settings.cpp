#include "app_settings.h"
#include <algorithm>
#include <cctype>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <stdexcept>
#ifdef _WIN32
#include <windows.h>
#endif

namespace {
std::string trim(const std::string&s){size_t a=0,b=s.size();while(a<b&&std::isspace((unsigned char)s[a]))++a;while(b>a&&std::isspace((unsigned char)s[b-1]))--b;return s.substr(a,b-a);}
bool known(const std::string&k){return k=="music_enable"||k=="music_volume"||k=="sound_enable"||k=="sound_volume"||k=="screen_scale"||k=="language"||k=="menu_leaves_enable"||k=="menu_leaves_speed";}
std::string line_for(const std::string&k,const AppSettings&s){if(k=="music_enable")return k+"="+(s.music_enable?"true":"false");if(k=="music_volume")return k+"="+std::to_string(s.music_volume);if(k=="sound_enable")return k+"="+(s.sound_enable?"true":"false");if(k=="sound_volume")return k+"="+std::to_string(s.sound_volume);if(k=="screen_scale")return k+"="+std::to_string(s.screen_scale);if(k=="language")return k+"="+app_language_code(s.language);if(k=="menu_leaves_enable")return k+"="+(s.menu_leaves_enable?"true":"false");return k+"="+std::to_string(s.menu_leaves_speed);}
}
const char* app_language_code(AppLanguage l){return l==AppLanguage::Spanish?"es":l==AppLanguage::Russian?"ru":"en";}
const char* app_language_label(AppLanguage l){return l==AppLanguage::Spanish?"Espanol":l==AppLanguage::Russian?"Russian":"English";}
AppLanguage next_app_language(AppLanguage l){return l==AppLanguage::English?AppLanguage::Spanish:l==AppLanguage::Spanish?AppLanguage::Russian:AppLanguage::English;}
bool same_audio_settings(const AppSettings&a,const AppSettings&b){return a.music_enable==b.music_enable&&a.music_volume==b.music_volume&&a.sound_enable==b.sound_enable&&a.sound_volume==b.sound_volume;}
AppSettings load_app_settings(const std::string&p){AppSettings s;std::ifstream f(p);if(!f)return s;std::string line;while(std::getline(f,line)){s.preserved_lines.push_back(line);std::string t=trim(line);if(t.empty()||t[0]=='#'||t[0]==';')continue;size_t eq=t.find('=');if(eq==std::string::npos)continue;std::string k=trim(t.substr(0,eq)),v=trim(t.substr(eq+1));if(k=="language"){if(v=="es")s.language=AppLanguage::Spanish;else if(v=="ru")s.language=AppLanguage::Russian;else s.language=AppLanguage::English;}else if(k=="music_enable"||k=="sound_enable"||k=="menu_leaves_enable"){bool *field=k=="music_enable"?&s.music_enable:k=="sound_enable"?&s.sound_enable:&s.menu_leaves_enable;if(v=="true")*field=true;else if(v=="false")*field=false;}else if(k=="music_volume"||k=="sound_volume"||k=="screen_scale"||k=="menu_leaves_speed"){std::istringstream in(v);int n;char extra;if((in>>n)&&!(in>>extra)){if(k=="screen_scale"){if((n>=1&&n<=5)||n==15)s.screen_scale=n;}else{int maximum=k=="menu_leaves_speed"?10:9;n=std::max(1,std::min(maximum,n));if(k=="music_volume")s.music_volume=n;else if(k=="sound_volume")s.sound_volume=n;else s.menu_leaves_speed=n;}}}}return s;}
void save_app_settings(const std::string&p,const AppSettings&s){std::vector<std::string>out;bool seen[8]={};const char*k[]={"music_enable","music_volume","sound_enable","sound_volume","screen_scale","language","menu_leaves_enable","menu_leaves_speed"};for(const auto&line:s.preserved_lines){std::string t=trim(line);size_t eq=t.find('=');std::string key=eq==std::string::npos?std::string():trim(t.substr(0,eq));if(!known(key)){out.push_back(line);continue;}int i=0;while(i<8&&key!=k[i])++i;if(i<8&&!seen[i]){out.push_back(line_for(key,s));seen[i]=true;}}for(int i=0;i<8;++i)if(!seen[i])out.push_back(line_for(k[i],s));std::string tmp=p+".tmp";{std::ofstream f(tmp,std::ios::trunc);if(!f)throw std::runtime_error("cannot write "+tmp);for(const auto&line:out)f<<line<<"\n";f.flush();if(!f){f.close();std::remove(tmp.c_str());throw std::runtime_error("cannot write "+tmp);}f.close();if(!f){std::remove(tmp.c_str());throw std::runtime_error("cannot close "+tmp);}}
#ifdef _WIN32
if(!MoveFileExA(tmp.c_str(),p.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)){DWORD e=GetLastError();std::remove(tmp.c_str());throw std::runtime_error("cannot replace "+p+" (Windows error "+std::to_string(e)+")");}
#else
if(std::rename(tmp.c_str(),p.c_str())!=0){std::remove(tmp.c_str());throw std::runtime_error("cannot replace "+p);}
#endif
}
uint8_t scale_u8_sample(uint8_t sample,int volume){volume=std::max(1,std::min(9,volume));int centered=int(sample)-128,scaled=centered*volume/9;return uint8_t(std::max(0,std::min(255,128+scaled)));}
int16_t scale_s16_sample(int16_t sample,int volume){volume=std::max(1,std::min(9,volume));long scaled=long(sample)*volume/9;return int16_t(std::max<long>(-32768,std::min<long>(32767,scaled)));}
