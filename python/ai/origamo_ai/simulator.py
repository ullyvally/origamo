"""Public batch-oriented NumPy interface; all gameplay remains native."""
from __future__ import annotations
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
import ctypes as ct
import numpy as np
from .native import (NativeLibrary, RESET_DTYPE, INSTANCE_DTYPE, TARGET_DTYPE,
                     PIECE_DTYPE, RESULT_DTYPE, SEMANTIC_ACTION_DTYPE, SEMANTIC_RESULT_DTYPE,
                     GENERATED_INFO_DTYPE, GENERATED_CELL_DTYPE)

class ActionKind(IntEnum): NOOP=0; LEFT_CLICK=1; RIGHT_CLICK=2
class Difficulty(IntEnum): STANDARD=0; EASY=1; EXPERT=2
class EpisodeStatus(IntEnum): IN_PROGRESS=0; COMPLETED=1; FAILED=2; TRUNCATED=3
class TerminalReason(IntEnum): NONE=0; SOLVED=1; ORIGINAL_FAILURE=2; TICK_LIMIT=3

@dataclass(frozen=True)
class Observations:
    instance_info: np.ndarray
    targets: np.ndarray
    pieces: np.ndarray
    @property
    def target_offsets(self): return self.instance_info[["target_offset", "target_count"]]
    @property
    def piece_offsets(self): return self.instance_info[["piece_offset", "piece_count"]]

@dataclass(frozen=True)
class GeneratedLevel:
    seed: int
    fill_percent: int
    groups: int
    name: str
    background: str
    music: str
    score: int
    belt: int
    speed: int
    spacing: int
    cells: np.ndarray

def _decode_text(value) -> str:
    if isinstance(value, bytes):
        return value.split(b"\0", 1)[0].decode("ascii", "replace")
    return str(value).split("\0", 1)[0]

def generate_level(seed: int, fill_percent: int, groups: int, *, library_path=None) -> GeneratedLevel:
    """Generate a deterministic level from the shared native algorithm."""
    native = NativeLibrary(library_path)
    info = np.zeros(1, dtype=GENERATED_INFO_DTYPE)
    needed = ct.c_uint32()
    native.check(native.lib.origamo_generate_level(
        int(seed), int(fill_percent), int(groups), info.ctypes.data, None, 0, ct.byref(needed)),
        capacity_ok=True)
    cells = np.empty(int(needed.value), dtype=GENERATED_CELL_DTYPE)
    native.check(native.lib.origamo_generate_level(
        int(seed), int(fill_percent), int(groups), info.ctypes.data,
        cells.ctypes.data if cells.size else None, len(cells), ct.byref(needed)))
    row = info[0]
    return GeneratedLevel(
        seed=int(row["seed"]), fill_percent=int(row["fill_percent"]),
        groups=int(row["groups"]), name=_decode_text(row["name"]),
        background=_decode_text(row["background"]), music=_decode_text(row["music"]),
        score=int(row["score"]), belt=int(row["belt"]), speed=int(row["speed"]),
        spacing=int(row["spacing"]), cells=cells)

class Resources:
    def __init__(self, data_dir: str | Path, *, library_path: str | Path | None=None, _native=None):
        self._native = _native or NativeLibrary(library_path)
        self._handle = ct.c_void_p()
        path = Path(data_dir).expanduser().resolve()
        self._native.check(self._native.lib.origamo_resources_create(str(path).encode(), ct.byref(self._handle)))
        self._level_count = self._query_level_count()
    @classmethod
    def create_generated(cls, data_dir: str | Path, seed: int, fill_percent: int,
                         groups: int, *, library_path=None):
        """Resources with the original levels plus one generated level at level_count-1."""
        instance = cls.__new__(cls)
        instance._native = NativeLibrary(library_path)
        instance._handle = ct.c_void_p()
        path = Path(data_dir).expanduser().resolve()
        instance._native.check(instance._native.lib.origamo_resources_create_generated(
            str(path).encode(), int(seed), int(fill_percent), int(groups),
            ct.byref(instance._handle)))
        instance._level_count = instance._query_level_count()
        return instance
    def _query_level_count(self):
        out = ct.c_uint32()
        self._native.check(self._native.lib.origamo_resources_level_count(self._handle, ct.byref(out)))
        return int(out.value)
    @property
    def level_count(self):
        return self._level_count
    @property
    def closed(self): return not bool(self._handle.value)
    def close(self):
        if not self.closed:
            self._native.check(self._native.lib.origamo_resources_destroy(self._handle)); self._handle = ct.c_void_p()
    def __enter__(self): return self
    def __exit__(self, *_): self.close()
    def __del__(self):
        try: self.close()
        except Exception: pass

