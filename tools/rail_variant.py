"""Build a VARIANT of a rail: the same recipe, with a changed composition or
patched sources, into a scratch directory. Nothing in the tree changes.

Why: the questions the engine's HDMA re-arm rule has to answer are about
COMPOSITIONS no shipped rail is ("split_h_irq_grad_demo plus an own_channel
claim", "this rail with its re-arm forced to land on line 40"). Every lane
that asked one wrote its own copy-and-patch builder (msu1_fmv2 audit-4,
gsu_v2 audit-3); this is the one they generalise to.

How: `make -n -B <target>` prints the rail's own recipe. The variant copies
`engine/features/` and the rail's `game/<dir>/` into the scratch dir, applies
the edits there, and re-runs only the steps that read them — the allocator,
ca65 of the rail's main.asm, ld65, the checksum — with those paths pointed
at the copies. Assets and other objects (TAD wrappers) are the tree's own
build outputs, so `make <target>` must have run first (`build()` runs it).

    from rail_variant import build
    rom = build("split_h_irq_grad_demo", out,
                extra_features={"ownprobe": OWN_TOML},
                add_to_scene={"split": ["ownprobe"]})
    rom = build("mode7_chamber", out, patch={
        "features/scene_mgr/scene_mgr.asm": lambda t: t.replace(A, B)})

`patch` keys are paths inside the scratch copy: `features/<f>/<file>` or
`game/<file>`. Each callable must change its file (a no-op patch is an
error: a variant that silently equals the rail proves nothing).
"""
from __future__ import annotations

import re
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent


def _recipe(target: str, py: str) -> list[str]:
    out = subprocess.run(["make", "-n", "-B", target, f"PY={py}"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    return [l.strip() for l in out.replace("\\\n", " ").splitlines() if l.strip()]


def _scene_features(toml: str, scene: str, add: list[str]) -> str:
    """Append feature names to one [[scene]]'s `features = [...]` list."""
    blocks = re.split(r"(?m)^(?=\[\[scene\]\])", toml)
    hit = 0
    for i, b in enumerate(blocks):
        if re.search(rf'(?m)^id\s*=\s*"{re.escape(scene)}"', b):
            m = re.search(r"(?ms)^features\s*=\s*\[(.*?)\]", b)
            assert m, f"scene '{scene}' has no features list"
            extra = ", ".join(f'"{a}"' for a in add)
            body = m.group(1).rstrip()
            new = f"features = [{body}{', ' if body.strip() else ''}{extra}]"
            blocks[i] = b[:m.start()] + new + b[m.end():]
            hit += 1
    assert hit == 1, f"scene '{scene}' not found exactly once in game.toml"
    return "".join(blocks)


def build(target: str, out: Path, *, rom_name: str | None = None,
          extra_features: dict[str, str] | None = None,
          add_to_scene: dict[str, list[str]] | None = None,
          patch: dict[str, Callable[[str], str]] | None = None,
          py: str = "python", make_first: bool = True) -> Path:
    out = Path(out).resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    if make_first:
        r = subprocess.run(["make", target, f"PY={py}"], cwd=ROOT,
                           capture_output=True, text=True)
        assert r.returncode == 0, f"make {target} failed:\n{r.stdout[-2000:]}{r.stderr[-2000:]}"
    cmds = _recipe(target, py)
    alloc = [c for c in cmds if "allocator/allocate.py" in c and "--game" in c]
    assert len(alloc) >= 1, f"no allocator step in the recipe of {target}"
    a = shlex.split(alloc[-1])
    game = a[a.index("--game") + 1]
    mapdir = a[a.index("--out") + 1]
    ca = [c for c in cmds if c.startswith("ca65") and f" {game}/main.asm" in f" {c}"]
    assert len(ca) == 1, f"expected one ca65 of {game}/main.asm, got {ca}"
    obj = shlex.split(ca[0])[shlex.split(ca[0]).index("-o") + 1]
    ld = [c for c in cmds if c.startswith("ld65") and obj in c]
    assert len(ld) == 1, f"expected one ld65 linking {obj}, got {ld}"
    sfc = shlex.split(ld[0])[shlex.split(ld[0]).index("-o") + 1]

    feats, gdir, mdir = out / "features", out / "game", out / "map"
    shutil.copytree(ROOT / "engine/features", feats)
    shutil.copytree(ROOT / game, gdir)
    for name, text in (extra_features or {}).items():
        (feats / name).mkdir()
        (feats / name / "feature.toml").write_text(text)
    if add_to_scene:
        gt = gdir / "game.toml"
        t = gt.read_text()
        for scene, names in add_to_scene.items():
            t = _scene_features(t, scene, names)
        gt.write_text(t)
    for rel, fn in (patch or {}).items():
        p = out / rel
        old = p.read_text()
        new = fn(old)
        assert new != old, f"patch of {rel} changed nothing"
        p.write_text(new)

    def repoint(cmd: str) -> list[str]:
        toks = []
        for t in shlex.split(cmd):
            for src, dst in ((mapdir, str(mdir)), (game, str(gdir)),
                             ("engine/features", str(feats))):
                if t == src or t.startswith(src + "/"):
                    t = dst + t[len(src):]
                    break
            toks.append(t)
        return toks

    rom = out / (rom_name or Path(sfc).name)
    steps = [repoint(alloc[-1]), repoint(ca[0]), repoint(ld[0])]
    steps[1][steps[1].index("-o") + 1] = str(out / "v.o")
    steps[2][steps[2].index("-o") + 1] = str(rom)
    steps[2] = [str(out / "v.o") if t == obj else t for t in steps[2]]
    steps[0] = [py if t == "python" or t.endswith("/python") else t
                for t in steps[0]]
    steps.append([py, "tools/fix_checksum.py", str(rom)])
    for s in steps:
        r = subprocess.run(s, cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            raise VariantError(f"{' '.join(s[:3])}... failed:\n"
                               f"{r.stdout[-3000:]}{r.stderr[-3000:]}")
    return rom


class VariantError(RuntimeError):
    """A variant step failed — for an allocator step, the composition was
    REFUSED (the message carries the allocator's reason)."""
