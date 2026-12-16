---
name: setup-check
description: Use when setting up this Claude Code configuration on a PC, after install.ps1, when the screen or behaviour differs between shells or PCs, or when the user asks whether the setup is right.
---

# Prove and repair the setup

Proves every shell on this PC shows the same setup, and repairs drift. Run every command with the PowerShell tool
(`<repo>` is the clone path, with backslashes). Never edit the repo's files here: the installer repairs the machine.

1. **Find the clone.** Read `repo` from `~/.claude/claude-setup-state.json`:
   `(Get-Content "$HOME\.claude\claude-setup-state.json" -Raw | ConvertFrom-Json).repo`.
   If the file or the key is missing, ask the user for the clone path (the installer records it on its next run).
   Read `flags` the same way (`(Get-Content "$HOME\.claude\claude-setup-state.json" -Raw | ConvertFrom-Json).flags`):
   the flags the last install ran with, such as `-KeepFont`. Missing means none.
2. **Check it is the main checkout.** Both must hold, else stop and ask for the main clone:
   - `git -C <repo> rev-parse --git-dir` prints the same as `git -C <repo> rev-parse --git-common-dir`
   - `git -C <repo> branch --show-current` prints `main`

   Never run a worktree's `install.ps1`: it puts the branch's skills and rules on the PC.
3. **Fresh?** Run `git -C <repo> fetch -q`, then `git -C <repo> status -sb`. If main is behind, say so and run
   `git -C <repo> pull --ff-only` only after the user says yes.
4. **Prove.** Run `python -I "<repo>\shell_matrix.py"` (quoted: the path may hold spaces) with the PowerShell tool's
   timeout set to 600000 ms, because it takes a few minutes and the 2-minute default would cut it off. Every shell
   runs the clone's `install.ps1 -Check -Json` under PowerShell 7. Its last line is `shell matrix: all N shells match` (exit 0) or
   `shell matrix: K difference(s)` (exit 1). Quote the failing lines of the table.
5. **Repair.** For any FAIL run `pwsh -NoProfile -File "<repo>\install.ps1"` with the `flags` from step 1 added (only `-KeepFont`
   and `-SkipFont`, so a repair never overwrites a font the user kept). Set the PowerShell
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
   | `Photoshop` reads `kept` (`not installed`) | Nothing to do: the designer's Photoshop edits need the PC that has it. On this PC it still cuts out with `cutout.py` (rembg) and resizes or converts with ImageMagick. The installer only reads which Photoshop is newest, and never installs or updates it. |
   | `Status line command` reads `kept` | Nothing to do: another app's status line, kept by the installer. Name its command from the row's Actual as theirs. |

7. **Clean slate.** The `cleanSlate` key in the state file (read it like `repo` in step 1) must equal `$cleanSlateId` in
   the clone's `install.ps1` (another value is an older reset), and `cleanSlateSteps` must be gone (it lists the steps
   of an unfinished reset). Then `claude plugin list --json` must show no user-scope plugin besides `better-tui@rotemgrinhut`, the designer plugins
   (`Get-DesignerPlugins` in `install.ps1`), Matt's, the state file's `leadPlugins` (from `-Project`; missing means none)
   and the ones the installer leaves alone: `@builtin` (Claude Code's own), `@inline` (session) and `@synced` (claude.ai);
   `~/.claude/skills` must hold every folder of `<repo>\skills` with a `SKILL.md`, and `pre-merge-review`, with
   claude.ai's `synced` allowed but never required, since the template's sync switches move synced skills and plugins to
   `.trash` at the next launch (Claude Code 2.1.340, the setting's description), and no `underwater-photoshop`, `find-skills` or `codex`, nor `app-icon`, `designer-app-icons`, `designer-brief`, `designer-loop`, `designer-photoshop`, `designer-taste` or `setup-check` (the `Retired skills`
   row: step 5 backs them up and removes them); `~/.claude/agents` no `designer.md` or `design-critic.md` (`Retired agents`);
   `~/.claude/settings.json` must have no `deniedMcpServers`, and in `enabledPlugins` only Matt's and `better-tui@rotemgrinhut` as `true` and the
   designer plugins and `leadPlugins` as `false`. A missing key or a leftover means the one-time reset did not finish:
   repair with step 5 and read its `Clean slate` lines. A plugin or agent the user adds on purpose later is theirs, and
   so is every `hooks` entry in `settings.json` (the user's or another app's): report each one and leave it. This prints
   each hook's event, matcher and command, one per line, in either engine (keys that differ only in case make it throw:
   fix those first, as the `Claude Code settings` row names them):
   `(Get-Content "$HOME\.claude\settings.json" -Raw -Encoding UTF8 | ConvertFrom-Json).hooks.PSObject.Properties | ForEach-Object { $e = $_.Name; foreach ($m in $_.Value) { foreach ($k in $m.hooks) { "$e | $($m.matcher) | $($k.command)" } } }`.
