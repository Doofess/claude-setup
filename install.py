"""Puts claude-setup on this PC, on Windows, macOS or Linux; `python install.py --help` lists the options.

This file only decides whether it can start; the installer itself is installer/, from installer/cli.py on. Why nothing
here is newer than Python 3.4: an older Python than the installer's reads all of this file before it runs any of it, and
one f-string would give the person a traceback in place of the line that says what to do.
"""
import os
import sys


def main():
    if sys.version_info < (3, 11):
        return ("install.py: this is Python %d.%d, and the installer needs Python 3.11 or later: install one, then run "
                "install.py with it" % sys.version_info[:2])
    # Why: root's home is not the person's, and with sudo keeping their HOME, what root writes there they cannot change.
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return "install.py: refusing to run as root, as it sets up one person's home: run it as yourself, without sudo"
    # Why: a check writes nothing, and importing installer/ would leave its __pycache__ in the clone.
    sys.dont_write_bytecode = True
    # Imported late: installer/ is written for the Python checked for above, and an older one cannot read it.
    from installer import cli

    return cli.main(os.path.dirname(os.path.realpath(__file__)), sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
