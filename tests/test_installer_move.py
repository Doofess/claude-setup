"""The first run of the new installer on a PC that install.ps1 set up (#534, spec #512), at its command line: what that PC
chose is carried over, the old commands go, and nothing of the person's moves. install.ps1's own half, standing down from
then on, is in tests/test_install.py. The scratch PC is tests/installer_harness.py's, with what an install.ps1 of
2026-12 leaves on it, as read on a PC it had set up."""
import json
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import installer_plugin_cli
from installer_harness import EVERY_PART, WINDOWS, InstallerTest
from installer_parts import project as projects
from installer_parts import terminals, wiki

OLD_LAUNCHERS = ("designer", "designer.cmd", "lead", "lead.cmd")
CARRIED = "Your choices, as this PC had them before"
# What it put in the profile of each PowerShell.
OLD_BLOCK = """# >>> claude-setup
if ((Get-Location).Path -eq "$env:SystemRoot\\System32") { Set-Location C:\\dev }
# <<< claude-setup
"""
# The real attrib, which only a scratch folder is given.
ATTRIB = ("import os, subprocess\nsys.exit(subprocess.run([os.path.join(os.environ['SYSTEMROOT'], 'System32', "
          "'attrib.exe'), *args]).returncode)")


class OldPC(InstallerTest):
    """A PC that install.ps1 set up, on which install.py never ran. Its wiki is recorded in the scratch projects folder:
    a PC that records none has it in the real C:\\dev, so a test takes the record away only where every answer is typed."""

    def setUp(self):
        super().setUp()
        self.pc.never_chose()
        self.site = self.pc.projects / projects.SITE
        self.wiki = self.pc.projects / "agent-wiki"
        self.synced = self.pc.home / "OneDrive/Claude"
        self.bin = self.pc.home / "AppData/Local/designer-tools/bin"
        self.local = {clone: clone / ".claude/settings.local.json" for clone in (self.pc.clone, self.site)}
        self.pc.env["OneDrive"] = str(self.synced.parent)
        self.pc.fake("attrib", ATTRIB)
        self.pc.put("memory/MEMORY.md", "- [A page](a-page.md)\n", under=self.synced)
        self.pc.put("memory/a-page.md", "what Claude remembers\n", under=self.synced)
        self.pc.put("keybindings.json", '{"bindings": []}\n', under=self.synced)
        self.pc.put(".claude/keybindings.json", '{"bindings": []}\n')
        for settings in self.local.values():
            if settings.parents[1].is_dir():
                self.pc.put(settings.name, json.dumps({"autoMemoryDirectory": str(self.synced / "memory")}),
                            under=settings.parent)
        for name in (*OLD_LAUNCHERS, "vtracer.exe"):
            self.pc.put(name, "install.ps1's\n", under=self.bin)
        self.pc.put(".claude/designer-settings.json", '{"effortLevel": "high"}\n')
        self.pc.put(".claude.json", '{"numStartups": 9}\n')
        if (wiki.github(self.pc) / "someone").is_dir():  # only the wiki part's PC has a GitHub with the wiki on it
            self.pc.git("clone", "-q", wiki.URL, str(self.wiki), at=self.pc.projects)
        self.state = {"cleanSlate": "2026-10-23", "skillOverrides": {}, "repo": str(self.pc.clone),
                      "sharedMemoryClones": [str(self.site)], "wikiFolder": str(self.wiki)}
        self.records()

    def records(self, *gone, **values):
        """Have install.ps1's state file hold these too, and lack the keys gone."""
        self.state = {key: value for key, value in {**self.state, **values}.items() if key not in gone}
        self.pc.put(".claude/claude-setup-state.json", json.dumps(self.state))

    def shared(self):
        """What the synced folder holds, and where each clone's settings keep its memory."""
        files = {path: path.read_bytes() for path in self.synced.rglob("*") if path.is_file()}
        return files, [json.loads(path.read_text("utf-8")) for path in self.local.values()]

    def claude(self, *args):
        """The person's own `claude plugin` command, which works."""
        done = subprocess.run([shutil.which("claude", path=self.pc.env["PATH"]), "plugin", *args], env=self.pc.env,
                              cwd=self.pc.projects, capture_output=True)
        self.assertEqual(done.returncode, 0, done)

    def has_better_tui(self):
        self.claude("marketplace", "add", "Doofess/better-tui", "--scope", "user")
        self.claude("install", installer_plugin_cli.BETTER_TUI, "--scope", "user")

    def installed(self, *args, **how):
        ran = self.pc.install(*args, **how)
        self.assertEqual(ran.code, 0, ran)
        return ran


