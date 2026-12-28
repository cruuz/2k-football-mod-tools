# Star runtime span audit

Input: pinned USA retail XBE SHA-256
`73105b17a3161c546fea792a1c84ce37f9966a67c416f474cdbfab74b911a4a9`.
Latest machine-readable result (filled-star revision, 2026-09-10):
[`nfl2k5_star_filled_cave_audit.json`](../../reports/gameplay_tuning/nfl2k5_star_filled_cave_audit.json).

Beta 65 changes the existing immutable inset at `0x31E650` from 0.58 to 0.0.
The same 22-vertex strip now tiles the full star with ten nondegenerate
triangles; ten repeated-centre triangles have zero area. No new storage or
span is used. The larger near-black pass stays at height 5; opaque white at
5.5 covers its interior, leaving the original edge. All shared radial edges
have identical submitted coordinates. GPU rasterization remains unwitnessed.

These are whole unreferenced retail routines or portions bounded by their
original ends, **not blank padding caves**. The preceding routine terminates
before each start; no external explicit reference enters any selected byte,
including the entry. Internal branches belonging entirely to the displaced
routine are removed with it. Retail-byte SHA-256 pins cover every byte of
each complete replacement span in `nfl2k5_player_star.CAVE_PINS`.

| Span, half open | Previous termination | Following code unchanged |
| --- | --- | --- |
| `0x372D40–0x372DB6` | tail jump at `0x372D31`, followed by NOPs | starts after selected routine's tail jump |
| `0x3DDD50–0x3DDDA3` | return at `0x3DDD4A`, then INT3s | trailing INT3s and next routine |
| `0x38B0D0–0x38B123` | return at `0x38B0CD`, then INT3s | trailing INT3s and next routine |
| `0x2C9110–0x2C917A` | `ret 0x10` at `0x2C9108`, then NOPs | following alignment and routine at `0x2C9180` |
| `0x31E650–0x31E6A4` | return at `0x31E645`, then NOPs | trailing alignment and next routine |

`audit.py` checks the existing oracle legacy references and every unaligned
dword in all file-backed sections and the XBE header. It additionally
decodes 1,627,635 `.text` instructions/data items and checks direct branches,
calls and short branches. It includes exact cave entries, unlike an
interior-only cave-reference test. No external explicit reference was found.
Neighboring instruction boundaries were manually inspected on retail.

The current manifest SHA-256 is
`a93dc456795fef1edc181c0520d8a27e74a78b94e53533ca7676fa1803ebdbd8`.
It has no ownership overlap with any selected span. The audit loads ownership
without `source_root`, explicitly records the drift of `nfl2k5_player_star.py`,
and never presents that fingerprint as current. The draw regression
also builds the actual existing patch stack in memory and compares both
application orders, including kickoff/practice/roster-pool patches.

## Conservative oracle result

The full bounded oracle analyzed 250,000 instructions and 2,782,776 references.
The instruction budget was exhausted; the 6,000,000-reference budget was not.
There were 176,300 unresolved observations, including computed/indirect
accesses and decode failures. Every selected span is `unknown`, none
`reserved` or `reachable`. **This is not an oracle certificate of freedom.**
The negative explicit-reference scan and local boundary inspection are the
evidence used for this choice; unresolved indirect/computed paths remain a
static-analysis limitation. The query excludes only this writer's existing
`nfl2k5_player_star` ownership; every other reservation and every retail
reachability witness remains active. The separate explicit scan also checks
that no other owner overlaps the full spans.

The oracle's sole external bytewise candidate is source `0x2C9195` targeting
`0x2C9173`. At an established instruction boundary, retail `0x2C9194` is
`cmp eax, 0x0052DC74` (five bytes). The `0x74` byte at `0x2C9195` is its
immediate, not a short conditional branch. Actual neighboring branches at
`0x2C9192` and `0x2C9199` target `0x2C919B` and `0x2C919F`, outside the
replacement. All other candidate witnesses originate inside the displaced
span or are unresolved global observations. The raw result is retained.

## Reproduction

```sh
python3 tools/player_star/audit.py --oracle --output .scratch/star-cave-audit.json
python3 tools/player_star/build_runtime.py --check
python3 tests/mod_editor/test_nfl2k5_player_star_draw.py
python3 tests/mod_editor/test_xbe_patch_memory_writes.py
python3 tests/mod_editor/test_xbe_patch_cave_references.py
```

The new emulation fixture protects the entire `.text` section against writes
while executing the new path. Its scratch material/coordinates and saved
registers are on the stack; only immutable geometry is stored in `.text`.
The existing mandatory memory and cave-reference gates both pass. Claude
must regenerate the manifest after integration as described in
[`WIRING.md`](../../WIRING.md); no release reservation metadata was edited
to hide an overlap or stale-source result.

