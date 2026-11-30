"""PreToolUse hook on a scout's Write tool: a scout writes files only inside its notes folder.

Usage: notes_guard.py <notes folder>   (the hook's JSON on stdin; exit 2 with the reason on stderr refuses the call)

Why: a scout is read-only. Write exists only so its notes land in its notes folder, inside the C:\\dev\\agent-wiki
clone, where the lead files and commits them.
Why it fails closed: a hook that crashes (exit 1) lets the call through, so any trouble of its own is a refusal.
What it cannot catch (no python, a syntax error) the agent file's `onFailure: block` refuses."""

import json
import os
import sys

WHY = ("a scout is read-only; Write exists only so its notes land in its notes folder, inside the C:\\dev\\agent-wiki "
       "clone, where the lead files and commits them.")


def resolved(path):
    return os.path.normcase(os.path.realpath(path))


def inside(path, root):
    path, root = resolved(path), resolved(root)
    return path == root or path.startswith(root.rstrip("\\/") + os.sep)


def main(argv):
    if len(argv) < 2 or not argv[1].strip():
        raise ValueError("no notes folder given")
    root = argv[1]
    # Why bytes: python -I -S ignores PYTHONUTF8, so sys.stdin would decode Claude Code's UTF-8 with the code page.
    data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("the hook input is not an object")
    path = (data.get("tool_input") or {}).get("file_path")
    if not isinstance(path, str) or not path.strip():
        raise ValueError("the hook input has no file_path")
    if not os.path.isabs(path):
        path = os.path.join(data.get("cwd") or os.getcwd(), path)
    if inside(path, root):
        return 0
    print(
        "Refused by notes_guard: %s is outside your notes folder, %s.\nWhy: %s\n"
        "Save your notes there. If you need a file elsewhere, report it; do not route around the guard." % (path, root, WHY),
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception as e:  # fail closed: a crash (exit 1) would let the call through
        print("notes_guard: guard error (%s: %s). Refusing, to stay safe; report this to the lead." % (type(e).__name__, e), file=sys.stderr)
        sys.exit(2)
