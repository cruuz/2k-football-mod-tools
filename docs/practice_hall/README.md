# The indoor practice hall and the practice places (beta 81)

A second, indoor place gives practice some variety, and the outdoor field can have rain.

Build option `practice_places` ("Practice outdoors or in an indoor hall"), on in the Experimental preset, 128 MB only.

## Parts

- `mod_editor/core/nfl2k5_practice_hall.py`: the hall as one bundle, `p32dd.iff`, compiled at build time from the user's own
  practice bundle (s32dd) and the interior reflection of the retail dome bundle (s23dd). Same size and same chunk list as
  the original bundle. The bundle and a 2,048-byte filler are appended to the archive.
- `mod_editor/core/nfl2k5_practice_places.py`: the pick, in front of one call of the match loader (0x645AF).
- `tools/nfl2k5_practice_hall_art.py`: draws the hall's ten pictures. No image model, no mark of any kind.

## How practice picks its place

The practice menus set the stadium row whose bundles are named s32. They offer no weather and no time of day: the original
game keeps what an earlier Play Now screen left there. The option draws the place by lot (half and half, never more than
twice in a row). Outdoors it rains once in four, at 60 degrees; an old weather setting is not used and not changed. Basic
Training stays outdoors and dry. Games never reach the code. The practice inside a franchise uses the same screen, so it
takes part too.

Rain in practice acts as in a game, as far as the program shows: the player ratings for speed, agility, catching, pass
accuracy, kick accuracy and ball security are lowered in proportion to the rain, without a check for practice.

## References for the hall (looked at, not shipped)

- Chicago Bears, Walter Payton Center, footage of 2026-01-23: full field, translucent end wall with a dark grid, round
  ducts along both sides, rows of LED high bays, a small scoreboard on the long wall, wide white border.
- Minnesota Vikings, TCO Performance Center, footage of 2018-03-09: steel columns, girts and cross braces in front of pale
  insulated panels, wall padding all round, a low light band, a wall scoreboard.
- Denver Broncos, 2026-07-31, and New England Patriots, 2026-08-12: LED high bays, white walls, gear along the wall.

The lamps are lit lenses with a glare round them and a soft patch of light on the roof; the bench areas stand on dark
rubber matting; the turf takes its green from the Bears' hall and the blades of the measured 2026 synthetic fields.

A camera that rises above the roof (kicks, deep passes, replays, the pass chart) sees the field, not the roof: walls, roof,
trusses, lamps and ducts show only their inner side, and a dark ground lies round the hall. The game's loader makes every
face of a stadium scene two-sided, so these parts stand in the bundle's cityscape scene, which keeps its one-sided faces.

The building is not a copy of one of them: a white steel hall, neutral for all 32 teams.
