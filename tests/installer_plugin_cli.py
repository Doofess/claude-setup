"""The scratch PC's `claude plugin`, for each part of the new installer that calls it: its tests/installer_parts file says
`answer(pc)`, and all of them get the same one. It does what Claude Code 2.1.357 did in a scratch home (2026-12-23), and
keeps what it knows where that does, in ~/.claude, so a test reads and sets it up there:

  settings.json                    enabledPlugins, the switches, and extraKnownMarketplaces
  plugins/known_marketplaces.json  the marketplaces
  plugins/installed_plugins.json   the installs
  ../.claude.json                  Claude Code's own, written the first time it starts in a home

Why it says no to all it was not seen to do: a command the installer has no business running, an update say, then fails
the test. For a list no home gives, one that is no JSON or holds a plugin that does not load, a test answers
["plugin", "list"] itself. A marketplace on the network is one line in SOURCES, its repository or git URL to its name;
one in a folder is there by its .claude-plugin/marketplace.json.

In a project's folder it takes an install at project scope and no other change. That install writes the project's tracked
settings file anew, as 2.1.332 did (2.1.357 left one alone that turned the plugin on already).
"""
MATT = "mattpocock-skills@claude-plugins-official"
BETTER_TUI = "better-tui@rotemgrinhut"
SOURCES = {"anthropics/claude-plugins-official": "claude-plugins-official", "Doofess/better-tui": "rotemgrinhut",
           "team/tools": "team-tools", "https://git.example.com/team/tools.git": "team-tools"}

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


def add(asked, *pinned):
    # A folder is known by its full path, whatever was typed; a repository by what was typed, its pins apart.
    at, _, ref = asked.partition("#")
    if Path(at).is_dir():
        market = held(Path(at) / ".claude-plugin/marketplace.json")["name"]
        source = {"source": "directory", "path": os.path.abspath(at)}
    elif at in SOURCES:
        market = SOURCES[at]
        source = {"source": "git", "url": at} if ":" in at else {"source": "github", "repo": at}
        source.update({"ref": ref} if ref else {}, **({"sparsePaths": list(pinned[1:])} if pinned else {}))
    else:
        sys.exit("Failed to add marketplace: the scratch PC's claude knows none at " + asked)
    # A folder takes the place of one of its name, and the plugins installed from that stay; a repository is refused it.
    if source["source"] != "directory" and held(known).get(market, {"source": source})["source"] != source:
        sys.exit('Failed to add marketplace: Cannot add marketplace "%s": its source does not match its '
                 "extraKnownMarketplaces entry in user or managed settings" % market)
    put(known, {**held(known), market: {"source": source}})
    values = held(settings)
    values.setdefault("extraKnownMarketplaces", {})[market] = {"source": source}
    put(settings, values)


def place(**entry):
    print('Installing plugin "%s"...' % name)
    if name.partition("@")[2] not in held(known):
        sys.exit('Failed to install plugin "%s": No marketplace by that name has been added.' % name)
    others = [one for one in plugins.get(name, []) if {**one, **entry} != one]
    put(installed, {"version": 2, "plugins": {**plugins, name: [*others, {**entry, "version": "1.0.0"}]}})


if not (home / ".claude.json").exists():
    put(home / ".claude.json", {"numStartups": 1})
plugins = held(installed).get("plugins", {})
what, name = args[1], args[2]
if what == "install" and args[3:] == ["--scope", "project"]:
    place(scope="project", projectPath=os.getcwd())
    tracked = held(Path(".claude/settings.json"))
    tracked.setdefault("enabledPlugins", {})[name] = True
    put(Path(".claude/settings.json"), tracked)
    sys.exit()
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
elif args[1:3] == ["marketplace", "add"] and args[-2:] == ["--scope", "user"] and args[4:5] in (["--scope"], ["--sparse"]):
    add(*args[3:-2])
elif args[1:3] == ["marketplace", "remove"] and len(args) == 4:  # and with it what was installed from it, at any scope
    put(installed, {"version": 2, "plugins": {one: entries for one, entries in plugins.items()
                                              if not one.endswith("@" + args[3])}})
    put(known, {one: entry for one, entry in held(known).items() if one != args[3]})
    values = held(settings)
    values["extraKnownMarketplaces"].pop(args[3])
    values["enabledPlugins"] = {one: on for one, on in switched().items() if not one.endswith("@" + args[3])}
    put(settings, values)
elif args[3:] != ["--scope", "user"]:
    sys.exit("the scratch PC's claude knows no " + " ".join(args))
elif what == "install":
    place(scope="user")
    switched(True)
elif what == "uninstall":
    if name not in plugins:
        sys.exit('Failed to uninstall plugin "%s": Plugin "%s" not found in installed plugins' % (name, name))
    left = [one for one in plugins.pop(name) if one["scope"] != "user"]  # a project's own install is not the user's
    put(installed, {"version": 2, "plugins": {**plugins, **({name: left} if left else {})}})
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
