"""Generate the original ShelterLink vault-door icon (PNG + multi-size ICO).

The mark is original art: a cog-edged round vault door with a lightning-bolt
and signal-arc motif in phosphor green on black. It does not copy any
third-party game logo, mascot, or trademark.
"""

from __future__ import annotations

import math
import struct
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
SIZES = (16, 24, 32, 48, 64, 128, 256)

BG = (5, 10, 5, 255)
GREEN = (124, 255, 107, 255)
GREEN_DIM = (63, 175, 56, 255)
GREEN_BRIGHT = (200, 255, 176, 255)
GREEN_DEEP = (18, 48, 18, 255)
DOOR = (10, 28, 12, 255)
INK = (4, 12, 4, 255)


def _scale(size: int, value: float) -> float:
    return value * size / 256.0


def _ellipse(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, **kwargs) -> None:
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), **kwargs)


def _tooth_polygon(cx: float, cy: float, inner: float, outer: float, angle: float, half_width: float) -> list[tuple[float, float]]:
    nx, ny = math.cos(angle), math.sin(angle)
    tx, ty = -ny, nx
    return [
        (cx + nx * inner + tx * half_width, cy + ny * inner + ty * half_width),
        (cx + nx * outer + tx * half_width * 0.72, cy + ny * outer + ty * half_width * 0.72),
        (cx + nx * outer - tx * half_width * 0.72, cy + ny * outer - ty * half_width * 0.72),
        (cx + nx * inner - tx * half_width, cy + ny * inner - ty * half_width),
    ]


def _bolt_polygon(cx: float, cy: float, size: int) -> list[tuple[float, float]]:
    if size <= 24:
        pts = [
            (-16, -70),
            (34, -70),
            (8, -6),
            (42, -6),
            (-24, 72),
            (4, 10),
            (-34, 10),
        ]
    else:
        pts = [
            (-10, -62),
            (28, -62),
            (6, -8),
            (34, -8),
            (-18, 64),
            (2, 8),
            (-28, 8),
        ]
    return [(cx + _scale(size, x), cy + _scale(size, y)) for x, y in pts]


def draw_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), BG)
    overlay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    cx = cy = size / 2.0
    teeth = 12 if size >= 32 else 8
    tooth_inner = _scale(size, 96)
    tooth_outer = _scale(size, 122)
    half_w = _scale(size, 11 if size >= 32 else 13)

    if size >= 24:
        glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        glow_draw = ImageDraw.Draw(glow)
        _ellipse(glow_draw, cx, cy, _scale(size, 124), fill=(124, 255, 107, 70 if size >= 32 else 40))
        blur = max(1, int(_scale(size, 10)))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=blur))
        img = Image.alpha_composite(img, glow)

    for i in range(teeth):
        angle = (2 * math.pi * i / teeth) - math.pi / 2
        draw.polygon(_tooth_polygon(cx, cy, tooth_inner, tooth_outer, angle, half_w), fill=GREEN_DIM)
        draw.polygon(
            _tooth_polygon(cx, cy, tooth_inner + _scale(size, 2), tooth_outer - _scale(size, 3), angle, half_w * 0.55),
            fill=GREEN,
        )

    _ellipse(draw, cx, cy, _scale(size, 100), fill=GREEN_DIM)
    _ellipse(draw, cx, cy, _scale(size, 94), fill=DOOR)
    _ellipse(draw, cx, cy, _scale(size, 86), outline=GREEN, width=max(1, int(_scale(size, 4))))
    _ellipse(draw, cx, cy, _scale(size, 74), outline=GREEN_DIM, width=max(1, int(_scale(size, 3))))
    _ellipse(draw, cx, cy, _scale(size, 62), fill=GREEN_DEEP)
    _ellipse(draw, cx, cy, _scale(size, 56), fill=INK)

    if size >= 32:
        rivet_r = max(1.2, _scale(size, 4.2))
        for i in range(8):
            angle = (2 * math.pi * i / 8) + math.pi / 8
            rx = cx + math.cos(angle) * _scale(size, 80)
            ry = cy + math.sin(angle) * _scale(size, 80)
            _ellipse(draw, rx, ry, rivet_r + _scale(size, 1.2), fill=GREEN_DIM)
            _ellipse(draw, rx, ry, rivet_r, fill=GREEN_BRIGHT)

    if size >= 24:
        for radius, start, end, width in (
            (46, -50, 50, 3.2),
            (36, -42, 42, 2.8),
            (26, -34, 34, 2.4),
        ):
            box = [
                cx + _scale(size, 8) - _scale(size, radius),
                cy - _scale(size, radius),
                cx + _scale(size, 8) + _scale(size, radius),
                cy + _scale(size, radius),
            ]
            draw.arc(box, start=start, end=end, fill=GREEN_DIM, width=max(1, int(_scale(size, width))))

    bolt = _bolt_polygon(cx - _scale(size, 4), cy, size)
    if size >= 32:
        glow_bolt = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        ImageDraw.Draw(glow_bolt).polygon(bolt, fill=(124, 255, 107, 160))
        glow_bolt = glow_bolt.filter(ImageFilter.GaussianBlur(radius=max(1, int(_scale(size, 5)))))
        overlay = Image.alpha_composite(overlay, glow_bolt)
        draw = ImageDraw.Draw(overlay)
    draw.polygon(bolt, fill=GREEN_BRIGHT)
    if size >= 32:
        inset = [
            (cx + (x - cx) * 0.72, cy + (y - cy) * 0.72)
            for x, y in bolt
        ]
        draw.polygon(inset, fill=GREEN)

    if size >= 48:
        scan = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        scan_draw = ImageDraw.Draw(scan)
        step = max(2, int(_scale(size, 4)))
        for y in range(0, size, step):
            scan_draw.line((0, y, size, y), fill=(0, 0, 0, 38))
        overlay = Image.alpha_composite(overlay, scan)

    img = Image.alpha_composite(img, overlay)
    return img


