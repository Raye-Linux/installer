"""Setup on a PC with less than 2 GB of memory.

Measured 2026-12-17 on a 1 GB VM: the live session, Setup and the install
(18 min) work, and so do the first sign-in and Firefox once the system runs
in light mode. Calamares' own line said "At least 2 GiB is required" while
Next stayed on: Raye says what really happens instead.
"""
import pathlib
import re
import sys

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
    # Calamares allows 5 % less: a "2 GB" PC says 1.7 to 1.95 GiB
    ram = float(re.search(r"^\s+requiredRam: ([\d.]+)$", conf, re.M).group(1))
    assert 1.5 < ram * 0.95 < 1.7
    required = conf.split("required:", 1)[1]
    assert "- ram" not in required


def test_every_check_asks_for_the_same_disk():
    """A disk sold as 20 GB (18.6 GiB) is enough, everywhere or nowhere."""
    sys.path.insert(0, str(ROOT / "usr/lib/calamares/modules/rayedisk"))
    import rayedisk_core as core
    whole = core.RAYE_NEEDS + core.ESP_SIZE
    assert whole + 2 * core.MIB <= 20 * 1000 ** 3
    conf = (ROOT / "etc/calamares/modules/welcomeq.conf").read_text()
    assert int(re.search(r"^\s+requiredStorage: (\d+)$", conf, re.M).group(1)) * core.GIB == whole
    rust = (ROOT / "backend/crates/raye-installer-core/src/disk.rs").read_text()
    assert f"RAYE_MINIMUM: u64 = {core.RAYE_MINIMUM // core.GIB} * GIB;" in rust
    found = blocks()
    for lang in LANGS:
        assert re.search(r'^\s+diskBlockedSmall: "[^"]*\b20\b[^"]*\b40\b', found[lang], re.M), lang


def test_a_20_gb_disk_can_be_erased_and_a_16_gb_one_not():
    sys.path.insert(0, str(ROOT / "usr/lib/calamares/modules/rayedisk"))
    import rayedisk_core as core
    def blocked(size):
        disk = {"node": "/dev/sda", "id": "X", "size": size, "sector": 512, "table": "none",
                "first": 2048, "last": size // 512 - 34, "parts": [], "holders": [], "live": False}
        return core.report("efi", [disk])["disks"][0]["blocked"]
    assert blocked(20 * 1000 ** 3) == ""
    assert blocked(16 * 1000 ** 3) == "small"
