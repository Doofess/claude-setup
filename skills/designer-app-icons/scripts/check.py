"""Check one platform's exported icon set and print each problem, or a pass line.

Usage: python check.py <platform> <folder>   (platform: windows | tauri | electron | android | apple | web)
Exit 1 when a check fails, 3 when resvg (for the safe-zone check) is not installed.
"""
import collections
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zlib

from compose import VARIANTS

# The designer-loop skill's scripts sit beside this skill's folder, installed as in the repo: render.py finds resvg.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "designer-loop", "scripts"))
from render import resvg

SVG, XLINK = "http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG)
ET.register_namespace("xlink", XLINK)
ZONE_PX = 256  # the safe-zone check's render size: one pixel is 4 units of the 1024 canvas


class File(collections.namedtuple("File", "path variant sizes part opaque")):
    """One file of a set, as the export writes it and the checker checks it."""

    __slots__ = ()

    @property
    def kind(self):
        """Its format, `svg`, `png`, `ico` or `xml`: what the export writes and what the checker checks."""
        return self.path.rsplit(".", 1)[-1]

    def at(self, folder):
        return os.path.join(folder, *self.path.split("/"))

    def small(self):
        """A source's sibling drawn from the export's --small glyph, `source/<variant>-small.svg`; None for the rest."""
        if self.kind == "svg" and self.path.startswith("source/"):
            return self._replace(path=self.path[:-len(".svg")] + "-small.svg")
        return None


def entry(path, variant=None, sizes=(), part="all", opaque=False):
    return File(path, variant, sizes, part, opaque)


DENSITIES = (("mdpi", 1), ("hdpi", 1.5), ("xhdpi", 2), ("xxhdpi", 3), ("xxxhdpi", 4))

# Each platform's set: every file, the composer's variant it is drawn from, its sizes (an .ico's layers in order), the
# part drawn (the glyph or the background alone, for a layer), and whether it must be opaque. The platform references
# beside this script say where each file goes in an app.
SETS = {
    "windows": (
        entry("source/plate.svg", "plate"),
        entry("icon.ico", "plate", (16, 20, 24, 32, 40, 48, 64, 256)),
    ),
    "tauri": (
        entry("source/plate.svg", "plate"),
        entry("app-icon.png", "plate", (1024,)),  # the input of `tauri icon`
        entry("32x32.png", "plate", (32,)),
        entry("128x128.png", "plate", (128,)),
        entry("128x128@2x.png", "plate", (256,)),
        entry("icon.png", "plate", (512,)),
        entry("icon.ico", "plate", (32, 16, 24, 48, 64, 256)),  # Tauri reads the first layer in development: 32 first
    ),
    "electron": (
        entry("source/plate.svg", "plate"),
        entry("icon.png", "plate", (1024,)),
        entry("icon.ico", "plate", (16, 24, 32, 48, 64, 128, 256)),
    ),
    "android": (
        entry("source/adaptive.svg", "adaptive"),
        entry("source/plate.svg", "plate"),
        entry("source/full.svg", "full"),
        *(entry("mipmap-%s/ic_launcher_foreground.png" % d, "adaptive", (round(108 * k),), "glyph") for d, k in DENSITIES),
        *(entry("mipmap-%s/ic_launcher_background.png" % d, "adaptive", (round(108 * k),), "background", True)
          for d, k in DENSITIES),
        *(entry("mipmap-%s/ic_launcher.png" % d, "plate", (round(48 * k),)) for d, k in DENSITIES),
        entry("mipmap-anydpi-v26/ic_launcher.xml"),
        entry("playstore-icon.png", "full", (512,), opaque=True),
    ),
    "apple": (
        entry("source/full.svg", "full"),
        entry("icon-1024.png", "full", (1024,), opaque=True),
        entry("layers/1-background.svg", "full", part="background"),  # Icon Composer's layers, back to front
        entry("layers/2-glyph.svg", "full", part="glyph"),
    ),
    "web": (
        entry("source/plate.svg", "plate"),
        entry("source/full.svg", "full"),
        entry("source/maskable.svg", "maskable"),
        entry("icon.svg", "plate"),
        entry("favicon.ico", "plate", (16, 32, 48)),
        entry("apple-touch-icon.png", "full", (180,), opaque=True),
        entry("icon-192.png", "plate", (192,)),
        entry("icon-512.png", "plate", (512,)),
        entry("icon-maskable-512.png", "maskable", (512,), opaque=True),
    ),
}


