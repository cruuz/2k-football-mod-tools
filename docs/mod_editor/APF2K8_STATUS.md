# APF 2K8 Mod Studio: Status

> **Product identity (source/UI): `0.1.0-alpha.113`.** Historical sealed packages below retain prior alpha numbers.

## 0.1.0-alpha.113: beta 81.1 (2026-12-31)

No changes of its own; released with 2K5 Mod Studio RC117 (hotfix beta 81.1).

## 0.1.0-alpha.112: beta 81 (2026-12-28)

The portable Linux launcher supports `--setup`, the macOS Finder launcher prepares its own Python environment, the first window fits a 1366x768 screen on the active monitor, and the shared updater protects edits after a failed installation and through the handoff to the installer.

## 0.1.0-alpha.111: beta 80 (2026-11-05)

Charged abilities revision 5: each defensive line move (Swim, Club, Spin, Rip) needs its own ability for a second-level charge, in the play and in the discharge effect; a defender keeps the first level on the line moves he lacks. Before this, any charged ability raised all four line moves to the second level. The second ring now appears only when the full second-level charge is ready to spend; before, it showed as soon as level 1 was complete. Ball-carrier moves, the quarterback arm rule, medal stars and CPU players are unchanged. Proved offline on BASE and Title Update 1.1 with the game's own line-move chooser, charge use, outcome check and feedback; not yet witnessed in Xenia.

## 0.1.0-alpha.110: beta 79 (2026-11-01)

Version aligned with beta-79. APF 2K8 code did not change in this release: the APF Studio, its tools and its docs are the same as in alpha.109 apart from the version number. The shared update check now reports beta-79.

## 0.1.0-alpha.109: beta 78 (2026-10-26)

Thanks to Basileus Maximus, whose created-play and playbook-window additions are included with his permission under the Studio's MIT licence. Created plays now appear in the in-game Playbook Manager and in Fine-tune Plays, the new Formation plays and Assign plays windows add or remove plays in a formation, the Mirror buttons flip assignments, and designs can compose with Assignment Routes, Who lines up and Fine-tune. His three Title Update 1.1 Xenia patches ship under Tools, off by default, with the charge-abilities overlap resolved. In-game results for these additions are not yet witnessed in a Studio build.

## 0.1.0-alpha.108: beta 77.1 (2026-10-20)

Version aligned with beta-77.1. The Playcalling Situations formation list sorts by column, staged weight and multiplier edits no longer stall the panel, and the Linux launcher's failure dialog shows its text. APF gameplay features are unchanged.

## 0.1.0-alpha.107: beta 77 (2026-10-09)

Version aligned with beta-77. APF gameplay features are unchanged. Shared release checks follow the current capability registry. The final Windows and hosted CI checks remain pending.

## 0.1.0-alpha.106: beta 76.5 (2026-10-06)

- Revision 4 situation weights affect personnel-category contributions and formation selection; Live Call Preview uses pending edits, and shared first-down samples are labeled.
- Revision 4 charged discharge retains the qualified move's second-level effect through native cleanup. Export matching BASE or TU 1.1 patches and restart Xenia.
- The [VIP reader](apf_vip_format.md) is lossless and read-only. CPU VIP assignment is a design; no VIP writer or DL gameplay fix ships. Native/offline checks cover both profiles; the new behavior awaits gameplay confirmation from Urianus.

## Unreleased APF wave: 2026-09-09

Source/UI alpha.92 carries beta 66 on top of alpha.85, which integrates bounded Play Design, shared Coverage Geometry,
Book Identity and final CPU-book cloning, three scheme presets, CPU audibles
and personnel guards, emulator-only pass-fetch patch export, and paired PS3
texture-bundle import. The registry now has 139 total records, including 52 APF
records: 31 Editable, 9 Preview, 3 Export-only, 4 Evidence and 5 Research.
All new gameplay is UNWITNESSED; see the [wave guide](apf_wave_2026_09_09.md).
Historical counts and package identities below describe their original releases.

## 0.1.0-alpha.84: maintenance identity (beta-53)

Rides along with Beta 53 (2K5 Create a Formation / Create a Play, Play
Designer, Throw Distance & Arc). No APF surface change beyond the version
string.


## 0.1.0-alpha.83: maintenance identity (beta-52)

Rides along with the Beta 52 Windows binary-open hotfix (2K5 side). No APF
surface change beyond the version string.


## 0.1.0-alpha.82: multi-add formations, shared-play honesty (beta-51)

Add Formation now stages as many formations as the book has room for in one
build (proven on the retail disc with two additions to O-SinglebackAce), and
build receipts flag records whose plays are shared across formations: the
mechanism behind "my package edit only sometimes shows in Quick Game". The
user-playbook crash and the O-Shotgun depth flip remain bounded as
offline-unproven, with the decisive experiments documented.

## 0.1.0-alpha.81: readable dialogs, add-formation crash fix (beta-50)

The Add / Change formation dialog carries the studio dark theme end to end
with a highlighted, labeled accept button; the QListWidgetItem.row crash is
fixed; Who lines up explains slots vs roles vs shared play routes, including
the stock Weak Dive TE-runs-FB-route oversight shared with 2K5.


## 0.1.0-alpha.80: Who lines up + CPU package levers (beta-47)

Runtime look of the package levers is unproved; they ship as an
experimental surface per the honesty policy.

Alpha 80 also lands the August community findings: staged two-layer helmet
crests now survive the project build (session, shareable project, and Build
write `logo_l0` and `logo_l1`; the full-shell profile explains its one-mark
contract), the logo-cache writer batches several catalog slots in one pass
(`build_cache_patch_many`), both endzone layers write in one field-art pass,
crest previews no longer transpose red/blue (format-15 decoder fixed), digit
mip tails downsample with a region-majority filter (`--nearest-mips` opts
back), renamed `0A` indexes are refused instead of silently reading the
sibling pack, symlinked sources get a message that says symlink, and the
empty-formation warning now names the 2026-08-15 never-boots report.

Playbooks & Plays now has a **Who lines up** tab that stages APF MASTER
formation `+0x11` maps as project edits. Role 8 is TE, role 9 is WR. Build
writes the 11 bytes into the copied MASTER PLAY (outer 180), composed with
any staged assignment-route clones. Runtime look is unproved. This is not a
3rd-and-long director patch and does not touch `default.xex`. Fine-tune Plays
copy now talks about audibles and points at Who lines up. Assignment Routes
uses readable table colors and offers a relayed copy when a plain Copy would
orphan a game-authored chain.

Fine-tune Plays gained two record-level levers. **Change formation/package…**
repoints one record's trailer at another MASTER formation and personnel
category; **Add a formation to this book…** fills the book's first empty
record. The writer touches only the whitelisted bytes (formation index,
category, the gained category bit in the record's word B and in the book
mask at `+0x7E04`); the unproved 3-bit situation fields and the trailer low
byte stay byte-exact. The lever exists because the pass-down personnel
ladder is data: a request for the 0 RB / 1 TE / 4 WR row falls to a 0-TE row
in books that lack a Straight (01) package: the WR-for-TE sub reported on
O-Ace. Whether the CPU director then selects a repointed record on
3rd-and-long is runtime-unproved; the receipt says so. A staged removal and
a staged tagged-slot move naming the same play now compose in the writer's
fixed order (adds → moves → removals) instead of being silently lost at
Save Project.

## 0.1.0-alpha.78 release validation

Beta 46 fixes both Beta 45 Playbooks crashes by removing the APF product's
dependency on an unshipped mixed-game research module. The 3rd-and-long button
now gives a clear, repeatable status explanation. The WR3↔TE raw-table export
has been withdrawn because no importer, Build path, or supported installation
method consumed its `.bin` file. The staged runtime gate now verifies literal
local-import closure. 2K5 is RC69 (updater identity only).

## 0.1.0-alpha.77 release validation

Beta 45 ships Field Art extras (221 writable slots), 480 jersey digits, jersey
capacity, and an experimental Ace-named WR3↔TE pack. Format-59 endzones stay
export-only. 3rd-and-long has no data writer. Copied `0A` stays refused. 2K5
is RC68 (updater identity only). Runtime visibility is unproved.

## 0.1.0-alpha.76 release validation

Beta 44 answers Urianus on Fine-tune Plays (personnel honesty, every stock
book in one project, Flip-pair empty safety, build-folder overwrite) and
records davidhbui's PS3 texture-parity spec. 2K5 is RC67 (updater identity only).

## 0.1.0-alpha.75 release validation

Beta 42 changes nothing in APF except the shared updater identity, which moves
to `beta-42`. The release completes 2K5's bounded VC-LZ work.

## 0.1.0-alpha.73 release validation

Beta 41 changes nothing in APF except the shared updater identity, which moves
to `beta-41`. The release fixes 2K5's bounded VC-LZ quantization and names the
failing edit in build errors.

## 0.1.0-alpha.72 release validation

Beta 40 changes nothing in APF except the shared updater identity, which moves
to `beta-40`. The release fixes 2K5's Team Kit equipment routing; the version
moves so both products keep shipping from one release.

## 0.1.0-alpha.71 release validation

Beta 39 answers three community reports and withdraws one wrong claim.

**Save Project now saves Fine-tune Plays.** The panel had held its staged edits
in its own memory since Beta 32, so a saved project silently did not contain
them (Urianus, alpha.69 and alpha.70). Each staged change is now one
`splb_book_membership` modification carrying only selectors: outer entry,
record index, play indices: validated against the user's own book before it is
accepted, round-tripped through the project archive, and compiled by the main
build into one rebuilt SPLB. Playbook edits and other edits can now land in the
same volume.

**Emptying a formation is no longer offered as if it were harmless.** Static
count `0x84a8ac30` returning 0 and get-nth `0x84a8bd20` returning null for an
empty record are unchanged and still true; they were never a proof that the
director handles the null well. Urianus's alpha.70 runtime report says it does
not: emptied formations produced personnel packages the book does not contain
(00, 10, 01, 12, 11) and one the game does not ship (02), for plays outside the
book. The confirmation now opens with that report, `empty_record_runtime_safe`
is False on every compile, and emptying every populated formation in a book is
refused.

**Fixed-allocation refusals name their target.** The shoulder/helmet/pants mask
transports raise a typed `AllocationOverflowError` carrying the slot, the outer
entry, the allocation, and the slot's compressed budget; the build reports every
over-budget target at once. The uniform panel ranks each shoulder slot's budget
across the family, because the budget is retail's own compressed payload plus a
small slack and the payload dominates: the slot with the most visible free
space is 18th of 24 for capacity (davidhbui).

**Field Art outer 6 is not a shared layer.** It is one team's own endzone,
structurally identical to the other 117 packages and simply the pair proved
writable first. The old wording claimed a shared layer. Endzone layers are
region masks, not artwork. **Export endzone contact sheet…** renders all 118
packages into labelled sheets, because the nicknames are not on the disc and no
search can resolve them; 31 packages are identified so far (davidhbui's list,
each confirmed here by decoding the retail volume).

Nothing about CPU play-calling became proved:
`wr3_te_package_sub_proved`, `APF_3RD_AND_LONG_PLAY_CHOICE_PROVED`,
`cpu_behaviour_runtime_proved`, and the full package-map role legend stay False.

## 0.1.0-alpha.70 release validation

Beta 38 ships the stock-playbook follow-up from community reports. Moving a
tagged slot onto a play added in the same request now verifies. A formation
can be emptied (`min(4, 0)` is 0; the trailer is untouched). The decompressed
executable counts that list at `0x84a8ac30` and returns the nth play at
`0x84a8bd20`; an empty record returns 0/null. Launch can copy the hash-pinned
Xbox 360 title update 1.1 LIVE package into the isolated Xenia content folder.
Automatic WR3→TE package substitution is not offered (APF formation `+0x11`
role permutation found; role 8 = TE and role 9 = WR statically proved; swap
not runtime-proved). MASTER categories at `+0x44` are personnel packages
(Ace, 5 Wide, Flush); `0x8485bd38` extracts the SPLB trailer index.
`0x84a472d0` is play-type UI, not down; `0x8486ce88` picks a play from
situation word0 / `+0x2BC` (a tab). Eligibility ANDs map-role masks at
`0x820FC380` with a personnel cell (also `0x84862580`); `0x844dbe00` is
`.pdata`, not a script table; `0x84b694a8` is not a play picker.
`0x84a89ea8` maps a play onto an SPLB record; `+0x1F8` is a play-type
filter. `0x848699d8` filters by type nibble, not down. `0x8485e7f8` has 0 `bl`
callers; playcall `+0x20` (`0x851A2780`) is the current book; `0x8493d968`
registers that object. `0x8466af70` loads `dir_ingame.iff`. `0x8466a818`
relocates DRCT pointers (NFL `0x000dc700` analog); `0x8466aae0` walks the
relocated fixed table, not the instruction consumer. `0x8466abc0` indexes
fixed-record children via `+0x18`; `0x8466af28` indexes strings via `+0x14`.
Picker `0x8486ce88` takes the playcall object as `r3` (`0x8470c2c4`);
jump-table `0x8470bf18` takes a small integer mode 0..19 (`0x84712498`);
case 2 (`li r3, 2` at `0x847163d4`) is frontend, not CPU down/ytg.
Find-by-slot's book singleton is `0x8520CDE0` (init `0x84a139d0`).
Shadow `0x84887e18` writes bitmasks to `0x8516C908+0x20`, not a book.
`0x84867938` also reads `+0x20`. Slot `+0` can be type singleton
`0x850F1218` (install `0x84ad0048`); init `0x847c6da8` copies live
MASTER from `0x84F3F7D8+0x2C` (`0x849fd6a8`) onto type `+0x20`.
Helper `0x8486cd80` is UI-only. Setter `0x849fd6c8` is bind/SPLB-select
(table `0x851D9660` via `0x849fcf60`), not per-play. `0x849d81d0` is
init-stored at `0x84E28670+0x2C94` (0 `bl`). `get_down` lives only
in packed property blob `0x84EB0DE4`. Property-get-by-id `0x849c9c90`
uses ids 997..999, not down. Relocator `0x8466a994` inlines the
instruction directory at `+0x20`. NFL `0x000dca40` is a bitset/float
lookup, not a packed instruction indexer. `dir_ingame.iff` (outer 153)
has 1015 instruction records; 1014 begin `0B 00 01 00` then a token at
+4: bytecode, not a C++ vtable. The relocator rewrites only the inline
directory words; it does not follow those pointers into record bodies.
Packed `lhz +6` getter `0x84ab2010` has 0 `bl` and 0 inbound pointers.
DRCT vtable[2] `0x8466ba30` unlinks a list. Byte-stream `0x8466bd38`
compares 94/96/97 and 275-330, not instruction tokens. `0x84bcd760` is
a string classifier (0 `bl`). 0 `addi 32`/`lwzx`/`lbz 0(record)`
consumer. `dir_wrapup.iff` (outer 265) has 96 records, all `0B 00`.
Groups are tagged fields (`0B 00` + u16 field + u8), not a VM opcode
at +4. vtable[0] `0x8466b8b0` only relocates then walks the fixed
table (`bl 0x8466aae0` at `0x8466b8fc`). Packed +0x14/+0x18 indexers
have 0 `bl` and 0 inbound pointers. `0x8466af48` is a bounds check
(r4 < +0x10), not a type mapper. `0x84b162a8` is an embedded C++
object at +0x20. `lbz`+`cmpwi 11` then 12 is a class-id, not tag
`0x0B`. Field ids inside `0B 00` groups are BE u16 `0x0100`/`0x0200`,
not 1/2. Nested lead bytes `0x03`..`0x09` appear after those groups.
0 `lhz`+`cmpwi 0x0100` parser (`0x84c381e8` is stack/float). 0
skip-`0B 00` then `lhz`. 0 `lhbrx` in TEXT. `0x84a87b38` is play-type
nibble `srwi 28`. `0x84bdfb00` is ASCII Y/I. 0 `cmpwi 0x0B00` in
TEXT. `0x848bb1a8` is RTTI class 2 vs 11. `0x8466b660` is a map
count vs 256, not field `0x0100`. `0x8466c7f0` is a packed LE f32
(4×lbz, not lwbrx).
0 lis/addi of `0x84EE65C0`. `0x84671838` is C++ vt[2] on r4+0x20,
not a property registrar. 0B groups are tag + u8 variant + BE u16
field + u8 (variant 0 is 3589/3621; variants 1-5 use field `0x0200`),
not a 2-byte `0B00` tag. `0x84842f48` is RTTI class 3/4/5/6/7/11/12
via +0x14/+4. `0x8476ca80` counts 10×5-byte slots at object +0x13D9.
`0x8492bb24` sums 5-byte windows then uses floats.
`0x84b0a4c0` compact-int-indexes stride-12 table `0x84EE65A8`
(max id `0x35`) then `bctrl` get/set; 0 `cmpwi 11` in those cases.
`0x849e7790` copies a 12-byte record (`0xffff` sentinel), not a 0B
group. `0x847e2818` is class-id 3/5/6/7/4 via +4, not leftover leads.
`0x84abb590` copies 5 bytes with no tag check. `0x84a9d7a0` copies
stride-32 floats at +0x1C, not NFL table `0xB73BD0`.
NFL `dir_ingame` (outer 4) has 1310 instruction records, all starting
`0B`; prefixes `0B 00 01 00` / `01 01` / `01 02`: same
tag+variant+u16 encoding as APF. `0x84be2b48` is an ASCII/scanf
0..11 jump, not leftover leads. `0x848777cc` loads one float from
`0x84F1A150+0x1C`, not a stride-32 bitset table. `0x84b93b10` reads
a 5-byte header with no `0x0B` check; caller `0x84b94258` switches
on first byte 0..4.
Non-`0B` leftovers are concatenated typed groups: type `0x04` is
tag + 4-byte LE float (size 5) on APF and NFL; types `0x05`/`0x06`/
`0x07`/`0x08`/`0x09` are 1-byte tags (a following `00` is the
terminator type, not a payload); type `0x03` is tag + u8 (size 2).
That walk consumes APF ingame 1015/1015 and NFL ingame 1310/1310.
`0x849277a8` switches on a presentation byte (cases 4/11 store
floats), not those tags. `0x84c4c480` copies 1/2/4/8 bytes with
endian swap (`cmplwi` 1/2/4/8 then `lwbrx` for width 4), not a
type-4 float reader. `0x84ba2520` walks a stride-12 table in r4
from a packed descriptor (`mulli` 12 + `lbz` +8), not a property
`bctrl` registrar. `0x846c2068` compares object +0x62 to 4 then
stores 5, not float-group size. `0x8466c890` is a float-expression
VM (opcodes 0..12, table `0x8466c91c`, cursor `0x84F1779C`);
case 4 is the LE f32 immediate (helper `0x8466c7f0`); case 11
consumes 1 extra byte, not a leftover 0B group. Descriptor slot
`0x844dd260`. `0x8477f950` switches on a UI byte 0..12 (cases
5-10 just return). `0x84a37850` loads situation down and ytg
together and wraps ytg at 100, not a play picker. `0x848864b0`
compares situation word0 to 4 (not down) and playcall+0x38 to 11.
`0x84a5eb08` indexes 24-byte tables by type 3/4/8/9/11/12, not leftover.
`0x8475b7b0` tweens `0x84D58C70` (`lfs` +0x258, counter +0x25C), not
situation ytg. NFL xbe has 0 `add r32,5` within 80 bytes of `cmp al, 0x0B`;
the only `.text` sites with both `cmp al,4` and `cmp al,0x0B` within 48
bytes are `0x1138e0` (object +0x35 enum) and killed play-type classifiers
`0x133fd1` / `0x27e830`. `0x84a23bd0` cycles situation +0x1F8 through
0..7 (UI play-type filter), not CPU 3rd-and-long. The only PE pointer to
picker `0x8486ce88` is its `.pdata` row `0x844e8568` (section
`0x844DBE00`), not a `bctrl` dispatch slot. Situation +0x1F8 setter
`0x849d36d8` has 0 `bl` and 0 PE pointers. NFL relocator `0x000dc700`
returns after fixing +0x14/+0x0c/+0x08 and does not walk instruction bodies.
`0x848631d0` is the +0x1F8 getter used by the "Offensive Play calling"
widget (`0x845FE7D4`); `0x849d36d8` remains the packed setter (0 `bl`).
NFL `0x168ad0` walks a SHAP list at +0x14 (stride 0xC, dword==3), not leftover
TLV. The only `lhz` +6 then `addi` 32 is relocator `0x8466a994`.
`0x84a2ccd8` reads situation +0x1F8 and +0x2BC (word0==2, filter==0,
tab==3), not down/ytg. The only TEXT sites with cmp 4, addi 5, and cmp 11
together are occupancy `0x84961548` and bit-pack `0x849e3a24`, not leftover
sizes. Picker-caller neighborhood `0x84814dcc` / `0x84816118` compares
situation word0 to 4, not Fourth Down; the addi 5 is `srawi`-3 index math.
`0x8485a04c` switches word0 0/1/2/3/4/9 into mode immediates. Real
`addi r,r,5` (not `li 5`) plus cmp 4/11 is still not a leftover stream:
`0x84869e60` is a 4-wide fill remainder and `0x84a9adcc` is an 11-slot
`lbzx` at object+5 beside the role table. `0x84a21298` is a packed UI
formatter (0 `bl`) that indexes the seven labels at `0x84E446C8`
("First Down" … "Third and Long" `0x845FD8B4` … "Fourth and Long"); every
`lis`/`addi` of its object `0x85212B88` sits in the same `0x84a20xxx`
widget cluster, not a CPU picker. `lbz`+`cmplwi` 9 then `bctr` at
`0x84911750` / `0x849ecd48` switch object fields, not leftover tags.
`0x847d7590` / `0x8480189c` compare playcall `0x851A2780+0x3C` to 3/6,
not down. Every TEXT `lis`/`addi` of leftover cursor `0x84F1779C` /
`0x84F177AC` sits in expr-VM `0x8466c778`-`0x8466d888`; the VM entry
stores r5 to cursor+8 (`0x8466c8dc`). No TEXT site loads situation +0x254
and +0x25C together and yields D&D index 4; lookalikes `0x8499e420` /
`0x849a3b58` compare script node +0x10/+0x14. Packed get_ytg `0x84b68cd8`
(`lwz r3, +0x25C(r3)`) has 0 `bl` and 0 PE pointers; the situation
property blob that holds get_down `0x84ad92e0` has no +0x25C getter.
Expr VM `0x8466c890` has only desc slot `0x844dd260` (0 inbound PE ptrs,
0 TEXT `lis`/`addi`). 0 `lwz` +0x20 then `lbz` and cmp 4/11 leftover
walk. `0x84879bc0` extracts ytg bit 1, not a D&D index. Packed object
get_down `0x84b68cc8` sits next to get_ytg (0 PE ptrs). `0x84ad0348`
copies situation +0x254/+0x258/+0x25C onto a stack blob (only PE is
`.pdata` `0x844f72b0`); not a D&D index. 0 aligned inbound PE pointers
into get_down blob `0x84EB0800`..`0x84EB0F00`. Other TEXT `lwz`
+0x254/+0x25C pairs are stack slots, tween `0x8475b7b0`, status query
`0x84b694a8`, or a non-situation object where +0x254 is a pointer
(`0x84b39458`). TEXT `lis`/`addi` of the blob only hit row base
`0x84EB02D0` (packed `0x84ad9f40`: `mulli` r4, 0x1C then `lwz` +4).
get_down's row `0x84EB0DD0` is not 0x1C-aligned from that base. 0
`addi` 32 then `lwz` 0 then `lbz` 0(record) leftover walk. 8 `lwz`
+0x20 then `lbz` 0 sites are string/ASCII. Only TEXT `lis 0x0B00` is
bitmask `0x848ee750` (`li r4, 11`). `0x84b64c88` walks a 4-byte window with UTF-8 extra-byte
table `0x844C69C8` (0xC0→1, 0xE0→2, 0xF0→3; 0x0B→0), not leftover sizes.
Which play the CPU calls on 3rd-and-long remains
runtime-unproved. Davidhbui's Beta 36 mask-preview
follow-up was already complete in alpha.69.

