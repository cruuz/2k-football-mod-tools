"""The classic Seamen's own crowd (job b81-seamen). EXPERIMENTAL / UNWITNESSED.

Every crowd loader formats
its file name from the team's art code (+0x10C), and the classic Seamen ride the Dolphins' code 14, so the stands
(``14{h,a}{d,r}{n,s}.iff``: the crowd strips and the sideline staff's ``coachshirt``), the fan cutaways (``cgfair14``,
``cgfoul14``, ``ns14``, ``tg14``), the cheerleaders (``ch14``) and the tunnel's inflatable helmet (``ih14``) were the
Dolphins'. No crowd set on the disc is neutral: every code's cutaway sets carry a logo (the clubs', the NFL shield,
the conferences', the created teams', ESPN's).

This owner gives the Seamen their own, in their colours (teal, black, white) with no Dolphins mark:

* fourteen new files under the art code ``SM`` (``SM{h,a}{d,r}{n,s}.iff``, ``cgfairSM``, ``cgfoulSM``, ``nsSM``,
  ``tgSM``, ``chSM``, ``ihSM``), each a copy of the Dolphins' retail file read from the user's own disc, with its
  textures recoloured: the Dolphins' aqua becomes the Seamen teal and their orange (and navy) becomes black, each texel
  keeping its shade (``recolour``; the cheerleaders' uniforms, with no skin, take every orange-red). The clothing,
  sign, plate, foam finger, box and face-paint pictures the 2026 fans art draws for Miami are drawn for the Seamen
  without their marks (``data/nfl2k5_classic_teams/crowd``, tools/b77/ss2_crowd.py: the same recolour, every logo and
  word inpainted to plain cloth); the eight painted chest letters (D-O-L-P-H-I-N-S) and the cheerleaders' logo decal
  are left clear; the inflatable helmet's two dolphin logos and its "Dolphins" plate word are refilled from the helmet
  around them at build time (``paint_out``, on the user's own texels); heads, digits, cement and chairs keep the
  retail bytes;
* after them one filler (``sm1_classic_crowd_end.bin``, 2,048 zero bytes): the archive's last file must end on a
  sector (``nfl2k5_historic_styles.rewrite_plan``), a copy is exactly as long as its retail file, and none of the
  Dolphins' fourteen ends on one (the last copy, ``ihSM.iff``, is the 41,456 bytes of ``ih14.iff``). Without it the
  step was left out of every build;
* the executable is written by the Studio's descriptor writer for built executables
  (``nfl2k5_depth_chart_storage.write_image_xbe``, the one ``mod_build._write_xbe_bytes`` uses), whatever its length
  (#44). The helper page lies past the pool the build's executable stage sizes (a late owner no earlier step reserves;
  in the release build that stage ends at 0x1532000, exactly where the page starts), so installing it adds pages to
  the file, which the fixed-span writer the step first used refuses ("fixed-span writer cannot grow a resource") after
  the archive is already rewritten. That writer also opens the copy buffered, which the build's optional-step journal
  cannot undo: a failure after it stops the build instead of leaving the step out (#44 review F1), so it is not used
  for an executable of the same length either. Whether the copy can take the new executable is checked before
  anything is written;
* the 's' stand packages (picked by venue code 48 alone, 0x62D68: ESPN Stadium, the Seamen's home) carry the classic
  field's own authored end zones (home ``endzone_south_*``, away ``endzone_north_*``, from
  ``data/nfl2k5_classic_teams/field``), because the field swap at 0x9C5DE binds the field's end zones to the first
  loaded textures of those names (review M1);
* a redirect in the executable: six helpers in one fixed allocator page (nfl2k5_xbe_space.CLASSIC_CROWD_VA,
  0x1532000), called at the six places that read the art code for these files (PROVED OFFLINE by static reading of
  the USA executable):

  - 0x12F2EC (``mov edx,[ebx]; mov eax,[edx+0x10C]``): a cutaway's one-argument texture set; ECX holds its format,
    and only ``ns%s.iff`` (0xE76BE4), ``tg%s.iff`` (0xE77FB0), ``ch%s.iff`` (0xE770F4) and ``ih%s.iff`` (0xE7704C)
    move (the trainer set ``tr%s.iff`` and the Super Bowl newspaper ``np%s.iff`` stay);
  - 0x12F304 (``mov eax,[ebx]; mov edx,[eax+0x10C]``): the two-argument ``cg%s%s.iff`` set (0xE76A68);
  - 0x62D86 (``mov eax,[0xB30B64]``) and 0x62DAD (``mov edx,[0xB30970]``): the away (``%sa%c%c.iff``) and home
    (``%sh%c%c.iff``) stand packages, from the match contexts 0xB30A58 and 0xB30864;
  - 0x1257DD (``mov edx,[eax+0x10C]``, after call 0x61C50) and 0x1257FF (``mov ecx,[eax+0x10C]``, after 0x61C60): the
    tunnel's home and away inflatable helmets (``ih%s.iff`` 0xE73AE0).

  Each helper replays the read and, when the team's identity (+0x118, the byte the superfan selector 0x81760 also
  reads) is the Seamen's (230), returns the ``SM`` text instead. Every other team reads its own code as before.

b81 art2 SM2: the same page also gives the Seamen their own uniform
choice and their own menu colours (PROVED OFFLINE by static reading of the USA executable; Unicorn on the native
Team Select, slot writers, card and loading-screen names and the kit loader, tests/mod_editor/
test_b81_seamen_kit_colours.py). The helpers sit at ``SM2_OFFSET`` (the crowd's helpers keep the first 256 bytes):

* Kit. The Seamen's record is the 1984 Dolphins template's, which keeps ten Dolphins year pairs (styles 1..10) beside
  their own style 14, and FUN_000e2a90 says style 0 (the 2026 Dolphins primary) always exists, so Team Select's
  uniform handlers (0xE2F70 / 0xE2FB0 / 0xE3050 / 0xE3090) stepped them through eleven Dolphins kits. Every game setup
  writes slot 0 (0x2C0AE2, 0x63A47, 0x77CA2, 0x13408A, 0x15DBA6, 0x2C535C, 0x2C548C, 0x2C560C) and the slot getters
  0xE3010 / 0xE30F0 feed the kit loader (0x615A0 through the step-down FUN_000e2f20), the card store 0x31EF10, the
  Team Select and Controller Assign prefetch (0x31EF40), the loading-screen and in-game helmet names
  ("helm_h%s_%1d" 0xF47F0, 0xF50A0, 0x1C1060), 0x34AD40 and the save/replay copy 0x738D6. For a team whose identity
  word is the Seamen's and whose own style byte (+0x192) is not 0 (their kit is on the disc), five hooks make that
  style the only one: 0xE2A90 (entry) says only it exists; 0xE2F20 (exit, 0xE2F42) steps every slot down to it; the
  getters 0xE3010 / 0xE30F0 return it for the setup's home / away team (0xE5FE68 / 0xE5FE6C, the team the game pairs
  with each slot: 0x617E0 copies those two into the match contexts); 0x320A9F (a menu that draws the managed team's
  helmet with the home slot) returns it for the team it draws (EBX). So the label reads "2006 Uniform", the loader
  names 14h14 / 14a14 and no card, helmet or loading picture asks for a Dolphins style. A slot writer's 0 stays in
  memory and is read as their style.
* Classic Washington. Redskins '82, '87 and '91 (identities 165 to 167) share the art code 29 with the Commanders, so
  their style 0 is the Commanders' uniform of today. Under the rule of nfl2k5_washington_alt_logos their record has no
  years for style 1; that is what the hooks look for (with Keep Washington Redskins style 1 keeps its years and nothing
  changes). Then style 0 does not exist for them, every other style is offered as its years say, and a number that does
  not exist, a slot writer's 0 or one out of an old save, is read as the team's own style (+0x192).
* Colours. The eight readers of the menu colour table 0x4E7FE0 (0x68D70 primary, 0x68DC0 secondary, 0x68E10 accent,
  0x68E60 background, 0x68EB0 / 0x68F10 darker / lighter, 0x6B5B0 / 0x6B630 menu background) find a row by the art
  code. For the Seamen identity each reader's entry jumps to its own retail "row found" code with the Seamen's row
  (``SEAMEN_COLOURS``, on this page) in place of the Dolphins'.
Every other team (and the Seamen without their own kit on the disc, for the kit hooks) runs the retail code: each hook
replays the bytes it replaced and returns to the next retail instruction. Two of the colour hooks lie inside the
scorebar's native guards; nfl2k5_scorebug_ingame recognises them whole (``shared_guard_fields``).

Its own build setting (``classic_crowd``, on in the experimental preset) and optional step, right after the classic
teams, which it needs.
"""
from __future__ import annotations

