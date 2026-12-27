import json
from pathlib import Path
import numpy as np
import pytest
from origamo_ai.candidate_options import (
    CandidateKind, CandidateOption, CandidateOptionEnvironment,
    OptionOutcome, discount_primitive_rewards, enumerate_candidates,
    option_reward, visible_state,
)
from origamo_ai.learning_env import SemanticActionKind, SemanticOutcome
from origamo_ai.learning_env import LearningEnvironment


def test_candidate_enumeration_is_stable_and_serializable(data_dir,library_path):
    with CandidateOptionEnvironment(1,data_dir=data_dir,library_path=library_path) as env:
        observation=env.reset(5,0,0)
        first=enumerate_candidates(observation);second=enumerate_candidates(visible_state(observation,0))
        assert first==second and len(first)==len({candidate.key() for candidate in first})
        assert [candidate.kind for candidate in first[-4:]]==[CandidateKind.WAIT]*4
        candidate=first[0]
        assert CandidateOption.from_dict(json.loads(json.dumps(candidate.to_dict())))==candidate


def test_try_records_real_primitives_and_rejection(data_dir,library_path):
    with CandidateOptionEnvironment(1,data_dir=data_dir,library_path=library_path) as env:
        observation=env.reset(5,0,0)
        piece=int(observation.conveyor[0,0,0]);target=int(observation.board[0,0,0])
        result=env.execute([CandidateOption(CandidateKind.TRY,piece,0,target,0)])[0]
        assert [record.kind for record in result.primitive_actions]==[SemanticActionKind.PICK,SemanticActionKind.PLACE]
        assert result.option_outcome in (OptionOutcome.PLACEMENT_ACCEPTED,OptionOutcome.PLACEMENT_REJECTED)
        assert result.elapsed_ticks_total==2 and not result.aborted
        assert len(env.history(0))==1


def test_rotation_abort_and_history_reset(data_dir,library_path):
    with CandidateOptionEnvironment(1,data_dir=data_dir,library_path=library_path) as env:
        observation=env.reset(5,0,0,max_ticks=2)
        piece=int(observation.conveyor[0,0,0]);target=int(observation.board[0,0,0])
        result=env.execute([CandidateOption(CandidateKind.TRY,piece,2,target,0)])[0]
        assert result.truncated and result.aborted
        assert result.abort_reason=="episode_ended_during_option"
        assert [record.kind for record in result.primitive_actions]==[SemanticActionKind.PICK,SemanticActionKind.ROTATE]
        env.reset(5,0,0);assert env.history(0)==()


def test_selected_execution_does_not_advance_other_lane(data_dir,library_path):
    with CandidateOptionEnvironment(2,data_dir=data_dir,library_path=library_path) as env:
        observation=env.reset([5,6],[0,0],[0,0])
        piece=int(observation.conveyor[0,0,0])
        results=env.execute([CandidateOption(CandidateKind.PICK_ONLY,piece),CandidateOption(CandidateKind.WAIT,duration=64)])
        assert results[0].elapsed_ticks_total==1 and results[1].elapsed_ticks_total==64
        assert results[0].end_observation.ticks==1 and results[1].end_observation.ticks==64


def test_dump_blocking_and_missing_piece_abort(data_dir,library_path):
    with CandidateOptionEnvironment(1,data_dir=data_dir,library_path=library_path) as env:
        observation=env.reset(5,0,0)
        missing=env.execute([CandidateOption(CandidateKind.PICK_ONLY,999999)])[0]
        assert missing.aborted and missing.primitive_actions==()
        piece=int(observation.conveyor[0,0,0])
        dumped=env.execute([CandidateOption(CandidateKind.PICK_DUMP,piece)])[0]
        assert dumped.option_outcome==OptionOutcome.DUMP_STARTED
        observation=env.observation;piece=int(observation.conveyor[0,0,0])
        blocked=env.execute([CandidateOption(CandidateKind.PICK_DUMP,piece)])[0]
        assert blocked.option_outcome==OptionOutcome.DUMP_BLOCKED and not blocked.aborted


def test_tick_discount_has_hand_calculated_convention():
    assert discount_primitive_rewards([1.,2.,3.],[2,4,1],.5)==1+2*.5**2+3*.5**6
    assert discount_primitive_rewards([],[],.9)==0


