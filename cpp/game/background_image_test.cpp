#include "background_image.h"
#include "background_video_policy.h"
#include <cassert>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <jpeglib.h>
#include <sys/stat.h>
#include <unistd.h>
namespace {void write_test_jpeg(const char*path){FILE*file=std::fopen(path,"wb");assert(file);jpeg_compress_struct encoder={};jpeg_error_mgr error={};encoder.err=jpeg_std_error(&error);jpeg_create_compress(&encoder);jpeg_stdio_dest(&encoder,file);encoder.image_width=8;encoder.image_height=4;encoder.input_components=3;encoder.in_color_space=JCS_RGB;jpeg_set_defaults(&encoder);jpeg_start_compress(&encoder,TRUE);unsigned char row[24]={};while(encoder.next_scanline<encoder.image_height){JSAMPROW rows[]={row};jpeg_write_scanlines(&encoder,rows,1);}jpeg_finish_compress(&encoder);jpeg_destroy_compress(&encoder);std::fclose(file);}}
int main(){
  assert(background_jpeg_path("C:/Game",0)=="C:/Game/enhance/backgrounds/001.jpg");
  assert(background_jpeg_path("C:/Game/",104)=="C:/Game/enhance/backgrounds/105.jpg");
  assert(background_jpeg_path("C:/Game",113).empty());
  assert(select_enhanced_background(true,true,true,true)==EnhancedBackgroundSource::Jpeg);
  assert(select_enhanced_background(false,false,true,true)==EnhancedBackgroundSource::Video);
  assert(select_enhanced_background(true,false,true,true)==EnhancedBackgroundSource::Video);
  assert(select_enhanced_background(false,false,false,false)==EnhancedBackgroundSource::Legacy);
  const std::string candidate_root="/tmp/origamo-background-candidates-"+std::to_string(unsigned(getpid())),candidate_dir=candidate_root+"/enhance/backgrounds";assert(mkdir(candidate_root.c_str(),0700)==0);assert(mkdir((candidate_root+"/enhance").c_str(),0700)==0);assert(mkdir(candidate_dir.c_str(),0700)==0);auto touch=[&](const char*name){std::ofstream(candidate_dir+"/"+name).put('x');};touch("105-02.jpg");touch("105.jpg");touch("105-01.JPG");touch("105x.jpg");touch("0105.jpg");touch("105.txt");touch("106-01.jpg");touch("105-02.mp4");touch("105.mp4");
  std::vector<std::string> jpg=background_image_candidates(candidate_root,104),mp4=background_video_candidates(candidate_root,104);assert(jpg.size()==3&&mp4.size()==2);assert(jpg[0].find("105-01.JPG")!=std::string::npos&&jpg[1].find("105-02.jpg")!=std::string::npos&&jpg[2].find("105.jpg")!=std::string::npos);assert(select_enhanced_background(!jpg.empty(),true,!mp4.empty(),true)==EnhancedBackgroundSource::Jpeg);
  for(uint32_t n=0;n<3;++n){std::vector<std::string> choices=jpg;std::string selected=take_random_background_candidate(choices,n);assert(selected==jpg[n]&&choices.size()==2);}std::vector<std::string> no_jpg;assert(select_enhanced_background(false,false,!mp4.empty(),true)==EnhancedBackgroundSource::Video);assert(take_random_background_candidate(no_jpg,7).empty());
  std::vector<std::string> retry=jpg;unsigned attempts=0;bool usable=false;while(!retry.empty()&&!usable){std::string selected=take_random_background_candidate(retry,0);++attempts;usable=selected.find("105.jpg")!=std::string::npos;}assert(usable&&attempts==3);assert(select_enhanced_background(true,usable,true,true)==EnhancedBackgroundSource::Jpeg);assert(select_enhanced_background(true,false,true,true)==EnhancedBackgroundSource::Video);assert(select_enhanced_background(true,false,true,false)==EnhancedBackgroundSource::Legacy);
  uint32_t gameplay_rng=0x12345678,background_rng=0xa5a5a5a5;std::vector<std::string> choices=jpg;(void)take_random_background_candidate(choices,background_rng);assert(gameplay_rng==0x12345678);
  std::remove((candidate_dir+"/105-01.JPG").c_str());std::remove((candidate_dir+"/105-02.jpg").c_str());jpg=background_image_candidates(candidate_root,104);assert(jpg.size()==1&&jpg.front().find("105.jpg")!=std::string::npos);assert(background_image_candidates(candidate_root,103).empty()&&background_video_candidates(candidate_root,103).empty());
  for(const char*name:{"105-02.jpg","105.jpg","105-01.JPG","105x.jpg","0105.jpg","105.txt","106-01.jpg","105-02.mp4","105.mp4"})std::remove((candidate_dir+"/"+name).c_str());
  rmdir(candidate_dir.c_str());rmdir((candidate_root+"/enhance").c_str());rmdir(candidate_root.c_str());
  BackgroundImageCrop wide=centered_background_crop(1376,768,448,287);
  assert(wide.y==0&&wide.height==768&&wide.width==1198&&wide.x==(1376-1198)/2);
  BackgroundImageCrop tall=centered_background_crop(800,1000,448,287);
  assert(tall.x==0&&tall.width==800&&tall.height==512&&tall.y==244);
  BackgroundImageCrop exact=centered_background_crop(896,574,448,287);
  assert(exact.x==0&&exact.y==0&&exact.width==896&&exact.height==574);
  for(BackgroundImageCrop crop:{wide,tall,exact}){assert(crop.width>0&&crop.height>0);double actual=double(crop.width)/crop.height,target=448.0/287.0;assert(std::fabs(actual-target)/target<0.002);}
  bool invalid=false;try{centered_background_crop(0,100,448,287);}catch(...){invalid=true;}assert(invalid);
  const char*jpeg_path="/tmp/origamo-background-image-test.jpg";write_test_jpeg(jpeg_path);BackgroundImage image=load_background_jpeg(jpeg_path,4,3);assert(image.width==8&&image.height==4&&image.rgba.size()==8u*4*4&&image.crop.x==1&&image.crop.y==0&&image.crop.width==5&&image.crop.height==4);std::remove(jpeg_path);
  std::cout<<"background image policy/crop tests passed\n";
}
