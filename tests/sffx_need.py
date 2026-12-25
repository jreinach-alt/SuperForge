"""sffx_need.py - what the SuperForge FX tests need beside the ROM: the emulator core with the
chip, and the chip's reference model (vendor/sffx_core.py). A helper, not a test module.

Without them a test SKIPS and says which command builds the core, so the suite is usable
before anybody has compiled an emulator. `make gates` builds the core first and sets
SF_SFFX_REQUIRED=1, which turns every such skip into a failure. Any other trouble with the
core (named and missing, an old one, one without the chip) is a failure always.
"""
import importlib
import os
import sys

import pytest

import sffx_core


def _absent(why):
    (pytest.fail if os.environ.get("SF_SFFX_REQUIRED") == "1" else pytest.skip)(str(why))


def child_env(**extra) -> dict:
    try:
        return sffx_core.child_env(**extra)
    except sffx_core.SffxCoreAbsent as e:
        _absent(e)


def reference_dir() -> str:
    try:
        return str(sffx_core.reference())
    except sffx_core.SffxCoreAbsent as e:
        _absent(e)


def reference():
    """The module ref.chip. It is loaded from its folder, so it is no entry for
    tools/python_deps.txt."""
    at = reference_dir()
    if at not in sys.path:
        sys.path.insert(0, at)
    return importlib.import_module("ref.chip")
