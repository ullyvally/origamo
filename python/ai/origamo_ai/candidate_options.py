"""AI007 candidate options over authentic semantic simulator actions.

Candidate enumeration is intentionally structural: it consumes only public
visible observations and never asks the simulator whether a placement works.
"""
from __future__ import annotations
from collections import deque
from dataclasses import asdict, dataclass
from enum import IntEnum
from typing import Iterable, Sequence
import numpy as np
from .learning_env import (LearningEnvironment, LearningObservation,
                           SemanticActionKind, SemanticOutcome, WAIT_INTERVALS)
from .simulator import EpisodeStatus, TerminalReason

SCHEMA_VERSION=1

class CandidateKind(IntEnum):
    TRY=0; PICK_ONLY=1; PICK_DUMP=2; WAIT=3; TRY_SELECTED=4; DUMP=5

class OptionOutcome(IntEnum):
    ABORTED=0; PLACEMENT_ACCEPTED=1; PLACEMENT_REJECTED=2; PICKED=3
    DUMP_STARTED=4; DUMP_BLOCKED=5; WAITED=6

@dataclass(frozen=True,order=True)
class CandidateOption:
    kind: CandidateKind
    piece_id: int=-1
    rotation_delta: int=0
    target_id: int=-1
    anchor: int=0
    duration: int=0
    schema_version: int=SCHEMA_VERSION
    def __post_init__(self):
        if self.schema_version!=SCHEMA_VERSION:raise ValueError("unsupported candidate schema")
        if not 0<=self.rotation_delta<=3:raise ValueError("rotation_delta must be in [0, 3]")
        if not 0<=self.anchor<=3:raise ValueError("anchor must be in [0, 3]")
        if self.kind==CandidateKind.WAIT and self.duration not in tuple(map(int,WAIT_INTERVALS)):raise ValueError("WAIT duration must be 1, 4, 16, or 64")
    def key(self):return (int(self.kind),self.piece_id,self.rotation_delta,self.target_id,self.anchor,self.duration)
    def to_dict(self):
        return {"schema_version":self.schema_version,"kind":self.kind.name,"piece_id":self.piece_id,"rotation_delta":self.rotation_delta,"target_id":self.target_id,"anchor":self.anchor,"duration":self.duration}
    @classmethod
    def from_dict(cls,value):
        if value.get("schema_version")!=SCHEMA_VERSION:raise ValueError("unsupported candidate schema")
        return cls(CandidateKind[value["kind"]],int(value.get("piece_id",-1)),int(value.get("rotation_delta",0)),int(value.get("target_id",-1)),int(value.get("anchor",0)),int(value.get("duration",0)))

@dataclass(frozen=True)
class VisibleState:
    level:int;difficulty:int;ticks:int;status:int;dump_count:int
    selected_active:bool;selected_type:int;selected_orientation:int
    targets:tuple;conveyor:tuple;dump:tuple
    def progress(self):
        return sum(int(r[4]==r[3]+1) for r in self.targets)/len(self.targets) if self.targets else 0.0
    def to_dict(self):return asdict(self)
    @classmethod
    def from_dict(cls,value):
        """Rehydrate from ``to_dict`` JSON, coercing nested rows back to int tuples."""
        rows=lambda key:tuple(tuple(int(cell) for cell in row) for row in value.get(key,()))
        return cls(int(value["level"]),int(value["difficulty"]),int(value["ticks"]),int(value["status"]),int(value["dump_count"]),
                   bool(value["selected_active"]),int(value["selected_type"]),int(value["selected_orientation"]),
                   rows("targets"),rows("conveyor"),rows("dump"))

def visible_state(observation:LearningObservation,index:int)->VisibleState:
    records=lambda values,mask:tuple(tuple(map(int,row)) for row in values[index][mask[index]])
    g=observation.global_state[index];s=observation.selected[index]
    return VisibleState(int(g[0]),int(g[1]),int(g[3]),int(g[4]),int(g[2]),bool(s[0]),int(s[1]),int(s[2]),records(observation.board,observation.board_mask),records(observation.conveyor,observation.conveyor_mask),records(observation.dump,observation.dump_mask))