# What an icon SVG never holds: live text, effects, raster or external content, CSS, scripts and animation. Each would
# render differently, or not at all, in a platform's icon pipeline; resvg must draw the file as the platform will.
FORBIDDEN = {"text", "tspan", "textPath", "filter", "image", "foreignObject", "style", "script", "switch", "set",
             "animate", "animateMotion", "animateTransform"}
LAYER_FORBIDDEN = {"mask"}  # Icon Composer adds its own glass effects to plain layers


def local(name):
    return name.rsplit("}", 1)[-1]


def lint(path, item):
    """The SVG's forbidden content, one phrase each."""
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as e:
        return ["not valid XML (%s)" % e]
    forbidden = FORBIDDEN | (LAYER_FORBIDDEN if item.path.startswith("layers/") else set())
    found = []
    for el in root.iter():
        name = local(el.tag)
        if name in forbidden or re.fullmatch(r"fe[A-Z]\w*", name):
            found.append("<%s>" % name)
        for attr, value in el.attrib.items():
            attr = local(attr)
            if (attr == "filter" and value.strip() != "none") or (attr == "style" and "filter" in value):
                found.append("a filter on <%s>" % name)
            if attr == "href" and not value.startswith("#"):
                found.append("an external reference on <%s>" % name)
    return sorted(set(found))


def unfiltered(raw, height, length, bpp, columns):
    """Each scanline's bytes at `columns` (byte offsets that repeat every bpp bytes), unfiltered. PNG filters work on
    each byte position apart, so a channel unfilters without the others."""
    if len(raw) < height * (length + 1):
        raise ValueError("the image data ends early")
    rows, prev = [], bytearray(length)
    for y in range(height):
        start = y * (length + 1)
        kind, line, cur = raw[start], raw[start + 1:start + 1 + length], bytearray(length)
        for i in columns:
            value, a, b = line[i], cur[i - bpp] if i >= bpp else 0, prev[i]
            if kind == 1:
                value += a
            elif kind == 2:
                value += b
            elif kind == 3:
                value += (a + b) // 2
            elif kind == 4:
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                value += a if pa <= pb and pa <= pc else b if pb <= pc else c
            cur[i] = value & 255
        rows.append(cur)
        prev = cur
    return rows


def alpha(path):
    """(width, height, rows of 8-bit alpha values) of a PNG; rows is None when the PNG has no alpha channel and no
    tRNS palette entries. ValueError when it cannot be read."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    try:
        return pixels_alpha(data)
    except (struct.error, zlib.error, IndexError) as e:  # a truncated file
        raise ValueError("cut short (%s)" % e) from e


def pixels_alpha(data):
    pos, idat, header, trns = 8, b"", None, None
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    if header is None:
        raise ValueError("no IHDR")
    width, height, depth, colour, _, _, interlace = header
    if colour in (0, 2) or (colour == 3 and trns is None):  # a palette without tRNS is opaque
        return width, height, None
    if interlace or (colour == 3 and depth not in (1, 2, 4, 8)) or (colour in (4, 6) and depth not in (8, 16)) \
            or colour not in (3, 4, 6):
        raise ValueError("a PNG this checker cannot read (bit depth %d, colour type %d, interlace %d)"
                         % (depth, colour, interlace))
    raw = zlib.decompress(idat)
    if colour == 3:  # each pixel a palette index of `depth` bits, its alpha in tRNS (255 past its end)
        length = (width * depth + 7) // 8
        per_byte, mask = 8 // depth, (1 << depth) - 1
        rows = []
        for line in unfiltered(raw, height, length, 1, range(length)):
            indices = [(line[x // per_byte] >> (8 - depth * (x % per_byte + 1))) & mask for x in range(width)]
            rows.append([trns[i] if i < len(trns) else 255 for i in indices])
        return width, height, rows
    size = depth // 8
    bpp = (2 if colour == 4 else 4) * size
    at = bpp - size  # alpha is the last sample
    lines = unfiltered(raw, height, width * bpp, bpp, [x * bpp + at + k for x in range(width) for k in range(size)])
    if size == 1:
        return width, height, [[line[x * bpp + at] for x in range(width)] for line in lines]
    return width, height, [[(line[x * bpp + at] << 8 | line[x * bpp + at + 1]) * 255 // 65535 for x in range(width)]
                           for line in lines]


def past_zone(path, item, work):
    """How many pixels of the glyph lie past the variant's safe zone, rendered alone at ZONE_PX."""
    tree = ET.parse(path)
    root = tree.getroot()
    for child in list(root):
        if child.get("id") == "background":
            root.remove(child)
    root.set("width", str(ZONE_PX))
    root.set("height", str(ZONE_PX))
    svg, png = os.path.join(work, "zone.svg"), os.path.join(work, "zone.png")
    tree.write(svg, encoding="utf-8")
    r = subprocess.run([resvg(), svg, png], capture_output=True, text=True)
    if r.returncode:
        raise ValueError("resvg failed: %s" % r.stderr.strip())
    _, _, rows = alpha(png)
    centre, limit = ZONE_PX / 2, VARIANTS[item.variant][1] * ZONE_PX + 1  # one pixel of anti-aliasing
    return sum(1 for y, row in enumerate(rows) for x, value in enumerate(row)
               if value and math.hypot(x + 0.5 - centre, y + 0.5 - centre) > limit)


