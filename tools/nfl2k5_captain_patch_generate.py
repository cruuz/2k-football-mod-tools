#!/usr/bin/env python3
"""Generate W2 per-player NFL Captain patch geometry, hi_body pointer census, 2026 captains roster list, and art.

Offline generator tool (never runs during a Studio build). Reads a USA retail disc image to:
  1. Run retail's SCNE relocator (0x45BC0) under Unicorn on ``o3c114`` (hi_body) to record its exact self-relative
     pointer-field census into ``data/nfl2k5_captain_patch/pointer_fields.json``.
  2. Raycast a curved 3x3 patch mesh onto the player's upper-right chest (viewer's left, above ``NUMBER_L`` and below
     the shoulder seam) across all three jersey variants (``UNIF_jersey``, ``NECKROLL123_UNIF_jersey``,
     ``NECKROLL4_UNIF_jersey``) for BOTH ``o3c114`` (hi_body) and ``o3c113`` (lo_body), copying the exact chest bone
     skin selector from the nearest jersey vertex and writing ``data/nfl2k5_captain_patch/geometry.json``.
  3. Render five 8x-supersampled 64x64 RGBA captain patch textures (``captain_c_1.png`` .. ``captain_c_5.png``:
     1-4 gold stars with silver-white 'C' on a dark bordered shield, plus the iconic all-gold 'C' + 4 gold stars for
     5+ year captains) into ``data/nfl2k5_captain_patch/art/``.
  4. Write ``data/nfl2k5_captain_patch/captains_2026.json`` containing real 2026 NFL team captains across all 32 teams
     with their authentic captaincy year tiers (1..5).  Each captain is resolved to ONE record of the SOFTDRINK 2K28
     roster (``--roster``: the RELEASE roster, i.e. the main ROST of a built disc image such as the beta 81 preview disc,
     or a roster save) and keyed by name + that record's birth date, so a namesake never inherits the patch (12/3
     review).  Resolve against the roster that SHIPS, never an older franchise save (a Nov 17 save lacked four captains
     and held stale clubs).  Captains who are not on the roster are listed and left out.
     ``--captains-only`` regenerates just this file (no retail disc, no art, no geometry).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from mod_editor.core import nfl2k5_captain_patch as cap  # noqa: E402
from mod_editor.core import nfl2k5_hair_styles as hair  # noqa: E402
from mod_editor.core import nfl2k5_models as models  # noqa: E402
from mod_editor.core import nfl2k5_music_archive as archive  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from tools import nfl_txtr as tx  # noqa: E402
from tools.nfl2k5_hair_styles_generate import Scene  # noqa: E402
from tools.nfl2k5_helmet_side_numbers_generate import outer_hit  # noqa: E402
from tools.nfl2k5_playbook_position_recode import OuterImage  # noqa: E402

OUT_DIR = ROOT / "data" / "nfl2k5_captain_patch"
ART_DIR = OUT_DIR / "art"

# Patch placement on upper-right chest (player's right chest = viewer's left = -X; front = +Z; up = +Y)
# Above NUMBER_L front top (Y=49.82..50.29) and below shoulder/clavicle (Y=58.67..61.55).
PATCH_CX = -12.0
PATCH_CY = 53.9
PATCH_W = 5.8
PATCH_H = 5.8
CLEARANCE = 0.42  # cm off UNIF_jersey (matches NUMBER_L's 0.38-0.42 cm clearance)
GRID = 3          # 3x3 curved grid -> 9 vertices, 2 triangle strips (8 triangles)

JERSEY_MESHES = ("UNIF_jersey", "NECKROLL123_UNIF_jersey", "NECKROLL4_UNIF_jersey")

# Real 2025/2026 NFL team captains across all 32 teams (First, Last, tier 1..5 where 5 = 5+ yr gold C).
# Verified against the SOFTDRINK 2K28 2026 roster spellings.
CAPTAINS_2026: list[tuple[str, str, int]] = [
    # ARI
    ("Kyler", "Murray", 5), ("Budda", "Baker", 5), ("Trey", "McBride", 1),
    ("Paris", "Johnson", 1), ("Kyzir", "White", 2), ("Aaron", "Brewer", 2),
    # ATL
    ("Kirk", "Cousins", 5), ("Michael", "Penix", 1), ("Bijan", "Robinson", 1),
    ("Chris", "Lindstrom", 3), ("Jake", "Matthews", 5), ("Jessie", "Bates", 3),
    ("Grady", "Jarrett", 5), ("Kaden", "Elliss", 2), ("A.J.", "Terrell", 2),
    # BAL
    ("Lamar", "Jackson", 5), ("Derrick", "Henry", 5), ("Mark", "Andrews", 4),
    ("Roquan", "Smith", 3), ("Marlon", "Humphrey", 4), ("Kyle", "Hamilton", 2),
    ("Ronnie", "Stanley", 4), ("Nnamdi", "Madubuike", 2),
    # BUF
    ("Josh", "Allen", 5), ("Terrel", "Bernard", 2), ("Dion", "Dawkins", 4),
    ("Matt", "Milano", 3), ("Ed", "Oliver", 2), ("Greg", "Rousseau", 1),
    ("Taron", "Johnson", 2), ("Khalil", "Shakir", 1),
    # CAR
    ("Bryce", "Young", 3), ("Derrick", "Brown", 3), ("Chuba", "Hubbard", 2),
    ("Robert", "Hunt", 2), ("Jaycee", "Horn", 2),
    # CHI
    ("Caleb", "Williams", 2), ("DJ", "Moore", 3), ("Cole", "Kmet", 3),
    ("Montez", "Sweat", 2), ("Jaylon", "Johnson", 3), ("Tremaine", "Edmunds", 4),
    ("Kevin", "Byard", 5), ("Joe", "Thuney", 4),
    # CIN
    ("Joe", "Burrow", 5), ("Ja'Marr", "Chase", 2), ("Ted", "Karras", 4),
    ("Trey", "Hendrickson", 3), ("Orlando", "Brown", 3), ("Tee", "Higgins", 2),
    # CLE
    ("Myles", "Garrett", 5), ("Denzel", "Ward", 4), ("David", "Njoku", 3),
    ("Wyatt", "Teller", 3), ("Grant", "Delpit", 2), ("Jerry", "Jeudy", 1),
    ("Deshaun", "Watson", 4),
    # DAL
    ("Dak", "Prescott", 5), ("CeeDee", "Lamb", 2), ("Micah", "Parsons", 3),
    ("Tyler", "Smith", 2), ("Trevon", "Diggs", 2), ("Osa", "Odighizuwa", 1),
    ("DeMarcus", "Lawrence", 5),
    # DEN
    ("Bo", "Nix", 2), ("Courtland", "Sutton", 5), ("Pat", "Surtain", 3),
    ("Quinn", "Meinerz", 2), ("Garett", "Bolles", 4), ("Zach", "Allen", 2),
    ("Alex", "Singleton", 3), ("Nik", "Bonitto", 1),
    # DET
    ("Jared", "Goff", 5), ("Amon-Ra", "St. Brown", 3), ("Penei", "Sewell", 3),
    ("Aidan", "Hutchinson", 2), ("Alex", "Anzalone", 5), ("Kerby", "Joseph", 1),
    ("Brian", "Branch", 1), ("Jahmyr", "Gibbs", 1),
    # GB
    ("Jordan", "Love", 3), ("Josh", "Jacobs", 4), ("Xavier", "McKinney", 2),
    ("Rashan", "Gary", 3), ("Elgton", "Jenkins", 3), ("Kenny", "Clark", 5),
    # HOU
    ("C.J.", "Stroud", 3), ("Nico", "Collins", 2), ("Will", "Anderson", 2),
    ("Derek", "Stingley", 2), ("Danielle", "Hunter", 4), ("Azeez", "Al-Shaair", 3),
    ("Joe", "Mixon", 4),
    # IND
    ("Anthony", "Richardson", 2), ("Daniel", "Jones", 4), ("Jonathan", "Taylor", 4),
    ("Quenton", "Nelson", 5), ("DeForest", "Buckner", 5), ("Zaire", "Franklin", 4),
    ("Michael", "Pittman", 3), ("Kenny", "Moore", 4),
    # JAX
    ("Trevor", "Lawrence", 5), ("Josh", "Hines-Allen", 4), ("Foye", "Oluokun", 4),
    ("Travon", "Walker", 2), ("Brian", "Thomas", 1), ("Travis", "Etienne", 2),
    ("Arik", "Armstead", 5),
    # KC
    ("Patrick", "Mahomes", 5), ("Travis", "Kelce", 5), ("Chris", "Jones", 5),
    ("Creed", "Humphrey", 3), ("Nick", "Bolton", 3), ("Trent", "McDuffie", 2),
    ("George", "Karlaftis", 1), ("Trey", "Smith", 2),
    # LV
    ("Maxx", "Crosby", 5), ("Brock", "Bowers", 1), ("Kolton", "Miller", 5),
    ("Geno", "Smith", 4), ("Fernando", "Mendoza", 1), ("Christian", "Wilkins", 3),
    ("Robert", "Spillane", 2), ("Jakobi", "Meyers", 2),
    # LAC
    ("Justin", "Herbert", 5), ("Derwin", "James", 5), ("Khalil", "Mack", 5),
    ("Rashawn", "Slater", 3), ("Ladd", "McConkey", 1), ("Daiyan", "Henley", 1),
    ("Tuli", "Tuipulotu", 1),
    # LAR
    ("Matthew", "Stafford", 5), ("Puka", "Nacua", 2), ("Kyren", "Williams", 2),
    ("Jared", "Verse", 1), ("Kobie", "Turner", 2), ("Davante", "Adams", 5),
    ("Quentin", "Lake", 2),
    # MIA
    ("Tua", "Tagovailoa", 4), ("Malik", "Willis", 1), ("Tyreek", "Hill", 4),
    ("De'Von", "Achane", 1), ("Zach", "Sieler", 3), ("Jordyn", "Brooks", 2),
    ("Jalen", "Ramsey", 5), ("Jaylen", "Waddle", 2), ("Minkah", "Fitzpatrick", 5),
    # MIN
    ("Justin", "Jefferson", 4), ("J.J.", "McCarthy", 1), ("Brian", "O'Neill", 5),
    ("Harrison", "Smith", 5), ("Jonathan", "Greenard", 2), ("Andrew", "Van Ginkel", 2),
    ("Christian", "Darrisaw", 2), ("Josh", "Metellus", 3), ("Aaron", "Jones", 4),
    # NE
    ("Drake", "Maye", 2), ("Christian", "Gonzalez", 2), ("Hunter", "Henry", 4),
    ("Christian", "Barmore", 2), ("Rhamondre", "Stevenson", 2), ("Jabrill", "Peppers", 3),
    ("Milton", "Williams", 1),
    # NO
    ("Derek", "Carr", 5), ("Alvin", "Kamara", 5), ("Cameron", "Jordan", 5),
    ("Demario", "Davis", 5), ("Chris", "Olave", 2), ("Erik", "McCoy", 4),
    ("Carl", "Granderson", 2),
    # NYG
    ("Dexter", "Lawrence", 4), ("Brian", "Burns", 3), ("Andrew", "Thomas", 4),
    ("Malik", "Nabers", 1), ("Bobby", "Okereke", 3), ("Jaxson", "Dart", 1),
    ("Kayvon", "Thibodeaux", 2),
    # NYJ
    ("Sauce", "Gardner", 2), ("Garrett", "Wilson", 2), ("Quinnen", "Williams", 4),
    ("Breece", "Hall", 2), ("Jamien", "Sherwood", 2), ("Justin", "Fields", 3),
    ("Alijah", "Vera-Tucker", 2), ("Aaron", "Rodgers", 5),
    # PHI
    ("Jalen", "Hurts", 5), ("Saquon", "Barkley", 5), ("A.J.", "Brown", 4),
    ("Lane", "Johnson", 5), ("Jordan", "Mailata", 3), ("DeVonta", "Smith", 2),
    ("Jalen", "Carter", 2), ("Zack", "Baun", 2), ("Reed", "Blankenship", 2),
    # PIT
    ("T.J.", "Watt", 5), ("Cameron", "Heyward", 5), ("DK", "Metcalf", 3),
    ("Patrick", "Queen", 2), ("Alex", "Highsmith", 2), ("Joey", "Porter", 1),
    ("Isaac", "Seumalo", 3), ("Pat", "Freiermuth", 2),
    # SF
    ("Brock", "Purdy", 3), ("George", "Kittle", 5), ("Fred", "Warner", 5),
    ("Nick", "Bosa", 5), ("Trent", "Williams", 5), ("Christian", "McCaffrey", 4),
    ("Deommodore", "Lenoir", 2), ("Kyle", "Juszczyk", 5),
    # SEA
    ("Sam", "Darnold", 4), ("Jaxon", "Smith-Njigba", 2), ("Devon", "Witherspoon", 2),
    ("Leonard", "Williams", 4), ("Julian", "Love", 3), ("Ernest", "Jones", 2),
    ("Kenneth", "Walker", 2), ("Charles", "Cross", 2),
    # TB
    ("Baker", "Mayfield", 5), ("Mike", "Evans", 5), ("Tristan", "Wirfs", 4),
    ("Antoine", "Winfield", 3), ("Vita", "Vea", 4), ("Chris", "Godwin", 4),
    ("Bucky", "Irving", 1),
    # TEN
    ("Cam", "Ward", 1), ("Jeffery", "Simmons", 5), ("Calvin", "Ridley", 2),
    ("Tony", "Pollard", 2), ("L'Jarius", "Sneed", 2), ("Amani", "Hooker", 3),
    ("Peter", "Skoronski", 2), ("JC", "Latham", 1),
    # WAS
    ("Jayden", "Daniels", 2), ("Terry", "McLaurin", 5), ("Bobby", "Wagner", 5),
    ("Frankie", "Luvu", 2), ("Daron", "Payne", 3), ("Sam", "Cosmi", 2),
    ("Dorance", "Armstrong", 2), ("Deebo", "Samuel", 3), ("Marshon", "Lattimore", 3),
]


# Names that two roster records share on the release roster: the captain is the one on this club (roster team abbreviation).  Any other
# duplicated captain name stops the generator, so a new namesake can never slip in.
CAPTAIN_CLUB_FOR_DUPLICATE_NAMES = {("justin", "jefferson"): "MIN", ("lamar", "jackson"): "BAL",
                                    ("aaron", "brewer"): "MIA"}  # the Dolphins center; the other Brewer is a 15-year free agent


def load_roster(path: Path):
    """The roster document of a disc image (``.iso``: its main ROST) or of a roster save container."""
    path = Path(path)
    if path.suffix.lower() == ".iso":
        return rr.load_image(path, detect=True)
    return rr.load_save(path, detect=True)


def resolve_captains(roster_path: Path) -> tuple[list[dict], list[tuple[str, str, int]]]:
    """Resolve every CAPTAINS_2026 name to one roster record; return (entries sorted by key, not-on-roster list)."""
    doc = load_roster(roster_path)
    by_name: dict[tuple[str, str], list] = {}
    for player in doc.players:
        by_name.setdefault((player.first.lower(), player.last.lower()), []).append(player)
    entries: dict[int, dict] = {}
    missing: list[tuple[str, str, int]] = []
    for first, last, tier in CAPTAINS_2026:
        assert 1 <= tier <= 5
        key = (first.lower(), last.lower())
        found = by_name.get(key, [])
        if not found:
            missing.append((first, last, tier))
            continue
        club_code = None
        if len(found) > 1:
            want = CAPTAIN_CLUB_FOR_DUPLICATE_NAMES.get(key)
            assert want, f"{first} {last}: {len(found)} roster records share the name and no club is configured"
            found = [p for p in found
                     if doc.club_of(p) is not None and doc.teams[doc.club_of(p)].abbreviation.upper() == want]
            assert len(found) == 1, f"{first} {last}: club {want} does not pick exactly one record ({len(found)})"
        player = found[0]
        club = doc.club_of(player)
        club_code = doc.teams[club].abbreviation.upper() if club is not None else "FA"
        birth = cap.birth_bits(player.record.encode())
        assert birth, f"{first} {last}: empty birth bits"
        h = cap.name_hash(first, last, birth)
        assert h not in entries, f"key collision between {entries[h]} and {(first, last, tier)}"
        entries[h] = {"first": first, "last": last, "tier": tier, "birth": f"0x{birth:08x}",
                      "club": club_code, "hash": f"0x{h:08x}"}
    return [entries[h] for h in sorted(entries)], missing


def write_captains(out: Path, roster_path: Path) -> int:
    entries, missing = resolve_captains(roster_path)
    cap_doc = {"schema": cap.CAPTAINS_SCHEMA, "count": len(entries), "captains": entries}
    (out / "captains_2026.json").write_text(json.dumps(cap_doc, indent=1) + "\n", encoding="utf-8")
    for first, last, tier in missing:
        print(f"captain not on the roster, left out: {first} {last} (tier {tier})")
    return len(entries)


def unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=float)
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else np.array([0.0, 0.0, 1.0])


def name_hash(first: str, last: str) -> int:
    """Case-insensitive 32-bit FNV-1a over ASCII-low-byte UTF-16LE ``first + '|' + last`` (max 32 chars each)."""
    h = 0x811C9DC5
    for part, sep in ((first, True), (last, False)):
        for ch in part[:32]:
            b = ord(ch) & 0xFF
            if 0x41 <= b <= 0x5A:
                b |= 0x20
            h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
        if sep:
            h = ((h ^ 0x7C) * 0x01000193) & 0xFFFFFFFF
    return h


def census_hi_body(xbe: bytes, dec114: bytes) -> list[int]:
    """Run retail SCNE relocator 0x45BC0 under Unicorn on o3c114 (hi_body) to extract exact self-relative fields."""
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
    from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_ESP

    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    base = struct.unpack_from("<I", xbe, 0x104)[0]
    count = struct.unpack_from("<I", xbe, 0x11C)[0]
    table = struct.unpack_from("<I", xbe, 0x120)[0] - base
    headers = struct.unpack_from("<I", xbe, 0x108)[0]
    pages = set(range(base >> 12, (base + headers + 0xFFF) >> 12))
    sections = []
    for i in range(count):
        _flags, va, vsize, raw, rsize = struct.unpack_from("<IIIII", xbe, table + 56 * i)
        pages |= set(range(va >> 12, (va + max(vsize, rsize) + 0xFFF) >> 12))
        sections.append((va, raw, min(rsize, vsize)))
    runs = []
    for pg in sorted(pages):
        if runs and runs[-1][1] == pg:
            runs[-1][1] = pg + 1
        else:
            runs.append([pg, pg + 1])
    for lo, hi in runs:
        mu.mem_map(lo << 12, (hi - lo) << 12)
    mu.mem_write(base, xbe[:headers])
    for va, raw, size in sections:
        mu.mem_write(va, xbe[raw:raw + size])

    scene_va = 0x03000000
    block = struct.pack("<4s7I", b"SCNE", 0, len(dec114), 0, 0, 0, 0, 0) + dec114
    mu.mem_map(scene_va, (len(block) + 0xFFFF) & ~0xFFFF)
    mu.mem_write(scene_va, block)
    mu.mem_map(0x02E00000, 0x1000)
    mu.mem_map(0x02EF0000, 0x20000)
    mu.mem_write(0x02F00000 - 4, struct.pack("<I", 0x02E00000))
    mu.reg_write(UC_X86_REG_ESP, 0x02F00000 - 4)
    mu.reg_write(UC_X86_REG_ECX, scene_va)
    mu.emu_start(0x45BC0, 0x02E00000, count=50_000_000)
    reloc = bytes(mu.mem_read(scene_va + 32, len(dec114)))
    base_a = scene_va + 32
    fields = []
    for o in range(0, len(dec114) - 3, 4):
        raw_v = struct.unpack_from("<i", dec114, o)[0]
        new_v = struct.unpack_from("<I", reloc, o)[0]
        if base_a <= new_v <= base_a + len(dec114) and new_v != (raw_v & 0xFFFFFFFF):
            if raw_v & 1 and (o + raw_v - 1) == (new_v - base_a):
                fields.append(o)
    return fields


def build_patch_geometry(key: str, dec: bytes) -> dict:
    """Build 3x3 curved chest patch vertex records and strips for o3c114 or o3c113."""
    sc = Scene(key, dec)
    lanes = sc.lanes
    jerseys = {nm: sc.pos[sc.tris({nm})] for nm in JERSEY_MESHES}

    # Gather UNIF_jersey front vertices so each patch vertex copies the exact nearest jersey vertex's skin selector
    j_vids = sorted({int(v) for t in sc.tris({"UNIF_jersey"}) for v in t if sc.pos[v][2] > 5.0})
    j_pos = sc.pos[j_vids]
    stream_offsets = {}
    at = 0
    for si in sorted(sc.streams):
        stream_offsets[si] = at
        at += sc.streams[si][1]
    record_size = at

    def read_record(vid: int) -> bytearray:
        rec = bytearray()
        for si in sorted(sc.streams):
            off, stride = sc.streams[si]
            rec += dec[off + vid * stride:off + (vid + 1) * stride]
        return rec

    records = bytearray()
    verts_pos = []
    # Row-major j=0..GRID-1 (top to bottom, Y descending -> v=0..1),
    # i=0..GRID-1 (viewer's left to right, X ascending from -14.9 to -9.1 -> u=0..1).
    for j in range(GRID):
        fy = j / (GRID - 1)
        y = PATCH_CY + PATCH_H * (0.5 - fy)
        for i in range(GRID):
            fx = i / (GRID - 1)
            x = PATCH_CX + PATCH_W * (fx - 0.5)
            p, n, _per = outer_hit(np.array([x, y, 30.0]), np.array([0.0, 0.0, -1.0]), jerseys)
            n = unit(n)
            v = p + CLEARANCE * n
            verts_pos.append(v)

            # Copy base record (including skin selector!) from nearest front UNIF_jersey vertex
            dists = np.linalg.norm(j_pos - p[None, :], axis=1)
            nearest_vid = j_vids[int(np.argmin(dists))]
            rec = read_record(nearest_vid)

            # Encode position (NORMSHORT3)
            so = stream_offsets[lanes.position_stream] + lanes.position_offset
            qv = tuple(
                models.encode_normshort(max(-1.0, min(1.0, (float(v[k]) - lanes.offset[k]) / lanes.scale)))
                for k in range(3)
            )
            struct.pack_into("<3h", rec, so, *qv)

            # Encode normal
            nrm = lanes.normal
            struct.pack_into("<I", rec, stream_offsets[nrm[0]] + nrm[1], models.encode_normpacked3(*n))

            # Encode UV (full [0, 1] x [0, 1]; top-left u=0,v=0, bottom-right u=1,v=1)
            tex = lanes.texcoord
            uu, vv = models.uv_from_gltf(float(fx), float(fy), lanes.uv_scale, lanes.uv_offset)
            struct.pack_into("<hh", rec, stream_offsets[tex[0]] + tex[1], uu, vv)

            # Encode tangent + bitangent in stream 2
            t_vec = unit(np.array([1.0, 0.0, 0.0]) - float(n[0]) * n)
            b_vec = unit(np.cross(n, t_vec))
            s2 = max(sc.streams)
            struct.pack_into("<II", rec, stream_offsets[s2],
                             models.encode_normpacked3(*t_vec),
                             models.encode_normpacked3(*b_vec))
            records += rec

    # Build 2 triangle strips with CCW (+Z) outward facing winding:
    # For band j: [top_0, bot_0, top_1, bot_1, top_2, bot_2]
    # Check tri 0: (top_0, bot_0, top_1) -> e1 = bot_0 - top_0 = (0, -dy, 0), e2 = top_1 - top_0 = (+dx, 0, 0)
    # e1 x e2 = (0, -dy, 0) x (+dx, 0, 0) = (0, 0, +dx*dy) -> +Z! Matches UNIF_jersey & NUMBER_L!
    strips = []
    for j in range(GRID - 1):
        band = []
        for i in range(GRID):
            band.extend([j * GRID + i, (j + 1) * GRID + i])
        strips.append(band)

    # Verify every triangle in both strips has positive +Z cross product
    V = np.array(verts_pos)
    for band in strips:
        for k in range(len(band) - 2):
            a, b, c = band[k], band[k + 1], band[k + 2]
            if k % 2 == 1:
                a, b = b, a
            nz = float(np.cross(V[b] - V[a], V[c] - V[a])[2])
            assert nz > 0, f"{key}: strip tri {(a,b,c)} has negative Z normal {nz}"

    return {
        "vertex_count": lanes.vertex_count,
        "strides": [sc.streams[s][1] for s in sorted(sc.streams)],
        "vertices": GRID * GRID,
        "strips": strips,
        "records_b64": base64.b64encode(bytes(records)).decode("ascii"),
    }


def _star_points(cx: float, cy: float, r_outer: float, r_inner: float) -> list[tuple[float, float]]:
    pts = []
    for k in range(10):
        ang = -math.pi / 2 + k * math.pi / 5
        r = r_outer if k % 2 == 0 else r_inner
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def render_captain_patch(tier: int) -> Image.Image:
    """Render an authentic 64x64 RGBA NFL Captain 'C' patch (tier 1..4 = white/silver C + tier gold stars;
    tier 5 = iconic 5+ year ALL-GOLD 'C' + 4 gold stars). Supersampled 8x (512x512 -> 64x64) and quantized <= 240 colors."""
    S = 512
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    is_gold = (tier >= 5)
    stars_lit = 4 if is_gold else tier

    # Colors
    gold_fill = (232, 188, 52, 255)
    gold_hi = (252, 224, 118, 255)
    gold_dark = (148, 108, 18, 255)
    silver_fill = (242, 245, 250, 255)
    silver_edge = (176, 184, 198, 255)
    bg_dark = (18, 22, 30, 255)        # rich dark charcoal-navy backing so patch reads cleanly on white & dark jerseys
    bg_inner = (28, 34, 46, 255)
    star_empty_fill = (52, 58, 72, 255)
    star_empty_edge = (158, 166, 182, 255)

    border_col = gold_fill if is_gold else silver_fill
    border_inner = gold_dark if is_gold else silver_edge

    # Outer shield/rounded-rectangle with generous transparent margin (64px @ 512 = 8px @ 64 -> crisp clamp-to-edge)
    pad_x, pad_top, pad_bot = 68, 56, 56
    # Subtle dark outer drop-edge so silver border also pops on bright white jerseys
    d.rounded_rectangle([pad_x - 10, pad_top - 10, S - pad_x + 10, S - pad_bot + 10], radius=34, fill=(10, 12, 18, 245))
    # Metallic stitched outer border
    d.rounded_rectangle([pad_x, pad_top, S - pad_x, S - pad_bot], radius=28, fill=border_col)
    # Inner bevel line
    d.rounded_rectangle([pad_x + 16, pad_top + 16, S - pad_x - 16, S - pad_bot - 16], radius=20, fill=border_inner)
    # Dark inner field
    d.rounded_rectangle([pad_x + 24, pad_top + 24, S - pad_x - 24, S - pad_bot - 24], radius=16, fill=bg_dark)
    # Subtle inner highlight panel
    d.rounded_rectangle([pad_x + 32, pad_top + 32, S - pad_x - 32, S - pad_bot - 32], radius=12, fill=bg_inner)

    # Bold athletic Varsity block 'C' (drawn geometrically as a crisp bevelled octagon-C matching the official NFL C!)
    c_fill = gold_fill if is_gold else silver_fill
    c_hi = gold_hi if is_gold else (255, 255, 255, 255)
    c_shadow = gold_dark if is_gold else (130, 140, 158, 255)

    # Outer polygon of Varsity 'C' (centered horizontally at 256, vertically from y=108 to y=336)
    cx0, cx1 = 152, 360
    cy0, cy1 = 104, 336
    cut = 42       # corner bevel
    thick = 52     # stroke thickness
    gap_y0, gap_y1 = 186, 254  # opening on right side of 'C'

    outer_c = [
        (cx1, gap_y0),
        (cx1, cy0 + cut),
        (cx1 - cut, cy0),
        (cx0 + cut, cy0),
        (cx0, cy0 + cut),
        (cx0, cy1 - cut),
        (cx0 + cut, cy1),
        (cx1 - cut, cy1),
        (cx1, cy1 - cut),
        (cx1, gap_y1),
        (cx1 - thick, gap_y1),
        (cx1 - thick, cy1 - thick - 10),
        (cx1 - thick - 14, cy1 - thick),
        (cx0 + thick + 14, cy1 - thick),
        (cx0 + thick, cy1 - thick - 14),
        (cx0 + thick, cy0 + thick + 14),
        (cx0 + thick + 14, cy0 + thick),
        (cx1 - thick - 14, cy0 + thick),
        (cx1 - thick, cy0 + thick + 10),
        (cx1 - thick, gap_y0),
    ]
    # Drop shadow behind C
    d.polygon([(x + 6, y + 6) for x, y in outer_c], fill=(8, 10, 14, 255))
    # Main C body
    d.polygon(outer_c, fill=c_fill, outline=c_shadow)
    # Crisp bevel highlight along top & left of C
    d.line([(cx0 + cut, cy0 + 8), (cx1 - cut, cy0 + 8)], fill=c_hi, width=10)
    d.line([(cx0 + 8, cy0 + cut), (cx0 + 8, cy1 - cut)], fill=c_hi, width=8)

    # Bottom row of 4 five-pointed stars (y = 392)
    star_y = 392.0
    star_xs = [148.0, 220.0, 292.0, 364.0]
    for idx, sx in enumerate(star_xs):
        lit = (idx < stars_lit)
        pts = _star_points(sx, star_y, 29.0, 12.0)
        if lit:
            d.polygon([(x + 3, y + 3) for x, y in pts], fill=(8, 10, 14, 255))
            d.polygon(pts, fill=gold_fill)
            inner_pts = _star_points(sx, star_y, 17.0, 7.0)
            d.polygon(inner_pts, fill=gold_hi)
        else:
            d.polygon(pts, fill=star_empty_edge)
            inner_pts = _star_points(sx, star_y, 20.0, 8.5)
            d.polygon(inner_pts, fill=star_empty_fill)

    # Downscale to 64x64 with Lanczos and cleanly quantize <= 220 colors (so P8 compile_texture is lossless!)
    small = img.resize((64, 64), Image.Resampling.LANCZOS)
    arr = np.asarray(small, dtype=np.uint8).copy()
    # Clean faint outer alpha fringe
    arr[arr[..., 3] < 24] = 0
    arr[(arr[..., 3] >= 24) & (arr[..., 3] < 220), 3] = 255
    # Quantize opaque pixels to <= 200 colors + 1 transparent entry
    opaque = arr[..., 3] > 0
    rgb_img = Image.fromarray(arr[..., :3], mode="RGB").quantize(colors=192, method=Image.Quantize.FASTOCTREE).convert("RGB")
    q_rgb = np.asarray(rgb_img, dtype=np.uint8)
    out = np.zeros_like(arr)
    out[opaque, :3] = q_rgb[opaque]
    out[opaque, 3] = 255
    return Image.fromarray(out, mode="RGBA")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--disc", type=Path, default=Path(os.environ.get("NFL2K5_RETAIL_XISO", "")))
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    ap.add_argument("--roster", type=Path, default=Path(os.environ.get("NFL2K5_CAPTAIN_ROSTER_SAVE", "")),
                    help="the release roster (a built disc image, .iso) or a roster save the captains are resolved against "
                         "(or set NFL2K5_CAPTAIN_ROSTER_SAVE)")
    ap.add_argument("--captains-only", action="store_true",
                    help="regenerate captains_2026.json only (no retail disc, geometry or art)")
    args = ap.parse_args()
    assert args.roster.is_file(), f"roster save not found: {args.roster}"
    if args.captains_only:
        args.out.mkdir(parents=True, exist_ok=True)
        print(f"Wrote {write_captains(args.out, args.roster)} captains to {args.out}")
        return 0
    assert args.disc.is_file(), f"retail disc not found: {args.disc}"

    args.out.mkdir(parents=True, exist_ok=True)
    art_dir = args.out / "art"
    art_dir.mkdir(parents=True, exist_ok=True)

    with archive.Disc(args.disc, descriptors=()) as disc:
        e = disc.entries["default.xbe"]
        xbe = disc.read(e.size, e.byte_offset)
    with OuterImage(args.disc, writable=False) as oi:
        e3 = oi.entries[3]
        o3 = oi.read(e3.virtual_offset, e3.size)
    chunks = tx.parse_chunks(o3, allow_trailing=True)

    span114 = o3[chunks[114].offset:chunks[114].offset + 32 + chunks[114].stored_size]
    dec114 = hair.decode_span(span114)
    span113 = o3[chunks[113].offset:chunks[113].offset + 32 + chunks[113].stored_size]
    dec113 = hair.decode_span(span113)

    fields114 = census_hi_body(xbe, dec114)
    ptr_doc = {"schema": "nfl2k5_captain_patch/pointer_fields/v1", "scenes": {"o3c114": fields114}}
    (args.out / "pointer_fields.json").write_text(json.dumps(ptr_doc, indent=1) + "\n", encoding="utf-8")

    geom_doc = {
        "schema": "nfl2k5_captain_patch/geometry/v1",
        "material": "CAPTAIN_patch",
        "scenes": {
            "o3c114": build_patch_geometry("o3c114", dec114),
            "o3c113": build_patch_geometry("o3c113", dec113),
        },
    }
    (args.out / "geometry.json").write_text(json.dumps(geom_doc, indent=1) + "\n", encoding="utf-8")

    entries = write_captains(args.out, args.roster)

    art_hashes = {}
    for tier in range(1, 6):
        im = render_captain_patch(tier)
        p = art_dir / f"captain_c_{tier}.png"
        im.save(p)
        art_hashes[f"captain_c_{tier}"] = hashlib.sha256(p.read_bytes()).hexdigest()

    print(f"Wrote o3c114 pointer fields ({len(fields114)}), geometry (o3c114 + o3c113), "
          f"{entries} captains, and 5 art PNGs to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
