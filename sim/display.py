"""Physical model of the POV spinner's output, shared by the viewer and the comparison tool.

The rotor carries one or two LED faces (front, and optionally a back face mounted behind
it). Each face spans the full diameter, so it has two halves: half A on one side of the
axis and half B on the other. Every voxel position is passed by each half once per
revolution, and each pass is a "paint":

  * clocked LEDs (APA102 / HD107S): lit for the whole slice, shifted by latch skew, i.e.
    the time for its 32 bits to reach it along the chain: (1 + chain index) * 32 / clock
  * HUB75 matrix panels: rows are lit one scan line at a time, so a voxel is lit for only
    1/scan of the slice, at an offset set by its scan line; colour depth is a few bits
  * the cross-section is the LED's emitting area; the gaps between LEDs stay dark
  * LEDs face along the spin (perpendicular to the panel). Half B of the front face
    points one way round, half A the other, and the back face the reverse of the front.
    A viewer mostly sees the paints pointing towards them, so per-viewer refresh is
    lower than the raw paint count, and voxels seen edge-on look dim (viewing angle).

Back face modes:
  none     one face only
  mirror   back face wired to the same signals as the front: same positions, same data
  stagger  back face raised half a row with its own data: fills the vertical gaps

Pattern units: the volume is always 32 units tall, with one LED pitch = 32 / rows units, so
patterns look the same size on every panel and only the voxel density changes.
"""

import math
from dataclasses import dataclass, field, replace

import numpy as np
import pyvista as pv

H_UNITS = 32.0
OPACITY = 0.6
SRAM_KB = 520
PACK_CYCLES_PER_LED = 20
CPU_HZ = 150e6
BACK_MODES = ["none", "mirror", "stagger"]


@dataclass(frozen=True)
class Hardware:
    name: str
    columns: int  # across the full panel (both sides of the axis)
    rows: int
    pitch_mm: float
    led_frac: float  # emitting area edge / pitch
    driver: str  # "clocked" or "hub75"
    clock_hz: float
    slices: int  # default slices per revolution
    lanes: int = 8  # clocked: parallel clock+data chains per face
    scan: int = 32  # hub75: scan lines (rows lit at once = rows / scan)
    chains: int = 1  # hub75: parallel HUB75 inputs splitting the width, per face
    bits: int = 8  # hub75: colour bits per channel (binary code modulation)
    side_emit: float = 0.05  # flat emitters: relative brightness seen edge-on (estimate)
    emission: str = "flat"  # "flat": cosine falloff; "dome": diffused hemisphere, (1 + cos) / 2
    note: str = ""


PROFILES = {
    p.name: p
    for p in [
        Hardware("apa102-3mm", 32, 32, 3.0, 0.5, "clocked", 20e6, 128, lanes=8, side_emit=0.05,
                 note="current plan: 2020 clocked LEDs, clear lens, 8 lanes/face"),
        Hardware("proto-16x16", 16, 16, 3.2, 0.5, "clocked", 20e6, 64, lanes=4, side_emit=0.05,
                 note="prototype: 2x2 Adafruit DotStar 8x8 grids (APA102-2020), 1 lane per grid"),
        Hardware("proto-16x16-dome", 16, 16, 3.2, 0.85, "clocked", 20e6, 64, lanes=4, emission="dome",
                 note="prototype + diffused resin dome on each LED"),
        Hardware("apa102-3mm-dome", 32, 32, 3.0, 0.87, "clocked", 20e6, 128, lanes=8, emission="dome",
                 note="current plan + 2.6 mm diffused dome lens on each LED"),
        Hardware("apa102-3mm-diffused", 32, 32, 3.0, 0.92, "clocked", 20e6, 128, lanes=8, side_emit=0.25,
                 note="current plan + diffuser / light guide over each LED"),
        Hardware("hd107s-2.2mm", 48, 48, 2.2, 0.85, "clocked", 30e6, 160, lanes=12, side_emit=0.2,
                 note="diffused-lens 2020 LEDs packed edge to edge, custom board, 12 lanes/face"),
        Hardware("hub75-p2-64x64", 64, 64, 2.0, 0.5, "hub75", 25e6, 200, scan=32, chains=1, bits=3,
                 side_emit=0.1, note="off-the-shelf P2 sign panel, 1/32 scan, 3-bit colour"),
        Hardware("hub75-p2-2x64x64", 128, 64, 2.0, 0.5, "hub75", 25e6, 256, scan=32, chains=2, bits=3,
                 side_emit=0.1, note="two P2 64x64 panels side by side, two HUB75 inputs"),
    ]
}
DEFAULT_HW = "proto-16x16-dome"


