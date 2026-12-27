import hashlib,json
from pathlib import Path
import pytest

torch=pytest.importorskip("torch")
from origamo_ai.analysis import (aggregate_runs, archive_states, compare_boards,
                                 run_diagnostic, seed_sets)
from origamo_ai.experiment import atomic_json, initialize_model, load_config

def _hash(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def test_stochastic_reproducibility_and_checkpoint_integrity(tmp_path,data_dir,library_path,monkeypatch):
    root=tmp_path/"model";initialize_model(root,{"architecture":"mlp_set_v1","hidden_dim":32,"attention_heads":4})
    config=load_config(root);config["simulation"]["max_episode_ticks"]=4;atomic_json(root/"config.json",config)
    checkpoint=root/"checkpoints/latest.pt";before=_hash(checkpoint)
    kwargs=dict(model_dir=root,data_dir=data_dir,device="cpu",checkpoint="latest",mode="stochastic",episodes=2,threads=1,sampling_seed=123,seed_set="existing_v1")
    a=run_diagnostic(**kwargs);b=run_diagnostic(**kwargs)
    for key in ("success_rate","average_final_progress","average_peak_progress","maximum_individual_progress","placement_acceptance_rate","repeated_rejected_placements","decisions"):assert a[key]==b[key]
    assert _hash(checkpoint)==before
    c=run_diagnostic(**{**kwargs,"mode":"random-baseline","baseline_seed":77})
    assert c["architecture"]==config["architecture"] and c["baseline_initialization_seed"]==77
    aggregate=aggregate_runs(root,[a,b]);assert aggregate["metrics"]["average_peak_progress"]["standard_deviation"]==0

def _snapshot(completed,tick=10):
    targets=[]
    for i,value in enumerate(completed):targets.append({"target_id":i,"kind":0,"state":1 if value else 0,"group":i//2,"variant":0,"x":i*10,"y":20,"completed":value})
    return {"schema_version":1,"level":0,"difficulty":0,"tick":tick,"completed":sum(completed),"total":len(completed),"progress":sum(completed)/len(completed),"board_signature":"sig"+"".join(map(lambda x:str(int(x)),completed)),"targets":targets,"selected":{"active":False,"type":0,"orientation":0},"conveyor":[],"dump":[],"completed_dumps":0,"actions":{"accepted":0,"rejected":0}}

def test_archive_retention_duplicates_and_board_comparison(tmp_path):
    root=tmp_path;summary={"checkpoint":"x.pt","checkpoint_update":4,"mode":"greedy","sampling_seed":0,"time_utc":"2026-01-01T00:00:00Z"}
    def row(ep,bits,tick):return {"episode":ep,"game_seed":ep+1,"peak_progress":sum(bits)/len(bits),"peak_tick":tick,"peak_snapshot":_snapshot(bits,tick),"actions":{"accepted":sum(bits),"rejected":ep},"history":[]}
    rows=[row(0,[1,1,0,0],20),row(1,[1,0,1,0],18),row(2,[1,1,0,0],30)]
    archive_states(root,summary,rows,2);index=json.loads((root/"info/best_states/index.json").read_text())
    assert len(index["items"])==2 and len({x["board_signature"] for x in index["items"]})==2
    a,b=[x["archive_id"] for x in index["items"]];result,_=compare_boards(root,a,b)
    assert len(result["completed_in_both"])==1 and len(result["completed_only_a"])==1 and len(result["completed_only_b"])==1

def test_archived_replay_reconstructs_peak(tmp_path,data_dir,library_path):
    import numpy as np
    from origamo_ai.analysis import snapshot,verify_replay
    from origamo_ai.learning_env import LearningEnvironment,SemanticActionKind
    root=tmp_path;stats={"pick":0,"rotate":0,"place":0,"accepted":0,"rejected":0,"dump":0,"wait":1,"distinct_attempts":0,"repeated_rejected":0,"consecutive_identical_rejected":0,"rotations_before_success":[]}
    with LearningEnvironment(1,1,data_dir=data_dir,library_path=library_path) as env:
        env.reset([5],[0],[0],[100]);transition=env.step(np.array([[SemanticActionKind.WAIT,0,0]],np.int32));state=snapshot(transition.observations,0,stats,1);state["history_length"]=1
    summary={"checkpoint":"x.pt","checkpoint_update":4,"mode":"greedy","sampling_seed":0,"time_utc":"2026-01-01T00:00:00Z"}
    history=[{"tick":0,"elapsed_ticks":1,"kind":int(SemanticActionKind.WAIT),"index":0,"parameter":0,"piece_object_id":None,"target_object_id":None,"outcome":0}]
    row={"episode":0,"game_seed":5,"peak_progress":state["progress"],"peak_tick":1,"peak_snapshot":state,"actions":{"accepted":0,"rejected":0},"history":history}
    archive_states(root,summary,[row],1);archive=json.loads((root/"info/best_states/index.json").read_text())["items"][0]["archive_id"]
    result=verify_replay(root,data_dir,archive);assert result["verified"] and result["tick"]==1

def test_rejected_placement_tracking_is_constant_time_and_sequence_aware():
    from origamo_ai.analysis import PlacementAttemptTracker
    from origamo_ai.learning_env import SemanticOutcome
    tracker=PlacementAttemptTracker();key=(3,1,7,11,2)
    for _ in range(10000):tracker.record(key,SemanticOutcome.PLACEMENT_REJECTED)
    assert len(tracker.attempts)==1 and tracker.repeated==9999 and tracker.consecutive==9999
    tracker.record(None,SemanticOutcome.ROTATED)  # any intervening action breaks consecutive sequence
    tracker.record(key,SemanticOutcome.PLACEMENT_REJECTED)
    assert tracker.repeated==10000 and tracker.consecutive==9999
    changed_rotation=(3,2,7,11,2);tracker.record(changed_rotation,SemanticOutcome.PLACEMENT_REJECTED)
    changed_anchor=(3,2,7,11,3);tracker.record(changed_anchor,SemanticOutcome.PLACEMENT_REJECTED)
    assert len(tracker.attempts)==3 and tracker.repeated==10000 and tracker.consecutive==9999

def test_archive_uses_peak_not_terminal_counters(tmp_path):
    root=tmp_path;summary={"checkpoint":"x.pt","checkpoint_update":4,"mode":"greedy","sampling_seed":0,"time_utc":"2026-01-01T00:00:00Z"}
    state=_snapshot([1,1,0,0],7);state["actions"].update(accepted=2,rejected=3);state["history_length"]=5
    row={"episode":0,"game_seed":1,"peak_progress":.5,"peak_tick":7,"peak_snapshot":state,"actions":{"accepted":99,"rejected":1000},"history":[{}]*1005}
    archive_states(root,summary,[row],1);item=json.loads((root/"info/best_states/index.json").read_text())["items"][0]
    replay=json.loads((root/"replays"/item["replay_filename"]).read_text())
    assert (item["accepted"],item["rejected"],item["action_count"],item["efficiency"])==(2,3,5,[7,3])
    assert len(replay["actions"])==5
    text=(root/"info/best_states"/item["snapshot_filename"]).read_text();assert '"accepted": 2' in text and '"rejected": 3' in text

def test_unique_evaluation_ids_and_persisted_checkpoint_comparison(tmp_path):
    import numpy as np
    from origamo_ai.analysis import save_checkpoint_comparison,summarize
    rows=[{"success":False,"actions":{"place":1,"accepted":0,"repeated_rejected":1,"consecutive_identical_rejected":0},"final_progress":.25,"peak_progress":.5,"peak_tick":3,"ticks":4}]
    payload={"state":{"updates":9}};config={"architecture":"relational_v1"};seeds=np.array([4],np.uint32)
    a=summarize(rows,1.,4,"a.pt",payload,config,"greedy",0,"diagnostic_v1",seeds,0);b=summarize(rows,1.,4,"b.pt",payload,config,"greedy",0,"diagnostic_v1",seeds,0)
    assert a["run_id"]!=b["run_id"]
    report=save_checkpoint_comparison(tmp_path,a,b);directory=tmp_path/"info/comparisons"
    assert (directory/(report["comparison_id"]+".json")).is_file() and (directory/(report["comparison_id"]+".txt")).is_file()
    assert report["checkpoint_a"]["checkpoint_update"]==9 and report["checkpoint_a"]["seed_set"]=="diagnostic_v1"

def _make_wait_archive(root,data_dir,library_path):
    import numpy as np
    from origamo_ai.analysis import snapshot
    from origamo_ai.learning_env import LearningEnvironment,SemanticActionKind
    stats={"pick":0,"rotate":0,"place":0,"accepted":0,"rejected":0,"dump":0,"wait":1,"distinct_attempts":0,"repeated_rejected":0,"consecutive_identical_rejected":0,"rotations_before_success":[]}
    with LearningEnvironment(1,1,data_dir=data_dir,library_path=library_path) as env:
        env.reset([5],[0],[0],[100]);transition=env.step(np.array([[SemanticActionKind.WAIT,0,0]],np.int32));state=snapshot(transition.observations,0,stats,1);state["history_length"]=1
    summary={"checkpoint":"x.pt","checkpoint_update":4,"mode":"greedy","sampling_seed":0,"time_utc":"2026-01-01T00:00:00Z"};history=[{"tick":0,"elapsed_ticks":1,"kind":int(SemanticActionKind.WAIT),"index":0,"parameter":0,"piece_object_id":None,"target_object_id":None,"outcome":0}]
    archive_states(root,summary,[{"episode":0,"game_seed":5,"peak_progress":state["progress"],"peak_tick":1,"peak_snapshot":state,"actions":{"accepted":0,"rejected":0},"history":history}],1)
    item=json.loads((root/"info/best_states/index.json").read_text())["items"][0];return item,root/"replays"/item["replay_filename"]

@pytest.mark.parametrize("corruption",["timing","selected","conveyor","target"])
def test_replay_verification_detects_visible_state_corruption(tmp_path,data_dir,library_path,corruption):
    from origamo_ai.analysis import verify_replay
    root=tmp_path/corruption;item,path=_make_wait_archive(root,data_dir,library_path);replay=json.loads(path.read_text())
    if corruption=="timing":replay["actions"][0]["elapsed_ticks"]=4
    elif corruption=="selected":replay["expected_snapshot"]["selected"]["orientation"]+=1
    elif corruption=="conveyor":replay["expected_snapshot"]["conveyor"][0]["x"]+=1
    else:replay["expected_snapshot"]["targets"][0]["state"]+=1
    atomic_json(path,replay)
    with pytest.raises(ValueError,match="timing mismatch|visible-state mismatch"):verify_replay(root,data_dir,item["archive_id"])

def test_concurrent_archive_updates_are_locked_and_retained(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    root=tmp_path;summary={"checkpoint":"x.pt","checkpoint_update":4,"mode":"greedy","sampling_seed":0,"time_utc":"2026-01-01T00:00:00Z"}
    def write(i):
        bits=[bool(i&(1<<n)) for n in range(6)];state=_snapshot(bits,i+1);state["board_signature"]=f"signature-{i}";state["actions"].update(accepted=sum(bits),rejected=i);state["history_length"]=0
        archive_states(root,summary,[{"episode":i,"game_seed":i,"peak_progress":state["progress"],"peak_tick":i+1,"peak_snapshot":state,"actions":{"accepted":99,"rejected":99},"history":[]}],5)
    with ThreadPoolExecutor(max_workers=8) as pool:list(pool.map(write,range(20)))
    index=json.loads((root/"info/best_states/index.json").read_text());assert len(index["items"])==5
    for item in index["items"]:
        assert (root/"info/best_states"/item["snapshot_filename"]).is_file()
        assert (root/"replays"/item["replay_filename"]).is_file()
