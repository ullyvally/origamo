import numpy as np
import pytest
from origamo_ai import SimulatorBatch, Resources, Difficulty, EpisodeStatus, generate_level

def test_reset_step_selective_and_terminal(data_dir,library_path):
    with SimulatorBatch(4,2,data_dir=data_dir,library_path=library_path) as sim:
        assert sim.instance_count==4 and sim.worker_count==2
        sim.reset(np.array([0,14,38,90],dtype=np.uint32),np.array([5,6,7,8],dtype=np.uint32),
                  np.array([1,0,2,1],dtype=np.uint8),max_ticks=3)
        initial=sim.results()
        assert np.array_equal(initial['seed'],[5,6,7,8]) and np.array_equal(initial['difficulty'],[1,0,2,1])
        actions=np.zeros((4,3),dtype=np.int32)
        sim.step(actions); before=sim.observe(); untouched=before.instance_info[1].copy()
        begin=int(untouched['target_offset']); end=begin+int(untouched['target_count']); untouched_targets=before.targets[begin:end].copy()
        ids=np.array([0,2],dtype=np.uint32)
        sim.reset_selected(ids,[1,2],[50,60],[0,2],10)
        after=sim.observe()
        assert after.instance_info[1]['level']==untouched['level'] and after.instance_info[1]['ticks']==untouched['ticks']
        begin=int(after.instance_info[1]['target_offset']); end=begin+int(after.instance_info[1]['target_count'])
        assert np.array_equal(after.targets[begin:end],untouched_targets)
        assert list(after.instance_info[[0,2]]["ticks"])==[0,0]
        sim.advance(20); results=sim.results()
        assert results[0]["status"]==EpisodeStatus.TRUNCATED
        assert not results[0]["completion_ticks_valid"]
        frozen=sim.observe().instance_info.copy(); sim.advance(20)
        assert np.array_equal(frozen,sim.observe().instance_info)

def test_cleanup_and_errors(data_dir,library_path):
    sim=SimulatorBatch(2,1,data_dir=data_dir,library_path=library_path); sim.close(); sim.close()
    with pytest.raises(RuntimeError,match="closed"): sim.results()
    with SimulatorBatch(2,1,data_dir=data_dir,library_path=library_path) as sim:
        with pytest.raises(TypeError): sim.step(np.zeros((2,3),dtype=np.int64))
        with pytest.raises(TypeError): sim.step(np.zeros((3,2),dtype=np.int32))
        with pytest.raises(ValueError):
            a=np.zeros((2,3),dtype=np.int32); a[0,0]=9; sim.step(a)
        with pytest.raises(TypeError): sim.reset_selected(np.array([0],dtype=np.int64))
    with pytest.raises(RuntimeError): SimulatorBatch(1,data_dir=data_dir/'missing',library_path=library_path)

def test_shared_resource_lifetime_and_natural_failure(data_dir,library_path):
    resources=Resources(data_dir,library_path=library_path)
    first=SimulatorBatch(1,1,resources=resources); second=SimulatorBatch(1,1,resources=resources)
    resources.close()  # Native batches retain immutable shared ownership.
    first.reset(0,1,Difficulty.STANDARD,0); first.advance(20000)
    assert first.results()[0]['status']==EpisodeStatus.FAILED
    second.reset(14,2,Difficulty.EASY,5); second.advance(20)
    assert second.results()[0]['status']==EpisodeStatus.TRUNCATED
    first.close(); second.close()

def test_generated_level(data_dir,library_path):
    level=generate_level(12345,40,4,library_path=library_path)
    assert level.seed==12345 and level.fill_percent==40 and level.groups==4
    assert level.cells.size>0 and level.background and level.music
    resources=Resources.create_generated(data_dir,12345,40,4,library_path=library_path)
    try:
        assert resources.level_count==114
        with SimulatorBatch(2,1,resources=resources) as sim:
            sim.reset(113,7)
            observation=sim.observe()
            assert int(observation.instance_info[0]['level'])==113
            assert int(observation.instance_info[0]['target_count'])==level.cells.size
    finally:
        resources.close()
