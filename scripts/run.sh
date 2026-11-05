#!/usr/bin/env bash
# run.sh - start the Process and Resource Manager.
#   bash scripts/run.sh          normal use
#   sudo bash scripts/run.sh     with root (needed for cgroup limits)

cd "$(dirname "$0")/.." || exit 1
exec python3 main.py "$@"
