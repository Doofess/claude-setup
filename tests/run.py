"""The whole Python suite in parallel: the tests `python -m unittest discover -s tests` finds, in slices of each test
class shared out to a pool of worker processes, a progress line on stderr at most every 15 s, and unittest's own report
and exit code at the end, its counts line followed by a line naming each test that failed the run.

    python tests/run.py            the suite, from the repo root
    python tests/run.py -j 8       with 8 workers (default: 3/8 of the CPU count, at least 1)
    python tests/run.py -s <dir>   another folder's tests
    python tests/run.py -p test_install.py   one file's tests (a glob, as discover's -p)
    python tests/run.py --list     the test ids, one per line, without running them

A run without -p or --list is a whole run: before it finds the tests it takes the lead plugin's machine-wide lock,
where the installed lead plugin has its lock command (RUN_PY_MACHINE_LOCK_SCRIPT names another copy), then this PC's
whole-run lock, one for each user: a file in the temp folder on Windows, in the home folder on macOS and Linux
(RUN_PY_LOCK names another). While another run holds either, it waits, saying so each minute.

Every run keeps its temp files in a run folder of its own under %TEMP%\\claude\\claude-setup-tests, on macOS and Linux
claude-setup-tests-<uid> in the temp folder (RUN_PY_TEMP names another parent), each worker in a folder of its own there,
names it in RUN_PY_RUN_FOLDER for the files its tests share, and removes it when it ends, red or green; it first removes
the run folders there that killed runs left, once a day old. On Windows it holds one of Git's shells open meanwhile, so
that the shells its tests start all have a /tmp that stays.
"""
import argparse
import contextlib
import errno
import importlib.util
import multiprocessing
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from fractions import Fraction
from typing import NamedTuple

from support import posix_shell

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

HERE = os.path.dirname(os.path.abspath(__file__))
# Why: ProcessPoolExecutor refuses more than 61 workers on Windows (a WaitForMultipleObjects limit).
WINDOWS_MAX_WORKERS = 61 if sys.platform == "win32" else 1 << 16
# Why: one class of a few slow tests (the installer's, each a PowerShell run) set the floor of a whole run, so a class
# is shared out in slices of this many tests, each slice with its own class fixture.
SLICE = 4
# Why this share of the CPUs: a default run is to leave six of this PC's 32 free (the owner's Q149 on #334). Each worker
# starts pwsh and python children, so 26 workers (the CPU count less six) still held 95% of a whole run's samples above
# 81% of the CPUs, and 12 held 5-24% (#449, measured 2026-12-20); the owner chose 12 here, at least 1 anywhere, judged
# on the run's 95th percentile. -j still sets any count.
SHARE = Fraction(3, 8)
MODEL_THREADS = "2"  # each worker's OMP_NUM_THREADS, unless the caller set a count (see start)
# Why: a pool that breaks before any worker starts a unit (a worker that dies on loading the tests) makes no progress,
# and a fresh one would break the same way forever, so the run gives up after this many in a row.
RETRIES = 3
# Why a line at most this often: a line per unit put hundreds of lines into an agent's context on a foreground run;
# one every 15 s still shows a backgrounded run's output file moving (#281).
PROGRESS = 15
# Why one whole run at a time on a PC: four or five agents' whole runs at once failed timing tests that passed alone
# (#282, wiki SIM 0031). An OS file lock, so a holder that crashes or is ended frees it; the file itself stays.
# Why the home folder on macOS and Linux: /tmp is every user's, so one's lock file there shuts out the next, and two
# sessions of one user may have different TMPDIRs (#518, as the machine-wide lock since #520). On Windows, where each
# user has a temp folder, the place never moves: a checkout with an older copy of this file and this one must meet.
LOCK = (os.path.join(tempfile.gettempdir(), "claude-setup-run-py.lock") if sys.platform == "win32" else
        os.path.join(os.path.expanduser("~"), ".claude-setup-run-py.lock"))
# The holder's pid and folder sit before the locked byte, where a waiting run can read them.
HOLDER = 1024
HELD = "RUN_PY_LOCK_HELD"  # the lock a run's ancestor holds
WAIT_LINE = 60  # seconds between the lines a waiting run prints
# Why a whole run takes the lead plugin's machine-wide lock too: Doofess/better-tui's `npm test` runs under it, as a
# merge to main and an install do, so the two repositories' suites never overlap on one PC (#487, the owner's decision
# of 2026-12-21; spec #480 story 34). Its lock command is the one source of its file, its holder byte and its HELD
# variable, so the run loads it by path; a PC with no lead plugin installed runs with the whole-run lock alone.
MACHINE_LOCK_SCRIPT = os.path.join(os.path.expanduser("~"), ".claude", "claude-setup-plugins", "lead", "scripts",
                                   "machine_lock.py")
