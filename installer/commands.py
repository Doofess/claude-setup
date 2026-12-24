"""The programs the installer calls, each found on PATH, or claude in its own folder too: the one way it reaches anything
outside the home, but for a vendor's release, which tools.py downloads itself."""
import contextlib
import os
import subprocess
from pathlib import Path

from . import launch


class CommandFailed(Exception):
    pass


def find(name, path=None):
    """The file run() starts for the program, or None: the first on PATH, or on the path given. claude is then looked for
    in ~/.local/bin, where its native installer puts it on Windows, macOS and Linux alike: on a new PC no terminal looks
    there yet, and what needs claude would wait for a second run (#524). Why the folder is not put on this run's PATH
    instead: off Windows that PATH says what the person's terminal finds, so the step and the rows of on_path.py would
    take it for done."""
    found = launch.on_path(name, path)
    if not found and name == "claude":
        found = launch.on_path(name, str(Path.home() / ".local/bin"))
    return found


def run(name, *args, env=None, cwd=None, timeout=None, live=False, console=False):
    """The finished `name args...`, its stdout and stderr as bytes. Why the lookup: Windows starts only an .exe by its
    bare name, and npm there, as every fake of the tests, is a .cmd.

    env      variables it gets beside this process's own
    cwd      the folder it runs in
    timeout  the seconds after which it is ended with all it started, and CommandFailed says so
    live     its words go straight to the person, a download's progress say, and stdout and stderr are None: for a
             part's install() alone, as in rows() they would land in the middle of --json
    console  on Windows it gets a hidden console of its own, whose code page it may set: the terminal's stays
    """
    # Why the variable: a .cmd, npm's say, calls others by their bare names, and without it cmd takes one of the current
    # folder, a project's own, before PATH's. In capitals, as os.environ has every name there, so none is in env twice.
    alone = {"NoDefaultCurrentDirectoryInExePath".upper(): "1"} if os.name == "nt" else {}
    env = {**os.environ, **alone, **(env or {})}
    found = find(name, env.get("PATH"))
    if not found:
        raise CommandFailed("%s not found on PATH" % name)
    asked, to = [found, *map(str, args)], None if live else subprocess.PIPE
    group = timeout is not None and os.name != "nt"
    program = subprocess.Popen(asked, stdin=subprocess.DEVNULL, stdout=to, stderr=to, env=env, cwd=cwd,
                               start_new_session=group,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if console else 0)
    try:
        out, err = program.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as late:
        end(program, group)
        raise CommandFailed("%s: not done after %g seconds" % (" ".join([name, *asked[1:]]), timeout)) from late
    except BaseException:  # Ctrl+C
        end(program, group)
        raise
    return subprocess.CompletedProcess(asked, program.returncode, out, err)


def end(program, group):
    """End program, and what it started where it leads a group of its own or on Windows. Why not program.kill() alone:
    it would leave npm's own process running behind its ended .cmd, still holding the pipes this run reads."""
    if group:
        with contextlib.suppress(PermissionError):  # macOS says this of a group whose last process has just ended
            os.killpg(program.pid, 9)
    elif os.name == "nt":
        subprocess.run([os.path.join(os.environ["SYSTEMROOT"], "System32", "taskkill.exe"), "/T", "/F", "/PID",
                        str(program.pid)], stdin=subprocess.DEVNULL, capture_output=True)
    program.kill()
    program.wait()


def output(name, *args, **how):
    """What `name args...` printed, as bytes, with run()'s options; CommandFailed with its own words when it failed."""
    done = run(name, *args, **how)
    if done.returncode:
        said = (done.stderr or b"").decode("utf-8", "replace").strip() or "exit code %d" % done.returncode
        raise CommandFailed("%s %s: %s" % (name, " ".join(map(str, args)), said))
    return done.stdout or b""