def test_wait_is_valid_with_and_without_selected_piece(data_dir,library_path):
    with CandidateOptionEnvironment(1,data_dir=data_dir,library_path=library_path) as env:
        observation=env.reset(5,0,0);first=env.execute([CandidateOption(CandidateKind.WAIT,duration=4)])[0]
        assert not first.aborted and first.elapsed_ticks_total==4
        piece=int(env.observation.conveyor[0,0,0]);env.execute([CandidateOption(CandidateKind.PICK_ONLY,piece)])
        held=env.execute([CandidateOption(CandidateKind.WAIT,duration=16)])[0]
        assert not held.aborted and held.elapsed_ticks_total==16 and held.end_observation.selected_active


def test_history_records_target_identity_position_and_native_outcome(data_dir,library_path):
    with CandidateOptionEnvironment(1,data_dir=data_dir,library_path=library_path) as env:
        observation=env.reset(5,0,0);piece=int(observation.conveyor[0,0,0]);target=tuple(map(int,observation.board[0,0]))
        transition=env.execute([CandidateOption(CandidateKind.TRY,piece,0,target[0],0)])[0];event=transition.history_event
        assert (event.target_id,event.target_x,event.target_y)==target[:3]
        assert (event.target_kind,event.target_state,event.target_group,event.target_variant)==(target[3],target[4],target[5],target[6])
        assert event.native_outcome==transition.primitive_actions[-1].outcome


def test_configurable_late_victory_reward():
    from types import SimpleNamespace
    from origamo_ai.candidate_options import PrimitiveActionRecord
    primitives=(PrimitiveActionRecord(0,1,0,1,0,1,1,0,0,False),PrimitiveActionRecord(1,-1,0,2,1,2,1,0,0,False),PrimitiveActionRecord(2,3,0,3,2,3,1,6,1,True))
    transition=SimpleNamespace(primitive_actions=primitives,discounted_reward=0,terminated=True,truncated=False,native_terminal_reason=1,elapsed_ticks_total=3,progress_before=0.,progress_after=1.)
    assert option_reward(transition,"existing",.5,10,1)==.5**2*11
    assert option_reward(transition,"terminal_potential",.5,10,2)==.5**2*10+.5**3*2
    failure=SimpleNamespace(primitive_actions=(),discounted_reward=0,terminated=True,truncated=False,native_terminal_reason=2,elapsed_ticks_total=0,progress_before=.5,progress_after=.5)
    truncation=SimpleNamespace(primitive_actions=(),discounted_reward=0,terminated=False,truncated=True,native_terminal_reason=3,elapsed_ticks_total=0,progress_before=.5,progress_after=.5)
    # Terminal failure must not erase accumulated progress (the potential is kept).
    assert option_reward(failure,"terminal_potential",.5,10,2)==0
    assert option_reward(truncation,"terminal_potential",.5,10,2)==0
    assert option_reward(truncation,"terminal_potential",.5,10,2,truncate_as_terminal=True)==0
    assert option_reward(failure,"existing",.5,10,2)==0
    # Making real progress on a live state must yield a strictly positive reward,
    # otherwise the shaping cancels exactly and idling becomes optimal.
    progress=SimpleNamespace(primitive_actions=(),discounted_reward=0,terminated=False,truncated=False,native_terminal_reason=0,elapsed_ticks_total=1,progress_before=0.,progress_after=.5)
    assert option_reward(progress,"terminal_potential",.5,10,1)>0
    timed=SimpleNamespace(primitive_actions=(),discounted_reward=0,terminated=False,truncated=False,native_terminal_reason=0,elapsed_ticks_total=3,progress_before=0,progress_after=0)
    assert option_reward(timed,"existing",.5,10,2,False,-.1)==pytest.approx(-.175)
    idle=SimpleNamespace(primitive_actions=(),discounted_reward=0,terminated=False,truncated=False,native_terminal_reason=0,elapsed_ticks_total=4,progress_before=0.,progress_after=0.,candidate=CandidateOption(CandidateKind.WAIT,duration=4))
    attempt=SimpleNamespace(primitive_actions=(),discounted_reward=0,terminated=False,truncated=False,native_terminal_reason=0,elapsed_ticks_total=4,progress_before=0.,progress_after=0.,candidate=CandidateOption(CandidateKind.TRY,9,0,3,0))
    baseline=option_reward(idle,"terminal_potential",.5,10,1,False,0.)
    assert option_reward(idle,"terminal_potential",.5,10,1,False,0.,.25)==pytest.approx(baseline-.25)
    assert option_reward(attempt,"terminal_potential",.5,10,1,False,0.,.25)==pytest.approx(baseline)
    assert option_reward(idle,"existing",.5,10,1,False,0.,.25)==pytest.approx(option_reward(idle,"existing",.5,10,1,False,0.)-.25)


