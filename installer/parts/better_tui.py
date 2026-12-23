"""better-tui, where the person chose to have it: installed once, from its own marketplace. From then on that marketplace
and the person are in charge of it: no run updates it, turns it on or off or takes it away (#512)."""
from .. import plugins
from ..options import YesNo
from ..part import Part
from ..report import KEPT

PLUGIN = plugins.Plugin("better-tui@rotemgrinhut", "Doofess/better-tui")


class BetterTui(Part):
    name = "better-tui"
    order = 75
    options = (YesNo("betterTui", "Have better-tui, a status bar and session cards for Claude Code"),)

    def on(self, run):
        return run.choices["betterTui"]

    def install(self, run):
        if plugins.find(run, PLUGIN).state == plugins.MISSING:
            plugins.install(run, self, PLUGIN)

    def rows(self, run):
        return [plugins.row(run, self.name, PLUGIN, "installed", off=KEPT)]


PART = BetterTui()
