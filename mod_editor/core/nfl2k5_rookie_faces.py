"""Rookie faces (job b778-rh1; 2026-10-22): a bank of new fictional draft headshots for generated prospects,
picked by the prospect's own skin tone, build (weight) and the odds his name and position carry, with his in-game
skin tone, generic head and hair set from the face he gets. EXPERIMENTAL.

A prospect's skin tone matches his headshot, there are many more headshots, and a drafted rookie keeps the
face he had in the draft.

What retail does (FUN_000E6780, the class generator's body/face pass, called once per prospect by FUN_002BE6F0)
-------------------------------------------------------------------------------------------------------------
* Skin (player +0x18 bits 7-9) and face shape (+0x20 bits 17-19) are drawn "between" two template records per
  position, but every one of the 17 template pairs stores low > high, so the unsigned divisor wraps and both come out
  uniform over 0..7.  The generic heads exist only for skin 0..5 and face 0..6 (``f9001 + 100*skin + face``), so a
  quarter of all prospects get a skin with no head of its own.
* The portrait (+0x06) comes from the 41-row range table at 0x4F4F40 (generic id -> portrait range in 8000..8905,
  895 retail portraits) at ``lo + (hi - lo) * f(weight)``: no randomness, so the same weight gives the same face, and
  skin 6/7 falls through to the last range, 8895..8905 (11 of the darkest faces).

What this option does
---------------------
1. A new portrait bank: ``data/nfl2k5_rookie_faces`` holds fictional draft-style headshots (generated, reviewed one by
   one; no real person, no reference photo ships), each labelled with its skin tone (0..5, the generic head tones),
   build (lean < LEAN_MAX_LB, heavy >= HEAVY_MIN_LB, else medium) and whether its hair hangs (locs, long braids).
   The bank is grouped into 18 buckets (tone x build), each a contiguous run of portrait ids that no roster on the
   image uses and no portrait occupies (b778-rh2: 24 rows in the five-digit run from 10000, see ID_MIN / ID_END).
2. The portraits are added, not replaced: the game's PORTRAIT context reads the record named by the UTF-16 string at
   0xE6A3B4 ("Portrait.iff", outer 10, CACR) and streams slot ``sorted-hash index x 0x4500`` from the aggregate the
   record names ("portrait.cdf", outer 3105).  This option appends a new record ("Portrai2.iff") and aggregate
   ("portrai2.cdf") holding every existing slot (copied from the finished image) plus the bank, sorted by hash, and
   points the string at the new record.  Outer 10 and 3105 are left byte-identical, so every tool that reads or checks
   a portrait or Team Select card at its catalogued offset keeps working.  Cost: one more outer pair (the copy of
   3105 plus 17,664 bytes per new face) on disc, 4 heap bytes per new face in the loaded record.
3. The generator's skin/face draw (0xE67EA, now a jump over 132 bytes that hold helpers) and its portrait pick
   (0xE7019..0xE7117) are replaced in place, with the tables in the retail range table's 504 bytes (0x4F4F40, .rdata,
   RWX like retail .data).  Per prospect, after his name, position and weight exist:
   * logit(Black) = POS[position] + FIRST[band of his first name] + LAST[code of his surname]  (1/16 nat units);
     P = SIG[(logit + 128) >> 3]; one random byte decides.  POS is the TIDES position share, FIRST/LAST are the
     log likelihood ratios P(name | Black) / P(name | not Black) from voter-file name data, so a "Jamal" is Black most
     of the time and a white "Jamal" is rare but possible.  Ratings never read any of this.
   * tone: Black -> 2..5 by TCB (head 1 is a tan that reads as Hispanic or Pacific Islander), otherwise 0..1 by TCO
     (one random byte); build from his own weight.
   * the face: ``start + rand % count`` of the (tone, build) bucket, redrawn up to 8 times while any player in the
     live roster already wears it (so a class rarely repeats a face and never one an active player has).
   * skin bits = tone, Dreads bit = the face's hanging hair, face shape = rand % 7 (a generic head for every pair).
   * an older franchise save carries its own name pool in another order: when the first letter of pool name 0 is
     not the one the tables were built for, the first-name term is left out (position and surname still count).
   * nickname first names (Scooby, Riff Raff, ...) sit at the end of the shipped name pool from index NICK0; a drawn
     nickname is kept one time in (NICKMASK + 1), else redrawn from the ordinary names, about 1 % of prospects.
   The surname, its commentary cue and every rating are left exactly as the generator made them.

b778-rh2 (10/22: as many faces as fit, more types, rare East / South Asian prospects with fitting names, the same face very
rarely twice):
   * rows hold up to 511 faces (count | hanging << 9), so the big cells reach 1.5x the faces alive at once in a fully
     generated league; a face in use is redrawn up to 24 times (was 8).
   * three rare surnames (Nguyen, Chen, Patel: rows RS0..RS0+2 of the shipped pool, US Census 2010 Asian shares above
     94 %) take their own rows 18..23 (East Asian, tone 1 / South Asian, tone 2, by build) and one of four fitting
     first names from the pool tail (RFIRST0..), which an ordinary draw never keeps.  Drawn like any surname (1 in 485
     per prospect): about 0.9 East Asian and 0.5 South Asian prospects per class of 224.  Ratings never read any of it.
   * an older save's pool (canary mismatch) gets neither the first-name term nor the rare rows.
   * code: region B grows by the 9 nop bytes of padding after its ret 4 (0xE7117..0xE7120, no reference lands there);
     the lean / heavy cut-offs are code immediates; still zero allocator bytes.

b779-rf3 (10/28):
   * bodies: retail rolls weight and height each uniformly and independently between the position's two template
     records, and the SOFTDRINK templates put an EDGE anywhere in 245..320 lb and 72..78 in (mean 282 lb).  Region A now
     also replaces that roll (0xE686E..0xE6923) with the per-position BODY table (nflverse combine means and sds): a
     bell from -3 to +3 sd, weight and height correlated, 1 prospect in 64 a heavy outlier around +3 sd.  The table is
     code, so old saves get it too; templates and ratings are untouched.
   * more faces and fewer plain/ugly ones drawn: new ordinary faces join the rows, and each row's last (5 * count) >> 4
     faces (the review's plainest and ugliest, ordered there by tools/b77/rf3_bank.py) are redrawn once when the first
     draw lands there, so they come up about (5/16)^2 = 10 % of the time instead of 31 % (nothing is deleted).  The
     generic head-shape draw moved from region D to region A to make room.
   * ratings (10/28): region C (0xE6D51..0xE6F56) keeps the
     retail rating loop (each of 29 ratings b + r * (a - b) between the position's two templates, so every position
     keeps its own profile) but draws r through qrand: 10 prospects in 256 (BLUEK) are blue-chips whose every rating
     lands in the upper half of his range, the rare 80+ first-rounder.  The three capped rolls after the loop
     (consistency, aggressiveness, composure: templates capped at 100) are the same arithmetic in a small loop, which
     makes the room.  With the rf3 templates (below) and progression, measured with the game's own class loop and OVR
     routine (3 classes of 450): round 1 72.6 OVR (8 at 80+ in 3 classes), round 2 67.7, rounds 4-7 61.9..57.2, UDFA
     53.7; the real 2026 draft as the SOFTDRINK roster rates it: 74.9, 66.9, 60.7..57.6.  b81 league-aging (11/25-26):
     qsetup rolls one grade g per prospect and qrand gives r = g + GRADEW (u - g) (GRADEW = the retail .rdata 0.25f),
     so a prospect's ratings move together and a class has the real spread of stars and busts; the blue-chip draw went
     (its bytes now hold the grade roll) and templates.json's pairs were widened to keep the tested class.
   * templates (10/28): templates.json
     holds the 68 template rating bytes fitted to the real 2026 rookies on the SOFTDRINK roster, written into the main
     roster by the build (apply_templates).
   * the rows were laid out again from 13569 so they can grow; every beta-78 id stays a portrait of the same face
     (legacy_id), so prospects drafted on that disc keep their headshot, skin and hair.  Faces whose crop cut the top of
     the head were re-framed by the eyes (both ids show the fixed crop); the few with no source image left the rows.

b780 GEN1 (the bug hunt after "Wei Chen": picks that follow something they should not, measured with the v0.9 release
candidate's own class loop and CPU draft under Unicorn, 12 classes of 380 and one 224-pick draft):
   * colleges: the retail pick (0xE6F56..0xE7019, between region C and region B) draws a band with frand * 100 against
     the shared .rdata 35 / 65 / 86 / 96 and then a college uniformly inside the band's index range.  The retail ranges
     (0-12, 13-43, 44-83, 84-133, 134-last) follow the college table's 2004 conference order, so the first 13 rows
     (the nine 2004 ACC schools and Illinois, Indiana, Iowa, Michigan) took 35 % of all prospects, about 10 each in a
     class, while the 12 SEC schools shared 2.4 % (Alabama and Georgia 0.2 % each, under one prospect a class).  On the
     2026 roster those nine ACC schools account for 8.3 % of the players and the SEC for 17.0 %.  Fix 1 refitted the
     five ranges (KL(roster || generator) 0.64 -> 0.25 nats); Q84
     replaces the band pick with a per-college weight table in the same 195 bytes (COLLEGE_CODE: a 4-bit n per row,
     weight n * n, n fitted to the colleges of the players on the 2026 roster, clubs, free agents and reserves): KL
     0.011 nats, the nine ACC schools 8.3 % (roster 8.3 %), the SEC 17.1 % (16.7 %), Ohio State 3.2 % (3.3 %), Alabama
     and Georgia 2.8 % each (2.7 %), Duke 0.71 % (0.73 %); every row with a name keeps at least weight 1.  "Ole Miss"
     (row 93) and "Mississippi" (row 176) are one school: prospects get row 176, where most 2026 players are; "None"
     (row 187) is never drawn.  A draw past a smaller live table gives no college (the retail bounds check).
     b81: rows 262 to 265 belong to the original's celebrity players and are no colleges ("JBDW Brown Studio", "LA
     Enriched Studies", "Our Saviour Lutheran", "Barnum & Bailey"); they are not drawn either (JOKE_COLLEGES; in the
     original, too, a prospect could get one). The table keeps the names, for those players and for created ones.
   * draft numbers: FUN_00325B50 (a drafted player joins his club) called the jersey routine 0x2BD260 with keep = 0, so
     every drafted rookie took the lowest free number of his position's range: in the measured draft 27 of 32 rookie
     WRs wore 80 or 81, 24 of 35 tackles 60 or 61 and every DT and DE a number in the 60s.  It now passes keep = 1 (the
     value the game's signing paths pass), so a rookie keeps the number the generator rolled when his new club has it
     free, and otherwise walks up from it as before (a DT or DE rolled in the 90s wraps to the lowest free number
     from 60, as retail did for every rookie).  Measured again after the fix: 10 numbers among 32 rookie WRs (the
     two most common 9 of 32), 16 among 35 tackles, 12 of 19 rookie DTs in the 90s.
   * rare first names: the body's bits give a rare surname's four first names evenly, but nothing kept two prospects
     with one rare surname apart: the RC's 12 classes had "Wei Chen" twice in one class and "Raj Patel" and "Jun Chen"
     twice in another (by the odds, a repeated rare full name in about one class in six).  Region D now calls
     rarefirst (in region C's spare bytes): the (weight ^ height) & 3 name first, then the next of the four while a
     player on the roster already carries that full name; with all four taken the fourth try stands.
   * face mask (Q82): the gear coin copies each field from the tier's two templates (4 * position + tier, + 2), and
     the two tiers' templates differ only in the face mask (16 of 17 positions), so the mask gave away his tier (the
     pairwise scan's one unexpected link, mask vs the progression nibble, MI z = 19).  Region C's gearsetup draws the
     mask from any of the position's four templates and sets the retail helmet bit (+0x0C bit 6, masks 15 and up) after
     it; every other gear field already reads the same from both tiers.
   * DT / DE numbers (Q83): with keep = 1 a rookie DT or DE whose rolled 90s number was taken walked past 79 and wrapped
     to the lowest free 60s number.  The walk's wrap (0x2BD2F7, inside FUN_002BD260, every signing) now goes through
     dlwrap: a DT or DE walking up from 91..99 keeps going to 99 first, then the retail wrap.
   * ordinary names (Q85): first and last names are independent uniform draws from the 485-row pool, so a class repeats a
     full name about once in three classes, and a prospect can share a full name with any generated player still in
     the league.  Region B calls namefix (nickfix, then while another player on the roster carries this full name,
     another ordinary first name, at most four redraws); rarefirst and namefix share the scan (taken).
   * hair (Q81): every generated rookie kept the template's hair style 0, so a face with braids, a bun, a mullet, an afro
     or blond locs showed the retail dreads or no hair under the helmet.  data/nfl2k5_rookie_faces/hair.json gives 1098
     bank faces a style (from the faces' own generation notes, and for the hanging faces without one, the face: long
     locs 2, light locs 11, reviewed by eye); region D calls the rookie hair helper through HAIRPTR right after the
     portrait pick, and the helper sets +0x0D's low nibble.  The helper and its 2,125-byte table are one late allocator
     owner (HAIR_OWNER, 2,176 bytes), appended at the rookie faces image step only when the Hair styles owner is
     installed, so 64 MB builds (Hair styles off) never take it; HAIRPTR stays 0 and region D skips the call.
   All of these are code, so old franchise saves get them for every later class and draft.
   * b780 Q10 (HUNT3): the Franchise Show's photo context (WRAPUP_PORTRAIT) named the retail record, so every bank face
     and every created real player's headshot was "nophoto" on the show's boards; it now names the new record too
     (WRAPUP_STRING_VA).  The show's record is then 55,128 bytes instead of 19,872 on the main game heap while the show
     runs (it frees the frontend's copy of the same record first).

b81 rookie-faces:
   * measured with the game's own class loop under Unicorn (a new franchise's class, then three league years with every
     earlier prospect kept, 8 seeds, the released v0.9 executable and roster, and the beta-81 candidate bda1e4a4):
     homely / ugly / extreme faces were 12.9 % of prospects (9.6 % in the first class, 16 % once 1,140 bank faces were
     worn, 21 % in the tone-3 heavy row).  The rf3 zone was checked on a row's first draw only, so every redraw of a worn
     face was uniform and reached the zone as the league filled; the 117 homely / ugly faces with hanging hair sit first
     in their rows (Dreads rule) and were never in the zone; the East / South rows hold more such faces than 5/16.
   * now the row word counts a row's ordinary faces; its homely / ugly / extreme tail lies past them up to the next row's
     first id (T_ROWEND follows the last row; NICK0..BUCKETS moved down one or two bytes for it) and only a rare-face
     prospect, RAREK = 4 in 256, draws it, or the last third of the row's hanging faces.  Region D draws through pick
     (region C, after gearsetup); 48 tries, the last 8 an overflow into the first half of the tail (mostly homely:
     333 homely and 43 ugly-labelled faces, the ugly ones in 11 rows).  Measured the same way:
     1.4 % (about 3 in a class of 224), 1.2 to 1.6 % in every class as the league fills, every skin tone x build row
     under 3 % (the East / South rows, region D alone over 4,500 rare-surname prospects: 1.0 to 2.0 %, were 6 to 26 %),
     no face twice.  The plainest 5/16 of the ordinary faces keep the first-draw redraw, so plain faces stay at 11 %
     (bank share 14 %).  Nothing is deleted and every portrait id keeps its face; the GEN1 code reads "previous" and
     xbe_apply upgrades it in place.  Old saves get it for every later class (code).  A model of region D in a fully
     generated league (2,000 generated players alive) runs the white, tone-3 and tone-4 heavy rows out of ordinary faces:
     3.0 % homely / ugly there (0.9 % ugly), 1.5 % repeats (GEN1: 17.9 %, 0.1 %); more ordinary heavy faces would fix it.

Saves: the code reads the pool, the roster and the position from the live roster, so an old franchise save gets the
new faces for every class it generates after the update (its own name pool may lack the nicknames; nothing else
differs).  Players already in a save keep their portrait ids.  The bodies, the grade roll and the zone are
code, so old saves get them; the templates are roster data, and a franchise save carries its own roster copy, so the
fitted templates reach franchises started on the new disc.
"""
from __future__ import annotations

