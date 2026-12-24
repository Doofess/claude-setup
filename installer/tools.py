"""The programs the setup needs on a PC, each from the system's own package manager: winget, Homebrew, or apt on Ubuntu
and Debian, and from npm or its vendor where that has none. A part lists its own as Tools, calls install() and rows() with them,
and what runs after it finds them by name on PATH. One that is there already is left alone, whatever its version."""
import hashlib
import io
import os
import platform
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import NamedTuple

from . import commands, report
from .report import FAIL, KEPT, OK, Row

TERMINAL_PATH = os.environ.get("PATH")  # the person's own, before find() adds to this run's
HOUR = 3600 # the longest a package manager may take: past it, it waits for something nobody will give it


class Winget:
    """A package of winget's, by its id. folders are where it puts the command, each a folder variable of Windows' and a
    path under it, which may hold a *. asks says that its installer, or that of a package it needs, may show Windows'
    permission prompt. scope is winget's own --scope, for a package that has to have one named, and switches are what its
    installer gets in place of the package's own. new_terminal is for a package that may go where only a new terminal's
    PATH leads: its repair says to open one."""

    # What winget says where it runs as administrator and the package installs for one user alone, 0x8A15007D.
    NOT_AS_ADMINISTRATOR = 0x8A15007D

    def __init__(self, package, *folders, asks=False, scope="", switches="", new_terminal=False):
        self.package, self.places, self.asks, self.scope, self.switches = package, folders, asks, scope, switches
        self.new_terminal = new_terminal

    def folders(self, run):
        return [folder for variable, path in self.places if os.environ.get(variable)
                for folder in Path(os.environ[variable]).glob(path)]

    def install(self, run, tool):
        report.line("installing %s with winget%s" % (
            tool.name, ": Windows may ask for your permission" if self.asks else ""))
        done = commands.run("winget", "install", "-e", "--id", self.package,
                            *(["--scope", self.scope] if self.scope else []), "--source", "winget",
                            # Its own switches say how quiet it is.
                            *(["--override", self.switches] if self.switches else ["--silent"]),
                            "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity",
                            live=True, timeout=HOUR)
        if done.returncode & 0xFFFFFFFF == self.NOT_AS_ADMINISTRATOR:
            raise commands.CommandFailed("winget ran as administrator, and it installs %s for one user alone: run this "
                                         "again in a terminal not opened as administrator" % self.package)
        return "winget install %s ended with exit code %#x" % (self.package, done.returncode & 0xFFFFFFFF)

    def repair(self, run, missing):
        repair = with_manager(run, "winget", "winget, which is App Installer in the Microsoft Store")
        if self.new_terminal and not repair:
            return "open a new terminal, then run %s again" % run.checkout.command()
        return repair


class Npm:
    """A package of npm's, installed for the person on Windows. Its command is where npm puts one by default there; where
    the person moved that, PATH has it. NODE, below, brings npm, so a part lists that one before it."""

    def __init__(self, package):
        self.package = package

    def folders(self, run):
        return [Path(os.environ["APPDATA"], "npm")]

    def install(self, run, tool):
        report.line("installing %s with npm" % tool.name)
        done = commands.run("npm", "install", "-g", self.package, live=True, timeout=HOUR)
        return "npm install -g %s ended with exit code %d" % (self.package, done.returncode)

    def repair(self, run, missing):
        if not commands.find("node"):
            return NODE.route.repair(run, missing)
        # The Node there is the person's, whatever it lacks, and one more beside it could hide it.
        return with_manager(run, "npm", "npm, which Node's own installer (https://nodejs.org) has, and open a new terminal")


class Homebrew:
    """A formula of Homebrew's."""

    def __init__(self, formula):
        self.formula = formula

    def folders(self, run):
        return []  # beside brew itself, so where brew is found its commands are

    def install(self, run, tool):
        report.line("installing %s with Homebrew" % tool.name)
        done = commands.run("brew", "install", self.formula, live=True, timeout=HOUR)
        return "brew install %s ended with exit code %d" % (self.formula, done.returncode)

    def repair(self, run, missing):
        # Both ways, as from here a Homebrew this terminal is too old to find looks like none.
        return with_manager(run, "brew", "Homebrew (https://brew.sh), or open a new terminal if it is installed")


