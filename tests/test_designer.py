"""The designer's contracts (spec #182): its two agent files in `agents/`, installed to `~/.claude/agents/`, and the
`designer-loop` skill. Text pins in the style of tests/test_roster.py: a field, a value, an allowlist, a rule's anchor,
never a sentence. The frontmatter is what the 2026-12-04 probes proved on Claude Code 2.1.336 (agent-wiki
claude-setup/2026-12-04-designer-agent.md)."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENTS = os.path.join(ROOT, "agents")

# The spec's list (#182, Implementation Decisions). No Bash: the designer's shell is PowerShell 7.
DESIGNER_TOOLS = ("Read", "Write", "Edit", "Glob", "Grep", "PowerShell", "Skill", "AskUserQuestion", "ToolSearch",
                  "Agent(design-critic)", "mcp__recraft__*")
# Every key the designer may use: the ones the 2.1.336 probes proved for a main session.
KEYS = {"name", "description", "model", "color", "tools", "mcpServers", "initialPrompt"}


def front_and_body(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert text.startswith("---\n"), path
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


def agent(name):
    front, body = front_and_body(os.path.join(AGENTS, name + ".md"))
    return top(front), body


class AgentsFolderTest(unittest.TestCase):
    def test_the_folder_holds_only_the_two_user_level_agents(self):
        # The global layer installs no agents but these two (CLAUDE.md, "What lives where"). They live outside
        # .claude/agents, so this repo's own sessions never load them as roster agents.
        self.assertEqual(sorted(os.listdir(AGENTS)), ["design-critic.md", "designer.md"])


# The install.ps1 functions that make the designer's -Check rows: #197's tools and Photoshop, #198's Python 3.13, rembg
# and Playwright, #196's agent files, settings file, launcher, one row per shell, and taste-notes folder, and #201's
# designer plugins.
DESIGNER_ROW_FUNCTIONS = ("Get-DesignerTools", "Get-PhotoshopRow", "Get-DesignerToolRows", "Get-AgentFilesRow",
                          "Get-DesignerSettingsRow", "Get-DesignerCommandRows", "Install-TasteNotesFolder",
                          "Get-DesignerPluginsRow")


def designer_check_rows():
    """Each designer -Check row label in install.ps1: every `Name = '...'` in the row functions' bodies, and the per-shell
    `designer in <shell>` rows expanded from Get-DesignerCommandRows' shell list."""
    with open(os.path.join(ROOT, "install.ps1"), encoding="utf-8") as f:
        text = f.read().replace("\r\n", "\n")
    rows = []
    for name in DESIGNER_ROW_FUNCTIONS:
        start = text.index("\nfunction %s(" % name)
        body = text[start:text.index("\n}\n", start)]
        rows += re.findall(r"Name = '([^']+)'", body)
        for prefix in re.findall(r'Name = "([^"$]*)\$\(\$s\[1\]\)"', body):
            rows += [prefix + shell for shell in re.findall(r"@\('[\w-]+', '([^']+)', \d+\)", body)]
        # A label built any other way would slip past this helper: teach it the new form.
        assert len(re.findall(r'Name = "', body)) == len(re.findall(r'Name = "[^"$]*\$\(\$s\[1\]\)"', body)), name
    return rows


class SetupCheckDesignerRowsTest(unittest.TestCase):
    def test_setup_check_names_every_designer_check_row(self):
        # #205: a FAIL in the shell matrix leads to setup-check, which says what the row means and how to fix it.
        rows = designer_check_rows()
        for known in ("vtracer", "Photoshop", "Python 3.13", "Agent files", "designer in Git Bash", "Taste notes folder"):
            self.assertIn(known, rows)
        with open(os.path.join(ROOT, "skills", "setup-check", "SKILL.md"), encoding="utf-8") as f:
            skill = f.read()
        self.assertEqual([row for row in rows if "`%s`" % row not in skill], [])


