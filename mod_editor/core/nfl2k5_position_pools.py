"""One-pool defensive positions for NFL 2K5 (EDGE / DT / LB), executable side (xemu-only, local research).

Why
---
Retail keeps four defensive-front roster positions (OLB 10, ILB 11, DT 15, DE 16) and the two
depth-chart tabs (4-3 / 3-4) are only two views of them.  A 3-4 outside backer is therefore an
OLB for the draft, free agency and the depth chart even though he is the team's edge rusher, and a
4-3 team's SAM/WILL are OLBs while its MIKE is an ILB.  "Option B" of
``MODERN_POSITIONS_2026-09-03.md`` (section 3.2) makes three scheme-independent pools out of the
four enums:

* ``16 = EDGE``  - 4-3 ends and 3-4 outside backers (the EDGE rename already labels the enum);
* ``15 = DT``    - every interior lineman (4-3 tackles, the 3-4 nose and the 3-4 ends);
* ``11 = LB``    - every off-ball linebacker (4-3 SAM/MIKE/WILL, 3-4 inside backers);
* ``10 = OLB``   - retired to an alias: it feeds the LB on-field lists, has a roster target of 0
  and no stock roster player carries it after the ROST pass.  It keeps its retail *name* (``OLB`` /
  ``Outside Linebacker(s)``) everywhere the game shows a roster position, see "One LB row" below.

This module is the XBE half.  The disc halves are ``tools/nfl2k5_playbook_position_recode.py``
(the category codes of the 37 stock playbooks) and ``tools/nfl2k5_roster_reclassify.py`` (the
ROST position bytes and rank/side fields).  The three compose on one disc copy in that order after
the Phase-1 labels (``nfl2k5_modern_positions``) and the EDGE rename (``nfl2k5_edge_rename``).

What this patch writes (every site pattern-checked, retail or already-applied bytes only)
-----------------------------------------------------------------------------------------
Data (``.rdata`` / ``.string_``), all addresses from the retail ``default.xbe``:

=========================================  ==========  ======================================================
site                                       VA          retail -> new
=========================================  ==========  ======================================================
enum->kind row for OLB (``FUN_00221ee0``)  0x510230    kind 15 (OLB) -> 14 (ILB): OLB-enum players join the LB lists
kind->enum byte for the OLB kind           0x5101FF    enum 10 -> 11: an OLB-kind slot counts as LB
OLB-kind list pair (``FUN_000e7530``)      0x4F59A8    lists (15, 16) -> (17, 18): OLB-kind codes read the LB lists
HB-kind list pair                       0x4F5980    lists (1, 1) -> (1, 15): regular rank and independent power side
physical-list inverse for list 15       0x4F5A04    kind 15 -> 10: the freed OLB list now sorts HB side order
roster targets (``FUN_002bd410``)          0x521C68    OLB 3 / ILB 2 / DT 2 / DE 2 -> 0 / 5 / 4 / 4
roster maxima (``FUN_002bd400``)           0x521C20    OLB 5 / ILB 4 / DT 4 / DE 4 -> 0 / 7 / 6 / 6
OLB draft need weights (``FUN_0031dea0``)  0x532088    2.0 and the 7 round rows (0x5320CC + 68 n) -> -50: OLB sorts last (b780 hunt6)
enum abbreviation entry 11 (ILB)           0x4F26FC    -> the existing ``LB`` string at 0xE69C30 (entry 10 keeps ``OLB``)
long name (shrunk in place)                0xE69D68    ``Inside Linebacker`` -> ``Linebacker`` (0xE69D40 keeps ``Outside Linebacker``)
plural (shrunk in place)                   0xE69F10    ``Inside Linebackers`` -> ``Linebackers`` (0xE69EE8 keeps ``Outside Linebackers``)
HUD kind labels 14 / 15                    0xE6C2A0    ``ILB`` -> ``LB``; 0xE6C2A8 ``OLB`` -> ``LB``
franchise kind labels 14 / 15              0xE87EE0    ``ILB`` -> ``LB``; 0xE87EE8 ``OLB`` -> ``LB``
package legends                            0xE67820    ``|CIRCLE|SWAP ILB`` -> ``|CIRCLE|SWAP LB``; 0xE6779C ``|SQUARE|SWAP OLB`` -> ``|SQUARE|SWAP LB2``
package ``SWAP OLB`` (``FUN_00221f10``)    0x5102BC    OLB0<->OLB1 (0xC000BC3E) -> LB1<->LB2 (0xC00138BA)
depth-chart records (``0x5140D8`` table)   see below   pool fields only, the labels stay Phase 1's
=========================================  ==========  ======================================================

Depth-chart slot records (unit * retail stride 11 + slot;
``+0x40`` position enum, ``+0x44`` chain, see
``nfl2k5_modern_positions``): 4-3 SAM ``(10, 1) -> (11, 3)``, 4-3 WILL ``(10, 0) -> (11, 1)``, 3-4
right EDGE ``(10, 1) -> (16, 1)``, 3-4 left EDGE ``(10, 0) -> (16, 0)``, and the two 3-4 end records
become ``DE`` / LEFT|RIGHT DEFENSIVE END drawing ``(15, 1)`` and ``(15, 3)`` (the #2 and #3 interior
linemen; the nose keeps ``(15, 0)``).  ``chain = 3`` means "side chain, row 1" and only works with the
cave below; the other records (MIKE, NT, 3-4 MIKE/WILL, the 4-3 EDGE/DT slots) already point at the
right pool in retail and are asserted, never written.

Code, mandatory CPU lineup repair and two optional sites (both on by default):

* ``lineup_iterator`` replaces the complete 0xE8410..0xE878F next-candidate
  routine in place. It reconstructs the native ordered stream with stack-local
  physical-list and roster-index bitmaps. Rank-selected chains and the two
  mask/tier passes stay native; aliases cannot restart a pool. The caller gets
  NULL on exhaustion and can relax eligibility. No new cave or global state.
  Complete older pooled images report ``needs_fix`` and upgrade only this span
  plus its section digest. The fix is mandatory even with the two options below
  disabled or with the legacy retained-OLB filter policy. See sd/SD2_REPORT.md.

* ``linebacker_penalty_fix`` - one byte, ``FUN_0017a6d0`` at 0x17AA34: ``jne`` -> ``je``.  The
  out-of-position penalty switch handles the DL and DB kinds as "``je ok`` for every allowed enum,
  penalty otherwise" but the LB kinds as "``cmp esi,0xa; je ok; cmp esi,0xb; jne ok; penalty``",
  i.e. it penalises exactly the ILB enum in an LB slot and nobody else.  With the fix an LB slot
  accepts OLB and ILB and penalises everyone else like its siblings.  Under one pool every off-ball
  backer is enum 11, so this byte decides whether the whole corps loses 0.15 on twenty attributes.
  Unverified at runtime (needs a MLB's effective speed with the byte on/off).
* ``depth_chart_third_starter`` - the 29-byte cave of section 3.4.  ``FUN_00242ae0`` reads a record's
  ``+0x44`` as a boolean chain; the cave makes it ``chain = +0x44 & 1``, ``row += +0x44 >> 1`` so a tab
  can show a third starter from one pool (SAM = LB side row 1, the third 3-4 lineman = DT side row 1).
  The 13-byte scratch-clearing prologue at 0x242B07 becomes a ``jmp`` to the cave plus 8 ``nop``; the
  cave repeats the prologue, adds ``+0x44 >> 1`` to the row argument (``[esp+0x30]`` at that point,
  four pushes after the 0x1C frame), masks ``ebp`` to bit 0 and jumps back to 0x242B14.  The cave is
  hosted in the dead ``rand``-range helper at 0x2BA840 (21 code bytes + 11 ``nop``; no call, jump or
  pointer reference anywhere in the image, listed as dead in ``FRANCHISE_PROGRESSION_2026-09-03.md``).
  The swap ``FUN_00242ca0`` and bench move test ``+0x44`` as a boolean, so ``3`` still selects the
  side chain there. Tier 2 also introduces chain 2: it fixes those tests to use bit 0 and fixes
  the bench threshold to include the row shift. Getter callers pass the full selector to the
  cave. Without the cave the SAM record shows the WILL starter twice and the 3-4 tab shows
  the #2 interior lineman twice; the game still fields the right players (that is the playbooks' job).

Beta 65 creation and remaining consumers:
* CAP/MyPlayer/Edit Player callbacks 0x345560/0x345590 skip enum 10 and wrap
  through the sixteen live enums. Full 0x30-byte functions including padding
  are pattern-checked. With pools off these callbacks are untouched.
* CAP's complete 51-record template table is at 0x5561B8, stride 0x74. Live
  EDGE rows 48..50 merge DE/OLB ratings; retired OLB label slots host their
  Power/Speed/Balanced EDGE names. LB rows 33..35 keep native ratings.
* Trade-needs' separate {label,enum} list at 0x557EC8 is compacted at
  0x557ED8; the native modal returns the stored enum, not a display ordinal.
* CAP, trade-needs and depth long names use Linebacker; 3-4 interior tabs
  drawing from enum 15 say DT. EDGE rename owns CAP's seventh name consumer.

Team ratings, the sim's unit strengths and the depth-chart row counts (2026-09-03 night, after the owner's
playtest: "defense is 19, overall 60, offense 80 for the Falcons, and most teams are similar"):

* The team OFFENSE / DEFENSE / OVERALL bars (team select ``FUN_0031f1d0`` -> ``FUN_000c4830`` /
  ``FUN_000c4860`` / ``FUN_000c48a0``, also the franchise sim ``FUN_001061f0``, the trade/strength
  helper ``FUN_00058330`` and the in-game ``FUN_001cf370``) are weighted averages over 20-byte
  ``.rdata`` entries ``{u16 weight, u8 starters, s8 position, getter, bench weight, lo, hi}``: for each
  entry ``FUN_000c4400`` averages the getter over every roster player at that position (starters
  weighted 1.0, the rest by the bench weight) and an entry whose position has no players contributes
  ZERO while its weight stays in the denominator.  The retired OLB enum carries 25/185 of the defense-A
  and 55/225 of the defense-B weight, so every one-pool team lost 60-75 defense points (emulated:
  Falcons 85.2 -> 19.4, exactly the owner's screen).  Fix (data): every OLB entry of the six defensive
  tables (``0x4F16A0`` defense A, ``0x4F17E0`` defense B, ``0x4F1208`` coverage, ``0x4F1388`` front vs
  run, ``0x4F1468`` run support, ``0x4F14D0`` front vs pass) now reads the LB pool (position 11) and
  every LB entry counts three starters (``starters`` 2 = rank/side < 2 = MIKE, WILL, SAM), the two
  jump-table bytes of ``FUN_000c40f0`` at 0xC4138 make LB and DT two-chain positions in both schemes
  (the one-pool depth chart uses both chains for both), and the sim's defensive consistency list
  ``0x4F1058`` (``FUN_000c4680``) reads LB #1/#2/#3 instead of OLB #1/#2 + ILB #2.  Emulated on the
  reclassified rosters: 32 teams within +4.3/-3.3 defense and +-2.5 overall of retail (retail was
  +-0.0 for the BASIC disc, which keeps the four enums).
* Depth-chart row counts: the tab init at 0x243D20 sizes a slot's list with ``FUN_000c3cb0(team,
  position)``; with the third-starter cave shifting every requested row by ``chain >> 1`` the last row
  of the SAM / third-lineman column asks for a row past the pool and renders as a blank player.  The
  count code at 0x243D50..0x243E0E is rewritten in place (same KR/PR sum, minus ``chain >> 1`` for the
  shifted records) when ``depth_chart_third_starter`` is on.
* Roster / draft / free-agency position filters: the thirteen ``Inside Linebackers`` ``.string_``
  copies read ``Linebackers``.  The ``Outside Linebackers`` pages retain their retail identity; row membership is conditional, see
  "One LB row" below.

One LB row (r64, updated beta 65; EXPERIMENTAL / UNWITNESSED)
-------------------------------------------------------
Fifteen page-descriptor families serve SIXTEEN position selectors: Player Trade and Trading Block
share their pages. The old investigation mistook each page's name field (+8) for an array record.
Those descriptors are not moved. Each sheet instead owns a NULL-terminated table of four-byte page
pointers at sheet+0xF4. ``FILTER_TABLES`` pins every complete table, including its terminator.
``FUN_00170910`` counts to NULL; ``FUN_00174cb0/00174ce0`` move by four and wrap at NULL;
``FUN_00174d30`` selects by ordinal. ``FUN_00174140`` binds the selected page's enum at +0x20
and calls its original count/getter pair. No visibility flag is consulted by these readers.

By default (``roster_has_olb=False``), remove exactly the OLB page pointer, shift the
remaining pointers left four bytes, and leave two NULL words in the original span. Keep all other
rows, including empty Fullbacks, All Positions, Scouting Targets, Targets and Picks. Absolute page
references and callback arguments keep their addresses. Pro Bowl ordering composes in either order.

The native count AND getter callbacks match enum 10 separately from enum 11. Therefore a custom
roster with enum-10 players uses ``roster_has_olb=True``: retain or restore the OLB row on all screens,
where those players remain selectable. This is an explicit legacy compatibility profile, not the default picker.
Beta 65 defaults to the EDGE-only profile; the build must still reclassify all
selectable roster sources. The existing build scanner is
``tools.nfl2k5_roster_reclassify.olb_filter_policy`` after all ROST writers: all 76 resources, every
primary player (including free agents/prospects), plus team-owned secondary players. Unowned
secondary generation templates are excluded. This certifies disc rosters, not external saves loaded
later; builds intended for those saves must retain the row. The gameplay/depth/rating merge remains
unchanged. ``None`` preserves the installed policy on replay; identical requests make zero edits.

See ``ASTRA_OLB_ROW_REPORT.md`` and the bounded native fixture for the reader/reference census,
custom-roster proof, exact write receipts and remaining in-game witness work.

Not written here: the draft-value table of the draft-AI cave (``VALUE[OLB]``).  After the ROST pass no
stock player carries enum 10 and the class generator conserves positions, so the draft scorer never
sees an OLB prospect and the row is moot; leaving it keeps ``nfl2k5_draft_ai.status()`` truthful.

Composition: ``apply`` requires ``nfl2k5_modern_positions.status(payload) == "applied"`` (the labels
this rewires) and accepts the two 3-4 end records in their retail, EDGE-renamed or Phase-1
``three_four_line`` text.  ``nfl2k5_modern_positions`` recognises both pool profiles and
``nfl2k5_edge_rename`` accepts the ``DE`` text on those two records, so every module's ``status`` reads
"applied" on the finished executable. Record planning/assertions and ``tab_init_bytes(stride)``
use retail stride 11 and the active table base, including SPECIAL's thirteen rows.
``.text``, ``.rdata`` and ``.string_`` digests
are recomputed. Direct repeated apply is byte-identical; mixed or foreign site patterns refuse before mutation.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import struct
from typing import Mapping, Sequence
from pathlib import Path

from .nfl2k5_bump_strength import _sections, _section_for_offset, section_digest
from .nfl2k5_draft_ai import _Asm
from . import nfl2k5_modern_positions as modern
from . import nfl2k5_lineup_iterator as lineup

IMAGE_BASE = 0x10000

POSITIONS = ("QB", "K", "P", "WR", "CB", "FS", "SS", "HB", "FB", "TE", "OLB", "ILB", "C", "G", "T", "DT", "DE")
ENUM_OLB, ENUM_ILB, ENUM_DT, ENUM_DE = 10, 11, 15, 16
KIND_DE, KIND_DT, KIND_ILB, KIND_OLB = 12, 13, 14, 15
LB_LIST_PAIR = (17, 18)          # the ILB kind's two on-field lists (rank order, side order)
HB_LIST_PAIR = (1, 15)           # regular HB order and an independent power order
PHYSICAL_TO_KIND_VA = 0x004F59C8

# ---------------------------------------------------------------------------------------------
# .rdata tables
ENUM_TO_KIND_VA = 0x00510208      # 17 dwords, FUN_00221ee0
KIND_TO_ENUM_VA = 0x005101F0      # 19 bytes, FUN_00221ed0
KIND_LIST_PAIRS_VA = 0x004F5930   # 19 x (first list, second list) dwords, FUN_000e7530
ROSTER_TARGETS_VA = 0x00521C68    # 17 dwords, FUN_002bd410
ROSTER_MAXIMA_VA = 0x00521C20     # 17 dwords, FUN_002bd400
ABBREV_TABLE_VA = 0x004F26D0      # 17 string pointers, FUN_000e5f90
PACKAGES_VA = 0x0051029C          # 13 dwords, FUN_00221f10

RETAIL_ENUM_TO_KIND = (0, 2, 1, 9, 18, 16, 17, 10, 11, 8, 15, 14, 6, 7, 5, 13, 12)
RETAIL_KIND_TO_ENUM = bytes.fromhex("00020100030e0c0d09030708100f0b0a050604")
RETAIL_TARGETS = (2, 1, 1, 5, 5, 1, 1, 2, 1, 2, 3, 2, 2, 3, 3, 2, 2)
RETAIL_MAXIMA = (4, 1, 1, 7, 7, 3, 3, 4, 3, 4, 5, 4, 3, 4, 4, 4, 4)
NEW_TARGETS_BY_ENUM = {ENUM_OLB: 0, ENUM_ILB: 5, ENUM_DT: 4, ENUM_DE: 4}
NEW_MAXIMA_BY_ENUM = {ENUM_OLB: 0, ENUM_ILB: 7, ENUM_DT: 6, ENUM_DE: 6}

STRING_LB_VA = 0x00E69C30         # the retail "LB" string (the 16-way group table already uses it)
STRING_OLB_VA = 0x00E69C54
STRING_ILB_VA = 0x00E69C5C

RETAIL_PACKAGE_SWAP_OLB = 0xC000BC3E      # code OLB0 (0x0F) <-> alt OLB1 (0x2F), low bits 2, flags 0xC0000000
NEW_PACKAGE_SWAP_OLB = 0xC00138BA         # code LB1 (0x2E) <-> alt LB2 (0x4E)
PACKAGE_SWAP_OLB_VA = PACKAGES_VA + 8 * 4


def package_word(code: int, alt: int, low: int = 2, flags: int = 0xC0000000) -> int:
    return flags | (alt << 10) | (code << 2) | low


# ---------------------------------------------------------------------------------------------
# .string_ slots (UTF-16, NUL-terminated, 4-byte aligned; shrink in place only)
STRING_SITES: tuple[tuple[str, int, int, str, str], ...] = (
    ("long_ilb", 0x00E69D68, 36, "Inside Linebacker", "Linebacker"),
    ("plural_ilb", 0x00E69F10, 40, "Inside Linebackers", "Linebackers"),
    ("hud_ilb", 0x00E6C2A0, 8, "ILB", "LB"),
    ("hud_olb", 0x00E6C2A8, 8, "OLB", "LB"),
    ("franchise_ilb", 0x00E87EE0, 8, "ILB", "LB"),
    ("franchise_olb", 0x00E87EE8, 8, "OLB", "LB"),
    ("legend_swap_ilb", 0x00E67820, 36, "|CIRCLE|SWAP ILB", "|CIRCLE|SWAP LB"),
    ("legend_swap_olb", 0x00E6779C, 36, "|SQUARE|SWAP OLB", "|SQUARE|SWAP LB2"),
    ("create_player_lb", 0x00EABCFC, 36, "Inside Linebacker", "Linebacker"),
    ("trade_need_lb", 0x00EAD468, 36, "Inside Linebacker", "Linebacker"),
    ("depth_long_lb", 0x00E83CAC, 36, "Inside Linebacker", "Linebacker"),
    # Reuse the retired OLB template label slots; the live EDGE records below
    # now point here. DT keeps its separate Run Stop/Pass Rush/Balanced DL text.
    ("template_power_edge", 0x00EAC6E4, 28, "Run Stop OLB", "Power EDGE"),
    ("template_speed_edge", 0x00EAC700, 28, "Coverage OLB", "Speed EDGE"),
    ("template_balanced_edge", 0x00EAC71C, 28, "Balanced OLB", "Balanced EDGE"),
    ("template_run_stop_lb", 0x00EAC738, 28, "Run Stop ILB", "Run Stop LB"),
    ("template_coverage_lb", 0x00EAC754, 28, "Coverage ILB", "Coverage LB"),
    ("template_balanced_lb", 0x00EAC770, 28, "Balanced ILB", "Balanced LB"),
)

# The retired enum 10 keeps its retail name everywhere the game prints a roster position, so no
# screen shows two rows called "Linebackers" (see "One LB row" in the module docstring).  These are
# the sites this patch deliberately does NOT write; they are listed so the choice is greppable and
# so ``retail_olb_identity`` can assert it on a patched image.
# (label, VA, byte length, retail text or pointer target)
RETAINED_OLB_IDENTITY: tuple[tuple[str, int, int, object], ...] = (
    ("abbrev_enum_olb", ABBREV_TABLE_VA + 4 * ENUM_OLB, 4, STRING_OLB_VA),   # 0x4F26F8 -> "OLB" 0xE69C54
    ("long_olb", 0x00E69D40, 40, "Outside Linebacker"),
    ("plural_olb", 0x00E69EE8, 40, "Outside Linebackers"),
)

# ---------------------------------------------------------------------------------------------
# depth-chart records: (label, unit, slot, retail (position, chain), new (position, chain))
POOL_RECORDS: tuple[tuple[str, int, int, tuple[int, int], tuple[int, int]], ...] = (
    ("43_sam", modern.UNIT_43, 4, (ENUM_OLB, 1), (ENUM_ILB, 3)),
    ("43_will", modern.UNIT_43, 6, (ENUM_OLB, 0), (ENUM_ILB, 1)),
    ("34_edge_right", modern.UNIT_34, 5, (ENUM_OLB, 1), (ENUM_DE, 1)),
    ("34_edge_left", modern.UNIT_34, 6, (ENUM_OLB, 0), (ENUM_DE, 0)),
    ("34_de_left", modern.UNIT_34, 0, (ENUM_DE, 0), (ENUM_DT, 1)),
    ("34_de_right", modern.UNIT_34, 2, (ENUM_DE, 1), (ENUM_DT, 3)),
)
# the two 3-4 end records also get their text: accepted "before" texts and the new text
END_RECORD_TEXT: Mapping[str, tuple[tuple[tuple[str, str], ...], tuple[str, str]]] = {
    "34_de_left": ((("LDE", "LEFT DEF END"), ("EDGE", "LEFT EDGE RUSHER"), ("DE", "LEFT DEFENSIVE END")),
                   ("DT", "LEFT DEFENSIVE TACKLE")),
    "34_de_right": ((("RDE", "RIGHT DEF TACKLE"), ("EDGE", "RIGHT EDGE RUSHER"), ("DE", "RIGHT DEFENSIVE END")),
                    ("DT", "RIGHT DEFENSIVE TACKLE")),
}
# records that must already point at the right pool (asserted, never written)
ASSERTED_RECORDS: tuple[tuple[str, int, int, tuple[int, int]], ...] = (
    ("43_edge_left", modern.UNIT_43, 0, (ENUM_DE, 0)),
    ("43_dt_left", modern.UNIT_43, 1, (ENUM_DT, 0)),
    ("43_dt_right", modern.UNIT_43, 2, (ENUM_DT, 1)),
    ("43_edge_right", modern.UNIT_43, 3, (ENUM_DE, 1)),
    ("43_mike", modern.UNIT_43, 5, (ENUM_ILB, 0)),
    ("34_nt", modern.UNIT_34, 1, (ENUM_DT, 0)),
    ("34_will", modern.UNIT_34, 3, (ENUM_ILB, 1)),
    ("34_mike", modern.UNIT_34, 4, (ENUM_ILB, 0)),
)

# ---------------------------------------------------------------------------------------------
# code sites
PENALTY_JNE_VA = 0x0017AA34               # FUN_0017a6d0: cmp esi,0xb ; jne end  ->  je end
RETAIL_PENALTY_BYTES = bytes.fromhex("7559")
FIXED_PENALTY_BYTES = bytes.fromhex("7459")

ROW_LOOKUP_SITE_VA = 0x00242B07           # FUN_00242ae0: xor eax,eax; mov ecx,7; lea edi,[esp+0x10]; rep stosd
ROW_LOOKUP_RESUME_VA = 0x00242B14         # movzx edi, byte [edx+0x11c]
RETAIL_ROW_LOOKUP_PROLOGUE = bytes.fromhex("33c0b9070000008d7c2410f3ab")
CAVE_VA = 0x002BA840                      # dead rand-range helper (no callers), 21 bytes + 11 nop
RETAIL_CAVE_HELPER = bytes.fromhex("568bf0e878e3d8ff2bf74633d2f7f65e8bc203c7c3") + b"\x90" * 11
CAVE_SIZE = 29


# ---------------------------------------------------------------------------------------------
# team-rating tables (.rdata; 20-byte entries {u16 weight, u8 starters, s8 position, getter, bench, lo, hi})
RATING_ENTRY = 20
RATING_TABLES: Mapping[str, tuple[int, int, str]] = {
    # name: (VA, entry count, retail bytes)
    "defense_a": (0x004F16A0, 16, "2800011040380c00cdcc4c3ecdcccc3d295c4f3f1400010f40380c00cdcc4c3ecdcccc3df6285c3f0500010b40380c009a99193ecdcccc3dae47613f0a00010a40380c009a99193ecdcccc3d3d0a573f0500010540380c009a99193ecdcccc3dd7a3303f0500010640380c009a99193ecdcccc3d3333333f1400010490380c00cdcc4c3ecdcccc3db81e453f0a00010590380c009a99193ecdcccc3d5c8f423f0a00010690380c009a99193ecdcccc3d713d4a3f0500010a90380c009a99193ecdcccc3d14ae473f0500010b90380c009a99193ecdcccc3d713d4a3f0a00010450380c00cdcc4c3ecdcccc3d0000403f0a00010550380c009a99193ecdcccc3da4703d3f0a00010650380c009a99193ecdcccc3d14ae473f0a00010a50380c009a99193ecdcccc3d14ae473f0a00010b50380c009a99193ecdcccc3d14ae473f"),
    "defense_b": (0x004F17E0, 9, "3200011030380c00cdcc4c3ecdcccc3d3333333f2800010f30380c00cdcc4c3ecdcccc3d14ae473f0f00010b30380c009a99193ecdcccc3dae47613f1400010a30380c009a99193ecdcccc3d295c4f3f1e00010bb0390c009a99193ecdcccc3d6666663f2300010ab0390c009a99193ecdcccc3d0ad7633f0a000105b0390c009a99193ecdcccc3d1f852b3f14000106b0390c009a99193ecdcccc3db81e453f05000104b0390c00cdcc4c3e000000006666263f"),
    "coverage": (0x004F1208, 10, "1400010490380c00cdcc4c3ecdcccc3db81e453f0a00010590380c009a99193ecdcccc3d5c8f423f0a00010690380c009a99193ecdcccc3d713d4a3f0500010a90380c009a99193ecdcccc3d14ae473f0500010b90380c009a99193ecdcccc3d713d4a3f0a00010450380c00cdcc4c3ecdcccc3d0000403f0a00010550380c009a99193ecdcccc3da4703d3f0a00010650380c009a99193ecdcccc3d14ae473f0a00010a50380c009a99193ecdcccc3d14ae473f0a00010b50380c009a99193ecdcccc3d14ae473f"),
    "front_run": (0x004F1388, 6, "3c00011040380c00cdcc4c3ecdcccc3d295c4f3f1e00010f40380c00cdcc4c3ecdcccc3df6285c3f0a00010b40380c009a99193ecdcccc3dae47613f1400010a40380c009a99193ecdcccc3d3d0a573f0500010540380c009a99193ecdcccc3dd7a3303f0a00010640380c009a99193ecdcccc3d3333333f"),
    "run_support": (0x004F1468, 5, "1e00010bb0390c009a99193ecdcccc3d6666663f2300010ab0390c009a99193ecdcccc3d0ad7633f0a000105b0390c009a99193ecdcccc3d1f852b3f14000106b0390c009a99193ecdcccc3db81e453f05000104b0390c00cdcc4c3e000000006666263f"),
    "front_pass": (0x004F14D0, 4, "3200011030380c00cdcc4c3ecdcccc3d3333333f2800010f30380c00cdcc4c3ecdcccc3d14ae473f0f00010b30380c009a99193ecdcccc3dae47613f1400010a30380c009a99193ecdcccc3d295c4f3f"),
}
LB_STARTERS = 2                    # starters byte: rank/side < 2 -> three LB starters (MIKE, WILL, SAM)
CHAIN_INDEX_VA = 0x000C4138        # FUN_000c40f0 jump-table index bytes, one per position 0..15
RETAIL_CHAIN_INDEX = bytes.fromhex("00000003030000000003030100030302")
CHAIN_TWO_SIDED = 3                # index of the "return 0" arm: the position has a left/right (side) chain
CONSISTENCY_DEF_VA = 0x004F1058    # FUN_000c4680: 11 x (position, nth) for the sim's defensive consistency
RETAIL_CONSISTENCY_DEF = bytes.fromhex("0400000000000000040000000100000005000000000000000600000000000000100000000000000010000000010000000f000000000000000f000000010000000a000000000000000a000000010000000b00000001000000")
NEW_CONSISTENCY_DEF = RETAIL_CONSISTENCY_DEF[:64] + struct.pack("<6I", ENUM_ILB, 0, ENUM_ILB, 1, ENUM_ILB, 2)

# ---------------------------------------------------------------------------------------------
# depth-chart tab init (cb_00243d20): the row-count code, rewritten in place
TAB_INIT_VA = 0x00243D50
TAB_INIT_END_VA = 0x00243E0F       # retail tail: recompute the record pointer, jmp FUN_000f3670
RETAIL_TAB_INIT = bytes.fromhex(
    "a1b874c1006bc00b03c28d14c08b14d518415100568bf18b0db04051008bc22dfd000000c7058874c10001000000890d9474c1007415"
    "4874128b0d9c74c100e81cffe7ffa38474c100eb748b0d9c74c10057ba08000000e804ffe7ff8b0d9c74c100ba070000008bf8e8f2fe"
    "e7ff8b0d9c74c100ba0600000003f8e8e0fee7ff8b0d9c74c100ba0500000003f8e8cefee7ff8b0d9c74c100ba0400000003f8e8bcfe"
    "e7ff8b0d9c74c100ba0300000003f8e8aafee7ff03f8893d8474c1005f"
)
FN_COUNT_AT_POSITION = 0x000C3CB0  # fastcall(ecx=team, edx=position); preserves edx/edi
DC_UNIT_VA = 0x00C174B8
DC_SLOT_VA = 0x00C17478
DC_TEAM_VA = 0x00C1749C
DC_ROWS_VA = 0x00C17484
DC_PAGE_VA = 0x00C17488
DC_HEADER_VA = 0x00C17494
DC_HEADER_DEFAULT_VA = 0x005140B0
RECORD_POSITION_VA = 0x00514118    # 0x5140D8 + 0x40, indexed by (unit * 11 + slot) * 0x48
RECORD_CHAIN_VA = 0x0051411C

# ---------------------------------------------------------------------------------------------
# Legacy inspection addresses point eight bytes inside each page descriptor, at its name field.
# FILTER_ENUM_OFFSET is relative to that name field. The actual selector tables follow below.
# Page descriptors stay fixed; strings are renamed and OLB pointer membership is conditional.
FILTER_ILB_RECORDS = (0x5395E8, 0x53A2A8, 0x53B058, 0x53E008, 0x53FD18, 0x549998, 0x551078, 0x5528B0, 0x554700,
                      0x559578, 0x55F078, 0x570E50, 0x57FE90, 0x582778, 0x588178)
#: One per ILB record and always one stride ahead of it.  0x55EFB0 carries the retail typo
#: ``outside Linebackers`` (lower-case o) at 0xEAE8CC, which is why beta 58's exact-text sweep found
#: only fourteen.
FILTER_OLB_RECORDS = (0x539520, 0x53A1F8, 0x53AF90, 0x53DEF0, 0x53FBF0, 0x5498E8, 0x550F68, 0x552798, 0x5545E8,
                      0x559450, 0x55EFB0, 0x570D30, 0x57FD70, 0x582658, 0x588060)
FILTER_ILB_STRINGS = (0xEA4134, 0xEA4528, 0xEA4768, 0xEA9BA8, 0xEAB460, 0xEAB674, 0xEABA00, 0xEADA84, 0xEAE8F4,
                      0xEAF584, 0xEB3B04, 0xEB5860, 0xEBC000)
FILTER_OLB_STRINGS = (0xEA410C, 0xEA4500, 0xEA4740, 0xEA9B80, 0xEAB438, 0xEAB64C, 0xEAB9D8, 0xEADA5C, 0xEAE8CC,
                      0xEAF55C, 0xEB3ADC, 0xEB5838, 0xEBBFD8)
FILTER_STRING_SLOT = 40
FILTER_ENUM_OFFSET = 0x18
FILTER_OLB_RETAIL_TEXTS = ("Outside Linebackers", "outside Linebackers")


# A page is a descriptor, not an inline list entry. Its name is at +8,
# position binding at +0x18, enum at +0x20. The actual list has stride 4.
# (name, table VA, OLB name-field VA from the original investigation, page stride, retail pointers)
FILTER_TABLES = (
    ("combine", 0x53B514, 0x539520, 0xC8, (
        0x538A20, 0x538BB8, 0x538C80, 0x538D48, 0x538E10, 0x538ED8, 0x538FA0, 0x539068,
        0x539130, 0x5391F8, 0x5392C0, 0x539388, 0x539450, 0x539518, 0x5395E0, 0x5396A8,
        0x539838, 0x539770, 0x538AE8,
    )),
    ("rookie_report", 0x53B65C, 0x53A1F8, 0xB0, (
        0x539900, 0x5399B0, 0x539A60, 0x539B10, 0x539BC0, 0x539C70, 0x539D20, 0x539DD0,
        0x539E80, 0x539F30, 0x539FE0, 0x53A090, 0x53A140, 0x53A1F0, 0x53A2A0, 0x53A350,
        0x53A4B0, 0x53A400,
    )),
    ("rookie_report_scouted", 0x53B79C, 0x53AF90, 0xC8, (
        0x53A560, 0x53A628, 0x53A6F0, 0x53A7B8, 0x53A880, 0x53A948, 0x53AA10, 0x53AAD8,
        0x53ABA0, 0x53AC68, 0x53AD30, 0x53ADF8, 0x53AEC0, 0x53AF88, 0x53B050, 0x53B118,
        0x53B2A8, 0x53B1E0,
    )),
    ("free_agents", 0x53E7E4, 0x53DEF0, 0x118, (
        0x53E460, 0x53D1C8, 0x53D2E0, 0x53D3F8, 0x53D510, 0x53D628, 0x53D740, 0x53D858,
        0x53D970, 0x53DA88, 0x53DBA0, 0x53DCB8, 0x53DDD0, 0x53DEE8, 0x53E000, 0x53E118,
        0x53E348, 0x53E230, 0x53E578,
    )),
    ("contracts", 0x5403CC, 0x53FBF0, 0x128, (
        0x5401B0, 0x53EE08, 0x53EF30, 0x53F058, 0x53F180, 0x53F2A8, 0x53F3D0, 0x53F4F8,
        0x53F620, 0x53F998, 0x53FAC0, 0x53FBE8, 0x53FD10, 0x53FE38, 0x540088, 0x53FF60,
        0x53F748, 0x53F870,
    )),
    ("probowl_votes", 0x54A254, 0x5498E8, 0xB0, (
        0x549150, 0x549200, 0x5492B0, 0x549360, 0x549C50, 0x549410, 0x5494C0, 0x549570,
        0x549620, 0x5496D0, 0x549780, 0x549830, 0x5498E0, 0x549990, 0x549A40, 0x549BA0,
        0x549AF0,
    )),
    ("player_progress", 0x5515A4, 0x550F68, 0x110, (
        0x5502A0, 0x5503B0, 0x5504C0, 0x5505D0, 0x5506E0, 0x5507F0, 0x550900, 0x550A10,
        0x550D40, 0x550E50, 0x550F60, 0x551070, 0x551180, 0x5513A0, 0x551290, 0x550B20,
        0x550C30,
    )),
    ("opposition_study", 0x552F14, 0x552798, 0x118, (
        0x552D08, 0x551A70, 0x551B88, 0x551CA0, 0x551DB8, 0x551ED0, 0x551FE8, 0x552100,
        0x552218, 0x552560, 0x552678, 0x552790, 0x5528A8, 0x5529C0, 0x552BF0, 0x552AD8,
        0x552330, 0x552448,
    )),
    ("team_rosters", 0x554D64, 0x5545E8, 0x118, (
        0x5538C0, 0x5539D8, 0x553AF0, 0x553C08, 0x553D20, 0x553E38, 0x553F50, 0x554068,
        0x5543B0, 0x5544C8, 0x5545E0, 0x5546F8, 0x554810, 0x554A40, 0x554928, 0x554180,
        0x554298, 0x554B58,
    )),
    ("player_trade", 0x559B04, 0x559450, 0x128, (
        0x558668, 0x558790, 0x5588B8, 0x5589E0, 0x558B08, 0x558C30, 0x558D58, 0x558E80,
        0x5591F8, 0x559320, 0x559448, 0x559570, 0x559698, 0x5598E8, 0x5597C0, 0x558FA8,
        0x5590D0, 0x558468,
    )),
    ("trading_block", 0x559C44, 0x559450, 0x128, (
        0x558668, 0x558790, 0x5588B8, 0x5589E0, 0x558B08, 0x558C30, 0x558D58, 0x558E80,
        0x5591F8, 0x559320, 0x559448, 0x559570, 0x559698, 0x5598E8, 0x5597C0, 0x558FA8,
        0x5590D0, 0x558468,
    )),
    ("draft", 0x55FD94, 0x55EFB0, 0xC8, (
        0x55E648, 0x55E710, 0x55E7D8, 0x55E8A0, 0x55E968, 0x55EA30, 0x55EAF8, 0x55EBC0,
        0x55EC88, 0x55ED50, 0x55EE18, 0x55EEE0, 0x55EFA8, 0x55F070, 0x55F138, 0x55F2C8,
        0x55F200, 0x55F390,
    )),
    ("choose_players", 0x5714BC, 0x570D30, 0x120, (
        0x56FFA8, 0x5700C8, 0x5701E8, 0x570308, 0x570428, 0x570548, 0x570668, 0x570788,
        0x570AE8, 0x570C08, 0x570D28, 0x570E48, 0x570F68, 0x5711A8, 0x571088, 0x5708A8,
        0x5709C8,
    )),
    ("team_comparison", 0x5803FC, 0x57FD70, 0x120, (
        0x57EFE8, 0x57F108, 0x57F228, 0x57F348, 0x57F468, 0x57F588, 0x57F6A8, 0x57F7C8,
        0x57F8E8, 0x57FA08, 0x57FB28, 0x57FC48, 0x57FD68, 0x57FE88, 0x57FFA8, 0x5801E8,
        0x5800C8,
    )),
    ("team_needs", 0x582CE4, 0x582658, 0x120, (
        0x5818D0, 0x5819F0, 0x581B10, 0x581C30, 0x581D50, 0x581E70, 0x581F90, 0x5820B0,
        0x5821D0, 0x5822F0, 0x582410, 0x582530, 0x582650, 0x582770, 0x582890, 0x582AD0,
        0x5829B0,
    )),
    ("trade_compare", 0x5887DC, 0x588060, 0x118, (
        0x587338, 0x587450, 0x587568, 0x587680, 0x587798, 0x5878B0, 0x5879C8, 0x587AE0,
        0x587BF8, 0x587D10, 0x587E28, 0x587F40, 0x588058, 0x588170, 0x588288, 0x5884B8,
        0x5883A0,
    )),
)

# These readers are unchanged. Validate them before changing list lengths.
FILTER_READER_GUARDS = (
    (0x170910, 28, "d016608b0f21853ffe8cae4cfc11a2bc95568823bec616c785ff7fbe279e1a61"),
    (0x1706C0, 39, "efccab955de70de26dd4169c4cae7e5ff5a6af093131f2592568722f65820995"),
    (0x174CB0, 39, "61922060d457bca47a44dec77c04b2afb8f002323554b053bbb0a81e51844ec1"),
    (0x174CE0, 77, "8451853fedb454643d1d635f40ba22f4f3c9f99083b8db74f230c238d8b45f2e"),
    (0x174D30, 30, "c1a3bcadfb35e168dcda30b7296c4a5607589a74058bb4bb32897fc6ddae9c76"),
    (0x1749D0, 508, "448ccf679b1dc62bf5c2be2e5246b3376ba9f92190efc1056ae203e939e3f6b8"),
    (0x174140, 1402, "7893646a1e5c3ff0ecff2107a30bb7d2674a27084047faa9abd8152b02c901f8"),
    (0x1746C0, 129, "7295426523495e29edab46311869533855c4149606fab2efec12d37d39e84552"),
    (0x172930, 164, "b8d991896aabb70143b396ac73aa586f311fabd3c1fcd36eb665f3821878cebf"),
    (0x172680, 300, "d0acf62180e6e1f5961b58e699f00d058c9ff7c77007f6080939b965f12b90f2"),
    (0x16F620, 5, "6a76ff51a552d93c26f53951ddaaa59cd1fd45dfaeac07f35ba4b27a06395ee6"),
    (0x16F630, 68, "d22dade479c6ab0dfb4a9496bdd5812706ebefcc38a32149cc5018242a0d2e4d"),
)


class PositionPoolsError(ValueError):
    """The one-pool position patch cannot be applied to this executable."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PositionPoolsError(message)


