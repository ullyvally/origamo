#pragma once
#include "resources.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
struct PcmSample { unsigned rate=11000; unsigned channels=1,bits=8; size_t raw_bytes=0; std::vector<uint8_t> data; };
struct SoundEventInfo { unsigned id; const char* member; const char* archive; const char* meaning; };
const std::vector<SoundEventInfo>& sound_event_table();
size_t gameplay_snd_playback_bytes(unsigned event,size_t raw_bytes);
PcmSample load_original_snd(const std::string& root,const SoundEventInfo&);
struct XmiInfo { size_t bytes=0,forms=0,event_chunks=0; };
XmiInfo validate_xmi(const std::vector<uint8_t>&);
std::vector<uint8_t> load_original_xmi(const std::string& root,const std::string& member);
struct XmiEvent { uint32_t tick=0; uint8_t status=0,data1=0,data2=0; };
struct XmiSequence { std::vector<XmiEvent> events; uint32_t end_tick=0,loop_start_tick=0,loop_end_tick=0; size_t source_events=0; bool loop=false; };
XmiSequence parse_xmi_sequence(const std::vector<uint8_t>&);
// Standard MIDI Files are converted to the same 120 Hz event timeline used by
// the XMIDI scheduler. Program changes keep their SMF program number so they
// select the original MIDPAK bank-0 patches; controllers, pitch bend, and bank
// selects remain unsupported.
XmiSequence parse_midi_sequence(const std::vector<uint8_t>&);
// AudioBackend::set_music() selections are either an original XMI member name
// or "enhanced:<data-root-relative path>". Enhanced selections support
// .mid/.midi; other extensions fail cleanly so optional content stays optional.
XmiSequence load_music_sequence(const std::string& root,const std::string& selection,
                                std::string* resolved_source=nullptr);
std::string enhanced_music_selection(const std::string& path);
uint64_t xmi_ticks_to_milliseconds(uint32_t ticks);
const char* front_end_music_member();
