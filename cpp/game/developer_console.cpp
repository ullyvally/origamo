#include "developer_console.h"
#include "custom_level.h"
#include "level_generator.h"
#include "navigation.h"
#include "resources.h"
#include <algorithm>
#include <cctype>
#include <fstream>
#include <random>
#include <sstream>
#include <vector>
#if defined(_WIN32)
#  define WIN32_LEAN_AND_MEAN
#  include <windows.h>
#else
#  include <dirent.h>
#  include <sys/stat.h>
#endif

namespace {
const size_t kHistoryLimit=20;
bool history_persistence_enabled=true;

std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}

bool all_digits(const std::string& token){
  if(token.empty())return false;
  for(char ch:token)if(ch<'0'||ch>'9')return false;
  return true;
}

// Accepts standard/easy/expert (case-insensitive) or the raw 0/1/2 index, so the
// `goto ... ai <model> [seed] [difficulty]` form can pin the difficulty a win
// was archived under.
bool parse_difficulty(const std::string& token,int& value){
  std::string lowered=token;
  for(char& ch:lowered)ch=char(std::tolower((unsigned char)ch));
  if(lowered=="standard"){value=0;return true;}
  if(lowered=="easy"){value=1;return true;}
  if(lowered=="expert"){value=2;return true;}
  if(token.size()==1&&token[0]>='0'&&token[0]<='2'){value=token[0]-'0';return true;}
  return false;
}

std::vector<std::string> split_ws(const std::string& text){
  std::vector<std::string> tokens;std::istringstream stream(text);std::string token;
  while(stream>>token){
    tokens.push_back(token);
  }
  return tokens;
}

static std::vector<LevelResource> build_level_catalog(const std::string& root){
  std::vector<LevelResource> out;
  for(unsigned i=0;i<113;++i) out.push_back(resolve_level_resource(root,i));
  const auto& custom=cached_custom_levels(root);
  for(const auto& c:custom) out.push_back(LevelResource{c.ordinal,c.title,std::string(),c.music_member});
  return out;
}

// Recursively collect directories that contain a model config.json.  The
// console reports model names exactly as the bridge resolves them.
#if !defined(_WIN32)
bool is_directory(const std::string& path){
  struct stat info;
  return stat(path.c_str(),&info)==0&&S_ISDIR(info.st_mode);
}
#endif

void scan_ai_models(const std::string& directory,const std::string& relative,std::vector<std::string>& models){
#if defined(_WIN32)
  WIN32_FIND_DATAA entry;
  HANDLE handle=FindFirstFileA((directory+"/*").c_str(),&entry);
  if(handle==INVALID_HANDLE_VALUE)return;
  do{
    std::string name=entry.cFileName;
    if(name=="."||name=="..")continue;
    std::string path=directory+"/"+name;
    bool folder=(entry.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY)!=0;
    std::string child=relative.empty()?name:relative+"/"+name;
    if(folder)scan_ai_models(path,child,models);
    else if(name=="config.json")models.push_back(relative);
  }while(FindNextFileA(handle,&entry));
  FindClose(handle);
#else
  DIR* handle=opendir(directory.c_str());
  if(!handle)return;
  while(struct dirent* entry=readdir(handle)){
    std::string name=entry->d_name;
    if(name=="."||name=="..")continue;
    std::string path=directory+"/"+name;
    std::string child=relative.empty()?name:relative+"/"+name;
    if(is_directory(path))scan_ai_models(path,child,models);
    else if(name=="config.json")models.push_back(relative);
  }
  closedir(handle);
#endif
}
}

DeveloperConsole::DeveloperConsole(const std::string&root,const std::string&ai_models_dir,
                                   const std::string&history_path)
  :root_(root),ai_models_dir_(ai_models_dir),
   history_path_(history_path.empty()?join(root,"console.log"):history_path),
   font_(load_dcl_file(join(root,"NTOPAZ11.FNP"))),pixels_(640*400){load_history();}

void DeveloperConsole::set_history_persistence(bool enabled){history_persistence_enabled=enabled;}

void DeveloperConsole::load_history(){
  history_.clear();history_index_=0;history_draft_.clear();
  if(!history_persistence_enabled||history_path_.empty())return;
  std::ifstream file(history_path_.c_str());
  std::string line;
  while(std::getline(file,line)){
    if(!line.empty()&&line.back()=='\r')line.pop_back();
    line=trim(line);
    if(line.empty())continue;
    history_.push_back(line);
    if(history_.size()>kHistoryLimit)history_.erase(history_.begin());
  }
  history_index_=history_.size();
}

