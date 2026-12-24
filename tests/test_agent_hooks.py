"""The roster's hook scripts (.claude/hooks): each is fed the JSON Claude Code gives a hook on stdin.
Exit 2 with a reason on stderr is a refusal (a guard) or feedback (the edit check); exit 0 lets the call through."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Why: the shared helpers sit beside this file
import support
from support import front_and_body, hook_shells, hooks_of, load, python_folder, pythons_ran, write

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENTS = os.path.join(ROOT, ".claude", "agents")
HOOKS = os.path.join(ROOT, ".claude", "hooks")
CHECK_EDIT = os.path.join(HOOKS, "check_edit.py")
GIT_GUARD = os.path.join(HOOKS, "git_guard.py")
NOTES_GUARD = os.path.join(HOOKS, "notes_guard.py")
PR = "gh pr "  # joined below, so no line of this file holds a whole PR command
# A folder outside the temp folder. Why one per system: off Windows C:/dev is a relative path, a folder inside whichever
# one a command runs in, so git would write in the scratch folder there and the guard rightly lets it (#518).
ELSEWHERE = "C:/dev" if os.name == "nt" else "/opt/dev"
# The two files the notes guard finds the wiki by, from the home folder, by the names installer/config.py and state.py fix.
CONFIG, STATE = ".claude/claude-setup.json", ".claude/claude-setup-state.json"


HOOK_TEMP = None  # the hooks' temp folder, the scouts' scratch root: a fresh folder that holds no checkout


def setUpModule():
    # Why: git_guard takes any repo under the temp folder for a scout's scratch repo, so with the checkout itself
    # under the OS temp folder the writes these tests expect refused would pass (setup-review round 2).
    global HOOK_TEMP
    HOOK_TEMP = tempfile.mkdtemp(prefix="hook temp ")


def tearDownModule():
    shutil.rmtree(HOOK_TEMP, True)


def home_at(folder):
    """The variables that make folder a program's home folder: Python reads USERPROFILE on Windows and HOME elsewhere."""
    return {"HOME": folder, "USERPROFILE": folder}


def run_hook(script, payload, *args, raw=None, home=None):
    """Run a hook the way the agent files do (python -I -S), with HOOK_TEMP as its temp folder and home, when given, as
    its home folder, and return (exit code, stderr)."""
    text = raw if raw is not None else json.dumps(payload)
    env = dict(os.environ, TEMP=HOOK_TEMP, TMP=HOOK_TEMP, TMPDIR=HOOK_TEMP, **(home_at(home) if home else {}))
    p = subprocess.run([sys.executable, "-I", "-S", script, *args], input=text, capture_output=True, text=True, env=env)
    return p.returncode, p.stderr


def shell(command, tool="Bash", cwd=None):
    return {"tool_name": tool, "tool_input": {"command": command}, "cwd": cwd or ROOT}


def git(cwd, *args):
    subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, check=True)


CHECK = load(CHECK_EDIT, "check_edit") if os.path.isfile(CHECK_EDIT) else None
HAS_RUFF = bool(CHECK and CHECK.find_ruff())
# Why Windows alone: WSL puts Windows' folders on PATH, and a powershell.exe started there reads no Linux path (#518).
HAS_PS = os.name == "nt" and bool(shutil.which("powershell.exe"))


class CheckEditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hook test ")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        git(self.tmp, "init", "-q")

    def edit(self, name, text):
        path = write(self.tmp, name, text)
        return run_hook(CHECK_EDIT, {"tool_input": {"file_path": path}, "cwd": self.tmp})

    @unittest.skipUnless(HAS_PS, "needs Windows PowerShell 5.1 (powershell.exe), which only Windows has")
    def test_a_ps1_that_51_cannot_parse_comes_back(self):
        code, err = self.edit("bad.ps1", "$x ??= 1\n")
        self.assertEqual(code, 2)
        self.assertIn("bad.ps1:1:", err)

    @unittest.skipUnless(HAS_PS, "needs Windows PowerShell 5.1 (powershell.exe), which only Windows has")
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
        self.assertEqual(self.edit("x.ts", "debugger;\n"), (0, ""))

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

    def test_tool_output_is_read_as_utf8(self):
        # A tool's output may hold characters outside cp1252; a PC on the default code page would fail to decode them.
        seen = {}
        with mock.patch.object(CHECK.subprocess, "run", lambda *a, **k: seen.update(k)):
            CHECK.run(["x"])
        self.assertEqual((seen.get("encoding"), seen.get("errors")), ("utf-8", "replace"))


class LintConfigTest(unittest.TestCase):
    """ruff.toml, the lint check_edit.py runs on each edit."""

    def test_every_plain_path_it_exempts_exists(self):
        # PR #510 review: an exemption outlived the script it was for, and would pass to any later file of that name.
        with open(os.path.join(ROOT, "ruff.toml"), "rb") as f:
            ignores = tomllib.load(f)["lint"]["per-file-ignores"]
        plain = [path for path in ignores if not re.search(r"[*?\[{]", path)]
        self.assertTrue(plain)
        self.assertEqual([path for path in plain if not os.path.exists(os.path.join(ROOT, path))], [])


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
            "python -m unittest tests.test_roster -q",
            "grep -n pushd install.ps1",
        ):
            self.allowed(command)

    def test_the_ticket_loops_step_one_reads_pass_in_both_shells(self):
        # PR #118 review: the issue's author read is quoted for PowerShell; the guard must still read it as a GET.
        for command in ("gh issue view 118 --json number,title,author,body,labels,comments",
                        "gh api 'repos/{owner}/{repo}/issues/118' --jq .author_association"):
            self.allowed(command)
            self.allowed(command, tool="PowerShell")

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
            "git worktree list",
            "git status -sb",
            "git checkout -- README.md",
            "git diff main...HEAD",
            "git log main..HEAD --oneline",
            "git merge-base --is-ancestor main HEAD",
            "python -m unittest discover -s tests -q",
            "python tests/run.py",
            PR + "view 12",
        ):
            self.allowed(command, cwd=on_branch)

    def test_removing_a_builder_worktree_or_branch_is_refused(self):
        # #131 item 4: a review fix resumes the ticket's builder in its worktree on its branch until the PR merges, and
        # the lead removes both then (the lead's `## Flow`); the merger's Tidy step is gone. PR #133 review: any
        # `update-ref` of a branch deletes it (`-d`, the null sha) or moves it from under a resumable worktree, refs are
        # case-insensitive on NTFS, and the merger's steps write no branch ref that way.
        on_branch = self.repo_on("worktree-matt-bootstrap")
        for command in (
            "git worktree remove ../x",
            "git worktree remove --force ../x",
            "git worktree prune",
            "git worktree move ../x ../y",
            "git branch -d worktree-agent-1",
            "git branch -D worktree-agent-1",
            "git branch --delete worktree-agent-1",
            "git update-ref -d refs/heads/worktree-agent-1",
            "git update-ref refs/heads/worktree-agent-1 0000000000000000000000000000000000000000",
            "git update-ref refs/heads/worktree-agent-1 HEAD",
            "git update-ref -m x Refs/Heads/worktree-agent-1 HEAD",
            "git update-ref -d REFS/HEADS/worktree-agent-1",
        ):
            err = self.refused(command, cwd=on_branch)
            self.assertIn("on a worktree or branch;", err, command)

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


