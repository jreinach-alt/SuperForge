#!/usr/bin/env python3
"""new_game.py - a new game for the SuperForge FX chip, as a copy of game/sffx_room.

    python3 tools/sffx/new_game.py NAME ["TITLE IN THE HEADER"]

NAME: small letters, digits, _. Copies the game, its world generator and its test, adds a
block to the Makefile, and names the game in every list that must know it (the list
`make rail-registered` checks). Nothing that exists is overwritten. Then: make NAME.
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
OLD, OLD_VAR, OLD_DIR = "sffx_room", "SFXR", "sfxr"
START, END = f"# ---- {OLD}:", "# ---- sffx_hall:"


def make(name: str, title: str, root: Path = ROOT) -> list:
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,30}", name):
        raise SystemExit(f"{name!r}: small letters, digits and _, beginning with a letter")
    if len(title) > 21 or not title.isascii() or '"' in title:
        raise SystemExit(f"{title!r}: a cartridge's title has at most 21 plain characters")
    copies = [(f"game/{OLD}", f"game/{name}"), (f"tools/gen_{OLD}.py", f"tools/gen_{name}.py"),
              (f"tests/test_{OLD}.py", f"tests/test_{name}.py")]
    text = (root / "Makefile").read_text()
    taken = [new for _, new in copies if (root / new).exists()]
    if taken or re.search(rf"^{name}:", text, re.M):
        raise SystemExit(f"{name} exists already: {', '.join(taken) or 'a target of the Makefile'}")
    var, new_dir = "G3_" + name.upper(), f"g3_{name}"

    said = f"{title}. Begun with tools/sffx/new_game.py: say here what the game is."

    def renamed(s: str) -> str:
        """The names, and the sentences that describe the original."""
        for pattern, new in (
                (r"\A# sffx_room - .*?(?=^cart = )", f"# {name} - {said}\n"),                         # game.toml
                (r"\A(; =+\n); sffx_room - .*?(?=^\.p816)", rf"\1; {name} - {said}\n; {'=' * 77}\n"),   # main.asm
                (r'(\A#!.*?\n""")The gem room: [^\n]*', rf"\1{name}: its textures, meshes, lists and numbers."),
                (r" The smallest world there is for the\nSuperForge FX chip, and the one to copy \(docs/sffx\.md\)\.", ""),
                (r'\A"""sffx_room, .*?(?=^runtime)', f'"""{name}: played from outside, and its pictures judged.\n\n'),
                (r"^(# ---- sffx_room:)[^\n]*\n# The one to COPY\. Its", rf"\1 a game on the SuperForge FX chip (docs/sffx.md) ----\n# Its")):
            s = re.sub(pattern, new, s, count=1, flags=re.S | re.M)
        s = s.replace("THE GEM ROOM", title).replace("SUPERFORGE FX ROOM", title)
        return s.replace(OLD, name).replace(OLD_VAR, var).replace(f'"build/{OLD_DIR}"', f'"build/{new_dir}"')
    for old, new in copies:
        (shutil.copytree if (root / old).is_dir() else shutil.copy)(root / old, root / new)
        for f in [root / new] if (root / new).is_file() else sorted(p for p in (root / new).rglob("*") if p.is_file()):
            f.write_text(renamed(f.read_text()))
    a, b = text.index(START), text.index(END)
    block = renamed(text[a:b]).replace(OLD_DIR, new_dir)
    lists = lambda s: re.sub(rf"(?<![\w/]){OLD}(?= )", f"{OLD} {name}", s.replace(f"run {OLD};", f"run {OLD}; run {name};"))
    (root / "Makefile").write_text(lists(text[:a]) + text[a:b] + block + lists(text[b:]))
    guide = (root / "AGENTS.md").read_text()
    (root / "AGENTS.md").write_text(re.sub(rf"^( +# +){OLD} ", rf"\g<1>{OLD} {name} ", guide, count=1, flags=re.M))
    return [new for _, new in copies] + ["Makefile", "AGENTS.md"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("title", nargs="?")
    a = ap.parse_args()
    for f in make(a.name, a.title or a.name.replace("_", " ").upper()[:21]):
        print(f"  {f}")
    print(f"next: make {a.name}, then docs/notes/sffx.md section 0. make rail-registered checks the lists.")


if __name__ == "__main__":
    sys.exit(main())
