"""The notes wiki, a GitHub repository of the person's: cloned where it is missing, and fast-forwarded while its clone
holds no work of its own, which is never touched. With it, the commit identity of this clone and of the wiki's, which
takes this one's."""
import shlex
import shutil
from pathlib import Path

from .. import commands, identity, report
from ..options import Folder, Option
from ..part import Part
from ..report import FAIL, KEPT, OK, Row
from ..wiki import git, origin, repository

# How the clone can stand. In all but the first two the installer leaves it as it is.
MISSING, BEHIND, CLEAN = "missing", "behind", "clean"
DIRTY, DETACHED, AHEAD, DIVERGED = LOCAL_WORK = ("dirty", "detached", "ahead", "diverged")
NO_CLONE, ANOTHER, UNREACHABLE = "not a clone", "another repository", "unreachable"


class Repository(Option):
    """A repository on GitHub, by its https address. Why no other: by ssh, git would sign in with a key of the person's,
    not as the GitHub CLI does, and could stop to ask for its password."""

    takes = "URL"

    def read(self, text):
        url = super().read(text)
        if not url.lower().startswith("https://github.com/") or not repository(url):
            raise ValueError("%s is not a GitHub repository's address, https://github.com/OWNER/NAME" % url)
        return url


def beside_the_projects(run):
    url = run.choices["wikiUrl"]
    return url and str(Path(run.choices["projectsFolder"], repository(url).rpartition("/")[2]))


class Wiki(Part):
    name = "Wiki"
    order = 60  # after the tools, as it needs the GitHub CLI
    options = (Repository("wikiUrl", "Your notes wiki, a repository on GitHub"),
               Folder("wikiFolder", "The folder the wiki's clone is in, or is to be in", offer=beside_the_projects))

    def install(self, run):
        url, folder, here = run.choices["wikiUrl"], Path(run.choices["wikiFolder"]), Path(run.checkout.root)
        # Each a step of its own, as one that fails stops neither of the others.
        with run.step(self):
            self.update(run, url, folder)
        with run.step(self, "the commit identity of this clone"):
            identity.give(run, here)
        with run.step(self, "the commit identity of the wiki's clone"):
            if (folder / ".git").exists() and is_of(folder, url):
                identity.give(run, folder, like=here)

    def update(self, run, url, folder):
        state, detail = look(url, folder)
        if state == MISSING:
            clone(url, folder)
            report.line("cloned %s to %s" % (url, run.show(folder)))
        elif state == BEHIND:
            branch = git(folder, "branch", "--show-current")
            theirs = "refs/remotes/origin/" + branch
            # Why the url and not origin: a clone made by hand may reach it by ssh, which is not the CLI's sign-in.
            github("-C", folder, "fetch", "--quiet", url, "+refs/heads/%s:%s" % (branch, theirs), timeout=600)
            git(folder, "merge", "--quiet", "--ff-only", theirs)
            report.line("fast-forwarded " + run.show(folder))
        elif state in LOCAL_WORK:
            report.line("%s left as it is, %s: %s" % (run.show(folder), state, detail))

    def rows(self, run):
        url, folder = run.choices["wikiUrl"], Path(run.choices["wikiFolder"])
        state, detail = look(url, folder)
        status, repair = OK if state == CLEAN else KEPT if state in LOCAL_WORK else FAIL, ""
        if state == BEHIND and run.args.check:
            status, detail = KEPT, detail + "; the next install fast-forwards it"
        elif state in (MISSING, UNREACHABLE):
            repair = unread(run, url, detail if state == UNREACHABLE else "") or identity.repair(run, url)
        elif state in (NO_CLONE, ANOTHER):
            repair = "move away what is in %s, or run %s" % (
                run.show(folder), run.checkout.command("--wiki-folder", "ANOTHER-FOLDER"))
        actual = "%s: %s" % (state, " ".join(detail.split()))  # git says some things in several lines, and a row is one
        own = identity.row(run, "Wiki commit identity", folder, url)
        if own.status == FAIL and state in (MISSING, NO_CLONE, ANOTHER):
            own = own._replace(repair=repair)  # install() sets none before the wiki's own clone is there
        # Why all of them with the url: where they wait for one sign-in they name the same one, printed once.
        return [Row("agent-wiki", "a clean clone of %s in %s" % (url, run.show(folder)), actual, status, repair),
                identity.row(run, "Repo commit identity", Path(run.checkout.root), url), own]


