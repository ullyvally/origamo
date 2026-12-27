#include "level_definition.h"
#include "audio_resources.h"
#include "original_exe_data.h"
#include "resources.h"
#include <algorithm>
#include <cctype>
#include <mutex>
#include <sstream>
#include <stdexcept>

namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
std::string upper(std::string s){std::transform(s.begin(),s.end(),s.begin(),[](unsigned char c){return char(std::toupper(c));});return s;}
std::vector<int> section(const std::string&s,const std::string&name,const std::string&next){size_t a=s.find(name),z=next.empty()?s.size():s.find(next,a+name.size());if(a==std::string::npos||z==std::string::npos)throw std::runtime_error("TUNE.DAT section "+name);std::vector<int>v;for(size_t i=a+name.size();i<z;){if(i+1<z&&s[i]=='/'&&s[i+1]=='/'){while(i<z&&s[i]!='\n')++i;}else if(std::isdigit((unsigned char)s[i])){int n=0;while(i<z&&std::isdigit((unsigned char)s[i]))n=n*10+s[i++]-'0';v.push_back(n);}else ++i;}return v;}
std::vector<uint8_t> member(const std::string&root,const char*prefix,unsigned count,const std::string&name){for(unsigned i=0;i<count;++i){std::ostringstream p;p<<prefix;p.width(3);p.fill('0');p<<i;try{return Archive(join(root,p.str())).load(name);}catch(const std::runtime_error&){} }throw std::runtime_error("missing member "+name);}

LevelDefinition build_custom_definition(const CustomLevelInfo& info,Difficulty difficulty){
  LevelDefinition d;
  d.ordinal=info.ordinal;
  d.title=info.title;
  d.graphics_setup=info.graphics_setup;
  d.music_member=upper(info.music_member);
  d.score=info.score;
  d.belt=info.belt;
  d.speed=info.speed;
  d.spacing=info.spacing;
  d.runtime_speed=d.speed;
  d.runtime_spacing=d.spacing;
  if(difficulty==Difficulty::Expert){++d.runtime_speed;d.runtime_spacing>>=1;}
  else if(difficulty==Difficulty::Easy){--d.runtime_speed;d.runtime_spacing<<=1;}
  d.runtime_speed=std::max(0,std::min(2,d.runtime_speed));
  d.runtime_spacing=std::max(10,std::min(60,d.runtime_spacing));
  d.movement=d.runtime_speed==2?4:d.runtime_speed==1?2:1;
  d.custom=true;
  d.enhanced_background=info.enhanced_background;
  d.enhanced_background_path=info.enhanced_background_path;
  d.background_none=info.background_none;
  d.enhanced_music=info.enhanced_music;
  d.enhanced_music_path=info.enhanced_music_path;
  d.music_none=info.music_none;
  d.has_background_rect=info.has_background_rect;
  d.background_rect_x=info.background_rect_x;
  d.background_rect_y=info.background_rect_y;
  d.background_rect_w=info.background_rect_w;
  d.background_rect_h=info.background_rect_h;
  d.custom_items=info.items;
  if(d.graphics_setup.empty())throw std::runtime_error("empty graphics setup");
  return d;
}
}

LevelDefinition build_custom_level_definition(const CustomLevelInfo& info,Difficulty difficulty){
  return build_custom_definition(info,difficulty);
}

TuneEntry load_tune_entry(const std::string&root,unsigned ordinal){auto b=load_dcl_file(join(root,"TUNE.DAT"));std::string s(b.begin(),b.end());auto scores=section(s,"SCORES","SPEED"),speed=section(s,"SPEED","SPACING"),spacing=section(s,"SPACING","BELT"),belt=section(s,"BELT","WINA");if(ordinal>=scores.size()||ordinal>=speed.size()||ordinal>=spacing.size()||ordinal>=belt.size())throw std::runtime_error("TUNE.DAT ordinal "+std::to_string(ordinal));TuneEntry t;t.score=scores[ordinal];t.speed=speed[ordinal];t.spacing=spacing[ordinal];t.belt=belt[ordinal];return t;}
std::vector<std::string> LevelDefinition::background_members()const{std::vector<std::string>v;std::string base=upper(graphics_setup);for(int i=0;i<3;++i)v.push_back(base+std::to_string(i)+".CEP");return v;}
LevelDefinition resolve_level_definition(const std::string&root,unsigned ordinal,Difficulty difficulty){
  const auto& custom=cached_custom_levels(root);
  if(const CustomLevelInfo* info=find_custom_level(custom,ordinal))
    return build_custom_definition(*info,difficulty);
  const OriginalLevelData&o=original_level_data(ordinal);
  TuneEntry t=load_tune_entry(root,ordinal);
  LevelDefinition d;d.ordinal=ordinal;d.title=o.title;d.itm_member=upper(o.itm_base)+".ITM";d.music_member=upper(o.music_member);d.graphics_setup=o.graphics_setup;d.score=t.score;d.belt=t.belt;d.speed=t.speed;d.spacing=t.spacing;d.runtime_speed=d.speed;d.runtime_spacing=d.spacing;if(difficulty==Difficulty::Expert){++d.runtime_speed;d.runtime_spacing>>=1;}else if(difficulty==Difficulty::Easy){--d.runtime_speed;d.runtime_spacing<<=1;}d.runtime_speed=std::max(0,std::min(2,d.runtime_speed));d.runtime_spacing=std::max(10,std::min(60,d.runtime_spacing));d.movement=d.runtime_speed==2?4:d.runtime_speed==1?2:1;if(d.graphics_setup.empty())throw std::runtime_error("empty graphics setup");return d;
}
LevelValidation validate_common_levels(const std::string&root){LevelValidation out;for(unsigned ordinal=0;ordinal<113;++ordinal){try{(void)load_tune_entry(root,ordinal);}catch(const std::exception&){break;}++out.total;try{LevelDefinition d=resolve_level_definition(root,ordinal);auto rows=load_itm(Archive(join(root,"GL00_ITM.000")),d.itm_member);for(const auto&r:rows)if(r[5]!=0xffff&&(unsigned(r[1])*5+r[0])>=30)throw std::runtime_error("active ITM image index");for(const auto&n:d.background_members())(void)CepBundle(member(root,"GL00_CEP.",16,n)).image("1");XmiInfo x=validate_xmi(load_original_xmi(root,d.music_member));if(!x.event_chunks)throw std::runtime_error("XMI has no EVNT");++out.passed;}catch(const std::exception&e){out.failures.push_back("ordinal="+std::to_string(ordinal)+" error="+e.what());}}return out;}
