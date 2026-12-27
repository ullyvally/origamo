import json,random
from pathlib import Path
import numpy as np
import pytest
torch=pytest.importorskip("torch")
from origamo_ai.ai007 import (AI007Config,CandidateQNetwork,DoubleDQN,ReplayBuffer,ReplayJournal,
                              ReplayEntry,double_dqn_targets,focal_bce_with_logits,propose_indices)
from origamo_ai.ai007_train import environment_epsilons,select,initialize,restore,save,load_config,load_runtime,win_archive_path
from origamo_ai.candidate_options import OptionHistoryEvent
from origamo_ai.candidate_options import CandidateKind,CandidateOption,VisibleState

def state(tick=0,status=0):
    return VisibleState(62,0,tick,status,0,False,0,0,((3,100,80,2,1,4,0),),((9,1,0,40,344),),())

def entry(sequence,reward=0.,duration=1,episode=1,environment=0,terminal=False,truncated=False,candidate=None):
    s=state(sequence);n=state(sequence+duration,1 if terminal else 3 if truncated else 0)
    return ReplayEntry(environment,episode,sequence,s,(),candidate or CandidateOption(CandidateKind.WAIT,duration=1),reward,duration,n,(),terminal,truncated,6,-1,62,5)

def test_candidate_network_variable_batches_and_gradients():
    config=AI007Config(hidden_dim=32,attention_layers=1,attention_heads=4)
    model=CandidateQNetwork(config);sets=[(CandidateOption(CandidateKind.WAIT,duration=1),),(CandidateOption(CandidateKind.WAIT,duration=1),CandidateOption(CandidateKind.PICK_ONLY,9))]
    q,acceptance,mapping=model([state(),state()],[(),()],sets)
    assert q.shape==(3,) and mapping.tolist()==[0,1,1] and torch.isfinite(q).all()
    (q.sum()+acceptance.sum()).backward();assert any(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())

def test_selection_rules_remove_family_size_bias():
    from origamo_ai.ai007_diagnostics import choose_with_rule
    candidates=tuple(CandidateOption(CandidateKind.TRY,piece_id=p,rotation_delta=0,target_id=t,anchor=0) for p in range(4) for t in range(100))+(CandidateOption(CandidateKind.WAIT,duration=1),)
    generator=torch.Generator().manual_seed(1234)
    q=torch.cat((0.3+0.6*torch.rand(len(candidates)-1,generator=generator),torch.tensor([0.65])))
    # 400 TRY candidates whose mean is below the single WAIT value still win under
    # global argmax and within-family max purely because the family is large.
    assert candidates[choose_with_rule(q,candidates,"global")].kind==CandidateKind.TRY
    assert candidates[choose_with_rule(q,candidates,"family_max")].kind==CandidateKind.TRY
    # Size-neutral aggregates pick the genuinely better single WAIT candidate.
    for rule in ("family_mean","family_logmeanexp"):
        assert candidates[choose_with_rule(q,candidates,rule)].kind==CandidateKind.WAIT
    assert 0<=choose_with_rule(q,candidates,"family_uniform",rng=random.Random(0))<len(candidates)

@pytest.mark.skipif(not torch.cuda.is_available(),reason="CUDA unavailable")
def test_candidate_network_cuda():
    model=CandidateQNetwork(AI007Config(hidden_dim=32,attention_layers=1)).cuda();q,_,_=model([state()],[()],[(CandidateOption(CandidateKind.WAIT,duration=1),)]);assert q.is_cuda

def test_double_q_target_selects_online_and_evaluates_target():
    rewards=torch.tensor([1.,-1.]);elapsed=torch.tensor([2,1]);terminal=torch.tensor([False,True])
    online=torch.tensor([2.,3.,9.]);target=torch.tensor([20.,7.,99.]);mapping=torch.tensor([0,0,1])
    result=double_dqn_targets(rewards,elapsed,terminal,online,target,mapping,.5)
    assert torch.allclose(result,torch.tensor([1+7*.25,-1.]))

@pytest.mark.parametrize("n,expected,elapsed",[(1,1.,1),(3,1+2*.5+3*.5**3,4),(10,1+2*.5+3*.5**3,4)])
def test_n_step_variable_duration(n,expected,elapsed):
    replay=ReplayBuffer(10);replay.add(entry(0,1,1));replay.add(entry(1,2,2));replay.add(entry(2,3,1,terminal=True))
    _,reward,duration,_,_,terminal=replay.n_step(0,n,.5)
    assert reward==expected and duration==elapsed and terminal==(n>=3)

def test_replay_never_crosses_environment_episode_or_ring_discontinuity(tmp_path):
    replay=ReplayBuffer(3);replay.add(entry(0,1,environment=0));replay.add(entry(0,100,environment=1));replay.add(entry(1,2,environment=0));replay.add(entry(0,50,episode=2,environment=0))
    rows=replay.ordered();assert [x.reward for x in rows]==[100,2,50]
    assert replay.n_step(0,3,.9) is None
    path=tmp_path/"replay.pkl";replay.save(path);restored=ReplayBuffer.load(path);assert [x.generation for x in restored.ordered()]==[x.generation for x in rows]

def test_interleaved_multienvironment_n_step_and_incomplete_sequences():
    replay=ReplayBuffer(30)
    for sequence in range(3):
        for environment in range(3):replay.add(entry(sequence,(environment+1)*10+sequence,duration=sequence+1,environment=environment,terminal=sequence==2))
    sample=replay.n_step(0,3,.5);assert sample is not None
    assert sample[1]==10+11*.5+12*.5**3 and sample[2]==6 and sample[5]
    assert replay.n_step(1,10,.5)[1]==20+21*.5+22*.5**3
    live=ReplayBuffer(10);live.add(entry(0,1));live.add(entry(1,2));assert live.n_step(0,3,.9) is None