void DeveloperConsole::save_history(){
  if(!history_persistence_enabled||history_path_.empty())return;
  std::ofstream file(history_path_.c_str(),std::ios::trunc);
  if(!file)return;
  for(std::size_t i=0;i<history_.size();++i)file<<history_[i]<<'\n';
}

void DeveloperConsole::remember_command(const std::string& command){
  if(command.empty())return;
  // Do not repeat the immediately previous command; shells normally collapse
  // that case, and it keeps the 20-entry file useful.
  if(history_.empty()||history_.back()!=command){
    history_.push_back(command);
    if(history_.size()>kHistoryLimit)history_.erase(history_.begin());
  }
  history_index_=history_.size();
  history_draft_.clear();
  save_history();
}

void DeveloperConsole::recall_history(int direction){
  if(history_.empty())return;
  if(history_index_>history_.size())history_index_=history_.size();
  if(direction<0){
    if(history_index_==history_.size())history_draft_=input_;
    if(history_index_>0)--history_index_;
    input_=history_[history_index_];
  }else if(direction>0&&history_index_<history_.size()){
    ++history_index_;
    input_=history_index_==history_.size()?history_draft_:history_[history_index_];
  }
  if(input_.size()>maximum_input_characters())input_.resize(maximum_input_characters());
  cursor_=input_.size();
}

GameplayState console_preview_gameplay(const std::string&root,unsigned player,unsigned ordinal,const PlayerPersistentState&persistent){
  PlayMode mode=persistent.selected_mode;
  const PersistentModeState&active=persistent.modes[unsigned(mode)];
  GameplayState state;
  if(ordinal<113){
    state=load_original_gameplay_state(root,player,ordinal);
  }else{
    state=load_original_gameplay_state(root,player,14);
    state.selected_level=uint16_t(ordinal);
    state.level_title="Custom";
    const auto& custom=cached_custom_levels(root);
    if(const CustomLevelInfo* info=find_custom_level(custom,ordinal)) state.level_title=info->title;
    state.statistics={};
  }
  state.mode=mode;
  state.difficulty=active.difficulty==Difficulty::Unset?Difficulty::Standard:active.difficulty;
  state.score=active.score;
  state.lives=persistent.lives;
  return state;
}

