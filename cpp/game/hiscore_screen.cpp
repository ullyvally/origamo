#include "hiscore_screen.h"
#include <algorithm>
#include <sstream>
#include <stdexcept>

namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
Image member_image(const std::string&root,const std::string&member){for(unsigned i=0;i<16;++i){std::ostringstream n;n<<"GL00_CEP.";n.width(3);n.fill('0');n<<i;try{return CepBundle(Archive(join(root,n.str())).load(member)).image("1");}catch(const std::runtime_error&){}}throw std::runtime_error("missing HISCORE resource "+member);}
void opaque(std::vector<uint8_t>&p,const Image&im,int x,int y){x+=im.origin_x;y+=im.origin_y;for(int iy=0;iy<im.height;++iy)for(int ix=0;ix<im.width;++ix)if(x+ix>=0&&x+ix<640&&y+iy>=0&&y+iy<400)p[(y+iy)*640+x+ix]=im.pixels[iy*im.width+ix];}
}
std::vector<LeaderboardEntry> rank_leaderboard(const PlayerDirectory&d,const std::vector<PlayerPersistentState>&states,unsigned current,const PlayerPersistentState* live,PlayMode mode){if(states.size()!=d.names.size())throw std::runtime_error("leaderboard state");std::vector<LeaderboardEntry> out;for(unsigned i=0;i<d.names.size();++i){const PlayerPersistentState&s=(live&&i==current)?*live:states[i];LeaderboardEntry e;e.player_index=i;e.name=d.names[i];e.score=s.modes[unsigned(mode)].score;out.push_back(e);}std::stable_sort(out.begin(),out.end(),[](const LeaderboardEntry&a,const LeaderboardEntry&b){return a.score>b.score;});return out;}
HiscoreScreen::HiscoreScreen(const std::string&root):font_(load_dcl_file(join(root,"DIAMON12.FNT"))),palette_(load_palette(Archive(join(root,"GL00_PAL.000")),"HI.PAL")),pixels_(640*400){for(unsigned i=0;i<4;++i)bands_[i]=member_image(root,"HISCORE"+std::to_string(i)+".CEP");}
void HiscoreScreen::set(PlayMode m,const std::vector<LeaderboardEntry>&e){mode_=m;entries_=e;}
void HiscoreScreen::render(){for(unsigned i=0;i<4;++i)opaque(pixels_,bands_[i],0,int(i)*100);const char*names[]={"BASIC","MASTER","ADVENTURE","RANDOM"};std::string heading=names[unsigned(mode_)];font_.draw(pixels_,640,400,(640-font_.text_width(heading))/2,95,heading,0xb4);for(unsigned i=0;i<entries_.size()&&i<20;++i){int x=i<10?70:370,y=158+int(i%10)*24;font_.draw(pixels_,640,400,x,y,entries_[i].name,0x1f);std::string score=std::to_string(entries_[i].score);font_.draw(pixels_,640,400,x+160-font_.text_width(score),y,score,0x1f);}}
