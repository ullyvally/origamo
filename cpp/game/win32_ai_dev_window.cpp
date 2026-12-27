#include "win32_ai_dev_window.h"

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <cstring>
#include <deque>
#include <string>

static LRESULT CALLBACK origamo_ai_dev_proc(HWND,UINT,WPARAM,LPARAM);

namespace {

const wchar_t* kClassName=L"OrigamoAiDevWindow";

std::wstring widen(const std::string& text){
  if(text.empty())return std::wstring();
  int length=MultiByteToWideChar(CP_UTF8,0,text.data(),int(text.size()),nullptr,0);
  std::wstring out(std::size_t(length),L'\0');
  MultiByteToWideChar(CP_UTF8,0,text.data(),int(text.size()),&out[0],length);
  return out;
}

// Registers the window class exactly once.  Single-threaded host, so a plain
// static guard is enough.
bool ensure_class(){
  static bool registered=false;
  if(registered)return true;
  WNDCLASSEXW wc={};
  wc.cbSize=sizeof(wc);
  wc.style=CS_HREDRAW|CS_VREDRAW;
  wc.lpfnWndProc=0;  // filled below
  wc.hInstance=GetModuleHandleW(nullptr);
  wc.hCursor=LoadCursorW(nullptr,(LPCWSTR)IDC_ARROW);
  wc.hbrBackground=(HBRUSH)(COLOR_BTNFACE+1);
  wc.lpszClassName=kClassName;
  wc.lpfnWndProc=origamo_ai_dev_proc;
  if(!RegisterClassExW(&wc))return false;
  registered=true;
  return true;
}

class Win32AiDevWindow : public AiDevWindow {
public:
  Win32AiDevWindow();
  ~Win32AiDevWindow() override;
  void refresh(const AiDevSnapshot& snapshot) override;
  bool take_command(AiDevCommand& command) override;
  void abandon() override;
  bool alive()const override{return hwnd_!=nullptr;}

  LRESULT handle(HWND h,UINT m,WPARAM w,LPARAM l);
private:
  enum ButtonId { PauseButton=1,StepButton,SlowerButton,FasterButton,
                  Speed25Button,Speed100Button,Speed200Button,Speed400Button,
                  CopyButton,ExitButton,ButtonCount=ExitButton };
  void create_controls();
  void layout();
  void on_command(int id);
  void set_text(const std::string& text);
  void set_state();
  void copy_to_clipboard();

