"""The files the setup put on this PC that the commit has no more, a skill it dropped or renamed say: a run removes them, each
after a backup, and the check names those still there. Only a part that names its roots() has any (part.py says why)."""
import glob
import os

from . import report
from .jsonfile import Unreadable
from .report import FAIL, OK, Row
from .run import SAME

JUNCTION = 0xA0000003  # its tag in lstat(): Path.is_junction() came with Python 3.12


def names(run, part, recorded):
    """The names of the part's files in recorded, the state file's lists, that are none of its files now."""
    return sorted({*recorded.get(part.key, [])} - {*map(run.name, run.files(part))})


def kept(run, parts):
    """The files no dropped one may be, whatever its name: those these parts, all this PC has, have now, and all that is
    on the list of any other part, one that is off or that names no roots()."""
    mine = {part.key for part in parts if part.roots(run)}
    return [*(path for part in parts for path in run.files(part)),
            *(run.home / name for key, held in run.state.values.get("files", {}).items() if key not in mine
              for name in held)]


def is_there(path, keep):
    """True where the dropped file, or a link, is at path, and it is none of those to keep."""
    if not os.path.lexists(path) or path.is_dir() and not path.is_symlink():  # a folder there is the person's
        return False
    # Why the files are compared, not their names: whether case counts is each file system's to say, and a folder on the
    # way may be a link to another's.
    here = os.lstat(path)
    return not any(os.path.lexists(other) and os.path.samestat(here, os.lstat(other)) for other in keep)


def remove(run, parts, recorded):
    """Remove each dropped file of these parts, all this PC has; recorded is what the state file held before this run."""
    if run.unread:
        # Why: a part that failed gives no files, so all of its would seem dropped, and another part's may be its now.
        return
    keep, said = kept(run, parts), False
    for part in parts:
        roots = part.roots(run)
        gone = names(run, part, recorded) if roots else []
        if not gone or any(run.compare(path, data) != SAME for path, data in run.files(part).items()):
            # Why not where a file of its own could not be written: that may be the dropped one's new name.
            continue
        for name in gone:
            path = run.home / name
            with run.step(part, run.show(path)):
                if is_there(path, keep):
                    if not said:
                        report.step("Dropped files")
                        said = True
                    take_away(run, path)
                # Why at once: the person may make a file of that name now, and the next run would take it for the setup's.
                run.forget(part, name)
                prune(path.parent, roots)


def take_away(run, path):
    """Remove the file at path after a backup, and first what Python keeps of it, where it is a script."""
    # A link goes alone: what it leads to stays, so there is nothing to back up where that is no file.
    if path.is_file() or not path.is_symlink():
        run.back_up(path)
    cache = path.parent / "__pycache__"
    if path.suffix == ".py" and cache.is_dir() and not is_link(cache):
        for compiled in cache.glob(glob.escape(path.stem) + ".*.pyc"):
            compiled.unlink()
        prune(cache, (path.parent,))
    path.unlink()
    report.line("removed %s, which the setup no longer has" % run.show(path))


def prune(folder, roots):
    """Remove folder and those it is in, as long as they are empty, up to the part's root; none that is in no root."""
    while folder not in roots and any(folder.is_relative_to(root) for root in roots):
        if folder.is_dir():  # not where a run was cut off after it
            if is_link(folder) or any(folder.iterdir()):
                return
            folder.rmdir()
        folder = folder.parent


def is_link(folder):
    return folder.is_symlink() or getattr(os.lstat(folder), "st_reparse_tag", 0) == JUNCTION


def row(run, parts):
    """The row that names each one still there; none where no part has any to drop."""
    mine = [part for part in parts if part.roots(run)]
    if not mine:
        return []
    try:
        said = left(run, mine, parts)
    except Unreadable as error:  # the state file, which holds their names
        said = ["unreadable: %s" % error]
    return [Row("Dropped files", "none left of those the setup put here and no longer has", ", ".join(said) or "none",
                FAIL if said else OK)]


def left(run, mine, parts):
    """What the row says of the parts that have any to drop: each file still there."""
    recorded, keep = run.state.values.get("files", {}), kept(run, parts)
    # Why a part whose files could not be read is said too: nobody knows what it dropped.
    return [*("unreadable: the files of " + part.name for part in mine if part in run.unread),
            *(run.show(run.home / name) for part in mine if part not in run.unread
              for name in names(run, part, recorded) if is_there(run.home / name, keep))]
