"""The roster's hook scripts (.claude/hooks): each is fed the JSON Claude Code gives a hook on stdin.
Exit 2 with a reason on stderr is a refusal (a guard) or feedback (the edit check); exit 0 lets the call through."""
import importlib.util
import io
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


class MergerGitGuardFolderTest(GuardCase):
    """A history change is judged by the branch of the folder git acts in, not the hook's cwd: the lead's checkout is
    a worktree on the integration branch while the main checkout beside it sits on main."""
    script, args = GIT_GUARD, ("merger",)

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="guard folders ")
        cls.main = os.path.join(cls.tmp, "main checkout")
        os.makedirs(cls.main)
        git(cls.main, "init", "-q", "-b", "main")
        git(cls.main, "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "commit.gpgsign=false",
            "commit", "-q", "--allow-empty", "-m", "init")
        cls.lead = os.path.join(cls.tmp, "lead worktree")
        git(cls.main, "worktree", "add", "-q", "-b", "worktree-matt-bootstrap", cls.lead)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def test_a_history_change_in_the_main_checkout_from_another_folder_is_refused(self):
        main, fwd = self.main, self.main.replace("\\", "/")
        for command, tool in (
            ('git -C "%s" merge --no-ff b' % main, "PowerShell"),
            ('git -C "%s" reset --hard HEAD~1' % fwd, "Bash"),
            ("git -C '%s' commit -m x" % fwd, "Bash"),
            ('cd "%s"; git reset --hard HEAD~1' % main, "PowerShell"),
            ('cd "%s" && git rebase b' % fwd, "Bash"),
            ('Set-Location "%s"; git cherry-pick abc' % main, "PowerShell"),
            ('Set-Location -Path "%s"; git revert abc' % main, "PowerShell"),
            ('pushd "%s" && git merge b' % fwd, "Bash"),
            ('git --git-dir "%s/.git" reset --hard HEAD~1' % fwd, "Bash"),
            ('git --git-dir="%s/.git" --work-tree="%s" commit -m x' % (fwd, fwd), "Bash"),
            ('cd "%s"; git -C .. -C "main checkout" merge b' % self.lead, "PowerShell"),  # stacked, relative -C
            ('git status; cd "%s"; git pull' % main, "PowerShell"),
        ):
            err = self.refused(command, tool=tool, cwd=self.lead)
            self.assertIn("on main", err, command)

    def test_the_same_commands_pass_in_the_leads_checkout(self):
        lead = self.lead
        for command, tool in (
            ("git merge --no-ff b", "Bash"),
            ('git -C "%s" merge --no-ff b' % lead, "PowerShell"),
            ('cd "%s"; git reset --hard HEAD~1' % lead, "PowerShell"),
            ('cd "%s" && git commit -m x' % lead.replace("\\", "/"), "Bash"),
            ('git -C "%s" status -sb' % self.main, "PowerShell"),  # reads in the main checkout pass
            ('cd "%s"; git log --oneline -3' % self.main, "PowerShell"),
        ):
            self.allowed(command, tool=tool, cwd=lead)
        self.allowed('git -C "%s" merge --no-ff b' % lead, tool="PowerShell", cwd=self.main)

    def test_a_history_change_in_a_folder_it_cannot_resolve_is_refused(self):
        for command, tool in (
            ("cd $repo; git reset --hard HEAD~1", "PowerShell"),
            ('git -C "$MAIN" merge b', "Bash"),
            ("cd -; git merge b", "Bash"),
            ("(cd x && git commit -m y)", "Bash"),
            ('bash -c "cd x && git reset --hard"', "Bash"),
            ("popd; git rebase b", "PowerShell"),
            ("GIT_DIR=/c/x/.git git reset --hard", "Bash"),
            ("$env:GIT_DIR = 'C:/x/.git'; git commit -m y", "PowerShell"),
            ('git -C "%s" merge b' % os.path.join(self.tmp, "missing"), "PowerShell"),
        ):
            err = self.refused(command, tool=tool, cwd=self.lead)
            self.assertIn("cannot tell", err, command)
        for command in ("cd $repo; git status", "git -C $MAIN log --oneline"):  # reads there pass
            self.allowed(command, tool="PowerShell", cwd=self.lead)


