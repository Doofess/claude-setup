"""The saved workflows: each workflows/*.js in ~/.claude/workflows, where any other file is the person's."""
from ..part import Part
from ..report import FAIL, OK, Row
from ..run import SAME


class Workflows(Part):
    name = "Saved workflows"
    order = 30
    old_installer = True

    def files(self, run):
        return {run.claude / "workflows" / path: data for path, data in run.checkout.files("workflows").items()
                if path.endswith(".js") and "/" not in path}

    def roots(self, run):
        return (run.claude / "workflows",)

    def rows(self, run):
        states = {path.name: run.compare(path, data) for path, data in run.files(self).items()}
        actual = "; ".join("%s %s" % found for found in states.items()) or "no workflows/*.js in this commit"
        return [Row("Saved workflows", "each workflows/*.js the same in ~/.claude/workflows", actual,
                    OK if set(states.values()) <= {SAME} else FAIL)]


PART = Workflows()
