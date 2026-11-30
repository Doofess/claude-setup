"""The roster contract: the 11 agent files in .claude/agents, as the user approved them on 2026-11-29 (ticket #78).

It pins promises, not wording: a name, a model, an allowlist, a preloaded skill that resolves, a guard that is wired
and carries its reason. What each lever does on the engine was proven by live probes; this test keeps the files from
drifting away from what was proven."""
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENTS = os.path.join(ROOT, ".claude", "agents")
HOOKS = os.path.join(ROOT, ".claude", "hooks")

BUILDER_TOOLS = "Read, Edit, Write, Grep, Glob, Bash, Skill"
SCOUT_TOOLS = "Read, Grep, Glob, Bash, PowerShell, WebFetch, WebSearch, Write"
CHECK_EDIT = ("PostToolUse", "Edit|Write", "check_edit.py")
BUILDER_GUARD = ("PreToolUse", "Bash|PowerShell", "git_guard.py builder")
SCOUT_GUARD = ("PreToolUse", "Bash|PowerShell", "git_guard.py scout")
DEMO_GUARD = ("PreToolUse", "Bash|PowerShell", "demo_guard.py")
TDD = "mattpocock-skills:tdd"

# name: (model, effort, tools, preloaded skills, hooks as (event, matcher, script and arguments))
ROSTER = {
    "statusbar-dev": ("sonnet", "high", BUILDER_TOOLS, [TDD], [CHECK_EDIT, BUILDER_GUARD, DEMO_GUARD]),
    "mod-dev": ("opus", "high", BUILDER_TOOLS, [TDD, "plugin-authoring", "live-check"], [CHECK_EDIT, BUILDER_GUARD, DEMO_GUARD]),
    "installer-dev": ("opus", "high", "Read, Edit, Write, Grep, Glob, Bash, PowerShell, Skill", [TDD],
                      [CHECK_EDIT, BUILDER_GUARD, DEMO_GUARD]),
    "skill-writer": ("opus", "high", "Read, Edit, Write, Grep, Glob, Bash, PowerShell, Skill",
                     [TDD, "mattpocock-skills:writing-for-agents"], [CHECK_EDIT, BUILDER_GUARD, DEMO_GUARD]),
    "docs-writer": ("sonnet", "medium", "Read, Edit, Write, Grep, Glob, Bash", [], [BUILDER_GUARD, DEMO_GUARD]),
    "engine-scout": ("sonnet", "medium", SCOUT_TOOLS, ["live-check"],
                     [("PreToolUse", "Write", 'notes_guard.py "C:/dev/agent-wiki/shared/notes/claude-code"'), SCOUT_GUARD,
                      DEMO_GUARD]),
    "platform-scout": ("sonnet", "medium", SCOUT_TOOLS, [],
                       [("PreToolUse", "Write", 'notes_guard.py "C:/dev/agent-wiki/shared/notes/windows"'), SCOUT_GUARD,
                        DEMO_GUARD]),
    "live-checker": ("sonnet", "medium", "Read, Write, Grep, Glob, Bash, PowerShell", ["live-check"],
                     [DEMO_GUARD, SCOUT_GUARD]),
    "machine-checker": ("sonnet", "medium", "Read, Grep, Glob, Bash, PowerShell", ["setup-check"], [SCOUT_GUARD, DEMO_GUARD]),
    "test-runner": ("haiku", "low", "Bash, Read", [], [SCOUT_GUARD, DEMO_GUARD]),
    "merger": ("sonnet", "medium", "Read, Edit, Grep, Glob, Bash", [],
               [("PreToolUse", "Bash|PowerShell", "git_guard.py merger"), DEMO_GUARD]),
}
BUILDERS = ("statusbar-dev", "mod-dev", "installer-dev", "skill-writer", "docs-writer")
CODE_BUILDERS = BUILDERS[:4]
SCOUTS = ("engine-scout", "platform-scout")
MAX_TURNS = {"live-checker": "60", "machine-checker": "40", "test-runner": "15", "merger": "40"}
# Skills that live outside this repo: Claude Code's built-in one, and Matt Pocock's plugin under its qualified names.
OUTSIDE_SKILLS = {"plugin-authoring", TDD, "mattpocock-skills:writing-for-agents"}
# Every key a roster file may use. permissionMode, background and initialPrompt do nothing for a subagent here
# (2.1.332); memory would hand a scout Write and Edit and keep a second memory beside the wiki.
KEYS = {"name", "description", "model", "effort", "tools", "disallowedTools", "skills", "mcpServers", "hooks",
        "isolation", "maxTurns", "omitClaudeMd"}