class DesignerAgentTest(unittest.TestCase):
    def setUp(self):
        self.keys, self.body = agent("designer")

    def test_the_designer_runs_on_fable_in_blue(self):
        self.assertEqual(self.keys["name"], "designer")
        self.assertEqual(self.keys["model"], "fable")  # requests went to claude-fable-5-2 (2.1.336)
        self.assertEqual(self.keys["color"], "blue")  # the user's choice; no visible effect on 2.1.336
        self.assertGreater(len(self.keys["description"]), 60)
        self.assertNotIn(": ", self.keys["description"])  # an unquoted `: ` would break the YAML

    def test_the_allowlist_calls_only_the_critic_and_keeps_recraft_and_tool_search(self):
        tools = self.keys["tools"].split(", ")
        self.assertEqual(sorted(tools), sorted(DESIGNER_TOOLS))
        # A `tools` line hides the agent's own MCP tools unless it names them, and without ToolSearch MCP tools stop
        # loading on demand (2.1.336). Agent(<type>) limits the agents it can call; a bare Agent would allow any.
        self.assertIn("mcp__recraft__*", tools)
        self.assertIn("ToolSearch", tools)
        self.assertEqual([t for t in tools if t.startswith("Agent")], ["Agent(design-critic)"])

    def test_recraft_is_its_one_mcp_server_inline_over_http(self):
        # Never at user scope, where it would load in every session; sign-in is the user's own /mcp OAuth, no key stored.
        block = self.keys["mcpServers"]
        self.assertEqual([line.strip()[2:].rstrip(":") for line in block if line.startswith("  - ")], ["recraft"])
        self.assertIn("type: http", "\n".join(block))
        self.assertIn("url: https://mcp.recraft.ai/mcp", "\n".join(block))
        self.assertNotRegex("\n".join(block), r"(?i)key|token|headers")

    def test_the_first_turn_loads_the_loop_and_no_key_the_main_session_ignores_is_set(self):
        # In --agent mode `skills` is not preloaded and `effort` is ignored (2.1.336): initialPrompt loads the loop and
        # the designer settings file sets the effort. `memory: user` would keep taste in a folder that does not sync.
        self.assertEqual(self.keys["initialPrompt"].strip('"'), "/designer-loop")
        self.assertEqual(set(self.keys) - KEYS, set())
        loop = os.path.join(ROOT, "skills", "designer-loop", "SKILL.md")
        self.assertEqual(top(front_and_body(loop)[0])["name"], "designer-loop")


class DesignCriticTest(unittest.TestCase):
    def setUp(self):
        self.keys, self.body = agent("design-critic")

    def test_the_critic_is_read_only(self):
        # Self-grading skews positive, so finalists go to a judge that cannot change the work it judges.
        self.assertEqual(self.keys["name"], "design-critic")
        self.assertEqual(self.keys["tools"], "Read, Glob, Grep")
        self.assertEqual(set(self.keys), {"name", "description", "tools"})  # no server, hook or memory adds a tool
        self.assertGreater(len(self.keys["description"]), 60)
        self.assertNotIn(": ", self.keys["description"])

    def section(self, heading):
        return self.body.split("\n## %s\n" % heading, 1)[1].split("\n## ", 1)[0]

    def weights(self):
        """The criteria table's rows: each criterion and its weight."""
        rows = re.findall(r"^\| \*\*([^*]+)\*\* \| (\d+) \|", self.section("Criteria"), re.MULTILINE)
        return {name: int(weight) for name, weight in rows}

    def test_four_criteria_weigh_originality_and_design_quality_above_craft(self):
        weights = self.weights()
        self.assertEqual(len(weights), 4, weights)
        for name in ("Originality", "Design quality"):
            self.assertGreater(weights[name], weights["Craft"], name)

    def test_two_or_three_calibration_reviews_score_every_criterion_and_add_up(self):
        weights = self.weights()
        reviews = self.section("Calibration").split("\n### ")[1:]
        self.assertIn(len(reviews), (2, 3))
        for review in reviews:
            m = re.search(r"^Scores: (.+)\. Total (\d+) of (\d+)\.$", review, re.MULTILINE)
            self.assertTrue(m, review)
            scores = {name: int(score) for name, score in (pair.rsplit(" ", 1) for pair in m.group(1).split(", "))}
            self.assertEqual(set(scores), set(weights), review)
            # The weights table is the source: a total that drifts from it teaches the critic a wrong scale.
            self.assertEqual(int(m.group(2)), sum(weights[name] * score for name, score in scores.items()), review)
            self.assertEqual(int(m.group(3)), 5 * sum(weights.values()), review)
            self.assertRegex(review, r"(?m)^Verdict: ", review)

    def test_it_carries_an_ignore_list_and_judges_in_the_users_taste_words(self):
        # A reviewer told to find problems always finds some: the ignore list names what is not a fault.
        self.assertGreaterEqual(len(re.findall(r"(?m)^- ", self.section("Ignore"))), 3)
        taste = self.section("Taste words")
        for source in ("brand file", "taste notes"):
            self.assertIn(source, taste)