def svg_problems(path, item, work):
    found = lint(path, item)
    if not found and item.part != "background":
        pixels = past_zone(path, item, work)
        if pixels:
            found.append("the glyph reaches past the %s safe zone (%d px of %d)" % (item.variant, pixels, ZONE_PX))
    return found


def png_problems(path, item, work):
    try:
        width, height, rows = alpha(path)
    except ValueError as e:
        return ["unreadable: %s" % e]
    size = item.sizes[0]
    if (width, height) != (size, size):
        return ["%d x %d, not %d x %d" % (width, height, size, size)]
    if item.opaque and rows is not None and any(value != 255 for row in rows for value in row):
        return ["not opaque: this platform shows transparency as black or refuses it"]
    return []


def ico_layers(path):
    """An .ico's layer sizes in the file's order, each read from its image (a PNG's header, or a BMP's)."""
    with open(path, "rb") as f:
        data = f.read()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    if (reserved, kind) != (0, 1):
        raise ValueError("not an .ico")
    layers = []
    for i in range(count):
        length, offset = struct.unpack("<II", data[6 + 16 * i + 8:6 + 16 * i + 16])
        image = data[offset:offset + length]
        if image[:8] == b"\x89PNG\r\n\x1a\n":
            layers.append(struct.unpack(">II", image[16:24]))
        else:  # a BMP's header, whose height counts the image and its AND mask
            width, height = struct.unpack("<ii", image[4:12])
            layers.append((width, abs(height) // 2))
    return layers


def ico_problems(path, item, work):
    try:
        layers = ico_layers(path)
    except (ValueError, struct.error) as e:
        return ["unreadable: %s" % e]
    if layers != [(s, s) for s in item.sizes]:
        return ["layers are %s, not %s" % (", ".join("%dx%d" % layer for layer in layers) or "none",
                                            ", ".join("%dx%d" % (s, s) for s in item.sizes))]
    return []


CHECKS = {"svg": svg_problems, "png": png_problems, "ico": ico_problems, "xml": lambda path, item, work: []}


def check(platform, folder):
    """Every problem with the platform's set in `folder`, one line each; none when it passes."""
    problems = []
    with tempfile.TemporaryDirectory() as work:
        for item in SETS[platform]:
            if not os.path.isfile(item.at(folder)):
                problems.append("%s: missing" % item.path)
                continue
            small = item.small()
            # A small sibling is there only when the export drew one, so it is checked only when there.
            for each in (item, small) if small and os.path.isfile(small.at(folder)) else (item,):
                problems += ["%s: %s" % (each.path, p) for p in CHECKS[each.kind](each.at(folder), each, work)]
    return problems


def main(argv):
    if len(argv) != 2 or argv[0] not in SETS:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    problems = check(*argv)
    for line in problems:
        print(line)
    if problems:
        sys.exit(1)
    print("%s: all %d files pass" % (argv[0], len(SETS[argv[0]])))


if __name__ == "__main__":
    main(sys.argv[1:])