For source-drift checks before integration,
`tools/player_star/refresh_gate_manifest.py --output .scratch/star-filled-manifest.json`
validates the parent's beta-64 source pin, every other pinned source, and the
actual filled writer's unchanged reservation footprint. It produces a marked
test-only manifest with all parent reservations retained. Run the oracle
regressions with `NFL2K5_CAVE_MANIFEST=.scratch/star-filled-manifest.json`.
This is not a substitute for Claude's release manifest regeneration.

## Beta 76 km2: the white outline star (same five spans)

The runtime is rewritten inside the same five audited spans; no span, entry or boundary changes, so the reference
and ownership results above still describe them. The star is now a hollow white outline (tips 86.4 cm, notches
29.376, inner/outer 0.34, an even 8 cm stroke with mitred tips) over a thin dark under-edge (2.5 cm each side).
Each pass is the existing 22-vertex strip of (outer, inner) pairs on the star's ten rays, generated with `fsincos`
from a pass table (four radii, a diffuse and a height per pass) instead of a point table. The mitred offset of the
star lies on the same rays, so two radii per contour (tip and notch) make the stroke exactly even; the draw test
checks that every inner edge lies 8 cm inside its outer edge. A pass with a zero diffuse alpha is skipped, which is
how the outline-only variant drops the under-edge. Badge C (`gold_badge_v4`) is pinned as upgradeable legacy.
The emulation fixture still write-protects `.text` while the new path runs; all mutable state stays on the stack.

## Beta 81: the arrowhead star (five more spans)

A new star was picked (white-to-silver arrowheads with a second colour behind them, 2026-12-22), with the
second colour to be the player's own team colour. The five spans above hold 474 bytes, which the outline star nearly
filled, so five more whole unreferenced retail routines are used. `audit.py` finds no external explicit reference to
any byte of them (entries, short branches and unaligned pointers included) and no manifest owner.

| Span, half open | Previous termination | Following code unchanged | Holds |
| --- | --- | --- | --- |
| `0x3F4640–0x3F479E` | return, then INT3s | two INT3s, next routine at `0x3F47A0` | 33 rows of three team shades (297 bytes), the start of the draw |
| `0x397E50–0x397F29` | return at `0x397E47`, then NOPs | NOPs, next routine at `0x397F30` | player position, club lookup, colours |
| `0x387BD0–0x387CA0` | return at `0x387BCF` | next routine at `0x387CA0` | vertices of one arm |
| `0x3DE4B0–0x3DE55D` | jump at `0x3DE4AA`, then INT3 | INT3s | the stars' geometry, two small routines |
| `0x3E2070–0x3E2118` | return at `0x3E206F` | INT3s, next routine at `0x3E2120` | the size on the screen, group steps |

The limits of the static scan described above apply to them too: computed or indirect entry cannot be excluded.

The draw: all stars of a frame are one quad list with a colour per vertex, begun at the first tagged player. Pass 0
submits every glow (4 vertices an arm), pass 1 every star (40 an arm): 220 vertices a player, 4,840 for a full field.
The copied material has no texture, no culling and no depth write; the layers lie at one height (5.5 cm) in painter's
order. `shape.py` turns the design's numbers and `team_colors.json` into the data of the spans.

The review of the first pictures: from the line of scrimmage outwards the small pieces ran together. `star_size`
projects the star's middle and two points a metre away with the scene's own camera (`0x2ADB0`, `0x2AB40`) and takes the
area in pixels a square metre of turf covers. From 640 pixels up the picked design is drawn exactly; down to 384 each
point moves evenly to its far place (`FAR` in `shape.py`), so there is no jump; below 384 the far shape is drawn. In the
standard camera a runner behind the line covers about 820 and the line of scrimmage about 340.

The far star's middle is one colour: some eighths of the way from the club's middle shade to its light or dark one
(`far` in `team_colors.json`), chosen as the shade nearest the official colour that still stands out from grass and from
the white points. Fourteen clubs get their official colour exactly or almost; the dark ones are lifted. The runtime reads
the choice from the last bits of the dark shade (blue: eighths, green: which way). The light, middle and dark shades are
the delivered ones, except the Eagles' light shade, which looked cyan and is now a lighter midnight green.
`test_the_far_star_stands_out_from_the_grass_and_from_its_white_points` holds the limits.

The club comes from the staged team record of the side the entity plays for (`0xB30864` home, `0xB30A58` away): its
two-digit art code at `+0x10C`, when the kind at `+0x128` is 0 (NFL) or 4 (historic). Anything else gets the green.

The glow's colour is the club's middle shade with 32 of 255 less green at the centre and 72 less at the rim. Half
strength blue over grass otherwise reads teal, because the grass showing through adds green.

The draw group the stars go into has a 2,752,512-byte command buffer (set by retail code at `0x73EC1`). The retail
vertex writer does not check for room. The most it had used in a running beta 81 game was 888,280 bytes; 22 stars add
at most 135,592.
