"""The setup's commands in ~/.local/bin, `lead` and `designer`: a thin wrapper for each, and the launcher both start,
launch.py, beside them. A wrapper finds the launcher by its own place, so none holds a path of the PC: one written into a
batch file is read in the console's code page, and a home with a letter that page lacks was never found (#303).

A wrapper starts nothing without a Python the merge gate can run with, and it asks the one the gate's hook would take:
python, else python3 (plugins/lead/hooks/hooks.json). Why no second try when that one is too old: the hook makes none,
and where it cannot run every merge goes through.
"""
import os

from .report import FAIL, OK, Row
from .run import SAME

LAUNCHER = "claude-setup-launch.py"

# Built here and not kept as files of the clone: a checkout on Windows may give a file CRLF, which no sh can run.
SH = """#!/bin/sh
# The %(command)s command, written by claude-setup's install.py, which overwrites it on its next run
py=$(command -v python || command -v python3)
if [ -z "$py" ]; then echo '%(none)s' >&2; exit 1; fi
if ! "$py" -I -S -c '%(enough)s' >/dev/null 2>&1; then echo "$py %(old)s" >&2; exit 1; fi
exec "$py" -I -S "${0%%/*}/%(launcher)s" %(command)s "$@"
"""
# Why %%~$PATH:p and not `where`: cmd and where look in the current folder first, where a project may have a python.exe.
CMD = """@rem The %(command)s command, written by claude-setup's install.py, which overwrites it on its next run
@setlocal EnableExtensions DisableDelayedExpansion
@set "lead_py="
@for %%%%p in (python.exe) do @set "lead_py=%%%%~$PATH:p"
@if not defined lead_py for %%%%p in (python3.exe) do @set "lead_py=%%%%~$PATH:p"
@if not defined lead_py goto none
@"%%lead_py%%" -I -S -c "%(enough)s" >nul 2>nul || goto old
@set lead_typed=%%1
@"%%lead_py%%" -I -S "%%~dp0%(launcher)s" %(command)s %%*
@exit /b %%errorlevel%%
:none
@echo %(none)s>&2
@exit /b 1
:old
@echo "%%lead_py%%" %(old)s>&2
@exit /b 1
"""
WORDS = {
    "launcher": LAUNCHER,
    "enough": "import sys; sys.exit(sys.version_info < (3, 11))",
    "none": "neither python nor python3 is found on PATH, and claude-setup needs one, so %s starts nothing: install "
            "Python 3.11 or later",
    "old": "is not Python 3.11 or later, which claude-setup needs, so %s starts nothing: put such a Python first on PATH",
}


def folder(run):
    return run.home / ".local/bin"


def wrappers(run, command):
    """The files the command is, path to bytes: the one sh runs, Git Bash's on Windows, and there one for the others."""
    words = {"command": command, **{name: text.replace("%s", command) for name, text in WORDS.items()}}
    files = {folder(run) / command: (SH % words).encode("ascii")}
    if os.name == "nt":
        files[folder(run) / (command + ".cmd")] = (CMD % words).replace("\n", "\r\n").encode("ascii")
    return files


def launcher(run):
    """The launcher's one file, path to bytes. The lead part owns it, as every PC has that part."""
    return {folder(run) / LAUNCHER: run.checkout.files("installer")["launch.py"]}


def make_runnable(run, command):
    """Let the system run the sh wrapper: a file's bytes say nothing of that."""
    if os.name != "nt":
        (folder(run) / command).chmod(0o755)


def row(run, title, files, command):
    """The row of the command's files, those the part's files() gives."""
    said = ["%s %s" % (path.name, state) for path, state in
            ((path, run.compare(path, data)) for path, data in files.items()) if state != SAME]
    if not said and not os.access(folder(run) / command, os.X_OK):
        said = [command + " cannot be run"]
    return Row(title, "%s in %s" % (", ".join(path.name for path in files), run.show(folder(run))),
               "; ".join(said) or "same", FAIL if said else OK)
