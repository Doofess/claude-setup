"""The new installer, `install.py` (#522, spec #512), at its command line: what every run does, whatever it installs,
and the global rules, skills and saved workflows, the parts most classes here run with. The scratch PC is
tests/installer_harness.py's. Another part's tests go in a module of their own."""
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from installer_harness import EVERY_PART, ROOT, WINDOWS, InstallerTest

# How a person runs the install.py at a path, as the installer writes it.
COMMAND = 'python "%s"' if WINDOWS else 'python3 "%s"'


class OwnPartsTest(InstallerTest):
    PARTS = ("rules", "skills", "workflows")


class ScratchPCTest(InstallerTest):
    """The harness itself: what the installer can reach on the scratch PC."""

    REACH = ("import json, os, shutil, sys, tempfile\nprint(json.dumps({'home': os.path.expanduser('~'), "
             "'temp': tempfile.gettempdir(), 'env': dict(os.environ), "
             "'found': [name for name in sys.argv[1:] if shutil.which(name)]}))")

    def test_nothing_real_is_in_reach(self):
        real = ("claude", "gh", "winget", "brew", "apt-get", "sudo", "npm", "powershell", "pwsh", "reg", "setx")
        said = json.loads(self.pc.python("-c", self.REACH, *real, "git").out)
        self.assertEqual(said["found"], ["git"])
        self.assertEqual((said["home"], said["temp"]), (str(self.pc.home), str(self.pc.tmp)))
        self.assertNotIn("LEAD_MACHINE_LOCK_HELD", said["env"])
        real_home = os.path.expanduser("~")
        for name, value in said["env"].items():
            if name.upper() != "PATH" and value.startswith(real_home):  # the scratch PC may be under the real home's temp
                self.assertTrue(value.startswith(str(self.pc.folder)), "%s=%s" % (name, value))

    def test_a_fake_is_found_records_its_call_and_answers(self):
        self.pc.fake("gh", "print('signed in as', args[1])\nsys.exit(4)")
        call = "import shutil, subprocess, sys; sys.exit(subprocess.run([shutil.which('gh'), *sys.argv[1:]]).returncode)"
        ran = self.pc.python("-c", call, "auth", "a b")
        self.assertEqual((ran.code, ran.out.strip()), (4, "signed in as a b"), ran)
        self.assertEqual(self.pc.calls("gh"), [["auth", "a b"]])
        self.assertEqual(self.pc.calls("claude"), [])

    def test_no_git_command_leaves_another_at_work_when_it_returns(self):
        # Git's own record of what it starts, not a look for the leftover, which comes only now and then.
        trace, hub = self.pc.folder / "trace", self.pc.folder / "hub.git"
        self.pc.env["GIT_TRACE2_EVENT"] = str(trace)
        self.pc.git("clone", "-q", "--bare", ".", str(hub))
        self.pc.put("a.md", "a page\n", under=self.pc.clone)
        self.pc.commit()
        self.pc.git("push", "-q", str(hub), "main")  # git at work in the other repository, too
        self.pc.git("fetch", "-q", str(hub), "main")
        self.pc.git("merge", "-q", "--ff-only", "FETCH_HEAD")
        events = [json.loads(line) for line in trace.read_text("utf-8").splitlines()]
        ran = {event["name"] for event in events if event["event"] == "cmd_name"}
        self.assertLessEqual({"clone", "commit", "receive-pack", "fetch", "merge"}, ran)
        self.assertEqual(ran & {"maintenance", "gc"}, set())


class ShareTest(InstallerTest):
    """What each part brings to the scratch PC, on a checkout with the global rules and two parts more, both calling
    `claude`: only files of their own were added to it."""

    PART = """
from ..commands import output
from ..part import Part
from ..report import OK, Row


class Scratch(Part):
    name = "%(part)s"

    def install(self, run):
        output("claude", "%(part)s", "add")

    def rows(self, run):
        return [Row("%(part)s", "an answer", output("claude", "%(part)s", "list").decode().strip(), OK)]


PART = Scratch()
"""
    SHARE = """
import json

CLONE = ("%(part)s/notes.md",)


def prepare(pc):
    pc.choose(%(part)s=True)
    pc.env["%(part)s_folder"] = str(pc.home / "%(part)s")
    pc.answer("claude", ["%(part)s"], "import os\\nprint(args[1], os.path.basename(os.environ['%(part)s_folder']))")
"""

    def setUp(self):
        super().setUp()
        self.checkout = self.pc.folder / "checkout"
        for name in ("installer", "plugins", "global"):
            shutil.copytree(ROOT / name, self.checkout / name, ignore=shutil.ignore_patterns("parts", "__pycache__"))
        # Why one shipped part alone: a new one is EveryPartTest's to run, and must not turn this class red.
        for name in ("install.py", "installer/parts/__init__.py", "installer/parts/rules.py",
                     "tests/installer_parts/rules.py"):
            self.pc.put(name, (ROOT / name).read_text("utf-8"), under=self.checkout)
        for part in ("alpha", "beta"):
            self.pc.put("%s/notes.md" % part, part, under=self.checkout)
            self.pc.put("installer/parts/%s.py" % part, self.PART % {"part": part}, under=self.checkout)
            self.share(part, self.SHARE % {"part": part})

    def share(self, part, text):
        self.pc.put("tests/installer_parts/%s.py" % part, text, under=self.checkout)

    def test_two_parts_that_call_one_command_each_bring_their_own_answer_and_row(self):
        pc = self.make_pc(EVERY_PART, self.checkout)
        ran = pc.install()
        self.assertEqual(ran.code, 0, ran)
        for part in ("alpha", "beta"):
            self.assertIn([part, "add"], pc.calls("claude"))
            self.assertEqual(pc.row(part)["actual"], "list " + part)
            self.assertTrue((pc.clone / part / "notes.md").exists())
        self.assertEqual(pc.row("Global rules file")["status"], "ok")

    def test_a_test_of_one_part_runs_without_the_others(self):
        self.pc.put("installer/parts/beta.py", "raise SystemExit('the other part ran')\n", under=self.checkout)
        self.share("beta", "raise SystemExit('the other part was asked')\n")
        pc = self.make_pc(["alpha"], self.checkout)
        ran = pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual([row["name"] for row in pc.checked()["rows"]], ["Per-PC config", "alpha"])
        self.assertFalse((pc.clone / "beta").exists() or (pc.clone / "global").exists())

    def test_a_call_no_part_answers_fails_and_names_itself(self):
        self.pc.put("installer/parts/alpha.py", self.PART % {"part": "gamma"}, under=self.checkout)
        ran = self.make_pc(["alpha"], self.checkout).install()
        self.assertIn("- gamma: claude gamma add: nothing on the scratch PC answers claude gamma add\n", ran.out, ran)

    def test_a_tests_own_answer_or_fake_wins_over_the_parts(self):
        pc = self.make_pc(["alpha"], self.checkout)
        pc.answer("claude", ["alpha", "list"], "print('mine')")
        self.assertEqual((pc.install().code, pc.row("alpha")["actual"]), (0, "mine"))
        pc.fake("claude", "sys.exit('gone')")
        self.assertIn("- alpha: claude alpha add: gone\n", pc.install().out)

    def test_two_shares_that_disagree_are_named(self):
        for said, line in (("answer claude alpha", "pc.answer('claude', ['alpha'], 'print(1)')"),
                           ("set alpha_folder", "pc.env['alpha_folder'] = 'elsewhere'"),
                           ("choose alpha", "pc.choose(alpha=False)"),
                           ("choose projectsFolder", "pc.choose(projectsFolder='C:/dev')")):
            with self.subTest(said):
                self.share("beta", "def prepare(pc):\n    %s\n" % line)
                with self.assertRaisesRegex(AssertionError, "beta.*" + said):
                    self.make_pc(["alpha", "beta"], self.checkout)

    def test_the_config_holds_what_each_share_chooses(self):
        pc = self.make_pc(["alpha", "beta"], self.checkout)
        self.assertEqual(pc.choices(), {"projectsFolder": str(pc.projects), "alpha": True, "beta": True})
        pc.choose(alpha=False)  # the test's own word wins
        self.assertEqual(pc.choices()["alpha"], False)

    def test_a_share_or_a_choice_that_names_no_part_is_named(self):
        with self.assertRaisesRegex(AssertionError, "gamma"):
            self.make_pc(["gamma"], self.checkout)
        self.share("delta", "")
        with self.assertRaisesRegex(AssertionError, "delta"):
            self.make_pc(["alpha"], self.checkout)

    @unittest.skipIf(WINDOWS, "a link needs a right a person may lack on Windows")
    def test_a_fake_takes_the_place_of_a_link_and_leaves_what_it_led_to(self):
        real = self.pc.put("real", "the PC's own\n", under=self.pc.folder)
        (self.pc.bin / "tool").symlink_to(real)
        self.pc.fake("tool")
        self.assertEqual(real.read_text(), "the PC's own\n")


