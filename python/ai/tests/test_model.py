import numpy as np
import pytest
torch=pytest.importorskip('torch')
from origamo_ai import LearningEnvironment
from origamo_ai.model import OrigamoPolicy

def test_policy_forward_sample_backward(data_dir,library_path):
    with LearningEnvironment(4,2,data_dir=data_dir,library_path=library_path) as env:
        obs=env.reset([1,2,3,4],[0,14,38,90],[0,1,2,0],100).to_torch('cpu')
        model=OrigamoPolicy(64); output=model(obs)
        assert output.action_type_logits.shape==(4,5) and output.anchor_logits.shape==(4,4) and output.value.shape==(4,)
        sampled=model.sample(output);assert sampled.shape==(4,3);assert torch.isfinite(output.value).all()
        (output.value.square().mean()+output.action_type_logits[output.action_type_mask if False else ...].mean()).backward()
        assert any(p.grad is not None for p in model.parameters())

@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_cuda_forward_backward(data_dir,library_path):
    with LearningEnvironment(2,1,data_dir=data_dir,library_path=library_path) as env:
        obs=env.reset([1,2],[0,14],[0,1],100).to_torch('cuda');model=OrigamoPolicy().to('cuda');out=model(obs);out.value.mean().backward();assert out.value.is_cuda

def test_relational_policy_shapes(data_dir,library_path):
    torch=pytest.importorskip("torch")
    from origamo_ai.learning_env import LearningEnvironment
    from origamo_ai.model import RelationalPolicy
    with LearningEnvironment(2,1,data_dir=data_dir,library_path=library_path) as env:
        o=env.reset([2,3],[0,14],[0,1],[100,100]).to_torch("cpu")
        out=RelationalPolicy(32,1,4,64)(o)
        assert out.action_type_logits.shape==(2,5)
        assert out.target_anchor_logits.shape[:2]==out.target_logits.shape
        loss=out.value.sum()+out.action_type_logits[o.action_type_mask].sum();loss.backward()


def test_relational_training_forward_is_deterministic_without_dropout(data_dir,library_path):
    """Repeated unchanged training-mode forward passes must agree for PPO."""
    from origamo_ai.model import RelationalPolicy
    with LearningEnvironment(2,1,data_dir=data_dir,library_path=library_path) as env:
        observations=env.reset([1,2],[0,14],[0,1],100).to_torch("cpu")
        model=RelationalPolicy(32,1,4,64)
        model.train()
        for layer in model.attention.layers:
            assert layer.dropout.p==0.0
            assert layer.dropout1.p==0.0
            assert layer.dropout2.p==0.0
            assert layer.self_attn.dropout==0.0
        with torch.no_grad():
            first=model(observations)
            second=model(observations)
        for name in ("action_type_logits","piece_logits","target_logits",
                     "anchor_logits","wait_logits","value","target_anchor_logits"):
            assert torch.equal(getattr(first,name),getattr(second,name)),name