class MergerIntegrationWorktreeTest(GuardCase):
    """#376 (spec #361): the merger's shell starts in the main checkout, on main, and it runs each call in the integration
    worktree its brief names. Every git command its steps give passes there, by `cd` or `-C`; the ones that change
    history are refused where they would act on main."""
    script, args = GIT_GUARD, ("merger",)

    @classmethod
    def setUpClass(cls):
        MergerGitGuardFolderTest.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def step_commands(self):
        with open(os.path.join(ROOT, ".claude", "agents", "merger.md"), encoding="utf-8") as f:
            steps = f.read().split("\n1. ", 1)[1].split("\n## ", 1)[0]
        commands = re.findall(r"`(git [^`]+)`", steps)
        self.assertGreaterEqual(len(commands), 6, steps)  # status, merge, abort, rev-parse, diff, reset, push
        # Why the path too (#549): a literal <path> reads as two redirections, so the guard would never see the file.
        for placeholder, value in (("<builder branch>", "worktree-agent-1"), ("<path>", "docs/page.md"),
                                   ("<integration branch>", "worktree-matt-bootstrap")):
            commands = [c.replace(placeholder, value) for c in commands]
        return commands

    def test_the_mergers_steps_pass_in_its_integration_worktree_from_the_main_checkout(self):
        wt = self.lead.replace("\\", "/")
        for command in self.step_commands():
            self.allowed('cd "%s" && %s' % (wt, command), cwd=self.main)
            self.allowed(command.replace("git ", 'git -C "%s" ' % wt, 1), cwd=self.main)
        for command in ("git merge --no-ff worktree-agent-1", "git reset --hard HEAD~1"):
            self.assertIn(command, self.step_commands())
            self.assertIn("on main", self.refused(command, cwd=self.main))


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
            # PR #133 review round 2: main's own reason, never the builder-worktree one (#131 item 4).
            err = self.refused(command)
            self.assertNotIn("on a worktree or branch;", err, command)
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
            "git branch -f worktree-agent-1 main",  # the agent branch moves to main's commit; main stays
            "git branch worktree-agent-2 main",
            "git branch --merged main",
            "git branch --contains main",
            "git branch --list main",
            "git branch -a",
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
    WIKI = ELSEWHERE + "/agent-wiki"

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
            "git fetch origin main:main",  # a plain fetch passes (round 4: the machine checker's setup-check step 3)
            "git fetch -u origin x",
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
            "pwsh -NoProfile -File .claude/plugin/skills/live-check/engine.ps1 -Pattern skillOverrides",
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

    def test_a_gh_call_with_no_verb_beside_a_runner_word_is_refused(self):
        # #100 item 4 and PR #118 review round 2 items 1, 2 and 4: a runner appends the verb out of the guard's sight,
        # so a verbless gh call is refused beside a runner word anywhere, quoted or not, in any case, help flag or no
        # group included. No reading of where the runner or the gh word stands.
        for profile in self.PROFILES + ("scout",):
            self.args = (profile,)
            for command in ("echo merge 1 | xargs gh pr", "echo create -t x | xargs -n3 gh issue",
                            "bash -c 'echo merge 5 | xargs gh pr'", "echo merge 1 | xargs -d ';' gh pr",
                            "xargs -E ')' gh pr", "printf 'merge 1' | parallel gh pr", "find . -exec gh pr {} +",
                            "find . -execdir gh pr {} ;", "find . -ok gh pr {} ;", "fd --exec gh pr",
                            "echo merge 1 | XARGS gh pr", "echo merge 1 | xargs \"gh\" pr",
                            "echo merge 1 | xargs -n2 'gh' pr", "echo pr merge 1 | xargs gh -R o/r",
                            "echo 'xargs gh pr'", 'ls | xargs echo "see gh pr"'):
                self.refused(command)
                self.refused(command, tool="PowerShell")
        self.args = ("builder",)
        # The accepted cost: prose that names a runner beside a verbless gh phrase.
        self.refused('git commit -m "Batch it with xargs, not gh pr"')

    def test_the_refusal_names_the_group_with_single_spaces(self):
        # PR #118 review round 2 item 6.
        self.args = ("builder",)
        self.assertIn("a gh call with no verb", self.refused("echo pr merge 1 | xargs gh -R o/r"))
        self.assertIn("a gh pr call with no verb", self.refused("echo merge 1 | xargs gh pr"))

    def test_a_gh_call_with_a_group_and_no_verb_is_refused_wherever_it_stands(self):
        # PR #118 review round 3 items 1 to 3 (sim 0007 attempt 8): the verb can come from a quoted argument list, an
        # eval of a string or variable, or a gh alias, so a group with no verb is refused, quoted or not, as on main.
        for profile in self.PROFILES + ("scout",):
            self.args = (profile,)
            for command in ("Start-Process gh -ArgumentList 'pr merge 1'", "Start-Process gh 'pr merge 1' -Wait",
                            "Start-Process -FilePath gh -ArgumentList 'pr','merge','1'", "gh pm", "gh pr", "(gh pr)",
                            'eval "gh pr" merge 1', "iex ('gh pr ' + 'merge 1')",
                            "Invoke-Expression ('gh pr ' + 'merge 1')", 'cmd="gh pr"; $cmd merge 1',
                            "git status; gh issue", "echo 'see gh pr'", 'git commit -m "Read it with gh issue"'):
                self.refused(command)
                self.refused(command, tool="PowerShell")

    def test_a_help_flag_passes_a_verbless_call_only_with_no_runner_word(self):
        # PR #118 review round 1: a runner appends the verb after the help flag's value (`xargs gh pr -R -h`).
        for profile in self.PROFILES + ("scout",):
            self.args = (profile,)
            for command in ("gh pr --help", "gh issue -h", "gh help pr", "gh status", "gh --version", "gh pr list",
                            "gh issue view 5"):
                self.allowed(command)
                self.allowed(command, tool="PowerShell")
            for command in ("xargs gh pr -R -h", "echo merge 1 | xargs gh pr --help"):
                self.refused(command)
                self.refused(command, tool="PowerShell")

    def test_a_gh_call_with_no_group_passes_unless_a_runner_word_stands_anywhere(self):
        # As on main, but PR #118 review round 2: `echo pr merge 1 | xargs gh -R o/r` gets its group and verb appended.
        for profile in self.PROFILES + ("scout",):
            self.args = (profile,)
            self.allowed("gh -R o/r")
            self.allowed("gh -R o/r", tool="PowerShell")
            for command in ("echo pr merge 1 | xargs gh -R o/r", "echo 'xargs' gh -R o/r"):
                self.refused(command)
                self.refused(command, tool="PowerShell")

    def test_a_gh_call_with_a_write_verb_is_refused_with_or_without_a_runner(self):
        for profile in self.PROFILES + ("scout",):
            self.args = (profile,)
            for command in (PR + "merge 1", "echo 1 | xargs " + PR + "merge"):
                self.refused(command)
                self.refused(command, tool="PowerShell")

    def test_a_gh_api_call_beside_a_runner_word_is_refused(self):
        # #119 item 2, by the user's ruling (sim 0007 attempt 8's strict reading): a runner can feed gh api its method
        # or endpoint, so every gh api call in a command that names a runner word is refused, a plain GET included.
        endpoint = "repos/o/r/pulls/1/" + "merge"
        for profile in self.PROFILES + ("scout",):
            self.args = (profile,)
            for command in ("echo -X PUT | xargs gh api " + endpoint, "echo %s -X PUT | xargs gh api" % endpoint,
                            "printf 'repos/o/r' | parallel gh api", "find . -exec gh api {} ;",
                            "gh api repos/o/r/pulls/1; echo 'xargs'"):
                self.refused(command)
                self.refused(command, tool="PowerShell")
            self.allowed("gh api repos/o/r/pulls/1")
            self.allowed("gh api repos/o/r/pulls/1", tool="PowerShell")

    def test_a_help_flag_as_a_value_is_no_help(self):
        # PR #118 review: pflag takes the next word as a string flag's value, so these post and merge.
        for profile in self.PROFILES + ("scout",):
            self.args = (profile,)
            for command in (PR + "comment 5 --body --help", PR + "merge 118 --subject -h --squash",
                            "echo merge 1 | xargs gh pr -R -h", "echo comment 5 | xargs gh pr --body -h"):
                self.refused(command)
                self.refused(command, tool="PowerShell")


