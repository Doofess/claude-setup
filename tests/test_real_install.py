"""CI's real install, `.github/real_install.py` (#541, spec #512), at its command line: what it lets pass and what it fails,
on a scratch PC of tests/installer_harness.py that passes for a runner. The installer in it is the real one, with every
part, and what it calls are the harness's fakes; the real thing is the job's to show."""
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import installer_gh
import installer_vendor
from installer_harness import EVERY_PART, ROOT, WINDOWS, InstallerTest, Ran
from installer_parts import settings, terminals, tools

SCRIPT = ".github/real_install.py"
RUNNER = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"}
# What gh says there, over three lines, with its exit code for nobody signed in.
SIGNED_OUT = "sys.stderr.write(%r)\nsys.exit(4)" % (
    "gh: To use GitHub CLI in a GitHub Actions workflow, set the GH_TOKEN environment variable. Example:\n"
    "  env:\n    GH_TOKEN: ${{ github.token }}\n")

# A runner's system, as Python tells it; the first two modules look at the system as they are imported, and must find the
# real one.
SYSTEM = """import shutil, subprocess, platform, sys
sys.platform = %r
platform.freedesktop_os_release = lambda: {"ID": "ubuntu", "ID_LIKE": "debian", "VERSION_ID": "26.04"}
platform.machine = lambda: "x86_64"
"""
# The start of each fake package manager: away() and back() move a command off the PC and onto it again.
MOVES = """
import pathlib
bin, store = pathlib.Path(%r), pathlib.Path(%r)
store.mkdir(exist_ok=True)
def move(command, here, there):
    for name in (command, command + ".cmd"):
        if (here / name).exists():
            (here / name).rename(there / name)
def away(command):
    move(command, bin, store)
def back(command):
    move(command, store, bin)
"""
# Node and its npm have a folder of their own, which is on no terminal's PATH but those opened since they are there.
WINGET = """
import os
command = {"GitHub.cli": "gh", "Microsoft.PowerShell": "pwsh", "astral-sh.ruff": "ruff",
           "ImageMagick.ImageMagick": "magick", "OpenJS.NodeJS": "node"}[args[args.index("--id") + 1]]
if command == "node":
    nodejs = pathlib.Path(os.environ["ProgramFiles"], "nodejs")
    nodejs.mkdir(exist_ok=True)
    for name in ("node", "npm"):
        move(name, store, nodejs)
else:
    {"install": back, "uninstall": away}[args[0]](command)
"""
# Windows PowerShell, which runs the uninstaller of the image's own Node or says what PATH a terminal opened now has.
POWERSHELL = """
import os
nodejs = pathlib.Path(os.environ["ProgramFiles"], "nodejs")
if "msiexec" in args[-1] and "'Node.js'" in args[-1]:
    for name in ("node", "npm"):
        move(name, nodejs, store)
else:
    npm, users = pathlib.Path(os.environ["APPDATA"], "npm"), pathlib.Path(%r)
    print(os.pathsep.join([%r, *(str(folder) for folder in (nodejs, npm) if (nodejs / "node.cmd").exists()),
                           *([users.read_text("utf-8")] if users.exists() else [])]))
"""
BREW = "{'install': back, 'uninstall': away}[args[0]]({'powershell': 'pwsh'}.get(args[1], args[1]))"
SUDO = """
if args[0] == "tee":
    sys.stdin.read()
elif args[0] == "rm" and "pwsh" in " ".join(args):
    away("pwsh")
elif args[:2] == ["apt-get", "purge"] and args[-1] == "gh":
    away("gh")
elif args[:2] == ["apt-get", "install"]:
    back({"powershell": "pwsh"}.get(args[-1], args[-1]))
"""
# The person's shell, which reads their login files or runs what they paste: a login's PATH, what goes before it once one of
# those files names the folder, and that file.
SHELL = """
import os, pathlib
if args[0] == "-lc":
    print("a greeting of the person's")
    path, first, file = %r, %r, pathlib.Path(%r)
    print((first if file.is_file() and ".local/bin" in file.read_text("utf-8") else "") + path)
else:
    os.execv("/bin/sh", ["sh", *args])
"""
# The ~/.bash_profile of GitHub's Ubuntu, with which bash reads no ~/.profile, the file that has ~/.local/bin on an Ubuntu.
# It ends in no line break here, as a person's may.
NVM = '[ -s "$NVM_DIR/nvm.sh" ] && \\. "$NVM_DIR/nvm.sh"  # This loads nvm'
OPENED = """
import pathlib
file = pathlib.Path(%r)
file.parent.mkdir(parents=True, exist_ok=True)
file.write_text(%r, "utf-8")
"""


