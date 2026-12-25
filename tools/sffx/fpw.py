"""fpw.py - a first-person level: rectangles in, everything the walking features read out.

A level is a set of rooms (rectangles with a floor and a ceiling), openings between them, and boxes,
pits and ramps inside. From it this module makes

  the two grids   256 x 256 bytes, a cell is 8 units, a byte is a CLASS (engine/features/fpw_world):
                  ray: what stands in the cell. walk: the same for the middle of a body RADIUS wide,
                  so that a walking body is one lookup
  the classes     8 bytes each: floor, ceiling, flags, mover
  what is seen    from every square of 64 units, cell by cell, and through which doors
  the way         for every pair of rooms, the opening to go through first

World units; y up; x and z from 0 to 2,048. Edges on multiples of 8, or the grid would lie.
"""
from __future__ import annotations

import struct

import numpy as np

CELL, N = 8, 256
RADIUS = 30                                 # with whole cells: 32 units between the eye and a wall
STEP = 20                                   # what a body climbs without a jump: fpw_body.asm
SOLID, HURT, DOOR, EXIT = 1, 2, 4, 8
QUARTER, NEG, AXIS_Z, SLOPE = 16, 32, 64, 128


class World:
    def __init__(self):
        self.floor = np.zeros((N, N))
        self.top = np.zeros((N, N))
        self.flags = np.full((N, N), SOLID)
        self.mover = np.zeros((N, N), int)
        self.room = np.full((N, N), 255)
        self.portals = []                   # (room a, room b, axis, x, z, half width, mover or None)

    def _at(self, x0, z0, x1, z1):
        for v in (x0, z0, x1, z1):
            if v % CELL or not 0 <= v <= N * CELL:
                raise ValueError(f"an edge at {v}")
        return slice(z0 // CELL, z1 // CELL), slice(x0 // CELL, x1 // CELL)

    def carve(self, x0, z0, x1, z1, floor, top, room, flags=0, mover=0):
        a = self._at(x0, z0, x1, z1)
        self.floor[a], self.top[a], self.flags[a], self.mover[a], self.room[a] = floor, top, flags, mover, room

    def raise_(self, x0, z0, x1, z1, floor, flags=0):
        """A box to stand on (or in front of), or a pit: a new floor."""
        a = self._at(x0, z0, x1, z1)
        self.floor[a] = floor
        self.flags[a] = np.where(self.top[a] - floor < 8, SOLID, flags)

    def flag(self, x0, z0, x1, z1, flags):
        self.flags[self._at(x0, z0, x1, z1)] |= flags

    def ramp(self, x0, z0, x1, z1, axis, low, high):
        """From low at the smaller coordinate to high at the larger one; rising 1 in 2 or 1 in 4."""
        run = (z1 - z0) if axis == "z" else (x1 - x0)
        steep = run / abs(high - low)
        if steep not in (2, 4):
            raise ValueError(f"a ramp of 1 in {steep}")
        a = self._at(x0, z0, x1, z1)
        self.flags[a] = SLOPE | (AXIS_Z if axis == "z" else 0) | (QUARTER if steep == 4 else 0) | (NEG if high < low else 0)
        start = z0 if axis == "z" else x0
        self.floor[a] = low - start / steep * (1 if high > low else -1)     # the floor at coordinate 0

    def height(self, iz, ix):
        """The floor in the middle of cells, ramps worked out."""
        f = self.flags[iz, ix]
        c = np.where(f & AXIS_Z, iz, ix) * CELL + CELL / 2
        s = np.where(f & QUARTER, 4, 2)
        return self.floor[iz, ix] + np.where(f & SLOPE, np.where(f & NEG, -1, 1) * c / s, 0)

    # ---- out --------------------------------------------------------------------------
    def grids(self, classes: dict):
        """(ray, walk): bytes, 64 KB each. classes: (floor, top, flags, mover) -> number, shared."""
        iz, ix = np.mgrid[:N, :N]
        high = self.height(iz, ix)
        ray, walk = np.zeros((N, N), np.uint8), np.zeros((N, N), np.uint8)

        def number(floor, top, flags, mover):
            if flags & SOLID:
                return 0
            key = (round(floor * 32) & 0xFFFF, round(top * 32) & 0xFFFF, int(flags), int(mover))
            k = classes.setdefault(key, len(classes) + 1)
            if k > 255:
                raise ValueError("more than 255 classes")
            return k

        reach = (RADIUS + CELL // 2 - 1) // CELL
        for z in range(N):
            for x in range(N):
                if self.flags[z, x] & SOLID:
                    continue
                ray[z, x] = number(self.floor[z, x], self.top[z, x], self.flags[z, x], self.mover[z, x])
                w = np.s_[z - reach:z + reach + 1, x - reach:x + reach + 1]
                fl = self.flags[w]
                if (fl & SOLID).any():
                    continue
                own, doors = self.flags[z, x], (fl & DOOR) != 0
                floor, flags, mover = self.floor[z, x], int(own), self.mover[z, x]
                up = high[w]
                if own & SLOPE:
                    if (up > high[z, x] + STEP).any():
                        floor, flags = up.max(), 0
                else:
                    flat = np.where((fl & SLOPE) & (up <= high[z, x] + STEP), -9999, up)
                    if flat.max() > floor:
                        floor = flat.max()
                        flags &= ~HURT              # the edge of a pit: still on the rim
                if doors.any():
                    flags |= DOOR
                    mover = self.mover[w][doors][0]
                walk[z, x] = number(floor, self.top[w].min(), flags, mover)
        return ray.tobytes(), walk.tobytes()

    def view(self, x0, z0, size, stands, rays=480):
        """What can be seen from somewhere in the square x0, z0: for each cell of the grid the
        doors that must be open, 0xFFFF where none of it is seen. stands: cells a body's middle
        can be in. Looks along the grid only, so it errs towards seeing."""
        need = np.full((N, N), 0xFFFF)
        k = size // CELL
        cut = np.s_[max(0, z0 // CELL - 1):z0 // CELL + k + 1, max(0, x0 // CELL - 1):x0 // CELL + k + 1]
        zz, xx = np.nonzero(stands[cut])
        zz, xx = zz + cut[0].start, xx + cut[1].start
        some = (zz + xx) % 2 == 0
        zz, xx = zz[some], xx[some]
        if not len(zz):
            return None
        ang = np.arange(rays) * 2 * np.pi / rays
        dx, dz = (np.tile(f(ang), len(zz)) * 6 for f in (np.sin, np.cos))
        x, z = np.repeat(xx * CELL + 4.0, rays), np.repeat(zz * CELL + 4.0, rays)
        doors = np.zeros(len(x), int)
        while len(x):
            iz, ix = (z / CELL).astype(int), (x / CELL).astype(int)
            for v in np.unique(doors):
                m = doors == v
                need[iz[m], ix[m]] &= v
            f = self.flags[iz, ix]
            ok = (f & SOLID) == 0
            doors = (doors | np.where(f & DOOR, 1 << self.mover[iz, ix], 0))[ok]
            dx, dz = dx[ok], dz[ok]
            x, z = x[ok] + dx, z[ok] + dz
        return need

    def ways(self, rooms: int, shut=(), drops=()):
        """next[a][b]: the portal to take from a towards b (255: none), not through movers in shut;
        portals in drops lead from their second room to their first only."""
        nxt = np.full((rooms, rooms), 255)
        for goal in range(rooms):
            dist, todo = {goal: 0}, [goal]
            while todo:
                r = todo.pop(0)
                for k, (a, b, *_, m) in enumerate(self.portals):
                    if r in (a, b) and m not in shut:
                        o = a + b - r
                        if o not in dist and not (k in drops and o == a):
                            dist[o] = dist[r] + 1
                            nxt[o, goal] = k
                            todo.append(o)
        return nxt

    def coarse_rooms(self) -> bytes:
        """64 x 64 bytes, a cell is 32 units: which room. Rock takes a neighbour's."""
        out = np.full((64, 64), 255)
        for z in range(64):
            for x in range(64):
                v = self.room[z * 4:z * 4 + 4, x * 4:x * 4 + 4].ravel()
                v = v[v != 255]
                if len(v):
                    out[z, x] = np.bincount(v).argmax()
        return out.astype(np.uint8).tobytes()


def class_table(classes: dict) -> bytes:
    """Entry 0 is rock."""
    rows = [struct.pack("<4H", 0, 0, SOLID, 0)]
    for (floor, top, flags, mover) in classes:
        rows.append(struct.pack("<4H", floor, top, flags, mover * 2))
    return b"".join(rows)
