# 2026 NFL officials (Build option `modern_officials`)

Authored data for `mod_editor/core/nfl2k5_modern_officials.py` and `nfl2k5_officials_model.py`. EXPERIMENTAL / UNWITNESSED.

| File | Slot (gamedata.iff) | Size | What it is |
|---|---|---|---|
| `model.json` | scene `referee`, shapes `ref_high`, `ref_low` | | the body: for every vertex the number of a vertex on the user's own disc and whole-number edits to it, texture coordinates, bone groups and draw lists |
| `shirt.png` | scene `referee`, material `shirt` | 512x256 | striped shirt: front, back and sleeve, each half painted once and mirrored on the model |
| `pants.png` | scene `referee`, material `pants` | 256x256 | left half: trouser leg with the white side stripe; right half: shield, shoe, chest pocket, belt, microphone pack, bean bag, flag, watch |
| `hat_white.png`, `hat_black.png` | TSET `rhat_white`, `rhat_black` | 64x64 | the referee's white cap and the others' black cap with white piping (one index image, two palettes, so both have the same structure) |
| `numbers/ref_*.png` | TXTR `ref_R` ... `ref_BJ` | 128x64 | number on the left half, position letters on the right half; `ref_HL` reads `DJ` (down judge since 2017) |
| `faces/rface_00.png` | TXTR `rface_00` | 256x128 | the referee's face; columns 195 and up colour the bare arms |
| `faces/ef_*.png` | TSET in the chunk of `rface_02` | 128x64 | the six other faces, named after the numbers (`ref_U` wears `ef_U`); `rface_02` stays as a second name of `ef_HL` |
| `crew.json` | | | the real 2026 crew whose numbers the officials wear, whose faces they are, and the tones that match the hands to the faces |

No retail position or pixel is in these files. `model.json` names the vertices of `c50.iff` (a created-team coach no option
changes: same skeleton, same pose) and of the referee's own hands; the build reads them from the user's disc and refuses
a coach file whose digest differs from the pin. The skeleton and the 36 officials' animations are the game's.

Every shield is the league's own logo file, reduced. The numbers are set in Michroma (SIL Open Font License), narrowed;
only the rendered characters ship. The uniform was measured on photos of this season's games (Football Zebras' weekly
albums, September to December 2026, and Wikimedia Commons). The faces are drawn on the game's own head shading:
skin colour, brows, eyes, lips and lines follow photos of the named officials; the photos stay private.

`mod_editor/core/nfl2k5_officials_faces.py` changes 0x96883..0x96900 of the program so that each man wears his own face.

Pins: `python3 tools/b77/rf1_record_pins.py --retail RETAIL.iso --earlier PINS_OF_THE_RELEASED_VERSION.json --earlier-image A_DISC_BUILT_BY_IT.iso`.
