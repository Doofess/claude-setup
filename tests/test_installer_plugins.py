"""The plugins the new installer puts on a PC (#527, spec #512), at its command line: Matt Pocock's, better-tui, and what
installer/plugins.py gives the parts that install others. The scratch PC is tests/installer_harness.py's, and its
`claude plugin` tests/installer_plugin_cli.py's."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import installer_plugin_cli
from installer_harness import WINDOWS, InstallerTest
from installer_plugin_cli import BETTER_TUI, MATT


class PluginTest(InstallerTest):
    def held(self, name):
        """What a JSON file of ~/.claude holds; nothing where it is missing."""
        path = self.pc.home / ".claude" / name
        return json.loads(path.read_text("utf-8")) if path.exists() else {}

    def switches(self):
        return self.held("settings.json").get("enabledPlugins", {})

    def changes(self):
        """The calls so far that change something, each as the person would type it after `claude plugin`."""
        return [" ".join(args[1:]) for args in self.pc.calls("claude") if "list" not in args]

    def installed(self, *args):
        """An install that went well."""
        ran = self.pc.install(*args)
        self.assertEqual(ran.code, 0, ran)
        return ran


class MattTest(PluginTest):
    PARTS = ("matt_plugin",)
    ROW = "Matt Pocock plugin"

    def test_a_new_pc_gets_him_on_at_user_level(self):
        self.installed()
        self.assertEqual(self.changes(), ["marketplace add anthropics/claude-plugins-official --scope user",
                                          "install %s --scope user" % MATT])
        self.assertEqual(self.switches(), {MATT: True})
        self.assertEqual(self.pc.row(self.ROW), {"name": self.ROW, "expected": MATT + " installed and on at user scope",
                                                 "actual": "installed and on at user scope", "status": "ok"})

    def test_a_second_run_leaves_him_as_he_is(self):
        self.installed()
        before, changes = self.pc.snapshot(), self.changes()
        self.installed()
        self.assertEqual(self.changes(), changes)
        self.assertUnchanged(before)

    def test_off_fails_the_row_and_the_next_run_turns_him_on(self):
        self.installed()
        self.pc.put(".claude/settings.json", json.dumps({"enabledPlugins": {MATT: False, "mine@x": False}}))
        row = self.pc.row(self.ROW)
        self.assertEqual((row["actual"], row["status"]), ("installed and off at user scope", "FAIL"))
        done = len(self.changes())
        self.installed()
        self.assertEqual(self.changes()[done:], ["enable %s --scope user" % MATT])
        self.assertEqual(self.switches(), {MATT: True, "mine@x": False})

    def test_a_marketplace_the_pc_knows_stays_as_it_is(self):
        known = {"claude-plugins-official": {"source": {"source": "github", "repo": "me/fork"}}}
        self.pc.put(".claude/plugins/known_marketplaces.json", json.dumps(known))
        self.installed()
        self.assertEqual(self.changes(), ["install %s --scope user" % MATT])
        self.assertEqual(self.held("plugins/known_marketplaces.json"), known)

    def test_a_project_the_installer_runs_in_has_no_say(self):
        # The list gives a project's own switch where it runs in one; the installer here runs in this folder.
        self.pc.put(".claude/settings.json", json.dumps({"enabledPlugins": {MATT: False}}), under=self.pc.folder)
        self.installed()
        done = len(self.changes())
        self.installed()
        self.assertEqual((self.changes()[done:], self.pc.row(self.ROW)["status"]), ([], "ok"))

    def lists(self, *entries):
        """Have the list say this of him alone: one entry for each, beside the id."""
        self.pc.answer("claude", ["plugin", "list"], "print(%r)" % json.dumps([{"id": MATT, **one} for one in entries]))

    def test_one_that_does_not_load_fails_the_row_and_is_not_installed_again(self):
        self.installed()
        self.lists({"scope": "user", "enabled": True, "errors": ["Plugin failed to load: bad hooks.json"],
                    "errorDetails": [{"type": "generic-error"}]})
        row = self.pc.row(self.ROW)
        self.assertEqual((row["actual"], row["status"]),
                         ("installed and on at user scope: Plugin failed to load: bad hooks.json", "FAIL"))
        self.assertIn("/plugin", row["repair"])  # as another install leaves it so
        done = len(self.changes())
        self.assertEqual(self.pc.install().code, 1)
        self.assertEqual(self.changes()[done:], [])

    def test_one_listed_without_its_files_or_for_a_project_alone_is_missing(self):
        for entry in ({"scope": "user", "enabled": True, "errors": ["not in the cache"],
                       "errorDetails": [{"type": "plugin-cache-miss"}]},
                      {"scope": "user", "enabled": True, "errors": ["it isn't installed"],
                       "errorDetails": [{"type": "plugin-not-installed"}]},
                      {"scope": "project", "enabled": True, "projectPath": str(self.pc.projects)}):
            with self.subTest(entry):
                self.lists(entry)
                row = self.pc.row(self.ROW)
                self.assertEqual((row["actual"], row["status"]), ("not installed at user scope", "FAIL"))
                done = len(self.changes())
                self.pc.install()
                self.assertIn("install %s --scope user" % MATT, self.changes()[done:])

    def test_a_list_that_cannot_be_read_fails_the_row_and_changes_nothing(self):
        for body, why in (("sys.exit('broken')", "claude plugin list --json: broken"),
                          ("print('no list')", "claude plugin list --json printed no readable list"),
                          ("print('{}')", "claude plugin list --json printed no readable list")):
            with self.subTest(body):
                self.pc.put(".claude.json", "{}")  # Claude Code has started here
                self.pc.answer("claude", ["plugin", "list"], body)
                row = self.pc.row(self.ROW)
                self.assertEqual((row["name"], row["actual"], row["status"]), (self.ROW, "unreadable: " + why, "FAIL"))
                self.assertIn("claude plugin list --json", row["repair"])
                ran = self.pc.install()
                self.assertEqual(ran.code, 1, ran)
                self.assertIn("  - %s: %s\n" % (self.ROW, why), ran.out)
                self.assertEqual(self.changes(), [])

    def test_a_pc_without_claude_code_is_told_so(self):
        os.remove(self.pc.bin / ("claude.cmd" if WINDOWS else "claude"))
        self.assertIn("  - %s: claude not found on PATH\n" % self.ROW, self.pc.install().out)
        row = self.pc.row(self.ROW)
        self.assertEqual((row["actual"], row["status"]), ("unreadable: claude not found on PATH", "FAIL"))
        self.assertIn("Claude Code", row["repair"])

    def test_an_install_is_recorded_before_it_runs_and_one_that_was_there_is_not(self):
        self.pc.answer("claude", ["plugin", "install"], "sys.exit('cut off')")
        self.assertEqual(self.pc.install().code, 1)
        self.assertEqual(self.held("claude-setup-state.json")["parts"], {"matt_plugin": {"plugins": [MATT]}})
        other = self.pc = self.make_pc(self.PARTS)
        other.put(".claude/plugins/installed_plugins.json", json.dumps({"plugins": {MATT: [{"scope": "user"}]}}))
        self.installed()  # it only turned him on
        self.assertEqual(self.switches(), {MATT: True})
        self.assertNotIn("parts", self.held("claude-setup-state.json"))

    def test_what_claude_code_rewrites_is_copied_first(self):
        files = {".claude/settings.json": '{"model": "mine"}\n',
                 ".claude/plugins/known_marketplaces.json": "{}\n",
                 ".claude/plugins/installed_plugins.json": '{"plugins": {}}\n'}
        for name, text in files.items():
            self.pc.put(name, text)
        self.installed()
        [backup] = (self.pc.home / ".claude/backups").iterdir()
        self.assertEqual({name: (backup / name).read_text("utf-8") for name in files}, files)
        self.assertEqual(self.held("settings.json")["model"], "mine")

    def test_a_check_does_not_start_a_claude_code_that_never_ran_here(self):
        # Why: its first start in a home writes files of its own there.
        before = self.pc.snapshot()
        self.assertEqual(self.pc.row(self.ROW)["actual"], "not installed at user scope")
        self.assertUnchanged(before)
        self.assertEqual(self.pc.calls("claude"), [])


class BetterTuiTest(PluginTest):
    """better-tui, on a PC whose person chose it."""

    PARTS = ("better_tui", "matt_plugin")
    ROW = "better-tui"

    def of_it(self):
        """The changes so far that are about it or its marketplace."""
        return [one for one in self.changes() if "better-tui" in one or "rotemgrinhut" in one]

    def rows(self):
        return {row["name"]: row["status"] for row in self.pc.checked()["rows"]}

    def test_the_person_who_chooses_it_gets_it_from_its_own_marketplace(self):
        self.pc.choose(betterTui=False)
        self.installed("--better-tui")
        self.assertEqual(self.of_it(), ["marketplace add Doofess/better-tui --scope user",
                                        "install %s --scope user" % BETTER_TUI])
        self.assertEqual(self.pc.choices()["betterTui"], True)
        self.assertEqual(self.pc.row(self.ROW), {"name": self.ROW, "expected": BETTER_TUI + " installed at user scope",
                                                 "actual": "installed and on at user scope", "status": "ok"})

    def test_a_later_run_leaves_it_as_the_person_has_it(self):
        self.installed()
        done = len(self.changes())
        for on, status in ((True, "ok"), (False, "kept")):
            with self.subTest(on=on):
                self.pc.put(".claude/settings.json", json.dumps({"enabledPlugins": {MATT: True, BETTER_TUI: on}}))
                before = self.pc.snapshot()
                self.installed()
                self.assertEqual(self.changes()[done:], [])
                self.assertUnchanged(before)
                self.assertEqual(self.rows()[self.ROW], status)

    def test_chosen_and_missing_fails_its_row(self):
        row = self.pc.row(self.ROW)
        self.assertEqual((row["actual"], row["status"]), ("not installed at user scope", "FAIL"))

    def asks_for(self, wanted, have, on=True, **said):
        """Its row where the installed one's own manifest has this range and the PC this Claude Code; said is what the
        list says of it besides."""
        self.pc.put(".claude.json", "{}")  # Claude Code has started here
        manifest = {"name": "better-tui", **({"engines": {"claude-code": wanted}} if wanted else {})}
        folder = self.pc.put("installed/.claude-plugin/plugin.json", json.dumps(manifest)).parent.parent
        entry = {"id": BETTER_TUI, "scope": "user", "enabled": on, "installPath": str(folder), **said}
        self.pc.answer("claude", ["plugin", "list"], "print(%r)" % json.dumps([entry]))
        self.pc.answer("claude", ["--version"], "print('%s (Claude Code)')" % have)
        return self.pc.row(self.ROW)

    def test_a_claude_code_older_than_it_asks_for_fails_its_row(self):
        # What the list says of such a one (2.1.358), which alone would send the person to /plugin.
        why = 'Plugin "better-tui" not loaded: needs Claude Code >=2.1.353, this is 2.1.352. Run `claude update`'
        row = self.asks_for(">=2.1.353", "2.1.352", errors=[why],
                            errorDetails=[{"type": "engine-range-unsatisfied", "plugin": "better-tui"}])
        self.assertEqual(row, {
            "name": self.ROW, "expected": BETTER_TUI + " installed at user scope", "status": "FAIL",
            "actual": "installed and on at user scope, asks for Claude Code 2.1.353 or later, this is 2.1.352",
            "repair": "run claude update, then restart Claude Code"})

    def test_one_the_person_turned_off_stays_theirs_and_says_what_it_asks_for(self):
        row = self.asks_for(">=2.1.353", "2.1.352", on=False)  # the list says nothing of it then (2.1.358)
        self.assertEqual((row["actual"], row["status"]), (
            "installed and off at user scope, asks for Claude Code 2.1.353 or later, this is 2.1.352", "kept"))

    def refused(self, have, why, source="./plugin"):
        """The PC knows its marketplace, whose copy on disk is as Claude Code clones it, and an install of it fails."""
        market = self.pc.put("market/.claude-plugin/marketplace.json", json.dumps(
            {"name": "rotemgrinhut", "plugins": [{"name": "better-tui", "source": source}]})).parent.parent
        self.pc.put("market/plugin/.claude-plugin/plugin.json", json.dumps({"engines": {"claude-code": ">=2.1.353"}}))
        self.pc.answer("claude", ["plugin", "marketplace", "list"], "print(%r)" % json.dumps(
            [{"name": "rotemgrinhut", "source": "github", "repo": "Doofess/better-tui", "installLocation": str(market)}]))
        self.pc.answer("claude", ["plugin", "install", BETTER_TUI], "sys.exit(%r)" % why)
        self.pc.answer("claude", ["--version"], "print('%s (Claude Code)')" % have)
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        return ran, self.pc.row(self.ROW)

    def test_a_new_install_on_a_claude_code_too_old_for_it_says_to_update_that(self):
        # Word for word what 2.1.356 to 2.1.358 say, but for the versions.
        why = ('Failed to install plugin "better-tui@rotemgrinhut": "better-tui" was not installed: it needs Claude Code '
               ">=2.1.353, this is 2.1.352. Run `claude update`.")
        ran, row = self.refused("2.1.352", why)
        update = "run claude update, then restart Claude Code"
        old = "asks for Claude Code 2.1.353 or later, this is 2.1.352"
        self.assertIn("  - better-tui: %s: %s (claude plugin install %s --scope user: %s)\n" % (
            old, update, BETTER_TUI, why), ran.out)
        self.assertIn("\nTo repair better-tui: %s\n" % update, ran.out)
        self.assertEqual((row["actual"], row["status"], row["repair"]), (
            "not installed at user scope, " + old, "FAIL", update))

    def test_a_new_install_that_fails_otherwise_says_only_why_and_to_run_the_installer(self):
        # The second: a marketplace that has it from a repository of its own has no copy to read what it asks for from.
        for have, source in (("2.1.353", "./plugin"), ("2.1.352", {"source": "github", "repo": "Doofess/better-tui"})):
            with self.subTest(have=have, source=source):
                ran, row = self.refused(have, "offline", source)
                self.assertIn("  - better-tui: claude plugin install %s --scope user: offline\n" % BETTER_TUI, ran.out)
                self.assertEqual((row["actual"], row["status"]), ("not installed at user scope", "FAIL"))
                self.assertIn("install.py", row["repair"])

    def test_a_claude_code_as_new_as_it_asks_for_passes(self):
        for wanted, have in ((">=2.1.353", "2.1.353"), (">=2.1.353", "2.1.1000"), (">=2.1.353", "2.2.0"),
                             (">= 2.1", "2.1.346")):
            with self.subTest(wanted=wanted, have=have):
                row = self.asks_for(wanted, have)
                self.assertEqual((row["actual"], row["status"]), ("installed and on at user scope", "ok"))

    def test_what_else_keeps_it_from_loading_is_still_for_plugin_to_say(self):
        row = self.asks_for(">=2.1.353", "2.1.353", errors=["bad hooks.json"], errorDetails=[{"type": "generic-error"}])
        self.assertEqual((row["actual"], row["status"]), ("installed and on at user scope: bad hooks.json", "FAIL"))
        self.assertIn("/plugin", row["repair"])

    def test_where_either_version_cannot_be_told_its_row_is_as_the_list_has_it(self):
        for wanted, have in ((None, "2.1.352"), ("latest", "2.1.352"), (353, "2.1.352"), (">=2.1.353", "?")):
            with self.subTest(wanted=wanted, have=have):
                self.assertEqual(self.asks_for(wanted, have)["status"], "ok")
        self.pc.answer("claude", ["--version"], "sys.exit(1)")
        self.assertEqual(self.pc.row(self.ROW)["status"], "ok")
        self.pc.put("installed/.claude-plugin/plugin.json", "{")
        self.assertEqual(self.pc.row(self.ROW)["status"], "ok")

    def test_turned_off_it_is_neither_asked_about_checked_nor_removed(self):
        self.installed()
        held, done = self.held("plugins/installed_plugins.json"), len(self.changes())
        self.assertIn(BETTER_TUI, held["plugins"])
        ran = self.installed("--no-better-tui")
        self.assertNotIn("better-tui", ran.out)
        self.assertEqual(self.changes()[done:], [])
        self.assertEqual(self.held("plugins/installed_plugins.json"), held)
        self.assertEqual(self.switches(), {MATT: True, BETTER_TUI: True})
        self.assertEqual(self.rows(), {"Per-PC config": "ok", "Matt Pocock plugin": "ok"})
        self.pc.put(".claude/plugins/installed_plugins.json", json.dumps({"plugins": {MATT: [{"scope": "user"}]}}))
        self.installed()  # the person took it off, and no later run asks or puts it back
        self.assertEqual(self.changes()[done:], [])

    def test_the_choice_is_the_persons_to_make(self):
        self.pc.never_chose()
        ran = self.pc.install("--projects-folder", str(self.pc.projects))
        self.assertEqual((ran.code, self.pc.calls("claude")), (1, []), ran)
        self.assertRegex(ran.err, "(?m)^  --better-tui or --no-better-tui  .*better-tui")
        ran = self.pc.install("--projects-folder", str(self.pc.projects), typed=[""])  # Enter alone is no yes
        self.assertEqual((ran.code, self.pc.choices()["betterTui"], self.of_it()), (0, False, []), ran)

    def test_one_plugin_that_fails_does_not_cost_the_other(self):
        for failing, other in ((MATT, BETTER_TUI), (BETTER_TUI, MATT)):
            with self.subTest(failing):
                self.pc = self.make_pc(self.PARTS)
                self.pc.answer("claude", ["plugin", "install", failing], "sys.exit('offline')")
                ran = self.pc.install()
                self.assertEqual((ran.code, self.switches()), (1, {other: True}), ran)
                self.assertRegex(ran.out, "(?m)^  - .*claude plugin install %s --scope user: offline$" % failing)


class SharedTest(PluginTest):
    """What installer/plugins.py gives a part whose plugin is to be there but off at user level, as a lead's and the
    designer's are, turned on by a file of their own: a part of that kind, with Matt's plugin standing in for one."""

    PART = """