def test_level_zero_victory_fixture_is_losslessly_optionized(data_dir,library_path):
    fixture=Path(__file__).parents[1]/"fixtures"/"level0_seed5.semantic"
    actions=[tuple(map(int,line.split())) for line in fixture.read_text().splitlines() if line[:1].isdigit()]
    with CandidateOptionEnvironment(1,data_dir=data_dir,library_path=library_path) as env, LearningEnvironment(1,data_dir=data_dir,library_path=library_path) as baseline:
        env.reset(5,0,0);baseline.reset(5,0,0);executed=[];offset=0
        while offset<len(actions):
            kind,index,parameter=actions[offset]
            if kind==SemanticActionKind.PICK:
                piece=int(env.observation.conveyor[0,index,0]);rotations=0;cursor=offset+1
                while actions[cursor][0]==SemanticActionKind.ROTATE:rotations+=1;cursor+=1
                assert actions[cursor][0]==SemanticActionKind.PLACE
                target_slot,anchor=actions[cursor][1:];target=int(env.observation.board[0,target_slot,0])
                option=CandidateOption(CandidateKind.TRY,piece,rotations,target,anchor);offset=cursor+1
            elif kind==SemanticActionKind.DUMP:
                option=CandidateOption(CandidateKind.DUMP);offset+=1
            else:
                assert kind==SemanticActionKind.WAIT
                option=CandidateOption(CandidateKind.WAIT,duration=(1,4,16,64)[parameter]);offset+=1
            transition=env.execute([option])[0]
            expected=[]
            for primitive in actions[offset-len(transition.primitive_actions):offset]:
                before=baseline._observation;kind,index,parameter=primitive
                object_id=int(before.conveyor[0,index,0]) if kind==SemanticActionKind.PICK else int(before.board[0,index,0]) if kind==SemanticActionKind.PLACE else -1
                resolved_parameter=(1,4,16,64)[parameter] if kind==SemanticActionKind.WAIT else parameter if kind==SemanticActionKind.PLACE else 0
                tick_before=int(before.global_state[0,3]);step=baseline.step(np.asarray([primitive],np.int32));tick_after=int(step.observations.global_state[0,3])
                expected.append((kind,object_id,resolved_parameter,int(step.outcomes[0]),tick_after-tick_before))
            actual=[(r.kind,r.object_id,r.parameter,r.outcome,r.elapsed_ticks) for r in transition.primitive_actions]
            assert actual==expected
            assert np.array_equal(env.observation.board,baseline._observation.board)
            assert np.array_equal(env.observation.board_mask,baseline._observation.board_mask)
            executed.extend((record.kind,record.outcome) for record in transition.primitive_actions)
            assert not transition.aborted
        result=env.env.sim.results()[0];baseline_result=baseline.sim.results()[0]
        assert np.array_equal(np.asarray([result]),np.asarray([baseline_result]))
        assert result["success"] and result["completion_ticks"]==4903
        assert len(executed)==len(actions)

def test_authentic_collapse_detector_tracks_candidate_and_effective_repetition(data_dir,library_path):
    from collections import Counter
    from origamo_ai.ai007_diagnostics import effective_placement_key
    with CandidateOptionEnvironment(1,data_dir=data_dir,library_path=library_path) as env:
        state0=visible_state(env.reset(4000000000,62,0),0);piece=state0.conveyor[0][0]
        env.execute([CandidateOption(CandidateKind.PICK_ONLY,piece)]);keys=[];effective=Counter();rejected=0
        for _ in range(8):
            current=visible_state(env.observation,0);candidate=next(c for c in enumerate_candidates(current) if c.kind==CandidateKind.TRY_SELECTED and c.rotation_delta==3)
            keys.append(candidate.key());effective[effective_placement_key(current,candidate)]+=1;transition=env.execute([candidate])[0];rejected+=transition.placement_rejected
            if not transition.placement_rejected:break
        assert rejected>=4 and max(Counter(keys).values())>=4 and max(effective.values())>=2
