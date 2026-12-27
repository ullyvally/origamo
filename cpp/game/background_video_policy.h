#pragma once
#include <cstdint>
#include <string>
#include <vector>

enum class EnhancedBackgroundSource { Legacy,Jpeg,Video };
std::string background_jpeg_path(const std::string& root,unsigned ordinal);
std::string background_video_path(const std::string& root,unsigned ordinal);
std::vector<std::string> background_image_candidates(const std::string& root,unsigned ordinal);
std::vector<std::string> background_video_candidates(const std::string& root,unsigned ordinal);
std::string take_random_background_candidate(std::vector<std::string>& candidates,uint32_t random_value);
EnhancedBackgroundSource select_enhanced_background(bool jpeg_present,bool jpeg_usable,bool video_present,bool video_usable);
bool background_video_file_exists(const std::string& path);
bool background_video_aspect_accepted(int background_width,int background_height,int video_width,int video_height,double* relative_difference=nullptr);