import hashlib
import os
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART_DIR = ROOT / "data/nfl2k5_classic_teams/crowd"
# b81-seamen review M1: the 's' stand packages are picked by venue code 48 alone (0x62D68: venue file name "48" -> 's'),
# and ESPN Stadium is the Seamen's home. Their end zone textures (home endzone_south_*, away endzone_north_*, P8 256x128,
# five mips) replace the field's end zones by name (the swap at 0x9C5DE binds endzone_S_L -> endzone_south_left ... to the
# first loaded TXTR), so they carry the classic field's own authored strips: the Seamen's end zone in every s48 game.
FIELD_DIR = ROOT / "data/nfl2k5_classic_teams/field"
END_ZONE_PARTS = ("left", "middle", "right")              # 256-texel thirds of the 768x128 strip, as classic_field
OWNER = "nfl2k5_classic_crowd"
CODE = "SM"                                   # the Seamen's own crowd code (file names only)
SOURCE_CODE = "14"                            # the Dolphins' files the Seamen's crowd is drawn from
IDENTITY = 230                                # nfl2k5_classic_teams.own_name_identity()
TEAL = (0, 146, 132)                          # #009284, the Seamen's teal (their kit and logo card)
BLACK = (34, 34, 36)                          # the black cloth at full light
AQUA_REF_VALUE = 151 / 255                    # the Dolphins' aqua (#008E97) at full light
ORANGE_REF_VALUE = 244 / 255                  # the Dolphins' orange (#F4581F)
STANDS = tuple(f"{side}{weather}{event}" for side in "ha" for weather in "dr" for event in "ns")
CUTAWAYS = ("cgfair{}", "cgfoul{}", "ns{}", "tg{}", "ch{}", "ih{}")   # review S1: + the cheerleaders, the tunnel helmet
FILES = tuple([(f"{CODE}{s}.iff", f"{SOURCE_CODE}{s}.iff") for s in STANDS]
              + [(c.format(CODE) + ".iff", c.format(SOURCE_CODE) + ".iff") for c in CUTAWAYS])
# #44 (11/27): packaging only, never loaded. The archive's last file must end on a sector and no copy of a Dolphins
# file does, so the step always closes its fourteen files with this one (as the classic teams, the historic styles and
# the rookie faces close theirs).
FILLER = "sm1_classic_crowd_end.bin"
SECTOR = 2048
PICTURES = ("tshirt", "jersey", "sweatshirt", "varsity", "puffyjacket", "hardhat", "crowdsign", "foamfinger", "boxlogo",
            "fanplate", "head03")
CLEAR = tuple(f"noshirtns{n:02d}" for n in range(1, 9))     # the painted chest letters
DECALS = ("uniformlogo",)
WARM = ("uniformfair", "uniformfoul")          # no skin or lips: recolour(warm=True)                     # the cheerleaders' Dolphins logo decal (on transparency): cleared
RECOLOURED = ("coachshirt", "uniformfair", "uniformfoul") + tuple(f"p{n:03d}" for n in range(1, 17))
# review S1: the tunnel's inflatable helmet (ihSM): recoloured, and its marks painted out from the helmet around them
# (two dolphin logos and the "Dolphins" plate word; boxes in texels of the retail 256x256 texture, each holding the
# whole mark: its saturated texels grown by MARK_GROW are refilled by diffusion from their neighbours)
PAINTED_OUT = {"inflatablehelmet": ((48, 42, 101, 109), (48, 147, 101, 214), (202, 65, 245, 78))}
MARK_GROW = 3
# b81 art2: the
# stands' TSETs were recoloured by palette only, which left (1) the Dolphins logo on the assistant coaches' teal shirts
# (coach_asst_1..3, one TSET in all eight stand files: the dolphin on the left sleeve and on the left chest) and (2)
# orange-red flecks on the cheerleaders' rain outfits (cheerleader00/01, home files: the plain recolour keeps orange of
# lower saturation) and a small round emblem on their tops. Now the shirts' two marks and the emblem are refilled from
# the cloth around them (``paint_out_tset``, boxes in texels of the retail level 0) and the cheerleaders take the warm
# recolour, as their cutaway uniforms do.
TSET_PAINTED_OUT = {**{f"coach_asst_{n}": ((0, 12, 12, 32), (97, 75, 122, 94)) for n in (1, 2, 3)},
                    **{f"cheerleader0{n}": ((194, 47, 206, 60),) for n in (0, 1)}}   # the round emblem on the top
TSET_WARM = ("cheerleader00", "cheerleader01")
PAINTED_HEADS = ("head01", "head02")          # the Dolphins' face paint (head03 is a picture)
HEAD_FACE_TOP = 32                            # rows above this hold the ear, teeth and lips


class ClassicCrowdError(ValueError):
    """The crowd files or the redirect cannot be made."""


UI_LABEL = "Seamen crowd, uniform choice and menu colours (classic)"
HELP_TEXT = ("EXPERIMENTAL / UNWITNESSED. When the 2006 Seamen play, the fans in the stands, the crowd cutaways, the "
             "cheerleaders and the tunnel's inflatable helmet wear Seamen teal, black and white with no Dolphins marks, "
             "and ESPN Stadium (their home) shows their own end zones, instead of the Dolphins' sets they share a slot "
             "with. Uniform select offers them only their own 2006 uniform (no Dolphins uniform), and the menus show "
             "them in teal and black instead of the Dolphins' aqua and orange. Made from your own disc's Dolphins "
             "files. Built only with the Classic teams in Quick Game option.")


