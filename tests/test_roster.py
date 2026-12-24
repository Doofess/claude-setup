"""The roster contract: the 9 agent files in .claude/agents, as the user approved them on 2026-11-29 (ticket #78), less
statusbar-dev, retired with statusbar.py (#326, spec #317), and less the mod's builder, which left with better-tui for
its own repository (#487, spec #480).

It pins promises, not wording: a name, a model, an allowlist, a preloaded skill that resolves, a guard that is wired
and carries its reason. What each lever does on the engine was proven by live probes; this test keeps the files from
drifting away from what was proven."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Why: the shared helpers sit beside this file
from support import front_and_body, git_bash, hooks_of, load, section, top, write

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENTS = os.path.join(ROOT, ".claude", "agents")
HOOKS = os.path.join(ROOT, ".claude", "hooks")

SCOUT_TOOLS = "Read, Grep, Glob, Bash, PowerShell, WebFetch, WebSearch, Write"
CHECK_EDIT = ("PostToolUse", "Edit|Write", "check_edit.py")
BUILDER_GUARD = ("PreToolUse", "Bash|PowerShell", "git_guard.py builder")
SCOUT_GUARD = ("PreToolUse", "Bash|PowerShell", "git_guard.py scout")
TDD = "mattpocock-skills:tdd"
# claude-setup's lead agent (spec #285, C5, C34): the main session `lead` starts, outside the roster, the one agent file with
# the Agent tool; its settings file sits beside it as .claude/<name>-settings.json.
LEAD = "claude-setup"
LEAD_SETTINGS = os.path.join(ROOT, ".claude", LEAD + "-settings.json")
# The project plugin (spec #285, C35, C10): this repo's own skills, named setup:<skill>, loaded only by `lead`. Not
# claude-setup: `claude plugin validate` reserves every name starting with "claude-" (the owner's ruling on #285,
# 2026-12-13).
PROJECT = "setup"
PROJECT_PLUGIN = os.path.join(ROOT, ".claude", "plugin")
LIVE_CHECK = PROJECT + ":live-check"
SETUP_CHECK = PROJECT + ":setup-check"
# The arguments `lead` passes here (#293), with the checkout's plugins/lead in place of the install's copy.
LEAD_LAUNCH = "--agent %s --settings .claude/%s-settings.json --plugin-dir .claude/plugin --plugin-dir plugins/lead" % (
    LEAD, LEAD)

# name: (model, effort, tools, preloaded skills, hooks as (event, matcher, script and arguments))
# #286 (the owner, 2026-12-13): demo_guard.py is gone; a demo's stop through stop-demo.ps1 is an instruction now.
ROSTER = {
    "installer-dev": ("opus", "high", "Read, Edit, Write, Grep, Glob, Bash, PowerShell", [TDD], [CHECK_EDIT, BUILDER_GUARD]),
    "skill-writer": ("opus", "high", "Read, Edit, Write, Grep, Glob, Bash, PowerShell, Skill",
                     [TDD, "mattpocock-skills:writing-for-agents"], [CHECK_EDIT, BUILDER_GUARD]),
    "docs-writer": ("sonnet", "medium", "Read, Edit, Write, Grep, Glob, Bash", [], [BUILDER_GUARD]),
    # #504 (spec #500): the engine scout keeps engine.ps1's commands in its own file and preloads none of the live check.
    "engine-scout": ("sonnet", "medium", SCOUT_TOOLS, [],
                     [("PreToolUse", "Write", "notes_guard.py claude-code"), SCOUT_GUARD]),
    "platform-scout": ("sonnet", "medium", SCOUT_TOOLS, [],
                       [("PreToolUse", "Write", "notes_guard.py windows"), SCOUT_GUARD]),
    "live-checker": ("sonnet", "medium", "Read, Write, Grep, Glob, Bash, PowerShell", [LIVE_CHECK], [SCOUT_GUARD]),
    "machine-checker": ("sonnet", "medium", "Read, Grep, Glob, Bash, PowerShell", [SETUP_CHECK], [SCOUT_GUARD]),
    "test-runner": ("haiku", "low", "Bash, Read", [], [SCOUT_GUARD]),
    # The merger edits code when it resolves a conflict, so its edits are checked as a builder's are (#114).
    "merger": ("sonnet", "medium", "Read, Edit, Grep, Glob, Bash", [],
               [CHECK_EDIT, ("PreToolUse", "Bash|PowerShell", "git_guard.py merger")]),
}
# #326 (spec #317, "Roster"): statusbar-dev retired with statusbar.py. #487 (spec #480): the mod's builder left with
# better-tui, which Doofess/better-tui builds now.
BUILDERS = ("installer-dev", "skill-writer", "docs-writer")
CODE_BUILDERS = BUILDERS[:2]
# #549: how a file whose agent loads the global rules points at the public-text rule, and the procedure #548 replaced,
# each phrase of which had an agent work on the owner's pages unasked.
PUBLIC_WRITING = "the global rules' `## Public writing`"
OLD_PUBLIC_WRITING = (r"(?i)fact-only|facts for (?:a|the lead's|its) brief|writing Project|Placing it unchanged"
                      r"|while placing|reworded prose|pictures you need|leave its place marked")
SCOUTS = ("engine-scout", "platform-scout")
# The agents that can run a live-check demo: one preloads live-check, and one holds the Skill tool, which loads it as it
# is model-invocable (#286, PR #288 review round 3). #504: the engine scout preloads it no more.
DEMO_RUNNERS = ("live-checker", "skill-writer")
# Tracked top-level entries no builder owns, each with why.
NO_BUILDER = {
    "tests/": "a test goes with the code it tests (the runner itself is skill-writer's, in OWNED_FILES)",
    "GLOSSARY.md": "Matt's domain-modeling writes it, in the lead's grilling with the user (docs/agents/domain.md)",
    "LICENSE": "the user's own choice of licence",
    "README.md": "public text, the user's alone: no ticket takes it (global/CLAUDE.md, Public writing; #548, #549)",
    ".gitignore": "a line goes with the change that needs it, as a test does",
    ".worktreeinclude": "a line goes with the change that needs it, as a test does (#143: the shared memory setting)",
    "devops-manifest.toml": "an entry goes with the change that needs it, so any builder edits its own feature's entry (#261)",
    "devops-manifest.schema.json": "it changes with tests/test_devops_manifest.py, which checks the manifest by it (#261)",
}
# Files the user gave a builder on 2026-11-30 (#103): named in its description, scope line, standing seams and row.
# #516 (spec #512): the new installer's entries have their owner before the tickets that create them (#517, #522, #540).
OWNED_FILES = {
    "skill-writer": ("tests/run.py", "tests/test_runner.py"),
    # #489: the Node package and its linter's config left with the mod (spec #480)
    "installer-dev": ("ruff.toml", "install.py", "installer/", "SETUP.md", ".github/"),
}
SKILL_TOOL = ("skill-writer",)
OMIT_CLAUDE_MD =("test-runner", "merger", "live-checker", "machine-checker")
MAX_TURNS = {"live-checker": "60", "machine-checker": "40", "test-runner": "15", "merger": "40"}
# Skills that live outside this repo: Claude Code's built-in one, and Matt Pocock's plugin under its qualified names.
OUTSIDE_SKILLS = {TDD, "mattpocock-skills:writing-for-agents"}
# Every key a roster file may use. permissionMode, background and initialPrompt do nothing for a subagent here
# (2.1.332); memory would hand a scout Write and Edit and keep a second memory beside the wiki.
KEYS = {"name", "description", "model", "effort", "tools", "disallowedTools", "skills", "mcpServers", "hooks",
        "isolation", "maxTurns", "omitClaudeMd", "color"}
# Each agent's colour, by role (the owner's decisions Q79 and Q81 on #326, 2026-12-14): the mod draws an agent row's name
# in it (#331). Red stays unused, as the mod draws errors in red.
COLOURS = {"installer-dev": "orange", "skill-writer": "blue", "docs-writer": "green",
           "engine-scout": "cyan", "platform-scout": "cyan", "live-checker": "yellow", "machine-checker": "yellow",
           "test-runner": "yellow", "merger": "pink"}
# The eight values the engine takes (read from the docs and the 2.1.346 binary, wiki note of 2026-12-14); a typo fails
# silently.
ENGINE_COLOURS = {"red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"}
# @playwright/mcp's tools at the pinned version (tools/list over stdio, 2026-11-30), and the ones the live-checker's jobs
# use: open the served page, size it, wait for it, read it, screenshot it, close it.
PLAYWRIGHT_VERSION = "0.0.86"
PLAYWRIGHT_TOOLS = {"browser_" + t for t in (
    "click", "close", "console_messages", "drag", "drop", "emulate_media", "evaluate", "file_upload", "fill_form", "find",
    "handle_dialog", "hover", "navigate", "navigate_back", "network_request", "network_requests", "press_key", "resize",
    "run_code_unsafe", "select_option", "snapshot", "tabs", "take_screenshot", "type", "wait_for")}
BROWSER_JOB_TOOLS = {"browser_" + t for t in ("navigate", "resize", "wait_for", "snapshot", "take_screenshot", "close")}
# #519 (spec #512): each picks its interpreter itself, so it runs where Python has only one of its two names; what the
# form does on each PC is HookCommandTest's (tests/test_agent_hooks.py).
HOOK_COMMAND = '"$(command -v python || command -v python3)" -I -S "$CLAUDE_PROJECT_DIR/.claude/hooks/'
SUITE = "python tests/run.py"  # the whole Python suite, test classes in parallel (#91)
# Each plugin claude-setup ships, by its folder (#289); `|| exit 1` stops at the first that fails.
# #296: and the project plugin, .claude/plugin, validated beside them. #491 (spec #480): no repo root since the
# marketplace it validated left with better-tui for Doofess/better-tui.
PLUGINS_VALIDATE = 'for p in plugins/*/ .claude/plugin/; do claude plugin validate --strict "$p" || exit 1; done'
# An async subagent's foreground shell call moves to the background after this, whatever its timeout (2.1.332).
SUBAGENT_FOREGROUND_CAP_S = 180


def read(name):
    with open(os.path.join(AGENTS, name + ".md"), encoding="utf-8") as f:
        return front_and_body(f.read())


def rules():
    """The project rules, CLAUDE.md, which every session here loads but the four that omit it."""
    with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
        return f.read()


def lead_section(heading):
    """A `## <heading>` section of the lead agent's own body, which only the lead's session loads (#505)."""
    return section(read(LEAD)[1], heading)


def repo_skill(name):
    """A preloaded skill's SKILL.md in this repo: a global skill under skills/ by its bare name, a project plugin skill
    under .claude/plugin/skills/ by <the plugin's name>:<skill>; None for a skill from elsewhere."""
    plugin, _, skill = name.rpartition(":")
    if not plugin:
        path = os.path.join(ROOT, "skills", name, "SKILL.md")
    else:
        with open(os.path.join(PROJECT_PLUGIN, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            if json.load(f)["name"] != plugin:
                return None
        path = os.path.join(PROJECT_PLUGIN, "skills", skill, "SKILL.md")
    return path if os.path.isfile(path) else None


def read_skill(name):
    with open(repo_skill(name), encoding="utf-8") as f:
        return f.read()


def browser_args(agents):
    """The live-checker's browser server's arguments to cmd."""
    block = "\n".join(agents["live-checker"][0]["mcpServers"])
    return json.loads(re.search(r"args: (\[.*\])", block).group(1))


def browser_package(args):
    """The package npx runs: the word after `npx -y`."""
    i = args.index("npx")
    assert args[i + 1] == "-y", args
    return args[i + 2]


def tracker_doc():
    with open(os.path.join(ROOT, "docs", "agents", "issue-tracker.md"), encoding="utf-8") as f:
        return f.read()


def lines_with_text(text, token):
    return [line for line in text.splitlines() if token in line]


def items(block):
    return [line.strip()[2:] for line in block] if isinstance(block, list) else []


class RosterTest(unittest.TestCase):
    def setUp(self):
        self.agents = {name: (top(read(name)[0]), read(name)[1], read(name)[0]) for name in ROSTER}

    def scope(self, name):
        """A builder's scope line: the first paragraph of its body."""
        return self.agents[name][1].strip().split("\n\n", 1)[0]

    def section(self, name, heading):
        return section(self.agents[name][1], heading)

    def test_the_roster_is_exactly_these_9_files(self):
        self.assertEqual(len(ROSTER), 9)
        self.assertEqual(sorted(os.listdir(AGENTS)), sorted(name + ".md" for name in (*ROSTER, LEAD)))

    def test_the_lead_agent_is_the_main_session_lead_starts_outside_the_roster(self):
        # Spec #285, stories 44, 47 and 54: no session spawns it, it holds every tool (Agent among them, as the roster
        # spawns nothing), and it carries no guard: the lead pushes and writes to GitHub behind the lead plugin's gate.
        front, body = read(LEAD)
        keys = top(front)
        self.assertNotIn(LEAD, ROSTER)
        self.assertEqual(keys["name"], LEAD)
        for token in ("main session", "`lead`"):  # what keeps the lead from spawning it as a subagent
            self.assertIn(token, keys["description"])
        self.assertNotIn(": ", keys["description"])  # an unquoted `: ` would break the YAML
        self.assertEqual(set(keys) - {"name", "description"}, set())  # every tool, the session's model, no hook
        for pointer in ("`CLAUDE.md`", "`## The lead`"):
            self.assertIn(pointer, body)
        self.assertTrue(os.path.isfile(LEAD_SETTINGS))  # what makes the project one with a lead agent (story 46)

    def test_the_lead_only_sections_load_only_in_the_leads_session(self):
        # #505 (spec #500, stories 15 to 17): five of the nine agents load CLAUDE.md, so the lead's flow, its notes on
        # running the roster and the agents' guards live in the lead's own file; CLAUDE.md keeps the one roster table,
        # which ticket routing points at.
        text, body = rules(), read(LEAD)[1]
        for heading in ("Flow", "Roster", "Guards"):
            self.assertTrue(lead_section(heading).strip(), heading)
            self.assertNotIn("\n## %s\n" % heading, text, heading)
        self.assertNotIn("\n### Guards\n", text)
        # CLAUDE.md's Agents section holds the roster's intro and its table, none of the lead's bullets.
        agents = section(text, "Agents")
        self.assertEqual([line for line in agents.splitlines() if line.startswith("- ")], [], agents)
        self.assertIn("`CLAUDE.md`", body.split("\n## ", 1)[0])  # the opening points at the table
        # A subagent gets a flow rule in its brief: no roster agent's body sends it to the lead's Flow.
        for name in ROSTER:
            self.assertNotIn("## Flow", self.agents[name][1], name)
        # Every pointer at the moved sections follows them: none still finds them in CLAUDE.md.
        stale = re.compile(r"CLAUDE\.md`?(?:'s)? \(?`?(?:##+ )?(?:Flow|Guards)\b")
        # Why docs/ by its two agent folders: no test reads the user's pages, so a new one never turns the suite red (#548).
        paths = [os.path.join(ROOT, n) for n in ("CLAUDE.md", "GLOSSARY.md", "devops-manifest.toml")]
        for folder in (".claude", "docs/adr", "docs/agents", "global", "plugins", "skills", "workflows"):
            for dirpath, _, files in os.walk(os.path.join(ROOT, folder)):
                if "worktrees" in os.path.relpath(dirpath, ROOT).split(os.sep):
                    continue
                paths += [os.path.join(dirpath, n) for n in files if n.endswith((".md", ".py", ".ps1", ".js", ".json"))]
        for path in paths:
            with open(path, encoding="utf-8", errors="replace") as f:
                self.assertEqual(stale.findall(f.read()), [], os.path.relpath(path, ROOT))

    def test_every_docs_path_an_agent_file_names_exists_and_none_names_a_history(self):
        # #505 (spec #500, story 31): docs-writer named a pictures folder that no longer exists, and the manual's
        # History section, which leaves the manual (story 29).
        for file in sorted(os.listdir(AGENTS)):
            with open(os.path.join(AGENTS, file), encoding="utf-8") as f:
                text = f.read()
            for path in re.findall(r"\bdocs/[\w.-]+(?:/[\w.<>-]+)*/?", text):
                path = path.rstrip(".")
                if "<" not in path:
                    self.assertTrue(os.path.exists(os.path.join(ROOT, path)), "%s names %s" % (file, path))
            self.assertNotRegex(text, r"\bHistory\b", file)

    def test_each_agent_has_its_name_description_model_effort_and_allowlist(self):
        for name, (model, effort, tools, _, _) in ROSTER.items():
            keys = self.agents[name][0]
            self.assertEqual(keys["name"], name)
            self.assertEqual((keys["model"], keys["effort"]), (model, effort), name)
            self.assertEqual(keys["tools"], tools, name)
            self.assertGreater(len(keys["description"]), 60, name)
            self.assertNotIn(": ", keys["description"], name)  # an unquoted `: ` would break the YAML

    def test_each_agent_has_its_roles_colour_from_the_engines_eight_and_none_is_red(self):
        self.assertEqual(set(COLOURS), set(ROSTER))
        self.assertLessEqual(set(COLOURS.values()), ENGINE_COLOURS - {"red"})
        for name, colour in COLOURS.items():
            self.assertEqual(self.agents[name][0].get("color"), colour, name)

    def test_no_agent_can_spawn_agents_or_uses_an_unproven_key(self):
        for name in ROSTER:
            keys = self.agents[name][0]
            self.assertEqual(set(keys) - KEYS, set(), name)
            self.assertNotIn("Agent", keys["tools"].split(", "), name)

    def test_builders_are_isolated_and_nobody_else_is(self):
        for name in ROSTER:
            self.assertEqual(self.agents[name][0].get("isolation"), "worktree" if name in BUILDERS else None, name)

    def test_the_project_bases_a_worktree_on_the_leads_head(self):
        # Without it an isolated agent starts at the default branch, not at the integration tip (2.1.332); the lead's
        # settings file carries it, and a --settings file's worktree.baseRef reaches its subagents (2.1.346).
        with open(LEAD_SETTINGS, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["worktree"], {"baseRef": "head"})

    def test_preloaded_skills_are_as_approved_and_every_one_resolves(self):
        for name, (_, _, _, skills, _) in ROSTER.items():
            self.assertEqual(items(self.agents[name][0].get("skills")), skills, name)
            for skill in skills:
                self.assertTrue(repo_skill(skill) or skill in OUTSIDE_SKILLS, skill)

    def test_the_project_skills_live_in_the_project_plugin_named_setup(self):
        # Spec #285, stories 16, 18 and 42: only the lead and its subagents load them, as setup:<skill>; a skill
        # left in .claude/skills/ would load in every session here, plain ones too.
        with open(os.path.join(PROJECT_PLUGIN, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["name"], PROJECT)
        self.assertEqual(sorted(os.listdir(os.path.join(PROJECT_PLUGIN, "skills"))), ["live-check", "setup-check"])
        self.assertFalse(os.path.exists(os.path.join(ROOT, ".claude", "skills")))
        self.assertFalse(os.path.exists(os.path.join(ROOT, "skills", "setup-check")))
        for name in (LIVE_CHECK, SETUP_CHECK):
            self.assertRegex(read_skill(name), r"\A---\nname: %s\n" % name.split(":")[1], name)

    def test_every_code_builder_preloads_tdd_and_knows_where_its_pointer_leads(self):
        # Why (#114): the Skill tool brings the whole skill listing into every spawn, and preloads arrive without it, so
        # only the builders whose tickets reach other skills hold it. tdd points at codebase-design through the Skill
        # tool; a builder without it says what it does there instead.
        for name in CODE_BUILDERS:
            keys = self.agents[name][0]
            self.assertIn(TDD, items(keys["skills"]), name)
            has_skill = "Skill" in keys["tools"].split(", ")
            self.assertEqual(has_skill, name in SKILL_TOOL, name)
            if not has_skill:
                self.assertIn("`codebase-design`", self.section(name, "Pitfalls"), name)
        self.assertNotIn("skills", self.agents["docs-writer"][0])  # prose has no red-green loop

    def test_a_code_builders_docs_step_leaves_public_text_to_the_global_rule(self):
        # #549 (the owner's rule of 2026-12-24, #548, SIM 0069): the step had a builder cut and correct his pages and
        # report the lines it left. The rule has one home, the global rules, which the step points at.
        with open(os.path.join(ROOT, "global", "CLAUDE.md"), encoding="utf-8") as f:
            self.assertTrue(section(f.read(), "Public writing").strip())  # the heading each pointer names
        for name in CODE_BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            step = loop[loop.index("5. **Docs.**"):loop.index("6. **")]
            self.assertIn(PUBLIC_WRITING, step, name)
            self.assertNotRegex(step + loop[loop.index("9. **Report**"):], OLD_PUBLIC_WRITING, name)

    def test_the_docs_writer_writes_the_agent_docs_and_leaves_public_text_to_the_global_rule(self):
        # #549: decisions 9 and 40 of #548 give a placement and an asked edit to the session the user asked, and decision
        # 21 has no agent mark a place for a picture in his page.
        description, body = self.agents["docs-writer"][0]["description"], self.agents["docs-writer"][1]
        scope = self.scope("docs-writer")
        row = lines_with_text(rules(), "| `docs-writer` |")
        self.assertEqual(len(row), 1, row)
        for where, part in (("description", description), ("scope line", scope), ("row", row[0])):
            for token in ("docs/agents/", "docs/adr/"):
                self.assertIn(token, part, where)
            self.assertNotRegex(part, r"README|\bmanual\b", where)  # what the lead would brief it on
        self.assertIn(PUBLIC_WRITING, scope)
        self.assertNotRegex(body + row[0], OLD_PUBLIC_WRITING)

    def test_ticket_routing_and_the_leads_flow_leave_public_text_out(self):
        # #549: Matt's to-tickets reads the routing, so his pages stay out of a breakdown there (decision 30 of #548); a
        # finding on one is dropped by the review skill (decision 4), so the Flow sends none on.
        rule = rules().split("\n### Ticket routing\n", 1)[1].split("\n## ", 1)[0]
        own = lines_with_text(rule, "code ticket's own doc lines")
        self.assertEqual(len(own), 1, rule)
        self.assertIn(PUBLIC_WRITING, own[0])
        self.assertNotRegex(rule, OLD_PUBLIC_WRITING)
        self.assertNotRegex(read(LEAD)[1], OLD_PUBLIC_WRITING)

    def test_the_merger_never_merges_a_public_page_by_hand(self):
        # #549, decisions 12 and 13 of #548: it loads no rules file, so its own file carries the rule with its reason.
        # MergerIntegrationWorktreeTest (tests/test_agent_hooks.py) runs each command the step names through its guard.
        body = self.agents["merger"][1]
        step = body[body.index("2. **Merge.**"):body.index("3. **Green.**")]
        self.assertIn("A public page", step)
        rule = step[step.index("A public page"):]
        for token in ("README", "manual", "outside the repo", "the user's alone", "last placed", "whole",
                      "`git merge --abort`", 'only "conflict in <path>"'):
            self.assertIn(token, rule)
        self.assertIn("public page", section(body, "Report"))
        # Decision 46: a clean merge of two versions is a page the user never wrote, so the merger looks for one before
        # it merges and holds the commit back. Why not --ours and --theirs: they take a side of a conflicted path only,
        # and after a clean merge leave the mixed page as it is.
        for token in ("`git diff --name-only HEAD...<builder branch>`", "`git diff --name-only <builder branch>...HEAD`",
                      "`--no-commit`", "conflict or not", "`git checkout HEAD -- <path>`",
                      "`git checkout MERGE_HEAD -- <path>`", "`git commit --no-edit`"):
            self.assertIn(token, rule)
        self.assertNotRegex(rule, r"--(?:ours|theirs)\b")

    def test_the_lead_asks_the_user_which_version_of_a_public_page_stands_and_says_nothing_else_of_it(self):
        # #549, decision 47 of #548: the merger's abort reaches the user as one question, and the answer goes back.
        rule = lines_with_text(lead_section("Flow"), '"conflict in <path>"')
        self.assertEqual(len(rule), 1)
        for token in ("merger", "tell the user only", "which side's version stands", "quoted with its date"):
            self.assertIn(token, rule[0])
        body = self.agents["merger"][1]
        self.assertIn("quoted in your brief", body[body.index("A public page"):body.index("3. **Green.**")])

    def test_the_live_checker_takes_a_docs_picture_only_on_the_users_own_ask(self):
        # #549, decisions 2, 13 and 21 of #548: a picture a public page embeds is part of the page. It loads no rules
        # file, so its own file carries the rule with its reason; its description and row are what the lead briefs by.
        rule = lines_with_text(self.section("live-checker", "A docs picture"), "the user's alone")
        self.assertEqual(len(rule), 1)
        for token in ("README", "manual", "outside the repo", "only when the brief quotes the user's own message",
                      "date", "where that message says", "take none"):
            self.assertIn(token, rule[0])
        row = lines_with_text(rules(), "| `live-checker` |")
        self.assertEqual(len(row), 1, row)
        for part in (self.agents["live-checker"][0]["description"], row[0]):
            self.assertIn("a docs picture the user asked for", part)

    def test_matts_plugin_comes_from_user_level_and_nothing_here_turns_it_off(self):
        # #291: install.ps1 turns it on at user scope (MattPluginTest in tests/test_install.py); a project file that
        # set it false would drop every code builder's preloaded tdd, with only a debug-log warning.
        self.assertFalse(os.path.exists(os.path.join(ROOT, ".claude", "settings.json")))
        with open(LEAD_SETTINGS, encoding="utf-8") as f:
            self.assertNotIn("enabledPlugins", json.load(f))

    def test_scouts_cannot_edit_and_write_only_behind_the_notes_and_git_guards(self):
        for name in SCOUTS:
            keys, _, front = self.agents[name]
            tools = keys["tools"].split(", ")
            self.assertNotIn("Edit", tools)
            self.assertNotIn("NotebookEdit", tools)
            self.assertNotIn("memory", keys)  # memory would add Read, Write and Edit on its own folder
            # Why the shell is guarded too: Bash and PowerShell could commit or push in the wiki clone.
            found = [h[:3] for h in hooks_of(front)]
            self.assertEqual([h[:2] for h in found[:2]], [("PreToolUse", "Write"), ("PreToolUse", "Bash|PowerShell")])
            self.assertIn(HOOK_COMMAND + 'git_guard.py" scout', [h[2] for h in found])

    def test_the_platform_scout_covers_all_three_systems_in_its_description_scope_and_sources(self):
        # #516 (spec #512): the installer runs on three systems, so the scout the lead sends has sources for each.
        for where, part in (("description", self.agents["platform-scout"][0]["description"]),
                            ("scope", self.scope("platform-scout")),
                            ("sources", self.section("platform-scout", "Sources, strongest first"))):
            for system in ("Windows", "macOS", "Linux"):
                self.assertRegex(part, r"\b%s\b" % system, where)

    def test_every_agent_with_a_shell_carries_a_git_guard(self):
        # Why: a shell can push or write to GitHub; each role's profile (builder, merger, scout) says what it may do.
        # Any agent file, not just the roster's: a new agent with a shell gets a profile too. The lead is the one that
        # writes to GitHub, behind the lead plugin's gate (spec #285).
        for file in sorted(os.listdir(AGENTS)):
            if not file.endswith(".md") or file == LEAD + ".md":
                continue
            front, _ = read(file[:-3])
            if not {"Bash", "PowerShell"}.intersection(top(front)["tools"].split(", ")):
                continue
            guards = [h for h in hooks_of(front) if h[2].startswith(HOOK_COMMAND + 'git_guard.py" ')]
            self.assertEqual([h[1] for h in guards], ["Bash|PowerShell"], file)
            self.assertIn(guards[0][2].rsplit(" ", 1)[1], ("builder", "merger", "scout"), file)

    def test_a_scout_finds_its_notes_folder_in_the_wiki_as_its_guard_does(self):
        # #536 (spec #512): the folder its file sends notes to is the one its guard allows, in the wiki this PC's config
        # names, else the state file; no scout loads the chief-of-staff skill, so its own file says where to look.
        for name, folder in (("engine-scout", "claude-code"), ("platform-scout", "windows")):
            _, body, front = self.agents[name]
            self.assertIn('notes_guard.py" %s\'' % folder, front)
            self.assertIn("`<wiki>/shared/notes/%s/" % folder, body)
            self.assertRegex(body, r"`<wiki>`[^\n]*`wikiFolder`[^\n]*`~/\.claude/claude-setup\.json`[^\n]*"
                                   r"`~/\.claude/claude-setup-state\.json`[^\n]*not set up", name)

    def test_nothing_an_agent_reads_or_runs_names_a_fixed_wiki_folder(self):
        # #536, #538 (spec #512): the wiki is where the PC's config says.
        named = []
        for top_folder in ("skills", "plugins", "workflows", "global", ".claude/agents", ".claude/hooks", ".claude/plugin"):
            for folder, subfolders, files in os.walk(os.path.join(ROOT, *top_folder.split("/"))):
                # Why: bytecode a checkout kept from before #536 still holds the old folder.
                subfolders[:] = [name for name in subfolders if name != "__pycache__"]
                for file in files:
                    path = os.path.join(folder, file)
                    with open(path, encoding="utf-8", errors="replace") as f:
                        if re.search(r"dev[\\/]+agent-wiki", f.read()):
                            named.append(os.path.relpath(path, ROOT))
        self.assertEqual(named, [])

    def test_hooks_are_as_approved_and_their_scripts_exist(self):
        wired = set()
        for name, (_, _, _, _, hooks) in ROSTER.items():
            found = hooks_of(self.agents[name][2])
            self.assertEqual("hooks" in self.agents[name][0], bool(hooks), name)
            self.assertEqual(len(found), len(hooks), name)
            for (event, matcher, command, _), (want_event, want_matcher, want_script) in zip(found, hooks):
                self.assertEqual((event, matcher), (want_event, want_matcher), name)
                # The lead's copy of the script, by its full path: a hook's cwd is the agent's own worktree.
                self.assertEqual(command, HOOK_COMMAND + want_script.replace(".py", '.py"', 1), name)
                self.assertTrue(os.path.isfile(os.path.join(HOOKS, want_script.split()[0])), want_script)
                wired.add(want_script.split()[0])
        # #286: a hook script no agent wires guards nothing, so a retired guard leaves with its wiring.
        self.assertEqual(sorted(f for f in os.listdir(HOOKS) if f.endswith(".py")), sorted(wired))

    def test_every_guard_fails_closed(self):
        # Why: a PreToolUse hook that cannot run (exit 127 with no python, exit 1 on a syntax error) lets the call run;
        # onFailure: block turns that into a refusal (2.1.332, probed in agent frontmatter on 2026-11-30, #95). The
        # PostToolUse edit check is advice, so it has none. Any agent file, not just the roster's, but the lead's, which
        # carries no guard (test_the_lead_agent_is_the_main_session_lead_starts_outside_the_roster).
        for file in sorted(os.listdir(AGENTS)):
            if not file.endswith(".md") or file == LEAD + ".md":
                continue
            front, _ = read(file[:-3])
            event, guards, reasons, shared = None, [], [], None
            lines = front.splitlines()
            for i, line in enumerate(lines):
                m = re.match(r"^  (\w+):$", line)
                if m:
                    event, shared = m.group(1), lines[i - 1].strip()
                elif line.startswith("        - type: "):
                    guards.append([event, line.split(": ", 1)[1], None])
                elif line.startswith("          onFailure: "):
                    guards[-1][2] = line.split(": ", 1)[1]
                    above = lines[i - 1].strip()
                    reasons.append(above if above.startswith("#") else shared)
            self.assertTrue(guards, file)
            # The global Guards rule (#98 item 18): every onFailure carries its reason, beside it or once above its event.
            for reason in reasons:
                self.assertRegex(reason, r"^# Why: .*onFailure.{30,}", file)
            for event, kind, on_failure in guards:
                self.assertEqual((kind, on_failure), ("command", "block" if event == "PreToolUse" else None), file)

    def test_every_hook_carries_its_reason_beside_it_and_in_the_body(self):
        for name in ROSTER:
            _, body, front = self.agents[name]
            hooks = hooks_of(front)
            for _, _, command, why in hooks:
                self.assertRegex(why, r"^# Why: .{30,}", name + ": " + command)
            self.assertEqual("\n## Guards\n" in body, bool(hooks), name)

    def test_every_agent_stops_only_its_own_processes_by_pid(self):
        # #286 (D1) and PR #288 review round 1: with demo_guard gone the rule is an instruction, and it binds every agent
        # with a shell, a demo or not: any shell can end the window host or the user's own session. Round 2 (D3, the
        # owner): only a process the agent started, by its PID; never the terminal's processes or a port killer. The
        # agents that can run a demo also stop it only through the stop script, as the live-check skill says too.
        can_load = {name for name, (_, _, tools, skills, _) in ROSTER.items()
                    if LIVE_CHECK in skills or "Skill" in tools.split(", ")}
        self.assertEqual(set(DEMO_RUNNERS), can_load)
        docs = {"live-check skill": read_skill(LIVE_CHECK), **{name: self.agents[name][1] for name in ROSTER}}
        for name, text in docs.items():
            lines = lines_with_text(text, "Stop only processes you started yourself, by their PID")
            self.assertEqual(len(lines), 1, name)
            for token in ("Never stop `claude.exe`, `WindowsTerminal.exe`, OpenConsole or conhost",
                          "never use a port killer (`kill-port`, `fkill`)",
                          "Windows Terminal hosts every window and the user's own session is a `claude.exe`"):
                self.assertIn(token, lines[0], name)
            demo = name in DEMO_RUNNERS or name == "live-check skill"
            self.assertEqual("`stop-demo.ps1` with its literal token" in lines[0], demo, name)

    def test_a_live_check_works_in_its_own_leads_scratch_folder(self):
        # #375 (spec #361): several leads run at once, so each lead's checks get C:\dev\livecheck-scratch\<lead name>,
        # which empty_scratch.py empties whole, and one lead's check never wipes another's. The live-checker learns its
        # lead from its brief, and passes it to the capture as -Lead.
        docs = {"live-check skill": read_skill(LIVE_CHECK), "live-checker": self.agents["live-checker"][1]}
        for name, text in docs.items():
            for token in ("`C:\\dev\\livecheck-scratch\\<lead name>`",
                          "empty_scratch.py C:/dev/livecheck-scratch/<lead name>", "-Lead <lead name>"):
                self.assertIn(token, text, name)
            self.assertTrue([line for line in lines_with_text(text, "brief names") if "lead" in line], name)

    def test_every_bullet_starts_its_own_line(self):
        # PR #386 review: an edit ran two of the live-checker's bullets into one line, so the second read as part of the
        # first. A sentence's end straight before "- " is such a run-together.
        docs = {"live-check skill": read_skill(LIVE_CHECK), **{name: self.agents[name][1] for name in ROSTER}}
        for name, text in docs.items():
            self.assertEqual(re.findall(r"[.:;)`]- \S.{0,40}", text), [], name)

    def test_only_the_live_checker_has_the_browser_and_only_the_platform_scout_has_the_docs(self):
        for name in ROSTER:
            keys = self.agents[name][0]
            servers = [line.strip()[2:].rstrip(":") for line in keys.get("mcpServers", []) if line.startswith("  - ")]
            self.assertEqual(servers, {"live-checker": ["browser"], "platform-scout": ["microsoft-learn"]}.get(name, []), name)
            self.assertNotIn("mcp__", keys["tools"], name)  # an agent's own server brings its tools with it
        self.assertFalse(os.path.exists(os.path.join(ROOT, ".mcp.json")))  # no server starts with every session

    def test_the_browser_is_pinned_headless_and_isolated(self):
        keys = self.agents["live-checker"][0]
        block = "\n".join(keys["mcpServers"])
        self.assertIn("command: cmd", block)  # npx needs the cmd /c wrapper on native Windows
        args = json.loads(re.search(r"args: (\[.*\])", block).group(1))
        self.assertEqual(args[0], "/c")
        self.assertRegex(browser_package(args), r"^@playwright/mcp@\d+\.\d+\.\d+$")
        for flag in ("--headless", "--isolated"):
            self.assertIn(flag, args)
        self.assertEqual(args[args.index("--browser") + 1], "msedge")  # on every Windows PC, unlike Chrome

    def test_the_browser_brings_only_the_tools_its_jobs_use(self):
        # Every tool schema loads into every spawn (about 22 KB for all 25), and on 2.1.332 only disallowedTools with exact
        # names trims an agent's own server (engine-scout, 2026-11-30). The list is the pinned version's tools/list.
        keys = self.agents["live-checker"][0]
        args = browser_args(self.agents)
        self.assertEqual(browser_package(args), "@playwright/mcp@" + PLAYWRIGHT_VERSION)  # a bump: tools/list again
        denied = keys["disallowedTools"].split(", ")
        self.assertEqual(sorted(denied), sorted("mcp__browser__" + t for t in PLAYWRIGHT_TOOLS - BROWSER_JOB_TOOLS))
        self.assertIn("mcp__browser__browser_run_code_unsafe", denied)  # arbitrary code in the browser process

    def test_the_browser_writes_outside_every_checkout(self):
        # #94: without --output-dir the server saved into the folder it ran in, the lead's checkout (sim 0011).
        args = browser_args(self.agents)
        self.assertEqual(args[args.index("--file-paths") + 1], "absolute")  # the result names the file to copy

    @unittest.skipUnless(os.name == "nt", "cmd runs the browser server on Windows")
    def test_the_browser_output_folder_survives_a_temp_folder_with_a_space(self):
        # PR #96 review round 1, finding 4: cmd expands %TEMP% before the server splits its arguments, so a TEMP with a
        # space split `%TEMP%\x` in two. The server's command line runs through cmd here, with a fake npx that prints
        # the folder it runs in and the arguments it gets, under a TEMP with a space.
        args = browser_args(self.agents)
        for arg in args:
            # Why: an argument with no space or quote reaches cmd as written, whichever program quotes the line
            # (Claude Code's spawner, Python's subprocess), so this run is the one Claude Code makes.
            self.assertRegex(arg, r'^[^\s"]+$')
        temp = tempfile.mkdtemp(suffix=" with space")
        self.addCleanup(shutil.rmtree, temp, True)
        bin_dir = os.path.join(temp, "bin")
        os.mkdir(bin_dir)
        with open(os.path.join(bin_dir, "npx.cmd"), "w") as f:
            f.write('@"%s" -I -S -c "import json,os,sys; print(json.dumps([os.getcwd()] + sys.argv[1:]))" %%*\n'
                    % sys.executable)
        env = dict(os.environ, TEMP=temp, TMP=temp, PATH=bin_dir + os.pathsep + os.environ.get("PATH", ""))
        p = subprocess.run(["cmd", *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        cwd, *argv = json.loads(p.stdout)
        self.assertEqual(argv[:2], ["-y", "@playwright/mcp@" + PLAYWRIGHT_VERSION])
        output = os.path.join(cwd, argv[argv.index("--output-dir") + 1])  # Node's path.resolve, as the server does
        self.assertEqual(*(os.path.normcase(os.path.realpath(path))
                           for path in (output, os.path.join(temp, "live-checker-browser"))))
        self.assertEqual(argv[argv.index("--file-paths") + 1], "absolute")

    def test_the_checkouts_ignore_the_browsers_default_folder(self):
        # PR #96 review round 1, finding 4: a Playwright server started in a checkout without --output-dir (a probe over
        # stdio, a file from before #94) writes .playwright-mcp/ there.
        with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as f:
            self.assertIn(".playwright-mcp/", f.read().splitlines())

    def test_the_docs_server_is_microsoft_learn_over_http(self):
        block = "\n".join(self.agents["platform-scout"][0]["mcpServers"])
        self.assertIn("type: http", block)
        self.assertIn("url: https://learn.microsoft.com/api/mcp", block)

    def test_turn_limits_are_only_on_the_bounded_jobs(self):
        # A turn limit ends an agent without a report, so a builder's or a scout's open-ended loop has none.
        for name in ROSTER:
            self.assertEqual(self.agents[name][0].get("maxTurns"), MAX_TURNS.get(name), name)

    def test_every_suite_run_is_the_runner_with_the_maximum_timeout(self):
        # #83: a shorter timeout kills a run with no counts. #91: every file runs the parallel runner.
        # #104: a one-file run through the runner (`-p`) states its own measured time, and one that may outlast the
        # engine's foreground cap for a subagent starts in the background.
        runs, files = 0, 0
        for name in ROSTER:
            for line in self.agents[name][1].splitlines():
                self.assertNotIn("unittest discover", line, name)  # the one-process run, about 5 minutes
                if SUITE in line:
                    timeouts = [int(n) for n in re.findall(r"\btimeout\D{0,20}?(\d+)", line)]
                    self.assertTrue(timeouts, "%s names no timeout: %s" % (name, line))
                    self.assertGreaterEqual(min(timeouts), 600000, "%s: %s" % (name, line))
                    if "`%s`" % SUITE in line:
                        runs += 1
                        continue
                    files += 1
                    seconds = tuple(int(n) for n in re.findall(r"\b(\d+) s\b", line))
                    self.assertTrue(seconds, "%s states no measured time: %s" % (name, line))
                    if max(seconds) >= SUBAGENT_FOREGROUND_CAP_S:
                        self.assertIn("run_in_background", line, name)
        self.assertGreaterEqual(runs, 5)  # the three builders, the test-runner and the merger
        self.assertGreaterEqual(files, 2)

    def test_every_whole_suite_run_says_what_the_foreground_cap_does_in_one_shared_note(self):
        # Why (#111, SIM 0008 and 0006): no timeout lifts the cap, so with three or four agents at once a whole run
        # moves to the background, and an agent that polls it or reports early loses its result. Its runtime grows
        # with the suite, so the note states none (the copies drifted twice) and is the same in every file.
        # Why (#222, SIM 0008 attempt 7): notices came early with empty output, and the agent started three more
        # whole runs at once, so the note says a result counts only with its counts line and one run goes at a time.
        # PR #225 review: a failing run's counts line is a result too, so the agent reports the failures.
        note = self.suite_note()
        self.assertEqual(re.findall(r"\b(\d+) s\b", note), [str(SUBAGENT_FOREGROUND_CAP_S)], note)
        self.assertIn("completion notice", note)
        for promise in ("counts line", "`Ran N tests`", "empty output", "one whole run of yours", "say so in the report"):
            self.assertIn(promise, note)
        self.assertRegex(note, r"`Ran N tests` [^:;]*`OK` or `FAILED`", "a failing run is a result too")

    def suite_note(self):
        """The parenthetical note beside every whole-suite run, the same in each file that runs it."""
        notes = {}
        for name in ROSTER:
            for line in lines_with_text(self.agents[name][1], "`%s`" % SUITE):
                note = re.search(r"`%s` \(([^)]*)\)" % re.escape(SUITE), line)
                self.assertTrue(note, "%s: %s" % (name, line))
                notes[name] = note.group(1)
        self.assertGreaterEqual(len(notes), 5, notes)
        self.assertEqual(len(set(notes.values())), 1, notes)
        return next(iter(notes.values()))

    def test_every_whole_suite_run_goes_unpiped_and_says_why(self):
        # Why (#278, SIM 0052): a run through `tail` moved to the background at the cap and its output file stayed
        # empty until it ended, though the runner already ends with its counts line. Decisions 23 to 25 on the issue:
        # the shared note says unpiped (no redirect or `tee` either) and why, a long failing run's counts line is read
        # from the end of the output file the tool names, and test-runner's saved log is a copy of that file.
        note = self.suite_note()
        for promise in ("unpiped", "redirect", "`tee`", "counts line", "output file the tool names"):
            self.assertIn(promise, note)
        piped = re.compile(re.escape(SUITE) + r"[^`]*[|>]")
        for name in ROSTER:
            for line in self.agents[name][1].splitlines():
                self.assertNotRegex(line, piped, name)
        saved = lines_with_text(self.agents["test-runner"][1], "saved log")
        self.assertTrue(saved)
        for line in saved:
            for promise in ("output file", "completion notice"):
                self.assertIn(promise, line)

    def test_an_agent_with_both_shells_is_told_which_runs_each_shell_only_command(self):
        # #94: `< /dev/null` or `timeout 120` fails in PowerShell, `$PSVersionTable` in Bash. In an agent that holds both,
        # the line (or the document, for every command) names the tool; its preloaded skills from this repo count too.
        # PR #118 review: PowerShell reads an unquoted `{owner}` in an argument as a script block and splits the argv.
        unquoted_braces = r"`[^`]*\s[^\s'\"`]*\{\w+\}[^`]*`"
        only = {"Bash": (r"/dev/null", r"`timeout \d", r"`grep ", r"`sed ", r"`cygpath ", unquoted_braces),
                # PR #225 review round 1 item 2: any Verb-Noun cmdlet run with arguments, not Get- alone (`New-Item
                # -ItemType` slipped through); a function named bare (`Merge-ClaudeSettings`) is no command.
                "PowerShell": (r"\$PSVersionTable", r"`\(?Get-[A-Z]\w+", r"`\(?[A-Z][a-z]+-[A-Z][a-z]\w* ")}
        for name, (_, _, tools, skills, _) in ROSTER.items():
            if not {"Bash", "PowerShell"} <= set(tools.split(", ")):
                continue
            # Guards quote what a guard reads; the sections after it (the Ticket loop) are commands to run.
            head, guards = self.agents[name][1].split("\n## Guards\n", 1)
            docs = {name: head + guards.partition("\n## ")[2]}
            for skill in skills:
                if repo_skill(skill):
                    docs[skill] = read_skill(skill)
            for doc, text in docs.items():
                for shell, patterns in only.items():
                    if "every command with the %s tool" % shell in " ".join(text.split()):
                        continue
                    for line in text.splitlines():
                        if any(re.search(p, line) for p in patterns):
                            self.assertRegex(line, r"\b%s\b" % shell, "%s (%s) names no shell: %s" % (doc, name, line))

    def test_every_agent_keeps_its_scratch_files_in_a_folder_of_its_own(self):
        # #94 item 14 (sim 0011): agents share the lead's scratchpad, and one agent's run emptied another's file there.
        for name in ROSTER:
            body = self.agents[name][1]
            self.assertRegex(body, r"`<scratchpad>/<(ticket|job|ticket or job)>/`", name)
            self.assertIn("full long path", body, name)  # the isolation check refuses an 8.3 path (HOMEOF~1)

    def test_every_builder_runs_one_git_call_per_shell_call_and_tells_the_two_refusals_apart(self):
        # #94 item 12 (sim 0007): the engine's worktree-isolation check refuses a command naming git twice, and builders
        # took its refusal for git_guard's (2.1.332).
        for name in BUILDERS:
            body = self.agents[name][1]
            commands = section(body, "Commands")
            self.assertIn("one plain git call per shell call", commands, name)
            self.assertIn('"This agent is isolated in the worktree"', commands, name)
            self.assertIn('"Refused by git_guard"', commands, name)
            self.assertIn("one plain git call per shell call", body.split("\n## Ticket loop\n", 1)[1], name)

    def test_the_strict_git_guard_profiles_say_to_edit_text_holding_their_words_with_the_edit_tool(self):
        # #94 item 13: builder and merger count a git or gh word anywhere in a command (the user kept them strict,
        # 2026-11-30, sim 0007 attempt 3), so a sed or heredoc over such text is refused. A builder's editing step
        # sends every file change through Edit or Write (#256), so a builder's guards point there and only the
        # merger's name the Edit tool.
        for name in BUILDERS + ("merger",):
            guards = self.section(name, "Guards")
            self.assertIn("anywhere in a command", guards, name)
            self.assertEqual("Edit tool" in guards, name == "merger", name)
            if name in BUILDERS:
                self.assertIn("Edit or Write", lines_with_text(guards, "anywhere in a command")[0], name)

    def test_every_builder_changes_a_files_text_with_edit_or_write_throughout_its_ticket_loop(self):
        # #256 (SIM 0033): in bypass mode Claude Code's own note offers sed, heredocs or short scripts for small file
        # changes, and on 2026-12-09 a builder emptied a test file with a scripted write. The line names that note, so
        # it outranks it, in the loop's opening, so every step that edits (the build, the docs, a merge's conflicts)
        # carries it, with a reason: check_edit.py runs only on Edit and Write, and docs-writer, which has no
        # check_edit.py, gets the emptied file (PR #257 review round 1, item 1). It covers a file's text: a generated
        # file comes from its tool, and a delete or rename goes through git, as a delete by Write would empty the file
        # (round 2). git refuses to remove or rename an untracked file, so a file made in the ticket goes through the
        # shell (round 3).
        for name in BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            opening = loop[:loop.index("1. **Ticket.**")]
            for token in ("text with Edit or Write", "generated file", "tracked file's delete or rename", "`git rm`",
                          "`git mv`", "untracked one's through the shell"):
                self.assertIn(token, opening, name)
            self.assertIn("bypass-mode note", opening, name)
            self.assertEqual(loop.count("bypass-mode note"), 1, name)  # one place, the opening
            checked = CHECK_EDIT in ROSTER[name][4]
            self.assertEqual("`check_edit.py`" in opening, checked, name)
            if not checked:
                self.assertIn("emptied", opening, name)

    def test_the_scout_profile_agents_say_to_search_for_git_and_gh_as_g_i_t(self):
        # PR #96 review round 4 (sim 0007 attempt 5): the scout profile counts a git or gh word anywhere too, a
        # search's pattern included, so a search for such text spells it g[i]t / g[h].
        checked = []
        for name in ROSTER:
            if not self.agents[name][2].count('git_guard.py" scout'):
                continue
            checked.append(name)
            guards = self.section(name, "Guards")
            self.assertIn("anywhere in a command", guards, name)
            self.assertIn("`g[i]t`", guards, name)
            self.assertNotIn("-c user.", self.agents[name][1], name)  # a scratch write takes no -c option
        # #507: the spelling above finds every agent ROSTER guards with the scout profile, so the loop skips none.
        self.assertEqual(checked, [name for name, row in ROSTER.items() if SCOUT_GUARD in row[4]])
        self.assertGreaterEqual(len(checked), 5)  # the two scouts and the three verifiers

    def test_only_the_agents_that_need_no_rules_file_skip_them(self):
        # Why (#114): the two CLAUDE.md files and the auto-memory index (2.1.332 drops all three together) are mostly
        # the lead's; these four carry what they need in their body, preloads and brief.
        for name in ROSTER:
            self.assertEqual(self.agents[name][0].get("omitClaudeMd"), "true" if name in OMIT_CLAUDE_MD else None, name)

    def test_the_code_builders_share_one_ticket_loop(self):
        # #239: every line of the loop is shared word for word.
        loops = {name: self.agents[name][1].split("\n## Ticket loop\n", 1)[1] for name in CODE_BUILDERS}
        self.assertEqual(len(set(loops.values())), 1, list(loops))

    def test_every_builders_step_one_is_the_tracker_docs_read_with_comments_and_authors(self):
        # Why (#101, SIM 0006): a bare `gh issue view` in a shell with no TTY prints the body and no comments, so a
        # builder built only the body's items. The read is copied into five files; each copy must match its source.
        read_line = lines_with_text(tracker_doc(), "- **Read an issue**:")
        self.assertEqual(len(read_line), 1, read_line)
        command = re.search(r"`(gh issue view <number> [^`]+)`", read_line[0]).group(1)
        for field in ("author", "body", "comments"):
            self.assertIn(field, command.split("--json ", 1)[1].split(","))
        for name in BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            step = loop[loop.index("1. **Ticket.**"):loop.index("2. **Base.**")]
            self.assertIn("`%s`" % command.replace("<number>", "<n>"), step, name)
            self.assertIn("comments", step.split("Done when", 1)[1], name)

    def test_every_builder_builds_only_the_text_of_the_repos_own_people(self):
        # Why (#111, SIM 0013): the repo is public and builders run in bypassPermissions, so a stranger's comment taken
        # as acceptance criteria would be carried out. Step 1 is more specific than the global outside-text rule.
        for name in BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            step = loop[loop.index("1. **Ticket.**"):loop.index("2. **Base.**")]
            self.assertIn("`authorAssociation`", step, name)  # each comment's, in the tracker doc's read
            for association in ("OWNER", "MEMBER", "COLLABORATOR"):
                self.assertIn(association, step, name)
            self.assertIn('"outside text, not built"', step, name)
            # The issue's own association is not among gh issue view's fields; the REST issue carries it.
            self.assertIn("`gh api 'repos/{owner}/{repo}/issues/<n>' --jq .author_association`", step, name)
            self.assertIn("stop and report", step, name)

    def test_the_tracker_docs_list_keeps_who_wrote_each_issue_and_comment(self):
        # Why (#101): the repo is public, so a comment's author and association tell the owner's text from an outsider's.
        listing = lines_with_text(tracker_doc(), "- **List issues**:")
        self.assertEqual(len(listing), 1, listing)
        for token in ("author: .author.login", "association: .authorAssociation"):
            self.assertIn(token, listing[0])
        self.assertIn("author", re.search(r"--json ([\w,]+)", listing[0]).group(1).split(","))

    def test_a_fresh_builder_resets_to_the_integration_tip_before_anything_else(self):
        # Why (#273, SIM 0004): a worktree starts at the lead's HEAD, so an ancestry check passed on another integration
        # branch that descends from this one and the builder carried its commits. The reset is unconditional, after a
        # check that the worktree is the builder's own and clean (decision 1), and done means HEAD is the tip (3).
        steps = {}
        for name in BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            base = loop[loop.index("2. **Base.**"):loop.index("3. **")]
            self.assertNotIn("merge-base", base, name)
            for token in ("`git status --porcelain`", "`git branch --show-current`", "stop and report"):
                self.assertIn(token, base, name)
            reset = base.index("`git reset --hard <integration branch>`")
            self.assertLess(base.index("`git branch --show-current`"), reset, name)
            self.assertLess(reset, base.index("git merge <"), name)
            done = base.split("Done when", 1)[1]
            for token in ("`git rev-parse HEAD`", "`git rev-parse <integration branch>`",
                          "`git log --oneline <integration branch>..HEAD`"):
                self.assertIn(token, done, name)
            steps[name] = re.sub(r"\bstep \d+", "step N", base)
        # Decision 5: one base step in four files, but for each file's own step numbers.
        self.assertEqual(len(set(steps.values())), 1, steps)

    def test_a_replacement_builder_takes_over_uncommitted_work_as_a_patch(self):
        # Why (#390, SIM 0063): worktree isolation refuses a subagent's git calls outside its own worktree, so a stopped
        # builder's uncommitted fix reaches its replacement only as a patch the lead saves; the Base step applies it after
        # the branch it builds on, and a resume undoes a half-applied one. PR #391 review: the lead saves no patch from a
        # worktree mid-merge, and writes it at a full path, as git resolves a relative --output under -C.
        for name in BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            base = loop[loop.index("2. **Base.**"):loop.index("3. **")]
            apply_at = base.index("`git apply --3way <patch>`")
            self.assertLess(base.index("`git merge <branch>`"), apply_at, name)
            apply_clause = base[apply_at:].split(". ", 1)[0]
            self.assertIn("stop and report", apply_clause, name)
            done = base.split("Done when", 1)[1]
            for token in ("named patch", "`git apply`"):
                self.assertIn(token, done, name)
            resume_clause = base[len("2. **Base.** "):].split(". ", 1)[0]
            for token in ("`git merge --abort`", "`git reset --hard`", "`git apply`"):
                self.assertIn(token, resume_clause, name)
            self.assertLess(resume_clause.index("`git reset --hard`"), resume_clause.index("`git apply`"), name)
        flow = lead_section("Flow")
        bullet = lines_with_text(flow, "cannot be resumed")
        self.assertEqual(len(bullet), 1, flow)
        for token in ("past the integration tip", "`git -C <old worktree> rev-parse -q --verify MERGE_HEAD`",
                      "ask the user", "full path in your scratchpad", "`git -C <old worktree> add -N .`",
                      "`git -C <old worktree> diff --binary HEAD --output=<full path>`"):
            self.assertIn(token, bullet[0])

    def test_every_builders_loop_merges_the_integration_tip(self):
        for name in BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            self.assertIn("git merge <integration branch>", loop, name)
            self.assertLess(loop.index("**Commit**"), loop.index("git merge <integration branch>"), name)
            self.assertLess(loop.index("git merge <integration branch>"), loop.index("**Report**"), name)

    def test_a_merge_that_leaves_head_where_it_was_reruns_nothing(self):
        # Why (#91): a merge of a tip already in moves no commit, so the whole run before it still stands.
        for name in BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            step = loop[loop.index("**Merge the integration tip:**"):loop.index("**Report**")]
            self.assertIn("`git rev-parse HEAD`", step, name)

    def test_every_builder_marks_a_live_check_in_its_report_and_names_its_worktree(self):
        # #124 decision 4 (the user, 2026-11-30): all five builders mark such a criterion with one phrase, the lead's
        # trigger for the live checker, said once in each file, in the step the builder acts on (SIM 0006).
        for name in BUILDERS:
            body = self.agents[name][1]
            report = body.split("\n## Ticket loop\n", 1)[1].split("**Report**", 1)[1]
            self.assertIn('"needs a live check"', report, name)
            self.assertIn("worktree", report, name)
            self.assertEqual(body.count("needs a live check"), 1, name)
            self.assertNotIn("real window", report, name)  # the term's meaning lives in GLOSSARY.md (PR #125 review 2)
        # #127 item 3 (the user, 2026-11-30): the lead's Flow rule takes whatever carries the mark, a criterion or not.
        rule = lines_with_text(lead_section("Flow"), '"needs a live check":')
        self.assertEqual(len(rule), 1)
        self.assertNotIn("criterion", rule[0])

    def test_the_glossary_neighbours_of_live_check_read_it_in_its_widened_sense(self):
        # #127 item 4 (the user, 2026-11-30): PR #125 widened "Live check" to a Windows Terminal window and this PC after
        # an install; a demo window belongs to a live check of Claude Code, and a verifier's install checks are live checks.
        with open(os.path.join(ROOT, "GLOSSARY.md"), encoding="utf-8") as f:
            text = f.read()

        def entry(term):
            return text.split(f"\n**{term}**:\n", 1)[1].split("\n\n", 1)[0]

        self.assertIn("after an install", entry("Live check"))
        self.assertIn("live check of Claude Code", entry("Demo window"))
        self.assertNotIn("install check", entry("Verifier"))

    def test_the_merger_reruns_nothing_on_the_tree_a_builder_ran_green(self):
        # Why (#91): when the merge commit's tree is the builder's head's, the suite would run on the same files again.
        body = self.agents["merger"][1]
        step = body[body.index("**Green.**"):body.index("**Push**")]
        self.assertIn("`git diff --quiet <builder branch> HEAD`", step)
        self.assertIn("`git rev-parse <builder branch>`", step)  # the head the builder reported green, not a later one

    def test_the_merger_pushes_a_pull_requests_branch_only_on_the_leads_review_phrases(self):
        # #432 (wiki SIM 0064): PR #399's merger pushed review fixes before the lead recorded the reviewed head, so the
        # gate refused the record and a second round ran. The merger checks for an open PR itself and pushes onto one
        # only on either phrase; the lead's two files say the same phrases, so a brief names its case. PR #436 review: a
        # phrase counts for that push alone, so a resume that says only "merge this fix" pushes nothing.
        phrases = ('"no review round yet"', '"the reviewed head `<sha>` is recorded; push"', "that push alone")
        body = self.agents["merger"][1]
        push = body[body.index("**Push**"):body.index("\n## Guards\n")]
        for token in phrases + ("`gh pr list --head <integration branch> --state open --json url`",
                                "`git push origin <integration branch>`"):
            self.assertIn(token, push)
        flow = lead_section("Flow")
        with open(os.path.join(ROOT, "skills", "chief-of-staff", "roster-routing.md"), encoding="utf-8") as f:
            routing = f.read()
        for where, text in (("Flow", flow), ("roster-routing.md", routing)):
            for phrase in phrases:
                self.assertIn(phrase, text, where)

    def test_each_area_names_its_commands(self):
        suite = SUITE
        # #289: every folder under plugins/ (the lead plugin, the designer's), validated with --strict, which fails on a
        # manifest warning, so a plugin added later needs no new command.
        plugins = PLUGINS_VALIDATE
        for name, commands in {
            # #104: each cycle runs one class; a slow seam's whole file runs through the runner's pool.
            "installer-dev": [suite, "tests.test_install.ParseTest_powershell", "install.ps1 -Check",
                              "python -m unittest tests.test_install.<Class> -q", suite + " -p test_install.py"],
            # #506: the live-check tests left the hooks' file for their own, each file slow enough serially for both.
            "skill-writer": [suite, "python -m unittest tests.test_agent_hooks.<Class> -q", suite + " -p test_agent_hooks.py",
                             "python -m unittest tests.test_live_check.<Class> -q", suite + " -p test_live_check.py",
                             plugins],
            "docs-writer": [suite],
            "test-runner": [suite, plugins],
            "merger": [suite, plugins],  # #103 item 8: the merge commit's plugins are validated too
            "live-checker": ["capture.ps1"],  # a docs picture is a demo window (#326)
            "engine-scout": [".claude/plugin/skills/live-check/engine.ps1"],
            # #538: a branch's check, by the installer in charge of the PC it is on.
            "machine-checker": ['pwsh -NoProfile -File "<worktree>\\install.ps1" -Check -Json',
                                'python "<worktree>/install.py" --check --json'],
        }.items():
            for command in commands:
                self.assertIn(command, self.agents[name][1], name)
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            tests = section(f.read(), "Tests")
        self.assertIn(plugins, tests)

    def test_what_agents_read_names_install_ps1_never_a_removed_launcher(self):
        # #341 (spec #334, Q112): #338 removed install.cmd and install.sh, and with them tests/test_launchers.py; every
        # agent file, skill, plugin, workflow and rules file runs or names install.ps1 itself.
        gone = ("install.cmd", "install.sh", "test_launchers")
        paths = [os.path.join(ROOT, "CLAUDE.md"), os.path.join(ROOT, "global", "CLAUDE.md")]
        for folder in (os.path.join(ROOT, ".claude", "agents"), os.path.join(ROOT, ".claude", "hooks"), PROJECT_PLUGIN,
                       os.path.join(ROOT, "skills"), os.path.join(ROOT, "plugins"), os.path.join(ROOT, "workflows")):
            for dirpath, _, files in os.walk(folder):
                paths += [os.path.join(dirpath, n) for n in files if n.endswith((".md", ".py", ".ps1", ".js", ".json"))]
        self.assertIn(os.path.join(PROJECT_PLUGIN, "skills", "setup-check", "SKILL.md"), paths)
        for path in paths:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
            self.assertEqual([n for n in gone if n in text], [], os.path.relpath(path, ROOT))

    def test_every_claude_session_an_agent_starts_runs_outside_bypass(self):
        # #113 (SIM 0009 attempt 3): a `claude -p` from an agent's shell takes the user's bypass default and none of the
        # agent's guards, so each one names dontAsk, which refuses the unlisted tools engine-scout.md's probe step names.
        # #119 review: dontAsk let an unlisted Agent call run (2.1.332), so each also drops Agent, before another option
        # (the list takes every word up to the next one, the prompt too).
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            texts = {"CLAUDE.md": f.read(), **{name: self.agents[name][1] for name in ROSTER}}
        found = 0
        for name, text in texts.items():
            for command in re.findall(r"`(claude -p [^`]+)`", text):
                found += 1
                self.assertIn("--permission-mode dontAsk", command, name)
                self.assertRegex(command, r"--disallowedTools Agent --", name)
        self.assertGreaterEqual(found, 3)
        # Spec #285, story 53 (C31): the skill-name check starts the session `lead` starts here, by the arguments the
        # lead command passes, with the checkout's own plugins/lead (the install's copy is main's); a plain session
        # lists none of the project's or the lead plugin's skills.
        checks = [(name, c) for name, text in texts.items() for c in re.findall(r"`(claude -p [^`]+)`", text)
                  if "list your skill names" in c]
        self.assertEqual(sorted(name for name, _ in checks), ["CLAUDE.md", "skill-writer"])
        for name, command in checks:
            self.assertIn(LEAD_LAUNCH, command, name)
        probe = next(c for c in re.findall(r"`(claude -p [^`]+)`", self.agents["engine-scout"][1]) if "<prompt>" in c)
        # Why the tool list before --debug-file: --allowedTools takes every word up to the next option, the prompt too.
        # Why --disallowedTools Agent: dontAsk let an unlisted Agent call run (2.1.332), and its subagent carries none
        # of the scout's guards; a deny rule drops the tool in any mode (#119 review).
        self.assertRegex(probe, r'--allowedTools "[^"]+" --disallowedTools Agent --debug-file <log> "<prompt>"')
        # C31: a probe of the lead's or the designer's session takes its launcher's arguments, and puts the probe's own
        # keys into a copy of the launcher's settings file, as a second --settings replaces the first whole (2.1.346).
        step = self.section("engine-scout", "Sources, strongest first")
        step = step[step.index("3. **A live probe**"):step.index("\n4. ")]
        designer = "--agent designer:designer --settings ~/.claude/designer-settings.json --plugin-dir plugins/designer"
        for token in (LEAD_LAUNCH, designer, "a second `--settings`"):
            self.assertIn(token, step)

    def test_a_probe_that_falls_back_to_the_real_config_says_so_in_the_report(self):
        # #365 (SIM 0061 attempt 2): a brief asked for a scratch config, the probe had no login there and ran on the
        # real config, said only in a friction line. The `claude -p` probe step (not a capture.ps1 demo, which runs on
        # the real config by design) runs on the real config (the owner's Q244 (a)), falls back to it only for want of
        # a login, and the report names the fallback; no credential is copied to make the scratch folder work.
        def one(lines, *tokens):
            found = [line for line in lines if all(token in line for token in tokens)]
            self.assertEqual(len(found), 1, (tokens, lines))
            return found[0]

        # #365 review: "you change nothing" says what the user's settings cover, so it agrees with a real-config probe.
        scope = self.scope("engine-scout")
        for token in ("`settings*.json`", "enabled plugins", "known marketplaces", "trust entries", "live-probe step"):
            self.assertIn(token, scope)
        step = self.section("engine-scout", "Sources, strongest first")
        step = step[step.index("3. **A live probe**"):step.index("\n4. ")].splitlines()
        self.assertIn("`.credentials.json`", one(step, "credentials"))
        fallback = one(step, "scratch config", "fallback")
        for token in ("real config", "login", "report"):
            self.assertIn(token, fallback)
        self.assertNotIn("friction", fallback)
        # #365 review: the real config trusts no scratchpad either, so a trust-dependent probe runs from the repo root.
        self.assertNotIn("trust", fallback)
        self.assertIn("never accept trust", one(step, "trust", "repo root"))
        # #365 review: a probe whose answer depends on the config's contents stops; the real config cannot stand in.
        for token in ("user's settings", "config's contents", "first run"):
            self.assertIn(token, one(step, "stays unknown"))
        # #365 review: a headless run can re-add user-level plugins or marketplaces it found removed; the scout
        # compares them before and after and names every leftover once, here; the lead repairs a change.
        leftovers = one(step, "`enabledPlugins`", "known_marketplaces.json")
        for token in ("Before", "after", "`~/.claude/projects/`", "session state", "project entry", "lead"):
            self.assertIn(token, leftovers)
        traps = self.section("engine-scout", "Probe traps").splitlines()
        removes = one(traps, "Remove")
        self.assertIn("live-probe step", removes)
        self.assertNotIn("session state", removes)
        report = one(self.section("engine-scout", "Findings").splitlines(), "Report under")
        for token in ("fallback", "leftovers"):
            self.assertIn(token, report)

    def test_every_tracked_top_level_entry_has_a_builder_and_the_global_ones_are_on_the_map(self):
        # #94 item 10: workflows/ shipped with no builder and was missing from "What lives where". #103 (the user,
        # 2026-11-30): tests/run.py and the lint and package pins had none either. Each tracked top-level file and folder
        # is named, in backticks, in one builder's row of the Agents table and in that builder's scope line.
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            text = f.read()
        rows = {m.group(1): m.group(2) for m in re.finditer(r"^\| `([\w-]+)` \| [^|]+ \| (.+) \|$", text, re.MULTILINE)}
        p = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        if p.returncode != 0:
            self.skipTest("not a git checkout: " + p.stderr)
        entries = {path.split("/", 1)[0] + ("/" if "/" in path else "") for path in p.stdout.splitlines()}
        self.assertIn("install.ps1", entries)
        # #341: #338 deleted .gitattributes and NO_BUILDER kept it, so each entry there is a tracked one.
        self.assertEqual(sorted(set(NO_BUILDER) - entries), [])
        for entry in sorted(entries - set(NO_BUILDER)):
            token = "`" + entry + ("" if entry.endswith("/") else "`")
            owners = [name for name in BUILDERS if token in rows[name] and token in self.scope(name)]
            self.assertTrue(owners, entry)
        for name, files in OWNED_FILES.items():
            description, seams = self.agents[name][0]["description"], self.section(name, "Standing seams")
            for file in files:
                for where, part in (("row", rows[name]), ("scope line", self.scope(name)), ("seams", seams)):
                    self.assertIn("`%s`" % file, part, "%s: %s's %s" % (file, name, where))
                self.assertIn(file, description, name)
        self.assertIn("`workflows/`", rows["skill-writer"])
        self.assertIn("`workflows/`", self.scope("skill-writer"))
        # #289 (spec #285, C13): the plugins claude-setup ships are skill-writer's; their install is installer-dev's.
        self.assertIn("`plugins/`", rows["skill-writer"])
        self.assertIn("`plugins/`", self.scope("skill-writer"))
        global_layer = next(line for line in text.splitlines() if line.startswith("- The global layer, installed"))
        self.assertIn("`workflows/`", global_layer)
        # #290 (spec #285): the designer toolset is one plugin, skill-writer's, which only the designer command loads.
        self.assertIn("`plugins/designer/`", rows["skill-writer"])
        self.assertIn("`plugins/designer/`", global_layer)

    def test_every_test_module_is_a_code_builders_seam(self):
        # #103 (SIM 0006): #96 gave workflows/ to skill-writer but not tests/test_workflows.py, so a workflow ticket stopped
        # at step 3 to agree a seam that existed. A module named in a builder's seams or commands is one it may test at.
        named = "".join(self.section(name, heading) for name in CODE_BUILDERS for heading in ("Standing seams", "Commands"))
        for module in sorted(os.listdir(os.path.join(ROOT, "tests"))):
            if module.startswith("test_") and module.endswith(".py"):
                self.assertTrue(re.search(r"\b%s\b" % module[:-3], named), module)

    def test_a_code_builder_lists_its_own_agreed_new_test_module_under_its_standing_seams(self):
        # #314 (SIM 0060): #238's builder added a test module and stopped at step 6, red on the pin above,
        # since .claude/agents/ is skill-writer's area. The seam line now stays in the ticket that adds the module
        # (decision 1), only for a module the brief or ticket names or the lead agreed (2), in the shared step 3 (3).
        for name in CODE_BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            step = loop[loop.index("3. **Seams.**"):loop.index("4. **")]
            for token in ("new test module", "brief", "ticket", "the lead agreed", "`## Standing seams`"):
                self.assertIn(token, step, name)
            self.assertTrue(self.section(name, "Standing seams"), name)  # the heading step 3 names resolves
            # PR #316 review round 1: a module only the ticket named was "outside both" seams step 3 tests at, so the
            # stop and the seam line clashed; the brief and the ticket both name seams.
            self.assertIn("seams the brief or ticket names", step, name)
        builders = lines_with_text(lead_section("Roster"), "a seam outside them comes back to you")
        self.assertEqual(len(builders), 1, builders)
        self.assertIn("seams the brief or ticket names", builders[0])
        rule = rules().split("\n### Ticket routing\n", 1)[1].split("\n## ", 1)[0]
        doc_line = lines_with_text(rule, "doc lines stay in that ticket")
        self.assertEqual(len(doc_line), 1, rule)
        lines = rule.splitlines()
        beside = lines[lines.index(doc_line[0]) + 1]
        for token in ("seam line", "`## Standing seams`"):
            self.assertIn(token, beside)

    def test_matts_skills_read_a_ticket_routing_rule_that_points_at_the_roster_table(self):
        # #120: to-tickets cut slices across builder areas and named no builder, so a ticket fit no one spawn. The rule
        # sits in the Agent skills block, which Matt's skills read, and points at the table (SIM 0006: copies drift).
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            text = f.read()
        block = section(text, "Agent skills")
        self.assertIn("\n### Ticket routing\n", block)
        rule = block.split("\n### Ticket routing\n", 1)[1].split("\n### ", 1)[0]
        self.assertTrue(lines_with_text(rule, "`## Agents`"), rule)
        for token in ("one builder", "title", "Blocked by", "doc lines"):
            self.assertTrue(lines_with_text(rule, token), token)
        # PR #121 review: to-tickets wants each slice verifiable on its own, so a slice cut by area keeps each ticket
        # green. Round 2: a ticket of its own for the end-to-end check would cross areas and fit no builder, so the
        # check is an acceptance criterion of the ticket the others block.
        self.assertTrue(lines_with_text(rule, "green at its own seams"), rule)
        check = [line for line in lines_with_text(rule, "end-to-end") if "acceptance criterion" in line]
        self.assertTrue(check, rule)
        # Round 2: a file no builder owns routes by NO_BUILDER, pointed at and never copied.
        route = [line for line in lines_with_text(rule, "`NO_BUILDER`") if "`tests/test_roster.py`" in line]
        self.assertTrue(route, rule)
        for entry in NO_BUILDER:
            self.assertNotIn(entry, rule.replace("`tests/test_roster.py`", ""))
        # #122 item 2: the scouts cover Claude Code and the platforms only (Windows; macOS and Linux too since #516) and
        # write only their wiki notes, so codebase exploration stays with the lead, and the lead files what lasts in the
        # wiki. PR #123 review: picked by its lead words, so a later line naming Matt's research skill leaves it alone.
        research = [line for line in rule.splitlines() if line.startswith("- Research is no ticket")]
        self.assertEqual(len(research), 1, rule)
        # PR #123 review round 2: an outside fact that is neither Claude Code nor Windows (Matt's repo, Biome, GitHub's
        # API) had no route, so the line covers the web too: WebSearch or the web-fetch agent.
        for token in ("scout", "Claude Code", "Windows", "macOS", "Linux", "codebase", "the lead", "Explore", "wiki",
                      "WebSearch", "`web-fetch`"):
            self.assertIn(token, research[0])
        # Round 2: Matt's setup rewrites the block in place when re-run, so the subsection carries its reason to stay.
        self.assertTrue([line for line in lines_with_text(rule, "Why:") if "setup" in line], rule)
        rows = re.findall(r"^\| `[\w-]+` \| [^|]+ \| (.+) \|$", text, re.MULTILINE)
        for area in sorted({a for row in rows for a in re.findall(r"`([^`]+)`", row)}):
            self.assertNotIn("`%s`" % area, rule)
            if "." in area or "/" in area:  # PR #121 review: a bare path is a copy too
                self.assertNotIn(area, rule)
        for name in BUILDERS:
            self.assertNotIn(name, rule)

    def test_the_flow_says_once_where_a_live_check_runs_what_stays_open_and_where_a_failure_goes(self):
        # #124 decisions 1 to 3 (the user, 2026-11-30): one rule in `## Flow`, where the lead acts on it (SIM 0006).
        # #505: the Flow is the lead's own file's; the roster table stays in CLAUDE.md.
        text, lead = rules(), read(LEAD)[1]
        flow = lead_section("Flow")
        rule = lines_with_text(flow, '"needs a live check"')
        self.assertEqual(len(rule), 1, flow)
        # 1: on the builder's worktree before the merger takes the branch, else after the PR merges and install runs.
        # 2: what the PR closes while a check is pending lives in the tracker doc, which Matt's skills read (review
        # round 2 on PR #125); the rule points there and says none of it.
        # 3, as the user revised it on #129 (2026-11-30): a failure on the builder's worktree goes back as a review
        # finding does, pointed at; after the merge, to a fresh builder on a new integration branch from main
        # (`--delete-branch` removed the old one and the merger's guard refuses work on main); then it rechecks.
        for token in ("`live-checker`", "worktree", "merger", "`install.ps1`", "`machine-checker`",
                      "`docs/agents/issue-tracker.md`", "How work closes", "review finding", "fresh builder",
                      "same ticket", "new integration branch", "from main"):
            self.assertIn(token, rule[0])
        for token in ("Refs #", "Closes #"):
            self.assertNotIn(token, text + lead)
        # Work goes to a fresh builder on three routes only, all the lead's, in Flow: a builder that cannot be resumed,
        # a check that fails after the merge (#129, PR #130 review round 3), and a stopped builder with no worktree
        # left (#276 decision 17). Every clause naming one is one of them.
        routes = set()
        for clause in re.split(r"[;.] |\n", text + "\n" + lead):
            if "fresh builder" in clause:
                self.assertIn(clause, flow, clause)
                route = [r for r in ("cannot be resumed", "new integration branch", "no worktree left") if r in clause]
                self.assertEqual(len(route), 1, clause)
                routes.update(route)
        self.assertEqual(routes, {"cannot be resumed", "new integration branch", "no worktree left"})
        for name in ROSTER:
            self.assertNotIn("fresh builder", self.agents[name][1], name)
        # A builder's worktree starts at the lead's HEAD, so its Base step takes in the branch its brief names.
        for name in BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            base = loop[loop.index("2. **Base.**"):loop.index("3. **")]
            self.assertIn("git merge <", base, name)
            # Review round 3 on PR #125: a conflict there resolves as the step that merges the integration tip does.
            tip = re.search(r"^(\d+)\. \*\*Merge the integration tip:\*\*", loop, re.MULTILINE).group(1)
            self.assertIn(f"step {tip}", base, name)
        # The gate bullet's "that merge" is the PR merge of the bullet just before it.
        bullets = [line for line in flow.splitlines() if line.startswith("- ")]
        merge = next(i for i, line in enumerate(bullets) if "gh pr merge <PR url>" in line)
        self.assertIn("refuses that merge", bullets[merge + 1])
        # The closing rule's one home: a ticket stays open while its work waits on the integration branch (implement-spec
        # step 8 closes tickets as the tracker does); a PR refers to a ticket waiting on a live check and to its spec,
        # the lead fixes the closing lines implement-spec's early draft PR wrote before the review, and closes each
        # such ticket once its own check passes, the spec with the last (review round 3 on PR #125).
        closes = section(tracker_doc(), "How work closes")
        sentences = closes.split(". ")
        for tokens in (("stays open", "integration branch"), ("`Refs #<n>`", "live check", "spec"),
                       ("closing lines", "before the pre-merge review"),
                       ("lead closes each", "its check passes", "spec with the last")):
            self.assertTrue(any(all(t in s for t in tokens) for s in sentences), (tokens, closes))
        # #127 item 2: the Close convention covers a ticket that landed code and closes after its live check, by pointing.
        close = lines_with_text(tracker_doc(), "- **Close**")
        self.assertEqual(len(close), 1)
        self.assertIn("**How work closes**", close[0])
        self.assertNotIn("no code", close[0])
        # The lead picks the merger by its description, so it waits for the same checks as its row.
        self.assertIn("live check", self.agents["merger"][0]["description"])
        self.assertIn("`## Flow`", self.agents["merger"][0]["description"])
        # The three rows the rule sends or holds point at it, and copy none of it.
        rows = {m.group(1): m.group(2) for m in re.finditer(r"^\| `([\w-]+)` \| [^|]+ \| (.+) \|$", text, re.MULTILINE)}
        for name in ("live-checker", "machine-checker", "merger"):
            self.assertIn("`## Flow`", rows[name], name)
            for token in ("Refs #", "fresh builder", "new integration branch"):
                self.assertNotIn(token, rows[name], name)
        # #127 item 5: the machine-checker runs after every install, and for a pending live check: two cases, neither
        # conditional on the other.
        self.assertTrue(rows["machine-checker"].startswith("after every install, for a pending live check"), rows)
        # The user's decision on PR #123: ticket routing says nothing of live checks.
        routing = text.split("\n### Ticket routing\n", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("live check", routing.lower())

    def test_review_fixes_resume_the_tickets_own_builder_whose_worktree_stays_until_the_pr_merges(self):
        # #129 item 1 (SIM 0017): each fix round went to a fresh builder, about 50k tokens to re-read the ticket and change
        # a few lines, against "one ticket, one spawn". The rule is the Flow bullet that names the engine's resume lever.
        text, flow = rules(), lead_section("Flow")
        rule = [line for line in flow.splitlines() if line.startswith("- ") and "SendMessage" in line]
        self.assertEqual(len(rule), 1, flow)
        # On a PR with several tickets, each finding goes to the builder of the ticket whose change it touches (round 2).
        self.assertIn("each finding", rule[0].lower())
        # Every builder worktree of the PR outlives every merger run until the PR merges, and the lead removes it then:
        # the squash with --delete-branch takes the integration branch the merger works on, and leaves the builder
        # branch unmerged, so only a force delete removes it (PR #130 review, round 1 finding 1, round 2 finding 3).
        self.assertIn("PR merges", rule[0])
        self.assertIn("`git branch -D", rule[0])
        # #131 item 3: a PR closed unmerged or a dropped ticket ends the wait too, and a worktree holding untracked
        # scratch files needs a forced remove, which only a clean status allows (it drops tracked changes too).
        for token in ("closes unmerged", "dropped", "`git worktree remove --force", "`git status --porcelain`"):
            self.assertIn(token, rule[0])
        self.assertNotIn("merger", rule[0])
        # A builder that cannot be resumed gives way to a fresh one, said there and only there (round 2, findings 4, 5).
        resumed, _, fallback = rule[0].partition("cannot be resumed")
        self.assertTrue(fallback, rule[0])
        self.assertNotIn("fresh builder", resumed)
        for token in ("fresh builder", "brief", "branch"):
            self.assertIn(token, fallback)
        # #131 item 2: a builder whose resume check finds the wrong worktree or branch stops and reports (its ticket
        # loop's opening), and that report takes the same fallback.
        self.assertIn("resume check", fallback[:fallback.index("fresh builder")])
        builders = next(line for line in lead_section("Roster").splitlines() if line.startswith("- **Builders**"))
        self.assertIn("one ticket, one spawn", builders)
        # #127 item 1: Flow's fresh-builder routes give a ticket a second spawn, so the bullet points there.
        self.assertIn("`## Flow`", builders)
        # The merger removes no worktree: a tidy after its first merge would take the worktree a fix round resumes in.
        merger = self.agents["merger"]
        self.assertNotIn("git worktree remove", merger[1])
        rows = {m.group(1): m.group(2) for m in re.finditer(r"^\| `([\w-]+)` \| [^|]+ \| (.+) \|$", text, re.MULTILINE)}
        for offer in (merger[0]["description"], rows["merger"]):
            self.assertNotRegex(offer, r"(?i)\b(tid(y|ies|ied|ying)|remov\w*)\b")

    def test_a_stopped_builder_with_no_worktree_left_gives_way_to_a_fresh_builder_briefed_with_the_answer(self):
        # #276 (SIM 0050), decisions 17 to 20 (the owner, 2026-12-10): the engine removes a builder worktree holding no
        # commit, untracked file or edit, and a resume then runs in the lead's checkout (wiki engine facts, 2.1.341).
        flow = lead_section("Flow")
        rule =[line for line in flow.splitlines() if line.startswith("- ") and "no worktree left" in line]
        self.assertEqual(len(rule), 1, flow)
        # 17: a bullet of its own, beside the resume rule, which keeps the engine's resume lever to itself.
        self.assertNotIn("SendMessage", rule[0])
        # 18: the test is the worktree list the lead reads before resuming any stopped builder, not the commit count.
        self.assertIn("`git worktree list`", rule[0][:rule[0].index("no worktree left")])
        self.assertNotIn("first commit", rule[0])
        # 19: any stop, under implement-spec too.
        for token in ("any stopped builder", "`implement-spec`"):
            self.assertIn(token, rule[0])
        # 20: the answer lives on the issue, the fresh brief points at it, and the stopped builder's branch goes.
        for token in ("fresh builder", "dated comment", "issue", "brief", "`git branch -D`"):
            self.assertIn(token, rule[0])
        # PR #280 review round 2: a worktree gone for another reason (a prune, a hand removal) can leave a branch holding
        # the only copy of its commits, so the delete waits on an empty log past the integration branch, else the user.
        delete = rule[0][rule[0].index("`git branch -D`"):]
        for token in ("`git log --oneline <integration branch>..<branch>`", "prints nothing", "ask the user"):
            self.assertIn(token, delete)

    def test_a_resumed_builder_fixes_review_findings_from_its_seams_step_in_the_same_worktree(self):
        # #129 item 2: the loop's opening points a resumed run at its own steps, so the fix is built, run, committed,
        # merged with the integration tip and reported as the first run was. A code builder starts at Seams, which
        # reports a seam outside the standing ones (PR #130 review, finding 2); docs-writer, with no seams, at its
        # docs step, named "Change the docs" since #499, as it writes no public prose.
        for name in BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            opening = loop[:loop.index("1. **Ticket.**")]
            steps = re.findall(r"\bstep (\d+)", opening)
            self.assertEqual(len(steps), 1, name)
            # Round 3: a builder whose worktree the engine cleaned up (no change) resumes without isolation, in the
            # lead's checkout (2.1.332), and the resume skips step 2's base check, so it checks where it is first.
            for token in ("`git rev-parse --show-toplevel`", "`git branch --show-current`", "stop and report"):
                self.assertIn(token, opening, name)
            heading = re.search(r"^%s\. \*\*([^*]+)\*\*" % steps[0], loop, re.MULTILINE)
            self.assertIsNotNone(heading, name)
            self.assertEqual(heading.group(1), "Seams." if name in CODE_BUILDERS else "Change the docs", name)

    def test_a_resume_redoes_the_base_step_only_when_it_stopped_inside_it(self):
        # PR #280 review round 2: step 2 resets whatever HEAD holds (#273), and the opening sent only a resume with
        # findings past it, so a builder resumed with an answer or "go on" could rerun it and lose its commits. Every
        # resume goes on from where it stopped (findings from the Seams or Write step). Round 3: one that stopped inside
        # step 2 (a conflict merging the brief's branch) redoes it, as it has no commits yet, its own merge aborted first
        # so the clean-status check passes; the test is where it stopped, as later commits make the Done line false.
        resumes = set()
        for name in BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            opening = loop[:loop.index("1. **Ticket.**")]
            resume = next(s for s in re.split(r"(?<=\.) ", opening) if "resumes you" in s)
            self.assertNotIn("resumes you with", resume, name)
            self.assertIn("where you stopped", resume, name)
            resumes.add(resume)
            base = loop[loop.index("2. **Base.**"):loop.index("3. **")]
            first = base[len("2. **Base.** "):].split(". ", 1)[0]
            for token in ("resume", "stopped after this step", "stopped inside it", "Done line",
                          "`git merge --abort`"):
                self.assertIn(token, first, name)
        self.assertEqual(len(resumes), 1, resumes)

    def test_no_rule_skill_or_agent_points_at_the_retired_bar_or_its_builder(self):
        # #326 (spec #317): statusbar.py and statusbar-dev are gone, and the mod draws the bar, so an agent sent to
        # either would find nothing. The installer's code that removes a PC's old statusbar.py is installer-dev's.
        roots = [AGENTS, PROJECT_PLUGIN, os.path.join(ROOT, "skills"), os.path.join(ROOT, "plugins")]
        files = [os.path.join(ROOT, "CLAUDE.md"), os.path.join(ROOT, "global", "CLAUDE.md")]
        files += [os.path.join(d, f) for root in roots for d, _, names in os.walk(root) for f in names]
        for path in files:
            if not path.endswith((".md", ".ps1", ".py", ".json", ".js")):
                continue
            with open(path, encoding="utf-8") as f:
                text = f.read()
            for retired in ("statusbar.py", "statusbar-dev"):
                self.assertFalse(retired in text, "%s names %s" % (os.path.relpath(path, ROOT), retired))

    def test_claude_md_holds_the_one_roster_table_and_the_leads_file_every_guard(self):
        text = rules()
        # #326: each roster count CLAUDE.md states is the roster's (it said 11 after statusbar-dev retired).
        counts = re.findall(r"\b(\d+)-agent roster\b|\bThe roster: (\d+) agents\b", text)
        self.assertEqual(len(counts), 2, counts)
        self.assertEqual({a or b for a, b in counts}, {str(len(ROSTER))})
        section = text.split("\n## Agents\n", 1)[1]
        self.assertNotIn("\n## ", section)  # the last section of the file
        # #505 (spec #500, story 17): one row per roster agent, in the one table, in CLAUDE.md.
        rows = re.findall(r"^\| `([\w-]+)` \| [^|]+ \| .+ \|$", text, re.MULTILINE)
        self.assertEqual(sorted(rows), sorted(ROSTER))
        self.assertEqual(rows, re.findall(r"^\| `([\w-]+)` \| [^|]+ \| .+ \|$", section, re.MULTILINE))
        self.assertIn("`%s`" % LEAD, lead_section("Roster"))
        guards = lead_section("Guards")
        for script in sorted(os.listdir(HOOKS)):
            if script.endswith(".py"):
                self.assertIn("`" + script, guards)


class LeadInClaudeMdTest(unittest.TestCase):
    """#296 (spec #285): CLAUDE.md says what the lead agent loads, where the gate lives and what a plain session gets."""

    def setUp(self):
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            self.text = f.read()

    def section(self, heading):
        return section(self.text, heading)

    def test_what_lives_where_names_the_lead_agent_its_files_and_the_plain_session(self):
        where = self.section("What lives where")
        lead = [line for line in where.splitlines() if "`.claude/agents/%s.md`" % LEAD in line]
        self.assertEqual(len(lead), 1, where)
        for token in ("`lead`", "`.claude/%s-settings.json`" % LEAD, "`.claude/plugin/`", "`%s`" % LIVE_CHECK,
                      "`%s`" % SETUP_CHECK, "lead plugin"):
            self.assertIn(token, lead[0])
        # Story 45: a plain `claude` here gets user level alone, and the global rules' Scope says what it does.
        plain = [line for line in where.splitlines() if "plain" in line and "`claude`" in line]
        self.assertEqual(len(plain), 1, where)
        self.assertIn("Scope", plain[0])
        # Story 21: the project settings file is gone, so nothing here says what it holds.
        self.assertNotIn("`.claude/settings.json`", self.text)

    def test_the_flow_runs_the_lead_plugins_review_behind_its_gate(self):
        flow = lead_section("Flow")  # #505: the lead's own file
        self.assertIn("`lead:pre-merge-review`", flow)
        hooks = "plugins/lead/hooks/hooks.json"
        self.assertTrue(os.path.isfile(os.path.join(ROOT, hooks)))
        gate = [line for line in flow.splitlines() if "`%s`" % hooks in line]
        self.assertEqual(len(gate), 1, flow)
        for token in ("lead plugin", "gate"):
            self.assertIn(token, gate[0])

    def test_the_flow_installs_after_the_merge_from_main_with_the_installer_in_charge(self):
        # #539 (spec #512): which installer that is, its command and its one exception to installing from main have one
        # home, CLAUDE.md's Install; the notice and the wiki lines around an install, lead-sessions.md (#377).
        flow = lead_section("Flow")
        rule = [line for line in flow.splitlines() if line.startswith("- After the merge")]
        self.assertEqual(len(rule), 1, flow)
        self.assertLess(flow.index("gh pr merge <PR url>"), flow.index(rule[0]))
        for token in ("pull `main`", "installer in charge", "`## Install`", "`lead-sessions.md`", "`machine-checker`"):
            self.assertIn(token, rule[0])
        install = self.section("Install")
        only = [line for line in install.splitlines() if line.startswith("- Only from main")]
        self.assertEqual(len(only), 1, install)
        for token in ("`pwsh -NoProfile -File install.ps1`", "`python install.py`", "`python3`", "`--any-checkout`"):
            self.assertIn(token, only[0])

    def test_the_agents_section_keeps_the_lead_outside_the_roster(self):
        agents = self.section("Agents")
        rows = re.findall(r"^\| `([\w-]+)` \|", agents, re.MULTILINE)
        self.assertEqual(sorted(rows), sorted(ROSTER))  # the table stays the roster (story 54)
        roster = lead_section("Roster")  # #505: the lead's notes on the roster are its own file's
        lead = [line for line in roster.splitlines() if line.startswith("- **The lead agent**")]
        self.assertEqual(len(lead), 1, roster)
        # The rows above keep it outside the roster and its frontmatter gives it every tool; the line names the lead agent
        # and the Agent tool only it holds.
        for token in ("`%s`" % LEAD, "Agent tool"):
            self.assertIn(token, lead[0])


class IntegrationWorktreeTest(unittest.TestCase):
    """#376 (spec #361, ADR 0005): several lead sessions start in the main checkout at once, so it stays on main and
    clean, and each spec's integration branch lives in its own integration worktree, where its merger works."""

    setUp, section = LeadInClaudeMdTest.setUp, LeadInClaudeMdTest.section

    def test_every_session_keeps_the_main_checkout_clean_and_the_lead_writes_there_only_pulls_and_worktrees(self):
        checkout = self.section("The main checkout")
        for token in ("Every session", "main checkout", "`main`", "clean", "ADR 0005"):
            self.assertIn(token, checkout)
        flow = lead_section("Flow")
        writes = [line for line in flow.splitlines() if line.startswith("- ") and "index lock" in line]
        self.assertEqual(len(writes), 1, flow)
        # The only ones: a pull of main, adding or removing worktrees and deleting their branches (the Flow's
        # `git branch -D` of builder branches and spec-<n>, PR #386 review); a lock collision is retried.
        for token in ("only git writes", "main checkout", "pull of `main`", "adding or removing worktrees",
                      "deleting their branches", "2 seconds", "3 times"):
            self.assertIn(token, writes[0])

    def test_the_lead_adds_each_specs_integration_worktree_at_implement_spec_step_3_and_removes_it_at_its_end(self):
        flow = lead_section("Flow")
        rule = [line for line in flow.splitlines() if line.startswith("- ") and "`implement-spec`'s step 3" in line]
        self.assertEqual(len(rule), 1, flow)
        add, _, end = rule[0].partition("Once")
        # Named after the spec, folder and branch alike, under the folder git ignores for worktrees, cut from main.
        for token in ("integration worktree", "`git worktree add -b spec-<n> .claude/worktrees/spec-<n> main`"):
            self.assertIn(token, add)
        # Both go when the PR merges or closes, and at once for a spec dropped before it has a PR.
        for token in ("merges or closes", "`git worktree remove .claude/worktrees/spec-<n>`", "`git branch -D spec-<n>`",
                      "dropped", "at once"):
            self.assertIn(token, end)
        # A check that fails after the install is fixed on spec-<n>-fix, under the same lead, not as a new spec.
        check = lines_with_text(flow, '"needs a live check"')
        self.assertEqual(len(check), 1, flow)
        for token in ("`spec-<n>-fix`", "same lead"):
            self.assertIn(token, check[0].split("after the install", 1)[1])

    def test_the_merger_runs_every_shell_call_in_the_integration_worktree_its_brief_names(self):
        front, body = read("merger")
        # The lead picks it and briefs it by its description, which asks for the worktree.
        self.assertIn("integration worktree", top(front)["description"])
        # Its shell starts in the lead's main checkout, on main, so each call moves there first (`cd` before git or
        # a suite; the guard follows it), and a conflicted file is edited by its path there.
        intro = body.split("\n1. ", 1)[0]
        for token in ("integration worktree", "every shell call", '`cd "<integration worktree>" && `', "main checkout"):
            self.assertIn(token, intro)
        self.assertNotIn("lead's checkout", body)
        # One merger per spec at a time: mergers of different specs work in different worktrees.
        merger = [line for line in lead_section("Roster").splitlines() if line.startswith("- **The merger**")]
        self.assertEqual(len(merger), 1)
        for token in ("integration worktree", "brief", "one merger per spec"):
            self.assertIn(token, merger[0])
        self.assertNotIn("your checkout", merger[0])


def setup_check_steps():
    """setup-check's step titles, in order: the bold lead of each numbered step, its final full stop dropped."""
    return [re.sub(r"\.$", "", t) for t in re.findall(r"^\d+\. \*\*(.+?)\*\*", read_skill(SETUP_CHECK), re.MULTILINE)]


class MachineCheckerStepsTest(unittest.TestCase):
    """The machine-checker cites setup-check's steps by title, in italics (`*Global layer*`), never by number: #80
    renumbered the steps and a cited "steps 1 to 4 and 7" silently dropped the new Global layer (ticket #84)."""

    def setUp(self):
        self.body = read("machine-checker")[1]
        self.steps = setup_check_steps()
        self.cited = re.findall(r"(?<![*\w])\*([^*\n]+)\*(?![*\w])", self.body)

    def resolve(self, name):
        # A citation is a title or its leading words (`Done` for "Done only when step 4 exits 0"), matching one step.
        return [step for step in self.steps if step == name or step.startswith(name + " ")]

    def test_every_step_the_file_cites_is_one_setup_check_step(self):
        self.assertGreater(len(self.steps), 0)
        for name in self.cited:
            self.assertEqual(len(self.resolve(name)), 1, name)

    def test_the_file_cites_every_step_and_no_step_by_number(self):
        cited = {step for name in self.cited for step in self.resolve(name)}
        self.assertEqual(set(self.steps) - cited, set())
        self.assertNotRegex(self.body, r"(?i)\bsteps? \d")


def every_shell():
    """Each shell of this PC an agent's command may run in, as (name, the words before a script's path, its suffix)."""
    policy = ["-ExecutionPolicy", "Bypass"] if os.name == "nt" else []  # Why: Windows blocks scripts by default
    for name, path, args, suffix in (
        ("powershell", shutil.which("powershell"), ["-NoProfile", "-NonInteractive", *policy, "-File"], ".ps1"),
        ("pwsh", shutil.which("pwsh"), ["-NoProfile", "-NonInteractive", *policy, "-File"], ".ps1"),
        ("bash", git_bash(), [], ".sh"),
        ("zsh", shutil.which("zsh"), [], ".sh"),
    ):
        if path:
            yield name, [path, *args], suffix


class SetupCheckCommandsTest(unittest.TestCase):
    """setup-check's own commands (#538), read from the skill and run in every shell this PC has, each a scratch home and
    a clone whose path holds a space. What it holds for install.ps1 alone is in tests/test_install.py."""

    def setUp(self):
        self.text = read_skill(SETUP_CHECK)
        self.tmp = tempfile.mkdtemp(prefix="setup check ")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = os.path.join(self.tmp, "my clone").replace("\\", "/")
        self.env = dict(os.environ, HOME=self.tmp, USERPROFILE=self.tmp)

    def in_every_shell(self, command, expected):
        command = command.replace("<repo>", self.repo)
        if not shutil.which("python"):  # as the skill says, for a PC that is not Windows
            command = re.sub(r"^python\b", "python3", command)
        ran = 0
        for name, words, suffix in every_shell():
            with self.subTest(shell=name, command=command):
                script = os.path.join(self.tmp, "run" + suffix)
                # Why the BOM: Windows PowerShell 5.1 reads a script without one in the ANSI code page.
                with open(script, "w", encoding="utf-8-sig" if suffix == ".ps1" else "utf-8", newline="\n") as f:
                    f.write(command + "\n")
                env = {k: v for k, v in self.env.items() if name != "powershell" or k.upper() != "PSMODULEPATH"}
                done = subprocess.run([*words, script], capture_output=True, encoding="utf-8", env=env, timeout=60)
                self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout)
                self.assertEqual(done.stdout.splitlines(), expected)
                ran += 1
        self.assertGreater(ran, 0)

    def test_the_hooks_listing_prints_each_hook_by_its_type(self):
        # #212 item 4: a hook that is no command printed an empty line, so the user's own went unreported. #211: the
        # whole command shows, quotes and all.
        guard = "bash -c 'guard' && echo שלום"  # the file holds it as UTF-8, whatever this PC's code page
        write(self.tmp, ".claude/settings.json", json.dumps({"hooks": {
            "PreToolUse": [
                {"matcher": "Bash", "hooks": [{"type": "command", "command": guard}]},
                {"matcher": "Write", "hooks": [{"type": "http", "url": "https://example.com/hook"},
                                               {"type": "command", "command": "guard", "args": ["-a", "b"]}]}],
            "Stop": [{"hooks": [{"type": "prompt", "prompt": "Is it done?\nSay why."},
                                {"type": "agent", "prompt": "Look."},
                                {"type": "mcp_tool", "server": "notes", "tool": "save"}]}]}}, ensure_ascii=False))
        listing = re.search(r"`(python [^`]*settings\.json[^`]*)`", self.text).group(1)
        self.in_every_shell(listing, [
            "PreToolUse | Bash | command | " + guard,
            "PreToolUse | Write | http | https://example.com/hook",
            "PreToolUse | Write | command | guard ['-a', 'b']",
            "Stop |  | prompt | Is it done? Say why.",
            "Stop |  | agent | Look.",
            "Stop |  | mcp_tool | notes save",
        ])
        write(self.tmp, ".claude/settings.json", "{}")
        self.in_every_shell(listing, [])

    def test_the_matrix_the_check_and_the_repair_run_the_clones_own_scripts(self):
        for script in ("install.py", "shell_matrix.py"):
            write(self.repo, script, "import sys\nprint(%r, *sys.argv[1:])\n" % script)
        for command, said in (('python -I "<repo>/shell_matrix.py"', "shell_matrix.py"),
                              ('python "<repo>/install.py" --check --json', "install.py --check --json"),
                              ('python "<repo>/install.py"', "install.py")):  # plain: a flag is an answer of the user's
            self.assertIn("`%s`" % command, self.text)
            self.in_every_shell(command, [said])
        self.assertEqual({c for c in re.findall(r"`(python [^`]*install\.py[^`]*)`", self.text)},
                         {'python "<repo>/install.py" --check --json', 'python "<repo>/install.py"'})

    def test_it_explains_each_word_the_matrix_has_for_a_shell_it_did_not_ask(self):
        # The owner's decision on #535 (M1): off Windows another bash or zsh is no difference, so its column is no fault.
        matrix = load(os.path.join(ROOT, "shell_matrix.py"), "shell_matrix")
        prove = self.text[self.text.index("\n4. **"):self.text.index("\n5. **")]
        for word in (matrix.MISSING, matrix.NOT_COMPARED):
            self.assertIn("`%s`" % word, prove)

    def test_its_sign_in_row_names_each_state_the_wiki_reads_before_the_sign_in(self):
        # #543: on a new PC nobody has signed in on, the wiki was never cloned, and the row named the other state alone.
        load(os.path.join(ROOT, "shell_matrix.py"), "shell_matrix")  # puts the checkout on sys.path, for installer/
        from installer.parts import wiki
        row = [line for line in self.text.splitlines() if line.lstrip().startswith("| GitHub CLI not signed in")]
        self.assertEqual(len(row), 1)
        for state in (wiki.MISSING, wiki.UNREACHABLE):
            self.assertIn("`%s`" % state, row[0])

    def test_every_row_it_names_is_one_a_check_prints(self):
        source = ""
        for folder, _, files in os.walk(os.path.join(ROOT, "installer")):
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        source += f.read()
        steps = self.text[self.text.index("\n6. **"):self.text.index("\n7. **")] + self.text[self.text.index("\n8. **"):]
        named = set(re.findall(r"`([A-Z][A-Za-z.-]*(?: [\w.-]+)+|claude\.ai sync|agent-wiki|Photoshop)`", steps))
        self.assertLessEqual({  # the rows the global layer and the handover must send the checker to
            "Per-PC config", "Global rules file", "Global skills", "Saved workflows", "Matt Pocock plugin", "agent-wiki",
            "Repo commit identity", "Wiki commit identity", "Pre-merge gate", "Python for the merge gate", "Synced folder",
            "Shared memory", "Keybindings sync", "Memory conflicts", "claude.ai sync", "Model settings", "Photoshop",
        }, named)
        self.assertEqual([row for row in sorted(named) if row not in source], [])


if __name__ == "__main__":
    unittest.main()
