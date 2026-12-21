# Colour correction through redraws, not the theme

Status: accepted (2026-12-19); moved to Doofess/better-tui (2026-12-21)

This decision is about better-tui, which lives in its own repository since 2026-12-21 (ADR 0007). Its text is in that
repository's copy: [`docs/adr/` in Doofess/better-tui](https://github.com/Doofess/better-tui/tree/main/docs/adr).

In one line: better-tui corrects colours by redrawing, in its own corrected palette, the parts of the screen Claude Code
lets a mod draw; the generated themes stay an optional extra.
