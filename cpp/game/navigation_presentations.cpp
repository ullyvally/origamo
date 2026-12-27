#include "navigation_presentations.h"
#include <map>
#include <stdexcept>

namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
NavigationPresentationFrame frame(const std::string&root,const std::string&archive,const std::string&member,const std::string&key,int x,int y){NavigationPresentationFrame f;f.key=key;f.image=CepBundle(Archive(join(root,archive)).load(member)).image(key);f.x=x;f.y=y;return f;}
NavigationPresentationDefinition make(const std::string&root,int event,int source,int target,QuestTextId text_id,const char*message,const char*archive,const char*member,const std::vector<std::string>&keys,int x,int y,int extra,int wait,NavigationPresentationPattern pattern,bool restore){NavigationPresentationDefinition d;d.event_id=event;d.story_source=source;d.unlock_target=target;d.quest_text_id=text_id;d.message=text_id==QuestTextId::None?message:quest_text_english(text_id);d.archive=archive;d.member=member;d.extra_height=extra;d.wait_argument=wait;d.pattern=pattern;d.restores_resume=restore;for(const auto&k:keys)d.frames.push_back(frame(root,archive,member,k,x,y));if(!d.frames.empty())d.initial_layers.push_back(0);return d;}
}

uint32_t navigation_presentation_rng_step(uint32_t&s){s=s*0x343fdu+0x269ec3u;return (s>>16)&0x7fffu;}
const NavigationPresentationDefinition* find_event_presentation(const std::vector<NavigationPresentationDefinition>&v,int id){for(const auto&d:v)if(d.event_id==id)return &d;return nullptr;}
const NavigationPresentationDefinition* find_story_presentation(const std::vector<NavigationPresentationDefinition>&v,int source){for(const auto&d:v)if(d.story_source==source)return &d;return nullptr;}

