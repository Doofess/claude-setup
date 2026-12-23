"""What is OneDrive's alone about the synced folder (#512): Windows can take the content of its files off the PC until
someone opens them, which pinning rules out, and a file two PCs changed is kept as <name>-<PC name> beside the file."""
import os
import re
from pathlib import Path

from . import commands

PINNED = 0x80000  # FILE_ATTRIBUTE_PINNED: Explorer's "Always keep on this device"


def holds(folder):
    """True for a folder in OneDrive: its Windows program sets the variables, and everywhere its own folder has the name,
    with the company's after it for a work account."""
    homes = [os.environ.get(name) for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")]
    return any(home and folder.is_relative_to(home) for home in homes) or any(
        re.fullmatch(r"OneDrive( ?- ?.+)?", part, re.IGNORECASE) for part in folder.parts)


def loose(folder):
    """True where OneDrive may take the folder's files off this PC: a session's memory would then wait for the network."""
    return os.name == "nt" and holds(folder) and not folder.stat().st_file_attributes & PINNED


def pin(folder):
    """Keep the folder and all in it on this PC."""
    # Why two calls: attrib <folder> /S /D takes the folder alone, and <folder>\* only what is in it.
    commands.output("attrib", "-U", "+P", folder, "/D")
    commands.output("attrib", "-U", "+P", folder / "*", "/S", "/D")
    if loose(folder):  # attrib ends well even where it found nothing
        raise OSError("attrib did not pin %s" % folder)


def copy_of(file, pcs):
    """The name of the file that file is OneDrive's conflict copy of, or None. Why only with a PC's name we know, and only
    beside that file: feedback-tests.md is a memory of its own, not a copy of feedback.md to be deleted."""
    for pc in pcs:
        end = "-" + pc.casefold()
        if file.stem.casefold().endswith(end) and len(file.stem) > len(end):
            name = file.stem[:-len(end)] + file.suffix
            if Path(file.parent, name).is_file():
                return name
    return None
