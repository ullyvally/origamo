"""Diagnostic evaluation, peak-state archives, replay verification, and board comparison."""
from __future__ import annotations
import hashlib, json, os, socket, statistics, time, uuid
from pathlib import Path
import numpy as np
import torch
from .experiment import atomic_json, append_jsonl, load_config
from .learning_env import LearningEnvironment, SemanticActionKind, SemanticOutcome, select_device
from .model_factory import create_model, configure_feasibility_filter
from .ppo import sample_actions

SCHEMA=1
KINDS=("PICK","ROTATE","PLACE","DUMP","WAIT")

def _inside(root,path):
    root=Path(root).resolve();path=Path(path).resolve()
    if root!=path and root not in path.parents:raise ValueError("checkpoint must be inside the selected model directory")
    return path

def resolve_checkpoint(root,name):
    root=Path(root)
    aliases={"latest":"latest.pt","best_progress":"best_progress.pt","best_success":"best_success.pt"}
    candidate=root/"checkpoints"/aliases.get(name,name)
    if not candidate.suffix:candidate=candidate.with_suffix(".pt")
    candidate=_inside(root,candidate)
    if not candidate.is_file():raise FileNotFoundError(f"checkpoint not found: {candidate}")
    return candidate

def load_analysis_model(root,checkpoint,device,random_baseline=False,initialization_seed=0):
    config=load_config(root);dev=select_device(device);path=resolve_checkpoint(root,checkpoint)
    payload=torch.load(path,map_location=dev,weights_only=False);saved=payload.get("config",{})
    keys=("architecture","hidden_dim","object_encoder_layers","attention_layers","attention_heads","feedforward_dim")
    if any(saved.get(k)!=config.get(k) for k in keys):raise ValueError("checkpoint architecture is incompatible with model configuration")
    if config["architecture"] in ("relational_history_v1","relational_recurrent_v1"):
        old=saved.get("learning_features",{});new=config["learning_features"]
        if any(old.get(k)!=new.get(k) for k in ("history_length","gru_hidden_dim")):raise ValueError("checkpoint memory architecture is incompatible with model configuration")
    devices=[dev.index or torch.cuda.current_device()] if dev.type=="cuda" else []
    with torch.random.fork_rng(devices=devices):
        if random_baseline:torch.manual_seed(initialization_seed)
        model=create_model(config).to(dev)
        if not random_baseline:model.load_state_dict(payload["model"])
    model.eval();return model,payload,path,config,dev

def seed_sets(root,config):
    path=Path(root)/"info/evaluation_seed_sets.json"
    if path.exists():return json.loads(path.read_text(encoding="utf-8"))
    existing=list(map(int,config["seeds"]["evaluation"]));diagnostic=list(range(4000100000,4000100256));final=list(range(4200000000,4200000128))
    sets={"schema_version":1,"existing_v1":existing,"diagnostic_v1":diagnostic,"final_test_v1":final,
          "policy":"final_test_v1 is reserved for final reporting and must not select checkpoints"}
    atomic_json(path,sets);return sets

def board_signature(observation,i):
    rows=observation.board[i][observation.board_mask[i]]
    records=sorted((int(r[0]),int(r[3]),int(r[4]),int(r[5]),int(r[6]),int(r[1]),int(r[2])) for r in rows)
    bits=[(r[0],int(r[2]==r[1]+1)) for r in records]
    raw=json.dumps([int(observation.global_state[i,0]),int(observation.global_state[i,1]),bits],separators=(",",":"))
    return hashlib.sha256(raw.encode()).hexdigest(),records

def snapshot(observation,i,stats,tick):
    signature,records=board_signature(observation,i);completed=sum(r[2]==r[1]+1 for r in records);total=len(records)
    pieces=lambda values,mask:[{"object_id":int(r[0]),"type":int(r[1]),"orientation":int(r[2]),"x":int(r[3]),"y":int(r[4])} for r in values[i][mask[i]]]
    return {"schema_version":SCHEMA,"level":int(observation.global_state[i,0]),"difficulty":int(observation.global_state[i,1]),"tick":int(tick),"completed":completed,"total":total,"progress":completed/total if total else 0.,"board_signature":signature,
      "targets":[{"target_id":r[0],"kind":r[1],"state":r[2],"group":r[3],"variant":r[4],"x":r[5],"y":r[6],"completed":bool(r[2]==r[1]+1)} for r in records],
      "selected":{"active":bool(observation.selected[i,0]),"type":int(observation.selected[i,1]),"orientation":int(observation.selected[i,2])},
      "conveyor":pieces(observation.conveyor,observation.conveyor_mask),"dump":pieces(observation.dump,observation.dump_mask),"completed_dumps":int(observation.global_state[i,2]),"actions":json.loads(json.dumps(stats))}

