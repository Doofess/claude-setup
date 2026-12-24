import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]

import support
from installer_harness import WINDOWS, InstallerTest

import shell_matrix


def result(**over):
    r = {
        "missing": False,
        "exit": 0,
        "rows": [
            {"name": "Python version", "expected": "3.x", "actual": "3.13", "status": "ok"},
            {"name": "Status line command", "expected": "none of ours", "actual": "npx -y ccstatusline", "status": "kept"},
        ],
        "claude": "2.1.310 (Claude Code)",
        "python": "C:/Python/python.exe 3.13.1",
        "errors": [],
    }
    r.update(over)
    return r


def matrix(**per_shell):
    return {s: per_shell.get(s, result()) for s in ("powershell", "pwsh", "git-bash", "cmd")}


def row(status):
    return [{"name": "Python version", "expected": "3.x", "actual": "?", "status": status}]


class CompareTest(unittest.TestCase):
    def test_identical_results_match(self):
        self.assertEqual(shell_matrix.compare(matrix()), [])

    def test_status_difference_named(self):
        lines = shell_matrix.compare(matrix(cmd=result(rows=row("FAIL")), pwsh=result(rows=row("ok"))))
        mine = [l for l in lines if "Python version" in l]
        self.assertEqual(len(mine), 1)
        self.assertIn("pwsh", mine[0])
        self.assertIn("cmd", mine[0])

    def test_failing_everywhere_is_still_reported(self):
        bad = result(rows=row("FAIL"))
        lines = shell_matrix.compare(matrix(**{s: bad for s in matrix()}))
        self.assertTrue(any("Python version" in l and "FAIL" in l for l in lines))

    def test_a_shell_the_pc_lacks_is_no_difference_and_is_shown_but_not_counted(self):
        res = matrix(cmd={"missing": True})
        self.assertEqual(shell_matrix.compare(res), [])
        table = shell_matrix.format_table(res, []).splitlines()
        self.assertTrue(next(l for l in table if l.startswith("Python version")).endswith("missing"), table)
        self.assertEqual(table[-1], "shell matrix: all 3 shells match")

    def test_a_shell_that_is_not_the_persons_is_no_difference_and_is_shown_as_not_compared(self):
        # The owner's decision on #535: a bash the setup never set up would be a difference on a zsh Mac for ever.
        res = {"bash": {"not compared": True}, "zsh": result(), "pwsh": {"missing": True}}
        self.assertEqual(shell_matrix.compare(res), [])
        table = shell_matrix.format_table(res, []).splitlines()
        self.assertEqual(re.split(" {2,}", next(l for l in table if l.startswith("Python version"))),
                         ["Python version", "not compared", "ok", "missing"], table)
        self.assertEqual(table[-1], "shell matrix: all 1 shells match")

    def test_no_shell_at_all_is_no_match(self):
        for res in ({}, {"bash": {"not compared": True}, "pwsh": {"missing": True}}):
            lines = shell_matrix.compare(res)
            self.assertEqual(len(lines), 1, res)
            self.assertIn("no shell", lines[0])
            self.assertIn("shell matrix: 1 difference(s)", shell_matrix.format_table(res, lines).splitlines())

    def test_no_status_bar_is_probed_or_compared(self):
        # #324: the better-tui mod draws the bar inside Claude Code; no shell runs a status line command any more.
        for shell in shell_matrix.SHELL_NAMES:
            self.assertEqual(sorted(shell_matrix.commands(shell)), ["claude", "install", "python"])
        for name in ("bar_child", "status_line_owner"):
            self.assertFalse(hasattr(shell_matrix, name), name)
        res = matrix(cmd=result(bar_text="x", bar_sgr=["0"]))   # what an older probe returned: not compared
        self.assertEqual(shell_matrix.compare(res), [])
        self.assertFalse(any(l.startswith("status bar") for l in shell_matrix.format_table(res, []).splitlines()))

    def test_claude_and_python_differences(self):
        lines = shell_matrix.compare(matrix(cmd=result(claude="1.0", python="x 3.9")))
        self.assertTrue(any("claude" in l for l in lines))
        self.assertTrue(any("python" in l for l in lines))


def probe_with(check_reply, other=(0, "", "")):
    """What probe() makes of a shell with run_in faked: the install check gets check_reply, everything else the other."""
    def fake(shell, command, timeout=shell_matrix.TIMEOUT):
        return check_reply if "install." in command else other

    with mock.patch.object(shell_matrix, "run_in", fake):
        return shell_matrix.probe(shell_matrix.Shell("cmd", ["cmd", "/c"], {}))


