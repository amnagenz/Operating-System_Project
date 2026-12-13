"""
process_control.py - start, pause, resume, stop, re-prioritise, auto-restart.
Owner: Kinza

OS concepts : process creation (fork / exec / wait), zombie and orphan
              processes, signals, scheduling priority (nice values).
Linux calls : os.fork(), os.execvp(), os.waitpid(), os.kill(),
              os.setpriority(), signal.SIGTERM / SIGKILL / SIGSTOP / SIGCONT

The three steps that create a process on Linux (explain in the viva):
  1. fork()  - the kernel makes a COPY of the calling process. Both copies keep
               running; fork returns 0 in the child and the child's PID in the
               parent.
  2. exec()  - the child replaces itself with a NEW program.
  3. wait()  - the parent collects the child's exit status. If the parent never
               waits, the finished child stays as a ZOMBIE.

Design rule : functions return data or an (ok, message) pair. main.py prints.

Extension ideas for the owner:
  * a SIGCHLD handler that reaps children automatically
  * send any signal chosen by name (SIGHUP, SIGUSR1 ...)
  * a "kill all children started by this tool" function
  * run a program with a time limit and kill it when the time is up
"""

import os
import shutil
import signal
import time

from modules import disk_network

CHILD_OUTPUT = disk_network.LOG_DIR / "child_output.log"

# Programs started by this tool: {pid: "command text"}
CHILDREN = {}


