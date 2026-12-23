"""The new installer's terminals part (#531, spec #512) at its command line: VS Code's default terminal, Windows Terminal,
the PowerShell profiles and Windows PowerShell's policy. The registry is a fake reg's, and each settings file the scratch
PC's own (tests/installer_parts/terminals.py)."""
import json
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from installer_harness import WINDOWS, InstallerTest
from installer_parts import terminals as share


@unittest.skipUnless(WINDOWS, "Windows Terminal and Windows PowerShell are Windows' own, and VS Code is set there alone")
class TerminalsTest(InstallerTest):
    PARTS = ("terminals",)

    def installed(self, code=0):
        """Install, and what it printed; it must end with code."""
        ran = self.pc.install()
        self.assertEqual(ran.code, code, ran)
        return ran.out

    def statuses(self, *names):
        """The one row's status and what it says is there; of several names a list, by one check."""
        rows = {row["name"]: (row["status"], row["actual"]) for row in self.pc.checked()["rows"]}
        found = [rows.get(name) for name in names]
        return found if len(names) > 1 else found[0]

    def assertBytes(self, rel, expected):
        """The file at rel in the home holds exactly this text."""
        self.assertEqual((self.pc.home / rel).read_bytes().decode("utf-8"), expected)


class CodeTest(TerminalsTest):
    ROW = "VS Code default terminal"

    def test_powershell_7_becomes_its_default_terminal_and_every_other_byte_stays(self):
        before = ('\ufeff// VS Code, "mine" {\r\n{\r\n  "editor.fontSize": 14, // my size, }\r\n  /* "a": 1 */\r\n'
                  '  "a.url": "https://example.com/{", // caf\u00e9\r\n}\r\n// the end\r\n')
        self.pc.put(share.CODE_SETTINGS, before)
        self.assertEqual(self.statuses(self.ROW), ("FAIL", "not set"))
        self.installed()
        self.assertBytes(share.CODE_SETTINGS, before.replace(
            "// caf\u00e9\r\n", '// caf\u00e9\r\n  "terminal.integrated.defaultProfile.windows": "PowerShell"\r\n'))
        self.assertEqual(self.statuses(self.ROW), ("ok", "PowerShell"))
        before = self.pc.snapshot()
        self.installed()
        self.assertUnchanged(before)

    def test_the_setting_goes_in_whatever_shape_the_file_has(self):
        setting = '"terminal.integrated.defaultProfile.windows": '
        ours = setting + '"PowerShell"'
        for held, expected in (
                (None, "{\n    %s\n}\n" % ours),  # VS Code writes no file until its person changes something
                ("", "{\n    %s\n}\n" % ours),
                ("// nothing yet", "// nothing yet\n{\n    %s\n}\n" % ours),
                ("{}", "{ %s }" % ours),
                ("{ // mine\n}", "{ // mine\n    %s\n}" % ours),
                ('{"a": [1, {"b": "}"}]}', '{"a": [1, {"b": "}"}], %s}' % ours),
                ('{\n\t"a": {\n\t\t"b": 1\n\t} // last\n\t// end\n}\n',
                 '{\n\t"a": {\n\t\t"b": 1\n\t}, // last\n\t// end\n\t%s\n}\n' % ours),
                # Another shell than PowerShell 7, and of a key that is there twice the last, which VS Code goes by.
                ("{ %s/* was cmd */ null, %s\"Git Bash\" , }" % (setting, setting),
                 "{ %s/* was cmd */ null, %s\"PowerShell\" , }" % (setting, setting))):
            with self.subTest(held):
                file = self.pc.home / share.CODE_SETTINGS
                file.unlink(missing_ok=True)
                if held is not None:
                    self.pc.put(share.CODE_SETTINGS, held)
                self.installed()
                self.assertBytes(share.CODE_SETTINGS, expected)

    def test_a_byte_that_is_no_letter_stays(self):
        file = self.pc.put(share.CODE_SETTINGS, "")
        file.write_bytes(b'{ "a": "caf\xe9" }')  # as an editor of the 1990s wrote it
        self.installed()
        self.assertEqual(file.read_bytes(),
                         b'{ "a": "caf\xe9", "terminal.integrated.defaultProfile.windows": "PowerShell" }')

    def test_a_file_that_cannot_be_read_is_named_and_left(self):
        for held, line in (('{\n  "a": 1\n  "b": 2\n}', 3), ("[]", 1), ('{ "a": 1 } }', 1), ('{\n"a": yes }', 2),
                           ('{ "a": 1', 1), ("{ } /* never closed", 1), ('{ "a" 1 }', 1), ("{ , }", 1)):
            with self.subTest(held):
                self.pc.put(share.CODE_SETTINGS, held)
                ran = self.installed(code=1)
                self.assertRegex(ran, r"(?m)^  - Terminals: ~/%s: .*: line %d$" % (share.CODE_SETTINGS, line))
                self.assertRegex(ran, r"(?m)^  - same experience: %s: .*, got unreadable: .*: line %d$" % (self.ROW, line))
                self.assertBytes(share.CODE_SETTINGS, held)

    def test_without_vs_code_nothing_is_written_and_no_row_fails(self):
        (self.pc.home / share.CODE).unlink()
        cursor = self.pc.put("Programs/cursor/bin/code.cmd", "")  # an editor that brings a `code` of its own
        self.pc.env["PATH"] += os.pathsep + str(cursor.parent)
        self.installed()
        self.assertEqual(self.statuses(self.ROW), ("kept", "no VS Code on this PC"))
        self.assertFalse((self.pc.home / "AppData/Roaming/Code").exists())
        self.pc.put(share.CODE_SETTINGS, "{}")  # one taken off the PC leaves its settings behind
        self.installed()
        self.assertBytes(share.CODE_SETTINGS, "{}")

    def test_it_is_found_wherever_it_is_installed_and_insiders_too(self):
        (self.pc.home / share.CODE).unlink()
        self.pc.env["ProgramFiles"] = str(self.pc.home / "Program Files")
        own = self.pc.put("Tools/VS Code/bin/code.cmd", "")
        for exe, settings in (("Program Files/Microsoft VS Code/Code.exe", share.CODE_SETTINGS),
                              ("Tools/VS Code/Code.exe", share.CODE_SETTINGS),
                              ("AppData/Local/Programs/Microsoft VS Code Insiders/Code - Insiders.exe",
                               "AppData/Roaming/Code - Insiders/User/settings.json")):
            with self.subTest(exe):
                file = self.pc.put(exe, "")
                self.pc.env["PATH"] += os.pathsep + str(own.parent)
                self.installed()
                self.assertEqual(self.statuses(self.ROW), ("ok", "PowerShell"))
                (self.pc.home / settings).unlink()
                file.unlink()

    def test_two_editions_are_each_set_and_the_row_names_the_one_that_is_wrong(self):
        self.pc.put("AppData/Local/Programs/Microsoft VS Code Insiders/Code - Insiders.exe", "")
        self.installed()
        self.assertEqual(self.statuses(self.ROW), ("ok", "PowerShell"))
        self.pc.put("AppData/Roaming/Code - Insiders/User/settings.json", "{}")
        self.assertEqual(self.statuses(self.ROW),
                         ("FAIL", "not set in ~/AppData/Roaming/Code - Insiders/User/settings.json"))

    def test_without_powershell_7_it_stays_as_it_is(self):
        (self.pc.bin / "pwsh.cmd").unlink()
        self.pc.put(share.CODE_SETTINGS, "{}")
        self.pc.install()
        self.assertBytes(share.CODE_SETTINGS, "{}")
        self.assertEqual(self.statuses(self.ROW), ("FAIL", "not set"))

    def test_a_settings_file_that_is_a_link_stays_one(self):
        kept = self.pc.put("dotfiles/code.json", "{}")
        link = self.pc.home / share.CODE_SETTINGS
        link.parent.mkdir(parents=True)
        try:
            link.symlink_to(kept)
        except OSError:
            self.skipTest("this Windows account may make no link")
        self.installed()
        self.assertTrue(link.is_symlink())
        self.assertIn(b"PowerShell", kept.read_bytes())


