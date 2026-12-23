"""The move from install.ps1, the installer a Windows PC had before this one: what the person chose there is carried over
into the config, which that installer had none of."""
import contextlib
import os
from pathlib import Path

from .. import commands, designer, launchers, memory, plugins, projects, report, synced, wiki
from ..part import Part
from ..report import FAIL, OK, Row

# Where every install.ps1 kept the wiki. Only the later ones record it, as wikiFolder.
WIKI = "C:\\dev\\agent-wiki"


class Move(Part):
    name = "Move from install.ps1"
    order = 90  # after the parts that write the new commands, so that the PC is never without them

    def on(self, run):
        return os.name == "nt" and run.state.old_installer_ran()

    def earlier(self, run):
        if os.name != "nt" or not run.state.moving():
            return {}
        held, said = run.state.values, {projects.PROJECTS.key: []}
        for clone in held.get("sharedMemoryClones") or ():
            with contextlib.suppress(ValueError):  # one at a time, as one that is no folder would cost them all
                said[projects.PROJECTS.key] += projects.PROJECTS.stored([clone])
        wiki_folder = Path(held.get("wikiFolder") or WIKI)
        # It had both in C:\dev, whatever other folders the person has.
        said.update(wikiFolder=str(wiki_folder), projectsFolder=str(wiki_folder.parent))
        with contextlib.suppress(commands.CommandFailed):  # no clone there, or no git
            said["wikiUrl"] = "https://github.com/" + wiki.origin(wiki_folder)
        said.update(self.synced_folder(run))
        if (run.claude / "designer-settings.json").exists():
            said[designer.OPTION.key] = True
        with contextlib.suppress(commands.CommandFailed):  # no claude to ask
            if plugins.find(run, plugins.BETTER_TUI).state != plugins.MISSING:
                said["betterTui"] = True
        return said

    def synced_folder(self, run):
        """The choice of it: the folder the setup's own clone shares its memory through, else the one install.ps1 makes in
        OneDrive, or none on a PC without OneDrive, where it shares nothing. Empty where only the person can say."""
        clone = memory.main_checkout(Path(run.state.values["repo"]))
        value = memory.local_settings(clone).get(memory.KEY)
        kept = memory.named(value, run, clone) if isinstance(value, str) else None
        if kept and kept.name == memory.FOLDER:
            return {synced.SYNCED_FOLDER.key: str(kept.parent)}
        onedrive = os.environ.get("OneDrive")
        if not onedrive or not os.path.isdir(onedrive):
            return {synced.SYNCED_FOLDER.key: None}
        made = Path(onedrive, "Claude")
        return {synced.SYNCED_FOLDER.key: str(made)} if made.is_dir() else {}

    def install(self, run):
        for path in self.old_commands():
            with run.step(self, run.show(path)):
                new = launchers.folder(run) / path.name
                if not new.is_file() and (path.stem != "designer" or run.choices.get(designer.OPTION.key)):
                    raise FileNotFoundError("it stays, as %s is not there yet" % run.show(new))
                run.back_up(path)
                path.unlink()
                report.line("took away %s, a command of install.ps1's" % run.show(path))

    def rows(self, run):
        left = ", ".join(path.name for path in self.old_commands())
        return [Row("Old commands", "none of install.ps1's in " + run.show(old_folder()), left or "none",
                    FAIL if left else OK)]

    def old_commands(self):
        """Those still there. Their folder stays, and its place on the user's Path: the designer's vtracer is in it."""
        return [path for path in (old_folder() / (name + end) for name in ("lead", "designer") for end in ("", ".cmd"))
                if path.is_file()]


def old_folder():
    return designer.tools() / "bin"


PART = Move()
