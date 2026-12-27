#include "png_writer.h"
#include <png.h>
#include <cstdio>
#include <stdexcept>

namespace {
void write_png(const std::string&path,unsigned width,unsigned height,const std::vector<uint8_t>&pixels,int color_type,unsigned channels){if(!width||!height||pixels.size()!=size_t(width)*height*channels)throw std::runtime_error("PNG pixel extent");FILE*file=std::fopen(path.c_str(),"wb");if(!file)throw std::runtime_error("cannot write "+path);png_structp png=png_create_write_struct(PNG_LIBPNG_VER_STRING,nullptr,nullptr,nullptr);if(!png){std::fclose(file);throw std::runtime_error("cannot create PNG writer");}png_infop info=png_create_info_struct(png);if(!info){png_destroy_write_struct(&png,nullptr);std::fclose(file);throw std::runtime_error("cannot create PNG info");}if(setjmp(png_jmpbuf(png))){png_destroy_write_struct(&png,&info);std::fclose(file);throw std::runtime_error("libpng failed writing "+path);}png_init_io(png,file);png_set_IHDR(png,info,width,height,8,color_type,PNG_INTERLACE_NONE,PNG_COMPRESSION_TYPE_DEFAULT,PNG_FILTER_TYPE_DEFAULT);png_set_compression_level(png,9);png_write_info(png,info);for(unsigned y=0;y<height;++y)png_write_row(png,const_cast<png_bytep>(&pixels[size_t(y)*width*channels]));png_write_end(png,info);png_destroy_write_struct(&png,&info);if(std::fclose(file))throw std::runtime_error("cannot close "+path);}
}
void write_rgb_png(const std::string&path,unsigned width,unsigned height,const std::vector<uint8_t>&rgb){write_png(path,width,height,rgb,PNG_COLOR_TYPE_RGB,3);}
void write_rgba_png(const std::string&path,unsigned width,unsigned height,const std::vector<uint8_t>&rgba){write_png(path,width,height,rgba,PNG_COLOR_TYPE_RGBA,4);}
