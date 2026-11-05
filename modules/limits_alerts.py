"""
limits_alerts.py - cgroup limits, ulimit-style limits, alerts and cron.
Owner: Tabshara Noor

OS concepts : resource management, control groups (cgroups v2), per-process
              limits (ulimit / rlimit), threshold alerts, scheduled jobs.
Linux source: /sys/fs/cgroup/...  (cpu.max, memory.max, cgroup.procs),
              resource.setrlimit(), crontab

What is a cgroup?  A kernel feature (it is what Docker uses) that puts
processes into a GROUP and applies one limit to the whole group:
    memory.max  - the kernel kills the group's processes if they use more RAM
    cpu.max     - "quota period": the group may use `quota` microseconds of CPU
                   in every `period` microseconds (50000 100000 = 50% of a core)
    cgroup.procs- writing a PID here moves that process into the group

Writing to /sys/fs/cgroup needs ROOT, so run the tool with sudo for this part.
Without root, use start_with_rlimit() - the ulimit-style fallback.

Design rule : action functions return (ok, message); data functions return data.

Run the alert check from the command line (this is what cron does):
    python3 -m modules.limits_alerts --check

Extension ideas for the owner:
  * let the user change thresholds and save them in a small config file
  * watch one process and alert if ITS memory grows too fast
  * limit disk I/O with io.max
  * a cgroup report that shows how often the limit was hit (memory.events)
"""

import os
import re
import resource
import shutil
import subprocess
import sys
from pathlib import Path

from modules import cpu_memory, disk_network
from modules.utils import is_root

CGROUP_ROOT = Path("/sys/fs/cgroup")
GROUP_PARENT = CGROUP_ROOT / "os_project"   # all our groups live below this folder
CPU_PERIOD = 100000                         # microseconds (the kernel default)

DEFAULT_THRESHOLDS = {"cpu": 90.0, "memory": 90.0, "swap": 80.0, "disk": 90.0}

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CRON_TAG = "# os-project-alerts"


# --------------------------------------------------------------- cgroups ----
def cgroup_available():
    """True if cgroups v2 is mounted at /sys/fs/cgroup."""
    try:
        with open("/proc/mounts") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 3 and parts[1] == str(CGROUP_ROOT) and parts[2] == "cgroup2":
                    return True
    except OSError:
        pass
    return False


def _write(path, value):
    with open(path, "w") as f:
        f.write(str(value))


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def _check_ready(name=None):
    """Return an error message if cgroup work is impossible, else None."""
    if not cgroup_available():
        return "cgroups v2 is not available here (check: stat -fc %T /sys/fs/cgroup -> cgroup2fs)."
    if not is_root():
        return "Root rights are needed for cgroups. Start the tool with: sudo python3 main.py"
    if name is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name):
        return "Group name may only contain letters, digits, '-' and '_'."
    return None


def create_group(name):
    """Create /sys/fs/cgroup/os_project/<name> and enable the cpu + memory
    controllers for it. Returns (ok, message)."""
    error = _check_ready(name)
    if error:
        return False, error
    try:
        os.makedirs(GROUP_PARENT, exist_ok=True)
        for folder in (CGROUP_ROOT, GROUP_PARENT):      # controllers must be switched on
            try:                                        # in the parent for the child
                _write(folder / "cgroup.subtree_control", "+cpu +memory")
            except OSError:
                pass
        os.makedirs(GROUP_PARENT / name, exist_ok=True)
    except OSError as e:
        return False, f"Could not create the group: {e}"
    disk_network.log_event("INFO", f"created cgroup {name}")
    return True, f"Group '{name}' is ready."


def set_memory_limit(name, megabytes):
    """memory.max: the kernel kills the group's processes above this size."""
    error = _check_ready(name)
    if error:
        return False, error
    group = GROUP_PARENT / name
    try:
        _write(group / "memory.max", int(megabytes) * 1024 * 1024)
    except OSError as e:
        return False, f"Could not set the memory limit: {e}"
    try:                                  # no swap, so the limit is enforced strictly
        _write(group / "memory.swap.max", 0)
    except OSError:
        pass
    disk_network.log_event("INFO", f"cgroup {name}: memory.max = {megabytes} MB")
    return True, f"Memory limit of '{name}' set to {megabytes} MB."


