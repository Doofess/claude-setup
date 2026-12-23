"""The new installer, `install.py` (#522, spec #512), at its command line: what every run does, whatever it installs,
and the global rules, skills and saved workflows, the parts most classes here run with. The scratch PC is
tests/installer_harness.py's. Another part's tests go in a module of their own."""
import ast
import json
import os
import shutil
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
        self.assertEqual([row["name"] for row in pc.checked()["rows"]], ["alpha"])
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
                           ("set alpha_folder", "pc.env['alpha_folder'] = 'elsewhere'")):
            with self.subTest(said):
                self.share("beta", "def prepare(pc):\n    %s\n" % line)
                with self.assertRaisesRegex(AssertionError, "beta.*" + said):
                    self.make_pc(["alpha", "beta"], self.checkout)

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
        self.assertNotIn("ok", [row["status"] for row in rows.values()])

    def test_a_folder_with_letters_outside_ascii_reads_right(self):
        # Piped, Python writes Windows' own code page, which has no such letter and cannot be read as UTF-8 either.
        clone = self.pc.folder / "h\u00f6me \u05e8" / "claude-setup"
        shutil.copytree(self.pc.clone, clone)
        for args in (("--check",), ("--check", "--json")):
            self.assertIn("h\u00f6me \u05e8", self.pc.install(*args, clone=clone).out)

    def test_json_wants_check(self):
        ran = self.pc.install("--json")
        self.assertEqual(ran.code, 2)
        self.assertIn("--check", ran.err)
        self.assertEqual(list(self.pc.home.iterdir()), [])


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
        self.assertIn("git not found on PATH", self.refused(env={"PATH": str(self.pc.tmp)}))

    def test_any_checkout_installs_the_checked_out_commits_files(self):
        tree = self.worktree()
        self.pc.put("global/CLAUDE.md", "an edit nobody committed\n", under=tree)
        self.pc.put("workflows/not-added.js", "nobody committed this either\n", under=tree)
        ran = self.pc.install("--any-checkout", clone=tree)
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual((self.pc.home / ".claude/CLAUDE.md").read_text(), "the branch's rules\n")
        self.assertFalse((self.pc.home / ".claude/workflows/not-added.js").exists())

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
            self.assertEqual(list(self.pc.home.iterdir()), [])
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
        self.pc.put(".claude", "a file where the folder should be\n")
        before = self.pc.snapshot()
        ran = self.pc.install()
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        self.assertNotIn("Traceback", ran.err)
        self.assertIn("claude-setup-state.json", ran.err)
        self.assertUnchanged(before)

    @unittest.skipIf(WINDOWS, "a file has no mode on Windows")
    def test_a_replaced_file_keeps_who_may_read_it(self):
        self.pc.put(".claude/CLAUDE.md", "mine\n").chmod(0o600)
        self.pc.install("--replace-existing")
        self.assertEqual((self.pc.home / ".claude/CLAUDE.md").stat().st_mode & 0o777, 0o600)

    @unittest.skipIf(WINDOWS, "a link needs a right a person may lack on Windows")
    def test_a_link_to_the_persons_own_file_is_replaced_and_the_file_stays(self):
        dotfiles = self.pc.put("dotfiles/CLAUDE.md", "mine\n")
        (self.pc.home / ".claude").mkdir()
        (self.pc.home / ".claude/CLAUDE.md").symlink_to(dotfiles)
        self.assertEqual(self.pc.install().code, 1)
        self.assertEqual(self.pc.install("--replace-existing").code, 0)
        self.assertEqual(dotfiles.read_text(), "mine\n")

    def test_an_interrupted_run_is_finished_by_the_next(self):
        # The run ends as a power cut would end it, once it has put a few files in place. By the next run the setup has
        # a newer version of each, so what the first one wrote differs from it, as a file of the person's would.
        for old in (False, True):
            with self.subTest("on a PC the old installer set up" if old else "on a new PC"):
                if old:
                    shutil.rmtree(self.pc.home / ".claude")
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
