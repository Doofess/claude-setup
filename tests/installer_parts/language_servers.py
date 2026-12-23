"""What installer/parts/language_servers.py needs of a scratch PC (tests/installer_harness.py): a Claude Code that has
been started once, as only it makes ~/.claude.json."""


def prepare(pc):
    pc.put(".claude.json", "{}")
