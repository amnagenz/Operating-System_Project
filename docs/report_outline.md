# Project report outline

The report follows the proposal. Each member writes the section for their own module (theory first, then what was built, then test results). The team lead compiles everything.

| # | Chapter | Written by |
| --- | --- | --- |
| 1 | Introduction, problem statement, objectives, scope | Tabshara Noor (compiles) |
| 2 | System overview and architecture (menu + five modules + the Linux files they read) | Amna Masood |
| 3 | Process viewer: process, PCB, process states, `/proc/<pid>/` | Minahil Asif |
| 4 | Process controller: `fork` / `exec` / `wait`, zombies and orphans, signals, nice values, auto-restart | Kinza |
| 5 | CPU and memory monitor: CPU % from `/proc/stat`, load average, context switches, virtual memory, RSS vs VSZ, swap | Hania Mir |
| 6 | Disk, network and logging: file systems, `statvfs`, `/proc/diskstats`, `/proc/net/dev`, file I/O | Zoha Ather |
| 7 | Limits and alerts: cgroups v2, `cpu.max`, `memory.max`, rlimits, thresholds, cron | Tabshara Noor |
| 8 | Testing: the unit tests and the comparison with `ps`, `top`, `free`, `df`, `ip -s link` | Tabshara Noor + everyone (own module) |
| 9 | Conclusion and future work | Amna Masood |
| 10 | References | Tabshara Noor |

## What every module chapter should contain

1. **Theory** (about one page): the OS concept in your own words, with a small diagram.
2. **Linux mechanism**: which file or system call gives the data, with one real example of its raw content (for example the first lines of `/proc/meminfo`).
3. **Our implementation**: the main functions, the algorithm in plain steps, and one screenshot of the menu option.
4. **Testing**: which Linux command you compared with, and a small table of both results.
5. **Limitations and extensions**: what your module does not do, and what you added beyond the starter code.

## Viva questions to prepare (everyone)

* What is a process? What is in a PCB? Where does Linux show it?
* What do `fork()`, `exec()` and `wait()` each do? What is a zombie? An orphan?
* What is the difference between SIGTERM, SIGKILL, SIGSTOP and SIGCONT?
* How is CPU % calculated? Why must `/proc/stat` be read twice?
* What does load average mean? Is a load of 4 bad?
* What is virtual memory? RSS versus VSZ? When is swap used?
* What is a cgroup? How is it different from `ulimit`?
* Why does changing another user's process need `sudo`?
