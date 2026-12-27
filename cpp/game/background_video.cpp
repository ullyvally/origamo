#include "background_video.h"
#include "background_video_policy.h"
extern "C" {
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <libavutil/error.h>
#include <libavutil/imgutils.h>
#include <libavutil/log.h>
#include <libavutil/pixdesc.h>
#include <libswscale/swscale.h>
}
#include <algorithm>
#include <condition_variable>
#include <deque>
#include <iomanip>
#include <mutex>
#include <sstream>
#include <stdexcept>
#include <thread>

namespace {
std::string av_error(int code){char text[AV_ERROR_MAX_STRING_SIZE]={};av_strerror(code,text,sizeof(text));return text;}
std::string rational(AVRational value){if(!value.num||!value.den)return "unknown";return std::to_string(value.num)+"/"+std::to_string(value.den);}
std::string timestamp(int64_t value){return value==AV_NOPTS_VALUE?"unknown":std::to_string(value);}
}

struct BackgroundVideo::Impl {
  TraceSink trace_sink;
  mutable std::mutex mutex,trace_mutex;
  std::condition_variable changed;
  std::deque<std::shared_ptr<BackgroundVideoFrame> > queue;
  std::shared_ptr<BackgroundVideoFrame> current;
  size_t capacity;
  std::thread worker;
  AVFormatContext*format=nullptr;AVCodecContext*codec=nullptr;SwsContext*sws=nullptr;AVFrame*decoded=nullptr;AVPacket*packet=nullptr;
  int stream_index=-1,w=0,h=0;double stream_duration=0,clock=0;uint64_t serial=0,loops=0,decoded_count=0,presented_count=0,dropped_count=0;
  bool opened=false,stop_requested=false,decode_failed=false,underrun_logged=false;std::string failure;

