"""The designer's tools (#533, spec #512) at the new installer's command line: each found or installed, from the source and
into the folder install.ps1 has it, as the designer plugin's scripts look for it there. winget, npm, pip and node are fakes,
and a vendor's release comes from a server of the test's own."""
import io
import os
import shutil
import sys
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import installer_vendor
from installer_harness import WINDOWS, InstallerTest
from installer_parts import designer_tools as share
from installer_parts import tools as tools_share

# Puts a package's command where the real winget does.
WINGET = """
import os, pathlib, shutil
folder, command = {
    "linebender.resvg": ("LOCALAPPDATA/Microsoft/WinGet/Links", "resvg"),
    "ImageMagick.ImageMagick": ("ProgramFiles/ImageMagick-7.1.2-Q16-HDRI", "magick"),
    "Inkscape.Inkscape": ("ProgramFiles/Inkscape/bin", "inkscape.com"),
    "sharkdp.pastel": ("LOCALAPPDATA/Microsoft/WinGet/Packages/sharkdp.pastel_Microsoft.Winget.Source_8wekyb3d8bbwe/"
                       "pastel-v0.12.0-x86_64-pc-windows-msvc", "pastel"),
    "Python.Python.3.13": ("LOCALAPPDATA/Programs/Python/Launcher", "py"),
    # Its other installer, a zip, is what winget may take without the machine's scope (its manifest, 26.12.1).
    "OpenJS.NodeJS": ("ProgramFiles/nodejs" if "machine" in args else
                      "LOCALAPPDATA/Microsoft/WinGet/Packages/OpenJS.NodeJS_Microsoft.Winget.Source_8wekyb3d8bbwe/"
                      "node-v26.12.1-win-x64", "node"),
}[args[args.index("--id") + 1]]
variable, _, folder = folder.partition("/")
folder = pathlib.Path(os.environ[variable], folder)
if command == "py":
    (folder.parent / "Python313").mkdir(parents=True)
    if shutil.which("py"):
        sys.exit()
folder.mkdir(parents=True, exist_ok=True)
if command == "inkscape.com":
    (folder / command).write_text("a program")
else:
    store = pathlib.Path(%r)
    shutil.copy(store / (command + ".cmd"), folder)
    if command == "node":
        shutil.copy(store / "npm.cmd", folder)
"""


class ToolsBase(InstallerTest):
    PARTS = ("designer_tools",)
    NAMES = ("Python 3.13", "resvg", "ImageMagick 7", "Inkscape", "pastel", "Node", "svgo", "vtracer", "rembg",
             "Playwright")

    def rows(self):
        """The rows this part shows of its own: none where it is not on."""
        return [row for row in self.pc.checked()["rows"] if row["name"] in (*self.NAMES, "Photoshop")]

    def setUp(self):
        super().setUp()
        self.local = self.pc.home / "AppData/Local"
        self.pc.fake("winget", WINGET % str(tools_share.store(self.pc)))

    def installed(self, *args):
        """An install that went well."""
        ran = self.pc.install(*args)
        self.assertEqual(ran.code, 0, ran)
        return ran

    def assertRow(self, name, status, actual=""):
        row = self.pc.row(name)
        self.assertEqual(row["status"], status, row)
        self.assertIn(str(actual).lower(), row["actual"].lower())
        return row


