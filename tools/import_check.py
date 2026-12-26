#!/usr/bin/env python3
"""import_check — every third-party import is one tools/setup.sh installs.

    python3 tools/import_check.py [DIR ...]      (default: the trees below)

A new dependency passes every other gate on a machine that already has it:
`make bare-check` clones the tree, not the Python. Then a fresh clone cannot
even collect the suite. This reads the source instead: each `import` in
tests/, tools/, vendor/ and allocator/ must be the standard library, a module
of this repo, or a name in tools/python_deps.txt. An import inside a function
or a `try` counts too: code that runs without its package is still untested
on a machine that lacks it.

What it cannot see: a name built at run time (`importlib.import_module(x)`),
and whether the listed package is really installed (setup.sh checks that).
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPS = ROOT / "tools" / "python_deps.txt"
TREES = ("tests", "tools", "vendor", "allocator")


def declared(path: Path = DEPS) -> dict[str, str]:
    """{import name: pip name}"""
    rows = (ln.split("#")[0].split() for ln in path.read_text().splitlines())
    return {r[0]: r[1] for r in rows if r}


def local_modules(trees) -> set[str]:
    """Names a script here can import from the repo itself: a .py file's
    stem, or a directory that holds one."""
    names = set()
    for tree in trees:
        names.add(tree.name)
        for p in tree.rglob("*.py"):
            names |= {p.stem, p.parent.name}
    return names


def imports(path: Path):
    """(line, top-level module) of every absolute import in the file."""
    for n in ast.walk(ast.parse(path.read_text(), str(path))):
        if isinstance(n, ast.Import):
            yield from ((n.lineno, a.name.split(".")[0]) for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            yield n.lineno, n.module.split(".")[0]


def findings(trees, deps) -> tuple[list[str], int]:
    # `_pytest` ships inside pytest
    ok = (set(sys.stdlib_module_names) | set(deps) | {"_pytest"}
          | local_modules([ROOT / t for t in (*TREES, "art/turntable")] + list(trees)))
    files = sorted(p for t in trees for p in t.rglob("*.py"))
    return ([f"{p}:{line}: imports '{mod}', which tools/setup.sh does not "
             f"install. Add it to tools/python_deps.txt, or do without it"
             for p in files for line, mod in imports(p) if mod not in ok],
            len(files))


def main(argv) -> int:
    trees = [Path(a) for a in argv] or [ROOT / t for t in TREES]
    bad, n = findings(trees, declared())
    print("\n".join(bad), file=sys.stderr, end="\n" if bad else "")
    print(f"import_check: {len(bad)} undeclared import(s) in {n} files; "
          f"{len(declared())} packages declared")
    return 1 if bad or not n else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