class RealInstallTest(InstallerTest):
    PARTS = EVERY_PART

    def setUp(self):
        super().setUp()
        self.pc.never_chose()
        self.script = self.pc.put(SCRIPT, (ROOT / SCRIPT).read_text("utf-8"), under=self.pc.clone)

    def run_job(self, **env):
        done = subprocess.run([sys.executable, self.script], env={**self.pc.env, **env}, cwd=self.pc.folder,
                              capture_output=True, text=True, encoding="utf-8", timeout=600, stdin=subprocess.DEVNULL)
        return Ran(done.returncode, done.stdout, done.stderr)


class RefusalTest(RealInstallTest):
    PARTS = ()

    def test_it_runs_nowhere_but_on_a_machine_github_throws_away(self):
        before = self.pc.snapshot()
        for env in ({}, {"GITHUB_ACTIONS": "true"}, {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "self-hosted"}):
            with self.subTest(env):
                ran = self.run_job(**env)
                self.assertEqual((ran.code, ran.out), (1, ""), ran)
                self.assertIn("installs for real", ran.err)
        self.assertUnchanged(before)


class RunnerTest(RealInstallTest):
    """A PC as GitHub's runner is: nobody is signed in, and the image brought tools that the setup installs."""

    system = sys.platform

    def setUp(self):
        super().setUp()
        self.pc.answer("gh", ["api", "user"], SIGNED_OUT)
        tools.missing(self.pc, "ruff")  # no image has it
        self.windows() if WINDOWS else self.unix()
        self.pc.off_path("claude")
        self.pc.commit()
        self.page = self.pc.folder / "summary.md"
        self.pc.env.update(RUNNER, GITHUB_REPOSITORY="someone/notes", GITHUB_SHA=self.pc.git("rev-parse", "HEAD"),
                           GITHUB_STEP_SUMMARY=str(self.page))

    def windows(self):
        # As Git for Windows sets it: what a checkout writes, and so what is installed, ends its lines in CRLF.
        config = self.pc.folder / "xdg/git/config"
        self.pc.put("xdg/git/config", config.read_text("utf-8") + "[core]\n\tautocrlf = true\n", under=self.pc.folder)
        self.pc.git("add", "--renormalize", ".")  # the commit's own end in LF, whatever this checkout has
        self.manager("winget", WINGET)
        self.manager("choco", "away('magick')")
        self.node()
        written = self.pc.home / terminals.TERMINAL
        written.unlink()
        self.pc.fake("wt", OPENED % (str(written), terminals.TERMINAL_SETTINGS))

    def node(self):
        """The image's Node, which has npm put what it installs in a folder of the image's; svgo and Playwright, which need
        the one or the other, are on no image."""
        self.pc.answer("node", ["--version"], "print('v22.24.0')")
        tools.missing(self.pc, "svgo")
        shutil.rmtree(self.pc.home / "AppData/Local/designer-tools")
        shutil.rmtree(self.pc.home / "AppData/Local/ms-playwright")
        nodejs, prefix = self.pc.home / "Program Files/nodejs", self.pc.folder / "npm-prefix"
        for made in (nodejs, prefix):
            made.mkdir()
        for name in ("node.cmd", "npm.cmd"):
            (self.pc.bin / name).rename(nodejs / name)
        always = os.pathsep.join([self.pc.env["PATH"], str(prefix)])
        self.pc.answer("powershell", ["-NoProfile", "-NonInteractive", "-Command"],
                       MOVES % (str(self.pc.bin), str(tools.store(self.pc))) + POWERSHELL % (
                           str(self.pc.folder / "user-path"), always))  # the file is of tests/installer_parts/lead.py
        self.pc.env.update(PATH=os.pathsep.join([always, str(nodejs)]), npm_config_prefix=str(prefix))

    def unix(self):
        self.pc.patch(SYSTEM % self.system)
        own = str(self.pc.home / ".local/bin") + os.pathsep
        if self.system == "linux":
            self.new_terminal(self.pc.env["PATH"], own, self.pc.put(".bash_profile", NVM))
        else:
            self.new_terminal(own + self.pc.env["PATH"])
        self.pc.env["SHELL"] = str(self.pc.bin / "bash")
        self.manager("sudo", SUDO)
        self.manager("brew", BREW)
        self.pc.fake("dpkg", "print('amd64')")
        self.pc.fake("mktemp", "import tempfile\nprint(tempfile.mkdtemp())")
        self.pc.fake("rm", "import shutil\nshutil.rmtree(args[-1])")
        self.pc.fake("wget", "open(args[args.index('-O') + 1], 'w').close()")
        installer_vendor.repin(self.pc, "RUFF", {"x86_64": installer_vendor.Vendor(self).serve("/ruff.tar.gz", self.ruff())})

    def ruff(self):
        """ruff as its vendor packs it, the command being the PC's fake one."""
        packed = io.BytesIO()
        with tarfile.open(fileobj=packed, mode="w:gz") as tar:
            tar.add(tools.store(self.pc) / "ruff", "ruff-x86_64/ruff")
        return packed.getvalue()

    def manager(self, name, body):
        self.pc.fake(name, MOVES % (str(self.pc.bin), str(tools.store(self.pc))) + body)

    def new_terminal(self, path, first="", profile=""):
        """On Linux and macOS, have a terminal opened from now on get this PATH, and first before it once that profile names
        ~/.local/bin."""
        self.pc.fake("bash", SHELL % (path, first, str(profile)))

    def job(self):
        """What the job says, and each fault it ends with."""
        ran = self.run_job()
        ended = re.search(r"\nThe real install (passed\.|failed\. Faults: \d+)\n(.*)\Z", ran.out, re.DOTALL)
        self.assertTrue(ended, ran)
        self.assertEqual(ran.code, 0 if ended[1] == "passed." else 1, ran)
        return ran.out, [fault.strip() for fault in re.split(r"^- ", ended[2], flags=re.MULTILINE)[1:]]


