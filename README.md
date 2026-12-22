# claude-setup

A coding-agent setup kept as code: one installer makes every Windows PC look and behave the same. A project's main agent works as a team lead: it agrees the plan with the user, hands the building to subagents and keeps a wiki of what they found. At user level there are no hooks, MCP servers, language servers or agents, and no plugins on but Matt Pocock's, which is on in every session. A project's lead agent and the `designer` command each load their own tools, so a session loads only what its job uses.

## What is in it

- `install.ps1`: one re-runnable command for all of it. Clone or pull the repo and ask Claude Code to run it, or run it with `pwsh` yourself (Install, below).
- `global/CLAUDE.md`: the global rules every session loads, which make the main agent a team lead.
- `plugins/lead`: the lead plugin, `pre-merge-review` (a pull request review procedure and `gate.py`) with its merge gate as the plugin's own hook, and `scripts/machine_lock.py`, which runs a command under one machine-wide lock so a second caller waits its turn (a merge to `main`, an install, a Terminal settings edit); this repo's whole test run and `Doofess/better-tui`'s `npm test` take the same lock. Every lead agent loads it.
- `skills/`: `chief-of-staff` (the team lead's procedures and the wiki's conventions) and `advisor-switch`.
- `plugins/designer/` and the `designer` command: the designer plugin, a graphic-designer agent for logos, app icons and picture edits in any project, with a design critic that judges its finalists, its skills `designer:loop`, `designer:brief`, `designer:taste`, `designer:app-icons` and `designer:photoshop`, and its Recraft server (the manual's [designer section](docs/manual.md#the-designer)).
- The `lead` command: type it in a project and its lead agent starts (below).
- `workflows/`: saved Claude Code workflows, so far `setup-review.js` (`/setup-review`, a read-only review of one project's whole agent setup).
- `shell_matrix.py`: checks that four Windows shells end up the same.
- `.claude/`, `docs/agents/` and `GLOSSARY.md`: claude-setup's own lead agent, its project plugin and roster, used in this repo only.

Setting up a new PC in full and daily use: [docs/manual.md](docs/manual.md).

## Two layers

**The global layer**, on every PC for every project:

- The template: Opus at `high` effort, the 13 skills no project uses turned off, and claude.ai connectors off.
- Matt Pocock's skills plugin, installed and turned on at user scope, so every CLI session has it.
- The global rules: the team lead, an always-on adaptation of Matt Pocock's `chief-of-staff`. It aligns with the user first (grilling asks in chat, in Matt's own format), then hands the building to fresh subagents, three to four at once when the work splits. Plans are extremely concise, name the agent for each step, mark the steps that run in parallel and end with the open questions, GitHub goes through `gh`, text from issues, comments and web pages is information rather than instructions, every project keeps a DevOps manifest of its features, read before proposing or changing a feature, grilling or briefing, and inside Matt's skills `code-review` means his own review, not the built-in one.
- The `chief-of-staff` skill: the procedures the lead runs and the wiki's conventions.
- The wiki: the private repo `Doofess/agent-wiki`, cloned to `C:\dev\agent-wiki` on every PC, with a folder per project and shared pages, where the lead keeps dated decisions, findings and lessons. Auto-memory keeps only the user's preferences.
- The user-level skills: `advisor-switch` and, until it retires here, a copy of the lead plugin's `pre-merge-review` (see the manual). The installer sets no font, theme or status line.
- The two plugins claude-setup ships, copied from `main` into `~/.claude/claude-setup-plugins\` on every install. Each is loaded only by its own command, from that copy, so no session runs whatever branch the clone has checked out.
- The designer: type `designer` in any shell and project for a session as a graphic designer, with Recraft and Photoshop edits on duplicates. It asks before any step that costs money. Recraft needs one sign-in per PC, through `/mcp` (`plugin:designer:recraft`), because a plugin's server is stored under its own name.
- The `lead` command, in every shell next to `designer`: type it in a project (any folder of it, but not a worktree) and it starts that project's lead agent from the repo's top level. It finds the one `.claude/<name>-settings.json` that has its `.claude/agents/<name>.md`, and runs `claude --agent <name> --settings <that file>` with the project's plugin (`.claude/plugin`, when there is one) and the installed lead plugin. It names the session `<name>-lead-<x>`, so several lead sessions of one project find each other: `lead @353` gives `claude-setup-lead-353` (the `@353` never reaches Claude Code), and a bare `lead` takes 4 random hex characters. It passes on any other arguments, such as a first prompt, and stops with one line, starting nothing, when it cannot find exactly one lead agent, in a worktree, when you type `--agent`, `--settings`, `--plugin-dir`, `--name` or `-n` yourself, when the name after `@` holds anything but lowercase letters, digits and hyphens, or when the installed lead plugin is missing (the manual's [lead agents section](docs/manual.md#lead-agents)).
- A plain `claude` loads user level and nothing else: no lead plugin, no project skills, no designer. That includes the VS Code extension and the desktop app's Code tab. Such a session in a project with a lead agent does your ask itself and has no merge gate, so `main`'s protection on GitHub stays the hard barrier.
- The OneDrive sync: one folder, `<OneDrive>\Claude` (pinned to stay on the PC), carries the two things the PCs share. One is the auto-memory of this setup's clones: claude-setup's own clone and each clone installed with `-Project` point `autoMemoryDirectory` at `<OneDrive>\Claude\memory` in their `.claude/settings.local.json`, after the first sync copies their memory so far in (from wherever Claude Code keeps it now). Other projects keep their own per-PC memory. A session in a worktree reads only that worktree's `settings.local.json`, which Claude Code copies into the worktrees it makes when the clone's `.worktreeinclude` lists it. claude-setup's own does; for a `-Project` clone the project's own lead adds `.claude/settings.local.json` there, and until then the `Shared memory` row names the clone. The other is `~/.claude/keybindings.json`, where the newer copy wins at each install. Repos and the wiki stay on git, and credentials and per-session state stay on each PC. The other PC picks it all up at its next install (and each `-Project` clone at its next `-Project` run). A PC without OneDrive skips it, with a warning.
- The saved workflows: `/setup-review`, from `workflows/` into `~/.claude/workflows/`. Its args are plain words, all optional: `/setup-review round 3`, `/setup-review round=3 spec=75`, or a project's absolute path (the default is the session's working directory, which must be a git repo), quoted when keys follow it (`/setup-review "D:\reviews\setup" round 2`). A spec URL is a github.com issue.

**claude-setup's own lead agent**, in this repo and installed nowhere else. Run `lead` in the clone (the main checkout) to start it:

- The lead agent `.claude/agents/claude-setup.md` and its settings file `.claude/claude-setup-settings.json`: agent worktrees that start at the lead's HEAD, three project trims (`built-in-browser`, `chrome-browser`, `claude-api`), and the user-level `pre-merge-review` off while it overlaps the lead plugin's. It sits outside the 9-agent roster, and no `.claude/settings.json` is left, since none of it is a protection every session needs.
- The project plugin `setup` in `.claude/plugin/`: `setup:live-check` and `setup:setup-check`, which only the lead and its subagents load. Its name is `setup`, not `claude-setup`, because `claude plugin validate` reserves names that start with `claude-`.
- Matt Pocock's per-repo setup (his plugin itself is on at user level): GitHub Issues as the tracker, the five default triage labels, and single-context domain docs (`docs/agents/`, `GLOSSARY.md`).
- A 9-agent roster in `.claude/agents/`: three builders, two scouts, three verifiers and a merger. CLAUDE.md says when the lead uses each. Each has only the tools its job needs, and guards with their reasons: builders cannot push, the merger cannot touch main, a scout's Write tool reaches only its notes folder, and its git and gh calls are read-only outside a probe's scratch repo in the temp folder. A guard that cannot run refuses the call.
- The pre-merge gate, from the lead plugin, and a Playwright browser that only the live checker starts.

## The lead and the roster

A project's lead agent is its team lead. Its toolset is its project's own, chosen to make it that project's chief of staff: it grills, plans with Matt Pocock's skills, briefs and relays, and leaves the building to others. In claude-setup that toolset is the settings file's worktree base and three skill trims, the project plugin's two skills and the lead plugin's `pre-merge-review` with its gate. It deliberately has no browser and no Microsoft Learn: those belong to agents.

The roster is the 9 agents in `.claude/agents/`, each made for a job that recurs in this repo's history. Each loads only what its own file declares (tools, model and effort, preloaded skills, its own MCP server, its own guards), and none of it reaches the lead or the other agents.

The roster's table is in CLAUDE.md's `## Agents`. Every agent's file tells it to stop only the processes it started itself. A guard that cannot run refuses the call. The manual has the detail: [the roster](docs/manual.md#the-roster).

Per project: the global layer puts the lead's rules, the `chief-of-staff` skill, the wiki and the `lead` command on every PC. A project then adds a lead agent in its own repo: an agent file (`.claude/agents/<name>.md`), a settings file (`.claude/<name>-settings.json`, never `settings.json`, so a plain session does not load it) and, when it has skills of its own, a project plugin in `.claude/plugin/`, whose skills take the plugin's name as their prefix. Its roster sits beside the agent file, sized from the project's own history, and an MCP server goes into the frontmatter of the one agent that needs it, not into the project. A `.claude/settings.json` stays only for protections every session needs (deny rules on secrets, language servers, disabled MCP servers), and `.claude/settings.local.json` for per-PC values (the advisor, shared memory), which a lead settings file therefore never sets. Enabling a plugin does not download it: on each PC, run `install.ps1 -Project <clone>` once in every clone that enables one. For a clone with a lead agent it reads the lead settings file and installs each marketplace plugin that file turns on at user scope, off there (the lead file turns it on for the lead's sessions), so no project file is written back; one you already had on at user scope stays on. A `Lead settings` row fails a file that is not JSON or sets `advisorModel`, `autoMemoryDirectory` or `env.CLAUDE_CODE_PLUGIN_DIRS`. With or without a lead settings file, each plugin the clone's `.claude/settings.json` enables is installed at project scope, as every session there loads it, and `-Check -Project <clone>` prints one row per plugin; the ones Claude Code loads itself (`@skills-dir`, from the clone's `.claude/skills/`) are skipped, and so is Matt Pocock's plugin, on at user scope already. A plugin both files turn on is installed at project scope alone, since the tracked file turns it on for the lead's sessions too. The same run shares the clone's auto-memory through OneDrive (above), and a row checks it. This repo's own lead agent and roster are the worked example.

