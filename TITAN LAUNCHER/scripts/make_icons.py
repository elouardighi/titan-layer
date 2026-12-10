"""Generate the Titan Launcher icon set from code (no external assets)."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
BUILD = ROOT / "build"

S = 2048  # supersampled canvas
GOLD_TOP = (255, 226, 150)
GOLD_BOTTOM = (232, 146, 52)
CYAN = (94, 234, 207)


def vertical_gradient(size: int, top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        t = y / max(1, size - 1)
        # ease so the dark base falls off faster
        t = t ** 0.85
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(size):
            px[x, y] = color
    return img


def radial_glow(size: int, color: tuple[int, int, int], alpha: int) -> Image.Image:
    layer = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(layer)
    steps = 48
    for i in range(steps, 0, -1):
        r = int(size * 0.5 * i / steps)
        a = int(alpha * (1 - i / steps) ** 2.1)
        d.ellipse(
            (size // 2 - r, size // 2 - r, size // 2 + r, size // 2 + r),
            fill=a,
        )
    glow = Image.new("RGBA", (size, size), color + (0,))
    glow.putalpha(layer.filter(ImageFilter.GaussianBlur(size // 24)))
    return glow


def shape_mask(draw_fn) -> Image.Image:
    mask = Image.new("L", (S, S), 0)
    draw_fn(ImageDraw.Draw(mask))
    return mask


def gradient_layer(mask: Image.Image, top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    grad = vertical_gradient(S, top, bottom).convert("RGBA")
    grad.putalpha(mask)
    return grad


def build() -> Image.Image:
    base = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # rounded-square background
    pad = int(S * 0.045)
    radius = int(S * 0.235)
    bg_mask = shape_mask(lambda d: d.rounded_rectangle((pad, pad, S - pad, S - pad), radius=radius, fill=255))
    bg = gradient_layer(bg_mask, (18, 20, 30), (6, 7, 11))
    base.alpha_composite(bg)

    # warm glow behind the mark
    glow = radial_glow(int(S * 0.92), (255, 172, 74), 120)
    glow = glow.resize((int(S * 0.92), int(S * 0.92)))
    base.alpha_composite(glow, (int(S * 0.04), int(-S * 0.18)))

    # subtle diagonal sheen
    sheen = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheen)
    sd.polygon([(0, 0), (S * 0.62, 0), (S * 0.18, S), (0, S)], fill=(255, 255, 255, 7))
    sheen.putalpha(Image.composite(sheen.getchannel("A"), Image.new("L", (S, S), 0), bg_mask))
    base.alpha_composite(sheen)

    # hexagon ring
    cx, cy = S / 2, S / 2 + S * 0.012
    rx, ry = S * 0.315, S * 0.352
    pts = []
    for i in range(6):
        a = math.radians(90 + i * 60)
        pts.append((cx + rx * math.cos(a), cy - ry * math.sin(a)))
    ring_mask = Image.new("L", (S, S), 0)
    rd = ImageDraw.Draw(ring_mask)
    rd.polygon(pts, fill=255)
    inner_pts = [(cx + (x - cx) * 0.905, cy + (y - cy) * 0.905) for x, y in pts]
    rd.polygon(inner_pts, fill=0)
    ring = gradient_layer(ring_mask, (255, 219, 139), (219, 137, 52))
    base.alpha_composite(ring)

    # outer 1px hairline
    hair = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hair)
    hd.rounded_rectangle(
        (pad + 10, pad + 10, S - pad - 10, S - pad - 10),
        radius=radius - 8,
        outline=(255, 210, 140, 46),
        width=max(2, int(S * 0.0022)),
    )
    base.alpha_composite(hair)

    # T monogram: bar, stem, plinth
    def t_mask(d: ImageDraw.ImageDraw) -> None:
        bw = int(S * 0.335)
        bh = int(S * 0.072)
        x0 = int(cx - bw / 2)
        y0 = int(cy - S * 0.108)
        d.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), radius=int(S * 0.028), fill=255)

        sw = int(S * 0.086)
        sx = int(cx - sw / 2)
        sy = y0 + bh - int(S * 0.006)
        d.rounded_rectangle((sx, sy, sx + sw, int(cy + S * 0.145)), radius=int(S * 0.02), fill=255)

        pw = int(S * 0.185)
        px0 = int(cx - pw / 2)
        py = int(cy + S * 0.145)
        d.rounded_rectangle((px0, py, px0 + pw, py + int(S * 0.05)), radius=int(S * 0.018), fill=255)

    t_layer = gradient_layer(shape_mask(t_mask), GOLD_TOP, GOLD_BOTTOM)
    base.alpha_composite(t_layer)

    # inner highlight on the bar
    hl = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    hd2 = ImageDraw.Draw(hl)
    bw = int(S * 0.335)
    x0 = int(cx - bw / 2)
    y0 = int(cy - S * 0.108)
    hd2.rounded_rectangle(
        (x0 + 12, y0 + 10, x0 + bw - 12, y0 + int(S * 0.026)),
        radius=int(S * 0.014),
        fill=(255, 255, 255, 70),
    )
    hl.putalpha(Image.composite(hl.getchannel("A"), Image.new("L", (S, S), 0), shape_mask(t_mask)))
    base.alpha_composite(hl)

    # accent diamond above the monogram
    diamond = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    dd = ImageDraw.Draw(diamond)
    dsz = S * 0.026
    dy = cy - S * 0.192
    dd.polygon(
        [(cx, dy - dsz), (cx + dsz, dy), (cx, dy + dsz), (cx - dsz, dy)],
        fill=CYAN + (235,),
    )
    base.alpha_composite(diamond.filter(ImageFilter.GaussianBlur(2)))

    # soft drop shadow inside the tile edge
    inner = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    idr = ImageDraw.Draw(inner)
    idr.rounded_rectangle(
        (pad, pad, S - pad, S - pad),
        radius=radius,
        outline=(0, 0, 0, 110),
        width=int(S * 0.012),
    )
    inner = inner.filter(ImageFilter.GaussianBlur(int(S * 0.012)))
    inner.putalpha(Image.composite(inner.getchannel("A"), Image.new("L", (S, S), 0), bg_mask))
    base.alpha_composite(inner)

    return base


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    BUILD.mkdir(parents=True, exist_ok=True)
    master = build()
    master.resize((1024, 1024), Image.LANCZOS).save(ASSETS / "icon.png")
    master.resize((512, 512), Image.LANCZOS).save(ASSETS / "icon-512.png")

    sizes = [256, 128, 64, 48, 32, 24, 16]
    frames = [master.resize((s, s), Image.LANCZOS) for s in sizes]
    frames[0].save(
        ASSETS / "icon.ico",
        format="ICO",
        sizes=[(s, s) for s in sizes],
        append_images=frames[1:],
    )
    frames[0].save(BUILD / "icon.ico", format="ICO", sizes=[(s, s) for s in sizes], append_images=frames[1:])
    # small mark for the titlebar / tray
    master.resize((128, 128), Image.LANCZOS).save(ASSETS / "tray.png")
    print("wrote", ASSETS / "icon.ico", ASSETS / "icon.png")


if __name__ == "__main__":
    main()
