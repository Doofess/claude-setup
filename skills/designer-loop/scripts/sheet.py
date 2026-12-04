"""Build an SVG's review sheet with resvg and print its path.

Usage: python sheet.py <svg> [<sheet.png>]   (default: `<name>-sheet.png` beside the SVG)
Exit 3 when resvg is not installed.

The sheet is 1216 x 320 px, four panels of 608 x 160:

    light (#ffffff), full colour  |  dark (#1e1e1e), full colour
    light, one colour (black)     |  dark, one colour (white)

Each panel, left to right from x 16, y 16, 16 px apart: a 128 px view; the 16, 32 and 64 px renders at native size;
the 16 px render zoomed 8 times and the 32 px render 4 times, nearest-neighbour, so each shows its real pixels.
"""
import base64
import os
import subprocess
import sys
import tempfile

from render import render, resvg

PANEL_W, PANEL_H, PAD = 608, 160, 16
BACKGROUNDS = ("#ffffff", "#1e1e1e")  # light, dark
INKS = ("#000000", "#ffffff")  # the one-colour mark on each
# (render size, drawn size, x) per cell; the 16 px gaps and padding are in the x.
CELLS = ((128, 128, 16), (16, 16, 160), (32, 32, 192), (64, 64, 240), (16, 128, 320), (32, 128, 464))


def data_url(png):
    with open(png, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode()


def sheet_svg(pngs):
    """The sheet as SVG text, from the PNG renders keyed by size."""
    data = {size: data_url(p) for size, p in pngs.items()}
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d">' % (2 * PANEL_W, 2 * PANEL_H), "<defs>"]
    for i, ink in enumerate(INKS):  # paint the mark's shape in one ink, keeping its alpha
        parts.append('<filter id="ink%d"><feFlood flood-color="%s"/><feComposite in2="SourceAlpha" operator="in"/>'
                     "</filter>" % (i, ink))
    parts.append("</defs>")
    for row in range(2):
        for col, background in enumerate(BACKGROUNDS):
            x, y = col * PANEL_W, row * PANEL_H
            parts.append('<rect x="%d" y="%d" width="%d" height="%d" fill="%s"/>' % (x, y, PANEL_W, PANEL_H, background))
            parts.append('<g filter="url(#ink%d)">' % col if row else "<g>")
            for size, drawn, left in CELLS:
                rendering = "optimizeSpeed" if drawn > size else "optimizeQuality"
                parts.append('<image x="%d" y="%d" width="%d" height="%d" image-rendering="%s" href="%s"/>'
                             % (x + left, y + PAD, drawn, drawn, rendering, data[size]))
            parts.append("</g>")
    parts.append("</svg>")
    return "\n".join(parts)


def main(argv):
    if len(argv) not in (1, 2):
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    svg = argv[0]
    out = argv[1] if len(argv) == 2 else os.path.splitext(svg)[0] + "-sheet.png"
    tool = resvg()
    with tempfile.TemporaryDirectory() as work:
        sizes = sorted({size for size, _, _ in CELLS})
        source = os.path.join(work, "sheet.svg")
        with open(source, "w", encoding="utf-8") as f:
            f.write(sheet_svg(dict(zip(sizes, render(svg, work, sizes)))))
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        r = subprocess.run([tool, source, out], capture_output=True, text=True)
        if r.returncode:
            print("resvg failed on the sheet: %s" % r.stderr.strip(), file=sys.stderr)
            sys.exit(1)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1:])
