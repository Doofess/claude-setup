# better-tui lives in its own repository

Status: accepted (2026-12-21; spec #480)

better-tui, the owner's Claude Code mod (the status bar and the session cards), moves out of claude-setup into a public
repository of its own, `Doofess/better-tui`, with the mod's git history since it became a mod. The repository is the
mod's home and its marketplace: a user adds the `rotemgrinhut` marketplace from `Doofess/better-tui` and installs
`better-tui@rotemgrinhut`, as before. The two have nothing in common for anyone but the owner: a user installs the mod
from the marketplace and never runs the installer, yet the mod's development dragged claude-setup along. Its
builder sat on claude-setup's roster, its tests ran inside claude-setup's whole Python suite, its lint tool was pinned
and installed by claude-setup's installer, its docs were sections of claude-setup's README, manual and glossary, its
manifest entries were a quarter of claude-setup's, and claude-setup's live check carried its special cases. Every mod
change paid for claude-setup's machinery, and every installer change risked the mod.

The new repository has its own lead, `better-tui`, with a roster written for the mod, its own guards, its own trimmed
live check, its own glossary, manual, ADRs and DevOps manifest, one test command that CI runs on Ubuntu, Windows
and macOS, and a TypeScript language server for its builder. It starts at version 1.2.2. This ADR is recorded in both
repositories.

## What moved, what stayed

- **Moved to Doofess/better-tui:** the mod and its tests, the marketplace (`.claude-plugin/marketplace.json`), the
  `mod-dev` builder (claude-setup's roster stands at 9), Biome with its pin and config, the mod's sections of the
  README, the manual and the glossary, the four mod ADRs (0002, 0003, 0004 and 0006, each now a pointer here to the new
  repository's copy), the mod's DevOps manifest entries, the docs' six pictures, and the live check's better-tui
  parts. The open mod issues are transferred with it.
- **Stayed in claude-setup:** the installer's cleanups of what earlier installs left for the mod (the retired status
  line, the theme file, the mod folders in `CLAUDE_CODE_PLUGIN_DIRS`), the setup check's allowance for the owner's own
  `better-tui@rotemgrinhut` install, the live check for claude-setup's own lead and designer sessions, the glossary
  terms claude-setup still uses (live check, demo window, burst, lead name, machine-wide lock, verifier, and
  marketplace, release and mod, each reworded for claude-setup's own sense), and one README
  line that links to the new repository. Each repository's copy of the live-check code is independent from the day it
  is copied.
- **Shared, not copied:** the global layer every PC already installs: the lead plugin (merge gate, pre-merge review and
  machine-wide lock), the global rules and Matt Pocock's plugin.

## Considered Options

- **Stay in claude-setup.** Nothing to move, but the coupling above stays: every mod change runs the 1,650-test Python
  suite and the installer's tooling, and the owner cannot hand anyone a repository that is only the mod. Rejected.
- **A live check shared by both repositories** (one copy, used from either). The mod's checks need a demo window loading
  the mod and claude-setup's need lead and designer launchers and an installer; one skill serving both keeps each
  repository's special cases in the other. Rejected for two independent copies, each trimmed to its own repository,
  with the machine-wide lock the one thing they share.
- **A marketplace that stays in claude-setup and pins the mod's repository by ref.** Users would still add claude-setup
  to get the mod, and every mod release would need a pin change here. Rejected: the mod's repository is its own
  marketplace.

## Consequences

- Users add the marketplace from `Doofess/better-tui`; an install from the old claude-setup marketplace stops getting
  updates. The owner is its only user, so there is no transition.
- Every pull request to better-tui that changes the plugin raises its version (minor for a feature, patch for a fix),
  by the rule ADR 0003 set and that repository now holds.
- A bug in code both repositories carry (the live check) gets an issue in each.
- claude-setup's docs describe claude-setup alone, with one line pointing at the new repository.
