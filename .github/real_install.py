"""CI's real install (#541, spec #512): puts the commit under test on this machine with no fakes, as a person would, and
fails where that does not end right. It takes no argument, needs no secret and is run by the install job of
workflows/ci.yml; tests/test_real_install.py runs it on a scratch PC.

1. Takes away the tools the runner's image has and the setup installs, so that each is really installed, and has the
   terminal find no claude, as on a new PC.
2. Installs, which has to do all that needs claude, then does what the installer prints for the person to do, and opens a
   new terminal.
3. Installs again. Only the failures named in MAY_FAIL are let through; any other is a fault.
4. Installs once more, which must change nothing.
5. Compares what is installed with the commit, and starts the tools.

A fault stops nothing that can still go on: they are all listed at the end, and any one fails the job.
"""
import codecs
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
SETUP = HOME / ".claude"
WINDOWS = sys.platform == "win32"
PROJECTS, SYNCED = HOME / "dev", HOME / "Synced"

# What fails on a machine nobody is signed in on, by how the failure starts, each with its reason. Anything else that
# fails is a fault, and so is one of these that no longer fails: a list that is not true hides the next fault.
NO_ACCOUNT = "the name and email come from the account the GitHub CLI is signed in to, and this machine has none"
MAY_FAIL = {
    "same experience: Repo commit identity: ": NO_ACCOUNT,
    "same experience: Wiki commit identity: ": NO_ACCOUNT,
    "Wiki: the commit identity of this clone: ": NO_ACCOUNT,
}
# What a row says of a command that a terminal opened from now on finds, so in a new terminal none may say it.
LATER = ("a new terminal finds it", "in a new terminal", "after your next login", "not on PATH yet")
UNSUPPORTED = "the designer is not supported on this system yet"
ADD_LINE = "add this line to "  # how a row's repair starts that has the person edit a login file: its name and the line follow
TOOL_ROW = (" on PATH", " in its own folder")  # how what a tool's row expects ends

# What the images bring of the tools the setup installs: the commands that take them away, then the commands to be gone.
WINGET = ("winget", "uninstall", "-e", "--silent", "--accept-source-agreements", "--disable-interactivity", "--id")
# Node is nodejs.org's own installer's there, so its product code takes it away. Why not winget: which of its Node packages
# it takes that one for depends on the image's version.
NO_NODE = ("powershell", "-NoProfile", "-NonInteractive", "-Command",
           (r"Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' | "
            "Where-Object DisplayName -eq 'Node.js' | ForEach-Object { 'msiexec ended with exit code ' + (Start-Process "
            "msiexec.exe -Wait -PassThru -ArgumentList '/x', $_.PSChildName, '/qn', '/norestart').ExitCode }"))
# The rows of what has to come in the one run that installs Node, by the owner's decision on #533.
WITH_NODE = ("Node", "svgo", "Playwright")
# The rows of what needs claude, which has to come in the first install, by the owner's decision on #524 (V2). Why the
# version's is judged by what it read and not by its status: on Ubuntu it rightly fails until the person's part, as no
# terminal finds claude before.
VERSION = "Claude Code version"
VERSION_READ = re.compile(r"\d+\.\d+\.\d+, native\b")
WITH_CLAUDE = (VERSION, "Matt Pocock plugin", "better-tui",
               *(("logo-design plugin", "frontend-design plugin") if WINDOWS else ()))
IMAGES_OWN = {
    # imagemagick is a name alone at Chocolatey, whose program is imagemagick.app's.
    "win32": ([(*WINGET, "GitHub.cli"), (*WINGET, "Microsoft.PowerShell"),
               ("choco", "uninstall", "imagemagick", "imagemagick.app", "-y"), NO_NODE],
              ("gh", "pwsh", "ruff", "magick", "node", "npm")),
    # PowerShell is no package on every image: some have it unpacked in /opt.
    "linux": ([*(("sudo", "apt-get", "purge", "-y", package) for package in (
                  "gh", "powershell", "packages-microsoft-prod")),
               ("sudo", "rm", "-rf", "/opt/microsoft/powershell", "/usr/bin/pwsh")], ("gh", "pwsh", "ruff")),
    "darwin": ([("brew", "uninstall", "gh"),
                ("sudo", "rm", "-rf", "/usr/local/microsoft/powershell", "/usr/local/bin/pwsh",
                 "/usr/local/bin/powershell")], ("gh", "pwsh", "ruff")),
}[sys.platform]
# How each installed tool shows that it starts.
STARTS = [(command, "--version") for command in ("gh", "pwsh", "ruff")]
if WINDOWS:
    STARTS += [*((command, "--version") for command in ("resvg", "magick", "pastel", "node", "svgo", "vtracer")),
               ("py", "-3.13", "-c", "import rembg")]
