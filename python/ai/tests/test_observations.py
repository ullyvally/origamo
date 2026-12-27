import numpy as np
from origamo_ai import SimulatorBatch

def test_schema_is_flat_and_private(data_dir,library_path):
    with SimulatorBatch(3,2,data_dir=data_dir,library_path=library_path) as sim:
        sim.reset([0,14,38],[1,2,3],[0,1,2],100)
        obs=sim.observe()
        assert len(obs.instance_info)==3 and obs.targets.ndim==1 and obs.pieces.ndim==1
        assert set(obs.instance_info.dtype.names)=={'instance_id','level','target_offset','target_count','piece_offset','piece_count','selected_active','selected_type','selected_orientation','selected_width','selected_height','status','difficulty','reserved','dump_count','ticks'}
        forbidden={'rng','queued_type','countdown','pool_high_water'}
        assert forbidden.isdisjoint(obs.instance_info.dtype.names)
        for row in obs.instance_info:
            assert row['target_offset']+row['target_count'] <= len(obs.targets)
            assert row['piece_offset']+row['piece_count'] <= len(obs.pieces)
        first_address=obs.instance_info.ctypes.data
        sim.observe()
        assert sim.observe().instance_info.ctypes.data==first_address