import collections
import hashlib
import json
import os
import struct
import zlib
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from . import exact_math as math

ROOT = Path(__file__).resolve().parents[2]
OWNER = "nfl2k5_rookie_faces"
UI_LABEL = "Rookie faces: new draft headshots that match skin tone, build and name"
BUILD_CAPTION = "Rookie faces (draft prospects)"
HELP_TEXT = ("EXPERIMENTAL. Generated draft prospects get new fictional draft headshots instead of the 2004 stock "
             "photos: the face matches his in-game skin tone and build (his weight), his name and position make his "
             "skin tone as likely as in the real NFL, and a face an active player already wears is avoided. A few "
             "prospects get a nickname first name, and now and then an East Asian or South Asian prospect appears "
             "with a fitting name. Their height and weight follow real NFL combine measurements for the position, and "
             "now and then a blue-chip prospect rates in the 80s. Their colleges follow where today's NFL players come "
             "from, and a drafted rookie keeps his own jersey number when his new club has it free. With Hair styles on, "
             "his hair under the helmet matches his headshot. "
             "Disc images only. Not yet tested in a long franchise.")
EVIDENCE = "EXPERIMENTAL"
DATA_DIR = ROOT / "data" / "nfl2k5_rookie_faces"
BANK_JSON = DATA_DIR / "bank.json"
NAMES_JSON = DATA_DIR / "name_odds.json"
TEMPLATES_JSON = DATA_DIR / "templates.json"   # b779-rf3: the class generator's 68 templates (rating bytes)
SCHEMA_TEMPLATES = "nfl2k5_rookie_faces_templates/v1"
SCHEMA_BANK = "nfl2k5_rookie_faces_bank/v3"
SCHEMA_NAMES = "nfl2k5_rookie_faces_names/v1"

# ------------------------------------------------------------------------------------------------ the executable
IMAGE_BASE = 0x10000
REGION_A = 0xE67EA            # retail skin/face draw (132 bytes) and weight/height roll (b779-rf3: 181 bytes) of FUN_000E6780
REGION_A_END = 0xE6923        # the next retail instruction (the +0x20 bits 3-9 coin)
REGION_C = 0xE6D51            # b779-rf3: the rating loop and the three capped rolls (consistency, aggressiveness, composure)
REGION_C_END = 0xE6F56        # up to the retail "mov byte [esi+8], 6"
REGION_B = 0xE7019            # retail portrait pick and epilogue, plus the 9 nop bytes of padding after its ret 4
REGION_B_END = 0xE7120        # (0xE7117..0xE7120 is inter-routine padding, no reference lands there; next routine 0xE7120)
TABLE_VA = 0x4F4F40           # retail generic-portrait range table (41 rows + sentinel), only read by REGION_B
TABLE_END = 0x4F5138          # the next table (read by FUN_000E6680) starts here
TABLE_DATA = 0x142            # tables, then code
ROSTER_VA = 0xB72918          # -> the live roster object
RAND_VA = 0x48B50             # u32 rand(ecx = generator at 0xE5FCA0)
STRING_VA = 0xE6A3B4          # UTF-16 "Portrait.iff", the PORTRAIT context's record file (only reference 0xE714F)
RECORD_NAME = "Portrai2.iff"
CDF_NAME = "portrai2.cdf"
RETAIL_RECORD_NAME = "Portrait.iff"
RETAIL_CDF_NAME = "portrait.cdf"
# Assembled from tools/b77/rh1_rookie_faces.S (GNU as, linked at 0xE67EA; b81 rookie-faces version: region D draws
# through pick (end of region C), the rare-face coin and the moved table fields); the listing is in that file.
CODE_A = bytes.fromhex(
    "e9e900000051e8060000005931d2f7f1c3b9a0fce500e94b23f6ff31ff39cf73083904fb740347ebf4c38b4d008b5504"
    "85c9740c66394206740983c25449ebf083c901c30fb7059f4f4f0039c7722e39cf732a663b3d9d4f4f00730de8b0ffff"
    "ff8405a14f4f0074140fb70d9f4f4f00e890ffffff89d78b04fb894610c3500fb6d40fb6c001d00fb654240201d0807c"
    "240304730505800100005a0fb6d50fafc2c1e80a0fb6c901c8c32850460e007a4212166c4510096f43111241440c1d44"
    "440d1d44440d1a5f420d4051450b4d3d490b374a450d3949450d8834490987514a08825d4b097177480a4b4e480b0fb6"
    "7e358d3cbd94680e00e813ffffff50668b0fe877ffffff88462ae802ffffff5ac1e00888d00d000000ff668b4f02e85b"
    "ffffff88462b6a0759e8d7feffff01d2806622f1085622eb00")
# b81 league-aging (merged on b81 rookie-faces): region C rolls one grade per prospect (qsetup, qrand: a convex mix of the
# grade and a fresh draw per rating, weight GRADEW = the retail .rdata 0.25f at 0x4E696C), so a class has the real spread
# of stars and busts; qsetup + qrand keep b779-rf3's 42 bytes (qrand starts a byte later) and nothing after them moves. CODE_C_FACES is b81
# rookie-faces' region C (one draw per rating): an executable with it reads applied (revision "faces") and upgrade_xbe
# moves it in place.
# b81 #47 (combined judge RR2): the capped loop also redraws Durability (+0x3B, the byte at cofs - 1 in the 42-byte
# qsetup/qrand slot), so a prospect's Durability no longer follows his grade (generated rookies' corr(Durability,
# overall) was +0.75..+0.92, the real roster's +0.05..+0.20); three bytes differ from CODE_C_GRADE, nothing moves.
# CODE_C_GRADE is the league-aging merge's region C (240a670b4 .. the #43/#44 integration): it reads applied (revision
# "grade") and upgrade_xbe moves region C in place, like "faces".
# b81 #47g: composure and consistency follow the grade too (the capped loop keeps only
# aggressiveness and Durability: push 1 and the cofs order 0x51, 0x4E, 0x50); on the real 2026 roster consistency
# couples with overall at +0.62..+0.84 and composure at +0.44..+0.71, the own draw gave generated rookies
# +0.11..+0.36. Three bytes against CODE_C_DUR (#47 .. #47g2), which reads applied (revision "dur") and is upgraded in
# place like "grade" and "faces".
CODE_C = bytes.fromhex(
    "e87101000089d9ff178944241cdb44241cd95c241089e9ff178944241cdb44241cd95c241cb9a0fce500e887000000d9"
    "442410d864241c51dec9d8442420d91c24e879d1ffff88c289f1ff57fc83c71481fff84e4f007cad6a015f0fb6971c6e"
    "0e00520fbe041383f8647c036a64580fbe4c150083f9647c036a645929c85150e825faffff0fb7c05a0fafc2c1f81059"
    "01c85a8804164f79c2c6460806e9e8010000b9a0fce500e8931df6ffd95c2418bfb44c4f00c3e8841df6ffd8642418d8"
    "0d6c694e00d8442418c3cc3b514e5051528b4d008b5504394210750f39f2740b508b42143b461458f9740683c254e2e7"
    "f85a59c352538b4e2a30e983e1038d1c85000000006a045f8d040b6603059d4f4f008b55548b04c24f740de8afffffff"
    "73064183e103ebe08946105b5ac3e8aaf9ffff6a048b4610e892ffffff731bff0c2478160fb70d9f4f4f00e84ef9ffff"
    "89d78b04fb894610ebdb59c383fe64730a83fe5b720583f83c73068bb0901b5200e936641d00e82ff9ffffc1e81e0fb6"
    "4e358d04888b0d1829b7003b4108732e6bc05403410c8b402033462025007c00003146208b462025007c00003d003c00"
    "000f93c0c0e00680660c3f08460ce9dffeffff510fb74704662b0784ff780980fb09730501c8d1e891e8c0f8ffff3b14"
    "24731db00838d873170fb64703d1e86bc80bc1e90529d04839c819c030f8d0e059c3")
CODE_C_DUR = bytes.fromhex(
    "e87101000089d9ff178944241cdb44241cd95c241089e9ff178944241cdb44241cd95c241cb9a0fce500e887000000d9"
    "442410d864241c51dec9d8442420d91c24e879d1ffff88c289f1ff57fc83c71481fff84e4f007cad6a035f0fb6971c6e"
    "0e00520fbe041383f8647c036a64580fbe4c150083f9647c036a645929c85150e825faffff0fb7c05a0fafc2c1f81059"
    "01c85a8804164f79c2c6460806e9e8010000b9a0fce500e8931df6ffd95c2418bfb44c4f00c3e8841df6ffd8642418d8"
    "0d6c694e00d8442418c3cc3b4e515051528b4d008b5504394210750f39f2740b508b42143b461458f9740683c254e2e7"
    "f85a59c352538b4e2a30e983e1038d1c85000000006a045f8d040b6603059d4f4f008b55548b04c24f740de8afffffff"
    "73064183e103ebe08946105b5ac3e8aaf9ffff6a048b4610e892ffffff731bff0c2478160fb70d9f4f4f00e84ef9ffff"
    "89d78b04fb894610ebdb59c383fe64730a83fe5b720583f83c73068bb0901b5200e936641d00e82ff9ffffc1e81e0fb6"
    "4e358d04888b0d1829b7003b4108732e6bc05403410c8b402033462025007c00003146208b462025007c00003d003c00"
    "000f93c0c0e00680660c3f08460ce9dffeffff510fb74704662b0784ff780980fb09730501c8d1e891e8c0f8ffff3b14"
    "24731db00838d873170fb64703d1e86bc80bc1e90529d04839c819c030f8d0e059c3")
CODE_C_GRADE = bytes.fromhex(
    "e87101000089d9ff178944241cdb44241cd95c241089e9ff178944241cdb44241cd95c241cb9a0fce500e887000000d9"
    "442410d864241c51dec9d8442420d91c24e879d1ffff88c289f1ff57fc83c71481fff84e4f007cad6a025f0fb6971d6e"
    "0e00520fbe041383f8647c036a64580fbe4c150083f9647c036a645929c85150e825faffff0fb7c05a0fafc2c1f81059"
    "01c85a8804164f79c2c6460806e9e8010000b9a0fce500e8931df6ffd95c2418bfb44c4f00c3e8841df6ffd8642418d8"
    "0d6c694e00d8442418c3cccc4e515051528b4d008b5504394210750f39f2740b508b42143b461458f9740683c254e2e7"
    "f85a59c352538b4e2a30e983e1038d1c85000000006a045f8d040b6603059d4f4f008b55548b04c24f740de8afffffff"
    "73064183e103ebe08946105b5ac3e8aaf9ffff6a048b4610e892ffffff731bff0c2478160fb70d9f4f4f00e84ef9ffff"
    "89d78b04fb894610ebdb59c383fe64730a83fe5b720583f83c73068bb0901b5200e936641d00e82ff9ffffc1e81e0fb6"
    "4e358d04888b0d1829b7003b4108732e6bc05403410c8b402033462025007c00003146208b462025007c00003d003c00"
    "000f93c0c0e00680660c3f08460ce9dffeffff510fb74704662b0784ff780980fb09730501c8d1e891e8c0f8ffff3b14"
    "24731db00838d873170fb64703d1e86bc80bc1e90529d04839c819c030f8d0e059c3")
CODE_C_FACES = bytes.fromhex(
    "e87101000089d9ff178944241cdb44241cd95c241089e9ff178944241cdb44241cd95c241cb9a0fce500e886000000d9"
    "442410d864241c51dec9d8442420d91c24e879d1ffff88c289f1ff57fc83c71481fff84e4f007cad6a025f0fb6971d6e"
    "0e00520fbe041383f8647c036a64580fbe4c150083f9647c036a645929c85150e825faffff0fb7c05a0fafc2c1f81059"
    "01c85a8804164f79c2c6460806e9e8010000e803faffff3c0a19c089442418bfb44c4f00c3e8851df6fff64424180174"
    "0ad9e8dec1d80d84414e00c34e515051528b4d008b5504394210750f39f2740b508b42143b461458f9740683c254e2e7"
    "f85a59c352538b4e2a30e983e1038d1c85000000006a045f8d040b6603059d4f4f008b55548b04c24f740de8afffffff"
    "73064183e103ebe08946105b5ac3e8aaf9ffff6a048b4610e892ffffff731bff0c2478160fb70d9f4f4f00e84ef9ffff"
    "89d78b04fb894610ebdb59c383fe64730a83fe5b720583f83c73068bb0901b5200e936641d00e82ff9ffffc1e81e0fb6"
    "4e358d04888b0d1829b7003b4108732e6bc05403410c8b402033462025007c00003146208b462025007c00003d003c00"
    "000f93c0c0e00680660c3f08460ce9dffeffff510fb74704662b0784ff780980fb09730501c8d1e891e8c0f8ffff3b14"
    "24731db00838d873170fb64703d1e86bc80bc1e90529d04839c819c030f8d0e059c3")
# b81 league-aging's first revision (job/b81-league-aging up to 0b9b4a92d, the paired-r2 candidate discs): GEN1 with
# region C = one grade per prospect, g + 0.35 (u - 0.5) clamped, blue-chips (g + 1) / 2 (qsetup2 / qrand2 at the end of
# region C). Read as previous ("gen1_aging"); upgrade_xbe takes it like GEN1 (the same table layout and region D).
CODE_C_GEN1_AGING = bytes.fromhex(
    "e87101000089d9ff178944241cdb44241cd95c241089e9ff178944241cdb44241cd95c241cb9a0fce500e886000000d9"
    "442410d864241c51dec9d8442420d91c24e879d1ffff88c289f1ff57fc83c71481fff84e4f007cad6a025f0fb6971d6e"
    "0e00520fbe041383f8647c036a64580fbe4c150083f9647c036a645929c85150e825faffff0fb7c05a0fafc2c1f81059"
    "01c85a8804164f79c2c6460806e9e8010000e803faffff50e916010000cccccccccccccccce8851df6ffd82584414e00"
    "d80d4c6f0e00e91b010000cc4e515051528b4d008b5504394210750f39f2740b508b42143b461458f9740683c254e2e7"
    "f85a59c352538b4e2a30e983e1038d1c85000000006a045f8d040b6603059d4f4f008b55548b04c24f740de8afffffff"
    "73064183e103ebe08946105b5ac3e8aaf9ffff6a048b4610e892ffffff731bff0c2478160fb70da04f4f00e84ef9ffff"
    "89d78b04fb894610ebdb59c383fe64730a83fe5b720583f83c73068bb0901b5200e936641d00e82ff9ffffc1e81e0fb6"
    "4e358d04888b0d1829b7003b4108732e6bc05403410c8b402033462025007c00003146208b462025007c00003d003c00"
    "000f93c0c0e00680660c3f08460ce9dffeffffb9a0fce500e8721cf6ff583c0a730ad9e8dec1d80d84414e00d95c2418"
    "bfb44c4f00c3d8442418d9eedbe9dac1ddd9d9e8dbe9dbc1ddd9c33333b33e")

CODE_B = bytes.fromhex(
    "89068b2d1829b7008b5d548b4d5083c3048b4614e8d3f7ffff897c241431d239cf732289f8c1e8020fb68008504f0089"
    "f983e10301c9d3e883e0030fbe90744f4f008b4d508954241083eb048b4610e898f7ffffe80dfeffff8b03668b00663b"
    "05a44f4f00752289f8c1e0050fb70d9f4f4f0031d2f7f183f81f77120fbe90544f4f0001542410eb05834c2414ff0fb6"
    "463583f810770b0fbe80404f4f00014424108b4424100580000000c1f803790231c083f81f7602b01f0fb6b8784f4f00"
    "e81df7ffff0fb6c039f819ffe811f7ffffba9c4f4f0031c94131db85ff7408ba984f4f00b104433a02720543424975f7"
    "0fb6462a31d23c4a7606423c7d720142e964df4000")
