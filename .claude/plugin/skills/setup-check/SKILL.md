---
name: setup-check
description: Use when setting up this Claude Code configuration on a PC, after an install, when the screen or behaviour differs between shells or PCs, or when the user asks whether the setup is right.
---

# Prove and repair the setup

Proves the shells the setup covers on this PC show the same setup, by the check of the installer in charge here, and
repairs drift with that installer. Never edit the repo's files here: the installer repairs the machine.

- Each command runs as written in PowerShell, bash and zsh: use the PowerShell tool on Windows and the Bash tool elsewhere,
  where `python` is typed `python3`. `<repo>` is the clone's full path.
- Read a JSON file with the Read tool. One that is there and cannot be read is a finding: name it, never fall back to another.
- A run that moves to the background is not over: wait for its completion notice, then read its output.

1. **Find the clone and the installer in charge.** `<repo>` is `repo` in `~/.claude/claude-setup-state.json`. If the file or
   the key is missing, ask the user for the clone path (the installer records it on its next run). In charge is:
   - `install.py`, where `~/.claude/claude-setup.json` exists, and on every PC that is not Windows. The steps below are
     written for it.
   - `install.ps1`, on a Windows PC without that file, which is no fault there. Read
     `<repo>/.claude/plugin/skills/setup-check/install-ps1.md` now: it holds that PC's commands and rows for steps 4 to 8.
     Leave `install.py` alone: a run of it moves the PC over, which is the user's decision, and its check fails for the
     missing file alone.
2. **Check it is the main checkout.** Both must hold, else stop and ask for the main clone:
   - `git -C "<repo>" rev-parse --git-dir` prints the same as `git -C "<repo>" rev-parse --git-common-dir`
   - `git -C "<repo>" branch --show-current` prints `main`. If the user says it is off `main` on purpose, go on, and add
     `--any-checkout`, which is no choice about this PC, to every `install.py` command below: the check's repairs then
     carry it too.

   Never run a worktree's installer: it puts the branch's skills and rules on the PC.
3. **Fresh?** Run `git -C "<repo>" fetch -q`, then `git -C "<repo>" status -sb`. If main is behind, say so and run
   `git -C "<repo>" pull --ff-only` only after the user says yes.
4. **Prove.** Run `python -I "<repo>/shell_matrix.py"` with the tool's timeout set to 600000 ms, as a slow PC outlasts the
   2-minute default. Each shell it compares runs the check of the installer in charge: Windows PowerShell, PowerShell 7,
   Git Bash and cmd on Windows, the person's own shell and PowerShell 7 elsewhere. The verdict is the line that starts
   `shell matrix:`, either `all N shells match` (exit 0) or `K difference(s)` (exit 1) with each difference under it:
   quote those lines. Two kinds of column are no difference: `missing`, a shell this PC lacks, and, off
   Windows, `not compared`, a bash or zsh that is not the person's own, whose startup files the setup leaves alone.

   The table holds statuses alone. For any FAIL, run `python "<repo>/install.py" --check --json` once: it gives each row's
   `expected` and `actual`, and a failing one's `repair`. A difference no row explains (a shell's error, another `claude` or
   `python` in one shell) has no repair here: report it as the matrix words it.
5. **Repair.** Where a failing row's `repair` is to run `install.py`, run `python "<repo>/install.py"`, with the same
   timeout. One run repairs every such row but `Per-PC config`, which is step 6's. On Windows, where a tool's row reads
   `not found`, first tell the user that Windows may ask for their permission. Then run step 4 again. If it still fails
   after one repair, show the rows and stop; do not loop. Run it plain, as each flag is an answer of the user's: when it
   stops for a choice or for files of theirs, it has written nothing, so hand over what it says.