def set_cpu_limit(name, percent):
    """cpu.max: the group may use `percent` % of ONE core (100 = one full core)."""
    error = _check_ready(name)
    if error:
        return False, error
    if not 1 <= percent <= 100 * cpu_memory.cpu_count():
        return False, f"CPU limit must be between 1 and {100 * cpu_memory.cpu_count()} percent."
    quota = int(percent / 100 * CPU_PERIOD)
    try:
        _write(GROUP_PARENT / name / "cpu.max", f"{quota} {CPU_PERIOD}")
    except OSError as e:
        return False, f"Could not set the CPU limit: {e}"
    disk_network.log_event("INFO", f"cgroup {name}: cpu.max = {quota} {CPU_PERIOD} ({percent}%)")
    return True, f"CPU limit of '{name}' set to {percent}% of one core."


def add_process(name, pid):
    """Move an existing process into the group (write its PID to cgroup.procs)."""
    error = _check_ready(name)
    if error:
        return False, error
    try:
        _write(GROUP_PARENT / name / "cgroup.procs", pid)
    except OSError as e:
        return False, f"Could not move PID {pid} into '{name}': {e}"
    return True, f"PID {pid} is now inside group '{name}'."


def run_in_group(name, cmd):
    """Start a program that is already inside the group when it begins.
    Returns (ok, message_or_pid)."""
    error = _check_ready(name)
    if error:
        return False, error
    if shutil.which(cmd[0]) is None:
        return False, f"command not found: {cmd[0]}"
    pid = os.fork()
    if pid == 0:
        try:
            _write(GROUP_PARENT / name / "cgroup.procs", os.getpid())   # join the group first
            os.execvp(cmd[0], cmd)                                      # then become the program
        except BaseException:
            pass
        os._exit(127)
    disk_network.log_event("INFO", f"started PID {pid} in cgroup {name}: {' '.join(cmd)}")
    return True, pid


def group_stats(name):
    """Current usage and limits of a group (None if it does not exist)."""
    group = GROUP_PARENT / name
    if not group.is_dir():
        return None
    events = _read(group / "memory.events") or ""
    oom_kills = 0
    for line in events.splitlines():
        if line.startswith("oom_kill "):
            oom_kills = int(line.split()[1])
    procs = (_read(group / "cgroup.procs") or "").split()
    return {
        "name": name,
        "memory_current": int(_read(group / "memory.current") or 0),
        "memory_max": _read(group / "memory.max"),
        "cpu_max": _read(group / "cpu.max"),
        "oom_kills": oom_kills,
        "pids": [int(p) for p in procs],
    }


def list_groups():
    """Names of all groups created by this tool."""
    try:
        return sorted(p.name for p in GROUP_PARENT.iterdir() if p.is_dir())
    except OSError:
        return []


def remove_group(name):
    """Delete a group. The kernel only allows this when it has no processes."""
    error = _check_ready(name)
    if error:
        return False, error
    try:
        os.rmdir(GROUP_PARENT / name)
    except OSError as e:
        return False, f"Could not remove '{name}' (are processes still inside it?): {e}"
    disk_network.log_event("INFO", f"removed cgroup {name}")
    return True, f"Group '{name}' removed."


# ------------------------------------------------- ulimit-style fallback ----
def start_with_rlimit(cmd, memory_mb=None, cpu_seconds=None):
    """Start a program with per-process limits (no root needed).

    memory_mb   -> RLIMIT_AS  : the program cannot grow past this address space
    cpu_seconds -> RLIMIT_CPU : the kernel sends SIGXCPU/SIGKILL after this much CPU time
    This is what the shell command 'ulimit' does. Returns (ok, message_or_pid)."""
    if shutil.which(cmd[0]) is None:
        return False, f"command not found: {cmd[0]}"
    pid = os.fork()
    if pid == 0:
        try:
            if memory_mb:
                limit = int(memory_mb) * 1024 * 1024
                resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
            if cpu_seconds:
                resource.setrlimit(resource.RLIMIT_CPU, (int(cpu_seconds), int(cpu_seconds)))
            os.execvp(cmd[0], cmd)
        except BaseException:
            pass
        os._exit(127)
    disk_network.log_event("INFO", f"started PID {pid} with rlimits (memory={memory_mb} MB, cpu={cpu_seconds} s): {' '.join(cmd)}")
    return True, pid


