# -*- coding: utf-8 -*-
"""Wrap a picture in a macOS Safari window, for the README.

    python tools/frame_screenshot.py assets/example-map.png \
        .github/assets/example-map.png --label easy-map

The chrome is drawn, not photographed: a window outline, a title bar with the
three buttons, a few toolbar glyphs and an address pill. Nothing in it is a
real address, because the picture inside is a rendered map rather than a page
somebody visited; the pill carries the project name instead of a URL that was
never loaded.

Every measurement scales with the width of the picture, so a wider or narrower
screenshot gets chrome in the same proportion. The chrome is drawn at three
times the final size and shrunk, which is what keeps the circles and the
rounded corners smooth; the picture itself is pasted at its own resolution
afterwards, so it is never resampled.

The result has a transparent margin around it holding the drop shadow, which
is why it sits well on both the light and the dark GitHub theme.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

#: Drawn at this multiple of the final size, then shrunk. Three is enough for
#: smooth edges and keeps the intermediate canvas small.
SS = 3

BAR = "#f4f4f5"          # title bar
EDGE = "#d2d2d4"         # the window's own outline
HAIRLINE = "#dedee0"     # under the title bar
GLYPH = "#8b8b90"        # toolbar icons
PILL = "#e8e8ea"
PILL_TEXT = "#636366"
LIGHTS = ("#ff5f57", "#febc2e", "#28c840")

#: First one installed wins. Segoe UI on Windows, Helvetica on macOS, DejaVu
#: on a Linux box; the pill falls back to a bitmap font if none is there.
FONTS = (
    "C:/Windows/Fonts/segoeui.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)


def load_font(size: int):
    for name in FONTS:
        if Path(name).exists():
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
    return ImageFont.load_default()


def chevron(draw, cx, cy, size, width, pointing="left"):
    """A back or forward arrow: two strokes meeting at a point."""
    dx = size * 0.55 if pointing == "left" else -size * 0.55
    draw.line([(cx + dx, cy - size), (cx - dx, cy), (cx + dx, cy + size)],
              fill=GLYPH, width=width, joint="curve")


def rounded_outline(draw, box, radius, width):
    draw.rounded_rectangle(box, radius=radius, outline=GLYPH, width=width)


def sidebar_glyph(draw, x, cy, u):
    """The sidebar button: a rectangle with a line a third of the way in."""
    w, h, line = 19 * u, 15 * u, max(1, round(1.6 * u))
    box = (x, cy - h / 2, x + w, cy + h / 2)
    rounded_outline(draw, box, 3.5 * u, line)
    draw.line([(x + w / 3, cy - h / 2), (x + w / 3, cy + h / 2)], fill=GLYPH, width=line)


def share_glyph(draw, x, cy, u):
    """Share: a tray open at the top, with an arrow leaving through the gap."""
    w, h, line = 14 * u, 11 * u, max(1, round(1.6 * u))
    top, bottom = cy - h / 2 + 4 * u, cy + h / 2 + 4 * u
    draw.line([(x, top), (x, bottom), (x + w, bottom), (x + w, top)],
              fill=GLYPH, width=line, joint="curve")
    tip = cy - h / 2 - 4 * u
    draw.line([(x + w / 2, tip), (x + w / 2, cy + 3 * u)], fill=GLYPH, width=line)
    head = 3.4 * u
    draw.line([(x + w / 2 - head, tip + head), (x + w / 2, tip), (x + w / 2 + head, tip + head)],
              fill=GLYPH, width=line, joint="curve")


def plus_glyph(draw, x, cy, u):
    arm, line = 7 * u, max(1, round(1.7 * u))
    draw.line([(x - arm, cy), (x + arm, cy)], fill=GLYPH, width=line)
    draw.line([(x, cy - arm), (x, cy + arm)], fill=GLYPH, width=line)


def tabs_glyph(draw, x, cy, u):
    """Tab overview: two rectangles, one behind the other."""
    w, h, line = 15 * u, 12 * u, max(1, round(1.6 * u))
    rounded_outline(draw, (x + 4 * u, cy - h / 2 - 2 * u,
                           x + w + 4 * u, cy + h / 2 - 2 * u), 2.5 * u, line)
    draw.rounded_rectangle((x, cy - h / 2 + 2 * u, x + w, cy + h / 2 + 2 * u),
                           radius=2.5 * u, fill=BAR, outline=GLYPH, width=line)


def lock_glyph(draw, x, cy, u, colour):
    """The little padlock in the address pill."""
    w, h, line = 7 * u, 6 * u, max(1, round(1.2 * u))
    draw.rounded_rectangle((x, cy - h / 2 + 2.5 * u, x + w, cy + h / 2 + 2.5 * u),
                           radius=1.2 * u, fill=colour)
    draw.arc([(x + 1.5 * u, cy - h / 2 - 2.5 * u), (x + w - 1.5 * u, cy + h / 2 + u)],
             start=180, end=360, fill=colour, width=line)


def frame(picture: Image.Image, label: str) -> Image.Image:
    picture = picture.convert("RGB")
    width, height = picture.size

    # One unit is a thousandth of the picture's width, so the chrome keeps its
    # proportions whatever is being framed.
    u = width / 1100
    bar = round(60 * u)
    margin = round(52 * u)
    radius = 16 * u

    canvas = (width + 2 * margin, height + bar + 2 * margin)
    window = (margin, margin, margin + width, margin + bar + height)

    big = Image.new("RGBA", (canvas[0] * SS, canvas[1] * SS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    s = lambda v: v * SS  # noqa: E731 - a coordinate in the oversized canvas

    # Shadow first, as a blurred copy of the window shape sitting a little low.
    shadow = Image.new("L", big.size, 0)
    ImageDraw.Draw(shadow).rounded_rectangle(
        [s(window[0]), s(window[1] + 7 * u), s(window[2]), s(window[3] + 9 * u)],
        radius=s(radius), fill=95)
    shadow = shadow.filter(ImageFilter.GaussianBlur(s(13 * u)))
    big.paste(Image.new("RGBA", big.size, (15, 20, 28, 255)), (0, 0), shadow)

    # The window: white body, grey title bar, hairline between them.
    draw.rounded_rectangle([s(c) for c in window], radius=s(radius),
                           fill="#ffffff", outline=EDGE, width=max(1, round(s(1))))
    draw.rounded_rectangle([s(window[0]), s(window[1]),
                            s(window[2]), s(window[1] + bar + radius)],
                           radius=s(radius), fill=BAR)
    draw.rectangle([s(window[0]), s(window[1] + bar - 1), s(window[2]), s(window[1] + bar)],
                   fill=HAIRLINE)
    draw.rounded_rectangle([s(c) for c in window], radius=s(radius),
                           outline=EDGE, width=max(1, round(s(1))))

    cy = s(window[1] + bar / 2)

    # The three buttons.
    d = s(12 * u)
    x = s(window[0] + 22 * u)
    for colour in LIGHTS:
        draw.ellipse([x, cy - d / 2, x + d, cy + d / 2], fill=colour)
        x += s(20 * u)

    sidebar_glyph(draw, s(window[0] + 96 * u), cy, s(u))
    line_w = max(1, round(s(1.7 * u)))
    chevron(draw, s(window[0] + 146 * u), cy, s(5.5 * u), line_w, "left")
    chevron(draw, s(window[0] + 176 * u), cy, s(5.5 * u), line_w, "right")

    # The address pill, centred in the bar like Safari's.
    pill_w, pill_h = s(width * 0.33), s(28 * u)
    pill_x = s(window[0] + width / 2) - pill_w / 2
    draw.rounded_rectangle([pill_x, cy - pill_h / 2, pill_x + pill_w, cy + pill_h / 2],
                           radius=s(8 * u), fill=PILL)

    font = load_font(max(8, round(s(13 * u))))
    text_w = draw.textlength(label, font=font)
    group = s(7.5 * u) + s(6 * u) + text_w          # lock + gap + text
    lock_x = s(window[0] + width / 2) - group / 2
    lock_glyph(draw, lock_x, cy, s(u), PILL_TEXT)
    draw.text((lock_x + s(7.5 * u) + s(6 * u), cy), label,
              font=font, fill=PILL_TEXT, anchor="lm")

    share_glyph(draw, s(window[2] - 108 * u), cy, s(u))
    plus_glyph(draw, s(window[2] - 68 * u), cy, s(u))
    tabs_glyph(draw, s(window[2] - 45 * u), cy, s(u))

    out = big.resize(canvas, Image.LANCZOS)

    # The picture goes in last, at its own resolution, masked so that the two
    # bottom corners of the window round it off.
    corners = Image.new("L", canvas, 0)
    ImageDraw.Draw(corners).rounded_rectangle(list(window), radius=radius, fill=255)
    box = (margin, margin + bar)
    out.paste(picture, box, corners.crop((box[0], box[1], box[0] + width, box[1] + height)))
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--label", default="easy-map",
                        help="text in the address pill; not a URL")
    args = parser.parse_args(argv)

    picture = Image.open(args.source)
    out = frame(picture, args.label)
    args.target.parent.mkdir(parents=True, exist_ok=True)
    out.save(args.target, optimize=True)
    print(f"{args.source} {picture.size[0]}x{picture.size[1]}"
          f"  ->  {args.target} {out.size[0]}x{out.size[1]}"
          f"  ({args.target.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