6. **Hand over what the installer can't fix.** Name the row and give the exact command:

   | Row | Tell the user |
   |---|---|
   | Any failing row whose `repair` is not that run alone | Its `repair`, word for word (the `sudo` commands for a missing tool on Ubuntu or Debian among them), then step 4. |
   | `Per-PC config` reads `this PC is not set up yet` or `not chosen yet` | The choices are theirs: `python "<repo>/install.py"` in a terminal asks for each. |
   | A shell is missing on Windows and step 5 couldn't install it (without Git Bash, `Python for the merge gate` reads `kept`, and merges go through unchecked) | `winget install Microsoft.PowerShell`, `winget install Git.Git` or `winget install Microsoft.WindowsTerminal`, then step 5. |
   | Claude Code not signed in | Run `claude` and sign in. |
   | GitHub CLI not signed in, as `gh auth status` says (`agent-wiki` reads `missing` where the wiki was never cloned, else `unreachable`; a commit identity not set yet fails with it) | `gh auth login`, then step 5. |
   | `agent-wiki` reads `kept` (dirty, ahead, diverged or detached) | Their own work, left alone: commit and push it with `git -C "<wiki>" ...`, `<wiki>` as in step 8. |
   | `agent-wiki` reads `kept` (behind) | Nothing to do: the other PC pushed, and the next full install fast-forwards it. |
   | `Photoshop` reads `kept` (`not installed`) | Nothing to do: the designer's Photoshop edits need the PC that has it. On this PC it still cuts out with `cutout.py` (rembg) and resizes or converts with ImageMagick. The installer only reads which Photoshop is newest, and never installs or updates it. |
   | Any other row that reads `kept` | Nothing to repair: it is their own, or this PC has no use for it. Pass on what its `actual` leaves to them: two copies to make one of (`Memory conflicts`), a new terminal or login, a project's clone that is gone. |

7. **User level.** Read the user-scope plugins in `claude plugin list --json`, `enabledPlugins` in
   `~/.claude/settings.json` and `~/.claude/agents`. What the setup put there has a row in the check. The rest:

   | What | Expected | A gap's repair |
   |---|---|---|
   | The user's own `better-tui@rotemgrinhut`; `@builtin` (Claude Code's own), `@inline` (session) and `@synced` (claude.ai) plugins; claude.ai's `synced` skill; `~/.claude/skills/.trash` and `~/.claude/plugins/.trash` | allowed, never required (the template's sync switches move synced skills and plugins to `.trash` at the next launch, Claude Code 2.1.340) | none: fine as it is |
   | Any other plugin, `enabledPlugins` entry or agent, a `deniedMcpServers` list, every `hooks` entry in `settings.json` | the user's or another app's | none: report each one and leave it |

   This prints each hook, one per line: its event, matcher and type, then its command, URL, prompt, or MCP server and tool:
   `python -X utf8 -I -c "import json, pathlib; [print(event, group.get('matcher', ''), hook.get('type'), ' '.join(' '.join(str(hook[key]) for key in ('command', 'args', 'url', 'prompt', 'server', 'tool') if key in hook).split()), sep=' | ') for event, groups in json.loads((pathlib.Path.home() / '.claude/settings.json').read_text('utf-8-sig')).get('hooks', {}).items() for group in groups for hook in group.get('hooks', [])]"`
8. **Global layer.** Account for each of these rows of the check, whatever it reads:
   - On every PC: `Global rules file`, `Global skills`, `Saved workflows`, `Matt Pocock plugin`, `agent-wiki`, and
     `Repo commit identity` and `Wiki commit identity`, which hold each clone's git name and email.
   - `Pre-merge gate` and `Python for the merge gate`. Report a failure of either first: merges then go through unchecked.
   - `Synced folder`, `Shared memory`, `Keybindings sync` and `Memory conflicts`, where the config names a `syncedFolder`;
     without one the check has none of them.
   - One set for each folder in the config's `projects`, each row named by the folder: `<folder>: Lead settings` and so on.
     A FAIL of its settings is a change to that project's files, so report it.
   - `claude.ai sync` and `Model settings`. A FAIL of the first says which switch lets claude.ai's skills and plugins back
     into every session.

   `<wiki>` is `wikiFolder` in `~/.claude/claude-setup.json`. Where that gives none, say so: the PC is not set up.
9. **Done only when step 4 exits 0.** Quote its `shell matrix:` line verbatim. Restart notes: Windows Terminal picks up
   profile changes live (a new tab is enough); Claude Code needs a restart for `settings.json` changes, so tell the user to
   restart it if step 5 ran.
