# alpenglow's art

Everything here is rendered or drawn by this repository's own scripts; there is no source asset.

| file | what | made by |
|---|---|---|
| `film_pano.npz` | the panorama: sky (BG1) and ranges (BG2), 1,024 x 120 px, at three hours | `tools/alpenglow/film_pano.py` |
| `valley.npz` | the 350 recorded pictures of scene 6, packed (docs/notes/alpenglow.md, "The recorded valley") | `tools/alpenglow/valley.py` |

The valley again, after a change of the film between bars 47.1 and 52.4, or of what stands there, in three parts of about three minutes:

```bash
for k in 0 1 2; do python3 tools/alpenglow/valley.py art/alpenglow OUT/p$k.npz $k 3; done
python3 tools/alpenglow/valley.py join art/alpenglow/valley.npz OUT/p0.npz OUT/p1.npz OUT/p2.npz
```
