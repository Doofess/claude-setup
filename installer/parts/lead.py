"""The `lead` command in ~/.local/bin, that folder on PATH, and the lead plugin's copy, which the command loads."""
from .. import launchers, on_path, shells
from ..part import Part
from ..plugin_copy import PluginCopy

PLUGIN = PluginCopy("lead")


class Lead(Part):
    name = "Lead command"
    order = 40
    options = (on_path.OPTION,)

    def files(self, run):
        return {**launchers.wrappers(run, "lead"), **launchers.launcher(run)}

    def roots(self, run):
        return (launchers.folder(run),)

    def install(self, run):
        launchers.make_runnable(run, "lead")
        # The copy before the PATH: a fault there leaves a lead that starts by its full path.
        PLUGIN.install(run)
        on_path.put(run)

    def rows(self, run):
        return [PLUGIN.row(run, "Lead plugin copy"), launchers.row(run, "Lead launcher", run.files(self), "lead"),
                *on_path.rows(run, "lead"), shells.python_row()]


PART = Lead()