def test_ring_overwrite_invalidates_stale_successors():
    replay=ReplayBuffer(3)
    for sequence in range(3):replay.add(entry(sequence,sequence+1))
    assert replay.n_step(0,3,.9) is not None
    replay.add(entry(0,99,episode=2));assert replay.n_step(0,3,.9) is None

def test_live_episode_metadata_is_bounded_by_ring_capacity():
    replay=ReplayBuffer(3)
    for sequence in range(20):replay.add(entry(sequence,environment=0,episode=1))
    assert sum(map(len,replay._episodes.values()))<=replay.capacity

def test_truncation_policy_is_explicit():
    replay=ReplayBuffer(2);replay.add(entry(0,1,truncated=True))
    assert replay.n_step(0,1,.9,True)[5] is True
    assert replay.n_step(0,1,.9,False)[5] is False

def event(target,outcome=4,rotation=0):
    return OptionHistoryEvent(1,1,0,0,1,rotation,target,100,80,2,1,4,0,0,rotation,outcome,2,False,0,1,0,())

def test_contextual_target_and_candidate_conditioned_history_features():
    torch.manual_seed(1);model=CandidateQNetwork(AI007Config(hidden_dim=32,attention_layers=1));s=state();a=CandidateOption(CandidateKind.TRY,9,0,3,0)
    encoded=model.encode_states([s],[()]);plain,_,_=model.candidate_features(encoded,[s],[(a,)])
    changed=VisibleState(*s.__dict__.values());changed=VisibleState(s.level,s.difficulty,s.ticks,s.status,s.dump_count,s.selected_active,s.selected_type,s.selected_orientation,((3,100,80,2,7,9,0),),s.conveyor,s.dump)
    altered,_,_=model.candidate_features(model.encode_states([changed],[()]),[changed],[(a,)])
    rejected,_,_=model.candidate_features(model.encode_states([s],[(event(3),)]),[s],[(a,)])
    other,_,_=model.candidate_features(model.encode_states([s],[(event(99),)]),[s],[(a,)])
    assert not torch.allclose(plain,altered) and not torch.allclose(rejected,other)
    model.zero_grad();model([s],[(event(3),)],[(a,)])[0].sum().backward();assert any(p.grad is not None and p.grad.abs().sum()>0 for p in model.history_attention.parameters())

def test_greedy_determinism_chunk_sizes_and_epsilon_diversity():
    learner=DoubleDQN(AI007Config(hidden_dim=32,attention_layers=1,candidate_chunk_size=1));candidates=(CandidateOption(CandidateKind.WAIT,duration=1),CandidateOption(CandidateKind.WAIT,duration=4))
    first=select(learner,[state()],[()],[candidates],[0.],random.Random(1),True)
    learner.config.candidate_chunk_size=100;second=select(learner,[state()],[()],[candidates],[0.],random.Random(999),True)
    assert first==second;eps=environment_epsilons(learner.config,50000,4);assert len(set(round(x,5) for x in eps))==4

def test_extraction_modes_and_rejection_mask():
    learner=DoubleDQN(AI007Config(hidden_dim=32,attention_layers=1))
    a=CandidateOption(CandidateKind.WAIT,duration=1);b=CandidateOption(CandidateKind.WAIT,duration=4);c=CandidateOption(CandidateKind.PICK_ONLY,9);candidates=(a,b,c)
    masked=select(learner,[state()],[()],[candidates],[0.],random.Random(1),True,rejected=[{a.key(),c.key()}])[0]
    assert masked==b
    fallback=select(learner,[state()],[()],[(a,b)],[0.],random.Random(1),True,rejected=[{a.key(),b.key()}])[0]
    assert fallback in (a,b)
    learner.config.extraction="softmax";learner.config.extraction_temperature=.5
    picks={select(learner,[state()],[()],[candidates],[0.],random.Random(seed),True)[0] for seed in range(20)}
    assert picks and picks<=set(candidates)
    learner.config.extraction="family_balanced"
    families={select(learner,[state()],[()],[candidates],[0.],random.Random(seed),True)[0] for seed in range(40)}
    assert families<=set(candidates)

def test_extraction_and_blend_config_validation():
    with pytest.raises(ValueError):AI007Config(extraction="bogus").validate()
    with pytest.raises(ValueError):AI007Config(extraction_temperature=0.).validate()
    with pytest.raises(ValueError):AI007Config(acceptance_blend=-1.).validate()
    assert AI007Config(extraction="softmax",extraction_temperature=.1,acceptance_blend=.2,rejection_mask=True).validate()

def test_true_delayed_reward_smdp_learning():
    torch.manual_seed(3);config=AI007Config(hidden_dim=32,attention_layers=1,batch_size=16,n_step=2,target_update_interval=5,auxiliary_loss_weight=0.,learning_rate=.003,gamma_per_tick=.8)
    learner=DoubleDQN(config);replay=ReplayBuffer(512);action_a=CandidateOption(CandidateKind.PICK_ONLY,9);action_b=CandidateOption(CandidateKind.WAIT,duration=4);action_c=CandidateOption(CandidateKind.WAIT,duration=16)
    generation=0
    for episode in range(80):
        replay.add(entry(0,0,duration=2,episode=episode,candidate=action_a));replay.add(entry(1,1,duration=3,episode=episode,terminal=True,candidate=action_c))
        replay.add(entry(0,-1,duration=1,episode=1000+episode,terminal=True,candidate=action_b))
    for update in range(160):learner.train_batch(replay.sample(16,2,config.gamma_per_tick,True,random.Random(update)))
    learner.online.eval()
    with torch.no_grad():q,_,_=learner.online([state()],[()],[(action_a,action_b),])
    assert q[0]>q[1]

