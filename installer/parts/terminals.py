"""The terminals on Windows, and nothing elsewhere: Windows Terminal opens PowerShell 7 in the projects folder and offers Git
Bash, a PowerShell started in System32 goes to that folder, which Windows PowerShell's execution policy must allow, and a
VS Code that is there already opens PowerShell 7. Each file here is the person's own, so only what the setup needs of it
is changed (installer/jsonc.py) and the rest stays byte for byte."""
import functools
import os
import re
import shutil
from pathlib import Path

from .. import commands, jsonc, report, shells
from ..part import Part
from ..report import FAIL, KEPT, OK, Row

DOCUMENTS = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
BLOCK = "# >>> claude-setup", "# <<< claude-setup"  # install.ps1's too, so that its block is replaced and not doubled
# Where Windows PowerShell's execution policy is: a group policy's, for the PC and for the person, wins over the person's.
PINS = {"MachinePolicy": r"HKLM\Software\Policies\Microsoft\Windows\PowerShell",
        "UserPolicy": r"HKCU\Software\Policies\Microsoft\Windows\PowerShell"}
POLICY = r"HKCU\Software\Microsoft\PowerShell\1\ShellIds\Microsoft.PowerShell"
LOOSE = ("remotesigned", "unrestricted", "bypass")
# Windows Terminal's guid for the newest PowerShell 7, and the one Git for Windows' installer gives its own Git Bash, so that
# one it brings later is no second.
SEVEN, GIT_BASH = "{574e775e-4f2a-5b96-ac1e-a2962a402336}", "{2ece5bfe-50ed-5f3a-ab87-5cd4baafed2b}"
START = ("profiles", "defaults", "startingDirectory")
# Each edition of VS Code: its folder for the person's settings, the one it is installed in, its command and its program.
CODES = (("Code", "Microsoft VS Code", "code", "Code.exe"),
         ("Code - Insiders", "Microsoft VS Code Insiders", "code-insiders", "Code - Insiders.exe"))
# VS Code's own name for the profile that starts the newest PowerShell 7 it finds.
CODE_KEY, CODE_PROFILE = "terminal.integrated.defaultProfile.windows", "PowerShell"


# ---- What the files share ----
def read(path):
    """The settings file; an empty one where it is missing. Why surrogateescape: a byte that is no UTF-8 stays too."""
    return jsonc.Document(path.read_bytes().decode("utf-8", "surrogateescape") if path.exists() else "")


def write(run, path, document):
    save(run, path, document.text.encode("utf-8", "surrogateescape"))


def save(run, path, data):
    # Why resolve: a file that is a link, into a dotfiles repository say, stays one.
    run.write(path.resolve() if path.is_symlink() else path, data)


def under(variable, *path):
    """The path under a folder variable of Windows', in a list; none where this PC lacks the variable."""
    return [Path(os.environ[variable], *path)] if os.environ.get(variable) else []


def row(run, name, expected, paths, judge):
    """The row of files that all want the same, by the one that stands worst. judge says how a file stands, as what is
    there and a status."""
    stands = []
    for path in paths:
        try:
            stands.append((*judge(path), path))
        except (OSError, ValueError) as error:
            stands.append(("unreadable: %s" % error, FAIL, path))
    actual, status, path = max(stands, key=lambda stand: [OK, KEPT, FAIL].index(stand[1]))
    where = " in " + run.show(path) if len(paths) > 1 and status != OK else ""
    return Row(name, expected, actual + where, status)


@functools.cache
def registry(key, name):
    """A value of the registry, read once a run, as each read starts a program; set_policy() has what it wrote read anew."""
    return shells.registry_value(key, name)


# ---- The PowerShell profiles ----
def shell_profiles():
    """The profile PowerShell 7 reads at its start, then Windows PowerShell's. Documents may be in OneDrive, or anywhere:
    the registry says."""
    documents = os.path.expandvars(registry(DOCUMENTS, "Personal") or r"%USERPROFILE%\Documents")
    return [Path(documents, name, "Microsoft.PowerShell_profile.ps1") for name in ("PowerShell", "WindowsPowerShell")]


def with_block(path, folder):
    """The profile as it is, and as it is to be: the setup's block in place of an earlier one, else at its end."""
    data = path.read_bytes() if path.exists() else None
    # Why the mark: Windows PowerShell reads a file without it in the PC's old code page, whatever the person adds.
    held = data if data is not None else b"\xef\xbb\xbf" if path.parent.name == "WindowsPowerShell" else b""
    # The block is ASCII, so of any other encoding than UTF-16 only its bytes count, which latin-1 keeps as they are.
    encoding = {b"\xff\xfe": "utf-16-le", b"\xfe\xff": "utf-16-be"}.get(held[:2], "latin-1")
    text = held.decode(encoding, "surrogatepass")
    newline = "\n" if "\n" in text and "\r\n" not in text else "\r\n"
    block = newline.join([BLOCK[0], 'if ((Get-Location).Path -eq "$env:SystemRoot\\System32") { Set-Location '
                          "-LiteralPath %s }" % quoted(folder), BLOCK[1]])
    # Only a block of one begin and one end: between two begins is the person's own.
    text, found = re.subn("%s(?:(?!%s).)*?%s" % (BLOCK[0], *BLOCK), lambda old: block, text, flags=re.DOTALL)
    if not found:
        text += (newline if data and not text.endswith("\n") else "") + block + newline
    return data, text.encode(encoding, "surrogatepass")


