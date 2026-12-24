"""The setup's commands, `python launch.py <command> <words typed>`: installed as ~/.local/bin/claude-setup-launch.py, and
started by the thin wrapper of each command beside it (launchers.py), which first makes sure of the Python. It is one
file of the standard library alone, as it runs without the clone.

`lead` starts a project's lead agent, from anywhere in the project: at the top level of its main checkout, with its
settings file, its project plugin where it has one and the installed lead plugin, as the session <agent>-lead-<name>, by
which a project's lead sessions find each other. <name> is a first word @<name>, else four random hex digits.

`designer` starts the designer in the folder it is typed in, any at all, with the words typed or, with none, its own first
turn, /designer:loop.
"""
import os
import re
import secrets
import signal
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

PLUGINS = Path.home() / ".claude/claude-setup-plugins"  # the installer's copy of each plugin the commands load
DESIGNER_SETTINGS = Path.home() / ".claude/designer-settings.json"
SUFFIX = "-settings.json"  # what follows the lead agent's name in the name of its settings file
# Every file of plugins/lead, which its copy must hold, or its session has no merge gate.
LEAD_PLUGIN = (".claude-plugin/plugin.json", "hooks/hooks.json", "scripts/machine_lock.py",
               "skills/pre-merge-review/SKILL.md", "skills/pre-merge-review/gate.py")
# What a start names of plugins/designer: without them claude starts, as no designer.
DESIGNER_PLUGIN = (".claude-plugin/plugin.json", "agents/designer.md", "skills/loop/SKILL.md")


class Refused(Exception):
    """Why a command starts nothing, in one line for the person."""


class Lead(NamedTuple):
    """A project's lead agent: its name, its settings file, and the folder of the project's own plugin, or None."""

    agent: str
    settings: Path
    plugin: Path | None


