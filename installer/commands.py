"""The programs the installer calls, each found on PATH: the one way it reaches anything outside the home."""
import shutil
import subprocess


class CommandFailed(Exception):
    pass


def run(name, *args):
    """The finished `name args...`, its stdout and stderr as bytes. Why the lookup: Windows starts only an .exe by its
    bare name, and npm there, as every fake of the tests, is a .cmd."""
    found = shutil.which(name)
    if not found:
        raise CommandFailed("%s not found on PATH" % name)
    return subprocess.run([found, *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True)


def output(name, *args):
    """What `name args...` printed, as bytes; CommandFailed with its own words when it failed."""
    done = run(name, *args)
    if done.returncode:
        said = done.stderr.decode("utf-8", "replace").strip() or "exit code %d" % done.returncode
        raise CommandFailed("%s %s: %s" % (name, " ".join(map(str, args)), said))
    return done.stdout
