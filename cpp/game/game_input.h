#pragma once

enum class GameKeyCode { Unknown,Character,Escape,Enter,Backspace,PageUp,PageDown,Left,Up,Right,Down,F1,F2,F12 };
struct GameKey { GameKey(GameKeyCode c=GameKeyCode::Unknown,unsigned ch=0):code(c),character(ch){}GameKeyCode code;unsigned character; };
enum class GameCloseAction { KeepRunning,CloseImmediately };
inline bool suppress_repeated_global_key(const GameKey& key,bool repeat){return repeat&&(key.code==GameKeyCode::F1||key.code==GameKeyCode::F2||key.code==GameKeyCode::F12);}

inline unsigned legacy_game_key(const GameKey& key){
  switch(key.code){
    case GameKeyCode::Character:return key.character;
    case GameKeyCode::Escape:return 27;
    case GameKeyCode::Enter:return 13;
    case GameKeyCode::Backspace:return 8;
    case GameKeyCode::PageUp:return 33;
    case GameKeyCode::PageDown:return 34;
    case GameKeyCode::Left:return 37;
    case GameKeyCode::Up:return 38;
    case GameKeyCode::Right:return 39;
    case GameKeyCode::Down:return 40;
    case GameKeyCode::F1:return 112;
    case GameKeyCode::F2:return 113;
    case GameKeyCode::F12:return 123;
    case GameKeyCode::Unknown:return 0;
  }
  return 0;
}
