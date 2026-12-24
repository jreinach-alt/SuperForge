#!/usr/bin/env python3
"""same_map.py A.json B.json FEATURE: map B is map A and the claims of FEATURE, nothing moved. (A build of the film that
is to be measured has to be the film.)"""
import json
import sys


def places(path):
    m = json.load(open(path))
    return {(p["sym"], p["class"], p["start"], p["size"], p["consumer"]) for p in [*m["globals"], *(q for s in m["scenes"].values() for q in s["placements"])]}


a, b = places(sys.argv[1]), places(sys.argv[2])
more = {p for p in b if p[4] == f"engine:{sys.argv[3]}"}
if b - more != a:
    sys.exit(f"same_map: moved: {sorted(a - b)[:6]} -> {sorted(b - more - a)[:6]}")
print(f"  same_map: {len(a)} places as they were, {len(more)} more")