def _placement_key(observation,i,row,selection_id):
    target=observation.board[i,int(row[1])]
    return (int(observation.selected[i,1]),int(observation.selected[i,2]),selection_id,int(target[0]),int(row[2]))

class PlacementAttemptTracker:
    """O(1) stable-identity placement/rejection accounting."""
    def __init__(self):self.attempts=set();self.rejected=set();self.last_rejected=None;self.repeated=0;self.consecutive=0
    def record(self,key,outcome):
        if key is not None:self.attempts.add(key)
        if key is not None and outcome==SemanticOutcome.PLACEMENT_REJECTED:
            if key in self.rejected:self.repeated+=1
            else:self.rejected.add(key)
            if self.last_rejected==key:self.consecutive+=1
            self.last_rejected=key
        else:self.last_rejected=None


def run_diagnostic(model_dir,data_dir,device="auto",checkpoint="latest",mode="greedy",episodes=32,threads=0,sampling_seed=0,seed_set="existing_v1",archive_best=0,baseline_seed=0,filter_strength=None,filter_floor=None,filter_temperature=None,filter_bias=None):
    if mode not in ("greedy","stochastic","random-baseline"):raise ValueError("mode must be greedy, stochastic, or random-baseline")
    root=Path(model_dir);model,payload,path,config,dev=load_analysis_model(root,checkpoint,device,mode=="random-baseline",baseline_seed);configure_feasibility_filter(model,filter_strength,filter_floor,filter_temperature,filter_bias)
    sets=seed_sets(root,config);seeds=sets.get(seed_set)
    if seeds is None:raise ValueError(f"unknown evaluation seed set: {seed_set}")
    if episodes<1 or episodes>len(seeds):raise ValueError(f"episodes must be in [1, {len(seeds)}]")
    seeds=np.asarray(seeds[:episodes],dtype=np.uint32);sim=config["simulation"];env=LearningEnvironment(episodes,threads,data_dir=data_dir,history_length=config.get("learning_features",{}).get("history_length",0))
    obs=env.reset(seeds,sim["level"],sim["difficulty"],sim["max_episode_ticks"]);start=time.monotonic();decisions=0
    stats=[{"pick":0,"rotate":0,"place":0,"accepted":0,"rejected":0,"dump":0,"wait":0,"distinct_attempts":0,"repeated_rejected":0,"consecutive_identical_rejected":0,"rotations_before_success":[],"candidate_feasibility_sum":0.0,"candidate_feasibility_count":0,"low_feasibility_place":0} for _ in range(episodes)]
    histories=[[] for _ in range(episodes)];auxiliary_labels=[[] for _ in range(episodes)];auxiliary_probabilities=[[] for _ in range(episodes)];placement_trackers=[PlacementAttemptTracker() for _ in range(episodes)];selection=[0]*episodes;rotations=[0]*episodes
    peak=[snapshot(obs,i,stats[i],0) for i in range(episodes)]
    for state in peak:state["history_length"]=0
    peak_tick=[0]*episodes;milestones=[{} for _ in range(episodes)]
    devices=[dev.index or torch.cuda.current_device()] if dev.type=="cuda" else []
    try:
      with torch.random.fork_rng(devices=devices):
        torch.manual_seed(int(sampling_seed))
        while True:
            results=env.sim.results();live=results["status"]==0
            if not live.any():break
            before=obs;before_ticks=before.global_state[:,3].astype(np.uint64)
            with torch.no_grad():policy_output=model(before.to_torch(dev));actions,_=sample_actions(policy_output,deterministic=mode=="greedy")
            action_np=actions.cpu().numpy().astype(np.int32);transition=env.step(action_np);decisions+=int(live.sum());step_progress=LearningEnvironment.progress(transition.observations)
            for i,row in enumerate(action_np):
                if not live[i]:continue
                kind=int(row[0]);stats[i][KINDS[kind].lower()]+=1
                if policy_output.placement_feasibility_logits is not None and before.target_mask[i].any():
                    candidates=torch.sigmoid(policy_output.placement_feasibility_logits[i][torch.as_tensor(before.target_mask[i],device=dev)]/model.filter_temperature+model.filter_bias);stats[i]["candidate_feasibility_sum"]+=float(candidates.sum().cpu());stats[i]["candidate_feasibility_count"]+=int(candidates.numel())
                    if kind==SemanticActionKind.PLACE and float(candidates.max().cpu())<.5:stats[i]["low_feasibility_place"]+=1
                piece_id=int(before.conveyor[i,int(row[1]),0]) if kind==SemanticActionKind.PICK else None
                target_id=int(before.board[i,int(row[1]),0]) if kind==SemanticActionKind.PLACE else None
                record={"tick":int(before_ticks[i]),"elapsed_ticks":int(transition.observations.global_state[i,3]-before_ticks[i]),"kind":kind,"index":int(row[1]),"parameter":int(row[2]),"piece_object_id":piece_id,"target_object_id":target_id,"outcome":int(transition.outcomes[i])};histories[i].append(record)
                # Consecutive rejection sequences are broken by every action
                # except an immediately repeated rejection of the same stable
                # placement identity.
                key=None
                if kind==SemanticActionKind.PICK and transition.outcomes[i]==SemanticOutcome.PICKED:selection[i]+=1;rotations[i]=0
                if kind==SemanticActionKind.ROTATE:rotations[i]+=1
                if kind==SemanticActionKind.PLACE:
                    key=_placement_key(before,i,row,selection[i]);record["placement_key"]=list(key)
                    if transition.outcomes[i]==SemanticOutcome.PLACEMENT_ACCEPTED:stats[i]["accepted"]+=1;stats[i]["rotations_before_success"].append(rotations[i])
                    elif transition.outcomes[i]==SemanticOutcome.PLACEMENT_REJECTED:stats[i]["rejected"]+=1
                if kind==SemanticActionKind.PLACE and int(transition.outcomes[i]) in (SemanticOutcome.PLACEMENT_ACCEPTED,SemanticOutcome.PLACEMENT_REJECTED) and policy_output.placement_feasibility_logits is not None:
                    auxiliary_labels[i].append(int(transition.outcomes[i])==SemanticOutcome.PLACEMENT_ACCEPTED);auxiliary_probabilities[i].append(float(torch.sigmoid(policy_output.placement_feasibility_logits[i,int(row[1]),int(row[2])]).cpu()))
                placement_trackers[i].record(key,int(transition.outcomes[i]))
                stats[i]["distinct_attempts"]=len(placement_trackers[i].attempts);stats[i]["repeated_rejected"]=placement_trackers[i].repeated;stats[i]["consecutive_identical_rejected"]=placement_trackers[i].consecutive
                progress=step_progress[i]
                if progress>peak[i]["progress"]:
                    peak[i]=snapshot(transition.observations,i,stats[i],transition.observations.global_state[i,3]);peak_tick[i]=int(transition.observations.global_state[i,3]);peak[i]["history_length"]=len(histories[i])
                for threshold in (.25,.5,.75,.9,1.0):
                    if progress>=threshold and str(threshold) not in milestones[i]:milestones[i][str(threshold)]={"tick":int(transition.observations.global_state[i,3]),"progress":float(progress)}
            obs=transition.observations
      metrics=env.episode_metrics();results=env.sim.results();elapsed=time.monotonic()-start;episode_rows=[]
      for i in range(episodes):
        stats[i]["distinct_attempts"]=len(placement_trackers[i].attempts);terminal=int(results[i]["status"]);final=float(metrics["final_progress"][i])
        if auxiliary_labels[i]:
            labels=np.asarray(auxiliary_labels[i],bool);probabilities=np.asarray(auxiliary_probabilities[i]);predicted=probabilities>=.5;tp=int(np.sum(predicted&labels));fp=int(np.sum(predicted&~labels));fn=int(np.sum(~predicted&labels));positives=int(labels.sum());negatives=int((~labels).sum());pr_auc=None
            if positives and negatives:
                ranked=labels[np.argsort(-probabilities)];pr_auc=float(np.sum((np.cumsum(ranked)/np.arange(1,len(ranked)+1))*ranked)/positives)
            stats[i]["auxiliary"]={"accepted_labels":positives,"rejected_labels":negatives,"mean_predicted_feasibility":float(probabilities.mean()),"precision":tp/(tp+fp) if tp+fp else None,"recall":tp/positives if positives else None,"false_negative_rate":fn/positives if positives else None,"pr_auc":pr_auc,"brier":float(np.mean((probabilities-labels)**2))}
        episode_rows.append({"episode":i,"checkpoint":str(path),"checkpoint_update":int(payload["state"]["updates"]),"mode":mode,"sampling_seed":int(sampling_seed),"baseline_initialization_seed":int(baseline_seed) if mode=="random-baseline" else None,"game_seed":int(seeds[i]),"level":int(results[i]["level"]),"difficulty":int(results[i]["difficulty"]),"status":terminal,"terminal_reason":int(results[i]["terminal_reason"]),"ticks":int(results[i]["ticks_executed"]),"success":bool(results[i]["success"]),"final_progress":final,"peak_progress":float(peak[i]["progress"]),"peak_tick":peak_tick[i],"actions":stats[i],"milestones":milestones[i],"history":histories[i],"peak_snapshot":peak[i]})
      summary=summarize(episode_rows,elapsed,decisions,path,payload,config,mode,sampling_seed,seed_set,seeds,baseline_seed,model)
      write_evaluation(root,summary,episode_rows)
      if archive_best:archive_states(root,summary,episode_rows,archive_best)
      return summary
    finally:env.close()