## 0.1.0-alpha.69 release validation (historical)

Beta 37 completes the Beta 36 preview follow-up without claiming a new runtime
consumer. Private preview caches persist the display-only alpha note, visible
PNG exports use the same safe display conversion as previews, and an all-zero
decoded source is labeled as an empty retail slot. The SPLB playbook surface
now describes stored membership rather than claiming that the game consumes an
edited list at runtime. The source and writer boundaries remain unchanged:
raw exports are source-faithful, proved writers restore retail alpha storage,
and no in-game CPU play-calling result is claimed here.

## 0.1.0-alpha.68 release validation (historical)

The shipped ISO recognition, extraction, load, and read-only source path has
been revalidated against a real USA APF 2K8 image as well as the retail-free
layout-tolerance suite. The source remained read-only. This public status does
not record its private path, image hash, extracted game data, or retail bytes.

> **Current full-shell implementation: v24 shell atlas.** Earlier sections in
> this research log describe the superseded guarded convex-hull carrier and are
> retained as history only. Production now bakes the fixed semantic canvas into
> the exact retail high/low shell UV atlas, neutralizes the old overlay, and
> compiles all 118 package l0/l1 pairs before creating one output. The selected
> menu-cache pair remains semantic and undistorted; non-selected retail package
> RGBA masks are migrated at their original physical side-logo placement. No
> Xenia patch or executable edit participates in this route.

The historical alpha.53 **64-pixel sampler guards** and **strict six-view plus native high-side**
carrier language is retained only as a superseded contract;
it does not describe v24. The current 10-view static asset-space visual gate
proof used no Xenia, Wine, emulator, controller, or FIFO.

The source code and UI identify as the retail-free **`0.1.0-alpha.68`**.
`0.1.0-alpha.34` remains preserved unchanged; its mode-`0444`,
815,213-byte archive has SHA-256
`beb8b1409b83e052e6c432a9ddc4a79f9f990820c79e0b67dea894dc869393f4`,
authenticated by the adjacent mode-`0444` `.sha256` sidecar.
`0.1.0-alpha.33` remains preserved unchanged; its mode-`0444`,
808,649-byte archive has SHA-256
`e071a6b42bbc5270c1cee2517c27c3115de03966977b1b178b92649e18982270`.
Alpha.32 also remains preserved unchanged.

The Alpha.34 seal completed headlessly. The exact 105-file/15-directory
allowlist stage (3,519,281 file bytes) passes the retail-free release gate
before and after the 67-module runtime closure
(`private=false retail=false symlinks=false undeclared=false`,
`extractor=reviewed`, `capabilities=31`), and the 120-member deterministic
rebuild is byte-identical. The authoritative cross-title product suite passes
**1156/1156**. The recognized source revision remains the seven read-only
hashes in the app's source ledger (original ISO plus `0A`, `0B`, `1A`, `1B`,
`default.xex`, and `$SystemUpdate/su20076000_00000000`); no source file is
changed. A separate independent hostile review and the real-source Xenia
visual/audio runtime proofs remain recommended before wide publication and
were not performed as part of this headless seal; identifying unknown cues or
proving authored audio audibly still requires later listening/controller input.

Alpha.34 adds `project_metadata_only_stable_logical_cue_id` across all **47,775
playable cues**: 2,261 standalone AUDO sounds and 45,514 individual AUSB
substreams. A selected sound can own one bounded custom title and/or multiline
note. The metadata is immediately searchable, **Labeled only** isolates named
discoveries, and collection-export metadata preserves the custom title, note,
game/catalog name, stable cue ID, and payload path.

Annotations persist in checksum/size/count-bound `audio-annotations.json` and
may form a valid annotation-only `.apf2k8mod` project. They participate in
recovery, Undo, Clear, Revert All, and project load, but remain outside modified
asset counts and the build document. Consequently an annotation alone never
receives a Modified badge, enables Build, enters APF, or authorizes replacement.
The annotation route contains no retail audio, decoded PCM, source path,
preimage, rollback byte, or replacement packet.

Alpha.33 adds `selected_exact_slot_xma1_or_pcm16_wav`: one selected-sound drop
target accepts a local regular `.xma` or exact PCM16 `.wav` for any of the
47,775 individually editable AUDO/AUSB rows. Both formats enter their existing
button-owned validator/writer path; links, directories, remote/multiple files,
unsupported rows, and busy PCM/direct/pack states are refused without mutation.

Alpha.52 widens that contract to `selected_exact_slot_xma1_or_conformed_audio`
and relabels the target **Drop .xma or audio file here**. Ordinary audio, WAV,
MP3, FLAC, OGG, M4A and similar, is converted to the selected slot's exact
channel count, sample rate and frame count before it reaches the encoder, so a
replacement no longer has to be shaped by hand first. A file that already
matches the slot exactly is passed through untouched, byte for byte, and a file
that cannot be converted is handed to the encoder unchanged so its original
refusal is preserved rather than replaced. No downstream validation was
relaxed: the conformed file still meets the link-count, RIFF-structure,
five-way shape and exact-data-size checks, then the full exact-slot allocation,
packet, complete-decode, source-reuse, target and alias contract. Conversion
needs FFmpeg on `PATH`. Because the Xbox 360 stores this game's audio as XMA1
and no redistributable XMA1 encoder exists, the final encode still uses the
user-configured encoder; dropping an already-encoded `.xma` remains the only
route that re-encodes nothing at all.
All Audio mutation/template controls fence from submission through exact worker
unregistration, and a rejected runner admission is explained.

Alpha.32 changes Audio replacement-pack admission to
`fully_validated_read_only_preview_then_explicit_apply`. Review validates every
supplied file first and reports supplied, would-change, already-current,
missing, current-modified-audio, and resulting-modified-audio counts without
staging an edit. Cancel and unchanged-only input are no-ops. Explicit Apply
reopens and revalidates the pack, then verifies an opaque token bound to exact
authored members, validated results, source, session, and current project-audio
revision. The confirmation continuation runs only after its preview worker and
lifecycle signal have drained.

Alpha.31 added one-action **Add all matching** Audio
shortlist curation across the exact applied query or Soundtrack album, with
stable deduplication, an atomic 256-sound ceiling, and a cached 47,814-row
filter result. Source switching and application close now cancel and drain
owned preview/waveform workers before the loaded private session is released;
rapid source selections coalesce to the latest request.

Alpha.30 makes preview and waveform decode genuinely
interruptible across original AUDO, original AUSB, and both staged exact-slot
replacement families. **Cancel preview**, **Cancel waveform**, selection
changes, and source transitions stop the request-owned FFmpeg/ffprobe process
group, discard partial private output, and silently drain stale results. A
rejected worker admission also returns immediately to **Play**.

Alpha.30's **792,312-byte** archive and mode-`0444` adjacent `.sha256` sidecar
remain preserved; its SHA-256 is
`6f0ca573707ba28d4fba296642e80a7337295d899605f9f3a93c90663819a999`.

Alpha.29 gave the 47,814-row Audio browser an applied
query/page token, exact-order one-level shortlist Clear/Undo, and request-owned
preview success/failure handling. Page-wide actions cannot consume a stale
table during the 180 ms search delay; selected-row actions keep their exact row
identity. A late preview result cannot start or report against a newer
selection, while a current failure restores retryable Play. The existing
transactional source-switch path was experimentally confirmed to preserve the
complete old Audio workspace after a failed or cancelled candidate load, so it
was not rewritten.

Alpha.29's **785,069-byte** archive and mode-`0444` adjacent `.sha256` sidecar
remain preserved; its SHA-256 is
`76c7e88786ffccb3a65a26acaa0698c3840b2be6fa46a6c663cfd22a9b76ea80`.

Alpha.28 adds metadata-only v2 folder/ZIP templates and
project-atomic exact PCM16 WAV batch import for all 47,775 individually
editable AUDO/AUSB sounds through a separately installed user-configured XMA1
encoder. One template may list the complete surface; one transaction accepts
at most 256 supplied WAVs. Legacy pre-encoded-XMA1 v1 packs remain the default,
byte-compatible, auto-detected route. It carries forward selected-sound PCM,
exact Position (17), native 0-99 ratings, pre-build free-space refusal, Ctrl+1
sidebar focus, a shared Ctrl+F search shortcut, larger-font-safe shell, and
descriptive accessibility text. Isolated visual QA, a real-encoder
compatibility run, authored-audio audibility proof, and the first
changed-position Xenia spot check remain pending.
Alpha.28's **781,027-byte** archive and mode-`0444` adjacent `.sha256` sidecar
remain preserved; its SHA-256 is
`33fe5e1e1c0c11001b159f8ee909f43a4640b6952e33a941753bd00230bd55df`.
Alpha.27's **772,445-byte** archive and its mode-`0444` adjacent `.sha256`
sidecar remain preserved; its SHA-256 is
`89e40ccf6e20e221137c634d170f7c7293a805efec7f820c5dd29c53e2b60c84`.
Packaged guides remain self-hash-free.
It retains alpha.13's capability-to-action parity, alpha.12's
93-scene Stadium Studio, alpha.11's complete 408-record Uniforms surface,
Gameplay and field-scorebug semantic workspaces, private whole-game Text Sheet,
Audio shortlist/reorder, 15-track stereo/mono Soundtrack album, recovery/
document workflow, bounded visual writers, and exact-byte access to all 19
named physical XMA1 banks.

Alpha.28 adds a v2 `apf2k8_mod_studio_audio_replacement_pack/v2` contract
beside the unchanged v1 pre-encoded route. The Audio workspace exposes
**Pre-encoded XMA1** and **Exact PCM16 WAV** before folder/ZIP template export;
import auto-detects either contract. V2 uses exact listed `pcm16/*.wav` paths,
accepts no more than 256 supplied WAVs per transaction, copies each WAV into a
private pinned input, and uses the existing configured encoder. The complete
set is admitted only after every output clears exact allocation, packet,
complete-decode, duration, target, baseline, alias, and cross-family source-
packet checks. Failure or cancellation stages no edit and adds no Undo action.

Alpha.27 added **Export PCM authoring template…**, **Configure XMA1 encoder…**,
**Replace from PCM WAV…**, and **Cancel PCM encoding** for a selected standalone
AUDO or semantic AUSB row. The generated template is deterministic exact-length
PCM16 silence and contains no source audio. The bridge passes only the selected
canonical WAV and a private output path through a literal no-shell argv to the
modder's separately installed native tool or Windows `.exe` via separately
installed Wine. Configuration lives in per-user application settings, not the
project. Encoder output remains untrusted until the existing RIFF, exact
allocation, packet, complete-decode, duration, alias, target, and cross-family
exact-source-packet checks all pass. Cancellation is checked before final
validation and immediately before staging; process-group cleanup covers every
success/failure/timeout/cancel path. Mod Studio cannot classify the copyright
or license of independently re-encoded PCM selected by the user.

Alpha.26 extended the retail-free batch audio authoring workflow to normal
folders and deterministic ZIP hand-offs for up to all **47,775** individually
editable sounds. The Audio tab creates a metadata-only template from current
filters, the 15-track Soundtrack album view, or the exact reviewed shortlist,
then imports supplied pre-encoded one-stream RIFF XMA1 files as one Undo action.
Each target and disclosed alias carries an optimistic replacement-only
baseline, so a stale template cannot overwrite a newer audio edit while
unrelated project work is left alone. Validation reports progress after each
complete file, and Cancel stops between files with no project mutation or Undo
entry. ZIP import privately materializes only bounded members and rejects path
traversal, symlinks/special entries, encryption, duplicate/case-colliding
names, wrappers, undeclared members, oversized expansion, and identity races.
Existing Alpha.25 folders remain accepted. The exact allowlisted Alpha.27 stage
and clean extraction pass the retail-free and isolated runtime gates. No
interactive desktop or emulator was launched.

Alpha.22 upgrades the 2,261
standalone `AUDO` rows from export-only to an experimental, target-exact XMA1
editor: Replace, individual Revert, Undo, project save/load, staged preview,
and typed Build are wired for pre-encoded one-stream RIFF XMA1. The writer is
**offline-writer-proved**. Its completed Xenia spot check is **runtime partial**:
the candidate booted, logged no XMA error, and survived five intended triggers,
but matched waveform and spectral tests did not prove audible cue consumption.
Alpha.28 accepts one selected exact-shape PCM16 WAV or a v2 pack containing up
to 256 supplied exact-shape WAVs through a separately installed encoder;
FLAC/MP3, mixed-format packs, and a bundled encoder remain unsupported.

Alpha.23 extends that strict exact-slot workflow to **all 45,514
semantic AUSB substreams** backed by **45,513 canonical physical ranges** in 19
external banks. Replace, individual Revert, Undo, project save/load,
replacement preview, and typed multi-pack Build are wired for pre-encoded
one-stream RIFF XMA1. One `cwdloop` physical range has two disclosed semantic
owners: identical alias edits deduplicate and divergent edits are rejected.
One soundtrack allocation: Track 3: crosses the end of `0A` and start of `0B`;
the pack-aware builder splits and source-guards both spans without changing or
repacking the bank descriptor. Projects contain only the user's canonical
packets and retail-free semantic metadata. Alpha.23 constructs one complete
fingerprint inventory of every `0x800`-byte source packet across both the 2,261
standalone AUDO slots and all 45,513 canonical AUSB ranges. Session admission,
project load, modified preview, and Build each reject a replacement containing
even one complete packet from either family, so a retail packet cannot be moved
between AUDO and AUSB or hidden inside an otherwise changed payload. The 40,316
unique whole-AUSB-payload hashes remain a useful inventory fact, not the
authorization boundary.

The private Alpha.23 runtime candidate booted, selected **Track 12: Bury Me
Standing Remix**, and visibly remained in playback for 25 seconds without a
crash. The objective capture experiment is now complete and
**negative/inconclusive for modified-stream causality**: the final sustained
segment matched neither the mutated candidate nor stock Track 12; the best
17-second absolute normalized cross-correlation was about `0.031`, and
candidate-versus-stock distinguishing frames favored neither meaningfully. A
self-control confirmed that the classifier could distinguish the known inputs.
This therefore proves boot/selection/stability only. It proves neither authored
audio consumption nor stock fallback, so the runtime status remains partial.
The source soundtrack decoder sweep also remains an
important authoring caveat: FFmpeg 6.1.1 decoded 18 of 30 original stereo/mono
sides and rejected 12 otherwise packet-valid retail inputs. Replacement input
must still pass the stricter complete decoder check.

A real-source final Build gate scanned both source audio domains and rejected
an 8-bit-mutated Track 12 near-retail candidate at replacement packet 0. That
candidate had passed the older whole-payload-only check. The bounded gate run
completed in 14.13 seconds with 208,896 KiB peak RSS; no private path, hash, or
audio byte is recorded in this public status. This is retail-byte-protection
evidence, not modified-audio runtime-causality evidence.

Alpha.23 also adds an honest 32-team, 53-row roster planner. For each of the 32
populated source team records, rows 1-42 are the memberships APF currently sees
at runtime; rows 43-53 are eleven **project-only** reserve choices. Reserve
plans store only authored player indices and are not applied by Build. True
53-active-player teams still require a version-pinned emulator-target XEX
consumer/accessor patch plus owned side-table storage; the planner never claims
that stock APF sees those eleven reserves.

Post-seal static follow-up closed one unsafe longshot without changing the
sealed package: stock code reads and writes `team +0x120..+0x126`, so the
earlier idea of starting packed reserves at `+0x120` is falsified. The compact
17-byte representation still fits by size, but it needs a separately owned
ROST region or emulator-allocated side table. The bounded slot-43 experiment
therefore writes no team-tail byte and conditionally exposes one pinned test
player through one exact runtime consumer only.

That emulator experiment is now implemented and independently GO-reviewed.
The final traversal-scoped hook is pinned at Xenia source commit
`d145430737f787f522e08e7d86d3e94bdde6d6a1`; its native Linux binary has
SHA-256 `e8d7fda95239d12c11a1d2b336bbed33b39d1da738a65dc2e757c16b8d215641`.
The retail-free headless runner forces null GPU/audio/input, disables title
updates, PatchDB, and plugins, uses new storage/content/cache/home/XDG roots,
and hashes the complete source tree before and after. Its focused synthetic
suite passes. A valid passive observe control then booted the pinned Xenia for
the full 180-second bound, preserved the complete source tree and `default.xex`,
and completed `path_not_reached` with
`complete_target_receipts_not_seen`. Ordinary no-input boot therefore does not
exercise the exact defensive roster-builder path. Modified behavior remains
locked until a fresh observe run deliberately navigates into that path and
records `observe_path_proved`. The research runner and pinned Xenia binary are
not part of Mod Studio's public release.

A bounded headless static inventory has now mapped the next true-53 boundary.
The pinned XEX contains 30 direct calls to the primary position-count helper
and 63 direct calls to the matching ordinal getter, spanning 19 owner
functions. At least 25 roster-class routines also access count/membership
state directly; append routines `0x84AB9B70` and `0x84AB9D50` explicitly cap
the count at 42. Most importantly, `0x84AB93D0` allocates and sorts a fixed
17-by-42 pointer workspace: its stock 3,088-byte frame is too small for
17-by-53, so literal constant edits would overwrite stack state. This
falsifies a one-byte or one-helper complete patch, but it does not falsify an
emulator-owned side table plus coordinated consumer replacements. The
observe-only follow-up is a metadata-only memory-access census across roster,
depth, gameplay, substitution, injury, stats, postgame, and reload paths. The
passive slot-43 control above did not reach that path; the census still needs a
deliberately navigated isolated run. See the
[true-53 consumer inventory](../product/APF_TRUE_53_RUNTIME_CONSUMER_INVENTORY.md).

Alpha.20 upgrades the complete/selected Audio batch archive to
the self-describing
`apf2k8_mod_studio_audio_batch_export/v2` contract. Every requested semantic
row is represented in deterministic UTF-8 `catalog.csv`, successful playable
rows are ordered in `playlist.m3u8`, and the manifest records sanitized source,
bank, role, format, sample-rate, channel, duration, soundtrack-pairing, packet,
payload-size, and payload-SHA-256 metadata without placing an export into the
project. Zero successful sounds deliberately means no playlist member. The
same atomic no-overwrite, cancellation, source-fencing, and private-retail-data
boundaries remain in force.

