"""Empties one lead's live-check scratch folder, C:\\dev\\livecheck-scratch\\<lead name>, before a check that needs a
project folder (#224, #375): removes it with all it holds and makes it again, empty, making the standing folder too on a
PC's first check. With --remove first, removes that folder and makes nothing: a dead lead's folder, at a relaunch or a
spec's end (spec #361, Recovery). The one path is that folder, written out, the lead name being lowercase letters,
digits and hyphens; anything else, the bare standing folder included, is refused, exit 1. Exit 2 when it could not be
emptied or removed, exit 0 when it was."""
import os
import re
import shutil
import stat
import sys
import time

ROOT = r"C:\dev\livecheck-scratch"  # the one folder the owner trusts for live checks
REMOVE = "--remove"
RETRY_WAITS = (0.1, 0.2, 0.4, 0.8, None)  # seconds before each retry; None: the last try


def usage():
    return "python -I -S .claude/plugin/skills/live-check/empty_scratch.py [%s] %s/<lead name>" % (
        REMOVE, ROOT.replace("\\", "/"))


def lead_folder(args):
    """The lead folder args name, ROOT\\<lead name>, or None for anything else."""
    # Why only this shape (#375, spec #361): each lead empties its own folder, so one lead's check never wipes
    # another's. A lead name holds no separator or dot, so the folder is always one level inside ROOT.
    if len(args) != 1:
        return None
    head, _, name = args[0].replace("/", "\\").rpartition("\\")
    if head.lower() != ROOT.lower() or not re.fullmatch(r"[a-z0-9-]+", name):
        return None
    return ROOT + "\\" + name


def is_link(path):
    """Whether path is a symlink or a junction (any reparse point), which a delete through it would follow."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def retry_writable(func, path, exc):
    """rmtree's error handler: clear the read-only bit on what it could not remove, and try once more."""
    # Why: rmtree stops at a read-only file (a copied clone's .git objects, WinError 5). The path is one rmtree's own
    # walk of the lead's folder reached, never input; what fails again is raised and reported.
    # Why only a delete is retried: rmtree reports a junction in the folder's place through os.path.islink, and a
    # chmod there would follow the junction to its target and swallow the refusal.
    if func not in (os.unlink, os.rmdir, os.remove):
        raise exc if isinstance(exc, BaseException) else exc[1]  # onerror (before 3.12) passes sys.exc_info()
    # Why no chmod on a link: os.chmod follows it, and would clear the bit on a target outside the folder.
    if not (os.path.islink(path) or getattr(os.path, "isjunction", lambda p: False)(path)):
        os.chmod(path, stat.S_IWRITE)
    func(path)


def main(args):
    # Why: this script deletes, so it takes only a lead's folder, written out, after --remove when it is to go; a
    # mistyped or other path, or option, is refused, never emptied or removed.
    remove = args[:1] == [REMOVE]
    folder = lead_folder(args[1:] if remove else args)
    verb, act = ("removes", "remove") if remove else ("empties", "empty")
    if folder is None:
        print("refused: this script %s only %s\\<lead name>, the lead name in lowercase letters, digits and hyphens, "
              "given as its one path: %s" % (verb, ROOT, usage()))
        return 1
    # Why: rmtree refuses a junction in the folder's own place, but one in ROOT's would lead it outside.
    if is_link(ROOT):
        print("could not %s %s: %s is a link or junction, not the standing folder itself" % (act, folder, ROOT))
        return 2
    handler = {"onexc": retry_writable} if sys.version_info >= (3, 12) else {"onerror": retry_writable}
    # Why retried (#226, PR #230 review): what was just deleted can stay pending-delete while an indexer or antivirus
    # holds a handle, so rmtree meets access denied or WinError 145 (not empty), and mkdir access denied.
    for wait in RETRY_WAITS:
        try:
            # rmtree removes a junction inside without following it, and refuses one in the folder's own place.
            shutil.rmtree(folder, **handler)
            break
        except FileNotFoundError:
            break  # the lead's first check on this PC, or a folder already gone: nothing to delete
        except OSError as e:
            if wait is None or not (isinstance(e, PermissionError) or getattr(e, "winerror", None) == 145):
                held = " (a demo still running there holds it; the rest may be gone)" if isinstance(e, PermissionError) else ""
                print("could not %s %s%s: %s" % (act, folder, held, e))
                return 2
            time.sleep(wait)
    if remove:
        print("removed " + folder)
        return 0
    for wait in RETRY_WAITS:
        try:
            os.makedirs(folder)
            break
        except OSError as e:
            if wait is None or not isinstance(e, PermissionError):
                print("could not make %s again: %s" % (folder, e))
                return 2
            time.sleep(wait)
    print("emptied " + folder)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
