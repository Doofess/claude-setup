"""The new installer's settings part (#524, spec #512) at its command line: the template merged into the person's
~/.claude/settings.json, the rows that read it, and the language-server recommendation in Claude Code's own
~/.claude.json."""
import json
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from installer_harness import ROOT, WINDOWS, InstallerTest

TEMPLATE = json.loads((ROOT / "settings.json").read_text("utf-8"))
OPUS = {"effortLevel": "high", "autoCompactWindow": 400000}


class SettingsTest(InstallerTest):
    PARTS = ("settings",)

    def setUp(self):
        super().setUp()
        self.path = self.pc.home / ".claude/settings.json"

    def put(self, settings):
        """The person's settings file, holding this; a text as it is."""
        self.pc.put(".claude/settings.json", settings if isinstance(settings, str) else json.dumps(settings))

    def held(self):
        return json.loads(self.path.read_text("utf-8"))

    def ship(self, **changes):
        """The clone's next version, whose template has these keys changed."""
        self.pc.put("settings.json", json.dumps({**TEMPLATE, **changes}), under=self.pc.clone)
        self.pc.commit()

    def install(self, code=0):
        ran = self.pc.install()
        self.assertEqual(ran.code, code, ran)
        return ran


class RefusalTest(SettingsTest):
    """A settings file the merge could spoil stops the run, whatever else it would have installed."""

    PARTS = ("rules", "settings")

    def assertRefused(self, *said):
        before = self.pc.snapshot()
        ran = self.pc.install("--replace-existing")
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        for words in (str(self.path), *said):
            self.assertIn(words, ran.err)
        self.assertNotIn("Traceback", ran.err)
        self.assertUnchanged(before)

    def test_a_file_that_cannot_be_read_as_an_object(self):
        # The last is deeper than Python reads; NaN is no JSON, though Python takes it.
        for text in ('{"theme": ', '{"a": 1,}', "{} {}", "[]", "null", '{"a": NaN}', '{"a": %s}' % ("[" * 100000)):
            with self.subTest(text[:20]):
                self.put(text)
                self.assertRefused()

    def test_a_folder_in_its_place(self):
        self.path.mkdir(parents=True)
        self.assertRefused("is a folder, not a file")

    def test_a_merged_key_in_the_wrong_case_names_the_right_one(self):
        self.put({"Env": {"A": "1"}, "env": {}, "ENV": {}, "PERMISSIONS": {"deny": ["Bash"]}, "modelsettings": {},
                  "theme": "dark"})
        self.assertRefused("Env (write env), ENV (write env), PERMISSIONS (write permissions), "
                           "modelsettings (write modelSettings)")

    def test_a_commit_without_a_template_is_named_too(self):
        (self.pc.clone / "settings.json").unlink()
        self.pc.commit()
        ran = self.pc.install()
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        self.assertRegex(ran.err, "settings.json in this clone's commit cannot be read")
        self.assertNotIn("Traceback", ran.err)

    def test_a_blank_file_is_no_settings_yet(self):
        for text in ("", " \r\n\t"):
            self.put(text)
            self.install()
            self.assertEqual(self.held(), TEMPLATE)


