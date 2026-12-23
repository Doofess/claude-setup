# A Windows PC whose installer in charge is install.ps1

What this PC adds to each step of [SKILL.md](SKILL.md), or has in place of it. Run each command here with the PowerShell
tool. `~/.claude/claude-setup.json` is expected to be missing on this PC: never report that as a fault.

## Step 4, Prove
The matrix runs the clone's `install.ps1 -Check -Json` in each shell it compares. For any FAIL run
`pwsh -NoProfile -File "<repo>\install.ps1" -Check -Json` once, in place of `install.py`: it gives each row's `expected` and
`actual`, and no `repair`.

## Step 5, Repair
For any FAIL run `pwsh -NoProfile -File "<repo>\install.ps1"`, with the timeout set to 600000 ms, in place of `install.py`.
Then run step 4 again. If it still fails after one repair, show the rows and stop; do not loop.

## Step 6, Hand over what the installer can't fix
These two rows beside the step's own:

| Row | Tell the user |
|---|---|
| Windows PowerShell policy pinned stricter than RemoteSigned by group policy | Their IT policy owns it and the installer can't change it. Ask the administrator, or use PowerShell 7. |
| `Status line command` reads `kept` | Nothing to do: another app's status line, kept by the installer. Name its command from the row's Actual as theirs. |

## Step 7, User level
Read `~/.claude/skills` too. These rows beside the step's own:

| What | Expected | A gap's repair |
|---|---|---|
| Matt's `mattpocock-skills@claude-plugins-official` | at user scope, `true` | step 5 |
| The designer plugins (`Get-DesignerPlugins` in `install.ps1`) | at user scope, `false` | step 5 |
| Each id in the state file's `leadPlugins` (beside `repo`; missing means none) | at user scope, `false` | `pwsh -NoProfile -File "<repo>\install.ps1" -Project "<clone>"`, `<clone>` the clone whose `.claude/<name>-settings.json` turns it on (`<repo>` for `claude-setup-settings.json`); with that clone unknown, report the id |
| `~/.claude/skills`: every folder of `<repo>\skills` with a `SKILL.md`, and `pre-merge-review` | present | step 5 |
| `~/.claude/skills`: `app-icon`, `designer-app-icons`, `designer-brief`, `designer-loop`, `designer-photoshop`, `designer-taste`, `setup-check` (`Retired skills`) | gone | step 5, which backs them up first |
| `~/.claude/agents`: `designer.md`, `design-critic.md` (`Retired agents`) | gone | step 5, which backs them up first |

## Step 8, Global layer
In place of the step's list. The check's `Global rules file`, `Saved workflows`, `agent-wiki`, `Repo commit identity`,
`Wiki commit identity`, `Pre-merge gate`, `Matt Pocock plugin`, `OneDrive folder`, `Shared memory`, `Keybindings sync` and
`Memory conflicts` rows cover it (the last four read `kept` without OneDrive). Confirm by hand:

- `~/.claude/CLAUDE.md` exists and is byte for byte `<repo>\global\CLAUDE.md` (the installer writes it every run):
  `(Get-FileHash "$HOME\.claude\CLAUDE.md").Hash -eq (Get-FileHash "<repo>\global\CLAUDE.md").Hash`.
- Each `<repo>\workflows\*.js` is byte for byte the same name in `~/.claude/workflows` (written every run; any other file
  there is the user's own): a missing or different one is a repair with step 5.
- `<wiki>` is `wikiFolder` in `~/.claude/claude-setup-state.json`. A PC whose last install came before that key has none:
  say so, take the folder the `agent-wiki` row's `expected` names, and the next full install records it.
  `git -C "<wiki>" status -sb` shows `main...origin/main` with no changes and nothing ahead (behind is fine: the next full
  install fast-forwards it).
- `Repo commit identity` and `Wiki commit identity` read `ok`, or the builders' commits in `<repo>` and the lead's in the
  wiki fail. A missing name or email is a repair with step 5: it sets `<repo>`'s from the GitHub account `gh` is signed in to
  (`<id>+<login>@users.noreply.github.com`), then copies it to the wiki. If gh is signed out, the row names what the user
  types: `gh auth login`, then `pwsh -NoProfile -File "<repo>\install.ps1"`.
- `~/.claude/skills/pre-merge-review/gate.py` exists. A project without a lead agent wires it as a gate hook that ends in
  `; exit 0`, so without the script every merge there goes through unchecked: repair with step 5.
- `claude plugin list --json` lists `mattpocock-skills@claude-plugins-official` at `user` scope, enabled, with no `errors`
  (the `Matt Pocock plugin` row). Without it the builders lose their preloaded `tdd`, with only a debug-log warning. Repair
  only with step 5; if the row still fails, report it for the user.
- The lead's rows, each a repair with step 5: a copy unlike `plugins\lead` on the clone's `main` fails `Lead plugin copy`
  (the copy `lead` loads); a file unlike the installer's `Lead launcher`; a shell that runs another `lead` or none its own
  row, `lead in Windows PowerShell`, `lead in PowerShell 7`, `lead in Git Bash` or `lead in cmd`. Then run
  `pwsh -NoProfile -File "<repo>\install.ps1" -Check -Project "<repo>"`: its `Lead settings` row fails when claude-setup's
  `.claude/claude-setup-settings.json` is not JSON, sets `advisorModel`, `autoMemoryDirectory` or
  `env.CLAUDE_CODE_PLUGIN_DIRS`, or has no `.claude/agents/claude-setup.md` beside it: a repo change, so report it.
- The designer's rows, each a repair with step 5. A missing tool fails `resvg`, `ImageMagick 7`, `Inkscape` (both need the
  user to accept Windows' prompt), `pastel`, `svgo`, `vtracer`, `Python 3.13`, `rembg` or `Playwright`; a file unlike the
  installer's fails `Designer settings`, `Designer launcher` or `Designer plugin copy`; a missing folder `Taste notes folder`;
  a designer plugin not installed or not off at user scope, or `logo-design-skill` not from its checkout at the pin,
  `Designer plugins`; a shell that runs another `designer` or none its own row, `designer in Windows PowerShell`,
  `designer in PowerShell 7`, `designer in Git Bash` or `designer in cmd` (each reads PATH from the registry, so `not found`
  after step 5 is a real failure).