def test_checkpoint_falls_back_to_previous_consistent_snapshot(tmp_path):
    root=tmp_path/"model";config=AI007Config(hidden_dim=32,attention_layers=1);initialize(root,config);cfg,learner,replay,counters=restore(root,"cpu");row=entry(0,1,terminal=True);replay.add(row);replay.journal.append(row);counters["options"]=1;save(root,learner,replay,counters)
    latest=__import__("json").loads((root/"checkpoints/latest.json").read_text());(root/"checkpoints/snapshots"/latest["checkpoint"]).write_bytes(b"corrupt")
    _,_,restored,restored_counters=restore(root,"cpu");assert restored_counters["options"]==0 and restored.generation==0

def test_replay_journal_torn_tail_and_bounded_recovery(tmp_path):
    path=tmp_path/"replay.log";journal=ReplayJournal(path,3);replay=ReplayBuffer(3)
    for sequence in range(5):
        row=entry(sequence,sequence,episode=sequence);replay.add(row);journal.append(row)
    journal.sync();boundary=path.stat().st_size;path.write_bytes(path.read_bytes()+b"torn")
    restored,valid=ReplayJournal(path,3).load(5,boundary,repair=True)
    assert [x.reward for x in restored.ordered()]==[2,3,4] and path.stat().st_size==valid

def test_restore_discards_valid_uncommitted_tail_before_reusing_generation(tmp_path):
    root=tmp_path/"model";initialize(root,AI007Config(hidden_dim=32,attention_layers=1));_,_,replay,_=restore(root,"cpu")
    abandoned=entry(0,9,terminal=True);replay.add(abandoned);replay.journal.append(abandoned);assert replay.journal.path.stat().st_size>0
    _,_,restored,_=restore(root,"cpu");assert restored.generation==0 and restored.size==0 and restored.journal.path.stat().st_size==0
    replacement=entry(0,3,terminal=True);restored.add(replacement);restored.journal.append(replacement);assert replacement.generation==1

def test_journal_rejects_duplicate_and_discontinuous_generations(tmp_path):
    path=tmp_path/"replay.log";journal=ReplayJournal(path,10);first=entry(0);first.generation=1;duplicate=entry(1);duplicate.generation=1;journal.append(first);journal.append(duplicate)
    with pytest.raises(ValueError,match="duplicate or discontinuous"):ReplayJournal(path,10,create=False).load(1,path.stat().st_size)

def test_checkpoint_commit_boundary_ignores_stray_serialized_checkpoint(tmp_path):
    root=tmp_path/"model";initialize(root,AI007Config(hidden_dim=32,attention_layers=1));latest=json.loads((root/"checkpoints/latest.json").read_text());stray=root/"checkpoints/snapshots/stray.pt";stray.write_bytes((root/"checkpoints/snapshots"/latest["checkpoint"]).read_bytes())
    _,_,replay,counters=restore(root,"cpu");assert replay.generation==0 and counters["options"]==0

def test_compaction_preserves_two_recovery_snapshots(tmp_path):
    root=tmp_path/"model";config=AI007Config(hidden_dim=32,attention_layers=1,replay_capacity=3);initialize(root,config);_,learner,replay,counters=restore(root,"cpu")
    for generation in range(7):
        row=entry(0,generation,episode=generation,terminal=True);replay.add(row);replay.journal.append(row)
    counters["options"]=7;save(root,learner,replay,counters)
    latest=json.loads((root/"checkpoints/latest.json").read_text());previous=json.loads((root/"checkpoints/previous.json").read_text());assert latest["replay_log"]!=previous["replay_log"]
    _,_,current,_=restore(root,"cpu");assert [x.generation for x in current.ordered()]==[5,6,7]

def test_operational_checkpoint_interval_does_not_rewrite_architecture_config(tmp_path):
    root=tmp_path/"model";config=AI007Config(hidden_dim=32,attention_layers=1,checkpoint_interval_options=1000);initialize(root,config);before=(root/"config.json").read_bytes();runtime=load_runtime(root,load_config(root));runtime["checkpoint_interval_options"]=37
    from origamo_ai.ai007_train import atomic_json
    atomic_json(root/"runtime.json",runtime);assert (root/"config.json").read_bytes()==before and load_runtime(root,load_config(root))["checkpoint_interval_options"]==37

def test_replay_diagnostic_is_read_only_at_committed_boundary(tmp_path):
    from origamo_ai.ai007_diagnostics import replay_diagnostics
    root=tmp_path/"model";initialize(root,AI007Config(hidden_dim=32,attention_layers=1));_,_,replay,_=restore(root,"cpu");tail=entry(0,4,terminal=True);replay.add(tail);replay.journal.append(tail);size=replay.journal.path.stat().st_size
    report=replay_diagnostics(root);assert report["transitions"]==0 and replay.journal.path.stat().st_size==size

def test_legacy_migration_is_previewable_restartable_and_verified(tmp_path):
    from origamo_ai.ai007_diagnostics import migrate_storage
    root=tmp_path/"model";initialize(root,AI007Config(hidden_dim=32,attention_layers=1));manifest=json.loads((root/"checkpoints/latest.json").read_text());checkpoint=root/"checkpoints/snapshots"/manifest["checkpoint"];payload=torch.load(checkpoint,map_location="cpu",weights_only=False)
    replay=ReplayBuffer(10);replay.add(entry(0,2,terminal=True));legacy_replay=root/"checkpoints/snapshots/legacy.replay";replay.save(legacy_replay);payload.update({"version":2,"save_id":"legacy","replay_generation":1});payload.pop("journal_end",None);payload.pop("replay_log",None);legacy_checkpoint=root/"checkpoints/snapshots/legacy.pt";torch.save(payload,legacy_checkpoint)
    (root/"checkpoints/latest.json").write_text(json.dumps({"save_id":"legacy","checkpoint":"legacy.pt","replay":"legacy.replay","replay_generation":1}));preview=migrate_storage(root,False);assert preview["needed"] and legacy_replay.exists()
    result=migrate_storage(root,True);assert result["verified"] and legacy_replay.exists();assert migrate_storage(root,False)["needed"] is False