def _rel32(target: int, next_ip: int) -> bytes:
    return struct.pack("<i", target - next_ip)


def cave_bytes() -> bytes:
    """The 29-byte cave: retail prologue, then ``row += chain >> 1; chain &= 1``, jump back."""

    code = bytearray(RETAIL_ROW_LOOKUP_PROLOGUE)
    code += bytes.fromhex("8bc5")            # mov eax, ebp          ; ebp = record +0x44
    code += bytes.fromhex("d1e8")            # shr eax, 1
    code += bytes.fromhex("01442430")        # add [esp+0x30], eax   ; the row argument
    code += bytes.fromhex("83e501")          # and ebp, 1            ; the chain proper
    code += b"\xe9" + _rel32(ROW_LOOKUP_RESUME_VA, CAVE_VA + len(code) + 5)
    _require(len(code) == CAVE_SIZE, f"cave is {len(code)} bytes, not {CAVE_SIZE}")
    return bytes(code)


def row_lookup_hook_bytes() -> bytes:
    hook = b"\xe9" + _rel32(CAVE_VA, ROW_LOOKUP_SITE_VA + 5)
    return hook + b"\x90" * (len(RETAIL_ROW_LOOKUP_PROLOGUE) - len(hook))


def rating_table_edit(name: str) -> tuple[int, bytes, bytes]:
    """(VA, retail bytes, patched bytes) of one team-rating table: OLB entries -> the LB pool,
    every LB entry counts three starters; nothing else in the table moves."""

    va, count, retail_hex = RATING_TABLES[name]
    retail = bytes.fromhex(retail_hex)
    _require(len(retail) == count * RATING_ENTRY, f"{name}: retail transcript is {len(retail)} bytes")
    out = bytearray(retail)
    for i in range(count):
        pos = struct.unpack_from("<b", retail, i * RATING_ENTRY + 3)[0]
        if pos in (ENUM_OLB, ENUM_ILB):
            out[i * RATING_ENTRY + 2] = LB_STARTERS
            out[i * RATING_ENTRY + 3] = ENUM_ILB
    return va, retail, bytes(out)


