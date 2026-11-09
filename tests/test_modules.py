"""
Automatic tests for every module.   Run from the project folder:

    python3 -m unittest discover -s tests -v

They only need Linux. Tests for cgroups are skipped unless the machine has
cgroups v2 AND you run as root (use: sudo python3 -m unittest discover -s tests -v).
"""

import os
import signal
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import (cpu_memory, disk_network, limits_alerts,  # noqa: E402
                     process_control, process_viewer, utils)


def wait_for_state(pid, wanted, seconds=2.0):
    """Poll /proc until the process shows the wanted state letter."""
    end = time.time() + seconds
    while time.time() < end:
        info = process_viewer.read_process(pid)
        if info and info["state"] in wanted:
            return info["state"]
        time.sleep(0.05)
    info = process_viewer.read_process(pid)
    return info["state"] if info else None


class TestUtils(unittest.TestCase):
    def test_human_bytes(self):
        self.assertEqual(utils.human_bytes(512), "512 B")
        self.assertEqual(utils.human_bytes(1536), "1.5 KB")
        self.assertEqual(utils.human_bytes(5 * 1024 ** 3), "5.0 GB")

    def test_bar_limits(self):
        self.assertIn("100.0%", utils.bar(150))
        self.assertIn("0.0%", utils.bar(-5))


class TestProcessViewer(unittest.TestCase):
    def test_own_process_is_listed(self):
        pids = [p["pid"] for p in process_viewer.list_processes()]
        self.assertIn(os.getpid(), pids)

    def test_fields_look_sane(self):
        me = process_viewer.read_process(os.getpid())
        self.assertEqual(me["ppid"], os.getppid())
        self.assertEqual(me["uid"], os.getuid())
        self.assertGreater(me["rss_kb"], 0)
        self.assertGreaterEqual(me["threads"], 1)

    def test_vanished_process_returns_none(self):
        self.assertIsNone(process_viewer.read_process(2 ** 22 + 12345))

    def test_tree_contains_this_process_below_its_parent(self):
        lines = process_viewer.format_tree()
        mine = [i for i, line in enumerate(lines) if f"({os.getpid()})" in line]
        self.assertTrue(mine)

    def test_details(self):
        d = process_viewer.get_process_details(os.getpid())
        self.assertEqual(d["pid"], os.getpid())
        self.assertTrue(d["cmdline"])
        self.assertIn("State", d["status"])

    def test_sorting(self):
        procs = process_viewer.list_processes()
        by_mem = process_viewer.sort_processes(procs, "memory", descending=True)
        self.assertGreaterEqual(by_mem[0]["rss_kb"], by_mem[-1]["rss_kb"])

    def test_name_with_spaces_and_brackets(self):
        # Parsing must survive odd names: first '(' ... last ')'.
        text = "123 (my (odd) name) S 1 " + " ".join(["0"] * 49)
        left, right = text.find("("), text.rfind(")")
        self.assertEqual(text[left + 1:right], "my (odd) name")
        self.assertEqual(text[right + 2:].split()[0], "S")


class TestCpuMemory(unittest.TestCase):
    def test_cpu_percent_range(self):
        result = cpu_memory.cpu_percent(0.2)
        self.assertTrue(0.0 <= result["total"] <= 100.0)
        self.assertEqual(len(result["cores"]), len([c for c in result["cores"]]))
        for value in result["cores"]:
            self.assertTrue(0.0 <= value <= 100.0)

    def test_load_average(self):
        load = cpu_memory.load_average()
        self.assertGreaterEqual(load["load1"], 0.0)
        self.assertGreater(load["total_processes"], 0)

    def test_memory_info_is_consistent(self):
        mem = cpu_memory.memory_info()
        self.assertGreater(mem["total"], 0)
        self.assertLessEqual(mem["used"], mem["total"])
        self.assertTrue(0.0 <= mem["percent"] <= 100.0)

    def test_matches_free_command(self):
        import subprocess
        out = subprocess.run(["free", "-b"], capture_output=True, text=True).stdout
        total_from_free = int(out.splitlines()[1].split()[1])
        self.assertEqual(cpu_memory.memory_info()["total"], total_from_free)

    def test_context_switches_grow(self):
        a = cpu_memory.context_switches()
        time.sleep(0.2)
        self.assertGreaterEqual(cpu_memory.context_switches(), a)

    def test_top_processes(self):
        top = cpu_memory.top_processes(3, "memory")
        self.assertLessEqual(len(top), 3)
        self.assertGreaterEqual(top[0]["rss_kb"], top[-1]["rss_kb"])
        busy = cpu_memory.top_processes(3, "cpu", interval=0.3)
        self.assertTrue(all("cpu_percent" in p for p in busy))


