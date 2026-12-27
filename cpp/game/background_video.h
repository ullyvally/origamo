#pragma once
#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <vector>

struct BackgroundVideoFrame {
  int width=0,height=0;
  double timestamp=0, duration=0;
  uint64_t serial=0;
  std::vector<uint8_t> rgba;
};

class BackgroundVideo {
public:
  using TraceSink=std::function<void(const std::string&)>;
  BackgroundVideo(const std::string& path,int expected_width,int expected_height,const TraceSink& trace=TraceSink(),size_t queue_capacity=4);
  ~BackgroundVideo();
  BackgroundVideo(const BackgroundVideo&)=delete;
  BackgroundVideo& operator=(const BackgroundVideo&)=delete;
  bool valid()const;
  bool failed()const;
  std::string error()const;
  int width()const;
  int height()const;
  double duration()const;
  void advance(double elapsed_seconds);
  std::shared_ptr<const BackgroundVideoFrame> current_frame()const;
  size_t queue_depth()const;
  uint64_t loop_count()const;
  void stop();
private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};
