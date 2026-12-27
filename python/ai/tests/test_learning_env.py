import numpy as np
import pytest
from pathlib import Path
from origamo_ai import (LearningEnvironment, SemanticActionKind, SemanticOutcome,
                        Difficulty, EpisodeStatus, compute_rewards)

def action(kind,index=0,parameter=0): return np.array([[kind,index,parameter]],np.int32)

def test_complete_board_and_conveyor_observation(data_dir,library_path):
    with LearningEnvironment(4,2,data_dir=data_dir,library_path=library_path) as env:
        obs=env.reset([1,2,3,4],[0,14,38,90],[0,1,2,0],1000); raw=env.sim.observe()
        for i,row in enumerate(raw.instance_info):
            records=raw.targets[int(row['target_offset']):int(row['target_offset']+row['target_count'])]
            records=records[records['variant']!=0xffff]
            visible=obs.board[i,obs.board_mask[i]]
            assert np.array_equal(visible[:,0],records['object_id'])
            assert np.array_equal(visible[:,1:7],np.column_stack([records[n] for n in ('x','y','kind','state','group','variant')]))
        before=obs.conveyor.copy(); transition=env.step(np.tile(action(SemanticActionKind.WAIT,0,0),(4,1)))
        assert np.any(transition.observations.conveyor[:,:,3]!=before[:,:,3])
        assert {'rng','countdown','queued_type'}.isdisjoint(obs.__dataclass_fields__)

def test_semantic_pick_rotate_place_dump_and_wait(data_dir,library_path):
    with LearningEnvironment(1,1,data_dir=data_dir,library_path=library_path) as env:
        obs=env.reset(5,0,Difficulty.EASY,2000); picked=obs.conveyor[0,0].copy()
        t=env.step(action(SemanticActionKind.PICK,0)); assert t.outcomes[0]==SemanticOutcome.PICKED
        assert t.observations.selected[0,0] and t.observations.selected[0,1]==picked[1]
        orientation=int(t.observations.selected[0,2]);t=env.step(action(SemanticActionKind.ROTATE));assert t.observations.selected[0,2]==(orientation+1)%4
        # A structurally valid but wrong anchor remains a real rejected attempt.
        t=env.step(action(SemanticActionKind.PLACE,0,0)); assert t.outcomes[0] in (SemanticOutcome.PLACEMENT_REJECTED,SemanticOutcome.PLACEMENT_ACCEPTED)
        if t.observations.selected[0,0]:
            t=env.step(action(SemanticActionKind.DUMP));assert t.outcomes[0]==SemanticOutcome.DUMP_STARTED
            assert t.observations.dump_mask[0].any(); x=int(t.observations.dump[0,0,3])
            t=env.step(action(SemanticActionKind.PICK,0));assert t.outcomes[0]==SemanticOutcome.PICKED
            blocked=env.step(action(SemanticActionKind.DUMP));assert blocked.outcomes[0]==SemanticOutcome.DUMP_BLOCKED and blocked.observations.selected[0,0]
            t=env.step(action(SemanticActionKind.WAIT,0,3));assert int(t.results[0]['ticks_executed'])>=64;assert int(t.observations.dump[0,0,3])>x
            while t.observations.dump_mask[0].any() and t.results[0]['status']==EpisodeStatus.IN_PROGRESS:
                t=env.step(action(SemanticActionKind.WAIT,0,3))
            assert not t.observations.dump_mask[0].any() and t.observations.global_state[0,2]==1

def test_known_accepted_and_rejected_placement(data_dir,library_path):
    with LearningEnvironment(1,1,data_dir=data_dir,library_path=library_path) as env:
        env.reset(5,0,Difficulty.EASY,100)
        env.step(action(SemanticActionKind.PICK,0)); accepted=env.step(action(SemanticActionKind.PLACE,0,1))
        assert accepted.outcomes[0]==SemanticOutcome.PLACEMENT_ACCEPTED and accepted.rewards[0]>0
        env.reset(5,0,Difficulty.EASY,100);env.step(action(SemanticActionKind.PICK,0));rejected=env.step(action(SemanticActionKind.PLACE,0,0))
        assert rejected.outcomes[0]==SemanticOutcome.PLACEMENT_REJECTED and rejected.rewards[0]==0

def test_reward_formula_only_progress_and_one_victory():
    assert np.array_equal(compute_rewards([.25,.5],[.25,.25],[False,False]),[0.,-.25])
    assert np.array_equal(compute_rewards([.75],[1.],[True]),[5.25])
    assert np.array_equal(compute_rewards([1.],[1.],[False]),[0.])

