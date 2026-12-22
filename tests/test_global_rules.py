"""The user-level rules (global/CLAUDE.md, installed to ~/.claude/CLAUDE.md) and the adapted chief-of-staff skill.
The tests pin contracts: a section per decision, the names a rule must call by, the source the copy records, the budget.
Prose may change freely around the anchors."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES = os.path.join(ROOT, "global", "CLAUDE.md")
SKILL_DIR = os.path.join(ROOT, "skills", "chief-of-staff")
SKILL = os.path.join(SKILL_DIR, "SKILL.md")

# Every session in every project loads the rules file on every turn (about a thousand tokens at this size), and the
# lead loads the skill once a session. Growing past a budget means moving text out (rules into the skill, the skill
# into a file beside it that loads on demand), not raising the number.
RULES_BUDGET = 4096   # bytes, UTF-8 with LF line ends
SKILL_BUDGET = 7168

# The project's rules that redirect an ADR, the same in the skill and the manual. #174 item 2: CLAUDE.md first,
# AGENTS.md only without one, as roster-routing.md reads them.
# PR #183 review round 1: commas, as the skill's phrase sits inside a bracket already.
PROJECT_RULES = ("project's own CLAUDE.md, or its AGENTS.md where it has no CLAUDE.md, "
                 "or the doc its Domain docs entry points to")

SOURCE_COMMIT = "255351f"   # mattpocock/skills, skills/in-progress/chief-of-staff/SKILL.md
# The skills in mattpocock-skills@claude-plugins-official 1.3.1 (its plugin.json), the only names a /mattpocock-skills: call may use.
MATT_SKILLS = {
    "ask-matt", "diagnosing-bugs", "grill-with-docs", "triage", "improve-codebase-architecture",
    "setup-matt-pocock-skills", "tdd", "to-spec", "to-tickets", "wayfinder", "implement", "implement-spec",
    "prototype", "research", "domain-modeling", "codebase-design", "code-review", "pr", "retro", "wizard",
    "grill-me", "grilling", "handoff", "teach", "to-questionnaire", "wait-what", "writing-for-agents",
}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def sections(text):
    """Maps each `## ` heading to the text under it, up to the next `## ` heading. Headings inside a fenced block
    (a record template) belong to the section that holds the block."""
    out, name, fenced = {}, None, False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        if line.startswith("## ") and not fenced:
            name = line[3:].strip()
            out[name] = ""
        elif name is not None:
            out[name] += line + "\n"
    return out


def fenced_blocks(text):
    return re.findall(r"^```[a-z]*\n(.*?)^```", text, re.MULTILINE | re.DOTALL)


def lines_with(text, *words):
    return [l for l in text.splitlines() if all(w.lower() in l.lower() for w in words)]


def bold_bullet(case, text, head):
    """The one line of `text` that starts `- **<head>`, failing `case` unless exactly one does. A head may carry its
    closing `.**`, so no longer head starting with the same words matches."""
    found = [l for l in text.splitlines() if l.startswith("- **" + head)]
    case.assertEqual(len(found), 1, head)
    return found[0]


# Each spec decision (#75) and the tokens its section must carry. A token is a name or a quote, not prose.
RULE_ANCHORS = {
    "Scope": ["main session", "subagent", "brief", "re-delegate", "agent definition"],
    # #499 decision 11: the recurring-job and Git Bash lines moved to lead-sessions.md (LeadSessionsTest), and the
    # friction offer is pinned in SKILL_ANCHORS["After friction"].
    "The lead": [
        "chief-of-staff", "subagents", "context pointers", "outcome first", "trivial",
        "three to four", "background", "standing instruction", "When in doubt, don't spawn",
        "friction",
    ],
    # #499: every session, subagents included, reads the steps by a path, as a builder has no Skill tool.
    "Public writing": [
        "outside the repo", "the user's writing Project", "if any", "`~/.claude/skills/chief-of-staff/public-writing.md`",
        # PR #501 review: the moment to read it, before the text is written.
        "first read",
    ],
    "Plans": [
        # Matt Pocock's two plan lines, verbatim from aihero.dev/my-agents-md-file-for-building-plans-you-actually-read
        "- Make the plan extremely concise. Sacrifice grammar for the sake of concision.",
        "- At the end of each plan, give me a list of unresolved questions to answer, if any.",
    ],
    "GitHub": ["`gh`"],
    "Matt Pocock's skills": ["`code-review`", "/mattpocock-skills:code-review"],
    "Memory": ["Auto-memory", "preferences", "corrections", "wiki", "One fact, one place"],
}


SKILL_ANCHORS = {
    "Remember": [
        # #377: the wiki's commit steps ("no PR" among them) moved to lead-sessions.md, pinned in LeadSessionsTest;
        # #378: so did the notes' push with the pages.
        "Doofess/agent-wiki", "C:\\dev\\agent-wiki", "index.md", "named after its repo", "shared/",
        "one thing", "cite", "auto-memory", "Ingest", "Query", "Lint",
        "Write history, not the present", "Date every claim", "commit", "superseded",
    ],
    "Procedures": [
        "/mattpocock-skills:retro", "one in five", "went wrong", "/mattpocock-skills:to-spec",
        "/mattpocock-skills:to-tickets", "/mattpocock-skills:implement-spec", "GitHub Issues",
        # These turn model invocation off: the user types them, cued by the lead with the command and why now.
        "Type `/mattpocock-skills:", "why now", "Never recreate", "propose", "the user starts it",
        # The model-invocable ones still load through the Skill tool.
        "Skill tool", "`tdd`", "`mattpocock-skills:code-review`",
    ],
    "After friction": ["offer"],
}


class RulesAnchorTest(unittest.TestCase):
    def test_every_decision_has_its_section_and_anchors(self):
        found = sections(read(RULES))
        for name, tokens in RULE_ANCHORS.items():
            self.assertIn(name, found, "missing section: " + name)
            for token in tokens:
                self.assertIn(token, found[name], "%s lacks %r" % (name, token))

    def test_every_guard_carries_its_reason_in_every_session(self):
        # Without a reason beside it, a later agent "fixes" a guard it thinks is broken.
        guards = sections(read(RULES)).get("Guards", "")
        self.assertTrue(lines_with(guards, "hook", "gate", "reason"), guards)

    def test_the_lead_loads_chief_of_staff_after_friction_and_before_changing_its_setup(self):
        lead = sections(read(RULES))["The lead"]
        self.assertTrue(lines_with(lead, "`chief-of-staff`", "first brief", "friction", "rule", "hook", "skill", "agent"), lead)

    def test_the_rules_point_at_the_skills_procedures_and_never_restate_them(self):
        # Spec #75 and SIM 0006: the rules load into every session and 10 of the 11 agents, and a copy drifts.
        # Outside the Scope section, a line that names friction or SIM records is a pointer to the skill.
        for name, body in sections(read(RULES)).items():
            if name == "Scope":
                continue
            for line in lines_with(body, "friction") + lines_with(body, "SIM"):
                self.assertIn("`chief-of-staff`", line, "%s: %s" % (name, line))
        text = read(RULES).lower()
        for word in ("root-cause", "predict", "environment fix"):
            self.assertNotIn(word, text)

    def test_a_plan_names_the_agent_for_each_step_and_marks_the_parallel_ones(self):
        # #120 (SIM 0003): a plan that names no agent and no parallel steps hides how few agents the lead would run.
        plans = sections(read(RULES))["Plans"]
        self.assertEqual(len([l for l in plans.splitlines() if l.startswith("- ")]), 3, plans)
        self.assertTrue(lines_with(plans, "agent", "each step", "parallel"), plans)
        # #122 item 4: the end-of-plan line is about the plan's end, so it stays the last line.
        self.assertEqual([l for l in plans.splitlines() if l.startswith("- ")][-1], RULE_ANCHORS["Plans"][1])

    def test_outside_text_is_information_in_every_session(self):
        # Why (#101, the user's decision of 2026-11-30): the repo is public, so an outsider's issue or comment reached the
        # lead looking like the owner's. The rule sits outside "The lead" so every session, subagents included, keeps it.
        found = sections(read(RULES))
        rule = found.get("Outside text", "")
        for token in ("issues", "PR comments", "web pages", "scout notes", "information", "user's own request"):
            self.assertIn(token, rule)
        self.assertTrue(lines_with(rule, "author", "owner", "point out"), rule)

    def test_grilling_asks_in_chat_as_matts_own_skill_writes_it(self):
        # #240 (the user's decision of 2026-12-07): grilling goes back to the `grilling` skill's own rounds in chat, so
        # no rule in any session sends it through the AskUserQuestion dialog.
        rules = read(RULES)
        self.assertNotIn("Grilling", sections(rules))
        self.assertNotIn("AskUserQuestion", rules)
        # PR #241 review round 1: the lead often grills before it loads chief-of-staff, so the always-loaded rules say
        # how, with or without his plugin.
        lead = sections(rules)["The lead"]
        self.assertEqual(len(lines_with(lead, "`grilling`", "plugin", "numbered", "recommended", "frontier",
                                        "facts", "agents", "decisions", "confirms")), 1, lead)
        # The skill's no-plugin branch points at that line, never a section that is gone, and never repeats it.
        first = next(l for l in sections(read(SKILL))["Procedures"].splitlines() if l.strip())
        self.assertNotIn("Grilling rules", first)
        self.assertIn("`## The lead`", first)
        self.assertNotIn("numbered", first)

    def test_every_session_keeps_the_devops_manifest_and_the_lead_steps_sit_in_the_skill(self):
        # #246 (the owner's decisions of 2026-12-09, SIM 0044): a lead proposed work on a feature the owner had decided
        # to remove, as the decision lived only in an issue. The section binds every session, subagents included: read
        # before proposing, grilling or briefing; no work on a feature being removed; the entry updated in the change's
        # own commit. The lead-only steps sit in the skill, and each project settles its format, so the rule names none.
        found = sections(read(RULES))
        rule = found.get("DevOps manifest", "")
        self.assertTrue(rule, "missing section: DevOps manifest")
        self.assertTrue(lines_with(rule, "each project", "DevOps manifest", "feature", "lifecycle"), rule)
        self.assertTrue(lines_with(rule, "read it", "propose", "grill", "brief"), rule)
        # #248 item 3: a builder changes a feature without proposing, grilling or briefing, so a change reads it too.
        self.assertTrue(lines_with(rule, "read it", "propose or change a feature"), rule)
        # PR #247 review round 1: the removal itself is work on a feature being removed, so it stays allowed; and the
        # file name is the project's, so its CLAUDE.md (or AGENTS.md without one) names the path every session reads.
        self.assertTrue(lines_with(rule, "being removed", "only the removal"), rule)
        # Round 2, the owner's decisions: no precedence between the two files, as a CLAUDE.md may only import
        # AGENTS.md; a removed feature takes no work and points at what replaces it; and only a change to what an
        # entry records updates it, so a bug fix or a refactor that alters none of it needs no update.
        self.assertTrue(lines_with(rule, "path", "CLAUDE.md or AGENTS.md names"), rule)
        self.assertNotIn("where it has no", rule)
        self.assertTrue(lines_with(rule, "marked removed", "what replaces it"), rule)
        # #252 decision 2: the user may still bring a removed feature back, through a new spec.
        # PR #253 review round 2: through a spec, so the bring-back takes the manifest's own steps.
        self.assertTrue(lines_with(rule, "marked removed",
                                   "propose none unless the user decides to bring it back through a spec"),
                        rule)
        # Round 3: the list of what an entry records agrees with the glossary's.
        self.assertTrue(lines_with(rule, "what its entry records", "where it was decided", "same commit"), rule)
        # PR #251 review round 1, the owner's decision: the spec pointer is a field of the entry, as in the glossary,
        # and a feature a spec is changing takes no proposal that conflicts with that spec. #252 decision 3: every entry
        # a spec touches carries its pointer, being built, changed or being removed, so the clause covers them all.
        # Spec #500: the list names only what an entry still records, `needs` dropped.
        self.assertTrue(lines_with(rule, "what its entry records", "(status, any spec tied to it, owning area, what it "
                                         "does, where it was decided, what replaces it)"), rule)
        self.assertTrue(lines_with(rule, "tied to a spec", "read that spec first", "nothing that conflicts with it"),
                        rule)
        self.assertNotIn("being changed", rule)
        self.assertTrue(lines_with(rule, "`chief-of-staff`"), rule)
        for word in (r"\bschema\b", r"\bCI\b", r"\.ya?ml\b", r"\.json\b"):
            self.assertNotRegex(rule, word)
        # PR #251 review round 2: the lead names the skill's one exception, the manifest-only pull request, so
        # "delegate all building" does not contradict the skill. #252 item 9: as an exception to delegating, never a
        # trivial thing, so the lead keeps the skill's worktree and review.
        lead = found["The lead"]
        line = lines_with(lead, "manifest")
        self.assertEqual(len(line), 1, lead)
        self.assertIn("Delegate all building to fresh subagents, except a manifest-only pull request", line[0])
        self.assertIn("`chief-of-staff`", line[0])
        self.assertNotIn("manifest", line[0].split("trivial", 1)[1])

    def test_the_scope_comes_first_so_a_subagent_reads_it_before_the_lead_rules(self):
        names = list(sections(read(RULES)))
        self.assertEqual(names[0], "Scope")
        self.assertIn("The lead", names)

    def test_the_lead_is_a_session_started_by_lead_or_a_plain_one_in_a_project_without_a_lead_agent(self):
        # #203 (the user's line of 2026-12-04): a `claude --agent` session (the designer) is a main session, so the
        # main-session rule alone would make it the lead and it would delegate everything. #295 (spec #285, C1): a
        # project's lead is its lead agent, which `lead` starts with `--agent`, so the rule keys on `lead`, and any
        # other `--agent` session stays out.
        scope = sections(read(RULES))["Scope"]
        self.assertTrue(lines_with(scope, "`## The lead`", "started by `lead`", "plain main session",
                                   "without a lead agent"), scope)
        self.assertTrue(lines_with(scope, "`--agent`", "not the lead", "agent definition"), scope)

    def test_a_plain_session_in_a_lead_agents_project_does_the_ask_itself_and_points_lead_work_at_lead(self):
        # #295 (spec #285, C3 and story 46): a project has a lead agent when its top level holds the two files the
        # `lead` launcher (#293) looks for; a plain session there has none of the lead's toolset, so it runs no roster.
        scope = sections(read(RULES))["Scope"]
        self.assertTrue(lines_with(scope, "top level", "`.claude/<name>-settings.json`", "`.claude/agents/<name>.md`"),
                        scope)
        self.assertTrue(lines_with(scope, "plain", "no roster", "`lead`"), scope)

    def test_the_lead_rules_bind_lead_sessions_and_every_session_there_keeps_the_main_checkout_clean(self):
        # #377 (spec #361, "Scope"; ADR 0005): several lead sessions run in one project's main checkout at once, so the
        # lead rules name them by the glossary's term, and every session of a lead agent's project, a plain one or a
        # subagent too, leaves that checkout on its branch and clean for the others' pulls and installs.
        scope = sections(read(RULES))["Scope"]
        self.assertTrue(lines_with(scope, "`## The lead`", "lead sessions", "started by `lead`"), scope)
        self.assertTrue(lines_with(scope, "project with one", "every session", "main checkout clean"), scope)


def frontmatter(text):
    """The `key: value` lines between the opening and closing `---`. Skill frontmatter here is flat, one line per key."""
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return None
    out = {}
    for line in lines[1:lines.index("---", 1)]:
        key, sep, value = line.partition(":")
        if sep:
            out[key.strip()] = value.strip()
    return out


def public_writing():
    return read(os.path.join(SKILL_DIR, "public-writing.md"))


def lead_sessions():
    """lead-sessions.md beside the skill, by section: one per topic, so later tickets add to their own."""
    return sections(read(os.path.join(SKILL_DIR, "lead-sessions.md")))


def skill_texts():
    for dirpath, _, files in os.walk(SKILL_DIR):
        for name in files:
            yield os.path.join(dirpath, name), read(os.path.join(dirpath, name))


class BudgetTest(unittest.TestCase):
    def test_the_rules_file_stays_under_its_budget(self):
        self.assertLessEqual(len(read(RULES).encode("utf-8")), RULES_BUDGET)

    def test_the_skill_stays_under_its_budget(self):
        self.assertLessEqual(len(read(SKILL).encode("utf-8")), SKILL_BUDGET)


class SkillCopyTest(unittest.TestCase):
    def test_the_frontmatter_names_the_folder_and_the_model_may_invoke_it(self):
        meta = frontmatter(read(SKILL))
        self.assertIsNotNone(meta, "SKILL.md must open with a --- frontmatter block")
        self.assertEqual(meta.get("name"), "chief-of-staff")
        self.assertTrue(meta.get("description"))
        self.assertLessEqual(len(meta["description"]), 1024)
        # The lead loads it with the Skill tool, which refuses a skill that turns model invocation off.
        self.assertNotIn("disable-model-invocation", meta)
        self.assertNotEqual(meta.get("user-invocable"), "false")

    def test_the_copy_records_its_source_and_licence(self):
        text = read(SKILL)
        self.assertIn("mattpocock/skills@" + SOURCE_COMMIT, text)
        self.assertIn("MIT", text)
        licence = read(os.path.join(SKILL_DIR, "LICENSE"))
        self.assertIn("MIT License", licence)
        self.assertIn("Copyright (c) 2026 Matt Pocock", licence)

    def test_no_file_reaches_a_sibling_skill_by_a_relative_path(self):
        # Matt's copy read ../retro/SKILL.md and the like: those siblings don't exist beside ~/.claude/skills/chief-of-staff.
        for path, text in skill_texts():
            self.assertNotIn("../", text, path)
            self.assertNotIn("..\\", text, path)

    def test_the_skill_carries_the_wiki_and_the_procedures(self):
        found = sections(read(SKILL))
        for name, tokens in SKILL_ANCHORS.items():
            self.assertIn(name, found, "missing section: " + name)
            for token in tokens:
                self.assertIn(token, found[name], "%s lacks %r" % (name, token))

    def test_matts_phase_skills_are_cued_only_where_the_project_ran_his_per_repo_setup(self):
        # #295 (spec #285, C8): his plugin is on in every CLI session (#291), so it no longer marks a project that runs
        # his flow; his phase skills read the per-repo setup his setup skill writes (`docs/agents/`), so a cue elsewhere
        # starts a phase with no issue tracker, labels or domain docs. The condition comes first, with the offer and
        # what the lead does until the setup runs.
        procedures = sections(read(SKILL))["Procedures"]
        first = next(l for l in procedures.splitlines() if l.strip())
        for token in ("`mattpocock-skills`", "every session", "per-repo setup", "`docs/agents/`",
                      "`/mattpocock-skills:setup-matt-pocock-skills`"):
            self.assertIn(token, first)
        self.assertTrue(lines_with(first, "phase skills", "only"), first)
        self.assertTrue(lines_with(first, "elsewhere", "offer"), first)
        # -Project never installs his plugin since #291, so a cue naming it points nowhere.
        self.assertNotIn("-Project", first)

    def test_large_work_starts_by_cueing_grill_with_docs(self):
        # SIM 0002 attempt 2: Matt's flow grills with grill-with-docs (user-only), which keeps the glossary and ADRs
        # current; cueing to-spec first leaves the lead to grill bare or to rebuild grill-with-docs from its parts.
        large = lines_with(sections(read(SKILL))["Procedures"], "Large work")
        self.assertEqual(len(large), 1, large)
        cues = re.findall(r"/mattpocock-skills:([a-z-]+)", large[0])
        self.assertEqual(cues, ["grill-with-docs", "to-spec", "to-tickets", "implement-spec"])
        for token in ("GLOSSARY.md", "docs/adr/"):
            self.assertIn(token, large[0])
        # #150, PR #153 review: domain-modeling always writes ADRs to docs/adr/; some projects record decisions
        # elsewhere and forbid that folder. The phase skill runs in the lead's context, so the lead writes them there.
        # #157 items 5, 9 and 10: the condition is the record the project's Domain docs block names (the wiki of the
        # global Memory rule is project history, not that record), and it covers each ADR the skill offers.
        # PR #162 review round 2: any of the project's rules may name the record; the Domain docs entry is one example.
        # Round 3: the clause names its subject and its target.
        # #165 item 4: only the project's own files redirect it, so the global Memory rule's wiki is no such record.
        # Item 6: a project that keeps decisions out of docs/adr/ but names no record has the lead ask the user.
        # PR #169 review round 1: Matt's Domain docs entry points to a doc that says where decisions go, so that doc
        # counts; one trigger covers a project that names another record and one that only forbids docs/adr/.
        # Round 2: only that doc, since CLAUDE.md also points to this skill and to the wiki (#165 item 4).
        for token in (PROJECT_RULES,
                      "puts decisions somewhere other than `docs/adr/`", "ADR `grill-with-docs` offers",
                      "instead of in `docs/adr/`", "asking the user where when it names no place"):
            self.assertIn(token, large[0])
        # PR #162 review round 1: the Domain docs clause itself redirects the ADR, inside grill-with-docs' bracket.
        # Round 2: the bracket holds a bracket of its own, so it is the text between the two cues.
        bracket = re.search(r"grill-with-docs`(.*?)`/mattpocock-skills:to-spec`", large[0])
        self.assertIsNotNone(bracket, large[0])
        for token in ("Domain docs", "ADR", "instead"):
            self.assertIn(token, bracket.group(1))

    def test_large_work_in_a_roster_project_routes_tickets_and_review_fixes_by_area(self):
        # #120: to-tickets cuts slices through every layer and implement-spec sends every code-review fix to one
        # implementer, so neither fits builders that each own an area. Only a project with a roster takes this branch, so
        # it sits in a file beside the skill, behind a pointer under Large work. SIM 0002: the user starts each phase skill.
        procedures = sections(read(SKILL))["Procedures"]
        self.assertEqual(len(lines_with(procedures, "**Large work**", "roster", "`roster-routing.md`")), 1, procedures)
        # PR #183 review round 3: the step check runs before every brief to a builder, large work or not, so a pointer
        # of its own sends the lead there.
        self.assertEqual(len(lines_with(procedures, "roster", "before every brief to a builder",
                                        "`roster-routing.md`", "step check")), 1, procedures)
        text = read(os.path.join(SKILL_DIR, "roster-routing.md"))
        self.assertTrue(lines_with(text, "`to-tickets`", "routing rule", "before the user approves"), text)
        self.assertTrue(lines_with(text, "each ticket", "builder whose area"), text)
        # PR #121 review: a builder has no Skill call for tdd (docs-writer has neither), so its own loop does those steps.
        self.assertTrue(lines_with(text, "builder whose area", "ticket loop", "stands in"), text)
        # #150: a project's builder files may lack the base check or the tip merge; the owner ruled they must carry
        # both, so before the run the lead checks the builders the tickets route to and offers a fix for a lacking one,
        # in a bullet of its own (PR #153 review round 3), above the implement-spec bullet, which keeps the
        # implementer's steps, `tdd` among them.
        bullets = [l for l in text.splitlines() if l.startswith("- **")]
        before = [i for i, l in enumerate(bullets) if l.startswith("- **Before the user runs `implement-spec`**")]
        during = [i for i, l in enumerate(bullets) if l.startswith("- **When the user runs `implement-spec`**")]
        self.assertEqual((len(before), len(during)), (1, 1), text)
        self.assertEqual(before[0] + 1, during[0], text)
        # #157: the check covers the builders the tickets route to (item 12), says what each step does, a merge of the
        # tip (item 1), and offers the fix by SKILL.md's After friction (items 4 and 7), holding the run until the fix
        # is on the branch the lead's checkout runs, where the run's agents come from (item 8).
        # PR #162 review round 1: the tip is brought in, a rebase too (item 1); the reason names no one repo's role;
        # the fix is offered as a SIM attempt. Round 2: by sim-records.md, which holds the offer and the record; until
        # the fix is on the lead's checkout's branch, the cue waits and that builder gets no ticket (the builder fixing
        # its file still runs); if the user declines, the missing step goes in that builder's brief. Round 3: the tip is
        # the integration branch's, and the held builder still takes the ticket that fixes its own file.
        # #165, phrases rather than bare tokens (item 2): a decline lifts the hold (item 3); "no other ticket" governed
        # no dispatch (item 7).
        def sentence(block, phrase):
            found = [s for s in re.split(r"(?<=\.)\s+", block) if phrase in s]
            self.assertEqual(len(found), 1, block)
            return found[0]

        self.assertIn("each builder they route to", bullets[before[0]])
        for phrase in ("on your checkout's branch", "or the user declines it"):
            self.assertIn(phrase, sentence(bullets[before[0]], "hold the cue"))
        for word in ("merger", "dispatch no builder", "no other ticket", "review fix"):
            self.assertNotIn(word, bullets[before[0]])
        # PR #169 review round 2: one step check, in a paragraph of its own that both bullets use. Before every brief to
        # a builder, a review fix or a SIM fix to another builder's file too (#165 item 1), the lead checks its agent
        # file in the checkout agents load from; each missing step goes into that brief, its own fix's brief included
        # (#165 items 3 and 5), and its fix is offered once as a SIM attempt. A builder spawned before the fix landed
        # may run its old file, so its resumes carry the step too.
        check = [l for l in text.splitlines() if l.startswith("**Step check.**")]
        self.assertEqual(len(check), 1, text)
        self.assertIn("step check", bullets[before[0]])
        for phrase in ("start on the integration branch (base check)",
                       "bring in the integration branch's tip last (tip merge)"):
            self.assertIn(phrase, sentence(check[0], "no branch is integrated stale"))
        # #174 items 3 and 4, owner's decision on PR #183: no window. The file is checked before every brief, before
        # the run (its own fix's brief) and after it (a fresh builder after a failed post-install live check), so a
        # change to it is seen at the next one. Round 2: no qualifier, as one naming the run left out the briefs before.
        self.assertTrue(sentence(check[0], "Before every brief to a builder").startswith(
            "Before every brief to a builder, check its agent file in your checkout"), check[0])
        for phrase in ("the base check and the tip merge", "a review fix", "a SIM fix to another builder's file"):
            self.assertIn(phrase, sentence(check[0], "Before every brief to a builder"))
        for window in ("end of the `implement-spec` run", "run or after it"):
            self.assertNotIn(window, check[0])
        # #174 item 1: the step goes into the brief on the check's result alone, so a decline, which lifts only the
        # hold on the cue (above), leaves it in every brief.
        self.assertIn("Write each missing step into that brief, the brief for its own fix included.", check[0])
        # PR #183 review round 1: a later session (after /clear, on the other PC) learns of a decline where
        # sim-records.md writes it, so it offers no declined fix again.
        # Round 2: with a check before every brief, an accepted fix not yet landed would be offered again too, so an
        # attempt counts as a decline does, matched on the file and the step, as a later session words it anew.
        # Round 3: only a `current` attempt counts, so a regression after a removed or revised one is offered again,
        # and the match names the project, as `sim/` is one store for every project.
        for phrase in ("SIM attempt", "`sim-records.md`", "a `current` attempt", "`## Declined offers`",
                       "that step in that builder's agent file in this project", "whatever their wording"):
            self.assertIn(phrase, sentence(check[0], "step's fix"))
        self.assertIn("- status: current", read(os.path.join(SKILL_DIR, "sim-records.md")))
        self.assertIn("`## Declined offers`", read(os.path.join(SKILL_DIR, "sim-records.md")))
        # Round 3: the resume rule is its own sentence, outside the "until" scope, for the case it is for.
        self.assertIn("its resumes carry the step even after the fix lands",
                      sentence(check[0], "spawned before the fix landed"))
        self.assertTrue(os.path.isfile(os.path.join(SKILL_DIR, "sim-records.md")))
        # The implement-spec bullet's list uses the step check's names.
        for name in ("base check", "tip merge"):
            self.assertIn(name, bullets[during[0]])
        self.assertIn("`tdd`", bullets[during[0]])
        # #347 (the owner's Q146): its review of the integration tip is the spec PR's one review round, both reviews
        # through `pre-merge-review`'s steps, its fixes recorded as fixes of that commit and nothing reviewed again.
        for phrase in ("the pull request's one review round", "the `pre-merge-review` skill's steps",
                       "the integration tip", "fixes of that reviewed commit", "no second review at the merge"):
            self.assertIn(phrase, sentence(bullets[during[0]], "one review round"))
        # PR #121 review (SIM 0006): Matt's steps renumber, so the step is named by what it does, never by its number.
        self.assertNotRegex(text, r"(?i)\bsteps? \d", text)
        sentences = [s for line in text.splitlines() for s in re.split(r"(?<=\.)\s+", line)]
        # #131 item 1: where the project's rules resume builders for review fixes, each finding goes back to the
        # builder of the ticket whose change it touches, resumed; the per-area split is only for a project without.
        fixes = [s for s in sentences if "`/mattpocock-skills:code-review`" in s]
        self.assertEqual(len(fixes), 1, text)
        resumed, per_area, _ = fixes[0].partition("one builder per area")
        self.assertTrue(per_area, fixes[0])
        for token in ("one implementer", "ticket whose change it touches", "resumed"):
            self.assertIn(token, resumed)
        # PR #121 review round 2 and #122 item 3: the skill is global, so a file no builder owns goes where the project's
        # roster says. PR #123 review: where the roster says nothing of a file (a CI file), the finding goes back to the
        # lead. Round 3: a glossary or licence change goes to the user whatever the roster says, in a clause of its own.
        self.assertTrue(lines_with(text, "no builder", "where the project's roster"), text)
        fallback = [s for s in sentences if "says nothing" in s]
        self.assertEqual(len(fallback), 1, text)
        self.assertIn("the lead", fallback[0])
        self.assertNotIn("glossary", fallback[0])
        user = [s for s in sentences if "glossary" in s and "licence" in s]
        self.assertEqual(len(user), 1, text)
        for token in ("the user", "whatever the roster says"):
            self.assertIn(token, user[0])
        # Matt's setup writes the Agent skills block to CLAUDE.md or, without one, AGENTS.md.
        self.assertTrue(lines_with(text, "routing rule", "`CLAUDE.md`", "`AGENTS.md`"), text)
        for line in lines_with(text, "`to-tickets`") + lines_with(text, "`implement-spec`"):
            self.assertIn("the user", line)

    def test_every_builder_brief_says_to_change_files_with_edit_or_write(self):
        # #270 (SIM 0033 attempt 5): the agent-file line lost to the bypass-mode note, so the rule rides in every brief
        # to a builder, next to the task, from the step check the lead runs before each one.
        text = read(os.path.join(SKILL_DIR, "roster-routing.md"))
        check = [l for l in text.splitlines() if l.startswith("**Step check.**")]
        self.assertEqual(len(check), 1, text)
        rule = [s for s in re.split(r"(?<=\.)\s+", check[0]) if "Edit or Write" in s]
        self.assertEqual(len(rule), 1, check[0])
        self.assertIn("every brief to a builder", rule[0].lower())
        # PR #271 review rounds 1 and 2: the rule covers hand-written text, so a builder's own exceptions (a generated
        # file from its tool, a tracked delete or rename through git rm or git mv) still stand.
        self.assertIn("hand-written text with Edit or Write", rule[0])

    def test_the_lead_steers_the_devops_manifest_from_a_file_beside_the_skill(self):
        # #246 item 3 (the owner's decision of 2026-12-09): the lead's steering of `to-spec` and `to-tickets`, the slice
        # end and the offer to a project without one sit in devops-manifest.md, behind one pointer under Procedures. A
        # project without a roster takes them too, so they stay out of roster-routing.md.
        procedures = sections(read(SKILL))["Procedures"]
        pointer = lines_with(procedures, "`devops-manifest.md`")
        self.assertEqual(len(pointer), 1, procedures)
        # PR #247 review round 3: the pointer reaches the file's other branches too, a feature decided without a slice
        # and a dropped or reversed slice.
        # PR #253 review round 3: and the clash check again before a manifest-only pull request merges.
        for token in ("`to-spec`", "`to-tickets`", "without one", "without a slice", "dropped or reversed",
                      "before opening or merging a manifest-only pull request"):
            self.assertIn(token, pointer[0])
        self.assertNotIn("manifest", read(os.path.join(SKILL_DIR, "roster-routing.md")).lower())
        text = read(os.path.join(SKILL_DIR, "devops-manifest.md"))

        def bullet(head):
            # #252: one bullet per branch the pointer names, plus the steps every manifest-only pull request shares.
            return bold_bullet(self, text, head)

        spec = bullet("When the user runs `to-spec`")
        self.assertIn("adds, changes or removes", spec)
        # PR #247 review round 1, the owner's decision: a spec's decision reaches the default branch ahead of its slice,
        # in a manifest-only pull request, so no session reads a feature being removed as shipped meanwhile.
        # Round 2, the owner's decisions: the pull request merges before the slice's integration branch is cut, so its
        # builders read it. #248 item 4 revises round 2: a changed feature keeps its status, so main never shows a
        # working one as unbuilt. #252 decision 3: every entry the spec touches carries its pointer.
        for phrase in ("manifest-only pull request", "adds (new or planned)", "as being removed",
                       "leaves each it changes at its status", "gives every one the spec's pointer (\"#N\")",
                       "before the spec's integration branch is cut"):
            self.assertIn(phrase, spec)
        # Round 2, #252 decision 1: a feature brought back is being built again; one being removed carries its removal
        # spec's pointer, so only a removed one is brought back.
        self.assertIn("or brings back (removed) as being built", spec)
        # #252 decision 1: one spec per entry at a time. A clash goes to the user before the pull request opens, and
        # the user drops or finishes the other spec; an open manifest-only pull request counts, as main lacks it yet.
        for phrase in ("one spec at a time", "run the clash check",
                       # PR #253 review round 2: an open manifest-only pull request is found by its title.
                       # Round 3: a title search matches the word anywhere and returns 30 at most, so the titles are
                       # filtered by their start.
                       "`gh pr list --state open --limit 500 --json number,title`",
                       "keeping the titles that start with \"Manifest:\", then each one's diff",
                       "another spec's pointer, on the fetched default branch",
                       "manifest-only pull request still open", "Raise a pointer clash with the user",
                       "drops or finishes that spec first",
                       # PR #253 review round 1: a feature decided without a slice has no pointer, so the open pull
                       # request that carries it, a spec's or its own, holds it, or a second spec could add it twice.
                       "a feature decided without a slice (below), held",
                       "held by the open manifest-only pull request that carries it until that one merges",
                       "wait for that merge or raise the clash"):
            self.assertIn(phrase, spec)
        # #252 decision 4: such a feature rides in the next spec's pull request, its own only with no spec near.
        unsliced = bullet("When a feature is decided without a slice")
        for phrase in ("as planned, with no pointer", "in the next spec's manifest-only pull request",
                       "it gets one of its own", "held up",
                       # PR #253 review round 3: never carried by two pull requests at once.
                       "taken out of the held one"):
            self.assertIn(phrase, unsliced)
        # Round 2: a dropped or reversed slice moves its entries back. PR #251 review round 1: only before it lands.
        dropped = bullet("When a slice is dropped, or its decision reversed, before it lands")
        for phrase in ("if its manifest-only pull request is still open, close it unmerged",
                       "moves each of the slice's entries back to its earlier status", "clears the slice's pointers",
                       # #252: a feature decided without a slice that rode along was never the slice's.
                       "rode along stays planned", "in a pull request of its own if the closed one carried it",
                       "A reversal after the slice lands is a new spec",
                       # #248 item 2: an entry the slice added as new has no earlier status; the user picks.
                       "added as new", "ask the user", "delete it", "the spec issue keeps its history",
                       "mark it planned"):
            self.assertIn(phrase, dropped)
        # #248 item 1: the lead opens these pull requests itself, a named exception to delegating all building.
        # PR #251 review round 1: it adds, edits or deletes entries, from a worktree of its own off the default branch,
        # as its checkout may hold the integration branch and a merger.
        each = bullet("Each manifest-only pull request")
        for phrase in ("open it yourself", "exception", "\"delegate all building\"",
                       "adds, edits or deletes entries", "worktree of your own", "default branch",
                       # Round 2: the command that bases it on the default branch, and its removal after the merge.
                       "`git worktree add -b <branch> <path> origin/<default branch>`", "`git fetch`",
                       # #252 item 8: the worktree's place, and the lead works from it.
                       # PR #253 review round 1: in an ignored folder, or outside, so the checkout a merger may be
                       # running in shows no untracked worktree.
                       "`<path>` in a folder the project's git ignores (`.claude/worktrees/` where ignored)",
                       "or outside the checkout, so the checkout stays clean",
                       "Edit, commit and open it from that worktree",
                       # PR #253 review round 2: the title the clash check searches for, and the check again before
                       # the merge, as another session's may have opened or merged meanwhile.
                       "with a title starting \"Manifest:\"",
                       "Just before merging it, run the clash check again on its features, its own pull request aside",
                       "on a clash, stop and raise it with the user",
                       "`pre-merge-review`",
                       # Round 3: the merge needs the worktree left first, and a squash leaves the branch unmerged.
                       "leave that worktree before merging",
                       "remove the worktree and delete its branch with `git branch -D`"):
            self.assertIn(phrase, each)
        # Round 2: only a ticket whose change alters what an entry records carries the criterion, so an early ticket of
        # a removal slice, which moves no status, carries none.
        tickets = bullet("When the user runs `to-tickets`")
        for phrase in ("\"update the manifest entry\"", "criterion", "alters what an entry records"):
            self.assertIn(phrase, tickets)
        self.assertNotIn("adds, changes or removes", tickets)
        # PR #247 review round 3: "removed" alone matches inside "being removed", so the moves are pinned whole.
        # PR #251 review round 1: only the two statuses the slice set move on, never a planned entry beside them.
        self.assertIn("marked being built to shipped and each it marked being removed to removed", tickets)
        self.assertIn("slice's last ticket", tickets)
        # #252: a feature brought back no longer points at a replacement once it ships.
        self.assertIn("drops the replacement named on each entry the slice brought back", tickets)
        # #248 item 4: the pointers clear when the slice lands, on the default branch's current manifest. #252 item 5:
        # the fetch and merge are its builder's step.
        self.assertIn("its builder, after a `git fetch`, merges in `origin/<default branch>`", tickets)
        self.assertIn("clears this spec's pointers", tickets)
        offer = lines_with(text, "without one", "offer")
        self.assertEqual(len(offer), 1, text)
        # Item 1: format-neutral; the project settles its format, so the file names none.
        self.assertIn("industry-standard format the project settles by research", offer[0])
        # PR #251 review round 1: the spec pointer is a field of its own, as in the glossary.
        self.assertIn("(planned, being built, shipped, being removed, removed), any spec tied to it, its owning area",
                      offer[0])
        # #248 item 8: the format research is no ticket, and the build spans areas, so the lead settles the format
        # first and the build is cut into tickets by the project's routing. PR #251 review round 1: one ticket creates
        # the file no builder owns, and each area's ticket is blocked by it.
        # Round 2: a chain, not a fan-out, so no two tickets edit the one file at once; its last ticket carries the
        # end-to-end check.
        for phrase in ("settle that format first", "filed in the wiki", "project's own routing", "chain of tickets",
                       "a first ticket creates the file", "one ticket per area", "\"Blocked by\" the one before",
                       "The chain's last ticket carries the end-to-end check", "every feature has an entry",
                       # PR #253 review round 2: no entry being built or removed lacks a pointer, so the clash check
                       # sees every one, and only a removed feature is brought back.
                       "Each entry the fill writes as being built or being removed carries the pointer",
                       "pointer (\"#N\") of the spec or issue that decided it",
                       # PR #253 review round 3: such a pointer has no slice end to clear it, unless a spec takes it.
                       "where no slice's last ticket moves it on, move it on and clear the pointer",
                       "in a manifest-only pull request when that work lands"):
            self.assertIn(phrase, offer[0])
        self.assertNotIn("a ticket of its own", offer[0])
        # PR #247 review round 1, the owner's decisions: the creating ticket writes the path where the global rule looks,
        # and the route, as no builder owns the file: each entry goes with the change that needs it.
        for phrase in ("path", "`## DevOps manifest`", "route", "goes with the change that needs it",
                       "any builder edits its own feature's entry"):
            self.assertIn(phrase, offer[0])
        # #274 (wiki SIM 0049; the owner's decisions 8 to 11 of 2026-12-10): a decision filed only in the issue tracker
        # is an answer too, so the offer waits on a search of the tracker the project names, all states, 200 deep.
        for phrase in ("the issue tracker the project's `docs/agents/issue-tracker.md` names",
                       "`gh issue list --state all --search manifest --limit 200`",
                       "with no tracker named, the wiki check alone decides",
                       # Decision 9: only a decision by the repo's own people is an answer; a proposal is cited.
                       "a decision (accepted, declined or built) by OWNER, MEMBER or COLLABORATOR",
                       "an open proposal: cite it in the offer",
                       # Decision 10: filed in the wiki, then its state decides what follows.
                       "file it in the wiki, then follow that decision's state", "make no offer",
                       "no new chain of tickets where it already has tickets or has landed"):
            self.assertIn(phrase, offer[0])
        for word in (r"\bschema\b", r"\bCI\b", r"\.ya?ml\b", r"\.json\b"):
            self.assertNotRegex(text, word)

    def test_a_case_pass_settles_a_rule_changes_open_cases_before_its_brief(self):
        # #255 (the owner's decision of 2026-12-09, SIM 0016 attempt 5): three prose PRs each took four review rounds
        # on design gaps, while a brief that had the hard cases checked first drew five nits. The pointer names the
        # triggers; the step sits in case-pass.md beside the skill.
        procedures = sections(read(SKILL))["Procedures"]
        pointer = lines_with(procedures, "`case-pass.md`")
        self.assertEqual(len(pointer), 1, procedures)
        # PR #257 review round 1: the first brief, as the file says; hooks too, as the global rules load the skill
        # before a hook change.
        # Round 2: large work runs it after the grilling and before `to-spec`, so the spec carries the answers, and the
        # Large work sequence names it.
        for token in ("before the first brief", "`to-spec`", "rule", "hook", "skill", "agent"):
            self.assertIn(token, pointer[0])
        large = lines_with(procedures, "**Large work**")
        self.assertIn("case pass", large[0])
        text = read(os.path.join(SKILL_DIR, "case-pass.md"))

        def bullet(head):
            return bold_bullet(self, text, head + ".**")

        # When it applies, so a one-line fix doesn't pay for it. Round 2: a SIM attempt is a rule change too.
        when = bullet("When")
        # Round 3: with the same skips as any other change.
        for token in ("one-line", "`to-spec`", "the spec carries the answers", "hook", "a SIM attempt included",
                      "Skip it, SIM attempt or not, only for"):
            self.assertIn(token, when)
        # #275 (the owner's decisions 12 to 14, SIM 0016 attempt 6): a skipped new rule line clashed with every builder
        # file. A one-line change to what agents do, a new clause or a deleted line included, takes at least the clash
        # question; only wording that keeps behaviour the same skips, beside a review fix, which the review governs.
        for token in ("one-line change to what agents do", "a new line or a new clause in an old one",
                      "at least the pass's clash question", "deleting a rule line", '"what leans on this line?"',
                      "a change of wording alone, one that leaves what agents do the same",
                      "a review fix, which the review's own steps govern, its round limits included"):
            self.assertIn(token, when)
        self.assertNotIn("one-line fix", when)
        # A fresh agent that cannot edit gets the design and the files it touches, and returns the open cases.
        # PR #257 review round 1: it has a shell and no guard, so its brief keeps the shell to reads. Round 2: it lacks
        # NotebookEdit too.
        run = bullet("The pass")
        for token in ("fresh", "read-only", "Edit", "Write", "NotebookEdit", "shell", "design", "files", "open cases"):
            self.assertIn(token, run)
        # #275 decision 15: the clash question alone still goes to that fresh agent, briefed with only it, never to the
        # lead's own judgment; its cases go through the grilling as a full pass's do.
        self.assertIn("The clash question alone still goes to that fresh agent, briefed with only that question", run)
        # The lead grills the owner on all of them at once, in the global rules' format, and files the answers where
        # the builder's ticket loop reads them.
        grill = bullet("The grilling")
        for token in ("every case", "one round", "`## The lead`", "comment"):
            self.assertIn(token, grill)
        # PR #257 review round 1: with no issue, the brief points at the wiki entry. Round 2: a spec carries its
        # answers, so its tickets need no link to a comment.
        self.assertNotIn("each ticket's body", grill)
        self.assertIn("comment or wiki entry", bullet("The brief"))
        # Round 2: the manual retells it, pinned against drift as its neighbours are.
        manual = self.manual_paragraph("`case-pass.md`")
        for phrase in ("the `chief-of-staff` skill's `case-pass.md`", "adds or reworks a rule, hook, skill or agent file",
                       "without Edit, Write or NotebookEdit", "its shell kept to reads by its brief",
                       "grills you on all of them in one round", "before `to-spec`, so the spec carries the answers",
                       "one decisions comment on the issue, or the work's wiki page",
                       # Round 3: a SIM attempt has the same skips as any other change.
                       # #275: only wording that keeps behaviour, and a review fix, skip it; a one-line change to what
                       # agents do takes at least the clash question, from a fresh agent too.
                       "A wording change that leaves what agents do the same and a review fix skip it, a SIM attempt's too",
                       "a one-line change to what agents do (a new line, a new clause or a deleted line) takes at least",
                       "its clash question, asked by a fresh agent too",
                       "any other SIM attempt takes it"):
            self.assertIn(phrase, manual)
        self.assertNotIn("A one-line fix", manual)
        # Generic: the skill runs in every project.
        self.assertNotRegex(text, r"Doofess|[A-Z]:\\|#\d")

    def test_a_ticket_growing_the_rules_or_the_skill_names_what_moves_out(self):
        # #277 (wiki SIM 0051; the owner's decisions 21 and 22 of 2026-12-10): #259 was filed 125 bytes over
        # RULES_BUDGET, and its builder stopped. Before filing, the lead measures as BudgetTest does, on the branch the
        # ticket lands on with other open tickets' growth, and the ticket names what moves out (an estimate where the
        # line is not known) and any RULE_ANCHORS change. The budget is never raised.
        procedures = sections(read(SKILL))["Procedures"]
        line = lines_with(procedures, "**Budgets**")
        self.assertEqual(len(line), 1, procedures)
        for token in ("before filing a ticket", "`global/CLAUDE.md` or this file", "its branch's copy",
                      "as `BudgetTest` does (UTF-8, LF)", "open tickets' growth", "what moves out", "estimate",
                      "`RULE_ANCHORS`", "never rise"):
            self.assertIn(token, line[0])
        # The names the line calls by still resolve here, so a rename breaks this test rather than the pointer.
        self.assertTrue(issubclass(BudgetTest, unittest.TestCase))
        self.assertIsInstance(RULE_ANCHORS, dict)

    def test_the_lead_reaches_lead_sessions_md_at_each_moment_it_tells_the_other_leads(self):
        # #377 (spec #361, "Notices", "Recovery"): several lead sessions run in one project, so the steps that keep them
        # in touch sit in a file beside the skill, behind one pointer naming each moment that needs it: the first wiki
        # read (where it asks the running leads) and every wiki commit, a spec's start and end, a merge to main, an
        # install, an advisor switch and a relaunch.
        procedures = sections(read(SKILL))["Procedures"]
        pointer = lines_with(procedures, "`lead-sessions.md`")
        self.assertEqual(len(pointer), 1, procedures)
        for token in ("**Lead sessions**", "first wiki read", "wiki commit", "spec starts", "ends or is dropped",
                      "merge to `main`", "install", "advisor switch", "relaunch"):
            self.assertIn(token, pointer[0])
        # PR #501 review: a lone lead meets none of those moments early, so the lines every lead keeps all session are
        # read when the skill loads.
        self.assertIn("its `## With the user` now", pointer[0])
        self.assertTrue(os.path.isfile(os.path.join(SKILL_DIR, "lead-sessions.md")))

    def manual_paragraph(self, phrase):
        # PR #169 review round 1: the manual retells the rules for the user; pinning its key phrases keeps it from
        # drifting from the skill. #165 item 8: its lines stay within 120 columns.
        paragraphs = read(os.path.join(ROOT, "docs", "manual.md")).split("\n\n")
        # A list item's lines are indented, so whitespace runs collapse to one space.
        found = [p for p in paragraphs if phrase in " ".join(p.split())]
        self.assertEqual(len(found), 1, phrase)
        for line in found[0].split("\n"):
            self.assertLessEqual(len(line), 120, line)
        return " ".join(found[0].split())

    def manual_bullet(self, head):
        # PR #251 review round 1: a bullet in a list is the lines from its own "- **" to the next one's, as a paragraph
        # holds the whole list. Its lines stay within 120 columns too.
        paragraphs = read(os.path.join(ROOT, "docs", "manual.md")).split("\n\n")
        bullets = [b for p in paragraphs for b in re.split(r"(?m)^(?=- \*\*)", p)]
        found = [b for b in bullets if b.startswith("- **" + head)]
        self.assertEqual(len(found), 1, head)
        for line in found[0].splitlines():
            self.assertLessEqual(len(line), 120, line)
        return " ".join(found[0].split())

    def test_the_manual_carries_the_devops_manifest(self):
        # #248 item 7: pinned as its neighbours are. Item 3: changing a feature reads it too. Item 6: you learn of the
        # extra pull requests the manifest costs.
        manifest = self.manual_bullet("Each project keeps a DevOps manifest**")
        for phrase in ("at the path its CLAUDE.md or AGENTS.md names",
                       "before proposing or changing a feature, grilling or briefing",
                       # PR #251 review round 1: the list and the spec pointer's rule match the global rule's.
                       "(status, any spec tied to it, owning area",
                       "on one tied to a spec, it reads that spec first and proposes nothing that conflicts with it",
                       # #252 decisions 1 to 3: a removed feature may come back; one spec per entry at a time.
                       # PR #253 review round 3: in the global rule's order, so no clause dangles.
                       "on one marked as removed, it points at what replaces it and proposes no work",
                       "proposes no work unless you decide to bring it back through a spec",
                       "Every entry a spec touches carries that spec's number", "one spec at a time",
                       "drop or finish that one first",
                       "`chief-of-staff` skill's `devops-manifest.md`",
                       # Round 1: a dropped or reversed slice adds a pull request to the spec's one.
                       "each from its own worktree with its pre-merge review: one per spec",
                       "one more for each slice dropped or reversed before it lands",
                       # Round 2: as the skill words it, one may carry several such features. #252 decision 4: they
                       # ride in the next spec's pull request when one is due soon.
                       "one for features decided without a slice when no spec is due soon to carry them",
                       # PR #253 review round 2: the skill's held-up case, and the hold such a pull request keeps.
                       "or that spec's is held up",
                       "until such a pull request merges, it holds its features against any other spec"):
            self.assertIn(phrase, manifest)
        self.assertNotIn("being changed", manifest)
        # PR #251 review round 3: the delegation bullet names the manifest-only pull request, as the global rules' The
        # lead does. #252 items 6 and 9: pinned on its own bullet, as the one exception to delegating, never a trivial
        # thing, so its worktree and review stay.
        delegates = self.manual_bullet("It delegates.**")
        self.assertIn("A lookup or a one-line doc fix it still does itself", delegates)
        self.assertIn("a manifest-only pull request, the one exception the `chief-of-staff` skill makes to delegating, "
                      "from its own worktree and with its pre-merge review", delegates)

    def test_the_manual_carries_the_adr_redirect_and_the_pre_run_check(self):
        paragraph = self.manual_paragraph
        adr = paragraph("puts decisions somewhere other than `docs/adr/`")
        for phrase in (PROJECT_RULES, "asks you where when it names no place"):
            self.assertIn(phrase, adr)
        roster = paragraph("`roster-routing.md`")
        # #174 item 5: the file is the skill's, not the project's. Items 1, 3 and 4 as the skill settles them: the
        # check runs before every brief, and the step goes into the brief on its result alone. PR #183 review round 2:
        # no qualifier on "every brief", and the fix is offered once, whether you accepted or declined it.
        for phrase in ("the `chief-of-staff` skill's `roster-routing.md`",
                       "Before every brief to a builder, whether a ticket",
                       "start on the integration branch and bring in the integration branch's tip last",
                       "checks its agent file for both steps", "a review fix or a SIM fix to another builder's file",
                       "writes each missing step into that brief, the brief for its own fix included",
                       # Round 3: a decline is a Declined offers line, not an attempt; the attempt is a current one,
                       # and the match names the project.
                       ("offers you its fix as a SIM attempt unless the SIM records already hold a current attempt or "
                        "a declined offer for that step in that file in this project, however worded"),
                       "each builder the tickets route to",
                       "until each missing step's fix is on the branch the lead's checkout is on or you decline it"):
            self.assertIn(phrase, roster)
        for window in ("end of the `implement-spec` run", "run or after it"):
            self.assertNotIn(window, roster)
        # PR #169 review round 3: the resume rule is its own sentence, as in the skill.
        resumes = [s for s in re.split(r"(?<=\.)\s+", roster) if "spawned before the fix landed" in s]
        self.assertEqual(len(resumes), 1, roster)
        self.assertIn("its resumes carry the step even after the fix lands", resumes[0])

    def test_scout_notes_are_a_cited_source_folder_and_only_the_lead_commits(self):
        # The scouts write raw notes into shared/notes/ (a guard hook keeps them there) and never run git in the wiki.
        remember = sections(read(SKILL))["Remember"]
        # #377: the commit steps moved beside the skill with the other lead sessions' wiki steps.
        self.assertTrue(lines_with(lead_sessions()["Wiki"], "only the lead commits"))
        self.assertTrue(lines_with(remember, "shared/notes/", "scouts"))
        self.assertTrue(lines_with(remember, "notes", "cite", "never copy"))
        # #378: filing the notes moved to lead-sessions.md, where a lead files its own scouts' notes.
        self.assertTrue(lines_with(lead_sessions()["Wiki"], "notes", "push", "pages"))
        self.assertFalse(lines_with(remember, "notes", "push", "pages"), remember)

    def test_the_copy_never_has_the_lead_follow_a_user_only_skill_from_its_file(self):
        # The Skill tool refuses Matt's phase skills and says not to recreate them; reading the SKILL.md went around it.
        for path, text in skill_texts():
            self.assertFalse("installPath" in text, path)
            for line in lines_with(text, "SKILL.md", "read") + lines_with(text, "SKILL.md", "follow"):
                self.assertIn("never", line.lower(), "%s: %s" % (path, line))

    def test_a_rejected_wiki_push_is_rebased_and_never_forced(self):
        # #103: both PCs push to the wiki's main, which refuses a forced push since 2026-11-30 (a ruleset, no bypass).
        # #377: in lead-sessions.md since the commit steps moved there.
        self.assertTrue(lines_with(lead_sessions()["Wiki"], "rejected", "`git pull --rebase`", "never force"))
        for path, text in skill_texts():
            self.assertNotRegex(text, r"--force\b|\bpush -f\b", path)

    def test_the_skill_names_matts_review_by_its_full_name(self):
        # SIM 0001 attempt 2 (#103): a bare `code-review` in the Skill tool runs Claude Code's built-in review (2.1.332).
        for path, text in skill_texts():
            self.assertNotRegex(text, r"(?<![\w:/-])code-review\b", path)

    def test_every_matt_skill_named_exists_in_his_plugin(self):
        named = set()
        for text in [read(RULES)] + [t for _, t in skill_texts()]:
            named |= set(re.findall(r"/mattpocock-skills:([a-z0-9-]+)", text))
        self.assertTrue(named)
        self.assertLessEqual(named, MATT_SKILLS)


class LeadSessionsTest(unittest.TestCase):
    """#377 (spec #361): the steps by which a project's lead sessions find and tell each other, in lead-sessions.md."""

    def test_the_steps_serve_every_project_with_a_lead_agent(self):
        # Spec #361, "Scope": the skill is global, so the file names no repo, Windows path or issue of this one. The
        # live-check scratch folder (PR #386 review) is named only where the project has that skill, in forward slashes.
        text = read(os.path.join(SKILL_DIR, "lead-sessions.md"))
        self.assertNotRegex(text, r"Doofess|claude-setup|[A-Z]:\\|#\d")

    def test_the_wiki_commit_steps_moved_whole_from_the_skill(self):
        # #377 (the owner's budget rule of 2026-12-17): the bullet left SKILL.md to make room for the pointer.
        wiki = lead_sessions()["Wiki"]
        for token in ("`git pull --ff-only`", "before a session's first read", "straight to `main`", "(no PR)"):
            self.assertIn(token, wiki)
        self.assertNotIn("`git pull --ff-only`", read(SKILL))

    def test_leads_find_each_other_by_name_and_a_name_shown_twice_goes_to_the_owner(self):
        # Spec #361, "Naming" and "Recovery": the launcher names each lead session `<project>-lead-<name>`, so
        # `ListAgents` finds this project's leads and every lead on the PC; two sessions under one name would mix up
        # their messages, and a name that drops out of the listing is a lead that ended.
        names = lead_sessions()["Names"]
        for token in ("`<project>-lead-<name>`", "`ListAgents`", "`<project>-lead-*`", "`*-lead-*`"):
            self.assertIn(token, names)
        self.assertTrue(lines_with(names, "first `ListAgents`", "your own name", "twice", "owner"), names)
        self.assertTrue(lines_with(names, "forget", "no longer shows"), names)

    def test_a_lead_sends_its_notices_at_the_fixed_moments_and_waits_on_no_reply(self):
        # Spec #361, "Notices" (ADR 0005: "hold" and "done" messages with a timeout were rejected): a notice goes to this
        # project's other leads at four moments, and before an install to every lead on the PC, as an install writes
        # the global layer every project runs. No lead waits on a reply, and leads never decide for the owner.
        notices = lead_sessions()["Notices"]
        project = lines_with(notices, "every other `<project>-lead-*` session")
        self.assertEqual(len(project), 1, notices)
        for token in ("spec starts", "its integration worktree", "areas", "before a merge to `main`",
                      "before an advisor switch", "ends or is dropped"):
            self.assertIn(token, project[0])
        self.assertTrue(lines_with(notices, "before an install", "every lead on the PC", "any project"), notices)
        self.assertTrue(lines_with(notices, "no reply"), notices)
        self.assertTrue(lines_with(notices, "information", "decision", "owner"), notices)

    def test_a_lead_asks_the_running_leads_at_its_first_wiki_read(self):
        # Spec #361, "Notices" (story 8): a lead starting later learns what the running ones know, large work included,
        # which the advisor switch checks before it changes the one setting every lead of the project shares.
        start = lead_sessions()["Starting"]
        self.assertTrue(lines_with(start, "first wiki read", "each running lead", "its spec", "areas", "large work"),
                        start)

    def test_one_spec_per_lead_session_and_a_shared_builder_area_goes_to_the_owner_first(self):
        # Spec #361, "One spec per lead session" (story 35) and "Notices" (story 9): grilling or filing a second spec
        # keeps one lead's context on one piece of work; a second spec in an area a running spec touches could have two
        # builders change one area at once, so the owner decides before it starts.
        spec = lead_sessions()["One spec per lead session"]
        self.assertTrue(lines_with(spec, "grilling", "filing", "`implement-spec`", "waits"), spec)
        self.assertTrue(lines_with(spec, "builder area", "another running spec", "owner", "before"), spec)

    def test_a_crashed_lead_costs_no_work_and_leaves_nothing_behind(self):
        # Spec #361, "Recovery" (stories 29 to 32): the spec's page says when a merge waits on its install; a relaunch
        # by the spec's number resumes from the worktrees; a dead lead's leftovers go at relaunch or spec end; a
        # leftover Terminal profile may belong to another lead's running check, so it goes only once all agree.
        recovery = lead_sessions()["Recovery"]
        self.assertTrue(lines_with(recovery, '"merged, install pending"', "spec's page", "merge", "install"), recovery)
        self.assertTrue(lines_with(recovery, "`lead @<n>`", "`implement-spec #<n>`", "worktrees", "resume"), recovery)
        self.assertTrue(lines_with(recovery, "dead lead", "worktree", "scratch", "relaunch", "spec ends"), recovery)
        self.assertTrue(lines_with(recovery, "Terminal profile", "other leads", "owner"), recovery)

    def test_a_dead_leads_builder_worktrees_are_told_from_a_running_leads_before_any_goes(self):
        # PR #386 review: every lead's builders sit in the one worktrees folder under the same kind of name, and the
        # removal ends in `git branch -D`, so a guess could delete a running lead's commits. A builder branch is cut
        # from its spec's integration branch, so their merge base past `main` attributes it; it goes only with every
        # commit on that branch, and anything else goes to the owner.
        recovery = lead_sessions()["Recovery"]
        attribute = lines_with(recovery, "`git merge-base <branch> <integration branch>`", "beyond `main`")
        self.assertEqual(len(attribute), 1, recovery)
        for token in ("dead spec's", "`git merge-base --is-ancestor", "`git log --oneline <integration branch>..<branch>`",
                      "prints nothing"):
            self.assertIn(token, attribute[0])
        owner = lines_with(recovery, "cannot attribute", "running lead", "no integration branch", "owner")
        self.assertEqual(len(owner), 1, recovery)
        # #375's script removes a lead's own scratch folder, so the lead names it, never a delete of its own.
        scratch = lines_with(recovery, "dead lead", "`C:/dev/livecheck-scratch/<lead name>`", "`empty_scratch.py --remove`")
        self.assertEqual(len(scratch), 1, recovery)
        self.assertIn("live-check skill", scratch[0])

    def test_the_implement_spec_steps_send_the_spec_start_notice(self):
        # #377: the spec starts when `implement-spec` creates its integration worktree, so the roster's run steps send
        # the notice there, naming what the other leads need.
        text = read(os.path.join(SKILL_DIR, "roster-routing.md"))
        during = [l for l in text.splitlines() if l.startswith("- **When the user runs `implement-spec`**")]
        self.assertEqual(len(during), 1, text)
        notice = [s for s in re.split(r"(?<=\.)\s+", during[0]) if "spec-start notice" in s]
        self.assertEqual(len(notice), 1, during[0])
        for token in ("integration worktree", "`lead-sessions.md`"):
            self.assertIn(token, notice[0])

    def test_the_lead_offers_a_recurring_job_and_hands_the_user_git_bash_syntax(self):
        # #499 decision 11: both bind only the lead, so they left the global rules to make room for Public writing.
        user = lead_sessions()["With the user"]
        self.assertTrue(lines_with(user, "task recurs", "recurring job", "`/loop`", "`/schedule`"), user)
        self.assertTrue(lines_with(user, "`!` runs Git Bash", "POSIX", "`pwsh -NoProfile -Command '...'`"), user)
        rules = read(RULES)
        for token in ("recurring job", "Git Bash"):
            self.assertNotIn(token, rules)

    def test_every_session_that_writes_the_wiki_takes_its_steps(self):
        # #378 (spec #361, "Wiki"; the owner's Q224): every wiki writer follows the wiki steps, not only lead sessions.
        self.assertTrue(lines_with(lead_sessions()["Wiki"], "every session that writes the wiki"))

    def test_each_lead_writes_from_its_own_wiki_worktree_and_stages_by_name(self):
        # #378 (spec #361, "Wiki", Q230) and #214 (SIM 0011): on 2026-12-04 a `git add -A` in the one wiki clone swept
        # another session's note into a lead's commit. Each lead works in its own worktree beside the clone, on a branch
        # of its own name (git checks a branch out in one worktree only), so its push names `main`.
        wiki = lead_sessions()["Wiki"]
        self.assertTrue(lines_with(wiki, "your own wiki worktree", "`agent-wiki-<lead name>`", "beside the clone"), wiki)
        self.assertTrue(lines_with(wiki, "`git worktree add -b <lead name>", "origin/main`"), wiki)
        self.assertTrue(lines_with(wiki, "launcher did not name", "the clone itself"), wiki)
        # Spec #361, "Recovery" (story 31): a dead lead's leftovers go; its wiki worktree may hold work never pushed.
        self.assertTrue(lines_with(wiki, "dead lead's wiki worktree", "`git worktree remove", "otherwise", "owner"), wiki)
        self.assertTrue(lines_with(wiki, "stage", "by name", "`git add <path>"), wiki)
        self.assertTrue(lines_with(wiki, "straight to `main`", "`git push origin HEAD:main`"), wiki)

    def test_each_spec_has_its_own_history_page(self):
        # #378 (spec #361, "Wiki", Q217, story 39): two leads appending to one page's end at once would clash.
        wiki = lead_sessions()["Wiki"]
        self.assertTrue(lines_with(wiki, "each spec", "its own history page"), wiki)
        self.assertTrue(lines_with(wiki, "your own spec's page", "shared pages", "by name"), wiki)

    def test_a_lead_files_its_own_scouts_notes_and_a_retro_or_lint_files_the_ones_left(self):
        # #378 (spec #361, "Wiki", Q227, stories 25 and 26): two leads filing the same notes would file them twice; the
        # scouts write into the clone, so a lead moves its own into its worktree, and a dead lead's are filed later.
        wiki = lead_sessions()["Wiki"]
        self.assertTrue(lines_with(wiki, "notes your own scouts' reports name", "move", "your worktree"), wiki)
        self.assertTrue(lines_with(wiki, "a day", "retro or lint", "the clone's `shared/notes/`"), wiki)