# Why a run keeps its temp files under this parent: random-named test folders directly under %TEMP% were 70% of
# Defender's scan time on the dev PC, and %TEMP% had grown to 69 GB (#476, wiki desktop-health-2026-12). Temp\claude is
# Claude Code's own temp folder, which that PC's Defender skips; under the temp folder it is the same profile-relative
# path on every PC, and outside every checkout, as the git guard's tests need their temp folders. RUN_PY_TEMP names
# another; a run exports the one it uses, so a run nested in it uses that one too.
# Why the user's id in its name on macOS and Linux: in /tmp, which every user shares, the first user's folder would take
# no run folder of the next one's (#518).
TEMP_PARENT = (os.path.join(tempfile.gettempdir(), "claude", "claude-setup-tests") if sys.platform == "win32" else
               os.path.join(tempfile.gettempdir(), "claude-setup-tests-%d" % os.getuid()))
TEMP_VARS = ("TEMP", "TMP", "TMPDIR")  # Windows reads TMP then TEMP, Python and POSIX tools TMPDIR first
# The only folders a sweep removes: mkdtemp's names with the "run-" prefix. Why: RUN_PY_TEMP can name any parent, so a
# sweep must never delete a folder another tool made there.
RUN_FOLDER = re.compile(r"run-[a-z0-9_]{8}")
RUN_LOCK = "run.lock"  # in each run folder, locked while its run lives
STALE = 24 * 3600  # seconds: a run folder older than this whose lock is free is a killed run's
_units = []
_marks = None  # this worker's folder for the files that say which units it started


def units(suite):
    """Discover's suite cut into units a worker runs whole: a slice of one test class, or a lone case such as the
    stand-in unittest makes for a module that cannot import. Discover's order, so every process agrees."""
    tests = list(suite)
    if tests and not any(isinstance(t, unittest.TestSuite) for t in tests):
        for i in range(0, len(tests), SLICE):
            yield unittest.TestSuite(tests[i:i + SLICE])
        return
    for test in tests:
        if isinstance(test, unittest.TestSuite):
            yield from units(test)
        else:
            yield test


