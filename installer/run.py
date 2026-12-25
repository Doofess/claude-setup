"""One run of the installer, as each part gets it: the options, the clone, the PC's folders, and the one way to write."""
import contextlib
import os
import re
import shutil
import time
from pathlib import Path

from . import jsonfile, report
from .config import Config, needed
from .state import State

SAME, MISSING, DIFFERS = "same", "missing", "differs"


class Run:
    def __init__(self, checkout, args):
        self.checkout, self.args = checkout, args
        self.home = Path.home()
        self.claude = self.home / ".claude"
        self.config_path = self.claude / "claude-setup.json"
        self.failures = []
        self.choices = {}  # each option's value by its key, None where there is none; a part reads the person's here
        # config.settle()'s: what the config is to hold, the options it lacks, and those the PC had an earlier answer to
        self.answers, self.unanswered, self.carried = {}, {}, []
        self.unread = {}  # each part whose files() could not say, to why; files() below fills it
        self._files, self._config, self._state, self._backup = {}, None, None, None

    @property
    def config(self):
        """The config's file, for config.py: a part reads choices. Unreadable when it cannot be read."""
        if self._config is None:
            self._config = Config(self.config_path)
        return self._config

    @property
    def state(self):
        """What the setup wrote here before; Unreadable when its file cannot say."""
        if self._state is None:
            self._state = State(self.claude / "claude-setup-state.json")
        return self._state

    def read(self):
        """Read both files now; Unreadable when one cannot be."""
        return self.config, self.state

    def on(self, parts):
        """The parts this PC has, by the person's choices and its system."""
        return [part for part in parts if not {*needed(part)} & {*self.unanswered} and part.on(self)]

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
                    self.unread[part] = error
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
            if part in self.unread:
                raise self.unread[part]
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
        """Record the choices, then the clone and the files the parts are about to write, all at once and before the
        first; why it could not, or "". Why before: a run that is cut off half way would otherwise ask again, and take
        its own files for the person's next time."""
        files = {**self.state.values.get("files", {})}
        for part in parts:
            now = [*map(self.name, self.files(part))]
            if part in self.unread:
                # Why its list stays as it is: from no files the run would forget its own, or, where there is no list
                # yet, write one that makes all install.ps1 put here the person's.
                continue
            # Why a file it no longer has stays while it is on the PC: the setup put it there, and dropped.remove()
            # forgets it once it is gone. Then the next one of that name is the person's. A part that is off is not
            # here, so all it put on the PC stays the setup's.
            before = {name for name in files.get(part.key, []) if os.path.lexists(self.home / name)}
            files[part.key] = sorted({*before, *now})
        own = {"repo": str(self.checkout.root), "files": files}
        if self.state.old_installer_ran():
            own["movedOver"] = True
        for file, new in ((self.config, self.answers), (self.state, own)):
            try:
                self._save(file, new)
            except OSError as error:
                return "nothing was installed, as %s cannot be written: %s" % (self.show(file.path), error)
        return ""

    def forget(self, part, name):
        """Take the file of that name off the part's list, so that the next one there is the person's."""
        files = self.state.values["files"]
        self._save(self.state, {"files": {**files, part.key: [held for held in files[part.key] if held != name]}})

    def noted(self, part):
        """The part's own facts, as note() left them on this PC."""
        return self.state.values.get("parts", {}).get(part.key, {})

    def note(self, part, **facts):
        """Keep facts of the part's own in the state file, beside those it has; None forgets one. For what files()
        cannot say, a plugin the setup installed say, and before it is done: a run cut off right after it would leave
        what the next run takes for the person's own."""
        kept = {name: fact for name, fact in {**self.noted(part), **facts}.items() if fact is not None}
        self._save(self.state, {"parts": {**self.state.values.get("parts", {}), part.key: kept}})

    def _save(self, file, new):
        """Put new into the config's or the state's values, and the file where that changes them."""
        wanted = {**file.values, **new}
        if wanted != file.values:
            self._put(file.path, jsonfile.data(wanted))
            file.values = wanted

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
            report.line("backup of what this run replaces or removes: " + self.show(self._backup))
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
        """Write path whole or not at all: a new file beside it takes its place in one step. A link stays one, and the
        file it leads to is written, made where it is missing."""
        if path.is_symlink():
            # Why: the new file would take the link's place, and the person's own, in a dotfiles repository say, stay old.
            path = path.resolve()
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