from .. import plugins
from ..part import Part
from ..report import FAIL, OK

PLUGIN = plugins.Plugin("%s", "anthropics/claude-plugins-official")


class Quiet(Part):
    name = "Quiet plugin"

    def install(self, run):
        state = plugins.find(run, PLUGIN).state
        if state == plugins.MISSING:
            plugins.install(run, self, PLUGIN)
            state = plugins.ON
        if state == plugins.ON and PLUGIN.id in run.noted(self).get("plugins", ()):
            plugins.switch(run, PLUGIN, on=False)

    def rows(self, run):
        return [plugins.row(run, self.name, PLUGIN, "installed and off", on=FAIL, off=OK)]


PART = Quiet()
""" % MATT

    def setUp(self):
        super().setUp()
        installer_plugin_cli.answer(self.pc)
        self.pc.put("installer/parts/quiet.py", self.PART, under=self.pc.clone)

    def test_it_is_installed_then_turned_off_and_stays_so(self):
        self.installed()
        self.assertEqual(self.changes()[1:], ["install %s --scope user" % MATT, "disable %s --scope user" % MATT])
        self.assertEqual(self.pc.row("Quiet plugin"), {
            "name": "Quiet plugin", "expected": MATT + " installed and off at user scope",
            "actual": "installed and off at user scope", "status": "ok"})
        before = self.pc.snapshot()
        self.installed()
        self.assertUnchanged(before)

    def test_a_run_cut_off_before_it_was_off_is_finished_by_the_next(self):
        self.pc.answer("claude", ["plugin", "disable"], "sys.exit('cut off')")
        self.assertEqual(self.pc.install().code, 1)
        self.assertEqual((self.switches(), self.pc.row("Quiet plugin")["status"]), ({MATT: True}, "FAIL"))
        self.pc.fake("claude")  # takes away the answer that failed
        installer_plugin_cli.answer(self.pc)
        self.installed()
        self.assertEqual(self.switches(), {MATT: False})

    def test_one_the_person_installed_is_known_from_the_setups_own(self):
        self.pc.put(".claude/plugins/installed_plugins.json", json.dumps({"plugins": {MATT: [{"scope": "user"}]}}))
        self.pc.put(".claude/settings.json", json.dumps({"enabledPlugins": {MATT: True}}))
        self.pc.install()
        self.assertEqual((self.changes(), self.switches()), ([], {MATT: True}))


class ClaudeOffPathTest(PluginTest):
    """A new PC, where Claude Code's own installer has just run: claude is in ~/.local/bin, and the terminal the setup is
    installed from does not find it (#524, #543)."""

    PARTS = ("matt_plugin", "better_tui")

    def setUp(self):
        super().setUp()
        self.pc.off_path("claude")

    def test_the_first_run_installs_the_plugins(self):
        self.installed()
        self.assertEqual(self.switches(), {MATT: True, BETTER_TUI: True})
        self.assertEqual({row["name"]: row["status"] for row in self.pc.checked()["rows"]},
                         {"Per-PC config": "ok", "Matt Pocock plugin": "ok", "better-tui": "ok"})
        before, changes = self.pc.snapshot(), self.changes()
        self.installed()
        self.assertEqual(self.changes(), changes)
        self.assertUnchanged(before)

    def test_a_check_does_not_start_one_that_never_ran_here(self):
        before = self.pc.snapshot()
        self.assertEqual(self.pc.row("Matt Pocock plugin")["actual"], "not installed at user scope")
        self.assertUnchanged(before)
        self.assertEqual(self.pc.calls("claude"), [])


if __name__ == "__main__":
    unittest.main()