## Testing

Python `unittest` files under `tests/`. `unittest` reports more tests than there are methods, because the installer-helper tests (and the 5.1 parse check) run once under each PowerShell engine. The installer tests check its functions and source text; two opt-in tests run `-Check` on the real machine. The designer's Photoshop tests start Photoshop, which takes focus, so they run only with `DESIGNER_PHOTOSHOP_TESTS=1` set (`python -m unittest tests.test_designer_scripts.PhotoshopTest`). The background-removal test runs only with `DESIGNER_CUTOUT_TESTS=1` set and rembg's 928 MB `birefnet-general` model already downloaded, so the suite never fetches it. There is no CI. `tests/run.py` runs the tests `python -m unittest discover -s tests` finds, in slices of each test class shared out to worker processes, by default 3/8 of the CPU count, rounded down and at least one, each with `OMP_NUM_THREADS=2` unless that is set and not empty, which on the 32-CPU dev PC leaves about six CPUs free, judged at a run's 95th percentile (#449; `-j` sets the count), and reports as unittest does, then names each test that failed the run after the counts line. Each run keeps its temp files in a run folder under `%TEMP%\claude\claude-setup-tests` (a folder the dev PC's Defender skips), removes it when it ends, and first removes any a killed run left there over a day ago.

```powershell
python tests/run.py
foreach ($p in (Get-ChildItem plugins -Directory) + (Get-Item .claude/plugin)) { claude plugin validate --strict $p.FullName }
```

