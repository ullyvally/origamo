#pragma once
// Optional, platform-neutral hitch monitor. The GL overlay uses the host's current context.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <deque>
#include <iomanip>
#include <iostream>
#include <vector>

struct FrameTiming { double events=0,update=0,render=0,swap=0; };

class FrameMonitor {
public:
 using Clock=std::chrono::steady_clock;
 explicit FrameMonitor(bool enabled):enabled_(enabled){}
 bool enabled()const{return enabled_;}
 static double milliseconds(Clock::time_point a,Clock::time_point b){
   return std::chrono::duration<double,std::milli>(b-a).count();
 }
 void frame(const FrameTiming& t,int scale,bool puzzle,bool enhanced){
   if(!enabled_)return;
   const auto now=Clock::now();
   if(last_==Clock::time_point{}){last_=now;fps_start_=now;return;}
   const double duration=milliseconds(last_,now);last_=now;
   if(duration<=0)return;
   ++fps_frames_;
   const double elapsed=milliseconds(fps_start_,now);
   if(elapsed>=250){fps_=1000.0*fps_frames_/elapsed;fps_frames_=0;fps_start_=now;}
   std::vector<double> values(samples_.begin(),samples_.end());
   double typical=0;
   if(!values.empty()){auto mid=values.begin()+values.size()/2;std::nth_element(values.begin(),mid,values.end());typical=*mid;}
   const bool hitch=duration>=50.0||(duration>=30.0&&typical>0&&duration>=3.0*typical);
   if(hitch){
     const double accounted=t.events+t.update+t.render+t.swap;
     std::cerr<<std::fixed<<std::setprecision(2)
       <<"performance hitch scope=application frame="<<frame_<<" frame-ms="<<duration
       <<" typical-ms="<<typical<<" fps="<<(1000.0/duration)
       <<" events-ms="<<t.events<<" update-ms="<<t.update
       <<" render-ms="<<t.render<<" swap-ms="<<t.swap
       <<" other-ms="<<std::max(0.0,duration-accounted)
       <<" scale="<<scale<<" puzzle="<<puzzle<<" enhanced="<<enhanced<<"\n";
   }
   samples_.push_back(duration);
   if(samples_.size()>90)samples_.pop_front();
   ++frame_;
 }
 void overlay(int width,int height)const{
   if(!enabled_||width<=0||height<=0)return;
   glPushAttrib(GL_ALL_ATTRIB_BITS);
   glDisable(GL_DEPTH_TEST);glDisable(GL_TEXTURE_2D);glDisable(GL_BLEND);
   glDisable(GL_SCISSOR_TEST);glDisable(GL_CULL_FACE);glDisable(GL_LIGHTING);
   glMatrixMode(GL_PROJECTION);glPushMatrix();glLoadIdentity();glOrtho(0,width,height,0,-1,1);
   glMatrixMode(GL_MODELVIEW);glPushMatrix();glLoadIdentity();
   float x=float(width-84),y=8.0f;
   glColor3f(0.06f,0.06f,0.06f);
   glBegin(GL_QUADS);glVertex2f(x-5,y-4);glVertex2f(x+77,y-4);glVertex2f(x+77,y+24);glVertex2f(x-5,y+24);glEnd();
   glColor3f(0.95f,0.95f,0.65f);glLineWidth(2);
   // Seven segment digits; first glyph is an F-shaped label to distinguish FPS.
   const int number=std::max(0,std::min(9999,int(fps_+0.5)));
   const std::string digits=std::to_string(number);
   const unsigned masks[10]={0x3f,0x06,0x5b,0x4f,0x66,0x6d,0x7d,0x07,0x7f,0x6f};
   // Keep the F label fixed and right-align consecutive significant digits.
   for(size_t i=0;i<=digits.size();++i){
     unsigned m=i==0?0x71:masks[digits[i-1]-'0'];
     float a=x+(i==0?0.0f:15.0f+float(4-digits.size()+i-1)*15.0f),b=y;
     const float edges[7][4]={{1,0,9,0},{10,1,10,9},{10,11,10,19},{1,20,9,20},{0,11,0,19},{0,1,0,9},{1,10,9,10}};
     glBegin(GL_LINES);
     for(int j=0;j<7;++j)if(m&(1u<<j)){glVertex2f(a+edges[j][0],b+edges[j][1]);glVertex2f(a+edges[j][2],b+edges[j][3]);}
     glEnd();
   }
   glPopMatrix();glMatrixMode(GL_PROJECTION);glPopMatrix();glPopAttrib();
 }
private:
 bool enabled_=false;
 Clock::time_point last_{},fps_start_{};
 std::deque<double> samples_;
 unsigned fps_frames_=0;
 unsigned long long frame_=0;
 double fps_=0;
};
