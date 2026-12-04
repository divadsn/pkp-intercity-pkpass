#!/usr/bin/env python3
"""Regenerate the packaged pass images in ``pkp_pkpass/assets/icons/``.

Run from anywhere inside the repo::

    uv run python scripts/generate_icons.py

Images (all rendered on a large master canvas and downscaled with Lanczos so
the tiny 29 px variants stay crisp):

* ``icon.png`` / ``icon@2x.png`` / ``icon@3x.png`` — full-bleed **solid navy
  square** with the orange train glyph. Wallet applies its own rounded-corner
  mask to pass icons, and notifications render best on an opaque background —
  no circle, no transparent corners.
* ``logo.png`` / ``logo@2x.png`` / ``logo@3x.png`` — an ``iCCC`` wordmark in
  rounded strokes: a slanted orange ``i`` and ``C`` followed by two white
  ``C``s tucked behind it, the last one faded. Transparent background; Wallet
  scales the header logo to the available height, so the image is wide rather
  than square.

The web app's ``favicon.ico`` / ``favicon.png`` / ``apple-touch-icon.png`` in
``pkp_pkpass/web/static/`` are rendered from the same icon design, and the
README header ``docs/logo.png`` from the logo.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

# Brand palette (matches pass.json colors).
NAVY = (20, 36, 88, 255)
ORANGE = (242, 101, 42, 255)
WHITE = (255, 255, 255, 255)

# Master canvas — one large render downscaled to every @Nx size.
MASTER = 870  # = 29 * 30 = 58 * 15 = 87 * 10

OUT_DIR = Path(__file__).resolve().parents[1] / "pkp_pkpass" / "assets" / "icons"

STATIC_DIR = Path(__file__).resolve().parents[1] / "pkp_pkpass" / "web" / "static"

DOCS_DIR = Path(__file__).resolve().parents[1] / "docs"

# iCCC wordmark geometry, in units of the letter height (100), before the slant.
LOGO_H = 100
STROKE = 24
SLANT = 0.4  # horizontal shift per unit height
I_W = STROKE
C_X = 36  # left edge of the front C
C_W = 76
C_STEP = 42  # offset between neighbouring C's
C_RADIUS = 36  # outer corner radius
GAP = 6  # clear space around a letter lying on top of another
LOGO_MARGIN = 2  # transparent border around the mark
FADED = (255, 255, 255, 140)


def build_icon() -> Image.Image:
    """Solid navy square with an orange train-front glyph."""
    s = MASTER
    img = Image.new("RGBA", (s, s), NAVY)
    d = ImageDraw.Draw(img)

    # Train body: rounded-top rectangle, flat bottom.
    body = (0.22 * s, 0.14 * s, 0.78 * s, 0.66 * s)
    radius = int(0.20 * s)
    d.rounded_rectangle(body, radius=radius, fill=ORANGE)
    d.rectangle((body[0], 0.42 * s, body[2], body[3]), fill=ORANGE)  # square bottom

    # Windshield band.
    d.rounded_rectangle(
        (0.32 * s, 0.22 * s, 0.68 * s, 0.38 * s),
        radius=int(0.05 * s),
        fill=WHITE,
    )

    # Headlights.
    for cx in (0.34 * s, 0.66 * s):
        r = 0.045 * s
        d.ellipse((cx - r, 0.52 * s - r, cx + r, 0.52 * s + r), fill=WHITE)

    # Rail under the train.
    d.rounded_rectangle(
        (0.24 * s, 0.76 * s, 0.76 * s, 0.81 * s),
        radius=int(0.025 * s),
        fill=WHITE,
    )
    return img


def _c_mask(size: tuple[int, int], x: float, grow: float, scale: float) -> Image.Image:
    """A rounded-stroke C with its left edge at ``x``, thickened by ``grow``."""
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)

    def box(x0: float, y0: float, x1: float, y1: float) -> tuple[float, ...]:
        return tuple((v + LOGO_MARGIN) * scale for v in (x0, y0, x1, y1))

    cap = STROKE / 2
    end = x + C_W - cap  # centre of the round terminals
    d.rounded_rectangle(box(x - grow, -grow, x + C_W + C_RADIUS, LOGO_H + grow), radius=(C_RADIUS + grow) * scale, fill=255)
    inner = box(x + STROKE + grow, STROKE + grow, x + C_W + STROKE, LOGO_H - STROKE - grow)
    d.rounded_rectangle(inner, radius=max(0, C_RADIUS - STROKE - grow) * scale, fill=0)
    d.rectangle(box(end, -grow, x + C_W + C_RADIUS + 1, LOGO_H + grow), fill=0)
    for cy in (cap, LOGO_H - cap):
        d.ellipse(box(end - cap - grow, cy - cap - grow, end + cap + grow, cy + cap + grow), fill=255)
    return mask


def build_logo() -> Image.Image:
    """The ``iCCC`` wordmark on a transparent, tightly cropped wide canvas."""
    scale = MASTER / (LOGO_H + 2 * LOGO_MARGIN)
    width = C_X + 2 * C_STEP + C_W + SLANT * LOGO_H + 2 * LOGO_MARGIN
    size = (int(width * scale), MASTER)
    img = Image.new("RGBA", size, (0, 0, 0, 0))

    # Back to front, each letter first clearing a gap in the ones behind it.
    for index, color in ((2, FADED), (1, WHITE), (0, ORANGE)):
        x = C_X + index * C_STEP
        img.paste((0, 0, 0, 0), (0, 0), _c_mask(size, x, GAP, scale))
        img.paste(color, (0, 0), _c_mask(size, x, 0, scale))

    # The i: a round dot above a round-ended stem.
    d = ImageDraw.Draw(img)
    left, right = LOGO_MARGIN * scale, (LOGO_MARGIN + I_W) * scale
    for top, bottom in ((0, STROKE), (STROKE + 10, LOGO_H)):
        d.rounded_rectangle((left, (LOGO_MARGIN + top) * scale, right, (LOGO_MARGIN + bottom) * scale), I_W / 2 * scale, ORANGE)

    # Italic: tops lean right, the baseline stays put.
    baseline = (LOGO_MARGIN + LOGO_H) * scale
    return img.transform(size, Image.AFFINE, (1, SLANT, -SLANT * baseline, 0, 1, 0), resample=Image.BICUBIC)


def emit(img: Image.Image, prefix: str, base_wh: tuple[int, int]) -> None:
    """Write the @1x/@2x/@3x variants from one master render."""
    w0, h0 = base_wh
    for mult, suffix in ((1, ""), (2, "@2x"), (3, "@3x")):
        scaled = img.resize((w0 * mult, h0 * mult), Image.LANCZOS)
        path = OUT_DIR / f"{prefix}{suffix}.png"
        scaled.save(path, "PNG")
        print(f"wrote {path} ({w0 * mult}x{h0 * mult})")


def emit_web(icon: Image.Image) -> None:
    """Web app icons, rendered from the same design as the pass icon."""
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    targets = {"favicon.png": 32, "apple-touch-icon.png": 180}
    for name, size in targets.items():
        icon.resize((size, size), Image.LANCZOS).save(STATIC_DIR / name, "PNG")
        print(f"wrote {STATIC_DIR / name} ({size}x{size})")
    ico = STATIC_DIR / "favicon.ico"
    icon.resize((48, 48), Image.LANCZOS).save(ico, sizes=[(16, 16), (32, 32), (48, 48)])
    print(f"wrote {ico} (16/32/48)")


def emit_docs(logo: Image.Image) -> None:
    """README header: the logo on a rounded navy card, so its white letters
    stay visible on light backgrounds.
    """
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    mark = logo.resize((round(logo.width * 240 / logo.height), 240), Image.LANCZOS)
    card = Image.new("RGBA", (mark.width + 160, mark.height + 120), (0, 0, 0, 0))
    ImageDraw.Draw(card).rounded_rectangle((0, 0, card.width - 1, card.height - 1), radius=48, fill=NAVY)
    card.alpha_composite(mark, (80, 60))
    path = DOCS_DIR / "logo.png"
    card.save(path, "PNG")
    print(f"wrote {path} ({card.width}x{card.height})")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    icon = build_icon()
    emit(icon, "icon", (29, 29))
    emit_web(icon)

    logo = build_logo()
    w, h = logo.size
    base_w = max(1, round(w * 29 / h))  # natural aspect at 29 pt height
    emit(logo, "logo", (base_w, 29))
    emit_docs(logo)


if __name__ == "__main__":
    main()
