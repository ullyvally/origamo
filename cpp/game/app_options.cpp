#include "app_options.h"
#include <stdexcept>
std::string default_ai_models_dir(const std::string&data_root){
  std::string root=data_root;
  while(!root.empty()&&(root.back()=='/'||root.back()=='\\'))root.pop_back();
  std::size_t slash=root.find_last_of("/\\");
  std::string parent=slash==std::string::npos?std::string():root.substr(0,slash);
  return parent.empty()?std::string("python/ai/models"):parent+"/python/ai/models";
}
std::string default_ai_package_dir(const std::string&data_root){
  std::string models=default_ai_models_dir(data_root);
  std::size_t slash=models.find_last_of("/\\");
  return slash==std::string::npos?std::string("python/ai"):models.substr(0,slash);
}
AppOptions parse_app_options(const std::vector<std::string>&a,uint32_t seed,double hz){AppOptions o;o.seed=seed;o.tick_hz=hz;for(size_t i=0;i<a.size();++i){const std::string&s=a[i];auto value=[&]()->const std::string&{if(i+1>=a.size())throw std::runtime_error("missing option value");return a[++i];};if(s=="--seed")o.seed=std::stoul(value());else if(s=="--tick-hz")o.tick_hz=std::stod(value());else if(s=="--colorkey")o.color_key=std::stoi(value());else if(s=="--watch-record")o.watch_record=std::stoi(value());else if(s=="--screenshot")o.screenshot=value();else if(s=="--trace-actions")o.trace_actions=true;else if(s=="--trace-accept")o.trace_accept=true;else if(s=="--trace-state")o.trace_state=true;else if(s=="--trace-palette")o.trace_palette=true;else if(s=="--freeze-palette")o.freeze_palette=true;else if(s=="--trace-dump")o.trace_dump=true;else if(s=="--trace-loss")o.trace_loss=true;else if(s=="--trace-audio")o.trace_audio=true;else if(s=="--trace-music")o.trace_music=true;else if(s=="--trace-background")o.trace_background=true;else if(s=="--trace-performance"||s=="--trace-performance=1"){o.trace_performance=true;o.performance_trace_level=1;}else if(s=="--trace-performance=2"){o.trace_performance=true;o.performance_trace_level=2;}else if(s=="--trace-performance=0"){o.trace_performance=false;o.performance_trace_level=0;}else if(s=="--no-sound")o.no_sound=true;else if(s=="--no-music")o.no_music=true;else if(s=="--dump-state")o.dump_state=true;else if(s=="--ai-models")o.ai_models_dir=value();else if(s=="--ai-bridge")o.ai_bridge_port=std::stoi(value());else if(s=="--ai-host")o.ai_bridge_host=value();else if(s=="--ai-python")o.ai_python=value();else if(s=="--ai-device")o.ai_device=value();else if(s=="--ai-bridge-autostart")o.ai_bridge_autostart=true;else if(s=="--no-ai-bridge-autostart")o.ai_bridge_autostart=false;else if(!s.empty()&&s[0]!='-'){if(o.explicit_data_root)throw std::runtime_error("multiple DATA roots");o.data_root=s;o.explicit_data_root=true;}else throw std::runtime_error("invalid command line");}if(o.tick_hz<=0||o.tick_hz>1000||o.color_key<0||o.color_key>255||o.watch_record>=126||o.ai_bridge_port<1||o.ai_bridge_port>65535||(o.ai_device!="cpu"&&o.ai_device!="cuda"&&o.ai_device!="auto"))throw std::runtime_error("invalid command line values");return o;}