CODE_D = bytes.fromhex(
    "895c24108b442414662b05a24f4f0083f803731931c93c020f93c18a99514f4f00895c24108d5906e8961dbfff8d3c5b"
    "01d78d3cbda64f4f00e83b17bfff3c046a305b18ff0fb74f0280e501e8411ebfff722180fb30750c8d0489c1e80429c1"
    "39ca7310895424140fb70701d0e82017bfff7504fecb75cd668946068b0d34514f00e302ffd18b4e1881e17efcffff8b"
    "442410c1e00709c10fb64703d1e839442414730141894e185f5e5d5b83c408c20400")
# b780 GEN1 (SOFTDRINK v0.9 and the beta-81 candidates up to c4406481b): the zone redraw on a row's first draw only, the
# table fields at their old offsets. These read "previous" (source: git show c4406481b:tools/b77/rh1_rookie_faces.S).
CODE_A_GEN1 = bytes.fromhex(
    "e9e900000051e8060000005931d2f7f1c3b9a0fce500e94b23f6ff31ff39cf73083904fb740347ebf4c38b4d008b5504"
    "85c9740c66394206740983c25449ebf083c901c30fb705a04f4f0039c7722e39cf732a663b3d9d4f4f00730de8b0ffff"
    "ff8405a24f4f0074140fb70da04f4f00e890ffffff89d78b04fb894610c3500fb6d40fb6c001d00fb654240201d0807c"
    "240304730505800100005a0fb6d50fafc2c1e80a0fb6c901c8c32850460e007a4212166c4510096f43111241440c1d44"
    "440d1d44440d1a5f420d4051450b4d3d490b374a450d3949450d8834490987514a08825d4b097177480a4b4e480b0fb6"
    "7e358d3cbd94680e00e813ffffff50668b0fe877ffffff88462ae802ffffff5ac1e00888d00d000000ff668b4f02e85b"
    "ffffff88462b6a0759e8d7feffff01d2806622f1085622eb00")
CODE_C_GEN1 = bytes.fromhex(
    "e87101000089d9ff178944241cdb44241cd95c241089e9ff178944241cdb44241cd95c241cb9a0fce500e886000000d9"
    "442410d864241c51dec9d8442420d91c24e879d1ffff88c289f1ff57fc83c71481fff84e4f007cad6a025f0fb6971d6e"
    "0e00520fbe041383f8647c036a64580fbe4c150083f9647c036a645929c85150e825faffff0fb7c05a0fafc2c1f81059"
    "01c85a8804164f79c2c6460806e9e8010000e803faffff3c0a19c089442418bfb44c4f00c3e8851df6fff64424180174"
    "0ad9e8dec1d80d84414e00c34e515051528b4d008b5504394210750f39f2740b508b42143b461458f9740683c254e2e7"
    "f85a59c352538b4e2a30e983e1038d1c85000000006a045f8d040b6603059d4f4f008b55548b04c24f740de8afffffff"
    "73064183e103ebe08946105b5ac3e8aaf9ffff6a048b4610e892ffffff731bff0c2478160fb70da04f4f00e84ef9ffff"
    "89d78b04fb894610ebdb59c383fe64730a83fe5b720583f83c73068bb0901b5200e936641d00e82ff9ffffc1e81e0fb6"
    "4e358d04888b0d1829b7003b4108732e6bc05403410c8b402033462025007c00003146208b462025007c00003d003c00"
    "000f93c0c0e00680660c3f08460ce9dffeffff")
CODE_B_GEN1 = bytes.fromhex(
    "89068b2d1829b7008b5d548b4d5083c3048b4614e8d3f7ffff897c241431d239cf732289f8c1e8020fb68008504f0089"
    "f983e10301c9d3e883e0030fbe90744f4f008b4d508954241083eb048b4610e898f7ffffe80dfeffff8b03668b00663b"
    "05a54f4f00752289f8c1e0050fb70da04f4f0031d2f7f183f81f77120fbe90544f4f0001542410eb05834c2414ff0fb6"
    "463583f810770b0fbe80404f4f00014424108b4424100580000000c1f803790231c083f81f7602b01f0fb6b8784f4f00"
    "e81df7ffff0fb6c039f819ffe811f7ffffba9c4f4f0031c94131db85ff7408ba984f4f00b104433a02720543424975f7"
    "0fb6462a31d23c4a7606423c7d720142e964df4000")
CODE_D_GEN1 = bytes.fromhex(
    "895c24108b442414662b05a34f4f0083f803731931c93c020f93c18a99514f4f00895c24108d5906e8961dbfff8d3c5b"
    "01d78d3cbda84f4f006a185b0fb74f0280e501e82517bfff80fb18750c8d0489c1e80429c139ca7310895424140fb707"
    "01d0e82b17bfff75034b75d0668946068b0d34514f00e302ffd18b4e1881e17efcffff8b442410c1e00709c10fb64703"
    "d1e839442414730141894e185f5e5d5b83c408c20400")
# b780 (a player: "Wei Chen" in almost every class): the rare first name was pool[RFIRST0 + 4 * rare + (college & 3)],
# and the college's low bits barely vary, so Chen was nearly always Wei; it now uses (weight ^ height) & 3 of the body
# region A just rolled. Beta-79 / SOFTDRINK v0.8 executables carry the old region D: they read "previous".
CODE_D_B779 = bytes.fromhex(
    "895c24108b442414662b05a34f4f0083f803732c31c93c020f93c18a99514f4f00895c24108d59068b0e83e1038d0481"
    "6603059d4f4f008b4d548b0cc1894e108d3c5b01d78d3cbda84f4f006a185b0fb74f0280e501e81217bfff80fb18750c"
    "8d0489c1e80429c139ca7310895424140fb70701d0e81817bfff75034b75d0668946068b4e1881e17efcffff8b442410"
    "c1e00709c10fb64703d1e839442414730141894e185f5e5d5b83c408c20400")

# The shipped region B (beta-79 / v0.8 and the v0.9 RC): nickfix without the same-full-name check (b780 GEN1 Q85).
CODE_B_RF3 = bytes.fromhex(
    "89068b2d1829b7008b5d548b4d5083c3048b4614e8d3f7ffff897c241431d239cf732289f8c1e8020fb68008504f0089"
    "f983e10301c9d3e883e0030fbe90744f4f008b4d508954241083eb048b4610e898f7ffffe8bcf7ffff8b03668b00663b"
    "05a54f4f00752289f8c1e0050fb70da04f4f0031d2f7f183f81f77120fbe90544f4f0001542410eb05834c2414ff0fb6"
    "463583f810770b0fbe80404f4f00014424108b4424100580000000c1f803790231c083f81f7602b01f0fb6b8784f4f00"
    "e81df7ffff0fb6c039f819ffe811f7ffffba9c4f4f0031c94131db85ff7408ba984f4f00b104433a02720543424975f7"
    "0fb6462a31d23c4a7606423c7d720142e964df4000")
# The first v0.9 release candidate (b780 before GEN1): region C without rarefirst, region D with the first name
# inline ((weight ^ height) & 3 only, so two prospects with one rare surname could share a first name).
CODE_C_RF3 = bytes.fromhex(
    "e89e00000089d9ff178944241cdb44241cd95c241089e9ff178944241cdb44241cd95c241cb9a0fce500e887000000d9"
    "442410d864241c51dec9d8442420d91c24e879d1ffff88c289f1ff57fc83c71481fff84e4f007cad6a025f0fb6971e6e"
    "0e00520fbe041383f8647c036a64580fbe4c150083f9647c036a645929c85150e825faffff0fb7c05a0fafc2c1f81059"
    "01c85a8804164f79c2b9a0fce500e962010000e802faffff3c0a19c089442418bfb44c4f00c3e8841df6fff644241801"
    "740ad9e8dec1d80d84414e00c34e5150")
CODE_D_B780RC = bytes.fromhex(
    "895c24108b442414662b05a34f4f0083f803732f31c93c020f93c18a99514f4f00895c24108d59068b4e2a30e983e103"
    "8d04816603059d4f4f008b4d548b0cc1894e108d3c5b01d78d3cbda84f4f006a185b0fb74f0280e501e80f17bfff80fb"
    "18750c8d0489c1e80429c139ca7310895424140fb70701d0e81517bfff75034b75d0668946068b4e1881e17efcffff8b"
    "442410c1e00709c10fb64703d1e839442414730141894e185f5e5d5b83c408c20400")

# b780 GEN1 colleges (module docstring).  The retail pick (0xE6F56..0xE7019): frand * 100 against the shared .rdata
# floats 35 / 65 / 86 / 96 picks one of five row bands, then a college uniformly inside it (RETAIL_COLLEGE_BANDS: the
# table's 2004 conference order).  Q84 replaces the whole block with COLLEGE_CODE: COLLEGE_TABLE (a 4-bit n per row,
# low nibble first, weight n * n) and a 62-byte pick (rand * COLLEGE_TOTAL >> 32, walk the rows; past the live table:
# no college, as retail's bounds check).  Region C's tail does the block's first retail instruction (the type byte).
COLLEGE_VA, COLLEGE_END = 0xE6F56, 0xE7019
COLLEGE_RETAIL = bytes.fromhex(
    "c6460806e8311cf6ffd80dac5c4e00d95c241cd944241cd81d4c6c4e00dfe0f6c4057a0933dbbf0c000000eb66d94424"
    "1cd81d1c0f4f00dfe0f6c4057a0cbb0d000000bf2b000000eb49d944241cd81d28594f00dfe0f6c4057a0cbb2c000000"
    "bf53000000eb2cd944241cd81d58694e00dfe0f6c4057a0cbb54000000bf85000000eb0f8b151829b7008b7a20bb8600"
    "00004fb9a0fce500e85d1bf6ff2bfb33d247f7f703d383faff741685d27c12a11829b7003b50207d088b40248d04d0eb"
    "0233c0")
COLLEGE_ROWS = 266                                  # the college table of every shipped roster and save
COLLEGE_TABLE_BYTES = COLLEGE_ROWS // 2
COLLEGE_CODE = bytes.fromhex(
    "7b6a895787b87d58cf87675797b8c78a98788756641343737477632253432242335663252749ab77679aa69ec98e0ba8"
    "6a354463393444135c242342242233133215221112322221212243231214212122231412512212212a22142221012162"
    "22321332222122231122542322321222541113321222216324222223133122232321120000e81bf8ffffb9141b0000f7"
    "e131ff89f8d1e80fb680566f0e007303c1e80483e00f0fafc029c2720347ebe38b0d1829b70031c03b792073068b4124"
    "8d04f8")
COLLEGE_TABLE = COLLEGE_CODE[:COLLEGE_TABLE_BYTES]
COLLEGE_TOTAL = 6932                                # sum of n * n over COLLEGE_TABLE (an imm32 in COLLEGE_CODE)
COLLEGE_BAND_WEIGHTS = (0.35, 0.30, 0.21, 0.10, 0.04)
RETAIL_COLLEGE_BANDS = ((0, 12), (13, 43), (44, 83), (84, 133), (134, COLLEGE_ROWS - 1))
OLE_MISS, MISSISSIPPI, NO_COLLEGE = 93, 176, 187    # one school under two names: prospects get row 176, where most
                                                    # 2026 players are; row 187 is "None"
JOKE_COLLEGES = (262, 263, 264, 265)                # the original's celebrity players' schools: never a prospect's
# The block before them (released v0.9 and the beta-81 test discs): each of the four rows had weight 1 of 6936.
COLLEGE_CODE_JOKES = (COLLEGE_CODE[:131] + b"\x11\x11" + COLLEGE_CODE[133:COLLEGE_TABLE_BYTES + 6]
                      + struct.pack("<I", 6936) + COLLEGE_CODE[COLLEGE_TABLE_BYTES + 10:])


def college_weights() -> list[int]:
    """The per-row weights of COLLEGE_TABLE (n * n)."""
    return [((COLLEGE_TABLE[i >> 1] >> (4 * (i & 1))) & 15) ** 2 for i in range(COLLEGE_ROWS)]


def college_odds(rows: int = COLLEGE_ROWS) -> list[float]:
    """P(college row) of the class generator's pick (b780 GEN1 Q84)."""
    weights = college_weights()[:rows]
    return [w / COLLEGE_TOTAL for w in weights]


def retail_college_odds(rows: int = COLLEGE_ROWS) -> list[float]:
    """P(college row) of the retail band pick (for comparisons)."""
    odds = [0.0] * rows
    for k, ((lo, hi), weight) in enumerate(zip(RETAIL_COLLEGE_BANDS, COLLEGE_BAND_WEIGHTS)):
        hi = rows - 1 if k == 4 else hi
        for i in range(lo, hi + 1):
            odds[i] += weight / (hi - lo + 1)
    return odds


# b780 GEN1 Q81: the hair style from the drawn face (the owner 23:05). Region D calls the helper through HAIRPTR (the last
# four bytes of the table span, 0 = not installed) right after it stores the portrait id. The helper and its table
# (a 4-bit hair style per bank portrait id from HAIR_BASE, low nibble first; data/nfl2k5_rookie_faces/hair.json) live
# in one late allocator owner, installed only when the Hair styles owner is on (so 64 MB builds, which turn Hair styles
# off, never take it).
HAIR_JSON = DATA_DIR / "hair.json"
LOOKS_JSON = DATA_DIR / "looks.json"      # b81 prospect heads: what each bank face looks like, for menus and the head bank
SCHEMA_LOOKS = "nfl2k5_rookie_faces_looks/v1"
#: field -> (lowest bit, bits, names); a name's place is its value
LOOK_FIELDS = {
    "tone": (0, 3, ("0", "1", "2", "3", "4", "5")),
    "build": (3, 2, ("lean", "medium", "heavy")),
    "beard": (5, 3, ("none", "stubble", "mustache", "goatee", "short beard", "full beard", "long beard", "other")),
    "hair": (8, 4, ("bald", "buzz cut or waves", "short", "medium or wavy", "long loose", "curly top",
                    "high-top or mohawk", "afro", "twists or short locs", "cornrows", "box braids", "hanging locs",
                    "tied up", "mullet", "thinning", "other")),
    "age": (12, 2, ("21-22", "23-24", "25 or older", "unknown")),
    "colour": (14, 2, ("dark", "blond or light", "red", "dyed")),
}
SCHEMA_HAIR = "nfl2k5_rookie_faces_hair/v1"
HAIR_OWNER = "nfl2k5_rookie_faces_hair"
HAIR_TABLE_AT = 0x33                                # the table's offset in the allocation (right after the 51-byte helper)
HAIR_SIZE = 0x880                                   # 2,176 bytes: helper + 2,125 table bytes. The released v0.9 reserved
                                                    # exactly this much, so its discs are updated in place: never larger
#: the helper of the released v0.9 and the beta-81 candidates before b81's hair numbers (42 bytes, its table at 0x30, 697
#: faces with a style): sha256 of its 2,176 bytes with the table address (4 bytes at 22) zeroed. It reads "previous".
HAIR_V09_SHA256 = "79bc2b44e6432779f3a77b4e316fb02a0dfc87b2bcc013f329037148903b39ae"
HAIR_V09_OPERAND, HAIR_V09_TABLE_AT = 22, 0x30
#: b81 Guardian Caps (12/22): about 1 draft prospect in 50 wears one too, picked at random. The same
#: helper sets the wearer bit, +0x53 bit 5. Who wears one follows from his portrait number, so the game's own random numbers
#: stay as they are and a man keeps his answer for good. The bit is only read where the Guardian Cap option is on. The room
#: comes from the end of the table: the last faces have no style, and a byte of zeros there is not stored.
CAP_TABLE_AT = 0x5C                                 # the table's offset with the cap code in front of it
CAP_BIT = 0x20
CAP_NO_POSITIONS = 3                                # the first three position codes (QB, K, P) never wear one
CAP_FACTOR, CAP_LIMIT = 0x9E37, 1456                # wears one: (portrait * factor) mod 65536 < limit: 2.2 % of the
                                                    # others, about 2 % of a whole class
HAIR_REQUESTS = ((HAIR_OWNER, "code", HAIR_SIZE, 16),)
HAIRPTR_VA = 0x4F5134                               # TABLE_END - 4
HAIR_STYLE_MAX = 12                                 # nfl2k5_hair_styles: 0 retail .. 12
#: b81: the 4-bit codes 13..15 are the hair numbers 1..3 of roster +0x09 bits 0-4 (medium locs, afro, twists), which
#: win over +0x0D where the disc has their models; +0x0D gets the older style that is near enough (HAIR_NEAR, the values
#: of nfl2k5_hair_styles.record_values), so nobody is bald without them. hair.json lists them under "numbers".
HAIR_NUMBER_MAX = 3
HAIR_NEAR = {1: 3, 2: 6, 3: 3}

