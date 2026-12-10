"""Pattern viewer for the POV spinner, drawn as the hardware would look (see display.py).

Run (from sim/):  uv run pov_sim.py [--hw hub75-p2-64x64] [--pattern world]
                  uv run pov_sim.py --shot out.png
"""

import argparse
import math

import numpy as np
import pyvista as pv

import display
from display import PROFILES, Config, Volume
from patterns import PATTERNS

SLICE_OPTIONS = [64, 100, 128, 160, 192, 200, 256, 320, 400]


class Viewer:
    def __init__(self, pl, cfg, pattern=0, slow=False, view="iso"):
        self.pl = pl
        self.cfg = cfg
        self.pattern = pattern
        self.slow = slow
        self.grid = False
        self.view = view
        self.rps_slow = 0.25
        self.t = 0.0
        self.rebuild(scene=True)

    def rebuild(self, scene=False):
        self.vol = Volume(self.cfg)
        if scene:
            self.pl.clear_actors()
            display.setup_scene(self.pl, self.vol, self.view)
        self.pl.remove_actor("grid", render=False)
        if self.grid:
            self.pl.add_mesh(pv.PolyData(self.vol.points), color="#2a2a33", point_size=1.5, name="grid",
                             reset_camera=False)

    def draw(self):
        v = self.vol
        colors = PATTERNS[self.pattern][1](v, self.t)
        gain = None
        if self.slow:
            theta = self.t * self.rps_slow * 2 * np.pi
            blade = theta + np.where(v.p_side == 0, np.pi, 0.0)
            gain = np.exp(-((blade - v.p_start0) % (2 * np.pi)) / 0.6)
            plane = pv.Plane(center=(0, 0, v.H / 2), direction=(-math.sin(theta), math.cos(theta), 0),
                             i_size=v.H, j_size=2 * v.R)
            self.pl.add_mesh(plane, color="#8899ff", opacity=0.1, name="blade", reset_camera=False)
        else:
            self.pl.remove_actor("blade", render=False)
        display.draw(self.pl, v, colors, gain)
        self.pl.add_text(self.text(), name="stats", position="upper_left", font_size=9, color="#d8d8e0")

    def text(self):
        return (
            f"pattern {PATTERNS[self.pattern][0]}   mode {'slow motion' if self.slow else 'full speed'}\n"
            + display.summary(self.vol)
            + "\n\n1-6 pattern  h hardware  b back face  n slices  l radial interleave  t half stagger  v viewing angle\n"
            ", . LED glow size   g grid  m slow-mo  j/k speed  [ ] RPM  x skew  c colour quantise"
        )

    def step(self, _=None):
        self.t += 1 / 30
        self.draw()

    def bind(self):
        pl, cfg = self.pl, self.cfg
        names = list(PROFILES)
        for i in range(len(PATTERNS)):
            pl.add_key_event(str(i + 1), lambda i=i: self._set(self, pattern=i))

        def next_hw():
            self.cfg = cfg_ = self.cfg.with_hw(PROFILES[names[(names.index(self.cfg.hw.name) + 1) % len(names)]])
            self.rebuild(scene=True)
            self.draw()

        def next_slices():
            opts = SLICE_OPTIONS
            cur = self.cfg.slices
            self._set(self.cfg, rebuild=True, slices=next((s for s in opts if s > cur), opts[0]))

        pl.add_key_event("h", next_hw)
        pl.add_key_event("n", next_slices)
        pl.add_key_event("l", lambda: self._set(self.cfg, rebuild=True, interleave=not self.cfg.interleave))
        pl.add_key_event("t", lambda: self._set(self.cfg, rebuild=True, stagger=not self.cfg.stagger))
        pl.add_key_event("b", lambda: self._set(self.cfg, rebuild=True, back=display.BACK_MODES[
            (display.BACK_MODES.index(self.cfg.back) + 1) % len(display.BACK_MODES)]))
        pl.add_key_event("v", lambda: self._set(self.cfg, view_angle=not self.cfg.view_angle))
        pl.add_key_event("comma", lambda: self._set(self.cfg, fill=max(0.2, round(self.cfg.fill - 0.05, 2))))
        pl.add_key_event("period", lambda: self._set(self.cfg, fill=min(1.0, round(self.cfg.fill + 0.05, 2))))
        pl.add_key_event("bracketleft", lambda: self._set(self.cfg, rebuild=True, rpm=max(300, self.cfg.rpm - 300)))
        pl.add_key_event("bracketright", lambda: self._set(self.cfg, rebuild=True, rpm=min(3600, self.cfg.rpm + 300)))
        pl.add_key_event("x", lambda: self._set(self.cfg, skew=not self.cfg.skew))
        pl.add_key_event("c", lambda: self._set(self.cfg, quantize=not self.cfg.quantize))
        pl.add_key_event("g", lambda: self._set(self, rebuild=True, grid=not self.grid))
        pl.add_key_event("m", lambda: self._set(self, slow=not self.slow))
        pl.add_key_event("j", lambda: self._set(self, rps_slow=max(0.05, self.rps_slow / 1.5)))
        pl.add_key_event("k", lambda: self._set(self, rps_slow=min(3.0, self.rps_slow * 1.5)))

    def _set(self, obj, rebuild=False, **kw):
        for k, val in kw.items():
            setattr(obj, k, val)
        if rebuild:
            self.rebuild()
        self.draw()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hw", default=display.DEFAULT_HW, choices=list(PROFILES))
    ap.add_argument("--pattern", default="tree", choices=[p[0] for p in PATTERNS])
    ap.add_argument("--slices", type=int, default=0, help="0 = hardware default")
    ap.add_argument("--interleave", action="store_true", help="offset side B half a column radially")
    ap.add_argument("--stagger", action="store_true", help="offset half B half a row vertically")
    ap.add_argument("--back", default="none", choices=display.BACK_MODES, help="back face mode")
    ap.add_argument("--no-view-angle", action="store_true", help="ignore LED viewing angle")
    ap.add_argument("--fill", type=float, default=0.0, help="LED glow size / pitch (0 = profile value)")
    ap.add_argument("--rpm", type=int, default=1200)
    ap.add_argument("--slow", action="store_true", help="show the blade sweeping in slow motion")
    ap.add_argument("--shot", help="render one frame to this PNG and exit")
    ap.add_argument("--time", type=float, default=2.0, help="animation time for --shot")
    ap.add_argument("--camera", choices=["iso", "side", "top", "close"], default="iso")
    args = ap.parse_args()

    cfg = Config(hw=PROFILES[args.hw], slices=args.slices, interleave=args.interleave, stagger=args.stagger,
                 back=args.back, view_angle=not args.no_view_angle,
                 fill=args.fill, rpm=args.rpm)
    pl = pv.Plotter(off_screen=bool(args.shot), window_size=(1100, 900), title="POV volumetric sim")
    viewer = Viewer(pl, cfg, [p[0] for p in PATTERNS].index(args.pattern), args.slow, args.camera)
    if args.shot:
        viewer.t = args.time
        viewer.draw()
        pl.screenshot(args.shot)
        return
    viewer.bind()
    viewer.draw()
    pl.add_timer_event(max_steps=10**9, duration=33, callback=viewer.step)
    pl.show()


if __name__ == "__main__":
    main()
