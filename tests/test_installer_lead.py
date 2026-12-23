"""The `lead` command, the lead plugin's copy it loads and the PATH it is found on (#525, spec #512), at the new
installer's command line and at `lead` itself, typed in each shell the PC has. The scratch PC is
tests/installer_harness.py's."""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import support
from installer_harness import PC, WINDOWS, InstallerTest, Ran

# What `claude` notes beside its arguments: where it was started and what of its environment a test asks about.
CLAUDE = """
import os
names = ('PWD', 'CLAUDE_CODE_PLUGIN_DIRS')
with open(%r, 'a', encoding='utf-8') as f:
    f.write(json.dumps({'cwd': os.getcwd(), 'env': {name: os.environ.get(name) for name in names},
                        'lead': [name for name in os.environ if name.lower() in ('lead_py', 'lead_typed')]}) + '\\n')
"""


def shells():
    """Each shell of this PC a person types `lead` in: its name and the command line that runs one line in it."""
    if not WINDOWS:
        found = {name: shutil.which(name) for name in ("sh", "bash", "zsh")}
        return {name: [path, "-c"] for name, path in found.items() if path}
    found = {"cmd": [os.environ["COMSPEC"], "/d", "/c"]}
    for name in ("powershell", "pwsh"):
        if shutil.which(name):
            found[name] = [shutil.which(name), "-NoProfile", "-NonInteractive", "-Command"]
    if support.git_bash():
        found["git-bash"] = [support.git_bash(), "-c"]
    return found


SHELLS = shells()


def typed(shell, words):
    """The words as a person types them in the shell, each one kept whole."""
    if shell == "cmd":
        # In quotes, with each quote in the word as \" and a backslash before a quote doubled, as a C program reads it.
        return " ".join('"%s"' % re.sub(r'(\\*)(?:(")|\Z)', lambda at: at[1] * 2 + ('\\"' if at[2] else ""), word)
                        if re.search(r'[\s"&|()]', word) else word for word in words)
    if shell in ("powershell", "pwsh"):
        return " ".join("'%s'" % word.replace("'", "''") for word in words)
    return shlex.join(words)


