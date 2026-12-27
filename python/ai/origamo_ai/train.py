"""Command line interface for independent Origamo PPO experiments."""
from __future__ import annotations
import argparse, json
from pathlib import Path
from .experiment import ModelLock, atomic_json, event, initialize_model, load_config, fork_model
from .trainer import Trainer

def _diagnostic_options(p,checkpoint=True):
    p.add_argument("--data",required=True);p.add_argument("--device",choices=("auto","cpu","cuda"),default="auto");p.add_argument("--episodes",type=int,default=32);p.add_argument("--threads",type=int,default=0)
    if checkpoint:p.add_argument("--checkpoint",default="latest")
    p.add_argument("--mode",choices=("greedy","stochastic","random-baseline"),default="greedy");p.add_argument("--sampling-seed",type=int,default=0);p.add_argument("--sampling-seeds",help="comma-separated seeds for repeated stochastic evaluation");p.add_argument("--baseline-seed",type=int,default=0);p.add_argument("--seed-set",default="existing_v1");p.add_argument("--soft-filter-strength",type=float);p.add_argument("--filter-floor",type=float);p.add_argument("--filter-temperature",type=float);p.add_argument("--filter-bias",type=float)

def parser():
    p=argparse.ArgumentParser(prog="python -m origamo_ai.train");sub=p.add_subparsers(dest="command",required=True);common=argparse.ArgumentParser(add_help=False);common.add_argument("--model-dir",required=True)
    i=sub.add_parser("init",parents=[common]);i.add_argument("--architecture",choices=("mlp_set_v1","relational_v1","relational_aux_v1","relational_history_v1","relational_recurrent_v1"),default="relational_v1");i.add_argument("--hidden-dim",type=int,default=128);i.add_argument("--attention-layers",type=int,default=2);i.add_argument("--attention-heads",type=int,default=4);i.add_argument("--feedforward-dim",type=int,default=256);i.add_argument("--auxiliary-loss-coefficient",type=float);i.add_argument("--auxiliary-positive-weight",type=float,default=10.0);i.add_argument("--history-length",type=int);i.add_argument("--gru-hidden-dim",type=int,default=64);i.add_argument("--recurrent-sequence-length",type=int,default=16);i.add_argument("--soft-filter-strength",type=float,default=0.0)
    r=sub.add_parser("run",parents=[common]);r.add_argument("--data",required=True);r.add_argument("--device",choices=("auto","cpu","cuda"),default="auto");r.add_argument("--instances",type=int,default=512);r.add_argument("--threads",type=int,default=0);r.add_argument("--additional-updates",type=int,required=True);r.add_argument("--rollout-length",type=int);r.add_argument("--ppo-epochs",type=int);r.add_argument("--minibatch-size",type=int);r.add_argument("--learning-rate",type=float);r.add_argument("--auxiliary-loss-coefficient",type=float);r.add_argument("--soft-filter-strength",type=float)
    e=sub.add_parser("eval",parents=[common]);_diagnostic_options(e)
    a=sub.add_parser("analyze",parents=[common]);_diagnostic_options(a);a.add_argument("--archive-best",type=int,default=20)
    c=sub.add_parser("compare",parents=[common]);_diagnostic_options(c,False);c.add_argument("--checkpoint-a",required=True);c.add_argument("--checkpoint-b",required=True)
    b=sub.add_parser("compare-boards",parents=[common]);b.add_argument("--state-a",required=True);b.add_argument("--state-b",required=True)
    v=sub.add_parser("verify-replay",parents=[common]);v.add_argument("--data",required=True);v.add_argument("--archive",required=True);v.add_argument("--threads",type=int,default=1)
    f=sub.add_parser("fork",parents=[common]);f.add_argument("--source-model-dir",required=True);f.add_argument("--source-checkpoint",required=True);f.add_argument("--soft-filter-strength",type=float,required=True);f.add_argument("--filter-floor",type=float,default=.02);f.add_argument("--filter-temperature",type=float,default=1.0);f.add_argument("--filter-bias",type=float,default=0.0)
    sub.add_parser("status",parents=[common]);return p

def _run_diag(a,archive=0,checkpoint=None):
    from .analysis import run_diagnostic
    return run_diagnostic(a.model_dir,a.data,a.device,checkpoint or a.checkpoint,a.mode,a.episodes,a.threads,a.sampling_seed,a.seed_set,archive,a.baseline_seed,a.soft_filter_strength,a.filter_floor,a.filter_temperature,a.filter_bias)

