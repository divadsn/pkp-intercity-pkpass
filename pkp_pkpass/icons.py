"""Pass bundle icons.

The default images ship pre-generated in ``pkp_pkpass/assets/icons/`` (see
``scripts/generate_icons.py``) in the project brand colors, navy ``#142458``
and orange ``#F2652A``:

* ``icon.*`` — a **full-bleed solid navy square** with the orange train
  glyph. Wallet masks pass icons to rounded corners itself, and opaque
  icons render best in notifications and on the lock screen. The web app
  favicon and apple-touch icon are rendered from the same design.
* ``logo.*`` — an ``iCCC`` wordmark in rounded strokes: a slanted orange
  ``i`` and ``C`` followed by two white ``C``s, the last one faded.
  Wallet scales the header logo to the available height, so the image is
  **not square** — the width follows the mark's natural aspect ratio.

All images sit in the bundle root:

* ``icon.png`` / ``icon@2x.png`` / ``icon@3x.png`` — notifications, the lock
  screen and email attachments (required for every pass), 29×29 / 58×58 /
  87×87 px,
* ``logo.png`` / ``logo@2x.png`` / ``logo@3x.png`` — the boarding-pass header
  image (no ``logoText`` is set, the mark stands alone), 29 px high at 1x (width per aspect). A
  single language-independent logo at the root is used, so no localized
  copies are needed.

To use custom images, place files named ``icon*.png`` or ``logo*.png`` in a
directory and point ``ICONS_DIR`` at it; files found there override the
packaged defaults per-file. Icons must be square; logos only need to share
one height across their @1x/@2x/@3x variants.
"""

from __future__ import annotations

from pathlib import Path

# icon.* — notifications, lock screen, email attachments (required).
ROOT_ICON_SPECS: list[tuple[str, int]] = [
    ("icon.png", 29),
    ("icon@2x.png", 58),
    ("icon@3x.png", 87),
]

# logo.* — boardingPass header image, shipped in the bundle root. Wallet
# scales it to the available header height, so the size is the HEIGHT; the
# width follows the wordmark's natural aspect ratio (see generate_icons.py).
LOGO_SPECS: list[tuple[str, int]] = [
    ("logo.png", 29),
    ("logo@2x.png", 58),
    ("logo@3x.png", 87),
]

# Packaged defaults, resolved relative to this file so CWD does not matter.
_DEFAULT_DIR = Path(__file__).resolve().parent / "assets" / "icons"


def _read_image(name: str, icons_dir: str | Path | None) -> bytes:
    """Read an image from the override dir when present, else the default."""
    if icons_dir:
        custom = Path(icons_dir) / name
        if custom.is_file():
            return custom.read_bytes()
    return (_DEFAULT_DIR / name).read_bytes()


def get_icons(icons_dir: str | Path | None = None) -> list[tuple[str, bytes]]:
    """Return [(bundle path, png bytes)] for all pass images (bundle root).

    Override files found in ``icons_dir`` (or the ``ICONS_DIR`` env) replace
    the packaged defaults per-file.
    """
    files: list[tuple[str, bytes]] = []
    for name, _size in ROOT_ICON_SPECS + LOGO_SPECS:
        files.append((name, _read_image(name, icons_dir)))
    return files
