"""PPO orchestration over the native, multithreaded Origamo environment."""
from __future__ import annotations
import copy, importlib.util, json, os, random, shutil, signal, time
from pathlib import Path
import numpy as np
import torch
from .experiment import append_jsonl, atomic_json, event, load_config, load_checkpoint, save_checkpoint
from .learning_env import LearningEnvironment, SemanticActionKind, select_device
from .model_factory import create_model, parameter_count
from .ppo import sample_actions, evaluate_actions, time_aware_gae, normalized, ppo_loss, placement_outcome_loss
from .rollout import Rollout, stack_observations, index_observation

def _copy_observation(o): return type(o)(*[np.copy(getattr(o,n)) for n in o.__dataclass_fields__])

def resolve_device(name): return select_device(name)

class Trainer:
    def __init__(self,model_dir,data_dir,device="auto",instances=16,threads=2,overrides=None):
        self.root=Path(model_dir);self.data_dir=data_dir;self.config=load_config(self.root);self.device=resolve_device(device);self.instances=int(instances);self.threads=int(threads)
        if self.instances<=0 or self.threads<0:raise ValueError("instances must be positive and threads nonnegative")
        payload,path=load_checkpoint(self.root,self.device);self.model=create_model(self.config).to(self.device);self.model.load_state_dict(payload["model"])
        self.optimizer=torch.optim.Adam(self.model.parameters(),lr=self.config["optimizer"]["learning_rate"]);self.optimizer.load_state_dict(payload["optimizer"]);self.state=payload["state"];self.state.setdefault("auxiliary_totals",{"accepted":0,"rejected":0})
        random.setstate(payload["python_random_state"]);np.random.set_state(payload["numpy_random_state"]);torch.set_rng_state(payload["torch_rng_state"])
        if self.device.type=="cuda" and payload.get("torch_cuda_rng_state") is not None:torch.cuda.set_rng_state_all(payload["torch_cuda_rng_state"])
        self.rng=np.random.default_rng();
        if self.state.get("seed_state") is not None:self.rng.bit_generator.state=self.state["seed_state"]
        if path.name=="previous.pt":event(self.root,"checkpoint_recovery",recovered_from=str(path))
        self.env=LearningEnvironment(self.instances,self.threads,data_dir=data_dir,history_length=self.config.get("learning_features",{}).get("history_length",0));self.stop_requested=False;self.checkpoint_path=str(path)
        sim=self.config["simulation"];self.obs=self.env.reset(self._new_seeds(self.instances),sim["level"],sim["difficulty"],sim["max_episode_ticks"])
        self.histories=[[] for _ in range(self.instances)];self.session_start=time.monotonic();self.recent=[]
        self.writer=None
        if importlib.util.find_spec("tensorboard") is not None:
            from torch.utils.tensorboard import SummaryWriter
            self.writer=SummaryWriter(str(self.root/"info/tensorboard"))
        abandoned=int(self.state.get("active_environments",0));event(self.root,"training_resumed",checkpoint=str(path),abandoned_active_episodes=abandoned,overrides=overrides or {})
    def close(self):
        if self.writer is not None:self.writer.close()
        self.env.close()
    def _new_seeds(self,n):
        s=self.config["seeds"]; excluded=set(s["evaluation"]);out=[]
        while len(out)<n:
            values=self.rng.integers(s["training_start"],s["training_end"]+1,size=n-len(out),dtype=np.uint64)
            out.extend(int(x) for x in values if int(x) not in excluded)
        return np.asarray(out,dtype=np.uint32)
    def collect(self,length):
        observations=[];actions=[];logps=[];values=[];rewards=[];elapsed=[];terminated=[];truncated=[];next_values=[];outcomes=[]
        for _ in range(length):
            observations.append(_copy_observation(self.obs));before=self.obs.global_state[:,3].astype(np.uint64)
            with torch.no_grad(): out=self.model(self.obs.to_torch(self.device));a,lp=sample_actions(out)
            an=a.cpu().numpy().astype(np.int32);transition=self.env.step(an);after=transition.observations.global_state[:,3].astype(np.uint64)
            with torch.no_grad():nv=self.model(transition.observations.to_torch(self.device)).value.cpu().numpy()
            actions.append(an);logps.append(lp.cpu().numpy());values.append(out.value.cpu().numpy());rewards.append(transition.rewards.copy());elapsed.append((after-before).astype(np.uint32));terminated.append(transition.terminated.copy());truncated.append(transition.truncated.copy());next_values.append(nv);outcomes.append(transition.outcomes.copy())
            for i,row in enumerate(an):self.histories[i].append({"tick":int(before[i]),"elapsed_ticks":int(after[i]-before[i]),"kind":int(row[0]),"index":int(row[1]),"parameter":int(row[2])})
            done=transition.terminated|transition.truncated
            if done.any():
                metrics=self.env.episode_metrics();ids=np.flatnonzero(done)
                for i in ids:
                    record={"success":int(metrics["success"][i]),"status":int(metrics["status"][i]),"final_progress":float(metrics["final_progress"][i]),"max_progress":float(metrics["max_progress"][i]),"survival_ticks":int(metrics["survival_ticks"][i]),"completion_ticks":int(metrics["completion_ticks"][i]) if metrics["completion_ticks_valid"][i] else None,"counters":metrics["counters"][i].tolist()};self.recent.append(record);self._save_victory(i,transition.results[i],record)
                self.state["episodes"]+=len(ids);self.state["episode_totals"]["success"]+=sum(x["success"] for x in self.recent[-len(ids):]);self.state["episode_totals"]["failed"]+=int(np.sum(transition.terminated[ids]&~transition.results["success"][ids].astype(bool)));self.state["episode_totals"]["truncated"]+=int(np.sum(transition.truncated[ids]))
                self.obs=self.env.reset_selected(ids,self._new_seeds(len(ids)),self.config["simulation"]["level"],self.config["simulation"]["difficulty"],self.config["simulation"]["max_episode_ticks"])
                for i in ids:self.histories[i]=[]
            else:self.obs=transition.observations
        return Rollout(observations,np.asarray(actions),np.asarray(logps),np.asarray(values),np.asarray(rewards),np.asarray(elapsed),np.asarray(terminated),np.asarray(truncated),np.asarray(next_values),np.asarray(outcomes))
    def _save_victory(self,i,result,metric):
        if not metric["success"]:return
        d=self.root/"replays";name=f"victory_u{self.state['updates']:08d}_seed{int(result['seed'])}.json"
        atomic_json(d/name,{"schema_version":1,"level":int(result["level"]),"difficulty":int(result["difficulty"]),"seed":int(result["seed"]),"update":self.state["updates"],"completion_ticks":metric["completion_ticks"],"semantic_actions":self.histories[i]})
        keep=self.config["persistence"]["replay_retention"];files=sorted(d.glob("victory_*.json"),key=lambda p:p.stat().st_mtime)
        for p in files[:-keep]:p.unlink()
        event(self.root,"genuine_puzzle_victory",replay=name)
    def optimize(self,r):
        p=self.config["ppo"];adv,ret=time_aware_gae(r.rewards,r.values,r.next_values,r.elapsed_ticks,r.terminated,r.truncated,p["gamma_per_tick"],p["gae_lambda"]);adv=normalized(adv)
        obs=stack_observations(r.observations,self.device);a=torch.as_tensor(r.actions.reshape(-1,3),device=self.device);outcomes=torch.as_tensor(r.outcomes.reshape(-1),device=self.device);old=torch.as_tensor(r.log_probs.reshape(-1),device=self.device);ad=torch.as_tensor(adv.reshape(-1),device=self.device);returns=torch.as_tensor(ret.reshape(-1),device=self.device)
        order=np.arange(len(a));sums={"policy_loss":0.,"value_loss":0.,"entropy":0.,"approx_kl":0.,"clip_fraction":0.,"auxiliary_loss":0.,"auxiliary_accepted":0.,"auxiliary_rejected":0.};steps=0;features=self.config.get("learning_features",{});aux_coefficient=features.get("auxiliary_loss_coefficient",0.0)
        recurrent=self.config["architecture"]=="relational_recurrent_v1";sequence_length=max(1,features.get("recurrent_sequence_length",16))
        for _ in range(p["epochs"]):
            if recurrent:
                time_steps,environments=r.actions.shape[:2];grid=np.arange(len(a)).reshape(time_steps,environments).T;minibatches=[row[start:start+sequence_length] for row in grid for start in range(0,time_steps,sequence_length)];self.rng.shuffle(minibatches)
            else:
                self.rng.shuffle(order);minibatches=[order[start:start+p["minibatch_size"]] for start in range(0,len(order),p["minibatch_size"])]
            for indices in minibatches:
                ix=torch.as_tensor(indices,device=self.device);out=self.model(index_observation(obs,ix));ev=evaluate_actions(out,a[ix]);losses=ppo_loss(ev,old[ix],ad[ix],returns[ix],p["clip_epsilon"],p["value_coefficient"],p["entropy_coefficient"])
                aux=placement_outcome_loss(out,a[ix],outcomes[ix],features.get("auxiliary_positive_weight",1.0)) if out.placement_feasibility_logits is not None else None
                total=losses["loss"]+(aux_coefficient*aux.loss if aux is not None else 0)
                self.optimizer.zero_grad(set_to_none=True);total.backward();torch.nn.utils.clip_grad_norm_(self.model.parameters(),p["max_grad_norm"]);self.optimizer.step();steps+=1
                for k in ("policy_loss","value_loss","entropy","approx_kl","clip_fraction"):sums[k]+=float(losses[k].detach())
                if aux is not None:sums["auxiliary_loss"]+=float(aux.loss.detach());sums["auxiliary_accepted"]+=aux.accepted;sums["auxiliary_rejected"]+=aux.rejected
            if p.get("target_kl") and sums["approx_kl"]/steps>p["target_kl"]:break
        result={k:v/max(steps,1) for k,v in sums.items()}
        if aux_coefficient and getattr(self.model,"feasibility",None) is not None:
            with torch.no_grad():diagnostic=placement_outcome_loss(self.model(obs),a,outcomes,1.0)
            result.update(auxiliary_accepted=diagnostic.accepted,auxiliary_rejected=diagnostic.rejected,auxiliary_precision=diagnostic.precision,auxiliary_recall=diagnostic.recall,auxiliary_pr_auc=diagnostic.pr_auc,auxiliary_brier=diagnostic.brier,auxiliary_false_negative_rate=diagnostic.false_negative_rate);self.state["auxiliary_totals"]["accepted"]+=diagnostic.accepted;self.state["auxiliary_totals"]["rejected"]+=diagnostic.rejected
        return result
    def _save(self):
        self.state["active_environments"]=self.instances;self.state["seed_state"]=self.rng.bit_generator.state;self.state["training_seconds"]+=time.monotonic()-self.session_start;self.session_start=time.monotonic();path=save_checkpoint(self.root,self.model,self.optimizer,self.state,self.config);event(self.root,"checkpoint_saved",update=self.state["updates"],path=str(path));return str(path)
    def _report(self,losses,seconds,ticks,completed_episodes):
        recent=self.recent[-100:];summary={"time_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"status":"training","model_dir":str(self.root),"architecture":self.config["architecture"],"parameters":parameter_count(self.model),"update":self.state["updates"],"completed_episodes":self.state["episodes"],"total_decisions":self.state["decisions"],"total_simulated_ticks":self.state["ticks"],"device":str(self.device),"gpu_name":torch.cuda.get_device_name(self.device) if self.device.type=="cuda" else None,"gpu_allocated_bytes":torch.cuda.memory_allocated(self.device) if self.device.type=="cuda" else None,"cpu_workers":self.env.worker_count,"active_environments":self.instances,"recent_success_rate":float(np.mean([x["success"] for x in recent])) if recent else 0.,"recent_average_board_completion":float(np.mean([x["final_progress"] for x in recent])) if recent else 0.,"recent_maximum_board_completion":max([x["max_progress"] for x in recent],default=0.),"recent_average_survival_ticks":float(np.mean([x["survival_ticks"] for x in recent])) if recent else 0.,"placement_acceptance_rate":(sum(x["counters"][3] for x in recent)/max(1,sum(x["counters"][2] for x in recent))),"action_counts":{"pick":sum(x["counters"][0] for x in recent),"rotate":sum(x["counters"][1] for x in recent),"place":sum(x["counters"][2] for x in recent),"dump":sum(x["counters"][5] for x in recent),"wait":sum(x["counters"][7] for x in recent)},"total_accumulated_training_seconds":self.state["training_seconds"]+time.monotonic()-self.session_start,"session_start_monotonic":self.session_start,"latest_checkpoint":self.checkpoint_path,"last_error":None,"decisions_per_second":self.instances*self.config["simulation"]["rollout_length"]/seconds,"ticks_per_second":ticks/seconds,"episodes_per_second":completed_episodes/max(seconds,1e-9),"learning_rate":self.optimizer.param_groups[0]["lr"],**losses}
        atomic_json(self.root/"info/live.json",summary);append_jsonl(self.root/"info/training.jsonl",summary)
        if self.writer is not None:
            for key in ("recent_success_rate","recent_average_board_completion","recent_maximum_board_completion","recent_average_survival_ticks","policy_loss","value_loss","entropy","approx_kl","learning_rate","decisions_per_second","ticks_per_second","auxiliary_loss","auxiliary_precision","auxiliary_recall","auxiliary_pr_auc","auxiliary_brier","auxiliary_false_negative_rate"):
                if summary.get(key) is not None:self.writer.add_scalar("training/"+key,summary[key],self.state["updates"])
            self.writer.flush()
        print(f"Update {summary['update']} | episodes {summary['completed_episodes']} | board {summary['recent_average_board_completion']:.1%} | loss {losses['policy_loss']:.4f} | {summary['decisions_per_second']:.0f} decisions/s",flush=True)
    def run(self,additional_updates):
        old=signal.getsignal(signal.SIGINT);signal.signal(signal.SIGINT,lambda *_:setattr(self,"stop_requested",True));event(self.root,"training_started",additional_updates=additional_updates,device=str(self.device))
        try:
            for _ in range(additional_updates):
                start=time.monotonic();episodes_before=self.state["episodes"];r=self.collect(self.config["simulation"]["rollout_length"]);loss=self.optimize(r);ticks=int(r.elapsed_ticks.sum());self.state["updates"]+=1;self.state["decisions"]+=int(r.actions.shape[0]*r.actions.shape[1]);self.state["ticks"]+=ticks;self._report(loss,time.monotonic()-start,ticks,self.state["episodes"]-episodes_before)
                if self.state["updates"]%self.config["persistence"]["checkpoint_interval"]==0:self._save()
                if self.state["updates"]%self.config["persistence"]["evaluation_interval"]==0:
                    self._save()
                    from .evaluation import evaluate
                    evaluate(self.root,self.data_dir,str(self.device),len(self.config["seeds"]["evaluation"]),self.threads)
                if self.stop_requested:break
            self._save();event(self.root,"training_stopped",reason="ctrl_c" if self.stop_requested else "completed")
        except Exception as exc:event(self.root,"unexpected_exception",message=str(exc));raise
        finally:signal.signal(signal.SIGINT,old)
