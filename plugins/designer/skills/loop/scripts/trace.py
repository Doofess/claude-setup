"""Trace a raster image to SVG with vtracer, and print the SVG's path. The SVG gets a viewBox in place of its fixed size.

Usage: python trace.py <image> <out.svg> [vtracer option ...]   (such as --colormode bw, --preset poster)
Exit 3 when vtracer is not installed.
"""
import os
import re
import shutil
import subprocess
import sys

MISSING_TOOL = 3


def vtracer():
    """install.ps1's pinned vtracer in designer-tools\\bin, else one on PATH."""
    pinned = os.path.join(os.environ.get("LOCALAPPDATA", ""), "designer-tools", "bin", "vtracer.exe")
    found = pinned if os.path.isfile(pinned) else shutil.which("vtracer")
    if not found:
        print("missing tool: vtracer (install.ps1 puts it in %LOCALAPPDATA%\\designer-tools\\bin)", file=sys.stderr)
        sys.exit(MISSING_TOOL)
    return found


def scalable(svg):
    """The SVG text with its root's fixed width and height turned into a viewBox."""
    def fix(m):
        tag = m.group(0)
        size = dict(re.findall(r'\s(width|height)="([\d.]+)(?:px)?"', tag))
        tag = re.sub(r'\s(width|height)="[^"]*"', "", tag)
        if "viewBox" not in tag and len(size) == 2:
            tag = tag.replace("<svg", '<svg viewBox="0 0 %s %s"' % (size["width"], size["height"]), 1)
        return tag
    return re.sub(r"<svg\b[^>]*>", fix, svg, count=1)


def main(argv):
    if len(argv) < 2:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    image, out, options = argv[0], argv[1], argv[2:]
    r = subprocess.run([vtracer(), "-i", image, "-o", out, *options], capture_output=True, text=True)
    if r.returncode:
        print("vtracer failed on %s: %s" % (image, (r.stderr or r.stdout).strip()), file=sys.stderr)
        sys.exit(1)
    with open(out, encoding="utf-8") as f:
        svg = scalable(f.read())
    with open(out, "w", encoding="utf-8") as f:
        f.write(svg)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1:])
