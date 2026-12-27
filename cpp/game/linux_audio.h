#pragma once
#include "audio_backend.h"
#include "audio_resources.h"
#include "performance_trace.h"
#include "sbfm_music.h"
#include <SDL.h>
#include <array>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

class LinuxAudio : public AudioBackend {
public:
  LinuxAudio(const std::string& root,const AppSettings& settings,bool force_no_sound,bool force_no_music,bool trace_audio,bool trace_music,const std::string& music_member,PerformanceTrace* performance=nullptr);
  ~LinuxAudio();
  void play(unsigned event,const char* source) override;
  void set_music(const std::string& member) override;
  void start_music() override;
  void stop_music(const std::string& reason) override;
  void stop(const std::string& reason) override;
  void apply_settings(const AppSettings& settings) override;
private:
  static void callback(void*,Uint8*,int);
  void render(int16_t*,size_t);
  void reset_music_position();
  std::string root_,music_member_;
  std::array<std::vector<int16_t>,11> effects_;
  XmiSequence sequence_;
  std::unique_ptr<SbfmSynth> synth_;
  SDL_AudioDeviceID device_=0;
  std::mutex mutex_;
  size_t event_=0,effect_frame_=0;
  int active_effect_=-1;
  uint32_t start_tick_=0;
  uint64_t music_frame_=0;
  int sound_volume_=9,music_volume_=9;
  bool sound_enabled_=false,music_enabled_=false,music_playing_=false;
  bool force_no_sound_=false,force_no_music_=false,trace_audio_=false,trace_music_=false;
  PerformanceTrace* performance_=nullptr;
};
