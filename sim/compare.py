"""Side-by-side comparison of hardware profiles showing the same pattern, at true relative size.

Run (from sim/):  uv run compare.py [--pattern world] [--camera close]
                  uv run compare.py --shot compare.png
Views are framed at true physical scale relative to each other. --link makes the mouse
move all views together (they then share one camera, so the scale difference is lost).
"""

import argparse

import pyvista as pv

import display
from display import PROFILES, Config, Volume
from patterns import PATTERNS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pattern", default="tree", choices=[p[0] for p in PATTERNS])
    ap.add_argument("--hw", nargs="+", default=list(PROFILES), choices=list(PROFILES))
    ap.add_argument("--rpm", type=int, default=1200)
    ap.add_argument("--stagger", action="store_true", help="offset half B half a row vertically")
    ap.add_argument("--back", default="none", choices=display.BACK_MODES)
    ap.add_argument("--backs", nargs="+", choices=display.BACK_MODES,
                    help="compare back-face modes on the first --hw profile instead of profiles")
    ap.add_argument("--patterns", nargs="+", choices=[p[0] for p in PATTERNS],
                    help="show several patterns on the first --hw profile instead of profiles")
    ap.add_argument("--time", type=float, default=2.0)
    ap.add_argument("--camera", choices=["iso", "side", "top", "close"], default="iso")
    ap.add_argument("--shot", help="render to this PNG and exit")
    ap.add_argument("--link", action="store_true", help="link cameras (mouse moves all views; loses true scale)")
    args = ap.parse_args()

    pats = dict(PATTERNS)
    # One camera framing for all views, sized for the largest volume, so sizes compare truthfully.
    names = [args.pattern] * 99
    if args.patterns:
        vol = Volume(Config(hw=PROFILES[args.hw[0]], rpm=args.rpm, back=args.back))
        vols, names = [vol] * len(args.patterns), args.patterns
    elif args.backs:
        vols = [Volume(Config(hw=PROFILES[args.hw[0]], rpm=args.rpm, back=b)) for b in args.backs]
    else:
        vols = [Volume(Config(hw=PROFILES[name], rpm=args.rpm, stagger=args.stagger, back=args.back))
                for name in args.hw]
    n = len(vols)
    cols = n if n <= 3 else 2
    rows = (n + cols - 1) // cols
    pl = pv.Plotter(shape=(rows, cols), off_screen=bool(args.shot), window_size=(820 * cols, 700 * rows),
                    title="POV hardware comparison", border_color="#333333")
    mm_per_unit = [v.hw.rows * v.hw.pitch_mm / v.H for v in vols]
    ref = max(range(n), key=lambda i: vols[i].R * mm_per_unit[i])
    pos, focal, up = display.camera_for(vols[ref], args.camera)
    for i, vol in enumerate(vols):
        pl.subplot(i // cols, i % cols)
        display.setup_scene(pl, vol)
        # Smaller physical displays get a proportionally more distant camera.
        k = mm_per_unit[ref] / mm_per_unit[i]
        pl.camera_position = [tuple(f + (p - f) * k for p, f in zip(pos, focal)), focal, up]
        display.draw(pl, vol, pats[names[i]](vol, args.time))
        label = f"pattern: {names[i]}\n" if args.patterns else ""
        pl.add_text(label + display.summary(vol), position="upper_left", font_size=8, color="#d8d8e0")
    if args.link:
        pl.link_views()
    if args.shot:
        pl.screenshot(args.shot)
    else:
        pl.show()


if __name__ == "__main__":
    main()
