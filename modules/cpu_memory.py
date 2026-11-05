"""
cpu_memory.py - CPU usage, load average, RAM / swap, top processes.
Owner: Hania Mir

OS concepts : CPU utilisation, load average, context switching,
              virtual memory, paging / swap, RSS vs VSZ.
Linux source: /proc/stat, /proc/loadavg, /proc/meminfo, /proc/uptime

Design rule : this file only RETURNS data. main.py prints it.

How CPU % is calculated (be ready to explain this in the viva):
  /proc/stat holds counters that only ever grow: time spent in user mode,
  system mode, idle, ... Reading them ONCE tells us nothing about "now".
  So we read twice, `interval` seconds apart, and compute
        busy% = (busy_after - busy_before) / (total_after - total_before) * 100

Extension ideas for the owner:
  * keep a short history and print a small text graph
  * show page-fault counts (/proc/vmstat)
  * show memory used by each cache type (Slab, Shmem ...)
  * read CPU temperature or frequency from /sys if available
"""

import os
import time

from modules import process_viewer

PROC = "/proc"


# ---------------------------------------------------------------- CPU ----
def _read_cpu_counters():
    """Return {'cpu': [...], 'cpu0': [...], ...} from /proc/stat."""
    counters = {}
    with open(f"{PROC}/stat") as f:
        for line in f:
            if line.startswith("cpu"):
                parts = line.split()
                counters[parts[0]] = [int(x) for x in parts[1:]]
    return counters


def _busy_and_total(values):
    # Order: user nice system idle iowait irq softirq steal (guest is already
    # counted inside user, so only the first 8 numbers are summed).
    idle = values[3] + (values[4] if len(values) > 4 else 0)
    total = sum(values[:8])
    return total - idle, total


def cpu_percent(interval=0.5):
    """Return {'total': 12.5, 'cores': [10.0, 15.0, ...]} (percent busy).

    Blocks for `interval` seconds because it needs two readings."""
    first = _read_cpu_counters()
    time.sleep(interval)
    second = _read_cpu_counters()

    def pct(key):
        busy1, total1 = _busy_and_total(first[key])
        busy2, total2 = _busy_and_total(second[key])
        delta_total = total2 - total1
        return 100.0 * (busy2 - busy1) / delta_total if delta_total > 0 else 0.0

    core_keys = sorted((k for k in second if k != "cpu"), key=lambda k: int(k[3:]))
    return {"total": pct("cpu"), "cores": [pct(k) for k in core_keys]}


def cpu_count():
    return os.cpu_count() or 1


def load_average():
    """Load average = average number of processes running or waiting for
    the CPU over the last 1, 5 and 15 minutes."""
    with open(f"{PROC}/loadavg") as f:
        parts = f.read().split()
    running, total = parts[3].split("/")
    return {
        "load1": float(parts[0]),
        "load5": float(parts[1]),
        "load15": float(parts[2]),
        "running": int(running),
        "total_processes": int(total),
    }


def context_switches():
    """Total number of context switches since boot (the 'ctxt' line)."""
    with open(f"{PROC}/stat") as f:
        for line in f:
            if line.startswith("ctxt"):
                return int(line.split()[1])
    return 0


def uptime_seconds():
    with open(f"{PROC}/uptime") as f:
        return float(f.read().split()[0])


# ------------------------------------------------------------- memory ----
def memory_info():
    """RAM and swap figures in BYTES, plus percentages."""
    raw = {}
    with open(f"{PROC}/meminfo") as f:
        for line in f:
            key, _, value = line.partition(":")
            parts = value.split()
            if parts:
                raw[key] = int(parts[0]) * 1024  # file is in kB

    total = raw.get("MemTotal", 0)
    available = raw.get("MemAvailable", raw.get("MemFree", 0))
    swap_total = raw.get("SwapTotal", 0)
    swap_free = raw.get("SwapFree", 0)
    used = total - available
    swap_used = swap_total - swap_free
    return {
        "total": total,
        "free": raw.get("MemFree", 0),
        "available": available,
        "used": used,
        "percent": 100.0 * used / total if total else 0.0,
        "buffers": raw.get("Buffers", 0),
        "cached": raw.get("Cached", 0),
        "swap_total": swap_total,
        "swap_used": swap_used,
        "swap_percent": 100.0 * swap_used / swap_total if swap_total else 0.0,
    }


# ------------------------------------------------- per-process figures ----
def process_cpu_percent(interval=1.0):
    """CPU % of every process over `interval` seconds.

    Same idea as the system CPU %: read the process's CPU ticks twice."""
    ticks = lambda p: p["utime"] + p["stime"]
    before = {p["pid"]: ticks(p) for p in process_viewer.list_processes()}
    time.sleep(interval)
    after = process_viewer.list_processes()
    result = []
    for p in after:
        if p["pid"] in before:
            delta = ticks(p) - before[p["pid"]]
            item = dict(p)
            item["cpu_percent"] = 100.0 * (delta / process_viewer.CLK_TCK) / interval
            result.append(item)
    return result


def top_processes(count=5, by="memory", interval=1.0):
    """The `count` biggest processes by 'memory' (RSS) or by 'cpu'."""
    total_ram = memory_info()["total"] or 1
    if by == "cpu":
        procs = process_cpu_percent(interval)
        procs.sort(key=lambda p: p["cpu_percent"], reverse=True)
    else:
        procs = process_viewer.list_processes()
        procs.sort(key=lambda p: p["rss_kb"], reverse=True)
    for p in procs:
        p["mem_percent"] = 100.0 * p["rss_kb"] * 1024 / total_ram
    return procs[:count]
