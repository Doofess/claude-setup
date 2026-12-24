"""Which repository on GitHub a clone is of: for the wiki, and for the clone of it a PC has from before."""
import re

from . import commands


def repository(url):
    """The owner/name of a repository on GitHub, by any of its addresses; "" for anything else."""
    found = re.fullmatch(r"(?:(?:https|ssh)://)?(?:[^@/]+@)?github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?", url,
                         re.IGNORECASE)
    return found[1] if found else ""


def origin(folder):
    """The owner/name of the repository the folder is a clone of, or ""."""
    return repository(git(folder, "config", "--default", "", "--get", "remote.origin.url"))


def git(folder, *args):
    """What git says of the clone in folder. --no-optional-locks: a check writes nothing, git's own index included."""
    return commands.output("git", "--no-optional-locks", "-C", folder, *args).decode("utf-8", "replace").strip()
