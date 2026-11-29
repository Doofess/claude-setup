---
name: setup-check
description: Use when setting up this Claude Code configuration on a PC, after install.ps1, when the screen or behaviour differs between shells or PCs, or when the user asks whether the setup is right.
---

# Prove and repair the setup

Proves that every shell on this PC shows the same setup, and repairs what drifted. Run every command with the
PowerShell tool (`<repo>` is the clone path, with backslashes). Never edit the repo's files from this skill: drift on
the machine is fixed by the installer, not by editing the repo.

1. **Find the clone.** Read `repo` from `~/.claude/claude-setup-state.json`:
   `(Get-Content "$HOME\.claude\claude-setup-state.json" -Raw | ConvertFrom-Json).repo`.
   If the file or the key is missing, ask the user for the clone path (the installer records it on its next run).
   Read `flags` the same way (`(Get-Content "$HOME\.claude\claude-setup-state.json" -Raw | ConvertFrom-Json).flags`):
   the flags the last install ran with, such as `-KeepFont`. Missing means none.
2. **Check it is the main checkout.** Both must hold, else stop and ask for the main clone:
   - `git -C <repo> rev-parse --git-dir` prints the same as `git -C <repo> rev-parse --git-common-dir`
   - `git -C <repo> branch --show-current` prints `main`

   Never run a worktree's `install.cmd`: it repoints `CLAUDE_CODE_PLUGIN_DIRS` at the worktree.
3. **Fresh?** Run `git -C <repo> fetch -q`, then `git -C <repo> status -sb`. If main is behind, say so and run
   `git -C <repo> pull --ff-only` only after the user says yes.
4. **Prove.** Run `python -I "<repo>\shell_matrix.py"` (quoted: the path may hold spaces) with the PowerShell tool's
   timeout set to 600000 ms, because it takes a few minutes and the 2-minute default would cut it off. Every shell
   runs `install.cmd -Check`. Its last line is `shell matrix: all N shells match` (exit 0) or
   `shell matrix: K difference(s)` (exit 1). Quote the failing lines of the table.
5. **Repair.** For any FAIL run `& "<repo>\install.cmd"` with the `flags` from step 1 added (only `-KeepFont`,
   `-KeepScheme` and `-SkipFont`, so a repair never overwrites a font or scheme the user kept). Set the PowerShell
   tool's timeout to 600000 ms: a full install outlasts the 2-minute default. Then run step 4 again. If it still fails after one repair, show the rows and stop; do not loop.
6. **Hand over what the installer can't fix.** Name the row and give the exact command:

   | Row | Tell the user |
   |---|---|
   | Windows PowerShell policy pinned stricter than RemoteSigned by group policy | Their IT policy owns it and the installer can't change it. Ask the administrator, or use PowerShell 7. |
   | A shell is missing and winget couldn't install it | `winget install Microsoft.PowerShell`, `winget install Git.Git` or `winget install Microsoft.WindowsTerminal`, then step 5. |
   | Claude Code not signed in | Run `claude` and sign in. |
   | GitHub CLI not signed in (`agent-wiki` reads `unreachable`) | `gh auth login`, then step 5. |
   | `agent-wiki` reads `kept` (dirty, ahead, diverged or detached) | Their own work, left alone: commit and push it with `git -C <wiki> ...`. |
   | `agent-wiki` reads `kept` (behind) | Nothing to do: the other PC pushed, and the next full install fast-forwards it. |

7. **Clean slate.** The `cleanSlate` key in the state file (read it like `repo` in step 1) must equal `$cleanSlateId` in
   the clone's `install.ps1` (another value is an older reset), and `cleanSlateSteps` must be gone (it lists the steps
   of an unfinished reset). Then `claude plugin list --json` must show no user-scope plugin besides the ones the
   installer leaves alone: `@builtin` (Claude Code's own), `@inline` (session) and `@synced` (claude.ai); `~/.claude/skills`
   must hold every folder of `<repo>\skills` (and claude.ai's `synced`), with no `underwater-photoshop`, `find-skills`
   or `codex`; `~/.claude/agents` must hold no file; `~/.claude/settings.json` must have no `hooks`, `enabledPlugins` or
   `deniedMcpServers`. A missing key or a leftover means the one-time reset did not finish: repair with step 5 and read
   its `Clean slate` lines. A plugin or agent the user adds on purpose later is theirs; report it, do not remove it.
8. **Global layer.** The matrix's `Global rules file`, `Saved workflows`, `agent-wiki`, `Pre-merge gate` and
   `Matt Pocock plugin` rows cover it; confirm by hand:
   - `~/.claude/CLAUDE.md` exists and is byte for byte `<repo>\global\CLAUDE.md` (the installer writes it every run):
     `(Get-FileHash "$HOME\.claude\CLAUDE.md").Hash -eq (Get-FileHash "<repo>\global\CLAUDE.md").Hash`.
   - Each `<repo>\workflows\*.js` is byte for byte the same name in `~/.claude/workflows` (written every run; any
     other file there is the user's own): a missing or different one is a repair with step 5.
   - The wiki clone `<wiki>` is `C:\dev\agent-wiki` on every PC, wherever `<repo>` is: `git -C <wiki> status -sb`
     shows `main...origin/main` with no changes and nothing ahead (behind is fine: the next full install fast-forwards it).
   - `~/.claude/skills/pre-merge-review/gate.py` exists. A project's gate hook ends in `; exit 0`, so without the
     script every merge goes through unchecked: repair with step 5.
   - `claude plugin list --json`, run in `<repo>`, lists `mattpocock-skills@claude-plugins-official` at `project`
     scope with no `errors` (an install for one checkout covers its worktrees; a clone at another path needs its own).
     Without it the builders lose their preloaded `tdd`, with only a debug-log warning. Repair with step 5, or by hand
     in `<repo>`: `claude plugin install mattpocock-skills@claude-plugins-official --scope project`, after
     `claude plugin marketplace add anthropics/claude-plugins-official --scope user` when
     `claude plugin marketplace list --json` lacks `claude-plugins-official`. That install rewrites the tracked
     `.claude/settings.json` (key order and line endings); step 5 puts its bytes back itself. After a by-hand install,
     leave the restore (`git -C <repo> checkout -- .claude/settings.json`) to the user or the lead as a report line,
     warning that it drops any local edits to that file.
9. **Done only when step 4 exits 0.** Quote its last line verbatim. Restart notes: Windows Terminal picks up profile
   changes live (a new tab is enough); Claude Code needs a restart for `settings.json` changes, so tell the user to
   restart it if step 5 ran.
