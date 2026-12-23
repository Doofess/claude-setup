"""The lead plugin's machine-wide lock, plugins/lead/scripts/machine_lock.py, at its command line: it runs another
command under one lock for the PC, as tests/run.py's whole-run lock is held (#372, spec #361's "Machine-wide lock")."""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "plugins", "lead", "scripts", "machine_lock.py")


def locked(*command):
    """The lock command's command line, as a caller runs it, around `command`."""
    return [sys.executable, "-I", "-S", SCRIPT, *command]


def python(source):
    return [sys.executable, "-I", "-S", "-c", source]


# A command that says it started, then holds the lock until the test writes `go`.
HOLD = """
import os, sys, time
open(%r, "w").close()
for _ in range(1200):
    if os.path.exists(%r):
        sys.exit(0)
    time.sleep(0.1)
sys.exit("nothing released this command")
"""

# A process that waits for `go`, then says so in the second file.
WAIT_FOR_GO = """
import os, sys, time
for _ in range(600):
    if os.path.exists(%r):
        open(%r, "w").close()
        sys.exit(0)
    time.sleep(0.1)
"""
# A command that ends the lock process holding the lock for it, then waits for `go` and says it outlived it.
OUTLIVE = "import os, signal\nos.kill(os.getppid(), signal.SIGTERM)\n" + WAIT_FOR_GO

# A caller that starts the lock command (argv), its stderr in a file, and stays until it is ended, as install.ps1 does.
STARTER = """
import subprocess, time
argv, err = %r, %r
with open(err, "w") as f:
    subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=f)
time.sleep(600)
"""

# The lock command with its clock injected: each reading is argv[2] seconds after the last.
CLOCKED = """
import importlib.util, itertools, sys
spec = importlib.util.spec_from_file_location("machine_lock", sys.argv[1])
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
ticks = itertools.count(0, float(sys.argv[2]))
sys.exit(lock.main(sys.argv[3:], clock=lambda: next(ticks)))
"""


class MachineLockBase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="_machine_lock_test_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        # A lock of this test's own, so a test never waits on a real merge or install on this PC.
        self.env = dict(os.environ, LEAD_MACHINE_LOCK=os.path.join(self.folder, "machine.lock"))
        self.env.pop("LEAD_MACHINE_LOCK_HELD", None)

    def run_locked(self, *command, timeout=60):
        return subprocess.run(locked(*command), env=self.env, capture_output=True, text=True, encoding="utf-8",
                              timeout=timeout)

    def hold(self):
        """A command started under the lock, holding it until `go` is written; its lock process and `go`."""
        started, go = os.path.join(self.folder, "started"), os.path.join(self.folder, "go")
        holder = subprocess.Popen(locked(*python(HOLD % (started, go))), env=self.env, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, encoding="utf-8")

        def release():
            open(go, "w").close()
            try:
                holder.communicate(timeout=60)
            except subprocess.TimeoutExpired:
                holder.kill()
                holder.wait(timeout=60)

        self.addCleanup(release)
        for _ in range(600):
            if os.path.exists(started):
                return holder, go
            if holder.poll() is not None:
                break
            time.sleep(0.1)
        self.fail("the holding command never started")


