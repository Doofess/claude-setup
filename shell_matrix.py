"""Proves every shell sees the same setup: runs the installer's check, claude and python in each one.

Usage: python shell_matrix.py [--json] [--print-commands]

The shells are Windows PowerShell, PowerShell 7, Git Bash and cmd on Windows, and the person's own
shell (installer/shells.py's own_shell) and PowerShell 7 elsewhere. It starts each one the PC has as a
new terminal would, its startup files read and the PATH that terminal gives it, not the one this
process has (windows_shells, posix_shells), so what only some shells have shows. Inside each it runs
the check of the installer in charge of the PC (install_check: install.py's where the PC has its
config, else install.ps1's), `claude --version` and the python that shell resolves. No status line is
run since #324: the better-tui mod draws the bar inside Claude Code. It prints one column per shell,
one the PC lacks as missing and, off Windows, a bash or zsh that is not the person's as not compared,
and exits 1 when any shell it asked differs or a check fails. Run it only from main after the install:
it proves the setup that install put on this PC, and a branch's own check is the installer's, from its
worktree.

It changes nothing of the setup and writes nothing of its own, but a shell or program it starts may
write its own files in the home, as in any terminal: PowerShell 7 a startup cache, a telemetry id and
an empty Modules folder (~/.cache/powershell and ~/.local/share/powershell on Linux). Why that is let
be: POWERSHELL_TELEMETRY_OPTOUT stops the id alone, -NoProfile nothing more, and XDG_CACHE_HOME with
XDG_DATA_HOME only moves the rest, and hides the person's own modules from their profile (7.7.1, run
on Ubuntu, #535).
"""
import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

REPO = Path(__file__).resolve().parent
if __name__ == "__main__":
    # The matrix writes nothing of its own, and importing installer/ would leave its __pycache__ in the clone.
    sys.dont_write_bytecode = True
sys.path.insert(0, str(REPO))  # python -I, as /setup:setup-check runs this, leaves the script's own folder out

from installer import commands as programs
from installer import shells as installer_shells

WINDOWS, MACOS = os.name == "nt", sys.platform == "darwin"
SHELL_NAMES = ("powershell", "pwsh", "git-bash", "cmd") if WINDOWS else ("bash", "zsh", "pwsh")
PYTHON = "python" if WINDOWS else "python3"  # as a person types it there, and as the installer names it
# The PATH a login starts from on macOS, and on a Linux whose /etc/environment names none.
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin" if MACOS else "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
# What a terminal has on Linux and macOS before its shell reads a file, beside LC_* and XDG_*. Why not TERM_PROGRAM: by
# it macOS's own startup files keep a session file in the home for each Terminal window, and none was opened.
KEPT = ("HOME", "USER", "LOGNAME", "SHELL", "LANG", "LANGUAGE", "TERM", "TMPDIR", "DISPLAY", "WAYLAND_DISPLAY",
        "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS", "SSH_AUTH_SOCK")
TIMEOUT = 300
OK_STATUSES = ("ok", "kept")
# Why a shell was not asked, as the table says it: the PC lacks it, or it is not the person's (find_shells).
MISSING, NOT_COMPARED = "missing", "not compared"
NO_TERMINAL = ("bash: cannot set terminal process group", "bash: no job control in this shell")
PY_PROBE = 'import sys;print(sys.executable, sys.version.split()[0])'


class Shell(NamedTuple):
    """A shell the PC has: its name, what starts it, up to the command it is to run, and the environment a new terminal
    starts it in."""

    name: str
    start: list
    env: dict


def find_git_bash(path):
    """Like install.ps1's Get-GitBash: CLAUDE_CODE_GIT_BASH_PATH, else bin\\bash.exe beside the git on path."""
    env = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if env and os.path.exists(env):
        return env
    git = shutil.which("git", path=path)
    if git:
        d = Path(git).parent
        for root in (d, d.parent, d.parent.parent):
            cand = root / "bin" / "bash.exe"
            if cand.exists():
                return str(cand)
    return None


def _pwsh(path):
    found = shutil.which("pwsh", path=path)
    if found:
        return found
    cand = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "PowerShell" / "7" / "pwsh.exe"
    return str(cand) if cand.exists() else None