@dataclass
class Config:
    hw: Hardware = field(default_factory=lambda: PROFILES[DEFAULT_HW])
    slices: int = 0  # 0 = the hardware's default
    back: str = "none"  # back face: none / mirror / stagger (prototype starts front-only)
    interleave: bool = False  # half B offset half a column radially
    stagger: bool = False  # half B offset half a row vertically (ignored with back=stagger)
    fill: float = 0.0  # emitting size / pitch; 0 = the hardware's value
    rpm: int = 1200
    skew: bool = True
    quantize: bool = True
    view_angle: bool = True  # dim paints by LED direction vs the camera

    def __post_init__(self):
        if self.slices == 0:
            self.slices = self.hw.slices
        if self.fill == 0:
            self.fill = self.hw.led_frac

    def with_hw(self, hw):
        return replace(self, hw=hw, slices=hw.slices, fill=hw.led_frac)

    @property
    def half_stagger(self):
        return self.stagger and self.back != "stagger"

    def groups(self):
        """(face, half, dr, dz, facing) for every face half. Offsets in LED pitches;
        facing +1 = LED points the way the rotor spins, -1 = against."""
        ir = 0.25 if self.interleave else 0.0
        hz = 0.25 if self.half_stagger else 0.0
        faces = [0] if self.back == "none" else [0, 1]
        out = []
        for f in faces:
            fz = 0.0 if self.back != "stagger" else (-0.25 if f == 0 else 0.25)
            for h in (0, 1):
                sgn = -1 if h == 0 else 1
                facing = sgn * (1 if f == 0 else -1)
                out.append((f, h, sgn * ir, sgn * hz + fz, facing))
        return out


def chain_index(hw, side, radius_idx, z):
    """Clocked wiring (DESIGN.md): each lane drives adjacent columns serpentine."""
    radii = hw.columns // 2
    cpl = hw.columns // hw.lanes
    col = np.where(side == 0, radii - 1 - radius_idx, radii + radius_idx)
    cil = col % cpl
    row = np.where(cil % 2 == 0, z, hw.rows - 1 - z)
    return cil * hw.rows + row


