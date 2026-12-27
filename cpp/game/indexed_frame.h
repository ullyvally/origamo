#pragma once
#include <array>
#include <cstdint>
#include <vector>
using IndexedPalette=std::array<std::array<uint8_t,3>,256>;
struct IndexedFrameView { IndexedFrameView(const std::vector<uint8_t>*p=nullptr,const IndexedPalette*c=nullptr):pixels(p),palette(c){}const std::vector<uint8_t>*pixels;const IndexedPalette*palette; };
struct IndexedPaletteOverride { IndexedPaletteOverride(int px=0,int py=0,int w=0,int h=0,const IndexedPalette*p=nullptr):x(px),y(py),width(w),height(h),palette(p){}int x,y,width,height;const IndexedPalette*palette; };
void indexed_frame_to_rgba(const IndexedFrameView&,std::vector<uint8_t>&,const IndexedPaletteOverride* =nullptr);
