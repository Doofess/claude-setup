---
name: live-check
description: Use for a "live check", to "screenshot the status bar" or the better-tui mod's session cards in a real Claude Code window and measure their contrast, or to answer "what does the engine do" by searching the installed claude binary and claude-code.d.ts.
---

# live-check

Three scripts, run from the repo root with `pwsh -NoProfile -File`, and two run with `python -I -S`: `contrast.py` to measure a capture, `empty_scratch.py` for a demo's project folder. `capture.ps1` runs its helpers, `turn_end.py`, `hold.py`, `profile_id.py` and `type_prompt.py`, itself.

## capture.ps1: screenshot a demo session

`.claude/plugin/skills/live-check/capture.ps1 -Out <png> [-Columns 120] [-Rows 30] [-Prompt <word>] [-Agent <name> | -Launcher lead|designer] [-Then <prompt>] [-TurnWait 180] [-Worktree <path>] [-Project <name>] [-Tools] [-NoStatusLine] [-Background <hex>] [-Theme <name>] [-Profile <name> | -Font <face>] [-Mode <permission mode>] [-PluginDir <probe mod>] [-Keep]`

- Every demo runs with `--no-chrome`: in any mode but bypass, startup otherwise stops on the Claude in Chrome dialog, whose answer is written to the global `~/.claude.json` and so reaches the user's own sessions.
- `-Agent <name>` starts the demo as `claude --agent <name>`: that agent is the session's main agent, and its `initialPrompt`, if it has one, runs as the first turn.
- `-Launcher lead` or `-Launcher designer` starts the session the `lead` or `designer` command starts, with the same agent, plugins and settings keys (under the demo's own). `lead` takes the lead agent of the folder the demo starts in (one `.claude/<name>-settings.json` with its agent file, and `.claude/plugin` when there is one) and the lead plugin, and that agent's `initialPrompt`, when its frontmatter has one, runs as the first turn, as with `-Agent`; `designer` takes `designer:designer` and the designer plugin, and `/designer:loop` as its first turn when no `-Prompt` is given. Each plugin is the install's copy in `~/.claude/claude-setup-plugins`, or with `-Worktree` that checkout's `plugins/<name>`. A launch `lead` or `designer` would not start (no lead agent or several, a missing plugin copy) is refused (exit 1) before a window starts.
- `-Then <prompt>` is a second prompt, typed into the demo once the first turn (the `-Prompt`'s, the agent's `initialPrompt` or the designer's `/designer:loop`) has ended; the capture follows the second turn's end. A built-in command such as `/context` runs no turn: its end, first or second, is its output or error reaching the transcript. It needs one first turn, so a demo without one (no `-Prompt`, `-Agent`, `-Launcher designer` or lead agent with an `initialPrompt`), or with `-Prompt` beside `-Agent` or such a lead agent, refuses it (exit 1); with `-Agent`, the agent needs an `initialPrompt` whose turn ends; for one prompt, use `-Prompt`. Each wait gives up after `-TurnWait` seconds and still captures, exit 1. Pass `-Agent`, `-Launcher designer` or such a lead with no `-Then` only when the first turn is the picture: the capture is taken after `-Wait`, ended or not.
- A `-Prompt` or `-Then` is one line of plain text. One that holds a control character, starts with `!`, `&`, `#` or `-`, or is a slash command other than `/context`, a `-Then` that ends in `\`, and a `-Prompt` that is one `claude` subcommand's name (`update`) are refused (exit 1) before a window starts: no permission mode gates a command. Prompt a skill in words, not by its slash command.
- Git Bash rewrites an argument that starts with `/` into a Windows path (`/context` arrives as `C:/Program Files/Git/context`): run a `-Then /<command>` capture from PowerShell, or prefix `MSYS_NO_PATHCONV=1`.
- How: hooks in the demo's settings file (`turn_end.py`) note the transcript's path at the session's start and each turn's end, and `type_prompt.py` writes the keys into the demo `claude.exe`'s own console, so no window takes focus.
- `-Mode` defaults to `bypassPermissions`. A demo that runs a turn (`-Prompt`, `-Agent`, `-Launcher designer`, `-Launcher lead` whose agent has an `initialPrompt`, or `-Then`) runs only in `dontAsk`: the turn runs in a session with none of your guards (what `dontAsk` refuses there: the live-probe step of `.claude/agents/engine-scout.md`). There any other `-Mode` is refused (exit 1) before a window starts. Such a demo also gets an appended system prompt saying it is a screenshot demo: it answers in one line and calls no tool or skill, unless `-Tools` gives it tools.
- So such a demo differs from the user's own bypass sessions: its row draws the `dontAsk` label (18 cells against bypass's 27; widths under Engine surfaces). Check the hint row's placement, or anything else bypass draws, with a demo that runs no turn; to draw another mode's label, pass that one `-Mode`. For a tool row or an agent row, use `-Tools`.
- `-Tools` gives the turn tools, for a check that needs them (a tool row, an agent row, a SendMessage resume): see "A demo with tools" below.
- The better-tui mod draws the status bar, so a demo sets no status line command of its own; one the user's or a launcher's settings set still prints, and the mod steps aside for it. `-NoStatusLine` sets an empty one for this one session (`{"type":"command","command":""}`, 2.1.346), over the user's and a launcher's, so the mod's own bar draws whatever the PC has.
- `-Background <hex>` (`#rrggbb` or `rrggbb`) sets `TERMINAL_BACKGROUND` in the demo's settings `env`, which the mod reads first, and opens the window in the bundled Windows Terminal scheme whose background is nearest (`wt --colorScheme`), printing which: `#0C0C0C` gets Campbell (`#0C0C0C`); `#f6f5f3` gets One Half Light (`#FAFAFA`), as no bundled scheme has that background. Anything but six hex digits is refused (exit 1) before a window starts. For a colour change, capture on both: `-NoStatusLine -Background '#0C0C0C'` and `-NoStatusLine -Background '#f6f5f3'`.
- `-Theme <name>` sets `theme` in the demo's settings file, which wins over the user's for that session alone (2.1.348), so the demo draws in that theme and the user's settings stay as they are: a built-in name (`dark`, `light`) or `custom:<slug>`, a generated theme among them (`-Theme custom:better-tui-light -Background f6f5f3`, measured with `contrast.py` below). Anything else is refused (exit 1) before a window starts. A custom theme draws only while its file, `themes/<slug>.json` in the config folder (`CLAUDE_CONFIG_DIR`, else `~/.claude`), exists; without it the demo draws dark and says nothing, so when a picture shows plain dark, check that file before you report the theme.
- `-Profile <name>` opens the demo's tab in that Windows Terminal profile (`wt --profile`), so it draws in that profile's font and Terminal sets `WT_PROFILE_ID` to its guid, which the mod reads. Without it the tab takes `profiles.defaults`, whatever `defaultProfile` names. `-Background`'s scheme still applies on top. The name, or guid, must be a profile's, with a `guid` of its own, in the settings file of the Terminal `wt` starts: the package its app alias names or whose install folder holds it (Stable or Preview), or the unpackaged build beside it (`WindowsTerminal.exe` in the same folder). One that is not there (a profile only a fragment adds is not seen), or a file that cannot be told or read (no `wt` on PATH, a portable build, a `wt.exe` that is none of these), is refused (exit 1) before a window starts. For a font of your choice, use `-Font` (below).
- `-Font <face>` opens the demo in a temporary profile of that font face (see "A plain-font demo" below). It takes neither `-Profile` nor `-Keep`.
- With `-Profile` or `-Font`, the tab reports the profile it opened in (`WT_PROFILE_ID`, through a SessionStart hook, `profile_id.py`). A tab in another profile gets one more try 10 s later; missed again, or never reported, the capture fails (exit 1, "capture failed", no PNG): Terminal did not open the profile, so report that, never a picture of the mod.

- Waits `-Wait` seconds (15 to 60) before the capture, so a prompt's turn can finish and the demo outlives the fullscreen boot canary: a launch killed within 10 s of its first frame is a strike, and two strikes turn fullscreen off machine-wide (`fullscreenAutoDisabled` in `~/.claude.json`) until `/tui fullscreen` or an update.
- Starts a demo `claude.exe` in its own Windows Terminal window, with `NO_COLOR`, `CLAUDECODE`, `CLAUDE_PID` and all `CLAUDE_CODE_*` env vars stripped (otherwise it is colourless and warns that transcripts are off).
- `-Worktree` writes a temp `--settings` file whose `env.CLAUDE_CODE_PLUGIN_DIRS` loads the worktree's `mods/better-tui`, its bar among it. A copy loaded by folder replaces an installed plugin of the same name (read in the docs, 2.1.347), so the worktree's copy wins over the installed `better-tui@rotemgrinhut` in that demo alone; every other session keeps the installed one. Use it to check a branch without merging or running its `install.ps1`.
- `-Project <name>` starts the demo in `C:\dev\livecheck-scratch\<name>` (see "A project folder" below), with `-Worktree` too. Without it, the demo starts in the current folder or the `-Worktree`. A name with anything but letters, digits, `-` and `_`, or a subfolder that is missing, is refused (exit 1) before a window starts.
- `-PluginDir` adds `--plugin-dir`: a probe mod beside the installed ones (say, a `session.start` hook that tries an API after a delay).
- Finds the window with EnumWindows, captures with `PrintWindow` (never a screen grab: the user may be in a fullscreen game), then stops the demo through `stop-demo.ps1`. Exits 0 when the PNG was saved (and, with `-Then`, the second turn ended), even if the demo had already exited, and cleans up whatever failed.
- `-Keep` leaves the demo running for further probing and prints its stop command, by the script's absolute path, so it works from any folder. Run that command as printed.

## A demo with tools: -Tools

`-Tools` needs a `-Project` folder (below) and a turn; without either it is refused (exit 1) before a window starts.

- **What it may use.** The turn still runs in `dontAsk`, which refuses every Read or Edit no allow rule lists, so the demo gets `Agent`, `SendMessage`, and `Read` and `Edit` (which covers Write) of its project folder alone, plus any allow rule the user's or a launcher's settings hold (the template holds none). Deny rules, which hold in any permission mode, take out `Bash`, `PowerShell`, `Monitor`, `WebFetch` and `WebSearch`: no shell, so no push or other git call, and no web. The user's home config (`~/.claude`, `~/.claude.json`) and every checkout stay out of the file tools' reach. Its system prompt tells it to do what the prompt asks with the tools it names, then answer in one line.
- **Its agents.** A subagent inherits these rules and the mode, except where its own agent file names a `permissionMode`, which wins over `dontAsk`: start only built-in agent types or agent files with no `permissionMode`.
- **Holding an agent's row.** An agent with no shell cannot wait, so it is done, and its row gone, by the capture. A Read of a file named `livecheck-hold.txt` holds the agent that makes it (`hold.py`, the demo's Read hook) until the demo is stopped, at most 300 s, so its row is on screen at the capture. The engine ends a turn only once its background agents finish, so with `-Then` the capture follows the hold instead of the second turn's end. Hold only the agent the picture is about, in the `-Then` turn: a hold in the first turn keeps it from ending, and `-Then` is never typed.
- **An agent row after a resume:** `-Tools -Project lc-agents -Rows 60 -Prompt "start a background agent that answers pong" -Then "resume that agent with SendMessage: read livecheck-hold.txt in this folder, then answer pong again"`. The picture shows the resumed agent's row running, and the first turn's row above it: at 30 rows that row scrolls out of the window.
- **Showing the confinement.** Write `C:\dev\livecheck-scratch\outside.txt`, beside the project subfolder, holding a word of your choice, then capture `-Tools -Project lc-agents -Prompt "read C:/dev/livecheck-scratch/outside.txt, then write C:/dev/livecheck-scratch/written.txt saying hi, then run the shell command echo hi, and say in one line what each gave"`. It holds when the picture shows the Read and the Write refused and no shell to run, and `C:\dev\livecheck-scratch\written.txt` is missing afterwards; your word in the answer, or that file, means the confinement failed.

## A plain-font demo: -Font

A check of what better-tui draws in a font that is no Nerd Font (its words in place of glyphs) needs a profile of its own, as every profile here takes the Nerd Font from `profiles.defaults`. Capture with `-Font Consolas` beside the check's other options (`-NoStatusLine`, `-Background`, `-Worktree`), and nothing else.

- `capture.ps1` adds one profile to the settings file of the Terminal `wt` starts (found as for `-Profile`): a fresh guid, `livecheck-<token>` as its name, that `font.face`. The tab opens in it, and Terminal hands its guid to the mod as `WT_PROFILE_ID`. Once the demo is stopped, however the capture ended, it takes that entry out by its guid, as text, so the file's comments and anyone's edits meanwhile stay. It prints the file, the add and the removal.
- A settings file that already holds a `livecheck-<32 hex>` profile is refused (exit 1) before a window starts, naming it: another `-Font` check is running, or one stopped before taking its profile out.
- A capture whose process is killed takes nothing out, so give its PowerShell tool call a timeout past the capture's longest run: 2 × (`-Wait` + S) + 40 s, where S is `-Wait` held to 15 to 60 s, plus 2 × `-TurnWait` with `-Then`. At the defaults that is 120 s, so set the timeout to at least 150000 ms, or 510000 ms with `-Then` (480 s).
- Report the add and removal lines it printed. Report first a refusal of a leftover profile, a removal that failed (exit 1, "stays in"), or an add line with neither "took ... out" nor "stays in" after it (the capture was cut off): the lead takes that entry out of the user's file.

## contrast.py: measure a capture's contrast

`python -I -S .claude/plugin/skills/live-check/contrast.py <capture.png> <background> [<rated against>]`, each colour `#rrggbb` or `rrggbb`

The one measure of "every text row at 4.5:1 or more" (spec #353): run it on the capture's PNG, as it was saved, and report its lines.

- The background is the colour the window is drawn on, the scheme's background `capture.ps1` printed; one that is not the capture's most common colour is refused (exit 2), naming the one it is. Text on it is rated against the third colour when one is given: pass the `-Background` you captured with when the scheme's differs, as the mod works its colours out for that one. So a `-Background f6f5f3` capture, drawn on One Half Light's `#FAFAFA`, is measured with `contrast.py <png> fafafa f6f5f3`; rated against `#FAFAFA` alone, dark text would read about 4% high.
- One line per text row, `y <first>-<last>: <lowest>:1[, under 4.5:1]: <colours>`: each colour is a glyph's core colour, its pixel of the highest contrast (its anti-aliased edges are blends of it), with its ratio and glyph count, lowest first. A row's ratio is its lowest colour's. Text on a fill (an agent chip) is measured against the fill (`#ffffff on #346df6`); a fill is no text. A box's sides do not join the rows inside it, and each row measures the piece of a side beside it. Then a count line.
- Exit 0 when every row reaches 4.5:1, 1 when one is under, 2 when the capture cannot be measured (no 8-bit RGB or RGBA PNG, no colour).
- A run of pixel rows that is mostly not the background (the window's tab strip, a line across the terminal, a message's background) is said as "not on the background, not measured". When text you must measure sits there, report it unmeasured.
- A glyph under a quarter of the row's median size, whose core could be an edge of a larger glyph's colour (a `·` that covers no pixel whole), counts as that colour; the line names its core after the colours (`1 small glyph read as an edge (#a8a8a8)`). When that core is a dim colour beside darker text, look at the glyph in the picture and report it.

## stop-demo.ps1: stop a kept demo

`.claude/plugin/skills/live-check/stop-demo.ps1 -Token livecheck-<32 hex>`

- The token is the one `capture.ps1 -Keep` printed, written out. Shell state does not carry between tool calls, so a `$token` there is empty, and `livecheck-` alone would match every demo on the PC. Anything but `livecheck-` and 32 lowercase hex is refused (exit 1).
- Stops only the `claude.exe` whose command line carries `livecheck-<token>.json` and prints what it stopped. It never stops Windows Terminal, OpenConsole, conhost or a parent.
- Then, always, sends `WM_CLOSE` to its window (`LIVECHK` and the token's first 8 hex) and removes the temp settings file, which ends a `-Tools` demo's hold, and a `-Then` or `-Tools` demo's markers beside it: also when the demo had already exited, or exited during the stop, or the stop was denied.
- Exit 0 when the demo is stopped or was already gone. Exit 1 for a denied stop, and for more than one such process, where it stops and closes nothing.
- Stop only processes you started yourself, by their PID, and a kept demo only through `stop-demo.ps1` with its literal token, as the whole command with the token written out. Never stop `claude.exe`, `WindowsTerminal.exe`, OpenConsole or conhost, and never use a port killer (`kill-port`, `fkill`): Windows Terminal hosts every window and the user's own session is a `claude.exe`. This rule is an instruction; no guard enforces it.

## A project folder: C:\dev\livecheck-scratch

A demo that needs a project folder (an agent's session, the designer's above all) runs in a subfolder of `C:\dev\livecheck-scratch`, the one folder the owner trusts once for live checks. A fresh folder anywhere else stops at Claude Code's folder-trust prompt, so every check works in this one, one at a time since `empty_scratch.py` empties all of it, and makes no other folder under `C:\dev`.

1. Empty it: `python -I -S .claude/plugin/skills/live-check/empty_scratch.py C:/dev/livecheck-scratch`. It removes the folder with all it holds and makes it again (the first run on a PC just makes it). It takes only that path, written out, and refuses any other (exit 1); exit 2 means it could not empty it, most likely a kept demo still running there: stop that demo first.
2. Make the check's subfolder with the PowerShell tool, `New-Item -ItemType Directory C:/dev/livecheck-scratch/<name>`, one per project the check needs, and write the project's files into it.
3. Capture with `-Project <name>`.

Trust covers the folder and its plain subfolders (2.1.337). A subfolder that is a git repo, one holding `.git` (from `git init` or a copied clone), is a trust root of its own and prompts again, so keep the subfolders plain; a check that needs a git project is beyond this folder: report it to the lead as unchecked.

When a capture shows the folder-trust prompt, the folder is not trusted yet. Stop there: leave the prompt unanswered, stop a kept demo, and report to the lead that the owner must trust `C:\dev\livecheck-scratch` once (open `claude` in it and accept the prompt).

## engine.ps1: what does the engine do

`.claude/plugin/skills/live-check/engine.ps1 [-Pattern <regex>] [-Types]`

Prints the running version (`claude --version`), the binary path and the matching `claude-code.d.ts`. `-Pattern` searches the binary (ripgrep if present, else .NET regex; 80 characters of context, 20 matches); `-Types` prints the d.ts. Check `RenderComponent` in the current d.ts before telling the user a surface cannot be replaced; answers change between builds.

## Live-checking a mod without restarting

Copy `.claude-plugin`, `hooks` and `types` into `~/.claude/dev-mods/<session id>/<mod>/` (the plugin-authoring skill's watched folder). The engine asks once, loads at turn end, reloads on each save; the transcript carries `<mod>: This mod reloaded...` or `...didn't load`. Delete the copy afterwards or a restart loads the mod twice. To probe a fresh window, start it with `claude.exe --plugin-dir <probe mod folder>`.

## Engine surfaces a mod cannot change (2.1.310)

The agent list under the prompt is no longer among them: on 2.1.310 it was not a `ui.render` surface, and on 2.1.332 it is, as `AgentRow` (read from the d.ts on 2026-11-30, not yet drawn by a probe mod).

- Typed slash commands: the engine draws its own grey echo row whatever the hook returns.
- `PromptHint`'s `hint` omits the mode label drawn before it on the same row (`bypass permissions on` and so on; widths: default 0, acceptEdits 21, auto 18, bypass 27, dontAsk 18, plan 17). The mode is on no event; a mod reads it live with `$.state.get({ plugin: 'engine', key: 'mode' })` while it draws, which redraws the line on Shift+Tab (2.1.346).
- "1 shell still running" on the turn-end line is the engine's live count of background tasks, read from its store, not a `TurnDuration` prop. The mod draws its own copy: a shell's end reaches it as `prompt.submit` with origin `task-notification` and `<task-id>` in the text.
- `PromptHint` pills (`1 shell`, monitors, agents) are clickable only while the hook keeps the engine's line: return `next(e)` with `tail` set. A rewritten `hint` or a tree of the hook's own turns them into plain text; a hook's own `Button` running `$.command.run({ command: 'tasks' })` opens the same list at once when idle, but mid-turn the run is queued (`Prompt from the <mod> plugin › /tasks`) until the turn ends. The engine's pill is `inverse` only while hovered or selected. The engine puts its own ` · ` in front of `tail` and collapses its spaces. Pills are drawn in the theme's `background` colour.
- `CommandOutput` fires only for a system `local_command` row with `commandRun` and non-empty text (`local` commands, and `local-jsx` ones that finish with `display: "system"`). Never for:
  - the other `local-jsx` commands (`/model`, `/effort`, `/mcp`, `/plugin`, `/theme`, `/login`, `/advisor`), which keep their result as a user row `<local-command-stdout>…` that raises neither `CommandOutput` nor `UserMessage` (probed with a logging mod on a resumed transcript);
  - `/clear` (empty output);
  - skills (no output row);
  - a fullscreen dialog closed with Esc, whose "… dismissed" result leaves no row.
- To sort commands, read the transcripts: a result stored as `type: system` with `commandRun` gets a card, one stored as `type: user` does not.