def summarize(rows,elapsed,decisions,path,payload,config,mode,sampling_seed,seed_set,seeds,baseline_seed,model=None):
    wins=[r for r in rows if r["success"]];places=sum(r["actions"]["place"] for r in rows);accepted=sum(r["actions"]["accepted"] for r in rows)
    ordered=sorted(range(len(rows)),key=lambda i:rows[i]["final_progress"]);representatives={"worst_episode":ordered[0],"median_episode":min(ordered,key=lambda i:abs(rows[i]["final_progress"]-statistics.median(r["final_progress"] for r in rows))),"best_episode":max(ordered,key=lambda i:(rows[i]["peak_progress"],-rows[i]["peak_tick"]))}
    candidate_count=sum(r["actions"].get("candidate_feasibility_count",0) for r in rows);executed_count=sum((x.get("accepted_labels",0)+x.get("rejected_labels",0)) for r in rows for x in ([r["actions"].get("auxiliary",{})]));executed_sum=sum(x.get("mean_predicted_feasibility",0.)*(x.get("accepted_labels",0)+x.get("rejected_labels",0)) for r in rows for x in ([r["actions"].get("auxiliary",{})]));features={"strength":getattr(model,"filter_strength",0.0),"floor":getattr(model,"filter_floor",None),"temperature":getattr(model,"filter_temperature",None),"bias":getattr(model,"filter_bias",None)}
    return {"schema_version":2,"run_id":"eval_"+uuid.uuid4().hex,"time_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"checkpoint":str(path),"checkpoint_update":int(payload["state"]["updates"]),"architecture":config["architecture"],"mode":mode,"sampling_seed":int(sampling_seed),"baseline_initialization_seed":int(baseline_seed) if mode=="random-baseline" else None,"seed_set":seed_set,"seeds":list(map(int,seeds)),"episodes":len(rows),"success_rate":len(wins)/len(rows),"average_final_progress":float(np.mean([r["final_progress"] for r in rows])),"average_peak_progress":float(np.mean([r["peak_progress"] for r in rows])),"maximum_individual_progress":max(r["peak_progress"] for r in rows),"average_survival_ticks":float(np.mean([r["ticks"] for r in rows])),"mean_completion_ticks":float(np.mean([r["ticks"] for r in wins])) if wins else None,"placement_acceptance_rate":accepted/max(places,1),"mean_executed_place_feasibility":executed_sum/max(executed_count,1),"mean_candidate_feasibility":sum(r["actions"].get("candidate_feasibility_sum",0.) for r in rows)/max(candidate_count,1),"low_feasibility_place_frequency":sum(r["actions"].get("low_feasibility_place",0) for r in rows)/max(places,1),"feasibility_filter":features,"action_counts":{kind:sum(r["actions"].get(kind,0) for r in rows) for kind in ("pick","rotate","place","dump","wait")},"repeated_rejected_placements":sum(r["actions"]["repeated_rejected"] for r in rows),"consecutive_identical_rejected_placements":sum(r["actions"]["consecutive_identical_rejected"] for r in rows),"decisions":decisions,"runtime_seconds":elapsed,"evaluation_decisions_per_second":decisions/max(elapsed,1e-9),"evaluation_episodes_per_second":len(rows)/max(elapsed,1e-9),"representative_episodes":representatives}

def write_evaluation(root,summary,rows):
    directory=Path(root)/"info/evaluations";directory.mkdir(parents=True,exist_ok=True);stem=summary["run_id"]
    atomic_json(directory/f"{stem}_summary.json",summary)
    for row in rows:append_jsonl(directory/f"{stem}_episodes.jsonl",row)
    atomic_json(directory/f"{stem}_representatives.json",{name:rows[index] for name,index in summary["representative_episodes"].items()})
    append_jsonl(Path(root)/"info/evaluation.jsonl",summary)

def snapshot_text(meta,s):
    lines=["ORIGAMO_BEST_STATE 1","",f"archive_id={meta['archive_id']}",f"checkpoint={meta['checkpoint']}",f"checkpoint_update={meta['checkpoint_update']}",f"mode={meta['mode']}",f"sampling_seed={meta['sampling_seed']}",f"level={s['level']}",f"difficulty={s['difficulty']}",f"seed={meta['game_seed']}",f"tick={s['tick']}",f"completed={s['completed']}",f"total={s['total']}",f"progress={s['progress']:.8f}",f"board_signature={s['board_signature']}","","BOARD:"]
    groups={}
    for t in s["targets"]:groups.setdefault(t["group"],[]).append(t)
    for group in sorted(groups):
        lines.append(f"G{group}:")
        for t in sorted(groups[group],key=lambda x:(x["target_id"],x["y"],x["x"])):lines.append("  target={target_id} kind={kind} state={state} x={x} y={y} variant={variant} completed={completed}".format(**t))
    lines.extend(["","SELECTED:",json.dumps(s["selected"],sort_keys=True),"","CONVEYOR:"]+[json.dumps(x,sort_keys=True) for x in s["conveyor"]]+["","DUMP:"]+([json.dumps(x,sort_keys=True) for x in s["dump"]] or ["empty"])+["","ACTIONS:",json.dumps(s["actions"],sort_keys=True)])
    return "\n".join(lines)+"\n"

class ArchiveLock:
    """Short-lived, archive-only interprocess lock with stale-owner recovery."""
    def __init__(self,root,timeout=30.0):self.path=Path(root)/"info/best_states/.archive.lock";self.timeout=timeout;self.owned=False
    def __enter__(self):
        self.path.parent.mkdir(parents=True,exist_ok=True);deadline=time.monotonic()+self.timeout
        while True:
            try:
                fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,json.dumps({"pid":os.getpid(),"host":socket.gethostname(),"created":time.time()}).encode());os.close(fd);self.owned=True;return self
            except FileExistsError:
                stale=False
                try:
                    owner=json.loads(self.path.read_text());
                    if owner.get("host")==socket.gethostname():
                        try:os.kill(int(owner["pid"]),0)
                        except OSError:stale=True
                    elif time.time()-float(owner.get("created",0))>300:stale=True
                except (OSError,ValueError,KeyError,json.JSONDecodeError):
                    # The creator may still be writing the tiny owner record.
                    # Only recover malformed locks after the stale interval.
                    try:stale=time.time()-self.path.stat().st_mtime>300
                    except FileNotFoundError:continue
                if stale:
                    try:self.path.unlink()
                    except FileNotFoundError:pass
                    continue
                if time.monotonic()>=deadline:raise TimeoutError("timed out waiting for Best States Archive lock")
                time.sleep(.02)
    def __exit__(self,*_):
        if self.owned:self.path.unlink(missing_ok=True)

