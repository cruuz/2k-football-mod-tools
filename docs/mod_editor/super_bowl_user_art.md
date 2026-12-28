# Super Bowl walls and your own Super Bowl logos

With **NFL Moments: named previews and period fields** on, every Super Bowl moment gets its own event dressing on
the stadium's temporary surfaces: the field wall, the LED ribbon boards, board wings and corner boards, hanging
banners and the crowd's banners. Permanent venue signs keep their bytes. Row 34 (Super Bowl XXXVIII) is held.

## What is on the walls

- **Event art.** The real Super Bowl logo of each game, from the bundled set (`data/nfl2k5_super_bowl_logos/`,
  sources in its `SOURCES.txt`). Nothing is drawn or typed in place of a logo: if a bundled event or network logo is
  missing or differs from its manifest, the build stops and names the file.
- **The NFL shield.** From the 2008 season on, the mod's own official shield
  (`data/nfl2k5_espn25_fields/row45/center_logo.png`). For earlier seasons (Super Bowls XXIII, XXV, XXXII, XXXIV,
  XXXVI and XLII) the build reads the period shield from your own retail disc (`s43dd.iff`, field texture
  `center_logo`), so no retail pixels ship.
- **Team logos.** The mod's own 2026 team logos, plus the bundled real logo for the four team-seasons the mod has
  no logo for: the 1988 Bengals (XXIII), the 1990 Giants (XXV) and the 1999 and 2001 Rams (XXXIV, XXXVI).

The surfaces are laid out by `tools/nfl2k5_super_bowl_walls_art.py` into `data/nfl2k5_super_bowl_walls/`. The manifest
lists every slot box.

## The field marks on the 25s and 30s (sb1)

The executable hides the period field's two title-week quads (`AFC_shield`, `NFC_shield`) outside a conference
title week, so no NFL Moments field could show a mark away from midfield. On the 17 Super Bowl rows those quads are
renamed (`era_flankA`, `era_flankN`, names the game never looks up), painted and moved to where the real game painted
its marks, at the measured size (`data/nfl2k5_super_bowl_fields/manifest.json`):

- XXXVIII and every Super Bowl from XLII on: the event logo on both 25-yard lines, the NFL shield at midfield;
- XXIII: the event logo on both 35s; XXV: the period NFL shield on both 35s (its midfield is the SB XXV mark);
- XXXII, XXXIV and XXXVI: each club's mark on the 30 at its own end zone.

The field marks use the same logo folder as the walls: the bundled real event or team logo by default, or a file
from your folder. A `super_bowl/<NUMERALS>.png` in your folder replaces the mark on the field too, and
`teams/<CODE>_<SEASON>.png` or `teams/<CODE>.png` replaces a club mark on the 30s. The sideline strips carry the
game's own logo, and XXV, XXXII, XXXIV and XXXVI have theirs at midfield.

Franchise Super Bowls: LXI at SoFi Stadium has the NFL shield at midfield and the real LXI logo on both 25s. With the
2026 season on, the next four are played at LXII Mercedes-Benz Stadium, LXIII Allegiant Stadium, LXIV Nissan Stadium
(all announced) and LXV AT&T Stadium (the mod's choice, no host is announced). Builds for 128 MB consoles go on with
LXVI Hard Rock Stadium, LXVII State Farm Stadium, LXVIII Caesars Superdome, LXIX Raymond James Stadium and LXX NRG
Stadium (the mod's choices too); from LXXI on, and from LXVI on in 64 MB builds, the game is at the neutral stadium. The NFL has not shown the logos of LXII
and later, so those are the mod's own designs in the league's current system (`super_bowl/LXII.png` and so on replace
them). Neutral fields without a numbered game carry the official Super Bowl mark without numerals and the NFL shield.

## Your own logos (optional)

Every build uses the bundled real logos by default. On **Build**, beside the official marks pack, **Your Super Bowl
logos** takes a folder of your own PNG files and uses them instead. **Create folder...** makes `user_art/` with three
empty folders and a `README.md` that lists every file name, the size to aim for, the largest slot each file fills
and where it appears. The recipe field is `BuildPlan.super_bowl_user_art` (a folder path, or empty for the bundled
set). A slot with no file in your folder keeps the bundled logo.

```
user_art/
  README.md
  super_bowl/   XXIII.png XXV.png XXXII.png XXXIV.png XXXVI.png XLII.png XLIII.png XLIV.png
                XLVI.png XLVII.png XLIX.png LI.png LII.png LIV.png LVI.png LVIII.png
  brands/       nbc.png cbs.png fox.png abc.png espn.png
  teams/        optional: CIN_1988.png NYG_1990.png STL_1999.png STL_2001.png for the four team-seasons
                above; CODE.png (for example NE.png) replaces a club's logo in every Super Bowl it plays,
                CODE_SEASON.png only in that season (the year the season began)
```

- Event logos are about 512 x 512 pixels, network marks about 512 x 256, team logos about 256 x 256. Any shape works.
  A transparent PNG is preferred; an image without transparency is placed as a rectangle.
- The build trims empty borders, fits the image by aspect inside each slot's safe margin, keeps its alpha and holds
  it to the slot's colour budget (48 colours by default) so the surface still fits the game's 256-colour texture and
  the stadium scene still fits its original span.
- Upper or lower case names both work. Files over 8 MB, over 4096 pixels on a side, fully transparent or not PNG are
  ignored, the slot keeps the bundled logo, and the log says so.
- The NFL shield is never taken from this folder.
- The Studio's own copy of the logos ships with the Studio and with a SOFTDRINK pack. This folder is for your
  replacements and nothing in it is required.

The Build panel shows how many files it found. The build log then lists what happened, for example:

```
Super Bowl walls: bundled real logos /path/to/2K5-Mod-Studio/data/nfl2k5_super_bowl_logos
Super Bowl walls: filled from the bundled real logos: brands/nbc.png (XXIII, XXXII, ...); super_bowl/XLVI.png (XLVI)
```

With your own folder, the first line says `your logos folder`, and the filled line names the files it placed.

The same lines and a record of every slot's source are in the build receipt, in the `espn25_fields` step
under `fields` > `super_bowl_walls` (and each alias's `detail` > `super_bowl_walls` > `slots`).
