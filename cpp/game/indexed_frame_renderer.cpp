#ifdef _WIN32
#include <gl/GL.h>
#else
#include <GL/gl.h>
#endif
#include "indexed_frame_renderer.h"
#include "presentation_scale.h"

#include <chrono>
#include <stdexcept>

IndexedFrameRenderer::IndexedFrameRenderer(){
  glGenTextures(1,&texture_);glBindTexture(GL_TEXTURE_2D,texture_);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
  glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,640,400,0,GL_RGBA,GL_UNSIGNED_BYTE,nullptr);
}
IndexedFrameRenderer::~IndexedFrameRenderer(){release();}
void IndexedFrameRenderer::present(const IndexedFrameView& frame,int cw,int ch,int scale,
                                   PerformanceFramePhases* phases,
                                   const IndexedPaletteOverride* alternate){
  using Clock=std::chrono::steady_clock;auto elapsed=[](Clock::time_point start){return std::chrono::duration<double,std::milli>(Clock::now()-start).count();};
  Clock::time_point phase;
  if(phases)phase=Clock::now();
  indexed_frame_to_rgba(frame,rgba_,alternate);
  if(phases)phases->palette_ms=elapsed(phase);
  glViewport(0,0,cw,ch);glClearColor(0,0,0,1);glClear(GL_COLOR_BUFFER_BIT);glBindTexture(GL_TEXTURE_2D,texture_);
  const GLint filter=scale==kFractionalScreenScaleId?GL_LINEAR:GL_NEAREST;
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,filter);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,filter);
  if(phases)phase=Clock::now();
  glTexSubImage2D(GL_TEXTURE_2D,0,0,0,640,400,GL_RGBA,GL_UNSIGNED_BYTE,rgba_.data());
  if(phases)phases->upload_ms=elapsed(phase);
  if(phases)phase=Clock::now();
  glEnable(GL_TEXTURE_2D);glBegin(GL_QUADS);glTexCoord2f(0,1);glVertex2f(-1,-1);glTexCoord2f(1,1);glVertex2f(1,-1);glTexCoord2f(1,0);glVertex2f(1,1);glTexCoord2f(0,0);glVertex2f(-1,1);glEnd();
  if(phases)phases->draw_ms=elapsed(phase);
}
void IndexedFrameRenderer::release(){if(texture_)glDeleteTextures(1,&texture_);texture_=0;rgba_.clear();}