class SignedOutTest(RunnerTest):
    def test_it_passes_with_nothing_wrong_but_what_only_an_account_puts_right(self):
        said, faults = self.job()
        self.assertEqual(faults, [], said)
        self.assertRegex(said, r"Compared with commit %s: \d\d+ files\n" % self.pc.env["GITHUB_SHA"])
        page = self.page.read_text("utf-8")
        for told in (r"The real install passed\.", r"First install: \d+\.\d minutes",
                     r"Tools installed by the setup, with nobody signed in: .*ruff",
                     r"Plugins installed by the setup, with nobody signed in: .*mattpocock-skills@",
                     r"Tried by the setup, and failed: none",
                     # On Ubuntu the person got it, by the command that was printed; on Windows the image has it.
                     "Tools there that the setup did not install: " + {
                         "win32": r"(?!.*(?:magick|node|svgo|Playwright)).*pastel.*rembg", "darwin": "none"}.get(
                             self.system, "gh, pwsh"),
                     r"May fail: .*Repo commit identity: the name and email come from the account "):
            self.assertRegex(page, told)
        if WINDOWS:
            # Node, and what npm brings, each where a PC that never had Node gets it, not where the image's was or put it.
            self.assertRegex(page, "Tools installed by the setup, with nobody signed in: Playwright, .*node, .*svgo")
            for row in (r"Node: .*\\Program Files\\nodejs\\node", r"svgo: .*\\AppData\\Roaming\\npm\\svgo"):
                self.assertRegex(said, r"(?i)\n  kept  %s\.cmd: a new terminal finds it\n" % row)
                self.assertRegex(said, r"(?i)\n  ok    %s\.cmd\n" % row)
            self.assertIn("\n$ node --version\n", said)
        # The first install found claude where its own installer put it, though no terminal did, and later ones do.
        self.assertRegex(said, r"\n  %s  Claude Code version: 2\.1\.357, native; %s\n(?s:.*)"
                         r"\n  ok    Claude Code version: 2\.1\.357, native\n" % (
                             ("FAIL", "~/.local/bin is not on PATH") if self.system == "linux" else
                             ("kept", "found in a new terminal")))
        # What the person had to do in between: run the printed command and add a line to their profile on Ubuntu, open
        # Windows Terminal on Windows.
        self.assertEqual("Wrong after the first install and right after the second: same experience: " in page,
                         self.system != "darwin", page)
        if self.system == "linux":
            self.assertEqual((self.pc.home / ".bash_profile").read_text("utf-8"),
                             NVM + '\nexport PATH="$HOME/.local/bin:$PATH"\n')

    def test_a_named_failure_that_does_not_happen_is_a_fault(self):
        installer_gh.answer(self.pc)
        said, faults = self.job()
        self.assertEqual(len(faults), 3, said)
        for fault, named in zip(faults, ("same experience: Repo commit identity", "same experience: Wiki commit identity",
                                         "Wiki: the commit identity of this clone")):
            self.assertRegex(fault, "^%s no longer fails here.* MAY_FAIL of real_install.py$" % named)


