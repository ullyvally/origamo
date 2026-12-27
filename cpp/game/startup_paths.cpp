#include "startup_paths.h"
#include <fstream>
#include <stdexcept>

namespace {
std::string join(const std::string&a,const std::string&b,char separator){return a.empty()?b:a+(a.back()=='/'||a.back()=='\\'?"":std::string(1,separator))+b;}
}

std::string select_data_root(const std::string&exe,const std::string&explicit_root){if(!explicit_root.empty())return explicit_root;size_t slash=exe.find_last_of("/\\");if(slash==std::string::npos)throw std::runtime_error("executable path has no directory");char separator=exe[slash]=='\\'?'\\':'/';return join(exe.substr(0,slash),"gamedata",separator);}
void validate_data_root(const std::string&root){char separator=root.find('\\')!=std::string::npos?'\\':'/';for(const char*name:{"TUNE.DAT","GL00_CEP.000"}){std::string required=join(root,name,separator);std::ifstream file(required,std::ios::binary);if(!file)throw std::runtime_error("missing required game resource: "+required);}}
