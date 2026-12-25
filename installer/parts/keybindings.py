"""Keybindings: ~/.claude/keybindings.json, the same on the person's PCs of one system through the synced folder. Why not
on all: Ctrl on one system is not Cmd on another. Why a copy and no link: Windows makes a link only with a right a person
may lack, and a sync service may not carry one."""
import hashlib
import os
import sys

from .. import synced
from ..part import Part
from ..report import FAIL, KEPT, OK, Row
from ..run import SAME

# Windows' has no system in its name: install.ps1 shares it so with the PCs that have not moved.
SHARED = {"win32": "keybindings.json", "darwin": "keybindings.macos.json"}.get(sys.platform, "keybindings.linux.json")


class Keybindings(Part):
    name = "Keybindings sync"
    order = 75
    old_installer = True
    options = (synced.SYNCED_FOLDER,)

    def on(self, run):
        return synced.chosen(run)

    def sides(self, run):
        """This PC's file, and the synced folder's."""
        return run.claude / "keybindings.json", synced.folder(run) / SHARED

    # Why no roots(), ever: these are the person's own, and files() leaves one out when they change the synced folder, and
    # both when that folder is away, so a run that removed what is not in it would delete their keybindings.
    def files(self, run):
        sides = self.sides(run)
        there = {path: path.read_bytes() for path in sides if path.is_file()}
        if not there or not synced.reachable(run):  # the second is install()'s to say
            return {}
        return dict.fromkeys(sides, there[self.winner(run, there)])

    def winner(self, run, there):
        """The side the other takes: the one that changed since they were last the same. The times decide only where
        both did, or nobody knows: another PC wrote the synced one's, by a clock of its own (#147)."""
        last = run.noted(self).get("same")
        changed = [path for path, data in there.items() if digest(data) != last]
        # max() takes the first of two equal ones, which is this PC's.
        return changed[0] if len(changed) == 1 else max(there, key=lambda path: path.stat().st_mtime_ns)

    def install(self, run):
        synced.make(run)
        data = next(iter(run.files(self).values()), None)
        if data is None or digest(data) == run.noted(self).get("same"):
            return
        # Both get the time the winner was changed at, the earlier of the two now: another PC may have to judge by it.
        times = [path.stat().st_mtime_ns for path in self.sides(run)]
        for path, time in zip(self.sides(run), times):
            if time != min(times):
                os.utime(path, ns=(min(times), min(times)))
        run.note(self, same=digest(data))

    def rows(self, run):
        mine, shared = self.sides(run)
        expected = "%s the same as %s" % (run.show(mine), run.show(shared))
        if not synced.reachable(run):
            return [Row(self.name, expected, "the synced folder is not there", FAIL)]
        wanted = run.files(self)
        # Kept, no fault: whoever edits their keybindings has such a gap until the next install.
        for path, said in ((mine, "the synced folder's are newer"), (shared, "this PC's are newer")):
            if wanted and run.compare(path, wanted[path]) != SAME:
                return [Row(self.name, expected, said + ": the next install brings them over", KEPT)]
        return [Row(self.name, expected, "the same" if wanted else "neither is there", OK)]


def digest(data):
    return hashlib.sha256(data).hexdigest()


PART = Keybindings()
