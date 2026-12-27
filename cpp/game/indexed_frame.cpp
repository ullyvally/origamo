#include "indexed_frame_renderer.h"
#include <stdexcept>
void indexed_frame_to_rgba(const IndexedFrameView& frame,std::vector<uint8_t>& rgba,
                           const IndexedPaletteOverride* alternate){
  if(!frame.pixels||!frame.palette||frame.pixels->size()!=640u*400u)
    throw std::runtime_error("invalid indexed 640x400 frame");
  rgba.resize(640u*400u*4u);
  for(size_t i=0;i<frame.pixels->size();++i){
    int x=int(i%640),y=int(i/640);const IndexedPalette* palette=frame.palette;
    if(alternate&&alternate->palette&&x>=alternate->x&&x<alternate->x+alternate->width&&
       y>=alternate->y&&y<alternate->y+alternate->height)palette=alternate->palette;
    const auto& color=(*palette)[(*frame.pixels)[i]];
    rgba[i*4]=color[0];rgba[i*4+1]=color[1];rgba[i*4+2]=color[2];rgba[i*4+3]=255;
  }
}
