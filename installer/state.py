"""~/.claude/claude-setup-state.json: what the setup itself put on this PC, so that a run knows its own files from the
person's. What the person chose is no part of it: that is the config's (config.py).

install.ps1 keeps its own keys there, and every key this module does not name stays. One of them, wikiFolder, is where
the wiki is on a PC that has no config yet; where there is one, the config's own wikiFolder counts. The installer's own:
  repo   the clone the last run installed from (/setup:setup-check reads it, as install.ps1 records it too)
  files  each part's files, by the part's module name, every path from the home, or in full where it is outside, with
         forward slashes
  parts  each part's own facts, by its module name: Run.note() and Run.noted()
"""
from . import jsonfile


class State:
    def __init__(self, path):
        self.path = path
        self.values = jsonfile.read(path) or {}

    def owns(self, part, path):
        """True when path, as files names it, is the setup's own file. Why repo counts only without files: install.ps1
        records no list, only that it ran here, and once this installer has run, its own list is the whole answer."""
        if "files" in self.values:
            return path in self.values["files"].get(part.key, [])
        return part.old_installer and "repo" in self.values
