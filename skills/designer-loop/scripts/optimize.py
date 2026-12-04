"""Optimise an SVG with svgo, keeping its viewBox and every id, and print the output's path.

Usage: python optimize.py <in.svg> <out.svg>
Exit 3 when svgo is not installed.
"""
import os
import shutil
import subprocess
import sys

MISSING_TOOL = 3
CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "svgo.config.mjs")


def svgo():
    """svgo on PATH, or where `npm install -g` puts it (a session started before the install has the old PATH)."""
    npm = os.path.join(os.environ.get("APPDATA", ""), "npm", "svgo.cmd")
    found = shutil.which("svgo") or (npm if os.path.isfile(npm) else None)
    if not found:
        print("missing tool: svgo (install.ps1 installs it with npm install -g svgo)", file=sys.stderr)
        sys.exit(MISSING_TOOL)
    return found


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    r = subprocess.run([svgo(), "--config", CONFIG, "-i", argv[0], "-o", argv[1]], capture_output=True, text=True)
    if r.returncode:
        print("svgo failed on %s: %s" % (argv[0], (r.stderr or r.stdout).strip()), file=sys.stderr)
        sys.exit(1)
    print(argv[1])


if __name__ == "__main__":
    main(sys.argv[1:])
