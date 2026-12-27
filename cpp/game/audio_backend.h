#pragma once
#include "app_settings.h"
#include <string>
class AudioBackend {
public:
  virtual ~AudioBackend(){}
  virtual void play(unsigned event,const char* source)=0;
  virtual void set_music(const std::string& member)=0;
  virtual void start_music()=0;
  virtual void stop_music(const std::string& reason)=0;
  virtual void stop(const std::string& reason)=0;
  virtual void apply_settings(const AppSettings& settings)=0;
};
