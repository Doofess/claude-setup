# claude-setup (this repo)

## What lives where
- The global layer, installed on every PC by `install.ps1`: root `settings.json` (the template), `statusbar.py`, `skills/` (`chief-of-staff` among them), `themes/`, `mods/session-cards`, and `global/CLAUDE.md` as `~/.claude/CLAUDE.md`, the global rules (the team lead, grilling, plans, `gh`, which `code-review`). It also clones the wiki, `Doofess/agent-wiki`, to `C:\dev\agent-wiki`. No plugins, agents, hooks, MCP servers or language servers at user level.
- This repo's own project config, never installed: `.claude/settings.json` (Matt Pocock's plugin, three skill trims, claude.ai connectors off, the pre-merge gate hook), `.mcp.json` (Playwright), the `live-check` skill, and the 11-agent roster in `.claude/agents/` (see Agents).
- Matt's per-repo setup: the Agent skills block below, `docs/agents/` and `GLOSSARY.md`. Use the glossary's terms.

## Tools in this repo
- Web: WebSearch, and WebFetch through the `web-fetch` agent.
- Browser: the `playwright` MCP server (`.mcp.json`: `@playwright/mcp` at a fixed version through `npx`, headless Edge, profile in memory, no sign-ins). Its tools are deferred: load them with ToolSearch. It reads and writes files only inside the repo; a screenshot without a file name lands in `.playwright-mcp/` (gitignored). The first start on a PC downloads it; if that times out, reconnect it in `/mcp`.
- Claude Code's own window is not a web page: screenshot it with `live-check`, never Playwright.
- Skills: the template turns off the 11 skills no project uses; this repo's `skillOverrides` turns off three more, `built-in-browser` and `chrome-browser` (the browser here is Playwright) and `claude-api`. Both levels' overrides apply here, key by key (2.1.332), so never repeat a template key in the project. A skill takes its bare name (`docx`), except `anthropic-skills:deep-research`, which needs the qualified one (2.1.332). Check a change with `claude -p "list your skill names"` from the repo; print mode leaves out the interactive-only skills (the `artifact-*` ones, kept on here), so check those in an interactive session.
- Matt Pocock's skills: the `mattpocock-skills@claude-plugins-official` plugin, enabled at project scope in `.claude/settings.json`, so only this repo's sessions load it. Call them by their qualified names (`/mattpocock-skills:to-spec`).

## Agent skills

### Issue tracker

GitHub Issues on `Doofess/claude-setup`, through `gh`; pull requests are not a request surface. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels, each named after its role: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` at the root, and `docs/adr/` from the first ADR on. See `docs/agents/domain.md`.

## Tests
- `python -m unittest discover -s tests -q`
- `claude plugin test mods/session-cards` and `claude plugin validate mods/session-cards` (its one plugin-directory warning is pre-existing).

## Install
- Only from main, after merging: `pwsh -NoProfile -File install.ps1`. A worktree's install repoints `CLAUDE_CODE_PLUGIN_DIRS`.
- `install.ps1` must parse under Windows PowerShell 5.1. The tests check it under both engines (`ParseTest_powershell` and `ParseTest_pwsh` in `tests/test_install.py`).
- The first run on a PC does the one-time clean-slate reset (`cleanSlate` key in `~/.claude/claude-setup-state.json`); `-Check` never changes anything.

## Flow
- Work in worktrees under `.claude/worktrees/`, open a PR, run the `pre-merge-review` skill, then `gh pr merge <PR url> --squash --delete-branch --match-head-commit <full headRefOid>` (the reviewed head, so a commit pushed after the review cannot merge with it).
- The gate hook in `.claude/settings.json` refuses that merge until `gate.py record` holds a review of the PR's head. It finds `gh pr merge` anywhere in a command's text, quoted or as data, so write such text with the file tool. It needs `~/.claude/skills/pre-merge-review/gate.py` (from `install.ps1`) and `python` on PATH; without them it lets every command run.
- Leave the worktree directory before merging, or its removal fails.

## Engine facts
- Binary: `$USERPROFILE/.local/share/claude/versions/<version>`, search it with `rg -a`.
- Mod API types: `$LOCALAPPDATA/Temp/claude/bundled-skills/<version>/*/plugin-authoring/types/claude-code.d.ts`.
- The `live-check` skill does both, plus the demo-window capture.
