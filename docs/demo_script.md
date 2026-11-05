# Demo script (about 8 minutes)

Use the Ubuntu VM. Open **two terminals**: A runs the tool, B runs the standard Linux commands to prove the numbers match. Start the tool with `sudo bash scripts/run.sh` so the limits part works.

| Min | Who | Do this | Say / show |
| --- | --- | --- | --- |
| 0:00 | Amna | Introduce the project and the menu | Menu + the architecture picture from the proposal |
| 0:30 | Minahil | Menu 1, then in terminal B `ps aux --sort=-rss \| head` | Same processes and memory; explain PCB and states |
| 1:30 | Minahil | Menu 2 and 3 | Process tree, details of one PID, `/proc/<pid>/status` |
| 2:15 | Kinza | Menu 4: `sleep 300`; menu 5: pause it; in B `ps -o pid,stat,cmd -p <PID>` shows `T`; resume; terminate | `fork`/`exec`/`wait` and signals |
| 3:15 | Kinza | Menu 7: `python3 scripts/demo_crasher.py` | The tool restarts the crashing program |
| 3:45 | Kinza | Start two `python3 scripts/demo_cpu_hog.py`; menu 6: give one nice 19 | Scheduling: the nice one gets less CPU in `top` |
| 4:30 | Hania | Menu 8 (live dashboard), in B `top` and `free -m` | CPU %, load, RAM and swap agree with `top` and `free` |
| 5:15 | Zoha | Menu 10 and 11; in B `df -h` and `ip -s link` | Disk and network numbers agree |
| 6:00 | Tabshara | Menu 12 option 2: group `demo`, memory limit 200 MB, command `python3 scripts/demo_memory_hog.py --mb 500` | The kernel kills the program near 200 MB |
| 7:00 | Tabshara | Menu 12 option 1 (OOM kills = 1), menu 13 and 14, menu 15 | Alerts, cron job and the log file |
| 7:45 | Amna | Close | What we learned, thanks |

## Before the demo

- [ ] `git pull` on `main` in every VM that will be used
- [ ] `python3 -m unittest discover -s tests -v` is green (also with `sudo`)
- [ ] `stat -fc %T /sys/fs/cgroup` prints `cgroup2fs`
- [ ] `sudo apt install cron` done, and `bash scripts/check_alerts.sh` runs
- [ ] Terminal font is large enough for the room
- [ ] Rehearse once with a timer
