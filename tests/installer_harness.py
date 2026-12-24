"""The scratch PC the new installer's tests run `install.py` on, on Windows, macOS and Linux alike (#522, spec #512).

A test module puts its own folder on sys.path, imports this bare and derives from InstallerTest, whose setUp makes
`self.pc`. The installer runs as its own process, as a person starts it, and a test reads what a person could: the
files in `pc.home`, the calls the fakes got, the output and the exit code.

    PARTS = ("rules",)                           # in the class: the parts the PC's installer has, by module name
    self.pc.fake("claude", "print('2.1.357')")   # a command on the PC: Python that runs after its call is recorded
    self.pc.answer("claude", ["plugin", "list"], "print('[]')")  # the answer to one kind of call alone
    ran = self.pc.install("--replace-existing")  # ran.code, ran.out, ran.err
    self.pc.calls("claude")                      # each call's arguments
    self.pc.row("Global rules file")["status"]   # one row of --check --json

A test names the parts it is about, and the others are not in its clone at all: it neither runs them nor pays for them,
and a new part cannot turn it red. EveryPartTest in test_installer.py runs them all together.

What a part needs of a PC is in a file of its own, tests/installer_parts/<the part's module name>.py, found by itself as
the part is, so no two parts' tickets edit one list. A part that needs nothing has none. It may hold:

    CLONE = ("settings.json",)    the files and folders of the repo the part reads
    def prepare(pc):              the PC on which the part's step goes well: pc.answer(), pc.env["NAME"] = ...,
                                  pc.put(), and pc.choose(someKey=...) for each of the part's options

Several parts may answer calls to one command; two that answer the same call, set the same variable or choose one key of
the config differently stop the test and are named. An answer several parts need is made once, in a module beside this
one: installer_plugin_cli.py is the PC's `claude plugin`, installer_gh.py the account its GitHub CLI is signed in to.

The PC is one whose person has chosen: its config, ~/.claude/claude-setup.json, holds the projects folder and what the
parts' files choose, so an install asks nothing. For one that has not, and one with a person at the terminal:

    self.pc.never_chose()                                     # no config: the PC is not set up yet
    ran = self.pc.install(typed=[str(self.pc.projects), ""])  # a line typed for each question; "" is Enter alone

Nothing real is in reach: PATH holds the fakes, git and Python alone, so any other command is missing until a test fakes
it, and every folder a program finds through its environment is the scratch PC's own. One is not found that way, the
projects folder, and what the installer offers for it on Windows, C:\\dev, is real: a test always names pc.projects.
"""
import contextlib
import functools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import NamedTuple

import support

ROOT = Path(__file__).resolve().parent.parent
EVERY_PART = "every part"  # as PARTS: all there are
# What any scratch clone holds of the checkout, the lock's command among it; what one part reads is its CLONE.
CORE = ("install.py", "installer", "plugins")
# What Windows needs in the environment for a program to start at all; nothing else of the real one gets through.
KEPT = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT")
WINDOWS = os.name == "nt"
# Run at the start of each Python of a run with typed answers: its pipes pass for a person's terminal.
TERMINAL = """import sys
for stream in (sys.stdin, sys.stdout):
    stream.reconfigure(encoding="utf-8")
    stream.isatty = lambda: True
"""


class Ran(NamedTuple):
    code: int
    out: str
    err: str


def names(folder):
    return sorted(path.stem for path in folder.glob("*.py") if path.stem != "__init__")


def shares(root, parts):
    """The part names chosen, sorted, each with its file in tests/installer_parts of the checkout at root, or None."""
    every = names(root / "installer/parts")
    folder = root / "tests/installer_parts"
    chosen = every if parts == EVERY_PART else sorted(parts)
    strays = sorted({*chosen, *names(folder)} - {*every})
    assert not strays, "no installer/parts/ module is named %s" % ", ".join(strays)
    return {part: support.load(str(folder / (part + ".py")), "share_of_" + part)
            if (folder / (part + ".py")).exists() else None for part in chosen}


