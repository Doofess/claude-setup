"""usage: python -I -S <lead plugin>/scripts/machine_lock.py <command> [<argument>...]

Runs the command under this PC's machine-wide lock, its input and output straight through, and exits with its exit
code, or 127 when it cannot start; a command name is found on PATH as a shell finds it. A merge to main, an install and
a Terminal settings edit each run under it (spec #361), so while one runs the next waits its turn, saying on stderr
which command holds the lock, then again each minute. The lock is freed when the command ends, or when this process
does, a crash included. A command run under the lock that runs this again goes straight on.
"""
import errno
import os
import shutil
import subprocess
import sys
import tempfile
import time

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

# Why an OS file lock, held by this process while its command runs: one a session wrote and deleted stayed behind when
# the session died and blocked every other until someone removed it (ADR 0005). The OS frees this one when its holder
# ends, a crash included; the file itself stays. LEAD_MACHINE_LOCK names another file (the tests' own).
LOCK = os.path.join(tempfile.gettempdir(), "claude-lead-machine.lock")
# The holder's pid, command and folder sit before the locked byte, where a waiting caller can read them.
HOLDER = 1024
NAME = "machine_lock"
HELD = "LEAD_MACHINE_LOCK_HELD"  # the lock a command's caller holds
WAIT_LINE = 60  # seconds between the lines a waiting caller prints


def take(fd):
    """Lock the byte after the holder's text, or say it is held already."""
    try:
        if sys.platform == "win32":
            os.lseek(fd, HOLDER, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
            return False
        raise


def run(argv, env=None):
    """The command's exit code, or 127, as a shell gives, for one that cannot start."""
    # Why shutil.which: it reads PATH in order with PATHEXT, as a shell does; CreateProcess alone finds only an .exe.
    found = shutil.which(argv[0]) or argv[0]
    try:
        return subprocess.run([found, *argv[1:]], env=env).returncode
    except OSError as e:
        print("%s: cannot run %s: %s" % (NAME, argv[0], e.strerror or e), file=sys.stderr)
        return 127


def main(argv, clock=time.monotonic):
    if not argv:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    path = os.path.abspath(os.environ.get("LEAD_MACHINE_LOCK") or LOCK)
    # Why: the installer takes the lock itself, so an install run under it would wait forever on its own caller. The
    # holder names its lock in its command's environment, which that command's own children inherit.
    if os.environ.get(HELD) == path:
        return run(argv)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o666)
    try:
        start = said = None
        while not take(fd):
            now = clock()
            # Why said again each minute, with no give-up: an install or a queue of merges takes minutes, so only the
            # agent waiting can tell a hung holder, and the repeated line is what it sees (as tests/run.py's wait).
            if said is None or now - said >= WAIT_LINE:
                os.lseek(fd, 0, os.SEEK_SET)
                who = os.read(fd, HOLDER).decode("utf-8", "replace").strip() or "a caller that has not said who it is"
                if said is None:
                    start, wait = now, "waiting"
                else:
                    wait = "still waiting, %d min so far," % ((now - start) // 60)
                print("%s: %s for the command that holds this PC's lock to end: %s (lock: %s)" % (NAME, wait, who, path),
                      file=sys.stderr, flush=True)
                said = now
            time.sleep(0.5)
        # One line, so a waiting caller's own line stays one: a command's argument may hold line breaks.
        command = " ".join(subprocess.list2cmdline(argv).split())
        holder = "pid %d, %s, in %s, since %s" % (os.getpid(), command, os.getcwd(), time.strftime("%H:%M"))
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, holder.encode("utf-8")[:HOLDER].ljust(HOLDER))
        try:
            return run(argv, dict(os.environ, **{HELD: path}))
        finally:
            # Why unlock before closing: Windows frees a lock left at close only when it gets round to it.
            if sys.platform == "win32":
                os.lseek(fd, HOLDER, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    finally:
        os.close(fd)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