class RowTest(SettingsTest):
    """What the table says of the settings on the PC. Each test starts from an installed PC."""

    def setUp(self):
        super().setUp()
        self.install()

    def rows(self):
        return {row["name"]: row for row in self.pc.checked()["rows"]}

    def assertRow(self, name, status, *said):
        row = self.pc.row(name)
        self.assertEqual(row["status"], status, row)
        for words in said:
            self.assertIn(words, row["actual"])
        return row

    def test_the_settings_file(self):
        self.assertRow("Claude Code settings", "ok")
        for text, said in (('{"theme": ', "unreadable: "), ('{"Env": {}}', "Env (write env)")):
            with self.subTest(text):
                self.put(text)
                row = self.assertRow("Claude Code settings", "FAIL", said)
                self.assertIn("put ~/.claude/settings.json right", row["repair"])
        self.path.unlink()
        self.assertIn("run ", self.assertRow("Claude Code settings", "FAIL", "missing")["repair"])

    def test_a_file_that_cannot_be_read_hides_no_other_row(self):
        names = set(self.rows())
        self.put("[]")
        rows = self.rows()
        self.assertEqual(set(rows), names)
        self.assertEqual({name for name, row in rows.items() if row["status"] == "ok"},
                         {"Per-PC config", "Claude Code version"})

    def test_each_claude_ai_sync_switch_that_drifted_is_named_with_what_it_says(self):
        self.assertRow("claude.ai sync", "ok")
        for value, said in ((True, "true"), ("false", '"false"'), (0, "0"), (None, "null")):
            self.put({**TEMPLATE, "syncClaudeAiSkills": value})
            row = self.assertRow("claude.ai sync", "FAIL")
            self.assertEqual((row["expected"], row["actual"]),
                             ("syncClaudeAiPlugins false, syncClaudeAiSkills false", "syncClaudeAiSkills " + said))
        self.put({})
        self.assertEqual(self.assertRow("claude.ai sync", "FAIL")["actual"],
                         "syncClaudeAiPlugins not set, syncClaudeAiSkills not set")
        self.install()
        self.assertRow("claude.ai sync", "ok")

    def test_claude_code_is_new_enough_and_updates_itself(self):
        def claude(version, native=True):
            self.pc.answer("claude", ["--version"], "print('%s (Claude Code)')" % version)
            if native:
                self.pc.put(".local/share/claude/versions/" + version, "")

        # The floor is above 2.1.275, the first version to read the sync switches (#249).
        for version, status in (("2.1.346", "ok"), ("2.2.0", "ok"), ("2.1.345", "FAIL"), ("1.9.999", "FAIL")):
            with self.subTest(version):
                claude(version)
                row = self.assertRow("Claude Code version", status, version)
                self.assertEqual(row["expected"], ">= 2.1.346, native installer")
                if status == "FAIL":
                    self.assertEqual(row["repair"], "run claude update, then restart Claude Code")
        claude("2.1.999", native=False)
        row = self.assertRow("Claude Code version", "FAIL", "2.1.999", "no ~/.local/share/claude/versions/2.1.999")
        self.assertIn("https://code.claude.com/docs/en/setup", row["repair"])
        for body in ("sys.exit(1)", "print('?')"):
            self.pc.answer("claude", ["--version"], body)
            self.assertRow("Claude Code version", "FAIL", "unknown")
        for file in self.pc.bin.glob("claude*"):
            file.unlink()
        self.assertRow("Claude Code version", "FAIL", "claude not found on PATH")

    def model_row(self, status, *said, models=None, env=None, **settings):
        self.put({**TEMPLATE, "modelSettings": {**TEMPLATE["modelSettings"], **(models or {})}, **settings})
        self.pc.env.update(env or {})
        try:
            return self.assertRow("Model settings", status, *said)
        finally:
            for name in env or {}:
                del self.pc.env[name]

    def test_the_templates_settings_apply_to_whichever_model_it_selects(self):
        row = self.assertRow("Model settings", "ok")
        self.assertEqual((row["expected"], row["actual"]), (
            "opus: effortLevel high, autoCompactWindow 400000",
            "opus: effortLevel high, autoCompactWindow 400000, whichever model opus is"))
        self.model_row("ok", models={"claude-opus-5-6": {"effortLevel": "high"}})
        self.model_row("ok", models={"sonnet": {"effortLevel": "low"}, "claude-opus-6": {"autoCompactWindow": "4k"}})

    def test_the_persons_own_model_settings_are_named(self):
        self.model_row("kept", "opus: effortLevel low, autoCompactWindow 400000",
                       models={"opus": {"effortLevel": "low", "autoCompactWindow": 400000}})
        for name in ("claude-opus-5-6", "Claude-Opus-5.6[1m]", "claude-opus-5-5-0"):
            self.model_row("kept", name + " has its own autoCompactWindow 200000",
                           "which model opus is cannot be told from here",
                           models={name: {"effortLevel": "high", "autoCompactWindow": 200000}})
        self.model_row("kept", "claude-opus-5-5 has its own effortLevel low",
                       models={"claude-opus-5-5": {"effortLevel": "low"}})

    def test_what_takes_the_templates_model_or_its_settings_out_of_play_is_named(self):
        self.model_row("kept", "this PC selects sonnet", model="sonnet")
        for name in ("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "CLAUDE_CODE_EFFORT_LEVEL", "ANTHROPIC_MODEL",
                     "ANTHROPIC_DEFAULT_OPUS_MODEL"):
            with self.subTest(name):
                said = name + " is set, so Claude Code may use something else"
                self.model_row("kept", said, env={name: "1"})
                self.put({**TEMPLATE, "env": {**TEMPLATE["env"], name: "1"}})
                self.assertRow("Model settings", "kept", said)
        # An empty one is none, and one in the settings file hides the shell's (2.1.336).
        self.put({**TEMPLATE, "env": {**TEMPLATE["env"], "ANTHROPIC_MODEL": ""}})
        self.pc.env["ANTHROPIC_MODEL"] = "sonnet"
        self.assertRow("Model settings", "ok")

    def test_a_setting_that_is_missing_or_that_claude_code_drops_fails(self):
        for entry, said in (({}, "effortLevel not set, autoCompactWindow not set"),
                            ({"effortLevel": "high", "autoCompactWindow": "400k"}, 'autoCompactWindow "400k", dropped')):
            self.model_row("FAIL", said, models={"opus": entry})
            self.install()
            self.assertRow("Model settings", "ok")
        self.put({key: value for key, value in TEMPLATE.items() if key != "model"})
        self.assertRow("Model settings", "FAIL", "model not set")

    def test_a_template_that_selects_a_model_it_has_no_settings_for_fails(self):
        self.ship(model="fable")
        self.install(code=1)
        row = self.assertRow("Model settings", "FAIL", "the template selects fable and has no settings for it")
        self.assertIn("git pull", row["repair"])


