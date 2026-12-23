"""The suite itself: tests/run.py, the parallel whole-suite runner, at its command line, and the ways a test is run by
hand from the root (a module by its dotted name, a failure by its id). Ticket #91."""
import itertools
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Why: the shared helpers sit beside this file
from support import load, posix_shell

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests")
RUNNER = os.path.join(TESTS, "run.py")
# The checkout's own copy of the lead plugin's lock command, which a test names in place of the installed one.
MACHINE_LOCK = os.path.join(ROOT, "plugins", "lead", "scripts", "machine_lock.py")
# The runner as a module, for its constants: loaded by path, as this file runs both as tests.test_runner and as
# discover's test_runner.
runner = load(RUNNER, "suite_runner")

# A small suite with every outcome the runner has to count: pass, fail, error, skip, expected failure, a class fixture,
# a module that cannot import, a test that prints, and a module that imports a sibling as `test_install` does.
FIXTURE = {
    "helper_mod.py": """
        VALUE = 3
    """,
    "test_alpha.py": """
        import unittest
        from helper_mod import VALUE

        class AlphaTest(unittest.TestCase):
            def test_passes(self):
                self.assertEqual(VALUE, 3)

            def test_prints(self):
                print("noise on stdout")

            @unittest.skip("not today")
            def test_skipped(self):
                pass

            @unittest.expectedFailure
            def test_expected_failure(self):
                self.fail("expected")

        class SecondTest(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                cls.shared = 5

            def test_uses_class_fixture(self):
                self.assertEqual(self.shared, 5)
    """,
    "test_beta.py": """
        import unittest

        class BetaTest(unittest.TestCase):
            def test_fails(self):
                self.assertEqual(1, 2)

            def test_errors(self):
                raise RuntimeError("boom")

            def test_subtests(self):
                for i in range(3):
                    with self.subTest(i=i):
                        self.assertNotEqual(i, 1)
    """,
    "test_broken.py": """
        import no_such_module_anywhere
    """,
    # Classes larger than a worker's share: one whose class fixture fails (one error, as discover reports it) and one
    # whose fixture state every test reads.
    "test_gamma.py": """
        import unittest

        class GammaTest(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                raise OSError("no fixture")

        for i in range(12):
            setattr(GammaTest, "test_%02d" % i, lambda self: None)

        class DeltaTest(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                cls.ready = True

        for i in range(12):
            setattr(DeltaTest, "test_%02d" % i, lambda self: self.assertTrue(self.ready))
    """,
    # A class skipped in its fixture, larger than a slice: discover counts the skip once, for the class.
    "test_skipclass.py": """
        import unittest

        class SkippedClassTest(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                raise unittest.SkipTest("no engine here")

        for i in range(9):
            setattr(SkippedClassTest, "test_%02d" % i, lambda self: None)
    """,
    "test_green.py": """
        import unittest

        class GreenTest(unittest.TestCase):
            def test_one(self):
                pass

            def test_two(self):
                pass
    """,
}


# What the whole fixture fails or errors on, each once and sorted, by the name it reruns by from its folder: a subtest's
# own test, the class of a class fixture's error, the module that cannot import.
FIXTURE_FAILED = ["test_beta.BetaTest.test_errors", "test_beta.BetaTest.test_fails", "test_beta.BetaTest.test_subtests",
                  "test_broken", "test_gamma.GammaTest"]


def write_fixture(folder, names):
    for name in names:
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(FIXTURE[name]).lstrip())


def summary(output):
    """The counts lines unittest ends with: `Ran N tests` and the status (`OK`, `FAILED (...)`)."""
    ran = re.findall(r"^Ran (\d+) tests?\b", output, re.MULTILINE)
    status = re.findall(r"^(OK.*|FAILED.*|NO TESTS RAN.*)$", output, re.MULTILINE)
    return (ran[-1] if ran else None, status[-1] if status else None)


# The runner's command line with its clock injected: each reading is `step` seconds after the last, and each progress
# line it prints is stamped `@<that reading> `, so a test sees the throttle without sleeping.
CLOCKED = textwrap.dedent("""
    import itertools, sys
    sys.path.insert(0, sys.argv[1])
    import run
    ticks, now = itertools.count(0, float(sys.argv[2])), [0.0]

    def clock():
        now[0] = next(ticks)
        return now[0]

    class Stamped:
        def __init__(self, stream):
            self.stream = stream

        def write(self, text):
            return self.stream.write(("@%g " % now[0] if text.startswith("run.py: ") else "") + text)

        def flush(self):
            self.stream.flush()

    sys.stderr = Stamped(sys.stderr)
    sys.exit(run.main(sys.argv[3:], clock=clock))
""")
PROGRESS_LINE = re.compile(r"^(?:@[\d.]+ )?(run\.py: \d+/\d+ done, \d+ failed)$")


def clocked(step):
    return [sys.executable, "-c", CLOCKED, TESTS, str(step)]


# The runner's command line with each task handed to its pool only once the one before it has ended: the order a loaded
# PC can give, where a worker dies before the run has handed out all its tasks (#426).
LATE_SUBMITS = textwrap.dedent("""
    import concurrent.futures, sys
    sys.path.insert(0, sys.argv[1])
    import run

    class LateSubmitPool(run.ProcessPoolExecutor):
        last = None

        def submit(self, *args, **kwargs):
            if self.last is not None:
                concurrent.futures.wait([self.last], timeout=60)
            self.last = super().submit(*args, **kwargs)
            return self.last

    run.ProcessPoolExecutor = LateSubmitPool
    sys.exit(run.main(sys.argv[2:]))
""")


def late_submits():
    return [sys.executable, "-c", LATE_SUBMITS, TESTS]


# The two orders a dying worker meets: the run has handed out every unit first (an idle PC), or not yet (#426).
ORDERS = {"every unit handed out first": [sys.executable, RUNNER], "a unit handed out late": late_submits()}


def report_end(err):
    """A run's non-blank lines and the index of its last status line (`OK`, `FAILED (...)`)."""
    lines = [line for line in err.splitlines() if line.strip()]
    return lines, max(i for i, line in enumerate(lines) if re.match(r"^(OK|FAILED|NO TESTS RAN)", line))


def after_counts(err):
    """The non-blank lines a run prints after its status line."""
    lines, at = report_end(err)
    return lines[at + 1:]


def progress_lines(err):
    """The progress lines in a run's stderr, without the injected clock's stamp."""
    return [m.group(1) for m in map(PROGRESS_LINE.match, err.splitlines()) if m]


def private(folder):
    """An environment whose whole runs take a lock in `folder`, so a test never waits on a real whole run on this PC
    (#282), and the lead plugin's machine-wide lock there too, so it never waits on a real merge or install (#487), and
    whose runs keep their run folders in `folder`'s `runs`, so a test never sweeps the real ones (#476)."""
    return dict(os.environ, RUN_PY_LOCK=os.path.join(folder, "suite.lock"), RUN_PY_TEMP=os.path.join(folder, "runs"),
                LEAD_MACHINE_LOCK=os.path.join(folder, "machine.lock"))


# Why: a run starts a worker per unit up to 3/8 of the CPUs (12 on the dev PC), each a process to start, so a fixture run
# passes this unless the worker count is what its test checks (#507).
FEW = ("-j", "2")


def run(*args, cwd=ROOT, env=None, timeout=300):
    return subprocess.run([sys.executable, *args], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                          timeout=timeout)


# A whole run's test that holds the run, and so its lock, open until the test that started it writes `go` beside it.
HOLD = """
    import os, time, unittest

    HERE = os.path.dirname(os.path.abspath(__file__))

    class HoldTest(unittest.TestCase):
        def test_holds_until_released(self):
            open(os.path.join(HERE, "started"), "w").close()
            for _ in range(1200):
                if os.path.exists(os.path.join(HERE, "go")):
                    return
                time.sleep(0.1)
            self.fail("nothing released this test")
"""