@unittest.skipUnless(WINDOWS, "the designer is supported on Windows alone so far")
class WingetTest(ToolsBase):
    def test_a_missing_tool_is_installed_and_its_row_says_where(self):
        tools_share.missing(self.pc, "resvg")
        self.assertRow("resvg", "FAIL", "not found")
        self.installed()
        self.assertEqual(self.pc.calls("winget"), [[
            "install", "-e", "--id", "linebender.resvg", "--source", "winget", "--silent", "--accept-package-agreements",
            "--accept-source-agreements", "--disable-interactivity"]])
        self.assertRow("resvg", "kept", self.local / "Microsoft/WinGet/Links/resvg")

    def test_what_installs_for_every_user_says_first_that_windows_may_ask(self):
        inkscape = self.pc.home / "Program Files/Inkscape/bin/inkscape.com"
        tools_share.missing(self.pc, "magick", "pastel", "resvg")
        inkscape.unlink()
        for name in ("ImageMagick 7", "Inkscape", "pastel"):
            self.assertRow(name, "FAIL", "not found")
        ran = self.installed()
        scopes = {call[3]: call[call.index("--scope") + 1] if "--scope" in call else "" for call in self.pc.calls("winget")}
        self.assertEqual(scopes, {"linebender.resvg": "", "ImageMagick.ImageMagick": "machine",
                                  "Inkscape.Inkscape": "machine", "sharkdp.pastel": ""})
        # pastel's own package asks nothing, and the runtime of Microsoft's it needs does, where the PC lacks that.
        for name in ("ImageMagick 7", "Inkscape", "pastel"):
            self.assertIn("    installing %s with winget: Windows may ask for your permission\n" % name, ran.out)
        self.assertIn("    installing resvg with winget\n", ran.out)
        self.assertRow("ImageMagick 7", "kept", "ImageMagick-7.1.2-Q16-HDRI")
        self.assertRow("pastel", "kept", "pastel-v0.12.0-x86_64-pc-windows-msvc")
        # No terminal ever finds Inkscape by name, and the designer calls it by its full path.
        self.assertEqual(self.assertRow("Inkscape", "ok")["actual"], str(inkscape))

    def test_tools_already_there_are_left_alone(self):
        before = self.installed() and self.pc.snapshot()
        self.installed()
        self.assertUnchanged(before)
        self.assertEqual((self.pc.calls("winget"), self.pc.calls("npm")), ([], []))


@unittest.skipUnless(WINDOWS, "the designer is supported on Windows alone so far")
class NodeTest(ToolsBase):
    """Node, which brings the npm that svgo and Playwright come from, and runs both (the owner's K1, on #533)."""

    def test_a_pc_without_it_gets_it_and_what_needs_it_in_the_same_run(self):
        tools_share.missing(self.pc, "node", "npm", "svgo")
        shutil.rmtree(self.local / "designer-tools")
        self.assertRow("Node", "FAIL", "not found")
        ran = self.installed()
        self.assertEqual(self.pc.calls("winget"), [[
            "install", "-e", "--id", "OpenJS.NodeJS", "--scope", "machine", "--source", "winget", "--silent",
            "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"]])
        self.assertIn("    installing Node with winget: Windows may ask for your permission\n", ran.out)
        self.assertEqual([call[:2] for call in self.pc.calls("npm")], [["install", "-g"], ["install", "playwright"]])
        self.assertRow("Node", "kept", self.pc.home / "Program Files/nodejs/node")
        self.assertRow("svgo", "kept")
        self.assertRow("Playwright", "ok")
        self.installed()
        self.assertEqual((len(self.pc.calls("winget")), len(self.pc.calls("npm"))), (1, 2))

    def test_where_its_install_fails_what_needs_it_has_its_repair_and_the_next_run_gets_all(self):
        tools_share.missing(self.pc, "node", "npm", "svgo")
        self.pc.fake("winget", "sys.exit(1)")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        for failure in ("Node: winget install OpenJS.NodeJS ended with exit code 0x1, and there is no node",
                        "svgo: npm not found on PATH", "Playwright: node not found on PATH"):
            self.assertIn("  - Designer tools: %s\n" % failure, ran.out)
        repair = self.assertRow("Node", "FAIL", "not found")["repair"]
        self.assertRegex(repair, r"run .*install\.py")
        self.assertEqual(self.assertRow("svgo", "FAIL", "not found")["repair"], repair)
        self.assertEqual(self.assertRow("Playwright", "FAIL", "no Node")["repair"], repair)
        self.pc.fake("winget", WINGET % str(tools_share.store(self.pc)))
        self.installed()
        for name in ("Node", "svgo", "Playwright"):
            self.assertNotEqual(self.pc.row(name)["status"], "FAIL")

    def test_one_the_run_installs_and_cannot_find_sends_the_person_to_a_new_terminal(self):
        tools_share.missing(self.pc, "node", "npm", "svgo")
        self.pc.fake("winget")  # it goes well, and Node is where this terminal's PATH does not lead
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("  - Designer tools: Node: winget install OpenJS.NodeJS ended with exit code 0x0, and there is no "
                      "node\n", ran.out)
        for name in ("Node", "svgo", "Playwright"):
            self.assertRegex(self.assertRow(name, "FAIL")["repair"], r"^open a new terminal, then run .*install\.py\S* again$")
        for file in ("node.cmd", "npm.cmd"):  # the new terminal, whose PATH has it
            (tools_share.store(self.pc) / file).rename(self.pc.bin / file)
        self.installed()
        self.assertRow("Node", "ok")
        self.assertRow("svgo", "kept")

    def test_with_no_winget_all_three_rows_name_where_it_comes_from(self):
        tools_share.missing(self.pc, "node", "npm", "svgo", "winget")
        for name in ("Node", "svgo", "Playwright"):
            self.assertRegex(self.assertRow(name, "FAIL")["repair"], "App Installer.*Microsoft Store.*install.py")

    def test_one_there_without_npm_is_left_alone_and_npm_is_the_persons_to_add(self):
        tools_share.missing(self.pc, "npm", "svgo", "resvg")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertRow("Node", "ok", self.pc.bin / "node")
        self.assertNotIn("OpenJS.NodeJS", [word for call in self.pc.calls("winget") for word in call])
        self.assertIn("  - Designer tools: svgo: npm not found on PATH\n", ran.out)
        self.assertRegex(self.assertRow("svgo", "FAIL", "not found")["repair"],
                         r"npm.*https://nodejs\.org.*new terminal.*install\.py")
        self.assertRow("resvg", "kept")  # and the rest is installed all the same


