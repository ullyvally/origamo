#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <windowsx.h>
#include <algorithm>
#include <gl/GL.h>
#include "puzzle_game.h"
#include "app_settings.h"
#include "presentation_scale.h"
#include "startup_paths.h"
#include "windows_audio.h"
#include "app_controller.h"
#include "app_options.h"
#include "indexed_frame_renderer.h"
#include "win32_ai_dev_window.h"
#include "performance_trace.h"
#include "frame_monitor.h"
#include <chrono>
#include <deque>
#include <iomanip>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <fstream>
#include <memory>
#include <random>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

struct WinMessageTiming {
  UINT id=0;double peek=0,translate=0,dispatch=0,wndproc=0;
};
struct WinEventTrace {
  using Clock=FrameMonitor::Clock;
  unsigned messages=0,peek_calls=0;
  double peek_total=0,translate_total=0,dispatch_total=0,wndproc_total=0;
  double max_peek=0,max_translate=0,max_dispatch=0,max_wndproc=0;
  UINT max_peek_id=0,max_dispatch_id=0,max_wndproc_id=0;
  std::deque<WinMessageTiming> recent;
  void reset(){*this=WinEventTrace();}
  void record(const WinMessageTiming& m){
    ++messages;translate_total+=m.translate;dispatch_total+=m.dispatch;
    if(m.translate>max_translate)max_translate=m.translate;
    if(m.dispatch>max_dispatch){max_dispatch=m.dispatch;max_dispatch_id=m.id;}
    recent.push_back(m);if(recent.size()>16)recent.pop_front();
  }
  void write(double total,unsigned long long frame)const{
    if(total<50.0)return;
    std::cerr<<std::fixed<<std::setprecision(2)
      <<"performance detail scope=win-events frame="<<frame
      <<" total-ms="<<total<<" messages="<<messages<<" peek-calls="<<peek_calls
      <<" peek-ms="<<peek_total<<" translate-ms="<<translate_total
      <<" dispatch-ms="<<dispatch_total<<" wndproc-ms="<<wndproc_total
      <<" other-ms="<<std::max(0.0,total-peek_total-translate_total-dispatch_total)
      <<" max-peek-ms="<<max_peek<<" max-translate-ms="<<max_translate
      <<" max-dispatch-ms="<<max_dispatch<<" max-wndproc-ms="<<max_wndproc
      <<" max-dispatch-message=0x"<<std::hex<<max_dispatch_id
      <<" max-wndproc-message=0x"<<max_wndproc_id<<std::dec<<"\n";
    for(const auto& m:recent)
      std::cerr<<"performance detail message=0x"<<std::hex<<m.id<<std::dec
        <<" peek-ms="<<m.peek<<" translate-ms="<<m.translate
        <<" dispatch-ms="<<m.dispatch<<" wndproc-ms="<<m.wndproc<<"\n";
  }
};
struct App{WinEventTrace event_trace;int trace_level=0;unsigned long long trace_frame=0;HWND hwnd=0;HDC dc=0;HGLRC rc=0;int cw=640,ch=400,active_scale=1;RECT work={};std::vector<int> available_scales;bool running=true;std::unique_ptr<AppController> controller;std::unique_ptr<IndexedFrameRenderer> indexed_renderer;std::unique_ptr<WindowsAudio> audio;std::string root;FrameMonitor monitor{false};};static App*g;
static RECT adjusted_window_rect(DWORD style,int scale){RECT r={0,0,presentation_client_width(scale),presentation_client_height(scale)};if(!AdjustWindowRectEx(&r,style,FALSE,0))throw std::runtime_error("AdjustWindowRectEx failed");return r;}
static void resize_presentation(App&a,DWORD style,int scale){RECT r=adjusted_window_rect(style,scale);int w=r.right-r.left,h=r.bottom-r.top,x=a.work.left+((a.work.right-a.work.left)-w)/2,y=a.work.top+((a.work.bottom-a.work.top)-h)/2;if(!SetWindowPos(a.hwnd,0,x,y,w,h,SWP_NOZORDER|SWP_NOACTIVATE))throw std::runtime_error("SetWindowPos failed");RECT client;if(!GetClientRect(a.hwnd,&client)||client.right!=presentation_client_width(scale)||client.bottom!=presentation_client_height(scale))throw std::runtime_error("scaled client creation failed");a.active_scale=scale;a.cw=client.right;a.ch=client.bottom;}
static bool logical(App&a,LPARAM lp,int&x,int&y){return physical_to_logical(GET_X_LPARAM(lp),GET_Y_LPARAM(lp),a.active_scale,x,y);}
static GameKey translate_win32_key(WPARAM key){GameKey out;switch(key){case VK_ESCAPE:out.code=GameKeyCode::Escape;break;case VK_RETURN:out.code=GameKeyCode::Enter;break;case VK_BACK:out.code=GameKeyCode::Backspace;break;case VK_PRIOR:out.code=GameKeyCode::PageUp;break;case VK_NEXT:out.code=GameKeyCode::PageDown;break;case VK_LEFT:out.code=GameKeyCode::Left;break;case VK_UP:out.code=GameKeyCode::Up;break;case VK_RIGHT:out.code=GameKeyCode::Right;break;case VK_DOWN:out.code=GameKeyCode::Down;break;case VK_F1:out.code=GameKeyCode::F1;break;case VK_F2:out.code=GameKeyCode::F2;break;case VK_F12:out.code=GameKeyCode::F12;break;default:if(key<=255){out.code=GameKeyCode::Character;out.character=unsigned(key);}}return out;}
static std::wstring utf8_wide(const std::string&s){if(s.empty())return std::wstring();int n=MultiByteToWideChar(CP_UTF8,0,s.data(),int(s.size()),0,0);std::wstring out(size_t(n),L'\0');MultiByteToWideChar(CP_UTF8,0,s.data(),int(s.size()),&out[0],n);return out;}
static std::string executable_module_path(){std::vector<char> path(32768);DWORD length=GetModuleFileNameA(0,path.data(),DWORD(path.size()));if(!length||length>=path.size())throw std::runtime_error("cannot determine executable path");return std::string(path.data(),length);}
// Clipboard text reduced to the printable ASCII the console accepts.  Only used
// for Ctrl+V while the developer console is open.
static std::string win32_clipboard_text(){
  std::string out;
  if(!OpenClipboard(0))return out;
  if(HANDLE data=GetClipboardData(CF_UNICODETEXT)){
    if(const wchar_t* text=static_cast<const wchar_t*>(GlobalLock(data))){
      for(const wchar_t* p=text;*p;++p)if(*p>=32&&*p<=126)out.push_back(char(*p));
      GlobalUnlock(data);
    }
  }else if(HANDLE data=GetClipboardData(CF_TEXT)){
    if(const char* text=static_cast<const char*>(GlobalLock(data))){
      for(const char* p=text;*p;++p)if(*p>=32&&*p<=126)out.push_back(*p);
      GlobalUnlock(data);
    }
  }
  CloseClipboard();
  return out;
}
static LRESULT CALLBACK proc(HWND h,UINT m,WPARAM w,LPARAM l){if(!g)return DefWindowProcW(h,m,w,l);
  struct Scope {App* app;UINT message;FrameMonitor::Clock::time_point start;
    ~Scope(){if(app->trace_level<2)return;double ms=FrameMonitor::milliseconds(start,FrameMonitor::Clock::now());
      auto& trace=app->event_trace;trace.wndproc_total+=ms;
      if(ms>trace.max_wndproc){trace.max_wndproc=ms;trace.max_wndproc_id=message;}
    }
  } scope{g,m,FrameMonitor::Clock::now()};switch(m){case WM_CLOSE:if(g->controller->request_close()==GameCloseAction::CloseImmediately){g->running=false;DestroyWindow(h);}return 0;case WM_DESTROY:PostQuitMessage(0);return 0;case WM_SIZE:g->cw=LOWORD(l);g->ch=HIWORD(l);return 0;case WM_MOUSEMOVE:{int x,y;if(logical(*g,l,x,y))g->controller->mouse_move(x,y);return 0;}case WM_LBUTTONDOWN:{int x=-1,y=-1;bool puzzle=g->controller->session_input_active()&&bool(g->controller->session().puzzle()->game());bool measuring=puzzle&&g->controller->session().puzzle()->performance()&&g->controller->session().puzzle()->performance()->enabled();PerformanceTrace::Clock::time_point start,map;if(measuring)start=PerformanceTrace::Clock::now();uint64_t id=measuring?g->controller->session().puzzle()->performance()->begin_click(GET_X_LPARAM(l),GET_Y_LPARAM(l),g->controller->session().puzzle()->game()->selection_active()):0;if(measuring)map=PerformanceTrace::Clock::now();bool mapped=logical(*g,l,x,y);if(measuring)g->controller->session().puzzle()->performance()->set_click_coordinates(id,x,y,std::chrono::duration<double,std::milli>(PerformanceTrace::Clock::now()-map).count());g->controller->left_click(mapped,x,y,id);if(measuring)g->controller->session().puzzle()->performance()->end_wndproc(id,std::chrono::duration<double,std::milli>(PerformanceTrace::Clock::now()-start).count());return 0;}case WM_RBUTTONDOWN:{int x=-1,y=-1;bool mapped=logical(*g,l,x,y);g->controller->right_click(mapped,x,y);return 0;}case WM_MOUSEWHEEL:g->controller->mouse_wheel(GET_WHEEL_DELTA_WPARAM(w)/WHEEL_DELTA);return 0;case WM_CHAR:g->controller->text_input(char(w));return 0;case WM_KEYDOWN:if(w=='V'&&!(l&(1u<<30))&&(GetKeyState(VK_CONTROL)&0x8000)&&g->controller->console_active()){g->controller->paste_text(win32_clipboard_text());return 0;}g->controller->key_down(translate_win32_key(w),bool(l&(1u<<30)));return 0;}return DefWindowProcW(h,m,w,l);}
