# better-tui draws Claude Code in corrected reference colours, through a generated theme

Status: accepted (2026-12-16); superseded in part by ADR 0006 (2026-12-19), which replaces its core, colour correction
through a generated theme

Claude Code's look changes with the theme a user picks, and a theme made for a dark background draws grey text that
cannot be read on a light one (2.28:1 for the dark theme's dim text on #FAFAFA, measured 2026-12-16 on 2.1.348). People
run Claude Code inside host apps with their own terminal themes, light and dark, so no single built-in theme fits.
better-tui makes every colour start from the reference colours, the dark theme's, and colour-corrects each one for the
terminal background, keeping its hue and its contrast. It writes those colours as two Claude Code themes,
`better-tui-dark` and `better-tui-light`, each kept current by the sessions on its kind of background. The user picks
one once in `/theme`; a host app that starts Claude Code on the other kind of background picks the other for its
sessions through `--settings`. The mod's own rows draw from the same corrected colours in every session.

## Considered Options

- **The mod redraws Claude Code's text itself.** A mod can change the colours of only the components it may replace (2.1.348):
  dialogs, menus, thinking, system and error rows, the input box and syntax colours stay with the theme. Rejected as
  the lever; the mod still redraws what it draws today, and the task list's agent rows.
- **A theme alone, with no redrawing.** The mod's own rows would lose the colours they compute today. Rejected.
- **The mod sets the theme for the user.** It would rewrite the user's settings unasked. Rejected: better-tui writes
  and updates the theme file, and only the user picks it.

## Consequences

- This reverses ADR 0003's "ships no themes": better-tui ships none as files, and generates one.
- The themes' names, `better-tui-dark` and `better-tui-light`, are stored in users' settings as `custom:<name>`, so
  they are hard to change.
- Claude Code gives a session its own theme only through a settings source (project, local or `--settings`), never
  through a mod, and a theme file's change redraws every session using it in the new colours (2.1.348). One theme for every session
  would let the last session's background decide the others' colours; a theme per kind of background keeps a light
  and a dark session apart, while sessions on two light backgrounds share the latest one's.
- Syntax and markdown colours are not theme colours; they follow the theme's base, which follows the background
  (light or dark), so they are Claude Code's own for that kind of background.
- The reference colours are quoted from one Claude Code version and must be read again after each engine update, as
  no API gives a theme's colours.
- Uninstalling better-tui leaves the setting; the user picks another theme first, and a missing theme file draws dark.
