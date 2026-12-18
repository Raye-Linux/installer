import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


# po-sync.py reads the JavaScript dictionaries with node, which the package
# build chroot does not have (like the other node checks here, it is skipped)
@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_catalogues_follow_the_javascript():
    before = {p: p.read_bytes() for p in (ROOT / "po").glob("*/*.po")}
    subprocess.run([sys.executable, str(ROOT / "tools" / "po-sync.py"), "export"], check=True, capture_output=True)
    after = {p: p.read_bytes() for p in (ROOT / "po").glob("*/*.po")}
    assert before == after, "run tools/po-sync.py export and commit the catalogues"