def enumerate_candidates(state_or_observation,index=0):
    """Return a deterministic tuple based exclusively on the visible state."""
    state=visible_state(state_or_observation,index) if isinstance(state_or_observation,LearningObservation) else state_or_observation
    if state.status!=EpisodeStatus.IN_PROGRESS:return ()
    targets=sorted(int(row[0]) for row in state.targets);pieces=sorted(int(row[0]) for row in state.conveyor);out=[]
    if state.selected_active:
        for rotation in range(4):
            for target in targets:
                for anchor in range(4):out.append(CandidateOption(CandidateKind.TRY_SELECTED,-1,rotation,target,anchor))
        out.append(CandidateOption(CandidateKind.DUMP))
    else:
        for piece in pieces:
            for rotation in range(4):
                for target in targets:
                    for anchor in range(4):out.append(CandidateOption(CandidateKind.TRY,piece,rotation,target,anchor))
        for piece in pieces:out.append(CandidateOption(CandidateKind.PICK_ONLY,piece))
        for piece in pieces:out.append(CandidateOption(CandidateKind.PICK_DUMP,piece))
    for duration in map(int,WAIT_INTERVALS):out.append(CandidateOption(CandidateKind.WAIT,duration=duration))
    keys=[x.key() for x in out]
    if len(keys)!=len(set(keys)):raise AssertionError("duplicate candidate enumeration")
    return tuple(out)

def enumerate_candidate_batch(observation):return tuple(enumerate_candidates(observation,i) for i in range(len(observation.global_state)))

@dataclass(frozen=True)
class PrimitiveActionRecord:
    kind:int;object_id:int;parameter:int;outcome:int;tick_before:int;tick_after:int;elapsed_ticks:int;reward:float
    progress_delta:float=0.0;victory:bool=False
    def to_dict(self):return asdict(self)

@dataclass(frozen=True)
class OptionHistoryEvent:
    schema_version:int;episode_id:int;sequence:int;option_kind:int;piece_type:int;piece_orientation:int
    target_id:int;target_x:int;target_y:int;target_kind:int;target_state:int;target_group:int;target_variant:int
    anchor:int;rotation_delta:int;native_outcome:int;option_outcome:int;aborted:bool
    progress_delta:float;elapsed_ticks:int;tick:int;board_changes:tuple
    def to_dict(self):return asdict(self)
    @classmethod
    def from_dict(cls,value):
        """Rehydrate from ``to_dict`` JSON including the nested board-change tuples."""
        return cls(int(value["schema_version"]),int(value["episode_id"]),int(value["sequence"]),int(value["option_kind"]),
                   int(value["piece_type"]),int(value["piece_orientation"]),int(value["target_id"]),int(value["target_x"]),
                   int(value["target_y"]),int(value["target_kind"]),int(value["target_state"]),int(value["target_group"]),
                   int(value["target_variant"]),int(value["anchor"]),int(value["rotation_delta"]),int(value["native_outcome"]),
                   int(value["option_outcome"]),bool(value["aborted"]),float(value["progress_delta"]),int(value["elapsed_ticks"]),
                   int(value["tick"]),tuple(tuple(int(cell) for cell in row) for row in value.get("board_changes",())))

@dataclass(frozen=True)
class OptionTransition:
    schema_version:int;episode_id:int;sequence:int;candidate:CandidateOption
    start_observation:VisibleState;end_observation:VisibleState
    primitive_actions:tuple;elapsed_ticks_total:int;discounted_reward:float
    option_outcome:OptionOutcome;placement_accepted:bool;placement_rejected:bool
    aborted:bool;abort_reason:str|None;terminated:bool;truncated:bool
    native_terminal_reason:int;progress_before:float;progress_after:float
    level:int;difficulty:int;seed:int;history_event:OptionHistoryEvent
    def to_dict(self):
        value=asdict(self);value["candidate"]=self.candidate.to_dict();value["option_outcome"]=self.option_outcome.name
        return value

@dataclass
class _Execution:
    instance_id:int;candidate:CandidateOption;start:VisibleState;plan:list;episode_id:int;sequence:int
    cursor:int=0;records:list=None;discounted_reward:float=0.;elapsed:int=0;aborted:bool=False;abort_reason:str|None=None
    def __post_init__(self):self.records=[] if self.records is None else self.records