def rating_table_rows(payload: bytes, name: str) -> list[dict[str, object]]:
    """Decode a rating table as the game reads it (for receipts, tests and the report)."""

    va, count, _ = RATING_TABLES[name]
    off = _offset(payload, va)
    rows = []
    for i in range(count):
        e = off + i * RATING_ENTRY
        weight, starters, pos = struct.unpack_from("<HBb", payload, e)
        getter, bench, lo, hi = struct.unpack_from("<Ifff", payload, e + 4)
        rows.append({"weight": weight, "starters": starters, "position": POSITIONS[pos] if 0 <= pos < 17 else pos,
                     "getter": f"0x{getter:x}", "bench": round(bench, 3), "lo": round(lo, 3), "hi": round(hi, 3)})
    return rows


def chain_index_bytes() -> bytes:
    out = bytearray(RETAIL_CHAIN_INDEX)
    out[ENUM_ILB] = CHAIN_TWO_SIDED
    out[ENUM_DT] = CHAIN_TWO_SIDED
    return bytes(out)


def tab_init_bytes(slots_per_unit: int = modern.SLOTS_PER_UNIT,
                   table_va: int = modern.SLOT_TABLE_VA) -> bytes:
    """The rewritten row-count code of the depth-chart tab init (0x243D50..0x243E0E, 191 bytes):
    same globals, same KR/PR sum over FB HB SS FS CB WR, and ``rows -= record.chain >> 1`` so a
    record that the third-starter cave shifts by one row lists one row fewer (no blank player at
    the bottom).  Falls through into the retail tail at 0x243E0F with esi pushed as retail does."""

    _require(slots_per_unit == modern.SLOTS_PER_UNIT, "unknown slot stride")
    _require(table_va in (modern.SLOT_TABLE_VA, modern.SPECIAL_TABLE_VA), "unknown slot table")
    a = _Asm(TAB_INIT_VA)
    imm = lambda va: struct.pack("<I", va).hex()  # noqa: E731
    a.b("a1" + imm(DC_UNIT_VA))                     # mov eax,[unit]
    a.b(bytes((0x6B, 0xC0, slots_per_unit)).hex())    # imul eax,eax,unit stride
    a.b("03c2")                                     # add eax,edx           ; edx = [slot] (loaded at 0x243D20)
    a.b("8d14c0")                                   # lea edx,[eax+eax*8]   ; record index * 9 (* 8 below = 0x48)
    a.b("56")                                       # push esi
    a.b("57")                                       # push edi
    a.b("8bf1")                                     # mov esi,ecx           ; this (the retail tail wants it)
    a.b("8b3cd5" + imm(table_va + 0x44))            # mov edi,[edx*8+chain]
    a.b("8b14d5" + imm(table_va + 0x40))            # mov edx,[edx*8+position]
    a.b("8b0d" + imm(DC_HEADER_DEFAULT_VA))         # mov ecx,[0x5140b0]
    a.b("c705" + imm(DC_PAGE_VA) + "01000000")      # mov dword [page],1
    a.b("890d" + imm(DC_HEADER_VA))                 # mov [header],ecx
    a.b("d1ef")                                     # shr edi,1             ; rows the cave shifts by
    a.b("8d8203ffffff")                             # lea eax,[edx-0xfd]
    a.b("83f801")                                   # cmp eax,1
    a.j8("77", "normal")                            # ja normal             ; not KR (0xfe) / PR (0xfd)
    a.b("ba08000000")                               # mov edx,8             ; FB HB SS FS CB WR = 8..3
    a.b("33ff")                                     # xor edi,edi
    a.label("returners")
    a.b("8b0d" + imm(DC_TEAM_VA))                   # mov ecx,[team]
    a.call(FN_COUNT_AT_POSITION)                    # eax = count at edx (edx, edi preserved)
    a.b("03f8")                                     # add edi,eax
    a.b("4a")                                       # dec edx
    a.b("83fa03")                                   # cmp edx,3
    a.j8("7d", "returners")                         # jge returners
    a.b("8bc7")                                     # mov eax,edi
    a.j8("eb", "store")                             # jmp store
    a.label("normal")
    a.b("8b0d" + imm(DC_TEAM_VA))                   # mov ecx,[team]
    a.call(FN_COUNT_AT_POSITION)                    # eax = count at the record's position
    a.b("2bc7")                                     # sub eax,edi
    a.j8("79", "store")                             # jns store
    a.b("33c0")                                     # xor eax,eax
    a.label("store")
    a.b("a3" + imm(DC_ROWS_VA))                     # mov [rows],eax
    a.b("5f")                                       # pop edi
    a.jmp_abs(TAB_INIT_END_VA)                      # jmp the retail tail (pops esi, jmp FUN_000f3670)
    code = a.assemble()
    size = TAB_INIT_END_VA - TAB_INIT_VA
    _require(len(code) <= size, f"tab init rewrite is {len(code)} bytes, over {size}")
    return code + b"\xcc" * (size - len(code))


