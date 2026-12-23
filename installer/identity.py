"""The commit identity of a clone: without one, an agent's first commit there fails with "Author identity unknown". On the
owner's PCs git has none for the whole PC, so each clone gets its own: give() sets it, row() says how it stands."""
import functools
import json
import shutil

from . import commands, report
from .commands import CommandFailed, output
from .report import FAIL, OK, Row

KEYS = ("user.name", "user.email")
EXPECTED = "user.name and user.email set"
SIGNED_OUT = 4  # the GitHub CLI's exit code when nobody is signed in (seen on 2.101.0)


def give(run, folder, like=None):
    """Set the name and the email the clone in folder has no value for, from any config, in that clone's own config: as
    the clone in the folder `like` has them, or else from the account the GitHub CLI is signed in to. Never a global
    write, a prompt or a value replaced (the owner, 2026-11-30 and 2026-12-23). CommandFailed when there is no account
    to ask; what `like` has not either stays missing, and row() says so."""
    if not (folder / ".git").exists():
        return
    missing = [key for key, value in read(folder).items() if not value]
    if not missing:
        return
    source = read(like) if like else account()
    for key in missing:
        if source[key]:
            output("git", "-C", folder, "config", "--local", key, source[key])
            report.line("set %s of %s from %s" % (key, run.show(folder),
                                                  run.show(like) if like else "your GitHub account"))


class NoSignIn(CommandFailed):
    """There is no account to ask before somebody signs in to the GitHub CLI, or does so again."""


def account():
    """The identity of the GitHub CLI's account: its name, or its login where it has none, and its noreply address."""
    user = signed_in()
    return {"user.name": user.get("name") or user["login"],
            "user.email": "%d+%s@users.noreply.github.com" % (user["id"], user["login"])}


def signed_in():
    """The account the GitHub CLI is signed in to, as GitHub has it; NoSignIn or another CommandFailed for none."""
    said = asked()
    if isinstance(said, CommandFailed):
        raise said
    return said


@functools.cache
def asked():
    """signed_in()'s account, or its failure. Once a run: three rows may want it, and no network costs a minute each."""
    if not shutil.which("gh"):
        return NoSignIn("gh not found on PATH")
    try:
        done = commands.run("gh", "api", "user", timeout=60)
    except CommandFailed as failed:
        return failed
    if done.returncode == SIGNED_OUT:
        return NoSignIn("nobody is signed in to the GitHub CLI: gh auth login is the person's to run")
    if done.returncode:
        # Why the first line alone: those after it are advice, to set a token say, and an agent is never to handle one.
        said = done.stderr.decode("utf-8", "replace").strip().splitlines() or ["exit code %d" % done.returncode]
        # 401: GitHub no longer takes the sign-in, one that ran out or was taken back.
        return (NoSignIn if "(HTTP 401)" in said[0] else CommandFailed)("gh api user: " + said[0])
    try:
        user = json.loads(done.stdout.decode("utf-8", "replace"))
        return {"login": str(user["login"]), "id": int(user["id"]), "name": user.get("name")}
    except (ValueError, KeyError, TypeError, AttributeError):
        return CommandFailed("gh api user gave no login and id")


def read(folder):
    """The identity git uses in the clone, from any config, by key; "" for what it has not."""
    return {key: output("git", "-C", folder, "config", "--default", "", "--get", key).decode("utf-8", "replace").strip()
            for key in KEYS}


def repair(run, reads=""):
    """The repair of a row that needs the GitHub CLI's account, by how that stands: the sign-in, as someone who may read
    the repository at `reads`, only where it is missing; "" where it is there, as running the installer does the rest.
    Why it says whose the sign-in is: an agent follows the repairs, and SETUP.md has it leave every one to the person."""
    try:
        signed_in()
    except NoSignIn:
        return "sign in with gh auth login (the person's to run, never an agent's)%s, then run %s" % (
            reads and ", as someone who may read " + reads, run.checkout.command())
    except CommandFailed as failed:
        return "GitHub did not say whose account the GitHub CLI has (%s): once it answers, run %s" % (
            failed, run.checkout.command())
    return ""


def row(run, name, folder, reads=""):
    """The row of that name for the clone in folder, with repair()'s `reads`. Only reads."""
    if not (folder / ".git").exists():
        return Row(name, EXPECTED, "no clone in %s" % folder, FAIL)
    try:
        said = read(folder)
    except CommandFailed as failed:  # caught here, as one clone git cannot read must not hide the other's row
        return Row(name, EXPECTED, "unreadable: " + " ".join(str(failed).split()), FAIL)
    missing = [key for key in KEYS if not said[key]]
    if not missing:
        return Row(name, EXPECTED, "%(user.name)s <%(user.email)s>" % said, OK)
    return Row(name, EXPECTED, ", ".join("no " + key for key in missing), FAIL, repair(run, reads))
