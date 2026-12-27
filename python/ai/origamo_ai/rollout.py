from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from .learning_env import LearningObservation, TensorObservation

_FIELDS=('board','conveyor','dump'); _MASKS=('board_mask','conveyor_mask','dump_mask')
def stack_observations(observations,device):
    import torch
    arrays={}
    for field,mask in zip(_FIELDS,_MASKS):
        width=max(x.__getattribute__(field).shape[1] for x in observations);features=observations[0].__getattribute__(field).shape[2];values=[];masks=[]
        for o in observations:
            v=o.__getattribute__(field);m=o.__getattribute__(mask);values.append(np.pad(v,((0,0),(0,width-v.shape[1]),(0,0))));masks.append(np.pad(m,((0,0),(0,width-m.shape[1]))))
        arrays[field]=np.concatenate(values);arrays[mask]=np.concatenate(masks)
        policy_mask='piece_mask' if field=='conveyor' else 'target_mask' if field=='board' else None
        if policy_mask: arrays[policy_mask]=np.concatenate([np.pad(getattr(o,policy_mask),((0,0),(0,width-getattr(o,policy_mask).shape[1]))) for o in observations])
    for field in ('selected','global_state','action_type_mask','anchor_mask','wait_mask','history','history_mask'):arrays[field]=np.concatenate([getattr(o,field) for o in observations])
    t=lambda x:torch.as_tensor(x,device=device)
    return TensorObservation(t(arrays['board']),t(arrays['board_mask']),t(arrays['conveyor']),t(arrays['conveyor_mask']),t(arrays['dump']),t(arrays['dump_mask']),t(arrays['selected']),t(arrays['global_state']),t(arrays['action_type_mask']),t(arrays['piece_mask']),t(arrays['target_mask']),t(arrays['anchor_mask']),t(arrays['wait_mask']),t(arrays['history']),t(arrays['history_mask']))

def index_observation(o,index):
    return TensorObservation(*[getattr(o,name)[index] for name in TensorObservation.__dataclass_fields__])

@dataclass
class Rollout:
    observations:list;actions:np.ndarray;log_probs:np.ndarray;values:np.ndarray;rewards:np.ndarray
    elapsed_ticks:np.ndarray;terminated:np.ndarray;truncated:np.ndarray;next_values:np.ndarray;outcomes:np.ndarray|None=None
