"""What a run says: its steps, then the Same experience table, one Row for each thing that must be right on the PC."""
import json
import sys
from typing import NamedTuple

OK, KEPT, FAIL = "ok", "kept", "FAIL"


class Row(NamedTuple):
    """name, what was expected, what is there, and ok, kept (not as expected, and fine: the person's own) or FAIL.
    repair says what puts a failing row right, where running the installer does not."""

    name: str
    expected: str
    actual: str
    status: str
    repair: str = ""


def start():
    # Why: into a pipe, Python writes Windows' own code page, which stops on a letter it lacks, and an agent reads UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def step(title):
    print("==> " + title, flush=True)


def line(text):
    print("    " + text, flush=True)


def finish(rows, failures, repair, as_json):
    """Print the table and what failed, a failing row with its own repair or else the one given; the run's exit code."""
    failures = failures + ["same experience: %s: expected %s, got %s" % row[:3] for row in rows if row.status == FAIL]
    if as_json:
        said = [{"name": row.name, "expected": row.expected, "actual": row.actual, "status": row.status,
                 **({"repair": row.repair or repair} if row.status == FAIL else {})} for row in rows]
        print(json.dumps({"rows": said, "failures": failures}, ensure_ascii=False))
        return 1 if failures else 0
    step("Same experience")
    table = [("name", "expected", "actual", "ok"), *(row[:4] for row in rows)]
    widths = [max(len(cells[i]) for cells in table) for i in range(3)]
    for cells in table:
        line("  ".join([*(cell.ljust(width) for cell, width in zip(cells, widths)), cells[3]]))
    print()
    if not failures:
        print("DONE: all checks passed. Restart Claude Code to load the new config.")
        return 0
    print("DONE WITH FAILURES:")
    for failure in failures:
        print("  - " + failure)
    repairs = {}
    for row in rows:
        if row.status == FAIL:
            repairs.setdefault(row.repair or repair, []).append(row.name)
    for how, names in repairs.items():
        print("To repair %s: %s" % (", ".join(names), how))
    return 1