class ClaudeNotOnPathTest(InstallerTest):
    """A PC where Claude Code's own installer has just run: claude is in ~/.local/bin, and the terminal that is open does
    not find it. The row leads to what cures that, and never to a second install of Claude Code (#543)."""

    PARTS = ("lead", "settings")

    def setUp(self):
        super().setUp()
        for file in self.pc.bin.glob("claude*"):
            file.unlink()
        self.claude = self.pc.put(".local/bin/claude" + (".exe" if WINDOWS else ""), "")
        self.claude.chmod(0o755)

    def assertCure(self, cure):
        """The row's repair is this, with the installer's command where cure says %s."""
        row = self.pc.row("Claude Code version")
        self.assertEqual((row["status"], row["actual"]),
                         ("FAIL", "installed in ~/.local/bin, where this terminal does not find it"))
        python = "python" if WINDOWS else "python3"
        self.assertEqual(row["repair"], cure % ('%s "%s"' % (python, self.pc.clone / "install.py")))

    def on(self, system):
        self.pc.patch("import sys\nsys.platform = %r\n" % system)

    @unittest.skipUnless(WINDOWS, "the user's Path is Windows'")
    def test_windows_needs_a_new_terminal_once_the_folder_is_on_the_users_path(self):
        self.assertEqual(self.pc.install().code, 1)  # which puts it there
        self.assertCure("open a new terminal and run %s there")
        (self.pc.folder / "user-path").unlink()
        self.assertCure("run %s, which puts ~/.local/bin on your Path, then open a new terminal and run it again there")

    @unittest.skipIf(WINDOWS, "a login file puts the folder on PATH on Linux and macOS")
    def test_linux_needs_the_next_login_or_a_line_in_the_profile(self):
        self.on("linux")
        self.assertEqual(self.pc.install().code, 1)
        self.assertCure("log out and in again, then run %s")
        self.pc.put(".profile", "")
        self.assertCure('add this line to ~/.profile: export PATH="$HOME/.local/bin:$PATH", then log out and in again, '
                        "then run %s")

    @unittest.skipIf(WINDOWS, "a login file puts the folder on PATH on Linux and macOS")
    def test_macos_needs_the_line_in_the_profile_then_a_new_terminal(self):
        self.on("darwin")
        self.pc.env["SHELL"] = "/bin/zsh"
        self.assertEqual(self.pc.install("--no-shell-profile-line").code, 1)
        self.assertCure('add this line to ~/.zprofile: export PATH="$HOME/.local/bin:$PATH", then open a new terminal and '
                        "run %s there")
        self.assertEqual(self.pc.install("--shell-profile-line").code, 1)
        self.assertCure("open a new terminal and run %s there")

    def test_it_is_at_neither_place(self):
        self.claude.unlink()
        self.pc.install()
        row = self.pc.row("Claude Code version")
        self.assertEqual((row["status"], row["actual"]), ("FAIL", "claude not found on PATH"))
        self.assertIn("install Claude Code with its native installer", row["repair"])