class BuilderGitGuardPublishTest(GuardCase):
    """A builder publishes through no git command, not only git push."""
    script, args = GIT_GUARD, ("builder",)

    def test_other_ways_to_publish_are_refused(self):
        for command in ("git subtree push --prefix x origin b", "git send-pack origin b", "git http-push https://x b",
                        "git -C sub subtree push -P x origin b", "git lfs push origin b"):
            self.refused(command)
            self.refused(command, tool="PowerShell")

    def test_local_subtree_work_passes(self):
        for command in ("git subtree split --prefix x -b y", "git subtree add --prefix x ../lib main",
                        "git lfs pull", "git lfs ls-files"):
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

    def test_a_query_with_variables_passes_for_scouts(self):
        self.args = ("scout",)  # builders and the merger are refused all GraphQL (#81 item 1)
        self.allowed(self.QUERY)
        self.allowed(self.QUERY, tool="PowerShell")

    def test_shell_substitution_in_a_query_is_refused(self):
        for command in ('gh api graphql -f query="$(cat q.graphql)"', 'gh api graphql -f query="${Q}"',
                        'gh api graphql -f query="`cat q.graphql`"'):
            for profile in ("scout", "builder", "merger"):
                self.args = (profile,)
                self.refused(command)


class GitGuardPathWordTest(GuardCase):
    """A git or gh word at the end of a path among a call's arguments is part of that argument, not a new call."""
    script = GIT_GUARD

    def test_a_write_with_a_path_ending_in_gh_or_git_is_refused(self):
        for command in ("gh api repos/cli/gh -X DELETE", "gh api repos/cli/gh --method PATCH -f x=y",
                        "gh api C:/x/gh -XPUT"):
            for profile in ("builder", "merger", "scout"):
                self.args = (profile,)
                self.refused(command)
        self.args = ("merger",)
        for command in ("git branch -m x/git main", "git branch -f main x/git", "git push origin x/git main"):
            self.refused(command)

    def test_a_read_with_such_a_path_passes(self):
        for profile in ("builder", "merger", "scout"):
            self.args = (profile,)
            self.allowed("gh api repos/cli/gh")
            self.allowed("git log --oneline -3 -- tools/git")

    def test_a_long_command_stays_far_inside_the_hooks_timeout(self):
        # A killed hook lets the command run, so the guard must stay linear in the command's length.
        for command in ("git -c a=b " * 4000, "gh api x/gh " * 4000, 'git commit -m "%s"' % ("git " * 10000),
                        "git -C \"a/git\" " * 4000 + "status", 'echo "%s"' % ("gh pr " * 4000)):
            p = subprocess.run([sys.executable, "-I", "-S", GIT_GUARD, "merger"], input=json.dumps(shell(command)),
                               capture_output=True, text=True, timeout=5)  # TimeoutExpired fails the test
            self.assertIn(p.returncode, (0, 2), command[:40])


class MergerGitGuardHeadMoveTest(GuardCase):
    """HEAD moves without a checkout, and a move earlier in a command decides where a later history change lands."""
    script, args = GIT_GUARD, ("merger",)

    def repo_on(self, branch):
        repo = tempfile.mkdtemp(prefix="guard repo ")
        self.addCleanup(shutil.rmtree, repo, True)
        git(repo, "init", "-q", "-b", branch)
        return repo

    def test_moving_head_to_main_by_symbolic_ref_is_refused(self):
        for command in ("git symbolic-ref HEAD refs/heads/main", "git symbolic-ref -m x HEAD refs/heads/master"):
            self.refused(command)

    def test_a_history_change_beside_a_head_move_is_refused(self):
        on_branch = self.repo_on("worktree-matt-bootstrap")
        self.refused("git symbolic-ref HEAD refs/heads/main && git commit -m x", cwd=on_branch)
        for command in (
            "git symbolic-ref HEAD refs/heads/feature && git commit -m x",
            "git checkout $b && git commit -m x",
            "git checkout feature && git commit -m x",
            "git switch feature; git merge b",
            "git bisect start; git reset --hard abc",
            "git update-ref --no-deref HEAD abc && git commit -m x",
            "git rebase up feature && git commit -m x",
            'git commit -m "$(git checkout feature)"',  # the nested move runs first
            "git commit -m x && git checkout feature",  # anywhere in the command: fail closed
        ):
            err = self.refused(command, cwd=on_branch)
            self.assertIn("cannot tell", err, command)

    def test_reads_and_moves_without_a_history_change_pass(self):
        on_branch = self.repo_on("worktree-matt-bootstrap")
        for command in (
            "git symbolic-ref HEAD",
            "git symbolic-ref --short HEAD",
            "git symbolic-ref HEAD refs/heads/feature",
            "git checkout -- file.txt && git commit -m x",
            "git rebase main worktree-matt-bootstrap",  # its own checkout of a named branch, never main
            "git checkout feature && git status",
        ):
            self.allowed(command, cwd=on_branch)


class VerifierGitGuardJobsTest(GuardCase):
    """The test runner, the machine checker and the live checker run under the scout profile; their own jobs pass."""
    script, args = GIT_GUARD, ("scout",)

    def test_each_verifiers_job_passes(self):
        for command, tool in (
            ("python -m unittest discover -s tests -q", "Bash"),
            ("python -m unittest tests.test_agent_hooks.BuilderGitGuardTest.test_every_push_is_refused -q", "Bash"),
            ("python tests/run.py", "Bash"),
            ("claude plugin validate --strict plugins/lead", "Bash"),
            ("git rev-parse --short HEAD", "Bash"),
            ("pwsh -NoProfile -File C:\\dev\\claude-setup\\.claude\\worktrees\\x\\install.ps1 -Check -Json", "PowerShell"),
            ("pwsh -NoProfile -File install.ps1", "PowerShell"),
            ('python -I "C:\\dev\\claude-setup\\shell_matrix.py"', "PowerShell"),
            ("git -C C:\\dev\\claude-setup rev-parse --git-dir", "PowerShell"),
            ("git -C C:\\dev\\claude-setup rev-parse --git-common-dir", "PowerShell"),
            ("git -C C:\\dev\\claude-setup branch --show-current", "PowerShell"),
            ("git -C C:\\dev\\claude-setup fetch -q", "PowerShell"),
            ("git -C C:\\dev\\claude-setup status -sb", "PowerShell"),
            ("git -C C:\\dev\\agent-wiki status -sb", "PowerShell"),
            ("claude plugin list --json", "PowerShell"),
            ("gh auth status", "PowerShell"),
            ("pwsh -NoProfile -File .claude/plugin/skills/live-check/capture.ps1 -Out C:/t/a.png -Worktree C:/dev/x -Keep",
             "PowerShell"),
            ("pwsh -NoProfile -File .claude/plugin/skills/live-check/stop-demo.ps1 -Token livecheck-0123456789abcdef0123456789abcdef",
             "PowerShell"),
            ("python -I -S .claude/plugin/skills/live-check/empty_scratch.py C:/dev/livecheck-scratch", "Bash"),  # #224
            ("New-Item -ItemType Directory C:/dev/livecheck-scratch/lc-designer", "PowerShell"),
            ("timeout 120 python -m http.server 8123 --bind 127.0.0.1", "Bash"),
            ("git status", "Bash"),
            ("git log --oneline -3", "Bash"),
        ):
            self.allowed(command, tool=tool)

    def test_the_machine_checker_can_run_every_command_setup_check_gives_it(self):
        # SIM 0007 attempt 12 (#538): the skill had the checker read `git config user.name` and `user.email`, and the guard
        # refused the two in one call. Each command here is read from the skill as written, so a new one is tried too;
        # what the guard refuses is what the skill leaves to the user.
        folder = os.path.join(ROOT, ".claude", "plugin", "skills", "setup-check")
        commands = set()
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                commands |= set(re.findall(r"`((?:(?:python|pwsh|git|gh|claude|winget) |\()[^`]+)`", f.read()))
        users = {'git -C "<repo>" pull --ff-only', 'git -C "<wiki>" ...', "gh auth login"}
        for known in ('python -I "<repo>/shell_matrix.py"', 'python "<repo>/install.py" --check --json',
                      'pwsh -NoProfile -File "<repo>\\install.ps1" -Check -Json', "claude plugin list --json", *users):
            self.assertIn(known, commands)
        for command in sorted(commands):
            real = command.replace("...", "commit -am x")
            for place in ("repo", "wiki", "clone"):
                real = real.replace("<%s>" % place, ELSEWHERE + "/my " + place)
            for tool in ("Bash", "PowerShell"):
                with self.subTest(command=command, tool=tool):
                    (self.refused if command in users else self.allowed)(real, tool=tool)

    def test_their_writes_are_refused(self):
        for command in ("git push origin x", "git -C C:/dev/agent-wiki commit -am x",
                        "git -C C:/dev/claude-setup pull --ff-only", "git fetch origin main:main", PR + "create --fill"):
            self.refused(command)


