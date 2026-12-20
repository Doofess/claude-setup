import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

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
        lines = shell_matrix.compare(matrix(**{s: bad for s in shell_matrix.SHELLS}))
        self.assertTrue(any("Python version" in l and "FAIL" in l for l in lines))

    def test_missing_shell_is_a_failure(self):
        lines = shell_matrix.compare(matrix(cmd={"missing": True}))
        self.assertEqual(len(lines), 1)
        self.assertIn("cmd", lines[0])
        self.assertIn("missing", lines[0])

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


def probe_with(check_reply, **kw):
    """probe('cmd') with run_in faked: the install check gets check_reply, everything else succeeds quietly."""
    def fake(shell, command, timeout=shell_matrix.TIMEOUT):
        return check_reply if "-Check" in command else (0, "", "")

    with mock.patch.dict(shell_matrix.SHELLS, {"cmd": ["cmd", "/c"]}), mock.patch.object(shell_matrix, "run_in", fake):
        return shell_matrix.probe("cmd", **kw)


class FailuresTest(unittest.TestCase):
    def test_failures_without_a_row_are_reported(self):
        bad = result(failures=["status bar: x"])
        lines = shell_matrix.compare(matrix(**{s: bad for s in shell_matrix.SHELLS}))
        self.assertTrue(any("status bar: x" in l for l in lines), lines)

    def test_failure_line_names_the_shells_it_occurs_in(self):
        lines = shell_matrix.compare(matrix(cmd=result(failures=["session cards mod: broke"])))
        mine = [l for l in lines if "session cards mod: broke" in l]
        self.assertEqual(len(mine), 1)
        self.assertIn("cmd", mine[0])
        self.assertNotIn("pwsh", mine[0])

    def test_same_experience_failures_are_not_repeated(self):
        bad = result(rows=row("FAIL"), exit=1, failures=["same experience: Python version: expected 3.x, got ?"])
        lines = shell_matrix.compare(matrix(**{s: bad for s in shell_matrix.SHELLS}))
        self.assertFalse(any("expected 3.x, got" in l for l in lines), lines)
        self.assertFalse(any("exit" in l for l in lines), lines)

    def test_nonzero_exit_without_a_reason_is_reported(self):
        lines = shell_matrix.compare(matrix(cmd=result(exit=1)))
        self.assertTrue(any("cmd" in l and "exit" in l for l in lines), lines)

    def test_probe_keeps_the_failures(self):
        res = probe_with((1, '{"rows": [], "failures": ["status bar: x"]}', ""))
        self.assertEqual(res["failures"], ["status bar: x"])


class FlagsTest(unittest.TestCase):
    def test_every_shell_runs_the_check_with_no_flag(self):
        for shell in shell_matrix.SHELL_NAMES:
            self.assertTrue(shell_matrix.commands(shell)["install"].endswith("-Check -Json"), shell)

    def test_a_flag_an_older_install_recorded_never_reaches_the_check(self):
        # #418 (spec #409), as -KeepScheme since #324: -KeepFont and -SkipFont do nothing, so no flag decides what a
        # check expects, and an older state file's record of one is not read. The probe runs in a child Python whose
        # home is a scratch folder holding such a record, its shell commands faked, so this PC's ~/.claude stays out.
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import shell_matrix as m; seen = []; "
                "m.SHELLS['cmd'] = ['cmd', '/c']; m.run_in = lambda shell, command, timeout=0: seen.append(command) or (0, '', ''); "
                "m.probe('cmd'); print([c for c in seen if '-Check' in c][0])")
        with tempfile.TemporaryDirectory() as home:
            os.makedirs(os.path.join(home, ".claude"))
            with open(os.path.join(home, ".claude", "claude-setup-state.json"), "w", encoding="utf-8") as f:
                json.dump({"repo": "C:/x", "flags": ["-KeepFont", "-SkipFont"]}, f)
            env = dict(os.environ, USERPROFILE=home, HOME=home)
            proc = subprocess.run([sys.executable, "-c", code, os.path.dirname(shell_matrix.__file__)],
                                  capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(proc.stdout.strip().endswith("-Check -Json"), proc.stdout)


# Stands in for install.ps1: what engine ran it, the path it ran as, and its arguments, then a failing exit.
STUB = ("[Console]::Out.WriteLine((@{ edition = [string]$PSVersionTable.PSEdition; path = $PSCommandPath; "
        "args = ($args -join '|') } | ConvertTo-Json -Compress))\nexit 3\n")


class InstallCommandTest(unittest.TestCase):
    """#338 (Q122, Q123): no launcher; each shell types `pwsh -NoProfile -File "<repo>\\install.ps1" -Check -Json`."""

    @unittest.skipUnless(os.name == "nt" and shell_matrix._pwsh(), "Windows with PowerShell 7 only")
    def test_every_shell_runs_install_ps1_under_pwsh_from_a_spaced_folder_with_quotes(self):
        # #115: through cmd's /c rule a quoted path with a space lost its quotes; the folder holds a space and a '.
        with tempfile.TemporaryDirectory(prefix="matrix test o'") as tmp:
            with open(os.path.join(tmp, "install.ps1"), "w", encoding="ascii", newline="\n") as f:
                f.write(STUB)
            paths = {}
            with mock.patch.object(shell_matrix, "REPO", shell_matrix.Path(tmp)):
                for shell in shell_matrix.SHELL_NAMES:
                    if not shell_matrix.SHELLS[shell]:
                        continue
                    with self.subTest(shell=shell):
                        code, out, err = shell_matrix.run_in(shell, shell_matrix.commands(shell)["install"], timeout=120)
                        doc = shell_matrix.last_json(out)
                        self.assertIsNotNone(doc, out + err)
                        self.assertEqual((doc["edition"], doc["args"]), ("Core", "-Check|-Json"))
                        self.assertNotEqual(code, 0)   # both PowerShells turn exit 3 into 1 under -Command
                        paths[shell] = doc["path"]
            # The same path in every shell, so no row reads the repo differently in one of them.
            self.assertEqual(set(paths.values()), {os.path.join(tmp, "install.ps1")}, paths)


class RunInTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cmd"), "cmd is missing")
    def test_timeout_kills_a_hung_grandchild(self):
        start = time.time()
        with self.assertRaises(subprocess.TimeoutExpired):
            shell_matrix.run_in("cmd", "ping -n 30 127.0.0.1", timeout=2)
        self.assertLess(time.time() - start, 10)


class ReasonTest(unittest.TestCase):
    def test_missing_json_line_carries_the_stderr_reason(self):
        res = probe_with((1, "", "boom\n'python' not found on PATH\n"))
        self.assertTrue(any("'python' not found on PATH" in e for e in res["errors"]), res["errors"])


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
                "m.SHELLS = {'pwsh': 'x'}; m.probe = lambda s: {'rows': [], 'python': 'C:/\\u05d0/python.exe 3.13.1'}; "
                "sys.exit(m.main([]))")
        env = {k: v for k, v in os.environ.items() if k != "PYTHONUTF8"}
        env["PYTHONIOENCODING"] = "cp1252"
        proc = subprocess.run([sys.executable, "-c", code, os.path.dirname(shell_matrix.__file__)],
                              capture_output=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        self.assertIn("C:/\u05d0/python.exe", proc.stdout.decode("utf-8"))


class LiveTest(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("CLAUDE_SETUP_LIVE") == "1", "set CLAUDE_SETUP_LIVE=1 (after install from main)")
    def test_matrix_live(self):
        self.assertEqual(shell_matrix.main([]), 0)


if __name__ == "__main__":
    unittest.main()
