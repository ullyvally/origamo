"""Conservative command line lifecycle for candidate_double_dqn_v1."""
from __future__ import annotations
import argparse,json,os,random,time,signal,pickle,uuid
from collections import Counter
from dataclasses import asdict
from pathlib import Path
import numpy as np
import torch
from .ai007 import AI007Config,DoubleDQN,ReplayBuffer,ReplayJournal,propose_indices,transition_entry,rec_event_vector
from .candidate_options import CandidateOptionEnvironment,CandidateKind,option_reward
from .expert_iteration import decision_record
from .native import SEMANTIC_ACTION_DTYPE
from .simulator import SimulatorBatch

def atomic_json(path,value):
    path=Path(path);tmp=path.with_suffix(path.suffix+".tmp");data=(json.dumps(value,indent=2,sort_keys=True)+"\n").encode()
    with tmp.open("wb") as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
    os.replace(tmp,path)

def append_jsonl(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a",encoding="utf-8") as stream:stream.write(json.dumps(value,separators=(",",":"),default=dict)+"\n");stream.flush()

def process_rss_bytes():
    if os.name=="nt":
        import ctypes
        class Counters(ctypes.Structure):_fields_=[("cb",ctypes.c_ulong),("PageFaultCount",ctypes.c_ulong),("PeakWorkingSetSize",ctypes.c_size_t),("WorkingSetSize",ctypes.c_size_t),("QuotaPeakPagedPoolUsage",ctypes.c_size_t),("QuotaPagedPoolUsage",ctypes.c_size_t),("QuotaPeakNonPagedPoolUsage",ctypes.c_size_t),("QuotaNonPagedPoolUsage",ctypes.c_size_t),("PagefileUsage",ctypes.c_size_t),("PeakPagefileUsage",ctypes.c_size_t)]
        counters=Counters();counters.cb=ctypes.sizeof(counters)
        return int(counters.WorkingSetSize) if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(),ctypes.byref(counters),counters.cb) else None
    import resource
    value=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value*(1 if __import__("sys").platform=="darwin" else 1024))

def win_archive_path(root,transition,options,nonce=None):
    nonce=time.time_ns() if nonce is None else nonce
    return Path(root)/"wins"/f"win-l{transition.level}-d{transition.difficulty}-s{transition.seed}-o{options}-{nonce}.json"

def initialize(root,config):
    root=Path(root)
    if root.exists() and any(root.iterdir()):raise FileExistsError(f"nonempty model directory: {root}")
    for child in ("checkpoints/snapshots","replay","wins","info"): (root/child).mkdir(parents=True,exist_ok=True)
    atomic_json(root/"config.json",asdict(config.validate()));atomic_json(root/"runtime.json",{"checkpoint_interval_options":config.checkpoint_interval_options});learner=DoubleDQN(config);replay=ReplayBuffer(config.replay_capacity,config.replay_win_retention);replay.journal=ReplayJournal(root/"replay/replay.log",config.replay_capacity)
    save(root,learner,replay,{"options":0,"native_ticks":0,"episodes":0,"victories":0,"run_id":0})
    initial=json.loads((root/"checkpoints/latest.json").read_text());(root/"checkpoints/snapshots"/initial["checkpoint"]).with_suffix(".pin").write_text("initial untrained baseline\n");atomic_json(root/"checkpoints/initial.json",initial)
    return sum(parameter.numel() for parameter in learner.online.parameters())

def load_config(root):return AI007Config(**json.loads((Path(root)/"config.json").read_text())).validate()

def load_runtime(root,config):
    path=Path(root)/"runtime.json";return json.loads(path.read_text()) if path.exists() else {"checkpoint_interval_options":config.checkpoint_interval_options}

def parse_episode_ticks(spec):
    """Parse a ``LEVEL=TICKS[,LEVEL=TICKS...]`` CLI spec into an int-keyed map."""
    result={}
    for part in str(spec or "").split(","):
        if not part.strip():continue
        level,ticks=part.split("=");result[int(level)]=int(ticks)
    return result

def save(root,learner,replay,counters,fault_hook=None):
    fault_hook=fault_hook or (lambda _stage:None)
    save_started=time.perf_counter();root=Path(root);save_id=f"{counters['options']:012d}-{replay.generation:012d}-{learner.updates:012d}-{time.time_ns()}";snap=root/"checkpoints/snapshots";snap.mkdir(parents=True,exist_ok=True);checkpoint=snap/f"{save_id}.pt";tmp=checkpoint.with_suffix(".pt.tmp");journal=getattr(replay,"journal",ReplayJournal(root/"replay/replay.log",replay.capacity));journal.sync()
    fault_hook("after_journal_sync")
    if journal.records>replay.capacity*2:
        journal=journal.compact_to(replay,root/"replay"/f"replay-{save_id}.log");fault_hook("after_compaction");replay.journal=journal
    journal.sync();journal_end=journal.path.stat().st_size
    payload={"version":4,"save_id":save_id,"replay_generation":replay.generation,"replay_log":str(journal.path.relative_to(root)),"journal_end":journal_end,"config":asdict(learner.config),"online":learner.online.state_dict(),"target":learner.target.state_dict(),"optimizer":learner.optimizer.state_dict(),"updates":learner.updates,"counters":counters,"python_rng":random.getstate(),"numpy_rng":np.random.get_state(),"torch_rng":torch.get_rng_state(),"cuda_rng":torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None}
    torch.save(payload,tmp);fault_hook("during_checkpoint_serialization")
    with tmp.open("rb+") as stream:os.fsync(stream.fileno())
    torch.load(tmp,map_location="cpu",weights_only=False);os.replace(tmp,checkpoint);fault_hook("after_checkpoint_commit");manifest=root/"checkpoints/latest.json"
    manifest_value={"save_id":save_id,"checkpoint":checkpoint.name,"replay_log":str(journal.path.relative_to(root)),"replay_generation":replay.generation,"journal_end":journal_end}
    if manifest.exists():atomic_json(root/"checkpoints/previous.json",json.loads(manifest.read_text()))
    fault_hook("before_manifest_commit");atomic_json(manifest,manifest_value);fault_hook("after_manifest_commit");atomic_json(root/"info/status.json",{**counters,"updates":learner.updates,"replay_size":replay.size,"save_id":save_id,"journal_end":journal_end})
    keep={json.loads((root/"checkpoints"/name).read_text())["checkpoint"] for name in ("latest.json","previous.json") if (root/"checkpoints"/name).exists()}
    for old in snap.glob("*.pt"):
        if old.name not in keep and not old.with_suffix(".pin").exists():old.unlink()
    referenced={json.loads((root/"checkpoints"/name).read_text()).get("replay_log") for name in ("latest.json","previous.json") if (root/"checkpoints"/name).exists()}
    for pin in snap.glob("*.pin"):
        pinned=pin.with_suffix(".pt")
        if pinned.exists():referenced.add(torch.load(pinned,map_location="cpu",weights_only=False).get("replay_log"))
    for old in (root/"replay").glob("*.log"):
        if str(old.relative_to(root)) not in referenced:old.unlink()
    return {"checkpoint_seconds":time.perf_counter()-save_started,"checkpoint_bytes":checkpoint.stat().st_size,"journal_bytes":journal.path.stat().st_size}