class SimulatorBatch:
    def __init__(self, instances: int, threads: int=0, *, data_dir: str | Path | None=None,
                 resources: Resources | None=None, library_path: str | Path | None=None):
        if not isinstance(instances, int) or instances <= 0: raise ValueError("instances must be a positive integer")
        if not isinstance(threads, int) or threads < 0: raise ValueError("threads must be a nonnegative integer")
        if resources is None:
            if data_dir is None: raise ValueError("data_dir or resources is required")
            self._resources = Resources(data_dir, library_path=library_path); self._owns_resources=True
        else:
            if resources.closed: raise RuntimeError("resources are closed")
            if data_dir is not None or library_path is not None: raise ValueError("data_dir/library_path cannot accompany resources")
            self._resources=resources; self._owns_resources=False
        self._native=self._resources._native; self._handle=ct.c_void_p()
        try: self._native.check(self._native.lib.origamo_batch_create(self._resources._handle, instances, threads, ct.byref(self._handle)))
        except Exception:
            if self._owns_resources: self._resources.close()
            raise
        self._count=self._query("origamo_batch_instance_count"); self._workers=self._query("origamo_batch_worker_count")
        self._instance_buffer=np.empty(0,dtype=INSTANCE_DTYPE); self._target_buffer=np.empty(0,dtype=TARGET_DTYPE); self._piece_buffer=np.empty(0,dtype=PIECE_DTYPE)
    def _query(self,name):
        out=ct.c_uint32(); self._native.check(getattr(self._native.lib,name)(self._handle,ct.byref(out))); return int(out.value)
    def _open(self):
        if not self._handle.value: raise RuntimeError("simulator is closed")
    @property
    def instance_count(self): return self._count
    @property
    def worker_count(self): return self._workers
    @property
    def closed(self): return not bool(self._handle.value)
    def close(self):
        if not self.closed:
            self._native.check(self._native.lib.origamo_batch_destroy(self._handle)); self._handle=ct.c_void_p()
            if self._owns_resources: self._resources.close()
    def __enter__(self): self._open(); return self
    def __exit__(self,*_): self.close()
    def __del__(self):
        try: self.close()
        except Exception: pass
    @staticmethod
    def _values(value,count,dtype,name):
        a=np.asarray(value,dtype=dtype)
        if a.ndim==0: a=np.full(count,a,dtype=dtype)
        if a.ndim!=1 or len(a)!=count: raise ValueError(f"{name} must be scalar or have shape ({count},)")
        return np.ascontiguousarray(a)
    def _configs(self, levels,seeds,difficulties,max_ticks,count):
        levels=self._values(levels,count,np.uint32,"levels"); seeds=self._values(seeds,count,np.uint32,"seeds")
        diffs=self._values(difficulties,count,np.uint8,"difficulties"); limits=self._values(max_ticks,count,np.uint64,"max_ticks")
        level_count = self._resources.level_count
        if np.any(levels>=level_count): raise ValueError(f"levels must be in [0, {level_count-1}]")
        if np.any(diffs>2): raise ValueError("difficulties must be in [0, 2]")
        out=np.zeros(count,dtype=RESET_DTYPE); out["level"]=levels; out["seed"]=seeds; out["difficulty"]=diffs; out["max_ticks"]=limits; return out
    def reset(self,levels=0,seeds=1,difficulties=Difficulty.STANDARD,max_ticks=0):
        self._open(); c=self._configs(levels,seeds,difficulties,max_ticks,self._count)
        self._native.check(self._native.lib.origamo_batch_reset(self._handle,c.ctypes.data,self._count))
    def reset_selected(self,ids,levels=0,seeds=1,difficulties=Difficulty.STANDARD,max_ticks=0):
        self._open(); ids=np.asarray(ids)
        if ids.dtype != np.uint32 or ids.ndim!=1 or not ids.flags.c_contiguous: raise TypeError("ids must be a C-contiguous uint32 array")
        if np.any(ids>=self._count): raise IndexError("instance id out of range")
        if len(np.unique(ids))!=len(ids): raise ValueError("duplicate instance id")
        c=self._configs(levels,seeds,difficulties,max_ticks,len(ids))
        self._native.check(self._native.lib.origamo_batch_reset_selected(self._handle,ids.ctypes.data,c.ctypes.data,len(ids)))
    def _actions(self,actions):
        if not isinstance(actions,np.ndarray) or actions.dtype!=np.int32 or actions.shape!=(self._count,3) or not actions.flags.c_contiguous:
            raise TypeError(f"actions must be a C-contiguous int32 array with shape ({self._count}, 3)")
        if np.any((actions[:,0]<0)|(actions[:,0]>2)): raise ValueError("action kinds must be in [0, 2]")
        return actions
    def step(self,actions):
        self._open(); a=self._actions(actions); self._native.check(self._native.lib.origamo_batch_step(self._handle,a.ctypes.data,self._count)); return self.results()
    def act(self,actions):
        self._open(); a=self._actions(actions); self._native.check(self._native.lib.origamo_batch_act(self._handle,a.ctypes.data,self._count))
    def advance(self,ticks):
        self._open()
        if not isinstance(ticks,(int,np.integer)) or ticks<0 or ticks>0xffffffff: raise ValueError("ticks must be in [0, 2^32-1]")
        self._native.check(self._native.lib.origamo_batch_advance(self._handle,int(ticks)))
    def semantic_step(self,actions):
        self._open()
        if not isinstance(actions,np.ndarray) or actions.dtype!=SEMANTIC_ACTION_DTYPE or actions.shape!=(self._count,) or not actions.flags.c_contiguous:
            raise TypeError(f"semantic actions must be a C-contiguous SEMANTIC_ACTION_DTYPE array with shape ({self._count},)")
        out=np.empty(self._count,dtype=SEMANTIC_RESULT_DTYPE)
        self._native.check(self._native.lib.origamo_batch_semantic_step(self._handle,actions.ctypes.data,out.ctypes.data,self._count))
        return out
    def semantic_step_selected(self,ids,actions):
        """Step only selected instances; every other instance remains frozen."""
        self._open();ids=np.asarray(ids)
        if ids.dtype!=np.uint32 or ids.ndim!=1 or not ids.flags.c_contiguous:raise TypeError("ids must be a C-contiguous uint32 array")
        if np.any(ids>=self._count):raise IndexError("instance id out of range")
        if len(np.unique(ids))!=len(ids):raise ValueError("duplicate instance id")
        if not isinstance(actions,np.ndarray) or actions.dtype!=SEMANTIC_ACTION_DTYPE or actions.shape!=(len(ids),) or not actions.flags.c_contiguous:raise TypeError(f"semantic actions must be a C-contiguous SEMANTIC_ACTION_DTYPE array with shape ({len(ids)},)")
        out=np.empty(len(ids),dtype=SEMANTIC_RESULT_DTYPE)
        self._native.check(self._native.lib.origamo_batch_semantic_step_selected(self._handle,ids.ctypes.data,actions.ctypes.data,out.ctypes.data,len(ids)))
        return out
    def observe(self):
        self._open(); ni=ct.c_uint32(); nt=ct.c_uint32(); npieces=ct.c_uint32()
        def call(): return self._native.lib.origamo_batch_observe(self._handle,self._instance_buffer.ctypes.data if self._instance_buffer.size else None,len(self._instance_buffer),self._target_buffer.ctypes.data if self._target_buffer.size else None,len(self._target_buffer),self._piece_buffer.ctypes.data if self._piece_buffer.size else None,len(self._piece_buffer),ct.byref(ni),ct.byref(nt),ct.byref(npieces))
        code=call()
        if code==2:
            if len(self._instance_buffer)<ni.value:self._instance_buffer=np.empty(ni.value,dtype=INSTANCE_DTYPE)
            if len(self._target_buffer)<nt.value:self._target_buffer=np.empty(nt.value,dtype=TARGET_DTYPE)
            if len(self._piece_buffer)<npieces.value:self._piece_buffer=np.empty(npieces.value,dtype=PIECE_DTYPE)
            self._native.check(call())
        else:self._native.check(code)
        return Observations(self._instance_buffer[:ni.value],self._target_buffer[:nt.value],self._piece_buffer[:npieces.value])
    def results(self):
        self._open(); out=np.empty(self._count,dtype=RESULT_DTYPE); self._native.check(self._native.lib.origamo_batch_results(self._handle,out.ctypes.data,self._count)); return out
