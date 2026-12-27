"""Feed-forward candidate-action Double DQN components for AI007."""
from __future__ import annotations
from dataclasses import asdict, dataclass, field
from pathlib import Path
import os, pickle, random, time, struct, zlib, collections
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
from .candidate_options import (CandidateKind, CandidateOption, OptionHistoryEvent,
                                OptionOutcome, OptionTransition, VisibleState,
                                enumerate_candidates, option_reward)

@dataclass
class AI007Config:
    architecture:str="candidate_double_dqn_v2";hidden_dim:int=128;attention_layers:int=2;attention_heads:int=4
    history_length:int=32;gamma_per_tick:float=.9998;n_step:int=3;learning_rate:float=1e-4
    batch_size:int=32;replay_capacity:int=100000;warmup_options:int=1000;target_update_interval:int=500
    max_grad_norm:float=10.;auxiliary_loss_weight:float=.1;reward_mode:str="existing"
    victory_bonus:float=5.;potential_coefficient:float=1.;truncate_as_terminal:bool=True;time_cost_per_tick:float=-1e-4
    replay_positive_fraction:float=.25;replay_placement_fraction:float=.25
    twin_critics:bool=False;factorized_scoring:bool=False;acceptance_proposal:int=0;wait_penalty:float=0.
    acceptance_focal_gamma:float=0.;acceptance_positive_weight:float=1.
    extraction:str="argmax";extraction_temperature:float=1.;extraction_temperature_secondary:float=.1;acceptance_blend:float=0.;rejection_mask:bool=False
    rejection_history_features:bool=False
    candidate_chunk_size:int=4096;max_episode_ticks:int=5000
    epsilon_start:float=1.;epsilon_end:float=.05;epsilon_decay_options:int=100000
    epsilon_min_exponent:float=1.;epsilon_max_exponent:float=8.
    updates_per_iteration:int=1;replay_weight_mode:str="exact";replay_stratum_cap:bool=False
    bootstrap_enumeration_cache:int=65536;telemetry_interval_options:int=500
    supervised_policy_weight:float=1.;supervised_value_weight:float=1.
    replay_win_retention:int=16
    expected_progress_head:bool=False;progress_loss_weight:float=1.
    lookahead_mode:str="off";lookahead_progress_weight:float=10.
    # Stage 10 (group/outline sequencing): zero-init bounded bias from visible
    # group-structure features. freeze_base trains only the new head.
    group_bias_features:bool=False;group_bias_weight:float=1.;freeze_base:bool=False
    goal_bias_features:bool=False;goal_bias_weight:float=1.
    # Stage 7 (candidate_recurrent_v6): lane-memory GRU over executed-option events.
    # Training samples contiguous replay chains of rec_seq_len steps, detaches the first
    # rec_burn_in for state warm-up (R2D2-style), and applies rec_sequences sequences per
    # update (UTD). recurrent_hidden=0 means "use hidden_dim".
    rec_seq_len:int=8;rec_burn_in:int=3;rec_sequences:int=8;recurrent_hidden:int=0
    episode_ticks_by_level:dict=field(default_factory=dict)
    training_levels:list=field(default_factory=lambda:[104]);evaluation_levels:list=field(default_factory=lambda:[104])  # 2026-10-31 directive: level 62 prohibited for training; standard level is 104 (You)
    training_difficulty:int=0;evaluation_difficulty:int=0;training_seed_start:int=1;training_seed_end:int=3999999999
    evaluation_seed_start:int=4000000000;evaluation_seed_end:int=4000000095;evaluation_episodes:int=8
    checkpoint_interval_options:int=1000
    exploration_family_weights:dict=field(default_factory=lambda:{k.name:1. for k in CandidateKind})
    def validate(self):
        if self.architecture not in ("candidate_double_dqn_v1","candidate_double_dqn_v2","candidate_double_dqn_v3","candidate_double_dqn_v4","expert_iteration_v5","candidate_recurrent_v6"):raise ValueError("unsupported AI007 architecture")
        if self.hidden_dim%self.attention_heads:raise ValueError("hidden_dim must divide attention_heads")
        if self.n_step<1 or self.batch_size<1 or self.replay_capacity<1:raise ValueError("positive sizes required")
        if not 0<self.gamma_per_tick<=1:raise ValueError("gamma_per_tick must be in (0,1]")
        if self.reward_mode not in ("existing","terminal_potential"):raise ValueError("unknown reward mode")
        if self.architecture=="candidate_double_dqn_v1" and (self.time_cost_per_tick!=-1e-4 or self.replay_positive_fraction!=.25 or self.replay_placement_fraction!=.25):raise ValueError("v2-only settings cannot alter a v1 model")
        if self.architecture in ("candidate_double_dqn_v3","candidate_double_dqn_v4","expert_iteration_v5","candidate_recurrent_v6"):
            # v3/v4/v5/v6 are the proposal arms: conservative twin critics and a bounded
            # acceptance proposal. v3 scores candidates additively per factor; v4
            # replaces that with a joint scorer over the complete candidate token.
            # v5 keeps the v4 joint scorer and adds expert-iteration supervised losses
            # (see DoubleDQN.train_win_batch and origamo_ai/expert_iteration.py).
            # v6 = v4 joint scoring + a genuinely recurrent lane-memory GRU (Stage 7).
            # The defaults are idempotent so reloading a saved config is stable.
            self.twin_critics=True
            if self.architecture=="candidate_double_dqn_v3":self.factorized_scoring=True
            elif self.factorized_scoring:raise ValueError("joint-scored architectures (v4/v5/v6) cannot use factorized scoring")
            if self.acceptance_proposal<=0:self.acceptance_proposal=12
            if self.acceptance_focal_gamma<=0:self.acceptance_focal_gamma=2.
            if self.auxiliary_loss_weight==.1:self.auxiliary_loss_weight=1.
            if self.wait_penalty<=0:self.wait_penalty=.05
        elif self.twin_critics or self.factorized_scoring or self.acceptance_proposal or self.wait_penalty:raise ValueError("twin/factorized/proposal settings require candidate_double_dqn_v3, v4 or v5")
        if self.rejection_history_features and self.architecture not in ("candidate_double_dqn_v3","candidate_double_dqn_v4","expert_iteration_v5","candidate_recurrent_v6"):raise ValueError("rejection history features require candidate_double_dqn_v3, v4, v5 or v6")
        if self.supervised_policy_weight<0 or self.supervised_value_weight<0:raise ValueError("supervised loss weights must be nonnegative")
        if self.replay_win_retention<1:raise ValueError("replay win retention must be positive")
        if self.lookahead_mode not in ("off","combined","progress"):raise ValueError("unknown lookahead mode")
        if self.lookahead_mode!="off" and not self.expected_progress_head:raise ValueError("lookahead requires expected_progress_head")
        if self.lookahead_progress_weight<0 or self.progress_loss_weight<0:raise ValueError("progress weights must be nonnegative")
        if self.group_bias_weight<0 or self.goal_bias_weight<0:raise ValueError("structure bias weights must be nonnegative")
        if self.freeze_base and not (self.group_bias_features or self.goal_bias_features):raise ValueError("freeze_base requires a structure bias head")
        if self.rec_seq_len<2:raise ValueError("rec_seq_len must be at least 2")
        if not 0<=self.rec_burn_in<self.rec_seq_len:raise ValueError("rec_burn_in must be in [0, rec_seq_len)")
        if self.rec_sequences<1:raise ValueError("rec_sequences must be positive")
        if self.recurrent_hidden<0:raise ValueError("recurrent_hidden must be nonnegative")
        if self.extraction not in ("argmax","softmax","softmax_mix","family_balanced","acceptance"):raise ValueError("unknown extraction mode")
        if self.extraction_temperature<=0:raise ValueError("extraction temperature must be positive")
        if self.extraction_temperature_secondary<=0:raise ValueError("secondary extraction temperature must be positive")
        if self.acceptance_blend<0:raise ValueError("acceptance blend must be nonnegative")
        if self.replay_positive_fraction<0 or self.replay_placement_fraction<0 or self.replay_positive_fraction+self.replay_placement_fraction>=1:raise ValueError("invalid replay mixture")
        if not self.training_levels or not self.evaluation_levels:raise ValueError("level lists cannot be empty")
        if not self.training_seed_end<self.evaluation_seed_start and not self.evaluation_seed_end<self.training_seed_start:raise ValueError("training and evaluation seeds overlap")
        if self.updates_per_iteration<1:raise ValueError("updates_per_iteration must be positive")
        if self.replay_weight_mode not in ("exact","unweighted"):raise ValueError("unknown replay weight mode")
        if self.bootstrap_enumeration_cache<0:raise ValueError("bootstrap_enumeration_cache must be nonnegative")
        if self.telemetry_interval_options<1:raise ValueError("telemetry_interval_options must be positive")
        # JSON round-trips turn integer keys into strings; normalize so a restored
        # config compares equal to the config that was saved.
        self.episode_ticks_by_level={int(level):int(ticks) for level,ticks in self.episode_ticks_by_level.items()}
        if any(ticks<1 for ticks in self.episode_ticks_by_level.values()):raise ValueError("episode tick budgets must be positive")
        return self

def history_features(history,now_tick,length=32):
    rows=np.zeros((length,25),np.float32);mask=np.zeros(length,bool)
    for slot,event in enumerate(tuple(history)[-length:]):
        age=max(0,now_tick-event.tick);changes=len(event.board_changes)
        rows[slot]=[event.option_kind/5,event.piece_type/7,event.piece_orientation/3,event.target_x/640,event.target_y/400,
                    event.target_kind/16,event.target_state/16,event.target_group/64,event.target_variant/65535,
                    event.anchor/3,event.rotation_delta/3,event.native_outcome/7,event.option_outcome/6,float(event.aborted),
                    event.progress_delta,event.elapsed_ticks/64,min(age,5000)/5000,changes/32,
                    float(event.native_outcome==3),float(event.native_outcome==4),event.sequence/5000,
                    event.target_id/128,float(bool(changes)),((event.piece_orientation+event.rotation_delta)%4)/3,1.]
        mask[slot]=True
    return rows,mask

