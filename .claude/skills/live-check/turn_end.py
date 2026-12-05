"""The Stop and SessionStart hooks capture.ps1 writes into a -Then demo's settings: python -I -S turn_end.py <marker>.

Each run appends one line to its marker, the session's transcript path from the hook's input: at each turn's end
(Stop), so capture.ps1 counts the turns that ended, and at the session's start, so it can read the transcript for a
first prompt's command output when no turn ran. It always exits 0, so the demo shows no hook error.
"""

import json
import sys


def main(argv):
    try:
        path = json.loads(sys.stdin.buffer.read().decode("utf-8")).get("transcript_path") or ""
    except (ValueError, AttributeError):
        path = ""
    try:
        with open(argv[1], "a", encoding="utf-8") as f:
            f.write(path + "\n")
    except (OSError, IndexError):
        pass  # capture.ps1 then reports that the turn did not end, which is what it can tell
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