@unittest.skipUnless(WINDOWS, "the designer is supported on Windows alone so far")
class NpmTest(ToolsBase):
    def test_svgo_comes_from_npm_in_its_own_folder(self):
        tools_share.missing(self.pc, "svgo")
        self.assertRow("svgo", "FAIL", "not found")
        self.installed()
        self.assertEqual(self.pc.calls("npm"), [["install", "-g", "svgo"]])
        self.assertRow("svgo", "kept", self.pc.home / "AppData/Roaming/npm/svgo.cmd")


@unittest.skipUnless(WINDOWS, "the designer is supported on Windows alone so far")
class PythonTest(ToolsBase):
    """rembg, and the Python 3.13 it runs under, which the scripts start as `py -3.13` and nothing else does."""

    PIP = ["-m", "pip", "install", "rembg[cpu,cli]"]

    def pips(self):
        return [call[-4:] for call in self.pc.calls("py") if "pip" in call]

    def test_both_are_there_in_the_same_run_on_a_pc_with_no_python_launcher(self):
        shutil.rmtree(share.python(self.pc))
        tools_share.missing(self.pc, "py")
        self.assertRow("Python 3.13", "FAIL", "not found")
        self.assertRow("rembg", "FAIL", "no Python 3.13")
        ran = self.installed()
        [call] = self.pc.calls("winget")
        # The switches in place of the package's own, whose PrependPath=1 would have `python` be 3.13 for everything.
        self.assertEqual(call, [
            "install", "-e", "--id", "Python.Python.3.13", "--scope", "user", "--source", "winget",
            "--override", "/quiet InstallAllUsers=0 PrependPath=0", "--accept-package-agreements",
            "--accept-source-agreements", "--disable-interactivity"])
        # Its launcher is for every user, whatever the scope (Python's documentation).
        self.assertIn("    installing Python 3.13 with winget: Windows may ask for your permission\n", ran.out)
        self.assertEqual(self.pips(), [self.PIP])
        self.assertRow("Python 3.13", "kept", self.local / "Programs/Python/Launcher/py")
        self.assertRow("rembg", "ok", "2.0.88")
        self.installed()
        self.assertEqual((len(self.pc.calls("winget")), len(self.pips())), (1, 1))

    def test_a_launcher_of_other_pythons_alone_is_not_enough_and_a_check_installs_none(self):
        shutil.rmtree(share.python(self.pc))
        before = self.pc.snapshot()
        self.assertEqual(self.assertRow("Python 3.13", "FAIL", "not found")["expected"], "py -3.13 on PATH")
        self.assertUnchanged(before)
        self.installed()
        self.assertRow("Python 3.13", "ok", self.pc.bin / "py")

    def test_without_rembg_only_that_is_installed(self):
        shutil.rmtree(share.python(self.pc) / "Lib")
        self.assertRow("Python 3.13", "ok")
        self.assertRow("rembg", "FAIL", "not found")
        self.installed()
        self.assertEqual((self.pc.calls("winget"), self.pips()), ([], [self.PIP]))
        self.assertRow("rembg", "ok", "2.0.88")

    def test_a_failure_of_pips_is_reported_and_the_next_run_repairs_it(self):
        shutil.rmtree(share.python(self.pc) / "Lib")
        self.pc.answer("py", ["-3.13", "-P", "-m"], "sys.exit(1)")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("  - Designer tools: rembg: pip install rembg[cpu,cli] ended with exit code 1, and the "
                      "check says: not found\n", ran.out)
        self.assertIn("install.py", self.assertRow("rembg", "FAIL", "not found")["repair"])
        self.pc.answer("py", ["-3.13", "-P", "-m"], share.PY)
        self.installed()
        self.assertRow("rembg", "ok")

    def test_with_no_winget_both_rows_name_where_it_comes_from(self):
        shutil.rmtree(share.python(self.pc))
        tools_share.missing(self.pc, "winget")
        self.assertEqual(self.pc.install().code, 1)
        self.assertEqual(self.pips(), [])
        for name in ("Python 3.13", "rembg"):
            self.assertRegex(self.assertRow(name, "FAIL")["repair"], "App Installer.*Microsoft Store.*install.py")