std::string DeveloperConsole::trim(const std::string&s){size_t a=0,b=s.size();while(a<b&&std::isspace((unsigned char)s[a]))++a;while(b>a&&std::isspace((unsigned char)s[b-1]))--b;return s.substr(a,b-a);}
std::string DeveloperConsole::lower(const std::string&s){std::string r=s;std::transform(r.begin(),r.end(),r.begin(),[](unsigned char c){return char(std::tolower(c));});return r;}
uint8_t DeveloperConsole::nearest(const std::array<std::array<uint8_t,3>,256>&p,int r,int g,int b){unsigned best=~0u,index=0;for(unsigned i=0;i<256;++i){int dr=int(p[i][0])-r,dg=int(p[i][1])-g,db=int(p[i][2])-b;unsigned d=unsigned(dr*dr+dg*dg+db*db);if(d<best){best=d;index=i;}}return uint8_t(index);}
void DeveloperConsole::append(const std::string&s){lines_.push_back(s);if(lines_.size()>scrollback_limit())lines_.erase(lines_.begin(),lines_.begin()+(lines_.size()-scrollback_limit()));scroll_offset_=0;}
std::string DeveloperConsole::clipped(const std::string&s,int available,bool keep_end)const{std::string r=s;while(!r.empty()&&font_.text_width(r)>available){if(keep_end)r.erase(r.begin());else r.pop_back();}return r;}
void DeveloperConsole::character(char ch){
  if(ch<32||ch>126||input_.size()>=maximum_input_characters())return;
  if(cursor_>input_.size())cursor_=input_.size();
  input_.insert(input_.begin()+std::string::difference_type(cursor_),ch);
  ++cursor_;
}
void DeveloperConsole::paste(const std::string& text){for(char ch:text)character(ch);}
size_t DeveloperConsole::visible_line_count()const{int prompt_y=y()+height()-font_.height()-9;return size_t(std::max(1,(prompt_y-(y()+9))/(font_.height()+2)));}
size_t DeveloperConsole::maximum_scroll_offset()const{size_t visible=visible_line_count();return lines_.size()>visible?lines_.size()-visible:0;}
void DeveloperConsole::scroll_lines(int lines){if(lines>0)scroll_offset_=std::min(maximum_scroll_offset(),scroll_offset_+size_t(lines));else if(lines<0){size_t amount=size_t(-lines);scroll_offset_=scroll_offset_>amount?scroll_offset_-amount:0;}}
void DeveloperConsole::mouse_wheel(int steps){scroll_lines(steps*3);}
void DeveloperConsole::left_click(int px,int py){const int top=y()+8,bottom=y()+height()-font_.height()-16;if(px<x()+width()-14||px>=x()+width()-4||py<top||py>bottom)return;size_t maximum=maximum_scroll_offset();scroll_offset_=maximum?size_t((static_cast<long long>(maximum)*(bottom-py))/(bottom-top)):0;}
void DeveloperConsole::key_down(unsigned key){
  if(key==8){if(cursor_>0&&!input_.empty()){input_.erase(cursor_-1,1);--cursor_;}return;}
  if(key==13){execute();return;}
  if(key==27||key==123){close_requested_=true;return;}
  if(key==37){if(cursor_>0)--cursor_;return;}
  if(key==39){if(cursor_<input_.size())++cursor_;return;}
  if(key==38){recall_history(-1);return;}
  if(key==40){recall_history(1);return;}
  if(key==33){scroll_lines(int(visible_line_count()));return;}
  if(key==34)scroll_lines(-int(visible_line_count()));
}
void DeveloperConsole::execute(){
  std::string command=trim(input_);input_.clear();cursor_=0;scroll_offset_=0;
  if(command.empty()){history_index_=history_.size();history_draft_.clear();return;}
  remember_command(command);
  std::string lc=lower(command);
  if(lc=="help"||lc=="info"){
    append("help / info        show console commands (Ctrl+V pastes, left/right edit, up/down history)");
    append("levels             list level ordinals and names");
    append("goto <level|ordinal>  run a level");
    append("goto random [fill] [groups]  generate and run a level");
    append("goto <level> ai <model> [seed] [difficulty]  watch an AI model play");
    append("                   (starts the local AI bridge automatically if needed)");
    append("list ai            list available AI models");
    append("view end           show final animation");
    return;
  }
  if(lc=="levels"){
    auto catalog=build_level_catalog(root_);
    for(const auto& e:catalog){std::ostringstream line;line<<e.ordinal<<"  "<<e.title;append(line.str());}
    return;
  }
  if(lc=="list ai"){
    if(ai_models_dir_.empty()){append("AI models directory is not configured (use --ai-models)");return;}
    std::vector<std::string> models;scan_ai_models(ai_models_dir_,"",models);
    std::sort(models.begin(),models.end());models.erase(std::unique(models.begin(),models.end()),models.end());
    if(models.empty()){append("No AI models found in "+ai_models_dir_);return;}
    append("AI models ("+ai_models_dir_+"):");
    for(std::size_t i=0;i<models.size();++i)append("  "+models[i]);
    return;
  }
  if(lc=="list"){append("Usage: list ai");return;}
  if(lc=="goto random"||(lc.size()>11&&lc.compare(0,12,"goto random ")==0)){
    std::string rest=trim(command.substr(11));
    std::vector<std::string> tokens=split_ws(rest);
    if(tokens.size()>2){append("Usage: goto random [fill_rate] [total_groups]");return;}
    std::random_device device;std::mt19937 rng(device());
    int fill=5+int(rng()%81),groups=1+int(rng()%6);
    if(!tokens.empty()){
      if(!all_digits(tokens[0])||tokens[0].size()>2){append("Usage: goto random [fill_rate] [total_groups]");return;}
      fill=std::stoi(tokens[0]);
      if(fill<5||fill>85){append("fill_rate must be in [5, 85]");return;}
    }
    if(tokens.size()>1){
      if(!all_digits(tokens[1])||tokens[1].size()>1){append("Usage: goto random [fill_rate] [total_groups]");return;}
      groups=std::stoi(tokens[1]);
      if(groups<1||groups>6){append("total_groups must be in [1, 6]");return;}
    }
    LevelGenerateOptions options;options.seed=device();options.fill_percent=fill;options.groups=groups;
    GeneratedLevel generated=generate_level(options);
    unsigned ordinal=append_generated_custom_level(root_,generated);
    std::ostringstream line;line<<"Generated level "<<ordinal<<": "<<generated.name
      <<" fill="<<generated.fill_percent<<"% groups="<<generated.group_count
      <<" seed="<<generated.seed;
    append(line.str());
    level_request_=int(ordinal);ai_requested_=false;close_requested_=true;return;
  }
  if(lc=="goto"){append("Usage: goto <level name> [ai <model>]");return;}
  if(lc.size()>4&&lc.substr(0,4)=="goto"&&std::isspace((unsigned char)lc[4])){
    std::string rest=trim(command.substr(4)),name,model;
    bool use_ai=false;
    if(!rest.empty()&&rest.front()=='"'){
      std::size_t close=rest.find('"',1);
      if(close==std::string::npos){append("Usage: goto <level name> [ai <model>]");return;}
      name=rest.substr(1,close-1);
      std::string after=trim(rest.substr(close+1));
      if(!after.empty()){
        std::string lower_after=lower(after);
        if(lower_after.size()>2&&lower_after.substr(0,2)=="ai"&&std::isspace((unsigned char)lower_after[2]))use_ai=true;
        else{append("Usage: goto <level name> [ai <model>]");return;}
        model=trim(after.substr(2));
      }
    }else{
      // A bare ordinal number is a level selector too: `goto 62` is the same as
      // `goto Wise Men`.  It may still be followed by the ` ai <model>` form.
      std::size_t digits=0;while(digits<rest.size()&&rest[digits]>='0'&&rest[digits]<='9')++digits;
      if(digits>0&&(digits==rest.size()||std::isspace((unsigned char)rest[digits]))){
        name=rest.substr(0,digits);
        std::string after=trim(rest.substr(digits));
        if(!after.empty()){
          std::string lower_after=lower(after);
          if(lower_after.size()<2||lower_after.substr(0,2)!="ai"||(lower_after.size()>2&&!std::isspace((unsigned char)lower_after[2]))){append("Usage: goto <level name> [ai <model>]");return;}
          use_ai=true;model=trim(after.substr(2));
        }
      }else{
      // Only treat " ai " as a separator when the text before it is exactly a
      // real level title, so titles that merely contain the word cannot be
      // misparsed.  Ordinary goto still keeps the user's exact spacing.
      std::string lowered=lower(rest);
      std::size_t best=0;
      auto catalog=build_level_catalog(root_);
      for(const auto& e:catalog){
        std::string title=e.title,lowered_title=lower(title);
        if(lowered.size()<=lowered_title.size()||lowered.compare(0,lowered_title.size(),lowered_title)!=0)continue;
        if(!std::isspace((unsigned char)lowered[lowered_title.size()]))continue;
        std::string remainder=trim(rest.substr(lowered_title.size())),lowered_remainder=lower(remainder);
        if(lowered_remainder.size()<2||lowered_remainder.substr(0,2)!="ai")continue;
        if(lowered_remainder.size()>2&&!std::isspace((unsigned char)lowered_remainder[2]))continue;
        if(!use_ai||lowered_title.size()>best){name=title;model=trim(remainder.substr(2));use_ai=true;best=lowered_title.size();}
      }
      if(!use_ai)name=rest;
      }
    }
    if(name.size()>=2&&name.front()=='"'&&name.back()=='"')name=name.substr(1,name.size()-2);
    if(name.empty()){append("Usage: goto <level name> [ai <model>]");return;}
    if(use_ai&&model.empty()){append("Usage: goto <level name> ai <model>");return;}
    long long ai_seed=-1;int ai_difficulty=-1;
    if(use_ai){
      // `<model>` carries any trailing `[seed] [difficulty]`; model names never
      // contain spaces, so splitting on whitespace is unambiguous.  The first
      // optional token is a numeric seed (or a difficulty name when no seed is
      // given); the second is the difficulty.
      std::vector<std::string> tokens=split_ws(model);
      if(tokens.empty()){append("Usage: goto <level name> ai <model>");return;}
      static const char* usage="Usage: goto <level name> ai <model> [seed] [difficulty]";
      model=tokens[0];
      if(tokens.size()>=2){
        if(all_digits(tokens[1])){if(tokens[1].size()>18){append(usage);return;}ai_seed=std::stoll(tokens[1]);}
        else if(parse_difficulty(tokens[1],ai_difficulty)){if(tokens.size()>2){append(usage);return;}}
        else{append(usage);return;}
      }
      if(tokens.size()>=3&&!parse_difficulty(tokens[2],ai_difficulty)){append(usage);return;}
      if(tokens.size()>3){append(usage);return;}
    }
    int ordinal=-1;
    auto catalog=build_level_catalog(root_);
    if(all_digits(name)){
      if(name.size()<=4){
        long long value=std::stoll(name);
        for(const auto& e:catalog)if(e.ordinal==value){ordinal=int(e.ordinal);break;}
      }
    }else{
      std::string wanted=lower(name);
      for(const auto& e:catalog)if(lower(e.title)==wanted){ordinal=int(e.ordinal);break;}
    }
    if(ordinal<0){append("Level not found: "+name);return;}
    level_request_=ordinal;ai_requested_=use_ai;ai_model_=use_ai?model:std::string();
    ai_seed_=use_ai?ai_seed:-1;ai_difficulty_=use_ai?ai_difficulty:-1;
    close_requested_=true;return;
  }
  if(lc=="view"||(lc.size()>4&&lc.substr(0,4)=="view"&&std::isspace((unsigned char)lc[4]))){
    if(lower(trim(command.substr(4)))=="end"){ending_request_=true;close_requested_=true;}
    else append("Command not found: view");
    return;
  }
  append("Command not found: "+command);
}
void DeveloperConsole::tick(double seconds){cursor_elapsed_+=seconds;if(cursor_elapsed_>=.5){cursor_elapsed_=0;cursor_visible_=!cursor_visible_;}}
void DeveloperConsole::render(const std::vector<uint8_t>&base,const std::array<std::array<uint8_t,3>,256>&pal){pixels_=base;palette_=pal;uint8_t dark=nearest(pal,28,30,32),inner=nearest(pal,75,78,82),light=nearest(pal,220,220,220),text=nearest(pal,238,238,238);for(int yy=y();yy<y()+height();++yy)std::fill(pixels_.begin()+yy*640+x(),pixels_.begin()+yy*640+x()+width(),dark);for(int xx=x();xx<x()+width();++xx){pixels_[y()*640+xx]=pixels_[(y()+height()-1)*640+xx]=light;pixels_[(y()+2)*640+xx]=pixels_[(y()+height()-3)*640+xx]=inner;}for(int yy=y();yy<y()+height();++yy){pixels_[yy*640+x()]=pixels_[yy*640+x()+width()-1]=light;pixels_[yy*640+x()+2]=pixels_[yy*640+x()+width()-3]=inner;}const int left=x()+10,prompt_y=y()+height()-font_.height()-9,available=width()-32;size_t visible=visible_line_count(),end=lines_.size()>scroll_offset_?lines_.size()-scroll_offset_:0,start=end>visible?end-visible:0;int yy=y()+9;for(size_t i=start;i<end;++i,yy+=font_.height()+2)font_.draw(pixels_,640,400,left,yy,clipped(lines_[i],available,false),text);const int track_x=x()+width()-11,track_top=y()+8,track_bottom=prompt_y-7,track_height=track_bottom-track_top+1;for(int sy=track_top;sy<=track_bottom;++sy)for(int sx=track_x;sx<track_x+6;++sx)pixels_[sy*640+sx]=inner;size_t maximum=maximum_scroll_offset();int thumb_height=maximum?std::max(8,int((static_cast<long long>(track_height)*visible)/lines_.size())):track_height,travel=track_height-thumb_height,thumb_top=track_top+(maximum?int((static_cast<long long>(travel)*(maximum-scroll_offset_))/maximum):0);for(int sy=thumb_top;sy<thumb_top+thumb_height;++sy)for(int sx=track_x;sx<track_x+6;++sx)pixels_[sy*640+sx]=light;const std::string prompt="> ";font_.draw(pixels_,640,400,left,prompt_y,prompt,text);const int input_left=left+font_.text_width(prompt),field_width=std::max(1,available-font_.text_width(prompt)),caret_width=std::max(1,font_.glyph_width('_')),text_fit=std::max(1,field_width-caret_width);const size_t caret=std::min(cursor_,input_.size());size_t view=0;while(view<caret&&font_.text_width(input_.substr(view,caret-view))>text_fit)++view;std::string command=input_.substr(view);while(!command.empty()&&font_.text_width(command)>text_fit)command.pop_back();font_.draw(pixels_,640,400,input_left,prompt_y,command,text);if(cursor_visible_)font_.draw(pixels_,640,400,input_left+font_.text_width(command.substr(0,std::min(caret-view,command.size()))),prompt_y,"_",text);}
