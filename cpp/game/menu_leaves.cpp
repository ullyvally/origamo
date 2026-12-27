#include "menu_leaves.h"
#include <algorithm>
#include <sstream>
#include <stdexcept>

namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
CepBundle leaf_bundle(const std::string&root){return CepBundle(Archive(join(root,"GL00_CEP.008")).load("LEAVES.CEP"));}
const int special_positions[9][2]={{440,240},{454,218},{460,272},{594,234},{568,258},{578,280},{512,184},{580,200},{470,194}};
}
const std::vector<std::string>& MenuLeaves::recovered_keys(){static const std::vector<std::string> keys={"1","2","3","4","5","d1","d1","d2","d2","d2","d2","d3","d3","d3","d4","d4","d4","d5","d5","d5","d6","d6","d6"};return keys;}
bool MenuLeaves::is_water_landing(int x,int y){return x>182&&x<362&&y>336&&y<374;}
MenuLeaves::MenuLeaves(const std::string&root,bool enabled,int speed,uint32_t seed):enabled_(enabled),speed_(std::max(1,std::min(10,speed))),rng_(seed){CepBundle bundle=leaf_bundle(root);for(const auto&key:recovered_keys())resolved_frames_.push_back(bundle.image(key));for(unsigned i=0;i<5;++i)frames_[i]=resolved_frames_[i];}
unsigned MenuLeaves::random(unsigned bound){rng_=rng_*1664525u+1013904223u;return bound?(rng_>>8)%bound:0;}
void MenuLeaves::activate_for_test(unsigned i,int x,int y,int velocity,int group,int frame){if(i>=leaves_.size())throw std::runtime_error("leaf index");MenuLeaf&l=leaves_[i];l.active=true;l.splashing=false;l.x=x;l.y=y;l.velocity=velocity;l.frame=frame;l.display_frame=frame;l.group=group;}
void MenuLeaves::step(){for(auto&l:leaves_){if(!l.active){if(random(80)!=7)continue;l.active=true;l.splashing=false;l.frame=0;l.display_frame=-1;l.velocity=int(random(6))+1;if(random(3)==1){unsigned i=random(9);l.group=2;l.x=special_positions[i][0];l.y=special_positions[i][1];}else{l.group=1;l.x=int(random(108))+36;l.y=int(random(50))+172;}continue;}if(!l.splashing){l.x+=5-int(random(10));l.y+=l.velocity;if(l.frame>4)l.frame=0;}if(is_water_landing(l.x,l.y))l.splashing=true;if(l.frame>22){l.active=false;l.display_frame=-1;continue;}int bottom=l.group==2?350:380;if(l.y>bottom||l.x<35||l.x>605){l.active=false;l.display_frame=-1;continue;}l.display_frame=l.frame++;}}
void MenuLeaves::tick(double seconds){if(!enabled_||seconds<=0)return;accumulator_+=seconds*40.0*(double(speed_)/5.0);while(accumulator_>=1){step();accumulator_-=1;}}
void MenuLeaves::draw(std::vector<uint8_t>&p)const{if(!enabled_)return;for(const auto&l:leaves_)if(l.active&&l.display_frame>=0){const Image&im=resolved_frames_[unsigned(l.display_frame)];int x=l.x+im.origin_x,y=l.y+im.origin_y;for(int iy=0;iy<im.height;++iy)for(int ix=0;ix<im.width;++ix){int px=x+ix,py=y+iy;if(px>=0&&px<640&&py>=0&&py<400){uint8_t c=im.pixels[iy*im.width+ix];if(c!=255)p[py*640+px]=c;}}}}
