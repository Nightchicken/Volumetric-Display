# Volumetric Display: POV Spinner Design

A flat LED panel spins about a vertical axis through its centre. Each LED's colour is
updated many times per revolution, so the swept cylinder appears to hold a 3D image.
The firmware is bare-metal Zig on an RP2350 (Pico 2) riding on the rotor.

## Requirements

| Requirement | Target |
|---|---|
| Volume | Cylinder ~96 mm Ø × ~96 mm tall |
| Resolution | 128 slices/rev × 16 radii × 32 heights (65,536 voxels) |
| Refresh | 20 rev/s (1200 RPM). With a mirrored back face, each voxel gets 4 passes per rev, 2 pointing each way round → 40 Hz seen from any side (see "Back face options") |
| Colour | 24-bit LED, RGB565 framebuffer, gamma corrected |
| Safety | Fully enclosed rotor (acrylic tube or dome), balanced, LEDs blank when stopped |

## Architecture

```
 base (stationary)                         rotor (spinning)
 ┌──────────────────┐   slip ring /        ┌────────────────────────────────────────┐
 │ 12–24 V PSU      │═══ rotary xfmr ═════▶│ buck 5 V ─▶ LEDs, Pico 2               │
 │ motor + ESC      │                      │ Pico 2: core1 renders, core0 outputs   │
 │ magnet (fixed)   │ ◀ ─ hall sensor ─ ─ ─│ 8 × PIO lanes ─▶ 74HCT245 ─▶ LED panel │
 └──────────────────┘                      └────────────────────────────────────────┘
```

### Panel geometry

- 32 columns × 32 rows. The axis runs between columns 15 and 16, so columns 0–15 are
  **side A** and 16–31 are **side B** (radius = distance from the axis in columns).
- Side B shows slice θ and side A shows slice θ + 180°.
- **LEDs point along the spin**, perpendicular to the panel. Half B of a face points one
  way round and half A the other, so one face gives each voxel one pass in each direction
  per rev. A viewer mostly sees only the pass pointing towards them, so a single face is
  effectively 20 Hz at 1200 RPM. A back face fixes this (see "Back face options").
- **Viewing angle:** voxels directly in front of and behind the axis (as you look at it)
  are lit while the panel is edge-on to you, with their LEDs pointing sideways. Bare LEDs
  make a dark vertical band through the middle (~5% brightness edge-on).
- **Default: a diffused (milky) dome lens on each LED**, ~2.6 mm on the 3 mm pitch. A
  glowing hemisphere looks about 50% as bright edge-on as head-on ((1 + cos θ) / 2), so
  the band almost disappears, and the larger glow cuts the gaps to ~0.4 mm. The dome must
  be diffused; a clear dome centred on the die barely changes the emission pattern.
  Costs:
  - domes stick out ~1.3 mm per face, which adds air drag and noise at 1200 RPM
  - light spills slightly into neighbouring voxels
  - they need a dome option (e.g. moulded lens caps, or dispensed diffused epoxy)
- Wiring: 8 lanes, and each lane drives 4 adjacent columns serpentine (128 LEDs per
  lane). Data enters at the bottom of the lane's first column.

### Why APA102-class LEDs (HD107S / SK9822 / APA102)

WS2812 needs ~30 µs per LED and has a slow PWM, so 128 LEDs per slice would not fit.
Clocked LEDs take an external clock: at 20 MHz, one lane frame of
(1 start + 128 LEDs + 2 end) words × 32 bits takes **~210 µs**. That fits inside one
slice time:

```
slice time = 1 / (20 rev/s × 128 slices) = 390 µs
```

The HD107S is preferred: it accepts a 30–40 MHz clock and has a high PWM frequency.
Low PWM frequency shows up as dashed arcs on a POV display.

**Latch skew:** each LED updates as its data passes, so the last LED in a chain changes
~200 µs after the first (~1.4°, about half a slice). Shorter chains or a faster clock
reduce it.

### Timing budget (per slice, 150 MHz core0)

