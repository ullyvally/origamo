#pragma once
#include "background_video.h"
#include "background_image.h"
#include "puzzle_game.h"
#include "performance_trace.h"
#include <array>
#include <cstdint>
#include <functional>
#include <vector>

class EnhancedPuzzleRenderer {
public:
  using TraceSink=std::function<void(const std::string&)>;
  explicit EnhancedPuzzleRenderer(const TraceSink& trace=TraceSink());
  ~EnhancedPuzzleRenderer();
  bool accepts_video_size(int width,int height);
  bool present(const EnhancedPuzzleLayers& layers,const std::array<std::array<uint8_t,3>,256>& palette,const BackgroundVideoFrame& frame,int client_width,int client_height,int scale_id,PerformanceFramePhases* timing=nullptr,const BackgroundImageCrop* source_crop=nullptr);
  void release();
private:
  TraceSink trace_;
  unsigned base_texture_=0,video_texture_=0,foreground_texture_=0;
  int video_width_=0,video_height_=0,max_texture_size_=0;
  uint64_t uploaded_serial_=0;
  std::vector<uint8_t> base_rgba_,foreground_rgba_;
};
