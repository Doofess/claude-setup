"""The scratch PC's `claude plugin`, for each part of the new installer that calls it: its tests/installer_parts file says
`answer(pc)`, and all of them get the same one. It does what Claude Code 2.1.357 did in a scratch home (2026-12-23), and
keeps what it knows where that does, in ~/.claude, so a test reads and sets it up there:

  settings.json                    enabledPlugins, the switches, and extraKnownMarketplaces
  plugins/known_marketplaces.json  the marketplaces
  plugins/installed_plugins.json   the installs
  ../.claude.json                  Claude Code's own, written the first time it starts in a home

Why it says no to all it was not seen to do: a command the installer has no business running, an update say, then fails
the test. For a list no home gives, one that is no JSON or holds a plugin that does not load, a test answers
["plugin", "list"] itself. A marketplace on GitHub it does not know yet is one line in SOURCES; one in a folder says its
own name.
"""
MATT = "mattpocock-skills@claude-plugins-official"
BETTER_TUI = "better-tui@rotemgrinhut"
SOURCES = {"anthropics/claude-plugins-official": "claude-plugins-official", "Doofess/better-tui": "rotemgrinhut"}

CLI = """
import os
from pathlib import Path

home = Path(os.path.expanduser("~"))
settings, known, installed = (home / ".claude" / name for name in (
    "settings.json", "plugins/known_marketplaces.json", "plugins/installed_plugins.json"))


def held(path):
    return json.loads(path.read_text("utf-8")) if path.exists() else {}


def put(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values), "utf-8")


def switched(on=None):
    values = held(settings)
    switches = values.setdefault("enabledPlugins", {})
    if on is not None:
        switches[name] = on
        put(settings, values)
    return switches


if not (home / ".claude.json").exists():
    put(home / ".claude.json", {"numStartups": 1})
plugins = held(installed).get("plugins", {})
what, name = args[1], args[2]
if "list" not in args and Path(".claude").exists():
    # Not Claude Code's own word: an install in a project can rewrite the settings file the project tracks (2.1.332).
    sys.exit("claude %s ran in a project's folder, %s" % (" ".join(args), os.getcwd()))
if args[1:] == ["list", "--json"]:
    # The switch is the one of the project it runs in, where that has one.
    switches = {**switched(), **held(Path(".claude/settings.json")).get("enabledPlugins", {})}
    print(json.dumps([{"id": "cc-plugin-verbs@builtin", "scope": "user", "enabled": True},
                      *({"id": one, "enabled": switches.get(one, False), **entry}
                        for one, entries in plugins.items() for entry in entries)]))
elif args[1:] == ["marketplace", "list", "--json"]:
    print(json.dumps([{"name": one, **entry["source"]} for one, entry in held(known).items()]))
elif args[1:3] == ["marketplace", "add"] and args[4:] == ["--scope", "user"] and (
        args[3] in SOURCES or Path(args[3], ".claude-plugin/marketplace.json").is_file()):
    # One of a name it knows takes that one's place, and the plugins installed from it stay.
    if args[3] in SOURCES:
        market, entry = SOURCES[args[3]], {"source": {"source": "github", "repo": args[3]}}
    else:
        market = held(Path(args[3], ".claude-plugin/marketplace.json"))["name"]
        entry = {"source": {"source": "directory", "path": args[3]}}
    put(known, {**held(known), market: entry})
    values = held(settings)
    values.setdefault("extraKnownMarketplaces", {})[market] = entry
    put(settings, values)
elif args[3:] != ["--scope", "user"]:
    sys.exit("the scratch PC's claude knows no " + " ".join(args))
elif what == "install":
    print('Installing plugin "%s"...' % name)
    if name.partition("@")[2] not in held(known):
        sys.exit('Failed to install plugin "%s": No marketplace by that name has been added.' % name)
    put(installed, {"version": 2, "plugins": {**plugins, name: [{"scope": "user", "version": "1.0.0"}]}})
    switched(True)
elif what == "uninstall":
    if name not in plugins:
        sys.exit('Failed to uninstall plugin "%s": Plugin "%s" not found in installed plugins' % (name, name))
    put(installed, {"version": 2, "plugins": {one: entries for one, entries in plugins.items() if one != name}})
    values = held(settings)
    values.get("enabledPlugins", {}).pop(name, None)
    put(settings, values)
elif what in ("enable", "disable"):
    if switched().get(name, False) == (what == "enable"):
        sys.exit('Failed to %s plugin "%s": already %sd at user scope' % (what, name, what))
    switched(what == "enable")
else:
    sys.exit("the scratch PC's claude knows no " + " ".join(args))
"""


def answer(pc):
    pc.answer("claude", ["plugin"], "SOURCES = %r\n%s" % (SOURCES, CLI))