def write_svg(path: Path) -> None:
    path.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" role="img" aria-label="ShelterLink vault door">
  <rect width="256" height="256" fill="#050A05"/>
  <circle cx="128" cy="128" r="124" fill="#7CFF6B" opacity="0.18"/>
  <g fill="#3FAF38">
    <rect x="117" y="6" width="22" height="28" rx="3"/>
    <rect x="117" y="222" width="22" height="28" rx="3"/>
    <rect x="6" y="117" width="28" height="22" rx="3"/>
    <rect x="222" y="117" width="28" height="22" rx="3"/>
    <rect x="196" y="28" width="22" height="26" rx="3" transform="rotate(30 207 41)"/>
    <rect x="38" y="28" width="22" height="26" rx="3" transform="rotate(-30 49 41)"/>
    <rect x="196" y="202" width="22" height="26" rx="3" transform="rotate(-30 207 215)"/>
    <rect x="38" y="202" width="22" height="26" rx="3" transform="rotate(30 49 215)"/>
    <rect x="214" y="78" width="26" height="22" rx="3" transform="rotate(60 227 89)"/>
    <rect x="16" y="78" width="26" height="22" rx="3" transform="rotate(-60 29 89)"/>
    <rect x="214" y="156" width="26" height="22" rx="3" transform="rotate(-60 227 167)"/>
    <rect x="16" y="156" width="26" height="22" rx="3" transform="rotate(60 29 167)"/>
  </g>
  <circle cx="128" cy="128" r="100" fill="#3FAF38"/>
  <circle cx="128" cy="128" r="94" fill="#0A1C0C"/>
  <circle cx="128" cy="128" r="86" fill="none" stroke="#7CFF6B" stroke-width="4"/>
  <circle cx="128" cy="128" r="74" fill="none" stroke="#3FAF38" stroke-width="3"/>
  <circle cx="128" cy="128" r="62" fill="#123012"/>
  <circle cx="128" cy="128" r="56" fill="#040C04"/>
  <g fill="#C8FFB0">
    <circle cx="198" cy="157" r="4"/>
    <circle cx="157" cy="198" r="4"/>
    <circle cx="99" cy="198" r="4"/>
    <circle cx="58" cy="157" r="4"/>
    <circle cx="58" cy="99" r="4"/>
    <circle cx="99" cy="58" r="4"/>
    <circle cx="157" cy="58" r="4"/>
    <circle cx="198" cy="99" r="4"/>
  </g>
  <path d="M136 82 A46 46 0 0 1 136 174" fill="none" stroke="#3FAF38" stroke-width="3"/>
  <path d="M136 92 A36 36 0 0 1 136 164" fill="none" stroke="#3FAF38" stroke-width="3"/>
  <path d="M136 102 A26 26 0 0 1 136 154" fill="none" stroke="#3FAF38" stroke-width="2.5"/>
  <polygon fill="#C8FFB0" points="114,66 152,66 130,120 158,120 106,192 126,136 96,136"/>
</svg>
""",
        encoding="utf-8",
    )


def _png_bytes(image: Image.Image) -> bytes:
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def write_ico(path: Path, images: dict[int, Image.Image]) -> None:
    """Write a Vista-style ICO with PNG-compressed frames for every size."""
    entries = []
    blobs = []
    offset = 6 + 16 * len(SIZES)
    for size in SIZES:
        blob = _png_bytes(images[size])
        width = 0 if size >= 256 else size
        height = 0 if size >= 256 else size
        entries.append(struct.pack("<BBBBHHII", width, height, 0, 0, 1, 32, len(blob), offset))
        blobs.append(blob)
        offset += len(blob)
    header = struct.pack("<HHH", 0, 1, len(SIZES))
    path.write_bytes(header + b"".join(entries) + b"".join(blobs))


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    images = {size: draw_icon(size) for size in SIZES}
    preview = images[256]
    preview.save(ASSETS / "shelterlink.png", format="PNG")
    write_ico(ASSETS / "shelterlink.ico", images)
    write_svg(ASSETS / "shelterlink.svg")
    print(f"Wrote {ASSETS / 'shelterlink.ico'} and previews")


if __name__ == "__main__":
    main()
