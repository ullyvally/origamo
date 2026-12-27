"""Batch-first semantic learning environment over the authoritative native runtime."""
from __future__ import annotations
from dataclasses import dataclass
from enum import IntEnum
import numpy as np
from .native import SEMANTIC_ACTION_DTYPE
from .simulator import SimulatorBatch, EpisodeStatus

BELT_AREA, DUMP_AREA = 0, 1
WAIT_INTERVALS = np.array([1, 4, 16, 64], dtype=np.uint32)

class SemanticActionKind(IntEnum): PICK=0; ROTATE=1; PLACE=2; DUMP=3; WAIT=4
class SemanticOutcome(IntEnum): NONE=0; PICKED=1; ROTATED=2; PLACEMENT_ACCEPTED=3; PLACEMENT_REJECTED=4; DUMP_STARTED=5; DUMP_BLOCKED=6; INVALID=7

@dataclass(frozen=True)
class LearningObservation:
    board: np.ndarray
    board_mask: np.ndarray
    conveyor: np.ndarray
    conveyor_mask: np.ndarray
    dump: np.ndarray
    dump_mask: np.ndarray
    selected: np.ndarray
    global_state: np.ndarray
    action_type_mask: np.ndarray
    piece_mask: np.ndarray
    target_mask: np.ndarray
    anchor_mask: np.ndarray
    wait_mask: np.ndarray
    history: np.ndarray
    history_mask: np.ndarray

    def to_torch(self, device="cpu"):
        import torch
        resolved = select_device(device)
        tensor=lambda x: torch.as_tensor(x,device=resolved)
        return TensorObservation(tensor(self.board),tensor(self.board_mask),tensor(self.conveyor),tensor(self.conveyor_mask),
                                 tensor(self.dump),tensor(self.dump_mask),tensor(self.selected),tensor(self.global_state),
                                 tensor(self.action_type_mask),tensor(self.piece_mask),tensor(self.target_mask),
                                 tensor(self.anchor_mask),tensor(self.wait_mask),tensor(self.history),tensor(self.history_mask))

@dataclass(frozen=True)
class TensorObservation:
    board: object; board_mask: object; conveyor: object; conveyor_mask: object; dump: object; dump_mask: object
    selected: object; global_state: object; action_type_mask: object; piece_mask: object; target_mask: object
    anchor_mask: object; wait_mask: object; history: object; history_mask: object

@dataclass(frozen=True)
class Transition:
    observations: LearningObservation
    rewards: np.ndarray
    terminated: np.ndarray
    truncated: np.ndarray
    outcomes: np.ndarray
    results: np.ndarray

@dataclass
class RewardConfig:
    progress_coefficient: float=1.0
    victory_bonus: float=5.0

def compute_rewards(before, after, newly_won, config=None):
    """The complete Task 5A reward: signed board progress plus one victory bonus."""
    config=config or RewardConfig()
    return (config.progress_coefficient*(np.asarray(after)-np.asarray(before))+
            config.victory_bonus*np.asarray(newly_won,dtype=np.float32)).astype(np.float32)

