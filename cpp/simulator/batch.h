#pragma once
#include "simulation.h"
#include <condition_variable>
#include <exception>
#include <functional>
#include <mutex>
#include <thread>

namespace origamo {

struct ResetConfig {
  unsigned level=0;
  uint32_t seed=1;
  Difficulty difficulty=Difficulty::Standard;
  uint64_t max_ticks=0;
};

enum class EpisodeEndReason:uint8_t {None,Solved,OriginalFailure,TickLimit};

struct EpisodeResult {
  unsigned instance_id=0;
  unsigned puzzle_ordinal=0;
  uint32_t seed=0;
  Difficulty difficulty=Difficulty::Standard;
  EpisodeStatus status=EpisodeStatus::InProgress;
  EpisodeEndReason reason=EpisodeEndReason::None;
  uint64_t ticks_executed=0;
  bool success=false;
  bool completion_time_defined=false;
  uint64_t completion_ticks=0;
};

struct BatchObservationIndex {
  unsigned instance_id=0,level=0;
  size_t target_offset=0,target_count=0,piece_offset=0,piece_count=0;
  SelectedObservation selected;
  unsigned dump_count=0;
  uint64_t ticks=0;
  EpisodeStatus status=EpisodeStatus::InProgress;
  Difficulty difficulty=Difficulty::Standard;
};

struct BatchObservationBuffer {
  std::vector<BatchObservationIndex> instances;
  std::vector<RuntimeItem> targets;
  std::vector<PuzzleMovingObject> visible_pieces;
  std::vector<uint32_t> visible_piece_ids;
  void clear(){instances.clear();targets.clear();visible_pieces.clear();visible_piece_ids.clear();}
};

class SimulationBatch {
public:
  SimulationBatch(std::shared_ptr<const SimulationResources>,unsigned instance_count,unsigned worker_count=0);
  ~SimulationBatch();
  SimulationBatch(const SimulationBatch&)=delete;
  SimulationBatch&operator=(const SimulationBatch&)=delete;
  size_t size()const{return instances_.size();}
  unsigned worker_count()const{return worker_count_;}
  static unsigned automatic_worker_count();
  void reset_all(const std::vector<ResetConfig>&);
  void reset_selected(const std::vector<unsigned>&ids,const std::vector<ResetConfig>&);
  void step_batch(const std::vector<Action>&,std::vector<StepResult>*results=nullptr);
  void act_batch(const std::vector<Action>&);
  void semantic_batch(const std::vector<SemanticAction>&,std::vector<SemanticStepResult>&);
  void semantic_selected(const std::vector<unsigned>&,const std::vector<SemanticAction>&,std::vector<SemanticStepResult>&);
  void advance_batch(uint32_t ticks);
  void observe_batch(BatchObservationBuffer&)const;
  void collect_results(std::vector<EpisodeResult>&)const;
  DiagnosticState debug_state(unsigned id)const;
  const std::vector<uint64_t>&worker_ticks()const{return worker_ticks_;}
  const std::vector<uint64_t>&worker_operations()const{return worker_operations_;}
private:
  typedef std::function<uint64_t(size_t)> Operation;
  void dispatch(const Operation&);
  void worker_loop(unsigned worker);
  void validate_id(unsigned)const;
  std::shared_ptr<const SimulationResources>resources_;
  std::vector<std::unique_ptr<SimulationInstance>>instances_;
  std::vector<ResetConfig>configs_;
  unsigned worker_count_=1;
  std::vector<std::thread>workers_;
  std::vector<uint64_t>worker_ticks_,worker_operations_;
  mutable std::mutex mutex_;
  std::condition_variable work_ready_,work_done_;
  Operation operation_;
  uint64_t generation_=0;
  unsigned remaining_=0;
  bool stopping_=false;
  std::exception_ptr worker_error_;
};
}
