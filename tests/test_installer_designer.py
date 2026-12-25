"""The designer (#532, spec #512), at the new installer's command line and at `designer` itself, typed in each shell the PC
has: its command, settings file, plugin copy, taste notes and third-party plugins. The scratch PC is
tests/installer_harness.py's, and its GitHub tests/installer_parts/designer.py's."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import installer_shells
from installer_harness import WINDOWS, InstallerTest
from installer_parts import designer as share
from installer_shells import SHELLS


class DesignerBase(InstallerTest):
    PARTS = ("designer", "lead")  # the lead part has the launcher both commands start, and the PATH they are found on

    def designer(self, *words, at=None, **how):
        return installer_shells.run(self.pc, "designer", *words, at=at or self.pc.projects, **how)

    def installed(self, *args):
        """An install that went well."""
        ran = self.pc.install(*args)
        self.assertEqual(ran.code, 0, ran)
        return ran


@unittest.skipUnless(WINDOWS, "the designer is supported on Windows alone so far")
class LaunchTest(DesignerBase):
    def setUp(self):
        super().setUp()
        installer_shells.make_claude(self.pc)
        self.installed()
        self.started_with = ["--agent", "designer:designer", "--settings",
                             str(self.pc.home / ".claude/designer-settings.json"), "--plugin-dir",
                             str(self.pc.home / ".claude/claude-setup-plugins/designer")]

    def test_designer_starts_in_any_folder_from_every_shell(self):
        folder = self.pc.projects / "no repo & (co)"
        folder.mkdir()
        for shell in SHELLS:
            for words, given in (((), ["/designer:loop"]), (("a", "b c", "--continue"),) * 2, (("@x", "--name", "n"),) * 2):
                with self.subTest(shell, words=words):
                    self.assertEqual(self.designer(*words, at=folder, shell=shell), (0, "", ""))
                    args, where = installer_shells.started(self.pc)
                    self.assertEqual(args, [*self.started_with, *given])
                    self.assertEqual((where["cwd"], where["lead"]), (str(folder), []))

    def refused(self, **how):
        """The one line a `designer` that starts nothing says."""
        before = len(self.pc.calls("claude"))
        ran = self.designer("hi", **how)
        self.assertEqual((ran.code, ran.out, len(ran.err.splitlines())), (1, "", 1), ran)
        self.assertEqual(len(self.pc.calls("claude")), before)
        return ran.err

    def test_a_plugin_copy_that_lacks_the_designer_is_refused(self):
        # Claude Code takes a plugin folder that is not there, or not whole, without a word.
        copy = self.pc.home / ".claude/claude-setup-plugins/designer"
        (copy / "agents/designer.md").unlink()
        said = self.refused()
        self.assertIn("%s lacks agents/designer.md, so designer starts none" % copy, said)
        self.assertIn("install.py", said)
        copy.rename(copy.with_name("away"))
        self.assertIn("%s is missing, so designer starts none" % copy, self.refused())

    def test_no_claude_or_no_python_is_refused(self):
        bare = {"PATH": os.pathsep.join([str(self.pc.home / ".local/bin"), os.path.dirname(sys.executable)])}
        self.assertEqual(self.refused(env=bare), "claude is not found on PATH, so designer starts none: install Claude "
                         "Code\n")
        for shell in SHELLS:
            with self.subTest(shell):
                self.assertRegex(self.refused(shell=shell, env={"PATH": str(self.pc.home / ".local/bin")}),
                                 "^neither python nor python3 is found on PATH, .* so designer starts nothing: ")


class RowsBase(DesignerBase):
    def rows(self):
        return {row["name"]: row for row in self.pc.checked()["rows"] if "lead" not in row["name"].lower()}

    def assertRow(self, name, status, *says):
        row = self.rows()[name]
        self.assertEqual(row["status"], status, row)
        for text in says:
            self.assertIn(text, row["actual"])
        return row


@unittest.skipUnless(WINDOWS, "the designer is supported on Windows alone so far")
class RowsTest(RowsBase):
    def test_the_command_its_settings_and_its_plugin_have_a_row_each(self):
        self.installed()
        rows = self.rows()
        self.assertEqual(rows["designer in cmd"]["actual"], "~/.local/bin/designer.cmd")
        self.assertEqual([row for row in rows.values() if row["status"] not in ("ok", "kept")], [])
        settings = self.pc.home / ".claude/designer-settings.json"
        self.assertEqual(json.loads(settings.read_text()), {"effortLevel": "high", "enabledPlugins": {
            "logo-design@logo-design-skill": True, "frontend-design@claude-plugins-official": True}})
        settings.write_text("{}")
        self.assertRow("Designer settings", "FAIL", "differs")
        (self.pc.home / ".local/bin/designer.cmd").unlink()
        self.assertRow("Designer launcher", "FAIL", "designer.cmd missing")
        (self.pc.home / ".claude/claude-setup-plugins/designer/agents/designer.md").write_text("old")
        self.assertRow("Designer plugin copy", "FAIL", "agents/designer.md")
        self.installed()
        self.assertEqual(self.rows(), rows)

    def test_a_file_the_designer_no_longer_has_goes_once_the_designer_is_on(self):
        self.installed()
        old = self.pc.home / ".claude/designer-settings.json"
        module = self.pc.clone / "installer/parts/designer.py"
        module.write_text(module.read_text("utf-8").replace('"designer-settings.json"', '"renamed.json"'), "utf-8")
        self.installed("--no-designer")
        self.assertRow("Dropped files", "ok")  # turned off, it keeps what it has (#554)
        self.assertTrue(old.exists())
        self.pc.choose(designer=True)
        self.assertRow("Dropped files", "FAIL", "~/.claude/designer-settings.json")
        self.installed()
        self.assertFalse(old.exists())
        self.assertTrue(old.with_name("renamed.json").exists())
        self.assertEqual(len([*(self.pc.home / ".claude/backups").glob("*/.claude/designer-settings.json")]), 1)

    def test_the_taste_notes_have_a_folder_in_the_synced_folder(self):
        notes = self.pc.home / "Synced/designer"
        self.assertRow("Taste notes folder", "FAIL", "not there")
        self.installed()
        self.assertTrue(notes.is_dir())
        self.assertIn("~/Synced/designer", self.assertRow("Taste notes folder", "ok")["expected"])
        (notes / "taste.md").write_text("mine")
        self.installed()
        self.assertEqual((notes / "taste.md").read_text(), "mine")

    def test_without_a_synced_folder_the_designer_works_and_the_row_says_there_are_no_notes(self):
        self.pc.choose(syncedFolder=None)
        self.installed()
        self.assertRow("Taste notes folder", "kept", "no synced folder")
        self.assertRow("Designer plugin copy", "ok")

    def test_a_synced_folder_that_cannot_be_made_costs_the_notes_alone(self):
        self.pc.choose(syncedFolder=str(self.pc.home / "gone/Synced"))
        ran = self.pc.install()
        self.assertEqual(ran.code, 1)
        self.assertRegex(ran.out, "(?m)^  - Designer: the taste notes: ~/gone/Synced cannot be made")
        self.assertEqual([name for name, row in self.rows().items() if row["status"] == "FAIL"], ["Taste notes folder"])


@unittest.skipUnless(WINDOWS, "the designer is supported on Windows alone so far")
class ChoiceTest(RowsBase):
    def setUp(self):
        super().setUp()
        self.pc.choose(designer=False)
        self.settings = self.pc.home / ".claude/designer-settings.json"

    def test_without_the_choice_there_is_nothing_of_the_designers(self):
        self.installed()
        self.assertEqual([path for path in self.pc.home.rglob("*") if "design" in path.name.lower()], [])
        self.assertEqual([name for name in self.rows() if "design" in name.lower() or "taste" in name.lower()], [])
        self.assertEqual([args for args in self.pc.calls("claude") if "design" in " ".join(args)], [])

    def test_the_old_installers_files_are_the_setups_on_a_pc_that_turns_the_designer_on_after_it_moved(self):
        self.pc.put(".claude/claude-setup-state.json", json.dumps({"repo": "C:\\dev\\claude-setup"}))
        self.settings.write_text("an older version")
        for _ in range(2):  # the move, and a run after it
            self.installed()
        self.assertEqual(self.settings.read_text(), "an older version")
        self.installed("--designer")
        self.assertRow("Designer settings", "ok")
        [backup] = (self.pc.home / ".claude/backups").rglob("designer-settings.json")
        self.assertEqual(backup.read_text(), "an older version")

    def test_a_file_of_the_persons_stops_the_run_that_turns_it_on_where_the_old_installer_never_ran(self):
        self.installed()
        self.settings.write_text("mine")
        ran = self.pc.install("--designer")
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        self.assertIn("  ~/.claude/designer-settings.json\n", ran.err)
        self.assertEqual(self.settings.read_text(), "mine")


@unittest.skipIf(WINDOWS, "the designer is supported on Windows")
class NotSupportedTest(DesignerBase):
    def test_the_choice_gets_one_line_and_installs_nothing(self):
        self.pc.choose(designer=False)
        self.installed()
        before, calls = self.pc.snapshot(), len(self.pc.calls("claude"))
        ran = self.pc.install("--designer")
        self.assertEqual(ran.code, 0, ran)
        [line] = [line for line in ran.out.splitlines() if "designer" in line.lower() and not line.startswith("==>")]
        self.assertIn("not supported on this system yet", line)
        after = self.pc.snapshot()
        changed = {path for path in {**before, **after} if before.get(path) != after.get(path)}
        self.assertLessEqual({str(path).rpartition("/")[2] for path in changed},
                             {"claude-setup.json", "claude-setup-state.json"})
        self.assertEqual([args for args in self.pc.calls("claude")[calls:] if "design" in " ".join(args)], [])
        self.assertEqual([row for row in self.pc.checked()["rows"] if "design" in str(row).lower()], [])


LOGO, FRONTEND = "logo-design@logo-design-skill", "frontend-design@claude-plugins-official"
# Ends the installer, as a power cut would, right after a command of its with this word among the arguments is done.
AFTER = """
import os, subprocess
real = subprocess.Popen.communicate
def communicate(self, *args, **how):
    done = real(self, *args, **how)
    if isinstance(self.args, list) and %r in self.args:
        os._exit(9)
    return done
