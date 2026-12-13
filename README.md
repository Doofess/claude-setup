# claude-setup

A coding-agent setup kept as code: one installer makes every Windows PC look and behave the same. Every session's main agent works as a team lead: it agrees the plan with the user, hands the building to subagents and keeps a wiki of what they found. At user level there are no hooks, MCP servers or language servers, no agents but the designer and its design critic, and no plugins but Matt Pocock's, on in every session, and the designer's, off in every session but a designer one; a project adds the ones it uses.

![Claude Code's status bar: repo, branch, model and effort, a context meter, 5-hour and 7-day plan meters with reset times, session cost and session time](docs/images/statusbar.png)

## What is in it

- `install.ps1`: one re-runnable command for all of it, plus the terminal's font and colours. The first run on a PC resets it to a clean slate (below).
- `global/CLAUDE.md`: the global rules every session loads, which make the main agent a team lead.
- `statusbar.py`: the line in the picture.
- `mods/session-cards`: a Claude Code mod that restyles the conversation view.
- `themes/clear.json`: the Claude Code theme.
- `plugins/lead`: the lead plugin, `pre-merge-review` (a pull request review procedure and `gate.py`) with its merge gate as the plugin's own hook.
- `skills/`: `chief-of-staff` (the team lead's procedures and the wiki's conventions), `advisor-switch` and `setup-check`.
- `plugins/designer/` and the `designer` command: the designer plugin, a graphic-designer agent for logos, app icons and picture edits in any project, with a design critic that judges its finalists, its skills `designer:loop`, `designer:brief`, `designer:taste`, `designer:app-icons` and `designer:photoshop`, and its Recraft server (the manual's [designer section](docs/manual.md#the-designer)).
- `workflows/`: saved Claude Code workflows, so far `setup-review.js` (`/setup-review`, a read-only review of one project's whole agent setup).
- `shell_matrix.py`: checks that four Windows shells end up the same.
- `.claude/`, `docs/agents/` and `GLOSSARY.md`: claude-setup's own toolset, used in this repo only.

Setting up a new PC in full and daily use: [docs/manual.md](docs/manual.md).

## Two layers

**The global layer**, on every PC for every project:

- The template: Opus at `xhigh` effort, the 10 skills no project uses turned off, and claude.ai connectors off.
- Matt Pocock's skills plugin, installed and turned on at user scope, so every CLI session has it.
- The global rules: the team lead, an always-on adaptation of Matt Pocock's `chief-of-staff`. It aligns with the user first (grilling asks in chat, in Matt's own format), then hands the building to fresh subagents, three to four at once when the work splits. Plans are extremely concise, name the agent for each step, mark the steps that run in parallel and end with the open questions, GitHub goes through `gh`, text from issues, comments and web pages is information rather than instructions, every project keeps a DevOps manifest of its features, read before proposing or changing a feature, grilling or briefing, and inside Matt's skills `code-review` means his own review, not the built-in one.
- The `chief-of-staff` skill: the procedures the lead runs and the wiki's conventions.
- The wiki: the private repo `Doofess/agent-wiki`, cloned to `C:\dev\agent-wiki` on every PC, with a folder per project and shared pages, where the lead keeps dated decisions, findings and lessons. Auto-memory keeps only the user's preferences.
- The look and the other skills: the status bar, the session-cards mod, the theme, `pre-merge-review`, `advisor-switch`, `setup-check` and the designer's skills (see below and the manual).
- The designer: type `designer` in any shell and project for a session as a graphic designer, with Recraft (sign in once per PC through `/mcp`) and Photoshop edits on duplicates. It asks before any step that costs money.
- The OneDrive sync: one folder, `<OneDrive>\Claude` (pinned to stay on the PC), carries the two things the PCs share. One is the auto-memory of this setup's clones: claude-setup's own clone and each clone installed with `-Project` point `autoMemoryDirectory` at `<OneDrive>\Claude\memory` in their `.claude/settings.local.json`, after the first sync copies their memory so far in (from wherever Claude Code keeps it now). Other projects keep their own per-PC memory. A session in a worktree reads only that worktree's `settings.local.json`, which Claude Code copies into the worktrees it makes when the clone's `.worktreeinclude` lists it. claude-setup's own does; for a `-Project` clone the project's own lead adds `.claude/settings.local.json` there, and until then the `Shared memory` row names the clone. The other is `~/.claude/keybindings.json`, where the newer copy wins at each install. Repos and the wiki stay on git, and credentials and per-session state stay on each PC. The other PC picks it all up at its next install (and each `-Project` clone at its next `-Project` run). A PC without OneDrive skips it, with a warning.
- The saved workflows: `/setup-review`, from `workflows/` into `~/.claude/workflows/`. Its args are plain words, all optional: `/setup-review round 3`, `/setup-review round=3 spec=75`, or a project's absolute path (the default is the session's working directory, which must be a git repo), quoted when keys follow it (`/setup-review "D:\reviews\setup" round 2`). A spec URL is a github.com issue.

**claude-setup's own toolset**, installed nowhere else:

- Matt Pocock's per-repo setup (his plugin itself is on at user level): GitHub Issues as the tracker, the five default triage labels, and single-context domain docs (`docs/agents/`, `GLOSSARY.md`).
- An 11-agent roster in `.claude/agents/`: five builders, two scouts, three verifiers and a merger. CLAUDE.md says when the lead uses each. Each has only the tools its job needs, and guards with their reasons: builders cannot push, the merger cannot touch main, a scout's Write tool reaches only its notes folder, and its git and gh calls are read-only outside a probe's scratch repo in the temp folder. A guard that cannot run refuses the call.
- Three project trims (`built-in-browser`, `chrome-browser`, `claude-api`), claude.ai connectors off, the pre-merge gate, and a Playwright browser that only the live checker starts.

## The lead and the roster

The main session is the team lead. Its toolset is its project's own, chosen to make it that project's chief of staff: it grills, plans with Matt Pocock's skills, briefs and relays, and leaves the building to others. In claude-setup that toolset is three skill trims, claude.ai connectors off, the pre-merge gate and agent worktrees that start at the lead's HEAD (`.claude/settings.json`). It deliberately has no browser and no Microsoft Learn: those belong to agents.

The roster is the 11 agents in `.claude/agents/`, each made for a job that recurs in this repo's history. Each loads only what its own file declares (tools, model and effort, preloaded skills, its own MCP server, its own guards), and none of it reaches the lead or the other agents.

| Agent | Job | Model, effort | Loads with it |
|---|---|---|---|
| `statusbar-dev` | builds a status bar ticket | Sonnet, high | `tdd`, edit check, builder guard |
| `mod-dev` | builds a session-cards mod ticket | Opus, high | `tdd`, `plugin-authoring`, edit check, builder guard |
| `installer-dev` | builds an installer ticket | Opus, high | `tdd`, edit check, builder guard |
| `skill-writer` | builds a skill, agent file, hook or rules ticket | Opus, high | `tdd`, `writing-for-agents`, edit check, builder guard |
| `docs-writer` | builds a docs ticket | Sonnet, medium | builder guard |
| `engine-scout` | reads Claude Code's facts, read-only | Sonnet, medium | web tools, `live-check`, notes-only Write, read-only git guard |
| `platform-scout` | reads the Windows side, read-only | Sonnet, medium | web tools, Microsoft Learn server, notes-only Write, read-only git guard |
| `live-checker` | looks at a real window or page | Sonnet, medium | `live-check`, Playwright browser (six tools), read-only git guard |
| `machine-checker` | checks this PC's setup | Sonnet, medium | `setup-check`, read-only git guard |
| `test-runner` | runs the suites | Haiku, low | `Bash` and `Read` only, read-only git guard |
| `merger` | merges finished tickets | Sonnet, medium | edit check, merger git guard |

Every agent also loads the guard that stops no process but a live-check demo window. A guard that cannot run refuses the call. The manual has the detail: [the roster](docs/manual.md#the-roster).

Per project: the global layer puts the lead's rules, the `chief-of-staff` skill and the wiki on every PC. A project then adds its own lead toolset (its `.claude/settings.json`: plugins at project scope, skill trims, gate hooks) and a roster sized from its own history. An MCP server goes into the frontmatter of the one agent that needs it, not into the project. Enabling a plugin does not download it: on each PC, run `install.ps1 -Project <clone>` once in every clone that enables one. It installs each marketplace plugin (`<name>@<marketplace>`) the clone's `.claude/settings.json` enables at project scope for that clone, and `-Check -Project <clone>` prints one row per plugin; the ones Claude Code loads itself (`@skills-dir`, from the clone's `.claude/skills/`) are skipped, and so is Matt Pocock's plugin, on at user scope already. A clone with a lead agent (`.claude/<name>-settings.json` and `.claude/agents/<name>.md`) has that lead settings file read instead: its plugins go to user scope, off there, and a `Lead settings` row fails a file that is not JSON or sets `advisorModel`, `autoMemoryDirectory` or `env.CLAUDE_CODE_PLUGIN_DIRS`. The same run shares the clone's auto-memory through OneDrive (above), and a row checks it. This repo's own lead toolset and roster are the worked example.

## The engineered parts

The settings template sets `bypassPermissions` and turns off its warning, so Claude Code runs commands without asking, and `remoteControlAtStartup`, so every session can be driven from claude.ai or the phone. It keeps claude.ai's synced skills and synced plugins out of every Claude Code session on the PC (the CLI, the desktop app's Code tab, Remote Control); only claude.ai chat (web and desktop) keeps them (`syncClaudeAiSkills: false`, `syncClaudeAiPlugins: false`). By Claude Code 2.1.340, the setting's description, only `false` is honoured and a project's `.claude/settings.json` is not read for them; in user settings the synced skills and plugins are hidden and moved to `~/.claude/skills/.trash` and `~/.claude/plugins/.trash` at the next launch (turning sync back on downloads them again, it does not restore them), and in `.claude/settings.local.json` or `--settings` they are hidden for that workspace or run only. It turns claude.ai connectors off in every CLI session and its subagents (`disableClaudeAiConnectors: true`, the owner's choice of 2026-12-13), which also turns off Claude in Chrome's tab reading and `/schedule`'s connector setup there. Matt Pocock's plugin is not in the template: every run installs it and turns it on at user scope (`claude plugin enable --scope user`), since a template `enabledPlugins` would replace the PC's whole list, the designer plugins' off switches with it, and uninstalls each install of it at project scope, putting back the clone's `.claude/settings.json` the uninstall rewrites. It runs the main agent on Opus at `xhigh` effort and turns off the 10 skills no project uses (`skillOverrides`, `deep-research` under its qualified name `anthropic-skills:deep-research`). Besides those it holds only the look (status line, theme, session-cards mod) and preferences (fullscreen `tui`, `editorMode`, the auto-compact window, 400k tokens for Opus 5.5 and 300k for other models, update channel and a few others); every other setting is Claude Code's default. On every run the installer also writes the global rules file and keeps the wiki clone current (below).

### Clean slate

`install.ps1` resets a PC once (the `cleanSlate` key in `~/.claude/claude-setup-state.json`, written only when nothing failed; after a failure the next run repeats only the failed steps): it uninstalls every user-scope plugin but Matt Pocock's and every marketplace but `claude-plugins-official`, deletes `~/.claude/agents/*` and the old `~/.claude/CLAUDE.md`, removes the Kotlin language server and its Path entry, drops two toggles from `~/.claude.json`, and writes `~/.claude/settings.json` fresh from the template. The same run then writes the new `~/.claude/CLAUDE.md` from `global/CLAUDE.md`. Plugins installed at project scope are listed with the command to run in their project, except Matt Pocock's, which every run uninstalls at project scope itself. The designer plugins are installed after the reset, on every run, so it never takes them away. The run's backup holds the agents, the old global CLAUDE.md, `settings.json`, `~/.claude.json`, the state file and the plugin and marketplace records first; the plugins themselves, the retired skill folders, `~/.claude/photo-edit` and the Kotlin server are not backed up. The reset is functions with the `claude` CLI and every path as parameters, tested against a fake CLI, a scratch folder and a scratch registry key under both PowerShell engines.

### Global rules and the wiki

Every run copies `global/CLAUDE.md` to `~/.claude/CLAUDE.md` when it is missing or differs, after the clean slate, and puts the file it replaces in the run's backup. It copies each `workflows/*.js` into `~/.claude/workflows/` when it is missing or differs, where Claude Code loads user-level saved workflows (2.1.332), and never touches another file there; `-Check` has a `Saved workflows` row for them. It deletes the retired skill folders `~/.claude/skills/app-icon` and the five `designer-*` ones, and the retired agent files `~/.claude/agents/designer.md` and `design-critic.md` (the designer plugin replaced them), after copying each into the run's backup; `-Check` has a `Retired skills` and a `Retired agents` row, each a FAIL while one is there. It copies the lead plugin and the designer plugin into `~/.claude/claude-setup-plugins\`, the copies the launchers load, so no session runs a branch the clone has checked out, and the lead plugin's `pre-merge-review` into `~/.claude/skills/` until it retires there; `-Check` has a row for each copy. It clones the private `Doofess/agent-wiki` to `C:\dev\agent-wiki`, whatever folder the claude-setup clone is in, when it is missing, through git with GitHub CLI's credentials, and fast-forwards it when it is clean and behind. A clone with uncommitted changes or unpushed commits is reported and left exactly as it is. A fresh clone has no commit identity and neither PC has a global one, so it gives the claude-setup clone a `user.name` and `user.email` in its own `.git/config` from the GitHub account `gh` is signed in to (the noreply address, `<id>+<login>@users.noreply.github.com`), then gives the wiki clone the same when it has none of its own, so the builders' and the lead's commits work; it never overwrites a value either clone has. `-Check` reads both without writing (the wiki's remote through `git ls-remote`) and has a row for each, plus one for each clone's commit identity and one that the pre-merge gate script is installed; a wiki that is only behind reads `kept` there, since the next full run fast-forwards it. It also installs the linters the builders' check hooks run, when missing: ruff through winget and the pinned Biome through `npm ci` in the clone (a worktree uses its main checkout's, as the edit check does), each with its own row. It installs the designer's local tools when missing, each with its own row too: Python 3.13 for this user, kept off PATH so `python` does not change (`py -3.13` reaches it), rembg under it, and Playwright with Chromium in `%LOCALAPPDATA%\designer-tools`. It installs the designer itself on every run: `~/.claude/designer-settings.json` (`effortLevel: high`), the `designer` command in `%LOCALAPPDATA%\designer-tools\bin` on your user Path (`designer.cmd` for cmd and both PowerShells, an extensionless `designer` script for Git Bash, each running `claude --agent designer:designer --settings <that file> --plugin-dir <the designer plugin's copy>` with whatever you type after it, or with `/designer:loop` when nothing is), and the taste-notes folder `<OneDrive>\Claude\designer`; `-Check` has a row for each, and one per shell for the file that shell runs when you type `designer`. The functions take their paths and git as parameters; the tests run them on a fixture rules file and a scratch bare remote (an empty one too) under both PowerShell engines, and check that a second run and `-Check` change no byte.

### Pre-merge review gate

`plugins/lead/skills/pre-merge-review/gate.py` (standard-library Python) is a `PreToolUse` hook script that refuses `gh pr merge` until `gate.py record` has stored a review for the PR's current head commit, and the merge must pass that commit as `--match-head-commit`. It refuses the same merge through `gh api` too: the REST `pulls/<n>/merge` endpoint (pinned by `-f sha=` in the same call) and a GraphQL `mergePullRequest`, `enablePullRequestAutoMerge` or `enqueuePullRequest` (pinned by `expectedHeadOid` in its own input). It also refuses `git push` while the branch's PR has auto-merge on. The lead plugin runs it as its own `PreToolUse` hook on `Bash|PowerShell|Monitor` (`plugins/lead/hooks/hooks.json`), ending in `; exit 0` so a PC without python is not blocked. The template has no hooks, so elsewhere the merge flow relies on the `pre-merge-review` skill alone until a project adds `python -I -S ~/.claude/skills/pre-merge-review/gate.py check; exit 0` as the same hook, as this repo's own `.claude/settings.json` does. `tests/test_pre_merge.py` runs the gate as a subprocess against a fake `gh` (quoting, `cd` tracking, records, the `gh api` spellings), and the plugin's hook command through Git Bash, and covers crashes, the time budget and pattern timing.

### Settings merge

After the first run the installer merges into each machine's own settings: `env` and `skillOverrides` entry by entry (the repo wins on its own keys, the machine's others stay; `CLAUDE_CODE_PLUGIN_DIRS` unioned), `modelSettings` model by model and key by key (so the per-model effort and window that `/effort` and `/autocompact` save stay, but Opus 5.5's window is the template's), `permissions` arrays unioned, `statusLine` set only when it is missing, its command is blank or not a string, runs the installed `~/.claude/statusbar.py`, or is the retired `statusline.py` one (another app's, a wrapper around `statusbar.py` or a `statusbar.py` elsewhere included, is kept, named in the install's output, and `-Check`'s `Status line command` row reads `kept`), everything else replaced. The skill overrides it wrote are recorded in `~/.claude/claude-setup-state.json`, so one the template later drops is removed again, unless the user has changed its value. The helpers are pure functions, tested under PowerShell 5.1 and 7 for identical output. A hand-written JSONC editor changes Windows Terminal's settings without losing the user's comments (9 test fixtures), and a second run leaves the file unchanged.

### Status bar

Claude Code runs `statusbar.py` every 60 s: session JSON in, one line out. The context meter reaches 100% at the auto-compact point. On a narrow terminal the least important pieces drop, any that still fit come back, and the dropped ones go through a per-session file to the mod, which draws them on the hint line. `tests/test_statusbar.py` covers it, from layout at several widths to remote URL parsing.

### Session-cards mod

`register.tsx` uses Claude Code's mod API for prompt cards, one-row tool calls and agent rows with model, effort, time and tokens. Its tests cover those rows and the hint-line placement.

## Testing

Python `unittest` files under `tests/`, and the mod's own test files. `unittest` reports more tests than there are methods, because the installer-helper tests (and the 5.1 parse check) run once under each PowerShell engine. The installer tests check its functions and source text; two opt-in tests run `-Check` on the real machine. The designer's Photoshop tests start Photoshop, which takes focus, so they run only with `DESIGNER_PHOTOSHOP_TESTS=1` set (`python -m unittest tests.test_designer_scripts.PhotoshopTest`). The background-removal test runs only when rembg's 928 MB `birefnet-general` model is already downloaded, so the suite never fetches it. There is no CI. `tests/run.py` runs the tests `python -m unittest discover -s tests` finds, in slices of each test class shared out to one worker process per CPU, and reports as unittest does.

```powershell
python tests/run.py
claude plugin test mods/session-cards
claude plugin validate --strict mods/session-cards
foreach ($p in Get-ChildItem plugins -Directory) { claude plugin validate --strict $p.FullName }
```

## Install

Windows only, built for its owner's PCs. It also changes Windows Terminal, VS Code's terminal, PowerShell profiles and the execution policy, clones `Doofess/agent-wiki` (private: `gh auth login` first) to `C:\dev\agent-wiki`, gives both clones a commit identity from your GitHub account when they have none, and installs ruff (winget) and the pinned Biome (`npm ci`, which needs the Node from the line below). For the designer it installs Python 3.13 (winget, off PATH), rembg (pip) and Playwright with Chromium (npm), and its command-line tools when missing: resvg, ImageMagick 7, Inkscape and pastel through winget (ImageMagick and Inkscape install for all users, so Windows asks for permission; an ImageMagick 7 already there is upgraded in place, never installed twice), svgo through npm, and the vtracer CLI from its pinned release zip; it never installs or updates Photoshop. It installs Matt Pocock's plugin (`mattpocock-skills@claude-plugins-official`) at project scope for the clone, adding the `claude-plugins-official` marketplace first whenever Claude Code's marketplaces lack it; one install covers the clone's worktrees. It installs the designer plugins (`logo-design`, `frontend-design` and a user-scope record of Matt's) at user scope, each turned off there, and the designer settings file turns them on for a designer session alone; `logo-design` comes from a checkout of its repo at the commit that was read, `e9eaddc`, added as a local marketplace. With OneDrive on the PC, it makes and pins `<OneDrive>\Claude` and shares the clone's auto-memory and `keybindings.json` through it (see Two layers). It backs up the Claude Code and Terminal settings first; `-Check` changes nothing. A PC that still has the old setup (plugins, agents, the old global `CLAUDE.md`, the Kotlin language server) is reset once on the first run.

Claude Code comes from its native installer, which updates itself and keeps each version under `~/.local/share/claude/versions`; a winget or npm install does neither, and `-Check`'s `Claude Code version` row fails on one. Open a new terminal after the first two lines: they change the PATH, and a running shell keeps its old one. Run the install from a normal terminal, not one opened as administrator: there winget refuses each of ruff, resvg and pastel that is missing, as they install for your user only, and the run names each and ends with failures.

```powershell
winget install Git.Git GitHub.cli OpenJS.NodeJS Python.Python.3.14
irm https://claude.ai/install.ps1 | iex
# open a new terminal
claude            # sign in once, then exit
gh auth login
git clone https://github.com/Doofess/claude-setup C:\dev\claude-setup
cd C:\dev\claude-setup
.\install.cmd -Check
.\install.cmd
```

## Status

In daily use. Windows only, no releases, no CI.

## License

MIT. See [LICENSE](LICENSE).
