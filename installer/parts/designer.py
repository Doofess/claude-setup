"""The designer, where the person chose to have it: the `designer` command in ~/.local/bin, the settings file and the
designer plugin's copy it starts with, the two third-party plugins that file turns on, and the folder of the taste notes.
Its tools are a part of their own."""
from .. import designer, jsonfile, launchers, on_path, pinned, plugins, report, synced
from ..part import Part
from ..plugin_copy import PluginCopy
from ..report import FAIL, KEPT, OK, Row
from ..run import SAME

COPY = PluginCopy("designer")
NOTES = "designer"  # the taste notes' folder in the synced one; the plugin's taste skill reads it there and nowhere else
FRONTEND_DESIGN = plugins.Plugin("frontend-design@claude-plugins-official", "anthropics/claude-plugins-official")
LOGO_DESIGN = "logo-design@logo-design-skill"
# The commit whose scripts were read on 2026-12-04, before it was let in. A new one needs a read of its own first.
LOGO_DESIGN_COMMIT = "e9eaddc07895575253d6663320354a708f53e955"


def logo_design():
    return pinned.PinnedPlugin(LOGO_DESIGN, "https://github.com/kaankiziltug/logo-design-skill", LOGO_DESIGN_COMMIT,
                               designer.tools() / "logo-design-skill")


class Designer(Part):
    name = "Designer"
    order = 80  # after the settings file is merged, as `claude plugin` keeps its switches in it
    old_installer = True
    options = (designer.OPTION, synced.SYNCED_FOLDER)

    def on(self, run):
        return run.choices[designer.OPTION.key]

    def files(self, run):
        return {**launchers.wrappers(run, "designer"), **self.settings(run)}

    def roots(self, run):
        return launchers.folder(run), run.claude

    def settings(self, run):
        """The settings file, path to bytes. Why the effort is in it: a session started with --agent ignores the agent's
        own (2.1.336)."""
        values = {"effortLevel": "high", "enabledPlugins": {LOGO_DESIGN: True, FRONTEND_DESIGN.id: True}}
        return {run.claude / "designer-settings.json": jsonfile.text(values).encode("ascii")}

    def install(self, run):
        # A step each: a synced folder that is away, or no network, costs nothing but what needs it.
        with run.step(self, "the plugin's copy"):
            COPY.install(run)
        with run.step(self, "the taste notes"):
            if synced.chosen(run) and not (synced.make(run) / NOTES).is_dir():
                (synced.folder(run) / NOTES).mkdir()
                report.line("made " + run.show(synced.folder(run) / NOTES))
        logo = logo_design()
        with run.step(self, "logo-design's checkout"):
            logo.pin(run)
        with run.step(self, LOGO_DESIGN):
            # Where it is not pinned, the step before has said why, and nothing is installed from there.
            self.have_off(run, logo.plugin, may_install=logo.look(run)[0] == pinned.SAME)
        with run.step(self, FRONTEND_DESIGN.id):
            self.have_off(run, FRONTEND_DESIGN)

    def have_off(self, run, plugin, may_install=True):
        """Have it installed, and off whoever turned it on, as install.ps1 does: the settings file turns it on for the
        designer's sessions, and every other would pay for it too."""
        state = plugins.find(run, plugin).state
        if state == plugins.MISSING and may_install:
            plugins.install(run, self, plugin)
            state = plugins.ON
        if state == plugins.ON:
            plugins.switch(run, plugin, on=False)

    def rows(self, run):
        [(settings, wanted)] = self.settings(run).items()
        state = run.compare(settings, wanted)
        logo = logo_design()
        return [COPY.row(run, "Designer plugin copy"),
                Row("Designer settings", "the setup's own, in " + run.show(settings), state,
                    OK if state == SAME else FAIL),
                launchers.row(run, "Designer launcher", launchers.wrappers(run, "designer"), "designer"),
                *on_path.rows(run, "designer"), self.notes_row(run), logo.row(run, "logo-design checkout"),
                *(plugins.row(run, plugin.id.partition("@")[0] + " plugin", plugin, "installed and off", on=FAIL, off=OK)
                  for plugin in (logo.plugin, FRONTEND_DESIGN))]

    def notes_row(self, run):
        name = "Taste notes folder"
        if not synced.chosen(run):
            return Row(name, "a folder in the synced folder", "no synced folder on this PC, so the designer keeps no notes",
                       KEPT)
        folder = synced.folder(run) / NOTES
        return Row(name, run.show(folder), *(("there", OK) if folder.is_dir() else ("not there", FAIL)))


class NotSupported(Part):
    """The designer on macOS and Linux: a person who chooses it all the same is told, and gets nothing of it."""
    name = Designer.name
    order = Designer.order
    options = (designer.OPTION,)
    on = Designer.on

    def install(self, run):
        report.line("the designer is not supported on this system yet, so nothing was installed for it")


PART = Designer() if designer.SUPPORTED else NotSupported()