Alpha.21 product-wired nonempty player
first/last-name Replace/Revert through the same bounded token-preserving ROST
compiler, adds complete local alias-owner disclosure, and broadens project-load
and Build admission through one centralized fail-closed scope. Its complete
product regression passes `648/648` in `90.763s`. The real-source public
Replace/Undo/Revert/project-reopen/Build/reparse smoke and isolated-display
visual QA both pass. Alpha.20 is preserved as an older sealed checkpoint at
SHA-256
`f3f02cbefbbcd5f0890efb889948e2a34487a9f07f0a2900744d44b19da56ef8`.
Alpha.21 is preserved as another older sealed checkpoint at SHA-256
`35b7d23298ce69639ad7e2a09b24be4838de6066d22963abaf0f387dd3d4e232`.

Alpha.19 turns that 19-bank access into one
explicit product action: **Export all original banks (19)…** writes every
physical XMA1 packet bank and a source-bound integrity manifest into one
private deterministic ZIP. The archive uses stable stored member paths,
records the exact size and SHA-256 of every bank, preserves every descriptor
owner and derived role, and marks every entry as an original rather than a
replacement. Publication is atomic and no-overwrite: a fatal safety or archive-
integrity failure cannot publish a partial destination, and an existing
destination is never replaced. An ordinary per-bank export failure is recorded
and later banks continue. Cancellation is checked between complete banks,
never midway through a bank copy, and the manifest accounts for every requested
bank as successful, failed, or cancelled. This export contains retail audio
and must remain private; it never enters a shareable `.apf2k8mod` project.

The current release has replaced the failed generic ROST recompressor with
a token-preserving compiler and exposes narrow, reversible player/team-name
editing plus all 31 independent player base ratings. Ratings
can be changed individually or through a guarded 2,254-player private CSV.
Rating edits use semantic player/attribute IDs and strict user-authored `0..99`
integers; an existing native `100` is displayed exactly and remains revertible.
This is native per-attribute editing of 31 independently stored rating bytes,
not a rescaled presentation layer. Overall is derived, while Gold/Silver/Bronze
tier, abilities, and roster structure are separate systems. Player-name,
team-name, rating, and exact Position (17) deltas compose into one rebuilt outer
entry. Position Apply and Revert author the native `+0x34` byte and required
`+0x35` mirror atomically; abbreviations, jersey numbers, membership, depth
charts, abilities, and Gold/Silver/Bronze tier remain product-locked and
separately scoped.

The runtime receipts are positive but carefully bounded. `Americans` →
`CODEXTEAM` booted through first-run team construction and rendered in Logo
Selection, Team Summary, and Team Select. Dan Marino Speed `40` → `99` changed
exactly one decoded byte, preserved 284,014 of 284,015 H7A tokens, booted, and
loaded/rendered his player card without the old `0x84AB1D40` startup crash.
APF has no numeric ratings screen, so the latter proves transport and player-
record consumption, not a measured on-field Speed effect.

The matching player-name experiment is now positive. Dan Marino's six-character
last-name allocation was changed `Marino` → `CODEX`; exactly six decoded bytes
changed inside its 14-byte allocation, 284,010 of 284,015 H7A tokens were
preserved, all 40 team names, all 120 team identity fields, and all 63,112 base
ratings stayed unchanged. Xenia visibly rendered both **Dan CODEX #13 QB** in
Gold-player selection and **QB #13 DAN CODEX - GOLD STAR** on the Star Card,
then exited normally without `0x84AB1D40` or an access violation. This proves a
bounded exact-allocation player first/last-name route; it does not automatically
prove either abbreviation family, jersey numbers, or roster-capacity changes.

Alpha.21 turns that bounded result into a reversible product route for 3,191
nonempty player-name allocations serving 4,482 writable first/last references.
Together with 40 team display-name allocations, the package exposes 3,231
product-editable name allocations. There are 429 shared editable player-name
allocations; the largest has 23 owners, and 61 span both first- and last-name
fields. The details panel lists every semantic owner and warns that one edit
changes them together. The zero-capacity empty allocation, abbreviations,
mixed/unknown scopes, jersey numbers, and roster structure remain locked.

**Export ratings sheet…** and **Import ratings sheet…** form one private,
spreadsheet-friendly bulk editor containing all 2,254 player rows and all 31
exact base-rating columns. The v2 sheet is source-bound, exports active project
values, publishes atomically with owner-only permissions, and never enters a
shareable project. Preview validates all 69,874 cells, distinguishes hard
source conflicts from explicitly confirmable project conflicts, and rechecks
the file plus active-edit fingerprint before one atomic Apply/Undo action.

The full-source v2 smoke covered 2,254 rows, 28 rating columns, indices
0..2253, exact observed range 0..99, Dan Marino Speed 40→99, confirmed conflict
replacement, Undo, project-ZIP inspection, and identical `0A` SHA-256 before
and after. This retail roster contains zero source-100 cells; native-100
preservation/revert remains an engine-compatible contract covered by the
focused synthetic fixture. All private CSVs were deleted after the smoke.

Alpha.14 gives Audio
an explicit, cancellable waveform loader that reuses the verified private WAV
route without decoding on selection; long PCM16 files are sampled within a
fixed memory bound and physical bank/index rows remain ineligible. The complete
Audio batch route accounts for all 47,814 semantic rows in one atomic XMA/WAV
ZIP: 2,261 standalone cues and 45,514 addressed substreams use the verified
single-sound exporter, while all 20 AUSB index rows and 19 physical-bank rows
are preserved in that cue-catalog manifest as unsupported. Alpha.19 adds a
separate whole-bank route for those 19 physical rows; it does not pretend that
a raw multi-cue bank is a directly playable or replaceable individual sound.

Alpha.20 makes the cue-catalog route self-describing rather than
requiring Mod Studio to interpret its manifest later. Both complete and
selected archives carry `catalog.csv`, successful rows carry exact exported
file size and SHA-256, and `playlist.m3u8` contains successes only. The root
manifest and completion receipt state payload bytes, catalog-record count, and
playlist-record count and hash the companion catalog/playlist members.

The dedicated Field Art workspace inventories 258 honest records in seven
groups and 125 packages: 235 endzone
records, four field scenes, four radiance records, six divot/weather records,
three overlays, four practice scenes, and two penalty curves. Its semantic
search/filter and normal preview/export routes are wired. The original six
bases plus 215 extras (package-659 weave/dirtmaps and format-18 endzones)
have exact Replace/Revert/project/Build transports (221 slots). Thirty-nine
format-59 DXT5A `endzone_l1` layers stay inspect/export-only. Runtime
visibility is unproved.

Rosters & Players exposes a bounded map of 3,273 fixed UTF-16BE allocations,
3,272 of which are nonempty. Those allocations serve 4,628 mapped player/team
identity references. The sealed Alpha.20 GUI enables exact team display names;
the current Alpha.54 source carries forward Alpha.21's 3,191 nonempty pure
player-name allocations and discloses every alias owner locally. Projects store
only authored replacement text and the established offset-free target contract,
not retail names, source strings, alias-owner lists, records, preimages, or game
bytes. Both abbreviation families remain runtime-unproved and inspection-only.
The old generic-rebuild negative remains diagnostic history, while the current
[team-name result](../product/APF_ROSTER_IDENTITY_TOKEN_PRESERVING_RUNTIME.md)
and [rating result](../product/APF_PLAYER_RATINGS_TOKEN_PRESERVING_RUNTIME.md)
document the token-preserving positive route. Jersey numbers remain read-only
in that on-disc project transport; the separate Save Players raw-save lane now
uses the exact APFe packed field with independent byte verification.

The current capability registry contains 70 records globally and 37 APF
records. The APF product surface resolves to 19 Editable, 8 Preview,
3 Export-only, 4 Proof, and 3 Research cards, with zero Coming Soon cards.
Every exposed card binds to a real desktop handler or an explicit, evidence-
bounded findings surface; no placeholder action advertises unfinished work.
**Rosters & Players** is Editable through its exact team-display-name and
per-attribute base-rating handlers and its bounded player-name handler.
Abbreviations, zero-capacity or mixed-owner names, on-disc jersey numbers, and
on-disc roster structure remain visibly locked. The separate raw **Save
Players** workspace exposes its proved 149 packed/numeric fields, 15 bounded
text fields, and count-preserving membership swaps without implying on-disc
ownership. **Menus & Text** remains correctly Editable
through its real bounded in-place writer for
2,410 of 2,413 TXT/STRG allocations; it does not depend on a fictional file-
extension input. The hidden `jersey_06_runtime` record remains a proof alias
and does not create a duplicate desktop editor.

Stadium Studio inventories all 93 exact `stadium` SCNE records, derives a
source-hash-fenced private glTF on demand, and provides orbit, pan, zoom, reset,
surface picking, private scene-ZIP export, and same-outer package inspection.
The pinned outer-14/inner-8 scene closes an exact 89-node → 84-material →
78-embedded-TXTR ownership join. Clicking a surface lists only its owned
textures; all 78 support target-size auto-resizing, full-mip replacement,
Revert, source-fenced copied-`1A` Build, and independent full-volume
verification. The same scene also maps 77 catalog-authorized surfaces to a
production POSITION-only glTF hand-off. Exact vertex count and expanded
triangles are mandatory. UVs, normals, materials, attachments and every
non-POSITION byte remain exact. Runtime visibility and ownership for the other
stadium scenes remain unproved, so their package rows stay browse/export-only.

Alpha.11 separates the 96 proved jersey/pants/helmet/shoulder material writers
from 312 additional uniform/equipment records without hiding or duplicating
anything. Sliders & Gameplay now contains 21 mapped stock slider definitions
and 17 retained draft-lineage weights; no current profile value or unproved
patch is presented as editable. Scorebug & Presentation now separates its
eight-row semantic map, bounded `digital_font` editor, and 25 raw assets.

Audio exposes 47,814 semantic rows: 2,261 standalone sounds, 20 AUSB
descriptors, all 45,514 addressable substreams, and 19 named physical packet
banks owned by 20 descriptor links. A physical bank can be exported exactly as
`.bin`, but it cannot Play, enter a shortlist, or Replace because it is a
multi-cue container. It can now also participate in the private all-19-bank
bundle without changing that limitation. Playable-row wording promises
WAV/Play only when that individual decode verifies.

The previous Alpha.22 package introduced editing for the 2,261 standalone rows through a
strict exact-slot route. Each supplied RIFF must contain one XMA1 stream whose
channels, sample rate, encoded allocation, packet headers, and decoded sample
count match the selected target. The project retains only canonical
user-supplied packets and bounded target-shape metadata. Its release-era gate
rejected exact whole-cue matches within the source AUDO family. Alpha.23
supersedes that family-local check with the cross-domain complete-packet
authorization described below.

Alpha.23 applies the same deliberately narrow authoring model to
all 45,514 AUSB substream rows. Those semantic rows resolve to 45,513 canonical
physical ranges: exactly one `cwdloop` range has two owners. The product
discloses both affected IDs before Replace; byte-identical edits through both
aliases collapse to one physical write, while different payloads targeting the
same bytes fail before publication. Of the physical ranges, 45,512 occupy one
pack span and the Track 3 stereo soundtrack range occupies two spans across
`0A`/`0B`. Build validates the live semantic target, the complete cross-domain
`0x800`-packet authorization inventory, and every individual source span, then
writes only the disposable staging copy. Session admission, project load, and
modified preview apply the same packet gate. The 19 complete physical bank rows remain raw private exports;
users edit their individually addressed substream rows rather than replacing a
whole opaque bank.

Alpha.13 also makes that boundary visually unambiguous:
physical-bank selection hides single-sound Play, says **Choose a sound to
shortlist**, and gives long technical identity text more width and height.
Global disabled styling covers primary, secondary, utility, Build, and Launch
controls, and Stadium shows **Replace (locked)** instead of a disabled control
that can retain active orange styling.

Alpha.5 added transactional Audio export for any
1-256 currently filtered playable rows as one original-XMA or verified-WAV ZIP,
including mixed AUDO/AUSB selections and a useful metadata manifest. This makes
bounded slices of the very large commentary banks practical while replacement
correctly remains disabled.

Alpha.6 adds a coordinate-stable Audio source/bank selector with playable
counts. It
intersects with search, kind, and role for paging, decoded export, and bounded
sound ZIP export, making every soundtrack or commentary bank directly
discoverable without knowing its hidden name first.

Alpha.7 adds a session-only Audio shortlist. A modder can collect up to 256
playable sounds across unrelated searches, pages, roles, and banks, see exact
selection badges/counts, and export the ordered selection through the existing
transactional original-XMA or verified-WAV bundle route. The shortlist holds no
audio bytes, never enters a project, and clears when the loaded model changes.

Alpha.8 gives `.apf2k8mod` projects normal document behavior: first Save names
the project, later `Ctrl+S` fast-saves the exact remembered file, Save As can
copy a clean named project, and the title distinguishes untitled, dirty named,
and clean named states. Dirty state no longer aliases replacement count, so a
final Revert All remains an unsaved zero-edit document until explicitly saved
or discarded. Expected-target fingerprints protect foreign files and project
opening validates into a candidate session before committing. Source/project
switches and close use Save/Discard/Cancel. Recent-project menus and automatic
crash recovery remain explicitly deferred to alpha.9.

Alpha.9 closes that deferred document-safety gap. It remembers the selected ISO
or extracted folder and protected projects, autosaves authored changes through
the same replacement-only project writer, and binds recovery to the selected
path plus recognized `0A` hash. Recover/Later/Discard, manual recovery, stale
disabled recents, coalescing, source fencing, and source-selective cleanup are
all product-wired. A postponed recovery for another source is preserved instead
of being overwritten. Playable Audio collection ZIPs also carry an ordered
`playlist.m3u8` beside their manifest.

Alpha.10 makes two already-owned data surfaces practical for real modding work.
The Universal Text inspector can export all 2,413 TXT/STRG allocations to one
private, source-bound UTF-8 CSV and atomically import valid replacements/reverts
as one Undo action. The sheet contains original game strings and therefore must
stay private; shareable projects still contain authored replacements only. In
Audio, **Review selected** exposes the exact shortlist insertion order with
local paging, play/export/remove, and Move up/down controls that determine ZIP
and playlist order, then restores the prior browser state. **Soundtrack album
(15)** exposes the paired `jukeboxmusic` stereo masters by default and the
`jukebox22` mono companions through a selector. Track numbers come from owned
bank indices; artist/title remain explicitly Unknown.

The packaged application has a complete per-user delivery path:
`install.sh`, `uninstall.sh`, a location-independent portable launcher, an
absolute app-menu command, atomic staged updates, and authenticated cleanup
that preserves every user-data directory. The release/runtime gates exercise
that lifecycle headlessly in an isolated home before a package can ship.

Last updated: 2026-08-03

## Historical alpha.53 candidate boundary: headless crest pipeline, save assignments, roster parity, and model export

- **Team crests:** all 118 source-resolved `uniform_logo_00.iff` through
  `uniform_logo_117.iff` packages are selectable. One staged 512×512 RGBA crest
  is mirrored into `logo_l0` and `logo_l1` in the selected package and matching
  uniform-logocache index. Both mip tails are regenerated. The package and cache
  writers publish a new copied `0A`; the cache result is independently reparsed
  across all 236 layers and verified against the whole volume.
- **Uniform wordmarks:** all 206 `uniform_textlogo_00.iff` through
  `uniform_textlogo_205.iff` packages have a separate typed Wordmarks editor.
  Contain/Cover import produces exact opaque 512×128 art, all six tiled BC1 mip
  levels are regenerated inside the original H7A/IFF allocation, and the
  independent verifier proves the copied volume changed only the selected
  package. This does not alias or reshape the 118 square crest catalog.
- **Fixed-profile shell-atlas route:** `front_crown_to_rear_v1` is built into a
  copied `0A` by the normal headless editor path. Projects retain the semantic
  512×512 design. The compiler maps fixed physical shell Y/Z coordinates
  bilaterally into the exact stock high/low UV atlas, routes the existing shell
  draw to the crest material, and replaces the old overlay indices with
  in-range zero-triangle degenerates. Shell vertices, UVs, indices, and
  accessory draws remain exact. It creates no Xenia patch and never edits
  `default.xex`.
- **Honest full-shell import:** Normal logo (recommended) never passes painted
  RGB directly to the crest writer. It requires confirmed shell/two-detail
  rendered colours, shows the palette-mapped preview and error, then emits a
  zero-blue, fixed-alpha, joint-quantized red/green mask. APF region mask
  (advanced) instead enforces the exact four-bit lattice, zero blue, a red/green unit simplex, no
  hidden transparent RGB, and nonempty art before placement. Source-only colour
  suggestions are labeled as suggestions and never presented as the game palette.
- **Exact build boundary:** the v24 all-package headless gate compiled and
  reparsed 121 outer entries in memory: all 118 source-resolved crest packages,
  cache directory 171, cache payload 213, and shared helmet outer 1310. A staged
  custom-team appearance adds outer 1126. The source remained unchanged, all
  117 non-selected retail crest pairs were RGBA-preserving migrated, the
  selected l0/l1 package layers are the same fixed shell atlas, mip tails were
  regenerated, every rebuilt package reparsed, and the independent cache/shell
  verifiers passed. The exact atomically published candidate also passed an
  independent 118-package/236-layer reopen and a 10-view static asset-space
  visual gate at both stock helmet LODs. Visual review found an authentic
  shell-spanning Eagles wing with coherent side/front/rear/crown coverage and
  no low-LOD smears, gaps, holes, seam breaks, or visible UV artifacts. This is
  a static Eagles visual-match proof only. No Xenia, Wine, emulator, controller,
  or FIFO participated. The frontend menu-cache path is statically mapped;
  gameplay consumption and the scorebug dynamic sampler's package-versus-cache
  resolver, plus Xbox 360 hardware parity, remain unproved.
- **Raw-save custom-team appearance:** the Custom Team Appearance panel can
  inspect raw `Roster.ROS`, map user-facing IDs 24-31 to save-local ROST slots
  32-39, and write one separate verified payload and receipt. Each selected
  team's HOME/AWAY palettes and helmet/crest selectors are bounded to an exact
  112-byte union; source SHA binding, unique aligned pointer ownership,
  no-overwrite publication, reparse, and independent verification are enforced.
  `CON `, `LIVE`, and `PIRS` STFS packages can emit a verified patched raw
  handoff for external reinjection/rehash/resign; Mod Studio never signs or
  labels that output as a container. An already
  accepted team's Edit Team Package screen is the required route for a future
  live witness; New/Create Team remains insufficient.
- **Raw-save player editor:** Save Players opens a raw `Roster.ROS` or verified
  STFS extraction and exposes 149 exact packed/numeric fields per player: 31
  base fields, 77 boolean abilities, five motion/style fields, number, mirrored
  position, tier/depth, appearance/equipment, and identity IDs/metadata. All 15
  known player UTF-16 fields use existing-allocation-only writes with alias
  disclosure. Membership is swap-only between populated counted slots, so team
  counts, global uniqueness, the player multiset, and 42-slot capacity remain
  exact. Output is a new raw payload plus a verifier-reconstructed byte receipt.
  Overall, capacity expansion, arbitrary insertion, and runtime consumption are
  not claimed.
- **Raw-save playbook assignments:** the Save Assignments tab lists all 40 team
  slots and 69 named books: 36 offense and 33 defense: then stages both sides and
  writes a new save plus manifest. Source SHA binding, no-overwrite/no-alias
  publication, exact byte accounting, reparse, unchanged-table checks, and an
  independent verification pass are enforced. Synthetic fixtures remain green.
  A private raw-save witness parsed 40 teams / 69 books, changed slot 32 offense
  25→13 and defense 56→32 in exactly two fields / three bytes, independently
  reopened to IDs 13/32 with the book table unchanged, then reverse-patched to
  the byte-exact original. Gameplay consumption remains unproved. Signed STFS
  sources now produce only a verified raw handoff and still require external
  reinjection, rehashing, and resigning.
- **On-disc stock assignment routes:** Assignment Routes exposes all 586 plays
  × 11 player slots. It copies an exact stock descriptor plus a correctly
  re-encoded pointer to an existing same-resource chain, or stages a reciprocal
  swap as one Undo action. Project/save/load/Revert/Build carry logical selectors
  only. The compiler independently reparses the fixed MASTER body, preserves
  all nodes, names, formations, the exact formation/play membership bitmaps and
  opaque tails, and refuses any batch that changes the distinct chain-start set.
  Freehand waypoint/opcode, new-play/formation, and DRCT authoring remain
  unavailable; runtime consumption is unproved.
- **Paired stock roster audit:** all 1,344 RPCS3/Xenia APFe rows are classified
  positionally. The exact `TeamJerseyBytes` RGBA-to-ARGB platform serialization
  explains every uniform-blob difference. After normalization: 1,312 equivalent,
  RPCS3 Mike Haynes versus Xenia **Mark Smith** as the one stock identity
  variant, 31 randomized Atoms fillers, and zero unexplained. The duplicate
  `RunCoverage` label and eight trailing unlabeled fields remain explicit schema
  hazards; no label is invented.
