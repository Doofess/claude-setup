"""The new installer's tools part (#526, spec #512) at its command line: the GitHub CLI, PowerShell 7 and ruff, from each
system's package manager. Every manager is a fake, and a vendor's release comes from a server of the test's own."""
import io
import json
import os
import subprocess
import sys
import tarfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import installer_vendor
from installer_harness import WINDOWS, InstallerTest
from installer_parts import tools as share

ROWS = {"GitHub CLI": "gh", "PowerShell 7": "pwsh", "ruff": "ruff"}
MANAGERS = ("winget", "brew", "apt-get", "apt", "dpkg", "sudo", "curl", "wget")


class ToolsTest(InstallerTest):
    PARTS = ("tools",)

    def setUp(self):
        super().setUp()
        for manager in MANAGERS:
            self.pc.fake(manager)

    def called(self):
        """The managers that got a call."""
        return [manager for manager in MANAGERS if self.pc.calls(manager)]

    def recorded(self):
        """The commands the state file has as the setup's installs."""
        state = json.loads((self.pc.home / ".claude/claude-setup-state.json").read_text("utf-8"))
        return state.get("parts", {}).get("tools", {}).get("installed", [])

    def statuses(self):
        return {row["name"]: row["status"] for row in self.pc.checked()["rows"] if row["name"] in ROWS}


class PresentTest(ToolsTest):
    def test_a_tool_already_there_is_left_alone(self):
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual((self.called(), self.recorded()), ([], []))
        for name, command in ROWS.items():
            row = self.pc.row(name)
            self.assertEqual((row["status"], row["expected"]), ("ok", command + " on PATH"))
            self.assertTrue(row["actual"].lower().startswith(str(self.pc.bin / command).lower()), row)
        before = self.pc.snapshot()
        self.assertEqual(self.pc.install().code, 0)
        self.assertUnchanged(before)

    def test_a_check_gets_no_missing_tool_and_writes_nothing(self):
        share.missing(self.pc, *share.COMMANDS)
        before = self.pc.snapshot()
        self.assertEqual(self.statuses(), dict.fromkeys(ROWS, "FAIL"))
        self.assertEqual([self.pc.row(name)["actual"] for name in ROWS], ["not found"] * 3)
        self.assertEqual(self.called(), [])
        self.assertUnchanged(before)


# Puts a package's command where the real winget does, which is on the PATH of no terminal that is open already.
WINGET = """
import os, pathlib, shutil
folder, command = {
    "GitHub.cli": ("ProgramFiles/GitHub CLI", "gh"),
    "Microsoft.PowerShell": ("ProgramFiles/PowerShell/7", "pwsh"),
    "astral-sh.ruff": ("LOCALAPPDATA/Microsoft/WinGet/Packages/"
                       "astral-sh.ruff_Microsoft.Winget.Source_8wekyb3d8bbwe", "ruff"),
}[args[args.index("--id") + 1]]
variable, _, folder = folder.partition("/")
folder = pathlib.Path(os.environ[variable], folder)
folder.mkdir(parents=True, exist_ok=True)
shutil.copy(pathlib.Path(%r, command + ".cmd"), folder)
"""