class MergerGitGuardMainRefTest(GuardCase):
    """Main's ref moves without main being checked out: git branch, git update-ref, a fetch into main, a glob push."""
    script, args = GIT_GUARD, ("merger",)

    def test_moving_mains_ref_from_another_branch_is_refused(self):
        for command in (
            "git branch -f main HEAD",
            "git branch -f master worktree-matt-bootstrap",
            "git branch --force main HEAD",
            "git branch -M main",
            "git branch -m main old-main",
            "git branch -m worktree-matt-bootstrap main",
            "git branch -D main",
            "git -C x branch -f main HEAD",
            "git update-ref refs/heads/main HEAD",
            "git update-ref -m x refs/heads/master HEAD",
            "git update-ref -d refs/heads/main",
            "git update-ref --stdin",
            "git fetch origin main:main",
            "git fetch . HEAD:main",
            "git pull origin main:main",
        ):
            self.refused(command)
            self.refused(command, tool="PowerShell")

    def test_a_push_by_glob_or_of_main_is_refused(self):
        for command in (
            "git push origin 'refs/heads/*:refs/heads/*'",
            'git push origin "*:*"',
            "git push origin refs/heads/*",
            "git push origin main:worktree-matt-bootstrap",
            "git push origin refs/heads/master:b",
        ):
            self.refused(command)

    def test_moving_head_by_update_ref_on_main_is_refused(self):
        repo = tempfile.mkdtemp(prefix="guard repo ")
        self.addCleanup(shutil.rmtree, repo, True)
        git(repo, "init", "-q", "-b", "main")
        self.refused("git update-ref HEAD abc", cwd=repo)

    def test_branch_and_ref_commands_that_leave_main_alone_pass(self):
        repo = tempfile.mkdtemp(prefix="guard repo ")
        self.addCleanup(shutil.rmtree, repo, True)
        git(repo, "init", "-q", "-b", "worktree-matt-bootstrap")
        for command in (
            "git branch -d worktree-agent-1",
            "git branch -f worktree-agent-1 main",  # the agent branch moves to main's commit; main stays
            "git branch worktree-agent-2 main",
            "git branch --merged main",
            "git branch --contains main",
            "git branch --list main",
            "git branch -a",
            "git update-ref refs/heads/worktree-agent-1 HEAD",
            "git update-ref HEAD abc",
            "git fetch origin main",
            "git fetch origin main:refs/remotes/origin/main",
            "git fetch origin '+refs/heads/*:refs/remotes/origin/*'",
        ):
            self.allowed(command, cwd=repo)


class BuilderGitGuardSpellingTest(GuardCase):
    """git is git after global options that take a value, and by any path to it."""
    script, args = GIT_GUARD, ("builder",)

    def test_a_push_after_global_options_with_a_value_is_refused(self):
        for command in (
            "git --git-dir .git push",
            "git --git-dir=.git push origin b",
            "git --work-tree . push",
            "git --namespace x push origin b",
            "git -c k=v push",
            'git -c "user.name=a b" push',
            "git -C C:/dev/x -C sub push origin b",
            'git -C "C:/a b" --no-pager push',
            "git --git-dir .git --work-tree . -c k=v push origin b",
        ):
            self.refused(command)
            self.refused(command, tool="PowerShell")

    def test_git_by_a_full_or_quoted_path_is_still_git(self):
        for command, tool in (
            ('"C:\\Program Files\\Git\\cmd\\git.exe" push origin x', "Bash"),
            ('& "C:\\Program Files\\Git\\cmd\\git.exe" push origin x', "PowerShell"),
            ("& 'C:\\Program Files\\Git\\cmd\\git.exe' push", "PowerShell"),
            ('"C:/Program Files/Git/cmd/git.exe" --git-dir .git push', "Bash"),
            ("C:/Git/cmd/git.exe push origin x", "Bash"),
            ("C:\\Git\\cmd\\git.exe push origin x", "PowerShell"),
            ("/usr/bin/git push", "Bash"),
            ("/c/Program\\ Files/Git/cmd/git push", "Bash"),
            ("git.exe push", "PowerShell"),
            ("GIT.EXE push origin x", "PowerShell"),
            ('bash -c "git push origin x"', "Bash"),
            ("echo $(git push origin x)", "Bash"),
        ):
            self.refused(command, tool=tool)

    def test_reads_by_those_spellings_pass(self):
        for command, tool in (
            ('"C:\\Program Files\\Git\\cmd\\git.exe" status', "Bash"),
            ('& "C:\\Program Files\\Git\\cmd\\git.exe" log --oneline -3', "PowerShell"),
            ("git --git-dir .git log", "Bash"),
            ("git --work-tree . status", "PowerShell"),
            ("C:/Git/cmd/git.exe fetch origin", "Bash"),
            ("cat .git/config", "Bash"),
            ("ls C:/dev/claude-setup/.git", "PowerShell"),
        ):
            self.allowed(command, tool=tool)


class MergerGitGuardFalseRefusalTest(GuardCase):
    """Correct merger commands that must pass."""
    script, args = GIT_GUARD, ("merger",)

    def test_a_push_with_repo_is_refused(self):
        # Round 3 replaced round 1's --repo parsing: the merger pushes only `git push origin <branch>`.
        for command in ("git push --repo origin worktree-matt-bootstrap", "git push --repo=origin worktree-matt-bootstrap",
                        "git push --repo origin main", "git push --repo=origin master", "git push --repo origin",
                        "git push --repo=origin"):
            self.refused(command)

    def test_restoring_files_from_main_is_not_moving_to_main(self):
        for command in (
            "git checkout main -- file.txt",
            "git checkout main -- a.txt b/c.txt",
            "git restore --source main file.txt",
            "git restore --source=main -- file.txt",
            "git restore -s main file.txt",
        ):
            self.allowed(command)
        for command in ("git checkout main --", "git checkout main", "git checkout main file.txt", "git switch main --"):
            self.refused(command)