def cases(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from cases(test)
        else:
            yield test


class Stand(NamedTuple):
    """A finished test as the parent prints it, sent from a worker as a plain tuple: unittest's report reads only str()
    and shortDescription(); the run's last lines name it by `dotted` (see dotted_name), or by `name` when that is None."""

    name: str
    doc: str | None
    dotted: str | None = None

    def __str__(self):
        return self.name

    def shortDescription(self):
        return self.doc


# Why each looked up with a default: they are unittest's private classes, so a later Python may rename one; a test it
# no longer matches is still named, by its id() or as unittest's report prints it.
SUBTEST = getattr(unittest.case, "_SubTest", ())
FIXTURE_ERROR = getattr(unittest.suite, "_ErrorHolder", ())
IMPORT_ERROR = getattr(unittest.loader, "_FailedTest", ())


def dotted_name(test):
    """The name `python -m unittest` reruns a test by from the start folder: a subtest's own test, the class or module of
    a fixture's error, the module of a module that cannot import; None for a record it cannot tell one for."""
    if isinstance(test, SUBTEST):
        test = getattr(test, "test_case", test)
    if isinstance(test, FIXTURE_ERROR):
        parent = re.fullmatch(r"\w+ \(([\w.]+)\)", getattr(test, "description", ""))  # "setUpClass (module.Class)"
        return parent and parent.group(1)
    if isinstance(test, IMPORT_ERROR) and getattr(test, "_testMethodName", None):
        return test._testMethodName
    ident = getattr(test, "id", None)
    return ident() if callable(ident) else None


def stand(test):
    return Stand(str(test), test.shortDescription(), dotted_name(test))


def start(folder, pattern, marks, temp):
    global _marks
    _marks = marks
    # Why a folder per worker, its children's too: a test's temp files stay apart from another worker's, and all go
    # with the run's folder at its end (#476). tempfile cached the run's folder when this module loaded.
    own = tempfile.mkdtemp(prefix="worker-", dir=temp)
    os.environ.update(dict.fromkeys(TEMP_VARS, own))
    tempfile.tempdir = own
    # Why: CutoutTest's rembg model took every CPU, as onnxruntime does unless OMP_NUM_THREADS is set, and at 4 threads
    # still about 7 (#449); a test's children inherit this, and a count the caller set stands. An empty one is no count:
    # OpenMP and onnxruntime read it as unset (PR #453 review).
    if not os.environ.get("OMP_NUM_THREADS"):
        os.environ["OMP_NUM_THREADS"] = MODEL_THREADS
    _units.extend(units(unittest.defaultTestLoader.discover(folder, pattern)))


def work(index):
    """Run one unit in this worker and hand back what its result holds, as plain data."""
    # Why a file per started unit: a broken pool fails every unit it holds, queued or running, alike; the parent reads
    # these to tell the units a dead worker was running from those it never started. A file outlives an os._exit.
    open(os.path.join(_marks, str(index)), "w").close()
    result = unittest.TestResult()
    result.startTestRun()
    unit = _units[index]
    (unit if isinstance(unit, unittest.TestSuite) else unittest.TestSuite([unit])).run(result)
    result.stopTestRun()
    return {
        "run": result.testsRun,
        "failures": [(*stand(t), text) for t, text in result.failures],
        "errors": [(*stand(t), text) for t, text in result.errors],
        "skipped": [(*stand(t), text) for t, text in result.skipped],
        "expectedFailures": [(*stand(t), text) for t, text in result.expectedFailures],
        "unexpectedSuccesses": [tuple(stand(t)) for t in result.unexpectedSuccesses],
        # A class or module fixture's error or skip names no test: each slice of the class meets the same one.
        "fixtures": [str(t) for t, _ in result.errors + result.skipped if not isinstance(t, unittest.TestCase)],
    }


def lost(unit, error):
    """What a unit counts when the worker running it, or one beside it, died first: an error for each of its tests."""
    text = "%s: a worker process died before this test reported, so this test or one that ran beside it ended its " \
           "process. Rerun it alone to tell which.\n" % type(error).__name__
    tests = list(cases([unit]))
    return {"run": len(tests), "failures": [], "errors": [(*stand(t), text) for t in tests], "skipped": [],
            "expectedFailures": [], "unexpectedSuccesses": [], "fixtures": []}


def not_run(units, error):
    """What the units left count once the retries are spent: a skip for each test, and one error so the run fails."""
    tests = list(cases(units))
    text = "%s: %d tests not run: %d pools in a row broke before a worker started any of them (a worker died on " \
           "loading the tests, or between two). `python -m unittest discover` runs them in one process.\n" \
           % (type(error).__name__, len(tests), RETRIES)
    return {"run": len(tests), "failures": [], "errors": [(*Stand("%d tests not run" % len(tests), None), text)],
            "skipped": [(*stand(t), "not run") for t in tests], "expectedFailures": [], "unexpectedSuccesses": [],
            "fixtures": []}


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


def release(fd):
    # Why unlock before closing: Windows frees a lock left at close only when it gets round to it.
    if sys.platform == "win32":
        os.lseek(fd, HOLDER, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)


def lock_path():
    return os.path.abspath(os.environ.get("RUN_PY_LOCK") or LOCK)


@contextlib.contextmanager
def environ(values):
    """os.environ with `values` set for the block, then as it was."""
    before = {key: os.environ.get(key) for key in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for key, value in before.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def held(folder):
    """Whether a live run holds this run folder's lock. A folder with no lock file is no live run's: a run makes it
    first thing, and a sweep reads only folders older than a day."""
    try:
        fd = os.open(os.path.join(folder, RUN_LOCK), os.O_RDWR)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    try:
        if not take(fd):
            return True
        release(fd)
        return False
    finally:
        os.close(fd)


def linked(path):
    """Whether path is a symlink or a junction (any reparse point on Windows), as lstat sees it."""
    st = os.lstat(path)
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def remove(path):
    """Remove a folder tree, its read-only files too, leaving what a process still holds open."""
    # Why the retry with the read-only bit cleared: git makes its object files read-only, and on Windows rmtree cannot
    # delete one, so the run folder of a run whose tests made a repository stayed whole (#476).
    # Why only these are retried: rmtree also reports os.open, os.lstat and os.scandir, which take other arguments or
    # remove nothing (PR #479 review).
    def writable(function, name, _):
        try:
            # Why never through a link: chmod follows one on POSIX, so it would change a file outside the tree.
            if linked(name):
                return
            os.chmod(name, stat.S_IRWXU if os.path.isdir(name) else stat.S_IWRITE)  # a folder keeps its r and x
            if function in (os.unlink, os.rmdir, os.remove):
                function(name)
        except OSError:
            pass

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=writable)
    else:
        shutil.rmtree(path, onerror=writable)


def sweep(parent, now):
    """Remove the run folders in `parent` a killed run left: named as a run folder, older than a day, its lock free."""
    for name in os.listdir(parent):
        path = os.path.join(parent, name)
        if not RUN_FOLDER.fullmatch(name):
            continue
        try:
            # Why a link is left: a run makes a folder, and what a link points at is outside the parent (PR #479 review).
            if linked(path) or not os.path.isdir(path) or now - os.lstat(path).st_mtime < STALE:
                continue
        except OSError:
            continue
        if not held(path):
            remove(path)


@contextlib.contextmanager
def git_shell_open():
    """On Windows, one of Git's shells held open for the block, started with the caller's own temp folder."""
    shell = posix_shell() if sys.platform == "win32" else None
    if not shell:
        yield
        return
    # Why: every shell of one Git install takes /tmp from the TEMP of the first of them alive, until the last one ends. A
    # test's own shell being first, its temp folder's removal made each shell started beside it, another worker's hook
    # among them, print "could not find /tmp" on stderr (#519). Why the caller's TEMP and not the run folder: a Git Bash
    # window opened during a run would be left with a /tmp the run then removes.
    # Why it waits for the line: Popen returns before the shell has set /tmp. A killed run closes the pipe, which ends it.
    with subprocess.Popen([shell, "-c", "echo up; read line"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as held_open:
        held_open.stdout.readline()
        yield


@contextlib.contextmanager
def run_temp():
    """A run folder of this run's own under the parent for the block, as the temp folder of this process and every
    process it starts, removed at the block's end whatever the run's result. A killed run leaves its folder, so each
    run first sweeps those."""
    parent = os.path.abspath(os.environ.get("RUN_PY_TEMP") or TEMP_PARENT)
    os.makedirs(parent, exist_ok=True)
    sweep(parent, time.time())
    folder = tempfile.mkdtemp(prefix="run-", dir=parent)
    try:
        # Why a lock of the run folder's own, not the whole-run lock: a -p run takes no whole-run lock, and its folder
        # is as live. An OS lock, so a run that is killed frees it.
        fd = os.open(os.path.join(folder, RUN_LOCK), os.O_RDWR | os.O_CREAT, 0o666)
        try:
            # Why a run stops without its lock: a sweep would take its folder for a killed run's (PR #479 review).
            if not take(fd):
                raise RuntimeError("run.py: another process holds this run folder's lock, %s, so the run stops"
                                   % os.path.join(folder, RUN_LOCK))
            before = tempfile.tempdir
            # Why RUN_PY_LOCK too: on Windows a run nested in this one would find its default lock in its temp folder, a
            # worker's, so it would neither see that its ancestor holds the PC's lock nor wait on another holder of it.
            # Why RUN_PY_RUN_FOLDER: each worker's temp folder is its own, so a file a run's tests share across workers
            # (the capture tests' compiled window, #506) goes in the folder this names.
            values = dict.fromkeys(TEMP_VARS, folder)
            values.update(RUN_PY_TEMP=parent, RUN_PY_LOCK=lock_path(), RUN_PY_RUN_FOLDER=folder)
            try:
                with environ(values):
                    tempfile.tempdir = folder
                    yield folder
            finally:
                tempfile.tempdir = before
                release(fd)
        finally:
            os.close(fd)
    finally:
        remove(folder)


class Lock(NamedTuple):
    """A PC-wide lock as a whole run holds it: its file, the variable naming it for the holder's children, the text
    before the locked byte, the take and release of that byte, and what a waiting run calls its holder."""

    path: str
    held: str
    holder_bytes: int
    take: Callable[[int], bool]  # True once it holds the byte, False while another holds it
    release: Callable[[int], None]
    what: str


def machine_lock():
    """The lead plugin's machine-wide lock as its lock command defines it, or None where that command is absent."""
    script = os.path.abspath(os.environ.get("RUN_PY_MACHINE_LOCK_SCRIPT") or MACHINE_LOCK_SCRIPT)
    if not os.path.isfile(script):
        return None
    spec = importlib.util.spec_from_file_location("lead_machine_lock", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # The lock command's own choice of file: LEAD_MACHINE_LOCK, else its LOCK.
    path = os.path.abspath(os.environ.get("LEAD_MACHINE_LOCK") or module.LOCK)
    return Lock(path, module.HELD, module.HOLDER_BYTES, module.take, module.unlock,
                "the command that holds this PC's machine-wide lock")


@contextlib.contextmanager
def holding(lock, folder, clock):
    """Hold `lock` for the block. A run that has to wait says so on stderr, and for whom, then again each minute with
    the time waited."""
    # Why: a test that runs the runner runs inside a whole run, so it would wait forever on its parent's lock, and a
    # merge or install under the machine lock may run the suite. The holder names its lock in its environment, which
    # its children inherit.
    if os.environ.get(lock.held) == lock.path:
        yield
        return
    # Why 0600: a run may be the first to make the machine-wide lock's file, which the lock command keeps to its user.
    fd = os.open(lock.path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        start = said = None
        while not lock.take(fd):
            now = clock()
            # Why said again each minute, with no give-up: a whole run takes minutes and a queue of them more, so only
            # the agent can tell a hung holder, and the repeated line is what it sees (PR #283 review).
            if said is None or now - said >= WAIT_LINE:
                os.lseek(fd, 0, os.SEEK_SET)
                who = os.read(fd, lock.holder_bytes).decode("utf-8", "replace").strip() or "one that has not said who it is"
                if said is None:
                    start, wait = now, "waiting"
                else:
                    wait = "still waiting, %d min so far," % ((now - start) // 60)
                print("run.py: %s for %s to end: %s (lock: %s)" % (wait, lock.what, who, lock.path),
                      file=sys.stderr, flush=True)
                said = now
            time.sleep(0.5)
        holder = "pid %d, %s, since %s" % (os.getpid(), folder, time.strftime("%H:%M"))
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, holder.encode("utf-8")[:lock.holder_bytes].ljust(lock.holder_bytes))
        before = os.environ.get(lock.held)
        os.environ[lock.held] = lock.path
        try:
            yield
        finally:
            if before is None:
                del os.environ[lock.held]
            else:
                os.environ[lock.held] = before
            lock.release(fd)
    finally:
        os.close(fd)


@contextlib.contextmanager
def whole_run(folder, clock):
    """Hold the lead plugin's machine-wide lock, where it is installed, then this PC's whole-run lock, for the block."""
    # Why the machine lock first: every holder of both takes them in this order, so two runs never wait on each other.
    machine = machine_lock()
    own = Lock(lock_path(), HELD, HOLDER, take, release, "the whole run that holds this PC's lock")
    with holding(machine, folder, clock) if machine else contextlib.nullcontext(), holding(own, folder, clock):
        yield


def main(argv=None, clock=time.monotonic):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("-s", "--start", help="the folder to discover tests in (default: tests)")
    parser.add_argument("-j", "--jobs", type=int, default=max(1, int((os.cpu_count() or 1) * SHARE)),
                        help="worker processes (default: %s of the CPU count, rounded down, at least 1)" % SHARE)
    parser.add_argument("-p", "--pattern", help="the files to run, as discover's -p (default: test*.py, a whole run)")
    parser.add_argument("--list", action="store_true", help="print the test ids and run nothing")
    args = parser.parse_args(argv)
    args.start = args.start or HERE
    # Why the lock comes before discovery: the workers find the tests again once the wait ends, so tests found before
    # a long wait could differ from theirs, and each unit's index would name another unit (PR #283 review).
    whole = args.pattern is None and not args.list
    # Why the shell comes before the run folder: it takes the caller's temp folder, which run_temp changes.
    with whole_run(os.path.abspath(args.start), clock) if whole else contextlib.nullcontext(), \
            contextlib.nullcontext() if args.list else git_shell_open(), run_temp() as temp:
        return suite(args, clock, temp)


def suite(args, clock, temp):
    """Find the tests and run them in the pool, its workers' temp folders in `temp`, or list them; the exit code."""
    folder = os.path.abspath(args.start)
    pattern = args.pattern or "test*.py"
    found = list(units(unittest.defaultTestLoader.discover(folder, pattern)))
    if args.list:
        for test in found:
            for case in cases([test]):
                print(case.id())
        return 0

    def merge(result):
        # Called by TextTestRunner as the "test", so its report (errors, counts line, status) is unittest's own.
        fixtures = set()
        done, shown = 0, clock()

        def add(part, finished=1):
            nonlocal done, shown
            result.testsRun += part["run"]
            for key in ("errors", "skipped"):  # a fixture's is reported once, as discover does
                part[key] = [e for e in part[key] if e[0] not in fixtures]
            fixtures.update(part["fixtures"])
            for key in ("failures", "errors", "skipped", "expectedFailures"):
                getattr(result, key).extend((Stand(*test), text) for *test, text in part[key])
            result.unexpectedSuccesses.extend(Stand(*test) for test in part["unexpectedSuccesses"])
            done += finished
            # Why a flushed progress line: the report comes only at the end, so a run the engine moved to the
            # background showed an empty output file until it ended (#281). stderr, unittest's own stream, so every
            # progress line lands before the report and its counts line stays last.
            now = clock()
            if now - shown >= PROGRESS:
                shown = now
                print("run.py: %d/%d done, %d failed" % (done, len(found), len(result.failures) + len(result.errors)),
                      file=sys.stderr, flush=True)

        pending, fruitless = list(range(len(found))), 0
        while pending:
            jobs = max(1, min(args.jobs, len(pending), WINDOWS_MAX_WORKERS))
            broken = []
            # Why an executor, not multiprocessing.Pool: a Pool replaces a worker that dies (os._exit, a native crash,
            # an OOM kill) but never reports its task, so the run waited forever and printed no counts (#98 item 3).
            with tempfile.TemporaryDirectory(prefix="marks-", dir=temp, ignore_cleanup_errors=True) as marks:
                # Why spawn: a forked worker shares the whole-run lock's flock on POSIX, so a worker that outlived its
                # run would keep the lock (PR #283 review). Windows spawns already.
                with ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("spawn"), initializer=start,
                                         initargs=(folder, pattern, marks, temp)) as pool:
                    futures = {}
                    for at, index in enumerate(pending):
                        # Why caught here too: a worker that dies before the run has handed out every unit (on a
                        # loaded PC, #426) breaks the pool, which then refuses the next unit; those never started.
                        try:
                            futures[pool.submit(work, index)] = index
                        except BrokenProcessPool as e:
                            broken.extend(pending[at:])
                            error = e
                            break
                    for future in as_completed(futures):
                        try:
                            add(future.result())
                        except BrokenProcessPool as e:
                            broken.append(futures[future])
                            error = e
                started = set(os.listdir(marks))
            # Only the units a worker was running when the pool broke are lost; the ones it never started run again
            # in a fresh pool, so one crash costs its own unit and those beside it, not the rest of the suite.
            for index in sorted(broken):
                if str(index) in started:
                    add(lost(found[index], error))
            again = sorted(i for i in broken if str(i) not in started)
            fruitless = fruitless + 1 if len(again) == len(pending) else 0
            pending = again
            if pending and fruitless == RETRIES:
                add(not_run([found[i] for i in pending], error), len(pending))
                break
        for key in ("failures", "errors"):  # workers finish in any order; the report keeps one
            getattr(result, key).sort(key=lambda pair: str(pair[0]))

    result = unittest.TextTestRunner(verbosity=0).run(merge)
    # Why each failed test's name after the counts line: unittest names them only above it, so a run cut to its last
    # lines (`| tail -15`) lost a one-off failure's name twice (#461, wiki SIM 0052). stderr, after the report on it.
    for line in failed_lines(result, os.path.basename(folder)):
        print(line, file=sys.stderr, flush=True)
    if result.testsRun == 0 and not result.skipped:
        return 5  # unittest's exit code for a run that found no tests
    return 0 if result.wasSuccessful() else 1


def failed_lines(result, folder_name):
    """A line for each test that fails the run (a failure, an error, an unexpected success), by the name it reruns by
    from the start folder's parent, `folder_name` then its dotted name, or by unittest's own name for it when it has
    none (the stand-in "N tests not run" among them); one per test, sorted, and none for a green run."""
    kinds = {}
    for kind, tests in (("failed", [t for t, _ in result.failures]), ("error", [t for t, _ in result.errors]),
                        ("unexpected success", result.unexpectedSuccesses)):
        for test in tests:
            kinds.setdefault(test.name if test.dotted is None else "%s.%s" % (folder_name, test.dotted), kind)
    return ["%s: %s" % (kinds[name], name) for name in sorted(kinds)]


if __name__ == "__main__":
    sys.exit(main())