@unittest.skipUnless(WINDOWS, "winget is Windows' own")
class WingetTest(ToolsTest):
    PARTS = ("tools", "wiki")

    def setUp(self):
        super().setUp()
        self.pc.env["ProgramFiles"] = str(self.pc.home / "Program Files")
        self.pc.fake("winget", WINGET % str(share.store(self.pc)))

    def test_a_missing_tool_is_installed_and_found_in_the_same_run(self):
        share.missing(self.pc, "gh", "pwsh", "ruff")
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual([call[:4] for call in self.pc.calls("winget")], [
            ["install", "-e", "--id", package] for package in ("GitHub.cli", "Microsoft.PowerShell", "astral-sh.ruff")])
        for call in self.pc.calls("winget"):  # nothing may stop to ask, for a licence or a store account
            self.assertLessEqual({"--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"},
                                 {*call})
        # What shows Windows' permission prompt says so before it starts.
        self.assertRegex(ran.out, r"(?m)^    installing GitHub CLI with winget: Windows may ask for your permission$")
        self.assertRegex(ran.out, r"(?m)^    installing ruff with winget$")
        self.assertTrue((self.pc.projects / "notes/index.md").exists())  # cloned with the gh of this very run
        # The person's terminal was opened before the install: not on its PATH, and there all the same.
        self.assertEqual(ran.out.count("a new terminal finds it"), len(ROWS), ran.out)
        for name in ROWS:
            row = self.pc.row(name)
            self.assertEqual(row["status"], "kept", row)
            self.assertIn("a new terminal finds it", row["actual"])
        self.assertEqual(self.pc.row("agent-wiki")["status"], "ok")
        self.assertEqual((self.pc.install().code, len(self.pc.calls("winget"))), (0, 3))

    def test_one_tools_failure_costs_no_other_and_says_what_winget_said(self):
        share.missing(self.pc, "pwsh", "ruff")
        self.pc.answer("winget", ["install", "-e", "--id", "Microsoft.PowerShell"], "sys.exit(-1978335212)")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("  - Tools: PowerShell 7: winget install Microsoft.PowerShell ended with exit code 0x8a150014, "
                      "and there is no pwsh\n", ran.out)
        self.assertEqual(self.recorded(), ["pwsh", "ruff"])  # before each install, so one that failed or was cut off too
        self.assertEqual(self.statuses(), {"GitHub CLI": "ok", "PowerShell 7": "FAIL", "ruff": "kept"})
        self.assertIn("install.py", self.pc.row("PowerShell 7")["repair"])  # to run it again is the repair

    def test_a_package_winget_refuses_an_administrator_names_the_terminal_to_use(self):
        share.missing(self.pc, "ruff")
        self.pc.fake("winget", "sys.exit(-1978335107)")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertRegex(ran.out, r"(?m)^  - Tools: ruff: winget ran as administrator.* not opened as administrator$")

    def test_with_no_winget_the_row_names_where_it_comes_from(self):
        share.missing(self.pc, "gh", "winget")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("  - Tools: GitHub CLI: winget not found on PATH\n", ran.out)
        self.assertRegex(self.pc.row("GitHub CLI")["repair"], "App Installer.*Microsoft Store.*install.py")


# Another system than the one the test runs on, as the installer reads it. The first two are Python's own that look at the
# system as they are imported, and must find the real one.
SYSTEM = """import shutil, subprocess, platform, sys
sys.platform = %r
platform.freedesktop_os_release = lambda: %r
platform.machine = lambda: %r
"""


@unittest.skipIf(WINDOWS, "Homebrew runs on no Windows, whose Python cannot pass for another system's")
class HomebrewTest(ToolsTest):
    def setUp(self):
        super().setUp()
        self.pc.patch(SYSTEM % ("darwin", {}, "arm64"))
        self.pc.fake("brew", "import shutil\ncommand = {'powershell': 'pwsh'}.get(args[1], args[1])\n"
                     "shutil.copy(%r + command, %r)" % (str(share.store(self.pc)) + "/", str(self.pc.bin)))

    def test_a_missing_tool_is_installed(self):
        share.missing(self.pc, *share.COMMANDS)
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual(self.pc.calls("brew"), [["install", formula] for formula in ("gh", "powershell", "ruff")])
        self.assertEqual(self.called(), ["brew"])
        self.assertEqual(self.recorded(), ["gh", "pwsh", "ruff"])
        self.assertEqual(self.statuses(), dict.fromkeys(ROWS, "ok"))

    def test_with_no_homebrew_the_row_names_where_it_comes_from(self):
        share.missing(self.pc, "ruff", "brew")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("  - Tools: ruff: brew not found on PATH\n", ran.out)
        # It may be there, and only this terminal older than it.
        self.assertRegex(self.pc.row("ruff")["repair"], r"^install Homebrew \(https://brew\.sh\), or open a new terminal if "
                         r"it is installed, then run .*install\.py")

    def test_a_failed_install_fails_its_row(self):
        share.missing(self.pc, "ruff")
        self.pc.fake("brew", "sys.exit(1)")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("  - Tools: ruff: brew install ruff ended with exit code 1, and there is no ruff\n", ran.out)
        self.assertEqual(self.statuses()["ruff"], "FAIL")


