"""usage: python (or python3) -I -S <lead plugin>/scripts/machine_lock.py <command> [<argument>...]

Runs the command under this PC's machine-wide lock (on macOS and Linux, one for each user), its input and output
straight through, and exits with its exit code, or 127 when it cannot start; a command name is found on PATH as a shell
finds it. A merge to main, an install and a Terminal settings edit each run under it (spec #361), so while one runs the
next waits its turn, saying on stderr which command holds the lock, then again each minute. A caller that waits gives
up, running nothing and exiting 1, once the process that started it is gone. The lock is freed when the command ends, or
when this process does, a crash included; on Windows the command ends with it. A command run under the lock that runs
this again goes straight on.
"""
import errno
import os
import shutil
import subprocess
import sys
import tempfile
import time

# Why an OS file lock, held by this process while its command runs: one a session wrote and deleted stayed behind when
# the session died and blocked every other until someone removed it (ADR 0005). The OS frees this one when its holder
# ends, a crash included; the file itself stays. LOCK, below, is its place on each system; LEAD_MACHINE_LOCK names
# another file (the tests' own).
# The holder's pid, command and folder fill this many bytes before the locked byte, where a waiting caller reads them.
HOLDER_BYTES = 1024
NAME = "machine_lock"
HELD = "LEAD_MACHINE_LOCK_HELD"  # the lock a command's caller holds
WAIT_LINE = 60  # seconds between the lines a waiting caller prints
GAVE_UP = 1  # the exit code of a caller that gave up waiting

if sys.platform == "win32":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    # Why this place never moves: a session still running an older copy of this script and a new one must meet (#520).
    LOCK = os.path.join(tempfile.gettempdir(), "claude-lead-machine.lock")

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
    kernel32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    SYNCHRONIZE = 0x00100000
    NO_SUCH_PROCESS = 87  # OpenProcess's ERROR_INVALID_PARAMETER for a pid no process has
    EXTENDED_LIMITS = 9  # JobObjectExtendedLimitInformation
    KILL_ON_JOB_CLOSE = 0x2000
    # Why: without it a command that starts a process to break away (CREATE_BREAKAWAY_FROM_JOB) would fail to start it.
    BREAKAWAY_OK = 0x800

    class BasicLimits(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BasicLimits), ("IoInfo", ctypes.c_uint64 * 6),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    def lock(fd):
        os.lseek(fd, HOLDER_BYTES, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

    def unlock(fd):
        # Why unlock before closing: Windows frees a lock left at close only when it gets round to it.
        os.lseek(fd, HOLDER_BYTES, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

    def starter_watch():
        """A test that the process that started this one is gone. Why a handle, not the pid: a pid is used again."""
        handle = kernel32.OpenProcess(SYNCHRONIZE, False, os.getppid())
        if not handle:
            gone = ctypes.get_last_error() == NO_SUCH_PROCESS
            return lambda: gone
        return lambda: kernel32.WaitForSingleObject(handle, 0) == 0  # WAIT_OBJECT_0: it ended

    def tie():
        """Put this process, and so every process its command starts, in a Job object that Windows ends when this
        process ends: the command never runs on unlocked after a crash here (PR #386 review). The function it hands
        back unties them, for a command that ended: a process it left running then stays, as before."""
        job = kernel32.CreateJobObjectW(None, None)

        def limit(flags):
            info = ExtendedLimits()
            info.BasicLimitInformation.LimitFlags = flags
            return kernel32.SetInformationJobObject(job, EXTENDED_LIMITS, ctypes.byref(info), ctypes.sizeof(info))

        if not (job and limit(KILL_ON_JOB_CLOSE | BREAKAWAY_OK)
                and kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess())):
            error = ctypes.WinError(ctypes.get_last_error())
            print("%s: the command is not tied to this process, so a crash here would leave it running: %s"
                  % (NAME, error), file=sys.stderr, flush=True)
            return lambda: None
        # Why the handle stays open: closing the last one with the flag on ends every process in the job, this one too.
        return lambda: limit(BREAKAWAY_OK)
else:
    import fcntl

    # Why the home folder, not the temp folder: /tmp is every user's, so one person's file there shuts out the next, and
    # with TMPDIR set, as macOS and some shells set it, two sessions of one user would each take a lock of their own.
    # Why the home itself, not ~/.claude: it is there before the first install, which runs under this lock (#520).
    LOCK = os.path.join(os.path.expanduser("~"), ".claude-lead-machine.lock")

    def lock(fd):
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def unlock(fd):
        pass  # closing the file frees a flock at once

    def starter_watch():
        """A test that the process that started this one is gone: its orphan is handed to another parent."""
        parent = os.getppid()
        return lambda: os.getppid() != parent

    def tie():
        return lambda: None


def take(fd):
    """Lock the byte after the holder's text, or say it is held already."""
    try:
        lock(fd)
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
    starter_gone = starter_watch()
    # Why 0600: anyone who can open the file, even only to read it, can take a flock on it and hold this user up.
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        start = said = None
        while not take(fd):
            # Why: install.ps1 starts this and waits on it; an install ended meanwhile would leave it waiting, to take
            # the lock later and run its command with no one watching (PR #386 review).
            if starter_gone():
                print("%s: the process that started this one is gone, so it gave up waiting and ran nothing" % NAME,
                      file=sys.stderr, flush=True)
                return GAVE_UP
            now = clock()
            # Why said again each minute, and no time limit: an install or a queue of merges takes minutes, so only
            # the agent waiting can tell a hung holder, and the repeated line is what it sees (as tests/run.py's wait).
            if said is None or now - said >= WAIT_LINE:
                os.lseek(fd, 0, os.SEEK_SET)
                who = os.read(fd, HOLDER_BYTES).decode("utf-8", "replace").strip() or "a caller that has not said who it is"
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
        os.write(fd, holder.encode("utf-8")[:HOLDER_BYTES].ljust(HOLDER_BYTES))
        untie = tie()
        try:
            return run(argv, dict(os.environ, **{HELD: path}))
        finally:
            untie()
            unlock(fd)
    finally:
        os.close(fd)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
