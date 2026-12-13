#!/usr/bin/env python3
"""
Process and Resource Manager for Linux  -  main menu
SE-458 Operating Systems Lab, University of Karachi (UBIT)

Owner: Team Lead (Amna Masood)

This file only builds the menu, asks the user questions and prints results.
All the real work is done by the modules in the modules/ folder, which return
plain data (lists, dicts, numbers) so they can be tested without this menu.

Run:   python3 main.py          (view and control your own processes)
       sudo python3 main.py     (also needed for cgroup limits)
"""

import getpass
import os
import shlex
import sys
import time

from modules import (cpu_memory, disk_network, limits_alerts,
                     process_control, process_viewer)
from modules.utils import bar, clear_screen, format_table, human_bytes, is_root


# ------------------------------------------------------------ input helpers
def ask(prompt, default=None):
    """Ask a question; an empty answer returns `default`."""
    text = input(prompt).strip()
    return text if text else default


def ask_int(prompt, minimum=None, maximum=None, default=None):
    """Ask for a whole number until the answer is valid (or empty -> default)."""
    while True:
        text = ask(prompt)
        if text is None:
            return default
        try:
            value = int(text)
        except ValueError:
            print("  Please type a whole number.")
            continue
        if minimum is not None and value < minimum:
            print(f"  The number must be at least {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"  The number must be at most {maximum}.")
            continue
        return value


def ask_float(prompt, default=None):
    while True:
        text = ask(prompt)
        if text is None:
            return default
        try:
            return float(text)
        except ValueError:
            print("  Please type a number.")


def confirm(question):
    return (ask(f"{question} (y/N): ", "n") or "n").lower().startswith("y")


def wait_for_enter():
    input("\nPress Enter to go back to the menu...")


def title(text):
    print(f"\n=== {text} ===")


# ----------------------------------------------------------------- processes
def screen_list_processes():
    title("Process list")
    key = (ask("Sort by pid / memory / cpu / name / user (default memory): ", "memory") or "memory").lower()
    count = ask_int("How many rows to show (default 20): ", 1, 5000, 20)
    procs = process_viewer.list_processes()
    ordered = process_viewer.sort_processes(procs, key, descending=key in ("memory", "cpu"))
    rows = [[p["pid"], p["ppid"], p["user"], p["state"], p["nice"], p["threads"],
             human_bytes(p["rss_kb"] * 1024), f"{process_viewer.cpu_seconds(p):.1f}", p["name"]]
            for p in ordered[:count]]
    print()
    print("\n".join(format_table(
        ["PID", "PPID", "USER", "ST", "NICE", "THR", "RAM", "CPU(s)", "NAME"], rows)))
    summary = ", ".join(f"{n} {label.lower()}" for label, n in process_viewer.count_by_state(procs).items())
    print(f"\n{len(procs)} processes in total: {summary}.")
    zombies = process_viewer.find_zombies(procs)
    if zombies:
        print("Zombie processes:", ", ".join(f"{z['name']} ({z['pid']})" for z in zombies))


def screen_process_tree():
    title("Process tree")
    depth = ask_int("How many levels to show (default 3, 0 = all): ", 0, 50, 3)
    lines = process_viewer.format_tree(max_depth=depth or None)
    limit = 150
    print()
    print("\n".join(lines[:limit]))
    if len(lines) > limit:
        print(f"... {len(lines) - limit} more lines (use fewer levels to see less).")


def screen_process_details():
    title("Process details")
    pid = ask_int("PID: ", 1)
    if pid is None:
        return
    d = process_viewer.get_process_details(pid)
    if d is None:
        print(f"No process with PID {pid} (or it just ended).")
        return
    print(f"\n  Name          : {d['name']}")
    print(f"  Command line  : {d['cmdline']}")
    print(f"  PID / parent  : {d['pid']} / {d['ppid']} ({d['parent_name']})")
    print(f"  Owner         : {d['user']} (uid {d['uid']})")
    print(f"  State         : {d['state']} - {d['state_name']}")
    print(f"  Nice/priority : {d['nice']} / {d['priority']}")
    print(f"  Threads       : {d['threads']}")
    print(f"  Memory        : {human_bytes(d['rss_kb'] * 1024)} in RAM (RSS), "
          f"{human_bytes(d['vsz_kb'] * 1024)} virtual (VSZ)")
    print(f"  CPU time      : {d['cpu_seconds']:.2f} s")
    if d["open_files"] is not None:
        print(f"  Open files    : {d['open_files']}")
    print(f"  Context switches: {d['voluntary_ctxt_switches']} voluntary, "
          f"{d['nonvoluntary_ctxt_switches']} forced")


def screen_start_program():
    title("Start a program")
    text = ask("Command to run (example: sleep 120): ")
    if not text:
        return
    try:
        cmd = shlex.split(text)
        pid = process_control.start_process(cmd)
    except (ValueError, FileNotFoundError, OSError) as e:
        print(f"Could not start it: {e}")
        return
    print(f"Started as PID {pid}. Its output goes to logs/child_output.log")


def screen_signal():
    title("Pause / resume / terminate / kill")
    pid = ask_int("PID: ", 1)
    if pid is None:
        return
    info = process_viewer.read_process(pid)
    if info is None:
        print(f"No process with PID {pid}.")
        return
    print(f"  {info['name']} (PID {pid}, owner {info['user']}, state {info['state']})")
    print("  1) Pause (SIGSTOP)   2) Resume (SIGCONT)   3) Terminate (SIGTERM)   4) Kill (SIGKILL)")
    choice = ask("Choose 1-4: ")
    actions = {"1": process_control.pause, "2": process_control.resume,
               "3": process_control.terminate, "4": process_control.kill}
    if choice not in actions:
        print("Cancelled.")
        return
    if choice in ("3", "4") and not confirm(f"Really stop {info['name']} (PID {pid})?"):
        print("Cancelled.")
        return
    ok, message = actions[choice](pid)
    print(("OK: " if ok else "Failed: ") + message)
    if ok:
        time.sleep(0.2)
        process_control.reap_children()
        now = process_viewer.read_process(pid)
        print("  State now:", f"{now['state']} ({process_viewer.STATE_NAMES.get(now['state'], '?')})"
              if now else "process is gone")


def screen_priority():
    title("Change priority (nice value)")
    pid = ask_int("PID: ", 1)
    if pid is None:
        return
    current = process_control.get_priority(pid)
    if current is None:
        print(f"Cannot read PID {pid}.")
        return
    print(f"  Current nice value: {current}   (-20 = most CPU ... 19 = least CPU)")
    nice = ask_int("New nice value: ", -20, 19)
    if nice is None:
        return
    ok, message = process_control.set_priority(pid, nice)
    print(("OK: " if ok else "Failed: ") + message)


def screen_supervise():
    title("Run with auto-restart")
    text = ask("Command to run (example: python3 scripts/demo_crasher.py): ")
    if not text:
        return
    restarts = ask_int("Maximum restarts (default 3): ", 0, 100, 3)
    print("Press Ctrl+C to stop.\n")
    try:
        total = process_control.supervise(shlex.split(text), restarts, 1.0, on_event=lambda m: print("  >", m))
    except (ValueError, FileNotFoundError, OSError) as e:
        print(f"Could not start it: {e}")
        return
    print(f"\nFinished after {total} restart(s).")


def screen_timeout():
    title("Run a program with a time limit")
    text = ask("Command to run (example: sleep 300): ")
    if not text:
        return
    seconds = ask_int("Time limit in seconds (default 5): ", 1, 86400, 5)
    print("Press Ctrl+C to cancel.\n")
    try:
        outcome, detail = process_control.run_with_timeout(
            shlex.split(text), seconds, on_event=lambda m: print("  >", m))
    except (ValueError, FileNotFoundError, OSError) as e:
        print(f"Could not start it: {e}")
        return
    print(f"\nResult: {outcome} ({detail})")


# ----------------------------------------------------------------- resources
def screen_dashboard():
    title("Live CPU & memory dashboard (Ctrl+C to stop)")
    time.sleep(0.5)
    try:
        while True:
            cpu = cpu_memory.cpu_percent(1.0)          # also acts as the 1 second refresh delay
            mem = cpu_memory.memory_info()
            load = cpu_memory.load_average()
            up = int(cpu_memory.uptime_seconds())
            clear_screen()
            print("LIVE DASHBOARD   (Ctrl+C to stop)\n")
            print(f"CPU total  {bar(cpu['total'])}")
            for i, value in enumerate(cpu["cores"]):
                print(f"  core {i:<2}  {bar(value, 20)}")
            print(f"\nRAM        {bar(mem['percent'])}  {human_bytes(mem['used'])} of {human_bytes(mem['total'])}")
            print(f"Swap       {bar(mem['swap_percent'])}  {human_bytes(mem['swap_used'])} of {human_bytes(mem['swap_total'])}")
            print(f"\nLoad average (1/5/15 min): {load['load1']:.2f} / {load['load5']:.2f} / {load['load15']:.2f}"
                  f"   running now: {load['running']}   processes: {load['total_processes']}")
            print(f"Context switches since boot: {cpu_memory.context_switches():,}")
            print(f"Uptime: {up // 3600}h {up % 3600 // 60}m")
            print("\nBiggest processes by RAM:")
            rows = [[p["pid"], p["user"], human_bytes(p["rss_kb"] * 1024), f"{p['mem_percent']:.1f}%", p["name"]]
                    for p in cpu_memory.top_processes(5, "memory")]
            print("\n".join("  " + line for line in format_table(["PID", "USER", "RAM", "RAM%", "NAME"], rows)))
    except KeyboardInterrupt:
        print("\nDashboard stopped.")


def screen_top():
    title("Top processes")
    by = (ask("Order by memory or cpu (default cpu): ", "cpu") or "cpu").lower()
    by = "memory" if by.startswith("m") else "cpu"
    count = ask_int("How many (default 10): ", 1, 200, 10)
    if by == "cpu":
        print("Measuring CPU for 2 seconds...")
    procs = cpu_memory.top_processes(count, by, interval=2.0)
    if by == "cpu":
        rows = [[p["pid"], p["user"], f"{p['cpu_percent']:.1f}%", human_bytes(p["rss_kb"] * 1024), p["name"]] for p in procs]
        headers = ["PID", "USER", "CPU%", "RAM", "NAME"]
    else:
        rows = [[p["pid"], p["user"], human_bytes(p["rss_kb"] * 1024), f"{p['mem_percent']:.1f}%", p["name"]] for p in procs]
        headers = ["PID", "USER", "RAM", "RAM%", "NAME"]
    print()
    print("\n".join(format_table(headers, rows)))


def screen_disk():
    title("Disk usage and I/O")
    rows = []
    for fs in disk_network.mounted_filesystems():
        try:
            u = disk_network.disk_usage(fs["mount"])
        except OSError:
            continue
        rows.append([fs["device"], fs["mount"], fs["fstype"], human_bytes(u["total"]),
                     human_bytes(u["used"]), human_bytes(u["free"]), f"{u['percent']:.0f}%"])
    if rows:
        print("\n".join(format_table(["DEVICE", "MOUNT", "TYPE", "SIZE", "USED", "FREE", "USE%"], rows)))
    else:
        u = disk_network.disk_usage("/")
        print(f"/  {human_bytes(u['used'])} used of {human_bytes(u['total'])}  {bar(u['percent'])}")
    print("\nMeasuring disk activity for 1 second...")
    totals = disk_network.disk_io()
    rates = disk_network.disk_io_rate(1.0)
    rows = [[name, f"{t['reads']:,}", human_bytes(t["read_bytes"]), f"{t['writes']:,}", human_bytes(t["write_bytes"]),
             human_bytes(rates.get(name, {}).get("read_per_s", 0)) + "/s",
             human_bytes(rates.get(name, {}).get("write_per_s", 0)) + "/s"]
            for name, t in sorted(totals.items()) if t["reads"] or t["writes"]]
    if rows:
        print("\n".join(format_table(
            ["DEVICE", "READS", "READ TOTAL", "WRITES", "WRITE TOTAL", "READ NOW", "WRITE NOW"], rows)))


def screen_network():
    title("Network traffic")
    print("Measuring for 1 second...")
    totals = disk_network.network_stats()
    rates = disk_network.network_rate(1.0)
    rows = [[name, human_bytes(t["rx_bytes"]), human_bytes(t["tx_bytes"]),
             human_bytes(rates.get(name, {}).get("rx_per_s", 0)) + "/s",
             human_bytes(rates.get(name, {}).get("tx_per_s", 0)) + "/s",
             t["rx_errors"] + t["tx_errors"]]
            for name, t in sorted(totals.items())]
    print()
    print("\n".join(format_table(["INTERFACE", "RECEIVED", "SENT", "RX NOW", "TX NOW", "ERRORS"], rows)))


# ------------------------------------------------------------ limits / alerts
def _print_result(result):
    ok, message = result
    print(("OK: " if ok else "Failed: ") + str(message))
    return ok


def screen_limits():
    while True:
        title("Resource limits")
        print(f"  cgroups v2 available: {'yes' if limits_alerts.cgroup_available() else 'no'}"
              f"    running as root: {'yes' if is_root() else 'no'}")
        print("  1) Show my cgroup groups")
        print("  2) Run a program inside a cgroup with limits   (needs sudo)")
        print("  3) Remove a cgroup group                       (needs sudo)")
        print("  4) Run a program with ulimit-style limits      (no sudo)")
        print("  0) Back")
        choice = ask("Choose: ", "0")
        if choice == "0":
            return
        if choice == "1":
            groups = limits_alerts.list_groups()
            if not groups:
                print("No groups yet.")
            for name in groups:
                s = limits_alerts.group_stats(name)
                print(f"  {name}: memory {human_bytes(s['memory_current'])} / limit {s['memory_max']}, "
                      f"cpu.max {s['cpu_max']}, OOM kills {s['oom_kills']}, PIDs {s['pids']}")
        elif choice == "2":
            name = ask("Group name (default demo): ", "demo")
            mem = ask_int("Memory limit in MB (Enter = none): ", 1)
            cpu = ask_int("CPU limit in % of one core (Enter = none): ", 1)
            text = ask("Command (example: python3 scripts/demo_memory_hog.py --mb 500): ")
            if not text:
                continue
            if not _print_result(limits_alerts.create_group(name)):
                continue
            if mem and not _print_result(limits_alerts.set_memory_limit(name, mem)):
                continue
            if cpu and not _print_result(limits_alerts.set_cpu_limit(name, cpu)):
                continue
            ok, result = limits_alerts.run_in_group(name, shlex.split(text))
            if ok:
                process_control.CHILDREN[result] = text
                print(f"Started as PID {result} inside group '{name}'. Watch it with option 1.")
            else:
                print("Failed:", result)
        elif choice == "3":
            name = ask("Group name: ")
            if name:
                _print_result(limits_alerts.remove_group(name))
        elif choice == "4":
            text = ask("Command (example: python3 scripts/demo_memory_hog.py --mb 500): ")
            if not text:
                continue
            mem = ask_int("Memory limit in MB (Enter = none): ", 1)
            seconds = ask_int("CPU time limit in seconds (Enter = none): ", 1)
            ok, result = limits_alerts.start_with_rlimit(shlex.split(text), mem, seconds)
            if ok:
                process_control.CHILDREN[result] = text
                print(f"Started as PID {result}. Its output goes to the terminal; "
                      f"if it breaks the limit the kernel stops it.")
            else:
                print("Failed:", result)
        else:
            print("Please choose 0-4.")


def screen_alerts():
    title("Check alerts now")
    limits = {}
    print("Press Enter to keep the default limit.")
    for name, default in limits_alerts.DEFAULT_THRESHOLDS.items():
        limits[name] = ask_float(f"  {name} limit in % (default {default:.0f}): ", default)
    alerts = limits_alerts.run_alert_check(limits)
    print()
    if alerts:
        for a in alerts:
            print("  ALERT:", a["message"])
        print("\nThe alerts were written to the log file.")
    else:
        print("  OK: everything is below its limit.")


def screen_cron():
    title("Scheduled alert check (cron)")
    line = limits_alerts.cron_status()
    print("  Currently scheduled:", line if line else "no")
    print("  1) Install / change the schedule   2) Remove the schedule   0) Back")
    choice = ask("Choose: ", "0")
    if choice == "1":
        minutes = ask_int("Run every how many minutes (default 5): ", 1, 59, 5)
        _print_result(limits_alerts.install_cron(minutes))
    elif choice == "2":
        _print_result(limits_alerts.remove_cron())


def screen_log():
    title("Log file (last 30 lines)")
    lines = disk_network.read_log(30)
    print("\n".join(lines) if lines else "The log is empty.")


# ----------------------------------------------------------------- the menu
MENU = [
    ("PROCESSES", [
        ("1", "List processes", screen_list_processes),
        ("2", "Process tree", screen_process_tree),
        ("3", "Process details", screen_process_details),
        ("4", "Start a program", screen_start_program),
        ("5", "Pause / resume / terminate / kill a process", screen_signal),
        ("6", "Change priority (nice)", screen_priority),
        ("7", "Run a program with auto-restart", screen_supervise),
        ("16", "Run a program with a time limit", screen_timeout),
    ]),
    ("RESOURCES", [
        ("8", "Live CPU & memory dashboard", screen_dashboard),
        ("9", "Top processes", screen_top),
        ("10", "Disk usage and I/O", screen_disk),
        ("11", "Network traffic", screen_network),
    ]),
    ("LIMITS & ALERTS", [
        ("12", "Resource limits (cgroups / ulimit)", screen_limits),
        ("13", "Check alerts now", screen_alerts),
        ("14", "Scheduled checks (cron)", screen_cron),
        ("15", "View log file", screen_log),
    ]),
]
ACTIONS = {key: func for _, items in MENU for key, _, func in items}


def print_menu():
    print("\n" + "=" * 52)
    print("  PROCESS AND RESOURCE MANAGER FOR LINUX")
    print(f"  user: {getpass.getuser()}   root: {'yes' if is_root() else 'no'}")
    print("=" * 52)
    for group, items in MENU:
        print(f"\n {group}")
        for key, label, _ in items:
            print(f"  {key:>2}) {label}")
    print("\n  0) Exit")


def main():
    if not os.path.isdir("/proc"):
        print("This tool needs Linux (/proc was not found).")
        return 1
    while True:
        for pid, how in process_control.reap_children():       # collect finished children
            print(f"[info] program PID {pid} finished: {how}")
        print_menu()
        try:
            choice = ask("\nChoose an option: ", "")
        except (EOFError, KeyboardInterrupt):
            break
        if choice == "0":
            break
        action = ACTIONS.get(choice)
        if action is None:
            print("Please choose a number from the menu.")
            continue
        try:
            action()
        except KeyboardInterrupt:
            print("\nCancelled.")
        except EOFError:
            break
        except Exception as e:                                  # never crash the menu
            print(f"Unexpected error: {e}")
            disk_network.log_event("ERROR", f"menu action {choice} failed: {e!r}")
        try:
            wait_for_enter()
        except (EOFError, KeyboardInterrupt):
            break
    print("\nGoodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