  Impl(const TraceSink&trace,size_t queue_capacity):trace_sink(trace),capacity(queue_capacity?queue_capacity:1){}
  void open(const std::string&path,int expected_width,int expected_height){
    av_log_set_level(AV_LOG_QUIET);
    int result=avformat_open_input(&format,path.c_str(),nullptr,nullptr);if(result<0)throw std::runtime_error("avformat-open-failed: "+av_error(result));
    result=avformat_find_stream_info(format,nullptr);if(result<0)throw std::runtime_error("stream-info-failed: "+av_error(result));
    stream_index=av_find_best_stream(format,AVMEDIA_TYPE_VIDEO,-1,-1,nullptr,0);if(stream_index<0)throw std::runtime_error("no-video-stream: "+av_error(stream_index));
    AVStream*stream=format->streams[stream_index];const AVCodec*decoder=avcodec_find_decoder(stream->codecpar->codec_id);if(!decoder)throw std::runtime_error("decoder-not-found");
    codec=avcodec_alloc_context3(decoder);if(!codec)throw std::runtime_error("decoder-allocation-failed");
    result=avcodec_parameters_to_context(codec,stream->codecpar);if(result<0)throw std::runtime_error("decoder-parameters-failed: "+av_error(result));
    result=avcodec_open2(codec,decoder,nullptr);if(result<0)throw std::runtime_error("decoder-open-failed: "+av_error(result));
    w=codec->width;h=codec->height;if(w<=0||h<=0)throw std::runtime_error("invalid-video-size");double difference=0;if(!background_video_aspect_accepted(expected_width,expected_height,w,h,&difference)){std::ostringstream out;out<<"aspect-mismatch expected="<<double(expected_width)/expected_height<<" actual="<<double(w)/h<<" relative="<<difference<<" tolerance=0.01 accepted=0";throw std::runtime_error(out.str());}{std::ostringstream out;out<<"aspect expected="<<double(expected_width)/expected_height<<" actual="<<double(w)/h<<" relative="<<difference<<" tolerance=0.01 accepted=1";emit(out.str());}
    sws=sws_getContext(w,h,codec->pix_fmt,w,h,AV_PIX_FMT_RGBA,SWS_BILINEAR,nullptr,nullptr,nullptr);if(!sws)throw std::runtime_error("swscale-error");
    decoded=av_frame_alloc();packet=av_packet_alloc();if(!decoded||!packet)throw std::runtime_error("decoder-buffer-allocation-failed");
    if(stream->duration!=AV_NOPTS_VALUE)stream_duration=stream->duration*av_q2d(stream->time_base);else if(format->duration!=AV_NOPTS_VALUE)stream_duration=double(format->duration)/AV_TIME_BASE;
    std::ostringstream info;info<<"open ffmpeg="<<av_version_info()<<" stream="<<stream_index<<" codec="<<decoder->name<<" codec-id="<<stream->codecpar->codec_id<<" source-format="<<(av_get_pix_fmt_name(codec->pix_fmt)?av_get_pix_fmt_name(codec->pix_fmt):"unknown")<<" size="<<w<<"x"<<h<<" time-base="<<rational(stream->time_base)<<" avg-rate="<<rational(stream->avg_frame_rate)<<" nominal-rate="<<rational(stream->r_frame_rate)<<" start="<<timestamp(stream->start_time)<<" duration="<<(stream_duration>0?std::to_string(stream_duration):"unknown")<<" frames="<<(stream->nb_frames?std::to_string(stream->nb_frames):"unknown");emit(info.str());
    std::ostringstream setup;setup<<"decoder opened=1 source-format="<<(av_get_pix_fmt_name(codec->pix_fmt)?av_get_pix_fmt_name(codec->pix_fmt):"unknown")<<" output=RGBA size="<<w<<"x"<<h<<" queue-capacity="<<capacity;emit(setup.str());
    opened=true;worker=std::thread(&Impl::decode_loop,this);emit("decoder thread started");
  }
  ~Impl(){stop();if(packet)av_packet_free(&packet);if(decoded)av_frame_free(&decoded);if(sws)sws_freeContext(sws);if(codec)avcodec_free_context(&codec);if(format)avformat_close_input(&format);}
  void emit(const std::string&message){if(!trace_sink)return;std::lock_guard<std::mutex>lock(trace_mutex);trace_sink("background-video "+message);}
  void fail(const std::string&message){{std::lock_guard<std::mutex>lock(mutex);decode_failed=true;failure=message;}emit("renderer=legacy reason="+message);changed.notify_all();}
  bool enqueue(const std::shared_ptr<BackgroundVideoFrame>&frame){std::unique_lock<std::mutex>lock(mutex);changed.wait(lock,[this]{return stop_requested||queue.size()<capacity;});if(stop_requested)return false;queue.push_back(frame);size_t depth=queue.size();lock.unlock();changed.notify_all();if(trace_sink){std::ostringstream out;out<<"decoded serial="<<frame->serial<<" pts="<<frame->timestamp<<" duration="<<frame->duration<<" queue="<<depth;emit(out.str());if(frame->serial==1)emit("first decoded frame ready");}return true;}
  bool receive_frames(double loop_offset,double&last_time){AVStream*stream=format->streams[stream_index];for(;;){int result=avcodec_receive_frame(codec,decoded);if(result==AVERROR(EAGAIN)||result==AVERROR_EOF)return true;if(result<0){fail("decode-error: "+av_error(result));return false;}std::shared_ptr<BackgroundVideoFrame> frame(new BackgroundVideoFrame);frame->width=w;frame->height=h;frame->rgba.resize(size_t(w)*h*4);uint8_t*dst[4]={};int stride[4]={};av_image_fill_arrays(dst,stride,frame->rgba.data(),AV_PIX_FMT_RGBA,w,h,1);sws_scale(sws,decoded->data,decoded->linesize,0,h,dst,stride);int64_t pts=decoded->best_effort_timestamp;double local=pts==AV_NOPTS_VALUE?last_time:(pts-stream->start_time)*av_q2d(stream->time_base);if(stream->start_time==AV_NOPTS_VALUE&&pts!=AV_NOPTS_VALUE)local=pts*av_q2d(stream->time_base);AVRational rate=av_guess_frame_rate(format,stream,decoded);double duration=decoded->duration>0?decoded->duration*av_q2d(stream->time_base):(rate.num&&rate.den?av_q2d(av_inv_q(rate)):0);frame->timestamp=loop_offset+std::max(0.0,local);frame->duration=duration;frame->serial=++serial;last_time=std::max(last_time,local+duration);++decoded_count;if(!enqueue(frame))return false;av_frame_unref(decoded);}}
  void decode_loop(){double loop_offset=0,last_time=0;for(;;){{std::lock_guard<std::mutex>lock(mutex);if(stop_requested)break;}int result=av_read_frame(format,packet);if(result>=0){if(packet->stream_index==stream_index){result=avcodec_send_packet(codec,packet);av_packet_unref(packet);if(result<0&&result!=AVERROR(EAGAIN)){fail("decode-error: "+av_error(result));break;}if(!receive_frames(loop_offset,last_time))break;}else av_packet_unref(packet);continue;}if(result!=AVERROR_EOF){fail("decode-error: "+av_error(result));break;}avcodec_send_packet(codec,nullptr);if(!receive_frames(loop_offset,last_time))break;uint64_t loop_number;{{std::lock_guard<std::mutex>lock(mutex);loop_number=++loops;}}emit("loop="+std::to_string(loop_number)+" eos=1 seek=start");AVStream*stream=format->streams[stream_index];int64_t target=stream->start_time==AV_NOPTS_VALUE?0:stream->start_time;result=av_seek_frame(format,stream_index,target,AVSEEK_FLAG_BACKWARD);if(result<0){fail("seek-error: "+av_error(result));break;}avcodec_flush_buffers(codec);loop_offset+=stream_duration>0?stream_duration:last_time;last_time=0;emit("loop="+std::to_string(loop_number)+" seek-target="+std::to_string(target)+" result=ok decoder-flush=1 resumed=1");}}
  void advance(double dt){std::unique_lock<std::mutex>lock(mutex);clock+=std::max(0.0,dt);bool selected=false,first=false;while(!queue.empty()&&queue.front()->timestamp<=clock){if(current)++dropped_count;else first=true;current=queue.front();queue.pop_front();selected=true;++presented_count;}size_t depth=queue.size();if(selected){underrun_logged=false;auto frame=current;double playback_clock=clock;lock.unlock();changed.notify_all();if(trace_sink){std::ostringstream out;out<<"presented serial="<<frame->serial<<" pts="<<frame->timestamp<<" clock="<<playback_clock<<" queue="<<depth<<" upload="<<frame->width<<"x"<<frame->height;emit(out.str());if(first)emit("first frame presented");}}else if(queue.empty()&&!underrun_logged){underrun_logged=true;lock.unlock();emit(current?"queue-underrun retained-last-frame=1":"queue-underrun first-frame-pending=1");}}
  void stop(){if(worker.joinable()){emit("decoder stop requested");{std::lock_guard<std::mutex>lock(mutex);stop_requested=true;}changed.notify_all();worker.join();std::ostringstream out;out<<"decoder thread joined frames-decoded="<<decoded_count<<" frames-presented="<<presented_count<<" frames-dropped="<<dropped_count<<" loops="<<loops<<" final-time="<<clock;emit(out.str());}}
};