class Apt:
    """A package in its vendor's own apt repository, on Ubuntu and Debian. Getting it takes sudo, which the setup never
    runs (#512), so its row has the person run the whole of it. repository is the shell commands that add the
    repository, with %(ID)s and %(VERSION_ID)s of the system's os-release, and with $new, an empty folder for what they
    download. lacks is an ID and a processor the repository has no package for, and the vendor's page on other ways."""

    def __init__(self, package, *repository, lacks=("", "", "")):
        self.package, self.repository, self.lacks = package, repository, lacks

    def folders(self, run):
        return []

    @property
    def lacking(self):
        return (linux()["ID"], platform.machine()) == self.lacks[:2]

    def repair(self, run, missing):
        if self.lacking:
            return "its vendor's repository has no %s for this system on ARM: install it by hand, as %s says" % (
                self.package, self.lacks[2])
        routes = [tool.route for tool in missing if isinstance(tool.route, Apt) and not tool.route.lacking]
        steps = ["sudo apt-get update", "sudo apt-get install -y ca-certificates wget",
                 # Why in ( ): its end, whichever step it comes at, takes the folder away, and the person's shell, which
                 # goes on, keeps no trap. The second trap is for a shell that a Ctrl+C ends without its EXIT.
                 "(new=$(mktemp -d)", "trap 'rm -r \"$new\"' EXIT", "trap 'exit 1' HUP INT TERM",
                 # Each tool to its end before the next, so that a fault with one leaves those before it on the PC.
                 *(step for route in routes for step in (
                     *(step % linux() for step in route.repository),
                     "sudo apt-get update", "sudo apt-get install -y " + route.package))]
        # Why one command and not a line for each step: sudo, asking for the password, would drop the lines pasted after
        # it, and a step that fails must stop the rest. One for all the tools, so that the table prints it once.
        return "run this in a terminal of yours, as it asks for your password, then run %s again:\n\n%s\n" % (
            run.checkout.command(), " && \\\n  ".join(steps) + ")")


class Release:
    """A vendor's own release, a .tar.gz or a .zip with the command in it, for a tool the package manager lacks. It goes
    in a folder of the person's own, so it needs no password: ~/.local/bin, or what folder says when it is called. pins
    is one of releases.py: by processor, as platform.machine() names it, the file's address and its SHA-256."""

    def __init__(self, pins, folder=None):
        self.pins, self.folder = pins, folder

    def folders(self, run):
        return [self.folder() if self.folder else run.home / ".local/bin"]

    def install(self, run, tool):
        url, pinned = self.pins.get(platform.machine(), ("", ""))
        if not url:
            raise commands.CommandFailed(self.none_here())
        report.line("downloading %s from %s" % (tool.name, url))
        data = download(url)
        found = hashlib.sha256(data).hexdigest()
        if found != pinned:
            raise commands.CommandFailed("%s was not installed, as its SHA-256 is %s, not the pinned %s" % (
                url, found, pinned))
        file = self.folders(run)[0] / (tool.command + (".exe" if sys.platform == "win32" else ""))
        run.write(file, unpacked(url, data, file.name))
        file.chmod(0o755)  # a run cut off before this has it done by the next, as no file that cannot run is found
        return "%s is written" % run.show(file)

    def none_here(self):
        return "no release of it is pinned for this PC's processor, %s" % platform.machine()

    def repair(self, run, missing):
        return "" if platform.machine() in self.pins else self.none_here() + ": install it by hand"


def unpacked(url, data, name):
    """The one file of that name in a release, whichever folder of it that is in."""
    if url.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            [file] = [entry for entry in archive.namelist() if entry.rpartition("/")[2] == name]
            return archive.read(file)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        [file] = [entry for entry in tar if entry.isfile() and entry.name.rpartition("/")[2] == name]
        return tar.extractfile(file).read()


def download(url):
    # Imported here, as few runs download anything and it takes longer to import than all the rest.
    import urllib.request

    try:
        with urllib.request.urlopen(url, timeout=60) as answer:
            return answer.read()
    except OSError as error:
        raise commands.CommandFailed("%s: %s" % (url, error)) from error


def with_manager(run, manager, its_name):
    """A missing tool's repair, given its package manager: the next run, which is every row's own, once the PC has the
    manager."""
    return "" if commands.find(manager) else "install %s, then run %s" % (its_name, run.checkout.command())


def linux():
    """This Linux's os-release, which says which one it is. Debian testing gives no VERSION_ID, and some have no file."""
    release = {"ID": "unknown", "VERSION_ID": "unknown"}
    try:
        return {**release, **platform.freedesktop_os_release()}
    except OSError:
        return release


