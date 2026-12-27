#pragma once
#include "audio_resources.h"
#include "third_party/nuked_opl3/opl3.h"
#include <array>
#include <cstdint>
#include <string>
#include <vector>

struct SbfmPatch {
  uint8_t bank=0,program=0;
  int8_t transposition=0;
  uint8_t op1_20=0,op1_40=0,op1_60=0,op1_80=0,op1_e0=0,c0=0;
  uint8_t op2_20=0,op2_40=0,op2_60=0,op2_80=0,op2_e0=0;
};
struct OplWrite { uint16_t reg=0; uint8_t value=0; };
struct SbfmResources {
  std::vector<SbfmPatch> patches;
  std::array<uint16_t,192> frequencies{};
  std::array<uint8_t,16> velocity_scale{};
};
SbfmResources load_sbfm_resources(const std::string& root);

class SbfmSynth {
public:
  static constexpr uint32_t sample_rate(){return 49716;}
  SbfmSynth(const SbfmResources&,bool trace);
  void send(const XmiEvent&);
  void render(int16_t* stereo,size_t frames);
  void reset();
  const std::vector<OplWrite>& writes()const{return writes_;}
private:
  struct Channel { const SbfmPatch*patch=nullptr; uint8_t program=0,volume=127,expression=127; };
  struct Voice { bool active=false; uint8_t channel=0,note=0,b0=0; };
  const SbfmPatch* find_patch(uint8_t bank,uint8_t program)const;
  void note_on(uint8_t channel,uint8_t note,uint8_t velocity);
  void note_off(uint8_t channel,uint8_t note);
  void write(uint16_t reg,uint8_t value);
  void program(uint8_t channel,uint8_t value);
  void update_voice(unsigned voice,const SbfmPatch&,uint8_t note,uint8_t velocity,bool key_on);
  SbfmResources resources_;
  opl3_chip opl_{};
  std::array<Channel,16> channels_{};
  std::array<Voice,9> voices_{};
  unsigned next_voice_=0;
  bool trace_=false;
  std::vector<OplWrite> writes_;
};
