#!/usr/bin/env python3
"""Demo program: slowly eats memory so you can show a limit stopping it.

    python3 scripts/demo_memory_hog.py --mb 500

Run it inside a cgroup with a 200 MB limit (menu option 12) and the kernel
will kill it at about 200 MB. Without a limit it simply stops at --mb.
"""
import argparse
import time

parser = argparse.ArgumentParser()
parser.add_argument("--mb", type=int, default=300, help="total MB to allocate")
parser.add_argument("--step", type=int, default=10, help="MB per step")
args = parser.parse_args()

chunks = []
used = 0
print(f"memory hog started, target {args.mb} MB", flush=True)
while used < args.mb:
    chunks.append(bytearray(args.step * 1024 * 1024))   # bytearray is zero-filled and really uses RAM
    used += args.step
    print(f"holding {used} MB", flush=True)
    time.sleep(0.3)
print("target reached, sleeping 30 s", flush=True)
time.sleep(30)
