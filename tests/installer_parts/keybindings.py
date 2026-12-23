"""What installer/parts/keybindings.py needs of a scratch PC (tests/installer_harness.py)."""


def prepare(pc):
    pc.choose(syncedFolder=str(pc.home / "Synced"))