def main(argv=None):
    a=parser().parse_args(argv)
    if a.command=="fork":
        result=fork_model(a.model_dir,a.source_model_dir,a.source_checkpoint,{"filter_strength":a.soft_filter_strength,"filter_floor":a.filter_floor,"filter_temperature":a.filter_temperature,"filter_bias":a.filter_bias});print(json.dumps(result,indent=2));return
    if a.command=="init":
        history_default=16 if a.architecture=="relational_recurrent_v1" else 8 if a.architecture=="relational_history_v1" else 0
        aux_default=.2 if a.architecture.startswith("relational_") and a.architecture!="relational_v1" else 0.0
        features={"auxiliary_loss_coefficient":aux_default if a.auxiliary_loss_coefficient is None else a.auxiliary_loss_coefficient,"auxiliary_positive_weight":a.auxiliary_positive_weight,"history_length":history_default if a.history_length is None else a.history_length,"gru_hidden_dim":a.gru_hidden_dim,"recurrent_sequence_length":a.recurrent_sequence_length,"soft_filtering":a.soft_filter_strength>0,"filter_strength":a.soft_filter_strength,"filter_floor":.02}
        n=initialize_model(a.model_dir,{"architecture":a.architecture,"hidden_dim":a.hidden_dim,"attention_layers":a.attention_layers,"attention_heads":a.attention_heads,"feedforward_dim":a.feedforward_dim,"learning_features":features});print(f"Initialized {a.model_dir} ({n:,} trainable parameters)");return
    if a.command=="status":load_config(a.model_dir);p=Path(a.model_dir)/"info/live.json";print(p.read_text() if p.exists() else '{"status":"unavailable"}');return
    if a.command in ("eval","analyze"):
        if a.sampling_seeds:
            from .analysis import aggregate_runs
            if a.mode=="greedy":raise ValueError("--sampling-seeds requires stochastic or random-baseline mode")
            runs=[]
            for value in a.sampling_seeds.split(","):
                a.sampling_seed=int(value);runs.append(_run_diag(a,a.archive_best if a.command=="analyze" else 0))
            print(json.dumps({"runs":runs,"aggregate":aggregate_runs(a.model_dir,runs)},indent=2));return
        print(json.dumps(_run_diag(a,a.archive_best if a.command=="analyze" else 0),indent=2));return
    if a.command=="compare":
        from .analysis import save_checkpoint_comparison
        left=_run_diag(a,checkpoint=a.checkpoint_a);right=_run_diag(a,checkpoint=a.checkpoint_b)
        print(json.dumps(save_checkpoint_comparison(a.model_dir,left,right),indent=2));return
    if a.command=="compare-boards":
        from .analysis import compare_boards
        _,text=compare_boards(a.model_dir,a.state_a,a.state_b);print(text);return
    if a.command=="verify-replay":
        from .analysis import verify_replay
        print(json.dumps(verify_replay(a.model_dir,a.data,a.archive,a.threads),indent=2));return
    if a.additional_updates<=0:raise ValueError("--additional-updates must be positive")
    with ModelLock(a.model_dir):
        config=load_config(a.model_dir);changed={k:v for k,v in {"rollout_length":a.rollout_length,"ppo_epochs":a.ppo_epochs,"minibatch_size":a.minibatch_size,"learning_rate":a.learning_rate,"auxiliary_loss_coefficient":a.auxiliary_loss_coefficient,"soft_filter_strength":a.soft_filter_strength}.items() if v is not None}
        if a.rollout_length is not None:config["simulation"]["rollout_length"]=a.rollout_length
        if a.ppo_epochs is not None:config["ppo"]["epochs"]=a.ppo_epochs
        if a.minibatch_size is not None:config["ppo"]["minibatch_size"]=a.minibatch_size
        if a.learning_rate is not None:config["optimizer"]["learning_rate"]=a.learning_rate
        if a.auxiliary_loss_coefficient is not None:config["learning_features"]["auxiliary_loss_coefficient"]=a.auxiliary_loss_coefficient
        if a.soft_filter_strength is not None:config["learning_features"]["soft_filtering"]=a.soft_filter_strength>0;config["learning_features"]["filter_strength"]=a.soft_filter_strength
        if changed:atomic_json(Path(a.model_dir)/"config.json",config);event(a.model_dir,"configuration_overridden",overrides=changed)
        t=Trainer(a.model_dir,a.data,a.device,a.instances,a.threads,changed)
        if a.learning_rate is not None:
            for group in t.optimizer.param_groups:group["lr"]=a.learning_rate
        try:t.run(a.additional_updates)
        finally:t.close()
if __name__=="__main__":main()