def _utf16(text: str, slot: int) -> bytes:
    raw = text.encode("utf-16le") + b"\0\0"
    _require(len(raw) <= slot, f"{text!r} does not fit a {slot}-byte slot")
    return raw + b"\0" * (slot - len(raw))


def _header_size(payload: bytes) -> int:
    return struct.unpack_from("<I", payload, 0x108)[0]


def _offset(payload: bytes, va: int) -> int:
    if IMAGE_BASE <= va < IMAGE_BASE + _header_size(payload):
        return va - IMAGE_BASE
    for section in _sections(payload):
        if section.virtual_address <= va < section.virtual_address + section.raw_size:
            return section.raw_offset + (va - section.virtual_address)
    raise PositionPoolsError(f"VA 0x{va:x} is in no section")


def new_targets() -> tuple[int, ...]:
    return tuple(NEW_TARGETS_BY_ENUM.get(i, v) for i, v in enumerate(RETAIL_TARGETS))


def new_maxima() -> tuple[int, ...]:
    return tuple(NEW_MAXIMA_BY_ENUM.get(i, v) for i, v in enumerate(RETAIL_MAXIMA))


@dataclass(frozen=True)
class Site:
    label: str
    va: int
    befores: tuple[bytes, ...]
    after: bytes
    group: str          # "data", "records", "penalty", "cave"

    @property
    def size(self) -> int:
        return len(self.after)