- **Helmet/player glTF round trip:** Uniforms & Equipment exposes Model Export
  cards for `helmet_00` at outer 1310 / inner 128 (33 meshes) and `player` at
  outer 1310 / inner 273 (one mesh). Export creates `.gltf`, `.bin`, and
  source-bound v2 metadata. Import accepts only same-count POSITION edits whose
  expanded triangles match the current source exactly, then writes a new `0A`
  and hash-only receipt. POSITION W, normal, packed tangent/UV, blend/skin,
  attachment, material, animation, collision, topology, and sibling bytes stay
  exact. This is not arbitrary helmet-mold/model replacement and has no runtime
  visibility claim.

## 0.1.0-alpha.51 candidate boundary: the executable answers three open questions

- Source/UI identity is `0.1.0-alpha.51`. Capability changed: three more editable
  rating bytes, and `endzone_l0` now accepts edits.
- **Player ratings: 31 editable bytes, up from 28, and every name now comes from
  the executable.** `tools/xex_extract_pe.cpp` decrypts `default.xex` into its
  54 MB loaded image, which holds an attribute descriptor table at `0x820E4D94`
  27 records of stride `0x60`, each with the UI abbreviation at `+0x00`, the
  display name at `+0x0C`, and a pointer at `+0x18` to that attribute's own
  setter. Each setter's `stb` displacement names its byte, decoded from the
  instruction words for all 27 records.
- The name-to-byte mapping already shipped was **correct**. The alpha.50 research
  above predicted a shift and that prediction was wrong: APFe's `SFLSettings.csv`
  row *order* is genuinely the record's byte order, but its row *names* are
  misassigned. An APFe-derived relabelling was applied and reverted the same day.
  `docs/research/apf_rating_slot_settlement.md` keeps the whole path including the
  wrong turn.
- `0xBD`, `0xC5`, `0xD2` became editable fields instead of excluded neighbours. All
  four bytes the descriptor table does not name (`0xBD`, `0xC5`, `0xD2`, `0xD4`)
  carry a neutral label; no guess is adopted.
- Index bytes are no longer offered as free 0-99 sliders. Kicking Style (`0xD1`)
  and the unnamed `0xD2` are enums in the stock roster, so an unobserved value is
  refused in `validate_field_value`: at the writer, covering the desktop panel,
  the ratings CSV and the CLI.
- **`endzone_l0` accepts edits.** The minimum-cost H7A parse recovers ~585 bytes on
  that block, more than the 21-byte shortfall that had forced a refusal once
  overlapping matches were correctly forbidden. A quadratic candidate walk in that
  encoder was fixed at the same time: 1.44 MB went from over six minutes without
  finishing to 28 seconds.
- **The crest rectangle is pixel-shader constant `c29`**
  `ReverseLogoScaleAndOffset`, one `float4`, compiled default `(1, 1, 0, 0)`, in
  three `ps_3_0` variants. It is not in any asset, which is why the crest box never
  responded to texture edits. New tool `tools/apf_xex_shader_interfaces.py` reports
  all 130 shader constant interfaces from a user's own image. The uniform
  region-colour scheme is declared outright by a sibling shader: `RegionMap` plus
  `Region0Weight`..`Region5Weight` plus `Palette[6]`.
- Register numbers are reused across register-compatible variants: `c29` is
  `WeaveRepeat` in the cloth shader: so any executable patch must be scoped to the
  bound shader, never to the register.

## 0.1.0-alpha.50 candidate boundary: rating-slot research, no code change

> **Superseded by alpha.51.** The prediction below was wrong. APFe's row *order*
> is the record's byte order, but its row *names* are misassigned, and the mapping
> this project already shipped was correct. The executable's own attribute
> descriptor table settled it.


- Source/UI identity is `0.1.0-alpha.50`. No capability or writer changed.
- The rating-slot disagreement between our labels and APFe's is settled
  statistically by APFe's own `SFLSettings.csv`, which lists 31 attributes in a
  fixed order that maps 1:1 onto bytes `0xBA`..`0xD8`. Written up in
  `docs/research/apf_rating_slot_settlement.md`; the registry is deliberately
  not rewritten until a save-diff confirms it.

## 0.1.0-alpha.49 candidate boundary: a built-in pixel editor

- Source/UI identity is `0.1.0-alpha.49`. No capability or writer changed.
- The team-logo panel gains **Edit…**, which opens the crest at its exact
  512x512 size with pencil, eraser, fill, eyedropper, colour picker and zoom.
  There is no resize control, so what it saves is always the right shape.
- Editing twice continues from the staged edit rather than starting over from
  retail.

## 0.1.0-alpha.48 candidate boundary: a crest no longer has to already be 512x512

- Source/UI identity is `0.1.0-alpha.48`. No capability or writer changed.
- The team-logo panel refused any image that was not already exactly 512x512,
  which stopped helmet-crest work at the first step: a logo pulled from
  anywhere is never that size. It now offers to fit the image and reports
  exactly what it did. The proved writer still receives an exact 512x512 RGBA
  PNG and is untouched.
- A crest pads rather than crops, keeping the whole shape on transparency.
  Cropping the sides off a logo to fill a square is the wrong answer.
- The chooser accepts JPEG, BMP, GIF, WebP and TGA as well as PNG.

## 0.1.0-alpha.47 candidate boundary: no APF change

- Source/UI identity is `0.1.0-alpha.47`. Version parity only.

## 0.1.0-alpha.46 candidate boundary: no APF change

- Source/UI identity is `0.1.0-alpha.46`. Version parity only.

## 0.1.0-alpha.45 candidate boundary: no APF change

- Source/UI identity is `0.1.0-alpha.45`. Version parity only; the 2K5 side
  gained the All Textures workspace and a corrected linear-texture decode.

## 0.1.0-alpha.44 candidate boundary: no APF change

- Source/UI identity is `0.1.0-alpha.44`. Version parity only; the 2K5 side
  fixed a tab regression and made capability cards honest about where editing
  actually happens.

## 0.1.0-alpha.43 candidate boundary: no APF change

- Source/UI identity is `0.1.0-alpha.43`. No APF capability or behaviour changed;
  the bump keeps the two products' shipped versions in step after a 2K5-only fix.

## 0.1.0-alpha.42 candidate boundary: shared PNG importer accepts real PNGs

- Source/UI identity is `0.1.0-alpha.42`. No APF capability changed.
- The shared PNG importer accepted only colour type 6 at bit depth 8,
  non-interlaced. Every colour type and bit depth the specification defines is
  now decoded and widened to RGBA internally.

## 0.1.0-alpha.41 candidate boundary: shared registry grew a textures surface

- Source/UI identity is `0.1.0-alpha.41`. No APF capability changed.
- The shared capability registry gained `nfl2k5.textures.all_p8` and a
  `textures` surface scoped to NFL 2K5, so the APF runtime gate's shared row
  count moved from 66 to 67. APF's own 34 capabilities are untouched.

## 0.1.0-alpha.40 candidate boundary: the game partition is found, not guessed

- Source/UI identity is `0.1.0-alpha.40`. No capability changed.
- A legally dumped disc could be refused with "does not appear to be a valid
  xbox iso image". The bundled `extract-xiso` probes exactly four partition
  offsets (`0`, `0x0FD90000`, `0x02080000`, `0x18300000`) and rejects anything
  else -- the same defect the 2K5 lane was fixed for, hidden in a vendored
  binary. The disc is now read with the project's own XDVDFS reader first,
  which searches sector-aligned positions for the magic and confirms a
  candidate at both ends of the header sector; `extract-xiso` stays a fallback.
- A disc for another console is now named rather than called invalid. The
  prompting report was the PlayStation 3 release of the same game, named
  `.iso`. ISO 9660 volumes, PS3 discs, STFS packages and ZIP/RAR/7z archives
  are identified by structure and reported by name.
- Only the six files the editor reads are extracted: the supported USA dump
  resolves in ~26s and 3.9 GB rather than unpacking the whole 7.8 GB disc.
- The identity ledger is unchanged and all six files come out byte-identical
  to it.

## 0.1.0-alpha.39 candidate boundary: a disc image is identified by its contents

- Source/UI identity is `0.1.0-alpha.39`. No capability changed.
- Selecting an APF disc image no longer requires the whole container to hash
  to the project's own rip. Xbox 360 dumps vary as much as original-Xbox ones,
  and the real identity check already ran straight afterwards against the
  per-file ledger (0A/0B/1A/1B and default.xex by exact size and hash). The
  container gate refused legal dumps before that stronger check could run --
  the same defect the 2K5 side was fixed for. The container hash is still
  recorded and still keys the extraction cache; it is simply no longer a gate.

## 0.1.0-alpha.38 candidate boundary: text output is LF everywhere

- Source/UI identity is `0.1.0-alpha.38`. No capability changed.
- Every shipped module now pins the line ending when it writes text. Text mode
  on Windows rewrites `\n` as `\r\n`, so any generated file later hashed or
  size-checked could never match. 38 call sites across 29 files.

## 0.1.0-alpha.37 candidate boundary: sibling imports on installed Windows

- Source/UI identity is `0.1.0-alpha.37`. No capability changed.
- Fixed: shipped `tools/*.py` import each other, and the embeddable CPython the
  installer ships defines `sys.path` from its `._pth` without adding a script's
  own directory. `apf_texture_patch` and `apf_roster` among others therefore
  raised ModuleNotFoundError on installed Windows copies only -- never from the
  tarball, never in CI. Each shipped tool now restores its own directory, and
  the `._pth` lists `app\tools` as a second guard.

## 0.1.0-alpha.36 candidate boundary: failed-build cleanup on Windows

- Source/UI identity is `0.1.0-alpha.36`. No capability was added, removed or
  re-graded; the registry stays at 65 capabilities.
- Fixed: every `_abort_reserved` unlinked the failed output while its descriptor
  was still open. Correct on POSIX, impossible on Windows, and the resulting
  PermissionError was swallowed, so a failed build left a stray partial output
  and the next build refused to overwrite it. The unlink is now retried after
  the close, so POSIX keeps its window-free ordering and Windows still cleans up.
- Surfaced by an outside contributor's stricter test on the Windows runners;
  every test of ours that reaches this path is gated on retail data.

## 0.1.0-alpha.35 candidate boundary: Windows texture writers

- Source/UI identity is `0.1.0-alpha.35`. No capability was added, removed, or
  re-graded: the registry stays at 65 capabilities and every ladder position is
  unchanged. This boundary exists because four shipped writers could not run at
  all on Windows.
- Fixed: `tools/apf_field_art_patch.py`, `tools/apf_logo_patch.py`,
  `tools/apf_logocache_patch.py` and `tools/apf_texture_patch.py` passed
  `os.O_CLOEXEC` to `os.open` as a bare attribute. CPython on Windows does not
  define that name, so each raised `AttributeError: module 'os' has no attribute
  'O_CLOEXEC'` before doing any work. `tools/apf_uniform_mip_patch.py` inherited
  the fault through `archive_patch._reserve_new`. Field art, team logos, the
  logo cache, the generic texture writer and uniform mips were therefore all
  unusable on Windows; a user reported it against the endzone flow.
- The flag is now `getattr(os, "O_CLOEXEC", 0)`, matching the 284 sites that
  already used that form. **No guarantee is weakened by the fallback to `0`:**
  PEP 446 makes every descriptor CPython creates non-inheritable on all
  platforms, so close-on-exec is enforced by the interpreter rather than by this
  flag. The descriptor-ownership, inode-identity and fail-closed refusal
  contracts are byte-for-byte the ones alpha.34 proved.
- Guarded against recurrence by
  `tests/mod_editor/test_shipped_tools_posix_only.py`, which needs **no retail
  data**: the reason the previous suite reported Windows/macOS/Linux parity and
  still shipped this. It scans every file in both release allowlists for bare
  POSIX-only `os.open` flags, and it deletes those names from `os` to drive each
  shipped writer's real reservation path, asserting the fail-closed refusal still
  refuses for the right reason. Both discover their targets from the allowlists,
  so a writer added later is covered without editing the test.

## 0.1.0-alpha.34 candidate boundary: release prep in progress

- Source/UI identity is `0.1.0-alpha.34`. The Audio workspace exposes **Your
  cue label & notes**, **Save label**, **Clear**, annotation-aware search, and
  **Labeled only** for exactly 47,775 playable cues under
  `project_metadata_only_stable_logical_cue_id`.
- One annotation owns only a stable standalone-AUDO or individual-AUSB cue ID,
  custom title, and note. The bounded `apf2k8_audio_annotations/v1` document
  rejects container IDs, duplicate cue IDs, excess rows/text, control/format
  characters, and ambiguous duplicate JSON keys at the project boundary.
- `.apf2k8mod` binds `audio-annotations.json` by exact filename, SHA-256, size,
  and count. Annotation-only projects are valid and recoverable. Labels and
  notes participate in project mutation history but remain separate from
  replacement modifications and the composed build document.
- Matching/shortlist Audio export metadata carries custom title, note, and the
  preserved game/catalog name. Playlist display prefers the custom title; the
  logical cue ID, export identity, and payload path remain stable.
- Release work is intentionally unfinished: the allowlist and 67-module import
  closure are prepared, but exact feature-source pins, synthetic clean-stage
  runtime proof, final tests, staging, deterministic packaging, and independent
  audit wait for core/GUI freeze. Alpha.33 remains the sealed release.

## Five-line Alpha.34 status

- **Shipped:** source-level release preparation for the retail-free per-cue label/note workflow; no Alpha.34 package has been claimed or published.
- **Experiment result:** the pre-change Alpha.33 clean extraction still passes its 104-file retail-free and 66-module runtime gates; Alpha.34 final tests are pending feature freeze.
- **Blocked on the user:** nothing blocks headless implementation or packaging; assigning accurate cue titles still requires later human listening.
- **Next step:** freeze core/GUI, add exact source pins and a synthetic annotation runtime exercise, run the complete suites, then stage and independently audit Alpha.34.
- **Deliberately not done:** no Alpha.34 hash, archive size, package metrics, sealed status, audio-runtime claim, active desktop use, or mouse control is asserted before those gates pass.

## 0.1.0-alpha.33 candidate boundary: sealed receipt

- Source/UI identity is `0.1.0-alpha.33`. The selected-sound Audio panel adds
  **Drop .xma or exact PCM16 .wav here** under the contract
  `selected_exact_slot_xma1_or_pcm16_wav`.
- One captured editable row owns the drop. `.xma` dispatches to the established
  standalone AUDO or AUSB-substream exact-slot writer; `.wav` dispatches to the
  established user-configured encoder bridge. Both keep the existing Undo,
  project, source-packet, decode, shape, alias, and Build boundaries.
- Admission accepts exactly one local regular non-symlink `.xma` or `.wav`.
  Raw banks/index rows, directories, links, remote URLs, multiple files, other
  extensions, active PCM/direct-XMA1 encoding/replacement, and active pack
  review/Apply are refused before mutation. All Audio mutation/template controls
  stay fenced from submission through worker-idle. No encoder or retail audio is added.
- The focused lifecycle/drop selection passes 17/17, independent review's
  relevant GUI/backend selection passes 68/68, the complete APF suite passes
  504/504, and the combined cross-title suite passes 1113/1113. Independent
  review is GO with no P0/P1 finding.
- The exact stage and clean extraction each contain 104 files, 15 directories,
  zero links/bytecode, and 3,458,863 file bytes. Both pass the retail-free
  release gate, 66-module runtime gate, desktop validation, four shell syntax
  checks, and post-runtime release recheck. The 119-member deterministic rebuild
  is byte-identical. The mode-`0444`, 808,649-byte archive is
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.33-linux-x86_64.tar.gz`; its
  authoritative adjacent sidecar records SHA-256
  `e071a6b42bbc5270c1cee2517c27c3115de03966977b1b178b92649e18982270`.
  Alpha.32 and Alpha.31 re-verify unchanged; temporary verification output was
  moved recoverably to Trash.

## Five-line Alpha.33 sealed status

- **Shipped:** Alpha.33 is sealed with selected-sound `.xma`/exact-PCM16 `.wav` drag and drop through the existing safe writers; Alpha.32 remains preserved unchanged.
- **Experiment result:** 17/17 focused lifecycle/drop, 68/68 independent relevant, 504/504 APF, and 1113/1113 combined checks pass; stage/extraction gates and deterministic rebuild are green.
- **Blocked on the user:** real-tool compatibility and audibility need a legally obtained XMA1 encoder plus independently authored PCM. Configure it in **Audio → Configure XMA1 encoder…**, create a PCM16 pack or selected template, import it, then return the exact tool/version/argv and accepted project or error. True-53 observation still needs deliberate isolated controller navigation into a roster/depth/gameplay path.
- **Next step:** return to 2K5 for project-backed Audio cue labels/notes, then bring the same discovery workflow to APF where its project schema allows.
- **Deliberately not done:** Alpha.33 does not bundle/certify an encoder, accept FLAC/MP3, weaken validation, prove authored audio is consumed, claim positions or rows 43-53 are runtime-active, or use the active desktop/pointer for visual QA. Re-encoded audio rights remain the mod author's responsibility.

## 0.1.0-alpha.32 candidate boundary: sealed receipt

- Source/UI identity is `0.1.0-alpha.32`. The reviewed candidate was sealed as
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.32-linux-x86_64.tar.gz` with
  mode `0444`, size 804,083 bytes, and authoritative SHA-256
  `d80e690d3eec13b962ecaa96d6b2f725f0e2beaa71d8ce137a860e4d67735de1`.
  Its adjacent 119-byte mode-`0444` sidecar passes `sha256sum -c`. Alpha.31's
  sealed artifacts remain unchanged.
- `AUDIO_REPLACEMENT_IMPORT_CONFIRMATION_CONTRACT` is
  `fully_validated_read_only_preview_then_explicit_apply`. The preview receipt
  is sanitized count metadata plus an opaque token; it contains no audio bytes,
  extracted member path, source fingerprint inventory, or member/result hash.
- The private confirmation token binds exact supplied member hashes and fully
  validated result hashes to the manifest/baseline, loaded source, private
  session nonce, and current project-audio revision. Apply reopens the named
  folder/ZIP, revalidates it under the existing session lock, compares the
  token, and commits only an identical reviewed outcome.
- Cancel, validation cancellation, and unchanged-only review add no project
  edit and no Undo action. Preview-only unreferenced packet cache is discarded.
  A successful nonempty Apply still commits one atomic Undo snapshot and only
  then invalidates the prior build receipt.
- GUI confirmation is queued after the completed preview worker so its finish
  and audio-import lifecycle signals drain before a dialog or second worker.
  The focused four-suite Audio result is 98/98, the complete APF result is
  496/496, and the combined cross-title result is 1105/1105.
- The exact stage contains 104 files, 15 directories, 0 symlinks, and 3,440,321
  file bytes. Stage and clean extraction each pass the retail-free release gate,
  66-module runtime gate, desktop validation, shell syntax, and post-runtime
  release recheck. Its 119-member deterministic rebuild is byte-identical.
  Independent review is GO with no P0/P1 finding. Temporary verification output
  was moved recoverably to Trash.

## 0.1.0-alpha.31 packaged boundary

- Alpha.31 is the current packaged retail-free source/UI identity. Alpha.30's
  release tree, archive, and authoritative sidecar were not modified.
- **Add all matching (N)** reads only the exact applied query/model token or
  Soundtrack album rows, excludes already selected IDs, preserves stable
  catalog order, and either adds the complete set or adds nothing at the
  256-sound ceiling. It starts no worker, writes no edit, and stores no audio.
- One applied-query/album cache prevents selection-only button refreshes from
  rescanning all 47,814 decoded rows. Every model/game transition clears it.
- Close and source switching cancel the exact Audio preview/waveform token,
  leave its worker registered until it drains, then close or replace the loaded
  private session. Multiple queued sources collapse to the latest. A protected
  build/export still uses the established wait-before-close dialog.
- Source tests pass 32/32 focused Audio GUI and 487/487 complete APF.
  Independent review is GO with no P0/P1 blocker. The 104-file stage contains
  15 directories, 3,403,930 file bytes, 22 executables, and 71 Python files.
- Stage and clean extraction pass the retail-free release gate with
  `private=false`, `retail=false`, `symlinks=false`, and `undeclared=false`,
  plus the 66-module runtime gate. The 119-member archive rebuild is
  byte-identical. Its size is 795,740 bytes and its authoritative SHA-256 is
  `d0e5bd23a56881574a56760709ca87dd76e47bdbe5a431b1f67be57e56c19e5a`.
  The archive and adjacent sidecar are mode `0444`; Alpha.30 re-verifies
  unchanged.
- Packaging and QA used no active desktop, pointer, emulator, private game
  source, retail audio, or encoder. Temporary clean-extraction/rebuild outputs
  were moved recoverably to Trash after verification.

## 0.1.0-alpha.30 packaged boundary

- Alpha.30 is the current packaged retail-free source/UI identity. The visible
  desktop version is derived from `mod_editor.apf_studio.__version__`.
  Alpha.29's release tree, archive, and authoritative sidecar were not modified.
