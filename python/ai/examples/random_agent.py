#!/usr/bin/env python3
"""Bounded random interface demonstration; this is not a learning agent."""
import argparse, numpy as np
from origamo_ai import SimulatorBatch, EpisodeStatus
p=argparse.ArgumentParser(); p.add_argument('--data',default='original_files'); p.add_argument('--library'); p.add_argument('--instances',type=int,default=32); p.add_argument('--threads',type=int,default=0); p.add_argument('--steps',type=int,default=1000); args=p.parse_args()
rng=np.random.default_rng(12345); episodes=successes=failures=truncations=0
with SimulatorBatch(args.instances,args.threads,data_dir=args.data,library_path=args.library) as sim:
    sim.reset(np.zeros(args.instances,np.uint32),np.arange(args.instances,dtype=np.uint32)+1,1,500)
    for _ in range(args.steps):
        actions=np.empty((args.instances,3),np.int32); actions[:,0]=rng.integers(0,3,args.instances); actions[:,1]=rng.integers(0,640,args.instances); actions[:,2]=rng.integers(0,400,args.instances)
        results=sim.step(actions); ids=np.flatnonzero(results['status']!=EpisodeStatus.IN_PROGRESS).astype(np.uint32)
        if len(ids):
            terminal=results[ids]; episodes+=len(ids); successes+=int(terminal['success'].sum()); failures+=int((terminal['status']==EpisodeStatus.FAILED).sum()); truncations+=int((terminal['status']==EpisodeStatus.TRUNCATED).sum())
            sim.reset_selected(ids,0,rng.integers(1,2**32,len(ids),dtype=np.uint32),1,500)
    print(f'episodes={episodes} successes={successes} failures={failures} truncations={truncations} ticks={int(sim.results()["ticks_executed"].sum())}')
