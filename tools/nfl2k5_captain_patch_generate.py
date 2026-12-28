#!/usr/bin/env python3
"""Generate W2 per-player NFL Captain patch geometry, hi_body pointer census, 2026 captains roster list, and art.

Offline generator tool (never runs during a Studio build). Reads a USA retail disc image to:
  1. Run retail's SCNE relocator (0x45BC0) under Unicorn on ``o3c114`` (hi_body) to record its exact self-relative
     pointer-field census into ``data/nfl2k5_captain_patch/pointer_fields.json``.
  2. Raycast a curved 5x5 patch mesh onto the player's upper-right chest (viewer's left, above ``NUMBER_L`` and below
     the shoulder seam) across all three jersey variants (``UNIF_jersey``, ``NECKROLL123_UNIF_jersey``,
     ``NECKROLL4_UNIF_jersey``) for BOTH ``o3c114`` (hi_body) and ``o3c113`` (lo_body), copying the exact chest bone
     skin selector from the nearest jersey vertex and writing ``data/nfl2k5_captain_patch/geometry.json``.
  3. Save the five patches as the disc holds them (``captain_c_1.png`` .. ``captain_c_5.png``) into
     ``data/nfl2k5_captain_patch/art/``.  Their pixels come from a photo of a real 2026 patch
     (``tools/nfl2k5_captain_patch_layers.py``), their colours per club and kit from ``colours_2026.json``.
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
import json
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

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
# Size and place as in 2026 photos (Cowboys at home, Nov 15): 0.236 of the number's height, just above it, level with the shield.
PATCH_CX = -12.4
PATCH_CY = 53.9
PATCH_W = 6.4
PATCH_H = 6.4
CLEARANCE = 0.42  # cm off UNIF_jersey (matches NUMBER_L's 0.38-0.42 cm clearance)
GRID = 5          # 5x5 curved grid (25 vertices, 4 strips): a 3x3 patch dips into the cloth between its corners

JERSEY_MESHES = ("UNIF_jersey", "NECKROLL123_UNIF_jersey", "NECKROLL4_UNIF_jersey")

# The 2026 NFL team captains, as they stand in December 2026: (first, last, seasons as a captain counting 2026; 5 = five or more).
# The names are spelled the way the SOFTDRINK 2K28 2026 roster spells them.
# Sources: the "Captain (American football)" list on Wikipedia (revision of 2026-11-14) checked against the clubs' own
# announcements and game photos, then against the November trades and releases (club by club: work notes of the captains job).
# Browns, Chiefs, Raiders, Steelers and Seahawks name captains week by week and wear no patch (December 2026 game photos of
# their best known men), so they have none here.  The Giants name game captains too, but the eight men of their leadership
# council wear the patch all season: every one of the eight, and his stars, read off 2026 game photos on giants.com.
CAPTAINS_2026: list[tuple[str, str, int]] = [
    # ARI
    ("Hjalte", "Froholdt", 2), ("Trey", "McBride", 1), ("Budda", "Baker", 5), ("Mack", "Wilson", 2),
    ("Casey", "Kreiter", 3),
    # ATL
    ("Chris", "Lindstrom", 3), ("Bijan", "Robinson", 1), ("Divine", "Deablo", 1),
    # BAL
    ("Derrick", "Henry", 5), ("Lamar", "Jackson", 1), ("Calais", "Campbell", 5), ("Kyle", "Hamilton", 1),
    ("Roquan", "Smith", 2),
    # BUF
    ("Josh", "Allen", 5), ("Dawson", "Knox", 1), ("Terrel", "Bernard", 3), ("Bradley", "Chubb", 3),
    ("Reid", "Ferguson", 4), ("Sam", "Franklin", 2),
    # CAR
    ("Chuba", "Hubbard", 1), ("Bryce", "Young", 4), ("Derrick", "Brown", 3), ("Devin", "Lloyd", 1),
    ("J.J.", "Jansen", 4),
    # CHI
    ("Joe", "Thuney", 2), ("Caleb", "Williams", 3), ("Grady", "Jarrett", 2), ("T.J.", "Edwards", 2),
    ("Cairo", "Santos", 2),
    # CIN
    ("Joe", "Burrow", 5), ("Ja'Marr", "Chase", 2), ("Ted", "Karras", 5), ("Bryan", "Cook", 1),
    ("Dexter", "Lawrence", 5), ("DJ", "Turner", 1), ("Evan", "McPherson", 2),
    # DAL
    ("Dak", "Prescott", 5), ("Kenny", "Clark", 3), ("Quinnen", "Williams", 4), ("Brandon", "Aubrey", 3),
    # DEN
    ("Quinn", "Meinerz", 3), ("Bo", "Nix", 3), ("Courtland", "Sutton", 5), ("Talanoa", "Hufanga", 2),
    ("D.J.", "Jones", 2), ("Alex", "Singleton", 4), ("Pat", "Surtain", 3), ("Wil", "Lutz", 3), ("Devon", "Key", 1),
    # DET
    ("Jared", "Goff", 5), ("Penei", "Sewell", 4), ("Amon-Ra", "St. Brown", 4), ("Jack", "Campbell", 1),
    ("Aidan", "Hutchinson", 3), ("Alim", "McNeill", 1), ("Jack", "Fox", 1),
    # GB
    ("Tucker", "Kraft", 2), ("Jordan", "Love", 2), ("Zaire", "Franklin", 5), ("Xavier", "McKinney", 4),
    ("Isaiah", "McDuffie", 2),
    # HOU
    ("C.J.", "Stroud", 4), ("Azeez", "Al-Shaair", 4), ("Will", "Anderson", 4), ("Jalen", "Pitre", 2),
    # IND
    ("Jonathan", "Taylor", 3), ("Camryn", "Bynum", 1),
    # JAX
    ("Robert", "Hainsey", 2), ("Trevor", "Lawrence", 5), ("Jakobi", "Meyers", 1), ("Josh", "Hines-Allen", 5),
    ("Jourdan", "Lewis", 2), ("Foye", "Oluokun", 5), ("Logan", "Cooke", 4), ("Ross", "Matiscik", 1),
    # LAC
    ("Joe", "Alt", 2), ("Justin", "Herbert", 5), ("Ladd", "McConkey", 1), ("Rashawn", "Slater", 2),
    ("Daiyan", "Henley", 2), ("Derwin", "James", 5), ("Khalil", "Mack", 5), ("Elijah", "Molden", 1),
    ("Tuli", "Tuipulotu", 1), ("Josh", "Harris", 2),
    # LAR
    ("Davante", "Adams", 5), ("Tyler", "Higbee", 2), ("Coleman", "Shelton", 1), ("Matthew", "Stafford", 5),
    ("Kyren", "Williams", 2), ("Myles", "Garrett", 5), ("Quentin", "Lake", 3), ("Nate", "Landman", 2),
    ("Trent", "McDuffie", 3), ("Kobie", "Turner", 3), ("Joe", "Cardona", 2),
    # MIA
    ("De'Von", "Achane", 1), ("Aaron", "Brewer", 2), ("Patrick", "Paul", 1), ("Malik", "Willis", 1),
    ("Jordyn", "Brooks", 2), ("Zach", "Sieler", 3),
    # MIN
    ("Justin", "Jefferson", 4), ("Aaron", "Jones", 3), ("Kyler", "Murray", 5), ("Brian", "O'Neill", 5),
    ("Blake", "Cashman", 2), ("Josh", "Metellus", 5), ("Andrew", "Van Ginkel", 1), ("Andrew", "DePaola", 4),
    # NE
    ("Hunter", "Henry", 5), ("Drake", "Maye", 2), ("Morgan", "Moses", 3), ("Marcus", "Jones", 2),
    ("Robert", "Spillane", 4), ("Kevin", "Byard", 5),
    # NO
    ("Erik", "McCoy", 4), ("David", "Edwards", 1), ("Tyler", "Shough", 1), ("Cameron", "Jordan", 5),
    ("Chase", "Young", 3), ("Kaden", "Elliss", 2), ("Chris", "Rumph", 1), ("Zach", "Wood", 4),
    # NYG
    ("Andrew", "Thomas", 4), ("Jaxson", "Dart", 1), ("Jameis", "Winston", 5), ("Chris", "Manhertz", 1),
    ("Brian", "Burns", 5), ("Tremaine", "Edmunds", 5), ("Jevon", "Holland", 3), ("Jordan", "Stout", 1),
    # NYJ
    ("Geno", "Smith", 3), ("Joe", "Tippmann", 1), ("Demario", "Davis", 5), ("Minkah", "Fitzpatrick", 1),
    ("Harrison", "Phillips", 2), ("Isaiah", "Williams", 1),
    # PHI
    ("Saquon", "Barkley", 5), ("Jalen", "Hurts", 5), ("Lane", "Johnson", 5), ("Jordan", "Mailata", 3),
    ("DeVonta", "Smith", 2), ("Zack", "Baun", 2),
    # SF
    ("Kyle", "Juszczyk", 3), ("George", "Kittle", 5), ("Christian", "McCaffrey", 3), ("Brock", "Purdy", 4),
    ("Trent", "Williams", 5), ("Nick", "Bosa", 4), ("Deommodore", "Lenoir", 2), ("Fred", "Warner", 5),
    # TB
    ("Chris", "Godwin", 2), ("Baker", "Mayfield", 5), ("Tristan", "Wirfs", 4), ("Alex", "Anzalone", 5),
    ("Vita", "Vea", 5), ("Antoine", "Winfield", 4),
    # TEN
    ("Cam", "Ward", 2), ("Morgan", "Cox", 4),
    # WAS
    ("Jayden", "Daniels", 2), ("Marcus", "Mariota", 5), ("Terry", "McLaurin", 5), ("Frankie", "Luvu", 2),
    ("Jeremy", "Reaves", 3), ("Tress", "Way", 5),
]

# Captains of 2026 who left that club during the season (traded or released): the season counts, the patch is gone.
LEFT_CLUB_2026: list[tuple[str, str, int]] = [
    ("Jacoby", "Brissett", 3), ("Jessie", "Bates", 5), ("Nick", "Folk", 1), ("Daniel", "Jones", 5),
    ("DeForest", "Buckner", 5), ("Justin", "Reid", 2), ("Jordan", "Davis", 1), ("Amani", "Hooker", 2),
    ("Quenton", "Nelson", 5), ("Jeffery", "Simmons", 5),
]

# Not captains in 2026, but captains in earlier seasons (first, last, seasons as a captain; 5 = five or more).  They show no
# patch; if a club names them captain again the count goes on from here.  Sources: the same list as it stood in December of
# every season from 2019 to 2025 (the higher of the stars in the last list and the seasons a man is listed).
FORMER_CAPTAINS: list[tuple[str, str, int]] = [
    ("Jonathan", "Allen", 5), ("Keenan", "Allen", 5), ("Adrian", "Amos", 2), ("Bryan", "Anger", 3),
    ("Arik", "Armstead", 4), ("Jerome", "Baker", 1), ("Cody", "Barton", 1), ("Kelvin", "Beachum", 1),
    ("Vonn", "Bell", 4), ("Ja'Whaun", "Bentley", 4), ("Reed", "Blankenship", 1), ("Corey", "Bojorquez", 1),
    ("Nick", "Bolton", 2), ("Joey", "Bosa", 2), ("Tyler", "Boyd", 1), ("Teddy", "Bridgewater", 3),
    ("A.J.", "Brown", 3), ("Cam", "Brown", 1), ("Orlando", "Brown", 2),
    ("Harrison", "Butker", 5), ("De'Vondre", "Campbell", 1), ("Daniel", "Carlson", 1), ("Derek", "Carr", 5),
    ("Jeremy", "Chinn", 1), ("AJ", "Cole", 4), ("Dylan", "Cole", 2), ("Maliek", "Collins", 1),
    ("Nico", "Collins", 1), ("James", "Conner", 4), ("Dalvin", "Cook", 3), ("Brandin", "Cooks", 2),
    ("Kirk", "Cousins", 5), ("Maxx", "Crosby", 5), ("Lloyd", "Cushenberry", 1), ("Andy", "Dalton", 5),
    ("Sam", "Darnold", 4), ("Gabe", "Davis", 1), ("Akeem", "Davis-Gaither", 1), ("Dion", "Dawkins", 2),
    ("Taylor", "Decker", 2), ("Quandre", "Diggs", 3), ("Stefon", "Diggs", 4), ("Riley", "Dixon", 1),
    ("Aaron", "Donald", 5), ("Austin", "Ekeler", 3), ("Jake", "Elliott", 4),
    ("Evan", "Engram", 1), ("Marcus", "Epps", 1), ("Ethan", "Evans", 1), ("Mike", "Evans", 5), ("George", "Fant", 1),
    ("Matthias", "Farley", 1), ("Foley", "Fatukasi", 1), ("Justin", "Fields", 3), ("Jordan", "Fuller", 2),
    ("Kendall", "Fuller", 2), ("Graham", "Gano", 3), ("Dennis", "Gardeck", 4), ("Jimmy", "Garoppolo", 4),
    ("Rashan", "Gary", 1), ("Nick", "Gates", 1), ("J.T.", "Gray", 4), ("Jonathan", "Greenard", 1),
    ("Kamu", "Grugier-Hill", 2), ("Blake", "Grupe", 1), ("Justin", "Hardee", 3), ("Charles", "Harris", 1),
    ("Najee", "Harris", 1), ("Johnny", "Hekker", 5), ("Trey", "Hendrickson", 1), ("Cameron", "Heyward", 5),
    ("B.J.", "Hill", 1), ("Taysom", "Hill", 1), ("Tyreek", "Hill", 3), ("Mike", "Hilton", 1), ("Cole", "Holcomb", 1),
    ("Mack", "Hollins", 2), ("DeAndre", "Hopkins", 2), ("Justin", "Houston", 1),
    ("Sam", "Howell", 1), ("Jerry", "Hughes", 2), ("Charley", "Hughlett", 5), ("D.J.", "Humphries", 4),
    ("Danielle", "Hunter", 1), ("Alec", "Ingold", 4), ("Melvin", "Ingram", 5), ("Adoree'", "Jackson", 1),
    ("Donte", "Jackson", 2), ("Eddie", "Jackson", 2), ("Josh", "Jacobs", 3), ("Craig", "James", 1),
    ("Rayshawn", "Jenkins", 1), ("Jaylon", "Johnson", 1), ("John", "Johnson", 1), ("Chris", "Jones", 3),
    ("DaQuan", "Jones", 1), ("Deion", "Jones", 2), ("Ernest", "Jones", 1), ("Justin", "Jones", 1),
    ("Mac", "Jones", 2), ("Marvin", "Jones", 3), ("Taiwan", "Jones", 3), ("Linval", "Joseph", 3),
    ("Sebastian", "Joseph-Day", 2), ("Alvin", "Kamara", 3), ("Jayron", "Kearse", 1), ("Case", "Keenum", 4),
    ("Travis", "Kelce", 5), ("Eric", "Kendricks", 2), ("Miles", "Killebrew", 4), ("Cole", "Kmet", 1),
    ("Younghoe", "Koo", 2), ("Cooper", "Kupp", 5), ("CeeDee", "Lamb", 1), ("Harold", "Landry", 1),
    ("DeMarcus", "Lawrence", 4), ("Tyler", "Lockett", 2), ("David", "Long", 1), ("Julian", "Love", 1),
    ("Patrick", "Mahomes", 5), ("Tyler", "Matakevich", 3), ("Jake", "Matthews", 5), ("Marcus", "Maye", 1),
    ("Bobby", "McCain", 2), ("J.J.", "McCarthy", 1), ("Marcelino", "McCrary-Ball", 1), ("Mike", "McGlinchey", 2),
    ("Brandon", "McManus", 4), ("Kolton", "Miller", 3), ("Von", "Miller", 5), ("Davis", "Mills", 1),
    ("Gardner", "Minshew", 2), ("Joe", "Mixon", 4), ("DJ", "Moore", 2), ("Kenny", "Moore", 4),
    ("Thomas", "Morstead", 5), ("Raheem", "Mostert", 1), ("Taylor", "Moton", 3), ("Kenneth", "Murray", 1),
    ("Jason", "Myers", 1), ("Cam", "Newton", 2), ("Yannick", "Ngakoue", 1), ("Osa", "Odighizuwa", 1),
    ("Dare", "Ogunbowale", 2), ("Bobby", "Okereke", 3), ("Michael", "Penix", 1), ("Jabrill", "Peppers", 3),
    ("Denzel", "Perryman", 3), ("Kenny", "Pickett", 1), ("Bradley", "Pinion", 3), ("Michael", "Pittman", 1),
    ("Tony", "Pollard", 1), ("Jordan", "Poyer", 4), ("Germaine", "Pratt", 1), ("Jalen", "Ramsey", 3),
    ("DJ", "Reader", 2), ("Jalen", "Reeves-Maybin", 3), ("Riley", "Reiff", 4), ("Anthony", "Richardson", 2),
    ("Calvin", "Ridley", 2), ("Duke", "Riley", 2), ("Elandon", "Roberts", 4), ("Aaron", "Rodgers", 5),
    ("Deebo", "Samuel", 2), ("Brenden", "Schooler", 1), ("Jamien", "Sherwood", 1), ("Ben", "Skowronek", 1),
    ("Darius", "Slayton", 1), ("Harrison", "Smith", 5), ("Za'Darius", "Smith", 2), ("Grant", "Stuard", 1),
    ("Tua", "Tagovailoa", 4), ("Tyrod", "Taylor", 3), ("A.J.", "Terrell", 1), 
    ("Jalen", "Thompson", 1), ("Dalvin", "Tomlinson", 1), ("Laremy", "Tunsil", 3), ("Kyle", "Van Noy", 1),
    ("Alijah", "Vera-Tucker", 1), ("Bobby", "Wagner", 5), ("Quay", "Walker", 1), ("Tracy", "Walker", 1),
    ("Darren", "Waller", 2), ("Denzel", "Ward", 2), ("Jimmie", "Ward", 4), ("Deshaun", "Watson", 4),
    ("T.J.", "Watt", 5), ("Carson", "Wentz", 5), ("Devin", "White", 4), ("Kyzir", "White", 2),
    ("Cody", "Whitehair", 1), ("Christian", "Wilkins", 2), ("Leonard", "Williams", 1), ("Donovan", "Wilson", 1),
    ("Garrett", "Wilson", 1), ("Payton", "Wilson", 1), ("Zach", "Wilson", 2), ("James", "Winchester", 1),
    ("Andrew", "Wingard", 1), ("Deatrich", "Wise", 3), ("Josh", "Woods", 1),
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
    """Resolve every captain name to one roster record; return (entries sorted by key, not-on-roster list)."""
    doc = load_roster(roster_path)
    by_name: dict[tuple[str, str], list] = {}
    for player in doc.players:
        by_name.setdefault((player.first.lower(), player.last.lower()), []).append(player)
    entries: dict[int, dict] = {}
    missing: list[tuple[str, str, int]] = []
    rows = [(f, l, n, "captain", cap.captain_code(n)) for f, l, n in CAPTAINS_2026]
    rows += [(f, l, n, "left_club_this_season", cap.left_club_code(n)) for f, l, n in LEFT_CLUB_2026]
    rows += [(f, l, n, "former", cap.former_code(n)) for f, l, n in FORMER_CAPTAINS]
    for first, last, seasons, status, code in rows:
        key = (first.lower(), last.lower())
        found = by_name.get(key, [])
        if not found:
            missing.append((first, last, seasons))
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
        assert h not in entries, f"key collision between {entries[h]} and {(first, last, seasons)}"
        entries[h] = {"first": first, "last": last, "status": status, "seasons": seasons, "code": code, "birth": f"0x{birth:08x}",
                      "club": club_code, "hash": f"0x{h:08x}"}
    return [entries[h] for h in sorted(entries)], missing


def write_captains(out: Path, roster_path: Path) -> int:
    entries, missing = resolve_captains(roster_path)
    cap_doc = {"schema": cap.CAPTAINS_SCHEMA, "count": len(entries), "captains": entries}
    (out / "captains_2026.json").write_text(json.dumps(cap_doc, indent=1) + "\n", encoding="utf-8")
    for first, last, seasons in missing:
        print(f"captain not on the roster, left out: {first} {last} ({seasons} seasons)")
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
    """Build the 5x5 curved chest patch vertex records and strips for o3c114 or o3c113."""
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

    # Build one triangle strip per band, with CCW (+Z) outward facing winding:
    # For band j: [top_0, bot_0, top_1, bot_1, top_2, bot_2]
    # Check tri 0: (top_0, bot_0, top_1) -> e1 = bot_0 - top_0 = (0, -dy, 0), e2 = top_1 - top_0 = (+dx, 0, 0)
    # e1 x e2 = (0, -dy, 0) x (+dx, 0, 0) = (0, 0, +dx*dy) -> +Z! Matches UNIF_jersey & NUMBER_L!
    strips = []
    for j in range(GRID - 1):
        band = []
        for i in range(GRID):
            band.extend([j * GRID + i, (j + 1) * GRID + i])
        strips.append(band)

    # Verify every triangle in the strips has positive +Z cross product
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


def patch_shape(key: str, dec: bytes, spec: dict) -> dict[str, str]:
    """How the patch moves with every body shape that moves the jersey: each of its points takes the movement of the cloth
    straight under it (the three corners of that triangle, weighted by where the point lies in it)."""
    sc = Scene(key, dec)
    lay = hair.layout(key, dec)
    stride = lay.streams[0][1]
    cloth = sc.pos[sc.tris({"UNIF_jersey"})]
    corners = np.array(sc.tris({"UNIF_jersey"}))
    records = base64.b64decode(spec["records_b64"])
    size = sum(spec["strides"])
    points = []                                # (three vertices, three weights) per point of the patch
    for v in range(spec["vertices"]):
        raw = struct.unpack_from("<3h", records, v * size)
        p = np.array([x / 32767.0 * sc.lanes.scale + o for x, o in zip(raw, sc.lanes.offset)])
        normal = np.array(models.decode_normpacked3(struct.unpack_from("<I", records, v * size + 6)[0]))
        a, e1, e2 = cloth[:, 0], cloth[:, 1] - cloth[:, 0], cloth[:, 2] - cloth[:, 0]
        h = np.cross(normal, e2)
        det = (e1 * h).sum(1)
        inv = np.where(abs(det) > 1e-9, 1 / np.where(abs(det) > 1e-9, det, 1), 0)
        u = inv * ((p - a) * h).sum(1)
        q = np.cross(p - a, e1)
        w = inv * (q @ normal)
        t = inv * (e2 * q).sum(1)
        hit = np.flatnonzero((inv != 0) & (u >= -1e-4) & (w >= -1e-4) & (u + w <= 1.0001) & (abs(t) < 2.0))
        assert len(hit), f"{key}: no cloth under point {v}"
        k = hit[abs(t[hit]).argmin()]
        points.append((corners[k], (1 - u[k] - w[k], u[k], w[k])))
    out = {}
    for s in cap.shape_lists(key, dec, lay):
        moves, at = {}, s.start
        for _ in range(s.runs):
            count, first = struct.unpack_from("<2H", dec, at)
            at += 4
            for i in range(count):
                x, y, z, n = struct.unpack_from("<3hI", dec, at)
                n11 = [(n << (32 - b - f) & 0xFFFFFFFF) for f, b in ((0, 11), (11, 11), (22, 10))]
                n11 = [(c - (1 << 32) if c >> 31 else c) >> (32 - b) for c, b in zip(n11, (11, 11, 10))]
                moves[first + i] = np.array([x, y, z, *n11], dtype=float)
                at += stride
        if not any(int(v) in moves for tri, _w in points for v in tri):
            continue
        blob = bytearray()
        for tri, weights in points:
            m = sum(w * moves.get(int(v), np.zeros(6)) for v, w in zip(tri, weights))
            x, y, z, a, b, c = (int(round(float(q))) for q in m)
            blob += struct.pack("<3hI", x, y, z, (a & 0x7FF) | (b & 0x7FF) << 11 | (c & 0x3FF) << 22)
        out[s.name] = base64.b64encode(bytes(blob)).decode("ascii")
    return out


def write_art(art_dir: Path) -> None:
    """The five patches as the disc holds them (the default scheme), read from patch_layers.json; the layers come from
    tools/nfl2k5_captain_patch_layers.py."""
    art_dir.mkdir(parents=True, exist_ok=True)
    for tier in cap.TEXTURE_TIERS:
        Image.frombytes("RGBA", (64, 64), cap.patch_rgba(cap.DEFAULT_SCHEME, tier)).save(art_dir / f"captain_c_{tier}.png")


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
    for key, dec in (("o3c114", dec114), ("o3c113", dec113)):
        geom_doc["scenes"][key]["shape"] = patch_shape(key, dec, geom_doc["scenes"][key])
    (args.out / "geometry.json").write_text(json.dumps(geom_doc, indent=1) + "\n", encoding="utf-8")

    entries = write_captains(args.out, args.roster)

    write_art(art_dir)

    print(f"Wrote o3c114 pointer fields ({len(fields114)}), geometry (o3c114 + o3c113), "
          f"{entries} captains, and 5 art PNGs to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