@unittest.skipUnless(WINDOWS, "the designer is supported on Windows alone so far")
class PlaywrightTest(ToolsBase):
    """Playwright in designer-tools, where capture.js loads it from, and the Chromium it starts."""

    NPM = [["install", "playwright", "--no-audit", "--no-fund"]]

    def setUp(self):
        super().setUp()
        self.folder = self.local / "designer-tools"
        self.chromium = share.chromium(self.pc)

    def browsers(self):
        """The calls that download a browser, each without the path of Playwright's own command."""
        return [call[1:] for call in self.pc.calls("node") if call[0] != "-e" and call[-1] != "--dry-run"]

    def test_a_missing_one_goes_in_the_designers_folder_with_its_browser(self):
        shutil.rmtree(self.folder)
        shutil.rmtree(self.chromium.parent)
        self.pc.put("package.json", "{}")  # npm installs into the nearest folder above that has one
        self.assertRow("Playwright", "FAIL", "not found")
        self.installed()
        self.assertEqual((self.pc.calls("npm"), self.browsers()), (self.NPM, [["install", "chromium"]]))
        self.assertTrue((self.folder / "node_modules/playwright/package.json").exists())
        self.assertFalse((self.pc.home / "node_modules").exists())
        self.assertEqual(self.assertRow("Playwright", "ok", self.chromium)["expected"],
                         r"playwright in ~/AppData/Local/designer-tools, and its Chromium")
        before = self.pc.snapshot()
        self.installed()
        self.assertUnchanged(before)

    def test_one_without_its_browser_gets_that_alone(self):
        self.pc.put("package.json", '{"name": "mine"}', under=self.folder)
        self.chromium.unlink()
        self.assertRow("Playwright", "FAIL", "no Chromium")
        self.installed()
        self.assertEqual((self.pc.calls("npm"), self.browsers()), ([], [["install", "chromium"]]))
        self.assertEqual((self.folder / "package.json").read_text(), '{"name": "mine"}')
        self.assertRow("Playwright", "ok")

    def test_a_browser_without_the_one_that_shows_no_window_is_not_whole(self):
        # The capture script starts that one, and Playwright names the other's file alone.
        shutil.rmtree(share.headless(self.pc))
        self.assertRow("Playwright", "FAIL", "no Chromium")
        self.installed()
        self.assertEqual((self.pc.calls("npm"), self.browsers()), ([], [["install", "chromium"]]))
        self.assertRow("Playwright", "ok")

    def test_a_download_that_ends_badly_is_no_success_whatever_is_there(self):
        self.chromium.unlink()
        cli = str(self.folder / "node_modules/playwright/cli.js")
        self.pc.answer("node", [cli, "install", "chromium"], share.NODE + "sys.exit(1 if len(args) == 3 else 0)\n")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("  - Designer tools: Playwright: playwright install chromium ended with exit code 1\n", ran.out)

    def test_one_npm_left_half_there_is_installed_again(self):
        shutil.rmtree(self.folder / "node_modules/playwright-core")
        self.assertRow("Playwright", "FAIL", "does not load")
        self.installed()
        self.assertEqual((self.pc.calls("npm"), self.browsers()), (self.NPM, []))
        self.assertRow("Playwright", "ok")

    def test_a_failed_download_is_reported_and_the_next_run_repairs_it(self):
        self.chromium.unlink()
        cli = str(self.folder / "node_modules/playwright/cli.js")
        self.pc.answer("node", [cli, "install", "chromium"], "if len(args) == 3:\n    sys.exit(1)\n" + share.NODE)
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertIn("  - Designer tools: Playwright: playwright install chromium ended with exit code 1\n", ran.out)
        self.pc.answer("node", [cli, "install", "chromium"], share.NODE)
        self.installed()