def quoted(folder):
    """The folder as PowerShell reads it, in ASCII alone: a letter outside it by its number, as the two PowerShells take
    the bytes of one for different letters."""
    def one(part):
        if part.isascii():
            return "'%s'" % part.replace("'", "''")
        units = part.encode("utf-16-be")
        return " + ".join("[char]0x%s" % units[at:at + 2].hex().upper() for at in range(0, len(units), 2))

    parts = [one(part) for part in re.findall("[\x00-\x7f]+|[^\x00-\x7f]+", folder)]
    return parts[0] if len(parts) == 1 else "(%s)" % " + ".join(parts)


def profiles_row(run):
    def stands(path):
        held, wanted = with_block(path, run.choices["projectsFolder"])
        if held == wanted:
            return "block in both", OK
        return "not as it should be" if BLOCK[0].encode() in (held or b"").replace(b"\0", b"") else "missing", FAIL

    return row(run, "PowerShell profiles", "block in both", shell_profiles(), stands)


# ---- Windows PowerShell's execution policy ----
def policy():
    """The policy for this person's scripts, or None, and the group policy that pins it, or ""."""
    for scope, key in PINS.items():
        # Turned off, "Turn on Script Execution" lets none run, and names no policy.
        pinned = "Restricted" if registry(key, "EnableScripts") == "0x0" else registry(key, "ExecutionPolicy")
        if pinned and pinned.lower() in (*LOOSE, "restricted", "allsigned"):
            return pinned, scope
    return registry(POLICY, "ExecutionPolicy"), ""


def set_policy():
    """Let Windows PowerShell run the profile, which it does not as Windows comes. Why in the registry: PowerShell's own
    command for it would be told by PowerShell 7 to set that one's."""
    held, scope = policy()
    if (held or "").lower() in LOOSE:
        return
    if scope:
        report.line("group policy (%s) pins Windows PowerShell's execution policy to %s, so it runs no profile" % (
            scope, held))
        return
    commands.output("reg", "add", POLICY, "/v", "ExecutionPolicy", "/t", "REG_SZ", "/d", "RemoteSigned", "/f")
    registry.cache_clear()
    report.line("set Windows PowerShell's execution policy to RemoteSigned (was: %s)" % (held or "not set"))


def policy_row():
    held, scope = policy()
    name, expected = "Windows PowerShell policy", "RemoteSigned or looser"
    if (held or "").lower() in LOOSE:
        return Row(name, expected, held, OK)
    if scope:
        return Row(name, expected, "%s, pinned by group policy (%s)" % (held, scope), FAIL,
                   "only whoever manages this PC can: the group policy Turn on Script Execution, of Windows PowerShell")
    return Row(name, expected, held or "not set", FAIL)


# ---- VS Code ----
def codes():
    """The settings file of each VS Code that is installed here, which need not be there yet. Why by its program: its
    settings outlive it, and another editor made from it brings a `code` command too."""
    found = []
    for settings, folder, command, program in CODES:
        places = [*under("LOCALAPPDATA", "Programs", folder), *under("ProgramFiles", folder)]
        on_path = shutil.which(command)
        if on_path:
            places.append(Path(on_path).parent.parent)
        if any((place / program).is_file() for place in places):
            found += under("APPDATA", settings, "User/settings.json")
    return found


def set_code(run, path):
    document = read(path)
    document.put(CODE_PROFILE, CODE_KEY)
    write(run, path, document)


def code_stands(path):
    held = read(path).get(CODE_KEY)
    return ("not set" if held is None else str(held)), OK if held == CODE_PROFILE else FAIL


def code_row(run):
    name, there = "VS Code default terminal", codes()
    if not there:
        return Row(name, CODE_PROFILE, "no VS Code on this PC", KEPT)
    return row(run, name, CODE_PROFILE, there, code_stands)


# ---- Windows Terminal ----
def terminals():
    """Its settings files here, one for each kind: the Store's, its Preview and Canary, and the one without a package.
    One it has not written yet, as it does at its first start, is not made: it would come up without its own profiles."""
    return [path for folder in under("LOCALAPPDATA") for path in (
        *sorted(folder.glob("Packages/Microsoft.WindowsTerminal*_8wekyb3d8bbwe/LocalState/settings.json")),
        folder / "Microsoft/Windows Terminal/settings.json") if path.is_file()]


