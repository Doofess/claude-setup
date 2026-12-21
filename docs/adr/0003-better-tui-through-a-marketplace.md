# better-tui ships through a marketplace named after the owner, as one plugin

Status: accepted (2026-12-16); moved to Doofess/better-tui (2026-12-21)

This decision is about better-tui, which lives in its own repository since 2026-12-21 (ADR 0007). Its text, updated for
the new repository's release rule, is in that repository's copy:
[`docs/adr/` in Doofess/better-tui](https://github.com/Doofess/better-tui/tree/main/docs/adr).

In one line: better-tui is one plugin, shipped through the plugin marketplace `rotemgrinhut`, and users get a change
only through a release, a raised plugin `version`. The marketplace is now that repository's root, not this one's.