UBUNTU = {"ID": "ubuntu", "ID_LIKE": "debian", "VERSION_ID": "26.04"}
DEBIAN = {"ID": "debian", "VERSION_ID": "13"}


@unittest.skipIf(WINDOWS, "apt runs on no Windows, whose Python cannot pass for another system's")
class LinuxTest(ToolsTest):
    def setUp(self):
        super().setUp()
        self.on(UBUNTU)

    def on(self, release, machine="x86_64"):
        self.pc.patch(SYSTEM % ("linux", release, machine))


class AptTest(LinuxTest):
    """What needs a password is the person's to run: the installer prints it whole, and goes on without it."""

    def setUp(self):
        super().setUp()
        self.pc.fake("dpkg", "print('amd64')")
        self.pc.fake("wget", "open(args[args.index('-O') + 1], 'w').close()")
        # As sudo, it takes a line for a file, and has apt put a package's command on the PC.
        self.written = self.pc.folder / "written"
        self.pc.fake("sudo", "import shutil\nif args[0] == 'tee':\n    open(%r, 'a').write(sys.stdin.read())\n"
                     "for package, command in (('gh', 'gh'), ('powershell', 'pwsh')):\n"
                     "    if args[:2] == ['apt-get', 'install'] and package in args:\n"
                     "        shutil.copy(%r + command, %r)" % (
                         str(self.written), str(share.store(self.pc)) + "/", str(self.pc.bin)))

    def command(self, name):
        """The command the tool's row has the person run, without the line before it."""
        said, _, command = self.pc.row(name)["repair"].partition("\n\n")
        self.assertRegex(said, "password.*install.py.*:$")
        return command

    def paste(self, command, shell="/bin/sh"):
        """The person runs it in their terminal, which has the system's own commands behind the fakes."""
        path = os.pathsep.join([self.pc.env["PATH"], "/usr/bin", "/bin"])
        return subprocess.run([shell, "-c", command], env={**self.pc.env, "PATH": path}, capture_output=True,
                              text=True, timeout=60, start_new_session=True)

    def assertGone(self, downloads):
        """The folder each of wget's calls put its file in is no longer there. Not judged by what is in the scratch PC's
        temp folder, as macOS's mktemp may use another."""
        self.assertTrue(downloads)
        for call in downloads:
            folder = Path(call[call.index("-O") + 1]).parent
            self.assertFalse(folder.exists(), folder)

    def test_what_it_prints_gets_both_tools_once_the_person_ran_it(self):
        share.missing(self.pc, "gh", "pwsh")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertEqual(self.called(), [])
        self.assertEqual(self.statuses(), {"GitHub CLI": "FAIL", "PowerShell 7": "FAIL", "ruff": "ok"})
        command = self.command("GitHub CLI")
        self.assertEqual(command, self.command("PowerShell 7"))
        self.assertEqual(ran.out.count(command), 1, ran.out)
        done = self.paste(command)
        self.assertEqual((done.returncode, done.stderr), (0, ""), done)
        self.assertEqual([call[-1] for call in self.pc.calls("wget")],
                         ["https://cli.github.com/packages/githubcli-archive-keyring.gpg",
                          "https://packages.microsoft.com/config/ubuntu/26.04/packages-microsoft-prod.deb"])
        self.assertEqual(self.written.read_text(), "deb [arch=amd64 signed-by=/etc/apt/keyrings/githubcli-archive-"
                         "keyring.gpg] https://cli.github.com/packages stable main\n")
        self.assertEqual([call[3:] for call in self.pc.calls("sudo") if call[:2] == ["apt-get", "install"]],
                         [["ca-certificates", "wget"], ["gh"], ["powershell"]])
        self.assertEqual(self.pc.install().code, 0)
        self.assertEqual(self.statuses(), dict.fromkeys(ROWS, "ok"))

    def test_the_run_it_names_after_is_one_that_goes_on_off_main(self):
        share.missing(self.pc, "gh")
        self.pc.git("switch", "-q", "-c", "other")
        for given in ("", " --any-checkout"):
            said = self.pc.checked(*given.split())["rows"]
            repair = next(row["repair"] for row in said if row["name"] == "GitHub CLI")
            self.assertIn('install.py"%s again:\n\n' % given, repair)

    def test_it_is_one_command_which_stops_at_the_first_fault(self):
        # Pasted as several, sudo's question for the password would take the next for its answer.
        share.missing(self.pc, "gh", "pwsh")
        command = self.command("GitHub CLI")
        self.pc.fake("wget", "sys.exit(4)")
        self.assertEqual(self.paste(command).returncode, 4)
        self.assertEqual(self.pc.calls("sudo")[-1][:2], ["apt-get", "install"])  # what the first download needs
        self.assertEqual(self.statuses()["GitHub CLI"], "FAIL")

    def test_a_fault_with_the_second_tool_leaves_the_first_on_the_pc(self):
        self.on({"ID": "debian"})  # testing has no VERSION_ID, and Microsoft no repository for it
        share.missing(self.pc, "gh", "pwsh")
        command = self.command("GitHub CLI")
        self.pc.fake("wget", "if 'microsoft' in args[-1]:\n    sys.exit(8)\nopen(args[args.index('-O') + 1], 'w').close()")
        self.assertEqual(self.paste(command).returncode, 8)
        self.assertEqual(self.statuses(), {"GitHub CLI": "ok", "PowerShell 7": "FAIL", "ruff": "ok"})

    def test_its_downloads_are_gone_however_it_ends(self):
        share.missing(self.pc, "gh", "pwsh")
        command = self.command("GitHub CLI")
        download = "\nopen(args[args.index('-O') + 1], 'w').close()"
        for ends, code, wget in (("well", 0, download),
                                 ("at the first download", 4, download + "\nsys.exit(4)"),
                                 ("at the second", 8, download + "\nif 'microsoft' in args[-1]:\n    sys.exit(8)")):
            for shell in ("/bin/sh", "/bin/bash"):
                with self.subTest(ends=ends, shell=shell):
                    self.pc.fake("wget", wget)
                    calls = len(self.pc.calls("wget"))
                    done = self.paste(command, shell)
                    self.assertEqual(done.returncode, code, done)
                    self.assertGone(self.pc.calls("wget")[calls:])

    def test_its_downloads_are_gone_when_the_person_stops_it(self):
        share.missing(self.pc, "gh", "pwsh")
        command = self.command("GitHub CLI")
        for stop in ("SIGINT", "SIGHUP"):  # Ctrl+C, and the terminal closed: each reaches all that runs in it
            self.pc.fake("wget", "import os, signal, time\nopen(args[args.index('-O') + 1], 'w').close()\n"
                         "os.killpg(0, signal.%s)\ntime.sleep(30)" % stop)
            for shell in ("/bin/sh", "/bin/bash"):
                with self.subTest(stop=stop, shell=shell):
                    calls = len(self.pc.calls("wget"))
                    self.assertNotEqual(self.paste(command, shell).returncode, 0)
                    self.assertEqual(len(self.pc.calls("wget")), calls + 1)  # it went no further
                    self.assertGone(self.pc.calls("wget")[calls:])

    def test_it_names_only_what_is_missing_for_the_debian_that_is_there(self):
        self.on(DEBIAN)
        share.missing(self.pc, "gh")
        self.assertNotIn("microsoft", self.command("GitHub CLI"))
        share.missing(self.pc, "pwsh")
        self.assertIn("https://packages.microsoft.com/config/debian/13/", self.command("PowerShell 7"))
        self.pc.bin.joinpath("gh").symlink_to(share.store(self.pc) / "gh")
        self.assertNotIn("cli.github.com", self.command("PowerShell 7"))

    def test_powershell_on_an_arm_ubuntu_is_said_to_have_no_package(self):
        self.on(UBUNTU, "aarch64")
        share.missing(self.pc, "gh", "pwsh")
        self.assertNotIn("powershell", self.command("GitHub CLI"))
        self.assertRegex(self.pc.row("PowerShell 7")["repair"], "no .*ARM.*https://learn.microsoft.com/")