class CandidateOptionEnvironment:
    """Batch-friendly authentic option executor.

    Reward convention: a primitive reward is observed at that primitive's end.
    The first primitive reward is undiscounted; later primitive rewards are
    multiplied by ``gamma_per_tick ** ticks_elapsed_before_that_primitive``.
    """
    def __init__(self,instances,threads=0,*,data_dir=None,resources=None,library_path=None,gamma_per_tick=.9995,history_length=32):
        self.env=LearningEnvironment(instances,threads,data_dir=data_dir,resources=resources,library_path=library_path)
        self.instance_count=instances;self.gamma_per_tick=float(gamma_per_tick);self.history_length=int(history_length)
        if not 0<self.gamma_per_tick<=1:raise ValueError("gamma_per_tick must be in (0, 1]")
        if self.history_length<0:raise ValueError("history_length must be nonnegative")
        self.observation=None;self._episode=np.zeros(instances,np.uint64);self._sequence=np.zeros(instances,np.uint64);self._history=[deque(maxlen=self.history_length) for _ in range(instances)]
    def close(self):self.env.close()
    def __enter__(self):return self
    def __exit__(self,*_):self.close()
    @property
    def worker_count(self):return self.env.worker_count
    def reset(self,seeds=1,levels=0,difficulties=0,max_ticks=0):
        self.observation=self.env.reset(seeds,levels,difficulties,max_ticks);self._episode+=1;self._sequence[:]=0
        for history in self._history:history.clear()
        return self.observation
    def reset_selected(self,ids,seeds=1,levels=0,difficulties=0,max_ticks=0):
        ids=np.ascontiguousarray(ids,dtype=np.uint32);self.observation=self.env.reset_selected(ids,seeds,levels,difficulties,max_ticks);self._episode[ids]+=1;self._sequence[ids]=0
        for i in ids:self._history[int(i)].clear()
        return self.observation
    def candidates(self):return enumerate_candidate_batch(self.observation)
    def history(self,index):return tuple(self._history[index])
    @staticmethod
    def _find(rows,object_id):
        matches=np.flatnonzero(rows[:,0]==object_id)
        return int(matches[0]) if len(matches) else None
    def _plan(self,candidate,state):
        rotate=[(SemanticActionKind.ROTATE,-1,0)]*candidate.rotation_delta
        if candidate.kind==CandidateKind.TRY:return [(SemanticActionKind.PICK,candidate.piece_id,0),*rotate,(SemanticActionKind.PLACE,candidate.target_id,candidate.anchor)]
        if candidate.kind==CandidateKind.TRY_SELECTED:return [*rotate,(SemanticActionKind.PLACE,candidate.target_id,candidate.anchor)]
        if candidate.kind==CandidateKind.PICK_ONLY:return [(SemanticActionKind.PICK,candidate.piece_id,0)]
        if candidate.kind==CandidateKind.PICK_DUMP:return [(SemanticActionKind.PICK,candidate.piece_id,0),(SemanticActionKind.DUMP,-1,0)]
        if candidate.kind==CandidateKind.DUMP:return [(SemanticActionKind.DUMP,-1,0)]
        if candidate.kind==CandidateKind.WAIT:return [(SemanticActionKind.WAIT,-1,candidate.duration)]
        raise ValueError("unknown candidate kind")
    def _precondition(self,candidate,state):
        if state.status!=EpisodeStatus.IN_PROGRESS:return "terminal_at_start"
        if candidate.kind==CandidateKind.WAIT:return None
        starts_selected=candidate.kind in (CandidateKind.TRY_SELECTED,CandidateKind.DUMP)
        if starts_selected!=state.selected_active:return "selected_piece_precondition"
        if candidate.kind in (CandidateKind.TRY,CandidateKind.PICK_ONLY,CandidateKind.PICK_DUMP) and candidate.piece_id not in {r[0] for r in state.conveyor}:return "piece_not_visible"
        if candidate.kind in (CandidateKind.TRY,CandidateKind.TRY_SELECTED) and candidate.target_id not in {r[0] for r in state.targets}:return "target_not_visible"
        return None
    def _resolve(self,execution,observation):
        kind,object_id,parameter=execution.plan[execution.cursor];i=execution.instance_id
        if kind==SemanticActionKind.PICK:
            slot=self._find(observation.conveyor[i][observation.conveyor_mask[i]],object_id)
            if slot is None:return None,"piece_not_visible"
            # _find addressed the compact masked rows, whose order is preserved.
            return (kind,slot,0),None
        if kind==SemanticActionKind.PLACE:
            slot=self._find(observation.board[i][observation.board_mask[i]],object_id)
            if slot is None:return None,"target_not_visible"
            return (kind,slot,parameter),None
        if kind==SemanticActionKind.WAIT:return (kind,0,int(np.flatnonzero(WAIT_INTERVALS==parameter)[0])),None
        return (kind,0,0),None
    @staticmethod
    def _outcome(candidate,records,aborted):
        if aborted:return OptionOutcome.ABORTED
        last=records[-1].outcome
        if last==SemanticOutcome.PLACEMENT_ACCEPTED:return OptionOutcome.PLACEMENT_ACCEPTED
        if last==SemanticOutcome.PLACEMENT_REJECTED:return OptionOutcome.PLACEMENT_REJECTED
        if last==SemanticOutcome.PICKED:return OptionOutcome.PICKED
        if last==SemanticOutcome.DUMP_STARTED:return OptionOutcome.DUMP_STARTED
        if last==SemanticOutcome.DUMP_BLOCKED:return OptionOutcome.DUMP_BLOCKED
        return OptionOutcome.WAITED
    @staticmethod
    def _event(execution,end,outcome):
        c=execution.candidate;start=execution.start;piece_type=start.selected_type;piece_orientation=start.selected_orientation
        if c.kind in (CandidateKind.TRY,CandidateKind.PICK_ONLY,CandidateKind.PICK_DUMP):
            piece=next((r for r in start.conveyor if r[0]==c.piece_id),None)
            if piece:piece_type,piece_orientation=piece[1],piece[2]
        piece_orientation=(piece_orientation+c.rotation_delta)%4;target=next((r for r in start.targets if r[0]==c.target_id),None);target=target or (-1,0,0,-1,-1,-1,-1)
        old={r[0]:r[4] for r in start.targets};changes=tuple((r[0],old.get(r[0],-1),r[4]) for r in end.targets if old.get(r[0],-1)!=r[4])
        native_outcome=execution.records[-1].outcome if execution.records else int(SemanticOutcome.INVALID)
        return OptionHistoryEvent(SCHEMA_VERSION,execution.episode_id,execution.sequence,int(c.kind),piece_type,piece_orientation,target[0],target[1],target[2],target[3],target[4],target[5],target[6],c.anchor,c.rotation_delta,native_outcome,int(outcome),execution.aborted,end.progress()-start.progress(),execution.elapsed,start.ticks,changes)
    def execute(self,options:Sequence[CandidateOption],ids=None):
        if self.observation is None:raise RuntimeError("reset before executing options")
        ids=np.arange(self.instance_count,dtype=np.uint32) if ids is None else np.ascontiguousarray(ids,dtype=np.uint32)
        if len(options)!=len(ids):raise ValueError("option count must match selected instance count")
        executions=[]
        for raw_id,candidate in zip(ids,options):
            i=int(raw_id);start=visible_state(self.observation,i);reason=self._precondition(candidate,start);execution=_Execution(i,candidate,start,self._plan(candidate,start),int(self._episode[i]),int(self._sequence[i]));execution.aborted=reason is not None;execution.abort_reason=reason;executions.append(execution)
        while True:
            active=[x for x in executions if not x.aborted and x.cursor<len(x.plan)]
            if not active:break
            selected=[];rows=[];running=[]
            for execution in active:
                row,reason=self._resolve(execution,self.observation)
                if reason is not None:execution.aborted=True;execution.abort_reason=reason;continue
                selected.append(execution.instance_id);rows.append(row);running.append(execution)
            if not running:continue
            selected_array=np.asarray(selected,np.uint32);action_array=np.asarray(rows,np.int32);before_ticks=self.observation.global_state[selected_array,3].astype(np.uint64);before_progress=self.env.progress(self.observation)[selected_array];transition=self.env.step_selected(selected_array,action_array);self.observation=transition.observations;after_progress=self.env.progress(self.observation)[selected_array]
            for n,execution in enumerate(running):
                i=execution.instance_id;after_tick=int(self.observation.global_state[i,3]);elapsed=after_tick-int(before_ticks[n]);reward=float(transition.rewards[i]);kind,object_id,parameter=execution.plan[execution.cursor];outcome=int(transition.outcomes[i]);victory=bool(transition.terminated[i] and int(transition.results[i]["terminal_reason"])==int(TerminalReason.SOLVED));execution.records.append(PrimitiveActionRecord(int(kind),object_id,parameter,outcome,int(before_ticks[n]),after_tick,elapsed,reward,float(after_progress[n]-before_progress[n]),victory));execution.discounted_reward+=(self.gamma_per_tick**execution.elapsed)*reward;execution.elapsed+=elapsed;execution.cursor+=1
                expected=(outcome==SemanticOutcome.PICKED if kind==SemanticActionKind.PICK else outcome==SemanticOutcome.ROTATED if kind==SemanticActionKind.ROTATE else outcome in (SemanticOutcome.PLACEMENT_ACCEPTED,SemanticOutcome.PLACEMENT_REJECTED) if kind==SemanticActionKind.PLACE else outcome in (SemanticOutcome.DUMP_STARTED,SemanticOutcome.DUMP_BLOCKED) if kind==SemanticActionKind.DUMP else outcome==SemanticOutcome.NONE)
                if not expected:execution.aborted=True;execution.abort_reason="required_primitive_failed"
                ended=bool(transition.terminated[i] or transition.truncated[i])
                if ended and execution.cursor<len(execution.plan):execution.aborted=True;execution.abort_reason="episode_ended_during_option"
        results=self.env.sim.results();transitions=[]
        for execution in executions:
            i=execution.instance_id;end=visible_state(self.observation,i);outcome=self._outcome(execution.candidate,execution.records,execution.aborted);event=self._event(execution,end,outcome);terminated=int(results[i]["status"]) in (EpisodeStatus.COMPLETED,EpisodeStatus.FAILED);truncated=int(results[i]["status"])==EpisodeStatus.TRUNCATED
            transition=OptionTransition(SCHEMA_VERSION,execution.episode_id,execution.sequence,execution.candidate,execution.start,end,tuple(execution.records),execution.elapsed,execution.discounted_reward,outcome,outcome==OptionOutcome.PLACEMENT_ACCEPTED,outcome==OptionOutcome.PLACEMENT_REJECTED,execution.aborted,execution.abort_reason,terminated,truncated,int(results[i]["terminal_reason"]),execution.start.progress(),end.progress(),int(results[i]["level"]),int(results[i]["difficulty"]),int(results[i]["seed"]),event)
            transitions.append(transition);self._history[i].append(event);self._sequence[i]+=1
        return tuple(transitions)

