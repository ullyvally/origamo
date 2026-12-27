#include "puzzle_game.h"
#include <algorithm>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <sstream>

namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
constexpr int kMainBeltY=0x158;       // FUN_12dc_08ae/0918
constexpr int kMainStopX=0x0f;       // FUN_12dc_077c
constexpr int kSpawnX=0x28a;         // FUN_12dc_0918
constexpr int kDumpX=0x1e0;          // FUN_12dc_00d6
constexpr int kDumpY=0x104;
constexpr int kDumpExitX=0x281;      // FUN_12dc_077c
}

PuzzleGame::PuzzleGame(const std::string&r,const LevelDefinition&d,const GameplayState&state,uint32_t seed,uint8_t k,bool tr,bool ta,bool ts,int wr,bool tp,bool fp,bool td,bool tl,const SoundEventSink&sink,PerformanceTrace*performance):definition_(d),root_(r),font_(load_dcl_file(join(r,"NTOPAZ11.FNP"))),framebuffer_(640*400),sound_sink_(sink),performance_(performance),gameplay_state_(state),panel_state_(state),key_(k),trace_(tr),trace_accept_(ta),trace_state_(ts),trace_palette_(tp),freeze_palette_(fp),trace_dump_(td),trace_loss_(tl),watch_record_(wr){
  Archive itm(join(r,"GL00_ITM.000")),cep0(join(r,"GL00_CEP.000")),cep1(join(r,"GL00_CEP.001")),cep9(join(r,"GL00_CEP.009")),ctr(join(r,"GL00_CTR.000")),ledarc(join(r,"GL00_CEP.008")),uiarc(join(r,"GL00_CEP.007")),puzarc(join(r,"GL00_PUZ.000")),pal(join(r,"GL00_PAL.000"));
  std::vector<RuntimeItem> initial_items;
  if(definition_.custom) initial_items=definition_.custom_items;
  else initial_items=make_runtime(load_itm(itm,definition_.itm_member));
  gameplay_state_.selected_level=uint16_t(definition_.ordinal);gameplay_state_.level_title=definition_.title;panel_state_=gameplay_state_;penalty_=adjusted_score_value(definition_.score,gameplay_state_.difficulty);score_=gameplay_state_.score;
  palette_=load_palette(pal,"GAME.PAL");
  conveyor_edge_=CepBundle(uiarc.load("FUDGE.CEP")).image("fudge");
  dump_rail_=CepBundle(puzarc.load("PUZ.CEP")).image("1");
  CepBundle leds(ledarc.load("LEDS.CEP")); const char* dn[]={"zero","one","two","three","four","five","six","seven","eight","nine"};
  for(int i=0;i<10;++i)digits_[i]=leds.image(dn[i]);
  for(int i=0;i<4;++i)border_[i]=CepBundle(cep0.load("BORDER"+std::to_string(i)+".CEP")).image("1");
  for(int i=0;i<3;++i){std::string name=definition_.background_members()[i];bool loaded=false;for(int archive=0;archive<16&&!loaded;++archive){std::ostringstream path;path<<"GL00_CEP.";path.width(3);path.fill('0');path<<archive;try{background_[i]=CepBundle(Archive(join(r,path.str())).load(name)).image("1");loaded=true;}catch(const std::runtime_error&){} }if(!loaded)throw std::runtime_error("missing background "+name);}
  CepBundle out(cep9.load("OUTLINES.CEP")); for(int g=0;g<6;++g)for(int n=0;n<5;++n)outlines_[g*5+n]=out.image(std::to_string(g+1)+"-"+std::to_string(n+1));
  CepBundle crystal(cep1.load("CRYSTAL.CEP"));for(int n=0;n<5;++n)crystals_[n]=crystal.image(std::to_string(n));
  CepBundle pieces(cep9.load("PIECES.CEP"));
  // DS:2b16 order is gameplay identity, not alphabetical: type 1 is c,d,a,b.
  const char* piece_keys[]={"1-a","1-b","1-c","1-d","2-c","2-d","2-a","2-b","3-a","3-b","3-c","3-d","4-a","4-b","4-c","4-d","5-a","5-b","5-c","5-d","6-a","6-b","6-c","6-d","7-a","7-b","7-c","7-d"};
  for(int n=0;n<28;++n){moving_keys_[n]=piece_keys[n];moving_images_[n]=pieces.image(piece_keys[n]);}
  CepBundle purple(ctr.load("PURPLE.CEP")); const char* pk[]={"1","2","4","3"}; for(int n=0;n<4;++n){moving_keys_[n]=std::string("PURPLE:")+pk[n];moving_images_[n]=purple.image(pk[n]);}
  for(unsigned n=0;n<28;++n){const Image&im=moving_images_[n];auto&g=piece_geometry_[n];g.width=im.width;g.height=im.height;g.origin_x=im.origin_x;g.origin_y=im.origin_y;g.opaque.resize(im.pixels.size());for(size_t p=0;p<im.pixels.size();++p)g.opaque[p]=im.pixels[p]!=key_;}
  runtime_.reset(definition_,initial_items,&piece_geometry_,seed);
  if(watch_record_>=0&&size_t(watch_record_)<runtime_.state().items.size())std::cerr<<"record-state index="<<watch_record_<<" old="<<runtime_.state().items[watch_record_].field_08<<" new="<<runtime_.state().items[watch_record_].field_08<<" cause=runtime-initialization action=0\n";
  if(trace_dump_)std::cerr<<"dump-static graphics-setup="<<definition_.graphics_setup<<" background2="<<definition_.background_members()[2]<<" PUZ.CEP:1 at=(461,292) FUDGE.CEP:fudge at=(626,323)\n";
  if(trace_)std::cerr<<"ui-panel mode="<<unsigned(gameplay_state_.mode)<<" player="<<gameplay_state_.player_name<<" level="<<gameplay_state_.level_title<<" score="<<gameplay_state_.score<<"\n";
  render();
}
uint32_t PuzzleGame::rng_step(uint32_t&s){return puzzle_rng_step(s);}
void PuzzleGame::cycle_palette(std::array<std::array<uint8_t,3>,256>&p,unsigned amount){
  // ORIGAMOU 1000:0018..0059: rotate entries 1..15 right once per unit;
  // entry 0 is written to the DAC too, but is not moved in memory.
  while(amount--){auto last=p[15];for(int i=15;i>1;--i)p[i]=p[i-1];p[1]=last;}
}
void PuzzleGame::animate_palette(unsigned amount){if(freeze_palette_)return;auto first=palette_[1],last=palette_[15];cycle_palette(palette_,amount);if(trace_palette_)std::cerr<<"palette tick="<<runtime_.state().ticks<<" caseD_1="<<amount<<" indices=1..15 before-first="<<unsigned(first[0])<<","<<unsigned(first[1])<<","<<unsigned(first[2])<<" before-last="<<unsigned(last[0])<<","<<unsigned(last[1])<<","<<unsigned(last[2])<<" after-first="<<unsigned(palette_[1][0])<<","<<unsigned(palette_[1][1])<<","<<unsigned(palette_[1][2])<<" after-last="<<unsigned(palette_[15][0])<<","<<unsigned(palette_[15][1])<<","<<unsigned(palette_[15][2])<<"\n";}
bool PuzzleGame::blocked_belt_loss(const std::array<PuzzleMovingObject,49>&objects){bool moving_inside=false,stopped_outside=false;for(const auto&o:objects)if(o.active&&o.y==kMainBeltY){if(!o.stationary&&o.x<0x280)moving_inside=true;if(o.stationary&&o.x>0x280)stopped_outside=true;}return stopped_outside&&!moving_inside;}
bool PuzzleGame::image_pixel_opaque(const Image&im,int anchor_x,int anchor_y,int x,int y,uint8_t transparent_index){int sx=x-(anchor_x-im.origin_x),sy=y-(anchor_y-im.origin_y);return sx>=0&&sx<im.width&&sy>=0&&sy<im.height&&im.pixels[size_t(sy)*im.width+sx]!=transparent_index;}
void PuzzleGame::sound_event(unsigned event,const char*source){sound_events_.push_back(event);if(sound_sink_){bool measure=performance_&&performance_->enabled()&&performance_click_id_;PerformanceTrace::Clock::time_point start;if(measure)start=PerformanceTrace::Clock::now();sound_sink_(event,source);if(measure)performance_->add_click_phase(performance_click_id_,"sound",std::chrono::duration<double,std::milli>(PerformanceTrace::Clock::now()-start).count());}}
void PuzzleGame::queue_dialog(const std::string&text){dialog_messages_.push_back(text);if(trace_)std::cerr<<"ui-dialog text=\""<<text<<"\"\n";}
void PuzzleGame::dismiss_dialog(){if(dialog_messages_.empty())return;dialog_messages_.erase(dialog_messages_.begin());if(dialog_messages_.empty()&&(completed()||failed()))outcome_acknowledged_=true;}
void PuzzleGame::request_exit(){if(dialog_active()||completed()||failed())return;exit_prompt_=true;queue_dialog("Do you want to exit?");}
bool PuzzleGame::dialog_key(unsigned key){if(!dialog_active())return false;if(exit_prompt_){if(key=='Y'||key=='y'){dialog_messages_.clear();exit_prompt_=false;exited_=true;outcome_acknowledged_=true;return true;}if(key=='N'||key=='n'){dialog_messages_.clear();exit_prompt_=false;}return false;}if(key==13||key==27)dismiss_dialog();return false;}
void PuzzleGame::dialog_mouse(bool left){if(!dialog_active()||exit_prompt_)return;(void)left;dismiss_dialog();}
void PuzzleGame::trigger_loss(const char*reason){int old=gameplay_state_.score;uint16_t old_lives=gameplay_state_.lives,tries=gameplay_state_.random_tries;apply_failure(gameplay_state_,int16_t(penalty_));score_=gameplay_state_.score;if(gameplay_state_.mode!=PlayMode::Random){panel_state_=gameplay_state_;panel_state_.lives=old_lives;}if(std::string(reason)=="dump-count>=50")queue_dialog("You've dumped 50 pieces.");if(gameplay_state_.mode==PlayMode::Random)for(const auto&m:random_outcome_messages(root_,false,tries,runtime_.state().rng))queue_dialog(m);queue_dialog("You lost!  "+std::to_string(penalty_)+" points will be deducted from your score!");if(gameplay_state_.mode==PlayMode::Adventure)queue_dialog(gameplay_state_.lives<1?"You are out of lives!":"You lose one life!");if(trace_loss_)std::cerr<<"loss tick="<<runtime_.state().ticks<<" condition="<<reason<<" active-pool-high-water="<<runtime_.state().pool_high_water<<" countdown="<<runtime_.state().countdown<<" dumped="<<runtime_.state().dumped<<" score="<<old<<"->"<<score_<<"\n";}
const Image&PuzzleGame::moving_image(unsigned t,unsigned selector)const{return moving_images_.at(t*4+selector);}
void PuzzleGame::tick(){if(completed()||failed())return;PuzzleTransition transition=runtime_.tick();animate_palette(unsigned(definition_.movement));for(unsigned i=0;i<transition.sound_count;++i)sound_event(transition.sounds[i]);if(transition.loss!=PuzzleLossReason::None)trigger_loss(transition.loss==PuzzleLossReason::DumpLimit?"dump-count>=50":"FUN_12dc_0730 blocked-spawn");}
void PuzzleGame::mouse_move(int x,int y){mouse_x_=x;mouse_y_=y;}
SnapPoint PuzzleGame::canonical_snap(unsigned n,unsigned type,unsigned selector)const{const RuntimeItem&r=runtime_.state().items.at(n);const Image&outline=outlines_.at(r.field_02*5+r.field_00);const Image&moving=moving_image(type,selector);return snap_placement(r,outline.origin_x,outline.origin_y,moving.origin_x,moving.origin_y);}
bool PuzzleGame::dump_occupied()const{return runtime_.dump_occupied();}
void PuzzleGame::diagnostic_complete_group(uint16_t group){std::vector<uint16_t>old(runtime_.state().items.size());for(size_t i=0;i<old.size();++i)old[i]=runtime_.state().items[i].field_08;PuzzleTransition transition=runtime_.diagnostic_complete_group(group);process_transition(transition,old,0);}
void PuzzleGame::process_transition(const PuzzleTransition&t,const std::vector<uint16_t>&old,uint64_t performance_click_id){
 if(performance_&&performance_->enabled()&&t.click==PuzzleClickKind::PlacementAccepted)performance_->classify_click(performance_click_id,PerformanceTrace::ClickType::AcceptedPlacement,!t.groups.completed.empty(),t.groups.global_complete);
 if(trace_state_&&t.action.accepted){std::cerr<<"action #"<<action_number_<<" selected="<<t.piece_type<<"/"<<t.piece_orientation<<" key="<<moving_key(t.piece_type,t.piece_orientation)<<" matched=";for(unsigned n:t.action.matched)std::cerr<<n<<",";std::cerr<<"\n";for(size_t i=0;i<runtime_.state().items.size();++i)if(old[i]!=runtime_.state().items[i].field_08)std::cerr<<" record-state index="<<i<<" old="<<old[i]<<" new="<<runtime_.state().items[i].field_08<<" cause=FUN_12dc_01c4-query action="<<action_number_<<"\n";}
 if(t.click==PuzzleClickKind::PlacementAccepted){SnapPoint snap=canonical_snap(t.action.matched.front(),t.piece_type,t.piece_orientation);DrawRegistration d;d.image=t.piece_type*4+t.piece_orientation;d.x=snap.x;d.y=snap.y;dynamic_draws_.push_back(d);}
 for(uint16_t group:t.groups.completed)for(const auto&r:runtime_.state().items)if(r.active()&&r.field_02==group){DrawRegistration d;d.outline=true;d.image=r.field_00;const Image&im=crystals_.at(d.image);d.x=r.x-im.origin_x;d.y=r.y-im.origin_y;dynamic_draws_.push_back(d);}
 for(unsigned i=0;i<t.sound_count;++i){const char*source=t.sound_sources[i]==PuzzleSoundSource::PlacementPrequery?"placement-prequery":t.sound_sources[i]==PuzzleSoundSource::PlacementAccepted?"placement-accepted":t.sound_sources[i]==PuzzleSoundSource::PlacementRejected?"placement-rejected":"gameplay";sound_event(t.sounds[i],source);}
 if(t.groups.global_complete){int old_score=gameplay_state_.score;uint16_t tries=gameplay_state_.random_tries;int16_t master_bonus=int16_t(gameplay_state_.statistics.total_seconds);apply_success(gameplay_state_,uint16_t(elapsed_seconds_),int16_t(penalty_));score_=gameplay_state_.score;panel_state_=gameplay_state_;if(gameplay_state_.mode==PlayMode::Random)for(const auto&m:random_outcome_messages(root_,true,tries,runtime_.state().rng))queue_dialog(m);queue_dialog("Congratulations!  You've earned "+std::to_string(penalty_)+" points.");if(gameplay_state_.mode==PlayMode::Master&&master_bonus>0)queue_dialog("You receive a bonus of "+std::to_string(master_bonus)+" for beating the average time!");if(trace_)std::cerr<<"score old="<<old_score<<" delta="<<(score_-old_score)<<" new="<<score_<<"\n";}
}
void PuzzleGame::left_click(int x,int y,uint64_t click_id){bool measure=performance_&&performance_->enabled()&&click_id;auto started=PerformanceTrace::Clock::now();performance_click_id_=click_id;mouse_move(x,y);std::vector<uint16_t>old(runtime_.state().items.size());for(size_t i=0;i<old.size();++i)old[i]=runtime_.state().items[i].field_08;if(runtime_.state().selected)++action_number_;PuzzleTransition transition=runtime_.left_click(x,y);last_click_kind_=transition.click;if(measure){if(transition.click==PuzzleClickKind::Pickup)performance_->classify_click(click_id,PerformanceTrace::ClickType::Pickup);else if(transition.click==PuzzleClickKind::Dump)performance_->classify_click(click_id,PerformanceTrace::ClickType::Dump);else if(transition.click==PuzzleClickKind::PlacementRejected)performance_->classify_click(click_id,PerformanceTrace::ClickType::RejectedPlacement);else if(transition.click!=PuzzleClickKind::PlacementAccepted)performance_->classify_click(click_id,PerformanceTrace::ClickType::Other);}process_transition(transition,old,click_id);if(measure)performance_->add_click_phase(click_id,"left-click",std::chrono::duration<double,std::milli>(PerformanceTrace::Clock::now()-started).count());performance_click_id_=0;}
void PuzzleGame::right_click(){PuzzleTransition transition=runtime_.right_click();last_click_kind_=transition.click;for(unsigned i=0;i<transition.sound_count;++i)sound_event(transition.sounds[i]);}
bool PuzzleGame::ai_place_position(unsigned object_id,unsigned anchor,int&x,int&y)const{
  // Mirrors SimulationInstance::semantic_step PLACE: align the selected piece
  // to one logical 2x2 corner of the target so a real left click reproduces the
  // same placement attempt the trained policy made in the simulator.
  if(!runtime_.state().selected||object_id>=runtime_.state().items.size()||anchor>3)return false;
  const RuntimeItem& r=runtime_.state().items[object_id];
  if(!r.active())return false;
  const PuzzlePieceGeometry& g=piece_geometry_.at(runtime_.state().selected_type*4+runtime_.state().selected_orientation);
  static const int dx[4]={0,32,0,32},dy[4]={0,0,32,32};
  x=r.x-dx[anchor]+(g.width>>1);y=r.y-dy[anchor]+(g.height>>1);return true;
}
void PuzzleGame::blit(const Image&im,int x,int y,int key){bool measure=performance_&&performance_->enabled();PerformanceTrace::Clock::time_point start;if(measure)start=PerformanceTrace::Clock::now();for(int sy=0;sy<im.height;++sy)for(int sx=0;sx<im.width;++sx){int dx=x+sx,dy=y+sy;if(dx<0||dx>=640||dy<0||dy>=400)continue;uint8_t p=im.pixels[sy*im.width+sx];if(key<0||p!=key){(*render_target_)[dy*640+dx]=p;if(coverage_target_)(*coverage_target_)[dy*640+dx]=255;}}if(measure)performance_->record_blit(size_t(im.width)*im.height,std::chrono::duration<double,std::milli>(PerformanceTrace::Clock::now()-start).count());}
void PuzzleGame::render_static(unsigned background_bands,bool include_gameplay_static){
  std::fill(render_target_->begin(),render_target_->end(),0);
  for(int i=0;i<4;++i)blit(border_[i],0,i*100,-1);
  for(unsigned i=0;i<std::min(background_bands,3u);++i)blit(background_[i],0,int(i)*100,key_);
  if(!include_gameplay_static)return;
  render_gameplay_foreground();
}
void PuzzleGame::render_gameplay_foreground(){
  // ORIGAMOU 1000:0517..0574: BORDER, then setup-selected bands, then PUZ.CEP key 1.
  // FUN_1a94_0e3c supplies color-key 255 semantics; the call site is (461,292).
  blit(dump_rail_,0x1cd,0x124,255);
  render_gameplay_panel(*render_target_,font_,panel_state_,coverage_target_);
  for(auto&r:runtime_.state().items)if(r.active()){unsigned n=r.field_02*5+r.field_00;if(n>=30)throw std::runtime_error("active ITM image slot out of range");auto&im=outlines_[n];blit(im,r.x-im.origin_x,r.y-im.origin_y,255);}
}
void PuzzleGame::render_dynamic_foreground(){
  // Draw-manager registration order is semantic: accepted colored pieces are
  // appended first; completion then appends DS:9bba[field_00] CRYSTAL images over the group.
  for(const auto&d:dynamic_draws_)blit(d.outline?crystals_.at(d.image):moving_images_.at(d.image),d.x,d.y,255);
  for(auto&o:runtime_.state().moving)if(o.active){auto&im=moving_image(o.type,o.selector);blit(im,o.x-im.origin_x,o.y-im.origin_y,255);}
  if(runtime_.state().selected){auto&im=moving_image(runtime_.state().selected_type,runtime_.state().selected_orientation);blit(im,mouse_x_-(im.width>>1)-im.origin_x,mouse_y_-(im.height>>1)-im.origin_y,255);}
  // FUN_1000_05f8 registers this after moving objects, so it occludes the right belt edge.
  blit(conveyor_edge_,626,323,255);
  unsigned h=(elapsed_seconds_/3600)%10,m=(elapsed_seconds_/60)%60,sec=elapsed_seconds_%60;const int tx[5]={494,525,549,579,603};const unsigned tv[5]={h,m/10,m%10,sec/10,sec%10};for(int i=0;i<5;++i)blit(digits_[tv[i]],tx[i],36,255);
  if(dialog_active())render_gameplay_dialog(*render_target_,font_,dialog_messages_.front(),exit_prompt_,0,coverage_target_);
}
void PuzzleGame::render(){
  render_target_=&framebuffer_;coverage_target_=nullptr;render_static(3,true);render_dynamic_foreground();
}
EnhancedPuzzleLayers PuzzleGame::render_enhanced_layers(const BackgroundRect&rect){
  EnhancedPuzzleLayers layers;layers.rect=rect;layers.base.resize(640*400);layers.foreground.assign(640*400,0);layers.foreground_alpha.assign(640*400,0);
  render_target_=&layers.base;coverage_target_=nullptr;render_static(3,false);
  render_target_=&layers.foreground;coverage_target_=&layers.foreground_alpha;render_gameplay_foreground();render_dynamic_foreground();
  render_target_=&framebuffer_;coverage_target_=nullptr;return layers;
}
void PuzzleGame::dump_state()const{std::cout<<"ordinal="<<definition_.ordinal<<" ITM="<<definition_.itm_member<<" records="<<runtime_.state().items.size()<<" active="<<std::count_if(runtime_.state().items.begin(),runtime_.state().items.end(),[](const RuntimeItem&r){return r.active();})<<" countdown="<<runtime_.state().countdown<<" dump="<<(dump_occupied()?"occupied":"empty")<<" elapsed="<<elapsed_seconds_<<"\n";}
void PuzzleGame::write_ppm(const std::string&p)const{std::ofstream f(p,std::ios::binary);if(!f)throw std::runtime_error("cannot write "+p);f<<"P6\n640 400\n255\n";for(uint8_t n:framebuffer_){auto c=palette_[n];f.write((char*)c.data(),3);}}
void PuzzleGame::write_static_stages(const std::string&p){
  const char* names[]={"border-only","border-background0","border-background0-1","border-background0-2","final-static"};
  for(unsigned stage=0;stage<5;++stage){render_static(stage<4?stage:3,stage==4);write_ppm(p+"-"+names[stage]+".ppm");}
  render();
}
