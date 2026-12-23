"""PreToolUse hook on a scout's Write tool: a scout writes files only inside its notes folder in the wiki.

Usage: notes_guard.py <name>   (its folder in the wiki's shared/notes/; the hook's JSON on stdin; exit 2 with the reason
on stderr refuses the call)

Why: a scout is read-only. Write exists only so its notes land in its notes folder, inside the wiki's clone, where the
lead files and commits them.
Why it fails closed: a hook that crashes (exit 1) lets the call through, so any trouble of its own is a refusal.
What it cannot catch (no python, a syntax error) the agent file's `onFailure: block` refuses."""

import json
import os
import re
import sys

WHY = ("a scout is read-only; Write exists only so its notes land in its notes folder, inside the wiki's clone, where "
       "the lead files and commits them.")
CONFIG, STATE = "~/.claude/claude-setup.json", "~/.claude/claude-setup-state.json"


class NoWiki(Exception):
    """Why nobody can say where this PC's wiki is."""


def wiki_folder():
    """The folder of the wiki's clone: the config's wikiFolder or, on a PC without that file, the state file's."""
    for file in (CONFIG, STATE):
        try:
            # Why utf-8-sig: as the installer reads it, a byte order mark an editor left is no fault.
            with open(os.path.expanduser(file), encoding="utf-8-sig") as f:
                values = json.load(f)
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as e:
            raise NoWiki("%s cannot be read (%s)" % (file, e)) from e
        folder = values.get("wikiFolder") if isinstance(values, dict) else ""
        # Why a full path: any other would stand for a folder inside whichever one the hook runs in, a repo's.
        if isinstance(folder, str) and os.path.isabs(folder):
            return folder
        # Why a config that lacks the folder is no reason to read the state file: what that one says may be out of date.
        if file == CONFIG or folder is not None:
            raise NoWiki("the wikiFolder in %s is missing or no full path" % file)
    raise NoWiki("this PC is not set up: neither %s nor %s names the wiki's folder" % (CONFIG, STATE))


def refuse(what, instead):
    print("Refused by notes_guard: %s.\nWhy: %s\n%s" % (what, WHY, instead), file=sys.stderr)
    return 2


def resolved(path):
    return os.path.normcase(os.path.realpath(path))


def inside(path, root):
    path, root = resolved(path), resolved(root)
    return path == root or path.startswith(root.rstrip("\\/") + os.sep)


def main(argv):
    # Why a name and no path: a path could lead out of the wiki that this PC's config names.
    if len(argv) != 2 or not re.fullmatch(r"[\w-]+", argv[1]):
        raise ValueError("give the notes folder's name in the wiki's shared/notes/, not %s" % argv[1:])
    try:
        root = os.path.join(wiki_folder(), "shared", "notes", argv[1])
    except NoWiki as e:
        return refuse(e, "Put your findings in your report instead, with this reason; do not route around the guard.")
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
    return refuse("%s is outside your notes folder, %s" % (path, root),
                  "Save your notes there. If you need a file elsewhere, report it; do not route around the guard.")


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception as e:  # fail closed: a crash (exit 1) would let the call through
        print("notes_guard: guard error (%s: %s). Refusing, to stay safe; report this to the lead." % (type(e).__name__, e), file=sys.stderr)
        sys.exit(2)