def atomic_text(path,value):
    path=Path(path);tmp=path.with_name(path.name+"."+uuid.uuid4().hex+".tmp")
    with tmp.open("w",encoding="utf-8") as f:f.write(value);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)

def archive_states(root,summary,rows,capacity=20):
    directory=Path(root)/"info/best_states";replays=Path(root)/"replays";directory.mkdir(parents=True,exist_ok=True);replays.mkdir(parents=True,exist_ok=True);index_path=directory/"index.json"
    with ArchiveLock(root):
        index=json.loads(index_path.read_text()) if index_path.exists() else {"schema_version":1,"capacity":capacity,"items":[]};items=index["items"]
        obsolete=[]
        for row in sorted(rows,key=lambda r:(r["peak_progress"],-r["peak_tick"]),reverse=True):
            state=row["peak_snapshot"];existing=next((x for x in items if x["board_signature"]==state["board_signature"]),None);peak_actions=state["actions"];efficiency=(state["tick"],peak_actions["rejected"])
            if existing and efficiency>=tuple(existing.get("efficiency",(existing["peak_tick"],existing["rejected"]))):continue
            # Replacement uses a new ID: an interrupted write can leave an
            # unreferenced file, but can never corrupt the indexed old entry.
            archive_id="best_"+uuid.uuid4().hex
            meta={"archive_id":archive_id,"checkpoint":summary["checkpoint"],"checkpoint_update":summary["checkpoint_update"],"level":state["level"],"difficulty":state["difficulty"],"game_seed":row["game_seed"],"mode":summary["mode"],"sampling_seed":summary["sampling_seed"],"peak_completed":state["completed"],"total":state["total"],"peak_progress":state["progress"],"peak_tick":state["tick"],"accepted":peak_actions["accepted"],"rejected":peak_actions["rejected"],"action_count":state.get("history_length",0),"board_signature":state["board_signature"],"snapshot_filename":archive_id+".txt","replay_filename":archive_id+".json","created_utc":summary["time_utc"],"efficiency":list(efficiency),"verified":False}
            atomic_json(replays/meta["replay_filename"],{"schema_version":1,**meta,"actions":row["history"][:meta["action_count"]],"expected_snapshot":state})
            atomic_text(directory/meta["snapshot_filename"],snapshot_text(meta,state))
            if existing:items.remove(existing);obsolete.append(existing)
            items.append(meta)
        items.sort(key=lambda x:(x["peak_progress"],-x["peak_tick"],-x["rejected"]),reverse=True);obsolete.extend(items[capacity:]);index["items"]=items[:capacity];index["capacity"]=capacity
        # Commit index before deleting now-unreferenced files. A crash can only
        # leave harmless orphans, never references to absent files.
        atomic_json(index_path,index)
        for removed in obsolete:
            (directory/removed["snapshot_filename"]).unlink(missing_ok=True);(replays/removed["replay_filename"]).unlink(missing_ok=True)