BRIEF = os.path.join(ROOT, "skills", "designer-brief")


class DesignerBriefTest(unittest.TestCase):
    """#192: from a thin request to a brief, without the user having to word art."""

    def setUp(self):
        front, self.body = front_and_body(os.path.join(BRIEF, "SKILL.md"))
        self.keys = top(front)

    def section(self, heading):
        return self.body.split("\n## %s\n" % heading, 1)[1].split("\n## ", 1)[0]

    def test_the_skill_resolves_by_the_name_the_loop_calls(self):
        self.assertEqual(self.keys["name"], "designer-brief")
        self.assertGreater(len(self.keys["description"]), 40)
        self.assertNotIn(": ", self.keys["description"])
        self.assertIn("`designer-brief`", loop()[1])

    def test_the_hard_rules_each_hold_their_rule(self):
        rules = self.section("Hard rules")
        for tokens in (
            ("AskUserQuestion",),  # questions go through dialogs: art is hard for the user to put into words
            ("restrained", "medium", "bold"),  # the user reacts to three composed directions, not to a question
            ("reaction", "brand file"),  # saved for the next session
        ):
            self.assertEqual(len(bullets(rules, *tokens)), 1, tokens)

    def step(self, *tokens):
        """The index of the one method step that carries every token."""
        steps = re.split(r"(?m)^\d+\. ", self.section("Method"))[1:]
        found = [i for i, text in enumerate(steps) if all(t.lower() in text.lower() for t in tokens)]
        self.assertEqual(len(found), 1, (tokens, found))
        return found[0]

    def test_the_method_scans_asks_shows_and_saves_in_that_order(self):
        scan = self.step("README", "manifest")  # the facts come from the repo, so the user is asked only what it lacks
        ask = self.step("audience", "problem", "five adjectives", "competitors")  # the handoff's strategy questions
        show = self.step("restrained", "medium", "bold", "design/concepts/")  # designer-loop's folder for the sheet
        save = self.step("`design/BRAND.md`", "template")
        self.assertEqual([scan, ask, show, save], sorted({scan, ask, show, save}))

    def test_it_captures_the_sheet_and_measures_contrast_with_the_loops_scripts_by_name(self):
        # #191: the loop's scripts are named where they are called, and every name resolves (DesignerLoopTest).
        self.assertIn("directions.png", " ".join(line for line in self.body.splitlines() if "`capture.js`" in line))
        self.assertIn("`contrast.py`", self.section("Method"))

    def test_the_brand_file_template_holds_every_section_the_skill_names(self):
        self.assertIn("`brand-template.md`", self.body)
        with open(os.path.join(BRIEF, "brand-template.md"), encoding="utf-8") as f:
            headings = [line for line in f.read().splitlines() if line.startswith("## ")]
        named = set(re.findall(r"`(## [^`]+)`", self.body))
        self.assertIn("## Reactions", named)  # where the hard rule saves the user's reactions
        self.assertLessEqual(named, set(headings))
        # The spec's template (#182): colour and type tokens, do's and don'ts, logo usage.
        for token in ("colour tokens", "type tokens", "don't", "logo usage"):
            self.assertEqual(len([h for h in headings if token in h.lower()]), 1, token)


