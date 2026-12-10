"""The whole Python suite in parallel: the tests `python -m unittest discover -s tests` finds, in slices of each test
class shared out to a pool of worker processes, a progress line on stderr at most every 15 s, and unittest's own report
and exit code at the end.

    python tests/run.py            the suite, from the repo root
    python tests/run.py -j 8       with 8 workers (default: the CPU count)
    python tests/run.py -s <dir>   another folder's tests
    python tests/run.py -p test_install.py   one file's tests (a glob, as discover's -p)
    python tests/run.py --list     the test ids, one per line, without running them
"""
import argparse
import os
import sys
import tempfile
import time
import unittest
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool

HERE = os.path.dirname(os.path.abspath(__file__))
# Why: ProcessPoolExecutor refuses more than 61 workers on Windows (a WaitForMultipleObjects limit).
WINDOWS_MAX_WORKERS = 61 if sys.platform == "win32" else 1 << 16
# Why: one class of a few slow tests (the installer's, each a PowerShell run) set the floor of a whole run, so a class
# is shared out in slices of this many tests, each slice with its own class fixture.
SLICE = 4
# Why: a pool that breaks before any worker starts a unit (a worker that dies on loading the tests) makes no progress,
# and a fresh one would break the same way forever, so the run gives up after this many in a row.
RETRIES = 3
# Why a line at most this often: a line per unit put hundreds of lines into an agent's context on a foreground run;
# one every 15 s still shows a backgrounded run's output file moving (#281).
PROGRESS = 15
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


class Stand:
    """A finished test as the parent prints it: unittest's report reads only str() and shortDescription()."""

    def __init__(self, name, doc):
        self.name, self.doc = name, doc

    def __str__(self):
        return self.name

    def shortDescription(self):
        return self.doc


def stand(test):
    return str(test), test.shortDescription()


def start(folder, pattern, marks):
    global _marks
    _marks = marks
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
        "unexpectedSuccesses": [stand(t) for t in result.unexpectedSuccesses],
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
    return {"run": len(tests), "failures": [], "errors": [("tests not run", None, text)],
            "skipped": [(*stand(t), "not run") for t in tests], "expectedFailures": [], "unexpectedSuccesses": [],
            "fixtures": []}


def main(argv=None, clock=time.monotonic):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("-s", "--start", default=HERE, help="the folder to discover tests in (default: tests)")
    parser.add_argument("-j", "--jobs", type=int, default=os.cpu_count() or 1, help="worker processes")
    parser.add_argument("-p", "--pattern", default="test*.py", help="the files to run, as discover's -p (default: test*.py)")
    parser.add_argument("--list", action="store_true", help="print the test ids and run nothing")
    args = parser.parse_args(argv)
    folder = os.path.abspath(args.start)
    found = list(units(unittest.defaultTestLoader.discover(folder, args.pattern)))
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
                getattr(result, key).extend((Stand(name, doc), text) for name, doc, text in part[key])
            result.unexpectedSuccesses.extend(Stand(name, doc) for name, doc in part["unexpectedSuccesses"])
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
            with tempfile.TemporaryDirectory(prefix="run_py_", ignore_cleanup_errors=True) as marks:
                with ProcessPoolExecutor(jobs, initializer=start, initargs=(folder, args.pattern, marks)) as pool:
                    futures = {pool.submit(work, index): index for index in pending}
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
    if result.testsRun == 0 and not result.skipped:
        return 5  # unittest's exit code for a run that found no tests
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
