# SPDX-License-Identifier: GPL-3.0-or-later
"""Every dictionary of the installer speaks every offered language.

JavaScript, the module's QML words, the Python jobs and the .desktop files:
each has English and the eight translations, and each language every key English has.
"""
import ast
import json
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
LANGS = ["en", "de", "es", "fr", "hu", "it", "pt_BR", "ru", "uk"]
BRANDING = ROOT / "etc/calamares/branding/raye"
MODULES = ROOT / "usr/lib/calamares/modules"
PLACE = re.compile(r"%\d|%s|\{[a-z_]+\}")


def check(table, where, languages=LANGS):
    assert not set(languages) - set(table), f"{where}: no {sorted(set(languages) - set(table))}"
    english = table.get("en")
    for lang in languages:
        words = table[lang]
        if not isinstance(english, dict):
            assert words, f"{where} {lang} is empty"
            continue
        assert not set(english) - set(words), f"{where} {lang}: no {sorted(set(english) - set(words))}"
        for key, value in english.items():
            assert words[key], f"{where} {lang}.{key} is empty"
            assert sorted(PLACE.findall(words[key])) == sorted(PLACE.findall(value)), f"{where} {lang}.{key}"


def javascript(path, expression):
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    code = path.read_text(encoding="utf-8")
    code = re.sub(r"^\.(pragma|import).*$", "", code, flags=re.M)
    out = subprocess.run(["node", "-"], input=f"{code}\nconsole.log(JSON.stringify({expression}))",
                         check=True, capture_output=True, text=True).stdout
    return json.loads(out)


@pytest.mark.parametrize("path,name", [(BRANDING / "strings.js", "words"),
                                       (ROOT / "app/firstrun/qml/words.js", "words"),
                                       (ROOT / "app/firstrun/qml/words.js", "welcomeWords")])
def test_javascript_words(path, name):
    check(javascript(path, name), f"{path.name} {name}")


def test_setup_registers_every_language():
    found = javascript(BRANDING / "strings.js",
                       "{languages: languages, offered: offeredLanguages}")
    assert sorted(found["languages"]) == sorted(LANGS)
    for label in ("English", "French", "German", "Spanish", "Portuguese (Brazil)", "Italian (Italy)",
                  "Hungarian", "Hungarian (Hungary)", "Russian", "Russian (Russia)", "Ukrainian"):
        assert label in found["offered"], label


def test_country_names():
    # English and French names are in Countries.js
    names = javascript(BRANDING / "components/CountryNames.js", "names")
    others = [lang for lang in LANGS if lang not in ("en", "fr")]
    assert not set(others) - set(names), sorted(set(others) - set(names))
    codes = set().union(*names.values())
    for lang in others:
        assert not codes - set(names[lang]), f"{lang}: no {sorted(codes - set(names[lang]))}"


def test_module_words():
    theme = (ROOT / "qml/org/raye/setup/Theme.qml").read_text(encoding="utf-8")
    body = re.search(r"property var _words: \((\{.*?\n    \})\)\n", theme, re.S).group(1)
    body = re.sub(r"^\s*//.*\n", "", body, flags=re.M)
    body = re.sub(r"^(\s+)([A-Za-z_]+):", r'\1"\2":', body, flags=re.M)
    check(json.loads(body), "Theme.qml")
    chooser = re.search(r"property string language: \(\{(.*?)\}\)", theme).group(1)
    assert sorted(re.findall(r'"(\w+)"', chooser) + ["en"]) == sorted(LANGS)


def python_tables(path):
    """Every language table of a module: what is assigned to a name, and any
    dictionary written with both "en" and "fr" inside another one."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    values = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        target = node.targets[0]
        try:
            code = compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec")
            if isinstance(target, ast.Name):
                exec(code, {}, values) if target.id != "FOLDERS" else exec(code, dict(values), values)
            elif isinstance(target, ast.Subscript) and target.value.id in values:
                exec(code, {}, values)
        except (NameError, AttributeError, TypeError):
            continue

    def walk(name, value):
        if not isinstance(value, dict):
            return
        if "en" in value and "fr" in value:
            yield name, value
            return
        for key, inner in value.items():
            yield from walk(f"{name}.{key}", inner)

    for name, value in values.items():
        yield from walk(name, value)


def test_python_words():
    seen = []
    for path in sorted(MODULES.rglob("*.py")):
        for name, table in python_tables(path):
            where = f"{path.relative_to(MODULES)} {name}"
            seen.append(where)
            check(table, where)
    assert len(seen) >= 8, seen


@pytest.mark.parametrize("path", sorted(str(p.relative_to(ROOT)) for p in ROOT.glob("**/*.desktop")
                                        if "debian" not in p.parts))
def test_desktop_entries(path):
    text = (ROOT / path).read_text(encoding="utf-8")
    for key in re.findall(r"^(Name|GenericName|Comment)=", text, re.M):
        missing = [lang for lang in LANGS[1:] if not re.search(rf"^{key}\[{lang}\]=.+", text, re.M)]
        assert not missing, f"{path}: {key} has no {missing}"