class LeadBase(InstallerTest):
    PARTS = ("lead",)

    def make_claude(self, pc):
        pc.fake("claude", CLAUDE % str(pc.folder / "started.jsonl"))

    def project(self, name="acme", folder="acme (project) & co", plugin=True):
        """A project with a lead agent, a git repo of its own, in a new folder; its top level."""
        work = self.pc.folder / "work"
        work.mkdir(exist_ok=True)
        # Why no name of the test's in it: under tests/run.py's own folder git would find the paths too long for Windows.
        top = Path(tempfile.mkdtemp(dir=work)) / folder
        top.mkdir()
        self.pc.git("init", "-q", "-b", "main", at=top)
        self.pc.put(".claude/%s-settings.json" % name, "{}\n", under=top)
        self.pc.put(".claude/agents/%s.md" % name, "---\nname: %s\n---\n" % name, under=top)
        if plugin:
            self.pc.put(".claude/plugin/.claude-plugin/plugin.json", '{"name": "%s"}\n' % name, under=top)
        return top

    def lead(self, *words, at, shell=None, env=None, before=""):
        """`lead` and the words, typed in the shell in the folder `at`, in a terminal where lead is on PATH; before is
        typed first, on the same line."""
        shell = shell or next(iter(SHELLS))
        env = {**self.pc.env, "PATH": os.pathsep.join([str(self.pc.home / ".local/bin"), self.pc.env["PATH"]]),
               **(env or {})}
        line = before + ("lead " + typed(shell, words)).strip()
        if shell in ("powershell", "pwsh"):
            line += "; exit $LASTEXITCODE"  # -Command alone makes every failure a 1
        # cmd reads the line itself: a list would have its quotes escaped as a C program wants them.
        call = '"%s" /d /c %s' % (SHELLS[shell][0], line) if shell == "cmd" else [*SHELLS[shell], line]
        done = subprocess.run(call, env=env, cwd=at, capture_output=True, text=True, encoding="utf-8", timeout=120,
                              stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return Ran(done.returncode, done.stdout, done.stderr)

    def refused(self, *words, at, shell=None, env=None):
        """The one line a `lead` that starts nothing says."""
        before = len(self.pc.calls("claude"))
        ran = self.lead(*words, at=at, shell=shell, env=env)
        self.assertEqual((ran.code, ran.out, len(ran.err.splitlines())), (1, "", 1), ran)
        self.assertEqual(len(self.pc.calls("claude")), before)
        return ran.err.strip()

    def started(self):
        """What the last `claude` got: its arguments, and where it was."""
        notes = (self.pc.folder / "started.jsonl").read_text("utf-8").splitlines()
        return self.pc.calls("claude")[-1], json.loads(notes[-1])


class LaunchTest(LeadBase):
    """`lead` once it is installed, on one PC for the whole class: each test has a project of its own."""

    @classmethod
    def setUpClass(cls):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            raise unittest.SkipTest("the installer refuses to run as root, and this suite runs as root")
        folder = tempfile.TemporaryDirectory(prefix="installer-lead-")
        cls.addClassCleanup(folder.cleanup)
        cls.pc = PC(folder.name, cls.PARTS)
        cls.pc.fake("claude", CLAUDE % str(cls.pc.folder / "started.jsonl"))
        ran = cls.pc.install()
        assert ran.code == 0, ran

    def setUp(self):
        self.copy = str(self.pc.home / ".claude/claude-setup-plugins/lead")

    def test_lead_in_a_subfolder_starts_the_projects_lead_at_its_top_level_from_every_shell(self):
        top = self.project()
        sub = top / "src/deep"
        sub.mkdir(parents=True)
        for shell in SHELLS:
            with self.subTest(shell):
                ran = self.lead("a", "b c", "--continue", at=sub, shell=shell, env={"CLAUDE_CODE_PLUGIN_DIRS": "mine"})
                self.assertEqual(ran, (0, "", ""))
                args, where = self.started()
                name = args.pop(args.index("--name") + 1)
                self.assertRegex(name, r"\Aacme-lead-[0-9a-f]{4}\Z")
                self.assertEqual(args, ["--agent", "acme", "--settings", str(top / ".claude/acme-settings.json"),
                                        "--plugin-dir", str(top / ".claude/plugin"), "--plugin-dir", self.copy,
                                        "--name", "a", "b c", "--continue"])
                self.assertEqual(where["cwd"], str(top))
                self.assertEqual(where["env"]["CLAUDE_CODE_PLUGIN_DIRS"], "mine")
                self.assertEqual(where["lead"], [])  # the wrapper keeps its own variables to itself

    def test_a_name_after_at_names_the_session_and_never_reaches_claude(self):
        top = self.project(plugin=False)
        for shell in SHELLS:
            for name in ("353", "0-a9"):
                with self.subTest(shell, name=name):
                    self.assertEqual(self.lead("@" + name, "hi", "@x", at=top, shell=shell).code, 0)
                    args, _ = self.started()
                    self.assertEqual(args, ["--agent", "acme", "--settings", str(top / ".claude/acme-settings.json"),
                                            "--plugin-dir", self.copy, "--name", "acme-lead-" + name, "hi", "@x"])

    def test_a_name_of_other_characters_is_refused(self):
        top = self.project()
        for i, shell in enumerate(SHELLS):
            # In the first shell each kind of word; in the others those a shell may have its own idea of.
            for word in (() if i else ("@", "@Abc", "@a_b", "@a.b", "@a)b", "@\u05e9")) + ("@a b", "@a!b", "@a;b", '@a"b'):
                with self.subTest(shell, word=word):
                    self.assertEqual(self.refused(word, at=top, shell=shell), "lead takes a session name after @ of "
                                     "lowercase letters, digits and hyphens only, so lead starts none")

    def test_a_flag_lead_passes_itself_is_refused_and_other_words_pass(self):
        top = self.project()
        for shell in SHELLS:
            for words, flag in ((["--settings", "x.json"], "--settings"), (["hi", "--agent=other"], "--agent"),
                                (["--plugin-dir", "p"], "--plugin-dir"), (["--plugin-dir=C:\\p q", "hi"], "--plugin-dir"),
                                (["@353", "--name=x y"], "--name"), (["hi", "-n", "x"], "-n"), (["-n=x"], "-n"),
                                (["-nx"], "-n"), (['make the "x y" logo', "--agent"], "--agent")):
                with self.subTest(shell, words=words):
                    self.assertEqual(self.refused(*words, at=top, shell=shell), "lead passes its own --agent, --settings, "
                                     "--plugin-dir and --name, so lead starts none with %s typed" % flag)
            words = ["use --settings=x here", "--agents", "{}", "use -n here", "--names"]
            self.assertEqual(self.lead(*words, at=top, shell=shell).code, 0)
            self.assertEqual(self.started()[0][-len(words):], words)

    def test_a_folder_in_no_repository_and_a_project_with_no_lead_are_refused(self):
        outside = self.pc.folder / "work/no repo"
        outside.mkdir(parents=True)
        top = self.project()
        # Neither of these two is a lead's settings file: the second has no name before the suffix.
        (top / ".claude/acme-settings.json").rename(top / ".claude/settings.json")
        self.pc.put(".claude/-settings.json", "{}", under=top)
        for shell in SHELLS:
            with self.subTest(shell):
                self.assertEqual(self.refused(at=outside, shell=shell),
                                 "%s is in no git repository, so lead starts none" % outside)
                self.assertEqual(self.refused(at=top / ".claude", shell=shell),
                                 "%s has no .claude/<name>-settings.json, so lead starts none" % top)

    def test_several_leads_and_one_with_no_agent_file_are_refused(self):
        top = self.project()
        self.pc.put(".claude/other-settings.json", "{}", under=top)
        self.assertEqual(self.refused(at=top), "several lead settings files, so lead starts none: acme-settings.json, "
                         "other-settings.json")
        (top / ".claude/other-settings.json").unlink()
        (top / ".claude/agents/acme.md").unlink()
        (top / ".claude/agents/acme.md").mkdir()
        self.assertEqual(self.refused(at=top), "%s has no agent file %s, so lead starts none" % (
            top / ".claude/acme-settings.json", top / ".claude/agents/acme.md"))

    def test_a_worktree_is_refused_and_the_main_checkout_named(self):
        top = self.project(folder="\u05e4\u05e8\u05d5\u05d9\u05e7\u05d8 (x) & co")
        self.pc.commit(at=top)
        tree = top.with_name("\u05e2\u05e5 wt")
        self.pc.git("worktree", "add", "-q", "-b", "side", tree, at=top)
        for shell in SHELLS:
            with self.subTest(shell):
                self.assertEqual(self.refused(at=tree / ".claude", shell=shell), "%s is a worktree, so lead starts none: "
                                 "run lead in the main checkout, %s" % (tree, top))
        self.assertEqual(self.lead(at=top).code, 0)

    def test_git_and_claude_are_those_on_path_and_not_the_projects_own(self):
        top = self.project()
        for name in ("git", "claude", "python"):
            for file in ((name + ".cmd", name + ".bat") if WINDOWS else (name,)):
                self.pc.put(file, "exit 3\n", under=top).chmod(0o755)
        shell = next(iter(SHELLS))
        self.assertEqual(self.lead("hi", at=top, shell=shell), (0, "", ""))
        self.assertEqual(self.started()[0][-1], "hi")

    def test_no_git_or_no_claude_is_refused(self):
        top = self.project()
        python = self.pc.folder / "python-alone"
        python.mkdir()
        if not WINDOWS:
            (python / "python3").symlink_to(sys.executable)
        path = [str(self.pc.home / ".local/bin"), os.path.dirname(sys.executable) if WINDOWS else str(python)]
        self.assertEqual(self.refused(at=top, env={"PATH": os.pathsep.join(path)}),
                         "git is not found on PATH, so lead starts none")
        if WINDOWS:
            path.append(os.path.dirname(shutil.which("git")))
        else:
            (python / "git").symlink_to(shutil.which("git"))
        self.assertEqual(self.refused(at=top, env={"PATH": os.pathsep.join(path)}),
                         "claude is not found on PATH, so lead starts none: install Claude Code")

    @unittest.skipIf(WINDOWS, "a signal of POSIX")
    def test_claude_gets_the_signals_a_program_from_a_shell_gets(self):
        # Python ignores a closed pipe, and what a program ignores stays so in the one that takes its place.
        top = self.project()
        self.addCleanup(self.make_claude, self.pc)
        (self.pc.bin / "claude").write_text("#!/bin/sh\nkill -PIPE $$\necho still here\n")
        self.assertEqual(self.lead(at=top).out, "")

    def test_a_plugin_copy_that_lacks_any_file_is_refused(self):
        # Claude Code takes a plugin folder that is not there, or not whole, without a word: a lead with no merge gate.
        top = self.project()
        shipped = self.pc.git("ls-files", "plugins/lead").splitlines()
        self.assertIn("plugins/lead/hooks/hooks.json", shipped)
        copy = self.pc.home / ".claude/claude-setup-plugins/lead"
        for name in shipped:
            name = name.removeprefix("plugins/lead/")
            file = copy / name
            held = file.read_bytes()
            for how in ("gone", "empty"):
                with self.subTest(name, how=how):
                    file.unlink()
                    if how == "empty":
                        file.touch()
                    said = self.refused(at=top)
                    file.write_bytes(held)
                    self.assertIn("%s lacks %s, so lead starts none" % (copy, name), said)
                    self.assertIn("install.py", said)
        copy.rename(copy.with_name("away"))
        try:
            for shell in SHELLS:
                self.assertIn("%s is missing, so lead starts none" % copy, self.refused(at=top, shell=shell))
        finally:
            copy.with_name("away").rename(copy)

    def python_path(self, *pythons):
        """A PATH with lead, git and claude, and these Pythons alone, none of them one the merge gate can run with: each
        is there and fails, as an old one does that knows no newer syntax, or the Microsoft Store's stand-in."""
        folder = self.pc.folder / "pythons" / "-".join(("none", *pythons))
        folder.mkdir(parents=True)
        git = shutil.which("git")
        if not WINDOWS:
            (folder / "git").symlink_to(git)
        for name in pythons:
            if WINDOWS:
                shutil.copy(os.path.join(os.environ["SYSTEMROOT"], "System32", "where.exe"), folder / (name + ".exe"))
            else:
                (folder / name).write_text("#!/bin/sh\necho old >&2\nexit 1\n")
                (folder / name).chmod(0o755)
        return [str(self.pc.home / ".local/bin"), str(folder)] + ([os.path.dirname(git)] if WINDOWS else [])

    def test_no_python_or_one_too_old_for_the_merge_gate_is_refused(self):
        top = self.project()
        none, old = self.python_path(), self.python_path("python")
        old3 = self.python_path("python3")
        good = self.pc.env["PATH"].split(os.pathsep)
        for shell in SHELLS:
            with self.subTest(shell):
                said = self.refused(at=top, shell=shell, env={"PATH": os.pathsep.join(none)})
                self.assertRegex(said, "^neither python nor python3 is found on PATH, .* so lead starts nothing: .*3.11 or later")
                # The hooks take python where there is one, so a good python3 after it is no help.
                for path, name in ((old + good, "python"), (old3, "python3")):
                    said = self.refused(at=top, shell=shell, env={"PATH": os.pathsep.join(path)})
                    self.assertRegex(said, r"[\\/]%s(\.exe)?\b.* is not Python 3.11 or later, .* so lead starts nothing"
                                     % name)

    def test_a_prompt_reaches_claude_as_typed_and_so_does_claudes_exit_code(self):
        top = self.project()
        words = ["fix x & (y) | z", "100% done! ^ a=b", "a)b c", "hi!", "x=y", "100%", "a,b;c", "\u05e9 \u00f6"]
        for shell in SHELLS:
            with self.subTest(shell):
                # Both PowerShells hand a batch file these with their quotes and backslash as they are, which any
                # program reads as other words.
                quoted = [] if shell in ("powershell", "pwsh") else ['make the "hello world" logo', 'a "b" & c', "C:\\a b\\"]
                self.assertEqual(self.lead(*words, *quoted, at=top, shell=shell), (0, "", ""))
                self.assertEqual(self.started()[0][-len(words + quoted):], words + quoted)
        self.pc.fake("claude", "sys.exit(7)")
        self.addCleanup(self.make_claude, self.pc)
        for shell in SHELLS:
            self.assertEqual(self.lead(at=top, shell=shell).code, 7, shell)


# A command line that sets the console's code page, in each shell of Windows: 437 has no letter of the home below.
CODE_PAGE = {"cmd": "%s 437 >nul & ", "powershell": "& '%s' 437 | Out-Null; ", "pwsh": "& '%s' 437 | Out-Null; ",
             "git-bash": "'%s' 437 >/dev/null; "}


class HomeTest(LeadBase):
    def move_home(self, name):
        """Give the PC a home of this name."""
        old, new = self.pc.home, self.pc.folder / name
        old.rename(new)
        self.pc.env = {key: value.replace(str(old), str(new)) for key, value in self.pc.env.items()}
        self.pc.home, self.pc.config = new, new / self.pc.config.relative_to(old)

    def test_a_home_with_letters_outside_ascii(self):
        self.move_home("\u05e8\u05d5\u05ea\u05dd Zo\u00eb \u65e5\u672c & co")
        self.make_claude(self.pc)
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        top = self.project()
        copy = self.pc.home / ".claude/claude-setup-plugins/lead"
        chcp = os.path.join(os.environ.get("SYSTEMROOT", ""), "System32", "chcp.com")
        for shell in SHELLS:
            with self.subTest(shell):
                before = CODE_PAGE[shell] % chcp if WINDOWS else ""
                self.assertEqual(self.lead("hi \u05e9", at=top, shell=shell, before=before), (0, "", ""))
                args, _ = self.started()
                self.assertEqual(args[args.index("--name") - 1], str(copy))
                self.assertEqual(args[-1], "hi \u05e9")
        (copy / "hooks/hooks.json").unlink()
        self.assertIn("%s lacks hooks/hooks.json" % copy, self.refused(at=top))

    @unittest.skipUnless(WINDOWS, "git's core.autocrlf, as Git for Windows sets it")
    def test_a_clone_with_windows_line_endings_gives_a_lead_git_bash_runs(self):
        self.pc.git("config", "core.autocrlf", "true")
        self.make_claude(self.pc)
        self.assertEqual(self.pc.install().code, 0)
        self.assertNotIn(b"\r", (self.pc.home / ".local/bin/lead").read_bytes())
        self.assertIn(b"\r\n", (self.pc.home / ".local/bin/claude-setup-launch.py").read_bytes())  # the setting bites
        top = self.project()
        for shell in SHELLS:
            self.assertEqual(self.lead(at=top, shell=shell), (0, "", ""), shell)


# Stands in for os.rename at the n-th rename among the plugin copies, and does `then` there.
AT_RENAME = """
import errno, os
real, seen = os.rename, []
def rename(old, new, **how):
    if 'claude-setup-plugins' in str(old):
        seen.append(old)
        if len(seen) == %d:
            %s
    return real(old, new, **how)
os.rename = rename
"""
FULL_DISK = "raise OSError(errno.ENOSPC, 'No space left on device')"
# A write that fails once some of the new copy is there.
AT_WRITE = """
import errno, pathlib
real = pathlib.Path.write_bytes
def write_bytes(self, data):
    if self.name == 'gate.py':
        raise OSError(errno.ENOSPC, 'No space left on device')
    return real(self, data)
pathlib.Path.write_bytes = write_bytes
"""


class PluginCopyTest(LeadBase):
    def setUp(self):
        super().setUp()
        self.make_claude(self.pc)
        self.assertEqual(self.pc.install().code, 0)
        self.copy = self.pc.home / ".claude/claude-setup-plugins/lead"
        self.good = self.held()

    def held(self):
        """The copy's files, and that nothing else is beside it."""
        self.assertEqual([path.name for path in self.copy.parent.iterdir()], ["lead"])
        return {path.relative_to(self.copy).as_posix(): path.read_bytes() for path in self.copy.rglob("*") if path.is_file()}

    def release(self):
        """A new commit in the clone, whose plugin has other files; those files."""
        plugin = self.pc.clone / "plugins/lead"
        self.pc.put("hooks/hooks.json", '{"hooks": {}}\n', under=plugin)
        self.pc.put("skills/new/SKILL.md", "new\n", under=plugin)
        (plugin / "skills/pre-merge-review/SKILL.md").unlink()
        self.pc.commit()
        new = {**self.good, "hooks/hooks.json": b'{"hooks": {}}\n', "skills/new/SKILL.md": b"new\n"}
        del new["skills/pre-merge-review/SKILL.md"]
        return new

    def test_the_copy_is_the_commits_plugin_and_the_next_one_takes_its_place_whole(self):
        self.assertEqual({"plugins/lead/" + name for name in self.good},
                         {*self.pc.git("ls-files", "plugins/lead").splitlines()})
        self.assertEqual(self.pc.row("Lead plugin copy")["status"], "ok")
        # Python's own cache, which the merge gate's hook leaves there, is no difference.
        self.pc.put("scripts/__pycache__/machine_lock.cpython-313.pyc", "x", under=self.copy)
        before = self.pc.snapshot()
        self.assertEqual(self.pc.row("Lead plugin copy")["status"], "ok")
        self.assertEqual(self.pc.install().code, 0)
        self.assertUnchanged(before)
        new = self.release()
        row = self.pc.row("Lead plugin copy")
        self.assertEqual(row["status"], "FAIL")
        for name in ("hooks/hooks.json", "skills/new/SKILL.md", "skills/pre-merge-review/SKILL.md"):
            self.assertIn(name, row["actual"])
        self.assertEqual(self.pc.install().code, 0)
        self.assertEqual(self.held(), new)

    def test_a_copy_that_fails_leaves_the_last_good_one(self):
        new = self.release()
        for where, patch in (("write", AT_WRITE), ("first rename", AT_RENAME % (1, FULL_DISK)),
                             ("second rename", AT_RENAME % (2, FULL_DISK))):
            with self.subTest(where):
                self.pc.patch(patch)
                ran = self.pc.install()
                self.pc.unpatch()
                self.assertEqual(ran.code, 1, ran)
                self.assertIn("No space left on device", ran.out)
                self.assertEqual(self.held(), self.good)
        self.assertEqual(self.pc.install().code, 0)
        self.assertEqual(self.held(), new)

    def test_a_run_cut_off_between_the_two_renames_is_put_right_by_the_next(self):
        new = self.release()
        self.pc.patch(AT_RENAME % (2, "os._exit(9)"))
        self.assertEqual(self.pc.install().code, 9)
        self.assertFalse(self.copy.exists())
        self.pc.patch(AT_WRITE)  # and where the next one fails too, the last good copy is back
        self.assertEqual(self.pc.install().code, 1)
        self.assertEqual(self.held(), self.good)
        self.pc.unpatch()
        self.assertEqual(self.pc.install().code, 0)
        self.assertEqual(self.held(), new)

    def test_a_copy_a_program_looks_into_for_a_moment_is_still_replaced(self):
        # Windows refuses the rename of a folder a virus scanner has a file of open.
        new = self.release()
        self.pc.patch(AT_RENAME % (1, "raise PermissionError(errno.EACCES, 'Access is denied')"))
        self.assertEqual(self.pc.install().code, 0)
        self.assertEqual(self.held(), new)


SHELL_ROWS = ("lead in Windows PowerShell", "lead in PowerShell 7", "lead in cmd", "lead in Git Bash")


class RowsBase(LeadBase):
    def rows(self):
        return {row["name"]: row for row in self.pc.checked()["rows"]}

    def assertRow(self, name, status, *says, rows=None):
        """rows are the check's, where one check answers for several names."""
        row = (rows or self.rows())[name]
        self.assertEqual(row["status"], status, row)
        for text in says:
            self.assertIn(text, row["actual"])
        return row


class RowsTest(RowsBase):
    def test_a_launcher_file_that_differs_or_cannot_be_run(self):
        self.pc.install()
        row = self.assertRow("Lead launcher", "ok")
        self.assertIn("~/.local/bin", row["expected"])
        lead = self.pc.home / ".local/bin/lead"
        lead.write_bytes(b"old")
        self.assertRow("Lead launcher", "FAIL", "lead differs")
        (self.pc.home / ".local/bin/claude-setup-launch.py").unlink()
        self.assertRow("Lead launcher", "FAIL", "claude-setup-launch.py missing")
        self.pc.install()
        self.assertRow("Lead launcher", "ok")
        if not WINDOWS:
            lead.chmod(0o644)
            self.assertRow("Lead launcher", "FAIL", "lead cannot be run")
            self.pc.install()
            self.assertRow("Lead launcher", "ok")

    def python(self, version):
        """Make the first `python` on the PC, as the hooks' shell finds it, one of this version."""
        code = "import sys; sys.version_info = %r; exec(sys.argv[1])" % (version,)
        path = self.pc.bin / "python"
        path.write_text('#!/bin/sh\nshift; shift; shift\nexec "%s" -I -S -c "%s" "$@"\n' % (
            sys.executable.replace("\\", "/"), code), newline="\n")
        path.chmod(0o755)

    def test_the_python_the_hooks_would_pick(self):
        name = "Python for the merge gate"
        self.assertRow(name, "ok", "%d.%d" % sys.version_info[:2])
        self.python((3, 10, 1))
        row = self.assertRow(name, "FAIL", "3.10")
        self.assertIn("first on PATH", row["repair"])
        (self.pc.bin / "python").write_text("#!/bin/sh\nexit 49\n", newline="\n")  # the Microsoft Store's stand-in
        self.assertRow(name, "FAIL", "python does not run")

    def test_a_check_writes_nothing(self):
        # Git Bash as a login shell makes a ~/.bash_profile where there is a ~/.bashrc and no login file (#216).
        self.pc.put(".bashrc", "echo from bashrc\n")
        for _ in range(2):
            before = self.pc.snapshot()
            self.pc.checked()
            self.pc.install("--check")
            self.assertUnchanged(before)
            self.assertEqual(self.pc.calls("powershell"), [])  # it writes a file of its own at every start
            self.pc.install()
            shutil.rmtree(self.pc.home / ".claude/claude-setup-plugins")
            (self.pc.folder / "calls-powershell.jsonl").unlink(missing_ok=True)


@unittest.skipUnless(WINDOWS, "the user's Path is Windows'")
class WindowsPathTest(RowsBase):
    def user_path(self):
        path = self.pc.folder / "user-path"
        return path.read_text("utf-8").split(";") if path.exists() else []

    def test_the_folder_goes_on_the_users_path_once_and_every_shell_finds_lead(self):
        folder, rows = str(self.pc.home / ".local/bin"), self.rows()
        for name in SHELL_ROWS:
            if name != "lead in PowerShell 7":
                self.assertRow(name, "FAIL", "not found", rows=rows)
        (self.pc.folder / "user-path").write_text("%LOCALAPPDATA%\\mine;C:\\\u05e9", "utf-8")
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertIn("new terminal", ran.out)
        self.assertEqual(self.user_path(), ["%LOCALAPPDATA%\\mine", "C:\\\u05e9", folder])
        rows = self.rows()
        for name in SHELL_ROWS:
            if name == "lead in PowerShell 7":  # the scratch PC has none
                self.assertRow(name, "kept", "no PowerShell 7", rows=rows)
            else:
                self.assertRow(name, "ok", "~/.local/bin/lead", rows=rows)
        ran = self.pc.install()
        self.assertNotIn("new terminal", ran.out)
        self.assertEqual(len(self.pc.calls("powershell")), 1)

    def test_a_folder_already_on_the_path_is_not_added(self):
        for entry in ("%USERPROFILE%\\.local\\bin\\", str(self.pc.home / ".LOCAL/bin")):
            with self.subTest(entry):
                (self.pc.folder / "user-path").write_text(entry, "utf-8")
                self.assertEqual(self.pc.install().code, 0)
                self.assertEqual(self.user_path(), [entry])

    def test_another_lead_that_is_found_first(self):
        self.pc.fake("pwsh")
        other = self.pc.bin
        for name in ("lead", "lead.cmd"):
            (other / name).write_text("#!/bin/sh\n")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1)
        rows = self.rows()
        for name, file in zip(SHELL_ROWS, ("lead.cmd", "lead.cmd", "lead.cmd", "lead")):
            row = self.assertRow(name, "FAIL", str(other / file), rows=rows)
            self.assertIn("take it away", row["repair"])

    def test_a_pc_without_git_bash(self):
        git = shutil.which("git")
        self.pc.fake("git", "import subprocess\nsys.exit(subprocess.run([%r, *args]).returncode)" % git)
        self.pc.env["PATH"] = os.pathsep.join([str(self.pc.bin), os.path.dirname(sys.executable)])
        self.assertEqual(self.pc.install().code, 0)
        self.assertRow("lead in Git Bash", "kept", "no Git Bash")
        self.assertRow("Python for the merge gate", "kept", "no Git Bash")

    def test_the_script_that_changes_the_path_parses_in_windows_powershell(self):
        script = self.pc.clone / "installer/add_to_path.ps1"
        parse = ("$errors = $null; [void][Management.Automation.Language.Parser]::ParseFile('%s', [ref]$null, "
                 "[ref]$errors); $errors | Out-String; exit $errors.Count" % script)
        done = subprocess.run([shutil.which("powershell"), "-NoProfile", "-NonInteractive", "-Command", parse],
                              capture_output=True, text=True, timeout=120,
                              creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertTrue(script.read_bytes().isascii())  # 5.1 reads a file without a mark as Windows' own code page


LINE = 'export PATH="$HOME/.local/bin:$PATH"  # added by claude-setup\'s installer\n'


@unittest.skipIf(WINDOWS, "a login file puts the folder on PATH on Linux and macOS")
class LoginPathTest(RowsBase):
    def on(self, system):
        self.pc.patch("import sys\nsys.platform = %r\n" % system)

    def with_folder(self):
        """Have the PC be one after the next login."""
        self.pc.env["PATH"] = os.pathsep.join([str(self.pc.home / ".local/bin"), self.pc.env["PATH"]])

    def test_ubuntus_own_profile_finds_the_folder_at_the_next_login(self):
        self.on("linux")
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertIn("log out and in again", ran.out)
        self.assertRow("lead on PATH", "kept", "after your next login")
        self.with_folder()
        self.assertNotIn("log out", self.pc.install().out)
        self.assertRow("lead on PATH", "ok", "~/.local/bin/lead")

    def test_a_login_file_that_does_not_name_the_folder(self):
        self.on("linux")
        self.pc.put(".bash_profile", "# not ~/.local/bin\n")  # bash reads this one alone, and never the .profile
        self.assertEqual(self.pc.install().code, 1)
        row = self.assertRow("lead on PATH", "FAIL", "~/.local/bin is not on PATH")
        self.assertIn('export PATH="$HOME/.local/bin:$PATH"', row["repair"])
        self.assertIn("~/.bash_profile", row["repair"])
        self.assertEqual((self.pc.home / ".bash_profile").read_text(), "# not ~/.local/bin\n")

    def test_another_lead_that_is_found_first(self):
        self.pc.fake("lead")
        self.pc.env["PATH"] += os.pathsep + str(self.pc.home / ".local/bin")
        self.assertEqual(self.pc.install().code, 1)
        row = self.assertRow("lead on PATH", "FAIL", str(self.pc.bin / "lead"))
        self.assertIn("take it away", row["repair"])

    def never_asked(self):
        self.pc.config.write_text(json.dumps({"projectsFolder": str(self.pc.projects)}))

    def test_macos_asks_before_the_shell_profile_gets_its_one_line(self):
        self.on("darwin")
        self.never_asked()
        before = self.pc.snapshot()
        ran = self.pc.install()
        self.assertEqual(ran.code, 1)
        self.assertIn("--shell-profile-line or --no-shell-profile-line", ran.err)
        self.assertIn("~/.zprofile", ran.err)
        self.assertUnchanged(before)
        self.pc.put(".zprofile", "mine")
        self.assertEqual(self.pc.install("--shell-profile-line").code, 0)
        for _ in range(2):
            self.assertEqual((self.pc.home / ".zprofile").read_text(), "mine\n" + LINE)
            self.assertRow("lead on PATH", "kept", "in a new terminal")
            self.assertEqual(self.pc.install().code, 0)
        [backup] = (self.pc.home / ".claude/backups").glob("*/.zprofile")
        self.assertEqual(backup.read_text(), "mine")

    def test_macos_with_a_no_writes_no_profile_and_shows_the_line(self):
        self.on("darwin")
        self.never_asked()
        self.assertEqual(self.pc.install("--no-shell-profile-line").code, 0)
        self.assertFalse((self.pc.home / ".zprofile").exists())
        self.assertRow("lead on PATH", "kept", 'export PATH="$HOME/.local/bin:$PATH"', "~/.zprofile")

    def test_macos_does_not_ask_where_the_folder_is_on_path_or_the_profile_has_it(self):
        self.on("darwin")
        self.never_asked()
        self.pc.put(".zprofile", 'path=(~/.local/bin $path)\n')
        self.assertEqual(self.pc.install().code, 0)
        self.assertRow("lead on PATH", "kept", "in a new terminal")
        (self.pc.home / ".zprofile").unlink()
        self.with_folder()
        self.assertEqual(self.pc.install("--shell-profile-line").code, 0)
        self.assertFalse((self.pc.home / ".zprofile").exists())
        self.assertRow("lead on PATH", "ok")

    def test_macos_with_bash_writes_through_a_linked_profile(self):
        self.on("darwin")
        self.pc.env["SHELL"] = "/bin/bash"
        real = self.pc.put("dotfiles/bash_profile", "mine\n")
        (self.pc.home / ".bash_profile").symlink_to(real)
        self.assertEqual(self.pc.install().code, 0)
        self.assertEqual(real.read_text(), "mine\n" + LINE)
        self.assertTrue((self.pc.home / ".bash_profile").is_symlink())


if __name__ == "__main__":
    unittest.main()