class GitGuardGraphqlTest(GuardCase):
    """#81 item 1: a mutation in a shell variable read as a literal query merged a PR. Builders and the merger have no
    use for GraphQL; scouts and verifiers keep queries written out in single quotes."""
    script = GIT_GUARD
    API = "gh api "  # joined below, as PR is
    HIDDEN = (
        ("$q = 'mutation { addComment(input: {}) { clientMutationId } }'; " + API + "graphql -f query=$q", "PowerShell"),
        ("Q='mutation { addComment(input: {}) { clientMutationId } }'; " + API + 'graphql -f query="$Q"', "Bash"),
        (API + 'graphql -f "query=$Q"', "Bash"),
        (API + "graphql -fquery=$q", "PowerShell"),
    )

    def test_builders_and_the_merger_are_refused_every_graphql_call(self):
        for command in (self.API + "graphql -f query='query{viewer{login}}'", self.API + "graphql",
                        self.API + "/graphql -f query='{ viewer { login } }'"):
            for profile in ("builder", "merger"):
                self.args = (profile,)
                self.refused(command)
                self.refused(command, tool="PowerShell")

    def test_a_query_in_a_shell_variable_is_refused_for_every_profile(self):
        for command, tool in self.HIDDEN:
            for profile in ("scout", "builder", "merger"):
                self.args = (profile,)
                self.refused(command, tool=tool)

    def test_scouts_keep_a_literal_read_query(self):
        self.args = ("scout",)
        for command in (self.API + "graphql -f query='query{viewer{login}}'",
                        self.API + "graphql -F o=x -f query='query($o: String!) { repository(owner: $o, name: \"r\") { id } }'",
                        self.API + "-X POST graphql -f query='query{viewer{login}}'"):
            self.allowed(command)
            self.allowed(command, tool="PowerShell")

    def test_a_rest_endpoint_ending_in_graphql_is_rest(self):
        # #100 item 8: only the graphql endpoint itself, sent as POST, is GraphQL; a REST write to a ref or a file named
        # graphql is a REST write.
        for profile in ("scout", "builder", "merger"):
            self.args = (profile,)
            for command in (self.API + "-X DELETE repos/o/r/git/refs/heads/graphql",
                            self.API + "--method PATCH repos/o/r/git/refs/heads/graphql -f sha=abc",
                            self.API + "repos/o/r/git/refs/heads/graphql -f sha=abc",
                            self.API + "-X GET graphql -f query='mutation{x}'"):
                self.refused(command)
                self.refused(command, tool="PowerShell")
            self.allowed(self.API + "repos/o/r/contents/docs/graphql")

    def test_the_graphql_endpoints_full_url_is_graphql(self):
        # #112 item 5: github.com's and an Enterprise host's GraphQL URL get the same read-only checks as `graphql`.
        urls = ("https://api.github.com/graphql", "https://ghe.example.com/api/graphql/")
        for url in urls:
            self.args = ("scout",)
            self.allowed(self.API + url + " -f query='{ viewer { login } }'")
            self.allowed(self.API + url + " -f query='{ viewer { login } }'", tool="PowerShell")
            self.refused(self.API + url + " -f query='mutation{addStar(input:{starrableId:\"x\"}){clientMutationId}}'")
            for profile in ("builder", "merger"):
                self.args = (profile,)
                self.refused(self.API + url + " -f query='{ viewer { login } }'")
        self.args = ("scout",)
        self.refused(self.API + "-X DELETE https://api.github.com/repos/o/r/git/refs/heads/graphql")


class ScoutGitGuardProgramTest(GuardCase):
    """#81 item 2 made a scout's git word among a text reader's arguments text; PR #96 review round 4 turned that back
    (sim 0007 attempt 5): for a scout too, every git word followed by a space is a call, a search's pattern included,
    so a search spells it g[i]t."""
    script, args = GIT_GUARD, ("scout",)

    def test_a_search_for_a_git_word_counts_it_as_a_call(self):
        for command in ("grep -c git README.md", "rg -n git docs/manual.md", "grep -c 'git' README.md",
                        'rg -n "git" README.md', "Select-String -Pattern git README.md", 'rg -n "git push" docs/manual.md',
                        "grep -rn git install.ps1 | head -5", "echo git commit is refused"):
            self.refused(command)
            self.refused(command, tool="PowerShell")

    def test_a_search_spelled_g_i_t_passes(self):
        for command in ("grep -c 'g[i]t' README.md", 'rg -n "g[i]t push" docs/manual.md', "grep -rn g[i]t install.ps1",
                        "Select-String -Pattern 'g[h] pr' README.md", r"rg -a 'git\s+push' claude.exe",
                        "find . -name '*.md' | xargs -r grep -l git"):
            self.allowed(command)
            self.allowed(command, tool="PowerShell")

    def test_a_git_write_where_a_command_starts_is_still_refused(self):
        for command in (
            "git commit -m x",
            "cd x && git commit -m x",
            "git status; git commit -m x",
            "git branch --merged | xargs git branch -D",
            "xargs -n1 git branch -D < b.txt",
            "command git commit -m x",
            "timeout 60 git commit -m x",
            "env GIT_PAGER=cat git commit -m x",
            "GIT_PAGER=cat git commit -m x",
            'bash -c "git commit -m x"',
            "echo $(git commit -m x)",
            "foreach ($b in $x) { git branch -D $b }",
            "git.exe commit -m x",
            '"C:\\Program Files\\Git\\cmd\\git.exe" commit -m x',
            "C:/Program\\ Files/Git/cmd/git.exe commit -m x",
            "/usr/bin/git commit -m x",
        ):
            self.refused(command)
        for command in ("& git commit -m x", '& "C:\\Program Files\\Git\\cmd\\git.exe" commit -m x',
                        "Start-Process git -ArgumentList commit", "pwsh -NoProfile -Command git commit -m x",
                        "cmd /c git commit -m x"):
            self.refused(command, tool="PowerShell")

    def test_git_after_a_shell_keyword_or_a_wrapper_option_value_is_a_call(self):
        # PR #96 review round 1, finding 1: a keyword starts a command as a separator does, and a wrapper's option
        # takes its value (`sudo -u x`, `env -C dir`) before the command it runs.
        for command in (
            "for d in a b; do git -C C:/dev/claude-setup commit -m x; done",
            "if true; then git commit -m x; fi",
            "if false; then :; else git commit -m x; fi",
            "if false; then :; elif git commit -m x; then :; fi",
            "while git commit -m x; do :; done",
            "until git commit -m x; do :; done",
            "! git push origin main",
            "eval git reset --hard",
            "time git commit -m x",
            "exec git commit -m x",
            "{ git commit -m x; }",
            "( git commit -m x )",
            "sudo -u someone git commit -m x",
            "env -C /tmp/x git commit -m x",
            "env -u GIT_DIR -C C:/dev/claude-setup git commit -m x",
            "timeout -s KILL 60 git commit -m x",
            "xargs -I {} git branch -D {} < b.txt",
            "pwsh -NoProfile -ExecutionPolicy Bypass -Command git commit -m x",
        ):
            self.refused(command)
        for command in (
            "for d in a b; do grep -c g[i]t $d; done",
            "if grep -q g[i]t README.md; then echo yes; fi",
            "for d in a b; do git -C C:/dev/claude-setup status; done",
            "if true; then git log -1; fi",
            "! git diff --quiet",
            "sudo -u someone git status",
            "env -C /tmp/x git log -1",
        ):
            self.allowed(command)

    def test_git_after_a_head_the_guard_does_not_know_is_a_call(self):
        # PR #96 review round 2, finding 1: every git word is a call but an argument of a known text reader, so a head
        # the guard does not know (an assignment, find -exec, nohup after an assignment, parallel) fails closed.
        for command, tool in (
            ("$out = git stash", "PowerShell"),
            ("$null = git commit -m x", "PowerShell"),
            ("find . -name x -exec git commit -m y \\;", "Bash"),
            ("LANG=C nohup git commit -m y", "Bash"),
            ("ls | parallel git -C {} commit -m y", "Bash"),
            ("echo git commit -m x | bash", "Bash"),
            ("echo 'git commit -m x' | iex", "PowerShell"),
            ('echo "$(git commit -m x)"', "Bash"),
            ('echo "`git commit -m x`"', "Bash"),
            ('Write-Output "$(git commit -m x)"', "PowerShell"),
            ("grep -c x $(git commit -m x)", "Bash"),
            ("cat x | git commit -F -", "Bash"),
            ("Get-Content x | ForEach-Object { git branch -D $_ }", "PowerShell"),
            ("watch git commit -m x", "Bash"),
            ("$(git commit -m x)", "PowerShell"),
            ("x=1 git commit -m x", "Bash"),
            ("time -p git commit -m x", "Bash"),
            ("sudo -u grep git commit -m x", "Bash"),
        ):
            self.refused(command, tool=tool)


