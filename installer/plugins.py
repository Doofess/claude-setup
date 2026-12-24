"""Claude Code's plugins, through its own `claude plugin` commands: what every part that installs one shares.

At user level each command runs in ~/.claude, which is no project: in a project's folder the list gives the project's
switch in place of the person's (2.1.357), and an install can rewrite its tracked .claude/settings.json (2.1.332). What
is about a project's own, at project scope, takes the project's folder and runs there.
"""
import json
import re
import shutil
from pathlib import Path
from typing import NamedTuple

from . import commands, jsonfile, report
from .memory import same

ON, OFF, MISSING = "on", "off", "missing"
# What the list's errorDetails say of a plugin that is not there, though its record or its switch is (2.1.336).
ABSENT = {"plugin-not-installed", "plugin-cache-miss"}
# What a command that changes something may rewrite in ~/.claude: the switches, the marketplaces and the installs.
REWRITTEN = ("settings.json", "plugins/known_marketplaces.json", "plugins/installed_plugins.json")
UPDATE = "run claude update, then restart Claude Code"  # what mends a Claude Code older than a plugin asks for


class Plugin(NamedTuple):
    id: str  # its name@marketplace
    source: str  # where that marketplace comes from, as `claude plugin marketplace add` takes it; "" where nobody says
    sparse: tuple = ()  # the folders of that repository to fetch, where it is not to be all of it

    @property
    def marketplace(self):
        return self.id.rpartition("@")[2]


# Here and not in their parts: the project part leaves Matt's to that one, whichever project turns it on, and the move from
# install.ps1 asks for better-tui.
MATT = Plugin("mattpocock-skills@claude-plugins-official", "anthropics/claude-plugins-official")
BETTER_TUI = Plugin("better-tui@rotemgrinhut", "Doofess/better-tui")


class Found(NamedTuple):
    """How a plugin stands at a scope: ON, OFF or MISSING, why it does not load, or "", and the folder it is in, or ""."""

    state: str
    error: str = ""
    scope: str = "user"
    folder: str = ""

    def __str__(self):
        said = {ON: "installed and on", OFF: "installed and off", MISSING: "not installed"}[self.state]
        return "%s at %s scope%s" % (said, self.scope, ": " + self.error if self.error else "")


def look(run, project=None):
    """Every plugin the PC has, for find(): as Claude Code lists them at user level, or in that project's folder, the one
    place it says what of the project's own does not load. Only reads; CommandFailed when the list cannot be read."""
    return _list(run, at=project)


def find(run, plugin, project=None, look=look):
    """The Found of a plugin at user scope, or at project scope in that project's folder. look is for a caller that
    asks of many at once, and so asks Claude Code once."""
    scope = "project" if project else "user"
    for entry in look(run, project):
        # Why the folder too: every project's installs are in the list, whichever folder it is asked for in.
        if entry.get("id") == plugin.id and entry.get("scope") == scope and (
                not project or same(entry.get("projectPath", ""), project)):
            if ABSENT & {detail.get("type") for detail in entry.get("errorDetails", ())}:
                break
            return Found(ON if entry.get("enabled") else OFF, "; ".join(entry.get("errors", ())), scope,
                         entry.get("installPath", ""))
    return Found(MISSING, scope=scope)


def marketplaces(run):
    """Each marketplace the PC knows, name to what the CLI says of it: its source, and its repo, url or path. Only
    reads."""
    return {entry["name"]: entry for entry in _list(run, "marketplace")}


def install(run, part, plugin):
    """Install a missing one at user level, which turns it on there; its marketplace is added first where the PC knows
    none of that name, as one it knows from elsewhere is the person's own doing. The part's record has it from just
    before: run.noted(part)["plugins"] is the ids of those the setup installed, not the person."""
    _have_marketplace(run, plugin)
    run.note(part, plugins=sorted({*run.noted(part).get("plugins", ()), plugin.id}))
    _change(run, "install", plugin.id)


def install_in(run, project, plugin):
    """Install a missing one at project scope, for a project whose tracked settings turn it on: each PC needs that once
    for each clone. Its marketplace is added as install() does it."""
    _have_marketplace(run, plugin)
    tracked = project / ".claude/settings.json"
    held = tracked.read_bytes()
    run.back_up(tracked)
    try:
        _change(run, "install", plugin.id, project=project)
    finally:
        # Why: 2.1.332 wrote the file anew, and a file the project tracks would then show as the person's change.
        run.write(tracked, held)


def add_marketplace(run, plugin):
    """Add the plugin's marketplace from the plugin's source. Where that is a folder, one of its name from elsewhere then
    comes from there, and what was installed from it stays (2.1.357): uninstall() that first."""
    _change(run, "marketplace", "add", plugin.source, *(["--sparse", *plugin.sparse] if plugin.sparse else []))


def uninstall(run, plugin):
    """Take an installed one off at user level."""
    _change(run, "uninstall", plugin.id)


def switch(run, plugin, on):
    """Turn an installed one on or off at user level. Why only one that stands otherwise: the command fails on one that
    is so already."""
    _change(run, "enable" if on else "disable", plugin.id)


