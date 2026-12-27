#include "simulation.h"
#include "../game/resources.h"
#include <algorithm>
#include <stdexcept>
namespace origamo {
namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
constexpr int belt_y=344,spawn_x=650,dump_x=480,dump_y=260,dump_exit=641;
unsigned difficulty_index(Difficulty d){return d==Difficulty::Easy?0:d==Difficulty::Expert?2:1;}
bool same(const RuntimeItem&a,const RuntimeItem&b){return a.field_00==b.field_00&&a.field_02==b.field_02&&a.x==b.x&&a.y==b.y&&a.field_08==b.field_08&&a.field_0a==b.field_0a;}
bool same(const PuzzleMovingObject&a,const PuzzleMovingObject&b){return a.active==b.active&&a.dumped==b.dumped&&a.type==b.type&&a.selector==b.selector&&a.x==b.x&&a.y==b.y&&a.previous_x==b.previous_x&&a.previous_y==b.previous_y&&a.stationary==b.stationary;}
}
SimulationResources::SimulationResources(const std::string&root):root_(root),art_(new PuzzleArt(load_puzzle_art(root))){
 for(unsigned i=0;i<28;++i){const Image&im=art_->pieces[i];auto&g=pieces_[i];g.width=im.width;g.height=im.height;g.origin_x=im.origin_x;g.origin_y=im.origin_y;g.opaque.resize(im.pixels.size());for(size_t p=0;p<im.pixels.size();++p)g.opaque[p]=im.pixels[p]!=255;}
 Archive itm(join(root,"GL00_ITM.000"));levels_.reserve(113);
 for(unsigned n=0;n<113;++n){LevelResources l;l.definitions[0]=resolve_level_definition(root,n,Difficulty::Easy);l.definitions[1]=resolve_level_definition(root,n,Difficulty::Standard);l.definitions[2]=resolve_level_definition(root,n,Difficulty::Expert);l.initial_items=make_runtime(load_itm(itm,l.definitions[1].itm_member));levels_.push_back(std::move(l));}
}
void SimulationResources::append_generated_level(const GeneratedLevel&generated){
  CustomLevelInfo info;
  info.ordinal=unsigned(levels_.size());
  info.title=generated.name;
  info.graphics_setup=generated.background.empty()?"buddha2":generated.background;
  info.music_member=generated.music;
  info.score=generated.score;info.belt=generated.belt;info.speed=generated.speed;info.spacing=generated.spacing;
  info.grid=32;info.grid_origin_x=14;info.grid_origin_y=10;
  info.items.reserve(generated.cells.size());
  for(const GeneratedLevelCell&cell:generated.cells){RuntimeItem item;item.field_00=cell.variant;item.field_02=cell.group;item.x=cell.x;item.y=cell.y;item.field_08=0;item.field_0a=1;info.items.push_back(item);}
  LevelResources level;
  level.definitions[0]=build_custom_level_definition(info,Difficulty::Easy);
  level.definitions[1]=build_custom_level_definition(info,Difficulty::Standard);
  level.definitions[2]=build_custom_level_definition(info,Difficulty::Expert);
  level.initial_items=info.items;
  levels_.push_back(std::move(level));
}
const LevelResources&SimulationResources::level(unsigned n)const{if(n>=levels_.size())throw std::runtime_error("simulation level ordinal");return levels_[n];}
size_t SimulationResources::memory_bytes()const{size_t n=sizeof(*this)+levels_.capacity()*sizeof(LevelResources)+sizeof(PuzzleArt);for(const auto&g:pieces_)n+=g.opaque.capacity();for(const auto&l:levels_)n+=l.initial_items.capacity()*sizeof(RuntimeItem);for(const auto&im:art_->pieces)n+=im.pixels.capacity();for(const auto&im:art_->outlines)n+=im.pixels.capacity();for(const auto&im:art_->crystals)n+=im.pixels.capacity();return n;}
bool DiagnosticState::operator==(const DiagnosticState&o)const{if(rng!=o.rng||countdown!=o.countdown||queued_type!=o.queued_type||ticks!=o.ticks||dump_count!=o.dump_count||completed!=o.completed||failed!=o.failed||truncated!=o.truncated||selected.active!=o.selected.active||selected.type!=o.selected.type||selected.orientation!=o.selected.orientation||items.size()!=o.items.size())return false;for(size_t i=0;i<items.size();++i)if(!same(items[i],o.items[i]))return false;for(size_t i=0;i<moving.size();++i)if(!same(moving[i],o.moving[i]))return false;return true;}
SimulationInstance::SimulationInstance(std::shared_ptr<const SimulationResources>r):resources_(std::move(r)){if(!resources_)throw std::runtime_error("null simulation resources");reset(0,1,Difficulty::Standard);}
void SimulationInstance::reset(unsigned level,uint32_t seed,Difficulty difficulty,uint64_t max_ticks){level_=&resources_->level(level);definition_=&level_->definitions[difficulty_index(difficulty)];ordinal_=level;runtime_.reset(*definition_,level_->initial_items,&resources_->pieces(),seed);max_ticks_=max_ticks;truncated_=false;replay_order_=0;replay_=Replay();replay_.level=level;replay_.difficulty=difficulty;replay_.seed=seed;}
void SimulationInstance::tick_once(){if(runtime_.state().completed||runtime_.state().failed||truncated_)return;runtime_.tick();if(recording_)replay_.duration_ticks=runtime_.state().ticks;truncate_if_needed();}
void SimulationInstance::truncate_if_needed(){if(max_ticks_&&runtime_.state().ticks>=max_ticks_&&!runtime_.state().completed&&!runtime_.state().failed)truncated_=true;}
void SimulationInstance::act(const Action&a){if(recording_&&!replaying_){ReplayAction event;event.tick=runtime_.state().ticks;event.order=replay_order_++;event.action=a;replay_.actions.push_back(event);}if(a.kind==ActionKind::LeftClick)runtime_.left_click(a.x,a.y);else if(a.kind==ActionKind::RightClick)runtime_.right_click();}
StepResult SimulationInstance::step(const Action&a){act(a);tick_once();StepResult r;r.status=status();r.ticks=runtime_.state().ticks;r.completion_time_defined=runtime_.state().completed;r.completion_ticks=r.completion_time_defined?r.ticks:0;return r;}
SemanticStepResult SimulationInstance::semantic_step(const SemanticAction&a){SemanticStepResult result;if(status()!=EpisodeStatus::InProgress){result.status=status();result.ticks=ticks();return result;}PuzzleTransition transition;if(a.kind==SemanticActionKind::Wait){if(a.parameter!=1&&a.parameter!=4&&a.parameter!=16&&a.parameter!=64)throw std::invalid_argument("semantic WAIT must be 1, 4, 16, or 64 ticks");advance_ticks(a.parameter);}else if(a.kind==SemanticActionKind::Pick){int x=0,y=0;if(runtime_.state().selected||!runtime_.pickup_point(a.object_id,x,y))result.outcome=SemanticOutcome::Invalid;else{transition=runtime_.left_click(x,y);result.outcome=transition.click==PuzzleClickKind::Pickup?SemanticOutcome::Picked:SemanticOutcome::Invalid;}tick_once();}else if(a.kind==SemanticActionKind::Rotate){transition=runtime_.right_click();result.outcome=runtime_.state().selected?SemanticOutcome::Rotated:SemanticOutcome::Invalid;tick_once();}else if(a.kind==SemanticActionKind::Place){if(!runtime_.state().selected||a.object_id>=runtime_.state().items.size()||a.parameter>3||!runtime_.state().items[a.object_id].active())result.outcome=SemanticOutcome::Invalid;else{const auto&r=runtime_.state().items[a.object_id];const auto&im=resources_->pieces().at(runtime_.state().selected_type*4+runtime_.state().selected_orientation);static const int dx[4]={0,32,0,32},dy[4]={0,0,32,32};int x=r.x-dx[a.parameter]+(im.width>>1),y=r.y-dy[a.parameter]+(im.height>>1);transition=runtime_.left_click(x,y);result.outcome=transition.click==PuzzleClickKind::PlacementAccepted?SemanticOutcome::PlacementAccepted:SemanticOutcome::PlacementRejected;}tick_once();}else if(a.kind==SemanticActionKind::Dump){if(!runtime_.state().selected)result.outcome=SemanticOutcome::Invalid;else{transition=runtime_.left_click(500,260);result.outcome=runtime_.state().selected?SemanticOutcome::DumpBlocked:SemanticOutcome::DumpStarted;}tick_once();}else throw std::invalid_argument("unknown semantic action");result.status=status();result.ticks=ticks();return result;}
void SimulationInstance::advance_ticks(uint32_t n){while(n--&&!runtime_.state().completed&&!runtime_.state().failed&&!truncated_)tick_once();}
EpisodeStatus SimulationInstance::status()const{return runtime_.state().completed?EpisodeStatus::Completed:runtime_.state().failed?EpisodeStatus::Failed:truncated_?EpisodeStatus::Truncated:EpisodeStatus::InProgress;}
AgentObservation SimulationInstance::observe()const{const auto&s=runtime_.state();AgentObservation o;o.level=ordinal_;o.targets=s.items;for(const auto&m:s.moving)if(m.active)o.visible_pieces.push_back(m);o.selected.active=s.selected;o.selected.type=s.selected_type;o.selected.orientation=s.selected_orientation;o.dump_count=s.dumped;o.ticks=s.ticks;o.status=status();return o;}
DiagnosticState SimulationInstance::debug_state()const{const auto&s=runtime_.state();DiagnosticState d;d.items=s.items;d.moving=s.moving;d.selected.active=s.selected;d.selected.type=s.selected_type;d.selected.orientation=s.selected_orientation;d.rng=s.rng;d.countdown=s.countdown;d.queued_type=s.queued_type;d.ticks=s.ticks;d.dump_count=s.dumped;d.completed=s.completed;d.failed=s.failed;d.truncated=truncated_;return d;}
void SimulationInstance::play_replay(const Replay&r){if(r.version!=1)throw std::runtime_error("unsupported replay version");reset(r.level,r.seed,r.difficulty);replaying_=true;for(const auto&e:r.actions){if(e.tick<ticks())throw std::runtime_error("replay action order");advance_ticks(uint32_t(e.tick-ticks()));act(e.action);}if(r.duration_ticks<ticks())throw std::runtime_error("replay duration");advance_ticks(uint32_t(r.duration_ticks-ticks()));replaying_=false;}
void SimulationInstance::diagnostic_complete_group(uint16_t group){runtime_.diagnostic_complete_group(group);}
size_t SimulationInstance::mutable_memory_bytes()const{return sizeof(*this)+runtime_.state().items.capacity()*sizeof(RuntimeItem)+replay_.actions.capacity()*sizeof(ReplayAction);}
}