- The preview and waveform controls own one exact `(model epoch, row ID,
  generation)` request plus a thread-safe cancellation event. While work is
  active the same control becomes **Cancel preview** or **Cancel waveform**;
  after cancellation it reports **Cancelling…** until the worker exits. No
  second preview can enter that lane, and rejected admission restores **Play**.
- The optional callback crosses facade, session, private asset I/O, AUDO/AUSB
  export, and both exact-slot decoders. Cancellable FFmpeg/ffprobe processes
  are new session leaders; TERM, bounded drain, KILL escalation, and process-
  group existence checks cover Cancel, timeout, and callback failure. The old
  no-callback command-line route remains unchanged.
- Source previews stage privately before publication. Modified previews use a
  hidden same-directory WAV and no-replace link. Cancellation before receipt
  publication removes that request's output and receipt, while an already
  validated cache entry remains receipted and intact.
- Source tests pass 29/29 Audio GUI, 9/9 waveform, 7/7 decoder-cancellation,
  and 480/480 complete APF. The packaged runtime gate emits explicit preview
  and waveform process-cancellation receipts in addition to the Alpha.29
  query, shortlist, and preview-ownership receipts.
- Packaging and QA used no active desktop, pointer, emulator, private game
  source, retail audio, or encoder. The release contains only exact allowlisted
  program/docs assets and the existing separately licensed XISO extractor.

## 0.1.0-alpha.29 packaged boundary

- Alpha.29 is the current packaged retail-free source/UI identity. The visible
  desktop version is derived from `mod_editor.apf_studio.__version__`.
  Alpha.28's release tree, archive, and authoritative sidecar were not modified.
- The Audio browser applies a token over model epoch, search, kind, role,
  source/bank, and page offset only after publishing the matching table.
  Add-this-page, pagination, matching/template export, and filtered decoded-row
  export are both visibly disabled and guarded while a new query is pending.
  Fast type/erase restores the exact already-published page without a query.
- Shortlist Clear stores only the ordered decoded row metadata already held by
  the session; it never stores audio bytes, enters a project, emits an edit, or
  starts a worker. Undo restores once and does not reopen Review. Any real
  shortlist mutation or decoded-model change destroys the snapshot.
- Preview preparation catches its own decoder result and delivers an owned
  success/error tuple. Only the matching `(model epoch, row ID, generation)`
  may start a player or show an error. Current failure resets Play; selection
  or model change invalidates the request and makes late completion silent.
- The declared closure contains exactly 104 regular files, 15 directories
  including the root, 22 executables, 71 Python files, and 119 sorted safe tar
  members. The allowlisted release gate reports `private=false`, `retail=false`,
  `symlinks=false`, and `undeclared=false`; the isolated runtime gate emits all
  three Alpha.29 Audio lifecycle receipts.
- Source tests pass 26/26 focused and 466/466 complete. Independent review is
  GO with no P0/P1/P2 issue in the changed lifecycle. Packaging used no active
  desktop, pointer, emulator, private game source, or retail audio.

## 0.1.0-alpha.28 packaged boundary

- Alpha.28 is the current packaged retail-free source/UI identity. The visible
  desktop version is derived from `mod_editor.apf_studio.__version__`; no second
  GUI version string needs manual synchronization. Alpha.27's archive and
  checksum sidecar were not modified.
- Audio batch template export now offers unchanged v1 **Pre-encoded XMA1** or
  v2 **Exact PCM16 WAV** for folders and ZIPs. V2 manifests use schema
  `apf2k8_mod_studio_audio_replacement_pack/v2`, list generated `pcm16/*.wav`
  paths and exact target shapes, and contain no original audio, source-owned
  names, encoder binary, preimages, rollback bytes, or replacement payloads.
- A v2 template may list all 47,775 editable sounds; import accepts at most 256
  supplied WAVs. Each must be exact signed little-endian PCM16 with the listed
  channels, sample rate, and frame count. Import auto-detects v1/v2. V1 output
  keeps its Alpha.26/27 schema, README, default selection, and deterministic
  bytes, and a v1 import never requires an encoder. Folder v2 import refuses
  entry 257 before opening or hashing any WAV byte; ZIP v2 applies the ceiling
  before extracting payload members.
- V2 inputs are identity-pinned, privately copied, encoded individually, and
  passed through the existing exact-slot validators. The active edit map swaps
  only after the full supplied set, optimistic target baseline, and AUSB alias
  groups pass; success is one Undo action. Failure/cancel removes only new
  unreferenced work and changes no edit, Undo state, or last valid build.
- The shared shell owns one window-wide **Ctrl+F** shortcut and targets only an
  enabled search field visible in the active workspace. Headless Qt coverage
  checks dispatch and the no-search status message; this is not visual or
  screen-reader certification.
- The focused product gate passes 115/115 and the complete APF suite passes
  457/457. The exact allowlisted stage and independent clean extraction pass
  the retail-free release and source-free runtime gates. Deterministic archive
  reproduction is byte-identical. No GUI, active desktop, emulator, real XMA1
  encoder, or private game source was used while sealing this package.

## 0.1.0-alpha.27 packaged boundary

- Alpha.27 is the previous packaged retail-free source/UI identity. The visible
  desktop version is derived from `mod_editor.apf_studio.__version__`; no second
  GUI version string needs manual synchronization.
- Every individually editable Audio row keeps **Replace with XMA1…** and adds an
  exact PCM16 silence template plus selected-WAV authoring through a trusted,
  separately installed external encoder. Native and Wine modes use a bounded
  literal argv without a shell. Encoder paths, Wine path, argv, and timeout are
  local settings and never enter `.apf2k8mod`.
- The final encoded result receives no trust. Existing AUDO/AUSB exact-slot,
  complete-decode, alias, source/target, and cross-family exact-source-packet
  gates run before one ordinary Undo-able edit is staged. Cancellation before
  validation or commit changes no edit/Undo/build state; newly created,
  unreferenced cache data is removed. Owned process groups are terminated and
  drained on success, nonzero exit, timeout, cancel, and exceptions.
- The declared closure contains exactly `104` regular files, `15` directories
  including the root, `3,297,442` total file bytes, `22` executables, `71`
  Python files, and `119` sorted safe tar members. The exact stage
  and independent clean extraction pass the retail-free release gate and the
  `66`-module / `31`-capability source-free runtime gate; deterministic
  re-archive comparison is byte-identical. The authoritative archive identity
  is only in the adjacent `.sha256` sidecar.
- Final root runs pass 442/442 complete APF tests, 65/65 focused release/GUI
  tests, and 44/44 slot-43/census tests. Independent adversarial review is GO.
  Synthetic encoders prove only process/validator plumbing: no real XMA1 tool,
  interactive desktop, or emulator was launched for this package.

## 0.1.0-alpha.26 packaged boundary

- Alpha.26 is the previous sealed retail-free source/UI identity. The visible desktop
  version is derived from `mod_editor.apf_studio.__version__`; no second GUI
  version string needs manual synchronization.
- Audio batch authoring now exposes **Editable folder** and **ZIP hand-off**.
  Both select the same filters/album/review set and feed the same exact-slot
  AUDO/AUSB writers, optimistic baselines, cancellation, and one-action Undo.
- ZIP templates are metadata-only and deterministic. Edited ZIPs must keep
  `replacement-pack.json`, `README.md`, and `xma1/` at the archive root. Import
  accepts normal stored/deflated, unencrypted ZIPs and privately cleans its
  bounded extraction after success or failure.
- Alpha.25 template folders remain accepted, including their original generated
  README. Alpha.25 remains the prior sealed retail-free package; the Alpha.26
  promotion did not alter, rebuild, or supersede its authenticated archive.
- The shared shell adds window-wide **Ctrl+1** sidebar focus, strong keyboard
  focus outlines on category and asset lists, flexible header/footer heights
  for larger system fonts, and descriptive accessibility text for navigation,
  operation status/progress, Build, and Launch. Headless Qt coverage checks
  these contracts without claiming completed visual or screen-reader QA.
- The workflow still accepts only target-exact, pre-encoded one-stream RIFF
  XMA1. It adds no WAV/FLAC encoder and makes no new in-game consumption claim.
  No interactive desktop or emulator was launched while assembling or checking
  the Alpha.26 package.

## 0.1.0-alpha.25 packaged boundary

- Alpha.25 is the previous sealed retail-free Linux checkpoint. Its adjacent checksum
  sidecar is authoritative; packaged documentation deliberately contains no
  circular self-hash or local-machine path.
- The declared public closure contains exactly `101` regular files and no
  source game, retail payload, private replacement/template, Xenia binary,
  symlink, hardlink, special file, or undeclared path.
- The stage and independent clean extraction pass the retail-free release gate
  and the `65`-module / `31`-capability source-free runtime gate. Their file
  bytes and normalized modes match; a deterministic re-archive is byte-identical.
- The pack-specific suite passes **32/32** and the final root-selected audio,
  build, and project closure passes **128/128**. Independent adversarial review
  is GO after two reproduced blockers were fixed before sealing.
- Alpha.25 remains an exact-slot, pre-encoded one-stream RIFF XMA1 workflow.
  It has no distributable WAV/FLAC/MP3-to-XMA1 encoder and makes no new runtime-
  consumption claim. No package step launched a GUI or emulator.

## 0.1.0-alpha.24 packaged boundary

- Alpha.24 is an older sealed retail-free Linux checkpoint. Its adjacent checksum
  sidecar is authoritative; packaged documentation deliberately contains no
  circular self-hash or local-machine path.
- The declared public closure contains exactly `100` regular files, including
  the self-contained true-53 consumer inventory. It contains no source-game
  file, retail payload, private experiment output, Xenia binary, symlink,
  hardlink, special file, or undeclared path.
- The stage and an independent clean extraction pass the retail-free release
  gate and the `64`-module / `31`-capability source-free runtime gate. Their
  file hashes and normalized modes match, and the deterministic extraction
  re-archive is byte-identical.
- The focused source gate passes **163/163** tests, including Position (17),
  composite ROST editing, project/recovery paths, capability/action parity,
  installer/runtime closure, and APF/2K5 build-space refusal.
- Position (17) is offline-writer-proved and packaged, but its first changed-
  position Xenia consumption check and isolated visual QA remain pending. No
  Alpha.24 package step launched a GUI or emulator or addressed the user's
  active desktop or pointer.

## Post-Alpha.24 membership-census checkpoint

- The observation-only hook and its direct Linux hostile-thunk sentinel are
  committed at `d09cae8d8374324048ef603d48a9c1696b39d552`.
- The exact reviewed `xenia_canary` SHA-256 is
  `712df8acf4886bbc917713a7b5e120140d57b3a59a0c98e4f5ff6b5f8a47187d`.
  The runner now rejects every other live binary/commit pair.
- The stable retail-free local checkpoint is
  `artifacts/apf_membership_census_xenia_d09cae8d/`; its exact binary, source
  patches, license, and checksum manifest verify cleanly.
- Sentinel 1/1 (22 assertions), backend 18/18 (88 assertions), full CPU
  247/247 (845 assertions), and runner/safety 43/43 all pass.
- This unlocks the controlled boot experiment only. No Xenia/game process was
  launched, the static-ledger pin remains locked, and no claim about true
  53-active rosters has changed.

## 0.1.0-alpha.23 sealed release receipt

- Package status: historical sealed retail-free Linux checkpoint; Alpha.26 is
  the current packaged checkpoint, Alpha.25 is the
  previous sealed package, and Alpha.24/Alpha.22 are older. Alpha.23 release tree:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.23-linux-x86_64/`.
  The adjacent archive is `682,202` bytes with SHA-256
  `ca1f5ed0f3dab91f373a520e664cbdb59d1f30afc2844e83c3ed76204a039c67`;
  its `119`-byte mode-`0444` sidecar verifies.
- Seal inventory: the stage and independent clean extraction each contain
  exactly `96` allowlisted regular files, `15` directories including the root,
  `2,920,207` file bytes, `22` executables, and `67` Python files. The tar has
  `111` sorted safe members. There are no symlinks, hardlinks, special files,
  undeclared files, private runtime artifacts, source-game files, or retail
  payloads. Two direct archives and one re-archive of the clean extraction are
  byte-identical.
- Independent gates: stage and extraction each passed the retail-free release
  gate before and after runtime, the `62`-module / `31`-capability source-free
  runtime gate, the private-source gate at `10,464` universal rows / `96`
  editable uniforms / `408` complete equipment rows, desktop validation, all
  four Bash syntax checks, the exact Alpha.23 version check, and AST parsing of
  all `67` packaged Python files.
- Product checks: the full product suite passes **722/722 in 93.739s**. The
  dedicated cross-domain audio-safety suite passes `4/4`, the focused combined
  audio/build suite passes `25/25`, and the complete headless APF source suite
  passes `348/348`.
- Visual closure: isolated-display review previously approved the fresh Alpha.23 Audio/Soundtrack
  screen on isolated `DISPLAY=:99` with no clipping, overlap, or spacing defect.
  The sealed `gui.py` and launch wrapper are byte-identical to that approved
  source at SHA-256 `0ccc9c88a7cec85292456ff8cac0572a65b3e9858dcaea370dc87dc2af3c3f34`
  and `e924207810c3ec3cf670ac475cd0c3f478e86698f49d2111e673f44ac40766a0`.
  No second GUI launch was needed, and the user's live display and pointer were
  never addressed.
- Audio safety: session admission, project load, modified preview, and Build
  inventory every whole payload and complete `0x800`-byte packet across the
  2,261 AUDO slots and 45,513 canonical AUSB ranges. An exact source payload or
  any source packet is rejected across either family; no source fingerprints,
  packets, preimages, or private paths enter a project/public receipt.
- Runtime boundary: the private Track 12 candidate proved boot, selection, and
  stability. Its final sustained capture matched neither mutated candidate nor
  decoded stock Track 12, so authored-audio consumption and stock fallback both
  remain unproved.
- Roster boundary: the 32×53 surface is a planner. Stock APF consumes 42
  memberships per populated team; rows 43-53 are project-only reserves and
  Build does not apply them. True 53-player runtime teams require a version-
  pinned emulator-target XEX accessor/consumer patch plus owned side-table
  storage, and offline selector ownership for teams 25-32 remains unproved.

## 0.1.0-alpha.22 release receipt

- Package status: previous sealed retail-free Linux checkpoint. Release tree:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.22-linux-x86_64/`.
  The adjacent archive is `633,190` bytes with SHA-256
  `f2adf77b9abdeddd1b2c2bf93fd2523a93eb721a192543c7660ba3e49b4578fb`;
  its `119`-byte mode-`0444` sidecar verifies.
- Seal inventory: the stage and independent clean extraction match exactly at
  `92` allowlisted regular files, `15` directories including the root,
  `2,706,017` file bytes, and `22` executables. Their canonical
  path/type/mode/size/content inventory SHA-256 is
  `75e647061b379f1970448d85847ed12b8bbbdeb2064b8ff04112dc60036f1629`.
  The tar contains `107` safe members. There are no links, special files,
  undeclared files, private runtime artifacts, source-game files, or retail
  payloads.
- Independent gates: two deterministic archives were byte-identical. Stage and
  extraction each passed the retail-free gate before and after runtime, the
  `59`-module / `31`-capability source-free runtime gate, the private-source
  gate at `10,464` universal rows / `96` editable uniforms / `408` complete
  uniform-equipment rows, desktop validation, all four Bash syntax checks, and
  the exact `0.1.0-alpha.22` headless version check. All `64` packaged Python
  files parse.
- Product checks: the Alpha.22 APF-focused suite passed `300/300`; the strict
  exact-slot validator passes `23/23`; focused Audio GUI coverage passes
  `20/20`. The sealed and source GUI are byte-identical at SHA-256
  `e12724fb3bf8e27540b8320dffa89f2ba4094761e2ee5707a9899c874bf23973`.
  Isolated-display visual QA inspected the recognized-source Audio window on
  `DISPLAY=:99`: **Alpha 22 • retail-free**, all `47,814` rows, enabled
  **Replace with XMA1…**, correctly disabled Revert for an original sound, and
  the advanced WAV/FLAC warning were visible without clipping.
- Runtime scope: the one-span candidate and byte-identical stock control both
  booted and completed five intended Schedule-enter cycles. No XMA fault or
  stability failure occurred. Waveform and 160-set spectral controls remained
  non-significant, so audible consumption is explicitly inconclusive and the
  capability remains offline-writer-proved/runtime-partial.
- Prior checkpoints were rehashed after sealing and remain unchanged: Alpha.17
  `21ecdd192b474c10d130280ae32793fe1633440a79f6a634316cf05417887a32`,
  Alpha.18 `34cf9e157ebc07bde1b003db8505925cdd647939c220360fa779a8f1f3373dfc`,
  Alpha.19 `58502c450033b28190c0f3eaff8f0b6705a9a2d17165a2809031145415442aa1`,
  Alpha.20 `f3f02cbefbbcd5f0890efb889948e2a34487a9f07f0a2900744d44b19da56ef8`,
  and Alpha.21
  `35b7d23298ce69639ad7e2a09b24be4838de6066d22963abaf0f387dd3d4e232`.

## 0.1.0-alpha.21 release receipt

- Package status: historical sealed retail-free Linux checkpoint. The release tree
  is `build/releases/apf2k8-mod-studio-0.1.0-alpha.21-linux-x86_64/`; its
  adjacent archive SHA-256 is
  `35b7d23298ce69639ad7e2a09b24be4838de6066d22963abaf0f387dd3d4e232`.
  The archive is `607,218` bytes; its authoritative `119`-byte mode-`0444`
  `.sha256` sidecar verifies it; and the tar contains `105` safe members.
- Seal inventory: the stage and independent clean extraction each contain
  exactly `90` allowlisted regular files, `15` directories including the root,
  `2,594,779` file bytes, and `22` executables. Both contain zero symlinks,
  hardlinks, special files, undeclared files, private-source material, or retail
  game data. Their canonical JSON path/type/mode/size/content inventory SHA-256
  is `96f74cb24a044368a244e04b843f0bc6c6bb686ef2f8b5c1c0523a0670db7da5`.
- Independent gates: a second deterministic tar was byte-identical. Both stage
  and extraction passed the retail-free release gate before and after runtime,
  the source-free runtime gate at `58` modules / `31` capabilities, the private
  source gate at `10,464` universal rows / `96` specialist uniforms / `408`
  complete uniform-equipment rows, desktop validation, and all four Bash
  syntax checks. All `63` packaged Python files parse. Source, stage, and
  extraction GUI SHA-256 are identically
  `5b7d8a42abbbd1dc6ecec0bf0838221be4b6867cf55dda906109149ec12ab093`.
- Audit history: an independent audit rejected and deleted the first
  regenerable Alpha.21 candidate because its bundled docs still described
  Alpha.20 as current and Alpha.21 as pre-seal. Only the corrected rebuild with
  current-Alpha.21 package wording was sealed. Package docs are intentionally
  frozen and self-hash-free; the adjacent sidecar and this post-seal source
  receipt are the authority for exact archive/tree facts.
- Prior checkpoints rehashed unchanged: Alpha.17
  `21ecdd192b474c10d130280ae32793fe1633440a79f6a634316cf05417887a32`,
  Alpha.18 `34cf9e157ebc07bde1b003db8505925cdd647939c220360fa779a8f1f3373dfc`,
  Alpha.19 `58502c450033b28190c0f3eaff8f0b6705a9a2d17165a2809031145415442aa1`,
  and Alpha.20
  `f3f02cbefbbcd5f0890efb889948e2a34487a9f07f0a2900744d44b19da56ef8`.
- Product scope: 3,191 nonempty pure player-name allocations serving 4,482
  writable first/last references plus 40 team display-name allocations, for
  3,231 product-editable name allocations total. The zero-capacity allocation,
  abbreviations, mixed team/player ownership, unknown ownership, and future
  unclassified fields fail closed.
- Alias contract: 429 editable player-name allocations are shared, the largest
  has 23 owners, and 61 include both first- and last-name owners. The local
  inspector supplies each owner's entity kind, index, field, and readable label;
  Replace/Revert warns that every disclosed owner changes together.
- Project/build contract: player and team names retain one replacement-only JSON
  payload and the existing offset-free allocation metadata. Save/load, Undo,
  individual/project-wide Revert, standalone name Build, and the disjoint
  name-plus-rating composite route are admitted by the same centralized scope.
  Projects do not persist original names, alias-owner lists, source records,
  preimages, physical offsets, or retail game bytes.
- Runtime basis: player 788's exact `apf:roster-name:1977` allocation changed
  `Marino` → `CODEX`; Xenia rendered **Dan CODEX #13 QB** and **QB #13 DAN
  CODEX - GOLD STAR** without the old `0x84AB1D40` crash. This result does not
  extend to either abbreviation family or any roster-capacity field.
- Regression evidence: the complete product suite passes `648/648`
  in `90.763s`.
- Public product smoke: loaded the recognized source; replaced Dan's last name
  with `CODEX`; ran Undo; replaced again; ran individual Revert; replaced again;
  saved a project; reopened that project into a fresh session; built a separate
  3.7 GB game directory; and reparsed the output successfully. The project is
  989 bytes, contains replacement JSON only, and has SHA-256
  `45902ead474bfd868c88469220076e3cd23a47e7a58c3fa568129e1bb743694e`.
  The private `product-smoke.receipt.json` has SHA-256
  `6e0c84222ba28ce89f96f79e6cccb482ef1d9aa771d7e59a06ad3fe865d88f70`
  and records runtime equivalence to the prior candidate and video hashes.