# b780 hunt6 (fix wave Q36): FUN_0031dea0, the draft need behind every CPU pick, the human auto-pick and the draft AI's
# need order, scores a position (target + per-round weight - count) * (100 - its average overall), or for the first
# round's top picks the weight alone. The pools set OLB's target and maximum to 0 and draft no OLB, but OLB kept
# its retail weights (2.0 in round 1), so with no OLB on the roster it topped the need order in rounds 1, 2 and 4 and
# sat mid-order in rounds 3, 5 and 7, a one-rank gap the draft AI's need tilt reads. Its weight is now -50 in all
# eight rows, so OLB always sorts last (about -5,000 against real needs within +-1,300) and the 16 real positions
# keep ranks 0 to 15.
DRAFT_NEED_FIRST_PICKS_VA = 0x00532060    # 17 floats: round 1, picks before the sixth
DRAFT_NEED_ROUNDS_VA = 0x005320A4         # 7 x 17 floats, one row per round
RETAIL_OLB_NEED = (2.0, 2.0, 0.8, 0.1, 1.5, 0.1, -1.1, 0.4)   # first picks, then rounds 1..7 (exact as floats)
OLB_NEED = -50.0


def draft_need_sites() -> tuple[Site, ...]:
    """The eight OLB weights of the draft need tables (group "draft_need")."""
    vas = [DRAFT_NEED_FIRST_PICKS_VA + 4 * ENUM_OLB] + [DRAFT_NEED_ROUNDS_VA + 68 * r + 4 * ENUM_OLB for r in range(7)]
    labels = ["draft_need_first_picks_olb"] + [f"draft_need_round{r + 1}_olb" for r in range(7)]
    return tuple(Site(label, va, (struct.pack("<f", old),), struct.pack("<f", OLB_NEED), "draft_need")
                 for label, va, old in zip(labels, vas, RETAIL_OLB_NEED))


