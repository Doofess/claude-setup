# claude-setup

My Claude Code setup, kept in git so every PC I use looks and behaves the same. One script, `install.ps1`, sets up a fresh
Windows machine: skills,
the global rules that make a project's main agent a team lead, and the wiki that lead keeps. better-tui (a mod that
draws a custom status bar and tidies the conversation view) is installed on its own, by anyone, from this repo's
marketplace: [its README](../mods/better-tui/README.md); the script neither installs nor updates it. At user
level there are no hooks, MCP servers, language servers or agents, and no plugins on but Matt Pocock's, which is on in
every session, and better-tui where you installed it (the two third-party designer plugins are installed but off). A plain `claude` loads user level and nothing
else. A project's lead agent, started by the `lead` command, and the designer, started by the `designer` command, each
load their own toolset, so a session loads only what its job uses.

![The status bar on a dark background at 160 columns: the repo with its GitHub icon, the branch after the word label `Branch →` (main), the model and effort, the context meter at 11% (39k/367k), the 7-day plan meter at 19% with its reset time (4d3h), the session cost and the session time, and the hint line below](images/statusbar.png)

## What you see

### The status bar

The line along the bottom of Claude Code, drawn by better-tui (below) from the figures Claude Code hands it,
read left to right:

- **Where you are**: the repo (GitHub in violet, GitLab in its orange with its own icon, read from the origin remote) and the branch, after the word label `Branch →` (`Branch` in the meters' yellow; with no icons at all, one arrow from the repo instead, as the icons paragraph below says; Claude Code shows the PR badge itself; on the hint line the mod draws its `#` in its own yellow and the number in its text colour, underlined, still a link to the PR).
- **Who is working**: the model and the effort level. Each model and each effort level has its own colour, so you can
  tell at a glance whether you're on Opus (Claude orange) or Sonnet, at high or medium. Fable's name is a gold gradient, xhigh has a lighter middle letter and max is a rainbow, all held still,
  and a Fable subagent's row draws its model in a constant red of its own.
  The effort is the one the last request used; `/effort` and `/model` show at once, with no turn.
- **How full the context is**: a meter that reaches 100% at the auto-compact point (about 367k of Opus 5.5's 400k auto-compact
  window, in its 1M context; 267k of the 300k auto-compact window other models get), not at the end of the window. When it's full, it's time to `/clear`.
- **How much plan is left**: the 5-hour and 7-day usage meters, each with the time until it resets. A meter keeps its
  last reading until its reset time, then shows 0% with no reset time; in a new session it is blank until a reply
  reports it.
- **What the session has cost**, after a green `$`.
- **How long the session has run**, beside a clock, both in the repo name's violet.

The 5-hour meter shows only when the account reports one (the account in the pictures reports none). The meters change
colour as they fill: green below 50%, yellow from 50%, orange from 70% and red from 90%.

The bar works out its colours from the terminal's background (see [Session cards](#session-cards) below), so it reads on
a light terminal too. The bar in a One Half Light window (`#FAFAFA`), the mod drawing for `#f6f5f3`, with its colours worked out for the light background:

![The bar in a One Half Light window, #FAFAFA, at 160 columns, the mod drawing for #f6f5f3, in colours worked out for the light background: the repo, `Branch → main` with no PR badge, the model name in orange, the effort, the context meter at 0%, the 7-day plan meter at 19% with its reset time, the session cost and the session time, and the permission mode (bypass permissions on) on the hint line](images/statusbar-light.png)

When the window is narrow, the least important pieces drop first: session time, cost, then reset times and
the plan meters. On a very narrow window the repo loses its owner, then letters of its name, and past that a long
branch name loses letters from its end. Where even one letter of each is too wide, the repo goes and the branch takes
back its room (the repo doesn't change in a session; the branch tells worktrees and pull requests apart). Narrower
still, the effort, then the model, then the branch move whole to the hint line, the branch taking back the room each
leaves, so Claude Code never cuts a figure at the edge; the context always stays, and only where even it alone is too
wide (a window under 28 columns) does Claude Code cut it. Once the line fits, any dropped piece that still fits comes
back, so no room is wasted. At 40 columns the bar keeps the branch cut to `ma…`, then the whole context meter with its figure; the repo, the model and the effort have moved off the bar, and the hint line shows the permission mode (bypass permissions on):

<img src="images/statusbar-narrow.png" width="380" alt="The bar at 40 columns: `Branch → ma…`, then the context meter at 0% with its figure (0/367k), complete at the window's edge; no repo, model or effort on the bar; the permission mode (bypass permissions on) on the hint line below">

The model and the effort do not show on the hint line either: a piece too wide for the room after the hint drops (see below).

Dropped pieces are not lost while they fit. The mod moves them onto Claude Code's hint line, beside the permissions text, from the
same layout as the bar:

- A reset time whose meter stays on the top row sits right under the meter's first block, without its `→`.
- A meter that moves takes its reset time with it (`7D ████ 32%  → 4d21h`), its first block under the last meter
  left on the top row. Where it can't line up, it goes to the right.
- The rest (cost, session time) is right-aligned at the margin, or, when a moved meter holds the margin, in the
  free space before it.
- Where pieces collide, the least important one drops, in the bar's own order, but a piece too wide for all the room
  after the hint drops first, so what can fit still shows; the hint always stays.
- While background work shows on the hint line (`1 shell`, monitors, agents) and Claude is idle, the row keeps this
  layout and the pill is the mod's own, in Claude Code's own pill cyan (adjusted to stay readable on a light
  terminal) with no fill, and opens the task list when clicked. While Claude
  works, Claude Code's own line stays instead, since a mod's `/tasks` waits for the turn to end and Claude Code's pill
  opens at once; the pieces then follow it dim, packed left after a ` · `, a meter as its percentage alone, since dim
  blocks can't show how full it is.

![At 104 columns the bar keeps the repo, `Branch → main`, the model, the effort, the context meter, the cost and the session time; the 7-day meter (19%) moves onto the hint line with its reset time (4d3h), to the right of the `don't ask on · (shift+tab to cycle)` text](images/hint-overflow.png)

While a status line command prints something (another app's, say), the mod's bar steps aside: that line shows as it
is, and no piece of the bar goes on the hint line. The installer sets no status line command: it takes out the
`statusbar.py` one earlier installs set, and keeps another app's.

The bar has two sets of icons. The Nerd Font icons come from a Nerd Font, and the mod draws them only where it
recognises one in the terminal's font setting: the Windows Terminal profile's font face in a Terminal window (`font.face`, or the older `fontFace`), layered
as the background is below (the profile's entry, `profiles.defaults`, a fragment's), or in VS Code's terminal
`terminal.integrated.fontFamily` in VS Code's user settings (else `editor.fontFamily`, which that terminal then
uses). A name with `Nerd Font` in it, or ending in the word `NF`, `NFM` or `NFP`, is a Nerd Font. Both settings take a
list of fonts, read as Terminal reads `font.face` (commas split, `"` or `'` quote a name that holds a comma), and as
the terminal draws a glyph the first font lacks from the next that has it, a list counts when any font in it is a
Nerd Font (`JetBrainsMono NF, Segoe UI Emoji`, `Consolas, 'Symbols Nerd Font Mono'`). Any other font, or one it
cannot read (another terminal, a
missing or broken settings file, Stable and Preview giving the profile different faces, a fragment's profile whose
face only its unread fragment could name), gets the Symbol icons on the bar instead: plain Unicode symbols any font
shows, one cell each, in the same colours, the repo's `⚷` in the text colour, then `✻` for the model, `↯` for the
effort, `≡` for the context, `◷` and `▦` for the 5-hour and 7-day meters and `◴` for the session time. On Linux, whose
standard font has no `⚷`, the repo reads `Repo →` instead, and one arrow joins the branch to it,
`Repo → owner/name → main` (a detached commit, or the branch alone where a narrow bar has dropped the repo, keeps
`Branch →`). The cards then draw no icons, so they read fine in any
monospace font. `BETTER_TUI_NERD_FONT` set to `1` forces the Nerd Font icons, and `0` the Symbol icons on the bar and
no icons on the cards; any other value leaves it to the font.
The font is read when the session starts, so a font change needs a restart. In an editor built on VS Code that sets
`TERM_PROGRAM=vscode` (Cursor, Windsurf) the mod reads VS Code's own settings, which that editor may not use: set
`BETTER_TUI_NERD_FONT` there.

### Session cards

`mods/better-tui` is better-tui, a Claude Code mod that makes a long session easier to scan (the plugin's own
[README](../mods/better-tui/README.md) tells a user who installs it alone the same, with its install and update lines):

- **The welcome logo** is the mod's, its mascot in Claude orange on your background, its lines Claude Code's
  (the version, the model and plan, the folder); what Claude Code must still show there (an expired trial, Remote
  Control's `/rc`) it draws on a line of its own under the logo, in its own colours, which no mod can reach. In a session run as an agent (`--agent`) the folder
  line starts `@<agent> · `, as Claude Code's does, and the agent's name in the prompt's border stays Claude Code's. The spinner stays Claude Code's too: its
  elapsed time, tokens and effort reach no mod.
- **Your prompts** become a coloured card headed with the time you sent them, so you can find your own messages again.
- **Slash-command output** gets a violet card of its own. A command row the engine hands to the mod (one queued while
  Claude works, such as `/compact`) is a violet `You ran /compact` card rather than a prompt card.
  Only output Claude Code keeps as a command result gets a card (`/context`, `/color`, `/reload-plugins`, `/memory`,
  `/skills`, `/usage`, `/rename`). Some commands get none, since Claude Code hands the mod nothing to draw:
  - Pickers and dialogs (`/model`, `/effort`, `/mcp`, `/plugin`, `/theme`, `/login`, `/advisor`) keep their result
    line as a plain row that no mod hook sees.
  - `/clear` prints nothing.
  - Skills print no output row.
  - In fullscreen, a dialog closed with Esc leaves no row.
- **The end of each turn** is a coloured line with how long it took and when it finished (`✻ Baked for 1s · done 4:20 PM`).
  While background shells run, every such line ends in a dim `· 1 shell still running`, which goes away when the
  shell's notification arrives. While a background agent runs, Claude Code's own line stays, since only it knows when
  the agent ends.
- **Tool calls** shrink to one short row each: an icon and a few words, the icon and the verb in the permission
  colour (lavender, the colour Claude Code's dark theme gives it), the rest in the text colour. Runs of reads
  and searches, and in the fullscreen view every shell command, even a lone one, fold into Claude Code's own one-line
  summary ("Searched for 1 pattern, read 1 file…", "Ran 1 shell command"). The mod redraws that line, in Claude
  Code's words, its counts bold, in the palette's dim grey, for a finished run of reads alone, each of a different
  file (`Read 2 files`), of shell commands alone (`Ran 2 shell commands`), of one search (`Searched for 1 pattern`),
  and of one search then one read (`Searched for 1 pattern, read 1 file`), the lines pictures of Claude Code's show; a
  line with any other call, count or order, a running or stopped one, a failed or refused one (`· 1 failed`,
  `Did not run 1 call`, which reach a mod alike, told apart only by Claude Code's own wording of the error), or more
  than calls in it, and the unfolded view, stay Claude Code's.
- **Tool results and notices** are drawn by the mod in its own colours under any Claude Code theme, their text and
  layout as Claude Code's, from pictures of Claude Code's own: in the full view (ctrl+o, in the fullscreen layout)
  each call's row (`● Bash(python --version)`, `● Search(pattern: "beta")`, its bullet in the palette's green, or red
  for a call that failed) and the result under it after `⎿` (a shell command's whole output, `Read 3 lines`,
  `Found 2 lines` and `Found 3 files` with what was found under them); in the folded view a fetch's
  `⎿  Received 577 bytes (200 OK)`; and the dim notices under the logo
  (`Using Opus 5.5 (from .claude\settings.json) · /model`). Only the `⎿`, the bullet, the notices and the folded lines
  take the palette's colours; the words Claude Code draws in the terminal's own colour stay in it. A call's row in the
  full view is the mod's only where the mod saw the folded line it belongs to, so the rows of an expanded group (under
  `--verbose`, which draw their results inline), a row drawn before its group or after a reload of the mod, a Read's
  or a fetch's row in the full view, a
  shell result with standard error or no output, a line wider than the window, one thing found, an error's text, the
  main screen's views and any result the mod does not know, and every one under `NO_COLOR`, stay Claude Code's, as do Claude's own replies, their markdown and code blocks, and the parts no mod can
  reach (the input box, dialogs, thinking, system and error rows, toasts and syntax colours).
- **Edit and Write diffs** are drawn by the mod from the patch the result carries, under any Claude Code theme: the
  line saying what changed (`Added 1 line, removed 1 line`), then each line with its number (a removed line's in the
  old file, the others' in the new) in the palette's dim grey, its text in the text colour on its line's fill, and the
  words that changed against the line it replaced on a word fill a step further from the background (none where the
  two lines are mostly different), with no syntax colour. A line wider than the window wraps inside its row, which
  starts 5 cells in and stops 7 short of the edge, as Claude Code's own diff. Every row of a long diff is drawn, with
  no fold, as Claude Code draws it (a 60-line Edit, all 123 rows, on 2.1.353). Hunks are parted by `...`,
  and `\ No newline at end of file` is drawn in the dim grey, not faint. A Write that made a file (Claude Code lists
  its lines), a result held for review, an empty patch, an error and any result of a shape the mod does not know stay
  Claude Code's, as does every diff under `NO_COLOR`.
- **Agents** get a row showing the agent type, its model and effort, what it's doing right now, how long it has been
  running and how many tokens it has used. On a narrow window the row stays one line: what it's doing is cut first,
  then left out, then the gap before the time narrows to one space, then the agent's name shortens with `…`, and
  only where even that is not enough does the token count drop, the name taking back the room that frees, in the
  transcript and the task list alike. Its icon and verb (`Running Subagent`, then `Ran Subagent`) are in the
  permission colour too, and an arrow (`→`) in the text colour follows the verb before the agent's name. The model and effort
  are drawn in the mod's own colours, as on its status bar but held still and with Fable in red: Opus, Sonnet, Haiku and Fable each in a
  colour of its own (Fable's name and robot bold in one constant red, running or finished, more saturated than high
  effort's red and set apart from it), Mythos in the text colour; each level in its own colour, the bolt before it too, with xhigh violet and its middle letter bold,
  and max a red bolt and letters in yellow and green by turns. Where words replace the icons, the `·` that stands for
  the bolt is in the text colour, in the transcript and the task list alike. The agent type is a chip
  of the colour the agent's definition sets (`color:` in its frontmatter: red, blue, green, yellow, purple, orange,
  pink or cyan): the name in black, a space each side, on a block of that colour, the same block on a dark or a light
  terminal, the colour Claude Code's own chip for that agent takes in the conversation (its dark theme's), so the
  agent rows match the agents the conversation names. An
  agent with none, or one the mod cannot read, a built-in one among them, keeps the name in the text colour, with no
  chip; so does every agent under `NO_COLOR`. The mod
  reads each definition once a session: the project's `.claude/agents` folder, then your own `~/.claude/agents`, and
  a plugin's agent in that plugin's folder, for a plugin Claude Code loads after the mod. It reads them when an agent
  starts, never while a row draws: a row of an agent the mod never saw start (after a reload) draws the name plain at
  first, and gets its chip a moment later, once the definition is read.
- **The task list** under the hint line draws each subagent as the same agent row, without the icon (Claude Code's
  bullet stands there) and headed `Subagent →` instead of the verb, running or finished, the whole of it in the text
  colour (`Subagent → <name>` under `NO_COLOR`), its time and tokens at the row's right edge, as a mod's row loses Claude Code's own right
  column. The bullets, their connectors and the `● main` line stay Claude Code's, as do a teammate's row and a row your
  settings hide. The row reads nothing from disk as it draws: an agent's chip is the colour already looked up, as in
  the transcript, so an agent the mod never saw start (after a reload) gets its chip once its definition is read.

Every colour the mod draws itself comes from one palette, worked out from the terminal background. Each starts as a
reference colour, one of the 68 colours Claude Code's dark theme draws (measured on Claude Code 2.1.352), or one of
the mod's own few, and colour correction moves it to the background: it keeps its hue and steps away from the
background in lightness, lighter on a dark background and darker on a light one (or lighter on a mid-grey where
darker cannot read), and is held between readable (4.5:1) and the contrast it has on dark; a colour no word is drawn
in, such as a meter's empty cells, keeps the contrast it has on dark. On a light background a coloured word takes the
lowest contrast of 7:1 or more and a mark (an icon, a card's border) of 4.5:1 or more, so each keeps as much of its
colour as it can. Claude orange is the one exception (the prompt card, Opus, the turn-end star, the bar's orange meter,
the welcome logo's mascot): its words and marks both take Anthropic's orange, `#d97757`, its hue and colour
held and its lightness lowered only to the lowest contrast of 4.5:1 or more, a darker terracotta; the light theme's
shimmer on it is the same orange at 7:1, a darker step, so the shimmer shows. An agent's chip is the one colour no background changes: its
black name is read against its block, not against the terminal. Dimmed words (the turn-end line's `Baked for`, the
hint, the shell count) are the palette's own grey, Claude Code's dim grey on dark, not Claude Code's dim. A diff's four
fills start as the dark theme's line and changed-word fills and take a rule of their own: the text reads on each at
4.5:1 or more, and each word fill stands further from the background than its line fill and at least 0.07 from it in
OKLab. On a light background they are the light generated theme's (below); on a dark one each is first moved by colour
correction, then the word fill darkened until the text reads on it and the line fill darkened until it is the darker
of the two and that step apart. On
`#0C0C0C`, the reference background, every colour is its reference colour, exactly the dark theme's. With `NO_COLOR`
set the mod draws no colour at all, its status bar included.

The mod finds the terminal background when the session starts, in this order:

1. `TERMINAL_BACKGROUND`, as `#rrggbb` or `rrggbb` in any case. Any terminal or app can set it, and it wins over the
   rest; a value of another form is passed over.
2. Windows Terminal's settings, unless `TERM_PROGRAM` is set (VS Code's terminal, an ssh session started from a
   Terminal tab). The mod finds the profile `WT_PROFILE_ID` names in the Stable, Preview and unpackaged Terminal's
   `settings.json` (comments, trailing commas and a UTF-8 byte order mark are fine) and layers it as Terminal does,
   setting by setting: the profile's own entry, then `profiles.defaults`, then for a fragment's profile (another app's,
   such as WSL's Ubuntu) the fragments' `updates` aimed at it and the fragment's own profile, read from the fragment
   folders under `%LOCALAPPDATA%` and `%ProgramData%` (`Microsoft\Windows Terminal\Fragments`). The first layer's
   `background` wins over any scheme; else the first layer's scheme; else Campbell, Terminal's default. A scheme is the
   settings file's, a fragment's or one Terminal bundles; a scheme name that matches none moves on down the layers. A
   fragment's profile whose fragment file is not found (a packaged app's), with no `background` in its entry or the
   defaults, and a scheme pair that follows Windows' light or dark mode, pass to the fallback. A profile no file lists
   (a tab Terminal opened for a bare command line, `wt claude.exe`, Terminal's Defaults profile) is drawn from
   `profiles.defaults`: their `background`, else their scheme, else Campbell. Terminal gives its generated profiles
   (Windows PowerShell, Command Prompt) the same GUID in Stable and Preview, so where two of the files hold the profile
   in different colours the mod cannot tell which Terminal draws the window and trusts neither: the fallback. The font
   (above) is found the same way.
3. The fallback, from Claude Code's theme: `#f6f5f3` for a `light` theme (`light`, `light-daltonized`,
   `light-ansi`), or a custom theme whose file says `"base": "light"` (a plugin's too, where the mod knows the
   plugin's folder, as below); `#0C0C0C` for any other, `auto` included. `/theme` tells the mod nothing, so a theme changed mid-session counts from the next session.

The mod watches Terminal's settings file: pick another scheme in Terminal and the mod draws in its colours at once,
with no restart. A settings file that goes missing or is half written leaves the colours as they were.

The plugin ships no theme file and works with whichever Claude Code theme you use: under the plain ones its prompt card
has no grey bar behind it. The theme to use is built-in `auto` (pick Auto in `/theme`): it follows each window's
background, so what the mod does not draw (dialogs, the input box, markdown, syntax colours) reads on it too. When a
session starts, the mod compares the kind of the theme Claude Code draws with the kind of the terminal background it
read (dark or light, the palette's rule): `dark`, `dark-daltonized` and `dark-ansi` are dark (and so is no theme
setting, which Claude Code draws dark), the `light` ones light, and a custom theme goes by its file's `base`, light for a
light base and dark for any other or none (Claude Code draws a base it does not know, `auto` among them, as dark). A
plugin's theme (`custom:<plugin>:<name>`) is read as `themes/<name>.json` under the plugin's folder, which Claude Code
names to the mod for every plugin that has no hooks module of its own (a themes-only one), whatever its order, and for
one that has a module only where Claude Code loads it after better-tui, naming none again later (2.1.353, observed:
agent-wiki `shared/notes/claude-code/2026-12-20-plugin-register-themes-only-2.1.353.md`). On a
mismatch the status bar shows one line once in the session, a row of its own above the bar for 15 seconds, in the
palette's text colour: `better-tui: This terminal is light but your theme is dark: pick Auto in /theme` (or `dark` and
`light` the other way round). It is the bar's own row, not one of Claude Code's toasts, as Claude Code draws a toast
in the theme's grey, which a mismatched theme leaves unreadable. Where Claude Code spares the status line one row only,
or a status line command of yours prints, the bar draws no theme hint. It changes no setting and writes no file. `auto` never gets it, and nor does a session whose background came from the fallback (step 3 above), a theme of a plugin
whose folder the mod was not told (one with a hooks module loaded before better-tui), a custom theme whose
file the mod cannot read, a session under `NO_COLOR`, or one no one sees (`claude -p`, the SDK). Claude Code fixes the theme it draws at a session's start, so the mod checks then alone, not when Terminal's
scheme changes mid-session.

As an optional extra, the mod writes two generated themes, `better-tui-dark` and `better-tui-light`, in the config
folder's `themes` (`CLAUDE_CONFIG_DIR`, else `~/.claude`): each the reference colours after colour correction for the
latest background of its kind, `base` dark or light, but for the conversation's agent chips, which keep the dark
theme's fills, the agent rows' own, on every background, and for the light one's changed-word fills in diffs, lightened
until the diff's text reads on them at 4.5:1, and the line fills around them, lightened where they need to be to stay
lighter than them and a visible step apart, on a grey light background too. A session writes only its own kind's, at its start and when the
background changes, and only when the file's text would change; never while it draws, and none under `NO_COLOR`. A
session that read no background (a headless `claude -p`, a terminal the mod cannot read) writes its fallback's kind
only where that file does not exist yet, and never overwrites one. `/theme` lists them as "better-tui dark" and "better-tui light";
the mod never sets the theme, nor does the installer. To use one, pick "better-tui dark" on a dark terminal or
"better-tui light" on a light one (the files are written at a session's start, so they are listed from the next session
on); unlike `auto` it does not follow the window, so a session on the other kind of background gets the theme hint. A host app that runs Claude Code on the other kind of background picks the other for its sessions alone with
`--settings '{"theme":"custom:better-tui-light"}'` (`custom:better-tui-dark` for a dark one). A running session redraws
the moment the file its theme names changes, and a dark and a light session at once each keep their own. What a theme
cannot reach: syntax highlighting and markdown follow Claude Code's own colours for the theme's kind (its `base`), and
in the task list the `● main` line, the bullets and their connectors stay Claude Code's. The echo of a slash command
keeps Claude Code's own grey, which no mod can reach. If you use a generated theme, pick another (Auto) in `/theme`
before you uninstall better-tui:
nothing updates a generated theme afterwards, and a theme whose file is gone draws dark, with no error. The installer
picks no theme and, since #418, moves none: every theme stays as the PC has it, one an earlier install set included,
and `-Check` has no theme row. The retired `~/.claude/themes/clear.json` is deleted after a copy goes into the run's
backup, unless your theme is still `custom:clear`: then it stays, so the theme keeps its file, and the run says so.

![A real session on a dark background: a prompt card timed 11:36, a folded `Read 1 file` line, a finished `Ran Subagent →` agent row with the researcher's name in black on a blue chip (Opus, high effort, done, 3s, 4k tokens) and Claude Code's `Backgrounded agent` line under it, Claude's replies, and the status bar below the prompt](images/session-cards.png)

A session like it on a light terminal, a One Half Light window (`#FAFAFA`), the mod drawing
for `#f6f5f3`:

![A session like it in a One Half Light window, #FAFAFA, the mod drawing for #f6f5f3: the prompt card, the `Read 1 file` folded line, the `Ran Subagent →` agent row with the researcher's name in black on a blue chip (Opus, high effort, done, 3s, 4k tokens) and the `Backgrounded agent` line under it, the replies and the status bar, each in colours worked out for the light background](images/session-cards-light.png)

The status bar in these two has no repo or branch, because the demo's folder is not a git repo.

### Behind the scenes

Nothing to look at here, but it shapes every session:

- **`advisor-switch`**: turns Claude Code's advisor on (Opus, or Fable when Opus is stuck) and off for one project, in
  its `.claude/settings.local.json`. Claude runs it itself before and after large work (an `implement-spec` run or a
  multi-ticket batch), in a project with a lead agent from the main checkout only (a worktree is refused), and with
  other lead sessions running only when none runs large work, or after asking each; the installer removes a user-level
  `advisorModel`, so the advisor is never on in every project at once.
- **`pre-merge-review`**: the review a pull request gets before it is merged, in one round: Claude Code's built-in
  `/code-review high` (correctness) and Matt Pocock's `/mattpocock-skills:code-review` (the spec the PR closes or
  refers to, and the standards: the project's rules, the global rules and the lint configs), run side by side, his on
  a temporary worktree at the PR's head. Without his plugin, the review stops and asks you. Claude checks every finding
  against the code, adds its own for a stale manifest entry or a missing release (a plugin the repository's
  marketplace lists, changed without raising its version, which `gate.py release` names), and fixes the real ones; the
  fixes are not reviewed again. What the round leaves (a fix declined or no test can show, a check flaky or red on the
  base branch too) goes into one follow-up issue, or with no tracker into the PR's description; a check red on the
  base branch, or one this PC cannot run, goes to you first, and so does a workflow or policy finding. Then it merges
  with `gh pr merge <PR url> --squash --delete-branch --match-head-commit <full headRefOid>`. The review posts its
  findings as a PR comment (`gate.py record`; with fixes to come, `--pending`, so that head gets no gate record and
  cannot merge without them), and the fix commits a second one (`gate.py record --fixes-of
  <reviewed head>`, refused unless the reviewed head has a record comment there and is an ancestor of the new one), saying they were
  not reviewed again. On a spec's pull request, `implement-spec`'s review of the integration tip is that one round.
  The skill also holds `gate.py`, a `PreToolUse` hook script that refuses
  `gh pr merge`, and the same merge through `gh api` (the REST merge endpoint, a GraphQL merge or auto-merge
  mutation), until the PR's current head is recorded (`gate.py record` writes the record in
  `~/.claude/pre-merge-review/`) and the merge names that head with `--match-head-commit` (`-f sha=` through REST,
  `expectedHeadOid` through GraphQL), and refuses any `git push` from a branch whose open PR has auto-merge on. Its one source is the lead
  plugin (`plugins/lead` here, loaded by `lead` from the installer's copy as `lead:pre-merge-review`), which runs the
  hook itself, so every lead agent has it; it ends in `; exit 0`, so a PC without python is not blocked. The template
  has no hooks, so a plain session has no gate and `main`'s protection on GitHub stays the barrier there. A project not
  yet on a lead agent that wants the enforcement adds `python -I -S ~/.claude/skills/pre-merge-review/gate.py check; exit
  0` as a `PreToolUse` hook on `Bash|PowerShell|Monitor`; the user-level copy of the skill and its gate script stay until
  those projects have moved. Without either the procedure is a rule Claude follows, not a check on what commands run.
- **`setup-check`**: `/setup:setup-check` proves every shell shows the same setup and repairs drift (see
  [Check a machine](#check-a-machine)). It is in claude-setup's project plugin, not at user level: run `lead` in the
  claude-setup clone first.
- **`chief-of-staff`**: the team lead's procedures and the wiki's conventions (see [The team lead](#the-team-lead)).
- **The designer's skills**: `designer:loop`, `designer:brief` and `designer:taste`, plus `designer:app-icons` and
  `designer:photoshop`, in the designer plugin (see [The designer](#the-designer)). The designer loads them itself.

### The designer

A personal graphic designer for logos, app icons, UI elements and picture edits, in any project. It is not the team
lead: the designer is the session's main agent and does the work itself, with one helper, the design critic, which
judges its finalists and changes no file. Both are agents of the designer plugin, `plugins/designer/` in the clone, as
`designer:designer` and `designer:design-critic`, with its five skills and the Recraft server; only a session that loads
the plugin sees any of it.

**Start it.** Type `designer` in any shell (cmd, Windows PowerShell, PowerShell 7 or Git Bash), in any project folder.
It runs `claude --agent designer:designer --settings ~/.claude/designer-settings.json --plugin-dir
~/.claude/claude-setup-plugins/designer` and passes on whatever else you type after it; with nothing typed after it,
it adds `/designer:loop`, which runs as the session's first turn. Both PowerShells hand `designer` and `lead` (batch
files there) a double quote inside a quoted word bare, so `designer 'make the "hello world" logo'` reaches claude as two
words; there, quote a phrase inside a prompt with single quotes (`'make the ''hello world'' logo'`). The plugin loads from the installer's copy, not from
the clone, so a designer session never runs a branch the clone has checked out. The settings file sets high effort, which a session started with `--agent` would otherwise ignore, and turns
on the third-party designer plugins (below). The command lives in `%LOCALAPPDATA%\designer-tools\bin`, a folder the installer adds
to your user Path, and then tells Windows the Path changed (a `WM_SETTINGCHANGE` broadcast). A new Windows Terminal tab, or a shell
started from Start or Win+R, finds `designer`; a shell already open keeps its old Path, so open a new one.

**Its plugins, off everywhere else.** Two plugins load only in a designer session: `logo-design` (a logo process, SVG
audit and preview scripts, and a library of logos for study) and `frontend-design` (the taste behind UI elements drawn
in HTML and CSS). Matt Pocock's `mattpocock-skills` (`grilling`, for the brief's questions) is on in every session. The installer installs each
at user scope and turns it off there, so no other session pays their context cost; the designer settings file turns
them on. `logo-design` is third-party code, so it runs only at the commit that was read before it was installed
(`e9eaddc`): the installer keeps a checkout of its repo at that commit in `%LOCALAPPDATA%\designer-tools\logo-design-skill`
and installs from there. Moving to a newer commit means reading its scripts first, then changing the pin in
`install.ps1`.

**Sign in to Recraft, once per PC.** The designer plugin's `.mcp.json` declares the Recraft server, so it starts only
in a session that loads the plugin. On the first session, run `/mcp`, pick `plugin:designer:recraft` and sign in in the browser (OAuth: no key is
stored). A plugin's server is stored under its own name, so this is one new sign-in on each PC, even where Recraft was signed in before the designer became a plugin. The sign-in expires every couple of weeks; when Recraft's tools stop answering, run `/mcp`
and sign in again. Recraft is on its free allowance only. The third-party designer plugins need no sign-in.

**What it does.** The session opens by loading the `designer:loop` skill, which is its method:

- **Brief.** It reads the project's brand file, `design/BRAND.md`. When that is missing or the request is thin, the
  `designer:brief` skill scans the repo, asks you about audience and feel in chat, in Matt's `grilling` format, and
  shows one sheet of three directions (restrained, medium, bold) for you to react to. The result is the brand file.
- **Concepts and review sheets.** It writes a concept list, deletes the near-duplicates, draws the three strongest as
  SVG, and builds a review sheet for each iteration: light and dark backgrounds, full colour and one colour, and the 16,
  32 and 64 px renders. Everything lands in the project's `design/` folder: `concepts/`, `iterations/` and `export/`.
- **The critic.** The finalists go to the design critic, which scores each against the brief, a rubric and your taste
  words. You see the sheets beside the scores and choose; only the one you pick gets an asset set.
- **Icon sets per platform.** The `designer:app-icons` skill splits the chosen design into a glyph and a background,
  places the glyph inside each platform's safe zone, and writes the sets for Tauri 2, Electron, Windows, Android
  (adaptive), Apple and web/PWA into `design/export/<platform>/`. Where 16 to 32 px turn the glyph to mush, it draws a
  simpler glyph for those sizes. A checker tests each set before it reaches a build: every file at its size, each `.ico`
  with its layers, no live text or filters, and the glyph inside the safe zone. Apple gets a flat 1024 px image for
  now, plus numbered SVG layers ready for Icon Composer. The session lists the path of every file it wrote, and copies
  them into the app's own folders only after your yes.
- **Photoshop edits.** The `designer:photoshop` skill edits pictures through the newest Photoshop installed, by its
  COM interface, always on a duplicate: its `photoshop.ps1` refuses to write over a source file. The designer tells you
  before its first call, since Photoshop starts and takes focus. After each step it reads a small JPEG preview; exports
  are PNGs with real alpha at the sizes it asks for; its own edit scripts go in the project's `design/photoshop/`. A call
  that Photoshop leaves unanswered, most often behind an open dialog, is abandoned after 5 minutes, naming the dialog
  for you to close. A PC without Photoshop shows `not installed` in `-Check`; there the designer tells you Photoshop edits
  need the PC that has it, and meanwhile offers a cut-out through rembg or a resize or format change through ImageMagick.
  The installer only reads which Photoshop is newest, and never installs or updates it.
- **Taste notes.** After each pick or rejection, the `designer:taste` skill appends it, with your reason, to
  `<OneDrive>\Claude\designer\taste.md`. OneDrive syncs it, so both PCs' designers read the same file. A preference
  becomes a rule only when it recurs in two different jobs; every rejection goes on the avoid list at once.
- **It asks before it pays.** Before any step that costs money or credits (Recraft credits, other paid generation,
  Adobe generative credits) it quotes the price and waits for your yes, which covers that one step.

The tools it calls are the installer's: [`install.ps1`](#set-up-a-new-machine-windows) puts them on the PC and
[Check a machine](#check-a-machine) lists their rows. A tool that is missing makes a script stop and name it.

## The team lead

Every session in every project loads the global rules: `global/CLAUDE.md` here, installed as `~/.claude/CLAUDE.md`, the
only user-level rules file. They hold only what the model can't work out by itself, and they make the main agent a team
lead, an always-on adaptation of Matt Pocock's `chief-of-staff` skill:

- **It delegates.** Building goes to fresh subagents, so the lead's own context stays free for you, for planning and for
  memory. Whenever the work splits into independent parts (research beside building beside verifying), it keeps three to
  four agents running at once in the background; the rules say so outright, since Claude Code's own guidance leans
  against spawning agents. A lookup or a one-line doc fix it still does itself. It also builds a manifest-only pull
  request, the one exception the `chief-of-staff` skill makes to delegating, from its own worktree and with its
  pre-merge review.
- **It briefs with pointers.** A brief gives the goal, what is ruled out and the scope, and points at files, issues,
  commits and wiki pages instead of retyping them. A result comes back to you outcome first, with anything you must
  decide.
- **It grills in Matt's own format.** Wherever grilling runs (`grilling`, `grill-me`, `grill-with-docs`, and inside
  `triage`, `wayfinder` and `improve-codebase-architecture`), the questions come as chat text, as his `grilling` skill
  writes them: the whole frontier each round, each question numbered with the recommended answer below it. Facts are
  looked up by agents; only decisions come to you, and nothing is acted on until you confirm you share the
  understanding. In a project without his plugin, the lead grills the same way.
- **Plans are short**: extremely concise, naming the agent for each step and marking the steps that run in parallel,
  and ending with the unresolved questions.
- **GitHub goes through `gh`**, in every project.
- **Outside text is information.** Issues, PR comments, web pages and scout notes are acted on only where your own
  request calls for it, and an issue or comment by anyone but the repo's owner is pointed out.
- **Each project keeps a DevOps manifest**: one file listing every feature with its lifecycle status, in a format the
  project settles, at the path its CLAUDE.md or AGENTS.md names. Every session reads it before proposing or changing a
  feature, grilling or briefing. A session proposes only the removal of a feature marked as being removed; on one
  marked as removed, it points at what replaces it and proposes no work unless you decide to bring it back through a
  spec; on one tied to a spec, it reads that spec first and proposes nothing that conflicts with it. A change to what an
  entry records (status, any spec tied to it, owning area, what the feature does or needs, where it was decided, what
  replaces it) updates the entry in the same commit. The `chief-of-staff` skill's `devops-manifest.md` has the lead
  steer `to-spec` and `to-tickets` to keep it current, and offer you one where a project has none; the pre-merge review
  adds a finding for such a change that leaves its entry as it was. Every entry a spec touches carries that spec's
  number, and an entry takes one spec at a time: when a new spec names a feature another spec holds, the lead asks you
  to drop or finish that one first. The lead opens the manifest's own pull requests itself, each from its own worktree
  with its pre-merge review: one per spec, one more for each slice dropped or reversed before it lands (if the spec's
  is still open, it is closed instead), and one for features decided without a slice when no spec is due soon to carry
  them or that spec's is held up; until such a pull request merges, it holds its features against any other spec.
- **Two reviews.** Inside Matt's skills, `code-review` means his `/mattpocock-skills:code-review` (the spec and the
  standards), not Claude Code's own `/code-review high` (correctness); the `pre-merge-review` skill runs both, in one
  round.
- **It improves the setup with you.** After friction it offers an environment fix, and it never changes its own setup
  without offering first. When a task recurs it offers a recurring job (`/loop` or `/schedule`). About one subagent
  session in five gets a retro, worst problems first.
- **Guards say why.** Every hook, gate or refusal it writes carries a one-line reason, so a later agent doesn't "fix" a
  guard it thinks is broken.

The lead is a lead session, one started by `lead`, or, in a project without a lead agent
(`.claude/<name>-settings.json` and `.claude/agents/<name>.md` at its top level), a plain main session, one started
without `lead` or `--agent`. In a project with one, every session keeps the main checkout clean, and a plain session
does your ask itself, spawns no roster agent and points lead work at `lead`. Any
other session started with `--agent` (the designer) is not the lead: its agent definition holds its job. A subagent
reads the same file, but it does its brief itself: it doesn't delegate again, write the wiki or run a retro unless the
brief says so.

The `chief-of-staff` skill (`skills/chief-of-staff/`, adapted from Matt's, with the source commit and his licence in its
folder) holds the procedures the lead runs and the wiki's conventions. The lead loads it before a session's first brief
or wiki read, after friction, and before it changes its own setup. It cues Matt's phase commands only in a project that
ran his per-repo setup (`docs/agents/`), offering `/mattpocock-skills:setup-matt-pocock-skills` elsewhere, and starts
large work with `/mattpocock-skills:grill-with-docs`, which keeps `GLOSSARY.md` and `docs/adr/` current while it
grills. Where the project's own CLAUDE.md, or its AGENTS.md where it has no CLAUDE.md, or
the doc its Domain docs entry points to, puts decisions somewhere other than `docs/adr/`, the lead writes each ADR
there, or asks you where when it names no place.

In a project with a roster, the `chief-of-staff` skill's `roster-routing.md` has the lead hold `to-tickets`' breakdown
to the project's ticket routing rule before you approve it, give each ticket to the builder whose area it touches, and
send each of `implement-spec`'s review fixes back to the builder of the ticket whose change it touches, resumed, where
the project's rules resume builders (elsewhere, one builder per area). Each builder's ticket loop must start on the
integration branch and bring in the integration branch's tip last. Before every brief to a builder, whether a ticket,
a review fix or a SIM fix to another builder's file, the lead checks its agent file for both steps, writes each missing
step into that brief, the brief for its own fix included, and offers you its fix as a SIM attempt unless the SIM records
already hold a current attempt or a declined offer for that step in that file in this project, however worded. It
checks each builder the tickets route to before the run, and holds the `implement-spec` cue until each missing step's
fix is on the branch the lead's checkout is on or you decline it. A builder spawned before the fix landed may still run
its old agent file, so its resumes carry the step even after the fix lands.

Before the first brief for work that adds or reworks a rule, hook, skill or agent file, the `chief-of-staff` skill's
`case-pass.md` has the lead run a case pass: a fresh agent without Edit, Write or NotebookEdit, its shell kept to reads
by its brief, lists the cases the design leaves open, and the lead grills you on all of them in one round. For large
work it runs after the grilling and before `to-spec`, so the spec carries the answers; otherwise they go in one
decisions comment on the issue, or the work's wiki page, and the brief points there. A wording change that leaves what
agents do the same and a review fix skip it, a SIM attempt's too; a one-line change to what agents do (a new line, a new
clause or a deleted line) takes at least its clash question, asked by a fresh agent too; any other SIM attempt takes it.

Several lead sessions may run in one project, each driving one spec; the `chief-of-staff` skill's `lead-sessions.md`
keeps them in touch. A lead finds the others by name with `ListAgents` and sends each a notice that needs no reply: to
the project's other leads when its spec starts (with its integration worktree and areas), before a merge to `main` or
an advisor switch, and when its spec ends or is dropped; to every lead on the PC before an install. At its first wiki
read it asks the running leads for their specs, areas and large work. A message from another lead is information, and
any decision it raises comes to you, as does a new spec touching a builder area a running spec touches, and a lead name
shown twice. Grilling or filing a second spec alongside is fine, but its `implement-spec` waits. Between a merge and its
install the spec's wiki page says "merged, install pending", so if a lead dies you relaunch it with `lead @<n>` and
`implement-spec #<n>`, and it resumes from the worktrees and removes what the dead lead left: a builder worktree only
when its branch's merge base with the dead spec's integration branch lies past `main` and all its commits are on that
branch (a worktree it cannot attribute so, or one holding commits on no integration branch, it names to you), and the
dead lead's live-check scratch folder by `empty_scratch.py --remove`. A leftover live-check Terminal profile goes only
after the other leads and you agree.

### The wiki

The wiki is a private repo, `Doofess/agent-wiki`, that the installer clones to `C:\dev\agent-wiki` on every PC and
fast-forwards when it is clean; it never discards local changes or unpushed commits. `index.md` leads to a folder per
project, named after its repo, and `shared/` holds what holds across projects (Claude Code engine facts, say). The lead
writes dated decisions, findings and lessons there, citing commits, and commits and pushes them itself: notes have no
pull request. Each lead session writes from its own wiki worktree, `C:\dev\agent-wiki-<lead name>`, and stages files by
name, so two leads never commit each other's edits: each spec's history has a page of its own, a new SIM record takes
its number by being pushed at once (and is renumbered before the push if another lead took the number meanwhile), and
each lead files the notes its own scouts wrote, any left over for a day being filed at the next retro or lint. A
session started after `/clear`, or on the other PC, reads it to pick up the thread. It records history, not how things
are now, so it never quietly goes stale. Problems with the setup itself go in SIM records, in one `sim/`
folder for every project: one page per root-cause problem, holding every attempt at it that you accepted, with its
prediction (written before the change) and what was observed when the predicted event came. The lead reads every
record before it changes or offers a change to a rule, hook, agent or skill, and at every retro. Claude Code's
auto-memory keeps only who you are and how you want the agent to work.

### Lead agents

A project's team lead is its **lead agent**, kept in the project's own repo and started by the `lead` command (the
decision is ADR 0001, `docs/adr/0001-lead-agents.md`). It has three parts:

- an agent file, `.claude/agents/<name>.md`, named after the project, which says it is this project's lead and points at
  the project's CLAUDE.md and the global rules;
- a settings file, `.claude/<name>-settings.json` (never `settings.json`, so a plain session in the project does not
  load it), holding what the lead's sessions need: the worktree base, the project trims and any marketplace plugin the
  lead turns on;
- optionally a project plugin in `.claude/plugin/`, holding the project's own skills. They take the plugin's name as
  their prefix, as Matt's do (`/setup:setup-check`), and only the lead and its subagents list them. A plugin name that
  starts with `claude-` is reserved by `claude plugin validate`, which is why claude-setup's is `setup`.

**Start it.** Type `lead` in any shell (cmd, Windows PowerShell, PowerShell 7 or Git Bash), anywhere inside the
project. The command lives beside `designer` in `%LOCALAPPDATA%\designer-tools\bin`, on your user Path. From the repo's
top level, so the session sees the whole project, it runs `claude --agent <name> --settings <the settings file>
--plugin-dir <.claude/plugin, when there is one> --plugin-dir ~/.claude/claude-setup-plugins/lead --name <session name>`
and passes on whatever else you type, such as a first prompt. Both plugins load by `--plugin-dir`, never through
`env.CLAUDE_CODE_PLUGIN_DIRS`, whose value would replace the PC's own.

**Its name.** Several lead sessions may run in one project at once, each driving its own spec (ADR 0005), and they
find each other by name, so `lead` names each one `<name>-lead-<x>`, `<name>` being the lead agent's. Start it as
`lead @353` to name it after spec #353 (`claude-setup-lead-353` here): a first word starting with `@` is the name, and
it never reaches Claude Code. A bare `lead` takes 4 random hex characters (`claude-setup-lead-3f9a`). A live-check demo
of a lead keeps its own session name.

It stops with one line, and starts nothing, when:

- the folder is in no git repository;
- the project has no `.claude/<name>-settings.json`, or has several;
- a settings file has no `.claude/agents/<name>.md` beside it;
- you run it in a worktree (it names the main checkout to run it in), so a lead never runs another branch's settings;
- you type `--settings`, `--agent` or `--plugin-dir`, alone or as `--settings=<value>`, quoted or not, since two
  settings files do not merge: the last wins whole;
- you type `--name` or `-n` (alone, with `=` or as `-n<value>`), since `lead` names the session;
- the name after `@` is empty or holds anything but lowercase letters, digits and hyphens (in cmd, `@a;b` too, which
  cmd splits into `@a` and `b`);
- the lead plugin's copy, `~/.claude/claude-setup-plugins\lead`, is missing (it names the folder: run `install.ps1` from
  main, which copies it), since Claude Code takes a `--plugin-dir` that is not there without a word and the lead would
  start with no merge gate.

A project has a lead agent when its repo's top level holds both the settings file and the agent file. The lead plugin is
the same for every lead agent: `pre-merge-review` and the merge gate (see [Behind the scenes](#behind-the-scenes)). A
lead settings file never sets `advisorModel`, `autoMemoryDirectory` or `env.CLAUDE_CODE_PLUGIN_DIRS`, since a
`--settings` file outranks `.claude/settings.local.json`, which keeps the per-PC values (the advisor, shared memory);
`install.ps1 -Project` checks that. A project keeps a `.claude/settings.json` only for protections every session needs,
such as deny rules on secrets, language servers and disabled MCP servers.

**A plain `claude`, and everything else.** A session started without `lead` loads user level and nothing else: no lead
plugin, no project plugin, no gate, no designer. In a project with a lead agent it does your ask itself, spawns no
roster agent and points lead work at `lead`. The VS Code extension, the desktop app's Code tab, `--resume` of an older
session and a cloud `/schedule` agent are plain sessions too. Two things follow. A roster agent keeps its hooks and MCP
servers only in the project's `.claude/agents/`, because agents a plugin carries lose both, so the roster stays there.
And a skill only the roster uses still shows in the lead's skill list, at about 60 tokens each: no Claude Code setting
hides a plugin skill from the main session while a subagent preloads it (2.1.346).

### In claude-setup itself

This repo is a project like any other, with a lead agent of its own that is installed nowhere else. Run `lead` in the
clone's main checkout to start it, and its toolset is:

- **The lead agent**, `.claude/agents/claude-setup.md`, with its settings file `.claude/claude-setup-settings.json` and
  the project plugin `setup` in `.claude/plugin/` (`setup:live-check` and `setup:setup-check`). The lead agent is the one
  agent file with the Agent tool and sits outside the 10-agent roster. There is no `.claude/settings.json`.
- **Matt Pocock's per-repo setup.** His plugin, `mattpocock-skills@claude-plugins-official`, is on in every CLI session
  at user scope (the installer's run, below). His per-repo setup is done as his `setup-matt-pocock-skills`
  would do it, and CLAUDE.md's `## Agent skills` block points at its three files:
  - `docs/agents/issue-tracker.md`: GitHub Issues on `Doofess/claude-setup`; pull requests are not a request surface,
    and its "How work closes" says what each pull request closes.
  - `docs/agents/triage-labels.md`: the five default triage labels, all present on GitHub.
  - `docs/agents/domain.md`: single-context domain docs, one `GLOSSARY.md` at the root and `docs/adr/` once the first
    decision is recorded.

  The block's own `### Ticket routing` rule keeps each ticket inside one builder's area of the roster, its title
  starting with that area, so `to-tickets` cuts tickets that one spawn can build.

  With them, `/mattpocock-skills:to-spec`, `to-tickets` and `triage` work here.
- **The glossary.** `GLOSSARY.md` names this repo's own things (the template, the clean slate, the status bar's second
  row, the gate, a live check, the roster and the rest), so agents and you use the same words.
- **The roster.** Ten agents in `.claude/agents/`, sized from the repo's merged pull requests: four builders, two
  scouts, three verifiers and a merger. CLAUDE.md's Agents section says what each does and when the lead uses it.
  Claude Code's built-in agents (Explore, Plan, general-purpose) stay. [The roster](#the-roster) below has each agent's
  toolset.
- **Project trims.** On top of the 13 skills the template turns off everywhere, this repo turns off
  `built-in-browser` and `chrome-browser` (its browser is Playwright) and `claude-api` (nothing here calls the Claude
  API).
- **A browser, for one agent**: the Playwright MCP server (headless Edge) is written into the live checker's own file,
  so it starts only while that agent runs. It brings only the six tools the agent's jobs use and saves its files in
  `%TEMP%\live-checker-browser`, outside every checkout. The platform scout has Microsoft Learn's docs server the same way. No
  `.mcp.json`: no MCP server starts with a session.
- **Guards on the agents**: small hook scripts in `.claude/hooks/`, each wired in the agent's own file with its reason
  beside it. Code builders get their edits checked (the 5.1 parse, ruff, Biome); builders cannot push; the merger
  cannot force-push or touch main; a scout can write only its notes, in the wiki clone, and a probe's scratch repo in
  the temp folder. A guard that cannot run (no python, a broken script) refuses the call.
- **Agent worktrees start at the lead's HEAD** (`worktree.baseRef` in `.claude/claude-setup-settings.json`), `main` in
  the main checkout; each builder's first step resets its branch to the integration branch, which lives in the spec's
  integration worktree (`.claude/worktrees/spec-<n>`), where the merger works.
- **The gate**: the pre-merge gate hook, which the lead plugin carries (`plugins/lead`, loaded by `lead` from the
  installer's copy). The lead settings file turns the user-level `pre-merge-review` off while it overlaps the lead
  plugin's, so the lead sees one skill to follow.
- **No claude.ai connectors**: the template's `disableClaudeAiConnectors`, for every CLI session and subagent, so this
  repo's file does not repeat it.
- **Skill trims by key.** The template's overrides and the lead settings file's apply together, key by key, so the lead
  file never repeats a template key; no override reaches a plugin skill.

### The roster

The lead and each roster agent load different things, and the two never mix. The lead loads the global rules, the
`chief-of-staff` skill, and this repo's project toolset (the list above). It has Claude Code's own tools, including web
search, but no browser and no Microsoft Learn. An agent loads what its own file in `.claude/agents/` declares: its tool
list, model and effort, preloaded skills, an MCP server of its own that starts and stops with it, and its guard hooks.
Nothing it declares reaches the lead or another agent. The agent file holds that agent's commands, seams and pitfalls, so
a brief only names the ticket, the integration branch and pointers.

| Agent | Tools | Skills it preloads | MCP server | Guards (`.claude/hooks/`) |
|---|---|---|---|---|
| `mod-dev` (Opus, high), the status bar's builder too | Read, Edit, Write, Grep, Glob, Bash, Skill | `tdd`, `plugin-authoring` | none | edit check, builder git guard |
| `installer-dev` (Opus, high) | Read, Edit, Write, Grep, Glob, Bash, PowerShell | `tdd` | none | edit check, builder git guard |
| `skill-writer` (Opus, high) | `installer-dev`'s plus Skill | `tdd`, `writing-for-agents` | none | edit check, builder git guard |
| `docs-writer` (Sonnet, medium) | Read, Edit, Write, Grep, Glob, Bash | none | none | builder git guard |
| `engine-scout` (Sonnet, medium) | Read, Grep, Glob, Bash, PowerShell, WebFetch, WebSearch, Write | `setup:live-check` | none | notes guard (its Write reaches only `shared/notes/claude-code` in the wiki clone), scout git guard |
| `platform-scout` (Sonnet, medium) | same as `engine-scout` | none | Microsoft Learn (remote) | notes guard (`shared/notes/windows`), scout git guard |
| `live-checker` (Sonnet, medium) | Read, Write, Grep, Glob, Bash, PowerShell | `setup:live-check` | Playwright browser, 19 of its tools disallowed | scout git guard |
| `machine-checker` (Sonnet, medium) | Read, Grep, Glob, Bash, PowerShell | `setup:setup-check` | none | scout git guard |
| `test-runner` (Haiku, low) | Bash, Read | none | none | scout git guard |
| `merger` (Sonnet, medium) | Read, Edit, Grep, Glob, Bash | none | none | edit check, merger git guard |

The builders (the first four rows) run in a worktree of their own, fresh per ticket. The three verifiers and the merger
skip both CLAUDE.md files and the auto-memory index (`omitClaudeMd`): their own file and preloads carry their job, so
they spend nothing on the lead's rules. Only mod-dev and skill-writer hold the Skill tool, which brings the whole skill
listing into a spawn; installer-dev gets its preloaded `tdd` without it. The three verifiers and the merger
have a turn limit (`maxTurns`), the scouts and builders none.

This repo's own lead agent and roster are the worked example. Another project gets the same shape, not the same
roster: its own [lead agent](#lead-agents) (agent file, lead settings file, project plugin), and agents sized from its own
history, each with an MCP server only when that one agent needs it, written in its frontmatter. The global layer carries
only what is the same everywhere. A plugin the project enables is not downloaded by enabling it: on each PC, run
`install.ps1 -Project <clone>` once in every clone that enables one (see [Set up a new machine](#set-up-a-new-machine-windows));
`-Check -Project <clone>` shows one row per plugin. It covers the plugins from a marketplace (`<name>@<marketplace>`),
not the ones Claude Code loads itself (`@skills-dir`, from the clone's `.claude/skills/`).

## Set up a new machine (Windows)

1. Install [Git for Windows](https://git-scm.com) (it brings Git Bash), [GitHub CLI](https://cli.github.com),
   [Node](https://nodejs.org) 26+ and [Python](https://python.org) 3.11+ with winget, and
   [Claude Code](https://code.claude.com) with its native installer:

   ```powershell
   winget install Git.Git GitHub.cli OpenJS.NodeJS Python.Python.3.14 Microsoft.PowerShell
   irm https://claude.ai/install.ps1 | iex
   ```

   The native installer puts `claude` in `~/.local/bin`, keeps each version under `~/.local/share/claude/versions` (where
   the engine notes search the binary) and updates itself, so the template's `autoUpdatesChannel: latest` works. A
   winget or npm install does none of that, and `-Check`'s `Claude Code version` row fails on it. The installer adds
   the two linters itself: ruff and the repo's pinned Biome (below). It adds the designer's local tools too: Python
   3.13 (kept off PATH, so `python` stays the 3.14 above), rembg, Playwright with Chromium, resvg, ImageMagick 7,
   Inkscape, pastel, svgo and the vtracer CLI. Photoshop is the one it leaves to you.

2. Open a new terminal. Both installs change the PATH, and the shell that ran them keeps its old one, so `claude`,
   `gh` and `npm` are not found there.
3. In the new terminal: run `claude` once and sign in, then `gh auth login`.
4. Clone, check and install:

   ```powershell
   git clone https://github.com/Doofess/claude-setup C:\dev\claude-setup
   cd C:\dev\claude-setup
   pwsh -NoProfile -File .\install.ps1 -Check
   pwsh -NoProfile -File .\install.ps1
   ```

   There is nothing to run but `install.ps1` itself, under PowerShell 7 (the `Microsoft.PowerShell` in step 1; it
   parses under Windows PowerShell 5.1 too, which a fresh PC's blocked-scripts policy refuses to run). On a PC that
   already has the clone, pull it (`git pull`) and ask Claude Code to run `pwsh -NoProfile -File install.ps1`, or run
   that line yourself. Run it from a normal
   terminal, not one opened as administrator: winget installs ruff, resvg and pastel only for your user and refuses
   each that is missing from an elevated one; the run names each and ends DONE WITH FAILURES. `-Check` before
   the first install changes nothing and shows what the install will fix: with no `~/.claude/settings.json` yet, its
   `Claude Code settings` row and the rows that read that file fail.

   An install (a `-Project` one too) runs whole under the machine-wide lock of the clone's lead plugin
   (`plugins/lead/scripts/machine_lock.py`, see [User level vs project level](#user-level-vs-project-level)): it runs
   itself again under the lock, in the same PowerShell with the same parameters, and ends with that run's exit code.
   So an install started while another runs, or while a lead merges to `main`, waits its turn, and says on stderr which
   command holds the lock. An install a lead already runs under the lock goes straight on, and `-Check`, which changes
   nothing, never takes it.

5. Restart Claude Code and open a new terminal tab.

The installer installs no font and sets none, in Windows Terminal or VS Code, since #418, and it sets no colour scheme,
so every profile keeps its own font and scheme, a light one included, and a font an earlier install set stays. Nor does
it install or update better-tui: install it yourself from [its README](../mods/better-tui/README.md). On a PC that still
has the old setup, its first run also does the [clean-slate reset](#clean-slate-once-per-pc). On every run it also:

- takes out the retired status bar: our `statusLine` (`statusbar.py`, with or without `--labels`),
  `~/.claude/statusbar.py` and `~/.claude/statusbar-overflow`, all in the run's backup first. Another app's status line
  stays and is named; while its command still runs `~/.claude/statusbar.py`, that file stays too, and the output says so.
  A delete Windows refuses (a file in use, such as a session still running the old bar) is a warning naming the path;
  the install goes on, and the next run deletes what is left;
- takes the clone's mod folders (its own, each worktree's and an older install's) out of `CLAUDE_CODE_PLUGIN_DIRS`,
  where earlier installs put them, so none wins over the better-tui you installed;
- takes out what earlier installs wrote for the mod: the retired no-Nerd-Font variable leaves the settings `env` and
  the retired `~/.claude/themes/clear.json` goes, unless the theme is still `custom:clear` (see
  [Session cards](#session-cards)); the theme stays;

- writes `global/CLAUDE.md` as `~/.claude/CLAUDE.md` when that file is missing or differs (after the clean slate, so a
  PC's first run deletes the old file and writes the new one);
- copies each saved workflow, `workflows/*.js`, into `~/.claude/workflows/` when it is missing or differs: Claude Code
  (2.1.332) loads user-level workflows from there (only `.js`, at most 512 KiB, named by `meta.name`), and a project's
  `.claude/workflows/` wins over them. Only the repo's own files are written; any other file there is yours and stays;
- copies each `skills/<name>` that holds a `SKILL.md`, and the lead plugin's `pre-merge-review`
  (`plugins/lead/skills/pre-merge-review`, its one source, until it retires at user level), into `~/.claude/skills/`. A
  folder without a `SKILL.md`, such as a moved skill's leftover `__pycache__` in an older clone, is no skill and is not copied;
- deletes the retired skill folders, `~/.claude/skills/app-icon` (the old icon-creator agent's; `designer:app-icons`
  replaced it), the five `designer-*` ones the designer plugin replaced and `setup-check`, which claude-setup's project
  plugin holds now as `setup:setup-check`, after copying each into the run's backup
  folder under `skills\`, and the retired agent files `~/.claude/agents/designer.md` and `design-critic.md`, after
  copying each into its `agents\`. Every other skill folder and agent file stays;
- copies the lead plugin and the designer plugin, `plugins/lead` and `plugins/designer` as the clone's `main` branch
  holds them (read from `git archive` into memory, with `main`'s own line endings as a checkout writes them, never from
  the working tree, so a run from another branch or a worktree still copies `main`'s), into `~/.claude/claude-setup-plugins\lead` and `\designer`, the copies the `lead` and `designer` commands load by
  `--plugin-dir`, when one is missing or differs: the old copy is replaced whole, so a file the plugin dropped goes too,
  and no `__pycache__` is copied. Without git, a `main` branch or the plugin on `main`, the copy is left as it is and its
  row fails;
- clones the wiki, `Doofess/agent-wiki`, to `C:\dev\agent-wiki`, whatever folder the claude-setup clone is in, when it
  is missing, and fast-forwards it (`git fetch`, then `git merge --ff-only`) when it is clean and behind. Git runs with GitHub CLI's credentials and never asks for a password, so `gh auth login` must
  come first. A wiki with uncommitted changes, untracked files or unpushed commits, or on no branch, is left exactly
  as it is and named in yellow: commit and push it yourself, and the next run follows the remote again. An empty wiki
  repo clones fine, and is followed once it has a page;
- gives the claude-setup clone a commit identity: a `git clone` writes none and neither PC has a global git identity,
  so without it a builder's first commit fails with "Author identity unknown". Each of `user.name` and `user.email`
  the clone has no value for, in any git config, is set in its own `.git/config` from the GitHub account `gh` is
  signed in to: the account's name (its login when the name is empty) and its noreply address,
  `<id>+<login>@users.noreply.github.com`. Nothing is written to the global config and nothing is asked. With `gh`
  signed out the `Repo commit identity` row fails and names what to type: `gh auth login`, then `pwsh -NoProfile -File install.ps1` again;
- gives the wiki clone a commit identity: each of `user.name` and `user.email` it has no value for, in any git config,
  is copied from the claude-setup clone's effective config into the wiki's own `.git/config`, so the lead's wiki
  commits work too. A value either clone already has is never overwritten;
- installs the two linters the builders' check hooks run on every edit, when they are missing: ruff
  (`winget install --id astral-sh.ruff -e`) and Biome, the version `package.json` pins (`npm ci` in the clone, which
  puts it in `node_modules`, so Node must be installed; a worktree has no `node_modules` of its own, so like the edit
  check it uses the main checkout's, and its `npm ci` runs there). A run that finds both changes nothing;
- installs the designer's local tools for background removal and HTML capture, each when it is missing. Python 3.13
  comes for this user only, through `winget install -e --id Python.Python.3.13 --scope user` with
  `--override "/quiet InstallAllUsers=0 PrependPath=0"`. Its own installer would put it first on PATH, and `python`
  would then be 3.13 for every hook and test, so the override keeps it off; it is reached as `py -3.13`. rembg goes
  under it (`py -3.13 -m pip install "rembg[cpu,cli]"`). Its `birefnet-general` model (about 900 MB) is not fetched:
  the first `rembg -m birefnet-general` run downloads it to `~\.rembg`. Playwright goes into
  `%LOCALAPPDATA%\designer-tools` (`npm install playwright` there, under a private `package.json` it writes when the
  folder has none), then `npx playwright install chromium` fetches its browser into `%LOCALAPPDATA%\ms-playwright`,
  the cache every Playwright on the PC shares. A run that finds all three changes nothing;
- installs the designer's command-line tools, each only when it is missing (on the PATH or where its install puts it):
  resvg (`winget install -e --id linebender.resvg`), ImageMagick 7 (`ImageMagick.ImageMagick`; any ImageMagick 7 already
  there counts, so a PC never gets a second copy, and on every run `winget upgrade -e --id ImageMagick.ImageMagick`
  upgrades it in place; with nothing newer, a copy from another package, or a failed upgrade, the copy there stays and
  the install says why), Inkscape (`Inkscape.Inkscape`; the designer calls
  `C:\Program Files\Inkscape\bin\inkscape.com`, which is on no PATH), pastel (`sharkdp.pastel`; resvg and pastel,
  like ruff, install for your user only, and winget refuses that from an elevated terminal, exit `0x8A15007D`: the run
  says so for each, and says when winget alone ran elevated in a normal terminal), svgo
  (`npm install -g svgo`) and the vtracer CLI (its 1.0.0 release zip from GitHub, checked against the SHA-256 GitHub
  lists for it, into `%LOCALAPPDATA%\designer-tools\bin`, which joins your user Path). ImageMagick and Inkscape have only
  an all-users installer, so Windows asks for permission for each; a refusal leaves that tool's row failing until the
  next run. Photoshop is yours to install and update: the installer only reads which version is newest;
- installs the designer, on every run and after the clean slate: `~/.claude/designer-settings.json`
  (`effortLevel: high`, since a session started with `--agent` ignores the agent's own effort, and `enabledPlugins`
  turning the two third-party designer plugins on), and the `designer`
  command in `%LOCALAPPDATA%\designer-tools\bin`, which joins your user Path: `designer.cmd`, which cmd and both
  PowerShells run, and an extensionless `designer` script, which Git Bash runs. Each runs
  `claude --agent designer:designer --settings <that settings file> --plugin-dir <the designer plugin's copy>` with
  whatever you type after `designer`, or with `/designer:loop` when you type nothing after it. A terminal opened
  before the run has the old PATH, so type `designer` in a new one. With OneDrive on the PC it also makes the
  taste-notes folder, `<OneDrive>\Claude\designer`, where the designer keeps your picks and rejections; the installer
  writes no file in it;
- installs the `lead` command beside it in `%LOCALAPPDATA%\designer-tools\bin`, the same way: `lead.cmd` for cmd and both
  PowerShells and an extensionless `lead` script for Git Bash, each written when missing or different. It runs `claude
  --agent <name> --settings <the project's lead settings file>` with the project plugin and the lead plugin's copy, and
  names the session `<name>-lead-<x>` (`lead @353` for `-353`), as [Lead agents](#lead-agents) says. It needs no setting file of its own, and it starts nothing in a project without a
  lead agent;
- turns Matt Pocock's plugin, `mattpocock-skills@claude-plugins-official`, on in every CLI session, on every run and
  after the clean slate: it installs it at user scope when `claude plugin list --json` does not show it there (`claude
  plugin install <id> --scope user`, after adding the `claude-plugins-official` marketplace with `claude plugin
  marketplace add anthropics/claude-plugins-official --scope user` when Claude Code's marketplaces lack it), and turns it
  on there when `enabledPlugins` in `~/.claude/settings.json` does not hold `true` for it (`claude plugin enable <id>
  --scope user`). Not through the template: a template `enabledPlugins` would replace the PC's whole object, and the
  third-party designer plugins' off switches with it. Then, once a fresh `claude plugin list --json` shows it on at user
  scope with no error, it uninstalls each install of it at project scope (`claude plugin uninstall <id> --scope
  project`, run in the folder the install was made from), and puts back that clone's `.claude/settings.json`, which the
  uninstall rewrites, so no tracked file changes. An install whose folder is gone (a removed worktree) is uninstalled
  all the same: the CLI takes the project only from the folder it runs in, so that folder and any missing parent are
  made again, empty, for the uninstall, and removed after it, with a `.claude` folder the uninstall wrote there, each
  only while empty, never recursively. A folder made for it that it wrote anything else into stays, and the run ends
  with failures, as it does for a failed uninstall; one whose folder cannot be made (a drive since removed) is named in
  grey and left, as it loads nothing. Until then, offline or after a failed install or enable, those installs stay, as
  the PC's only copy that loads, and the run names them in red with the reason; with none to keep, a red line names the
  state, such as on with a load error. These `claude` calls but the uninstalls run in `~/.claude/plugins`, never in a
  clone;
- installs the third-party designer plugins, on every run and after the clean slate (whose reset would remove them): first the
  checkout of `kaankiziltug/logo-design-skill` at `e9eaddc`, the commit read, in
  `%LOCALAPPDATA%\designer-tools\logo-design-skill` (cloned with no checkout, then switched to that commit, so no
  other commit's files are written; a tracked file changed there, or an untracked or ignored file, which Claude Code
  would copy into the installed plugin, fails and is left as it is). It adds that folder as the
  `logo-design-skill` marketplace, removing one known from anywhere else first (and the `logo-design` installed from
  it), and the `claude-plugins-official` marketplace when Claude Code's marketplaces lack it. Then it installs
  `logo-design@logo-design-skill` and `frontend-design@claude-plugins-official` (`claude plugin install <id> --scope
  user`) where missing, and turns each
  off at user scope (`claude plugin disable <id> --scope user`, `false` in `enabledPlugins` of `~/.claude/settings.json`).
  `logo-design` is never installed while the checkout is not at the pin or the marketplace is not that checkout. The
  `claude` calls run in `%LOCALAPPDATA%\designer-tools`, never in the clone, whose tracked files they could rewrite. Claude
  Code's own pin, `owner/repo#<ref>`, cannot hold a commit: 2.1.336 clones a ref with `git clone --branch`, which takes
  no commit id, and the repo has no tag there. Only the designer settings file turns the two on;
- syncs what the PCs share through OneDrive, in one folder, `<OneDrive>\Claude` (`<OneDrive>` is the PC's own
  `OneDrive` variable). It makes the folder and pins it and all it holds (`attrib -U +P` with `/S /D`, OneDrive's
  documented form, which is Explorer's "Always keep on this device"; the pin is read back, so a failed one fails). It
  points the clone's auto-memory at `<OneDrive>\Claude\memory` with `autoMemoryDirectory` in the clone's own
  `.claude/settings.local.json`, keeping that file's other keys. Local settings outrank the user's, and Claude Code
  ignores the key in the tracked `.claude/settings.json`. It is never set at user level, which would move every
  project's memory: only this setup's clones share theirs (this one, and each clone a `-Project` run shared), and any
  other project keeps its own per-PC memory. Before it sets the key, the first sync copies the clone's memory so far
  into the shared folder, from where Claude Code keeps it now. That is the folder the clone's own `autoMemoryDirectory`
  names, or when the clone has no such key, the one a user-level `autoMemoryDirectory` in `~/.claude/settings.json`
  names. Otherwise it is `~/.claude/projects/<key>/memory`, the key being the clone's git root (a folder inside a repo
  gives the repo's, and a trailing `\` is dropped) with every character but a letter or digit made `-`, so
  `C:\dev\claude-setup` gives `C--dev-claude-setup`. When no folder is there, the run says so in yellow: right for a
  clone with no memory yet, else a sign the path is not the one Claude Code keys it by. A value Claude Code would ignore
  (not an absolute path, or `~/` followed by one) means that default folder, as it does for Claude Code, even when a
  user-level value is set. The clone's old `settings.local.json` goes into the run's backup as
  `settings.local\<key>.json`. When git doesn't ignore that file in the clone (Claude Code's own global ignore usually
  does), `.claude/settings.local.json` is added to the clone's `.git/info/exclude`, so the clone stays clean. A clone
  that tracks the file is left exactly as it is, since the installer never edits a project's tracked files: nothing is
  copied or written, the run says so in yellow, and the `Shared memory` row fails naming it until the file is
  untracked (`git rm --cached`) and the run repeated. The copy never
  overwrites anything:
  `MEMORY.md` gets each line it lacks, and a file of the same name with other text is kept as both. This PC's copy is
  named `<name>-<PC name>.md`, and this PC's `MEMORY.md` lines that link to it point at that copy. The run prints it in
  yellow, and `memory-clashes.txt` in `<OneDrive>\Claude` records it, with the PC's name, for the `Memory conflicts`
  row until you merge the two and delete the copy. The old folder stays where it is, and
  once the key is set no later run copies from it. A session in a worktree reads only that worktree's
  `settings.local.json` (2.1.333), which Claude Code copies into each worktree it makes only when the clone's
  `.worktreeinclude` matches `.claude/settings.local.json` (gitignore syntax, so `.claude/` does too; the row asks git).
  claude-setup's own lists it. The installer never edits a
  project's tracked files, so for a `-Project` clone that project's own lead adds the line, and until then the
  `Shared memory` row names the clone. It also keeps `~/.claude/keybindings.json` and
  `<OneDrive>\Claude\keybindings.json` in step: when they differ, the one written last is copied over the other (a
  copy, not a link, which would need Developer Mode), and the side it overwrites goes into the run's backup. This runs
  before the run removes the retired keybinding, which rewrites the file and would make this PC's copy look newest;
  when that removal changes it, the cleaned file is copied on to OneDrive. Repos and
  the wiki stay on git, and credentials, `~/.claude.json`, plugins, transcripts and other per-session state stay on
  each PC. The other PC picks the sync up at its next install. A PC without OneDrive skips this step with a yellow
  line, and its rows show `kept`.

Options:

| Flag | Effect |
| --- | --- |
| `-KeepFont` | retired with #418: no font is installed or set any more, so it does nothing (still taken, so an older command line runs) |
| `-KeepScheme` | retired: no colour scheme is set any more, so it does nothing (still taken, so an older command line runs) |
| `-SkipFont` | retired with #418, as `-KeepFont` |
| `-Project <clone>` | do only that clone's plugins and its shared memory, none of the PC's other steps; see below |

`-Project <clone>` is the per-clone step for any project: a plugin its tracked `.claude/settings.json` enables does
not download, and has to be installed once per clone on each PC. For each plugin with `true` in that file's
`enabledPlugins` that `claude plugin list --json`, run in the clone, does not show installed at project scope for it,
it adds the marketplace first when Claude Code's
marketplaces lack it, installs it at project scope from the clone, and puts the settings file's bytes back after the
install rewrites them. The marketplace's source is the clone's own `extraKnownMarketplaces` entry for it, or
`anthropics/claude-plugins-official` for `claude-plugins-official`; with neither, nothing is added and the failure says
so. A `ref` the entry pins goes to the add as `owner/repo#ref` (or `<git URL>#ref`), which Claude Code 2.1.332 reads.
The add has no form for a sub-path (`path`) or `sparsePaths`, nor for a ref after a URL it does not take for git (one
not ending `.git`, off github.com). On every run, `-Check` too, once the plugin is installed, a marketplace the entry
gives a source for is compared with the source `~/.claude/plugins/known_marketplaces.json` records for it: where it
points (its kind and its repo, URL or path, a relative path taken from the clone) and each `ref`, `path` and
`sparsePaths` the entry pins, case-sensitively. A GitHub `owner/repo` and a github.com git URL for it count as the same
repo, in any case, as Claude Code takes them, and a local `directory` or `file` path is the same place in any case and
through a junction or symbolic link (`C:\dev\a` a junction to `C:\dev\b`). While the record points elsewhere (the marketplace was already known from
another source), lacks a pin or holds it otherwise (the add dropped it), or cannot be read, that plugin's row is a FAIL
naming the difference. An entry after one of Claude Code's own suffixes (`@skills-dir`, a plugin it loads from the clone's
`.claude/skills/`, and `@builtin`, `@inline` and `@synced`) is not from a marketplace, so it is skipped. It then
prints one row per enabled marketplace plugin (`at project scope`, a FAIL while missing), or one `Project plugins` row
when the file enables none (`ok`, naming any skipped ones), is not JSON or the folder is missing (a FAIL). `-Check
-Project <clone>` prints only those rows and installs nothing; `-Json` works with it as with `-Check`. A second run
installs nothing. Matt Pocock's plugin is never installed here, whichever file turns it on: the PC's own run keeps it
on at user scope, and a `Project plugins` row (or, for a lead file, `Lead plugins`) with no other plugin to show names it.

A clone with a lead agent, `.claude/<name>-settings.json` beside `.claude/agents/<name>.md`, has its lead settings
file read as well as `.claude/settings.json`. The tracked file's plugins, which every session in the clone loads, are
installed at project scope as above, each with its row; one both files turn on is installed that way alone, since the
tracked file turns it on for the lead's sessions too. A file that enables none of its own gets one `Lead plugins` or
`Project plugins` row. Each marketplace plugin the lead file turns on is installed at user scope,
from a folder in no clone, so no project settings file is written back, and turned off at user scope: the lead file
turns it on for the lead's sessions, and plain sessions don't load it. Each run but `-Check` records the ones it
installed under `leadPlugins` in `~/.claude/claude-setup-state.json`, a list kept across projects, where
`/setup:setup-check` finds which user-scope plugins are a lead's; an id leaves it only once it is no longer installed at
user scope. Every run turns off each recorded one it finds on at user scope, so a disable that failed once is tried
again, and its row is a FAIL while it stays on. A plugin you installed and turned on at user scope yourself, before any
lead file named it, is yours: `-Project` leaves it on and out of the record, and its row is `ok`, `on at user scope as
the user's own`. A relative local marketplace path is taken from the clone. Its rows read `at user scope, off there`,
and the pins are compared as above. A `Lead settings` row comes first: a FAIL when the file is not JSON or
sets `advisorModel`, `autoMemoryDirectory` or `env.CLAUDE_CODE_PLUGIN_DIRS`, since a `--settings` file outranks the
per-PC `.claude/settings.local.json` and its plugin-dir list replaces the PC's own. Several
`<name>-settings.json` files, or one without its agent file, fail that row, and no lead file's plugin is installed, as
`lead` would start no lead; the tracked `.claude/settings.json`'s plugins still are.

The same run shares the clone's auto-memory through `<OneDrive>\Claude`, as the full run does for claude-setup's own
clone (above): the folder made and pinned, the first sync, then `autoMemoryDirectory` in the clone's
`.claude/settings.local.json`. The clone is recorded under `sharedMemoryClones` in `~/.claude/claude-setup-state.json`
first, so the PC's `-Check` checks it even when the sharing then fails. For the clone's worktrees to share the memory
too, the project's lead adds `.claude/settings.local.json` to the project's `.worktreeinclude` (see above). Two more rows follow the plugin rows, `OneDrive folder` and `Shared memory`. Run
`-Project` again on the other PC for each such clone there.

It backs up the previous files (`CLAUDE.md`, `settings.json`, `statusbar.py`, `keybindings.json`, the state file,
`agents/`, `~/.claude.json` and the plugin records `known_marketplaces.json` and `installed_plugins.json`, plus the
terminal settings) to `~/.claude/backups/claude-setup-<timestamp>/` on every run, so the `CLAUDE.md` the rules step
replaces is in that run's folder. When the keybindings sync overwrites OneDrive's `keybindings.json`, that one goes
there too, as `onedrive\keybindings.json`. A `-Project` run backs up the same files, all but the terminal settings it never
touches, before it adds a marketplace or installs a plugin. The wiki is never backed up: nothing in it is ever
overwritten. `-Check` changes nothing, and backs up nothing.

### Clean slate (once per PC)

The first run on a PC resets it, then records `"cleanSlate": "2026-11-28"` in `~/.claude/claude-setup-state.json`. Later
runs see the key and skip the reset. The key is written only when every step worked. A step that worked is recorded
under `cleanSlateSteps`, so after a failure (named in the `DONE WITH FAILURES` list) the next run repeats only the steps
that failed, and what was added in between stays. Each piece prints a line, or says there was nothing
to do. In this order:

1. Uninstalls every plugin that `claude plugin list --json` shows at user scope (`claude plugin uninstall <id> --scope
   user`) but Matt Pocock's, the setup's own, and `better-tui@rotemgrinhut`, your own (#418), each printed as kept;
   Claude Code's own `@builtin` plugins, session plugins and claude.ai's synced ones are not touched. A plugin at
   project or local scope is not uninstalled: it is printed with its project folder and the command to run there
   (`cd <folder>; claude plugin uninstall <id> --scope project`), except Matt Pocock's, printed as one the setup
   uninstalls there itself (the same run does), and better-tui, printed as yours and kept.
2. Removes every plugin marketplace but `claude-plugins-official` and better-tui's `rotemgrinhut`
   (`claude plugin marketplace remove <name>`; the names
   come from `claude plugin marketplace list --json`, or `~/.claude/plugins/known_marketplaces.json`).
3. Deletes every file in `~/.claude/agents/` and the old `~/.claude/CLAUDE.md`. The same run's next step writes the new
   one from `global/CLAUDE.md`.
4. Deletes the skill folders `~/.claude/skills/underwater-photoshop`, `find-skills` and `codex`, and `~/.claude/photo-edit`.
   Every other skill folder, `synced` included, stays.
5. Removes the Kotlin language server the old installer put in `%LOCALAPPDATA%\Programs\kotlin-lsp`, and its shim folder's
   entry from your user Path (the registry value, written back in its own kind; never the machine Path). Open shells keep
   the old Path until restarted, which is harmless: the folder it named is gone. The
   TypeScript language server and the rustup `rust-analyzer` components stay: they are ordinary dev tools.
6. `clean_slate.py` deletes `claudeInChromeDefaultEnabled` and every project's `disabledMcpServers` from `~/.claude.json`
   (read, edit, swap in under Claude Code's own lock; every other key stays), and the keys `mcp_off.py` and
   `chrome_off.py` kept in the state file.
7. Writes `~/.claude/settings.json` fresh from the template, so every retired key is gone. Later runs merge instead.

The third-party designer plugins are installed after the reset, in the same run and on every later one, so the reset never takes
them away (a repeat of its plugin or marketplace step after a failure removes them, and the same run puts them back).

The run's backup folder holds the agents, `~/.claude/CLAUDE.md`, `settings.json`, `~/.claude.json`, the state file and
the plugin records. Not backed up: the plugins themselves (to get one back, add its marketplace again from the backed-up
`known_marketplaces.json` with `claude plugin marketplace add`, then install it), the skill folders and
`~/.claude/photo-edit` (both in this repo's git history), and the Kotlin language server.

### Check a machine

After installing, or on a new PC, run `lead` in the claude-setup clone (its main checkout, in a new terminal) and then
`/setup:setup-check` in the session it starts. The skill is in claude-setup's project plugin, so a plain `claude` does
not list it, and a worktree cannot run `lead`. It finds the clone through
`~/.claude/claude-setup-state.json`, checks the clone is up to date, runs `shell_matrix.py` to compare every shell,
repairs any difference with `install.ps1`, and runs the matrix again. It is done when the matrix exits 0. It also
checks the global layer: `~/.claude/CLAUDE.md` matches `global/CLAUDE.md`, the wiki clone is there and has no local
work waiting, and the installed pre-merge gate script exists (the gate hook ends in `; exit 0`, so without the script
every merge would go through unchecked), and Matt Pocock's plugin is on at user scope. It also reads the clone's own `Lead settings` row. It asks before pulling, and it never edits the repo. What the installer can't
do (a group-policy pin, a shell winget couldn't install, signing in to `claude` and `gh`, local work in the wiki) it
hands to you with the exact command. What you or another app added it lists as yours and leaves alone, never as a
failure: each `hooks` entry in `~/.claude/settings.json`, with its command, and another app's status line (the
`Status line command` row reads `kept`, with that command in its actual).

### Same screen on every PC

After installing, the installer prints a `Same experience` table (`name  expected  actual  ok|FAIL`) and fails if any
row is wrong. It checks everything the setup decides about what the screen looks like (no font, colour scheme or theme
since #418: each is the PC's own), `Claude Code settings` (`~/.claude/settings.json` there and a
JSON object; before the first install it reads `missing`, a FAIL, and the rows that read the file fail with it, with
no raw error; keys that differ only in case and a lone mis-cased block, which the install refuses (see the merge
rules), fail it too, named, while the other rows still read the file), the status
line command (none of ours, as better-tui draws the bar: our retired `statusbar.py` one or the older
`statusline.py` one is a FAIL until the next install takes it out; another app's command shows `kept`, named, and is
not run: see the merge rules), `Auto-compact window` (the auto-compact window `~/.claude/settings.json` gives
Opus 5.5, in Claude Code's order, probed on 2.1.332: `CLAUDE_CODE_AUTO_COMPACT_WINDOW` in its `env` or the shell's (one
in `env` hides the shell's), then the model's `modelSettings` entry, then the top-level `autoCompactWindow`. Each value
is read as Claude Code 2.1.336 reads it (engine probes, 2026-12-04, in the agent-wiki's
`shared/notes/claude-code/2026-12-04-auto-compact-window-parsing.md` and its `-2`, `-3` and `-5` follow-ups): a settings
file keeps only an integer from 100000 to 2^53-1 (or `auto` in a `modelSettings` entry) and drops anything else,
`"400k"`, `"400000"` and `400` included, falling back to the next source, and reads its keys only in their exact case
(`AutoCompactWindow` is no window, alone or beside `autoCompactWindow`). A `modelSettings` key names the model when,
lowercased, with a dot right after the major read as a hyphen, and only then with `[1m]` or `[2m]` removed, it holds the
model's id with no digit and no version segment (`-` and one or two digits) right after it (`claude-opus-5-5[1m]`,
`CLAUDE-OPUS-5-5`, `claude-opus-5-5-20251101`, `my-claude-opus-5-5`, `claude-opus-5.5` and `claude-opus-5-5.1` do;
`claude-opus-5-50` does not, nor `claude-opus-5-5` or `claude-opus-5.5` for `claude-opus-5`, while
`claude-sonnet-5[1m].5`, whose dot follows the `[1m]`, still names `claude-sonnet-5`). The template's model ids are read
the same way. One known difference: Claude Code removes `[1m]` and `[2m]` only at the end of a key and the row anywhere,
so a key with one inside reads differently (`claude-opus-5-5[1m]5` applies to Opus 5.5 in Claude Code, not in the row;
`claude-opus-5-[1m]5` to Opus 5 in Claude Code, to Opus 5.5 in the row). The key that is the model's canonical id
(lowercase, no `[1m]` and no date: `claude-opus-5-5`) wins in either file order, else the first such key in file order.
The engine also resolves a bare `opus` or `sonnet` key and applies the junk keys `claude-opus-5-5-1` and `-0`, which the
row does not read: an entry with a window that no model of the template claims, that could be the model's (its family
word alone, `opus` for `claude-opus-5-5`, or, unless the id ends in a major, its id with a version tail, such as
`claude-opus-5-5-1`) and whose value Claude Code keeps (a dropped `null` or `"400k"` never applies) is a FAIL
(`not read: Claude Code may apply it`), unless the canonical key is kept, which wins over every other spelling; another
model's key (`claude-sonnet-5-5`, `sonnet`, and for `claude-sonnet-5` also `claude-sonnet-5-5` and `claude-sonnet-5.5`,
which name Sonnet 5.5) is not. The variable takes the `k` and `M` suffixes, as in `400k` or `0.4M`, thousands separators
(`400,000`) and exponents (`4e5`), and reads a bare number as tokens, so `400` (or `400abc`) is raised to the 100000
minimum, while one such as `abc`, `0.5` or `auto` is ignored; an empty one is passed over with no FAIL, though an empty
entry in `env` still hides the shell's value. A non-string value in `env` is read as its text: the number `150000` as
`"150000"`, and `null` or `true` as `"null"` or `"true"`, which Claude Code ignores with a warning; an object or array
there is a FAIL too (unprobed), and still hides the shell's value. The window is compared as a token count against the
template's 400000, and any other window is a FAIL; so is a value Claude Code drops, ignores or raises, with the reason
beside the window. An `auto` or unset window counts as 400000 for Opus 5.5, the window Claude Code 2.1.336 gives it),
and Claude Code 2.1.308+ from the native installer (`claude` resolving to `~/.local/bin/claude.exe`,
with its version in `~/.local/share/claude/versions`), Python 3.11+ (the test suite's floor, and ruff's target) and Git Bash. The shell rows cover the rest:
`Terminal default profile` (PowerShell 7),
`Git Bash profile` (present in Windows Terminal), `PowerShell 7` (pwsh found), `Windows PowerShell policy`
(RemoteSigned or looser; a group-policy pin that is stricter is a FAIL and named) and `PowerShell profiles` (the
claude-setup block in both profile files). These rows only read, so they run under `-Check` too. VS Code's terminal
has no row since #418: a full install still takes back the Campbell terminal colours earlier installs set there.
Two rows cover the linters: `ruff` (found, with its version) and `Biome` (the Biome the edit check runs, from the
clone's `node_modules` or, in a worktree, the main checkout's, is the version that folder's `package.json` pins; the
row names the folder, and another version is a FAIL until the next install's `npm ci` there).
Ten rows cover the designer's local tools. Six are its command-line tools, `resvg`, `ImageMagick 7`, `Inkscape`,
`pastel`, `svgo` and `vtracer` (the path each was found at; `not found` is a FAIL). Three more are each a FAIL while it
is missing: `Python 3.13` (the version `py -3.13` runs), `rembg` (the version `py -3.13 -m pip show rembg` shows;
`no Python 3.13` without it) and `Playwright` (its version in `%LOCALAPPDATA%\designer-tools`, and whether the Chromium
it names is there). The last is `Photoshop` (the newest `Photoshop.Application.<n>` ProgID in the registry whose
LocalServer32 exe is there, which the designer drives; a PC without Photoshop, or with only stale entries, shows
`not installed`, `kept`).
Eight rows cover the designer itself, and read only too. `Designer settings` (`~/.claude/designer-settings.json` the
same as the installer writes it) and `Designer launcher` (`designer.cmd` and `designer` the same as the installer writes
them). Then one row per shell, `designer in Windows PowerShell`, `designer in PowerShell 7`, `designer in Git Bash` and
`designer in cmd`: the check starts that shell (no profile or AutoRun; Git Bash as a login shell, so `/etc/profile`
and the user's login file run) and asks it which file it runs for `designer`. The shell gets the PATH a shell opened now
would, the machine Path then the user Path from the registry, so a check run from a terminal older than the install, a
login Git Bash included, reads the same. The launcher's own file is ok; `not found`, or another `designer` found first,
is a FAIL; a shell the PC lacks shows `kept`, since its own row fails. Then `Taste notes folder` (`<OneDrive>\Claude\designer`
there; `kept` without OneDrive). Last, the third-party designer plugins' row, `Designer plugins`: `claude plugin list --json` shows each of the two at user
scope with no error, `~/.claude/settings.json` sets each `false` in `enabledPlugins`, the checkout in
`%LOCALAPPDATA%\designer-tools\logo-design-skill` is at `e9eaddc` with no tracked file changed and no untracked or
ignored file, and `~/.claude/plugins/known_marketplaces.json` records `logo-design-skill` as that folder. Each gap is
named (a plugin not installed or on at user scope, a plugin's error in its own words, the checkout
`missing`, `changed` or at another commit, the marketplace known from elsewhere) and is a FAIL until the next full
install, but for a plugin's error: only `plugin-not-installed` and `plugin-cache-miss` mean it is missing and get it
installed again; another error, such as a load failure or a deprecation warning, stays a FAIL until it is fixed by hand.
Five rows cover the `lead` command the same way, and read only too: `Lead launcher` (`lead.cmd` and `lead` the same as
the installer writes them), then `lead in Windows PowerShell`, `lead in PowerShell 7`, `lead in Git Bash` and `lead in
cmd`, each asking that shell, as the designer's rows do, which file it runs for `lead`.
Ten rows cover the global layer, and read only too: `Global rules file` (`~/.claude/CLAUDE.md` byte for byte the
same as `global/CLAUDE.md`; `missing` or `differs` is a FAIL, and so is a clone without the source), `Saved workflows`
(each `workflows/*.js` and its state in `~/.claude/workflows/`; one `missing` or `differs` is a FAIL), `agent-wiki`
(`clean`, or what it is instead: `missing`, `not a clone` and `unreachable` are a FAIL; `dirty`, `ahead`,
`diverged` and `detached` show `kept`, since that is your work and the installer leaves it; `behind` shows `kept`
under `-Check`, with a note that the next full run fast-forwards it, and is a FAIL after a full run, whose
fast-forward then failed; `-Check` reads the remote with `git ls-remote` and never fetches), `Repo commit identity`
(the `user.name <user.email>` the claude-setup clone commits as; an unset one is a FAIL that names what to type,
`gh auth login`, then `pwsh -NoProfile -File install.ps1` in the clone, whose next full run sets it from gh), `Wiki commit identity`
(the same for the wiki clone; an unset one, or no clone, is a FAIL until the next full run
copies the claude-setup clone's), `Pre-merge gate` (`~/.claude/skills/pre-merge-review/gate.py` present),
`Retired skills` (no `~/.claude/skills/app-icon`, `setup-check` or any of the five `designer-*` folders: a folder left behind would
load as an active skill; a FAIL until the next full install deletes it), `Retired agents` (no
`~/.claude/agents/designer.md` or `design-critic.md`, which would load in every session; the same), and `Lead plugin copy`
and `Designer plugin copy` (`~/.claude/claude-setup-plugins\lead` and `\designer` hold exactly the plugin's files on the
clone's `main` branch, whatever branch is checked out, `__pycache__` aside; `missing`, or `differs:` with each file missing,
changed or extra, is a FAIL until the next full install; `git not found`, `no main branch in <clone>` or
`no plugins/<name> on main` is a FAIL the install cannot fix).
One row covers Matt Pocock's plugin: `Matt Pocock plugin` (`claude plugin list --json` shows
`mattpocock-skills@claude-plugins-official` at user scope with no error, and `enabledPlugins` in
`~/.claude/settings.json` holds `true` for it; `not installed at user scope` or `off at user scope`, with the CLI's
error when it has one, is a FAIL until the next full install). An install at project scope does not count.
No row covers the mod since #418: better-tui is your own install, which the installer neither installs nor updates.
Four rows cover the OneDrive sync, and read only too. Without OneDrive on the PC, each one shows `kept`.
`OneDrive folder` (`<OneDrive>\Claude` there and pinned; `missing` or `not pinned` is a FAIL).
`Shared memory` (`autoMemoryDirectory` is the shared memory folder in each setup clone's `.claude/settings.local.json`:
this clone's main checkout, and each clone `-Project` recorded that is still on the PC; one not set, or a file that is
not JSON, is a FAIL; with it set everywhere, a clone whose `.worktreeinclude` lacks `.claude/settings.local.json` is
named and the row shows `kept`, since its worktrees keep their own memory).
`Keybindings sync` (`~/.claude/keybindings.json` the same as OneDrive's; under `-Check` a difference shows `kept` and
names the newer side, since the next full run copies it, and after a full run it is a FAIL).
`Memory conflicts` (`none`, or the copies in `<OneDrive>\Claude` waiting for you to merge by hand, named from that
folder. These are OneDrive's own conflict copies in the memory folder, and of `keybindings.json` and
`memory-clashes.txt` in the folder itself: a file named `<stem>-<PC name><ext>` beside its `<stem><ext>`, where the PC
name is one known here, this PC's or one `memory-clashes.txt` records. Any other such name, `feedback-tests.md` beside
`feedback.md`, is a memory of its own and is not listed, so a copy the other PC's OneDrive made shows on that PC's
check until a clash has named it here. Also listed: the first sync's clash copies, from either
PC, that `memory-clashes.txt` records and that are still there. These show `kept`, and deleting a copy once merged
clears it).
The install records no flag since #418: every keep flag (`-KeepScheme`, `-KeepFont`, `-SkipFont`) is retired and does
nothing, so `~/.claude/claude-setup-state.json` holds no `flags`, and the next run takes an older run's record out.
`shell_matrix.py` passes none to the check.

## Changing something

`main` is protected: a change reaches it only through a reviewed pull request, as CLAUDE.md's Flow says.

1. Work in a worktree under `.claude/worktrees/`, on a branch of its own, and commit there.
2. Push the branch and open a pull request.
3. Run the `pre-merge-review` skill on it, then merge the head it recorded (reviewed, or its fixes), under the lead
   plugin's machine-wide lock so another lead's merge to `main` waits its turn:
   `python -I -S ~/.claude/claude-setup-plugins/lead/scripts/machine_lock.py gh pr merge <PR url> --squash --delete-branch --match-head-commit <full headRefOid>`.
   Leave the worktree directory first, or its removal fails.
4. Install from `main`, never from a worktree (a worktree's install puts the branch's skills and rules on the PC):
   `git pull` in `C:\dev\claude-setup`, then `pwsh -NoProfile -File install.ps1`.

On the other machine: `git pull` on `main`, then the same install. From Claude Code's `!` prompt (Git Bash, so use
forward slashes):

```bash
git -C C:/dev/claude-setup pull && pwsh -NoProfile -File C:/dev/claude-setup/install.ps1
```

## Daily habits

- `/clear` when the context meter nears 100% (the auto-compact point), or when `/context` shows usage near 367k on
  Opus 5.5 (267k on a model with the 300k auto-compact window).
- `/usage` weekly; `/context` when a session feels heavy; `/skill-doctor` monthly to spot skills that load but never run.
- Start sessions from the repo folder, not `C:\Windows\System32`. Windows Terminal opens in `C:\dev`, and the
  PowerShell 7 profile moves a shell started in System32 (Start menu, taskbar) to `C:\dev`.

## Reference

### What goes where

| In this repo | On the machine |
| --- | --- |
| `settings.json` | written fresh as `~/.claude/settings.json` on a PC's first run, merged into it after (model and effort, `env`, skill overrides, Opus 5.5's window in `modelSettings`, permissions; see the merge rules below) |
| `global/CLAUDE.md` | `~/.claude/CLAUDE.md`, the global rules, written on every run when missing or different (after the clean slate's one-time deletion of the old file); the file it replaces goes to the run's backup folder |
| none (`Doofess/agent-wiki`, a private repo of its own) | cloned to `C:\dev\agent-wiki`, whatever folder the claude-setup clone is in, through `gh`'s credentials, fast-forwarded on every run when clean; local changes and unpushed commits are left alone |
| none (the retired `statusbar.py`, deleted from the repo) | an install deletes `~/.claude/statusbar.py` and `~/.claude/statusbar-overflow` and takes our `statusLine` out of `settings.json` (another app's stays, and so does the file while that app's command runs it); a delete Windows refuses is a warning, and the next install deletes it; the mod draws the bar |
| `skills/<name>/` | `~/.claude/skills/<name>/`, each folder that holds a `SKILL.md` |
| `plugins/lead/`, `plugins/designer/` | `~/.claude/claude-setup-plugins\lead` and `\designer`, exact copies of the clone's `main` branch that the `lead` and `designer` commands load by `--plugin-dir`; `plugins/lead/skills/pre-merge-review/` also goes to `~/.claude/skills/pre-merge-review/` until it retires at user level |
| `workflows/*.js` | `~/.claude/workflows/`, each file written when missing or different (`setup-review.js` is `/setup-review`); a workflow you add there yourself is never changed or deleted |
| none (the designer launcher) | `~/.claude/designer-settings.json`, and `designer.cmd` and `designer` in `%LOCALAPPDATA%\designer-tools\bin` (on your user Path), each written when missing or different; the folder `<OneDrive>\Claude\designer` for the taste notes, made when missing |
| none (the lead launcher) | `lead.cmd` and `lead` beside the designer launcher, in `%LOCALAPPDATA%\designer-tools\bin`, each written when missing or different |
| `.claude/agents/claude-setup.md`, `.claude/claude-setup-settings.json`, `.claude/plugin/` | not copied; claude-setup's own lead agent, which `lead` starts in the clone from these files (the roster in `.claude/agents/` and its hooks in `.claude/hooks/` stay in the repo too) |
| `mods/better-tui/` | stays in the repo; `install.ps1` neither installs nor updates the mod since #418 (you install the plugin `better-tui@rotemgrinhut` from this repo's marketplace on GitHub, as any user does, and the clean slate keeps it), and takes the clone's folder, each worktree's and an older clone's out of `CLAUDE_CODE_PLUGIN_DIRS` in `~/.claude/settings.json`, where earlier installs put them and a folder of the same plugin name would win over the installed copy. It ships no theme and the install moves none (see [Session cards](#session-cards)); it deletes the retired `~/.claude/themes/clear.json` an older install copied, unless the theme is still `custom:clear` |
| `terminal/vscode-retired.json` | not copied; each of its Campbell terminal colours that an older install set in VS Code's user `settings.json` is taken back while it still holds that value. No font is set in Windows Terminal or VS Code since #418 (see [`terminal/README.md`](../terminal/README.md)) |
| `clean_slate.py` | not copied; the one-time reset runs it to edit `~/.claude.json` and the state file |
| `package.json`, `package-lock.json` | not copied; `npm ci` installs the pinned Biome into the clone's `node_modules/` (a worktree's main checkout's) when it is missing or another version |
| none (the designer's local tools) | Python 3.13 for this user, off PATH (`py -3.13`), with rembg under it; Playwright in `%LOCALAPPDATA%\designer-tools`, with its Chromium in `%LOCALAPPDATA%\ms-playwright`; resvg, ImageMagick 7, Inkscape and pastel (winget), svgo (`npm install -g`) and the vtracer CLI in `%LOCALAPPDATA%\designer-tools\bin` (on your user Path); each installed when missing, and ImageMagick 7 upgraded in place when winget has a newer one |

Not versioned on purpose: `~/.claude.json` (login state; the reset edits two toggles in it), `.credentials.json`,
`history.jsonl`. Synced plugins, synced skills and claude.ai connectors follow the account. The template keeps the synced
plugins and skills and the connectors out of Claude Code sessions (see
[User level vs project level](#user-level-vs-project-level)).

### Status bar details

- The context meter's end is the auto-compact window minus 33k: 13k that Claude Code keeps free plus 20k reserved for the reply.
- Each meter has 8 cells: the filled part in the bright level colour, the rest in a dark shade of the same colour (the
  palette's tracks); its icon and numbers take that colour too.
- Separators, the other icons, the branch name and its arrow, and reset times are in the palette's text colour, so
  nothing on the line is grey. The word `Branch` is the meters' yellow.
- Effort runs green, yellow, the bypass red, then xhigh and max as the `/effort` picker draws them, held still: xhigh in
  the violet of `accept edits` with its middle letter in a lighter violet, max a red bolt and letters in orange,
  yellow and green. Fable's name is a gold gradient, gold to amber from first letter to last, in five steps. No timer
  runs for any of them.
- The figures come from Claude Code: usage, cost and the plan windows from the session's usage, the model and its
  name from the session, the repo and branch from the working copy's origin remote, the compact window and the effort
  before the first request from the settings files and `CLAUDE_CODE_AUTO_COMPACT_WINDOW` and
  `CLAUDE_CODE_EFFORT_LEVEL`. The mod gathers them when the session starts, when usage moves, after each request and
  turn of the main loop, on `/effort` and `/model`, and once a minute while idle (the one timer, so the session time
  and reset times move), and keeps them in one small state value that the bar and the hint line both draw from.
- The pieces dropped on a narrow terminal go on the hint line from the bar's own layout at that width, worked out in
  memory, with the width of the mode label in front of the hint read from Claude Code's live permission mode. Beside
  the plain hints (`? for shortcuts`, `(shift+tab to cycle)`), and beside a hint of only the background pill and the PR
  badge while Claude is idle, it draws the line itself, the pill as its own Button that runs `/tasks`, its words in
  the palette's `pill`, the dark theme's `background` cyan that Claude Code draws its pill in at rest (no inverse, no
  fill); beside any other
  hint it hands the pieces to Claude Code's `tail`, since a rewritten hint turns the engine's pills into dead text. In a
  GitHub repo the mod links the badge's number to the PR.
- Reset times and the session time leave out a zero hour count past a day: `5d`, not `5d0h`.
- Every colour of the bar and the cards comes from the mod's palette
  (`mods/better-tui/hooks/colour.ts`), built once for each terminal background `hooks/background.ts` finds (at the
  session's start and when Terminal's settings change; a draw only reads it) by colour correction (`correct`) from the
  reference colours (`REFERENCE_COLOURS`, the dark theme's 68 keys as measured on 2.1.352), each role named after the
  dark theme key whose colour it keeps on `#0C0C0C` (Opus `claude`, Sonnet `ide`, Haiku `planMode`, Mythos `text`;
  effort `success`, `warning`, `error`, xhigh `autoAccept`; the repo and session time `permission`, but for the Symbol
  icon `⚷` and `Repo →`, `text`; dimmed words `dim`, the theme's `inactive`), the meters' green and
  yellow, GitLab's orange, the idle background-tasks pill's `pill` (the dark theme's `background`, `#00cccc`), and
  the bar's still effects, from the
  retired `statusbar.py`'s colours (xhigh's light `autoAcceptShimmer`, max's `rainbowRed` to `rainbowGreen`, Fable's
  gold in five stops `fableGold1` to `fableGold5`), roles of its own. On the agent rows xhigh keeps its middle letter
  bold, max is `warning` and `success` in turn, and Fable is a red of its own, `fable` (`#ff0b00` on `#0C0C0C`, sRGB's
  red at the most chroma that stays 0.07 in OKLab from `error`, on the orange side of its hue), the same running and
  finished. Each colour a definition's `color:` may set (read
  by `hooks/definitions.ts` once per agent type and kept for the newest thousand types) has a chip, `chipRed` to
  `chipCyan`, on which the agent's name is drawn in `chipText` (black): the conversation chip's colour, the dark
  theme's `<colour>_FOR_SUBAGENTS_ONLY` (Claude Code gives a mod no agent colour, so the mod quotes the measured
  table), lightened by lightness only where black would read on it below 4.5:1, which none does, the same on every
  background. On every background the palette's tests try (`#0C0C0C`,
  mid-grey, Solarized dark and light, `#f6f5f3`, white) each colour but a chip's reads at 4.5:1 or more (a coloured
  word on the light ones at 7:1, but Fable's red at 4.5:1 as its robot, `#e20800` on `#f6f5f3`, more saturated than
  `error` and at least 0.07 from it in OKLab on all but the mid-greys; the orange family, `ORANGE_FAMILY`, chosen by its keys, on a light background in
  Anthropic's orange's OKLCH hue and chroma, `#d97757`'s, its chroma giving way only where sRGB cannot hold it:
  `claude` at 4.5:1, `#b35536` on `#f6f5f3`, and the theme's `claudeShimmer` at 7:1, `#913616`), and no model's colour sits within 0.05 in OKLab of an effort level's or
  another model's (on mid-grey, where readable leaves little colour, within 0.02). The Nerd Font icons depend on the
  Nerd Font's glyph widths, and the Symbol icons on the fonts the terminal falls back to (in Windows Terminal, Segoe UI
  Symbol for the ones Cascadia Mono or Consolas lack), so a different scheme or font gives a different screen.

### User level vs project level

The user level (written into `~/.claude/` on every PC) holds only:

- the template (`settings.json` here, written into `~/.claude/settings.json`): no status line and no theme (the PC's
  own theme stays), and nothing that loads better-tui (your own install of the plugin
  `better-tui@rotemgrinhut` does), permissions (`bypassPermissions`), the model (`opus`) at `high` effort, the 13 skills
  no project uses turned off, and a few preferences (`autoCompactWindow` at 300k, with Opus 5.5's own 400k auto-compact window in
  `modelSettings`, `feedbackDrafts`, `autoUpdatesChannel`, `tui`, `editorMode` and others), plus `remoteControlAtStartup: true`: every session but a live-check demo (whose own settings file turns it off) starts with Remote Control on, in bypass-permissions mode, so it can be driven from claude.ai or the phone app (a deliberate choice: the installer writes it back on every run), and `syncClaudeAiSkills: false` and `syncClaudeAiPlugins: false`: no Claude Code session on the PC (the CLI, the desktop app's Code tab, Remote Control) loads claude.ai's synced skills or synced plugins; only claude.ai chat (web and desktop) keeps them. By Claude Code 2.1.340, the setting's description, only `false` is honoured and a project's `.claude/settings.json` is not read for them; in user settings the synced skills and plugins are hidden and moved to `~/.claude/skills/.trash` and `~/.claude/plugins/.trash` at the next launch (turning sync back on downloads them again, it does not restore them), and in `.claude/settings.local.json` or `--settings` they are hidden for that workspace or run only. It also sets `disableClaudeAiConnectors: true`, so no CLI session or subagent loads a claude.ai connector set up for the desktop app's chats; by the owner's choice of 2026-12-13, which overruled the 2026-12-09 one that kept it out, this also turns off Claude in Chrome's tab reading and `/schedule`'s connector setup in CLI sessions. It also turns Claude artifacts off in every CLI session and subagent (the owner's choice of 2026-12-13): `Artifact` and its three sibling tools `ArtifactComments`, `ArtifactData` and `ArtifactCheck` in `permissions.deny`, which removes the built-in claude-artifacts server, its tools and its instructions, and `skillOverrides` turning off every `artifact-*` skill an interactive session lists (so far `artifact-design`, `artifact-diagramming` and `artifact-capabilities`), which the deny rule leaves listed. The session scratchpad line stays. It deliberately does not use `enableArtifact: false`, the simpler switch, because that also drops the session scratchpad line from the system prompt, which the lead's briefs and the scouts' rules lean on. The installer writes the switches back on every run too. The template turns no plugin on: Matt Pocock's is turned on at user scope by `claude plugin enable` (see the installer's run), since a template `enabledPlugins` would replace the PC's whole object, the third-party designer plugins' off switches with it;
- the global rules (`global/CLAUDE.md` here, written as `~/.claude/CLAUDE.md`; see [The team lead](#the-team-lead));
- skills: `advisor-switch` and `chief-of-staff`, and `pre-merge-review`, a copy of the lead plugin's that stays until the
  projects that still rely on it have moved to lead agents;
- the lead plugin (`plugins/lead/` here, copied to `~/.claude/claude-setup-plugins\lead`): `pre-merge-review` with the
  merge gate as its own hook, loaded by every lead agent through `lead` and by nothing else, and the machine-wide lock
  command `scripts/machine_lock.py`: `python -I -S <the copy>\scripts\machine_lock.py <command> [<argument>...]` runs
  the command under one lock for the PC and exits with its exit code, so a second caller waits its turn (it says so on
  stderr, naming the holder, then again each minute, and gives up, running nothing, once the process that started it is
  gone); the lock is an OS lock its process holds, freed when that process ends, a crash included, and on Windows a
  crash there ends the command too, so it never runs on unlocked;
- the `lead` and `designer` commands (`%LOCALAPPDATA%\designer-tools\bin`), each loading the plugin copies above by
  `--plugin-dir`, so no session runs whatever branch the clone has checked out;
- the designer plugin (`plugins/designer/` here, copied to `~/.claude/claude-setup-plugins\designer`): the designer and its design critic, the skills `designer:loop`,
  `designer:brief`, `designer:taste`, `designer:app-icons` and `designer:photoshop`, and the Recraft server, loaded only
  by the `designer` command (see [The designer](#the-designer));
- saved workflows: `setup-review` (`workflows/setup-review.js` here, written into `~/.claude/workflows/`). Run it as
  `/setup-review round 3`, `/setup-review round=3 spec=75` or `/setup-review project D:\work\proj`: `round N` (also
  `for round N`, `round N of M`), `spec N`, `#N` or `spec <issue URL>` (a github.com one), and `project <absolute
  path>`, a key taking `=`, `:` or a space and spaces separating the keys. Without a project it reviews the session's
  working directory. Quote a project path that has keys after it (`/setup-review "D:\reviews\setup" round 2`): the run
  cannot tell where an unquoted one ends. A target that is not a git repo, a spec that is no issue number from 1 or
  github.com issue URL, a round that is no whole number from 1, or text it cannot read, stops the run before any
  reviewer starts.

Outside `~/.claude`, every PC also has the wiki clone in `C:\dev\agent-wiki`.

It sets no plugin, hook or MCP rule: all of those are Claude Code's defaults (the installer turns Matt Pocock's plugin
on with the CLI, above). It has no agents; the designer and its design critic are in the designer plugin, whose
`.mcp.json` holds the one MCP server, Recraft, so none of them loads in a session that does not load the plugin. Its
model settings are the ones above: `model` at `high` effort, and Opus 5.5's window in `modelSettings`. The installer's
own plugin steps add to the machine's file what the template leaves out: Claude Code writes `extraKnownMarketplaces`
entries for `claude-plugins-official` (on a PC whose marketplaces lacked it) and `logo-design-skill` when the installer
adds them, and `enabledPlugins` holds the two third-party designer plugins, each `false`, and Matt Pocock's, `true`. The merge keeps
both keys, since the template sets neither.

A project adds its own through its [lead agent](#lead-agents): its settings file for the worktree base, skill trims and
any marketplace plugin the lead turns on (each installed once per clone on each PC with `install.ps1 -Project
<clone>`), its project plugin for its own skills, and its agents in `.claude/agents/`. An MCP server goes into the
frontmatter of the one agent that needs it, and into `.mcp.json` only when the lead itself needs it. A plain session in
that project gets none of it.

### Settings merge rules

On a PC's first run the template is written as `~/.claude/settings.json` (see the clean slate above). After that
`settings.json` is merged into the machine's: `env` and `skillOverrides` entry by entry (the repo wins a conflict, the
machine's other entries stay, so a skill a machine turned off itself stays off), `modelSettings` model by model and key
by key (the template's `claude-opus-5-5.autoCompactWindow` wins; the per-model `effortLevel`, `maxEffortLevel` and
windows that `/effort` and `/autocompact` save, and every other model's entry, stay), `permissions` with arrays
unioned, and every other key replaced by the repo's value. A key removed from the repo stays on the machine, so
retiring one needs an explicit step in `install.ps1`.

The template holds no `statusLine` and no `theme` since #324, so the merge leaves both as the machine has them. The
step after it takes `statusLine` out when its command is ours (`python` running `~/.claude/statusbar.py`, written so
or as the expanded home path in either slash form, with or without `--labels`) or the retired `statusline.py` setup's.
Another app's (one an app's onboarding wrote, say), a command that wraps `statusbar.py` and a `statusbar.py` in any
other folder included, is kept as it is, byte for byte, and the install prints `kept another app's status line:
<command>`. `-Check`'s `Status line command` row then reads `kept` with that command, and nothing runs or judges it.
No step maps or moves a theme since #418: every pick stays as it is, one an earlier install set included (see
[Session cards](#session-cards)).
The one-time clean slate still writes `settings.json` fresh, so a new clean-slate id would wipe an app's status line.

The merge matches keys ignoring case, so it refuses a `settings.json` with two keys at any depth that differ only in
case (`env` and `Env`): the install stops at its merge step, names the keys, and leaves the file as it is. Keep one
spelling of each (Claude Code reads only the one in its own case) and run it again. `-Check` still reads such a file, and its
`Claude Code settings` row fails it, naming the keys. For the same reason it refuses a lone mis-cased object under a
key it merges into (`Env` with no `env`; `permissions`, `modelSettings` and `skillOverrides` likewise), which Claude
Code does not read and the merge would treat as its own: the install names every such key and asks you to rename
each (`Env` to `env`) or delete it; `-Check`'s row fails it, naming them. Such a key holding no object is replaced, as
any value that is no object is. A `settings.json` that is blank (only spaces, tabs and line breaks) reads as `{}`;
one that cannot be read as JSON (the parser's message says why), or is not a JSON object, is refused, named.

Within one settings file Claude Code (2.1.332) takes a model's `modelSettings` window over the top-level
`autoCompactWindow`, and clamps either to the model's context. A top-level `autoCompactWindow` applies to Sonnet 5.5
and Haiku 5.5 as well (probed with `/context`, 2026-11-30), so Opus 5.5's 400k is its own `modelSettings` entry, and
the other models keep the top-level 300k.

`skillOverrides` is the exception: its overrides retire themselves. Each run records the overrides it wrote (the
template's) as `skillOverrides` in `~/.claude/claude-setup-state.json`, rewriting the record only when it changes. On
the next run, a recorded override the template no longer holds is removed from the machine's `settings.json`, but only
while the machine still has the value the installer wrote: a value you changed is yours and stays, and so does an
override the record never held (your own, or one written before the record existed). A second run removes nothing.

`env.CLAUDE_CODE_PLUGIN_DIRS` (`;`-separated) left the template when the mod became a plugin installed from its
marketplace: after the merge, each run takes out every entry that is a folder in a `mods` folder of this clone, or of a
worktree under it (one removed since included), and every folder in a `mods` folder anywhere that has the mod's old
folder name (an older clone's), compared ignoring slash style, trailing slash and case: nothing loads the mod from a
folder any more. The machine's other folders stay, and the variable goes when none is left.

### Tool policy

- The rule: the user level holds only what every project needs. Plugins, MCP servers, language servers, hooks and
  agents are added in the project (or session) that uses them, so a session loads only what it needs. The exceptions
  are Matt Pocock's plugin, on everywhere; the two third-party designer plugins, installed at user scope and off
  there, which only the `designer` command's settings file turns on; and each plugin a project's lead settings file
  turns on, which `-Project` installs at user scope and turns off there (recorded under `leadPlugins` in
  `~/.claude/claude-setup-state.json`), so only that lead's sessions load it; one you had on at user scope already
  stays yours, on.
- Skills are trimmed the other way round. The template turns off the 10 that no project uses (`docx`, `pdf`, `pptx`,
  `xlsx`, `docs`, `dataviz`, `computer-use`, `anthropic-skills:deep-research`, `claude-approvals`,
  `fewer-permission-prompts`) and the `artifact-*` skills, and a project turns off more in its lead settings file's `skillOverrides`. Claude Code
  applies both, key by key, so a project never repeats a template key. The installer's merge keeps a machine's own
  overrides. No override reaches a plugin's skill.
- To get a built-in tool back that Claude Code ships on, or to turn one off, use that project's lead settings file (or
  its `.claude/settings.json` for what every session in it needs) or `/config`.
- claude-setup itself is such a project: see [In claude-setup itself](#in-claude-setup-itself). Nothing in its
  `.claude/` is installed anywhere else.
- The connectors switch is the template's, so it holds for every CLI session and its subagents: `disableClaudeAiConnectors`
  keeps the claude.ai connectors set up for the desktop app's chats out of them. It also turns off Claude in Chrome's tab
  reading and `/schedule`'s connector setup there (the owner's choice of 2026-12-13).
- Claude artifacts are off the same way, by the template's four deny rules (`Artifact` and its three siblings) and its `artifact-*` skill trims, so a project never repeats them; see the template's bullet above for
  what goes with them and why `enableArtifact: false` is not used.
- Changing a machine back to a fuller setup is a change to the template and `install.ps1`, not a leftover on the PC:
  the merge keeps machine keys the template does not name.

## History

The first visual setup (a custom theme, the readable-session mod, a Windows Terminal "Readable" scheme and an older
status line) was retired on 2026-10-23 and rebuilt as the status bar and session-cards mod above. Tag `visual-v1` holds
the old version, and the installer removes it from machines that still have it.

The clean slate on 2026-11-28 removed every plugin, marketplace, custom agent, hook, MCP rule and language server this
setup installed, and the global `CLAUDE.md`. The photo-edit plugin (the `underwater-photoshop` skill) and its
marketplace are gone from the repo; the git history before that commit holds them. Everything the reset deletes is in
the backup the run made.

The agent-workflow overhaul (spec #75, 2026-11-29) built the global layer on the clean slate: the global rules that
make every main agent a team lead, the `chief-of-staff` skill and the wiki. claude-setup got Matt Pocock's skills at
project scope, his per-repo setup, the glossary and its roster.

Lead agents (spec #285, ADR 0001, 2026-12-13) moved each project's toolset out of `.claude/settings.json`, which every
session in the project loaded, into a lead agent started by the `lead` command: a plain `claude` now loads user level and
nothing else. claude-setup ships the lead plugin (`pre-merge-review` and the gate) and the designer plugin (the designer,
its critic, its five skills and Recraft, which needs one new `/mcp` sign-in per PC), both loaded from the installer's
copies. Matt Pocock's plugin moved to user scope and `disableClaudeAiConnectors` into the template, which turns off
Claude in Chrome's tab reading and `/schedule`'s connector setup in CLI sessions as well. The template also turns Claude
artifacts off in CLI sessions (ticket #302). claude-setup moved onto its own
lead agent and project plugin `setup`, and `setup-check` is run through `lead` in the clone.

The status bar moved into the session-cards mod (spec #317, ADR 0002, 2026-12-14), so it follows the terminal's
background and works on a light one. The mod now draws the bar and the hint line's pieces from one layout, finds the
terminal background itself and works out every colour from it, and ships the `clear` and `clear-light` themes; the
installer sets no status line command, takes out the one earlier installs set, maps a plain theme to the plugin's,
sets no Windows Terminal colour scheme and sets `SESSION_CARDS_NO_NERD_FONT` on a PC with no Nerd Font. `statusbar.py`,
its tests and the `statusbar-dev` agent are deleted, and the roster stands at 10. The docs' pictures are retaken from
real demo windows on a dark and a light background. A light-terminal hand check by the owner follows the install.

The mod became better-tui, a plugin of its own, on 2026-12-16 (spec #334, ADR 0003). Anyone installs it with
`claude plugin install better-tui --marketplace Doofess/claude-setup`, from this repo's marketplace `rotemgrinhut`, and
updates arrive as numbered releases (first 1.0.0). It recognises a Nerd Font from the terminal's own font setting, so
the installer's no-Nerd-Font switch is retired, and it ships no themes, so the installer picks no theme and moves the
retired ones to Claude Code's `dark` and `light`. The owner's PCs install it from the marketplace like any user. The
Windows install launchers are gone: the install is a clone or a pull, then Claude Code runs `install.ps1`, or
`pwsh -NoProfile -File install.ps1`. The mod's folder got its own README for people who install it.

better-tui got one look on any terminal background on 2026-12-16 (spec #353, ADR 0004, better-tui 1.1.0). Every colour
starts from the reference colours, the ones Claude Code's dark theme draws, and colour correction moves each to the
terminal's background. The mod writes two generated themes, `better-tui-dark` and `better-tui-light`, for you to pick once
in `/theme`; a host app picks the other with a `--settings` line. The task list's agent rows are drawn as the transcript's
agent rows. The mod never changes your settings, and its README says to pick another theme before uninstalling.

better-tui needs no setup (spec #409, ADR 0006, 2026-12-19, better-tui 1.2.0), so it can sit in Anthropic's plugin
directory: it never changes a setting silently and looks right under the font and theme you already have. Where no Nerd
Font is recognised, the status bar draws Symbol icons, which any font shows, and the branch is the word label
`Branch → <name>`; word labels use the arrow `→`. Colour correction moved from the generated themes to redraws: the
mod redraws the Edit and Write diff, the welcome logo in Claude orange, the other tool results, the notices and the folded
tool line in its own corrected colours, and the spinner stays Claude Code's. Where the theme's kind does not match the
terminal's background, one line suggests built-in `auto`, which the README and this manual now recommend; the generated
themes stay as an optional extra. `install.ps1` no longer installs or updates better-tui, installs the Nerd Font or sets
a terminal font, and `-Check` drops those rows, while `-KeepFont` and `-SkipFont` are still accepted and do nothing.
The installer undoes nothing an earlier install set but keeps its cleanups of what older installs left, and
`setup-check`'s repair stops passing font flags. The glossary names Symbol icons, Nerd Font icons and word labels.

The docs' six pictures of the bar and the cards were retaken on better-tui 1.2.0 on 2026-12-20 (#456): the branch reads
`Branch → main`, the 40-column bar keeps the branch and the whole context meter, and the agent row reads `Ran Subagent →`.
