"""
process_viewer.py - list processes, show the process tree, show one process.
Owner: Minahil Asif

OS concepts : Process, Process Control Block (PCB), process states,
              parent/child relationship, zombie processes.
Linux source: /proc/<pid>/stat and /proc/<pid>/status  (the kernel's PCB view)

Design rule : this file only RETURNS data (lists / dicts / strings).
              Printing and menus are done by main.py.

Extension ideas for the owner (pick some, explain them in the viva):
  * filter processes by user or by name
  * show the number of open files from /proc/<pid>/fd
  * show memory maps from /proc/<pid>/maps
  * highlight zombie and stopped processes
"""

import os
import pwd

PROC = "/proc"
CLK_TCK = os.sysconf("SC_CLK_TCK")  # kernel clock ticks per second

STATE_NAMES = {
    "R": "Running",
    "S": "Sleeping",
    "D": "Disk sleep",
    "T": "Stopped",
    "t": "Tracing stop",
    "Z": "Zombie",
    "X": "Dead",
    "I": "Idle",
}


def _read(path):
    with open(path, "r", errors="replace") as f:
        return f.read()


def _uid_to_name(uid):
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def _status_fields(status_text):
    """Turn the text of /proc/<pid>/status into a dict {key: value}."""
    fields = {}
    for line in status_text.splitlines():
        key, _, value = line.partition(":")
        fields[key] = value.strip()
    return fields


def _kb(fields, key):
    """Read a '123 kB' value from the status fields; 0 if it is missing
    (kernel threads have no VmRSS)."""
    parts = fields.get(key, "0 kB").split()
    return int(parts[0]) if parts and parts[0].isdigit() else 0


def read_process(pid):
    """Return a dict describing one process, or None if it has vanished
    (a process can exit while we are reading it - that is normal)."""
    try:
        stat = _read(f"{PROC}/{pid}/stat")
        status = _read(f"{PROC}/{pid}/status")
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return None

    # The command name sits in brackets and may itself contain spaces or
    # brackets, so the safe way is: first '(' ... LAST ')'.
    left, right = stat.find("("), stat.rfind(")")
    name = stat[left + 1:right]
    rest = stat[right + 2:].split()
    # Field numbers below follow 'man 5 proc': rest[i] is field number i+3.
    fields = _status_fields(status)
    uid = int(fields.get("Uid", "0").split()[0])

    return {
        "pid": pid,
        "name": name,
        "state": rest[0],                 # field 3
        "ppid": int(rest[1]),             # field 4
        "utime": int(rest[11]),           # field 14: CPU ticks in user mode
        "stime": int(rest[12]),           # field 15: CPU ticks in kernel mode
        "priority": int(rest[15]),        # field 18
        "nice": int(rest[16]),            # field 19
        "threads": int(rest[17]),         # field 20
        "uid": uid,
        "user": _uid_to_name(uid),
        "vsz_kb": _kb(fields, "VmSize"),  # virtual memory size
        "rss_kb": _kb(fields, "VmRSS"),   # resident memory (really in RAM)
    }


def list_processes():
    """Return a list of dicts, one per running process."""
    result = []
    for entry in os.listdir(PROC):
        if entry.isdigit():
            info = read_process(int(entry))
            if info is not None:
                result.append(info)
    return result


def cpu_seconds(proc):
    """Total CPU time used by a process, in seconds."""
    return (proc["utime"] + proc["stime"]) / CLK_TCK


def sort_processes(procs, key="pid", descending=False):
    """Sort a process list. key: pid, name, user, memory, cpu."""
    keys = {
        "pid": lambda p: p["pid"],
        "name": lambda p: p["name"].lower(),
        "user": lambda p: p["user"],
        "memory": lambda p: p["rss_kb"],
        "cpu": lambda p: p["utime"] + p["stime"],
    }
    return sorted(procs, key=keys.get(key, keys["pid"]), reverse=descending)


def count_by_state(procs):
    """Return {'Running': 2, 'Sleeping': 140, ...}."""
    counts = {}
    for p in procs:
        label = STATE_NAMES.get(p["state"], p["state"])
        counts[label] = counts.get(label, 0) + 1
    return counts


def find_zombies(procs=None):
    """Zombie = finished process whose parent has not called wait() yet."""
    procs = procs if procs is not None else list_processes()
    return [p for p in procs if p["state"] == "Z"]


def get_cmdline(pid):
    """Full command line of a process ('[name]' for kernel threads)."""
    try:
        with open(f"{PROC}/{pid}/cmdline", "rb") as f:
            raw = f.read()
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return ""
    text = raw.replace(b"\0", b" ").decode(errors="replace").strip()
    return text


def get_process_details(pid):
    """Everything we know about one process (its PCB), or None."""
    info = read_process(pid)
    if info is None:
        return None
    fields = _status_fields(_read(f"{PROC}/{pid}/status"))
    parent = read_process(info["ppid"]) if info["ppid"] else None

    open_files = None
    try:
        open_files = len(os.listdir(f"{PROC}/{pid}/fd"))
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        pass

    return {
        **info,
        "state_name": STATE_NAMES.get(info["state"], info["state"]),
        "cmdline": get_cmdline(pid) or f"[{info['name']}]",
        "parent_name": parent["name"] if parent else "-",
        "cpu_seconds": cpu_seconds(info),
        "open_files": open_files,
        "voluntary_ctxt_switches": int(fields.get("voluntary_ctxt_switches", 0)),
        "nonvoluntary_ctxt_switches": int(fields.get("nonvoluntary_ctxt_switches", 0)),
        "status": fields,
    }


def build_tree(procs):
    """Return (children, roots): children maps ppid -> list of processes."""
    pids = {p["pid"] for p in procs}
    children = {}
    roots = []
    for p in sorted(procs, key=lambda x: x["pid"]):
        if p["ppid"] in pids and p["ppid"] != p["pid"]:
            children.setdefault(p["ppid"], []).append(p)
        else:
            roots.append(p)
    return children, roots


def format_tree(procs=None, max_depth=None):
    """Return the process tree as a list of text lines (like 'pstree')."""
    procs = procs if procs is not None else list_processes()
    children, roots = build_tree(procs)
    lines = []

    def walk(proc, prefix, is_last, depth):
        connector = "" if depth == 0 else ("└── " if is_last else "├── ")
        lines.append(f"{prefix}{connector}{proc['name']} ({proc['pid']})")
        if max_depth is not None and depth >= max_depth:
            return
        kids = children.get(proc["pid"], [])
        child_prefix = prefix + ("" if depth == 0 else ("    " if is_last else "│   "))
        for i, kid in enumerate(kids):
            walk(kid, child_prefix, i == len(kids) - 1, depth + 1)

    for root in roots:
        walk(root, "", True, 0)
    return lines