# The commit's files, and where in ~/.claude the setup puts them.
COPIES = {"global/CLAUDE.md": "CLAUDE.md", "skills": "skills", "workflows": "workflows",
          "plugins/lead": "claude-setup-plugins/lead",
          **({"plugins/designer": "claude-setup-plugins/designer"} if WINDOWS else {})}


class Stop(Exception):
    """A fault after which nothing more can be told."""


class Job:
    def __init__(self):
        self.path = os.environ["PATH"]  # of the terminal the person has open
        self.faults, self.told, self.failed = [], [], set()
        self.rows = []  # of the check after the second install

    # ---- What it says ----
    def fault(self, text):
        self.faults.append(text)
        print("::error::" + text.replace("%", "%25").replace("\r", "").replace("\n", "%0A"), flush=True)

    def tell(self, text):
        """A line for the end of the log and for the run's own page."""
        self.told.append(text)
        print(text, flush=True)

    @contextlib.contextmanager
    def group(self, title):
        started = time.monotonic()
        print("::group::" + title, flush=True)
        try:
            yield
        finally:
            print("::endgroup::", flush=True)
            self.tell("%s: %.1f minutes" % (title, (time.monotonic() - started) / 60))

    # ---- What it runs ----
    def run(self, *command, json_apart=False):
        """The command in the person's terminal, with nobody at it: its exit code and output, which the log has as it
        comes. With json_apart the output is its stdout alone, and the log has the rest."""
        command = [str(part) for part in command]
        print("$ " + " ".join(command), flush=True)
        program = shutil.which(command[0], path=self.path)
        if not program:
            print("%s: not found" % command[0], flush=True)
            return 127, ""
        try:
            started = subprocess.Popen([program, *command[1:]], env={**os.environ, "PATH": self.path},
                                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=None if json_apart else subprocess.STDOUT)
        except OSError as error:  # a file that is there and is no program
            print("%s: %s" % (program, error), flush=True)
            return 126, ""
        # Why a chunk and not a line at a time: winget draws its progress on one line, and a hang must be seen where it is.
        decoder, said = codecs.getincrementaldecoder("utf-8")("replace"), []
        while chunk := started.stdout.read1():
            said.append(decoder.decode(chunk))
            if not json_apart:
                sys.stdout.write(said[-1])
                sys.stdout.flush()
        return started.wait(), "".join(said).replace("\r\n", "\n")

    def git(self, *args):
        return subprocess.run([shutil.which("git"), "-C", str(ROOT), *args], stdout=subprocess.PIPE, check=True).stdout

    # ---- The installer ----
    def install(self, title, *choices):
        """One run of it; what it printed."""
        with self.group(title):
            _, said = self.run(sys.executable, ROOT / "install.py", "--any-checkout", *choices)
        if not re.search(r"^DONE(: | WITH FAILURES:)", said, re.MULTILINE):
            raise Stop("%s: the installer did not get to its end, so its last lines say why:\n%s" % (
                title, "\n".join(said.splitlines()[-15:])))
        return said

    def check(self):
        """The rows of the check, each printed."""
        _, said = self.run(sys.executable, ROOT / "install.py", "--check", "--json", json_apart=True)
        try:
            document = json.loads(said)
        except ValueError:
            raise Stop("the check printed no JSON: %r" % said[-2000:]) from None
        for row in document["rows"]:
            print("  %-4s  %s: %s" % (row["status"], row["name"], row["actual"]))
        return document

    def judge(self, title, failures):
        """Each failure that MAY_FAIL does not name is a fault, told once."""
        for failure in failures:
            if not failure.startswith(tuple(MAY_FAIL)) and failure not in self.failed:
                self.failed.add(failure)
                self.fault("%s: %s" % (title, failure))

    # ---- The steps ----
    def take_away(self):
        commands, gone = IMAGES_OWN
        with self.group("Take away the image's own tools"):
            for command in gone:
                print("%s: %s" % (command, shutil.which(command, path=self.path)))
            before = self.new_terminal() if WINDOWS else ""
            for command in commands:
                self.run(*command)
            if WINDOWS:
                # Why: on a PC that never had the tool, the terminal the person installs from has no folder of it on PATH.
                self.leave_out(set(folders(before)) - set(folders(self.new_terminal())))
                # Why: with this setting of the image's, npm puts its commands where no other PC has them.
                os.environ.pop("npm_config_prefix", None)
            for command in gone:
                left = shutil.which(command, path=self.path)
                if left:
                    self.fault("%s is still there, so the job does not show that the setup can install it: %s has to "
                               "take it away" % (left, Path(__file__).name))

    def leave_out(self, taken):
        """Have the open terminal's PATH without these folders."""
        self.path = os.pathsep.join(entry for entry in self.path.split(os.pathsep) if folder(entry) not in taken)

    def hide_claude(self):
        """Have the terminal the person installs from find no claude, as on a new PC, where Claude Code's own installer has
        just put it in a folder no terminal looks in yet: the installer has to find it there (#524). Why here and not by
        the workflow alone: a login on the macOS image has that folder on PATH. Nothing puts it back but what the setup and
        the person do, which every terminal opened after the first install shows."""
        self.leave_out({folder(HOME / ".local/bin")})
        found = shutil.which("claude", path=self.path)
        if found:
            self.fault("%s is on the terminal's PATH before the first install, so the job does not show that one install is "
                       "enough on a new PC: %s has to leave it out" % (found, Path(__file__).name))

    def play_the_person(self, printed, rows):
        """Do what the failing rows ask of the person."""
        with self.group("The person's part"):
            for how in dict.fromkeys(row["repair"] for row in rows if row["status"] == "FAIL"):
                said, _, command = how.partition("\n\n")
                if said.startswith("run this in a terminal of yours"):
                    if command not in printed:
                        self.fault("the install did not print the command that its check has the person run")
                    code, _ = self.run(login_shell(), "-c", command)
                    if code:
                        self.fault("the command printed for the person ended with exit code %d" % code)
                elif how.startswith("open Windows Terminal once"):
                    self.open_windows_terminal()
                elif how.startswith(ADD_LINE):
                    self.add_line(*how[len(ADD_LINE):].split(": ", 1))
            self.path = self.new_terminal()
            print("a new terminal's PATH: " + self.path)

    def add_line(self, named, line):
        """As the person would: the line at the end of the login file the row names."""
        file = Path(named).expanduser()
        if not file.is_absolute():
            self.fault("a row asks the person to add a line to %s, which names no file" % named)
            return
        held = file.read_text("utf-8") if file.exists() else ""
        print("added to %s: %s" % (named, line))
        file.write_text(held + ("\n" if held and not held.endswith("\n") else "") + line + "\n", "utf-8")

    def open_windows_terminal(self):
        wt = shutil.which("wt", path=self.path)
        if not wt:
            self.fault("a row asks the person to open Windows Terminal, and this machine has no wt")
            return
        subprocess.Popen([wt], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        until = time.monotonic() + 60
        while not terminal_settings():
            if time.monotonic() > until:
                self.fault("Windows Terminal was opened and wrote no settings within a minute")
                return
            time.sleep(1)
        print("Windows Terminal wrote %s" % terminal_settings()[0])

    def new_terminal(self):
        """The PATH of a terminal opened now, which this process, started before the install, does not have."""
        if WINDOWS:
            _, said = self.run("powershell", "-NoProfile", "-NonInteractive", "-Command", "; ".join(
                "[Environment]::GetEnvironmentVariable('Path', '%s')" % whose for whose in ("Machine", "User")))
            return os.pathsep.join(line for line in said.splitlines() if line)
        # Why nothing else of this process's environment: a PATH handed down would be in it whatever the login files say.
        kept = {name: os.environ[name] for name in ("HOME", "USER", "LOGNAME", "SHELL") if name in os.environ}
        done = subprocess.run([login_shell(), "-lc", 'printf "\\n%s\\n" "$PATH"'], env=kept, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, check=True)
        return done.stdout.decode("utf-8").splitlines()[-1]

    def second(self, printed):
        """printed is what the first install did, whose failures the person's part and this run are to put right."""
        title = "Second install"
        said = self.install(title)
        failures = failures_of(said)
        self.judge(title, failures)
        for failure in failures_of(printed):
            if failure not in failures:
                self.tell("Wrong after the first install and right after the second: " + failure)
        for named in MAY_FAIL:
            if not any(failure.startswith(named) for failure in failures):
                self.fault("%s no longer fails here, so it goes from the MAY_FAIL of %s" % (
                    named.rstrip(": "), Path(__file__).name))
        self.path = self.new_terminal()  # what only this run installed is in no terminal opened before it
        document = self.check()
        self.rows = document["rows"]
        self.judge("The check", document["failures"])
        for row in self.rows:
            if row["status"] != "FAIL" and any(later in row["actual"] for later in LATER):
                self.fault("a new terminal does not find it: %s: %s" % (row["name"], row["actual"]))
        if not WINDOWS and UNSUPPORTED not in said:
            self.fault("the designer was asked for, and nothing says that this system has none yet")

    def third(self):
        title = "Third install"
        before = snapshot(self.new_terminal())
        said = self.install(title)
        self.judge(title, failures_of(said))
        after = snapshot(self.new_terminal())
        for path in sorted({**before, **after}):
            if before.get(path) != after.get(path):
                self.fault("a run with nothing to do %s %s" % (
                    "wrote" if path not in before else "took away" if path not in after else "changed", path))
        for line in actions_of(said):
            if not line.startswith(UNSUPPORTED):
                self.fault("a run with nothing to do did something: " + line)

    def compare(self):
        """The commit under test is what is checked out, and what the setup put in ~/.claude."""
        head, asked = self.git("rev-parse", "HEAD").decode("ascii").strip(), os.environ["GITHUB_SHA"]
        if head != asked:
            self.fault("the checkout is at %s, and the commit under test is %s" % (head, asked))
        count = 0
        for source, copy in COPIES.items():
            for name in filter(None, self.git("ls-tree", "-r", "-z", "--name-only", "HEAD", source).decode().split("\0")):
                there = SETUP / (copy + name[len(source):])
                count += 1
                if not there.is_file():
                    self.fault("%s is missing" % there)
                # Why --filters: the setup installs what a checkout on this machine writes, and on Windows git ends its
                # lines in CRLF, which the commit itself does not have.
                elif there.read_bytes() != self.git("cat-file", "--filters", "HEAD:" + name):
                    self.fault("%s is not the commit's" % there)
        self.tell("Compared with commit %s: %d files" % (head, count))

    def start_tools(self):
        with self.group("Start the tools"):
            for command in STARTS:
                code, _ = self.run(*command)
                if code:
                    self.fault("%s ended with exit code %d" % (" ".join(command), code))

    def tell_installed(self):
        """What the setup itself got, on a machine where nobody signed in to anything. Why the rows too: the state file
        names a tool or a plugin from just before its install, so one that failed as well."""
        parts = json.loads((SETUP / "claude-setup-state.json").read_text("utf-8")).get("parts", {}).values()
        failed, told = [], []
        for title, what in (("Tools", "installed"), ("Plugins", "plugins")):
            got = []
            for one in sorted({one for part in parts for one in part.get(what, ())}):
                rows = [row for row in self.rows if one == row["name"] or row["expected"].startswith(one + " ")]
                told += rows
                (got if rows and all(row["status"] != "FAIL" for row in rows) else failed).append(one)
            self.tell("%s installed by the setup, with nobody signed in: %s" % (title, ", ".join(got) or "none"))
        self.tell("Tried by the setup, and failed: " + (", ".join(failed) or "none"))
        others = [row["expected"].split(" ")[0] if row["expected"].endswith(TOOL_ROW) else row["name"] for row in self.rows
                  if row not in told and row["status"] == "ok" and (
                      row["expected"].endswith(TOOL_ROW) or row["name"] in ("rembg", "Playwright"))]
        self.tell("Tools there that the setup did not install: " + (", ".join(others) or "none"))

    def all(self):
        """Up to the second install each step needs the one before; the rest each tell something of their own."""
        if self.goes("Up to the second install", self.first_and_second):
            self.goes("Third install", self.third)
            self.goes("What was installed", self.tell_installed)
            self.goes("Start the tools", self.start_tools)
            self.goes("Compare with the commit", self.compare)

    def goes(self, title, step):
        """Whether the step got to its end: what stops it is a fault, and the job's end still names every other one."""
        try:
            step()
        except Stop as stop:
            self.fault(str(stop))
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(traceback.format_exc(), flush=True)
            self.fault("%s: %s: %s" % (title, type(error).__name__, error))
        else:
            return True
        return False

    def first_and_second(self):
        if not WINDOWS:
            # Why: the runner's own PATH has folders that no login gives a person.
            self.path = self.new_terminal()
        self.take_away()
        self.hide_claude()
        printed = self.install(
            "First install", "--projects-folder", PROJECTS, "--synced-folder", SYNCED, "--better-tui", "--designer",
            "--shell-profile-line", "--wiki-folder", PROJECTS / "wiki",
            # Any repository a machine with no account can read; a person's own wiki may be private.
            "--wiki-url", "https://github.com/" + os.environ["GITHUB_REPOSITORY"])
        rows = self.check()["rows"]
        for row in rows:
            if row["name"] in WITH_NODE and row["status"] == "FAIL":
                self.fault("First install: %s is to come with Node in this run: %s" % (row["name"], row["actual"]))
        self.judge_claude({row["name"]: row for row in rows})
        self.play_the_person(printed, rows)
        self.second(printed)

    def judge_claude(self, rows):
        """What needs claude came in the first install. Why a row that is not there is a fault too: under another name it
        would no longer be looked at."""
        none = {"status": "FAIL", "actual": "no such row"}
        for name in WITH_CLAUDE:
            row = rows.get(name, none)
            came = VERSION_READ.match(row["actual"]) if name == VERSION else row["status"] != "FAIL"
            if not came:
                self.fault("First install: %s is to come in this run, though no terminal finds claude yet: %s" % (
                    name, row["actual"]))

    def finish(self):
        for named, reason in MAY_FAIL.items():
            self.tell("May fail: %s: %s" % (named.rstrip(": "), reason))
        verdict = "The real install failed. Faults: %d" % len(self.faults) if self.faults else "The real install passed."
        lines = [verdict, *("- " + fault for fault in self.faults)]
        print("\n" + "\n".join(lines), flush=True)
        if "GITHUB_STEP_SUMMARY" in os.environ:
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as page:
                page.write("\n".join([*lines, "", *("- " + line for line in self.told), ""]))
        return 1 if self.faults else 0


def folder(entry):
    """An entry of PATH, however it is spelt there."""
    return os.path.normcase(os.path.normpath(entry))


def folders(path):
    return [folder(entry) for entry in path.split(os.pathsep) if entry]


def login_shell():
    return os.environ.get("SHELL") or ("/bin/zsh" if sys.platform == "darwin" else "/bin/bash")


def terminal_settings():
    local = Path(os.environ["LOCALAPPDATA"])
    return [*local.glob("Packages/Microsoft.WindowsTerminal*/LocalState/settings.json"),
            *local.glob("Microsoft/Windows Terminal/settings.json")]


def failures_of(said):
    """What a run lists as failed; one may go over several lines."""
    listed = said.partition("\nDONE WITH FAILURES:\n")[2]
    return [one.strip() for one in re.split(r"^  - ", re.split(r"^To repair ", listed, flags=re.MULTILINE)[0],
                                            flags=re.MULTILINE)[1:]]


def actions_of(said):
    """What a run says it did, before its table, but for what failed, which failures_of() tells."""
    done = said.partition("\n==> Same experience\n")[0]
    for failure in failures_of(said):
        done = done.replace("\n    failed: " + failure, "")  # whole, as a program's own words may be lines like the run's
    return [line.strip() for line in done.splitlines() if line.startswith("    ")]


def snapshot(path):
    """What is in each file the setup may write, and the PATH of a new terminal."""
    tops = [SETUP, HOME / ".claude.json", HOME / ".local/bin", HOME / ".gitconfig", HOME / ".config/git", PROJECTS, SYNCED,
            ROOT, *(HOME / name for name in (".profile", ".bash_profile", ".bash_login", ".bashrc", ".zprofile", ".zshrc",
                                             ".zshenv"))]
    if WINDOWS:
        local, roaming = Path(os.environ["LOCALAPPDATA"]), Path(os.environ["APPDATA"])
        tops += [*terminal_settings(), local / "designer-tools", roaming / "Code/User/settings.json",
                 HOME / "Documents/PowerShell", HOME / "Documents/WindowsPowerShell"]
    files = [file for top in tops for file in ([top] if top.is_file() else top.rglob("*"))
             if file.is_file() and not others(file)]
    return {"PATH": path, **{str(file): hashlib.sha256(file.read_bytes()).hexdigest() for file in files}}


def others(file):
    """Whether a file changes with no doing of the setup's: git's own, but for a clone's settings, Python's cache, and
    the copies Claude Code makes of its own file."""
    parts = file.parts
    if ".git" in parts:
        return file.name not in ("config", "exclude")
    return "__pycache__" in parts or file.name.startswith(".claude.json.backup")


def main():
    # Why: it takes programs away and installs for real, on the PC of whoever starts it.
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        sys.exit("real_install.py installs for real and takes programs away, so it runs only on a machine of GitHub's that "
                 "is thrown away after: the install job of .github/workflows/ci.yml")
    # Why: Python there writes Windows' own code page, which stops on a letter it lacks, and winget draws its progress.
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")
    job = Job()
    job.all()
    return job.finish()


if __name__ == "__main__":
    sys.exit(main())
