#include "background_video.h"
#include <cassert>
#include <chrono>
#include <fstream>
#include <iostream>
#include <string>
#include <thread>

int main(int argc,char**argv){
  if(argc!=2){std::cerr<<"usage: background_video_test VIDEO\n";return 2;}
  std::vector<std::string> trace;
  BackgroundVideo video(argv[1],448,287,[&](const std::string&line){trace.push_back(line);});
  assert(video.valid()&&video.width()==896&&video.height()==574);
  bool saw_frame=false;for(int i=0;i<250&&video.loop_count()<1;++i){video.advance(.02);auto frame=video.current_frame();if(frame){saw_frame=true;assert(frame->width==896&&frame->height==574&&frame->rgba.size()==size_t(896)*574*4);}std::this_thread::sleep_for(std::chrono::milliseconds(20));}
  assert(saw_frame&&video.loop_count()>=1);video.stop();
  BackgroundVideo wrong_aspect(argv[1],640,360,[&](const std::string&line){trace.push_back(line);});assert(!wrong_aspect.valid());
  std::ofstream bad(std::string(argv[1])+".bad",std::ios::binary);bad<<"not an mp4";bad.close();BackgroundVideo invalid(std::string(argv[1])+".bad",448,287,[&](const std::string&line){trace.push_back(line);});assert(!invalid.valid());std::remove((std::string(argv[1])+".bad").c_str());
  size_t silent_count=0;BackgroundVideo silent(argv[1],448,287,[&](const std::string&){++silent_count;});silent.stop();assert(silent_count>0);BackgroundVideo truly_silent(argv[1],448,287);truly_silent.stop();
  bool open=false,aspect=false,decoded=false,presented=false,loop=false,shutdown=false,fallback=false;for(const auto&line:trace){open|=line.find("open ffmpeg=")!=std::string::npos;aspect|=line.find("aspect expected=")!=std::string::npos;decoded|=line.find("decoded serial=")!=std::string::npos;presented|=line.find("presented serial=")!=std::string::npos;loop|=line.find("eos=1")!=std::string::npos;shutdown|=line.find("thread joined")!=std::string::npos;fallback|=line.find("renderer=legacy")!=std::string::npos;}assert(open&&aspect&&decoded&&presented&&loop&&shutdown&&fallback);std::cout<<"background video test passed native=896x574 loops="<<video.loop_count()<<"\n";
}
