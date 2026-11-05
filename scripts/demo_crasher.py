#!/usr/bin/env python3
"""Demo program: runs for a moment and then crashes (exit code 1).

    python3 scripts/demo_crasher.py

Start it with menu option 7 (auto-restart) and watch the tool bring it back.
"""
import sys
import time

print("crasher started", flush=True)
time.sleep(2)
print("crasher is about to crash", flush=True)
sys.exit(1)