- Output proof: built `0A` SHA-256 is
  `0212b638c1cdfa348110e57dbef4af5e0048101ff340202f52fec2021cd54044`,
  exactly matching the runtime-proved candidate. Only outer 1126 changed, the
  edited ROST reparsed, and the recognized source identity/hash remained
  unchanged throughout.
- Visual proof: a fresh isolated-display window was inspected after the UX
  fix. **Identity & Names** was visible by default beside **Base Ratings (28)**;
  **Replace Player Name**, **Revert Player Name**, and **View 23 affected fields…**
  were simultaneously visible with the exact `4/4` limit and no clipping or
  scroll trap. A separate retail-free product-code dialog check showed high
  contrast and all 23 owner rows at once. The user's live desktop and pointer
  were untouched.
- Distribution boundary: the public package and shareable project contain no
  retail game bytes. Built game directories and private source-derived exports
  still contain the user's data and must not be redistributed.

## 0.1.0-alpha.20 release receipt

- Source version: `0.1.0-alpha.20`.
- Product delta: complete and selected Audio batch archives now use manifest
  schema `apf2k8_mod_studio_audio_batch_export/v2`. Deterministic UTF-8
  `catalog.csv` accounts for every requested row; `playlist.m3u8` lists only
  successful playable exports and is omitted when none succeed. Sanitized
  metadata covers role/source/bank identity, format/rate/channels/duration,
  logical-track and paired-soundtrack identity, and packet sizes. Each success
  records exact payload `file_size` and `file_sha256`; root metadata records
  `payload_bytes`, companion hashes, catalog/playlist identities, and their
  record counts. Atomic no-overwrite publication, cancellation accounting,
  source fencing, and project isolation remain unchanged.
- Real untouched-source cancellation smoke: requested `47,814`, succeeded `1`,
  failed `0`, unsupported `0`, cancelled `47,813`; `catalog.csv` contains
  `47,814` records, `playlist.m3u8` contains `1` entry, and successful payload
  totals `55,356` bytes. The ZIP has `4` members and is `78,490,844` bytes.
  Archive SHA-256 is
  `a85425e6a39cd1b603bf7496aa3dab011194eceac83bc8146c70b29629ed5c90`;
  manifest SHA-256 is
  `e32681e4819b29976f3cbe09b5db3762c54d95eb7cb6d4e834ecdf19070e7d05`;
  the one exported payload SHA-256 is
  `67fc872990065b1c2e8d4c6c8ff12dfa8dbc36fc0d4ea501e955f7d064ff0622`.
  Project modification count stayed `0` before and after, all six source
  identity/hash observations remained unchanged, and the private 78 MB QA ZIP
  was deleted with its temporary directory.
- Regression evidence: the focused Audio suite passes `53/53`; the complete
  Mod Studio product suite passes `641/641`.
- Isolated-display visual QA inspected a fresh Alpha.20 Audio window on
  `DISPLAY=:99`. It visibly loaded all `47,814` rows (`2,261` standalone
  sounds, `20` AUSB indexes, `45,514` substreams, and `19` physical banks),
  showed the complete-catalog, all-original-banks, and cancellation controls,
  and kept the `catalog.csv`, `playlist.m3u8`, checksum, private-export, and
  non-cue explanation readable with no clipping, overlap, or spacing defect.
  The user's live desktop and pointer were untouched.
- Release tree:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.20-linux-x86_64/`.
  Archive and authoritative adjacent sidecar:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.20-linux-x86_64.tar.gz`
  and `.tar.gz.sha256`.
- Seal receipt: archive size `596,710` bytes; deterministic SHA-256
  `f3f02cbefbbcd5f0890efb889948e2a34487a9f07f0a2900744d44b19da56ef8`;
  `105` safe tar members. The staged tree and independent clean extraction
  each contain `90` exact allowlisted regular files, `15` directories
  including the root, `2,557,988` file bytes, `22` executables, and no
  symlinks, hardlinks, special files, undeclared files, private source paths,
  or retail payloads. Their canonical path/type/mode/size/content inventory
  SHA-256 is
  `8add9197f0199ae11f4d6015a061c10602b8706bc0e2295cf8f9e5727a1fa2d0`.
  A second deterministic archive was byte-identical.
- Both the stage and independent extraction passed the retail-free release
  gate, 58-module/31-capability source-free runtime gate, private-source gate
  at `10,464` universal rows, `96` specialist uniform rows, and `408` complete
  uniform/equipment rows, desktop validation, and all four launcher/install
  Bash syntax checks. The visually inspected source GUI and sealed GUI are
  byte-identical at SHA-256
  `bb3f8f47ab005cba20d0df98722fb01697c5b0b9d90105927568c6d8b30934d4`.
  Alpha.17, Alpha.18, and Alpha.19 remained unchanged at
  `21ecdd192b474c10d130280ae32793fe1633440a79f6a634316cf05417887a32`,
  `34cf9e157ebc07bde1b003db8505925cdd647939c220360fa779a8f1f3373dfc`,
  and `58502c450033b28190c0f3eaff8f0b6705a9a2d17165a2809031145415442aa1`.
  This exact source-document receipt was filled only after the release tree,
  archive, and sidecar were sealed; those package artifacts were not rewritten.
- Player-name runtime proof: player `788`, last-name allocation
  `apf:roster-name:1977`, sole owner `player788:last_name`, changed `Marino` to
  `CODEX` within its six-character limit. Exactly six decoded bytes changed
  inside the 14-byte allocation; 284,010/284,015 H7A tokens were preserved and
  five repaired. All 40 team names, all 120 team identity fields, all 63,112
  base ratings, and Dan Marino Speed `40` were unchanged. Candidate `0A`
  SHA-256 is
  `0212b638c1cdfa348110e57dbef4af5e0048101ff340202f52fec2021cd54044`;
  the candidate receipt SHA-256 is
  `b7c23be3bfe2ab6aad590f28b18c49c7b64940b35d09424c3fdfc1419da79919`.
  Both candidate hashes remained unchanged after the run.
- Xenia visibly rendered **Dan CODEX #13 QB** in Gold-player selection and
  **QB #13 DAN CODEX - GOLD STAR** on the Star Card, with stable player model,
  portrait, biography, and abilities. The emulator exited normally; its log
  contains neither `0x84AB1D40` nor an access violation. Private video evidence:
  `apf-player-name-dan-codex-token-preserving-runtime-20260719.mp4`, SHA-256
  `89f406ce59f6b1f2f5b83d2a3cfa3ea24d9b4e8c5d3db9a13ccab6f6f198acdd`;
  `apf-player-name-dan-codex-star-card-runtime-20260719.mp4`, SHA-256
  `ef3ad1d5f7ee53016128be9a6275098eaa6afe32cde3dab6436f5d605cfe6a11`.
- Product boundary: the experiment promotes bounded player first/last names to
  runtime-proved, not yet Editable. A release handler still must enforce each
  exact allocation limit, surface aliases, preserve automatic originals, and
  support per-field/project-wide Revert. It does not promote team abbreviations,
  jersey numbers, roster membership, depth charts, active-roster capacity, or
  shareable inclusion of any retail source bytes.

## 0.1.0-alpha.19 release receipt

- Product action: **Export all original banks (19)…** writes the complete
  physical-bank set plus `manifest.json` into one private deterministic
  `ZIP_STORED` archive. Stable paths use
  `banks/oNNNNN-<safe-source-name>.bin`; the manifest schema is
  `apf2k8_mod_studio_external_audio_bank_bundle/v1`.
- Safety: source SHA-256, per-file SHA-256/size/name identity, all descriptor
  owners, derived roles, and `replacement=false` are recorded. Publication is
  atomic hard-link no-overwrite. Duplicate identities and bad source hashes
  fail before export; fatal integrity and progress-callback failures remove
  staging and publish nothing. Ordinary per-bank failures are recorded and do
  not prevent later banks from being attempted. Cancellation is honored only
  between complete bank copies and is accounted for in the manifest.
- Full untouched-source smoke: requested `19`, succeeded `19`, failed `0`,
  cancelled `0`; payload `1,144,270,848` bytes; final archive
  `1,144,299,829` bytes; `20` ZIP members; `20` descriptor owners; both
  soundtrack banks present. Archive SHA-256 is
  `ddc57c7762afb14b5df9ceb9bf68ebaae780b3dea73ee088c931dcf38994d103`;
  manifest SHA-256 is
  `f582212a8638d5f0157de7d9cfb736bd55645aec743d0954f6091ad71ba49e11`.
- Independent verification reread every archived member and matched its
  manifest size and SHA-256. Project modification count remained `0` before
  and after; the recognized `0A` SHA-256 remained
  `dad8bb0d95778b52d8245078eb2d1dddb50166b3a52dcaac8cb0de3d38857b7e`;
  source stat identity was unchanged. The private QA archive was deleted.
- Cancellation evidence is deliberately split: a synthetic backend run
  completed one bank and marked three banks cancelled, while the GUI control
  test proves running/disabled/cancel/recovery state. A real visual cancel was
  not captured because the operating-system cache let the 1.1 GB export finish
  before the isolated desktop operator could press Cancel.
- Isolated-display visual QA inspected fresh Alpha.19 Audio windows on
  `DISPLAY=:99`. The page showed 2,261 standalone cues, 20 AUSB descriptors,
  45,514 substreams, 19 physical banks, all 47,814 rows, and the separate
  complete-catalog, all-original-banks, and Cancel controls without clipping
  or overlap. A real 19/19 completion dialog initially exposed washed-out text;
  the global `QMessageBox` styling was corrected and a fresh rerun showed the
  exact 19/19, 0 failure, 0 cancelled, 1.1 GB receipt in white-on-dark text
  with an orange, legible OK button. The user's live desktop and pointer were
  untouched.
- Boundary: these `.bin` members are raw multi-cue retail banks. They remain
  ineligible for direct Play, waveform, shortlist, or Replace, and neither the
  archive nor its manifest may enter a shareable mod project. The feature does
  not supply an XMA1 encoder or claim commentary/music replacement.
- Product regression: the complete Mod Studio suite passes `639/639`; the
  focused Audio suite passes `51/51`. The release tree and an independent
  extraction each pass the retail-free release gate, the 58-module/31-
  capability source-free runtime gate, desktop/Bash checks, and the untouched-
  private-source gate at 10,464 universal rows, 96 specialist uniform rows,
  and 408 complete uniform/equipment rows.
- Release tree:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.19-linux-x86_64/`.
  Archive and authoritative adjacent sidecar:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.19-linux-x86_64.tar.gz`
  and `.tar.gz.sha256`.
- Archive size: `589,210` bytes; deterministic SHA-256:
  `58502c450033b28190c0f3eaff8f0b6705a9a2d17165a2809031145415442aa1`;
  `105` tar members. Both trees contain `90` allowlisted files, `15`
  directories including the root, `2,532,861` file bytes, `22` executables,
  and no symlinks or special files. The byte/path/mode inventory SHA-256 is
  `855c814cb1a5ea730a50708d6f2b567c1549d3029e59d40225ea3cbcb256463c`.
  A second deterministic archive was byte-identical. Alpha.17 and Alpha.18
  reverified unchanged at `21ecdd192b474c10d130280ae32793fe1633440a79f6a634316cf05417887a32`
  and `34cf9e157ebc07bde1b003db8505925cdd647939c220360fa779a8f1f3373dfc`.
- The visually inspected source GUI and sealed GUI are byte-identical at
  SHA-256 `9e00d4fca0aa19eac62705ff254417989e54d5098bd7de1374eea39714274413`.

## 0.1.0-alpha.18 release receipt

- Source version: `0.1.0-alpha.18`.
- Product delta: private source-bound v2 ratings CSV import/export, immutable
  preview receipts, hard source-conflict fencing, confirmable project conflicts,
  atomic batch Apply, and one-step Undo/no-op behavior.
- Real-source smoke: 2,254 players, 28 attributes, 63,112 cells, observed 0..99,
  Dan Marino Speed `40` → `99`, confirmed active-edit conflict, Undo, no CSV or
  source values in the shareable project, and unchanged source SHA-256
  `dad8bb0d95778b52d8245078eb2d1dddb50166b3a52dcaac8cb0de3d38857b7e`.
- Product regression: `628/628` Mod Studio tests pass; the focused installer,
  capability-parity, ratings-import, and roster-GUI group passes `38/38`.
  A repository-wide legacy research check separately found six pre-existing
  evidence-pin drifts in the old SCNE/uniform-format receipt tests; those files
  are outside this 90-file release closure and were deliberately not rewritten.
- Retail-free release gate: `90` exact allowlisted regular files,
  `2,490,269` file bytes, `15` directories, `22` executables, no symlinks,
  no undeclared paths, and no private or retail payload. Source-free runtime
  passes with `58` modules and `31` capabilities. Private-source runtime passes
  at `10,464` universal rows, `96` specialist uniform rows, and `408` uniform
  inventory rows while preserving the exact source SHA-256 above.
- Isolated-display visual QA checked the final ratings-import modal on
  `DISPLAY=:99`: New replacements `1`, Reverts `0`, Already matches `63,111`,
  Source conflicts `0`, Project conflicts `0`, Errors `0`. Labels, warning,
  one-Undo note, Cancel, and Apply are high-contrast with no clipping or
  overlap. The source and sealed GUI module are byte-identical at SHA-256
  `e7f10a11dcb6567e2d92256cd9323d428d27a0ede3700c07db2aa8d30b0c072b`;
  the user's live desktop and pointer were untouched.
- Release tree:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.18-linux-x86_64/`.
  Archive and authoritative adjacent sidecar:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.18-linux-x86_64.tar.gz`
  and `.tar.gz.sha256`.
- Archive size: `580,877` bytes; deterministic SHA-256:
  `34cf9e157ebc07bde1b003db8505925cdd647939c220360fa779a8f1f3373dfc`;
  `105` tar members. Independent extraction passed the release/runtime gates
  and byte/mode/size comparison. Normalized path/type/mode/size inventory
  SHA-256: `3e851f71725aae62aa2c4dcfae1a10bd86752c8fd71bf16409593b596cfced30`.
  Alpha 17's published `21ecdd…` archive also reverified unchanged.

## 0.1.0-alpha.17 release receipt

- Source version: `0.1.0-alpha.17`; product behavior is the 617/617-tested
  Alpha 16 ratings build with release-facing version/document consistency
  corrections only.
- The staged release contains `89` exact allowlisted files and passes the
  retail-free release gate, 57-module source-free runtime gate, untouched-
  private-source indexing gate, and 27/27 focused installer/ratings-GUI/
  capability-parity regression.
- Isolated-display visual QA verified the fresh `Alpha 17 • retail-free` window on
  isolated `DISPLAY=:99`: exact-value editor, Apply/Revert controls,
  Value/Byte/State table, spacing, and footer all render without clipping or
  overlap. The user's live desktop and pointer were untouched.
- Release tree:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.17-linux-x86_64/`
- Archive and checksum sidecar:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.17-linux-x86_64.tar.gz`
  and the adjacent `.sha256` file.
- Archive size: `567,440` bytes; SHA-256:
  `21ecdd192b474c10d130280ae32793fe1633440a79f6a634316cf05417887a32`.
- Release tree and independent extraction: `89` allowlisted files, `15`
  directories including the root, `2,431,729` file bytes, `22` executable
  files, and `104` tar members.
- The independent extraction is byte-, path-, mode-, and size-identical. A
  second deterministic archive is byte-identical. The normalized path/type/
  mode/size inventory SHA-256 is
  `c7e1e438a14410fdf00643aed6bb9da4cf3a177cae334e76ac730013585722e5`.

## 0.1.0-alpha.16 release receipt

- Source version: `0.1.0-alpha.16`.
- Release tree:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.16-linux-x86_64/`
- Archive:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.16-linux-x86_64.tar.gz`
- Checksum sidecar:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.16-linux-x86_64.tar.gz.sha256`
- Archive size: `566,696` bytes.
- SHA-256:
  `dd84f8e6f2366d85bb9e3c4ad34652635878eaa8a0ad80d01dbc0a3d74ed5bcd`.
- Full source regression: `617/617` tests passed.
- Release tree and independent extraction: `89` allowlisted files, `15`
  directories including the root, `2,428,480` file bytes, and `22` executable
  files. The tar contains `104` members.
- Runtime closure: `57` modules and `31` APF capabilities; the untouched
  private source produced `10,464` universal assets, `96` specialist uniform
  assets, and `408` complete uniform/equipment records.
- Retail-free release gate: three exact reviewed metadata files, eight install
  surface files, seven retail hashes fenced, reviewed extractor pinned, and no
  private/retail payloads, undeclared files, links, or special files.
- Independent extraction is byte-, path-, mode-, and size-identical. A second
  deterministic archive is byte-identical to the published archive. The
  normalized path/type/mode/size inventory SHA-256 is
  `3ef081a50324068c360e658927ea7c3855b3ebb942485cdd9acf043bb549cf46`.
- Visual QA ran only on isolated `DISPLAY=:99`. The fresh
  `Alpha 16 • retail-free` Rosters & Players window showed the exact-value
  spinbox, Apply/Revert controls above the Value/Byte/State table, readable
  spacing, and a fully visible footer with no clipping or overlap. The user's
  live desktop and pointer were untouched.

## 0.1.0-alpha.14 release receipt

- Source version: `0.1.0-alpha.14`.
- Release tree:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.14-linux-x86_64/`
- Archive:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.14-linux-x86_64.tar.gz`
- Checksum sidecar:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.14-linux-x86_64.tar.gz.sha256`
- Archive size: `541,112` bytes.
- SHA-256:
  `b38350de9dbc121c963861db44e2bac2d9caa8595cdd35e39766f2b205203279`.
- Full source regression: `588/588` tests passed.
- Release tree: `84` files, `15` directories including the root,
  `2,290,070` file bytes, and `22` executable files.
- Runtime closure: `55` modules and `31` APF capabilities; the untouched
  private source produced `10,464` universal assets, `96` specialist uniform
  assets, and `408` complete uniform/equipment records.
- Retail-free release gate: three exact reviewed metadata files, eight install
  surface files, seven retail hashes fenced, reviewed extractor pinned, and no
  private/retail payloads, undeclared files, symlinks, or special files.
- Independent extraction is path-, mode-, and size-identical to the sealed
  tree. The deterministic rebuild is byte-identical to the published archive;
  inventory SHA-256 is
  `10225801c90f369a8ebe56d60c6f05bd76f7091a45a8552b2b87474978276b8e`.
- Visual QA ran only on isolated `DISPLAY=:99`: the full **Roster + Base
  Ratings** workspace, 28/28 exact ratings, runtime-lock badges, independent
  table/detail scrolling, spacing, and control reachability passed without
  clipping or overlap. The user's live desktop was untouched.

## 0.1.0-alpha.13 release receipt

- Source version: `0.1.0-alpha.13`.
- Release tree:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.13-linux-x86_64/`
- Archive:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.13-linux-x86_64.tar.gz`
- Checksum sidecar:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.13-linux-x86_64.tar.gz.sha256`
- Size: `477,068` bytes
- SHA-256:
  `645c021d9d3d0570ed6a307c15a8a06387fb4be3cf20abaf23a70f3bc0b14e9f`
- Capability/action parity is implemented. Editable cards require concrete
  Replace/Revert methods, Export-only cards require a concrete export handler,
  and exact asset routes use the same binding as their capability card.
- `apf2k8.logos_cards.draft_logo` is now a dedicated editable capability.
  Registry totals are 31 APF records and 61 records globally; the existing 30
  NFL 2K5 records are unchanged. APF card status totals are 7 Editable, 7
  Preview, 3 Export-only, and 14 Coming Soon. The hidden
  `jersey_06_runtime` capability remains a proof alias rather than another
  product editor.
- `apf2k8.menus.layouts` binds to the real Universal Text action surface and
  stays Editable for 2,410 of 2,413 bounded allocations. Its card no longer
  depends on an irrelevant file-extension field; the two fallbacks and one
  zero-capacity STRG allocation stay read-only.
- Cross-title model conversion, the broad uniform-logo catalog, mode/state
  routing, generic SCNE-to-glTF conversion, `hi_head` face research, and
  retained Season/franchise research render as Coming Soon because they lack a
  dedicated APF product handler. The specialized Stadium viewer remains
  Export-only through its real glTF handler.
- Disabled primary/secondary/utility/Build/Launch controls have explicit
  styling; Stadium replacement is labeled **Replace (locked)**. Physical bank
  Audio rows hide single-sound Play, use a sound-specific shortlist prompt,
  and retain more detail-pane space.
- The retail-free stadium findings projection records the completed negative
  static-ownership experiment and the runtime renderer-handoff experiment that
  should follow it.
- Feature gate: the complete source suite passes `528/528` tests.
- Release gate: `73` allowlisted files and `2,023,280` file bytes pass with two
  metadata files, eight install-surface files, all seven retail hashes fenced,
  and the exact reviewed extractor. Private data, retail data, symlinks, and
  undeclared files are all absent.
- Runtime and private-source gates pass at `50` modules / `31` APF
  capabilities, `10,464` universal catalog items, `96` specialist uniforms,
  and `408` total uniform/equipment records. Registry validation passes at
  `61` capabilities globally / `31` APF, with cards split 7 Editable, 7
  Preview, 3 Export-only, and 14 Coming Soon.
- The published tree and independent extraction are path-, mode-, and
  size-identical: `73` files, `14` directories including the root, `2,023,280`
  file bytes, `22` executables, zero symlinks or special files, and `87` tar
  entries. Their shared path/mode/size inventory SHA-256 is
  `6b5c7868c4f39febd889e225ab9f7d6d5e075064bbeccd17bbb0fc9f4ad98cd2`.
- Isolated-display visual QA inspected fresh Stadium window `0x03800035` and Audio window
  `0x04000035` on isolated `DISPLAY=:99`. Both showed the exact `Alpha 13`
  badge. Stadium displayed the 116-mesh / 328-draw / 113-material /
  13-shader-family / 737-texture-identity finding and a gray **Replace
  (locked)** control. Audio displayed all `47,814` semantic rows and the XMA
  replacement boundary. Neither window had clipping, overlap, or footer
  obstruction; the user's active desktop and pointer were untouched.
- The independent extraction is retained at
  `/tmp/apf-alpha13-extract.gZubBi`. The release tree, archive, checksum
  sidecar, and extracted package are immutable. This exact source-document
  receipt was filled after sealing without rewriting any package artifact.

## 0.1.0-alpha.12 release receipt

- Source version: `0.1.0-alpha.12`.
- Release tree:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.12-linux-x86_64/`
- Archive:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.12-linux-x86_64.tar.gz`
- Checksum sidecar:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.12-linux-x86_64.tar.gz.sha256`
- Size: `462,020` bytes
- SHA-256:
  `2cc7a3178f0afff81ebd402d308b75fbaa272075003ee2630f42c2794c678ccf`
