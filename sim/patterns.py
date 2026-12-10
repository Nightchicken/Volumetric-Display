"""Test patterns. Each takes a display.Volume and time t (s), returns (N, 3) RGB in 0..1.

Coordinates are pattern units (volume 32 units tall, radius v.R). Surface thicknesses are
given in LED pitches (v.px), so denser panels draw thinner, sharper surfaces.
"""

import math

import numpy as np


def hsv(h, s, v):
    h = np.asarray(h, dtype=float) % 1.0
    i = np.floor(h * 6).astype(int) % 6
    f = h * 6 - np.floor(h * 6)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    r = np.choose(i, [v, q, p, p, t, v])
    g = np.choose(i, [t, v, v, q, p, p])
    b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=-1) * np.ones((np.size(h), 1))


def pat_tree(v, t):
    c = np.zeros((v.count, 3))
    zc, px = v.z, v.px

    c[(zc < 5) & (v.r < 2.2)] = (0.45, 0.22, 0.06)

    tiers = [(4, 13, 14.0, 6.0), (11, 20, 11.0, 4.0), (18, 28, 8.0, 0.8)]
    surf = np.zeros(v.count, bool)
    inside = np.zeros(v.count, bool)
    for z0, z1, rb, rt in tiers:
        band = (zc >= z0) & (zc < z1)
        rz = rb + (rt - rb) * (zc - z0) / (z1 - z0)
        surf |= band & (np.abs(v.r - rz) < 0.9 * px)
        inside |= band & (v.r < rz - 0.9 * px)
    shade = 0.55 + 0.35 * v.rand
    c[surf] = np.column_stack([0.05 * shade, shade, 0.15 * shade])[surf]
    c[inside & (v.rand < 0.08 * px**2)] = (0.0, 0.25, 0.05)

    ang = (v.phi - zc * 0.55 - t * 0.8) % (2 * np.pi)
    garland = surf & ((ang < 0.28) | (np.abs(ang - np.pi) < 0.14))
    c[garland] = (1.0, 0.78, 0.2)

    orn = surf & ~garland & (v.rand > 0.93)
    palette = np.array([(1, 0.1, 0.1), (0.2, 0.4, 1), (1, 0.6, 0), (1, 0.2, 0.8), (1, 1, 1)])
    idx = (v.rand * 1000).astype(int) % len(palette)
    tw = 0.35 + 0.65 * (0.5 + 0.5 * np.sin(t * 4 + v.rand * 60))
    c[orn] = (palette[idx] * tw[:, None])[orn]

    sa = t * 0.7
    u = v.x * math.cos(sa) + v.y * math.sin(sa)
    w = -v.x * math.sin(sa) + v.y * math.cos(sa)
    dz = zc - 29.5
    a = np.arctan2(dz, u)
    rs = 1.2 + 1.6 * (0.5 + 0.5 * np.cos(5 * (a - np.pi / 2)))
    star = (np.abs(w) < max(1.0 * px, 0.6)) & (np.hypot(u, dz) < rs) & (zc > 26.5)
    c[star] = np.array((1.0, 0.9, 0.3)) * (0.75 + 0.25 * math.sin(t * 3))

    ground = (zc < px) & (v.r > 2.5) & (v.r < 15.5) & (v.rand < 0.35)
    c[ground] = (0.8, 0.85, 0.9)
    flake_z = (v.rand * 977 - t * 3.0) % 64
    falling = (np.abs(zc - flake_z) < 0.5 * px) & (v.rand < 0.012 * px**2) & (v.r < 15.5) & ~surf & ~star
    c[falling] = (0.7, 0.75, 0.85)
    return c


def pat_sphere(v, t):
    R = 9 + 4 * math.sin(t * 1.5)
    d = np.sqrt(v.x**2 + v.y**2 + (v.z - 16) ** 2)
    on = np.abs(d - R) < 0.8 * v.px
    c = np.zeros((v.count, 3))
    c[on] = hsv(v.z[on] / 32 + t * 0.1, 1, 1)
    return c