class ClaudeOffPathTest(RunnerTest):
    """V2, the owner's decision on #524: one install does all that needs claude, which no terminal of a new PC finds yet."""

    def test_a_claude_that_the_terminal_finds_shows_nothing_and_is_a_fault(self):
        self.pc.answer("claude", ["--version"], "print('%s (Claude Code)')" % settings.CLAUDE)  # which puts it on PATH
        said, faults = self.job()
        self.assertEqual(len(faults), 1, said)
        self.assertRegex(faults[0], r"\bclaude\S* is on the terminal's PATH before the first install")

    def test_an_installer_that_needs_a_second_run_for_want_of_claude_is_a_fault(self):
        # It looks on PATH alone, as before V2; the second install, in a new terminal, puts all of it right.
        module = self.pc.clone / "installer/commands.py"
        self.pc.put("installer/commands.py", module.read_text("utf-8") + "\n\ndef find(name, path=None):\n"
                    "    return shutil.which(name, path=path)\n", under=self.pc.clone)
        said, faults = self.job()
        self.assertEqual([fault.split(" is to come")[0] for fault in faults if fault.startswith("First install: ")], [
            "First install: " + row for row in ("Claude Code version", "Matt Pocock plugin", "better-tui", *(
                ("logo-design plugin", "frontend-design plugin") if WINDOWS else ()))], said)
        self.assertEqual([fault for fault in faults if not fault.startswith("First install: ")], [], said)


@unittest.skipUnless(WINDOWS, "the designer, whose tools need Node, is supported on Windows alone so far")
class NodeTest(RunnerTest):
    def test_what_needs_node_has_to_come_in_the_run_that_installs_it(self):
        # Only npm's first call fails, svgo's, so the second install puts it right, which is enough for any other tool.
        npm = self.pc.home / "Program Files/nodejs/npm.cmd"
        works = npm.rename(tools.store(self.pc) / "npm-works.cmd")
        npm.write_text('@if exist "%~dp0ran" ("' + str(works) + '" %*) else (echo. > "%~dp0ran" & exit 1)\n')
        said, faults = self.job()
        self.assertEqual(faults, ["First install: svgo is to come with Node in this run: not found"], said)

    def test_an_image_whose_node_stays_shows_nothing_and_is_a_fault(self):
        self.pc.answer("powershell", ["-NoProfile", "-NonInteractive", "-Command"], "print(%r)" % os.pathsep.join(
            [self.pc.env["PATH"], *(str(self.pc.home / folder) for folder in ("AppData/Roaming/npm", ".local/bin"))]))
        said, faults = self.job()
        self.assertEqual([re.search(r"(\w+)\.cmd is still there", fault, re.IGNORECASE)[1] for fault in faults],
                         ["node", "npm"], said)


@unittest.skipIf(WINDOWS, "Windows' Python cannot pass for another system's")
class MacSignedOutTest(SignedOutTest):
    system = "darwin"


# A part of the installer that is never done: each run writes its file anew, and its row wants another.
RESTLESS = """
import time

from .. import report
from ..part import Part


class Restless(Part):
    name = "Restless"

    def install(self, run):
        report.line("wrote a file")
        (run.claude / "restless.txt").write_text(str(time.time_ns()))

    def rows(self, run):
        return [report.Row("A calm file", "calm", "restless", report.FAIL)]


PART = Restless()
"""


