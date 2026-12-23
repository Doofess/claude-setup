"""The setup's own plugins, each a copy of its folder in plugins/ under ~/.claude/claude-setup-plugins, which a command
loads from there by --plugin-dir. A part has its copy made in install(), as whole folders are not files()'s to say."""
import os
import shutil
import time

from . import report


class PluginCopy:
    def __init__(self, name):
        self.name = name
        self.source = "plugins/" + name

    def at(self, run):
        """The folder of the copy. Why it never moves: running sessions load from it, and tests/run.py, the
        setup-review workflow and people start the lead plugin's machine_lock.py by this path."""
        return run.claude / "claude-setup-plugins" / self.name

    def differs(self, run):
        """The files of the copy that are not as the checked-out commit has them, by name. Python's cache is none: the
        plugin's own scripts leave it there."""
        copy, wanted = self.at(run), run.checkout.files(self.source)
        held = {path.relative_to(copy).as_posix(): path for path in copy.rglob("*")
                if path.is_file() and "__pycache__" not in path.parts}
        return sorted(name for name in {*wanted, *held}
                      if name not in held or name not in wanted or held[name].read_bytes() != wanted[name])

    def install(self, run):
        """Make the copy the commit's plugin, in one move of a whole folder. Why: a session that started while files
        were written one by one, or after a run that failed half way, would load a plugin with no merge gate."""
        copy = self.at(run)
        new, old = (copy.with_name(copy.name + end) for end in (".claude-setup-new", ".claude-setup-old"))
        if old.exists() and not copy.exists():  # a run was cut off between the two moves
            move(old, copy)
        remove(new)
        remove(old)
        if not self.differs(run):
            return
        try:
            for name, data in run.checkout.files(self.source).items():
                (new / name).parent.mkdir(parents=True, exist_ok=True)
                (new / name).write_bytes(data)
            there = copy.exists()
            if there:
                move(copy, old)
            try:
                move(new, copy)
            except OSError:
                if there:
                    move(old, copy)
                raise
        except OSError:
            shutil.rmtree(new, ignore_errors=True)
            raise
        shutil.rmtree(old, ignore_errors=True)  # what is left of it, the next run removes
        report.line("%s %s" % ("replaced" if there else "wrote", run.show(copy)))

    def row(self, run, title):
        differs = self.differs(run) if self.at(run).is_dir() else None
        actual = "missing" if differs is None else "differs: " + ", ".join(differs) if differs else "the commit's"
        return report.Row(title, "the commit's plugins/%s in %s" % (self.name, run.show(self.at(run))), actual,
                          report.OK if differs == [] else report.FAIL)


def move(source, to):
    """Rename a folder. Why more than one try: Windows refuses it while any program has a file of it open, as a virus
    scanner does for a moment with new ones."""
    for wait in (0.1, 0.2, 0.4, 0.8, 1.6, None):
        try:
            return os.rename(source, to)
        except PermissionError:
            if wait is None:
                raise
            time.sleep(wait)


def remove(folder):
    if folder.exists():
        shutil.rmtree(folder)