def windows_shells():
    """The shells of a Windows PC as Windows Terminal starts them, by name: what starts each, None where it is not
    found, and its environment."""
    # Left out: the module path of a parent pwsh, which breaks Windows PowerShell 5.1's module autoload, and the PATH a
    # parent login Git Bash started with, from which a nested one builds its own in place of the PATH it is given.
    env = {name: value for name, value in os.environ.items() if name.upper() not in ("PSMODULEPATH", "ORIGINAL_PATH")}
    env["PATH"] = os.pathsep.join(installer_shells.new_terminal_path())
    # This process's own PATH too: a shell found nowhere is passed over, so it is looked for wherever it may be.
    path = os.pathsep.join([env["PATH"], os.environ.get("PATH", "")])
    ps, pwsh, bash = shutil.which("powershell.exe", path=path), _pwsh(path), find_git_bash(path)
    cmd = os.environ.get("COMSPEC") or shutil.which("cmd.exe", path=path)
    return {
        "powershell": (ps and [ps, "-NoLogo", "-Command"], env),
        "pwsh": (pwsh and [pwsh, "-NoLogo", "-Command"], env),
        "git-bash": (bash and [bash, "-i", "-l", "-c"], env),  # as the Git Bash profile the installer gives Terminal
        "cmd": (cmd and [cmd, "/c"], env),
    }


def system_env():
    """What a login on Linux or macOS starts from: who and where the person is, and the PATH the system gives before any
    startup file has run. Nothing else of this process's own, as what the shell that started it had exported would then
    pass for every shell's."""
    env = {name: value for name, value in os.environ.items() if name in KEPT or name.startswith(("LC_", "XDG_"))}
    env["SHELL"] = installer_shells.own_shell()
    env["PATH"] = SYSTEM_PATH
    with contextlib.suppress(OSError):  # macOS has none
        named = re.findall(r"^\s*(?:export\s+)?PATH=(.*?)\s*$", Path("/etc/environment").read_text("utf-8", "replace"),
                           re.MULTILINE)
        env["PATH"] = named[-1].strip("\"'") if named else SYSTEM_PATH
    return env