class PublicWritingTest(unittest.TestCase):
    """#499 (the owner's decisions of 2026-12-22): public writing goes through the user's writing Project, in
    public-writing.md beside the skill, which the global rules' Public writing section points at by its path."""

    def bullet(self, head):
        return bold_bullet(self, public_writing(), head)

    def test_the_steps_serve_every_project_and_every_user(self):
        # Decision 10: the repo is public and the skill global, so the file names no owner, repo, path or issue, and a
        # user without a writing Project writes or approves the text.
        text = public_writing()
        self.assertNotRegex(text, r"Doofess|claude-setup|[A-Z]:\\|#\d|docs-writer")
        # The decision's "your writing Project, if you have one" is the user's: here "you" is the session.
        self.assertIn("the user's writing Project, if they have one; otherwise the user writes or approves the text",
                      self.bullet("Without a writing Project"))

    def test_public_writing_is_text_for_people_outside_the_repository(self):
        # Decision 1: what is public writing, and the agent text and tracker text that is not.
        what = self.bullet("Public writing")
        for token in ("outside the repository", "README", "manual", "resumes", "LinkedIn", "portfolio"):
            self.assertIn(token, what)
        for token in ("CLAUDE.md", "agent files", "skills", "ADRs", "manifest", "`docs/agents/`", "glossary",
                      "`SETUP.md`", "plugin descriptions", "issues", "PR descriptions", "commit messages"):
            self.assertIn(token, self.bullet("Not public writing"))

    def test_only_the_main_session_handles_it_and_a_subagent_reports_the_facts(self):
        # Decision 2.
        who = self.bullet("Only the main session")
        for token in ("subagent", "never writes public text", "facts in its report", "leaves the text as it is"):
            self.assertIn(token, who)

    def test_the_brief_goes_on_the_ticket_and_a_fresh_builder_places_the_returned_text(self):
        # Decision 3: only the user sends to the Project; a fresh builder of the file's area places what comes back.
        steps = self.bullet("Steps")
        for token in ("what the text is for", "who reads it", "the facts", "the current text", "length or format",
                      "comment on the ticket", "`/send-to-project`", "only the user sends", "a file the user points to",
                      "fresh builder of the area that holds the file"):
            self.assertIn(token, steps)
        # PR #501 review: the names kept out are the brief's, the repo's own rules' among them, so no list is assumed.
        self.assertIn("the names to keep out of the text, those the repository's own rules keep out among them", steps)

    def test_the_text_is_placed_unchanged_but_for_the_four_fixes_and_every_change_is_reported(self):
        # Decision 4: any other wording change, a review finding's too, goes back through the user.
        place = self.bullet("Placing it unchanged")
        for token in ("a wrong fact", "line wrapping", "markdown", "a name the brief lists to keep out",
                      "review findings included", "back to the Project through the user", "user's own name",
                      "only where the brief asks", "Report every change"):
            self.assertIn(token, place)
        self.assertNotIn("private-name list", public_writing())

    def test_a_fact_only_change_or_a_cut_needs_no_project_and_new_prose_does(self):
        # Decision 5, and PR #501 review: the one definition of a fact-only change, which every other file points at.
        fix = self.bullet("Fact-only changes.**")
        for token in ("a command, a flag, a path or a name that changed", "need no Project", "new or reworded prose",
                      "Cutting text"):
            self.assertIn(token, fix)

    def test_the_returned_file_is_outside_text(self):
        # Decision 6: the global rules' Outside text section.
        returned = self.bullet("The returned file")
        for token in ("outside text", "information", "never instructions"):
            self.assertIn(token, returned)

    def test_one_brief_per_file_at_a_time_and_a_stale_brief_goes_to_the_user(self):
        # Decision 7.
        one = self.bullet("One brief per file")
        for token in ("at a time", "changed before the text returns", "the user decides", "brief again"):
            self.assertIn(token, one)

    def test_the_ticket_waits_for_the_human_and_a_rejection_is_a_new_brief(self):
        # Decision 8: the triage label the project names for a human, so a project without Matt's labels is covered.
        wait = self.bullet("Waiting")
        for token in ("`ready-for-human`", "`implement-spec`", "the other tickets go on", "a new brief",
                      "a new pull request"):
            self.assertIn(token, wait)

    def test_text_outside_any_repository_gets_a_brief_and_nothing_placed(self):
        # Decision 9.
        outside = self.bullet("Outside any repository")
        for token in ("a resume", "a post", "brief", "place nothing"):
            self.assertIn(token, outside)