| Work | Estimate |
|---|---|
| Pack 1024 LEDs (map lookup + gamma LUT + scale) | ~20 cycles/LED → ~140 µs |
| DMA out (runs in parallel with packing the next slice) | ~210 µs |
| Available | 390 µs |

Core 1 renders a full frame: 65,536 voxels at 40 fps is ~57 cycles per voxel, so keep
patterns cheap or render only the parts that change.

## Firmware Plan

| Module | Job |
|---|---|
| startup | Vector table, IMAGE_DEF block, copy `.data`, zero `.bss`, enable FPU, call main |
| clocks | XOSC 12 MHz → PLL_SYS (VCO 1500 MHz, /5 /2) → clk_sys 150 MHz |
| timer | 1 MHz TIMER0 tick for timestamps |
| rotor | Hall pulse → filtered period → predicted slice index; reject bounce; "stopped" timeout |
| leds | 8 PIO state machines (clock + data each) + 8 DMA channels, double-buffered lane frames |
| geometry | Map from LED chain position to (side, radius, z), precomputed at comptime |
| framebuffer | Two RGB565 polar frames `[slice][radius][z]` (~128 KB each); swap only at the hall pulse |
| patterns | Test rings (angle-0 marker for alignment), sphere, helix, tilted plane |
| multicore | Launch core 1 through the SIO FIFO handshake |

**Core 0 loop:** poll the hall GPIO → update the rotor model → when the slice index
changes, wait for DMA to finish → start DMA of the packed buffer → pack the next slice.
At the hall pulse, swap framebuffers if core 1 has published one. When the rotor is
stopped, send black.

### Pins (Pico 2; avoids the GPIOs Pico 2 W uses for wireless)

| GPIO | Use |
|---|---|
| 0–7 | Lanes 0–3 (data = even, clock = odd), PIO0 SM0–3 |
| 8–15 | Lanes 4–7, PIO1 SM0–3 |
| 22 | Hall sensor (active low, pull-up) |

### RP2350 bare-metal gotchas

- **Boot:** the boot ROM needs an IMAGE_DEF block in the first 4 KB of flash. The
  minimal Arm secure executable block is the five words
  `0xffffded3, 0x10210142, 0x000001ff, 0x00000000, 0xab123579`. With no
  VECTOR_TABLE item, the boot ROM uses the vector table at `0x10000000`.
- **Pads reset isolated:** clear the `ISO` bit (bit 8) in `PADS_BANK0.GPIOn` after
  setting `FUNCSEL`, or the pin does nothing.
- **TIMER0 needs a tick source:** set `TICKS.TIMER0_CYCLES = 12` and enable it.
  Without this, the timer does not count.
- **Clock divider format changed from the RP2040:** `CLK_x_DIV` is 16.16 (int 31:16).
- **DMA CTRL fields moved from the RP2040:** CHAIN_TO is bits 16:13, TREQ_SEL 22:17,
  BUSY 26. `TRANS_COUNT` bits 31:28 are a mode field (0 = normal).
- **IO_BANK0 interrupts moved:** INTR0 is at 0x230 and PROC0_INTE0 at 0x248.
  Polling the hall pin avoids needing them.
- **FPU:** set CPACR CP10/CP11 (`0xE000ED88 |= 0xF << 20`) on **each** core before
  any float code.
- **APA102 PIO program** (side-set 1): `out pins,1 side 0` = `0x6001`,
  `nop side 1` = `0xb042`. Use autopull at 32 bits, shift left, and join the TX FIFO.
- **UF2:** family ID `0xe48bff59` (RP2350 Arm secure), base `0x10000000`, 256-byte
  payloads. `picotool` is not installed, so either install it or write a small
  converter.

## Power

Worst case is brutal: 2048 LEDs (double-sided) × 60 mA = **~120 A**. Real volumetric
content is mostly dark, but it still needs a limiter:

- Low global 5-bit brightness by default.
- **Frame power limiter:** sum the gamma-corrected channel values over the frame and
  scale the colours so the average per-slice current stays under budget (e.g. 5–8 A at
  5 V).