def load_archive(root,archive_id):
    index=json.loads((Path(root)/"info/best_states/index.json").read_text());item=next((x for x in index["items"] if x["archive_id"]==archive_id),None)
    if item is None:raise KeyError(f"unknown archive: {archive_id}")
    replay=json.loads((Path(root)/"replays"/item["replay_filename"]).read_text());return index,item,replay

def compare_boards(root,a,b):
    _,ma,ra=load_archive(root,a);_,mb,rb=load_archive(root,b);sa=ra["expected_snapshot"];sb=rb["expected_snapshot"]
    ida={(t["target_id"],t["kind"],t["group"],t["x"],t["y"]):t for t in sa["targets"]};idb={(t["target_id"],t["kind"],t["group"],t["x"],t["y"]):t for t in sb["targets"]}
    if sa["level"]!=sb["level"] or set(ida)!=set(idb):raise ValueError("archived boards use incompatible level definitions or target identities")
    ca={k for k,v in ida.items() if v["completed"]};cb={k for k,v in idb.items() if v["completed"]};fmt=lambda values:[{"target_id":k[0],"kind":k[1],"group":k[2],"x":k[3],"y":k[4]} for k in sorted(values)]
    result={"state_a":a,"state_b":b,"completed_in_both":fmt(ca&cb),"completed_only_a":fmt(ca-cb),"completed_only_b":fmt(cb-ca),"incomplete_in_both":fmt(set(ida)-ca-cb),"a_progress":sa["progress"],"b_progress":sb["progress"],"progress_difference":sa["progress"]-sb["progress"],"a_tick":sa["tick"],"b_tick":sb["tick"],"a_accepted":ma["accepted"],"b_accepted":mb["accepted"],"a_rejected":ma["rejected"],"b_rejected":mb["rejected"]}
    out=Path(root)/"info/comparisons";out.mkdir(parents=True,exist_ok=True);name="board_comparison_"+uuid.uuid4().hex;atomic_json(out/(name+".json"),result)
    text="BOARD COMPARISON\n\nA: {0}\nB: {1}\n\nCompleted in both: {2}\nCompleted only in A: {3}\nCompleted only in B: {4}\nIncomplete in both: {5}\n\nA progress: {6:.2%}\nB progress: {7:.2%}\n\nPersistently incomplete:\n{8}\n".format(a,b,len(ca&cb),len(ca-cb),len(cb-ca),len(set(ida)-ca-cb),sa["progress"],sb["progress"],"\n".join("  target={target_id} group={group}".format(**x) for x in result["incomplete_in_both"]))
    (out/(name+".txt")).write_text(text,encoding="utf-8");return result,text

