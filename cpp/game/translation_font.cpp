#include "translation_font.h"
#include "resources.h"
#include <algorithm>
#include <stdexcept>
#include <vector>

namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
unsigned glyph(AppLanguage language,unsigned cp){
  static const unsigned spanish[]={0xC1,0xC9,0xCD,0xD3,0xDA,0xDC,0xD1,0xE1,0xE9,0xED,0xF3,0xFA,0xFC,0xF1,0xBF,0xA1};
  if(language==AppLanguage::Spanish){for(unsigned i=0;i<16;++i)if(cp==spanish[i])return 0x80+i;return 256;}
  if(language==AppLanguage::Russian){if(cp==0x401)return 0x86;if(cp==0x451)return 0xA7;if(cp>=0x410&&cp<=0x415)return 0x80+(cp-0x410);if(cp>=0x416&&cp<=0x42f)return 0x87+(cp-0x416);if(cp>=0x430&&cp<=0x435)return 0xA1+(cp-0x430);if(cp>=0x436&&cp<=0x44f)return 0xA8+(cp-0x436);}
  return 256;
}
}
const char* translation_font_member(AppLanguage language){return language==AppLanguage::Spanish?"NTOPAZ11_ES.FNP":language==AppLanguage::Russian?"NTOPAZ11_RU.FNP":"NTOPAZ11.FNP";}
bool encode_translation_text(AppLanguage language,const std::string&s,std::string&out){out.clear();for(size_t i=0;i<s.size();){unsigned char c=s[i++];unsigned cp=0;if(c<0x80)cp=c;else if((c&0xe0)==0xc0&&i<s.size()){unsigned char b=s[i++];if((b&0xc0)!=0x80)return false;cp=((c&31)<<6)|(b&63);if(cp<0x80)return false;}else if((c&0xf0)==0xe0&&i+1<s.size()){unsigned char b=s[i++],d=s[i++];if((b&0xc0)!=0x80||(d&0xc0)!=0x80)return false;cp=((c&15)<<12)|((b&63)<<6)|(d&63);if(cp<0x800||(cp>=0xd800&&cp<=0xdfff))return false;}else return false;unsigned g=cp<0x80?cp:glyph(language,cp);if(g>255)return false;out.push_back(char(g));}return true;}
std::unique_ptr<BitmapFont> try_load_translation_font(const std::string&root,AppLanguage language){if(language==AppLanguage::English)return std::unique_ptr<BitmapFont>();try{std::unique_ptr<BitmapFont>font(new BitmapFont(load_dcl_file(join(root,std::string("enhance/translation/")+translation_font_member(language)))));unsigned last=language==AppLanguage::Spanish?0x8f:0xc1;std::vector<uint8_t>pixels(32*16);for(unsigned c=32;c<=last;++c){if(c==127)continue;if(!font->glyph_width(uint8_t(c)))throw std::runtime_error("missing glyph");std::fill(pixels.begin(),pixels.end(),0);font->draw(pixels,32,16,0,0,std::string(1,char(c)),1);}return font;}catch(...){return std::unique_ptr<BitmapFont>();}}