def draft_need_status(payload: bytes) -> str:
    """``retail`` | ``applied`` | ``foreign`` for the eight OLB draft need weights (a partial set is foreign), or
    ``absent`` for an image without the tables (unmapped or all zero: the synthetic test fixtures), which is left alone."""
    sites = draft_need_sites()
    try:
        raws = [payload[_offset(payload, site.va): _offset(payload, site.va) + site.size] for site in sites]
    except (PositionPoolsError, ValueError, struct.error):
        return "absent"
    if all(raw == bytes(len(raw)) for raw in raws):
        return "absent"
    states = {"applied" if raw == site.after else "retail" if raw in site.befores else "foreign"
              for raw, site in zip(raws, sites)}
    return states.pop() if len(states) == 1 else "foreign"


CREATE_POSITION_NEXT_VA = 0x345560
CREATE_POSITION_PREVIOUS_VA = 0x345590
CREATE_POSITION_TABLE_VA = 0x555AE0
CREATE_POSITION_PROLOGUE = bytes.fromhex("8b0d148bcb00c7052088cb0001000000")
RETAIL_CREATE_NEXT = CREATE_POSITION_PROLOGUE + bytes.fromhex("8a41353c107205c6413500c3fec0884135c3") + b"\x90" * 14
RETAIL_CREATE_PREVIOUS = CREATE_POSITION_PROLOGUE + bytes.fromhex("8a413584c07705c6413510c3fec8884135c3") + b"\x90" * 14


def create_position_cycle_bytes(forward: bool) -> bytes:
    """Native CAP callbacks, in place: skip enum 10 in both directions.

    Both original functions own 0x30 bytes including their alignment tail.
    No branch leaves that span, no new cave/data is needed, and the dirty
    flag and record pointer ABI stay intact. MyCareer uses these callbacks.
    """
    body = ("8a4135 fec0 3c0a 7502 fec0 3c10 7602 30c0 884135 c3" if forward else
            "8a4135 fec8 3c0a 7502 fec8 3c10 7602 b010 884135 c3")
    return (CREATE_POSITION_PROLOGUE + bytes.fromhex(body)).ljust(0x30, b"\x90")


def creation_sites() -> list[Site]:
    """Pattern-checked CAP cycles, EDGE templates, and trade-needs picker."""
    from . import nfl2k5_roster_records as rr
    sites = [Site("create_position_next", CREATE_POSITION_NEXT_VA,
                  (RETAIL_CREATE_NEXT,), create_position_cycle_bytes(True), "creation"),
             Site("create_position_previous", CREATE_POSITION_PREVIOUS_VA,
                  (RETAIL_CREATE_PREVIOUS,), create_position_cycle_bytes(False), "creation")]
    retail, pooled = rr.create_player_templates(), rr.create_player_templates("one_pool")
    for variant, (old_label, new_label) in enumerate(zip(
            (0xEAC7E8, 0xEAC800, 0xEAC81C), (0xEAC6E4, 0xEAC700, 0xEAC71C))):
        index = 48 + variant
        sites.append(Site(f"edge_template_{variant}", rr.CREATE_PLAYER_TEMPLATES_RDATA + index * 0x74,
                          (struct.pack("<I28i", old_label, *retail[index].slots),),
                          struct.pack("<I28i", new_label, *pooled[index].slots), "templates"))
    # The native modal menu is {label, return-value} pairs terminated by
    # {0,0}; return values are enums, not row indices (0x348E2E..0x348E5A).
    # Preserve every other pair and both terminator words inside the span.
    pairs = ((0xEAD440, 10), (0xEAD468, 11), (0xEAD48C, 4), (0xEAD4A4, 6),
             (0xEAD4C0, 5), (0xEAD4D8, 1), (0xEAD4E8, 2), (0, 0))
    pack = lambda rows: b"".join(struct.pack("<II", *row) for row in rows)
    sites.append(Site("trade_need_positions", 0x557ED8, (pack(pairs),),
                      pack((*pairs[1:], (0, 0))), "creation"))
    return sites


def filter_list_sites(*, probowl_ordered: bool = False) -> list[Site]:
    """Complete pointer tables, including both the new and original terminator.

    The Pro Bowl ordering owner can run before or after pools. Both owners
    preserve the other's decision, with only four exact table shapes accepted.
    """
    from . import nfl2k5_probowl_order as probowl
    sites = []
    for name, va, olb, _stride, pages in FILTER_TABLES:
        if name == "probowl_votes" and probowl_ordered:
            pages = probowl.PATCHED_TABS
        before = struct.pack("<" + "I" * (len(pages) + 1), *pages, 0)
        kept = tuple(p for p in pages if p != olb - 8)
        _require(len(kept) == len(pages) - 1, f"{name}: expected exactly one OLB page")
        after = struct.pack("<" + "I" * (len(pages) + 1), *kept, 0, 0)
        sites.append(Site(f"position_filter_{name}", va, (before,), after, "filter_lists"))
    return sites


def _probowl_ordered(payload: bytes) -> bool:
    from . import nfl2k5_probowl_order as probowl
    return probowl.status(payload) == "applied"


def filter_list_states(payload: bytes) -> dict[str, str]:
    try:
        return {s.label: _site_state(payload, s)
                for s in filter_list_sites(probowl_ordered=_probowl_ordered(payload))}
    except (ValueError, struct.error):
        return {s.label: "foreign" for s in filter_list_sites()}


def filter_list_status(payload: bytes) -> str:
    """Retail = retained, applied = removed; a partial compaction is foreign."""
    from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus change words in our places; read beneath them
    payload = menu_areas.underlying_view(payload)
    states = set(filter_list_states(payload).values())
    return next(iter(states)) if len(states) == 1 else "foreign"


def _filter_readers_ok(payload: bytes) -> bool:
    for va, size, digest in FILTER_READER_GUARDS:
        off = _offset(payload, va)
        if hashlib.sha256(payload[off:off + size]).hexdigest() != digest:
            return False
    return True


def _sites(linebacker_penalty_fix: bool, depth_chart_third_starter: bool,
           slots_per_unit: int = modern.SLOTS_PER_UNIT,
           table_va: int = modern.SLOT_TABLE_VA, *, include_filter_lists: bool = True,
           probowl_ordered: bool = False) -> list[Site]:
    sites: list[Site] = creation_sites()
    sites.append(Site("lineup_iterator", lineup.VA, (lineup.RETAIL,), lineup.replacement(), "lineup"))

    def add(label: str, va: int, before: bytes | Sequence[bytes], after: bytes, group: str = "data") -> None:
        befores = (before,) if isinstance(before, bytes) else tuple(before)
        for b in befores:
            _require(len(b) == len(after), f"{label}: replacement length differs")
        sites.append(Site(label, va, befores, after, group))

    add("enum_to_kind_olb", ENUM_TO_KIND_VA + 4 * ENUM_OLB, struct.pack("<I", KIND_OLB), struct.pack("<I", KIND_ILB))
    add("kind_to_enum_olb", KIND_TO_ENUM_VA + KIND_OLB, bytes([ENUM_OLB]), bytes([ENUM_ILB]))
    add("olb_kind_lists", KIND_LIST_PAIRS_VA + 8 * KIND_OLB, struct.pack("<II", 15, 16), struct.pack("<II", *LB_LIST_PAIR))
    # The LB pass retires physical OLB list 15. The native builder already
    # sorts every kind by both fields; its inverse map must agree with the
    # picker when that list becomes the HB side chain.
    add("hb_kind_lists", KIND_LIST_PAIRS_VA + 8 * 10, struct.pack("<II", 1, 1), struct.pack("<II", *HB_LIST_PAIR))
    add("hb_side_list_kind", PHYSICAL_TO_KIND_VA + 4 * 15, struct.pack("<I", KIND_OLB), struct.pack("<I", 10))
    add("roster_targets", ROSTER_TARGETS_VA, struct.pack("<17I", *RETAIL_TARGETS), struct.pack("<17I", *new_targets()))
    add("roster_maxima", ROSTER_MAXIMA_VA, struct.pack("<17I", *RETAIL_MAXIMA), struct.pack("<17I", *new_maxima()))
    add("abbrev_enum_ilb", ABBREV_TABLE_VA + 4 * ENUM_ILB, struct.pack("<I", STRING_ILB_VA), struct.pack("<I", STRING_LB_VA))
    add("package_swap_olb", PACKAGE_SWAP_OLB_VA, struct.pack("<I", RETAIL_PACKAGE_SWAP_OLB), struct.pack("<I", NEW_PACKAGE_SWAP_OLB))
    for label, va, slot, old, new in STRING_SITES:
        add(label, va, _utf16(old, slot), _utf16(new, slot))
    for label, unit, slot, old_pool, new_pool in POOL_RECORDS:
        va = modern.record_va(unit, slot, slots_per_unit, table_va=table_va)
        if label in END_RECORD_TEXT:
            befores_text, after_text = END_RECORD_TEXT[label]
            befores = tuple(modern.slot_text(*t) + struct.pack("<II", *old_pool) for t in befores_text)
            after = modern.slot_text(*after_text) + struct.pack("<II", *new_pool)
            add(label, va, befores, after, "records")
        else:
            add(label, va + modern.SLOT_TEXT_BYTES, struct.pack("<II", *old_pool), struct.pack("<II", *new_pool), "records")
    for name in RATING_TABLES:
        va, before, after = rating_table_edit(name)
        add(f"rating_{name}", va, before, after, "ratings")
    add("chain_index", CHAIN_INDEX_VA, RETAIL_CHAIN_INDEX, chain_index_bytes(), "ratings")
    add("consistency_defense", CONSISTENCY_DEF_VA, RETAIL_CONSISTENCY_DEF, NEW_CONSISTENCY_DEF, "ratings")
    for i, va in enumerate(FILTER_ILB_STRINGS):
        add(f"filter_ilb_string_{i}", va, _utf16("Inside Linebackers", FILTER_STRING_SLOT), _utf16("Linebackers", FILTER_STRING_SLOT), "filters")
    # Keep every page descriptor at its original address. Remove only its entry
    # in each sheet's real, NULL-terminated table of page pointers.
    if include_filter_lists:
        sites.extend(filter_list_sites(probowl_ordered=probowl_ordered))
    if linebacker_penalty_fix:
        add("linebacker_penalty_jne", PENALTY_JNE_VA, RETAIL_PENALTY_BYTES, FIXED_PENALTY_BYTES, "penalty")
    if depth_chart_third_starter:
        add("row_lookup_hook", ROW_LOOKUP_SITE_VA, RETAIL_ROW_LOOKUP_PROLOGUE, row_lookup_hook_bytes(), "cave")
        add("row_lookup_cave", CAVE_VA, RETAIL_CAVE_HELPER[:CAVE_SIZE], cave_bytes(), "cave")
        add("tab_init_rows", TAB_INIT_VA, RETAIL_TAB_INIT, tab_init_bytes(slots_per_unit, table_va), "cave")
    return sites


