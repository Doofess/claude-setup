"""The settings.json template: no plugin, marketplace, hook or MCP rule (Claude Code's defaults); the skills no project uses are off.
This repo's own lead settings file (.claude/claude-setup-settings.json) holds what its lead's sessions use."""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Keys the template once held and no longer may: each is back at Claude Code's default. theme and statusLine left with
# #324 (spec #317): the install pins no theme (#337: it only moves the retired ones, the session-cards plugin's two and
# the older custom:clear, to dark and light), and the mod draws the status bar, so no status line command of ours is set.
REMOVED_KEYS = (
    "enabledPlugins", "extraKnownMarketplaces", "hooks", "deniedMcpServers",
    "enableArtifact", "disableArtifact", "enableWorkflows", "theme", "statusLine",
)
# CLAUDE_CODE_PLUGIN_DIRS left with #336 (spec #334): the install puts better-tui@rotemgrinhut in from its marketplace,
# and a folder of the same name in the variable would win over that copy.
REMOVED_ENV = ("CLAUDE_CODE_SUBAGENT_MODEL", "CLAUDE_CODE_DISABLE_FAST_MODE", "CLAUDE_CODE_DISABLE_ARTIFACT",
               "CLAUDE_CODE_PLUGIN_DIRS")
# The skills no project uses, off for every project. deep-research's bare name is reserved in 2.1.332: an override
# stored under it is ignored, so it takes the qualified one.
UNIVERSAL_SKILLS_OFF = (
    "docx", "pdf", "pptx", "xlsx", "docs", "dataviz", "computer-use", "anthropic-skills:deep-research",
    "claude-approvals", "fewer-permission-prompts",
)
# Claude artifacts, off in every CLI session and its subagents (#285, the owner's decision of 2026-12-13; #302): the
# deny rule on Artifact drops the built-in claude-artifacts server, its tools and instructions, and the overrides drop
# the artifact-* skills the deny leaves listed (2.1.346 print-mode probe).
ARTIFACT_DENIES = ("Artifact", "ArtifactComments", "ArtifactData", "ArtifactCheck")
ARTIFACT_SKILLS_OFF = ("artifact-design", "artifact-diagramming", "artifact-capabilities")


def template():
    with open(os.path.join(ROOT, "settings.json"), encoding="utf-8") as f:
        return json.load(f)


class TemplatePolicyTest(unittest.TestCase):
    def test_none_of_the_removed_keys_is_present(self):
        t = template()
        for key in REMOVED_KEYS:
            self.assertNotIn(key, t)
        for name in REMOVED_ENV:
            self.assertNotIn(name, t["env"])

    def test_the_keys_are_exactly_these(self):
        t = template()
        self.assertEqual(sorted(t), sorted([
            "permissions", "model", "effortLevel", "env", "autoCompactWindow", "feedbackDrafts",
            "autoUpdatesChannel", "skipDangerousModePermissionPrompt", "switchModelsOnFlag", "agentPushNotifEnabled",
            "tui", "editorMode", "remoteControlAtStartup", "skillOverrides", "modelSettings",
            "syncClaudeAiPlugins", "syncClaudeAiSkills", "disableClaudeAiConnectors",
        ]))
        self.assertEqual(t["permissions"], {"defaultMode": "bypassPermissions", "deny": list(ARTIFACT_DENIES)})
        # SESSION_CARDS_NO_NERD_FONT, #324's no-Nerd-Font switch, is retired (#337): the install takes it out, and no one writes it.
        self.assertEqual(sorted(t["env"]), ["CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION", "CLAUDE_CODE_NATIVE_CURSOR"])

    def test_the_kept_pieces_are_wired(self):
        self.assertEqual(template()["feedbackDrafts"], "off")

    def test_no_cli_session_loads_claude_ais_synced_plugins_or_skills(self):
        # Both are for claude.ai chat, not Claude Code sessions. assertIs, so a "false" string or a 0 fails.
        t = template()
        self.assertIs(t["syncClaudeAiPlugins"], False)
        self.assertIs(t["syncClaudeAiSkills"], False)

    def test_no_cli_session_loads_claude_ais_connectors(self):
        # The owner's overrule of 2026-12-13 (spec #285, C33) of the 2026-12-09 ruling that kept it out of the template:
        # connectors set up for the desktop app's chats stay out of every CLI session and its subagents, at the cost of
        # Claude in Chrome's tab reading and /schedule's connector setup there. Matt Pocock's plugin is not turned on
        # here: the install enables it at user scope (C28), so enabledPlugins stays out of the template (REMOVED_KEYS).
        self.assertIs(template()["disableClaudeAiConnectors"], True)

    def test_the_main_agent_runs_opus_at_high(self):
        # The owner's default (#371, 2026-12-17): high, not xhigh.
        t = template()
        self.assertEqual(t["model"], "opus")
        self.assertEqual(t["effortLevel"], "high")

    def test_opus_5_5_alone_compacts_at_400k(self):
        # The user's decision (2026-12-04, #151, Anthropic's recommendation): the lead's Opus 5.5 runs a 400,000-token
        # auto-compact window (1,000,000 from 2026-11-30). A top-level window reaches Sonnet 5.5 and Haiku 5.5 too
        # (2.1.332, probed with /context), so the 400k is Opus 5.5's own modelSettings entry, which beats the top level
        # within the file, and the others keep 300k.
        t = template()
        self.assertEqual(t["modelSettings"], {"claude-opus-5-5": {"autoCompactWindow": 400000}})
        self.assertEqual(t["autoCompactWindow"], 300000)

    def test_claude_artifacts_are_off_by_deny_rules_and_skill_trims(self):
        # Not enableArtifact false, disableArtifact or CLAUDE_CODE_DISABLE_ARTIFACT (REMOVED_KEYS, REMOVED_ENV): each
        # also drops the session scratchpad line from the system prompt (2.1.346, wiki note
        # shared/notes/claude-code/2026-12-13-disable-claude-artifacts.md), which agent files and briefs rely on.
        t = template()
        self.assertEqual(t["permissions"]["deny"], list(ARTIFACT_DENIES))
        for name in ARTIFACT_SKILLS_OFF:
            self.assertEqual(t["skillOverrides"][name], "off", name)

    def test_the_skill_overrides_are_exactly_these_and_all_off(self):
        overrides = template()["skillOverrides"]
        self.assertEqual(overrides, dict.fromkeys(UNIVERSAL_SKILLS_OFF + ARTIFACT_SKILLS_OFF, "off"))
        self.assertEqual(len(overrides), 13)
        self.assertNotIn("deep-research", overrides)
        self.assertNotIn("app-icon", overrides)   # retired (#199): the install deletes its folder


