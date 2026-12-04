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
import re
import subprocess
import sys
import tempfile

from check import SETS, check
from compose import compose, valid_background

# The designer-loop skill's scripts sit beside this skill's folder, installed as in the repo: render.py finds the tools.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "designer-loop", "scripts"))
from render import resvg, tool

SMALL = 32  # the largest size the small glyph draws
ANDROID_XML = """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@mipmap/ic_launcher_background"/>
    <foreground android:drawable="@mipmap/ic_launcher_foreground"/>
</adaptive-icon>
"""


def version(path):
    """An ImageMagick install folder's version as numbers, (7, 1, 10) for `ImageMagick-7.1.10-Q16-HDRI`: compared as
    text, 7.1.9 would beat 7.1.10."""
    found = re.match(r"ImageMagick-(\d+(?:\.\d+)*)", os.path.basename(os.path.dirname(path)))
    return tuple(int(n) for n in found.group(1).split(".")) if found else ()


def magick():
    """ImageMagick's path, on PATH or in its newest install folder."""
    installed = glob.glob(os.path.join(os.environ.get("ProgramFiles", ""), "ImageMagick-7*", "magick.exe"))
    return tool("magick", max(installed, key=version, default=None), "with winget, as ImageMagick 7")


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

    def xml(self, path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(ANDROID_XML)
        return path

    def write(self, folder, platform, item):
        """The paths written for one file of the set: a source also gets its small sibling where the set needs one."""
        path = item.at(folder)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        writers = {
            "svg": lambda: self.svg(item.variant, item.part, path),
            "png": lambda: self.png(item.variant, item.part, item.sizes[0], path),
            "ico": lambda: self.ico(item.variant, item.sizes, path),
            "xml": lambda: self.xml(path),
        }
        paths = [writers[item.kind]()]
        small = item.small()
        drawn_small = any(other.variant == item.variant and min(other.sizes) <= SMALL
                          for other in SETS[platform] if other.sizes)
        if small and self.small and drawn_small:
            paths.append(self.svg(small.variant, small.part, small.at(folder), small=True))
        elif small and os.path.isfile(small.at(folder)):
            os.remove(small.at(folder))  # an earlier export's: the checker would check it as part of this set
        return paths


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