def profiles(document):
    held = document.get("profiles", "list")
    return [profile for profile in held if isinstance(profile, dict)] if isinstance(held, list) else []


def is_guid(value, guid):
    return isinstance(value, str) and value.lower() == guid


def set_terminal(run, part, path):
    document, folder = read(path), run.choices["projectsFolder"]
    known = shutil.which("pwsh") or any(is_guid(profile.get("guid"), SEVEN) for profile in profiles(document))
    if known and not is_guid(document.get("defaultProfile"), SEVEN):
        document.put(SEVEN, "defaultProfile")
    held = document.get(*START[:-1]) or {}
    if START[-1] not in held or held[START[-1]] in ours(run, part):
        # Every one the setup has put there, and before it does: the next run must know them all from the person's own.
        run.note(part, startFolders=sorted({*ours(run, part), folder}))
        document.put(folder, *START)
    bash = shells.git_bash()
    if bash and not has_git_bash(document):
        if document.get("profiles", "list") is None:
            document.put([], "profiles", "list")
        document.append(git_bash_profile(Path(bash)), "profiles", "list")
    write(run, path, document)


def ours(run, part):
    """The start folders the setup itself has set; until this part has set one, install.ps1's, which is recorded nowhere."""
    return run.noted(part).get("startFolders", ["C:\\dev"] if run.state.old_installer_ran() else [])


def git_bash_profile(bash):
    root = bash.parents[2 if bash.parent.parent.name.lower() == "usr" else 1]  # usr/bin/bash.exe is Git's too
    icon = next(root.glob("*/share/git/git-for-windows.ico"), None)
    return {"guid": GIT_BASH, "name": "Git Bash", "commandline": '"%s" -i -l' % bash,
            **({"icon": str(icon)} if icon else {}), "hidden": False}


def has_git_bash(document):
    """True where the file has the profile, or Git for Windows' installer brought it as a fragment, which it lacks."""
    return any(is_guid(profile.get("guid"), GIT_BASH) or profile.get("name") == "Git Bash"
               for profile in profiles(document)) or any(
        folder.is_dir() for variable in ("ProgramData", "LOCALAPPDATA")
        for folder in under(variable, "Microsoft/Windows Terminal/Fragments/Git"))


def terminal_rows(run, part):
    folder, bash = run.choices["projectsFolder"], shells.git_bash()

    def default(path):
        document = read(path)
        held = document.get("defaultProfile")
        named = next((profile.get("name") for profile in profiles(document) if is_guid(profile.get("guid"), str(held).lower())),
                     None)
        return named or held or "not set", OK if is_guid(held, SEVEN) else FAIL

    def start(path):
        defaults = read(path).get(*START[:-1])
        if not isinstance(defaults, dict) or START[-1] not in defaults:
            return "not set", FAIL
        held = defaults[START[-1]]
        if held == folder:
            return held, OK
        return (held, FAIL) if held in ours(run, part) else ("%s, your own" % (held or "null"), KEPT)

    def git_bash(path):
        if has_git_bash(read(path)):
            return "present", OK
        return ("missing", FAIL) if bash else ("no Git Bash on this PC", KEPT)

    there = terminals()
    for name, expected, judge in (("Terminal default profile", "PowerShell 7", default),
                                  ("Terminal start folder", folder, start), ("Git Bash profile", "present", git_bash)):
        yield row(run, name, expected, there, judge) if there else Row(
            name, expected, "no Windows Terminal settings", FAIL,
            "open Windows Terminal once, as it writes its settings then, and run " + run.checkout.command())


class Terminals(Part):
    name = "Terminals"
    order = 45  # after the tools, as it needs PowerShell 7

    def on(self, run):
        return os.name == "nt"

    def install(self, run):
        folder = Path(run.choices["projectsFolder"])
        with run.step(self, "the projects folder"):
            if not folder.is_dir():  # nothing could start in it
                folder.mkdir(parents=True)
                report.line("made " + run.show(folder))
        for path in shell_profiles():
            with run.step(self, run.show(path)):
                save(run, path, with_block(path, run.choices["projectsFolder"])[1])
        with run.step(self, "Windows PowerShell policy"):
            set_policy()
        seven = shutil.which("pwsh")
        if not seven:
            report.line("no PowerShell 7 on this PC, so each default terminal stays as it is")
        for path in terminals():
            with run.step(self, run.show(path)):
                set_terminal(run, self, path)
        for path in codes() if seven else []:
            with run.step(self, run.show(path)):
                set_code(run, path)

    def rows(self, run):
        return [*terminal_rows(run, self), profiles_row(run), policy_row(), code_row(run)]


PART = Terminals()
