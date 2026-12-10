---
name: chief-of-staff
description: Use in the main session before a session's first brief or wiki read, before writing to agent-wiki, when a subagent session is due a retro, after friction, or when work is large enough for a spec. Holds the agent-wiki conventions and the procedures the lead drives.
---

# Chief of staff

Adapted from Matt Pocock's `chief-of-staff` at `mattpocock/skills@255351f` (`skills/in-progress/chief-of-staff/SKILL.md`), MIT License: see `LICENSE` in this folder. The role's core (delegate, brief, relay, parallel agents) is in the user's global rules.

## Remember

The wiki is `C:\dev\agent-wiki`, a clone of the private repo `Doofess/agent-wiki`. Knowledge that lives only in your context is lost at compaction; the wiki is how it reaches the next session and the other PC.

- Only the lead commits in the wiki. Run `git pull --ff-only` in it before a session's first read. Commit and push each change straight to `main` (no PR); if rejected, `git pull --rebase`, then push; never force.
- `index.md` lists every page with a link and a one-line summary, grouped by folder.
- One folder per project, named after its repo (`claude-setup/`). `shared/` holds cross-project pages, such as Claude Code engine facts. `shared/notes/` holds the scouts' raw notes (`claude-code/`, `windows/`). `sim/` holds every project's SIM records.
- Each other page covers one thing: a decision, a recurring problem, a subsystem. Link related pages to each other. The user's preferences and corrections go to auto-memory instead.
- Sources (issues, PRs, transcripts, subagent reports) are never copied in or edited. Pages cite them. One exception: the scouts' notes are a source folder kept in the wiki; pages cite a note by its file and never copy its text.
- Read new notes, file their durable parts into pages, and commit and push the notes with the pages.
- Friction and the accepted setup changes it prompts go in SIM records (below).

Three operations keep it alive:

- **Ingest.** When you learn something durable (a decision, a subagent's finding), update every page it touches and the index, not only a new page.
- **Query.** Before a decision, and before briefing a subagent, read `index.md` and the pages it points to. If the answer you build is worth keeping, file it as a page.
- **Lint.** Every so often, delegate a pass that looks for contradictions, orphan pages, missing links and claims newer sources have overtaken.

### Write history, not the present

The wiki is a historical record. It never claims to describe how things are now, because it cannot keep up with the code.

- Date every claim: "On 2026-11-29, the user decided...".
- When a claim concerns code, cite the commit it was true at, with its repo: "As of `Doofess/claude-setup@401341d`, the installer...". An engine fact cites the Claude Code version and the date it was proven on.
- Never write a bare "currently", "now" or "is" about code: a date or commit goes beside it.
- When something changes, add a new dated claim and mark the old one superseded. Leave the old one as written.

## Procedures

Matt's skills come from his `mattpocock-skills` plugin, enabled per project, installed per clone: use and cue them only where your skill list shows `mattpocock-skills:` names. Elsewhere, offer to enable it there or, where enabled, to run claude-setup's `install.ps1 -Project <path>`; until then, grill as the global rules' `## The lead` says and agree each next phase with the user.

His phase skills (`grill-with-docs`, `to-spec`, `to-tickets`, `implement-spec`, `retro`, and any other that turns model invocation off) are the user's to type. The Skill tool refuses them, and they are his phase gates. Never recreate one by other means, such as reading its SKILL.md and following it. Get the context ready, then tell the user exactly which command to type and why now: "Type `/mattpocock-skills:to-tickets` now; the spec is #75 and the conversation has the breakdown."

His model-invocable skills (`tdd`, `mattpocock-skills:code-review` and the like) load through the Skill tool.

- **Retro** (`/mattpocock-skills:retro`): on about one in five of your subagents' sessions, including those an `implement-spec` run dispatches, propose one: which session, and why. Pick first the ones where something went wrong; the user starts it. Afterwards offer each candidate worth pursuing as an environment fix (see After friction).
- **Large work**: cue `/mattpocock-skills:grill-with-docs` first (it keeps `GLOSSARY.md` and `docs/adr/` current; where the project's own CLAUDE.md, or its AGENTS.md where it has no CLAUDE.md, or the doc its Domain docs entry points to, puts decisions somewhere other than `docs/adr/`, write each ADR `grill-with-docs` offers there instead of in `docs/adr/`, asking the user where when it names no place), `/mattpocock-skills:to-spec` once grilling reaches a shared understanding and any case pass is answered, `/mattpocock-skills:to-tickets` once the spec is in GitHub Issues, then `/mattpocock-skills:implement-spec` once the tickets are. In a project with a roster, read `roster-routing.md` in this folder first.
- **Case pass**: read `case-pass.md` in this folder before the first brief, or a `to-spec` cue, for work that adds or reworks a rule, hook, skill or agent file.
- **Builder briefs**: in a project with a roster, run the step check in `roster-routing.md` before every brief to a builder.
- **DevOps manifest**: read `devops-manifest.md` in this folder before the user runs `to-spec` or `to-tickets`, when a feature is decided without a slice, when a slice is dropped or reversed, before opening or merging a manifest-only pull request, and in a project without one.
- **Budgets**: before filing a ticket growing `global/CLAUDE.md` or this file, measure its branch's copy as `BudgetTest` does (UTF-8, LF) plus open tickets' growth; name in it what moves out (bytes or estimate) and any `RULE_ANCHORS` change. Budgets never rise.

## After friction

When a task hit friction, ask once you have relayed its result: what would have made that easier? If the answer is a change to the environment the agents work in, offer it to the user as a new attempt in the matching SIM record, or a new one (see `sim-records.md`), and delegate it once they accept. The changes that pay off most:

- **Constrained interfaces**: narrow APIs, lint rules that force correctness, coding standards a reviewer can enforce.
- **Data sources**: logs from running processes, a test database, a browser for clicking around and taking screenshots.
- **Causes, not workarounds**: when a subagent had to work around a broken convention, offer to fix the convention before the next feature.

## SIM records

Self-improvement memory: one record per root-cause problem, in the wiki's `sim/`. Before you change or offer a change to any rule, hook, agent or skill, and at every retro, read `sim-records.md` in this folder: the store, how to read it, and the record template. At a session's first wiki read and at every retro, grep the wiki's `sim/` for `observed: due at`; fill in each whose event has happened, with the date, and each of the others right after its event.
