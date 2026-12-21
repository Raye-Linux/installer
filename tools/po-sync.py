#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Translators' files for the words of Raye Setup and of the first-run welcome.

The installer keeps its words in JavaScript dictionaries (one block per
language), which are no format for translators. This tool turns them into
gettext catalogues and back:

    tools/po-sync.py export    JavaScript -> po/<lang>/<catalogue>.po
    tools/po-sync.py import    po/<lang>/<catalogue>.po -> JavaScript

Catalogues:
    raye-setup       etc/calamares/branding/raye/strings.js   words
    raye-first-run   app/firstrun/qml/words.js                words, welcomeWords

Each message has msgctxt "<dictionary>:<key>" and the English text as msgid.
An empty msgstr means "not translated yet": the screens then show English.
`export` keeps what the JavaScript already says; `import` writes back only
non-empty msgstr, a language the JavaScript does not carry yet is
reported and skipped: registering a language is a product decision. Run it from the repository root.
"""
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LANGS = ["de", "es", "fr", "hu", "it", "pt_BR", "ru", "uk"]
CATALOGUES = {
    "raye-setup": ("etc/calamares/branding/raye/strings.js", ["words"]),
    "raye-first-run": ("app/firstrun/qml/words.js", ["words", "welcomeWords"]),
}
PLURAL = {"hu": "nplurals=2; plural=(n != 1);", "de": "nplurals=2; plural=(n != 1);", "es": "nplurals=2; plural=(n != 1);",
          "it": "nplurals=2; plural=(n != 1);", "fr": "nplurals=2; plural=(n > 1);", "pt_BR": "nplurals=2; plural=(n > 1);",
          "ru": "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<12 || n%100>14) ? 1 : 2);",
          "uk": "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<12 || n%100>14) ? 1 : 2);"}


def read_dicts(path, names):
    code = (ROOT / path).read_text(encoding="utf-8").replace(".pragma library", "")
    script = code + "\nconsole.log(JSON.stringify({" + ",".join(f"{n}:{n}" for n in names) + "}))"
    out = subprocess.run(["node", "-"], input=script, check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def quote(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def parse_po(text):
    found = {}
    for block in text.split("\n\n"):
        ctx = re.search(r'^msgctxt ((?:".*"\n?)+)', block, re.M)
        mid = re.search(r'^msgid ((?:".*"\n?)+)', block, re.M)
        mstr = re.search(r'^msgstr ((?:".*"\n?)+)', block, re.M)
        if not (ctx and mid and mstr):
            continue
        unq = lambda m: json.loads('"' + "".join(re.findall(r'^"(.*)"$', m.group(1), re.M)) + '"')
        found[unq(ctx)] = (unq(mid), unq(mstr))
    return found


def comments(text):
    """The translators' own "# ..." lines of each message, by msgctxt."""
    found = {}
    for block in text.split("\n\n"):
        ctx = re.search(r'^msgctxt "(.*)"$', block, re.M)
        if ctx:
            found[ctx.group(1)] = "".join(li + "\n" for li in block.splitlines() if li == "#" or li.startswith("# "))
    return found


def export():
    for name, (path, dicts) in CATALOGUES.items():
        data = read_dicts(path, dicts)
        for lang in LANGS:
            out = ROOT / "po" / lang / f"{name}.po"
            old = parse_po(out.read_text(encoding="utf-8")) if out.exists() else {}
            notes = comments(out.read_text(encoding="utf-8")) if out.exists() else {}
            head = ('# %s translation of %s.\n# This file is distributed under the same license as the Raye packages.\n'
                    'msgid ""\nmsgstr ""\n"Project-Id-Version: %s\\n"\n"Language: %s\\n"\n"MIME-Version: 1.0\\n"\n'
                    '"Content-Type: text/plain; charset=UTF-8\\n"\n"Content-Transfer-Encoding: 8bit\\n"\n"Plural-Forms: %s\\n"\n'
                    % (lang, name, name, lang, PLURAL[lang]))
            blocks = [head]
            for d in dicts:
                english = data[d]["en"]
                have = data[d].get(lang, {})
                for key, source in english.items():
                    ctx = f"{d}:{key}"
                    translated = have.get(key, "")
                    if translated == source and lang != "en":
                        translated = ""  # the JavaScript falls back to English: not translated
                    translated = translated or old.get(ctx, ("", ""))[1]
                    blocks.append(notes.get(ctx, "") + f"#. {key}\nmsgctxt {quote(ctx)}\nmsgid {quote(source)}\nmsgstr {quote(translated)}\n")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text("\n".join(blocks), encoding="utf-8")
            done = sum(1 for b in blocks[1:] if not b.rstrip().endswith('msgstr ""'))
            print(f"{out.relative_to(ROOT)}: {done}/{len(blocks) - 1} translated")


def block_span(text, lang, dict_start, dict_end):
    start = re.compile(rf"^    {lang}: \{{$", re.M).search(text, dict_start, dict_end)
    if not start:
        return None
    end = re.compile(r"^    \},?$", re.M).search(text, start.end())
    return start.end(), end.start()


def import_():
    for name, (path, dicts) in CATALOGUES.items():
        file = ROOT / path
        text = file.read_text(encoding="utf-8")
        data = read_dicts(path, dicts)
        for lang in LANGS:
            po = ROOT / "po" / lang / f"{name}.po"
            if not po.exists():
                continue
            messages = parse_po(po.read_text(encoding="utf-8"))
            for d in dicts:
                dict_at = re.search(rf"^var {d} = \{{$", text, re.M).end()
                dict_end = re.compile(r"^\};?$", re.M).search(text, dict_at).start()
                english = data[d]["en"]
                current = data[d].get(lang, {})
                wanted = {k: messages[f"{d}:{k}"][1] for k in english
                          if messages.get(f"{d}:{k}", ("", ""))[1] and messages[f"{d}:{k}"][1] != current.get(k)}
                if not wanted:
                    continue
                span = block_span(text, lang, dict_at, dict_end)
                if span is None:
                    print(f"{po.relative_to(ROOT)}: {lang} is not a language of {path} yet, "
                          "register it (languages list and tests) before importing", file=sys.stderr)
                    continue
                body = text[span[0]:span[1]]
                for key, value in wanted.items():
                    line = re.compile(rf'^(\s+){re.escape(key)}: "(?:[^"\\]|\\.)*"(,?)$', re.M)
                    if line.search(body):
                        body = line.sub(lambda m: f"{m.group(1)}{key}: {quote(value)}{m.group(2)}", body, count=1)
                    else:
                        body = body.rstrip("\n")
                        if body and not body.endswith((",", "{")):
                            body += ","
                        body += f"\n        {key}: {quote(value)},\n"
                body = re.sub(r",\s*$", "", body) + "\n"  # no comma before the closing brace
                text = text[:span[0]] + body + text[span[1]:]
        file.write_text(text, encoding="utf-8")
        print(f"{path}: written")


if __name__ == "__main__" and len(sys.argv) == 2 and sys.argv[1] in ("export", "import"):
    export() if sys.argv[1] == "export" else import_()
else:
    sys.exit(__doc__)
