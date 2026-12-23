"""What installer/parts/better_tui.py needs of a scratch PC (tests/installer_harness.py)."""
import installer_plugin_cli


def prepare(pc):
    pc.choose(betterTui=True)
    installer_plugin_cli.answer(pc)
