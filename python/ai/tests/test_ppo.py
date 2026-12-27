import numpy as np
import pytest
torch=pytest.importorskip("torch")
from origamo_ai.model import PolicyOutput
from origamo_ai.ppo import evaluate_actions,time_aware_gae,ppo_loss

def output():
    return PolicyOutput(torch.zeros(3,5),torch.zeros(3,2),torch.zeros(3,2),torch.zeros(3,4),torch.zeros(3,4),torch.tensor([.1,.2,.3]),torch.zeros(3,2,4))
def test_complete_hierarchical_probabilities():
    a=torch.tensor([[0,1,0],[2,1,3],[4,0,2]])
    e=evaluate_actions(output(),a)
    expected=torch.tensor([-np.log(5)-np.log(2),-np.log(5)-np.log(2)-np.log(4),-np.log(5)-np.log(4)],dtype=torch.float32)
    assert torch.allclose(e.log_prob,expected)
    losses=ppo_loss(e,e.log_prob,torch.ones(3),torch.zeros(3),.2,.5,.01)
    assert torch.isfinite(losses["loss"])
def test_time_aware_gae_boundaries():
    r=np.array([[1.],[2.]],np.float32);v=np.zeros_like(r);nv=np.ones_like(r);ticks=np.array([[1],[4]])
    a,returns=time_aware_gae(r,v,nv,ticks,np.array([[False],[True]]),np.array([[False],[False]]),.5,.5)
    assert np.allclose(a[:,0],[2.0,2.0]) and np.allclose(returns,a)
    a,_=time_aware_gae(r,v,nv,ticks,np.array([[False],[False]]),np.array([[True],[False]]),.5,.5)
    assert np.isclose(a[0,0],1.5) # truncation bootstraps, but cannot cross reset