def loop():
    front, body = front_and_body(os.path.join(ROOT, "skills", "designer-loop", "SKILL.md"))
    return top(front), body


def bullets(text, *tokens):
    """The list items that carry every token."""
    return [line for line in text.splitlines()
            if line.startswith("- ") and all(t.lower() in line.lower() for t in tokens)]


class DesignerLoopTest(unittest.TestCase):
    def setUp(self):
        self.keys, self.body = loop()

    def section(self, heading):
        return self.body.split("\n## %s\n" % heading, 1)[1].split("\n## ", 1)[0]

    def test_the_hard_rules_each_hold_their_rule(self):
        rules = self.section("Hard rules")
        for tokens in (
            ("price", "ask", "Recraft", "Adobe"),  # nothing costs money without the user's yes
            ("third-party", "study only"),  # a mark never copies someone's trademark
            ("`python`", "`python3`"),  # python3 is the Store stub on Windows
            ("subagent", "`design-critic`"),  # the designer's context and cost stay predictable
            ("rembg", "`-m birefnet-general`", "commercial"),  # rembg's default model is not the licence-checked one
        ):
            self.assertEqual(len(bullets(rules, *tokens)), 1, tokens)

    def steps(self):
        """The method's numbered steps, each with the lines under it."""
        return re.split(r"(?m)^\d+\. ", self.section("Method"))[1:]

    def step(self, *tokens):
        """The index of the one step that carries every token."""
        found = [i for i, text in enumerate(self.steps()) if all(t.lower() in text.lower() for t in tokens)]
        self.assertEqual(len(found), 1, (tokens, found))
        return found[0]

    def test_the_method_starts_from_the_brand_file_and_taste_notes_and_exports_only_after_the_user_chooses(self):
        self.assertEqual(self.step("brand file", "taste notes", "first"), 0)
        self.assertLess(self.step("user", "choose"), self.step("`designer-app-icons`"))
        self.assertLess(self.step("`design-critic`"), self.step("user", "choose"))  # the user sees the critic's scores

    def test_the_method_holds_each_rule_of_the_craft(self):
        for tokens in (
            ("concept list", "one line", "axis"),  # variety, not near-duplicates
            ("SVG", "simple shapes", "integer grid"),
            ("real font", "outline", "Hebrew", "niqqud"),  # letters are never hand-drawn
            ("in place",),  # editing beats regenerating
            ("three", "round", "every iteration"),  # gains flatten by round three; a middle one may be best
        ):
            self.step(*tokens)

    def test_the_method_traces_and_cuts_out_locally_and_optimises_before_the_export(self):
        # #191 review: stories 31, 32 and 34 of #182. The local tools cost nothing, so they come before Recraft.
        draw = self.step("`trace.py`", "`cutout.py`", "Recraft")
        self.assertEqual(self.step("SVG", "simple shapes", "integer grid"), draw)
        self.assertEqual(self.step("`optimize.py`"), self.step("`designer-app-icons`"))

    def test_the_rubric_holds_the_logo_ui_icon_and_windows_icon_rules(self):
        rubric = self.section("Rubric")
        for heading, tokens in (
            ("Logo tests", ("one colour", "reversed", "16 px")),
            ("UI icons", ("Lucide", "24", "1 px padding", "2 px stroke", "round")),  # lucide.dev's icon design guide
            ("Windows icons", ("one literal metaphor", "48 px", "3.0:1")),  # Microsoft's app icon design guidance
        ):
            part = rubric.split("\n### %s" % heading, 1)[1].split("\n### ", 1)[0]
            for token in tokens:
                self.assertIn(token.lower(), part.lower(), heading)

    def test_inkscape_is_called_by_its_full_path(self):
        # #191: Inkscape's installer puts inkscape.com on no PATH, so a bare name does not resolve (install.ps1 looks for
        # it at this path too). inkscape.com is the console wrapper PowerShell waits for; inkscape.exe returns at once.
        calls = re.findall(r"[^\s`\"']*inkscape\.(?:com|exe)", self.body, re.IGNORECASE)
        self.assertTrue(calls)
        self.assertEqual(set(calls), {r"$env:ProgramFiles\Inkscape\bin\inkscape.com"})

    def test_every_script_a_designer_skill_names_is_in_a_designer_skills_scripts_folder(self):
        # #191: a renamed script would leave a skill calling a file that is not there. #194: a skill's scripts folder
        # sits beside its SKILL.md, and a skill may call the loop's scripts by name.
        named, present = set(), set()
        for skill in os.listdir(os.path.join(ROOT, "skills")):
            if skill.startswith("designer-"):
                with open(os.path.join(ROOT, "skills", skill, "SKILL.md"), encoding="utf-8") as f:
                    named |= set(re.findall(r"`(?:[^`]*/scripts/)?(\w+\.(?:py|js))[`\"]", f.read()))
                scripts = os.path.join(ROOT, "skills", skill, "scripts")
                if os.path.isdir(scripts):
                    present |= {n for n in os.listdir(scripts) if n.endswith((".py", ".js"))}
        self.assertEqual(named, present)

    def test_the_design_folder_keeps_concepts_iterations_and_exports_apart(self):
        layout = self.section("Design folder")
        for folder in ("design/BRAND.md", "design/concepts/", "design/iterations/", "design/export/",
                       "design/photoshop/"):  # #195: where designer-photoshop's edit scripts live
            self.assertIn(folder, layout)


