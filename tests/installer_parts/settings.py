"""What installer/parts/settings.py needs of a scratch PC (tests/installer_harness.py): a Claude Code from its native
installer, of the version the engine facts behind the template's model settings were probed on."""
CLONE = ("settings.json",)
CLAUDE = "2.1.357"


def prepare(pc):
    pc.answer("claude", ["--version"], "print('%s (Claude Code)')" % CLAUDE)
    pc.put(".local/share/claude/versions/" + CLAUDE, "")
