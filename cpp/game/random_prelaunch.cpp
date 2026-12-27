#include "random_prelaunch.h"
#include <algorithm>
#include <sstream>
#include <stdexcept>

namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
Image member_image(const std::string&root,const std::string&member){for(unsigned i=0;i<16;++i){std::ostringstream n;n<<"GL00_CEP.";n.width(3);n.fill('0');n<<i;try{return CepBundle(Archive(join(root,n.str())).load(member)).image("1");}catch(const std::runtime_error&){}}throw std::runtime_error("missing Random pre-launch image "+member);}
}

RandomPrelaunch::RandomPrelaunch(const std::string&root,const LevelDefinition&definition,const GameplayState&state,uint8_t key):definition_(definition),state_(state),font_(load_dcl_file(join(root,"NTOPAZ11.FNP"))),palette_(load_palette(Archive(join(root,"GL00_PAL.000")),"GAME.PAL")),pixels_(640*400),text_("Press enter to play "+definition.title),key_(key){for(unsigned i=0;i<4;++i)border_[i]=member_image(root,"BORDER"+std::to_string(i)+".CEP");auto names=definition.background_members();for(unsigned i=0;i<3;++i)background_[i]=member_image(root,names[i]);render();}
void RandomPrelaunch::blit(const Image&im,int x,int y,int key){for(int sy=0;sy<im.height;++sy)for(int sx=0;sx<im.width;++sx){int dx=x+sx,dy=y+sy;if(dx<0||dx>=640||dy<0||dy>=400)continue;uint8_t p=im.pixels[sy*im.width+sx];if(key<0||p!=key)pixels_[dy*640+dx]=p;}}
void RandomPrelaunch::render(){std::fill(pixels_.begin(),pixels_.end(),0);for(unsigned i=0;i<4;++i)blit(border_[i],0,int(i)*100,-1);for(unsigned i=0;i<3;++i)blit(background_[i],0,int(i)*100,key_);render_gameplay_dialog(pixels_,font_,text_,false);}
void RandomPrelaunch::key_down(unsigned key){if(key==13||key==27)ready_=true;}
