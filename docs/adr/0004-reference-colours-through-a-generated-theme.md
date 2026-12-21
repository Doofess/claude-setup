# better-tui draws Claude Code in corrected reference colours, through a generated theme

Status: accepted (2026-12-16); superseded in part by ADR 0006 (2026-12-19); moved to Doofess/better-tui (2026-12-21)

This decision is about better-tui, which lives in its own repository since 2026-12-21 (ADR 0007). Its text is in that
repository's copy: [`docs/adr/` in Doofess/better-tui](https://github.com/Doofess/better-tui/tree/main/docs/adr).

In one line: every colour better-tui draws starts from the reference colours Claude Code's dark theme draws and is
moved to the terminal's background, so the mod reads on any background; ADR 0006 replaced its core.
