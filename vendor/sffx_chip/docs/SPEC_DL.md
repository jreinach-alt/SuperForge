# SPEC_DL: the display list

What the default GP program (`gp/default.gp`) reads. Little-endian throughout.

## 1. Commands

A command is 8 bytes: op (8), p (8), w (16), v (32). A pointer v has its space in the top
byte (0 = ROM offset, 1 = cart RAM offset); any other space raises error 2 and ends the
list. "any" below means both spaces, "ROM" that the space byte must be 0 (it is not
checked: the offset is used as a ROM offset). ROM pointers are even. A list,
a record or a texture must lie inside the ROM image: what is read past its end is not
specified (SPEC_GP section 2).

| op | name | fields | effect |
|---|---|---|---|
| 0 | END | | return to the caller; at the top level the job ends |
| 1 | CALL | v = list, any | nested up to 8; a 9th raises error 1 and ends the job |
| 2 | JUMP | v = list, any | |
| 3 | CULL | w = n, v = sphere, ROM | if the sphere is off screen, skip the next n commands |
| 4 | FRAME | p = buffer (0, 1), w = (W/8) + 256 (H/8), v = layout; W from 32 to 256 (not checked) | start a picture: empty stores, frame store at $8000 + $8000 p |
| 5 | DRAW | | render the stored triangles, wait, set FRAME DONE. The vertex cache is lost |
| 6 | PROJ | v = projection, any | |
| 7 | VIEW | v = matrix, any | camera; also makes model = world |
| 8 | MODEL | v = matrix, any | model matrix for what follows |
| 9 | LIGHT | p = ambient, v = light, ROM | directional light in world space; effective from the next VIEW or MODEL |
| 10 | FOG | v = fog, any | |
| 11 | MATERIAL | p = slot (0..31), w = attributes, v = base (24) + flat texel << 24 | |
| 12 | COLORMAP | v, ROM | load 4,096 bytes |
| 13 | PALETTE | v, ROM | copy 512 bytes to the frame store + W x H (+ W x H / 2 in layout 1) |
| 14 | VERTS | p = count (1..64), w = first cache entry + 256 lit, v, ROM | transform into the cache |
| 15 | TRIS | w = count (1..65,535), v, ROM | submit triangles |
| 16 | SPRITE | p = material, v, ROM | a camera-facing quad |
| 17 | TABLES | v = parameters, any | Mode 7 matrix tables |
| 18 | PROGRAM | v, ROM | load a GP program and restart the list from LIST |

Any other op raises error 1 and ends the job. Materials, colormap, matrices, light, fog
and projection keep their values from picture to picture.

Material attributes w: log2 width (bits 0-3), log2 height (4-7), clamp s (8), clamp t (9),
kind (10-11: 0 textured, 1 flat, 2 cutout), two-sided (12).

## 2. Records

**Vertex**, 16 bytes: x, y, z (s16); s, t (s16, 10.5 texels); nx, ny, nz (s8, 127 = 1);
light (u8, used when the VERTS "lit" flag is 0); 2 spare bytes, not read.

**Triangle**, 4 bytes: v0 + (v1 << 9) + (v2 << 18) + (material << 27), v = cache entries
0..63. Front faces are clockwise on screen (x right, y down).

**Matrix**, 32 bytes: R, nine s16 in 2.14, row by row; two spare bytes; P, three s32 with 8
fraction bits. MODEL: world = R p + P. VIEW: view = R (world - P). View space has x
right, y down, z forward.

**Projection**, 13 s32: N (near, 14 fraction bits), KX, KY (= focal length in pixels x
2^15 / near), CX, CY (centre, 1/16 pixel), GX, GY (guard limits, 1/16 pixel: 16,384 and
5,248), HX, HY (= focal / 1,024 and focal / 328, 2.14), and for CULL the cosine and sine
(2.14) of the half angles: CH, SH (horizontal), CV, SV.

**Light**, 8 bytes: three s16, unit vector towards the light x intensity (0..255) x 128;
a spare word.

**Fog**, 8 bytes: E (s32, 14 fraction bits), the distance where light reaches 0; F (s32) =
2^18 / (E - distance where fog starts, in units).

**Sphere**, 8 bytes: x, y, z, radius (s16, radius >= 0), in model space.

**Sprite**, 16 bytes: x, y, z of the bottom centre (s16); half width, height (s16, view
units); texture width and height (s16, 10.5); light (u8), a spare byte.

**Tables**, 32 bytes: 8 s32: D (cart RAM offset, bits 0..18; lines in bits 24..31, 1..224), then
A0, A1, B0, B1 (16.16), M (integer), C, S (16.16). See section 5.

## 3. Transform and light, exactly

