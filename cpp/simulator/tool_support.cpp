#include "tool_support.h"
#include <cstdlib>
#include <ctime>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <thread>
#if defined(__linux__)
#include <sys/resource.h>
#include <sys/utsname.h>
#include <fstream>
#elif defined(_WIN32)
#include <windows.h>
#endif

namespace origamo {
namespace {
uint64_t number(const char*text,const char*name){char*end=nullptr;unsigned long long n=std::strtoull(text,&end,10);if(!text[0]||!end||*end)throw std::invalid_argument(std::string("invalid ")+name+": "+text);return n;}
Difficulty parse_difficulty(const std::string&s){if(s=="easy")return Difficulty::Easy;if(s=="standard")return Difficulty::Standard;if(s=="expert")return Difficulty::Expert;throw std::invalid_argument("invalid difficulty: "+s);}
}
std::string tool_usage(bool stress){return stress?"origamo_sim_stress [--data ROOT] [--instances N] [--threads N] [--duration SEC] [--max-ticks N] [--level N] [--difficulty easy|standard|expert] [--seed N] [--workload noop|action] [--logfile PATH] [logfile]":"origamo_sim_benchmark [--data ROOT] [--instances N] [--threads N] [--episodes N] [--max-ticks N] [--level N] [--difficulty easy|standard|expert] [--seed N] [--workload noop|action] [--logfile PATH] [logfile]";}
ToolOptions parse_tool_options(int argc,char**argv,bool stress){ToolOptions o;o.logfile=stress?"stress.log":"benchmark.log";for(int i=1;i<argc;++i){std::string a=argv[i];auto value=[&](){if(i+1>=argc)throw std::invalid_argument("missing value for "+a);return std::string(argv[++i]);};if(a=="--data")o.data_root=value();else if(a=="--instances")o.instances=unsigned(number(value().c_str(),"instances"));else if(a=="--threads")o.threads=unsigned(number(value().c_str(),"threads"));else if(a=="--episodes")o.episodes=number(value().c_str(),"episodes");else if(a=="--duration")o.duration_seconds=number(value().c_str(),"duration");else if(a=="--max-ticks")o.max_ticks=number(value().c_str(),"max-ticks");else if(a=="--level")o.level=unsigned(number(value().c_str(),"level"));else if(a=="--seed")o.seed=number(value().c_str(),"seed");else if(a=="--difficulty")o.difficulty=parse_difficulty(value());else if(a=="--workload")o.workload=value();else if(a=="--logfile")o.logfile=value();else if(!a.empty()&&a[0]!='-')o.logfile=a;else throw std::invalid_argument("unknown option: "+a);}if(!o.instances)throw std::invalid_argument("instances must be positive");if(!o.max_ticks)throw std::invalid_argument("max-ticks must be positive");if(o.level>=113)throw std::invalid_argument("level must be 0..112");if(o.workload!="noop"&&o.workload!="action")throw std::invalid_argument("workload must be noop or action");if(stress&&!o.duration_seconds)throw std::invalid_argument("duration must be positive");if(!stress&&!o.episodes)throw std::invalid_argument("episodes must be positive");return o;}
std::string json_escape(const std::string&s){std::ostringstream out;for(unsigned char c:s){switch(c){case '"':out<<"\\\"";break;case '\\':out<<"\\\\";break;case '\n':out<<"\\n";break;case '\r':out<<"\\r";break;case '\t':out<<"\\t";break;default:if(c<0x20)out<<"\\u"<<std::hex<<std::setw(4)<<std::setfill('0')<<unsigned(c)<<std::dec;else out<<char(c);}}return out.str();}
std::string utc_timestamp(){std::time_t now=std::time(nullptr);std::tm tm{};
#if defined(_WIN32)
 gmtime_s(&tm,&now);
#else
 gmtime_r(&now,&tm);
#endif
 char text[32];std::strftime(text,sizeof(text),"%Y-%m-%dT%H:%M:%SZ",&tm);return text;}
std::string operating_system(){
#if defined(_WIN32)
 return "Windows";
#elif defined(__linux__)
 struct utsname u;if(uname(&u)==0)return std::string(u.sysname)+" "+u.release+" "+u.machine;return "Linux";
#else
 return "unavailable";
#endif
}
std::string cpu_model(){
#if defined(__linux__)
 std::ifstream f("/proc/cpuinfo");std::string line;while(std::getline(f,line))if(line.find("model name")!=std::string::npos){size_t p=line.find(':');return p==std::string::npos?line:line.substr(p+2);}return "unavailable";
#elif defined(_WIN32)
 const char*cpu=std::getenv("PROCESSOR_IDENTIFIER");return cpu?cpu:"unavailable";
#else
 return "unavailable";
#endif
}
uint64_t peak_resident_bytes(){
#if defined(__linux__)
 struct rusage usage;if(getrusage(RUSAGE_SELF,&usage)==0)return uint64_t(usage.ru_maxrss)*1024;return 0;
#else
 return 0;
#endif
}
const char*difficulty_name(Difficulty d){return d==Difficulty::Easy?"easy":d==Difficulty::Expert?"expert":"standard";}
const char*status_name(EpisodeStatus s){return s==EpisodeStatus::Completed?"completed":s==EpisodeStatus::Failed?"failed":s==EpisodeStatus::Truncated?"truncated":"in_progress";}
JsonLog::JsonLog(const std::string&path):path_(path),stream_(path,std::ios::out|std::ios::trunc){if(!stream_)throw std::runtime_error("cannot open log file: "+path);}
void JsonLog::line(const std::string&json,bool flush){stream_<<json<<'\n';if(!stream_)throw std::runtime_error("cannot write log file: "+path_);if(flush)stream_.flush();}
Action deterministic_action(uint64_t episode,uint64_t tick,unsigned instance,const std::string&workload){if(workload=="noop")return Action::noop();uint64_t n=episode*17+instance*31,phase=tick%64;if(phase==0)return Action::left(20+int((n*37)%600),344);if(phase==1)return Action::right();if(phase==2)return Action::left(48+int((n*29)%400),48+int((n*43)%230));if(phase==3&&((episode+instance)&3)==0)return Action::left(500,200);return Action::noop();}
}
