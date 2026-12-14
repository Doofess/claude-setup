# The status bar is drawn by the session-cards mod

Status: accepted (2026-12-13)

The status bar moves from `statusbar.py`, a separate script Claude Code runs as its `statusLine` command, into the session-cards mod, which draws it through Claude Code's status-line surface. It shares one in-memory layout with the cards and the hint line. The user asked for light-mode support that adds no shell slowdown or memory growth. Two things decided it. The script cost about 44 ms per run, plus 33 ms for the Git Bash launch on Windows, and needed an overflow file to hand dropped pieces to the mod. And only the mod can follow the terminal's background, by working out every colour from it.

## Considered Options

- **Keep the script and add light colours to it.** It would still be a process launch per refresh and a file handoff to the mod. A `statusLine` command also gets no theme or background, so its colours could only guess. Rejected.
- **A second plugin for the bar, sharing state with the cards.** One plugin can have only one hooks module, so this means two plugins, two install entries, and state passed through the engine. Rejected for one hooks module that imports the bar's files.

## Consequences

- When another app sets its own `statusLine` command, the mod's bar steps aside entirely and that app's line shows untouched.
- The bar's code is mod-dev's area. `statusbar.py`, its tests (once they are ported), its overflow files and the `statusbar-dev` agent retire.
- Effort has no live reader in a mod, so it updates at the next request after `/effort`. (Overtaken on 2026-12-14, before the decision shipped: the mod reads the result rows `/effort` and `/model` print, so both show at once, with no turn.)
- Mods run without a JIT, so the palette is computed once per background change and never during a draw.
