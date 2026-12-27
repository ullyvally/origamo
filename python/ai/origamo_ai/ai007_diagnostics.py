"""Offline AI007 learning and storage diagnostics (never placement oracles)."""
from __future__ import annotations
from collections import Counter, defaultdict
import json, math, os, random, statistics
from pathlib import Path
import numpy as np
import torch
from .ai007 import DoubleDQN, ReplayBuffer, ReplayJournal, propose_indices
from .ai007_train import load_config, restore, select
from .candidate_options import CandidateKind, CandidateOptionEnvironment, visible_state, option_reward

def _summary(values):
    values=[float(x) for x in values]
    return {"count":len(values),"mean":statistics.fmean(values) if values else None,
            "minimum":min(values) if values else None,"maximum":max(values) if values else None}

def _mean_ci(values):
    values=[float(x) for x in values];n=len(values)
    if not n:return {"count":0,"mean":None,"ci95":None}
    mean=statistics.fmean(values);margin=1.96*statistics.stdev(values)/(n**.5) if n>1 else None
    return {"count":n,"mean":mean,"ci95":[mean-margin,mean+margin] if margin is not None else None}

def _family_groups(candidates):
    """Map each candidate family to the candidate indices that belong to it."""
    groups={}
    for index,candidate in enumerate(candidates):
        groups.setdefault(candidate.kind,[]).append(index)
    return groups

def family_aggregate(q,candidates,aggregation="logmeanexp",temperature=1.0):
    """Per-family aggregate score for one candidate set.

    ``max`` keeps the current global-argmax behaviour within a family and is
    therefore still size-biased. ``mean`` and ``logmeanexp`` are size-neutral:
    they do not grow merely because a family contributes more candidates, which
    is exactly the quantity global argmax ignores.
    """
    groups=_family_groups(candidates);result=[]
    for kind,indices in groups.items():
        values=q[torch.tensor(indices,dtype=torch.long,device=q.device)]
        if aggregation=="max":score=values.max()
        elif aggregation=="mean":score=values.mean()
        elif aggregation=="logmeanexp":
            scale=max(1e-6,float(temperature))
            score=scale*(torch.logsumexp(values/scale,0)-math.log(len(indices)))
        else:raise ValueError("unknown family aggregation")
        best_local=int(torch.argmax(values));result.append((kind,indices[best_local],float(score)))
    return result

def choose_with_rule(q,candidates,rule="global",temperature=1.0,rng=None):
    """Choose a candidate index under an explicit selection rule.

    This is a read-only diagnostic helper: it never trains, saves, or queries
    hidden placement validity. ``global`` reproduces the shipped behaviour so a
    report can compare selection rules on an unchanged checkpoint.
    """
    if rule=="global":return int(torch.argmax(q))
    groups=_family_groups(candidates)
    if rule=="family_uniform":
        rng=rng or random;kind=rng.choice(list(groups));indices=groups[kind]
        values=q[torch.tensor(indices,dtype=torch.long,device=q.device)]
        return int(indices[int(torch.argmax(values))])
    aggregation={"family_max":"max","family_mean":"mean","family_logmeanexp":"logmeanexp"}.get(rule)
    if aggregation is None:raise ValueError("unknown selection rule")
    return int(max(family_aggregate(q,candidates,aggregation,temperature),key=lambda row:row[2])[1])

def effective_placement_key(state,candidate):
    if candidate.kind not in (CandidateKind.TRY,CandidateKind.TRY_SELECTED):return None
    if state.selected_active:orientation=state.selected_orientation;piece_type=state.selected_type
    else:
        row=next((row for row in state.conveyor if row[0]==candidate.piece_id),None)
        if row is None:return None
        piece_type,orientation=row[1],row[2]
    return (piece_type,(orientation+candidate.rotation_delta)%4,candidate.target_id,candidate.anchor)