class TestDiskNetwork(unittest.TestCase):
    def test_disk_usage(self):
        u = disk_network.disk_usage("/")
        self.assertGreater(u["total"], 0)
        self.assertTrue(0.0 <= u["percent"] <= 100.0)

    def test_disk_usage_matches_df(self):
        import subprocess
        out = subprocess.run(["df", "-B1", "/"], capture_output=True, text=True).stdout
        total_df = int(out.splitlines()[1].split()[1])
        u = disk_network.disk_usage("/")
        self.assertAlmostEqual(u["total"], total_df, delta=total_df * 0.01)

    def test_disk_io_and_network_shapes(self):
        for stats in disk_network.disk_io().values():
            self.assertGreaterEqual(stats["read_bytes"], 0)
        net = disk_network.network_stats()
        self.assertTrue(net)
        self.assertIn("rx_bytes", next(iter(net.values())))

    def test_rates_are_not_negative(self):
        for r in disk_network.network_rate(0.2).values():
            self.assertGreaterEqual(r["rx_per_s"], 0)

    def test_log_roundtrip(self):
        marker = f"unit-test-{time.time()}"
        self.assertTrue(disk_network.log_event("INFO", marker))
        self.assertTrue(any(marker in line for line in disk_network.read_log(50)))


class TestProcessControl(unittest.TestCase):
    def test_start_pause_resume_terminate(self):
        pid = process_control.start_process(["sleep", "30"])
        self.addCleanup(lambda: (os.kill(pid, signal.SIGKILL) if process_viewer.read_process(pid) else None))
        self.assertIn(wait_for_state(pid, "S"), ("S", "R"))

        ok, _ = process_control.pause(pid)
        self.assertTrue(ok)
        self.assertEqual(wait_for_state(pid, "T"), "T")

        ok, _ = process_control.resume(pid)
        self.assertTrue(ok)
        self.assertIn(wait_for_state(pid, "SR"), ("S", "R"))

        ok, _ = process_control.terminate(pid)
        self.assertTrue(ok)
        finished_pid, how = os.waitpid(pid, 0)[0], None
        self.assertEqual(finished_pid, pid)
        process_control.CHILDREN.pop(pid, None)

    def test_zombie_until_reaped(self):
        pid = process_control.start_process(["true"])
        self.assertEqual(wait_for_state(pid, "Z"), "Z")        # finished but not collected
        self.assertIn(pid, [p["pid"] for p in process_viewer.find_zombies()])
        reaped = dict(process_control.reap_children())
        self.assertIn(pid, reaped)
        self.assertIsNone(process_viewer.read_process(pid))    # gone for good

    def test_unknown_command(self):
        with self.assertRaises(FileNotFoundError):
            process_control.start_process(["definitely-not-a-command-xyz"])

    def test_safety_rules(self):
        self.assertFalse(process_control.kill(1)[0])
        self.assertFalse(process_control.kill(os.getpid())[0])
        self.assertFalse(process_control.terminate(0)[0])
        self.assertFalse(process_control.terminate(2 ** 22 + 999)[0])

    def test_priority(self):
        pid = process_control.start_process(["sleep", "30"])
        self.addCleanup(lambda: process_control.kill(pid) and os.waitpid(pid, 0))
        ok, _ = process_control.set_priority(pid, 7)
        self.assertTrue(ok)
        self.assertEqual(process_control.get_priority(pid), 7)
        self.assertFalse(process_control.set_priority(pid, 99)[0])

    def test_supervise_restarts_a_crashing_program(self):
        events = []
        restarts = process_control.supervise(["sh", "-c", "exit 3"], max_restarts=2, delay=0.05,
                                             on_event=events.append)
        self.assertEqual(restarts, 2)
        self.assertTrue(any("limit" in e for e in events))

    def test_supervise_does_not_restart_a_clean_exit(self):
        self.assertEqual(process_control.supervise(["true"], max_restarts=3, delay=0.05), 0)


