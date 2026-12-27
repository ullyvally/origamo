#!/usr/bin/env python3
"""Random-weight policy/environment smoke demo; no learning is performed."""
import argparse
import numpy as np
import torch
from origamo_ai import LearningEnvironment, select_device
from origamo_ai.model import OrigamoPolicy
p=argparse.ArgumentParser();p.add_argument('--data',default='original_files');p.add_argument('--library');p.add_argument('--instances',type=int,default=16);p.add_argument('--threads',type=int,default=2);p.add_argument('--steps',type=int,default=20);p.add_argument('--device',choices=('auto','cpu','cuda'),default='auto');args=p.parse_args()
device=select_device(args.device)
print('Origamo AI Environment Demo\n');print(f'Device: {device}\nInstances: {args.instances}\nCPU workers: {args.threads}')
with LearningEnvironment(args.instances,args.threads,data_dir=args.data,library_path=args.library) as env:
    seeds=np.arange(args.instances,dtype=np.uint32)+1;levels=np.array([0,14,38,90],np.uint32)[np.arange(args.instances)%4]
    observation=env.reset(seeds,levels,np.arange(args.instances,dtype=np.uint8)%3,1000);model=OrigamoPolicy(64).to(device)
    total_reward=np.zeros(args.instances,np.float32)
    for _ in range(args.steps):
        tensors=observation.to_torch(device)
        with torch.no_grad():actions=model.sample(model(tensors))
        transition=env.step(actions.cpu().numpy().astype(np.int32,copy=False));observation=transition.observations;total_reward+=transition.rewards
    metrics=env.episode_metrics();print(f'Observation encoding: OK\nPolicy forward pass: OK\nSemantic actions: OK\nRewards: OK\nMean reward: {total_reward.mean():.6f}\nSolved: {int(metrics["success"].sum())}\nStatus: SUCCESS')