# b780 GEN1 helper entry points inside region C (from the .S link map; tests run them on their own)
HELPER_VA = dict(taken=0xE6E20, rarefirst=0xE6E45, namefix=0xE6E7F, dlwrap=0xE6EAD, gearsetup=0xE6EC7,
                 collegepick=0xE6FDB)

# b780 GEN1 Q83: FUN_002BD260's jersey walk, past the top of his range, wraps to the bottom (mov esi, [eax+0x521B90]);
# the hook sends it to dlwrap (region C), which lets a DT or DE walking up from his own 90s number reach 99 first.
JERSEY_HOOK_VA = 0x2BD2F7
JERSEY_RETAIL, JERSEY_PATCHED = bytes.fromhex("8bb0901b5200"), bytes.fromhex("e9b19be2ff90")


# b780 GEN1 draft numbers: FUN_00325B50 (a drafted player joins his club) pushes keep = 0 for the jersey routine
# 0x2BD260 (lowest free number of the position's range); keep = 1 starts the same walk at his own number.
NUMBER_VA = 0x325B61
NUMBER_RETAIL, NUMBER_PATCHED = bytes.fromhex("6a00"), bytes.fromhex("6a01")

# b780 (HUNT3, Q10): the Franchise Show (MyNFL's weekly show, franchise_show.iff) binds its player photos through its own
# context WRAPUP_PORTRAIT, registered at 0x28FBFB with the UTF-16 record name at 0xE92FA4 (its only reference,
# 0x28FC0B).  Pointed at the retail record, every bank face and every created real player's headshot was "nophoto" on
# the show's boards while the Player Card showed it.  The same record as the PORTRAIT context now (names are hashed
# upper case, so "portrai2.iff" is RECORD_NAME); the show's record grows 19,872 -> 55,128 bytes on the main game heap
# while the show runs (the show frees the frontend's PORTRAIT copy of the same record first and reloads it at exit).
WRAPUP_STRING_VA = 0xE92FA4
WRAPUP_RETAIL, WRAPUP_PATCHED = "portrait.iff".encode("utf-16-le"), "portrai2.iff".encode("utf-16-le")

# table layout (offsets from TABLE_VA)
T_POS, T_TONES, T_FIRST, T_LASTCODE, T_SIG = 0x00, 0x11, 0x14, 0x34, 0x38
T_TCB, T_TCO, T_RFIRST0 = 0x58, 0x5C, 0x5D
T_NICK0, T_NICKMASK, T_RS0 = 0x5F, 0x61, 0x62   # b81 rookie-faces: NICK0..BUCKETS moved down (0x60, 0x62, 0x63, 0x65,
T_CANARY = 0x64                # 0x68 before) to make room for T_ROWEND
                               # T_CANARY: UTF-16 first letter of pool first name 0: an older save's own pool keeps its name
                               # term neutral
T_BUCKETS, T_LASTBITS = 0x66, 0xC8
T_ROWEND = T_BUCKETS + 4 * 24  # u16: the id after the last row (a row's rare tail ends at the next row's first id)
BUCKETS = 18                  # tone 0..5 x build 0..2, bucket = tone * 3 + build
ROWS = 24                     # + the rare rows: 18 + 3 * group + build (group 0 East Asian, 1 South Asian)
ROW_COUNT_MAX = 511           # row word = count | hanging << 9
ROW_HANGING_MAX = 127
POOL_COUNT = 485
# b778-rh2 rare groups (10/22):
# three surnames at adjacent pool rows, drawn like any other surname (1/485 each per prospect), carry their
# own face rows and a fitting first name (four per surname at the pool tail, never drawn otherwise).
RARE_SURNAMES = ("Nguyen", "Chen", "Patel")         # East, East, South (US Census 2010: 96.5 / 96.1 / 94.8 % Asian)
RARE_FIRSTS = ("Minh", "Tuan", "Huy", "Vinh",       # Nguyen
               "Wei", "Jun", "Ming", "Hao",          # Chen
               "Raj", "Nikhil", "Ravi", "Neil")      # Patel
RARE_GROUPS = ("east", "south")
RARE_TONES = (1, 2)            # generic-head tone of the East / South rows
RS0_OFF = 0x8000              # T_RS0 when the pool has no rare surnames: no surname index matches
# Portrait ids: u16 at player +0x06, formatted "%04d" (so 10000..65535 print five digits) into 16-byte stack buffers by
# the only three portrait loaders (0xE7170 player, 0xE71E0, 0xE7240; 25 + 7 + 2 call sites, no other consumer), then
# looked up by name hash; a missing name falls back to "nophoto".  No code compares a portrait id with 9999/10000, and
# shipped rosters already carry ids from 21696 up (shown as "nophoto").  b778-rh2 puts the bank in 10000..21695: one
# free contiguous run, clear of every 4-digit id other options and players use.
ID_MIN, ID_END = 1000, 21696

POSITIONS = ("QB", "K", "P", "WR", "CB", "FS", "SS", "HB", "FB", "TE", "OLB", "ILB", "C", "G", "T", "DT", "DE")
# P(Black | position): TIDES, "The 2013 Racial and Gender Report Card: National Football League" (2012 season),
# Tables 14 (offense) and 15 (defense) and the special-teams table; QB blended toward 2023, when 14 Black
# quarterbacks started in Week 1 (CBS Sports, 2023-09-10); FB is not tabled: the RB/TE midpoint.
P_BLACK = dict(QB=0.35, K=0.02, P=0.02, WR=0.87, CB=0.97, FS=0.83, SS=0.83, HB=0.92, FB=0.45, TE=0.38,
               OLB=0.70, ILB=0.70, C=0.18, G=0.46, T=0.57, DT=0.79, DE=0.80)
# Tone (the generic heads' six skins) given the coin: Black players span the light-brown (mixed, light-skinned) head 1
# to the darkest head 5; the others are white (head 0) or Hispanic / Pacific Islander / other (head 1).
TONE_BLACK = (0.0, 0.27, 0.31, 0.26, 0.16)        # tones 1..5 (none on head 1: its tan reads as Hispanic or Pacific Islander)
TONE_OTHER = (0.82, 0.18)                         # tones 0..1
LEAN_MAX_LB = 224             # nflverse combine weights 2015-2025: lean < 225 (WR, CB, S, most RB/QB, K)
HEAVY_MIN_LB = 275            # heavy >= 275 (OL, DT, a third of DE); medium in between (LB, TE, FB, edge)
WEIGHT_BASE = 150             # player +0x2A = weight - 150
NICKMASK = 7                  # keep a drawn nickname one time in eight
UNITS = 16                    # table logits are 1/16 nat


# b779-rf3 prospect bodies.  Retail draws weight and height each uniformly and independently between the position's two
# secondary template records (SOFTDRINK v0.7: EDGE 245..320 lb x 72..78 in, a 300 lb 6'0" edge was ordinary).  Region A
# now draws value = lo + (c * S) >> 10 with S the sum of three random bytes (mean 382.5, sd 128: a bell from -3 to +3 sd,
# so c = 8 sd), weight and height sharing one byte (correlation 1/3; nflverse within-position r is 0.17..0.70), and
# 1 weight draw in 64 (OUTLIER_K / 256) adds OUTLIER_ADD to S: a heavy outlier centred on +3 sd (the occasional 260 lb
# back or 290 lb edge).  The table is in the code (region A), so old franchise saves get it too; the templates and every
# rating are untouched.  (lo, c) per position were fitted so that the exact distribution of the native draw, outliers
# included, has the mean and sd of the nflverse combine measurements (combine.csv, sha256 5648886b1bb9de8a...,
# https://github.com/nflverse/nflverse-data/releases/tag/combine; position labels and seasons as noted).
# Columns: weight lo (lb - 150), weight c, height lo (in), height c, then the target mean / sd lb, mean / sd in, n.
BODY = {
    "QB": ( 40,  80, 70, 14,  219.9, 10.6, 74.61, 1.84, 192),  # QB 2015-26
    "K": (  0, 122, 66, 18,  195.5, 18.8, 72.07, 2.25,  54),  # K 2015-26
    "P": ( 22, 108, 69, 16,  212.6, 14.5, 74.42, 2.00,  60),  # P 2015-26
    "WR": (  9, 111, 67, 17,  200.6, 14.8, 72.84, 2.28, 572),  # WR 2015-26
    "CB": ( 18,  65, 68, 12,  192.2,  8.7, 71.89, 1.65, 420),  # CB 2015-26
    "FS": ( 29,  68, 68, 13,  204.3,  9.1, 72.35, 1.55, 255),  # S+SAF 2015-26
    "SS": ( 29,  68, 68, 13,  204.3,  9.1, 72.35, 1.55, 255),  # S+SAF 2015-26
    "HB": ( 26,  95, 66, 13,  211.6, 12.8, 70.39, 1.86, 353),  # RB 2015-26
    "FB": ( 64,  81, 69, 11,  244.4, 10.8, 72.54, 1.46, 122),  # FB 2000-26
    "TE": ( 77,  61, 73, 11,  249.6,  8.0, 76.38, 1.41, 242),  # TE 2015-26
    "OLB": ( 55,  74, 69, 13,  232.5,  9.9, 73.53, 1.61, 174),  # LB 2021-26
    "ILB": ( 57,  73, 69, 13,  234.2,  9.6, 73.42, 1.55, 238),  # LB 2021-26 + ILB 2015-18
    "C": (136,  52, 73,  9,  305.2,  7.0, 75.73, 1.14,  90),  # C 2015-26
    "G": (135,  81, 74,  8,  315.3, 10.7, 76.46, 1.18, 169),  # OG+G 2015-26
    "T": (130,  93, 75,  9,  314.9, 12.5, 77.77, 1.25, 268),  # OT 2015-26
    "DT": (113, 119, 72, 10,  307.6, 16.0, 75.27, 1.48, 246),  # DT 2015-26
    "DE": ( 75,  78, 72, 11,  254.2, 10.2, 75.69, 1.32, 196),  # EDGE 2018-26
}
BODY_TABLE_VA = 0xE6894       # the 68 table bytes inside region A (label bodytab in the .S)
OUTLIER_K, OUTLIER_ADD = 4, 384
ZONE_NUM, ZONE_SHIFT = 5, 4   # region D: a first draw in the last (5 * ordinary) >> 4 ordinary faces is drawn again
# b81 rookie-faces: each row's homely / ugly / extreme tail (RARE_LOOKS, last in the review's order) is drawn only by a rare-face
# prospect, RAREK in 256, decided by one random byte per prospect; the row word counts the ordinary faces before the
# tail.  The last (HANGING_RARE_NUM * hanging) >> 5 hanging-hair faces (where the row's homely and ugly hanging faces sit,
# the native Dreads rule keeps hanging faces first) go the same way while more than LASTTRIES tries are left.  Of the
# TRIES draws (a face a player already wears is drawn again), the last LASTTRIES take any face they draw, an ordinary
# prospect's from his ordinary faces and the first half of the rare tail (the review's order puts homely first, so
# mostly homely: 333 homely and 43 ugly-labelled faces, the ugly ones in 11 of the 24 rows): only a row whose ordinary
# faces are all worn (a fully generated league: white, tone-3 and tone-4 heavy rows) then gives one of those instead of
# a face a player already wears.
RAREK = 4
TRIES, LASTTRIES = 48, 8                     # immediates in region D / pick (were 24 tries)
HANGING_RARE_NUM = 11
RARE_LOOKS = ("homely", "ugly", "extreme")


def body_table() -> bytes:
    return bytes(v for pos in POSITIONS for v in BODY[pos][:4])


def zone_start(count: int) -> int:
    """First index of the plainest (5 * count) >> 4 of ``count`` ordinary faces (a first draw there is drawn again)."""
    return count - ((ZONE_NUM * count) >> ZONE_SHIFT)


def rare_tail(bank: Mapping[str, Any], b: int) -> int:
    """b81 rookie-faces: row b's rare tail, the run of RARE_LOOKS faces at its end (after its hanging faces); a row
    given without faces (a test layout) may name it as ``rare``."""
    row = bank["buckets"][b]
    if "rare" in row or not bank.get("faces"):
        return int(row.get("rare", 0))
    looks = {f["id"]: f.get("look") for f in bank["faces"] if f.get("id") is not None}
    tail = 0
    while tail < row["count"] - row["hanging"] and looks[row["start"] + row["count"] - 1 - tail] in RARE_LOOKS:
        tail += 1
    return tail


def hanging_rare(hanging: int) -> int:
    """b81 rookie-faces: how many of a row's last hanging-hair faces only a rare-face prospect draws."""
    return (HANGING_RARE_NUM * hanging) >> 5


class RookieFacesError(ValueError):
    """A foreign layout, an unexpected disc or a failed read-back."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RookieFacesError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------------------------------------ data files
def load_names(path: Path | None = None) -> dict[str, Any]:
    doc = json.loads(Path(path or NAMES_JSON).read_text(encoding="utf-8"))
    require(doc.get("schema") == SCHEMA_NAMES, "unknown rookie-face name odds document")
    return doc


def load_bank(path: Path | None = None) -> dict[str, Any]:
    doc = json.loads(Path(path or BANK_JSON).read_text(encoding="utf-8"))
    require(doc.get("schema") == SCHEMA_BANK, "unknown rookie-face bank document")
    require(len(doc["buckets"]) == ROWS, f"the bank needs {ROWS} rows")
    for b, row in enumerate(doc["buckets"]):
        if b < BUCKETS:
            require(row["tone"] * 3 + row["build"] == b and not row.get("group"), f"bucket {b} is out of order")
        else:
            g, build = divmod(b - BUCKETS, 3)
            require(row.get("group") == RARE_GROUPS[g] and row["build"] == build and row["tone"] == RARE_TONES[g],
                    f"rare row {b} is out of order")
        require(1 <= row["count"] <= ROW_COUNT_MAX and 0 <= row["hanging"] <= min(row["count"], ROW_HANGING_MAX),
                f"row {b} has a bad count")
        require(ID_MIN <= row["start"] and row["start"] + row["count"] <= ID_END, f"row {b} ids must stay in {ID_MIN}..{ID_END - 1}")
    rows = bank_ids(doc)
    drawn = [f["id"] for f in doc["faces"] if f.get("id") is not None]
    require(sorted(rows) == sorted(drawn), "every row id needs exactly one face")
    legacy = legacy_ids(doc)
    require(len(set(legacy)) == len(legacy) and not set(legacy) & set(rows), "legacy portrait ids must be unique")
    require(all(ID_MIN <= i < ID_END for i in legacy), f"legacy ids must stay in {ID_MIN}..{ID_END - 1}")
    return doc


def load_hair(path: Path | None = None, numbers: bool = False) -> dict[int, int]:
    """b780 GEN1 Q81: portrait id -> hair code for the bank faces that show hair: a style (nfl2k5_hair_styles numbering),
    or 12 + the hair number of +0x09. The numbers belong to the prospects' own heads (a shared head can have hair of its
    own painted on, which shows through); the build turns them on once it finds those heads and the hair models on the
    finished disc (apply_hair_numbers)."""
    doc = json.loads(Path(path or HAIR_JSON).read_text(encoding="utf-8"))
    require(doc.get("schema") == SCHEMA_HAIR, "unknown rookie hair document")
    out = {int(k): v for k, v in doc["styles"].items()}
    require(all(type(v) is int and 0 < v <= HAIR_STYLE_MAX for v in out.values()), "a hair style outside 1..12")
    more = {int(k): v for k, v in doc.get("numbers", {}).items()}
    require(all(type(v) is int and 0 < v <= HAIR_NUMBER_MAX for v in more.values()), "a hair number outside 1..3")
    return {**out, **{pid: HAIR_STYLE_MAX + v for pid, v in more.items()}} if numbers else out


def load_hair_numbers() -> dict[int, int]:
    """portrait id -> hair number of +0x09, the faces whose hair needs one of the newer models."""
    return {pid: v - HAIR_STYLE_MAX for pid, v in load_hair(numbers=True).items() if v > HAIR_STYLE_MAX}


def pack_look(**fields: int) -> int:
    """One face's label word (LOOK_FIELDS)."""
    require(set(fields) == set(LOOK_FIELDS), "a look needs every field")
    word = 0
    for name, (at, _bits, names) in LOOK_FIELDS.items():
        require(type(fields[name]) is int and 0 <= fields[name] < len(names), f"{name} is out of range")
        word |= fields[name] << at
    return word


