import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_catalogues_follow_the_javascript():
    before = {p: p.read_bytes() for p in (ROOT / "po").glob("*/*.po")}
    subprocess.run([sys.executable, str(ROOT / "tools" / "po-sync.py"), "export"], check=True, capture_output=True)
    after = {p: p.read_bytes() for p in (ROOT / "po").glob("*/*.po")}
    assert before == after, "run tools/po-sync.py export and commit the catalogues"
