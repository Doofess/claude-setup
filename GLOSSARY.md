# claude-setup

A Claude Code setup kept as code, so that every Windows PC the user works on looks and behaves the same, and every project's main agent works the same way.

## Language

### The setup on a PC

**Template**:
The user-level settings every PC gets from this repo, the starting point for each machine's own.
_Avoid_: base config, defaults (Claude Code's defaults are what the template leaves unset)

**User level**:
What applies to every session in every project on a PC.
_Avoid_: machine level, global settings

**Project level**:
What one project adds or turns off for its own sessions, kept in that project's repo.
_Avoid_: local (Claude Code's local scope is the personal, untracked one)

**Clean slate**:
The one-time reset of a PC's user level to Claude Code's defaults, before the template is written fresh.
_Avoid_: wipe, factory reset

**Settings merge**:
How every install after a PC's first brings the template into the machine's settings while keeping the keys the template does not name.
_Avoid_: sync, overwrite

**Clone**:
A PC's main checkout of this repo, the only one an install runs from.
_Avoid_: worktree (a worktree is never installed from)

**Install check**:
An install run that reports how the PC differs from the repo and changes nothing.
_Avoid_: dry run

**Drift**:
A difference between what the repo says a PC should have and what the PC has.

**Keep flags**:
Install options kept so older command lines still run; since #409 the installer sets no font or scheme, so they change nothing.

**Same-experience table**:
The table every install ends with: one row for each thing that decides what the screen looks like, each with what was expected, what was found, and whether they match.

**Shell matrix**:
The proof that every Windows shell on a PC (Windows PowerShell, PowerShell 7, Git Bash and cmd) sees the same setup.

### The screen

**Status bar**:
The line along the bottom of Claude Code that shows where you are, who is working, how full the context is, how much plan is left, and what the session has cost and how long it has run.
_Avoid_: status line (Claude Code's name for the slot the status bar fills), statusline

**Piece**:
One item on the status bar, such as the repo, the branch, the model with its effort, a meter or the cost.

**Meter**:
A gauge on the status bar that fills, and turns from green through yellow and orange to red, as its quantity grows.
_Avoid_: bar, progress bar

**Context meter**:
The meter for how full the session's context is, full at the auto-compact point rather than at the end of the window.
_Avoid_: ctx bar

**Auto-compact point**:
The context size at which Claude Code compacts the conversation by itself; the context meter's 100%.

**Plan meters**:
The 5-hour and 7-day meters: how much of the subscription's two usage windows is used.
_Avoid_: usage bars, rate limits

**Reset time**:
How long until a plan meter's window starts again.

**Top row**:
The status bar's own line, before anything is dropped onto the second row.

**Second row**:
The pieces a narrow window dropped from the top row, drawn on the hint line and lined up under the top row where they can be.
_Avoid_: overflow row

**Hint line**:
Claude Code's own row under the status bar, with the permission mode, hints such as `? for shortcuts`, and the pills.

**Pill**:
A clickable label on the hint line for background work, such as `1 shell`, that opens the task list.

**Task list**:
Claude Code's list under the hint line of the main session and its background agents.
_Avoid_: background-tasks list, agent list

**Theme**:
The Claude Code theme a session draws its own text in; built-in Auto follows the terminal and is the one better-tui recommends.
_Avoid_: colour scheme (that is the terminal's), palette (that is the mod's)

**Reference colours**:
The colours Claude Code's dark theme draws, as on the reference background #0C0C0C; every colour better-tui draws or writes starts from them.
_Avoid_: base colours (a theme's base is something else), default colours

**Colour correction**:
Moving a reference colour to the current terminal background so it keeps its hue and its contrast; on the reference background it changes nothing.
_Avoid_: colour mapping, recolouring

**Generated theme**:
One of the two Claude Code themes better-tui writes from the reference colours, one for dark terminal backgrounds and one for light, each for the latest background of its kind; an optional extra a user may pick, as better-tui colour-corrects without it.
_Avoid_: better-tui theme, custom theme (any user can write one)

**Palette**:
The reference colours after colour correction, which better-tui draws its own rows in.
_Avoid_: theme, colour scheme

**Colour scheme**:
The terminal's 16 colours.
_Avoid_: theme (that is Claude Code's)

**Terminal background**:
The colour behind the terminal's text; colour correction moves every reference colour to it, so the mod reads on any background.
_Avoid_: theme, colour scheme

### Session cards

**Mod**:
An add-on that changes Claude Code's own interface through its mod API.
_Avoid_: plugin (a mod is loaded as one, but most plugins change no interface)

**better-tui**:
The mod that makes a long session easier to scan and look the same on any terminal background: the status bar, the session cards (prompt cards, command cards, tool rows, agent rows, turn-end lines and the second row), and the generated theme. Anyone installs it from the marketplace.
_Avoid_: session-cards mod (its name before its first release), session mod, readable-session (its retired predecessor)

**Marketplace**:
This repo's plugin catalogue, `rotemgrinhut`, from which anyone installs better-tui with Claude Code's own plugin commands, with no clone or installer. It lists better-tui alone.
_Avoid_: store, registry

**Release**:
A numbered version of better-tui, set in its plugin manifest. Users get a change only through a release, so every change to its shipped files bumps the version.
_Avoid_: build, deploy

**Prompt card**:
One of the user's prompts, drawn as a coloured card headed with the time it was sent.

**Command card**:
A slash command's output, drawn as a violet card of its own.

**Tool row**:
A tool call shrunk to one short row: an icon and a few words.

**Full view**:
Claude Code's detailed transcript, opened with ctrl+o, where each tool call is a row of its own with its result under it.
_Avoid_: detailed view, ctrl+o view

**Folded line**:
The one dim line Claude Code draws in place of a finished run of tool calls, counting them (`Read 2 files`, `Ran 1 shell command`).
_Avoid_: count line, group line, summary line

**Call row**:
A tool call's own row in the full view: its bullet, the tool's name and its input (`● Bash(python --version)`).
_Avoid_: tool row, which is the main transcript's one-row call

**Theme hint**:
better-tui's one line on the status bar, shown when the theme is of the other kind from the terminal's background, recommending `auto`.
_Avoid_: the hint, theme warning; not the hint line, which is Claude Code's

**Symbol icons**:
The icons better-tui draws from ordinary Unicode symbols, which any font shows.
_Avoid_: Unicode set, plain icons

**Nerd Font icons**:
The richer icon set, drawn where a Nerd Font is recognised.
_Avoid_: NF icons, glyphs

**Word labels**:
The words the status bar draws in place of an icon (`Branch →`, `Repo →`). With no icons at all (no Nerd Font, no `⚷`), one arrow after the repo stands for `Branch →`: `Repo → owner/name → main`.

**Agent row**:
A subagent's row, drawn in the transcript and the task list: its head (its state in the transcript, the word `Subagent` in the task list), its agent chip, model and effort, what it is doing, how long it has run and the tokens it has used.

**Agent chip**:
An agent's name in black on a block of its colour, the colour the conversation's own chip for that agent takes.

**Turn-end line**:
The coloured line that closes each turn, with how long the turn took and when it finished.

### Review and checks

**Pre-merge review**:
The one round of review every pull request gets before it merges: Claude Code's built-in code review at high effort and Matt's code review, side by side on the same commit, with every finding checked against the code.
_Avoid_: PR review, code review (each names one of the two reviews it runs)

**Reviewed head**:
The pull-request commit a pre-merge review saw. It may merge on that review, and so may a later commit that only adds its fixes.

**Gate**:
The check that refuses a pull request's merge until a pre-merge review of its current head is recorded, and refuses a push to a pull request whose auto-merge is on.
_Avoid_: merge guard, pre-merge hook

**Live check**:
Proof on the real thing, a Claude Code or Windows Terminal window or this PC after an install, that a change looks and works as intended.
_Avoid_: smoke test, manual test

**Demo window**:
The separate Claude Code window a live check of Claude Code starts, captures and closes; never the user's own session.

**Burst**:
Several frames of the demo window taken a set time apart, during a running turn, so a live check can see an animation (a shimmer, a spinner word).
_Avoid_: sequence, video

**Engine**:
Claude Code itself, as the program this setup builds on and probes.
_Avoid_: harness, client

**Engine fact**:
A claim about how the engine behaves, settled from its installed binary or its mod API types, and tied to the version it was found in.

### The global layer

**Global layer**:
Everything this repo installs at user level, on every PC for every project: the template, the look, the global rules, the global skills, the saved workflows and the wiki. It also installs the lead plugin, the designer toolset and the two launchers.
_Avoid_: global config

**Global rules**:
The user-level rules file every session loads: the team-lead role and the few rules the model can't infer.
_Avoid_: global CLAUDE.md (that names the file, not what it holds), system prompt

**Team lead**:
The main agent of a session, which aligns with the user, plans, hands the building to subagents and remembers what each one taught it; in a project with a lead agent, that agent plays it. Short form: the lead.
_Avoid_: orchestrator, coordinator, chief of staff (the skill it loads)

**Brief**:
The message that starts a subagent: the goal, what is ruled out, the scope, and pointers to files, issues, commits and wiki pages instead of their content.
_Avoid_: prompt, instructions (an agent's instructions are its definition, not its brief)

**Grilling**:
Questioning the user, round by round, until the lead and the user share one understanding of a plan; each round asks its questions as chat text, each with a recommended answer, in the format of Matt's `grilling` skill.
_Avoid_: interview, Q&A

**Frontier**:
Every question in a grilling whose prerequisites are settled: what can be asked now without guessing at answers not yet heard.

**Plan lines**:
The three rules every plan follows, in the order of the global rules' Plans section: extremely concise, naming the agent for each step and which steps run in parallel, and ending with the questions still unresolved. The first and last are Matt Pocock's two, kept verbatim; the agent rule is this setup's own.

**Environment fix**:
A change to the setup itself (a rule, a skill, a hook, an agent) that removes friction a session hit, made only after the lead offers it and the user agrees.
_Avoid_: workaround

**Retro**:
A look back at a finished subagent session, worst problems first, to improve the setup; about one session in five gets one.

**SIM record**:
The wiki's record of one root-cause problem with the setup, holding every accepted attempt at fixing it: what was predicted before the change and what was observed after.
_Avoid_: lesson, postmortem

**Wiki**:
The private repo of dated decisions, findings and lessons the lead keeps, with a folder per project, shared pages for what holds across projects and one `sim/` store of SIM records for every project; it records history, not how things are now.
_Avoid_: memory, notes, docs

**DevOps manifest**:
One file in a project's repo that lists every feature with its lifecycle status (planned, being built, shipped, being removed, removed), any spec tied to it, owning area, what it does and needs, where it was decided and what replaces it, in an industry-standard format the project settles by research; every session reads it before proposing or changing a feature, grilling or briefing, and the workflow keeps it current.
_Avoid_: feature list, roadmap (the manifest records each feature's state, not the plan), glossary (that holds words; the manifest uses them as feature names)

**Advisor**:
A second model a session can consult before it reports done, switched on for one project only while the work needs it.

**Auto-memory**:
Claude Code's own memory across sessions, kept here for who the user is and how they want the agent to work.
_Avoid_: wiki (project history goes there)

### The designer

**Designer**:
A personal graphic-designer agent the user starts with the designer launcher, in any project, as the session's main agent: it interviews, draws in SVG, reviews its renders, exports icon sets and edits pictures through Photoshop.
_Avoid_: design agent, art agent

**Design critic**:
The read-only agent the designer sends its finalists to, which judges them against a rubric and the user's taste words and changes no file.
_Avoid_: reviewer (a review here is the pre-merge one)

**Designer launcher**:
The `designer` command every shell gets, which starts a session as the designer with the designer settings.
_Avoid_: alias, shortcut

**Designer plugin**:
claude-setup's own plugin holding the designer, the design critic and their skills, loaded only by the designer launcher.

**Third-party designer plugins**:
Other authors' plugins installed at user level but turned off there, turned on only in designer sessions.
_Avoid_: designer plugins (that is claude-setup's own), design plugins

**Designer toolset**:
Everything only a designer session loads: the designer plugin and the third-party designer plugins.
_Avoid_: designer kit

**Taste notes**:
The user's dated picks and rejections, with reasons, kept in the synced OneDrive folder so both PCs' designers know them; a preference becomes a rule only when it recurs.
_Avoid_: preferences, memory (auto-memory is Claude Code's own)

### The project toolset

**Project toolset**:
Everything a lead agent loads that other sessions don't: its settings, its project plugin, the lead plugin and the roster.

**Lead agent**:
A project's own team lead: its agent file, its settings file and its project plugin, started by the lead launcher.
_Avoid_: project lead, main agent

**Lead session**:
A running session of the lead agent; several may run at once in one project, each driving its own spec.
_Avoid_: lead instance, second lead

**Lead name**:
The name a lead session gets when it starts, `<project>-lead-<name>` in lowercase letters, digits and hyphens, which also names its live-check scratch folder and its wiki worktree.
_Avoid_: session name, tab name

**Machine-wide lock**:
The one lock on a PC that a merge to main, an install and a live-check capture each run under, so that no two of them, from any lead session, overlap.
_Avoid_: merge lock, install lock, global lock

**Lead launcher**:
The `lead` command every shell gets, which starts the current project's lead agent.
_Avoid_: alias, shortcut

**Lead plugin**:
claude-setup's skills every lead agent loads.

**Project plugin**:
A project's own skills, loaded only by its lead agent.

**Matt's plugin**:
Matt Pocock's skills, on in every CLI session.

**Project trims**:
The skills a project's lead agent turns off for its own sessions, on top of the ones the template turns off everywhere.

**Spec**:
An issue that describes a whole piece of work (the problem, the solution, the user stories and the decisions) and is split into tickets.
_Avoid_: PRD, plan

**Ticket**:
An issue under a spec, small enough for one agent to build; tickets with no open blocker can run at the same time.
_Avoid_: task, story

**Integration branch**:
The branch a spec's tickets merge into, so that work built in parallel comes together before one pull request takes it to main; it is checked out in its integration worktree.
_Avoid_: feature branch

**Integration worktree**:
The worktree where a spec's integration branch is checked out, and where its merger works.
_Avoid_: spec checkout

**Roster**:
The subagents made for one project, each defined for a job that recurs in its history.
_Avoid_: team, agent pool

**Builder**:
A roster agent that changes the repo for one ticket, test first, in a worktree of its own.

**Scout**:
A read-only roster agent that finds facts about the engine or the platform and keeps its notes outside the repo.

**Verifier**:
A roster agent that checks work rather than writing it: live checks, the shell matrix and test runs.

**Merger**:
The roster agent that brings finished tickets into the integration branch, working in its integration worktree.