def _placement_piece_fields(state,candidate):
    """Return the visible (piece_type, base_orientation) a placement starts from."""
    if candidate.kind in (CandidateKind.TRY,CandidateKind.PICK_ONLY,CandidateKind.PICK_DUMP):
        for row in state.conveyor:
            if int(row[0])==candidate.piece_id:return int(row[1]),int(row[2])
    if state.selected_active:return int(state.selected_type),int(state.selected_orientation)
    return -1,-1

def build_rejection_index(history):
    """Summarise observable placement outcomes for cheap candidate features.

    Keys are structural: the exact key includes the visible piece type/base
    orientation, while the configuration key ignores the piece and groups the
    same target/anchor/rotation. Only outcomes the agent has already observed
    are counted; no simulator validity query is involved.
    """
    exact={};configuration={};placement_kinds=(int(CandidateKind.TRY),int(CandidateKind.TRY_SELECTED))
    for event in history:
        kind=int(event.option_kind)
        if kind not in placement_kinds:continue
        rejected=int(event.option_outcome)==int(OptionOutcome.PLACEMENT_REJECTED)
        base=(int(event.piece_orientation)-int(event.rotation_delta))%4
        exact_key=(kind,int(event.piece_type),base,int(event.rotation_delta),int(event.target_id),int(event.anchor))
        configuration_key=(int(event.target_id),int(event.anchor),int(event.rotation_delta))
        for index,key in ((exact,exact_key),(configuration,configuration_key)):
            row=index.get(key)
            if row is None:row=index[key]=[0,0,int(event.tick),0]
            row[0]+=1;row[1]+=int(rejected)
            if int(event.tick)>=row[2]:row[2]=int(event.tick);row[3]=int(rejected)
    return exact,configuration

def candidate_rejection_features(index,state,candidate):
    """Six observable-history features for one candidate (all zero when unused)."""
    if index is None or candidate.kind not in (CandidateKind.TRY,CandidateKind.TRY_SELECTED):return [0.]*6
    piece_type,base_orientation=_placement_piece_fields(state,candidate)
    exact_key=(int(candidate.kind),piece_type,base_orientation,int(candidate.rotation_delta),int(candidate.target_id),int(candidate.anchor))
    configuration_key=(int(candidate.target_id),int(candidate.anchor),int(candidate.rotation_delta))
    exact=index[0].get(exact_key);configuration=index[1].get(configuration_key);last=exact or configuration
    age=max(0,int(state.ticks)-last[2]) if last is not None else 5000
    return [min(exact[1],8)/8 if exact is not None else 0.,min(exact[0],8)/8 if exact is not None else 0.,
            min(configuration[1],8)/8 if configuration is not None else 0.,min(configuration[0],8)/8 if configuration is not None else 0.,
            float(last[3]) if last is not None else 0.,min(age,5000)/5000]

REC_EVENT_DIM=10  # executed-option event features shared by rollout and sequence training


def rec_event_vector(candidate_kind, rotation_delta, anchor, duration, outcome, progress_delta, elapsed):
    """Deterministic 10-dim executed-option event vector (observable quantities only)."""
    return [candidate_kind/5., rotation_delta/3., anchor/3., duration/64., outcome/6.,
            float(progress_delta), min(elapsed, 4096.)/4096., float(outcome in (1, 4)),
            float(outcome == 2), float(outcome == 5)]


GROUP_FEATURE_DIM = 19


def group_progress(state):
    """Visible mean group-completion fraction (groups are target-group rows)."""
    groups = {}
    for row in state.targets:
        groups.setdefault(int(row[5]), []).append(row)
    if not groups:
        return 0.0
    return sum(sum(int(row[4]) == int(row[3]) + 1 for row in rows) / len(rows)
               for rows in groups.values()) / len(groups)


def group_features(state, candidate):
    """Visible target-group/outline structure for one candidate (no hidden state).

    A target row is (id, x, y, kind, state, group, variant); a record is complete
    when state == kind+1. Groups are the visible outline members that share the
    group id. The features describe how complete the candidate's group is and
    where the placement sits in it — exactly the sequencing object the diagnostic
    showed the policy never completes.
    """
    targets = {int(row[0]): row for row in state.targets}
    row = targets.get(int(candidate.target_id))
    if row is None:
        prefix = [-1., 0., 0., 0., 0., 0., 0., 0., 0., 0., 0.]
    else:
        _, x, y, kind, status, group, variant = row
        members = [member for member in state.targets if int(member[5]) == int(group)]
        done = sum(int(member[4]) == int(member[3]) + 1 for member in members)
        size = max(1, len(members))
        prefix = [float(int(status) == int(kind) + 1), len(members) / 10.,
                  done / 10., (len(members) - done) / 10., done / size,
                  int(group) / 64., int(variant) / 65535., int(status) / 16.,
                  int(kind) / 16., int(x) / 640., int(y) / 400.]
    prefix.extend([candidate.anchor / 3., candidate.rotation_delta / 3.,
                   float(candidate.kind in (CandidateKind.TRY, CandidateKind.TRY_SELECTED)),
                   state.progress(), state.ticks / 5000., state.dump_count / 3.,
                   len(state.targets) / 20., float(state.selected_active)])
    return prefix


