#include "puzzle_background.h"
#include <algorithm>
#include <limits>
#include <sstream>
#include <stdexcept>

namespace {
constexpr int canvas_width=640,canvas_height=400;
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
Image find_background(const std::string&root,const std::string&member){for(unsigned archive=0;archive<16;++archive){std::ostringstream path;path<<"GL00_CEP.";path.width(3);path.fill('0');path<<archive;try{return CepBundle(Archive(join(root,path.str())).load(member)).image("1");}catch(const std::runtime_error&){} }throw std::runtime_error("missing background "+member);}
void composite(std::vector<uint8_t>&pixels,const Image&image,int y,bool transparent){for(int sy=0;sy<image.height;++sy)for(int x=0;x<image.width;++x){int dy=y+sy;if(x<0||x>=canvas_width||dy<0||dy>=canvas_height)continue;uint8_t value=image.pixels[size_t(sy)*image.width+x];if(!transparent||value!=255)pixels[size_t(dy)*canvas_width+x]=value;}}
}

PuzzleBackground compose_level_background_picture(const std::array<Image,3>&bands,const std::vector<uint8_t>&backing,const std::array<std::array<uint8_t,3>,256>&palette){
  if(backing.size()!=size_t(canvas_width)*canvas_height)throw std::runtime_error("background backing extent");
  std::vector<uint8_t> flattened=backing,coverage(size_t(canvas_width)*canvas_height,0);
  int left=canvas_width,top=canvas_height,right=-1,bottom=-1;
  for(unsigned band=0;band<3;++band){const Image&image=bands[band];if(image.pixels.size()!=size_t(image.width)*image.height)throw std::runtime_error("background image extent");for(int y=0;y<image.height;++y)for(int x=0;x<image.width;++x){int dy=int(band)*100+y;if(x<0||x>=canvas_width||dy<0||dy>=canvas_height)continue;uint8_t pixel=image.pixels[size_t(y)*image.width+x];if(pixel==255)continue;size_t at=size_t(dy)*canvas_width+x;coverage[at]=1;flattened[at]=pixel;left=std::min(left,x);right=std::max(right,x);top=std::min(top,dy);bottom=std::max(bottom,dy);}}
  if(right<left||bottom<top)throw std::runtime_error("completely transparent level background");
  for(;;){int covered=0;for(int x=left;x<=right;++x)covered+=coverage[size_t(top)*canvas_width+x];if(covered*10<right-left+1){++top;continue;}covered=0;for(int x=left;x<=right;++x)covered+=coverage[size_t(bottom)*canvas_width+x];if(covered*10<right-left+1){--bottom;continue;}covered=0;for(int y=top;y<=bottom;++y)covered+=coverage[size_t(y)*canvas_width+left];if(covered*10<bottom-top+1){++left;continue;}covered=0;for(int y=top;y<=bottom;++y)covered+=coverage[size_t(y)*canvas_width+right];if(covered*10<bottom-top+1){--right;continue;}break;}
  if(right<left||bottom<top)throw std::runtime_error("no dense level background coverage");
  PuzzleBackground out;out.origin_x=left;out.origin_y=top;out.width=right-left+1;out.height=bottom-top+1;out.palette=palette;out.indexed_pixels.resize(size_t(out.width)*out.height);for(int y=0;y<out.height;++y)std::copy(flattened.begin()+size_t(top+y)*canvas_width+left,flattened.begin()+size_t(top+y)*canvas_width+right+1,out.indexed_pixels.begin()+size_t(y)*out.width);return out;
}
PuzzleBackground load_puzzle_background(const std::string&root,const LevelDefinition&definition){const auto members=definition.background_members();if(members.size()!=3)throw std::runtime_error("background member count");Archive cep0(join(root,"GL00_CEP.000"));std::vector<uint8_t> backing(size_t(canvas_width)*canvas_height,0);for(int i=0;i<4;++i)composite(backing,CepBundle(cep0.load("BORDER"+std::to_string(i)+".CEP")).image("1"),i*100,false);std::array<Image,3> bands;for(unsigned i=0;i<3;++i)bands[i]=find_background(root,members[i]);return compose_level_background_picture(bands,backing,load_palette(Archive(join(root,"GL00_PAL.000")),"GAME.PAL"));}
std::vector<uint8_t> puzzle_background_rgb(const PuzzleBackground&background){if(background.width<=0||background.height<=0||background.indexed_pixels.size()!=size_t(background.width)*background.height)throw std::runtime_error("background RGB extent");std::vector<uint8_t> rgb(background.indexed_pixels.size()*3);for(size_t i=0;i<background.indexed_pixels.size();++i){const auto&c=background.palette[background.indexed_pixels[i]];rgb[i*3]=c[0];rgb[i*3+1]=c[1];rgb[i*3+2]=c[2];}return rgb;}
