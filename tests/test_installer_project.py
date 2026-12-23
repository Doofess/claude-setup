"""The new installer's project part (#530, spec #512) at its command line: `--project <clone>` and every later run. The
scratch PC is tests/installer_harness.py's; its one project, site, is tests/installer_parts/project.py's, and its
`claude plugin` tests/installer_plugin_cli.py's. What is said here of Claude Code was seen on 2.1.357 (2026-12-23) in a
scratch home."""
import json
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import installer_plugin_cli
from installer_harness import InstallerTest
from installer_parts import project as share
from installer_parts.project import LEADS, TRACKED, turns_on
from installer_plugin_cli import MATT

AT_PROJECT = "installed and on at project scope"


class ProjectTest(InstallerTest):
    PARTS = ("project",)

    def setUp(self):
        super().setUp()
        self.site = self.pc.projects / share.SITE

    def clone(self, name, files=()):
        """Another project's clone, which the config does not name yet."""
        return share.clone(self.pc, name, {"README.md": "x\n", **dict(files)})

    def held(self, name):
        """What a JSON file of ~/.claude holds; nothing where it is missing."""
        path = self.pc.home / ".claude" / name
        return json.loads(path.read_text("utf-8")) if path.exists() else {}

    def installs(self, id):
        """Where the PC has the plugin: the folder of each project it is in, and "user"."""
        entries = self.held("plugins/installed_plugins.json").get("plugins", {}).get(id, [])
        return sorted(entry.get("projectPath", "user") for entry in entries)

    def changes(self):
        """The calls so far that change something, each as the person would type it after `claude plugin`."""
        return [" ".join(args[1:]) for args in self.pc.calls("claude") if "list" not in args]

    def row(self, project, what):
        """What the project's row says and its status."""
        row = self.pc.row("%s: %s" % (project, what))
        return row["actual"], row["status"]

    def claude(self, typed):
        """The person's own `claude plugin` command, which works."""
        found = shutil.which("claude", path=self.pc.env["PATH"])
        done = subprocess.run([found, "plugin", *typed.split()], env=self.pc.env, cwd=self.pc.projects,
                              capture_output=True)
        self.assertEqual(done.returncode, 0, done)

    def works_again(self):
        """The PC's claude answers as ever, after a test had a call to it fail."""
        self.pc.fake("claude")
        installer_plugin_cli.answer(self.pc)

    def installed(self, *args, **how):
        """An install that went well."""
        ran = self.pc.install(*args, **how)
        self.assertEqual(ran.code, 0, ran)
        return ran


