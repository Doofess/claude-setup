"""Render an SVG with resvg at each size, as `<name>-<size>.png` in the output folder, and print each PNG's path.

Usage: python render.py <svg> <out folder> [size ...]   (sizes in px, square; default 16 32 64)
Exit 3 when resvg is not installed.
"""
import os
import shutil
import subprocess
import sys

MISSING_TOOL = 3
CONFIG = os.path.join(os.path.expanduser("~"), ".claude", "claude-setup.json")  # what the person chose for this PC


def installer():
    """The installer in charge of this PC: install.py once it has run here, which is when the PC has the config, else
    install.ps1 (#512). capture.js, which cannot ask here, has the same rule."""
    return "install.py" if os.path.exists(CONFIG) else "install.ps1"


def missing(name, how):
    """Name the missing tool on stderr, and how the installer in charge installs it, and exit MISSING_TOOL."""
    print("missing tool: %s (%s installs it %s)" % (name, installer(), how), file=sys.stderr)
    sys.exit(MISSING_TOOL)


def tool(name, installed, how):
    """A tool's path: on PATH, or at `installed` (a session started before the install has the old PATH), or missing()."""
    found = shutil.which(name) or (installed if installed and os.path.isfile(installed) else None)
    return found or missing(name, how)


def resvg():
    """resvg's path, on PATH or where winget links it."""
    links = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links", "resvg.exe")
    return tool("resvg", links, "with winget, linebender.resvg")


def render(svg, out_dir, sizes):
    """Render `svg` square at each size into `out_dir`; return the PNGs' paths."""
    tool, name = resvg(), os.path.splitext(os.path.basename(svg))[0]
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for size in sizes:
        path = os.path.join(out_dir, "%s-%d.png" % (name, size))
        r = subprocess.run([tool, "-w", str(size), "-h", str(size), svg, path], capture_output=True, text=True)
        if r.returncode:
            print("resvg failed on %s at %d px: %s" % (svg, size, r.stderr.strip()), file=sys.stderr)
            sys.exit(1)
        paths.append(path)
    return paths


def main(argv):
    if len(argv) < 2 or not all(a.isdigit() for a in argv[2:]):
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    for path in render(argv[0], argv[1], [int(a) for a in argv[2:]] or [16, 32, 64]):
        print(path)


if __name__ == "__main__":
    main(sys.argv[1:])