class LearningEnvironment:
    """Semantic environment. Action rows are ``kind, index, parameter``.

    PICK index addresses the padded conveyor row. PLACE index addresses the
    padded board row and parameter is anchor 0..3. WAIT parameter is interval
    index 0..3. ROTATE and DUMP ignore the latter columns.
    """
    def __init__(self, instances, threads=0, *, data_dir=None, resources=None, library_path=None,
                 wait_intervals=WAIT_INTERVALS, reward_config=None, history_length=0):
        self.sim=SimulatorBatch(instances,threads,data_dir=data_dir,resources=resources,library_path=library_path)
        self.instance_count=instances; self.worker_count=self.sim.worker_count
        intervals=np.asarray(wait_intervals,dtype=np.uint32)
        if intervals.shape!=(4,) or not np.array_equal(intervals,WAIT_INTERVALS):
            raise ValueError("Task 5A wait intervals are fixed at [1, 4, 16, 64]")
        self.wait_intervals=intervals; self.reward_config=reward_config or RewardConfig();self.history_length=int(history_length)
        if self.history_length<0:raise ValueError("history_length must be nonnegative")
        n=instances;self._history=np.zeros((n,self.history_length,9),np.int32);self._history_mask=np.zeros((n,self.history_length),bool)
        self._victory_paid=np.zeros(n,bool); self._max_progress=np.zeros(n,np.float32)
        self._counters=np.zeros((n,9),np.uint64) # pick rotate place accepted rejected dump completed_dump wait decisions
        self._last_dump_count=np.zeros(n,np.uint32); self._raw=None; self._observation=None
    @property
    def closed(self): return self.sim.closed
    def close(self): self.sim.close()
    def __enter__(self): return self
    def __exit__(self,*_): self.close()
    def reset(self,seeds=1,levels=0,difficulties=0,max_ticks=0):
        self.sim.reset(levels,seeds,difficulties,max_ticks); self._history[:]=0;self._history_mask[:]=False;self._victory_paid[:]=False; self._max_progress[:]=0; self._counters[:]=0; self._last_dump_count[:]=0
        return self.observe()
    def reset_selected(self,ids,seeds=1,levels=0,difficulties=0,max_ticks=0):
        ids=np.asarray(ids,dtype=np.uint32); self.sim.reset_selected(ids,levels,seeds,difficulties,max_ticks);self._history[ids]=0;self._history_mask[ids]=False
        self._victory_paid[ids]=False; self._max_progress[ids]=0; self._counters[ids]=0; self._last_dump_count[ids]=0
        return self.observe()
    @staticmethod
    def _scatter(flat, offsets, counts, keep, fields):
        n=len(counts)
        owners=np.repeat(np.arange(n),counts); owners=owners[keep]
        filtered_counts=np.bincount(owners,minlength=n); width=int(filtered_counts.max(initial=0)); out=np.zeros((n,width,len(fields)),np.int32); mask=np.zeros((n,width),bool)
        if len(owners):
            starts=np.cumsum(np.r_[0,filtered_counts[:-1]]); slots=np.arange(len(owners))-np.repeat(starts,filtered_counts)
            values=np.column_stack([flat[name][keep] for name in fields]).astype(np.int32,copy=False); out[owners,slots]=values; mask[owners,slots]=True
        return out,mask
    def observe(self):
        raw=self.sim.observe(); info=raw.instance_info; counts=info['target_count'].astype(np.int64); offsets=info['target_offset'].astype(np.int64)
        active=raw.targets['variant']!=np.uint16(0xffff)
        board,board_mask=self._scatter(raw.targets,offsets,counts,active,('object_id','x','y','kind','state','group','variant'))
        pcounts=info['piece_count'].astype(np.int64); poffsets=info['piece_offset'].astype(np.int64)
        conveyor,conveyor_mask=self._scatter(raw.pieces,poffsets,pcounts,raw.pieces['area']==BELT_AREA,('object_id','type','orientation','x','y'))
        dump,dump_mask=self._scatter(raw.pieces,poffsets,pcounts,raw.pieces['area']==DUMP_AREA,('object_id','type','orientation','x','y'))
        selected=np.column_stack((info['selected_active'],info['selected_type'],info['selected_orientation'])).astype(np.int32)
        global_state=np.column_stack((info['level'],info['difficulty'],info['dump_count'],info['ticks'],info['status'])).astype(np.float32)
        live=info['status']==EpisodeStatus.IN_PROGRESS; holding=info['selected_active'].astype(bool)
        action=np.zeros((self.instance_count,5),bool); action[:,SemanticActionKind.PICK]=live&~holding&conveyor_mask.any(axis=1); action[:,SemanticActionKind.ROTATE]=live&holding; action[:,SemanticActionKind.PLACE]=live&holding&board_mask.any(axis=1); action[:,SemanticActionKind.DUMP]=live&holding; action[:,SemanticActionKind.WAIT]=live
        piece_mask=conveyor_mask&(~holding[:,None])&live[:,None]; target_mask=board_mask&holding[:,None]&live[:,None]
        anchor_mask=np.broadcast_to((holding&live)[:,None],(self.instance_count,4)).copy(); wait_mask=np.broadcast_to(live[:,None],(self.instance_count,4)).copy()
        self._raw=raw; self._observation=LearningObservation(board,board_mask,conveyor,conveyor_mask,dump,dump_mask,selected,global_state,action,piece_mask,target_mask,anchor_mask,wait_mask,self._history.copy(),self._history_mask.copy())
        return self._observation
    @staticmethod
    def progress(observation):
        required=observation.board_mask; complete=required&(observation.board[:,:,4]==observation.board[:,:,3]+1)
        denominator=required.sum(axis=1); return np.divide(complete.sum(axis=1),denominator,out=np.zeros(len(denominator),np.float32),where=denominator!=0)
    def step(self,actions):
        actions=np.asarray(actions)
        if actions.dtype not in (np.int32,np.int64) or actions.shape!=(self.instance_count,3): raise TypeError(f"semantic actions must be integer shape ({self.instance_count}, 3)")
        return self.step_selected(np.arange(self.instance_count,dtype=np.uint32),actions)
    def step_selected(self,ids,actions):
        """Execute semantic actions for selected lanes while all others freeze."""
        if self._observation is None:self.observe()
        ids=np.asarray(ids);actions=np.asarray(actions)
        if ids.dtype!=np.uint32 or ids.ndim!=1 or not ids.flags.c_contiguous:raise TypeError("ids must be a C-contiguous uint32 array")
        if np.any(ids>=self.instance_count):raise IndexError("instance id out of range")
        if len(np.unique(ids))!=len(ids):raise ValueError("duplicate instance id")
        if actions.dtype not in (np.int32,np.int64) or actions.shape!=(len(ids),3):raise TypeError(f"semantic actions must be integer shape ({len(ids)}, 3)")
        actions=np.ascontiguousarray(actions,dtype=np.int32)
        kinds=actions[:,0]
        if np.any((kinds<0)|(kinds>4)): raise ValueError("semantic action kinds must be in [0, 4]")
        before_all=self.progress(self._observation);before=before_all[ids];native=np.zeros(len(ids),dtype=SEMANTIC_ACTION_DTYPE);native['kind']=kinds
        pick=kinds==SemanticActionKind.PICK; place=kinds==SemanticActionKind.PLACE; wait=kinds==SemanticActionKind.WAIT
        rows=ids.astype(np.int64); indices=actions[:,1]
        pick_bad=pick&((indices<0)|(indices>=self._observation.conveyor.shape[1]))
        if self._observation.conveyor.shape[1]:pick_bad|=pick&~self._observation.conveyor_mask[rows,np.clip(indices,0,self._observation.conveyor.shape[1]-1)]
        if np.any(pick_bad): raise ValueError("PICK index does not identify a visible conveyor piece")
        place_bad=place&((indices<0)|(indices>=self._observation.board.shape[1]))
        if self._observation.board.shape[1]:place_bad|=place&~self._observation.board_mask[rows,np.clip(indices,0,self._observation.board.shape[1]-1)]
        if np.any(place_bad): raise ValueError("PLACE index does not identify an active board target")
        if np.any(place&((actions[:,2]<0)|(actions[:,2]>3))): raise ValueError("placement anchor must be in [0, 3]")
        if np.any(wait&((actions[:,2]<0)|(actions[:,2]>=len(self.wait_intervals)))): raise ValueError("WAIT interval index must be in [0, 3]")
        if pick.any():native['object_id'][pick]=self._observation.conveyor[rows[pick],indices[pick],0]
        if place.any():native['object_id'][place]=self._observation.board[rows[place],indices[place],0];native['parameter'][place]=actions[place,2]
        native['parameter'][wait]=self.wait_intervals[actions[wait,2]]
        pre_observation=self._observation;pre_live=self._raw.instance_info['status'][ids]==EpisodeStatus.IN_PROGRESS; semantic=self.sim.semantic_step_selected(ids,native); observation=self.observe();after_all=self.progress(observation);after=after_all[ids]
        if self.history_length:
            events=np.zeros((len(ids),9),np.int32);events[:,0]=kinds;events[:,1]=pre_observation.selected[ids,1];events[:,2]=pre_observation.selected[ids,2];events[:,4]=actions[:,2];events[:,5]=semantic['outcome'];events[:,6]=(observation.global_state[ids,3]-pre_observation.global_state[ids,3]).astype(np.int32);events[:,7]=(pre_observation.selected[ids,0]!=observation.selected[ids,0]);events[:,8]=(after!=before)
            valid_target=place&~place_bad
            if valid_target.any():events[valid_target,3]=pre_observation.board[rows[valid_target],indices[valid_target],0]
            self._history[ids]=np.roll(self._history[ids],-1,axis=1);self._history_mask[ids]=np.roll(self._history_mask[ids],-1,axis=1);self._history[ids,-1]=events;self._history_mask[ids,-1]=pre_live
            observation=self.observe()
        results=self.sim.results();won=(results['status'][ids]==EpisodeStatus.COMPLETED)&~self._victory_paid[ids]
        rewards=np.zeros(self.instance_count,np.float32);rewards[ids]=compute_rewards(before,after,won,self.reward_config);self._victory_paid[ids]|=won;self._max_progress[ids]=np.maximum(self._max_progress[ids],after)
        self._counters[ids,0]+=pick&pre_live; self._counters[ids,1]+=(kinds==SemanticActionKind.ROTATE)&pre_live; self._counters[ids,2]+=place&pre_live; self._counters[ids,3]+=semantic['outcome']==SemanticOutcome.PLACEMENT_ACCEPTED; self._counters[ids,4]+=semantic['outcome']==SemanticOutcome.PLACEMENT_REJECTED; self._counters[ids,5]+=(kinds==SemanticActionKind.DUMP)&pre_live; self._counters[ids,6]+=observation.global_state[ids,2].astype(np.uint32)-self._last_dump_count[ids]; self._counters[ids,7]+=wait&pre_live; self._counters[ids,8]+=pre_live; self._last_dump_count[ids]=observation.global_state[ids,2].astype(np.uint32)
        terminated=(results['status']==EpisodeStatus.COMPLETED)|(results['status']==EpisodeStatus.FAILED); truncated=results['status']==EpisodeStatus.TRUNCATED
        outcomes=np.full(self.instance_count,SemanticOutcome.NONE,np.uint8);outcomes[ids]=semantic['outcome']
        return Transition(observation,rewards,terminated,truncated,outcomes,results)
    def episode_metrics(self):
        results=self.sim.results(); progress=self.progress(self._observation or self.observe())
        return {'success':results['success'].copy(),'completion_ticks_valid':results['completion_ticks_valid'].copy(),'completion_ticks':results['completion_ticks'].copy(),'final_progress':progress,'max_progress':self._max_progress.copy(),'survival_ticks':results['ticks_executed'].copy(),'status':results['status'].copy(),'counters':self._counters.copy()}

def select_device(device="auto"):
    import torch
    if device=="auto": return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    result=torch.device(device)
    if result.type=="cuda" and not torch.cuda.is_available(): raise RuntimeError("CUDA was requested but torch.cuda.is_available() is false")
    return result