class GitGuardEncodingTest(unittest.TestCase):
    """Claude Code sends UTF-8; `python -I -S` ignores PYTHONUTF8, so a text stdin would decode it with the code page."""
    TEXT = "\u25cf \u2550 \u05e9\u05dc\u05d5\u05dd"  # ● ═ and Hebrew: UTF-8 bytes 0x8F, 0x90, 0x9D, which cp1252 lacks

    def payload(self, command):
        return json.dumps(shell(command), ensure_ascii=False).encode("utf-8")

    def run_bytes(self, profile, command):
        p = subprocess.run([sys.executable, "-I", "-S", GIT_GUARD, profile], input=self.payload(command),
                           capture_output=True)
        return p.returncode, p.stderr.decode("utf-8", "replace")

    def test_the_payload_holds_bytes_cp1252_cannot_decode(self):
        data = self.payload(self.TEXT)
        for byte in (0x8F, 0x90, 0x9D):
            self.assertIn(byte, data)
        with self.assertRaises(UnicodeDecodeError):
            data.decode("cp1252")

    def test_utf8_input_passes_under_python_I_S(self):
        self.assertEqual(self.run_bytes("builder", "git commit -m '%s'" % self.TEXT), (0, ""))
        self.assertEqual(self.run_bytes("merger", "git status # %s" % self.TEXT), (0, ""))
        code, err = self.run_bytes("builder", "git push origin x # %s" % self.TEXT)
        self.assertEqual(code, 2)
        self.assertIn("Why:", err)

    def test_stdin_is_read_as_utf8_bytes_whatever_its_text_encoding(self):
        # In process, with a cp1252 text layer over the same bytes: the guard must read the bytes beneath it.
        guard = load(GIT_GUARD, "git_guard_encoding")
        tmp = tempfile.mkdtemp(prefix="guard stdin ")
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, "in.json")
        with open(path, "wb") as f:
            f.write(self.payload("git commit -m '%s'" % self.TEXT))
        with open(path, encoding="cp1252") as stdin, open(os.path.join(tmp, "err.txt"), "w") as stderr, \
                mock.patch.object(sys, "stdin", stdin), mock.patch.object(sys, "stderr", stderr):
            self.assertEqual(guard.main(["git_guard.py", "builder"]), 0)


class GitGuardGhApiTest(GuardCase):
    """A pull request is written, and main moved, through `gh api` as well as `gh pr`: REST, GraphQL, a full path."""
    script = GIT_GUARD
    API = "gh api "  # joined below, as PR is

    def test_gh_writes_are_refused_for_the_builder_and_the_merger(self):
        for command in (
            self.API + "-X PUT repos/Doofess/claude-setup/pulls/80/merge",
            self.API + "repos/Doofess/claude-setup/pulls -f title=x -f head=b -f base=main",
            self.API + "--method PATCH repos/o/r/pulls/80 -f state=closed",
            self.API + "-XPOST repos/o/r/pulls/80/reviews -f event=APPROVE",
            self.API + "--method=PUT repos/o/r/pulls/80/merge",
            self.API + "--input body.json repos/o/r/pulls",
            self.API + "graphql -f query='mutation{mergePullRequest(input:{pullRequestId:\"x\"}){clientMutationId}}'",
            self.API + "graphql -f query='mutation{enablePullRequestAutoMerge(input:{pullRequestId:\"x\"}){clientMutationId}}'",
            self.API + "graphql -f query='mutation { createPullRequest(input: {}) { clientMutationId } }'",
            self.API + "graphql -F query=@merge.graphql",
            self.API + "graphql -f query=\"$(cat q.graphql)\"",
            self.API + "-X PUT repos/o/r/contents/README.md -f message=x -f content=eA==",  # a commit straight onto main
            self.API + "repos/o/r/merges -f base=main -f head=b",
            "gh pr -R o/r merge 80 --squash",
            '"C:\\Program Files\\GitHub CLI\\gh.exe" pr merge 80',
        ):
            for profile in ("builder", "merger"):
                self.args = (profile,)
                self.refused(command)
                self.refused(command, tool="PowerShell")

    def test_gh_reads_pass_for_the_builder_and_the_merger(self):
        for command in (
            self.API + "repos/o/r/pulls/80",
            self.API + "repos/o/r/pulls --jq '.[].number'",
            self.API + "-X GET repos/o/r/pulls -f state=open",
            self.API + "graphql -f query='query{viewer{login}}'",
            PR + "view 80 --json files",
            PR + "list --state merged",
            "gh issue view 78",
        ):
            for profile in ("builder", "merger"):
                self.args = (profile,)
                self.allowed(command)


class MergerGitGuardMainRefRound2Test(GuardCase):
    """A ref of main moved by a listing flag beside a write, or by a short name git expands to refs/heads/main."""
    script, args = GIT_GUARD, ("merger",)

    def test_moving_main_behind_a_listing_flag_or_a_short_ref_is_refused(self):
        for command in (
            "git branch -v -f main HEAD~3",
            "git branch --sort=refname -f main HEAD~3",
            "git branch --format='%(refname)' -f main HEAD",
            "git branch -vv main",
            "git push origin HEAD:heads/main",
            "git push origin b:heads/master",
            "git fetch origin x:heads/main",
            "git pull origin x:heads/main",
            "git update-ref heads/main HEAD",
        ):
            self.refused(command)

    def test_listing_and_remote_tracking_refs_pass(self):
        for command in (
            "git branch -v",
            "git branch -vv --sort=-committerdate",
            "git branch --format='%(refname:short)'",
            "git branch --list -v main",
            "git branch --contains HEAD -v",
            "git push origin fix/main-menu",
            "git fetch origin main:refs/remotes/origin/main",
            "git fetch origin refs/tags/main:refs/tags/main",
        ):
            self.allowed(command)


class MergerGitGuardStartPointTest(GuardCase):
    """main as a new branch's start point is not a move to main; main as the new branch's name is."""
    script, args = GIT_GUARD, ("merger",)

    def test_main_as_a_start_point_passes(self):
        for command in (
            "git checkout -b feature main",
            "git checkout -B feature main",
            "git checkout -bfeature main",
            "git checkout --orphan feature main",
            "git switch -c feature main",
            "git switch -C feature master",
            "git switch --create=feature main",
            "git switch --force-create feature main",
        ):
            self.allowed(command)

    def test_main_as_the_new_branch_is_refused(self):
        for command in (
            "git checkout -b main",
            "git checkout -B main origin/main",
            "git checkout -Bmain",
            "git checkout --orphan main",
            "git switch -c main",
            "git switch -C master feature",
            "git switch --create=main",
        ):
            self.refused(command)


