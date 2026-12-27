#include "audio_resources.h"
#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstring>
#include <fstream>
#include <stdexcept>
#include <utility>
namespace {std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}uint32_t be32(const uint8_t*p){return uint32_t(p[0])<<24|uint32_t(p[1])<<16|uint32_t(p[2])<<8|p[3];}uint16_t be16(const uint8_t*p){return uint16_t(uint16_t(p[0])<<8|p[1]);}
std::string lower(std::string s){std::transform(s.begin(),s.end(),s.begin(),[](unsigned char c){return char(std::tolower(c));});return s;}
std::string lower_extension(const std::string&path){size_t slash=path.find_last_of("/\\");std::string name=slash==std::string::npos?path:path.substr(slash+1);size_t dot=name.find_last_of('.');return dot==std::string::npos?std::string():lower(name.substr(dot));}
std::string resolve_data_path(const std::string&root,const std::string&value){if(value.empty())return value;if(value[0]=='/'||value[0]=='\\')return value;if(value.size()>2&&value[1]==':')return value;return join(root,value);}
std::vector<uint8_t> read_binary_file(const std::string&path){
  std::ifstream file(path,std::ios::binary);
  if(!file)throw std::runtime_error("cannot open music file "+path);
  file.seekg(0,std::ios::end);
  std::streamoff size=file.tellg();
  if(size<0)throw std::runtime_error("cannot size music file "+path);
  file.seekg(0,std::ios::beg);
  std::vector<uint8_t> out;
  out.resize(size_t(size));
  if(size&&!file.read(reinterpret_cast<char*>(out.data()),size))throw std::runtime_error("cannot read music file "+path);
  return out;
}
uint32_t vlq(const uint8_t*d,size_t n,size_t&p){
  uint32_t v=0;
  for(unsigned count=0;count<5;++count){
    if(p>=n)throw std::runtime_error("MIDI truncated VLQ");
    uint8_t b=d[p++];
    v=(v<<7)|(b&0x7f);
    if(!(b&0x80))return v;
  }
  throw std::runtime_error("MIDI oversized VLQ");
}
enum class MidiRawKind { Channel, Tempo, LoopStart, LoopEnd };
struct MidiRawEvent { uint32_t tick=0,order=0,tempo=0; MidiRawKind kind=MidiRawKind::Channel; uint8_t status=0,data1=0,data2=0; };
bool contains(const std::string&text,const char*needle){return text.find(needle)!=std::string::npos;}
void parse_midi_track(const uint8_t*d,size_t n,std::vector<MidiRawEvent>&out,uint32_t&order,uint32_t&track_end){
  size_t p=0;uint32_t tick=0;uint8_t running=0;std::vector<std::pair<uint8_t,uint8_t>> active;
  while(p<n){
    uint32_t delta=vlq(d,n,p);
    tick+=delta;
    if(p>=n)throw std::runtime_error("MIDI event status missing");
    uint8_t status=0;
    if(d[p]<0x80){
      if(!running)throw std::runtime_error("MIDI running status missing");
      status=running;
    }else{
      status=d[p++];
      if(status<0xf0)running=status;
      else if(status==0xf0||status==0xf7)running=0;
    }
    if(status==0xff){
      if(p>=n)throw std::runtime_error("MIDI meta type missing");
      uint8_t type=d[p++];
      uint32_t length=vlq(d,n,p);
      if(length>n-p)throw std::runtime_error("MIDI meta extent");
      const uint8_t*data=d+p;
      p+=length;
      if(type==0x2f){track_end=std::max(track_end,tick);break;}
      if(type==0x51&&length>=3){
        MidiRawEvent event;event.tick=tick;event.order=order++;event.kind=MidiRawKind::Tempo;
        event.tempo=uint32_t(data[0])<<16|uint32_t(data[1])<<8|data[2];
        out.push_back(event);
      }else if(type==0x01||type==0x06){
        std::string text=lower(std::string(reinterpret_cast<const char*>(data),length));
        MidiRawEvent event;event.tick=tick;event.order=order++;
        if(contains(text,"loopstart")||contains(text,"loop_start")||contains(text,"loop start")){
          event.kind=MidiRawKind::LoopStart;out.push_back(event);
        }else if(contains(text,"loopend")||contains(text,"loop_end")||contains(text,"loop end")){
          event.kind=MidiRawKind::LoopEnd;out.push_back(event);
        }
      }
      continue;
    }
    if(status==0xf0||status==0xf7){
      uint32_t length=vlq(d,n,p);
      if(length>n-p)throw std::runtime_error("MIDI sysex extent");
      p+=length;
      continue;
    }
    if(status>=0xf0)throw std::runtime_error("MIDI unsupported system event");
    if(status<0x80)throw std::runtime_error("MIDI unsupported status");
    uint8_t kind=status&0xf0;
    size_t count=(kind==0xc0||kind==0xd0)?1:2;
    if(count>n-p)throw std::runtime_error("MIDI channel event extent");
    uint8_t a=d[p++]&0x7f,b=count==2?d[p++]&0x7f:0;
    const bool note_on=kind==0x90&&b!=0;
    const bool note_off=kind==0x80||(kind==0x90&&b==0);
    MidiRawEvent event;event.tick=tick;event.order=order++;event.kind=MidiRawKind::Channel;
    event.status=note_off?uint8_t(0x80|(status&15)):status;event.data1=a;event.data2=b;
    out.push_back(event);
    if(note_on)active.push_back(std::make_pair(uint8_t(status&15),a));
    else if(note_off)for(auto it=active.begin();it!=active.end();++it)if(it->first==uint8_t(status&15)&&it->second==a){active.erase(it);break;}
  }
  track_end=std::max(track_end,tick);
  for(const auto&note:active){
    MidiRawEvent event;event.tick=tick;event.order=order++;event.kind=MidiRawKind::Channel;
    event.status=uint8_t(0x80|note.first);event.data1=note.second;out.push_back(event);
  }
}
void chunks(const uint8_t*p,size_t n,XmiInfo&o){size_t at=0;while(at+8<=n){const uint8_t*h=p+at;uint32_t z=be32(h+4);size_t total=8+z+(z&1);if(total>n-at)throw std::runtime_error("XMI IFF chunk extent");std::string id((const char*)h,4);if(id=="FORM"||id=="CAT "){if(z<4)throw std::runtime_error("XMI container type");if(id=="FORM")++o.forms;chunks(h+12,z-4,o);}else if(id=="EVNT")++o.event_chunks;at+=total;}if(at!=n)throw std::runtime_error("XMI IFF trailing bytes");}}
void find_evnt(const uint8_t*p,size_t n,const uint8_t*&data,size_t&size){size_t at=0;while(at+8<=n){const uint8_t*h=p+at;uint32_t z=be32(h+4);size_t total=8+z+(z&1);if(total>n-at)throw std::runtime_error("XMI IFF chunk extent");std::string id((const char*)h,4);if(id=="EVNT"){if(data)throw std::runtime_error("XMI multiple EVNT tracks unsupported");data=h+8;size=z;}else if(id=="FORM"||id=="CAT "){if(z<4)throw std::runtime_error("XMI container type");find_evnt(h+12,z-4,data,size);}at+=total;}if(at!=n)throw std::runtime_error("XMI IFF trailing bytes");}
struct OrderedEvent { XmiEvent event; size_t order; };
const std::vector<SoundEventInfo>& sound_event_table(){static const std::vector<SoundEventInfo> t={
 {0,"NO_PLUNK.SND","GL00_SND.000","placement attempt and rejection"},{1,"OKAY.SND","GL00_SND.000","accepted placement"},{2,"","","unused/silent table entry"},{3,"CRYSTAL.SND","GL00_SND.000","completed group"},{4,"DOOR.SND","GL00_SAM.000","successful DUMP entry"},{5,"SMGAP.SND","GL00_SAM.000","left click without selectable belt object"},{6,"CLICK3.SND","GL00_SAM.000","selector advance"},{7,"BOUNCE.SND","GL00_SAM.000","DUMP exit/requeue"},{8,"PICKUP.SND","GL00_SAM.000","belt-piece selection"},{9,"STRIKE.SND","GL00_SAM.000","loss path direct sample"},{10,"ALERT.SND","GL00_SAM.000","completion path direct sample"}};return t;}