def login_env(system):
    """The environment the person's own login shell makes of system_env(), or CommandFailed. Why no going on without it:
    every shell would lack the same folders, and so match."""
    ask = shlex.join([sys.executable, "-I", "-S", "-c", "import json, os; print(json.dumps(dict(os.environ)))"])
    login = Shell("login", [system["SHELL"], "-l", *(["-i"] if MACOS else []), "-c"], system)
    try:
        _, out, err = run_in(login, ask, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise programs.CommandFailed(f"login shell {system['SHELL']}: {error}") from error
    env = last_json(out)
    if not env:
        raise programs.CommandFailed(f"login shell {system['SHELL']}: {_reason(out, err) or 'it ran no command'}")
    return env


def posix_shells():
    """As windows_shells(), for the person's own shell, whichever it is, and PowerShell 7. On Linux a terminal's shell is
    no login shell: the desktop's session was the login, and the shell adds what its own startup files say to that. On
    macOS each terminal is a login of its own, and PowerShell 7 is started in one."""
    system = system_env()
    login = login_env(system)
    own = system["SHELL"]
    pwsh = shutil.which("pwsh", path=os.pathsep.join([login["PATH"], os.environ.get("PATH", "")]))  # as in windows_shells()
    return {
        Path(own).name: ([own, "-l", "-i", "-c"], system) if MACOS else ([own, "-i", "-c"], login),
        "pwsh": (pwsh and [pwsh, "-NoLogo", "-Command"], login),
    }


def find_shells():
    """Each of SHELL_NAMES, and the person's own shell, to its Shell or to why it is not asked: MISSING where the PC lacks
    it; NOT_COMPARED, off Windows, for one that is not the person's, there or not. Why: the setup writes into the startup
    files of the person's own shell alone, so any other could differ for ever (the owner's decision on #535)."""
    found = windows_shells() if WINDOWS else posix_shells()
    shells = dict.fromkeys(SHELL_NAMES, NOT_COMPARED)
    shells.update({name: Shell(name, start, env) if start else MISSING for name, (start, env) in found.items()})
    return shells


def quoted(name, path):
    """path as a person types it in the shell of that name."""
    if name == "cmd":
        return f'"{path}"'
    if name in ("powershell", "pwsh"):
        return "'" + str(path).replace("'", "''") + "'"
    return shlex.quote(str(path))


def install_check(name):
    """The check of the installer in charge of this PC, as typed in the shell of that name: the new one's where the PC has
    its config (spec #512), else install.ps1's, and off Windows, where that one never ran, the new one's all the same,
    which says that the PC is not set up yet. Neither takes a flag that decides what a check expects: install.ps1's went
    with #324 and #418, and the state file's record of one is not read."""
    if not WINDOWS or (Path.home() / ".claude" / "claude-setup.json").exists():
        return f"{PYTHON} {quoted(name, REPO / 'install.py')} --check --json"
    # As decided (Q122, Q123): pwsh, no profile, the script by its Windows path in Git Bash too, so the check reads the
    # repo the same in every shell.
    return f"pwsh -NoProfile -File {quoted(name, REPO / 'install.ps1')} -Check -Json"


def commands(name):
    """The command strings run inside the shell of that name: install check, claude, python."""
    return {"install": install_check(name), "claude": "claude --version", "python": f'{PYTHON} -I -c "{PY_PROBE}"'}


def build_argv(shell, command):
    """argv (or, for cmd, a command line string) that runs one command string in the shell."""
    if shell.name == "cmd":
        # cmd strips one outer pair of quotes after /c, so quote the whole command line itself.
        return " ".join(f'"{p}"' if " " in p else p for p in shell.start) + f' "{command}"'
    return [*shell.start, command]


def run_in(shell, command, timeout=TIMEOUT):
    # Why a session, or on Windows a hidden console, of its own: interactive shells side by side would take the terminal
    # the matrix runs in from each other, and from the person.
    proc = subprocess.Popen(build_argv(shell, command), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, encoding="utf-8", errors="replace", env=shell.env, cwd=str(REPO),
                            start_new_session=not WINDOWS, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        programs.end(proc, group=not WINDOWS)
        try:
            proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        raise
    return proc.returncode, out or "", err or ""


def last_json(text):
    for line in reversed(text.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                return None
    return None


def last_line(text):
    """The last line of text that says something, or "": what a command said, after what the shell's startup files print
    and what an interactive bash always says with no terminal."""
    said = [line.strip() for line in text.splitlines()]
    return next((line for line in reversed(said) if line and not line.startswith(NO_TERMINAL)), "")


def _reason(stdout, stderr):
    """The last line of stderr (stdout's when stderr says nothing), trimmed: why a command printed no JSON."""
    return (last_line(stderr) or last_line(stdout))[:200]


def probe(shell):
    """Runs the checks inside one shell and returns its result dict; of one of find_shells() that is not asked, why not."""
    if shell in (MISSING, NOT_COMPARED):
        return {shell: True}
    cmds = commands(shell.name)
    res = {"missing": False, "exit": -1, "rows": [], "failures": [], "claude": "", "python": "", "errors": []}

    def attempt(label, command):
        try:
            return run_in(shell, command)
        except (subprocess.TimeoutExpired, OSError) as e:
            res["errors"].append(f"{label}: {type(e).__name__}: {e}")
            return None

    out = attempt("install check", cmds["install"])
    if out:
        res["exit"] = out[0]
        doc = last_json(out[1])
        if doc is None:
            why = _reason(out[1], out[2])
            res["errors"].append("install check: no JSON line in the output" + (f": {why}" if why else ""))
        else:
            res["rows"] = doc.get("rows", [])
            res["failures"] = doc.get("failures", [])
    out = attempt("claude", cmds["claude"])
    if out:
        res["claude"] = last_line(out[1])
        if out[0] != 0:
            res["errors"].append(f"claude --version exited {out[0]}")
    out = attempt("python", cmds["python"])
    if out:
        res["python"] = last_line(out[1])
        if out[0] != 0:
            res["errors"].append(f"python exited {out[0]}")
    return res


def _why_not_asked(result):
    """MISSING or NOT_COMPARED, or None for a shell that was asked."""
    return next((why for why in (MISSING, NOT_COMPARED) if result.get(why)), None)


def _asked(results):
    return {s: r for s, r in results.items() if not _why_not_asked(r)}


def compare(results):
    """One line per difference between the shells that were asked; an empty list means they match. One the PC lacks is no
    difference, nor is one that is not the person's (#535); the table still shows each, as MISSING or NOT_COMPARED."""
    lines = []
    here = _asked(results)
    if not here:
        # Why: nothing was asked, so nothing would differ, and a PC nobody looked at would pass.
        return ["no shell was found to ask"]
    for shell, r in here.items():
        for err in r.get("errors", []):
            lines.append(f"{shell}: {err}")
    # Failures the table has no row for: a step's own, such as `agent wiki: gh not found on PATH`, which only a full
    # run adds (the check skips those steps), so none today. The "same experience:" ones are rows already.
    seen = {}
    for shell, r in here.items():
        for f in r.get("failures", []):
            if not f.startswith("same experience:"):
                seen.setdefault(f, []).append(shell)
    for f, shells in seen.items():
        lines.append(f"install check failed: {f} (in {', '.join(shells)})")
    for shell, r in here.items():
        if (r.get("exit", 0) > 0 and r.get("rows") and not r.get("failures")
                and not any(rw["status"] == "FAIL" for rw in r["rows"])):
            lines.append(f"{shell}: install check exited {r['exit']} with no failing row")
    names = []
    for r in here.values():
        for rw in r.get("rows", []):
            if rw["name"] not in names:
                names.append(rw["name"])
    for name in names:
        status = {}
        for shell, r in here.items():
            found = [rw["status"] for rw in r.get("rows", []) if rw["name"] == name]
            status[shell] = found[0] if found else "absent"
        if len(set(status.values())) > 1:
            lines.append(f"{name}: status differs: " + ", ".join(f"{s} {v}" for s, v in status.items()))
        elif next(iter(status.values())) not in OK_STATUSES:
            lines.append(f"{name}: {next(iter(status.values()))} in " + ", ".join(status))

    def differs(key, label):
        vals = {s: r.get(key, "") for s, r in here.items()}
        if len({json.dumps(v) for v in vals.values()}) > 1:
            lines.append(f"{label} differs: " + ", ".join(f"{s} {v!r}" for s, v in vals.items()))

    differs("claude", "claude version")
    differs("python", "python")
    return lines


def format_table(results, diffs):
    shells = list(results)
    names = []
    for r in results.values():
        for rw in r.get("rows", []):
            if rw["name"] not in names:
                names.append(rw["name"])

    def cell(shell, key):
        r = results[shell]
        if _why_not_asked(r):
            return _why_not_asked(r)
        if key == "claude":
            return r.get("claude", "") or "-"
        if key == "python":
            return r.get("python", "") or "-"
        found = [rw["status"] for rw in r.get("rows", []) if rw["name"] == key]
        return found[0] if found else "absent"

    keys = names + ["claude", "python"]
    wk = max(len(k) for k in keys)
    wc = {s: max(len(s), *(len(cell(s, k)) for k in keys)) for s in shells}
    out = ["  ".join(["".ljust(wk)] + [s.ljust(wc[s]) for s in shells])]
    for k in keys:
        out.append("  ".join([k.ljust(wk)] + [cell(s, k).ljust(wc[s]) for s in shells]))
    if diffs:
        out.append(f"shell matrix: {len(diffs)} difference(s)")
        out.extend("  " + d for d in diffs)
    else:
        out.append(f"shell matrix: all {len(_asked(results))} shells match")
    return "\n".join(out) + "\n"


def main(argv):
    # Piped, Windows Python writes the ANSI code page (cp1252 on most PCs), which can't hold every character of a
    # path or a row's text. /setup-check reads the output through a pipe.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    fault = []
    try:
        shells = find_shells()
    except programs.CommandFailed as error:  # without that PATH no shell can be started as it should be
        shells, fault = {}, [f"the PATH of a new terminal cannot be read: {error}"]
    if "--print-commands" in argv:
        if fault:
            print(fault[0])
            return 1
        for name, shell in shells.items():
            asked = shell not in (MISSING, NOT_COMPARED)
            print(name, shell.start if asked else shell)
            if asked:
                print("  ", build_argv(shell, commands(name)["install"]))
        return 0
    with ThreadPoolExecutor(max_workers=len(SHELL_NAMES)) as pool:
        results = dict(zip(shells, pool.map(probe, shells.values())))
    diffs = fault or compare(results)
    if "--json" in argv:
        print(json.dumps({"results": results, "differences": diffs}, indent=2))
    else:
        sys.stdout.write(format_table(results, diffs))
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