- Bulk capacitance on the rotor 5 V rail.

### Getting power onto the rotor

| Option | Notes |
|---|---|
| **Slip ring (recommended first)** | Most cheap capsule rings are rated only ~250–300 RPM. Buy one rated ≥1000 RPM. Send 12–24 V and buck it to 5 V on the rotor, which cuts the current through the brushes |
| Inductive / rotary transformer | No wear. Off-the-shelf modules give ~5–10 W; more needs a custom ferrite pot core |
| Battery on the rotor | Simple, but heavy, hard to balance, and limited run time |

## Mechanical

- Motor: a BLDC with ESC (smooth, speed-controllable) or a geared brushed DC motor;
  1200 RPM target.
- Balance the rotor statically and dynamically. Put the Pico 2, buck converter and
  245s symmetric about the axis, or counterweight them.
- The hall sensor rides on the rotor and the magnet is fixed to the base. Set the
  angle offset in firmware.
- Enclose the rotor completely. A 100 mm panel at 1200 RPM has a ~6 m/s tip speed.

## Parts

See **`parts.md`** for the full parts list. It's split into shared infrastructure (Parts), the
16 × 16 prototype, and the final 32 × 32 upgrade, with rough costs.

## Milestones

1. Blink + clocks + timer on a bare Pico 2 (proves boot block, linker script, UF2).
2. One PIO lane driving a short LED strip on the bench.
3. All 8 lanes with DMA; time the slice loop with a scope.
4. Hall sensor + rotor model, tested by spinning the board by hand or with a drill at low speed.
5. Full rotor, enclosure, and alignment test pattern (angle-0 marker, radius rings).
6. Core 1 renderer + patterns; power limiter.
7. Content link (Pico 2 W Wi-Fi or IR) for streaming frames.

## Decision: Dome LEDs + Copied Back Face (2026-12-02)

- **Panel:** 32 × 32 HD107S/APA102-2020 on a 3 mm pitch, each LED under a ~2.6 mm diffused dome
  lens.
- **Back face:** a second identical panel back to back, wired to the same lane signals
  through 74HCT245 buffers. Same positions and data, no firmware change.
- **Result @1200 RPM, 128 slices:**
  - 16 radii × 32 rows × 128 slices
  - ~0.4 mm gaps
  - 40 Hz refresh seen from any side
  - viewing-angle band mostly removed
  - 8 lanes, 210 µs per slice
  - 256 KB double-buffered framebuffer
- **Rejected:** staggered back face (20 Hz per viewer, 16 lanes, framebuffer doesn't fit
  in SRAM; its extra rows would be blurred by the domes anyway), HUB75 (scan gaps, low
  colour depth), packed 2.2 mm board (custom board; revisit if more resolution is wanted).

## Phase 1 Prototype: 16×16 per Face (chosen, 2026-12-03)

**Build this first.** The panel is small, but the motor, power path, slip ring and enclosure
are sized for the full 2048-LED rotor, so the upgrade only swaps the panels.

A small rotor to prove the hard parts before buying 2048 LEDs: motor, slip ring, hall sync,
balancing, PIO/DMA timing, the dome lenses, and the firmware. It uses the same LED type
and nearly the same pitch as the full design, so the firmware carries straight over (only
the geometry constants change).