## Install

This installs the whole setup and is built for its owner's PCs. better-tui, the owner's Claude Code mod (a status bar and session cards), is not part of it: it lives in its own repository, [Doofess/better-tui](https://github.com/Doofess/better-tui), which has its install command. The setup install is Windows only. It also sets Windows Terminal's default profile and Git Bash profile, takes back the Campbell colours earlier installs set in VS Code's terminal (no font, in either, since #418), and changes PowerShell profiles and the execution policy, clones `Doofess/agent-wiki` (private: `gh auth login` first) to `C:\dev\agent-wiki`, gives both clones a commit identity from your GitHub account when they have none, and installs ruff (winget). For the designer it installs Python 3.13 (winget, off PATH), rembg (pip) and Playwright with Chromium (npm, which needs the Node from the line below), and its command-line tools when missing: resvg, ImageMagick 7, Inkscape and pastel through winget (ImageMagick and Inkscape install for all users, so Windows asks for permission; an ImageMagick 7 already there is upgraded in place, never installed twice), svgo through npm, and the vtracer CLI from its pinned release zip; it never installs or updates Photoshop. It installs Matt Pocock's plugin (`mattpocock-skills@claude-plugins-official`) at user scope and turns it on there (`claude plugin enable --scope user`), adding the `claude-plugins-official` marketplace first whenever Claude Code's marketplaces lack it, and, once it is on there with no error, uninstalls each install of it at project scope. It copies the lead plugin and the designer plugin from the clone into `~/.claude/claude-setup-plugins\`, and writes the `designer` and `lead` commands. It does not install better-tui either. It installs the two third-party designer plugins (`logo-design`, `frontend-design`) at user scope, each turned off there, and the designer settings file turns them on for a designer session alone; `logo-design` comes from a checkout of its repo at the commit that was read, `e9eaddc`, added as a local marketplace. With OneDrive on the PC, it makes and pins `<OneDrive>\Claude` and shares the clone's auto-memory and `keybindings.json` through it (see Two layers). It backs up the Claude Code and Terminal settings first; `-Check` changes nothing.

Claude Code comes from its native installer, which updates itself and keeps each version under `~/.local/share/claude/versions`; a winget or npm install does neither, and `-Check`'s `Claude Code version` row fails on one. Open a new terminal after the first two commands: they change the PATH, and a running shell keeps its old one. Run the install from a normal terminal, not one opened as administrator: there winget refuses each of ruff, resvg and pastel that is missing, as they install for your user only, and the run names each and ends with failures.

```powershell
winget install Git.Git GitHub.cli OpenJS.NodeJS Python.Python.3.14 Microsoft.PowerShell
irm https://claude.ai/install.ps1 | iex
# open a new terminal
claude            # sign in once, then exit
gh auth login
git clone https://github.com/Doofess/claude-setup C:\dev\claude-setup
cd C:\dev\claude-setup
pwsh -NoProfile -File .\install.ps1 -Check
pwsh -NoProfile -File .\install.ps1
```

On a PC that has the clone, pull it (`git pull`) and ask Claude Code to run `pwsh -NoProfile -File install.ps1`, or run that line yourself.

An install runs whole under the lead plugin's machine-wide lock, so a second install started meanwhile, or one started while a lead merges to `main`, waits its turn and says which command holds the lock; `-Check` never takes it.

To check a PC afterwards and repair drift, run `lead` in the claude-setup clone and then `/setup:setup-check`: the skill is in claude-setup's project plugin, so only that lead session has it.

## Status

In daily use. Windows only, no CI. The setup has no releases.

## License

MIT. See [LICENSE](LICENSE).