def test_genuine_semantic_victory_and_one_time_bonus(data_dir,library_path):
    fixture=Path(__file__).resolve().parents[1]/'fixtures/level0_seed5.semantic'
    actions=np.array([list(map(int,line.split())) for line in fixture.read_text().splitlines() if line and line[0].isdigit()],np.int32)
    with LearningEnvironment(1,1,data_dir=data_dir,library_path=library_path) as env:
        env.reset(5,0,Difficulty.EASY,6000); total=0.0
        for row in actions: transition=env.step(row[None,:]); total+=float(transition.rewards[0])
        assert transition.results[0]['status']==EpisodeStatus.COMPLETED
        assert transition.results[0]['completion_ticks']==4903 and env.progress(transition.observations)[0]==1.0
        assert total==pytest.approx(6.0)  # progress 0->1 plus one 5-point victory bonus
        again=env.step(action(SemanticActionKind.WAIT,0,0)); assert again.rewards[0]==0

def test_semantic_parallel_determinism(data_dir,library_path):
    def run(workers):
        with LearningEnvironment(8,workers,data_dir=data_dir,library_path=library_path) as env:
            observation=env.reset(np.arange(8,dtype=np.uint32)+100,np.array([0,14,38,90,0,14,38,90],np.uint32),np.arange(8,dtype=np.uint8)%3,500)
            rewards=[]
            for tick in range(24):
                actions=np.zeros((8,3),np.int32); holding=observation.selected[:,0].astype(bool); live=observation.global_state[:,4]==EpisodeStatus.IN_PROGRESS
                actions[holding,0]=SemanticActionKind.ROTATE
                canpick=~holding&live&observation.conveyor_mask.any(axis=1);actions[canpick,0]=SemanticActionKind.PICK;actions[canpick,1]=observation.conveyor_mask[canpick].argmax(axis=1)
                actions[~holding&live&~canpick,0]=SemanticActionKind.WAIT
                actions[~live,0]=SemanticActionKind.WAIT
                transition=env.step(actions);observation=transition.observations;rewards.append(transition.rewards.copy())
            return observation.board.copy(),observation.conveyor.copy(),observation.global_state.copy(),np.array(rewards),env.sim.results().copy()
    baseline=run(1)
    for workers in (2,4):
        for left,right in zip(baseline,run(workers)):assert np.array_equal(left,right)


def test_semantic_pick_respects_visible_screen_boundary(data_dir,library_path):
    """Native semantic PICK must not click belt pieces at x >= 640."""
    from origamo_ai.native import SEMANTIC_ACTION_DTYPE
    from origamo_ai import SimulatorBatch, SemanticOutcome, Difficulty

    with SimulatorBatch(1,1,data_dir=data_dir,library_path=library_path) as sim:
        # Level 0 soon spawns a conveyor object beyond the 640x400 viewport.
        sim.reset(0,5,Difficulty.EASY,1000)
        def piece():
            raw=sim.observe()
            row=raw.instance_info[0]
            items=raw.pieces[int(row["piece_offset"]):int(row["piece_offset"]+row["piece_count"])]
            return items

        # Reset fills the visible belt first. Advance until the next genuine
        # spawn exists beyond the viewport, rather than assuming reset timing.
        offscreen=np.empty(0,dtype=piece().dtype)
        for _ in range(32):
            candidates=piece()
            offscreen=candidates[(candidates["area"]==0)&(candidates["x"]>=640)]
            if len(offscreen): break
            sim.advance(1)
        assert len(offscreen), "expected a newly spawned off-screen conveyor piece"
        object_id=int(offscreen[0]["object_id"])
        native=np.zeros(1,dtype=SEMANTIC_ACTION_DTYPE)
        native["kind"]=0  # PICK
        native["object_id"]=object_id

        result=sim.semantic_step(native)
        assert int(result[0]["outcome"])==SemanticOutcome.INVALID
        assert not sim.observe().instance_info[0]["selected_active"]

        # Advance until the exact same piece is inside the playable viewport.
        # It must then become selectable through a genuine on-screen hit.
        for _ in range(32):
            candidates=piece()
            matches=candidates[candidates["object_id"]==object_id]
            assert len(matches)==1
            if int(matches[0]["x"])<640:
                break
            sim.advance(1)
        else:
            pytest.fail("the off-screen piece never entered the viewport")

        result=sim.semantic_step(native)
        assert int(result[0]["outcome"])==SemanticOutcome.PICKED
        assert sim.observe().instance_info[0]["selected_active"]
