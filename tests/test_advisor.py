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

    def test_a_linked_worktree_is_refused_with_its_reason(self):
        # Spec #361, "Advisor": every lead session runs in the main checkout and shares its one advisor setting, so the
        # switch writes there alone; a worktree's own settings file would change no lead.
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
        # The clean slate deleted the user-level `worker`; a trigger naming a gone agent never matches as written.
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

    def test_it_runs_from_the_main_checkout(self):
        # #379: the script refuses a worktree, so the skill sends the agent to the main checkout instead.
        how = self.text().partition("## How")[2]
        self.assertIn("main checkout", how)


if __name__ == "__main__":
    unittest.main()
