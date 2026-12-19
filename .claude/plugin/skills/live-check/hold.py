"""The PreToolUse hook on Read that capture.ps1 writes into a -Tools demo's settings:
python -I -S hold.py <hold marker> <settings file> [longest wait in seconds, 300].

A Read of a file named livecheck-hold.txt (any folder, any case) appends a line to the hold marker, then waits while the
demo's settings file is there, so the agent that made the Read is still running, its row on screen, when capture.ps1
takes the picture; stop-demo.ps1 removes the settings file, which ends the wait. A TaskStop of the held agent does
not, here: unless the engine ends this python, it waits on until the demo is stopped or the longest wait is up.
A Read of livecheck-wait-<s>.txt waits s seconds, at most the longest wait, and notes nothing: a turn's timer, so it can
stop its held agent later. Every other call passes at once. It prints nothing and always exits 0, so the demo's allow
rules alone decide the Read and the demo shows no hook error.
"""

import json
import os
import re
import sys
import time

HOLD_FILE = "livecheck-hold.txt"
WAIT_FILE = re.compile(r"livecheck-wait-(\d{1,6})\.txt")


def read_name(raw):
    """The lowercase file name the hook's Read is of, or "" when the input is no Read of a file."""
    try:
        call = json.loads(raw.decode("utf-8"))
        path = call.get("tool_input", {}).get("file_path") or ""
    except (ValueError, AttributeError, UnicodeDecodeError):
        return ""
    return os.path.basename(path.replace("\\", "/")).lower() if isinstance(path, str) else ""


def main(argv):
    try:
        marker, settings = argv[1], argv[2]
        longest = float(argv[3]) if len(argv) > 3 else 300.0
        name = read_name(sys.stdin.buffer.read())
        wait_file = WAIT_FILE.fullmatch(name)
        # Why a longest wait: a kept demo nobody stops would otherwise hold its agent, and this python, for good.
        seconds = longest
        if wait_file:
            # Why at most the longest wait (#411): the hook's timeout outlives it, so the engine never cuts a wait short.
            # Why no marker: the hold marker ends capture.ps1's wait for the turn, and this turn is still running.
            seconds = min(float(wait_file.group(1)), longest)
        elif name == HOLD_FILE:
            with open(marker, "a", encoding="utf-8") as f:
                f.write("held\n")
        else:
            return 0
        deadline = time.monotonic() + seconds
        while os.path.exists(settings) and time.monotonic() < deadline:
            time.sleep(0.5)
    except (OSError, IndexError, ValueError):
        pass  # no hold: the capture then shows the agent as far as it got
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
