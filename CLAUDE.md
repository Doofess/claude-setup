# claude-setup (this repo)

## What lives where
- The global layer, installed on every PC by the installer in charge there (Install, below): root `settings.json` (the template), `skills/` (`chief-of-staff` among them), the saved workflows in `workflows/` (as `~/.claude/workflows/`), the designer plugin in `plugins/designer/` (the designer toolset: the designer, the design critic, the five `designer:` skills and Recraft in its `.mcp.json`, loaded only by the `designer` command), and `global/CLAUDE.md` as `~/.claude/CLAUDE.md`, the global rules (the team lead, plans, `gh`, outside text, public writing, the DevOps manifest, which `code-review`). It also clones the wiki: `install.ps1` `Doofess/agent-wiki` to `C:\dev\agent-wiki`, `install.py` the one the PC's config names. No hooks, MCP servers, language servers or agents at user level, and no plugins but Matt Pocock's (on at user scope), the user's own better-tui (the status bar and the session cards, built in its own repository, `Doofess/better-tui`, whose marketplace a user installs it from as `better-tui@rotemgrinhut`; `install.ps1` neither installs nor updates it, and `install.py` installs it once, where the person chose it, and never updates it) and the third-party designer plugins (installed at user scope, off there, on only through `~/.claude/designer-settings.json`), so Recraft starts only in a session that loads the designer plugin; `-Project`, `--project` with `install.py`, adds a lead settings file's plugins there too, off (recorded in the state file, under `leadPlugins`, by `install.py` under `parts`, `project`), on only in that lead's sessions.
- This repo's own project config, never installed: its lead agent `.claude/agents/claude-setup.md`, which the `lead` command starts from the main checkout with `.claude/claude-setup-settings.json` (agent worktrees based on the lead's HEAD, three skill trims, the user-level `pre-merge-review` off while it overlaps the lead plugin's), the project plugin `setup` in `.claude/plugin/` (`setup:live-check` and `setup:setup-check`, which only the lead and its subagents load; not `claude-setup`, as `claude plugin validate` reserves names starting with `claude-`) and the install's copy of the lead plugin; the 9-agent roster in `.claude/agents/` and its hook scripts in `.claude/hooks/` (see Agents). There is no `.mcp.json`: no MCP server starts with a session.
- A plain `claude` here loads user level alone: no gate (`main`'s protection stays the barrier), no project skills, no worktree base; the global rules' Scope says what it does.
- The plugins claude-setup ships, in `plugins/`: `plugins/lead`, the lead plugin, the one source of `pre-merge-review`, with the merge gate as the plugin's own hook (`hooks/hooks.json`) and the machine-wide lock command `scripts/machine_lock.py` (its usage: run it with no arguments); and `plugins/designer`, the designer plugin, above.
- The two installers (Install, below): `install.ps1`, and `install.py` with its modules in `installer/`. `.github/` holds CI alone (Tests, below).
- Matt's per-repo setup: the Agent skills block below, `docs/agents/` and `GLOSSARY.md`. Use the glossary's terms.
- The DevOps manifest the global rules keep: `devops-manifest.toml` at the root, checked against `devops-manifest.schema.json` by `tests/test_devops_manifest.py`.

## Tools in this repo
- Web: WebSearch, and WebFetch through the `web-fetch` agent.
- Browser: only the `live-checker` agent has one, the Playwright MCP server written into its own file as `browser` (`@playwright/mcp` at a fixed version through `npx`, headless Edge, profile in memory, no sign-ins). It starts with that agent and stops with it; the lead has no browser tool, so dispatch `live-checker` for a web page or a rendered picture. The first start on a PC downloads it.
- Claude Code's own window is not a web page: `live-checker` screenshots it with the `setup:live-check` skill, never the browser.
- Microsoft's docs: only the `platform-scout` agent has the Microsoft Learn MCP server (remote, no install, no key), written into its own file.
- Skills: the template turns off the 13 skills no project uses (the three `artifact-*` ones among them, beside its `Artifact` tool denies, #302); the lead settings file's `skillOverrides` turns off three more, `built-in-browser` and `chrome-browser` (the browser here is the live checker's Playwright) and `claude-api`. Both levels' overrides apply, key by key (2.1.346), so never repeat a template key in the lead file; no override reaches a plugin skill. A skill takes its bare name (`docx`), except `anthropic-skills:deep-research`, which needs the qualified one (2.1.332). Check a change with `claude -p --disallowedTools Agent --permission-mode dontAsk --agent claude-setup --settings .claude/claude-setup-settings.json --plugin-dir .claude/plugin --plugin-dir plugins/lead "list your skill names"` from the checkout: the arguments `lead` passes, with the checkout's own lead plugin. Print mode leaves out the interactive-only skills, so check those in an interactive session.
- Matt Pocock's skills: the `mattpocock-skills@claude-plugins-official` plugin, which the installer in charge installs and turns on at user scope on every PC (`install.ps1` then uninstalls his project-scope installs); its check's `Matt Pocock plugin` row fails while it is not on there. Call them by their qualified names (`/mattpocock-skills:to-spec`).

## Agent skills

### Issue tracker

GitHub Issues on `Doofess/claude-setup`, through `gh`; pull requests are not a request surface. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels, each named after its role: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` at the root, and `docs/adr/`. See `docs/agents/domain.md`.

### Ticket routing
<!-- Why: added for the roster, outside Matt's setup, which rewrites this block in place when re-run: keep this subsection. -->

Each ticket stays inside one builder's area, as the roster table under `## Agents` draws the areas, so one spawn builds it. Its title starts with that area ("Installer:", "Skills:", "Docs:"). Slice vertically within an area; a slice that crosses areas becomes one ticket per area, each green at its own seams on the integration branch, joined by "Blocked by" edges.
- The slice's end-to-end check is an acceptance criterion of its last ticket, the one the others block, checked at that builder's seams.
- A code ticket's own doc lines stay in that ticket, with its builder: in a public file (a README, the manual), only cuts and fact-only changes (`public-writing.md` in the `chief-of-staff` skill); new or reworded prose there goes to the lead as facts for its brief.
- So does its new test module's seam line, under that builder's own `## Standing seams`.
- A file no builder owns goes where `NO_BUILDER` in `tests/test_roster.py` sends it, by the reason beside it.
- Research is no ticket: the lead does it or has it done (a scout for a Claude Code, Windows, macOS or Linux fact, an Explore agent for the codebase, WebSearch or the `web-fetch` agent for the web), and files what lasts in the wiki.

## Tests
- `python tests/run.py`: the tests `python -m unittest discover -s tests` finds, shared out to worker processes, by default 3/8 of the CPU count, rounded down and at least one, each with `OMP_NUM_THREADS=2` unless that is set and not empty, which on the 32-CPU dev PC leaves about six CPUs free, judged at a run's 95th percentile (#449); `-j` sets the count. A whole run (no `-p` or `--list`) first takes the lead plugin's machine-wide lock, by the installed `machine_lock.py` (skipped where that copy is absent, and inside a command that holds the lock), then its own whole-run lock, so it never overlaps `Doofess/better-tui`'s `npm test`, a merge to main or an install (#487). Each run keeps its temp files in a run folder under `%TEMP%\claude\claude-setup-tests`, on macOS and Linux `claude-setup-tests-<uid>` in the temp folder (`RUN_PY_TEMP` names another parent) and removes it at its end (#476). One module: `python -m unittest tests.<module> -q`.
- The suite needs Python 3.11 or later (`tests/test_devops_manifest.py` reads TOML with `tomllib`), the floor `-Check`'s `Python version` row holds and `ruff.toml`'s target follows.
- Helpers more than one test module needs (the Git Bash lookup, frontmatter and section reading, loading a module by path, writing a fixture file, PNG helpers) live in `tests/support.py`, which a module imports bare after putting its own folder on `sys.path`; add a new shared one there (#507). The new installer's tests share a scratch PC of their own, `tests/installer_harness.py` (#522).
- Each plugin and the project plugin, with Bash: `for p in plugins/*/ .claude/plugin/; do claude plugin validate --strict "$p" || exit 1; done` (a manifest warning exits 1; the plugin-directory warnings, no icon on each and no privacy policy URL on the designer's, do not fail it).
- CI (`.github/workflows/ci.yml`) runs the suite and these validates on Ubuntu, macOS and Windows, on every pull request and every commit on `main`, which does not require it yet (#512). Its `install` job runs `install.py` for real on each of the three, signed in to nothing, by `.github/real_install.py`, whose `MAY_FAIL` names what may fail there, each with its reason (#541). `tests/test_install.py` skips off Windows, as one skip for all its tests; any other test that needs Windows skips there by itself, its reason naming what it needs, and the rest pass on all three (#518).

## Install
- Two installers, one in charge of each PC: `install.ps1` until `install.py` first runs there, which writes the PC's config, `~/.claude/claude-setup.json`; from then on `install.py`, and `install.ps1` refuses every run but `-Check`, `-Project` included, and names the matching new command (#534).
- Only from main, after merging: `pwsh -NoProfile -File install.ps1`, or `python install.py` where that is in charge (`python3` where that is the PC's only name for it). A worktree's install would put the branch's skills and rules on the PC, so every run but `-Check` (`--check`) refuses (exit 1, one line) from a worktree or a checkout off `main`, unless `-AnyCheckout` (`--any-checkout`) makes it deliberate (#470).
- `install.ps1` must parse under Windows PowerShell 5.1. The tests check it under both engines (`ParseTest_powershell` and `ParseTest_pwsh` in `tests/test_install.py`).
- `-Check` and `--check` never change anything.
- `install.py`, its successor for Windows, macOS and Linux (spec #512), is being built beside it and installs only the rules, skills, workflows, settings template, tools (the GitHub CLI, PowerShell 7, ruff), Matt Pocock's plugin, better-tui, the `lead` command (in `~/.local/bin`, with the lead plugin's copy) and, on Windows where the config says so, the designer (the `designer` command beside `lead`) with its tools, sets up the terminals on Windows, clones the wiki, sets a commit identity missing in either clone, shares memory and keybindings and, for each project's clone named once with `--project`, installs the plugins it turns on, shares its memory and sets its commit identity so far, by what the PC's config, `~/.claude/claude-setup.json`, says (its keys are in `installer/config.py`). Its first run on a PC `install.ps1` set up offers that PC's choices as its defaults and, where nobody is at a terminal, takes them unasked (`installer/parts/move.py`). Until the owner moves a PC (#544), only `install.py --check` is for a real one, where it says that the PC is not set up yet.

## The main checkout
Every session keeps the main checkout on `main` and clean: several lead sessions start there at once, each driving its own spec (ADR 0005), so a change goes through a worktree and a pull request.

## Engine facts
- Binary: `~/.local/share/claude/versions/<version>` on every system, search it with `rg -a -b` (`-b` prints each match's byte offset).
- Types: `bundled-skills/<version>/*/plugin-authoring/types/claude-code.d.ts` in Claude Code's temp folder: `$LOCALAPPDATA/Temp/claude/` on Windows, `/tmp/claude-<uid>/` on macOS, `${TMPDIR:-/tmp}/claude-<uid>/` on Linux; `CLAUDE_CODE_TMPDIR` replaces the part before `claude`. The macOS and Linux paths of both are read from the docs, not run (2026-12-23).
- The `setup:live-check` skill's `engine.ps1` finds and searches both on all three systems; its demo-window capture is Windows only.

## Agents
The roster: 9 agents in `.claude/agents/`, each made for a job that recurs in this repo's history; `tests/test_roster.py` pins them. How the lead runs them, and the guards each carries, are in the lead's own file, `.claude/agents/claude-setup.md`.

| Agent | Model, effort | The lead uses it |
|---|---|---|
| `installer-dev` | Opus, high | for a ticket on `install.ps1`, the new cross-platform installer (`install.py`, its modules in `installer/`), its setup guide (`SETUP.md`), CI (`.github/`), the template (`settings.json`), `terminal/`, `shell_matrix.py` or the lint config (`ruff.toml`) |
| `skill-writer` | Opus, high | for a ticket on a skill or its script (`skills/`, `.claude/`), a plugin (`plugins/`: the lead plugin `plugins/lead/`, the designer plugin `plugins/designer/`), a hook script, a saved workflow (`workflows/`), the suite runner (`tests/run.py`, `tests/test_runner.py`), `global/CLAUDE.md` or this file (`CLAUDE.md`) |
| `docs-writer` | Sonnet, medium | when the docs are the ticket (`README.md`, `docs/`: placing the writing Project's text, cuts, fact-only changes, a restructure, pictures, and writing `docs/agents/` and the ADRs); a code ticket's doc lines belong to its builder |
| `engine-scout` | Sonnet, medium | before a design leans on something Claude Code does, after an engine update, or when an agent lever misbehaves |
| `platform-scout` | Sonnet, medium | before the installer leans on how Windows (Windows Terminal, PowerShell, Git Bash, VS Code, winget), macOS (Homebrew, its shells) or Linux (Ubuntu and Debian, apt) behaves, or when two PCs differ |
| `live-checker` | Sonnet, medium | when a builder reports "needs a live check" (when and where: the lead's `## Flow`; its brief names the lead's session name, as its project folders are the lead's, in `C:\dev\livecheck-scratch\<lead name>`, one check needing them at a time, as `empty_scratch.py` empties all of it), and for docs pictures |
| `machine-checker` | Sonnet, medium | after every install, for a pending live check (the lead's `## Flow`), after a merge that touches the installer, or when shells or PCs differ; it repairs only when the brief says "repair" |
| `test-runner` | Haiku, low | for a suite's result when no builder or merger is already running it |
| `merger` | Sonnet, medium | each time a builder reports done and the live checks its worktree shows have passed (the lead's `## Flow`): it merges the branch into the integration branch, runs the suite and the plugin validates, and pushes only when told |
