"""The scratch PC's signed-in GitHub CLI, for each part of the new installer that asks it whose account it has: its
tests/installer_parts file says `answer(pc)`, and all of them get the same one."""
import json

ACCOUNT = {"login": "someone", "id": 42, "name": "Zoë One"}


def says(account):
    """A fake gh's answer to `gh api user`: the account's JSON in UTF-8, as gh writes it."""
    return "sys.stdout.buffer.write(%r)" % json.dumps(account, ensure_ascii=False).encode("utf-8")


def answer(pc, account=ACCOUNT):
    pc.answer("gh", ["api", "user"], says(account))


def signed_out(pc):
    """Nobody is signed in: what `gh api` then says and its exit code (seen on 2.101.0)."""
    pc.answer("gh", ["api", "user"], "sys.stderr.write(%r)\nsys.exit(4)" % (
        "To get started with GitHub CLI, please run:  gh auth login\n"
        "Alternatively, populate the GH_TOKEN environment variable with a GitHub API authentication token.\n"))
    pc.answer("gh", ["auth", "git-credential"], "sys.exit(1)")