# ------------------------------------------------------- create / wait ----
def start_process(cmd):
    """Start a program (cmd is a list such as ['sleep', '60']).
    Returns the PID of the new process.

    Uses fork() + execvp() directly so the three steps are visible."""
    if not cmd:
        raise ValueError("empty command")
    if shutil.which(cmd[0]) is None:
        raise FileNotFoundError(f"command not found: {cmd[0]}")

    disk_network.LOG_DIR.mkdir(exist_ok=True)
    pid = os.fork()                      # step 1: make a copy of this process
    if pid == 0:
        # ---- we are in the CHILD ----
        try:
            os.setsid()                  # own session: Ctrl+C in the menu will not kill it
            devnull = os.open(os.devnull, os.O_RDONLY)
            out = os.open(CHILD_OUTPUT, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
            os.dup2(devnull, 0)          # stdin  <- nothing
            os.dup2(out, 1)              # stdout -> logs/child_output.log
            os.dup2(out, 2)              # stderr -> logs/child_output.log
            os.execvp(cmd[0], cmd)       # step 2: become the new program
        except BaseException:
            pass
        os._exit(127)                    # only reached if exec failed

    # ---- we are in the PARENT ----
    CHILDREN[pid] = " ".join(cmd)
    disk_network.log_event("INFO", f"started PID {pid}: {' '.join(cmd)}")
    return pid


def describe_exit(status):
    """Turn a wait() status number into readable text."""
    if os.WIFEXITED(status):
        return f"exit code {os.WEXITSTATUS(status)}"
    if os.WIFSIGNALED(status):
        return f"killed by {signal.Signals(os.WTERMSIG(status)).name}"
    return f"status {status}"


def reap_children():
    """Step 3: collect every child that has finished (non-blocking).
    Returns [(pid, 'exit code 0'), ...]. Call this regularly so finished
    programs do not stay behind as zombies."""
    finished = []
    while True:
        try:
            pid, status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:        # we have no children at all
            break
        if pid == 0:                     # children exist but none finished
            break
        finished.append((pid, describe_exit(status)))
        CHILDREN.pop(pid, None)
    return finished


# ------------------------------------------------------------ signals ----
def send_signal(pid, sig):
    """Send a signal to a process. Returns (ok, message).

    Safety rules: never signal PID 1 (the init system), this tool itself,
    or the shell that started this tool."""
    if pid <= 1:
        return False, "Refusing: PID 1 (init) and PID 0 must never be signalled."
    if pid == os.getpid():
        return False, "Refusing to signal this tool itself."
    if pid == os.getppid():
        return False, "Refusing to signal the shell that started this tool."
    name = signal.Signals(sig).name
    try:
        os.kill(pid, sig)
    except ProcessLookupError:
        return False, f"No process with PID {pid}."
    except PermissionError:
        return False, f"Permission denied for PID {pid}: it belongs to another user (try sudo)."
    disk_network.log_event("INFO", f"sent {name} to PID {pid}")
    return True, f"Sent {name} to PID {pid}."


def terminate(pid):
    """SIGTERM - ask the process to finish (it may clean up first)."""
    return send_signal(pid, signal.SIGTERM)


def kill(pid):
    """SIGKILL - the kernel removes the process at once; it cannot be caught."""
    return send_signal(pid, signal.SIGKILL)


def pause(pid):
    """SIGSTOP - freeze the process (state becomes T)."""
    return send_signal(pid, signal.SIGSTOP)


def resume(pid):
    """SIGCONT - let a stopped process continue."""
    return send_signal(pid, signal.SIGCONT)


# ----------------------------------------------------------- priority ----
def get_priority(pid):
    """Current nice value of a process, or None."""
    try:
        return os.getpriority(os.PRIO_PROCESS, pid)
    except (ProcessLookupError, PermissionError):
        return None


def set_priority(pid, nice):
    """Set the nice value (-20 = highest priority ... 19 = lowest).
    Returns (ok, message). Raising priority (negative values) needs root."""
    if not -20 <= nice <= 19:
        return False, "Nice value must be between -20 and 19."
    try:
        os.setpriority(os.PRIO_PROCESS, pid, nice)
    except ProcessLookupError:
        return False, f"No process with PID {pid}."
    except PermissionError:
        return False, ("Permission denied: you may only LOWER the priority of your own "
                       "processes; raising it needs root (sudo).")
    disk_network.log_event("INFO", f"set nice={nice} for PID {pid}")
    return True, f"PID {pid} now has nice value {nice}."


# ------------------------------------------------------- auto restart ----
def _stop_child(pid):
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        os.waitpid(pid, 0)
    except ChildProcessError:
        pass
    CHILDREN.pop(pid, None)


def supervise(cmd, max_restarts=3, delay=1.0, on_event=None):
    """Run a program and start it again whenever it crashes (like a very
    small systemd). Stops when the program exits with code 0, when
    `max_restarts` is reached, or when the user presses Ctrl+C.

    on_event(text) is called for every event so the menu can print it.
    Returns the number of restarts that happened."""
    emit = on_event or (lambda text: None)
    restarts = 0
    pid = start_process(cmd)
    emit(f"started {' '.join(cmd)} as PID {pid}")
    try:
        while True:
            _, status = os.waitpid(pid, 0)          # block until the child ends
            CHILDREN.pop(pid, None)
            if os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0:
                emit(f"PID {pid} finished normally ({describe_exit(status)}); not restarting")
                break
            emit(f"PID {pid} ended: {describe_exit(status)}")
            disk_network.log_event("WARNING", f"PID {pid} ({' '.join(cmd)}) ended: {describe_exit(status)}")
            if restarts >= max_restarts:
                emit(f"restart limit ({max_restarts}) reached; giving up")
                break
            restarts += 1
            time.sleep(delay)
            pid = start_process(cmd)
            emit(f"restart #{restarts}: new PID {pid}")
            disk_network.log_event("INFO", f"restart #{restarts} of {' '.join(cmd)} as PID {pid}")
    except KeyboardInterrupt:
        _stop_child(pid)
        emit("stopped by the user")
    return restarts


# --------------------------------------------------------- time limit ----
def _signal_group(pid, sig):
    """Send a signal to the whole process group of a program we started.
    start_process() gave the child its own session with os.setsid(), so its
    process group id equals its PID - this also reaches any helper programs
    it started."""
    try:
        os.killpg(pid, sig)
    except ProcessLookupError:
        pass


def _wait_until(pid, seconds):
    """Wait up to `seconds` for the child to finish (does not block).
    Returns the wait() status if it finished, or None if it is still running."""
    end = time.time() + seconds
    while True:
        done, status = os.waitpid(pid, os.WNOHANG)   # WNOHANG = do not block
        if done == pid:
            return status
        if time.time() >= end:
            return None
        time.sleep(0.1)


def run_with_timeout(cmd, seconds, grace=2.0, on_event=None):
    """Run a program, and stop it if it is still running after `seconds`.

    Step 1: start it (fork + exec).
    Step 2: wait up to `seconds`; if it finishes by itself we are done.
    Step 3: time is up -> SIGTERM, the polite request to finish.
    Step 4: wait `grace` more seconds; if it is still alive -> SIGKILL,
            which the program cannot ignore.

    Returns (outcome, detail). outcome is 'finished', 'terminated', 'killed'
    or 'cancelled' (the user pressed Ctrl+C)."""
    emit = on_event or (lambda text: None)
    pid = start_process(cmd)
    emit(f"started {' '.join(cmd)} as PID {pid}, time limit {seconds} s")
    try:
        status = _wait_until(pid, seconds)
        if status is not None:
            CHILDREN.pop(pid, None)
            emit(f"finished by itself: {describe_exit(status)}")
            return "finished", describe_exit(status)

        emit(f"time limit reached - sending SIGTERM to PID {pid}")
        disk_network.log_event("WARNING", f"PID {pid} reached its {seconds} s limit; SIGTERM")
        _signal_group(pid, signal.SIGTERM)
        status = _wait_until(pid, grace)
        if status is not None:
            CHILDREN.pop(pid, None)
            emit(f"stopped after SIGTERM: {describe_exit(status)}")
            return "terminated", describe_exit(status)

        emit(f"PID {pid} ignored SIGTERM for {grace} s - sending SIGKILL")
        disk_network.log_event("WARNING", f"PID {pid} ignored SIGTERM; SIGKILL")
        _signal_group(pid, signal.SIGKILL)
        _, status = os.waitpid(pid, 0)
        CHILDREN.pop(pid, None)
        emit(f"stopped after SIGKILL: {describe_exit(status)}")
        return "killed", describe_exit(status)
    except KeyboardInterrupt:
        _signal_group(pid, signal.SIGTERM)
        try:
            os.waitpid(pid, 0)
        except ChildProcessError:
            pass
        CHILDREN.pop(pid, None)
        emit("cancelled by the user")
        return "cancelled", "Ctrl+C"