def _load_snapshot(root,name,repair=False):
    root=Path(root);manifest=json.loads((root/"checkpoints"/name).read_text());snap=root/"checkpoints/snapshots";payload=torch.load(snap/manifest["checkpoint"],map_location="cpu",weights_only=False)
    if payload.get("version") in (3,4):
        boundary=manifest.get("journal_end",payload.get("journal_end"))
        journal=ReplayJournal(root/manifest["replay_log"],payload["config"]["replay_capacity"],create=False)
        if boundary is None:boundary=journal.boundary_for_generation(manifest["replay_generation"])
        replay,_=journal.load(manifest["replay_generation"],boundary,repair=repair);replay.journal=journal
    elif payload.get("version")==2:replay=ReplayBuffer.load(snap/manifest["replay"])
    else:raise ValueError("unsupported AI007 checkpoint version")
    if payload["save_id"]!=manifest["save_id"] or payload["replay_generation"]!=manifest["replay_generation"] or replay.generation!=manifest["replay_generation"]:raise ValueError("checkpoint/replay generation mismatch")
    return payload,replay

def restore(root,device,load_replay=True):
    config=load_config(root);learner=DoubleDQN(config,device);errors=[]
    for name in ("latest.json","previous.json"):
        try:
            if load_replay: payload,replay=_load_snapshot(root,name,repair=True)
            else:
                manifest=json.loads((Path(root)/"checkpoints"/name).read_text());payload=torch.load(Path(root)/"checkpoints/snapshots"/manifest["checkpoint"],map_location="cpu",weights_only=False);replay=None
                if payload["save_id"]!=manifest["save_id"] or payload["replay_generation"]!=manifest["replay_generation"]:raise ValueError("checkpoint manifest mismatch")
            break
        except (OSError,ValueError,EOFError,RuntimeError,pickle.UnpicklingError) as exc:errors.append(f"{name}: {exc}")
    else:raise RuntimeError("no consistent AI007 snapshot; "+"; ".join(errors))
    saved_config=AI007Config(**payload["config"]).validate()
    if asdict(saved_config)!=asdict(config):raise ValueError("checkpoint configuration mismatch")
    if payload.get("version",0)<4 and config.reward_mode=="terminal_potential":raise ValueError("legacy terminal-potential checkpoint has incompatible truncation semantics; initialize a new experimental arm")
    learner.online.load_state_dict(payload["online"]);learner.target.load_state_dict(payload["target"]);learner.optimizer.load_state_dict(payload["optimizer"]);learner.updates=payload["updates"]
    random.setstate(payload["python_rng"]);np.random.set_state(payload["numpy_rng"]);torch.set_rng_state(payload["torch_rng"])
    if torch.cuda.is_available() and payload.get("cuda_rng") is not None:torch.cuda.set_rng_state_all(payload["cuda_rng"])
    if replay is not None:replay.win_retention=config.replay_win_retention  # operational knob survives old pickles
    return config,learner,replay,payload["counters"]

def _snapshot_payload(root,name="latest.json"):
    root=Path(root);manifest=json.loads((root/"checkpoints"/name).read_text());payload=torch.load(root/"checkpoints/snapshots"/manifest["checkpoint"],map_location="cpu",weights_only=False)
    if payload["save_id"]!=manifest["save_id"] or payload["replay_generation"]!=manifest["replay_generation"]:raise ValueError("checkpoint manifest mismatch")
    return payload

def _warm_family(architecture):
    if architecture=="candidate_recurrent_v6":return 6
    if architecture in ("candidate_double_dqn_v4","expert_iteration_v5"):return 4
    if architecture=="candidate_double_dqn_v3":return 3
    return 2

def check_warm_compatibility(source,target):
    for field in ("hidden_dim","attention_layers","attention_heads","rejection_history_features","expected_progress_head"):
        if getattr(source,field)!=getattr(target,field):raise ValueError(f"warm start incompatible field: {field}")
    source_family,target_family=_warm_family(source.architecture),_warm_family(target.architecture)
    if not (source_family==target_family or (source_family==4 and target_family==6)):
        raise ValueError(f"warm start incompatible architectures: {source.architecture} -> {target.architecture}")
    if source_family==target_family==6 and source.recurrent_hidden!=target.recurrent_hidden:
        raise ValueError("warm start incompatible recurrent_hidden")

def warm_start(root,source,config,device="cpu"):
    """Create a new arm from a frozen checkpoint without mutating the source.

    Same-family architectures load exactly. v4/v5 -> v6 is allowed: shared tensors
    load and the recurrence modulation stays zero-initialized, so the warm arm
    reproduces its base until recurrence earns an effect (v6 precedent).
    """
    root=Path(root);source=Path(source)
    if root.exists() and any(root.iterdir()):raise FileExistsError(f"nonempty model directory: {root}")
    payload=_snapshot_payload(source);source_config=AI007Config(**payload["config"]).validate();target_config=AI007Config(**asdict(config)).validate();check_warm_compatibility(source_config,target_config)
    initialize(root,target_config)
    _,learner,_,_=restore(root,device,load_replay=False)
    loaded=learner.online.load_state_dict(payload["online"],strict=False);learner.target.load_state_dict(payload["online"],strict=False)
    if target_config.architecture=="candidate_recurrent_v6" and source_config.architecture!="candidate_recurrent_v6":
        for module in (learner.online,learner.target):
            torch.nn.init.zeros_(module.rec_proj.weight);torch.nn.init.zeros_(module.rec_proj.bias)
    learner.target.load_state_dict(learner.online.state_dict());learner.updates=0
    replay=ReplayBuffer(target_config.replay_capacity,target_config.replay_win_retention);replay.journal=ReplayJournal(root/"replay/replay.log",target_config.replay_capacity)
    counters={"options":0,"native_ticks":0,"episodes":0,"victories":0,"run_id":0,"next_environment_id":0}
    save(root,learner,replay,counters)
    latest=json.loads((root/"checkpoints/latest.json").read_text());old=json.loads((root/"checkpoints/initial.json").read_text())
    atomic_json(root/"checkpoints/initial.json",latest);atomic_json(root/"checkpoints/previous.json",latest)
    (root/"checkpoints/snapshots"/latest["checkpoint"]).with_suffix(".pin").write_text(f"warm start from {source}\n")
    old_snapshot=root/"checkpoints/snapshots"/old["checkpoint"];old_pin=old_snapshot.with_suffix(".pin")
    if old_pin.exists():old_pin.unlink()
    if old_snapshot.exists() and old_snapshot.name!=latest["checkpoint"]:old_snapshot.unlink()
    return {"source":str(source),"model_dir":str(root),"missing_keys":list(loaded.missing_keys),"unexpected_keys":list(loaded.unexpected_keys)}

