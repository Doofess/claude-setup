"""The synced folder: the one a sync service keeps the same on the person's PCs, for what those share. Whichever service it
is, the setup only reads and writes files there."""
import os
import platform
import re
import time
from pathlib import Path

from . import onedrive, report
from .options import Folder
from .report import FAIL, OK, Row


class SyncedFolder(Folder):
    def read(self, text):
        path = super().read(text)
        if path.startswith(("\\\\", "//")):
            raise ValueError("Claude Code keeps no memory on a network path: name a folder on a drive")
        return path


# It offers no folder of its own: Enter would put the person's memory in a cloud they never named.
SYNCED_FOLDER = SyncedFolder("syncedFolder", "The folder a sync service shares between your PCs, for Claude's memory and "
                             "your keybindings", optional=True)

# The files kept twice, one line each: the copy, the file it stands beside, the PC and the time, with tabs between.
# install.ps1 reads and writes it too, on a PC that has not moved.
CLASHES = "memory-clashes.txt"


def this_pc():
    """This PC's name, as it can stand in a file's name."""
    # COMPUTERNAME first, Windows' own: install.ps1 and OneDrive name a PC's copies by it.
    name = os.environ.get("COMPUTERNAME") or platform.node().partition(".")[0]
    return re.sub(r"[^\w-]+", "-", name).strip("-") or "PC"


def list_clash(run, copy, name):
    """Tell every PC that copy, this PC's, stands beside name in the shared memory."""
    with open(folder(run) / CLASHES, "a", encoding="utf-8", newline="\n") as listed:
        listed.write("%s\t%s\t%s\t%s\n" % (copy, name, this_pc(), time.strftime("%Y-%m-%dT%H:%M:%S")))


def clashes(run):
    """What the list holds, as (the copy, the file it stands beside, the PC), with forward slashes."""
    listed = folder(run) / CLASHES
    if not listed.is_file():
        return []
    # install.ps1 writes Windows' slashes, which are part of a name elsewhere.
    lines = [line.split("\t") for line in listed.read_text("utf-8-sig", "replace").splitlines()]
    return [(line[0].replace("\\", "/"), line[1].replace("\\", "/"), line[2]) for line in lines
            if len(line) > 2 and line[0]]


def chosen(run):
    """True where the person has a synced folder: what the on() of a part that needs one says."""
    return run.choices[SYNCED_FOLDER.key] is not None


def reachable(run):
    """True where the synced folder is there or make() can make it."""
    return folder(run).is_dir() or folder(run).parent.is_dir()


def folder(run):
    """The synced folder; only for a part that is on, as without the choice there is none."""
    return Path(run.choices[SYNCED_FOLDER.key])


def row(run):
    """The Synced folder row, one for all the parts that keep something there."""
    here = folder(run)
    if not here.is_dir():
        return Row("Synced folder", run.show(here), "not there", FAIL)
    if onedrive.loose(here):
        return Row("Synced folder", run.show(here), "there, but OneDrive may take its files off this PC", FAIL)
    return Row("Synced folder", run.show(here), "there", OK)


def make(run):
    """The synced folder, made where it is missing. A part that keeps something in it calls this first."""
    here = folder(run)
    if not here.is_dir():
        if not reachable(run):
            # Why not made too: it is the service's, and without the service nothing put there leaves this PC.
            raise FileNotFoundError("%s cannot be made, as %s is not there: start the sync service on this PC first, or "
                                    "name another folder with %s" % (run.show(here), run.show(here.parent),
                                                                     SYNCED_FOLDER.flag))
        here.mkdir()
        report.line("made " + run.show(here))
    if onedrive.loose(here):
        onedrive.pin(here)
        report.line("OneDrive always keeps %s on this PC now" % run.show(here))
    return here
