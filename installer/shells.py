"""The shells of the PC as the setup's commands and hooks meet them: the PATH a terminal opened now would have, Git Bash
on Windows, and the Python the hooks' own line picks there. All of it only reads."""
import os
import re
import shutil
import sys
from pathlib import Path

from . import commands
from .report import FAIL, KEPT, OK, Row

PATH_KEYS = (r"HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment", r"HKCU\Environment")
# The start of each command in plugins/lead/hooks/hooks.json, then what that Python is.
PICK = """py=$(command -v python || command -v python3) || exit 3
"$py" -I -S -c '%s' 2>/dev/null || { echo "${py##*/}"; exit 4; }"""
VERSION = ('import sys; sys.stdout.buffer.write(("%d.%d %s" % (*sys.version_info[:2], sys.executable)).encode("utf-8"))')


def new_terminal_path():
    """The folders on the PATH of a terminal opened now, in order. Windows makes it of the machine's Path and the user's,
    whatever this process was started with; elsewhere a login makes it, so this process's own is the nearest."""
    if os.name != "nt":
        path = os.environ.get("PATH", "")
    else:
        path = ";".join(map(registry_path, PATH_KEYS))
    return [os.path.expandvars(entry.strip()) if os.name == "nt" else entry for entry in path.split(os.pathsep)
            if entry.strip()]


def own_shell():
    """The program of the person's own shell on Linux and macOS: what their login says it is, else the system's usual one.
    The installer writes into its startup files alone (on_path.py), and shell_matrix.py compares it alone (#535)."""
    return os.environ.get("SHELL") or ("/bin/zsh" if sys.platform == "darwin" else "/bin/bash")


def registry_path(key):
    """The Path value under a registry key; empty where the user has none."""
    return registry_value(key, "Path", every_windows_has_it=key == PATH_KEYS[0]) or ""


def registry_value(key, name, every_windows_has_it=False):
    """The value of that name under a registry key, as it is written there, or None: of one every_windows_has_it, that
    would say that reg itself failed, so it raises."""
    said, error = reg_query(key, "/v", name)
    found = re.search(r"^ +%s +REG_\w+ {4}(.*?)\r*$" % re.escape(name), said, re.MULTILINE | re.IGNORECASE)
    if not found and every_windows_has_it:
        raise commands.CommandFailed("reg query %s: %s" % (key, error))
    return found and found[1]


def reg_query(*args):
    """What reg says of the registry, and its error. Why not through PowerShell: each start of it writes a file of its own,
    and a check writes none. Why chcp first: reg prints in the console's code page, which would turn a letter it lacks
    into another."""
    done = commands.run(os.environ["COMSPEC"], "/d", "/c", r"%SYSTEMROOT%\System32\chcp.com", "65001", ">nul", "&",
                        "reg", "query", *args, cwd=os.environ["SYSTEMROOT"], console=True)
    return done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace").strip()


def git_bash():
    """Git for Windows' bash.exe, which Claude Code runs hooks in there, or None. Why by git's own place: the bash found
    on PATH may be WSL's."""
    named = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if named and os.path.isfile(named):
        return named
    git = Path(os.path.realpath(shutil.which("git") or ""))
    return next((str(folder / "bin/bash.exe") for folder in list(git.parents)[1:4]
                 if (folder / "bin/bash.exe").is_file()), None)


def in_hook_shell(script):
    """The finished script, run as Claude Code runs a hook's command, on a new terminal's PATH; None where Windows has no
    Git Bash. Why no login shell and no startup file: Git's own /etc/profile writes a ~/.bash_profile where there is
    none (#216), and the person's files may do anything."""
    if os.name != "nt":
        return commands.run("/bin/sh", "-c", script)
    bash = git_bash()
    return bash and commands.run(bash, "--noprofile", "--norc", "-c", script,
                                 env={"PATH": os.pathsep.join(new_terminal_path()), "BASH_ENV": ""})


def python_row():
    """The row of the Python the hooks' line picks. Why python3 is no help beside a python that is too old: the line takes
    the first, and a merge gate that cannot run lets every merge through."""
    name, expected = "Python for the merge gate", "Python 3.11 or later as python, else python3"
    done = in_hook_shell(PICK % VERSION)
    if done is None:
        return Row(name, expected, "no Git Bash on this PC, which hooks run in", KEPT)
    said = done.stdout.decode("utf-8", "replace").strip()
    if done.returncode == 3:
        said = "neither python nor python3 is on PATH"
    elif done.returncode:
        said += " does not run"
    elif tuple(map(int, said.split(" ")[0].split("."))) >= (3, 11):
        return Row(name, expected, said, OK)
    return Row(name, expected, said, FAIL, "install Python 3.11 or later and have its folder first on PATH")