8. **Global layer.** The matrix's `Global rules file`, `Saved workflows`, `agent-wiki`, `Repo commit identity`, `Wiki commit identity`,
   `Pre-merge gate`, `Matt Pocock plugin` and the OneDrive sync's `OneDrive folder`, `Shared memory`, `Keybindings sync` and `Memory conflicts` rows cover it (the last four read kept without OneDrive); confirm by hand:
   - `~/.claude/CLAUDE.md` exists and is byte for byte `<repo>\global\CLAUDE.md` (the installer writes it every run):
     `(Get-FileHash "$HOME\.claude\CLAUDE.md").Hash -eq (Get-FileHash "<repo>\global\CLAUDE.md").Hash`.
   - Each `<repo>\workflows\*.js` is byte for byte the same name in `~/.claude/workflows` (written every run; any
     other file there is the user's own): a missing or different one is a repair with step 5.
   - The wiki clone `<wiki>` is `C:\dev\agent-wiki` on every PC, wherever `<repo>` is: `git -C <wiki> status -sb`
     shows `main...origin/main` with no changes and nothing ahead (behind is fine: the next full install fast-forwards it).
   - `git -C <repo> config user.name` and `user.email`, and the same in `<wiki>`, each print a value, or the builders'
     commits in `<repo>` and the lead's in the wiki fail. A missing one is a repair with step 5: it sets `<repo>`'s from the GitHub
     account `gh` is signed in to (`<id>+<login>@users.noreply.github.com`), then copies it to the wiki. If gh is signed out, the row names what the user types: `gh auth login`, then `pwsh -NoProfile -File "<repo>\install.ps1"`.
   - `~/.claude/skills/pre-merge-review/gate.py` exists. A project without a lead agent wires it as a gate hook that ends
     in `; exit 0`, so without the script every merge there goes through unchecked: repair with step 5.
   - `claude plugin list --json` lists `mattpocock-skills@claude-plugins-official` at `user` scope, enabled, with no
     `errors` (the `Matt Pocock plugin` row). Without it the builders lose their preloaded `tdd`, with only a debug-log
     warning. Repair only with step 5; if the row still fails, report it for the user.
   - The lead's rows, each a repair with step 5: a copy unlike `plugins\lead` on the clone's `main` fails `Lead plugin copy` (the
     copy `lead` loads); a file unlike the installer's `Lead launcher`; a shell that runs another `lead` or none its own
     row, `lead in Windows PowerShell`, `lead in PowerShell 7`, `lead in Git Bash` or `lead in cmd`. Then run
     `pwsh -NoProfile -File "<repo>\install.ps1" -Check -Project "<repo>"`: its `Lead settings` row fails when claude-setup's
     `.claude/claude-setup-settings.json` is not JSON, sets `advisorModel`, `autoMemoryDirectory` or
     `env.CLAUDE_CODE_PLUGIN_DIRS`, or has no `.claude/agents/claude-setup.md` beside it: a repo change, so report it.
   - The designer's rows, each a repair with step 5. A missing tool fails `resvg`, `ImageMagick 7`, `Inkscape` (both need
     the user to accept Windows' prompt), `pastel`, `svgo`, `vtracer`, `Python 3.13`, `rembg` or `Playwright`; a file unlike
     the installer's fails `Designer settings`, `Designer launcher` or `Designer plugin copy`; a missing folder `Taste notes folder`;
     a designer plugin not installed or not off at user scope, or `logo-design-skill` not from its checkout at the pin,
     `Designer plugins`; a shell that runs another `designer` or none its own row, `designer in Windows PowerShell`, `designer in PowerShell 7`,
     `designer in Git Bash` or `designer in cmd` (each reads PATH from the registry, so `not found` after step 5 is a real failure).
9. **Done only when step 4 exits 0.** Quote its last line verbatim. Restart notes: Windows Terminal picks up profile
   changes live (a new tab is enough); Claude Code needs a restart for `settings.json` changes, so tell the user to
   restart it if step 5 ran.
