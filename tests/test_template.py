"""The settings.json template: no plugin, marketplace, hook or MCP rule (Claude Code's defaults); the skills no project uses are off.
This repo's own project config (.claude/settings.json, .mcp.json) holds the tools it uses itself."""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Keys the template once held and no longer may: each is back at Claude Code's default.
REMOVED_KEYS = (
    "enabledPlugins", "extraKnownMarketplaces", "hooks", "deniedMcpServers", "modelSettings",
    "enableArtifact", "enableWorkflows",
)
REMOVED_ENV = ("CLAUDE_CODE_SUBAGENT_MODEL", "CLAUDE_CODE_DISABLE_FAST_MODE")
# The skills no project uses, off for every project. deep-research's bare name is reserved in 2.1.332: an override
# stored under it is ignored, so it takes the qualified one.
UNIVERSAL_SKILLS_OFF = (
    "docx", "pdf", "pptx", "xlsx", "docs", "dataviz", "computer-use", "anthropic-skills:deep-research",
    "claude-approvals", "fewer-permission-prompts", "app-icon",
)


def template():
    with open(os.path.join(ROOT, "settings.json"), encoding="utf-8") as f:
        return json.load(f)


class TemplatePolicyTest(unittest.TestCase):
    def test_none_of_the_removed_keys_is_present(self):
        t = template()
        for key in REMOVED_KEYS:
            self.assertNotIn(key, t)
        self.assertNotIn("deny", t["permissions"])
        for name in REMOVED_ENV:
            self.assertNotIn(name, t["env"])

    def test_the_keys_are_exactly_these(self):
        t = template()
        self.assertEqual(sorted(t), sorted([
            "permissions", "model", "effortLevel", "theme", "env", "statusLine", "autoCompactWindow", "feedbackDrafts",
            "autoUpdatesChannel", "skipDangerousModePermissionPrompt", "switchModelsOnFlag", "agentPushNotifEnabled",
            "tui", "editorMode", "remoteControlAtStartup", "skillOverrides",
        ]))
        self.assertEqual(t["permissions"], {"defaultMode": "bypassPermissions"})
        self.assertEqual(sorted(t["env"]), ["CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION", "CLAUDE_CODE_NATIVE_CURSOR", "CLAUDE_CODE_PLUGIN_DIRS"])
        self.assertEqual(t["statusLine"], {"type": "command", "command": "python -I -S ~/.claude/statusbar.py", "refreshInterval": 60})

    def test_the_kept_pieces_are_wired(self):
        t = template()
        self.assertEqual(t["theme"], "custom:clear")
        self.assertEqual(t["env"]["CLAUDE_CODE_PLUGIN_DIRS"], "<repo>/mods/session-cards")
        self.assertEqual(t["feedbackDrafts"], "off")

    def test_the_main_agent_runs_opus_at_xhigh(self):
        t = template()
        self.assertEqual(t["model"], "opus")
        self.assertEqual(t["effortLevel"], "xhigh")

    def test_the_universal_skill_overrides_are_exactly_these_and_all_off(self):
        overrides = template()["skillOverrides"]
        self.assertEqual(overrides, dict.fromkeys(UNIVERSAL_SKILLS_OFF, "off"))
        self.assertEqual(len(overrides), 11)
        self.assertNotIn("deep-research", overrides)


def load(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return json.load(f)


GATE = "python -I -S ~/.claude/skills/pre-merge-review/gate.py check; exit 0"


class ProjectConfigTest(unittest.TestCase):
    """This repo's own .claude/settings.json and .mcp.json, which install.ps1 never copies anywhere."""

    def test_the_project_settings_keys_are_exactly_these(self):
        s = load(".claude", "settings.json")
        self.assertEqual(sorted(s), sorted(["$schema", "disableClaudeAiConnectors", "enabledMcpjsonServers", "skillOverrides", "hooks", "enabledPlugins"]))
        self.assertIs(s["disableClaudeAiConnectors"], True)
        # Matt Pocock's skills, at project scope: `claude plugin install ... --scope project` writes this.
        self.assertEqual(s["enabledPlugins"], {"mattpocock-skills@claude-plugins-official": True})

    def test_the_skill_overrides_are_exactly_these(self):
        # Only what this repo alone turns off: its browser is Playwright, and nothing here calls the Claude API.
        self.assertEqual(load(".claude", "settings.json")["skillOverrides"], dict.fromkeys([
            "built-in-browser", "chrome-browser", "claude-api",
        ], "off"))

    def test_no_skill_is_turned_off_in_both_the_template_and_the_project(self):
        # Overrides from both scopes apply here, key by key (2.1.332), so a skill the template turns off stays off.
        project = load(".claude", "settings.json")["skillOverrides"]
        self.assertEqual(set(project) & set(template().get("skillOverrides", {})), set())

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

    def test_the_five_triage_roles_map_to_labels(self):
        with open(os.path.join(ROOT, "docs", "agents", "triage-labels.md"), encoding="utf-8") as f:
            rows = [r.split("|") for r in f.read().splitlines() if r.startswith("| `")]
        mapping = {cells[1].strip().strip("`"): cells[2].strip().strip("`") for cells in rows}
        self.assertEqual(mapping, {
            role: role for role in ("needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix")})

    def test_no_retired_superpowers_plan_or_skill_is_left(self):
        self.assertFalse(os.path.exists(os.path.join(ROOT, "docs", "superpowers")))
        for folder in (os.path.join(ROOT, "skills"), os.path.join(ROOT, ".claude", "skills")):
            for dirpath, _, files in os.walk(folder):
                for name in files:
                    if name.endswith(".md"):
                        with open(os.path.join(dirpath, name), encoding="utf-8") as f:
                            self.assertNotIn("superpowers:", f.read(), os.path.join(dirpath, name))

    def test_the_gate_is_the_one_hook(self):
        hooks = load(".claude", "settings.json")["hooks"]
        self.assertEqual(hooks, {"PreToolUse": [{"matcher": "Bash|PowerShell", "hooks": [
            {"type": "command", "command": GATE, "timeout": 30}]}]})
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "skills", "pre-merge-review", "gate.py")))
        self.assertFalse(os.path.exists(os.path.join(ROOT, ".claude", "hooks")))

    def test_every_mcp_server_is_approved_by_its_exact_name(self):
        servers = load(".mcp.json")["mcpServers"]
        self.assertEqual(sorted(servers), ["playwright"])
        self.assertEqual(load(".claude", "settings.json")["enabledMcpjsonServers"], sorted(servers))

    def test_playwright_is_pinned_headless_and_isolated(self):
        p = load(".mcp.json")["mcpServers"]["playwright"]
        self.assertEqual(p["command"], "cmd")  # npx needs the cmd /c wrapper on native Windows
        self.assertEqual(p["args"][:3], ["/c", "npx", "-y"])
        self.assertRegex(p["args"][3], r"^@playwright/mcp@\d+\.\d+\.\d+$")
        for flag in ("--headless", "--isolated"):
            self.assertIn(flag, p["args"])
        self.assertEqual(p["args"][p["args"].index("--browser") + 1], "msedge")  # on every Windows PC, unlike Chrome

    def test_playwright_output_is_ignored(self):
        with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as f:
            self.assertIn(".playwright-mcp/", f.read().splitlines())


if __name__ == "__main__":
    unittest.main()
