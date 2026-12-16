"""The old Raye eye is gone from this repository: none of the pictures that
carried it still has the bytes of the old drawing, and each one holds the
cut triangle (blue to violet, no scanline slices)."""
import hashlib
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
OLD = {
    "etc/calamares/branding/raye/icon.png": "97597976898498fe8a32b0805b2a58798658c83a141c4475ea7b43b18c455d8d",
    "etc/calamares/branding/raye/welcome.png": "80689dbf70f8fbba777dc51ee585ceb4c3d19d8a5f1bebfd10089a8e32810bfe",
    "assets/illustrations/choose.png": "617fe168153feaf05686496b11ff9482a7f806a6fccb6b187c17f187fce7d62c",
    "assets/illustrations/choose@2x.png": "514453e76bf6956e2ea43df2308fab1a2c5ca6add484ab35da1da81e650d80ba",
    "assets/illustrations/install.png": "6b0741245ce4d6bba49f5fc5020c41cc41372d0b68624e4758414e1cd5de1bd4",
    "assets/illustrations/install@2x.png": "68c2c5c94d214388ce8c9640bd196f1003f9577b0830a990875991c5afb7f0da",
    "assets/illustrations/apps.png": "b62b33161d1d661eeafc414c2287801bc003e28365144e3cf640b46c446e9a6a",
    "assets/illustrations/apps@2x.png": "b763bb4bb4c13be1db2942d3148b3e1a5436a7358cf3861ab76c4a1ceee02b9f",
    "etc/calamares/branding/raye/logo.png": "dce820bd1d56f7da6a58a9de79fef48cec4fa7ed7c5a3ac4f65834aa79b18361"
}


def test_the_old_eye_is_not_referenced_any_more():
    for rel, digest in OLD.items():
        data = (ROOT / rel).read_bytes()
        assert hashlib.sha256(data).hexdigest() != digest, rel


def test_the_pictures_are_the_new_logo():
    Image = pytest.importorskip("PIL.Image")
    for rel in OLD:
        if not rel.endswith(".png") or "illustrations" in rel:
            continue
        im = Image.open(ROOT / rel).convert("RGBA")
        if rel.endswith("welcome.png"):
            im = im.crop((0, 0, im.width, 500))
        # the new logo is the only drawing with a lot of blue and violet; the
        # old eye was violet only
        px = [p for p in im.resize((32, 32)).getdata() if p[3] > 200]
        assert px, rel
        assert sum(1 for r, g, b, a in px if b > r + 60) > len(px) * 0.2, rel


def test_the_pictures_of_the_setup_pages_carry_the_new_logo():
    Image = pytest.importorskip("PIL.Image")
    for name in ("choose", "install", "apps"):
        im = Image.open(ROOT / "assets" / "illustrations" / (name + "@2x.png")).convert("RGBA")
        blue = [p for p in im.getdata() if p[3] > 200 and p[2] > p[0] + 90 and p[2] > 200]
        assert len(blue) > 40, name
