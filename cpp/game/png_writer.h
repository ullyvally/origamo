#pragma once
#include <cstdint>
#include <string>
#include <vector>
void write_rgb_png(const std::string& path,unsigned width,unsigned height,const std::vector<uint8_t>& rgb);
void write_rgba_png(const std::string& path,unsigned width,unsigned height,const std::vector<uint8_t>& rgba);