PHOTOSHOP = os.path.join(ROOT, "skills", "designer-photoshop")


class DesignerPhotoshopTest(unittest.TestCase):
    """#195: picture edits through Photoshop's COM interface, on duplicates only, asking before any credit is spent."""

    def setUp(self):
        front, self.body = front_and_body(os.path.join(PHOTOSHOP, "SKILL.md"))
        self.keys = top(front)

    def section(self, heading):
        return self.body.split("\n## %s\n" % heading, 1)[1].split("\n## ", 1)[0]

    def test_the_skill_resolves_by_the_name_the_loop_calls(self):
        self.assertEqual(self.keys["name"], "designer-photoshop")
        self.assertGreater(len(self.keys["description"]), 40)
        self.assertNotIn(": ", self.keys["description"])  # an unquoted `: ` would break the YAML
        self.assertIn("`designer-photoshop`", loop()[1])

    def test_the_hard_rules_each_hold_their_rule(self):
        rules = self.section("Hard rules")
        for tokens in (
            ("duplicate", "source"),  # a source file is never written over (spec #182, user story 26)
            ("price", "ask", "generative credits"),  # nothing costs money without the user's yes (user story 38)
            ("`photoshop.ps1`",),  # the proven COM layer: newest version, late binding, the hang timeout
        ):
            self.assertEqual(len(bullets(rules, *tokens)), 1, tokens)

    def test_every_script_it_names_is_in_its_scripts_folder(self):
        named = set(re.findall(r"`(\w+\.(?:ps1|jsx|jsxinc))`", self.body)) - {"install.ps1"}  # the repo's, not the skill's
        self.assertIn("photoshop.ps1", named)
        self.assertLessEqual(named, set(os.listdir(os.path.join(PHOTOSHOP, "scripts"))))

    def test_the_scripts_leave_units_documents_and_duplicates_to_the_lib(self):
        # The user's decision of 2026-12-04: the designer copies preview.jsx as its model, so the boilerplate (pixel
        # units, finding or opening the source, closing a duplicate unsaved) lives once, in lib.jsxinc.
        scripts = os.path.join(PHOTOSHOP, "scripts")
        for name in ("preview.jsx", "export.jsx"):
            with open(os.path.join(scripts, name), encoding="utf-8") as f:
                text = f.read()
            for boilerplate in ("rulerUnits", "app.documents", "app.open", ".close("):
                self.assertNotIn(boilerplate, text, name)


def taste():
    front, body = front_and_body(os.path.join(ROOT, "skills", "designer-taste", "SKILL.md"))
    return top(front), body


