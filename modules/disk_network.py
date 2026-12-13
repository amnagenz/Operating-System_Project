"""
disk_network.py - disk usage, disk I/O, network traffic and the log file.
Owner: Zoha Ather

OS concepts : file systems, block devices and I/O statistics, network
              interfaces, file I/O (the log writer).
Linux source: os.statvfs (like 'df'), /proc/mounts, /proc/diskstats,
              /proc/net/dev

Design rule : this file only RETURNS data (except log_event, whose job is to
              write the log file). main.py prints everything else.

Extension ideas for the owner:
  * show the biggest folders (like 'du') for a chosen path
  * show inode usage from os.statvfs
  * rotate the log file when it grows above 1 MB
  * add a log level filter (show only WARNING and ERROR)
"""

import os
import time
from datetime import datetime
from pathlib import Path

PROC = "/proc"
SECTOR_BYTES = 512  # /proc/diskstats always counts in 512-byte sectors

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_FILE = LOG_DIR / "resource_manager.log"


# --------------------------------------------------------------- disk ----
def disk_usage(path="/"):
    """Space on the file system that holds `path` (bytes + percent)."""
    st = os.statvfs(path)
    total = st.f_blocks * st.f_frsize
    free = st.f_bavail * st.f_frsize
    used = total - st.f_bfree * st.f_frsize
    percent = 100.0 * used / (used + free) if (used + free) else 0.0
    return {"path": path, "total": total, "used": used, "free": free, "percent": percent}


def mounted_filesystems():
    """Real (device-backed) file systems from /proc/mounts."""
    seen = set()
    result = []
    with open(f"{PROC}/mounts") as f:
        for line in f:
            device, mount, fstype = line.split()[:3]
            if device.startswith("/dev/") and not device.startswith("/dev/loop") and mount not in seen:
                seen.add(mount)
                result.append({"device": device, "mount": mount, "fstype": fstype})
    return result


def disk_io():
    """Total reads / writes since boot for each block device."""
    devices = {}
    with open(f"{PROC}/diskstats") as f:
        for line in f:
            p = line.split()
            if len(p) < 14:
                continue
            name = p[2]
            if name.startswith(("loop", "ram", "zram")):
                continue
            devices[name] = {
                "reads": int(p[3]),
                "read_bytes": int(p[5]) * SECTOR_BYTES,
                "writes": int(p[7]),
                "write_bytes": int(p[9]) * SECTOR_BYTES,
            }
    return devices


def disk_io_rate(interval=1.0):
    """Bytes read / written per second for each device (two readings)."""
    first = disk_io()
    time.sleep(interval)
    second = disk_io()
    rates = {}
    for name, b in second.items():
        a = first.get(name)
        if a:
            rates[name] = {
                "read_per_s": (b["read_bytes"] - a["read_bytes"]) / interval,
                "write_per_s": (b["write_bytes"] - a["write_bytes"]) / interval,
            }
    return rates


# ------------------------------------------------------------ network ----
def network_stats():
    """Total bytes / packets since boot for each network interface."""
    interfaces = {}
    with open(f"{PROC}/net/dev") as f:
        lines = f.readlines()[2:]  # the first two lines are headers
    for line in lines:
        name, _, data = line.partition(":")
        v = data.split()
        if len(v) < 16:
            continue
        interfaces[name.strip()] = {
            "rx_bytes": int(v[0]),
            "rx_packets": int(v[1]),
            "rx_errors": int(v[2]),
            "tx_bytes": int(v[8]),
            "tx_packets": int(v[9]),
            "tx_errors": int(v[10]),
        }
    return interfaces


def network_rate(interval=1.0):
    """Bytes received / sent per second for each interface (two readings)."""
    first = network_stats()
    time.sleep(interval)
    second = network_stats()
    rates = {}
    for name, b in second.items():
        a = first.get(name)
        if a:
            rates[name] = {
                "rx_per_s": (b["rx_bytes"] - a["rx_bytes"]) / interval,
                "tx_per_s": (b["tx_bytes"] - a["tx_bytes"]) / interval,
            }
    return rates


# ------------------------------------------------------------ logging ----
def log_event(level, message):
    """Append one line to logs/resource_manager.log.

    Format: 2026-11-02 21:00:00 [WARNING] message
    Returns True if the line was written."""
    try:
        LOG_DIR.mkdir(exist_ok=True)
        with open(LOG_FILE, "a") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} [{level}] {message}\n")
        return True
    except OSError:
        return False


def read_log(lines=20):
    """Return the last `lines` lines of the log file (empty list if none)."""
    try:
        with open(LOG_FILE) as f:
            return [line.rstrip("\n") for line in f.readlines()[-lines:]]
    except OSError:
        return []


# ----------------------------------------------------------- inodes ----
def inode_usage(path="/"):
    """Inodes (file records) on the file system that holds `path`."""
    st = os.statvfs(path)
    total = st.f_files
    free = st.f_favail
    used = total - st.f_ffree
    percent = 100.0 * used / total if total else 0.0
    return {"path": path, "total": total, "used": used, "free": free, "percent": percent}


def read_log_filtered(levels=("WARNING", "ERROR"), lines=20):
    """Last `lines` log lines whose level is in `levels`."""
    wanted = tuple(f"[{lv}]" for lv in levels)
    try:
        with open(LOG_FILE) as f:
            matches = [line.rstrip("\n") for line in f
                       if any(w in line for w in wanted)]
        return matches[-lines:]
    except OSError:
        return []
