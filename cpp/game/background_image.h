#pragma once
#include <cstdint>
#include <string>
#include <vector>
struct BackgroundImageCrop { int x=0,y=0,width=0,height=0; };
struct BackgroundImage { int width=0,height=0;std::vector<uint8_t> rgba;BackgroundImageCrop crop; };
BackgroundImageCrop centered_background_crop(int source_width,int source_height,int target_width,int target_height);
BackgroundImage load_background_jpeg(const std::string& path,int target_width,int target_height);
