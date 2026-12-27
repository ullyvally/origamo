"""Deterministic evaluation on the persisted, disjoint seed set."""
from __future__ import annotations
import json, time, shutil
from pathlib import Path
import numpy as np
import torch
from .experiment import append_jsonl, atomic_json, event, load_config, load_checkpoint
from .learning_env import LearningEnvironment, select_device
from .model_factory import create_model
from .ppo import sample_actions

def evaluate(model_dir,data_dir,device="auto",episodes=32,threads=0):
    root=Path(model_dir);c=load_config(root);dev=select_device(device);payload,path=load_checkpoint(root,dev)
    devices=[dev.index or torch.cuda.current_device()] if dev.type=="cuda" else []
    with torch.random.fork_rng(devices=devices):model=create_model(c).to(dev)
    model.load_state_dict(payload["model"]);model.eval()
    seeds=np.asarray(c["seeds"]["evaluation"][:episodes],dtype=np.uint32)
    if len(seeds)<episodes:raise ValueError("requested episodes exceed persisted evaluation seed set")
    env=LearningEnvironment(episodes,threads,data_dir=data_dir,history_length=c.get("learning_features",{}).get("history_length",0));sim=c["simulation"];obs=env.reset(seeds,sim["level"],sim["difficulty"],sim["max_episode_ticks"]);start=time.monotonic();decisions=0
    try:
        while True:
            results=env.sim.results();live=results["status"]==0
            if not live.any():break
            with torch.no_grad():actions,_=sample_actions(model(obs.to_torch(dev)),deterministic=True)
            transition=env.step(actions.cpu().numpy().astype(np.int32));obs=transition.observations;decisions+=int(live.sum())
        m=env.episode_metrics();won=m["success"].astype(bool);summary={"time_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"update":payload["state"]["updates"],"checkpoint":str(path),"seed_set":"fixed_v1","seeds":seeds.tolist(),"episodes":episodes,"success_rate":float(won.mean()),"average_final_progress":float(m["final_progress"].mean()),"maximum_final_progress":float(m["final_progress"].max()),"average_peak_progress":float(m["max_progress"].mean()),"average_survival_ticks":float(m["survival_ticks"].mean()),"mean_completion_ticks":float(m["completion_ticks"][won].mean()) if won.any() else None,"decisions":decisions,"runtime_seconds":time.monotonic()-start}
        append_jsonl(root/"info/evaluation.jsonl",summary);event(root,"evaluation_completed",**summary)
        # Evaluation, never training anecdotes, selects best snapshots.
        best_path=root/"info/best.json"
        best=json.loads(best_path.read_text()) if best_path.exists() else {"progress":-1.0,"success":-1.0,"completion_ticks":None}
        checkpoints=root/"checkpoints"
        if summary["average_final_progress"]>best["progress"]:
            shutil.copy2(path,checkpoints/"best_progress.pt");best["progress"]=summary["average_final_progress"];best["progress_update"]=summary["update"]
        completion=summary["mean_completion_ticks"]
        better=summary["success_rate"]>best["success"] or (summary["success_rate"]==best["success"] and completion is not None and (best["completion_ticks"] is None or completion<best["completion_ticks"]))
        if summary["success_rate"]>0 and better:
            shutil.copy2(path,checkpoints/"best_success.pt");best.update(success=summary["success_rate"],completion_ticks=completion,success_update=summary["update"])
        atomic_json(best_path,best)
        return summary
    finally:env.close()
