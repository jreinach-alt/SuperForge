"""assets/audio/library: every sample is the file its notes say it is.

runtime: under a second. Static: md5s against the tables in NOTES.md, and the
project entries in instruments.json against the files.
"""
import hashlib
import json
import re
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "assets" / "audio" / "library"


def test_the_library_files_are_the_notes():
    rows = dict(re.findall(r"^\| `([a-z_0-9/]+\.(?:brr|wav))` \| [\d,]+ \| `([0-9a-f]{32})` \|", (LIB / "NOTES.md").read_text(), re.M))
    files = sorted(str(p.relative_to(LIB)) for p in LIB.rglob("*") if p.suffix in (".brr", ".wav") and p.parent.name != "gt")
    assert files and sorted(rows) == files
    for f in files:
        assert hashlib.md5((LIB / f).read_bytes()).hexdigest() == rows[f], f


def test_every_sample_has_a_project_entry_and_a_row():
    entries = json.loads((LIB / "instruments.json").read_text())
    files = {str(p.relative_to(LIB)) for p in LIB.rglob("*") if p.suffix in (".brr", ".wav") and p.parent.name != "src"}
    assert {e["source"] for e in entries} == files and len(entries) == len(files)
    table = re.findall(r"^\| `(\w+)` \|", (LIB / "README.md").read_text(), re.M)
    assert sorted(table) == sorted(e["name"] for e in entries)