@unittest.skipUnless(WINDOWS, "install.ps1 set up Windows PCs alone")
class WholeMoveTest(OldPC):
    PARTS = EVERY_PART

    def test_a_first_run_without_a_terminal_carries_the_pcs_choices_over(self):
        self.has_better_tui()
        before = self.pc.snapshot()
        self.assertEqual([row["actual"] for row in self.pc.checked()["rows"]], ["this PC is not set up yet"])
        self.assertUnchanged(before)
        shared = self.shared()
        self.installed()
        self.assertEqual(self.pc.choices(), {
            "projectsFolder": str(self.pc.projects), "wikiUrl": "https://github.com/someone/notes",
            "wikiFolder": str(self.wiki), "syncedFolder": str(self.synced), "betterTui": True, "designer": True,
            "projects": [str(self.site)]})
        self.assertEqual([row for row in self.pc.checked()["rows"] if row["status"] == "FAIL"], [])
        self.assertEqual(self.shared(), shared)
        before = self.pc.snapshot()
        self.assertNotIn(CARRIED, self.installed().out)
        self.assertUnchanged(before)


@unittest.skipUnless(WINDOWS, "install.ps1 set up Windows PCs alone")
class ChoicesTest(OldPC):
    """What the PC chose with install.ps1: an answer where nobody can be asked, and the offer where someone can."""

    PARTS = ("better_tui", "lead", "memory", "move", "project", "wiki")

    def test_a_project_named_in_the_first_run_joins_the_ones_the_pc_had(self):
        other = projects.clone(self.pc, "other", {"README.md": "x\n"})
        self.installed("--no-better-tui", "--project", str(other))
        self.assertEqual(self.pc.choices()["projects"], [str(self.site), str(other)])

    def missing(self):
        """The options a run without a terminal stops for, by their first flag; it wrote nothing."""
        before = self.pc.snapshot()
        ran = self.pc.install()
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        self.assertUnchanged(before)
        return [line.split()[0] for line in ran.err.splitlines() if line.startswith("  --")]

    def test_what_nobody_ever_chose_there_is_the_one_thing_missing(self):
        self.assertEqual(self.missing(), ["--better-tui"])  # it is not installed, so nothing says they want it

    def test_a_person_at_the_terminal_is_offered_what_the_pc_had(self):
        self.has_better_tui()
        self.records("wikiFolder")  # an older install.ps1's, which had the wiki in C:\dev all the same
        ran = self.installed(typed=[str(self.pc.projects), wiki.URL, str(self.wiki), "", ""])
        for offer in ("are in [C:\\dev]: ", "is to be in [C:\\dev\\agent-wiki]: ", "[%s, or none]: " % self.synced,
                      "for Claude Code [Y/n]: "):
            self.assertIn(offer, ran.out)
        self.assertEqual(self.pc.choices(), {
            "projectsFolder": str(self.pc.projects), "wikiUrl": wiki.URL, "wikiFolder": str(self.wiki),
            "syncedFolder": str(self.synced), "betterTui": True, "projects": [str(self.site)]})

    def test_the_synced_folder_is_the_one_the_setups_clone_shares_its_memory_through(self):
        moved = self.pc.home / "elsewhere/Claude"
        self.pc.put("settings.local.json", json.dumps({"autoMemoryDirectory": str(moved / "memory")}),
                    under=self.pc.clone / ".claude")
        self.pc.put("memory/MEMORY.md", "", under=moved)
        self.installed("--no-better-tui", "--no-project", str(self.site))
        self.assertEqual(self.pc.choices()["syncedFolder"], str(moved))

    def test_a_clone_that_shares_nothing_yet_leaves_it_to_onedrive(self):
        self.local[self.pc.clone].unlink()
        with self.subTest("the folder install.ps1 made there"):
            self.assertEqual(self.missing(), ["--better-tui"])
        with self.subTest("none there"):
            self.pc.env["OneDrive"] = str(self.pc.projects)
            self.assertEqual(self.missing(), ["--synced-folder", "--better-tui"])
        with self.subTest("no OneDrive, so install.ps1 shared nothing"):
            del self.pc.env["OneDrive"]
            self.assertEqual(self.missing(), ["--better-tui"])
            self.installed("--no-better-tui")
            self.assertIsNone(self.pc.choices()["syncedFolder"])

    def test_settings_of_the_clone_that_cannot_be_read_stop_the_run_by_name(self):
        self.local[self.pc.clone].write_text("{")
        self.assertEqual(self.missing(), [])
        self.assertIn("settings.local.json", self.pc.install().err)

    def test_the_run_says_what_it_kept_without_asking(self):
        gone = str(self.pc.projects / "gone")
        self.records(sharedMemoryClones=[str(self.site), "no full path", gone, 7])
        ran = self.installed("--no-better-tui")
        self.assertEqual(self.pc.choices()["projects"], [str(self.site), gone])  # one that is no folder costs no other
        kept = ran.out[ran.out.index("==> " + CARRIED):].split("==> ")[1].splitlines()[1:]
        self.assertEqual([line.split(None, 1) for line in kept], [
            ["projectsFolder", str(self.pc.projects)], ["wikiUrl", "https://github.com/someone/notes"],
            ["wikiFolder", str(self.wiki)], ["syncedFolder", str(self.synced)],
            ["projects", "%s, %s" % (self.site, gone)]])
        self.assertEqual(self.pc.row(gone)["status"], "kept")


