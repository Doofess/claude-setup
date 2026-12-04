"""Render an SVG with resvg at each size, as `<name>-<size>.png` in the output folder, and print each PNG's path.

Usage: python render.py <svg> <out folder> [size ...]   (sizes in px, square; default 16 32 64)
Exit 3 when resvg is not installed.
"""
import os
import shutil
import subprocess
import sys

MISSING_TOOL = 3


def tool(name, installed, how):
    """A tool's path: on PATH, or at `installed` (a session started before the install has the old PATH). Without it,
    name it and how install.ps1 installs it on stderr, and exit MISSING_TOOL."""
    found = shutil.which(name) or (installed if installed and os.path.isfile(installed) else None)
    if not found:
        print("missing tool: %s (install.ps1 installs it %s)" % (name, how), file=sys.stderr)
        sys.exit(MISSING_TOOL)
    return found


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