def too_old(run, plugin, found):
    """What a plugin asks for in its own manifest and this PC's Claude Code is below, in words, or "": the installed
    one's, or for a missing one that of its marketplace's copy, where the PC has it. It goes by a range that starts with
    >= alone, better-tui's kind; where either version cannot be told it says nothing, as the list and the Claude Code
    version row have their own word on that."""
    try:
        folder = found.folder if found.state != MISSING else _offered(run, plugin)
        manifest = folder and jsonfile.read(Path(folder, ".claude-plugin/plugin.json"))
    except (commands.CommandFailed, jsonfile.Unreadable):
        return ""
    engines = (manifest or {}).get("engines")
    floor = re.match(r"\s*>=\s*(\d+(?:\.\d+)*)", str(engines.get("claude-code"))) if isinstance(engines, dict) else None
    if not floor:
        return ""
    try:
        have = re.search(r"\d+\.\d+\.\d+", commands.output("claude", "--version", timeout=60).decode("utf-8", "replace"))
    except commands.CommandFailed:
        return ""
    if not have or _numbers(have[0]) >= _numbers(floor[1]):
        return ""
    return "asks for Claude Code %s or later, this is %s" % (floor[1], have[0])


def _offered(run, plugin):
    """The plugin's folder in the copy of its marketplace that Claude Code keeps from the add on, before any install
    (2.1.358); "" where there is none, or the marketplace has the plugin from elsewhere."""
    at = marketplaces(run).get(plugin.marketplace, {}).get("installLocation")
    listed = at and jsonfile.read(Path(at, ".claude-plugin/marketplace.json"))
    for entry in (listed or {}).get("plugins", ()):
        if entry.get("name") == plugin.id.rpartition("@")[0] and isinstance(entry.get("source"), str):
            return Path(at, entry["source"])
    return ""


def _numbers(version):
    return tuple(map(int, version.split(".")))


def row(run, name, plugin, wanted, on=report.OK, off=report.FAIL, missing=report.FAIL, project=None, look=look,
        floor=False):
    """The table's row for it, called name: wanted is how it should stand, in words, and on, off and missing are the
    statuses of the ways it can. One that does not load fails it. With floor, so does a Claude Code older than it asks
    for, which one that is off only says. project and look are find()'s."""
    expected = "%s %s at %s scope" % (plugin.id, wanted, "project" if project else "user")
    try:
        found = find(run, plugin, project, look)
    except commands.CommandFailed as failed:
        return report.Row(name, expected, "unreadable: %s" % failed, report.FAIL, "see that `claude plugin list --json` "
                          "works in a terminal, which takes Claude Code, then run the installer again")
    old = too_old(run, plugin, found) if floor else ""
    # Why before the error: Claude Code gives this as one too (2.1.358), and what mends it is no word of /plugin's. It
    # gives none for one that is off, which loads nothing, so an error there is another.
    if old and not (found.state == OFF and found.error):
        return report.Row(name, expected, "%s, %s" % (found._replace(error=""), old),
                          off if found.state == OFF else report.FAIL, UPDATE)
    if found.error:
        # Why not the installer: it does not install again what is there, and that would not mend it either.
        return report.Row(name, expected, str(found), report.FAIL, "open /plugin in Claude Code, which says what is "
                          "wrong with it")
    repair = "" if found.state != MISSING or plugin.source else (
        "where `claude plugin marketplace list` has no %s, add it with `claude plugin marketplace add`; then run the "
        "installer" % plugin.marketplace)
    return report.Row(name, expected, str(found), {ON: on, OFF: off, MISSING: missing}[found.state], repair)


def _have_marketplace(run, plugin):
    if plugin.marketplace in marketplaces(run):
        return
    if not plugin.source:
        raise commands.CommandFailed("the %s marketplace is not known on this PC, and the settings that turn %s on give "
                                     "no source for it to add, in extraKnownMarketplaces" % (plugin.marketplace, plugin.id))
    add_marketplace(run, plugin)


def _list(run, *of, at=None):
    # Why a check does not ask a Claude Code that never ran for this person: its first start writes files of its own in
    # the home, ~/.claude.json among them, and there is no plugin yet to tell of.
    if run.args.check and not (run.home / ".claude.json").exists() and shutil.which("claude"):
        return []
    asked = ("plugin", *of, "list", "--json")
    said = commands.output("claude", *asked, cwd=at or run.claude)
    try:
        entries = json.loads(said)
    except ValueError:
        entries = None
    if not isinstance(entries, list):
        raise commands.CommandFailed("claude %s printed no readable list" % " ".join(asked))
    return entries


def _change(run, *args, project=None):
    args = ("plugin", *args, "--scope", "project" if project else "user")
    for name in REWRITTEN:
        if (run.claude / name).is_file():
            run.back_up(run.claude / name)
    # Before it runs, as a download takes a while.
    report.line("claude " + " ".join(args) + (" in " + run.show(project) if project else ""))
    commands.output("claude", *args, cwd=project or run.claude)