- Feature gates before packaging: `20/20` focused Stadium/Audio-UX tests,
  `15/15` Stadium packaging closure, and `512/512` complete cross-title Mod
  Studio tests.
- Private-source proof: 93 exact stadium SCNE records; the first scene loads
  116 meshes, 112,158 vertices, 68,669 source triangles, and nine same-outer
  package records.
- Visual gate: a fresh source-ready `1480×920` window was inspected on
  isolated `DISPLAY=:99`. It showed `Alpha 12 • retail-free`, all `93` stadium
  scenes, the first private 3D scene at 116 meshes / 112,158 vertices / 68,669
  source triangles / 11,549 preview triangles, its nine-record outer package,
  and a 2048×1024 `stadium_radiance` PNG preview. Scene controls, source-safety
  wording, unresolved-ownership boundary, footer, Build, and Xenia controls
  were readable without overlap. The gate also caught that Qt selector
  specificity made a disabled primary Replace button look orange; alpha.12
  remains immutable and the global disabled-state fix is queued into the next
  build rather than silently rewriting this archive.
- The published tree and independent clean extraction are byte-, size-, and
  mode-identical: `71` allowlisted files, `14` directories including the root,
  `1,976,945` file bytes, `22` executables, zero symlinks, hardlinks, or special
  files, and `85` archive members. Their shared file path/mode/size inventory
  SHA-256 is
  `120ccb4207026a4bfeedb6fe0af976c7bd4ba51a03102b5016faa579d3a02b6c`.
- Both trees pass the retail-free release gate, source-free runtime (`49`
  modules / `30` capabilities), supported private-source runtime (`10,464`
  universal assets / `96` specialist uniforms / `408` total uniforms),
  source-free registry validation (`60` capabilities / two games / `20`
  surfaces), desktop validation, all-four-script Bash syntax, and the isolated
  per-user install/update/uninstall contract. No derived `.gltf`, `.glb`,
  `.bin`, or `.zip` is allowed into the release.
- Alpha.11, alpha.10, and alpha.9 remain unchanged at
  `66b7ecbf1d951d2353832ace3750fbcc067959d11e973f985e35cb39eaa7e7fe`,
  `c72d53f052fb843d01e259e50fa7628b5b56f21212588c6545757554e4c0fd28`,
  and `046f7463a8eb7a13b78e4a7b53eff2e310a2594e5d4b4526378b8dfc1204b83d`.

## 0.1.0-alpha.11 release receipt

- Source version: `0.1.0-alpha.11`.
- Release tree:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.11-linux-x86_64/`
- Archive:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.11-linux-x86_64.tar.gz`
- Checksum sidecar:
  `build/releases/apf2k8-mod-studio-0.1.0-alpha.11-linux-x86_64.tar.gz.sha256`
- Size: `428,574` bytes
- SHA-256:
  `66b7ecbf1d951d2353832ace3750fbcc067959d11e973f985e35cb39eaa7e7fe`
- Feature gates before packaging: `14/14` focused Uniform/Product-Findings,
  `52/52` focused Audio ownership/export, and `507/507` complete cross-title
  Mod Studio tests.
- Private-source proof: 10,464 universal items, 408 uniform/equipment records
  (96 editable + 312 additional), 2,302 Audio-category assets, 47,814 semantic
  Audio rows, 19 named physical banks, and 20 descriptor owners.
- Visual gate: passed after sealing on isolated
  `DISPLAY=:99`. A fresh source-ready `1480×920` window showed
  `Alpha 11 • retail-free`; Uniforms rendered the exact 96/312 split and all
  408 records; Gameplay rendered all 38 honest read-only semantic rows;
  Scorebug rendered the eight-row Presentation Map, editable 128×128
  `digital_font` contract, and 25 raw assets; Audio completed at 47,814 rows
  and filtered `lines.bin` to the single 776.4 MB raw-bank row. No emulator,
  active desktop, user pointer, export, or edit was used. The footer remained
  unobstructed. Visual QA noted minor leading-glyph/tab-label OCR or padding
  clipping and dense ellipsized table/detail text; these are queued as source
  UX polish rather than hidden from the receipt.
- The published tree and independent clean extraction are byte-, size-, and
  mode-identical: exactly `68` allowlisted files, `13` directories including
  the root, `1,840,704` file bytes, `22` executables, and zero symlinks,
  hardlinks, or special files. Their shared mode/size inventory SHA-256 is
  `833421de12a6a461d65fbee109dad504604395849ab3ec43a32659118b30f859`.
- The archive has `81` members. Both trees passed the retail-free release gate,
  source-free runtime (`46` modules and `30` capabilities), supported
  private-source runtime (`10,464` universal assets, `96` specialist uniform
  writers, and `408` total uniform records), source-free registry validation
  (`60` capabilities, two games, `20` surfaces), desktop validation, all four
  Bash syntax checks, isolated per-user install/update/uninstall, and repeated
  post-runtime release gates.
- The real-source Audio proof resolved `2,302` category assets, `47,814`
  semantic rows, `19` physical banks, and `20` descriptor owners. A typed
  exact-byte `loadm.bin` export independently matched its `6,144`-byte source;
  that private temporary output was removed and never entered the package.
- The sealed alpha.10 and alpha.9 archives remain byte-for-byte unchanged at
  `c72d53f052fb843d01e259e50fa7628b5b56f21212588c6545757554e4c0fd28`
  and `046f7463a8eb7a13b78e4a7b53eff2e310a2594e5d4b4526378b8dfc1204b83d`.

## 0.1.0-alpha.10 release receipt

- Release tree: `build/releases/apf2k8-mod-studio-0.1.0-alpha.10-linux-x86_64/`
- Archive: `build/releases/apf2k8-mod-studio-0.1.0-alpha.10-linux-x86_64.tar.gz`
- Checksum sidecar: `build/releases/apf2k8-mod-studio-0.1.0-alpha.10-linux-x86_64.tar.gz.sha256`
- Size: `412,489` bytes
- SHA-256:
  `c72d53f052fb843d01e259e50fa7628b5b56f21212588c6545757554e4c0fd28`
- Test gates: `20/20` focused Audio/Text-Sheet, `20/20` focused recovery,
  `115/115` APF-pattern, and `489/489` complete cross-title Mod Studio tests.
- Visual gate: passed after the headless seal on isolated
  `DISPLAY=:99`. Fresh source-ready windows showed `Alpha 10 • retail-free`,
  both Text Sheet buttons and allocation-limit UI, all shortlist Review/reorder
  controls, the 15-row `Stereo masters • jukeboxmusic (15)` album, and the
  switch to `Mono companions • jukebox22 (15)`. Visual QA found no clipping,
  overlap, spacing collapse, or footer obstruction. The active desktop and
  user pointer were never used; no emulator was launched.
- The published tree and independent clean extraction are byte-, size-, and
  mode-identical: exactly `66` allowlisted files, `13` directories including
  the root, `1,775,875` file bytes, `22` executables, and zero symlinks,
  hardlinks, or special files. Their shared mode/size inventory SHA-256 is
  `d0a0cd009f94db5237fc22e1f03c1befeee7612da74c0c01f14b113e1c131ae8`.
- The archive has `79` members. Both trees passed the retail-free release gate,
  source-free runtime (`45` modules and `30` capabilities), supported
  private-source runtime (`10,464` universal assets and `96` uniforms with
  `private_source_verified=true`), source-free registry validation, desktop
  validation, all-four-script Bash syntax, isolated per-user install/update/
  uninstall, and repeated post-runtime release gates.
- The sealed alpha.9 archive remains byte-for-byte unchanged at
  `046f7463a8eb7a13b78e4a7b53eff2e310a2594e5d4b4526378b8dfc1204b83d`;
  its retained tree/extraction inventory remains
  `ffa61522d1a6e13cc30805ea37069d2a4fff7420a68cd7e867334fc8dc8c6d9c`.

## 0.1.0-alpha.9 release receipt

- Release tree: `build/releases/apf2k8-mod-studio-0.1.0-alpha.9-linux-x86_64/`
- Archive: `build/releases/apf2k8-mod-studio-0.1.0-alpha.9-linux-x86_64.tar.gz`
- Checksum sidecar: `build/releases/apf2k8-mod-studio-0.1.0-alpha.9-linux-x86_64.tar.gz.sha256`
- Size: `401,795` bytes
- SHA-256:
  `046f7463a8eb7a13b78e4a7b53eff2e310a2594e5d4b4526378b8dfc1204b83d`
- Feature gates before packaging: `20/20` focused recovery tests and `107/107`
  APF-pattern tests; the complete current cross-title suite passes `468/468`.
- Visual gate: current-code alpha.9 window `0x09a0002b` passed at `1480×920`
  on isolated `DISPLAY=:99`, including both recent-file flyouts and the manual
  Recover action.
- Stage and independent clean extraction are byte-, size-, and mode-identical:
  exactly `65` allowlisted files, `13` directories including the root,
  `1,726,822` file bytes, `22` executables, and zero symlinks, hardlinks, or
  special files. Their shared mode/size inventory SHA-256 is
  `ffa61522d1a6e13cc30805ea37069d2a4fff7420a68cd7e867334fc8dc8c6d9c`.
- The archive has `78` members. Both trees passed the release gate, source-free
  runtime (`44` modules and `30` capabilities), private-source runtime
  (`10,464` universal assets and `96` uniforms with
  `private_source_verified=true`), registry, desktop-file, all-four-script
  Bash, and repeated post-runtime release gates.
- The sealed alpha.8 archive was reverified unchanged at
  `7fe2198bebdf0f0f0c2114358b1174bfbc34507bf93678f559347c99c6f9003a`.

## 0.1.0-alpha.8 release receipt

- Release tree: `build/releases/apf2k8-mod-studio-0.1.0-alpha.8-linux-x86_64/`
- Archive: `build/releases/apf2k8-mod-studio-0.1.0-alpha.8-linux-x86_64.tar.gz`
- Checksum sidecar: `build/releases/apf2k8-mod-studio-0.1.0-alpha.8-linux-x86_64.tar.gz.sha256`
- Size: `392,574` bytes
- SHA-256:
  `7fe2198bebdf0f0f0c2114358b1174bfbc34507bf93678f559347c99c6f9003a`
- Unit gates: `9/9` document-workflow tests, `36/36` focused
  document/core/safety tests, and `443/443` complete cross-title tests.
- Visual gate: source-ready alpha.8 window `0x0860002b` at `1480×920` on
  isolated `DISPLAY=:99`; `Alpha 8 • retail-free`, all `14` sidebar categories,
  source-ready header controls, and File-menu Open Project (`Ctrl+Shift+O`),
  Save (`Ctrl+S`), Save As (`Ctrl+Shift+S`), and Quit (`Ctrl+Q`) were readable
  and unclipped. Save and Save As were correctly disabled for the clean
  no-active-project state, with no overlap or cramped spacing.
- Stage and independent clean extraction: exactly `65` allowlisted files, `13`
  directories including the root, `1,675,159` file bytes, `22` executables,
  and zero symlinks or hardlinked files. Both passed release, source-free and
  private-source runtime, registry, desktop, all-four-script Bash, and repeated
  post-runtime release gates.
- The archive has `78` members. Runtime closure is `44` modules and `30`
  capabilities; the supported untouched private source produced `10,464`
  universal assets and `96` uniforms with `private_source_verified=true`.
- Alpha.7 was reverified unchanged at
  `e031891a7b610d6462ba05c6053f21a4641e77beb318ac78cb7f77de812b52d7`.
- Recent-project menus and crash-recovery autosave remain deliberately deferred
  to alpha.9. Audio replacement remains unavailable until the XMA1 encoder,
  cue/loop ownership, and reversible bank writer exist together.

## 0.1.0-alpha.7 release receipt

- Release tree: `build/releases/apf2k8-mod-studio-0.1.0-alpha.7-linux-x86_64/`
- Archive: `build/releases/apf2k8-mod-studio-0.1.0-alpha.7-linux-x86_64.tar.gz`
- Checksum sidecar: `build/releases/apf2k8-mod-studio-0.1.0-alpha.7-linux-x86_64.tar.gz.sha256`
- Size: `391,496` bytes
- SHA-256: `e031891a7b610d6462ba05c6053f21a4641e77beb318ac78cb7f77de812b52d7`
- Unit gate: the complete current cross-title product suite passes `428/428`.
- Visual gate: Audio loaded all `47,795` decoded rows at 1480×920 on isolated
  `DISPLAY=:99`; the shortlist heading, Add/Remove, Add this page, Clear,
  `Selected N / 256`, export, matching-export, and replacement-boundary
  controls were all readable and unclipped.
- Stage and clean extraction: `65` files, `13` directories including the root,
  `1,649,360` file bytes, and `22` executables. Both passed the release gate,
  source-free runtime, private-source runtime, source-free registry validation,
  desktop validation, all four Bash syntax checks, and the repeated
  post-runtime release gate.
- Runtime closure: `44` modules and `30` capabilities; the untouched private
  source produced `10,464` universal assets and `96` uniforms with
  `private_source_verified=true`.
- Archive/extraction: `78` tar members with byte-, size-, and mode-identical
  extraction. No symlinks, hardlinked files, generated caches, retail bytes,
  private payloads, unsafe paths, duplicates, or case collisions were present.
- The alpha.6 archive was reverified unchanged at
  `9710308dc637c7129c35d7e944726f4b3ef3f4274a0cb510c11510ab7230dcae`.

## 0.1.0-alpha.6 release receipt

- Archive: `build/releases/apf2k8-mod-studio-0.1.0-alpha.6-linux-x86_64.tar.gz`
- Size: `388,619` bytes
- SHA-256: `9710308dc637c7129c35d7e944726f4b3ef3f4274a0cb510c11510ab7230dcae`
- Checksum sidecar: `build/releases/apf2k8-mod-studio-0.1.0-alpha.6-linux-x86_64.tar.gz.sha256`
- Unit gate: the complete current cross-title product suite passes `419/419`.
- Visual gate: the current-code two-row Audio filter layout passed on isolated
  `DISPLAY=:99`, including the new source selector and existing action pane.
- Stage gates: `65` files and `13` directories (including the release root),
  totaling `1,633,476` file bytes, passed exact-allowlist, source-free runtime,
  per-user install/update/uninstall, private-source runtime, desktop-entry,
  launcher-syntax, and post-runtime zero-retail checks on the original stage
  and a clean extraction.
- Runtime closure: `44` modules and `30` capabilities; the untouched private
  source produced `10,464` universal assets and `96` uniforms.
- The adjacent `.sha256` sidecar is the authoritative archive checksum.

## 0.1.0-alpha.5 release receipt

- Archive: `build/releases/apf2k8-mod-studio-0.1.0-alpha.5-linux-x86_64.tar.gz`
- Size: `386,254` bytes
- SHA-256: `05c4e7132167f0167ce71bc7b244fa6c3ca9faa2b75dab7433617f97556515a8`
- Checksum sidecar: `build/releases/apf2k8-mod-studio-0.1.0-alpha.5-linux-x86_64.tar.gz.sha256`
- Unit gate: all `72` matching APF product tests passed.
- Visual gate: current-code Audio passed on isolated `DISPLAY=:99`; its
  full-height tabs and stacked batch/replacement controls are unclipped.
- Stage gates: `65` files and `13` directories (including the release root)
  totaling `1,624,668` file bytes passed release, source-free runtime/install lifecycle, untouched-private-
  source runtime, registry, desktop-entry, launcher-syntax, and post-runtime
  retail-free checks.
- Runtime closure: `44` modules and `30` capabilities; the untouched private
  source produced `10,464` universal assets and `96` uniforms.
- Archive and clean-extraction gates: `65` regular files, `13` directories,
  `78` total members, checksum and metadata parity, and no links, special files,
  duplicate paths, case collisions, private evidence, or retail payloads.

## 0.1.0-alpha.4 release receipt

- Archive: `build/releases/apf2k8-mod-studio-0.1.0-alpha.4-linux-x86_64.tar.gz`
- Size: `381,325` bytes
- SHA-256: `88fabc7bd1c167a60d6f943f9404366578070e168d3fe5d9d6989519ca3f9b93`
- Checksum sidecar: `build/releases/apf2k8-mod-studio-0.1.0-alpha.4-linux-x86_64.tar.gz.sha256`
- Unit gate: all `69` matching APF product tests passed.
- Stage gates: `65` files, `13` directories, and `1,610,375` file bytes passed both release checkers, source-free runtime/install lifecycle, untouched-private-source runtime, and the post-runtime retail-free audit.
- Runtime closure: `44` modules and `30` capabilities; the untouched private source produced `10,464` universal assets and `96` uniforms.
- Archive and clean-extraction gates: `65` regular files and `13` directories; checksum and hash/metadata parity passed; no links, special files, duplicates, case collisions, reports, private evidence, or retail bytes were present.

## Clickable now

The APF Qt shell presents all fourteen product categories from first launch:

1. Getting Started
2. Uniforms & Equipment
3. Rosters & Players
4. Team Identity
5. Logos & Team Art
6. Scorebug & Presentation
7. Field Art
8. Stadium Studio
9. Menus & Text
10. Audio
11. Sliders & Gameplay
12. Playbooks & Plays
13. Season & Franchise Lab
14. All Game Assets

After loading a recognized private source, these operations are wired:

- Browse, search, filter, page through, and inspect all 10,464 universal items.
- Export decodable textures to PNG and exact multipart resources to private raw
  bundles.
- Browse all 2,254 players, 40 teams, 31 stadium identities, and 1,344 roster
  memberships. Preview 3,273 mapped player/team name allocations serving 4,628
  references, including alias-owner counts. Bounded pure player first/last names,
  team display names, and all 31 player base ratings have dedicated on-disc
  editors; on-disc jersey numbers and other unmapped packed roster fields
  remain read-only. The separate raw **Save Players** lane edits only its 149
  proved fields, 15 bounded text fields, and count-preserving membership swaps.
- Open Alpha.23's **53-player roster planner** for each of the 32
  populated team records. It shows the exact 42 source-active memberships and
  lets the modder assign eleven retail-free project reserves. The `.apf2k8roster`
  plan never stores the 42 source rows and Build does not apply reserves; slots
  43-53 remain planning data until an emulator-target consumer patch exists.
- Search 1,572 TXT-localization references and all 2,413 underlying string-pool
  allocations from the two TXT-localization and two STRG banks. Replace/Revert
  is enabled for 2,410 allocations under the displayed UTF-16 limit; shared
  allocations show how many consumers will change before Apply.
- Export the rows matching any specialized inspector's current search/kind
  filter as structured JSON or spreadsheet-friendly CSV. These are local,
  retail-derived exports and never enter a shareable project or release.
- Inspect one playbook containing 163 formations, 586 plays, 28 categories,
  4,948 route nodes, 6,446 slot references, and each formation's exact
  MSB-first play-membership set. Copy or safely swap stock assignment routes
  through the dedicated project-backed tab.
- In the separate **Save Assignments** tab, inspect all 40 raw-save team slots
  and 69 named books (36 offense, 33 defense), stage both sides, and write a new
  independently verified raw save. Signed-package inputs produce only a
  verified raw handoff for external reinjection/rehash/resign; Save Assignments
  itself does not edit PLAY/DRCT content.
