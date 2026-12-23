"""The person's other projects, each clone named once with --project: the plugins its settings files turn on, its memory
in the synced folder and its commit identity."""
import functools

from .. import commands, identity, jsonfile, marketplace, memory, plugins, projects, report, synced
from ..part import Part
from ..report import FAIL, KEPT, OK, Row


class Projects(Part):
    """The state file has two lists of this part's, each of lead plugins by id: plugins, those the setup installed, and
    unfinished, those of them it has not turned off yet."""

    name = "Projects"
    order = 78  # after the parts that install a plugin on every PC, which a project may turn on too
    options = (projects.PROJECTS, synced.SYNCED_FOLDER)

    def on(self, run):
        # Why without a project too: a plugin that is still on would load in every session of the PC.
        return bool(projects.folders(run) or run.noted(self).get("unfinished"))

    def ours(self, run):
        """The lead plugins the setup installed: install.ps1's own list, leadPlugins, until this part has one."""
        return run.noted(self).get("plugins", run.state.values.get("leadPlugins") or [])

    # ---- The run ----
    def install(self, run):
        if self.ours(run):
            run.note(self, plugins=self.ours(run))
        self.tidy(run)
        for folder in projects.folders(run):
            if folder.is_dir():
                self.set_up(run, folder)
            else:
                report.line("%s is not there, so nothing is done for it" % run.show(folder))
        self.tidy(run)

    def set_up(self, run, folder):
        """Each thing a step of its own, as one that fails stops none of the others."""
        def step(what):
            return run.step(self, "%s: %s" % (run.show(folder), what))

        with step("Project plugins"):
            wanted = projects.tracked(folder).plugins
            there = plugins.look(run, folder) if wanted else []
            for plugin in wanted:
                with step(plugin.id):
                    if plugins.find(run, plugin, folder, lambda *_: there).state == plugins.MISSING:
                        plugins.install_in(run, folder, plugin)
        with step("Lead plugins"):
            lead = projects.leads(folder)
            for plugin in lead.plugins if lead else ():
                with step(plugin.id):
                    self.keep_off(run, plugin)
        if synced.chosen(run):
            with step("Shared memory"):
                memory.share(run, folder)
        with step("Commit identity"):
            identity.give(run, memory.main_checkout(folder))

    def keep_off(self, run, plugin):
        """Have a lead's plugin at user level and off there, where the lead's own sessions turn it on. Why one that is
        on and not the setup's stays on: the person put it there."""
        state = plugins.find(run, plugin).state
        if state == plugins.MISSING:
            # Before the install, which turns it on: a run that is cut off there is finished by the next (#305).
            run.note(self, unfinished=sorted({*run.noted(self).get("unfinished", ()), plugin.id}))
            plugins.install(run, self, plugin)
            state = plugins.find(run, plugin).state
        if state == plugins.ON and plugin.id in self.ours(run):
            plugins.switch(run, plugin, on=False)

    def tidy(self, run):
        """Turn off what a run could not, cut off or refused, and forget each plugin that is gone: one of that name is
        the person's own from then on."""
        installed, unfinished = self.ours(run), run.noted(self).get("unfinished", [])
        if not installed and not unfinished:
            return
        with run.step(self, "Lead plugins"):
            there = plugins.look(run)
            state = {id: plugins.find(run, plugins.Plugin(id, ""), look=lambda *_: there).state
                     for id in {*installed, *unfinished}}
            for id in unfinished:
                if state[id] == plugins.ON:
                    plugins.switch(run, plugins.Plugin(id, ""), on=False)
            # Why an empty list stays: without one, install.ps1's would count again.
            run.note(self, unfinished=None, plugins=[id for id in installed if state[id] != plugins.MISSING])

    # ---- The table ----
    def rows(self, run):
        look = functools.cache(plugins.look)  # nothing changes from here on
        rows, named = [], set()
        for folder in projects.folders(run):
            try:
                rows += self.project_rows(run, folder, look, named)
            # Caught here, as one clone that cannot be read must not hide the others' rows.
            except (commands.CommandFailed, jsonfile.Unreadable, OSError, ValueError) as error:
                rows.append(Row(run.show(folder), "a project that can be read", "unreadable: %s" % error, FAIL))
        return rows + [plugins.row(run, id, plugins.Plugin(id, ""), "not on", on=FAIL, off=OK, missing=OK, look=look)
                       for id in run.noted(self).get("unfinished", ()) if id not in named]

    def project_rows(self, run, folder, look, named):
        """The rows of one project, each named by its folder. named gets the lead plugins they are about."""
        def name(what):
            return "%s: %s" % (run.show(folder), what)

        if not folder.is_dir():
            # Why no failure: a clone the person took away is no fault of the PC's, and every later run would end in one.
            return [Row(run.show(folder), "a project's clone", "not there: clone it again, or forget it with "
                        + run.checkout.command(projects.PROJECTS.no_flag, str(folder)), KEPT)]
        rows, lead, tracked = [], projects.leads(folder), projects.tracked(folder)
        if lead:
            rows.append(Row(name("Lead settings"), "one .claude/<name>-settings.json with its .claude/agents/<name>.md, "
                            "with nothing in it that is this PC's to set", lead.fault or "%s is one" % lead.file.name,
                            FAIL if lead.fault else OK,
                            "put it right in the project's files, then run the installer" if lead.fault else ""))
            if lead.plugins or not lead.fault:
                rows += self.plugin_rows(name, "Lead plugins", "installed and off at user scope", lead) or [
                    self.lead_row(run, name(plugin.id), plugin, source, look) for plugin, source in lead.plugins.items()]
                named.update(plugin.id for plugin in lead.plugins)
        rows += self.plugin_rows(name, "Project plugins", "installed at project scope", tracked) or [
            come_from(run, plugins.row(run, name(plugin.id), plugin, "installed", off=KEPT, project=folder, look=look),
                      plugin, source) for plugin, source in tracked.plugins.items()]
        if synced.chosen(run):
            rows.append(memory.row(run, folder, name("Shared memory")))
        clone = memory.main_checkout(folder)
        if (clone / ".git").exists():  # a folder that is no clone has no commits to put a name to
            rows.append(identity.row(run, name("Commit identity"), clone))
        return rows

    def plugin_rows(self, name, what, how, found):
        """The one row of a settings file with no plugin to install; none for one that has."""
        if found.plugins:
            return []
        expected = "each plugin %s turns on %s" % (found.file.name, how)
        if found.fault:
            return [Row(name(what), expected, found.fault, FAIL, "put it right, then run the installer")]
        return [Row(name(what), expected, "none" + (found.left and "; " + found.left), OK)]

    def lead_row(self, run, name, plugin, source, look):
        ours = plugin.id in self.ours(run)
        row = plugins.row(run, name, plugin, "installed and off", on=FAIL if ours else KEPT, off=OK, look=look)
        if row.status == KEPT:
            row = row._replace(actual=row.actual + ", installed by you, so it stays on")
        return come_from(run, row, plugin, source)


def come_from(run, row, plugin, source):
    """The row of an installed plugin, failing where its marketplace is not the one the project's settings give."""
    if row.status == FAIL or not source:
        return row
    found = marketplace.astray(run, plugin.marketplace, source)
    return row._replace(actual="%s; %s" % (row.actual, found[0]), status=FAIL, repair=found[1]) if found else row


PART = Projects()