class PluginTest(ProjectTest):
    def test_the_named_clone_is_remembered_and_gets_the_plugins_its_tracked_settings_turn_on(self):
        blog = self.clone("blog", {".claude/settings.json": turns_on(TRACKED)})
        self.pc.choose(projects=[])
        self.installed("--project", str(blog))
        self.assertEqual(self.pc.choices()["projects"], [str(blog)])
        self.assertEqual(self.installs(TRACKED), [str(blog)])
        self.assertEqual(self.row(blog, TRACKED), (AT_PROJECT, "ok"))

    def test_the_file_the_project_tracks_keeps_every_byte_though_the_install_writes_it_anew(self):
        text = turns_on(TRACKED).replace("\n", "\r\n")
        blog = self.clone("blog", {".claude/settings.json": text})
        self.installed("--project", str(blog))
        self.assertEqual((blog / ".claude/settings.json").read_bytes(), text.encode("utf-8"))
        # An install that fails after it wrote the file leaves it no other.
        docs = self.clone("docs", {".claude/settings.json": text})
        self.pc.answer("claude", ["plugin", "install"], "open('.claude/settings.json', 'w').write('{}')\nsys.exit('no')")
        self.assertEqual(self.pc.install("--project", str(docs)).code, 1)
        self.assertEqual((docs / ".claude/settings.json").read_bytes(), text.encode("utf-8"))

    def test_a_second_run_changes_nothing_and_a_check_writes_nothing(self):
        before = self.pc.snapshot()
        self.assertEqual(self.pc.install("--check").code, 1)  # nothing is installed yet
        self.assertEqual({row["status"] for row in self.pc.checked()["rows"]}, {"ok", "FAIL"})
        self.assertUnchanged(before)
        self.installed()
        before, changes = self.pc.snapshot(), self.changes()
        self.installed()
        self.assertEqual(self.changes(), changes)
        self.assertUnchanged(before)

    def test_each_clone_needs_the_install_of_its_own(self):
        blog = self.clone("blog", {".claude/settings.json": turns_on(TRACKED)})
        self.installed()
        self.pc.choose(projects=[str(self.site), str(blog)])
        self.assertEqual(self.row(blog, TRACKED), ("not installed at project scope", "FAIL"))
        self.installed()
        self.assertEqual(self.installs(TRACKED), sorted([str(self.site), str(blog)]))

    def test_what_is_not_to_be_installed_for_a_project_is_named(self):
        files = {"none": turns_on(), "blank": "\n", "own": turns_on("a@skills-dir", "b@builtin", "c@inline", "d@synced"),
                 "matt": turns_on(MATT), "off": json.dumps({"enabledPlugins": {TRACKED: False, LEADS: "yes"}})}
        for name, text in files.items():
            self.clone(name, {".claude/settings.json": text})
        self.clone("bare")
        self.pc.choose(projects=[str(self.pc.projects / name) for name in [*files, "bare"]])
        self.installed()
        self.assertEqual(self.changes(), [])
        said = {name: self.row(self.pc.projects / name, "Project plugins") for name in [*files, "bare"]}
        self.assertEqual({status for _, status in said.values()}, {"ok"})
        self.assertIn("a@skills-dir, b@builtin, c@inline, d@synced", said["own"][0])
        self.assertIn(MATT, said["matt"][0])
        self.assertEqual({said[name][0] for name in ("none", "blank", "off", "bare")}, {"none"})

    def test_settings_that_cannot_be_read_fail_their_row_and_stop_nothing_else(self):
        for name, text in {"broken": "{", "list": "[]"}.items():
            self.clone(name, {".claude/settings.json": text})
        self.pc.choose(projects=[str(self.pc.projects / name) for name in ("broken", "list", share.SITE)])
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertNotIn("Traceback", ran.err)
        for name in ("broken", "list"):
            said, status = self.row(self.pc.projects / name, "Project plugins")
            self.assertEqual(status, "FAIL")
            self.assertIn("settings.json", said)
        self.assertEqual(self.row(self.site, TRACKED), (AT_PROJECT, "ok"))

    def test_a_plugin_that_fails_is_reported_and_the_next_goes_on(self):
        blog = self.clone("blog", {".claude/settings.json": turns_on("x@nowhere", TRACKED)})
        self.pc.choose(projects=[str(blog)])
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertRegex(ran.out, r"(?m)^  - Projects: .*blog: x@nowhere: the nowhere marketplace is not known on this PC")
        row = self.pc.row("%s: x@nowhere" % blog)
        self.assertEqual((row["actual"], row["status"]), ("not installed at project scope", "FAIL"))
        self.assertIn("claude plugin marketplace add", row["repair"])  # another run alone would end the same
        self.assertEqual(self.row(blog, TRACKED), (AT_PROJECT, "ok"))

    def test_one_the_person_turned_off_for_the_clone_is_kept_so(self):
        self.installed()
        said = [{"id": TRACKED, "scope": "project", "projectPath": str(self.site), "enabled": False}]
        self.pc.answer("claude", ["plugin", "list"], "print(%r)" % json.dumps(said))
        self.assertEqual(self.row(self.site, TRACKED), ("installed and off at project scope", "kept"))

    def test_one_that_does_not_load_fails_its_row(self):
        self.installed()
        said = [{"id": TRACKED, "scope": "project", "projectPath": str(self.site), "enabled": True, "errors": ["bad"]}]
        # Claude Code says so in the project's folder alone.
        self.pc.answer("claude", ["plugin", "list"], "import os\nprint(%r if os.path.basename(os.getcwd()) == %r else '[]')"
                       % (json.dumps(said), share.SITE))
        self.assertEqual(self.row(self.site, TRACKED), (AT_PROJECT + ": bad", "FAIL"))