def load(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return json.load(f)


LEAD_SETTINGS = (".claude", "claude-setup-settings.json")


class ProjectConfigTest(unittest.TestCase):
    """This repo's own lead settings file, .claude/claude-setup-settings.json, which only the `lead` command passes (as
    --settings) and install.ps1 never copies anywhere (spec #285)."""

    def test_no_project_settings_file_loads_in_every_session(self):
        # Spec #285, story 21: it held no protection every session needs, so a plain session here gets user level alone.
        self.assertFalse(os.path.exists(os.path.join(ROOT, ".claude", "settings.json")))

    def test_the_lead_settings_keys_are_exactly_these(self):
        # Connectors off and Matt's plugin on are user level's since #291; the lead's plugins load by --plugin-dir and
        # the gate is the lead plugin's own hook (#289). Never advisorModel, autoMemoryDirectory or env (story 23): a
        # --settings file outranks .claude/settings.local.json, and its CLAUDE_CODE_PLUGIN_DIRS replaces the PC's own.
        self.assertEqual(sorted(load(*LEAD_SETTINGS)), sorted(["$schema", "worktree", "skillOverrides"]))

    def test_the_skill_overrides_are_exactly_these(self):
        # Only what this repo alone turns off: its browser is Playwright, and nothing here calls the Claude API. The
        # user-level pre-merge-review is off while it overlaps the lead plugin's (story 29); an override never reaches
        # a plugin skill (2.1.346), so lead:pre-merge-review stays on.
        self.assertEqual(load(*LEAD_SETTINGS)["skillOverrides"], dict.fromkeys([
            "built-in-browser", "chrome-browser", "claude-api", "pre-merge-review",
        ], "off"))

    def test_no_skill_is_turned_off_in_both_the_template_and_the_project(self):
        # Overrides from both levels apply, key by key (2.1.346), so a skill the template turns off stays off.
        project = load(*LEAD_SETTINGS)["skillOverrides"]
        self.assertEqual(set(project) & set(template().get("skillOverrides", {})), set())

    def test_no_template_key_is_repeated_in_the_project(self):
        # The template sets them at user level on every PC (the claude.ai sync switches among them); skillOverrides is
        # the one key both hold, as each level's overrides apply key by key (above).
        both = set(load(*LEAD_SETTINGS)) & set(template())
        self.assertEqual(both - {"skillOverrides"}, set())

    def test_matts_per_repo_setup_is_in_place(self):
        # What his setup-matt-pocock-skills writes: the Agent skills block in CLAUDE.md points at each docs/agents file.
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            claude_md = f.read()
        self.assertIn("\n## Agent skills\n", claude_md)
        block = claude_md.split("\n## Agent skills\n", 1)[1].split("\n## ", 1)[0]
        for name in ("issue-tracker.md", "triage-labels.md", "domain.md"):
            self.assertIn("docs/agents/" + name, block)
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "docs", "agents", name)), name)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "GLOSSARY.md")))  # single-context: one root glossary

    def test_the_tracker_is_github_without_prs_as_requests(self):
        with open(os.path.join(ROOT, "docs", "agents", "issue-tracker.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("# Issue tracker: GitHub", text)
        self.assertIn("**PRs as a request surface: no.**", text)  # the flag /triage reads

    def test_the_lead_only_sections_say_whose_they_are(self):
        # Ten of the 11 agents load this CLAUDE.md, and these sections address the lead as "you". The user chose a
        # marker in place (2026-11-30) over moving the text out or omitClaudeMd, which drops every CLAUDE.md at once.
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            claude_md = f.read()
        for heading in ("Flow", "Agents"):
            marker = "\n## %s\n" % heading
            self.assertIn(marker, claude_md)
            first = claude_md.split(marker, 1)[1].splitlines()[0]
            for token in ("lead", '"you"', "subagent"):
                self.assertIn(token, first, heading)

    def test_the_tracker_closes_work_through_pull_requests(self):
        # Matt's implement-spec asks whether "the issue tracker closes work through PRs": yes opens one PR that closes
        # the spec and its tickets; no closes each ticket with gh issue close and stops on the integration branch.
        with open(os.path.join(ROOT, "docs", "agents", "issue-tracker.md"), encoding="utf-8") as f:
            text = f.read()
        closing = [l for l in text.splitlines() if "closes work through pull requests" in l]
        self.assertTrue(closing, "the tracker doc never says how work closes")
        self.assertIn("Closes #", text)

    def test_the_five_triage_roles_map_to_labels(self):
        with open(os.path.join(ROOT, "docs", "agents", "triage-labels.md"), encoding="utf-8") as f:
            rows = [r.split("|") for r in f.read().splitlines() if r.startswith("| `")]
        mapping = {cells[1].strip().strip("`"): cells[2].strip().strip("`") for cells in rows}
        self.assertEqual(mapping, {
            role: role for role in ("needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix")})

    def test_no_retired_superpowers_plan_or_skill_is_left(self):
        self.assertFalse(os.path.exists(os.path.join(ROOT, "docs", "superpowers")))
        for folder in (os.path.join(ROOT, "skills"), os.path.join(ROOT, ".claude", "plugin")):
            for dirpath, _, files in os.walk(folder):
                for name in files:
                    if name.endswith(".md"):
                        with open(os.path.join(dirpath, name), encoding="utf-8") as f:
                            self.assertNotIn("superpowers:", f.read(), os.path.join(dirpath, name))

    def test_the_gate_is_the_lead_plugins_hook_alone(self):
        # The lead's gate is the lead plugin's own hook (#289, tests/test_pre_merge.py), so the settings file wires none.
        self.assertNotIn("hooks", load(*LEAD_SETTINGS))
        # The gate script has one source, the lead plugin's (spec #285, #289): the user-level copy other projects' hooks
        # name is installed from it until that copy retires, so no second gate.py can drift from it.
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "plugins", "lead", "skills", "pre-merge-review", "gate.py")))
        self.assertFalse(os.path.exists(os.path.join(ROOT, "skills", "pre-merge-review")))
        # .claude/hooks holds the roster's scripts, wired in each agent's own file and never here (tests/test_roster.py).

    def test_no_mcp_server_starts_with_a_session(self):
        # The browser is the live checker's own server and the docs server the platform scout's (tests/test_roster.py).
        self.assertFalse(os.path.exists(os.path.join(ROOT, ".mcp.json")))
        self.assertNotIn("enabledMcpjsonServers", load(*LEAD_SETTINGS))

    def test_an_agents_worktree_starts_at_the_leads_head(self):
        # Without it an isolated agent's worktree starts at the default branch, not the integration tip (2.1.346: a
        # --settings file's worktree.baseRef reaches the lead's isolated subagents).
        self.assertEqual(load(*LEAD_SETTINGS)["worktree"], {"baseRef": "head"})


if __name__ == "__main__":
    unittest.main()
