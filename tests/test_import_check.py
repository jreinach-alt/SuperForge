"""`make import-check`: a third-party import setup.sh does not install is
refused (tools/import_check.py), and setup.sh really reads the same list."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "import_check.py"


def run(*args):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def test_the_tree_imports_only_what_setup_installs():
    rc, out = run()
    assert rc == 0, out


@pytest.mark.parametrize("src", [
    "import notapackage\n", "from notapackage.sub import x\n",
    "def f():\n    import notapackage\n",
    "try:\n    import notapackage\nexcept ImportError:\n    pass\n"])
def test_an_undeclared_import_is_refused(tmp_path, src):
    (tmp_path / "t.py").write_text(src)
    rc, out = run(tmp_path)
    assert rc == 1 and "notapackage" in out, out


def test_declared_stdlib_and_repo_imports_pass(tmp_path):
    (tmp_path / "t.py").write_text(
        "import json, numpy\nfrom PIL import Image\nimport mesen_runner\n")
    rc, out = run(tmp_path)
    assert rc == 0, out


def test_setup_installs_from_the_same_list():
    assert "tools/python_deps.txt" in (ROOT / "tools/setup.sh").read_text()
