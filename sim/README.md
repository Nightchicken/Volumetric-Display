# POV Volume Simulator

A Python/PyVista 3D view of the spinner's voxel volume, drawn as the hardware would look,
for several candidate panels. See `../DESIGN.md` for the numbers behind it.

## Hardware profiles (`display.py`, `--hw`, key `h`)

| Profile | Panel | Size | Grid (radii × rows × slices) |
|---|---|---|---|
| `proto-16x16-dome` (default) / `proto-16x16` | Phase 1 prototype (being built): 2×2 Adafruit DotStar 8x8 grids, 4 lanes | 51 × 51 mm | 8 × 16 × 64 = 8k |
| `apa102-3mm-dome` | full build (chosen for later) | current plan + 2.6 mm diffused dome lens on each LED | 96 × 96 mm | 16 × 32 × 128 = 65k |
| `apa102-3mm` | 2020 clocked LEDs, bare clear lens, 8 lanes | 96 × 96 mm | 16 × 32 × 128 = 65k |
| `apa102-3mm-diffused` | current plan + diffuser film / light guide | 96 × 96 mm | 16 × 32 × 128 = 65k |
| `hd107s-2.2mm` | diffused-lens 2020 LEDs edge to edge, custom board, 12 lanes | 106 × 106 mm | 24 × 48 × 160 = 184k |
| `hub75-p2-64x64` | off-the-shelf P2 sign panel, 1/32 scan, 3-bit colour | 128 × 128 mm | 32 × 64 × 200 = 410k |
| `hub75-p2-2x64x64` | two P2 panels side by side, two HUB75 inputs | 256 × 128 mm | 64 × 64 × 256 = 1M |

Add a profile by adding a `Hardware(...)` entry to `PROFILES`. `led_frac` is the glowing
area's size as a fraction of the LED pitch. It sets the dark gap between voxels.

## Back face and viewing angle (`b`, `v`, `--back`, `--backs`)

The rotor can carry a back face behind the front one: `none` (default, matching the
front-only prototype), `mirror` (wired to the front's
signals) or `stagger` (raised half a row, with its own data). LEDs point along
the spin, so each pass is drawn dimmer the further it points away from the camera. Voxels
in front of and behind the axis look dim (a darker central band). Flat emitters use a
cosine falloff floored at `side_emit` (estimates). Dome LEDs (`emission="dome"`) are modelled
as a uniformly glowing hemisphere: brightness = (1 + cos θ) / 2, i.e. 50% edge-on. That
almost removes the band. The readout shows refresh from the best and
worst viewing side, lanes, CPU packing time, and whether the framebuffer fits in SRAM.

```
uv run compare.py --hw apa102-3mm --backs none mirror stagger --pattern world
uv run pov_sim.py --back stagger
```

## Gaps between voxels

The readout's last line gives the dark gap between neighbouring voxels in mm, vertically,
radially and along the spin.

| Fix | How to try it |
|---|---|
| Bigger glow (diffuser, diffused-lens LEDs) | `apa102-3mm-diffused` / `hd107s-2.2mm` profiles, or `,` / `.` / `--fill 0.9` |
| Side B half a row higher (vertical stagger) | `t` / `--stagger`. Fills vertical gaps; each voxel is drawn once per rev (20 Hz at 1200 RPM) |
| Side B half a column out (radial interleave) | `l` / `--interleave`. Fills radial gaps; same refresh cost |

Clocked LEDs have no gap along the spin, since they're lit for the whole slice. HUB75 panels
leave a gap of ~31/32 of each slice.

## Compare

```
uv run compare.py                    # all profiles, Christmas tree, at true relative size
uv run compare.py --pattern world --camera close
uv run compare.py --hw apa102-3mm apa102-3mm-diffused hd107s-2.2mm --camera close
uv run compare.py --stagger --camera close   # all profiles with side B offset half a row
uv run compare.py --hw proto-16x16-dome --back none --patterns tree world sphere helix   # one panel, several patterns
```

## Run