@unittest.skipUnless(WINDOWS, "the designer is supported on Windows alone so far")
class PhotoshopTest(ToolsBase):
    """Photoshop's row: the newest one whose program is there, which is the one the designer's script drives."""

    def exe(self, year):
        return self.pc.put("Program Files/Adobe/Adobe Photoshop %s/Photoshop.exe" % year, "a program")

    def test_a_pc_without_it_passes_and_nothing_is_installed(self):
        row = self.assertRow("Photoshop", "kept", "not installed")
        self.assertNotIn("repair", row)
        self.installed()
        self.assertEqual((self.pc.calls("winget"), self.pc.calls("npm")), ([], []))

    def test_the_newest_with_its_program_there_is_the_one_named(self):
        share.photoshop(self.pc, 90, '"%s" /Automation' % self.exe("CS2"))
        self.assertRow("Photoshop", "ok", "Photoshop.Application.90")
        share.photoshop(self.pc, 210, "%s /Automation" % self.exe("2027"))
        self.assertRow("Photoshop", "ok", "Photoshop.Application.210")
        gone = self.exe("2028")
        share.photoshop(self.pc, 220, gone)
        gone.unlink()  # as uninstalling one of two leaves the registry
        self.assertRow("Photoshop", "ok", "Photoshop.Application.210")

    def test_one_of_32_bits_is_found(self):
        share.photoshop(self.pc, 120, self.exe("CS5"), under=r"WOW6432Node\CLSID")
        self.assertRow("Photoshop", "ok", "Photoshop.Application.120")

    def test_a_registry_that_cannot_be_read_fails_nothing(self):
        self.pc.answer("reg", ["query", "HKCR"], "sys.exit('ERROR: Access is denied.')")
        self.assertRow("Photoshop", "kept", "unreadable: ")


