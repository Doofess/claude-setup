"""CI's real install, `.github/real_install.py` (#541, spec #512), at its command line: what it lets pass and what it fails,
on a scratch PC of tests/installer_harness.py that passes for a runner. The installer in it is the real one, with every
part, and what it calls are the harness's fakes; the real thing is the job's to show."""
import io
import os
import re
import subprocess
import sys
import tarfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import installer_gh
import installer_vendor
from installer_harness import EVERY_PART, ROOT, WINDOWS, InstallerTest, Ran
from installer_parts import terminals, tools

SCRIPT = ".github/real_install.py"
RUNNER = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"}
SIGNED_OUT = "sys.exit('To get started with GitHub CLI, please run:  gh auth login')"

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
WINGET = """
command = {"GitHub.cli": "gh", "Microsoft.PowerShell": "pwsh", "astral-sh.ruff": "ruff",
           "ImageMagick.ImageMagick": "magick"}[args[args.index("--id") + 1]]
{"install": back, "uninstall": away}[args[0]](command)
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
# The person's shell, which reads their login files or runs what they paste.
SHELL = """
import os
if args[0] == "-lc":
    print("a greeting of the person's")
    print(%r)
else:
    os.execv("/bin/sh", ["sh", *args])
"""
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
        self.pc.commit()
        self.page = self.pc.folder / "summary.md"
        self.pc.env.update(RUNNER, GITHUB_REPOSITORY="someone/notes", GITHUB_SHA=self.pc.git("rev-parse", "HEAD"),
                           GITHUB_STEP_SUMMARY=str(self.page))

    def windows(self):
        self.manager("winget", WINGET)
        self.manager("choco", "away('magick')")
        self.new_terminal(self.pc.env["PATH"])
        settings = self.pc.home / terminals.TERMINAL
        settings.unlink()
        self.pc.fake("wt", OPENED % (str(settings), terminals.TERMINAL_SETTINGS))

    def unix(self):
        self.pc.patch(SYSTEM % self.system)
        self.new_terminal(os.pathsep.join([str(self.pc.home / ".local/bin"), self.pc.env["PATH"]]))
        self.pc.env["SHELL"] = str(self.pc.bin / "bash")
        self.manager("sudo", SUDO)
        self.manager("brew", BREW)
        self.pc.fake("dpkg", "print('amd64')")
        self.pc.fake("mktemp", "print(%r)" % str(self.pc.tmp))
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

    def new_terminal(self, path):
        """Have a terminal opened from now on get this PATH."""
        if WINDOWS:
            self.pc.answer("powershell", ["-NoProfile", "-NonInteractive", "-Command"], "print(%r)" % path)
        else:
            self.pc.fake("bash", SHELL % path)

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
                         "win32": r"(?!.*magick).*pastel.*rembg, Playwright", "darwin": "none"}.get(self.system, "gh, pwsh"),
                     r"May fail: .*Repo commit identity: the name and email come from the account "):
            self.assertRegex(page, told)
        # What the person had to do in between: run the printed command on Ubuntu, open Windows Terminal on Windows.
        self.assertEqual("Wrong after the first install and right after the second: same experience: " in page,
                         self.system != "darwin", page)

    def test_a_named_failure_that_does_not_happen_is_a_fault(self):
        installer_gh.answer(self.pc)
        said, faults = self.job()
        self.assertEqual(len(faults), 3, said)
        for fault, named in zip(faults, ("same experience: Repo commit identity", "same experience: Wiki commit identity",
                                         "Wiki: the commit identity of this clone")):
            self.assertRegex(fault, "^%s no longer fails here.* MAY_FAIL of real_install.py$" % named)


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
            self.pc.fake("brew") if self.system == "darwin" else self.manager("sudo", SUDO.replace('"gh"', '"none"'))
            self.new_terminal(self.pc.env["PATH"])
            stays = "gh"
        said, faults = self.job()
        for told in (r"\b%s\S* is still there" % stays, "^Second install: same experience: A calm file: expected calm",
                     "^a new terminal does not find it: ruff: ", r"changed \S.*restless\.txt$",
                     "did something: wrote a file$", "^the checkout is at .* the commit under test is ",
                     r"^gh --version ended with exit code 1$", "^Compare with the commit: CalledProcessError: ",
                     "^Second install: better-tui: .*no network$"):
            with self.subTest(told):
                self.assertEqual(len([fault for fault in faults if re.search(told, fault)]), 1, (faults, said))
        # The state file names it all the same, from just before the install.
        self.assertIn("\nTried by the setup, and failed: better-tui@rotemgrinhut\n", said)
        self.assertRegex(said, r"\nPlugins installed by the setup, with nobody signed in: (?!.*better-tui).*mattpocock-skills@")

    def test_an_installer_that_stops_half_way_ends_the_job_with_its_last_words(self):
        self.pc.put("install.py", "raise SystemExit('install.py: no projects folder')\n", under=self.pc.clone)
        said, faults = self.job()
        self.assertEqual(len(faults), 1, said)
        self.assertRegex(faults[0], "^First install: the installer did not get to its end.*\n.*no projects folder$")
        self.assertNotIn("Second install", said)


if __name__ == "__main__":
    unittest.main()