def discount_primitive_rewards(rewards,elapsed_ticks,gamma_per_tick):
    """Aggregate end-of-primitive rewards using native-tick SMDP timing."""
    if len(rewards)!=len(elapsed_ticks):raise ValueError("reward and duration counts differ")
    elapsed=0;total=0.0
    for reward,duration in zip(rewards,elapsed_ticks):
        if duration<0:raise ValueError("elapsed ticks must be nonnegative")
        total+=(gamma_per_tick**elapsed)*reward;elapsed+=duration
    return total

def option_reward(transition:OptionTransition,mode="existing",gamma_per_tick=.9995,victory_bonus=5.0,potential_coefficient=1.0,truncate_as_terminal=False,time_cost_per_tick=0.0,wait_penalty=0.0):
    """Return an isolated future-learning reward; PPO rewards are untouched.

    ``wait_penalty`` charges every WAIT option an explicit cost so that idling
    is never free.  With sparse placement acceptance (~1% on the Easy level) the
    unpenalised return of waiting is almost indistinguishable from the return of
    attempting a placement, which lets a conservative value function collapse
    onto WAIT.  The penalty is an ordinary reward term, not a strategy hint: it
    does not name a correct action or read hidden placement validity.
    """
    is_wait=getattr(getattr(transition,"candidate",None),"kind",None)==CandidateKind.WAIT;penalty=wait_penalty if is_wait else 0.0
    if mode=="existing":
        elapsed=0;total=0.0
        for primitive in transition.primitive_actions:
            total+=(gamma_per_tick**elapsed)*(primitive.progress_delta+(victory_bonus if primitive.victory else 0.0));elapsed+=primitive.elapsed_ticks
        duration=transition.elapsed_ticks_total;cost=time_cost_per_tick*duration if gamma_per_tick==1 else time_cost_per_tick*(1-gamma_per_tick**duration)/(1-gamma_per_tick)
        return total+cost-penalty
    if mode!="terminal_potential":raise ValueError("reward mode must be existing or terminal_potential")
    # Potential-based shaping must NOT zero the potential at non-victory terminal
    # states. Because gamma is per native tick, zeroing end_phi at a failure makes
    # the shaping telescope to gamma^T*0 - Phi(start) = 0 for every path: all
    # accumulated progress becomes worthless and the optimal policy is to avoid
    # progress (idle). Keeping end_phi = Phi(progress_after) makes the return
    # telescope to gamma^T*Phi(final) - Phi(start), so reaching higher progress is
    # actually rewarded. `truncate_as_terminal` still governs bootstrapping in the
    # n-step replay sampler; it no longer erases progress here.
    end_phi=potential_coefficient*transition.progress_after
    victory=transition.terminated and transition.native_terminal_reason==TerminalReason.SOLVED
    terminal_offset=sum(p.elapsed_ticks for p in transition.primitive_actions[:-1]) if victory else 0
    terminal_reward=(gamma_per_tick**terminal_offset)*victory_bonus if victory else 0.0
    duration=transition.elapsed_ticks_total;cost=time_cost_per_tick*duration if gamma_per_tick==1 else time_cost_per_tick*(1-gamma_per_tick**duration)/(1-gamma_per_tick)
    return terminal_reward+(gamma_per_tick**duration)*end_phi-potential_coefficient*transition.progress_before+cost-penalty
