"""The new installer's wiki part (#528, spec #512) at its command line: the notes wiki's clone, and the commit identity of
that clone and of this one. The wiki is on the scratch PC's own GitHub (tests/installer_parts/wiki.py), so git is the
real one and nothing real is in its reach."""
import base64
import functools
import http.server
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import installer_gh
from installer_harness import WINDOWS, InstallerTest
from installer_parts import wiki as share


class WikiTest(InstallerTest):
    PARTS = ("wiki",)

    def setUp(self):
        super().setUp()
        self.wiki = self.pc.projects / "notes"
        self.other = share.other_pc(self.pc)

    def push(self, name, text="a page\n"):
        """The person's other PC writes a page and pushes it."""
        self.pc.put(name, text, under=self.other)
        self.pc.commit(at=self.other)
        self.pc.git("push", "-q", "origin", "main", at=self.other)


class CloneTest(WikiTest):
    """The clone in every state it can be found in."""

    def assertRow(self, status, actual):
        row = self.pc.row("agent-wiki")
        self.assertEqual((row["status"], row["actual"].partition(":")[0]), (status, actual), row)
        return row

    def assertLeftAlone(self, status, actual):
        """An install changes no byte of the clone, and the table has it so."""
        before = self.pc.snapshot()
        ran = self.pc.install()
        self.assertEqual(ran.code, 1 if status == "FAIL" else 0, ran)
        row = self.assertRow(status, actual)
        self.assertUnchanged(before)
        return row

    def test_a_clone_that_is_only_behind_is_kept_by_a_check_and_updated_by_an_install(self):
        self.assertRow("FAIL", "missing")
        self.pc.install()
        self.assertRow("ok", "clean")
        self.push("second.md")
        before = self.pc.snapshot()
        self.assertIn("next install", self.assertRow("kept", "behind")["actual"])
        self.assertUnchanged(before)
        self.assertEqual(self.pc.install().code, 0)
        self.assertRow("ok", "clean")
        self.assertTrue((self.wiki / "second.md").exists())

    def test_an_update_that_fails_fails_the_run(self):
        self.pc.install()
        self.push("second.md")
        lock = self.pc.put(".git/index.lock", "", under=self.wiki)  # another git at work there
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertRegex(ran.out, r"(?m)^    agent-wiki .* behind: .*FAIL$")
        lock.unlink()
        self.assertEqual(self.pc.install().code, 0)

    def test_a_clone_with_local_work_is_left_alone(self):
        self.pc.install()
        self.push("second.md")
        draft = self.pc.put("draft.md", "mine\n", under=self.wiki)
        self.assertLeftAlone("kept", "dirty")
        draft.unlink()
        self.pc.git("checkout", "-q", "--detach", at=self.wiki)
        self.assertLeftAlone("kept", "detached")
        self.pc.git("checkout", "-q", "-b", "idea", at=self.wiki)
        self.assertLeftAlone("kept", "ahead")
        self.pc.git("checkout", "-q", "main", at=self.wiki)
        self.pc.put("mine.md", "mine\n", under=self.wiki)
        self.pc.commit(at=self.wiki)
        self.assertLeftAlone("kept", "diverged")
        self.pc.git("pull", "-q", "--rebase", at=self.wiki)
        self.assertLeftAlone("kept", "ahead")

    def test_a_folder_that_is_not_the_wikis_clone_is_left_alone_and_fails(self):
        self.pc.put("notes.md", "mine\n", under=self.wiki)
        self.pc.install()  # what else a first run writes
        repair = self.assertLeftAlone("FAIL", "not a clone")["repair"]
        self.assertIn("--wiki-folder", repair)
        self.assertEqual(self.pc.row("Wiki commit identity")["repair"], repair)  # what cures the one cures the other
        (self.wiki / "notes.md").unlink()
        self.assertEqual(self.pc.install().code, 0)  # an empty folder is as good as none
        self.push("second.md")
        self.pc.git("config", "--unset", "user.name", at=self.wiki)  # not the setup's to set in a clone of another
        for origin, said in (("https://s3cret@github.com/someone/else.git", "a clone of someone/else"),
                             ("https://me:s3cret@example.com/someone/notes", "a clone of nothing on GitHub")):
            self.pc.git("remote", "set-url", "origin", origin, at=self.wiki)
            row = self.assertLeftAlone("FAIL", "another repository")
            self.assertEqual(row["actual"], "another repository: " + said)  # and no password of the address
            self.assertIn("--wiki-folder", row["repair"])
            self.assertEqual(self.pc.row("Wiki commit identity")["repair"], row["repair"])
        self.pc.git("remote", "set-url", "origin", "git@github.com:Someone/Notes", at=self.wiki)
        self.assertEqual(self.pc.install().code, 0)  # the same one, by its other address
        self.assertRow("ok", "clean")

    def test_a_wiki_that_cannot_be_reached_fails_and_names_what_is_missing(self):
        self.pc.install()
        share.github(self.pc).rename(self.pc.folder / "gone")
        row = self.assertLeftAlone("FAIL", "unreachable")
        self.assertRegex(row["repair"], r"^git cannot read .* as someone, the GitHub CLI's account \(.*\): ")
        self.assertNotIn("\n", row["actual"])  # git says it in several lines, and a row is one
        for command in self.pc.bin.glob("gh*"):
            command.unlink()
        row = self.assertLeftAlone("FAIL", "unreachable")
        self.assertIn("gh not found on PATH", row["actual"])
        self.assertRegex(row["repair"], "^sign in with gh auth login ")  # once its own row has put it there

    def test_a_clone_git_cannot_read_fails_its_own_rows_and_hides_no_other(self):
        self.pc.install()
        self.pc.put(".git/config", "[core\n", under=self.wiki)
        row = self.assertLeftAlone("FAIL", "not a clone")
        self.assertRegex(row["actual"], "config.*line 1")  # git's own words, on one line
        row = self.pc.row("Wiki commit identity")
        self.assertEqual(row["status"], "FAIL")
        self.assertRegex(row["actual"], "^unreadable: .*line 1")
        self.assertEqual(self.pc.row("Repo commit identity")["status"], "ok")

    def test_a_clone_cut_off_half_way_is_done_over_by_the_next_run(self):
        # A git that is ended while it writes the clone's files, for as long as there is a file named cut.
        cut = self.pc.put("cut", "", under=self.pc.folder)
        self.pc.fake("git", "import os, subprocess\ndone = subprocess.run([%r, *args]).returncode\n"
                     "if 'clone' in args and os.path.exists(%r):\n"
                     "    os.remove(os.path.join(args[-1], 'index.md'))\n    done = 1\nsys.exit(done)" % (
                         shutil.which("git"), str(cut)))
        self.assertEqual(self.pc.install().code, 1)
        cut.unlink()
        self.assertEqual(self.pc.install().code, 0)
        self.assertRow("ok", "clean")
        self.assertEqual([path.name for path in self.pc.projects.iterdir()], ["notes"])


