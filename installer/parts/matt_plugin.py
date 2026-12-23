"""Matt Pocock's skills, his plugin mattpocock-skills: on in every session of the PC."""
from .. import plugins
from ..part import Part
from ..plugins import MATT


class MattPlugin(Part):
    name = "Matt Pocock plugin"  # his row's name too, which /setup:setup-check reads
    order = 70  # after the settings file is merged, as `claude plugin` keeps its switches in it

    def install(self, run):
        state = plugins.find(run, MATT).state
        if state == plugins.MISSING:
            plugins.install(run, self, MATT)
        elif state == plugins.OFF:
            plugins.switch(run, MATT, on=True)

    def rows(self, run):
        return [plugins.row(run, self.name, MATT, "installed and on")]


PART = MattPlugin()