(a x b)>>k below is the GP's MUL: exact product, floor.

    view      = MV p:  X = m00 x + m01 y + m02 z + tx          14 fraction bits, mod 2^32
    if Z < N: the vertex is behind the near plane, outcode 1, no projection
    q  = min($FFFF00, trunc((N << 24) / Z))
    xr = (((((X x q)>>24) x KX)>>24) + 1)>>1;   yr alike with KY   relative to the centre
    x  = xr + CX;   y = yr + CY
    outcode: 32 if x < 0, 64 if x >= 16 W, 128 if y < 0, "256 and up" if y >= 16 H;
             if any of those: 4 if xr < -GX, 2 if xr > GX, 16 if yr < -GY, 8 if yr > GY

    lit:     l = min(255, ambient + max(0, (nx LX + ny LY + nz LZ) >> 14))
    not lit: l = the vertex's light byte
    fog:     f = min(256, max(0, ((E - Z) x F)>>24));   light = (l x f)>>8
             (a vertex behind the near plane gets its light the same way)

LX, LY, LZ is the light in model space: sum over i of (R[i][j] x light[i])>>14, for the
MODEL matrix R; the light itself after VIEW.

MODEL composes: MV.R[i][j] = sum over k of (V.R[i][k] x R[k][j])>>14 and MV.t[i] = sum over k
of (V.R[i][k] x P[k])>>8 + V.t[i]. VIEW: V.R = R, V.t[i] = -(sum over k of (R[i][k] x P[k])>>8).

CULL: with X, Y, Z the sphere's centre in view space and r = radius << 14, off screen when
Z + r < N, or ((|X| x CH)>>14) - ((Z x SH)>>14) > r, or the same with Y, CV, SV.

## 4. Triangles, exactly

1. Every record counts as submitted.
2. The AND of the three outcodes is not 0: discarded.
3. The OR has a bit in 0..4: clip (below). Otherwise the three entries go on as they are.
4. det = (x1 - x0)(y2 - y0) - (x2 - x0)(y1 - y0) from the unsorted screen positions; 0:
   discarded; negative and not two-sided: discarded.
5. Sort, first and end line, discard when empty (SPEC_PIXEL section 2).
6. No room in the triangle store (384 triangles, or 512 - H if that is less): error 3,
   dropped, counted. Then each of top, middle,
   bottom that has no store entry gets one, in that order; no room: error 4, dropped,
   counted (entries already made stay).
7. Stored, linked, counted as kept.

**Clip.** Planes in the order near (bit 0), right (1), left (2), bottom (3), top (4), only
those whose bit is in the OR; when the near bit is, all five (the vertices the near plane
makes can lie outside any guard plane). Signed distances, 14 fraction bits:

    near: Z - N     right: Z + ((X x -HX)>>14)    left: Z + ((X x HX)>>14)
    bottom: Z + ((Y x -HY)>>14)                   top: Z + ((Y x HY)>>14)

Walking the polygon from vertex 0, each vertex C with its predecessor P (the first one's
predecessor is the last): if exactly one of the two is inside (distance >= 0), output the
crossing; then output C if it is inside. The crossing goes **from the inside vertex I to
the outside vertex O**, whichever comes first: f = trunc((dI << 24) / (dI - dO)), each of
X, Y, Z, s, t, light = I + (((O - I) x f)>>24). Fewer than 3 vertices left: discarded.
The new vertices of the result are projected (one whose Z rounding puts it just below N is
raised to N first); original vertices that are still there keep their cache entries. The
outcodes are ignored from here on, and the polygon is submitted as a fan (0, i, i+1) from
step 4 on. The fan counts as kept triangles one by one, as submitted once.

**SPRITE** transforms its point, then makes four view-space corners: X -/+ half width, Y
minus height for the upper two; s, t from 0 to the texture size less 1/32 texel. Light is
the record's, fogged. It goes on as two triangles (upper left, upper right, lower right)
and (upper left, lower right, lower left) in cache entries 64..67 from step 2.

## 5. TABLES

For line i = 0 .. lines-1, in this order, all mod 2^32:

    a = A0 + i A1;  b = B0 + i B1

    s = min($7FFFFF, trunc((65536 << 16) / a)) when a > 0, else $7FFFFF       scale, 16.16
    d = (s x b)>>16                                              forward distance, 16.16
    h = trunc(d / (M + i))                                      d per unit of the PPU's y term
    M7A = (s x C)>>24,  M7C = (s x S)>>24,  M7B = (h x -S)>>24,  M7D = (h x C)>>24     8.8, low 16 bits

The caller gives a(y) = (sin pitch x focal + (y - cy) cos pitch) / height and b(y) = cos pitch x
focal - (y - cy) sin pitch, and sets the PPU's M7Y and vertical scroll so that its y term is
M + i. Written at D: the A/B table; at D + $400: the C/D table; each for an HDMA channel in
mode 3 (two registers, twice): $80 + n, then n lines of 4 bytes, n = 127 at most, the rest
in a second block, then 0. Ends by setting TABLES DONE.