class QuestionTest(WikiTest):
    """Where the wiki is and where its clone goes: both the person's to say."""

    def test_with_no_terminal_both_are_named_and_the_folder_is_offered_by_the_wikis_name(self):
        self.pc.never_chose()
        projects = ("--projects-folder", self.pc.projects)
        before = self.pc.snapshot()
        ran = self.pc.install(*projects)
        self.assertEqual((ran.code, ran.out), (1, ""), ran)
        self.assertRegex(ran.err, r"(?m)^  --wiki-url URL +Your notes wiki.*[^)]$")
        self.assertRegex(ran.err, r"(?m)^  --wiki-folder FOLDER +The folder.*[^)]$")
        ran = self.pc.install(*projects, "--wiki-url", "https://github.com/Someone/My-Notes.git")
        self.assertEqual(ran.code, 1, ran)
        self.assertNotIn("--wiki-url URL", ran.err)
        self.assertIn("(offer: %s)\n" % (self.pc.projects / "My-Notes"), ran.err)
        self.assertUnchanged(before)

    def test_what_a_person_types_is_where_the_wiki_goes_and_they_are_asked_once(self):
        self.pc.never_chose()
        ran = self.pc.install(typed=[str(self.pc.projects), "notes", share.URL, ""])
        self.assertEqual(ran.code, 0, ran)
        self.assertIn("not taken: notes is not a GitHub repository's address", ran.out)
        self.assertEqual(self.pc.choices(), {"projectsFolder": str(self.pc.projects), "wikiUrl": share.URL,
                                             "wikiFolder": str(self.wiki)})
        self.assertTrue((self.wiki / "index.md").exists())
        self.assertEqual(self.pc.install().code, 0)

    def test_an_address_git_would_not_reach_as_the_github_cli_is_not_taken(self):
        before = self.pc.snapshot()
        for url in ("git@github.com:someone/notes.git", "ssh://git@github.com/someone/notes", "someone/notes",
                    "https://example.com/someone/notes", "https://token@github.com/someone/notes",
                    "https://github.com/someone"):
            ran = self.pc.install("--wiki-url", url)
            self.assertEqual((ran.code, ran.out), (2, ""), ran)
            self.assertIn("is not a GitHub repository's address, https://github.com/OWNER/NAME", ran.err)
        self.assertUnchanged(before)