HOOK_COMMAND = 'python -I -S "$CLAUDE_PROJECT_DIR/.claude/hooks/'
SUITE = "python tests/run.py"  # the whole Python suite, test classes in parallel (#91)
# An async subagent's foreground shell call moves to the background after this, whatever its timeout (2.1.332).
SUBAGENT_FOREGROUND_CAP_S = 180


def read(name):
    with open(os.path.join(AGENTS, name + ".md"), encoding="utf-8") as f:
        text = f.read()
    assert text.startswith("---\n"), name
    front, body = text[4:].split("\n---\n", 1)
    return front, body


def top(front):
    """The frontmatter's top-level keys. A scalar keeps its text; a block (list or map) keeps its lines."""
    keys, current = {}, None
    for line in front.splitlines():
        m = re.match(r"^([A-Za-z]\w*):(?: (.*))?$", line)
        if m:
            current = m.group(1)
            keys[current] = m.group(2) if m.group(2) is not None else []
        elif line.strip() and not line.lstrip().startswith("#"):
            keys[current].append(line)
    return keys


def items(block):
    return [line.strip()[2:] for line in block] if isinstance(block, list) else []


def hooks_of(front):
    """Each hook as (event, matcher, script and arguments, the comment right above its matcher)."""
    found, event, matcher, why = [], None, None, None
    lines = front.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^  (\w+):$", line)
        if m:
            event = m.group(1)
        m = re.match(r"^    - matcher: (.+)$", line)
        if m:
            matcher, why = m.group(1), lines[i - 1].strip()
        m = re.match(r"^          command: (.+)$", line)
        if m:
            found.append((event, matcher, m.group(1), why))
    return found


