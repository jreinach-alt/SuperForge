#!/usr/bin/env python3
"""outs.py - where the scene renderer's Game Pak RAM claims are, for the GSU
program and for the 65816.   outs.py SYMBOL_MAP OUT_DIR"""
import json
import sys
from pathlib import Path

import scene_gen as G
import scene_ref as S

m = {p["sym"]: p for p in json.load(open(sys.argv[1]))["globals"]}
at = {k: m[f"ES_G_FS_{k}"]["start"] for k in ("CANVAS", "TILES", "WORK", "OAM")}
w = at["WORK"]
o = dict(FS_CANVAS=at["CANVAS"], FS_TILES=at["TILES"], FS_SCRAP=at["TILES"] + 128 * S.UNITS, FS_OAM=at["OAM"], FS_HDR=at["OAM"] + 544, FS_BIG=at["OAM"] + 560)
for name, n in (("FS_ROWS_AB", G.ROWS * 4), ("FS_ROWS_CD", G.ROWS * 4), ("FS_AIM", 4), ("FS_OBJ", G.OBJ_BYTES * G.MAXOBJ), ("FS_ORDER", 2 * G.MAXOBJ),
                ("FS_SPR", 6 * (G.MAXSPR + 4)), ("FS_SV", G.MAXV * 4), ("FS_DL", 10 * G.MAXPOLY + 2), ("FS_CAM", 64 * 6), ("FS_NL", 6 * G.NEARS), ("FS_CLIP", 120)):
    o[name] = w
    w += n
if w > at["WORK"] + m["ES_G_FS_WORK"]["size"]:
    sys.exit(f"outs.py: fs_work needs {w - at['WORK']} bytes")
out = Path(sys.argv[2])
(out / "scene_out.gsu").write_text("".join(f"{k} = {v}\n" for k, v in o.items()))
(out / "scene_out.inc").write_text("".join(f"FO_{k[3:]} = {o[k]}\n" for k in ("FS_ROWS_AB", "FS_ROWS_CD", "FS_AIM", "FS_HDR")))
