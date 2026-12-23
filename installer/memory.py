"""One clone's auto-memory, kept in the synced folder with that of the person's other clones and PCs: share() moves the
clone over. Claude Code reads the folder from the clone's own .claude/settings.local.json, which git does not carry. Why
never from the user's settings: every project of the PC would then keep its memory there."""
import itertools
import os
import posixpath
import re
from pathlib import Path

from . import commands, jsonfile, onedrive, report, synced
from .report import FAIL, KEPT, OK, Row

KEY = "autoMemoryDirectory"
LOCAL = ".claude/settings.local.json"
UNTRACK = "git rm --cached " + LOCAL
FOLDER = "memory"  # in the synced folder; install.ps1's name for it too
INDEX = "MEMORY.md"
LINK = re.compile(r"\]\((\./)?([^)#]*)(#[^)]*)?\)")  # one of the index: ](file.md), ./ before it or #a-part after it


def share(run, clone):
    """Keep the clone's memory in the synced folder: what it remembers so far is copied in, then its settings name it."""
    settings = local_settings(clone)
    if shares(run, clone, settings):
        return
    if tracked(clone):
        raise ValueError("%s is in the repository, where a path of this PC's has no place, so its memory is not shared: "
                         "%s there, then run again" % (run.show(clone / LOCAL), UNTRACK))
    shared = synced.make(run) / FOLDER
    kept = kept_in(run, clone, settings)
    if not same(kept, shared):
        copy(run, kept, shared)
    keep_out_of_git(run, clone)
    # Last, as from here on nothing is copied: a run cut off before it starts over.
    run.write(clone / LOCAL, jsonfile.text({**settings, KEY: str(shared)}).encode("utf-8"))


def row(run, clone, name="Shared memory"):
    """The clone's row of the Same experience table, whatever is wrong with the clone: the other rows stand."""
    expected = "%s keeps its memory in %s" % (run.show(clone), run.show(synced.folder(run) / FOLDER))
    try:
        settings = local_settings(clone)
        if not shares(run, clone, settings):
            kept = "its memory is in " + run.show(kept_in(run, clone, settings))
            if tracked(clone):
                return Row(name, expected, kept, FAIL, "in %s run %s, commit that, then run the installer" % (
                    run.show(clone), UNTRACK))
            return Row(name, expected, kept, FAIL)
        if not in_worktrees(clone):
            return Row(name, expected, "it does, but its worktrees keep their own: its .worktreeinclude has no " + LOCAL,
                       KEPT)
        return Row(name, expected, "it does", OK)
    except (jsonfile.Unreadable, commands.CommandFailed, OSError, ValueError) as error:
        return Row(name, expected, "unreadable: %s" % error, FAIL,
                   "put right what it names, then run the installer")


def in_worktrees(clone):
    """True when a worktree that Claude Code makes of the clone gets its local settings, without which a session there
    keeps a memory of its own: it copies what git ignores and .worktreeinclude names (seen of 2.1.333)."""
    said = git(clone, "rev-parse", "--show-toplevel", "--show-prefix")
    if said.returncode or tracked(clone):  # no clone has no worktrees, and what git carries is in each
        return True
    top, prefix = said.stdout.decode("utf-8").split("\n")[:2]
    if not Path(top, ".worktreeinclude").is_file():
        return False
    # git's own reading of the file, by itself: without --exclude-standard no .gitignore counts.
    return bool(git(top, "ls-files", "--others", "--ignored", "--exclude-from=.worktreeinclude", "--",
                    ":(literal)" + prefix + LOCAL).stdout)


def conflicts(run):
    """The row that names each file kept twice, which only a person can make one of again."""
    at = synced.folder(run)
    shared = at / FOLDER
    listed = synced.clashes(run)
    found = {}
    if onedrive.holds(at):
        pcs = {synced.this_pc(), *(pc for _, _, pc in listed)}
        # At the top only the setup's own files: the rest there is the person's.
        ours = [path for path in at.glob("*") if re.match("(keybindings|memory-clashes)[.-]", path.name)]
        for file in [*ours, *files(shared).values()]:
            name = onedrive.copy_of(file, pcs)
            if name:
                found[file.relative_to(at).as_posix()] = "OneDrive's copy of " + name
    for copy, name, pc in listed:
        if (shared / copy).is_file():
            found["%s/%s" % (FOLDER, copy)] = "this and %s differ, from %s" % (name, pc)
    said = "; ".join("%s (%s)" % one for one in sorted(found.items()))
    return Row("Memory conflicts", "no file kept twice in " + run.show(at), said or "none", KEPT if found else OK)


