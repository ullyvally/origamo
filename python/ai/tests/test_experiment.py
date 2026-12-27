import json
import pytest
torch=pytest.importorskip("torch")
from origamo_ai.experiment import fork_model,initialize_model,load_checkpoint,load_config
from origamo_ai.model_factory import create_model

def test_independent_model_lifecycle(tmp_path):
    a=tmp_path/'a';b=tmp_path/'b';pa=initialize_model(a,{"architecture":"mlp_set_v1","hidden_dim":32,"attention_heads":4});pb=initialize_model(b,{"architecture":"relational_v1","hidden_dim":32,"attention_heads":4})
    assert pa!=pb and (a/'checkpoints/latest.pt').is_file() and (b/'info/live.json').is_file()
    with pytest.raises(FileExistsError):initialize_model(a)
    payload,_=load_checkpoint(a);model=create_model(load_config(a));model.load_state_dict(payload['model'])


def test_checkpoint_rng_state_is_cpu_byte_tensor(tmp_path):
    """Loading a checkpoint must not change the CPU RNG state tensor's device."""
    root=tmp_path/"rng_cpu"
    initialize_model(root,{"architecture":"mlp_set_v1","hidden_dim":32,"attention_heads":4})
    payload,_=load_checkpoint(root)
    rng=payload["torch_rng_state"]
    assert isinstance(rng,torch.ByteTensor)
    assert rng.device.type=="cpu"
    # A loaded CPU RNG state must be accepted directly by PyTorch.
    original=torch.get_rng_state()
    try: torch.set_rng_state(rng)
    finally: torch.set_rng_state(original)

def test_checkpoint_fork_preserves_weights_optimizer_and_provenance(tmp_path):
    source=tmp_path/"source";destination=tmp_path/"fine_tune"
    initialize_model(source,{"architecture":"relational_aux_v1","hidden_dim":32,"attention_layers":1,"attention_heads":4,"feedforward_dim":64})
    before,_=load_checkpoint(source);provenance=fork_model(destination,source,"latest",{"filter_strength":.5,"filter_floor":.03,"filter_temperature":1.2,"filter_bias":-.1});after,_=load_checkpoint(destination)
    assert provenance["parent_update"]==0 and provenance["optimizer_reused"]
    assert before["optimizer"]==after["optimizer"]
    assert all(torch.equal(before["model"][key],after["model"][key]) for key in before["model"])
    config=load_config(destination);assert config["learning_features"]["filter_strength"]==.5 and config["provenance"]["parent_checkpoint"].endswith("latest.pt")
    with pytest.raises(FileExistsError):fork_model(destination,source,"latest",{"filter_strength":0.,"filter_floor":.02,"filter_temperature":1.,"filter_bias":0.})


@pytest.mark.skipif(not torch.cuda.is_available(),reason="CUDA unavailable")
def test_cuda_checkpoint_resume_and_tiny_ppo_update(tmp_path,data_dir):
    """A CUDA checkpoint must restore CPU RNG, run PPO, and resume its weights."""
    from origamo_ai.experiment import atomic_json
    from origamo_ai.trainer import Trainer
    root=tmp_path/"cuda_resume"
    initialize_model(root,{"architecture":"relational_v1","hidden_dim":32,
                           "attention_layers":1,"attention_heads":4,
                           "feedforward_dim":64})
    config=load_config(root)
    config["simulation"]["rollout_length"]=4
    config["simulation"]["max_episode_ticks"]=16
    config["ppo"]["epochs"]=1
    config["ppo"]["minibatch_size"]=8
    config["persistence"]["checkpoint_interval"]=1
    config["persistence"]["evaluation_interval"]=10000
    atomic_json(root/"config.json",config)

    # The regression: requesting CUDA must NOT move torch_rng_state to CUDA.
    payload,_=load_checkpoint(root,device="cuda")
    assert payload["torch_rng_state"].device.type=="cpu"
    if payload["torch_cuda_rng_state"] is not None:
        assert all(x.device.type=="cpu" for x in payload["torch_cuda_rng_state"])

    trainer=Trainer(root,data_dir,device="cuda",instances=2,threads=1)
    try:
        before={name:t.detach().cpu().clone() for name,t in trainer.model.state_dict().items()}
        trainer.run(1)
        assert trainer.state["updates"]==1
        assert any(not torch.equal(before[name],value.detach().cpu()) for name,value in trainer.model.state_dict().items())
    finally:
        trainer.close()

    # The same model directory resumes its optimizer, counters and GPU training.
    resumed=Trainer(root,data_dir,device="cuda",instances=2,threads=1)
    try:
        assert resumed.state["updates"]==1
        assert resumed.optimizer.state
        resumed.run(1)
        assert resumed.state["updates"]==2
    finally:
        resumed.close()
    payload,_=load_checkpoint(root,device="cuda")
    assert payload["state"]["updates"]==2
    assert payload["torch_rng_state"].device.type=="cpu"
