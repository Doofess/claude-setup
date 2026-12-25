"""The global rules: global/CLAUDE.md as ~/.claude/CLAUDE.md."""
from ..part import Part
from ..report import FAIL, OK, Row
from ..run import SAME


class Rules(Part):
    name = "Global rules"
    order = 10
    old_installer = True

    # Why no roots(): it is one file, which nothing drops, and the row fails on a commit without it.
    def files(self, run):
        rules = run.checkout.files("global").get("CLAUDE.md")
        return {} if rules is None else {run.claude / "CLAUDE.md": rules}

    def rows(self, run):
        states = [run.compare(path, data) for path, data in run.files(self).items()]
        actual = states[0] if states else "no global/CLAUDE.md in this commit"
        return [Row("Global rules file", "same as global/CLAUDE.md", actual, OK if actual == SAME else FAIL)]


PART = Rules()
