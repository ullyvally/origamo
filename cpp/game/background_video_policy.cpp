#include "background_video_policy.h"
#include <algorithm>
#include <cctype>
#include <cmath>
#include <dirent.h>
#include <fstream>
#include <iomanip>
#include <sstream>

namespace {
std::string join(const std::string&root,const std::string&leaf){return root+(root.empty()||root.back()=='/'||root.back()=='\\'?"":"/")+leaf;}
std::string number_for(unsigned ordinal){if(ordinal>=113)return {};std::ostringstream out;out<<std::setw(3)<<std::setfill('0')<<ordinal+1;return out.str();}
std::string background_directory(const std::string&root){return join(root,"enhance/backgrounds");}
std::string background_path(const std::string&root,unsigned ordinal,const char*extension){std::string number=number_for(ordinal);return number.empty()?std::string():join(background_directory(root),number+extension);}
bool ends_with_ci(const std::string&name,const char*extension){size_t length=std::char_traits<char>::length(extension);if(name.size()<length)return false;for(size_t i=0;i<length;++i)if(std::tolower(static_cast<unsigned char>(name[name.size()-length+i]))!=std::tolower(static_cast<unsigned char>(extension[i])))return false;return true;}
std::vector<std::string> candidates(const std::string&root,unsigned ordinal,const char*extension){std::vector<std::string> result;std::string number=number_for(ordinal);if(number.empty())return result;std::string directory=background_directory(root);DIR*dir=opendir(directory.c_str());if(!dir)return result;while(dirent*entry=readdir(dir)){std::string name=entry->d_name;if(name=="."||name==".."||!ends_with_ci(name,extension))continue;size_t extension_length=std::char_traits<char>::length(extension),stem_length=name.size()-extension_length;bool base=stem_length==number.size()&&name.compare(0,number.size(),number)==0;bool variant=stem_length>number.size()+1&&name.compare(0,number.size(),number)==0&&name[number.size()]=='-';if(base||variant)result.push_back(join(directory,name));}closedir(dir);std::sort(result.begin(),result.end());return result;}
}
std::string background_jpeg_path(const std::string&root,unsigned ordinal){return background_path(root,ordinal,".jpg");}
std::string background_video_path(const std::string&root,unsigned ordinal){return background_path(root,ordinal,".mp4");}
std::vector<std::string> background_image_candidates(const std::string&root,unsigned ordinal){return candidates(root,ordinal,".jpg");}
std::vector<std::string> background_video_candidates(const std::string&root,unsigned ordinal){return candidates(root,ordinal,".mp4");}
std::string take_random_background_candidate(std::vector<std::string>&values,uint32_t random_value){if(values.empty())return {};std::sort(values.begin(),values.end());size_t index=random_value%values.size();std::string selected=values[index];values.erase(values.begin()+index);return selected;}
EnhancedBackgroundSource select_enhanced_background(bool jp,bool ju,bool vp,bool vu){if(jp&&ju)return EnhancedBackgroundSource::Jpeg;if(vp&&vu)return EnhancedBackgroundSource::Video;return EnhancedBackgroundSource::Legacy;}
bool background_video_file_exists(const std::string&path){if(path.empty())return false;std::ifstream file(path,std::ios::binary);return bool(file);}
bool background_video_aspect_accepted(int bw,int bh,int vw,int vh,double*difference){if(bw<=0||bh<=0||vw<=0||vh<=0){if(difference)*difference=1;return false;}const double expected=double(bw)/bh,actual=double(vw)/vh,relative=std::fabs(actual-expected)/expected;if(difference)*difference=relative;return relative<=0.01+1e-12;}