@unittest.skipUnless(WINDOWS, "install.ps1 set up Windows PCs alone")
class WhatItDidTest(OldPC):
    """What install.ps1 put on the PC is the setup's from the first run on, and no person's."""

    PARTS = ("lead", "move", "project", "terminals")

    def lead_plugin_on(self):
        return json.loads((self.pc.home / ".claude/settings.json").read_text("utf-8"))["enabledPlugins"][projects.LEADS]

    def test_a_leads_plugin_it_installed_is_turned_off_again_until_it_has_gone_once(self):
        self.records(leadPlugins=[projects.LEADS])
        self.claude("marketplace", "add", "team/tools", "--scope", "user")
        self.claude("install", projects.LEADS, "--scope", "user")
        for _ in range(2):
            self.installed()
            self.assertFalse(self.lead_plugin_on())
            self.claude("enable", projects.LEADS, "--scope", "user")
        self.claude("uninstall", projects.LEADS, "--scope", "user")
        other = projects.clone(self.pc, "other", {"README.md": "x\n"})
        self.installed("--no-project", str(self.site), "--project", str(other))
        self.claude("install", projects.LEADS, "--scope", "user")  # from here on it is the person's own
        self.installed("--project", str(self.site))
        self.assertTrue(self.lead_plugin_on())

    def test_a_start_folder_it_set_follows_the_projects_folder_from_now_on(self):
        def starts():
            settings = (self.pc.home / terminals.TERMINAL).read_text("utf-8")
            return json.loads(settings.partition("\n")[2])["profiles"]["defaults"].get("startingDirectory")

        def pc_starts_in(folder):
            self.pc.put(terminals.TERMINAL, terminals.TERMINAL_SETTINGS.replace(
                '"defaults": {}', '"defaults": {"startingDirectory": %s}' % json.dumps(folder)))

        profile = self.pc.put("Documents/PowerShell/Microsoft.PowerShell_profile.ps1", OLD_BLOCK)
        pc_starts_in("C:\\dev")
        self.installed()
        self.assertEqual(starts(), str(self.pc.projects))
        self.assertEqual(profile.read_text("utf-8").count("# >>> claude-setup"), 1)
        self.assertIn(str(self.pc.projects), profile.read_text("utf-8"))
        for name in ("claude-setup.json", "claude-setup-state.json"):
            (self.pc.home / ".claude" / name).unlink()
        self.records()
        pc_starts_in("D:\\mine")  # install.ps1 left a folder the person had set, and so does this
        self.installed()
        self.assertEqual(starts(), "D:\\mine")


