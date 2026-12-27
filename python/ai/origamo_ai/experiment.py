"""Self-contained model directories, atomic checkpoints, and structured reporting."""
from __future__ import annotations
import copy, json, os, random, shutil, socket, time
from pathlib import Path
import numpy as np
import torch
from .model_factory import create_model, parameter_count

SCHEMA_VERSION=1
DEFAULT_CONFIG={
 "schema_version":1,"architecture":"relational_v1","hidden_dim":128,"object_encoder_layers":2,
 "attention_layers":2,"attention_heads":4,"feedforward_dim":256,"algorithm":"ppo",
 "reward":{"progress_coefficient":1.0,"victory_bonus":5.0},
 "optimizer":{"learning_rate":0.0003},
 "ppo":{"clip_epsilon":0.2,"epochs":4,"minibatch_size":256,"gamma_per_tick":0.9995,
        "gae_lambda":0.95,"entropy_coefficient":0.01,"value_coefficient":0.5,"max_grad_norm":0.5,"target_kl":0.03},
 "simulation":{"level":0,"difficulty":0,"max_episode_ticks":5000,"rollout_length":64},
 "persistence":{"checkpoint_interval":10,"evaluation_interval":25,"console_interval":1,"replay_retention":20},
 "learning_features":{"auxiliary_loss_coefficient":0.0,"auxiliary_positive_weight":10.0,"history_length":0,"gru_hidden_dim":64,"recurrent_sequence_length":16,"soft_filtering":False,"filter_strength":0.0,"filter_floor":0.02,"filter_temperature":1.0,"filter_bias":0.0},
 "seeds":{"training_start":1,"training_end":3999999999,"evaluation":[4000000000+i for i in range(32)]}}

def validate_config(c):
    if c.get("schema_version")!=SCHEMA_VERSION: raise ValueError("unsupported config schema_version")
    if c.get("architecture") not in ("mlp_set_v1","relational_v1","relational_aux_v1","relational_history_v1","relational_recurrent_v1"): raise ValueError("unsupported architecture")
    for k in ("hidden_dim","attention_layers","attention_heads","feedforward_dim"):
        if not isinstance(c.get(k),int) or c[k]<=0: raise ValueError(f"{k} must be a positive integer")
    if c["hidden_dim"]%c["attention_heads"]: raise ValueError("hidden_dim must be divisible by attention_heads")
    if c.get("algorithm")!="ppo": raise ValueError("algorithm must be ppo")
    if c.get("reward")!={"progress_coefficient":1.0,"victory_bonus":5.0}: raise ValueError("Task 5B reward must remain progress=1.0, victory=5.0")
    p=c.get("ppo",{}); 
    for k in ("clip_epsilon","gamma_per_tick","gae_lambda","max_grad_norm"):
        if not isinstance(p.get(k),(int,float)) or p[k]<=0: raise ValueError(f"invalid PPO {k}")
    feature_defaults={"auxiliary_loss_coefficient":0.0,"auxiliary_positive_weight":10.0,"history_length":0,"gru_hidden_dim":64,"recurrent_sequence_length":16,"soft_filtering":False,"filter_strength":0.0,"filter_floor":0.02,"filter_temperature":1.0,"filter_bias":0.0}
    features=c.setdefault("learning_features",{});features.update({k:v for k,v in feature_defaults.items() if k not in features})
    for key in ("auxiliary_loss_coefficient","auxiliary_positive_weight","filter_strength"):
        if not isinstance(features.get(key),(int,float)) or features[key]<0:raise ValueError(f"invalid learning feature {key}")
    for key in ("history_length","gru_hidden_dim","recurrent_sequence_length"):
        if not isinstance(features.get(key),int) or features[key]<0:raise ValueError(f"invalid learning feature {key}")
    if not 0<features.get("filter_floor",0)<=1:raise ValueError("filter_floor must be in (0, 1]")
    if not isinstance(features.get("filter_temperature"),(int,float)) or features["filter_temperature"]<=0:raise ValueError("filter_temperature must be positive")
    if not isinstance(features.get("filter_bias"),(int,float)):raise ValueError("filter_bias must be numeric")
    if any(c["seeds"]["training_start"] <= seed <= c["seeds"]["training_end"] for seed in c["seeds"]["evaluation"]): raise ValueError("training and evaluation seeds overlap")
    return c