class ScoutGitGuardTest(GuardCase):
    """A scout reads git and GitHub and writes neither, in this repo or the wiki clone."""
    script, args = GIT_GUARD, ("scout",)
    WIKI = "C:/dev/agent-wiki"

    def test_git_and_gh_writes_are_refused(self):
        for command in (
            "git commit -m x",
            "git push origin x",
            "git merge b",
            "git rebase main",
            "git reset --hard",
            "git tag v1",
            "git tag -d v1",
            "git tag -a v1 -m x",
            "git branch x",
            "git branch -D x",
            "git branch -m x y",
            "git branch -u origin/x",
            "git checkout main",
            "git checkout -- notes.md",
            "git switch x",
            "git stash",
            "git stash pop",
            "git add notes.md",
            "git pull",
            "git fetch",
            "git restore notes.md",
            "git clean -fd",
            "git cherry-pick abc",
            "git update-ref refs/heads/x HEAD",
            "git config user.name x",
            "git config --unset user.name",
            "git remote add up https://x",
            "git worktree add ../x",
            "git reflog expire --all",
            "git -c alias.st=push st",
            "git -C %s commit -m notes" % self.WIKI,
            "cd %s && git push" % self.WIKI,
            "Set-Location %s; git add -A; git commit -m x" % self.WIKI,
            PR + "create --fill",
            PR + "merge 1",
            PR + "comment 1 -b x",
            PR + "checkout 1",
            "gh issue create -t x",
            "gh issue comment 1 -b x",
            "gh repo create x",
            "gh repo edit --visibility public",
            "gh repo delete x",
            "gh release create v1",
            "gh workflow run x",
            "gh api -X POST repos/o/r/issues -f title=x",
            "gh api repos/o/r/issues -f title=x",
            "gh api graphql -f query='mutation{addStar(input:{starrableId:\"x\"}){clientMutationId}}'",
        ):
            self.refused(command)
            self.refused(command, tool="PowerShell")

    def test_reads_pass(self):
        for command in (
            "git status -sb",
            "git log --oneline -5",
            "git show HEAD:README.md",
            "git diff main...HEAD",
            "git -C %s log --oneline -3" % self.WIKI,
            "cd %s && git status" % self.WIKI,
            "git branch",
            "git branch -a",
            "git branch -vv",
            "git branch --contains HEAD",
            "git branch --show-current",
            "git tag",
            "git tag -l 'v*'",
            "git tag --contains HEAD",
            "git stash list",
            "git stash show -p",
            "git remote -v",
            "git remote get-url origin",
            "git config --get user.name",
            "git config --list --show-origin",
            "git config user.name",
            "git rev-parse --show-toplevel",
            "git ls-files",
            "git grep -n skillOverrides",
            "git blame README.md",
            "git worktree list",
            "git reflog -5",
            "git --version",
            PR + "view 80",
            PR + "list",
            PR + "diff 80",
            "gh issue view 78",
            "gh repo view",
            "gh release view v1",
            "gh search code skillOverrides",
            "gh api repos/o/r/pulls/80",
            "gh api graphql -f query='query{viewer{login}}'",
            "pwsh -NoProfile -File .claude/skills/live-check/engine.ps1 -Pattern skillOverrides",
            "rg -a 'git\\s+push' claude.exe",
            "$PSVersionTable",
            "Get-ExecutionPolicy -List",
        ):
            self.allowed(command)
            self.allowed(command, tool="PowerShell")

    def test_it_fails_closed(self):
        self.fails_closed()


class GitGuardGhReadOnlyTest(GuardCase):
    """Builders and the merger get gh's read verbs only, on every group, as scouts do: the lead writes to GitHub."""
    script = GIT_GUARD
    PROFILES = ("builder", "merger")

    def test_every_gh_write_is_refused(self):
        for command in (
            "gh release create v1",
            "gh gist create notes.txt",
            "gh repo sync",
            "gh repo fork",
            "gh issue comment 5 --body x",
            "gh issue create -t x",
            "gh label create x",
            "gh workflow run x",
            "gh run rerun 1",
            "gh secret set X",
            "gh alias set m 'pr merge'",
            "gh copilot suggest x",
            PR + "create --fill",
            PR + "comment 1 -b x",
            PR + "checkout 1",
            PR + "edit 1 --title x",
        ):
            for profile in self.PROFILES:
                self.args = (profile,)
                self.refused(command)
                self.refused(command, tool="PowerShell")

    def test_gh_reads_pass(self):
        for command in (
            PR + "view 80",
            PR + "list",
            PR + "diff 80",
            PR + "checks 80",
            PR + "status",
            "gh issue view 78",
            "gh issue list",
            "gh repo view",
            "gh api repos/o/r/pulls/80",
            "gh auth status",
            "gh run view 1",
            "gh run list",
            "gh release view v1",
            "gh search issues x",
            "gh --version",
        ):
            for profile in self.PROFILES:
                self.args = (profile,)
                self.allowed(command)


