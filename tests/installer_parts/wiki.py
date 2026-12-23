"""What installer/parts/wiki.py needs of a scratch PC (tests/installer_harness.py): a GitHub of its own, a folder that git
reads https://github.com/ as by the PC's own ~/.gitconfig, with one wiki on it; and a GitHub CLI that is signed in. That
git config names nobody, as on the owner's PCs: a commit identity comes from the installer, or from the test."""
import json

URL = "https://github.com/someone/notes.git"
GITCONFIG = '[url "%s/"]\n\tinsteadOf = https://github.com/\n'
ACCOUNT = {"login": "someone", "id": 42, "name": "Zoë One"}


def github(pc):
    return pc.folder / "github"


def other_pc(pc):
    """The wiki's clone on the person's other PC, from which a test pushes pages."""
    return pc.folder / "other-pc"


def says(account):
    """A fake gh's answer to `gh api user`: the account's JSON in UTF-8, as gh writes it."""
    return "sys.stdout.buffer.write(%r)" % json.dumps(account, ensure_ascii=False).encode("utf-8")


def prepare(pc):
    other = other_pc(pc)
    pc.put("index.md", "# Notes\n", under=other)
    pc.git("init", "-q", "-b", "main", at=other)
    pc.commit(at=other)
    pc.git("clone", "-q", "--bare", ".", str(github(pc) / "someone/notes.git"), at=other)
    pc.git("remote", "add", "origin", str(github(pc) / "someone/notes.git"), at=other)
    pc.put(".gitconfig", GITCONFIG % github(pc).as_posix())
    pc.answer("gh", ["auth", "git-credential"], "print('username=someone')\nprint('password=signed-in')")
    pc.answer("gh", ["api", "user"], says(ACCOUNT))
    pc.choose(wikiUrl=URL, wikiFolder=str(pc.projects / "notes"))
