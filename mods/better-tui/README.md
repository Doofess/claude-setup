# better-tui

A status bar and cards for Claude Code's terminal window, to make a long session easier to scan.

![The status bar on a dark background at 160 columns: the repo, the branch after the word label `Branch →`, the model and effort, the context meter, the 7-day plan meter with its reset time, the session cost and the session time](../../docs/images/statusbar.png)

Built and tested on Windows (Windows Terminal and VS Code's terminal). It should draw elsewhere, but nobody has tried macOS or Linux yet; see [other terminals](#other-terminals).

## Install

You need Claude Code and git (Claude Code on Windows already needs git). In a plain shell:

```
claude plugin install better-tui --marketplace Doofess/claude-setup
```

That adds the marketplace `rotemgrinhut` from this repo and installs `better-tui@rotemgrinhut` at user scope. No clone, no installer, no Node. Start a new Claude Code session to see it.

## Update

You get a change only when a numbered release ships: the version in the plugin's manifest goes up with every change. Claude Code does not update a third-party marketplace by itself until you turn that on.

Turn on auto-update for the marketplace: in Claude Code, `/plugin`, the Marketplaces tab, `rotemgrinhut`, then the auto-update toggle. Or in `~/.claude/settings.json`:

```json
{
  "extraKnownMarketplaces": {
    "rotemgrinhut": {
      "source": { "source": "github", "repo": "Doofess/claude-setup" },
      "autoUpdate": true
    }
  }
}
```

Claude Code then refreshes the marketplace and updates the plugin shortly after a session starts, and says `Run /reload-plugins` when it has.

To update by hand:

```
claude plugin marketplace update rotemgrinhut
claude plugin update better-tui@rotemgrinhut
```

Restart Claude Code afterwards.

## What it draws

### The status bar

The line along the bottom, read left to right: the repo and branch, the model and effort level, how full the context is (the meter reaches 100% at the auto-compact point, so a full meter means it is time to `/clear`), how much of the 5-hour and 7-day plan is left with the time until each resets, what the session has cost and how long it has run. Meters turn yellow from 50%, orange from 70% and red from 90%.

It works out its colours from the terminal's background, so it reads on a light window too (a One Half Light window, `#FAFAFA`):

![The bar in a One Half Light window, in colours worked out for the light background: the model name in orange, `Branch → main` with no PR badge and the permission mode (bypass permissions on) on the hint line](../../docs/images/statusbar-light.png)

On a narrow window the least important pieces drop first (session time, cost, reset times, plan meters), then the repo, then the effort, the model and the branch, and the context always stays, so no figure is cut at the edge. Dropped pieces move onto Claude Code's hint line, beside the permissions text, so nothing is lost while it fits:

![At 104 columns the bar keeps the repo, branch, model, effort, context meter, cost and session time; the 7-day meter moves onto the hint line with its reset time, right of the permissions text](../../docs/images/hint-overflow.png)

#### Your own status line

If you have a status line command that prints something, the bar steps aside: your line shows as it is, and no piece of the bar goes on the hint line.

### Session cards

- The welcome logo's mascot is Claude orange worked out for your background, on any theme, an agent's session (`--agent`) included. With Remote Control on, Claude Code draws its `/rc` on a line of its own under the logo, in its own colours, which no mod can reach. The spinner stays Claude Code's.
- Your prompts become a coloured card headed with the time you sent them.
- Slash-command output gets a violet card of its own.
- Each turn ends in a line with how long it took and when it finished.
- Tool calls shrink to one short row each: an icon and a few words.
- Edit and Write diffs are drawn by better-tui in its own colours, worked out for your background, whatever Claude Code theme you use: the changed words on a fill a step stronger than their line's, the text readable on every fill (4.5:1 or more), line numbers in a readable grey, no syntax colour. Every line of a long diff is drawn, as Claude Code draws it. A result better-tui does not recognise, a new file's listing among them, stays Claude Code's, and so does every diff under `NO_COLOR`.
- Tool results are drawn by better-tui in its own colours, their words and layout as Claude Code's, never faint: in the full view (ctrl+o, in the fullscreen layout) the rows of Bash, PowerShell, Grep and Glob calls (`● Bash(python --version)`) and the results under them and under a Read (a shell command's whole output, `Read 3 lines`, `Found 2 lines`, `Found 3 files`), a fetch's `Received 577 bytes (200 OK)` line, the folded folded lines of a finished run of reads (`Read 2 files`), of shell commands (`Ran 1 shell command`), of one search (`Searched for 1 pattern`) and of one search then one read, and the notices under the logo. The words Claude Code draws in the terminal's own colour stay in it. Anything else (a failed or refused call's folded line, the rows of an expanded group under `--verbose`, a row whose folded line better-tui has not seen (after a reload of the mod, say), a Read's or a fetch's row, standard error, an error's text, the main screen's views) stays Claude Code's, as do Claude's own replies and code blocks, and everything under `NO_COLOR`.
- Agents get a row: `Running Subagent →`, then `Ran Subagent →`, with the agent's name after the arrow in black on a chip of the colour its definition sets, as Claude Code's own chips in the conversation draw it (no chip, in the text colour, for an agent with no colour), its model and effort, what it is doing now, how long it has run and how many tokens it has used. The task list under the hint line shows each background agent in the same row, headed `Subagent →` in the text colour whether it runs or has finished, the time and tokens at its right edge; its bullets and the `● main` line stay Claude Code's.

![A prompt card, a folded `Read 1 file` line, a finished `Ran Subagent →` agent row with the researcher's name in black on a blue chip and Claude Code's `Backgrounded agent` line under it, Claude's replies and the status bar below the prompt](../../docs/images/session-cards.png)

On a light background (One Half Light, `#FAFAFA`):

![A session like it on a light background: the prompt card, the `Ran Subagent →` agent row with the researcher's name in black on its blue chip, the replies and the status bar, each colour worked out for it](../../docs/images/session-cards-light.png)

### Themes

better-tui works with whatever Claude Code theme you use and ships no theme file. Its own colours are Claude Code's dark theme's (the reference colours), moved by colour correction to your terminal's background, each keeping its hue and at least 4.5:1 contrast. On `#0C0C0C` nothing moves.

- **Use `auto`.** Pick Auto in `/theme`: Claude Code then follows each window's background, dark or light, so what better-tui does not draw (dialogs, the input box, markdown, syntax colours) reads on it too. better-tui never picks a theme for you and never changes your settings.
- **The hint.** When a session starts and your theme is of the other kind from your terminal's background (a dark theme on a light terminal, or a light one on a dark), the status bar shows one line above itself, once in the session, for 15 seconds, in its own readable text colour: `better-tui: This terminal is light but your theme is dark: pick Auto in /theme`. It changes nothing. `auto` never gets it. A custom theme counts by its `base` (Claude Code draws any base but a light one as dark, `auto` included), a plugin's too, read from the plugin's `themes` folder. There is no hint where better-tui could not read the background (see [other terminals](#other-terminals)), for a theme of a plugin with code of its own that Claude Code loaded before better-tui (whose folder it is not told; a plugin that only ships themes is always told) or a custom theme whose file it cannot read, under `NO_COLOR`, in a session no one sees (`claude -p`), where your own status line command prints, or where Claude Code leaves the status line a single row. It is checked only at the start, as Claude Code fixes the theme it draws then: after you change the theme, restart Claude Code.

#### The generated themes, an optional extra

For the rest of Claude Code (dialogs and the diffs in them, the hint line, the input box) in better-tui's own corrected colours, better-tui writes two generated themes, `better-tui-dark` and `better-tui-light`, in the config folder's `themes` (`CLAUDE_CONFIG_DIR`, else `~/.claude`). Each holds the reference colours after colour correction for the latest background of its kind a session read, but for the conversation's agent chips, which keep the fills the agent rows draw on every background, and for the light theme's changed-word fills in diffs, lightened until the diff's text reads on them at 4.5:1, and the line fills around them, lightened where they need to be to stay lighter than them and a visible step apart, on a grey light background too. A session keeps only its own kind's file current: it writes at session start and when its background changes, and only when the file's text would change. A session that could not read its background (a headless `claude -p`, a terminal better-tui cannot read) writes its kind's theme only where there is none yet, and never overwrites one. A running session that uses a theme redraws the moment its file changes, and a dark and a light session at once each keep their own.

- **To use one**, open `/theme` and pick "better-tui dark" if your terminal is dark, "better-tui light" if it is light. better-tui writes them when a session starts, so they are in the list from the next session on. Unlike `auto`, a generated theme does not follow the window: a session on the other kind of background gets the theme hint.
- **A host app on the other kind of background.** An app that runs Claude Code on a light background, while your own theme is dark (or the other way round), picks the other theme for its sessions only, by adding this to the command that starts Claude Code:

  ```
  --settings '{"theme":"custom:better-tui-light"}'
  ```

  Use `custom:better-tui-dark` for a dark one. That session draws that theme; yours stay as you picked them.
- **Without a generated theme picked**, the status bar and the session cards stay corrected for your background all the same.
- **What the themes do not reach.** Syntax highlighting and markdown follow Claude Code's own colours for the kind of background (dark or light), which no theme can change. In the task list under the hint line, the `● main` line, the bullets and their connectors stay Claude Code's. Under Claude Code's plain themes the prompt card has no grey bar behind it, and the echo of a slash command keeps Claude Code's own grey.
- **`NO_COLOR`** draws no colour and writes no theme file.
- **Before you uninstall**, if you use a generated theme, pick another (Auto) in `/theme`. Nothing updates a generated theme once better-tui is gone, and if its file goes missing Claude Code draws the dark theme, with no error.

## Icons or words

The Nerd Font icons come from a [Nerd Font](https://www.nerdfonts.com). With another font they show as boxes, so better-tui draws them only where it recognises a Nerd Font in the terminal's own font setting. Otherwise the status bar draws the Symbol icons, plain Unicode symbols any font shows, one cell each, in the same colours: `⚷` for the repo (in the text colour), `✻` for the model, `↯` for the effort, `≡` for the context, `◷` and `▦` for the 5-hour and 7-day meters and `◴` for the session time. On Linux, whose standard font has no `⚷`, the repo reads `Repo →`, and one arrow joins the branch to it: `Repo → owner/name → main`. Elsewhere, and where there is no repo or a detached commit, the branch reads `Branch → <name>`. The cards and the agent rows then draw no icons, and a `·` in the text colour stands for the effort bolt, so they read in any monospace font.

- **Windows Terminal:** the font of the profile the session runs in (its font face, else the one in `profiles.defaults`, as Terminal itself decides).
- **VS Code's terminal:** `terminal.integrated.fontFamily` in VS Code's user settings, else `editor.fontFamily`.
- A name with `Nerd Font` in it, or ending in `NF`, `NFM` or `NFP`, is a Nerd Font. A list of fonts (`JetBrainsMono NF, Segoe UI Emoji`, or `Consolas, 'Symbols Nerd Font Mono'`) counts when any font in it is one, as the terminal draws an icon the first font lacks from the next that has it. Any other font, or one it cannot read, gets the Symbol icons.

The font is read once, when a session starts: after you change it, restart Claude Code.

`BETTER_TUI_NERD_FONT` overrides the guess: `1` always draws the Nerd Font icons, `0` always the Symbol icons, any other value leaves it to the font.

An editor built on VS Code that sets `TERM_PROGRAM=vscode` (Cursor and Windsurf, say) is read as VS Code, from VS Code's own settings file, which that editor may not use. There, set `BETTER_TUI_NERD_FONT=1` or `=0`.

## Other terminals

The colours come from the terminal's background, found when the session starts:

1. `TERMINAL_BACKGROUND`, set to `#rrggbb` or `rrggbb`. Any terminal or app can set it, and it wins over the rest.
2. Windows Terminal's own settings, unless `TERM_PROGRAM` names another terminal.
3. A fallback from Claude Code's theme: a light one (`#f6f5f3`) for `light`, `light-daltonized` and `light-ansi`, and for a custom theme whose file has a light base (better-tui light among them), a dark one (`#0C0C0C`) for any other.

On macOS or Linux, or in any terminal the mod cannot read, set `TERMINAL_BACKGROUND` to your background colour so the colours fit it, and `BETTER_TUI_NERD_FONT` as above. With `NO_COLOR` set the mod draws no colour and writes no theme.

## More

The repo's [manual](../../docs/manual.md#what-you-see) describes each piece in full.
