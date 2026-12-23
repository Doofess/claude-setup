import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "advisor-switch", "advisor.py")
SKILL = os.path.join(ROOT, "skills", "advisor-switch", "SKILL.md")
AGENTS = os.path.join(ROOT, ".claude", "agents")


class AdvisorSwitchTest(unittest.TestCase):
    def setUp(self):
        self.project = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.project, ignore_errors=True)
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        subprocess.run(["git", "init", "-q", self.project], check=True)
        self.local = os.path.join(self.project, ".claude", "settings.local.json")

    def run_switch(self, *args, cwd=None):
        env = {**os.environ, "HOME": self.home, "USERPROFILE": self.home}
        return subprocess.run([sys.executable, SCRIPT, *args], cwd=cwd or self.project, env=env,
                              capture_output=True, text=True, encoding="utf-8")

    def settings(self):
        with open(self.local, encoding="utf-8") as f:
            return json.load(f)

    def test_on_writes_the_projects_local_settings(self):
        r = self.run_switch("opus")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.settings(), {"advisorModel": "opus"})
        self.assertIn("opus", r.stdout)

    def test_found_from_a_subfolder(self):
        sub = os.path.join(self.project, "a", "b")
        os.makedirs(sub)
        self.assertEqual(self.run_switch("fable", cwd=sub).returncode, 0)
        self.assertEqual(self.settings(), {"advisorModel": "fable"})

    def test_other_keys_survive_and_off_removes_only_the_advisor(self):
        os.makedirs(os.path.dirname(self.local))
        with open(self.local, "w", encoding="utf-8") as f:
            json.dump({"permissions": {"allow": ["Bash(ls:*)"]}, "advisorModel": "fable"}, f)
        self.assertEqual(self.run_switch("opus").returncode, 0)
        self.assertEqual(self.settings(), {"permissions": {"allow": ["Bash(ls:*)"]}, "advisorModel": "opus"})
        self.assertEqual(self.run_switch("off").returncode, 0)
        self.assertEqual(self.settings(), {"permissions": {"allow": ["Bash(ls:*)"]}})

    def test_off_without_a_file_writes_nothing(self):
        self.assertEqual(self.run_switch("off").returncode, 0)
        self.assertFalse(os.path.exists(self.local))

    def test_a_broken_file_is_left_alone(self):
        os.makedirs(os.path.dirname(self.local))
        with open(self.local, "w", encoding="utf-8") as f:
            f.write("{not json")
        r = self.run_switch("opus")
        self.assertNotEqual(r.returncode, 0)
        with open(self.local, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{not json")

    def test_unknown_choice_is_refused(self):
        r = self.run_switch("haiku")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(self.local))

    def test_status_names_the_projects_and_the_users_value(self):
        self.run_switch("opus")
        os.makedirs(os.path.join(self.home, ".claude"))
        with open(os.path.join(self.home, ".claude", "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"advisorModel": "fable"}, f)
        out = self.run_switch("status").stdout
        self.assertIn("project: opus", out)
        self.assertIn("user: fable", out)

    def test_local_settings_are_kept_out_of_git(self):
        self.run_switch("opus")
        r = subprocess.run(["git", "check-ignore", "-q", ".claude/settings.local.json"], cwd=self.project)
        self.assertEqual(r.returncode, 0)
        status = subprocess.run(["git", "status", "--porcelain"], cwd=self.project, capture_output=True, text=True).stdout
        self.assertEqual(status, "")

    def worktree(self):
        # A scratch repo's own linked worktree, beside the project, so no test ever reaches this repo's settings.
        identity = ["-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(["git", *identity, "commit", "-q", "--allow-empty", "-m", "base"], cwd=self.project, check=True)
        tree = os.path.join(tempfile.mkdtemp(), "wt")
        self.addCleanup(shutil.rmtree, os.path.dirname(tree), ignore_errors=True)
        subprocess.run(["git", "worktree", "add", "-q", "-b", "side", tree], cwd=self.project, check=True)
        return tree

    def lead_agent(self, top):
        # The global rules' Scope: a project has a lead agent when its top level holds both of these files.
        os.makedirs(os.path.join(top, ".claude", "agents"))
        for name in ("lead-settings.json", os.path.join("agents", "lead.md")):
            with open(os.path.join(top, ".claude", name), "w", encoding="utf-8") as f:
                f.write("{}\n")

    def test_a_linked_worktree_is_refused_with_its_reason(self):
        # Spec #361, "Advisor": every lead session runs in the main checkout and shares its one advisor setting, so the
        # switch writes there alone; a worktree's own settings file would change no lead.
        self.lead_agent(self.project)
        tree = self.worktree()
        for choice in ("opus", "off", "status"):
            r = self.run_switch(choice, cwd=tree)
            self.assertNotEqual(r.returncode, 0, choice)
            self.assertIn("main checkout", r.stderr)
            self.assertIn(os.path.normcase(os.path.realpath(self.project)), os.path.normcase(r.stderr))
        self.assertFalse(os.path.exists(os.path.join(tree, ".claude", "settings.local.json")))
        self.assertFalse(os.path.exists(self.local))
        self.assertEqual(self.run_switch("opus").returncode, 0)
        self.assertEqual(self.settings(), {"advisorModel": "opus"})

    def test_a_worktree_of_a_project_without_a_lead_agent_switches_its_own_advisor(self):
        # PR #386 review: the skill is user-level, and a plain session started in a worktree reads that worktree's own
        # settings file, so without a lead agent the switch writes there, as before.
        tree = self.worktree()
        r = self.run_switch("opus", cwd=tree)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(tree, ".claude", "settings.local.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"advisorModel": "opus"})
        self.assertFalse(os.path.exists(self.local))

    def test_a_checkout_of_a_bare_repository_switches_its_own_advisor(self):
        # PR #386 review: a bare repository's first `worktree list` entry is the bare folder, not a checkout, so it has
        # no main checkout to send the agent to; each checkout switches its own advisor, as before.
        self.worktree()
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, ignore_errors=True)
        bare, tree = os.path.join(scratch, "bare.git"), os.path.join(scratch, "tree")
        subprocess.run(["git", "clone", "-q", "--bare", self.project, bare], check=True)
        subprocess.run(["git", "worktree", "add", "-q", tree], cwd=bare, check=True)
        self.lead_agent(tree)
        r = self.run_switch("opus", cwd=tree)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(tree, ".claude", "settings.local.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"advisorModel": "opus"})


class TriggerTest(unittest.TestCase):
    """The advisor costs an uncached read per call, so its trigger is large work or a stuck Opus, not any plan."""

    def text(self):
        with open(SKILL, encoding="utf-8") as f:
            return f.read()

    def description(self):
        line = next(l for l in self.text().splitlines() if l.startswith("description:"))
        return line.partition(":")[2]

    def test_it_turns_on_for_large_work_or_a_stuck_opus(self):
        description = self.description()
        for token in ("implement-spec", "multi-ticket", "stuck", "Fable", "off"):
            self.assertIn(token, description)

    def test_every_agent_it_names_is_on_the_roster(self):
        # The user-level `worker` agent is gone; a trigger naming a gone agent never matches as written.
        roster = {name[:-3] for name in os.listdir(AGENTS) if name.endswith(".md")}
        named = set(re.findall(r"`([A-Za-z-]+)` (?:sub)?agents?\b", self.text()))
        self.assertLessEqual(named, roster)

    def test_it_asks_the_other_leads_first_by_the_lead_sessions_steps(self):
        # #379 (spec #361, "Advisor"): every lead session of a project shares the one advisor, so a lead switches it
        # only when no other lead runs large work, or after asking each; the notice itself lives in lead-sessions.md.
        paragraphs = [" ".join(p.split()) for p in self.text().split("\n\n") if "`lead-sessions.md`" in p]
        self.assertEqual(len(paragraphs), 1, self.text())
        for token in ("`chief-of-staff`", "other lead", "large work", "ask"):
            self.assertIn(token, paragraphs[0])
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "skills", "chief-of-staff", "lead-sessions.md")))

    def test_its_python_command_holds_on_a_pc_with_python3_alone(self):
        # #519 (spec #512): Ubuntu and macOS may have `python3` alone.
        how = self.text().partition("## How")[2]
        self.assertIn('python "<this skill\'s folder>/advisor.py"', how)
        self.assertEqual(how.count("`python3`"), 1)

    def test_it_runs_from_the_main_checkout(self):
        # #379, PR #386 review: the script refuses a worktree only where the project has a lead agent, so the skill sends
        # the agent to the main checkout there and lets any other session switch its own top level.
        how = " ".join(self.text().partition("## How")[2].split())
        for token in ("main checkout", "lead agent", "worktree", "own top level"):
            self.assertIn(token, how)


if __name__ == "__main__":
    unittest.main()