class FaultyTest(RunnerTest):
    def test_each_fault_is_named_and_stops_no_other(self):
        self.pc.put("installer/parts/restless.py", RESTLESS, under=self.pc.clone)
        self.pc.commit()  # so another commit is checked out than the one the job names
        self.pc.answer("claude", ["plugin", "install", "better-tui@rotemgrinhut"], "sys.exit('no network')")
        self.pc.off_path("claude")
        # As it starts, the clone's commit goes too, so that the job itself cannot do its last step.
        self.pc.answer("gh", ["--version"], "import pathlib\nheld = pathlib.Path(%r)\nheld.rename(held.with_name('gone'))\n"
                       "held.mkdir()\nsys.exit('a library is missing')" % str(self.pc.clone / ".git/objects"))
        if WINDOWS:
            self.pc.fake("choco")  # which leaves the image's ImageMagick there
            self.manager("winget", WINGET + 'if args[0] == "install" and command == "ruff":\n'
                         "    import os\n    folder = pathlib.Path(os.environ['LOCALAPPDATA'], 'Microsoft/WinGet/Packages/"
                         "astral-sh.ruff_Microsoft.Winget.Source_8wekyb3d8bbwe')\n    folder.mkdir(parents=True)\n"
                         "    move(command, bin, folder)\n")
            stays = "magick"
        else:
            if self.system == "darwin":
                self.manager("brew", BREW.replace("'uninstall': away", "'uninstall': print"))
            else:
                self.manager("sudo", SUDO.replace('"gh"', '"none"'))
            self.new_terminal(self.pc.env["PATH"])
            stays = "gh"
        said, faults = self.job()
        # Homebrew has a folder that every terminal looks in, so on macOS only the lead command is where none does.
        unfound = "lead on PATH" if self.system == "darwin" else "ruff"
        for told in (r"\b%s\S* is still there" % stays, "^Second install: same experience: A calm file: expected calm",
                     "^a new terminal does not find it: %s: " % unfound, r"changed \S.*restless\.txt$",
                     "did something: wrote a file$", "^the checkout is at .* the commit under test is ",
                     r"^gh --version ended with exit code 1$", "^Compare with the commit: CalledProcessError: ",
                     "^Second install: better-tui: .*no network$"):
            with self.subTest(told):
                self.assertEqual(len([fault for fault in faults if re.search(told, fault)]), 1, (faults, said))
        # The state file names it all the same, from just before the install.
        self.assertIn("\nTried by the setup, and failed: better-tui@rotemgrinhut\n", said)
        self.assertRegex(said, r"\nPlugins installed by the setup, with nobody signed in: (?!.*better-tui).*mattpocock-skills@")

    def test_a_file_that_is_missing_or_not_as_a_checkout_writes_it_is_a_fault(self):
        rules, gate = (self.pc.home / ".claude" / name for name in ("CLAUDE.md", "claude-setup-plugins/lead/hooks/hooks.json"))
        # As it starts, after the last install, each line of the first ends as this system's git does not write it.
        self.pc.answer("gh", ["--version"], "import pathlib\nfile = pathlib.Path(%r)\nheld = file.read_bytes()\n"
                       "lf = held.replace(b'\\r\\n', b'\\n')\n"
                       "file.write_bytes(lf if held != lf else lf.replace(b'\\n', b'\\r\\n'))\npathlib.Path(%r).unlink()" % (
                           str(rules), str(gate)))
        said, faults = self.job()
        self.assertEqual(sorted(faults), sorted(["%s is not the commit's" % rules, "%s is missing" % gate]), said)

    def test_an_installer_that_stops_half_way_ends_the_job_with_its_last_words(self):
        self.pc.put("install.py", "raise SystemExit('install.py: no projects folder')\n", under=self.pc.clone)
        said, faults = self.job()
        self.assertEqual(len(faults), 1, said)
        self.assertRegex(faults[0], "^First install: the installer did not get to its end.*\n.*no projects folder$")
        self.assertNotIn("Second install", said)


@unittest.skipIf(WINDOWS, "Windows' Python cannot pass for another system's")
class MacFaultyTest(FaultyTest):
    system = "darwin"


if __name__ == "__main__":
    unittest.main()