class IdentityTest(WikiTest):
    """The commit identity of this clone and of the wiki's: a missing name or email is set in that clone's own config,
    and nothing else of the person's git config is written."""

    ACCOUNTS = "Zoë One <42+someone@users.noreply.github.com>"

    def assertRows(self, *wanted):
        """What the rows of this clone and of the wiki's say, in that order; one that ends in > is an identity."""
        rows = [self.pc.row(name) for name in ("Repo commit identity", "Wiki commit identity")]
        self.assertEqual([row["actual"] for row in rows], [*wanted])
        self.assertEqual([row["status"] for row in rows], ["ok" if one.endswith(">") else "FAIL" for one in wanted])
        return rows

    def own(self, clone):
        """The identity in the clone's own config, name and email, "" for one it has not."""
        return [self.pc.git("config", "--local", "--default", "", "--get", key, at=clone)
                for key in ("user.name", "user.email")]

    def assertOnlyTheClonesWritten(self, before):
        """Of the person's git config, no file but a clone's own .git/config changed or came."""
        now = self.pc.snapshot()
        changed = {path for path in {**before, **now} if before.get(path) != now.get(path)}
        self.assertEqual({path for path in changed if "config" in path.name and path.name != self.pc.config.name}
                         - {self.pc.clone / ".git/config", self.wiki / ".git/config"}, set())

    def test_a_clone_with_none_gets_the_github_accounts_and_no_global_config_is_written(self):
        before = self.pc.snapshot()
        self.assertRows("no user.name, no user.email", "no clone in %s" % self.wiki)
        self.assertUnchanged(before)  # a check only says so
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertRows(self.ACCOUNTS, self.ACCOUNTS)
        self.assertEqual(self.own(self.pc.clone), ["Zoë One", "42+someone@users.noreply.github.com"])
        self.assertEqual(self.own(self.wiki), self.own(self.pc.clone))
        self.assertOnlyTheClonesWritten(before)

    def test_an_account_with_no_name_gives_its_login(self):
        self.pc.answer("gh", ["api", "user"], installer_gh.says({**installer_gh.ACCOUNT, "name": None}))
        self.assertEqual(self.pc.install().code, 0)
        self.assertRows(*["someone <42+someone@users.noreply.github.com>"] * 2)

    def test_a_value_from_any_config_is_never_replaced(self):
        config = self.pc.home / ".gitconfig"
        config.write_text(config.read_text("utf-8") + "[user]\n\tname = Everywhere\n", encoding="utf-8")
        self.pc.git("config", "user.email", "here@example.com")
        before = self.pc.snapshot()
        self.assertEqual(self.pc.install().code, 0)
        self.assertRows(*["Everywhere <here@example.com>"] * 2)  # the wiki's email is this clone's, not the account's
        self.assertEqual(self.own(self.pc.clone), ["", "here@example.com"])
        self.assertEqual(self.own(self.wiki), ["", "here@example.com"])
        self.assertOnlyTheClonesWritten(before)
        self.assertNotIn(["api", "user"], self.pc.calls("gh"))  # nobody is asked for what is there
        self.pc.git("config", "user.name", "Só Wiki", at=self.wiki)
        self.pc.git("config", "--unset", "user.email")
        self.assertEqual(self.pc.install().code, 0)
        self.assertRows("Everywhere <42+someone@users.noreply.github.com>", "Só Wiki <here@example.com>")
        self.assertEqual(self.own(self.pc.clone), ["", "42+someone@users.noreply.github.com"])

    def test_signed_out_both_rows_fail_and_the_repair_they_name_works(self):
        installer_gh.signed_out(self.pc)
        before = self.pc.snapshot()
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertTrue((self.wiki / "index.md").exists())  # it costs the wiki nothing
        rows = self.assertRows(*["no user.name, no user.email"] * 2)
        self.assertEqual(rows[0]["repair"], rows[1]["repair"])  # one repair for both, printed once
        self.assertIn("gh auth login", rows[0]["repair"])
        self.assertNotIn("--global", rows[0]["repair"])
        self.pc.answer("gh", ["api", "user"], installer_gh.says(installer_gh.ACCOUNT))  # signed in, as it says
        typed = re.search(r'python3? "[^"]+install\.py"', rows[0]["repair"])[0]
        done = subprocess.run(typed if WINDOWS else shlex.split(typed), env=self.pc.env, capture_output=True,
                              stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 0, done)
        self.assertRows(self.ACCOUNTS, self.ACCOUNTS)
        self.assertOnlyTheClonesWritten(before)

    def test_an_answer_that_is_no_account_sets_nothing(self):
        for said in ("print('<html>')", "print('[]')", installer_gh.says({"name": "Zoë One"})):
            with self.subTest(said):
                self.pc.answer("gh", ["api", "user"], said)
                ran = self.pc.install()
                self.assertEqual(ran.code, 1, ran)
                self.assertIn("gh api user gave no login and id", ran.out)
                self.assertEqual(self.own(self.pc.clone), ["", ""])


