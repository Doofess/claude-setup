"""The projects set up on this PC: the choice that lists them, and what each one's settings files turn on. Only reads."""
import contextlib
import os
from pathlib import Path
from typing import NamedTuple

from . import commands, jsonfile, launch, marketplace, memory
from .options import Folder
from .plugins import MATT, Plugin

# What stands for a marketplace in the id of a plugin Claude Code loads by itself: from the project's .claude/skills, its
# own, the session's and claude.ai's (2.1.332). There is nothing to install.
OWN = ("@skills-dir", "@builtin", "@inline", "@synced")


class Projects(Folder):
    """The clones the setup covers, by their full paths: --project adds one, --no-project takes one out. It has no
    question, as nobody has to have any."""

    def __init__(self):
        super().__init__("projects")
        self.flag, self.no_flag = "--project", "--no-project"

    def add_flags(self, parser):
        parser.add_argument(self.flag, dest=self.key, metavar=self.takes, action="append",
                            type=lambda text: (True, self._flag_value(text)),
                            help="set up this project's clone too, now and in every later run")
        parser.add_argument(self.no_flag, dest=self.key, metavar=self.takes, action="append",
                            type=lambda text: (False, typed(text)),
                            help="leave this project out from now on: removes nothing")

    def read(self, text):
        folder = typed(text)
        # Why it must be there, as the config then names it for good: a slip of the pen would be a project of its own.
        if not text.strip() or not os.path.isdir(folder):
            raise ValueError("there is no folder %s" % (folder if text.strip() else "of no name"))
        return lasting(folder)

    def merge(self, held, given):
        kept = list(held or ())
        for wanted, folder in given:
            there = [one for one in kept if memory.same(one, folder)]
            if wanted and not there:
                kept.append(folder)
            elif not wanted:
                kept = [one for one in kept if one not in there]
        return kept

    def stored(self, value):
        if not isinstance(value, list) or not all(isinstance(one, str) for one in value):
            raise ValueError("%r is no list of folders" % (value,))
        return [super(Projects, self).read(one) for one in value]


PROJECTS = Projects()


def typed(text):
    """The full path of a folder typed at a prompt, from the one the person is in."""
    return os.path.abspath(os.path.expanduser(text.strip()))


def lasting(folder):
    """The folder, or for one in a worktree the same one in the main checkout: a worktree goes away, and Claude Code
    keeps the memory of both in one place."""
    with contextlib.suppress(commands.CommandFailed):  # no git: the folder is what was typed
        said = memory.git(folder, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir", "--show-prefix")
        if said.returncode == 0:
            own, shared, prefix = said.stdout.decode("utf-8").split("\n")[:3]
            if own != shared and os.path.basename(shared) == ".git":
                main = os.path.normpath(os.path.join(os.path.dirname(shared), prefix))
                if not os.path.isdir(main):
                    raise ValueError("%s is in a worktree, and the main checkout has no %s" % (folder, main))
                return main
    return folder


def folders(run):
    """The folder of each project, whether it is still there or not."""
    return [Path(one) for one in run.choices[PROJECTS.key] or ()]


class TurnedOn(NamedTuple):
    """The plugins a settings file of a project's turns on."""

    file: Path
    plugins: dict  # each Plugin to be installed for it, to the marketplace.Source the file gives, or None
    left: str = ""  # which others it turns on, and why those are not installed for it
    fault: str = ""  # why the file cannot say, or what it may not hold


def tracked(project):
    """What the project's tracked settings turn on, for every session in it."""
    return turned_on(project, project / ".claude/settings.json", {})


def leads(project):
    """What its lead's settings file turns on, for the lead's sessions alone; None for a project with no lead. With no
    plugins and the fault where `lead` would start none."""
    if not launch.lead_files(project):
        return None
    try:
        file = launch.find_lead(project).settings
    except launch.Refused as why:
        return TurnedOn(project / ".claude", {}, fault=str(why))
    # Why not at user level what the tracked settings turn on too: the project's own install serves the lead as well.
    found = turned_on(project, file, {plugin.id for plugin in tracked(project).plugins})
    return found if found.fault else found._replace(fault=overreach(file))


def overreach(file):
    """What a lead's settings file sets that is this PC's to set, or "". Why not in there: it outranks the clone's
    settings.local.json, which has the PC's advisor and shared memory, and the person's own env (2.1.346)."""
    values = jsonfile.read(file, blank=True) or {}
    env = values.get("env") if isinstance(values.get("env"), dict) else {}
    sets = [key for key in ("advisorModel", memory.KEY) if key in values]
    # In any case, as Windows has one variable whatever the case of its name.
    sets += ["env." + key for key in env if key.upper() == "CLAUDE_CODE_PLUGIN_DIRS"]
    return "%s sets %s" % (file, ", ".join(sets)) if sets else ""


def turned_on(project, file, elsewhere):
    """The TurnedOn of the file; elsewhere are the ids the project has installed for itself already."""
    try:
        values = jsonfile.read(file, blank=True) or {}
    except jsonfile.Unreadable as error:
        return TurnedOn(file, {}, fault=str(error))
    switches = values.get("enabledPlugins")
    ids = [id for id, on in switches.items() if on is True] if isinstance(switches, dict) else []
    left = {"Claude Code loads by itself": [id for id in ids if id.endswith(OWN)],
            "on for the whole PC": [id for id in ids if id == MATT.id],
            "at project scope, as .claude/settings.json turns it on too": [id for id in ids if id in elsewhere]}
    plugins = {}
    for id in ids:
        if not any(id in others for others in left.values()):
            market = id.rpartition("@")[2]
            source = marketplace.declared(values, market, project)
            plugins[Plugin(id, *(source or marketplace.OFFICIAL.get(market, marketplace.Source())).added)] = source
    return TurnedOn(file, plugins, "; ".join("%s: %s" % (why, ", ".join(others)) for why, others in left.items() if others))
