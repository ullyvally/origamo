import numpy as np
import pytest
torch=pytest.importorskip("torch")
from origamo_ai.learning_env import LearningEnvironment,SemanticActionKind,SemanticOutcome
from origamo_ai.model_factory import create_model
from origamo_ai.ppo import evaluate_actions,placement_outcome_loss,sample_actions

def config(architecture="relational_aux_v1",history=0,filtering=False,strength=0.):
 return {"architecture":architecture,"hidden_dim":32,"attention_layers":1,"attention_heads":4,"feedforward_dim":64,"learning_features":{"history_length":history,"gru_hidden_dim":16,"soft_filtering":filtering,"filter_strength":strength,"filter_floor":.02}}

def observation(data_dir,library_path,history=0):
 env=LearningEnvironment(2,1,data_dir=data_dir,library_path=library_path,history_length=history);obs=env.reset([5,6],[0,0],[0,0],[100,100]);return env,obs

def test_auxiliary_labels_loss_and_shared_gradients(data_dir,library_path):
 env,obs=observation(data_dir,library_path);obs=env.step(np.array([[SemanticActionKind.PICK,0,0],[SemanticActionKind.PICK,0,0]],np.int32)).observations;model=create_model(config());tensor=obs.to_torch("cpu");out=model(tensor)
 actions=torch.tensor([[SemanticActionKind.PLACE,0,0],[SemanticActionKind.PLACE,0,1]]);outcomes=torch.tensor([SemanticOutcome.PLACEMENT_ACCEPTED,SemanticOutcome.PLACEMENT_REJECTED]);aux=placement_outcome_loss(out,actions,outcomes,10.)
 aux.loss.backward();assert aux.accepted==1 and aux.rejected==1 and torch.isfinite(aux.loss)
 assert model.feasibility[0].weight.grad.abs().sum()>0 and model.target_query.weight.grad.abs().sum()>0
 env.close()

def test_auxiliary_excludes_unrelated_and_handles_single_classes(data_dir,library_path):
 env,obs=observation(data_dir,library_path);obs=env.step(np.array([[SemanticActionKind.PICK,0,0],[SemanticActionKind.PICK,0,0]],np.int32)).observations;model=create_model(config());out=model(obs.to_torch("cpu"))
 unrelated=placement_outcome_loss(out,torch.tensor([[0,0,0],[4,0,0]]),torch.tensor([1,0]),10.);assert unrelated.accepted==unrelated.rejected==0 and torch.isfinite(unrelated.loss)
 for outcome in (SemanticOutcome.PLACEMENT_ACCEPTED,SemanticOutcome.PLACEMENT_REJECTED):
  result=placement_outcome_loss(out,torch.tensor([[2,0,0],[2,0,1]]),torch.tensor([outcome,outcome]),10.);assert torch.isfinite(result.loss) and result.pr_auc is None
 env.close()

def test_history_is_past_only_and_resets_per_environment(data_dir,library_path):
 env,obs=observation(data_dir,library_path,4);assert not obs.history_mask.any()
 actions=np.array([[SemanticActionKind.WAIT,0,1],[SemanticActionKind.WAIT,0,2]],np.int32);transition=env.step(actions)
 assert not obs.history_mask.any() and transition.observations.history_mask[:,-1].all()
 assert np.array_equal(transition.observations.history[:, -1,0],actions[:,0]) and np.array_equal(transition.observations.history[:,-1,4],actions[:,2])
 untouched=transition.observations.history[1].copy();reset=env.reset_selected([0],[7],[0],[0],[100]);assert not reset.history_mask[0].any() and np.array_equal(reset.history[1],untouched)
 env.close()

def test_history_and_recurrent_models_are_batched_and_finite(data_dir,library_path):
 env,obs=observation(data_dir,library_path,4);obs=env.step(np.array([[4,0,0],[4,0,1]],np.int32)).observations
 for architecture in ("relational_history_v1","relational_recurrent_v1"):
  model=create_model(config(architecture,4));out=model(obs.to_torch("cpu"));assert out.action_type_logits.shape==(2,5) and out.placement_feasibility_logits.shape[0]==2
  (out.value.sum()+out.placement_feasibility_logits[out.placement_feasibility_logits>-1e8].sum()).backward()
 env.close()

def test_soft_filter_disabled_is_exact_and_enabled_remains_soft(data_dir,library_path):
 env,obs=observation(data_dir,library_path);obs=env.step(np.array([[SemanticActionKind.PICK,0,0],[SemanticActionKind.PICK,0,0]],np.int32)).observations;tensor=obs.to_torch("cpu");torch.manual_seed(3);plain=create_model(config(filtering=False));torch.manual_seed(3);disabled=create_model(config(filtering=True,strength=0.));disabled.load_state_dict(plain.state_dict());a=plain(tensor);b=disabled(tensor)
 assert torch.equal(a.target_logits,b.target_logits) and torch.equal(a.target_anchor_logits,b.target_anchor_logits)
 enabled=create_model(config(filtering=True,strength=2.));enabled.load_state_dict(plain.state_dict());c=enabled(tensor);assert not torch.equal(a.target_anchor_logits,c.target_anchor_logits) and not torch.equal(a.action_type_logits,c.action_type_logits)
 legal=tensor.target_mask[:,:,None].expand_as(c.target_anchor_logits);assert torch.isfinite(c.target_anchor_logits[legal]).all()
 actions,stored=sample_actions(c);recomputed=evaluate_actions(c,actions).log_prob;assert torch.allclose(stored,recomputed)
 env.close()

def test_filter_reweights_complete_place_hierarchy_and_detaches_predictor(data_dir,library_path):
 env,obs=observation(data_dir,library_path);obs=env.step(np.array([[SemanticActionKind.PICK,0,0],[SemanticActionKind.PICK,0,0]],np.int32)).observations;tensor=obs.to_torch("cpu");model=create_model(config(filtering=True,strength=1.5));out=model(tensor)
 # Every hierarchy is a normalized distribution and PLACE remains possible.
 assert torch.allclose(torch.softmax(out.action_type_logits,1).sum(1),torch.ones(2))
 assert torch.allclose(torch.softmax(out.target_logits,1).sum(1),torch.ones(2))
 assert (torch.softmax(out.action_type_logits,1)[:,SemanticActionKind.PLACE]>0).all()
 # A pure policy loss must not train the auxiliary head through filtering.
 action=torch.tensor([[SemanticActionKind.PLACE,0,0],[SemanticActionKind.PLACE,0,1]]);(-evaluate_actions(out,action).log_prob.mean()).backward()
 assert all(parameter.grad is None or not parameter.grad.any() for parameter in model.feasibility.parameters())
 env.close()
