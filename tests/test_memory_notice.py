"""Setup on a PC with less than 2 GB of memory.

Measured 2026-12-17 on a 1 GB VM: the live session, Setup and the install
(18 min) work, and so do the first sign-in and Firefox once the system runs
in light mode. Calamares' own line said "At least 2 GiB is required" while
Next stayed on: Raye says what really happens instead.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
BRANDING = ROOT / "etc/calamares/branding/raye"
LANGS = ("en", "fr", "es", "de", "pt_BR", "it", "uk", "ru", "hu")


def blocks():
    text = (BRANDING / "strings.js").read_text()
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"^    (\w+): \{$", text, re.M)]
    return {name: text[a:b] for (a, name), (b, _) in zip(starts, starts[1:] + [(len(text), "")])}


def test_the_memory_line_is_in_every_language_and_names_2_gb():
    found = blocks()
    for lang in LANGS:
        m = re.search(r'^\s+lowMemory: "([^"]+)",$', found[lang], re.M)
        assert m, lang
        assert "2" in m.group(1), lang


def test_the_page_shows_raye_words_for_the_memory_check():
    qml = (BRANDING / "pages/Language.qml").read_text()
    assert 'required property string name' in qml
    assert 'name === "ram" ? S.t(page.lang, "lowMemory") : negatedText' in qml


def test_memory_stays_a_warning_not_a_stop():
    conf = (ROOT / "etc/calamares/modules/welcomeq.conf").read_text()
    assert re.search(r"^\s+requiredRam: 2\.0$", conf, re.M)
    required = conf.split("required:", 1)[1]
    assert "- ram" not in required
