"""The programs the setup needs on a PC, each from the system's own package manager: winget, Homebrew, or apt on Ubuntu
and Debian, and from its vendor where that has none. A part lists its own as Tools, calls install() and rows() with them,
and what runs after it finds them by name on PATH. One that is there already is left alone, whatever its version."""
import hashlib
import io
import os
import platform
import shutil
import sys
import tarfile
from pathlib import Path
from typing import NamedTuple

from . import commands, report
from .report import FAIL, KEPT, OK, Row

TERMINAL_PATH = os.environ.get("PATH")  # the person's own, before find() adds to this run's
HOUR = 3600 # the longest a package manager may take: past it, it waits for something nobody will give it


class Winget:
    """A package of winget's, by its id. folders are where it puts the command, each a folder variable of Windows' and a
    path under it, which may hold a *. asks says that its installer shows Windows' permission prompt."""

    # What winget says where it runs as administrator and the package installs for one user alone, 0x8A15007D.
    NOT_AS_ADMINISTRATOR = 0x8A15007D

    def __init__(self, package, *folders, asks=False):
        self.package, self.places, self.asks = package, folders, asks

    def folders(self, run):
        return [folder for variable, path in self.places if os.environ.get(variable)
                for folder in Path(os.environ[variable]).glob(path)]

    def install(self, run, tool):
        report.line("installing %s with winget%s" % (
            tool.name, ": Windows may ask for your permission" if self.asks else ""))
        done = commands.run("winget", "install", "-e", "--id", self.package, "--source", "winget", "--silent",
                            "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity",
                            live=True, timeout=HOUR)
        if done.returncode & 0xFFFFFFFF == self.NOT_AS_ADMINISTRATOR:
            raise commands.CommandFailed("winget ran as administrator, and it installs %s for one user alone: run this "
                                         "again in a terminal not opened as administrator" % self.package)
        return "winget install %s ended with exit code %#x" % (self.package, done.returncode & 0xFFFFFFFF)

    def repair(self, run, missing):
        return with_manager(run, "winget", "winget,which is App Installer in the Microsoft Store")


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
        return with_manager(run, "brew", "Homebrew (https://brew.sh)")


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
        steps = ["sudo apt-get update", "sudo apt-get install -y ca-certificates wget", "new=$(mktemp -d)",
                 # Each tool to its end before the next, so that a fault with one leaves those before it on the PC.
                 *(step for route in routes for step in (
                     *(step % linux() for step in route.repository),
                     "sudo apt-get update", "sudo apt-get install -y " + route.package))]
        # Why one command and not a line for each step: sudo, asking for the password, would drop the lines pasted after
        # it, and a step that fails must stop the rest. One for all the tools, so that the table prints it once.
        return "run this in a terminal of yours, as it asks for your password, then run %s again:\n\n%s\n" % (
            run.checkout.command(), " && \\\n  ".join(steps))


class Release:
    """A vendor's own release, a .tar.gz with the command in it, for a tool the package manager lacks. It goes in
    ~/.local/bin, which is the person's own, so it needs no password. pins is one of releases.py: by processor, as
    platform.machine() names it, the file's address and its SHA-256."""

    def __init__(self, pins):
        self.pins = pins

    def folders(self, run):
        return [run.home / ".local/bin"]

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
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            [command] = [entry for entry in tar if entry.isfile() and entry.name.rpartition("/")[2] == tool.command]
            data = tar.extractfile(command).read()
        file = self.folders(run)[0] / tool.command
        run.write(file, data)
        file.chmod(0o755)  # a run cut off before this has it done by the next, as no file that cannot run is found
        return "%s is written" % run.show(file)

    def none_here(self):
        return "no release of it is pinned for this PC's processor, %s" % platform.machine()

    def repair(self, run, missing):
        return "" if platform.machine() in self.pins else self.none_here() + ": install it by hand"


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
    return "" if shutil.which(manager) else "install %s, then run %s" % (its_name, run.checkout.command())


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
    and repair(), for the row of a tool it did not get."""

    name: str
    command: str
    windows: Winget = None
    macos: Homebrew = None
    linux: Apt | Release = None

    @property
    def route(self):
        return {"win32": self.windows, "darwin": self.macos}.get(sys.platform, self.linux)


def find(run, tool):
    """The tool's file and whether PATH has it; (None, False) where the PC lacks it. One in its route's folder alone is
    there too: a terminal keeps the PATH it was opened with, so none open now finds what was installed since."""
    found = shutil.which(tool.command, path=TERMINAL_PATH)
    if found:
        return found, True
    for folder in tool.route.folders(run):
        found = shutil.which(tool.command, path=str(folder))
        if found:
            # What this run does next finds it by name, as a new terminal will.
            if sys.platform == "win32" and not shutil.which(tool.command):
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
            run.note(part, installed=sorted({*run.noted(part).get("installed", []), tool.command}))
            said = tool.route.install(run, tool)
            if not find(run, tool)[0]:
                raise commands.CommandFailed("%s, and there is no %s" % (said, tool.command))


def rows(run, tools):
    """A row for each tool: only whether it is there. Why it is never run to see: gh and PowerShell write files of their
    own as they start, and a check writes nothing."""
    found = {tool: find(run, tool) for tool in tools}
    missing = [tool for tool in tools if not found[tool][0]]
    return [row(run, tool, *found[tool], missing) for tool in tools]


def row(run, tool, found, on_path, missing):
    expected = tool.command + " on PATH"
    if not found:
        return Row(tool.name, expected, "not found", FAIL, unsupported() and "%s: install %s by hand" % (
            unsupported(), tool.name) or tool.route.repair(run, missing))
    if not on_path:
        return Row(tool.name, expected, "%s: %s" % (
            found, "a new terminal finds it" if sys.platform == "win32" else "not on PATH yet"), KEPT)
    return Row(tool.name, expected, found, OK)