class RosterTest(unittest.TestCase):
    def setUp(self):
        self.agents = {name: (top(read(name)[0]), read(name)[1], read(name)[0]) for name in ROSTER}

    def test_the_roster_is_exactly_these_11_files(self):
        self.assertEqual(len(ROSTER), 11)
        self.assertEqual(sorted(os.listdir(AGENTS)), sorted(name + ".md" for name in ROSTER))

    def test_each_agent_has_its_name_description_model_effort_and_allowlist(self):
        for name, (model, effort, tools, _, _) in ROSTER.items():
            keys = self.agents[name][0]
            self.assertEqual(keys["name"], name)
            self.assertEqual((keys["model"], keys["effort"]), (model, effort), name)
            self.assertEqual(keys["tools"], tools, name)
            self.assertGreater(len(keys["description"]), 60, name)
            self.assertNotIn(": ", keys["description"], name)  # an unquoted `: ` would break the YAML

    def test_no_agent_can_spawn_agents_or_uses_an_unproven_key(self):
        for name in ROSTER:
            keys = self.agents[name][0]
            self.assertEqual(set(keys) - KEYS, set(), name)
            self.assertNotIn("Agent", keys["tools"].split(", "), name)

    def test_builders_are_isolated_and_nobody_else_is(self):
        for name in ROSTER:
            self.assertEqual(self.agents[name][0].get("isolation"), "worktree" if name in BUILDERS else None, name)

    def test_the_project_bases_a_worktree_on_the_leads_head(self):
        # Without it an isolated agent starts at the default branch, not at the integration tip (2.1.332).
        with open(os.path.join(ROOT, ".claude", "settings.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["worktree"], {"baseRef": "head"})

    def test_preloaded_skills_are_as_approved_and_every_one_resolves(self):
        for name, (_, _, _, skills, _) in ROSTER.items():
            self.assertEqual(items(self.agents[name][0].get("skills")), skills, name)
            for skill in skills:
                in_repo = any(os.path.isfile(os.path.join(ROOT, folder, skill, "SKILL.md")) for folder in ("skills", os.path.join(".claude", "skills")))
                self.assertTrue(in_repo or skill in OUTSIDE_SKILLS, skill)

    def test_every_code_builder_preloads_tdd_and_can_follow_its_pointers(self):
        for name in CODE_BUILDERS:
            keys = self.agents[name][0]
            self.assertIn(TDD, items(keys["skills"]), name)
            self.assertIn("Skill", keys["tools"].split(", "), name)  # tdd points at other skills by name
        self.assertNotIn("skills", self.agents["docs-writer"][0])  # prose has no red-green loop

    def test_matts_plugin_is_enabled_for_the_skills_that_come_from_it(self):
        with open(os.path.join(ROOT, ".claude", "settings.json"), encoding="utf-8") as f:
            self.assertIs(json.load(f)["enabledPlugins"]["mattpocock-skills@claude-plugins-official"], True)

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

    def test_every_agent_with_a_shell_carries_a_git_guard(self):
        # Why: a shell can push or write to GitHub; each role's profile (builder, merger, scout) says what it may do.
        # Any agent file, not just the roster's: a new agent with a shell gets a profile too.
        for file in sorted(os.listdir(AGENTS)):
            if not file.endswith(".md"):
                continue
            front, _ = read(file[:-3])
            if not {"Bash", "PowerShell"}.intersection(top(front)["tools"].split(", ")):
                continue
            guards = [h for h in hooks_of(front) if h[2].startswith(HOOK_COMMAND + 'git_guard.py" ')]
            self.assertEqual([h[1] for h in guards], ["Bash|PowerShell"], file)
            self.assertIn(guards[0][2].rsplit(" ", 1)[1], ("builder", "merger", "scout"), file)

    def test_scout_notes_go_to_the_wiki_clone_outside_the_repo(self):
        for name, folder in (("engine-scout", "claude-code"), ("platform-scout", "windows")):
            _, body, front = self.agents[name]
            self.assertIn('notes_guard.py" "C:/dev/agent-wiki/shared/notes/%s"' % folder, front)
            self.assertIn("C:\\dev\\agent-wiki\\shared\\notes\\%s\\" % folder, body)

    def test_hooks_are_as_approved_and_their_scripts_exist(self):
        for name, (_, _, _, _, hooks) in ROSTER.items():
            found = hooks_of(self.agents[name][2])
            self.assertEqual("hooks" in self.agents[name][0], bool(hooks), name)
            self.assertEqual(len(found), len(hooks), name)
            for (event, matcher, command, _), (want_event, want_matcher, want_script) in zip(found, hooks):
                self.assertEqual((event, matcher), (want_event, want_matcher), name)
                # The lead's copy of the script, by its full path: a hook's cwd is the agent's own worktree.
                self.assertEqual(command, HOOK_COMMAND + want_script.replace(".py", '.py"', 1), name)
                self.assertTrue(os.path.isfile(os.path.join(HOOKS, want_script.split()[0])), want_script)

    def test_every_guard_fails_closed(self):
        # Why: a PreToolUse hook that cannot run (exit 127 with no python, exit 1 on a syntax error) lets the call run;
        # onFailure: block turns that into a refusal (2.1.332, probed in agent frontmatter on 2026-11-30, #95). The
        # PostToolUse edit check is advice, so it has none. Any agent file, not just the roster's.
        for file in sorted(os.listdir(AGENTS)):
            if not file.endswith(".md"):
                continue
            front, _ = read(file[:-3])
            event, guards = None, []
            for line in front.splitlines():
                m = re.match(r"^  (\w+):$", line)
                if m:
                    event = m.group(1)
                elif line.startswith("        - type: "):
                    guards.append([event, line.split(": ", 1)[1], None])
                elif line.startswith("          onFailure: "):
                    guards[-1][2] = line.split(": ", 1)[1]
            self.assertTrue(guards, file)
            for event, kind, on_failure in guards:
                self.assertEqual((kind, on_failure), ("command", "block" if event == "PreToolUse" else None), file)

    def test_every_hook_carries_its_reason_beside_it_and_in_the_body(self):
        for name in ROSTER:
            _, body, front = self.agents[name]
            hooks = hooks_of(front)
            for _, _, command, why in hooks:
                self.assertRegex(why, r"^# Why: .{30,}", name + ": " + command)
            self.assertEqual("\n## Guards\n" in body, bool(hooks), name)

    def test_every_agent_stops_demos_only_through_the_stop_script(self):
        # Why: live-check is model-invocable, so any agent can load it and start a demo; demo_guard keeps every stop to
        # stop-demo.ps1 and a literal token, so neither Windows Terminal nor the user's own claude.exe is stopped. Any
        # agent file, not just the roster's: a new agent gets the guard too. The lead and the built-in agents have none.
        files = [file for file in sorted(os.listdir(AGENTS)) if file.endswith(".md")]
        self.assertEqual(len(files), 11)
        for file in files:
            front, body = read(file[:-3])
            guards = [h for h in hooks_of(front) if h[2] == HOOK_COMMAND + 'demo_guard.py"']
            self.assertEqual([h[:2] for h in guards], [("PreToolUse", "Bash|PowerShell")], file)
            self.assertRegex(guards[0][3], r"^# Why: .{30,}", file)
            self.assertIn("stop-demo.ps1", body.split("\n## Guards\n", 1)[-1], file)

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
        self.assertEqual(args[:3], ["/c", "npx", "-y"])
        self.assertRegex(args[3], r"^@playwright/mcp@\d+\.\d+\.\d+$")
        for flag in ("--headless", "--isolated"):
            self.assertIn(flag, args)
        self.assertEqual(args[args.index("--browser") + 1], "msedge")  # on every Windows PC, unlike Chrome
        # Arbitrary code in the browser process is not needed for a screenshot.
        self.assertEqual(keys["disallowedTools"], "mcp__browser__browser_run_code_unsafe")

    def test_the_docs_server_is_microsoft_learn_over_http(self):
        block = "\n".join(self.agents["platform-scout"][0]["mcpServers"])
        self.assertIn("type: http", block)
        self.assertIn("url: https://learn.microsoft.com/api/mcp", block)

    def test_the_browsers_output_is_ignored(self):
        with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as f:
            self.assertIn(".playwright-mcp/", f.read().splitlines())

    def test_turn_limits_are_only_on_the_bounded_jobs(self):
        # A turn limit ends an agent without a report, so a builder's or a scout's open-ended loop has none.
        for name in ROSTER:
            self.assertEqual(self.agents[name][0].get("maxTurns"), MAX_TURNS.get(name), name)

    def test_every_whole_suite_run_is_the_runner_with_its_measured_times_and_the_maximum_timeout(self):
        # #83: a shorter timeout kills a run with no counts. #91: every file runs the parallel runner and states the same
        # measured times, and a run that may outlast the engine's foreground cap for a subagent starts in the background.
        runs, stated = 0, set()
        for name in ROSTER:
            for line in self.agents[name][1].splitlines():
                self.assertNotIn("unittest discover", line, name)  # the one-process run, about 5 minutes
                if SUITE in line:
                    runs += 1
                    timeouts = [int(n) for n in re.findall(r"\btimeout\D{0,20}?(\d+)", line)]
                    self.assertTrue(timeouts, "%s names no timeout: %s" % (name, line))
                    self.assertGreaterEqual(min(timeouts), 600000, "%s: %s" % (name, line))
                    seconds = tuple(int(n) for n in re.findall(r"\b(\d+) s\b", line))
                    self.assertTrue(seconds, "%s states no measured time: %s" % (name, line))
                    stated.add(seconds)
                    if max(seconds) >= SUBAGENT_FOREGROUND_CAP_S:
                        self.assertIn("run_in_background", line, name)
        self.assertGreaterEqual(runs, 7)
        self.assertEqual(len(stated), 1, stated)

    def test_only_the_test_runner_skips_the_rules_files(self):
        for name in ROSTER:
            self.assertEqual(self.agents[name][0].get("omitClaudeMd"), "true" if name == "test-runner" else None, name)

    def test_the_code_builders_share_one_ticket_loop(self):
        loops = {name: self.agents[name][1].split("\n## Ticket loop\n", 1)[1] for name in CODE_BUILDERS}
        for name in CODE_BUILDERS:
            self.assertEqual(loops[name], loops["statusbar-dev"], name)

    def test_every_builders_loop_checks_its_base_and_merges_the_integration_tip(self):
        for name in BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            self.assertIn("git merge-base --is-ancestor <integration branch> HEAD", loop, name)
            self.assertIn("git reset --hard <integration branch>", loop, name)
            self.assertIn("git merge <integration branch>", loop, name)
            self.assertLess(loop.index("**Commit**"), loop.index("git merge <integration branch>"), name)
            self.assertLess(loop.index("git merge <integration branch>"), loop.index("**Report**"), name)

    def test_a_merge_that_leaves_head_where_it_was_reruns_nothing(self):
        # Why (#91): a merge of a tip already in moves no commit, so the whole run before it still stands.
        for name in BUILDERS:
            loop = self.agents[name][1].split("\n## Ticket loop\n", 1)[1]
            step = loop[loop.index("**Merge the integration tip:**"):loop.index("**Report**")]
            self.assertIn("`git rev-parse HEAD`", step, name)

    def test_the_merger_reruns_nothing_on_the_tree_a_builder_ran_green(self):
        # Why (#91): when the merge commit's tree is the builder's head's, the suite would run on the same files again.
        body = self.agents["merger"][1]
        step = body[body.index("**Green.**"):body.index("**Push**")]
        self.assertIn("`git diff --quiet <builder branch> HEAD`", step)
        self.assertIn("`git rev-parse <builder branch>`", step)  # the head the builder reported green, not a later one

    def test_each_area_names_its_commands(self):
        suite = SUITE
        mod = "claude plugin test mods/session-cards"
        for name, commands in {
            "statusbar-dev": [suite, "python -m unittest tests.test_statusbar -q"],
            "mod-dev": [suite, mod, "claude plugin validate mods/session-cards"],
            "installer-dev": [suite, "tests.test_install.ParseTest_powershell", "install.ps1 -Check"],
            "skill-writer": [suite],
            "docs-writer": [suite],
            "test-runner": [suite, mod, "claude plugin validate mods/session-cards"],
            "merger": [suite, mod],
            "live-checker": [".claude/skills/live-check/capture.ps1"],
            "engine-scout": [".claude/skills/live-check/engine.ps1"],
            "machine-checker": ["install.ps1 -Check -Json"],
        }.items():
            for command in commands:
                self.assertIn(command, self.agents[name][1], name)

    def test_claude_md_lists_every_agent_and_every_guard(self):
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            section = f.read().split("\n## Agents\n", 1)[1]
        self.assertNotIn("\n## ", section)  # the last section of the file
        for name in ROSTER:
            self.assertIn("`%s`" % name, section)
        for script in sorted(os.listdir(HOOKS)):
            if script.endswith(".py"):
                self.assertIn("`" + script, section)


def setup_check_steps():
    """setup-check's step titles, in order: the bold lead of each numbered step, its final full stop dropped."""
    with open(os.path.join(ROOT, "skills", "setup-check", "SKILL.md"), encoding="utf-8") as f:
        return [re.sub(r"\.$", "", t) for t in re.findall(r"^\d+\. \*\*(.+?)\*\*", f.read(), re.MULTILINE)]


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


if __name__ == "__main__":
    unittest.main()
