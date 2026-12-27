#!/usr/bin/env python3
import argparse, numpy as np
from origamo_ai import SimulatorBatch
p=argparse.ArgumentParser(); p.add_argument('--data',default='original_files'); p.add_argument('--library'); args=p.parse_args()
with SimulatorBatch(4,2,data_dir=args.data,library_path=args.library) as sim:
    sim.reset(np.array([0,14,38,90],np.uint32),np.arange(4,dtype=np.uint32)+10,np.array([0,1,2,0],np.uint8),100)
    actions=np.zeros((4,3),np.int32)
    for _ in range(10): sim.step(actions)
    obs=sim.observe(); print(obs.instance_info); print(sim.results())