  HWND hwnd_=nullptr;
  HWND info_=nullptr;
  HWND buttons_[ButtonCount+1]={};
  HFONT font_=nullptr;
  std::deque<AiDevCommand> commands_;
  std::string text_,title_;
  bool abandoned_=false,ended_=false,paused_=false,shown_paused_=false,loading_=false,fatal_=false;
};

Win32AiDevWindow::Win32AiDevWindow(){
  if(!ensure_class())return;
  hwnd_=CreateWindowExW(0,kClassName,L"Origamo AI preview",
      WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_SIZEBOX|WS_MINIMIZEBOX,
      CW_USEDEFAULT,CW_USEDEFAULT,560,700,0,0,GetModuleHandleW(nullptr),this);
  if(!hwnd_)return;
  font_=CreateFontW(-15,0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,
                    CLIP_DEFAULT_PRECIS,DEFAULT_QUALITY,FIXED_PITCH|FF_MODERN,L"Consolas");
  create_controls();
  layout();
  ShowWindow(hwnd_,SW_SHOWNORMAL);
}
Win32AiDevWindow::~Win32AiDevWindow(){
  if(hwnd_)DestroyWindow(hwnd_);
  if(font_)DeleteObject(font_);
}

void Win32AiDevWindow::create_controls(){
  HINSTANCE instance=GetModuleHandleW(nullptr);
  info_=CreateWindowExW(WS_EX_CLIENTEDGE,L"EDIT",L"",
      WS_CHILD|WS_VISIBLE|WS_VSCROLL|ES_MULTILINE|ES_READONLY|ES_AUTOVSCROLL,
      0,0,10,10,hwnd_,(HMENU)100,instance,0);
  struct Entry { int id; const wchar_t* label; };
  const Entry entries[]={
    {PauseButton,L"Pause"},{StepButton,L"Step one tick"},
    {SlowerButton,L"Slower (-25%)"},{FasterButton,L"Faster (+25%)"},
    {Speed25Button,L"Speed 25%"},{Speed100Button,L"Speed 100%"},
    {Speed200Button,L"Speed 200%"},{Speed400Button,L"Speed 400%"},
    {CopyButton,L"Copy info"},{ExitButton,L"Exit preview"},
  };
  for(const Entry& entry:entries)
    buttons_[entry.id]=CreateWindowExW(0,L"BUTTON",entry.label,
        WS_CHILD|WS_VISIBLE|BS_PUSHBUTTON,0,0,10,10,hwnd_,
        (HMENU)(INT_PTR)entry.id,instance,0);
  if(font_){
    SendMessageW(info_,WM_SETFONT,(WPARAM)font_,TRUE);
    for(int id=PauseButton;id<=ExitButton;++id)SendMessageW(buttons_[id],WM_SETFONT,(WPARAM)font_,TRUE);
  }
}

void Win32AiDevWindow::layout(){
  if(!hwnd_||!info_)return;
  RECT client;
  GetClientRect(hwnd_,&client);
  int width=client.right-client.left,height=client.bottom-client.top;
  const int margin=8,button_width=150,gap=5,button_height=30;
  int info_width=width-button_width-3*margin;
  if(info_width<120)info_width=120;
  MoveWindow(info_,margin,margin,info_width,height-2*margin>40?height-2*margin:40,TRUE);
  int x=width-margin-button_width,y=margin;
  for(int id=PauseButton;id<=ExitButton;++id){
    MoveWindow(buttons_[id],x,y,button_width,button_height,TRUE);
    y+=button_height+gap;
  }
}

void Win32AiDevWindow::set_text(const std::string& text){
  if(!info_||text==text_)return;
  text_=text;
  int first=(int)SendMessageW(info_,EM_GETFIRSTVISIBLELINE,0,0);
  SetWindowTextW(info_,widen(text_).c_str());
  if(first>0)SendMessageW(info_,EM_LINESCROLL,0,first);
}

void Win32AiDevWindow::set_state(){
  // While the model is still loading there is nothing to control yet, so only
  // Copy and Exit stay enabled; the episode controls wait for the model.
  bool controls=!abandoned_&&!ended_&&!loading_;
  EnableWindow(buttons_[PauseButton],controls);
  EnableWindow(buttons_[StepButton],controls&&paused_);
  EnableWindow(buttons_[SlowerButton],controls);
  EnableWindow(buttons_[FasterButton],controls);
  EnableWindow(buttons_[Speed25Button],controls);
  EnableWindow(buttons_[Speed100Button],controls);
  EnableWindow(buttons_[Speed200Button],controls);
  EnableWindow(buttons_[Speed400Button],controls);
  EnableWindow(buttons_[CopyButton],TRUE);
  // Exit ends the current preview.  Keep it available while loading and after a
  // failure (the developer must be able to recover); only a normally finished
  // episode or an archived window leaves it disabled.
  EnableWindow(buttons_[ExitButton],!abandoned_&&(!ended_||fatal_));
  if(paused_!=shown_paused_){
    shown_paused_=paused_;
    SetWindowTextW(buttons_[PauseButton],paused_?L"Resume":L"Pause");
  }
}

void Win32AiDevWindow::refresh(const AiDevSnapshot& snapshot){
  if(!hwnd_)return;
  paused_=snapshot.paused;
  loading_=snapshot.loading;
  fatal_=snapshot.fatal;
  ended_=snapshot.completed||snapshot.failed||snapshot.ended;
  set_text(ai_dev_snapshot_text(snapshot));
  std::string title="Origamo AI";
  if(!snapshot.level_title.empty())title+=" - "+snapshot.level_title;
  if(!snapshot.model.empty())title+=" - "+snapshot.model;
  if(snapshot.loading)title+=" (loading)";
  if(title!=title_){title_=title;SetWindowTextW(hwnd_,widen(title_).c_str());}
  set_state();
}

void Win32AiDevWindow::abandon(){
  if(abandoned_)return;
  abandoned_=true;
  if(hwnd_&&info_)set_text(text_+"\r\n[episode ended - controls disabled]\r\n");
  set_state();
}

bool Win32AiDevWindow::take_command(AiDevCommand& command){
  if(commands_.empty())return false;
  command=commands_.front();
  commands_.pop_front();
  return true;
}

void Win32AiDevWindow::on_command(int id){
  if(abandoned_)return;
  switch(id){
    case PauseButton:commands_.push_back(AiDevCommand(AiDevCommandType::TogglePause,0));break;
    case StepButton:commands_.push_back(AiDevCommand(AiDevCommandType::Step,0));break;
    case SlowerButton:commands_.push_back(AiDevCommand(AiDevCommandType::SpeedDelta,-25));break;
    case FasterButton:commands_.push_back(AiDevCommand(AiDevCommandType::SpeedDelta,25));break;
    case Speed25Button:commands_.push_back(AiDevCommand(AiDevCommandType::SetSpeed,25));break;
    case Speed100Button:commands_.push_back(AiDevCommand(AiDevCommandType::SetSpeed,100));break;
    case Speed200Button:commands_.push_back(AiDevCommand(AiDevCommandType::SetSpeed,200));break;
    case Speed400Button:commands_.push_back(AiDevCommand(AiDevCommandType::SetSpeed,400));break;
    case CopyButton:copy_to_clipboard();break;
    case ExitButton:commands_.push_back(AiDevCommand(AiDevCommandType::ExitPreview,0));break;
    default:break;
  }
}

void Win32AiDevWindow::copy_to_clipboard(){
  if(text_.empty()||!OpenClipboard(hwnd_))return;
  EmptyClipboard();
  std::wstring wide=widen(text_);
  HGLOBAL memory=GlobalAlloc(GMEM_MOVEABLE,(wide.size()+1)*sizeof(wchar_t));
  if(memory){
    void* target=GlobalLock(memory);
    if(target){std::memcpy(target,wide.c_str(),(wide.size()+1)*sizeof(wchar_t));GlobalUnlock(memory);}
    if(!SetClipboardData(CF_UNICODETEXT,memory))GlobalFree(memory);
  }
  CloseClipboard();
}

LRESULT Win32AiDevWindow::handle(HWND h,UINT m,WPARAM w,LPARAM l){
  switch(m){
    case WM_COMMAND:
      if(HIWORD(w)==BN_CLICKED)on_command(LOWORD(w));
      return 0;
    case WM_SIZE:layout();return 0;
    case WM_GETMINMAXINFO:{
      MINMAXINFO* info=(MINMAXINFO*)l;
      info->ptMinTrackSize.x=420;info->ptMinTrackSize.y=380;
      return 0;
    }
    case WM_CLOSE:DestroyWindow(h);return 0;
    case WM_DESTROY:
      // Never PostQuitMessage here: this window is secondary and closing it
      // must not end the game.  Mark it dead so the controller drops it.
      hwnd_=nullptr;
      return 0;
    default:break;
  }
  return DefWindowProcW(h,m,w,l);
}

}  // namespace

LRESULT CALLBACK origamo_ai_dev_proc(HWND h,UINT m,WPARAM w,LPARAM l){
  if(m==WM_NCCREATE){
    CREATESTRUCTW* create=(CREATESTRUCTW*)l;
    SetWindowLongPtrW(h,GWLP_USERDATA,(LONG_PTR)create->lpCreateParams);
    return DefWindowProcW(h,m,w,l);
  }
  Win32AiDevWindow* self=(Win32AiDevWindow*)GetWindowLongPtrW(h,GWLP_USERDATA);
  if(self)return self->handle(h,m,w,l);
  return DefWindowProcW(h,m,w,l);
}

std::unique_ptr<AiDevWindow> create_win32_ai_dev_window(){
  return std::unique_ptr<AiDevWindow>(new Win32AiDevWindow());
}