class DesignerTasteTest(unittest.TestCase):
    """#193: the taste-notes protocol, what the designer reads first and writes after each pick."""

    def setUp(self):
        self.keys, self.body = taste()

    def section(self, heading):
        return self.body.split("\n## %s\n" % heading, 1)[1].split("\n## ", 1)[0]

    def test_the_loop_reads_and_records_taste_through_this_skill(self):
        self.assertEqual(self.keys["name"], "designer-taste")
        self.assertGreater(len(self.keys["description"]), 60)
        self.assertNotIn(": ", self.keys["description"])  # an unquoted `: ` would break the YAML
        method = loop()[1].split("\n## Method\n", 1)[1].split("\n## ", 1)[0]
        steps = re.split(r"(?m)^\d+\. ", method)[1:]
        for step in (steps[0], steps[-1]):  # read first, record last
            self.assertIn("`designer-taste`", step)

    def test_the_notes_live_in_the_synced_onedrive_folder(self):
        # Both PCs' designers read one file (#193, the user's decision of 2026-12-04). `memory: user` keeps a fixed
        # folder under ~/.claude that does not sync, so the designer agent sets no memory key (DesignerAgentTest).
        where = self.section("Where")
        self.assertIn(r"`$env:OneDrive\Claude\designer\taste.md`", where)
        self.assertIn("install.ps1", where)  # it creates the designer folder (#196)
        self.assertNotIn("memory", KEYS)

    def test_the_protocol_holds_each_rule(self):
        protocol = self.section("Protocol")
        for tokens in (
            ("dated", "reason"),  # the designer learns why, not only what
            ("rule", "only when", "recur"),  # one-off reactions don't harden into rules
            ("rejection", "avoid list"),
        ):
            self.assertEqual(len(bullets(protocol, *tokens)), 1, tokens)

    def test_the_template_keeps_rules_the_avoid_list_and_the_dated_log_apart(self):
        # The design critic reads the same file for the user's taste words and the avoid list (agents/design-critic.md).
        self.assertIn("`template.md`", self.section("Where"))  # a first note starts the file from the template
        with open(os.path.join(ROOT, "skills", "designer-taste", "template.md"), encoding="utf-8") as f:
            template = f.read()
        self.assertEqual(re.findall(r"(?m)^## (.+)$", template), ["Rules", "Avoid", "Log"])
        self.assertRegex(template, r"(?m)^### \d{4}-\d{2}-\d{2} ")  # each log entry opens with its date


APP_ICONS = os.path.join(ROOT, "skills", "designer-app-icons")


class DesignerAppIconsTest(unittest.TestCase):
    """#194: each platform's icon set, from one glyph and one background, checked before it reaches a build."""

    def setUp(self):
        front, self.body = front_and_body(os.path.join(APP_ICONS, "SKILL.md"))
        self.keys = top(front)

    def section(self, heading):
        return self.body.split("\n## %s\n" % heading, 1)[1].split("\n## ", 1)[0]

    def test_the_skill_resolves_by_the_name_the_loop_calls(self):
        self.assertEqual(self.keys["name"], "designer-app-icons")  # designer-loop's export step names it
        self.assertGreater(len(self.keys["description"]), 60)
        self.assertNotIn(": ", self.keys["description"])

    def test_each_platform_has_its_own_reference(self):
        # The spec's targets (#182): one reference per platform, read only for the platforms the user ships to.
        for platform in ("tauri", "electron", "windows", "android", "apple", "web"):
            self.assertIn("`platforms/%s.md`" % platform, self.section("Platforms"))
            self.assertTrue(os.path.isfile(os.path.join(APP_ICONS, "platforms", platform + ".md")), platform)

    def test_the_hard_rules_each_hold_their_rule(self):
        rules = self.section("Hard rules")
        for tokens in (
            ("paths", "check", "passed"),  # a broken icon never reaches a build
            ("app", "yes", "design/export/"),  # the export writes only in the design folder
        ):
            self.assertEqual(len(bullets(rules, *tokens)), 1, tokens)


if __name__ == "__main__":
    unittest.main()