def unread(run, url, why):
    """The repair where somebody is signed in and git cannot read the wiki all the same, else "". why is what git said, or
    "" where it was not asked yet. Why the repair has it and each cure: git's words alone tell which one it is."""
    try:
        login = identity.signed_in()["login"]
    except commands.CommandFailed:
        return ""
    if not why:
        try:
            github("ls-remote", url, "HEAD")
            return ""
        except commands.CommandFailed as failed:
            why = str(failed)
    return ("git cannot read %s as %s, the GitHub CLI's account (%s): once GitHub can be reached, or the person has given "
            "that account access or changed to one that has it, run %s; or, if the address is wrong, run %s" % (
                url, login, " ".join(why.split()), run.checkout.command(),
                run.checkout.command("--wiki-url", "RIGHT-ADDRESS")))


def look(url, folder):
    """How the wiki's clone in folder stands: its state and, in words, why. Only reads, GitHub too: no fetch."""
    if not folder.exists() or folder.is_dir() and not any(folder.iterdir()):
        return MISSING, "nothing in %s" % folder
    if not (folder / ".git").exists():  # git itself would answer for a clone the folder is inside of
        return NO_CLONE, "%s is no git clone" % folder
    try:
        return compare(url, folder)
    except commands.CommandFailed as failed:  # not one git can work in: damaged, or another person's
        return NO_CLONE, str(failed)


def compare(url, folder):
    """How the clone in folder stands against the wiki on GitHub, as look() says it."""
    if not is_of(folder, url):
        return ANOTHER, "a clone of " + (origin(folder) or "nothing on GitHub")  # not the address: it may hold a password
    changes = git(folder, "status", "--porcelain")
    if changes:
        return DIRTY, "files changed or new there: %d" % len(changes.splitlines())
    branch = git(folder, "branch", "--show-current")
    if not branch:
        return DETACHED, "on no branch"
    try:
        tip = github("ls-remote", url, "refs/heads/" + branch).partition("\t")[0]
    except commands.CommandFailed as failed:
        return UNREACHABLE, str(failed)
    head = git(folder, "rev-parse", "HEAD")
    if tip == head:
        return CLEAN, "on %s at %s, as on GitHub" % (branch, head[:7])
    if not tip:
        return AHEAD, "on %s, a branch GitHub does not have" % branch
    # The commits neither GitHub's tip has nor what was fetched last. --ignore-missing: the tip may not be fetched yet.
    own = int(git(folder, "rev-list", "--count", "--ignore-missing", "HEAD", "--not", tip,
                  "refs/remotes/origin/" + branch))
    if not own:
        return BEHIND, "GitHub has commits on %s it lacks" % branch
    if has(folder, tip):
        return AHEAD, "commits on %s not pushed: %d" % (branch, own)
    return DIVERGED, "commits on %s not pushed: %d, and GitHub has others" % (branch, own)


def is_of(folder, url):
    """True when the folder is a clone of the repository at url, by whichever of its addresses."""
    return origin(folder).lower() == repository(url).lower()


def clone(url, folder):
    """Clone url into folder, whole or not at all: beside it first. Why: one cut off half way lacks files, which reads
    as the person having deleted them, and so would be left alone for good."""
    github("ls-remote", url, "HEAD")  # Why first: a GitHub that never answers costs a minute here, and ten in the clone
    beside = folder.with_name(folder.name + ".claude-setup-new")
    if beside.exists():  # an earlier run's, cut off
        for path in (beside / ".git/objects").rglob("*"):
            path.chmod(0o700)  # git writes them read-only, which on Windows no delete gets past
        shutil.rmtree(beside)
    github("clone", "--quiet", url, beside, timeout=600)
    if folder.exists():
        folder.rmdir()  # empty, as look() found it; Windows renames nothing onto a folder
    beside.rename(folder)


def has(folder, tip):
    """True when the branch checked out there holds the commit."""
    return commands.run("git", "-C", folder, "merge-base", "--is-ancestor", tip, "HEAD").returncode == 0


def github(*args, timeout=60):
    """What git says that talks to GitHub: signed in as the GitHub CLI is and in no other way, and never asking."""
    gh = commands.find("gh")
    if not gh:
        raise commands.CommandFailed("gh not found on PATH")
    # Why gh by its full path: git runs the helper in a shell of its own, which on Windows finds no .cmd by a bare name.
    # The empty helper before it drops those of the person's git config, a password store's window among them.
    signed_in = {"GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "credential.helper", "GIT_CONFIG_VALUE_0": "",
                 "GIT_CONFIG_KEY_1": "credential.helper",
                 "GIT_CONFIG_VALUE_1": "!%s auth git-credential" % shlex.quote(Path(gh).as_posix())}
    # Why both: an askpass program, a window too, is asked whatever GIT_TERMINAL_PROMPT says. An empty one asks nobody.
    never_asking = {"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": ""}
    said = commands.output("git", *args, env={**signed_in, **never_asking}, timeout=timeout)
    return said.decode("utf-8", "replace").strip()


PART = Wiki()