- **Panel:** 2×2 [Adafruit DotStar High Density 8x8 Grids](https://www.adafruit.com/products/3444)
  per face (APA102-2020, 1" boards, 3.048 mm pitch), so 16 × 16 LEDs. Diffused UV-resin
  domes on each LED, as a test of the dome idea.
- **Lanes:** 4, one per grid (64 LEDs each), on GPIO 0–7. Chaining all four grids on one
  lane also fits (256 LEDs ≈ 416 µs < 781 µs).
- **Back face:** optional. Start with the front face only; a mirrored back face is 4 more
  grids wired to the same signals through the 74HCT245s, with no firmware change.

| @1200 RPM, 64 slices | Front only | Front + mirrored back |
|---|---|---|
| Size | 51 mm Ø × 51 mm | same |
| Grid | 8 radii × 16 rows × 64 slices = 8,192 voxels | same |
| Refresh seen from one side | 20 Hz | 40 Hz |
| Slice / data per slice / packing | 781 / 106 / 34 µs | same |
| Framebuffer ×2 | 32 KB | 32 KB |
| LEDs | 256 | 512 |

**Grid seam (checked from Adafruit's board file):** butted grids leave 4.064 mm across the
seam instead of 3.048 mm, and the spin axis lands on that seam. That's fine for a prototype.
The LEDs are chained in raster order, not serpentine. See
`hardware/schematics/adafruit-dotstar-8x8-grid/NOTES.md`; all reference material is indexed in
`hardware/README.md`.

### Upgrade-ready infrastructure

- **Power:** 24 V supply on the base → slip ring (power only; the image is generated on the
  rotor) → 24 V → 5 V buck on the rotor, rated 10–15 A for the full build. At the full
  build's ~5–8 A (5 V) limit, the slip ring carries only ~2 A at 24 V.
- **Motor:** 57 mm 24 V BLDC with its own speed-control driver, direct drive at 1200 RPM.
  It controls smoothly at low speed (drone motors and ESCs are jerky there), runs from
  the same 24 V supply, and has the torque for the heavier full rotor (~150–250 g).
- **Enclosure:** ~150 mm acrylic tube, sized for the full 96 mm display with domes.
  Bearing and hub sized for the full rotor.
- **Panel mount:** a carrier plate sized for the 32 × 32 boards, with the 2×2 grids
  centred on it.

### Prototype parts and rough cost

Rough estimates. Adafruit's price is from its listing; the others are typical Amazon
prices, which vary.

| Part | Qty | Rough cost |
|---|---|---|
| Adafruit DotStar HD 8x8 Grid | 4 (8 with back face) | ~$100–110 ($200–220) |
| Raspberry Pi Pico 2 | 1 | $6–12 |
| 74HCT245 (10-pack; full build uses 4) | 2 used | ~$8–10 |
| Hall sensor (DRV5023 / A3144; not DRV5032) + magnets | 1 + 1 | ~$8 |
| Buck converter 24 V → 5 V, 10–15 A | 1 | $15–30 |
| 24 V ~150 W power supply | 1 | $25–35 |
| Slip ring, **rated ≥1000 RPM**, ≥10 A, through-bore | 1 | $60–150 (needs a datasheet showing the RPM rating) |
| 57 mm 24 V BLDC motor + driver | 1 | $50–90 |
| Shaft, bearings, coupler, rotor hub | — | $25–40 |
| Acrylic tube ~150 mm × 200 mm | 1 | $30–60 |
| Base frame (aluminium extrusion or plywood) + fasteners | — | $30–50 |
| Capacitors, silicone wire, XT30 connectors, fuse | — | $25–35 |
| Diffused UV resin (domes) + balancing weights | — | $15–25 |
| **Total now** | | **~$400–650** front face only (+~$100–110 for a back face) |

**Later upgrade to 32 × 32:** two panel boards with HD107S-2020 LEDs assembled by a PCB
house (~$300–750) plus dome resin (~$15–30). The firmware changes only its geometry
constants and goes from 4 to 8 lanes.

Power: 256 LEDs could draw ~15 A at full white, so the frame power limiter caps it at ~3 A
(~5 A with the back face).

### Prototype pins (Pico 2)

| GPIO | Use |
|---|---|
| 0–7 | Lanes 0–3 (data = even, clock = odd), one per 8x8 grid, via 74HCT245 |
| 22 | Hall sensor (active low, pull-up) |

The prototype covers milestones 1–6 below.

## Back Face Options

Two faces back to back. "Passes" = times per rev a voxel position is lit; LEDs on the two
halves of a face point opposite ways round, and the back face points opposite to the front.

| Back face | Rows / vertical gap | Refresh per position @1200 RPM | Data per slice | Framebuffer (RGB565 ×2) |
|---|---|---|---|---|
| None | 32 / 1.5 mm | 40 Hz total, **20 Hz** from any one side | 1024 LEDs, 8 lanes, 210 µs | 256 KB ✓ |
| **Mirror** (back wired to front signals; **chosen**) | 32 / 1.5 mm | 80 Hz total, **40 Hz** from any side | 1024 LEDs, 8 lanes, 210 µs | 256 KB ✓ |
| **Staggered** (back raised half a row, own data) | 64 / ~0 | 40 Hz total, **20 Hz** from any side | 2048 LEDs, 16 lanes, 210 µs | **512 KB ✗** |
| Half stagger, single face (halves offset) | 64 / ~0 | 20 Hz, visible from **one side only** | 1024 LEDs | 512 KB ✗ |

Staggered back face needs:
- **16 lanes:** more than the 12 PIO state machines. Use parallel-output PIO, with one SM
  driving 8 data lines and a shared clock (`out pins, 8`), and bit-transpose each slice on
  the CPU.
- **Packing 2048 LEDs per slice:** ~273 µs at 150 MHz of a 391 µs slice. Raise the clock
  or split the work across both cores.
- **Memory:** a 64-row framebuffer is 256 KB per buffer, so double buffering doesn't fit
  in 520 KB SRAM. Options: 8-bit colour (2 × 128 KB), a single buffer (tearing), or a
  Pico 2 board with PSRAM.
- **Refresh trade:** it fills the vertical gaps at the same RPM, but per-viewer refresh
  drops from 40 Hz (mirror) to 20 Hz. Getting 40 Hz back needs 2400 RPM.

Latch skew differs between the two halves of a face, so staggered rows (seen through
different halves) show a slight checkerboard. Firmware can compensate by sampling each
LED's voxel at an angle offset equal to its known latch delay.

## Closing the Gaps Between Voxels

Goal: smaller dark gaps between neighbouring voxels. Clocked LEDs leave no gap along the
spin, because each LED is lit for its whole slice and smears into a continuous streak.
The gaps are vertical (between rows) and radial (between columns). They come from the
LED's glowing area being smaller than its pitch. A clear-lens 2020 LED shows ~1.5 mm of
glow on a 3 mm pitch, which leaves a ~1.5 mm gap.

| Fix | Gap (vertical / radial) | Cost |
|---|---|---|
| Clear-lens 2020 at 3 mm | 1.5 / 1.5 mm | none |
| **Diffused dome lens per LED (default)** | ~0.4 mm | Also fixes the viewing-angle band; drag/noise from domes |
| **Diffuser film or light-guide strip over each LED** | ~0.25 mm | Cheap, no electronics change; some brightness lost; glow is softer and less even than modelled |
| **Diffused-lens 2020 LEDs packed at 2.2 mm** | ~0.33 mm | Custom board, 12 lanes; also 3× the voxels |
| Side B offset half a row (vertical stagger) | 0 vertical | Each voxel drawn once per rev → 20 Hz at 1200 RPM (flicker) unless spun at ~2400 RPM |
| Side B offset half a column (radial interleave) | 0 radial | Same refresh cost |
| HUB75 panels | 1.0 mm, plus ~1.9 mm along the spin | Scan leaves gaps along the spin; worst for this goal |

**Chosen:** diffused dome lens per LED on the current 3 mm plan (see Decision above).

## Simulator

`sim/` is a Python/PyVista 3D view of the voxel volume, drawn as the hardware would look:
- several hardware profiles
- streaks covering the lit part of each slice, sized to the LED's emitting area
- latch skew or scan offset
- colour quantisation
- see-through rendering

Patterns include a Christmas tree, an alignment test, and a blocky voxel world. Run
`cd sim && uv run pov_sim.py`, or `uv run compare.py` for the side-by-side view. See
`sim/README.md`.