class SignInTest(WikiTest):
    """A private wiki, behind a server that wants a user name and a password, as GitHub does."""

    def setUp(self):
        super().setUp()
        github = share.github(self.pc)
        self.pc.git("update-server-info", at=github / "someone/notes.git")

        class Private(http.server.SimpleHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith("/down/"):
                    return self.send_error(503)
                said = self.headers.get("Authorization", "")
                if said == "Basic " + base64.b64encode(b"someone:signed-in").decode():
                    return super().do_GET()
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="GitHub"')
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Private, directory=str(github)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.server = "http://127.0.0.1:%d" % server.server_port
        self.pc.put(".gitconfig", share.GITCONFIG % self.server)
        # What a terminal of VS Code and Git Bash each bring, a window that asks for the password.
        self.pc.fake("askpass", "print('typed')")
        asks = str(self.pc.bin / ("askpass.cmd" if os.name == "nt" else "askpass"))
        self.pc.env.update(GIT_ASKPASS=asks, SSH_ASKPASS=asks)

    def test_the_clone_and_the_update_use_the_github_clis_sign_in(self):
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual((self.wiki / "index.md").read_text("utf-8"), "# Notes\n")
        self.push("second.md")
        self.pc.git("update-server-info", at=share.github(self.pc) / "someone/notes.git")
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertEqual((self.wiki / "second.md").read_text("utf-8"), "a page\n")
        self.assertIn(["auth", "git-credential", "get"], self.pc.calls("gh"))
        self.assertEqual(self.pc.calls("askpass"), [])

    def test_signed_out_it_fails_and_never_prompts(self):
        self.pc.fake("gh", "sys.exit(1)")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertIn(["auth", "git-credential", "get"], self.pc.calls("gh"))
        self.assertEqual(self.pc.calls("askpass"), [])
        self.assertIn("terminal prompts disabled", ran.out)  # git's own word that it would have asked at one
        self.assertFalse(self.wiki.exists())

    def test_signed_out_the_three_rows_name_one_repair_and_it_works(self):
        installer_gh.signed_out(self.pc)
        ran = self.pc.install()
        names = ("agent-wiki", "Repo commit identity", "Wiki commit identity")
        rows = [self.pc.row(name) for name in names]
        self.assertEqual([row["status"] for row in rows], ["FAIL"] * 3)
        # The person's, as SETUP.md has an agent never sign in, then the installer; printed once for all three.
        self.assertRegex(rows[0]["repair"], r"^sign in with gh auth login \(the person's to run, never an agent's\), as "
                         r"someone who may read https://github\.com/someone/notes\.git, then run python3? .*install\.py")
        self.assertIn("\nTo repair %s: %s\n" % (", ".join(names), rows[0]["repair"]), ran.out)
        self.pc.answer("gh", ["auth", "git-credential"], "print('username=someone')\nprint('password=signed-in')")
        installer_gh.answer(self.pc)
        self.assertEqual(self.pc.install().code, 0)
        self.assertEqual([self.pc.row(name)["status"] for name in names], ["ok"] * 3)

    def repairs(self):
        """The repair of each of the three rows in one check, "" for one that does not fail."""
        rows = {row["name"]: row for row in self.pc.checked()["rows"]}
        return [rows[name].get("repair", "") for name in ("agent-wiki", "Repo commit identity", "Wiki commit identity")]

    def test_signed_in_the_rows_send_nobody_to_sign_in_again(self):
        run = self.repairs()[0]
        self.assertRegex(run, r'^run python3? "[^"]+install\.py"$')  # the wiki is there to clone: only the run is left
        self.assertEqual(self.repairs(), [run] * 3)
        self.assertEqual(self.pc.install().code, 0)
        self.push("second.md")
        self.pc.git("update-server-info", at=share.github(self.pc) / "someone/notes.git")
        for clone in (self.pc.clone, self.wiki):
            self.pc.git("config", "--unset", "user.name", at=clone)
        self.assertEqual(self.repairs(), ["", run, run])  # agent-wiki is kept, behind

    def test_signed_in_as_someone_who_may_not_read_the_wiki_it_names_the_account_and_the_address(self):
        self.pc.answer("gh", ["auth", "git-credential"], "print('username=someone')\nprint('password=of-another')")
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        wiki, repo, wikis = self.repairs()
        self.assertRegex(wiki, r"^git cannot read https://github\.com/someone/notes\.git as someone, the GitHub CLI's "
                         r"account \(.*\): .* that account access .*, run python3? .*install\.py\".* --wiki-url ")
        self.assertEqual((repo, wikis), ("", wiki))  # this clone's identity needs no more than the account
        self.assertNotIn("gh auth login", ran.out)

    def test_signed_in_and_git_kept_from_github_it_gives_gits_reason_and_does_not_blame_the_account_alone(self):
        # Why a server that says it is down, not a port nobody listens on: macOS may leave such a connection waiting.
        self.pc.put(".gitconfig", share.GITCONFIG % (self.server + "/down"))
        ran = self.pc.install()
        wiki, repo, wikis = self.repairs()
        self.assertEqual(ran.code, 1, ran)
        self.assertRegex(wiki, r"^git cannot read https://github\.com/someone/notes\.git as someone, .*unable to access "
                         r".*: once GitHub can be reached, or ")
        self.assertNotIn("\n", wiki)
        self.assertEqual((repo, wikis), ("", wiki))
        self.assertNotIn("gh auth login", ran.out)

    def test_a_github_that_never_answers_git_holds_no_call_of_the_run_for_more_than_a_minute(self):
        # The test waits two seconds for each of git's calls that has a limit; what the run says has the limit itself.
        self.pc.patch("import os, subprocess\nreal = subprocess.Popen.communicate\n"
                      "def communicate(self, input=None, timeout=None):\n"
                      "    git = os.path.basename(self.args[0]).startswith('git')\n"
                      "    return real(self, input, min(timeout, 2) if timeout and git else timeout)\n"
                      "subprocess.Popen.communicate = communicate\n")
        with socket.create_server(("127.0.0.1", 0), backlog=20) as silent:  # takes each connection, and says nothing
            self.pc.put(".gitconfig", share.GITCONFIG % ("http://127.0.0.1:%d" % silent.getsockname()[1]))
            ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertEqual(set(re.findall(r"not done after (\d+) seconds", ran.out)), {"60"}, ran.out)

    def test_with_no_answer_from_github_the_rows_wait_for_it_and_ask_for_no_sign_in(self):
        self.pc.answer("gh", ["auth", "git-credential"], "sys.exit(1)")
        why = 'Get "https://api.github.com/user": dial tcp: lookup api.github.com: no such host'
        self.pc.answer("gh", ["api", "user"], "sys.exit(%r)" % why)
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        repair = self.repairs()[0]
        self.assertIn(why, repair)
        self.assertRegex(repair, r': once it answers, run python3? "[^"]+install\.py"$')
        self.assertEqual(self.repairs(), [repair] * 3)
        self.assertNotIn("gh auth login", ran.out)

    def test_signed_out_a_failure_says_so_on_one_line_and_passes_on_no_token_advice(self):
        installer_gh.signed_out(self.pc)
        ran = self.pc.install()
        self.assertNotIn("TOKEN", ran.out + ran.err)
        self.assertIn("\n  - Wiki: the commit identity of this clone: nobody is signed in to the GitHub CLI: gh auth login "
                      "is the person's to run\n", ran.out)
        listed = ran.out.partition("\nDONE WITH FAILURES:\n")[2].partition("\nTo repair ")[0].splitlines()
        self.assertEqual([line for line in listed if not line.startswith("  - ")], [])

    def test_a_sign_in_github_no_longer_takes_is_told_by_its_first_line_and_is_to_be_done_again(self):
        self.pc.answer("gh", ["api", "user"], "sys.exit('gh: Bad credentials (HTTP 401)\\nThe token in GH_TOKEN is bad.')")
        ran = self.pc.install()
        self.assertIn("\n  - Wiki: the commit identity of this clone: gh api user: gh: Bad credentials (HTTP 401)\n", ran.out)
        self.assertNotIn("TOKEN", ran.out + ran.err)
        self.assertRegex(self.repairs()[1], "^sign in with gh auth login ")