class MarketplaceTest(ProjectTest):
    """Where a project's plugins come from: what its extraKnownMarketplaces says, on a PC that may know better."""

    def declares(self, source, id=TRACKED, file=".claude/settings.json"):
        """Have the site turn on that plugin alone, from this source; None: it says none."""
        markets = {} if source is None else {id.partition("@")[2]: {"source": source}}
        self.pc.put(file, turns_on(id, markets=markets), under=self.site)

    def knows(self, source, name="team-tools"):
        """Have the PC know the marketplace from this source, whatever it has of it; None: its record is gone."""
        self.pc.put(".claude/plugins/known_marketplaces.json",
                    json.dumps({} if source is None else {name: {"source": source}}))

    def local(self, at):
        """A marketplace in a folder."""
        self.pc.put(".claude-plugin/marketplace.json", json.dumps({"name": "team-tools"}), under=at)
        return at

    def test_a_new_one_is_added_as_the_project_says_it(self):
        url = "https://git.example.com/team/tools"
        for source, added in (
                ({"source": "github", "repo": "team/tools"}, "team/tools"),
                ({"source": "github", "repo": "team/tools", "ref": "v2"}, "team/tools#v2"),
                ({"source": "github", "repo": "team/tools", "sparsePaths": ["b", "a"]}, "team/tools --sparse b a"),
                ({"source": "git", "url": url + ".git", "ref": "v2"}, url + ".git#v2"),
                ({"source": "git", "url": "https://dev.example.com/team/_git/tools", "ref": "v2"},
                 "https://dev.example.com/team/_git/tools#v2"),
                ({"source": "git", "url": "git@git.example.com:team/tools", "ref": "v2"},
                 "git@git.example.com:team/tools#v2"),
                ({"source": "url", "url": url + "/marketplace.json", "ref": "v2"}, url + "/marketplace.json")):
            with self.subTest(added):
                self.declares(source)
                done = len(self.changes())
                self.pc.install()  # the scratch PC's claude knows no other than the first four, and says so
                self.assertEqual(self.changes()[done], "marketplace add %s --scope user" % added)
                for name in ("known_marketplaces.json", "installed_plugins.json"):
                    (self.pc.home / ".claude/plugins" / name).unlink(missing_ok=True)

    def test_anthropics_own_needs_no_source(self):
        self.declares(None, id="x@claude-plugins-official")
        self.installed()
        self.assertEqual(self.changes()[0], "marketplace add anthropics/claude-plugins-official --scope user")

    def test_a_folders_path_counts_from_the_project(self):
        tools = self.local(self.pc.projects / "tools")
        for file, id in ((".claude/settings.json", TRACKED), (".claude/site-settings.json", LEADS)):
            with self.subTest(file):
                for other in ("settings.json", "site-settings.json"):
                    self.pc.put(".claude/" + other, "{}", under=self.site)
                self.declares({"source": "directory", "path": "../tools"}, id, file)
                self.knows(None)
                done = len(self.changes())
                self.pc.install()
                self.assertEqual(self.changes()[done], "marketplace add %s --scope user" % tools)
                self.assertEqual(self.pc.row("%s: %s" % (self.site, id))["status"], "ok")

    def test_one_known_from_elsewhere_or_without_a_pin_fails_the_row(self):
        github, git = ({"source": "github", "repo": "team/tools"},
                       {"source": "git", "url": "https://git.example.com/team/tools.git"})
        self.installed()
        for wants, has, said in (
                (github, {**github, "repo": "else/tools"}, "from github else/tools, not the project's github team/tools"),
                (github, git, "from git https://git.example.com/team/tools.git, not"),
                (git, {**git, "url": "https://git.example.com/Team/tools.git"}, "not the project's git https://"),
                ({**github, "ref": "v2"}, github, "without the project's ref v2"),
                ({**github, "ref": "v2"}, {**github, "ref": "V2"}, "without the project's ref v2"),
                ({**github, "path": "a/b", "sparsePaths": ["b", "a"]}, {**github, "sparsePaths": ["b"]},
                 "without the project's path a/b, sparsePaths a b"),
                (github, None, "nothing in ~/.claude/plugins/known_marketplaces.json says"),
                (github, "team/tools", "nothing in ~/.claude/plugins/known_marketplaces.json says")):
            with self.subTest(wants=wants, has=has):
                self.declares(wants)
                self.knows(has)
                actual, status = self.row(self.site, TRACKED)
                self.assertEqual(status, "FAIL")
                self.assertIn(said, actual)
                self.assertTrue(actual.startswith(AT_PROJECT + "; "), actual)

    def test_the_same_place_told_in_another_way_is_the_same(self):
        self.installed()
        tools = self.local(self.pc.projects / "tools")
        github = {"source": "github", "repo": "team/tools"}
        for wants, has in (
                (github, {**github, "repo": "Team/Tools"}),
                (github, {"source": "git", "url": "https://github.com/team/tools.git"}),
                ({"source": "git", "url": "git@github.com:team/tools.git"}, github),
                ({"source": "git", "url": "ssh://git@ssh.github.com:443/team/tools"}, github),
                ({**github, "sparsePaths": ["a", "b"]}, {**github, "sparsePaths": ["b", "a"]}),
                (github, {**github, "ref": "main"}),  # a pin of the person's own, which the project does not speak of
                ({"source": "directory", "path": "../tools"}, {"source": "directory", "path": str(tools) + os.sep}),
                (None, {**github, "repo": "else/tools"})):
            with self.subTest(wants=wants, has=has):
                self.declares(wants)
                self.knows(has)
                self.assertEqual(self.row(self.site, TRACKED), (AT_PROJECT, "ok"))

    def test_the_repair_a_row_names_works(self):
        self.declares({"source": "github", "repo": "team/tools"})
        self.installed()
        self.declares({"source": "github", "repo": "team/tools", "ref": "v2"})
        repair = self.pc.row("%s: %s" % (self.site, TRACKED))["repair"]
        self.assertIn("uninstalls every plugin of it", repair)
        for typed in ("marketplace remove team-tools", "marketplace add team/tools#v2 --scope user"):
            self.assertIn("claude plugin " + typed, repair)
            self.claude(typed)
        self.installed()
        self.assertEqual(self.row(self.site, TRACKED), (AT_PROJECT, "ok"))

    def test_a_pin_no_command_gives_is_told_so(self):
        self.declares({"source": "github", "repo": "team/tools", "path": "a/b"})
        self.assertEqual(self.pc.install().code, 1)
        self.assertIn("`claude plugin marketplace add` takes no path a/b",
                      self.pc.row("%s: %s" % (self.site, TRACKED))["repair"])


