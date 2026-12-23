"""What installer/parts/memory.py needs of a scratch PC (tests/installer_harness.py)."""
CLONE = (".worktreeinclude",)


def prepare(pc):
    pc.choose(syncedFolder=str(pc.home / "Synced"))
    pc.env["COMPUTERNAME"] = "DESK"  # else the real PC's name would be in the names of the copies kept beside another
