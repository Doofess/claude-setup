"""The scratch PC the new installer's tests run `install.py` on, on Windows, macOS and Linux alike (#522, spec #512).

A test module puts its own folder on sys.path, imports this bare and derives from InstallerTest, whose setUp makes
`self.pc`. The installer runs as its own process, as a person starts it, and a test reads what a person could: the
files in `pc.home`, the calls the fakes got, the output and the exit code.

    self.pc.fake("claude", "print('2.1.357')")   # a command on the PC: Python that runs after its call is recorded
    ran = self.pc.install("--replace-existing")  # ran.code, ran.out, ran.err
    self.pc.calls("claude")                      # each call's arguments
    self.pc.row("Global rules file")["status"]   # one row of --check --json

Nothing real is in reach: PATH holds the fakes, git and Python alone, so any other command is missing until a test fakes
it, and every folder a program finds through its environment is the scratch PC's own.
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

ROOT = Path(__file__).resolve().parent.parent
# What the scratch clone holds of this checkout. A ticket whose module reads another file of the repo adds it here.
CLONE_HOLDS = ("install.py", "installer", "global", "plugins", "skills", "workflows")
# The commands every scratch PC has, name to the Python its fake runs. A ticket whose step calls a command in every
# install adds the answer of a PC where all is well, so the other tickets' tests stay green.
EVERY_PC = {}
# What Windows needs in the environment for a program to start at all; nothing else of the real one gets through.
KEPT = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT")
WINDOWS = os.name == "nt"


class Ran(NamedTuple):
    code: int
    out: str
    err: str


@functools.cache
def template():
    """This checkout's working files as a clone with one commit on main, made once a process and copied to each PC.
    Why the working files, not a git clone of the checkout: a test must see an edit nobody committed yet."""
    folder = tempfile.TemporaryDirectory(prefix="installer-template-")
    clone = Path(folder.name, "clone")
    for name in CLONE_HOLDS:
        source = ROOT / name
        if source.is_dir():
            shutil.copytree(source, clone / name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            clone.mkdir(exist_ok=True)
            shutil.copy(source, clone)
    return folder, clone


class PC:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()  # macOS's temp folder is behind a link, and Windows may give a short name
        self.home, self.bin, self.tmp = (self.folder / name for name in ("home", "bin", "tmp"))
        for made in (self.home, self.bin, self.tmp):
            made.mkdir()
        self.lock = self.folder / "machine.lock"
        self.env = {name: os.environ[name] for name in KEPT if name in os.environ}
        self.env.update(
            HOME=str(self.home), USERPROFILE=str(self.home), APPDATA=str(self.home / "AppData" / "Roaming"),
            LOCALAPPDATA=str(self.home / "AppData" / "Local"), TMPDIR=str(self.tmp), TEMP=str(self.tmp),
            TMP=str(self.tmp), LEAD_MACHINE_LOCK=str(self.lock), GIT_CONFIG_NOSYSTEM="1",
            PATH=os.pathsep.join([str(self.bin), *self._programs()]))
        self.clone = self.folder / "clone"
        source = template()[1]
        if not (source / ".git").exists():
            self.git("init", "-q", "-b", "main", at=source)
            self.commit(at=source)
        shutil.copytree(source, self.clone)
        for name, body in EVERY_PC.items():
            self.fake(name, body)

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
        """Put the command `name` on the PC: it records its arguments, then runs body, Python that has them in `args`."""
        script = self.folder / ("fake-%s.py" % name)
        script.write_text(
            "import json, sys\nargs = sys.argv[1:]\nwith open(%r, 'a', encoding='utf-8') as f:\n"
            "    f.write(json.dumps(args) + '\\n')\n%s\n" % (str(self._calls(name)), body), encoding="utf-8")
        if WINDOWS:
            (self.bin / (name + ".cmd")).write_text('@"%s" -I -S "%s" %%*\n' % (sys.executable, script))
        else:
            command = self.bin / name
            command.write_text('#!/bin/sh\nexec "%s" -I -S "%s" "$@"\n' % (sys.executable, script))
            command.chmod(0o755)

    def patch(self, code):
        """Run code at the start of each Python the installer is, before install.py: for what a test cannot arrange
        from outside, an old Python, being root or a crash half way."""
        folder = self.folder / "patch"
        folder.mkdir(exist_ok=True)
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
    def python(self, *args, env=None):
        done = subprocess.run([sys.executable, *map(str, args)], env={**self.env, **(env or {})}, cwd=self.folder,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)
        return Ran(done.returncode, done.stdout, done.stderr)

    def install(self, *args, clone=None, env=None):
        return self.python((clone or self.clone) / "install.py", *args, env=env)

    def start(self, *args):
        """The installer started and not waited for; its stdout and stderr are pipes."""
        return self._start(self.clone / "install.py", *args)

    def _start(self, *args):
        return subprocess.Popen([sys.executable, *map(str, args)], env=self.env, cwd=self.folder, text=True,
                                encoding="utf-8", stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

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
        for top in (self.home, self.clone, self.tmp):
            for path in [top, *top.rglob("*")]:
                if path.is_file():
                    seen[path] = (path.stat().st_mtime_ns, path.read_bytes())
                elif path.exists():
                    seen[path] = "folder"
        return seen


class InstallerTest(unittest.TestCase):
    def setUp(self):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("the installer refuses to run as root, and this suite runs as root")
        folder = tempfile.TemporaryDirectory(prefix="installer-pc-")
        self.addCleanup(folder.cleanup)
        self.pc = PC(folder.name)

    def assertUnchanged(self, before):
        """Nothing was written, removed or touched since the snapshot before."""
        now = self.pc.snapshot()
        self.assertEqual([str(path) for path in {**before, **now} if before.get(path) != now.get(path)], [])
