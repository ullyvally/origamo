#include "final_ending.h"
#include "navigation_presentations.h"
#include <algorithm>

namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
}

FinalEnding::FinalEnding(const std::string&root,uint32_t seed):rng_(seed){
  CepBundle win(Archive(join(root,"GL00_CEP.015")).load("win.cep"));
  const char*win_keys[]={"1","1","1","1","1","2","2","2","3","3","3","2","2","2","5","5","6","6","5","5","8","8","8","9","9","9","10","10","10","12","12"};
  for(const char*key:win_keys)win_.push_back(win.image(key));
  CepBundle ball(Archive(join(root,"GL00_CEP.000")).load("ball.cep"));
  for(const char*key:{"win","white","yellow","green","orange","red","purple","blue","purple","blue"})ball_.push_back(ball.image(key));
}

void FinalEnding::reset_rng(uint32_t seed){rng_=seed;}
uint32_t FinalEnding::random(unsigned modulus){return navigation_presentation_rng_step(rng_)%modulus;}

void FinalEnding::tick(){
  ++counter_;win_frame_=counter_;if(counter_>=30)counter_=0;
  balls_visible_=balls_active_;
  if(balls_active_){
    for(unsigned i=0;i<balls_.size();++i){position_[i]+=batch_delta_-int((i+1)*2);balls_[i].image=1+i;balls_[i].x=position_[i]-int(random(8))+16;balls_[i].y=65-int(rise_);}
    rise_+=6;if(rise_>180)balls_active_=false;
  }
  // Activation follows this iteration's draw in the DOS routine.  The state
  // becomes visible on the next host render/tick pair.
  if(win_frame_==25){if(balls_active_)++recycled_batches_;rise_=0;balls_active_=true;position_.fill(10);batch_delta_=int(random(20));}
}

void FinalEnding::blit_clipped(std::vector<uint8_t>&dst,const Image&im,int anchor_x,int anchor_y,int key){
  int left=anchor_x+im.origin_x,top=anchor_y+im.origin_y;
  for(int iy=0;iy<im.height;++iy)for(int ix=0;ix<im.width;++ix){uint8_t p=im.pixels[iy*im.width+ix];int x=left+ix,y=top+iy;if(p!=key&&x>FinalEnding::left()&&x<FinalEnding::left()+FinalEnding::width()-1&&y>FinalEnding::top()&&y<FinalEnding::top()+FinalEnding::height()-1)dst[y*640+x]=p;}
}

void FinalEnding::render(std::vector<uint8_t>&dst)const{
  const int x=left(),y=top(),w=width(),h=height();
  for(int yy=0;yy<h;++yy)std::fill(dst.begin()+(y+yy)*640+x,dst.begin()+(y+yy)*640+x+w,0xb4);
  for(int xx=x;xx<x+w;++xx)dst[y*640+xx]=dst[(y+h-1)*640+xx]=0x20;
  for(int yy=y;yy<y+h;++yy)dst[yy*640+x]=dst[yy*640+x+w-1]=0x20;
  if(!win_frame_)return;
  const unsigned layers[]={0,5,win_frame_};
  for(unsigned index:layers)blit_clipped(dst,win_[index],index>=29?271:270,255,-1);
  if(balls_visible_)for(const auto&b:balls_)blit_clipped(dst,ball_[b.image],x+b.x,y+b.y,255);
  blit_clipped(dst,ball_[0],x+30,y+3,255);
}
