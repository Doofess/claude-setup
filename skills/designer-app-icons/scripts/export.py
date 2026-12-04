"""Export a glyph and a background as each platform's icon set, check every set, and print the path of each file written.

Usage: python export.py <glyph.svg> <background> <out folder> <platform> [<platform> ...] [--small <glyph-small.svg>]
  background: a hex colour (#1f6feb), none, or an SVG file drawn full bleed
  platform:   windows | tauri | electron | android | apple | web | all
  --small:    a simpler glyph for every PNG and .ico layer of 32 px or less
Each platform's set goes in `<out folder>/<platform>/`. Exit 1 when a set fails its check (each problem on stderr), 3
when resvg or ImageMagick is not installed.
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

from check import SETS, check  # check.py also puts the loop's scripts on the path, for render.py
from compose import compose, valid_background
from render import resvg

MISSING_TOOL = 3
SMALL = 32  # the largest size the small glyph draws
ANDROID_XML = """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@mipmap/ic_launcher_background"/>
    <foreground android:drawable="@mipmap/ic_launcher_foreground"/>
</adaptive-icon>
"""


def magick():
    """ImageMagick's path: on PATH, or in its install folder (a session started before the install has the old PATH)."""
    installed = sorted(glob.glob(os.path.join(os.environ.get("ProgramFiles", ""), "ImageMagick-7*", "magick.exe")))
    found = shutil.which("magick") or (installed[-1] if installed else None)
    if not found:
        print("missing tool: magick (install.ps1 installs ImageMagick 7 with winget)", file=sys.stderr)
        sys.exit(MISSING_TOOL)
    return found


def fail(message, code=1):
    print(message, file=sys.stderr)
    sys.exit(code)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Exporter:
    def __init__(self, glyph, small, background, work):
        self.glyph, self.small = read(glyph), small and read(small)
        self.background, self.work = background, work
        self.resvg = resvg()
        self.magick = None

    def svg(self, variant, part, path, small=False):
        try:
            text = compose(self.small if small else self.glyph, self.background, variant, part)
        except ValueError as e:
            fail("the %sglyph: %s" % ("small " if small else "", e), 2)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def png(self, variant, part, size, path):
        small = bool(self.small) and size <= SMALL
        source = self.svg(variant, part, os.path.join(self.work, "%s-%s-%s.svg" % (variant, part, small)), small)
        r = subprocess.run([self.resvg, "-w", str(size), "-h", str(size), source, path], capture_output=True, text=True)
        if r.returncode:
            fail("resvg failed on the %s variant at %d px: %s" % (variant, size, r.stderr.strip()))
        return path

    def ico(self, variant, sizes, path):
        self.magick = self.magick or magick()
        frames = [self.png(variant, "all", s, os.path.join(self.work, "frame-%d.png" % s)) for s in sizes]
        r = subprocess.run([self.magick, *frames, path], capture_output=True, text=True)
        if r.returncode:
            fail("magick failed packing %s: %s" % (path, r.stderr.strip()))
        return path

    def write(self, folder, platform, item):
        """The paths written for one file of the set: a source also gets its small sibling where the set needs one."""
        path = os.path.join(folder, *item.path.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if path.endswith(".svg"):
            paths = [self.svg(item.variant, item.part, path)]
            drawn_small = any(other.variant == item.variant and min(other.sizes) <= SMALL
                              for other in SETS[platform] if other.sizes)
            if item.path.startswith("source/") and self.small and drawn_small:
                paths.append(self.svg(item.variant, item.part, path[:-len(".svg")] + "-small.svg", small=True))
            return paths
        if path.endswith(".png"):
            return [self.png(item.variant, item.part, item.sizes[0], path)]
        if path.endswith(".ico"):
            return [self.ico(item.variant, item.sizes, path)]
        with open(path, "w", encoding="utf-8") as f:
            f.write(ANDROID_XML)
        return [path]


def main(argv):
    small = None
    if "--small" in argv:
        at = argv.index("--small")
        small, argv = (argv[at + 1] if at + 1 < len(argv) else ""), argv[:at] + argv[at + 2:]
    platforms = list(SETS) if argv[3:] == ["all"] else argv[3:]
    if len(argv) < 4 or not valid_background(argv[1]) or not all(p in SETS for p in platforms) or small == "":
        fail(__doc__.strip(), 2)
    glyph, background, out = argv[:3]
    if any(item.path.endswith(".ico") for p in platforms for item in SETS[p]):
        magick()  # before anything is written
    written, problems = [], []
    with tempfile.TemporaryDirectory() as work:
        exporter = Exporter(glyph, small, background, work)
        for platform in platforms:
            folder = os.path.join(out, platform)
            for item in SETS[platform]:
                written += exporter.write(folder, platform, item)
            problems += check(platform, folder)
    for path in written:
        print(path)
    if problems:
        fail("\n".join(problems))


if __name__ == "__main__":
    main(sys.argv[1:])
