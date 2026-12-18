# SPDX-License-Identifier: GPL-3.0-or-later
"""The install slideshow's pictures: every one show.qml can ask for exists,
is a whole 960x540 JPEG of a sane weight, and each language has its own."""
import pathlib
import re

import pytest

BRANDING = pathlib.Path(__file__).parent.parent / "etc/calamares/branding/raye"
SHOW = (BRANDING / "show.qml").read_text()
SLIDES = BRANDING / "slides"
SIZE = (960, 540)
MIN_BYTES, MAX_BYTES = 10_000, 200_000


def code():
    return re.sub(r"^\s*//.*$", "", SHOW, flags=re.M)


def names():
    return sorted(re.findall(r'\{ name: "(\w+)", key: "\w+" \}', code()))


def languages():
    found = re.search(r"pictureLanguages: \[(.*?)\]", code())
    assert found, "show.qml does not say which languages have pictures"
    return sorted(re.findall(r'"(\w+)"', found.group(1)))


def paths():
    return [(lang, name, SLIDES / lang / f"{name}.jpg") for lang in languages() for name in names()]


def test_show_builds_the_path_these_tests_check():
    assert re.search(r'return "slides/" \+ dir \+ "/" \+ name \+ "\.jpg"', code()), (
        "show.qml builds the picture path differently: update this test with it"
    )
    assert len(names()) >= 4 and "en" in languages()


@pytest.mark.parametrize("lang,name,path", paths(), ids=lambda v: str(v) if isinstance(v, str) else "")
def test_the_picture_exists_and_is_the_size_of_its_frame(lang, name, path):
    assert path.is_file(), f"show.qml can ask for slides/{lang}/{name}.jpg and it is missing"
    data = path.read_bytes()
    assert data[:2] == b"\xff\xd8" and data[-2:] == b"\xff\xd9", f"{path.name}: not a whole JPEG"
    assert MIN_BYTES <= len(data) <= MAX_BYTES, f"{lang}/{name}.jpg weighs {len(data)} bytes"
    Image = pytest.importorskip("PIL.Image")
    with Image.open(path) as picture:
        picture.load()
        assert picture.size == SIZE, f"{lang}/{name}.jpg is {picture.size}, the frame is {SIZE}"
        assert picture.convert("L").getextrema()[1] - picture.convert("L").getextrema()[0] > 60, (
            f"{lang}/{name}.jpg is nearly one flat colour"
        )


def test_every_language_has_pictures_of_its_own():
    for name in names():
        files = [(SLIDES / lang / f"{name}.jpg").read_bytes() for lang in languages()]
        assert len(set(files)) == len(files), f"{name}: two languages share the same picture"


def test_no_stray_file_in_slides():
    have = sorted(str(p.relative_to(SLIDES)) for p in SLIDES.rglob("*") if p.is_file())
    want = sorted(f"{lang}/{name}.jpg" for lang, name, _ in paths())
    assert have == want, f"slides/ holds {have}, the slideshow uses {want}"
