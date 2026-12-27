#include "native_api.h"
#include "batch.h"
#include "../game/level_generator.h"
#include <algorithm>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <memory>
#include <new>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

static_assert(sizeof(OrigamoResetConfig)==20,"ABI reset size");
static_assert(sizeof(OrigamoAction)==12,"ABI action size");
static_assert(sizeof(OrigamoObservationInstance)==48,"ABI instance size");
static_assert(sizeof(OrigamoTarget)==20,"ABI target size");
static_assert(sizeof(OrigamoPiece)==24,"ABI piece size");
static_assert(sizeof(OrigamoSemanticAction)==12,"ABI semantic action size");
static_assert(sizeof(OrigamoSemanticResult)==12,"ABI semantic result size");
static_assert(sizeof(OrigamoEpisodeResult)==36,"ABI result size");
static_assert(sizeof(OrigamoGeneratedLevelInfo)==128,"ABI generated info size");
static_assert(sizeof(OrigamoGeneratedCell)==12,"ABI generated cell size");
static_assert(offsetof(OrigamoGeneratedLevelInfo,name)==16,"ABI generated name layout");
static_assert(offsetof(OrigamoGeneratedLevelInfo,background)==64,"ABI generated background layout");
static_assert(offsetof(OrigamoGeneratedLevelInfo,music)==88,"ABI generated music layout");
static_assert(offsetof(OrigamoGeneratedLevelInfo,score)==112,"ABI generated score layout");
static_assert(offsetof(OrigamoResetConfig,max_ticks)==12,"ABI reset layout");
static_assert(offsetof(OrigamoObservationInstance,ticks)==40,"ABI instance layout");
static_assert(offsetof(OrigamoTarget,x)==8,"ABI target layout");
static_assert(offsetof(OrigamoPiece,x)==12,"ABI piece layout");
static_assert(offsetof(OrigamoEpisodeResult,ticks_executed)==20,"ABI result layout");

namespace {
thread_local std::string last_error;
struct ResourcesHandle { std::shared_ptr<const origamo::SimulationResources> value; };
struct BatchHandle { std::shared_ptr<const origamo::SimulationResources> resources; std::unique_ptr<origamo::SimulationBatch> value; };
template<class F> int32_t guard(F f){try{last_error.clear();f();return ORIGAMO_OK;}catch(const std::exception&e){last_error=e.what();return ORIGAMO_ERROR;}catch(...){last_error="unknown native exception";return ORIGAMO_ERROR;}}
void require(bool value,const char*message){if(!value)throw std::invalid_argument(message);}
Difficulty difficulty(uint8_t d){require(d<=2,"difficulty must be 0, 1, or 2");return static_cast<Difficulty>(d);}
origamo::ResetConfig reset(const OrigamoResetConfig&c){require(c.level<114,"level must be in [0, 113]");origamo::ResetConfig r;r.level=c.level;r.seed=c.seed;r.difficulty=difficulty(c.difficulty);r.max_ticks=c.max_ticks;return r;}
template<size_t N> void copy_text(char (&destination)[N],const std::string&value){std::memset(destination,0,N);std::snprintf(destination,N,"%s",value.c_str());}
void check_generate_args(uint32_t fill_percent,uint32_t groups){require(fill_percent>=5&&fill_percent<=85,"fill_percent must be in [5, 85]");require(groups>=1&&groups<=6,"groups must be in [1, 6]");}
void fill_generated_info(OrigamoGeneratedLevelInfo&out,const GeneratedLevel&level){out={};out.seed=level.seed;out.fill_percent=uint32_t(level.fill_percent);out.groups=uint32_t(level.group_count);out.cell_count=uint32_t(level.cells.size());copy_text(out.name,level.name);copy_text(out.background,level.background);copy_text(out.music,level.music);out.score=level.score;out.belt=level.belt;out.speed=level.speed;out.spacing=level.spacing;}
origamo::Action action(const OrigamoAction&a){require(a.kind>=0&&a.kind<=2,"action kind must be 0, 1, or 2");if(a.kind==1)return origamo::Action::left(a.x,a.y);if(a.kind==2)return origamo::Action::right();return origamo::Action::noop();}
BatchHandle& batch(void*h){require(h,"null batch handle");return *static_cast<BatchHandle*>(h);}
}

