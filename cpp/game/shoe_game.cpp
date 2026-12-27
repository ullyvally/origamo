#include "shoe_game.h"
#include <algorithm>
#include <fstream>
#include <iostream>
#include <stdexcept>

namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
constexpr int kMainBeltY=0x158;       // FUN_12dc_08ae/0918
constexpr int kMainStopX=0x0f;       // FUN_12dc_077c
constexpr int kSpawnX=0x28a;         // FUN_12dc_0918
constexpr int kDumpX=0x1e0;          // FUN_12dc_00d6
constexpr int kDumpY=0x104;
constexpr int kDumpExitX=0x281;      // FUN_12dc_077c
constexpr int kShoeMovement=1;        // ordinal 14, difficulty-adjusted DS:9b6c
constexpr int kShoeSpacing=80;        // TUNE.DAT ordinal 14 DS:ada8
}

ShoeGame::ShoeGame(const std::string&r,uint32_t seed,uint8_t k,bool tr,bool ta,bool ts,int wr,bool tp,bool fp,bool td,bool tl,const SoundEventSink&sink,const GameplayState*initial):font_(load_dcl_file(join(r,"NTOPAZ11.FNP"))),framebuffer_(640*400),sound_sink_(sink),gameplay_state_(initial?*initial:load_original_gameplay_state(r,0,14)),panel_state_(gameplay_state_),rng_(seed),key_(k),trace_(tr),trace_accept_(ta),trace_state_(ts),trace_palette_(tp),freeze_palette_(fp),trace_dump_(td),trace_loss_(tl),watch_record_(wr){
  Archive itm(join(r,"GL00_ITM.000")),cep0(join(r,"GL00_CEP.000")),cep1(join(r,"GL00_CEP.001")),cep9(join(r,"GL00_CEP.009")),ctr(join(r,"GL00_CTR.000")),ledarc(join(r,"GL00_CEP.008")),uiarc(join(r,"GL00_CEP.007")),puzarc(join(r,"GL00_PUZ.000")),pal(join(r,"GL00_PAL.000"));
  items_=make_runtime(load_itm(itm,"SHOE.ITM")); if(items_.size()!=126)throw std::runtime_error("SHOE.ITM must contain 126 records");
  penalty_=adjusted_score_value(load_tune_score(join(r,"TUNE.DAT"),14),gameplay_state_.difficulty);score_=gameplay_state_.score;
  palette_=load_palette(pal,"GAME.PAL");
  conveyor_edge_=CepBundle(uiarc.load("FUDGE.CEP")).image("fudge");
  dump_rail_=CepBundle(puzarc.load("PUZ.CEP")).image("1");
  CepBundle leds(ledarc.load("LEDS.CEP")); const char* dn[]={"zero","one","two","three","four","five","six","seven","eight","nine"};
  for(int i=0;i<10;++i)digits_[i]=leds.image(dn[i]);
  for(int i=0;i<4;++i)border_[i]=CepBundle(cep0.load("BORDER"+std::to_string(i)+".CEP")).image("1");
  for(int i=0;i<3;++i)background_[i]=CepBundle(cep0.load("BUDDHA2"+std::to_string(i)+".CEP")).image("1");
  CepBundle out(cep9.load("OUTLINES.CEP")); for(int g=0;g<6;++g)for(int n=0;n<5;++n)outlines_[g*5+n]=out.image(std::to_string(g+1)+"-"+std::to_string(n+1));
  CepBundle crystal(cep1.load("CRYSTAL.CEP"));for(int n=0;n<5;++n)crystals_[n]=crystal.image(std::to_string(n));
  CepBundle pieces(cep9.load("PIECES.CEP"));
  // DS:2b16 order is gameplay identity, not alphabetical: type 1 is c,d,a,b.
  const char* piece_keys[]={"1-a","1-b","1-c","1-d","2-c","2-d","2-a","2-b","3-a","3-b","3-c","3-d","4-a","4-b","4-c","4-d","5-a","5-b","5-c","5-d","6-a","6-b","6-c","6-d","7-a","7-b","7-c","7-d"};
  for(int n=0;n<28;++n){moving_keys_[n]=piece_keys[n];moving_images_[n]=pieces.image(piece_keys[n]);}
  CepBundle purple(ctr.load("PURPLE.CEP")); const char* pk[]={"1","2","4","3"}; for(int n=0;n<4;++n){moving_keys_[n]=std::string("PURPLE:")+pk[n];moving_images_[n]=purple.image(pk[n]);}
  if(watch_record_>=0&&size_t(watch_record_)<items_.size())std::cerr<<"record-state index="<<watch_record_<<" old="<<items_[watch_record_].field_08<<" new="<<items_[watch_record_].field_08<<" cause=runtime-initialization action=0\n";
  if(trace_dump_)std::cerr<<"dump-static BORDER2.CEP:1 at=(0,200) opaque order=0 BORDER3.CEP:1 at=(0,300) opaque order=0 BUDDHA22.CEP:1 at=(0,200) keyed-255 order=1 PUZ.CEP:1 at=(461,292) keyed-255 order=2 FUDGE.CEP:fudge at=(626,323) keyed-255 order=foreground clip=(0,0,640,400)\n";
  if(trace_)std::cerr<<"ui-panel mode="<<unsigned(gameplay_state_.mode)<<" player="<<gameplay_state_.player_name<<" level="<<gameplay_state_.level_title<<" score="<<gameplay_state_.score<<"\n";
  render();
}
uint32_t ShoeGame::rng_step(uint32_t&s){s=s*0x343fdu+0x269ec3u;return(s>>16)&0x7fffu;}
void ShoeGame::cycle_palette(std::array<std::array<uint8_t,3>,256>&p,unsigned amount){
  // ORIGAMOU 1000:0018..0059: rotate entries 1..15 right once per unit;
  // entry 0 is written to the DAC too, but is not moved in memory.
  while(amount--){auto last=p[15];for(int i=15;i>1;--i)p[i]=p[i-1];p[1]=last;}
}
void ShoeGame::animate_palette(unsigned amount){if(freeze_palette_)return;auto first=palette_[1],last=palette_[15];cycle_palette(palette_,amount);if(trace_palette_)std::cerr<<"palette tick="<<tick_number_<<" caseD_1="<<amount<<" indices=1..15 before-first="<<unsigned(first[0])<<","<<unsigned(first[1])<<","<<unsigned(first[2])<<" before-last="<<unsigned(last[0])<<","<<unsigned(last[1])<<","<<unsigned(last[2])<<" after-first="<<unsigned(palette_[1][0])<<","<<unsigned(palette_[1][1])<<","<<unsigned(palette_[1][2])<<" after-last="<<unsigned(palette_[15][0])<<","<<unsigned(palette_[15][1])<<","<<unsigned(palette_[15][2])<<"\n";}
bool ShoeGame::blocked_belt_loss(const std::array<MovingObject,49>&objects){bool moving_inside=false,stopped_outside=false;for(const auto&o:objects)if(o.active&&o.y==kMainBeltY){if(!o.stationary&&o.x<0x280)moving_inside=true;if(o.stationary&&o.x>0x280)stopped_outside=true;}return stopped_outside&&!moving_inside;}
uint32_t ShoeGame::random15(){return rng_step(rng_);}
const Image&ShoeGame::moving_image(unsigned t,unsigned s)const{return moving_images_.at(t*4+s);}
int ShoeGame::allocate_moving(){for(size_t i=0;i<moving_.size();++i)if(!moving_[i].active){pool_high_water_=std::max(pool_high_water_,unsigned(i+1));return int(i);}throw std::runtime_error("moving-object pool exceeded recovered 49-entry bound");}
void ShoeGame::sound_event(unsigned event,const char*source){sound_events_.push_back(event);if(sound_sink_)sound_sink_(event,source);}
void ShoeGame::queue_dialog(const std::string&text){dialog_messages_.push_back(text);if(trace_)std::cerr<<"ui-dialog text=\""<<text<<"\"\n";}
void ShoeGame::dismiss_dialog(){if(dialog_messages_.empty())return;dialog_messages_.erase(dialog_messages_.begin());if(dialog_messages_.empty()&&(completed_||failed_))outcome_acknowledged_=true;}
void ShoeGame::request_exit(){if(dialog_active()||completed_||failed_)return;exit_prompt_=true;queue_dialog("Do you want to exit?");}
bool ShoeGame::dialog_key(unsigned key){if(!dialog_active())return false;if(exit_prompt_){if(key=='Y'||key=='y'){dialog_messages_.clear();exit_prompt_=false;exited_=true;outcome_acknowledged_=true;return true;}if(key=='N'||key=='n'){dialog_messages_.clear();exit_prompt_=false;}return false;}if(key==13||key==27)dismiss_dialog();return false;}
void ShoeGame::dialog_mouse(bool left){if(!dialog_active()||exit_prompt_)return;(void)left;dismiss_dialog();}
void ShoeGame::trigger_loss(const char*reason){if(failed_)return;failed_=true;int old=gameplay_state_.score;uint16_t old_lives=gameplay_state_.lives;apply_failure(gameplay_state_,int16_t(penalty_));score_=gameplay_state_.score;if(gameplay_state_.mode!=PlayMode::Random){panel_state_=gameplay_state_;panel_state_.lives=old_lives;}sound_event(9);if(std::string(reason)=="dump-count>=50")queue_dialog("You've dumped 50 pieces.");queue_dialog("You lost!  "+std::to_string(penalty_)+" points will be deducted from your score!");if(gameplay_state_.mode==PlayMode::Adventure)queue_dialog(gameplay_state_.lives<1?"You are out of lives!":"You lose one life!");if(trace_loss_){unsigned active=0;for(const auto&o:moving_)if(o.active)++active;std::cerr<<"loss tick="<<tick_number_<<" condition="<<reason<<" active="<<active<<" pool-high-water="<<pool_high_water_<<" countdown="<<countdown_<<" dumped="<<dumped_count_<<" state=0->-1 penalty="<<penalty_<<" score="<<old<<"->"<<score_<<" belt=";for(size_t i=0;i<moving_.size();++i)if(moving_[i].active&&moving_[i].y==kMainBeltY)std::cerr<<i<<":"<<moving_[i].x<<","<<moving_[i].y<<","<<(moving_[i].stationary?"still":"moving")<<";";std::cerr<<"\n";}}
void ShoeGame::spawn(){
  int i=allocate_moving(); if(i<0)return; auto&o=moving_[i]; bool reinsert=queued_type_>=0;
  o=MovingObject();o.active=true;o.type=reinsert?unsigned(queued_type_):random15()%7;queued_type_=-1;o.x=kSpawnX;o.y=kMainBeltY;
  // Exact 0918 cadence: selected image width, difficulty shift (none for SHOE), plus TUNE SPACING.
  countdown_=moving_image(o.type,0).width+kShoeSpacing;
  if(trace_&&reinsert)std::cerr<<"main-belt-reinsert index="<<i<<" type="<<o.type<<" selector=0 x=650 y=344\n";
  if(trace_)std::cerr<<"spawn index="<<i<<" type="<<o.type<<" selector=0 x=650 y=344\n";
}
int ShoeGame::hit_moving(int x,int y,bool strict)const{
  for(size_t i=0;i<moving_.size();++i){const auto&o=moving_[i];if(!o.active)continue;const Image&im=moving_image(o.type,o.selector);
    if(x<o.x||x>=o.x+im.width||y<o.y||y>=o.y+im.height)continue;
    unsigned q=kActionTable[o.type][o.selector][x>o.x+32?1:0];
    bool hit=!strict?(q>=1&&q<=5):(q==1||q==2||q==5||(q==4&&y<o.y+16)||(q==3&&y>=o.y+16));
    if(hit)return int(i);
  }return -1;
}
bool ShoeGame::movement_blocked(const MovingObject&o)const{
  unsigned q=kActionTable[o.type][o.selector][0];int x=o.x-1;
  if(q==1||q==3||q==4){if(hit_moving(x,o.y,true)>=0)return true;return hit_moving(x,o.y+30,true)>=0;}
  if(q==2)return hit_moving(x,o.y+30,true)>=0;
  if(q==5)return hit_moving(x,o.y,true)>=0;
  return true;
}
void ShoeGame::tick(){
  if(completed_||failed_)return;
  ++tick_number_;
  if(--countdown_<1)spawn();
  // FUN_12dc_09d4 calls FUN_1000_05f8 once per loop, after 0918. The
  // standalone SHOE host uses difficulty 0, hence caseD_1 parameter 1.
  animate_palette(1);
  // FUN_12dc_077c calls 0730 before advancing each record. A stationary
  // off-screen entrant with no moving on-screen belt record is immediate loss.
  if(blocked_belt_loss(moving_))trigger_loss("FUN_12dc_0730 blocked-spawn");
  for(auto&o:moving_)if(o.active){
    if(o.y!=kMainBeltY){o.x+=kShoeMovement;if(trace_dump_){const Image&im=moving_image(o.type,o.selector);std::cerr<<"dump-draw index="<<(&o-&moving_[0])<<" type="<<o.type<<" selector="<<o.selector<<" key="<<moving_key(o.type,o.selector)<<" logical=("<<o.x<<","<<o.y<<") image="<<im.width<<"x"<<im.height<<" origin=("<<im.origin_x<<","<<im.origin_y<<") draw=("<<(o.x-im.origin_x)<<","<<(o.y-im.origin_y)<<") clip=(0,0,640,400) order=moving lifecycle=1\n";}if(o.x>=kDumpExitX){queued_type_=int(o.type);o.active=false;++dumped_count_;sound_event(7);if(trace_)std::cerr<<"dump-exit type="<<o.type<<"\n";if(dumped_count_>=50)trigger_loss("dump-count>=50");}continue;}
    if(o.x>=kMainStopX&&!movement_blocked(o))o.x-=kShoeMovement;
  }
  // FUN_1000_05f8 sets +0e from equality with the previous registered coordinates.
  for(auto&o:moving_)if(o.active){o.stationary=(o.x==o.previous_x&&o.y==o.previous_y);o.previous_x=o.x;o.previous_y=o.y;}
}
void ShoeGame::mouse_move(int x,int y){mouse_x_=x;mouse_y_=y;}
SnapPoint ShoeGame::canonical_snap(unsigned n,unsigned type,unsigned selector)const{const RuntimeItem&r=items_.at(n);const Image&outline=outlines_.at(r.field_02*5+r.field_00);const Image&moving=moving_image(type,selector);return snap_placement(r,outline.origin_x,outline.origin_y,moving.origin_x,moving.origin_y);}
bool ShoeGame::dump_occupied()const{for(const auto&o:moving_)if(o.active&&o.y!=kMainBeltY)return true;return false;}
void ShoeGame::diagnostic_complete_group(uint16_t group){std::vector<uint16_t>old(items_.size());ActionResult a;a.accepted=true;for(size_t i=0;i<items_.size();++i){old[i]=items_[i].field_08;if(items_[i].active()&&items_[i].field_02==group){items_[i].field_08=uint16_t(items_[i].field_00+1);if(a.matched.empty())a.matched.push_back(unsigned(i));}}if(a.matched.empty())throw std::runtime_error("diagnostic group has no active records");process_post_action(a,old,0,0);}
std::vector<unsigned> ShoeGame::retire_belt_records(){
  std::vector<unsigned> out;
  // FUN_12dc_0190 and 12dc:05c0..05db: up to ten active y=344 records,
  // repeatedly choosing the least x strictly below 0x244, enter state 0x45.
  for(unsigned count=0;count<10;++count){int found=-1,best=0x244;for(size_t i=0;i<moving_.size();++i)if(moving_[i].active&&moving_[i].y==kMainBeltY&&moving_[i].x<best){best=moving_[i].x;found=int(i);}if(found<0)break;moving_[found].active=false;out.push_back(unsigned(found));}
  return out;
}
void ShoeGame::process_post_action(const ActionResult&a,const std::vector<uint16_t>&old,unsigned outer,unsigned inner){
  GroupResult groups=evaluate_action_groups(items_,a.matched);
  if(trace_state_){std::cerr<<"action #"<<action_number_<<" selected="<<outer<<"/"<<inner<<" key="<<moving_key(outer,inner)<<" matched=";for(unsigned n:a.matched)std::cerr<<n<<",";std::cerr<<"\n";
    for(size_t i=0;i<items_.size();++i)if(old[i]!=items_[i].field_08)std::cerr<<" record-state index="<<i<<" old="<<old[i]<<" new="<<items_[i].field_08<<" cause=FUN_12dc_01c4-query action="<<action_number_<<" outer="<<outer<<" inner="<<inner<<"\n";
  }
  for(uint16_t group:groups.touched){bool done=std::find(groups.completed.begin(),groups.completed.end(),group)!=groups.completed.end();if(trace_state_)std::cerr<<" touched-group="<<group<<" complete="<<(done?"yes":"no")<<"\n";if(!done)continue;
    unsigned registrations=0;for(size_t index=0;index<items_.size();++index){const auto&r=items_[index];if(r.active()&&r.field_02==group){DrawRegistration d;d.outline=true;d.image=r.field_00;const Image&im=crystals_.at(d.image);d.x=r.x-im.origin_x;d.y=r.y-im.origin_y;dynamic_draws_.push_back(d);++registrations;if(trace_state_)std::cerr<<" completed-render group="<<group<<" record="<<index<<" old=placed-piece new=CRYSTAL:"<<r.field_00<<" source=CRYSTAL.CEP x="<<d.x<<" y="<<d.y<<" renderer=registered-keyed order="<<(dynamic_draws_.size()-1)<<"\n";}}
    sound_event(3);std::vector<unsigned> retired=retire_belt_records();if(trace_state_){std::cerr<<" group-redraw registrations="<<registrations<<" global-complete="<<(groups.global_complete?"yes":"no")<<" retired=";for(unsigned n:retired)std::cerr<<n<<",";std::cerr<<"\n";}
  }
  completed_=groups.global_complete;if(completed_){int old=gameplay_state_.score;int16_t master_bonus=int16_t(gameplay_state_.statistics.total_seconds);apply_success(gameplay_state_,uint16_t(elapsed_seconds_),int16_t(penalty_));score_=gameplay_state_.score;panel_state_=gameplay_state_;sound_event(10);queue_dialog("Congratulations!  You've earned "+std::to_string(penalty_)+" points.");if(gameplay_state_.mode==PlayMode::Master&&master_bonus>0)queue_dialog("You receive a bonus of "+std::to_string(master_bonus)+" for beating the average time!");if(trace_)std::cerr<<"score old="<<old<<" delta="<<(score_-old)<<" new="<<score_<<" elapsed="<<elapsed_seconds_<<" average="<<gameplay_state_.statistics.average_seconds<<" top="<<gameplay_state_.statistics.top_seconds<<"\n";}
  if(watch_record_>=0&&size_t(watch_record_)<items_.size())std::cerr<<"record-state index="<<watch_record_<<" old="<<old[watch_record_]<<" new="<<items_[watch_record_].field_08<<" cause=action-final action="<<action_number_<<"\n";
}
void ShoeGame::left_click(int x,int y){
  if(completed_||failed_)return;
  mouse_move(x,y);
  if(!selected_.active){int i=hit_moving(x,y,false);if(i>=0&&moving_[i].y==kMainBeltY){selected_.active=true;selected_.type=moving_[i].type;selected_.selector=moving_[i].selector;moving_[i].active=false;sound_event(8);if(trace_)std::cerr<<"select index="<<i<<" type="<<selected_.type<<"\n";}else sound_event(5);return;}
  // Exact 01c4 comparisons: x>0x1df and 0xa9<y<0x146.
  if(x>0x1df&&y>0xa9&&y<0x146){if(!dump_occupied()){int i=allocate_moving();auto&o=moving_[i];o=MovingObject();o.active=true;o.dumped=true;o.x=kDumpX;o.y=kDumpY;o.type=selected_.type;o.selector=selected_.selector;while(moving_image(o.type,o.selector).height>32){sound_event(6);o.selector=(o.selector+1)%4;}selected_.active=false;sound_event(4);if(trace_)std::cerr<<"dump-enter index="<<i<<" type="<<o.type<<" selector="<<o.selector<<" x=480 y=260\n";}return;}
  const Image&im=moving_image(selected_.type,selected_.selector);SnapPoint origin=action_origin(x,y,im.width,im.height);int qx=origin.x,qy=origin.y;
  std::vector<uint16_t> old(items_.size());for(size_t i=0;i<items_.size();++i)old[i]=items_[i].field_08;
  if(trace_accept_)std::cerr<<"accept-attempt mouse=("<<x<<","<<y<<") type="<<selected_.type<<" selector="<<selected_.selector<<" image="<<im.width<<"x"<<im.height<<" origin=("<<im.origin_x<<","<<im.origin_y<<") action-origin=("<<qx<<","<<qy<<")\n";
  ++action_number_;if(watch_record_>=0&&size_t(watch_record_)<items_.size())std::cerr<<"record-state index="<<watch_record_<<" old="<<items_[watch_record_].field_08<<" new="<<items_[watch_record_].field_08<<" cause=action-before action="<<action_number_<<"\n";
  ActionResult a=apply_action_with_sound(items_,selected_.type,selected_.selector,qx,qy,[this](unsigned event,const char*source){sound_event(event,source);},trace_accept_?&std::cerr:nullptr);
  if(trace_){std::cerr<<"action outer="<<selected_.type<<" inner="<<selected_.selector<<" accepted="<<a.accepted<<"\n";for(size_t i=0;i<items_.size();++i)if(old[i]!=items_[i].field_08)std::cerr<<" mutation record="<<i<<" old="<<old[i]<<" new="<<items_[i].field_08<<"\n";}
  if(a.accepted){SnapPoint snap=canonical_snap(a.matched.front(),selected_.type,selected_.selector);DrawRegistration d;d.image=selected_.type*4+selected_.selector;d.x=snap.x;d.y=snap.y;dynamic_draws_.push_back(d);if(trace_||trace_accept_)std::cerr<<"redraw snap x="<<snap.x<<" y="<<snap.y<<" record="<<a.matched.front()<<"\n";unsigned outer=selected_.type,inner=selected_.selector;selected_.active=false;process_post_action(a,old,outer,inner);}else{if(watch_record_>=0&&size_t(watch_record_)<items_.size())std::cerr<<"record-state index="<<watch_record_<<" old="<<old[watch_record_]<<" new="<<items_[watch_record_].field_08<<" cause=action-rejected action="<<action_number_<<"\n";}
}
void ShoeGame::right_click(){if(!selected_.active||completed_||failed_)return;sound_event(6);unsigned old=selected_.selector;selected_.selector=(selected_.selector+1)%4;if(trace_)std::cerr<<"selector "<<old<<" -> "<<selected_.selector<<"\n";}
void ShoeGame::blit(const Image&im,int x,int y,int key){for(int sy=0;sy<im.height;++sy)for(int sx=0;sx<im.width;++sx){int dx=x+sx,dy=y+sy;if(dx<0||dx>=640||dy<0||dy>=400)continue;uint8_t p=im.pixels[sy*im.width+sx];if(key<0||p!=key)framebuffer_[dy*640+dx]=p;}}
void ShoeGame::render_static(unsigned background_bands,bool include_gameplay_static){
  std::fill(framebuffer_.begin(),framebuffer_.end(),0);
  for(int i=0;i<4;++i)blit(border_[i],0,i*100,-1);
  for(unsigned i=0;i<std::min(background_bands,3u);++i)blit(background_[i],0,int(i)*100,key_);
  if(!include_gameplay_static)return;
  // ORIGAMOU 1000:0517..0574: BORDER, then BUDDHA bands, then PUZ.CEP key 1.
  // FUN_1a94_0e3c supplies color-key 255 semantics; the call site is (461,292).
  blit(dump_rail_,0x1cd,0x124,255);
  render_gameplay_panel(framebuffer_,font_,panel_state_);
  for(auto&r:items_)if(r.active()){unsigned n=r.field_02*5+r.field_00;if(n>=30)throw std::runtime_error("SHOE outline slot out of range");auto&im=outlines_[n];blit(im,r.x-im.origin_x,r.y-im.origin_y,255);}
}
void ShoeGame::render(){
  render_static(3,true);
  // Draw-manager registration order is semantic: accepted colored pieces are
  // appended first; completion then appends DS:9bba[field_00] CRYSTAL images over the group.
  for(const auto&d:dynamic_draws_)blit(d.outline?crystals_.at(d.image):moving_images_.at(d.image),d.x,d.y,255);
  for(auto&o:moving_)if(o.active){auto&im=moving_image(o.type,o.selector);blit(im,o.x-im.origin_x,o.y-im.origin_y,255);}
  if(selected_.active){auto&im=moving_image(selected_.type,selected_.selector);blit(im,mouse_x_-(im.width>>1)-im.origin_x,mouse_y_-(im.height>>1)-im.origin_y,255);}
  // FUN_1000_05f8 registers this after moving objects, so it occludes the right belt edge.
  blit(conveyor_edge_,626,323,255);
  unsigned h=(elapsed_seconds_/3600)%10,m=(elapsed_seconds_/60)%60,sec=elapsed_seconds_%60;const int tx[5]={494,525,549,579,603};const unsigned tv[5]={h,m/10,m%10,sec/10,sec%10};for(int i=0;i<5;++i)blit(digits_[tv[i]],tx[i],36,255);
  if(dialog_active())render_gameplay_dialog(framebuffer_,font_,dialog_messages_.front(),exit_prompt_);
}
void ShoeGame::dump_state()const{std::cout<<"ordinal=14 ITM=SHOE.ITM records="<<items_.size()<<" active="<<std::count_if(items_.begin(),items_.end(),[](const RuntimeItem&r){return r.active();})<<" countdown="<<countdown_<<" dump="<<(dump_occupied()?"occupied":"empty")<<" elapsed="<<elapsed_seconds_<<"\n";}
void ShoeGame::write_ppm(const std::string&p)const{std::ofstream f(p,std::ios::binary);if(!f)throw std::runtime_error("cannot write "+p);f<<"P6\n640 400\n255\n";for(uint8_t n:framebuffer_){auto c=palette_[n];f.write((char*)c.data(),3);}}
void ShoeGame::write_static_stages(const std::string&p){
  const char* names[]={"border-only","border-buddha20","border-buddha20-21","border-buddha20-22","final-static"};
  for(unsigned stage=0;stage<5;++stage){render_static(stage<4?stage:3,stage==4);write_ppm(p+"-"+names[stage]+".ppm");}
  render();
}
