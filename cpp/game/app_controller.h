#pragma once
#include "game_session.h"
#include "ai_dev_window.h"
#include "settings_overlay.h"
#include "developer_console.h"
#include "hiscore_screen.h"
#include "final_ending.h"
#include <memory>
#include <vector>
struct AppIndexedPresentation {IndexedFrameView frame;IndexedPaletteOverride alternate;bool has_alternate=false;};
inline bool app_session_input_active(bool modal,bool console,bool ending){return !modal&&!console&&!ending;}
class AppController {
public:
 AppController(const PuzzleSessionOptions&,uint32_t seed,uint32_t background_seed,const AppSettings&,const std::vector<int>& scales,const PuzzleSession::TraceSink&);
 void set_audio_backend(AudioBackend*);
 // The host supplies a factory for the separate AI developer window.  When it
 // is unset (or a creation attempt fails) the AI preview falls back to the old
 // indexed overlay, so every platform keeps an inspection view.
 void set_ai_window_factory(AiDevWindowFactory factory);
 GameSession& session(){return *session_;}const AppSettings& settings()const{return settings_;}
 void key_down(const GameKey&,bool repeat=false);void text_input(char);void mouse_move(int,int);void left_click(bool,int,int,uint64_t=0);void right_click(bool,int,int);void mouse_wheel(int);
 // True when the F12 developer console owns keyboard/text input.
 bool console_active()const{return console_active_;}
 // Feeds clipboard text into the console input line (Ctrl+V in the console).
 // No-op unless the console is open.
 void paste_text(const std::string& text);
 GameCloseAction request_close();void update(double,double);AppIndexedPresentation render_indexed();
 bool session_input_active()const{return app_session_input_active(modal_!=0,console_active_,bool(ending_));}
 // The AI preview draws an indexed HUD overlay only when it has no separate
 // developer window; with a window the puzzle renders (enhanced) cleanly.
 bool enhanced_allowed()const{return session_input_active()&&!ai_overlay_needed();}
 bool take_resize_request(int&);bool take_title_request(std::string&);bool close_requested()const{return close_requested_;}
private:
 void open_settings();void open_hiscore();void close_ending();void request_title();
 void draw_ai_overlay(const IndexedPalette& palette);
 bool ai_overlay_needed()const{return session_->ai_active()&&!ai_window_used_;}
 void create_ai_window();void update_ai_windows();
 std::string root_;bool trace_=false;AppSettings settings_;AudioBackend*audio_=nullptr;std::unique_ptr<GameSession>session_;SettingsOverlay settings_overlay_;DeveloperConsole console_;HiscoreScreen hiscore_;std::unique_ptr<FinalEnding>ending_;int modal_=0;bool console_active_=false,close_requested_=false;double ending_acc_=0;int resize_request_=0;std::string title_request_;std::vector<uint8_t>ending_pixels_;IndexedPalette ending_palette_{};std::unique_ptr<BitmapFont>ai_font_;std::vector<uint8_t>ai_pixels_;AiDevWindowFactory ai_window_factory_;std::vector<std::unique_ptr<AiDevWindow>>ai_windows_;AiDevWindow*active_ai_window_=nullptr;bool ai_window_used_=false;
};
std::string game_screen_title(GameSessionScreen);