def _site_state(payload: bytes, site: Site) -> str:
    off = _offset(payload, site.va)
    got = payload[off: off + site.size]
    if got == site.after:
        return "applied"
    if got in site.befores:
        return "retail"
    return "foreign"


def _asserted_records_ok(payload: bytes) -> bool:
    stride = modern.layout_stride(payload)
    for _label, unit, slot, pool in ASSERTED_RECORDS:
        off = _offset(payload, modern.record_va(unit, slot, stride, table_va=modern.layout_table(payload))) + modern.SLOT_TEXT_BYTES
        if struct.unpack_from("<II", payload, off) != pool:
            return False
    return True


def site_states(payload: bytes, *, linebacker_penalty_fix: bool = True,
                depth_chart_third_starter: bool = True,
                include_filter_lists: bool = True) -> dict[str, str]:
    try:
        sites = _sites(linebacker_penalty_fix, depth_chart_third_starter, modern.layout_stride(payload),
                       modern.layout_table(payload), include_filter_lists=False)
        states = {site.label: _site_state(payload, site) for site in sites}
        if include_filter_lists:
            states.update(filter_list_states(payload))
        if not _asserted_records_ok(payload):
            return {label: "foreign" for label in states}
        return states
    except (PositionPoolsError, ValueError, struct.error):
        return {site.label: "foreign" for site in _sites(linebacker_penalty_fix, depth_chart_third_starter,
                                                       include_filter_lists=include_filter_lists)}


def status(payload: bytes, *, linebacker_penalty_fix: bool = True, depth_chart_third_starter: bool = True) -> str:
    """Retail, applied, needs_fix (complete old pools), or foreign.

    Only the exact old iterator plus the complete installed pool profile is
    upgradeable. A partially written repair or any foreign site still refuses.
    """

    from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus change words in our places; read beneath them
    payload = menu_areas.underlying_view(payload)
    by_site = site_states(payload, linebacker_penalty_fix=linebacker_penalty_fix,
                             depth_chart_third_starter=depth_chart_third_starter,
                             include_filter_lists=False)
    states = set(by_site.values())
    filters = filter_list_status(payload)
    if filters == "foreign":
        return "foreign"
    try:
        if filters == "applied" and not _filter_readers_ok(payload):
            return "foreign"
    except (ValueError, struct.error):
        return "foreign"
    need = draft_need_status(payload)                # b780 hunt6 (Q36)
    if need == "foreign":
        return "foreign"
    if states == {"retail"} and filters == "retail":
        return "retail" if need in ("retail", "absent") else "foreign"
    # A complete retained profile is necessary for unscanned/custom rosters.
    # It also recognizes pre-r64 pooled XBEs for a safe, explicit upgrade.
    if states == {"applied"}:
        return "applied"
    if by_site.pop("lineup_iterator") == "retail" and set(by_site.values()) == {"applied"}:
        return "needs_fix"
    return "foreign"


def lineup_status(payload: bytes) -> str:
    """Inspect the CPU exhaustion repair independently of the picker policy."""
    try:
        return _site_state(payload, Site("lineup_iterator", lineup.VA, (lineup.RETAIL,),
                                         lineup.replacement(), "lineup"))
    except (ValueError, struct.error):
        return "foreign"


def read_tables(payload: bytes) -> dict[str, object]:
    """The bridged tables as the game would read them (for receipts and tests)."""

    e2k = struct.unpack_from("<17I", payload, _offset(payload, ENUM_TO_KIND_VA))
    k2e = payload[_offset(payload, KIND_TO_ENUM_VA): _offset(payload, KIND_TO_ENUM_VA) + 19]
    pairs = list(struct.iter_unpack("<II", payload[_offset(payload, KIND_LIST_PAIRS_VA): _offset(payload, KIND_LIST_PAIRS_VA) + 19 * 8]))
    targets = struct.unpack_from("<17I", payload, _offset(payload, ROSTER_TARGETS_VA))
    maxima = struct.unpack_from("<17I", payload, _offset(payload, ROSTER_MAXIMA_VA))
    abbrev_ptrs = struct.unpack_from("<17I", payload, _offset(payload, ABBREV_TABLE_VA))
    packages = struct.unpack_from("<13I", payload, _offset(payload, PACKAGES_VA))

    return {
        "enum_to_kind": list(e2k), "kind_to_enum": list(k2e), "kind_list_pairs": [tuple(p) for p in pairs],
        "roster_targets": dict(zip(POSITIONS, targets)), "roster_maxima": dict(zip(POSITIONS, maxima)),
        "abbreviations": [_string_at(payload, p) for p in abbrev_ptrs],
        "packages": [f"0x{w:08x}" for w in packages],
        "package_swap_olb": {"code": (packages[8] >> 2) & 0xFF, "alt": (packages[8] >> 10) & 0xFF},
        "records": {label: modern.read_record(payload, unit, slot)
                    for label, unit, slot, *_ in POOL_RECORDS + tuple((l, u, s, p) for l, u, s, p in ASSERTED_RECORDS)},
    }


def _string_at(payload: bytes, va: int) -> str:
    off = _offset(payload, va)
    end = off
    while payload[end: end + 2] != b"\0\0":
        end += 2
    return payload[off: end].decode("utf-16le", "replace")


def filter_rows(payload: bytes) -> list[dict[str, object]]:
    """Inspect the fifteen fixed page pairs and their installed visibility policy."""

    rows: list[dict[str, object]] = []
    for olb_va, ilb_va in zip(FILTER_OLB_RECORDS, FILTER_ILB_RECORDS):
        entry: dict[str, object] = {"olb_record": f"0x{olb_va:x}", "ilb_record": f"0x{ilb_va:x}"}
        for key, va in (("olb", olb_va), ("ilb", ilb_va)):
            off = _offset(payload, va)
            pointer, enum = struct.unpack_from("<I", payload, off)[0], struct.unpack_from("<I", payload, off + FILTER_ENUM_OFFSET)[0]
            entry[f"{key}_name"] = _string_at(payload, pointer)
            entry[f"{key}_enum"] = enum
        entry["duplicate"] = entry["olb_name"] == entry["ilb_name"]
        entry["olb_visible"] = filter_list_status(payload) != "applied"
        rows.append(entry)
    return rows


def retail_olb_identity(payload: bytes) -> bool:
    """True when every place the game prints the retired enum 10 still reads its retail name."""

    try:
        for _label, va, size, expected in RETAINED_OLB_IDENTITY:
            off = _offset(payload, va)
            if isinstance(expected, int):
                if struct.unpack_from("<I", payload, off)[0] != expected:
                    return False
            elif payload[off: off + size] != _utf16(str(expected), size):
                return False
        for va in FILTER_OLB_STRINGS:
            if _string_at(payload, va) not in FILTER_OLB_RETAIL_TEXTS:
                return False
        for va in FILTER_OLB_RECORDS:
            if struct.unpack_from("<I", payload, _offset(payload, va) + FILTER_ENUM_OFFSET)[0] != ENUM_OLB:
                return False
    except (PositionPoolsError, ValueError, struct.error):
        return False
    return True


