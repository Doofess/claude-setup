"""The roster's hook scripts (.claude/hooks): each is fed the JSON Claude Code gives a hook on stdin.
Exit 2 with a reason on stderr is a refusal (a guard) or feedback (the edit check); exit 0 lets the call through."""
import glob
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import typing
import unittest
import uuid
import zlib
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, ".claude", "hooks")
CHECK_EDIT = os.path.join(HOOKS, "check_edit.py")
GIT_GUARD = os.path.join(HOOKS, "git_guard.py")
NOTES_GUARD = os.path.join(HOOKS, "notes_guard.py")
PR = "gh pr "  # joined below, so no line of this file holds a whole PR command
# Why: a console's code pages are the whole console's, so a PowerShell run that shares the runner's meets the pages
# another test set in tests/run.py's pool; each gets a hidden console of its own (#141, test_install.EngineCallsTest).
OWN_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def kernel32():
    """Windows' kernel32, with the calls this file makes declared."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                wintypes.DWORD, wintypes.HANDLE]
    k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID,
                                    wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k32.WaitForSingleObject.restype = wintypes.DWORD
    return k32


class Proc(typing.NamedTuple):
    """A process a stand-in noted: its pid and its start, a UTC FILETIME. Why the start: a pid is used again."""
    pid: int
    start: int


def noted(note):
    """The processes a note file names, one "<pid> <start>" line each; none while it does not exist."""
    try:
        with open(note, encoding="utf-8") as f:
            return [Proc(*map(int, line.split())) for line in f if line.strip()]
    except FileNotFoundError:
        return []


def running(proc):
    """Whether proc still runs: False once it ended, or once no process, or another, has its pid."""
    import ctypes
    from ctypes import wintypes
    k32 = kernel32()
    handle = k32.OpenProcess(0x1000 | 0x00100000, False, proc.pid)  # PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE
    if not handle:
        return False
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        if not k32.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
            raise ctypes.WinError(ctypes.get_last_error())
        if (times[0].dwHighDateTime << 32 | times[0].dwLowDateTime) != proc.start:
            return False
        state = k32.WaitForSingleObject(handle, 0)
        if state not in (0, 0x102):  # WAIT_OBJECT_0: it ended; WAIT_TIMEOUT: it runs; else WAIT_FAILED
            raise ctypes.WinError(ctypes.get_last_error())
        return state == 0x102
    finally:
        k32.CloseHandle(handle)


def app_alias(path, package):
    """Make path an app execution alias of package, as Windows makes %LOCALAPPDATA%\\Microsoft\\WindowsApps\\wt.exe: a
    reparse point (tag IO_REPARSE_TAG_APPEXECLINK, version 3) whose data names the package, its app id and its exe,
    each a UTF-16 string ending in NUL. A user without admin rights may set one (probed on 2026-12-16)."""
    import ctypes
    from ctypes import wintypes
    k32 = kernel32()
    open(path, "wb").close()
    strings = [package, package + "!App", "C:\\Program Files\\WindowsApps\\%s\\wt.exe" % package, "0", ""]
    payload = (3).to_bytes(4, "little") + "\0".join(strings).encode("utf-16-le")
    data = (0x8000001B).to_bytes(4, "little") + len(payload).to_bytes(2, "little") + bytes(2) + payload
    # GENERIC_WRITE; FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS; FSCTL_SET_REPARSE_POINT
    h = k32.CreateFileW(path, 0x40000000, 7, None, 3, 0x00200000 | 0x02000000, None)
    try:
        done = wintypes.DWORD()
        if not k32.DeviceIoControl(h, 0x900A4, data, len(data), None, 0, ctypes.byref(done), None):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        k32.CloseHandle(h)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HOOK_TEMP = None  # the hooks' temp folder, the scouts' scratch root: a fresh folder that holds no checkout
CAPTURE_TEMP = None  # capture.ps1's temp folder in its tests: its demo's settings file and its notes go there


def setUpModule():
    # Why: git_guard takes any repo under the temp folder for a scout's scratch repo, so with the checkout itself
    # under the OS temp folder the writes these tests expect refused would pass (setup-review round 2).
    global HOOK_TEMP, CAPTURE_TEMP
    HOOK_TEMP = tempfile.mkdtemp(prefix="hook temp ")
    CAPTURE_TEMP = tempfile.mkdtemp(prefix="capture temp ")


def tearDownModule():
    shutil.rmtree(HOOK_TEMP, True)
    shutil.rmtree(CAPTURE_TEMP, True)


def run_hook(script, payload, *args, raw=None):
    """Run a hook the way the agent files do (python -I -S), with HOOK_TEMP as its temp folder, and return (exit code,
    stderr)."""
    text = raw if raw is not None else json.dumps(payload)
    env = dict(os.environ, TEMP=HOOK_TEMP, TMP=HOOK_TEMP, TMPDIR=HOOK_TEMP)
    p = subprocess.run([sys.executable, "-I", "-S", script, *args], input=text, capture_output=True, text=True, env=env)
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
        return [c.replace("<builder branch>", "worktree-agent-1").replace("<integration branch>", "worktree-matt-bootstrap")
                for c in commands]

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


LIVE_CHECK = os.path.join(ROOT, ".claude", "plugin", "skills", "live-check")  # setup:live-check (#296)
STOP_DEMO = os.path.join(LIVE_CHECK, "stop-demo.ps1")
CAPTURE = os.path.join(LIVE_CHECK, "capture.ps1")
MACHINE_LOCK = os.path.join(ROOT, "plugins", "lead", "scripts", "machine_lock.py")  # the lead plugin's lock (#372)
LEAD_NAME = "claude-setup-lead-353"  # a lead session's name, <project>-lead-<name> (#373): its live-check scratch folder's
HEX = "0123456789abcdef0123456789abcdef"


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
            ("git init C:/dev/probe", self.tmp),
            ('git init "%s" --separate-git-dir C:/dev/probe.git' % os.path.join(self.tmp, "p"), ROOT),
            ("git commit --allow-empty -m x", ROOT),
            ('git -C "%s" commit -m x' % ROOT, self.repo),
            ("cd C:/dev/agent-wiki && git commit -m x", self.repo),
            ("git worktree add C:/dev/wt", self.repo),
            ("cd $d && git init", ROOT),
            ("GIT_DIR=C:/dev/claude-setup/.git git commit -m x", self.repo),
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
        repo, checkout = self.repo, "C:/dev/claude-setup"
        for command, cwd in (
            ('git -C "%s" -c core.worktree=%s checkout .' % (repo, checkout), ROOT),
            ('git -C "%s" config core.worktree %s' % (repo, checkout), ROOT),
            ("git -c user.name=probe -c user.email=p@example.invalid commit --allow-empty -m probe", repo),
            ("git --config-env=core.hooksPath=HOOKS commit --allow-empty -m x", repo),
            ("git config core.hooksPath hooks", repo),
            ("git config set core.worktree %s" % checkout, repo),
            ("git config --add core.worktree %s" % checkout, repo),
            ("git config --replace-all core.hooksPath C:/dev/hooks", repo),
            ("git config core.fsmonitor C:/dev/x.exe", repo),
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


@unittest.skipUnless(HAS_PS, "needs powershell.exe")
class StopDemoScriptTest(unittest.TestCase):
    """stop-demo.ps1 stops one kept demo: the claude.exe whose command line carries its literal token. The fake demos
    here are cmd.exe copies named claude.exe, waiting on stdin, each with a fresh token, so nothing else can match."""

    @classmethod
    def setUpClass(cls):
        cls.temp = cls.temp_path()

    @staticmethod
    def temp_path():
        """Where capture.ps1 writes the demo's settings file, as PowerShell sees it."""
        p = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "[IO.Path]::GetTempPath()"],
                           capture_output=True, text=True, timeout=120, creationflags=OWN_CONSOLE)
        return p.stdout.strip()

    def stop_demo(self, token, stop_process=None):
        """Run the script; stop_process, if given, is a PowerShell body that stands in for Stop-Process."""
        if stop_process is None:
            command = ["-File", STOP_DEMO, "-Token", token]
        else:
            command = ["-Command", "function Stop-Process { [CmdletBinding()] param([int]$Id, [switch]$Force) %s }; "
                       "& '%s' -Token '%s'; exit $LASTEXITCODE" % (stop_process, STOP_DEMO, token)]
        p = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", *command], capture_output=True, text=True, timeout=120,
                           creationflags=OWN_CONSOLE)
        return p.returncode, p.stdout + p.stderr

    def settings_file(self, token):
        path = os.path.join(self.temp, "livecheck-%s.json" % token)
        with open(path, "w") as f:
            f.write("{}")
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        return path

    def fake_demo(self, token):
        if not hasattr(self, "fake"):
            folder = tempfile.mkdtemp(prefix="fake demo ")
            self.addCleanup(shutil.rmtree, folder, True)
            self.fake = os.path.join(folder, "claude.exe")
            shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe"), self.fake)
        p = subprocess.Popen([self.fake, "/d", "/k", "rem --settings livecheck-%s.json" % token], stdin=subprocess.PIPE,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(p.wait, 30)
        self.addCleanup(p.kill)
        self.addCleanup(p.stdin.close)
        return p

    def test_both_live_check_scripts_parse_under_windows_powershell_51(self):
        for path in (STOP_DEMO, CAPTURE):
            p = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", CHECK.PS_SCRIPT],
                               env=dict(os.environ, CHECK_EDIT_FILE=path), capture_output=True, text=True, timeout=120,
                               creationflags=OWN_CONSOLE)
            self.assertEqual((p.returncode, p.stdout.strip()), (0, ""), path + "\n" + p.stderr)

    def test_only_the_literal_capture_token_is_accepted(self):
        for token in ("$token", "livecheck-", "livecheck-*", "livecheck-%", "livecheck-ab12", HEX, "livecheck-" + HEX.upper(),
                      "livecheck-" + HEX + "0", "livecheck-" + HEX[:-1] + "*", "livecheck-" + HEX + "|claude", "LIVECHK" + HEX[:8]):
            code, out = self.stop_demo(token)
            self.assertEqual(code, 1, token)
            self.assertIn("refused", out, token)

    def test_a_demo_that_exited_before_the_stop_is_cleaned_up(self):
        # Review r4 finding 3: the demo can exit on its own; its settings file still goes.
        token = uuid.uuid4().hex
        demo = self.fake_demo(token)
        demo.stdin.close()  # cmd /k ends at the end of its input
        self.assertIsNotNone(demo.wait(30))
        settings = self.settings_file(token)
        code, out = self.stop_demo("livecheck-" + token)
        self.assertEqual(code, 0, out)
        self.assertIn("no demo running", out)
        self.assertFalse(os.path.exists(settings))

    def test_a_kept_second_prompt_demos_turn_marker_goes_with_its_settings_file(self):
        # PR #225 review round 1 finding 2: a -Then demo's Stop hook writes livecheck-<token>.turns while it runs.
        token = uuid.uuid4().hex
        settings = self.settings_file(token)
        marker = settings[:-len(".json")] + ".turns"
        with open(marker, "w") as f:
            f.write("transcript.jsonl\n")
        self.addCleanup(lambda: os.path.exists(marker) and os.remove(marker))
        code, out = self.stop_demo("livecheck-" + token)
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(settings))
        self.assertFalse(os.path.exists(marker))

    def test_a_late_start_marker_goes_with_its_settings_file(self):
        # PR #225 review round 3 finding 1: a SessionStart hook that runs after capture.ps1 removed livecheck-<token>.start
        # (a slow start-up, a trust prompt, a kept demo still booting) writes it again.
        token = uuid.uuid4().hex
        settings = self.settings_file(token)
        marker = settings[:-len(".json")] + ".start"
        with open(marker, "w") as f:
            f.write("transcript.jsonl\n")
        self.addCleanup(lambda: os.path.exists(marker) and os.remove(marker))
        code, out = self.stop_demo("livecheck-" + token)
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(marker))

    def test_the_one_demo_is_stopped_named_and_cleaned_up(self):
        token = uuid.uuid4().hex
        demo, settings = self.fake_demo(token), self.settings_file(token)
        code, out = self.stop_demo("livecheck-" + token)
        self.assertEqual(code, 0, out)
        self.assertIn("stopped claude.exe %d" % demo.pid, out)
        self.assertIsNotNone(demo.wait(30))
        self.assertFalse(os.path.exists(settings))

    def test_a_demo_gone_by_the_time_of_the_stop_is_reported_and_cleaned_up(self):
        # Found alive, gone when stopped: the stand-in ends it, then fails as Stop-Process does on a missing id.
        token = uuid.uuid4().hex
        demo, settings = self.fake_demo(token), self.settings_file(token)
        code, out = self.stop_demo("livecheck-" + token, "[Diagnostics.Process]::GetProcessById($Id).Kill(); "
                                   "Microsoft.PowerShell.Utility\\Start-Sleep -Milliseconds 300; "
                                   "throw ('Cannot find a process with the process identifier {0}.' -f $Id)")
        self.assertEqual(code, 0, out)
        self.assertIn("claude.exe %d had already exited" % demo.pid, out)
        self.assertFalse(os.path.exists(settings))

    def test_a_denied_stop_is_reported_and_still_cleaned_up(self):
        token = uuid.uuid4().hex
        demo, settings = self.fake_demo(token), self.settings_file(token)
        code, out = self.stop_demo("livecheck-" + token, "throw 'Access is denied'")
        self.assertEqual(code, 1, out)
        self.assertIn("could not stop claude.exe %d: Access is denied" % demo.pid, out)
        self.assertFalse(os.path.exists(settings))
        self.assertIsNone(demo.poll())

    def test_two_processes_with_the_token_are_both_left_alone(self):
        token = uuid.uuid4().hex
        demos, settings = [self.fake_demo(token), self.fake_demo(token)], self.settings_file(token)
        code, out = self.stop_demo("livecheck-" + token)
        self.assertEqual(code, 1, out)
        self.assertIn("refused", out)
        self.assertEqual([d.poll() for d in demos], [None, None])
        self.assertTrue(os.path.exists(settings))  # it touches nothing: the window would take the processes with it

    def test_capture_has_no_stop_of_its_own(self):
        with open(CAPTURE, encoding="utf-8") as f:
            self.assertNotRegex(f.read(), r"(?i)stop-process|\.kill\(")  # one implementation: the stop is the script's


@unittest.skipUnless(HAS_PS, "needs powershell.exe")
class CaptureScriptTest(unittest.TestCase):
    """capture.ps1 end to end without a real demo: a stand-in Start-Process opens a small off-screen window titled as
    the demo's would be (no claude.exe, so the demo has already exited), and Start-Sleep returns at once."""

    # Why checked (PR #465 review): a capture's note in this PC's own temp folder is read by every real capture after
    # it, and one saying its removal left entries is acted on, so no test capture writes one there.
    @classmethod
    def setUpClass(cls):
        cls.real_notes = set(glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), "livecheck-*.owner")))

    @classmethod
    def tearDownClass(cls):
        gained = set(glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), "livecheck-*.owner"))) - cls.real_notes
        if gained:
            raise AssertionError("capture tests wrote notes into this PC's own temp folder: %s" % sorted(gained))

    QUIET_WINDOW = r"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -WarningAction SilentlyContinue -ReferencedAssemblies System.Windows.Forms, System.Drawing -TypeDefinition @'
