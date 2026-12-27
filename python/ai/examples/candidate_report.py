"""Print reproducible AI007 candidate-set size and enumeration-cost samples."""
from collections import Counter
from pathlib import Path
from time import perf_counter
import json
from origamo_ai.candidate_options import CandidateOptionEnvironment

ROOT=Path(__file__).resolve().parents[3]
with CandidateOptionEnvironment(1,data_dir=ROOT/"original_files") as env:
    for level in (0,62,71,79,94):
        observation=env.reset(5,level,0)
        start=perf_counter();candidates=env.candidates()[0];elapsed=perf_counter()-start
        families=Counter(candidate.kind.name for candidate in candidates)
        encoded=len(json.dumps([candidate.to_dict() for candidate in candidates]))
        print(f"level={level} targets={int(observation.board_mask[0].sum())} "
              f"pieces={int(observation.conveyor_mask[0].sum())} candidates={len(candidates)} "
              f"families={dict(families)} time_us={elapsed*1e6:.1f} json_bytes={encoded}")