def apply_config_overrides(config,items):
    values=asdict(config)
    for item in items:
        key,_,raw=item.partition("=")
        if key not in values:raise KeyError(f"unknown config field: {key}")
        current=values[key]
        if isinstance(current,bool):value=raw.strip().lower() in ("1","true","yes","on")
        elif isinstance(current,int):value=int(raw)
        elif isinstance(current,float):value=float(raw)
        elif isinstance(current,list):value=json.loads(raw)
        elif isinstance(current,dict):value=json.loads(raw)
        else:value=raw
        values[key]=value
    return AI007Config(**values).validate()

def epsilon(config,options):
    fraction=min(1.,options/max(1,config.epsilon_decay_options));return config.epsilon_start+fraction*(config.epsilon_end-config.epsilon_start)

def environment_epsilons(config,options,count):
    base=epsilon(config,options);low=max(1e-4,base**config.epsilon_max_exponent)
    return list(np.geomspace(base,low,count))

def instance_max_ticks(config,levels):
    """Per-instance tick budget: ``episode_ticks_by_level`` overrides, else global.

    Larger boards cannot finish inside a small fixed horizon; without a level-scaled
    budget a multi-level arm can never produce a victory event for the terminal
    bonus, and truncation-as-terminal erases the future value. Default (empty map)
    keeps every historic arm on the single global ``max_episode_ticks``.
    """
    return np.asarray([int(config.episode_ticks_by_level.get(int(level),config.max_episode_ticks)) for level in np.atleast_1d(levels)],dtype=np.uint64)

def rec_event_for(transition):
    """Executed-option event vector for rollout lane-memory (v6; same features as training)."""
    return rec_event_vector(int(transition.candidate.kind),transition.candidate.rotation_delta,transition.candidate.anchor,
                            transition.candidate.duration,int(transition.option_outcome),
                            transition.end_observation.progress()-transition.start_observation.progress(),
                            transition.elapsed_ticks_total)

def _extract_index(q,candidates,config,rng):
    mode=config.extraction
    if mode=="argmax":return int(torch.argmax(q))
    if mode in ("softmax","softmax_mix","acceptance"):
        temperature=float(config.extraction_temperature)
        if mode=="softmax_mix" and rng.random()<0.5:
            temperature=float(config.extraction_temperature_secondary)
        temperature=max(1e-3,temperature);probabilities=torch.softmax(q/temperature,0)
        if not torch.isfinite(probabilities).all() or float(probabilities.sum())<=0:return int(torch.argmax(q))
        return int(torch.multinomial(probabilities,1))
    groups={}
    for index,candidate in enumerate(candidates):groups.setdefault(candidate.kind,[]).append(index)
    kind=rng.choice(list(groups));indices=groups[kind];values=q[torch.tensor(indices,dtype=torch.long,device=q.device)]
    return int(indices[int(torch.argmax(values))])

def select(learner,states,histories,candidate_sets,epsilons,rng,greedy=False,rejected=None,rec=None):
    """Choose candidates. ``rejected`` optionally supplies per-state sets of already
    rejected candidate keys (observable outcomes only; never hidden validity).
    ``rec`` optionally supplies a (B,hidden) lane-memory tensor (v6 recurrent policy)."""
    config=learner.config;choices=[None]*len(states);explore=[]
    for i,candidates in enumerate(candidate_sets):
        if not candidates:continue
        blocked=rejected[i] if rejected is not None else None
        if not greedy and rng.random()<epsilons[i]:
            pool=[c for c in candidates if blocked is None or c.key() not in blocked] or list(candidates)
            families={kind:[c for c in pool if c.kind==kind] for kind in CandidateKind};families={k:v for k,v in families.items() if v}
            kinds=list(families);weights=[config.exploration_family_weights[k.name] for k in kinds];kind=rng.choices(kinds,weights=weights,k=1)[0];choices[i]=rng.choice(families[kind])
        else:explore.append(i)
    want_lookahead=getattr(config,"lookahead_mode","off")!="off" and getattr(learner.online,"progress_head",None) is not None
    if explore:
        was_training=learner.online.training;learner.online.eval()
        with torch.no_grad():
            encoded=learner.online.encode_states([states[i] for i in explore],[histories[i] for i in explore],rec=None if rec is None else rec[explore])
            for local,original in enumerate(explore):
                candidates=candidate_sets[original];blocked=rejected[original] if rejected is not None else None
                scored=[];acceptances=[];progresses=[] if want_lookahead else None
                for start in range(0,len(candidates),config.candidate_chunk_size):
                    chunk=candidates[start:start+config.candidate_chunk_size];sliced=learner.online.slice_encoded(encoded,local)
                    q,acceptance,_=learner.online.score_encoded(sliced,[states[original]],[chunk]);scored.append(q);acceptances.append(acceptance)
                    if want_lookahead:progresses.append(learner.online.progress_scores(sliced,[states[original]],[chunk]))
                q=torch.cat(scored);acceptance=torch.cat(acceptances)
                if want_lookahead:
                    # Stage 5a: expected-progress term fused before proposal ranking.
                    progress=torch.cat(progresses)
                    q=config.lookahead_progress_weight*progress if config.lookahead_mode=="progress" else q+config.lookahead_progress_weight*progress
                if learner.online.proposal and config.acceptance_proposal>0:
                    keep=propose_indices(acceptance,candidates,config.acceptance_proposal);masked=torch.full_like(q,float("-inf"));masked[keep]=q[keep];q=masked
                if config.acceptance_blend:q=q+config.acceptance_blend*torch.sigmoid(acceptance)
                if config.extraction=="acceptance":q=acceptance
                if blocked:
                    allowed=[index for index,candidate in enumerate(candidates) if candidate.key() not in blocked]
                    if allowed:
                        tensor=torch.tensor(allowed,dtype=torch.long,device=q.device);masked=torch.full_like(q,float("-inf"));masked[tensor]=q[tensor];q=masked
                choices[original]=candidates[_extract_index(q,candidates,config,rng)]
        learner.online.train(was_training)
    return choices

