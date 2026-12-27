#pragma once
#include "batch.h"
#include <chrono>
#include <fstream>
#include <string>

namespace origamo {
struct ToolOptions {
  unsigned instances=10000,threads=0,level=38;
  uint64_t episodes=100000,max_ticks=5000,seed=1,duration_seconds=600;
  Difficulty difficulty=Difficulty::Standard;
  std::string data_root="../../original_files",workload="noop",logfile;
};
ToolOptions parse_tool_options(int argc,char**argv,bool stress);
std::string tool_usage(bool stress);
std::string json_escape(const std::string&);
std::string utc_timestamp();
std::string operating_system();
std::string cpu_model();
uint64_t peak_resident_bytes();
const char*difficulty_name(Difficulty);
const char*status_name(EpisodeStatus);
class JsonLog {
public:
 explicit JsonLog(const std::string&path);
 void line(const std::string&json,bool flush=false);
 const std::string&path()const{return path_;}
private:
 std::string path_;std::ofstream stream_;
};
Action deterministic_action(uint64_t episode,uint64_t tick,unsigned instance,const std::string&workload);
}