def unpack_look(word: int) -> dict[str, int]:
    return {name: word >> at & (1 << bits) - 1 for name, (at, bits, _names) in LOOK_FIELDS.items()}


def look_table(bank: Mapping[str, Any] | None = None, path: Path | None = None) -> tuple[int, bytes]:
    """(first portrait id, one little-endian u16 per drawn portrait id): entry = portrait id - first."""
    base, count = hair_span(bank or load_bank())
    doc = json.loads(Path(path or LOOKS_JSON).read_text(encoding="utf-8"))
    require(doc.get("schema") == SCHEMA_LOOKS, "unknown prospect look document")
    require(doc["first"] == base and len(doc["looks"]) == count, "the prospect looks do not fit the bank")
    for word in doc["looks"]:
        require(type(word) is int and 0 <= word < 0x10000 and pack_look(**unpack_look(word)) == word, "a bad look word")
    return base, struct.pack(f"<{count}H", *doc["looks"])


def pack_look(**fields: int) -> int:
    """One face's label word (LOOK_FIELDS)."""
    require(set(fields) == set(LOOK_FIELDS), "a look needs every field")
    word = 0
    for name, (at, _bits, names) in LOOK_FIELDS.items():
        require(type(fields[name]) is int and 0 <= fields[name] < len(names), f"{name} is out of range")
        word |= fields[name] << at
    return word


def unpack_look(word: int) -> dict[str, int]:
    return {name: word >> at & (1 << bits) - 1 for name, (at, bits, _names) in LOOK_FIELDS.items()}


def look_table(bank: Mapping[str, Any] | None = None, path: Path | None = None) -> tuple[int, bytes]:
    """(first portrait id, one little-endian u16 per drawn portrait id): entry = portrait id - first."""
    base, count = hair_span(bank or load_bank())
    doc = json.loads(Path(path or LOOKS_JSON).read_text(encoding="utf-8"))
    require(doc.get("schema") == SCHEMA_LOOKS, "unknown prospect look document")
    require(doc["first"] == base and len(doc["looks"]) == count, "the prospect looks do not fit the bank")
    for word in doc["looks"]:
        require(type(word) is int and 0 <= word < 0x10000 and pack_look(**unpack_look(word)) == word, "a bad look word")
    return base, struct.pack(f"<{count}H", *doc["looks"])


def hair_span(bank: Mapping[str, Any]) -> tuple[int, int]:
    """(HAIR_BASE, count): the drawn portrait ids, one contiguous run."""
    ids = sorted(bank_ids(bank))
    require(ids == list(range(ids[0], ids[0] + len(ids))), "the drawn portrait ids must be one contiguous run")
    return ids[0], len(ids)


