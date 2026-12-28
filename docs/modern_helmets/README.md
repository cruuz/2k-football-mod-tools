# Modern helmets and facemasks (beta 76, EXPERIMENTAL / UNWITNESSED)

The Build tab option **Modern helmets and facemasks** (`modern_helmets`, off in every preset) gives the 2026 league's
Revolution helmet the details of a modern Riddell helmet and current facemasks, and keeps the 2004 equipment for the
classic scenarios.

## What the game has

NFL 2K5 has two selectable helmets and 27 facemasks. All of them live in the common player group (outer 3) and are
shared by every team; a team only supplies the art (`helmet00` for the Standard helmet, `helmet02` for the
Revolution, 256 x 256 P8).

| Slot | Roster field | Close up (`hi_head`, outer 3 chunk 115) | At distance (`lo_body`, chunk 113) |
| --- | --- | --- | --- |
| Standard helmet (shell A) | `+0x0C` bit 6 = 0 | `HI_HELMET_A` | `HI_HELMET_A` |
| Revolution helmet (shell C) | `+0x0C` bit 6 = 1 | `HI_HELMET_C` | `HI_HELMET_C` |
| Shell B | (no route) | the Guardian overlay's cap | the cap |
| Facemasks 0-26 | `+0x20` bits 10-14 | `FACEMASK00`..`FACEMASK26` (drawn in the kit's facemask colour) | `LO_FACEMASK` / `LO_FACEMASK_C` with the texture `maskNN` |

## What the option changes

* Helmet **Revolution** keeps the game's own shape and texture coordinates, so every team's helmet art (logos,
  stripes, wraps) maps exactly as painted, and gains the details of the **Riddell SpeedFlex**, the plurality helmet
  family on the 2026 NFL/NFLPA helmet poster: the flex panel's U-shaped cut across the forehead (the claimed design
  of Riddell's US D752,821), the temple, crown, rear and side vents, the jaw flap's seam and the rear shelf above the
  rear bumper. The crown and rear vents sit over the vents already painted in the team art.
* Facemasks **12-26** become fifteen current masks:

  | Slot | Mask | How to read it on a photo |
  |---|---|---|
  | 12 | SF-2BD-SW | one bar, two uprights |
  | 13 | ARCHED-2B | a raised bar with sloped ends and a second bar below it, three uprights |
  | 14 | SF-2BD-HD | two bars, three uprights |
  | 15 | SF-2EG-SW | one bar, straight eye guards |
  | 16 | SF-2EG-BENT | one bar, two uprights, angled eye guards |
  | 17 | SF-2EG-II | two bars, three uprights, straight eye guards |
  | 18 | AXIOM W-2EG-SW-HP | one bar, slanted eye guards |
  | 19 | SF-2BDC | two bars placed higher, three uprights |
  | 20 | SF-2BDC-TX-HD | criss-cross |
  | 21 | FAN-2B | two bars, a fan of short uprights |
  | 22 | SF-KICKER | one low bar |
  | 23 | AXIOM W-2B-SW-HP | Axiom, one bar, two uprights |
  | 24 | AXIOM W-2B-HP | Axiom, two bars, two uprights |
  | 25 | AXIOM W-2BC-HP | Axiom, two bars, three uprights |
  | 26 | AXIOM W-2EG-HP | Axiom, two bars, slanted eye guards |

  Slots 13, 16, 18, 20 and 26 were redone for beta 81 against photos of the 2026 season. Each has its low-LOD texture.
  The Riddell masks are fitted to riddell.com's front and side product photos: the bars are traced on the front photo
  (so width, height and bar layout are the photo's) and their depth is read on the side photo. ARCHED-2B,
  SF-2EG-BENT and FAN-2B are drawn from dated game photos on the frame of the other SpeedFlex masks.
* Values 13, 16, 18, 20 and 21 had another shape before, and many players held them. `reused_masks.json` lists who wears the
  new shapes, by photo, and a stand-in for everybody else: 13 becomes 12 or 14 by position, 16 becomes 15, 18
  becomes 17, 20 becomes 19 and 21 becomes 14. The build applies the stand-ins only to a roster made before the change (the retail one and the earlier
  2026 rosters, recognised by the listed players' values). A newer roster and the user's own choices stay as they are,
  and with the option off nothing is written. `tools/nfl2k5_reused_masks_build.py` writes the list.
* The **visor** of the Revolution moves back until it sits behind the bars of every modern mask.
* The **Standard helmet and masks 0-11 stay retail**. They are the classic set that the 75 historic teams and the
  25 Anniversary moments wear. The option moves those files' few other players onto that set: 34 Revolution records
  go to Standard and 26 masks go to the nearest retail mask.
* The league roster's equipment fields put the 2026 players in the modern parts: helmet 1 and a modern mask by
  position. They ship as a separate roster fragment.

## How it is written

* The details are thin parts 0.12 cm above the retail shell, placed by azimuth and elevation around the head and kept
  off the logos (a map of where the 32 team arts have logos, stripes and numbers). The mesh has no vertex colour, so
  their darkness comes from the texture: every detail vertex samples a texel that is near black in all 32 team arts.
* They are drawn by the helmet decal submesh (`LOGO_helmet_C`), which uses the same team texture without the
  shell's reflection weight, so the vents read as matte openings. That submesh's commands move into the facemask
  run's spare words (its own 26 retail indices first, then the details) and the details' vertices follow the masks
  in that run. The retail shell, decals and accessories keep every vertex; the distant model is unchanged.
* The masks are placed at the photos' scale (the frame's outer width is the retail masks' 22.8 cm on this shell),
  their top bar under the front bumper. The Revolution is shallower than the helmet the masks were made for, so
  each mask's depth is compressed just enough that its frame reaches the shell's sides at the temples (80 to 85
  percent for the SpeedFlex masks, 65 to 70 for the Axiom); the lower frame then sits on the jaw flaps' edges and no
  bar enters the shell or the face. The SpeedFlex masks that share a frame on the photos share it in the model too.
  The distance plate's texture for each mask is drawn from the same 3D bars, carried onto the plate along rays.
* The owned parts are re-authored in place inside the existing player shape. The vertex counts, streams, skin
  palette and morph records stay as retail, and the close-up resource is refitted into its retail stored span with
  its wrapper unchanged (268,698 of 270,336 bytes). The decoded sizes are unchanged, so the option costs no memory.
* The **Guardian overlay** composes with the option in either order: the two edits touch disjoint bytes and commute.
  The details stay inside the cap wherever the cap covers the helmet. The Guardian helmet C trial is refused, since
  it reshapes the same shell.
* The historic fix is field level, so it composes with the historic moment rosters in either order.
* A research mode, `speedflex`, rebuilds the earlier SpeedFlex shell in slot C (`geometry_speedflex.json`); it is not
  part of a release.

Geometry: `data/nfl2k5_modern_helmets/geometry.json`, generated offline by
`tools/nfl2k5_modern_helmets_generate.py` from the user's retail disc. Pins: `data/nfl2k5_modern_helmets/pins.json`.
Tests: `tests/mod_editor/test_nfl2k5_modern_helmets.py`.

## Not yet witnessed

Nothing here has been seen in a played game by the owner. To witness it:

* a 2026 game close up (the coin toss and replays) and at distance;
* a historic team and an Anniversary moment, which should show the retail helmets and masks;
* Guardian caps in practice over helmet C.