def replay_diagnostics(root):
    """Stream journal statistics without materialising the replay buffer."""
    root=Path(root);config=load_config(root);manifest=json.loads((root/"checkpoints/latest.json").read_text())
    if "replay" in manifest:rows=ReplayBuffer.load(root/"checkpoints/snapshots"/manifest["replay"]).ordered()
    else:
        journal=ReplayJournal(root/manifest["replay_log"],config.replay_capacity,create=False);boundary=manifest.get("journal_end") or journal.boundary_for_generation(manifest["replay_generation"]);rows=journal.iter_entries(manifest["replay_generation"],boundary)
    rewards=Counter();placements=Counter();count=useful=0;quarter=[]
    for row in rows:
        count+=1;rewards["positive" if row.reward>0 else "negative" if row.reward<0 else "zero"]+=1
        useful+=row.reward>0 or row.placement_label==1
        if row.placement_label>=0:placements["accepted" if row.placement_label else "rejected"]+=1
        quarter.append(row)
    def segment(values):
        return {"count":len(values),"mean_reward":statistics.fmean(x.reward for x in values) if values else None,"accepted_fraction":sum(x.placement_label==1 for x in values)/max(1,sum(x.placement_label>=0 for x in values)) if any(x.placement_label>=0 for x in values) else None}
    width=max(1,len(quarter)//4)
    return {"transitions":count,"reward_distribution":dict(rewards),"useful_fraction":useful/count if count else None,"placements":dict(placements),"early":segment(quarter[:width]),"late":segment(quarter[-width:])}

def _load_policy(root,device,fresh=False):
    config=load_config(root)
    if fresh:
        initial=Path(root)/"checkpoints/initial.json"
        if initial.exists():
            learner=DoubleDQN(config,device)
            manifest=json.loads(initial.read_text());payload=torch.load(Path(root)/"checkpoints/snapshots"/manifest["checkpoint"],map_location=device,weights_only=False);learner.online.load_state_dict(payload["online"]);learner.target.load_state_dict(payload["target"]);learner.baseline_source="preserved_initial_checkpoint"
        else:
            torch.manual_seed(0);learner=DoubleDQN(config,device);learner.baseline_source="deterministic_fresh_proxy_initial_checkpoint_unavailable"
        return config,learner
    config,learner,_,_=restore(root,device,load_replay=False);return config,learner

def evaluate_diagnostics(root,data,device="cpu",episodes=8,threads=0,policy="trained",trace_path=None,selection_rule="global",selection_temperature=1.0):
    """Compare behavior using executed transitions only; no candidate is probed."""
    config,learner=_load_policy(root,device,policy=="fresh")
    rng=random.Random(0);episode_reports=[];all_q=defaultdict(list);q_by_rotation=defaultdict(list);q_by_anchor=defaultdict(list);accepted_q=[];rejected_q=[];labels=[];probabilities=[];q_returns=[];trace=[];history_deltas=[];history_rank_changes=0;history_comparisons=0
    with CandidateOptionEnvironment(1,threads,data_dir=data,gamma_per_tick=config.gamma_per_tick,history_length=config.history_length) as env:
        for episode in range(episodes):
            seed=config.evaluation_seed_start+episode%(config.evaluation_seed_end-config.evaluation_seed_start+1);level=config.evaluation_levels[episode%len(config.evaluation_levels)]
            env.reset(seed,level,config.evaluation_difficulty,config.max_episode_ticks);families=Counter();primitives=Counter();accepted=rejected=repeated=0;seen=set();maximum=0.;maximum_groups=0;zero_run=max_zero=0;steps=[];last_candidate=last_effective=None;candidate_run=effective_run=max_candidate_run=max_effective_run=0;effective_counts=Counter()
            while True:
                state=visible_state(env.observation,0)
                if state.status!=0:break
                candidates=env.candidates()[0]
                if not candidates:break
                if policy=="family-random":choice=select(learner,[state],[env.history(0)],[candidates],[1.],rng)[0];chosen_q=None;chosen_logit=None
                else:
                    learner.online.eval();is_v3=config.architecture in ("candidate_double_dqn_v3","candidate_double_dqn_v4")
                    with torch.no_grad():
                        q,logits,_=learner.online([state],[env.history(0)],[candidates]);empty_q,_,_=learner.online([state],[()],[candidates])
                    history_deltas.extend((q-empty_q).abs().tolist());history_rank_changes+=int(torch.argmax(q)!=torch.argmax(empty_q));history_comparisons+=1
                    for candidate,value in zip(candidates,q.tolist()):
                        all_q[candidate.kind.name].append(value)
                        if candidate.kind in (CandidateKind.TRY,CandidateKind.TRY_SELECTED):q_by_rotation[str(candidate.rotation_delta)].append(value);q_by_anchor[str(candidate.anchor)].append(value)
                    ranking=q;effective_rule=selection_rule
                    if selection_rule=="acceptance":
                        # Diagnostic-only: rank placement candidates by the learned
                        # executed-outcome acceptance head instead of Q. Tests
                        # whether the learned machinery already contains a usable
                        # placement policy. Non-placement families have no
                        # acceptance label and are therefore excluded.
                        placement=[index for index,candidate in enumerate(candidates) if candidate.kind in (CandidateKind.TRY,CandidateKind.TRY_SELECTED)]
                        if placement:
                            ranking=torch.full_like(logits,float("-inf"));ranking[torch.tensor(placement,dtype=torch.long,device=logits.device)]=logits[torch.tensor(placement,dtype=torch.long,device=logits.device)]
                        else:ranking=logits
                        effective_rule="global"
                    elif is_v3 and config.acceptance_proposal>0 and selection_rule=="global":
                        keep=propose_indices(logits,candidates,config.acceptance_proposal);masked=torch.full_like(q,float("-inf"));masked[keep]=q[keep];ranking=masked
                    index=choose_with_rule(ranking,candidates,effective_rule,selection_temperature,rng);choice=candidates[index];chosen_q=float(q[index]);chosen_logit=float(logits[index])
                effective=effective_placement_key(state,choice);candidate_run=candidate_run+1 if choice.key()==last_candidate else 1;effective_run=effective_run+1 if effective is not None and effective==last_effective else 1;max_candidate_run=max(max_candidate_run,candidate_run);max_effective_run=max(max_effective_run,effective_run if effective is not None else 0);last_candidate=choice.key();last_effective=effective
                if effective is not None:effective_counts[effective]+=1
                transition=env.execute([choice])[0];families[choice.kind.name]+=1;training_reward=option_reward(transition,config.reward_mode,config.gamma_per_tick,config.victory_bonus,config.potential_coefficient,config.truncate_as_terminal,config.time_cost_per_tick if config.architecture in ("candidate_double_dqn_v2","candidate_double_dqn_v3","candidate_double_dqn_v4") else 0.,config.wait_penalty)
                for primitive in transition.primitive_actions:primitives[str(primitive.kind)]+=1
                accepted+=transition.placement_accepted;rejected+=transition.placement_rejected
                if transition.placement_rejected: repeated+=choice.key() in seen;seen.add(choice.key())
                delta=transition.progress_after-transition.progress_before;zero_run=zero_run+1 if delta==0 else 0;max_zero=max(max_zero,zero_run);maximum=max(maximum,transition.progress_after)
                groups=defaultdict(list)
                for target in transition.end_observation.targets:groups[target[5]].append(target[4]==target[3]+1)
                maximum_groups=max(maximum_groups,sum(all(values) for values in groups.values()))
                steps.append((chosen_q,training_reward,transition.elapsed_ticks_total,transition.terminated,chosen_logit,transition.placement_accepted,transition.placement_rejected))
                if episode==0:trace.append({"tick":state.ticks,"candidate":choice.to_dict(),"outcome":transition.option_outcome.name,"training_reward":training_reward,"progress":transition.progress_after,"semantic_actions":[x.to_dict() for x in transition.primitive_actions]})
                if transition.terminated or transition.truncated:break
            future=0.
            for q,reward,duration,terminal,logit,is_accept,is_reject in reversed(steps):
                future=reward+(config.gamma_per_tick**duration)*future
                if q is not None:q_returns.append((q,future))
                if logit is not None and (is_accept or is_reject):
                    p=1/(1+math.exp(-max(-30,min(30,logit))));labels.append(int(is_accept));probabilities.append(p);(accepted_q if is_accept else rejected_q).append(q)
            final_state=visible_state(env.observation,0);result=env.env.sim.results()[0];episode_reports.append({"level":level,"seed":seed,"victory":bool(result["success"]),"terminal_reason":int(result["terminal_reason"]),"survival_ticks":int(result["ticks_executed"]),"final_completion":final_state.progress(),"maximum_completion":maximum,"maximum_completed_groups_observable":maximum_groups,"accepted":accepted,"rejected":rejected,"repeated_rejected":repeated,"max_consecutive_identical_candidates":max_candidate_run,"max_consecutive_identical_effective_placements":max_effective_run,"most_repeated_effective_placement":max(effective_counts.values(),default=0),"families":dict(families),"primitive_kinds":dict(primitives),"longest_zero_progress_run":max_zero})
    tp=sum(y and p>=.5 for y,p in zip(labels,probabilities));tn=sum(not y and p<.5 for y,p in zip(labels,probabilities));pos=sum(labels);neg=len(labels)-pos
    calibration=[]
    for lower in np.linspace(0,1,10,endpoint=False):
        pairs=[(p,y) for p,y in zip(probabilities,labels) if lower<=p<lower+.1 or lower==.9 and p==1]
        if pairs:calibration.append({"lower":float(lower),"count":len(pairs),"mean_prediction":statistics.fmean(p for p,_ in pairs),"observed_rate":statistics.fmean(y for _,y in pairs)})
    corr=float(np.corrcoef(np.asarray(q_returns).T)[0,1]) if len(q_returns)>1 and np.std(q_returns,axis=0).all() else None
    predicted_positive=sum(p>=.5 for p in probabilities)
    report={"schema_version":3,"policy":policy,"selection_rule":selection_rule,"selection_temperature":selection_temperature,"baseline_source":getattr(learner,"baseline_source",None),"episodes":episode_reports,"victories":sum(x["victory"] for x in episode_reports),"completion_summary":_mean_ci(x["final_completion"] for x in episode_reports),"maximum_completion_summary":_mean_ci(x["maximum_completion"] for x in episode_reports),"acceptance_rate_summary":_mean_ci(x["accepted"]/max(1,x["accepted"]+x["rejected"]) for x in episode_reports),"q_by_family":{k:_summary(v) for k,v in all_q.items()},"q_by_rotation_delta":{k:_summary(v) for k,v in q_by_rotation.items()},"q_by_anchor":{k:_summary(v) for k,v in q_by_anchor.items()},"embedding_norms":{"candidate_kind":learner.online.kind_embedding.weight.detach().norm(dim=1).cpu().tolist(),"rotation":learner.online.rotation_embedding.weight.detach().norm(dim=1).cpu().tolist(),"anchor":learner.online.anchor_embedding.weight.detach().norm(dim=1).cpu().tolist()},"q_accepted":_summary(accepted_q),"q_rejected":_summary(rejected_q),"q_realized_return_correlation":corr,"q_return_sample_count":len(q_returns),
            "history_sensitivity":{"comparisons":history_comparisons,"ranking_change_fraction":history_rank_changes/history_comparisons if history_comparisons else None,"mean_absolute_q_change":statistics.fmean(history_deltas) if history_deltas else None},"acceptance_predictor":{"executed_attempts":len(labels),"positives":pos,"negatives":neg,"precision":tp/predicted_positive if predicted_positive else None,"recall":tp/pos if pos else None,"balanced_accuracy":.5*(tp/pos+tn/neg) if pos and neg else None,"brier":statistics.fmean((p-y)**2 for p,y in zip(probabilities,labels)) if labels else None,"calibration":calibration},"replay":replay_diagnostics(root)}
    if trace_path:Path(trace_path).write_text(json.dumps(trace,indent=2)+"\n")
    return report

def compare(root,data,device="cpu",episodes=8,threads=0,trace_path=None):
    return {name:evaluate_diagnostics(root,data,device,episodes,threads,name,trace_path if name=="trained" else None) for name in ("trained","fresh","family-random")}

DEFAULT_SELECTION_RULES=("global","family_max","family_mean","family_logmeanexp","family_uniform")

def compare_selection_rules(root,data,device="cpu",episodes=8,threads=0,temperature=1.0,rules=DEFAULT_SELECTION_RULES):
    """Read-only ablation: evaluate one unchanged checkpoint under several selection rules.

    No training, checkpoint write, or placement probe occurs. ``global`` is the
    shipped behaviour; size-neutral rules (mean/logmeanexp) test whether the
    observed collapse is produced by the global argmax over an unbalanced
    candidate set rather than by the learned values themselves.
    """
    rules=tuple(rules);reports={rule:evaluate_diagnostics(root,data,device,episodes,threads,"trained",None,rule,temperature) for rule in rules}
    summary=[]
    for rule,report in reports.items():
        rows=report["episodes"];families=Counter()
        for row in rows:families.update(row["families"])
        summary.append({"rule":rule,"victories":report["victories"],
            "mean_completion":report["completion_summary"]["mean"],
            "mean_maximum_completion":report["maximum_completion_summary"]["mean"],
            "accepted":sum(row["accepted"] for row in rows),
            "rejected":sum(row["rejected"] for row in rows),
            "repeated_rejected":sum(row["repeated_rejected"] for row in rows),
            "max_consecutive_identical_candidates":max((row["max_consecutive_identical_candidates"] for row in rows),default=0),
            "families":dict(families)})
    return {"episodes":episodes,"selection_temperature":temperature,"rules":list(rules),"summary":summary,"reports":reports}

def storage_report(root):
    root=Path(root);files=[p for p in root.rglob("*") if p.is_file()];snapshots=list((root/"checkpoints/snapshots").glob("*.pt"));legacy=list((root/"checkpoints/snapshots").glob("*.replay"));journals=list((root/"replay").glob("*.log"))
    redundant=cleanup_preview(root,False)
    return {"total_bytes":sum(p.stat().st_size for p in files),"network_checkpoint_count":len(snapshots),"network_checkpoint_bytes":sum(p.stat().st_size for p in snapshots),"journal_count":len(journals),"journal_bytes":sum(p.stat().st_size for p in journals),"legacy_replay_count":len(legacy),"legacy_replay_bytes":sum(p.stat().st_size for p in legacy),"previewable_redundant_bytes":redundant["bytes"],"previewable_redundant_files":len(redundant["files"]),"files":len(files)}

def verify_storage(root):
    root=Path(root);config,learner,replay,counters=restore(root,"cpu");manifest=json.loads((root/"checkpoints/latest.json").read_text())
    return {"consistent":True,"checkpoint_version":torch.load(root/"checkpoints/snapshots"/manifest["checkpoint"],map_location="cpu",weights_only=False)["version"],"replay_generation":replay.generation,"replay_size":replay.size,"updates":learner.updates,"counters":counters}

def cleanup_preview(root,apply=False):
    root=Path(root);snapshot_dir=root/"checkpoints/snapshots";keep=set()
    for name in ("latest.json","previous.json"):
        path=root/"checkpoints"/name
        if path.exists():
            manifest=json.loads(path.read_text());keep.update(manifest.get(key) for key in ("checkpoint","replay") if manifest.get(key))
    candidates=[p for p in snapshot_dir.glob("*") if p.name not in keep and p.suffix in (".pt",".replay") and not p.with_suffix(".pin").exists()]
    journals={json.loads((root/"checkpoints"/name).read_text()).get("replay_log") for name in ("latest.json","previous.json") if (root/"checkpoints"/name).exists()}
    for pin in snapshot_dir.glob("*.pin"):
        pinned=pin.with_suffix(".pt")
        if pinned.exists():journals.add(torch.load(pinned,map_location="cpu",weights_only=False).get("replay_log"))
    candidates.extend(p for p in (root/"replay").glob("*") if p.is_file() and str(p.relative_to(root)) not in journals)
    result={"apply":apply,"files":[str(p.relative_to(root)) for p in candidates],"bytes":sum(p.stat().st_size for p in candidates)}
    if apply:
        for path in candidates:path.unlink()
    return result

def migrate_storage(root,apply=False):
    """Explicitly migrate the active legacy v2 replay; originals remain for cleanup."""
    root=Path(root);manifest=json.loads((root/"checkpoints/latest.json").read_text())
    if "replay_log" in manifest:return {"needed":False,"reason":"already uses replay journal"}
    legacy=root/"checkpoints/snapshots"/manifest["replay"]
    preview={"needed":True,"apply":apply,"legacy_replay":str(legacy.relative_to(root)),"legacy_bytes":legacy.stat().st_size}
    if not apply:return preview
    config,learner,replay,counters=restore(root,"cpu");migration=root/"replay"/"migration.log";tmp=migration.with_suffix(".log.tmp")
    if tmp.exists():tmp.unlink()
    if migration.exists():
        existing=ReplayJournal(migration,replay.capacity,create=False);check,_=existing.load(replay.generation,migration.stat().st_size)
        if [x.generation for x in check.ordered()]!=[x.generation for x in replay.ordered()]:raise ValueError("existing migration journal does not match legacy replay")
        journal=existing
    else:
        journal=ReplayJournal(tmp,replay.capacity)
        for row in replay.ordered():journal.append(row)
        journal.sync();os.replace(tmp,migration);journal=ReplayJournal(migration,replay.capacity,create=False);journal.records=replay.size
    replay.journal=journal
    before={"updates":learner.updates,"counters":dict(counters),"replay_generations":[x.generation for x in replay.ordered()]}
    from .ai007_train import save
    save(root,learner,replay,counters);_,restored,restored_replay,restored_counters=restore(root,"cpu")
    verified=restored.updates==before["updates"] and restored_counters==before["counters"] and [x.generation for x in restored_replay.ordered()]==before["replay_generations"]
    if not verified:raise RuntimeError("post-migration verification failed; legacy files were retained")
    preview.update({"journal_bytes":journal.path.stat().st_size,"transitions":replay.size,"verified":True,"legacy_retained":True})
    return preview