def unsupported():
    """Why this system gets no tools, or ""."""
    if sys.platform in ("win32", "darwin") or linux()["ID"] in ("ubuntu", "debian"):
        return ""
    return "only Ubuntu and Debian are supported, and this is another system"


class Tool(NamedTuple):
    """name is its row's, command what finds it, and windows, macos and linux how each system gets it: one of the
    classes above, each with folders() (where it may put the command besides PATH), install() (which says how that went)
    and repair(), for the row of a tool it did not get. by_path is of a tool no PATH ever has, which is called by its full
    path. version is of a Python under its launcher, py: the switch that starts it, as py alone may start others."""

    name: str
    command: str
    windows: Winget | Npm | Release = None
    macos: Homebrew = None
    linux: Apt | Release = None
    by_path: bool = False
    version: str = ""

    @property
    def route(self):
        return {"win32": self.windows, "darwin": self.macos}.get(sys.platform, self.linux)

    @property
    def typed(self):
        """What the person would type to start it."""
        return " ".join(filter(None, [self.command, self.version]))

    def at(self, path):
        """Its file on that PATH, or None."""
        found = commands.find(self.command, path)
        return found if found and (not self.version or starts(found, self.version)) else None


# Why the scope: the package has a second installer, which winget takes where the person set it to install for one user, and
# which unpacks in a folder of winget's named after its version, where the same run would not find it. Why new_terminal: its
# installer goes where an earlier Node of its was.
NODE = Tool("Node", "node", windows=Winget("OpenJS.NodeJS", ("ProgramFiles", "nodejs"), scope="machine", asks=True,
                                           new_terminal=True))

# Why it is told not to: the py there may be Python's own install manager, which, asked to start a Python on a PC with
# none, installs one, and a check changes nothing.
NO_NEW_PYTHON = {"PYTHON_MANAGER_AUTOMATIC_INSTALL": "false"}


def starts(launcher, version):
    try:
        return not commands.run(launcher, version, "-I", "-S", "-B", "-c", "pass", env=NO_NEW_PYTHON, timeout=60).returncode
    except commands.CommandFailed:
        return False


def find(run, tool):
    """The tool's file and whether PATH has it; (None, False) where the PC lacks it. One in its route's folder alone is
    there too: a terminal keeps the PATH it was opened with, so none open now finds what was installed since."""
    found = tool.at(TERMINAL_PATH)
    if found:
        return found, True
    for folder in tool.route.folders(run):
        found = tool.at(str(folder))
        if found:
            # What this run does next finds it by name, as a new terminal will.
            if sys.platform == "win32" and not commands.find(tool.command):
                os.environ["PATH"] += os.pathsep + str(folder)
            return found, False
    return None, False


def install(run, part, tools):
    """Get each tool the PC lacks, one's failure costing no other: what a part's install() calls."""
    if unsupported():
        report.line(unsupported() + ", so no tool is installed")
        return
    missing = [tool for tool in tools if not find(run, tool)[0]]
    for tool in missing:
        if isinstance(tool.route, Apt):
            report.line("%s: yours to install, as the end of this run says" % tool.name)
            continue
        with run.step(part, tool.name):
            record(run, part, tool.typed)
            said = tool.route.install(run, tool)
            if not find(run, tool)[0]:
                raise commands.CommandFailed("%s, and there is no %s" % (said, tool.typed))


def record(run, part, name):
    """Have the state file say that the setup installed it: called just before, as a run may be cut off."""
    run.note(part, installed=sorted({*run.noted(part).get("installed", []), name}))


def rows(run, tools):
    """A row for each tool: only whether it is there. Why none but Python is run to see: gh and PowerShell write files of
    their own as they start, and a check writes nothing."""
    found = {tool: find(run, tool) for tool in tools}
    missing = [tool for tool in tools if not found[tool][0]]
    return [row(run, tool, *found[tool], missing) for tool in tools]


def row(run, tool, found, on_path, missing):
    expected = tool.typed + (" in its own folder" if tool.by_path else " on PATH")
    if not found:
        return Row(tool.name, expected, "not found", FAIL, unsupported() and "%s: install %s by hand" % (
            unsupported(), tool.name) or tool.route.repair(run, missing))
    if not on_path and not tool.by_path:
        return Row(tool.name, expected, "%s: %s" % (
            found, "a new terminal finds it" if sys.platform == "win32" else "not on PATH yet"), KEPT)
    return Row(tool.name, expected, found, OK)