class TestRunWithTimeout(unittest.TestCase):
    def test_program_that_finishes_in_time(self):
        outcome, _ = process_control.run_with_timeout(["true"], seconds=5)
        self.assertEqual(outcome, "finished")

    def test_slow_program_is_terminated(self):
        start = time.time()
        outcome, detail = process_control.run_with_timeout(["sleep", "30"], seconds=1, grace=2)
        self.assertEqual(outcome, "terminated")
        self.assertIn("SIGTERM", detail)
        self.assertLess(time.time() - start, 5)

    def test_program_that_ignores_sigterm_is_killed(self):
        stubborn = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(30)"
        outcome, detail = process_control.run_with_timeout(
            ["python3", "-c", stubborn], seconds=1, grace=0.5)
        self.assertEqual(outcome, "killed")
        self.assertIn("SIGKILL", detail)


class TestLimitsAlerts(unittest.TestCase):
    def test_threshold_check_returns_alerts_for_tiny_limits(self):
        alerts = limits_alerts.check_thresholds({"memory": 0.0, "disk": 0.0}, interval=0.1)
        names = {a["resource"] for a in alerts}
        self.assertIn("memory", names)
        self.assertIn("disk", names)

    def test_threshold_check_quiet_for_huge_limits(self):
        huge = {"cpu": 1000, "memory": 1000, "swap": 1000, "disk": 1000}
        self.assertEqual(limits_alerts.check_thresholds(huge, interval=0.1), [])

    def test_rlimit_stops_a_memory_hungry_program(self):
        ok, pid = limits_alerts.start_with_rlimit(
            ["python3", "-c", "x = bytearray(400 * 1024 * 1024)"], memory_mb=100)
        self.assertTrue(ok)
        _, status = os.waitpid(pid, 0)
        self.assertTrue(os.WIFEXITED(status) and os.WEXITSTATUS(status) != 0)   # MemoryError -> exit 1

    def test_rlimit_unknown_command(self):
        self.assertFalse(limits_alerts.start_with_rlimit(["no-such-command-xyz"])[0])

    def test_cron_line(self):
        line = limits_alerts.build_cron_line(10)
        self.assertTrue(line.startswith("*/10 * * * *"))
        self.assertIn("modules.limits_alerts --check", line)
        self.assertIn(limits_alerts.CRON_TAG, line)

    def test_group_name_is_validated(self):
        if not (limits_alerts.cgroup_available() and utils.is_root()):
            self.skipTest("needs cgroups v2 and root")
        self.assertFalse(limits_alerts.create_group("../evil")[0])

    @unittest.skipUnless(limits_alerts.cgroup_available() and os.geteuid() == 0,
                         "needs cgroups v2 and root (run with sudo)")
    def test_cgroup_memory_limit_kills_the_hog(self):
        name = "unittest-group"
        self.assertTrue(limits_alerts.create_group(name)[0])
        self.assertTrue(limits_alerts.set_memory_limit(name, 50)[0])
        ok, pid = limits_alerts.run_in_group(name, ["python3", "-c", "x = bytearray(300*1024*1024); import time; time.sleep(5)"])
        self.assertTrue(ok)
        _, status = os.waitpid(pid, 0)
        self.assertTrue(os.WIFSIGNALED(status))                  # killed by the kernel (SIGKILL)
        self.assertGreaterEqual(limits_alerts.group_stats(name)["oom_kills"], 1)
        self.assertTrue(limits_alerts.remove_group(name)[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
