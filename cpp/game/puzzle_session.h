#pragma once

#include "background_image.h"
#include "background_video.h"
#include "enhanced_puzzle_renderer.h"
#include "performance_trace.h"
#include "puzzle_game.h"

#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <random>
#include <string>
#include <vector>

struct PuzzleSessionOptions {
  std::string root;
  uint8_t color_key=255;
  bool trace=false;
  bool trace_accept=false;
  bool trace_state=false;
  int watch_record=-1;
  bool trace_palette=false;
  bool freeze_palette=false;
  bool trace_dump=false;
  bool trace_loss=false;
  bool trace_background=false;
  bool trace_performance=false;
  // Developer-only AI preview transport.  Empty ai_models_dir disables the
  // console's `list ai` scan but never affects ordinary play.
  std::string ai_models_dir;
  std::string ai_bridge_host="127.0.0.1";
  int ai_bridge_port=8752;
  // On-demand bridge startup.  ai_package_dir is the directory containing
  // origamo_ai (normally python/ai); ai_python overrides interpreter discovery.
  bool ai_bridge_autostart=true;
  std::string ai_package_dir;
  std::string ai_python;
  std::string ai_device="cpu";
};

class PuzzleSession {
public:
  using Callback=std::function<void()>;
  using DefinitionCallback=std::function<void(const LevelDefinition&)>;
  using TraceSink=std::function<void(const std::string&)>;

  PuzzleSession(const PuzzleSessionOptions& options,uint32_t background_seed,
                const SoundEventSink& sound_sink,const TraceSink& trace_sink=TraceSink());
  ~PuzzleSession();

  void launch(unsigned ordinal,const GameplayState& state,uint32_t gameplay_seed,
              const DefinitionCallback& before_construct=DefinitionCallback(),
              const Callback& after_construct=Callback());
  void clear();
  void advance_background(double dt);

  // Draws the enhanced layers into the current OpenGL context, but never swaps
  // platform buffers. Returns false when the ordinary 640x400 presenter should
  // be used.
  bool present_enhanced(int client_width,int client_height,int scale_id,
                        PerformanceFramePhases* phases=nullptr);

  PuzzleGame* game(){return game_.get();}
  const PuzzleGame* game()const{return game_.get();}
  PerformanceTrace* performance(){return performance_.get();}
  const PerformanceTrace* performance()const{return performance_.get();}
  bool enhanced()const{return renderer_&&(static_frame_||video_);}
  double take_background_advance_ms();

private:
  void reset_background();
  void trace(const std::string& line)const;
  TraceSink component_trace_sink();
  bool try_next_video(bool retry);

  PuzzleSessionOptions options_;
  SoundEventSink sound_sink_;
  TraceSink trace_sink_;
  std::unique_ptr<PuzzleGame> game_;
  std::unique_ptr<PerformanceTrace> performance_;
  std::mt19937 background_rng_;
  std::unique_ptr<BackgroundVideo> video_;
  std::unique_ptr<BackgroundVideoFrame> static_frame_;
  BackgroundImageCrop crop_;
  std::vector<std::string> remaining_videos_;
  std::unique_ptr<EnhancedPuzzleRenderer> renderer_;
  BackgroundRect rect_;
  double background_advance_ms_=0;
  mutable std::mutex trace_mutex_;
};
