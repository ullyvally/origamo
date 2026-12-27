#include "puzzle_session.h"

#include "background_video_policy.h"
#include "level_definition.h"
#include "puzzle_background.h"

#include <algorithm>
#include <cctype>
#include <chrono>
#include <iomanip>
#include <sstream>
#include <stdexcept>

namespace {
std::string join_path(const std::string& a, const std::string& b) {
  return a + (a.empty() || a.back() == '/' || a.back() == '\\' ? "" : "/") + b;
}
std::string resolve_data_path(const std::string& root, const std::string& value) {
  if (value.empty()) return value;
  if (value[0] == '/' || value[0] == '\\') return value;
  if (value.size() > 2 && value[1] == ':') return value;
  return join_path(root, value);
}
std::string lower_extension(const std::string& path) {
  size_t slash = path.find_last_of("/\\");
  std::string name = slash == std::string::npos ? path : path.substr(slash + 1);
  size_t dot = name.find_last_of('.');
  if (dot == std::string::npos) return std::string();
  std::string ext = name.substr(dot);
  std::transform(ext.begin(), ext.end(), ext.begin(),
                 [](unsigned char c) { return char(std::tolower(c)); });
  return ext;
}
}  // namespace

PuzzleSession::PuzzleSession(const PuzzleSessionOptions& options,uint32_t background_seed,
                             const SoundEventSink& sound_sink,const TraceSink& trace_sink)
  :options_(options),sound_sink_(sound_sink),trace_sink_(trace_sink),
   performance_(new PerformanceTrace(options.trace_performance)),background_rng_(background_seed){}

PuzzleSession::~PuzzleSession()=default;

void PuzzleSession::trace(const std::string& line)const {
  if(options_.trace_background&&trace_sink_){
    std::lock_guard<std::mutex> lock(trace_mutex_);
    trace_sink_(line);
  }
}

PuzzleSession::TraceSink PuzzleSession::component_trace_sink(){
  return [this](const std::string& line){trace(line);};
}

void PuzzleSession::reset_background(){
  renderer_.reset();
  video_.reset();
  static_frame_.reset();
  remaining_videos_.clear();
  crop_=BackgroundImageCrop();
  rect_=BackgroundRect();
  background_advance_ms_=0;
}

void PuzzleSession::launch(unsigned ordinal,const GameplayState& state,uint32_t gameplay_seed,
                           const DefinitionCallback& before_construct,const Callback& after_construct){
  performance_->reset();
  reset_background();
  LevelDefinition definition=resolve_level_definition(options_.root,ordinal,state.difficulty);
  if(before_construct)before_construct(definition);
  game_.reset(new PuzzleGame(options_.root,definition,state,gameplay_seed,options_.color_key,
    options_.trace,options_.trace_accept,options_.trace_state,options_.watch_record,
    options_.trace_palette,options_.freeze_palette,options_.trace_dump,options_.trace_loss,
    sound_sink_,performance_.get()));
  if(after_construct)after_construct();

  std::vector<std::string> jpg_candidates;
  remaining_videos_.clear();
  if(definition.enhanced_background&&!definition.enhanced_background_path.empty()){
    // A custom level can name one exact enhanced background.  The editor writes
    // paths relative to the data root; accept absolute paths too.
    std::string path=resolve_data_path(options_.root,definition.enhanced_background_path);
    std::string ext=lower_extension(path);
    if(ext==".jpg"||ext==".jpeg")jpg_candidates.push_back(path);
    else if(ext==".mp4")remaining_videos_.push_back(path);
    else if(options_.trace_background)
      trace("background-enhancement custom-path unsupported type=\""+path+"\"");
  }else{
    jpg_candidates=background_image_candidates(options_.root,ordinal);
    remaining_videos_=background_video_candidates(options_.root,ordinal);
  }
  const size_t jpg_count=jpg_candidates.size(),video_count=remaining_videos_.size();
  std::ostringstream number;
  number<<std::setw(3)<<std::setfill('0')<<ordinal+1;
  if(options_.trace_background){
    std::ostringstream out;
    out<<"background-enhancement ordinal="<<ordinal<<" number="<<number.str()
       <<" title=\""<<definition.title<<"\" jpg-candidates="<<jpg_count
       <<" mp4-candidates="<<video_count;
    trace(out.str());
    for(const auto& path:jpg_candidates)trace("background-enhancement candidate type=jpg file=\""+path+"\"");
    for(const auto& path:remaining_videos_)trace("background-enhancement candidate type=mp4 file=\""+path+"\"");
  }

  PuzzleBackground picture;
  bool picture_loaded=false;
  const auto load_picture=[&](){
    if(!picture_loaded){
      picture=load_puzzle_background(options_.root,definition);
      if(definition.has_background_rect&&definition.background_rect_w>0&&
         definition.background_rect_h>0){
        int x=std::max(0,std::min(639,definition.background_rect_x));
        int y=std::max(0,std::min(399,definition.background_rect_y));
        rect_=BackgroundRect{x,y,
          std::min(640-x,definition.background_rect_w),
          std::min(400-y,definition.background_rect_h)};
      }else{
        rect_=picture.rect();
      }
      picture_loaded=true;
    }
  };

  while(!static_frame_&&!jpg_candidates.empty()){
    std::string path=take_random_background_candidate(jpg_candidates,background_rng_());
    if(options_.trace_background){
      std::ostringstream out;out<<"background-enhancement selected type=jpg file=\""<<path
        <<"\" remaining="<<jpg_candidates.size();trace(out.str());
    }
    try{
      load_picture();
      BackgroundImage image=load_background_jpeg(path,rect_.width,rect_.height);
      crop_=image.crop;
      static_frame_.reset(new BackgroundVideoFrame);
      static_frame_->width=image.width;
      static_frame_->height=image.height;
      static_frame_->serial=1;
      static_frame_->rgba.swap(image.rgba);
      renderer_.reset(new EnhancedPuzzleRenderer(component_trace_sink()));
      if(!renderer_->accepts_video_size(image.width,image.height))
        throw std::runtime_error("JPG exceeds OpenGL texture limit");
      if(options_.trace_background){
        std::ostringstream out;out<<"background-image source="<<image.width<<"x"<<image.height
          <<" crop x="<<image.crop.x<<" y="<<image.crop.y<<" width="<<image.crop.width
          <<" height="<<image.crop.height<<" target x="<<rect_.x<<" y="<<rect_.y
          <<" width="<<rect_.width<<" height="<<rect_.height<<" renderer=enhanced-static";
        trace(out.str());
      }
    }catch(const std::exception& e){
      if(options_.trace_background)trace("background-enhancement failed type=jpg file=\""+path+
        "\" reason=\""+e.what()+"\" retry="+(!jpg_candidates.empty()?"jpg":"mp4"));
      renderer_.reset();
      static_frame_.reset();
    }
  }

  if(!static_frame_)try_next_video(false);
  EnhancedBackgroundSource selected=select_enhanced_background(jpg_count>0,bool(static_frame_),
                                                                 video_count>0,bool(video_));
  if(options_.trace_background)trace(std::string("background-enhancement selected-source=")+
    (selected==EnhancedBackgroundSource::Jpeg?"jpg":selected==EnhancedBackgroundSource::Video?"mp4":"legacy")+
    (selected==EnhancedBackgroundSource::Legacy?" renderer=legacy":""));
}

