"""~/.claude/claude-setup-state.json: what the setup itself put on this PC, so that a run knows its own files from the
person's and an option turned off takes back only the installer's. The person's choices are no part of it.

install.ps1 keeps its own keys there, and every key this module does not name stays. The installer's own:
  repo   the clone the last run installed from (/setup:setup-check reads it, as install.ps1 records it too)
  files  each part's files, by the part's module name, every path from the home, or in full where it is outside, with
         forward slashes
"""
import json


class StateUnreadable(Exception):
    pass


class State:
    def __init__(self, path):
        self.path = path
        try:
            self.values = json.loads(path.read_text("utf-8-sig"))
        except FileNotFoundError:
            self.values = {}
        except (OSError, ValueError) as error:
            raise StateUnreadable("%s cannot be read (%s)" % (path, error)) from error
        if not isinstance(self.values, dict):
            raise StateUnreadable("%s holds no JSON object" % path)

    def owns(self, part, path):
        """True when path, as files names it, is the setup's own file. Why repo counts only without files: install.ps1
        records no list, only that it ran here, and once this installer has run, its own list is the whole answer."""
        if "files" in self.values:
            return path in self.values["files"].get(part.key, [])
        return part.old_installer and "repo" in self.values

    def text(self):
        return json.dumps(self.values, indent=2, ensure_ascii=False) + "\n"
