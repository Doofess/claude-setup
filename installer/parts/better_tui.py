"""better-tui, where the person chose to have it: installed once, from its own marketplace. From then on that marketplace
and the person are in charge of it: no run updates it, turns it on or off or takes it away (#512)."""
from .. import commands, plugins
from ..options import YesNo
from ..part import Part
from ..plugins import BETTER_TUI
from ..report import KEPT


class BetterTui(Part):
    name = "better-tui"
    order = 75
    options = (YesNo("betterTui", "Have better-tui, a status bar and session cards for Claude Code"),)

    def on(self, run):
        return run.choices["betterTui"]

    def install(self, run):
        found = plugins.find(run, BETTER_TUI)
        if found.state != plugins.MISSING:
            return
        try:
            plugins.install(run, self, BETTER_TUI)
        except commands.CommandFailed as failed:
            # Why only now: Claude Code installs an older version that fits where the marketplace has one tagged.
            old = plugins.too_old(run, BETTER_TUI, found)
            if not old:
                raise
            raise commands.CommandFailed("%s: %s (%s)" % (old, plugins.UPDATE, failed)) from failed

    def rows(self, run):
        return [plugins.row(run, self.name, BETTER_TUI, "installed", off=KEPT, floor=True)]


PART = BetterTui()