def _visible_projection(state):
    target_fields=("target_id","kind","state","group","variant","x","y","completed");piece_fields=("object_id","type","orientation","x","y")
    return {"tick":state["tick"],"targets":[{k:t[k] for k in target_fields} for t in sorted(state["targets"],key=lambda x:x["target_id"])],"selected":state["selected"],"conveyor":[{k:o[k] for k in piece_fields} for o in sorted(state["conveyor"],key=lambda x:x["object_id"])],"dump":[{k:o[k] for k in piece_fields} for o in sorted(state["dump"],key=lambda x:x["object_id"])],"completed_dumps":state["completed_dumps"]}

def _first_mismatch(expected,actual,path="state"):
    if type(expected) is not type(actual):return f"{path}: expected type {type(expected).__name__}, got {type(actual).__name__}"
    if isinstance(expected,dict):
        if set(expected)!=set(actual):return f"{path}: fields differ (expected {sorted(expected)}, got {sorted(actual)})"
        for key in expected:
            mismatch=_first_mismatch(expected[key],actual[key],f"{path}.{key}")
            if mismatch:return mismatch
    elif isinstance(expected,list):
        if len(expected)!=len(actual):return f"{path}: expected {len(expected)} entries, got {len(actual)}"
        for index,(left,right) in enumerate(zip(expected,actual)):
            mismatch=_first_mismatch(left,right,f"{path}[{index}]")
            if mismatch:return mismatch
    elif expected!=actual:return f"{path}: expected {expected!r}, got {actual!r}"
    return None