BackgroundVideo::BackgroundVideo(const std::string&path,int ew,int eh,const TraceSink&trace,size_t capacity){impl_.reset(new Impl(trace,capacity));try{impl_->open(path,ew,eh);}catch(const std::exception&e){if(trace)trace(std::string("background-video renderer=legacy reason=")+e.what());impl_.reset();}}
BackgroundVideo::~BackgroundVideo(){stop();}
bool BackgroundVideo::valid()const{if(!impl_)return false;std::lock_guard<std::mutex>lock(impl_->mutex);return impl_->opened&&!impl_->decode_failed;}
bool BackgroundVideo::failed()const{if(!impl_)return true;std::lock_guard<std::mutex>lock(impl_->mutex);return impl_->decode_failed;}
std::string BackgroundVideo::error()const{if(!impl_)return "open-failed";std::lock_guard<std::mutex>lock(impl_->mutex);return impl_->failure;}
int BackgroundVideo::width()const{return impl_?impl_->w:0;}int BackgroundVideo::height()const{return impl_?impl_->h:0;}double BackgroundVideo::duration()const{return impl_?impl_->stream_duration:0;}
void BackgroundVideo::advance(double dt){if(impl_)impl_->advance(dt);}std::shared_ptr<const BackgroundVideoFrame> BackgroundVideo::current_frame()const{if(!impl_)return {};std::lock_guard<std::mutex>lock(impl_->mutex);return impl_->current;}
size_t BackgroundVideo::queue_depth()const{if(!impl_)return 0;std::lock_guard<std::mutex>lock(impl_->mutex);return impl_->queue.size();}uint64_t BackgroundVideo::loop_count()const{if(!impl_)return 0;std::lock_guard<std::mutex>lock(impl_->mutex);return impl_->loops;}
void BackgroundVideo::stop(){if(impl_)impl_->stop();}