public class QuietForm : System.Windows.Forms.Form {
  protected override bool ShowWithoutActivation { get { return true; } }
  protected override System.Windows.Forms.CreateParams CreateParams {
    get { var p = base.CreateParams; p.ExStyle |= 0x08000080; return p; } }  // no activation, no taskbar button
}
'@
function Start-Process { [CmdletBinding()] param([Parameter(Position=0)]$FilePath, $ArgumentList)
  Write-Output "started: $ArgumentList"
  Write-Output "wt: $FilePath"
  Write-Output "demo NO_COLOR=[$env:NO_COLOR]"   # the environment wt hands the demo: capture.ps1's own
  # With FAKE_THEME_DIR, a plugin the demo loads writes two theme files there at session start, one new, one changed.
  if ($env:FAKE_THEME_DIR) {
    foreach ($kind in 'dark', 'light') { [IO.File]::WriteAllText("$env:FAKE_THEME_DIR\paper-$kind.json", 'demo') }
  }
  # With FAKE_WT_SETTINGS, Terminal's settings file as the tab finds it is kept beside it (.seen), and FAKE_WT_FROM and
  # FAKE_WT_TO are an edit someone makes to it while the demo runs.
  if ($env:FAKE_WT_SETTINGS) {
    # Why caught: two captures started together copy at once, and a test of two reads no .seen.
    try { Copy-Item -LiteralPath $env:FAKE_WT_SETTINGS -Destination "$env:FAKE_WT_SETTINGS.seen" -ErrorAction Stop } catch { }
    if ($env:FAKE_WT_FROM) {
      $t = [IO.File]::ReadAllText($env:FAKE_WT_SETTINGS)
      [IO.File]::WriteAllText($env:FAKE_WT_SETTINGS, $t.Replace($env:FAKE_WT_FROM, $env:FAKE_WT_TO))
    }
  }
  # With FAKE_WT_TAB, the Terminal profile each tab opens in, one per launch, comma-separated ('asked': the --profile
  # given): the settings file's profile_id.py hook runs with it as WT_PROFILE_ID, as the engine runs SessionStart.
  if ($env:FAKE_WT_TAB) {
    $global:fakeTabs += 1
    $tabs = $env:FAKE_WT_TAB -split ','
    $tab = $tabs[[Math]::Min($global:fakeTabs, $tabs.Count) - 1]
    if ($tab -eq 'asked') { $tab = [regex]::Match($ArgumentList, '--profile ("[^"]+"|\S+)').Groups[1].Value.Trim('"') }
    $file = [regex]::Match($ArgumentList, '--settings ("[^"]+"|\S+)').Groups[1].Value.Trim('"')
    $note = @((Get-Content -Raw $file | ConvertFrom-Json).hooks.SessionStart | ForEach-Object { $_.hooks } |
      Where-Object { $_.command -like '*profile_id.py*' })[0].command
    if ($note) {   # a tab whose capture checks no profile has no such hook
      $paths = [regex]::Matches($note, '"([^"]+)"')
      $env:WT_PROFILE_ID = $tab
      & python -I -S $paths[0].Groups[1].Value $paths[1].Groups[1].Value
      Remove-Item env:WT_PROFILE_ID
    }
  }
  # With FAKE_LOCK_PROBE, whether the machine-wide lock (the test's own) is free while the demo runs: machine_lock.py
  # (its path FAKE_MACHINE_LOCK) runs a command at once when it is, and waits while another holds it. A probe still
  # waiting ends by itself: it runs its command once the capture frees the lock, or gives up once the capture is gone.
  # Its pid and start go in <the lock file>.probe, so the test waits for it to end before that file's folder goes.
  if ($env:FAKE_LOCK_PROBE) {
    $psi = New-Object Diagnostics.ProcessStartInfo 'python', ('-I -S "{0}" python -c pass' -f $env:FAKE_MACHINE_LOCK)
    $psi.UseShellExecute = $false; $psi.RedirectStandardError = $true; $psi.CreateNoWindow = $true
    $probe = [Diagnostics.Process]::Start($psi)
    # Why caught: a probe that already ran and ended has nothing to wait for.
    try { [IO.File]::AppendAllText("$env:LEAD_MACHINE_LOCK.probe", "$($probe.Id) $($probe.StartTime.ToFileTimeUtc())`n") } catch { }
    if ($probe.WaitForExit(3000)) { Write-Output 'lock during the demo: free' } else { Write-Output 'lock during the demo: held' }
  }
  # With FAKE_LOCK_HOLD, another command takes the machine-wide lock while the demo runs, and holds it until that file
  # exists, or its folder has gone (a holder the test never saw noted), or the test's process (pid FAKE_LOCK_OWNER) has,
  # as a worker that dies runs no cleanup. Its pid and start (a UTC FILETIME) go in <that file>.pid, so the test waits
  # for it to end.
  if ($env:FAKE_LOCK_HOLD) {
    $wait = "import os,sys,time,ctypes;k=ctypes.WinDLL('kernel32');k.OpenProcess.restype=ctypes.c_void_p;" +
      "k.WaitForSingleObject.argtypes=(ctypes.c_void_p,ctypes.c_ulong);h=k.OpenProcess(0x100000,0,int(sys.argv[2]));" +
      "print('held',flush=True);f=sys.argv[1];gone=lambda: not h or k.WaitForSingleObject(h,0)==0;" +
      "[time.sleep(0.1) for _ in iter(lambda: os.path.exists(f) or not os.path.isdir(os.path.dirname(f)) or gone(), True)]"
    $psi = New-Object Diagnostics.ProcessStartInfo 'python', ('-I -S "{0}" python -c "{1}" "{2}" {3}' -f
      $env:FAKE_MACHINE_LOCK, $wait, $env:FAKE_LOCK_HOLD, $env:FAKE_LOCK_OWNER)
    $psi.UseShellExecute = $false; $psi.RedirectStandardOutput = $true; $psi.CreateNoWindow = $true
    $global:fakeHolder = [Diagnostics.Process]::Start($psi)
    [IO.File]::WriteAllText("$env:FAKE_LOCK_HOLD.pid", "$($global:fakeHolder.Id) $($global:fakeHolder.StartTime.ToFileTimeUtc())")
    [void]$global:fakeHolder.StandardOutput.ReadLine()   # 'held': the lock is the holder's
  }
  # With FAKE_DEMO_WAIT, the demo runs until that file exists (at most 120 s), writing <that file>.up as it starts.
  if ($env:FAKE_DEMO_WAIT) {
    [IO.File]::WriteAllText("$env:FAKE_DEMO_WAIT.up", 'up')
    $until = (Get-Date).AddSeconds(120)
    while (-not [IO.File]::Exists($env:FAKE_DEMO_WAIT) -and (Get-Date) -lt $until) {
      Microsoft.PowerShell.Utility\Start-Sleep -Milliseconds 100 }
  }
  if ($env:FAKE_CLAUDE) {
    # The engine's part: a cmd.exe named claude.exe, in a console of its own with no window, carrying the settings
    # file's name, and stop.cmd, which runs the settings file's Stop hook as the engine does at a turn's end.
    # Why the windowless console: nothing a test starts takes focus.
    $settings = [regex]::Match($ArgumentList, '--settings ("[^"]+"|\S+)').Groups[1].Value.Trim('"')
    # With FAKE_FIRST_ROW the first prompt is a built-in command: no Stop hook, its output row in the transcript.
    $hooks = (Get-Content -Raw $settings | ConvertFrom-Json).hooks
    $stop = Join-Path (Split-Path $env:FAKE_CLAUDE) 'stop.cmd'
    [IO.File]::WriteAllText($stop, "@$($hooks.Stop[0].hooks[0].command) < `"$env:FAKE_STOP_INPUT`"`r`n")
    # With FAKE_CONTEXT, a typed /context runs that file: a doskey macro in the fake's console, under cmd.exe, the
    # name cmd reads its input as whatever its file is called.
    $macro = if ($env:FAKE_CONTEXT) { "doskey /exename=cmd.exe /context=call `"$env:FAKE_CONTEXT`" & " } else { '' }
    $psi = New-Object Diagnostics.ProcessStartInfo $env:FAKE_CLAUDE, "/d /k $macro rem --settings $(Split-Path -Leaf $settings)"
    $psi.UseShellExecute = $false; $psi.CreateNoWindow = $true
    [void][Diagnostics.Process]::Start($psi)
    if ($hooks.SessionStart) {
      $start = Join-Path (Split-Path $env:FAKE_CLAUDE) 'start.cmd'
      $startInput = if ($env:FAKE_START_INPUT) { $env:FAKE_START_INPUT } else { $env:FAKE_STOP_INPUT }
      [IO.File]::WriteAllText($start, "@$($hooks.SessionStart[0].hooks[0].command) < `"$startInput`"`r`n")
      & cmd.exe /d /c "call `"$start`""
    }
    # With FAKE_HOLD_INPUT, hold.cmd runs the PreToolUse hook as the engine does before a Read, on that input.
    if ($env:FAKE_HOLD_INPUT) {
      $hold = Join-Path (Split-Path $env:FAKE_CLAUDE) 'hold.cmd'
      [IO.File]::WriteAllText($hold, "@$($hooks.PreToolUse[0].hooks[0].command) < `"$env:FAKE_HOLD_INPUT`"`r`n")
    }
    if ($env:FAKE_FIRST_ROW) { [IO.File]::AppendAllText($env:FAKE_TRANSCRIPT, $env:FAKE_FIRST_ROW) }
    else { & cmd.exe /d /c "call `"$stop`"" }   # the first turn ends
  }
  if (-not $env:QUIET_WINDOW) { return }
  $f = New-Object QuietForm
  $f.Text = [regex]::Match($ArgumentList, 'LIVECHK[0-9a-f]{8}').Value
  $f.StartPosition = 'Manual'; $f.Location = New-Object Drawing.Point(-3000, -3000); $f.Size = New-Object Drawing.Size(240, 120)
  # With FAKE_WINDOW_SIZE (WxH), the window is that size with no frame, so its client rectangle is the whole of it; an H
  # of max is the tallest window this screen allows (SM_CYMAXTRACK), and max-N that less N px.
  if ($env:FAKE_WINDOW_SIZE) {
    $wh = $env:FAKE_WINDOW_SIZE -split 'x', 2
    if ($wh[1] -match '^max(-\d+)?$') {
      $less = if ($Matches[1]) { [int]$Matches[1] } else { 0 }
      $wh[1] = [Windows.Forms.SystemInformation]::MaxWindowTrackSize.Height + $less
    }
    $f.FormBorderStyle = 'None'; $f.Size = New-Object Drawing.Size([int]$wh[0], [int]$wh[1])
  }
  # The window draws on FAKE_WINDOW_BACK (rrggbb).
  $back = $env:FAKE_WINDOW_BACK
  # With FAKE_WT_RELOAD, Terminal reloads its settings file (FAKE_WT_SETTINGS) while the tab runs, as it does after every
  # write to it, and rebuilds the tab's settings from its profile alone (v1.25.3131.0: TerminalPaneContent::UpdateSettings
  # looks the profile up in TerminalSettingsCache::TryLookup, which makes them with CreateWithProfile, and
  # Terminal::UpdateSettings sets _suppressApplicationTitle from them). So the --colorScheme and
  # --suppressApplicationTitle wt started the tab with are lost: it draws on its profile's scheme (Campbell where none
  # names one), and claude.exe's own title replaces the --title, which the reload keeps, unless the profile suppresses
  # it (read from the source, the wiki's shared/notes/windows/2026-12-20-wt-reload-open-tab.md). A tab with no
  # --profile, or one the file does not hold, is in profiles.defaults.
  if ($env:FAKE_WT_RELOAD) {
    $t = [regex]::Replace([IO.File]::ReadAllText($env:FAKE_WT_SETTINGS), '(?s)/\*.*?\*/|//[^\n]*', '')
    $doc = [regex]::Replace($t, ',(\s*[}\]])', '$1') | ConvertFrom-Json
    $list = @(if ($doc.profiles -is [array]) { $doc.profiles } else { $doc.profiles.list })
    $asked = [regex]::Match($ArgumentList, '--profile ("[^"]+"|\S+)').Groups[1].Value.Trim('"')
    $tabEntry = @($list | Where-Object { $asked -and ("$($_.guid)" -eq $asked -or "$($_.name)" -ceq $asked) })[0]
    $defaults = if ($doc.profiles -is [array]) { $null } else { $doc.profiles.defaults }
    $suppress = @($tabEntry.suppressApplicationTitle, $defaults.suppressApplicationTitle) | Where-Object { $null -ne $_ } |
      Select-Object -First 1
    $named = @($tabEntry.colorScheme, $defaults.colorScheme, 'Campbell') | Where-Object { $_ } | Select-Object -First 1
    $inFile = @($doc.schemes | Where-Object { "$($_.name)" -ceq $named })
    $back = if ($inFile.Count) { "$($inFile[0].background)".TrimStart('#') } else {
      @{ 'Campbell' = '0C0C0C'; 'One Half Light' = 'FAFAFA' }[$named] }
    if (-not $suppress) { $f.Text = "$([char]0x2733) Claude Code" }
  }
  if ($back) { $f.BackColor = [Drawing.ColorTranslator]::FromHtml("#$back") }
  # With FAKE_WINDOW_TEXT, the window shows that text in black, a row contrast.py measures.
  if ($env:FAKE_WINDOW_TEXT) {
    $l = New-Object Windows.Forms.Label
    $l.Text = $env:FAKE_WINDOW_TEXT; $l.ForeColor = [Drawing.Color]::Black; $l.AutoSize = $true
    $l.Location = New-Object Drawing.Point(10, 20); $f.Controls.Add($l)
  }
  $f.Show() }
# Every wait returns at once. With FAKE_SLEEP_LOG, each wait in seconds is noted in that file, one line each.
function Start-Sleep { param($Seconds, $Milliseconds)
  if ($env:FAKE_SLEEP_LOG -and $null -ne $Seconds) { [IO.File]::AppendAllText($env:FAKE_SLEEP_LOG, "$Seconds`n") } }
# With FAKE_SCRATCH, the standing scratch folder's subfolders exist, so no test makes or reads the real one.
function Test-Path { [CmdletBinding()] param([Parameter(Position=0)]$Path, $LiteralPath, $PathType)
  if ($env:FAKE_SCRATCH -and "$LiteralPath" -like 'C:\dev\livecheck-scratch\*') { return $true }
  Microsoft.PowerShell.Management\Test-Path @PSBoundParameters }
"""

    TOP_USAGE = "Usage: claude [options] [command] [prompt]"

    def fake_claude(self, script):
        """A PATH whose claude is a claude.cmd running script: capture.ps1 asks it whether a one-word -Prompt is one."""
        folder = tempfile.mkdtemp(prefix="fake claude ")
        self.addCleanup(shutil.rmtree, folder, True)
        write(folder, "claude.cmd", "@echo off\r\n" + script)
        return folder + os.pathsep + os.environ["PATH"]

    def capture_command(self, args, window, env, shell, picture=None, location=None):
        """The command line, environment and PNG path of a capture with args: its -Out the text picture, else a.png in a
        fresh folder, with PowerShell's location set to the folder location first, where one is given."""
        if picture is None:
            folder = tempfile.mkdtemp(prefix="capture test ")
            self.addCleanup(shutil.rmtree, folder, True)
            picture = os.path.join(folder, "a.png")
        png = picture
        wait = "" if "-Wait" in args else "-Wait 2 "  # a -Wait of the test's own, else 2
        where = "Set-Location -LiteralPath '%s'; " % location if location else ""
        command = self.QUIET_WINDOW + where + "& '%s' -Out '%s' %s%s; exit $LASTEXITCODE" % (
            CAPTURE, png, wait, " ".join(args))
        # Why a scratch config folder by default: capture.ps1 reads the installed plugins and agents there, never the
        # user's. Why a lock file of the test's own (#375): a -Background capture takes the machine-wide lock, never this
        # PC's.
        config = tempfile.mkdtemp(prefix="capture config ")
        self.addCleanup(shutil.rmtree, config, True)
        # Why a temp folder of the tests' own (PR #465 review): capture.ps1 writes its demo's settings file and its
        # notes there, and a real capture reads this PC's own temp folder's notes and acts on them.
        env = dict(os.environ, QUIET_WINDOW="1" if window else "", **{
            "CLAUDE_CONFIG_DIR": config, "LEAD_MACHINE_LOCK": os.path.join(config, "machine.lock"), **(env or {}),
            "TEMP": CAPTURE_TEMP, "TMP": CAPTURE_TEMP, "TMPDIR": CAPTURE_TEMP})
        # Why (#441): machine_lock.py takes this PC's own lock when LEAD_MACHINE_LOCK is empty, and the capture, its
        # stand-in holder and its probe all take the one this env names.
        lock = env["LEAD_MACHINE_LOCK"]
        pc = load(MACHINE_LOCK, "machine_lock_pc").LOCK
        self.assertTrue(lock and os.path.normcase(os.path.abspath(lock)) != os.path.normcase(pc),
                        "a capture test takes a lock file of the test's own, not %r" % lock)
        # Why (PR #465 review): a -Background capture reads, and edits, the settings of the Terminal wt starts, found
        # under LOCALAPPDATA, so a test of one names a stand-in's (terminal()), never this PC's own. A -Keep tab keeps
        # wt's flags alone, and reads none.
        if "-Background" in args and "-Keep" not in args:
            local = os.path.normcase(os.path.abspath(env.get("LOCALAPPDATA", "")))
            self.assertNotEqual(local, os.path.normcase(os.path.abspath(os.environ.get("LOCALAPPDATA", ""))),
                                "a capture test that reads Terminal's settings passes a LOCALAPPDATA of its own")
        # Why (PR #442 review): a probe still waiting holds the lock file open, which the folder's removal would leave.
        self.addCleanup(self.wait_ended, lock + ".probe", "a lock probe that gives up once its capture has ended")
        # Why a stub claude by default: a one-word -Prompt is checked with claude --help, never the installed engine's.
        if env["PATH"] == os.environ["PATH"]:
            env["PATH"] = self.fake_claude("echo %s\r\n" % self.TOP_USAGE)
        return [shell, "-NoProfile", "-NonInteractive", "-Command", command], env, png

    def run_capture(self, *args, window=True, env=None, shell="powershell.exe", cwd=None, picture=None, location=None):
        command, env, png = self.capture_command(args, window, env, shell, picture, location)
        # Why twice GIVE_UP and 2 min more: a -Then capture waits it out at most twice, once a turn, then stops its demo.
        p = subprocess.run(command, env=env, cwd=cwd, capture_output=True, text=True,
                           timeout=2 * int(self.GIVE_UP[1]) + 120, creationflags=OWN_CONSOLE)
        return p, png

    def capture(self, *args, window=True, env=None, shell="powershell.exe", cwd=None, picture=None, location=None):
        p, png = self.run_capture(*args, window=window, env=env, shell=shell, cwd=cwd, picture=picture,
                                  location=location)
        token = re.search(r"livecheck-([0-9a-f]{32})", p.stdout)
        self.assertIsNotNone(token, p.stdout + p.stderr)
        settings = os.path.join(CAPTURE_TEMP, "livecheck-%s.json" % token.group(1))
        self.addCleanup(lambda: os.path.exists(settings) and os.remove(settings))
        return p.returncode, p.stdout + p.stderr, png, settings

    def test_a_wait_under_15_captures_then_and_holds_the_stop_until_the_demo_ran_15_s(self):
        # #440 (the live check of 2026-12-20): a line a session shows only for its first 15 s was gone by a capture at
        # -Wait 15, a second after it went. A -Wait from 5 takes the picture that soon, and the demo still runs
        # 15 s from its window before its stop, past the fullscreen boot canary (a launch killed within 10 s of its first
        # frame is a strike). The hold counts the time since the window opened, the wait before the capture among it, so
        # -Wait 15 and over holds nothing in a real run; the stand-in's waits take no time, so here every capture holds.
        for wait, before_capture in (("5", 5), ("2", 5), ("15", 15), ("40", 40)):
            with self.subTest(wait=wait):
                folder = tempfile.mkdtemp(prefix="capture sleeps ")
                self.addCleanup(shutil.rmtree, folder, True)
                log = os.path.join(folder, "sleeps")
                code, out, png, settings = self.capture("-Wait", wait, env={"FAKE_SLEEP_LOG": log})
                self.assertEqual(code, 0, out)
                with open(log) as f:
                    sleeps = [int(s) for s in f.read().split()]
                self.assertIn(before_capture, sleeps, out)
                hold = re.search(r"(?s)saved .*holding the demo (\d+) s more before its stop.*closed its window", out)
                self.assertIsNotNone(hold, out)
                self.assertTrue(10 <= int(hold.group(1)) <= 15, out)
                self.assertIn(int(hold.group(1)), sleeps)

    def test_a_saved_png_exits_0_and_cleans_up_though_the_demo_had_exited(self):
        # Review r4 finding 3: a stop that found no demo used to throw, so capture exited 1 with the PNG saved.
        code, out, png, settings = self.capture()
        self.assertEqual(code, 0, out)
        self.assertIn("saved " + png, out)
        self.assertTrue(os.path.isfile(png))
        self.assertIn("no demo running", out)
        self.assertIn("closed its window, LIVECHK", out)
        self.assertFalse(os.path.exists(settings))
        self.assertIn(" --permission-mode bypassPermissions ", out)  # no prompt, no turn: it renders as before

    def test_a_picture_in_a_folder_not_there_yet_makes_that_folder_and_is_saved(self):
        # #496: two live checks on 2026-12-22 each lost a run to an -Out whose folder did not exist yet. The capture
        # makes the picture's missing folders and saves it there.
        folder = os.path.join(self.fresh_folder("capture out "), "new", "deeper")
        code, out, png, settings = self.capture(picture=os.path.join(folder, "a.png"))
        self.assertEqual(code, 0, out)
        self.assertIn("saved " + os.path.join(folder, "a.png"), out)
        self.assertEqual(os.listdir(folder), ["a.png"], out)

    def fresh_folder(self, prefix):
        """A new empty folder, removed after the test."""
        folder = tempfile.mkdtemp(prefix=prefix)
        self.addCleanup(shutil.rmtree, folder, True)
        return folder

    def test_a_picture_path_is_read_as_powershell_reads_it(self):
        # PR #498 review: .NET reads a path against its own current folder, not PowerShell's location, and takes ~ as a
        # folder's name, so -Out '~\shots\a.png' made a ~ folder in the checkout. -Out goes where PowerShell's own
        # commands put it: under the home folder, or the caller's location, and nothing lands in .NET's current folder.
        home = self.fresh_folder("capture home ")
        location = self.fresh_folder("capture location ")
        dotnet = self.fresh_folder("capture dotnet ")  # the process's current folder, which PowerShell's location is not
        for picture, want in (("~\\shots\\a.png", os.path.join(home, "shots", "a.png")),
                              ("pics\\a.png", os.path.join(location, "pics", "a.png"))):
            with self.subTest(picture=picture):
                code, out, png, settings = self.capture(
                    picture=picture, location=location, cwd=dotnet,
                    env={"USERPROFILE": home, "HOME": home})
                self.assertEqual(code, 0, out)
                self.assertIn("saved " + want, out)
                self.assertTrue(os.path.isfile(want), out)
                self.assertEqual(os.listdir(dotnet), [], out)

    def test_a_picture_path_that_is_no_file_path_is_refused_before_a_window_starts(self):
        # PR #498 review: a path on another provider's drive (the registry's HKCU:) names no file, and .NET would take
        # its provider path for a folder in its current one.
        dotnet = self.fresh_folder("capture dotnet ")
        p, png = self.run_capture(picture="HKCU:\\livecheck-test\\a.png", window=False, cwd=dotnet)
        out = p.stdout + p.stderr
        self.assertNotEqual(p.returncode, 0, out)
        self.assertIn("refused: -Out", out)
        self.assertNotIn("started:", out)
        self.assertEqual(os.listdir(dotnet), [], out)

    def test_a_capture_that_saves_no_picture_makes_no_folder_for_it(self):
        # PR #498 review: the picture's folder is made only as it is saved, so a capture refused for an option, or whose
        # window was never found, leaves the path as it found it.
        for args, window, said in ((("-Theme", "'my theme'"), True, "refused: -Theme"), ((), False, "window not found")):
            with self.subTest(said=said):
                root = self.fresh_folder("capture out ")
                p, png = self.run_capture(*args, window=window, picture=os.path.join(root, "new", "deeper", "a.png"))
                out = p.stdout + p.stderr
                token = re.search(r"livecheck-([0-9a-f]{32})", out)
                if token:  # the demo's settings file, which a capture that got as far as its window writes
                    settings = os.path.join(CAPTURE_TEMP, "livecheck-%s.json" % token.group(1))
                    self.addCleanup(lambda s=settings: os.path.exists(s) and os.remove(s))
                self.assertIn(said, out)
                self.assertEqual(os.listdir(root), [], out)

    def test_a_prompted_demo_runs_outside_bypass(self):
        # #113 (SIM 0009 attempt 3): a prompt runs a turn in a session with none of the calling agent's guards.
        code, out, png, settings = self.capture("-Prompt", "hello", window=False)
        self.assertIn(" --permission-mode dontAsk ", out)
        self.assertNotIn("bypassPermissions", out)
        code, out, png, settings = self.capture("-Prompt", "hello", "-Mode", "dontAsk", window=False)
        self.assertIn(" --permission-mode dontAsk ", out)
        # #119 review round 2: dontAsk let an unlisted Agent call run (2.1.332); a deny rule drops it in any mode.
        self.assertRegex(out, r" --disallowedTools Agent --")

    def test_a_prompted_demo_in_any_other_mode_is_refused_before_a_window_starts(self):
        # PR #118 review round 2 finding 3: an explicit -Mode ran the prompt's turn in that mode (plan, on
        # 2026-11-30, acted as the lead in the real checkout).
        for mode in ("bypassPermissions", "plan", "acceptEdits", "default", "auto"):
            p, png = self.run_capture("-Prompt", "hello", "-Mode", mode, window=False)
            out = p.stdout + p.stderr
            self.assertNotEqual(p.returncode, 0, mode + "\n" + out)
            self.assertIn("dontAsk", out, mode)
            self.assertNotIn("started:", out, mode)
            self.assertNotRegex(out, r"livecheck-[0-9a-f]{32}", mode)  # refused before the settings file
        code, out, png, settings = self.capture("-Mode", "plan", window=False)
        self.assertIn(" --permission-mode plan ", out)  # no prompt, no turn: -Mode works as before

    def test_every_demo_turns_chrome_off(self):
        # 2026-11-30: outside bypass, a demo stopped on the Chrome dialog, whose answer is written to ~/.claude.json.
        for args in ((), ("-Prompt", "hello")):
            code, out, png, settings = self.capture(*args, window=False)
            self.assertIn(" --no-chrome ", out, args)

    def test_a_prompted_demo_is_told_it_is_a_demo_and_keeps_its_prompt_last(self):
        # 2026-11-30: a prompted demo loaded the lead's rules and started on the lead's work.
        code, out, png, settings = self.capture("-Prompt", "hello", window=False)
        line = re.search(r"started: (.*)", out).group(1)
        self.assertRegex(line, r' --append-system-prompt "[^"]+" ')
        self.assertTrue(line.endswith(" hello"), line)
        code, out, png, settings = self.capture(window=False)
        self.assertNotIn("--append-system-prompt", out)  # no prompt, no turn to steer

    def test_an_agent_demo_starts_that_agent_and_runs_as_a_prompted_one(self):
        # #223 (SIM 0034): a check needed a fresh designer session, whose initialPrompt runs a turn of its own.
        code, out, png, settings = self.capture("-Agent", "designer", window=False)
        line = re.search(r"started: (.*)", out).group(1)
        self.assertIn(" --agent designer ", line)
        self.assertIn(" --permission-mode dontAsk ", line)
        self.assertRegex(line, r" --disallowedTools Agent --")
        self.assertIn("--append-system-prompt", line)
        p, png = self.run_capture("-Agent", "designer", "-Mode", "bypassPermissions", window=False)
        self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn("started:", p.stdout)

    def plugin_home(self):
        """A stand-in ~ holding the install's two plugin copies, as folders: no demo starts, so none is loaded."""
        home = tempfile.mkdtemp(prefix="capture home ")
        self.addCleanup(shutil.rmtree, home, True)
        for name in ("lead", "designer"):
            os.makedirs(os.path.join(home, ".claude", "claude-setup-plugins", name))
        return home

    @staticmethod
    def started(out):
        return re.search(r"started: (.*)", out).group(1)

    @staticmethod
    def as_wt(path):
        """A path as capture.ps1 hands it to wt: quoted when it holds a space."""
        return '"%s"' % path if " " in path else path

    # The keys every demo's settings file holds, whatever it is asked: Remote Control off (#448).
    DEMO_FORCED_SETTINGS = {"remoteControlAtStartup": False}

    def test_a_designer_demo_takes_the_designer_settings_under_its_own(self):
        # PR #225 review round 2 finding 3: the designer command passes ~/.claude/designer-settings.json too, so a demo
        # without it measures less than the real session. The demo's own keys win a clash.
        home = self.plugin_home()
        write(os.path.join(home, ".claude"), "designer-settings.json", json.dumps(
            {"effortLevel": "high", "enabledPlugins": {"p@m": True}, "env": {"X": "1"}}))
        env = {"USERPROFILE": home}
        code, out, png, settings = self.capture("-Launcher", "designer", "-Worktree", "'%s'" % ROOT, "-Keep",
                                                window=False, env=env)
        with open(settings, encoding="utf-8") as f:
            cfg = json.load(f)
        self.assertEqual(cfg["effortLevel"], "high", out)
        self.assertEqual(cfg["enabledPlugins"], {"p@m": True})
        self.assertEqual(cfg["env"], {"X": "1"}, out)  # the launcher's, as the demo sets none here
        code, out, png, settings = self.capture("-Agent", "other", "-Keep", window=False, env=env)
        with open(settings, encoding="utf-8") as f:
            self.assertNotIn("effortLevel", json.load(f))
        os.remove(os.path.join(home, ".claude", "designer-settings.json"))
        code, out, png, settings = self.capture("-Launcher", "designer", window=False, env=env)
        self.assertIn("designer-settings.json", out)  # missing: said, and the demo still starts
        self.assertIn("started:", out)
        write(os.path.join(home, ".claude"), "designer-settings.json", "{")  # #226 item 4: malformed, the same
        code, out, png, settings = self.capture("-Launcher", "designer", window=False, env=env)
        self.assertIn("designer-settings.json", out)
        self.assertIn("started:", out)
        write(os.path.join(home, ".claude"), "designer-settings.json", '"x"')  # PR #230 review 4: JSON, no object
        code, out, png, settings = self.capture("-Launcher", "designer", "-Keep", window=False, env=env)
        self.assertIn("designer-settings.json", out)
        with open(settings, encoding="utf-8") as f:
            self.assertEqual(json.load(f), self.DEMO_FORCED_SETTINGS)  # a string's Length is no key
        # PR #230 review round 2: pwsh 7 unrolls a top-level [{...}] into its one object.
        write(os.path.join(home, ".claude"), "designer-settings.json", '[{"effortLevel": "high"}]')
        code, out, png, settings = self.capture("-Launcher", "designer", "-Keep", window=False, env=env, shell="pwsh")
        with open(settings, encoding="utf-8") as f:
            self.assertEqual(json.load(f), self.DEMO_FORCED_SETTINGS, out)

    def test_a_designer_launch_is_built_as_the_designer_command_builds_it(self):
        # Spec #285, story 53 (C31): the designer plugin's agent from the install's copy, with /designer:loop as the
        # first turn when no prompt is given, as `designer` with nothing typed; a -Worktree's own plugins/designer.
        home = self.plugin_home()
        env = {"USERPROFILE": home}
        copy = os.path.join(home, ".claude", "claude-setup-plugins", "designer")
        code, out, png, settings = self.capture("-Launcher", "designer", window=False, env=env)
        line = self.started(out)
        self.assertIn(" --agent designer:designer ", line)
        self.assertIn(" --plugin-dir %s " % self.as_wt(copy), line)
        self.assertTrue(line.endswith(" /designer:loop"), line)
        self.assertIn(" --permission-mode dontAsk ", line)  # its first turn runs
        code, out, png, settings = self.capture("-Launcher", "designer", "-Prompt", "hello", window=False, env=env)
        line = self.started(out)
        self.assertTrue(line.endswith(" hello"), line)
        self.assertNotIn("/designer:loop", line)
        code, out, png, settings = self.capture("-Launcher", "designer", "-Worktree", "'%s'" % ROOT, window=False,
                                                env=env)
        self.assertIn(" --plugin-dir %s " % self.as_wt(os.path.join(ROOT, "plugins", "designer")), self.started(out))

    def lead_project(self, *names, agents=None, front="", body=""):
        """A project folder for a lead launch: .claude/<name>-settings.json for each name, .claude/agents/<name>.md for
        each of agents (all names by default), with front's lines in its frontmatter and body after it, a project
        plugin and a plugins/lead of its own."""
        top = tempfile.mkdtemp(prefix="lead project ")
        self.addCleanup(shutil.rmtree, top, True)
        os.makedirs(os.path.join(top, ".claude", "agents"))
        for folder in ((".claude", "plugin"), ("plugins", "lead")):
            os.makedirs(os.path.join(top, *folder))
        write(os.path.join(top, ".claude"), "settings.json", "{}")  # never a lead file
        for name in names:
            write(os.path.join(top, ".claude"), name + "-settings.json", json.dumps({"skillOverrides": {"x": "off"}}))
        for name in names if agents is None else agents:
            write(os.path.join(top, ".claude", "agents"), name + ".md", "---\nname: %s\n%s---\n%s" % (name, front, body))
        return top

    def test_a_lead_launch_is_built_as_the_lead_command_builds_it(self):
        # Spec #285, story 53 (C31): the folder's one lead settings file under the demo's own keys (two --settings do
        # not merge), its agent, the project plugin when there is one, then the lead plugin: the install's copy, or
        # a -Worktree's own plugins/lead. With no prompt no turn runs, as `lead` with nothing typed.
        home = self.plugin_home()
        env = {"USERPROFILE": home}
        top = self.lead_project("acme")
        copy = os.path.join(home, ".claude", "claude-setup-plugins", "lead")
        code, out, png, settings = self.capture("-Launcher", "lead", "-Keep", window=False, env=env, cwd=top)
        line = self.started(out)
        self.assertIn(" --agent acme ", line)
        self.assertIn(" --plugin-dir %s --plugin-dir %s" % (self.as_wt(os.path.join(top, ".claude", "plugin")),
                                                              self.as_wt(copy)), line)
        self.assertIn(" --permission-mode bypassPermissions ", line)
        with open(settings, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["skillOverrides"], {"x": "off"})
        code, out, png, settings = self.capture("-Launcher", "lead", "-Prompt", "hello", "-Worktree", "'%s'" % top,
                                                window=False, env=env)
        line = self.started(out)
        self.assertIn(" --plugin-dir %s" % self.as_wt(os.path.join(top, "plugins", "lead")), line)
        self.assertIn(" --permission-mode dontAsk ", line)
        self.assertTrue(line.endswith(" hello"), line)
        shutil.rmtree(os.path.join(top, ".claude", "plugin"))  # story 11: no project plugin, the lead plugin alone
        code, out, png, settings = self.capture("-Launcher", "lead", window=False, env=env, cwd=top)
        self.assertEqual(self.started(out).count("--plugin-dir"), 1, out)

    def test_a_lead_whose_agent_has_an_initial_prompt_runs_as_a_prompted_demo(self):
        # PR #300 review round 2: `lead` starts --agent <name> as -Agent does, so a lead agent's initialPrompt runs a
        # turn, and that turn runs only in dontAsk, with the Agent tool off and the demo's system prompt (#113, #119).
        env = {"USERPROFILE": self.plugin_home()}
        for front in ("initialPrompt: hi\n", "initialPrompt: |\n  hi\n", "InitialPrompt: ''\n"):
            top = self.lead_project("acme", front=front)
            code, out, png, settings = self.capture("-Launcher", "lead", window=False, env=env, cwd=top)
            line = self.started(out)
            self.assertIn(" --permission-mode dontAsk ", line, front)
            self.assertRegex(line, r" --disallowedTools Agent --")
            self.assertIn("--append-system-prompt", line)
            self.assert_refused_before_a_window("-Launcher", "lead", "-Mode", "bypassPermissions", env=env, cwd=top)
            # Its initialPrompt and a -Prompt may run as two first turns, as -Agent's may (#226).
            self.assert_refused_before_a_window("-Launcher", "lead", "-Prompt", "hi", "-Then", "/context", env=env,
                                                cwd=top)
        # Only the frontmatter's key: one the body names runs no turn, and a lead with none takes no -Then.
        top = self.lead_project("acme", body="initialPrompt: hi\n")
        code, out, png, settings = self.capture("-Launcher", "lead", window=False, env=env, cwd=top)
        self.assertIn(" --permission-mode bypassPermissions ", self.started(out))
        self.assert_refused_before_a_window("-Launcher", "lead", "-Then", "/context", env=env, cwd=top)
        # A frontmatter with no end may still hold one: counted as a turn.
        top = self.lead_project("acme")
        write(os.path.join(top, ".claude", "agents"), "acme.md", "---\nname: acme\n")
        code, out, png, settings = self.capture("-Launcher", "lead", window=False, env=env, cwd=top)
        self.assertIn(" --permission-mode dontAsk ", self.started(out))

    def test_a_launch_that_lead_or_designer_would_not_start_is_refused_before_a_window_starts(self):
        # Story 10, as `lead`: no lead settings file, several, or one without its agent file starts nothing; nor does
        # a launcher beside -Agent (both name the agent), or a plugin copy the install has not made.
        home = self.plugin_home()
        env = {"USERPROFILE": home}
        for top in (self.lead_project(), self.lead_project("acme", "other"), self.lead_project("acme", agents=())):
            self.assert_refused_before_a_window("-Launcher", "lead", env=env, cwd=top)
        self.assert_refused_before_a_window("-Launcher", "lead", "-Agent", "x", env=env, cwd=self.lead_project("acme"))
        self.assert_refused_before_a_window("-Launcher", "designer", "-Agent", "x", env=env)
        os.rmdir(os.path.join(home, ".claude", "claude-setup-plugins", "designer"))
        self.assert_refused_before_a_window("-Launcher", "designer", env=env)
        os.rmdir(os.path.join(home, ".claude", "claude-setup-plugins", "lead"))
        self.assert_refused_before_a_window("-Launcher", "lead", env=env, cwd=self.lead_project("acme"))

    LEAD = ("-Lead", LEAD_NAME)  # the lead whose scratch folder a -Project is in (#375)

    def test_a_project_is_a_plain_subfolder_name_or_refused_before_a_window_starts(self):
        # #224 (SIM 0035): a demo's project folder is a subfolder of the standing scratch folder, never a path.
        for name in ("..", ".", "a/b", "a\\b", "C:\\dev\\x", "..\\claude-setup", "-x", "a b", "lc.plain"):
            self.assert_refused_before_a_window(*self.LEAD, "-Project", "'%s'" % name)

    def test_a_project_needs_its_leads_name_in_lowercase_letters_digits_and_hyphens(self):
        # #375 (spec #361): each lead's checks work in C:\dev\livecheck-scratch\<lead name>, so one never wipes another's.
        self.assert_refused_before_a_window("-Project", "lc-plain", env={"FAKE_SCRATCH": "1"})
        self.assert_refused_before_a_window(*self.LEAD, env={"FAKE_SCRATCH": "1"})
        for name in ("..", ".", "Claude-Setup-Lead-1", "lead_one", "lead.one", "a\\b", "a/b", "'lead one'", "''"):
            self.assert_refused_before_a_window("-Lead", name, "-Project", "lc-plain", env={"FAKE_SCRATCH": "1"})

    def test_a_project_demo_starts_in_that_subfolder_of_its_leads_folder(self):
        for args in (("-Project", "lc-plain"), ("-Project", "lc-plain", "-Worktree", "'%s'" % ROOT)):
            code, out, png, settings = self.capture(*self.LEAD, *args, window=False, env={"FAKE_SCRATCH": "1"})
            line = re.search(r"started: (.*)", out).group(1)
            self.assertIn(" -d C:\\dev\\livecheck-scratch\\%s\\lc-plain " % LEAD_NAME, line, args)

    def test_a_missing_project_subfolder_is_refused_before_a_window_starts(self):
        name = "lc-" + uuid.uuid4().hex  # no such subfolder, whether the real folder exists or not
        p, png = self.run_capture(*self.LEAD, "-Project", name, window=False)
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 1, out)
        self.assertIn("refused", out)
        self.assertIn("C:\\dev\\livecheck-scratch\\%s\\%s" % (LEAD_NAME, name), out)
        self.assertIn("empty_scratch.py", out)
        self.assertNotIn("started:", out)

    def test_a_second_prompt_needs_a_first_turn_and_runs_only_in_dont_ask(self):
        # #223: -Then is typed once the first turn ends, so a demo with no -Prompt or -Agent has nothing to wait for.
        # PR #225 review round 1 finding 5: a typed line that starts with ! is a shell command, which no mode gates.
        for args in (("-Then", "/context"), ("-Prompt", "hi", "-Then", "/context", "-Mode", "bypassPermissions"),
                     ("-Prompt", "hi", "-Then", "'!dir'"), ("-Agent", "designer", "-Then", "' !dir'"),
                     ("-Prompt", "'!dir'"), ("-Prompt", "' !dir'")):
            p, png = self.run_capture(*args, window=False)
            out = p.stdout + p.stderr
            self.assertNotEqual(p.returncode, 0, out)
            self.assertIn("refused", out, args)
            self.assertNotIn("started:", out, args)

    def test_a_prompt_with_a_control_character_is_refused_before_a_window_starts(self):
        # PR #225 review round 2 finding 1: -Then is typed key by key, so a line break submits what comes before it
        # and types the rest (here a ! line) into a fresh prompt, past the leading-! check.
        for args in (("-Prompt", "hi", "-Then", '"hi`r!dir"'), ("-Prompt", "hi", "-Then", '"hi`n!dir"'),
                     ("-Prompt", '"a`tb"'), ("-Prompt", '"a$([char]1)b"'), ("-Agent", "designer", "-Then", '"a$([char]0x1f)b"'),
                     ("-Prompt", '"a$([char]0x7f)b"'), ("-Prompt", "hi", "-Then", '"a$([char]0x9b)b"')):  # #226: DEL, C1
            p, png = self.run_capture(*args, window=False)
            out = p.stdout + p.stderr
            self.assertNotEqual(p.returncode, 0, out)
            self.assertIn("refused", out, args)
            self.assertNotIn("started:", out, args)

    def assert_refused_before_a_window(self, *args, **kwargs):
        p, png = self.run_capture(*args, window=False, **kwargs)
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 1, "%r\n%s" % (args, out))
        self.assertIn("refused", out, args)
        self.assertNotIn("started:", out, args)

    def test_a_prompt_that_starts_with_a_tui_prefix_or_an_option_dash_is_refused(self):
        # #226 items 1 and 2: claude.exe reads a -Prompt that starts with - as an option; & and #, beside !, are refused
        # unprobed. -Then is typed into the TUI, so the rule is the same for both.
        for args in (("-Prompt", "'- list skills'"), ("-Prompt", "'&web'"), ("-Prompt", "' #note'"),
                     ("-Prompt", "hi", "-Then", "'&web'"), ("-Prompt", "hi", "-Then", "'#note'"),
                     ("-Prompt", "hi", "-Then", "'-x'")):
            self.assert_refused_before_a_window(*args)

    def test_a_prompt_that_is_a_claude_subcommand_name_is_refused(self):
        # PR #230 review rounds 1 and 2: claude.exe runs a whole -Prompt that names a subcommand, listed (update) or
        # hidden (rc, Remote Control), as that subcommand, with no session (2.1.337). Each one-word -Prompt is asked:
        # `claude <word> --help` prints the top-level usage only for a prompt. Here a fake answers.
        env = {"PATH": self.fake_claude(
            'if "%1"=="rc" (echo.& echo Remote Control - Control local sessions& exit /b 0)\r\n'
            'if "%1"=="update" (echo Usage: claude update^|upgrade [options]& exit /b 0)\r\n'
            'if "%1"=="silent" exit /b 1\r\n'
            "echo " + self.TOP_USAGE + "\r\n")}
        for prompt in ("rc", "' update'", "silent"):  # silent: no answer, or a failed call, is refused too
            p, png = self.run_capture("-Prompt", prompt, window=False, env=env)
            out = p.stdout + p.stderr
            self.assertEqual(p.returncode, 1, "%s\n%s" % (prompt, out))
            self.assertIn("refused", out, prompt)
            self.assertNotIn("started:", out, prompt)
        for prompt in ("hello", "'update the docs'"):  # a prompt, or not the whole argument
            code, out, png, settings = self.capture("-Prompt", prompt, window=False, env=env)
            self.assertIn("started:", out, prompt)

    def test_a_second_prompt_that_ends_in_a_backslash_is_refused(self):
        # #226 item 5: typed last, a \ makes Enter a new line, so -Then is never sent.
        self.assert_refused_before_a_window("-Prompt", "hi", "-Then", "'C:\\x\\'")

    def test_a_second_prompt_after_both_an_agent_and_a_prompt_is_refused(self):
        # #226 item 8: whether the agent's initialPrompt and -Prompt run as two first turns is unprobed; if they do,
        # -Then is typed mid-turn.
        self.assert_refused_before_a_window("-Agent", "designer", "-Prompt", "hi", "-Then", "/context")

    def test_only_a_read_only_slash_command_is_sent_as_a_prompt(self):
        # PR #225 review round 2 finding 2: a built-in command runs in no turn, so no mode gates it, and /theme and
        # /config save to the user's own config. A skill's command is refused too: a skill is prompted in words.
        for args in (("-Prompt", "/theme"), ("-Prompt", "' /config'"), ("-Prompt", "/Context"),
                     ("-Prompt", "hi", "-Then", "/config"), ("-Agent", "designer", "-Then", "/designer-loop"),
                     ("-Prompt", "'/context x'"), ("-Prompt", "hi", "-Then", "/cost"), ("-Prompt", "/status"),
                     ("-Prompt", "/help")):
            # Live check on 8b14c3a: /cost opens a dialog that writes no output row, so its end never came.
            p, png = self.run_capture(*args, window=False)
            out = p.stdout + p.stderr
            self.assertNotEqual(p.returncode, 0, out)
            self.assertIn("refused", out, args)
            self.assertNotIn("started:", out, args)
        for args in (("-Prompt", "/context"), ("-Agent", "designer", "-Then", "/context"),
                     ("-Prompt", "'what does /theme do'")):
            code, out, png, settings = self.capture(*args, window=False)
            self.assertIn("started:", out, args)

    # Why 90 s (#429): under a loaded PC (a pooled suite, a demo) a fake engine's turn took over 30 s, while a hang
    # still fails. Why well inside run_capture's timeout: a capture that times out never reaches its stop, and the fake
    # demo it leaves holds the test's output pipes open.
    GIVE_UP = ("-TurnWait", "90")

    def fake_engine(self):
        """A fake demo for the stand-in Start-Process: claude.exe (cmd.exe) that runs what is typed into its console,
        a transcript, and the Stop hook's input naming it, its first turn ended. Returns the env and the folder."""
        folder = tempfile.mkdtemp(prefix="fake engine ")
        self.addCleanup(shutil.rmtree, folder, True)
        fake = os.path.join(folder, "claude.exe")
        shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe"), fake)
        transcript = write(folder, "transcript.jsonl", '{"type":"user"}\n')
        write(folder, "stop.json", json.dumps({"hook_event_name": "Stop", "transcript_path": transcript}))
        return {"FAKE_CLAUDE": fake, "FAKE_STOP_INPUT": os.path.join(folder, "stop.json"),
                "FAKE_TRANSCRIPT": transcript}, folder

    def context_row(self, env, folder, stream="stdout"):
        """A typed /context appends a command-output row to the fake's transcript, then ends the fake."""
        row = write(folder, "row.jsonl", '{"type":"system","subtype":"local_command",'
                    '"content":"<local-command-%s>Context usage</local-command-%s>"}\n' % (stream, stream))
        env["FAKE_CONTEXT"] = write(folder, "context.cmd", '@type "%s" >> "%s"\r\nexit\r\n' % (
            row, os.path.join(folder, "transcript.jsonl")))
        return row

    def test_a_second_prompt_is_typed_after_the_first_turn_and_captured_after_its_command_output(self):
        # #223 (SIM 0034): /context after a designer's initialPrompt. A built-in command runs no turn, so no Stop hook
        # fires; its output row in the transcript ends it. The typed line appends that row, then ends the fake.
        # PR #225 review round 1 finding 1: a command that fails writes its row as <local-command-stderr> (2.1.337).
        for stream in ("stdout", "stderr"):
            with self.subTest(stream=stream):
                env, folder = self.fake_engine()
                self.context_row(env, folder, stream)
                code, out, png, settings = self.capture("-Agent", "designer", "-Then", "/context", *self.GIVE_UP, env=env)
                self.assertEqual(code, 0, out)
                with open(os.path.join(folder, "transcript.jsonl")) as f:
                    self.assertIn("Context usage", f.read())  # typed and run
                self.assertRegex(out, r"(?s)first turn ended.*second turn ended.*saved ")  # the capture comes last
                self.assertTrue(os.path.isfile(png))
                self.assertFalse(os.path.exists(settings))
                self.assertEqual(glob.glob(settings[:-len(".json")] + ".*"), [])  # the turn marker goes with it

    def test_a_second_prompt_that_runs_a_turn_is_captured_after_its_stop_hook(self):
        # The typed line runs stop.cmd, the engine's Stop hook at the second turn's end, then ends the fake.
        env, folder = self.fake_engine()
        then = 'call "%s" & exit' % os.path.join(folder, "stop.cmd")
        code, out, png, settings = self.capture("-Prompt", "hello", "-Then", "'%s'" % then, *self.GIVE_UP, env=env)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(?s)first turn ended.*second turn ended: its Stop hook ran.*saved ")

    def test_a_first_prompt_that_runs_no_turn_ends_at_its_command_output(self):
        # PR #225 review round 2 finding 4: a -Prompt such as /context runs no turn, so no Stop hook marks its end.
        env, folder = self.fake_engine()
        env["FAKE_FIRST_ROW"] = ('{"type":"system","subtype":"local_command",'
                                 '"content":"<local-command-stdout>Context usage</local-command-stdout>"}\n')
        then = 'call "%s" & exit' % os.path.join(folder, "stop.cmd")
        code, out, png, settings = self.capture("-Prompt", "/context", "-Then", "'%s'" % then, *self.GIVE_UP, env=env)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(?s)first turn ended.*second turn ended: its Stop hook ran.*saved ")
        self.assertEqual(glob.glob(settings[:-len(".json")] + ".*"), [])  # no marker of the demo's stays

    def test_an_ordinary_first_turn_ends_only_at_its_stop_hook(self):
        # PR #225 review round 5 finding 1: a command-output row during an ordinary first turn had -Then typed mid-turn.
        env, folder = self.fake_engine()
        env["FAKE_FIRST_ROW"] = ('{"type":"system","subtype":"local_command",'
                                 '"content":"<local-command-stdout>early</local-command-stdout>"}\n')
        then = 'call "%s" & exit' % os.path.join(folder, "stop.cmd")
        code, out, png, settings = self.capture("-Prompt", "hello", "-Then", "'%s'" % then, "-TurnWait", "5", env=env)
        self.assertEqual(code, 1, out)
        self.assertIn("-Then was not typed", out)
        self.assertNotIn("second turn", out)

    def test_an_ordinary_second_turn_ends_only_at_its_stop_hook(self):
        # #226 item 10: the second wait took any command-output row as its end, a plain -Then's too.
        env, folder = self.fake_engine()
        row = self.context_row(env, folder)
        then = 'type "%s" >> "%s" & exit' % (row, os.path.join(folder, "transcript.jsonl"))
        code, out, png, settings = self.capture("-Prompt", "hello", "-Then", "'%s'" % then, "-TurnWait", "5", env=env)
        self.assertEqual(code, 1, out)
        self.assertIn("the second turn did not end", out)

    def test_an_empty_transcript_path_at_the_first_turns_end_falls_back_to_the_sessions_start(self):
        # #226 item 7: the second wait read the transcript the Stop hook named, '' here, so /context's row never counted.
        env, folder = self.fake_engine()
        self.context_row(env, folder)
        env["FAKE_START_INPUT"] = env["FAKE_STOP_INPUT"]
        env["FAKE_STOP_INPUT"] = write(folder, "stop-empty.json", json.dumps({"hook_event_name": "Stop",
                                                                             "transcript_path": ""}))
        code, out, png, settings = self.capture("-Prompt", "hello", "-Then", "/context", *self.GIVE_UP, env=env)
        self.assertEqual(code, 0, out)
        self.assertIn("second turn ended: its command output", out)

    def test_a_kept_second_prompt_demo_keeps_its_turn_marker(self):
        # PR #225 review round 1 finding 2: the kept demo's Stop hook still writes it; the stop script removes it.
        env, folder = self.fake_engine()
        then = 'call "%s" & exit' % os.path.join(folder, "stop.cmd")
        code, out, png, settings = self.capture("-Prompt", "hello", "-Then", "'%s'" % then, "-Keep", *self.GIVE_UP,
                                                env=env)
        marker = settings[:-len(".json")] + ".turns"
        self.addCleanup(lambda: os.path.exists(marker) and os.remove(marker))
        self.assertEqual(code, 0, out)
        self.assertIn("kept: stop it with", out)
        self.assertTrue(os.path.exists(marker))

    def test_a_first_turn_that_never_ends_leaves_the_second_prompt_untyped_and_exits_1(self):
        code, out, png, settings = self.capture("-Prompt", "hello", "-Then", "x", "-TurnWait", "1")
        self.assertEqual(code, 1, out)
        self.assertIn("-Then was not typed", out)
        self.assertNotIn("second turn", out)
        self.assertIn("saved " + png, out)  # the picture still shows where the demo stood
        self.assertFalse(os.path.exists(settings))

    def test_no_window_exits_1_and_still_cleans_up(self):
        code, out, png, settings = self.capture(window=False)
        self.assertEqual(code, 1, out)
        self.assertIn("window not found", out)
        self.assertFalse(os.path.exists(png))
        self.assertFalse(os.path.exists(settings))

    def test_a_kept_demo_gets_a_stop_command_by_absolute_path(self):
        # Review r4 finding 6: the printed command works from any folder. #286 took the demo guard's check off it.
        code, out, png, settings = self.capture("-Keep")
        self.assertEqual(code, 0, out)
        line = re.search(r"kept: stop it with (.+)", out)
        self.assertIsNotNone(line, out)
        command = line.group(1).strip()
        self.assertIn(os.path.normcase(STOP_DEMO), os.path.normcase(command))
        self.assertTrue(os.path.exists(settings))  # kept: the demo still needs it

    def kept_settings(self, *args, **kwargs):
        """The demo's settings file, kept, and the line wt was started with."""
        code, out, png, settings = self.capture(*args, "-Keep", window=False, **kwargs)
        with open(settings, encoding="utf-8") as f:
            return json.load(f), self.started(out), out

    def test_a_worktree_demo_starts_there_with_its_settings_as_a_plain_ones(self):
        # Spec #480: a -Worktree places the demo and picks a launcher's plugins; it loads no plugin of its own, so its
        # settings file holds what a plain demo's does, no status line and no env.
        cfg, line, out = self.kept_settings("-Worktree", "'%s'" % ROOT)
        self.assertNotIn("statusLine", cfg, out)
        self.assertNotIn("env", cfg, out)

    def test_a_background_opens_the_window_in_a_matching_scheme(self):
        # #320 (spec #317): wt --colorScheme for the window (2.1.346, observed). The schemes' backgrounds are Windows
        # Terminal's bundled ones (its defaults.json, 1.25): Campbell #0C0C0C, One Half Light #FAFAFA (none is #f6f5f3;
        # One Half Light is the nearest), Solarized Light #FDF6E3. Spec #480: it sets no env in the demo's settings.
        for given, scheme in (("'#0C0C0C'", "Campbell"), ("f6f5f3", '"One Half Light"'), ("'#fdf6e3'", '"Solarized Light"')):
            cfg, line, out = self.kept_settings("-Background", given)
            self.assertNotIn("env", cfg, out)
            self.assertRegex(line, r" --colorScheme %s claude\.exe " % re.escape(scheme))  # a new-tab option, before it
        cfg, line, out = self.kept_settings()
        self.assertNotIn("--colorScheme", line)  # without it, the profile's own scheme

    def test_a_theme_goes_in_the_demos_own_settings_file(self):
        # #357 (spec #353): a --settings file's theme wins over the user's for that session alone (2.1.348, wiki note of
        # 2026-12-16, per-session theme, section 1), so a demo draws a custom theme without touching the user's.
        for given in ("custom:paper-light", "light"):
            cfg, line, out = self.kept_settings("-Theme", given)
            self.assertEqual(cfg["theme"], given, out)
        cfg, line, out = self.kept_settings()
        self.assertNotIn("theme", cfg, out)  # without it, the user's own theme

    def test_the_theme_files_a_plugin_writes_in_the_demo_are_put_back_as_they_were(self):
        # PR #360 review, and the owner's decision of 2026-12-21 (#488): a plugin the demo loads (the owner's own
        # among them) may write theme files in the user's config folder, and every user session on such a theme redraws
        # in it; the capture puts each file back as it was before the demo, whatever the plugin, however it ends.
        # PR #493 review: a file that was not there before stays, named, as the owner may have made it in his own
        # session meanwhile.
        for where in ("CLAUDE_CONFIG_DIR", "USERPROFILE"):
            top = tempfile.mkdtemp(prefix="capture themes ")
            self.addCleanup(shutil.rmtree, top, True)
            config = top if where == "CLAUDE_CONFIG_DIR" else os.path.join(top, ".claude")
            themes = os.path.join(config, "themes")
            os.makedirs(themes)
            light = b'\xef\xbb\xbf{"name": "paper light"}\r\n'  # the user's, bytes and all
            with open(os.path.join(themes, "paper-light.json"), "wb") as f:
                f.write(light)
            write(themes, "other.json", "{}")
            env = {"FAKE_THEME_DIR": themes, "CLAUDE_CONFIG_DIR": config} if where == "CLAUDE_CONFIG_DIR" else \
                {"FAKE_THEME_DIR": themes, "CLAUDE_CONFIG_DIR": "", "USERPROFILE": top}
            for window in (True, False):  # saved or not, the capture puts them back
                code, out, png, settings = self.capture("-Theme", "custom:paper-light", window=window, env=env)
                with open(os.path.join(themes, "paper-light.json"), "rb") as f:
                    self.assertEqual(f.read(), light, "%s %s\n%s" % (where, window, out))
                self.assertEqual(sorted(os.listdir(themes)), ["other.json", "paper-dark.json", "paper-light.json"], out)
                self.assertIn("put back paper-light.json", out)
                self.assertRegex(out, r"left paper-dark\.json in .*: it was not there before the demo")
                self.assertNotIn("other.json", out)  # unchanged: nothing said
                os.remove(os.path.join(themes, "paper-dark.json"))  # so the next capture finds it new again
        code, out, png, settings = self.capture()  # nothing written: nothing said
        self.assertNotIn("put back", out)
        self.assertNotIn("left ", out)

    def test_the_tool_shells_no_color_never_reaches_the_demo(self):
        # The tool shell's session env leaves the demo colourless, so the capture strips it, and sets none of its own.
        cfg, line, out = self.kept_settings(env={"NO_COLOR": "1"})
        self.assertNotIn("env", cfg, out)
        self.assertIn("demo NO_COLOR=[]", out)

    def test_a_demo_never_registers_with_remote_control(self):
        # #448 (wiki SIM 0066): under the owner's remoteControlAtStartup true every demo registered as a Remote Control
        # peer; a --settings false outranks user settings (2.1.353, probed 2026-12-20), and a launcher's true too.
        home = self.plugin_home()
        write(os.path.join(home, ".claude"), "designer-settings.json", json.dumps({"remoteControlAtStartup": True}))
        cases = {"plain": ((), {}), "worktree": (("-Worktree", "'%s'" % ROOT), {}),
                 "designer launcher": (("-Launcher", "designer"), {"env": {"USERPROFILE": home}})}
        for name, (args, kwargs) in cases.items():
            with self.subTest(name):
                cfg, _, out = self.kept_settings(*args, **kwargs)
                self.assertIs(cfg.get("remoteControlAtStartup"), False, out)

    def test_a_demos_theme_wins_over_a_launchers(self):
        home = self.plugin_home()
        write(os.path.join(home, ".claude"), "designer-settings.json", json.dumps({"theme": "dark"}))
        env = {"USERPROFILE": home}
        cfg, line, out = self.kept_settings("-Launcher", "designer", "-Theme", "custom:paper-light", env=env)
        self.assertEqual(cfg["theme"], "custom:paper-light", out)
        cfg, line, out = self.kept_settings("-Launcher", "designer", env=env)
        self.assertEqual(cfg["theme"], "dark", out)  # without it, the launcher's, as its command starts it

    # Windows Terminal's settings.json as it keeps it: JSON with comments and trailing commas (1.25, this PC's file).
    TERMINAL_SETTINGS = """{
    // a comment Terminal keeps
    "defaultProfile": "{61c54bbd-c2c6-5271-96e7-009a87ff44bf}",
    "profiles": {
        "defaults": { "font": { "face": "JetBrainsMono Nerd Font" } },
        "list": [
            { "guid": "{61c54bbd-c2c6-5271-96e7-009a87ff44bf}", "name": "Windows PowerShell", },
            /* the check's own */
            { "guid": "{0d5ae3b4-4f0c-4b6e-9a51-3c8f2b7e1a90}", "name": "LiveCheck Plain", "font": { "face": "Consolas" } },
        ],
    },
    "schemes": [
        // a scheme of the user's own
        { "name": "Mine", "background": "#101010", },
    ],
}
"""
    STABLE = "Microsoft.WindowsTerminal_8wekyb3d8bbwe"
    PREVIEW = "Microsoft.WindowsTerminalPreview_8wekyb3d8bbwe"
    UNPACKAGED = None  # an unpackaged build's own wt.exe
    TEMPORARY = r"livecheck-[0-9a-f]{32}"  # a -Background capture's profile name

    @staticmethod
    def settings_path(local, install):
        """Where the Terminal install keeps settings.json under %LOCALAPPDATA% local."""
        if install is None:
            return os.path.join(local, "Microsoft", "Windows Terminal", "settings.json")
        return os.path.join(local, "Packages", install, "LocalState", "settings.json")

    def terminal(self, wt=STABLE, files=None, portable=False, installed="", shim=False):
        """A stand-in %LOCALAPPDATA%, its Terminal settings files {install: text} (by default Stable's and Preview's,
        each TERMINAL_SETTINGS), and a PATH whose wt starts install wt: an app alias of that package, an unpackaged
        build's wt.exe beside its WindowsTerminal.exe (UNPACKAGED, with a .portable file there when portable), or none
        (''). installed, a package's full name, makes it that package's own wt.exe in WindowsApps\\<name>; shim, a
        wt.exe alone in its folder. Returns the env."""
        local = tempfile.mkdtemp(prefix="capture local ")
        self.addCleanup(shutil.rmtree, local, True)
        for install, text in (files if files is not None else {self.STABLE: self.TERMINAL_SETTINGS,
                                                                self.PREVIEW: self.TERMINAL_SETTINGS}).items():
            path = self.settings_path(local, install)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        bin_dir = os.path.join(local, "WindowsApps", installed) if installed else os.path.join(local, "bin")
        os.makedirs(bin_dir)
        if installed or shim:
            write(bin_dir, "wt.exe", "")
        elif wt is None:
            write(bin_dir, "wt.exe", "")
            write(bin_dir, "WindowsTerminal.exe", "")
            if portable:
                write(bin_dir, ".portable", "")
        elif wt:
            app_alias(os.path.join(bin_dir, "wt.exe"), wt)
        # Why every folder holding a wt.exe goes: this PC's own alias must never answer for the stand-in.
        path = [p for p in os.environ["PATH"].split(os.pathsep) if p and not os.path.isfile(os.path.join(p, "wt.exe"))]
        claude = self.fake_claude("echo %s\r\n" % self.TOP_USAGE).split(os.pathsep)[0]
        return {"LOCALAPPDATA": local, "PATH": os.pathsep.join([bin_dir, claude, *path])}

    def assert_refused_naming(self, name, *args, env):
        """Refused before the demo's settings file, so before any window, with name in the message."""
        p, png = self.run_capture(*args, window=False, env=env)
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 1, out)
        self.assertIn("refused", out)
        self.assertIn(name, out)
        self.assertNotRegex(out, r"livecheck-[0-9a-f]{32}\.json")
        self.assertNotIn("started:", out)
        return out

    def test_a_background_capture_edits_the_settings_of_the_terminal_wt_starts_or_is_refused(self):
        # PR #352 review 1: wt starts only the Terminal its alias names, so its temporary profile goes in that one's
        # file: Preview's for Preview's alias, a package's own wt.exe's (PR #352 round 2 review 4), the unpackaged
        # build's in the older layout, with profiles as the list itself.
        older = '{ "profiles": [ { "guid": "{1b4e28ba-2fa1-11d2-883f-0016d3cca427}", "name": "Plain" } ] }'
        preview = "Microsoft.WindowsTerminalPreview_1.26.3133.0_x64__8wekyb3d8bbwe"
        for wt, files, installed in ((self.PREVIEW, None, ""), (self.STABLE, None, preview),
                                     (self.UNPACKAGED, {self.UNPACKAGED: older}, "")):
            with self.subTest(wt=wt, installed=installed):
                env = dict(self.terminal(wt, files, installed=installed), FAKE_WT_TAB="asked")
                code, out, png, settings = self.capture("-Background", "f6f5f3", env=env)
                self.assertEqual(code, 0, out)
                read = self.settings_path(env["LOCALAPPDATA"], self.PREVIEW if installed else wt)
                self.assertRegex(out, r"temporary profile %s, scheme One Half Light, in %s" % (
                    self.TEMPORARY, re.escape(read)))
        # Where the file cannot be told or read, the capture cannot add its profile: refused before a window starts.
        # A wt.exe with no WindowsTerminal.exe beside it (a shim) is no unpackaged build.
        for env in (self.terminal(files={self.STABLE: "{"}), self.terminal(files={}), self.terminal(""),
                    self.terminal(self.UNPACKAGED, {self.UNPACKAGED: older}, portable=True),
                    self.terminal(self.UNPACKAGED, {self.UNPACKAGED: older}, shim=True)):
            self.assert_refused_naming("-Background 'f6f5f3' needs the settings of the Terminal wt starts",
                                       "-Background", "f6f5f3", env=env)

    def background_check(self, *args, **kwargs):
        """A -Background capture on a bundled scheme, in its temporary profile, as edit_check."""
        return self.edit_check("-Background", "f6f5f3", *args, **kwargs)

    @staticmethod
    def tab_for(args):
        """The profile a stand-in tab of a capture with args reports (FAKE_WT_TAB): the one it was asked to open in, which
        a capture in a temporary profile checks; a capture that checks none has no hook to report it."""
        return "asked"

    def edit_check(self, *args, wt=STABLE, files=None, edit=("", ""), tab=None, window=True, raw=None, env=None):
        """A capture that edits Terminal's settings file: its exit code, out, the started line, and that file before, as
        the tab found it and after, each as bytes; edit is (from, to), someone's edit while it runs, tab the profile the
        tab reports (FAKE_WT_TAB, by default tab_for's), raw the file's bytes, env more of the capture's environment.
        The stand-in %LOCALAPPDATA% is self.local."""
        tab = self.tab_for(args) if tab is None else tab
        env = dict(self.terminal(wt, files), **(env or {}))
        self.local = env["LOCALAPPDATA"]
        path = self.settings_path(self.local, wt)
        if raw is not None:
            with open(path, "wb") as f:
                f.write(raw)
        with open(path, "rb") as f:
            before = f.read()
        env.update(FAKE_WT_SETTINGS=path, FAKE_WT_FROM=edit[0], FAKE_WT_TO=edit[1], FAKE_WT_TAB=tab)
        code, out, png, settings = self.capture(*args, window=window, env=env)
        with open(path + ".seen", "rb") as f:
            seen = f.read()
        with open(path, "rb") as f:
            after = f.read()
        return code, out, self.started(out), before, seen, after

    @staticmethod
    def jsonc(raw):
        """Terminal's settings bytes as objects: without their comments, trailing commas and BOM."""
        text = re.sub(r"//[^\n]*|/\*.*?\*/", "", raw.decode("utf-8-sig"), flags=re.DOTALL)
        return json.loads(re.sub(r",(\s*[}\]])", r"\1", text))

    def test_a_bundled_schemes_capture_off_its_background_warns_and_passes(self):
        # PR #439 review: a profile's opacity, acrylic, own background or image draws over a bundled scheme by design, so
        # a picture off its background is a warning line, exit as before. Its tab is in a temporary profile (PR #465).
        env = dict(self.terminal(), FAKE_WT_TAB="asked")
        code, out, png, settings = self.capture("-Background", "f6f5f3", env=dict(env, FAKE_WINDOW_BACK="FAFAFA"))
        self.assertEqual(code, 0, out)  # a bundled scheme's background, One Half Light's
        self.assertNotIn("warning", out)
        code, out, png, settings = self.capture("-Background", "f6f5f3", env=dict(env, FAKE_WINDOW_BACK="F6F5F3"))
        self.assertEqual(code, 0, out)
        self.assertNotIn("capture failed", out)
        self.assertRegex(out, r"warning: .*#F6F5F3.*#FAFAFA")
        # Each tab takes profiles.defaults, so a setting there that draws over the scheme is named.
        text = self.TERMINAL_SETTINGS.replace('"defaults": { "font"', '"defaults": { "useAcrylic": true, "font"')
        env = dict(self.terminal(files={self.STABLE: text}), FAKE_WT_TAB="asked", FAKE_WINDOW_BACK="F6F5F3")
        code, out, png, settings = self.capture("-Background", "f6f5f3", env=env)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"warning: .*#F6F5F3.*#FAFAFA.*profiles\.defaults useAcrylic True")
        code, out, png, settings = self.capture()  # no -Background: no background to hold it to
        self.assertEqual(code, 0, out)
        self.assertNotIn("warning", out)

    def test_a_kept_background_capture_reads_no_terminal_settings(self):
        # PR #465 review: a kept demo would outlive a temporary profile, so its tab keeps wt's flags alone and the
        # capture edits nothing.
        cfg, line, out = self.kept_settings("-Background", "fdf6e3", env={"LOCALAPPDATA": "C:\\none"})
        self.assertIn(' --colorScheme "Solarized Light" claude.exe ', line)
        self.assertNotIn("--profile", line)

    def paused_capture(self, env, args=("-Background", "f6f5f3"), wait=True):
        """A capture with args whose demo runs until the returned release file exists: its process, that file and a
        said() reading back what it printed, once the demo runs (with wait), else at once."""
        folder = tempfile.mkdtemp(prefix="capture paused ")
        self.addCleanup(shutil.rmtree, folder, True)
        release = os.path.join(folder, "release")
        self.addCleanup(lambda: open(release, "w").close())
        p, text, png = self.start_capture(args, True, dict(env, FAKE_DEMO_WAIT=release))
        # A capture killed here leaves its demo's settings file and its entries' note: the test takes both out.
        def tidy():
            token = re.search(r"livecheck-([0-9a-f]{32})", text())
            for ext in (".json", ".owner"):
                if token:
                    name = os.path.join(CAPTURE_TEMP, "livecheck-%s%s" % (token.group(1), ext))
                    if os.path.exists(name):
                        os.remove(name)
        self.addCleanup(tidy)
        if wait:
            self.wait_up(p, release, text)
        return p, release, text

    def wait_up(self, p, release, said):
        """Waits for a paused capture's demo to run (its release file's .up), failing with what it said if it ends."""
        self.wait_for(lambda: os.path.exists(release + ".up") or p.poll() is not None, 120, said)
        self.assertIsNone(p.poll(), said())

    def test_an_entry_whose_capture_is_gone_is_refused_as_a_leftover(self):
        # #431 (the owner, 2026-12-19, case 2): a capture's note (its pid and start) tells a running capture's profile
        # from that of one that is gone (killed, so it took nothing out), which is a leftover for the lead.
        env = self.terminal()
        first, release, said = self.paused_capture(env)
        first.kill()
        first.wait(30)
        token = re.search(r"livecheck-([0-9a-f]{32})", said()).group(1)
        out = self.assert_refused_naming("stopped before taking it out", "-Background", "0c0c0c", env=env)
        self.assertIn("livecheck-%s, whose capture is gone" % token, out)

    def test_two_captures_started_together_each_capture_their_own_window_and_put_back_the_file(self):
        # #440 (spec #409's live check discarded a batch of demos started together): two -Background captures at once
        # each add a profile of their own, holding the lock for each edit alone, and each tab keeps its title and
        # scheme through the other's add (FAKE_WT_RELOAD). So a running capture's profile is no refusal.
        for first, second in ((("-Background", "f6f5f3"), ("-Background", "0c0c0c")),):
            with self.subTest(first=first, second=second):
                env = self.terminal()
                path = self.settings_path(env["LOCALAPPDATA"], self.STABLE)
                with open(path, "rb") as f:
                    before = f.read()
                env.update(FAKE_WT_SETTINGS=path, FAKE_WT_RELOAD="1", FAKE_WT_TAB="asked",
                           LEAD_MACHINE_LOCK=os.path.join(env["LOCALAPPDATA"], "machine.lock"))  # one lock for both
                runs = [self.paused_capture(env, args, wait=False) for args in (first, second)]
                for p, release, said in runs:
                    self.wait_up(p, release, said)  # both demos run at once
                with open(path, encoding="utf-8") as f:
                    during = f.read()
                tokens = {re.search(r"livecheck-([0-9a-f]{32})", said()).group(1) for p, release, said in runs}
                self.assertEqual(len(tokens), 2)
                for token in tokens:
                    self.assertIn('"name":"livecheck-%s"' % token, during)  # each its own entry, side by side
                for p, release, said in runs:
                    open(release, "w").close()
                for p, release, said in runs:
                    p.wait(180)
                    self.assertEqual(p.returncode, 0, said())
                    self.assertIn("saved ", said())
                    self.assertIn("closed its window, LIVECHK", said())
                with open(path, "rb") as f:
                    self.assertEqual(f.read(), before)  # byte for byte: both captures' entries out

    def test_a_capture_holds_the_lock_only_while_it_edits_terminals_settings(self):
        # #431 (C16): a capture takes the machine-wide lock for its add and its removal alone, so a merge or an install
        # waits for an edit, never a whole capture (#375 held it throughout), so captures started together run together.
        probe = {"FAKE_LOCK_PROBE": "1", "FAKE_MACHINE_LOCK": MACHINE_LOCK}
        code, out, line, before, seen, after = self.background_check(env=probe)
        self.assertEqual(code, 0, out)
        self.assertIn("lock during the demo: free", out)
        self.assertRegex(seen.decode(), r'"name":\s*"%s"' % self.TEMPORARY)
        self.assertEqual(after, before, out)

    def test_a_background_opens_the_demo_in_a_temporary_profile_of_that_scheme(self):
        # PR #352 review 1, 2; #440: capture.ps1 owns the temporary profile, in the file of the Terminal wt starts,
        # holding the picked scheme, the title the capture finds the window by and that title's suppression.
        code, out, line, before, seen, after = self.background_check(wt=self.PREVIEW)
        self.assertEqual(code, 0, out)
        added = [p for p in self.jsonc(seen)["profiles"]["list"] if re.fullmatch(self.TEMPORARY, p["name"])]
        self.assertEqual(len(added), 1, seen)
        title = re.search(r"--title (LIVECHK[0-9a-f]{8}) ", line).group(1)
        self.assertEqual({k: v for k, v in added[0].items() if k not in ("guid", "name")},
                         {"colorScheme": "One Half Light", "tabTitle": title, "suppressApplicationTitle": True})
        self.assertIn(" --profile %s --colorScheme \"One Half Light\" claude.exe " % added[0]["guid"], line)
        self.assertIn(added[0]["name"][len("livecheck-"):], out)  # the capture's own token
        with open(self.settings_path(self.local, self.STABLE), encoding="utf-8") as f:
            self.assertEqual(f.read(), self.TERMINAL_SETTINGS)  # another install's file stays untouched

    def test_a_background_capture_takes_out_only_its_own_profile(self):
        # PR #352 review 3, 4: the entry goes by its guid when the capture ends, however it ends, and nothing else
        # does: never a backup copied back, so the user's edits meanwhile stay, and no agent step is left to forget.
        crlf = self.TERMINAL_SETTINGS.replace("\n", "\r\n").encode()
        empty = b'{\n    "profiles": { "list": [] }\n}\n'
        bom = b"\xef\xbb\xbf" + self.TERMINAL_SETTINGS.encode()
        for raw in (self.TERMINAL_SETTINGS.encode(), crlf, empty, bom):
            for window in (True, False):  # saved, or the window never found (exit 1)
                code, out, line, before, seen, after = self.background_check(raw=raw, window=window)
                self.assertRegex(seen.decode("utf-8-sig"), self.TEMPORARY)
                self.assertEqual(after, before, out)  # byte for byte: comments, line ends and BOM included
                self.assertEqual(code, 0 if window else 1, out)
        code, out, line, before, seen, after = self.background_check(edit=('"Windows PowerShell"', '"My PowerShell"'))
        self.assertEqual(after, before.replace(b'"Windows PowerShell"', b'"My PowerShell"'), out)
        self.assertEqual(code, 0, out)

    def test_a_terminal_reload_while_the_tab_runs_keeps_its_title_and_scheme(self):
        # #440, the cause of "window not found" (spec #409's live check, 2026-12-20): each write to Terminal's settings
        # reloads them, and the reload rebuilds every open tab from its profile alone (the stand-in's FAKE_WT_RELOAD
        # says where in Terminal's source; the wiki's shared/notes/windows/2026-12-20-wt-reload-open-tab.md), dropping the --suppressApplicationTitle and --colorScheme wt started it
        # with. claude.exe's own title then replaced the one the capture and stop-demo.ps1 find the window by, and a
        # tab drew on Campbell (both seen live, a second capture's add the reload). A tab in a temporary profile of the
        # capture's own, holding its scheme, its title and the title's suppression, keeps them (PR #465 review).
        for args in (("-Background", "f6f5f3"), ("-Background", "0C0C0C")):
            with self.subTest(args=args):
                code, out, line, before, seen, after = self.edit_check(*args, env={"FAKE_WT_RELOAD": "1"})
                self.assertEqual(code, 0, out)
                self.assertNotIn("window not found", out)
                self.assertNotRegex(out, "capture failed|warning")
                self.assertIn("closed its window, LIVECHK", out)
                self.assertEqual(after, before, out)
                # Its title too (PR #465 review): a tab Terminal builds afresh from the profile takes its tabTitle.
                title = re.search(r"--title (LIVECHK[0-9a-f]{8}) ", line).group(1)
                doc = self.jsonc(seen)
                ours = [p for p in doc["profiles"]["list"] if re.fullmatch(self.TEMPORARY, p.get("name", ""))]
                self.assertEqual([p.get("tabTitle") for p in ours], [title], seen)

    def test_a_background_capture_whose_profile_cannot_be_found_at_its_end_fails(self):
        # PR #352 round 2 review 3: the capture wrote the entry, so a removal that cannot find its guid is no success:
        # what is left in the user's file is for the lead.
        code, out, line, before, seen, after = self.background_check(edit=('"guid"', '"id"'))
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"temporary profile livecheck-[0-9a-f]{32} \(\{[0-9a-f-]{36}\}\) is not in .* any more: "
                              r"someone took it out or changed its guid")
        self.assertNotIn("took temporary profile", out)

    def test_a_background_capture_adds_nothing_to_a_file_without_a_profiles_list(self):
        # PR #352 round 2 review 3: the list is found in the text the entry goes into; none, and nothing is written.
        text = '{\n    "profiles": { "defaults": {} }\n}\n'
        env = self.terminal(files={self.STABLE: text})
        self.assert_refused_naming("no profiles list", "-Background", "f6f5f3", env=env)
        with open(self.settings_path(env["LOCALAPPDATA"], self.STABLE), encoding="utf-8", newline="") as f:
            self.assertEqual(f.read(), text)

    POWERSHELL = "{61c54bbd-c2c6-5271-96e7-009a87ff44bf}"  # TERMINAL_SETTINGS' Windows PowerShell, the default profile

    def test_a_tab_that_misses_its_profile_fails_the_capture_after_one_more_try(self):
        # PR #352 round 2 review 1: the tab reports WT_PROFILE_ID (profile_id.py, a SessionStart hook), so a tab that
        # missed its profile is the capture failing, never a picture read as what the demo draws.
        code, out, line, before, seen, after = self.background_check()
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"in Terminal profile \{[0-9a-f-]{36}\}, as asked")
        self.assertEqual(out.count("started:"), 1)
        # Missed once: one more tab, which takes it.
        code, out, line, before, seen, after = self.background_check(tab="%s,asked" % self.POWERSHELL)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("started:"), 2, out)
        self.assertIn("saved ", out)
        # Missed twice, or no report at all: no picture, exit 1, said plainly, and its profile still goes.
        for tab in (self.POWERSHELL, ""):
            code, out, line, before, seen, after = self.background_check(tab=tab)
            self.assertEqual(code, 1, out)
            self.assertIn("capture failed", out)
            self.assertIn("not the demo", out)
            self.assertNotIn("saved ", out)
            self.assertEqual(after, before)

    def test_a_background_capture_refuses_a_file_that_holds_another_captures_profile(self):
        # PR #352 review 5: a stopped capture's leftover; named, so the lead removes it.
        left = "livecheck-" + "ab" * 16
        text = self.TERMINAL_SETTINGS.replace('"name": "LiveCheck Plain"', '"name": "%s"' % left)
        env = self.terminal(files={self.STABLE: text})
        self.assert_refused_naming(left, "-Background", "f6f5f3", env=env)
        with open(self.settings_path(env["LOCALAPPDATA"], self.STABLE), encoding="utf-8") as f:
            self.assertEqual(f.read(), text)

    @staticmethod
    def wait_for(done, seconds, what):
        deadline = time.monotonic() + seconds
        while not done():
            if time.monotonic() > deadline:
                raise AssertionError("not within %d s: %s" % (seconds, what()))
            time.sleep(0.2)

    @staticmethod
    def unbuffered(name, size=-1):
        """The text of file name, or of its first size bytes, read unbuffered: a buffer would read on into the lock
        file's locked byte."""
        with open(name, "rb", buffering=0) as f:
            return (f.readall() if size < 0 else f.read(size)).decode("utf-8", "replace")

    def start_capture(self, args, window, env, shell="powershell.exe"):
        """A capture with args, started and left running: its process, a said() that reads back what it printed so far
        (its out, then its err), and its PNG path."""
        command, env, png = self.capture_command(args, window, env, shell)
        folder = os.path.dirname(png)
        with open(os.path.join(folder, "out.txt"), "wb") as out, open(os.path.join(folder, "err.txt"), "wb") as err:
            capture = subprocess.Popen(command, env=env, stdout=out, stderr=err, creationflags=OWN_CONSOLE)
        self.addCleanup(lambda: capture.poll() is None and capture.kill())

        def said():
            return self.unbuffered(os.path.join(folder, "out.txt")) + self.unbuffered(os.path.join(folder, "err.txt"))
        return capture, said, png

    def test_a_background_captures_terminal_edit_waits_for_the_machine_lock(self):
        # #375 (spec #361): an install or another capture edits Terminal's settings too, so a -Background capture adds
        # and takes out its profile under the machine-wide lock, and while another command holds it, waits its turn.
        for shell in ("powershell.exe", "pwsh"):
            with self.subTest(shell=shell):
                self.edit_waits_for_the_lock(shell)

    def edit_waits_for_the_lock(self, shell, args=("-Background", "f6f5f3")):
        """A capture with args that edits Terminal's settings waits while another command holds the lock, adds its
        entry once the lock is its own, and frees the lock as it ends."""
        env = self.terminal()
        path = self.settings_path(env["LOCALAPPDATA"], self.STABLE)
        with open(path, "rb") as f:
            before = f.read()
        lock = os.path.join(env["LOCALAPPDATA"], "machine.lock")
        env.update(LEAD_MACHINE_LOCK=lock, FAKE_WT_SETTINGS=path, FAKE_WT_TAB=self.tab_for(args))
        holder = subprocess.Popen([sys.executable, "-I", "-S", MACHINE_LOCK, sys.executable, "-I", "-S", "-c",
                                   "import sys; sys.stdin.read()"], stdin=subprocess.PIPE, env=dict(os.environ, **env),
                                  creationflags=OWN_CONSOLE)
        self.addCleanup(holder.wait, 30)
        self.addCleanup(holder.stdin.close)
        text = self.unbuffered
        # The holder's text sits before the locked byte (machine_lock.HOLDER_BYTES), so only it is read.
        self.wait_for(lambda: os.path.exists(lock) and "pid " in text(lock, 1024), 30, lambda: "the holder took no lock")
        window = shell == "powershell.exe"  # the stand-in window's form loads only there; without it, exit 1
        capture, said, png = self.start_capture(args, window, env, shell)
        self.wait_for(lambda: "machine_lock: waiting" in said() or capture.poll() is not None, 120, said)
        self.assertIsNone(capture.poll(), said())  # still waiting
        self.assertNotIn("started:", said())
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)  # no profile added while another command holds the lock
        holder.stdin.close()
        holder.wait(30)
        capture.wait(180)
        self.assertEqual(capture.returncode, 0 if window else 1, said())
        self.assertRegex(text(path + ".seen"), self.TEMPORARY)  # added once the lock was its own
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before, said())
        free = subprocess.run([sys.executable, "-I", "-S", MACHINE_LOCK, sys.executable, "-c", "pass"],
                              env=dict(os.environ, **env), capture_output=True, text=True, timeout=30, creationflags=OWN_CONSOLE)
        self.assertEqual((free.returncode, free.stderr), (0, ""))  # and freed as the capture ended

    def wait_ended(self, note, how):
        """Waits up to 30 s for each process note names to end, then fails naming the one that runs on; how says how
        it would end."""
        for proc in noted(note):
            self.wait_for(lambda p=proc: not running(p), 30, lambda p=proc: "pid %d runs on: %s" % (p.pid, how))

    def hold_lock_until_released(self, env):
        """Sets env so the capture's stand-in demo starts another command that takes the machine-wide lock and holds it
        until the returned release file exists, and registers the cleanups that end it: however the test ends, the file
        is written, and kept until that command has ended (#441: a holder polls, so a file taken out at once was never
        seen). The holder also ends once this test's process has gone, as a dying worker runs no cleanup."""
        release = os.path.join(tempfile.mkdtemp(prefix="capture release "), "release")
        self.addCleanup(shutil.rmtree, os.path.dirname(release), True)
        self.addCleanup(self.wait_ended, release + ".pid", "make %s to end it" % release)
        self.addCleanup(lambda: open(release, "w").close())
        env.update(FAKE_LOCK_HOLD=release, FAKE_MACHINE_LOCK=MACHINE_LOCK, FAKE_LOCK_OWNER=str(os.getpid()))
        return release

    def test_a_lock_holder_ends_by_its_release_with_its_test_a_failing_one_too(self):
        # #441: a test that failed before its body's release left its holder waiting for good on a release file its
        # cleanup had already taken out with the folder, and that holder kept its worktree busy. Here the test fails
        # while its holder holds the lock, and the holder has ended by its release before its folder goes.
        seen, at_removal, rmtree = [], [], shutil.rmtree

        class Failing(CaptureScriptTest):
            def runTest(inner):
                env = dict(inner.terminal(), FAKE_WT_TAB="asked")  # its tab in its temporary profile, one launch
                release = inner.hold_lock_until_released(env)
                env.update(LIVECHECK_LOCK_WAIT="1")  # the capture gives up on the lock and ends, the holder holding it
                capture, said, png = inner.start_capture(("-Background", "f6f5f3"), True, env)
                capture.wait(120)
                holders = noted(release + ".pid")
                seen.append((holders, [running(p) for p in holders]))
                inner.fail("on purpose, before the release")

        def removal(path, *args, **kwargs):
            if os.path.isfile(os.path.join(path, "release.pid")):
                at_removal.append([running(p) for p in noted(os.path.join(path, "release.pid"))])
            return rmtree(path, *args, **kwargs)

        with mock.patch.object(shutil, "rmtree", removal):
            result = unittest.TestResult()
            Failing().run(result)
        self.assertEqual((len(result.failures), result.errors), (1, []), result.failures)
        holders, before = seen[0]
        self.assertEqual(before, [True], "no holder held the lock as the test failed")
        self.assertEqual(at_removal, [[False]], "the holder still ran as its folder went")
        self.assertFalse(running(holders[0]), "holder pid %d runs on" % holders[0].pid)

    def test_a_lock_holder_ends_once_its_test_process_is_gone(self):
        # PR #442 review: a worker that dies runs no cleanup, so its holder's release is never written. A stand-in test
        # process, which ends once its input closes, starts the capture.
        owner = subprocess.Popen([sys.executable, "-I", "-S", "-c", "import sys; sys.stdin.read()"],
                                 stdin=subprocess.PIPE, creationflags=OWN_CONSOLE)
        self.addCleanup(owner.wait, 30)
        self.addCleanup(owner.stdin.close)
        env = dict(self.terminal(), FAKE_WT_TAB="asked")  # its tab in its temporary profile, one launch
        release = self.hold_lock_until_released(env)
        env.update(FAKE_LOCK_OWNER=str(owner.pid), LIVECHECK_LOCK_WAIT="1")
        capture, said, png = self.start_capture(("-Background", "f6f5f3"), True, env)
        capture.wait(120)
        holders = noted(release + ".pid")
        self.assertEqual([running(p) for p in holders], [True], said())
        owner.stdin.close()
        owner.wait(30)
        self.wait_for(lambda: not running(holders[0]), 30, lambda: "the holder outlived its test process")
        self.assertFalse(os.path.exists(release))  # it ended unreleased

    def test_a_lock_probe_has_ended_before_its_lock_files_folder_goes(self):
        # PR #442 review: a probe still running holds its lock file open, so the folder's removal, which ignores
        # errors, would leave it in the temp folder. Since #440 no capture holds the lock while its demo runs, so the
        # probe runs at once; the test still waits for it, however long it takes.
        folder = tempfile.mkdtemp(prefix="capture probe lock ")

        class Probing(CaptureScriptTest):
            def runTest(inner):
                inner.addCleanup(shutil.rmtree, folder, True)
                env = {"FAKE_LOCK_PROBE": "1", "FAKE_MACHINE_LOCK": MACHINE_LOCK,
                       "LEAD_MACHINE_LOCK": os.path.join(folder, "machine.lock")}
                code, out, line, before, seen, after = inner.background_check(env=env)
                inner.assertIn("lock during the demo: free", out)

        result = unittest.TestResult()
        Probing().run(result)
        self.assertEqual((result.failures, result.errors), ([], []))
        self.assertFalse(os.path.exists(folder), os.listdir(folder) if os.path.exists(folder) else "")

    def test_the_stand_in_demo_ends_what_it_starts_without_a_kill(self):
        # #441, the roster's process rule: its lock holder ends by its release file, its probe by itself.
        self.assertNotRegex(self.QUIET_WINDOW, r"(?i)\.kill\(|stop-process")

    def test_a_capture_test_never_takes_this_pcs_lock(self):
        # #441: a capture, its stand-in holder and its probe all take the lock the capture's env names; an empty one
        # sends machine_lock.py to this PC's own, which a leaked holder would keep from every lead's merges.
        pc = os.path.normcase(load(MACHINE_LOCK, "machine_lock_441").LOCK)
        command, env, png = self.capture_command((), False, None, "powershell.exe")
        self.assertTrue(env["LEAD_MACHINE_LOCK"])
        self.assertNotEqual(os.path.normcase(os.path.abspath(env["LEAD_MACHINE_LOCK"])), pc)
        for given in ("", pc):
            with self.subTest(given=given), self.assertRaises(AssertionError):
                self.capture_command((), False, {"LEAD_MACHINE_LOCK": given}, "powershell.exe")

    def test_a_background_captures_removal_waits_for_the_machine_lock(self):
        # #431 (C16): the removal waits as the add does (above), when a merge or an install took the lock while the
        # demo ran; the profile stays in until its turn.
        env = self.terminal()
        release = self.hold_lock_until_released(env)
        path = self.settings_path(env["LOCALAPPDATA"], self.STABLE)
        with open(path, "rb") as f:
            before = f.read()
        env.update(FAKE_WT_SETTINGS=path, FAKE_WT_TAB="asked")  # its tab in its temporary profile, one launch
        capture, said, png = self.start_capture(("-Background", "f6f5f3"), True, env)
        self.wait_for(lambda: re.search(r"(?s)saved .*machine_lock: waiting", said()) or capture.poll() is not None,
                      120, said)
        self.assertIsNone(capture.poll(), said())  # still waiting, to take its profile out
        # PR #493 review: a whole suite holds the lock its run, up to about 10 minutes under load (#487), so the
        # removal's own bound, with no LIVECHECK_LOCK_WAIT, outlasts one with margin.
        self.assertGreaterEqual(int(re.search(r"waiting at most (\d+) s, to take", said()).group(1)), 900, said())
        with open(path, "rb") as f:
            self.assertRegex(f.read().decode(), r'"name":"%s"' % self.TEMPORARY)  # still in, while the other holds
        open(release, "w").close()
        capture.wait(180)
        self.assertEqual(capture.returncode, 0, said())
        self.assertIn("took temporary profile", said())
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before, said())

    def test_a_background_captures_removal_waits_for_the_lock_a_bounded_time(self):
        # PR #439 review: a -Then capture, a merge or an install can hold the lock past the caller's tool timeout,
        # which would kill the capture mid-wait with nothing said; the removal waits a bounded time (LIVECHECK_LOCK_WAIT
        # seconds, here short), then says the profile stays in and fails.
        env = self.terminal()
        release = self.hold_lock_until_released(env)
        path = self.settings_path(env["LOCALAPPDATA"], self.STABLE)
        lock = os.path.join(env["LOCALAPPDATA"], "machine.lock")
        env.update(FAKE_WT_SETTINGS=path, LIVECHECK_LOCK_WAIT="3", LEAD_MACHINE_LOCK=lock, FAKE_WT_TAB="asked")
        capture, said, png = self.start_capture(("-Background", "f6f5f3"), True, env)
        capture.wait(120)
        self.assertEqual(capture.returncode, 1, said())
        self.assertRegex(said(), r"temporary profile livecheck-[0-9a-f]{32} \(\{[0-9a-f-]{36}\}\) stays in .*: the "
                                 r"machine-wide lock was not free within 3 s")
        with open(path, "rb") as f:
            self.assertRegex(f.read().decode(), r'"name":"%s"' % self.TEMPORARY)  # left in, as said
        # The wait it gave up on leaves no holder: once the other command ends, the lock is free.
        open(release, "w").close()
        free = subprocess.run([sys.executable, "-I", "-S", MACHINE_LOCK, sys.executable, "-c", "pass"],
                              env=dict(os.environ, LEAD_MACHINE_LOCK=lock), capture_output=True,
                              text=True, timeout=30, creationflags=OWN_CONSOLE)
        self.assertEqual(free.returncode, 0, free.stderr)

    def test_entries_a_removal_left_for_want_of_the_lock_go_with_the_next_capture(self):
        # PR #465 review: an install holds the lock its whole run, so a removal that gave up on it left its profile in,
        # and every capture after refused it as "whose capture is gone". Its note now says its removal left it, as
        # added, and the next capture takes it out in its own add.
        for first in (("-Background", "0c0c0c"),):
            with self.subTest(first=first):
                env = self.terminal()
                release = self.hold_lock_until_released(env)
                path = self.settings_path(env["LOCALAPPDATA"], self.STABLE)
                with open(path, "rb") as f:
                    before = f.read()
                lock = os.path.join(env["LOCALAPPDATA"], "machine.lock")
                env.update(FAKE_WT_SETTINGS=path, LIVECHECK_LOCK_WAIT="3", LEAD_MACHINE_LOCK=lock, FAKE_WT_TAB="asked")
                capture, said, png = self.start_capture(first, True, env)
                capture.wait(120)
                self.assertEqual(capture.returncode, 1, said())
                token = re.search(r"livecheck-([0-9a-f]{32})", said()).group(1)
                note = os.path.join(CAPTURE_TEMP, "livecheck-%s.owner" % token)
                self.addCleanup(lambda n=note: os.path.exists(n) and os.remove(n))
                self.assertIn("The next capture that edits Terminal's settings takes it out", said())
                open(release, "w").close()
                self.wait_ended(release + ".pid", "the holder of %s" % release)
                del env["FAKE_LOCK_HOLD"]
                code, out, png, settings = self.capture("-Background", "f6f5f3", env=env)
                self.assertEqual(code, 0, out)
                self.assertRegex(out, r"took temporary profile livecheck-%s out of .*: a capture's removal had "
                                      r"left it" % token)
                self.assertFalse(os.path.exists(note))
                with open(path, "rb") as f:
                    self.assertEqual(f.read(), before, out)  # both captures' profiles out

    @staticmethod
    def tallest():
        """The tallest window this screen allows, SM_CYMAXTRACK: a stand-in window is no taller."""
        import ctypes
        return ctypes.WinDLL("user32").GetSystemMetrics(60)

    def test_a_window_cut_at_the_tallest_this_screen_allows_exits_1(self):
        # #435 (C19, C20): wt sizes the window for -Rows, so a window Windows cut at its tallest (SM_CYMAXTRACK, 1460 px
        # on the dev PC: 69 of 100 rows asked, the wiki's shared/notes/windows/2026-12-20-wt-tall-capture-rows.md) holds
        # fewer than asked; the PNG stays, to look at. A -Background tab's temporary profile holds no font, so it draws
        # in the one wt sized the window in, and fails the same way (PR #465 review).
        rows = str(self.tallest())
        code, out, png, settings = self.capture("-Rows", rows, env={"FAKE_WINDOW_SIZE": "1233xmax"})
        self.assertEqual(code, 1, out)
        self.assertIn("capture short: Windows cut the window", out)
        self.assertIn("saved ", out)
        code, out, line, before, seen, after = self.background_check(
            "-Rows", rows, env={"FAKE_WINDOW_SIZE": "1233xmax"})
        self.assertEqual(code, 1, out)
        self.assertIn("capture short: Windows cut the window", out)
        self.assertEqual(after, before, out)
        code, out, png, settings = self.capture("-Rows", rows, env={"FAKE_WINDOW_SIZE": "1233xmax-60"})
        self.assertEqual(code, 0, out)  # under the cap: wt sized it for the rows
        self.assertNotIn("capture short", out)

    def test_a_kept_capture_cut_short_says_its_demo_still_runs(self):
        # #435 review: a -Keep capture that exits 1 leaves its demo running, as every -Keep exit does, so its output
        # says so beside the stop line, or a caller reading 1 as "no demo" never stops it.
        code, out, png, settings = self.capture("-Rows", str(self.tallest()), "-Keep",
                                                env={"FAKE_WINDOW_SIZE": "1233xmax"})
        self.assertEqual(code, 1, out)
        self.assertIn("kept: stop it with", out)
        self.assertRegex(out, r"still running")

    def test_without_a_background_the_tab_takes_what_it_took_before(self):
        # #351: without -Background nothing changes, and Terminal's settings files are not read.
        folder = tempfile.mkdtemp(prefix="capture cwd ")
        self.addCleanup(shutil.rmtree, folder, True)
        cfg, line, out = self.kept_settings(cwd=folder, env={"LOCALAPPDATA": os.path.join(folder, "none")})
        self.assertRegex(line, r"^-w new --size 120,30 --title LIVECHK[0-9a-f]{8} --suppressApplicationTitle -d %s "
                               r"claude\.exe --no-chrome " % re.escape(self.as_wt(folder)))

    @staticmethod
    def words(line):
        """A command line's words, each quoted one whole and unquoted: wt's line for claude.exe, or a hook command."""
        return [quoted.replace('\\"', '"') if quoted or bare == '""' else bare
                for quoted, bare in re.findall(r'"((?:\\.|[^"\\])*)"|(\S+)', line)]

    @classmethod
    def tool_list(cls, line, option):
        """The arguments wt hands claude.exe after option, up to the next option."""
        words = cls.words(line)
        if option not in words:
            return []
        rest = words[words.index(option) + 1:]
        return rest[:next((i for i, w in enumerate(rest) if w.startswith("--")), len(rest))]

    def test_a_tool_demo_gets_agents_and_file_tools_in_its_project_folder_only(self):
        # #236 (SIM 0034 attempt 2): a check of an agent row needs Agent and SendMessage. The turn still runs in dontAsk,
        # which refuses an unlisted Read or Edit (2.1.332), so the file tools reach the project folder alone; deny rules,
        # honoured in any mode, take the shells and the web out. #411: TaskStop, so a turn can stop an agent it started
        # and the picture shows a subagent ended by TaskStop.
        folder = "//c/dev/livecheck-scratch/%s/lc-tools/**" % LEAD_NAME  # its lead's folder's subfolder (#375)
        for args in (("-Prompt", "hello"), ("-Agent", "designer"), ("-Launcher", "designer")):
            code, out, png, settings = self.capture("-Tools", *self.LEAD, "-Project", "lc-tools", *args, window=False,
                                                    env={"FAKE_SCRATCH": "1", "USERPROFILE": self.plugin_home()})
            line = self.started(out)
            self.assertIn(" --permission-mode dontAsk ", line, args)
            allowed = self.tool_list(line, "--allowedTools")
            self.assertEqual(sorted(allowed),
                             sorted(["Agent", "SendMessage", "TaskStop", "Read(%s)" % folder, "Edit(%s)" % folder]), line)
            denied = self.tool_list(line, "--disallowedTools")
            self.assertEqual(sorted(denied), sorted(("Bash", "PowerShell", "Monitor", "WebFetch", "WebSearch")), line)
            self.assertIn("--append-system-prompt", line)
        code, out, png, settings = self.capture("-Prompt", "hello", window=False)
        self.assertNotIn("--allowedTools", self.started(out))  # without it, no tool at all
        self.assertEqual(self.tool_list(self.started(out), "--disallowedTools"), ["Agent"])

    def test_a_tool_demo_holds_an_agent_that_reads_the_hold_file(self):
        # #236 live check on cdf068f: the resumed agent had finished by the capture, so no agent row showed. A -Tools
        # demo's Read hook holds an agent that reads livecheck-hold.txt until the demo is stopped.
        cfg, line, out = self.kept_settings("-Tools", *self.LEAD, "-Project", "lc-tools", "-Prompt", "hello",
                                            env={"FAKE_SCRATCH": "1"})
        (entry,) = cfg["hooks"]["PreToolUse"]
        self.assertEqual(entry["matcher"], "Read")
        (hook,) = entry["hooks"]
        self.assertIn("hold.py", hook["command"])
        self.assertGreater(hook["timeout"], 300)  # past hold.py's longest wait, so the engine never cuts it short
        cfg, line, out = self.kept_settings("-Prompt", "hello")
        self.assertNotIn("hooks", cfg)  # without -Tools, no hold

    def test_a_tool_demo_is_captured_once_its_agent_is_held(self):
        # The engine ends a turn only once its background agents finish, so a held agent's turn has no Stop before the
        # capture: the hold marker ends the second wait instead. The typed line runs the Read hook on the hold file.
        env, folder = self.fake_engine()
        env.update(FAKE_SCRATCH="1", FAKE_HOLD_INPUT=write(folder, "hold.json", json.dumps(
            {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": "livecheck-hold.txt"}})))
        then = 'call "%s"' % os.path.join(folder, "hold.cmd")
        code, out, png, settings = self.capture("-Tools", *self.LEAD, "-Project", "lc-tools", "-Prompt", "hello", "-Then",
                                                "'%s'" % then, *self.GIVE_UP, env=env)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(?s)first turn ended.*second turn's agent is held.*saved ")
        self.assertFalse(os.path.exists(settings))
        self.assertEqual(glob.glob(settings[:-len(".json")] + ".*"), [])  # the hold marker goes with it

    def test_a_tool_demo_that_waits_to_stop_its_held_agent_is_captured_after_its_stop_hook(self):
        # #411 (Q34): a -Then that names a wait file holds an agent, waits, and stops it with TaskStop, so the picture
        # is the agent TaskStop ended, once the turn ends, not the running row the hold marker would capture. The typed line
        # starts the hold beside it, then runs the Stop hook seconds later, as the engine does once the agent is stopped.
        env, folder = self.fake_engine()
        env.update(FAKE_SCRATCH="1", FAKE_HOLD_INPUT=write(folder, "hold.json", json.dumps(
            {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": "livecheck-hold.txt"}})))
        then = 'echo livecheck-wait-60.txt >nul & start "" /b cmd /d /c call "%s" & ping -n 4 127.0.0.1 >nul & ' \
               'call "%s" & exit' % (os.path.join(folder, "hold.cmd"), os.path.join(folder, "stop.cmd"))
        code, out, png, settings = self.capture("-Tools", *self.LEAD, "-Project", "lc-tools", "-Prompt", "hello", "-Then",
                                                "'%s'" % then, *self.GIVE_UP, env=env)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(?s)first turn ended.*second turn ended: its Stop hook ran.*saved ")
        self.assertNotIn("agent is held", out)
        self.assertEqual(glob.glob(settings[:-len(".json")] + ".*"), [])

    def wait_verdicts(self, name):
        """Whether hold.py waits on a Read of name, and whether a capture whose -Then names it follows the turn's Stop
        past its agent's hold: the same wait file, told apart in two languages (PR #422 review)."""
        folder = tempfile.mkdtemp(prefix="wait name ")
        self.addCleanup(shutil.rmtree, folder, True)
        demo = write(folder, "livecheck-x.json", "{}")
        p = subprocess.Popen([sys.executable, "-I", "-S", HOLD, os.path.join(folder, "livecheck-x.hold"), demo],
                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: p.poll() is None and (p.kill(), p.wait(30)))
        p.stdin.write(json.dumps({"tool_name": "Read", "tool_input": {"file_path": name}}).encode())
        p.stdin.close()
        time.sleep(1.5)
        waits = p.poll() is None
        os.remove(demo)
        p.wait(30)
        env, folder = self.fake_engine()
        env.update(FAKE_SCRATCH="1", FAKE_HOLD_INPUT=write(folder, "hold.json", json.dumps(
            {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": "livecheck-hold.txt"}})))
        then = 'echo read %s now >nul & start "" /b cmd /d /c call "%s" & ping -n 4 127.0.0.1 >nul & call "%s" & ' \
               'exit' % (name, os.path.join(folder, "hold.cmd"), os.path.join(folder, "stop.cmd"))
        code, out, png, settings = self.capture("-Tools", *self.LEAD, "-Project", "lc-tools", "-Prompt", "hello", "-Then",
                                                "'%s'" % then, *self.GIVE_UP, env=env)
        self.assertEqual(code, 0, out)
        return waits, "second turn ended: its Stop hook ran" in out

    def test_a_wait_file_with_a_path_or_capitals_is_one_in_both_languages(self):
        for name in ("C:/dev/livecheck-scratch/lc/LiveCheck-Wait-60.TXT", "livecheck-wait-60.txt"):
            self.assertEqual(self.wait_verdicts(name), (True, True), name)

    def test_a_name_that_only_holds_a_wait_files_name_is_none_in_both_languages(self):
        for name in ("xlivecheck-wait-60.txt", "livecheck-wait-60.txt.bak", "livecheck-wait-1234567.txt"):
            self.assertEqual(self.wait_verdicts(name), (False, False), name)

    def test_a_tool_demo_needs_a_project_folder_and_a_turn(self):
        # #236: the tools are confined to a fresh scratch folder, so a demo in the checkout or a worktree gets none; and
        # with no turn there is nothing to give them to.
        self.assert_refused_before_a_window("-Tools", "-Prompt", "hello")
        self.assert_refused_before_a_window("-Tools", "-Prompt", "hello", "-Worktree", "'%s'" % ROOT)
        self.assert_refused_before_a_window("-Tools", *self.LEAD, "-Project", "lc-tools", env={"FAKE_SCRATCH": "1"})
        self.assert_refused_before_a_window("-Tools", *self.LEAD, "-Project", "lc-tools", "-Prompt", "hello", "-Mode",
                                            "bypassPermissions", env={"FAKE_SCRATCH": "1"})

    def test_a_background_that_is_no_hex_colour_is_refused_before_a_window_starts(self):
        for given in ("'#0C0C0'", "red", "'#0C0C0CFF'", "'#GGGGGG'", "'0x0C0C0C'", "'# 0C0C0C'", "'#0C0C0C;x'"):
            self.assert_refused_before_a_window("-Background", given, env={"LOCALAPPDATA": "C:\\none"})

    def test_a_theme_that_is_no_theme_name_is_refused_before_a_window_starts(self):
        # #504: a plugin's theme (custom:<plugin>:<slug>) is no longer taken.
        for given in ("'custom:'", "'custom:../x'", "'my theme'", "'custom:a b'", "'-dark'", "'Custom:x'", "'dark;x'",
                      "custom:th-probe:pal"):
            self.assert_refused_before_a_window("-Theme", given)


CONTRAST = os.path.join(LIVE_CHECK, "contrast.py")


def png_file(path, pixels, colour=2, filters=(0,)):
    """Write pixels, rows of (r, g, b), as an 8-bit PNG of colour type 2 (RGB) or 6 (RGBA, opaque), each scanline
    filtered by the next of filters (0 none, 1 sub, 2 up, 3 average, 4 Paeth), as a capture's PNG may be."""
    bpp = 3 if colour == 2 else 4
    raw, prev = bytearray(), bytes(len(pixels[0]) * bpp)
    for y, row in enumerate(pixels):
        line = bytes(v for p in row for v in (p if colour == 2 else (*p, 255)))
        kind = filters[y % len(filters)]
        out = bytearray([kind])
        for i, v in enumerate(line):
            a, b, c = line[i - bpp] if i >= bpp else 0, prev[i], prev[i - bpp] if i >= bpp else 0
            if kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                a = a if pa <= pb and pa <= pc else b if pb <= pc else c
            out.append((v - (0, a, b, (a + b) // 2, a)[kind]) & 255)
        raw += out
        prev = line

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    header = struct.pack(">IIBBBBB", len(pixels[0]), len(pixels), 8, colour, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(raw)))
                + chunk(b"IEND", b""))


def hex_rgb(text):
    return tuple(int(text.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))


class Canvas:
    """A capture to measure: a background, and glyphs drawn on it as a terminal draws text, each a core of its colour
    with lighter anti-aliased edges, blends of the core and what is under it."""

    def __init__(self, width, height, background):
        self.pixels = [[hex_rgb(background)] * width for _ in range(height)]

    def blend(self, x, y, colour, part):
        under = self.pixels[y][x]
        self.pixels[y][x] = tuple(round(u + part * (c - u)) for u, c in zip(under, hex_rgb(colour)))

    def glyph(self, x, y, colour):
        """A glyph 4 px wide, 8 tall, from its top left (x, y): a 2 by 7 stem with a fringe on three sides."""
        for dy in range(1, 8):
            for dx in (1, 2):
                self.blend(x + dx, y + dy, colour, 1)
            self.blend(x, y + dy, colour, 0.4)
            self.blend(x + 3, y + dy, colour, 0.25)
        for dx in (1, 2):
            self.blend(x + dx, y, colour, 0.5)

    def text(self, x, y, colour, count):
        """count glyphs in a row, 6 px apart."""
        for i in range(count):
            self.glyph(x + 6 * i, y, colour)
        return self

    def save(self, folder, colour=2, filters=(0,)):
        path = os.path.join(folder, "capture.png")
        png_file(path, self.pixels, colour, filters)
        return path


class ContrastScriptTest(unittest.TestCase):
    """contrast.py measures a capture: each text row's lowest contrast, its glyphs' core colours against what they are
    drawn on, with any under 4.5:1 flagged (#357, spec #353 Q197). Expected ratios are WCAG's for well-known pairs:
    #767676 on white 4.54:1 and #777777 on white 4.48:1 (WebAIM's contrast checker)."""

    ROW = re.compile(r"^y (\d+)-(\d+): (\d+\.\d\d):1(, under 4\.5:1)?:", re.MULTILINE)

    def measure(self, canvas, background, against=None, **saved):
        folder = tempfile.mkdtemp(prefix="contrast test ")
        self.addCleanup(shutil.rmtree, folder, True)
        path = canvas.save(folder, **saved)
        p = subprocess.run([sys.executable, "-I", "-S", CONTRAST, path, background, *([against] if against else [])],
                           capture_output=True, text=True, timeout=60)
        return p.returncode, p.stdout + p.stderr

    def rows(self, out):
        """(first y, last y, ratio, under the floor) of each text row the report lists."""
        return [(int(a), int(b), r, bool(u)) for a, b, r, u in self.ROW.findall(out)]

    def test_a_faint_row_is_flagged_and_a_readable_one_is_not(self):
        canvas = Canvas(60, 30, "#ffffff").text(4, 4, "#777777", 5).text(4, 18, "#767676", 5)
        code, out = self.measure(canvas, "#ffffff")
        self.assertEqual(self.rows(out), [(4, 11, "4.48", True), (18, 25, "4.54", False)], out)
        self.assertEqual(code, 1, out)
        code, out = self.measure(Canvas(60, 30, "#ffffff").text(4, 18, "#767676", 5), "ffffff")
        self.assertEqual(self.rows(out), [(18, 25, "4.54", False)], out)
        self.assertEqual(code, 0, out)
        # #76767f on white is 4.498:1 by WCAG's formula: under the floor, so never shown as 4.50.
        code, out = self.measure(Canvas(60, 30, "#ffffff").text(4, 4, "#76767f", 5), "#ffffff")
        self.assertEqual(self.rows(out), [(4, 11, "4.49", True)], out)

    def test_a_background_the_capture_is_not_drawn_on_is_refused_naming_the_one_it_is(self):
        # -Background f6f5f3 opens One Half Light, whose background is #FAFAFA: measured against f6f5f3, every pixel
        # of the capture would count as text.
        canvas = Canvas(60, 30, "#fafafa").text(4, 4, "#a8a8a8", 5)
        code, out = self.measure(canvas, "#f6f5f3")
        self.assertEqual(code, 2, out)
        self.assertIn("#fafafa", out)
        self.assertEqual(self.rows(out), [])

    def test_a_third_colour_is_the_one_glyphs_on_the_background_are_rated_against(self):
        # -Background f6f5f3 draws on One Half Light's #fafafa, while the colours under check were worked out for
        # #f6f5f3: the capture is read on the one, and its text rated against the other.
        canvas = Canvas(60, 30, "#fafafa").text(4, 4, "#767676", 5)
        code, out = self.measure(canvas, "#fafafa", against="#ffffff")
        self.assertEqual(self.rows(out), [(4, 11, "4.54", False)], out)
        self.assertEqual(code, 0, out)
        canvas = Canvas(60, 30, "#ffffff").text(4, 4, "#767676", 5)
        code, out = self.measure(canvas, "#ffffff", against="#fafafa")
        self.assertEqual([r[3] for r in self.rows(out)], [True], out)  # under 4.5:1 on #fafafa, though 4.54 on white
        self.assertIn("rated against #fafafa", out)

    def test_the_windows_tab_strip_and_border_are_left_out_and_said(self):
        # A capture is the whole window (PrintWindow): a tab strip across the top and a border down each side, which
        # would join every text row into one.
        canvas = Canvas(60, 40, "#ffffff").text(4, 14, "#777777", 5).text(4, 28, "#767676", 5)
        for y in range(40):
            canvas.pixels[y][0] = canvas.pixels[y][59] = hex_rgb("#3c3c3c")
        for y in range(8):
            canvas.pixels[y] = [hex_rgb("#202020")] * 60
        canvas.text(10, 0, "#ffffff", 3)  # the tab's title
        code, out = self.measure(canvas, "#ffffff")
        self.assertEqual(self.rows(out), [(14, 21, "4.48", True), (28, 35, "4.54", False)], out)
        self.assertIn("y 0-7: not on the background (mostly #202020), not measured", out)

    def test_a_row_in_two_colours_reads_as_its_fainter_one(self):
        # A readable row with a faint tail ("finished · 2s") is a faint row, however many glyphs read well.
        canvas = Canvas(90, 16, "#ffffff").text(4, 4, "#767676", 9).text(64, 4, "#777777", 2)
        code, out = self.measure(canvas, "#ffffff")
        self.assertEqual(self.rows(out), [(4, 11, "4.48", True)], out)
        self.assertIn("#777777 4.48:1 (2 glyphs), #767676 4.54:1 (9 glyphs)", out)

    def test_a_dot_drawn_in_edges_alone_reads_as_the_glyphs_beside_it(self):
        # A small glyph (a "·") may cover no pixel whole, so its every pixel is a blend lighter than its colour.
        canvas = Canvas(60, 16, "#ffffff").text(4, 4, "#767676", 3)
        for x, y in ((24, 7), (25, 7), (24, 8), (25, 8)):
            canvas.blend(x, y, "#767676", 0.7)
        canvas.text(30, 4, "#767676", 3)
        code, out = self.measure(canvas, "#ffffff")
        self.assertEqual(self.rows(out), [(4, 11, "4.54", False)], out)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"#767676 4\.54:1 \(6 glyphs\); 1 small glyph read as an edge \(#[0-9a-f]{6}\)\n")
        # With no glyph of a colour it could be the edge of, it is measured as it is drawn.
        canvas = Canvas(60, 16, "#ffffff")
        for x, y in ((24, 7), (25, 7), (24, 8), (25, 8)):
            canvas.blend(x, y, "#767676", 0.7)
        code, out = self.measure(canvas, "#ffffff")
        self.assertEqual([r[3] for r in self.rows(out)], [True], out)

    def test_text_on_a_fill_is_measured_against_the_fill(self):
        # An agent chip: white text on a fill of its own (#767676, 4.54:1 under white), on a light background the fill
        # is not text on.
        canvas = Canvas(80, 40, "#fafafa")  # as tall as a few rows, as a chip is one row of a capture's thirty
        for y in range(4, 16):
            for x in range(30, 60):
                canvas.pixels[y][x] = hex_rgb("#767676")
        canvas.text(34, 6, "#ffffff", 4)
        code, out = self.measure(canvas, "#fafafa")
        self.assertEqual(self.rows(out), [(4, 15, "4.54", False)], out)  # neither the fill nor white on #fafafa
        self.assertIn(": #ffffff on #767676 4.54:1 (4 glyphs)", out)
        self.assertEqual(code, 0, out)

    def test_a_boxs_sides_do_not_join_the_rows_inside_it(self):
        # A card drawn round a prompt: a box whose sides run down past every row in it.
        canvas = Canvas(60, 60, "#ffffff").text(8, 10, "#777777", 5).text(8, 24, "#767676", 5)
        for y in range(6, 36):
            for x in (3, 56):
                canvas.blend(x, y, "#767676", 1)
                canvas.blend(x + 1, y, "#767676", 0.3)
        code, out = self.measure(canvas, "#ffffff")
        self.assertEqual(self.rows(out), [(10, 17, "4.48", True), (24, 31, "4.54", False)], out)
        self.assertIn("y 10-17: 4.48:1, under 4.5:1: #777777 4.48:1 (5 glyphs), #767676 4.54:1 (2 glyphs)", out)

    def test_a_real_captures_dim_row_reads_as_spec_353_measured_it(self):
        # Three rows of a real capture, the dark theme on One Half Light (2.1.348): "Read 1 file", which spec #353
        # measured at 2.28:1, an agent row with its chip (white on the chip's fill, 4.5:1 or more by the chip's rule),
        # and "Backgrounded agent" with its dim hint.
        p = subprocess.run([sys.executable, "-I", "-S", CONTRAST,
                            os.path.join(ROOT, "tests", "fixtures", "contrast", "dim-rows-light.png"), "#fafafa"],
                           capture_output=True, text=True, timeout=60)
        out = p.stdout + p.stderr
        rows = self.rows(out)
        self.assertEqual([r[3] for r in rows], [True, False, True], out)
        self.assertEqual([rows[0][2], rows[2][2]], ["2.28", "2.28"], out)
        self.assertEqual(p.returncode, 1, out)

    def test_a_capture_reads_in_rgb_or_rgba_whatever_its_scanlines_filters(self):
        # capture.ps1's PNGs came as colour type 6 and 2, 8-bit, filters 0 to 4.
        canvas = Canvas(60, 30, "#ffffff").text(4, 4, "#777777", 5).text(4, 18, "#767676", 5)
        for colour in (2, 6):
            for filters in ((0,), (1,), (2,), (3,), (4,), (0, 1, 2, 3, 4)):
                code, out = self.measure(canvas, "#ffffff", colour=colour, filters=filters)
                self.assertEqual(self.rows(out), [(4, 11, "4.48", True), (18, 25, "4.54", False)],
                                 "%s %s\n%s" % (colour, filters, out))

    def test_a_capture_with_no_text_to_measure_exits_2(self):
        # PR #360 review: a capture of an empty window, or of a theme drawn on another background, measures nothing,
        # which is no pass.
        code, out = self.measure(Canvas(60, 30, "#ffffff"), "#ffffff")
        self.assertEqual(code, 2, out)
        self.assertIn("no text row", out)
        canvas = Canvas(80, 40, "#fafafa")  # a fill with nothing on it: no text either
        for y in range(4, 16):
            for x in range(30, 60):
                canvas.pixels[y][x] = hex_rgb("#767676")
        code, out = self.measure(canvas, "#fafafa")
        self.assertEqual(code, 2, out)

    def test_a_capture_it_cannot_read_exits_2(self):
        folder = tempfile.mkdtemp(prefix="contrast test ")
        self.addCleanup(shutil.rmtree, folder, True)
        cases = {"text.png": b"not a picture", "deep.png": None, "missing.png": None}
        with open(os.path.join(folder, "text.png"), "wb") as f:
            f.write(cases["text.png"])
        png_file(os.path.join(folder, "deep.png"), [[(0, 0, 0)]])
        with open(os.path.join(folder, "deep.png"), "r+b") as f:  # its IHDR says 16 bits a channel
            f.seek(24)
            f.write(b"\x10")
        for file in cases:
            p = subprocess.run([sys.executable, "-I", "-S", CONTRAST, os.path.join(folder, file), "#000000"],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 2, file + "\n" + p.stdout + p.stderr)
            self.assertIn("cannot be measured", p.stderr, file)
        for given in (["#00000"], ["black"], ["#0000000"], ["#000000", "black"], ["#000000", "#000000", "#000000"]):
            p = subprocess.run([sys.executable, "-I", "-S", CONTRAST, os.path.join(folder, "deep.png"), *given],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 2, " ".join(given) + "\n" + p.stdout + p.stderr)



TURN_END = os.path.join(LIVE_CHECK, "turn_end.py")


class TurnEndScriptTest(unittest.TestCase):
    """turn_end.py, a -Then demo's Stop hook, notes each turn's end and always exits 0, so the demo shows no hook
    error (PR #225 review round 1 finding 3)."""

    def run_hook_args(self, *args):
        p = subprocess.run([sys.executable, "-I", "-S", TURN_END, *args], capture_output=True,
                           input=json.dumps({"hook_event_name": "Stop", "transcript_path": "C:/t/x.jsonl"}).encode())
        return p.returncode

    def test_it_appends_the_transcript_path(self):
        folder = tempfile.mkdtemp(prefix="turn end ")
        self.addCleanup(shutil.rmtree, folder, True)
        marker = os.path.join(folder, "m.turns")
        self.assertEqual((self.run_hook_args(marker), self.run_hook_args(marker)), (0, 0))
        with open(marker, encoding="utf-8") as f:
            self.assertEqual(f.read(), "C:/t/x.jsonl\nC:/t/x.jsonl\n")

    def test_a_marker_it_cannot_write_or_a_missing_one_still_exits_0(self):
        self.assertEqual(self.run_hook_args(), 0)
        self.assertEqual(self.run_hook_args(os.path.join(tempfile.gettempdir(), uuid.uuid4().hex, "m.turns")), 0)


HOLD = os.path.join(LIVE_CHECK, "hold.py")


class HoldScriptTest(unittest.TestCase):
    """hold.py, a -Tools demo's PreToolUse hook on Read: a Read of livecheck-hold.txt notes itself in the hold marker and
    waits while the demo's settings file is there, so the agent that made it is still running at the capture (#236
    live check on cdf068f: the resumed agent had finished, and its row was gone). Every other call passes at once."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="hold ")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.marker = os.path.join(self.folder, "livecheck-x.hold")
        self.settings = write(self.folder, "livecheck-x.json", "{}")

    def start(self, payload, *extra):
        p = subprocess.Popen([sys.executable, "-I", "-S", HOLD, self.marker, self.settings, *extra],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.addCleanup(p.stdout.close)
        self.addCleanup(lambda: p.poll() is None and (p.kill(), p.wait(30)))
        p.stdin.write(payload if isinstance(payload, bytes) else json.dumps(payload).encode())
        p.stdin.close()
        return p

    @staticmethod
    def read(path):
        return {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": path}}

    def test_a_read_of_the_hold_file_waits_until_the_settings_file_goes(self):
        p = self.start(self.read("C:\\dev\\livecheck-scratch\\lc\\LiveCheck-Hold.txt"))
        for _ in range(100):  # the marker comes first: capture.ps1 takes it as the agent being held
            if os.path.exists(self.marker):
                break
            time.sleep(0.1)
        self.assertTrue(os.path.exists(self.marker))
        self.assertIsNone(p.poll())  # still holding while the demo's settings file is there
        os.remove(self.settings)  # stop-demo.ps1 removes it
        self.assertEqual(p.wait(30), 0)
        self.assertEqual(p.stdout.read(), b"")  # no decision: the allow rules decide the Read

    def test_every_other_call_passes_at_once(self):
        for payload in (self.read("C:/dev/livecheck-scratch/lc/notes.txt"), b"{", b"[]",
                        {"tool_name": "Read", "tool_input": "x"}):
            p = self.start(payload)
            self.assertEqual(p.wait(30), 0, payload)
        self.assertFalse(os.path.exists(self.marker))

    def test_the_hold_ends_after_its_longest_wait(self):
        # Why a bound: a kept demo nobody stops would otherwise hold its agent, and the hook's python, for good.
        p = self.start(self.read("livecheck-hold.txt"), "1")
        self.assertEqual(p.wait(30), 0)
        self.assertTrue(os.path.exists(self.settings))

    def test_a_read_of_a_wait_file_waits_its_seconds_and_notes_nothing(self):
        # #411 (Q34): a demo's main turn waits a set time before it stops its held agent with TaskStop. No marker, as
        # the hold marker would end capture.ps1's wait for the turn.
        p = self.start(self.read("C:\\dev\\livecheck-scratch\\lc\\LiveCheck-Wait-1.txt"))
        self.assertEqual(p.wait(30), 0)  # its second is up, the demo's settings file still there
        self.assertTrue(os.path.exists(self.settings))
        p = self.start(self.read("livecheck-wait-200.txt"))
        time.sleep(1.5)
        self.assertIsNone(p.poll())  # still waiting
        os.remove(self.settings)  # a stopped demo ends the wait, as it ends a hold
        self.assertEqual(p.wait(30), 0)
        self.assertEqual(p.stdout.read(), b"")
        self.assertFalse(os.path.exists(self.marker))

    def test_a_wait_is_capped_at_the_holds_longest(self):
        # Why the cap: the hook's timeout outlives the longest hold, so the engine never cuts a wait short.
        p = self.start(self.read("livecheck-wait-9999.txt"), "1")
        self.assertEqual(p.wait(30), 0)
        self.assertTrue(os.path.exists(self.settings))


TYPE_PROMPT = os.path.join(LIVE_CHECK, "type_prompt.py")

# A stand-in demo console: it opens its own console's input, notes "ready", then writes each key record it reads as
# [down, virtual key, scan code, char, control state], one JSON line each, until it has read argv[3] of them or 20 s.
CONSOLE_READER = r"""
import ctypes, json, sys, time
from ctypes import wintypes
class KEY(ctypes.Structure):
    _fields_ = [("down", wintypes.BOOL), ("repeat", wintypes.WORD), ("vk", wintypes.WORD), ("scan", wintypes.WORD),
                ("char", wintypes.WCHAR), ("ctrl", wintypes.DWORD)]
class EVENT(ctypes.Union):
    _fields_ = [("key", KEY), ("pad", ctypes.c_byte * 16)]
class RECORD(ctypes.Structure):
    _fields_ = [("type", wintypes.WORD), ("event", EVENT)]
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateFileW.restype = wintypes.HANDLE
h = wintypes.HANDLE(k32.CreateFileW("CONIN$", 0xC0000000, 3, None, 3, 0, None))
k32.SetConsoleMode(h, 0)
log, ready, want = sys.argv[1], sys.argv[2], int(sys.argv[3])
open(ready, "w").close()
seen, until = [], time.time() + 20
while len(seen) < want and time.time() < until:
    n = wintypes.DWORD()
    k32.GetNumberOfConsoleInputEvents(h, ctypes.byref(n))
    if not n.value:
        time.sleep(0.02)
        continue
    r, got = RECORD(), wintypes.DWORD()
    k32.ReadConsoleInputW(h, ctypes.byref(r), 1, ctypes.byref(got))
    if got.value and r.type == 1:
        k = r.event.key
        seen.append([int(bool(k.down)), k.vk, k.scan, ord(k.char), k.ctrl])
with open(log, "w") as f:
    f.write("\n".join(json.dumps(s) for s in seen))
"""


class TypePromptScriptTest(unittest.TestCase):
    """type_prompt.py, which capture.ps1 runs for -Then, writes key records into the console of the process it names.
    Here that process is a stand-in demo in a hidden console of its own, which notes the records it reads."""

    def reader(self, want):
        """A stand-in demo reading want key records; returns it, its log's path and a wait for that log."""
        folder = tempfile.mkdtemp(prefix="type prompt ")
        self.addCleanup(shutil.rmtree, folder, True)
        script = write(folder, "reader.py", CONSOLE_READER)
        log, ready = os.path.join(folder, "keys.jsonl"), os.path.join(folder, "ready")
        p = subprocess.Popen([sys.executable, "-I", "-S", script, log, ready, str(want)], creationflags=OWN_CONSOLE,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: p.poll() is None and (p.kill(), p.wait(30)))
        for _ in range(200):
            if os.path.exists(ready):
                break
            time.sleep(0.05)
        self.assertTrue(os.path.exists(ready), "the stand-in demo never opened its console")

        def records():
            self.assertEqual(p.wait(30), 0)
            with open(log, encoding="utf-8") as f:
                return [json.loads(line) for line in f if line.strip()]
        return p, records

    def test_a_typed_prompt_is_each_character_then_enter(self):
        p, records = self.reader(6)
        typed = subprocess.run([sys.executable, "-I", "-S", TYPE_PROMPT, str(p.pid), "aGk="], capture_output=True,
                               text=True, timeout=60)  # "hi"
        self.assertEqual(typed.returncode, 0, typed.stdout + typed.stderr)
        self.assertEqual(records(), [[1, 0, 0, ord("h"), 0], [0, 0, 0, ord("h"), 0], [1, 0, 0, ord("i"), 0],
                                     [0, 0, 0, ord("i"), 0], [1, 0x0D, 0, 0x0D, 0], [0, 0x0D, 0, 0x0D, 0]])


EMPTY_SCRATCH = os.path.join(LIVE_CHECK, "empty_scratch.py")
SCRATCH = "C:\\dev\\livecheck-scratch"  # the standing folder whose lead folders the script empties; no test runs on it


class EmptyScratchScriptTest(unittest.TestCase):
    """#224 (SIM 0035), #375 (spec #361): empty_scratch.py empties one lead's folder in the standing scratch folder,
    C:\\dev\\livecheck-scratch\\<lead name>, and refuses any other path. Every case runs against a fixture in a fresh temp
    folder, never the real folder: the refusals at the command line, the emptying with the script's root, ROOT, set to
    the fixture's."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="scratch test ")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "livecheck-scratch")  # named as the real one, somewhere else
        self.fixture = os.path.join(self.root, LEAD_NAME)
        self.files = [write(self.fixture, "outside.txt", "x"), write(self.fixture, "lc-plain/b.txt", "y")]
        self.others = [write(self.root, "other-lead/lc-plain/c.txt", "z"), write(self.root, "loose.txt", "w")]

    def empty(self, *args):
        p = subprocess.run([sys.executable, "-I", "-S", EMPTY_SCRATCH, *args], capture_output=True, text=True,
                           timeout=60)
        return p.returncode, p.stdout + p.stderr

    def assert_refused(self, *args):
        code, out = self.empty(*args)
        self.assertEqual(code, 1, "%r\n%s" % (args, out))
        self.assertIn("refused", out, args)
        self.assertIn(SCRATCH + "\\<lead name>", out, args)  # it names the one shape it takes
        self.assertTrue(all(os.path.isfile(f) for f in self.files + self.others), args)

    def test_a_fixture_path_is_refused_and_left_as_it_was(self):
        self.assert_refused(self.fixture)

    def test_every_path_but_a_leads_folder_is_refused_the_bare_root_included(self):
        lead = SCRATCH + "\\" + LEAD_NAME
        for args in ((), (SCRATCH,), ("C:/dev/livecheck-scratch",), (SCRATCH + "\\",), ("C:\\dev",),
                     (lead + "\\lc-plain",), (lead + "\\",), (lead + "\\.",), (lead + "\\..",),
                     (SCRATCH + "\\Claude-Setup-Lead-353",), (SCRATCH + "\\lead_one",), (SCRATCH + "\\lead.one",),
                     (SCRATCH + "\\lead one",), (SCRATCH + "\\..",), (SCRATCH + "\\.",), (SCRATCH + "\\\\" + LEAD_NAME,),
                     (SCRATCH + "\\..\\claude-setup",), ("C:\\dev\\livecheck-scratch2\\" + LEAD_NAME,),
                     ("D:\\dev\\livecheck-scratch\\" + LEAD_NAME,), ("livecheck-scratch\\" + LEAD_NAME,), (LEAD_NAME,),
                     (".",), ("~",), (os.path.expanduser("~"),), ("$SCRATCH",), (self.fixture,), (lead, lead)):
            self.assert_refused(*args)
            # PR #386 review item 4: --remove takes the same one path, and refuses every other the same way.
            self.assert_refused("--remove", *args)
        for args in (("--remove",), (lead, "--remove"), ("--rm", lead), ("-remove", lead), ("--remove", "--remove", lead)):
            self.assert_refused(*args)

    def test_a_refusal_names_the_root_the_script_works_on(self):
        # PR #386 review item 3: the usage and the refusal come from ROOT, so they never disagree with the delete.
        for args in ([self.root], ["--remove", self.root]):
            code, out = self.empty_redirected(self.root, args=args)
            self.assertEqual(code, 1, out)
            self.assertIn(self.root + "\\<lead name>", out)
            self.assertIn(self.root.replace("\\", "/") + "/<lead name>", out)  # the usage's own spelling
            self.assertNotIn(SCRATCH, out)

    def test_remove_takes_a_leads_folder_away_and_keeps_every_other(self):
        # PR #386 review item 4 (spec #361, Recovery): a dead lead's scratch folder goes, not just its contents.
        for given in (self.fixture, self.fixture.replace("\\", "/")):
            write(self.fixture, "lc-plain/b.txt", "y")
            code, out = self.empty_redirected(given, args=["--remove", given])
            self.assertEqual(code, 0, out)
            self.assertFalse(os.path.exists(self.fixture), given)
            self.assertTrue(all(os.path.isfile(f) for f in self.others), given)
            self.assertIn("removed " + self.fixture, out)
        code, out = self.empty_redirected(self.fixture, args=["--remove", self.fixture])  # already gone: nothing to do
        self.assertEqual(code, 0, out)
        self.assertIn(self.fixture, out)
        self.assertTrue(os.path.isdir(self.root))

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_remove_refuses_a_junction_in_the_folders_or_the_roots_place(self):
        junction = os.path.join(self.root, "junction-lead")
        self.junction(junction, self.fixture)
        code, out = self.empty_redirected(junction, args=["--remove", junction])
        self.assertEqual(code, 2, out)
        self.assertTrue(os.path.exists(junction))
        root = os.path.join(self.tmp, "junction-root")
        self.junction(root, self.root)
        code, out = self.empty_redirected(os.path.join(root, LEAD_NAME), root=root,
                                          args=["--remove", os.path.join(root, LEAD_NAME)])
        self.assertEqual(code, 2, out)
        self.assertTrue(all(os.path.isfile(f) for f in self.files + self.others))

    def test_a_leads_folder_is_emptied_and_every_other_folder_kept(self):
        # #375: one lead's check never wipes another's, nor what sits beside the lead folders.
        for given in (self.fixture, self.fixture.replace("\\", "/"), self.root.upper() + "\\" + LEAD_NAME):
            write(self.fixture, "lc-plain/b.txt", "y")
            code, out = self.empty_redirected(given)
            self.assertEqual(code, 0, out)
            self.assertEqual(os.listdir(self.fixture), [], given)
            self.assertTrue(all(os.path.isfile(f) for f in self.others), given)
            self.assertIn(self.fixture, out)

    def test_a_leads_first_check_makes_its_folder_and_the_root(self):
        shutil.rmtree(self.root)
        code, out = self.empty_redirected(self.fixture)
        self.assertEqual(code, 0, out)
        self.assertEqual(os.listdir(self.fixture), [])

    def test_a_read_only_file_is_emptied_too(self):
        # PR #225 review round 1 item 1: rmtree stopped at a read-only file (a copied clone's .git objects, WinError 5),
        # blamed a running demo and left the folder half emptied.
        os.chmod(self.files[0], stat.S_IREAD)
        self.addCleanup(lambda: os.path.exists(self.files[0]) and os.chmod(self.files[0], stat.S_IWRITE))
        code, out = self.empty_redirected(self.fixture)
        self.assertEqual(code, 0, out)
        self.assertEqual(os.listdir(self.fixture), [])

    def test_a_read_only_link_is_never_made_writable_through(self):
        # PR #225 review round 5 item 1: os.chmod follows a link, so the retry would clear the read-only bit on a
        # target outside the folder. A file symlink needs elevation on this PC (WinError 1314), so a mocked islink
        # marks the read-only file as one.
        link = self.files[0]
        os.chmod(link, stat.S_IREAD)
        self.addCleanup(lambda: os.path.exists(link) and os.chmod(link, stat.S_IWRITE))
        islink = os.path.islink
        with mock.patch.object(os.path, "islink", lambda p: os.path.normcase(p) == os.path.normcase(link) or islink(p)):
            code, out = self.empty_redirected(self.fixture)
        self.assertEqual(code, 2, out)  # the retry failed and was reported
        self.assertFalse(os.access(link, os.W_OK))  # never made writable

    def junction(self, path, target):
        p = subprocess.run(["cmd", "/d", "/c", "mklink", "/J", path, target], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_junction_in_the_folders_place_is_reported_and_its_target_kept(self):
        # PR #225 review round 3 item 1: the read-only retry swallowed rmtree's own refusal of a junction, so the
        # script reported "could not make it again" instead.
        junction = os.path.join(self.root, "junction-lead")
        self.junction(junction, self.fixture)
        code, out = self.empty_redirected(junction)
        self.assertEqual(code, 2, out)
        self.assertIn("symbolic link", out)  # rmtree's own refusal
        self.assertTrue(all(os.path.isfile(f) for f in self.files))
        self.assertTrue(os.path.exists(junction))

    @unittest.skipUnless(os.name == "nt", "junctions are Windows'")
    def test_a_junction_in_the_roots_place_is_reported_and_its_target_kept(self):
        # #375: the delete now names a folder inside the root, so a junction there would lead it elsewhere.
        root = os.path.join(self.tmp, "junction-root")
        self.junction(root, self.root)
        code, out = self.empty_redirected(os.path.join(root, LEAD_NAME), root=root)
        self.assertEqual(code, 2, out)
        self.assertIn(root, out)
        self.assertIn("could not empty ", out)  # PR #386 fix round: --remove's verb had turned it into "emptie"
        self.assertTrue(all(os.path.isfile(f) for f in self.files + self.others))

    def test_a_folder_still_pending_delete_is_made_on_a_retry(self):
        # #226 item 6: a folder just deleted can stay pending-delete while an indexer holds a handle (access denied).
        fails = [PermissionError(13, "Access is denied")] * 2

        def mkdir(path, *args, real=os.mkdir, **kwargs):  # the real one: empty_redirected patches os.mkdir itself
            if fails:
                raise fails.pop()
            return real(path, *args, **kwargs)
        code, out = self.empty_redirected(self.fixture, mkdir=mkdir)
        self.assertEqual(code, 0, out)
        self.assertEqual(os.listdir(self.fixture), [])

    def test_a_delete_still_pending_is_retried(self):
        # PR #230 review 2: the same race hits rmtree: WinError 145 (not empty) while a file inside is pending delete.
        fails = [OSError(41, "The directory is not empty", SCRATCH, 145)]

        def rmtree(path, *args, real=shutil.rmtree, **kwargs):
            if fails:
                raise fails.pop()
            return real(path, *args, **kwargs)
        code, out = self.empty_redirected(self.fixture, rmtree=rmtree)
        self.assertEqual(code, 0, out)
        self.assertEqual(os.listdir(self.fixture), [])

    def empty_redirected(self, given, root=None, mkdir=os.mkdir, rmtree=shutil.rmtree, args=None):
        """Run main() on args ([given] by default) with the script's ROOT set to root (the fixture's by default); every
        rmtree must be of the lead folder given names."""
        module = load(EMPTY_SCRATCH, "empty_scratch")
        root = root or self.root
        folder = os.path.join(root, os.path.basename(given.replace("/", "\\")))

        def checked(path, *args, **kwargs):
            self.assertEqual(os.path.normcase(path), os.path.normcase(folder))  # the one folder the input names
            return rmtree(path, *args, **kwargs)

        with mock.patch.object(module, "ROOT", root), mock.patch.object(module.shutil, "rmtree", checked), \
                mock.patch.object(module.os, "mkdir", mkdir), mock.patch.object(sys, "stdout", io.StringIO()) as out:
            code = module.main([given] if args is None else args)
        return code, out.getvalue()

    def test_its_only_other_delete_is_rmtrees_own_retry(self):
        # PR #225 review round 2: the one other delete is the read-only retry, `func(path)`, inside the error handler
        # rmtree is given, so it runs rmtree's own delete on a path rmtree's walk of that folder reached.
        with open(EMPTY_SCRATCH, encoding="utf-8") as f:
            source = f.read()
        handler = re.search(r'\{"onexc": (\w+)\} if .+ else \{"onerror": (\w+)\}', source)
        self.assertIsNotNone(handler, "rmtree is given an error handler")
        self.assertEqual(handler.group(1), handler.group(2))
        body = re.search(r"\ndef %s\(func, path, exc\):\n(.*?)(?=\n\S)" % handler.group(1), source, re.DOTALL)
        self.assertIsNotNone(body, "the handler takes rmtree's (func, path, exc)")
        self.assertEqual(re.findall(r"\bfunc\([^)]*\)", source), ["func(path)"])
        self.assertIn("func(path)", body.group(1))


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


if __name__ == "__main__":
    unittest.main()