size_t gameplay_snd_playback_bytes(unsigned event,size_t raw_bytes){return event<4?raw_bytes>>1:raw_bytes;}
PcmSample load_original_snd(const std::string&root,const SoundEventInfo&e){if(!*e.member)return {};Archive a(join(root,e.archive));PcmSample s;s.data=a.load(e.member,true);if(s.data.empty())throw std::runtime_error("empty SND member");s.raw_bytes=s.data.size();s.data.resize(gameplay_snd_playback_bytes(e.id,s.raw_bytes));return s;}
XmiInfo validate_xmi(const std::vector<uint8_t>&b){if(b.size()<12||std::string((const char*)b.data(),4)!="FORM")throw std::runtime_error("XMI root FORM");XmiInfo o;o.bytes=b.size();chunks(b.data(),b.size(),o);if(!o.event_chunks)throw std::runtime_error("XMI has no EVNT");return o;}
std::vector<uint8_t> load_original_xmi(const std::string&root,const std::string&member){Archive a(join(root,"GL00_XMI.000"));auto b=a.load(member);validate_xmi(b);return b;}
XmiSequence parse_xmi_sequence(const std::vector<uint8_t>&b){
  validate_xmi(b);const uint8_t*d=nullptr;size_t n=0;find_evnt(b.data(),b.size(),d,n);if(!d)throw std::runtime_error("XMI EVNT missing");
  XmiSequence out;std::vector<OrderedEvent> ordered;size_t p=0,order=0;uint32_t tick=0;bool loop_start=false;
  while(p<n){uint32_t delta=0;while(p<n&&d[p]<0x80)delta+=d[p++];if(p>=n)throw std::runtime_error("XMI event status missing");tick+=delta;uint8_t status=d[p++];
    if(status==0xff){if(p>=n)throw std::runtime_error("XMI meta type missing");uint8_t type=d[p++];uint32_t length=vlq(d,n,p);if(length>n-p)throw std::runtime_error("XMI meta extent");p+=length;++out.source_events;if(type==0x2f){out.end_tick=tick;break;}continue;}
    if(status==0xf0||status==0xf7){uint32_t length=vlq(d,n,p);if(length>n-p)throw std::runtime_error("XMI sysex extent");p+=length;++out.source_events;continue;}
    uint8_t kind=status&0xf0;if(status<0x80||kind==0xf0)throw std::runtime_error("XMI unsupported status");unsigned count=(kind==0xc0||kind==0xd0)?1:2;if(count>n-p)throw std::runtime_error("XMI channel event extent");uint8_t a=d[p++],c=count==2?d[p++]:0;++out.source_events;
    if(kind==0xb0&&a==116){out.loop_start_tick=tick;loop_start=true;continue;}if(kind==0xb0&&a==117){if(loop_start&&c==127){out.loop=true;out.loop_end_tick=tick;}continue;}
    OrderedEvent event;event.event.tick=tick;event.event.status=status;event.event.data1=a;event.event.data2=c;event.order=order++;ordered.push_back(event);
    if(kind==0x90&&c){uint32_t duration=vlq(d,n,p);OrderedEvent off;off.event.tick=tick+duration;off.event.status=uint8_t(0x80|(status&0x0f));off.event.data1=a;off.event.data2=0;off.order=order++;ordered.push_back(off);}
  }
  if(!out.end_tick)out.end_tick=tick;
  if(out.loop&&!out.loop_end_tick)throw std::runtime_error("XMI invalid loop");
  std::stable_sort(ordered.begin(),ordered.end(),[](const OrderedEvent&a,const OrderedEvent&b){return a.event.tick<b.event.tick||(a.event.tick==b.event.tick&&a.order<b.order);});
  for(const auto&e:ordered)out.events.push_back(e.event);
  return out;
}
XmiSequence parse_midi_sequence(const std::vector<uint8_t>&file){
  size_t base=0;static const uint8_t signature[]={'M','T','h','d'};
  if(file.size()<4||std::memcmp(file.data(),signature,4)!=0){auto found=std::search(file.begin(),file.end(),signature,signature+sizeof(signature));if(found==file.end())throw std::runtime_error("MIDI root MThd");base=size_t(found-file.begin());}
  if(base+14>file.size())throw std::runtime_error("MIDI truncated header");
  uint32_t header_size=be32(file.data()+base+4);
  if(header_size<6||base+8+header_size>file.size())throw std::runtime_error("MIDI header extent");
  uint16_t format=be16(file.data()+base+8),track_count=be16(file.data()+base+10),division=be16(file.data()+base+12);
  if(format>1)throw std::runtime_error("MIDI format "+std::to_string(format)+" unsupported");
  size_t at=base+8+header_size;uint32_t tracks=0,order=0,track_end=0;std::vector<MidiRawEvent> raw;
  while(at+8<=file.size()&&(!track_count||tracks<track_count)){
    std::string id(reinterpret_cast<const char*>(file.data()+at),4);
    uint32_t length=be32(file.data()+at+4);
    if(at+8+length>file.size()){
      if(id!="MTrk")throw std::runtime_error("MIDI chunk extent");
      // Some archives contain tracks with a slightly oversized declared length.
      length=uint32_t(file.size()-(at+8));
    }
    if(id=="MTrk"){parse_midi_track(file.data()+at+8,length,raw,order,track_end);++tracks;}
    at+=8+length;
  }
  if(!tracks)throw std::runtime_error("MIDI has no MTrk chunks");
  const bool smpte=(division&0x8000)!=0;const uint16_t ppq=uint16_t(division&0x7fff);double seconds_per_tick=0;
  if(smpte){
    int high=int((division>>8)&0xff);
    if(high>=128)high-=256;
    int fps=-high,frames=division&0xff;
    if(fps<=0||frames<=0)throw std::runtime_error("MIDI invalid SMPTE division");
    seconds_per_tick=1.0/(double(fps)*double(frames));
  }
  else if(!ppq)throw std::runtime_error("MIDI invalid division");
  std::stable_sort(raw.begin(),raw.end(),[](const MidiRawEvent&a,const MidiRawEvent&b){return a.tick<b.tick||(a.tick==b.tick&&a.order<b.order);});
  XmiSequence out;double seconds=0;uint32_t last_tick=0,tempo=500000,loop_start_tick=0,loop_end_tick=0;bool have_loop_start=false,have_loop_end=false;
  const auto advance=[&](uint32_t ticks){if(!ticks)return;seconds+=smpte?double(ticks)*seconds_per_tick:double(ticks)*double(tempo)/(1000000.0*double(ppq));last_tick+=ticks;};
  for(const auto&r:raw){advance(r.tick-last_tick);
    if(r.kind==MidiRawKind::Tempo){if(!smpte)tempo=r.tempo;}
    else if(r.kind==MidiRawKind::LoopStart){have_loop_start=true;loop_start_tick=uint32_t(std::llround(seconds*120.0));}
    else if(r.kind==MidiRawKind::LoopEnd){have_loop_end=true;loop_end_tick=uint32_t(std::llround(seconds*120.0));}
    else{XmiEvent e;e.tick=uint32_t(std::llround(seconds*120.0));e.status=r.status;e.data1=r.data1;e.data2=r.data2;out.events.push_back(e);++out.source_events;}
  }
  advance(track_end-last_tick);out.end_tick=uint32_t(std::llround(seconds*120.0));if(!out.end_tick&&!out.events.empty())out.end_tick=1;
  if(have_loop_start&&have_loop_end&&loop_end_tick>loop_start_tick){out.loop=true;out.loop_start_tick=loop_start_tick;out.loop_end_tick=loop_end_tick;}
  else{out.loop=true;out.loop_start_tick=0;out.loop_end_tick=out.end_tick;}
  return out;
}
std::string enhanced_music_selection(const std::string&path){return "enhanced:"+path;}
XmiSequence load_music_sequence(const std::string&root,const std::string&selection,std::string*resolved_source){
  static const std::string prefix="enhanced:";std::string source=selection;
  if(selection.compare(0,prefix.size(),prefix)==0){
    std::string path=resolve_data_path(root,selection.substr(prefix.size()));std::string ext=lower_extension(path);
    if(ext!=".mid"&&ext!=".midi")throw std::runtime_error("enhanced music requires .mid/.midi, got "+(ext.empty()?std::string("no extension"):ext));
    source=path;
    if(resolved_source)*resolved_source=source;
    return parse_midi_sequence(read_binary_file(path));
  }
  if(resolved_source)*resolved_source=source;
  return parse_xmi_sequence(load_original_xmi(root,source));
}
uint64_t xmi_ticks_to_milliseconds(uint32_t ticks){return uint64_t(ticks)*1000/120;}
const char* front_end_music_member(){return "ORIGAM11.XMI";}