def test_cleanup_is_previewable_and_idempotent(tmp_path):
    from origamo_ai.ai007_diagnostics import cleanup_preview
    root=tmp_path/"model";initialize(root,AI007Config(hidden_dim=32,attention_layers=1));junk=root/"checkpoints/snapshots/junk.replay";junk.write_bytes(b"junk")
    assert not cleanup_preview(root,False)["apply"] and junk.exists();assert cleanup_preview(root,True)["apply"] and not junk.exists();assert cleanup_preview(root,True)["bytes"]==0

@pytest.mark.parametrize("stage",["after_journal_sync","during_checkpoint_serialization","after_checkpoint_commit","before_manifest_commit","after_manifest_commit"])
def test_checkpoint_transaction_interruption_recovers_a_committed_state(tmp_path,stage):
    root=tmp_path/stage;initialize(root,AI007Config(hidden_dim=32,attention_layers=1));_,learner,replay,counters=restore(root,"cpu");row=entry(0,1,terminal=True);replay.add(row);replay.journal.append(row);counters["options"]=1
    def fail(name):
        if name==stage:raise RuntimeError("simulated power loss")
    with pytest.raises(RuntimeError,match="simulated"):save(root,learner,replay,counters,fault_hook=fail)
    _,_,restored,restored_counters=restore(root,"cpu");expected=1 if stage=="after_manifest_commit" else 0;assert restored.generation==expected and restored_counters["options"]==expected

def test_interrupted_compaction_leaves_previous_snapshot_recoverable(tmp_path):
    root=tmp_path/"compact";initialize(root,AI007Config(hidden_dim=32,attention_layers=1,replay_capacity=1));_,learner,replay,counters=restore(root,"cpu")
    for number in range(3):row=entry(0,number,episode=number,terminal=True);replay.add(row);replay.journal.append(row)
    with pytest.raises(RuntimeError):save(root,learner,replay,{**counters,"options":3},fault_hook=lambda stage:(_ for _ in ()).throw(RuntimeError("stop")) if stage=="after_compaction" else None)
    _,_,restored,restored_counters=restore(root,"cpu");assert restored.generation==0 and restored_counters["options"]==0

def test_environment_identity_allocation_survives_instance_count_change(tmp_path):
    root=tmp_path/"model";initialize(root,AI007Config(hidden_dim=32,attention_layers=1));_,learner,replay,counters=restore(root,"cpu")
    for environment in range(8):
        row=entry(0,environment,environment=environment,terminal=True);replay.add(row);replay.journal.append(row)
    counters["next_environment_id"]=8;save(root,learner,replay,counters)
    _,_,restored,counters=restore(root,"cpu")
    assert max(x.environment_id for x in restored.ordered())<counters["next_environment_id"]

def test_auxiliary_loss_finite_and_target_update_exact():
    config=AI007Config(hidden_dim=32,attention_layers=1,batch_size=2,n_step=1,target_update_interval=1)
    learner=DoubleDQN(config);positive=entry(0,1,terminal=True);negative=entry(0,0,episode=2,terminal=True);positive.placement_label=1;negative.placement_label=0
    metrics=learner.train_batch([(positive,1,1,positive.next_state,(),True),(negative,0,1,negative.next_state,(),True)])
    assert np.isfinite(metrics["auxiliary_loss"])
    assert all(torch.equal(a,b) for a,b in zip(learner.online.state_dict().values(),learner.target.state_dict().values()))

def test_informative_replay_mixture_oversamples_rare_progress_with_weights():
    replay=ReplayBuffer(200)
    for episode in range(99):replay.add(entry(0,0,episode=episode,terminal=True))
    useful=entry(0,1,episode=999,terminal=True);useful.placement_label=1;replay.add(useful)
    samples=replay.sample_mixture(200,1,.9,True,random.Random(4),.25,.25);positive=sum(row[0].reward>0 for row in samples)
    assert positive>20 and all(0<row[6]<=1 for row in samples)
    assert min(row[6] for row in samples if row[0].reward>0)<max(row[6] for row in samples if row[0].reward==0)

def test_v2_learns_executed_acceptance_and_value_ranking_on_held_out_tick():
    torch.manual_seed(7);config=AI007Config(hidden_dim=32,attention_layers=1,batch_size=16,n_step=1,learning_rate=.003,target_update_interval=10)
    learner=DoubleDQN(config);replay=ReplayBuffer(512);good=CandidateOption(CandidateKind.TRY,9,0,3,0);bad=CandidateOption(CandidateKind.TRY,9,0,3,1)
    for episode in range(100):
        positive=entry(0,.2,episode=episode,terminal=True,candidate=good);positive.placement_label=1;replay.add(positive)
        negative=entry(0,-.01,episode=1000+episode,terminal=True,candidate=bad);negative.placement_label=0;replay.add(negative)
    for update in range(120):learner.train_batch(replay.sample_mixture(16,1,.9,True,random.Random(update),.25,.25))
    held=state(tick=17);learner.online.eval()
    with torch.no_grad():q,acceptance,_=learner.online([held],[()],[(good,bad)])
    assert q[0]>q[1] and acceptance[0]>acceptance[1]

def test_v1_network_shape_remains_load_compatible():
    config=AI007Config(architecture="candidate_double_dqn_v1",hidden_dim=32,attention_layers=1);first=CandidateQNetwork(config);clone=CandidateQNetwork(config);clone.load_state_dict(first.state_dict())
    q,_,_=clone([state()],[()],[(CandidateOption(CandidateKind.WAIT,duration=1),)]);assert q.shape==(1,)