class EveryPartTest(InstallerTest):
    """All the parts together, whichever there are: what holds for the whole installer. It names none of them, so a new
    part changes nothing here."""

    PARTS = EVERY_PART

    def test_one_install_puts_a_new_pc_right(self):
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        rows = self.pc.checked()["rows"]
        self.assertTrue(rows)
        self.assertEqual([row for row in rows if row["status"] not in ("ok", "kept")], [])

    def test_a_run_with_nothing_to_do_changes_nothing(self):
        self.pc.install()
        before = self.pc.snapshot()
        self.assertEqual(self.pc.install().code, 0)
        self.assertUnchanged(before)

    def test_a_check_writes_nothing_and_takes_no_lock(self):
        for state in ("a new PC", "an installed one"):
            with self.subTest(state):
                before = self.pc.snapshot()
                for args in (("--check",), ("--check", "--json")):
                    self.assertIn("rows" if "--json" in args else "Same experience", self.pc.install(*args).out)
                self.assertUnchanged(before)
                self.assertEqual(self.pc.lock.exists(), state == "an installed one")  # the install's own
            self.pc.install()

    def test_no_program_is_taken_from_the_folder_it_is_started_in(self):
        # Windows looks there before PATH, unless this variable is set, as Claude Code sets it in its own shells.
        self.assertNotIn("NODEFAULTCURRENTDIRECTORYINEXEPATH", map(str.upper, self.pc.env))
        project, started = self.pc.folder / "project", self.pc.folder / "started"
        on_pc = {file.stem for file in self.pc.bin.iterdir()}
        for name in on_pc | {"git", "python", "python3", "winget", "brew", "code", "code-insiders"}:
            if WINDOWS:
                self.pc.put(name + ".cmd", '@echo %s>>"%s"\r\n@exit /b 3\r\n' % (name, started), under=project)
            else:
                self.pc.put(name, '#!/bin/sh\necho %s >>"%s"\nexit 3\n' % (name, started), under=project).chmod(0o755)

        def assertSameRows():
            said = [json.loads(self.pc.install("--check", "--json", at=at).out) for at in (self.pc.folder, project)]
            self.assertEqual(said[1], said[0])

        ran = self.pc.install(at=project)
        self.assertFalse(started.exists(), started.exists() and started.read_text())
        self.assertEqual(ran.code, 0, ran)
        assertSameRows()
        for name in on_pc - {"git", "python3"}:  # a PC that lacks them, where only the project's are left to find
            (self.pc.bin / (name + (".cmd" if WINDOWS else ""))).unlink()
        if WINDOWS:  # elsewhere the hooks' own shell, which the rows ask too, takes an entry like these at its word
            self.pc.env["PATH"] += os.pathsep * 2 + "."
        assertSameRows()
        self.assertFalse(started.exists(), started.exists() and started.read_text())


