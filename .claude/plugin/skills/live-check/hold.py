"""The PreToolUse hook on Read that capture.ps1 writes into a -Tools demo's settings:
python -I -S hold.py <hold marker> <settings file> [longest wait in seconds, 300].

A Read of a file named livecheck-hold.txt (any folder, any case) appends a line to the hold marker, then waits while the
demo's settings file is there, so the agent that made the Read is still running, its row on screen, when capture.ps1
takes the picture; stop-demo.ps1 removes the settings file, which ends the wait. Every other call passes at once. It
prints nothing and always exits 0, so the demo's allow rules alone decide the Read and the demo shows no hook error.
"""

import json
import os
import sys
import time

HOLD_FILE = "livecheck-hold.txt"


def held(raw):
    """Whether the hook's input is a Read of the hold file."""
    try:
        call = json.loads(raw.decode("utf-8"))
        path = call.get("tool_input", {}).get("file_path") or ""
    except (ValueError, AttributeError, UnicodeDecodeError):
        return False
    return isinstance(path, str) and os.path.basename(path.replace("\\", "/")).lower() == HOLD_FILE


def main(argv):
    try:
        marker, settings = argv[1], argv[2]
        longest = float(argv[3]) if len(argv) > 3 else 300.0
        if not held(sys.stdin.buffer.read()):
            return 0
        with open(marker, "a", encoding="utf-8") as f:
            f.write("held\n")
        # Why a longest wait: a kept demo nobody stops would otherwise hold its agent, and this python, for good.
        deadline = time.monotonic() + longest
        while os.path.exists(settings) and time.monotonic() < deadline:
            time.sleep(0.5)
    except (OSError, IndexError, ValueError):
        pass  # no hold: the capture then shows the agent as far as it got
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
