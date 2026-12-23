"""One run of the installer, as each part gets it: the options, the clone, the PC's folders, and the one way to write."""
import contextlib
import os
import re
import shutil
import time
from pathlib import Path

from . import report
from .state import State

SAME, MISSING, DIFFERS = "same", "missing", "differs"


class Run:
    def __init__(self, checkout, args):
        self.checkout, self.args = checkout, args
        self.home = Path.home()
        self.claude = self.home / ".claude"
        self.failures = []
        self._files, self._unread, self._state, self._backup = {}, {}, None, None

    @property
    def state(self):
        """What the setup wrote here before; StateUnreadable when its file cannot say."""
        if self._state is None:
            self._state = State(self.claude / "claude-setup-state.json")
        return self._state

    def show(self, path):
        """path as the person reads it, from ~ where it is in the home."""
        return "~/" + self.name(path) if path.is_relative_to(self.home) else str(path)

    def name(self, path):
        """path as the state file names it, with forward slashes: from the home, or in full where it is outside."""
        return (path.relative_to(self.home) if path.is_relative_to(self.home) else path).as_posix()

    def files(self, part):
        """What part.files() says, asked once a run; nothing, and a failure of the run, when it cannot say, and then
        rows() lets none of the part's rows pass."""
        if part not in self._files:
            self._files[part] = {}
            with self.step(part):
                try:
                    self._files[part] = part.files(self)
                except Exception as error:
                    self._unread[part] = error
                    raise
        return self._files[part]

    @contextlib.contextmanager
    def step(self, part, what=""):
        """Collect what the block raises as a failure of the run, which goes on: one fault never costs the rest, and
        the next run repairs it."""
        try:
            yield
        except Exception as error:
            said = "%s: %s%s" % (part.name, what and what + ": ", error or type(error).__name__)
            self.failures.append(said)
            if not self.args.check:
                report.line("failed: " + said)

    def rows(self, part):
        """The part's rows, or one failing row with why it has none."""
        try:
            rows = part.rows(self)
            # Why: a row reckoned from no files would find nothing wrong and say ok.
            if part in self._unread:
                raise self._unread[part]
            return rows
        except Exception as error:
            return [report.Row(part.name, "a check that runs", "unreadable: %s" % (error or type(error).__name__),
                               report.FAIL)]

    def compare(self, path, data):
        """How the file at path stands against data."""
        try:
            return SAME if path.read_bytes() == data else DIFFERS
        except (FileNotFoundError, NotADirectoryError):
            return MISSING
        except OSError:  # a folder in its place, or a file this person may not read
            return DIFFERS

    def persons(self, parts):
        """The files of the person's that the parts would replace."""
        state = self.state
        return [path for part in parts for path, data in self.files(part).items()
                if not path.is_dir() and self.compare(path, data) == DIFFERS
                and not state.owns(part, self.name(path))]

    def record(self, parts):
        """Record the clone and the files the parts are about to write, all at once and before the first; why it could
        not, or "". Why before: a run that is cut off half way would otherwise take its own files for the person's next
        time."""
        values = self.state.values
        files = {**values.get("files", {})}
        for part in parts:
            files[part.key] = sorted({*files.get(part.key, []), *map(self.name, self.files(part))})
        wanted = {**values, "repo": str(self.checkout.root), "files": files}
        if wanted != values:
            self.state.values = wanted
            try:
                self._put(self.state.path, self.state.text().encode("utf-8"))
            except OSError as error:
                return "nothing was installed, as %s cannot be written: %s" % (self.show(self.state.path), error)
        return ""

    def write(self, path, data):
        """Make path hold data, after a backup of what is there; says so. Nothing to do when it holds it already."""
        state = self.compare(path, data)
        if state == SAME:
            return
        if state == DIFFERS:
            self.back_up(path)
        self._put(path, data)
        report.line("%s %s" % ("replaced" if state == DIFFERS else "wrote", self.show(path)))

    def back_up(self, path):
        """Copy the file into this run's folder in ~/.claude/backups, the first time only: at its place in the home, or
        under outside-home/, its drive a folder there. Call it before a program of someone else's rewrites the file; write() does it itself."""
        if self._backup is None:
            stamp = self.claude / "backups" / time.strftime("claude-setup-%Y%m%d-%H%M%S")
            self._backup, again = stamp, 1
            while self._backup.exists():
                again += 1
                self._backup = stamp.with_name("%s-%d" % (stamp.name, again))
            report.line("backup of what this run replaces: " + self.show(self._backup))
        if path.is_relative_to(self.home):
            copy = self._backup / path.relative_to(self.home)
        else:
            # Why taken apart: a folder joined with a full path is that path, so the file would pass for its own backup.
            copy = self._backup.joinpath("outside-home", *re.findall(r"[^\\/:]+", path.drive),
                                         path.relative_to(path.anchor))
        if not copy.exists():
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, copy)

    def _put(self, path, data):
        """Write path whole or not at all: a new file beside it takes its place in one step."""
        path.parent.mkdir(parents=True, exist_ok=True)
        beside = path.with_name(path.name + ".claude-setup-new")
        try:
            beside.write_bytes(data)
            if os.name != "nt" and path.exists():
                shutil.copymode(path, beside)  # a file only its owner may read stays one
            os.replace(beside, path)
        except OSError:
            beside.unlink(missing_ok=True)
            raise