SEVEN = "{574e775e-4f2a-5b96-ac1e-a2962a402336}"
GIT_BASH = "{2ece5bfe-50ed-5f3a-ab87-5cd4baafed2b}"


class WindowsTerminalTest(TerminalsTest):
    DEFAULT, START, BASH = ROWS = ("Terminal default profile", "Terminal start folder", "Git Bash profile")

    def setUp(self):
        super().setUp()
        self.git = self.pc.home / "Git"
        self.pc.put("Git/bin/bash.exe", "")
        self.pc.put("Git/mingw64/share/git/git-for-windows.ico", "")
        self.pc.env["CLAUDE_CODE_GIT_BASH_PATH"] = str(self.git / "bin/bash.exe")

    def settings(self, rel=share.TERMINAL):
        """What the settings file holds, for one without comments."""
        return json.loads((self.pc.home / rel).read_text("utf-8"))

    def test_it_opens_powershell_7_in_the_projects_folder_and_offers_git_bash(self):
        self.assertEqual(self.statuses(*self.ROWS),
                         [("FAIL", "Windows PowerShell"), ("FAIL", "not set"), ("FAIL", "missing")])
        self.installed()
        folder = str(self.pc.projects)
        told = {"folder": json.dumps(folder), "bash": json.dumps('"%s" -i -l' % (self.git / "bin/bash.exe")),
                "icon": json.dumps(str(self.git / "mingw64/share/git/git-for-windows.ico"))}
        self.assertBytes(share.TERMINAL, share.TERMINAL_SETTINGS.replace(
            '"defaultProfile": "{61c54bbd-c2c6-5271-96e7-009a87ff44bf}"', '"defaultProfile": "%s"' % SEVEN).replace(
            '"defaults": {}', '"defaults": { "startingDirectory": %(folder)s }' % told).replace("""PowershellCore"
            }
""", """PowershellCore"
            },
            {
                "guid": "{2ece5bfe-50ed-5f3a-ab87-5cd4baafed2b}",
                "name": "Git Bash",
                "commandline": %(bash)s,
                "icon": %(icon)s,
                "hidden": false
            }
""" % told))
        self.assertEqual(self.statuses(*self.ROWS), [("ok", "PowerShell"), ("ok", folder), ("ok", "present")])
        before = self.pc.snapshot()
        self.installed()
        self.assertUnchanged(before)

    def test_every_kind_of_it_on_the_pc_is_set(self):
        others = ("AppData/Local/Packages/Microsoft.WindowsTerminalPreview_8wekyb3d8bbwe/LocalState/settings.json",
                  "AppData/Local/Microsoft/Windows Terminal/settings.json")
        for rel in others:
            self.pc.put(rel, "{}")
        self.installed()
        for rel in others:
            held = self.settings(rel)
            self.assertEqual((held["defaultProfile"], held["profiles"]["defaults"]["startingDirectory"],
                              [profile["name"] for profile in held["profiles"]["list"]]),
                             (SEVEN, str(self.pc.projects), ["Git Bash"]))
        self.assertEqual([status for status, _ in self.statuses(*self.ROWS)], ["ok"] * 3)
        self.pc.put(others[1], '{ "defaultProfile": "cmd" }')
        self.assertEqual(self.statuses(self.DEFAULT), ("FAIL", "cmd in ~/" + others[1]))

    def test_a_file_that_cannot_be_read_costs_no_other_step(self):
        self.pc.put(share.TERMINAL, "{ broken")
        self.assertRegex(self.installed(code=1), "(?m)^  - Terminals: ~/%s: .*: line 1$" % share.TERMINAL)
        self.assertBytes(share.TERMINAL, "{ broken")
        self.assertIn("PowerShell", (self.pc.home / share.CODE_SETTINGS).read_text("utf-8"))
        for status, actual in self.statuses(*self.ROWS):
            self.assertEqual((status, actual.startswith("unreadable: ")), ("FAIL", True), actual)

    def test_profiles_in_the_form_of_its_first_versions_are_named_and_left(self):
        held = '{ "profiles": [] }'
        self.pc.put(share.TERMINAL, held)
        self.assertIn("/settings.json: profiles is no object\n", self.installed(code=1))
        self.assertBytes(share.TERMINAL, held)

    def test_with_no_settings_file_each_row_says_to_open_it_once(self):
        (self.pc.home / share.TERMINAL).unlink()
        self.installed(code=1)
        rows = [row for row in self.pc.checked()["rows"] if row["name"] in self.ROWS]
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual((row["status"], row["actual"]), ("FAIL", "no Windows Terminal settings"))
            self.assertRegex(row["repair"], "^open Windows Terminal once.*install.py")
        self.assertFalse((self.pc.home / share.TERMINAL).exists())

    def test_a_start_folder_of_the_persons_own_stays(self):
        for own, said in (('"D:\\\\work"', "D:\\work"), ("null", "null")):
            with self.subTest(own):
                self.pc.put(share.TERMINAL, '{ "profiles": { "defaults": { "startingDirectory": %s } } }' % own)
                self.installed()
                held = self.settings()["profiles"]["defaults"]["startingDirectory"]
                self.assertEqual(held, json.loads(own))
                self.assertEqual(self.statuses(self.START), ("kept", said + ", your own"))

    def test_the_setups_own_start_folder_follows_the_projects_folder(self):
        self.installed()
        moved = self.pc.folder / "projects/moved"
        self.pc.choose(projectsFolder=str(moved))
        self.assertEqual(self.statuses(self.START), ("FAIL", str(self.pc.projects)))
        self.installed()
        self.assertEqual(self.statuses(self.START), ("ok", str(moved)))
        self.assertTrue(moved.is_dir())  # made, as nothing could start in it

    def test_without_powershell_7_the_default_stays_unless_it_is_listed(self):
        (self.pc.bin / "pwsh.cmd").unlink()
        self.pc.put(share.TERMINAL, '{ "profiles": { "list": [ { "name": "cmd" } ] } }')
        self.installed(code=1)
        self.assertNotIn("defaultProfile", self.settings())
        self.assertEqual(self.statuses(self.DEFAULT), ("FAIL", "not set"))
        self.pc.put(share.TERMINAL, '{ "profiles": { "list": [ { "guid": "%s" } ] } }' % SEVEN.upper())
        self.pc.install()
        self.assertEqual(self.statuses(self.DEFAULT), ("ok", SEVEN))

    def test_a_git_bash_that_is_there_gets_no_second_profile(self):
        for profile in ('{ "guid": "%s", "name": "mine" }' % GIT_BASH.upper(), '{ "name": "Git Bash" }'):
            with self.subTest(profile):
                self.pc.put(share.TERMINAL, '{ "profiles": { "list": [ %s ] } }' % profile)
                self.installed()
                self.assertEqual(len(self.settings()["profiles"]["list"]), 1)
                self.assertEqual(self.statuses(self.BASH), ("ok", "present"))
        # Git for Windows' own installer may bring it, as a fragment, which no settings file shows.
        self.pc.env["ProgramData"] = str(self.pc.home / "ProgramData")
        (self.pc.home / "ProgramData/Microsoft/Windows Terminal/Fragments/Git").mkdir(parents=True)
        self.pc.put(share.TERMINAL, "{}")
        self.installed()
        self.assertNotIn("list", self.settings()["profiles"])
        self.assertEqual(self.statuses(self.BASH), ("ok", "present"))

    def test_without_git_bash_there_is_no_profile_and_no_failing_row(self):
        del self.pc.env["CLAUDE_CODE_GIT_BASH_PATH"]
        self.pc.env["PATH"] = str(self.pc.bin)
        self.pc.fake("git", "import subprocess\nsys.exit(subprocess.run([%r, *args]).returncode)" % shutil.which("git"))
        self.installed()
        self.assertEqual(self.statuses(self.BASH), ("kept", "no Git Bash on this PC"))
        self.assertNotIn("Git Bash", (self.pc.home / share.TERMINAL).read_text("utf-8"))


