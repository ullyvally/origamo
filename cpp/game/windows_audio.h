#pragma once
#include "audio_resources.h"
#include "app_settings.h"
#include "sbfm_music.h"
#include "performance_trace.h"
#include "audio_backend.h"
#include <mmsystem.h>
#include <array>
#include <atomic>
#include <functional>
#include <memory>
#include <string>
#include <thread>
#include <vector>
struct WindowsAudioPlayTiming {unsigned event;const char*source;double stop_ms,start_ms,total_ms;bool stop_ok,start_ok,replacing;WindowsAudioPlayTiming(unsigned e,const char*s,double stop,double start,double total,bool stopped,bool started,bool replaced):event(e),source(s),stop_ms(stop),start_ms(start),total_ms(total),stop_ok(stopped),start_ok(started),replacing(replaced){}};
using WindowsAudioTimingSink=std::function<void(const WindowsAudioPlayTiming&)>;
class WindowsAudio : public AudioBackend {
public:
  WindowsAudio(const std::string& root,const AppSettings& settings,bool force_no_sound,bool force_no_music,bool trace_audio,bool trace_music,const std::string& music_member="ORIGAM10.XMI",PerformanceTrace* performance=nullptr,const WindowsAudioTimingSink& timing_sink=WindowsAudioTimingSink());
  ~WindowsAudio();
  void play(unsigned event,const char* source) override;
  void start_music() override;
  void set_music(const std::string& member) override;
  void stop_music(const std::string& reason) override;
  void stop(const std::string& reason) override;
  void apply_settings(const AppSettings& settings) override;
  bool sound_enabled()const{return sound_enabled_;}
  bool music_enabled()const{return music_enabled_;}
  const std::string& music_member()const{return music_member_;}
private:
  void music_worker();
  std::array<std::array<std::vector<uint8_t>,9>,11> waves_;
  XmiSequence music_sequence_;
  std::string music_member_;
  std::string root_;
  std::unique_ptr<SbfmSynth> sbfm_;
  HWAVEOUT music_wave_=0;
  HANDLE music_done_event_=0;
  std::array<WAVEHDR,4> music_headers_{};
  std::array<std::vector<int16_t>,4> music_buffers_;
  std::thread music_thread_;
  std::atomic<bool> music_stop_{false};
  std::atomic<int> music_volume_{9};
  int sound_volume_=9;
  bool sound_enabled_=false,music_enabled_=false,force_no_sound_,force_no_music_,trace_audio_,trace_music_,playing_=false;
  PerformanceTrace*performance_=nullptr;
  WindowsAudioTimingSink timing_sink_;
};