def write(folder, name, source):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
        f.write(textwrap.dedent(source).lstrip())


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="_runner_test_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.env = private(self.folder)

    def hold_the_lock(self, env=None):
        """A whole run started and holding the lock until `go` is written; the holder's process, folder and `go`."""
        folder = os.path.join(self.folder, "holder")
        write(folder, "test_hold.py", HOLD)
        go = os.path.join(folder, "go")
        holder = subprocess.Popen([sys.executable, RUNNER, "-s", folder, "-j", "1"], cwd=ROOT, env=env or self.env,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")

        def release():
            open(go, "w").close()
            try:
                holder.communicate(timeout=120)
            except subprocess.TimeoutExpired:
                holder.terminate()
                holder.wait(timeout=60)  # not communicate: a worker it left behind may hold its pipes

        self.addCleanup(release)
        for _ in range(600):
            if os.path.exists(os.path.join(folder, "started")):
                return holder, folder, go
            if holder.poll() is not None:
                break
            time.sleep(0.1)
        self.fail("the holding run never started its test")

    def test_a_second_whole_run_waits_for_the_first_and_says_who_holds_it(self):
        # #282, wiki SIM 0031: four or five whole runs at once failed timing tests that passed alone.
        holder, held, go = self.hold_the_lock()
        second = os.path.join(self.folder, "second")
        # The second run's test passes only if it runs after the holder was released.
        write(second, "test_after.py", """
            import os, unittest

            class AfterTest(unittest.TestCase):
                def test_runs_after_the_first_run_was_released(self):
                    self.assertTrue(os.path.exists(%r))
        """ % go)
        p = subprocess.Popen([sys.executable, RUNNER, "-s", second, "-j", "1"], cwd=ROOT, env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            said = p.stderr.readline()
            self.assertIsNone(p.poll(), said)
            open(go, "w").close()
            out, err = p.communicate(timeout=120)
        finally:
            if p.poll() is None:
                p.terminate()
        self.assertIn("waiting", said)
        self.assertIn("pid %d" % holder.pid, said)
        self.assertIn(held, said)
        self.assertNotIn("waiting", err, "the wait is said once in its first minute")
        self.assertEqual(p.returncode, 0, said + err)
        self.assertEqual(summary(out + err), ("1", "OK"), said + err)
        self.assertEqual(holder.wait(timeout=120), 0)

    def test_a_long_wait_is_said_again_every_minute_with_the_holder_and_the_time_waited(self):
        # PR #283 review: a hung holder blocks every whole run with no end, so the waiting run keeps saying so, for the
        # agent to see and report. A clock 20 s further on at each reading: a minute passes every third reading.
        holder, held, go = self.hold_the_lock()
        write_fixture(self.folder, ["test_green.py"])
        p = subprocess.Popen([*clocked(20), "-s", self.folder, "-j", "1"], cwd=ROOT, env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        # Why a timer: a run that says its wait only once would leave the reads below waiting for good.
        timer = threading.Timer(30, lambda: open(go, "w").close())
        timer.start()
        try:
            said = [p.stderr.readline() for _ in range(3)]
            open(go, "w").close()
            out, err = p.communicate(timeout=120)
        finally:
            timer.cancel()
            if p.poll() is None:
                p.terminate()
        text = "".join(said)
        self.assertRegex(said[0], r"^@[\d.]+ run\.py: waiting ", text)
        times = [float(said[0].split()[0][1:])]
        for minutes, line in enumerate(said[1:], 1):
            found = re.match(r"^@([\d.]+) run\.py: still waiting, (\d+) min so far, ", line)
            self.assertTrue(found, text)
            times.append(float(found.group(1)))
            self.assertEqual(int(found.group(2)), minutes, text)
            self.assertIn("pid %d" % holder.pid, line)
            self.assertIn(held, line)
        for before, after in itertools.pairwise(times):
            self.assertGreaterEqual(after - before, 60, text)
            self.assertLess(after - before, 80, "a due line was skipped:\n" + text)
        self.assertEqual(summary(out + err), ("2", "OK"), text + err)

    def test_a_whole_run_runs_the_tests_there_are_when_its_wait_ends(self):
        # PR #283 review: the run found its tests before the wait and its workers found them again after it, so a test
        # file added during a wait put each unit's index on another unit's tests.
        _, _, go = self.hold_the_lock()
        second = os.path.join(self.folder, "second")
        write(second, "test_b.py", FIXTURE["test_green.py"])
        p = subprocess.Popen([sys.executable, RUNNER, "-s", second, "-j", "1"], cwd=ROOT, env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            said = p.stderr.readline()
            write(second, "test_a.py", FIXTURE["test_green.py"].replace("GreenTest", "AddedTest"))
            open(go, "w").close()
            out, err = p.communicate(timeout=120)
        finally:
            if p.poll() is None:
                p.terminate()
        self.assertIn("waiting", said)
        self.assertEqual(summary(out + err), ("4", "OK"), said + err)

    def test_a_one_file_run_and_a_listing_take_no_lock(self):
        # #282: a builder's red-green run of one file (-p) goes on beside another agent's whole run.
        holder, _, _ = self.hold_the_lock()
        write_fixture(self.folder, ["test_green.py"])
        for args in (["-p", "test_green.py", *FEW], ["--list"]):
            with self.subTest(args=args):
                try:
                    p = run(RUNNER, "-s", self.folder, *args, env=self.env, timeout=60)
                except subprocess.TimeoutExpired:
                    self.fail("%s waited on the whole run's lock" % args)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertNotIn("waiting", p.stderr)
        self.assertEqual(summary(run(RUNNER, "-s", self.folder, "-p", "test_green.py", *FEW, env=self.env).stderr),
                         ("2", "OK"))
        self.assertIsNone(holder.poll(), "the whole run still holds the lock")

    def test_a_whole_run_that_dies_frees_the_lock(self):
        # #282: the lock is the OS's, not the file's existence, so a crashed or ended run never blocks the next.
        # The holder's own test ends the holder (TerminateProcess on Windows: none of its cleanup runs), then its own
        # worker, so no worker is left behind holding the pipes.
        folder = os.path.join(self.folder, "holder")
        write(folder, "test_ends_its_run.py", """
            import multiprocessing, os, signal, unittest

            class EndsItsRunTest(unittest.TestCase):
                def test_ends_the_run_that_holds_the_lock(self):
                    os.kill(multiprocessing.parent_process().pid, signal.SIGTERM)
                    os._exit(3)
        """)
        holder = run(RUNNER, "-s", folder, "-j", "1", env=self.env, timeout=60)
        self.assertNotEqual(holder.returncode, 0, holder.stderr)
        self.assertIsNone(summary(holder.stderr)[0], "the holder died before its report:\n" + holder.stderr)
        self.assertTrue(os.path.exists(self.env["RUN_PY_LOCK"]), "the file outlives its holder")
        write_fixture(self.folder, ["test_green.py"])
        try:
            p = run(RUNNER, "-s", self.folder, *FEW, env=self.env, timeout=60)
        except subprocess.TimeoutExpired:
            self.fail("the dead run's lock was never freed")
        self.assertEqual(summary(p.stderr), ("2", "OK"), p.stderr)

    def test_a_worker_left_behind_by_a_dead_run_holds_no_lock(self):
        # PR #283 review: a forked worker shares its run's flock on POSIX, so a worker that outlived its run kept the
        # lock. The worker ends its run, then stays until `go` and ends itself, so nothing is left behind. On Windows
        # the pool's workers were always spawned, so there this test passes on the old code too.
        folder = os.path.join(self.folder, "holder")
        go = os.path.join(folder, "go")
        write(folder, "test_outlives_its_run.py", """
            import multiprocessing, os, signal, time, unittest

            class OutlivesItsRunTest(unittest.TestCase):
                def test_outlives_the_run_that_holds_the_lock(self):
                    os.kill(multiprocessing.parent_process().pid, signal.SIGTERM)
                    for _ in range(600):
                        if os.path.exists(%r):
                            break
                        time.sleep(0.1)
                    open(%r, "w").close()
                    os._exit(0)
        """ % (go, os.path.join(folder, "ended")))

        def release():
            open(go, "w").close()
            for _ in range(300):
                if os.path.exists(os.path.join(folder, "ended")):
                    return
                time.sleep(0.1)

        self.addCleanup(release)
        # Why no pipes: the worker left behind holds the run's stdout and stderr until it ends.
        holder = subprocess.Popen([sys.executable, RUNNER, "-s", folder, "-j", "1"], cwd=ROOT, env=self.env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertNotEqual(holder.wait(timeout=60), 0)
        write_fixture(self.folder, ["test_green.py"])
        try:
            p = run(RUNNER, "-s", self.folder, *FEW, env=self.env, timeout=60)
        except subprocess.TimeoutExpired:
            self.fail("the worker its dead run left behind still holds the lock")
        self.assertEqual(summary(p.stderr), ("2", "OK"), p.stderr)

    def test_a_whole_run_nested_in_one_that_holds_the_lock_goes_on(self):
        # #282: this file's tests run the runner inside a whole run, which holds the lock they would wait on.
        inner = os.path.join(self.folder, "inner")
        write(inner, "test_green.py", FIXTURE["test_green.py"])
        outer = os.path.join(self.folder, "outer")
        write(outer, "test_nests.py", """
            import subprocess, sys, unittest

            class NestsTest(unittest.TestCase):
                def test_runs_a_whole_run_inside(self):
                    p = subprocess.run([sys.executable, %r, "-s", %r, "-j", "1"], capture_output=True, text=True,
                                       timeout=30)
                    self.assertEqual(p.returncode, 0, p.stderr)
        """ % (RUNNER, inner))
        try:
            p = run(RUNNER, "-s", outer, *FEW, env=self.env, timeout=120)
        except subprocess.TimeoutExpired:
            self.fail("the nested run waited on its parent's lock")
        self.assertEqual(summary(p.stderr), ("1", "OK"), p.stderr)

    def person(self, home, temp):
        """The environment of a session whose home and temp folders are these two, made in the test's folder, and whose
        runs keep their files in their default places (#518), so no test takes this PC's lock."""
        env = {k: v for k, v in self.env.items() if k not in ("RUN_PY_LOCK", "RUN_PY_LOCK_HELD", "RUN_PY_TEMP")}
        home, temp = os.path.join(self.folder, home), os.path.join(self.folder, temp)
        for folder in (home, temp):
            os.makedirs(folder, exist_ok=True)
        env.update(HOME=home, USERPROFILE=home, TEMP=temp, TMP=temp, TMPDIR=temp)
        return env

    def left_by_a_green_run(self, env, top):
        """What is in the folder top once a whole run with env and its default places has ended green."""
        inner = os.path.join(self.folder, "inner")
        write(inner, "test_green.py", FIXTURE["test_green.py"])
        p = subprocess.run([sys.executable, RUNNER, "-s", inner, *FEW], cwd=ROOT, env=env, capture_output=True,
                           text=True, encoding="utf-8", timeout=120)
        self.assertEqual(summary(p.stderr), ("2", "OK"), p.stderr)
        return sorted(os.path.relpath(os.path.join(at, name), top) for at, dirs, files in os.walk(top)
                      for name in dirs + files)

    @unittest.skipIf(sys.platform == "win32", "on Windows each user has a temp folder of their own")
    def test_a_whole_run_leaves_nothing_in_a_shared_temp_folder_that_a_second_users_run_would_use(self):
        # #518: /tmp is every user's, so a second user's run met the first user's lock file and run folders and failed.
        env = self.person("home", "shared temp")
        self.assertEqual(self.left_by_a_green_run(env, env["TMPDIR"]), ["claude-setup-tests-%d" % os.getuid()])
        locks = [name for name in os.listdir(env["HOME"]) if name.endswith(".lock")]
        self.assertEqual(len(locks), 1, locks)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(env["HOME"], locks[0])).st_mode), 0o600)

    @unittest.skipIf(sys.platform == "win32", "on Windows the whole-run lock's place is the temp folder, one per user")
    def test_two_whole_runs_of_one_user_with_different_temp_folders_wait_for_each_other(self):
        # #518, as #520 for the machine-wide lock: macOS and some shells set TMPDIR, so two sessions' may differ.
        holder, _, go = self.hold_the_lock(self.person("home", "temp one"))
        inner = os.path.join(self.folder, "inner")
        write(inner, "test_green.py", FIXTURE["test_green.py"])
        p = subprocess.Popen([sys.executable, RUNNER, "-s", inner, *FEW], cwd=ROOT, env=self.person("home", "temp two"),
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            said = p.stderr.readline()
            open(go, "w").close()
            _, err = p.communicate(timeout=120)
        finally:
            if p.poll() is None:
                p.terminate()
        self.assertIn("waiting", said)
        self.assertIn("pid %d" % holder.pid, said)
        self.assertEqual(summary(err), ("2", "OK"), said + err)

    @unittest.skipUnless(sys.platform == "win32", "the runner's places on Windows")
    def test_on_windows_the_lock_and_the_run_folders_stay_in_the_temp_folder(self):
        # A checkout with an older copy of the runner and this one meet only while the places never move (#518).
        env = self.person("home", "temp")
        self.assertEqual(self.left_by_a_green_run(env, env["TEMP"]),
                         ["claude", "claude-setup-run-py.lock", os.path.join("claude", "claude-setup-tests")])
        self.assertEqual(os.listdir(env["USERPROFILE"]), [])

    def test_a_whole_run_nested_in_a_one_file_run_waits_on_the_callers_default_lock(self):
        # #476: on Windows the default lock sits in the temp folder, and a worker's temp folder is its own, so a whole run
        # started by a test would have taken a lock of its own and waited on no other whole run.
        env = self.person("home", "caller temp")
        holder, _, go = self.hold_the_lock(env)
        inner = os.path.join(self.folder, "inner")
        write(inner, "test_green.py", FIXTURE["test_green.py"])
        outer = os.path.join(self.folder, "outer")
        write(outer, "test_nests.py", """
            import subprocess, sys, unittest

            class NestsTest(unittest.TestCase):
                def test_a_whole_run_inside_waits(self):
                    p = subprocess.Popen([sys.executable, %r, "-s", %r, "-j", "1"], stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, text=True, encoding="utf-8")
                    said = p.stderr.readline()
                    open(%r, "w").close()
                    out, err = p.communicate(timeout=120)
                    self.assertIn("waiting", said)
                    self.assertIn("pid %d", said)
                    self.assertEqual(p.returncode, 0, said + err)
        """ % (RUNNER, inner, go, holder.pid))
        p = run(RUNNER, "-s", outer, "-p", "test_nests.py", *FEW, env=env, timeout=180)
        self.assertEqual(summary(p.stderr), ("1", "OK"), p.stderr)
        self.assertEqual(holder.wait(timeout=120), 0)

    def hold_the_machine_lock(self, env):
        """The lead plugin's lock command, the checkout's copy, holding its lock (env's LEAD_MACHINE_LOCK) until `go` is
        written beside the command it runs; the command's process and `go`."""
        folder = os.path.join(self.folder, "machine")
        started, go = os.path.join(folder, "started"), os.path.join(folder, "go")
        write(folder, "hold.py", """
            import os, time

            open(%r, "w").close()
            for _ in range(1200):
                if os.path.exists(%r):
                    break
                time.sleep(0.1)
        """ % (started, go))
        holder = subprocess.Popen([sys.executable, "-I", "-S", MACHINE_LOCK, sys.executable, os.path.join(folder, "hold.py")],
                                  env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def release():
            open(go, "w").close()
            holder.wait(timeout=120)

        self.addCleanup(release)
        for _ in range(600):
            if os.path.exists(started):
                return holder, go
            if holder.poll() is not None:
                break
            time.sleep(0.1)
        self.fail("the lock command never started its command")

    def test_a_whole_run_waits_for_the_lead_plugins_machine_lock_and_says_who_holds_it(self):
        # #487 (the owner, 2026-12-21; spec #480 story 34): Doofess/better-tui's `npm test` runs under the lead plugin's
        # machine-wide lock, as a merge to main and an install do, so a whole run here takes it too and the two suites
        # never overlap on one PC. The second run's test passes only if it runs after the holder was released.
        env = dict(self.env, RUN_PY_MACHINE_LOCK_SCRIPT=MACHINE_LOCK)
        holder, go = self.hold_the_machine_lock(env)
        second = os.path.join(self.folder, "second")
        write(second, "test_after.py", """
            import os, unittest

            class AfterTest(unittest.TestCase):
                def test_runs_after_the_machine_lock_was_released(self):
                    self.assertTrue(os.path.exists(%r))
        """ % go)
        p = subprocess.Popen([sys.executable, RUNNER, "-s", second, "-j", "1"], cwd=ROOT, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            said = p.stderr.readline()
            self.assertIsNone(p.poll(), said)
            open(go, "w").close()
            out, err = p.communicate(timeout=120)
        finally:
            if p.poll() is None:
                p.terminate()
        self.assertIn("waiting", said)
        self.assertIn("machine-wide lock", said)
        self.assertIn("pid %d" % holder.pid, said)
        self.assertEqual(summary(out + err), ("1", "OK"), said + err)

    @unittest.skipIf(sys.platform == "win32", "on Windows the machine-wide lock's place is the temp folder")
    def test_a_whole_run_takes_the_users_own_machine_lock_whatever_its_temp_folder(self):
        # #520: with no LEAD_MACHINE_LOCK, a whole run and a merge meet at the one lock in the user's home folder, and
        # the run, which opens the file itself, makes it one no other user can open.
        home = os.path.join(self.folder, "home")
        os.mkdir(home)
        env = {k: v for k, v in self.env.items() if k not in ("LEAD_MACHINE_LOCK", "LEAD_MACHINE_LOCK_HELD")}
        env.update(HOME=home, RUN_PY_MACHINE_LOCK_SCRIPT=MACHINE_LOCK)
        inner = os.path.join(self.folder, "inner")
        write(inner, "test_green.py", FIXTURE["test_green.py"])
        p = subprocess.run([sys.executable, RUNNER, "-s", inner, *FEW], cwd=ROOT, env=env, capture_output=True,
                           text=True, encoding="utf-8", timeout=120, umask=0)
        self.assertEqual(summary(p.stderr), ("2", "OK"), p.stderr)
        locks = [name for name in os.listdir(home) if name.endswith(".lock")]
        self.assertEqual(len(locks), 1, locks)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(home, locks[0])).st_mode), 0o600)
        self.hold_the_machine_lock(env)
        temp = os.path.join(self.folder, "another temp")
        os.mkdir(temp)
        p = subprocess.Popen([sys.executable, RUNNER, "-s", inner, *FEW], cwd=ROOT, env=dict(env, TMPDIR=temp),
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            said = p.stderr.readline()
        finally:
            p.terminate()
            p.communicate(timeout=60)
        self.assertIn("waiting for the command that holds this PC's machine-wide lock", said)

    def test_a_whole_run_under_the_machine_lock_goes_on(self):
        # #487: a gated merge or an install holds the lock and may run the suite inside it, which would otherwise wait
        # forever on its own caller; the lock command names its lock in LEAD_MACHINE_LOCK_HELD for its command.
        env = dict(self.env, RUN_PY_MACHINE_LOCK_SCRIPT=MACHINE_LOCK)
        write_fixture(self.folder, ["test_green.py"])
        try:
            p = run("-I", "-S", MACHINE_LOCK, sys.executable, RUNNER, "-s", self.folder, *FEW, env=env, timeout=120)
        except subprocess.TimeoutExpired:
            self.fail("the run waited on the lock its own caller holds")
        self.assertEqual(summary(p.stderr), ("2", "OK"), p.stderr)

    def test_a_one_file_run_and_a_run_without_the_lead_plugins_copy_go_on_while_the_machine_lock_is_held(self):
        # #487: a -p run takes no whole-run lock, so no machine lock either; and where the lead plugin's copy is absent
        # (a PC with no install), a whole run takes only its own lock, as before.
        holder, go = self.hold_the_machine_lock(self.env)
        write_fixture(self.folder, ["test_green.py"])
        absent = os.path.join(self.folder, "no install", "machine_lock.py")
        for args, script in ((["-p", "test_green.py"], MACHINE_LOCK), ([], absent)):
            with self.subTest(args=args, script=script):
                env = dict(self.env, RUN_PY_MACHINE_LOCK_SCRIPT=script)
                try:
                    p = run(RUNNER, "-s", self.folder, *args, *FEW, env=env, timeout=60)
                except subprocess.TimeoutExpired:
                    self.fail("the run waited on the machine lock")
                self.assertEqual(summary(p.stderr), ("2", "OK"), p.stderr)
                self.assertNotIn("waiting", p.stderr)
        self.assertIsNone(holder.poll(), "the holder let go of the lock early")

    def test_the_default_worker_count_is_three_eighths_of_the_cpus_and_j_overrides_it(self):
        # #345, the owner's Q149: a whole run with one worker per CPU drove this 32-CPU PC to 100%; #449: so did the CPU
        # count less six, as each worker starts children of its own. Each worker loads the tests once, so the fixture
        # module names the processes that load it, the run's own process among them. The fixture has 8 units, the most
        # workers a run of it starts.
        # Why no unit ends before the run has handed out all 8: the pool starts a worker for a unit only while none is
        # idle, so a unit that ended sooner left the pool short of its count (4 of 6 on CI's macOS, #518). A run first
        # waits for its results, with as_completed, when every unit is handed out.
        loads, handed_out = os.path.join(self.folder, "loads"), os.path.join(self.folder, "handed out")
        os.mkdir(loads)
        source = textwrap.dedent("""
            import os, time, unittest

            open(os.path.join(%r, str(os.getpid())), "w").close()


            def hold(test):
                end = time.monotonic() + 60
                while not os.path.exists(%r):
                    test.assertLess(time.monotonic(), end, "the run never said that every unit was handed out")
                    time.sleep(0.01)
        """) % (loads, handed_out)
        source += "".join("\n\nclass Unit%dTest(unittest.TestCase):\n    def test_one(self):\n        hold(self)\n" % i
                          for i in range(8))
        with open(os.path.join(self.folder, "test_loads.py"), "w", encoding="utf-8") as f:
            f.write(source)
        faked = textwrap.dedent("""
            import concurrent.futures, os, sys
            os.cpu_count = lambda: None if sys.argv[2] == "None" else int(sys.argv[2])
            as_completed = concurrent.futures.as_completed
            def handed_out(futures):
                open(%r, "w").close()
                return as_completed(futures)
            concurrent.futures.as_completed = handed_out
            sys.path.insert(0, sys.argv[1])
            import run
            sys.exit(run.main(sys.argv[3:]))
        """) % handed_out
        for cpus, args, workers in (("16", [], 6), ("9", [], 3), ("7", [], 2), ("2", [], 1), ("None", [], 1),
                                    ("32", ["-j", "2"], 2)):
            with self.subTest(cpus=cpus, args=args):
                for name in os.listdir(loads):
                    os.remove(os.path.join(loads, name))
                if os.path.exists(handed_out):
                    os.remove(handed_out)
                p = subprocess.run([sys.executable, "-c", faked, TESTS, cpus, "-s", self.folder, *args], cwd=ROOT,
                                   env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=120)
                self.assertEqual(summary(p.stderr), ("8", "OK"), p.stderr)
                self.assertEqual(len(os.listdir(loads)) - 1, workers, p.stderr)

    def test_workers_and_their_children_get_two_model_threads_unless_the_caller_set_a_count(self):
        # #449: rembg's model in CutoutTest took every CPU, as onnxruntime does unless OMP_NUM_THREADS is set; an empty
        # one counts as unset there (PR #453 review). The fixture test writes what its worker sees and what a child it
        # starts sees, the path cutout.py takes.
        seen = os.path.join(self.folder, "seen.json")
        write(self.folder, "test_threads.py", """
            import json, os, subprocess, sys, unittest

            class ThreadsTest(unittest.TestCase):
                def test_records_the_thread_count(self):
                    child = subprocess.run([sys.executable, "-c", "import os; print(os.environ.get('OMP_NUM_THREADS'))"],
                                           capture_output=True, text=True, timeout=60).stdout.strip()
                    with open(%r, "w") as f:
                        json.dump([os.environ.get("OMP_NUM_THREADS"), child], f)
        """ % seen)
        unset = {k: v for k, v in self.env.items() if k != "OMP_NUM_THREADS"}
        capped = [runner.MODEL_THREADS] * 2
        self.assertEqual(runner.MODEL_THREADS, "2")
        for env, expected in ((unset, capped), (dict(unset, OMP_NUM_THREADS=""), capped),
                              (dict(unset, OMP_NUM_THREADS="5"), ["5", "5"])):
            with self.subTest(caller=env.get("OMP_NUM_THREADS")):
                p = run(RUNNER, "-s", self.folder, "-j", "1", env=env, timeout=120)
                self.assertEqual(summary(p.stderr), ("1", "OK"), p.stderr)
                with open(seen, encoding="utf-8") as f:
                    self.assertEqual(json.load(f), expected)

    def test_each_worker_and_its_children_keep_their_temp_files_in_a_folder_of_their_own_under_the_parent(self):
        # #476: random-named test folders directly under %TEMP% were 70% of Defender's scan time on the dev PC (wiki
        # desktop-health-2026-12), so a run's temp files go under a parent Defender skips, and none in the caller's.
        temp = os.path.join(self.folder, "caller temp")
        os.mkdir(temp)
        records = os.path.join(self.folder, "records")
        os.mkdir(records)
        source = textwrap.dedent("""
            import json, os, subprocess, sys, tempfile, unittest

            def record(name):
                child = subprocess.run([sys.executable, "-c", "import tempfile; print(tempfile.gettempdir())"],
                                       capture_output=True, text=True, timeout=60).stdout.strip()
                made = tempfile.mkdtemp()
                with open(os.path.join(%r, name), "w") as f:
                    json.dump({"pid": os.getpid(), "seen": [tempfile.gettempdir(), os.environ.get("TEMP"),
                               os.environ.get("TMP"), os.environ.get("TMPDIR"), child, os.path.dirname(made)],
                               "run": os.environ.get("RUN_PY_RUN_FOLDER")}, f)
        """ % records)
        source += "".join("\n\nclass Unit%dTest(unittest.TestCase):\n    def test_records(self):\n"
                          "        record(%r)\n" % (i, str(i)) for i in range(4))
        write(self.folder, "test_records.py", source)
        env = dict(self.env, TEMP=temp, TMP=temp, TMPDIR=temp)
        p = run(RUNNER, "-s", self.folder, "-j", "2", env=env, timeout=120)
        self.assertEqual(summary(p.stderr), ("4", "OK"), p.stderr)
        parent = os.path.normcase(os.path.abspath(self.env["RUN_PY_TEMP"]))
        folders = {}
        for name in sorted(os.listdir(records)):
            with open(os.path.join(records, name), encoding="utf-8") as f:
                rec = json.load(f)
            seen = {os.path.normcase(os.path.abspath(path)) for path in rec["seen"]}
            self.assertEqual(len(seen), 1, rec)
            folder = seen.pop()
            self.assertEqual(os.path.commonpath([parent, folder]), parent, rec)
            self.assertNotEqual(os.path.dirname(folder), parent, "a worker's folder sits inside its run's folder")
            # #506: a file a run's tests share (the capture tests' compiled window) goes in the folder this names.
            self.assertEqual(os.path.normcase(os.path.abspath(rec["run"] or "")), os.path.dirname(folder), rec)
            self.assertEqual(folders.setdefault(rec["pid"], folder), folder, "one folder per worker")
        self.assertEqual(len(os.listdir(records)), 4)
        self.assertEqual(len(set(folders.values())), len(folders), "each worker has its own folder")
        self.assertEqual(os.listdir(temp), [], "nothing landed in the caller's temp folder")

    def test_a_run_removes_its_run_folder_when_it_ends_green_or_red(self):
        # #476: %TEMP% had grown to 69 GB of test leftovers. Each test module leaves a file, a folder and a read-only file
        # in its temp folder, as git's objects are, which a plain rmtree leaves on Windows.
        leaves = textwrap.dedent("""
            import os, stat, tempfile

            def setUpModule():
                os.close(tempfile.mkstemp()[0])
                path = os.path.join(tempfile.mkdtemp(), "object")
                open(path, "w").close()
                os.chmod(path, stat.S_IREAD)
        """)
        for name, files, args, ok in (("green", ["test_green.py"], [], True),
                                      ("red", sorted(FIXTURE), [], False),
                                      ("one file", ["test_green.py"], ["-p", "test_green.py"], True)):
            with self.subTest(run=name):
                folder = os.path.join(self.folder, name)
                os.mkdir(folder)
                write_fixture(folder, files)
                for test in files:
                    if test.startswith("test_"):
                        with open(os.path.join(folder, test), "r+", encoding="utf-8") as f:
                            text = f.read()
                            f.seek(0)
                            f.write(leaves + text)
                p = run(RUNNER, "-s", folder, *args, *FEW, env=self.env, timeout=300)
                self.assertEqual(p.returncode == 0, ok, p.stderr)
                self.assertEqual(os.listdir(self.env["RUN_PY_TEMP"]), [], p.stderr)

    def test_a_run_whose_test_leaves_a_folder_with_no_permissions_still_ends_with_its_report(self):
        # PR #479 review: on POSIX rmtree reports a folder it cannot open as os.open's error, and retrying that call with
        # the path alone raised TypeError, which ended the run past its report. On Windows mode 0 is a read-only folder,
        # which the retry removes.
        write(self.folder, "test_locked_out.py", """
            import os, tempfile, unittest

            class LockedOutTest(unittest.TestCase):
                def test_leaves_a_folder_no_one_may_read(self):
                    folder = tempfile.mkdtemp()
                    open(os.path.join(folder, "inside"), "w").close()
                    os.chmod(folder, 0)
        """)
        p = run(RUNNER, "-s", self.folder, *FEW, env=self.env, timeout=120)
        self.assertEqual(summary(p.stderr), ("1", "OK"), p.stderr)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        if sys.platform == "win32":
            self.assertEqual(os.listdir(self.env["RUN_PY_TEMP"]), [], p.stderr)
        else:  # what the folder holds stays until a sweep, which the chmod lets list it
            for at, dirs, _ in os.walk(self.env["RUN_PY_TEMP"]):
                for name in dirs:
                    os.chmod(os.path.join(at, name), stat.S_IRWXU)

    @unittest.skipUnless(sys.platform == "win32" and posix_shell(), "needs Git for Windows' shells")
    def test_a_git_shell_prints_nothing_of_its_own_after_another_tests_temp_folder_is_gone(self):
        # #519: every shell of one Git install takes /tmp from the TEMP of the first of them alive, so one test's shell
        # gave another worker's hook a /tmp already removed, and the hook's stderr held "could not find /tmp" (CI run
        # 51370142637). Why a copy of the install: a Git Bash window open on this PC holds the real one's /tmp in place.
        real = os.path.dirname(os.path.dirname(os.path.dirname(posix_shell())))
        git = os.path.join(self.folder, "Git")
        for source, copy in (("usr/bin/msys-2.0.dll",) * 2, ("usr/bin/dash.exe",) * 2, ("usr/bin/sh.exe",) * 2,
                             ("etc/fstab",) * 2, ("bin/bash.exe",) * 2, ("usr/bin/dash.exe", "cmd/git.exe")):
            os.makedirs(os.path.dirname(os.path.join(git, copy)), exist_ok=True)
            shutil.copy(os.path.join(real, source), os.path.join(git, copy))
        write(self.folder, "test_shells.py", """
            import os, shutil, subprocess, tempfile, unittest

            BIN = %r

            class ShellsTest(unittest.TestCase):
                def test_a_shell_beside_one_whose_temp_folder_is_gone(self):
                    gone = tempfile.mkdtemp()
                    other = subprocess.Popen([os.path.join(BIN, "dash.exe"), "-c", "echo up; read line"], text=True,
                                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                             env=dict(os.environ, TEMP=gone, TMP=gone, TMPDIR=gone))
                    try:
                        self.assertEqual(other.stdout.readline(), "up\\n")
                        shutil.rmtree(gone)
                        p = subprocess.run([os.path.join(BIN, "sh.exe"), "-c", "echo hook >&2"], capture_output=True,
                                           text=True, timeout=60)
                        self.assertEqual((p.returncode, p.stderr), (0, "hook\\n"))
                    finally:
                        other.communicate("\\n", timeout=60)
        """ % os.path.join(git, "usr", "bin"))
        env = dict(self.env, PATH=os.path.join(git, "cmd") + os.pathsep + os.environ["PATH"])
        for args in ([], ["-p", "test_shells.py"]):
            with self.subTest(args=args):
                p = run(RUNNER, "-s", self.folder, *args, *FEW, env=env, timeout=120)
                self.assertEqual(summary(p.stderr), ("1", "OK"), p.stderr)

    def killed_run(self):
        """The run folder a whole run leaves when its own test ends it (TerminateProcess on Windows: none of its cleanup
        runs), as a killed run leaves it."""
        folder = os.path.join(self.folder, "killed")
        write(folder, "test_ends_its_run.py", """
            import multiprocessing, os, signal, unittest

            class EndsItsRunTest(unittest.TestCase):
                def test_ends_the_run(self):
                    os.kill(multiprocessing.parent_process().pid, signal.SIGTERM)
                    os._exit(3)
        """)
        runs = self.env["RUN_PY_TEMP"]
        before = set(os.listdir(runs)) if os.path.isdir(runs) else set()
        p = run(RUNNER, "-s", folder, "-j", "1", env=self.env, timeout=60)
        self.assertIsNone(summary(p.stderr)[0], "the run ended before its report:\n" + p.stderr)
        left = set(os.listdir(runs)) - before
        self.assertEqual(len(left), 1, "a killed run leaves its folder behind")
        return os.path.join(runs, left.pop())

    def test_a_run_first_removes_a_killed_runs_folder_older_than_a_day_and_no_other(self):
        # #476: a killed run cannot remove its own folder, so the next run does, once it is a day old; a live run's
        # stays, a long one's too, as does every folder of another name.
        runs = self.env["RUN_PY_TEMP"]
        old_dead = self.killed_run()
        new_dead = self.killed_run()
        before = set(os.listdir(runs))
        self.hold_the_lock()
        live = os.path.join(runs, (set(os.listdir(runs)) - before).pop())
        foreign = [os.path.join(runs, name) for name in ("kept", "run-short", "tmpabcd1234")]
        for path in foreign:
            os.mkdir(path)
        two_days_ago = time.time() - 2 * 24 * 3600
        for path in [old_dead, live, *foreign]:
            os.utime(path, (two_days_ago, two_days_ago))

        def tree(top):
            return sorted(os.path.relpath(os.path.join(at, name), top) for at, dirs, files in os.walk(top)
                          for name in dirs + files)

        live_files = tree(live)
        self.assertGreater(len(live_files), 1, "the live run's folder holds more than its lock")
        write_fixture(self.folder, ["test_green.py"])
        p = run(RUNNER, "-s", self.folder, "-p", "test_green.py", *FEW, env=self.env, timeout=120)
        self.assertEqual(summary(p.stderr), ("2", "OK"), p.stderr)
        self.assertEqual(sorted(os.listdir(runs)), sorted(os.path.basename(path)
                                                          for path in [new_dead, live, *foreign]))
        self.assertEqual(tree(live), live_files, "the live run's folder kept every file")

    def test_a_run_leaves_a_link_named_as_a_run_folder_and_what_it_points_at(self):
        # PR #479 review: the sweep followed a link named as a run folder, and its read-only retry cleared the read-only
        # bit of the folder it pointed at, outside the parent RUN_PY_TEMP names. A junction on Windows, whose chmod
        # does not follow one (Python 3.13, probed 2026-12-21), so there only POSIX's symlink shows the old harm.
        runs = self.env["RUN_PY_TEMP"]
        os.makedirs(runs)
        outside = os.path.join(self.folder, "outside")
        os.mkdir(outside)
        with open(os.path.join(outside, "kept"), "w") as f:
            f.write("kept")
        two_days_ago = time.time() - 2 * 24 * 3600
        os.utime(outside, (two_days_ago, two_days_ago))
        os.chmod(outside, stat.S_IREAD | stat.S_IEXEC)
        self.addCleanup(os.chmod, outside, stat.S_IRWXU)
        link = os.path.join(runs, "run-linked00")
        if sys.platform == "win32":
            made = subprocess.run(["cmd", "/c", "mklink", "/J", link, outside], capture_output=True, text=True)
            self.assertEqual(made.returncode, 0, made.stdout + made.stderr)
            unlink = os.rmdir
        else:
            os.symlink(outside, link)
            unlink = os.unlink
        # Why the link goes first: the cleanup then never walks into what it points at.
        self.addCleanup(lambda: os.path.lexists(link) and unlink(link))
        write_fixture(self.folder, ["test_green.py"])
        p = run(RUNNER, "-s", self.folder, "-p", "test_green.py", *FEW, env=self.env, timeout=120)
        self.assertEqual(summary(p.stderr), ("2", "OK"), p.stderr)
        self.assertTrue(os.path.lexists(link), "the link stays")
        self.assertEqual(os.listdir(outside), ["kept"])
        self.assertFalse(os.stat(outside).st_mode & stat.S_IWRITE, "the folder it points at is still read-only")

    def test_a_run_that_cannot_lock_its_run_folder_says_so_and_runs_nothing(self):
        # PR #479 review: a run that went on without its folder's lock would look dead to the next run's sweep, which
        # would remove its files under it. Here every lock is refused, as when another process already holds it.
        refused = textwrap.dedent("""
            import sys
            sys.path.insert(0, sys.argv[1])
            import run
            run.take = lambda fd: False
            sys.exit(run.main(sys.argv[2:]))
        """)
        write_fixture(self.folder, ["test_green.py"])
        p = run("-c", refused, TESTS, "-s", self.folder, "-p", "test_green.py", env=self.env, timeout=120)
        self.assertNotEqual(p.returncode, 0, p.stderr)
        self.assertIsNone(summary(p.stderr)[0], p.stderr)
        self.assertIn("run.lock", p.stderr)
        self.assertEqual(os.listdir(self.env["RUN_PY_TEMP"]), [], p.stderr)

    def compare_with_discover(self, names, *args):
        write_fixture(self.folder, names)
        ours = run(RUNNER, "-s", self.folder, *args, *FEW, env=self.env)  # discover takes no -j
        theirs = run("-m", "unittest", "discover", "-s", self.folder, *args)
        self.assertEqual(summary(ours.stdout + ours.stderr), summary(theirs.stderr), ours.stdout + ours.stderr)
        self.assertEqual(ours.returncode, theirs.returncode, ours.stdout + ours.stderr)
        return ours.stdout + ours.stderr

    def test_a_green_suite_has_discovers_counts_and_exit_code(self):
        out = self.compare_with_discover(["test_green.py"])
        self.assertEqual(summary(out), ("2", "OK"))
        self.assertEqual(after_counts(out), [], "a green run ends with its counts line (#461)")

    def test_a_class_skipped_in_its_fixture_is_one_skip_as_discover_counts_it(self):
        # #98 item 13: each slice of the class met the same skip, so it was counted once per slice.
        out = self.compare_with_discover(["test_skipclass.py", "test_green.py"])
        self.assertEqual(summary(out), ("2", "OK (skipped=1)"))

    def test_every_outcome_is_counted_as_discover_counts_it(self):
        out = self.compare_with_discover(sorted(FIXTURE))
        self.assertEqual(summary(out)[1], "FAILED (failures=2, errors=3, skipped=2, expected failures=1)")
        # Each failure is reported with its id and its traceback, as unittest reports it.
        for line in ("FAIL: test_fails (test_beta.BetaTest.test_fails)", "ERROR: test_errors (test_beta.BetaTest.test_errors)",
                     "AssertionError: 1 != 2", "RuntimeError: boom", "No module named 'no_such_module_anywhere'", "(i=1)",
                     "ERROR: setUpClass (test_gamma.GammaTest)", "OSError: no fixture"):
            self.assertIn(line, out)

    def test_a_red_run_names_each_failed_test_by_its_id_after_the_counts(self):
        # #461: a run cut to its last lines (`| tail -15`) lost a one-off failure's name twice, as unittest prints each
        # failure before its counts (wiki SIM 0052). The id reruns from the start folder's parent, as `tests.<id>` does.
        folder = os.path.join(self.folder, "tests")
        os.mkdir(folder)
        write_fixture(folder, sorted(FIXTURE))
        p = run(RUNNER, "-s", folder, *FEW, env=self.env)
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assert_report_last(p.stderr, ["tests." + name for name in FIXTURE_FAILED])

    def test_a_run_red_only_on_an_unexpected_success_names_that_test(self):
        # PR #462 review: an expected failure that passes fails the run, and the run named nothing.
        write(self.folder, "test_lucky.py", """
            import unittest

            class LuckyTest(unittest.TestCase):
                @unittest.expectedFailure
                def test_passes_unexpectedly(self):
                    pass
        """)
        write_fixture(self.folder, ["test_green.py"])
        p = run(RUNNER, "-s", self.folder, *FEW, env=self.env)
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertEqual(summary(p.stderr), ("3", "FAILED (unexpected successes=1)"), p.stderr)
        self.assert_report_last(p.stderr, [os.path.basename(self.folder) + ".test_lucky.LuckyTest.test_passes_unexpectedly"])

    def test_a_failed_record_with_no_rerun_name_is_named_as_unittest_prints_it(self):
        # PR #462 review: the rerun name reads unittest's private classes and a fixture error's text; a record that
        # matches none of them, or whose text does not parse, is still named, by what unittest's report prints for it.
        write(self.folder, "test_odd.py", """
            import sys, unittest, unittest.suite

            class Odd:
                failureException = AssertionError

                def __str__(self):
                    return "an odd record"

                def shortDescription(self):
                    return None

            class OddTest(unittest.TestCase):
                def run(self, result=None):
                    try:
                        raise RuntimeError("odd")
                    except RuntimeError:
                        info = sys.exc_info()
                    result.addError(Odd(), info)
                    result.addError(unittest.suite._ErrorHolder("a fixture with no brackets"), info)

                def test_odd(self):
                    pass
        """)
        write_fixture(self.folder, ["test_green.py"])
        p = run(RUNNER, "-s", self.folder, *FEW, env=self.env)
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assert_report_last(p.stderr, ["a fixture with no brackets", "an odd record"])
        for line in after_counts(p.stderr):
            self.assertNotIn(os.path.basename(self.folder), line, "a record with no rerun name got a dotted one")

    def test_a_file_pattern_runs_only_that_file_through_the_pool(self):
        # #104 item 5: one slow file serially outran the shell's timeout; through the pool it takes a fraction.
        out = self.compare_with_discover(sorted(FIXTURE), "-p", "test_gamma.py")
        self.assertEqual(summary(out), ("12", "FAILED (errors=1)"))
        self.assertNotIn("test_beta", out)

    def test_a_worker_that_dies_still_ends_the_run_with_counts_and_a_failure(self):
        # #98 item 3: a worker gone mid-test (os._exit, a native crash, an OOM kill) left the run waiting forever.
        with open(os.path.join(self.folder, "test_dies.py"), "w", encoding="utf-8") as f:
            f.write("import os, unittest\n\nclass DiesTest(unittest.TestCase):\n"
                    "    def test_worker_dies(self):\n        os._exit(3)\n")
        write_fixture(self.folder, ["test_green.py"])
        try:
            p = subprocess.run([sys.executable, RUNNER, "-s", self.folder, "-j", "2"], cwd=ROOT, env=self.env,
                               capture_output=True, text=True, encoding="utf-8", timeout=60)
        except subprocess.TimeoutExpired:
            self.fail("the run hung on a dead worker")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 1, out)
        self.assertIsNotNone(summary(out)[0], out)
        self.assertTrue(summary(out)[1].startswith("FAILED (errors="), out)
        self.assertIn("test_dies.DiesTest.test_worker_dies", out)

    def run_with_a_dying_worker(self, source, *args, command=(sys.executable, RUNNER)):
        with open(os.path.join(self.folder, "test_dies.py"), "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(source).lstrip())
        with open(os.path.join(self.folder, "test_many.py"), "w", encoding="utf-8") as f:
            f.write("import unittest\n\nclass ManyTest(unittest.TestCase):\n    pass\n\n"
                    "for i in range(12):\n    setattr(ManyTest, 'test_%02d' % i, lambda self: None)\n")
        write_fixture(self.folder, ["test_green.py"])
        try:
            p = subprocess.run([*command, "-s", self.folder, *args], cwd=ROOT, env=self.env, capture_output=True,
                               text=True, encoding="utf-8", timeout=120)
        except subprocess.TimeoutExpired:
            self.fail("the run hung on a dead worker")
        return p, p.stdout + p.stderr

    def test_a_dead_worker_loses_only_the_unit_it_ran_and_the_rest_still_run(self):
        # PR #108 review: the broken pool failed every pending unit, so one crash reported most of the suite as errors.
        # One worker, so no unit runs beside the crash: the units queued behind it, or not yet handed out, never started.
        for order, command in ORDERS.items():
            with self.subTest(order=order):
                p, out = self.run_with_a_dying_worker("""
                    import os, unittest

                    class DiesTest(unittest.TestCase):
                        def test_worker_dies(self):
                            os._exit(3)
                """, "-j", "1", command=command)
                self.assertEqual(p.returncode, 1, out)
                self.assertEqual(summary(out), ("15", "FAILED (errors=1)"), out)
                self.assertIn("ERROR: test_worker_dies (test_dies.DiesTest.test_worker_dies)", out)
                self.assert_report_last(p.stderr, [os.path.basename(self.folder) + ".test_dies.DiesTest.test_worker_dies"])

    def test_workers_that_die_before_any_test_end_the_run_with_the_tests_not_run_and_a_failure(self):
        # A worker that dies on loading the tests starts no unit, so every new pool breaks the same way: the retries
        # stop, and the tests are reported as not run, not each as a failure. #426: under load a worker died before the
        # run had handed its pool every unit, and the pool's refusal of the next one ended the run with no counts.
        for order, command in ORDERS.items():
            with self.subTest(order=order):
                p, out = self.run_with_a_dying_worker("""
                    import multiprocessing, os, unittest

                    if multiprocessing.parent_process() is not None:
                        os._exit(3)

                    class DiesTest(unittest.TestCase):
                        def test_never_runs(self):
                            pass
                """, "-j", "2", command=command)
                self.assertEqual(p.returncode, 1, out)
                self.assertEqual(summary(out), ("15", "FAILED (errors=1, skipped=15)"), out)
                self.assertIn("15 tests not run", out)

    def test_a_progress_line_reaches_stderr_while_a_later_unit_still_runs(self):
        # #281: a run backgrounded at 180 s showed an empty output file until it ended (wiki SIM 0052). One worker: the
        # green class finishes, then the waiting test holds the run open until this test has read the progress line.
        go = os.path.join(self.folder, "go")
        with open(os.path.join(self.folder, "test_wait.py"), "w", encoding="utf-8") as f:
            f.write(textwrap.dedent("""
                import os, time, unittest

                class WaitTest(unittest.TestCase):
                    def test_waits_to_be_released(self):
                        for _ in range(300):
                            if os.path.exists(%r):
                                return
                            time.sleep(0.1)
                        self.fail("the progress line never came, so nothing released this test")
            """ % go).lstrip())
        write_fixture(self.folder, ["test_green.py"])
        # A clock 15 s further on at each reading, so the first unit to finish is due its line.
        p = subprocess.Popen([*clocked(15), "-s", self.folder, "-j", "1"], cwd=ROOT, env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            first = p.stderr.readline()
            with open(go, "w"):
                pass
            out, err = p.communicate(timeout=120)
        finally:
            if p.poll() is None:
                p.terminate()
        self.assertEqual(progress_lines(first), ["run.py: 1/2 done, 0 failed"], first + err)
        self.assertEqual(p.returncode, 0, first + err)
        self.assertEqual(summary(out + err), ("3", "OK"), first + err)

    def assert_report_last(self, err, named=()):
        """Progress lines, then unittest's report and its counts line, then a line naming each of `named`, in order, and
        nothing more (#461)."""
        lines, at = report_end(err)
        progress = [line for line in lines if PROGRESS_LINE.match(line)]
        self.assertEqual(lines[:len(progress)], progress, "a progress line came after the report began:\n" + err)
        self.assertRegex(lines[at - 1], r"^Ran \d+ tests? in ", err)
        self.assertEqual(len(lines[at + 1:]), len(named), err)
        for line, name in zip(lines[at + 1:], named):
            self.assertIn(name, line, err)

    def fixture_failed(self):
        """FIXTURE_FAILED as a run of the whole fixture in this test's folder names them."""
        return ["%s.%s" % (os.path.basename(self.folder), name) for name in FIXTURE_FAILED]

    def test_progress_comes_at_most_every_15_seconds_and_the_counts_line_stays_last(self):
        # A clock 4 s further on at each reading: the fixture's 14 units span about a minute of it.
        write_fixture(self.folder, sorted(FIXTURE))
        p = subprocess.run([*clocked(4), "-s", self.folder, "-j", "1"], cwd=ROOT, env=self.env, capture_output=True,
                           text=True, encoding="utf-8", timeout=300)
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assert_report_last(p.stderr, self.fixture_failed())
        times = [float(t) for t in re.findall(r"^@([\d.]+) run\.py: \d+/14 done, \d+ failed$", p.stderr, re.MULTILINE)]
        self.assertGreaterEqual(len(times), 2, p.stderr)
        self.assertGreaterEqual(times[0], 15, p.stderr)
        for before, after in itertools.pairwise(times):
            self.assertGreaterEqual(after - before, 15, p.stderr)
            self.assertLess(after - before, 30, "a due line was skipped:\n" + p.stderr)

    def test_a_run_under_15_seconds_prints_no_progress_line(self):
        # A clock 1 s further on at each reading: the fixture's 14 units end 14 s in, so no line is due. Not the real
        # clock: under a busy whole run, starting the pool alone can take over 15 s (PR #283 review). 5 failed is
        # discover's count, unchanged.
        write_fixture(self.folder, sorted(FIXTURE))
        p = subprocess.run([*clocked(1), "-s", self.folder, "-j", "1"], cwd=ROOT, env=self.env, capture_output=True,
                           text=True, encoding="utf-8", timeout=300)
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertEqual(progress_lines(p.stderr), [], p.stderr)
        self.assert_report_last(p.stderr, self.fixture_failed())

    def test_units_given_up_on_count_as_done_in_the_progress(self):
        p, out = self.run_with_a_dying_worker("""
            import multiprocessing, os, unittest

            if multiprocessing.parent_process() is not None:
                os._exit(3)

            class DiesTest(unittest.TestCase):
                def test_never_runs(self):
                    pass
        """, "-j", "2", command=clocked(15))
        self.assertEqual(progress_lines(p.stderr)[-1], "run.py: 5/5 done, 1 failed", p.stderr)
        self.assert_report_last(p.stderr, ["5 tests not run"])


class SuiteListingTest(unittest.TestCase):
    """This suite's own listing, `run.py --list`, run once for both tests (#507): one class, so one unit of a run."""

    @classmethod
    def setUpClass(cls):
        cls.listed = run(RUNNER, "--list")

    def test_it_finds_exactly_the_tests_discover_finds_in_this_suite(self):
        listed = self.listed
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(listed.stderr, "", "--list prints the ids and nothing else (#281)")
        ids = []

        def walk(suite):
            for test in suite:
                if isinstance(test, unittest.TestSuite):
                    walk(test)
                else:
                    ids.append(test.id())

        walk(unittest.defaultTestLoader.discover(TESTS))
        self.assertGreater(len(ids), 700)
        self.assertEqual(sorted(listed.stdout.split()), sorted(ids))

    def test_every_id_the_runner_lists_names_the_module_its_test_lives_in(self):
        # A failure the runner prints is rerun by its id with `tests.` in front, from the root (test-runner's rerun).
        # #104 item 4: per_engine() built its classes inside test_install, so 48 ids of another module's tests named that one.
        listed = self.listed
        self.assertEqual(listed.returncode, 0, listed.stderr)
        ids = listed.stdout.split()
        self.assertGreater(len(ids), 700)
        each = textwrap.dedent("""
            import sys, unittest
            for name in sys.stdin.read().split():
                tests = unittest.defaultTestLoader.loadTestsFromName("tests." + name)
                found = [t.id() for t in tests] if isinstance(tests, unittest.TestSuite) else [tests.id()]
                if found != ["tests." + name]:
                    print(name, found)
        """)
        p = subprocess.run([sys.executable, "-c", each], cwd=ROOT, input="\n".join(ids), capture_output=True, text=True,
                           encoding="utf-8", timeout=300)
        self.assertEqual(p.returncode, 0, p.stderr[-3000:])
        self.assertEqual(p.stdout, "", "ids that do not load from the root:\n" + p.stdout[:3000])


class OneFileCommandTest(unittest.TestCase):
    """`python -m unittest tests.<module>` from the root is each builder's red-green command: every module imports so."""

    def test_every_test_module_imports_by_its_dotted_name_from_the_root(self):
        modules = sorted(n[:-3] for n in os.listdir(TESTS) if re.match(r"test.*\.py$", n))
        self.assertIn("test_roster", modules)
        for module in modules:
            with self.subTest(module=module):
                p = run("-c", "import tests.%s" % module)
                self.assertEqual(p.returncode, 0, p.stderr)


class SharedHelpersEncodingTest(unittest.TestCase):
    """The helpers in tests/support.py that write and read a text fixture hold it as UTF-8, whatever the PC's own."""

    def test_a_fixture_file_holds_the_same_bytes_on_every_pc(self):
        # #536: write() named no encoding, so a byte order mark passed on a PC whose code page is UTF-8 and failed on
        # CI's cp1252. Python's warning about a default encoding, made an error, fails here on any PC.
        folder = tempfile.mkdtemp(prefix="shared helpers ")
        self.addCleanup(shutil.rmtree, folder, True)
        p = run("-X", "warn_default_encoding", "-W", "error::EncodingWarning", "-c", textwrap.dedent("""
            import sys
            sys.path.insert(0, sys.argv[1])
            from support import pythons_ran, write
            write(sys.argv[2], "ran", "\\ufeff\\u05d0\\n")
            assert pythons_ran(sys.argv[2]) == ["\\ufeff\\u05d0"]
            """), TESTS, folder)
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(os.path.join(folder, "ran"), "rb") as f:
            self.assertEqual(f.read(), b"\xef\xbb\xbf\xd7\x90\n")


class RerunByIdTest(unittest.TestCase):
    """A failure the runner prints is rerun by its id with `tests.` in front, from the root (test-runner's rerun)."""

    def test_test_runners_rerun_command_reruns_every_printed_failure_in_one_call(self):
        # #104 item 3: test-runner reran "by its id", and the id as printed has no `tests.` prefix, so it never imported.
        with open(os.path.join(ROOT, ".claude", "agents", "test-runner.md"), encoding="utf-8") as f:
            commands = re.findall(r"`(python -m unittest tests\.<id>[^`]*)`", f.read())
        self.assertEqual(len(commands), 1, commands)
        root = tempfile.mkdtemp(prefix="_runner_test_")
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        os.mkdir(os.path.join(root, "tests"))
        write_fixture(os.path.join(root, "tests"), ["test_beta.py", "test_green.py"])
        first = run(RUNNER, "-s", "tests", *FEW, cwd=root, env=private(root))
        failed = sorted(set(re.findall(r"^(?:FAIL|ERROR): \w+ \(([\w.]+)\)", first.stdout + first.stderr, re.MULTILINE)))
        self.assertEqual(len(failed), 3, first.stdout + first.stderr)
        words = commands[0].split()
        at = words.index("tests.<id>")
        words = [sys.executable] + words[1:at] + ["tests." + i for i in failed] + \
            [w for w in words[at:] if w != "tests.<id>"]
        again = subprocess.run(words, cwd=root, capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(summary(again.stdout + again.stderr), ("3", "FAILED (failures=2, errors=1)"),
                         again.stdout + again.stderr)


if __name__ == "__main__":
    unittest.main()
