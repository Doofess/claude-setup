"""The Stop hook capture.ps1 writes into a -Then demo's settings: python -I -S turn_end.py <marker file>.

At each turn's end it appends one line to the marker, the session's transcript path from the hook's input, so
capture.ps1 counts the turns that ended and reads the transcript for a command's output. It always exits 0, so the
demo shows no hook error.
"""

import json
import sys


def main(argv):
    try:
        path = json.loads(sys.stdin.buffer.read().decode("utf-8")).get("transcript_path") or ""
    except (ValueError, AttributeError):
        path = ""
    with open(argv[1], "a", encoding="utf-8") as f:
        f.write(path + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
