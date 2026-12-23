"""A plugin of someone else's that may run only at the commit whose code was read before it was let in: a checkout of its
repository at that commit, which is its marketplace too. Why not Claude Code's own pin, a #<ref> on the marketplace: it
clones a ref with `git clone --branch`, which takes no commit (2.1.336)."""
import os
from pathlib import Path
from typing import NamedTuple

from . import commands, plugins, report
from .plugin_copy import move, remove

# How it can stand. In CHANGED and NO_CHECKOUT the folder may hold work of the person's, so the installer leaves it.
SAME, MISSING, MOVED, ELSEWHERE = "same", "missing", "moved", "elsewhere"
LEFT_ALONE = CHANGED, NO_CHECKOUT = "changed", "no checkout"


class PinnedPlugin(NamedTuple):
    id: str
    url: str
    commit: str
    folder: Path  # the checkout

    @property
    def plugin(self):
        return plugins.Plugin(self.id, str(self.folder))

    def look(self, run):
        """How the checkout and the marketplace stand and, in words, why. Only reads."""
        state, why = self._checkout()
        if state == SAME:
            place = self._marketplace(run)
            if not place:
                return ELSEWHERE, why + ", but the marketplace is not known to Claude Code"
            if os.path.normcase(os.path.normpath(place)) != os.path.normcase(self.folder):
                return ELSEWHERE, "%s, but the marketplace is %s" % (why, place)
        return state, why

    def _checkout(self):
        if not self.folder.exists():
            return MISSING, "missing"
        if not (self.folder / ".git").exists():  # git itself would answer for a clone the folder is inside of
            return NO_CHECKOUT, "is no git checkout"
        try:
            head = self._git("rev-parse", "HEAD")
            # The ignored files too: Claude Code reads the folder as it is, whatever git thinks of a file in it.
            found = self._git("status", "--porcelain", "--untracked-files=all", "--ignored").splitlines()
        except commands.CommandFailed as failed:
            return NO_CHECKOUT, "is no git checkout: " + " ".join(str(failed).split())
        # Python's cache is no change: the plugin's own scripts leave it there.
        changes = [line[3:] for line in found if "__pycache__" not in line[3:].strip('"').split("/")]
        if changes:
            return CHANGED, "not as the commit has it: " + ", ".join(changes)
        return SAME if head == self.commit else MOVED, "at " + head[:7]

    def _marketplace(self, run):
        """Where Claude Code has the marketplace of that name from; "" where it knows none."""
        entry = plugins.marketplaces(run).get(self.plugin.marketplace, {})
        return next((entry[key] for key in ("path", "repo", "url") if entry.get(key)), "")

    def pin(self, run):
        """Have the checkout at the commit, and the marketplace be it. A plugin installed from anything else, code nobody
        read, is taken off, and before the rest changes: a run cut off at any point leaves none, or one of the commit."""
        for left in (self._beside("new"), self._beside("old")):  # an earlier run's, cut off
            delete(left)
        state, why = self.look(run)
        if state in LEFT_ALONE:
            raise RuntimeError("%s %s, so it is left as it is" % (run.show(self.folder), why))
        if state == SAME:
            return
        if state != ELSEWHERE:
            self._fetch()  # before anything is taken off, as it needs the network
        if plugins.find(run, self.plugin).state != plugins.MISSING:
            plugins.uninstall(run, self.plugin)
        if state != ELSEWHERE:
            self._put()
            report.line("put %s at %s" % (run.show(self.folder), self.commit[:7]))
        if self.look(run)[0] == ELSEWHERE:
            plugins.add_marketplace(run, self.plugin)

    def _fetch(self):
        """Have a new checkout ready beside the folder. Why not in place: one cut off half way would read as changed by
        the person, and so stay as it is for good."""
        self.folder.parent.mkdir(parents=True, exist_ok=True)
        # Why it can ask nobody: the repository is public, so a question only means that it is gone.
        commands.output("git", "-c", "credential.helper=", "clone", "--quiet", "--no-checkout", self.url,
                        self._beside("new"), env={"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": ""}, timeout=600)
        commands.output("git", "-C", self._beside("new"), "checkout", "--quiet", "--detach", self.commit)

    def _put(self):
        """Have the new checkout take the folder's place."""
        if self.folder.exists():
            move(self.folder, self._beside("old"))
        move(self._beside("new"), self.folder)
        delete(self._beside("old"))

    def _beside(self, what):
        return self.folder.with_name("%s.claude-setup-%s" % (self.folder.name, what))

    def _git(self, *args):
        said = commands.output("git", "--no-optional-locks", "-C", self.folder, *args)
        return said.decode("utf-8", "replace").rstrip("\n")  # a line of status may start with a space

    def row(self, run, name):
        """The row, called name, of the checkout and the marketplace; the plugin itself has plugins.row()."""
        repair = ""
        try:
            state, why = self.look(run)
        except commands.CommandFailed as failed:
            state, why = "", "unreadable: %s" % failed
        if state in LEFT_ALONE:
            repair = "move %s away, then run the installer again" % run.show(self.folder)
        return report.Row(name, "%s at %s, as the marketplace of %s" % (run.show(self.folder), self.commit[:7], self.id),
                          why, report.OK if state == SAME else report.FAIL, repair)


def delete(checkout):
    for path in (checkout / ".git/objects").rglob("*"):
        path.chmod(0o700)  # git writes them read-only, which on Windows no delete gets past
    remove(checkout)
