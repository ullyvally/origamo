from pathlib import Path
import numpy as np
from origamo_ai import SimulatorBatch, Difficulty, EpisodeStatus

def run(data,lib,workers):
    with SimulatorBatch(8,workers,data_dir=data,library_path=lib) as sim:
        sim.reset(np.array([0,14,38,90,0,14,38,90],np.uint32),np.arange(100,108,dtype=np.uint32),
                  np.array([0,1,2,0,1,2,0,1],np.uint8),500)
        for tick in range(80):
            a=np.zeros((8,3),np.int32)
            if tick%17==0: a[:,0]=1; a[:,1]=(tick*13+np.arange(8)*19)%640; a[:,2]=344
            elif tick%23==0: a[:,0]=2
            sim.step(a)
        o=sim.observe(); return o.instance_info.copy(),o.targets.copy(),o.pieces.copy(),sim.results().copy()

def test_parallel_determinism(data_dir,library_path):
    baseline=run(data_dir,library_path,1)
    for workers in (2,4):
        for a,b in zip(baseline,run(data_dir,library_path,workers)): assert np.array_equal(a,b)

def test_genuine_winning_replay(data_dir,library_path):
    fixture=Path(__file__).resolve().parents[3]/'cpp/simulator/fixtures/level0_seed5.replay'
    events=[]; duration=None
    for line in fixture.read_text().splitlines():
        if line.startswith('duration '): duration=int(line.split()[1])
        elif line and line[0].isdigit():
            t,k,x,y=map(int,line.split()); events.append((t,k,x,y))
    with SimulatorBatch(1,1,data_dir=data_dir,library_path=library_path) as sim:
        sim.reset(0,5,Difficulty.EASY,6000); now=0
        for tick,kind,x,y in events:
            sim.advance(tick-now); now=tick
            action=np.array([[kind,x,y]],dtype=np.int32); sim.act(action)
        sim.advance(duration-now)
        result=sim.results()[0]
        assert result['status']==EpisodeStatus.COMPLETED
        assert result['success'] and result['completion_ticks_valid']
        assert result['completion_ticks']==4903
