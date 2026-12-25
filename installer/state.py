"""~/.claude/claude-setup-state.json: what the setup itself put on this PC, so that a run knows its own files from the
person's. What the person chose is no part of it: that is the config's (config.py).

install.ps1 keeps its own keys there, and every key this module does not name stays. One of them, wikiFolder, is where
the wiki is on a PC that has no config yet; where there is one, the config's own wikiFolder counts. A part that takes one
over reads it until it has a fact of its own: skillOverrides (settings), leadPlugins (project). The installer's own:
  repo   the clone the last run installed from (/setup:setup-check reads it, as install.ps1 records it too)
  files  each part's files, by the part's module name, every path from the home, or in full where it is outside, with
         forward slashes. One the commit dropped is there until a run has removed it (dropped.py), or, of a part whose
         files no run removes, until it is gone; a part that is off keeps its list
  parts  each part's own facts, by its module name: Run.note() and Run.noted()
  movedOver  true where install.ps1 ran before this installer's first run; not there otherwise
"""
from . import jsonfile


class State:
    def __init__(self, path):
        self.path = path
        self.values = jsonfile.read(path) or {}

    def owns(self, part, path):
        """True when path, as files names it, is the setup's own file. install.ps1 records no list, only that it ran here,
        so a part it had too owns the path there until this installer first installs that part, which may be long after
        its first run (a choice turned on later); from then on the part's own list is the whole answer."""
        if part.key in self.values.get("files", {}):
            return path in self.values["files"][part.key]
        return part.old_installer and self.old_installer_ran()

    def old_installer_ran(self):
        """True where install.ps1 ran on this PC before this installer, whose first run keeps that as movedOver."""
        return self.values.get("movedOver", self.moving())

    def moving(self):
        """True where install.ps1 ran and this installer has not yet: repo, which both write, says the one alone, and
        files, which only this one does, the other."""
        return "repo" in self.values and "files" not in self.values
