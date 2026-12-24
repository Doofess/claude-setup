"""What installer/parts/project.py needs of a scratch PC (tests/installer_harness.py): `claude plugin`, a GitHub CLI that is
signed in, and one project, ~/../projects/site, set up before in the config alone. It has a lead agent, and each of its
settings files turns on a plugin of the team's marketplace."""
import json

import installer_gh
import installer_plugin_cli

SITE = "site"
TRACKED, LEADS = "lint@team-tools", "review@team-tools"
TEAM = {"team-tools": {"source": {"source": "github", "repo": "team/tools"}}}


def turns_on(*ids, markets=TEAM):
    """A settings file that turns these plugins on."""
    return json.dumps({"enabledPlugins": dict.fromkeys(ids, True), "extraKnownMarketplaces": markets}, indent=2) + "\n"


def clone(pc, name, files):
    """A project's clone in the projects folder, with these files and one commit; its folder."""
    at = pc.projects / name
    for file, text in files.items():
        pc.put(file, text, under=at)
    pc.git("init", "-q", "-b", "main", at=at)
    pc.commit(at=at)
    return at


def prepare(pc):
    site = clone(pc, SITE, {".claude/settings.json": turns_on(TRACKED), ".claude/site-settings.json": turns_on(LEADS),
                            ".claude/agents/site.md": "---\nname: site\n---\nLead.\n",
                            ".worktreeinclude": ".claude/settings.local.json\n"})
    pc.choose(projects=[str(site)], syncedFolder=str(pc.home / "Synced"))
    pc.env["COMPUTERNAME"] = "DESK"  # as the memory part's file has it, whose copies are named by it
    installer_plugin_cli.answer(pc)
    installer_gh.answer(pc)