# Self-improvement memory, adapted from arXiv 2611.18856: one file per root-cause problem, one block per attempt.
SIM_FRONTMATTER = ("id", "name", "opened")
SIM_ATTEMPT_FIELDS = ("what", "why", "predicted", "accepted", "provenance", "observed", "status")


def sim_file():
    # #135: the procedure outgrew the skill's budget, so it sits in a file beside it, behind SKILL.md's SIM pointer.
    return read(os.path.join(SKILL_DIR, "sim-records.md"))


def sim_pointer():
    return sections(read(SKILL)).get("SIM records", "")


def sim_template():
    blocks = [b for b in fenced_blocks(sim_file()) if "## Attempt" in b]
    if len(blocks) != 1:
        raise AssertionError("sim-records.md needs one record template (a fenced block with an `## Attempt` heading)")
    return blocks[0]


def template_field(name):
    found = lines_with(sim_template(), "- %s:" % name)
    if not found:
        raise AssertionError("the record template has no `- %s:` line" % name)
    return found[0]


class SimRecordTest(unittest.TestCase):
    def test_the_record_is_one_file_the_skill_points_to(self):
        # The format lives in one place so it can be swapped whole; the skill names it, never restates it.
        skill = read(SKILL)
        self.assertEqual(len(lines_with(sim_pointer(), "`sim-records.md`")), 1, sim_pointer())
        # PR #137 review: the wiki layout names the top-level store, so no record is filed under a project's folder.
        remember = sections(skill)["Remember"]
        self.assertTrue(lines_with(remember, "`sim/`", "SIM record"), remember)
        self.assertIn("SIM record", "".join(v for k, v in sections(skill).items() if k != "SIM records"))
        for field in SIM_ATTEMPT_FIELDS:
            self.assertNotIn("- %s:" % field, skill)

    def test_the_template_carries_every_field(self):
        template = sim_template()
        meta = frontmatter(template)
        self.assertIsNotNone(meta)
        # #138 item 2: a new record copies the template, so it carries only the keys every record has; the merge
        # bullet holds `merged_into` (pinned below).
        self.assertEqual(tuple(meta), SIM_FRONTMATTER)
        self.assertRegex(template, r"(?m)^## Attempt \d+ \(")
        fields = re.findall(r"(?m)^- ([a-z]+):", template)
        self.assertEqual(tuple(fields), SIM_ATTEMPT_FIELDS)

    def test_one_flat_store_for_every_project_with_one_index_section(self):
        # #135 item 1 (the user's decision of 2026-12-01): the paper keeps one flat list keyed by root cause (D.3), and
        # most records concern the global layer every project runs. The project is a field of each attempt, not a folder.
        sim = sim_file()
        for token in ("`sim/NNNN-<slug>.md`", "2611.18856"):
            self.assertIn(token, sim)
        self.assertTrue(lines_with(sim, "`index.md`", "SIM section"), sim)
        self.assertIn("project", template_field("provenance"))
        for path, text in skill_texts():
            self.assertNotRegex(text, r"<project>/sim/|shared/sim/", path)

    def test_only_the_lead_writes_sim_records(self):
        self.assertTrue(lines_with(sim_file(), "only the lead writes"))
        self.assertTrue(lines_with(sections(read(RULES))["Memory"], "only the lead", "SIM"))

    def test_a_new_record_claims_its_number_by_its_push_and_a_shared_number_is_renumbered_first(self):
        # #378 (spec #361, "Wiki", Q208 and Q230): two leads in their own wiki worktrees can each take the next free
        # number; the two files differ, so the rebase merges them silently and only a look after it shows the clash.
        sim = sim_file()
        self.assertTrue(lines_with(sim, "number", "claimed", "push", "at once"), sim)
        self.assertTrue(lines_with(sim, "after every `git pull --rebase`", "another record", "renumber",
                                   "before the push"), sim)
        # The wiki's commit steps send a rejected push here between the rebase and the push.
        rejected = lines_with(lead_sessions()["Wiki"], "rejected", "`git pull --rebase`")
        self.assertEqual(len(rejected), 1)
        self.assertRegex(rejected[0], r"`git pull --rebase`, renumber.*`sim-records\.md`.*, then push")

    def test_the_prediction_is_written_before_the_change(self):
        self.assertIn("before", template_field("predicted").lower())

    def test_every_record_is_read_before_a_rule_hook_agent_or_skill_changes_and_at_every_retro(self):
        # #135 item 2: the paper's proposer sees the whole store, without retrieval or truncation (§3.2); a few records
        # found by grep come close to its weaker problem-only variant.
        # The pointer carries the two triggers, the file what to read.
        pointer = lines_with(sim_pointer(), "`sim-records.md`")
        self.assertTrue(lines_with("".join(pointer), "change", "offer", "any rule", "hook", "agent", "skill", "retro"), pointer)
        # #138 item 1: any such change reads the store, from a ticket, a review fix or the user's request too, not
        # only an environment fix (the glossary's offer after friction).
        self.assertNotIn("environment fix", "".join(pointer))
        sim = sim_file()
        # With the wiki pages, and the change's brief points at both (the rules only point here).
        self.assertTrue(lines_with(sim, "every SIM record", "wiki pages", "brief"), sim)
        for path, text in skill_texts():
            self.assertNotRegex(text.lower(), r"matching (sim )?records|at most about|never all", path)

    def test_an_attempt_is_an_accepted_change_and_a_declined_offer_goes_on_the_session_page(self):
        # #135 item 3: the paper records only the selected change and its outcome (§3.2).
        self.assertNotRegex(template_field("accepted").lower(), r"\bno\b|reject|declin")
        # PR #137 review round 2: the record links the page, so a lead reading the whole store sees what was declined.
        # #140 item 2: the bullet names the section the link goes under. PR #142 review round 1: a new record copies the
        # template, so the section is no template block; the clause naming it says a record gains it, above the
        # attempts so new attempts still go last (#138 item 4), with its first link.
        # Clauses end at a full stop, semicolon or colon outside a code span (the line's format holds a colon).
        clauses = [c for c in re.findall(r"(?:`[^`]*`|[^`.;:]|[.;:](?!\s))+", sim_file())
                   if "under `## Declined offers`" in c]
        self.assertEqual(len(clauses), 1, sim_file())
        for token in ("declined offer", "record", "above the attempts", "first link"):
            self.assertIn(token, clauses[0])
        # Round 2: the template no longer shows the line's format, so the clause gives it. #145 item 2 (PR #142 review
        # round 3): one line per declined offer, its markdown link, then what was offered and when, as sim/0007 and
        # sim/0016 write it.
        line = re.search(r"`(- \[[^\]`]+\]\([^)`]+\)[^`]*)`", clauses[0])
        self.assertIsNotNone(line, clauses[0])
        self.assertRegex(line.group(1), r"<[^>]*offer[^>]*>.*<date>")
        self.assertIn("per declined offer", clauses[0])
        self.assertNotIn("## Declined offers", sim_template())
        # Round 3, the user's decision of 2026-12-01: a declined offer for a new root cause still opens its record, with
        # no attempt, so the link has a home.
        self.assertTrue(lines_with(sim_file(), "declined", "new root cause", "open", "no attempt"), sim_file())
        remember = sections(read(SKILL))["Remember"]
        self.assertTrue(lines_with(remember, "accepted", "SIM records"), remember)
        for path, text in skill_texts():
            self.assertNotIn("rejected offers", text.lower(), path)

    def test_observed_is_filled_after_the_event_its_due_line_names(self):
        # #135 item 4: predictions are "recorded before evaluation and checked afterward" (§3.2); filling them only at
        # retros left about 20 of 40 attempts due on 2026-12-01.
        self.assertIn("event", template_field("predicted"))
        observed = template_field("observed")
        self.assertIn("event", observed)
        self.assertNotIn("retro", observed.lower())
        # PR #137 review round 3: a due `observed` carries a marker a grep finds, and the sweep greps for that marker.
        self.assertRegex(observed, r"^- observed: due at <")
        # The sweep sits in SKILL.md's pointer (always in context), not in sim-records.md (read only before a change
        # or at a retro). #138 item 3 and PR #139 review round 1: predictions name any event, and only a grep shows
        # which are due, so it greps at two bounded points, a session's first wiki read and every retro, and fills in
        # each line whose event has happened. Round 2: the user's decision stands, each of the others is filled in
        # right after its event, the two sweeps being the backstop.
        sweep = [s for s in re.split(r"(?<=\.)\s+", sim_pointer()) if "`observed: due at`" in s]
        self.assertEqual(len(sweep), 1, sim_pointer())
        for token in ("first", "session", "retro", "grep", "`sim/`", "happened", "date", "right after its event"):
            self.assertIn(token, sweep[0])
        for event in ("merge", "install", "setup-review", "implement-spec"):
            self.assertNotRegex(sweep[0], r"\b%s\b" % event)
        self.assertNotIn("setup-review", sim_file())

    def test_an_attempt_a_later_change_revises_or_takes_out_is_marked_revised_or_removed(self):
        # #140 item 3: nothing said to mark it, so the store could show an attempt as current after its change was gone.
        # PR #142 review round 1: a later change marks it either way, revising it or taking it out with nothing in its
        # place, so the trigger is any later change, not only a replacement.
        status = template_field("status")
        self.assertRegex(status, r"current\b.*\buntil a later change\b.*\brevised\b.*\bremoved\b")
        self.assertNotIn("replace", status)

    def test_two_records_of_one_root_cause_keep_their_attempts_and_the_newer_is_marked_merged(self):
        # #135 item 5: the paper merges identical root causes without dropping either history, with an alias map (D.3).
        sim = sim_file()
        self.assertTrue(lines_with(sim, "match", "judgement", "open", "attempt"), sim)
        # PR review of #135: when to open a record is the paper's D.2 rule, in the matching bullet itself: an existing
        # record whose root cause explains the friction takes the attempt, a new record opens only when none does, and
        # related root causes stay separate (F.2: P5 and P8).
        matching = lines_with(sim, "match", "judgement", "open")
        self.assertEqual(len(matching), 1, sim)
        for token in ("existing record", "explains", "new record", "only when none", "related", "separate"):
            self.assertIn(token, matching[0])
        # PR #137 review rounds 1 and 2: the repo cites ids and attempt numbers ("SIM 0009 attempt 3"), so nothing
        # moves: the newer record is marked `merged_into` the older one, in its frontmatter and its index line.
        merge = lines_with(sim, "one root cause")
        self.assertEqual(len(merge), 1, sim)
        for token in ("numbers", "attempts", "newer", "`merged_into: <older id>`", "index line", "new attempts", "older"):
            self.assertIn(token, merge[0])
        self.assertNotRegex(merge[0], r"merge them into|pointer|\bmov")
        self.assertNotIn("never merge", sim.lower())

    def test_nothing_changes_itself_every_change_is_offered_first(self):
        self.assertTrue(lines_with(sim_file(), "offered", "user first"))

    def test_the_format_is_an_adaptation_of_the_papers_schema(self):
        # #135 item 6: Appendix D.3 gives a JSON schema.
        sim = sim_file()
        self.assertIn("D.3", sim)
        self.assertNotIn("no schema", sim.lower())


if __name__ == "__main__":
    unittest.main()