# ----------------------------------------------------------------- alerts ----
def check_thresholds(thresholds=None, interval=0.5):
    """Compare the current CPU, memory, swap and disk use with the limits.
    Returns a list of alerts (empty list = everything is fine)."""
    limits = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        limits.update(thresholds)

    mem = cpu_memory.memory_info()
    readings = {
        "cpu": cpu_memory.cpu_percent(interval)["total"],
        "memory": mem["percent"],
        "swap": mem["swap_percent"],
        "disk": disk_network.disk_usage("/")["percent"],
    }
    alerts = []
    for resource_name, value in readings.items():
        if value > limits[resource_name]:
            alerts.append({
                "resource": resource_name,
                "value": value,
                "limit": limits[resource_name],
                "message": f"{resource_name.upper()} at {value:.1f}% (limit {limits[resource_name]:.0f}%)",
            })
    return alerts


def run_alert_check(thresholds=None):
    """Check the thresholds and write every alert to the log file."""
    alerts = check_thresholds(thresholds)
    for a in alerts:
        disk_network.log_event("WARNING", "ALERT " + a["message"])
    return alerts


# ------------------------------------------------------------------ cron ----
def build_cron_line(minutes=5):
    """The crontab line that runs the alert check every `minutes` minutes."""
    python = shutil.which("python3") or sys.executable
    log = disk_network.LOG_DIR / "cron.log"
    return (f"*/{int(minutes)} * * * * cd {PROJECT_ROOT} && {python} -m modules.limits_alerts "
            f"--check >> {log} 2>&1 {CRON_TAG}")


def _read_crontab():
    """Current crontab text, or None if the 'crontab' program is missing."""
    if shutil.which("crontab") is None:
        return None
    result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else ""   # "" = no crontab yet


def cron_status():
    """The installed alert line, or None (also None if cron is not installed)."""
    text = _read_crontab()
    if not text:
        return None
    for line in text.splitlines():
        if CRON_TAG in line:
            return line
    return None


def install_cron(minutes=5):
    """Add (or replace) the scheduled alert check. Returns (ok, message)."""
    text = _read_crontab()
    if text is None:
        return False, "The 'crontab' program is missing. Install it: sudo apt install cron"
    kept = [line for line in text.splitlines() if CRON_TAG not in line]
    kept.append(build_cron_line(minutes))
    result = subprocess.run(["crontab", "-"], input="\n".join(kept) + "\n", text=True, capture_output=True)
    if result.returncode != 0:
        return False, f"crontab refused the new line: {result.stderr.strip()}"
    disk_network.log_event("INFO", f"installed cron job: alert check every {minutes} minutes")
    return True, f"Alert check will run every {minutes} minutes."


def remove_cron():
    """Remove the scheduled alert check. Returns (ok, message)."""
    text = _read_crontab()
    if text is None:
        return False, "The 'crontab' program is missing."
    kept = [line for line in text.splitlines() if CRON_TAG not in line]
    result = subprocess.run(["crontab", "-"], input="\n".join(kept) + ("\n" if kept else ""),
                            text=True, capture_output=True)
    if result.returncode != 0:
        return False, f"crontab refused the change: {result.stderr.strip()}"
    disk_network.log_event("INFO", "removed cron job")
    return True, "Scheduled alert check removed."


# ------------------------------------------- command line (used by cron) ----
if __name__ == "__main__":
    if "--check" in sys.argv:
        found = run_alert_check()
        if found:
            for a in found:
                print("ALERT:", a["message"])
            sys.exit(1)
        print("OK: all resources are below their thresholds.")
    else:
        print("usage: python3 -m modules.limits_alerts --check")
