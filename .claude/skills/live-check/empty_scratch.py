"""Empties the live checks' standing scratch folder, C:\\dev\\livecheck-scratch, before a check that needs a project
folder (#224): removes it with all it holds and makes it again, empty. The one argument is that path, written out;
anything else is refused, exit 1. Exit 2 when it could not be emptied, exit 0 when it was."""
import os
import shutil
import stat
import sys
import time

USAGE = "python -I -S .claude/skills/live-check/empty_scratch.py C:/dev/livecheck-scratch"


def retry_writable(func, path, exc):
    """rmtree's error handler: clear the read-only bit on what it could not remove, and try once more."""
    # Why: rmtree stops at a read-only file (a copied clone's .git objects, WinError 5). The path is one rmtree's own
    # walk of the literal folder reached, never input; what fails again is raised and reported.
    # Why only a delete is retried: rmtree reports a junction in the folder's place through os.path.islink, and a
    # chmod there would follow the junction to its target and swallow the refusal.
    if func not in (os.unlink, os.rmdir, os.remove):
        raise exc if isinstance(exc, BaseException) else exc[1]  # onerror (before 3.12) passes sys.exc_info()
    # Why no chmod on a link: os.chmod follows it, and would clear the bit on a target outside the folder.
    if not (os.path.islink(path) or getattr(os.path, "isjunction", lambda p: False)(path)):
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
        held = " (a demo still running there holds it; what it did not hold may be gone)" if isinstance(e, PermissionError) else ""
        print("could not empty C:\\dev\\livecheck-scratch%s: %s" % (held, e))
        return 2
    # Why retried (#226): a folder just deleted can stay pending-delete while an indexer or antivirus holds a handle.
    for wait in (0.1, 0.2, 0.4, 0.8, None):
        try:
            os.mkdir(r"C:\dev\livecheck-scratch")
            break
        except OSError as e:
            if wait is None or not isinstance(e, PermissionError):
                print("could not make C:\\dev\\livecheck-scratch again: %s" % e)
                return 2
            time.sleep(wait)
    print("emptied C:\\dev\\livecheck-scratch")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