def block(folder):
    return ('# >>> claude-setup\r\nif ((Get-Location).Path -eq "$env:SystemRoot\\System32") { Set-Location -LiteralPath '
            "%s }\r\n# <<< claude-setup" % folder)


class ProfilesTest(TerminalsTest):
    ROW = "PowerShell profiles"
    SEVENS, FIVES = ("Documents/%s/Microsoft.PowerShell_profile.ps1" % name for name in ("PowerShell", "WindowsPowerShell"))

    def test_a_shell_started_in_system32_goes_to_the_projects_folder(self):
        self.assertEqual(self.statuses(self.ROW), ("FAIL", "missing in ~/" + self.SEVENS))
        self.installed()
        ours = block("'%s'" % self.pc.projects) + "\r\n"
        self.assertBytes(self.SEVENS, ours)
        # Windows PowerShell takes a file without the mark for one in the PC's old code page, whatever its person adds.
        self.assertBytes(self.FIVES, "\ufeff" + ours)
        self.assertEqual(self.statuses(self.ROW), ("ok", "block in both"))
        before = self.pc.snapshot()
        self.installed()
        self.assertUnchanged(before)

    def test_what_the_person_has_there_stays_in_its_own_encoding(self):
        ours = block("'%s'" % self.pc.projects)
        old = '# >>> claude-setup\r\nif ($true) { Set-Location C:\\dev }\r\n# <<< claude-setup'  # install.ps1's
        for held, expected in (
                (b"$a = 'caf\xe9'", b"$a = 'caf\xe9'\r\n" + ours.encode() + b"\r\n"),  # in the PC's old code page
                ("\ufeff$a = 'é'\r\n".encode(), ("\ufeff$a = 'é'\r\n%s\r\n" % ours).encode()),
                ("\ufeff$a = 'é'\r\n".encode("utf-16-le"), ("\ufeff$a = 'é'\r\n%s\r\n" % ours).encode("utf-16-le")),
                (b"$a = 1\n", b"$a = 1\n" + ours.replace("\r", "").encode() + b"\n"),
                (("$a = 1\r\n%s\r\n$b = 2" % old).encode(), ("$a = 1\r\n%s\r\n$b = 2" % ours).encode()),
                # A mark whose other one is gone begins no block: what follows it is the person's.
                (("# >>> claude-setup\r\n$a = 1\r\n%s" % old).encode(), ("# >>> claude-setup\r\n$a = 1\r\n%s" % ours).encode())):
            with self.subTest(held):
                for rel in (self.SEVENS, self.FIVES):
                    self.pc.put(rel, "").write_bytes(held)
                self.assertEqual(self.statuses(self.ROW)[0], "FAIL")
                self.installed()
                for rel in (self.SEVENS, self.FIVES):
                    self.assertEqual((self.pc.home / rel).read_bytes(), expected)
                self.assertEqual(self.statuses(self.ROW), ("ok", "block in both"))

    def test_the_block_follows_the_projects_folder_and_works_in_both_powershells(self):
        self.installed()
        folder = self.pc.folder / "it's $mine/שלום \U0001f600"
        folder.mkdir(parents=True)
        self.pc.choose(projectsFolder=str(folder))
        self.assertEqual(self.statuses(self.ROW), ("FAIL", "not as it should be in ~/" + self.SEVENS))
        self.installed()
        system = os.path.join(os.environ["SYSTEMROOT"], "System32")
        for engine, rel in (("pwsh", self.SEVENS), ("powershell", self.FIVES)):
            with self.subTest(engine):
                if not shutil.which(engine):
                    self.skipTest("no %s on this PC" % engine)
                for start, expected in ((system, folder), (str(self.pc.tmp), self.pc.tmp)):
                    done = subprocess.run(
                        [shutil.which(engine), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                         ". '%s'; [Text.Encoding]::BigEndianUnicode.GetBytes((Get-Location).Path) -join ' '" % (
                             self.pc.home / rel)],
                        cwd=start, env=self.pc.env, capture_output=True, text=True, timeout=120,
                        creationflags=subprocess.CREATE_NO_WINDOW)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertEqual(bytes(map(int, done.stdout.split())).decode("utf-16-be"), str(expected))

    def test_the_documents_folder_is_the_one_windows_has(self):
        share.set_value(self.pc, share.PERSONAL, "Personal", str(self.pc.home / "OneDrive/מסמכים"), "REG_SZ")
        self.installed()
        self.assertTrue((self.pc.home / "OneDrive/מסמכים/PowerShell/Microsoft.PowerShell_profile.ps1").exists())
        self.assertFalse((self.pc.home / "Documents").exists())