def pat_helix(v, t):
    """Double helix. Turns scale with row count (~1.8 on 32 rows, min 1) so the strand stays
    continuous on coarse panels; it sits on a ring centre and its width is in LED pitches."""
    c = np.zeros((v.count, 3))
    rc = (np.floor(10 / v.px) + 0.5) * v.px
    turns = max(1.0, 1.8 * v.rows / 32)
    twist = 2 * np.pi * turns / v.H
    for k, hue in ((0, 0.55), (np.pi, 0.95)):
        a = (v.z - 16) * twist + t * 2 + k
        d = np.hypot(v.x - rc * np.cos(a), v.y - rc * np.sin(a))
        on = d < max(1.2 * v.px, 1.4)
        c[on] = hsv(np.full(on.sum(), hue), 1, 1)
    return c


def pat_wave(v, t):
    h = 16 + 6 * np.sin(0.35 * v.x + t * 2) * np.cos(0.35 * v.y + t * 1.3)
    on = np.abs(v.z - h) < 0.7 * v.px
    c = np.zeros((v.count, 3))
    c[on] = hsv((h[on] - 10) / 14 * 0.7, 1, 1)
    return c


def pat_rings(v, t):
    """Alignment test: radius rings, red angle-0 line, white top and bottom rows."""
    c = np.zeros((v.count, 3))
    ring = (v.ri % 4 == 3) & (v.zi % 8 == 0)
    c[ring] = hsv(v.ri[ring] / v.radii, 1, 1)
    edge = (v.zi == 0) | (v.zi == v.rows - 1)
    c[edge & (v.ri == v.radii - 1)] = (1, 1, 1)
    c[v.phi < 2 * np.pi / v.slices] = (1, 0, 0)
    return c