- Inspect five director resources containing 137 fixed records, 1,623
  instructions, and 120 primary strings.
- Inspect all 1,120 uniform selector records across 80 static HOME/AWAY banks.
- Browse all 258 Field Art records through seven named semantic families and
  125 source packages, with normal preview/export and an explicit locked
  replacement boundary.
- Browse/export all 2,261 `AUDO` resources and all 45,514 addressable substreams
  in 20 `AUSB` banks. Each row carries stable coordinates, broad evidence-labeled
  role, normal audio metadata, and a suggested safe filename. XMA is the original
  export; WAV playback/export publishes only after decoder proof. Small complete
  banks export transactionally as one ZIP, and previews live only inside the
  current private session. A session-only shortlist collects up to 256 playable
  rows across filters, pages, and banks for one ordered transactional export;
  it contains no audio bytes and never enters a project.
- In Alpha.23, every individual AUSB substream also exposes strict
  pre-encoded XMA1 Replace/Revert. Its channels, sample rate, packet allocation,
  and decoded duration must match exactly. The one shared `cwdloop` allocation
  discloses both owners, and the one Track 3 allocation that crosses `0A`/`0B`
  is split safely by the pack-aware Build path. Whole physical banks are still
  private raw exports rather than editable single sounds.
- Explicitly load a bounded waveform for one playable row through its verified
  session-private PCM16 WAV. Selection never auto-decodes; stale work cancels,
  failures are retryable, and physical/index rows remain ineligible.
- Export the complete 47,814-row Audio surface as one atomic original-XMA1 or
  decoder-verified-WAV ZIP. Its manifest accounts for every success, failure,
  cancellation, and all 39 non-cue bank/index rows marked unsupported.
- Export, replace, preview, and revert all 24 jersey, 24 pants, 24 helmet, and
  24 shoulder targets.
- Export, replace, preview, and revert the 128×128 `digital_font` alpha mask.
- Export, replace, preview, and revert the exact 128×128 single-level BC3
  `draft_logo` in `franchise.iff`. Separately, Team Logo writes any of the 118
  source-resolved crest packages plus its matching two-layer cache entry, with
  both package/cache mip tails regenerated and an independent cache verifier.
- Export, import with explicit Contain/Cover fitting, preview, replace, and
  revert all 206 opaque 512×128 uniform wordmarks through their independent
  slot-6 selector family and fixed-allocation six-mip BC1 writer.
- Export the exact stock helmet and player as static glTF from the dedicated
  Uniforms & Equipment cards, then import same-topology POSITION changes into
  a new independently verified copied game. Full material/UV/skin/attachment/
  animation/collision and changed-topology semantics remain outside that writer.
- Undo edits, revert the whole project, save/load a retail-free `.apf2k8mod`,
  and build a new complete extracted game folder. First Save names an untitled
  edit set; `Ctrl+S` then fast-saves the protected active target, while
  `Ctrl+Shift+S` creates a copy. Dirty state survives a final zero-edit revert,
  and source/project/close transitions offer Save, Discard, or Cancel. Projects
  may contain only user-authored PNGs, canonical text/rating replacements,
  canonical user-supplied XMA1 packets, and typed retail-free metadata.
- Configure Xenia Canary and Wine, then launch the last complete build with
  isolated storage, content, cache, logs, and Wine-prefix paths.

In Alpha 16 these actions are the authority for capability-card status. The
real Universal Text editor remains Editable; Rosters & Players is Editable for
  exact team/player names, 31 semantic base-rating IDs, and all 17 exact player
positions through a fixed dropdown; the exact
`draft_logo` has its own editor binding; Stadium keeps its specialized
Export-only glTF handler; and a generic semantic card without a dedicated APF
handler displays Coming Soon even when its raw assets remain browsable/
exportable in **All Game Assets**.

## Verified product and safety results

### Public release closure

The staged application contains only explicitly named files. Directory
wildcards are unsupported. Its release gate rejects:

- all seven pinned retail hashes;
- APF game filenames (`0A`, `0B`, `1A`, `1B`, `default.xex`, and the system
  update) even before content inspection;
- ISO/XEX/archive/media suffixes and Xbox/media container magic;
- reports, manifests, research exports, decoded audio, screenshots, glTF/GLB,
  preimages, rollback data, emulator state, caches, runtime captures, and build
  output;
- embedded byte arrays/data URIs in JSON;
- `__pycache__`, `.pyc`, symlinks, hardlinks, special files, world-writable
  files, case collisions, and undeclared files.

The executable exceptions are exact reviewed files: the 51,336-byte Linux
`extract-xiso` (SHA-256
`222e7763df8f16d9b252c625fac5ef551cd25cdf031a785b3ec73c6e53c5d7f2`),
the 293,273-byte Windows `extract-xiso.exe` (SHA-256
`e9567fe31b168b226531ed532714b3e1cc9070cdfac0c102fb881e2825aee68d`),
and the 14,472-byte Linux x86-64 minimum-cost H7A helper (SHA-256
`9061866e31f1a2930eceaa4fb8652ef1b7aa9b04cbce0174cc0eae125f8e49ab`).
The extractors carry their exact mandatory license; every binary is pinned by
the release and runtime gates. The 45,434-byte uniform target catalog is
independently size/hash/schema pinned and contains only IDs, allocation sizes,
offsets, and hashes: no pixels, compressed spans, preimages, or other retail
payload.

The APF stage intentionally omits the legacy mixed-game `mod_editor/__init__.py`
and `mod_editor/core/__init__.py`. The runtime gate explicitly proves the
remaining directories import as namespace packages; this avoids silently
pulling the 2K5 product closure into the APF release.

### Source and build safety

- The untouched USA ISO and every file in its extracted boot tree are verified
  through the seven-hash recognition ledger.
- ISO extraction is read-only and includes `$SystemUpdate`; the destructive
  extractor rewrite mode is never used.
- The selected source is never opened for writing.
- Originals are generated into a private cache before an edit is accepted.
- A build always targets a new directory and stages beside that destination.
- Build publication requires the operating system's atomic no-replace directory
  operation. If that guarantee is unavailable, the build fails closed instead
  of falling back to a racy overwrite check.
- Only owned fixed allocations are changed. Everything outside the compiled
  spans is compared to the source, and unchanged siblings are hash checked.
- A failed build removes staging and never publishes a partial destination.
- A successful build contains retail data and must not be redistributed. The
  shareable artifact is the replacement-only `.apf2k8mod` project.
- Large raw exports stream in bounded 8 MiB chunks and publish without replacing
  a destination another process created during export.
- Shareable project metadata is restricted to small, typed target coordinates;
  opaque arrays or payload-like metadata are refused. Duplicate asset IDs,
  duplicate ZIP member names, project symlinks, and conflicting content-addressed
  cache files are also refused.
- Named fast-save binds to the exact single-linked regular project file opened
  or last saved. Missing, symlinked, non-regular, hardlinked, pathname-swapped,
  and externally changed targets fail closed without replacing foreign bytes.
  Project opening validates into a candidate session and compares the file
  identity before and after archive validation before committing it.
- Private replacement-cache entries are hash-checked before reuse. A failed
  project import removes its unpack staging.
- Xenia executables/settings and log destinations are opened without following
  symlinks; a stale temporary settings file is ignored.

### Runtime evidence boundary

- Jersey asset 6 has positive visible runtime evidence and is corroborated in
  the Home/Away editor.
- Pants now has positive visible evidence in the Americans Away Uniform Type
  PANTS leg preview using an unmistakable red/white/blue checker witness.
- All four uniform families and `digital_font` have bounded writer/build
  contracts, but helmet, shoulder, and `digital_font` do not yet have positive
  on-screen visibility proof.
- The bounded `draft_logo` writer is offline-proved and product-wired, but its
  franchise/draft consumer has not yet produced a positive runtime witness.
- The fixed `front_crown_to_rear_v1` shell-atlas route, semantic weighted 4-bit
  Eagles mask, all 118 crest packages, logo cache, optional custom-team
  appearance, and shell geometry pass their exact headless file-level gates.
  The exact v24 published candidate also passes its independent 236-layer reopen
  and 10-view high/low static asset-space visual gate. Visual review found the authentic
  shell-spanning Eagles wing coherent from both sides through front, crown, and
  rear, with no visible UV artifacts or low-LOD breaks. This does not prove the
  game consumes the edited asset. No Xenia, Wine, emulator, controller, or FIFO
  participates; runtime consumption, gameplay visibility, scorebug/menu
  consumers, and Xbox 360 hardware remain unproved.
- One bounded accepted-team witness exists beside that static gate
  (2026-08-03): the accepted user team's raw save, the Manage Team flow, not
  the Create Team scratch editor: combined with the catalog-30 crest
  package/cache and the retired global crest-box emulator patch rendered
  midnight-green Eagles helmet previews on **Main Menu → Teams → Manage Team →
  Edit Team → Logo Selection**, and strict visual review passed both HOME and
  AWAY. The witness proves the coupled accepted-team save + catalog-30
  package/cache + emulator crest-box patch path in a menu preview. It does not isolate
  package from cache ownership, does not prove the scorebug or other menu
  consumers, and does not establish Xbox 360 hardware parity. See
  [`docs/research/apf_custom_team_appearance.md`](../research/apf_custom_team_appearance.md).
- **Known defect, fix in flight:** in live gameplay the v24 shell currently
  renders semi-transparent/flat (background alpha `0x88`). A fix is being
  worked; until it lands and is re-witnessed, live-gameplay shell rendering is
  explicitly not claimed as proved. The static 10-view gate and the menu
  witness above stand independently of this defect.
- The earlier generic roster rebuild was falsified at guest PC `0x84AB1D40`;
  static tracing identified double relocation. The replacement token-preserving
  route visibly consumed `CODEXTEAM` in Logo Selection, Team Summary, and Team
  Select. A one-byte Speed `40` → `99` build also booted and loaded/rendered Dan
  Marino. A later exact-allocation `Marino` → `CODEX` edit visibly rendered in
  both player selection and the Star Card, so bounded player first/last names
  now have their own positive runtime proof. Abbreviations have not inherited
  it, and on-disc jersey numbers remain a separate packed-field problem. The
  raw **Save Players** lane independently authors the exact packed APFe number
  into a verified `Roster.ROS` handoff.
- Selector assignment/de-alias experiments have negative or incomplete runtime
  results. The product displays affected shared-team uses and does not promise
  40 independent team banks.
- The private Alpha.23 AUSB candidate booted, selected **Track 12: Bury Me
  Standing Remix**, and visibly remained in playback for 25 seconds without a
  crash. The completed capture experiment was negative/inconclusive: its
  sustained segment matched neither mutated candidate nor stock Track 12, while
  the self-control established classifier power. This is runtime-partial
  boot/selection/stability evidence; it proves neither modified-audio
  consumption nor stock fallback.
- Xenia is the supported emulator target. Rebuilt ISO output and original Xbox
  360 hardware are untested.

## Explicit proof and research boundaries

The action-parity pass still keeps broad semantic research separate from the
new bounded workflows. Cross-title model conversion, mode/state routing,
generic edited-SCNE import, `hi_head` face research, retained Season/franchise
research do not have complete product handlers. The complete 206-slot
text-wordmark family now has its own product handler and verifier.
This does not hide their raw resources or remove a working editor: none of
those six had a complete product action. Universal Text remains Editable for
2,410 allocations. In the current packaged checkpoint, Rosters & Players is
Editable through bounded player/team-name, per-attribute rating, and exact
player-position handlers. The position control is a fixed 17-choice semantic
dropdown with individual Revert and project modified state. Every other mapped
roster field retains Preview, Proof-boundary, or Research-boundary status
rather than inheriting permission from a shared container writer. No current
APF capability card is labeled Coming Soon.

| Surface | Current status | What is still missing |
| --- | --- | --- |
| Team/player text and identity | Alpha.23 carries forward Alpha.21's 3,191 player-name allocations / 4,482 writable first/last references plus 40 team display names as Editable; all 3,273 allocations / 4,628 mapped references remain browsable; the separate raw Save Players lane exposes 149 packed/numeric fields, 15 bounded text fields, and count-preserving populated membership swaps | Both on-disc abbreviation families still need their own later runtime spot checks; the zero-capacity allocation, mixed/unknown scopes, on-disc jersey numbers, and other unmapped on-disc fields remain locked. Raw-save output is a verified `Roster.ROS` handoff; signed-container reinjection/rehash/resign and runtime consumption remain external/unproved. |
| Player base ratings | Editable, native exact 0-99 Replace/Revert for 31 independently stored fields × 2,254 players | Native source 100 is displayed/revertible but not newly authored. Overall is derived; Gold/Silver/Bronze tier and abilities are separate systems. A player-load proof exists, but a controlled gameplay A/B or numeric consumer screen is still needed to measure semantic effect strength. |
| Player positions | Editable through a fixed semantic dropdown covering all 17 exact codes (QB through DE), with per-player Replace/Revert and modified state | The writer atomically preserves semantic `+0x34` and required mirror `+0x35`; the first changed-position Xenia spot check remains pending. Position edits deliberately do not alter ratings, team membership, tier, abilities, or depth-chart slots. |
| Membership, depth charts, roster capacity | Alpha.23 contains a 32-team × 53-row **planner**; runtime writeback is a Research boundary | Each populated source team has 42 runtime membership pointers. Rows 43-53 are eleven project-only reserve choices saved in a retail-free `.apf2k8roster`; Build does not apply them. True 53-active-player teams require an emulator-target XEX accessor/direct-consumer patch plus owned side-table storage. Teams 25-32 use populated online-placeholder records whose offline selection ownership remains unproved. |
| Logos and team art | `draft_logo` Editable; Team Logo writes all 118 source-resolved crest packages plus both matching cache layers and regenerated mip tails; Wordmarks writes all 206 separate 512×128 slot-6 packages with six regenerated BC1 mips and whole-volume verification; fixed `front_crown_to_rear_v1` routes a bilateral semantic bake through the exact stock high/low shell atlas in copied `0A`, with a 121-entry all-package headless gate and passed 10-view high/low static Eagles visual gate | The frontend `uniform_logocache` / Team Select owner is statically mapped, and the exact v24 static Eagles appearance is proved. Gameplay consumption, package-versus-cache resolution for the scorebug's dynamic samplers, exact wordmark runtime consumers, and Xbox 360 hardware behavior remain unproved. |
| Field/end-zone/midfield art | 258-record / 7-family / 125-package semantic map; 6 core + 215 extras (weave/dirt fmt 6/18/20 + format-18 endzones) have Replace/Revert/project/Build transports; 39 format-59 endzones refused | Runtime visibility is unproved for every Field Art writer. Format-59 endzones and the deferred codecs remain inspect/export-only; format-18 writes are not all 118 teams. |
| Stadium Studio texture picking | Outer-14/inner-8 closes the exact 89-node → 84-material → 78-embedded-TXTR join; clicked surfaces list only owned textures, and all 78 formats have auto-resizing, full-mip, source-read-only copied-`1A` staging/build/Revert transports | Runtime visibility and other stadium scenes remain unproved; edits fail closed if retail-token-preserving H7A cannot fit the fixed allocation. |
| Stadium POSITION geometry | Editable for 77 catalog-authorized outer-14/inner-8 surfaces through selected-mesh glTF export/import and a new independently verified copied `1A` | Vertex count/topology, transforms, UVs, normals, materials, skins, attachments and collision are locked. Runtime visibility, rigid attachment semantics and other stadium scenes remain unproved. |
| Scorebug composition | All seven draw/material routes are closed: bottombar/titlebar/infobar/statbar own 11 embedded TXTRs total; messages/blackbar own none; team-logo inner 156 has two exact runtime-injected logo samplers and no static TXTR. `digital_font` remains editable. | The dynamic sampler's final runtime resolver (`uniform_logo` versus separate `uniform_logocache`) still needs code/runtime proof. Team Logo already co-writes both candidate reservoirs; no third texture family is evidenced. |
| Universal text editing | 2,410 of 2,413 TXT/STRG pool allocations editable; one exact allocation visibly proved in Xenia | `MOD BIOGRAPHY` proves outer 1127 / inner 0 / pool 11 and the common writer/build path. Two fallbacks, one zero-capacity STRG allocation, layout geometry, seven executable labels, and resistant non-bank structures stay read-only; other rows do not receive invented screen ownership. |
| Commentary/audio replacement | All 2,261 standalone `AUDO` slots and 45,514 semantic AUSB substreams backed by 45,513 canonical physical ranges support strict target-exact XMA1 Replace/Revert/project/preview/Build. A selected WAV, MP3, FLAC, OGG, M4A, or other supported file is conformed to the slot before external XMA1 encoding; v2 folder/ZIP packs accept pre-encoded XMA1 or exact PCM16 WAV for up to 256 supplied files per atomic import. | The Track 12 runtime candidate booted and visibly played for 25 seconds, but its capture matched neither mutated candidate nor stock Track 12, so modified-audio causality and stock fallback remain unproved. No encoder ships; mixed-format ordinary-audio batch packs, more than 256 supplied files per transaction, per-cue mixer metadata, and whole physical-bank replacement remain outside the bounded editor. |
| Draft/catch/gameplay presets | Research boundary | Controlled causal runtime experiments and documented presets. |
| Playbooks | PLAY/DRCT inspection includes exact formation/play memberships; Save Assignments writes existing O/D choices for all 40 teams into a verified raw save; Assignment Routes can copy or atomically swap exact stock descriptor/chain assignments through project/Undo/Revert/Build | Signed-container reinjection/rehash/resign and runtime consumption remain unproved. Freehand waypoint/opcode, new-play/formation, membership, and DRCT authoring remain unavailable. |
| Mode/state routing and franchise | Research-boundary semantic cards; raw/decoded inspectors remain available | Persistent Coach's Desk ownership, live route proof, and multi-season state routing remain unproved. |
| Generic SCNE/face/model conversion | Dedicated glTF export plus same-topology POSITION-only import cards exist for the stock helmet and player; broader semantic cards and `hi_head` research remain export/read-only | General or changed-topology model import, materials, textures, normals, packed UVs, skinning, helmet/head attachment authoring, animation, collision, face ownership, runtime visibility, and allocation growth are unproved. |

## Headless QA policy

All nonvisual work is terminal-only: release checks, module imports, source
hashing, extraction, indexing, exports, project round-trips, and builds. The
runtime checker imports the Qt shell while asserting that import creates no
`QApplication` and opens no window.

Any visual desktop or emulator action must use the isolated virtual display
`DISPLAY=:99` through the designated desktop operator. It must never use the
user's active `:0` display, take the user's pointer, or assume what is visible.
Xenia gets fresh per-test Wine, storage, content, and cache roots so old state
cannot masquerade as a successful result.

## Current proof boundaries

The exact-slot AUSB route remains end-to-end in the current Alpha.54 source
candidate for all 45,514 semantic rows. Alpha.54 can pass one selected ordinary
audio file or
a v2 pack with up to 256 supplied exact-shape PCM16 WAVs through a separately
installed encoder before applying the same final validation path.
The Track 12 capture experiment is
complete and negative/inconclusive, so do not replay the same ambiguous input.
Use a wholly independently encoded, unmistakable replacement when a usable
XMA1 encoder exists, or trace mixer/routing before another runtime replay. A
later non-soundtrack AUSB spot check must remain bounded. The observed 25-second
selection/playback window proves boot and stability, not authored-audio
consumption or stock fallback. This source candidate has no archive identity
until an owner-authorized release is built; this status does not embed a
self-hash or claim final packaged visual QA.
For the roster planner, the single best next experiment is a version-pinned
log-only execution of the completed slot-43 accessor prototype while the stock
42-pointer prefix remains unchanged. Only a positive observe traversal permits
the separately isolated one-player modified run. Later, run one-variable spot
checks for the two abbreviation families rather than
granting them the player-name proof. The best later runtime ratings proof remains a
controlled stock-versus-patched Speed or Catch A/B that measures an effect
size. See the positive
[rating result](../product/APF_PLAYER_RATINGS_TOKEN_PRESERVING_RUNTIME.md),
[team-name result](../product/APF_ROSTER_IDENTITY_TOKEN_PRESERVING_RUNTIME.md),
historical [negative diagnostic](../product/APF_ROSTER_IDENTITY_RUNTIME_NEGATIVE.md),
and the separate
[32-team/53-player feasibility note](../product/APF_32_TEAM_53_ROSTER_FEASIBILITY.md).

For Stadium ownership, do not repeat the Wine-hosted instruction breakpoint
that already failed before guest-state capture. Standalone `AUDO` and addressed
`AUSB` exact-slot replacement do not depend on an encoder when the modder
supplies compatible pre-encoded XMA1. Selected exact-shape PCM16 or a v2 pack
with up to 256 supplied WAVs can use the separately installed encoder bridge;
Selected-sound FLAC/MP3/OGG/M4A remains supported through conformance;
folder/ZIP packs accept only pre-encoded XMA1 or exact PCM16 WAV, and
mixed-format ordinary-audio packs remain unsupported.
The complete 47,814-row audio catalog, atomic cue
export, waveform/playback where decoding verifies, exact per-bank export, and
the private all-19-original-bank bundle remain implemented product actions;
whole-bank replacement is not implied by individual exact-slot editing.