class LanguageServersTest(InstallerTest):
    """The language-server plugin recommendation, off in the file every running session of Claude Code also writes."""

    PARTS = ("language_servers",)
    KEY = "lspRecommendationDisabled"
    ROW = "LSP recommendation"

    def setUp(self):
        super().setUp()
        self.path = self.pc.home / ".claude.json"
        self.lock = self.pc.home / ".claude.json.lock"

    def install(self, code):
        ran = self.pc.install()
        self.assertEqual(ran.code, code, ran)
        self.assertNotIn("Traceback", ran.err)
        return ran

    def test_an_install_turns_it_off_and_touches_nothing_else(self):
        theirs = {"numStartups": 7, "projects": {"C:/x": {"cost": 0.1, "name": "caf\u00e9"}}, "big": 2 ** 70}
        for before in ({}, {self.KEY: False}, {self.KEY: 1}, {self.KEY.lower(): True}):
            with self.subTest(before):
                self.pc.put(".claude.json", json.dumps({**theirs, **before}))
                self.assertEqual(self.pc.row(self.ROW)["status"], "FAIL")
                self.install(0)
                self.assertEqual(json.loads(self.path.read_text("utf-8")), {**theirs, **before, self.KEY: True})
                self.assertIs(json.loads(self.path.read_text("utf-8"))[self.KEY], True)
                self.assertEqual(self.pc.row(self.ROW)["status"], "ok")
                self.assertFalse(self.lock.exists())
        before = self.pc.snapshot()
        self.install(0)
        self.assertUnchanged(before)

    def test_a_pc_where_claude_code_never_ran_gets_no_such_file(self):
        self.path.unlink()
        self.install(1)
        self.assertFalse(self.path.exists())
        row = self.pc.row(self.ROW)
        self.assertEqual((row["status"], row["actual"]), ("FAIL", "no ~/.claude.json"))
        self.assertIn("start claude once, then run ", row["repair"])

    def test_a_file_that_is_no_json_object_is_left_as_it_is(self):
        for text in ("", "[]", '{"a": 1,}', '{"a": 1e999}'):
            with self.subTest(text):
                self.pc.put(".claude.json", text)
                self.install(1)
                self.assertEqual(self.path.read_text("utf-8"), text)
                self.assertFalse(self.lock.exists())
                self.assertEqual(self.pc.row(self.ROW)["status"], "FAIL")

    def test_a_session_that_is_saving_the_file_keeps_it(self):
        self.lock.mkdir()
        later = time.time() + 3600  # it is stale 10 s after the time on it
        os.utime(self.lock, (later, later))
        ran = self.install(1)
        self.assertIn("~/.claude.json.lock stays locked", ran.out)
        self.assertEqual(self.path.read_text("utf-8"), "{}")
        self.assertTrue(self.lock.exists())

    def test_a_lock_a_crash_left_behind_is_taken_over(self):
        self.lock.mkdir()
        os.utime(self.lock, (1, 1))
        self.install(0)
        self.assertEqual(self.pc.row(self.ROW)["status"], "ok")
        self.assertFalse(self.lock.exists())


