"""The suite itself: tests/run.py, the parallel whole-suite runner, at its command line, and the two ways a test module
is run by hand (by its dotted name from the root, from a checkout anywhere). Ticket #91."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests")
RUNNER = os.path.join(TESTS, "run.py")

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
    "test_green.py": """
        import unittest

        class GreenTest(unittest.TestCase):
            def test_one(self):
                pass

            def test_two(self):
                pass
    """,
}


def write_fixture(folder, names):
    for name in names:
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(FIXTURE[name]).lstrip())


def summary(output):
    """The counts lines unittest ends with: `Ran N tests` and the status (`OK`, `FAILED (...)`)."""
    ran = re.findall(r"^Ran (\d+) tests?\b", output, re.MULTILINE)
    status = re.findall(r"^(OK.*|FAILED.*|NO TESTS RAN.*)$", output, re.MULTILINE)
    return (ran[-1] if ran else None, status[-1] if status else None)


def run(*args, cwd=ROOT):
    return subprocess.run([sys.executable, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=300)


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="_runner_test_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def compare_with_discover(self, names):
        write_fixture(self.folder, names)
        ours = run(RUNNER, "-s", self.folder)
        theirs = run("-m", "unittest", "discover", "-s", self.folder)
        self.assertEqual(summary(ours.stdout + ours.stderr), summary(theirs.stderr), ours.stdout + ours.stderr)
        self.assertEqual(ours.returncode, theirs.returncode, ours.stdout + ours.stderr)
        return ours.stdout + ours.stderr

    def test_a_green_suite_has_discovers_counts_and_exit_code(self):
        out = self.compare_with_discover(["test_green.py"])
        self.assertEqual(summary(out), ("2", "OK"))

    def test_every_outcome_is_counted_as_discover_counts_it(self):
        out = self.compare_with_discover(sorted(FIXTURE))
        self.assertEqual(summary(out)[1], "FAILED (failures=2, errors=3, skipped=1, expected failures=1)")
        # Each failure is reported with its id and its traceback, as unittest reports it.
        for line in ("FAIL: test_fails (test_beta.BetaTest.test_fails)", "ERROR: test_errors (test_beta.BetaTest.test_errors)",
                     "AssertionError: 1 != 2", "RuntimeError: boom", "No module named 'no_such_module_anywhere'", "(i=1)",
                     "ERROR: setUpClass (test_gamma.GammaTest)", "OSError: no fixture"):
            self.assertIn(line, out)

    def test_it_finds_exactly_the_tests_discover_finds_in_this_suite(self):
        listed = run(RUNNER, "--list")
        self.assertEqual(listed.returncode, 0, listed.stderr)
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


class OneFileCommandTest(unittest.TestCase):
    """`python -m unittest tests.<module>` from the root is each builder's red-green command: every module imports so."""

    def test_every_test_module_imports_by_its_dotted_name_from_the_root(self):
        modules = sorted(n[:-3] for n in os.listdir(TESTS) if re.match(r"test.*\.py$", n))
        self.assertIn("test_clean_slate", modules)
        for module in modules:
            with self.subTest(module=module):
                p = run("-c", "import tests.%s" % module)
                self.assertEqual(p.returncode, 0, p.stderr)


class AnyCheckoutPathTest(unittest.TestCase):
    """The suite passes wherever the checkout lives, a folder whose path has a space included (a Windows profile folder
    often has one). A junction gives this checkout such a path without copying it."""

    def test_the_demo_guard_tests_pass_from_a_path_with_a_space(self):
        folder = tempfile.mkdtemp(prefix="_runner_test_")
        link = os.path.join(folder, "claude setup")
        made = subprocess.run(["cmd", "/c", "mklink", "/J", link, ROOT], capture_output=True, text=True)
        self.assertEqual(made.returncode, 0, made.stdout + made.stderr)
        # Why rmdir first: it removes the junction itself, so the cleanup never walks into this checkout.
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.addCleanup(os.rmdir, link)
        p = run("-m", "unittest", "tests.test_agent_hooks.DemoGuardTest", cwd=link)
        self.assertEqual(p.returncode, 0, p.stderr[-3000:])


if __name__ == "__main__":
    unittest.main()
