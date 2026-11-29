"""The roster's hook scripts (.claude/hooks): each is fed the JSON Claude Code gives a hook on stdin.
Exit 2 with a reason on stderr is a refusal (a guard) or feedback (the edit check); exit 0 lets the call through."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, ".claude", "hooks")
CHECK_EDIT = os.path.join(HOOKS, "check_edit.py")
GIT_GUARD = os.path.join(HOOKS, "git_guard.py")
DEMO_GUARD = os.path.join(HOOKS, "demo_guard.py")
NOTES_GUARD = os.path.join(HOOKS, "notes_guard.py")
PR = "gh pr "  # joined below, so no line of this file holds a whole PR command


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_hook(script, payload, *args, raw=None):
    """Run a hook the way the agent files do (python -I -S) and return (exit code, stderr)."""
    text = raw if raw is not None else json.dumps(payload)
    p = subprocess.run([sys.executable, "-I", "-S", script, *args], input=text, capture_output=True, text=True)
    return p.returncode, p.stderr


def shell(command, tool="Bash", cwd=None):
    return {"tool_name": tool, "tool_input": {"command": command}, "cwd": cwd or ROOT}


def write(folder, rel, text):
    path = os.path.join(folder, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n") as f:
        f.write(text)
    return path


def git(cwd, *args):
    subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, check=True)


CHECK = load(CHECK_EDIT, "check_edit") if os.path.isfile(CHECK_EDIT) else None
HAS_RUFF = bool(CHECK and CHECK.find_ruff())
HAS_BIOME = bool(CHECK and shutil.which("node") and CHECK.find_biome(ROOT))
HAS_PS = bool(shutil.which("powershell.exe"))


class CheckEditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hook test ")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        git(self.tmp, "init", "-q")

    def edit(self, name, text):
        path = write(self.tmp, name, text)
        return run_hook(CHECK_EDIT, {"tool_input": {"file_path": path}, "cwd": self.tmp})

    @unittest.skipUnless(HAS_PS, "needs powershell.exe")
    def test_a_ps1_that_51_cannot_parse_comes_back(self):
        code, err = self.edit("bad.ps1", "$x ??= 1\n")
        self.assertEqual(code, 2)
        self.assertIn("bad.ps1:1:", err)

    @unittest.skipUnless(HAS_PS, "needs powershell.exe")
    def test_a_valid_ps1_passes(self):
        self.assertEqual(self.edit("good.ps1", "Write-Output 1\n"), (0, ""))

    @unittest.skipUnless(HAS_RUFF, "needs ruff")
    def test_a_python_lint_finding_comes_back(self):
        code, err = self.edit("m.py", "import os\n")
        self.assertEqual(code, 2)
        self.assertIn("F401", err)

    @unittest.skipUnless(HAS_RUFF, "needs ruff")
    def test_clean_python_passes(self):
        self.assertEqual(self.edit("m.py", "X = 1\n"), (0, ""))

    def test_other_files_pass(self):
        self.assertEqual(self.edit("notes.md", "# hi\n"), (0, ""))

    def test_a_missing_file_passes(self):
        payload = {"tool_input": {"file_path": os.path.join(self.tmp, "nope.py")}, "cwd": self.tmp}
        self.assertEqual(run_hook(CHECK_EDIT, payload), (0, ""))

    def test_no_file_path_and_broken_input_pass(self):
        # The edit check is advice: when it cannot tell what was edited, it stays silent.
        self.assertEqual(run_hook(CHECK_EDIT, {"tool_input": {}, "cwd": self.tmp}), (0, ""))
        self.assertEqual(run_hook(CHECK_EDIT, None, raw="not json"), (0, ""))

    def test_a_relative_path_is_read_from_the_hooks_cwd(self):
        write(self.tmp, "notes.md", "# hi\n")
        self.assertEqual(run_hook(CHECK_EDIT, {"tool_input": {"file_path": "notes.md"}, "cwd": self.tmp}), (0, ""))

    @unittest.skipUnless(HAS_RUFF or HAS_PS, "needs ruff or powershell.exe")
    def test_files_outside_a_git_repo_pass(self):
        # Scratch scripts (a temp folder, the session scratchpad) are not this repo's code.
        scratch = tempfile.mkdtemp(prefix="scratch ")
        self.addCleanup(shutil.rmtree, scratch, True)
        for name, text in (("s.ps1", "$x ??= 1\n"), ("s.py", "import os\n")):
            path = write(scratch, name, text)
            self.assertEqual(run_hook(CHECK_EDIT, {"tool_input": {"file_path": path}, "cwd": scratch}), (0, ""), name)

    def mod_file(self, text):
        folder = tempfile.mkdtemp(prefix="_hook_test_", dir=os.path.join(ROOT, "mods"))
        self.addCleanup(shutil.rmtree, folder, True)
        return write(folder, "bad.tsx", text)

    @unittest.skipUnless(HAS_BIOME, "needs node and Biome")
    def test_a_mod_lint_error_comes_back_without_the_notices(self):
        # Biome's notices and warnings come first; only errors may fill the capped output.
        path = self.mod_file("const unused: any = 1\ndebugger;\nif (Math.random() == 1) {}\n")
        code, err = run_hook(CHECK_EDIT, {"tool_input": {"file_path": path}, "cwd": ROOT})
        self.assertEqual(code, 2)
        self.assertIn("noDebugger", err)
        self.assertIn("noDoubleEquals", err)
        self.assertNotIn("deprecated", err)
        # Only the findings: Biome's own summary lines would spend the builder's context on nothing.
        self.assertEqual([ln for ln in err.splitlines() if "lint/" not in ln], [])

    @unittest.skipUnless(HAS_BIOME, "needs node and Biome")
    def test_ts_outside_mods_passes(self):
        self.assertEqual(self.edit("x.ts", "debugger;\n"), (0, ""))

    def test_biome_is_looked_up_in_the_worktree_then_the_leads_checkout_then_the_main_one(self):
        # A fresh worktree has no node_modules (gitignored), so the builder borrows another checkout's Biome.
        def biome_in(folder):
            return write(folder, "node_modules/@biomejs/biome/bin/biome", "")

        worktree, lead, main = (os.path.join(self.tmp, n) for n in ("worktree", "lead", "main"))
        for folder in (worktree, lead, main):
            os.makedirs(folder)
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": lead}), mock.patch.object(CHECK, "main_checkout", lambda root: main):
            self.assertIsNone(CHECK.find_biome(worktree))
            in_main = biome_in(main)
            self.assertEqual(CHECK.find_biome(worktree), in_main)
            in_lead = biome_in(lead)
            self.assertEqual(CHECK.find_biome(worktree), in_lead)
            in_worktree = biome_in(worktree)
            self.assertEqual(CHECK.find_biome(worktree), in_worktree)

    def test_the_main_checkout_of_a_worktree_is_found(self):
        main = os.path.join(self.tmp, "main")
        os.makedirs(main)
        git(main, "init", "-q")
        git(main, "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "commit.gpgsign=false",
            "commit", "-q", "--allow-empty", "-m", "init")
        worktree = os.path.join(self.tmp, "wt")
        git(main, "worktree", "add", "-q", worktree)
        self.assertEqual(os.path.normcase(os.path.realpath(CHECK.main_checkout(worktree))),
                         os.path.normcase(os.path.realpath(main)))

    def test_tool_output_is_read_as_utf8(self):
        # Biome's box lines are not in cp1252; a PC on the default code page would fail to decode them.
        seen = {}
        with mock.patch.object(CHECK.subprocess, "run", lambda *a, **k: seen.update(k)):
            CHECK.run(["x"])
        self.assertEqual((seen.get("encoding"), seen.get("errors")), ("utf-8", "replace"))


class GuardCase(unittest.TestCase):
    script = ""
    args = ()

    def refused(self, command, tool="Bash", cwd=None):
        code, err = run_hook(self.script, shell(command, tool, cwd), *self.args)
        self.assertEqual(code, 2, "let through: " + command)
        self.assertIn("Why:", err, command)  # the reason travels with every refusal
        return err

    def allowed(self, command, tool="Bash", cwd=None):
        self.assertEqual(run_hook(self.script, shell(command, tool, cwd), *self.args), (0, ""), "refused: " + command)

    def fails_closed(self):
        # A hook that crashes (exit 1) lets the call through, so a guard turns its own trouble into a refusal.
        for raw in ("", "not json", "[1, 2]"):
            code, err = run_hook(self.script, None, *self.args, raw=raw)
            self.assertEqual(code, 2, repr(raw))
            self.assertIn("guard", err)


class BuilderGitGuardTest(GuardCase):
    script, args = GIT_GUARD, ("builder",)

    def test_every_push_is_refused(self):
        for command in (
            "git push",
            "git push origin my-branch",
            "git push -u origin HEAD",
            "git -C C:/dev/x push origin b",
            "git -c push.default=current push",
            "git --no-pager push",
            "git.exe push",
            "cd sub && git push origin b",
            "git add -A; git commit -m x; git push",
        ):
            self.refused(command)
            self.refused(command, tool="PowerShell")

    def test_pr_writes_are_refused(self):
        for verb in ("create --fill", "merge 12 --squash", "close 12", "edit 12 --title x", "ready 12", "comment 12 -b x", "review 12 --approve", "reopen 12"):
            self.refused(PR + verb)

    def test_local_git_and_reads_pass(self):
        for command in (
            "git status -sb",
            "git commit -m 'Refs #78'",
            "git merge worktree-matt-bootstrap",
            "git reset --hard worktree-matt-bootstrap",
            "git log --oneline -5",
            "git stash push -u -m tag",
            "git fetch origin",
            "git config push.default",
            "gh issue view 78",
            PR + "view 12 --json files",
            PR + "list --state merged",
            PR + "diff 12",
            "python -m unittest tests.test_statusbar -q",
            "grep -n pushd install.ps1",
        ):
            self.allowed(command)

    def test_a_non_shell_call_passes(self):
        self.assertEqual(run_hook(GIT_GUARD, {"tool_name": "Read", "tool_input": {"file_path": "x"}}, "builder"), (0, ""))

    def test_it_fails_closed(self):
        self.fails_closed()

    def test_an_unknown_profile_refuses(self):
        for args in ((), ("nobody",)):
            code, err = run_hook(GIT_GUARD, shell("git status"), *args)
            self.assertEqual(code, 2)
            self.assertIn("profile", err)


class MergerGitGuardTest(GuardCase):
    script, args = GIT_GUARD, ("merger",)

    def repo_on(self, branch):
        repo = tempfile.mkdtemp(prefix="guard repo ")
        self.addCleanup(shutil.rmtree, repo, True)
        git(repo, "init", "-q", "-b", branch)
        return repo

    def test_a_plain_push_of_the_integration_branch_passes(self):
        for command in (
            "git push origin worktree-matt-bootstrap",
            "git push -u origin worktree-matt-bootstrap",
            "git push origin worktree-matt-bootstrap:worktree-matt-bootstrap",
            "git push origin maintenance",  # a branch whose name only starts like main
            "git push origin fix/main-menu",
        ):
            self.allowed(command)

    def test_a_forced_push_is_refused(self):
        for command in (
            "git push --force origin b",
            "git push -f origin b",
            "git push origin b -f",
            "git push -uf origin b",
            "git push --force-with-lease origin b",
            "git push --force-with-lease=b:abc origin b",
            "git push --force-if-includes origin b",
            "git push origin +b",
            "git push origin +b:b",
            "git push --mirror origin",
            "git -C C:/dev/x push --force origin b",
        ):
            self.refused(command)

    def test_a_push_to_main_is_refused(self):
        for command in (
            "git push origin main",
            "git push origin master",
            "git push origin HEAD:main",
            "git push origin b:main",
            "git push origin b:refs/heads/main",
            "git push origin refs/heads/main",
            "git push -u origin main",
            "git push origin b main",
            "git push origin 'main'",
            'git push origin "b:main"',
            "git push --all origin",
            "git status && git push origin main",
        ):
            self.refused(command)

    def test_a_push_that_names_no_branch_is_refused(self):
        # Which branch a bare push sends depends on where the shell stands, which the guard cannot see.
        for command in ("git push", "git push origin", "git push -u origin", "git push origin HEAD", "git push origin @"):
            err = self.refused(command)
            self.assertIn("name the branch", err)

    def test_deleting_a_remote_branch_is_refused(self):
        for command in ("git push origin --delete b", "git push -d origin b", "git push origin :b"):
            self.refused(command)

    def test_the_pr_merge_command_is_refused(self):
        self.refused(PR + "merge 12 --squash")
        self.refused(PR + "merge https://github.com/o/r/pull/1 --auto", tool="PowerShell")
        self.refused("gh api -X PUT repos/o/r/pulls/12/merge")

    def test_moving_to_main_is_refused(self):
        for command in ("git checkout main", "git switch main", "git checkout -B main", "git switch -C master", "git -C x checkout main"):
            self.refused(command)

    def test_changing_history_while_on_main_is_refused(self):
        on_main = self.repo_on("main")
        for command in ("git merge --no-ff b", "git commit -m x", "git reset --hard HEAD~1", "git pull", "git rebase b", "git cherry-pick abc", "git revert abc"):
            self.refused(command, cwd=on_main)

    def test_the_same_commands_pass_on_the_integration_branch(self):
        on_branch = self.repo_on("worktree-matt-bootstrap")
        for command in (
            "git merge --no-ff worktree-agent-1",
            "git commit -m 'merge'",
            "git reset --hard HEAD~1",
            "git merge --abort",
            "git worktree remove ../x",
            "git branch -d worktree-agent-1",
            "git status -sb",
            "git checkout -- README.md",
            "git diff main...HEAD",
            "git log main..HEAD --oneline",
            "git merge-base --is-ancestor main HEAD",
            "python -m unittest discover -s tests -q",
            "claude plugin test mods/session-cards",
            PR + "view 12",
        ):
            self.allowed(command, cwd=on_branch)

    def test_reads_pass_on_main(self):
        on_main = self.repo_on("main")
        for command in ("git status -sb", "git log --oneline -3", "git diff", "git fetch origin"):
            self.allowed(command, cwd=on_main)

    def test_it_fails_closed(self):
        self.fails_closed()


class DemoGuardTest(GuardCase):
    script = DEMO_GUARD

    def test_a_stop_without_the_demos_token_is_refused(self):
        for command in (
            "Stop-Process -Id 1234 -Force",
            "Stop-Process -Name claude",
            "Get-Process claude | Stop-Process",
            "spps 1234",
            "kill 1234",
            "kill -9 1234",
            "pkill -f claude",
            "killall node",
            "taskkill /PID 1234 /F",
            "taskkill.exe /im claude.exe /f",
            "tskill 1234",
            "(Get-Process -Id 1234).Kill()",
            "$p.CloseMainWindow()",
            "wmic process where name='claude.exe' call terminate",
            "Get-CimInstance Win32_Process | Invoke-CimMethod -MethodName Terminate",
            "stop-process -id 1234",
        ):
            self.refused(command, tool="PowerShell")
            self.refused(command)

    def test_stopping_the_demo_by_its_token_passes(self):
        self.allowed(
            "Get-CimInstance Win32_Process -Filter \"Name='claude.exe'\" | "
            "Where-Object { $_.CommandLine -and $_.CommandLine.Contains('livecheck-ab12') } | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }", tool="PowerShell")

    def test_windows_terminal_is_never_stopped_even_beside_the_token(self):
        for name in ("WindowsTerminal", "windowsterminal.exe", "wt.exe", "OpenConsole", "conhost"):
            self.refused("Get-Process %s | Stop-Process # livecheck-ab12" % name, tool="PowerShell")
            self.refused("taskkill /im %s /f; echo livecheck-ab12" % name)

    def test_a_stop_by_the_name_claude_is_refused_even_beside_the_token(self):
        for command in (
            "Stop-Process -Name claude -Force # livecheck-ab12",
            "Stop-Process -Name 'claude.exe' # livecheck-ab12",
            "Get-Process claude | Stop-Process # livecheck-ab12",
            "Get-Process -Name claude* | Stop-Process # livecheck-ab12",
            "taskkill /f /im claude.exe & echo livecheck-ab12",
            "pkill claude; echo livecheck-ab12",
            "killall claude.exe; echo livecheck-ab12",
        ):
            self.refused(command, tool="PowerShell")

    def test_the_capture_and_ordinary_commands_pass(self):
        for command in (
            "pwsh -NoProfile -File .claude/skills/live-check/capture.ps1 -Out C:/t/a.png -Worktree C:/dev/x -Keep",
            "pwsh -NoProfile -File .claude/skills/live-check/engine.ps1 -Pattern skillOverrides",
            "timeout 120 python -m http.server 8123",
            "Get-Process claude | Select-Object Id, StartTime",
            "Get-CimInstance Win32_Process -Filter \"Name='WindowsTerminal.exe'\" | Select-Object ProcessId",
            "cat .claude/skills/live-check/SKILL.md",
            "ls ~/.claude/skills",
            "Remove-Item -Recurse .playwright-mcp",
        ):
            self.allowed(command, tool="PowerShell")
            self.allowed(command)

    def test_it_fails_closed(self):
        self.fails_closed()


class NotesGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="notes test ")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "wiki", "shared", "notes", "claude-code")  # not created: Write makes it

    def write_to(self, path, cwd=None, root=None):
        payload = {"tool_name": "Write", "tool_input": {"file_path": path, "content": "x"}, "cwd": cwd or ROOT}
        return run_hook(NOTES_GUARD, payload, root or self.root)

    def test_a_file_in_the_notes_folder_passes(self):
        self.assertEqual(self.write_to(os.path.join(self.root, "2026-11-29-levers.md")), (0, ""))
        self.assertEqual(self.write_to(os.path.join(self.root, "sub", "a.md")), (0, ""))

    def test_slashes_case_and_a_trailing_slash_do_not_matter(self):
        root = self.root.replace("\\", "/") + "/"
        path = os.path.join(self.root, "a.md")
        self.assertEqual(self.write_to(path.replace("\\", "/"), root=root), (0, ""))
        if os.name == "nt":
            self.assertEqual(self.write_to(path.upper(), root=root.lower()), (0, ""))

    def test_a_file_anywhere_else_is_refused(self):
        for path in (
            os.path.join(ROOT, "README.md"),
            os.path.join(self.tmp, "wiki", "shared", "page.md"),
            os.path.join(self.tmp, "wiki", "shared", "notes", "windows", "a.md"),
            os.path.join(self.root + "-other", "a.md"),  # a sibling whose name starts the same
            os.path.join(self.root, "..", "..", "page.md"),
            os.path.join(os.path.expanduser("~"), ".claude", "settings.json"),
        ):
            code, err = self.write_to(path)
            self.assertEqual(code, 2, path)
            self.assertIn("Why:", err)
            self.assertIn(self.root.replace("\\", "/").lower(), err.replace("\\", "/").lower())  # says where notes go

    def test_a_relative_path_is_read_from_the_hooks_cwd(self):
        os.makedirs(self.root)
        self.assertEqual(self.write_to("a.md", cwd=self.root), (0, ""))
        self.assertEqual(self.write_to("a.md", cwd=ROOT)[0], 2)

    def test_it_fails_closed(self):
        for raw in ("", "not json", "[1]", json.dumps({"tool_name": "Write", "tool_input": {}})):
            code, err = run_hook(NOTES_GUARD, None, self.root, raw=raw)
            self.assertEqual(code, 2, raw)
            self.assertIn("guard", err)
        code, err = run_hook(NOTES_GUARD, {"tool_name": "Write", "tool_input": {"file_path": os.path.join(self.root, "a.md")}})
        self.assertEqual(code, 2)  # no notes folder given
        self.assertIn("guard", err)


if __name__ == "__main__":
    unittest.main()
