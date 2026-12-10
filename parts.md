# Parts List

Volumetric POV display. See `DESIGN.md` for the reasoning behind each choice.

Costs are rough estimates (2026-12). Adafruit's price is from its listing; the rest are
typical Amazon prices, which vary. Confirm current prices and specs before buying.

- **Parts:** shared infrastructure, bought once and used by both builds. It is sized for
  the final 2048-LED rotor.
- **Prototype:** what's added to make the 16×16 prototype (building now).
- **Final:** what's added later to upgrade to the full 32×32 display.

## Parts

| Part | Qty | Spec / notes | Rough cost |
|---|---|---|---|
| Raspberry Pi Pico 2 | 1 | RP2350, mounted on the rotor. Generates the image and drives the LEDs | $6–12 |
| 74HCT245 octal buffer | 10-pack | 3.3 V → 5 V level shift for lane signals. Prototype uses 2, final uses 4 | $8–10 |
| Hall sensor | 2 (1 + spare) | DRV5023 (FA/AJ) or A3144-type, active low, on the rotor at GPIO 22. Not the DRV5032: it samples at only 5–80 Hz and misses the magnet at 20 rev/s | — |
| Small neodymium magnet | 2 (1 + spare) | Fixed to the base, passes the hall sensor once per rev | ~$8 (with sensors) |
| Power supply, 24 V ~150 W | 1 | Base side | $25–35 |
| Buck converter 24 V → 5 V, 10–15 A | 1 | On the rotor. Sized for the final build's ~5–8 A limit | $15–30 |
| Slip ring | 1 | **Rated ≥1000 RPM** (check the datasheet), ≥10 A, 2+ circuits (power only), through-bore preferred. Avoid ~300 RPM capsule rings | $60–150 |
| BLDC motor + driver | 1 | 57 mm, 24 V, with speed-control driver; direct drive at 1200 RPM | $50–90 |
| Shaft, bearings, coupler, rotor hub | set | Sized for the final rotor (~150–250 g) | $25–40 |
| Acrylic tube | 1 | ~150 mm diameter × ~200 mm; fully encloses the rotor | $30–60 |
| Base frame + fasteners | set | Aluminium extrusion or plywood | $30–50 |
| Panel carrier plate | 1 | Sized for the 32 × 32 boards (~100 × 100 mm); the prototype grids mount centred | — |
| Capacitors | assorted | 1000 µF+ low-ESR bulk on the rotor 5 V rail, plus 0.1 µF decoupling | — |
| Wire, connectors, fuse | set | Silicone wire, XT30 connectors, inline fuse on the 24 V side | $25–35 (with capacitors) |
| Balancing weights | set | Small screws/washers to balance the rotor | — |
| Diffused UV resin + UV torch | 1 | For dome lenses over each LED | $15–25 (with weights) |
| **Subtotal** | | | **~$300–540** |

## Prototype

16 × 16 LEDs per face, 51 mm diameter × 51 mm, 8 radii × 16 rows × 64 slices. Front face
first; the back face is optional and needs no firmware change.

| Part | Qty | Spec / notes | Rough cost |
|---|---|---|---|
| [Adafruit DotStar High Density 8x8 Grid](https://www.adafruit.com/products/3444) | 4 | APA102-2020, 1" boards, 3.048 mm pitch (4.064 mm across a butted seam); 2 × 2 = 16 × 16. One lane per grid on GPIO 0–7 | ~$100–110 |
| Adafruit DotStar 8x8 Grid (back face, optional) | +4 | Wired to the same lane signals through the 74HCT245s; raises per-viewer refresh from 20 to 40 Hz | +~$100–110 |
| **Subtotal** | | | **~$100–110** (front only), **~$200–220** (with back face) |

**Prototype total (Parts + Prototype): ~$400–650 front only, ~$500–760 with back face.**

Checked from Adafruit's board file: butted grids leave 4.064 mm across the seam instead of 3.048 mm (see `hardware/schematics/adafruit-dotstar-8x8-grid/NOTES.md`).
A small seam is fine for a prototype.

## Final

32 × 32 LEDs per face, 96 mm diameter × 96 mm, 16 radii × 32 rows × 128 slices, with a
mirrored back face. Reuses everything in **Parts**. The prototype grids are retired, or
kept for bench testing.

| Part | Qty | Spec / notes | Rough cost |
|---|---|---|---|
| LED panel PCB, 32 × 32 at 3 mm pitch | 2 | Custom board (front + back faces), 8 lanes × 128 LEDs serpentine; assembled by a PCB house (e.g. JLCPCB) | ~$100–200 (boards + assembly) |
| HD107S-2020 LEDs (or APA102/SK9822-2020) | 2048 + ~5% spares | Fitted by the PCB house. ~$80–100 per 1000 bulk, ~$270 per 1000 retail | ~$200–550 |
| Diffused UV resin (top-up) | 1 | Domes for 2048 LEDs | $15–30 |
| **Subtotal** | | | **~$315–780** |

**Firmware change:** geometry constants (32 × 32, 128 slices) and 4 → 8 lanes. Same pins
otherwise (lanes on GPIO 0–15).

## Optional: Games

| Part | Qty | Spec / notes | Rough cost |
|---|---|---|---|
| Raspberry Pi Zero 2 W + microSD | 1 | On the rotor; runs the game and sends frames to the Pico 2 over SPI | $20–25 |
| Bluetooth gamepad | 1 | Pairs with the Pi Zero 2 W | $20–30 |
| **Subtotal** | | | **~$40–55** |
