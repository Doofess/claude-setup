"""The whole Python suite in parallel: the tests `python -m unittest discover -s tests` finds, in slices of each test
class shared out to a pool of worker processes, and unittest's own report and exit code at the end.

    python tests/run.py            the suite, from the repo root
    python tests/run.py -j 8       with 8 workers (default: the CPU count)
    python tests/run.py -s <dir>   another folder's tests
    python tests/run.py --list     the test ids, one per line, without running them
"""
import argparse
import multiprocessing
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
# Why: one class of a few slow tests (the installer's, each a PowerShell run) set the floor of a whole run, so a class
# is shared out in slices of this many tests, each slice with its own class fixture.
SLICE = 4
_units = []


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


def start(folder):
    _units.extend(units(unittest.defaultTestLoader.discover(folder)))


def work(index):
    """Run one unit in this worker and hand back what its result holds, as plain data."""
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
        # A class or module fixture's error names no test: each slice of the class meets the same one.
        "fixtures": [str(t) for t, _ in result.errors if not isinstance(t, unittest.TestCase)],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("-s", "--start", default=HERE, help="the folder to discover tests in (default: tests)")
    parser.add_argument("-j", "--jobs", type=int, default=os.cpu_count() or 1, help="worker processes")
    parser.add_argument("--list", action="store_true", help="print the test ids and run nothing")
    args = parser.parse_args(argv)
    folder = os.path.abspath(args.start)
    found = list(units(unittest.defaultTestLoader.discover(folder)))
    if args.list:
        for test in found:
            for case in cases([test]):
                print(case.id())
        return 0

    def merge(result):
        # Called by TextTestRunner as the "test", so its report (errors, counts line, status) is unittest's own.
        jobs = max(1, min(args.jobs, len(found)))
        fixtures = set()
        with multiprocessing.Pool(jobs, initializer=start, initargs=(folder,)) as pool:
            for part in pool.imap_unordered(work, range(len(found))):
                result.testsRun += part["run"]
                part["errors"] = [e for e in part["errors"] if e[0] not in fixtures]  # reported once, as discover does
                fixtures.update(part["fixtures"])
                for key in ("failures", "errors", "skipped", "expectedFailures"):
                    getattr(result, key).extend((Stand(name, doc), text) for name, doc, text in part[key])
                result.unexpectedSuccesses.extend(Stand(name, doc) for name, doc in part["unexpectedSuccesses"])
        for key in ("failures", "errors"):  # workers finish in any order; the report keeps one
            getattr(result, key).sort(key=lambda pair: str(pair[0]))

    result = unittest.TextTestRunner(verbosity=0).run(merge)
    if result.testsRun == 0 and not result.skipped:
        return 5  # unittest's exit code for a run that found no tests
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
