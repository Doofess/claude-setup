"""What installer/parts/matt_plugin.py needs of a scratch PC (tests/installer_harness.py)."""
import installer_plugin_cli


def prepare(pc):
    installer_plugin_cli.answer(pc)
