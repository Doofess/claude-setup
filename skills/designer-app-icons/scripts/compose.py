"""Compose a glyph and a background into one platform variant's icon SVG, on a 1024 canvas.

Usage: python compose.py <glyph.svg> <background> <variant> <out.svg>
  background: a hex colour (#1f6feb), none, or an SVG file drawn full bleed
  variant:    plate | full | adaptive | maskable

The glyph's viewBox is fitted to the square around the variant's safe zone, a centred circle, so a glyph whose content
stays inside the circle inscribed in its viewBox stays inside the zone. The background is the group `background`, the
glyph the group `glyph`: the export renders each alone, and the checker finds the glyph by that id.
"""
import re
import sys

CANVAS = 1024
# Each variant: the background's shape and the safe zone's radius, as a fraction of the canvas.
VARIANTS = {
    "plate": ("rounded", 400 / 1024),  # a rounded plate on the macOS grid (100 to 924), for desktop and web icons
    "full": ("full", 400 / 1024),  # full bleed, the system masks it: Apple, apple-touch-icon, the Play Store
    "adaptive": ("full", 33 / 108),  # Android adaptive: a 66 dp circle on a 108 dp layer
    "maskable": ("full", 0.4),  # web maskable: a circle of radius 40%
}
PLATE = (100, 824, 184)  # the rounded plate's inset, side and corner radius


def number(value):
    return "%g" % round(value, 2)


def prefixed(svg, prefix):
    """The SVG text with each id, and each reference to one, prefixed: two documents in one file keep their ids apart."""
    svg = re.sub(r"(\sid\s*=\s*)([\"'])([^\"']+)\2", r"\1\2%s\3\2" % prefix, svg)
    svg = re.sub(r"url\(\s*([\"']?)#([^)\s\"']+)\1\s*\)", r"url(\1#%s\2\1)" % prefix, svg)  # url(#a), url('#a'), url("#a")
    return re.sub(r"((?:xlink:)?href\s*=\s*)([\"'])#([^\"']+)\2", r"\1\2#%s\3\2" % prefix, svg)


def nested(svg, prefix, box, fit):
    """An SVG document as a nested <svg> element drawn in `box` (x, y, side), its viewBox fitted by `fit`."""
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.DOTALL)
    root = re.search(r"<svg\b[^>]*>", svg)
    if not root or "viewBox" not in root.group(0):
        raise ValueError("no <svg> root with a viewBox")
    tag = re.sub(r"\s(?:width|height|x|y|preserveAspectRatio)\s*=\s*(?:\"[^\"]*\"|'[^']*')", "", root.group(0))
    x, y, side = (number(v) for v in box)
    tag = tag[:-1].rstrip("/ ") + ' x="%s" y="%s" width="%s" height="%s" preserveAspectRatio="%s">' % (x, y, side, side, fit)
    body = svg[root.end():svg.rindex("</svg>") + len("</svg>")]
    return prefixed(tag + body, prefix)


def background_group(background, shape):
    if shape == "rounded":
        inset, side, radius = PLATE
        plate = '<rect x="%d" y="%d" width="%d" height="%d" rx="%d"' % (inset, inset, side, side, radius)
        box = (inset, inset, side)
    else:
        plate, box = '<rect x="0" y="0" width="%d" height="%d"' % (CANVAS, CANVAS), (0, 0, CANVAS)
    if background == "none":
        return '<g id="background"/>'
    if background.startswith("#"):
        return '<g id="background">%s fill="%s"/></g>' % (plate, background)
    with open(background, encoding="utf-8") as f:
        art = nested(f.read(), "background-", box, "xMidYMid slice")
    return ('<clipPath id="plate">%s/></clipPath><g id="background" clip-path="url(#plate)">%s</g>' % (plate, art))


def compose(glyph, background, variant, part="all"):
    """The composed SVG's text: `glyph` is the glyph's SVG text, `background` a hex colour, `none` or an SVG's path."""
    shape, zone = VARIANTS[variant]
    radius = zone * CANVAS
    groups = []
    if part in ("all", "background"):
        groups.append(background_group(background, shape))
    if part in ("all", "glyph"):
        box = (CANVAS / 2 - radius, CANVAS / 2 - radius, 2 * radius)
        groups.append('<g id="glyph">%s</g>' % nested(glyph, "glyph-", box, "xMidYMid meet"))
    return ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 %d %d">\n%s\n'
            "</svg>\n" % (CANVAS, CANVAS, "\n".join(groups)))


def valid_background(value):
    return value == "none" or re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", value) or value.endswith(".svg")


def main(argv):
    if len(argv) != 4 or argv[2] not in VARIANTS or not valid_background(argv[1]):
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    with open(argv[0], encoding="utf-8") as f:
        glyph = f.read()
    try:
        text = compose(glyph, argv[1], argv[2])
    except ValueError as e:
        print("%s: %s" % (argv[0], e), file=sys.stderr)
        sys.exit(2)
    with open(argv[3], "w", encoding="utf-8") as f:
        f.write(text)
    print(argv[3])


if __name__ == "__main__":
    main(sys.argv[1:])