extern "C" {
uint32_t ORIGAMO_CALL origamo_sim_abi_version(void){return ORIGAMO_SIM_ABI_VERSION;}
const char* ORIGAMO_CALL origamo_sim_last_error(void){return last_error.c_str();}
int32_t ORIGAMO_CALL origamo_generate_level(uint32_t seed,uint32_t fill_percent,uint32_t groups,OrigamoGeneratedLevelInfo*info,OrigamoGeneratedCell*cells,uint32_t capacity,uint32_t*needed){
  try{last_error.clear();require(info&&needed,"generated level info/output are required");check_generate_args(fill_percent,groups);LevelGenerateOptions options;options.seed=seed;options.fill_percent=int(fill_percent);options.groups=int(groups);GeneratedLevel level=generate_level(options);fill_generated_info(*info,level);*needed=uint32_t(level.cells.size());if(level.cells.size()>capacity||(level.cells.size()&&!cells))return ORIGAMO_CAPACITY;for(size_t i=0;i<level.cells.size();++i){cells[i]={};cells[i].group=level.cells[i].group;cells[i].variant=level.cells[i].variant;cells[i].x=level.cells[i].x;cells[i].y=level.cells[i].y;}return ORIGAMO_OK;}
  catch(const std::exception&e){last_error=e.what();return ORIGAMO_ERROR;}catch(...){last_error="unknown native exception";return ORIGAMO_ERROR;}
}
int32_t ORIGAMO_CALL origamo_resources_create(const char*path,void**out){return guard([&]{require(path&&*path,"resource directory is required");require(out,"resource output pointer is required");std::unique_ptr<ResourcesHandle>h(new ResourcesHandle);h->value=std::make_shared<origamo::SimulationResources>(path);*out=h.release();});}
int32_t ORIGAMO_CALL origamo_resources_create_generated(const char*path,uint32_t seed,uint32_t fill_percent,uint32_t groups,void**out){return guard([&]{require(path&&*path,"resource directory is required");require(out,"resource output pointer is required");check_generate_args(fill_percent,groups);std::shared_ptr<origamo::SimulationResources>resources=std::make_shared<origamo::SimulationResources>(path);LevelGenerateOptions options;options.seed=seed;options.fill_percent=int(fill_percent);options.groups=int(groups);resources->append_generated_level(generate_level(options));std::unique_ptr<ResourcesHandle>h(new ResourcesHandle);h->value=resources;*out=h.release();});}
int32_t ORIGAMO_CALL origamo_resources_level_count(void*h,uint32_t*out){return guard([&]{require(h,"null resource handle");require(out,"level count output is required");ResourcesHandle&r=*static_cast<ResourcesHandle*>(h);*out=r.value->level_count();});}
int32_t ORIGAMO_CALL origamo_resources_destroy(void*h){return guard([&]{delete static_cast<ResourcesHandle*>(h);});}
int32_t ORIGAMO_CALL origamo_batch_create(void*resources,uint32_t count,uint32_t workers,void**out){return guard([&]{require(resources,"null resource handle");require(out,"batch output pointer is required");ResourcesHandle&r=*static_cast<ResourcesHandle*>(resources);std::unique_ptr<BatchHandle>h(new BatchHandle);h->resources=r.value;h->value.reset(new origamo::SimulationBatch(h->resources,count,workers));*out=h.release();});}
int32_t ORIGAMO_CALL origamo_batch_destroy(void*h){return guard([&]{delete static_cast<BatchHandle*>(h);});}
int32_t ORIGAMO_CALL origamo_batch_instance_count(void*h,uint32_t*out){return guard([&]{require(out,"instance count output is required");*out=uint32_t(batch(h).value->size());});}
int32_t ORIGAMO_CALL origamo_batch_worker_count(void*h,uint32_t*out){return guard([&]{require(out,"worker count output is required");*out=batch(h).value->worker_count();});}
int32_t ORIGAMO_CALL origamo_batch_reset(void*h,const OrigamoResetConfig*configs,uint32_t count){return guard([&]{BatchHandle&b=batch(h);require(configs,"reset configurations are required");require(count==b.value->size(),"reset configuration count mismatch");std::vector<origamo::ResetConfig>v;v.reserve(count);for(uint32_t i=0;i<count;++i)v.push_back(reset(configs[i]));b.value->reset_all(v);});}
int32_t ORIGAMO_CALL origamo_batch_reset_selected(void*h,const uint32_t*ids,const OrigamoResetConfig*configs,uint32_t count){return guard([&]{BatchHandle&b=batch(h);require(!count||(ids&&configs),"selected reset arrays are required");std::set<uint32_t>seen;std::vector<unsigned>native_ids;std::vector<origamo::ResetConfig>v;for(uint32_t i=0;i<count;++i){require(ids[i]<b.value->size(),"instance id out of range");require(seen.insert(ids[i]).second,"duplicate instance id");native_ids.push_back(ids[i]);v.push_back(reset(configs[i]));}b.value->reset_selected(native_ids,v);});}
int32_t ORIGAMO_CALL origamo_batch_step(void*h,const OrigamoAction*actions,uint32_t count){return guard([&]{BatchHandle&b=batch(h);require(actions,"actions are required");require(count==b.value->size(),"action count mismatch");std::vector<origamo::Action>v;v.reserve(count);for(uint32_t i=0;i<count;++i)v.push_back(action(actions[i]));b.value->step_batch(v);});}
int32_t ORIGAMO_CALL origamo_batch_act(void*h,const OrigamoAction*actions,uint32_t count){return guard([&]{BatchHandle&b=batch(h);require(actions,"actions are required");require(count==b.value->size(),"action count mismatch");std::vector<origamo::Action>v;v.reserve(count);for(uint32_t i=0;i<count;++i)v.push_back(action(actions[i]));b.value->act_batch(v);});}
int32_t ORIGAMO_CALL origamo_batch_advance(void*h,uint32_t ticks){return guard([&]{batch(h).value->advance_batch(ticks);});}
int32_t ORIGAMO_CALL origamo_batch_semantic_step(void*h,const OrigamoSemanticAction*actions,OrigamoSemanticResult*out,uint32_t count){return guard([&]{BatchHandle&b=batch(h);require(actions&&out,"semantic action and result buffers are required");require(count==b.value->size(),"semantic action count mismatch");std::vector<origamo::SemanticAction>native;native.reserve(count);for(uint32_t i=0;i<count;++i){require(actions[i].kind<=4,"semantic action kind must be in [0, 4]");origamo::SemanticAction a;a.kind=static_cast<origamo::SemanticActionKind>(actions[i].kind);a.object_id=actions[i].object_id;a.parameter=actions[i].parameter;native.push_back(a);}std::vector<origamo::SemanticStepResult>results;b.value->semantic_batch(native,results);for(size_t i=0;i<results.size();++i){out[i]={};out[i].outcome=uint8_t(results[i].outcome);out[i].status=uint8_t(results[i].status);out[i].ticks=results[i].ticks;}});}
int32_t ORIGAMO_CALL origamo_batch_semantic_step_selected(void*h,const uint32_t*ids,const OrigamoSemanticAction*actions,OrigamoSemanticResult*out,uint32_t count){return guard([&]{BatchHandle&b=batch(h);require(!count||(ids&&actions&&out),"selected semantic arrays are required");std::set<uint32_t>seen;std::vector<unsigned>native_ids;std::vector<origamo::SemanticAction>native;native_ids.reserve(count);native.reserve(count);for(uint32_t i=0;i<count;++i){require(ids[i]<b.value->size(),"instance id out of range");require(seen.insert(ids[i]).second,"duplicate instance id");require(actions[i].kind<=4,"semantic action kind must be in [0, 4]");origamo::SemanticAction a;a.kind=static_cast<origamo::SemanticActionKind>(actions[i].kind);a.object_id=actions[i].object_id;a.parameter=actions[i].parameter;native_ids.push_back(ids[i]);native.push_back(a);}std::vector<origamo::SemanticStepResult>results;b.value->semantic_selected(native_ids,native,results);for(size_t i=0;i<results.size();++i){out[i]={};out[i].outcome=uint8_t(results[i].outcome);out[i].status=uint8_t(results[i].status);out[i].ticks=results[i].ticks;}});}
int32_t ORIGAMO_CALL origamo_batch_observe(void*h,OrigamoObservationInstance*instances,uint32_t instance_capacity,OrigamoTarget*targets,uint32_t target_capacity,OrigamoPiece*pieces,uint32_t piece_capacity,uint32_t*instance_needed,uint32_t*target_needed,uint32_t*piece_needed){
  try{last_error.clear();origamo::BatchObservationBuffer o;batch(h).value->observe_batch(o);require(instance_needed&&target_needed&&piece_needed,"observation size outputs are required");*instance_needed=uint32_t(o.instances.size());*target_needed=uint32_t(o.targets.size());*piece_needed=uint32_t(o.visible_pieces.size());if(instance_capacity<o.instances.size()||target_capacity<o.targets.size()||piece_capacity<o.visible_pieces.size())return ORIGAMO_CAPACITY;require(instances&&(!o.targets.size()||targets)&&(!o.visible_pieces.size()||pieces),"observation buffers are required");for(size_t i=0;i<o.instances.size();++i){const auto&s=o.instances[i];auto&d=instances[i];d={};d.instance_id=s.instance_id;d.level=s.level;d.target_offset=uint32_t(s.target_offset);d.target_count=uint32_t(s.target_count);d.piece_offset=uint32_t(s.piece_offset);d.piece_count=uint32_t(s.piece_count);d.selected_active=s.selected.active;d.selected_type=uint8_t(s.selected.type);d.selected_orientation=uint8_t(s.selected.orientation);d.status=uint8_t(s.status);d.difficulty=uint8_t(s.difficulty);if(s.selected.active){const auto&g=batch(h).resources->pieces().at(s.selected.type*4+s.selected.orientation);d.selected_width=uint16_t(g.width);d.selected_height=uint16_t(g.height);}d.dump_count=s.dump_count;d.ticks=s.ticks;}for(const auto&index:o.instances)for(size_t n=0;n<index.target_count;++n){size_t i=index.target_offset+n;const auto&s=o.targets[i];targets[i]={uint32_t(n),s.field_00,s.field_02,s.x,s.y,s.field_08,s.field_0a};}for(size_t i=0;i<o.visible_pieces.size();++i){const auto&s=o.visible_pieces[i];pieces[i]={};pieces[i].object_id=o.visible_piece_ids[i];pieces[i].type=s.type;pieces[i].orientation=s.selector;pieces[i].x=s.x;pieces[i].y=s.y;pieces[i].area=s.y==344?0:1;}return ORIGAMO_OK;}catch(const std::exception&e){last_error=e.what();return ORIGAMO_ERROR;}catch(...){last_error="unknown native exception";return ORIGAMO_ERROR;}
}
int32_t ORIGAMO_CALL origamo_batch_results(void*h,OrigamoEpisodeResult*out,uint32_t count){return guard([&]{BatchHandle&b=batch(h);require(out,"result buffer is required");require(count==b.value->size(),"result count mismatch");std::vector<origamo::EpisodeResult>v;b.value->collect_results(v);for(size_t i=0;i<v.size();++i){const auto&s=v[i];auto&d=out[i];d={};d.instance_id=s.instance_id;d.level=s.puzzle_ordinal;d.seed=s.seed;d.difficulty=uint8_t(s.difficulty);d.status=uint8_t(s.status);d.terminal_reason=uint8_t(s.reason);d.success=s.success;d.completion_ticks_valid=s.completion_time_defined;d.ticks_executed=s.ticks_executed;d.completion_ticks=s.completion_ticks;}});}
}
