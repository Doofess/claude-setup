"""What installer/parts/tools.py needs of a scratch PC (tests/installer_harness.py): each tool there already, so that an
install has none to get. A test takes one away with missing(), and a fake manager may bring it back from store()."""
COMMANDS = ("gh", "pwsh", "ruff")


def prepare(pc):
    for command in COMMANDS:
        pc.answer(command, ["--version"], "print('1.0')")


def store(pc):
    return pc.folder / "store"


def missing(pc, *commands):
    """Take the commands off the PC, each file into the store."""
    store(pc).mkdir(exist_ok=True)
    for command in commands:
        for file in (command, command + ".cmd"):
            if (pc.bin / file).exists():
                (pc.bin / file).rename(store(pc) / file)