class BuilderGitGuardPublishTest(GuardCase):
    """A builder publishes through no git command, not only git push."""
    script, args = GIT_GUARD, ("builder",)

    def test_other_ways_to_publish_are_refused(self):
        for command in ("git subtree push --prefix x origin b", "git send-pack origin b", "git http-push https://x b",
                        "git -C sub subtree push -P x origin b"):
            self.refused(command)
            self.refused(command, tool="PowerShell")

    def test_local_subtree_work_passes(self):
        for command in ("git subtree split --prefix x -b y", "git subtree add --prefix x ../lib main"):
            self.allowed(command)


class MergerGitGuardPlainPushTest(GuardCase):
    """The merger pushes one way: `git push [-u] origin <branch>`, a plain branch name that is not main."""
    script, args = GIT_GUARD, ("merger",)

    def test_the_plain_push_passes(self):
        for command in (
            "git push origin worktree-matt-bootstrap",
            "git push -u origin worktree-matt-bootstrap",
            "git push --set-upstream origin worktree-matt-bootstrap",
            "git push -q origin fix/main-menu",
        ):
            self.allowed(command)

    def test_every_other_push_form_is_refused(self):
        for command in (
            "git push origin worktree-matt-bootstrap:worktree-matt-bootstrap",
            "git push origin HEAD:worktree-matt-bootstrap",
            "git push --repo origin worktree-matt-bootstrap",
            "git push --repo=origin worktree-matt-bootstrap",
            "git push upstream worktree-matt-bootstrap",
            "git push https://github.com/o/r worktree-matt-bootstrap",
            "git push . worktree-matt-bootstrap",
            "git push origin worktree-matt-bootstrap other",
            "git push origin refs/heads/worktree-matt-bootstrap",
            "git push origin v1^{}",
            "git push --no-verify origin worktree-matt-bootstrap",
            "git push -o ci.skip origin worktree-matt-bootstrap",
            "git push --follow-tags origin worktree-matt-bootstrap",
            "git push --tags origin",
            "git push --prune origin worktree-matt-bootstrap",
            "git send-pack origin worktree-matt-bootstrap",
            "git http-push https://x worktree-matt-bootstrap",
            "git subtree push --prefix x origin worktree-matt-bootstrap",
        ):
            self.refused(command)


class MergerGitGuardRebaseTest(GuardCase):
    """A rebase's branch argument is checked out first; `-` and `@{-N}` cannot be resolved; filter-branch rewrites."""
    script, args = GIT_GUARD, ("merger",)

    def repo_on(self, branch):
        repo = tempfile.mkdtemp(prefix="guard repo ")
        self.addCleanup(shutil.rmtree, repo, True)
        git(repo, "init", "-q", "-b", branch)
        return repo

    def test_moving_to_main_by_rebase_or_the_previous_branch_is_refused(self):
        on_branch = self.repo_on("worktree-matt-bootstrap")
        for command in (
            "git rebase origin/main main",
            "git rebase --onto x y main",
            "git rebase -i HEAD~3 master",
            "git rebase -s ours x refs/heads/main",
            "git rebase --root main",
            "git rebase x -",
            "git checkout -",
            "git switch -",
            "git checkout @{-1}",
            "git switch --detach @{-2}",
            "git filter-branch --msg-filter cat -- --all",
            "git filter-branch --msg-filter cat main",
        ):
            self.refused(command, cwd=on_branch)

    def test_history_rewrites_on_main_are_refused(self):
        on_main = self.repo_on("main")
        for command in ("git filter-branch --msg-filter cat", "git replace abc def"):
            self.refused(command, cwd=on_main)

    def test_the_same_verbs_pass_on_the_integration_branch(self):
        on_branch = self.repo_on("worktree-matt-bootstrap")
        for command in (
            "git rebase origin/main",
            "git rebase main",
            "git rebase --onto main x",
            "git rebase main worktree-matt-bootstrap",
            "git rebase --continue",
            "git checkout -- -",
            "git checkout @{-1} -- file.txt",
            "git filter-branch --msg-filter cat",
            "git replace -l",
        ):
            self.allowed(command, cwd=on_branch)


class GitGuardGraphqlVariablesTest(GuardCase):
    """A GraphQL query's own `$variables` are not shell substitution; `$(`, `${` and backticks are."""
    script = GIT_GUARD
    QUERY = "gh api graphql -F o=x -f query='query($o: String!) { repository(owner: $o, name: \"r\") { id } }'"

    def test_a_query_with_variables_passes(self):
        for profile in ("scout", "builder", "merger"):
            self.args = (profile,)
            self.allowed(self.QUERY)
            self.allowed(self.QUERY, tool="PowerShell")

    def test_shell_substitution_in_a_query_is_refused(self):
        for command in ('gh api graphql -f query="$(cat q.graphql)"', 'gh api graphql -f query="${Q}"',
                        'gh api graphql -f query="`cat q.graphql`"'):
            for profile in ("scout", "builder", "merger"):
                self.args = (profile,)
                self.refused(command)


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


