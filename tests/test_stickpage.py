# SPDX-License-Identifier: GPL-3.0-or-later
"""raye-stick-page: the message on the text screen when Setup can't show it."""
import ast
import importlib.machinery
import importlib.util
import os
import pathlib
import re
import sys

import pytest

REPO = pathlib.Path(__file__).parent.parent
PAGE = REPO / "usr/libexec/raye-stick-page"
LANGUAGES = {"de": "de", "es": "es", "fr": "fr", "hu": "hu", "it": "it", "pt": "pt_BR", "ru": "ru", "uk": "uk"}


@pytest.fixture
def script(monkeypatch):
    monkeypatch.setattr(sys, "dont_write_bytecode", True)   # no cache folder among the programs
    loader = importlib.machinery.SourceFileLoader("raye_stick_page", str(PAGE))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("raye_stick_page", loader))
    loader.exec_module(module)
    return module


def translations(folder):
    unquote = lambda lines: "".join(ast.literal_eval(line) for line in lines.strip().split("\n"))
    text = (REPO / "po" / folder / "raye-setup.po").read_text()
    return {unquote(m[1]): unquote(m[2])
            for m in re.finditer(r'^msgid ((?:".*"\n)+)msgstr ((?:".*"\n)+)', text, re.M)}


def test_the_words_are_the_ones_setup_says(script):
    title, body, _ = script.WORDS["en"]
    strings = (REPO / "etc/calamares/branding/raye/strings.js").read_text()
    assert f'stickGoneTitle: "{title}"' in strings and f'stickGoneText: "{body}"' in strings
    assert set(script.WORDS) == {"en", *LANGUAGES}
    for language, folder in LANGUAGES.items():
        known = translations(folder)
        assert script.WORDS[language][:2] == (known[title], known[body]), language


def test_every_language_names_the_same_wait(script):
    assert all(str(script.WAIT) in texts[2] for texts in script.WORDS.values())


def test_the_font_has_every_letter(script):
    font = pathlib.Path(os.environ.get("RAYE_CONSOLEFONTS", "/usr/share/consolefonts")) / pathlib.Path(script.FONT).name
    if not font.is_file():
        pytest.skip("console-setup-linux is not installed")
    height, width, count, glyphs, letters = script.read_font(font)
    assert len(glyphs) == count * height * ((width + 7) // 8) and height == 32
    known = {letter for letter, _ in letters}
    for language, texts in script.WORDS.items():
        assert {c for text in texts for c in text if ord(c) not in known} == set(), language


@pytest.mark.parametrize("columns, rows", [(80, 25), (40, 15), (240, 67), (160, 50)])
def test_the_page_stays_on_the_screen(script, columns, rows):
    for texts in script.WORDS.values():
        shown = script.page(texts, columns, rows)
        lines = re.findall(r"\033\[(\d+);(\d+)H\033\[[01]m([^\033]*)", shown)
        assert " ".join(line for _, _, line in lines if line) == " ".join(texts)
        for row, column, line in lines:
            assert 1 <= int(row) <= rows and int(column) + len(line) - 1 <= columns


def test_the_language_is_setups_and_english_without_one(script, tmp_path):
    assert script.words(tmp_path) == script.WORDS["en"]
    for written, language in (("fr", "fr"), ("pt_BR", "pt"), ("xx", "en"), ("", "en")):
        (tmp_path / "stick-language").write_text(written)
        assert script.words(tmp_path) == script.WORDS[language]


def test_a_dead_watcher_does_not_stop_the_restart(script, tmp_path, monkeypatch):
    monkeypatch.setattr(script.time, "sleep", lambda seconds: None)
    kernel = tmp_path / "sysrq"
    script.restart(tmp_path, kernel)
    assert (tmp_path / "stick-restart").read_text() == "1" and kernel.read_text() == "b"


def test_a_text_screen_that_changes_under_the_page_is_drawn_again(script, monkeypatch):
    """The live system's kernel takes the text screen at its first letter: other size, other font."""
    written, sizes, loads = [], [(160, 50), (80, 25)], iter([OSError, True, True])

    def load_font(tty):
        result = next(loads)
        if result is OSError:
            raise OSError
        return result
    screen = script.Screen.__new__(script.Screen)
    monkeypatch.setattr(screen, "load_font", load_font, raising=False)
    monkeypatch.setattr(script.os, "write", lambda tty, text: written.append(text))
    monkeypatch.setattr(script.os, "get_terminal_size", lambda tty: sizes[-1])
    assert screen.clean(5, None) is None, "refused: tried again at the next round"
    assert screen.clean(5, None) == (80, 25)
    written.clear()
    assert screen.clean(5, (80, 25)) == (80, 25) and written == []
    sizes.pop()
    assert screen.clean(5, (80, 25)) == (160, 50) and written[-1] == b"\033[2J"