@unittest.skipUnless(WINDOWS, "install.ps1 set up Windows PCs alone")
class LaunchersTest(OldPC):
    """The commands of install.ps1, in %LOCALAPPDATA%\\designer-tools\\bin, which this installer keeps in ~/.local/bin."""

    PARTS = ("designer", "lead", "move")

    def setUp(self):
        super().setUp()
        (self.pc.folder / "user-path").write_text(str(self.bin), "utf-8")

    def left(self):
        return sorted(path.name for path in self.bin.iterdir())

    def test_the_four_go_and_their_folder_stays_with_vtracer_and_its_place_on_path(self):
        self.installed()
        self.assertEqual(self.left(), ["vtracer.exe"])
        self.assertEqual((self.pc.folder / "user-path").read_text("utf-8"),
                         "%s;%s" % (self.bin, self.pc.home / ".local/bin"))
        [stamp] = (self.pc.home / ".claude/backups").iterdir()
        self.assertEqual(sorted(path.name for path in stamp.rglob("*/designer-tools/bin/*")), sorted(OLD_LAUNCHERS))
        self.assertEqual(self.pc.row("Old commands")["status"], "ok")
        for command in ("lead", "designer"):
            self.assertEqual(self.pc.row("%s in cmd" % command)["status"], "ok")

    def test_one_whose_successor_could_not_be_written_stays_until_the_next_run(self):
        blocked = self.pc.put(".local/bin/lead.cmd/in-the-way", "").parent
        ran = self.pc.install()
        self.assertEqual((ran.code, self.left()), (1, ["lead.cmd", "vtracer.exe"]), ran)
        self.assertIn("~/.local/bin/lead.cmd is not there yet", ran.out)
        row = self.pc.row("Old commands")
        self.assertEqual((row["status"], row["actual"]), ("FAIL", "lead.cmd"))
        shutil.rmtree(blocked)
        self.installed()
        self.assertEqual(self.left(), ["vtracer.exe"])

    def test_the_designers_go_from_a_pc_whose_person_wants_no_designer_any_more(self):
        self.installed("--no-designer")
        self.assertEqual(self.left(), ["vtracer.exe"])
        self.assertFalse((self.pc.home / ".local/bin/designer.cmd").exists())


@unittest.skipIf(WINDOWS, "what a first run does where install.ps1 never set a PC up")
class ElsewhereTest(OldPC):
    PARTS = ("lead", "memory", "move", "project", "wiki")

    def test_a_first_run_takes_nothing_for_a_choice_and_moves_nothing(self):
        before = self.pc.snapshot()
        ran = self.pc.install()
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        self.assertUnchanged(before)
        for flag in ("--projects-folder", "--wiki-url", "--wiki-folder", "--synced-folder"):
            self.assertIn("\n  %s " % flag, ran.err)
        ran = self.installed("--projects-folder", str(self.pc.projects), "--wiki-url", wiki.URL, "--wiki-folder",
                             str(self.wiki), "--no-synced-folder", "--shell-profile-line")
        self.assertNotIn("install.ps1", ran.out)
        self.assertNotIn("projects", self.pc.choices())
        self.assertEqual(sorted(path.name for path in self.bin.iterdir()), sorted([*OLD_LAUNCHERS, "vtracer.exe"]))


if __name__ == "__main__":
    unittest.main()
