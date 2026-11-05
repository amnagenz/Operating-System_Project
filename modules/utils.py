"""
utils.py - small helpers shared by every module.
Owner: Team Lead (Amna Masood)

Nothing in here talks to the operating system in an interesting way; it only
formats numbers and text so that every module prints in the same style.
"""

import os
import sys


def human_bytes(n):
    """Turn a byte count into a short text, e.g. 1536 -> '1.5 KB'."""
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0


def bar(percent, width=30):
    """Draw a text bar, e.g. [###########-------------------]  36.7%"""
    percent = max(0.0, min(100.0, float(percent)))
    filled = int(round(width * percent / 100.0))
    return "[" + "#" * filled + "-" * (width - filled) + f"] {percent:5.1f}%"


def format_table(headers, rows):
    """Return a list of text lines that form a simple aligned table."""
    rows = [[str(cell) for cell in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    lines = [line, "  ".join("-" * w for w in widths)]
    for row in rows:
        lines.append("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
    return lines


def is_root():
    """True when the program runs as root (needed for cgroups and for
    changing other users' processes)."""
    return os.geteuid() == 0


def clear_screen():
    """Clear the terminal (ANSI escape codes)."""
    sys.stdout.write("\033[H\033[J")
    sys.stdout.flush()