class ScoutScratchRepoTest(GuardCase):
    """#95 item 5: a scout builds a probe's fixture in a scratch repo of its own: `git init` and git writes in a repo
    under the temp folder (the session's scratchpad is in it). Never in this repo, a worktree or the wiki clone, and
    never a push or a write to the user's git config."""
    script, args = GIT_GUARD, ("scout",)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="scout scratch ", dir=HOOK_TEMP)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q")

    def test_git_init_and_writes_in_a_scratch_repo_pass(self):
        new, repo = os.path.join(self.tmp, "probe"), self.repo
        for command, tool, cwd in (
            ('git init "%s"' % new, "Bash", ROOT),
            ('git init -q -b main "%s"' % new, "PowerShell", ROOT),
            ('mkdir -p "%s" && cd "%s" && git init -q && git commit --allow-empty -m probe' % (new, new), "Bash", ROOT),
            ("git init", "Bash", self.tmp),
            ('git -C "%s" commit --allow-empty -m probe' % repo, "Bash", ROOT),
            ('Set-Location "%s"; git add -A; git commit -m probe' % repo, "PowerShell", ROOT),
            ("git checkout -b feature", "Bash", repo),
            ("git config user.name probe && git config user.email p@example.invalid", "Bash", repo),
            ("git config core.autocrlf false", "PowerShell", repo),
            ('git config core.excludesFile "%s"' % os.path.join(self.tmp, "ignore"), "Bash", repo),
            ('git worktree add "%s"' % os.path.join(self.tmp, "wt"), "Bash", repo),
            ("git worktree add ../wt2", "Bash", repo),
            ("git fetch C:/dev/claude-setup main:main", "Bash", repo),
            ("git merge main && git reset --hard HEAD~1 && git tag v1", "Bash", repo),
        ):
            self.allowed(command, tool=tool, cwd=cwd)

    def test_the_same_writes_outside_the_temp_folder_are_refused(self):
        for command, cwd in (
            ("git init", ROOT),
            ("git init probe", ROOT),
            ("git init %s/probe" % ELSEWHERE, self.tmp),
            ('git init "%s" --separate-git-dir %s/probe.git' % (os.path.join(self.tmp, "p"), ELSEWHERE), ROOT),
            ("git commit --allow-empty -m x", ROOT),
            ('git -C "%s" commit -m x' % ROOT, self.repo),
            ("cd %s/agent-wiki && git commit -m x" % ELSEWHERE, self.repo),
            ("git worktree add %s/wt" % ELSEWHERE, self.repo),
            ("cd $d && git init", ROOT),
            ("GIT_DIR=%s/claude-setup/.git git commit -m x" % ELSEWHERE, self.repo),
        ):
            self.refused(command, cwd=cwd)

    def test_a_scratch_folder_whose_repo_is_elsewhere_is_refused(self):
        # A folder under temp can still be a worktree of a repo outside it: git acts on that repo.
        outside = tempfile.mkdtemp(prefix="_scout_test_", dir=ROOT)
        self.addCleanup(shutil.rmtree, outside, True)
        git(outside, "init", "-q")
        linked = os.path.join(self.tmp, "linked")
        write(linked, ".git", "gitdir: %s\n" % os.path.join(outside, ".git").replace("\\", "/"))
        self.refused("git commit --allow-empty -m x", cwd=linked)
        self.allowed("git status", cwd=linked)

    def test_a_scratch_write_cannot_point_git_outside_the_scratch_folder(self):
        # PR #96 review round 4: `-c core.worktree=<checkout>` made a scratch repo's checkout write the real checkout.
        # A scratch write takes no -c option and writes no config that points git elsewhere (the user, 2026-11-30).
        repo, checkout = self.repo, ELSEWHERE + "/claude-setup"
        for command, cwd in (
            ('git -C "%s" -c core.worktree=%s checkout .' % (repo, checkout), ROOT),
            ('git -C "%s" config core.worktree %s' % (repo, checkout), ROOT),
            ("git -c user.name=probe -c user.email=p@example.invalid commit --allow-empty -m probe", repo),
            ("git --config-env=core.hooksPath=HOOKS commit --allow-empty -m x", repo),
            ("git config core.hooksPath hooks", repo),
            ("git config set core.worktree %s" % checkout, repo),
            ("git config --add core.worktree %s" % checkout, repo),
            ("git config --replace-all core.hooksPath %s/hooks" % ELSEWHERE, repo),
            ("git config core.fsmonitor %s/x.exe" % ELSEWHERE, repo),
            ("git config core.excludesFile ../../../x", repo),
            ("git config include.path C:/Users/x/.gitconfig", repo),
            ("git config includeIf.gitdir:C:/dev/.path x.cfg", repo),
            ("git config --rename-section probe core", repo),
            ("git config --edit", repo),
            ("git config edit", repo),
            ("GIT_CONFIG_PARAMETERS=\"'core.worktree'='%s'\" git checkout ." % checkout, repo),
            ("GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=x git commit -m x", repo),
        ):
            self.refused(command, cwd=cwd)
            self.refused(command, tool="PowerShell", cwd=cwd)
        self.refused("$env:GIT_CONFIG_PARAMETERS = 'x'; git commit -m x", tool="PowerShell", cwd=repo)
        for command in ("git config core.worktree", "git config --get core.hooksPath", "git -c core.pager=cat log -1"):
            self.allowed(command, cwd=repo)  # reads

    def test_a_scratch_repo_whose_work_tree_is_elsewhere_is_refused(self):
        # However its config came to point outside (a hand-edited file), git's own answer for the work tree is checked.
        outside = tempfile.mkdtemp(prefix="_scout_test_", dir=ROOT)
        self.addCleanup(shutil.rmtree, outside, True)
        git(self.repo, "config", "core.worktree", outside.replace("\\", "/"))
        for command in ("git checkout .", "git add -A", "git commit --allow-empty -m x"):
            self.refused(command, cwd=self.repo)
        self.allowed("git status", cwd=self.repo)

    def test_a_bare_scratch_repo_takes_writes(self):
        bare = os.path.join(self.tmp, "b.git")
        git(self.tmp, "init", "-q", "--bare", bare)
        for command in ("git symbolic-ref HEAD refs/heads/trunk", "git config probe.x y"):
            self.allowed(command, cwd=bare)
        self.allowed('git -C "%s" symbolic-ref HEAD refs/heads/trunk' % bare, cwd=ROOT)

    def test_in_a_scratch_repo_a_push_and_a_global_write_are_still_refused(self):
        for command in ("git push origin main", "git push", "git send-pack C:/dev/x main", "git subtree push -P x o b",
                        "git lfs push origin main", "git lfs push --all origin", "git lfs pre-push origin x",  # #100 item 9
                        "git-lfs push origin main",  # PR #108 round 2 item 1
                        "git config --global user.name x", "git config --system core.x y",
                        "git config --file C:/Users/x/.gitconfig user.name x",
                        "git clone C:/dev/claude-setup copy", PR + "create --fill"):
            self.refused(command, cwd=self.repo)
            self.refused(command, tool="PowerShell", cwd=self.repo)