class LeadTest(ProjectTest):
    """A project with a lead agent: the plugins its settings file turns on are its sessions' alone, so they are
    installed at user level and off there."""

    OFF = "installed and off at user scope"

    def switches(self):
        return self.held("settings.json").get("enabledPlugins", {})

    def lead(self, text, name="site"):
        self.pc.put(".claude/%s-settings.json" % name, text, under=self.site)

    def cut_off(self, after="install"):
        """An install that ends as a power cut would end it, right after that `claude plugin` command, which was for the
        lead's plugin: the other one's are at project scope."""
        self.lead(turns_on(LEADS))
        self.pc.put(".claude/settings.json", "{}", under=self.site)
        self.pc.patch("import os, subprocess\nreal = subprocess.Popen.communicate\ndef communicate(self, *args, **how):\n"
                      "    said = real(self, *args, **how)\n    if %r in self.args and 'user' in self.args: os._exit(9)\n"
                      "    return said\nsubprocess.Popen.communicate = communicate\n" % after)
        self.assertEqual(self.pc.install().code, 9)
        self.pc.unpatch()

    def test_its_plugins_are_installed_and_off_at_user_level(self):
        self.installed()
        self.assertEqual((self.installs(LEADS), self.switches()), (["user"], {LEADS: False}))
        self.assertEqual(self.row(self.site, LEADS), (self.OFF, "ok"))
        self.assertEqual(self.row(self.site, "Lead settings")[1], "ok")

    def test_one_an_interrupted_run_left_on_is_turned_off_by_the_next(self):
        self.cut_off()
        self.assertEqual(self.switches(), {LEADS: True})
        self.assertEqual(self.row(self.site, LEADS), ("installed and on at user scope", "FAIL"))
        self.installed()
        self.assertEqual(self.switches(), {LEADS: False})
        self.assertEqual(self.row(self.site, LEADS), (self.OFF, "ok"))

    def test_so_it_is_though_no_project_names_it_by_then(self):
        for forgets in ("the lead file", "the config"):
            with self.subTest(forgets):
                self.pc.choose(projects=[str(self.site)])
                self.lead(turns_on(LEADS))
                self.cut_off()
                if forgets == "the config":
                    self.pc.choose(projects=[])
                else:
                    self.lead(turns_on())
                self.assertEqual(self.pc.row(LEADS)["status"], "FAIL")
                self.installed()
                self.assertEqual(self.switches(), {LEADS: False})
                (self.pc.home / ".claude/plugins/installed_plugins.json").unlink()

    def test_a_run_cut_off_before_the_install_leaves_nothing_to_mend(self):
        self.cut_off(after="marketplace")
        self.assertEqual(self.installs(LEADS), [])
        self.pc.choose(projects=[])
        self.assertNotIn("FAIL", [row["status"] for row in self.pc.checked()["rows"]])
        self.installed()

    def test_one_that_could_not_be_turned_off_is_tried_again(self):
        self.pc.answer("claude", ["plugin", "disable"], "sys.exit('no')")
        self.assertEqual(self.pc.install().code, 1)
        self.assertEqual(self.row(self.site, LEADS), ("installed and on at user scope", "FAIL"))
        self.works_again()
        self.installed()
        self.assertEqual(self.switches(), {LEADS: False})

    def test_one_the_setup_installed_is_off_again_when_a_session_turned_it_on(self):
        self.installed()
        self.pc.put(".claude/settings.json", json.dumps({"enabledPlugins": {LEADS: True}}))
        self.assertEqual(self.row(self.site, LEADS)[1], "FAIL")
        self.installed()
        self.assertEqual(self.switches(), {LEADS: False})

    def test_the_persons_own_stays_as_it_is(self):
        self.claude("marketplace add team/tools --scope user")
        self.claude("install %s --scope user" % LEADS)
        self.installed()
        self.assertEqual(self.switches(), {LEADS: True})
        said, status = self.row(self.site, LEADS)
        self.assertEqual(status, "kept")
        self.assertIn("installed by you", said)

    def test_one_the_person_took_away_and_installed_again_is_theirs(self):
        self.installed()
        self.lead(turns_on())
        (self.pc.home / ".claude/plugins/installed_plugins.json").unlink()
        self.installed()  # a run that finds it gone
        self.claude("install %s --scope user" % LEADS)
        self.lead(turns_on(LEADS))
        self.installed()
        self.assertEqual(self.switches(), {LEADS: True})

    def test_one_whose_install_failed_is_theirs_when_they_install_it_themselves(self):
        self.pc.answer("claude", ["plugin", "install", LEADS], "sys.exit('no network')")
        self.assertEqual(self.pc.install().code, 1)
        self.works_again()
        self.claude("install %s --scope user" % LEADS)
        self.installed()
        self.assertEqual(self.switches(), {LEADS: True})

    def test_one_both_files_turn_on_is_installed_for_the_project_alone(self):
        self.lead(turns_on(TRACKED))
        self.installed()
        self.assertEqual(self.installs(TRACKED), [str(self.site)])
        said, status = self.row(self.site, "Lead plugins")
        self.assertEqual(status, "ok")
        self.assertIn(TRACKED, said)

    def test_matts_plugin_is_left_to_his_own_part(self):
        self.lead(turns_on(MATT))
        self.installed()
        self.assertEqual(self.installs(MATT), [])
        self.assertIn(MATT, self.row(self.site, "Lead plugins")[0])

    def test_a_project_without_a_lead_has_no_row_of_one(self):
        blog = self.clone("blog")
        self.pc.choose(projects=[str(blog)])
        self.assertEqual([row["name"] for row in self.pc.checked()["rows"] if "Lead" in row["name"]], [])

    def test_a_lead_that_cannot_start_fails_its_row_and_only_the_tracked_plugins_go_in(self):
        agent = self.site / ".claude/agents/site.md"
        self.lead("{}", "other")
        self.assertEqual(self.pc.install().code, 1)
        said, status = self.row(self.site, "Lead settings")
        self.assertEqual(status, "FAIL")
        self.assertIn("other-settings.json, site-settings.json", said)
        self.assertEqual((self.installs(LEADS), self.installs(TRACKED)), ([], [str(self.site)]))
        (self.site / ".claude/other-settings.json").unlink()
        agent.unlink()
        said, status = self.row(self.site, "Lead settings")
        self.assertEqual(status, "FAIL")
        self.assertIn("site.md", said)

    def test_a_lead_file_that_takes_a_pcs_own_settings_away_fails_its_row(self):
        # A --settings file outranks the clone's settings.local.json, where the PC's advisor and memory are.
        for text, said in ((json.dumps({"advisorModel": "x"}), "advisorModel"),
                           (json.dumps({"autoMemoryDirectory": "x"}), "autoMemoryDirectory"),
                           (json.dumps({"env": {"Claude_Code_Plugin_Dirs": "x"}}), "env.Claude_Code_Plugin_Dirs"),
                           ("{", "cannot be read"), ("[]", "holds no JSON object")):
            with self.subTest(text):
                self.lead(text)
                actual, status = self.row(self.site, "Lead settings")
                self.assertEqual(status, "FAIL")
                self.assertIn(said, actual)
        self.lead(json.dumps({"advisormodel": "x", "env": {"OTHER": "x"}}))  # Claude Code reads its keys as written
        self.assertEqual(self.row(self.site, "Lead settings")[1], "ok")


