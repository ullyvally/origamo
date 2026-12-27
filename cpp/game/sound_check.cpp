#include "sound_check.h"
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include "app_settings.h"
#include "audio_resources.h"
#include "windows_audio.h"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <thread>
#include <vector>

namespace {
using Clock=std::chrono::steady_clock;
std::atomic<bool> interrupted(false);
BOOL WINAPI console_handler(DWORD type){if(type==CTRL_C_EVENT||type==CTRL_BREAK_EVENT||type==CTRL_CLOSE_EVENT){interrupted=true;return TRUE;}return FALSE;}
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
bool file_exists(const std::string&path){std::ifstream f(path,std::ios::binary);return bool(f);}
std::string executable_path(){std::vector<char>path(32768);DWORD n=GetModuleFileNameA(nullptr,path.data(),DWORD(path.size()));if(!n||n>=path.size())throw std::runtime_error("cannot determine executable path");return std::string(path.data(),n);}
std::string data_root(){std::string exe=executable_path();size_t slash=exe.find_last_of("/\\");std::string dir=slash==std::string::npos?".":exe.substr(0,slash);const std::vector<std::string>candidates={join(dir,"gamedata"),"gamedata",".","original_files","../../original_files"};for(const auto&root:candidates)if(file_exists(join(root,"GL00_SND.000"))&&file_exists(join(root,"GL00_SAM.000")))return root;throw std::runtime_error("cannot find GL00_SND.000 and GL00_SAM.000 (expected gamedata beside origamo_tools.exe)");}
double elapsed_ms(Clock::time_point start){return std::chrono::duration<double,std::milli>(Clock::now()-start).count();}
struct Metric {
 std::vector<double> values;
 void add(double value){values.push_back(value);}
 double minimum()const{return values.empty()?0:*std::min_element(values.begin(),values.end());}
 double maximum()const{return values.empty()?0:*std::max_element(values.begin(),values.end());}
 double average()const{return values.empty()?0:std::accumulate(values.begin(),values.end(),0.0)/values.size();}
 double percentile(double p)const{if(values.empty())return 0;std::vector<double>sorted=values;std::sort(sorted.begin(),sorted.end());size_t i=size_t(std::ceil(p*sorted.size()));if(!i)i=1;return sorted[std::min(sorted.size()-1,i-1)];}
 size_t exceeding(double limit)const{return size_t(std::count_if(values.begin(),values.end(),[&](double v){return v>limit;}));}
};
struct ScenarioStats {std::string name;Metric stop,start,total;};
struct Worst {double ms=0;std::string scenario,sound,operation;size_t iteration=0;};
std::string sound_name(unsigned event){for(const auto&info:sound_event_table())if(info.id==event&&*info.member)return info.member;return "event-"+std::to_string(event);}
void sleep_ms(unsigned milliseconds){for(unsigned elapsed=0;elapsed<milliseconds&&!interrupted;elapsed+=25)std::this_thread::sleep_for(std::chrono::milliseconds(std::min(25u,milliseconds-elapsed)));if(interrupted)throw std::runtime_error("sound check interrupted");}
void print_metric(std::ostream&out,const char*name,const Metric&m){static const double limits[]={5,20,50,100,250};out<<name<<"-count="<<m.values.size()<<" min-ms="<<m.minimum()<<" average-ms="<<m.average()<<" median-ms="<<m.percentile(.5)<<" p95-ms="<<m.percentile(.95)<<" p99-ms="<<m.percentile(.99)<<" max-ms="<<m.maximum();for(double limit:limits)out<<" over-"<<unsigned(limit)<<"ms="<<m.exceeding(limit);out<<"\n";}
class SoundCheck {
public:
 SoundCheck(const std::string&log_path):log_(log_path,std::ios::out|std::ios::trunc){if(!log_)throw std::runtime_error("cannot create log file: "+log_path);std::cout.setf(std::ios::unitbuf);root_=data_root();SYSTEM_INFO system{};GetNativeSystemInfo(&system);char computer[MAX_COMPUTERNAME_LENGTH+1]={};DWORD computer_size=MAX_COMPUTERNAME_LENGTH+1;GetComputerNameA(computer,&computer_size);DWORD version=GetVersion();log_<<std::fixed<<std::setprecision(3);log_<<"Origamo Sound Check\nbackend=Windows PlaySoundA (winmm)\naudio-device=Windows default wave output\ntimer=std::chrono::steady_clock\ncomputer="<<computer<<"\nwindows-version="<<LOBYTE(LOWORD(version))<<"."<<HIBYTE(LOWORD(version))<<" build="<<(version<0x80000000?HIWORD(version):0)<<"\nprocessor-architecture="<<system.wProcessorArchitecture<<" processors="<<system.dwNumberOfProcessors<<"\ndata-root="<<root_<<"\nlog="<<log_path<<"\nslow-log-threshold-ms=5\nconsole-warning-threshold-ms=20\n\n";std::cout<<"Origamo Sound Check\nLog file: "<<log_path<<"\n\n";load(log_path);}
 int run(){test_start_=Clock::now();SetConsoleCtrlHandler(console_handler,TRUE);try{individual();repeated();stop_active();rapid();alternating();gameplay();stress();idle_restart();audio_->stop("sound-check-finish");summary();SetConsoleCtrlHandler(console_handler,FALSE);std::cout<<"\nSound check complete. Results written to "<<log_path_<<"\n";return 0;}catch(...){if(audio_)audio_->stop("sound-check-error");SetConsoleCtrlHandler(console_handler,FALSE);throw;}}
private:
 void load(const std::string&log_path){log_path_=log_path;std::cout<<"Loading original game sounds...\n";auto begin=Clock::now();for(const auto&info:sound_event_table())if(*info.member){auto start=Clock::now();PcmSample sample=load_original_snd(root_,info);events_.push_back(info.id);log_<<"sound event="<<info.id<<" member="<<info.member<<" archive="<<info.archive<<" meaning=\""<<info.meaning<<"\" raw-bytes="<<sample.raw_bytes<<" playback-bytes="<<sample.data.size()<<" load-ms="<<elapsed_ms(start)<<"\n";}double resource_ms=elapsed_ms(begin);AppSettings settings;settings.sound_enable=true;settings.sound_volume=9;settings.music_enable=false;last_valid_=false;begin=Clock::now();audio_.reset(new WindowsAudio(root_,settings,false,true,false,false,"",nullptr,[this](const WindowsAudioPlayTiming&t){last_=t;last_valid_=true;}));double init_ms=elapsed_ms(begin);log_<<"resource-probe-ms="<<resource_ms<<" backend-construction-ms="<<init_ms<<" loaded-sounds="<<events_.size()<<"\n\n";std::cout<<"Loaded "<<events_.size()<<" sounds successfully. Initialization: "<<std::fixed<<std::setprecision(2)<<init_ms<<" ms\n\n";}
 ScenarioStats& begin(const std::string&name,const std::string&config){scenarios_.push_back(ScenarioStats());ScenarioStats&s=scenarios_.back();s.name=name;std::cout<<"Performing task "<<scenarios_.size()<<" of 8: "<<name<<"...\n";log_<<"[scenario "<<name<<"]\nconfiguration="<<config<<"\n";return s;}
 void finish(ScenarioStats&s){double maximum=s.total.maximum();std::cout<<"Completed. Maximum latency: "<<std::fixed<<std::setprecision(2)<<maximum<<" ms\n\n";print_metric(log_,"stop",s.stop);print_metric(log_,"start",s.start);print_metric(log_,"total",s.total);log_<<"\n";}
 void progress(size_t done,size_t count,int&next){int percent=int(done*100/count);if(percent>=next){std::cout<<"Progress: "<<next<<"%\n";next+=25;}}
 void update_worst(double value,const std::string&scenario,size_t iteration,unsigned event,const char*operation){if(value>worst_.ms){worst_.ms=value;worst_.scenario=scenario;worst_.iteration=iteration;worst_.sound=sound_name(event);worst_.operation=operation;}}
 void slow(const std::string&scenario,size_t iteration,unsigned event,const char*operation,double stop,double start,double total){double peak=std::max(stop,std::max(start,total));if(peak<=5)return;log_<<"slow-operation scenario="<<scenario<<" iteration="<<iteration<<" sound="<<sound_name(event)<<" operation="<<operation<<" stop-ms="<<stop<<" play-ms="<<start<<" total-ms="<<total<<"\n";if(peak>20)std::cout<<"Warning: Slow operation detected: "<<std::fixed<<std::setprecision(2)<<peak<<" ms ("<<scenario<<", "<<operation<<", "<<sound_name(event)<<")\n";}
 void play(ScenarioStats&s,size_t iteration,unsigned event,const char*source){last_valid_=false;audio_->play(event,source);if(!last_valid_)throw std::runtime_error("audio backend did not report playback timing for "+sound_name(event));if(!last_.stop_ok||!last_.start_ok)throw std::runtime_error("PlaySoundA failed for "+sound_name(event));s.stop.add(last_.stop_ms);s.start.add(last_.start_ms);s.total.add(last_.total_ms);global_stop_.add(last_.stop_ms);global_start_.add(last_.start_ms);global_total_.add(last_.total_ms);update_worst(last_.stop_ms,s.name,iteration,event,"stop-before-play");update_worst(last_.start_ms,s.name,iteration,event,"play");update_worst(last_.total_ms,s.name,iteration,event,"stop-play-total");slow(s.name,iteration,event,last_.replacing?"switch":"play",last_.stop_ms,last_.start_ms,last_.total_ms);}
 void stop(ScenarioStats&s,size_t iteration,unsigned event){auto start=Clock::now();audio_->stop("sound-check-stop");double duration=elapsed_ms(start);s.stop.add(duration);s.total.add(duration);global_stop_.add(duration);global_total_.add(duration);update_worst(duration,s.name,iteration,event,"stop");slow(s.name,iteration,event,"stop",duration,0,duration);}
 void individual(){auto&s=begin("individual-playback","each loaded sound once; delay-ms=600");int next=25;for(size_t i=0;i<events_.size();++i){play(s,i,events_[i],"individual");sleep_ms(600);progress(i+1,events_.size(),next);}stop(s,events_.size(),events_.back());finish(s);}
 void repeated(){auto&s=begin("repeated-playback","event=8 PICKUP.SND; iterations=50; delay-ms=200");int next=25;for(size_t i=0;i<50;++i){play(s,i,8,"repeated");sleep_ms(200);progress(i+1,50,next);}finish(s);}
 void stop_active(){auto&s=begin("stop-active-playback","event=8 PICKUP.SND; iterations=30; play-ms=150; idle-ms=150");int next=25;for(size_t i=0;i<30;++i){play(s,i,8,"stop-active-start");sleep_ms(150);stop(s,i,8);sleep_ms(150);progress(i+1,30,next);}finish(s);}
 void rapid(){auto&s=begin("rapid-stop-play","event=4 DOOR.SND; iterations=150; delay-ms=40");int next=25;for(size_t i=0;i<150;++i){play(s,i,4,"rapid-stop-play");sleep_ms(40);progress(i+1,150,next);}finish(s);}
 void alternating(){auto&s=begin("alternating-sounds","events=8,4,7,0,1; iterations=60; delay-ms=180");const unsigned sequence[]={8,4,7,0,1};int next=25;for(size_t i=0;i<60;++i){play(s,i,sequence[i%5],"alternating");sleep_ms(180);progress(i+1,60,next);}finish(s);}
 void gameplay(){auto&s=begin("gameplay-sequences","pickup/placement/dump/requeue; sequences=40; operation-delay-ms=150");const unsigned sequence[]={8,0,8,1,8,4,7,6};int next=25;for(size_t i=0;i<40;++i){for(size_t q=0;q<4;++q){unsigned event=sequence[(i%2)*4+q];play(s,i*4+q,event,"gameplay");sleep_ms(150);}progress(i+1,40,next);}finish(s);}
 void stress(){auto&s=begin("aggressive-switching","events cycle through all loaded sounds; iterations=250; delay-ms=25");int next=25;for(size_t i=0;i<250;++i){play(s,i,events_[i%events_.size()],"stress");sleep_ms(25);progress(i+1,250,next);}finish(s);}
 void idle_restart(){auto&s=begin("idle-restart","event=8 PICKUP.SND; cycles=5; idle-ms=8000; settle-ms=500");int next=25;for(size_t i=0;i<5;++i){stop(s,i,8);sleep_ms(8000);play(s,i,8,"idle-restart");sleep_ms(500);progress(i+1,5,next);}finish(s);}
 void summary(){log_<<"[final-summary]\nactual-duration-ms="<<elapsed_ms(test_start_)<<"\n";print_metric(log_,"all-stop",global_stop_);print_metric(log_,"all-start",global_start_);print_metric(log_,"all-total",global_total_);log_<<"worst-ms="<<worst_.ms<<" worst-scenario="<<worst_.scenario<<" worst-sound="<<worst_.sound<<" worst-operation="<<worst_.operation<<" worst-iteration="<<worst_.iteration<<"\n";log_.flush();std::cout<<"Worst operation: "<<std::fixed<<std::setprecision(2)<<worst_.ms<<" ms ("<<worst_.scenario<<", "<<worst_.operation<<", "<<worst_.sound<<", iteration "<<worst_.iteration<<")\n";}
 std::ofstream log_;std::string root_,log_path_;std::vector<unsigned>events_;std::unique_ptr<WindowsAudio>audio_;WindowsAudioPlayTiming last_{0,"",0,0,0,false,false,false};bool last_valid_=false;std::vector<ScenarioStats>scenarios_;Metric global_stop_,global_start_,global_total_;Worst worst_;Clock::time_point test_start_{};
};
}
int run_sound_check(const std::string&output_log){SoundCheck check(output_log);return check.run();}
#else
#include <stdexcept>
int run_sound_check(const std::string&){throw std::runtime_error("sound_check requires the Windows PlaySoundA backend");}
#endif