class BuilderGitGuardCompoundTest(GuardCase):
    """#81 item 9: ordinary compound commands from the #87 builders pass the builder profile; pushes beside them do not.
    (The refusals the builders saw read 'too complex to verify that it stays inside the worktree': Claude Code's own
    check on a worktree-isolated agent, not this guard.)"""
    script, args = GIT_GUARD, ("builder",)
    HEREDOC = "cat > notes.md <<'EOF'\nRun git checkout main, then git status.\nEOF"
    SHORT = "C:\\Users\\HOMEOF~1\\AppData\\Local\\Temp\\x"

    def test_compound_commands_pass(self):
        for command, tool in (
            ("cd skills && git status", "Bash"),
            ("cd skills/pre-merge-review && git log --oneline -3", "Bash"),
            ("cd skills; git diff --stat", "PowerShell"),
            (self.HEREDOC, "Bash"),
            ("git clone C:/dev/claude-setup " + self.SHORT, "Bash"),
            ("git clone C:\\dev\\claude-setup " + self.SHORT, "PowerShell"),
            ("git clone -q C:/dev/claude-setup C:/Users/HOMEOF~1/x && cd C:/Users/HOMEOF~1/x && git log -1", "Bash"),
        ):
            self.allowed(command, tool=tool)

    def test_a_push_beside_them_is_refused(self):
        for command in ("cd skills && git push origin b", "git clone C:/dev/x " + self.SHORT + " && git push",
                        "cd " + self.SHORT + " && git push -u origin b", "cd skills && " + PR + "create --fill"):
            self.refused(command)
            self.refused(command, tool="PowerShell")


class MergerGitGuardAllStreamsTest(GuardCase):
    """#81 item 3: PowerShell's all-streams redirect after the merger's push is a redirect, not a glob refspec."""
    script, args = GIT_GUARD, ("merger",)

    def test_the_plain_push_with_an_all_streams_redirect_passes(self):
        for command in ("git push origin worktree-matt-bootstrap *>&1", "git push -u origin worktree-matt-bootstrap *> $null",
                        "git push origin worktree-matt-bootstrap *>> push.log"):
            self.allowed(command, tool="PowerShell")

    def test_the_refusals_beside_it_hold(self):
        for command in ("git push origin main *>&1", "git push --force origin worktree-matt-bootstrap *>&1",
                        "git push origin 'refs/heads/*' *> $null", "git push origin a:main *>&1"):
            self.refused(command, tool="PowerShell")


class MergerGitGuardMoreHistoryTest(MergerGitGuardFolderTest):
    """#81 item 6: subtree pull, merge and add (each a commit), a notes write and a stash pop count as history changes
    for the merger's main check; #100 item 2: so does subtree split --rejoin, which merges the split back. The folder
    tests above run here too."""
    COMMANDS = ("subtree pull --prefix x origin main", "subtree merge -P x abc", "subtree add --prefix x ../lib main",
                "notes add -m x HEAD", "notes --ref review append -m x", "notes remove HEAD", "stash pop",
                "subtree split --rejoin -P x", "subtree split -P x --rejoin -b part", "subtree -P x split --rejoin")

    def test_they_are_refused_in_the_main_checkout(self):
        for sub in self.COMMANDS:
            self.refused('git -C "%s" %s' % (self.main, sub), tool="PowerShell")
            self.refused('cd "%s" && git %s' % (self.main.replace("\\", "/"), sub))

    def test_they_pass_in_the_integration_checkout_and_reads_pass_anywhere(self):
        for sub in self.COMMANDS:
            self.allowed('git -C "%s" %s' % (self.lead, sub), tool="PowerShell")
        for sub in ("notes", "notes list", "notes show HEAD", "stash list", "subtree split --prefix x"):
            self.allowed('git -C "%s" %s' % (self.main, sub), tool="PowerShell")


