"""The programs the designer plugin's scripts and skills run, where the person chose the designer: each from the source and in
the folder install.ps1 has it, as the scripts look for it there, and the Node two of them need, which that one left to the
person. One that is there already is left alone."""
import os
import re
import shutil
from pathlib import Path

from .. import commands, designer, jsonfile, on_path, releases, report, shells, tools
from ..part import Part
from ..report import FAIL, KEPT, OK, Row
from ..tools import Npm, Release, Tool, Winget


def commands_folder():
    """vtracer's folder. install.ps1 has the lead and designer commands there too, which are not this part's."""
    return designer.tools() / "bin"


# PrependPath=0, as the package's own switches would have `python` be 3.13 for every program on the PC. Its launcher, which
# starts it, is one for all users by default, and that asks.
PYTHON = Tool("Python 3.13", "py", version="-3.13", windows=Winget(
    "Python.Python.3.13", ("LOCALAPPDATA", "Programs/Python/Launcher"), scope="user", asks=True,
    switches="/quiet InstallAllUsers=0 PrependPath=0"))
TOOLS = (
    PYTHON,
    # winget links it in Links where Windows lets it make a link, and else leaves it in the package's own folder.
    Tool("resvg", "resvg", windows=Winget("linebender.resvg", ("LOCALAPPDATA", "Microsoft/WinGet/Links"),
                                          ("LOCALAPPDATA", "Microsoft/WinGet/Packages/linebender.resvg_*"))),
    # The next two install for every user or not at all. Why no other package of ImageMagick's: a second id would put a
    # second copy beside the first.
    Tool("ImageMagick 7", "magick", windows=Winget("ImageMagick.ImageMagick", ("ProgramFiles", "ImageMagick-7*"),
                                                   scope="machine", asks=True)),
    # inkscape.com, not .exe: PowerShell waits for it. Its installer puts it on no PATH.
    Tool("Inkscape", "inkscape.com", windows=Winget("Inkscape.Inkscape", ("ProgramFiles", "Inkscape/bin"),
                                                    scope="machine", asks=True), by_path=True),
    # In a folder named after its version. It needs Microsoft's Visual C++ runtime, which asks where winget has to add it.
    Tool("pastel", "pastel", windows=Winget("sharkdp.pastel", ("LOCALAPPDATA", "Microsoft/WinGet/Packages/sharkdp.pastel_*/*"),
                                            asks=True)),
    tools.NODE,  # before svgo, and Playwright, which is no Tool and so comes after them all
    Tool("svgo", "svgo", windows=Npm("svgo")),
    Tool("vtracer", "vtracer", windows=Release(releases.VTRACER, commands_folder)),  # winget and npm have no such command
)


class Rembg:
    """rembg, which cuts a picture's background out, with its command line and its runtime for a processor. The first cut
    downloads its model (928 MB), so no install does."""

    name = "rembg"
    PACKAGE = "rembg[cpu,cli]"

    def expected(self, run):
        return "rembg under py -3.13"

    def look(self, run):
        """Whether it is there, that in words, and what puts it right where a run of the installer does not. Only reads."""
        py = tools.find(run, PYTHON)[0]
        if not py:
            return False, "no Python 3.13", PYTHON.route.repair(run, [PYTHON])
        # Why not `pip show`, which says the same: it takes three times as long.
        done = commands.run(py, PYTHON.version, "-B", "-P", "-c", "import importlib.metadata as installed; "
                            "print(installed.version('rembg'))", env=tools.NO_NEW_PYTHON, timeout=60)
        return (False, "not found", "") if done.returncode else (True, "rembg " + done.stdout.decode().strip(), "")

    def install(self, run):
        """Get it, and say how that went."""
        py = tools.find(run, PYTHON)[0]
        if not py:
            raise commands.CommandFailed("no Python 3.13 to install it under")
        report.line("installing rembg with pip")
        done = commands.run(py, PYTHON.version, "-P", "-m", "pip", "install", self.PACKAGE, live=True, timeout=tools.HOUR)
        return "pip install %s ended with exit code %d" % (self.PACKAGE, done.returncode)