class DemoGuardSelectionTest(GuardCase):
    """A stop passes only when its process selection holds the demo's token: a CommandLine filter or match."""

    script = DEMO_GUARD
    BY_TOKEN = "Where-Object { $_.CommandLine -and $_.CommandLine.Contains('livecheck-ab12') }"

    def refused_in_both(self, command):
        self.refused(command, tool="PowerShell")
        self.refused(command)

    def test_every_process_stopping_verb_is_a_stop(self):
        # Review r1 finding 1: CIM and WMI removals, wmic delete and any CIM or WMI method passed unseen.
        for command in (
            "Get-CimInstance Win32_Process -Filter \"Name='claude.exe'\" | Remove-CimInstance",
            "Get-CimInstance Win32_Process -Filter \"Name='claude.exe'\" | rcim",
            "Get-WmiObject Win32_Process -Filter \"Name='claude.exe'\" | Remove-WmiObject",
            'wmic process where name="claude.exe" delete',
            "wmic process where (name='claude.exe') call terminate",
            "Get-WmiObject Win32_Process -Filter \"Name='claude.exe'\" | Invoke-WmiMethod -Name Terminate",
            "Invoke-CimMethod -Query \"SELECT * FROM Win32_Process WHERE Name='claude.exe'\" -MethodName Terminate",
            "(Get-WmiObject Win32_Process -Filter \"Name='claude.exe'\").Terminate()",
            "Stop-Service -Name Spooler",
            "Get-Process claude | % Kill",
            "Get-Process | ForEach-Object -MemberName Kill",
            "cmd /c taskkill /f /im claude.exe",
            'pwsh -NoProfile -Command "Stop-Process -Name claude"',
            "bash -c 'kill 1234'",
            "Start-Process taskkill -ArgumentList '/f /im claude.exe'",
            "sudo kill 1234",
            "timeout 5 kill 1234",
            "FOO=1 kill 1234",
            "xargs -n 1 kill < pids.txt",
            "C:\\Windows\\System32\\taskkill.exe /pid 1 /f",
            "& 'taskkill.exe' /pid 1",
        ):
            self.refused_in_both(command)
            self.refused_in_both(command + " # livecheck-ab12")

    def test_a_stop_after_any_separator_is_seen(self):
        for command in ("cd x; kill 1234", "cd x && taskkill /pid 1 /f", "cd x || Stop-Process -Id 1", "cd x\nkill 1234",
                        "cd x\r\nkill 1234", "Get-Process | Stop-Process", "$(kill 1234)", "`kill 1234`",
                        "for p in 1 2; do kill $p; done", "if true; then kill 1234; fi", "& { kill 1234 }"):
            self.refused_in_both(command)

    def test_a_selection_by_name_is_refused_even_beside_the_token(self):
        # Review r1 finding 2: the token anywhere in the text let a CIM selection by name through.
        for command in (
            ("$t='livecheck-ab12'; Get-CimInstance Win32_Process -Filter \"Name='claude.exe'\" | "
             "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"),
            "Get-CimInstance Win32_Process -Filter \"Name='claude.exe'\" | Remove-CimInstance # livecheck-ab12",
            "$t='livecheck-ab12'; Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like \"*$t*\" } | Remove-CimInstance",
            "Stop-Process -Id 1234 -Force # livecheck-ab12",
            "Get-Process claude | Where-Object { $_.CommandLine -like '*livecheck-ab12*' } | Stop-Process",
            # The token filter has to select what the stop stops, not sit in a statement beside it.
            "Stop-Process -Id 4242; Get-CimInstance Win32_Process -Filter \"CommandLine LIKE '%livecheck-ab12%'\"",
            "Get-CimInstance Win32_Process -Filter \"CommandLine LIKE '%livecheck-ab12%'\"\nStop-Process -Id 4242",
            "Get-CimInstance Win32_Process | Where-Object CommandLine -like '*livecheck-ab12*' && kill 4242",
        ):
            self.refused_in_both(command)

    def test_an_inverted_or_widened_filter_is_refused(self):
        pick = "Get-CimInstance Win32_Process -Filter \"Name='claude.exe'\" | "
        stop = " | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
        for command in (
            pick + "Where-Object { $_.CommandLine -notlike '*livecheck-*' }" + stop,
            pick + "Where-Object { $_.CommandLine -notmatch 'livecheck-' }" + stop,
            pick + "Where-Object { -not $_.CommandLine.Contains('livecheck-ab12') }" + stop,
            pick + "Where-Object { !$_.CommandLine.Contains('livecheck-ab12') }" + stop,
            pick + "Where-Object { $_.CommandLine -like '*livecheck-ab12*' -or $_.Name -eq 'claude.exe' }" + stop,
            "Get-CimInstance Win32_Process -Filter \"NOT CommandLine LIKE '%livecheck-%'\" | Remove-CimInstance",
            "Get-CimInstance Win32_Process -Filter \"Name='claude.exe' OR CommandLine LIKE '%livecheck-ab12%'\" | Remove-CimInstance",
        ):
            self.refused_in_both(command)

    def test_a_selection_by_the_tokens_command_line_passes(self):
        pick = "Get-CimInstance Win32_Process -Filter \"Name='claude.exe'\""
        for command in (
            pick + " |\n  " + self.BY_TOKEN + " |\n  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }",
            pick + " | Where-Object { $_.CommandLine -match 'livecheck-ab12' } | ForEach-Object { Stop-Process -Id $_.ProcessId }",
            "Get-CimInstance Win32_Process -Filter \"CommandLine LIKE '%livecheck-ab12%'\" | Remove-CimInstance",
            "Get-CimInstance Win32_Process | Where-Object CommandLine -like '*livecheck-ab12*' | Invoke-CimMethod -MethodName Terminate",
            "wmic process where \"commandline like '%livecheck-ab12%'\" call terminate",
            # A pipeline run over lines, by a trailing pipe, a leading pipe or an open block, is one statement.
            "Get-CimInstance Win32_Process\n  | Where-Object CommandLine -like '*livecheck-ab12*'\n  | Remove-CimInstance",
            ("Get-CimInstance Win32_Process | Where-Object {\n  $_.CommandLine -like '*livecheck-ab12*'\n} | ForEach-Object {\n"
             "  Stop-Process -Id $_.ProcessId -Force; Write-Output 'stopped'\n}"),
            "Start-Sleep 1; " + pick + " | " + self.BY_TOKEN + " | ForEach-Object { Stop-Process -Id $_.ProcessId }",
        ):
            self.allowed(command, tool="PowerShell")

    def test_a_stop_word_in_a_search_or_a_path_is_not_a_stop(self):
        # Review r1 finding 10: the bare words terminate and kill were refused anywhere.
        for command in (
            "rg -n terminate statusbar.py",
            ("pwsh -NoProfile -File .claude/skills/live-check/capture.ps1 -Out C:/t/a.png "
             "-Worktree C:/dev/claude-setup/.claude/worktrees/kill-switch -Keep"),
            'rg -n "Stop-Process" .claude/hooks',
            "grep -rn taskkill .claude",
            "cat .claude/worktrees/kill-switch/notes.md",
            "git log --grep kill --oneline",
            "Get-Content .claude/hooks/demo_guard.py | Select-String -Pattern kill",
            ".claude/worktrees/kill-switch/run.ps1 -Out a.png",
        ):
            self.allowed(command, tool="PowerShell")
            self.allowed(command)


