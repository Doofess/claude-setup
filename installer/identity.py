"""The commit identity of a clone: without one, an agent's first commit there fails with "Author identity unknown". On the
owner's PCs git has none for the whole PC, so each clone gets its own: give() sets it, row() says how it stands."""
import json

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


def account():
    """The identity of the GitHub CLI's account: its name, or its login where it has none, and its noreply address."""
    done = commands.run("gh", "api", "user", timeout=60)
    if done.returncode == SIGNED_OUT:
        raise CommandFailed("nobody is signed in to the GitHub CLI: gh auth login is the person's to run")
    if done.returncode:
        # Why the first line alone: those after it are advice, to set a token say, and an agent is never to handle one.
        said = done.stderr.decode("utf-8", "replace").strip().splitlines() or ["exit code %d" % done.returncode]
        raise CommandFailed("gh api user: " + said[0])
    try:
        user = json.loads(done.stdout.decode("utf-8", "replace"))
        return {"user.name": user.get("name") or user["login"],
                "user.email": "%d+%s@users.noreply.github.com" % (user["id"], user["login"])}
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise CommandFailed("gh api user gave no login and id") from error


def read(folder):
    """The identity git uses in the clone, from any config, by key; "" for what it has not."""
    return {key: output("git", "-C", folder, "config", "--default", "", "--get", key).decode("utf-8", "replace").strip()
            for key in KEYS}


def sign_in(run, reads=""):
    """The repair of a row that waits for the GitHub CLI's sign-in, by someone who may read the repository at `reads`.
    Why it says whose: an agent follows the repairs, and SETUP.md has it leave every sign-in to the person."""
    return "sign in with gh auth login (the person's to run, never an agent's)%s, then run %s" % (
        reads and ", as someone who may read " + reads, run.checkout.command())


def row(run, name, folder, reads=""):
    """The row of that name for the clone in folder, its repair with sign_in()'s `reads`. Only reads."""
    if not (folder / ".git").exists():
        return Row(name, EXPECTED, "no clone in %s" % folder, FAIL)
    try:
        said = read(folder)
    except CommandFailed as failed:  # caught here, as one clone git cannot read must not hide the other's row
        return Row(name, EXPECTED, "unreadable: " + " ".join(str(failed).split()), FAIL)
    missing = [key for key in KEYS if not said[key]]
    if not missing:
        return Row(name, EXPECTED, "%(user.name)s <%(user.email)s>" % said, OK)
    return Row(name, EXPECTED, ", ".join("no " + key for key in missing), FAIL, sign_in(run, reads))