class ConfigTest(InstallerTest):
    """The per-PC config, ~/.claude/claude-setup.json, with the one choice every PC makes: the projects folder. It runs
    with no part, so that nothing but the config and the state file could be written."""

    OFFERED = "C:\\dev" if WINDOWS else "/home/dev"  # the scratch home is a folder named home

    def test_a_first_run_with_no_terminal_names_the_missing_option_and_writes_nothing(self):
        self.pc.never_chose()
        before = self.pc.snapshot()
        with self.pc.lock_held():  # it stops before it would wait
            ran = self.pc.install()
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        self.assertRegex(ran.err, r"(?m)^  --projects-folder FOLDER  The folder .*%s\)$" % re.escape(self.OFFERED))
        self.assertIn(COMMAND % (self.pc.clone / "install.py"), ran.err)
        self.assertUnchanged(before)

    def test_a_run_that_only_looks_like_a_terminal_names_the_missing_option_too(self):
        # Windows says of NUL, where a program started with no input or output has them, that it is a terminal.
        self.pc.never_chose()
        before = self.pc.snapshot()
        ran = subprocess.run([sys.executable, self.pc.clone / "install.py"], env=self.pc.env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(ran.returncode, 1, ran)
        self.assertRegex(ran.stderr, r"(?m)^  --projects-folder FOLDER ")
        self.assertUnchanged(before)

    @unittest.skipIf(WINDOWS, "Python has no pseudo-terminal on Windows; the typed runs stand in for one there")
    def test_a_person_at_a_real_terminal_is_asked(self):
        import pty

        self.pc.never_chose()
        person, terminal = pty.openpty()
        self.addCleanup(os.close, person)
        run = subprocess.Popen([sys.executable, self.pc.clone / "install.py"], env=self.pc.env, stdin=terminal,
                               stdout=terminal, stderr=terminal)
        self.addCleanup(run.wait)
        self.addCleanup(run.kill)  # runs before the wait: a failure here leaves nothing running
        os.close(terminal)

        def read():
            """What it says next; nothing once it has ended, which Linux reports as an error."""
            try:
                return os.read(person, 1024)
            except OSError:
                return b""

        said = b""
        while b"dev]: " not in said:  # what it offers, ~/dev, is in the scratch home
            more = read()
            self.assertTrue(more, said)
            said += more
        os.write(person, b"\n")
        while more := read():  # to its end: on macOS a program waits while nobody reads what it says
            said += more
        self.assertEqual(run.wait(timeout=60), 0, said)
        self.assertEqual(self.pc.choices(), {"projectsFolder": str(self.pc.home / "dev")})

    def test_a_flag_answers_once_for_every_later_run_until_another_changes_it(self):
        self.pc.never_chose()
        for args, folder in ((["--projects-folder", "~/one"], "one"), ([], "one"),
                             (["--projects-folder", str(self.pc.home / "a" / ".." / "two")], "two"), ([], "two")):
            ran = self.pc.install(*args)
            self.assertEqual(ran.code, 0, ran)
            self.assertEqual(self.pc.choices(), {"projectsFolder": str(self.pc.home / folder)})
        state = json.loads((self.pc.home / ".claude/claude-setup-state.json").read_text("utf-8"))
        self.assertEqual(set(state), {"repo", "files"})  # what the setup wrote, and nothing the person chose

    def test_a_check_before_any_choice_says_the_pc_is_not_set_up_yet(self):
        self.pc.never_chose()
        before = self.pc.snapshot()
        ran = self.pc.install("--check", "--json")
        self.assertEqual(ran.code, 1)
        [row] = json.loads(ran.out)["rows"]
        self.assertEqual(row, {"name": "Per-PC config", "expected": "~/.claude/claude-setup.json", "status": "FAIL",
                               "actual": "this PC is not set up yet",
                               "repair": "run " + COMMAND % (self.pc.clone / "install.py")})
        self.assertUnchanged(before)
        self.pc.install("--projects-folder", str(self.pc.projects))
        self.assertEqual(self.pc.row("Per-PC config")["status"], "ok")

    def test_a_config_that_cannot_be_used_is_refused_by_name_and_fails_its_row(self):
        # The third is what "C:\new", typed into JSON by hand, reads as.
        for text in ("{not json", "[]", '{"projectsFolder": "C:\\new"}', '{"projectsFolder": null}'):
            with self.subTest(text):
                self.pc.put(".claude/claude-setup.json", text)
                before = self.pc.snapshot()
                ran = self.pc.install("--replace-existing")
                self.assertEqual((ran.code, ran.out), (1, ""), ran)
                self.assertIn(str(self.pc.config), ran.err)
                self.assertNotIn("Traceback", ran.err)
                row = self.pc.row("Per-PC config")
                self.assertEqual(row["status"], "FAIL")
                self.assertRegex(row["actual"], "^unreadable: ")
                self.assertIn("claude-setup.json right", row["repair"])
                self.assertUnchanged(before)

    def test_a_projects_folder_that_is_no_full_path_is_not_taken(self):
        before = self.pc.snapshot()
        # The second is what Git Bash makes of an unquoted C:\dev.
        for folder in ("dev", "C:dev", " "):
            ran = self.pc.install("--projects-folder", folder)
            self.assertEqual((ran.code, ran.out), (2, ""), ran)
            self.assertRegex(ran.err, "--projects-folder: .*(is not a full path|it is empty)")
        self.assertUnchanged(before)

    def test_a_check_takes_no_choice(self):
        ran = self.pc.install("--check", "--projects-folder", str(self.pc.projects))
        self.assertEqual((ran.code, ran.out), (2, ""), ran)
        self.assertIn("--projects-folder", ran.err)


class OptionTest(InstallerTest):
    """What a module in installer/parts/ gets by listing options: its questions, flags, off and config keys. Two parts,
    each a file of its own, on a PC that has made neither's choice."""

    ALPHA = """
from ..options import YesNo
from ..part import Part
from ..report import OK, Row


class Alpha(Part):
    name = "Alpha"
    options = (YesNo("haveAlpha", "Have alpha"),)

    def on(self, run):
        return run.choices["haveAlpha"]

    def files(self, run):
        return {run.claude / "alpha.txt": b"version 1"}

    def rows(self, run):
        return [Row("Alpha", "a file", (run.claude / "alpha.txt").read_text(), OK)]


PART = Alpha()
"""
    BETA = """
from pathlib import Path

from ..options import Folder
from ..part import Part
from ..report import OK, Row


class Beta(Part):
    name = "Beta"
    options = (Folder("betaFolder", "The folder beta keeps", optional=True,
                      offer=lambda run: str(Path(run.choices["projectsFolder"]) / "beta")),)

    def on(self, run):
        return run.choices["betaFolder"] is not None

    def files(self, run):
        return {Path(run.choices["betaFolder"], "beta.txt"): b"beta"}

    def rows(self, run):
        return [Row("Beta", "a folder", run.choices["betaFolder"], OK)]


PART = Beta()
"""

    def setUp(self):
        super().setUp()
        self.part("alpha", self.ALPHA)
        self.part("beta", self.BETA)
        self.projects = str(self.pc.projects)
        self.offered = str(self.pc.projects / "beta")

    def part(self, name, code):
        self.pc.put("installer/parts/%s.py" % name, code, under=self.pc.clone)

    def headings(self, ran):
        return [line[4:] for line in ran.out.splitlines() if line.startswith("==> ")]

    def test_with_no_terminal_every_missing_option_is_named_at_once_and_nothing_written(self):
        before = self.pc.snapshot()
        ran = self.pc.install()
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        self.assertEqual([line.split("  ")[1] for line in ran.err.splitlines() if line.startswith("  ")],
                         ["--have-alpha or --no-have-alpha", "--beta-folder FOLDER or --no-beta-folder"])
        self.assertIn("(offer: %s)" % self.offered, ran.err)
        self.assertUnchanged(before)
        row = self.pc.checked()["rows"]
        self.assertEqual([row["name"] for row in row], ["Per-PC config"])  # neither part can say what is wrong yet
        self.assertIn("not chosen yet: --have-alpha or --no-have-alpha, --beta-folder", row[0]["actual"])

    def test_what_a_person_types_is_kept_and_asked_only_once(self):
        self.pc.never_chose()
        ran = self.pc.install(typed=[self.projects, "y", ""])
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual(self.pc.choices(),
                         {"projectsFolder": self.projects, "haveAlpha": True, "betaFolder": self.offered})
        for asked in ("The folder your projects' clones are in [%s" % ("C:\\dev]" if WINDOWS else str(self.pc.home)),
                      "Have alpha [y/N]: ", "The folder beta keeps [%s, or none]: " % self.offered):
            self.assertEqual(ran.out.count(asked), 1, ran.out)
        self.assertEqual((self.pc.projects / "beta/beta.txt").read_text(), "beta")
        ran = self.pc.install(typed=[])
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual(self.headings(ran), ["Alpha", "Beta", "Same experience"])

    def test_the_questions_come_before_the_lock(self):
        with self.pc.lock_held():
            waiting = self.pc.start(typed=["y", "none"])
            self.assertIn("waiting for the command that holds this PC's lock", waiting.stderr.readline())
            self.assertEqual(self.pc.choices(), {"projectsFolder": self.projects})
            self.pc.never_chose()  # under the lock too a missing choice stops the run, and nobody is asked
        out, err = waiting.communicate(timeout=120)
        self.assertEqual(out.count("Have alpha"), 1, out)
        self.assertEqual(waiting.returncode, 1, (out, err))
        self.assertIn("--projects-folder", err)
        self.assertNotIn("haveAlpha", self.pc.choices())
        self.pc.choose(projectsFolder=self.projects)
        ran = self.pc.install(typed=["y", "none"], env={"LEAD_MACHINE_LOCK_HELD": str(self.pc.lock)})
        self.assertEqual((ran.code, ran.out), (1, ""), ran)  # a run someone started under the lock asks nothing either

    def test_enter_never_agrees_and_an_answer_that_is_none_is_asked_again(self):
        ran = self.pc.install(typed=["maybe", "", "beta", "none"])
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual(self.pc.choices(), {"projectsFolder": self.projects, "haveAlpha": False, "betaFolder": None})
        self.assertIn("answer y or n", ran.out)
        self.assertIn('"beta" is not a full path', ran.out)
        self.assertNotRegex(ran.out, "==> (Alpha|Beta)")

    def test_a_person_who_leaves_at_a_question_changes_nothing(self):
        before = self.pc.snapshot()
        ran = self.pc.install(typed=["y"])
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("  --beta-folder FOLDER or --no-beta-folder  ", ran.err)
        self.assertIn(COMMAND % (self.pc.clone / "install.py") + " --have-alpha\n", ran.err)
        self.assertUnchanged(before)

    def test_a_stop_after_the_questions_names_a_command_with_their_answers(self):
        self.pc.put("beta/beta.txt", "mine", under=self.pc.projects)
        ran = self.pc.install(typed=["n", ""])
        self.assertEqual(ran.code, 1, ran)
        # In quotes, as Git Bash takes a bare backslash away.
        shown = '"%s"' % self.offered if WINDOWS else self.offered
        self.assertIn(COMMAND % (self.pc.clone / "install.py") + " --no-have-alpha --beta-folder %s --replace-existing"
                      % shown, ran.err)

    def test_an_option_turned_off_stops_its_part_and_removes_nothing(self):
        self.pc.choose(haveAlpha=True, betaFolder=self.offered)
        self.assertEqual(self.headings(self.pc.install()), ["Alpha", "Beta", "Same experience"])
        ran = self.pc.install("--no-have-alpha", "--no-beta-folder")
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual(self.headings(ran), ["Same experience"])
        self.assertEqual([row["name"] for row in self.pc.checked()["rows"]], ["Per-PC config"])
        alpha = self.pc.home / ".claude/alpha.txt"
        self.assertEqual((alpha.read_text(), (self.pc.projects / "beta/beta.txt").read_text()), ("version 1", "beta"))
        # Turned on again, the part still knows its own file from the person's.
        self.part("alpha", self.ALPHA.replace("version 1", "version 2"))
        ran = self.pc.install("--have-alpha")
        self.assertEqual((ran.code, alpha.read_text()), (0, "version 2"), ran)

    def test_an_option_two_parts_share_is_asked_once(self):
        made = 'YesNo("haveAlpha", "Have alpha")'
        self.pc.put("installer/alpha.py", "from .options import YesNo\n\nHAVE_ALPHA = %s\n" % made, under=self.pc.clone)
        code = self.ALPHA.replace(made, "HAVE_ALPHA").replace("..options import YesNo", "..alpha import HAVE_ALPHA")
        self.part("alpha", code)
        self.part("gamma", code.replace('"Alpha"', '"Gamma"').replace("alpha.txt", "gamma.txt"))
        ran = self.pc.install(typed=["y", "none"])
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual(ran.out.count("Have alpha"), 1, ran.out)
        self.assertLessEqual({"Per-PC config", "Alpha", "Gamma"}, {row["name"] for row in self.pc.checked()["rows"]})

    def test_a_question_this_pc_has_no_use_for_is_not_asked_and_its_flag_still_counts(self):
        self.part("alpha", self.ALPHA.replace('"Have alpha"', '"Have alpha", asked=lambda run: False'))
        ran = self.pc.install("--no-beta-folder")
        self.assertEqual((ran.code, self.headings(ran)), (0, ["Same experience"]), ran)
        self.assertNotIn("haveAlpha", self.pc.choices())
        self.assertEqual(self.headings(self.pc.install("--have-alpha")), ["Alpha", "Same experience"])

    LIST = """
from pathlib import Path

from ..options import Option
from ..part import Part


class Clones(Option):
    def add_flags(self, parser):
        parser.add_argument("--clone", dest=self.key, action="append", type=lambda text: (True, text))
        parser.add_argument("--no-clone", dest=self.key, action="append", type=lambda text: (False, text))

    def merge(self, held, given):
        kept = [one for one in held or [] if one not in [text for _, text in given]]
        return kept + [text for on, text in given if on]

    def stored(self, value):
        return [self.read(one) for one in value]


class Delta(Part):
    name = "Delta"
    options = (Clones("clones"),)

    def on(self, run):
        return bool(run.choices["clones"])


PART = Delta()
"""

    def test_an_option_without_a_question_can_keep_a_list(self):
        self.pc.choose(haveAlpha=False, betaFolder=None)
        self.part("delta", self.LIST)
        for args, held in (((), None), (("--clone", "one", "--clone", "two"), ["one", "two"]),
                           (("--clone", "three"), ["one", "two", "three"]), (("--no-clone", "one"), ["two", "three"])):
            ran = self.pc.install(*args)
            self.assertEqual((ran.code, self.pc.choices().get("clones")), (0, held), ran)
            self.assertEqual("==> Delta" in ran.out, bool(held))

    EARLIER = """
from ..part import Part


class Move(Part):
    name = "Move"

    def earlier(self, run):
        return {"haveAlpha": True, "betaFolder": "no full path", "clones": ["one"]}


PART = Move()
"""

    def test_what_the_pc_chose_before_answers_without_a_terminal_and_is_offered_at_one(self):
        self.part("move", self.EARLIER)
        self.part("delta", self.LIST)
        self.assertEqual(self.pc.row("Per-PC config")["status"], "FAIL")  # nothing is chosen before a run took it over
        ran = self.pc.install()  # what the option would not take is no answer
        self.assertNotIn("alpha", ran.err)
        self.assertIn("--beta-folder", ran.err)
        ran = self.pc.install(typed=["", "none"])
        self.assertEqual(ran.code, 0, ran)
        self.assertIn("Have alpha [Y/n]: ", ran.out)
        chosen = {"projectsFolder": self.projects, "haveAlpha": True, "betaFolder": None, "clones": ["one"]}
        self.assertEqual(self.pc.choices(), chosen)
        self.pc.never_chose()
        ran = self.pc.install("--projects-folder", self.projects, "--no-beta-folder")
        self.assertEqual((ran.code, self.pc.choices()), (0, chosen), ran)
        self.pc.install("--no-have-alpha")  # a choice made here stands over the earlier one
        self.pc.install()
        self.assertIs(self.pc.choices()["haveAlpha"], False)

    NOTES = """
from ..part import Part


class Notes(Part):
    name = "Notes"

    def add_flags(self, parser):
        parser.add_argument("--note")

    def install(self, run):
        if run.args.note:
            run.note(self, plugin=run.args.note, gone=None)
            raise OSError("cut off after %s" % run.noted(self))


PART = Notes()
"""

    def test_a_part_records_what_it_is_about_to_do_beside_the_other_parts_records(self):
        self.pc.choose(haveAlpha=True, betaFolder=None)
        self.pc.put(".claude/claude-setup-state.json", json.dumps({"parts": {"other": {"a": 1}, "notes": {"gone": 1}}}))
        self.part("notes", self.NOTES)
        ran = self.pc.install("--note", "x")
        self.assertIn("  - Notes: cut off after {'plugin': 'x'}\n", ran.out, ran)
        self.assertEqual(self.pc.install().code, 0)
        state = json.loads((self.pc.home / ".claude/claude-setup-state.json").read_text("utf-8"))
        self.assertEqual(state["parts"], {"other": {"a": 1}, "notes": {"plugin": "x"}})


class InstallTest(OwnPartsTest):
    def test_a_new_pc_gets_the_global_rules(self):
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual((self.pc.home / ".claude/CLAUDE.md").read_bytes(),
                         (self.pc.clone / "global/CLAUDE.md").read_bytes())
        self.assertIn("Global rules file", ran.out)

    def test_a_new_pc_gets_each_saved_workflow(self):
        self.assertEqual(self.pc.install().code, 0)
        here = self.pc.clone / "workflows"
        self.assertIn("setup-review.js", os.listdir(here))
        for name in os.listdir(here):
            self.assertEqual((self.pc.home / ".claude/workflows" / name).read_bytes(), (here / name).read_bytes(), name)

    def test_a_new_pc_gets_each_skill_and_the_lead_plugins_pre_merge_review(self):
        self.pc.put("skills/no-skill/notes.md", "a folder with no SKILL.md is no skill", under=self.pc.clone)
        self.pc.put("skills/deep/SKILL.md", "deep", under=self.pc.clone)
        self.pc.put("skills/deep/a/b.md", "a file in a folder of its own", under=self.pc.clone)
        self.pc.commit()
        self.assertEqual(self.pc.install().code, 0)
        skills = self.pc.home / ".claude/skills"
        self.assertEqual(sorted(os.listdir(skills)), ["advisor-switch", "chief-of-staff", "deep", "pre-merge-review"])
        for at, name in ((skills / "deep/a/b.md", "skills/deep/a/b.md"),
                         (skills / "advisor-switch/advisor.py", "skills/advisor-switch/advisor.py"),
                         (skills / "pre-merge-review/gate.py", "plugins/lead/skills/pre-merge-review/gate.py")):
            self.assertEqual(at.read_bytes(), (self.pc.clone / name).read_bytes(), name)


class CheckTest(OwnPartsTest):
    """--check: the Same experience table alone, and nothing written."""

    ROWS = {"Global rules file", "Global skills", "Pre-merge gate", "Saved workflows"}

    def statuses(self):
        return {row["name"]: row["status"] for row in self.pc.checked()["rows"] if row["name"] in self.ROWS}

    def test_json_is_the_table_and_the_failures_alone(self):
        ran = self.pc.install("--check", "--json")
        self.assertEqual(ran.code, 1)
        said = json.loads(ran.out)
        self.assertEqual(set(said), {"rows", "failures"})
        rules = next(row for row in said["rows"] if row["name"] == "Global rules file")
        self.assertEqual(rules.pop("repair"), "run " + COMMAND % (self.pc.clone / "install.py"))
        self.assertEqual(rules, {"name": "Global rules file", "expected": "same as global/CLAUDE.md",
                                 "actual": "missing", "status": "FAIL"})
        self.assertIn("same experience: Global rules file: expected same as global/CLAUDE.md, got missing",
                      said["failures"])

    def test_the_table_names_each_failing_rows_repair(self):
        ran = self.pc.install("--check")
        self.assertEqual(ran.code, 1)
        self.assertRegex(ran.out, r"Global rules file +same as global/CLAUDE.md +missing +FAIL")
        self.assertIn("run " + COMMAND % (self.pc.clone / "install.py"), ran.out)

    def test_a_repair_names_the_running_python_where_the_plain_name_is_another(self):
        # An old Python first on PATH, say, which the person got past by the full path of a good one.
        self.pc.fake("python" if WINDOWS else "python3", "sys.exit('too old')")
        row = next(row for row in self.pc.checked()["rows"] if row["name"] == "Global rules file")
        running, install = row["repair"].removeprefix("run ").rsplit(' "', 1)
        self.assertEqual(install, '%s"' % (self.pc.clone / "install.py"))
        self.assertTrue(os.path.samefile(running.strip('"'), sys.executable), running)
        # Without quotes where it can be: PowerShell runs no command that starts with one.
        self.assertEqual(running.startswith('"'), " " in running)

    def test_each_row_is_ok_after_an_install_and_fails_on_its_own_fault(self):
        self.assertEqual(set(self.statuses().values()), {"FAIL"})
        self.pc.install()
        self.assertEqual(self.statuses(), dict.fromkeys(self.ROWS, "ok"))
        self.assertEqual(self.pc.install("--check").code, 0)
        for file, rows in (("CLAUDE.md", {"Global rules file"}), ("workflows/setup-review.js", {"Saved workflows"}),
                           ("skills/advisor-switch/advisor.py", {"Global skills"}),
                           ("skills/pre-merge-review/gate.py", {"Global skills", "Pre-merge gate"})):
            with self.subTest(file):
                at = self.pc.home / ".claude" / file
                held = at.read_bytes()
                at.unlink()
                self.assertEqual({name for name, status in self.statuses().items() if status == "FAIL"}, rows)
                self.assertEqual(self.pc.install("--check").code, 1)
                at.write_bytes(held)

    def test_a_skill_row_names_the_files_that_differ(self):
        self.pc.install()
        self.pc.put(".claude/skills/advisor-switch/advisor.py", "old")
        self.assertEqual(self.pc.row("Global skills")["actual"], "advisor-switch differs (advisor.py)")

    def test_no_row_is_ok_when_the_commits_files_cannot_be_read(self):
        self.pc.install()
        ran = self.pc.install("--check", "--json", env={"PATH": str(self.pc.tmp)})
        self.assertEqual(ran.code, 1)
        rows = {row["name"]: row for row in json.loads(ran.out)["rows"]}
        for name in ("Global rules", "Global skills", "Saved workflows"):
            self.assertEqual((rows[name]["status"], rows[name]["actual"]),
                             ("FAIL", "unreadable: git not found on PATH"))
        self.assertEqual([name for name, row in rows.items() if row["status"] == "ok"], ["Per-PC config"])

    def test_a_folder_with_letters_outside_ascii_reads_right(self):
        # Piped, Python writes Windows' own code page, which has no such letter and cannot be read as UTF-8 either.
        clone = self.pc.folder / "h\u00f6me \u05e8" / "claude-setup"
        shutil.copytree(self.pc.clone, clone)
        for args in (("--check",), ("--check", "--json")):
            self.assertIn("h\u00f6me \u05e8", self.pc.install(*args, clone=clone).out)

    def test_json_wants_check(self):
        before = self.pc.snapshot()
        ran = self.pc.install("--json")
        self.assertEqual(ran.code, 2)
        self.assertIn("--check", ran.err)
        self.assertUnchanged(before)


class StartTest(OwnPartsTest):
    """What install.py wants before it starts."""

    def refused(self, *args, clone=None, env=None):
        """The one line a refused run says, having written nothing."""
        before = self.pc.snapshot()
        ran = self.pc.install(*args, clone=clone, env=env)
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        self.assertEqual(len(ran.err.splitlines()), 1, ran.err)
        self.assertUnchanged(before)
        self.assertFalse(self.pc.lock.exists())
        return ran.err

    def test_an_old_python_gets_one_clear_line(self):
        # Why the module folder goes: on the real old Python, reading a line of it would be the traceback.
        shutil.rmtree(self.pc.clone / "installer")
        self.pc.patch("import sys\nsys.version_info = (3, 10, 12, 'final', 0)")
        for args in ((), ("--check", "--json")):
            said = self.refused(*args)
            self.assertIn("Python 3.11 or later", said)
            self.assertIn("3.10", said)

    def test_install_py_parses_on_an_old_python(self):
        # The whole file is read before its version check runs, so newer syntax anywhere in it would be the traceback.
        source = (self.pc.clone / "install.py").read_bytes().decode("ascii")
        for node in ast.walk(ast.parse(source, feature_version=(3, 4))):
            self.assertNotIsInstance(node, ast.JoinedStr)  # an f-string (3.6), which feature_version lets by

    def test_root_is_refused(self):
        self.pc.patch("import os\nos.geteuid = lambda: 0")
        for args in ((), ("--check", "--json")):
            said = self.refused(*args)
            self.assertIn("root", said)
            self.assertIn("sudo", said)

    def worktree(self):
        """A worktree on a branch of its own, whose rules differ from main's."""
        tree = self.pc.folder / "tree"
        self.pc.git("worktree", "add", "-q", "-b", "work", tree)
        self.pc.put("global/CLAUDE.md", "the branch's rules\n", under=tree)
        self.pc.commit(at=tree)
        return tree

    def test_a_worktree_is_refused_naming_the_main_checkouts_command(self):
        tree = self.worktree()
        said = self.refused(clone=tree)
        self.assertIn("worktree", said)
        self.assertIn("work", said)
        self.assertIn(COMMAND % (self.pc.clone / "install.py"), said)
        self.assertIn("--any-checkout", said)

    def test_a_checkout_off_main_is_refused_naming_the_switch_and_the_command(self):
        for how, args in (("branch other", ("switch", "-q", "-c", "other")),
                          ("detached", ("switch", "-q", "--detach", "main"))):
            with self.subTest(how):
                self.pc.git(*args)
                said = self.refused()
                self.assertIn(how, said)
                self.assertIn("git switch main", said)
                self.assertIn(COMMAND % (self.pc.clone / "install.py"), said)

    def test_a_copy_that_is_no_clone_is_refused(self):
        bare = self.pc.folder / "copy"
        shutil.copytree(self.pc.clone, bare, ignore=shutil.ignore_patterns(".git"))
        # In someone else's clone too, whose commit holds none of these files.
        inside = self.pc.clone / "inside"
        shutil.copytree(bare, inside)
        for clone in (bare, inside):
            for args in ((), ("--any-checkout",)):
                self.assertIn("no git clone", self.refused(*args, clone=clone))

    def test_no_git_is_refused(self):
        # It may be there, and only this terminal older than it.
        self.assertIn("git not found on PATH: install git, or open a new terminal if it is installed, then run this again",
                      self.refused(env={"PATH": str(self.pc.tmp)}))

    def test_any_checkout_installs_the_checked_out_commits_files(self):
        tree = self.worktree()
        self.pc.put("global/CLAUDE.md", "an edit nobody committed\n", under=tree)
        self.pc.put("workflows/not-added.js", "nobody committed this either\n", under=tree)
        ran = self.pc.install("--any-checkout", clone=tree)
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual((self.pc.home / ".claude/CLAUDE.md").read_text(), "the branch's rules\n")
        self.assertFalse((self.pc.home / ".claude/workflows/not-added.js").exists())

    def test_a_command_it_names_runs_from_the_checkout_it_was_named_in(self):
        # Off main the installer refuses without the option, so a command without it would be no repair there (#543).
        tree = self.worktree()
        plain = COMMAND % (tree / "install.py")
        in_the_way = self.pc.put(".claude/CLAUDE.md", "mine\n")
        said = self.pc.install("--any-checkout", clone=tree).err
        self.assertTrue(said.endswith("run %s --any-checkout --replace-existing\n" % plain), said)
        in_the_way.unlink()
        in_the_way.mkdir()
        repair = re.search(r"(?m)^To repair Global rules file: run (.*)$", self.pc.install("--any-checkout", clone=tree).out)
        self.assertEqual(repair[1], plain + " --any-checkout")
        in_the_way.rmdir()
        done = subprocess.run(repair[1], shell=True, env=self.pc.env, cwd=self.pc.folder, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 0, done)
        self.assertEqual(in_the_way.read_text(), "the branch's rules\n")

    def test_a_check_names_the_option_where_it_was_given_it_alone(self):
        tree = self.worktree()
        for given in ([], ["--any-checkout"]):
            ran = self.pc.install("--check", "--json", *given, clone=tree)
            self.assertEqual({row["repair"] for row in json.loads(ran.out)["rows"] if row["status"] == "FAIL"},
                             {" ".join(["run", COMMAND % (tree / "install.py"), *given])})

    def test_a_check_runs_from_any_checkout(self):
        ran = self.pc.install("--check", clone=self.worktree())
        self.assertIn("Global rules file", ran.out, ran)



class ReplaceTest(OwnPartsTest):
    """Files already on the PC: whose they are, and what a run does with them."""

    THEIRS = (".claude/CLAUDE.md", ".claude/skills/advisor-switch/SKILL.md", ".claude/workflows/setup-review.js")

    def state(self):
        return json.loads((self.pc.home / ".claude/claude-setup-state.json").read_text("utf-8"))

    def backups(self):
        """The files in every backup, each by its path in the home, to its text."""
        top = self.pc.home / ".claude/backups"
        return [{path.relative_to(run).as_posix(): path.read_text() for path in run.rglob("*") if path.is_file()}
                for run in sorted(top.glob("*"))]

    def installed(self, rel):
        source = {"CLAUDE.md": "global/CLAUDE.md"}.get(rel, rel)
        self.assertEqual((self.pc.home / ".claude" / rel).read_bytes(), (self.pc.clone / source).read_bytes(), rel)

    def test_a_first_run_stops_at_the_persons_files_and_writes_nothing(self):
        for rel in self.THEIRS:
            self.pc.put(rel, "mine\n")
        self.pc.put(".claude/workflows/my-own.js", "nothing of the setup's has this name\n")
        shutil.copy(self.pc.clone / "skills/advisor-switch/advisor.py", self.pc.home / ".claude/skills/advisor-switch")
        before = self.pc.snapshot()
        ran = self.pc.install()
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        self.assertEqual([line.strip() for line in ran.err.splitlines() if line.startswith("  ")],
                         ["~/" + rel for rel in self.THEIRS])
        self.assertIn(COMMAND % (self.pc.clone / "install.py") + " --replace-existing", ran.err)
        self.assertUnchanged(before)

    def test_the_flag_replaces_them_with_a_backup(self):
        for rel in self.THEIRS:
            self.pc.put(rel, "mine\n")
        self.pc.put(".claude/workflows/my-own.js", "theirs\n")
        ran = self.pc.install("--replace-existing")
        self.assertEqual(ran.code, 0, ran)
        self.installed("CLAUDE.md")
        self.installed("skills/advisor-switch/SKILL.md")
        self.installed("workflows/setup-review.js")
        self.assertEqual(self.backups(), [dict.fromkeys(self.THEIRS, "mine\n")])
        self.assertEqual((self.pc.home / ".claude/workflows/my-own.js").read_text(), "theirs\n")

    def test_what_the_old_installer_wrote_is_no_ones_but_the_setups(self):
        for rel in self.THEIRS:
            self.pc.put(rel, "an older version\n")
        old = {"repo": "C:\\dev\\claude-setup", "skillOverrides": {"docx": "off"}, "sharedMemoryClones": ["C:\\one"]}
        self.pc.put(".claude/claude-setup-state.json", json.dumps(old))
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.installed("CLAUDE.md")
        self.assertEqual(self.backups()[0][".claude/CLAUDE.md"], "an older version\n")
        state = self.state()
        self.assertEqual({key: state[key] for key in ("skillOverrides", "sharedMemoryClones")},
                         {key: old[key] for key in ("skillOverrides", "sharedMemoryClones")})
        self.assertEqual(state["repo"], str(self.pc.clone))

    def test_an_update_replaces_what_an_earlier_run_wrote(self):
        # One file was there already, the same as the setup's: the first run has nothing to write, and it is still its own.
        shutil.copytree(self.pc.clone / "workflows", self.pc.home / ".claude/workflows")
        self.assertEqual(self.pc.install().code, 0)
        self.assertEqual(self.backups(), [])
        self.pc.put("global/CLAUDE.md", "new rules\n", under=self.pc.clone)
        self.pc.put("workflows/setup-review.js", "// new\n", under=self.pc.clone)
        self.pc.commit()
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.installed("CLAUDE.md")
        self.installed("workflows/setup-review.js")
        self.assertEqual(set(self.backups()[0]), {".claude/CLAUDE.md", ".claude/workflows/setup-review.js"})

    def test_an_update_stops_at_a_file_of_the_persons_it_would_now_replace(self):
        self.pc.install()
        self.pc.put(".claude/workflows/new.js", "mine\n")
        self.pc.put("workflows/new.js", "// the setup's\n", under=self.pc.clone)
        self.pc.commit()
        before = self.pc.snapshot()
        ran = self.pc.install()
        self.assertEqual(ran.code, 1)
        self.assertIn("~/.claude/workflows/new.js", ran.err)
        self.assertUnchanged(before)

    def test_a_file_the_setup_stopped_shipping_is_its_own_only_while_it_is_there(self):
        # The rules stay when the commit has none, as nothing removes them; the workflow the person deleted themselves.
        files = ("global/CLAUDE.md", "workflows/gone.js")
        gone = self.pc.home / ".claude/workflows/gone.js"

        def ship(text):
            for rel in files:
                if text:
                    self.pc.put(rel, text, under=self.pc.clone)
                else:
                    (self.pc.clone / rel).unlink()
            self.pc.commit()
            return self.pc.install()

        self.assertEqual(ship("// one\n").code, 0)
        gone.unlink()
        self.assertIn("no global/CLAUDE.md in this commit", ship("").out)
        self.assertEqual((self.pc.home / ".claude/CLAUDE.md").read_text(), "// one\n")
        gone.write_text("mine\n")
        ran = ship("// two\n")
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("~/.claude/workflows/gone.js", ran.err)
        self.assertNotIn("CLAUDE.md", ran.err)

    def test_a_state_file_that_cannot_be_read_is_refused_by_name(self):
        for text in ("{not json", "[]"):
            with self.subTest(text):
                self.pc.put(".claude/claude-setup-state.json", text)
                before = self.pc.snapshot()
                ran = self.pc.install("--replace-existing")
                self.assertEqual((ran.code, ran.out), (1, ""), ran)
                self.assertIn("claude-setup-state.json", ran.err)
                self.assertNotIn("Traceback", ran.err)
                self.assertUnchanged(before)


class DroppedTest(OwnPartsTest):
    """A file the setup put on the PC and the commit has no more (#554): the next run removes it, after a backup."""

    def setUp(self):
        super().setUp()
        self.claude = self.pc.home / ".claude"

    def ship(self, files, drop=()):
        """Commit these files of the clone, path to text, and the removal of others."""
        for rel, text in files.items():
            self.pc.put(rel, text, under=self.pc.clone)
        for rel in drop:
            self.pc.git("rm", "-q", "-r", rel)
        self.pc.commit()

    def installed(self, files=None, drop=()):
        """An install that went well, of a commit with these changes where there are any."""
        if files or drop:
            self.ship(files or {}, drop)
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        return ran

    def backups(self):
        """Each backed up file, by its path in the home, to its text."""
        return {path.relative_to(self.claude / "backups").as_posix().partition("/")[2]: path.read_text("utf-8")
                for path in (self.claude / "backups").rglob("*") if path.is_file()}

    def recorded(self, part):
        return json.loads((self.claude / "claude-setup-state.json").read_text("utf-8"))["files"][part]

    def test_a_dropped_skill_a_skills_file_and_a_workflow_go_after_a_backup(self):
        self.installed({"skills/old/SKILL.md": "old\n", "skills/old/a/b.md": "deep\n", "skills/kept/SKILL.md": "kept\n",
                        "skills/kept/notes.md": "notes\n", "workflows/old.js": "// old\n"})
        self.assertEqual(self.pc.row("Dropped files")["status"], "ok")
        self.ship({}, drop=("skills/old", "skills/kept/notes.md", "workflows/old.js"))
        gone = {".claude/skills/old/SKILL.md": "old\n", ".claude/skills/old/a/b.md": "deep\n",
                ".claude/skills/kept/notes.md": "notes\n", ".claude/workflows/old.js": "// old\n"}
        before = self.pc.snapshot()
        row = self.pc.row("Dropped files")
        self.assertEqual((row["status"], row["repair"]), ("FAIL", "run " + COMMAND % (self.pc.clone / "install.py")))
        for rel in gone:
            self.assertIn("~/" + rel, row["actual"])
        self.assertUnchanged(before)
        ran = self.installed()
        for rel in gone:
            self.assertFalse((self.pc.home / rel).exists(), rel)
            self.assertIn("removed ~/%s" % rel, ran.out)
        self.assertEqual(self.backups(), gone)
        self.assertFalse((self.claude / "skills/old").exists())
        self.assertEqual((self.claude / "skills/kept/SKILL.md").read_text(), "kept\n")
        self.assertEqual(self.pc.row("Dropped files")["status"], "ok")
        before = self.pc.snapshot()
        self.installed()
        self.assertUnchanged(before)

    def test_a_part_whose_files_cannot_be_read_removes_nothing_and_forgets_nothing(self):
        self.installed({"skills/old/SKILL.md": "old\n", "workflows/old.js": "// old\n"})
        (self.claude / "skills/advisor-switch/advisor.py").unlink()  # recorded all the same
        recorded, held = self.recorded("skills"), sorted((self.claude / "skills").rglob("*"))
        self.ship({}, drop=("skills/old", "workflows/old.js"))
        real = shutil.which("git")
        self.pc.fake("git", "import subprocess\nif args[-2:] == ['HEAD', 'skills']:\n    sys.exit('no such object')\n"
                            "sys.exit(subprocess.run([%r, *args]).returncode)" % real)
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("no such object", ran.out)
        self.assertEqual(sorted((self.claude / "skills").rglob("*")), held)
        self.assertEqual(self.recorded("skills"), recorded)
        # Nor does another part: a file it dropped may be the unread one's now.
        self.assertTrue((self.claude / "workflows/old.js").exists())
        row = self.pc.row("Dropped files")
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("Global skills", row["actual"])
        (self.pc.bin / ("git.cmd" if WINDOWS else "git")).unlink()
        if not WINDOWS:
            (self.pc.bin / "git").symlink_to(real)
        self.installed()
        self.assertFalse((self.claude / "skills/old").exists())
        self.assertFalse((self.claude / "workflows/old.js").exists())

    def test_a_file_the_person_makes_in_a_removed_ones_place_is_theirs(self):
        self.installed({"skills/old/SKILL.md": "old\n", "workflows/old.js": "// old\n"})
        self.installed(drop=("skills/old", "workflows/old.js"))
        recorded = self.recorded("skills") + self.recorded("workflows")
        theirs = [self.pc.put(".claude/" + rel, "mine\n") for rel in ("skills/old/SKILL.md", "workflows/old.js")]
        self.installed()
        self.assertEqual([path.read_text() if path.exists() else None for path in theirs], ["mine\n"] * 2)
        self.assertEqual([name for name in recorded if "old" in name], [])
        self.assertEqual(self.pc.row("Dropped files")["status"], "ok")
        self.ship({"skills/old/SKILL.md": "new\n", "workflows/old.js": "// new\n"})
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("  ~/.claude/skills/old/SKILL.md\n  ~/.claude/workflows/old.js\n", ran.err)

    def test_a_part_that_fails_on_a_pc_of_the_old_installers_leaves_its_files_the_setups(self):
        self.pc.put(".claude/claude-setup-state.json", json.dumps({"repo": "C:\\dev\\claude-setup"}))
        self.pc.put(".claude/workflows/setup-review.js", "an older version\n")
        workflows = self.pc.clone / "installer/parts/workflows.py"
        held = workflows.read_text("utf-8")
        workflows.write_text(held.replace("        return {run.claude", "        raise OSError('not now')\n"
                                          "        return {run.claude", 1), "utf-8")
        self.assertIn("not now", self.pc.install().out)
        workflows.write_text(held, "utf-8")
        self.installed()

    # A part of another's: it has the files of moved/ in the skills folder, where the person wants it.
    EXTRA = """
from ..options import YesNo
from ..part import Part


class Extra(Part):
    name = "Extra"
    options = (YesNo("haveExtra", "Have extra", asked=lambda run: False),)

    def on(self, run):
        return bool(run.choices["haveExtra"])

    def files(self, run):
        return {run.claude / "skills" / path: data for path, data in {}.items()}

    def roots(self, run):
        return (run.claude / "skills",)


PART = Extra()
"""

    def extra(self, files):
        """Have the clone's Extra part hold these files, path in the skills folder to text."""
        said = repr({path: text.encode() for path, text in files.items()})
        self.pc.put("installer/parts/extra.py", self.EXTRA.replace("{}", said), under=self.pc.clone)

    def test_a_file_that_moved_to_another_part_stays_and_is_that_parts_alone(self):
        self.pc.choose(haveExtra=True)
        self.extra({})
        self.installed({"skills/moved/SKILL.md": "moved\n"})
        moved = self.claude / "skills/moved/SKILL.md"
        self.extra({"moved/SKILL.md": "moved\n"})
        self.ship({}, drop=("skills/moved",))
        self.assertEqual(self.pc.row("Dropped files")["status"], "ok")
        self.installed()
        self.assertEqual(moved.read_text(), "moved\n")
        self.assertNotIn(".claude/skills/moved/SKILL.md", self.recorded("skills"))
        # The part it left has no say in it any more.
        self.installed()
        self.assertEqual(moved.read_text(), "moved\n")
        self.assertEqual(self.backups(), {})

    def test_a_part_that_is_off_keeps_its_files_and_no_row_names_them(self):
        self.pc.choose(haveExtra=True)
        self.extra({"extra/SKILL.md": "extra\n", "shared/SKILL.md": "shared\n"})
        self.installed({"skills/shared/SKILL.md": "shared\n"})
        ran = self.pc.install("--no-have-extra")
        self.assertEqual(ran.code, 0, ran)
        self.extra({})
        self.ship({}, drop=("skills/shared",))  # which the part that is off has too
        self.assertEqual(self.pc.row("Dropped files")["status"], "ok")
        self.installed()
        for name in ("extra", "shared"):
            self.assertEqual((self.claude / "skills" / name / "SKILL.md").read_text(), name + "\n")
        ran = self.pc.install("--have-extra")
        self.assertEqual(ran.code, 0, ran)
        self.assertFalse((self.claude / "skills/extra").exists())
        self.assertFalse((self.claude / "skills/shared").exists())

    def test_a_file_renamed_in_case_alone_stays_where_case_does_not_count(self):
        self.installed({"skills/kept/SKILL.md": "kept\n", "skills/kept/Notes.md": "notes\n"})
        folder = self.claude / "skills/kept"
        same = (folder / "NOTES.md").exists()  # what this PC's file system says of case
        self.pc.git("mv", "skills/kept/Notes.md", "skills/kept/notes.md")
        self.pc.commit()
        self.assertEqual(self.pc.row("Dropped files")["status"], "ok" if same else "FAIL")
        self.installed()
        self.assertEqual((folder / "notes.md").read_text(), "notes\n")
        self.assertEqual(len(list(folder.iterdir())), 2)
        self.assertEqual([name for name in self.recorded("skills") if "otes.md" in name], [".claude/skills/kept/notes.md"])
        self.assertEqual(self.backups(), {} if same else {".claude/skills/kept/Notes.md": "notes\n"})

    def test_the_persons_files_stay_and_a_scripts_cache_goes_with_it(self):
        self.installed({"skills/old/SKILL.md": "old\n", "skills/old/x[1].py": "1\n", "skills/kept/SKILL.md": "kept\n",
                        "skills/kept/lib/y.py": "2\n", "skills/kept/lib/z.py": "3\n"})
        skills = self.claude / "skills"
        for rel in ("old/mine.md", "old/__pycache__/x[1].cpython-311.pyc", "old/__pycache__/x1.cpython-311.pyc",
                    "kept/lib/__pycache__/y.cpython-311.pyc", "kept/lib/__pycache__/y.cpython-313.opt-1.pyc"):
            self.pc.put(rel, "any", under=skills)
        self.installed(drop=("skills/old", "skills/kept/lib"))
        self.assertEqual(sorted(path.relative_to(skills / "old").as_posix() for path in (skills / "old").rglob("*")),
                         ["__pycache__", "__pycache__/x1.cpython-311.pyc", "mine.md"])
        self.assertEqual([path.name for path in (skills / "kept").iterdir()], ["SKILL.md"])
        self.assertEqual(sorted(self.backups()), [".claude/skills/kept/lib/y.py", ".claude/skills/kept/lib/z.py",
                                                  ".claude/skills/old/SKILL.md", ".claude/skills/old/x[1].py"])

    def test_a_parts_own_folder_stays_when_its_last_file_goes(self):
        self.installed()
        self.pc.git("rm", "-q", "-r", "workflows", "skills")
        self.pc.git("rm", "-q", "-r", "plugins/lead/skills")
        self.pc.commit()
        self.pc.install()
        self.assertEqual([list((self.claude / name).iterdir()) for name in ("skills", "workflows")], [[], []])

    def test_a_folder_in_a_dropped_files_place_stays(self):
        self.installed({"workflows/empty.js": "// 1\n", "workflows/full.js": "// 2\n"})
        empty, full = (self.claude / "workflows" / name for name in ("empty.js", "full.js"))
        for at in (empty, full):
            at.unlink()
            at.mkdir()
        (full / "mine.md").write_text("mine\n")
        self.ship({}, drop=("workflows/empty.js", "workflows/full.js"))
        self.assertEqual(self.pc.row("Dropped files")["status"], "ok")
        self.installed()
        self.assertTrue(empty.is_dir())
        self.assertEqual((full / "mine.md").read_text(), "mine\n")
        self.assertEqual(self.recorded("workflows"), [".claude/workflows/setup-review.js"])

    def test_a_link_in_a_dropped_files_place_goes_and_what_it_leads_to_stays(self):
        self.installed({"workflows/file.js": "// 1\n", "workflows/folder.js": "// 2\n", "workflows/nowhere.js": "// 3\n"})
        theirs = self.pc.put("dotfiles/file.js", "mine\n")
        links = [self.claude / "workflows" / name for name in ("file.js", "folder.js", "nowhere.js")]
        for link, to in zip(links, (theirs, theirs.parent, self.pc.home / "nowhere")):
            link.unlink()
            self.link(link.relative_to(self.pc.home), to)
        self.installed(drop=["workflows/" + link.name for link in links])
        self.assertEqual([os.path.lexists(link) for link in links], [False] * 3)
        self.assertEqual(theirs.read_text(), "mine\n")

    def test_a_folder_that_is_a_link_stays_and_so_does_what_it_leads_to(self):
        self.installed({"skills/linked/SKILL.md": "1\n", "skills/cached/SKILL.md": "2\n", "skills/cached/x.py": "3\n"})
        linked, cached = (self.claude / "skills" / name for name in ("linked", "cached"))
        theirs = self.pc.home / "dotfiles"
        linked.rename(theirs)
        self.folder_link(linked, theirs)
        cache = self.pc.put("cache/x.cpython-311.pyc", "theirs").parent
        self.folder_link(cached / "__pycache__", cache)
        self.installed(drop=("skills/linked", "skills/cached"))
        self.assertEqual((linked.is_dir(), list(theirs.iterdir())), (True, []))
        self.assertEqual([path.name for path in cached.iterdir()], ["__pycache__"])
        self.assertEqual([path.name for path in cache.iterdir()], ["x.cpython-311.pyc"])

    def test_a_dropped_skills_folder_that_leads_to_another_skill_costs_that_one_nothing(self):
        self.installed({"skills/old/SKILL.md": "the same\n", "skills/new/SKILL.md": "the same\n"})
        old, new = (self.claude / "skills" / name for name in ("old", "new"))
        shutil.rmtree(old)
        self.folder_link(old, new)
        self.installed(drop=("skills/old",))
        self.assertEqual((new / "SKILL.md").read_text(), "the same\n")
        self.assertEqual(self.backups(), {})

    # Python of the installer's in which the file named old.js, or old.py, cannot be removed: %s happens in its place.
    UNREMOVABLE = """import os
real = os.unlink
def unlink(path, *args, **how):
    if os.path.basename(path) in ('old.js', 'old.py'):
        %s
    return real(path, *args, **how)
os.unlink = os.remove = unlink
"""

    def test_a_removal_that_failed_fails_the_run_and_the_next_one_tries_again(self):
        self.installed({"workflows/old.js": "// old\n", "workflows/other.js": "// other\n"})
        self.ship({}, drop=("workflows/old.js", "workflows/other.js"))
        self.pc.patch(self.UNREMOVABLE % "raise PermissionError('it is in use')")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("  - Saved workflows: ~/.claude/workflows/old.js: it is in use\n", ran.out)
        self.pc.unpatch()
        self.assertFalse((self.claude / "workflows/other.js").exists())
        self.assertEqual(self.recorded("workflows"), [".claude/workflows/old.js", ".claude/workflows/setup-review.js"])
        self.assertEqual(self.pc.row("Dropped files")["actual"], "~/.claude/workflows/old.js")
        self.installed()
        self.assertFalse((self.claude / "workflows/old.js").exists())

    def test_a_run_that_is_cut_off_leaves_too_much_and_the_next_one_finishes_it(self):
        self.installed({"skills/old/SKILL.md": "same\n", "skills/old/old.py": "1\n", "workflows/old.js": "// old\n"})
        # The workflows only lose one: with a new file of their own, theirs would wait for that one, whatever the order.
        self.ship({"skills/new/SKILL.md": "same\n"}, drop=("skills/old", "workflows/old.js"))
        for how in ("os._exit(3)", "real(path); os._exit(3)"):  # before the file goes, and right after it
            with self.subTest(how):
                self.pc.patch(self.UNREMOVABLE % how)
                self.assertEqual(self.pc.install().code, 3)
                self.pc.unpatch()
                for rel in ("skills/new/SKILL.md", "workflows/old.js"):
                    self.assertTrue((self.claude / rel).exists(), rel)
                self.assertTrue((self.claude / "skills/old").exists())
        self.installed()
        self.assertFalse((self.claude / "skills/old").exists())
        self.assertFalse((self.claude / "workflows/old.js").exists())
        self.assertEqual(self.pc.row("Dropped files")["status"], "ok")

    def test_the_old_file_stays_while_the_new_one_cannot_be_written(self):
        self.installed({"skills/old/SKILL.md": "same\n"})
        in_the_way = self.claude / "skills/new/SKILL.md"
        in_the_way.mkdir(parents=True)
        self.ship({"skills/new/SKILL.md": "same\n"}, drop=("skills/old",))
        self.assertEqual(self.pc.install().code, 1)
        self.assertTrue((self.claude / "skills/old/SKILL.md").exists())
        in_the_way.rmdir()
        self.installed()
        self.assertFalse((self.claude / "skills/old").exists())

    def test_a_check_says_that_the_state_file_cannot_be_read(self):
        self.installed()
        self.pc.put(".claude/claude-setup-state.json", "{not json")
        row = self.pc.row("Dropped files")
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("claude-setup-state.json", row["actual"])

    def folder_link(self, link, to):
        """Make link lead to the folder to: a junction on Windows, which needs no right a person may lack."""
        if WINDOWS:
            import _winapi
            _winapi.CreateJunction(str(to), str(link))
        else:
            link.symlink_to(to)


class PartTest(OwnPartsTest):
    """What a module in installer/parts/ gets by being there: its step, its flag, its rows and its failures."""

    EXTRA = """
from ..commands import output
from ..part import Part
from ..report import OK, Row


class Extra(Part):
    name = "Extra"
    order = 15

    def add_flags(self, parser):
        parser.add_argument("--extra", metavar="WHAT")

    def files(self, run):
        return {run.claude / "extra.txt": (run.args.extra or "none").encode()}

    def install(self, run):
        output("claude", "extra", run.args.extra)

    def rows(self, run):
        return [Row("Extra", "a file", (run.claude / "extra.txt").read_text(), OK)]


PART = Extra()
"""

    def setUp(self):
        super().setUp()
        self.pc.put("installer/parts/extra.py", self.EXTRA, under=self.pc.clone)

    def test_a_new_module_adds_its_step_its_flag_and_its_row(self):
        self.pc.fake("claude")
        ran = self.pc.install("--extra", "two words")
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual([line for line in ran.out.splitlines() if line.startswith("==> ")],
                         ["==> " + name for name in ("Global rules", "Extra", "Global skills", "Saved workflows",
                                                     "Same experience")])
        self.assertEqual(self.pc.calls("claude"), [["extra", "two words"]])
        self.assertEqual(self.pc.row("Extra")["actual"], "two words")

    def test_a_file_the_old_installer_never_wrote_is_the_persons_on_its_pcs_too(self):
        self.pc.put(".claude/claude-setup-state.json", json.dumps({"repo": "C:\\dev\\claude-setup"}))
        self.pc.put(".claude/CLAUDE.md", "an older version\n")
        self.pc.put(".claude/extra.txt", "mine\n")
        ran = self.pc.install()
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        self.assertIn("  ~/.claude/extra.txt\n", ran.err)
        self.assertNotIn("CLAUDE.md", ran.err)

    def test_the_command_a_stop_names_keeps_the_options_typed(self):
        self.pc.put(".claude/CLAUDE.md", "mine\n")
        self.assertIn(COMMAND % (self.pc.clone / "install.py") + ' --extra "two words" --replace-existing',
                      self.pc.install("--extra", "two words").err)

    def test_what_a_part_raises_is_its_own_failure_and_the_rest_goes_on(self):
        self.pc.fake("claude", "print('no network', file=sys.stderr)\nsys.exit(3)")
        ran = self.pc.install("--extra", "x")
        self.assertEqual(ran.code, 1, ran)
        self.assertRegex(ran.out, r"(?m)^  - Extra: claude extra x: no network$")
        self.assertRegex(ran.out, r"Saved workflows +.*ok")
        (self.pc.home / ".claude/extra.txt").unlink()
        row = self.pc.row("Extra")
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("extra.txt", row["actual"])


class OutsideHomeTest(OwnPartsTest):
    """A part's file outside the home, as in a projects folder on another drive (#522)."""

    OUTSIDE = """
from ..part import Part


class Outside(Part):
    name = "Outside"

    def files(self, run):
        return {run.home.parent / "projects/one/notes.md": run.checkout.files("global")["CLAUDE.md"]}


PART = Outside()
"""

    def setUp(self):
        super().setUp()
        self.pc.put("installer/parts/outside.py", self.OUTSIDE, under=self.pc.clone)
        self.at = self.pc.folder / "projects/one/notes.md"

    def rules(self):
        return (self.pc.clone / "global/CLAUDE.md").read_bytes()

    def backups(self):
        """Each backup's text, all of them under its outside-home folder."""
        return [path.read_text() for path in (self.pc.home / ".claude/backups").glob("*/outside-home/**/notes.md")]

    def test_it_is_written_and_stays_the_setups_at_the_next_update(self):
        ran = self.pc.install()
        self.assertEqual((ran.code, self.at.read_bytes()), (0, self.rules()), ran)
        self.pc.put("global/CLAUDE.md", "new rules\n", under=self.pc.clone)
        self.pc.commit()
        ran = self.pc.install()
        self.assertEqual((ran.code, self.at.read_bytes()), (0, self.rules()), ran)

    def test_the_persons_own_stops_the_run_and_is_replaced_only_with_a_backup(self):
        self.pc.put("projects/one/notes.md", "mine\n", under=self.pc.folder)
        ran = self.pc.install()
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        self.assertIn("  %s\n" % self.at, ran.err)
        self.assertEqual(self.at.read_text(), "mine\n")
        ran = self.pc.install("--replace-existing")
        self.assertEqual((ran.code, self.at.read_bytes()), (0, self.rules()), ran)
        self.assertEqual(self.backups(), ["mine\n"])


class CommandTest(OwnPartsTest):
    """What a part may ask of a program it calls (installer/commands.py)."""

    CALLS = """
from .. import report
from ..commands import output
from ..part import Part


class Calls(Part):
    name = "Calls"

    def install(self, run):
        said = %s
        report.line("then " + said.decode().strip())


PART = Calls()
"""

    def ran(self, call, body):
        """The install of a PC whose fake `tool` runs body and whose part makes call."""
        self.pc.put("installer/parts/calls.py", self.CALLS % call, under=self.pc.clone)
        self.pc.fake("tool", body)
        return self.pc.install()

    def test_a_program_gets_its_own_variables_beside_the_runs(self):
        ran = self.ran("output('tool', env={'TOOL_PROMPT': '0'})",
                       "import os\nprint(os.environ['TOOL_PROMPT'], os.environ['LEAD_MACHINE_LOCK'])")
        self.assertIn("    then 0 %s\n" % self.pc.lock, ran.out, ran)

    def test_a_program_runs_in_the_folder_it_is_given(self):
        ran = self.ran("output('tool', cwd=run.claude)", "import os\nprint(os.getcwd())")
        self.assertIn("    then %s\n" % (self.pc.home / ".claude"), ran.out, ran)

    @unittest.skipUnless(WINDOWS, "only cmd looks in the current folder before PATH")
    def test_a_batch_file_takes_no_program_from_the_folder_the_run_is_started_in(self):
        self.pc.put("installer/parts/calls.py", self.CALLS % "output('tool')", under=self.pc.clone)
        self.pc.put("tool.cmd", "@helper\r\n", under=self.pc.bin)  # as npm's own commands call node
        project = self.pc.folder / "project"
        for folder, says in ((self.pc.bin, "PATH"), (project, "the project")):
            self.pc.put("helper.cmd", "@echo the helper of %s\r\n" % says, under=folder)
        ran = self.pc.install(at=project)
        self.assertIn("    then the helper of PATH\n", ran.out, ran)

    def test_a_program_past_its_time_is_ended_and_fails_its_step(self):
        # The tool waits on a program of its own, as npm's command does: ending the tool alone would leave that running.
        pid = self.pc.folder / "pid"
        began = time.monotonic()
        ran = self.ran("output('tool', 'a', timeout=3)",
                       "import subprocess\nslow = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(90)'])"
                       "\nopen(%r, 'w').write(str(slow.pid))\nslow.wait()" % str(pid))
        self.assertLess(time.monotonic() - began, 60)
        self.assertEqual(ran.code, 1, ran)
        self.assertRegex(ran.out, r"(?m)^  - Calls: tool a: not done after 3 seconds$")
        self.assertRegex(ran.out, r"Saved workflows +.*ok")
        while not WINDOWS:  # there a program still running holds the scratch PC's folder, so its cleanup would fail
            try:
                os.kill(int(pid.read_text()), 0)
            except ProcessLookupError:
                break
            self.assertLess(time.monotonic() - began, 60, "the tool's own program runs on")
            time.sleep(0.1)

    def test_a_live_programs_words_reach_the_person_as_they_come(self):
        words = "print('50%', flush=True)\nprint('careful', file=sys.stderr)"
        ran = self.ran("output('tool', live=True)", words)
        self.assertRegex(ran.out, r"==> Calls\n50%\n    then \n", ran)
        self.assertIn("careful", ran.err)
        ran = self.ran("output('tool', 'a', live=True)", words + "\nsys.exit(3)")
        self.assertRegex(ran.out, r"(?m)^  - Calls: tool a: exit code 3$")


class LockTest(OwnPartsTest):
    """The machine-wide lock, held by plugins/lead/scripts/machine_lock.py as a merge or another install holds it."""

    def test_an_install_waits_for_the_lock(self):
        with self.pc.lock_held():
            waiting = self.pc.start()
            said = waiting.stderr.readline()
            self.assertIn("waiting for the command that holds this PC's lock", said)
            self.assertEqual(list((self.pc.home / ".claude").iterdir()), [self.pc.config])
        out, err = waiting.communicate(timeout=120)
        self.assertEqual(waiting.returncode, 0, (out, err))
        self.assertIn("DONE: all checks passed", out)

    def test_a_check_and_a_refused_run_never_wait(self):
        self.pc.put(".claude/CLAUDE.md", "mine\n")
        with self.pc.lock_held():
            self.assertIn("Global rules file", self.pc.install("--check").out)
            self.assertIn("--replace-existing", self.pc.install().err)

    def test_what_changed_during_the_wait_counts(self):
        with self.pc.lock_held():
            waiting = self.pc.start()
            waiting.stderr.readline()
            self.pc.put(".claude/CLAUDE.md", "mine, a moment ago\n")
        out, err = waiting.communicate(timeout=120)
        self.assertEqual((waiting.returncode, out), (1, ""), err)
        self.assertEqual((self.pc.home / ".claude/CLAUDE.md").read_text(), "mine, a moment ago\n")

    def test_an_install_run_under_the_lock_goes_straight_on(self):
        ran = self.pc.python(*self.pc.lock_command, self.pc.clone / "install.py")
        self.assertEqual(ran.code, 0, ran)


class RepairTest(OwnPartsTest):
    """A run that could not do all of it, and the next one."""

    def test_a_failed_step_is_reported_the_rest_goes_on_and_the_next_run_repairs_it(self):
        blocked = self.pc.put(".claude/skills", "a file where the folder should be\n")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1)
        self.assertNotIn("Traceback", ran.err)
        self.assertRegex(ran.out, r"(?m)^  - Global skills: .*skills")
        self.assertRegex(ran.out, r"Global skills +.*FAIL")
        self.assertRegex(ran.out, r"Global rules file +.*ok")
        self.assertRegex(ran.out, r"Saved workflows +.*ok")
        blocked.unlink()
        self.assertEqual(self.pc.install().code, 0)
        self.assertTrue((self.pc.home / ".claude/skills/chief-of-staff/SKILL.md").exists())

    def test_one_file_that_fails_costs_only_itself(self):
        in_the_way = self.pc.home / ".claude/CLAUDE.md"
        in_the_way.mkdir(parents=True)
        blocked = self.pc.home / ".claude/skills/advisor-switch/SKILL.md"
        blocked.mkdir(parents=True)
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertRegex(ran.out, r"(?m)^  - Global rules: ~/.claude/CLAUDE.md")
        self.assertRegex(ran.out, r"Global skills +.* advisor-switch differs \(SKILL.md\) ")
        self.assertRegex(ran.out, r"Saved workflows +.*ok")

    def test_a_run_that_cannot_record_what_it_will_write_writes_nothing(self):
        # A folder where the state file's new copy would go; then no ~/.claude folder at all, for the config before it.
        in_the_way = self.pc.home / ".claude/claude-setup-state.json.claude-setup-new"
        in_the_way.mkdir()
        for file in ("claude-setup-state.json", "claude-setup.json"):
            with self.subTest(file):
                before = self.pc.snapshot()
                ran = self.pc.install("--projects-folder", str(self.pc.projects))
                self.assertEqual((ran.code, ran.out), (1, ""), ran)
                self.assertNotIn("Traceback", ran.err)
                self.assertIn("nothing was installed, as ~/.claude/%s cannot be written" % file, ran.err)
                self.assertUnchanged(before)
            if in_the_way.exists():
                shutil.rmtree(self.pc.home / ".claude")
                self.pc.put(".claude", "a file where the folder should be\n")

    @unittest.skipIf(WINDOWS, "a file has no mode on Windows")
    def test_a_replaced_file_keeps_who_may_read_it(self):
        self.pc.put(".claude/CLAUDE.md", "mine\n").chmod(0o600)
        self.pc.install("--replace-existing")
        self.assertEqual((self.pc.home / ".claude/CLAUDE.md").stat().st_mode & 0o777, 0o600)

    def test_a_link_stays_one_and_the_file_it_leads_to_is_written(self):
        dotfiles = self.pc.put("dotfiles/CLAUDE.md", "mine\n")
        link = self.link(".claude/CLAUDE.md", dotfiles)
        self.assertEqual(self.pc.install().code, 1)
        self.assertEqual(dotfiles.read_text(), "mine\n")
        ran = self.pc.install("--replace-existing")
        self.assertEqual(ran.code, 0, ran)
        self.assertTrue(link.is_symlink())
        self.assertEqual(dotfiles.read_bytes(), (self.pc.clone / "global/CLAUDE.md").read_bytes())
        [backup] = (self.pc.home / ".claude/backups").glob("*/.claude/CLAUDE.md")
        self.assertEqual(backup.read_text(), "mine\n")
        self.assertEqual(list(dotfiles.parent.iterdir()), [dotfiles])

    def test_a_link_to_a_file_that_is_missing_gets_that_file(self):
        missing = self.pc.home / "dotfiles/claude/CLAUDE.md"
        link = self.link(".claude/CLAUDE.md", missing)
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertTrue(link.is_symlink())
        self.assertEqual(missing.read_bytes(), (self.pc.clone / "global/CLAUDE.md").read_bytes())
        before = self.pc.snapshot()
        self.assertEqual(self.pc.install().code, 0)
        self.assertUnchanged(before)

    def test_the_setups_own_two_files_may_be_links_too(self):
        state = self.pc.put("dotfiles/state.json", "{}")
        config = self.pc.config.rename(state.with_name("config.json"))
        links = [self.link(".claude/claude-setup-state.json", state), self.link(".claude/claude-setup.json", config)]
        other = self.pc.projects / "other"
        ran = self.pc.install("--projects-folder", str(other))
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual([link.is_symlink() for link in links], [True, True])
        self.assertEqual(json.loads(config.read_text("utf-8"))["projectsFolder"], str(other))
        self.assertEqual(json.loads(state.read_text("utf-8"))["repo"], str(self.pc.clone))

    def test_an_interrupted_run_is_finished_by_the_next(self):
        # The run ends as a power cut would end it, once it has put a few files in place. By the next run the setup has
        # a newer version of each, so what the first one wrote differs from it, as a file of the person's would.
        for old in (False, True):
            with self.subTest("on a PC the old installer set up" if old else "on a new PC"):
                if old:
                    shutil.rmtree(self.pc.home / ".claude")
                    self.pc.choose(projectsFolder=str(self.pc.projects))
                    self.pc.put(".claude/claude-setup-state.json", json.dumps({"repo": "C:\\dev\\claude-setup"}))
                    self.pc.put(".claude/workflows/setup-review.js", "an older version\n")
                self.pc.patch("import os\nreal, left = os.replace, [3]\ndef replace(*args):\n"
                              "    if not left[0]:\n        os._exit(9)\n    left[0] -= 1\n    real(*args)\n"
                              "os.replace = replace\n")
                self.assertEqual(self.pc.install().code, 9)
                self.pc.unpatch()
                self.assertTrue((self.pc.home / ".claude/CLAUDE.md").exists())
                self.assertFalse((self.pc.home / ".claude/skills/pre-merge-review").exists())
                self.pc.put("global/CLAUDE.md", "newer rules %s\n" % old, under=self.pc.clone)
                self.pc.commit()
                ran = self.pc.install()
                self.assertEqual(ran.code, 0, ran)
                self.assertEqual((self.pc.home / ".claude/CLAUDE.md").read_text(), "newer rules %s\n" % old)
                left = [path.name for path in self.pc.home.rglob("*.claude-setup-new")]
                self.assertEqual(left, [])


if __name__ == "__main__":
    unittest.main()
