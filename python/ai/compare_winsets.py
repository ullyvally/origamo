"""Compare two win-archive directories by game seed (paired win-set gate helper)."""
import argparse
import re
from pathlib import Path

PATTERN = re.compile(r"win-l(\d+)-d(\d+)-s(\d+)-")


def wins(root):
    result = set()
    for path in Path(root).glob("win-*.json"):
        match = PATTERN.search(path.name)
        if match:
            result.add((int(match.group(1)), int(match.group(2)), int(match.group(3))))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline")
    parser.add_argument("arm")
    args = parser.parse_args()
    base, arm = wins(args.baseline), wins(args.arm)
    new = sorted(arm - base)
    lost = sorted(base - arm)
    both = sorted(base & arm)
    print(f"baseline={len(base)} arm={len(arm)} both={len(both)} "
          f"arm_only={len(new)} baseline_only={len(lost)}")
    if new:
        print("arm-only:", ", ".join(f"l{l}-d{d}-s{s}" for l, d, s in new))
    if lost:
        print("baseline-only:", ", ".join(f"l{l}-d{d}-s{s}" for l, d, s in lost))


if __name__ == "__main__":
    main()
