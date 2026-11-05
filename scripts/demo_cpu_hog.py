#!/usr/bin/env python3
"""Demo program: keeps one CPU core 100% busy.

    python3 scripts/demo_cpu_hog.py --seconds 60

Use it to show CPU monitoring, nice values (start two and give one a higher
nice value) and the cgroup CPU limit (limit it to 20% and watch top).
"""
import argparse
import time

parser = argparse.ArgumentParser()
parser.add_argument("--seconds", type=int, default=60)
args = parser.parse_args()

print(f"cpu hog started for {args.seconds} s", flush=True)
end = time.time() + args.seconds
while time.time() < end:
    pass
print("cpu hog finished", flush=True)
