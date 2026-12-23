"""Matt Pocock's skills, his plugin mattpocock-skills: on in every session of the PC."""
from .. import plugins
from ..part import Part

PLUGIN = plugins.Plugin("mattpocock-skills@claude-plugins-official", "anthropics/claude-plugins-official")


class MattPlugin(Part):
    name = "Matt Pocock plugin"  # his row's name too, which /setup:setup-check reads
    order = 70  # after the settings file is merged, as `claude plugin` keeps its switches in it

    def install(self, run):
        state = plugins.find(run, PLUGIN).state
        if state == plugins.MISSING:
            plugins.install(run, self, PLUGIN)
        elif state == plugins.OFF:
            plugins.switch(run, PLUGIN, on=True)

    def rows(self, run):
        return [plugins.row(run, self.name, PLUGIN, "installed and on")]


PART = MattPlugin()