class FailuresTest(unittest.TestCase):
    def test_failures_without_a_row_are_reported(self):
        bad = result(failures=["status bar: x"])
        lines = shell_matrix.compare(matrix(**{s: bad for s in matrix()}))
        self.assertTrue(any("status bar: x" in l for l in lines), lines)

    def test_failure_line_names_the_shells_it_occurs_in(self):
        lines = shell_matrix.compare(matrix(cmd=result(failures=["session cards mod: broke"])))
        mine = [l for l in lines if "session cards mod: broke" in l]
        self.assertEqual(len(mine), 1)
        self.assertIn("cmd", mine[0])
        self.assertNotIn("pwsh", mine[0])

    def test_same_experience_failures_are_not_repeated(self):
        bad = result(rows=row("FAIL"), exit=1, failures=["same experience: Python version: expected 3.x, got ?"])
        lines = shell_matrix.compare(matrix(**{s: bad for s in matrix()}))
        self.assertFalse(any("expected 3.x, got" in l for l in lines), lines)
        self.assertFalse(any("exit" in l for l in lines), lines)

    def test_nonzero_exit_without_a_reason_is_reported(self):
        lines = shell_matrix.compare(matrix(cmd=result(exit=1)))
        self.assertTrue(any("cmd" in l and "exit" in l for l in lines), lines)

    def test_probe_keeps_the_failures(self):
        res = probe_with((1, '{"rows": [], "failures": ["status bar: x"]}', ""))
        self.assertEqual(res["failures"], ["status bar: x"])


def shells_here():
    """Each shell the matrix knows on this system, by its name there, and the program this PC has for it, or None."""
    if not WINDOWS:
        return {name: shutil.which(name) for name in ("bash", "zsh", "pwsh")}
    return {"powershell": shutil.which("powershell"), "pwsh": shutil.which("pwsh"), "git-bash": support.git_bash(),
            "cmd": shutil.which("cmd")}


# The shells a person on this PC may have as their own, each one's $SHELL; on Windows none is, and every shell counts.
OWN_SHELLS = [""] if WINDOWS else [program for name, program in shells_here().items() if program and name != "pwsh"]


def compared(own):
    """The names of the shells this PC has that the matrix is to compare for a person whose $SHELL is own."""
    there = {name for name, program in shells_here().items() if program}
    return there if WINDOWS else there & {"pwsh"} | {os.path.basename(own)}


def skip_lacking(case):
    """A skip that names it for each shell this PC lacks, which `case` therefore says nothing about (#518)."""
    for name, program in shells_here().items():
        if not program:
            with case.subTest(shell=name):
                case.skipTest("needs %s, which this PC lacks" % name)


# Each stands in for an installer: the path it ran as and its arguments (install.ps1's also the engine that ran it),
# then a failing exit.
OLD_STUB = ("[Console]::Out.WriteLine((@{ edition = [string]$PSVersionTable.PSEdition; path = $PSCommandPath; "
            "args = ($args -join '|') } | ConvertTo-Json -Compress))\nexit 3\n")
NEW_STUB = "import json, sys\nprint(json.dumps({'path': sys.argv[0], 'args': '|'.join(sys.argv[1:])}))\nsys.exit(3)\n"


