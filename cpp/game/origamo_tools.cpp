#include "level_definition.h"
#include "png_writer.h"
#include "puzzle_background.h"
#include "puzzle_assets.h"
#include "resources.h"
#include "sound_check.h"
#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdio>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#ifdef _WIN32
#include <direct.h>
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <sys/stat.h>
#include <unistd.h>
#endif

namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
void make_one_directory(const std::string&path){if(path.empty()||(path.size()==2&&path[1]==':'))return;
#ifdef _WIN32
 int result=_mkdir(path.c_str());
#else
 int result=mkdir(path.c_str(),0777);
#endif
 if(result&&errno!=EEXIST)throw std::runtime_error("cannot create directory "+path);}
void make_directories(std::string path){for(char&c:path)if(c=='\\')c='/';for(size_t i=0;i<=path.size();++i)if(i==path.size()||path[i]=='/'){if(i&&!(i==2&&path[1]==':'))make_one_directory(path.substr(0,i));}}
std::string number(unsigned ordinal){std::ostringstream out;out<<std::setw(3)<<std::setfill('0')<<ordinal+1;return out.str();}
int extract_backgrounds(const std::string&root){std::string output=join(root,"enhance/backgrounds/source");make_directories(output);std::remove(join(output,"manifest.txt").c_str());for(unsigned ordinal=0;ordinal<113;++ordinal)std::remove(join(output,number(ordinal)+"-mask.png").c_str());for(unsigned ordinal=0;ordinal<113;++ordinal){LevelDefinition definition=resolve_level_definition(root,ordinal);PuzzleBackground background;try{background=load_puzzle_background(root,definition);}catch(const std::exception&e){throw std::runtime_error("ordinal "+std::to_string(ordinal)+" ("+number(ordinal)+"): "+e.what());}std::string path=join(output,number(ordinal)+".png");write_rgb_png(path,unsigned(background.width),unsigned(background.height),puzzle_background_rgb(background));std::ifstream file(path,std::ios::binary|std::ios::ate);if(!file)throw std::runtime_error("cannot inspect "+path);std::cout<<"Extracting "<<number(ordinal)<<": "<<definition.title<<" -> "<<background.origin_x<<","<<background.origin_y<<" "<<background.width<<"x"<<background.height<<" -> "<<file.tellg()<<" bytes\n";}std::cout<<"Extracted 113 puzzle background pictures.\n";return 0;}
bool file_exists(const std::string&path){std::ifstream file(path,std::ios::binary);return bool(file);}
std::string executable_path(){
#ifdef _WIN32
  std::vector<char>path(32768);DWORD size=GetModuleFileNameA(nullptr,path.data(),DWORD(path.size()));if(!size||size>=path.size())return {};return std::string(path.data(),size);
#else
  std::vector<char>path(4096);ssize_t size=readlink("/proc/self/exe",path.data(),path.size());if(size<=0||size_t(size)>=path.size())return {};return std::string(path.data(),size_t(size));
#endif
}
std::string tile_data_root(){std::vector<std::string>candidates;std::string exe=executable_path();size_t slash=exe.find_last_of("/\\");if(slash!=std::string::npos)candidates.push_back(join(exe.substr(0,slash),"gamedata"));candidates.insert(candidates.end(),{"gamedata",".","original_files","../../original_files"});for(const auto&root:candidates)if(file_exists(join(root,"GL00_CEP.009"))&&file_exists(join(root,"GL00_CEP.001"))&&file_exists(join(root,"GL00_PAL.000")))return root;throw std::runtime_error("cannot find GL00_CEP.009, GL00_CEP.001, and GL00_PAL.000 (expected gamedata beside origamo_tools.exe)");}
size_t row_width(const std::vector<Image>&row,int gap){size_t width=0;for(size_t i=0;i<row.size();++i)width+=size_t(row[i].width)+(i?size_t(gap):0);return width;}
int row_height(const std::vector<Image>&row){int height=0;for(const auto&image:row)height=std::max(height,image.height);return height;}
void draw_rgba(std::vector<uint8_t>&canvas,unsigned width,unsigned height,int x,int y,const Image&image,const std::array<std::array<uint8_t,3>,256>&palette){for(int sy=0;sy<image.height;++sy)for(int sx=0;sx<image.width;++sx){uint8_t index=image.pixels[size_t(sy)*image.width+sx];if(index==255)continue;int dx=x+sx,dy=y+sy;if(dx<0||dy<0||dx>=int(width)||dy>=int(height))throw std::runtime_error("tile sheet layout extent");size_t at=(size_t(dy)*width+unsigned(dx))*4;canvas[at]=palette[index][0];canvas[at+1]=palette[index][1];canvas[at+2]=palette[index][2];canvas[at+3]=255;}}
int extract_tiles(const std::string&output){constexpr int padding=8,gap=6,row_gap=12;std::cout<<"Origamo Tools: extract_tiles\nLoading resources...\n";std::string root=tile_data_root();PuzzleArt art=load_puzzle_art(root);std::array<std::array<uint8_t,3>,256>palette=load_palette(Archive(join(root,"GL00_PAL.000")),"GAME.PAL");
  std::cout<<"Extracting row 1: pieces...\n";std::vector<Image>piece_row(art.pieces.begin(),art.pieces.end());
  std::cout<<"Extracting row 2: outlines...\n";std::vector<Image>outline_row(art.outlines.begin(),art.outlines.end());
  std::cout<<"Extracting row 3: crystals...\n";std::vector<Image>crystal_row(art.crystals.begin(),art.crystals.end());const std::vector<std::vector<Image>>rows={piece_row,outline_row,crystal_row};size_t content_width=0;int content_height=0;for(size_t i=0;i<rows.size();++i){content_width=std::max(content_width,row_width(rows[i],gap));content_height+=row_height(rows[i])+(i?row_gap:0);}unsigned width=unsigned(content_width+padding*2),height=unsigned(content_height+padding*2);std::vector<uint8_t>rgba(size_t(width)*height*4,0);int y=padding;for(const auto&row:rows){int x=padding;for(const auto&image:row){draw_rgba(rgba,width,height,x,y,image,palette);x+=image.width+gap;}y+=row_height(row)+row_gap;}std::cout<<"Writing PNG: "<<output<<"\n";write_rgba_png(output,width,height,rgba);std::cout<<"Done. 28 pieces, 30 outlines, 5 crystals; "<<width<<"x"<<height<<" RGBA.\n";return 0;}
void usage(){std::cerr<<"Usage:\n  origamo_tools.exe extract_backgrounds <folder>\n  origamo_tools.exe extract_tiles <png_file>\n  origamo_tools.exe sound_check [output_log]\n";}
}
int main(int argc,char**argv){try{if(argc==3&&std::string(argv[1])=="extract_backgrounds")return extract_backgrounds(argv[2]);if(argc==3&&std::string(argv[1])=="extract_tiles")return extract_tiles(argv[2]);if((argc==2||argc==3)&&std::string(argv[1])=="sound_check")return run_sound_check(argc==3?argv[2]:"sound_check.log");usage();return 2;}catch(const std::exception&e){std::cerr<<"origamo_tools: "<<e.what()<<"\n";return 1;}}
