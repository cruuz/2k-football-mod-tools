# Modern MetLife model (experimental)

Build tab option `modern_metlife_model` (beta 76, job u5). It is off in every preset. EXPERIMENTAL / UNWITNESSED:
nothing here has been seen by the owner in game.

## What it does

It replaces Giants Stadium with a MetLife Stadium model built from scratch. This covers the Giants home venue (s18)
and the Jets home venue (s19), across all eighteen stadium bundles: day, afternoon and night, each dry, rain and snow.
Modern MetLife Stadium (`modern_metlife`, the skin) repaints the retail building. This option writes a new stadium
scene over the skin and reuses the skin's signage, boards and crowd hooks. Turning it on in the Build tab also turns
on the skin.

The building was surveyed again for beta 81 from drone photos (August 2022, June 2026) and the 2026 broadcasts. The
camera of each photo was solved from field marks, and the model was laid over the photo:

* **Plan and section.** The 100, 200 and 300 levels, the suites, the field club's recess, the loge boxes and the
  corners follow the photos' own stairs, front lines and last rows (`SURVEY` in the module). The facade follows the
  OpenStreetMap outline (way 24221553).
* **Canopy.** The steel ring with 11 framed solar bays a side and an end, open mitred corners, raking outriggers and
  the lighting truss.
* **Letters.** METLIFE STADIUM and MetLife stand open on the canopy. The game draws every stadium surface from both
  sides, so a card that draws no colour and only fills the depth buffer stands behind each set (`ml_letters_mask`).
* **Video boards.** Four boards in the gaps beside the end blocks. The live feed fills its window without stretching;
  the panel beside it carries the game's own score, clocks and colon. The partners are those of the 2026 broadcasts.
* **Ring of Honor.** Every member of the home team's ring (Wikipedia lists: Giants 50, Jets 21) on the sidelines' 300
  level fascia. The Giants' plates are blue with the number, the small first name and the family name, evenly along the side, as the
  week 11 broadcast of 2026 shows them (45 TUNNELL, 44 ROTE); their real order is not known beyond that picture, ours is by name.
* **West gate.** The Jets' banner (the wordmark between cut stripes on dark green) and the pylons' MetLife side (teal rings, white
  crosses on navy) follow the week 10 broadcast of 2026; the pylon side is straightened from fourteen of its frames. The pylons' LED
  faces are live screens and carry the home club's marks. The other gates' pylons really show their own partner, ours show MetLife.
* **Field wall.** One picture a team (`data/nfl2k5_metlife_model/wall.json`): plain club colour with the clubs'
  lettering where the 2026 broadcasts show it, with the play clocks in their boxes on the end walls.
  The Giants' words, championship years and seal are the wall's own print, cut out of the club's game day photos of the 2026
  season and straightened (`nyg_wall_2026.png` of the logo folder; its sources are in `SOURCES.txt` there), not set in a font.
  Places hidden behind people are filled from the same letter elsewhere on the wall; in the seal's ring, 3 texels high, a
  few letters are repeats. The names on the plates of honour are the only typeset lettering left.
  The Jets' wall follows the club's photos of the empty stadium of 20 September and 15 November 2026 (the white and the black
  wrap) and the green one of the Broncos game in December: JETS between stripes behind the posts, the jet in its oval, the NY
  panels beside the tunnels, the wide JETS near the goal lines and the wordmark behind the benches. Their places were measured on
  the yard lines of two photos; the wide letters, the oval and NY are the print itself (`nyj_wall_2026.png`).
* **Facade.** Silver louvres with their openings, the roof's plant and the white tents; at night the wall stays dark, with the home club's blue or green only between the slats, low
  on the wall, bays of lit glass between, and a line in that colour along the roof ring (checked against the Jets' own photo of
  September 2026 and the Sunday Night Football opening of the Giants' week 1 game in 2026).
* **Outside.** The plaza with its turf fields, trees and five gates with LED pylons, and MetLife's own lots.
* **Flyover.** A new pregame flyover (the intro_cameras scene): five shots, opening outside the stadium.
* **Crowd.** 2026 superfans: the Giants helmet and the Jets hard hat in the crowd scenes carry the current marks.

The engine and gameplay still use some retail parts, so those stay: the field scene, the sideline props, the pylons and
yard markers, the 190 markers and every material the executable looks up by name (`crowd`, `jumbo_tron`, `digit_*`).

## How it fits

`nfl2k5_scne_builder` writes the stadium scene from scratch: records, relocations, strips, render spheres and P8
textures. The scene is then fitted into the retail stored span of each bundle's stadium chunk. The fit uses a literal
fill up to the stored size, with the scratch word at the exact in-place minimum. Every bundle and every archive entry
keeps its size, and nothing else on the disc moves. The decoded model scene is no larger than the 2004 scene in any
variant. PROVED OFFLINE.
With Modern colour on the disc, the Build step re-pins the colour receipt's rows for the eighteen bundles it writes,
so the colour read-back and a rebuild from the output disc still recognise them.

## Files

* `mod_editor/core/nfl2k5_metlife_model.py`: the model, its assembly, the cameras, the Build step and the CLI.
* `mod_editor/core/nfl2k5_scne_builder.py`: the static SCNE parser, serializer and fixed-span refit.
* `mod_editor/core/nfl2k5_metlife_crowd.py`: the superfan atlases.
* `data/nfl2k5_metlife_model/footprint.json`: the OpenStreetMap outline, pitch and gates, converted to metres
  (ODbL 1.0, (c) OpenStreetMap contributors).
* `data/nfl2k5_metlife_model/art/*.png`: the authored textures, drawn by `tools/nfl2k5_metlife_stadium_art.py`
  (the two superfan overlays and the board panel: `tools/nfl2k5_metlife_model_art.py`). These
  are the seats, louvres, suites, canopy, lots, plaza and wall pictures. Every picture that carries a real mark comes
  from the official marks pack (`data/nfl2k5_official_marks_catalog.json`), not from this folder.
* `data/nfl2k5_metlife_model/ring_of_honor.json`: the Giants' and Jets' Ring of Honor lists (Wikipedia, CC BY-SA 4.0,
  fetched 2026-09-24).
* `data/nfl2k5_metlife_model/wall.json`: the wall atlas cells and the per-region panel layouts.
* `data/nfl2k5_metlife_model/pins.json`: the eighteen stretches and the four crowd outers. Each has a retail/skin
  hash and a model hash.

## CLI

```
python3 -m mod_editor.core.nfl2k5_metlife_model status <source>            # retail / skin / applied / mixed / foreign
python3 -m mod_editor.core.nfl2k5_metlife_model build-bundles <source> <out>
python3 -m mod_editor.core.nfl2k5_metlife_model record-pins <retail source>   # maintainer
python3 -m mod_editor.core.nfl2k5_metlife_model apply-lab <disc> --source <retail source>   # lab only
```

## Status

EXPERIMENTAL / UNWITNESSED. Offline: every bundle keeps its size and decodes back byte for byte; the eighteen stretches and four crowd outers are pinned. Lab results are recorded in the u5 report.

Two things in the 2004 city backdrop are taken out (`clear_backdrop`): an office tower 520 m from midfield and a Manhattan
578 m high at the wrong bearing. The environment kit draws the real skyline at its true height.
