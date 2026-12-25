# SPEC_PIXEL: the pixel rules

Everything here is integer arithmetic. "Floor" shifts are arithmetic right shifts. "mod
2^n" results are read as signed n-bit numbers unless stated. The stores are filled by the
GP program; the rules for filling them (sections 2 to 4) are the default program's and
are part of the contract, because the pictures depend on them.

## 1. Screen space

Screen x and y are signed integers in 1/16 pixel. Pixel (px, py) is sampled at its
centre, (16 px + 8, 16 py + 8). The picture is W x H pixels, W a multiple of 8 from 32 to 256,
H a multiple of 8 up to 160. x grows to the right, y grows down.
Narrower pictures are not part of the contract: neither the GP program nor the models refuse
them, and their clocks are not specified.

A vertex entering the vertex store satisfies |x - cx| <= 1,024 pixels and |y - cy| <= 328
pixels up to a rounding error of 1/16 (cx, cy: the projection centre); the clipper sees
to it.

## 2. The stores

| store | word | bits |
|---|---|---|
| vertex | VTX.0 | y (16, signed) << 16, x (16, signed) |
| | VTX.1 | light (8) << 24, q (24, unsigned) |
| | VTX.2 | t (16, signed 10.5) << 16, s (16, signed 10.5) |
| triangle | TRI, i < 384 | bottom vertex (10) << 20, middle (10) << 10, top (10) |
| lines | LNK[i], i < 384 | the triangle's material (5) << 9, the next triangle of the same first line (9), 511 = none |
| | LNK[511 - y] | the first triangle whose first line is y, 511 = none |

Capacity: 512 - H triangles, at most 384 (368 in mode A, 352 at 160 lines); 768 vertices.
TRI 384 to 511 hold the cutout lists (SPEC_GP section 4). LNK is reset for lines 0..H-1
by FRAME. "Top", "middle", "bottom" is the ascending order of the packed word VTX.0 as a
signed number: by y, then by x read as an unsigned 16-bit value. Equal words keep the
submitted order.

**Depth** q = min($FFFF00, trunc(near x 2^24 / z)), larger is nearer.

A triangle's first line is ceil((y_top - 8) / 16) = (y_top + 7) >> 4, raised to 0; its end
line (the first one not covered) is (y_bottom + 7) >> 4, lowered to H. If first >= end the
triangle is discarded at submission. Submission links a triangle at the head of its first
line's list.

**Order.** On each line, first the triangles that start there are activated, walking the
list from its head: the last submitted first. Each is appended to the end of the active
list. Then spans are pushed in active-list order. So: earlier first line first; on the
same first line, later submitted first. Ties in depth keep the span pushed earlier.

## 3. The active slot

| word | contents | read by |
|---|---|---|
| 0, 1, 2 | S0, Sx, Sy: the s x q plane | resolve |
| 3, 4, 5 | T0, Tx, Ty | resolve |
| 6 | Ly (16, signed) << 16, Lx (16, signed): light steps, 8 fraction bits | resolve |
| 7 | flat texel (8) << 24, texture base (24) | resolve |
| 8 | L0 (18 bits, 8 fraction bits) << 14, 2 zero bits, kind (2) << 10, clamp t << 9, clamp s << 8, log2 height (4) << 4, log2 width (4) | resolve |
| 9 | Qx | SPAN, cutout pass |
| 10, 11 | q at the start of the line, Qy | SPAN |
| 12, 13 | left edge x (16.16, biased), step a line | SPAN |
| 14, 15 | right edge, step | SPAN |

kind: 0 textured, 1 flat, 2 cutout. For flat triangles words 0..5 are not written.

## 4. Setup (in the GP, exact)

With T, M, B the sorted vertices, in 1/16 pixel:

    dx1 = xM - xT;  dy1 = yM - yT;  dx2 = xB - xT;  dy2 = yB - yT
    det = dx1 x dy2 - dx2 x dy1            (nonzero: zero-area triangles are discarded)
    n   = CLZ(|det|) - 1;   r = trunc(2^60 / (|det| << n)), negated if det < 0
    u1' =  (dy2 x r) >> 16;  u2' = -((dy1 x r) >> 16)
    v1' = -((dx2 x r) >> 16);  v2' =  (dx1 x r) >> 16
    k   = CLZ(|u1'|o OR |u2'|o OR |v1'|o OR |v2'|o) - 9        (|v|o = v XOR (v >> 31))
    u1, u2, v1, v2 = the primed values shifted left by k (right, floor, if k < 0)
    e   = k + 16 - n
    if e < -6: u1 = u2 = v1 = v2 = 0        (a sliver thinner than 1/64 pixel: constant)

**Plane** of a quantity with vertex values P_T, P_M, P_B:

    Px = ASH((((P_M - P_T) x u1) >> 24) + (((P_B - P_T) x u2) >> 24), e)
    Py = the same with v1, v2
    P0 = P_T + (((8 - xT) x Px) >> 4) + (((8 - yT) x Py) >> 4)
    value at pixel (x, y) = P0 + x Px + y Py                   all mod 2^32

Vertex values: depth P = q << 7. Light P = light << 8; Lx, Ly are the low 16 bits of the
steps, L0 the low 18 bits. Texture: s' = s - o, P = (s' x q) >> 8; o = min(s) rounded down
to a multiple of 8,192 (256 texels) for a wrapping axis, o = 0 for a clamped one. t alike.

