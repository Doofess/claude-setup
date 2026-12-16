"""Measure a capture's contrast: each text row's lowest, its glyphs' core colours against what they are drawn on.

    python -I -S contrast.py <capture.png> <background> [<rated against>]    (each colour #rrggbb or rrggbb)

A text row is a run of pixel rows holding pixels off the background, between pixel rows of background alone. A glyph
is a set of touching pixels off the background; its core colour is its pixel of the highest contrast, as its
anti-aliased edges are blends of that colour and what is under it. Glyphs on the background are rated against the
third colour when one is given, else the background. Prints one line per text row, its lowest ratio first, then a
count. Exit 0 when every row reaches 4.5:1, 1 when one does not, 2 when the capture cannot be measured or holds no
text row."""
import collections
import struct
import sys
import zlib

# What a capture's measuring reads: its pixel rows, the terminal's columns, the colour it is drawn on and the one text
# on that colour is rated against.
Capture = collections.namedtuple("Capture", "rows xs background against")

FLOOR = 4.5  # WCAG's AA floor for text, spec #353's Q197


def linear(v):
    v /= 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def luminance(c):
    """WCAG 2's relative luminance, as better-tui's colour.ts works it out."""
    r, g, b = (linear(v) for v in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def shown(value):
    """The ratio to two places, never rounded up to the floor it is under."""
    text = "%.2f" % value
    return "%.2f" % (FLOOR - 0.01) if value < FLOOR <= float(text) else text


def name(c):
    return "#%02x%02x%02x" % c


def read_png(path):
    """(width, height, rows of (r, g, b)) of an 8-bit RGB or RGBA PNG, as capture.ps1 saves one. ValueError when it
    cannot be read."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    try:
        pos, idat, header = 8, b"", None
        while pos < len(data):
            length = struct.unpack(">I", data[pos:pos + 4])[0]
            kind, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + length]
            if kind == b"IHDR":
                header = struct.unpack(">IIBBBBB", body)
            elif kind == b"IDAT":
                idat += body
            pos += 12 + length
        if header is None:
            raise ValueError("no IHDR chunk")
        width, height, depth, colour_type, _, _, interlace = header
        if depth != 8 or colour_type not in (2, 6) or interlace:
            raise ValueError("bit depth %d, colour type %d, interlace %d: this reads 8-bit RGB or RGBA, not interlaced"
                             % (depth, colour_type, interlace))
        bpp = 3 if colour_type == 2 else 4
        raw, stride, rows = zlib.decompress(idat), width * bpp, []
        prev, at = bytearray(stride), 0
        for _ in range(height):
            kind, line = raw[at], bytearray(raw[at + 1:at + 1 + stride])
            at += 1 + stride
            if kind > 4 or len(line) < stride:
                raise ValueError("a scanline cut short or with filter %d" % kind)
            for i in range(stride):
                a, b, c = line[i - bpp] if i >= bpp else 0, prev[i], prev[i - bpp] if i >= bpp else 0
                if kind == 4:
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    a = a if pa <= pb and pa <= pc else b if pb <= pc else c
                line[i] = (line[i] + (0, a, b, (a + b) // 2, a)[kind]) & 255
            rows.append([tuple(line[x:x + 3]) for x in range(0, stride, bpp)])
            prev = line
        return width, height, rows
    except (struct.error, zlib.error, IndexError) as e:
        raise ValueError("cut short (%s)" % e) from e


def glyphs(rows, top, end, xs, base):
    """The glyphs in pixel rows top to end - 1 over columns xs: each a list of (y, x) off base, touching (8-way)."""
    allowed, seen, found = set(xs), set(), []
    for y in range(top, end):
        for x in xs:
            if rows[y][x] == base or (y, x) in seen:
                continue
            seen.add((y, x))
            stack, glyph = [(y, x)], []
            while stack:
                gy, gx = stack.pop()
                glyph.append((gy, gx))
                for ny in (gy - 1, gy, gy + 1):
                    for nx in (gx - 1, gx, gx + 1):
                        if top <= ny < end and nx in allowed and (ny, nx) not in seen and rows[ny][nx] != base:
                            seen.add((ny, nx))
                            stack.append((ny, nx))
            found.append(glyph)
    return found


def between(c, a, b):
    """Whether c could be a blend of a and b: each channel between theirs, give or take 2."""
    return all(min(u, v) - 2 <= w <= max(u, v) + 2 for w, u, v in zip(c, a, b))


def fill(rows, glyph):
    """(colour, top, end, columns) of a glyph that is a fill drawn under text (an agent chip, a bar), else None: a
    block at least 4 px tall and twice as wide, its edges nine tenths its most common colour."""
    ys, xs = [y for y, _ in glyph], [x for _, x in glyph]
    top, bottom, left, right = min(ys), max(ys), min(xs), max(xs)
    if bottom - top + 1 < 4 or right - left + 1 < 2 * (bottom - top + 1):
        return None
    under = most_common(rows[y][x] for y, x in glyph)
    edges = [rows[y][x] for y in (top, bottom) for x in range(left, right + 1)]
    edges += [rows[y][x] for x in (left, right) for y in range(top, bottom + 1)]
    if sum(1 for c in edges if c == under) * 10 < len(edges) * 9:
        return None
    return under, top, bottom + 1, list(range(left, right + 1))


def measure(capture, top, end):
    """{(core colour, the colour it is rated against): glyph count} of the text row in pixel rows top to end - 1, and
    the core colours of the small glyphs read as edges."""
    rows, base, against = capture.rows, capture.background, capture.against
    found = []  # (core, the colour it is drawn on, size)
    for glyph in glyphs(rows, top, end, capture.xs, base):
        # Why a fill's text is measured against the fill (#357): a chip's text is read on the chip, and the fill
        # itself is no text.
        under = fill(rows, glyph)
        parts = [(g, under[0]) for g in glyphs(rows, *under[1:3], under[3], under[0])] if under else [(glyph, base)]
        for part, on in parts:
            found.append((max((rows[y][x] for y, x in part), key=lambda c: ratio(c, on)), on, len(part)))
    if not found:
        return {}, []
    sizes = sorted(size for _, _, size in found)
    median = sizes[len(sizes) // 2]
    # Why a small glyph may be left out (#357): a "·" may cover no pixel whole, so its core is a blend lighter than its
    # colour. One under a quarter of the row's median glyph, whose core could be a blend of what it is drawn on and a
    # larger glyph's core there, is taken as drawn in that colour, which the larger glyph already measures; its core
    # is named, so a dim one beside darker text can be looked at.
    large = [(core, on) for core, on, size in found if size * 4 >= median]
    cores, edges = {}, []
    for core, on, size in found:
        if size * 4 < median and any(o == on and between(core, on, other) for other, o in large):
            edges.append(core)
            continue
        key = (core, against if on == base else on)
        cores[key] = cores.get(key, 0) + 1
    return cores, edges


def most_common(colours):
    counts = {}
    for c in colours:
        counts[c] = counts.get(c, 0) + 1
    return max(counts, key=counts.get)


def report(rows, width, height, background, against):
    """The report's lines, how many text rows it measured and how many of them are under the floor."""
    # Why the terminal alone (#357): a capture is the whole window, whose tab strip and border would join every text
    # row into one. A pixel row whose most common colour is not the background is left out, and said, as it may be a
    # fill drawn across the terminal (a message's background); then so is a column that is mostly not the background
    # in the pixel rows left.
    inside = [most_common(row) == background for row in rows]
    kept = [row for row, keep in zip(rows, inside) if keep]
    xs = [x for x in range(width) if kept and most_common(row[x] for row in kept) == background]
    capture = Capture(rows, xs, background, against)
    lines, under, counted = [], 0, 0
    y = 0
    while y < height:
        if not inside[y]:
            top = y
            while y < height and not inside[y]:
                y += 1
            lines.append("y %d-%d: not on the background (mostly %s), not measured"
                         % (top, y - 1, name(most_common(rows[top]))))
            continue
        if all(rows[y][x] == background for x in xs):
            y += 1
            continue
        start = y
        while y < height and inside[y] and any(rows[y][x] != background for x in xs):
            y += 1
        for top, end in text_rows(capture, start, y):
            line, under_floor = row_line(capture, top, end)
            lines.append(line)
            counted += under_floor is not None
            under += bool(under_floor)
    lines.append("%d text rows, %d under %g:1" % (counted, under, FLOOR))
    return lines, counted, under


def text_rows(capture, top, end):
    """The text rows (top, end) in a run of pixel rows that each hold a pixel off the background."""
    rows, xs, background = capture.rows, capture.xs, capture.background
    # Why a box's sides are set aside (#357): a card's sides run down past every row in it, and would join them into
    # one. A side is a run of at most 3 columns off the background all the way down (a line and its edge), and the
    # rows are split where nothing but sides is drawn; each row still measures the piece of a side beside it. A run
    # that splits into one row is one row whose tallest glyphs (an l, a |) run all the way down: kept whole.
    sides, run = set(), []
    for x in xs + [None]:
        if x is not None and all(rows[y][x] != background for y in range(top, end)) and (not run or x == run[-1] + 1):
            run.append(x)
            continue
        if run and len(run) <= 3:
            sides.update(range(run[0] - 1, run[-1] + 2))
        run = [x] if x is not None and all(rows[y][x] != background for y in range(top, end)) else []
    rest = [x for x in xs if x not in sides]
    found, y = [], top
    while y < end:
        if all(rows[y][x] == background for x in rest):
            y += 1
            continue
        start = y
        while y < end and any(rows[y][x] != background for x in rest):
            y += 1
        found.append((start, y))
    return found if len(found) > 1 else [(top, end)]


def row_line(capture, top, end):
    """A text row's line in the report, and whether it is under the floor (None for a row of fills alone)."""
    found, edges = measure(capture, top, end)
    cores = sorted(found.items(), key=lambda kv: ratio(*kv[0]))
    if not cores:
        return "y %d-%d: fills with no text on them, not measured" % (top, end - 1), None
    lowest = ratio(*cores[0][0])
    parts = ", ".join("%s%s %s:1 (%d glyph%s)" % (name(c), "" if on == capture.against else " on " + name(on),
                                                 shown(ratio(c, on)), n, "" if n == 1 else "s")
                      for (c, on), n in cores)
    # A small glyph whose core is a colour the row already measures says nothing new.
    edges = [c for c in edges if c not in {core for core, _ in found}]
    if edges:
        parts += "; %d small glyph%s read as an edge (%s)" % (len(edges), "" if len(edges) == 1 else "s",
                                                             ", ".join(name(c) for c in sorted(set(edges))))
    flag = ", under %g:1" % FLOOR if lowest < FLOOR else ""
    return "y %d-%d: %s:1%s: %s" % (top, end - 1, shown(lowest), flag, parts), lowest < FLOOR


def parse_colour(text):
    """(r, g, b) of #rrggbb or rrggbb, else None."""
    text = text.removeprefix("#")
    if len(text) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in text):
        return None
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def main(argv):
    if len(argv) not in (3, 4):
        print("usage: contrast.py <capture.png> <background, #rrggbb or rrggbb> [<colour to rate against>]",
              file=sys.stderr)
        return 2
    colours = [parse_colour(text) for text in argv[2:]]
    if None in colours:
        print("the colours are each #rrggbb or rrggbb, not %s" % " ".join(repr(t) for t in argv[2:]), file=sys.stderr)
        return 2
    # Why a colour to rate against (#357): -Background f6f5f3 draws on One Half Light's #fafafa while the mod works its
    # colours out for #f6f5f3, so the capture is read on the one and its text rated against the other.
    background, against = colours[0], colours[-1]
    try:
        width, height, rows = read_png(argv[1])
    except (OSError, ValueError) as e:
        print("%s cannot be measured: %s" % (argv[1], e), file=sys.stderr)
        return 2
    # Why refused (#357): measured against a colour it is not drawn on, every pixel of the capture counts as text, and
    # -Background f6f5f3 draws on One Half Light's #fafafa.
    most = most_common(c for row in rows for c in row)
    if most != background:
        print("refused: the capture's background, its most common colour, is %s, not %s: pass %s, the background of "
              "the scheme capture.ps1 printed, and %s after it to rate the text against it"
              % (name(most), name(background), name(most), name(background)), file=sys.stderr)
        return 2
    lines, counted, under = report(rows, width, height, background, against)
    print("background %s%s: each text row's lowest contrast, from its glyphs' core colours"
          % (name(background), "" if against == background else ", rated against " + name(against)))
    print("\n".join(lines))
    # Why a capture with nothing measured fails (PR #360 review): an empty window, or fills alone, proves no row
    # reaches 4.5:1.
    if not counted:
        print("%s cannot be measured: no text row on the background" % argv[1], file=sys.stderr)
        return 2
    return 1 if under else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