class MachineLockTest(MachineLockBase):
    def test_a_command_runs_under_the_lock_and_its_exit_code_and_output_pass_through(self):
        p = self.run_locked(*python("import sys; print('ran'); print('said', file=sys.stderr); sys.exit(7)"))
        self.assertEqual(p.returncode, 7, p.stderr)
        self.assertEqual(p.stdout, "ran\n")
        self.assertEqual(p.stderr, "said\n")

    def test_a_second_command_waits_until_the_first_ends_and_says_who_holds_the_lock(self):
        holder, go = self.hold()
        # The second command succeeds only if it runs after the first was released.
        p = subprocess.Popen(locked(*python("import os, sys; sys.exit(0 if os.path.exists(%r) else 9)" % go)),
                             env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            said = p.stderr.readline()
            self.assertIsNone(p.poll(), said)
            open(go, "w").close()
            out, err = p.communicate(timeout=60)
        finally:
            if p.poll() is None:
                p.kill()
        self.assertIn("waiting", said)
        self.assertIn("pid %d" % holder.pid, said)
        self.assertIn(self.env["LEAD_MACHINE_LOCK"], said)
        self.assertEqual(p.returncode, 0, said + err)
        self.assertEqual(holder.wait(timeout=60), 0)

    def test_a_long_wait_is_said_again_every_minute_with_the_holder_and_the_time_waited(self):
        # As tests/run.py's wait (PR #283 review): an install or a merge can hang, and only the agent waiting can tell,
        # from the line it keeps seeing. A clock 20 s further on at each reading: a minute passes every third reading.
        holder, go = self.hold()
        p = subprocess.Popen([*python(CLOCKED), SCRIPT, "20", *python("pass")], env=self.env, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, encoding="utf-8")
        # Why a timer: a wait said only once would leave the reads below waiting for good.
        timer = threading.Timer(30, lambda: open(go, "w").close())
        timer.start()
        try:
            said = [p.stderr.readline() for _ in range(3)]
            open(go, "w").close()
            _, err = p.communicate(timeout=60)
        finally:
            timer.cancel()
            if p.poll() is None:
                p.kill()
        text = "".join(said)
        self.assertRegex(said[0], r"^machine_lock: waiting ", text)
        for minutes, line in enumerate(said[1:], 1):
            self.assertRegex(line, r"^machine_lock: still waiting, %d min so far, " % minutes, text)
            self.assertIn("pid %d" % holder.pid, line)
        self.assertEqual(p.returncode, 0, text + err)

    def test_a_holder_that_dies_frees_the_lock_for_the_next_caller(self):
        # ADR 0005: a lock file a session wrote and deleted stayed behind when the session died. The command ends the
        # lock process that holds the lock for it (TerminateProcess on Windows: none of its cleanup runs), then itself.
        holder = self.run_locked(*python("import os, signal; os.kill(os.getppid(), signal.SIGTERM); os._exit(3)"))
        self.assertNotEqual(holder.returncode, 3, "the lock process outlived its command:\n" + holder.stderr)
        self.assertTrue(os.path.exists(self.env["LEAD_MACHINE_LOCK"]), "the file outlives its holder")
        try:
            p = self.run_locked(*python("print('next')"), timeout=30)
        except subprocess.TimeoutExpired:
            self.fail("the dead holder's lock was never freed")
        self.assertEqual((p.returncode, p.stdout), (0, "next\n"), p.stderr)

    @unittest.skipUnless(sys.platform == "win32", "a Job object is Windows' own")
    def test_a_holder_that_dies_ends_its_command_too(self):
        # PR #386 review: the next caller took the lock while the dead holder's command ran on, unlocked. The command
        # ends the lock process, then waits for `go` and says it outlived it.
        go, outlived = os.path.join(self.folder, "go"), os.path.join(self.folder, "outlived")
        self.addCleanup(lambda: open(go, "w").close())  # a command that outlived it ends at once
        holder = subprocess.Popen(locked(*python(OUTLIVE % (go, outlived))), env=self.env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertNotEqual(holder.wait(timeout=30), 3)
        open(go, "w").close()
        time.sleep(3)
        self.assertFalse(os.path.exists(outlived), "the dead holder's command ran on")

    def test_a_process_a_command_that_ended_left_running_stays(self):
        # Only a crash ends the command's processes: one an ended command left behind (a helper an install started)
        # stays as it would without the lock. It waits for `go`, then says it stayed.
        go, stayed = os.path.join(self.folder, "go"), os.path.join(self.folder, "stayed")
        self.addCleanup(lambda: open(go, "w").close())
        left = python(WAIT_FOR_GO % (go, stayed))
        p = self.run_locked(*python("import subprocess; subprocess.Popen(%r, stdin=subprocess.DEVNULL, "
                                    "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)" % left))
        self.assertEqual(p.returncode, 0, p.stderr)
        time.sleep(1)
        open(go, "w").close()
        for _ in range(50):
            if os.path.exists(stayed):
                return
            time.sleep(0.1)
        self.fail("the lock process ended what its command left running")

    def test_a_waiter_whose_starter_is_gone_gives_up_and_runs_nothing(self):
        # PR #386 review: install.ps1 starts the lock process and waits on it; an install killed meanwhile left it
        # waiting, to take the lock later and run its command with no one watching.
        holder, go = self.hold()
        ran, err = os.path.join(self.folder, "ran"), os.path.join(self.folder, "waiter.err")
        waiter = locked(*python("open(%r, 'w').close()" % ran))
        starter = subprocess.Popen(python(STARTER % (waiter, err)), env=self.env)
        self.addCleanup(lambda: starter.poll() is None and starter.kill())

        def said():
            with open(err, encoding="utf-8", errors="replace") as f:
                return f.read()

        def within(seconds, done):
            for _ in range(seconds * 10):
                if os.path.exists(err) and done():
                    return True
                time.sleep(0.1)
            return False

        self.assertTrue(within(30, lambda: "waiting" in said()), "the waiter never said it waits")
        starter.kill()
        starter.wait(timeout=30)
        self.assertTrue(within(15, lambda: "gone" in said()), "the waiter went on waiting:\n" + said())
        open(go, "w").close()
        self.assertEqual(holder.wait(timeout=60), 0)
        time.sleep(2)
        self.assertFalse(os.path.exists(ran), "the waiter ran its command once the lock was free:\n" + said())

    def test_a_command_run_under_the_lock_that_takes_it_again_goes_on(self):
        # Spec #361: the installer takes the lock itself, so an install a caller already runs under it would otherwise
        # wait forever on its own caller.
        try:
            p = self.run_locked(*locked(*python("import sys; sys.exit(5)")), timeout=30)
        except subprocess.TimeoutExpired:
            self.fail("the nested command waited on the lock its caller holds")
        self.assertEqual(p.returncode, 5, p.stderr)
        self.assertNotIn("waiting", p.stderr)

    def test_with_no_command_it_says_its_usage_and_takes_no_lock(self):
        self.hold()
        try:
            p = self.run_locked(timeout=30)
        except subprocess.TimeoutExpired:
            self.fail("the bare lock command waited on the lock")
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("usage:", p.stderr)
        self.assertIn("<command>", p.stderr)

    def test_a_command_that_cannot_start_exits_127_naming_it_and_frees_the_lock(self):
        p = self.run_locked("no-such-command-for-the-lock", "x")
        self.assertEqual(p.returncode, 127, p.stderr)
        self.assertIn("no-such-command-for-the-lock", p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertEqual(self.run_locked(*python("pass"), timeout=30).returncode, 0)

    @unittest.skipUnless(sys.platform == "win32", "a .cmd file is Windows' own")
    def test_a_command_named_without_its_extension_is_found_on_path_as_a_shell_finds_it(self):
        # A caller types `npx`, as in a shell; Windows' CreateProcess alone finds only an .exe.
        folder = os.path.join(self.folder, "bin")
        os.makedirs(folder)
        with open(os.path.join(folder, "lockprobe.cmd"), "w") as f:
            f.write("@echo off\r\necho probed %1\r\nexit /b 4\r\n")
        self.env["PATH"] = folder + os.pathsep + self.env["PATH"]
        p = self.run_locked("lockprobe", "it")
        self.assertEqual((p.returncode, p.stdout.strip()), (4, "probed it"), p.stderr)


class DefaultPlaceTest(MachineLockBase):
    """Where the lock sits when LEAD_MACHINE_LOCK names no other (#520, spec #512). Every home and temp folder here is
    the test's own, so no test takes this PC's lock."""

    def person(self, home, temp):
        """The environment of a session whose home and temp folders are these two, made in the test's folder."""
        env = {k: v for k, v in self.env.items() if k != "LEAD_MACHINE_LOCK"}
        home, temp = os.path.join(self.folder, home), os.path.join(self.folder, temp)
        for folder in (home, temp):
            os.makedirs(folder, exist_ok=True)
        env.update(HOME=home, USERPROFILE=home, TMPDIR=temp, TEMP=temp, TMP=temp)
        return env

    @unittest.skipIf(sys.platform == "win32", "on Windows the lock's place is the temp folder, one per user there")
    def test_two_sessions_of_one_user_with_different_temp_folders_wait_for_each_other(self):
        self.env = self.person("home", "temp one")
        holder, go = self.hold()
        self.env = self.person("home", "temp two")
        p = subprocess.Popen(locked(*python("import os, sys; sys.exit(0 if os.path.exists(%r) else 9)" % go)),
                             env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            said = p.stderr.readline()
            open(go, "w").close()
            _, err = p.communicate(timeout=60)
        finally:
            if p.poll() is None:
                p.kill()
        self.assertEqual(p.returncode, 0, "the second command ran while the first held the lock:\n" + said + err)
        self.assertIn("pid %d" % holder.pid, said)

    @unittest.skipIf(sys.platform == "win32", "on Windows the lock's place is the temp folder, one per user there")
    def test_two_users_who_share_a_temp_folder_never_wait_for_each_other(self):
        self.env = self.person("one's home", "shared temp")
        self.hold()
        self.env = self.person("another's home", "shared temp")
        try:
            p = self.run_locked(*python("print('ran')"), timeout=30)
        except subprocess.TimeoutExpired:
            self.fail("one user's command waited for another's")
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "ran\n", ""))

    @unittest.skipUnless(sys.platform == "win32", "the lock's place on Windows")
    def test_on_windows_the_lock_stays_in_the_temp_folder(self):
        # A session still running an older copy of the script and a new one meet only while the place never moves.
        self.env = self.person("home", "temp")
        p = self.run_locked(*python("pass"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(os.listdir(self.env["TEMP"]), ["claude-lead-machine.lock"])
        self.assertEqual(os.listdir(self.env["USERPROFILE"]), [])

    @unittest.skipIf(sys.platform == "win32", "file modes are POSIX's own")
    def test_no_other_user_can_open_the_lock_file(self):
        # A flock needs only a file opened for reading, so one that others can read lets them hold this user up.
        self.env = self.person("home", "temp")
        p = subprocess.run(locked(*python("pass")), env=self.env, capture_output=True, text=True, timeout=60, umask=0)
        self.assertEqual(p.returncode, 0, p.stderr)
        files = os.listdir(self.env["HOME"])
        self.assertEqual(len(files), 1, files)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.env["HOME"], files[0])).st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
