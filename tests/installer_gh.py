"""The scratch PC's signed-in GitHub CLI, for each part of the new installer that asks it whose account it has: its
tests/installer_parts file says `answer(pc)`, and all of them get the same one."""
import json

ACCOUNT = {"login": "someone", "id": 42, "name": "Zoë One"}


def says(account):
    """A fake gh's answer to `gh api user`: the account's JSON in UTF-8, as gh writes it."""
    return "sys.stdout.buffer.write(%r)" % json.dumps(account, ensure_ascii=False).encode("utf-8")


def answer(pc, account=ACCOUNT):
    pc.answer("gh", ["api", "user"], says(account))