class Playwright:
    """Playwright in the designer's own folder, where the capture script loads it from, and the Chromium it starts, in the
    cache every Playwright on the PC shares."""

    name = "Playwright"

    @property
    def folder(self):
        return designer.tools() / "node_modules/playwright"

    def expected(self, run):
        return "playwright in %s, and its Chromium" % run.show(designer.tools())

    def loaded(self):
        """This Playwright's version, the file of its Chromium, and which of the paths that needs are missing; None where it
        does not load. Why not that file alone: the capture script shows no window, and Playwright has a second Chromium
        for that, which only its own install command names."""
        done = commands.run("node", "-e", "const folder = process.argv[1]; console.log(require(folder + '/package.json')"
                            ".version); console.log(require(folder).chromium.executablePath())", self.folder, timeout=60)
        plan = commands.run("node", *self.chromium_command(), "--dry-run", timeout=60)
        if done.returncode or plan.returncode:
            return None
        version, chromium = done.stdout.decode("utf-8").splitlines()
        needed = [chromium, *re.findall(r"^ +Install location: +(.+?)\r*$", plan.stdout.decode("utf-8"), re.MULTILINE)]
        return version, chromium, [path for path in needed if not Path(path).exists()]

    def chromium_command(self):
        """Playwright's own command, as npx would run it: npx fetches another Playwright where it finds none here."""
        return self.folder / "cli.js", "install", "chromium"

    def look(self, run):
        if not shutil.which("node"):
            return False, "no Node to run it", tools.NODE.route.repair(run, [tools.NODE])
        repair = tools.Npm("playwright").repair(run, [])
        if not self.folder.is_dir():
            return False, "not found", repair
        loaded = self.loaded()
        if not loaded:
            return False, "there, and does not load", repair
        version, chromium, missing = loaded
        if missing:
            return False, "%s, no Chromium: %s is missing" % (version, missing[0]), ""
        return True, "%s, with %s" % (version, chromium), ""

    def install(self, run):
        loaded = self.loaded()
        if not loaded:  # not there, or left half there by a run that was cut off
            package = designer.tools() / "package.json"
            if not package.exists():  # without one npm installs in a folder further up that has one
                run.write(package, jsonfile.text({"name": "designer-tools", "private": True}).encode("ascii"))
            report.line("installing Playwright with npm")
            done = commands.run("npm", "install", "playwright", "--no-audit", "--no-fund", cwd=designer.tools(), live=True,
                                timeout=tools.HOUR)
            if done.returncode:
                return "npm install playwright ended with exit code %d" % done.returncode
            loaded = self.loaded()
        if not loaded or not loaded[2]:
            return "npm installed Playwright"
        report.line("downloading Playwright's Chromium")
        done = commands.run("node", *self.chromium_command(), cwd=designer.tools(), live=True, timeout=tools.HOUR)
        said = "playwright install chromium ended with exit code %d" % done.returncode
        if done.returncode:  # one of its downloads may have failed with the others there
            raise commands.CommandFailed(said)
        return said


# What no name on PATH finds.
PACKAGES = (Rembg(), Playwright())


def photoshop():
    """The registry's name for the newest Photoshop whose program is there, or None: by the rule of the designer's own
    PsCom.ps1, which starts it by that name. Uninstalling one of two can leave the other's name with no program."""
    said, error = shells.reg_query("HKCR", "/f", "Photoshop.Application.", "/k")
    if error:
        raise commands.CommandFailed("reg query HKCR: %s" % error)
    names = re.findall(r"^HKEY_CLASSES_ROOT\\(Photoshop\.Application\.\d+)\r*$", said, re.MULTILINE | re.IGNORECASE)
    for name in sorted(names, key=lambda name: int(name.rpartition(".")[2]), reverse=True):
        number = default_value(name + r"\CLSID")
        server = number and (default_value(r"CLSID\%s\LocalServer32" % number)
                             or default_value(r"WOW6432Node\CLSID\%s\LocalServer32" % number))
        # Its program's path, in quotes or not, with switches after it or not.
        program = re.match(r'\s*"([^"]+)"|(.*?)(?:\s+/|\s*$)', server)
        if Path(program[1] or program[2]).is_file():
            return name
    return None


def default_value(key):
    said, _ = shells.reg_query("HKCR\\" + key, "/ve")
    # Its name there is in Windows' own language.
    found = re.search(r"^ +\S.*? +REG_(?:EXPAND_)?SZ {4}(.*?)\r*$", said, re.MULTILINE)
    return os.path.expandvars(found[1]) if found else ""


class DesignerTools(Part):
    name = "Designer tools"
    order = 85  # after the designer's own part: these downloads are long, and one cut off costs nothing else
    options = (designer.OPTION,)

    def on(self, run):
        # Off Windows the designer's part says that it is not supported there, once for both.
        return designer.SUPPORTED and run.choices[designer.OPTION.key]

    def install(self, run):
        tools.install(run, self, TOOLS)
        # Whoever put it there, and on every run: one cut off right after the download had not come to this.
        if (commands_folder() / "vtracer.exe").is_file():
            with run.step(self, "vtracer's folder on your Path"):
                on_path.put_on_users_path(run, commands_folder())
        for package in PACKAGES:
            with run.step(self, package.name):
                if not package.look(run)[0]:
                    tools.record(run, self, package.name)
                    said = package.install(run)
                    there, found, _ = package.look(run)
                    if not there:
                        raise commands.CommandFailed("%s, and the check says: %s" % (said, found))

    def rows(self, run):
        return [*tools.rows(run, TOOLS), *(self.package_row(run, package) for package in PACKAGES), self.photoshop_row()]

    def photoshop_row(self):
        """Photoshop is the person's own to buy and install, so its row fails nothing."""
        try:
            found = photoshop()
        except commands.CommandFailed as failed:
            found, said = None, "unreadable: %s" % failed
        else:
            said = found or "not installed"
        return Row("Photoshop", "the newest one, if you have it", said, OK if found else KEPT)

    def package_row(self, run, package):
        try:
            there, said, repair = package.look(run)
        except commands.CommandFailed as failed:
            there, said, repair = False, "unreadable: %s" % failed, ""
        return Row(package.name, package.expected(run), said, OK if there else FAIL, repair)


PART = DesignerTools()
