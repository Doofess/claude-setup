"""~/.local/bin on the person's PATH, and the row of each shell for a command there. On Windows the folder goes on the
user's Path; on Linux the login files of the usual ones hold it already; on macOS the shell's profile gets one line, once
the person said yes."""
import os
import shutil
import sys
from pathlib import Path

from . import commands, launchers, report, shells
from .options import YesNo
from .report import FAIL, KEPT, OK, Row

LINE = 'export PATH="$HOME/.local/bin:$PATH"'
MARKED = LINE + "  # added by claude-setup's installer"


# ---- Windows ----
def same(entry, folder):
    return os.path.normcase(os.path.normpath(entry)) == os.path.normcase(folder)


def put_on_users_path(run, folder):
    """Any folder of commands, the designer's tools' say, on the user's Path, once."""
    if any(same(entry, folder) for entry in shells.new_terminal_path()):
        return
    commands.output("powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                    os.path.join(run.checkout.root, "installer", "add_to_path.ps1"), folder)
    report.line("put %s on your Path: open a new terminal for its commands" % run.show(folder))


def first(command, path, extensions):
    """The file a shell takes for the command: the first on path with one of the extensions."""
    return next((file for folder in path for file in (Path(folder, command + end) for end in extensions)
                 if file.is_file()), None)


def windows_rows(run, command):
    path = shells.new_terminal_path()
    extensions = os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").lower().split(";")
    seven = shutil.which("pwsh", path=os.pathsep.join(path))
    bash = shells.in_hook_shell('file=$(command -v %s) && cygpath -w "$file"' % command)
    found = {
        "Windows PowerShell": first(command, path, [".ps1", *extensions]),
        "PowerShell 7": first(command, path, [".ps1", *extensions]) if seven else "no PowerShell 7 on this PC",
        "cmd": first(command, path, extensions),
        "Git Bash": "no Git Bash on this PC" if bash is None else
                    Path(bash.stdout.decode("utf-8", "replace").strip()) if bash.returncode == 0 else None,
    }
    for shell, file in found.items():
        name, expected = "%s in %s" % (command, shell), run.show(launchers.folder(run) / command)
        if isinstance(file, str):
            yield Row(name, expected, file, KEPT)
        else:
            yield found_row(run, name, expected, file)


def found_row(run, name, expected, file):
    folder = launchers.folder(run)
    if file is None:
        return Row(name, expected, "not found", FAIL)
    if same(file.parent, folder):
        return Row(name, expected, run.show(file), OK)
    return Row(name, expected, "%s, found first" % file, FAIL,
               "%s is not the setup's: take it away, or have %s before its folder on PATH" % (file, run.show(folder)))


# ---- Linux and macOS ----
def login_files(run):
    """The files the person's shell reads as a login shell, in order, the one a line for PATH goes in first; none for a
    shell not known here. Only a shell's own rules say which: bash reads the first of its three and no other."""
    shell = Path(shells.own_shell()).name
    if shell == "zsh":
        folder = Path(os.environ.get("ZDOTDIR") or run.home)
        return [folder / name for name in (".zprofile", ".zshrc", ".zshenv")]
    if shell not in ("bash", "sh", "dash"):
        return []
    own = [run.home / name for name in (".bash_profile", ".bash_login", ".profile")][0 if shell == "bash" else 2:]
    new = own[0] if sys.platform == "darwin" else own[-1]  # Linux's .profile serves the desktop's login too
    return [next((file for file in own if file.exists()), new), run.home / ".bashrc"]


def named_at_login(run):
    """Whether one of those files puts the folder on PATH, by its text: running it could do anything."""
    return any(".local/bin" in line for file in login_files(run) if file.is_file()
               for line in file.read_text("utf-8", "replace").splitlines() if not line.lstrip().startswith("#"))


def on_path(run):
    return str(launchers.folder(run)) in [os.path.normpath(entry) for entry in shells.new_terminal_path()]


def asked(run):
    return sys.platform == "darwin" and bool(login_files(run)) and not on_path(run) and not named_at_login(run)


def profile_named(run):
    files = login_files(run)
    return run.show(files[0]) if files else "your shell's profile"


OPTION = YesNo("shellProfileLine", "May the installer add one line to your shell's profile (~/.zprofile for zsh), so that "
               "your terminal finds the lead command in ~/.local/bin", asked=asked)


def put_on_login_path(run):
    if on_path(run):
        return
    if run.choices[OPTION.key] and asked(run):
        # Why resolve: a profile that is a link, into a dotfiles repository say, stays one.
        file = login_files(run)[0].resolve()
        held = file.read_bytes() if file.exists() else b""
        run.write(file, held + (b"\n" if held and not held.endswith(b"\n") else b"") + MARKED.encode("ascii") + b"\n")
    if named_at_login(run):
        report.line("%s is not on PATH yet: %s, and its commands are found" % (run.show(launchers.folder(run)), (
            "open a new terminal" if sys.platform == "darwin" else "log out and in again")))


def login_row(run, command):
    name, expected = command + " on PATH", run.show(launchers.folder(run) / command)
    file = shutil.which(command)
    if on_path(run):
        return found_row(run, name, expected, file and Path(file))
    if named_at_login(run):
        return Row(name, expected, "found %s" % (
            "in a new terminal" if sys.platform == "darwin" else "after your next login"), KEPT)
    how = "add this line to %s: %s" % (profile_named(run), LINE)
    if run.choices[OPTION.key] is False:
        return Row(name, expected, "not on PATH, as you chose; to have it, " + how, KEPT)
    return Row(name, expected, "%s is not on PATH" % run.show(launchers.folder(run)), FAIL, how)


# ---- What a part calls ----
def cure(run):
    """The repair of a row whose program is in the folder and not on this run's PATH: what has a terminal find it, then
    the installer again, there, for what the run could not do without the program."""
    again, folder = run.checkout.command(), run.show(launchers.folder(run))
    if os.name == "nt":
        if any(same(entry, launchers.folder(run)) for entry in shells.new_terminal_path()):
            return "open a new terminal and run %s there" % again
        return "run %s, which puts %s on your Path, then open a new terminal and run it again there" % (again, folder)
    line = "" if named_at_login(run) else "add this line to %s: %s, then " % (profile_named(run), LINE)
    return line + ("open a new terminal and run %s there" if sys.platform == "darwin" else
                   "log out and in again, then run %s") % again


def put(run):
    """Have a new terminal find the commands in the folder, as far as this PC lets the setup."""
    if os.name == "nt":
        put_on_users_path(run, launchers.folder(run))
    else:
        put_on_login_path(run)


def rows(run, command):
    """The rows that say whether the person's shells find the command, and the setup's own."""
    return list(windows_rows(run, command)) if os.name == "nt" else [login_row(run, command)]