Range rule for content: s' and t' must stay in 0..32,767 (1,024 texels), so a triangle
may span at most 767 texels on a wrapping axis. Beyond it the texture is wrong (the
products wrap), nothing else is.

**Edges.** For the edge from P down to Q (P before Q in the sorted order):

    step = trunc(((xQ - xP) << 16) / (yQ - yP))
    x at line y = (xP << 12) + ((step x (16 y + 8 - yP)) >> 4) + $7FFF

A step that saturates or divides by zero belongs to an edge no line centre uses. x is
evaluated with this formula on the first line the edge is used and then advanced by step
a line. The long edge T-B is one side; T-M, then M-B from line (yM + 7) >> 4 on, the
other. det > 0 puts the long edge on the left.

A pixel is covered when xl <= centre < xr: x from xl_biased >> 16 up to, not including,
xr_biased >> 16. Left and top edges are in, right and bottom edges are out. Both
triangles of a shared edge evaluate the same formula with the same inputs, so every pixel
belongs to exactly one of them.

## 5. The span engine

The line buffer holds, for each x, depth (24 bits) and slot (7 bits), cleared to depth 0.
For a span (slot, xs, xe', a) and x = xs .. xe':

    q = 0 if a is negative (bit 31), else a >> 7
    if q > depth[x]:  depth[x] = q;  slot[x] = slot
    a = a + Qx  (mod 2^32)

Depth 0 at the end of the line means "not covered": colour 0, no fetch.

## 6. Resolve

For each covered pixel, with the winning slot's words and D = depth[x]:

    S = S0 + x Sx + y Sy  (mod 2^32, signed);   T alike
    si = 0 if S < 0, else min(4095, floor((S << 3) / D))         ti alike
    wrap:  si = si AND (width - 1)      clamp:  si = min(si, width - 1)      ti alike
    texel = ROM byte at (base + (ti << log2 width) + si) AND $FFFFFF
    l  = L0 + x Lx + y Ly  (mod 2^18, signed) >> 8, limited to 0..255
    row = min(15, (l + bayer[y AND 3][x AND 3]) >> 4)
    colour = colormap[row x 256 + texel]

    bayer =  0  8  2 10
            12  4 14  6
             3 11  1  9
            15  7 13  5

flat: texel = the slot's flat texel, no fetch. log2 width and height are 0..8.

**Cutout pass**, after the opaque pixels of the line: the line's cutout list in the order
it was written. For each span and each x: q as in section 5. If q > depth[x]: compute the
texel as above with D = q. If the texel is not 0: write the colour, and depth[x] = q.

## 7. Output

Colours of a line go to the frame store at FBASE. Tile column c = x >> 3, tile row
r = y AND 7, tile t = (y >> 3) x (W / 8) + c.

| layout | modes | bytes |
|---|---|---|
| 0 | A, C, E | plane b (0..7) at t x 64 + (b >> 1) x 16 + r x 2 + (b AND 1) |
| 1 | B, G | plane b (0..3) at t x 32 + (b >> 1) x 16 + r x 2 + (b AND 1); colour bits 4..7 dropped |
| 2 | D | pixel x at t x 64 + r x 8 + (x AND 7) |

In a plane byte, bit 7 is the leftmost pixel. Bytes are written left to right by tile
column, planes or pixels ascending. Every byte of the picture is written every time.

## 8. Timing model

Times are chip clocks; grants as in SPEC_GP section 8.

- **Span engine**: a span of p pixels takes p + 3 clocks, spans in order.
- **Line buffers**: two. LBEG(y) returns when line y-2 has been resolved.
- **Resolve of line y** starts when its spans are done, line y-1 is resolved, and the
  colour buffer is free (line y-2 stored). Two overlapping steps per pixel. The *address*
  step takes 16 clocks for a textured pixel (12 quotient bits and 4 of pipeline), 1 for
  a flat or empty one; plus 14 when the slot differs from the previous pixel's (reading
  the slot, evaluating three planes). The *fetch* step takes 1 clock when the word is in the
  one-word cache or nothing is fetched, else the wait for a ROM grant and 10. The address
  step of a pixel starts when the previous address step is finished and its pixel has
  entered the fetch step. The cache holds the last word fetched and survives lines and
  pictures.
- **Cutout pass**: 14 clocks a span, 1 clock for a pixel that fails the depth test,
  otherwise the pixel costs above.
- **A depth test under a texel that is still on its way.** Let A be the cutout pixel of this
  line that entered the fetch step last, d the depth A was tested against, and F the clock at
  which A's fetch step ends. A pixel B of a later span at the same x with d < depth(B) <=
  depth(A) is hidden if A's texel is opaque and visible if it is transparent, so its test is
  made at F + 1 at the earliest. The test of each pixel after B in the span is made a clock
  after the one before it, up to and including the first pixel that passes. With u the clock
  of a pixel's test so bounded: a pixel that fails ends its step at u if that is later than
  the end it would have had; the address step of the pixel that passes ends 16 clocks after u if
  that is later. The bound ends with that pixel, or with the span.
- **End of a line with cutouts.** It pays W more clocks, after its last address step, to clear
  depth. It is resolved then, or 20 clocks after the end of the line's last fetch step if that
  is later: the last texel may belong to the first tile, which has still to be coloured and
  turned into planes before its first byte can be asked for. (A line without cutouts is
  resolved at the end of its last fetch step.)
- **Store of line y** starts when it is resolved and line y-1 is stored; each byte waits
  for a cart RAM grant after its request (not one in the same clock, SPEC_GP section 8) and
  takes 8 clocks.