class PolicyTest(TerminalsTest):
    ROW = "Windows PowerShell policy"

    def policy(self):
        return share.value(self.pc, share.USERS_POLICY, "ExecutionPolicy")

    def added(self):
        return [call for call in self.pc.calls("reg") if call[0] != "query"]

    def test_a_policy_that_blocks_the_profile_becomes_remotesigned(self):
        for held in (None, "Restricted", "AllSigned", "Undefined"):
            with self.subTest(held):
                share.set_value(self.pc, share.USERS_POLICY, "ExecutionPolicy", held)
                self.assertEqual(self.statuses(self.ROW), ("FAIL", held or "not set"))
                self.installed()
                self.assertEqual(self.policy(), "RemoteSigned")
                self.assertEqual(self.statuses(self.ROW), ("ok", "RemoteSigned"))
        self.assertEqual(self.added(), [["add", share.USERS_POLICY, "/v", "ExecutionPolicy", "/t", "REG_SZ", "/d",
                                         "RemoteSigned", "/f"]] * 4)

    def test_a_looser_one_stays(self):
        for held in ("RemoteSigned", "unrestricted", "Bypass"):
            share.set_value(self.pc, share.USERS_POLICY, "ExecutionPolicy", held)
            self.installed()
            self.assertEqual(self.statuses(self.ROW), ("ok", held))
        self.assertEqual(self.added(), [])

    def test_one_that_group_policy_pins_is_reported_and_nothing_is_written(self):
        for scope, key in share.PINS.items():
            for name, value, said in (("ExecutionPolicy", "AllSigned", "AllSigned"),
                                      ("ExecutionPolicy", "Restricted", "Restricted"),
                                      ("EnableScripts", "0x0", "Restricted")):  # "Turn on Script Execution", disabled
                with self.subTest(scope=scope, name=name, value=value):
                    share.set_value(self.pc, key, name, value)
                    ran = self.installed(code=1)
                    self.assertIn("    group policy (%s) pins Windows PowerShell's execution policy to %s" % (scope, said), ran)
                    row = self.pc.row(self.ROW)
                    self.assertEqual((row["status"], row["actual"]),
                                     ("FAIL", "%s, pinned by group policy (%s)" % (said, scope)))
                    self.assertNotIn("install.py", row["repair"])
                    self.assertIn("Turn on Script Execution", row["repair"])
                    share.set_value(self.pc, key, name, None)
        self.assertEqual((self.added(), self.policy()), ([], None))

    def test_one_that_group_policy_pins_loose_is_right(self):
        share.set_value(self.pc, share.PINS["MachinePolicy"], "EnableScripts", "0x1", "REG_DWORD")
        share.set_value(self.pc, share.PINS["MachinePolicy"], "ExecutionPolicy", "RemoteSigned")
        share.set_value(self.pc, share.PINS["UserPolicy"], "ExecutionPolicy", "Restricted")  # the machine's wins
        self.installed()
        self.assertEqual(self.statuses(self.ROW), ("ok", "RemoteSigned"))
        self.assertEqual(self.added(), [])

    def test_one_that_cannot_be_written_fails_its_step_alone(self):
        self.pc.answer("reg", ["add"], "sys.exit(5)")
        self.pc.answer("reg", ["add", share.USERS_POLICY], "sys.exit('ERROR: Access is denied.')")
        self.assertRegex(self.installed(code=1),
                         "(?m)^  - Terminals: Windows PowerShell policy: reg add .*: ERROR: Access is denied.$")
        self.assertEqual(self.statuses("VS Code default terminal")[0], "ok")


@unittest.skipIf(WINDOWS, "what the part does not do on macOS and Linux")
class ElsewhereTest(InstallerTest):
    PARTS = ("terminals",)

    def test_nothing_of_it_runs(self):
        commands = ("reg", "cmd", "powershell", "pwsh", "code")
        for command in commands:
            self.pc.fake(command)
        for folder in ("AppData/Roaming/Code/User", "Library/Application Support/Code/User", ".config/Code/User"):
            self.pc.put(folder + "/settings.json", "{}")
        self.pc.put(share.TERMINAL, share.TERMINAL_SETTINGS)
        self.pc.env["ProgramFiles"] = str(self.pc.home)
        state = ".claude/claude-setup-state.json"  # the one file every install writes
        before = self.pc.snapshot()
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertNotIn("Terminals", ran.out)
        self.assertEqual({path.relative_to(self.pc.home).as_posix() for path, held in self.pc.snapshot().items()
                          if path.is_file() and before.get(path) != held}, {state})
        self.assertEqual([command for command in commands if self.pc.calls(command)], [])
        self.assertEqual([row["name"] for row in self.pc.checked()["rows"]], ["Per-PC config"])


if __name__ == "__main__":
    unittest.main()
