#pragma once
#include <cstdint>
#include <string>
#include <vector>
struct AppOptions {std::string data_root,screenshot;bool explicit_data_root=false;int performance_trace_level=0;uint32_t seed=1;double tick_hz=0;int color_key=255,watch_record=-1;bool trace_actions=false,trace_accept=false,trace_state=false,trace_palette=false,freeze_palette=false,trace_dump=false,trace_loss=false,trace_audio=false,trace_music=false,trace_background=false,trace_performance=false,no_sound=false,no_music=false,dump_state=false;std::string ai_models_dir,ai_bridge_host="127.0.0.1",ai_python,ai_device="cpu";int ai_bridge_port=8752;bool ai_bridge_autostart=true;};
AppOptions parse_app_options(const std::vector<std::string>& arguments,uint32_t default_seed,double default_tick_hz);
// Default developer AI model root: <parent of the data root>/python/ai/models.
std::string default_ai_models_dir(const std::string& data_root);
// Directory containing the origamo_ai package for on-demand bridge startup.
std::string default_ai_package_dir(const std::string& data_root);