def tracked(clone):
    return git(clone, "ls-files", "--error-unmatch", "--", LOCAL).returncode == 0


def keep_out_of_git(run, clone):
    """Have the clone's own exclude file name its local settings, where nothing ignores them yet: Claude Code's line in
    the person's global ignore may be missing."""
    if git(clone, "check-ignore", "-q", "--", LOCAL).returncode != 1:  # 0: ignored, 128: no clone
        return
    said = commands.output("git", "-C", clone, "rev-parse", "--path-format=absolute", "--git-path", "info/exclude",
                           "--show-prefix").decode("utf-8")
    exclude, prefix = said.split("\n")[:2]
    # The line counts from the repository's top, which the project may be a folder of; the first / keeps a # or ! of a
    # folder's name from starting it.
    line = "/%s%s\n" % (re.sub(r"([\\*?\[])", r"\\\1", prefix), LOCAL)
    exclude = Path(exclude)
    exclude.parent.mkdir(parents=True, exist_ok=True)
    held = exclude.read_bytes() if exclude.exists() else b""
    with open(exclude, "ab") as file:
        file.write((b"\n" if held and not held.endswith(b"\n") else b"") + line.encode("utf-8"))
    report.line("git did not ignore %s: %s names it now" % (run.show(clone / LOCAL), run.show(exclude)))


