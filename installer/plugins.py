"""Claude Code's plugins at user level, through its own `claude plugin` commands: what every part that installs one shares.

Each command runs in ~/.claude, which is no project: in a project's folder the list gives the project's switch in place
of the person's (2.1.357), and an install can rewrite its tracked .claude/settings.json (2.1.332).
"""
import json
import shutil
from typing import NamedTuple

from . import commands, report

ON, OFF, MISSING = "on", "off", "missing"
# What the list's errorDetails say of a plugin that is not there, though its record or its switch is (2.1.336).
ABSENT = {"plugin-not-installed", "plugin-cache-miss"}
# What a command that changes something may rewrite in ~/.claude: the switches, the marketplaces and the installs.
REWRITTEN = ("settings.json", "plugins/known_marketplaces.json", "plugins/installed_plugins.json")


class Plugin(NamedTuple):
    id: str  # its name@marketplace
    source: str  # where that marketplace comes from, as `claude plugin marketplace add` takes it

    @property
    def marketplace(self):
        return self.id.rpartition("@")[2]


class Found(NamedTuple):
    """How a plugin stands at user level: ON, OFF or MISSING, and why it does not load, or ""."""

    state: str
    error: str = ""

    def __str__(self):
        said = {ON: "installed and on", OFF: "installed and off", MISSING: "not installed"}[self.state]
        return said + " at user scope" + (": " + self.error if self.error else "")


def find(run, plugin):
    """The Found of a plugin. Only reads; CommandFailed when the list cannot be read."""
    for entry in _list(run):
        if entry.get("id") == plugin.id and entry.get("scope") == "user":
            if ABSENT & {detail.get("type") for detail in entry.get("errorDetails", ())}:
                break
            return Found(ON if entry.get("enabled") else OFF, "; ".join(entry.get("errors", ())))
    return Found(MISSING)


def marketplaces(run):
    """Each marketplace the PC knows, name to what the CLI says of it: its source, and its repo, url or path. Only
    reads."""
    return {entry["name"]: entry for entry in _list(run, "marketplace")}


def install(run, part, plugin):
    """Install a missing one at user level, which turns it on there; its marketplace is added first where the PC knows
    none of that name, as one it knows from elsewhere is the person's own doing. The part's record has it from just
    before: run.noted(part)["plugins"] is the ids of those the setup installed, not the person."""
    if plugin.marketplace not in marketplaces(run):
        add_marketplace(run, plugin)
    run.note(part, plugins=sorted({*run.noted(part).get("plugins", ()), plugin.id}))
    _change(run, "install", plugin.id)


def add_marketplace(run, plugin):
    """Add the plugin's marketplace from the plugin's source. One of its name from elsewhere then comes from there, and
    what was installed from it stays (2.1.357): uninstall() that first."""
    _change(run, "marketplace", "add", plugin.source)


def uninstall(run, plugin):
    """Take an installed one off at user level."""
    _change(run, "uninstall", plugin.id)


def switch(run, plugin, on):
    """Turn an installed one on or off at user level. Why only one that stands otherwise: the command fails on one that
    is so already."""
    _change(run, "enable" if on else "disable", plugin.id)


def row(run, name, plugin, wanted, on=report.OK, off=report.FAIL):
    """The table's row for it, called name: wanted is how it should stand, in words, and on and off are the statuses of
    the two ways an installed one can. A missing one and one that does not load fail it."""
    expected = "%s %s at user scope" % (plugin.id, wanted)
    try:
        found = find(run, plugin)
    except commands.CommandFailed as failed:
        return report.Row(name, expected, "unreadable: %s" % failed, report.FAIL, "see that `claude plugin list --json` "
                          "works in a terminal, which takes Claude Code, then run the installer again")
    if found.error:
        # Why not the installer: it does not install again what is there, and that would not mend it either.
        return report.Row(name, expected, str(found), report.FAIL, "open /plugin in Claude Code, which says what is "
                          "wrong with it")
    return report.Row(name, expected, str(found), {ON: on, OFF: off, MISSING: report.FAIL}[found.state])


def _list(run, *of):
    # Why a check does not ask a Claude Code that never ran for this person: its first start writes files of its own in
    # the home, ~/.claude.json among them, and there is no plugin yet to tell of.
    if run.args.check and not (run.home / ".claude.json").exists() and shutil.which("claude"):
        return []
    asked = ("plugin", *of, "list", "--json")
    said = commands.output("claude", *asked, cwd=run.claude)
    try:
        entries = json.loads(said)
    except ValueError:
        entries = None
    if not isinstance(entries, list):
        raise commands.CommandFailed("claude %s printed no readable list" % " ".join(asked))
    return entries


def _change(run, *args):
    args = ("plugin", *args, "--scope", "user")
    for name in REWRITTEN:
        if (run.claude / name).is_file():
            run.back_up(run.claude / name)
    report.line("claude " + " ".join(args))  # before it runs, as a download takes a while
    commands.output("claude", *args, cwd=run.claude)