class HookInputEncodingTest(unittest.TestCase):
    """Claude Code sends the hook's JSON as UTF-8; under python -I -S the locale code page would decode it.
    Review r1 finding 4: on a cp1252 PC '●', '═' and Hebrew letters hold bytes cp1252 cannot decode."""

    TEXT = "● ═ שלום"

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="encoding test ")
        self.addCleanup(shutil.rmtree, self.tmp, True)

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

    def test_notes_guard_reads_utf8_whatever_the_code_page(self):
        # The config too: the installer writes it as UTF-8 with such letters as they are.
        wiki = os.path.join(self.tmp, "ויקי")
        os.makedirs(os.path.join(self.tmp, ".claude"))
        with open(os.path.join(self.tmp, *CONFIG.split("/")), "wb") as f:
            f.write(self.utf8({"wikiFolder": wiki}))
        note = os.path.join(wiki, "shared", "notes", "windows", "שלום.md")
        payload = {"tool_name": "Write", "tool_input": {"file_path": note, "content": self.TEXT}}
        with mock.patch.dict(os.environ, home_at(self.tmp)):
            with self.on_cp1252(payload):
                self.assertEqual(load(NOTES_GUARD, "notes_guard_enc").main(["notes_guard.py", "windows"]), 0)
            self.assertEqual(self.run_bytes(NOTES_GUARD, payload, "windows"), (0, ""))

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
        self.wiki = os.path.join(self.tmp, "wiki")
        self.root = os.path.join(self.wiki, "shared", "notes", "claude-code")  # not created: Write makes it
        self.names_the_wiki(CONFIG, self.wiki)

    def names_the_wiki(self, file, folder):
        return write(self.tmp, file, json.dumps({"projectsFolder": self.tmp, "wikiFolder": folder}))

    def write_to(self, path, cwd=None, notes="claude-code"):
        payload = {"tool_name": "Write", "tool_input": {"file_path": path, "content": "x"}, "cwd": cwd or ROOT}
        return run_hook(NOTES_GUARD, payload, notes, home=self.tmp)

    def test_a_file_in_the_notes_folder_passes(self):
        self.assertEqual(self.write_to(os.path.join(self.root, "2026-11-29-levers.md")), (0, ""))
        self.assertEqual(self.write_to(os.path.join(self.root, "sub", "a.md")), (0, ""))

    def test_slashes_case_and_a_trailing_slash_do_not_matter(self):
        wiki = self.wiki.replace("\\", "/") + "/"
        path = os.path.join(self.root, "a.md")
        self.names_the_wiki(CONFIG, wiki)
        self.assertEqual(self.write_to(path.replace("\\", "/")), (0, ""))
        if os.name == "nt":
            self.names_the_wiki(CONFIG, wiki.lower())
            self.assertEqual(self.write_to(path.upper()), (0, ""))

    def test_with_no_config_the_state_file_names_the_wiki(self):
        # #536 (spec #512): a PC the old installer set up has no config until it moves over; install.ps1 records the
        # folder in the state file.
        os.remove(os.path.join(self.tmp, *CONFIG.split("/")))
        self.names_the_wiki(STATE, self.wiki)
        self.assertEqual(self.write_to(os.path.join(self.root, "a.md")), (0, ""))
        self.assertEqual(self.write_to(os.path.join(ROOT, "README.md"))[0], 2)

    def test_where_there_is_a_config_the_state_files_folder_counts_for_nothing(self):
        old = os.path.join(self.tmp, "old wiki")
        self.names_the_wiki(STATE, old)
        self.assertEqual(self.write_to(os.path.join(self.root, "a.md")), (0, ""))
        self.assertEqual(self.write_to(os.path.join(old, "shared", "notes", "claude-code", "a.md"))[0], 2)

    def assert_no_wiki(self, *said):
        """A note that would land in the wiki, and one in the hook's own folder, are both refused, with said in the
        reason."""
        for path in (os.path.join(self.root, "a.md"), os.path.join(ROOT, "shared", "notes", "claude-code", "a.md")):
            code, err = self.write_to(path)
            self.assertEqual(code, 2, path)
            for token in ("Refused by notes_guard", "Why:", *said):
                self.assertIn(token, err)

    def test_with_neither_file_it_refuses_and_says_the_pc_is_not_set_up(self):
        os.remove(os.path.join(self.tmp, *CONFIG.split("/")))
        self.assert_no_wiki("not set up", CONFIG, STATE)
        # A PC whose last install.ps1 did not record the folder yet.
        write(self.tmp, STATE, '{"repo": "C:\\\\dev\\\\claude-setup"}')
        self.assert_no_wiki("not set up", CONFIG, STATE)

    def test_a_config_it_cannot_use_is_refused_by_name_whatever_the_state_file_says(self):
        self.names_the_wiki(STATE, self.wiki)
        relative = json.dumps({"wikiFolder": "."})  # it would stand for the folder the hook runs in, a repo's
        for text in ("", "{", "[]", '"x"', "{}", '{"wikiFolder": null}', '{"wikiFolder": ""}', '{"wikiFolder": 1}', relative):
            with self.subTest(config=text):
                write(self.tmp, CONFIG, text)
                self.assert_no_wiki(CONFIG)
                self.assertNotIn(STATE, self.write_to(os.path.join(self.root, "a.md"))[1])

    def test_a_state_file_it_cannot_use_is_refused_by_name(self):
        os.remove(os.path.join(self.tmp, *CONFIG.split("/")))
        for text in ("{", "[]", '{"wikiFolder": "."}'):
            with self.subTest(state=text):
                write(self.tmp, STATE, text)
                self.assert_no_wiki(STATE)

    def test_a_config_an_editor_saved_with_a_byte_order_mark_is_read(self):
        write(self.tmp, CONFIG, "\ufeff" + json.dumps({"wikiFolder": self.wiki}))
        self.assertEqual(self.write_to(os.path.join(self.root, "a.md")), (0, ""))

    def test_the_notes_folder_is_a_name_never_a_path(self):
        # Why: a path could lead out of the wiki the config names, as the full one wired before #536 would.
        for notes in ("C:/dev/agent-wiki/shared/notes/claude-code", self.root, "../..", "..", "a/b", "a\\b", " "):
            code, err = self.write_to(os.path.join(self.root, "a.md"), notes=notes)
            self.assertEqual(code, 2, notes)
            self.assertIn("guard", err)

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
            code, err = run_hook(NOTES_GUARD, None, "claude-code", raw=raw, home=self.tmp)
            self.assertEqual(code, 2, raw)
            self.assertIn("guard", err)
        payload = {"tool_name": "Write", "tool_input": {"file_path": os.path.join(self.root, "a.md")}}
        code, err = run_hook(NOTES_GUARD, payload, home=self.tmp)
        self.assertEqual(code, 2)  # no notes folder given
        self.assertIn("guard", err)


class GitGuardLocatorTest(GuardCase):
    """#100 item 5: a locator (which, where.exe, Get-Command, command -v, type, Test-Path) takes a quoted path to git or
    gh as data; a quoted path where a command starts is still a call."""
    script = GIT_GUARD
    GIT_EXE, GH_EXE = '"C:/Program Files/Git/cmd/git.exe"', "'C:\\Program Files\\GitHub CLI\\gh.exe'"

    def test_a_locator_takes_a_quoted_path_as_data(self):
        git_exe, gh_exe = self.GIT_EXE, self.GH_EXE
        for profile in ("scout", "builder", "merger"):
            self.args = (profile,)
            for command in ("which %s %s" % (git_exe, gh_exe), "command -v %s %s" % (git_exe, gh_exe),
                            "where.exe %s %s" % (gh_exe, git_exe), "type -a %s %s" % (git_exe, gh_exe),
                            "Get-Command %s -ErrorAction SilentlyContinue" % git_exe,
                            "gcm -Name %s, %s -All" % (gh_exe, git_exe),
                            "Test-Path %s -PathType Leaf" % git_exe, "git status; which %s %s" % (gh_exe, git_exe)):
                self.allowed(command)
                self.allowed(command, tool="PowerShell")

    def test_a_quoted_path_where_a_command_starts_is_still_a_call(self):
        git_exe, gh_exe = self.GIT_EXE, self.GH_EXE
        for profile in ("scout", "builder"):
            self.args = (profile,)
            for command in ("%s push origin x" % git_exe, "command %s push origin x" % git_exe,
                            "which %s; %s push origin x" % (git_exe, git_exe), "which x && %s pr merge 1" % gh_exe,
                            "echo which %s push origin x" % git_exe):
                self.refused(command)
                self.refused(command, tool="PowerShell")


class GitGuardStrictReadingTest(GuardCase):
    """PR #96 review round 4 (sim 0007 attempt 5): every profile reads git and gh words as main does, a git or gh word
    followed by a space anywhere is a call, so a word at the end of a command is no call and a scout searches as g[i]t."""
    script = GIT_GUARD

    def test_a_git_or_gh_word_at_the_end_of_a_command_is_no_call(self):
        for profile in ("builder", "merger", "scout"):
            self.args = (profile,)
            for command in ("python -m unittest tests.test_agent_hooks -k git", "git log --grep git",
                            'git log -1 --format=%s | grep -c "drop gh"'):
                self.allowed(command)
        self.args = ("builder",)
        self.allowed('git commit -m "Refs #9: drop gh"')
        self.allowed('git commit -m "Refs #9: drop gh"', tool="PowerShell")

    def test_gits_path_options_are_reads(self):
        # #100 item 7: an option with no subcommand runs none.
        for profile in ("builder", "merger", "scout"):
            self.args = (profile,)
            for command in ("git --exec-path", "git --html-path", "git --man-path", "git --info-path",
                            "git --exec-path && git --version"):
                self.allowed(command)
                self.allowed(command, tool="PowerShell")

    def test_a_scouts_search_for_git_or_gh_text_passes_spelled_g_i_t(self):
        # #100 item 3 (sim 0007 attempts 5 and 8): the strict reading stays, in any case, a gh phrase with no verb
        # included, so the scouts' and verifiers' files say to spell such a search g[i]t / g[h].
        self.args = ("scout",)
        for command in ('rg -n "gh pr create" docs', 'rg -n "Git Bash" docs', "Select-String -Pattern 'GH pr create' x.md",
                        'rg -l "gh pr" docs | xargs wc -l', "Select-String -Pattern 'GH pr' x.md | parallel echo",
                        "Select-String -Pattern 'GH pr' x.md", 'rg -n "gh issue" docs'):
            self.refused(command)
            self.refused(command, tool="PowerShell")
        for command in ('rg -n "g[h] pr create" docs', 'rg -n "G[i]t Bash" docs', "Select-String -Pattern 'G[H] pr' x.md",
                        'rg -l "g[h] pr" docs | xargs wc -l'):
            self.allowed(command)
            self.allowed(command, tool="PowerShell")


