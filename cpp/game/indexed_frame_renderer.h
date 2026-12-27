#pragma once

#include "performance_trace.h"
#include "indexed_frame.h"


class IndexedFrameRenderer {
public:
  IndexedFrameRenderer();
  ~IndexedFrameRenderer();
  void present(const IndexedFrameView&,int client_width,int client_height,int scale,
               PerformanceFramePhases* phases=nullptr,
               const IndexedPaletteOverride* override_palette=nullptr);
  void release();
private:
  unsigned texture_=0;
  std::vector<uint8_t> rgba_;
};