class Volume:
    """Voxel positions in pattern units. Patterns read x, y, z, r, phi, ri, zi, R, px."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        hw = cfg.hw
        self.hw = hw
        self.slices = S = cfg.slices
        self.radii = hw.columns // 2
        self.rows = hw.rows
        self.px = H_UNITS / hw.rows
        self.R = self.radii * self.px
        self.H = H_UNITS

        s0, ri0, z0 = (a.ravel() for a in np.meshgrid(np.arange(S), np.arange(self.radii),
                                                      np.arange(hw.rows), indexing="ij"))
        n = s0.size
        groups = cfg.groups()
        keys = sorted({(dr, dz) for _, _, dr, dz, _ in groups})
        self.position_sets = keys
        block = {k: i * n for i, k in enumerate(keys)}

        s = np.tile(s0, len(keys))
        ri = np.tile(ri0, len(keys))
        zi = np.tile(z0, len(keys))
        dr = np.repeat([k[0] for k in keys], n)
        dz = np.repeat([k[1] for k in keys], n)
        self.ri, self.zi = ri, zi
        self.r = (ri + 0.5 + dr) * self.px
        self.z = (zi + 0.5 + dz) * self.px
        self.phi = (s + 0.5) / S * 2 * np.pi
        self.x = self.r * np.cos(self.phi)
        self.y = self.r * np.sin(self.phi)
        self.count = self.r.size
        self.rand = np.random.default_rng(7).random(self.count)
        self.points = np.column_stack([self.x, self.y, self.z])

        pv_, side, face, facing = [], [], [], []
        for f, h, gdr, gdz, fc in groups:
            pv_.append(block[(gdr, gdz)] + np.arange(n))
            side.append(np.full(n, h))
            face.append(np.full(n, f))
            facing.append(np.full(n, fc))
        self.p_vox = np.concatenate(pv_)
        self.p_side = np.concatenate(side)
        self.p_face = np.concatenate(face)
        self.p_facing = np.concatenate(facing)

        da = 2 * np.pi / S
        self.p_start0 = s[self.p_vox] * da
        omega = cfg.rpm / 60 * 2 * np.pi
        if hw.driver == "clocked":
            idx = chain_index(hw, self.p_side, ri[self.p_vox], zi[self.p_vox])
            self.p_off = (1 + idx) * 32 / hw.clock_hz * omega
            self.p_len = np.full(self.p_vox.size, da)
        else:
            line = (hw.rows - 1 - zi[self.p_vox]) % hw.scan
            self.p_off = da * line / hw.scan
            self.p_len = np.full(self.p_vox.size, da / hw.scan)

        # Passes per position per revolution, total and per pointing direction.
        per_key = {}
        for _, _, gdr, gdz, fc in groups:
            t = per_key.setdefault((gdr, gdz), [0, 0])
            t[0 if fc > 0 else 1] += 1
        self.passes = min(a + b for a, b in per_key.values())
        self.passes_dir_best = min(max(a, b) for a, b in per_key.values())
        self.passes_dir_worst = min(min(a, b) for a, b in per_key.values())

    def radial_positions(self):
        return len({k[0] for k in self.position_sets}) * self.radii

    def row_positions(self):
        return len({k[1] for k in self.position_sets}) * self.rows


def quantize(c, hw):
    if hw.driver == "hub75":
        m = (1 << hw.bits) - 1
        return np.floor(c * m + 0.5) / m
    q = np.empty_like(c)  # clocked: RGB565 framebuffer
    q[:, 0] = np.floor(c[:, 0] * 31 + 0.5) / 31
    q[:, 1] = np.floor(c[:, 1] * 63 + 0.5) / 63
    q[:, 2] = np.floor(c[:, 2] * 31 + 0.5) / 31
    return q


def view_gain(vol, cam):
    """Brightness of each paint as seen from camera position `cam`.
    flat: cosine falloff from the LED's pointing direction, floored at the edge-on level.
    dome: a uniformly glowing hemisphere; seen brightness follows its projected area,
          (1 + cos) / 2: 1 head-on, 0.5 edge-on, 0 from behind the board."""
    a = vol.p_start0 + vol.p_off + vol.p_len / 2
    r = vol.r[vol.p_vox]
    z = vol.z[vol.p_vox]
    px, py = r * np.cos(a), r * np.sin(a)
    tx, ty = -np.sin(a) * vol.p_facing, np.cos(a) * vol.p_facing
    dx, dy, dz = cam[0] - px, cam[1] - py, cam[2] - z
    d = np.sqrt(dx * dx + dy * dy + dz * dz)
    cos = (tx * dx + ty * dy) / d
    if vol.hw.emission == "dome":
        return (1 + cos) / 2
    floor = vol.hw.side_emit
    return floor + (1 - floor) * np.clip(cos, 0, 1)


def streak_mesh(vol: Volume, colors, paint_gain=None, threshold=0.03):
    """Lit streaks for an (N, 3) voxel colour array, as one PolyData (or None)."""
    cfg, hw = vol.cfg, vol.hw
    c = np.clip(colors, 0, 1)
    if cfg.quantize:
        c = quantize(c, hw)
    pc = c[vol.p_vox]
    if paint_gain is not None:
        pc = pc * paint_gain[:, None]
    sel = pc.max(axis=1) > threshold
    if not sel.any():
        return None
    pv_idx = vol.p_vox[sel]
    pc = pc[sel]
    off = vol.p_off[sel]
    if not cfg.skew and hw.driver == "clocked":
        off = np.zeros_like(off)
    a0 = vol.p_start0[sel] + off
    alen = vol.p_len[sel]
    r = vol.r[pv_idx]
    z = vol.z[pv_idx]
    h = cfg.fill * vol.px / 2
    K = 2 if cfg.slices < 192 and hw.driver == "clocked" else 1
    N = a0.size

    ang = a0[:, None] + alen[:, None] * np.arange(K + 1)[None, :] / K
    ca, sa = np.cos(ang), np.sin(ang)
    corners = [(-h, -h), (h, -h), (h, h), (-h, h)]
    pts = np.empty((N, K + 1, 4, 3))
    for k, (dr, dz) in enumerate(corners):
        rr = (r + dr)[:, None]
        pts[:, :, k, 0] = rr * ca
        pts[:, :, k, 1] = rr * sa
        pts[:, :, k, 2] = (z + dz)[:, None]
    pts = pts.reshape(-1, 3)

    quads = []
    for j in range(K):
        a, b = j * 4, (j + 1) * 4
        for k in range(4):
            k2 = (k + 1) % 4
            quads.append([a + k, b + k, b + k2, a + k2])
    quads.append([0, 1, 2, 3])
    quads.append([K * 4, K * 4 + 3, K * 4 + 2, K * 4 + 1])
    per = np.array(quads)
    base = (np.arange(N) * (K + 1) * 4)[:, None, None]
    faces = (base + per[None, :, :]).reshape(-1, 4)
    cells = np.hstack([np.full((faces.shape[0], 1), 4), faces]).ravel()

    mesh = pv.PolyData(pts, cells)
    mesh.cell_data["rgb"] = np.repeat((pc * 255).astype(np.uint8), per.shape[0], axis=0)
    return mesh


def camera_for(vol, view="iso"):
    k = max(1.0, vol.R / 16)
    return {
        "iso": [(58 * k, -58 * k, 34 + 6 * k), (0, 0, 14), (0, 0, 1)],
        "side": [(0, -80 * k, 16), (0, 0, 16), (0, 0, 1)],
        "top": [(0, 0, 90 * k), (0, 0, 16), (0, 1, 0)],
        "close": [(22, -22, 22), (6, -2, 18), (0, 0, 1)],
    }[view]


def setup_scene(pl, vol, view="iso"):
    pl.set_background("black")
    for zz in (0, vol.H):
        ring = pv.Circle(radius=vol.R + 0.3, resolution=128).translate((0, 0, zz), inplace=False)
        pl.add_mesh(ring.extract_feature_edges(), color="#2a2a36", line_width=1, reset_camera=False)
    pl.add_mesh(pv.Disc(center=(0, 0, -0.6), inner=0, outer=vol.R + 3, c_res=96), color="#0e0e13",
                reset_camera=False)
    pl.enable_depth_peeling(number_of_peels=6)
    pl.camera_position = camera_for(vol, view)


def draw(pl, vol, colors, paint_gain=None, name="vox"):
    """Draws the volume as seen from the plotter's current camera."""
    if vol.cfg.view_angle:
        g = view_gain(vol, pl.camera_position[0])
        paint_gain = g if paint_gain is None else paint_gain * g
    mesh = streak_mesh(vol, colors, paint_gain)
    if mesh is None:
        pl.remove_actor(name, render=False)
    else:
        pl.add_mesh(mesh, scalars="rgb", rgb=True, lighting=False, name=name, reset_camera=False,
                    show_scalar_bar=False, opacity=OPACITY)