@unittest.skipUnless(WINDOWS, "the designer is supported on Windows alone so far")
class VtracerTest(ToolsBase):
    """vtracer, which has no package, from its vendor's release into the folder the old installer keeps it in."""

    PARTS = ("designer_tools", "lead")  # the lead part's file has the registry that holds the person's Path
    ZIP = "/vtracer.zip"

    def setUp(self):
        super().setUp()
        self.file = self.local / "designer-tools/bin/vtracer.exe"
        self.vendor = installer_vendor.Vendor(self)
        installer_vendor.repin(self.pc, "VTRACER", {"AMD64": self.vendor.serve(self.ZIP, self.packed(b"vtracer 1.0.0"))})
        self.pc.env["PROCESSOR_ARCHITECTURE"] = "AMD64"
        tools_share.missing(self.pc, "vtracer")

    def packed(self, program):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("vtracer.exe", program)
        return data.getvalue()

    def on_users_path(self):
        """How often the person's Path has the tool's folder."""
        path = self.pc.folder / "user-path"
        return path.read_text("utf-8").split(";").count(str(self.file.parent)) if path.exists() else 0

    def test_a_missing_one_goes_in_its_folder_which_goes_on_path(self):
        self.assertRow("vtracer", "FAIL", "not found")
        self.installed()
        self.assertEqual(self.file.read_bytes(), b"vtracer 1.0.0")
        self.assertEqual([path.name for path in self.file.parent.iterdir()], ["vtracer.exe"])
        self.assertEqual(self.on_users_path(), 1)
        self.assertRow("vtracer", "kept", self.file)
        before = self.pc.snapshot()
        self.installed()
        self.assertUnchanged(before)
        self.assertEqual((self.vendor.asked, self.on_users_path()), ([self.ZIP], 1))

    def test_one_in_its_folder_already_is_left_alone(self):
        self.pc.put("bin/vtracer.exe", "an older one", under=self.local / "designer-tools")
        self.installed()
        self.assertEqual((self.file.read_text(), self.vendor.asked), ("an older one", []))
        # A run cut off after the file was written had not come to this yet.
        self.assertEqual(self.on_users_path(), 1)

    def test_one_the_person_has_elsewhere_is_left_alone(self):
        (tools_share.store(self.pc) / "vtracer.cmd").rename(self.pc.bin / "vtracer.cmd")
        self.installed()
        self.assertFalse(self.file.parent.exists())
        self.assertEqual((self.vendor.asked, self.on_users_path()), ([], 0))
        self.assertRow("vtracer", "ok", self.pc.bin / "vtracer")

    def test_a_download_that_is_not_the_pinned_one_is_not_installed(self):
        self.vendor.served[self.ZIP] = self.packed(b"another")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertRegex(ran.out, r"(?m)^  - Designer tools: vtracer: http://.*%s was not installed, as its SHA-256" % self.ZIP)
        self.assertFalse(self.file.parent.exists())
        self.assertEqual(self.on_users_path(), 0)
        self.assertRow("vtracer", "FAIL", "not found")


@unittest.skipUnless(WINDOWS, "the designer is supported on Windows alone so far")
class EveryToolTest(ToolsBase):
    def setUp(self):
        super().setUp()
        nowhere = ("http://127.0.0.1:9/vtracer.zip", "0" * 64)  # no test downloads the real one
        installer_vendor.repin(self.pc, "VTRACER", {"AMD64": nowhere})
        self.pc.env["PROCESSOR_ARCHITECTURE"] = "AMD64"
        tools_share.missing(self.pc, *share.COMMANDS, "py", "node", "npm")
        (self.pc.home / "Program Files/Inkscape/bin/inkscape.com").unlink()
        for folder in (share.python(self.pc), self.local / "designer-tools", self.local / "ms-playwright"):
            shutil.rmtree(folder)

    def test_a_check_of_a_pc_with_none_names_each_ones_repair_and_changes_nothing(self):
        before = self.pc.snapshot()
        for name in self.NAMES:
            self.assertRegex(self.assertRow(name, "FAIL")["repair"], r"install\.py", name)
        self.assertRow("Photoshop", "kept", "not installed")
        self.assertUnchanged(before)
        self.assertEqual((self.pc.calls("winget"), self.pc.calls("npm")), ([], []))

    def test_a_pc_whose_designer_was_not_chosen_gets_none_and_no_row(self):
        self.pc.choose(designer=False)
        ran = self.installed()
        self.assertEqual(self.rows(), [])
        self.assertNotIn("Designer tools", ran.out)
        self.assertEqual((self.pc.calls("winget"), self.pc.calls("npm")), ([], []))

    def test_one_that_fails_costs_no_other(self):
        self.pc.fake("winget", "sys.exit(1)")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        for name in self.NAMES:
            self.assertIn("  - Designer tools: %s: " % name, ran.out)
        self.assertNotIn("Traceback", ran.out + ran.err)


@unittest.skipIf(WINDOWS, "the designer is supported there")
class OffWindowsTest(ToolsBase):
    PARTS = ("designer", "designer_tools", "lead")

    def test_nothing_is_installed_or_said_beyond_that_the_designer_is_not_supported(self):
        ran = self.installed()
        [line] = [line for line in ran.out.splitlines() if "designer" in line.lower() and not line.startswith("==>")]
        self.assertIn("not supported on this system yet", line)
        self.assertNotIn("Designer tools", ran.out)
        self.assertEqual(self.rows(), [])
        for command in ("winget", "npm", "node", "py", "reg"):
            self.assertEqual(self.pc.calls(command), [], command)
        self.assertFalse((self.pc.home / ".local/bin/vtracer").exists())


if __name__ == "__main__":
    unittest.main()