bool PuzzleSession::try_next_video(bool retry){
  while(!video_&&!remaining_videos_.empty()){
    std::string path=take_random_background_candidate(remaining_videos_,background_rng_());
    if(options_.trace_background){
      std::ostringstream out;out<<"background-enhancement "<<(retry?"retry":"selected")
        <<" type=mp4 file=\""<<path<<"\" remaining="<<remaining_videos_.size();trace(out.str());
    }
    try{
      if(rect_.width<=0||rect_.height<=0){
        PuzzleBackground picture=load_puzzle_background(options_.root,game_->definition());
        rect_=picture.rect();
      }
      if(options_.trace_background){
        std::ostringstream out;out<<"background-video rect x="<<rect_.x<<" y="<<rect_.y
          <<" width="<<rect_.width<<" height="<<rect_.height
          <<" aspect="<<double(rect_.width)/rect_.height;trace(out.str());
      }
      video_.reset(new BackgroundVideo(path,rect_.width,rect_.height,component_trace_sink()));
      if(!video_->valid()){
        std::string reason=video_->error();video_.reset();throw std::runtime_error(reason);
      }
      renderer_.reset(new EnhancedPuzzleRenderer(component_trace_sink()));
      if(!renderer_->accepts_video_size(video_->width(),video_->height()))
        throw std::runtime_error("texture-too-large");
      trace("background-enhancement renderer=enhanced-video");
      return true;
    }catch(const std::exception& e){
      if(options_.trace_background)trace("background-enhancement failed type=mp4 file=\""+path+
        "\" reason=\""+e.what()+"\" retry="+(!remaining_videos_.empty()?"mp4":"legacy"));
      renderer_.reset();video_.reset();
    }
  }
  return false;
}

void PuzzleSession::advance_background(double dt){
  if(!video_)return;
  PerformanceTrace::Clock::time_point start;
  if(performance_->enabled())start=PerformanceTrace::Clock::now();
  video_->advance(dt);
  if(performance_->enabled())background_advance_ms_=
    std::chrono::duration<double,std::milli>(PerformanceTrace::Clock::now()-start).count();
  if(!video_->failed())return;
  if(options_.trace_background)trace("background-enhancement failed type=mp4 reason=\""+
    video_->error()+"\" retry="+(!remaining_videos_.empty()?"mp4":"legacy"));
  renderer_.reset();video_.reset();
  if(!try_next_video(true))trace("background-enhancement selected-source=legacy renderer=legacy");
}

bool PuzzleSession::present_enhanced(int client_width,int client_height,int scale_id,
                                     PerformanceFramePhases* phases){
  if(!game_||!renderer_||(!static_frame_&&!video_))return false;
  std::shared_ptr<const BackgroundVideoFrame> video_frame;
  if(video_)video_frame=video_->current_frame();
  const BackgroundVideoFrame* frame=static_frame_?static_frame_.get():video_frame.get();
  if(!frame)return false;
  using Clock=PerformanceTrace::Clock;
  const bool measuring=phases&&performance_->enabled();
  Clock::time_point start;
  if(measuring)start=Clock::now();
  game_->render();
  if(measuring)phases->render_ms=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
  if(measuring)start=Clock::now();
  EnhancedPuzzleLayers layers=game_->render_enhanced_layers(rect_);
  if(measuring)phases->enhanced_layers_ms=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
  if(renderer_->present(layers,game_->palette(),*frame,client_width,client_height,scale_id,
                        phases,static_frame_?&crop_:nullptr))return true;
  trace("background-video renderer=legacy reason=texture-too-large");
  reset_background();
  return false;
}

double PuzzleSession::take_background_advance_ms(){
  double result=background_advance_ms_;
  background_advance_ms_=0;
  return result;
}

void PuzzleSession::clear(){
  reset_background();
  game_.reset();
}
