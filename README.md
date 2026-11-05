# Process and Resource Manager for Linux

**SE-458 Operating Systems Lab** - Department of Computer Science (UBIT), University of Karachi
Instructor: Ms. Nazish Imran

A terminal tool for Ubuntu that **lists, controls and limits processes** and **monitors CPU, memory, disk and network** by reading the Linux kernel's own files (`/proc`, `/sys/fs/cgroup`). It uses only the Python standard library, plus a few Bash helper scripts.

## Team and ownership

| Member | Roll No | Owns | Branch name |
| --- | --- | --- | --- |
| Amna Masood | EB25210106015 | Team lead: `main.py`, `modules/utils.py`, repo, merging, final demo | `feature-main-menu` |
| Minahil Asif | EB25210106048 | `modules/process_viewer.py` | `feature-process-viewer` |
| Kinza | EB25210106040 | `modules/process_control.py` | `feature-process-control` |
| Hania Mir | EB25210106031 | `modules/cpu_memory.py` | `feature-cpu-memory` |
| Zoha Ather | EB25210106140 | `modules/disk_network.py` (+ log file) | `feature-disk-network` |
| Tabshara Noor | EB25210106130 | `modules/limits_alerts.py`, `scripts/`, testing, report compilation | `feature-limits-alerts` |

> **This repository is a working starting point, not a finished project.** Every module already works at a basic level and has a list of *extension ideas* at the top of its file. Read your module, understand every line, add your extensions, and write your report section. In the viva each person is asked about their own module.

## Quick start (on Ubuntu 22.04 / 24.04)

```bash
git clone <repo-url> os-project
cd os-project
bash scripts/setup.sh        # installs python3, git, cron; checks cgroups v2
bash scripts/run.sh          # start the menu
sudo bash scripts/run.sh     # start with root (needed for cgroup limits)
```

Run the automatic tests:

```bash
python3 -m unittest discover -s tests -v
sudo python3 -m unittest discover -s tests -v    # also runs the cgroup tests
```

## What is in the menu

| # | Option | Module | OS concept |
| --- | --- | --- | --- |
| 1-3 | List processes, process tree, process details | `process_viewer` | PCB, process states, parent/child |
| 4 | Start a program | `process_control` | `fork()`, `exec()` |
| 5 | Pause / resume / terminate / kill | `process_control` | signals |
| 6 | Change priority | `process_control` | scheduling, nice values |
| 7 | Run with auto-restart | `process_control` | `wait()`, crash detection |
| 8-9 | Live dashboard, top processes | `cpu_memory` | CPU utilisation, load, context switches, virtual memory |
| 10-11 | Disk and network | `disk_network` | file systems, I/O statistics |
| 12 | Resource limits | `limits_alerts` | cgroups v2, rlimits |
| 13-14 | Alerts, cron | `limits_alerts` | thresholds, scheduled jobs |
| 15 | View log | `disk_network` | file I/O |

## Project layout

```
os-project/
├── main.py                  menu (prints and asks, does no OS work itself)
├── modules/
│   ├── process_viewer.py    /proc/<pid>/ -> process list, tree, details
│   ├── process_control.py   fork/exec/wait, signals, nice, auto-restart
│   ├── cpu_memory.py        /proc/stat, meminfo, loadavg -> CPU %, RAM, swap
│   ├── disk_network.py      statvfs, diskstats, net/dev, log writer
│   ├── limits_alerts.py     cgroups v2, rlimits, thresholds, cron
│   └── utils.py             shared formatting helpers
├── scripts/                 setup.sh, run.sh, check_alerts.sh, demo programs
├── tests/test_modules.py    automatic tests
├── docs/                    report outline and demo script
└── logs/                    created at run time (not stored in Git)
```

**Golden rule:** module functions *return data* (lists, dicts, numbers, or an `(ok, message)` pair). Only `main.py` prints. This is what lets six people work in parallel without conflicts, and lets the tests check each module on its own.

## Teamwork with Git

Read `CONTRIBUTING.md`. In short: never work on `main`; make your own branch, commit often, push, and open a Pull Request that the team lead merges.

## Checking your numbers

Every module must agree with the standard Linux tool:

| Module | Compare with |
| --- | --- |
| process viewer | `ps aux`, `pstree -p` |
| process control | `ps -o pid,stat,ni,cmd -p <PID>` |
| CPU and memory | `top`, `free -b`, `uptime` |
| disk and network | `df -B1`, `ip -s link` |
| limits | `cat /sys/fs/cgroup/os_project/<group>/memory.max` |

## Troubleshooting

* **`Permission denied` on kill / nice / cgroups** - use `sudo`, or only act on your own processes.
* **"cgroups v2 is not available"** - run `stat -fc %T /sys/fs/cgroup`; it must print `cgroup2fs`. Ubuntu 22.04+ in VirtualBox has it by default. The tool falls back to ulimit-style limits (menu 12, option 4).
* **`crontab: command not found`** - `sudo apt install cron`.
* **WSL** - some `/proc` and cgroup features differ; use the Ubuntu VM for the demo.
