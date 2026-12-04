"""Tests for pass image loading (root icons + root logos)."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image

from pkp_pkpass.icons import LOGO_SPECS, ROOT_ICON_SPECS, get_icons

PACKAGED_DIR = Path(__file__).resolve().parent.parent / "pkp_pkpass" / "assets" / "icons"


def test_packaged_defaults_exist():
    for name, size in ROOT_ICON_SPECS:
        path = PACKAGED_DIR / name
        assert path.is_file(), f"missing packaged default {name}"
        img = Image.open(path)
        assert img.size == (size, size)

    # Logos are wordmarks: height is fixed, width follows the aspect ratio.
    for name, height in LOGO_SPECS:
        path = PACKAGED_DIR / name
        assert path.is_file(), f"missing packaged default {name}"
        img = Image.open(path)
        assert img.size[1] == height


def test_packaged_icon_is_solid_square():
    """The pass icon is a full-bleed solid square — no circle, no transparent
    corners (Wallet rounds the corners itself; see generate_icons.py)."""
    img = Image.open(PACKAGED_DIR / "icon.png").convert("RGBA")
    assert img.size == (29, 29)
    # fully opaque everywhere, and the brand navy fills even the corners
    assert set(img.getchannel("A").tobytes()) == {255}
    for corner in ((0, 0), (28, 0), (0, 28), (28, 28)):
        assert img.getpixel(corner)[:3] == (20, 36, 88)


def test_packaged_logo_is_wide_wordmark():
    """The iCCC wordmark: wider than tall, transparent corners, consistent
    aspect across @1x/@2x/@3x, ink reaching both left and right edges."""
    sizes = {}
    for name, height in LOGO_SPECS:
        img = Image.open(PACKAGED_DIR / name).convert("RGBA")
        w, h = img.size
        assert h == height
        assert w > h, f"{name} should be a wide wordmark, got {w}x{h}"
        sizes[name] = w / h
    # identical aspect ratio at every scale
    assert len({round(r, 3) for r in sizes.values()}) == 1

    # rounded corners stay transparent, ink inside
    base = Image.open(PACKAGED_DIR / "logo.png").convert("RGBA")
    assert base.getpixel((0, 0))[3] == 0
    assert base.getbbox() is not None

    # ink spans the full logo width
    alpha = base.getchannel("A")
    alpha_cols = [x for x in range(base.width) if max(alpha.crop((x, 0, x + 1, base.height)).tobytes())]
    assert alpha_cols[0] <= 2 and alpha_cols[-1] >= base.width - 3


def test_get_icons_layout():
    icons = get_icons(None)
    names = [name for name, _ in icons]

    # everything sits in the bundle root — no nested/localized images
    assert names == [name for name, _ in ROOT_ICON_SPECS + LOGO_SPECS]
    assert not any("/" in n for n in names)

    # icons decode at the advertised square size; logos at the advertised height
    icon_sizes = dict(ROOT_ICON_SPECS)
    logo_heights = dict(LOGO_SPECS)
    for name, data in icons:
        w, h = Image.open(BytesIO(data)).size
        if name.startswith("icon"):
            assert (w, h) == (icon_sizes[name], icon_sizes[name])
        else:
            assert h == logo_heights[name]


def test_get_icons_per_file_override(tmp_path):
    # Custom files override per-file; everything else falls back to defaults.
    Image.new("RGBA", (29, 29), (255, 0, 0, 255)).save(tmp_path / "icon.png", "PNG")
    Image.new("RGBA", (29, 29), (0, 255, 0, 255)).save(tmp_path / "logo.png", "PNG")

    icons = dict(get_icons(tmp_path))
    assert Image.open(BytesIO(icons["icon.png"])).getpixel((14, 14)) == (255, 0, 0, 255)
    assert Image.open(BytesIO(icons["logo.png"])).getpixel((14, 14)) == (0, 255, 0, 255)
    assert icons["icon@2x.png"] == (PACKAGED_DIR / "icon@2x.png").read_bytes()
    assert icons["logo@3x.png"] == (PACKAGED_DIR / "logo@3x.png").read_bytes()


def test_get_icons_nonexistent_dir_falls_back(tmp_path):
    icons = get_icons(tmp_path / "does-not-exist")
    assert dict(icons)["icon.png"] == (PACKAGED_DIR / "icon.png").read_bytes()