@functools.cache
def template(root, parts, holds):
    """The working files of the checkout at root, with these parts alone, as a clone with one commit on main, made once
    a process and copied to each PC. Why the working files, not a git clone of the checkout: a test must see an edit
    nobody committed yet."""
    folder = tempfile.TemporaryDirectory(prefix="installer-template-")
    clone = Path(folder.name, "clone")
    for name in holds:
        source, copy = root / name, clone / name
        if source.is_dir():
            shutil.copytree(source, copy, ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
        else:
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, copy)
    for part in {*names(clone / "installer/parts")} - {*parts}:
        (clone / "installer/parts" / (part + ".py")).unlink()
    return folder, clone


class PC:
    def __init__(self, folder, parts=(), root=ROOT):
        self.folder = Path(folder).resolve()  # macOS's temp folder is behind a link, and Windows may give a short name
        self.home, self.bin, self.tmp = (self.folder / name for name in ("home", "bin", "tmp"))
        self.projects = self.folder / "projects"
        for made in (self.home, self.bin, self.tmp, self.projects):
            made.mkdir()
        self.lock = self.folder / "machine.lock"
        self.env = {name: os.environ[name] for name in KEPT if name in os.environ}
        self.env.update(
            HOME=str(self.home), USERPROFILE=str(self.home), APPDATA=str(self.home / "AppData" / "Roaming"),
            LOCALAPPDATA=str(self.home / "AppData" / "Local"), TMPDIR=str(self.tmp), TEMP=str(self.tmp),
            TMP=str(self.tmp), LEAD_MACHINE_LOCK=str(self.lock), GIT_CONFIG_NOSYSTEM="1",
            PATH=os.pathsep.join([str(self.bin), *self._programs()]))
        # Why: a commit, fetch, merge or push starts git's maintenance, which on macOS and Linux goes on once the command
        # has returned, and since git 2.55 still holds .git/objects/maintenance.lock then: a copy of the repository
        # listed the lock, then missed it. Why in this file: git reads it beside ~/.gitconfig, which is a test's own,
        # and in every repository and process of the PC, the installer's git and the far end of a push too.
        config = self.put("xdg/git/config", "[maintenance]\n\tauto = false\n", under=self.folder)
        self.env["XDG_CONFIG_HOME"] = str(config.parent.parent)
        self.clone = self.folder / "clone"
        chosen = shares(root, parts)
        holds = sorted({*CORE, *(name for share in chosen.values() for name in getattr(share, "CLONE", ()))})
        source = template(root, tuple(chosen), tuple(holds))[1]
        if not (source / ".git").exists():
            self.git("init", "-q", "-b", "main", at=source)
            self.commit(at=source)
        shutil.copytree(source, self.clone)
        self._answers = {}  # each fake's name to its answers: the first arguments of a call to the body it runs
        self._preparing = ""
        self.config = self.home / ".claude/claude-setup.json"
        self.choose(projectsFolder=str(self.projects))
        for part, share in chosen.items():
            if hasattr(share, "prepare"):
                before, self._preparing = dict(self.env), part
                share.prepare(self)
                for name, value in before.items():
                    # Why: the part that set it first would run with the other's value, and only when both are there.
                    assert self.env.get(name) == value, "%s and an earlier part or the harness set %s, differently" % (
                        part, name)
        self._preparing = ""

    def _programs(self):
        """What puts git and Python on PATH after the fakes, and as little else as can be: on Windows, where a link needs
        a right a person may lack, their own folders; elsewhere links beside the fakes, as /usr/bin holds everything."""
        git = shutil.which("git")
        if WINDOWS:
            return [os.path.dirname(git), os.path.dirname(sys.executable)]
        (self.bin / "git").symlink_to(git)
        (self.bin / "python3").symlink_to(sys.executable)
        return []

    # ---- What a test sets up ----
    def fake(self, name, body=""):
        """Put the command `name` on the PC: it records its arguments, then runs body, Python that has them in `args`.
        It takes the place of every answer the parts' files gave."""
        if not self._preparing:
            self._answers.pop(name, None)
        self.answer(name, (), body)

    def answer(self, name, to, body=""):
        """As fake(), for the calls whose first arguments are `to` alone, beside the command's other answers: the one
        that names the most arguments answers. A call nothing answers fails, saying so."""
        answers = self._answers.setdefault(name, {})
        to = tuple(to)
        # Why only here: a test may change its parts' answers, but one part never another's without anyone knowing.
        assert not self._preparing or answers.get(to, body) == body, "%s and an earlier part answer %s, differently" % (
            self._preparing, " ".join([name, *to]))
        answers[to] = body
        script = self.folder / ("fake-%s.py" % name)
        script.write_text(
            "import json, sys\nargs = sys.argv[1:]\nwith open(%r, 'a', encoding='utf-8') as f:\n"
            "    f.write(json.dumps(args) + '\\n')\nfor to, body in %r:\n    if tuple(args[:len(to)]) == to:\n"
            "        exec(compile(body, %r, 'exec'))\n        break\nelse:\n"
            "    sys.exit('nothing on the scratch PC answers ' + ' '.join([%r, *args]))\n" % (
                str(self._calls(name)), sorted(answers.items(), key=lambda one: -len(one[0])), "the fake " + name, name),
            encoding="utf-8")
        if WINDOWS:
            (self.bin / (name + ".cmd")).write_text('@"%s" -I -S "%s" %%*\n' % (sys.executable, script))
        else:
            command = self.bin / name
            command.unlink(missing_ok=True)  # a link there is git's or Python's own: writing would go through it
            command.write_text('#!/bin/sh\nexec "%s" -I -S "%s" "$@"\n' % (sys.executable, script))
            command.chmod(0o755)

    def off_path(self, name):
        """Move the fake `name` to ~/.local/bin, where the terminal the installer runs in does not look: a PC on which that
        program's own installer has just run. Its answers go first, as answer() puts it back on PATH."""
        file = name + (".cmd" if WINDOWS else "")
        folder = self.home / ".local/bin"
        folder.mkdir(parents=True, exist_ok=True)
        return (self.bin / file).replace(folder / file)

    def choices(self):
        """What the PC's config holds; nothing where there is none."""
        return json.loads(self.config.read_text("utf-8")) if self.config.exists() else {}

    def choose(self, **choices):
        """Have the PC's config hold these choices, by their keys there, beside the ones it has."""
        held = self.choices()
        for key, value in choices.items():
            assert not self._preparing or held.get(key, value) == value, (
                "%s and an earlier part or the harness choose %s, differently" % (self._preparing, key))
        self.put(self.config.relative_to(self.home).as_posix(), json.dumps({**held, **choices}))

    def never_chose(self):
        """Take the config away: a PC this installer has not set up."""
        self.config.unlink()

    def patch(self, code):
        """Run code at the start of each Python the installer is, before install.py: for what a test cannot arrange
        from outside, an old Python, being root or a crash half way."""
        folder = self.folder / "patch"
        folder.mkdir(exist_ok=True)
        # Why: Python takes its cache for this file's while second and size are the same, so the patch before would run.
        shutil.rmtree(folder / "__pycache__", ignore_errors=True)
        (folder / "sitecustomize.py").write_text(code, encoding="utf-8")
        self.env["PYTHONPATH"] = str(folder)

    def unpatch(self):
        del self.env["PYTHONPATH"]

    def put(self, rel, text, under=None):
        """Write text at rel (its parts split by /) in the home, or under another folder."""
        path = (under or self.home) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def git(self, *args, at=None):
        done = subprocess.run(["git", "-C", str(at or self.clone), "-c", "user.name=t", "-c", "user.email=t@example.com",
                               *args], env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=120)
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    def commit(self, at=None):
        self.git("add", "-A", at=at)
        self.git("commit", "-q", "-m", "x", at=at)

    # ---- The installer ----
    def python(self, *args, env=None, typed=None, at=None):
        stdin = {"stdin": subprocess.DEVNULL} if typed is None else {"input": "".join(line + "\n" for line in typed)}
        done = subprocess.run([sys.executable, *map(str, args)], env={**self.env, **(env or {})}, cwd=at or self.folder,
                              capture_output=True, text=True, encoding="utf-8", timeout=120, **stdin)
        return Ran(done.returncode, done.stdout, done.stderr)

    def install(self, *args, clone=None, env=None, typed=None, at=None):
        """The installer, run to its end: with no terminal, or with a person at one who types these lines. at is the
        folder it is started in."""
        if typed is not None:
            env = {**(env or {}), **self._terminal(typed, args)}
        return self.python((clone or self.clone) / "install.py", *args, env=env, typed=typed, at=at)

    def start(self, *args, typed=None):
        """The installer started and not waited for; its stdout and stderr are pipes. typed is as install() has it."""
        started = self._start(self.clone / "install.py", *args, env=self._terminal(typed, args) if typed else {})
        started.stdin.write("".join(line + "\n" for line in typed or ()))
        started.stdin.flush()
        return started

    def _start(self, *args, env=()):
        return subprocess.Popen([sys.executable, *map(str, args)], env={**self.env, **dict(env)}, cwd=self.folder,
                                text=True, encoding="utf-8", stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)

    def _terminal(self, typed, args):
        """The environment in which a run's pipes pass for a terminal at which these lines are typed."""
        # Why: Enter at the projects folder's question takes what is offered, on Windows the person's real C:\dev.
        asked = "projectsFolder" not in self.choices() and "--projects-folder" not in args
        assert not (asked and "" in typed) or Path(typed[0]).is_absolute(), "type the projects folder in full, first"
        assert "PYTHONPATH" not in self.env, "a run is patched or typed into, not both"
        return {"PYTHONPATH": str(self.put("terminal/sitecustomize.py", TERMINAL, under=self.folder).parent)}

    @property
    def lock_command(self):
        """What runs a command under the PC's machine-wide lock, before that command."""
        return ("-I", "-S", self.clone / "plugins/lead/scripts/machine_lock.py", sys.executable)

    @contextlib.contextmanager
    def lock_held(self):
        """Someone else's command holds the PC's machine-wide lock for the block."""
        holder = self._start(*self.lock_command, "-c", "import sys; print('held', flush=True); sys.stdin.read()")
        try:
            assert holder.stdout.readline() == "held\n"
            yield
        finally:
            holder.communicate(timeout=60)  # closes its stdin, which ends it

    # ---- What a test reads ----
    def checked(self, *args):
        """The document `--check --json` prints."""
        return json.loads(self.install("--check", "--json", *args).out)

    def row(self, name):
        """The one row of that name."""
        found = [row for row in self.checked()["rows"] if row["name"] == name]
        assert len(found) == 1, (name, found)
        return found[0]

    def _calls(self, name):
        return self.folder / ("calls-%s.jsonl" % name)

    def calls(self, name):
        """The arguments of each call the fake `name` got, in order."""
        log = self._calls(name)
        return [json.loads(line) for line in log.read_text("utf-8").splitlines()] if log.exists() else []

    def snapshot(self):
        """Every folder and file of the PC the installer could write, with each file's bytes and time, for
        InstallerTest.assertUnchanged. The lock's file, which every install run writes, is a test's own to look at."""
        seen = {}
        for top in (self.home, self.clone, self.tmp, self.projects):
            for path in [top, *top.rglob("*")]:
                if path.is_file():
                    seen[path] = (path.stat().st_mtime_ns, path.read_bytes())
                elif path.exists():
                    seen[path] = "folder"
        return seen


class InstallerTest(unittest.TestCase):
    PARTS = ()  # the parts self.pc's installer has, by module name: those the class tests

    def setUp(self):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("the installer refuses to run as root, and this suite runs as root")
        self.pc = self.make_pc(self.PARTS)

    def make_pc(self, parts, root=ROOT):
        """Another scratch PC, whose clone is of the checkout at root."""
        folder = tempfile.TemporaryDirectory(prefix="installer-pc-")
        self.addCleanup(folder.cleanup)
        return PC(folder.name, parts, root)

    def link(self, rel, to):
        """Make rel, in the home, a link to the file `to`; the test is skipped where the system allows no link."""
        link = self.pc.home / rel
        link.parent.mkdir(parents=True, exist_ok=True)
        try:
            link.symlink_to(to)
        except OSError as error:
            self.skipTest("this account may make no link: %s" % error)
        return link

    def assertUnchanged(self, before):
        """Nothing was written, removed or touched since the snapshot before."""
        now = self.pc.snapshot()
        self.assertEqual([str(path) for path in {**before, **now} if before.get(path) != now.get(path)], [])