std::vector<NavigationPresentationDefinition> load_navigation_presentations(const std::string&root){
  static std::map<std::string,std::vector<NavigationPresentationDefinition>> cache;auto found=cache.find(root);if(found!=cache.end())return found->second;
  std::vector<NavigationPresentationDefinition> v;
  auto add=[&](NavigationPresentationDefinition d){v.push_back(std::move(d));};
  const std::vector<std::string> skull_cycle={"1","1","1","1","2","2","3","3","4","4","5","5","6","6","7","7","8","8","9","9"};std::vector<std::string> skull_keys;for(int repeat=0;repeat<3;++repeat)skull_keys.insert(skull_keys.end(),skull_cycle.begin(),skull_cycle.end());skull_keys.push_back("1");
  auto d=make(root,10,-1,-1,QuestTextId::AskHajiFuture,nullptr,"GL00_CEP.007","future.cep",{"1","2","3","4","5","6","7","8","9","11"},270,205,0x37,20,NavigationPresentationPattern::SequenceLoop,true);d.initial_layers.clear();add(d);
  d=make(root,8,-1,-1,QuestTextId::SpiritsPassage,nullptr,"GL00_CEP.000","burial.cep",{"t1","t2","th1","th2","th3","th4","th5","tm1","tm2","tm3","tm4","tm5","tm6","tn4","tn3","tn2","tn1","t2h5","t2h6","t2h7","t2h1","t2h2","t2h3","t2h4","t2m1","t2m2","t2m3","t2m4","t2m6","t2m5","t2h4","t2h3","t2h2","t2h1","t2h7","t2h6","t2h5"},270,195,0x4b,15,NavigationPresentationPattern::BurialRandom,true);d.frames[1].x=330;d.initial_layers={0,1};add(d);
  d=make(root,3,-1,-1,QuestTextId::MadHatterTea,nullptr,"GL00_CEP.012","sydney.cep",{"1","2","3"},270,195,0x5f,20,NavigationPresentationPattern::SequenceLoop,true);d.initial_layers.clear();d.clear_x=290;d.clear_y=195;d.clear_width=40;d.clear_height=50;add(d);
  d=make(root,7,-1,-1,QuestTextId::HajiNoFood,nullptr,"GL00_CEP.007","haji.cep",{"1","2","1","2","1","2","3"},285,195,0x37,25,NavigationPresentationPattern::SequenceLoop,false);d.initial_layers.clear();d.clear_x=285;d.clear_y=216;d.clear_width=50;d.clear_height=12;add(d);
  d=make(root,4,-1,-1,QuestTextId::SkullRequired,nullptr,"GL00_CEP.013","tut.cep",{"tut","m1","m2","m3","m4","m5","m6","e1","e2","e3","e4"},270,205,0x4b,10,NavigationPresentationPattern::TutRandom,true);for(unsigned i=1;i<d.frames.size();++i){d.frames[i].x+=d.frames[i].image.origin_x;d.frames[i].y+=d.frames[i].image.origin_y;d.frames[i].image.origin_x=d.frames[i].image.origin_y=0;}add(d);
  d=make(root,5,-1,-1,QuestTextId::BlindWarning,nullptr,"GL00_CEP.011","skullm.cep",skull_keys,270,205,0x4b,10,NavigationPresentationPattern::SequenceHold,true);add(d);
  d=make(root,6,-1,-1,QuestTextId::SpiritFromPast,nullptr,"GL00_CEP.008","indian.cep",{"1","2","3","4","5"},270,193,0x37,10,NavigationPresentationPattern::SequenceHold,true);d.frames[2].y=190;d.frames[3].y=189;d.frames[4].x=268;d.frames[4].y=189;d.initial_iterations=10;d.subsequent_iterations=4;d.clear_x=270;d.clear_y=187;d.clear_width=96;d.clear_height=64;add(d);
  d=make(root,2,-1,-1,QuestTextId::OrbRequired,nullptr,"GL00_PSW.000","CEL.CEP",{"1","3","2","4"},270,200,0x37,100,NavigationPresentationPattern::SequenceHold,true);d.initial_layers.clear();d.clear_x=270;d.clear_y=200;d.clear_width=76;d.clear_height=62;add(d);

  d=make(root,0,7,49,QuestTextId::OrbGranted,nullptr,"GL00_CEP.000","afuture.cep",{"1","2","3","4","5","6","7","8"},270,210,0x41,40,NavigationPresentationPattern::SequenceHold,false);d.clear_x=290;d.clear_y=210;d.clear_width=40;d.clear_height=22;add(d);
  d=make(root,0,16,11,QuestTextId::TutRisen,nullptr,"GL00_CEP.000","apot.cep",{"1","2","3","4","5"},270,215,0x41,30,NavigationPresentationPattern::PotlatchRandom,false);d.initial_iterations=5;add(d);
  d=make(root,0,43,4,QuestTextId::SydneyTea,nullptr,"GL00_CEP.000","asydney.cep",{"1","2","2a","3","4","5","6","7","8","5","4","3","2a"},260,200,0x50,50,NavigationPresentationPattern::SequenceThenTwoLoop,false);add(d);
  d=make(root,0,47,7,QuestTextId::HajiFriend,nullptr,"GL00_CEP.000","ahaji.cep",{"3","3","1","2"},270,190,0x4b,40,NavigationPresentationPattern::SequenceHold,false);d.clear_x=270;d.clear_y=212;d.clear_width=50;d.clear_height=20;add(d);
  d=make(root,0,22,16,QuestTextId::ResurrectGreatOne,nullptr,"GL00_CEP.000","atut.cep",{"1","2","3","4","5","6","7","8","9"},270,185,0x41,40,NavigationPresentationPattern::SequenceHold,false);d.clear_x=270;d.clear_y=185;d.clear_width=74;d.clear_height=32;add(d);
  d=make(root,0,4,22,QuestTextId::SkullCompanion,nullptr,"GL00_CEP.011","skullm.cep",skull_keys,270,205,0x4b,10,NavigationPresentationPattern::SequenceHold,false);add(d);
  d=make(root,0,11,47,QuestTextId::FoodGift,nullptr,"GL00_CEP.000","burial.cep",{"t1","t2","th1","th2","th3","th4","th5","tm1","tm2","tm3","tm4","tm5","tm6","tn4","tn3","tn2","tn1","t2h5","t2h6","t2h7","t2h1","t2h2","t2h3","t2h4","t2m1","t2m2","t2m3","t2m4","t2m6","t2m5","t2h4","t2h3","t2h2","t2h1","t2h7","t2h6","t2h5"},270,215,0x4b,15,NavigationPresentationPattern::BurialRandom,false);d.frames[1].x=330;d.initial_layers={0,1};add(d);
  d=make(root,0,46,43,QuestTextId::TeaForSydney,nullptr,"GL00_CEP.000","aalice.cep",{"1","2","3"},270,190,0x37,40,NavigationPresentationPattern::SequenceHold,false);d.clear_x=280;d.clear_y=190;d.clear_width=32;d.clear_height=62;add(d);
  d=make(root,0,49,-1,QuestTextId::None,"You win","GL00_CEP.015","win.cep",{"1","1","1","1","1","2","2","2","3","3","3","2","2","2","5","5","6","6","5","5","8","8","8","9","9","9","10","10","10","12","12"},270,255,0,10,NavigationPresentationPattern::Ending,false);d.dialog_width=220;d.dialog_height=200;for(const char*k:{"win","white","yellow","green","orange","red","purple","blue","purple","blue"})d.frames.push_back(frame(root,"GL00_CEP.000","ball.cep",k,236,153));d.initial_layers={0,31};add(d);
  cache[root]=v;return v;
}
