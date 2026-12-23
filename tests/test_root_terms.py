# SPDX-License-Identifier: GPL-3.0-or-later
"""Setup says root and sudo, never administrator."""
import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parent.parent
OLD = re.compile(r"administrat|\badmin\b", re.I)
COMMENT = re.compile(r"^\s*(#|//|\*|/\*)")


def shown_lines():
    for folder in ("app", "etc", "qml", "usr"):
        for path in sorted((REPO / folder).rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for number, line in enumerate(text.splitlines(), 1):
                if OLD.search(line) and not COMMENT.match(line):
                    yield f"{path.relative_to(REPO)}:{number}", line


def test_no_administrator_in_setup():
    bad = [where for where, _ in shown_lines()]
    assert bad == []
