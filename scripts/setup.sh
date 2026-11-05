#!/usr/bin/env bash
# setup.sh - prepare a fresh Ubuntu machine for the project.
# Run once from the project folder:   bash scripts/setup.sh
# Owner: Team Lead (Amna Masood)

set -u
cd "$(dirname "$0")/.." || exit 1

echo "== 1/4  Checking the system =="
if [ "$(uname -s)" != "Linux" ]; then
    echo "This project needs Linux."; exit 1
fi
echo "Kernel: $(uname -r)"

echo "== 2/4  Installing packages (needs sudo) =="
sudo apt-get update -y
sudo apt-get install -y python3 python3-pip git cron

echo "== 3/4  Checking Python =="
python3 --version

echo "== 4/4  Checking cgroups =="
fs_type="$(stat -fc %T /sys/fs/cgroup 2>/dev/null)"
if [ "$fs_type" = "cgroup2fs" ]; then
    echo "cgroups v2 is active - resource limits will work (run with sudo)."
else
    echo "WARNING: cgroups v2 not detected (found: ${fs_type:-nothing})."
    echo "The limits module will fall back to ulimit-style limits."
fi

mkdir -p logs
chmod +x scripts/*.sh scripts/*.py main.py 2>/dev/null
echo
echo "Setup finished. Start the tool with:  bash scripts/run.sh"