subprocess.Popen.communicate = communicate
"""
# The same, right after its n-th rename of a checkout.
AT_RENAME = """
import os
real, seen = os.rename, []
def rename(old, new, **how):
    real(old, new, **how)
    if 'designer-tools' in str(old):
        seen.append(old)
        if len(seen) == %d:
            os._exit(9)
os.rename = rename
"""


@unittest.skipUnless(WINDOWS, "the designer is supported on Windows alone so far")
class PluginsTest(RowsBase):
    """The third-party plugins: logo-design from a checkout at the commit that was read, and frontend-design."""

    def setUp(self):
        super().setUp()
        self.checkout = self.pc.home / "AppData/Local/designer-tools/logo-design-skill"
        self.add = "marketplace add %s --scope user" % self.checkout

    def changes(self):
        """The calls so far that change something, each as the person would type it after `claude plugin`."""
        return [" ".join(args[1:]) for args in self.pc.calls("claude") if "list" not in args]

    def held(self, name):
        return json.loads((self.pc.home / ".claude" / name).read_text("utf-8"))

    def assertPinned(self, text="read"):
        """Both are installed and off, logo-design from its checkout, which is at the commit with this text."""
        self.assertEqual((self.checkout / "skills/logo-design/SKILL.md").read_text(), text + "\n")
        self.assertEqual([path.name for path in self.checkout.parent.iterdir()], ["logo-design-skill"])
        self.assertEqual(self.held("plugins/known_marketplaces.json")["logo-design-skill"]["source"],
                         {"source": "directory", "path": str(self.checkout)})
        self.assertEqual(self.held("settings.json")["enabledPlugins"], {LOGO: False, FRONTEND: False})
        self.assertEqual({*self.held("plugins/installed_plugins.json")["plugins"]}, {LOGO, FRONTEND})
        rows = self.rows()
        for name in ("logo-design checkout", "logo-design plugin", "frontend-design plugin"):
            self.assertEqual(rows[name]["status"], "ok", rows[name])

    def test_both_are_installed_and_off_and_a_second_run_changes_nothing(self):
        for name in ("logo-design checkout", "logo-design plugin", "frontend-design plugin"):
            self.assertRow(name, "FAIL")
        self.installed()
        self.assertEqual(self.changes(), [
            self.add, "install %s --scope user" % LOGO, "disable %s --scope user" % LOGO,
            "marketplace add anthropics/claude-plugins-official --scope user", "install %s --scope user" % FRONTEND,
            "disable %s --scope user" % FRONTEND])
        self.assertPinned()
        before = self.pc.snapshot()
        self.installed()
        self.assertUnchanged(before)

    def test_one_that_is_on_fails_its_row_and_is_turned_off_whoever_installed_it(self):
        # As install.ps1 does: on, it would cost every session its context.
        self.installed()
        settings = self.held("settings.json")
        self.pc.put(".claude/settings.json", json.dumps({**settings, "enabledPlugins": {LOGO: True, FRONTEND: True}}))
        self.pc.put(".claude/claude-setup-state.json", json.dumps({**self.held("claude-setup-state.json"), "parts": {}}))
        self.assertRow("logo-design plugin", "FAIL", "installed and on")
        self.assertRow("frontend-design plugin", "FAIL", "installed and on")
        self.installed()
        self.assertPinned()

    def test_logo_design_from_anywhere_else_is_taken_off_before_the_one_read_is_installed(self):
        self.installed()
        self.pc.put(".claude/plugins/known_marketplaces.json", json.dumps({**self.held("plugins/known_marketplaces.json"),
                    "logo-design-skill": {"source": {"source": "github", "repo": "kaankiziltug/logo-design-skill"}}}))
        self.assertRow("logo-design checkout", "FAIL", "kaankiziltug/logo-design-skill")
        done = len(self.changes())
        self.installed()
        self.assertEqual(self.changes()[done:], ["uninstall %s --scope user" % LOGO, self.add,
                                                 "install %s --scope user" % LOGO, "disable %s --scope user" % LOGO])
        self.assertPinned()

    def test_a_new_pin_replaces_the_checkout_and_the_plugin(self):
        first = self.pc.git("rev-parse", "main~2", at=share.github(self.pc))
        share.repin(self.pc, first)
        self.installed()
        self.assertEqual((self.checkout / "skills/logo-design/SKILL.md").read_text(), "first\n")
        share.repin(self.pc, share.pin(self.pc))
        self.assertRow("logo-design checkout", "FAIL", "at " + first[:7])
        done = len(self.changes())
        self.installed()
        self.assertEqual(self.changes()[done:], ["%s %s --scope user" % (what, LOGO) for what in (
            "uninstall", "install", "disable")])
        self.assertPinned()

    def test_a_run_cut_off_anywhere_is_finished_by_the_next(self):
        self.pc.patch(AFTER % "add")
        self.assertEqual(self.pc.install().code, 9)
        self.pc.unpatch()
        self.installed()
        self.assertPinned()
        # Each time to another commit than the last, so that the checkout and the plugin have to be replaced.
        for i, patch in enumerate((AFTER % "clone", AFTER % "checkout", AFTER % "uninstall", AT_RENAME % 1, AT_RENAME % 2,
                                   AFTER % "install", AFTER % "disable")):
            with self.subTest(patch):
                text, commit = (("first", "main~2"), ("read", "main~1"))[i % 2]
                share.repin(self.pc, self.pc.git("rev-parse", commit, at=share.github(self.pc)))
                self.pc.patch(patch)
                self.assertEqual(self.pc.install().code, 9)
                self.pc.unpatch()
                self.installed()
                self.assertPinned(text)

    def test_python_leaving_its_cache_there_is_no_change(self):
        # Claude Code reads the plugin from the checkout itself (2.1.357), and its scripts import each other.
        self.installed()
        self.pc.put("skills/logo-design/scripts/__pycache__/svglib.cpython-313.pyc", "x", under=self.checkout)
        self.assertRow("logo-design checkout", "ok")
        self.installed()

    def test_a_checkout_that_is_not_as_the_commit_has_it_is_left_alone_and_nothing_installed_from_it(self):
        def changed():
            self.pc.git("clone", "-q", share.URL, str(self.checkout))
            self.pc.git("checkout", "-q", "--detach", share.pin(self.pc), at=self.checkout)
            self.pc.put("skills/logo-design/SKILL.md", "mine\n", under=self.checkout)

        def added():
            self.pc.git("checkout", "-q", "--", ".", at=self.checkout)
            (self.checkout / ".git/info/exclude").write_text("*.log\n")
            self.pc.put("skills/mine.log", "ignored by git, and read by Claude Code all the same", under=self.checkout)

        def no_checkout():
            self.checkout.rename(self.checkout.with_name("away"))
            self.pc.put("mine.txt", "mine", under=self.checkout)

        for make, said in ((changed, "skills/logo-design/SKILL.md"), (added, "skills/mine.log"),
                           (no_checkout, "is no git checkout")):
            with self.subTest(make.__name__):
                make()
                before = {path: path.read_bytes() for path in self.checkout.rglob("*") if path.is_file()}
                ran = self.pc.install()
                self.assertEqual(ran.code, 1)
                self.assertRegex(ran.out, "(?m)^  - Designer: logo-design's checkout: .*" + said)
                self.assertEqual({path: path.read_bytes() for path in self.checkout.rglob("*") if path.is_file()}, before)
                self.assertNotIn(LOGO, self.held("plugins/installed_plugins.json")["plugins"])
                self.assertIn("move", self.assertRow("logo-design checkout", "FAIL", said)["repair"])
                self.assertRow("frontend-design plugin", "ok")

    def test_with_no_network_the_rest_goes_on(self):
        github = share.github(self.pc)
        github.rename(github.with_name("offline"))
        ran = self.pc.install()
        self.assertEqual(ran.code, 1)
        self.assertRegex(ran.out, "(?m)^  - Designer: logo-design's checkout: git .*clone")
        self.assertRow("logo-design checkout", "FAIL", "missing")
        self.assertRow("frontend-design plugin", "ok")
        github.with_name("offline").rename(github)
        self.installed()
        self.assertPinned()


if __name__ == "__main__":
    unittest.main()