class InstallerInChargeTest(unittest.TestCase):
    """Each shell asks the installer in charge of the PC for its check, with no launcher (#338, Q122, Q123), and gets it
    from a clone in a folder with a space and a ': through cmd's /c rule a quoted path with a space lost its quotes
    (#115). The home is a scratch one, so what this PC's own holds decides nothing."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="matrix test o'")
        self.addCleanup(folder.cleanup)
        self.top = os.path.realpath(folder.name)
        self.home = os.path.join(self.top, "home")
        # The record of an older install (#324, #418): no flag decides what a check expects, so none of it is read.
        support.write(self.home, ".claude/claude-setup-state.json", '{"repo": "x", "flags": ["-KeepFont", "-SkipFont"]}')
        support.write(self.top, "install.ps1", OLD_STUB)
        support.write(self.top, "install.py", NEW_STUB)
        for patch in (mock.patch.object(shell_matrix, "REPO", shell_matrix.Path(self.top)),
                      mock.patch.dict(os.environ, HOME=self.home)):
            patch.start()
            self.addCleanup(patch.stop)

    def said(self, own=""):
        """What the check said in each shell the matrix compares for a person whose $SHELL is own."""
        with mock.patch.dict(os.environ, SHELL=own):
            found = shell_matrix.find_shells()  # before the next line: the real Path may name folders by %USERPROFILE%
        said = {}
        with mock.patch.dict(os.environ, USERPROFILE=self.home):
            for name, shell in found.items():
                if not isinstance(shell, shell_matrix.Shell):
                    continue
                path = os.pathsep.join([os.path.dirname(sys.executable), shell.env["PATH"]])
                shell = shell._replace(env={**shell.env, "HOME": self.home, "USERPROFILE": self.home, "PATH": path})
                code, out, err = shell_matrix.run_in(shell, shell_matrix.commands(name)["install"], timeout=120)
                said[name] = shell_matrix.last_json(out)
                self.assertIsNotNone(said[name], (name, out, err))
                self.assertNotEqual(code, 0, name)  # both PowerShells turn exit 3 into 1 under -Command
        self.assertEqual({*said}, compared(own))
        return said

    @unittest.skipUnless(WINDOWS and shutil.which("pwsh"), "Windows with PowerShell 7 only")
    def test_without_a_config_every_shell_runs_install_ps1_under_pwsh_on_windows(self):
        for name, said in self.said().items():
            self.assertEqual(said, {"edition": "Core", "path": os.path.join(self.top, "install.ps1"),
                                    "args": "-Check|-Json"}, name)
        skip_lacking(self)

    def test_with_a_config_every_shell_runs_the_new_installer(self):
        support.write(self.home, ".claude/claude-setup.json", "{}")
        for own in OWN_SHELLS:
            for name, said in self.said(own).items():
                self.assertEqual(said, {"path": os.path.join(self.top, "install.py"), "args": "--check|--json"}, name)
        skip_lacking(self)


class RunInTest(unittest.TestCase):
    def test_timeout_kills_a_hung_grandchild(self):
        start = ["cmd", "/c"] if WINDOWS else ["bash", "-c"]
        shell = shell_matrix.Shell("cmd" if WINDOWS else "bash", start, dict(os.environ))
        begun = time.time()
        with self.assertRaises(subprocess.TimeoutExpired):
            shell_matrix.run_in(shell, "ping -n 30 127.0.0.1" if WINDOWS else "sleep 30; true", timeout=2)
        self.assertLess(time.time() - begun, 10)


class ReasonTest(unittest.TestCase):
    def test_missing_json_line_carries_the_stderr_reason(self):
        res = probe_with((1, "", "boom\n'python' not found on PATH\n"))
        self.assertTrue(any("'python' not found on PATH" in e for e in res["errors"]), res["errors"])

    def test_what_an_interactive_bash_says_with_no_terminal_is_no_reason(self):
        # A ~/.bashrc that starts another shell in its place, say: the command never ran, and only these two lines came.
        said = ("bash: cannot set terminal process group (-1): Inappropriate ioctl for device\n"
                "bash: no job control in this shell\n")
        res = probe_with((0, "", said))
        self.assertEqual(res["errors"], ["install check: no JSON line in the output"])

    def test_what_a_startup_file_prints_is_no_part_of_an_answer(self):
        res = probe_with((0, 'Welcome\n{"rows": [], "failures": []}\n', ""), other=(0, "Welcome\n\n2.1.357\n", ""))
        self.assertEqual((res["claude"], res["python"], res["errors"]), ("2.1.357", "2.1.357", []))


class FormatTest(unittest.TestCase):
    def test_table_all_match(self):
        out = shell_matrix.format_table(matrix(), [])
        self.assertIn("Python version", out)
        self.assertTrue(out.rstrip().endswith("shell matrix: all 4 shells match"))

    def test_table_differences_listed(self):
        res = matrix(cmd=result(claude="1.0"))
        diffs = shell_matrix.compare(res)
        out = shell_matrix.format_table(res, diffs).rstrip().splitlines()
        self.assertIn("shell matrix: 1 difference(s)", out)
        self.assertIn(diffs[0], out[-1])

    def test_piped_output_prints_any_path(self):
        # Piped, Windows Python uses the ANSI code page: cp1252 unless the PC turned on system-wide UTF-8.
        # cp1252 cannot hold every character of a path (a Hebrew user folder), and /setup-check pipes it.
        # PYTHONIOENCODING stands in for that PC.
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import shell_matrix as m; "
                "m.find_shells = lambda: {'pwsh': 'x'}; m.probe = lambda s: {'rows': [], 'python': 'C:/\\u05d0/python.exe 3.13.1'}; "
                "sys.exit(m.main([]))")
        env = {k: v for k, v in os.environ.items() if k != "PYTHONUTF8"}
        env["PYTHONIOENCODING"] = "cp1252"
        proc = subprocess.run([sys.executable, "-c", code, os.path.dirname(shell_matrix.__file__)],
                              capture_output=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        self.assertIn("C:/\u05d0/python.exe", proc.stdout.decode("utf-8"))


CLAUDE = "2.1.357 (Claude Code)"


class ScratchPCTest(InstallerTest):
    """The matrix as /setup:setup-check runs it, `python -I shell_matrix.py`, on a scratch PC the new installer set up: in
    the real shells this PC has, each with the scratch home and what a login or the (faked) registry gives there."""

    PARTS = ("lead",)

    def setUp(self):
        super().setUp()
        shutil.copy(shell_matrix.__file__, self.pc.clone)
        self.claude(self.pc.bin, CLAUDE)
        if WINDOWS:
            system = os.path.join(os.environ["SYSTEMROOT"], "System32")
            folders = [self.pc.env["PATH"], system, os.path.join(system, "WindowsPowerShell", "v1.0"),
                       *(os.path.dirname(path) for path in [shutil.which("pwsh")] if path)]
            (self.pc.folder / "machine-path").write_text(";".join(folders), "utf-8")
            return
        self.pc.env["SHELL"] = shutil.which("bash")
        # The shells' own folders last: Homebrew's, where a Mac may have pwsh, is on PATH by a profile's line alone.
        folders = ":".join(os.path.dirname(program) for program in shells_here().values() if program)
        profile = 'PATH="%s:$PATH:%s"\n%s' % (self.pc.bin, folders, (self.pc.home / ".profile").read_text("utf-8"))
        self.pc.put(".profile", profile)
        self.pc.put(".zprofile", profile)

    def claude(self, folder, says):
        """A `claude` in folder for every shell of the system: Git Bash runs no .cmd by its bare name."""
        path = self.pc.put("claude", "#!/bin/sh\necho '%s'\n" % says, under=folder)
        path.chmod(0o755)
        if WINDOWS:
            self.pc.put("claude.cmd", "@echo %s\r\n" % says, under=folder)

    def matrix(self, *args, env=None):
        return self.pc.python("-I", self.pc.clone / "shell_matrix.py", *args, env=env)

    def results(self, own, env=None):
        """What each shell the matrix compares for a person whose $SHELL is own said, by its name. Of the others it knows
        it is to say why it did not ask them."""
        ran = self.matrix("--json", env={**(env or {}), "SHELL": own})
        results = json.loads(ran.out)["results"]
        asked = {name: said for name, said in results.items() if "claude" in said}
        self.assertEqual({*asked}, compared(own), ran)
        for name in {*shells_here()} - {*asked}:
            why = "missing" if WINDOWS or name == "pwsh" else "not compared"
            self.assertEqual(results[name], {why: True}, ran)
        return asked

    def test_every_shell_asks_the_new_installer_where_the_pc_has_a_config(self):
        self.assertEqual(self.pc.install().code, 0)
        for own in OWN_SHELLS:
            ran = self.matrix(env={"SHELL": own})
            self.assertEqual((ran.out.splitlines()[-1], ran.code),
                             ("shell matrix: all %d shells match" % len(compared(own)), 0), ran)
            for name, said in self.results(own).items():
                self.assertEqual((said["rows"][0]["name"], said["claude"]), ("Per-PC config", CLAUDE), name)
        self.assertEqual(list(self.pc.clone.rglob("__pycache__")), [])  # it writes nothing of its own
        skip_lacking(self)

    def terminals_bash_adds(self, says):
        """Have bash alone find another `claude`, in a terminal: as a version manager's lines in ~/.bashrc do, after the
        guard most of these files open with."""
        self.claude(self.pc.folder / "only", says)
        self.pc.put(".bashrc", 'case $- in *i*) ;; *) return ;; esac\nPATH="%s:$PATH"\n' % (
            "$(cygpath '%s')" if WINDOWS else "%s") % (self.pc.folder / "only"))
        self.pc.put(".bash_profile", '[ ! -f ~/.profile ] || . ~/.profile\n. ~/.bashrc\n')

    def test_a_folder_only_bash_puts_on_its_path_in_a_terminal_is_a_difference(self):
        self.terminals_bash_adds("1.0 of bash alone")
        results = self.results(self.pc.env.get("SHELL", ""))
        # On macOS PowerShell 7 is started in a terminal of the person's own shell, here bash, and gets its PATH.
        sees = {"git-bash", "bash", *(["pwsh"] if sys.platform == "darwin" else [])}
        for name, said in results.items():
            self.assertEqual(said["claude"], "1.0 of bash alone" if name in sees else CLAUDE, name)
        if {*results} - sees:
            ran = self.matrix()
            self.assertEqual(ran.code, 1)
            self.assertIn("claude version differs", ran.out)
        skip_lacking(self)

    @unittest.skipIf(WINDOWS, "on Windows every shell counts")
    def test_what_a_shell_that_is_not_the_persons_has_is_no_difference(self):
        # sh is a person's own on a system that gave them no other, and none of the shells the matrix knows by itself.
        self.assertEqual(self.pc.install().code, 0)
        self.terminals_bash_adds("1.0 of bash alone")
        for own in (shutil.which("sh"), shutil.which("zsh")):
            if not own:
                continue  # which skip_lacking names
            for name, said in self.results(own).items():
                self.assertEqual(said["claude"], CLAUDE, name)
            ran = self.matrix(env={"SHELL": own})
            self.assertEqual((ran.out.splitlines()[-1], ran.code),
                             ("shell matrix: all %d shells match" % len(compared(own)), 0), ran)
            listed = self.matrix("--print-commands", env={"SHELL": own}).out.splitlines()
            self.assertIn("bash not compared", listed)
        skip_lacking(self)

    @unittest.skipIf(WINDOWS, "on Windows every shell counts")
    def test_where_nothing_names_the_persons_shell_it_is_the_one_whose_profile_the_installer_names(self):
        self.pc.env["SHELL"] = ""
        own, profile = ("zsh", ".zprofile") if sys.platform == "darwin" else ("bash", ".profile")
        for name in (".profile", ".zprofile"):  # without the line for ~/.local/bin, so that the check asks for it
            self.pc.put(name, 'PATH="%s:$PATH"\n' % self.pc.bin)
        listed = self.matrix("--print-commands").out.splitlines()
        self.assertEqual([line.split(" ")[0] for line in listed if " ['/bin/" in line and line[0] != " "], [own], listed)
        repairs = [row.get("repair", "") for row in json.loads(self.pc.install("--check", "--json").out)["rows"]]
        self.assertTrue(any("~/%s: export PATH" % profile in repair for repair in repairs), repairs)

    def test_a_folder_only_on_the_path_the_matrix_was_started_with_is_not_seen(self):
        # A terminal opened now has none of it: a session started from an old one, or from a shell that adds to its own.
        folder = self.pc.folder / "stale"
        self.claude(folder, "0.1 of the starter")
        path = os.pathsep.join([str(folder), self.pc.env["PATH"]])
        for own in OWN_SHELLS:
            for name, said in self.results(own, env={"PATH": path, "ORIGINAL_PATH": path}).items():
                self.assertEqual(said["claude"], CLAUDE, name)
        skip_lacking(self)

    def test_no_shell_is_taken_from_the_folder_it_is_started_in(self):
        # Windows looks there before PATH, and /setup:setup-check runs it in whichever project the person is in.
        project = self.pc.folder / "project"
        for name in ("git", "bash", "zsh", "pwsh", "powershell", "cmd"):
            for end in ("", ".exe", ".cmd"):
                self.pc.put(name + end, "exit 3\n", under=project).chmod(0o755)
        for own in OWN_SHELLS:
            said = [self.pc.python("-I", self.pc.clone / "shell_matrix.py", "--print-commands", env={"SHELL": own}, at=at)
                    for at in (self.pc.folder, project)]
            self.assertEqual((said[0].code, said[1]), (0, said[0]))

    def test_a_path_that_neither_the_registry_nor_the_login_gives_is_a_difference_and_no_traceback(self):
        # Without it every shell would lack the same folders, and so match.
        if WINDOWS:
            (self.pc.folder / "machine-path").unlink()
            why = "reg query"
        else:
            self.pc.put(".profile", "echo 'no home today' >&2\nexit 3\n")
            why = "%s: no home today" % self.pc.env["SHELL"]
        ran = self.matrix()
        said = ran.out.splitlines()
        self.assertEqual((said[-2], ran.code, ran.err), ("shell matrix: 1 difference(s)", 1, ""), ran)
        self.assertIn(why, said[-1])
        ran = self.matrix("--print-commands")
        self.assertEqual((ran.code, ran.err), (1, ""), ran)
        self.assertIn(why, ran.out)


class LiveTest(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("CLAUDE_SETUP_LIVE") == "1", "set CLAUDE_SETUP_LIVE=1 (after install from main)")
    def test_matrix_live(self):
        self.assertEqual(shell_matrix.main([]), 0)


if __name__ == "__main__":
    unittest.main()
