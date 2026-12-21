# SPDX-License-Identifier: GPL-3.0-or-later
"""Time zone labels, Calamares' sidebar notes and the Try Raye notice come
in all the languages Raye offers, and each reader picks the user's."""
import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
BRANDING = ROOT / "etc/calamares/branding/raye"
LANGS = ["en", "fr", "de", "es", "hu", "it", "pt_BR", "ru", "uk"]
HELPER = ROOT / "usr/libexec/raye-try-session"


def node(expression):
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    code = ""
    for name in ("CountryNames.js", "Countries.js"):
        text = (BRANDING / "components" / name).read_text(encoding="utf-8")
        code += re.sub(r"^\.(pragma|import).*$", "", text, flags=re.M)
    code += "\nvar Names = {names: names, zones: typeof zones === 'undefined' ? {} : zones}\n"
    out = subprocess.run(["node", "-"], input=f"{code}\nconsole.log(JSON.stringify({expression}))",
                         check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def test_every_zone_label_has_every_language():
    ids = node("[].concat.apply([], list.map(c => c.zones.filter(z => z.length > 1).map(z => z[0])))")
    tables = node("Names.zones")
    for lang in LANGS[2:]:
        assert not set(ids) - set(tables.get(lang, {})), lang
        assert all(tables[lang].values()), lang


def test_zone_labels_follow_the_language():
    label = "zoneLabel(ofZone('Europe/Moscow'), 'Europe/Moscow', '{}')"
    got = node("[" + ",".join(label.format(lang) for lang in ("en", "fr", "de", "ru", "ja")) + "]")
    assert got == ["Moscow", "Moscou", "Moskau", "Москва", "Moscow"]


def test_the_region_page_uses_that_reader():
    page = (BRANDING / "pages/Region.qml").read_text(encoding="utf-8")
    assert "Countries.zoneLabel(page.country, modelData[0], page.lang)" in page


def test_sidebar_notes():
    paths = sorted((ROOT / "etc/calamares/modules").glob("notesqml_*.conf"))
    assert paths
    for path in paths:
        said = re.findall(r'^\s*notes\[(\w+)\]:\s*"(.+)"$', path.read_text(encoding="utf-8"), re.M)
        assert sorted(code for code, _ in said) == sorted(LANGS[1:]), path.name


@pytest.mark.parametrize("locale,title", [
    ("en_US", "You're trying Raye Linux"), ("ja_JP", "You're trying Raye Linux"),
    ("fr_FR", "Vous essayez Raye Linux"), ("de_DE", "Sie probieren Raye Linux aus"),
    ("es_ES", "Estás probando Raye Linux"), ("hu_HU", "Ön a Raye Linuxot próbálja ki"),
    ("it_IT", "Stai provando Raye Linux"), ("pt_PT", "Você está experimentando o Raye Linux"),
    ("ru_RU", "Вы пробуете Raye Linux"), ("uk_UA", "Ви пробуєте Raye Linux")])
def test_the_try_notice_speaks_the_session_language(tmp_path, locale, title):
    fake = tmp_path / "notify-send"
    fake.write_text('#!/bin/sh\nprintf "%%s\\n" "$@" > "%s"\n' % (tmp_path / "said"))
    fake.chmod(0o755)
    env = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "HOME": str(tmp_path), "LANG": locale + ".UTF-8"}
    subprocess.run(["sh", str(HELPER), "notice"], env=env, check=True, timeout=30)
    assert title in (tmp_path / "said").read_text(encoding="utf-8").splitlines()


def test_the_try_note_entry_has_every_name():
    text = HELPER.read_text(encoding="utf-8")
    for code in LANGS[1:]:
        assert f"\nName[{code}]=" in text, code