def budget(vol):
    """Per-slice timing and memory for the configured hardware."""
    cfg, hw = vol.cfg, vol.hw
    own_data_faces = 2 if cfg.back == "stagger" else 1
    leds_face = hw.columns * hw.rows
    b = {
        "slice_us": 1e6 / (cfg.rpm / 60 * cfg.slices),
        "distinct_leds": leds_face * own_data_faces,
        "leds_total": leds_face * (1 if cfg.back == "none" else 2),
    }
    if hw.driver == "clocked":
        per_lane = hw.columns // hw.lanes * hw.rows
        b["data_us"] = (1 + per_lane + math.ceil(per_lane / 64)) * 32 / hw.clock_hz * 1e6
        b["lanes"] = hw.lanes * own_data_faces
        b["lane_note"] = "parallel-out PIO (8 lanes/SM)" if b["lanes"] > 12 else "1 PIO SM per lane"
    else:
        b["data_us"] = hw.scan * hw.bits * (hw.columns // hw.chains) / hw.clock_hz * 1e6
        b["lanes"] = hw.chains * own_data_faces
        b["lane_note"] = "HUB75 inputs"
    b["pack_us"] = b["distinct_leds"] * PACK_CYCLES_PER_LED / CPU_HZ * 1e6
    b["fb_kb"] = vol.count * 2 * 2 / 1024  # RGB565, double buffered
    return b


def summary(vol):
    cfg, hw = vol.cfg, vol.hw
    rps = cfg.rpm / 60
    b = budget(vol)
    ok = lambda good: "OK" if good else "TOO SLOW"
    rim = 2 * math.pi * vol.radii / cfg.slices
    if hw.driver == "clocked":
        colour, lit = "RGB565", "whole slice"
        max_off = (1 + hw.columns // hw.lanes * hw.rows) * 32 / hw.clock_hz * rps * 360
        skew = f"latch skew <= {max_off:.2f} deg"
    else:
        colour, lit = f"{hw.bits}-bit", f"1/{hw.scan} slice"
        skew = f"scan offset <= {(hw.scan - 1) / hw.scan * 360 / cfg.slices:.2f} deg"
    fb_fit = "fits" if b["fb_kb"] <= SRAM_KB - 40 else "DOES NOT FIT"
    return (
        f"{hw.name}: {hw.note}\n"
        f"back face: {cfg.back}   {hw.columns * hw.pitch_mm:.0f} mm dia x {hw.rows * hw.pitch_mm:.0f} mm,"
        f" pitch {hw.pitch_mm} mm, {b['leds_total']:,} LEDs ({b['distinct_leds']:,} with own data)\n"
        f"grid {vol.radial_positions()} radii x {vol.row_positions()} rows x {cfg.slices} slices"
        f" = {vol.count:,} voxels, rim streak {rim:.2f} pitch\n"
        f"@{cfg.rpm} RPM refresh per position: {vol.passes * rps:.0f} Hz total,"
        f" {vol.passes_dir_best * rps:.0f} / {vol.passes_dir_worst * rps:.0f} Hz from best / worst viewing side\n"
        f"slice {b['slice_us']:.0f} us | data {b['data_us']:.0f} us on {b['lanes']} lanes ({b['lane_note']})"
        f" {ok(b['data_us'] <= b['slice_us'])} | pack {b['pack_us']:.0f} us @150MHz"
        f" {ok(b['pack_us'] <= b['slice_us'])}\n"
        f"framebuffer x2 {b['fb_kb']:.0f} KB of {SRAM_KB} KB SRAM: {fb_fit}\n"
        f"LED lit {lit}, {skew}, colour {colour}, viewing angle {'on' if cfg.view_angle else 'off'}\n"
        f"{gap_text(vol)}"
    )


def gaps_mm(vol):
    """Dark gap between neighbouring voxels: (vertical, radial, along spin at rim), in mm."""
    cfg, hw = vol.cfg, vol.hw
    p, f = hw.pitch_mm, cfg.fill
    vstep = 0.5 if (cfg.half_stagger or cfg.back == "stagger") else 1.0
    rstep = 0.5 if cfg.interleave else 1.0
    arc = 2 * math.pi * vol.radii * p / cfg.slices
    spin = 0.0 if hw.driver == "clocked" else arc * (1 - 1 / hw.scan)
    return max(0.0, vstep - f) * p, max(0.0, rstep - f) * p, spin


def gap_text(vol):
    v, r, s = gaps_mm(vol)
    return (f"glow {vol.cfg.fill * vol.hw.pitch_mm:.1f} mm on {vol.hw.pitch_mm} mm pitch -> gaps:"
            f" vertical {v:.2f} mm, radial {r:.2f} mm, along spin {s:.2f} mm")
