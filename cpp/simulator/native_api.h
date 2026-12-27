#pragma once
#include <stddef.h>
#include <stdint.h>

#if defined(_WIN32)
# define ORIGAMO_API __declspec(dllexport)
# define ORIGAMO_CALL __cdecl
#else
# define ORIGAMO_API __attribute__((visibility("default")))
# define ORIGAMO_CALL
#endif

#ifdef __cplusplus
extern "C" {
#endif

#define ORIGAMO_SIM_ABI_VERSION 4u
enum OrigamoStatus { ORIGAMO_OK=0, ORIGAMO_ERROR=1, ORIGAMO_CAPACITY=2 };

#pragma pack(push,1)
typedef struct OrigamoResetConfig { uint32_t level,seed; uint8_t difficulty,reserved[3]; uint64_t max_ticks; } OrigamoResetConfig;
typedef struct OrigamoAction { int32_t kind,x,y; } OrigamoAction;
typedef struct OrigamoObservationInstance {
  uint32_t instance_id,level,target_offset,target_count,piece_offset,piece_count;
  uint8_t selected_active,selected_type,selected_orientation,status,difficulty,reserved[3];
  uint16_t selected_width,selected_height;
  uint32_t dump_count; uint64_t ticks;
} OrigamoObservationInstance;
typedef struct OrigamoTarget { uint32_t object_id; uint16_t kind,group; int32_t x,y; uint16_t state,variant; } OrigamoTarget;
typedef struct OrigamoPiece { uint32_t object_id,type,orientation; int32_t x,y; uint8_t area,reserved[3]; } OrigamoPiece;
typedef struct OrigamoSemanticAction { uint32_t kind,object_id,parameter; } OrigamoSemanticAction;
typedef struct OrigamoSemanticResult { uint8_t outcome,status,reserved[2]; uint64_t ticks; } OrigamoSemanticResult;
typedef struct OrigamoEpisodeResult {
  uint32_t instance_id,level,seed; uint8_t difficulty,status,terminal_reason,success,completion_ticks_valid,reserved[3];
  uint64_t ticks_executed,completion_ticks;
} OrigamoEpisodeResult;
typedef struct OrigamoGeneratedLevelInfo {
  uint32_t seed,fill_percent,groups,cell_count;
  char name[48],background[24],music[24];
  int32_t score,belt,speed,spacing;
} OrigamoGeneratedLevelInfo;
typedef struct OrigamoGeneratedCell {
  uint16_t group,variant; int32_t x,y;
} OrigamoGeneratedCell;
#pragma pack(pop)

ORIGAMO_API uint32_t ORIGAMO_CALL origamo_sim_abi_version(void);
ORIGAMO_API const char* ORIGAMO_CALL origamo_sim_last_error(void);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_generate_level(uint32_t seed,uint32_t fill_percent,
  uint32_t groups,OrigamoGeneratedLevelInfo* info,OrigamoGeneratedCell* cells,
  uint32_t capacity,uint32_t* needed);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_resources_create(const char*,void**);
// Creates resources with the 113 original levels plus one generated level at
// ordinal level_count()-1 (113 for the first generated level).
ORIGAMO_API int32_t ORIGAMO_CALL origamo_resources_create_generated(const char*,
  uint32_t seed,uint32_t fill_percent,uint32_t groups,void**);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_resources_level_count(void*,uint32_t*);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_resources_destroy(void*);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_create(void*,uint32_t,uint32_t,void**);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_destroy(void*);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_instance_count(void*,uint32_t*);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_worker_count(void*,uint32_t*);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_reset(void*,const OrigamoResetConfig*,uint32_t);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_reset_selected(void*,const uint32_t*,const OrigamoResetConfig*,uint32_t);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_step(void*,const OrigamoAction*,uint32_t);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_act(void*,const OrigamoAction*,uint32_t);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_advance(void*,uint32_t);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_semantic_step(void*,const OrigamoSemanticAction*,OrigamoSemanticResult*,uint32_t);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_semantic_step_selected(void*,const uint32_t*,const OrigamoSemanticAction*,OrigamoSemanticResult*,uint32_t);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_observe(void*,OrigamoObservationInstance*,uint32_t,OrigamoTarget*,uint32_t,OrigamoPiece*,uint32_t,uint32_t*,uint32_t*,uint32_t*);
ORIGAMO_API int32_t ORIGAMO_CALL origamo_batch_results(void*,OrigamoEpisodeResult*,uint32_t);

#ifdef __cplusplus
}
#endif