class OtherLinuxTest(LinuxTest):
    def test_it_says_which_are_supported_and_installs_no_tool(self):
        for release in ({"ID": "fedora", "VERSION_ID": "43"}, {"ID": "linuxmint", "ID_LIKE": "ubuntu"}, {}):
            with self.subTest(release):
                self.on(release)
                self.assertRegex(self.pc.install().out, "(?m)^    only Ubuntu and Debian are supported")
        share.missing(self.pc, *share.COMMANDS)
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertEqual(self.called(), [])
        self.assertFalse((self.pc.home / ".local").exists())
        for name in ROWS:
            row = self.pc.row(name)
            self.assertEqual(row["status"], "FAIL")
            self.assertRegex(row["repair"], "only Ubuntu and Debian.*by hand")


class ReleaseTest(LinuxTest):
    """ruff, which apt has not, from its vendor's release: a server of the test's own, and the pins of what it serves."""

    RUFF = b"#!/bin/sh\necho ruff 0.17.1\n"

    def setUp(self):
        super().setUp()
        share.missing(self.pc, "ruff")
        self.file = self.pc.home / ".local/bin/ruff"
        vendor = installer_vendor.Vendor(self)
        self.served, self.asked = vendor.served, vendor.asked
        installer_vendor.repin(self.pc, "RUFF", {
            machine: vendor.serve("/ruff-%s.tar.gz" % machine, self.archive("ruff-%s/ruff" % machine))
            for machine in ("x86_64", "aarch64")})

    def archive(self, name):
        """A release as the vendor packs it, the command in a folder with other files."""
        packed = io.BytesIO()
        with tarfile.open(fileobj=packed, mode="w:gz") as tar:
            for path, data in ((os.path.dirname(name) + "/README.md", b"words"), (name, self.RUFF)):
                entry = tarfile.TarInfo(path)
                entry.size = len(data)
                tar.addfile(entry, io.BytesIO(data))
        return packed.getvalue()

    def test_it_goes_in_the_persons_own_folder_and_no_profile_is_edited(self):
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual(self.asked, ["/ruff-x86_64.tar.gz"])
        self.assertEqual(subprocess.run([self.file], capture_output=True).stdout, b"ruff 0.17.1\n")
        self.assertEqual({path.name for path in self.pc.home.iterdir()}, {".claude", ".local"})
        self.assertEqual([path.name for path in self.file.parent.iterdir()], ["ruff"])
        self.assertEqual(self.called(), [])
        row = self.pc.row("ruff")
        self.assertEqual((row["status"], row["actual"]), ("kept", "%s: not on PATH yet" % self.file))
        self.pc.env["PATH"] += os.pathsep + str(self.file.parent)  # as after the next login
        self.assertEqual(self.statuses()["ruff"], "ok")
        self.assertEqual((self.pc.install().code, len(self.asked)), (0, 1))

    def test_the_release_is_the_processors_own(self):
        self.on(DEBIAN, "aarch64")
        self.assertEqual((self.pc.install().code, self.asked), (0, ["/ruff-aarch64.tar.gz"]))

    def test_a_processor_with_no_pinned_release_is_named(self):
        self.on(UBUNTU, "riscv64")
        ran = self.pc.install()
        self.assertEqual((ran.code, self.asked), (1, []), ran)
        self.assertRegex(ran.out, r"(?m)^  - Tools: ruff: .*riscv64")

    def test_a_download_that_is_not_the_pinned_one_is_not_installed(self):
        path = "/ruff-x86_64.tar.gz"
        good, self.served[path] = self.served[path], self.archive("another/ruff")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertRegex(ran.out, r"(?m)^  - Tools: ruff: http://.*%s.* SHA-256 is [0-9a-f]{64}, not the pinned" % path)
        self.assertFalse(self.file.parent.exists())
        self.assertEqual(self.statuses()["ruff"], "FAIL")
        del self.served[path]
        self.assertRegex(self.pc.install().out, r"(?m)^  - Tools: ruff: http://.*%s: .*404" % path)
        self.served[path] = good
        self.assertEqual(self.pc.install().code, 0)

    def test_a_run_cut_off_before_the_file_could_run_is_repaired_by_the_next(self):
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(self.RUFF)
        self.assertEqual(self.pc.install().code, 0)
        self.assertTrue(os.access(self.file, os.X_OK))