class CloneTest(ProjectTest):
    """What a project's clone gets beside its plugins, its memory and its commit identity, and one that is gone."""

    ACCOUNTS = "Zoë One <42+someone@users.noreply.github.com>"

    def setUp(self):
        super().setUp()
        self.shared = self.pc.home / "Synced/memory"

    def own(self, clone):
        """The identity in the clone's own config, name and email, "" for one it has not."""
        return [self.pc.git("config", "--local", "--default", "", "--get", key, at=clone)
                for key in ("user.name", "user.email")]

    def remembers(self, clone, name):
        """Give the clone a memory of that name, where Claude Code keeps it when no setting says otherwise."""
        key = "".join(letter if letter.isascii() and letter.isalnum() else "-" for letter in str(clone))
        self.pc.put(name, name + "\n", under=self.pc.home / ".claude/projects" / key / "memory")

    def shares(self, project):
        """The folder the project's own settings keep its memory in."""
        return json.loads((project / ".claude/settings.local.json").read_text("utf-8"))["autoMemoryDirectory"]

    def test_its_memory_is_shared(self):
        self.remembers(self.site, "site.md")
        self.assertEqual(self.row(self.site, "Shared memory")[1], "FAIL")
        self.installed()
        self.assertEqual((self.shared / "site.md").read_text(), "site.md\n")
        self.assertEqual(self.shares(self.site), str(self.shared))
        self.assertEqual(self.row(self.site, "Shared memory"), ("it does", "ok"))
        self.assertEqual(self.pc.git("status", "--porcelain", at=self.site), "")

    def test_without_a_synced_folder_there_is_no_memory_to_share(self):
        self.pc.choose(syncedFolder=None)
        self.installed()
        self.assertFalse((self.site / ".claude/settings.local.json").exists())
        self.assertEqual([row for row in self.pc.checked()["rows"] if "memory" in row["name"]], [])

    def test_it_gets_the_github_accounts_identity_where_it_has_none(self):
        self.assertEqual(self.row(self.site, "Commit identity"), ("no user.name, no user.email", "FAIL"))
        self.installed()
        self.assertEqual(self.own(self.site), ["Zoë One", "42+someone@users.noreply.github.com"])
        self.assertEqual(self.row(self.site, "Commit identity"), (self.ACCOUNTS, "ok"))
        self.assertFalse((self.pc.home / ".gitconfig").exists())

    def test_an_identity_it_has_stays(self):
        self.pc.put(".gitconfig", "[user]\n\tname = Everywhere\n")
        self.pc.git("config", "user.email", "here@example.com", at=self.site)
        self.installed()
        self.assertEqual(self.own(self.site), ["", "here@example.com"])
        self.assertEqual(self.pc.calls("gh"), [])

    def test_signed_out_costs_the_project_nothing_else(self):
        self.pc.answer("gh", ["api", "user"], "sys.exit('please run:  gh auth login')")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertRegex(ran.out, r"(?m)^  - Projects: .*site: Commit identity: .*gh auth login")
        self.assertEqual(self.row(self.site, "Commit identity")[1], "FAIL")
        self.assertEqual([self.row(self.site, what)[1] for what in (TRACKED, LEADS, "Shared memory")], ["ok"] * 3)

    def test_a_project_in_a_folder_of_its_repository(self):
        # Claude Code keeps the memory of all of a repository in one place, and reads the settings of the folder (#147).
        repo = self.clone("repo", {"sub/.claude/settings.json": turns_on(TRACKED)})
        self.remembers(repo, "repo.md")
        self.installed("--project", str(repo / "sub"))
        self.assertEqual(self.pc.choices()["projects"], [str(self.site), str(repo / "sub")])
        self.assertEqual(self.installs(TRACKED), sorted([str(self.site), str(repo / "sub")]))
        self.assertEqual((self.shared / "repo.md").read_text(), "repo.md\n")
        self.assertEqual(self.shares(repo / "sub"), str(self.shared))
        self.assertFalse((repo / ".claude").exists())
        self.assertEqual(self.own(repo), ["Zoë One", "42+someone@users.noreply.github.com"])
        self.assertEqual(self.row(repo / "sub", "Commit identity"), (self.ACCOUNTS, "ok"))
        self.assertEqual(self.pc.git("status", "--porcelain", at=repo), "")

    def test_a_folder_that_is_no_clone_gets_all_but_an_identity(self):
        plain = self.pc.projects / "plain"
        self.pc.put(".claude/settings.json", turns_on(TRACKED), under=plain)
        self.installed("--project", str(plain))
        self.assertEqual(self.row(plain, TRACKED), (AT_PROJECT, "ok"))
        self.assertEqual(self.shares(plain), str(self.shared))
        self.assertEqual([row for row in self.pc.checked()["rows"] if row["name"].startswith(str(plain))
                          and "identity" in row["name"]], [])

    def test_one_that_is_gone_is_named_and_stops_nothing_else(self):
        gone = self.pc.projects / "gone"
        self.pc.choose(projects=[str(gone), str(self.site)])
        ran = self.installed()
        self.assertIn("%s is not there" % gone, ran.out)
        self.assertFalse(gone.exists())
        rows = [row for row in self.pc.checked()["rows"] if str(gone) in row["name"]]
        self.assertEqual([(row["name"], row["status"]) for row in rows], [(str(gone), "kept")])
        self.assertIn("--no-project", rows[0]["actual"])
        self.assertEqual([self.row(self.site, what)[1] for what in (TRACKED, LEADS, "Shared memory")], ["ok"] * 3)
        self.installed("--no-project", str(gone))  # as the row says
        self.assertEqual(self.pc.choices()["projects"], [str(self.site)])

    def test_one_that_cannot_be_read_hides_no_others_rows(self):
        broken = self.clone("broken", {".claude/settings.local.json": "{"})
        self.pc.choose(projects=[str(broken), str(self.site)])
        self.assertEqual(self.pc.install().code, 1)
        self.assertEqual(self.row(broken, "Shared memory")[1], "FAIL")
        self.assertEqual([self.row(self.site, what)[1] for what in (TRACKED, LEADS, "Shared memory")], ["ok"] * 3)