def apply(payload: bytes, *, linebacker_penalty_fix: bool = True,
          depth_chart_third_starter: bool = True,
          roster_has_olb: bool | None = None) -> tuple[bytes, Mapping[str, object]]:
    """Apply/replay pools and an explicitly certified roster-filter policy.

    ``False``: the one-pool profile retires enum 10; remove OLB from all sixteen
    pointer lists (the EDGE-only product profile; the Studio build passes it after
    the certified roster scan). ``True``: legacy compatibility, retain/restore
    those entries for custom players. ``None`` (default): retain on a new
    installation; keep the existing policy on replay. Unknown roster evidence
    never removes rows, so synthetic or partial images compose without the
    native filter readers.

    This is a build-time policy, not a detector for subsequently loaded saves.
    Legacy enum-10 saves need reclassification or the explicit retained profile.
    Creation always skips enum 10 under pools, including that legacy profile. Replaying
    an identical request returns identical XBE bytes and an exact zero-edit
    receipt. All mixed/foreign tables refuse before any mutation.
    """

    _require(roster_has_olb is None or type(roster_has_olb) is bool,
             "roster_has_olb must be a scan result (bool) or None")
    _require(modern.status(payload) == "applied",
             "apply the Phase-1 scheme labels (nfl2k5_modern_positions) before the position pools")
    state = status(payload, linebacker_penalty_fix=linebacker_penalty_fix,
                   depth_chart_third_starter=depth_chart_third_starter)
    _require(state in ("retail", "applied", "needs_fix"), f"position-pool sites are {state}; refusing")
    current_filters = filter_list_status(payload)
    remove = current_filters == "applied" if roster_has_olb is None else not roster_has_olb
    if remove:
        _require(_filter_readers_ok(payload), "foreign position-filter reader; refusing to change list lengths")
    planned = _sites(linebacker_penalty_fix, depth_chart_third_starter, modern.layout_stride(payload),
                     modern.layout_table(payload), include_filter_lists=False) if state == "retail" else []
    if state == "needs_fix":
        planned = [Site("lineup_iterator", lineup.VA, (lineup.RETAIL,), lineup.replacement(), "lineup")]
    if draft_need_status(payload) == "retail":       # b780 hunt6 (Q36): new installs, and older installs on replay
        planned.extend(draft_need_sites())
    if remove != (current_filters == "applied"):
        for site in filter_list_sites(probowl_ordered=_probowl_ordered(payload)):
            planned.append(site if remove else Site(site.label, site.va, (site.after,), site.befores[0], site.group))
    buf = bytearray(payload)
    sections = _sections(payload)
    header = _header_size(payload)
    touched: set[int] = set()
    edits = []
    for site in planned:
        off = _offset(payload, site.va)
        before = bytes(buf[off: off + site.size])
        buf[off: off + site.size] = site.after
        if off >= header:
            touched.add(_section_for_offset(sections, off).index)
        edits.append({"label": site.label, "group": site.group, "va": f"0x{site.va:x}", "file_offset": f"0x{off:x}",
                      "before": before.hex(), "after": site.after.hex()})
    for section in sections:
        if section.index in touched:
            d = section.header_offset + 36
            buf[d: d + 20] = section_digest(bytes(buf), section)
    patched = bytes(buf)
    _require(status(patched, linebacker_penalty_fix=linebacker_penalty_fix,
                    depth_chart_third_starter=depth_chart_third_starter) == "applied", "post-apply verification failed")
    _require(draft_need_status(patched) in ("applied", "absent"), "post-apply verification failed (OLB draft need)")
    _require(filter_list_status(patched) == ("applied" if remove else "retail"),
             "post-apply filter policy differs")
    _require(modern.status(patched) == "applied", "the Phase-1 labels no longer read applied after the pool rewrite")
    changed = sum(1 for a, b in zip(payload, patched) if a != b)
    return patched, {"edits": edits, "changed_bytes": changed, "sections_repinned": sorted(touched),
                     "already_applied": not edits, "experimental": True, "runtime_witnessed": False,
                     "lineup_iterator": lineup_status(patched), "upgraded_lineup_iterator": state == "needs_fix",
                     "draft_need": draft_need_status(patched),
                     "olb_filter_rows": "removed" if remove else "retained",
                     "roster_has_olb": roster_has_olb,
                     "filter_tables": [{"name": name, "va": f"0x{va:x}",
                                        "rows": len(pages) - int(remove)}
                                       for name, va, _olb, _stride, pages in FILTER_TABLES],
                     "linebacker_penalty_fix": linebacker_penalty_fix,
                     "depth_chart_third_starter": depth_chart_third_starter,
                     "cave_va": f"0x{CAVE_VA:x}" if depth_chart_third_starter else None,
                     "tables": read_tables(patched), "units": modern.read_units(patched),
                     "rating_tables": {name: rating_table_rows(patched, name) for name in RATING_TABLES},
                     "filter_rows": filter_rows(patched),
                     "retail_olb_identity": retail_olb_identity(patched)}


def team_needs_scene_edits() -> tuple[tuple[int, bytes, bytes, str], ...]:
    """Owned offsets in the raw team_needs MRKS body, not the position picker.

    The 0x90-byte text records bind by hash to 0x319C20's enum callbacks.
    Keep EDGE=16 and LB=11. Remove both parts of the retired enum-10 row.
    Its old label storage and ILB's storage together hold EDGE: and LB:.
    """
    word = lambda value: struct.pack("<I", value)
    rows = [
        (0x171E, "ILB:\0OLB:\0".encode("utf-16le"), "EDGE:\0LB:\0".encode("utf-16le"), "modern_labels"),
        # EDGE: is wider than DE:. The final column has room to move its
        # count right without changing the label, row or callback identity.
        (0x360, word(0x42200000), word(0x42800000), "edge_count_x"),
        (0x434, word(0x16FC - 0x434 + 1), word(0x171E - 0x434 + 1), "edge_label_pointer"),
        (0xB84, word(0x171E - 0xB84 + 1), word(0x172A - 0xB84 + 1), "lb_label_pointer"),
        # Static labels must retain a valid UTF-16 pointer: the native copier
        # at 0x30AE0 dereferences it even when the displayed string is empty.
        (0xC14, word(0x1728 - 0xC14 + 1), word(0x1730 - 0xC14 + 1), "hide_olb_label"),
    ]
    # Native 0x151540 locates the ID at text-record +0x80. The OLB
    # count ID is at 0x9D0, so its matrix begins at 0x950.
    for axis in (0x00, 0x14, 0x28):
        rows.append((0x950 + axis, word(0x3F800000), word(0), f"hide_olb_count_scale_{axis:x}"))
    # Close the gap in the LB / TE / FB column. Native record +0x44
    # is its Y position; label and count move together.
    for record, old, new, label in (
        (0x9E0, 0x426F6897, 0x42236897, "te_count"),
        (0xC20, 0x426F6897, 0x42236897, "te_label"),
        (0xA70, 0x429DB44C, 0x426F6897, "fb_count"),
        (0xCB0, 0x429DB44C, 0x426F6897, "fb_label"),
    ):
        rows.append((record + 0x44, word(old), word(new), label + "_y"))
    return tuple(sorted(rows))


def apply_team_needs_scene(span: bytes) -> tuple[bytes, dict]:
    """Modernize the overview inside its existing allocation; refuse layout drift."""
    _require(len(span) == 21024 and struct.unpack_from("<8I", span, 0)[1:] ==
             (20992, 20992, 0, 0, 0, 0, 0) and span[:4] == b"MRKS",
             "unexpected Team Needs MRKS wrapper")
    body = span[32:]
    _require(body[0x4FE2:0x4FF8] == "team_needs\0".encode("utf-16le"),
             "unexpected Team Needs scene name")
    for at, identity in ((0x430, 0xAC689FAF), (0x940, 0x6FCA5DA8), (0x9D0, 0x44E70E6B)):
        # DE label, LB count, OLB count. These are the native binding identities.
        _require(struct.unpack_from("<I", body, at)[0] == identity,
                 f"Team Needs text identity drift at {at:#x}")
    states = [body[at:at + len(old)] for at, old, _new, _label in team_needs_scene_edits()]
    old_state = all(value == row[1] for value, row in zip(states, team_needs_scene_edits()))
    new_state = all(value == row[2] for value, row in zip(states, team_needs_scene_edits()))
    _require(old_state or new_state, "foreign or partially patched Team Needs overview")
    out, edits = bytearray(span), []
    for at, old, new, label in team_needs_scene_edits():
        offset = at + 32
        out[offset:offset + len(new)] = new
        edits.append(dict(offset=offset, length=len(new), label=label,
                          before_sha256=hashlib.sha256(old).hexdigest(),
                          after_sha256=hashlib.sha256(new).hexdigest()))
    return bytes(out), dict(already_applied=new_state, edits=edits, visible_pools=16,
                           edge_enum=16, lb_enum=11, olb_label_and_count_hidden=True)


def apply_team_needs_image(path) -> dict:
    """Disc half of the final EDGE-only roster pass, after archive relocation."""
    from . import nfl2k5_bump_texture_writer as bump
    from nfl_txtr import parse_chunks
    with bump._Image.open(Path(path), writable=True) as image:
        index = bump._parsed_index(image)
        entry = index.entries[9]
        _require(entry.name_id == 3649596148, "Team Needs outer resource identity drift")
        raw = image.read_segments(index.sub_extents(entry, 0, entry.size))
        chunk = parse_chunks(raw)[7]
        fixed, receipt = apply_team_needs_scene(raw[chunk.offset:chunk.end_offset])
        image.write_segments(index.sub_extents(entry, chunk.offset, len(fixed)), fixed)
        _require(image.read_segments(index.sub_extents(entry, chunk.offset, len(fixed))) == fixed,
                 "Team Needs read-back differs")
        return dict(receipt, outer_index=9, chunk=7, resource_offset=chunk.offset,
                    runtime_witnessed=False)


__all__ = [
    "FILTER_TABLES", "FILTER_READER_GUARDS", "filter_list_sites", "filter_list_states", "filter_list_status",
    "ASSERTED_RECORDS", "CAVE_SIZE", "CAVE_VA", "END_RECORD_TEXT", "ENUM_TO_KIND_VA", "KIND_LIST_PAIRS_VA",
    "KIND_TO_ENUM_VA", "NEW_PACKAGE_SWAP_OLB", "PACKAGES_VA", "PENALTY_JNE_VA", "POOL_RECORDS", "POSITIONS",
    "PositionPoolsError", "RETAIL_CAVE_HELPER", "RETAIL_ENUM_TO_KIND", "RETAIL_KIND_TO_ENUM", "RETAIL_MAXIMA",
    "RETAIL_PACKAGE_SWAP_OLB", "RETAIL_PENALTY_BYTES", "RETAIL_ROW_LOOKUP_PROLOGUE", "RETAIL_TARGETS",
    "RETAINED_OLB_IDENTITY", "FILTER_OLB_RETAIL_TEXTS", "filter_rows", "retail_olb_identity",
    "ROSTER_MAXIMA_VA", "ROSTER_TARGETS_VA", "ROW_LOOKUP_RESUME_VA", "ROW_LOOKUP_SITE_VA", "STRING_LB_VA",
    "STRING_SITES", "Site", "apply", "cave_bytes", "new_maxima", "new_targets", "package_word", "read_tables",
    "DRAFT_NEED_FIRST_PICKS_VA", "DRAFT_NEED_ROUNDS_VA", "OLB_NEED", "RETAIL_OLB_NEED", "draft_need_sites",
    "draft_need_status",
    "row_lookup_hook_bytes", "site_states", "status",
    "RATING_TABLES", "CHAIN_INDEX_VA", "CONSISTENCY_DEF_VA", "TAB_INIT_VA", "TAB_INIT_END_VA", "RETAIL_TAB_INIT",
    "FILTER_ILB_RECORDS", "FILTER_OLB_RECORDS", "FILTER_ILB_STRINGS", "FILTER_OLB_STRINGS", "LB_STARTERS",
    "chain_index_bytes", "rating_table_edit", "rating_table_rows", "tab_init_bytes",
]