def on_path(name, path=None):
    """The program's full path, or None: the first on PATH, or on the path given; of a name with a folder in it, that file.
    The installer's one lookup too (commands.py), kept here as this file runs without the clone. Why not shutil.which: on
    Windows it looks in the current folder first, where a project may hold a git.cmd or a claude.cmd of its own. Why only
    full paths of PATH: any other, an empty one or a dot, is a place in the current folder too."""
    ends = [""]
    if os.name == "nt":
        ends = [end for end in (os.environ.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD").split(";") if end]
        if name.lower().endswith(tuple(end.lower() for end in ends)):
            ends.insert(0, "")
    if os.path.dirname(name):
        folders = [""]
    else:
        folders = filter(os.path.isabs, os.get_exec_path() if path is None else path.split(os.pathsep))
    files = (os.path.join(folder, name + end) for folder in folders for end in ends)
    return next((os.path.abspath(file) for file in files if os.path.isfile(file) and os.access(file, os.X_OK)), None)


def find_claude(path=None):
    """claude's full path, or None: the one on PATH, or on the path given, else the one in ~/.local/bin, where its native
    installer puts it on Windows, macOS and Linux alike. Why the second: on a new PC no terminal looks there yet, and a
    command typed in full, or what the installer needs claude for, would wait for one that does (#524)."""
    return on_path("claude", path) or on_path("claude", str(Path.home() / ".local/bin"))


def git(*args):
    """The paths git prints here, a line each; none when it fails."""
    program = on_path("git")
    if not program:
        raise Refused("git is not found on PATH, so lead starts none")
    said = subprocess.run([program, *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    # Why not as text: git writes UTF-8 on Windows, whatever the console's code page is.
    return [Path(os.path.normpath(os.fsdecode(line))) for line in said.splitlines()]


def main_checkout():
    """The top level of the repository this folder is in. Why a worktree is refused: it holds another branch's
    settings, so its lead would run by rules nobody merged."""
    found = git("rev-parse", "--path-format=absolute", "--show-toplevel", "--git-dir", "--git-common-dir")
    if len(found) != 3:
        raise Refused("%s is in no git repository, so lead starts none" % os.getcwd())
    top, own, shared = found
    if not own.samefile(shared):
        raise Refused("%s is a worktree, so lead starts none: run lead in the main checkout, %s" % (top, shared.parent))
    return top


def lead_files(top):
    """The project's lead settings files, .claude/<name>-settings.json; none where it has no lead agent."""
    folder = top / ".claude"
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.iterdir()
                  if path.name.lower().endswith(SUFFIX) and len(path.name) > len(SUFFIX) and path.is_file())


def find_lead(top):
    """The lead agent of the project at top. The one place that knows how a project holds its lead (#497)."""
    files = lead_files(top)
    if not files:
        raise Refused("%s has no .claude/<name>%s, so lead starts none" % (top, SUFFIX))
    if len(files) > 1:
        raise Refused("several lead settings files, so lead starts none: " + ", ".join(path.name for path in files))
    name = files[0].name[:-len(SUFFIX)]
    agent = top / ".claude/agents" / (name + ".md")
    if not agent.is_file():
        raise Refused("%s has no agent file %s, so lead starts none" % (files[0], agent))
    plugin = top / ".claude/plugin"
    return Lead(name, files[0], plugin if plugin.is_dir() else None)


def plugin_copy(name, needs):
    """The folder of the installer's copy of the plugin of the command `name`. Why looked at first: claude takes one that
    is not there, or not whole, without a word (2.1.346), and a lead would start with no merge gate (#304)."""
    copy = PLUGINS / name
    lacks = [file for file in needs if not (copy / file).is_file() or not (copy / file).stat().st_size]
    if lacks:
        raise Refused("%s %s, so %s starts none: run install.py from claude-setup's main checkout, which makes it "
                      "again" % (copy, "lacks " + ", ".join(lacks) if copy.is_dir() else "is missing", name))
    return copy


def session_name(words, raw):
    """The name typed as a first word @<name>, or one of its own, and the words after it. Why so few characters: the
    lead's name is a folder's name too, the live check's. raw is that word as cmd had it, or None: a quote inside it
    is gone from words."""
    if not words or not words[0].startswith("@"):
        return secrets.token_hex(2), words
    word = words[0]
    if not re.fullmatch("@[a-z0-9-]+", word) or raw not in (None, word, '"%s"' % word):
        raise Refused("lead takes a session name after @ of lowercase letters, digits and hyphens only, so lead starts "
                      "none")
    return word[1:], words[1:]


def lead(words, raw):
    for word in words:
        # Why: a second one of these takes the place of lead's own, and claude reads -nx as -n x.
        flag = re.match(r"--(agent|settings|plugin-dir|name)(?==|$)|-n", word)
        if flag:
            raise Refused("lead passes its own --agent, --settings, --plugin-dir and --name, so lead starts none with "
                          "%s typed" % flag[0])
    name, words = session_name(words, raw)
    top = main_checkout()
    found = find_lead(top)
    args = ["--agent", found.agent, "--settings", found.settings]
    for plugin in (found.plugin, plugin_copy("lead", LEAD_PLUGIN)):
        if plugin:
            args += ["--plugin-dir", plugin]
    return start("lead", [*map(str, args), "--name", "%s-lead-%s" % (found.agent, name), *words], top)


def designer(words, raw):
    copy = plugin_copy("designer", DESIGNER_PLUGIN)
    # Why /designer:loop is typed for the person: a plugin agent's own first prompt is ignored (2.1.346).
    return start("designer", ["--agent", "designer:designer", "--settings", str(DESIGNER_SETTINGS), "--plugin-dir",
                              str(copy), *(words or ["/designer:loop"])])


def start(command, args, folder=None):
    """Run claude with args for the command, in folder or else where it was typed, in this process's place where the
    system can; its exit code."""
    claude = find_claude()
    if not claude:
        raise Refused("claude is not found on PATH, so %s starts none: install Claude Code" % command)
    if folder:
        os.chdir(folder)
        if "PWD" in os.environ:
            os.environ["PWD"] = str(folder)  # a shell's cd would have set it, and a program may read it for its folder
    if os.name != "nt":
        # Why: Python ignores these signals, and what is ignored stays so in claude and in every command it runs.
        for name in ("SIGPIPE", "SIGXFSZ"):
            signal.signal(getattr(signal, name), signal.SIG_DFL)
        os.execv(claude, ["claude", *args])
    # Why not in its place on Windows: the shell would take the exec for the end and prompt while claude runs.
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C is claude's: ending here would take the console from it
    return subprocess.run(command_line(claude, args)).returncode


def command_line(program, args):
    """What starts program with args on Windows. A batch file, as npm's claude is one, is read by cmd first, which knows
    no \\" and would run what follows an & there: so every word is in quotes, and a quote in one doubled."""
    if not program.lower().endswith((".cmd", ".bat")):
        return [program, *args]
    return " ".join('"%s"' % re.sub(r'(\\*)("|\Z)', lambda found: found[1] * 2 + found[2] * 2, word)
                    for word in (program, *args))


COMMANDS = {"lead": lead, "designer": designer}


def main(command, words):
    if not sys.stderr.isatty():
        sys.stderr.reconfigure(encoding="utf-8")  # into a pipe, Python writes Windows' own code page
    # The wrapper's own variables, which claude has no use for.
    raw = os.environ.pop("LEAD_TYPED", None)
    os.environ.pop("LEAD_PY", None)
    try:
        return COMMANDS[command](words, raw)
    except Refused as why:
        print(why, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