class DemoGuardPipelineTest(GuardCase):
    """Review r2 finding 3: the token filter must pick the processes being stopped. It sits before the stop in the
    same pipeline, and the stop takes the pipeline's objects (| Stop-Process) or $_ (-Id $_.ProcessId, $_.Kill())."""

    script = DEMO_GUARD
    PICK = "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*livecheck-ab12*' } | "

    def refused_in_both(self, command):
        self.refused(command, tool="PowerShell")
        self.refused(command)

    def capture_stop(self):
        """capture.ps1's own Stop-Demo body, read from the file, comment line included."""
        with open(os.path.join(ROOT, ".claude", "skills", "live-check", "capture.ps1"), encoding="utf-8") as f:
            lines = f.read().splitlines()
        start = lines.index("function Stop-Demo {") + 1
        return "\n".join(lines[start:lines.index("}", start)])

    def test_the_token_in_a_comment_selects_nothing(self):
        for command in (
            "Stop-Process -Id 4242 # $_.CommandLine -like '*livecheck-x*'",
            "<# $_.CommandLine -like '*livecheck-ab12*' #> Stop-Process -Id 4242",
            "Get-CimInstance Win32_Process | # Where-Object { $_.CommandLine -like '*livecheck-ab12*' }\n  Remove-CimInstance",
        ):
            self.refused_in_both(command)

    def test_a_stop_must_take_its_ids_from_the_filtered_pipeline(self):
        for command in (
            "Get-CimInstance Win32_Process | ? { $_.CommandLine -like '*livecheck-x*' } | % { Stop-Process -Id $ids }",
            self.PICK + "ForEach-Object { Stop-Process -Id 4242 }",
            self.PICK + "Stop-Process -Id 4242",
            self.PICK + "ForEach-Object { (Get-Process -Id 4242).Kill() }",
            # A pipeline inside the block has its own objects, which no filter picked.
            self.PICK + "ForEach-Object { Get-CimInstance Win32_Process | ForEach-Object { Stop-Process -Id $_.ProcessId } }",
            # The filter comes after the stop.
            "Get-CimInstance Win32_Process | Stop-Process -PassThru | Where-Object { $_.CommandLine -like '*livecheck-ab12*' }",
            # The filter feeds an -Id subexpression, not a pipeline ahead of the stop.
            "Stop-Process -Id (Get-CimInstance Win32_Process -Filter \"CommandLine LIKE '%livecheck-ab12%'\").ProcessId -Force",
            "& { Stop-Process -Id $_.ProcessId }",
        ):
            self.refused_in_both(command)

    def test_a_bare_token_is_refused(self):
        # livecheck-* matches every demo, other sessions' included.
        for command in (
            "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*livecheck-*' } | Remove-CimInstance",
            "Get-CimInstance Win32_Process -Filter \"CommandLine LIKE '%livecheck-%'\" | Remove-CimInstance",
            "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'livecheck-.*' } | Remove-CimInstance",
        ):
            self.refused_in_both(command)

    def test_a_stop_after_an_assignment_is_seen(self):
        for command in ("$r = Stop-Process -Id 4242 -PassThru", "$null = kill 4242"):
            self.refused(command, tool="PowerShell")
        self.allowed(self.PICK + "ForEach-Object { $null = Stop-Process -Id $_.ProcessId -PassThru }", tool="PowerShell")

    def test_a_stop_that_only_a_comment_strip_would_hide_is_refused(self):
        # The guard reads \" as the end of the string, so it takes the # for a comment; bash runs the kill.
        self.refused('echo "a\\" #"; kill 1234')

    def test_the_filtered_pipeline_forms_pass(self):
        for command in (
            self.PICK + "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }",
            self.PICK + "Stop-Process -Force",
            self.PICK + "ForEach-Object { $_.Kill() }",
            self.PICK + "% Kill",
            self.PICK + "ForEach-Object { $_ | Remove-CimInstance }",
            self.PICK + "ForEach-Object { Stop-Process -InputObject $_ -Confirm:$false -ErrorAction:SilentlyContinue }",
            self.PICK + "Select-Object ProcessId | ForEach-Object { Stop-Process -Id $_.ProcessId }",
            self.PICK + "ForEach-Object { Stop-Process -Id $_.ProcessId } # stops the demo, not the user's session",
        ):
            self.allowed(command, tool="PowerShell")

    def test_capture_ps1s_own_stop_passes(self):
        body = self.capture_stop()
        self.assertIn("Stop-Process", body)
        self.allowed(body, tool="PowerShell")
        self.allowed(body.replace("$token", "0123456789abcdef0123456789abcdef"), tool="PowerShell")