def require(ok, message):
    if not ok:
        raise ClassicCrowdError("classic crowd: " + message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


# -- colour ---------------------------------------------------------------------------------------------------------

def recolour(rgba, *, warm=False):
    """The Dolphins' aqua becomes the Seamen teal and their orange and navy become black, each texel keeping its shade
    (its HSV value against the colour's full-light value); every other texel (white, greys, skin, the transparent
    key) stays. ``rgba`` is an (h, w, 4) uint8 array; returns a new one. ``warm``: a texture with no skin or lips (the
    cheerleaders' uniforms, review S1) takes every saturated orange-red down to hue 0 and into its shading as well."""
    import numpy as np
    a = np.asarray(rgba, np.uint8)
    rgb = a[..., :3].astype(np.float64) / 255.0
    mx, mn = rgb.max(axis=2), rgb.min(axis=2)
    value, chroma = mx, mx - mn
    sat = np.where(mx > 0, chroma / np.maximum(mx, 1e-9), 0.0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    hue = np.zeros_like(mx)
    nz = chroma > 1e-9
    hr = nz & (mx == r)
    hg = nz & (mx == g) & ~hr
    hb = nz & ~hr & ~hg
    hue[hr] = (60 * ((g - b)[hr] / chroma[hr])) % 360
    hue[hg] = 60 * ((b - r)[hg] / chroma[hg]) + 120
    hue[hb] = 60 * ((r - g)[hb] / chroma[hb]) + 240
    aqua = (hue >= 160) & (hue <= 205) & (sat >= 0.30) & (value >= 0.10)
    # bright, fully saturated orange only: red lips (hue < 12), skin and hair in shadow (lower value or saturation) stay
    orange = (hue >= 12) & (hue <= 36) & (sat >= 0.72) & (value >= 0.55)
    if warm:
        orange = ((hue <= 36) | (hue >= 350)) & (sat >= 0.60) & (value >= 0.20)
    navy = (hue > 205) & (hue <= 250) & (sat >= 0.45) & (value < 0.55)
    out = a.copy().astype(np.float64)
    teal = np.asarray(TEAL, np.float64)[None, :]
    black = np.asarray(BLACK, np.float64)[None, :]
    out[aqua, :3] = teal * np.clip(value[aqua] / AQUA_REF_VALUE, 0, 1.6)[:, None]
    out[orange, :3] = black * np.clip(value[orange] / ORANGE_REF_VALUE, 0, 1.4)[:, None]
    out[navy, :3] = black * np.clip(value[navy] / 0.42, 0, 1.4)[:, None]
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


# -- the executable: the redirect ------------------------------------------------------------------------------------

CODE_SIZE = 0x1000                                   # one fixed page (nfl2k5_xbe_space.CLASSIC_CROWD_VA); the pool is RWX
REQUESTS = ((OWNER, "code", CODE_SIZE, CODE_SIZE),)  # = nfl2k5_xbe_space.CLASSIC_CROWD_REQUEST
# A fixed page never advances the pool cursor and every other pool owner steps over it, so installing it at the classic
# teams step moves no owner and no later owner can take it. A code owner in the late order moved v3 addresses, and a
# read-only owner after the classic block pushed v3 sets into the pool (test_nfl2k5_allocator_pool, 11/25).
FORMAT_CG, FORMAT_NS, FORMAT_TG = 0xE76A68, 0xE76BE4, 0xE77FB0     # cg%s%s.iff, ns%s.iff, tg%s.iff (UTF-16)
FORMAT_CH, FORMAT_IH = 0xE770F4, 0xE7704C     # review S1: the cutaway sets ch%s.iff (cheerleaders), ih%s.iff (helmet)
FORMAT_IH_TUNNEL = 0xE73AE0                   # the tunnel loader's own ih%s.iff (0x1257EC, 0x12580E)
HOME_CODE, AWAY_CODE = 0xB30970, 0xB30B64                          # the match contexts' +0x10C (0xB30864, 0xB30A58)
HOME_ID, AWAY_ID = 0xB3097C, 0xB30B70                              # their +0x118
# (name, site VA, retail bytes): each site becomes "call helper" and NOP padding to the retail length
SITES = (("cutaway_set", 0x12F2EC, bytes.fromhex("8b138b820c010000")),    # mov edx,[ebx]; mov eax,[edx+0x10C]
         ("cutaway_cg", 0x12F304, bytes.fromhex("8b038b900c010000")),     # mov eax,[ebx]; mov edx,[eax+0x10C]
         ("stands_away", 0x62D86, bytes.fromhex("a1640bb300")),           # mov eax,[0xB30B64]
         ("stands_home", 0x62DAD, bytes.fromhex("8b157009b300")),         # mov edx,[0xB30970]
         # review S1: the tunnel's inflatable helmets, after call 0x61C50 (home context) / 0x61C60 (away context)
         ("helmet_home", 0x1257DD, bytes.fromhex("8b900c010000")),        # mov edx,[eax+0x10C]
         ("helmet_away", 0x1257FF, bytes.fromhex("8b880c010000")))        # mov ecx,[eax+0x10C]
# The retail formats and context fields the helpers depend on (read once, pinned): the three format strings.
FORMAT_TEXTS = ((FORMAT_CG, "cg%s%s.iff"), (FORMAT_NS, "ns%s.iff"), (FORMAT_TG, "tg%s.iff"), (FORMAT_CH, "ch%s.iff"),
                (FORMAT_IH, "ih%s.iff"), (FORMAT_IH_TUNNEL, "ih%s.iff"))


def _u32(value):
    return struct.pack("<I", value & 0xFFFFFFFF)


def code_for(va):
    """(the page's bytes, {helper name: VA}): the crowd's text and helpers in the first 256 bytes (``_crowd_code``), then
    the SM2 block at ``SM2_OFFSET`` (the Seamen's colour row and the kit and colour helpers, ``_sm2_code``)."""
    head, labels = _crowd_code(va)
    block, more = _sm2_code(va + SM2_OFFSET, va)
    require(len(head) <= SM2_OFFSET and SM2_OFFSET + len(block) <= CODE_SIZE, "the page's two blocks overlap or overflow")
    labels.update(more)
    return (head.ljust(SM2_OFFSET, b"\xcc") + block).ljust(CODE_SIZE, b"\xcc"), labels


def _crowd_code(va):
    """(the crowd block's bytes, {helper name: VA}). Offset 0: "SM" (UTF-16, NUL); then the six helpers (177 B). Each
    replays the site's own read(s) and, when the team's identity byte is the Seamen's, returns the SM text instead; flags
    are free at every site (the next instructions set or ignore them) and no other register changes."""
    text = va
    out = bytearray(CODE.encode("utf-16le") + b"\0\0")
    out = out.ljust(8, b"\0")
    labels = {}

    def helper(name, body):
        labels[name] = va + len(out)
        out.extend(body)

    # cutaway_set: EBX -> team pointer; ECX = the set's format; ns/tg/ch/ih move (the trainer set tr%s and the Super
    # Bowl newspaper np%s stay)
    sub = b"\xb8" + _u32(text) + b"\xc3"                               # mov eax, SM ; ret
    tail = b""
    moved = (FORMAT_NS, FORMAT_TG, FORMAT_CH, FORMAT_IH)
    for k, fmt in enumerate(moved[:-1]):                                 # cmp ecx,fmt ; je sub
        tail += b"\x81\xf9" + _u32(fmt) + b"\x74" + bytes([8 * (len(moved) - 1 - k)])   # over the pairs left
    tail += b"\x81\xf9" + _u32(moved[-1]) + b"\x75" + bytes([len(sub) - 1])   # cmp ecx,ih ; jne ret
    helper("cutaway_set", b"\x8b\x13" + b"\x8b\x82\x0c\x01\x00\x00"     # mov edx,[ebx] ; mov eax,[edx+0x10C]
           + b"\x80\xba\x18\x01\x00\x00" + bytes([IDENTITY])           # cmp byte [edx+0x118], 230
           + b"\x75" + bytes([len(tail) + len(sub) - 1]) + tail + sub)  # jne ret
    # cutaway_cg: EBX -> team pointer; ECX = the format; only cg%s%s moves
    sub = b"\xba" + _u32(text) + b"\xc3"                               # mov edx, SM ; ret
    tail = b"\x81\xf9" + _u32(FORMAT_CG) + b"\x75" + bytes([len(sub) - 1])
    helper("cutaway_cg", b"\x8b\x03" + b"\x8b\x90\x0c\x01\x00\x00"      # mov eax,[ebx] ; mov edx,[eax+0x10C]
           + b"\x80\xb8\x18\x01\x00\x00" + bytes([IDENTITY])           # cmp byte [eax+0x118], 230
           + b"\x75" + bytes([len(tail) + len(sub) - 1]) + tail + sub)
    # stands_away / stands_home: the match contexts' code pointer and identity
    sub = b"\xb8" + _u32(text) + b"\xc3"
    helper("stands_away", b"\xa1" + _u32(AWAY_CODE) + b"\x80\x3d" + _u32(AWAY_ID) + bytes([IDENTITY])
           + b"\x75" + bytes([len(sub) - 1]) + sub)
    sub = b"\xba" + _u32(text) + b"\xc3"
    helper("stands_home", b"\x8b\x15" + _u32(HOME_CODE) + b"\x80\x3d" + _u32(HOME_ID) + bytes([IDENTITY])
           + b"\x75" + bytes([len(sub) - 1]) + sub)
    # review S1: the tunnel's inflatable helmets: EAX is the match context 0x61C50 / 0x61C60 returned
    sub = b"\xba" + _u32(text) + b"\xc3"                               # mov edx, SM ; ret
    helper("helmet_home", b"\x8b\x90\x0c\x01\x00\x00"                  # mov edx,[eax+0x10C]
           + b"\x80\xb8\x18\x01\x00\x00" + bytes([IDENTITY])           # cmp byte [eax+0x118], 230
           + b"\x75" + bytes([len(sub) - 1]) + sub)
    sub = b"\xb9" + _u32(text) + b"\xc3"                               # mov ecx, SM ; ret
    helper("helmet_away", b"\x8b\x88\x0c\x01\x00\x00"                  # mov ecx,[eax+0x10C]
           + b"\x80\xb8\x18\x01\x00\x00" + bytes([IDENTITY])
           + b"\x75" + bytes([len(sub) - 1]) + sub)
    require(len(out) <= SM2_OFFSET, "helpers exceed their 256 bytes")
    return bytes(out), labels


# -- SM2: the Seamen's uniform choice and menu colours (b81 art2; the module docstring has the story) -----------------

SM2_OFFSET = 0x100                            # the SM2 block in the page; the crowd's helpers keep the first 256 bytes
IDENTITY_FIELD, STYLE_FIELD = 0x118, 0x192    # team record: the identity word, the team's own style (kit index) byte
YEARS_FIELD, LAST_STYLE = 0x15A, 14           # team record: the year pairs of styles 1..14
OLD_WASHINGTON = (165, 167)                   # the identities of Redskins '82, '87, '91 (first, last)
HOME_TEAM, AWAY_TEAM = 0xE5FE68, 0xE5FE6C     # the setup's home / away team (getters 0x77B00 / 0x77B40)
HOME_SLOT, AWAY_SLOT = 0xE60210, 0xE60214     # their uniform slots (getters 0xE3010 / 0xE30F0, setters 0xE3000 / 0xE30E0)
SLOT_DISPATCH, SLOT_ABSENT = 0xE2A98, 0xE2C2F  # FUN_000e2a90's jump-table dispatch and its "no such style" exit
COLOUR_TABLE, COLOUR_STRIDE = 0x4E7FE0, 0x1C  # the menu colour table (80 rows keyed by the art code)
# The Seamen's menu colour row, in the table's layout (nfl2k5_team_names_2026: +4 the menu background scale, +8 primary,
# +0xC secondary, +0x10 "the background uses the secondary", +0x12 "the secondary is the darker", +0x14 accent,
# +0x18 translucent background), drawn by the 2026 colour rules (data/nfl2k5_team_colours_2026.json "rules"):
#   primary    their teal 009284 (data/nfl2k5_classic_teams/kits.json K14: "Primary colour 009284 sampled from the
#              Information screen"; the crowd's TEAL; the scorebug panel's anchor is the same teal family, 02A081);
#   secondary  black, written as retail's near-black 101010 (the rule; their facemask, the anchor's outline, and the
#              crowd's recolour turns the Dolphins' orange to black);
#   scale      0.90: the primary's Rec.709 luma (114) brought to retail's band ("light darkened to lum 105", rounded to
#              0.05 as every 2026 row: Dolphins 0.95, Titans 0.75);
#   flags      0 / 1: the background is the primary (not white, silver or grey) and the secondary is the darker;
#   accent     the teal (a slot colour; the teal-and-black Jaguars' row takes its teal the same way, and black would
#              vanish on the dark menu);
#   background C0005A52: the kit's own dark teal (tools/b77/ss2_kit.py TEAL_DARK, the road numbers), alpha C0 as every
#              row and no brighter than the Dolphins' retail C00A5F60.
SEAMEN_COLOURS = dict(scale=0.90, primary=0xFF009284, secondary=0xFF101010, flag10=0, flag12=1, accent=0xFF009284,
                      background=0xC0005A52)
# (name, site VA, retail bytes, form): "jmp" = jump to the helper, "call" = call it; NOP padding to the retail length
KIT_SITES = (("kit_valid", 0xE2A90, bytes.fromhex("85c00f8497010000"), "jmp"),        # test eax,eax; je 0xE2C2F
             ("kit_step", 0xE2F42, bytes.fromhex("8bc25ec390"), "jmp"),               # mov eax,edx; pop esi; ret; (pad)
             ("kit_home_slot", 0xE3010, bytes.fromhex("a11002e600"), "jmp"),           # mov eax,[0xE60210]
             ("kit_away_slot", 0xE30F0, bytes.fromhex("a11402e600"), "jmp"),           # mov eax,[0xE60214]
             ("kit_managed_slot", 0x320A9F, bytes.fromhex("e86c25dcff"), "call"))      # call 0xE3010 (EBX: the team drawn)
# (name, reader entry, its retail "row found" code after the index scaling, the register that holds the row offset there)
COLOUR_SITES = (("colour_primary", 0x68D70, 0x68DA9, "edi"),       # mov eax,[edi+0x4E7FE8]
                ("colour_secondary", 0x68DC0, 0x68DF9, "edi"),     # mov eax,[edi+0x4E7FEC]
                ("colour_accent", 0x68E10, 0x68E49, "edi"),        # mov eax,[edi+0x4E7FF4]
                ("colour_background", 0x68E60, 0x68E9F, "edi"),    # mov eax,[edi+0x4E7FF8] (the index store 0xB35050 has no reader)
                ("colour_darker", 0x68EB0, 0x68EEB, "eax"),        # cmp word [eax+0x4E7FF2],0 ...
                ("colour_lighter", 0x68F10, 0x68F4B, "eax"),
                ("colour_menu", 0x6B5B0, 0x6B5EB, "eax"),          # cmp word [eax+0x4E7FF0],0 ... call 0x69FA0
                ("colour_menu_other", 0x6B630, 0x6B66B, "eax"))    # (no static caller; hooked so no reader is left out)
COLOUR_ENTRY = bytes.fromhex("85c9535657")                          # test ecx,ecx; push ebx; push esi; push edi
# Retail code the helpers return into or rely on (va, size, sha256 of the retail bytes): anything else there is foreign.
GUARDS = ((0xE2A98, 472, "26a2ae757a64c16b616a6df5e579c5c3b03ddb2e19930c558e846b12324d62f9"),   # E2A90's cases + table
          (0xE2F20, 34, "9e87b9e4280e2c01cb08d11b5488fbfea5df8959047cc1a229ce35042762a4cd"),    # E2F20 up to its exit
          (0x320A60, 63, "ed939e449adee85d30d57b2f13f061a239cf7948b25455f140456dd0f6bd108d"),   # EBX = the team drawn
          (0x320AA4, 15, "c5c0464fee9d4112134e588e125b5497aa69e6e768977e2544c86aef3ab7eaa6"),
          (0x68D75, 62, "1e5c8d7a396a71227dbcad3ae30e3991ac9344d07bfff36b005ebe0bd93fdef2"),    # the eight readers' bodies
          (0x68DC5, 62, "ced384e7df28fb443d2c9291c73b06ebfb4b0c30bc593b91bd8e95a7fb46bc4c"),
          (0x68E15, 62, "5665eb09f60bfb71d7d53249934b3e750b846a38c1356f110a18ecbb908787ae"),
          (0x68E65, 68, "c46172749f422f68b8b417b24198559853c1407e2c79f388f1363ca26b0c16c0"),
          (0x68EB5, 84, "6f358c85d09a621342d8ccf46de7ad29e0c1c04d1fb9544687c26b9549dd6d86"),
          (0x68F15, 84, "817a73cca7cefb87da99909042140c590a525902429ca6b746700584a4991d9a"),
          (0x6B5B5, 114, "5042615d3d935c0d438c982c159aad5ecd305f335885cd364fe8091d954564b8"),
          (0x6B635, 114, "d9ff4a03e7a2ee6d13ebbfa56889a3301501bbb50c7d01de1fac4de026010eb2"))


class _Code:
    """A few x86 forms with labels: raw bytes, and rel8 / rel32 jumps and calls to a label or an absolute VA."""

    def __init__(self, va):
        self.va, self.items = va, []

    def raw(self, data):
        self.items.append(bytes(data))

    def label(self, name):
        self.items.append(("label", name))

    def rel8(self, opcode, target):
        self.items.append(("rel8", bytes(opcode), target))

    def rel32(self, opcode, target):
        self.items.append(("rel32", bytes(opcode), target))

    def assemble(self):
        def size(item):
            if isinstance(item, bytes):
                return len(item)
            return 0 if item[0] == "label" else len(item[1]) + (1 if item[0] == "rel8" else 4)
        labels, at = {}, self.va
        for item in self.items:
            if not isinstance(item, bytes) and item[0] == "label":
                require(item[1] not in labels, f"label {item[1]} twice")
                labels[item[1]] = at
            at += size(item)
        out = bytearray()
        for item in self.items:
            if isinstance(item, bytes):
                out += item
            elif item[0] != "label":
                kind, opcode, target = item
                end = self.va + len(out) + len(opcode) + (1 if kind == "rel8" else 4)
                rel = (labels[target] if isinstance(target, str) else target) - end
                if kind == "rel8":
                    require(-128 <= rel <= 127, f"short jump to {target} out of range")
                    out += opcode + struct.pack("<b", rel)
                else:
                    out += opcode + struct.pack("<i", rel)
        return bytes(out), labels


def _sm2_code(va, page_va):
    """(the SM2 block's bytes at ``va``, {helper name: VA}). The row first, then the helpers. Registers: every helper
    keeps what its retail bytes kept (the getters change EAX only, as `mov eax,[slot]`; E2A90 keeps ECX and EDX; E2F20
    leaves EAX = ECX = EDX = the style, as its own exit does; a colour reader's Seamen path enters the reader's own
    "row found" code with the pushes it made). The team pointer is only tested against zero (JECXZ), never ordered."""
    c = SEAMEN_COLOURS
    u32 = _u32
    a = _Code(va)
    a.raw(struct.pack("<IfIIHHII", page_va, c["scale"], c["primary"], c["secondary"], c["flag10"], c["flag12"],
                      c["accent"], c["background"]))                       # 28 bytes, key -> the "SM" text
    a.raw(b"\xcc" * 4)
    # is_seamen: ZF set when ECX is a team record whose identity word is the Seamen's; every register kept
    a.label("is_seamen")
    a.rel8(b"\xe3", "is_seamen_null")                                       # jecxz
    a.raw(b"\x66\x81\xb9" + u32(IDENTITY_FIELD) + struct.pack("<H", IDENTITY) + b"\xc3")   # cmp word [ecx+0x118],230; ret
    a.label("is_seamen_null")
    a.raw(b"\x83\xf9\x01\xc3")                                              # cmp ecx,1 (ECX = 0: ZF clear); ret
    # old_washington: ZF set when ECX is a classic Redskins record without years for style 1 and with a style of its own
    a.label("old_washington")
    a.rel8(b"\xe3", "old_washington_no")                                    # jecxz
    a.raw(b"\x66\x81\xb9" + u32(IDENTITY_FIELD) + struct.pack("<H", OLD_WASHINGTON[0]))   # cmp word [ecx+0x118],165
    a.rel8(b"\x72", "old_washington_no")                                    # jb
    a.raw(b"\x66\x81\xb9" + u32(IDENTITY_FIELD) + struct.pack("<H", OLD_WASHINGTON[1]))   # cmp word [ecx+0x118],167
    a.rel8(b"\x77", "old_washington_no")                                    # ja
    a.raw(b"\x80\xb9" + u32(STYLE_FIELD) + b"\x00")                         # cmp byte [ecx+0x192],0
    a.rel8(b"\x74", "old_washington_no")
    a.raw(b"\x83\xb9" + u32(YEARS_FIELD) + b"\x00\xc3")                     # cmp dword [ecx+0x15A],0; ret
    a.label("old_washington_no")
    a.raw(b"\x85\xe4\xc3")                                                  # test esp,esp (ZF clear); ret
    # own_style: EAX = the team's own style byte when ECX is the Seamen's record and that byte is not 0, or a classic
    # Redskins record for which style EAX does not exist; else EAX kept
    a.label("own_style")
    a.rel32(b"\xe8", "is_seamen")
    a.rel8(b"\x75", "own_style_washington")
    a.raw(b"\x80\xb9" + u32(STYLE_FIELD) + b"\x00")                         # cmp byte [ecx+0x192],0
    a.rel8(b"\x74", "own_style_done")
    a.raw(b"\x0f\xb6\x81" + u32(STYLE_FIELD))                               # movzx eax, byte [ecx+0x192]
    a.label("own_style_done")
    a.raw(b"\xc3")
    a.label("own_style_washington")
    a.rel32(b"\xe8", "old_washington")
    a.rel8(b"\x75", "own_style_done")
    a.raw(b"\x51\x50\x91\x83\xf9" + bytes([LAST_STYLE]))                    # push ecx; push eax; xchg eax,ecx; cmp ecx,14
    a.rel8(b"\x77", "own_style_absent")                                     # ja
    a.rel32(b"\xe8", "kit_valid")
    a.raw(b"\x85\xc0\x58\x59")                                              # test eax,eax; pop eax; pop ecx (flags kept)
    a.rel8(b"\x75", "own_style_done")
    a.raw(b"\x0f\xb6\x81" + u32(STYLE_FIELD) + b"\xc3")                     # movzx eax, byte [ecx+0x192]; ret
    a.label("own_style_absent")
    a.raw(b"\x58\x59\x0f\xb6\x81" + u32(STYLE_FIELD) + b"\xc3")             # pop eax; pop ecx; movzx eax, byte [ecx+0x192]; ret
    # the slot getters 0xE3010 / 0xE30F0: the slot, or the setup team's own style when that team is the Seamen
    for name, slot, team in (("kit_home_slot", HOME_SLOT, HOME_TEAM), ("kit_away_slot", AWAY_SLOT, AWAY_TEAM)):
        a.label(name)
        a.raw(b"\xa1" + u32(slot) + b"\x51" + b"\x8b\x0d" + u32(team))      # mov eax,[slot]; push ecx; mov ecx,[team]
        a.rel32(b"\xe8", "own_style")
        a.raw(b"\x59\xc3")                                                  # pop ecx; ret
    # 0x320A9F: the home slot as the getter reads it, keyed to the team that menu draws (EBX)
    a.label("kit_managed_slot")
    a.raw(b"\xa1" + u32(HOME_SLOT) + b"\x51\x8b\xcb")                       # mov eax,[0xE60210]; push ecx; mov ecx,ebx
    a.rel32(b"\xe8", "own_style")
    a.raw(b"\x59\xc3")
    # E2F20's exit (ESI = the team, EDX = the stepped-down slot): the retail result, or the Seamen's own style
    a.label("kit_step")
    a.raw(b"\x8b\xc2\x8b\xce")                                              # mov eax,edx; mov ecx,esi
    a.rel32(b"\xe8", "own_style")
    a.raw(b"\x8b\xd0\x8b\xc8\x5e\xc3")                                      # mov edx,eax; mov ecx,eax; pop esi; ret
    # E2A90's entry (EAX = the team, ECX = the style): for the Seamen with their own style only that style exists, for
    # the classic Redskins every style but 0
    a.label("kit_valid")
    a.raw(b"\x85\xc0")                                                      # test eax,eax
    a.rel32(b"\x0f\x84", SLOT_ABSENT)                                       # je 0xE2C2F (xor eax,eax; ret)
    a.raw(b"\x51\x8b\xc8")                                                  # push ecx; mov ecx,eax
    a.rel32(b"\xe8", "is_seamen")
    a.raw(b"\x59")                                                          # pop ecx (flags kept)
    a.rel8(b"\x75", "kit_valid_washington")
    a.raw(b"\x80\xb8" + u32(STYLE_FIELD) + b"\x00")                         # cmp byte [eax+0x192],0
    a.rel8(b"\x74", "kit_valid_retail")
    a.raw(b"\x52\x0f\xb6\x90" + u32(STYLE_FIELD)                            # push edx; movzx edx, byte [eax+0x192]
          + b"\x33\xc0\x3b\xca\x0f\x94\xc0\x5a\xc3")                        # xor eax,eax; cmp ecx,edx; sete al; pop edx; ret
    a.label("kit_valid_washington")
    a.raw(b"\x85\xc9")                                                      # test ecx,ecx
    a.rel8(b"\x75", "kit_valid_retail")
    a.raw(b"\x51\x8b\xc8")                                                  # push ecx; mov ecx,eax
    a.rel32(b"\xe8", "old_washington")
    a.raw(b"\x59")                                                          # pop ecx (flags kept)
    a.rel8(b"\x75", "kit_valid_retail")
    a.raw(b"\x33\xc0\xc3")                                                  # xor eax,eax; ret
    a.label("kit_valid_retail")
    a.rel32(b"\xe9", SLOT_DISPATCH)                                         # jmp 0xE2A98 (jmp [ecx*4+0xE2C34])
    # the colour readers: their own pushes, then the Seamen's row in place of the found row, or the retail lookup
    row_offset = va - COLOUR_TABLE                                          # [row_offset + 0x4E7FE0 + field] = row field
    for name, entry, resume, register in COLOUR_SITES:
        a.label(name)
        a.raw(b"\x53\x56\x57")                                              # push ebx; push esi; push edi
        a.rel32(b"\xe8", "is_seamen")
        a.rel8(b"\x74", name + "_seamen")
        a.raw(b"\x85\xc9")                                                  # test ecx,ecx
        a.rel32(b"\xe9", entry + len(COLOUR_ENTRY))                         # the retail `je` on a NULL team, then the lookup
        a.label(name + "_seamen")
        a.raw((b"\xbf" if register == "edi" else b"\xb8") + u32(row_offset))
        a.rel32(b"\xe9", resume)
    return a.assemble()


def _sm2_sites():
    """(name, site VA, retail bytes, form) for the 13 SM2 sites."""
    return tuple(KIT_SITES) + tuple((name, entry, COLOUR_ENTRY, "jmp") for name, entry, _resume, _reg in COLOUR_SITES)


def sm2_site_edits(page_va):
    """(name, site VA, retail bytes, hooked bytes) for the 13 SM2 sites with the page at ``page_va``."""
    _code, labels = code_for(page_va)
    out = []
    for name, va, retail, form in _sm2_sites():
        hook = (b"\xe8" if form == "call" else b"\xe9") + struct.pack("<i", labels[name] - va - 5)
        out.append((name, va, retail, hook + b"\x90" * (len(retail) - len(hook))))
    return tuple(out)


def shared_guard_fields():
    """(va, retail bytes, hooked bytes, label) of the SM2 hooks that lie inside other owners' pinned guards (the
    scorebar's primary and secondary readers, nfl2k5_scorebug_ingame.shared_fields), at the fixed page."""
    from . import nfl2k5_xbe_space as space
    inside = {0x68D70: "classic_crowd.colour_primary", 0x68DC0: "classic_crowd.colour_secondary"}
    return tuple((va, retail, hook, inside[va]) for _name, va, retail, hook in sm2_site_edits(space.CLASSIC_CROWD_VA)
                 if va in inside)


def _guards_ok(image):
    return all(hashlib.sha256(image.read(va, size)).hexdigest() == digest for va, size, digest in GUARDS)


def site_bytes(name, labels):
    va, retail = next((v, r) for n, v, r in SITES if n == name)
    call = b"\xe8" + struct.pack("<i", labels[name] - va - 5)
    return call + b"\x90" * (len(retail) - len(call))


def allocation(payload):
    from . import nfl2k5_xbe_space as space
    rows = [a for a in space.layout(payload)["allocations"] if a["owner"] == OWNER]
    require(len(rows) == 1 and rows[0]["kind"] == "code" and rows[0]["size"] == CODE_SIZE
            and rows[0]["va"] == space.CLASSIC_CROWD_VA, "the crowd owner is not allocated at its fixed page")
    return rows[0]


def _reserved(payload):
    try:
        allocation(payload)
        return True
    except (ValueError, KeyError):
        return False


def _formats_ok(image):
    for va, text in FORMAT_TEXTS:
        raw = (text + "\0").encode("utf-16le")
        if image.read(va, len(raw)) != raw:
            return False
    return True


def _previous_content(va):
    """b81 art2: the page as the first version installed it (#44, every beta 81 build before SM2): the crowd's text and
    six helpers alone (the same bytes the page now keeps in its first 256), int3 after them."""
    head, _labels = _crowd_code(va)
    return head.ljust(CODE_SIZE, b"\xcc")


def xbe_status(payload):
    """'retail' (every crowd and SM2 site retail, the owner absent or empty), 'applied' (the helpers in the owner and every
    site calling them), 'previous' (b81 art2: the first version, the crowd's helpers and six sites only, every SM2 site
    retail; apply_xbe upgrades it in place), else 'foreign'. The retail code the SM2 helpers return into (GUARDS) must be
    retail in all of them."""
    from .nfl2k5_cave_oracle import XbeImage
    try:
        image = XbeImage(payload)
        if not _formats_ok(image) or not _guards_ok(image):
            return "foreign"
        sites = {name: image.read(va, len(retail)) for name, va, retail in SITES}
        sm2 = {name: image.read(va, len(retail)) for name, va, retail, _form in _sm2_sites()}
        retail_sites = (all(sites[n] == r for n, _v, r in SITES)
                        and all(sm2[n] == r for n, _v, r, _f in _sm2_sites()))
        if not _reserved(payload):
            return "retail" if retail_sites else "foreign"
        a = allocation(payload)
        body = image.read(a["va"], CODE_SIZE)
        content, labels = code_for(a["va"])
        if body in (bytes(CODE_SIZE), b"\xcc" * CODE_SIZE):
            return "retail" if retail_sites else "foreign"
        crowd_hooked = all(sites[n] == site_bytes(n, labels) for n, _v, _r in SITES)
        if (body == _previous_content(a["va"]) and crowd_hooked
                and all(sm2[n] == r for n, _v, r, _f in _sm2_sites())):
            return "previous"
        if body != content:
            return "foreign"
        hooked = (crowd_hooked
                  and all(sm2[n] == hook for n, _v, _r, hook in sm2_site_edits(a["va"])))
        return "applied" if hooked else "foreign"
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def apply_xbe(payload):
    """Install the helpers (reserving the owner when the first space pass did not) and point the six crowd sites and the
    thirteen SM2 sites at them. Refused without the classic teams (the Seamen exist only with them). Replay is a no-op."""
    from . import nfl2k5_xbe_space as space
    from . import nfl2k5_classic_teams as classic
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    try:
        teams = classic.xbe_status(payload)
    except (ValueError, KeyError, IndexError, struct.error):
        teams = "foreign"
    require(teams == "applied", f"the classic teams are not installed in this executable ({teams}); the Seamen exist "
                                "only with them")
    state = xbe_status(payload)
    require(state in ("retail", "applied", "previous"), f"the executable's crowd sites are {state}")
    if state == "applied":
        return payload, dict(status="already_applied", changed_bytes=0)
    before = payload
    reservation = {}
    if not _reserved(payload):
        require(space.is_scaleout(payload), "the classic crowd needs the scale-out allocator")
        payload, reservation = space.extend_scaleout(payload, REQUESTS)
    a = allocation(payload)
    content, labels = code_for(a["va"])
    require(classic.executable(payload, a["va"]), "the crowd helper page is not executable")
    # b81 art2: a page of the first version takes the SM2 block in place (same page, same address; the crowd's 256
    # bytes and its six sites stay exactly as they are)
    payload, _ = space.install_code(payload, OWNER, content,
                                    previous=_previous_content(a["va"]) if state == "previous" else None)
    image = XbeImage(payload)
    buf = bytearray(payload)
    edits = []
    for name, va, retail in SITES:
        off = image.offset(va, len(retail))
        new = site_bytes(name, labels)
        if state == "previous":
            require(bytes(buf[off:off + len(retail)]) == new, f"crowd site {va:#x} is not the first version's")
            continue
        require(bytes(buf[off:off + len(retail)]) == retail, f"crowd site {va:#x} is not retail")
        buf[off:off + len(retail)] = new
        edits.append(dict(label=name, va=hex(va), before=retail.hex(), after=new.hex()))
    for name, va, retail, new in sm2_site_edits(a["va"]):                   # SM2: the Seamen's kit choice and colours
        off = image.offset(va, len(retail))
        require(bytes(buf[off:off + len(retail)]) == retail, f"SM2 site {va:#x} ({name}) is not retail")
        buf[off:off + len(retail)] = new
        edits.append(dict(label=name, va=hex(va), before=retail.hex(), after=new.hex()))
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(xbe_status(result) == "applied", "classic crowd executable read-back")
    return result, dict(status="applied", owner_va=hex(a["va"]), labels={k: hex(v) for k, v in labels.items()},
                        **({"upgraded_from_previous": True} if state == "previous" else {}),
                        edits=edits, reservation={k: v for k, v in reservation.items() if k != "allocations"},
                        changed_bytes=sum(x != y for x, y in zip(before, result)) + abs(len(result) - len(before)))


# -- the files -------------------------------------------------------------------------------------------------------

def _palette_recolour(decoded, at, warm=False):
    """The 256-entry B,G,R,A palette at ``decoded[at:at+1024]`` recoloured in place."""
    import numpy as np
    bgra = np.frombuffer(bytes(decoded[at:at + 1024]), np.uint8).reshape(1, 256, 4)
    rgba = recolour(bgra[..., [2, 1, 0, 3]], warm=warm)
    decoded[at:at + 1024] = np.ascontiguousarray(rgba[..., [2, 1, 0, 3]]).tobytes()


_LUT = None


def _a1r5g5b5_lut():
    """{16-bit A1R5G5B5 texel: its recoloured texel} for every value (the alpha bit kept)."""
    global _LUT
    if _LUT is None:
        import numpy as np
        v = np.arange(65536, dtype=np.uint32)
        five = lambda x: ((x << 3) | (x >> 2)).astype(np.uint8)  # noqa: E731
        rgba = np.stack([five((v >> 10) & 31), five((v >> 5) & 31), five(v & 31),
                         np.where(v & 0x8000, 255, 0).astype(np.uint8)], axis=1).reshape(1, 65536, 4)
        out = recolour(rgba).reshape(65536, 4).astype(np.uint32)
        back = lambda x: np.minimum(31, (x * 31 + 127) // 255)  # noqa: E731
        _LUT = ((v & 0x8000) | (back(out[:, 0]) << 10) | (back(out[:, 1]) << 5) | back(out[:, 2])).astype(np.uint16)
    return _LUT


def _end_zone(name):
    """The authored piece for ``endzone_<north|south>_<part>``: its third of the classic field's strip."""
    import numpy as np
    from PIL import Image
    _prefix, end, part = name.split("_")
    require(end in ("north", "south") and part in END_ZONE_PARTS, f"{name}: not an end zone texture")
    with Image.open(FIELD_DIR / f"endzone_{end[0].upper()}.png") as image:
        strip = np.asarray(image.convert("RGBA"), np.uint8)
    require(strip.shape == (128, 768, 4), "end-zone art size")
    k = END_ZONE_PARTS.index(part)
    return strip[:, k * 256:(k + 1) * 256]


def mark_mask(retail, box, grow=MARK_GROW):
    """The texels of the mark in ``box`` (x0, y0, x1, y1): its saturated texels, grown by ``grow`` (the dark outline
    and the anti-aliased edge), inside the box grown by ``grow``."""
    import numpy as np
    rgb = retail[..., :3].astype(np.float64) / 255.0
    mx, mn = rgb.max(axis=2), rgb.min(axis=2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-9), 0)
    h, w = sat.shape
    x0, y0, x1, y1 = box
    mask = np.zeros((h, w), bool)
    mask[y0:y1, x0:x1] = sat[y0:y1, x0:x1] > 0.35
    for _ in range(grow):
        m = mask.copy()
        m[1:] |= mask[:-1]
        m[:-1] |= mask[1:]
        m[:, 1:] |= mask[:, :-1]
        m[:, :-1] |= mask[:, 1:]
        mask = m
    limit = np.zeros_like(mask)
    limit[max(0, y0 - grow):min(h, y1 + grow), max(0, x0 - grow):min(w, x1 + grow)] = True
    return mask & limit


def paint_out(retail, recoloured, boxes, grow=MARK_GROW, rounds=1500):
    """``recoloured`` with each box's mark (mark_mask of the RETAIL texels) refilled from the texels around it: the
    mean of the ring around the mark, relaxed to the average of each texel's four neighbours (a harmonic fill, the
    helmet's own shading carried in). Plain colour work: nothing is drawn."""
    import numpy as np
    out = recoloured.astype(np.float64).copy()
    h, w = out.shape[:2]
    for box in boxes:
        mask = mark_mask(retail, box, grow)
        ys, xs = np.nonzero(mask)
        if not len(ys):
            continue
        wy0, wy1 = max(0, ys.min() - 2), min(h, ys.max() + 3)
        wx0, wx1 = max(0, xs.min() - 2), min(w, xs.max() + 3)
        win, m = out[wy0:wy1, wx0:wx1, :3], mask[wy0:wy1, wx0:wx1]
        ring = np.zeros_like(m)
        ring[1:] |= m[:-1]
        ring[:-1] |= m[1:]
        ring[:, 1:] |= m[:, :-1]
        ring[:, :-1] |= m[:, 1:]
        ring &= ~m
        win[m] = win[ring].mean(axis=0)
        inner = m[1:-1, 1:-1]
        for _ in range(rounds):
            avg = (win[:-2, 1:-1] + win[2:, 1:-1] + win[1:-1, :-2] + win[1:-1, 2:]) / 4.0
            win[1:-1, 1:-1][inner] = avg[inner]
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def cloth_mark_mask(retail, box, limit=40):
    """b81 art2: the texels of a small mark on plain cloth inside ``box`` (x0, y0, x1, y1): every texel further than
    ``limit`` (largest channel difference) from the box's median cloth colour, grown by one texel, kept inside the box.
    Unlike ``mark_mask`` it does not take the saturated cloth itself (the teal shirt is as saturated as the logo)."""
    import numpy as np
    rgb = retail[..., :3].astype(np.int64)
    x0, y0, x1, y1 = box
    win = rgb[y0:y1, x0:x1].reshape(-1, 3)
    cloth = np.sort(win, axis=0)[len(win) // 2]                       # per-channel median (integer)
    far = np.zeros(rgb.shape[:2], bool)
    far[y0:y1, x0:x1] = np.abs(rgb[y0:y1, x0:x1] - cloth).max(axis=2) > limit
    grown = far.copy()
    grown[1:] |= far[:-1]
    grown[:-1] |= far[1:]
    grown[:, 1:] |= far[:, :-1]
    grown[:, :-1] |= far[:, 1:]
    inside = np.zeros_like(grown)
    inside[y0:y1, x0:x1] = True
    return grown & inside


def paint_out_tset(decoded, edited, chunk, texture, boxes, rounds=1500):
    """b81 art2: one P8 TSET texture (``texture``: a ``nfl2k5_kit_fixes_2026._tset_textures`` entry) with the marks in
    ``boxes`` refilled from the cloth around them (the harmonic fill of ``paint_out``), on its recoloured palette
    (``edited`` holds it). Level 0 takes the fill; each smaller level takes, for the texels whose footprint holds a
    filled texel, the mean of that footprint. Every texel is the palette colour nearest it (the palette is unchanged);
    every texel outside the marks keeps its index. Returns the new decoded bytes."""
    import numpy as np
    from . import nfl2k5_kit_fixes_2026 as fixes
    planes = fixes.read_planes(decoded, chunk, texture)
    retail = fixes.read_palette(decoded, chunk, texture)[planes[0]].astype(np.uint8)
    palette = fixes.read_palette(edited, chunk, texture)
    recoloured = palette[planes[0]].astype(np.uint8)
    marks = np.zeros(planes[0].shape, bool)
    out = recoloured.astype(np.float64).copy()
    h, w = marks.shape
    for box in boxes:
        m = cloth_mark_mask(retail, box)
        marks |= m
        ys, xs = np.nonzero(m)
        if not len(ys):
            continue
        wy0, wy1 = max(0, ys.min() - 2), min(h, ys.max() + 3)
        wx0, wx1 = max(0, xs.min() - 2), min(w, xs.max() + 3)
        win, mm = out[wy0:wy1, wx0:wx1, :3], m[wy0:wy1, wx0:wx1]
        ring = np.zeros_like(mm)
        ring[1:] |= mm[:-1]
        ring[:-1] |= mm[1:]
        ring[:, 1:] |= mm[:, :-1]
        ring[:, :-1] |= mm[:, 1:]
        ring &= ~mm
        win[mm] = win[ring].mean(axis=0)
        inner = mm[1:-1, 1:-1]
        for _ in range(rounds):
            avg = (win[:-2, 1:-1] + win[2:, 1:-1] + win[1:-1, :-2] + win[1:-1, 2:]) / 4.0
            win[1:-1, 1:-1][inner] = avg[inner]
    filled = np.clip(np.rint(out), 0, 255)
    opaque = palette[:, 3] >= 128

    def nearest(rgb):
        d = ((rgb[:, None, :3] - palette[None, :, :3]) ** 2).sum(axis=2)
        d[:, ~opaque] = 1 << 40
        return d.argmin(axis=1).astype(np.uint8)

    new_planes = [p.copy() for p in planes]
    new_planes[0][marks] = nearest(filled[marks])
    for level in range(1, len(planes)):
        f = 1 << level
        ph, pw = planes[level].shape
        if ph * f > h or pw * f > w:
            break
        foot = marks[:ph * f, :pw * f].reshape(ph, f, pw, f).any(axis=(1, 3))
        mean = filled[:ph * f, :pw * f].reshape(ph, f, pw, f, 4).mean(axis=(1, 3))
        new_planes[level][foot] = nearest(mean[foot])
    return fixes.write_texture(edited, chunk, texture, new_planes)


def _picture(name):
    import numpy as np
    from PIL import Image
    with Image.open(ART_DIR / f"{name}.png") as image:
        return np.asarray(image.convert("RGBA"), np.uint8)


def _texture_span(span, kind, stands):
    """(new span or None for unchanged, what was done) for one TXTR / TSET chunk span of a crowd file."""
    import numpy as np
    from nfl_txtr import decode_chunk, parse_chunks, parse_texture
    from . import nfl2k5_modern_fans as fans
    from . import nfl2k5_kit_fixes_2026 as fixes
    chunk = parse_chunks(span, allow_trailing=True)[0]
    decoded, _ = decode_chunk(span, chunk)
    edited = bytearray(decoded)
    if kind == "TSET":
        if not stands:
            return None, None                         # the cutaways' TSETs are generic clothes, no club colour
        textures = fixes._tset_textures(bytes(decoded))
        painted = []
        for t in textures:
            _palette_recolour(edited, chunk.system_bytes + t["palette"], warm=t["name"] in TSET_WARM)
            if t["name"] in TSET_PAINTED_OUT:
                edited = bytearray(paint_out_tset(bytes(decoded), bytes(edited), chunk, t, TSET_PAINTED_OUT[t["name"]]))
                painted.append(t["name"])
        new, _fit = fans._refit(span, bytes(edited))
        return new, "recolour " + ",".join(t["name"] for t in textures) + (
            "; marks painted out " + ",".join(painted) if painted else "")
    texture = parse_texture(decoded, chunk)
    name = texture.name
    if not stands and name in PAINTED_HEADS:
        # the face paint only: the head atlas keeps its ear, teeth and lips in the top rows, exactly retail
        mm = fans._mm()
        row = dict(width=texture.width, height=texture.height, mip_levels=1, pixel_offset=texture.pixel_offset,
                   palette_offset=texture.palette_offset, mapped_material_names=[name])
        retail = mm.read_p8(decoded, chunk.system_bytes, row)[0]
        rgba = retail.copy()
        rgba[HEAD_FACE_TOP:] = recolour(retail[HEAD_FACE_TOP:])
        for cap in fans.PALETTE_LADDER:
            edited = bytearray(decoded)
            mm.write_p8(edited, chunk.system_bytes, row, rgba, maximum=int(cap))
            try:
                new, _fit = fans._refit(span, bytes(edited))
            except fans.ModernFansError:
                continue
            return new, f"recolour {name} face ({cap} colours)"
        raise ClassicCrowdError(f"classic crowd: {name} does not fit its retail span")
    if not stands and name in PAINTED_OUT:
        # review S1: the user's own helmet texture, recoloured, its marks refilled from the helmet around them
        mm = fans._mm()
        row = dict(width=texture.width, height=texture.height, mip_levels=1, pixel_offset=texture.pixel_offset,
                   palette_offset=texture.palette_offset, mapped_material_names=[name])
        require(texture.format_name == "P8" and texture.mip_levels == 1 and (texture.width, texture.height) == (256, 256),
                f"{name}: not the retail 256x256 one-level P8 texture")
        retail = mm.read_p8(decoded, chunk.system_bytes, row)[0]
        rgba = paint_out(retail, recolour(retail), PAINTED_OUT[name])
        for cap in fans.PALETTE_LADDER:
            edited = bytearray(decoded)
            mm.write_p8(edited, chunk.system_bytes, row, rgba, maximum=int(cap))
            try:
                new, _fit = fans._refit(span, bytes(edited))
            except fans.ModernFansError:
                continue
            return new, f"recolour {name}, marks painted out ({cap} colours)"
        raise ClassicCrowdError(f"classic crowd: {name} does not fit its retail span")
    if not stands and name in (PICTURES + CLEAR + DECALS):
        mm = fans._mm()
        row = dict(width=texture.width, height=texture.height, mip_levels=1, pixel_offset=texture.pixel_offset,
                   palette_offset=texture.palette_offset, mapped_material_names=[name])
        require(texture.format_name == "P8" and texture.mip_levels == 1, f"{name}: not a one-level P8 crowd texture")
        # the 2026 fans art keeps a few retail details (KEEP_RECTS) and lays face paint over the retail head; here those
        # retail pixels are the Dolphins', so they are recoloured first (the fans writer's own compose would keep them)
        retail = recolour(mm.read_p8(decoded, chunk.system_bytes, row)[0])
        if name in CLEAR + DECALS:
            rgba = np.zeros_like(retail)
        else:
            rgba = _picture(name).copy()
            if name.startswith(fans.OVERLAY_PREFIX):
                a = rgba[..., 3:4].astype(np.float64) / 255.0
                rgba[..., :3] = np.clip(np.rint(rgba[..., :3] * a + retail[..., :3] * (1 - a)), 0, 255).astype(np.uint8)
                rgba[..., 3] = retail[..., 3]
            for x0, y0, x1, y1 in fans.KEEP_RECTS.get(name, ()):
                rgba[y0:y1, x0:x1] = retail[y0:y1, x0:x1]
        for cap in fans.PALETTE_LADDER:               # as the 2026 fans art: fewer colours until the retail span holds it
            edited = bytearray(decoded)
            mm.write_p8(edited, chunk.system_bytes, row, rgba, maximum=int(cap))
            try:
                new, _fit = fans._refit(span, bytes(edited))
            except fans.ModernFansError:
                continue
            return new, f"{'picture' if name in PICTURES else 'clear'} {name} ({cap} colours)"
        raise ClassicCrowdError(f"classic crowd: {name} does not fit its retail span")
    if name not in RECOLOURED and not stands:
        return None, None
    if name.startswith("endzone_"):
        if not stands:
            return None, None
        # review M1: the Seamen's own end zone (see FIELD_DIR); the whole mip chain from the authored third
        require(texture.format_name == "P8" and (texture.width, texture.height) == (256, 128),
                f"{name}: not the retail 256x128 P8 end zone")
        mm = fans._mm()
        row = dict(width=texture.width, height=texture.height, mip_levels=texture.mip_levels,
                   pixel_offset=texture.pixel_offset, palette_offset=texture.palette_offset,
                   mapped_material_names=[name])
        piece = np.ascontiguousarray(_end_zone(name))
        for cap in fans.PALETTE_LADDER:
            edited = bytearray(decoded)
            mm.write_p8(edited, chunk.system_bytes, row, piece, maximum=int(cap))
            try:
                new, _fit = fans._refit(span, bytes(edited))
            except fans.ModernFansError:
                continue
            return new, f"end zone {name} ({cap} colours)"
        raise ClassicCrowdError(f"classic crowd: {name} does not fit its retail span")
    if texture.format_name == "P8":
        _palette_recolour(edited, chunk.system_bytes + texture.palette_offset, warm=name in WARM)
    elif texture.format_name == "A1R5G5B5":
        texels = np.frombuffer(bytes(edited[chunk.system_bytes:]), np.uint16)
        edited[chunk.system_bytes:] = _a1r5g5b5_lut()[texels].tobytes()
    else:
        return None, None
    if bytes(edited) == bytes(decoded):
        return None, None
    new, _fit = fans._refit(span, bytes(edited))
    return new, f"recolour {name}"


def compose_file(data, stands):
    """A Dolphins crowd file (retail bytes) made the Seamen's: (bytes, [what was done per chunk])."""
    from nfl_txtr import parse_chunks
    out = bytearray(data)
    done = []
    for c in parse_chunks(data, allow_trailing=True):
        if c.kind not in ("TXTR", "TSET"):
            continue
        span = data[c.offset:c.end_offset]
        new, what = _texture_span(span, c.kind, stands)
        if new is None:
            continue
        require(len(new) == len(span), "a refit changed its span size")
        out[c.offset:c.end_offset] = new
        done.append(what)
    return bytes(out), done


_MEMO = {}


def compose_files(source_get):
    """[(new file name, bytes)] and {name: receipt} from ``source_get(name)`` (the user's retail disc). A build checks
    its install more than once; the same retail bytes are composed once per process."""
    sources = []
    for name, src in FILES:
        data = source_get(src)
        require(data is not None and len(data) > 0, f"{src} is not on the disc")
        sources.append((name, src, data))
    key = tuple(sha((ART_DIR / f"{p}.png").read_bytes()) for p in PICTURES) + tuple(sha(d) for _n, _s, d in sources)
    if key not in _MEMO:
        files, receipts = [], {}
        for name, src, data in sources:
            made, done = compose_file(data, stands=not src.startswith(("cg", "ns", "tg", "ch", "ih")))
            files.append((name, made))
            receipts[name] = dict(source=src, sha256=sha(made), changed=done)
        _MEMO[key] = (files, receipts)
    files, receipts = _MEMO[key]
    return list(files), dict(receipts)


# -- the disc: its own build step after the classic teams -------------------------------------------------------------

def _files(source):
    from . import nfl2k5_historic_styles as hs
    with hs.Source(source) as src:
        return compose_files(src.get)


def appended(files):
    """What the step appends to the archive: the fourteen files in ``FILES`` order, then ``FILLER`` (one sector of zero
    bytes), so the last file always ends on a sector whatever the fourteen sizes are."""
    files = list(files)
    require([name for name, _data in files] == [name for name, _src in FILES], "classic crowd: not the fourteen files")
    return files + [(FILLER, bytes(SECTOR))]


def _present(path, files):
    """{name: True when the disc holds exactly these bytes, False when it holds other bytes}; absent names left out."""
    from . import nfl2k5_historic_styles as hs
    from . import nfl2k5_music_archive as archive
    out = {}
    with archive.Disc(Path(path), descriptors=()) as disc:
        target = hs.Target(disc)
        for name, raw in files:
            if target.has(name):
                out[name] = target.get(name) == raw
    return out


def image_status(path, source):
    """'retail' (no redirect, none of the fourteen files nor their filler), 'applied' (the redirect, the fourteen files,
    each the compile of the user's own retail Dolphins crowd files, and the filler after them), else 'foreign'. Needs
    the classic teams applied first."""
    from . import nfl2k5_classic_teams as classic
    from . import nfl2k5_espn25_rosters as e
    try:
        payload = e.read_xbe(path)
        state = xbe_status(payload)
        wanted = appended(_files(source)[0])
        present = _present(path, wanted)
    except (ValueError, OSError, KeyError, IndexError, struct.error):
        return "foreign"
    if state == "retail" and not present:
        return "retail" if classic.xbe_status(payload) == "applied" else "foreign"
    if state == "applied" and len(present) == len(wanted) and all(present.values()):
        return "applied"
    return "foreign"


def _growing_writer_takes(before, after):
    """Refuse, before any disc write, an executable the Studio's writer (nfl2k5_depth_chart_storage.write_image_xbe)
    would refuse afterwards: it takes a recognised grown executable, of the same length or longer, in place of a
    retail or recognised grown one."""
    from . import nfl2k5_depth_chart_storage as storage
    from . import nfl2k5_xbe_space as space
    require(storage.recognized_grown_xbe(after), "classic crowd: the executable with the redirect is not a recognised one")
    require(len(before) in (storage.RETAIL_FILE_SIZE, storage.FILE_SIZE, *space.accepted_file_sizes())
            and (storage.recognized_grown_xbe(before)
                 or (len(before) == storage.RETAIL_FILE_SIZE and storage.state(before) == "retail")),
            "classic crowd: the copy's executable cannot be replaced")


def _write_xbe(path, before, after):
    """The executable with the redirect onto the copy, by the Studio's writer for built executables: the same length is
    written in place, a longer one (the helper page lies past the image's last page) is appended whole at the image end
    and its directory node switched; either is read back, synced and rolled back on any failure. The copy is opened by
    descriptor only, so the build's optional-step journal sees every write and can leave the step out."""
    from . import nfl2k5_depth_chart_storage as storage
    descriptor = os.open(path, os.O_RDWR | getattr(os, "O_BINARY", 0))
    try:
        written = storage.write_image_xbe(descriptor, after)
    finally:
        os.close(descriptor)
    return dict(writer="write_image_xbe", grown_bytes=len(after) - len(before), **written)


def apply_to_image(path, source):
    """The Seamen's own crowd on a disc whose classic teams are applied: the fourteen files and their filler appended to
    the archive, then the redirect in the executable (its fixed page, the six sites), written by descriptor. Replay is
    a no-op."""
    from . import nfl2k5_classic_teams as classic
    from . import nfl2k5_espn25_rosters as e
    from . import nfl2k5_historic_styles as hs
    state = image_status(path, source)
    if state == "applied":
        return dict(status="already_applied")
    require(state == "retail", f"classic crowd: the disc is {state}")
    payload = e.read_xbe(path)
    require(classic.own_name_identity(classic.Data.load()) == IDENTITY,
            "classic crowd: the Seamen's identity is not the one the redirect names")
    patched, xbe_receipt = apply_xbe(payload)                   # computed before any disc write
    _growing_writer_takes(payload, patched)                     # refused here, not after the archive is rewritten
    files, receipts = _files(source)
    archive_receipt = hs.rewrite_archive(path, {}, appended(files))
    xbe_receipt["write"] = _write_xbe(path, payload, patched)
    require(image_status(path, source) == "applied", "classic crowd: the disc does not read back as applied")
    return dict(status="applied", experimental=True, runtime_witnessed=False, xbe=xbe_receipt, files=receipts,
                filler=FILLER, **archive_receipt)