def verify_replay(root,data_dir,archive_id,threads=1):
    _,item,replay=load_archive(root,archive_id);expected=replay["expected_snapshot"];env=LearningEnvironment(1,threads,data_dir=data_dir);obs=env.reset([item["game_seed"]],[item["level"]],[item["difficulty"]],[max(expected["tick"]+1,1)])
    try:
      for n,record in enumerate(replay["actions"]):
        kind=record["kind"];row=np.array([[kind,record["index"],record["parameter"]]],np.int32);before_tick=int(obs.global_state[0,3])
        if kind==SemanticActionKind.PICK:
            ids=obs.conveyor[0,:,0];matches=np.flatnonzero(obs.conveyor_mask[0]&(ids==record["piece_object_id"]));
            if not len(matches):raise ValueError(f"replay mismatch at action {n}: piece object is absent")
            row[0,1]=matches[0]
        elif kind==SemanticActionKind.PLACE:
            ids=obs.board[0,:,0];matches=np.flatnonzero(obs.board_mask[0]&(ids==record["target_object_id"]));
            if not len(matches):raise ValueError(f"replay mismatch at action {n}: target object is absent")
            row[0,1]=matches[0]
        transition=env.step(row);obs=transition.observations;actual_elapsed=int(obs.global_state[0,3])-before_tick
        if actual_elapsed!=record["elapsed_ticks"]:raise ValueError(f"replay timing mismatch at action {n}: expected {record['elapsed_ticks']} elapsed ticks, got {actual_elapsed}")
        if int(transition.outcomes[0])!=record["outcome"]:raise ValueError(f"replay outcome mismatch at action {n}: expected {record['outcome']}, got {int(transition.outcomes[0])}")
      actual=snapshot(obs,0,{},int(obs.global_state[0,3]));mismatch=_first_mismatch(_visible_projection(expected),_visible_projection(actual))
      if mismatch:raise ValueError("replay visible-state mismatch: "+mismatch)
      actual_signature,_=board_signature(obs,0)
      if actual_signature!=expected["board_signature"]:raise ValueError(f"replay board-signature mismatch: expected {expected['board_signature']}, got {actual_signature}")
      with ArchiveLock(root):
          index_path=Path(root)/"info/best_states/index.json";index=json.loads(index_path.read_text());current=next((x for x in index["items"] if x["archive_id"]==archive_id),None)
          if current is None:raise ValueError("archive disappeared while replay verification was running")
          current["verified"]=True;atomic_json(index_path,index)
      return {"archive_id":archive_id,"verified":True,"tick":actual["tick"],"board_signature":actual_signature}
    finally:env.close()

