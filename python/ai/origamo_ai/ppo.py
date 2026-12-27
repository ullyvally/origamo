"""PPO probability and time-aware advantage mathematics."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
import torch
from torch.distributions import Categorical
from .learning_env import SemanticActionKind

@dataclass
class ActionEvaluation:
    actions: torch.Tensor; log_prob: torch.Tensor; entropy: torch.Tensor; value: torch.Tensor

def _cat(logits): return Categorical(logits=logits)
def _gather_anchor(output,target):
    if output.target_anchor_logits is None:return output.anchor_logits
    return output.target_anchor_logits[torch.arange(len(target),device=target.device),target.clamp(0,max(0,output.target_anchor_logits.shape[1]-1))]

def evaluate_actions(output,actions):
    kind=actions[:,0].long();index=actions[:,1].long();parameter=actions[:,2].long();types=_cat(output.action_type_logits)
    logp=types.log_prob(kind);entropy=types.entropy();probs=types.probs
    pick=kind==SemanticActionKind.PICK;place=kind==SemanticActionKind.PLACE;wait=kind==SemanticActionKind.WAIT
    if pick.any():logp[pick]+=_cat(output.piece_logits[pick]).log_prob(index[pick])
    if place.any():
        logp[place]+=_cat(output.target_logits[place]).log_prob(index[place]);anchors=_gather_anchor(output,index);logp[place]+=_cat(anchors[place]).log_prob(parameter[place])
    if wait.any():logp[wait]+=_cat(output.wait_logits[wait]).log_prob(parameter[wait])
    if output.piece_logits.shape[1]:entropy+=probs[:,SemanticActionKind.PICK]*_cat(output.piece_logits).entropy()
    if output.target_logits.shape[1]:
        td=_cat(output.target_logits);te=td.entropy()
        if output.target_anchor_logits is not None:
            ae=_cat(output.target_anchor_logits).entropy();te=te+(td.probs*ae).sum(-1)
        else:te=te+_cat(output.anchor_logits).entropy()
        entropy+=probs[:,SemanticActionKind.PLACE]*te
    entropy+=probs[:,SemanticActionKind.WAIT]*_cat(output.wait_logits).entropy()
    return ActionEvaluation(actions,logp,entropy,output.value)

def sample_actions(output,deterministic=False):
    choose=lambda d: d.probs.argmax(-1) if deterministic else d.sample()
    types=_cat(output.action_type_logits);kind=choose(types);terminal=(output.action_type_logits<=-1e8).all(-1);kind=torch.where(terminal,torch.full_like(kind,int(SemanticActionKind.WAIT)),kind)
    index=torch.zeros_like(kind);parameter=torch.zeros_like(kind);pick=kind==SemanticActionKind.PICK;place=kind==SemanticActionKind.PLACE;wait=(kind==SemanticActionKind.WAIT)&~terminal
    if pick.any():index[pick]=choose(_cat(output.piece_logits[pick]))
    if place.any():
        index[place]=choose(_cat(output.target_logits[place]));anchors=_gather_anchor(output,index);parameter[place]=choose(_cat(anchors[place]))
    if wait.any():parameter[wait]=choose(_cat(output.wait_logits[wait]))
    actions=torch.stack((kind,index,parameter),-1)
    return actions,evaluate_actions(output,actions).log_prob

def time_aware_gae(rewards,values,next_values,elapsed_ticks,terminated,truncated,gamma_per_tick,gae_lambda):
    """GAE with gamma**ticks; recursion stops at terminal/truncation/reset boundaries."""
    rewards=np.asarray(rewards,np.float32);values=np.asarray(values,np.float32);next_values=np.asarray(next_values,np.float32);ticks=np.asarray(elapsed_ticks,np.float32)
    terminal=np.asarray(terminated,bool);boundary=terminal|np.asarray(truncated,bool);discount=np.power(gamma_per_tick,ticks,dtype=np.float32)
    delta=rewards+discount*next_values*(~terminal)-values;advantages=np.zeros_like(rewards);running=np.zeros(rewards.shape[1],np.float32)
    for t in range(len(rewards)-1,-1,-1):
        running=delta[t]+discount[t]*np.power(gae_lambda,ticks[t],dtype=np.float32)*(~boundary[t])*running;advantages[t]=running
    return advantages,advantages+values

def normalized(x,eps=1e-8):
    if isinstance(x,torch.Tensor):return (x-x.mean())/(x.std(unbiased=False)+eps)
    x=np.asarray(x);return (x-x.mean())/(x.std()+eps)

def ppo_loss(new,old_log_prob,advantages,returns,clip_epsilon,value_coefficient,entropy_coefficient):
    ratio=(new.log_prob-old_log_prob).exp();unclipped=ratio*advantages;clipped=ratio.clamp(1-clip_epsilon,1+clip_epsilon)*advantages
    policy=-torch.minimum(unclipped,clipped).mean();value=0.5*(new.value-returns).square().mean();entropy=new.entropy.mean();total=policy+value_coefficient*value-entropy_coefficient*entropy
    approx_kl=(old_log_prob-new.log_prob).mean();clip_fraction=((ratio-1).abs()>clip_epsilon).float().mean()
    return {'loss':total,'policy_loss':policy.detach(),'value_loss':value.detach(),'entropy':entropy.detach(),'approx_kl':approx_kl.detach(),'clip_fraction':clip_fraction.detach()}

@dataclass
class AuxiliaryEvaluation:
    loss: torch.Tensor; accepted: int; rejected: int; precision: float | None; recall: float | None
    pr_auc: float | None; brier: float | None; false_negative_rate: float | None

def placement_outcome_loss(output,actions,outcomes,positive_weight=1.0):
    """Supervise only executed PLACE actions with native accepted/rejected outcomes."""
    place=actions[:,0].long()==SemanticActionKind.PLACE;outcomes=outcomes.long();known=place&((outcomes==3)|(outcomes==4))
    if not known.any():
        zero=output.value.sum()*0
        return AuxiliaryEvaluation(zero,0,0,None,None,None,None,None)
    rows=torch.arange(len(actions),device=actions.device);target=actions[:,1].long();anchor=actions[:,2].long();logits=output.placement_feasibility_logits[rows,target.clamp(0,output.placement_feasibility_logits.shape[1]-1),anchor.clamp(0,3)][known];labels=(outcomes[known]==3).float()
    weight=logits.new_tensor(float(positive_weight));loss=torch.nn.functional.binary_cross_entropy_with_logits(logits,labels,pos_weight=weight)
    probabilities=torch.sigmoid(logits.detach());prediction=probabilities>=.5;positive=labels.bool();tp=int((prediction&positive).sum());fp=int((prediction&~positive).sum());fn=int((~prediction&positive).sum());accepted=int(positive.sum());rejected=len(labels)-accepted
    precision=tp/(tp+fp) if tp+fp else None;recall=tp/accepted if accepted else None;fnr=fn/accepted if accepted else None;brier=float((probabilities-labels).square().mean())
    pr_auc=None
    if accepted and rejected:
        order=torch.argsort(probabilities,descending=True);ranked=positive[order].float();precision_curve=torch.cumsum(ranked,0)/torch.arange(1,len(ranked)+1,device=ranked.device);pr_auc=float((precision_curve*ranked).sum()/accepted)
    return AuxiliaryEvaluation(loss,accepted,rejected,precision,recall,pr_auc,brier,fnr)