```
cd sim
uv run pov_sim.py                          # interactive window, Christmas tree
uv run pov_sim.py --pattern world          # blocky voxel world
uv run pov_sim.py --pattern rings --slow   # alignment pattern, blade in slow motion
uv run pov_sim.py --hw hub75-p2-64x64      # pick the hardware profile
uv run pov_sim.py --shot tree.png          # render one frame to a PNG and exit
```

The big profiles (400k–1M voxels) animate slowly. Use `--shot` or `compare.py` for them.

Other options: `--slices N`, `--back none|mirror|stagger`, `--no-view-angle`, `--interleave`,
`--stagger`, `--fill F`, `--rpm N`,
`--camera iso|side|top|close`, `--time T` (animation time for `--shot`).
The first `uv run` creates `.venv` and installs numpy + pyvista from `pyproject.toml`.

## What "looks like the hardware" means (`display.py`)

- **Streaks, not dots:** a clocked LED stays lit for its whole slice while the panel
  turns, so each voxel is a short arc: 0.79 LED pitch long at the rim with 128 slices, and
  tiny near the axis.
- **HUB75 scan:** a HUB75 panel lights one scan line at a time, so each voxel is lit for
  only 1/32 of its slice. It shows as a short dash, at an angle offset set by its row, and
  colour is limited to a few bits per channel.
- **Real size:** each streak's cross-section is the LED's emitting area (`led_frac` in the
  profile), so the dark gaps between LEDs show. The values are estimates; set them from
  the datasheets.
- **Latch skew:** each LED updates when its 32 bits reach it along the chain, so the
  streak is shifted by up to ~1.5° at 1200 RPM with a 20 MHz clock. It follows the
  DESIGN.md wiring (8 lanes, 4 columns serpentine per lane).
- **One paint per pass:** each half of each face that passes a voxel draws its own streak,
  with its own skew and pointing direction: 2 per voxel with one face, 4 with a mirrored
  back face. Staggered back faces, half stagger and interleave split positions between
  faces or halves.
- **Colour depth:** clocked profiles quantise to RGB565, as the firmware stores it;
  HUB75 profiles quantise to their bit depth.
- **See-through:** streaks are semi-transparent, so the far side shows through the near
  side, as on the real display.
- **Viewing angle:** each pass is dimmed by the angle between its LED's direction and the
  camera.
- **Not modelled:** flicker itself (the readout gives the refresh rates), and the physical
  thickness between front and back faces.

## Keys

| Key | Action |
|---|---|
| 1–6 | Pattern: tree, sphere, helix, wave, rings, world |
| h | Cycle hardware profile |
| n | Cycle slices per revolution (64 … 400) |
| l | Toggle radial interleave (side B half a column out) |
| t | Toggle half stagger (half B of each face half a row up) |
| b | Cycle back face: none / mirror / stagger |
| v | LED viewing angle on/off |
| , / . | LED glow size smaller / larger (fill = glow / pitch) |
| [ / ] | RPM (affects skew, refresh rate and slice-time check) |
| x | Latch skew on/off |
| c | Colour quantisation on/off |
| g | Faint grid of every voxel position |
| m | Slow motion: blade sweeping with a persistence trail |
| j / k | Slower / faster slow motion |

The upper-left readout shows:
- physical size and LED count
- grid and voxel count
- rim streak length
- refresh per voxel
- slice time against the time to send one slice of data (OK or TOO SHORT)
- how long each LED is lit
- skew
- colour depth
- glow size and the vertical / radial / along-spin gaps in mm

## Patterns (`patterns.py`)

- **tree:** a three-tier cone, spiral gold garland, twinkling ornaments, a turning star,
  a trunk, and falling snow
- **sphere / helix / wave:** simple animated shapes. The helix (DNA double strand) scales
  to the panel. It makes ~1.8 turns on 32 rows and 1 turn on the 16-row prototype, which
  is the most that stays continuous there. Its strand width is measured in LED pitches and
  it sits on a ring centre
- **rings:** radius rings, a red angle-0 line and white edge rows, for setting the hall
  sensor phase offset
- **world:** blocky voxel terrain on 2×2×2-pitch blocks (grass, dirt, stone, sand, a
  shimmering pond, trees, drifting clouds). Only blocks with an open face light up, since
  the display is see-through; the cylinder wall shows a cut-away of the layers.
