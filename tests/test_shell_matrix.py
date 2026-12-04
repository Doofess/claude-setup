import contextlib
import io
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

# Why: `python -m unittest tests.test_shell_matrix` from the root puts the root on sys.path, not tests/ (#91).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_install import ENGINES, ps_functions, run_engine


def result(**over):
    r = {
        "missing": False,
        "exit": 0,
        "rows": [
            {"name": "Python version", "expected": "3.x", "actual": "3.13", "status": "ok"},
            {"name": "Font", "expected": "Nerd", "actual": "Nerd", "status": "kept"},
        ],
        "claude": "2.1.310 (Claude Code)",
        "python": "C:/Python/python.exe 3.13.1",
        "bar_text": "model  ctx 10%",
        "bar_sgr": ["0", "38;5;75"],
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

    def test_status_bar_text_difference(self):
        lines = shell_matrix.compare(matrix(cmd=result(bar_sgr=["0"])))
        self.assertEqual(len(lines), 1)
        self.assertIn("status bar colours differ", lines[0])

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
    def test_recorded_flags_reach_every_install_command(self):
        for shell in ("powershell", "pwsh", "git-bash", "cmd"):
            cmd = shell_matrix.commands(shell, ["-KeepFont"])["install"]
            self.assertTrue(cmd.endswith("-Check -Json -KeepFont"), cmd)

    def test_no_flags_leaves_the_command_alone(self):
        self.assertTrue(shell_matrix.commands("cmd")["install"].endswith("-Check -Json"))

    def test_only_the_three_keep_flags_pass_through(self):
        # -SkipPlugins: a flag older installs recorded in the state file; it no longer exists
        got = shell_matrix.known_flags(["-KeepFont", "-Evil; calc", "-KeepScheme", "-SkipFont", "-SkipPlugins", 3])
        self.assertEqual(got, ["-KeepFont", "-KeepScheme", "-SkipFont"])

    def test_state_file_flags_are_read(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "state.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"repo": "C:/x", "flags": ["-KeepScheme"]}, f)
            self.assertEqual(shell_matrix.recorded_flags(path), ["-KeepScheme"])
            self.assertEqual(shell_matrix.recorded_flags(os.path.join(d, "missing.json")), [])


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

    def test_piped_output_prints_nerd_font_icons(self):
        # Piped, Windows Python uses the ANSI code page: cp1252 unless the PC turned on system-wide UTF-8.
        # cp1252 has no Nerd Font icons, and /setup-check pipes it. PYTHONIOENCODING stands in for that PC.
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import shell_matrix as m; "
                "m.SHELLS = {'pwsh': 'x'}; m.probe = lambda s: {'rows': [], 'bar_text': '\\ue0b0 model'}; "
                "sys.exit(m.main([]))")
        env = {k: v for k, v in os.environ.items() if k != "PYTHONUTF8"}
        env["PYTHONIOENCODING"] = "cp1252"
        proc = subprocess.run([sys.executable, "-c", code, os.path.dirname(shell_matrix.__file__)],
                              capture_output=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        self.assertIn(" model", proc.stdout.decode("utf-8"))


# The home folder the owner rule is given: a space in it, as on the dev PC, so an expanded path must be quoted.
OWNER_HOME = "C:\\Users\\Home Office"
RETIRED_CODE = "import os,sys;sys.path.insert(0,os.path.expanduser('~/.claude'));import statusline;statusline.main()"
OWNER_CASES = [
    ("python -I -S ~/.claude/statusbar.py", "ours"),
    ("python -I -S ~/.claude/statusbar.py --labels", "ours"),
    ("python ~/.claude/statusbar.py", "ours"),
    # Ours, so the merge replaces it, though Git Bash cannot run it: install.ps1's row fails it (Test-BashRunnable).
    ("python -I -S ~\\.claude\\statusbar.py", "ours"),
    ('C:/Python313/python.exe -I -S "C:\\Users\\Home Office\\.claude\\statusbar.py"', "ours"),
    ('python -I -S "c:/users/home office/.claude/statusbar.py" --labels', "ours"),
    ('"C:\\Program Files\\Python313\\python.exe" -I -S ~/.claude/statusbar.py', "ours"),
    # PR #211 review: a statusbar.py anywhere else is the user's own, never ours.
    ("python C:/tools/mybar/statusbar.py", "other"),
    ("python -I -S statusbar.py", "other"),
    ('python "C:\\Users\\Someone Else\\.claude\\statusbar.py"', "other"),
    ("python ~/.claude/x/statusbar.py", "other"),
    ("python -S ~/.claude/statusline.py --icons nerd", "retired"),
    ("python -I -S -c \"import sys;import statusline;statusline.main()\" --icons nerd", "retired"),
    # PR #211 review: the retired installer wrote its interpreter quoted when the path had a space (_find_python).
    ('"C:\\Program Files\\Python313\\python.exe" -S -c "%s" --icons nerd' % RETIRED_CODE, "retired"),
    ('"C:\\Program Files\\Python313\\python.exe" -S -c "%s"' % RETIRED_CODE, "retired"),
    ("python3 -S -c \"%s\"" % RETIRED_CODE, "retired"),
    # PR #211 review round 2: any command naming a statusline.py under .claude, or importing statusline, is retired.
    ('python "C:/Users/Home Office/.claude/statusline.py" --icons nerd', "retired"),
    ("python -X utf8 ~/.claude/statusline.py", "retired"),
    ("py -3 ~/.claude/statusline.py", "retired"),
    ("python ~\\.claude\\statusline.py --icons none", "retired"),
    ("python -S -c \"import os,sys;sys.path.insert(0,'D:/cfg');import statusline;statusline.main()\"", "retired"),
    ("python ~/.claude/ccstatusline.py", "other"),
    ("python ~/.claude/statusline.pyc", "other"),
    ("python -c \"import statusline_extra\"", "other"),
    ('other-app statusline --wrap "python -I -S ~/.claude/statusbar.py"', "other"),
    ("python -I -S ~/.claude/statusbar.py | tee bar.txt", "other"),
    ("python ~/wrap.py ~/.claude/statusbar.py", "other"),
    ("npx -y ccstatusline@latest", "other"),
    ("bash ~/.claude/statusline.sh", "other"),
    ("python ~/.claude/mystatusbar.py", "other"),
]


class BarChildTest(unittest.TestCase):
    """#209: another app's statusLine is not run; the shell's status bar reads kept, naming it, as -Check's row does."""

    def child(self, settings):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "settings.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(settings, f)
            ran = []

            def fake_run(argv, **kw):
                ran.append(argv)
                return subprocess.CompletedProcess(argv, 0, stdout="model  ctx 10%", stderr="")

            out = io.StringIO()
            with mock.patch.object(shell_matrix.subprocess, "run", fake_run), contextlib.redirect_stdout(out):
                shell_matrix.bar_child(settings_path=path)
            return json.loads(out.getvalue()), ran

    def test_another_apps_command_is_kept_and_not_run(self):
        for command, owner in OWNER_CASES:
            if owner != "other":
                continue
            with self.subTest(command=command):
                doc, ran = self.child({"statusLine": {"type": "command", "command": command}})
                self.assertEqual(doc, {"ok": True, "kept": command})
                self.assertEqual(ran, [])

    def test_our_command_still_runs(self):
        doc, ran = self.child({"statusLine": {"command": "python -I -S ~/.claude/statusbar.py"}})
        self.assertEqual(doc["ok"], True)
        self.assertNotIn("kept", doc)
        self.assertEqual(ran[-1][1:], ["-c", "python -I -S ~/.claude/statusbar.py"])

    def test_probe_and_table_read_kept_with_the_command(self):
        command = "npx -y ccstatusline@latest"

        def fake(shell, cmd, timeout=shell_matrix.TIMEOUT):
            if "--bar-child" in cmd:
                return 0, json.dumps({"ok": True, "kept": command}), ""
            return (0, '{"rows": [], "failures": []}', "") if "-Check" in cmd else (0, "", "")

        with mock.patch.dict(shell_matrix.SHELLS, {"cmd": ["cmd", "/c"]}), mock.patch.object(shell_matrix, "run_in", fake):
            res = shell_matrix.probe("cmd")
        self.assertEqual((res["errors"], res["bar_kept"], res["bar_text"]), ([], command, ""))
        res = matrix(**{s: result(bar_text="", bar_sgr=[], bar_kept=command) for s in shell_matrix.SHELLS})
        self.assertEqual(shell_matrix.compare(res), [])
        line = next(l for l in shell_matrix.format_table(res, []).splitlines() if l.startswith("status bar"))
        self.assertEqual(line.split()[2:], ["kept:", *command.split()] * 4)   # after "status bar"


@unittest.skipUnless(ENGINES, "no PowerShell engine on PATH")
class OwnerParityTest(unittest.TestCase):
    def test_the_owner_rule_is_install_ps1s(self):
        with tempfile.TemporaryDirectory() as d:
            script = os.path.join(d, "owner.ps1")
            with open(script, "w", encoding="utf-8") as f:
                f.write("param([string]$InFile)\n$ErrorActionPreference = 'Stop'\n" + ps_functions("Get-StatusLineOwner") +
                        "\n$in = [IO.File]::ReadAllText($InFile, [Text.Encoding]::UTF8) | ConvertFrom-Json\n"
                        "[Console]::Out.Write((ConvertTo-Json -InputObject @(foreach ($c in $in.cases) { Get-StatusLineOwner $c $in.home }) -Compress))\n")
            cases = os.path.join(d, "in.json")
            with open(cases, "w", encoding="utf-8") as f:
                json.dump({"home": OWNER_HOME, "cases": [c for c, _ in OWNER_CASES]}, f)
            for engine in ENGINES:
                with self.subTest(engine=engine[0]):
                    r = run_engine(engine, script, cases)
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    self.assertEqual(json.loads(r.stdout), [o for _, o in OWNER_CASES])
        self.assertEqual([shell_matrix.status_line_owner(c, OWNER_HOME) for c, _ in OWNER_CASES], [o for _, o in OWNER_CASES])


class LiveTest(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("CLAUDE_SETUP_LIVE") == "1", "set CLAUDE_SETUP_LIVE=1 (after install from main)")
    def test_matrix_live(self):
        self.assertEqual(shell_matrix.main([]), 0)


if __name__ == "__main__":
    unittest.main()
