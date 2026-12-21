"""WCAG contrast ratio calculator. Standard library only.

Usage:
    python contrast.py "#0072CE" "#FFFFFF"            one pair
    python contrast.py "#0072CE" "#FFFFFF" "#F5F5F5"  one color against several backgrounds
    python contrast.py --fix "#E87722" "#FFFFFF"      also suggest the lightest darker step that passes 4.5:1

Thresholds (WCAG 2.2 AA):
    4.5:1  body text and images of text (1.4.3)
    3:1    large text, 24 px regular or 18.66 px bold and up (1.4.3)
    3:1    UI component boundaries, focus indicators, chart marks that carry meaning (1.4.11)
"""
import re
import sys

HEX = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def parse_hex(value):
    m = HEX.match(value.strip())
    if not m:
        raise ValueError(f"not a hex color: {value}")
    h = m.group(1)
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def luminance(rgb):
    out = []
    for c in rgb:
        c = c / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def ratio(fg, bg):
    if isinstance(fg, str):
        fg = parse_hex(fg)
    if isinstance(bg, str):
        bg = parse_hex(bg)
    a, b = luminance(fg), luminance(bg)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def to_hex(rgb):
    return "#%02X%02X%02X" % rgb


def darken_to_pass(fg, backgrounds, target=4.5):
    """Scale the color toward black until it passes against every background."""
    r, g, b = parse_hex(fg)
    f = 1.0
    while f > 0:
        cand = (int(r * f), int(g * f), int(b * f))
        if all(ratio(cand, bg) >= target for bg in backgrounds):
            return to_hex(cand)
        f -= 0.01
    return "#000000"


def verdict(r):
    if r >= 4.5:
        return "passes text"
    if r >= 3.0:
        return "large text and UI only"
    return "fails"


def main(argv):
    fix = "--fix" in argv
    args = [a for a in argv if a != "--fix"]
    if len(args) < 2:
        print(__doc__)
        return 2
    fg, bgs = args[0], args[1:]
    for bg in bgs:
        r = ratio(fg, bg)
        print(f"{to_hex(parse_hex(fg))} on {to_hex(parse_hex(bg))}: {r:.2f}:1  {verdict(r)}")
    if fix:
        print(f"Nearest darker step for 4.5:1: {darken_to_pass(fg, bgs)}")
        print(f"Nearest darker step for 3:1:   {darken_to_pass(fg, bgs, 3.0)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
