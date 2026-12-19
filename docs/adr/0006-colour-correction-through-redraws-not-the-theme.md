# Colour correction through redraws, not the theme

Status: accepted (2026-12-19)

better-tui corrects colours by redrawing, in its own corrected palette, the parts of the screen Claude Code lets a mod
draw: the diff, the spinner and welcome, tool results and notices. It does so under whatever theme the user has set.
Before, it corrected them by writing two generated themes, `better-tui-dark` and `better-tui-light`, that the user had
to pick in `/theme`.

The reason (the owner, 2026-12-19): better-tui is built to be fit for Anthropic's official plugin directory. It never
changes a setting silently and may only encourage a change, and it must look right out of the box with nothing
changed. A plugin cannot set the theme: its `settings.json` drops `theme`, and `$.config.set` refuses custom themes
(engine notes of 2026-12-18 and 2026-12-19 in the wiki). A design that needs the user to pick a theme fails the first
test.

## Considered Options

- **Keep the generated themes as the lever** (ADR 0004). The user must pick one, and the mod cannot do it for them.
  Rejected: better-tui must look right with nothing changed.
- **The mod sets the theme for the user.** It would rewrite the user's settings unasked, and the engine refuses it for a
  custom theme anyway. Rejected.
- **Redraw what a mod may draw, in the mod's own palette.** Chosen.

## Consequences

- What a mod cannot draw stays theme-coloured: the input box, dialogs, thinking, system and error rows, toasts and
  syntax colours. Built-in `auto` reads well there whenever its kind matches the terminal.
- This supersedes ADR 0004's core, colour correction through a generated theme. The generated themes stay as an
  optional extra; whether to retire them is decided later.
- ADR 0004's other findings still hold: Claude Code's colours are quoted from one version and must be read again after
  each engine update.
