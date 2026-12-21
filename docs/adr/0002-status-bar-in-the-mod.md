# The status bar is drawn by the session-cards mod

Status: accepted (2026-12-13); moved to Doofess/better-tui (2026-12-21)

This decision is about better-tui, which lives in its own repository since 2026-12-21 (ADR 0007). Its text is in that
repository's copy: [`docs/adr/` in Doofess/better-tui](https://github.com/Doofess/better-tui/tree/main/docs/adr).

In one line: the status bar moved from `statusbar.py`, a script Claude Code ran as its `statusLine` command, into the
mod, which draws it through Claude Code's status-line surface, so it can follow the terminal's background and work on a
light one.