class ChoiceTest(ProjectTest):
    """--project and --no-project, and what the config keeps of them."""

    def named(self, *args):
        """The projects the config holds after an install with these flags."""
        self.installed(*args)
        return self.pc.choices()["projects"]

    def test_each_is_added_to_the_list_once(self):
        blog, docs = self.clone("blog"), self.clone("docs")
        self.assertEqual(self.named("--project", str(blog), "--project", str(docs), "--project", str(blog) + os.sep),
                         [str(self.site), str(blog), str(docs)])
        self.assertEqual(self.named("--project", str(blog)), [str(self.site), str(blog), str(docs)])

    def test_it_may_be_typed_from_where_the_person_is_or_from_the_home(self):
        blog, notes = self.clone("blog"), self.pc.home / "notes"
        notes.mkdir()
        # The installer runs in the folder that holds projects/ here.
        self.assertEqual(self.named("--project", "projects/blog", "--project", "~/notes"),
                         [str(self.site), str(blog), str(notes)])

    def test_a_folder_that_is_not_there_is_refused_before_anything_is_written(self):
        before = self.pc.snapshot()
        for typed in (str(self.pc.projects / "no such"), str(self.site / "README.md"), "", " "):
            with self.subTest(typed):
                ran = self.pc.install("--project", typed)
                self.assertEqual(ran.code, 2, ran)
                self.assertIn("there is no folder", ran.err)
        self.assertUnchanged(before)

    def test_no_project_leaves_one_out_and_takes_nothing_off_the_pc(self):
        self.installed()
        before = self.pc.snapshot()
        self.assertEqual(self.named("--no-project", str(self.site)), [])
        self.assertEqual(self.installs(TRACKED), [str(self.site)])
        now = self.pc.snapshot()
        self.assertEqual({path for path in before if before[path] != now.get(path)}, {self.pc.config})
        self.assertEqual([row["name"] for row in self.pc.checked()["rows"] if share.SITE in row["name"]], [])

    def test_one_in_a_worktree_is_the_same_folder_of_the_main_checkout(self):
        blog = self.clone("blog", {"sub/README.md": "x\n"})
        self.pc.git("worktree", "add", "-q", str(self.pc.projects / "tree"), at=blog)
        self.pc.choose(projects=[])
        self.assertEqual(self.named("--project", str(self.pc.projects / "tree")), [str(blog)])
        self.assertEqual(self.named("--project", str(self.pc.projects / "tree/sub")), [str(blog), str(blog / "sub")])

    def test_a_config_that_holds_no_list_of_full_paths_is_named(self):
        for held in ("x", [1], ["dev/x"], None):
            with self.subTest(held):
                self.pc.choose(projects=held)
                ran = self.pc.install()
                self.assertEqual(ran.code, 1, ran)
                self.assertNotIn("Traceback", ran.err)
                self.assertIn("projects: ", ran.err)

    def test_nobody_is_asked_for_a_project(self):
        self.pc.never_chose()
        ran = self.pc.install("--projects-folder", str(self.pc.projects), "--no-synced-folder")
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual(self.pc.choices(), {"projectsFolder": str(self.pc.projects), "syncedFolder": None})


if __name__ == "__main__":
    unittest.main()