def aggregate_runs(root,runs,label="stochastic_comparison"):
    """Persist mean/sample variation without merging individual sampling seeds."""
    metrics=("success_rate","average_final_progress","average_peak_progress","maximum_individual_progress","average_survival_ticks","placement_acceptance_rate","repeated_rejected_placements")
    aggregate={"schema_version":1,"label":label,"runs":[{"run_id":r["run_id"],"sampling_seed":r["sampling_seed"],"checkpoint":r["checkpoint"],"checkpoint_update":r["checkpoint_update"]} for r in runs],"metrics":{}}
    for key in metrics:
        values=np.asarray([r[key] for r in runs],dtype=float);aggregate["metrics"][key]={"mean":float(values.mean()),"standard_deviation":float(values.std()),"minimum":float(values.min()),"maximum":float(values.max())}
    directory=Path(root)/"info/comparisons";directory.mkdir(parents=True,exist_ok=True);name=label+"_"+uuid.uuid4().hex;atomic_json(directory/(name+".json"),aggregate);return aggregate

def save_checkpoint_comparison(root,left,right):
    if left["seeds"]!=right["seeds"]:raise ValueError("checkpoint comparison requires identical game seeds")
    metrics=("success_rate","average_final_progress","average_peak_progress","maximum_individual_progress","average_survival_ticks","mean_completion_ticks","placement_acceptance_rate","repeated_rejected_placements","consecutive_identical_rejected_placements","evaluation_decisions_per_second","evaluation_episodes_per_second")
    side=lambda run:{"checkpoint":run["checkpoint"],"checkpoint_update":run["checkpoint_update"],"architecture":run["architecture"],"mode":run["mode"],"sampling_seed":run["sampling_seed"],"seed_set":run["seed_set"],"episodes":run["episodes"],**{key:run[key] for key in metrics}}
    report={"schema_version":1,"comparison_id":"checkpoint_comparison_"+uuid.uuid4().hex,"time_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"identical_game_seeds":True,"game_seeds":left["seeds"],"checkpoint_a":side(left),"checkpoint_b":side(right)}
    directory=Path(root)/"info/comparisons";directory.mkdir(parents=True,exist_ok=True);atomic_json(directory/(report["comparison_id"]+".json"),report)
    lines=["CHECKPOINT COMPARISON 1","",f"A: {report['checkpoint_a']['checkpoint']} (update {report['checkpoint_a']['checkpoint_update']})",f"B: {report['checkpoint_b']['checkpoint']} (update {report['checkpoint_b']['checkpoint_update']})",f"mode: {left['mode']}",f"seed_set: {left['seed_set']}",f"episodes: {left['episodes']}",""]
    for key in metrics:lines.append(f"{key}: A={report['checkpoint_a'][key]} B={report['checkpoint_b'][key]}")
    atomic_text(directory/(report["comparison_id"]+".txt"),"\n".join(lines)+"\n");return report