class GitGuardLfsProgramTest(GuardCase):
    """PR #108 review round 2 item 1: the git-lfs program (on PATH in Git Bash) is `git lfs`, so its push is refused
    wherever `git lfs push` is."""
    script = GIT_GUARD

    def test_git_lfs_push_is_refused_in_every_profile(self):
        for profile in ("builder", "merger", "scout"):
            self.args = (profile,)
            for command in ("git-lfs push origin feature", "git-lfs.exe push --all origin", "git-lfs pre-push origin x",
                            '"C:/Program Files/Git/mingw64/bin/git-lfs.exe" push origin x',
                            "git status && git-lfs push origin feature"):
                self.refused(command)
                self.refused(command, tool="PowerShell")

    def test_a_builders_other_git_lfs_calls_pass(self):
        self.args = ("builder",)
        for command in ("git-lfs pull", "git-lfs ls-files", "git-lfs version"):
            self.allowed(command)


class GitGuardLocatorResultTest(GuardCase):
    """PR #108 review round 2 item 2: a locator inside `(...)`, `$(...)` or behind `&` is no plain statement, so the
    path it finds may be run, with the words after the `)`: those are the call's."""
    script = GIT_GUARD
    GIT_EXE, GH_EXE = '"C:/Program Files/Git/cmd/git.exe"', '"/c/Program Files/GitHub CLI/gh.exe"'

    def test_a_scouts_run_locator_result_is_a_git_call(self):
        self.args = ("scout",)
        for command in ("$(which %s) commit -am x" % self.GIT_EXE,
                        "& (Get-Command %s -CommandType Application) commit -am x" % self.GIT_EXE,
                        "& (gcm %s) commit -am x" % self.GIT_EXE, "$(which %s) pr merge 1" % self.GH_EXE):
            self.refused(command)
            self.refused(command, tool="PowerShell")

    def test_a_builders_run_locator_result_cannot_push(self):
        self.args = ("builder",)
        for command in ("$(which %s) push origin x" % self.GIT_EXE, "& (Get-Command %s) push origin x" % self.GIT_EXE,
                        "& (Get-Command %s -CommandType Application) push origin x" % self.GIT_EXE,
                        "git status; & (Get-Command %s) push origin x" % self.GIT_EXE):
            self.refused(command)
            self.refused(command, tool="PowerShell")

    def test_a_plain_locator_statement_still_passes(self):
        for profile in ("scout", "builder"):
            self.args = (profile,)
            for command in ("which %s" % self.GIT_EXE, "git status && which -a %s" % self.GIT_EXE,
                            "git log -1 | where.exe %s" % self.GIT_EXE):
                self.allowed(command)
                self.allowed(command, tool="PowerShell")


def wired_commands():
    """Each distinct hook command in the agent files, as the engine reads it from their YAML."""
    commands = set()
    for file in os.listdir(AGENTS):
        if file.endswith(".md"):
            with open(os.path.join(AGENTS, file), encoding="utf-8") as f:
                commands.update(command for _, _, command, _ in hooks_of(front_and_body(f.read())[0]))
    return sorted(commands)


class HookCommandTest(unittest.TestCase):
    """#519 (spec #512): the commands the agent files wire, run in a shell as Claude Code runs them, on a PC with either
    Python name, both or neither."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hook command ")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def run_command(self, shell_path, command, path, payload):
        env = dict(os.environ, PATH=path, CLAUDE_PROJECT_DIR=ROOT, TEMP=HOOK_TEMP, TMP=HOOK_TEMP, TMPDIR=HOOK_TEMP,
                   **home_at(self.tmp))
        return subprocess.run([shell_path, "-c", command], input=json.dumps(payload), capture_output=True, text=True,
                              encoding="utf-8", env=env, timeout=60)

    def payloads(self, command):
        """(one the hook refuses or None, one it lets through) for the script the command runs."""
        if "check_edit.py" in command:  # advice, not a guard: its own findings need ruff or PowerShell on PATH
            return None, {"tool_input": {}, "cwd": ROOT}
        if "notes_guard.py" in command:
            wiki = os.path.join(self.tmp, "wiki")
            write(self.tmp, CONFIG, json.dumps({"wikiFolder": wiki}))
            note = os.path.join(wiki, "shared", "notes", command.split()[-1], "2026-12-23-a-note.md")
            return tuple({"tool_name": "Write", "tool_input": {"file_path": path}, "cwd": ROOT}
                         for path in (os.path.join(ROOT, "README.md"), note))
        return shell("git push --force origin x"), shell("ls")

    def each_command(self, names, stub=()):
        """(shell, command, PATH) for every wired command in every shell, each PATH holding only the fakes for names."""
        commands = wired_commands()
        self.assertTrue(commands)
        return [(shell_path, command, python_folder(os.path.join(self.tmp, "%s path %d" % (shell_name, i)), names, stub))
                for shell_name, shell_path in hook_shells(self) for i, command in enumerate(commands)]

    def assert_runs_by(self, name, names, stub=()):
        for shell_path, command, path in self.each_command(names, stub):
            with self.subTest(shell=shell_path, command=command):
                refused, passed = self.payloads(command)
                p = self.run_command(shell_path, command, path, passed)
                self.assertEqual((p.returncode, p.stderr), (0, ""))
                if refused:
                    p = self.run_command(shell_path, command, path, refused)
                    self.assertEqual(p.returncode, 2, p.stderr)
                    self.assertIn("Why:", p.stderr)
                self.assertEqual(set(pythons_ran(path)), {name})

    def test_with_python3_alone_every_hook_runs(self):
        self.assert_runs_by("python3", ["python3"])

    def test_with_python_alone_every_hook_runs(self):
        self.assert_runs_by("python", ["python"])

    def test_with_both_names_python_is_the_one_as_python3_may_be_the_stores_stub(self):
        self.assert_runs_by("python", ["python", "python3"], stub=["python3"])

    def test_with_neither_name_a_guard_refuses_whatever_it_is_given(self):
        # Why any exit but 0: onFailure: block, which test_roster.py pins on every guard, makes it a refusal.
        for shell_path, command, path in self.each_command([]):
            with self.subTest(shell=shell_path, command=command):
                p = self.run_command(shell_path, command, path, self.payloads(command)[1])
                self.assertEqual((p.returncode, p.stdout), (127, ""), p.stderr)

    def test_with_the_stores_stub_alone_a_guard_refuses_too(self):
        for shell_path, command, path in self.each_command(["python3"], stub=["python3"]):
            with self.subTest(shell=shell_path, command=command):
                self.assertEqual(self.run_command(shell_path, command, path, self.payloads(command)[1]).returncode, 49)

    def test_a_shell_this_pc_lacks_is_a_skip_that_names_it(self):
        # #518: the shell was left out without a word, so each test above passed having run in no shell at all.
        result = unittest.TestResult()
        with mock.patch.object(support, "git_bash", lambda: None), mock.patch.object(support, "posix_shell", lambda: None):
            type(self)("test_with_python3_alone_every_hook_runs").run(result)
        self.assertEqual((result.failures, result.errors), ([], []))
        self.assertEqual(len(result.skipped), 2, result.skipped)
        for (_, reason), name in zip(result.skipped, ("bash", "plain POSIX shell")):
            self.assertIn(name, reason)


if __name__ == "__main__":
    unittest.main()