def atomic_json(path,value):
    path=Path(path); tmp=path.with_suffix(path.suffix+".tmp")
    with tmp.open("w",encoding="utf-8") as f: json.dump(value,f,indent=2,sort_keys=True);f.write("\n");f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)

def append_jsonl(path,value):
    with Path(path).open("a",encoding="utf-8") as f: f.write(json.dumps(value,sort_keys=True,separators=(",",":"))+"\n");f.flush();os.fsync(f.fileno())

def event(model_dir,event_name,**fields):
    append_jsonl(Path(model_dir)/"info/events.jsonl",{"time_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"event":event_name,**fields})

def initialize_model(model_dir,overrides=None):
    root=Path(model_dir)
    if root.exists() and any(root.iterdir()): raise FileExistsError(f"model directory is not empty: {root}")
    root.mkdir(parents=True,exist_ok=True)
    for p in ("checkpoints","info/tensorboard","replays"): (root/p).mkdir(parents=True,exist_ok=True)
    c=json.loads(json.dumps(DEFAULT_CONFIG)); c.update(overrides or {});validate_config(c);atomic_json(root/"config.json",c)
    model=create_model(c);opt=torch.optim.Adam(model.parameters(),lr=c["optimizer"]["learning_rate"])
    state=initial_state(); save_checkpoint(root,model,opt,state,c)
    event(root,"model_initialized",architecture=c["architecture"],parameters=parameter_count(model))
    atomic_json(root/"info/live.json",{"status":"initialized","architecture":c["architecture"],"parameters":parameter_count(model),"update":0})
    return parameter_count(model)

def fork_model(model_dir,source_model_dir,source_checkpoint,filter_settings):
    """Create an independent fine-tuning experiment without changing weights.

    Optimizer, counters, and RNG state are intentionally retained. Native
    episodes are not checkpointed and will start fresh when training resumes.
    """
    root=Path(model_dir);source=Path(source_model_dir)
    if root.exists() and any(root.iterdir()):raise FileExistsError(f"model directory is not empty: {root}")
    aliases={"latest":"latest.pt","best_progress":"best_progress.pt","best_success":"best_success.pt"};checkpoint=source/"checkpoints"/aliases.get(source_checkpoint,source_checkpoint)
    if checkpoint.suffix!=".pt":checkpoint=checkpoint.with_suffix(".pt")
    try:checkpoint.resolve().relative_to(source.resolve())
    except ValueError:raise ValueError("source checkpoint must be inside source model directory")
    if not checkpoint.is_file():raise FileNotFoundError(f"source checkpoint not found: {checkpoint}")
    config=copy.deepcopy(load_config(source))
    if config["architecture"] not in ("relational_aux_v1","relational_history_v1","relational_recurrent_v1"):raise ValueError("source architecture has no feasibility predictor")
    payload=torch.load(checkpoint,map_location="cpu",weights_only=False);features=config["learning_features"];features.update(soft_filtering=filter_settings["filter_strength"]>0,**filter_settings);validate_config(config)
    provenance={"kind":"checkpoint_fine_tune","parent_model":str(source.resolve()),"parent_checkpoint":str(checkpoint.resolve()),"parent_update":int(payload["state"]["updates"]),"optimizer_reused":True,"created_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())};config["provenance"]=provenance
    root.mkdir(parents=True,exist_ok=True)
    for p in ("checkpoints","info/tensorboard","replays"):(root/p).mkdir(parents=True,exist_ok=True)
    cloned=copy.copy(payload);cloned["config"]=config;tmp=root/"checkpoints/latest.pt.tmp";torch.save(cloned,tmp);torch.load(tmp,map_location="cpu",weights_only=False);os.replace(tmp,root/"checkpoints/latest.pt")
    atomic_json(root/"config.json",config);atomic_json(root/"info/provenance.json",provenance);atomic_json(root/"info/live.json",{"status":"forked","architecture":config["architecture"],"update":provenance["parent_update"],"provenance":provenance});event(root,"model_forked",**provenance)
    return provenance

def load_config(root):
    p=Path(root)/"config.json"
    if not p.is_file(): raise FileNotFoundError(f"not an initialized model directory: {root}")
    with p.open(encoding="utf-8") as f:return validate_config(json.load(f))

def initial_state():
    return {"updates":0,"episodes":0,"decisions":0,"ticks":0,"training_seconds":0.0,"episode_totals":{"success":0,"failed":0,"truncated":0},"active_environments":0,"best_progress":-1.0,"best_success":-1.0,"best_completion_ticks":None,"seed_state":None}

def checkpoint_payload(model,opt,state,config):
    return {"checkpoint_version":1,"config":config,"model":model.state_dict(),"optimizer":opt.state_dict(),"state":state,
      "python_random_state":random.getstate(),"numpy_random_state":np.random.get_state(),"torch_rng_state":torch.get_rng_state(),
      "torch_cuda_rng_state":torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None}

def save_checkpoint(root,model,opt,state,config):
    d=Path(root)/"checkpoints";latest=d/"latest.pt";previous=d/"previous.pt";tmp=d/"latest.pt.tmp"
    torch.save(checkpoint_payload(model,opt,state,config),tmp)
    torch.load(tmp,map_location="cpu",weights_only=False)
    if latest.exists(): shutil.copy2(latest,previous)
    os.replace(tmp,latest);return latest

def load_checkpoint(root,device="cpu",allow_previous=True):
    """Always deserialize on CPU; caller moves the model/optimizer to the device.

    In particular, torch.set_rng_state requires a CPU ByteTensor. Using the
    requested training device as torch.load(map_location=...) would move the
    saved CPU RNG state to CUDA and break resume.
    """
    config=load_config(root);errors=[]
    for name in (["latest.pt","previous.pt"] if allow_previous else ["latest.pt"]):
        path=Path(root)/"checkpoints"/name
        try:
            payload=torch.load(path,map_location="cpu",weights_only=False)
            if payload.get("checkpoint_version")!=1: raise ValueError("checkpoint version mismatch")
            saved=payload.get("config",{})
            architecture_keys=("architecture","hidden_dim","object_encoder_layers","attention_layers","attention_heads","feedforward_dim")
            if any(saved.get(k)!=config.get(k) for k in architecture_keys): raise ValueError("checkpoint architecture mismatch")
            if config["architecture"] in ("relational_history_v1","relational_recurrent_v1"):
                old_features=saved.get("learning_features",{});new_features=config["learning_features"]
                if any(old_features.get(k)!=new_features.get(k) for k in ("history_length","gru_hidden_dim")):raise ValueError("checkpoint memory architecture mismatch")
            return payload,path
        except (OSError,RuntimeError,ValueError,EOFError) as exc: errors.append(f"{name}: {exc}")
    raise RuntimeError("no valid checkpoint; "+"; ".join(errors))

class ModelLock:
    def __init__(self,root):self.path=Path(root)/".train.lock";self.owned=False
    def __enter__(self):
        data={"pid":os.getpid(),"host":socket.gethostname(),"created":time.time()}
        try:
            fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,json.dumps(data).encode());os.close(fd);self.owned=True
        except FileExistsError:
            try: old=json.loads(self.path.read_text());pid=int(old["pid"]);os.kill(pid,0)
            except (OSError,ValueError,KeyError,json.JSONDecodeError): self.path.unlink(missing_ok=True);return self.__enter__()
            raise RuntimeError(f"model is already being trained by PID {pid}")
        return self
    def __exit__(self,*_):
        if self.owned:self.path.unlink(missing_ok=True)