def test_v2_changes_same_candidate_value_after_executed_failure_history():
    torch.manual_seed(8);config=AI007Config(hidden_dim=32,attention_layers=1,batch_size=16,n_step=1,learning_rate=.003,target_update_interval=10);learner=DoubleDQN(config);replay=ReplayBuffer(512);candidate=CandidateOption(CandidateKind.TRY,9,0,3,0);rejected_history=(event(3),)
    for episode in range(100):
        positive=entry(0,.2,episode=episode,terminal=True,candidate=candidate);positive.placement_label=1;replay.add(positive)
        negative=entry(0,-.01,episode=1000+episode,terminal=True,candidate=candidate);negative.placement_label=0;negative.history=rejected_history;replay.add(negative)
    for update in range(180):learner.train_batch(replay.sample_mixture(16,1,.9,True,random.Random(update),.25,.25))
    with torch.no_grad():fresh_q,fresh_accept,_=learner.online([state(tick=17)],[()],[(candidate,)]);failed_q,failed_accept,_=learner.online([state(tick=17)],[rejected_history],[(candidate,)])
    assert fresh_q.item()>failed_q.item() and fresh_accept.item()>failed_accept.item()

def test_victory_archive_names_do_not_collide_and_verification_uses_difficulty(tmp_path,monkeypatch):
    from types import SimpleNamespace
    import origamo_ai.ai007_train as lifecycle
    transition=SimpleNamespace(level=62,difficulty=2,seed=5);first=win_archive_path(tmp_path,transition,9,1);second=win_archive_path(tmp_path,transition,9,2);assert first!=second and "-d2-" in first.name
    root=tmp_path/"model";(root/"wins").mkdir(parents=True);(root/"wins/win.json").write_text(json.dumps({"level":62,"difficulty":2,"seed":5,"completion_ticks":7,"primitives":[]}));calls=[]
    class FakeSimulator:
        def __init__(self,*args,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def reset(self,level,seed,difficulty,max_ticks):calls.append((level,seed,difficulty,max_ticks))
        def results(self):return np.asarray([(True,7)],dtype=[("success","?"),("completion_ticks","i8")])
    monkeypatch.setattr(lifecycle,"SimulatorBatch",FakeSimulator);report=lifecycle.verify_wins(root,"unused")
    assert calls==[(62,5,2,0)] and report["verified"]==1

def v3_config(**overrides):
    return AI007Config(architecture="candidate_double_dqn_v3",hidden_dim=32,attention_layers=1,**overrides)

def test_v3_config_resolves_combined_defaults_and_is_idempotent():
    from dataclasses import asdict
    config=v3_config().validate()
    assert config.twin_critics and config.factorized_scoring
    assert config.acceptance_proposal==12 and config.acceptance_focal_gamma==2.0 and config.auxiliary_loss_weight==1.0 and config.wait_penalty==.05
    assert asdict(AI007Config(**asdict(config)).validate())==asdict(config)
    # v1/v2 keep the exact shipped defaults so old checkpoints stay byte-compatible.
    for architecture in ("candidate_double_dqn_v1","candidate_double_dqn_v2"):
        plain=AI007Config(architecture=architecture,hidden_dim=32,attention_layers=1).validate()
        assert not plain.twin_critics and not plain.factorized_scoring and plain.acceptance_proposal==0
        assert plain.auxiliary_loss_weight==.1 and plain.acceptance_focal_gamma==0. and plain.wait_penalty==0.
    with pytest.raises(ValueError):
        AI007Config(architecture="candidate_double_dqn_v2",twin_critics=True).validate()

def test_v2_parameter_names_are_unchanged_for_checkpoint_compatibility():
    keys=set(CandidateQNetwork(AI007Config(hidden_dim=32,attention_layers=1)).state_dict())
    assert any(k.startswith("q_head") for k in keys) and not any("q_terms" in k for k in keys)
    v3_keys=set(CandidateQNetwork(v3_config()).state_dict())
    assert any("q_terms." in k for k in v3_keys) and any("q_terms_b." in k for k in v3_keys) and not any(k.startswith("q_head") for k in v3_keys)

def test_v3_twin_scoring_is_minimum_of_both_critics_and_gradients_flow():
    torch.manual_seed(3);model=CandidateQNetwork(v3_config());candidates=(CandidateOption(CandidateKind.TRY_SELECTED,-1,0,3,0),CandidateOption(CandidateKind.DUMP),CandidateOption(CandidateKind.WAIT,duration=1))
    encoded=model.encode_states([state()],[()])
    q_a,q_b,acceptance,_=model.score_encoded_both(encoded,[state()],[candidates])
    q_twin,_,_=model.score_encoded(encoded,[state()],[candidates],twin=True)
    assert torch.allclose(q_twin,torch.minimum(q_a,q_b)) and q_a.shape==(3,) and torch.isfinite(q_a).all() and torch.isfinite(acceptance).all()
    (q_a.sum()+q_b.sum()+acceptance.sum()).backward()
    for name in ("q_terms","q_terms_b"):
        params=[p for k,p in model.named_parameters() if k.startswith(name)]
        assert params and all(p.grad is not None and torch.isfinite(p.grad).all() for p in params)

def test_v3_proposal_is_bounded_balanced_and_deterministic():
    candidates=tuple(CandidateOption(CandidateKind.TRY_SELECTED,-1,r,t,a) for r in range(4) for t in range(8) for a in range(4))+(CandidateOption(CandidateKind.DUMP),)+tuple(CandidateOption(CandidateKind.WAIT,duration=d) for d in (1,4,16,64))
    acceptance=torch.arange(len(candidates),dtype=torch.float32)  # adversarially favours the big family
    keep=propose_indices(acceptance,candidates,12)
    families={candidates[i].kind for i in keep}
    assert len(keep)==12 and len(set(keep))==12 and families=={CandidateKind.TRY_SELECTED,CandidateKind.DUMP,CandidateKind.WAIT}
    assert keep==propose_indices(acceptance,candidates,12) and propose_indices(acceptance,candidates,0)==list(range(len(candidates)))

def test_focal_bce_emphasises_misclassified_rare_positives():
    logits=torch.tensor([-6.,6.,-6.]);targets=torch.tensor([1.,0.,0.])
    plain=focal_bce_with_logits(logits,targets,0.,1.);focal=focal_bce_with_logits(logits,targets,2.,1.)
    assert torch.allclose(plain,focal,atol=0) or (focal[0]>0 and plain[0]>0)
    assert (focal[0]/((1-torch.sigmoid(logits[0]))**2)).item()==pytest.approx(plain[0].item())

def test_v3_train_batch_runs_end_to_end_with_finite_losses():
    torch.manual_seed(5);learner=DoubleDQN(v3_config(batch_size=8,n_step=1,learning_rate=.001,target_update_interval=4));replay=ReplayBuffer(256)
    first=CandidateOption(CandidateKind.TRY_SELECTED,-1,0,3,0);second=CandidateOption(CandidateKind.DUMP)
    for episode in range(40):
        positive=entry(0,.2,episode=episode,terminal=True,candidate=first);positive.placement_label=1;replay.add(positive)
        negative=entry(0,-.01,episode=100+episode,terminal=True,candidate=second);negative.placement_label=0;replay.add(negative)
    for update in range(6):
        metrics=learner.train_batch(replay.sample_mixture(8,1,.9,True,random.Random(update),.25,.25))
        assert all(np.isfinite(metrics[key]) for key in ("td_loss","q_mean","q_min","q_max","gradient_norm"))
    assert learner.updates==6

def test_v3_deployed_selection_restricts_to_proposal_and_is_deterministic():
    torch.manual_seed(11);learner=DoubleDQN(v3_config());learner.online.eval();s=state();history=(event(3),)
    candidates=tuple(CandidateOption(CandidateKind.TRY,9,0,t,a) for t in range(6) for a in range(4))+(CandidateOption(CandidateKind.WAIT,duration=1),)
    first=select(learner,[s],[history],[candidates],[0.],random.Random(1),True)[0]
    second=select(learner,[s],[history],[candidates],[0.],random.Random(2),True)[0]
    assert first==second and first in candidates

def v4_config(**overrides):
    return AI007Config(architecture="candidate_double_dqn_v4",hidden_dim=32,attention_layers=1,**overrides)

def test_v4_config_resolves_joint_defaults_and_is_idempotent():
    from dataclasses import asdict
    config=v4_config().validate()
    assert config.twin_critics and not config.factorized_scoring
    assert config.acceptance_proposal==12 and config.acceptance_focal_gamma==2.0 and config.auxiliary_loss_weight==1.0 and config.wait_penalty==.05
    assert asdict(AI007Config(**asdict(config)).validate())==asdict(config)
    with pytest.raises(ValueError):v4_config(factorized_scoring=True).validate()
    with pytest.raises(ValueError):AI007Config(architecture="candidate_double_dqn_v2",rejection_history_features=True).validate()

def test_v4_uses_joint_twin_heads_and_gradients_flow():
    torch.manual_seed(4);model=CandidateQNetwork(v4_config());keys=set(model.state_dict())
    assert any(k.startswith("q_joint.") for k in keys) and any(k.startswith("q_joint_b.") for k in keys)
    assert not any("q_terms" in k for k in keys) and not any(k.startswith("q_head") for k in keys)
    candidates=(CandidateOption(CandidateKind.TRY_SELECTED,-1,0,3,0),CandidateOption(CandidateKind.DUMP),CandidateOption(CandidateKind.WAIT,duration=1))
    encoded=model.encode_states([state()],[()])
    q_a,q_b,acceptance,_=model.score_encoded_both(encoded,[state()],[candidates])
    q_twin,_,_=model.score_encoded(encoded,[state()],[candidates],twin=True)
    assert torch.allclose(q_twin,torch.minimum(q_a,q_b)) and q_a.shape==(3,) and torch.isfinite(q_a).all() and torch.isfinite(acceptance).all()
    (q_a.sum()+q_b.sum()+acceptance.sum()).backward()
    for name in ("q_joint","q_joint_b"):
        params=[p for k,p in model.named_parameters() if k.startswith(name)]
        assert params and all(p.grad is not None and torch.isfinite(p.grad).all() for p in params)

def test_v4_train_batch_and_deployed_proposal_are_end_to_end():
    torch.manual_seed(9);learner=DoubleDQN(v4_config(batch_size=8,n_step=1,learning_rate=.001,target_update_interval=4));replay=ReplayBuffer(256)
    first=CandidateOption(CandidateKind.TRY_SELECTED,-1,0,3,0);second=CandidateOption(CandidateKind.DUMP)
    for episode in range(40):
        positive=entry(0,.2,episode=episode,terminal=True,candidate=first);positive.placement_label=1;replay.add(positive)
        negative=entry(0,-.01,episode=100+episode,terminal=True,candidate=second);negative.placement_label=0;replay.add(negative)
    for update in range(4):
        metrics=learner.train_batch(replay.sample_mixture(8,1,.9,True,random.Random(update),.25,.25))
        assert all(np.isfinite(metrics[key]) for key in ("td_loss","q_mean","q_min","q_max","gradient_norm"))
    learner.online.eval();s=state();history=(event(3),)
    candidates=tuple(CandidateOption(CandidateKind.TRY,9,0,t,a) for t in range(6) for a in range(4))+(CandidateOption(CandidateKind.WAIT,duration=1),)
    with torch.no_grad():_,acceptance,_=learner.online([s],[history],[candidates])
    keep=set(propose_indices(acceptance,candidates,learner.config.acceptance_proposal))
    first_pick=select(learner,[s],[history],[candidates],[0.],random.Random(1),True)[0]
    second_pick=select(learner,[s],[history],[candidates],[0.],random.Random(2),True)[0]
    assert first_pick==second_pick and candidates.index(first_pick) in keep

def test_observable_rejection_history_features_are_candidate_local_and_optional():
    from origamo_ai.ai007 import build_rejection_index,candidate_rejection_features
    candidate=CandidateOption(CandidateKind.TRY,9,0,3,0);index=build_rejection_index((event(3),))
    features=candidate_rejection_features(index,state(),candidate)
    assert features[0]==pytest.approx(.125) and features[1]==pytest.approx(.125)
    assert features[2]==pytest.approx(.125) and features[3]==pytest.approx(.125)
    assert features[4]==1. and features[5]==0.
    assert candidate_rejection_features(None,state(),candidate)==[0.]*6
    assert candidate_rejection_features(index,state(),CandidateOption(CandidateKind.WAIT,duration=1))==[0.]*6
    plain=CandidateQNetwork(v3_config());rich=CandidateQNetwork(v3_config(rejection_history_features=True))
    assert rich.candidate_encoder[0].in_features==plain.candidate_encoder[0].in_features+6
    assert rich.q_terms["numeric"][0].in_features==plain.q_terms["numeric"][0].in_features+6
    v4=CandidateQNetwork(v4_config(rejection_history_features=True));encoded=v4.encode_states([state()],[(event(3),)])
    _,_,parts=v4.candidate_features(encoded,[state()],[(candidate,)])
    assert torch.allclose(parts["numeric"][0,-6:],torch.tensor([.125,.125,.125,.125,1.,0.]))
    q,acceptance,_=v4([state()],[(event(3),)],[(candidate,)])
    assert torch.isfinite(q).all() and torch.isfinite(acceptance).all()

def test_batched_proposal_bootstrap_matches_legacy_per_sample_reference():
    # Stage 0 throughput refactor: the batched bootstrap must reproduce the
    # historical per-sample semantics (per-chunk proposal, online-first argmax,
    # clipped target evaluation, strict-improvement max) to floating tolerance.
    from origamo_ai.candidate_options import enumerate_candidates
    def legacy_bootstraps(learner,samples):
        device=learner.device;out=[]
        next_states=[x[3] for x in samples];next_hist=[x[4] for x in samples]
        with torch.no_grad():
            learner.online.eval();learner.target.eval()
            online_encoded=learner.online.encode_states(next_states,next_hist);target_encoded=learner.target.encode_states(next_states,next_hist)
            for i,(next_state,_) in enumerate(zip(next_states,next_hist)):
                choices=enumerate_candidates(next_state)
                if bool(samples[i][5]) or not choices:out.append(torch.zeros((),device=device));continue
                best_online=None;best_target=None
                for start in range(0,len(choices),learner.config.candidate_chunk_size):
                    chunk=choices[start:start+learner.config.candidate_chunk_size]
                    online_a,_,online_accept,_=learner.online.score_encoded_both(learner.online.slice_encoded(online_encoded,i),[next_state],[chunk])
                    target_a,target_b,_,_=learner.target.score_encoded_both(learner.target.slice_encoded(target_encoded,i),[next_state],[chunk])
                    selection=online_a
                    if learner.config.acceptance_proposal>0:
                        keep=propose_indices(online_accept,chunk,learner.config.acceptance_proposal)
                        allowed=torch.full_like(selection,float("-inf"));allowed[keep]=selection[keep];selection=allowed
                    local=int(torch.argmax(selection));value=torch.minimum(target_a,target_b)[local]
                    if best_online is None or selection[local]>best_online:best_online=selection[local];best_target=value
                out.append(best_target)
            learner.online.train()
        return torch.stack(out)
    config=v3_config(batch_size=8,n_step=1,target_update_interval=1000,bootstrap_enumeration_cache=0,candidate_chunk_size=8)
    torch.manual_seed(7);learner=DoubleDQN(config);replay=ReplayBuffer(512)
    first=CandidateOption(CandidateKind.TRY_SELECTED,-1,0,3,0);second=CandidateOption(CandidateKind.DUMP)
    for sequence in range(6):
        replay.add(entry(sequence,.1 if sequence%3==0 else -.01,episode=10,environment=sequence%3,candidate=first if sequence%2 else second))
    replay.add(entry(20,.05,episode=10,environment=0,candidate=first,terminal=True))  # zero-bootstrap path
    replay.add(entry(3,.05,episode=11,environment=1,candidate=second))  # same next-state as environment 0 sequence 3
    # Deterministic batch straight from the buffer (a mixture draw cannot guarantee
    # the duplicate/terminal structure this equivalence test must exercise).
    samples=[(row,row.reward,row.elapsed_ticks,row.next_state,row.next_history,row.terminated or row.truncated,1.0) for row in replay.ordered()]
    assert any(bool(x[5]) for x in samples) and len({(x[3],x[4]) for x in samples})<len(samples)
    batched,stats=learner._proposal_bootstraps(samples)
    reference=legacy_bootstraps(learner,samples)
    assert torch.allclose(batched,reference,rtol=1e-4,atol=1e-5)
    assert stats["q_within_state_std"]>0 and 0<=stats["positive_weight_mass_share"]<=1
    assert "executed_action_rank_median" not in stats  # no replay handle -> no rank stats

def test_candidate_cache_memoizes_evicts_and_disabled():
    from origamo_ai.ai007 import CandidateCache
    from origamo_ai.candidate_options import enumerate_candidates
    plain=enumerate_candidates(state(4))
    cache=CandidateCache(1000)
    a=cache.get(state(4));b=cache.get(state(4))
    assert a==plain and a is b  # second call returns the memoized object
    assert cache.hits==1 and cache.misses==1
    for tick in range(60):cache.get(state(tick))  # each distinct state costs ~22 candidates -> eviction engages
    assert cache._used<=1000+max(len(enumerate_candidates(state(tick))) for tick in range(60))
    assert len(cache._store)<=1000//len(plain)
    off=CandidateCache(0)
    assert off.get(state(4))==plain and off.get(state(4)) is not plain  # disabled = no memo

def test_replay_weight_modes_and_stratum_cap():
    replay=ReplayBuffer(64)
    for sequence in range(60):
        replay.add(entry(sequence,.1 if sequence<2 else -.01,episode=5,candidate=CandidateOption(CandidateKind.TRY,9,0,3,0)))
    # Same rng stream -> same sampled entries; only the weight law changes.
    exact=replay.sample_mixture(40,1,.9,True,random.Random(3),.25,.25)
    flat=replay.sample_mixture(40,1,.9,True,random.Random(3),.25,.25,weight_mode="unweighted")
    assert [x[0].generation for x in exact]==[x[0].generation for x in flat]
    assert all(x[6]==1.0 for x in flat)
    positives=[x for x in exact if x[0].reward>0]
    assert positives and all(x[6]<1.0 for x in positives)  # exact IPW dilutes oversampled positives (C4)
    capped=replay.sample_mixture(40,1,.9,True,random.Random(3),.5,.0,stratum_cap=True)
    assert sum(1 for x in capped if x[0].reward>0)<=6  # a 2-entry pool cannot own half of every batch
    uncapped=replay.sample_mixture(40,1,.9,True,random.Random(3),.5,.0)
    assert sum(1 for x in uncapped if x[0].reward>0)>6

def test_within_state_rank_telemetry_with_replay_handle():
    config=v3_config(batch_size=8,n_step=1,target_update_interval=1000)
    torch.manual_seed(3);learner=DoubleDQN(config);replay=ReplayBuffer(64)
    first=CandidateOption(CandidateKind.TRY,9,0,3,0)  # present in every enumerated next-state set
    for sequence in range(4):replay.add(entry(sequence,.05,episode=7,candidate=first))
    samples=replay.sample_mixture(4,1,.9,True,random.Random(0),.25,.25)
    metrics=learner.train_batch(samples,replay=replay)
    assert metrics["executed_action_count"]>0
    assert metrics["executed_action_rank_median"]>=1
    assert 0<=metrics["executed_action_in_proposal_fraction"]<=1
    assert 0<=metrics["executed_action_top4_fraction"]<=1
    assert metrics["acceptance_action_rank_median"]>=1

def test_stage0_config_fields_validate_roundtrip_and_normalize():
    from dataclasses import asdict
    import json as _json
    with pytest.raises(ValueError):AI007Config(updates_per_iteration=0).validate()
    with pytest.raises(ValueError):AI007Config(replay_weight_mode="magic").validate()
    with pytest.raises(ValueError):AI007Config(bootstrap_enumeration_cache=-1).validate()
    config=AI007Config(episode_ticks_by_level={"62":9000,0:6500},updates_per_iteration=4,replay_weight_mode="unweighted",replay_stratum_cap=True)
    config.validate()
    assert config.episode_ticks_by_level=={62:9000,0:6500}  # JSON string keys normalize to ints
    assert asdict(AI007Config(**_json.loads(_json.dumps(asdict(config)))).validate())==asdict(config)  # idempotent roundtrip
    with pytest.raises(ValueError):AI007Config(episode_ticks_by_level={62:0}).validate()

def test_episode_tick_helpers():
    from origamo_ai.ai007_train import instance_max_ticks,parse_episode_ticks
    assert parse_episode_ticks("62=6000,0=9000")=={62:6000,0:9000}
    assert parse_episode_ticks("")=={} and parse_episode_ticks(" 62=5000 ")=={62:5000}
    config=AI007Config(max_episode_ticks=5000,episode_ticks_by_level={62:9000})
    ticks=instance_max_ticks(config,np.asarray([62,0,14],dtype=np.uint32))
    assert ticks.tolist()==[9000,5000,5000]

@pytest.mark.skipif(not (Path(__file__).resolve().parents[3]/"cpp"/"simulator"/("origamo_sim_native.dll" if __import__("sys").platform=="win32" else "liborigamo_sim_native.so")).exists(),reason="native simulator unavailable")
def test_run_integration_new_knobs_checkpoint_and_telemetry(tmp_path,data_dir):
    # Small native smoke (engineering validation, not learning evidence): per-level
    # tick budgets terminate episodes, updates_per_iteration multiplies gradient steps,
    # interim checkpoints are committed, and the Stage 0 telemetry fields appear.
    from origamo_ai.ai007_train import run
    root=tmp_path/"model"
    config=AI007Config(architecture="candidate_double_dqn_v3",hidden_dim=32,attention_layers=1,batch_size=16,warmup_options=16,n_step=1,
                       training_levels=[104],evaluation_levels=[104],max_episode_ticks=40,episode_ticks_by_level={104:40},
                       updates_per_iteration=2,replay_weight_mode="unweighted",replay_stratum_cap=True,
                       checkpoint_interval_options=20,telemetry_interval_options=20,extraction="softmax",extraction_temperature=.1)
    initialize(root,config)
    summary=run(root,str(data_dir),"cpu",2,1,40,seed=1)
    assert summary["options"]==40 and summary["episodes"]>=1
    assert summary["updates"]>=2  # multiple updates per rollout iteration executed
    rows=[json.loads(line) for line in (root/"info"/"training_metrics.jsonl").read_text().splitlines() if line.strip()]
    assert rows and all("updates_per_option" in row for row in rows)
    last=rows[-1]
    assert last["updates_per_option"]>0.2 and 0<=last["enumeration_cache_hit_fraction"]<=1
    snapshots=list((root/"checkpoints"/"snapshots").glob("*.pt"))
    assert len(snapshots)>=2  # checkpoint at 20 and 40 options, not only at arm end
    assert int(json.loads((root/"info"/"status.json").read_text())["options"])==40

