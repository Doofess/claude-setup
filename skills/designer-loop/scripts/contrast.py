"""Print the WCAG 2.x contrast ratio of two colours, as `4.54:1`.

Usage: python contrast.py "#767676" "#ffffff"   (each `#rgb` or `#rrggbb`; quote them, `#` starts a PowerShell comment)
"""
import re
import sys


def usage(message):
    print(message, file=sys.stderr)
    sys.exit(2)


def luminance(colour):
    """The relative luminance of a `#rgb` or `#rrggbb` colour, from 0 (black) to 1 (white)."""
    m = re.fullmatch(r"#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", colour)
    if not m:
        usage("not a hex colour: %s (write #rgb or #rrggbb)" % colour)
    hex_ = m.group(1) if len(m.group(1)) == 6 else "".join(c * 2 for c in m.group(1))
    channels = []
    for i in (0, 2, 4):
        c = int(hex_[i:i + 2], 16) / 255
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b):
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def main(argv):
    if len(argv) != 2:
        usage(__doc__.strip())
    print("%.2f:1" % ratio(*argv))


if __name__ == "__main__":
    main(sys.argv[1:])