def hair_table(bank: Mapping[str, Any] | None = None, hair: Mapping[int, int] | None = None) -> bytes:
    bank = bank or load_bank()
    hair = load_hair() if hair is None else hair
    base, count = hair_span(bank)
    require(all(base <= pid < base + count for pid in hair), "a hair style for a portrait id the rows never draw")
    out = bytearray((count + 1) // 2)
    for pid, style in hair.items():
        k = pid - base
        out[k >> 1] |= style << (4 * (k & 1))
    require(HAIR_TABLE_AT + len(out) <= HAIR_SIZE, "the hair table outgrew its allocation")
    return bytes(out)


def wears_cap(portrait: int, position: int) -> bool:
    """Does the generated prospect with this portrait number and position code wear a Guardian Cap?"""
    return position >= CAP_NO_POSITIONS and (portrait * CAP_FACTOR) % 0x10000 < CAP_LIMIT


def _hair_code_without_caps(va: int, bank: Mapping[str, Any] | None = None, hair: Mapping[int, int] | None = None) -> bytes:
    """The helper of b81 before the Guardian Caps, only to know it again on a disc ("previous")."""
    bank = bank or load_bank()
    base, count = hair_span(bank)
    require(base < 0x10000 and count <= 0x10000 - base, "the drawn portrait ids must fit 16 bits")
    table = hair_table(bank, hair)
    code = (b"\x66\x2d" + struct.pack("<H", base)                     # sub ax, HAIR_BASE (a lower id wraps above count)
            + b"\x66\x3d" + struct.pack("<H", count)                  # cmp ax, count
            + bytes.fromhex("7328")                                   # jae done (the ret)
            + bytes.fromhex("0fb7c0")                                 # movzx eax, ax
            + bytes.fromhex("d1e8")                                   # shr eax, 1
            + bytes.fromhex("8a4401") + bytes([HAIR_TABLE_AT])        # mov al, [ecx + eax + table]
            + bytes.fromhex("7303c0e804")                             # jnc 1f; shr al, 4
            + bytes.fromhex("240f")                                   # 1: and al, 15
            + bytes.fromhex("3c0d720d")                               # cmp al, 13; jb 2f
            + bytes.fromhex("2403")                                   # and al, 3: 13, 14, 15 -> 1, 2, 3
            + bytes.fromhex("884609")                                 # mov [esi+0x09], al
            + bytes.fromhex("3c02b003750200c0")                       # cmp al, 2; mov al, 3; jne 2f; add al, al: HAIR_NEAR
            + bytes.fromhex("80660df0")                               # 2: and byte [esi+0x0D], 0xF0
            + bytes.fromhex("08460d")                                 # or [esi+0x0D], al
            + b"\xc3")                                               # done: ret
    require(len(code) <= HAIR_TABLE_AT, "the hair helper outgrew its slot")
    return (code + b"\xcc" * (HAIR_TABLE_AT - len(code)) + table).ljust(HAIR_SIZE, b"\xcc")


def hair_code(va: int, bank: Mapping[str, Any] | None = None, hair: Mapping[int, int] | None = None) -> bytes:
    """The rookie hair owner's bytes: ax = portrait id, ecx = this code's address (region D: mov ecx, [HAIRPTR]; call ecx)
    -> +0x53 bit 5 = Guardian Cap (wears_cap), +0x0D low nibble = his hair style, or +0x09 = his hair number and +0x0D the
    older style near it; the hair of ids outside the run is left alone; keeps ebx, ecx, edx, esi, edi, ebp.  The bytes do not
    depend on ``va``."""
    bank = bank or load_bank()
    base, count = hair_span(bank)
    require(base < 0x10000 and count <= 0x10000 - base, "the drawn portrait ids must fit 16 bits")
    table = hair_table(bank, hair).rstrip(b"\0")
    code = (bytes.fromhex("0fb7c0 50 69c0") + struct.pack("<I", CAP_FACTOR)      # movzx eax, ax; push eax; imul eax, eax, factor
            + b"\x80\x66\x53" + bytes([0xFF ^ CAP_BIT])                 # and byte [esi+0x53], ~bit
            + b"\x80\x7e\x35" + bytes([CAP_NO_POSITIONS - 1])         # cmp byte [esi+0x35], 2
            + bytes.fromhex("760a")                                   # jbe 1f
            + b"\x66\x3d" + struct.pack("<H", CAP_LIMIT)               # cmp ax, limit
            + bytes.fromhex("7304")                                   # jae 1f
            + b"\x80\x4e\x53" + bytes([CAP_BIT])                      # or byte [esi+0x53], bit
            + bytes.fromhex("58 2d") + struct.pack("<I", base)         # 1: pop eax; sub eax, HAIR_BASE (a lower id wraps)
            + b"\x3d" + struct.pack("<I", count)                      # cmp eax, count
            + bytes.fromhex("7330")                                   # jae done (the ret)
            + b"\x3d" + struct.pack("<I", 2 * len(table))             # cmp eax, stored codes
            + bytes.fromhex("7204 31c0 eb1e")                         # jb 2f; xor eax, eax; jmp 4f (the end of the table: 0)
            + bytes.fromhex("d1e8")                                   # 2: shr eax, 1
            + bytes.fromhex("8a4401") + bytes([CAP_TABLE_AT])         # mov al, [ecx + eax + table]
            + bytes.fromhex("7303c0e804")                             # jnc 3f; shr al, 4
            + bytes.fromhex("240f")                                   # 3: and al, 15
            + bytes.fromhex("3c0d720d")                               # cmp al, 13; jb 4f
            + bytes.fromhex("2403")                                   # and al, 3: 13, 14, 15 -> 1, 2, 3
            + bytes.fromhex("884609")                                 # mov [esi+0x09], al
            + bytes.fromhex("3c02b003750200c0")                       # cmp al, 2; mov al, 3; jne 4f; add al, al: HAIR_NEAR
            + bytes.fromhex("80660df0")                               # 4: and byte [esi+0x0D], 0xF0
            + bytes.fromhex("08460d")                                 # or [esi+0x0D], al
            + b"\xc3")                                               # done: ret
    require(len(code) == CAP_TABLE_AT, "the hair helper does not fit its slot")
    require(len(code) + len(table) <= HAIR_SIZE, "the hair table is too long for the released slot")
    return (code + table).ljust(HAIR_SIZE, b"\xcc")


def bank_ids(bank: Mapping[str, Any]) -> list[int]:
    """The portrait ids the generator draws (the 24 rows)."""
    return [row["start"] + k for row in bank["buckets"] for k in range(row["count"])]


def legacy_ids(bank: Mapping[str, Any]) -> list[int]:
    """b779-rf3: the ids the beta-78 / v0.7 bank used.  A prospect drafted on that disc keeps his portrait id in the
    save, so every old id still carries its face (the same image as its new row id; a re-framed image for the faces
    whose crop cut the top of the head).  No row draws them."""
    return [f["legacy_id"] for f in bank["faces"] if f.get("legacy_id") is not None]


def portrait_ids(bank: Mapping[str, Any]) -> list[int]:
    return bank_ids(bank) + legacy_ids(bank)


def _key(name: str) -> str:
    return "".join(c for c in name.upper() if c.isalpha())


# ------------------------------------------------------------------------------------------------ tables
def _logit(p: float) -> float:
    return math.log(p / (1.0 - p))


def _s8(value: float) -> int:
    return max(-127, min(127, int(round(value))))


def _cdf(weights: Sequence[float]) -> list[int]:
    out, acc = [], 0.0
    total = sum(weights)
    for w in weights[:-1]:
        acc += w / total
        out.append(max(0, min(255, int(round(acc * 256)))))
    return out


def rare_layout(firsts: Sequence[str], lasts: Sequence[str]) -> tuple[int, int]:
    """(RS0, RFIRST0): the pool row of the three rare surnames and of the twelve rare first names at the tail, or
    (RS0_OFF, POOL_COUNT) when this pool does not carry them (a user CSV): the rare groups are then off."""
    tail = len(firsts) - len(RARE_FIRSTS)
    keys = [_key(n) for n in lasts]
    want = [_key(n) for n in RARE_SURNAMES]
    for i in range(len(lasts) - len(want) + 1):
        if keys[i:i + len(want)] == want and [_key(n) for n in firsts[tail:]] == [_key(n) for n in RARE_FIRSTS]:
            if not any(_key(n) in want for n in lasts[:i] + lasts[i + len(want):]):
                return i, tail
    return RS0_OFF, len(firsts)


def nick0(firsts: Sequence[str], names: Mapping[str, Any]) -> int:
    """First index of the trailing run of nickname first names (POOL_COUNT when there is none); the rare first names
    at the very end (rare_layout) belong to that run: neither is ever kept from an ordinary draw's band."""
    nick = {_key(n) for n in names["nicknames"]}
    index = len(firsts)
    rare = [_key(n) for n in RARE_FIRSTS]
    if [_key(n) for n in firsts[index - len(rare):]] == rare:
        index -= len(rare)
    while index > 0 and _key(firsts[index - 1]) in nick:
        index -= 1
    return max(1, index)


def last_code_levels(names: Mapping[str, Any]) -> tuple[tuple[float, float, float], tuple[int, int, int, int]]:
    cuts = tuple(names["surname_code_cuts"])
    values = tuple(names["surname_code_logits"])
    require(len(cuts) == 3 and len(values) == 4, "surname code levels")
    return cuts, values


def tables(firsts: Sequence[str], lasts: Sequence[str], bank: Mapping[str, Any],
           names: Mapping[str, Any] | None = None) -> bytes:
    """The TABLE_DATA bytes at TABLE_VA for this pool and bank."""
    names = names or load_names()
    require(len(firsts) == POOL_COUNT and len(lasts) == POOL_COUNT, "the name pool must hold 485 entries")
    out = bytearray(TABLE_DATA)
    first_lr = {_key(k): v for k, v in names["first"].items()}
    last_lr = {_key(k): v for k, v in names["last"].items()}
    n0 = nick0(firsts, names)
    rs0, rfirst0 = rare_layout(firsts, lasts)
    for band in range(32):
        lo, hi = (band * n0 + 31) // 32, ((band + 1) * n0 + 31) // 32
        vals = [first_lr.get(_key(firsts[i]), 0) for i in range(lo, hi)] or [0]
        struct.pack_into("<b", out, T_FIRST + band, _s8(sum(vals) / len(vals)))
    cuts, values = last_code_levels(names)
    for code, v in enumerate(values):
        struct.pack_into("<b", out, T_LASTCODE + code, _s8(v))
    for i, last in enumerate(lasts):
        v = last_lr.get(_key(last), 0)
        code = sum(v >= c for c in cuts)
        out[T_LASTBITS + (i >> 2)] |= code << ((i & 3) * 2)
    for k in range(32):
        x = (k * 8 + 4 - 128) / UNITS
        out[T_SIG + k] = max(0, min(255, int(round(256 / (1 + math.exp(-x))))))
    # Position terms, calibrated so that the class-wide share of Black players at each position equals P_BLACK under
    # the pool's own (uniform, independent) first-name and surname draws: the pool is NFL names, so the names alone
    # would push every position above its share.
    first_w = collections.Counter()
    nick_kept = (rfirst0 - n0) / POOL_COUNT / (NICKMASK + 1)
    for i in range(n0):
        first_w[struct.unpack_from("<b", out, T_FIRST + (i * 32) // n0)[0]] += (1 - nick_kept) / n0
    first_w[0] += nick_kept
    last_w = collections.Counter()
    for i in range(POOL_COUNT):
        code = (out[T_LASTBITS + (i >> 2)] >> ((i & 3) * 2)) & 3
        last_w[struct.unpack_from("<b", out, T_LASTCODE + code)[0]] += 1 / POOL_COUNT
    pairs = [(f + l, wf * wl) for f, wf in first_w.items() for l, wl in last_w.items()]

    def share(term: int) -> float:
        total = 0.0
        for value, weight in pairs:
            k = max(0, min(31, (term + value + 128) >> 3))
            total += weight * out[T_SIG + k] / 256
        return total
    for i, pos in enumerate(POSITIONS):
        best = min(range(-127, 128), key=lambda t: (abs(share(t) - P_BLACK[pos]), abs(t)))
        struct.pack_into("<b", out, T_POS + i, best)
    out[T_TCB:T_TCB + 4] = bytes(_cdf(TONE_BLACK))
    out[T_TCO] = _cdf(TONE_OTHER)[0]
    struct.pack_into("<H", out, T_NICK0, n0)
    out[T_NICKMASK] = NICKMASK
    struct.pack_into("<H", out, T_RS0, rs0)
    struct.pack_into("<H", out, T_RFIRST0, rfirst0)
    out[T_TONES:T_TONES + 2] = bytes(RARE_TONES)
    _write_rows(out, bank)
    struct.pack_into("<H", out, T_CANARY, ord(firsts[0][0]))
    return bytes(out)


def _write_rows(out: bytearray, bank: Mapping[str, Any]) -> None:
    """The 24 row words and the row end (b81 rookie-faces: a word counts the row's ordinary faces; its rare tail runs to
    the next row's first id)."""
    require(len(bank["buckets"]) == ROWS, f"the bank needs {ROWS} rows")
    for b, row in enumerate(bank["buckets"]):
        require(row["count"] <= ROW_COUNT_MAX and row["hanging"] <= ROW_HANGING_MAX, f"row {b} is too large")
        ordinary = row["count"] - rare_tail(bank, b)
        require(row["hanging"] <= ordinary, f"row {b}: the rare tail reaches into the hanging faces")
        require(ordinary >= 1, f"row {b} needs an ordinary face")
        if b + 1 < ROWS:
            require(bank["buckets"][b + 1]["start"] == row["start"] + row["count"], f"row {b + 1} must follow row {b}")
        struct.pack_into("<HH", out, T_BUCKETS + 4 * b, row["start"], ordinary | row["hanging"] << 9)
    last = bank["buckets"][-1]
    struct.pack_into("<H", out, T_ROWEND, last["start"] + last["count"])


# ------------------------------------------------------------------------------------------------ XBE
def _section_map(payload: bytes) -> list[tuple[int, int, int, int]]:
    """[(virtual address, raw offset, raw size, header offset)] of every section."""
    require(payload[:4] == b"XBEH", "not an XBE")
    base = struct.unpack_from("<I", payload, 0x104)[0]
    count, table_va = struct.unpack_from("<II", payload, 0x11C)
    out = []
    for i in range(count):
        h = table_va - base + i * 56
        _flags, va, _vsize, raw, rsize = struct.unpack_from("<IIIII", payload, h)
        out.append((va, raw, rsize, h))
    return out


def _offset(payload: bytes, va: int, size: int = 1) -> int:
    for sva, raw, rsize, _h in _section_map(payload):
        if sva <= va and va + size <= sva + rsize:
            return raw + va - sva
    raise RookieFacesError(f"0x{va:x} is not file-backed")


def _spans(table: bytes, hair_ptr: int = 0) -> list[tuple[int, bytes]]:
    pad = lambda code, size: code + b"\xcc" * (size - len(code))  # noqa: E731
    return [(REGION_A, pad(CODE_A, REGION_A_END - REGION_A)),
            (REGION_B, pad(CODE_B, REGION_B_END - REGION_B)),
            (REGION_C, pad(CODE_C, REGION_C_END - REGION_C)),
            (TABLE_VA, table + pad(CODE_D, TABLE_END - TABLE_VA - TABLE_DATA - 4) + struct.pack("<I", hair_ptr)),
            (STRING_VA, RECORD_NAME.encode("utf-16-le")),
            (COLLEGE_VA, COLLEGE_CODE),                   # b780 GEN1 Q84: the college weight table and pick
            (NUMBER_VA, NUMBER_PATCHED),                  # b780 GEN1
            (WRAPUP_STRING_VA, WRAPUP_PATCHED),           # b780 Q10: the Franchise Show's photos
            (JERSEY_HOOK_VA, JERSEY_PATCHED)]             # b780 GEN1 Q83: DT / DE keep to the 90s


RETAIL_SPAN_SHA256 = {       # retail and every released SOFTDRINK image (v0.6.1 checked) carry these bytes
    REGION_A: "04826d6dd2b2ae65acc69b3b631683dffd65dc057a77daacc50ab4de1ea93deb",
    REGION_B: "8c8c09860c0f31519aa72f0293c805c646f84ca632611890705977d32f317692",
    REGION_C: "bd0c79972cb0b066c11f0f3b69c72e95978e3d10809173d91ac33453556f9fab",
    TABLE_VA: "e6ec955562c16009edf4ca8790a0b310d685f3c04443ff1106323fc5514567fd",
    STRING_VA: "8d322c825fff63a505e786350f7fe8da17d68dd292769f9f5146c2605ea14ae2",
    COLLEGE_VA: "740dfeccd2795f9251c24ed5ce5bad6aee59040f0ee520b36eb4780a43c866cd",   # = sha(COLLEGE_RETAIL)
    NUMBER_VA: "91046df2aa008410555df240b14243aa348b37cd16582c9d8a80ca305afccab2",    # = sha(NUMBER_RETAIL)
    WRAPUP_STRING_VA: "eae8f8e3f40785244228018d0f2014f4d9eeb8cd9777feb997154565aafb7a1f",  # = sha(WRAPUP_RETAIL)
    JERSEY_HOOK_VA: "d24299a4af8dd007ad9bbc295440eb5bc284afa624556268b10670f096ebfa34",    # = sha(JERSEY_RETAIL)
}


def _retail_spans(payload: bytes) -> dict[int, bytes]:
    return {va: payload[_offset(payload, va, len(data)):_offset(payload, va, len(data)) + len(data)]
            for va, data in _spans(bytes(TABLE_DATA))}


def _gen1_spans(region_c: bytes | None = None) -> dict[int, bytes]:
    """The b780 GEN1 revision's spans (released v0.9, beta-81 candidates up to c4406481b), the table block's code part
    without the table bytes and HAIRPTR. region_c: another region C on the GEN1 layout (CODE_C_GEN1_AGING)."""
    pad = lambda code, size: code + b"\xcc" * (size - len(code))  # noqa: E731
    spans = dict(_spans(bytes(TABLE_DATA)))
    spans.update({REGION_A: pad(CODE_A_GEN1, REGION_A_END - REGION_A), REGION_B: pad(CODE_B_GEN1, REGION_B_END - REGION_B),
                  REGION_C: pad(region_c or CODE_C_GEN1, REGION_C_END - REGION_C),
                  TABLE_VA: bytes(TABLE_DATA) + pad(CODE_D_GEN1, TABLE_END - TABLE_VA - TABLE_DATA - 4) + bytes(4)})
    return spans


def _faces_spans(region_c: bytes | None = None) -> dict[int, bytes]:
    """b81 rookie-faces' revision (c6b043363): every span of this release with its region C (one draw per rating).
    region_c: another region C on this layout (CODE_C_GRADE, the league-aging merge's grade roll)."""
    code = region_c or CODE_C_FACES
    spans = dict(_spans(bytes(TABLE_DATA)))
    spans[REGION_C] = code + b"\xcc" * (REGION_C_END - REGION_C - len(code))
    return spans


def xbe_status(payload: bytes) -> str:
    """retail | applied | previous | foreign (an applied image may carry any table bytes; code and string must match;
    previous = the b780 GEN1 revision (SOFTDRINK v0.9 and the beta-81 candidates before b81 rookie-faces, CODE_*_GEN1),
    the beta-79 / v0.8 region D (CODE_D_B779) or the first v0.9 release candidate's (CODE_D_B780RC), the last two with
    the b779-rf3 region C (CODE_C_RF3), the retail college bands, draft numbers and Franchise Show record name)."""
    state = xbe_revision(payload)
    return "previous" if state in PREVIOUS_REVISIONS else "applied" if state in APPLIED_REVISIONS else state


PREVIOUS_REVISIONS = ("gen1", "gen1_aging", "b779")   # b780 GEN1 (v0.9, beta-81 candidates), GEN1 with b81 league-aging's
                                                    # first grade roll; beta-79 / v0.8 and the v0.9 RC
APPLIED_REVISIONS = ("faces", "grade", "dur")  # b81 rookie-faces without the league-aging grade roll, the merge's grade
                                        # roll before #47 (Durability on the grade) and #47's (composure and consistency
                                        # on their own draw): same faces, same tables


def xbe_revision(payload: bytes) -> str:
    """b81 rookie-faces: retail | applied | grade | faces | gen1 | gen1_aging | b779 | foreign.  grade = this release with
    the league-aging merge's region C before b81 #47 (Durability on the grade; xbe_status reads it applied, upgrade_xbe
    moves region C).  faces = this release with b81
    rookie-faces' region C (one draw per rating, before the league-aging merge; xbe_status reads it applied, upgrade_xbe
    moves region C).  gen1_aging = gen1 with league-aging's first grade roll in region C (candidate discs only; taken as
    gen1).  gen1 = the b780 GEN1 revision (released v0.9 and the
    beta-81 candidates up to c4406481b): every span this release writes, with the older region D draw and table layout;
    its region D calls HAIRPTR like this release's, so the rookie hair helper and MyCareer's draft-number companion accept
    it.  b779 = beta-79 / v0.8 and the first v0.9 RC: retail college bands, draft numbers and Franchise Show name, and
    0xCC padding where HAIRPTR sits (no hair helper)."""
    try:
        current = _retail_spans(payload)
    except (RookieFacesError, struct.error):
        return "foreign"
    if all(sha(current[va]) == RETAIL_SPAN_SHA256[va] for va in current):
        return "retail"
    if current[COLLEGE_VA] == COLLEGE_CODE_JOKES:   # every revision up to the beta-81 test discs; see upgrade_colleges
        current[COLLEGE_VA] = COLLEGE_CODE
    d = current[TABLE_VA]
    hair_ok = lambda: _hair_ok(payload, struct.unpack_from("<I", d, len(d) - 4)[0])  # noqa: E731
    for state, spans in (("applied", dict(_spans(bytes(TABLE_DATA)))), ("dur", _faces_spans(CODE_C_DUR)),
                         ("grade", _faces_spans(CODE_C_GRADE)),
                         ("faces", _faces_spans()), ("gen1", _gen1_spans()), ("gen1_aging", _gen1_spans(CODE_C_GEN1_AGING))):
        if all(current[va] == data for va, data in spans.items() if va != TABLE_VA) and \
                d[TABLE_DATA:-4] == spans[TABLE_VA][TABLE_DATA:-4]:
            return state if hair_ok() else "foreign"
    gen1 = _gen1_spans()
    pad = lambda code, size: code + b"\xcc" * (size - len(code))  # noqa: E731
    tail = TABLE_END - TABLE_VA - TABLE_DATA
    previous = {REGION_A: gen1[REGION_A], STRING_VA: gen1[STRING_VA],
                REGION_B: pad(CODE_B_RF3, REGION_B_END - REGION_B), REGION_C: pad(CODE_C_RF3, REGION_C_END - REGION_C),
                COLLEGE_VA: COLLEGE_RETAIL, NUMBER_VA: NUMBER_RETAIL, WRAPUP_STRING_VA: WRAPUP_RETAIL,
                JERSEY_HOOK_VA: JERSEY_RETAIL}
    if (all(current[va] == data for va, data in previous.items())
            and d[TABLE_DATA:] in (pad(CODE_D_B779, tail), pad(CODE_D_B780RC, tail))):
        return "b779"   # beta-79 / v0.8 (rare first name from the college's low bits) or the v0.9 RC
    return "foreign"


def _hair_allocation(payload: bytes) -> dict | None:
    from . import nfl2k5_xbe_space as space  # noqa: PLC0415
    try:
        if not space.is_scaleout(payload):
            return None
        rows = [a for a in space.layout(payload)["allocations"] if a["owner"] == HAIR_OWNER]
    except (ValueError, KeyError, TypeError, struct.error):
        return None
    return rows[0] if len(rows) == 1 else None


def _hair_revision(payload: bytes, pointer: int) -> str:
    """The installed rookie hair helper HAIRPTR names: off (0) | applied (this release's, without the hair numbers) |
    numbers (this release's with them) | previous (the released v0.9 helper) | previous numbers (the helper before the
    Guardian Caps, with them; without them it reads previous) | foreign. Byte for byte."""
    if pointer == 0:
        return "off"
    found = _hair_allocation(payload)
    if found is None:
        return "foreign"
    va = int(found["va"], 16) if isinstance(found["va"], str) else found["va"]
    if pointer != va or found["size"] < HAIR_SIZE:
        return "foreign"
    try:
        off = _offset(payload, va, HAIR_SIZE)
        got = payload[off:off + HAIR_SIZE]
        for make, name in ((hair_code, ("applied", "numbers")), (_hair_code_without_caps, ("previous", "previous numbers"))):
            for on in (False, True):
                if got == make(va, hair=load_hair(numbers=on)):
                    return name[on]
        at = HAIR_V09_OPERAND
        if got[at:at + 4] == struct.pack("<I", va + HAIR_V09_TABLE_AT) and \
                sha(got[:at] + bytes(4) + got[at + 4:]) == HAIR_V09_SHA256:
            return "previous"
    except (RookieFacesError, OSError, ValueError):
        pass
    return "foreign"


def _hair_ok(payload: bytes, pointer: int) -> bool:
    """HAIRPTR is 0 (no rookie hair helper) or the entry of an installed helper of ours, this release's or an earlier."""
    return _hair_revision(payload, pointer) != "foreign"


def hair_status(payload: bytes) -> str:
    """off (HAIRPTR 0) | applied | previous | foreign, for an executable whose rookie faces read applied. With or without
    the hair numbers is the same state here (hair_numbers_on tells)."""
    return _hair_revision(payload, struct.unpack_from("<I", payload, _offset(payload, HAIRPTR_VA, 4))[0]).replace(
        "previous numbers", "previous").replace("numbers", "applied")


def hair_numbers_on(payload: bytes) -> bool:
    """Do this disc's new prospects get the hair numbers of record +0x09?"""
    return "numbers" in _hair_revision(payload, struct.unpack_from("<I", payload, _offset(payload, HAIRPTR_VA, 4))[0])


def set_hair_numbers(payload: bytes, on: bool) -> tuple[bytes, dict[str, Any]]:
    """The installed helper with or without the hair numbers, in place: the same bytes reserved, nothing moves."""
    from . import nfl2k5_xbe_space as space  # noqa: PLC0415
    require(hair_status(payload) == "applied", "the rookie hair helper is not this release's")
    faces = len(load_hair(numbers=on))
    if hair_numbers_on(payload) == on:
        return payload, {"state": "applied", "numbers": on, "already_applied": True, "faces_with_a_style": faces, "changed_bytes": 0}
    host = xbe_revision(payload)
    va = struct.unpack_from("<I", payload, _offset(payload, HAIRPTR_VA, 4))[0]
    off = _offset(payload, va, HAIR_SIZE)
    out, _ = space.install_code(payload, HAIR_OWNER, hair_code(va, hair=load_hair(numbers=on)), previous=payload[off:off + HAIR_SIZE])
    require(xbe_revision(out) == host and hair_status(out) == "applied" and hair_numbers_on(out) == on, "hair numbers read-back failed")
    return out, {"state": "applied", "numbers": on, "faces_with_a_style": faces, "changed_bytes": space.count_differing_bytes(payload, out)}


def hair_numbers_wanted(heads: Iterable[int], drawn: Iterable[int]) -> bool:
    """``heads``: the portrait ids with a head of their own on the finished disc (nfl2k5_player_heads.new_heads);
    ``drawn``: the hair numbers it draws (nfl2k5_hair_styles.drawn_numbers). Both must cover the whole table."""
    more = load_hair_numbers()
    return bool(more) and set(more) <= set(heads) and set(more.values()) <= set(drawn)


def upgrade_hair(payload: bytes) -> tuple[bytes, dict[str, Any] | None]:
    """b81: an earlier rookie hair helper is rewritten in place, in the bytes its own release reserved (HAIR_SIZE is the
    same, so nothing moves and no other owner is touched). Any other state is returned unchanged (receipt None)."""
    from . import nfl2k5_xbe_space as space  # noqa: PLC0415
    if hair_status(payload) != "previous":
        return payload, None
    host = xbe_revision(payload)
    va = struct.unpack_from("<I", payload, _offset(payload, HAIRPTR_VA, 4))[0]
    off = _offset(payload, va, HAIR_SIZE)
    numbers = hair_numbers_on(payload)
    out, _ = space.install_code(payload, HAIR_OWNER, hair_code(va, hair=load_hair(numbers=numbers)), previous=payload[off:off + HAIR_SIZE])
    require(xbe_revision(out) == host and hair_status(out) == "applied", "rookie hair upgrade read-back failed")
    return out, {"state": "applied", "owner": HAIR_OWNER, "va": hex(va), "bytes": HAIR_SIZE, "upgraded_from": "previous",
                 "faces_with_a_style": len(load_hair(numbers=numbers)), "changed_bytes": space.count_differing_bytes(payload, out)}


def apply_hair(payload: bytes) -> tuple[bytes, dict[str, Any]]:
    """b780 GEN1 Q81: reserve the rookie hair owner (a late allocator owner appended to the sealed scale-out image),
    install the helper and table, and point HAIRPTR at it. Needs rookie faces applied; idempotent.  b81 rookie-faces: a
    GEN1 host (released v0.9, beta-81 candidates; its region D calls HAIRPTR the same way) is accepted as it was before
    GEN1 read "previous"; the beta-79 / RC states have padding at HAIRPTR and are not."""
    from . import nfl2k5_xbe_space as space  # noqa: PLC0415
    host = xbe_revision(payload)
    require(host in ("applied", "dur", "grade", "faces", "gen1", "gen1_aging"),
            "rookie faces must be applied before the rookie hair helper")
    if hair_status(payload) == "applied":
        return payload, {"state": "applied", "already_applied": True, "changed_bytes": 0}
    if hair_status(payload) == "previous":
        return upgrade_hair(payload)
    require(hair_status(payload) == "off", "HAIRPTR holds a foreign value")
    before = payload
    if _hair_allocation(payload) is None:
        require(space.is_scaleout(payload), "the rookie hair helper needs the scale-out allocator (Hair styles)")
        payload, _ = space.extend_scaleout(payload, HAIR_REQUESTS)
    found = _hair_allocation(payload)
    require(found is not None, "the rookie hair allocation is missing")
    va = int(found["va"], 16) if isinstance(found["va"], str) else found["va"]
    payload, install = space.install_code(payload, HAIR_OWNER, hair_code(va))
    buf = bytearray(payload)
    off = _offset(payload, HAIRPTR_VA, 4)
    buf[off:off + 4] = struct.pack("<I", va)
    for sva, raw, rsize, h in _section_map(payload):
        if raw <= off < raw + rsize:
            buf[h + 36:h + 56] = hashlib.sha1(struct.pack("<I", rsize) + bytes(buf[raw:raw + rsize])).digest()  # nosec B324
    out = bytes(buf)
    require(xbe_revision(out) == host and hair_status(out) == "applied", "rookie hair read-back failed")
    return out, {"state": "applied", "owner": HAIR_OWNER, "va": hex(va), "bytes": HAIR_SIZE,
                 "faces_with_a_style": len(load_hair()), "changed_bytes": space.count_differing_bytes(before, out)}


# The b780 GEN1 table layout (c4406481b): NICK0..CANARY one byte higher, BUCKETS at 0x68 with full row counts, no row end.
GEN1_T_NICK0, GEN1_T_BUCKETS = 0x60, 0x68


def upgrade_xbe(payload: bytes, bank: Mapping[str, Any] | None = None) -> tuple[bytes, dict[str, Any] | None]:
    """b81 rookie-faces: the in-place routes (v0.9 update, sim-QB and gadget edits) carry this revision, as a full build
    does.  A GEN1 executable is upgraded in place: its own name tables (from the disc's own pool) move to this layout,
    the rows are rebuilt from the bank (they must be the bank's rows, so the disc's portrait record holds every face),
    and xbe_apply writes this release's code, keeping the rookie hair pointer.  Any other state is returned unchanged
    (receipt None): a single-setting route never adds rookie faces, and beta-79 / RC executables are not taken.  An
    earlier rookie hair helper is then rewritten in place (upgrade_hair), also where the faces are already current."""
    out, receipt = _upgrade_faces(payload, bank)
    if xbe_status(out) != "applied":
        return out, receipt
    out, colleges = upgrade_colleges(out)
    if colleges is not None:
        receipt = {**colleges, **(receipt or {}), "colleges": colleges}
    out, hair = upgrade_hair(out)
    if hair is None:
        return out, receipt
    return out, {**(receipt or {"state": "applied", "upgraded_from": "previous", "changed_bytes": hair["changed_bytes"]}),
                 "hair": hair}


def upgrade_colleges(payload: bytes) -> tuple[bytes, dict[str, Any] | None]:
    """b81: an applied executable that still draws the four joke colleges gets this release's weights in place (three
    bytes: the two table bytes of rows 262 to 265 and the total). Any other state is returned unchanged (receipt None)."""
    if xbe_status(payload) != "applied":
        return payload, None
    off = _offset(payload, COLLEGE_VA, len(COLLEGE_CODE))
    if payload[off:off + len(COLLEGE_CODE)] == COLLEGE_CODE:
        return payload, None
    buf = bytearray(payload)
    buf[off:off + len(COLLEGE_CODE)] = COLLEGE_CODE
    for _sva, raw, rsize, h in _section_map(payload):
        if raw <= off < raw + rsize:
            buf[h + 36:h + 56] = hashlib.sha1(struct.pack("<I", rsize) + bytes(buf[raw:raw + rsize])).digest()  # nosec B324
    out = bytes(buf)
    require(xbe_status(out) == "applied" and out[off:off + len(COLLEGE_CODE)] == COLLEGE_CODE, "college weights read-back failed")
    return out, {"state": "applied", "upgraded_from": "joke colleges",
                 "changed_bytes": sum(x != y for x, y in zip(COLLEGE_CODE, COLLEGE_CODE_JOKES))}


def _upgrade_faces(payload: bytes, bank: Mapping[str, Any] | None = None) -> tuple[bytes, dict[str, Any] | None]:
    if xbe_revision(payload) in ("faces", "grade", "dur"):   # b81 league-aging / #47 / #47g: only region C differs
        return upgrade_region_c(payload)
    if xbe_revision(payload) not in ("gen1", "gen1_aging"):
        return payload, None
    bank = bank or load_bank()
    old = xbe_tables(payload)
    rows = [struct.unpack_from("<HH", old, GEN1_T_BUCKETS + 4 * b) for b in range(ROWS)]
    if rows != [(r["start"], r["count"] | r["hanging"] << 9) for r in bank["buckets"]]:
        return payload, None
    table = table_from_gen1(old, bank)
    out, receipt = xbe_apply(payload, table)
    return out, {**receipt, "upgraded_from": "previous", "table_sha256": sha(table)}


def region_c_state(payload: bytes) -> str:
    """'current' (the merged grade roll, Durability on its own draw: b81 #47), 'grade' (the merged grade roll before #47),
    'faces' (b81 rookie-faces' one draw per rating), 'gen1' (b780), 'gen1_aging' (league-aging's first grade roll) or
    'other'."""
    pad = lambda code: code + b"\xcc" * (REGION_C_END - REGION_C - len(code))  # noqa: E731
    try:
        off = _offset(payload, REGION_C, REGION_C_END - REGION_C)
    except (RookieFacesError, struct.error):
        return "other"
    got = payload[off:off + REGION_C_END - REGION_C]
    return ("current" if got == pad(CODE_C) else "dur" if got == pad(CODE_C_DUR) else
            "grade" if got == pad(CODE_C_GRADE) else
            "faces" if got == pad(CODE_C_FACES) else
            "gen1" if got == pad(CODE_C_GEN1) else "gen1_aging" if got == pad(CODE_C_GEN1_AGING) else "other")


def upgrade_region_c(payload: bytes) -> tuple[bytes, dict[str, Any] | None]:
    """b81 league-aging: a "faces" executable (b81 rookie-faces) gets the grade roll in place, region C only; b81 #47: so
    does a "grade" executable (the merge's roll with Durability on the grade): three bytes."""
    state = xbe_revision(payload)
    if state not in ("faces", "grade", "dur"):
        return payload, None
    data = CODE_C + b"\xcc" * (REGION_C_END - REGION_C - len(CODE_C))
    off = _offset(payload, REGION_C, len(data))
    buf = bytearray(payload)
    changed = sum(1 for x, y in zip(buf[off:off + len(data)], data) if x != y)
    buf[off:off + len(data)] = data
    for sva, raw, rsize, h in _section_map(payload):
        if raw <= off < raw + rsize:
            buf[h + 36:h + 56] = hashlib.sha1(struct.pack("<I", rsize) + bytes(buf[raw:raw + rsize])).digest()  # nosec B324
    out = bytes(buf)
    require(xbe_revision(out) == "applied" and region_c_state(out) == "current", "rookie faces region C upgrade read-back")
    return out, {"state": "applied", "upgraded_from": state, "changed_bytes": changed}


def table_from_gen1(old: bytes, bank: Mapping[str, Any]) -> bytes:
    """A GEN1 table block in this release's layout: the same name tables, NICK0..CANARY moved down one byte, the rows
    from the bank (ordinary counts and the row end).  Equals tables() for the pool the GEN1 build used."""
    require(len(old) == TABLE_DATA, "the table block has the wrong size")
    out = bytearray(TABLE_DATA)
    out[:GEN1_T_NICK0] = old[:GEN1_T_NICK0]
    out[T_NICK0:T_BUCKETS] = old[GEN1_T_NICK0:GEN1_T_NICK0 + T_BUCKETS - T_NICK0]
    out[T_LASTBITS:] = old[T_LASTBITS:]
    _write_rows(out, bank)
    return bytes(out)


def xbe_tables(payload: bytes) -> bytes:
    off = _offset(payload, TABLE_VA, TABLE_DATA)
    return payload[off:off + TABLE_DATA]


def xbe_apply(payload: bytes, table: bytes) -> tuple[bytes, dict[str, Any]]:
    """Write the generator code and ``table``.  b81 rookie-faces: an applied or previous executable (the b780 GEN1
    revision, the beta-79 / v0.8 or v0.9 RC ones) is upgraded in place; an installed rookie hair helper stays installed
    (its pointer is kept when it checks out, see _hair_ok)."""
    require(len(table) == TABLE_DATA, "the table block has the wrong size")
    state = xbe_status(payload)
    require(state in ("retail", "applied", "previous"), f"the executable's generator bytes are {state}, not retail")
    hair_ptr = 0
    if state != "retail":
        pointer = struct.unpack_from("<I", payload, _offset(payload, HAIRPTR_VA, 4))[0]
        hair_ptr = pointer if pointer and _hair_ok(payload, pointer) else 0
    buf = bytearray(payload)
    touched = set()
    changed = 0
    for va, data in _spans(table, hair_ptr):
        off = _offset(payload, va, len(data))
        changed += sum(1 for x, y in zip(buf[off:off + len(data)], data) if x != y)
        buf[off:off + len(data)] = data
        for sva, raw, rsize, h in _section_map(payload):
            if raw <= off < raw + rsize:
                touched.add((raw, rsize, h))
    for raw, rsize, h in touched:
        digest = hashlib.sha1(struct.pack("<I", rsize) + bytes(buf[raw:raw + rsize])).digest()  # nosec B324
        buf[h + 36:h + 56] = digest
    out = bytes(buf)
    require(xbe_status(out) == "applied" and xbe_tables(out) == table, "rookie faces executable read-back failed")
    return out, {"state": "applied", "from": state, "changed_bytes": changed, "sections_repinned": len(touched),
                 "hair_pointer": hex(hair_ptr),
                 "edits": [{"va": hex(va), "bytes": len(d), "label": label}
                           for (va, d), label in zip(_spans(table), SPAN_LABELS)]}


SPAN_LABELS = ("class generator skin/face draw and weight/height roll -> body table + helpers", "class generator portrait pick",
               "class generator rating loop -> one grade per prospect + compact capped rolls",
               "rookie-face tables + code (retail generic range table)", "PORTRAIT record file name",
               "class generator college pick -> per-college weight table", "draft pick keeps the rookie's own jersey number",
               "Franchise Show portrait record file name", "jersey walk: DT / DE stay in the 90s before wrapping")


def reservations(payload: bytes) -> list[dict[str, Any]]:
    """The five owned spans of an applied executable, for the cave manifest."""
    require(xbe_status(payload) == "applied", "rookie faces are not applied")
    return [{"start": hex(va), "size": len(d), "owner": OWNER, "basis": "declared edit: " + label}
            for (va, d), label in zip(_spans(bytes(TABLE_DATA)), SPAN_LABELS)]


# ------------------------------------------------------------------------------------------------ portraits
RECORD_COUNT, RECORD_SLOT, RECORD_HASHES, RECORD_NAME_AT = 0x60, 0x64, 0x68, 0x20
SLOT = 0x4500
SPAN = 0x44A0                 # the TXTR wrapper inside a slot (17,568 bytes, then 96 zero bytes)
NAME_AT = 0x40                # resource name inside a slot (UTF-16LE, 12 bytes up to the descriptor at +0x4C)
NAME_BYTES = 12


def member_hash(name: str) -> int:
    return zlib.crc32(name.encode("utf-16le")) & 0xFFFFFFFF


def name_id(name: str) -> int:
    return zlib.crc32(name.upper().encode("utf-16le")) & 0xFFFFFFFF


def parse_record(record: bytes) -> tuple[int, int, list[int]]:
    require(record[:4] == b"CACR", "the portrait record is not a CACR")
    count, slot = struct.unpack_from("<II", record, RECORD_COUNT)
    hashes = list(struct.unpack_from(f"<{count}I", record, RECORD_HASHES))
    require(hashes == sorted(hashes) and len(set(hashes)) == count, "the portrait record hashes are not sorted")
    return count, slot, hashes


def slot_name(slot: bytes) -> str:
    return slot[NAME_AT:NAME_AT + NAME_BYTES].decode("utf-16-le").split("\0")[0]


def make_slot(template: bytes, name: str, indices_linear: bytes, palette_rgba: bytes) -> bytes:
    """A portrait slot: the template's wrapper and system bytes, the new name, P8 swizzled indices and BGRA palette."""
    from tools import nfl_txtr as tx  # noqa: PLC0415 - tools is a namespace package next to mod_editor
    require(len(template) == SLOT and template[:4] == b"TXTR", "foreign portrait template")
    require(len(indices_linear) == 128 * 128 and len(palette_rgba) == 1024, "a face must be 128x128 P8")
    require(len(name) <= 5 and name.isdigit(), "portrait names are numbers of at most five digits")
    out = bytearray(template)
    out[NAME_AT:NAME_AT + NAME_BYTES] = name.encode("utf-16-le").ljust(NAME_BYTES, b"\0")
    chunk = tx.parse_chunks(bytes(out[:SPAN]), allow_trailing=True)[0]
    decoded, _ = tx.decode_chunk(bytes(out[:SPAN]), chunk)
    texture = tx.parse_texture(decoded, chunk)
    require(texture.width == texture.height == 128 and texture.format_name == "P8" and texture.mip_levels == 1,
            "the template is not a 128x128 P8 portrait")
    base = 32 + chunk.system_bytes
    out[base + texture.pixel_offset:base + texture.pixel_offset + 16384] = tx.swizzle_2d(indices_linear, 128, 128, 1)
    pal = bytearray(palette_rgba)
    for k in range(256):
        r, g, b, a = pal[4 * k:4 * k + 4]
        pal[4 * k:4 * k + 4] = bytes((b, g, r, a))
    out[base + texture.palette_offset:base + texture.palette_offset + 1024] = pal
    return bytes(out)


def face_pixels(rgb: bytes) -> tuple[bytes, bytes]:
    """(linear indices, RGBA palette) of a 128x128 RGB face with at most 256 colours (the shipped faces are)."""
    require(len(rgb) == 128 * 128 * 3, "a face is 128x128 RGB")
    colours = sorted({rgb[i:i + 3] for i in range(0, len(rgb), 3)})
    require(len(colours) <= 256, "a face has more than 256 colours")
    lookup = {c: k for k, c in enumerate(colours)}
    indices = bytes(lookup[rgb[i:i + 3]] for i in range(0, len(rgb), 3))
    palette = b"".join(c + b"\xff" for c in colours).ljust(1024, b"\0")
    return indices, palette


def bank_faces(bank: Mapping[str, Any]) -> Iterable[tuple[int, Any]]:
    """(portrait id, face) for every bank face. Each atlas ``faces_NN.png`` holds 16 x 16 cells of 8-bit palette
    indices and ``faces_NN_pal.png`` one 256-entry palette row per cell (both sha256-pinned in bank.json).

    b81: the palettes now carry alpha, the cutout the real
    portraits have, and a face is ``(128 x 128 indices, 1024-byte RGBA palette)`` (the P8 the portrait writer takes
    as it is).  A face whose palette is fully opaque (an older bank) is still ``128 x 128 RGB`` bytes."""
    import io  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415
    files = {}
    for sheet in bank["atlases"]:
        data = (DATA_DIR / sheet["file"]).read_bytes()
        require(sha(data) == sheet["sha256"], f"{sheet['file']} does not match its pin")
        files[sheet["file"]] = Image.open(io.BytesIO(data))
    for face in bank["faces"]:
        index = files[face["atlas"]]
        palette = files[face["atlas"][:-4] + "_pal.png"].convert("RGBA")
        col, row = face["cell"]
        require(index.mode == "L", "a face atlas must be 8-bit indices")
        cell = index.crop((col * 128, row * 128, col * 128 + 128, row * 128 + 128)).tobytes()
        pal = palette.crop((0, row * 16 + col, 256, row * 16 + col + 1)).tobytes()
        if any(pal[3::4][i] != 255 for i in set(cell)):
            value: Any = (cell, pal)
        else:
            value = b"".join(pal[4 * i:4 * i + 3] for i in cell)
        if face.get("id") is not None:
            yield face["id"], value
        if face.get("legacy_id") is not None:     # same person (a re-framed face shows its fixed crop there too)
            yield face["legacy_id"], value


def build_portraits(record: bytes, cdf: bytes, faces: Iterable[tuple[int, bytes]]) -> tuple[bytes, bytes, int]:
    """(new record named CDF_NAME, new aggregate, faces added): every existing slot plus one per face, hash-sorted."""
    count, slot, hashes = parse_record(record)
    require(slot == SLOT and len(cdf) == count * SLOT, "the portrait aggregate does not match its record")
    slots = {h: cdf[i * SLOT:(i + 1) * SLOT] for i, h in enumerate(hashes)}
    template = None
    for h in hashes:
        if slot_name(slots[h]).isdigit():
            template = slots[h]
            break
    require(template is not None, "no numeric portrait to copy the slot layout from")
    added = 0
    for pid, rgb in faces:
        name = f"{pid:04d}"
        h = member_hash(name)
        require(h not in slots, f"portrait {name} already exists on this image")
        # b779-pt1: a face may arrive already as P8 ((indices, RGBA palette), the real portraits' soft-alpha cutouts)
        indices, palette = rgb if isinstance(rgb, tuple) else face_pixels(rgb)
        slots[h] = make_slot(template, name, indices, palette)
        added += 1
    order = sorted(slots)
    new_record = bytearray(record[:RECORD_HASHES])
    struct.pack_into("<I", new_record, RECORD_COUNT, len(order))
    new_record[RECORD_NAME_AT:RECORD_NAME_AT + 0x40] = CDF_NAME.encode("utf-16-le").ljust(0x40, b"\0")
    new_record += struct.pack(f"<{len(order)}I", *order) + bytes(20)
    struct.pack_into("<I", new_record, 4, len(new_record) - 32)
    return bytes(new_record), b"".join(slots[h] for h in order), added


# ------------------------------------------------------------------------------------------------ templates (b779-rf3)
# 10/28: every prospect gets ratings in the range the game plays best with. The generator rolls every rating between two of the position's four secondary records (FUN_000E6780, region
# C), so the 68 templates are each position's rookie profile.  templates.json holds rating bytes fitted so the drafted
# prospects match the real 2026 rookies as the SOFTDRINK roster rates them; the build writes them into the main roster
# (outer 5, the secondary pool) in place, same size, after every other roster writer.  Style channels are not touched.
TEMPLATE_STYLE = ("kicking_style", "power_run_style", "scramble")
ROST_WRAPPER = 0x20
MAIN_ROST_OUTER = 5


def load_templates(path: Path | None = None) -> dict[str, Any]:
    doc = json.loads(Path(path or TEMPLATES_JSON).read_text(encoding="utf-8"))
    require(doc.get("schema") == SCHEMA_TEMPLATES, "unknown rookie template document")
    rows = doc["templates"]
    require([r["index"] for r in rows] == list(range(4 * len(POSITIONS))), "the templates need 68 rows in order")
    for r in rows:
        require(r["position"] == POSITIONS[r["index"] // 4], f"template {r['index']} is not a {POSITIONS[r['index'] // 4]}")
        require(all(0 <= v <= 99 for v in r["ratings"].values()), f"template {r['index']} has a rating outside 0..99")
        require(not set(r["ratings"]) & set(TEMPLATE_STYLE), "style channels are not template ratings")
    return doc


def template_writes(raw: bytes, templates: Mapping[str, Any] | None = None) -> list[tuple[int, int, int]]:
    """(offset in the ROST resource, old byte, new byte) for every template rating that differs."""
    from . import nfl2k5_roster_records as rr  # noqa: PLC0415
    templates = templates or load_templates()
    require(raw[:4] == b"ROST", "not a ROST resource")
    body_length = struct.unpack_from("<I", raw, 4)[0]
    document = rr.RosterDocument(raw[ROST_WRAPPER:ROST_WRAPPER + body_length])
    sec = document.by_pool("secondary")
    require(len(sec) == 4 * len(POSITIONS), f"the main roster has {len(sec)} templates, not 68")
    order = list(rr.RATING_BYTE_ORDER)
    out = []
    for row in templates["templates"]:
        player = sec[row["index"]]
        require(player.record.values["position"] == row["index"] // 4, f"template {row['index']} holds another position")
        for name, value in row["ratings"].items():
            at = ROST_WRAPPER + player.offset + 0x36 + order.index(name)
            require(raw[at] == player.record.values[name], f"template {row['index']} {name}: codec and byte disagree")
            if raw[at] != value:
                out.append((at, raw[at], value))
    return out


def apply_templates(path: Path | str, templates: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Write the fitted template ratings into the image's main roster (a COPY), in place."""
    from . import nfl2k5_roster_records as rr  # noqa: PLC0415
    with rr._outer_image()(path, writable=True) as archive:
        entry = archive.entries[MAIN_ROST_OUTER]
        before = archive.read(entry.virtual_offset, entry.size)
        writes = template_writes(before, templates)
        after = bytearray(before)
        for at, _old, new in writes:
            after[at] = new
        if writes:
            require(archive.write(entry.virtual_offset, bytes(after)) == len(after), "short write of the main roster")
            require(archive.read(entry.virtual_offset, entry.size) == bytes(after), "main roster read-back differs")
    return {"templates": 4 * len(POSITIONS), "bytes_changed": len(writes), "sha256_before": sha(before),
            "sha256_after": sha(bytes(after))}


# ------------------------------------------------------------------------------------------------ the image
FILLER = "rh1_faces_end.bin"


def _archive_entries(path: Path | str):
    from tools.nfl2k5_playbook_position_recode import OuterImage  # noqa: PLC0415
    return OuterImage(Path(path))


def roster_photo_ids(path: Path | str) -> set[int]:
    """Every portrait id any ROST resource on the image names (main, historic, moment and classic rosters)."""
    from . import nfl2k5_roster_records as rr  # noqa: PLC0415
    out: set[int] = set()
    with _archive_entries(path) as archive:
        for entry in archive.entries:
            if entry.size < 0x100 or archive.read(entry.virtual_offset, 4) != b"ROST":
                continue
            data = archive.read(entry.virtual_offset, entry.size)
            try:
                doc = rr.RosterDocument(data[0x20:], base=0)
            except Exception as exc:  # noqa: BLE001 - a ROST this reader does not know is reported, not guessed
                raise RookieFacesError(f"a roster resource ({entry.name_id:#x}) cannot be read: {exc}") from exc
            out.update(p.record.values["photo_id"] for p in doc.players)
    return out


def pool_names(body: bytes) -> tuple[list[str], list[str]]:
    """The generated-player name pool of a ROST body, read the way the game reads it: count at +0x90, the entry array
    through the field-relative pointer at +0x94 (later build steps relocate it when the player table grows), each
    entry two field-relative pointers to NUL-terminated UTF-16 strings."""
    count = struct.unpack_from("<I", body, 0x90)[0]
    require(count == POOL_COUNT, f"the name pool holds {count} entries, not {POOL_COUNT}")
    array = 0x94 + struct.unpack_from("<i", body, 0x94)[0] - 1
    require(0 < array and array + 8 * count <= len(body), "the name pool array is outside the roster")

    def text(field: int) -> str:
        at = field + struct.unpack_from("<i", body, field)[0] - 1
        end = at
        require(0 < at < len(body) and not at & 1, "a pool name points outside the roster")
        while body[end:end + 2] != b"\0\0":
            end += 2
            require(end + 2 <= len(body) and end - at <= 64, "a pool name is not terminated")
        return body[at:end].decode("utf-16-le")
    firsts = [text(array + 8 * i) for i in range(count)]
    lasts = [text(array + 8 * i + 4) for i in range(count)]
    return firsts, lasts


def _pool(path: Path | str) -> tuple[list[str], list[str]]:
    from . import nfl2k5_roster_records as rr  # noqa: PLC0415
    from . import nfl2k5_roster_arena as arena  # noqa: PLC0415
    with rr._outer_image()(path) as archive:
        entry = archive.entries[rr.ROST_OUTER_INDEX] if len(archive.entries) > rr.ROST_OUTER_INDEX else None
        if entry is not None and entry.size in tuple(arena.disc_resource_size(size) for size in arena.CAPACITY_ARENA_SIZES):
            # b779-int1: a capacity-grown roster is read in place. The name pool is reached through field-relative
            # pointers, so the grown resource gives the same pool as the retail-geometry view (proved equal on the
            # v0.7 0xB0060 roster); the view itself cannot be rebuilt for the v0.8 0xCA060 roster after the dated
            # refresh (a retained player's name sits behind the removed capacity records), which stopped the build.
            resource = archive.read(entry.virtual_offset, entry.size)
        elif arena.grown_outer(archive, rr.ROST_OUTER_INDEX):
            resource = arena.inspection_resource(archive, rr.ROST_OUTER_INDEX)
        else:
            entry = rr._entry(archive)
            resource = archive.read(entry.virtual_offset, entry.size)
    return pool_names(resource[0x20:])


def _outer(archive, name: str):
    wanted = name_id(name)
    for entry in archive.entries:
        if entry.name_id == wanted:
            return entry
    return None


def plan(path: Path | str, bank: Mapping[str, Any] | None = None,
         extra_faces: Sequence[tuple[int, bytes]] = ()) -> dict[str, Any]:
    """Everything apply_to_image writes, read from the image (nothing written). ``extra_faces`` (b778-ee1: the alien
    prospect's portrait) are added to the new record like bank faces."""
    bank = bank or load_bank()
    firsts, lasts = _pool(path)
    table = tables(firsts, lasts, bank)
    ids = portrait_ids(bank)
    require(len(ids) == len(set(ids)), "bank ids and faces disagree")
    ids = ids + [pid for pid, _rgb in extra_faces]
    require(len(ids) == len(set(ids)), "an extra portrait id is also a bank id")
    # b779-pt1: an extra face given as P8 (tuple) belongs to a roster player by design (the real free-agent portraits);
    # every other id must be unused by every roster on the image.
    owned = {pid for pid, rgb in extra_faces if isinstance(rgb, tuple)}
    used = roster_photo_ids(path)
    clash = sorted((set(ids) - owned) & used)
    require(not clash, f"rosters on this image already use portrait ids {clash[:8]}: the rookie bank cannot take them")
    with _archive_entries(path) as archive:
        record_entry, cdf_entry = _outer(archive, RETAIL_RECORD_NAME), _outer(archive, RETAIL_CDF_NAME)
        require(record_entry is not None and cdf_entry is not None, "the image has no Portrait.iff / portrait.cdf")
        record = archive.read(record_entry.virtual_offset, record_entry.size)
        cdf = archive.read(cdf_entry.virtual_offset, cdf_entry.size)
        present = {e.name_id for e in archive.entries}
    taken = set(parse_record(record)[2])
    require(not ({member_hash(f"{i:04d}") for i in ids} & taken), "a bank id already has a portrait on this image")
    new_record, new_cdf, added = build_portraits(record, cdf, [*bank_faces(bank), *extra_faces])
    return dict(table=table, record=new_record, cdf=new_cdf, added=added,
                exists=(name_id(RECORD_NAME) in present, name_id(CDF_NAME) in present),
                pool_nick0=nick0(firsts, load_names()))


def apply_to_image(path: Path | str, read_xbe: Callable[[Path], bytes], write_xbe: Callable[[Path, bytes], None], *,
                   bank: Mapping[str, Any] | None = None,
                   progress: Callable[[str], None] | None = None,
                   extra_faces: Sequence[tuple[int, bytes]] = (),
                   extra_appended: Sequence[tuple[str, bytes]] = ()) -> dict[str, Any]:
    """Add the bank to a disc image COPY: new portrait record + aggregate, then the executable. b778-ee1: ``extra_faces``
    join the bank in the new record and ``extra_appended`` outers ride the same archive rewrite."""
    from . import nfl2k5_historic_styles as hs  # noqa: PLC0415
    say = progress or (lambda _m: None)
    path = Path(path)
    payload = read_xbe(path)
    require(xbe_status(payload) == "retail", f"the generator bytes are {xbe_status(payload)}; rebuild from a clean image")
    say("Rookie faces: reading rosters and portraits")
    p = plan(path, bank, extra_faces)
    require(not any(p["exists"]), "the image already carries a rookie-face record or aggregate")
    appended = [(RECORD_NAME, p["record"]), (CDF_NAME, p["cdf"]), *extra_appended, (FILLER, bytes(2048))]
    say(f"Rookie faces: writing {p['added']} new portraits")
    disc = hs.rewrite_archive(path, {}, appended)
    patched, xbe_receipt = xbe_apply(payload, p["table"])
    write_xbe(path, patched)
    say("Rookie faces: class-generator templates")
    templates_receipt = apply_templates(path)                      # b779-rf3
    hair_receipt = {"state": "off", "reason": "Hair styles is off"}
    from . import nfl2k5_hair_styles as hair_owner  # noqa: PLC0415 - b780 GEN1 Q81: the gate
    payload = read_xbe(path)
    if hair_owner.status(payload) == "applied":
        say("Rookie faces: hair styles from the faces")
        payload, hair_receipt = apply_hair(payload)
        write_xbe(path, payload)
    state = image_status(path, read_xbe, bank=bank)
    require(state == "applied", f"rookie faces read-back: {state}")
    return {"state": state, "faces_added": p["added"], "record": RECORD_NAME, "aggregate": CDF_NAME,
            "record_bytes": len(p["record"]), "aggregate_bytes": len(p["cdf"]),
            "record_sha256": sha(p["record"]), "aggregate_sha256": sha(p["cdf"]), "nick0": p["pool_nick0"],
            "table_sha256": sha(p["table"]), "xbe": xbe_receipt, "templates": templates_receipt, "hair": hair_receipt,
            "archive": {k: v for k, v in disc.items() if k != "packs"}}


def image_status(path: Path | str, read_xbe: Callable[[Path], bytes], *,
                 bank: Mapping[str, Any] | None = None) -> str:
    """retail | applied | foreign: the executable half, the new record and aggregate, and every bank face."""
    state = xbe_status(read_xbe(Path(path)))
    with _archive_entries(path) as archive:
        record_entry, cdf_entry = _outer(archive, RECORD_NAME), _outer(archive, CDF_NAME)
        if state == "retail":
            return "retail" if record_entry is None and cdf_entry is None else "foreign"
        if state != "applied" or record_entry is None or cdf_entry is None:
            return "foreign"
        record = archive.read(record_entry.virtual_offset, record_entry.size)
        count, slot, hashes = parse_record(record)
        if slot != SLOT or cdf_entry.size != count * SLOT:
            return "foreign"
        if record[RECORD_NAME_AT:RECORD_NAME_AT + 2 * len(CDF_NAME)] != CDF_NAME.encode("utf-16-le"):
            return "foreign"
        bank = bank or load_bank()
        index = {h: i for i, h in enumerate(hashes)}
        for pid in portrait_ids(bank):
            name = f"{pid:04d}"
            i = index.get(member_hash(name))
            if i is None:
                return "foreign"
            head = archive.read(cdf_entry.virtual_offset + i * SLOT + NAME_AT, NAME_BYTES)
            if head.decode("utf-16-le").split("\0")[0] != name:
                return "foreign"
    return "applied"
