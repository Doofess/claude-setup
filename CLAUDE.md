# claude-setup (this repo)

## What lives where
- Installed globally by `install.ps1`: root `settings.json`, `statusbar.py`, `skills/`, `themes/`, `mods/session-cards`. No plugins, agents, hooks, MCP servers, language servers or global CLAUDE.md: the setup is a clean slate.
- This repo's own project config, never installed: `.claude/settings.json` (skill overrides, claude.ai connectors off, the pre-merge gate hook), `.mcp.json` (Playwright) and the `live-check` skill.

## Tools in this repo
- Web: WebSearch, and WebFetch through the `web-fetch` agent.
- Browser: the `playwright` MCP server (`.mcp.json`: `@playwright/mcp` at a fixed version through `npx`, headless Edge, profile in memory, no sign-ins). Its tools are deferred: load them with ToolSearch. It reads and writes files only inside the repo; a screenshot without a file name lands in `.playwright-mcp/` (gitignored). The first start on a PC downloads it; if that times out, reconnect it in `/mcp`.
- Claude Code's own window is not a web page: screenshot it with `live-check`, never Playwright.
- Skills: `skillOverrides` turns off what this repo never uses. A skill takes its bare name (`docx`), except `anthropic-skills:deep-research`, which needs the qualified one (2.1.332). Check a change with `claude -p "list your skill names"` from the repo; print mode leaves out the interactive-only skills (the `artifact-*` ones, kept on here), so check those in an interactive session.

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