static void present(App&a,FrameTiming&timing){PerformanceFramePhases phases;PuzzleSession*p=a.controller->session().puzzle();bool measuring=p->performance()&&p->performance()->enabled()&&p->game();phases.background_advance_ms=p->take_background_advance_ms();using Clock=PerformanceTrace::Clock;auto elapsed=[](Clock::time_point s){return std::chrono::duration<double,std::milli>(Clock::now()-s).count();};auto begin=Clock::now();if(a.controller->enhanced_allowed()&&p->present_enhanced(a.cw,a.ch,a.active_scale,measuring?&phases:nullptr)){timing.render=elapsed(begin);a.monitor.overlay(a.cw,a.ch);auto t=Clock::now();SwapBuffers(a.dc);timing.swap=elapsed(t);if(measuring){phases.swap_ms=timing.swap;p->performance()->present(phases,p->game()->definition().ordinal,a.active_scale,true);}return;}auto t=Clock::now();AppIndexedPresentation view=a.controller->render_indexed();if(measuring)phases.render_ms=elapsed(t);a.indexed_renderer->present(view.frame,a.cw,a.ch,a.active_scale,measuring?&phases:nullptr,view.has_alternate?&view.alternate:nullptr);timing.render=elapsed(begin);a.monitor.overlay(a.cw,a.ch);t=Clock::now();SwapBuffers(a.dc);timing.swap=elapsed(t);if(measuring){phases.swap_ms=timing.swap;p->performance()->present(phases,p->game()->definition().ordinal,a.active_scale,false);}}
int WINAPI WinMain(HINSTANCE hi,HINSTANCE,LPSTR,int){try{
 uint32_t default_seed=uint32_t(std::chrono::high_resolution_clock::now().time_since_epoch().count());std::vector<std::string>args;for(int i=1;i<__argc;++i)args.push_back(__argv[i]);AppOptions o=parse_app_options(args,default_seed,PuzzleGame::default_tick_hz());std::string root=o.explicit_data_root?o.data_root:select_data_root(executable_module_path(),"");validate_data_root(root);SetProcessDPIAware();App a;g=&a;a.root=root;a.monitor=FrameMonitor(o.trace_performance);a.trace_level=o.performance_trace_level;
 PuzzleSessionOptions po;po.root=root;po.color_key=uint8_t(o.color_key);po.trace=o.trace_actions;po.trace_accept=o.trace_accept;po.trace_state=o.trace_state;po.watch_record=o.watch_record;po.trace_palette=o.trace_palette;po.freeze_palette=o.freeze_palette;po.trace_dump=o.trace_dump;po.trace_loss=o.trace_loss;po.trace_background=o.trace_background;po.trace_performance=o.trace_performance;po.ai_models_dir=o.ai_models_dir.empty()?default_ai_models_dir(root):o.ai_models_dir;po.ai_bridge_host=o.ai_bridge_host;po.ai_bridge_port=o.ai_bridge_port;po.ai_bridge_autostart=o.ai_bridge_autostart;po.ai_package_dir=default_ai_package_dir(root);po.ai_python=o.ai_python;po.ai_device=o.ai_device;
 const DWORD style=WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX;MONITORINFO monitor={sizeof(monitor)};if(!GetMonitorInfoW(MonitorFromPoint(POINT{0,0},MONITOR_DEFAULTTOPRIMARY),&monitor))throw std::runtime_error("GetMonitorInfo failed");a.work=monitor.rcWork;auto fits=[&](int id){RECT q=adjusted_window_rect(style,id);return q.right-q.left<=a.work.right-a.work.left&&q.bottom-q.top<=a.work.bottom-a.work.top;};a.available_scales.push_back(1);if(fits(2)){for(int n=2;n<=kMaximumScreenScale&&fits(n);++n)a.available_scales.push_back(n);}else if(fits(kFractionalScreenScaleId))a.available_scales.push_back(kFractionalScreenScaleId);
 AppSettings settings=load_app_settings(root+"/setting.ini");int restored=validate_saved_scale(settings.screen_scale,a.available_scales);if(restored!=settings.screen_scale){settings.screen_scale=restored;save_app_settings(root+"/setting.ini",settings);}a.active_scale=restored;uint32_t bg=std::random_device{}()^uint32_t(std::chrono::steady_clock::now().time_since_epoch().count());a.controller.reset(new AppController(po,o.seed,bg,settings,a.available_scales,[&](const std::string&line){if(o.trace_background)std::cerr<<line<<"\n";}));a.controller->set_ai_window_factory([]{return create_win32_ai_dev_window();});a.audio.reset(new WindowsAudio(root,settings,o.no_sound,o.no_music,o.trace_audio,o.trace_music,front_end_music_member(),a.controller->session().puzzle()->performance()));a.controller->set_audio_backend(a.audio.get());a.audio->start_music();if(o.trace_actions)std::cerr<<"gameplay-timing pit-hz="<<PuzzleGame::original_pit_hz()<<" wait-count="<<PuzzleGame::gameplay_wait_count()<<" pit-ticks="<<PuzzleGame::pit_interrupts_per_update()<<" update-hz="<<PuzzleGame::default_tick_hz()<<"\n";if(o.dump_state){PlayerDirectory d=load_player_directory(root+"/SAVE.DAT");std::cerr<<"players="<<d.names.size()<<"\n";return 0;}
 WNDCLASSEXW wc={sizeof(wc),CS_OWNDC,proc,0,0,hi,LoadIcon(0,IDI_APPLICATION),LoadCursor(0,IDC_ARROW),0,0,L"OrigamoShoe",0};if(!RegisterClassExW(&wc))throw std::runtime_error("RegisterClassExW failed");RECT r=adjusted_window_rect(style,a.active_scale);int ow=r.right-r.left,oh=r.bottom-r.top,x=a.work.left+((a.work.right-a.work.left)-ow)/2,y=a.work.top+((a.work.bottom-a.work.top)-oh)/2;a.hwnd=CreateWindowExW(0,wc.lpszClassName,L"Origamo — Basic Navigation",style,x,y,ow,oh,0,0,hi,0);if(!a.hwnd)throw std::runtime_error("CreateWindowExW failed");a.dc=GetDC(a.hwnd);PIXELFORMATDESCRIPTOR pfd={sizeof(pfd),1,PFD_DRAW_TO_WINDOW|PFD_SUPPORT_OPENGL|PFD_DOUBLEBUFFER,PFD_TYPE_RGBA,32,0,0,0,0,0,0,0,0,0,0,0,0,24,0,0,PFD_MAIN_PLANE,0,0,0,0};int pf=ChoosePixelFormat(a.dc,&pfd);if(!pf||!SetPixelFormat(a.dc,pf,&pfd))throw std::runtime_error("pixel format failed");a.rc=wglCreateContext(a.dc);if(!a.rc||!wglMakeCurrent(a.dc,a.rc))throw std::runtime_error("OpenGL context failed");a.indexed_renderer.reset(new IndexedFrameRenderer());ShowWindow(a.hwnd,SW_SHOW);GetClientRect(a.hwnd,&r);a.cw=r.right;a.ch=r.bottom;if(a.cw!=presentation_client_width(a.active_scale)||a.ch!=presentation_client_height(a.active_scale))throw std::runtime_error("scaled client creation failed");
 if(!o.screenshot.empty()){auto frame=a.controller->session().render_indexed_frame();std::ofstream f(o.screenshot,std::ios::binary);if(!f)throw std::runtime_error("cannot write screenshot");f<<"P6\n640 400\n255\n";for(uint8_t q:*frame.pixels){auto c=(*frame.palette)[q];f.write((const char*)c.data(),3);}}
 auto last=std::chrono::steady_clock::now();while(a.running){FrameTiming ft;auto events_start=FrameMonitor::Clock::now();MSG msg;if(a.trace_level>=2)a.event_trace.reset();
 while(true){
   auto peek_start=FrameMonitor::Clock::now();
   BOOL has_message=PeekMessageW(&msg,0,0,0,PM_REMOVE);
   auto peek_end=FrameMonitor::Clock::now();
   WinMessageTiming sample;
   if(a.trace_level>=2){sample.peek=FrameMonitor::milliseconds(peek_start,peek_end);
     ++a.event_trace.peek_calls;a.event_trace.peek_total+=sample.peek;
     if(sample.peek>a.event_trace.max_peek){a.event_trace.max_peek=sample.peek;a.event_trace.max_peek_id=has_message?msg.message:0;}}
   if(!has_message)break;
   sample.id=msg.message;
   if(msg.message==WM_QUIT)a.running=false;
   auto translate_start=FrameMonitor::Clock::now();
   TranslateMessage(&msg);
   auto translate_end=FrameMonitor::Clock::now();
   if(a.trace_level>=2)sample.translate=FrameMonitor::milliseconds(translate_start,translate_end);
   auto dispatch_start=FrameMonitor::Clock::now();
   const double wndproc_before=a.trace_level>=2?a.event_trace.wndproc_total:0;
   DispatchMessageW(&msg);
   auto dispatch_end=FrameMonitor::Clock::now();
   if(a.trace_level>=2){sample.dispatch=FrameMonitor::milliseconds(dispatch_start,dispatch_end);
     sample.wndproc=a.event_trace.wndproc_total-wndproc_before;a.event_trace.record(sample);}
 }
 ft.events=FrameMonitor::milliseconds(events_start,FrameMonitor::Clock::now());
 if(a.trace_level>=2)a.event_trace.write(ft.events,a.trace_frame);
 ++a.trace_frame;auto now=std::chrono::steady_clock::now();double dt=std::chrono::duration<double>(now-last).count();last=now;auto update_start=FrameMonitor::Clock::now();a.controller->update(dt,o.tick_hz);ft.update=FrameMonitor::milliseconds(update_start,FrameMonitor::Clock::now());int scale;if(a.controller->take_resize_request(scale))resize_presentation(a,style,scale);std::string title;if(a.controller->take_title_request(title)){std::wstring wide=utf8_wide(title);SetWindowTextW(a.hwnd,wide.c_str());}if(a.controller->close_requested()){a.running=false;DestroyWindow(a.hwnd);continue;}present(a,ft);a.monitor.frame(ft,a.active_scale,bool(a.controller->session().puzzle()->game()),a.controller->session().puzzle()->enhanced());std::this_thread::sleep_for(std::chrono::milliseconds(1));}
 PuzzleSession*p=a.controller->session().puzzle();if(p->game()&&p->performance())p->performance()->summary(p->game()->definition().ordinal);p->clear();if(a.indexed_renderer){a.indexed_renderer->release();a.indexed_renderer.reset();}if(a.audio)a.audio->stop("quit");if(a.rc){wglMakeCurrent(0,0);wglDeleteContext(a.rc);}return 0;
 }catch(const std::exception&e){MessageBoxA(0,e.what(),"Origamo puzzle error",MB_OK|MB_ICONERROR);return 1;}}