class CandidateQNetwork(nn.Module):
    """Encode a state once, then score complete variable-size candidates."""
    def __init__(self,config:AI007Config):
        super().__init__();self.config=config.validate();h=config.hidden_dim
        self.object_encoder=nn.Sequential(nn.Linear(12,h),nn.ReLU(),nn.Linear(h,h))
        layer=nn.TransformerEncoderLayer(h,config.attention_heads,h*2,dropout=0.,batch_first=True,norm_first=False)
        self.relations=nn.TransformerEncoder(layer,config.attention_layers,enable_nested_tensor=False)
        self.global_encoder=nn.Sequential(nn.Linear(8,h),nn.ReLU(),nn.Linear(h,h))
        v2=config.architecture in ("candidate_double_dqn_v2","candidate_double_dqn_v3","candidate_double_dqn_v4","expert_iteration_v5","candidate_recurrent_v6");self.v2=v2
        self.v3=config.architecture=="candidate_double_dqn_v3"
        self.v4=config.architecture in ("candidate_double_dqn_v4","expert_iteration_v5","candidate_recurrent_v6")
        self.v6=config.architecture=="candidate_recurrent_v6"
        self.proposal=self.v3 or self.v4
        self.rejection_history_features=bool(config.rejection_history_features)
        self.history_encoder=nn.Sequential(nn.Linear(25 if v2 else 24,h),nn.ReLU(),nn.Linear(h,h))
        self.history_attention=nn.MultiheadAttention(h,config.attention_heads,dropout=0.,batch_first=True)
        self.kind_embedding=nn.Embedding(len(CandidateKind),16);self.rotation_embedding=nn.Embedding(4,8);self.anchor_embedding=nn.Embedding(4,8)
        self.selected_encoder=nn.Sequential(nn.Linear(4,h),nn.ReLU(),nn.Linear(h,h))
        self.group_bias=None
        if config.group_bias_features:
            self.group_bias=nn.Sequential(nn.Linear(GROUP_FEATURE_DIM,h),nn.ReLU(),nn.Linear(h,1))
            nn.init.zeros_(self.group_bias[2].weight);nn.init.zeros_(self.group_bias[2].bias)
        self.goal_bias=None
        if config.goal_bias_features:
            self.goal_bias=nn.Sequential(nn.Linear(GROUP_FEATURE_DIM,h),nn.ReLU(),nn.Linear(h,1))
            nn.init.zeros_(self.goal_bias[2].weight);nn.init.zeros_(self.goal_bias[2].bias)
        self.candidate_encoder=nn.Sequential(nn.Linear(16+8+8+(9 if v2 else 7)+(6 if self.rejection_history_features else 0)+3*h,h),nn.ReLU(),nn.Linear(h,h))
        self.acceptance_head=nn.Sequential(nn.Linear(4*h,h//2),nn.ReLU(),nn.Linear(h//2,1))
        # Optional learned expected-progress head (Stage 5a). Absent by default so
        # every pre-existing checkpoint loads unchanged; when present it is trained
        # ONLY on the observable Δprogress of the agent's own executed transitions
        # (same privacy class as the acceptance head — never a validity oracle).
        self.progress_head=nn.Sequential(nn.Linear(4*h,h//2),nn.ReLU(),nn.Linear(h//2,1)) if config.expected_progress_head else None
        self.rec_hidden=config.recurrent_hidden or h
        if self.v6:
            # Lane memory over EXECUTED-option events only (kind/outcome/timing/progress of the
            # agent's own actions — never hidden validity). The recurrent state enters scoring as
            # a zero-initialized additive global modulation, so an untrained v6 reproduces v4
            # behavior exactly and recurrence must earn its effect during training.
            self.rec_event=nn.Sequential(nn.Linear(REC_EVENT_DIM,self.rec_hidden),nn.ReLU(),nn.Linear(self.rec_hidden,self.rec_hidden))
            self.rec_gru=nn.GRUCell(self.rec_hidden,self.rec_hidden)
            self.rec_proj=nn.Linear(self.rec_hidden,h)
            nn.init.zeros_(self.rec_proj.weight);nn.init.zeros_(self.rec_proj.bias)
        if self.v3:
            # Factorized additive scoring: each candidate contribution is a shared
            # per-factor term (family, rotation, anchor, target, piece, duration,
            # numeric, history) so a large candidate family cannot manufacture a
            # spurious maximum from many independent draws. ``q_terms_b`` is the
            # second, independent critic required by clipped Double-Q targets.
            def factor_terms():
                head=lambda width:nn.Sequential(nn.Linear(width,h),nn.ReLU(),nn.Linear(h,1))
                return nn.ModuleDict({"kind":head(16+h),"rotation":head(8+h),"anchor":head(8+h),
                                      "target":head(h+h),"piece":head(h+h),
                                      "numeric":head((15 if self.rejection_history_features else 9)+h),"history":head(h)})
            self.q_terms=factor_terms();self.q_terms_b=factor_terms()
        elif self.v4:
            # v4 joint scorer: a single learned function over the complete candidate
            # token, so piece/target/rotation interactions are not forced through
            # independent additive terms. Twin heads preserve clipped Double-Q.
            def joint_head():return nn.Sequential(nn.Linear(4*h,h),nn.ReLU(),nn.Linear(h,1))
            self.q_joint=joint_head();self.q_joint_b=joint_head()
        else:self.q_head=nn.Sequential(nn.Linear(4*h+(1 if v2 else 0),h),nn.ReLU(),nn.Linear(h,1))


    @staticmethod
    def _objects(state):
        result=[]
        for family,rows in enumerate((state.targets,state.conveyor,state.dump)):
            for row in rows:
                if family==0:
                    _,x,y,kind,status,group,variant=row;typ=kind;orientation=status
                else:
                    _,typ,orientation,x,y=row;group=variant=status=0
                result.append([family/2,x/640,y/400,typ/28,orientation/4,group/64,variant/65535,status/16,
                               float(family==0),float(family==1),float(family==2),1.])
        return result or [[0.]*11+[1.]]

    def rec_zero(self,batch=1,device=None):
        device=device or next(self.parameters()).device
        return torch.zeros(batch,self.rec_hidden,device=device)

    def rec_advance(self,h,events):
        """One lane-memory step from a (B,REC_EVENT_DIM) executed-event batch."""
        return self.rec_gru(self.rec_event(events.to(dtype=next(self.rec_event.parameters()).dtype)),h)

    def encode_states(self,states,histories,rec=None):
        device=next(self.parameters()).device;objects=[self._objects(s) for s in states];width=max(map(len,objects))
        data=torch.zeros((len(states),width,12),device=device);padding=torch.ones((len(states),width),dtype=torch.bool,device=device)
        for i,rows in enumerate(objects):data[i,:len(rows)]=torch.tensor(rows,device=device);padding[i,:len(rows)]=False
        encoded=self.relations(self.object_encoder(data),src_key_padding_mask=padding)
        pooled=encoded.masked_fill(padding[:,:,None],0).sum(1)/(~padding).sum(1,keepdim=True).clamp_min(1)
        glob=torch.tensor([[s.difficulty/2,s.ticks/5000,s.dump_count/3,float(s.selected_active),s.selected_type/7,s.selected_orientation/3,s.progress(),1.] for s in states],device=device)
        history_tokens=[];history_padding=[];object_maps=[]
        for state,events in zip(states,histories):
            rows,mask=history_features(events,state.ticks,self.config.history_length);rows=rows if self.v2 else np.concatenate((rows[:,:23],rows[:,24:25]),1);x=self.history_encoder(torch.tensor(rows,device=device))
            if not mask.any():x=torch.cat((torch.zeros_like(x[:1]),x[1:]));mask[0]=True
            history_tokens.append(x);history_padding.append(torch.tensor(~mask,device=device))
        for i,state in enumerate(states):
            mapping={};offset=0
            for family,rows in enumerate((state.targets,state.conveyor,state.dump)):
                for row in rows:mapping[(family,row[0])]=encoded[i,offset];offset+=1
            object_maps.append(mapping)
        selected=torch.tensor([[float(s.selected_active),s.selected_type/7,s.selected_orientation/3,1.] for s in states],device=device)
        rejection=[build_rejection_index(events) for events in histories] if self.rejection_history_features else None
        global_context=pooled+self.global_encoder(glob)
        if self.v6:
            if rec is None:rec=self.rec_zero(len(states),device)
            global_context=global_context+self.rec_proj(rec.to(dtype=global_context.dtype))
        return {"global":global_context,"objects":object_maps,"history":torch.stack(history_tokens),"history_padding":torch.stack(history_padding),"selected":self.selected_encoder(selected),"rejection":rejection}

    def candidate_features(self,encoded,states,candidate_sets):
        device=encoded["global"].device;env=[];records=[];group=[];piece_embeddings=[];target_embeddings=[];rejection=encoded.get("rejection")
        zero=torch.zeros(self.config.hidden_dim,device=device)
        for i,(state,candidates) in enumerate(zip(states,candidate_sets)):
            pieces={r[0]:r for r in state.conveyor};targets={r[0]:r for r in state.targets}
            for c in candidates:
                piece=pieces.get(c.piece_id,(-1,state.selected_type,state.selected_orientation,0,0));target=targets.get(c.target_id,(-1,0,0,0,0,0,0));env.append(i)
                numeric=[piece[1]/7,piece[2]/3,piece[3]/640,piece[4]/400,target[1]/640,target[2]/400,c.duration/64]
                if self.v2:numeric.extend([((piece[2]+c.rotation_delta)%4)/3,(c.rotation_delta+1+int(c.kind==CandidateKind.TRY))/5])
                if self.rejection_history_features:numeric.extend(candidate_rejection_features(rejection[i] if rejection is not None else None,state,c))
                records.append((c,numeric));group.append(group_features(state,c))
                piece_embeddings.append(encoded["objects"][i].get((1,c.piece_id),encoded["selected"][i] if state.selected_active else zero))
                target_embeddings.append(encoded["objects"][i].get((0,c.target_id),zero))
        if not records:return torch.empty((0,4*self.config.hidden_dim),device=device),torch.tensor([],dtype=torch.long,device=device),None
        env_t=torch.tensor(env,device=device);k=torch.tensor([int(x[0].kind) for x in records],device=device);r=torch.tensor([x[0].rotation_delta for x in records],device=device);a=torch.tensor([x[0].anchor for x in records],device=device);numeric=torch.tensor([x[1] for x in records],device=device)
        piece=torch.stack(piece_embeddings);target=torch.stack(target_embeddings)
        kind_emb=self.kind_embedding(k);rotation_emb=self.rotation_embedding(r);anchor_emb=self.anchor_embedding(a)
        base=self.candidate_encoder(torch.cat((kind_emb,rotation_emb,anchor_emb,numeric,encoded["global"][env_t],piece,target),1))
        history,_=self.history_attention(base[:,None,:],encoded["history"][env_t],encoded["history"][env_t],key_padding_mask=encoded["history_padding"][env_t],need_weights=False)
        # MultiheadAttention produces NaN when every history position is padded.
        empty=encoded["history_padding"][env_t].all(1);history=history[:,0,:];history=torch.where(empty[:,None],torch.zeros_like(history),history)
        parts={"global":encoded["global"][env_t],"kind":kind_emb,"rotation":rotation_emb,"anchor":anchor_emb,
               "numeric":numeric,"piece":piece,"target":target,"history":history,
               "group":torch.tensor(group,dtype=torch.float32,device=device)}
        return torch.cat((encoded["global"][env_t],piece,target,base+history),1),env_t,parts

    @staticmethod
    def slice_encoded(encoded,index):
        result={"global":encoded["global"][index:index+1],"objects":[encoded["objects"][index]],"history":encoded["history"][index:index+1],"history_padding":encoded["history_padding"][index:index+1],"selected":encoded["selected"][index:index+1]}
        if encoded.get("rejection") is not None:result["rejection"]=[encoded["rejection"][index]]
        return result

    def _group_bias(self,parts):
        if parts is None or "group" not in parts:return None
        total=None
        if self.group_bias is not None:
            total=torch.tanh(self.group_bias(parts["group"]).squeeze(1))*self.config.group_bias_weight
        if self.goal_bias is not None:
            goal=torch.tanh(self.goal_bias(parts["group"]).squeeze(1))*self.config.goal_bias_weight
            total=goal if total is None else total+goal
        return total

    def _terms_q(self,terms,parts):
        ctx=parts["global"];total=None
        for name in ("kind","rotation","anchor","target","piece","numeric"):
            value=terms[name](torch.cat((ctx,parts[name]),1))
            total=value if total is None else total+value
        total=total+terms["history"](parts["history"])
        return total.squeeze(1)

    def forward(self,states,histories,candidate_sets,twin=False):
        encoded=self.encode_states(states,histories);return self.score_encoded(encoded,states,candidate_sets,twin)

    def score_encoded(self,encoded,states,candidate_sets,twin=False):
        joined,env_t,parts=self.candidate_features(encoded,states,candidate_sets)
        if not len(joined):return joined.new_empty(0),joined.new_empty(0),env_t
        acceptance=self.acceptance_head(joined).squeeze(1);bias=self._group_bias(parts)
        if self.v3:
            q_a=self._terms_q(self.q_terms,parts)
            q=torch.minimum(q_a,self._terms_q(self.q_terms_b,parts)) if twin else q_a
            if bias is not None:q=q+bias
            return q,acceptance,env_t
        if self.v4:
            q_a=self.q_joint(joined).squeeze(1)
            q=torch.minimum(q_a,self.q_joint_b(joined).squeeze(1)) if twin else q_a
            if bias is not None:q=q+bias
            return q,acceptance,env_t
        q_input=torch.cat((joined,torch.sigmoid(acceptance.detach())[:,None]),1) if self.v2 else joined
        q=self.q_head(q_input).squeeze(1)
        if bias is not None:q=q+bias
        return q,acceptance,env_t

    def score_selection(self,encoded,states,candidate_sets):
        """First critic + acceptance only — what selection-time argmax needs.

        The bootstrap selection never consults the second online critic, and the
        deployed extractor likewise only needs Q_a and the acceptance ordering.
        Skipping the unused twin halves the candidate forward during selection.
        """
        joined,env_t,parts=self.candidate_features(encoded,states,candidate_sets)
        if not len(joined):return joined.new_empty(0),joined.new_empty(0),env_t
        acceptance=self.acceptance_head(joined).squeeze(1);bias=self._group_bias(parts)
        if self.v3:
            q=self._terms_q(self.q_terms,parts)
        elif self.v4:
            q=self.q_joint(joined).squeeze(1)
        else:
            q_input=torch.cat((joined,torch.sigmoid(acceptance.detach())[:,None]),1) if self.v2 else joined
            q=self.q_head(q_input).squeeze(1)
        if bias is not None:q=q+bias
        return q,acceptance,env_t

    def score_encoded_both(self,encoded,states,candidate_sets):
        """Return both independent critics for a v3/v4 clipped Double-Q update."""
        joined,env_t,parts=self.candidate_features(encoded,states,candidate_sets)
        if not len(joined):
            empty=joined.new_empty(0)
            return empty,empty,empty,env_t
        acceptance=self.acceptance_head(joined).squeeze(1);bias=self._group_bias(parts)
        if self.v4:
            q_a=self.q_joint(joined).squeeze(1);q_b=self.q_joint_b(joined).squeeze(1)
        else:
            q_a=self._terms_q(self.q_terms,parts);q_b=self._terms_q(self.q_terms_b,parts)
        if bias is not None:q_a=q_a+bias;q_b=q_b+bias
        return q_a,q_b,acceptance,env_t

    def score_chunked(self,states,histories,candidate_sets):
        # State sharing is preserved per call; callers bound candidate sets per environment.
        return self(states,histories,candidate_sets)[0]

    def progress_scores(self,encoded,states,candidate_sets):
        """Per-candidate expected one-step Δprogress, or None when the head is off."""
        if self.progress_head is None:return None
        joined,_,_=self.candidate_features(encoded,states,candidate_sets)
        if not len(joined):return joined.new_empty(0)
        return self.progress_head(joined).squeeze(1)

@dataclass
class ReplayEntry:
    environment_id:int;episode_id:int;sequence:int;state:VisibleState;history:tuple;candidate:CandidateOption
    reward:float;elapsed_ticks:int;next_state:VisibleState;next_history:tuple;terminated:bool;truncated:bool
    option_outcome:int;placement_label:int=-1;level:int=0;seed:int=0;generation:int=0

class ReplayBuffer:
    def __init__(self,capacity,win_retention=16):self.capacity=int(capacity);self.win_retention=max(1,int(win_retention));self.entries=[None]*self.capacity;self.position=0;self.size=0;self.generation=0;self.wins=[];self._episodes={};self._index={};self._generation_index={};self._positive=[];self._placements=[]
    def _ensure_sampling(self):
        if hasattr(self,"_generation_index"):return
        self._generation_index={};self._positive=[];self._placements=[]
        for slot,row in enumerate(self.entries):
            if row is None:continue
            self._generation_index[row.generation]=slot
            if row.reward>0 or row.placement_label==1:self._positive.append(row.generation)
            if row.placement_label>=0:self._placements.append(row.generation)
    def add(self,entry,preserve_generation=False):
        old=self.entries[self.position]
        if old is not None:
            self._ensure_sampling();self._generation_index.pop(old.generation,None)
            self._index.pop((old.environment_id,old.episode_id,old.sequence),None);old_key=(old.environment_id,old.episode_id)
            if old_key in self._episodes:
                self._episodes[old_key]=[row for row in self._episodes[old_key] if row.generation!=old.generation]
                if not self._episodes[old_key]:del self._episodes[old_key]
        if preserve_generation:self.generation=max(self.generation,entry.generation)
        else:self.generation+=1;entry.generation=self.generation
        self.entries[self.position]=entry;self._index[(entry.environment_id,entry.episode_id,entry.sequence)]=(self.position,entry.generation);self._generation_index[entry.generation]=self.position
        if entry.reward>0 or entry.placement_label==1:self._positive.append(entry.generation)
        if entry.placement_label>=0:self._placements.append(entry.generation)
        if len(self._positive)>self.capacity*2:self._positive=[g for g in self._positive if g in self._generation_index]
        if len(self._placements)>self.capacity*2:self._placements=[g for g in self._placements if g in self._generation_index]
        self.position=(self.position+1)%self.capacity;self.size=min(self.size+1,self.capacity)
        key=(entry.environment_id,entry.episode_id);self._episodes.setdefault(key,[]).append(entry)
        if entry.terminated or entry.truncated:
            if entry.terminated and entry.next_state.status==1:
                self.wins.append(tuple(self._episodes[key]));self.wins=self.wins[-getattr(self,"win_retention",16):]
            del self._episodes[key]
    def ordered(self):
        start=(self.position-self.size)%self.capacity;return [self.entries[(start+i)%self.capacity] for i in range(self.size)]
    def _at(self,index):
        if not 0<=index<self.size:raise IndexError(index)
        return self.entries[((self.position-self.size)%self.capacity+index)%self.capacity]
    def _get(self,key):
        found=self._index.get(key)
        if found is None:return None
        slot,generation=found;entry=self.entries[slot]
        return entry if entry is not None and entry.generation==generation else None
    def n_step(self,index,n,gamma,truncate_as_terminal=True):
        first=self._at(index);reward=0.;elapsed=0;last=None
        return self._n_step_first(first,n,gamma,truncate_as_terminal)
    def _n_step_first(self,first,n,gamma,truncate_as_terminal=True):
        reward=0.;elapsed=0;last=None
        for offset in range(n):
            row=self._get((first.environment_id,first.episode_id,first.sequence+offset))
            if row is None:return None
            reward+=(gamma**elapsed)*row.reward;elapsed+=row.elapsed_ticks;last=row
            if row.terminated or row.truncated:break
        if last is None:return None
        terminal=last.terminated or (last.truncated and truncate_as_terminal)
        return first,reward,elapsed,last.next_state,last.next_history,terminal
    def _sample_generation(self,values,rng):
        self._ensure_sampling()
        for _ in range(32):
            if not values:return None
            generation=values[rng.randrange(len(values))];slot=self._generation_index.get(generation)
            if slot is not None:return self.entries[slot]
        return None
    def sample_mixture(self,batch_size,n,gamma,truncate_as_terminal=True,rng=None,positive_fraction=.25,placement_fraction=.25,stratum_cap=False,weight_mode="exact"):
        """Informative/uniform mixture with exact or unweighted batch contributions.

        ``weight_mode="exact"`` is the historical inverse-probability correction;
        note its expectation equals plain uniform sampling, so the stratum
        oversampling cancels out in the mean gradient. ``"unweighted"`` lets the
        mixture proportions act directly on the loss mass. ``stratum_cap`` shrinks
        each stratum's batch share so its requested draw count never exceeds the
        pool size, preventing a handful of early entries from filling a quarter of
        every batch.
        """
        rng=rng or random;self._ensure_sampling();positive=[g for g in self._positive if g in self._generation_index];placements=[g for g in self._placements if g in self._generation_index];positive_set=set(positive);placement_set=set(placements)
        p_positive=positive_fraction if positive else 0.;p_placement=placement_fraction if placements else 0.
        if stratum_cap:
            p_positive=min(p_positive,len(positive)/batch_size);p_placement=min(p_placement,len(placements)/batch_size)
        p_uniform=1-p_positive-p_placement
        result=[];attempts=0
        while len(result)<batch_size and attempts<batch_size*100:
            attempts+=1;draw=rng.random()
            pool=positive if draw<p_positive else placements if draw<p_positive+p_placement else None
            first=self._sample_generation(pool,rng) if pool is not None else self._at(rng.randrange(self.size))
            sample=self._n_step_first(first,n,gamma,truncate_as_terminal)
            if sample is None:continue
            probability=p_uniform/self.size
            if first.generation in positive_set:probability+=p_positive/len(positive)
            if first.generation in placement_set:probability+=p_placement/len(placements)
            weight=1.0 if weight_mode=="unweighted" else p_uniform/(self.size*probability)
            result.append(sample+(weight,))
        if len(result)<batch_size:raise ValueError("insufficient complete sequences for replay mixture")
        return result
    def sample_sequences(self,num,length,min_len,rng=None):
        """Sample up to ``num`` contiguous (environment,episode,sequence) chains.

        Each chain is a list of consecutive ReplayEntry objects following real
        episode continuity (the same successor index the n-step sampler uses); a
        chain stops at the first missing/terminal entry. Only chains of at least
        ``min_len`` entries are kept, so recurrent training always has burn-in.
        """
        rng=rng or random;self._ensure_sampling()
        if not self.size:raise ValueError("empty replay")
        result=[];attempts=0
        while len(result)<num and attempts<num*60:
            attempts+=1
            first=self._at(rng.randrange(self.size))
            if first is None or first.terminated or first.truncated:continue
            chain=[first];current=first
            for _ in range(length-1):
                nxt=self._get((current.environment_id,current.episode_id,current.sequence+1))
                if nxt is None:break
                chain.append(nxt);current=nxt
                if nxt.terminated or nxt.truncated:break
            if len(chain)>=min_len:result.append(chain)
        if len(result)<num:raise ValueError("insufficient contiguous chains for recurrent update")
        return result
    def sample(self,batch_size,n,gamma,truncate_as_terminal=True,rng=None):
        if not self.size:raise ValueError("empty replay")
        rng=rng or random;result=[]
        for _ in range(max(100,batch_size*20)):
            sample=self.n_step(rng.randrange(self.size),n,gamma,truncate_as_terminal)
            if sample is not None:result.append(sample)
            if len(result)==batch_size:return result
        # Sparse startup buffers may have very few complete sequences. Scan once
        # for correctness rather than silently shortening their returns.
        valid=[self.n_step(i,n,gamma,truncate_as_terminal) for i in range(self.size)];valid=[x for x in valid if x is not None]
        if not valid:raise ValueError("no complete n-step sequences in replay")
        return result+[rng.choice(valid) for _ in range(batch_size-len(result))]
    def save(self,path):
        path=Path(path);tmp=path.with_suffix(path.suffix+".tmp")
        with tmp.open("wb") as stream:pickle.dump(self,stream);stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,path)
    @classmethod
    def load(cls,path):
        with Path(path).open("rb") as stream:value=pickle.load(stream)
        if not isinstance(value,cls):raise ValueError("invalid replay")
        value._ensure_sampling()
        for key,(slot,generation) in value._index.items():
            if value.entries[slot] is None or value.entries[slot].generation!=generation:raise ValueError("stale replay index")
        return value

class ReplayJournal:
    """Crash-tolerant compressed append-only replay persistence."""
    HEADER=struct.Struct("<QII") # generation, compressed length, crc32
    def __init__(self,path,capacity,create=True):
        self.path=Path(path);self.capacity=capacity;self.records=0;self.bytes_written=0
        if create:self.path.parent.mkdir(parents=True,exist_ok=True);self.path.touch(exist_ok=True)
    def append(self,entry):
        payload=zlib.compress(pickle.dumps(entry,protocol=5),level=3);header=self.HEADER.pack(entry.generation,len(payload),zlib.crc32(payload));data=header+payload
        with self.path.open("ab") as stream:stream.write(data)
        self.records+=1;self.bytes_written+=len(data)
        return len(data)
    def sync(self):
        with self.path.open("ab") as stream:stream.flush();os.fsync(stream.fileno())
    def iter_records(self,boundary=None):
        """Yield (entry,end-offset) records and reject duplicate/nonmonotonic generations."""
        limit=self.path.stat().st_size if boundary is None else boundary
        if limit<0 or limit>self.path.stat().st_size:raise ValueError("journal boundary exceeds file size")
        previous=None
        with self.path.open("rb") as stream:
            while stream.tell()<limit:
                header=stream.read(self.HEADER.size)
                if len(header)!=self.HEADER.size:raise ValueError("truncated journal header")
                recorded,length,crc=self.HEADER.unpack(header);payload=stream.read(length)
                end=stream.tell()
                if end>limit or len(payload)!=length:raise ValueError("truncated journal payload")
                if zlib.crc32(payload)!=crc:raise ValueError("journal CRC mismatch")
                entry=pickle.loads(zlib.decompress(payload))
                if entry.generation!=recorded:raise ValueError("journal header/payload generation mismatch")
                if previous is not None and recorded!=previous+1:raise ValueError("duplicate or discontinuous journal generation")
                previous=recorded;yield entry,end
            if stream.tell()!=limit:raise ValueError("journal boundary is not a record boundary")
    def iter_entries(self,generation=None,boundary=None):
        for entry,_ in self.iter_records(boundary):
            if generation is None or entry.generation<=generation:yield entry
    def load(self,generation=None,boundary=None,repair=False):
        replay=ReplayBuffer(self.capacity);valid_end=0
        for entry,end in self.iter_records(boundary):
            valid_end=end;self.records+=1
            if generation is None or entry.generation<=generation:replay.add(entry,preserve_generation=True)
        expected=0 if replay.size==0 else replay.generation
        if generation is not None and expected!=generation:raise ValueError("committed replay generation is absent from journal")
        if repair and boundary is not None and boundary<self.path.stat().st_size:
            with self.path.open("r+b") as stream:stream.truncate(boundary);stream.flush();os.fsync(stream.fileno())
        return replay,valid_end
    def boundary_for_generation(self,generation):
        if generation==0:return 0
        for entry,end in self.iter_records():
            if entry.generation==generation:return end
            if entry.generation>generation:break
        raise ValueError("committed generation is absent from journal")
    def compact_to(self,replay,path):
        """Write a new durable journal; the active file is never replaced in-place."""
        path=Path(path);tmp=path.with_suffix(path.suffix+".tmp")
        if tmp.exists():tmp.unlink()
        replacement=ReplayJournal(tmp,self.capacity)
        for entry in replay.ordered():replacement.append(entry)
        replacement.sync();os.replace(tmp,path)
        result=ReplayJournal(path,self.capacity);result.records=replay.size;result.bytes_written=replacement.bytes_written
        return result

class CandidateCache:
    """Bounded memo of ``enumerate_candidates`` results keyed by visible state.

    Enumeration is a pure function of the visible state, so caching never changes
    any candidate set; it only removes repeated Python quadruple loops from the
    bootstrap path. Budgeted by total cached candidates to keep memory bounded.
    """
    def __init__(self,max_candidates=0):
        self.max_candidates=int(max_candidates);self._store=collections.OrderedDict();self._used=0;self.hits=0;self.misses=0
    def get(self,state):
        if self.max_candidates<=0:return enumerate_candidates(state)
        cached=self._store.get(state)
        if cached is not None:
            self.hits+=1;self._store.move_to_end(state);return cached
        self.misses+=1;choices=enumerate_candidates(state);self._store[state]=choices;self._used+=len(choices)
        while self._used>self.max_candidates and len(self._store)>1:
            _,evicted=self._store.popitem(last=False);self._used-=len(evicted)
        return choices
    def hit_fraction(self):
        total=self.hits+self.misses
        return self.hits/total if total else 0.

def propose_indices(acceptance,candidates,k):
    """Bounded, structure-only candidate proposal for the v3 arm.

    Keeps a round-robin balanced quota from every present candidate family,
    ordered within each family by the *learned* acceptance score. It never
    queries native placement validity and never hard-removes a family: families
    are interleaved, so a large family cannot dominate by count. Training
    exploration still samples all candidates uniformly, so no candidate becomes
    permanently unreachable.
    """
    n=len(candidates)
    if k<=0 or k>=n:return list(range(n))
    buckets={};kinds=[]
    for index,candidate in enumerate(candidates):
        bucket=buckets.get(candidate.kind)
        if bucket is None:buckets[candidate.kind]=bucket=[];kinds.append(candidate.kind)
        bucket.append(index)
    # A stable global order by descending acceptance, restricted to one family,
    # equals that family's (-score, index) sort; ties break by ascending index in
    # both cases. Sorting once globally also avoids per-element float() casts.
    if isinstance(acceptance,torch.Tensor):
        order=torch.argsort(-acceptance.detach(),stable=True).tolist()
        by_family={kind:[] for kind in kinds}
        for index in order:by_family[candidates[index].kind].append(index)
    else:
        by_family={}
        for kind in kinds:
            indices=buckets[kind];by_family[kind]=sorted(indices,key=lambda i:(-float(acceptance[i]),i))
    cursor={kind:0 for kind in kinds};chosen=[]
    while len(chosen)<k:
        progress=False
        for kind in kinds:
            if len(chosen)>=k:break
            indices=by_family[kind]
            if cursor[kind]<len(indices):chosen.append(indices[cursor[kind]]);cursor[kind]+=1;progress=True
        if not progress:break
    return chosen

def focal_bce_with_logits(logits,targets,gamma=0.,positive_weight=1.):
    """Class-balanced focal BCE for the executed-outcome acceptance head."""
    weight=torch.full_like(logits,float(positive_weight));weight=torch.where(targets>0,weight,torch.ones_like(weight))
    loss=F.binary_cross_entropy_with_logits(logits,targets,reduction="none",weight=weight)
    if gamma<=0:return loss
    probability=torch.sigmoid(logits);pt=torch.where(targets>0,probability,1-probability)
    return loss*((1-pt).clamp_min(1e-6)**gamma)

def double_dqn_targets(rewards,elapsed,terminal,next_online,next_target,env_index,gamma):
    values=[]
    for i in range(len(rewards)):
        candidates=torch.nonzero(env_index==i).flatten()
        bootstrap=torch.tensor(0.,device=rewards.device)
        if not bool(terminal[i]) and len(candidates):
            chosen=candidates[torch.argmax(next_online[candidates])];bootstrap=next_target[chosen]
        values.append(rewards[i]+(gamma**elapsed[i])*bootstrap)
    return torch.stack(values)

class DoubleDQN:
    def __init__(self,config,device="cpu"):
        self.config=config.validate();self.device=torch.device(device);self.online=CandidateQNetwork(config).to(self.device);self.target=CandidateQNetwork(config).to(self.device);self.target.load_state_dict(self.online.state_dict());self.target.eval()
        if config.freeze_base:
            for name,parameter in self.online.named_parameters():
                if not (name.startswith("group_bias") or name.startswith("goal_bias")):
                    parameter.requires_grad_(False)
        self.optimizer=torch.optim.Adam([p for p in self.online.parameters() if p.requires_grad],lr=config.learning_rate);self.updates=0;self.enumerator=CandidateCache(config.bootstrap_enumeration_cache);self.lane_h=None
    def _slice_multi(self,encoded,indices):
        # Slice one encoded batch into selected rows (an index may repeat, so one
        # state's candidate chunks share a single forward with their own rows).
        index=torch.as_tensor(list(indices),device=encoded["global"].device,dtype=torch.long)
        result={"global":encoded["global"][index],"objects":[encoded["objects"][i] for i in indices],"history":encoded["history"][index],"history_padding":encoded["history_padding"][index],"selected":encoded["selected"][index]}
        if encoded.get("rejection") is not None:result["rejection"]=[encoded["rejection"][i] for i in indices]
        return result
    def _proposal_bootstraps(self,samples,replay=None):
        """Batched acceptance-proposal bootstrap for the v3/v4/v5/v6 architectures.

        Scores every unique next state of the update batch together while keeping
        the historical per-sample semantics identical: per-chunk proposal
        restriction, online-first argmax selection, clipped target evaluation,
        and a strict-improvement max across chunks. Returns the per-sample
        bootstrap tensor plus within-state diagnostics that measure whether Q
        discriminates actions at all (the quantity the old telemetry could not
        see).
        """
        device=self.device;n=len(samples);bootstraps=[torch.zeros((),device=device) for _ in range(n)]
        unique={};u_states=[];u_histories=[];u_choices=[];slot=[]
        for i,x in enumerate(samples):
            if bool(x[5]):slot.append(None);continue
            key=(x[3],x[4])
            idx=unique.get(key)
            if idx is None:
                choices=self.enumerator.get(x[3])
                if not choices:slot.append(None);continue
                idx=len(u_states);unique[key]=idx;u_states.append(x[3]);u_histories.append(x[4]);u_choices.append(choices)
            slot.append(idx)
        stats={}
        if not u_states:return torch.stack(bootstraps),stats
        with torch.no_grad():
            self.online.eval();self.target.eval()
            online_encoded=self.online.encode_states(u_states,u_histories);target_encoded=self.target.encode_states(u_states,u_histories)
            units=[(u,start,u_choices[u][start:start+self.config.candidate_chunk_size]) for u in range(len(u_states)) for start in range(0,len(u_choices[u]),self.config.candidate_chunk_size)]
            groups=[];current=[];total=0
            for unit in units:
                size=len(unit[2])
                if current and total+size>self.config.candidate_chunk_size:groups.append(current);current=[];total=0
                current.append(unit);total+=size
            if current:groups.append(current)
            best_selection=[None]*len(u_states);best_choice=[None]*len(u_states)
            raw_q=[[] for _ in u_states];raw_accept=[[] for _ in u_states]
            for group in groups:
                rows=[u for u,_,_ in group];counts=[len(c) for _,_,c in group]
                online_a,online_accept,_=self.online.score_selection(self._slice_multi(online_encoded,rows),[u_states[u] for u in rows],[c for _,_,c in group])
                split_q=torch.split(online_a,counts);split_accept=torch.split(online_accept,counts)
                for position,(u,_,chunk) in enumerate(group):
                    selection=online_a_part=split_q[position];accept=split_accept[position]
                    raw_q[u].append(online_a_part);raw_accept[u].append(accept)
                    if self.config.acceptance_proposal>0:
                        keep=propose_indices(accept,chunk,self.config.acceptance_proposal)
                        allowed=torch.full_like(selection,float("-inf"));allowed[keep]=selection[keep];selection=allowed
                    local=int(torch.argmax(selection))
                    # TD3 convention: the actor/behaviour action is chosen by the
                    # first online critic, and only the *target* is clipped by the
                    # two critics. Using the min for selection would systematically
                    # undervalue high-variance placement actions and favour idle.
                    if best_selection[u] is None or selection[local]>best_selection[u]:best_selection[u]=selection[local];best_choice[u]=(u,chunk[local])
            # The target twin only needs the one selected candidate per unique state;
            # scoring the full next-state set through the target critics was pure waste.
            live=[choice for choice in best_choice if choice is not None]
            values={}
            if live:
                target_a,target_b,_,_=self.target.score_encoded_both(self._slice_multi(target_encoded,[u for u,_ in live]),[u_states[u] for u,_ in live],[(candidate,) for _,candidate in live])
                minimum=torch.minimum(target_a,target_b)
                for row,(u,_) in enumerate(live):values[u]=minimum[row]
            self.online.train()
        for i,idx in enumerate(slot):
            if idx is not None and idx in values:bootstraps[i]=values[idx]
        per_state_q=[torch.cat(raw_q[u]) for u in range(len(u_states)) if raw_q[u]]
        spreads=[float(t.std()) for t in per_state_q if len(t)>1];means=[float(t.mean()) for t in per_state_q]
        if spreads:stats["q_within_state_std"]=float(np.mean(spreads))
        if len(means)>1:stats["q_across_state_std"]=float(np.std(means))
        weights=[float(x[6]) if len(x)>6 else 1. for x in samples]
        if weights and sum(weights)>0:stats["positive_weight_mass_share"]=float(sum(w for w,x in zip(weights,samples) if x[0].reward>0 or x[0].placement_label==1)/sum(weights))
        if replay is not None:
            q_ranks=[];accept_ranks=[];in_proposal=[]
            for i,x in enumerate(samples):
                idx=slot[i]
                if idx is None or not raw_q[idx]:continue
                first=x[0];nxt=replay._get((first.environment_id,first.episode_id,first.sequence+self.config.n_step))
                if nxt is None:continue
                choices=u_choices[idx];position=list(choices).index(nxt.candidate) if nxt.candidate in choices else None
                if position is None:continue
                q=torch.cat(raw_q[idx]);acceptance=torch.cat(raw_accept[idx])
                q_ranks.append(int((q>q[position]).sum())+1);accept_ranks.append(int((acceptance>acceptance[position]).sum())+1)
                if self.config.acceptance_proposal>0:in_proposal.append(int(position in set(propose_indices(acceptance,choices,self.config.acceptance_proposal))))
            if q_ranks:
                stats["executed_action_rank_median"]=float(np.median(q_ranks));stats["executed_action_top4_fraction"]=float(np.mean([r<=4 for r in q_ranks]));stats["executed_action_count"]=len(q_ranks);stats["acceptance_action_rank_median"]=float(np.median(accept_ranks))
                if in_proposal:stats["executed_action_in_proposal_fraction"]=float(np.mean(in_proposal))
        return torch.stack(bootstraps),stats
    def ensure_lanes(self,count):
        """Per-lane recurrent rollout memory; fresh zeros (also on lane-count change)."""
        if not self.online.v6:return None
        if getattr(self,"lane_h",None) is None or self.lane_h.shape[0]!=count:self.lane_h=self.online.rec_zero(count,self.device)
        return self.lane_h
    def reset_lane(self,index):
        if getattr(self,"lane_h",None) is not None:
            with torch.no_grad():self.lane_h[index]=self.online.rec_zero(1,self.device)
    def advance_lanes(self,indexes,events):
        """Rollout lane update from executed-option event vectors (no grad)."""
        if not self.online.v6 or not len(list(indexes)):return
        with torch.no_grad():
            idx=torch.tensor(list(indexes),device=self.lane_h.device)
            updated=self.online.rec_advance(self.lane_h[idx],torch.tensor(events,device=self.lane_h.device)).detach()
            self.lane_h[idx]=updated
    def lane_rows(self):
        """Detached lane-memory copy for selection (None for non-recurrent architectures)."""
        if not self.online.v6 or getattr(self,"lane_h",None) is None:return None
        return self.lane_h.clone().detach()
    def _bootstrap_recurrent(self,next_state,next_history,h):
        """Proposal-restricted clipped Double-Q bootstrap for one state under lane memory h.

        Mirrors ``_proposal_bootstraps`` semantics (online-first selection, clipped target
        evaluation, strict-improvement chunk max) for a single recurrent bootstrap step.
        """
        choices=self.enumerator.get(next_state)
        if not choices:return torch.zeros((),device=self.device)
        online_encoded=self.online.encode_states([next_state],[next_history],rec=h)
        target_encoded=self.target.encode_states([next_state],[next_history],rec=h)
        best_online=None;best_target=None
        for start in range(0,len(choices),self.config.candidate_chunk_size):
            chunk=choices[start:start+self.config.candidate_chunk_size]
            online_a,online_accept,_=self.online.score_selection(online_encoded,[next_state],[chunk])
            target_a,target_b,_,_=self.target.score_encoded_both(target_encoded,[next_state],[chunk])
            selection=online_a
            if self.config.acceptance_proposal>0:
                keep=propose_indices(online_accept,chunk,self.config.acceptance_proposal)
                allowed=torch.full_like(selection,float("-inf"));allowed[keep]=selection[keep];selection=allowed
            local=int(torch.argmax(selection));value=torch.minimum(target_a,target_b)[local]
            if best_online is None or selection[local]>best_online:best_online=selection[local];best_target=value
        return best_target
    def train_seq_batch(self,sequences):
        """Recurrent (v6) update on contiguous executed chains with burn-in warm-up.

        Per chain: the lane state is warmed up detached for the first ``rec_burn_in``
        executed-option events, then every remaining step contributes a TD(0) Double-Q
        update whose current-state forward AND bootstrap forward see the recurrent
        global context, with gradients flowing through the GRU across the training
        window. Event features come only from stored executed outcomes — no simulator
        query, no validity oracle.
        """
        started=time.perf_counter();self.online.train();self.target.eval()
        td_terms=[];aux_terms=[];q_values=[];target_values=[]
        for seq in sequences:
            events=torch.tensor([rec_event_vector(int(e.candidate.kind),e.candidate.rotation_delta,e.candidate.anchor,
                e.candidate.duration,e.option_outcome,e.next_state.progress()-e.state.progress(),e.elapsed_ticks) for e in seq],device=self.device)
            h=self.online.rec_zero(1,self.device)
            warm=min(self.config.rec_burn_in,len(seq)-1)
            with torch.no_grad():
                for i in range(warm):h=self.online.rec_advance(h,events[i:i+1])
            for i in range(warm,len(seq)):
                e=seq[i]
                h_next=self.online.rec_advance(h,events[i:i+1])  # grad-carrying chain across the window
                encoded=self.online.encode_states([e.state],[e.history],rec=h)
                q_a,q_b,acceptance,_=self.online.score_encoded_both(encoded,[e.state],[(e.candidate,)])
                terminal=e.terminated or (e.truncated and self.config.truncate_as_terminal)
                with torch.no_grad():
                    bootstrap=torch.zeros((),device=self.device) if terminal else self._bootstrap_recurrent(e.next_state,e.next_history,h_next.detach())
                target_value=(e.reward+(self.config.gamma_per_tick**e.elapsed_ticks)*bootstrap).reshape(1)
                td_terms.append(0.5*(F.smooth_l1_loss(q_a,target_value)+F.smooth_l1_loss(q_b,target_value)))
                if e.placement_label>=0:
                    aux_terms.append(focal_bce_with_logits(acceptance,target_value.new_tensor([float(e.placement_label)]),self.config.acceptance_focal_gamma,self.config.acceptance_positive_weight))
                q_values.append(q_a.detach());target_values.append(target_value.detach())
                h=h_next
        if not td_terms:raise ValueError("recurrent window produced no training steps")
        td=sum(td_terms)/len(td_terms)
        auxiliary=sum(aux_terms)/len(aux_terms) if aux_terms else torch.zeros((),device=self.device)
        loss=td+self.config.auxiliary_loss_weight*auxiliary
        if not torch.isfinite(loss):raise FloatingPointError("non-finite AI007 recurrent loss")
        backward_started=time.perf_counter();self.optimizer.zero_grad();loss.backward()
        gradient_norm=nn.utils.clip_grad_norm_(self.online.parameters(),self.config.max_grad_norm)
        if not torch.isfinite(gradient_norm):raise FloatingPointError("non-finite AI007 recurrent gradient")
        self.optimizer.step();self.updates+=1
        if self.updates%self.config.target_update_interval==0:self.target.load_state_dict(self.online.state_dict())
        q_all=torch.cat(q_values);t_all=torch.cat(target_values)
        return {"td_loss":float(td.detach()),"auxiliary_loss":float(auxiliary.detach()),
                "q_mean":float(q_all.mean()),"q_min":float(q_all.min()),"q_max":float(q_all.max()),
                "target_mean":float(t_all.mean()),"gradient_norm":float(gradient_norm.detach()),
                "rec_steps":len(td_terms),"rec_sequences":len(sequences),
                "backward_seconds":time.perf_counter()-backward_started,"update_seconds":time.perf_counter()-started}
    def train_batch(self,samples,replay=None):
        started=time.perf_counter()
        self.online.train()
        states=[x[0].state for x in samples];histories=[x[0].history for x in samples];candidates=[(x[0].candidate,) for x in samples]
        if self.online.proposal:
            shared_encoded=self.online.encode_states(states,histories)
            q_a,q_b,acceptance,_=self.online.score_encoded_both(shared_encoded,states,candidates)
        else:
            q_a,q_b,acceptance,_=None,None,None,None
            shared_encoded=self.online.encode_states(states,histories)
            q,acceptance,_=self.online.score_encoded(shared_encoded,states,candidates);q_a=q_b=q
        progress_pred=self.online.progress_scores(shared_encoded,states,candidates) if (getattr(self.online,"progress_head",None) is not None and self.config.progress_loss_weight>0) else None
        next_states=[x[3] for x in samples];next_hist=[x[4] for x in samples]
        target_started=time.perf_counter()
        bootstrap_stats={}
        with torch.no_grad():
            rewards=torch.tensor([x[1] for x in samples],device=self.device);elapsed=torch.tensor([x[2] for x in samples],device=self.device);terminal=torch.tensor([x[5] for x in samples],device=self.device)
            if self.online.proposal:
                bootstrap_values,bootstrap_stats=self._proposal_bootstraps(samples,replay)
                target=rewards+(self.config.gamma_per_tick**elapsed)*bootstrap_values
                self.target.eval()
            else:
                self.online.eval();self.target.eval();online_encoded=self.online.encode_states(next_states,next_hist);target_encoded=self.target.encode_states(next_states,next_hist)
                bootstraps=[]
                for i,(next_state,events) in enumerate(zip(next_states,next_hist)):
                    choices=enumerate_candidates(next_state)
                    if bool(terminal[i]) or not choices:bootstraps.append(torch.tensor(0.,device=self.device));continue
                    best_online=None;best_target=None
                    for start in range(0,len(choices),self.config.candidate_chunk_size):
                        chunk=choices[start:start+self.config.candidate_chunk_size];online,_,_=self.online.score_encoded(self.online.slice_encoded(online_encoded,i),[next_state],[chunk]);target_q,_,_=self.target.score_encoded(self.target.slice_encoded(target_encoded,i),[next_state],[chunk]);index=int(torch.argmax(online))
                        if best_online is None or online[index]>best_online:best_online=online[index];best_target=target_q[index]
                    bootstraps.append(best_target)
                target=rewards+(self.config.gamma_per_tick**elapsed)*torch.stack(bootstraps)
        if not torch.isfinite(q_a).all() or not torch.isfinite(target).all():raise FloatingPointError("non-finite AI007 Q value or target")
        target_seconds=time.perf_counter()-target_started;self.online.train();weights=torch.tensor([x[6] if len(x)>6 else 1. for x in samples],device=self.device)
        td=((F.smooth_l1_loss(q_a,target,reduction="none")+F.smooth_l1_loss(q_b,target,reduction="none"))*weights).sum()/(2*weights.sum().clamp_min(1e-8))
        labels=torch.tensor([x[0].placement_label for x in samples],device=self.device);valid=labels>=0
        auxiliary=(focal_bce_with_logits(acceptance[valid],labels[valid].float(),self.config.acceptance_focal_gamma,self.config.acceptance_positive_weight)*weights[valid]).sum()/weights[valid].sum().clamp_min(1e-8) if valid.any() else q_a.sum()*0
        loss=td+self.config.auxiliary_loss_weight*auxiliary
        progress_stats={}
        if progress_pred is not None:
            progress_targets=torch.tensor([x[0].next_state.progress()-x[0].state.progress() for x in samples],device=self.device)
            progress_loss=F.smooth_l1_loss(progress_pred,progress_targets)
            loss=loss+self.config.progress_loss_weight*progress_loss
            progress_stats={"progress_loss":float(progress_loss.detach()),"progress_pred_mean":float(progress_pred.mean().detach()),"progress_target_mean":float(progress_targets.mean())}
        if not torch.isfinite(loss):raise FloatingPointError("non-finite AI007 loss")
        backward_started=time.perf_counter();self.optimizer.zero_grad();loss.backward();gradient_norm=nn.utils.clip_grad_norm_(self.online.parameters(),self.config.max_grad_norm)
        if not torch.isfinite(gradient_norm):raise FloatingPointError("non-finite AI007 gradient")
        self.optimizer.step();self.updates+=1
        if self.updates%self.config.target_update_interval==0:self.target.load_state_dict(self.online.state_dict())
        return {"td_loss":float(td.detach()),"auxiliary_loss":float(auxiliary.detach()),"q_mean":float(q_a.mean().detach()),"q_min":float(q_a.min().detach()),"q_max":float(q_a.max().detach()),"gradient_norm":float(gradient_norm.detach()),"importance_weight_mean":float(weights.mean()),"sample_positive_fraction":sum(x[0].reward>0 or x[0].placement_label==1 for x in samples)/len(samples),"sample_placement_fraction":sum(x[0].placement_label>=0 for x in samples)/len(samples),"target_seconds":target_seconds,"backward_seconds":time.perf_counter()-backward_started,"update_seconds":time.perf_counter()-started,**bootstrap_stats,**progress_stats}
    def train_goal_batch(self,features,labels):
        """Fit the zero-init goal head on own-win group preferences (head only)."""
        if getattr(self.online,"goal_bias",None) is None:
            raise ValueError("goal_bias_features must be enabled for goal-fit")
        started=time.perf_counter();self.online.train()
        logits=self.online.goal_bias(features).squeeze(1)
        loss=F.binary_cross_entropy_with_logits(logits,labels)
        if not torch.isfinite(loss):raise FloatingPointError("non-finite goal-fit loss")
        self.optimizer.zero_grad();loss.backward();gradient_norm=nn.utils.clip_grad_norm_(
            [p for p in self.online.parameters() if p.requires_grad],self.config.max_grad_norm)
        self.optimizer.step();self.updates+=1
        return {"goal_loss":float(loss.detach()),"goal_probability_mean":float(torch.sigmoid(logits).mean()),
                "goal_label_mean":float(labels.mean()),"gradient_norm":float(gradient_norm.detach()),
                "update_seconds":time.perf_counter()-started,"batch_size":len(labels)}

    def train_acceptance_batch(self,entries,positive_weight=10.0):
        """Fine-tune only the acceptance head on own executed placement attempts.

        Labels are observed native outcomes; the base Q/encoder are frozen by the
        caller. This targets the diagnostic finding that Q(accepted) ≈ Q(rejected)
        and the acceptance head has recall 0, without rewriting the policy.
        """
        started=time.perf_counter();self.online.train()
        states=[entry.state for entry in entries];histories=[entry.history for entry in entries]
        candidate_sets=[(entry.candidate,) for entry in entries]
        encoded=self.online.encode_states(states,histories)
        joined,_,_=self.online.candidate_features(encoded,states,candidate_sets)
        logits=self.online.acceptance_head(joined).squeeze(1)
        labels=torch.tensor([float(entry.placement_label) for entry in entries],device=self.device)
        loss=F.binary_cross_entropy_with_logits(
            logits,labels,pos_weight=torch.tensor([float(positive_weight)],device=self.device))
        if not torch.isfinite(loss):raise FloatingPointError("non-finite acceptance-fit loss")
        self.optimizer.zero_grad();loss.backward();gradient_norm=nn.utils.clip_grad_norm_(
            [p for p in self.online.parameters() if p.requires_grad],self.config.max_grad_norm)
        self.optimizer.step();self.updates+=1
        with torch.no_grad():
            probability=torch.sigmoid(logits)
            positive=labels>0.5
            recall=float(((probability>0.5)&positive).sum())/max(1,int(positive.sum()))
        return {"acceptance_loss":float(loss.detach()),"probability_mean":float(probability.mean()),
                "positive_probability_mean":float(probability[positive].mean()) if positive.any() else 0.,
                "recall_at_half":recall,"gradient_norm":float(gradient_norm.detach()),
                "update_seconds":time.perf_counter()-started,"batch_size":len(entries)}

    def train_group_batch(self,entries):
        """Self-supervised fit of the group-bias head on own replay transitions.

        Target = observed change in mean group-completion fraction between the
        state before and after the executed option. No simulator query and no
        hidden state; this is the same observable-outcome class as the progress
        and acceptance heads.
        """
        if getattr(self.online,"group_bias",None) is None:
            raise ValueError("group_bias_features must be enabled for group-fit")
        started=time.perf_counter();self.online.train()
        features=torch.tensor([group_features(entry.state,entry.candidate) for entry in entries],
                              dtype=torch.float32,device=self.device)
        targets=torch.tensor([group_progress(entry.next_state)-group_progress(entry.state)
                              for entry in entries],dtype=torch.float32,device=self.device)
        prediction=self.online.group_bias(features).squeeze(1)
        loss=F.smooth_l1_loss(prediction,targets)
        if not torch.isfinite(loss):raise FloatingPointError("non-finite group-fit loss")
        self.optimizer.zero_grad();loss.backward();gradient_norm=nn.utils.clip_grad_norm_(
            [p for p in self.online.parameters() if p.requires_grad],self.config.max_grad_norm)
        self.optimizer.step();self.updates+=1
        return {"group_loss":float(loss.detach()),"group_pred_mean":float(prediction.mean().detach()),
                "group_target_mean":float(targets.mean()),"gradient_norm":float(gradient_norm.detach()),
                "update_seconds":time.perf_counter()-started,"batch_size":len(entries)}

    def train_win_batch(self,batch,reference=None,kl_weight=0.0,temperature=1.0):
        """Expert-iteration supervised update for ``expert_iteration_v5``.

        Each batch item is one decision from the agent's OWN archived winning
        trajectory: the visible state and option history, the fully enumerated
        candidate set, the index of the option actually played (label), the
        discounted return-to-go recomputed from recorded option rewards along
        the win suffix, and the recorded placement outcome for the acceptance
        auxiliary. Policy cross-entropy and value regression are applied to
        both twin critics (mirroring the RL loss shape); no simulator query,
        no validity oracle, no external demonstrations can enter this path —
        WinDataset only accepts archives written by run()/evaluate().
        """
        started=time.perf_counter();self.online.train()
        states=[item["state"] for item in batch];histories=[item["history"] for item in batch]
        candidate_sets=[item["candidates"] for item in batch]
        rec=None
        if self.online.v6:
            # Reconstruct the lane memory from the archive's own executed-option
            # prefix.  No hidden state is read; the event vector is exactly the
            # observable rollout event (kind/outcome/progress/elapsed).
            rows=[]
            with torch.no_grad():
                for item in batch:
                    h=self.online.rec_zero(1,self.device)
                    for event in item.get("prefix_events",()):
                        h=self.online.rec_advance(h,torch.tensor([event],dtype=torch.float32,device=self.device))
                    rows.append(h)
            rec=torch.cat(rows) if rows else None
        encoded=self.online.encode_states(states,histories,rec=rec)
        units=[(i,start,candidate_sets[i][start:start+self.config.candidate_chunk_size])
               for i,candidates in enumerate(candidate_sets) for start in range(0,len(candidates),self.config.candidate_chunk_size)]
        groups=[];current=[];total=0
        for unit in units:
            size=len(unit[2])
            if current and total+size>self.config.candidate_chunk_size:groups.append(current);current=[];total=0
            current.append(unit);total+=size
        if current:groups.append(current)
        chunks_ref={}
        if reference is not None:
            with torch.no_grad():
                ref_encoded=reference.encode_states(states,histories,rec=rec)
                for i,candidates in enumerate(candidate_sets):
                    ref_scores=[]
                    for start in range(0,len(candidates),self.config.candidate_chunk_size):
                        chunk=candidates[start:start+self.config.candidate_chunk_size]
                        q_ref,_,_=reference.score_encoded(reference.slice_encoded(ref_encoded,i),[states[i]],[chunk])
                        ref_scores.append(q_ref)
                    chunks_ref[i]=torch.cat(ref_scores)
        chunks_a={};chunks_b={};chunks_accept={}
        for group in groups:
            rows=[i for i,_,_ in group]
            q_a,q_b,acceptance,_=self.online.score_encoded_both(self._slice_multi(encoded,rows),[states[i] for i in rows],[chunk for _,_,chunk in group])
            counts=[len(chunk) for _,_,chunk in group]
            split_a=torch.split(q_a,counts);split_b=torch.split(q_b,counts);split_acc=torch.split(acceptance,counts)
            for position,(i,_,_) in enumerate(group):
                chunks_a.setdefault(i,[]).append(split_a[position]);chunks_b.setdefault(i,[]).append(split_b[position]);chunks_accept.setdefault(i,[]).append(split_acc[position])
        policy_terms=[];value_terms=[];aux_terms=[];log_probs=[];kl_terms=[]
        for i,item in enumerate(batch):
            if i not in chunks_a:raise ValueError("win batch decision has no enumerated candidates")
            q_a_i=torch.cat(chunks_a[i]);q_b_i=torch.cat(chunks_b[i]);acceptance_i=torch.cat(chunks_accept[i])
            label=int(item["label"])
            label_tensor=torch.tensor([label],device=self.device)
            policy_terms.append(F.cross_entropy(q_a_i.unsqueeze(0),label_tensor))
            policy_terms.append(F.cross_entropy(q_b_i.unsqueeze(0),label_tensor))
            target=torch.tensor(float(item["target"]),device=self.device)
            value_terms.append(F.smooth_l1_loss(q_a_i[label],target));value_terms.append(F.smooth_l1_loss(q_b_i[label],target))
            log_probs.append(float((torch.log_softmax(q_a_i.detach(),0)[label]+torch.log_softmax(q_b_i.detach(),0)[label])/2.))
            if reference is not None and kl_weight:
                logp=F.log_softmax(q_a_i/temperature,0)
                refp=F.softmax(chunks_ref[i].detach()/temperature,0)
                kl_terms.append(F.kl_div(logp,refp,reduction="sum")*(temperature*temperature))
            placement=item.get("placement_label",-1)
            if placement>=0:
                aux_terms.append(focal_bce_with_logits(acceptance_i[label],torch.tensor(float(placement),device=self.device),self.config.acceptance_focal_gamma,self.config.acceptance_positive_weight))
        policy=sum(policy_terms)/len(policy_terms);value=sum(value_terms)/len(value_terms)
        auxiliary=sum(aux_terms)/len(aux_terms) if aux_terms else torch.zeros((),device=self.device)
        kl=sum(kl_terms)/len(kl_terms) if kl_terms else torch.zeros((),device=self.device)
        loss=self.config.supervised_policy_weight*policy+self.config.supervised_value_weight*value+self.config.auxiliary_loss_weight*auxiliary+kl_weight*kl
        if not torch.isfinite(loss):raise FloatingPointError("non-finite AI007 supervised loss")
        self.optimizer.zero_grad();loss.backward();gradient_norm=nn.utils.clip_grad_norm_(self.online.parameters(),self.config.max_grad_norm)
        if not torch.isfinite(gradient_norm):raise FloatingPointError("non-finite AI007 supervised gradient")
        self.optimizer.step();self.updates+=1
        if self.updates%self.config.target_update_interval==0:self.target.load_state_dict(self.online.state_dict())
        return {"policy_loss":float(policy.detach()),"value_loss":float(value.detach()),"supervised_auxiliary_loss":float(auxiliary.detach()),"kl_loss":float(kl.detach()),"chosen_logprob_mean":float(np.mean(log_probs)),"gradient_norm":float(gradient_norm.detach()),"update_seconds":time.perf_counter()-started,"batch_size":len(batch)}

def transition_entry(transition:OptionTransition,history_before,next_history,environment_id,config):
    label=1 if transition.placement_accepted else 0 if transition.placement_rejected else -1
    reward=option_reward(transition,config.reward_mode,config.gamma_per_tick,config.victory_bonus,config.potential_coefficient,config.truncate_as_terminal,config.time_cost_per_tick if config.architecture in ("candidate_double_dqn_v2","candidate_double_dqn_v3","candidate_double_dqn_v4","expert_iteration_v5","candidate_recurrent_v6") else 0.,config.wait_penalty)
    return ReplayEntry(environment_id,transition.episode_id,transition.sequence,transition.start_observation,tuple(history_before),transition.candidate,reward,transition.elapsed_ticks_total,transition.end_observation,tuple(next_history),transition.terminated,transition.truncated,int(transition.option_outcome),label,transition.level,transition.seed)
