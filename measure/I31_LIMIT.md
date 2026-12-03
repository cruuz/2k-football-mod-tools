# I31 — left-handed QBs in SportsCenter highlights: exact limit

Timebox: started 01:51 EST, closed 02:05 EST (2 h allowed).

## Reported symptom
Noah (stream 1202): SportsCenter highlights of a left-handed QB (Tua Tagovailoa,
Dolphins) show the QB throwing right-handed. In live play the QB is correct.

## What the highlight actually is
SportsCenter highlights are NOT a re-simulation and NOT a camera replay of the
game just played. The replay package plays one of **97 pre-recorded canned
streams** shipped in the disc's replay assets.

Evidence (the preview disc built from 9ae8a19c9, its `default.xbe` extracted
to `preview-default.xbe`):

* `0xDE270  test ecx,ecx / jl / cmp ecx,0x61 / jge` — valid canned-stream id
  range is 0..0x60 (97 streams).
* Descriptor table at **VA 0x4F1C80**, 20-byte records (stride 20; 40 records
  inspected, all populated): movie offset (e.g. 0x2D25), float, name string
  pointer (e.g. 0xE68E64), and two getter pointers **0xD2B30 / 0xD2D20**
  (passer and receiver record getters). 35 passer+receiver entries are wired
  through those getters.
* Playback engine: **0xDDF00..0xDE700** (replay manager) and
  **0x54800..0x57500** (stream playback / camera / bone tracks). Full
  disassembly scan of both ranges found **no test of roster handedness**
  (`[player+0x18] & 2`). The only `[reg+0x18]` identity work in the manager is
  `0xDE04D  mov ecx,[eax+0x18] / xor ecx,[ebx+0x18]`, a record-identity lookup
  (part of the lineup fix), not a handedness branch.
* No mirror flag, sign constant or `-1.0`/`0x80000000` X-flip was found in the
  playback range; the streams are authored motion, not mirrored at runtime.

## Why there is no small fix
The animation is baked into the replay movie data. To show a left-handed
thrower the data itself must be mirrored. Two honest routes:

1. **Asset route (35+ sets):** mirror every canned stream that features a
   left-handed passer (35 passer+receiver entries across the 97 streams),
   re-author ball-hand/bone tracks, re-pack the replay assets, then dispatch on
   `([passer_record+0x18] & 2)` at the table lookup (0xDE04D area) to choose the
   mirrored set. This is a content production job, not a code patch.
2. **Runtime mirror (engine route):** inject an X-mirror transform in the
   playback path at **0x54A10 / 0x55170 / 0x57130** and mirror camera, ball and
   bone tracks. The canned tracks are asymmetric (camera side, ball spin,
   left/right bones), so a naive `x = -x` produces mirrored text/score bugs,
   wrong camera side and inverted spin. Doing it correctly means rewriting the
   playback transform stack for all 97 streams.

## Verdict
**RETAIL_LIMIT** for this beta. No handedness check exists anywhere in the
canned-highlight path, and no mirror flag/constant exists to flip. Fixing it
requires mirrored replay assets for left-handed passers plus dispatch, or a
playback-engine mirror rewrite — both are content/engine projects outside a
bug-fix lane. Live-play handedness is unaffected and correct.

## Reproduce the check
```
python3 - <<'PY'
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from capstone import *
img=XbeImage(open('preview-default.xbe','rb').read())
md=Cs(CS_ARCH_X86,CS_MODE_32)
for ins in md.disasm(img.read(0xDDF00,0x800),0xDDF00):
    if '0x18]' in f'{ins.mnemonic} {ins.op_str}': print(hex(ins.address),ins.mnemonic,ins.op_str)
PY
```