class MergeTest(SettingsTest):
    """What an install makes of the settings the person has."""

    def test_a_new_pc_gets_the_template(self):
        self.install()
        self.assertEqual(self.held(), TEMPLATE)

    def test_what_the_person_set_and_the_template_does_not_name_stays(self):
        self.put({"theme": "dark", "advisorModel": "opus", "model": "sonnet", "autoCompactWindow": 200000,
                  "env": {"MINE": "caf\u00e9", "CLAUDE_CODE_NATIVE_CURSOR": "0"},
                  "skillOverrides": {"my-skill": "off", "docx": "on"},
                  "permissions": {"defaultMode": "plan", "allow": ["Bash(ls:*)"], "deny": ["Artifact", "Read(./.env)"]}})
        self.install()
        self.assertEqual(self.held(), {
            **TEMPLATE, "theme": "dark", "advisorModel": "opus", "env": {**TEMPLATE["env"], "MINE": "caf\u00e9"},
            "skillOverrides": {**TEMPLATE["skillOverrides"], "my-skill": "off"},
            "permissions": {"defaultMode": "bypassPermissions", "allow": ["Bash(ls:*)"],
                            "deny": ["Artifact", "Read(./.env)", "ArtifactComments", "ArtifactData", "ArtifactCheck"]}})

    def test_what_the_person_set_for_a_model_wins_and_what_they_left_out_is_the_templates(self):
        # The second is the owner's PC of 2026-12-23: Claude Code takes the window from opus there (2.1.357).
        mine = {"opus": {"effortLevel": "low"}, "claude-opus-5-6": {"effortLevel": "high"},
                "claude-opus-5-5": {"maxEffortLevel": "xhigh", "autoCompactWindow": 200000}}
        self.put({"modelSettings": mine})
        for _ in range(2):  # the second run knows what the first wrote
            self.install()
            self.assertEqual(self.held()["modelSettings"], {
                "opus": {**OPUS, "effortLevel": "low"}, "claude-opus-5-6": {"effortLevel": "high"},
                "claude-opus-5-5": {"maxEffortLevel": "xhigh", "effortLevel": "high", "autoCompactWindow": 200000}})

    def test_what_the_setup_set_for_a_model_follows_the_template(self):
        self.put({"modelSettings": {"opus": {"effortLevel": "low"}}})
        self.install()
        self.ship(modelSettings={"opus": {"effortLevel": "medium", "autoCompactWindow": 500000}})
        self.install()
        self.assertEqual(self.held()["modelSettings"]["opus"], {"effortLevel": "low", "autoCompactWindow": 500000})

    def test_a_skill_override_the_template_drops_goes_unless_the_person_changed_it(self):
        fewer = {name: value for name, value in TEMPLATE["skillOverrides"].items() if name not in ("docx", "pdf")}
        self.put({"skillOverrides": {"my-skill": "off"}})
        self.install()
        self.put({**self.held(), "skillOverrides": {**self.held()["skillOverrides"], "pdf": "name-only"}})
        self.ship(skillOverrides=fewer)
        self.install()
        self.assertEqual(self.held()["skillOverrides"], {**fewer, "my-skill": "off", "pdf": "name-only"})
        self.put({**self.held(), "skillOverrides": {**fewer, "docx": "off"}})  # the person's own, later
        self.install()
        self.assertEqual(self.held()["skillOverrides"], {**fewer, "docx": "off"})

    def test_a_skill_override_the_old_installer_wrote_goes_the_same_way(self):
        self.pc.put(".claude/claude-setup-state.json", json.dumps({"repo": "x", "skillOverrides": {"gone": "off"}}))
        self.put({"skillOverrides": {"gone": "off", "my-skill": "off"}})
        self.install()
        self.assertEqual(self.held()["skillOverrides"], {**TEMPLATE["skillOverrides"], "my-skill": "off"})

    def test_a_window_claude_code_drops_is_no_choice_of_the_persons(self):
        # An integer from 100000 to 2^53-1, or "auto", is kept; all else is dropped without a word (2.1.336, probed).
        for window, kept in (("400k", False), (400, False), (None, False), (True, False), (2 ** 53, False),
                             ("auto", True), (100000, True)):
            with self.subTest(window):
                self.put({"modelSettings": {"opus": {"autoCompactWindow": window}}})
                self.install()
                self.assertEqual(self.held()["modelSettings"]["opus"]["autoCompactWindow"], window if kept else 400000)

    def test_a_person_with_claude_ai_skills_here_is_told_where_they_go(self):
        told = ("what Claude Code had synced from claude.ai goes to ~/.claude/skills/.trash and "
                "~/.claude/plugins/.trash at its next start")
        self.assertIn(told, self.install().out)  # the switches are new here
        self.assertNotIn(told, self.install().out)
        self.pc.put(".claude/skills/synced/theirs/SKILL.md", "x")
        self.assertIn(told, self.install().out)

    def test_a_run_with_nothing_to_merge_leaves_the_file_as_it_is_written(self):
        # The person's own layout of the same settings, and no copy of it in ~/.claude/backups.
        self.put(json.dumps(TEMPLATE, indent=4))
        self.install()
        before = self.pc.snapshot()
        self.install()
        self.assertUnchanged(before)
        self.assertEqual(self.path.read_text("utf-8"), json.dumps(TEMPLATE, indent=4))
        self.assertFalse((self.pc.home / ".claude/backups").exists())

    def test_half_a_letter_pair_stays_as_it_was(self):
        self.put('{"mine": "\\ud83d \\ud83d\\ude00"}')
        self.install()
        self.assertEqual(self.held()["mine"], "\ud83d \U0001f600")

    def test_a_switch_that_is_only_like_the_templates_is_set(self):
        self.put({**TEMPLATE, "syncClaudeAiSkills": 0})
        self.install()
        self.assertIs(self.held()["syncClaudeAiSkills"], False)