class World:
    """Blocky terrain on a Cartesian grid of `block`-unit cubes covering radius R.
    The display is see-through, so only voxels on a block face open to air light up
    (a solid lit interior would glow as one mass). Outside the cylinder counts as air,
    so the rim shows a cut-away of the layers."""

    AIR, GRASS, DIRT, STONE, SAND, WATER, LOG, LEAVES = range(8)
    COLORS = np.array([
        (0, 0, 0), (0.25, 0.75, 0.12), (0.45, 0.27, 0.1), (0.42, 0.42, 0.46),
        (0.9, 0.8, 0.45), (0.1, 0.3, 0.95), (0.4, 0.25, 0.08), (0.08, 0.5, 0.1),
    ])

    def __init__(self, R, block=2.0, seed=5):
        self.R, self.block = R, block
        g = self.g = int(math.ceil(2 * R / block))
        gz = self.gz = int(32 // block)
        rng = np.random.default_rng(seed)
        xs = (np.arange(g) + 0.5) * block - g * block / 2  # block centres in units
        X, Y = np.meshgrid(xs, xs, indexing="ij")
        self.inside = X**2 + Y**2 <= (R - 0.5) ** 2
        k = 2 * np.pi / 32
        hz = (0.40 * gz + 0.14 * gz * np.sin(X * k * 1.3 + 0.8) * np.cos(Y * k * 1.1 - 0.4)
              + 0.08 * gz * np.sin((X + Y) * k * 2.3) + rng.normal(0, 0.15, X.shape))
        h = np.clip(np.round(hz), 2, gz - 5).astype(int)
        self.water_level = int(np.percentile(h[self.inside], 30))

        ids = np.zeros((g, g, gz), np.uint8)
        Z = np.arange(gz)[None, None, :]
        Hh = h[:, :, None]
        ids[Z < Hh - 2] = self.STONE
        ids[(Z >= Hh - 2) & (Z < Hh)] = self.DIRT
        top = Z == Hh
        shore = (h <= self.water_level + 1)[:, :, None]
        ids[top & ~shore] = self.GRASS
        ids[top & shore] = self.SAND
        ids[(Z > Hh) & (Z <= self.water_level)] = self.WATER

        land = np.argwhere(self.inside & (h > self.water_level + 1) & (X**2 + Y**2 < (R - 4) ** 2))
        rng.shuffle(land)
        placed = []
        n_trees = max(4, int(4 * (R / 16) ** 2))
        for x, y in land:
            if len(placed) >= n_trees:
                break
            if any(abs(x - a) + abs(y - b) < 5 for a, b in placed):
                continue
            placed.append((x, y))
            base, trunk = h[x, y] + 1, 3
            for dz in range(-1, 2):
                for dx in range(-1, 2):
                    for dy in range(-1, 2):
                        if abs(dx) + abs(dy) + max(dz, 0) * 2 <= 2:
                            cx, cy, cz = x + dx, y + dy, base + trunk + dz
                            if 0 <= cx < g and 0 <= cy < g and cz < gz:
                                ids[cx, cy, cz] = self.LEAVES
            ids[x, y, base:base + trunk] = self.LOG
        ids[~self.inside] = self.AIR
        self.ids = ids
        self._cache_key = None

    def block_at(self, x, y, z):
        b, g = self.block, self.g
        bx = np.floor((x + g * b / 2) / b).astype(int)
        by = np.floor((y + g * b / 2) / b).astype(int)
        bz = np.floor(z / b).astype(int)
        ok = (bx >= 0) & (bx < g) & (by >= 0) & (by < g) & (bz >= 0) & (bz < self.gz)
        out = np.zeros(x.shape, np.uint8)
        out[ok] = self.ids[bx[ok], by[ok], bz[ok]]
        floor = bz < 0
        out[floor] = self.STONE  # below the floor is not open
        return out, bx, by, bz

    def prepare(self, v):
        if self._cache_key == id(v):
            return
        ids, bx, by, bz = self.block_at(v.x, v.y, v.z)
        d = v.px
        open_face = np.zeros(v.count, bool)
        above_air = None
        for dx, dy, dz in ((d, 0, 0), (-d, 0, 0), (0, d, 0), (0, -d, 0), (0, 0, d), (0, 0, -d)):
            n, *_ = self.block_at(v.x + dx, v.y + dy, v.z + dz)
            open_face |= n == self.AIR
            if dz > 0:
                above_air = n == self.AIR
        water = ids == self.WATER
        lit = (ids != self.AIR) & np.where(water, above_air, open_face)
        self.v_rgb = self.COLORS[ids] * lit[:, None]
        self.v_water = water & lit
        self.v_bx, self.v_by, self.v_bz = bx, by, bz
        self.v_cloud_layer = (bz == self.gz - 1) & (v.r < self.R - 0.5)
        self._cache_key = id(v)

    def colors(self, v, t):
        self.prepare(v)
        rgb = self.v_rgb.copy()
        sh = 0.75 + 0.25 * np.sin(t * 2.5 + self.v_bx * 0.9 + self.v_by * 0.6)
        rgb[self.v_water] *= sh[self.v_water, None]
        X, Y = self.v_bx, self.v_by
        cloud = (np.sin((X - t * 1.2) * 0.7) + np.sin(Y * 0.9 + 1.5) + np.sin((X - t * 1.2 + Y) * 0.45)) > 1.3
        rgb[cloud & self.v_cloud_layer] = (0.85, 0.88, 0.92)
        return rgb


_worlds = {}


def pat_world(v, t):
    key = round(v.R, 3)
    if key not in _worlds:
        _worlds[key] = World(v.R)
    return _worlds[key].colors(v, t)


PATTERNS = [("tree", pat_tree), ("sphere", pat_sphere), ("helix", pat_helix), ("wave", pat_wave),
            ("rings", pat_rings), ("world", pat_world)]
