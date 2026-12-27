#pragma once
#include <array>
#include <cstdint>
#include <string>
#include <vector>
struct Image { int width=0,height=0,origin_x=0,origin_y=0; std::vector<uint8_t> pixels; };
class Archive { public: explicit Archive(const std::string& path); std::vector<uint8_t> load(const std::string& name,bool raw=false) const; private: std::vector<uint8_t> bytes_; };
class CepBundle { public: explicit CepBundle(std::vector<uint8_t> bytes); Image image(const std::string& key) const; private: std::vector<uint8_t> bytes_; };
std::vector<uint8_t> load_dcl_file(const std::string& path);
std::vector<uint8_t> encode_dcl_file(const std::vector<uint8_t>& bytes);
void save_dcl_file(const std::string& path,const std::vector<uint8_t>& bytes);
std::array<std::array<uint8_t,3>,256> load_palette(const Archive&,const std::string&);
std::vector<std::array<uint16_t,6>> load_itm(const Archive&,const std::string&);
int load_tune_score(const std::string& path,unsigned ordinal);
