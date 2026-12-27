#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmsystem.h>
#include "windows_audio.h"
#include <algorithm>
#include <cstring>
#include <iostream>
namespace {constexpr size_t kMusicFramesPerBuffer=4096;void put16(std::vector<uint8_t>&v,size_t p,unsigned x){v[p]=uint8_t(x);v[p+1]=uint8_t(x>>8);}void put32(std::vector<uint8_t>&v,size_t p,uint32_t x){for(int i=0;i<4;++i)v[p+i]=uint8_t(x>>(8*i));}
std::vector<uint8_t>wav(const PcmSample&s){std::vector<uint8_t>v(44+s.data.size());memcpy(v.data(),"RIFF",4);put32(v,4,uint32_t(v.size()-8));memcpy(v.data()+8,"WAVEfmt ",8);put32(v,16,16);put16(v,20,1);put16(v,22,s.channels);put32(v,24,s.rate);put32(v,28,s.rate*s.channels*s.bits/8);put16(v,32,s.channels*s.bits/8);put16(v,34,s.bits);memcpy(v.data()+36,"data",4);put32(v,40,uint32_t(s.data.size()));memcpy(v.data()+44,s.data.data(),s.data.size());return v;}}
WindowsAudio::WindowsAudio(const std::string&root,const AppSettings&settings,bool no_sound,bool no_music,bool ta,bool tm,const std::string&member,PerformanceTrace*performance,const WindowsAudioTimingSink&timing_sink):music_member_(),root_(root),force_no_sound_(no_sound),force_no_music_(no_music),trace_audio_(ta),trace_music_(tm),performance_(performance),timing_sink_(timing_sink){for(const auto&e:sound_event_table())if(*e.member){auto s=load_original_snd(root,e);for(int level=1;level<=9;++level){PcmSample adjusted=s;for(auto&sample:adjusted.data)sample=scale_u8_sample(sample,level);waves_[e.id][level-1]=wav(adjusted);}if(trace_audio_)std::cerr<<"audio-load event="<<e.id<<" member="<<e.member<<" format=PCM-U8/11000/mono raw-bytes="<<s.raw_bytes<<" playback-bytes="<<s.data.size()<<"\n";}sound_volume_=std::max(1,std::min(9,settings.sound_volume));music_volume_=std::max(1,std::min(9,settings.music_volume));sound_enabled_=settings.sound_enable&&!force_no_sound_;music_enabled_=settings.music_enable&&!force_no_music_;set_music(member);}
WindowsAudio::~WindowsAudio(){stop_music("shutdown");}
void WindowsAudio::set_music(const std::string&member){if(member==music_member_)return;stop_music("track-change");music_member_=member;music_sequence_=XmiSequence();sbfm_.reset();if(!member.empty())try{std::string source;music_sequence_=load_music_sequence(root_,member,&source);sbfm_.reset(new SbfmSynth(load_sbfm_resources(root_),trace_music_));if(trace_music_)std::cerr<<"music-selected member="<<music_member_<<" source=\""<<source<<"\" backend=sb-fm source-events="<<music_sequence_.source_events<<" scheduled-events="<<music_sequence_.events.size()<<" loop="<<(music_sequence_.loop?"yes":"no")<<"\n";}catch(const std::exception&e){if(trace_music_)std::cerr<<"music-error stage=parse-or-sbfm-load member="<<music_member_<<" backend=sb-fm message="<<e.what()<<"\n";}}
void WindowsAudio::start_music(){
  if(!music_enabled_||!sbfm_||music_sequence_.events.empty()||music_wave_)return;
  music_done_event_=CreateEventA(NULL,FALSE,FALSE,NULL);
  if(!music_done_event_){if(trace_music_)std::cerr<<"music-error stage=event-create member="<<music_member_<<" backend=sb-fm win32="<<GetLastError()<<"\n";return;}
  WAVEFORMATEX format={WAVE_FORMAT_PCM,2,SbfmSynth::sample_rate(),SbfmSynth::sample_rate()*4,4,16,0};
  MMRESULT result=waveOutOpen(&music_wave_,WAVE_MAPPER,&format,DWORD_PTR(music_done_event_),0,CALLBACK_EVENT);
  if(result!=MMSYSERR_NOERROR){char message[MAXERRORLENGTH]={};waveOutGetErrorTextA(result,message,sizeof(message));if(trace_music_)std::cerr<<"music-error stage=device-open member="<<music_member_<<" backend=sb-fm code="<<result<<" message="<<message<<"\n";music_wave_=0;CloseHandle(music_done_event_);music_done_event_=0;return;}
  result=waveOutPause(music_wave_);
  if(result!=MMSYSERR_NOERROR){if(trace_music_)std::cerr<<"music-error stage=device-pause member="<<music_member_<<" backend=sb-fm code="<<result<<"\n";waveOutClose(music_wave_);music_wave_=0;CloseHandle(music_done_event_);music_done_event_=0;return;}
  size_t prepared=0;
  for(size_t i=0;i<music_buffers_.size();++i){
    music_buffers_[i].resize(kMusicFramesPerBuffer*2);
    music_headers_[i].lpData=(LPSTR)music_buffers_[i].data();
    music_headers_[i].dwBufferLength=DWORD(music_buffers_[i].size()*sizeof(int16_t));
    result=waveOutPrepareHeader(music_wave_,&music_headers_[i],sizeof(WAVEHDR));
    if(result!=MMSYSERR_NOERROR){if(trace_music_)std::cerr<<"music-error stage=buffer-prepare member="<<music_member_<<" backend=sb-fm index="<<i<<" code="<<result<<"\n";for(size_t j=0;j<prepared;++j)waveOutUnprepareHeader(music_wave_,&music_headers_[j],sizeof(WAVEHDR));waveOutClose(music_wave_);music_wave_=0;CloseHandle(music_done_event_);music_done_event_=0;return;}
    ++prepared;
  }
  music_stop_=false;
  if(trace_music_)std::cerr<<"music-start member="<<music_member_<<" backend=sb-fm opl=opl2-compatible pcm-rate="<<SbfmSynth::sample_rate()<<" tick-rate=120 loop="<<(music_sequence_.loop?"yes":"no")<<" buffer-frames="<<kMusicFramesPerBuffer<<" buffers="<<music_buffers_.size()<<"\n";
  music_thread_=std::thread(&WindowsAudio::music_worker,this);
}
void WindowsAudio::music_worker(){
  size_t event=0,buffer=0,primed=0;uint32_t start_tick=0;uint64_t frame=0;
  const size_t frames_per_buffer=kMusicFramesPerBuffer;
  while(!music_stop_){
    WAVEHDR&header=music_headers_[buffer];
    while((header.dwFlags&WHDR_INQUEUE)&&!music_stop_){
      DWORD wait=WaitForSingleObject(music_done_event_,INFINITE);
      if(wait==WAIT_FAILED){if(trace_music_)std::cerr<<"music-error stage=buffer-wait member="<<music_member_<<" backend=sb-fm win32="<<GetLastError()<<"\n";return;}
    }
    if(music_stop_)return;
    size_t filled=0;
    while(filled<frames_per_buffer&&!music_stop_){
      uint64_t loop_frame=uint64_t(music_sequence_.loop_end_tick-start_tick)*SbfmSynth::sample_rate()/120;
      while(event<music_sequence_.events.size()){
        const auto&e=music_sequence_.events[event];
        if(e.tick<start_tick){++event;continue;}
        uint64_t event_frame=uint64_t(e.tick-start_tick)*SbfmSynth::sample_rate()/120;
        if(event_frame>frame)break;
        if(music_sequence_.loop&&e.tick>music_sequence_.loop_end_tick)break;
        sbfm_->send(e);++event;
      }
      uint64_t next=loop_frame;
      if(event<music_sequence_.events.size()&&music_sequence_.events[event].tick<=music_sequence_.loop_end_tick)next=std::min(next,uint64_t(music_sequence_.events[event].tick-start_tick)*SbfmSynth::sample_rate()/120);
      size_t count=size_t(std::min<uint64_t>(frames_per_buffer-filled,next-frame));
      if(count){int16_t*out=music_buffers_[buffer].data()+filled*2;sbfm_->render(out,count);int level=music_volume_.load();if(level!=9)for(size_t i=0;i<count*2;++i)out[i]=scale_s16_sample(out[i],level);filled+=count;frame+=count;continue;}
      if(frame>=loop_frame){
        if(!music_sequence_.loop)return;
        if(trace_music_)std::cerr<<"music-loop member="<<music_member_<<" backend=sb-fm restart-tick="<<music_sequence_.loop_start_tick<<"\n";
        start_tick=music_sequence_.loop_start_tick;frame=0;event=0;
        while(event<music_sequence_.events.size()&&music_sequence_.events[event].tick<start_tick)++event;
      }
    }
    if(music_stop_)return;
    MMRESULT result=waveOutWrite(music_wave_,&header,sizeof(WAVEHDR));
    if(result!=MMSYSERR_NOERROR){if(trace_music_)std::cerr<<"music-error stage=pcm-write member="<<music_member_<<" backend=sb-fm code="<<result<<"\n";return;}
    if(++primed==music_buffers_.size()){
      result=waveOutRestart(music_wave_);
      if(result!=MMSYSERR_NOERROR){if(trace_music_)std::cerr<<"music-error stage=device-restart member="<<music_member_<<" backend=sb-fm code="<<result<<"\n";return;}
      if(trace_music_)std::cerr<<"music-stream primed-buffers="<<music_buffers_.size()<<" frames-per-buffer="<<frames_per_buffer<<" queued-ms="<<(uint64_t(frames_per_buffer)*music_buffers_.size()*1000/SbfmSynth::sample_rate())<<"\n";
    }
    buffer=(buffer+1)%music_buffers_.size();
  }
}
void WindowsAudio::play(unsigned event,const char*source){if(event>=waves_.size()||waves_[event][sound_volume_-1].empty())return;const auto&e=sound_event_table()[event];bool replacing=playing_,measure=(performance_&&performance_->enabled())||bool(timing_sink_);PerformanceTrace::Clock::time_point total_start,phase;double stop_ms=0,start_ms=0;bool stop_ok=false,start_ok=false;if(measure)total_start=PerformanceTrace::Clock::now();if(sound_enabled_){if(measure)phase=PerformanceTrace::Clock::now();stop_ok=PlaySoundA(NULL,NULL,0)!=FALSE;if(measure)stop_ms=std::chrono::duration<double,std::milli>(PerformanceTrace::Clock::now()-phase).count();if(measure)phase=PerformanceTrace::Clock::now();start_ok=PlaySoundA((LPCSTR)waves_[event][sound_volume_-1].data(),NULL,SND_MEMORY|SND_ASYNC|SND_NODEFAULT)!=FALSE;if(measure)start_ms=std::chrono::duration<double,std::milli>(PerformanceTrace::Clock::now()-phase).count();playing_=true;}double total_ms=measure?std::chrono::duration<double,std::milli>(PerformanceTrace::Clock::now()-total_start).count():0;if(performance_&&performance_->enabled())performance_->record_audio_play(stop_ms,start_ms,total_ms);if(timing_sink_)timing_sink_({event,source,stop_ms,start_ms,total_ms,stop_ok,start_ok,replacing});if(trace_audio_)std::cerr<<"audio event="<<event<<" member="<<e.member<<" source="<<source<<" action="<<(sound_enabled_?(replacing?"stop-then-start":"start"):"suppressed")<<" format=PCM-U8/11000/mono volume="<<sound_volume_<<"\n";}
void WindowsAudio::stop_music(const std::string&reason){
  if(!music_wave_)return;
  music_stop_=true;
  if(music_done_event_)SetEvent(music_done_event_);
  if(music_thread_.joinable())music_thread_.join();
  waveOutReset(music_wave_);
  for(auto&header:music_headers_)waveOutUnprepareHeader(music_wave_,&header,sizeof(WAVEHDR));
  waveOutClose(music_wave_);music_wave_=0;
  if(music_done_event_){CloseHandle(music_done_event_);music_done_event_=0;}
  if(trace_music_)std::cerr<<"music-stop member="<<music_member_<<" backend=sb-fm reason="<<reason<<"\n";
}
void WindowsAudio::stop(const std::string&reason){stop_music(reason);PlaySoundA(NULL,NULL,0);playing_=false;}
void WindowsAudio::apply_settings(const AppSettings&s){bool was_music=music_enabled_;sound_volume_=std::max(1,std::min(9,s.sound_volume));music_volume_=std::max(1,std::min(9,s.music_volume));sound_enabled_=s.sound_enable&&!force_no_sound_;music_enabled_=s.music_enable&&!force_no_music_;if(!sound_enabled_&&playing_){PlaySoundA(NULL,NULL,0);playing_=false;}if(was_music&&!music_enabled_)stop_music("settings-disabled");else if(!was_music&&music_enabled_)start_music();}