class CheckEditTypesTest(unittest.TestCase):
    """Review r2 finding 8: the mod's copied engine types (.d.ts) are not the builder's code."""

    def test_a_d_ts_file_is_not_linted(self):
        root = tempfile.mkdtemp(prefix="types test ")
        self.addCleanup(shutil.rmtree, root, True)
        types = write(root, "mods/m/types/index.d.ts", "declare const x: number;\n")
        code = write(root, "mods/m/hooks/a.ts", "export const y = 1;\n")
        seen = []
        with mock.patch.object(CHECK, "check_mod", lambda p, r: seen.append(p) or (0, "")):
            self.assertEqual(CHECK.check(types, root), (0, ""))
            self.assertEqual(CHECK.check(types.replace(".d.ts", ".D.TS"), root), (0, ""))
            CHECK.check(code, root)
        self.assertEqual(seen, [code])

    @unittest.skipUnless(HAS_BIOME, "needs node and Biome")
    def test_copied_engine_types_pass(self):
        # The engine's index.d.ts declares vec2 as both a type and a function, which Biome calls noRedeclare.
        folder = tempfile.mkdtemp(prefix="_hook_test_", dir=os.path.join(ROOT, "mods"))
        self.addCleanup(shutil.rmtree, folder, True)
        types = write(folder, ".claude-plugin/types/claude-code/index.d.ts",
                      "export type vec2 = number\nexport function vec2(...parts: number[]): vec2\n")
        self.assertEqual(run_hook(CHECK_EDIT, {"tool_input": {"file_path": types}, "cwd": ROOT}), (0, ""))


class HookInputEncodingTest(unittest.TestCase):
    """Claude Code sends the hook's JSON as UTF-8; under python -I -S the locale code page would decode it.
    Review r1 finding 4: on a cp1252 PC '●', '═' and Hebrew letters hold bytes cp1252 cannot decode."""

    TEXT = "● ═ שלום"

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="encoding test ")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.notes = os.path.join(self.tmp, "notes")

    def utf8(self, payload):
        return json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def on_cp1252(self, payload):
        """sys.stdin as a cp1252 PC's python -I -S opens it: the UTF-8 bytes behind a cp1252 text layer."""
        return mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(self.utf8(payload)), encoding="cp1252"))

    def run_bytes(self, script, payload, *args):
        # -X utf8=0 keeps the locale code page even on a Python whose default is UTF-8 mode.
        p = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8=0", script, *args], input=self.utf8(payload),
                           capture_output=True)
        return p.returncode, p.stderr.decode("utf-8", "replace")

    def test_demo_guard_reads_utf8_whatever_the_code_page(self):
        payload = shell("echo '%s'" % self.TEXT, tool="PowerShell")
        with self.on_cp1252(payload):
            self.assertEqual(load(DEMO_GUARD, "demo_guard_enc").main(), 0)
        self.assertEqual(self.run_bytes(DEMO_GUARD, payload), (0, ""))
        stop = shell("Stop-Process -Name claude # %s" % self.TEXT, tool="PowerShell")
        err = io.StringIO()
        with self.on_cp1252(stop), mock.patch.object(sys, "stderr", err):
            self.assertEqual(load(DEMO_GUARD, "demo_guard_enc").main(), 2)
        self.assertIn("by the name claude", err.getvalue())

    def test_notes_guard_reads_utf8_whatever_the_code_page(self):
        payload = {"tool_name": "Write", "tool_input": {"file_path": os.path.join(self.notes, "שלום.md"), "content": self.TEXT}}
        with self.on_cp1252(payload):
            self.assertEqual(load(NOTES_GUARD, "notes_guard_enc").main(["notes_guard.py", self.notes]), 0)
        self.assertEqual(self.run_bytes(NOTES_GUARD, payload, self.notes), (0, ""))

    def test_check_edit_reads_utf8_whatever_the_code_page(self):
        path = write(self.tmp, "m.py", "X = 1\n")
        payload = {"tool_input": {"file_path": path, "content": self.TEXT}, "cwd": self.tmp}
        seen = []
        with self.on_cp1252(payload), mock.patch.object(CHECK, "repo_root", lambda p: self.tmp), \
                mock.patch.object(CHECK, "check", lambda p, r: seen.append(p) or (0, "")):
            self.assertEqual(CHECK.main(), 0)
        self.assertEqual(seen, [path])  # it parsed the input and checked the file, rather than going silent

    @unittest.skipUnless(HAS_RUFF, "needs ruff")
    def test_check_edit_reports_a_finding_from_a_utf8_payload(self):
        git(self.tmp, "init", "-q")
        path = write(self.tmp, "m.py", "import os\n")
        code, err = self.run_bytes(CHECK_EDIT, {"tool_input": {"file_path": path, "content": self.TEXT}, "cwd": self.tmp})
        self.assertEqual(code, 2)
        self.assertIn("F401", err)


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