def run(root,data,device,instances,threads,additional_options,seed=1,checkpoint_interval_options=None):
    config,learner,replay,counters=restore(root,device)
    runtime=load_runtime(root,config)
    if checkpoint_interval_options is not None:
        if checkpoint_interval_options <= 0: raise ValueError("checkpoint interval must be positive")
        runtime["checkpoint_interval_options"]=checkpoint_interval_options;atomic_json(Path(root)/"runtime.json",runtime)
    counters["run_id"]=counters.get("run_id",0)+1
    # IDs are allocated monotonically, not from run_id * instance_count (which collides
    # when a resumed run changes its number of environments).
    observed_next=max((entry.environment_id for entry in replay.entries if entry is not None),default=-1)+1
    environment_base=max(counters.get("next_environment_id",0),observed_next);counters["next_environment_id"]=environment_base+instances
    initial_options=counters["options"];initial_updates=learner.updates;target_options=initial_options+additional_options;rng=random.Random(seed+counters["options"]);start=time.time();families=Counter();rejected=accepted=0;stop=False;timings=Counter();last_checkpoint={}
    interval=int(runtime["checkpoint_interval_options"]);next_checkpoint=((counters["options"]//interval)+1)*interval;telemetry_interval=max(1,int(config.telemetry_interval_options));next_telemetry=((counters["options"]//telemetry_interval)+1)*telemetry_interval
    previous_handler=signal.getsignal(signal.SIGINT)
    def request_stop(_signal,_frame):
        nonlocal stop;stop=True
    signal.signal(signal.SIGINT,request_stop)
    repeated=0;rejected_seen=[set() for _ in range(instances)];episode_primitives=[[] for _ in range(instances)];episode_decisions=[[] for _ in range(instances)];candidate_total=candidate_max=candidate_states=0;last_loss={}
    with CandidateOptionEnvironment(instances,threads,data_dir=data,gamma_per_tick=config.gamma_per_tick,history_length=config.history_length) as env:
        span=config.training_seed_end-config.training_seed_start+1;seeds=np.asarray([config.training_seed_start+(seed+i-config.training_seed_start)%span for i in range(instances)],np.uint32);levels=np.asarray([config.training_levels[i%len(config.training_levels)] for i in range(instances)],np.uint32);env.reset(seeds,levels,config.training_difficulty,instance_max_ticks(config,levels));lane_event_idx=[];lane_event_rows=[];learner.ensure_lanes(instances)
        while counters["options"]<target_options and not stop:
            tick=time.perf_counter();before=[env.history(i) for i in range(instances)];states=[__import__("origamo_ai.candidate_options",fromlist=["visible_state"]).visible_state(env.observation,i) for i in range(instances)];candidate_sets=env.candidates();timings["candidate_seconds"]+=time.perf_counter()-tick;candidate_total+=sum(map(len,candidate_sets));candidate_states+=len(candidate_sets);candidate_max=max(candidate_max,max(map(len,candidate_sets),default=0));eps=environment_epsilons(config,counters["options"],instances);tick=time.perf_counter();chosen=select(learner,states,before,candidate_sets,eps,rng,rejected=rejected_seen if config.rejection_mask else None,rec=learner.lane_rows());timings["inference_seconds"]+=time.perf_counter()-tick
            active=[i for i,c in enumerate(chosen) if c is not None]
            active=active[:max(0,target_options-counters["options"])]
            tick=time.perf_counter();transitions=env.execute([chosen[i] for i in active],np.asarray(active,np.uint32));timings["simulator_seconds"]+=time.perf_counter()-tick
            for i,transition in zip(active,transitions):
                entry=transition_entry(transition,before[i],env.history(i),environment_base+i,config);replay.add(entry);written=replay.journal.append(entry);counters["journal_bytes_written"]=counters.get("journal_bytes_written",0)+written;families[transition.candidate.kind.name]+=1;accepted+=transition.placement_accepted;rejected+=transition.placement_rejected;counters["options"]+=1;counters["native_ticks"]+=transition.elapsed_ticks_total;episode_primitives[i].extend(record.to_dict() for record in transition.primitive_actions);episode_decisions[i].append(decision_record(transition,before[i],entry.reward))
                if not (transition.terminated or transition.truncated):lane_event_idx.append(i);lane_event_rows.append(rec_event_for(transition))
                if transition.placement_rejected:
                    signature=transition.candidate.key();repeated+=int(signature in rejected_seen[i]);rejected_seen[i].add(signature)
                if transition.terminated or transition.truncated:
                    victory=int(transition.native_terminal_reason==1);counters["episodes"]+=1;counters["victories"]+=victory
                    if victory:
                        win_path=win_archive_path(root,transition,counters["options"]);atomic_json(win_path,{"level":transition.level,"difficulty":transition.difficulty,"seed":transition.seed,"completion_ticks":transition.end_observation.ticks,"primitives":episode_primitives[i],"win_schema":2,"decisions":episode_decisions[i]})
                    rejected_seen[i].clear();episode_primitives[i]=[];episode_decisions[i]=[];learner.reset_lane(i);seeds[i]=config.training_seed_start+(int(seeds[i])+instances-config.training_seed_start)%span;levels[i]=config.training_levels[(counters["episodes"]+i)%len(config.training_levels)];env.reset_selected(np.asarray([i],np.uint32),np.asarray([seeds[i]],np.uint32),np.asarray([levels[i]],np.uint32),config.training_difficulty,instance_max_ticks(config,levels[i]))
            if lane_event_idx:learner.advance_lanes(lane_event_idx,lane_event_rows);lane_event_idx.clear();lane_event_rows.clear()
            if replay.size>=max(config.batch_size,config.warmup_options):
                # Stage 0: ``updates_per_iteration`` decouples gradient steps from
                # rollout iterations (UTD). The historical cadence was exactly one
                # update per ``instances`` options (UTD = 1/instances).
                for _ in range(max(1,config.updates_per_iteration)):
                    try:
                        if config.architecture=="candidate_recurrent_v6":
                            # Recurrent path: contiguous chains, burn-in, TD(0) windows (see train_seq_batch).
                            tick=time.perf_counter();sequences=replay.sample_sequences(config.rec_sequences,config.rec_seq_len,config.rec_burn_in+2,rng);timings["replay_sample_seconds"]+=time.perf_counter()-tick
                            last_loss=learner.train_seq_batch(sequences);timings["learner_seconds"]+=last_loss["update_seconds"]
                            continue
                        tick=time.perf_counter();samples=replay.sample_mixture(config.batch_size,config.n_step,config.gamma_per_tick,config.truncate_as_terminal,rng,config.replay_positive_fraction,config.replay_placement_fraction,stratum_cap=config.replay_stratum_cap,weight_mode=config.replay_weight_mode) if config.architecture in ("candidate_double_dqn_v2","candidate_double_dqn_v3","candidate_double_dqn_v4","expert_iteration_v5") else replay.sample(config.batch_size,config.n_step,config.gamma_per_tick,config.truncate_as_terminal,rng);timings["replay_sample_seconds"]+=time.perf_counter()-tick
                        last_loss=learner.train_batch(samples,replay=replay);timings["learner_seconds"]+=last_loss["update_seconds"]
                    except ValueError:break
            if counters["options"]>=next_checkpoint:
                last_checkpoint=save(root,learner,replay,counters)
                while next_checkpoint<=counters["options"]:next_checkpoint+=interval
            if counters["options"]>=next_telemetry:
                wall=max(time.time()-start,1e-9);rows=replay.ordered();positive=sum(x.reward>0 for x in rows);negative=sum(x.reward<0 for x in rows);placements=sum(x.placement_label>=0 for x in rows);payload={"options":counters["options"],"native_ticks":counters["native_ticks"],"episodes":counters["episodes"],"victories":counters["victories"],"replay":replay.size,"replay_positive":positive,"replay_negative":negative,"replay_accepted":sum(x.placement_label==1 for x in rows),"replay_rejected":sum(x.placement_label==0 for x in rows),"updates":learner.updates,"epsilon":epsilon(config,counters["options"]),"options_per_second":(counters["options"]-initial_options)/wall,"updates_per_second":(learner.updates-initial_updates)/wall,"updates_per_option":(learner.updates-initial_updates)/max(1,counters["options"]-initial_options),"enumeration_cache_hit_fraction":learner.enumerator.hit_fraction(),"accepted":accepted,"rejected":rejected,"elapsed_seconds":wall,"ram_rss_bytes":process_rss_bytes(),"gpu_memory_allocated":torch.cuda.memory_allocated() if torch.cuda.is_available() else 0,"gpu_memory_reserved":torch.cuda.memory_reserved() if torch.cuda.is_available() else 0,"journal_bytes":replay.journal.path.stat().st_size,"journal_bytes_written":counters.get("journal_bytes_written",0),"seconds_to_next_checkpoint":max(0,next_checkpoint-counters["options"])/max((counters["options"]-initial_options)/wall,1e-9),**timings,**last_loss,**last_checkpoint};print(json.dumps(payload),flush=True);append_jsonl(Path(root)/"info/training_metrics.jsonl",payload)
                while next_telemetry<=counters["options"]:next_telemetry+=telemetry_interval
            if counters["options"]>=target_options:break
    signal.signal(signal.SIGINT,previous_handler);elapsed_wall=time.time()-start;counters["seconds"]=counters.get("seconds",0)+elapsed_wall;last_checkpoint=save(root,learner,replay,counters);return {**counters,"interrupted":stop,"updates":learner.updates,"replay_size":replay.size,"families":families,"accepted":accepted,"rejected":rejected,"repeated_rejected":repeated,"candidate_mean":candidate_total/max(1,candidate_states),"candidate_max":candidate_max,"options_per_second":(counters["options"]-initial_options)/max(elapsed_wall,1e-9),"updates_per_second":(learner.updates-initial_updates)/max(elapsed_wall,1e-9),"gpu_memory_allocated":torch.cuda.memory_allocated() if torch.cuda.is_available() else 0,**timings,**last_loss,**last_checkpoint}

def evaluate(root,data,device,episodes,threads):
    config,learner,_,counters=restore(root,device);results=[]
    with CandidateOptionEnvironment(1,threads,data_dir=data,gamma_per_tick=config.gamma_per_tick,history_length=config.history_length) as env:
        for episode in range(episodes):
            seed=config.evaluation_seed_start+episode%(config.evaluation_seed_end-config.evaluation_seed_start+1);level=config.evaluation_levels[episode%len(config.evaluation_levels)];env.reset(seed,level,config.evaluation_difficulty,instance_max_ticks(config,[level]));rejected=set();primitives=[];decisions=[];learner.ensure_lanes(1);learner.reset_lane(0)
            while int(env.observation.global_state[0,4])==0:
                states=[__import__("origamo_ai.candidate_options",fromlist=["visible_state"]).visible_state(env.observation,0)];candidate_sets=env.candidates();before=env.history(0);choice=select(learner,states,[before],candidate_sets,[0.],random,True,rejected=[rejected] if config.rejection_mask else None,rec=learner.lane_rows())[0]
                if choice is None:break
                transition=env.execute([choice])[0]
                primitives.extend(record.to_dict() for record in transition.primitive_actions)
                decisions.append(decision_record(transition,before,transition_entry(transition,before,env.history(0),0,config).reward))
                if not (transition.terminated or transition.truncated):learner.advance_lanes([0],[rec_event_for(transition)])
                if config.rejection_mask and transition.placement_rejected:rejected.add(choice.key())
            result=env.env.sim.results()[0]
            if bool(result["success"]):
                atomic_json(win_archive_path(root,transition,counters.get("options",0)),{"level":transition.level,"difficulty":transition.difficulty,"seed":transition.seed,"completion_ticks":transition.end_observation.ticks,"primitives":primitives,"win_schema":2,"decisions":decisions})
            results.append({"seed":int(result["seed"]),"victory":bool(result["success"]),"ticks":int(result["ticks_executed"]),"progress":float(env.env.progress(env.observation)[0])})
    return {"episodes":episodes,"victories":sum(x["victory"] for x in results),"average_progress":sum(x["progress"] for x in results)/max(1,episodes),"results":results}

def supervise(root,wins,device="cpu",updates=50,batch=16,seed=1,reference=None,kl_weight=0.0,temperature=1.0,decision_filter="all"):
    """Expert-iteration supervised updates on the agent's OWN archived wins.

    Consumes win-schema-v2 decision archives discovered from the given model
    directories or files, runs ``updates`` ``train_win_batch`` steps on random
    decision batches, and commits checkpoints. Never touches the simulator,
    never changes option counters, and accepts v5 or v6 (v6 reconstructs its lane
    memory from the archive's own prefix) - the only demonstration source allowed
    by the mission is the learner's own experience.
    """
    config,learner,replay,counters=restore(root,device)
    if config.architecture not in ("expert_iteration_v5","candidate_recurrent_v6"):raise ValueError("supervise requires an expert_iteration_v5 or candidate_recurrent_v6 model")
    ref_online=None
    if reference:
        ref_config,ref_learner,_,_=restore(reference,device,load_replay=False)
        if (ref_config.architecture!=config.architecture or ref_config.hidden_dim!=config.hidden_dim
                or ref_config.attention_layers!=config.attention_layers
                or ref_config.rejection_history_features!=config.rejection_history_features):
            raise ValueError("reference checkpoint is not architecture-compatible")
        ref_online=ref_learner.online.eval()
    from .expert_iteration import WinDataset,discover_win_archives
    paths=discover_win_archives(wins)
    dataset=WinDataset(paths,config,decision_filter=decision_filter)
    rng=random.Random(seed);first=None;last=None
    cadence=max(1,updates//4)
    for step in range(max(1,updates)):
        metrics=learner.train_win_batch(dataset.sample_batch(rng,min(batch,len(dataset))),
                                        reference=ref_online,kl_weight=kl_weight,
                                        temperature=temperature)
        if first is None:first=metrics
        last=metrics
        if (step+1)%cadence==0:save(root,learner,replay,counters)
    saved=save(root,learner,replay,counters)
    keys=("policy_loss","value_loss","kl_loss","chosen_logprob_mean","gradient_norm")
    return {"dataset":dataset.stats(),"updates_requested":max(1,updates),"learner_updates":learner.updates,
            "first":{key:first[key] for key in keys},"last":{key:last[key] for key in keys},
            "reference":str(reference) if reference else None,"kl_weight":kl_weight,"temperature":temperature,
            "decision_filter":decision_filter,**saved}

def goal_fit(root,wins,device="cpu",updates=100,batch=32,seed=1):
    """Fit the zero-init goal head on group preferences from our own wins."""
    config,learner,replay,counters=restore(root,device)
    from .expert_iteration import discover_win_archives,goal_examples
    examples=goal_examples(discover_win_archives(wins),seed=seed)
    features=torch.tensor([row[0] for row in examples],dtype=torch.float32,device=device)
    labels=torch.tensor([row[1] for row in examples],dtype=torch.float32,device=device)
    for name,parameter in learner.online.named_parameters():
        parameter.requires_grad_(name.startswith("goal_bias"))
    learner.optimizer=torch.optim.Adam(
        [p for p in learner.online.parameters() if p.requires_grad],lr=1e-3)
    rng=random.Random(seed);first=last=None;cadence=max(1,updates//4)
    for step in range(max(1,updates)):
        indexes=torch.tensor([rng.randrange(len(examples)) for _ in range(min(batch,len(examples)))],
                             dtype=torch.long,device=device)
        metrics=learner.train_goal_batch(features[indexes],labels[indexes])
        if first is None:first=metrics
        last=metrics
        if (step+1)%cadence==0:save(root,learner,replay,counters)
    for parameter in learner.online.parameters():parameter.requires_grad_(True)
    learner.optimizer=torch.optim.Adam(learner.online.parameters(),lr=config.learning_rate)
    saved=save(root,learner,replay,counters)
    return {"examples":len(examples),"positives":int(labels.sum()),
            "updates_requested":max(1,updates),"learner_updates":learner.updates,
            "first":first,"last":last,**saved}

def acceptance_fit(root,device="cpu",updates=100,batch=32,seed=1,positive_weight=10.0):
    """Fine-tune only the acceptance head on own executed placement attempts."""
    config,learner,replay,counters=restore(root,device)
    entries=[entry for entry in replay.entries if entry is not None and entry.placement_label>=0]
    if not entries:raise ValueError("acceptance-fit requires replay placement attempts")
    for name,parameter in learner.online.named_parameters():
        parameter.requires_grad_(name.startswith("acceptance_head"))
    learner.optimizer=torch.optim.Adam(
        [p for p in learner.online.parameters() if p.requires_grad],lr=1e-3)
    rng=random.Random(seed);first=last=None;cadence=max(1,updates//4)
    for step in range(max(1,updates)):
        sample=[entries[rng.randrange(len(entries))] for _ in range(min(batch,len(entries)))]
        metrics=learner.train_acceptance_batch(sample,positive_weight)
        if first is None:first=metrics
        last=metrics
        if (step+1)%cadence==0:save(root,learner,replay,counters)
    for parameter in learner.online.parameters():parameter.requires_grad_(True)
    learner.optimizer=torch.optim.Adam(learner.online.parameters(),lr=config.learning_rate)
    saved=save(root,learner,replay,counters)
    return {"placements":len(entries),"positives":sum(entry.placement_label==1 for entry in entries),
            "updates_requested":max(1,updates),"learner_updates":learner.updates,
            "first":first,"last":last,**saved}

def group_fit(root,device="cpu",updates=100,batch=32,seed=1):
    """Fit the group-bias head to observed group-progress changes in own replay."""
    config,learner,replay,counters=restore(root,device)
    entries=[entry for entry in replay.entries if entry is not None]
    if not entries:raise ValueError("group-fit requires replay transitions")
    rng=random.Random(seed);first=last=None;cadence=max(1,updates//4)
    for step in range(max(1,updates)):
        sample=[entries[rng.randrange(len(entries))] for _ in range(min(batch,len(entries)))]
        metrics=learner.train_group_batch(sample)
        if first is None:first=metrics
        last=metrics
        if (step+1)%cadence==0:save(root,learner,replay,counters)
    saved=save(root,learner,replay,counters)
    return {"entries":len(entries),"updates_requested":max(1,updates),
            "learner_updates":learner.updates,"first":first,"last":last,**saved}

def verify_wins(root,data,threads=1):
    reports=[]
    for path in sorted((Path(root)/"wins").glob("*.json")):
        saved=json.loads(path.read_text());actions=saved["primitives"]
        with SimulatorBatch(1,threads,data_dir=data) as sim:
            sim.reset(saved["level"],saved["seed"],saved.get("difficulty",0),0)
            for expected in actions:
                row=np.zeros(1,dtype=SEMANTIC_ACTION_DTYPE);row["kind"]=expected["kind"];row["object_id"]=max(0,expected["object_id"]);row["parameter"]=expected["parameter"]
                result=sim.semantic_step(row)[0]
                if int(result["outcome"])!=expected["outcome"]:raise AssertionError(f"outcome mismatch in {path.name}")
            final=sim.results()[0];ok=bool(final["success"]) and int(final["completion_ticks"])==saved["completion_ticks"]
            reports.append({"file":path.name,"verified":ok,"completion_ticks":int(final["completion_ticks"])})
    return {"archives":len(reports),"verified":sum(x["verified"] for x in reports),"results":reports}

def parser():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="command",required=True)
    i=sub.add_parser("init");i.add_argument("--model-dir",required=True);i.add_argument("--architecture",choices=("candidate_double_dqn_v1","candidate_double_dqn_v2","candidate_double_dqn_v3","candidate_double_dqn_v4","expert_iteration_v5","candidate_recurrent_v6"),default="candidate_double_dqn_v2");i.add_argument("--hidden-dim",type=int,default=128);i.add_argument("--attention-layers",type=int,default=2);i.add_argument("--n-step",type=int,default=3);i.add_argument("--reward-mode",choices=("existing","terminal_potential"),default=None);i.add_argument("--time-cost-per-tick",type=float,default=-1e-4);i.add_argument("--replay-positive-fraction",type=float,default=.25);i.add_argument("--replay-placement-fraction",type=float,default=.25);i.add_argument("--training-levels",default="104");i.add_argument("--evaluation-levels",default="104");i.add_argument("--training-difficulty",type=int,default=0);i.add_argument("--evaluation-difficulty",type=int,default=0);i.add_argument("--training-seeds",default="1:3999999999");i.add_argument("--evaluation-seeds",default="4000000000:4000000095");i.add_argument("--max-episode-ticks",type=int,default=5000);i.add_argument("--checkpoint-interval-options",type=int,default=1000);i.add_argument("--epsilon-decay-options",type=int,default=None);i.add_argument("--acceptance-proposal",type=int,default=None);i.add_argument("--acceptance-blend",type=float,default=0.);i.add_argument("--rejection-mask",action="store_true");i.add_argument("--rejection-history-features",action="store_true");i.add_argument("--extraction",choices=("argmax","softmax","family_balanced"),default="argmax");i.add_argument("--extraction-temperature",type=float,default=1.);i.add_argument("--updates-per-iteration",type=int,default=1);i.add_argument("--replay-weight-mode",choices=("exact","unweighted"),default="exact");i.add_argument("--replay-stratum-cap",action="store_true");i.add_argument("--bootstrap-enumeration-cache",type=int,default=65536);i.add_argument("--episode-ticks-by-level",default="",help="comma-separated LEVEL=TICKS overrides of --max-episode-ticks");i.add_argument("--warmup-options",type=int,default=1000);i.add_argument("--supervised-policy-weight",type=float,default=1.);i.add_argument("--supervised-value-weight",type=float,default=1.);i.add_argument("--replay-win-retention",type=int,default=16);i.add_argument("--expected-progress-head",action="store_true");i.add_argument("--progress-loss-weight",type=float,default=1.);i.add_argument("--lookahead-mode",choices=("off","combined","progress"),default="off");i.add_argument("--lookahead-progress-weight",type=float,default=10.);i.add_argument("--rec-seq-len",type=int,default=8);i.add_argument("--rec-burn-in",type=int,default=3);i.add_argument("--rec-sequences",type=int,default=8);i.add_argument("--recurrent-hidden",type=int,default=0)
    w=sub.add_parser("warm-start");w.add_argument("--model-dir",required=True);w.add_argument("--from",dest="source",required=True);w.add_argument("--device",default="cpu");w.add_argument("--set",dest="overrides",action="append",default=[],metavar="KEY=VALUE")
    r=sub.add_parser("run");r.add_argument("--model-dir",required=True);r.add_argument("--data",required=True);r.add_argument("--device",default="cpu");r.add_argument("--instances",type=int,default=8);r.add_argument("--threads",type=int,default=0);r.add_argument("--additional-options",type=int,required=True);r.add_argument("--seed",type=int,default=1);r.add_argument("--checkpoint-interval-options",type=int)
    g=sub.add_parser("stage");g.add_argument("--model-dir",required=True);g.add_argument("--data",required=True);g.add_argument("--device",default="cpu");g.add_argument("--instances",type=int,default=4);g.add_argument("--threads",type=int,default=2);g.add_argument("--additional-options",type=int,required=True);g.add_argument("--evaluation-interval",type=int,default=5000);g.add_argument("--evaluation-episodes",type=int,default=20);g.add_argument("--seed",type=int,default=1)
    e=sub.add_parser("eval");e.add_argument("--model-dir",required=True);e.add_argument("--data",required=True);e.add_argument("--device",default="cpu");e.add_argument("--episodes",type=int,default=8);e.add_argument("--threads",type=int,default=0)
    v=sub.add_parser("verify-wins");v.add_argument("--model-dir",required=True);v.add_argument("--data",required=True);v.add_argument("--threads",type=int,default=1)
    f=sub.add_parser("group-fit");f.add_argument("--model-dir",required=True);f.add_argument("--device",default="cpu");f.add_argument("--updates",type=int,default=100);f.add_argument("--batch",type=int,default=32);f.add_argument("--seed",type=int,default=1)
    f=sub.add_parser("acceptance-fit");f.add_argument("--model-dir",required=True);f.add_argument("--device",default="cpu");f.add_argument("--updates",type=int,default=100);f.add_argument("--batch",type=int,default=32);f.add_argument("--seed",type=int,default=1);f.add_argument("--positive-weight",type=float,default=10.0)
    f=sub.add_parser("goal-fit");f.add_argument("--model-dir",required=True);f.add_argument("--wins",required=True,nargs="+");f.add_argument("--device",default="cpu");f.add_argument("--updates",type=int,default=100);f.add_argument("--batch",type=int,default=32);f.add_argument("--seed",type=int,default=1)
    u=sub.add_parser("supervise");u.add_argument("--model-dir",required=True);u.add_argument("--wins",required=True,nargs="+",help="model directories or win-archive JSON files (schema-v2 decision logs)");u.add_argument("--device",default="cpu");u.add_argument("--updates",type=int,default=50);u.add_argument("--batch",type=int,default=16);u.add_argument("--seed",type=int,default=1);u.add_argument("--reference",default=None,help="frozen base checkpoint for a KL anchor");u.add_argument("--kl-weight",type=float,default=0.0);u.add_argument("--temperature",type=float,default=1.0);u.add_argument("--decision-filter",choices=("all","placement"),default="all")
    s=sub.add_parser("status");s.add_argument("--model-dir",required=True)
    for command in ("diagnose","compare"):
        d=sub.add_parser(command);d.add_argument("--model-dir",required=True);d.add_argument("--data",required=True);d.add_argument("--device",default="cpu");d.add_argument("--episodes",type=int,default=8);d.add_argument("--threads",type=int,default=0);d.add_argument("--output");d.add_argument("--trace")
    a=sub.add_parser("selection-ablation");a.add_argument("--model-dir",required=True);a.add_argument("--data",required=True);a.add_argument("--device",default="cpu");a.add_argument("--episodes",type=int,default=8);a.add_argument("--threads",type=int,default=0);a.add_argument("--rules",default="global,family_max,family_mean,family_logmeanexp,family_uniform");a.add_argument("--selection-temperature",type=float,default=1.0);a.add_argument("--output")
    c=sub.add_parser("storage-report");c.add_argument("--model-dir",required=True)
    c=sub.add_parser("verify-storage");c.add_argument("--model-dir",required=True)
    c=sub.add_parser("metrics");c.add_argument("--model-dir",required=True);c.add_argument("--last",type=int,default=10)
    c=sub.add_parser("cleanup-storage");c.add_argument("--model-dir",required=True);c.add_argument("--apply",action="store_true")
    c=sub.add_parser("migrate-storage");c.add_argument("--model-dir",required=True);c.add_argument("--apply",action="store_true")
    return p

def main(argv=None):
    args=parser().parse_args(argv)
    if args.command=="init":
        train_seeds=list(map(int,args.training_seeds.split(":")));eval_seeds=list(map(int,args.evaluation_seeds.split(":")))
        is_v3=args.architecture in ("candidate_double_dqn_v3","candidate_double_dqn_v4","expert_iteration_v5","candidate_recurrent_v6")
        reward_mode=args.reward_mode or ("terminal_potential" if is_v3 else "existing")
        epsilon_decay_options=args.epsilon_decay_options if args.epsilon_decay_options is not None else (25000 if is_v3 else 100000)
        acceptance_proposal=args.acceptance_proposal if args.acceptance_proposal is not None else 0
        config=AI007Config(architecture=args.architecture,hidden_dim=args.hidden_dim,attention_layers=args.attention_layers,n_step=args.n_step,reward_mode=reward_mode,time_cost_per_tick=args.time_cost_per_tick,replay_positive_fraction=args.replay_positive_fraction,replay_placement_fraction=args.replay_placement_fraction,training_levels=list(map(int,args.training_levels.split(","))),evaluation_levels=list(map(int,args.evaluation_levels.split(","))),training_difficulty=args.training_difficulty,evaluation_difficulty=args.evaluation_difficulty,training_seed_start=train_seeds[0],training_seed_end=train_seeds[1],evaluation_seed_start=eval_seeds[0],evaluation_seed_end=eval_seeds[1],max_episode_ticks=args.max_episode_ticks,checkpoint_interval_options=args.checkpoint_interval_options,epsilon_decay_options=epsilon_decay_options,acceptance_proposal=acceptance_proposal,acceptance_blend=args.acceptance_blend,rejection_mask=args.rejection_mask,rejection_history_features=args.rejection_history_features,extraction=args.extraction,extraction_temperature=args.extraction_temperature,updates_per_iteration=args.updates_per_iteration,replay_weight_mode=args.replay_weight_mode,replay_stratum_cap=args.replay_stratum_cap,bootstrap_enumeration_cache=args.bootstrap_enumeration_cache,episode_ticks_by_level=parse_episode_ticks(args.episode_ticks_by_level),supervised_policy_weight=args.supervised_policy_weight,supervised_value_weight=args.supervised_value_weight,replay_win_retention=args.replay_win_retention,warmup_options=args.warmup_options,expected_progress_head=args.expected_progress_head,progress_loss_weight=args.progress_loss_weight,lookahead_mode=args.lookahead_mode,lookahead_progress_weight=args.lookahead_progress_weight,rec_seq_len=args.rec_seq_len,rec_burn_in=args.rec_burn_in,rec_sequences=args.rec_sequences,recurrent_hidden=args.recurrent_hidden)
        print(f"Initialized with {initialize(args.model_dir,config):,} online parameters")
    elif args.command=="warm-start":
        config=apply_config_overrides(load_config(args.source),args.overrides)
        print(json.dumps(warm_start(args.model_dir,args.source,config,args.device),indent=2))
    elif args.command=="run":print(json.dumps(run(args.model_dir,args.data,args.device,args.instances,args.threads,args.additional_options,args.seed,args.checkpoint_interval_options),indent=2,default=dict))
    elif args.command=="stage":
        from .ai007_diagnostics import compare
        if args.evaluation_interval<=0:raise ValueError("evaluation interval must be positive")
        remaining=args.additional_options;reports=[]
        while remaining:
            amount=min(remaining,args.evaluation_interval);training=run(args.model_dir,args.data,args.device,args.instances,args.threads,amount,args.seed);remaining-=amount;options=training["options"];diagnostic=compare(args.model_dir,args.data,args.device,args.evaluation_episodes,args.threads);path=Path(args.model_dir)/"info"/f"gate-{options}.json";atomic_json(path,diagnostic);reports.append({"options":options,"training":training,"diagnostic":str(path)})
        print(json.dumps(reports,indent=2,default=dict))
    elif args.command=="eval":print(json.dumps(evaluate(args.model_dir,args.data,args.device,args.episodes,args.threads),indent=2))
    elif args.command=="verify-wins":print(json.dumps(verify_wins(args.model_dir,args.data,args.threads),indent=2))
    elif args.command=="group-fit":print(json.dumps(group_fit(args.model_dir,args.device,args.updates,args.batch,args.seed),indent=2,default=dict))
    elif args.command=="acceptance-fit":print(json.dumps(acceptance_fit(args.model_dir,args.device,args.updates,args.batch,args.seed,args.positive_weight),indent=2,default=dict))
    elif args.command=="goal-fit":print(json.dumps(goal_fit(args.model_dir,args.wins,args.device,args.updates,args.batch,args.seed),indent=2,default=dict))
    elif args.command=="supervise":print(json.dumps(supervise(args.model_dir,args.wins,args.device,args.updates,args.batch,args.seed,args.reference,args.kl_weight,args.temperature,args.decision_filter),indent=2,default=dict))
    elif args.command in ("diagnose","compare"):
        from .ai007_diagnostics import evaluate_diagnostics,compare
        report=compare(args.model_dir,args.data,args.device,args.episodes,args.threads,args.trace) if args.command=="compare" else evaluate_diagnostics(args.model_dir,args.data,args.device,args.episodes,args.threads,"trained",args.trace)
        rendered=json.dumps(report,indent=2)
        if args.output:Path(args.output).write_text(rendered+"\n")
        print(rendered)
    elif args.command=="selection-ablation":
        from .ai007_diagnostics import compare_selection_rules
        report=compare_selection_rules(args.model_dir,args.data,args.device,args.episodes,args.threads,args.selection_temperature,tuple(args.rules.split(",")))
        if args.output:Path(args.output).write_text(json.dumps(report,indent=2,default=dict)+"\n")
        print(json.dumps({"rules":report["rules"],"selection_temperature":report["selection_temperature"],"summary":report["summary"]},indent=2,default=dict))
    elif args.command in ("storage-report","verify-storage","cleanup-storage","migrate-storage"):
        from .ai007_diagnostics import storage_report,verify_storage,cleanup_preview,migrate_storage
        report=storage_report(args.model_dir) if args.command=="storage-report" else verify_storage(args.model_dir) if args.command=="verify-storage" else migrate_storage(args.model_dir,args.apply) if args.command=="migrate-storage" else cleanup_preview(args.model_dir,args.apply);print(json.dumps(report,indent=2))
    elif args.command=="metrics":
        path=Path(args.model_dir)/"info/training_metrics.jsonl";lines=path.read_text().splitlines()[-args.last:] if path.exists() else [];print("\n".join(lines))
    else:print((Path(args.model_dir)/"info/status.json").read_text())
if __name__=="__main__":main()
