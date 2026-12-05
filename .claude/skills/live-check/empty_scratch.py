"""Empties the live checks' standing scratch folder, C:\\dev\\livecheck-scratch, before a check that needs a project
folder (#224): removes it with all it holds and makes it again, empty. The one argument is that path, written out;
anything else is refused, exit 1. Exit 2 when it could not be emptied, exit 0 when it was."""
import os
import shutil
import stat
import sys

USAGE = "python -I -S .claude/skills/live-check/empty_scratch.py C:/dev/livecheck-scratch"


def retry_writable(func, path, exc):
    """rmtree's error handler: clear the read-only bit on what it could not remove, and try once more."""
    # Why: rmtree stops at a read-only file (a copied clone's .git objects, WinError 5). The path is one rmtree's own
    # walk of the literal folder reached, never input; what fails again is raised and reported.
    os.chmod(path, stat.S_IWRITE)
    func(path)


def main(args):
    # Why: this script deletes, so it takes only the standing folder's path, written out; a mistyped or other path is
    # refused, never emptied, and the delete below names that path literally rather than one built from input.
    if [a.replace("/", "\\").lower() for a in args] != ["c:\\dev\\livecheck-scratch"]:
        print("refused: this script empties only C:\\dev\\livecheck-scratch, given as its one argument: " + USAGE)
        return 1
    handler = {"onexc": retry_writable} if sys.version_info >= (3, 12) else {"onerror": retry_writable}
    try:
        # rmtree removes a junction inside without following it, and refuses one in the folder's own place.
        shutil.rmtree(r"C:\dev\livecheck-scratch", **handler)
    except FileNotFoundError:
        pass  # the first check on this PC: nothing to empty
    except OSError as e:
        print("could not empty C:\\dev\\livecheck-scratch (a demo still running there holds it): %s" % e)
        return 2
    try:
        os.mkdir(r"C:\dev\livecheck-scratch")
    except OSError as e:
        print("could not make C:\\dev\\livecheck-scratch again: %s" % e)
        return 2
    print("emptied C:\\dev\\livecheck-scratch")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