def main_checkout(folder):
    """The folder Claude Code knows a clone by, whichever of its folders or worktrees this is: that of the main checkout.
    The folder itself where there is no clone."""
    said = git(folder, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir")
    if said.returncode:
        return folder
    top, shared = map(Path, said.stdout.decode("utf-8").splitlines())
    return shared.parent if shared.name == ".git" else top  # a submodule's is in the clone it is part of


def git(folder, *args):
    # --no-optional-locks: a check writes nothing, git's own index refresh included
    return commands.run("git", "--no-optional-locks", "-C", folder, *args)


def local_settings(clone):
    """What the clone's own settings hold; Unreadable when they cannot say."""
    path = clone / LOCAL
    return {} if path.is_file() and not path.read_bytes().strip() else jsonfile.read(path) or {}


def shares(run, clone, settings):
    """True when the clone's own settings name the synced folder, however they write it."""
    value = settings.get(KEY)
    kept = named(value, run, clone) if isinstance(value, str) else None
    return kept is not None and same(kept, synced.folder(run) / FOLDER)


def same(one, other):
    """True when the two paths are one folder."""
    try:
        return os.path.samefile(one, other)
    except OSError:  # one is not there
        return os.path.normcase(one) == os.path.normcase(other)


def kept_in(run, clone, settings):
    """The folder Claude Code keeps the clone's memory in now: the one the clone's own settings name, else the one the
    person's name, else the clone's default. Why a value that names none is the default at once: Claude Code reads the
    first text it finds and, when it will not have it, asks no further."""
    for held in (settings, jsonfile.read(run.claude / "settings.json") or {}):
        if isinstance(held.get(KEY), str):
            return named(held[KEY], run, clone) or default(run, clone)
    return default(run, clone)


def named(value, run, clone):
    """The folder an autoMemoryDirectory value stands for, or None for a value Claude Code ignores: one that is no full
    path, is a drive or its root, is a network path (\\\\?\\ too), or goes from ~ to the home itself or out of it. Seen of
    2.1.357 on Windows; on macOS and Linux it is the same rule, read from 2.1.333's code."""
    if "\0" in value:
        return None
    if value[:2] in ("~/", "~\\"):
        inside = os.path.normpath(value[2:].lstrip("/\\"))
        if inside.split(os.sep)[0] in (".", ".."):
            return None
        value = os.path.join(run.home, inside)
    path = os.path.normpath(value)
    if path.startswith(("\\\\", "//")) or not (path.startswith(os.sep) or os.path.isabs(path)):
        return None
    if len(path.rstrip(os.sep)) < 3:  # C: is what is left of a drive's root
        return None
    return Path(os.path.join(clone, path))  # the clone gives \folder its drive, on Windows


def default(run, clone):
    """The folder Claude Code keeps the clone's memory in when no setting names one."""
    return run.claude / "projects" / project(str(main_checkout(clone))) / "memory"


def project(path):
    """The name Claude Code gives a project's folder in ~/.claude/projects. It counts as JavaScript does, in UTF-16, where
    an emoji is two; past 200 it cuts the name there and ends it in a hash of the path. Seen of 2.1.357."""
    data = path.encode("utf-16-le", "surrogatepass")
    units = [int.from_bytes(data[at:at + 2], "little") for at in range(0, len(data), 2)]
    key = "".join(chr(unit) if unit < 128 and chr(unit).isalnum() else "-" for unit in units)
    if len(key) <= 200:
        return key
    held = 0
    for unit in units:
        held = (held * 31 + unit) % 2**32
    left, digits = min(held, 2**32 - held), ""  # the size of the signed number those 32 bits are
    while left:
        left, digit = divmod(left, 36)
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"[digit] + digits
    return "%s-%s" % (key[:200], digits or "0")


def copy(run, kept, shared):
    """Put each file of the folder kept into shared, where nothing is lost: a file that is there with other text stays,
    and this PC's goes beside it under a name of its own. Their index, MEMORY.md, gets the lines it lacks."""
    # Why \\?\: without it Windows, as it comes, says of a path past 260 characters that nothing is there, and a clone's
    # memory folder can have one that long. Claude Code writes there all the same.
    reach = Path("\\\\?\\%s" % kept) if os.name == "nt" else kept
    if not reach.is_dir():
        report.line("no memory yet in %s" % run.show(kept))
        return
    # Why once more, whatever named() took: a link too can lead there, and a drive or a home copied into the synced
    # folder goes to every PC of the person's.
    wide = kept.resolve()
    if wide == Path(wide.anchor) or any(held.resolve().is_relative_to(wide) for held in (run.home, shared)):
        raise ValueError("%s holds far more than a clone's memory, so nothing is copied from it: give the clone a "
                         "folder of its own, in %s of its %s" % (run.show(kept), KEY, LOCAL))
    mine = files(reach)
    # Why by their names in small letters: two that differ in case alone are one file on Windows and macOS.
    theirs = {name.casefold(): name for name in files(shared)}
    small = {name.casefold(): name for name in mine}
    index = mine.pop(INDEX if INDEX in mine else small.get(INDEX.casefold()), None)
    to = shared / theirs.get(INDEX.casefold(), INDEX)
    placed = {name: place(run, file, shared, name, theirs) for name, file in mine.items()}
    if index:
        merge(run, index, to, placed)


def files(top):
    """Each file under top by its path from there, with forward slashes."""
    return {path.relative_to(top).as_posix(): path for path in sorted(top.rglob("*")) if path.is_file()}


def place(run, file, shared, name, theirs):
    """Put file into shared as name, or where that holds other text as <name>-<this PC>; the name it has there. theirs
    is what shared holds, each name by itself in small letters, and gets this one."""
    data = file.read_bytes()
    for at in names(name):
        there = theirs.get(at.casefold())
        if there is None:
            break
        if text((shared / there).read_bytes()) == text(data):  # an earlier run's, or another PC's that says the same
            return there
    to = shared / at
    theirs[at.casefold()] = at
    if at != name:
        # Before the file itself: a run cut off between the two would find it there and never list it.
        synced.list_clash(run, at, name)
        report.line("%s holds other text than this PC's, which goes beside it: merge the two, then delete %s" % (name, at))
    run.write(to, data)
    # Why: Claude Code tells a session how old a memory is by its file's time.
    os.utime(to, ns=(file.stat().st_atime_ns, file.stat().st_mtime_ns))
    return at


def names(name):
    """The names a file may have in the shared folder: its own, then this PC's."""
    yield name
    stem, end = posixpath.splitext(name)
    yield "%s-%s%s" % (stem, synced.this_pc(), end)
    for count in itertools.count(2):
        yield "%s-%s-%d%s" % (stem, synced.this_pc(), count, end)


def text(data):
    return data.replace(b"\r\n", b"\n")


def merge(run, index, to, placed):
    """Add to the shared index the lines of this PC's that it lacks, each leading to the file's name there."""
    small = {name.casefold(): at for name, at in placed.items()}

    def led(link):
        start, name, end = link.groups()
        # The file of that very name first: on Linux another may differ from it in case alone.
        return "](%s%s%s)" % (start or "", placed.get(name) or small.get(name.casefold(), name), end or "")

    mine = LINK.sub(led, text(index.read_bytes()).decode("utf-8"))
    if not to.exists():
        run.write(to, mine.encode("utf-8"))
        return
    theirs = text(to.read_bytes()).decode("utf-8")
    held = {line.rstrip() for line in theirs.split("\n")}
    new = [line for line in dict.fromkeys(line.rstrip() for line in mine.split("\n")) if line and line not in held]
    if new:
        run.write(to, "\n".join([theirs.rstrip("\n"), *new, ""]).encode("utf-8"))
