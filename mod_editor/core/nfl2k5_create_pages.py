"""Create Player, Edit Player, the MyCareer creator, Create Team and the on-screen keyboard in the look of the new menus.

The game keeps every row, value, button, sound and the live player; only the drawing is ours. The 43 creator pages, the
list of made players and four Create Team pages get our handler, which hands everything but the picture on to the game's.
The MyCareer creator is taken over in memory when it opens, its bytes on the disc stay the released ones.
Source: tools/create_pages (with tools/menu_look, the menus' shared pieces). USA Xbox executable only, 128 MB builds only.
"""
from __future__ import annotations

import struct

from . import nfl2k5_rdata_sites as sites
from . import nfl2k5_widescreen as widescreen
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_create_pages"
CODE_SIZE, STATE_SIZE = 40960, 512               # state: 128 bytes of the shared pieces, then the live player's room
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", STATE_SIZE, 16))
TABLE_PAGE, PLAIN_PAGE = 0xF40F0, 0xF3DA0        # the game's two page handlers
RATING_PAGES = tuple(0x56A560 + 0x200 * i for i in range(34))
PLAYER_LIST = 0x56E9C4
EDITOR_PAGES = (0x56EBA0, 0x56ED80, 0x56F050, 0x56F230, 0x56F410, 0x56F6E0, 0x56F8C0, 0x56FAA0, 0x56FD70, *RATING_PAGES)
TEAM_LIST, LOGO_PAGE, NAMES_PAGE, STADIUM_PAGE = 0x57173C, 0x571AB0, 0x571BD8, 0x571F90
FIND_STAR = (0x571798, 0x31A420)                 # the logo page's word and the game's search for Terrell Owens
DRAW_SCENE, DRAW_MAN = 0x6C080, 0x31A580         # the old picture of a page; the live player of Create Team
# the game's drawing of the keyboard; the function every page handler calls first (tells us when MyCareer's creator opens)
JUMPS = {"keyboard": (0x249F20, bytes.fromhex("d9052857ac00")), "page_event": (0x14D310, bytes.fromhex("a1b426aa00"))}

# The list of made players offers a new one while enough records stay free for two imported teams: 54 men each on the
# original (0x343C80, "imul ecx, ecx, 54": its only reader is that list's row count). The biggest historic squad here has 55
# (Packers '04), so 55 each: every pair of historic teams still loads with a full list. A roster that already holds more made
# players keeps them all; the list only has no "new player" row then.
FREE_FOR_TEAMS = (0x343C8F, bytes.fromhex("6bc936"), bytes.fromhex("6bc937"))


def _word(image):
    return lambda va: struct.unpack("<I", image.read(va, 4))[0]


def edits(read, labels):
    """[(address, old word, new word)] in the game's page data; ``read(va)`` gives one word of the original."""
    out = [(page + 8, TABLE_PAGE, labels["create_native"]) for page in (PLAYER_LIST, *EDITOR_PAGES)]
    out += [(TEAM_LIST + 8, TABLE_PAGE, labels["create_team"])]
    out += [(page + 8, PLAIN_PAGE, labels["create_team"]) for page in (LOGO_PAGE, NAMES_PAGE, STADIUM_PAGE)]
    out += [(*FIND_STAR, labels["create_team_star"])]
    seen = set()
    for page in (LOGO_PAGE, NAMES_PAGE, STADIUM_PAGE):
        row = read(page + 4)
        while read(row):                                    # (message, its list of actions)
            action = read(row + 4)
            while read(action):                             # 0x18 bytes: its kind, then functions in the 2nd and 4th word
                for at in (action + 4, action + 12):
                    new = {DRAW_SCENE: "create_team_scene", DRAW_MAN: "create_team_man"}.get(read(at))
                    if new and at not in seen:
                        seen.add(at)
                        out.append((at, read(at), labels[new]))
                action += 0x18
            row += 8
    for va, old, _new in out:
        if read(va) != old:
            raise ValueError(f"{va:#x} holds {read(va):#x}, not {old:#x}")
    return out


def _career(payload):
    """Addresses of the installed MyCareer creator, or {} on a disc without it."""
    from . import nfl2k5_my_career_home as home
    state = home.status(payload)
    if state == "foreign":
        raise ValueError("this disc's MyCareer is not the one these pages were made for")
    if state != "applied":
        return {}                                       # none, or an older one: its creator keeps its own look
    career = home.career_labels(payload)
    _content, labels = home.code_for(career)
    # how many users the section has: 0 = MyCareer is not in memory
    names = {**career, **labels, "career_loaded": 0x10000 + space.scale_music_slots(payload)[0] + 0x18}
    return {**names, "career_handler": names["creator_handler"]}


def _program(base, state, career):
    out, own = bytearray(BODY), {"state": state, "room_state": state + 128}
    idle = {"career_loaded": state + STATE_SIZE - 4}        # a word nobody writes: always 0
    for at, kind, name in FIXES:
        if isinstance(name, str):
            value = own.get(name, career.get(name, idle.get(name, 0)))
            if career and name not in own and name not in career:
                raise ValueError(f"this MyCareer has no {name}")
        else:
            value = base + name if kind < 2 else 0
        value += struct.unpack_from("<I", out, at)[0] - (base + at if kind else 0)
        struct.pack_into("<I", out, at, value & 0xFFFFFFFF)
    if len(out) > CODE_SIZE:
        raise ValueError("the creator pages have outgrown their place")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def _places(payload):
    if space.status(payload) != "applied":
        return None
    rows = {row["kind"]: row for row in space.layout(payload)["allocations"] if row["owner"] == OWNER}
    if not rows:
        return None
    if {k: rows[k]["size"] for k in rows} != {"code": CODE_SIZE, "data": STATE_SIZE}:
        raise ValueError("wrong place for the creator pages")
    return rows["code"]["va"], rows["data"]["va"]


def _original(image, base):
    """read() as the game had it: our own addresses turn back into the functions they stand in for."""
    now = _word(image)
    if base is None:
        return now
    back = {base + LABELS["create_native"]: TABLE_PAGE, base + LABELS["create_team_scene"]: DRAW_SCENE,
            base + LABELS["create_team_man"]: DRAW_MAN, base + LABELS["create_team_star"]: FIND_STAR[1]}

    def read(va):
        value = now(va)
        if value == base + LABELS["create_team"]:
            return TABLE_PAGE if va == TEAM_LIST + 8 else PLAIN_PAGE
        return back.get(value, value)
    return read


def _jumps(base):
    """[(name, address, the game's bytes, ours)]"""
    return [(name, va, old, (b"\xe9" + struct.pack("<i", base + LABELS[name] - va - 5)).ljust(len(old), b"\x90"))
            for name, (va, old) in JUMPS.items()]


def status(payload) -> str:
    """retail, applied or foreign."""
    try:
        image, where = XbeImage(payload), _places(payload)
        base, state = where or (None, None)
        now, labels = _word(image), {k: (base or 0) + v for k, v in LABELS.items()}
        changes = edits(_original(image, base), labels)
        if (all(now(va) == old for va, old, _new in changes)
                and all(image.read(va, len(old)) == old for va, old in (*JUMPS.values(), FREE_FOR_TEAMS[:2]))):
            return "retail"
        if base is None:
            return "foreign"
        good = (image.read(base, CODE_SIZE) == _program(base, state, _career(payload))
                and all(image.read(va, len(old)) == new for _name, va, old, new in _jumps(base))
                and image.read(FREE_FOR_TEAMS[0], 3) == FREE_FOR_TEAMS[2]
                and all(now(va) == new for va, _old, new in changes))
        return "applied" if good else "foreign"
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def apply(payload, *, enabled=False):
    """(executable, receipt). Off by default. After MyCareer and the wide picture; 64 MB and 4:3 builds keep the game's own pages."""
    if not enabled:
        return payload, {"state": "off", "changed": False}
    state = status(payload)
    if state == "applied":
        return payload, {"state": state, "changed": False}
    if state != "retail":
        raise ValueError("the creator pages have other changes")
    if not space.is_scaleout(payload):
        raise ValueError("the creator pages need the 128 MB build's space")
    if widescreen.status(payload) != "applied":
        raise ValueError("the creator pages are drawn for 16:9; a 4:3 build keeps the game's own")
    if _places(payload) is None:
        payload, _ = space.extend_scaleout(payload, REQUESTS)
    base, data = _places(payload)
    payload, _ = space.install_code(payload, OWNER, _program(base, data, _career(payload)))
    changes = edits(_word(XbeImage(payload)), {k: base + v for k, v in LABELS.items()})
    places = [("page", va, struct.pack("<I", old), struct.pack("<I", new)) for va, old, new in changes]
    payload, _ = sites.apply(payload, [*places, *_jumps(base), ("made players", *FREE_FOR_TEAMS)], OWNER)
    if status(payload) != "applied":
        raise ValueError("the creator pages did not read back")
    return payload, {"state": "applied", "changed": True, "code": base, "pages": len(changes)}


# Generated by tools/create_pages/make.py
LABELS = (
    {'code_end': 28090, 'create_career': 27616, 'create_native': 16936, 'create_team': 21668, 'create_team_man':
    21192, 'create_team_scene': 24000, 'create_team_star': 21500, 'keyboard': 18700, 'page_event': 15008}
)
FIXES = (
    [(78, 2, 0), (85, 2, 0), (93, 2, 0), (102, 2, 0), (127, 2, 0), (336, 2, 0), (388, 2, 0), (396, 2, 0), (427, 2, 0),
    (452, 2, 0), (462, 2, 0), (500, 2, 0), (539, 2, 0), (563, 2, 0), (573, 2, 0), (582, 2, 0), (594, 2, 0), (863, 0,
    'state'), (921, 0, 0), (942, 1, 0), (956, 0, 0), (975, 0, 0), (982, 1, 0), (1194, 0, 0), (1318, 0, 0), (1333, 0,
    'state'), (1345, 0, 0), (1358, 0, 0), (1366, 1, 1248), (1417, 1, 480), (1429, 1, 0), (1441, 1, 0), (1453, 1, 0),
    (1467, 1, 0), (1475, 1, 0), (1534, 0, 0), (1552, 0, 0), (1566, 1, 0), (1611, 1, 0), (1655, 1, 0), (1678, 1, 0),
    (1719, 1, 480), (1744, 0, 0), (1750, 0, 0), (1798, 0, 0), (1872, 0, 0), (1922, 1, 0), (1952, 1, 0), (1982, 1, 0),
    (2016, 1, 0), (2083, 0, 0), (2091, 0, 0), (2108, 1, 0), (2117, 0, 0), (2130, 0, 0), (2136, 0, 0), (2142, 0, 0),
    (2163, 0, 0), (2169, 0, 0), (2191, 0, 0), (2201, 0, 0), (2235, 1, 0), (2269, 1, 0), (2282, 0, 0), (2378, 0, 0),
    (2422, 0, 0), (2428, 0, 0), (2439, 0, 0), (2480, 0, 0), (2496, 0, 0), (2536, 0, 0), (2699, 0, 0), (2717, 1, 0),
    (2733, 1, 0), (2749, 1, 0), (2765, 1, 0), (2851, 0, 0), (2863, 0, 0), (2899, 1, 0), (2912, 0, 0), (2959, 1, 0),
    (2972, 0, 0), (3019, 1, 0), (3034, 1, 480), (3050, 0, 0), (3070, 0, 0), (3104, 0, 0), (3232, 0, 0), (3349, 1, 0),
    (3363, 0, 0), (3405, 1, 0), (3411, 0, 0), (3454, 1, 0), (3481, 1, 0), (3710, 1, 0), (3740, 1, 0), (3805, 1, 0),
    (4439, 1, 0), (4522, 1, 0), (4546, 1, 545), (4577, 0, 'state'), (4592, 0, 0), (4637, 1, 319), (4664, 1, 0), (4676,
    0, 'state'), (4685, 1, 0), (4699, 0, 0), (4742, 1, 0), (4773, 1, 4648), (4810, 1, 0), (4848, 0, 0), (4859, 1,
    480), (4883, 1, 0), (4907, 1, 0), (4921, 1, 0), (4935, 1, 0), (4943, 1, 0), (4975, 1, 4824), (5002, 0, 0), (5023,
    1, 4648), (5050, 0, 0), (5065, 0, 0), (5091, 1, 4648), (5117, 1, 480), (5126, 0, 0), (5147, 0, 0), (5158, 1, 0),
    (5167, 0, 0), (5189, 0, 0), (5253, 1, 0), (5294, 1, 0), (5299, 1, 0), (5326, 1, 480), (5335, 0, 0), (5357, 0, 0),
    (5384, 0, 0), (5396, 1, 0), (5411, 1, 0), (5430, 1, 0), (5459, 1, 0), (5504, 0, 0), (5515, 0, 'state'), (5527, 0,
    0), (5540, 0, 0), (5549, 0, 0), (5573, 0, 0), (5587, 1, 1248), (5608, 0, 0), (5630, 0, 0), (5646, 0, 0), (5656, 0,
    0), (5673, 1, 3496), (5682, 0, 0), (5761, 0, 0), (5777, 0, 0), (5787, 0, 0), (5793, 0, 0), (5805, 1, 5704), (5812,
    1, 5704), (5817, 0, 0), (5823, 1, 5704), (5831, 0, 0), (5838, 0, 0), (5865, 0, 0), (5885, 0, 0), (5915, 0, 0),
    (5939, 1, 4576), (5992, 1, 0), (6050, 0, 0), (6057, 0, 0), (6062, 0, 0), (6087, 0, 0), (6102, 0, 0), (6132, 0, 0),
    (6156, 1, 4576), (6213, 1, 6172), (6324, 1, 0), (6356, 1, 4476), (6362, 0, 0), (6395, 1, 6172), (6418, 1, 5464),
    (6499, 1, 6428), (6518, 0, 0), (6543, 1, 6428), (6563, 0, 0), (6590, 1, 6536), (6629, 1, 6492), (6707, 0, 0),
    (6722, 0, 0), (6742, 1, 480), (6795, 0, 0), (6820, 0, 0), (6900, 1, 0), (6927, 1, 0), (6961, 1, 0), (6998, 1, 0),
    (7026, 1, 0), (7043, 1, 0), (7071, 0, 0), (7090, 0, 0), (7105, 1, 5464), (7162, 1, 6428), (7177, 0, 0), (7195, 0,
    'state'), (7255, 1, 6688), (7273, 0, 0), (7329, 0, 0), (7372, 1, 0), (7400, 1, 0), (7419, 0, 0), (7440, 1, 5464),
    (7455, 0, 0), (7461, 1, 0), (7497, 1, 0), (7545, 0, 0), (7557, 0, 0), (7664, 1, 5464), (7678, 0, 0), (7717, 0,
    'state'), (7802, 0, 'state'), (7814, 0, 'state'), (7859, 0, 'state'), (7864, 0, 'state'), (7880, 0, 'state'),
    (7891, 0, 'state'), (7904, 0, 'state'), (7919, 0, 'state'), (7925, 1, 7724), (7962, 1, 6580), (7978, 1, 0), (8009,
    0, 'state'), (8015, 0, 0), (8042, 0, 0), (8054, 0, 'state'), (8130, 0, 0), (8152, 0, 0), (8194, 0, 0), (8221, 0,
    0), (8255, 0, 0), (8269, 0, 0), (8319, 1, 473), (8347, 1, 0), (8376, 1, 0), (8385, 0, 0), (8425, 0, 0), (8447, 0,
    0), (8476, 1, 0), (8506, 0, 0), (8538, 1, 0), (8557, 0, 0), (8589, 1, 0), (8624, 1, 0), (8629, 1, 0), (8682, 1,
    0), (8730, 1, 0), (8772, 1, 4648), (8793, 1, 0), (8810, 1, 0), (8832, 1, 0), (8842, 1, 0), (8879, 1, 7468), (8888,
    0, 0), (8903, 1, 0), (8932, 1, 7452), (8942, 0, 0), (8947, 0, 0), (8962, 0, 0), (8975, 0, 0), (8985, 0, 0), (9007,
    0, 'state'), (9014, 0, 0), (9048, 1, 5308), (9057, 0, 0), (9104, 1, 5464), (9119, 0, 0), (9168, 1, 5464), (9183,
    0, 0), (9237, 1, 5464), (9315, 0, 0), (9348, 0, 0), (9356, 1, 4952), (9369, 0, 0), (9417, 1, 5464), (9443, 0, 0),
    (9464, 0, 0), (9476, 0, 0), (9485, 0, 0), (9530, 0, 0), (9558, 0, 0), (9593, 0, 0), (9612, 0, 0), (9622, 0, 0),
    (9640, 0, 0), (9654, 0, 0), (9698, 0, 'state'), (9712, 0, 0), (9721, 0, 0), (9729, 0, 0), (9738, 0, 0), (9769, 1,
    4648), (9777, 1, 0), (9782, 0, 'state'), (9798, 0, 0), (9807, 0, 0), (9826, 0, 0), (9840, 0, 0), (9849, 0, 0),
    (9868, 0, 0), (9886, 1, 0), (9906, 0, 0), (9920, 0, 0), (9931, 0, 0), (9943, 1, 6248), (9977, 0, 0), (9999, 0,
    'state'), (10006, 0, 0), (10017, 0, 0), (10026, 0, 0), (10038, 0, 0), (10068, 1, 0), (10089, 0, 0), (10110, 1,
    7504), (10132, 0, 0), (10142, 0, 0), (10150, 0, 0), (10181, 1, 5464), (10223, 0, 0), (10250, 1, 4648), (10285, 1,
    4648), (10302, 0, 'state'), (10314, 0, 'state'), (10320, 0, 'state'), (10344, 1, 5308), (10353, 0, 'state'),
    (10365, 1, 7820), (10461, 0, 0), (10484, 0, 0), (10516, 1, 0), (10543, 0, 0), (10561, 0, 0), (10571, 0, 0),
    (10601, 1, 4984), (10623, 0, 0), (10650, 1, 4984), (10663, 0, 0), (10698, 1, 5464), (10725, 0, 0), (10750, 0, 0),
    (10770, 1, 5464), (10823, 0, 0), (10845, 0, 0), (10855, 1, 5100), (10865, 1, 6172), (10870, 0, 0), (10876, 1,
    5704), (10900, 0, 0), (10918, 0, 0), (10926, 1, 5464), (10938, 0, 0), (10962, 0, 0), (10987, 0, 0), (10995, 1,
    5100), (11005, 1, 6172), (11010, 0, 0), (11016, 1, 5704), (11040, 0, 0), (11058, 0, 0), (11066, 1, 5464), (11095,
    0, 0), (11101, 1, 5704), (11110, 1, 5704), (11115, 0, 0), (11121, 1, 5704), (11152, 0, 0), (11164, 0, 0), (11173,
    0, 29236), (11184, 0, 0), (11230, 1, 4576), (11277, 1, 6580), (11313, 1, 5436), (11415, 1, 4648), (11441, 0, 0),
    (11481, 1, 11084), (11491, 1, 7800), (11512, 1, 6248), (11526, 0, 0), (11551, 1, 7124), (11569, 1, 6248), (11583,
    1, 6248), (11603, 0, 0), (11613, 0, 0), (11625, 0, 0), (11633, 1, 7260), (11651, 1, 7800), (11728, 1, 7840),
    (11773, 1, 11084), (11805, 0, 0), (11820, 0, 0), (11833, 0, 0), (11839, 0, 0), (11849, 0, 29236), (11888, 1,
    4648), (11919, 1, 7504), (11941, 1, 7504), (11957, 0, 0), (11968, 0, 0), (11977, 0, 0), (12011, 1, 6248), (12031,
    0, 0), (12131, 1, 5464), (12180, 1, 4648), (12243, 0, 0), (12268, 1, 6380), (12295, 0, 0), (12300, 0, 0), (12315,
    0, 0), (12323, 1, 5464), (12338, 0, 0), (12343, 1, 6248), (12354, 0, 0), (12383, 0, 0), (12400, 1, 5464), (12418,
    0, 0), (12439, 0, 0), (12456, 1, 5464), (12487, 0, 0), (12507, 1, 5464), (12575, 1, 11656), (12594, 1, 11244),
    (12603, 1, 11792), (12620, 0, 0), (12632, 0, 0), (12649, 1, 12212), (12657, 0, 0), (12695, 0, 0), (12749, 0, 0),
    (12766, 0, 0), (12778, 0, 0), (12797, 1, 5420), (12816, 0, 0), (12833, 0, 0), (12863, 1, 5464), (12896, 0, 0),
    (12920, 0, 0), (12936, 1, 5464), (12960, 0, 0), (12985, 0, 0), (13112, 0, 0), (13174, 0, 0), (13192, 0, 0),
    (13202, 1, 5420), (13242, 0, 0), (13254, 0, 0), (13263, 0, 0), (13278, 0, 0), (13310, 1, 4648), (13330, 0, 0),
    (13338, 0, 29236), (13356, 0, 0), (13395, 1, 4576), (13415, 0, 0), (13425, 0, 0), (13498, 0, 0), (13534, 0, 0),
    (13543, 0, 0), (13551, 0, 0), (13559, 0, 0), (13568, 0, 0), (13579, 0, 0), (13588, 0, 0), (13599, 0, 0), (13608,
    0, 0), (13650, 0, 0), (13662, 0, 0), (13813, 0, 0), (13868, 0, 0), (13900, 1, 10372), (13913, 0, 0), (13949, 0,
    0), (13957, 1, 4984), (13969, 0, 0), (14047, 0, 0), (14059, 1, 5100), (14071, 0, 0), (14117, 0, 0), (14144, 1,
    5464), (14174, 0, 0), (14196, 1, 5100), (14208, 0, 0), (14256, 0, 0), (14278, 0, 0), (14290, 0, 0), (14319, 1,
    5464), (14358, 0, 0), (14376, 1, 5464), (14395, 0, 0), (14420, 0, 0), (14434, 1, 5464), (14460, 0, 0), (14474, 1,
    6380), (14514, 1, 5464), (14532, 0, 0), (14622, 1, 5464), (14648, 1, 6380), (14659, 0, 0), (14671, 0, 0), (14712,
    1, 4648), (14734, 0, 0), (14748, 0, 0), (14764, 1, 4648), (14779, 0, 0), (14798, 0, 0), (14810, 0, 0), (14832, 1,
    10620), (14861, 1, 10712), (14913, 0, 0), (14930, 1, 5464), (14968, 0, 0), (14985, 1, 5464), (15010, 1, 28048),
    (15055, 1, 5704), (15078, 1, 5704), (15345, 0, 34204), (15358, 0, 0), (15421, 1, 6172), (15578, 1, 6172), (15583,
    0, 0), (15589, 1, 5704), (15600, 0, 0), (15615, 0, 0), (15634, 0, 0), (15649, 0, 0), (15662, 1, 5704), (15685, 1,
    5704), (15700, 0, 0), (15723, 0, 0), (15775, 0, 0), (15785, 0, 0), (15942, 0, 0), (15965, 0, 0), (16081, 0, 0),
    (16152, 1, 12524), (16160, 0, 0), (16173, 0, 31920), (16179, 0, 31920), (16185, 0, 0), (16202, 1, 6248), (16208,
    0, 0), (16214, 0, 0), (16227, 1, 7800), (16233, 0, 0), (16239, 0, 31920), (16263, 0, 0), (16285, 1, 7504), (16319,
    1, 7504), (16328, 1, 7800), (16334, 0, 0), (16342, 1, 7700), (16370, 0, 0), (16384, 0, 0), (16389, 0, 0), (16400,
    1, 7700), (16406, 0, 0), (16419, 0, 0), (16430, 1, 7700), (16435, 0, 0), (16442, 1, 7700), (16450, 0, 0), (16462,
    0, 0), (16473, 1, 7700), (16478, 0, 0), (16485, 1, 7700), (16490, 1, 9688), (16556, 0, 0), (16585, 0,
    'room_state'), (16608, 0, 'room_state'), (16614, 0, 'room_state'), (16624, 0, 29236), (16638, 0, 0), (16644, 0,
    'room_state'), (16802, 0, 31920), (16816, 0, 0), (16836, 0, 0), (16893, 1, 16508), (16910, 0, 0), (16927, 0, 0),
    (17003, 1, 16796), (17119, 0, 0), (17125, 0, 31920), (17131, 0, 0), (17144, 0, 0), (17159, 0, 31920), (17173, 0,
    0), (17185, 0, 31920), (17191, 0, 31920), (17197, 0, 0), (17210, 0, 0), (17223, 1, 11656), (17254, 1, 6172),
    (17259, 0, 0), (17265, 1, 5704), (17280, 1, 11244), (17301, 1, 7452), (17327, 1, 0), (17361, 1, 5464), (17375, 0,
    0), (17387, 0, 0), (17394, 1, 5704), (17419, 1, 6172), (17453, 1, 5464), (17482, 0, 0), (17498, 1, 5464), (17522,
    0, 0), (17538, 1, 5464), (17562, 0, 0), (17577, 1, 5464), (17585, 0, 31920), (17591, 0, 0), (17616, 0, 0), (17630,
    1, 5464), (17654, 0, 0), (17670, 1, 5464), (17693, 1, 5032), (17708, 0, 0), (17772, 0, 0), (17836, 1, 10372),
    (17859, 0, 0), (17877, 0, 0), (17890, 1, 4984), (17908, 0, 0), (17949, 1, 6380), (17990, 0, 0), (18006, 1, 5464),
    (18033, 1, 0), (18074, 1, 5464), (18108, 0, 0), (18120, 0, 0), (18151, 1, 5464), (18199, 1, 6380), (18274, 1,
    10784), (18282, 0, 0), (18289, 0, 0), (18300, 1, 7700), (18311, 0, 0), (18318, 1, 7700), (18325, 0, 0), (18332, 1,
    7700), (18337, 1, 9688), (18352, 1, 0), (18440, 0, 0), (18446, 0, 29236), (18505, 0, 0), (18517, 0, 0), (18535, 0,
    0), (18541, 0, 29236), (18570, 1, 3496), (18579, 0, 29236), (18585, 0, 0), (18621, 1, 7504), (18633, 0, 0),
    (18643, 0, 0), (18678, 1, 5464), (18684, 0, 0), (18776, 0, 'room_state'), (18831, 0, 0), (18837, 0, 29236),
    (18845, 1, 7724), (18866, 0, 29236), (18878, 1, 4648), (18899, 0, 29236), (18911, 1, 4648), (18935, 0, 29236),
    (18947, 1, 4648), (18962, 0, 0), (18969, 0, 29236), (18988, 1, 5436), (19016, 0, 0), (19058, 1, 5464), (19078, 1,
    6172), (19086, 0, 0), (19092, 1, 5704), (19101, 1, 6172), (19147, 1, 5464), (19162, 0, 29236), (19168, 0, 0),
    (19193, 1, 0), (19227, 0, 0), (19249, 0, 0), (19263, 1, 4648), (19285, 0, 0), (19331, 0, 0), (19341, 0, 0),
    (19366, 0, 0), (19380, 0, 29236), (19386, 0, 0), (19407, 0, 0), (19419, 0, 0), (19443, 0, 0), (19472, 0, 0),
    (19582, 0, 0), (19630, 1, 0), (19642, 1, 0), (19679, 0, 0), (19684, 1, 0), (19764, 0, 0), (19813, 1, 5420),
    (19821, 0, 0), (19828, 0, 5464), (19890, 0, 0), (19896, 0, 0), (19906, 0, 0), (19939, 0, 0), (19985, 0, 0),
    (20003, 0, 0), (20024, 0, 0), (20039, 1, 4648), (20099, 0, 29236), (20111, 1, 4648), (20132, 0, 29236), (20144, 1,
    4648), (20152, 0, 0), (20165, 1, 0), (20170, 0, 0), (20182, 1, 0), (20188, 0, 0), (20199, 1, 0), (20204, 0, 0),
    (20216, 1, 0), (20221, 0, 0), (20233, 1, 0), (20240, 1, 7820), (20281, 1, 5704), (20316, 1, 5704), (20359, 0, 0),
    (20380, 0, 0), (20387, 1, 11656), (20404, 1, 11244), (20424, 1, 11792), (20533, 0, 0), (20544, 1, 0), (20571, 0,
    0), (20619, 0, 0), (20637, 0, 0), (20666, 0, 0), (20682, 0, 0), (20698, 0, 0), (20706, 1, 5420), (20731, 0, 0),
    (20747, 0, 0), (20757, 0, 0), (20779, 0, 0), (20787, 1, 5420), (20809, 0, 0), (20843, 0, 0), (20852, 1, 11084),
    (20893, 1, 10784), (20944, 0, 0), (21000, 0, 0), (21018, 0, 0), (21059, 1, 7840), (21093, 1, 11084), (21105, 1,
    11792), (21129, 1, 0), (21142, 0, 0), (21148, 0, 29236), (21173, 1, 5464), (21211, 0, 31920), (21226, 0, 0),
    (21294, 1, 16508), (21345, 0, 0), (21351, 0, 0), (21357, 0, 0), (21363, 0, 0), (21378, 0, 0), (21415, 0, 0),
    (21448, 0, 0), (21647, 0, 0), (21996, 1, 6172), (22001, 0, 0), (22007, 1, 5704), (22035, 0, 0), (22055, 1, 0),
    (22074, 0, 0), (22089, 1, 5464), (22113, 0, 0), (22128, 1, 5464), (22150, 1, 5032), (22163, 0, 31920), (22169, 0,
    31920), (22175, 0, 0), (22203, 0, 0), (22217, 1, 5464), (22241, 0, 0), (22257, 1, 5464), (22274, 0, 0), (22341, 0,
    0), (22397, 1, 10372), (22422, 0, 0), (22440, 0, 0), (22453, 1, 4984), (22471, 0, 0), (22512, 1, 6380), (22548, 0,
    0), (22577, 1, 0), (22609, 0, 0), (22630, 0, 0), (22644, 1, 5420), (22677, 1, 11084), (22718, 1, 5464), (22788, 1,
    5464), (22863, 1, 10784), (22908, 0, 0), (22915, 1, 7700), (22920, 0, 0), (22927, 1, 7700), (22954, 1, 0), (22978,
    1, 0), (23099, 1, 6172), (23163, 0, 0), (23169, 1, 5704), (23233, 1, 0), (23313, 1, 5464), (23332, 0, 0), (23337,
    0, 0), (23346, 0, 0), (23351, 0, 0), (23390, 1, 5464), (23418, 0, 0), (23433, 1, 5464), (23455, 0, 0), (23478, 0,
    0), (23497, 0, 0), (23518, 1, 5464), (23536, 0, 0), (23559, 0, 0), (23580, 1, 6380), (23614, 1, 5032), (23675, 0,
    0), (23704, 1, 10372), (23727, 0, 0), (23745, 0, 0), (23758, 1, 4984), (23777, 0, 0), (23819, 1, 5464), (23859, 1,
    5464), (23910, 1, 10784), (23944, 0, 0), (23951, 1, 7700), (23958, 0, 0), (23965, 1, 7700), (23970, 1, 9688),
    (24209, 2, 0), (24218, 0, 'home_creator'), (24224, 0, 'home_build_pos'), (24233, 1, 0), (24243, 0,
    'home_creator'), (24251, 0, 'home_build_type'), (24329, 1, 0), (24346, 0, 'home_gear'), (24357, 0, 'home_gear'),
    (24391, 0, 'home_creator'), (24397, 0, 0), (24421, 1, 0), (24471, 1, 0), (24509, 0, 0), (24559, 1, 0), (24600, 0,
    'home_face_span'), (24617, 1, 0), (24641, 0, 'home_face_worn'), (24660, 0, 'home_creator'), (24671, 0, 0), (24679,
    0, 'home_faces'), (24689, 0, 0), (24767, 2, 0), (24790, 0, 'home_creator'), (24842, 0, 'home_creator'), (24853, 1,
    0), (24870, 1, 0), (24911, 1, 0), (24921, 0, 'home_creator'), (24927, 0, 'home_creator'), (24935, 0,
    'home_creator'), (24944, 0, 'home_creator'), (24953, 0, 0), (24958, 2, 0), (24964, 0, 'home_creator'), (24979, 0,
    'home_creator'), (24987, 0, 'home_creator'), (25006, 0, 0), (25011, 0, 'home_creator'), (25029, 0,
    'home_creator'), (25037, 1, 0), (25057, 0, 'home_creator'), (25066, 0, 'home_creator'), (25076, 0,
    'home_creator'), (25093, 0, 'home_creator'), (25106, 0, 'home_build_pos'), (25121, 1, 0), (25145, 1, 0), (25165,
    0, 'home_creator'), (25174, 0, 'home_creator'), (25237, 0, 'home_creator'), (25247, 0, 'home_creator'), (25259, 0,
    'home_creator'), (25293, 2, 0), (25314, 2, 0), (25324, 2, 0), (25329, 2, 0), (25357, 2, 0), (25401, 0,
    'home_creator'), (25408, 0, 0), (25419, 2, 0), (25467, 0, 'home_creator'), (25560, 1, 0), (25566, 0,
    'home_face_span'), (25583, 2, 0), (25597, 0, 0), (25604, 1, 7700), (25620, 0, 'home_build_pos'), (25626, 1,
    16908), (25635, 1, 0), (25641, 1, 0), (25673, 1, 0), (25682, 1, 0), (25754, 0, 'home_creator'), (25808, 1, 0),
    (25844, 0, 'home_build_type'), (25849, 0, 'home_build_text'), (25863, 1, 0), (25871, 0, 0), (25876, 1, 0), (25892,
    1, 0), (25902, 1, 0), (25907, 0, 0), (25912, 1, 0), (25928, 1, 0), (25944, 0, 0), (25949, 1, 0), (25957, 0, 0),
    (25962, 1, 0), (25969, 0, 0), (25982, 0, 0), (25987, 1, 0), (25997, 1, 0), (26004, 0, 0), (26012, 1, 0), (26024,
    0, 0), (26033, 1, 0), (26061, 0, 'home_creator'), (26107, 0, 'home_creator'), (26119, 1, 0), (26126, 0, 0),
    (26138, 1, 0), (26150, 0, 'home_creator'), (26157, 1, 0), (26182, 0, 0), (26206, 0, 'home_creator'), (26214, 0,
    0), (26221, 0, 'home_creator'), (26268, 0, 'home_creator'), (26298, 1, 0), (26324, 1, 0), (26329, 0, 0), (26334,
    1, 0), (26349, 1, 0), (26354, 0, 0), (26359, 1, 0), (26377, 0, 34204), (26390, 0, 'home_build_fields'), (26460, 1,
    0), (26481, 0, 'home_creator'), (26527, 0, 'home_build_type'), (26533, 0, 'home_build_text'), (26546, 1, 0),
    (26555, 0, 0), (26575, 1, 0), (26587, 1, 0), (26594, 1, 0), (26599, 0, 0), (26604, 1, 0), (26616, 1, 0), (26623,
    1, 0), (26665, 0, 'home_creator'), (26703, 0, 0), (26708, 1, 0), (26729, 0, 'home_build_text'), (26734, 1, 0),
    (26744, 0, 'home_creator'), (26756, 0, 0), (26761, 0, 0), (26782, 1, 12524), (26823, 1, 0), (26835, 1, 0), (26960,
    1, 0), (26981, 1, 0), (26995, 1, 16908), (27004, 0, 'home_creator'), (27011, 0, 0), (27019, 1, 0), (27034, 1, 0),
    (27039, 0, 0), (27044, 1, 0), (27059, 0, 'home_creator'), (27078, 0, 0), (27087, 0, 'home_creator'), (27095, 0,
    0), (27131, 1, 0), (27150, 0, 0), (27158, 1, 0), (27166, 1, 0), (27173, 0, 'home_creator'), (27180, 0, 0), (27186,
    1, 0), (27198, 1, 0), (27243, 0, 'home_creator'), (27267, 0, 'home_creator'), (27303, 0, 0), (27308, 1, 0),
    (27314, 0, 0), (27319, 0, 0), (27327, 1, 0), (27333, 0, 'home_creator'), (27343, 0, 'home_creator'), (27359, 0,
    0), (27364, 1, 0), (27384, 1, 0), (27424, 1, 0), (27436, 1, 0), (27448, 1, 0), (27465, 1, 0), (27475, 1, 0),
    (27484, 1, 0), (27542, 0, 'home_creator'), (27559, 0, 'home_creator'), (27580, 0, 0), (27599, 1, 12524), (27626,
    1, 0), (27639, 0, 'home_look'), (27651, 0, 'room_state'), (27664, 0, 'room_state'), (27684, 2, 0), (27692, 0,
    'home_look'), (27699, 1, 0), (27704, 0, 'home_creator'), (27716, 1, 0), (27721, 0, 0), (27729, 0, 'home_creator'),
    (27735, 0, 0), (27744, 0, 0), (27754, 0, 'home_creator'), (27760, 0, 0), (27765, 0, 0), (27776, 1, 0), (27781, 0,
    0), (27788, 1, 7700), (27795, 0, 'home_look'), (27808, 0, 0), (27817, 1, 0), (27825, 0, 'home_look'), (27833, 0,
    'home_creator'), (27839, 0, 0), (27844, 0, 0), (27857, 1, 0), (27864, 0, 0), (27871, 0, 'home_look'), (27879, 1,
    0), (27886, 0, 0), (27893, 0, 'home_look'), (27901, 1, 0), (27908, 0, 0), (27915, 0, 'home_look'), (27923, 1, 0),
    (27928, 1, 9688), (27935, 2, 0), (27943, 0, 'home_look'), (27959, 1, 'career_handler'), (27974, 0, 0), (27986, 0,
    'home_creator'), (27993, 0, 'home_creator'), (27999, 0, 'home_creator'), (28005, 1, 0), (28017, 1, 16796), (28022,
    1, 0), (28036, 1, 'career_handler'), (28049, 0, 'career_loaded'), (28059, 0, 'home_look'), (28063, 0,
    'career_handler'), (28071, 0, 'home_build'), (28075, 0, 27616), (28081, 0, 'home_look'), (28085, 0, 27616),
    (28548, 0, 0), (28552, 0, 0), (28556, 0, 0), (28936, 0, 0), (28940, 0, 0), (28948, 0, 0), (28952, 0, 0), (28960,
    0, 0), (28964, 0, 0), (28972, 0, 0), (28976, 0, 0), (28984, 0, 0), (28988, 0, 0), (28996, 0, 0), (29000, 0, 0),
    (29008, 0, 0), (29012, 0, 0), (29020, 0, 0), (29024, 0, 0), (29032, 0, 0), (29036, 0, 0), (29044, 0, 0), (29048,
    0, 0), (29056, 0, 0), (29060, 0, 0), (29068, 0, 0), (29072, 0, 0), (29080, 0, 0), (29084, 0, 0), (29092, 0, 0),
    (29096, 0, 0), (29104, 0, 0), (29108, 0, 0), (29116, 0, 0), (29120, 0, 0), (29128, 0, 0), (29132, 0, 0), (29140,
    0, 0), (29144, 0, 0), (29152, 0, 0), (29156, 0, 0), (29164, 0, 0), (29168, 0, 0), (29176, 0, 0), (29180, 0, 0),
    (29188, 0, 0), (29192, 0, 0), (34120, 0, 0), (34124, 0, 0), (34128, 0, 0), (34132, 0, 0), (34136, 0, 0), (34140,
    0, 0), (34144, 0, 0), (34148, 0, 0), (34152, 0, 0), (34156, 0, 0), (34160, 0, 0), (34164, 0, 0), (34168, 0, 0),
    (34172, 0, 0), (34176, 0, 0), (34180, 0, 0), (34184, 0, 0), (34188, 0, 0), (34192, 0, 0), (34196, 0, 0), (34200,
    0, 0), (34204, 0, 0), (34208, 0, 0), (34212, 0, 0), (34216, 0, 0), (34220, 0, 0), (34224, 0, 0), (34228, 0, 0),
    (34232, 0, 0), (34236, 0, 0), (34240, 0, 0), (34244, 0, 0), (34248, 0, 0), (34252, 0, 0), (34256, 0, 0), (34260,
    0, 0), (34264, 0, 0), (34268, 0, 0), (34272, 0, 0), (34276, 0, 0), (34280, 0, 0), (34284, 0, 0), (34288, 0, 0),
    (34292, 0, 0), (34296, 0, 0), (34300, 0, 0), (34304, 0, 0), (34312, 0, 0), (34320, 0, 0), (34328, 0, 0), (34336,
    0, 0), (34344, 0, 0), (34352, 0, 0), (34360, 0, 0), (34368, 0, 0), (34376, 0, 0), (34580, 0, 0), (34636, 0, 0),
    (34640, 0, 0), (34692, 0, 0), (34696, 0, 0), (34748, 0, 0), (34792, 0, 0), (35464, 0, 0), (35468, 0, 0), (35472,
    0, 0), (35476, 0, 0), (35480, 0, 0), (35484, 0, 0), (35488, 0, 0), (35780, 0, 0), (35784, 0, 0), (35788, 0, 0),
    (35792, 0, 0), (36900, 0, 0), (36904, 0, 0), (36908, 0, 0), (36912, 0, 0), (36916, 0, 0), (37068, 0, 0), (37072,
    0, 0), (37076, 0, 0), (37080, 0, 0), (37084, 0, 0), (37088, 0, 0), (37092, 0, 0), (37096, 0, 0), (37100, 0, 0),
    (37104, 0, 0), (37108, 0, 0), (37112, 0, 0), (37148, 0, 0), (37152, 0, 0), (37156, 0, 0), (37160, 0, 0), (37624,
    0, 0), (37628, 0, 0), (37644, 0, 0), (37648, 0, 0), (37664, 0, 0), (37668, 0, 0), (37704, 0, 0), (37708, 0, 0),
    (37724, 0, 0), (37728, 0, 0), (37864, 0, 0), (37868, 0, 0), (37884, 0, 0), (37888, 0, 0), (37904, 0, 0), (37908,
    0, 0)]
)
BODY = bytes.fromhex(
    "8b4c24048b5424088b44240c5589e553565783e4f081ece002000089ce89c38dbc24e0000000b9ff000000668b026685c0740766"
    "ab83c202e2f131c066ab8dbc24e0000000837b1800750789f9e81c0f030089e1e81c6904008b4b10e84cf80e0089c289e1e8ac69"
    "04008b4308894424208b430c8944246489fa89e16a00e88c1c0f00d99c24c0000000f30f108424c0000000f30f100bf30f10d1f3"
    "0f595314f30f10d8f30f59da0f2f5b04760df30f105b04f30f10d3f30f5ed0f30f119c24c00000008d842480000000894424600f"
    "57c00f29000f2940100f2940200f294030f30f1110f30f114814c740280000803fc7403c0000803ff30f1006f30f114030f30f10"
    "4604f30f594b1cf30f5cc1f30f1140348b560889503889fa89e1e80f000000d98424c00000008d65f45f5e5b5dc36a0068d0000f"
    "0068771c0f00c35589e5565783e4f081ec9000000089e1e89c0603008b450889442430834c247002c74424740203030381642478"
    "0680ffff814c24780680000089e06a00506a0831c931d2e89cd202008b4d1ce8dccb02008d750cbf0001030289f883e002ff7446"
    "1c89f883e001ff748614e88ccb020089f883e002ff7624ff74460889f883e001ff3486e84ccb0200c1ef0875cbe8fcc902008d65"
    "f85f5e5dc3b808000000eb05b80600000056508b74240c83c60f83e6f089f1e89c060300834e7002c74674020303038166780680"
    "ffff814e7806800000586a00565031c931d2e89cd202005ec35589e553565783e4f081ec9000000089e1e81c690400b907000000"
    "e84cf80e0089c289e1e8ac6904008b550889e16a00e88c1c0f008d65f45f5e5b5dc36690b800ca0200ffe0905589e55756535191"
    "8b79049231d2897df03955f074228b59088d1cd30fb73339f072120fb77b0239c7720a29f06bc060034304eb0542ebd931c05a5b"
    "5e5f5dc35589e55789d756be00010000539389d829cec1e80881e3ff00ff00c1ef0881e2ff00ff000fafde25ff00ff000fafd181"
    "e7ff00ff000fafc60faff901d3c1eb0801f881e3ff00ff002500ff00ff09d85b5e5f5dc35589e5565389d331c98a140b84d2741f"
    "0fb7344880ca200fbed283ce2039d6750341ebe566833800740a83c002ebd86a0158eb0231c05b5e5dc366905589e5575689d653"
    "89c383ec0885c074138b800c01000031db85c074078b9c90ac0500008b04b53000000085c0740966833800e9ac00000085db0f84"
    "ac0000000fb7038945f083f820750583c302ebf031c0837df0000f84900000008365ec00bf047100000fb60784c0740439f0751a"
    "8b570489d8e8f802000085c0740c6b45ec0c8b800c710000eb62ff45ec83c70c837dec1675cfbabc6d000089d8e8f8020000928b"
    "45f083c82085d2740b83f866750683c30893eb1d83f87475f80fb7430283c82083f86f75ec66837b042075e583c306ebe00fb710"
    "83fa20750583c002ebf385d2ba000000000f44c25a595b5e5f5dc39031d285c0750ac383c92083f96e740b420fb70c5085c975ef"
    "eb350fb74c500283c92083f96675e80fb74c500483c92083f96c75db85d2740866837c50fe2075cf668b4c500681e1dfff000075"
    "c2eb0331c0c36a0158c3669089c10fb70083c82083f86d75410fb7410231d283c82083f879753d5589e557565331db8b149d846f"
    "000031f68a043284c0741f0fb73c710c20460fbec083cf2039c774e84383fb0375d931d2eb0431d2eb065b925e5f5dc392c36690"
    "5589e58b55085d89d00fb6ce25ff00ff0081e2000000ff69c0ed00000069c9ed000000c1e80825ff00ff0081e100ff000009c805"
    "1313130009d0c390559289e583ec1052d9054c7b0000d84d08c745fc0000803fa17c00000083e003d95df0d905507b0000d84d0c"
    "d95df4d9048524720000d95df8e8fcffffff5a91b8e0cb0200ffd08d4df0b870ca0200ffd0c9c3905589e557975689d65389cb8d"
    "8554ffffff81eca000000050e8fcffffffff750cff750897e818050000ff750cff751096e818050000ff7514ff750893e8180500"
    "008b4518ff7514ff7510e81805000083c424e85c0200008d65f45b5e5f5dc39055ba000000ff89e557565389c383ec0881e3ffff"
    "ff00d9450c89de89dfd8650881ce000000a081cf000000e0d80d547b0000d84508d95df0d94514d86510d80d587b0000d84510d9"
    "5dec6a6e59e8a4020000d94508d9450c25ffffff0089c10d000000d0dff1762b5191ff751497ff75f0ff75105289dad91c24e86c"
    "05000089d989da53ff75ecff750c96ff7510ff7508eb2addd85089faff751489d8ff7508ff7510ff75f0e86c05000089d989f253"
    "ff75ecff750893ff7510ff750ce86c05000083c4288d65f45b5e5f5dc36690905589e55789d75696538d8554ffffff81ecb80000"
    "0050e8fcffffff31c0d94514d8650cd99d3cffffff5b31db660fbe900c720000d9055c7b0000d9c06689954cffffffde8d4cffff"
    "ffd9e8dce1d9c9d84d18d99d48ffffffd9c96a045a29c283fb04660fbe820c7200006689854cffffffde8d4cffffffdee9d84d18"
    "d94514d8e1d99d4cffffff7f0bd8450cd99d4cffffffeb02ddd8d9854cffffff89fa43d8650cd9bd52ffffffd9853cffffffd83d"
    "607b0000668b8552ffffff80cc0c66898550ffffff89f0dec9d9ad50ffffffdfbd40ffffffd9ad52ffffff8b8d40ffffffe8a402"
    "0000d98548ffffff898540ffffffffb54cffffffd8450852d91c24e818050000ffb54cffffffd98548ffffffd86d10518b8540ff"
    "ffffd91c24e81805000083c41083fb0a741583fb0489d80f8ef7feffff6a095829d8e9edfeffffe85c0200008d65f45b5e5f5dc3"
    "5589e5539383ec1c92d94508d95df4d9450cd955e8d94304dce9d86b08d97dfadef9668b55fa80ce0c668955f8ba000000ffd955"
    "ecd905647b0000dec9d805687b0000d96df8df7de0d96dfa8b4de0e8a4020000d945f4d9056c7b0000dff1761fd945ecd80d707b"
    "0000d82d747b0000d905787b0000decad9e8dee2dec9eb3addd8d945f4d8257c7b0000d80d807b0000d9eed9c9dbf1ddd9763ad9"
    "7dfad945ecd80d847b0000668b55fad82d887b000080ce0c668955f8dec98b13d96df8df7decd96dfa81ca000000ff8b4dece8a4"
    "020000eb02ddd8f30f1045e8f30f104df4f30f11450cf30f114d0883c41c5b5de9180500006690905589e55756bec46d00005393"
    "8d7de483ec306a0459f3a58d7de4d94508d907dbf1dac1ddd9d95de0d9450cd94704dbf1dbd1ddd931f6d955dcd945e0dff1ddd8"
    "0f83c7010000d94510d95dd8d945d8d94514dff1ddd80f86a7010000d94308d94304d8e9d80d8c7b0000d845d8d94514d9c9dbf1"
    "dbd1ddd931c0d95dd489c2d945dcd1fad945e001f2a801dbc9ddd9deac12ac6f0000d80d907b0000d8c1d945d8d805947b0000d9"
    "c9dbf1ddd9760ed945d4dbf1dbd1ddd9d95dd4eb02ddd84083f80475b8d945d8d8e9d905987b0000dcc9d9cad865d4decadf8436"
    "ac6f0000d9c0d8c2d945e0d9c9dbf1ddd9720dd945dcd9c9dbf1dbd1ddd9eb05ddd8d945e0df8436ae6f0000dcc3d945e0d9ccdb"
    "f4dddc7214d945dcd9ccdbf4dbd4dddcd9cbd95dc4d9c9eb12dddbd9c9d9cad9caf30f1045e0f30f1145c4d8c3d945e0d9c9dbf1"
    "ddd97212d945dcd9c9dbf1dbd1ddd9d95dccd9caeb0eddd8d9caf30f104de0f30f114dccdec1d945e0d9c9dbf1ddd97210d945dc"
    "d9c9dbf1dbd1ddd9d95dc8eb0cddd8f30f1055e0f30f1155c8d945c4dff1770cd945ccd945c8dff1ddd8764e8b04b5906f000089"
    "45d0ff75d85292d91c2489d8e8e80700008b55d089d8ff75d8ff75c4e8e80700008b55d089d8ff75d4ff75c8e8e80700008b55d0"
    "89d8ff75d4ff75cce8e807000083c420eb02ddd8f30f105dd4f30f115dd8e949feffff4683fe070f8539feffff8d45f083c70439"
    "f80f85fffdffff8d65f45b5e5f5dc3905589e55789d75696539181ecb4000000d94510d865088b5518d80d587b0000d94514d865"
    "0cd80d9c7b0000d9c9dbf1dbd1ddd9d99d50ffffff6800000041ff7514ff7510ff750cff7508e89c06000083c41485f67438d905"
    "a47b000083ec1089f0d94514d8e1d95c240cd9450cd8c1d95c2408d98550ffffffd84508d95c2404d84508d91c24e8cc05000083"
    "c41085ff7438d905a47b000083ec1089f8d94514d8e1d95c240cd9450cd8c1d95c2408d98550ffffffd86d10d95c2404d86d10d9"
    "1c24e8cc05000083c4108d8554ffffff50e8fcffffff5983a544ffffff006a05d9055c7b00008b8544ffffffd9c05999f7f9660f"
    "be8a0c72000066898d50ffffffde8d50ffffffd99550ffffffd9c96a045929d1660fbe910c72000089c183e1036689954cffffff"
    "de8d4cffffffd9954cffffff7512d9e0d99d4cffffffd9e0d99d50ffffffeb4cddd8ddd883f901742583f902743ef30f10854cff"
    "ffffd98550ffffffd9e0f30f118550ffffffd99d4cffffffeb1ef30f108d50ffffffd9854cffffffd9e0f30f118d4cffffffd99d"
    "50ffffff6a09d905a07b00005ad3ea83e20189d1740dd94508d8c1d99d48ffffffeb0bd94510d8e1d99d48ffffff83e002927510"
    "d8450cbbe2dcd88cd99d40ffffffeb0ed86d14bbbab4b040d99d40ffffff85c989f00f44c785c0742c6aff83fa0119db83e35081"
    "c3a000000083fa015a19c9c1e31883e14683c128e8a402000025ffffff0009d893d905a07b0000d98550ffffffd8c9d88540ffff"
    "ff505089d8d95c2404d88d4cffffffd88548ffffffd91c24e818050000d905a87b0000d98550ffffff93d8c9d88540ffffff5252"
    "d95c2404d9854cffffffdec9d88548ffffffd91c24e81805000083c410ff8544ffffff83bd44ffffff150f854efeffffe85c0200"
    "008d65f45b5e5f5dc36690905589e557565381ec380200008b45088b5d108985d4fdffff8b450c8985d8fdffff8b43108d90b343"
    "2a0083f80b8b34950000000089b5d0fdffff777d85f6747931ff31f683a5e0fdffff00eb3383bddcfdffff7c746383bddcfdffff"
    "200f85c50000008b85e0fdffff83a485f4fdffff008b85d0fdffff03780cff85e0fdffff8b85d8fdffff8b8de0fdffff0fb70448"
    "8985ccfdffff85c00f84b70000008b85ccfdffff837b18008985dcfdffff742a83bde0fdffff7f7594895d108b85d8fdffff8945"
    "0c8b85d4fdffff8945088d65f45b5e5f5de9fcffffff85f67405803e00751a8b85e0fdffff8b8dd8fdffff01c001c8e880040000"
    "9685f6740c0fbe06468985dcfdffffeba78b85ccfdffff83e86183f81977998b85ccfdffff83e8208985dcfdffffeb888b95dcfd"
    "ffff8b85d0fdffffe8640200008b95e0fdffff898495f4fdffff85c00f846bffffff0338e925ffffffd9ee85c90f845602000085"
    "ff0f845202000089bdccfdffffd903d995d8fdffffd94314dec9d995dcfdffffdb85ccfdffffdcc9d9c9d995c0fdffffd94304d9"
    "c9dff17612dcf1d9c9d99ddcfdffffd99dc0fdffffeb04ddd8ddd88b430c83f802750b6bc7fe8985ccfdffffeb1483a5ccfdffff"
    "0083f8037508f7df89bdccfdffffd985d8fdffff31d231c9d84b1cc785f0fdffff0000803f8b85d4fdffffd86804d99dc8fdffff"
    "d995e4fdffffd99de8fdffffd94008d99decfdffff6a008b85d0fdffff83c04050b8a0d202006a08ffd08b4b08b8e0cb0200ffd0"
    "83a5bcfdffff008b85bcfdffff8b9c85f4fdffff85db75168b85d0fdffff8b400c01c00185ccfdffffe9380100006a02bf90cb02"
    "008b85ccfdffffbe70ca020059d985dcfdffff99f7f931d231c98985c4fdffff8b85d4fdffffda8dc4fdffffd8008b0301c0d99d"
    "c4fdffffd985dcfdffffd84b100185ccfdffffd885c4fdffffd99de4fdffffd985d8fdffffd84b14d885c8fdffffd99de8fdffff"
    "ff7354ff7350ffd78d8de4fdffffffd631d231c9d985dcfdffffd84b20d885c4fdffffd99de4fdffffd985d8fdffffd84b24d885"
    "c8fdffffd99de8fdffffff7354ff7358ffd78d8de4fdffffffd631d231c9d985dcfdffffd84b40d885c4fdffffd99de4fdffffd9"
    "85d8fdffffd84b44d885c8fdffffd99de8fdffffff735cff7358ffd78d8de4fdffffffd631c931d2d985dcfdffffd84b30d885c4"
    "fdffffd99de4fdffffd985d8fdffffd84b34d885c8fdffffd99de8fdffffff735cff7350ffd78d8de4fdffffffd6ff85bcfdffff"
    "8bb5bcfdffff39b5e0fdffff0f8f89feffffe85c020000eb10ddd8eb02ddd8c785c0fdffff00000000d985c0fdffff8d65f45b5e"
    "5f5dc3905589e5575653518b7d088b35e80ea9008365f00089fb85f6743f0fb71385d2743883fa20742883fa7c740d89f0e86402"
    "000085c07514eb0583fa207411897d085a5b5e5f5de9fcffffff8b00eb038b460c0145f083c302ebbddb45f0585b5e5f5dc36690"
    "a17c000000d9e85589e583e003ff34851472000083ec10d954240cd9eed9542408d9c9d95c2404d91c24ff751cff7518ff7514ff"
    "7510ff750cff7508e8fcffffff83c42cc9c366905589e58b4d1c8b4518894d185d89c2e96c0500005589e553506a64a10c000000"
    "596aff5ae8a402000068d2ccc860d94508d805a47b000025ffffff005293bad2ccc86081cb000000f089d989d8d955f8d91c2468"
    "00002f44ff75086a00e86c05000068d2ccc86068d2ccc860ff75f86800c0a044ff75086800002f44e8fcffffff83c42c89da53b9"
    "d2ccc860ff75f8b8d2ccc860680040d544ff75086800c0a044e86c0500008b5dfc83c414c9c366905589e581eca4000000d94514"
    "8d8560ffffffd8651050d80d987b0000d99d5cffffffe8fcffffffff7510d9855cffffffd84508508b4518d91c24e8180500008b"
    "451cff7510d9855cffffffd8450c52d91c24e8180500008b4520ff7514ff7508e8180500008b4524ff7514ff750ce81805000083"
    "c424e85c020000c9c36690905589e58b451850505050ff7514ff7510ff750cff7508e8fcffffff83c420c9c35589e5680000ccff"
    "d94508680000ccffd905b07b0000ff7510d8c150d91c24ff750c52d91c24e8fcffffff83c418c9c35589e5680000ccffd9451068"
    "0000ccffd905a47b0000d8c183ec10d95c240cd905a07b0000d9450cd8e1d95c2408d9c9d95c2404d84508d91c24e8fcffffff83"
    "c418c9c35589e581ecb00000008d8560ffffff50e8fcffffffd94514d80db47b000050508b4518d8450cd95c2404d94510d80da0"
    "7b0000d84508d91c24e8180500008b4518d905a87b000052d94514d8c952d86d0cd99d5cffffffd905b87b0000d94510d8c9d995"
    "58ffffffd9cad84d10d86d08d99d54ffffffd84d14d99550ffffffd9855cffffffdee2d9c9d95c2404d98554ffffffdee1d91c24"
    "e8180500008b4518d9855cffffffd88558ffffff5151d95c2404d98554ffffffd88550ffffffd91c24e818050000e85c02000083"
    "c41cc9c35589e5538d855cffffff81eca400000050e8fcffffff5b31dbd905bc7b0000d84d10d99d58ffffffd98558ffffffde0c"
    "9d9a7700005050b8fafafaffd86d0cd95c2404d98558ffffffde0c9d9877000043d84508d91c24e81805000081fbc70000005a59"
    "75c2e85c0200008b5dfcc9c35589e58b451c5d89c2e99c060000669055b9232120f489e58b4518c745180b0a0af48b551c5de904"
    "0b0000905589e5565383ec2c8b7510d945188b451cd9ee85f60f84c50000000fb71e85db0f84be000000d9054c7b0000d94508d8"
    "c98b157c00000083e203d95dccd905507b0000d84d0cd95dd0d9049514720000d95dd4d905d47b0000d84d14d95dd8d8cad9cadf"
    "f1ddd87508ddd8d905c07b0000d95ddc83fb7c740750e8fcffffff5a8945e08b452083fb7cba00000000d905c87b00008945e46a"
    "07580f44c28945e87508ddd8d905c47b0000d95dec8365f00083fb7cd905d07b00007508ddd8d905cc7b00008d45d8d95df45056"
    "8d45cc50e8fcffffff83c40cd80dd87b0000eb06ddd9eb02ddd98d65f85b5e5dc36690905531d289e58b45088b4d0c0fb70c1185"
    "c9740966890c1083c202ebec01d0668320005dc35589e557565383ec3485c08955c00f84bc000000b9fe6d000096ba54585452b8"
    "f02f040068186e0000ffd08d7dc4bae46d000093b8f26d000085db0f45c25057e8fcffffff5650e8fcffffff682e6e000050e8fc"
    "ffffff83c418b8fe6d000085dbb90c6e00000f45c8ba5458545257b8e0490400ffd09385db7457d905947b0000d84d10ff75c0d9"
    "450c83ec10d8c1d905507b0000dcc9d9c9d95c240cd9450cd8e2dec9d95c2408d94508d8c1d9054c7b0000dcc9d9c9d95c2404d9"
    "c9d86d08dec9d91c2453e8fcffffff83c418eb0231db8d65f4935b5e5f5dc39085c00f84ca0000005589e55689d653938b830c01"
    "0000ff7510ff750cff7508e86816000083c40c85c00f859c000000b890912700ffd039c3741fa168fee50039c37416b8b0912700"
    "ffd039c37412a16cfee50039c37574eb07b9346e0000eb05b93e6e000068486e0000ba54585452b8e0490400ffd085c07451d945"
    "10d80d947b00005683ec10d9450cd8c1d905507b0000dcc9d9c9d95c240cd9450cd8e2dec9d95c2408d94508d8c1d9054c7b0000"
    "dcc9d9c9d95c2404d9c9d86d08dec9d91c2450e8fcffffff83c4188d65f85b5e5dc3c3905589e556538b5d0c8b4d0885db790a66"
    "c7012d00f7db83c10283fb097e126a0a89d85e99f7fe5051e8fcffffff91585a6a0a935e996683610200f7fe8d410283c2306689"
    "118d65f85b5e5dc35531c089e5565383c4808b4d080fb714418db578ffffff85d2740c83f83f74076689144640ebe66683a44578"
    "ffffff0089f1b8200f030031dbffd06683bc5d78ffffff0074248d041b01f0e88004000085c0741329d8660fbe141884d274dc43"
    "6689545efeebef43ebd156e8fcffffffd905dc7b0000d84d0c8d65f85b5edec95dc366905589e5538d5de083ec1cff751053e8fc"
    "ffffffff751cff75186a00ff751453ff750cff7508e8fcffffff8b5dfcc9c3905589e5538b45086aff5a85c0742e8b880c010000"
    "85c974248b880c0100000fb70183e83083f80977130fb749028d59d083fb0977076bc00a8d5401d05b925dc35589e5ff7508e8fc"
    "ffffff925883fa25b8775740ff77108b0495b47a000085c07505b8775740ffc9c36690905589e5ff7508e8fcffffff5aba806b5a"
    "ff83f8557712c1e0048b903872000085d27505ba806b5affc992c3905589e556538b5d0853e8fcffffff5e89c20fb6c489d1c1e9"
    "1080f9df76463d80000000773f83c0100fb6ca39c1723553e8fcffffffba000000ff31c9935889d8beff000000d3e80fb6c069c0"
    "22010000c1e80839f00f47c6d3e083c10809c283f91875da8d65f8925b5e5dc35589e5575631f65381ecc0000000d94510d80d94"
    "7b0000d99d40ffffffd94514d80d5c7b0000d99d38ffffff8d8554ffffff31db50e8fcffffff8d0436898550ffffffdb8550ffff"
    "ffd99550ffffffd94508d8e1d99d3cffffffd94508dec1d99d34ffffff58660fbe841ba46e000083fb05d98540ffffff6689854c"
    "ffffff660fbe841ba56e0000de854cffffff66898544ffffff88854bffffffd99d4cffffffd98538ffffffde8d44ffffffd8450c"
    "d9eed98550ffffffdbc9ddd985f6dee9d99d44ffffff742e6a5aba000000ff8b451859e8a4020000970fbe854bffffff6a6459c1"
    "e00899f7f98b55189197e8a402000097eb266a7883fb015919ff83e78081c7c00000006aff8b4518c1e7185ae8a402000025ffff"
    "ff0009c7ffb544ffffff89f843d98534ffffffd8a54cffffff51d91c24e818050000ffb544ffffffd9854cffffffd8853cffffff"
    "5097d91c24e81805000083c41083fb060f8504ffffffe85c02000085f675086a015ee9b9feffff6a0368fcfcfcffd94510d825e0"
    "7b000050d91c24ff7520ff751cd94514d80d947b0000d8450c52d91c24ff7508e8fcffffffddd883c41c8d65f45b5e5f5dc36690"
    "5589e556538b5d188b751cf30f104508f30f104d0cf30f105510f30f105d14f30f10652053e8fcffffff5a83f855770dc1e0048b"
    "803c72000085c0752085dbb8775740ff7517a12000000083e00483f80119c025654a90ff2deef24f00f30f116520f30f115d14f3"
    "0f115510f30f114d0cf30f11450889751c8945188d65f85b5e5de9fcffffff9055ba2e2b2aff89e583ec28d905947b0000b86660"
    "5dffd94514d8c9d955fcd9450cd8c1d955f8d9cad84d10d94508d8c1d955f4d9450cd8e3d955f0d9cad86d08d95decd905a47b00"
    "00dcc3d9cbd95c2410d9cbd8c2d95c240cd9cad8c1d95c2408dce9d9c9d95c2404d86decd91c24e89c060000baece8e6ffff75fc"
    "ff75f8ff75f4ff75f0ff75ec6aff58e89c06000083c4286a0368100e0effd94510d825e47b000050d91c24ff751cff7518ff750c"
    "ff7508e8fcffffffddd883c41cc9c3906affb8546e00005ae9681600006690905589e56affd9450cd94510d945145ad95d108b45"
    "08d95d0cd95d085de9441700006690905589e557565331db83ec308b45088d50ff83fa10770c0568d913008b1c8500000000d945"
    "1485dbd80de87b0000d95dc8d94514d80d947b0000d95dc4747c66833b0074768d75cc31c089d989c70fb7118d5b024066895446"
    "fe0fb7510285d2741e83fa7c740a83f81275de6a115feb0485d2740b66895445cc8d59048d470266836445cc00d945c46a0368fc"
    "fcfcff6a00ff75c856ff7510d8450c50d91c24e8fcffffffddd883c41cd94514d805a47b0000d8450cd95d0ceb848d65f45b5e5f"
    "5dc366905589e58b450883f812770a8b550c891485300000005dc39055b88091060089e5538d9d4bfdffff81ecc0020000ffd083"
    "e3f031d28b0c10890c1383c20481fab002000075efc7834c0200004e4f4e4589d9b880ac0200ffd081c4c00200005b5dc3669090"
    "55a17c00000089e58b55085d89157c000000c39055b88091060089e5ffd05d91b880ac0200ffe0905589e557565381ecd0000000"
    "8b450c8b5d10a308000000b8100000006a08975989de31c0f3a5c705000000000100000083248530000000004083f81375f2ff05"
    "04000000b80000000085c07507832520000000fde8fcffffff8b7310bff07b2ffff7c640000000753f8b430485c07412f7c60400"
    "0000750a50e8fcffffff9758eb268b03bf0000ccffe82804000085c0741689f083e00483f80119ff81e7f07b63ff81ef00003400"
    "a120000000d905f47b0000d99d44ffffff89c283e201a802899538ffffff740cd905007c0000d99d44ffffff893d0c000000f7c6"
    "480000000f859b020000b80000000085c074168b450c8b4d0c8b80000100008d04c18b00a300000000d9ee89f0250001000083bd"
    "38ffffff00898534ffffff7427c1ee05d905887b000083f601d99d40ffffff83e60185c07536d905087c0000d99d40ffffffeb28"
    "83bd34ffffff000f85c3050000d9431831f6d99540ffffffdff1750cd905047c0000d99d40ffffffd9431cd99d3cffffffd98544"
    "ffffffd825247c0000d99524ffffffd9853cffffffdbf2dddadbc9ddd985f6d99d3cffffffd905047c0000d99d28ffffff740cd9"
    "050c7c0000d99d28fffffff30f108544ffffff89bd48ffffff8d8554ffffffc7854cffffff0000c442f30f118550ffffff50e8fc"
    "ffffff8d8548ffffff680000ec42680000c442680040d5446a00e8e00800008d8548ffffffffb544ffffff680000ec42680000a0"
    "426a00e8e008000083c424d905a07b0000d98540ffffffd8e1d99530ffffffd9c9d88528ffffffd9952cffffffd9c0dff2763ed9"
    "05287c0000d98540ffffffffb544ffffffdff1ddd8d905747b0000dbd2ddda680000ec425050d95c2404d91c248d8548ffffffe8"
    "e008000083c410eb04ddd8ddd883bd34ffffff00752fd9853cffffffd825a07b0000ffb544ffffff50d91c24ffb530ffffff8d85"
    "48ffffff680000a042e8e008000083c41085f6742fd98544ffffffd8252c7c0000ffb544ffffff50d91c24680040cb44ffb52cff"
    "ffff8d8548ffffffe8e008000083c410ffb544ffffff8d8548ffffff680000ec42680040d544680040cb44e8e0080000e85c0200"
    "0083c41083bd34ffffff00752c680b0a0affb922201fffffb53cffffff31d231c0ffb540ffffff680000dc426800009042e8040b"
    "000083c41485f6742c680b0a0affb922201fffffb524ffffff31d231c0680040cc44680000dc42ffb528ffffffe8040b000083c4"
    "14f64310400f85af020000680b0a0aff68272524ff680000c442680040d5446a006a00e8fcffffff89f8680000c0426a00680000"
    "57446a00e8cc05000083c428ba121110ff6a605997e8a4020000680000c0426a006800c0a044680040d544e8cc050000680000c0"
    "42e8381200008b430483c41485c0742cf64310047526680000a8426800004442680000064350e8fcffffff83c410d905107c0000"
    "d99d3cffffffeb698b03e82804000085c07454680000ac42bef02f040068000044426800000643e8fcffffffba54585452b9fe6d"
    "000068186e0000ffd683c40c85c0740ed905147c0000d99d3cffffffeb1f685c6e0000ba54585452b90c6e0000ffd685c075ddc7"
    "853cffffff0000c042f6052000000002d905187c0000d99d40ffffff7529837b08007523680000c0416800004842680080c344e8"
    "fcffffff83c40cd9051c7c0000d99d40ffffff8b430885c074396a0268fcfcfcff680000d243680000c041506800004842ffb540"
    "ffffffe8fcffffff83c41cd98540ffffffd825387c0000dee1d99d40ffffff8b430c85c074396a0268c7bfb9ff680000d2436800"
    "00b041506800004842ffb540ffffffe8fcffffff83c41cd98540ffffffd825387c0000dee1d99d40ffffff6a01d98540ffffffd8"
    "a53cffffff68fcfcfcff56d91c246800001042ff336800004842ffb53cffffffe8fcffffff8b431483c41c85c00f84ad0000008b"
    "1385d274280fb73085f674150fb70a31f181e1dfff0000750883c00283c202ebe4668b006639020f8483000000d8853cffffffd9"
    "953cffffffd805447c0000680000ccff6800009442680000d0415050d95c2404d9853cffffffd805687b0000d91c24e8fcffffff"
    "6a0168fcfcfcffd905487c0000d98540ffffffd8e1d8a53cffffff52d91c24680000c041d9853cffffffff7314dec16800004c42"
    "51d91c24e8fcffffffddd883c430eb06ddd8eb02ddd883bd38ffffff00d905087c00007513ddd8d94318d9eedff17508ddd8d905"
    "047c0000d98544ffffffd825247c00008b4508d905307c0000c70000009042d95004d9cad95008d9431cd9eedff1daca83bd38ff"
    "ffff00d9500cd9c17408ddd8d9050c7c00008b450883bd38ffffff00d95810d9cbd958147408ddd8d905047c00008b450883bd38"
    "ffffff00c740200000c042d95818d9501cd95024d9582cd905207c0000751bddd8d94318d9eedff17408d825e47b0000eb08ddd8"
    "d905187c00008b4508f6431010d958287421d8254c7c0000d95024d9580ceb15d905887b000031f6d99d40ffffffe945faffffdd"
    "d88b45088d65f45b5e5f5dc2040066905589e557565383ec30a12000000083e0028945c47411d905007c0000d95de0d905507c00"
    "00eb0fd905f47b0000d95de0d905ec7b0000680e0d0dff31db68272524ff50d91c24680040d544ff75e06a00e8fcffffffff75e0"
    "e838120000a10800000083c41c8365dc008945c8d905547c0000d95de0d9053c7c0000d95dd483fb0174137e236a010fb68b9f6e"
    "000058d3e00945dceb12d905407c0000d95de0d9052c7c0000d95dd4c745d80000000031f60fb6be8c6e00008b4ddc0fa3f97253"
    "8b45c889fae83403000085c0744583ff0c741e83ff0f7419d9055c7c000083ff09d95dd07514d905347c0000d95dd0eb09d90558"
    "7c0000d95dd0ff75d450e8fcffffffd945d8d845e0d845d0dec1d95dd8595f4683fe117598d945d8d865e0d9056c7c0000dff1dd"
    "d8730a4383fb050f8549fffffff6052000000002d905647c0000d95dd07409d905607c0000d95dd0d905f87b000031dbd95dcc0f"
    "b6b38c6e000089f08845d88b45dc8b55d80fa3d00f82870000008b45c889f2e8340300009785ff7478807dd809d9ee7508ddd8d9"
    "05687c0000680000f041ff75d0d845cc52d91c2456e8fcffffff83c41083fe0c741a83fe0f741583fe09d9055c7c00007510ddd8"
    "d905347c0000eb06d905587c0000d845ccd955d86a0168c7bfb9ff6a00ff75d457ff75d050d91c24e8fcffffff83c41cd845e0d8"
    "45d8d95dcc4383fb110f8554ffffff837dc4000f848c00000068080706ffbed46d000068080706ff6800007044680040d5446800"
    "0061446a00e8fcffffff8d7de4689e9a9630689e9a96306800406144680040d54468000061446a00e8fcffffff8d45e46a0459f3"
    "a583c430ff350400000050e8fcffffff8b1d7c000000c7057c00000002000000680000b04168000068446800000c43e8fcffffff"
    "83c414891d7c0000008d65f45b5e5f5de9fcffffff66909055b8fcfcfcff89e55756538b751c8b5d088b7d2083fe02741083fe01"
    "b8c7bfb9ffba847b75ff0f44c2890383fe01ba847b75ffb8b3aaa3ff0f44c28943040f94c085ff0f94c220d085ff0fb6c0894308"
    "74526800002041d905a47b0000baece8e6ffd9451883ec10d8e1d95c240cd905a07b0000d94510d8e1d95c2408d9c9d84514d95c"
    "2404d8450cd91c246aff58e89c06000083c414c703100e0effc74304625a55ff83fe027543d905747c000085ffd94518d8e1d945"
    "14dec2d905a07b0000740cddd8d905707c0000d9c9eb02d9c983ec0cd95c2408d9c9d95c2404d8450cd91c24e8fcffffff83c40c"
    "8d65f4935b5e5f5dc204009055d905b87b000089e550d94510d8c150d95c2404d86d10d91c24ff7508e8fcffffff6a0168c7bfb9"
    "ffd9052c7c000052d9450cd8e1d86508d91c24680000a041ff7514d84508ff751051d91c24e8fcffffffddd883c428c9c3669090"
    "5589e58b4508d940206a01d9057c7c000068b3aaa3ffd8682852d8e1d91c24680000a041d905b87b0000ff750cd840245151d95c"
    "2404d91c24e8fcffffffddd883c41cc9c36690905589e557565383ec348b5d088b7d108b750cd9432885ffd955c00f8485000000"
    "68b3aaa3ffd905b87b0000680000803f6a00d843245151d95c2404d905247c0000dee9d91c24e8fcffffff578d7dc457e8fcffff"
    "ff68706e000050e8fcffffff83c4246a0268b3aaa3ff6a00680000904157d905b87b0000d843245757d95c2404d945c0d825807c"
    "0000d91c24e8fcffffff83c41cd945c0d825847c0000dee1d95dc0eb02ddd885f6747868b3aaa3ffd905b87b000068000080bf6a"
    "00d843245050d95c2404d945c0d825247c0000d91c24e8fcffffff568d75c456e8fcffffff687e6e000050e8fcffffff83c4246a"
    "0268b3aaa3ff6a00680000904156d905b87b0000d843245252d95c2404d945c0d825807c0000d91c24e8fcffffffddd883c41c8d"
    "65f45b5e5f5dc3905589e5538d5ddc83ec20688c7c000053e8fcffffffff750850e8fcffffff68987c000050e8fcffffffba5458"
    "5452b9b8bfe60053b8e0490400ffd083c41885c07457d905c07c0000d84d14ff7518d905c47c000083ec10d83500000000d94510"
    "d8c2d905c87c0000dcc9d9c9d95c240cd94510d8e3dec9d95c2408d9450cd8c2d8c9d95c2404d9c9d86d0cdec9d91c2450e8fcff"
    "ffff83c4188b5dfcc9c366905589e557565383ec0c8b75088b4510d9450c8b7d14d95de885f68945f0740a56e8fcffffff9358eb"
    "05bb0000ccff53536800005c44680040cc44680000dc426800007e44e8fcffffff83c41831c9c745ec0000005089d8d3e80fb6c0"
    "6bc046c1e808d3e083c1080945ec83f91875e6ba0000007031c989d8d3e80fb6c069c096000000c1e808d3e083c10809c283f918"
    "75e4ff75ec526800405b446800e0cb44680000e2426800c07e44e8fcffffff83c41885f6743e8b860c01000085c07434d945e8d9"
    "05d07c0000bab4b4b4ff6aff58dff10f46c28b960c0100005050d91c24680080fc436800a0a54452e8fcffffff83c4146a02e8fc"
    "ffffff837df00093587437680000c041ff75f0e8fcffffff680000c041ff75f0d805dc7c000056680000384251d91c24680000dc"
    "426800a0a544e8fcffffff83c42485ff744e680000d04157e8fcffffffd95df0680000d04157e8fcffffff680000d04157680000"
    "4842d945f0d805e87c000050d91c24d80dc07c0000680000514452d805ec7c0000d91c24e8fcffffff83c428895d088d65f45b5e"
    "5f5de9fcffffff905589e55383ec208365e4008b5d188365e8008b4510c745f400007a44895de083fb018945dc19c0c745f80000"
    "000083e00483c0108945ec8b45148945f08d45dc50ff750cff7508e8fcffffff85db585a742a8b830c01000085c074208b830c01"
    "00006aff680000a8426800004442680000064350e8fcffffff83c4148b45088b5dfcc9c2040066905589e5565383ec188b5d08d9"
    "05fc7c0000d95de8837b34007409d905f87c0000d95de8837b6800d905007d0000d905147d0000740cddd9d90500000000d8e1eb"
    "02d9c9683d3733ff683d3733ff680000264356d91c24680000244350d91c24e8fcffffff83c418837b34007441680000e0416800"
    "000a43680000bc426a0ee8fcffffff680000e0416800000a436800006e446a0de8fcffffff83c420c745f400000a43d9050c7d00"
    "00d95de4eb12d905047d0000d95de4d905087d0000d95df4c745ec0000000031f68b432c39c673198b4328ff75e8ff34b046e8fc"
    "ffffffd845ecd95dec5a59ebe0837b3400d905107d0000d95de074198365f000d945e448d865f4d865ec8945ecdf6decdef9d95d"
    "e031f63b732c0f83810000008b5330b8fcfcfcff39f27414837b3400750939f2b8b3aaa3ff7205b8c7bfb9ff6a01508b43286a00"
    "ff75e8ff34b06800000a43ff75f4e8fcffffff83c41c397330d95dec7529680000ccffd945f4d845ec680000ccff680000274350"
    "d91c246800002243ff75f4e8fcffffff83c418d945f446d845e0d845ecd95df4e976ffffff8d65f85b5e5dc35589e55383ec08c7"
    "45f8000000008b5d088b435085c0747d6a02d9450cd805d87c000068fcfcfcff680000b0425050d91c246800007444e8fcffffff"
    "6a0268b3aaa3ffff75f8d95df46800009041d9450cd805287d000068a07c00005050d95c2404d945f4d82d2c7d0000d91c24e8fc"
    "ffffffddd883c434680000904168a07c0000e8fcffffff585ad845f4d805e87c0000d95df86a01d9450c68c7bfb9ff680000d243"
    "680000c041d805307d0000ff731052d91c24680000c842e8fcffffffddd86a0168fcfcfcffd945f8d82dcc7c000051d955f8d91c"
    "246800006042d9450cd805387d0000ff731450d91c24680000c842e8fcffffffddd88b431883c43885c0742c6a01d9450c68c7bf"
    "b9ffff75f8d805407d0000680000a8415050d91c24680000c842e8fcffffffddd883c41c8b5dfcc9c36690905589e557565381ec"
    "8c0000008b7d0c837f4c00750b31db837f58000f95c3eb036a015bff77248d45c4ff7704ff37ff750850e8fcffffffff7720ff77"
    "1c6800002044ff7724e8fcffffff83c42057e8fcffffff837f1400c745e40000c842d905647d0000d86de8d95d9cd905447d0000"
    "58d95dac74166800003c4357e8fcffffff595ed905487d0000d95dac8b477489c10b4f7c894d900f84da0200008945a431db8365"
    "a800df6da4d83d687d0000d95da43b5f740f83ef000000836598008b7778b8b3aaa3ff895d94df6d94d84da439f3d95d90754668"
    "fafafaffd945acd8056c7d000068000080405050d95c2404d905647d0000d86da4d94590d805f47c0000dcc1d9c9d91c24ff75ac"
    "52d91c24e8fcffffff83c418b8625a55ffd9459089d9d805707d0000c1e104894d94d955906a01d905247d0000506a00508b4770"
    "d91424d845acff34085050d95c2404d91c24e8fcffffffddd883c41cba100e0eff39f3b8c7bfb9ff6a010f44c25043d945a4d825"
    "747d0000508b47708b5594d91c24680000c041d945acd805d87c0000ff74100450d91c24ff7590e8fcffffffddd883c41ce908ff"
    "ffffd97db6d945ac31dbd805787d0000668b45b6d95590d9459cdee180cc0c668945b4d80d7c7d00008b8780000000d96db4df7d"
    "a4d96db683f8048b4da4761f6a0531d25bf7f389c34b74138b577c8d34198d34b683c20539d672038d58fe8d04898945848d1c9b"
    "836594008b4d84394d94720f837f4c000f84c1050000e9220500003b5f7c73ec8b477431f6394778720c399f800000000f94c00f"
    "b6f06a0531d2d905807d00008b4594d9c059f7f185f68955a4da4da489459cd955a4d9c1da4d9cd84590d9559c7446dcc2d9ca68"
    "fafafaff680000c04083ec10d95c240cd905847d0000d8c1d95c2408d9c9d95c2404d905f47c0000dec1d91c24e8fcffffff83c4"
    "18ba6e6359ffb8ada39affeb10ddd8ddd8ddd8ba00000040b800000070d9459cd805887d0000d9558cd945a4d8058c7d0000d955"
    "88d905647d0000d8459cd9559cd945a4d805907d0000d955a4d9cb525083ec10d95c240cd9c9d95c2408d95c2404d91c24e8fcff"
    "ffff53ff978400000083c41c85c0744ad905c47c0000f7ded8350000000019d281cac8c8c8ff5283ec10d905c87c0000d9458cd8"
    "c9d95c240cd9459cdec9d95c2408d94588d8c9d95c2404d84da4d91c2450e8fcffffff83c418ff459443e99dfeffff85dbd905f0"
    "7c00007408ddd8d9054c7d00008b776c8b5f3c83fe01895d8c76088d4301d1e889458c31c031d239d8741789c1c1e104034f3883"
    "7908000f95c1400fb6c909caebe531c0d9459c837d8c09d865ac7711d905947d0000d9c931c0dbf1ddd90f97c085d2752083fe01"
    "772385c07533837d8c0a7641d905107d0000d95da4d905d47c0000eb2bd905507d0000eb2ed905547d0000d95da4d9053c7d0000"
    "d95d94eb26d905287d0000d95da4d905587d0000d95d94eb12d9055c7d0000d95da4d905e07c0000d95d948365a0008b458c8945"
    "9cdf6d9cd945a4d8c9dff27607def9d95da4eb04ddd8ddd8d825987d0000d99570ffffffd905c07c0000dcc9d9c9d99d6cffffff"
    "d84da4d99d68ffffff8b45903b473c0f8387fdffff8b5d9031f6c1e304035f388b430c89857cffffff8b45903b4740750d83bd7c"
    "ffffff010f95c00fb6f08b4f6c8b4590d98570ffffffd9856cffffff83f901dad1ddd931d28365a000f7758cd9558889459c31c0"
    "df6d9c89559c8365a00083bd7cffffff01d8c90f94c083f901d99578ffffffd905987d0000dec1df6d9cd84da4d845acd95584d9"
    "8568ffffffd8c1d95d9cd945a4dec1d99d74ffffffdcc1d9c9d95d80d9ee7608ddd8d905607d00005650ffb574ffffffd86d80ff"
    "75848d55b85151d95c2404d91c2452e8fcffffff83c41885f67435d9059c7d000083ec0cd98574ffffffd8e1d95c2408d94584de"
    "c1d95c2404d98578ffffffd805a07d0000d91c24e8fcffffff83c40cd94580d825a47d0000837b0400d95d84d9ee0f84e0000000"
    "85f67514ddd8837b0c017550c78574ffffffb3aaa3ffeb62837f4400c78574ffffff100e0eff745068100e0eff50d91c24680000"
    "803fd94580d825187d0000ff759c50d91c24e8fcffffff83c414d94580d825a87d0000d95d84eb1e83bd7cffffff02bafcfcfcff"
    "b8c7bfb9ff0f45c2898574ffffffeb02ddd86a02d94588d80dc07c0000ffb574ffffff50d91c24ff7594ff7304ff759cff7584e8"
    "fcffffff83c41c85f6d95d80742d837f4400742768100e0effd94584d825247d00006a0068000080bfff759cd8658050d91c24e8"
    "fcffffff83c414d94580d805e47c000085f674058b45b8eb1e83bd7cffffff02b8b3aaa3ff7410837b0c0119c025141516002d4d"
    "555c00d94588d825347d0000837b08008b13dee1d95d88d9459c7406d825ac7d0000d98578ffffffd805087d0000d95584d9c96a"
    "0150ff7588ff7594525050d95c2404d91c24e8fcffffffddd88b430883c41c85c0743285f6bab3aaa3ff74038b55bc6a01d9459c"
    "52ff7588d805b07d000068000090415051d91c24ff7584e8fcffffffddd883c41cff4590e93cfdffffd905b47d0000d845acd955"
    "a46a0168b3aaa3ff6a00680000a04168a07c000050d91c246800001e44e8fcffffffddd86a0168fcfcfcff6800009442ff7750d9"
    "45acd805147d000052d91c246800001e44e8fcffffffddd88b470c83c43485c074216a0268c7bfb9ff6a00680000a04150ff75a4"
    "6800007444e8fcffffffddd883c41c83659c00d945acd805207d0000d95da48b459c3b474c720f837f58000f841f010000e9e500"
    "00006b759c0cbbfcfcfcff0377488b460885c07f1183f80119db81e31415160081eb4d555c006a01536800008e43680000a041ff"
    "36ff75a46800001e44e8fcffffffddd86a0253680000c041ff7604ff75a46800007444e8fcffffffddd883c434d905d47c0000d8"
    "45a4d95594d905b47d0000d845a4d95590d9c9683d3733ff683d3733ff50d91c24680000744450d91c246800001e44e8fcffffff"
    "83c418b80000ccff837e08000f4fd853d905bc7d000053da4e04ff759450d805b87d0000d91c24ff75906800001e44e8fcffffff"
    "83c418ff459cd945a4d805c07d0000d95da4e904ffffffd945ac31dbd805647d0000d95da4d945acd805b47d0000ff775c50d91c"
    "2468000074446800001e44e8fcffffff83c4103b5f58721c8b470885c00f8491000000508d45c450e8fcffffff585ae980000000"
    "6bc34e8365b0008945ac8b4754df6dacd845a4d955ac6a0168c7bfb9ff680000ac43680000c041d805c47d0000ff349856d91c24"
    "6800001e44e8fcffffffddd88b476083c41c85c074306a01d945ac68b3aaa3ff680000ac436800009041d8051c7d0000ff349851"
    "d91c246800001e44e8fcffffffddd883c41c43e95fffffff8d65f45b5e5f5dc360e8fcffffff61a1b426aa006815d31400c36690"
    "5589e5538b4a108b5a146683200085c974196683390074135150e8fcffffff92c702200000008d42025a5985db74095350e8fcff"
    "ffff5a598b5dfcc9c36690905589e557565381ecfc09000089850cf6ffff91b8d0e20600ffd08bb50cf6ffffc78518f6ffff0300"
    "0000898508f6ffff8b850cf6ffff8b80000100008d04c68b108d82a05aa9ff3dff430000765481fa80ed56000f94c081fa10f456"
    "000f94c108c8753481faa0fa5600742c81faa0eb56000f94c081fa30f256000f94c108c881fac0f856000f94c208d00fb6c001c0"
    "898518f6ffffeb0ac78518f6ffff010000008b8508f6ffff8db574f9ffff8d9d74f7ffff83a514f6ffff008b80b80600008b0005"
    "9c000000898510f6ffff898500f6ffff8b8510f6ffff8b0885c90f84bb0000008d8110c6a9ff3ddf1100007712bfb000000031d2"
    "f7f78b048500000000eb1081f900265600b8c87d000074038b41708363080083bd18f6ffff0389038973040f94c083bd14f6ffff"
    "070f97c220d00fb6c001c089430c8b0183f8058b4108750dffd05056e8fcffffff5f58eb2effd031d285c074140fb70c5085c974"
    "0c83fa19740766890c5642ebec6b8514f6ffff1a01d06683a44574f9ffff00ff8514f6ffff83c634838510f6ffff0483c31083bd"
    "14f6ffff200f8535ffffff8b8508f6ffff31d28b1d148bcb008b801807000089d9898510f6ffff0fb64335898508f6ffffa1108b"
    "cb008985f8f5ffffb8906d2400ffd0898504f6ffff508d851cf6ffff50e8fcffffff68747e000050e8fcffffff8b531083c410b8"
    "e47d000085d274038b43108b5314bfe47d000085d274038b7b1483bd08f6ffff10bbe47d0000770d8bb508f6ffff8b1cb5588500"
    "00508db5d4f6ffff56e8fcffffff5a5939f089c2740866c70020008d50025752e8fcffffff8dbd4cf6ffff31c06a22bae67d0000"
    "59f3aba1a08bcb00595e85c0899d68f6ffffb8fe7d00000f45c283bd18f6ffff0289854cf6ffff740f83bd04f6ffff008d851cf6"
    "ffff750231c089856cf6ffff8b85f8f5ffffba1a7e0000c78574f6ffff488500008bbd14f6ffffc78578f6ffff04000000c78590"
    "f6ffff01000000898570f6ffff8b8518f6ffff89857cf6ffff8d8574f7ffff898584f6ffff8b8514f6ffff898588f6ffff8b8510"
    "f6ffff89858cf6ffff31c083bd18f6ffff030f94c0406683bdd4f6ffff008985b8f6ffff8d85d4f6ffff0f44c239bd10f6ffff89"
    "8550f6ffff73508b8500f6ffff31c98bbd10f6ffff8b1cb831c00fb614c50486000069d2b000000081c2a024560039d3750f8b3c"
    "c508860000b10189bdfcf5ffff4083f80975d384c9740c8b85fcf5ffff898554f6ffff83bd18f6ffff03740631f631dbeb4ab8a0"
    "3f3400ffd09385db74ee698508f6ffff5c0100008b90b86155008b802c625500899d68f6ffff39c20f95c00fb6f085f6741683bd"
    "54f6ffff00750ac78554f6ffff7e7e00006a015e8bbd14f6ffff39bd10f6ffff73248b8500f6ffff8bbd10f6ffff8b04b83db026"
    "560074073d60275600750783a590f6ffff008d854cf6ffff50ffb50cf6ffffe8fcffffff85f658b8e47d00005a0f84a7000000d9"
    "0500000000d80508000000d80d4c860000d99d08f6ffff680000c04153e8fcffffffd80d4c860000d80554860000d99d04f6ffff"
    "6a02e8fcffffffd90550860000d8050400000093d9950cf6ffff68000000425656d95c2404d90558860000d8ad08f6ffffd8a504"
    "f6ffffd91c246a0ee8fcffffff6800000042ffb50cf6ffffd98508f6ffffd88504f6ffff57d91c246a0de8fcffffff83c42c53e8"
    "fcffffff58b8307e0000506a0ce8fcffffff8bbd14f6ffff5939bd10f6ffff5b730e83bd90f6ffff00b8307e0000741483bd18f6"
    "ffff03b83a7e0000ba487e00000f44c2506a07e8fcffffff58b8e47d000083bd18f6ffff035aba527e00000f44c2506a08e8fcff"
    "ffff68ce7e00006a01e8fcffffff83c410ba5c7e000083bd18f6ffff03b86a7e00000f44c2506a09e8fcffffff68d87e00006a0a"
    "e8fcffffffe8fcffffff83c4108d65f45b5e5f5dc36690905589e55756538d5dd383ec388b7d0c83e3f08b7508d94708d907d9c1"
    "d8e1d9470cd94704d9c1d8e1d98668020000d9054c860000dff1ddd8752ed98660020000d98650020000dee9d87514d91d000000"
    "00d98664020000d98654020000dee9d87518d91d04000000d9050000000089da89f1d83500000000b8d0ba0200d95dc0d9055c86"
    "0000d80d04000000d95dbcd94510d8c0d8f4d99e70020000d9ccc74308000048c2dee5d9ccc7430c00000000c743180050c3c7c7"
    "431c4e4f4e45d91bd9cad95b04d95b10dee9d95b14ffd089da89f1b800bb0200d945c0d80fd91bd945bcd84f04c7430c00000000"
    "c7430800000000d95b04d945c0d84f08d95b10d945bcd84f0cc743180ad7a33cc7431c00000000d95b14ffd083c4385b5e5f5dc3"
    "5589e55756be000000008d7de883ec186a04d90560860000598d45e8f3a5d945e8d8c1d95de8d90564860000d845ecd95decd945"
    "f0d8e1d95df0d86df4d95df4d905d4785500d905d8785500d9c9d95c2404d91c24680080684450686088cb00e8fcffffff83c414"
    "8d65f85e5f5dc39055b8e47d000089e58b550883fa1077078b0495588500005dc36690905589e557565389d381ec20010000898d"
    "04ffffff8b81000100008d04c18b308d42f983f801760e8d65f4b8f0400f005b5e5f5dffe083fa08750d81fec4e956007405e8fc"
    "ffffff89d9b810d31400ffd083fb080f844005000081fec4e956000f851c0500008b8d04ffffffb8d0e20600ffd08bb000070000"
    "8b801807000089b5f4feffff898500ffffff6a08588b8d00ffffff398500ffffff0f438500ffffff8985e8feffff83e8088985f0"
    "feffffb800ff0b00ffd0bae67d0000d90500000000d8256c86000097a1a08bcb0085c0b8fe7d0000d99de4feffff0f45c2d90500"
    "0000008d9514ffffff31dbd82570860000d99de0feffffd90500000000d80508000000d80d4c860000d99dfcfeffff6a0068fc7e"
    "000050ffb504ffffff52e8fcffffff83c41085ff742631d289f98d9d44ffffffb8906d2400ffd05053e8fcffffff68747e000050"
    "e8fcffffff83c410536a006a006a00e8fcffffff680000a543680000b243ffb5fcfeffffe8fcffffff83c41c85ff0f8494000000"
    "8d9d74ffffff89fa89d8e8b03a00006a0368fcfcfcff6800000c446800003842536800001644ffb5fcfeffffe8fcffffffddd80f"
    "b6573583c41cb8e47d000083fa1077078b0495588500005053e8fcffffff8b5720c1ea0383e27fc7002000230083c0045250e8fc"
    "ffffff6a0368c7bfb9ff6800000c44680000e041536800802544ffb5fcfeffffe8fcffffffddd883c42ceb536a0368fcfcfcff68"
    "000007446800003842681a7e00006800001644ffb5fcfeffffe8fcffffffddd86a0368c7bfb9ff6800000744680000c04168167f"
    "00006800802544ffb5fcfeffffe8fcffffffddd883c4386a0168b3aaa3ff6a00680000a04168547f00006800000a43680000c842"
    "e8fcffffffddd8d90500000000d82574860000d995dcfeffff6a0268b3aaa3ff6a00680000a04168627f00006800000a4350d91c"
    "24e8fcffffffddd883c4386a0268b3aaa3ff6a00680000a04168747f00006800000a43ffb5e0feffffe8fcffffffddd868000024"
    "43ffb5e4feffff6800009042e8fcffffff8b9df0feffff83c428d90568860000d99dfcfeffff8b85e8feffff8d50028b85f4feff"
    "ff39c30f83ee01000039d30f83e601000089d9b800ff0b00ffd08d9508ffffffd985fcfeffffd805788600008985f8feffff31c0"
    "399d00ffffff0f94c0d995d8feffff5031c083bdf8feffff000f94c05050d91c24ffb5fcfeffffffb5e4feffff680000904252e8"
    "fcffffff83c418399d00ffffff752ed985fcfeffffd8057c8600005050d95c2404d985fcfeffffd80580860000d91c24680000aa"
    "42e8fcffffff83c40cd985fcfeffff8d4301d805848600008985d4feffff8bb50cffffffd995fcfeffff6a0256680000c0415050"
    "d91c246800000843e8fcffffffddd88b8508ffffff83c41883bdf8feffff008985ecfeffff75296a01506a00680000e041681a7e"
    "0000ffb5fcfeffff6800002443e8fcffffffddd883c41ce9bc0000008b95f8feffff8d8574ffffffe8b03a00008d8574ffffff6a"
    "01ffb5ecfeffff680000d243680000e04150ffb5fcfeffff6800002443e8fcffffffddd883c41cb8c7bfb9ff399d00ffffff0f45"
    "f08b85f8feffff0fb65035b8e47d000083fa1077078b0495588500006a02566800007043680000a04150ffb5fcfeffffffb5dcfe"
    "ffffe8fcffffffddd88b8df8feffff31d2b8906d2400ffd06a02ffb5ecfeffff680000d04150ffb5fcfeffffffb5e0feffffe8fc"
    "ffffffddd883c434f30f1085d8feffff8b9dd4fefffff30f1185fcfeffffe9fbfdffff8bb5f4feffff31c039f2730c8b8df0feff"
    "ff9683e80a29c850ffb5f0feffff8d8514ffffff50e8fcffffff83c40cbae47e000085ffb8ee7e00000f45c2506a07e8fcffffff"
    "85ff5e58750e68e47d00006a08e8fcffffff595b68d87e00006a0ae8fcffffffe8fcffffff585aeb0b8b8504ffffffe8f03a0000"
    "8b8d04ffffffb8702f0f00ffd06a01588d65f45b5e5f5dc38b153c59ac0085d274230fb7080fb70285c0740939c8740583c202eb"
    "f039c80f94c085c90f95c220d00fb6c0c36a0158c36690905589e583ec2cd9052c880000d83500000000c745dc0000a0418b551c"
    "c745f0070000008b4510c745f801000000c745fc000088418955e88b552085c08955ecd94508d8c9d95dd4d90530880000d84d0c"
    "d95dd8d90538880000d84d14d95de0d84d18d95de4d9053c880000d83500000000d95df4d9ee7427668338007421ddd88d55e052"
    "508d45d450e8fcffffff83c40cd90500000000d80d40880000dec9c9c36690905589e55689d65389c351680000f0416800c06444"
    "ff750850e8fcffffff83c41083fb0cd905488800007508ddd8d90544880000d84508d955f46a0168c7bfb9ff6a00680000b04156"
    "6800c0644450d91c24e8fcffffffd8054c880000d845f48d65f85b5e5dc366905589e557565381ec880000008b0d6caaa60085c9"
    "7407a16caaa6008b088b1554aaa600bb3857ac00a150aaa6006a036a0068ffffff006a005231d250b8b03003006a00ffd0a12057"
    "ac00c70508000000010000008b3d2c57ac00898570ffffffd905f852ac00d9eed9c9dff10f97857bffffffd9050055ac00dff1dd"
    "d80f97459cd9055c880000d82d00000000d95d94e8fcffffff680000006068000000606800007a43ff3500000000680000c4426a"
    "00e8fcffffff680a0808ff680e0c0bff6800007044ff35000000006800007a436a00e8fcffffff83c43068d2ccc86068d2ccc860"
    "6800007c43ff35000000006800007a436a00e8fcffffff6a006a00680000c843d9055888000050d90500000000d8e1d91c246800"
    "00854350d91c24e8fcffffffa14459ac0083c4304874068b1d3057ac008b154059ac00b88886000085d27405a14059ac006a0168"
    "b3aaa3ff6800002f44680000b041506800009543680000c842e8fcffffffddd8a13859ac008d75a48945985756e8fcffffff83c4"
    "24689286000050e8fcffffffff759850e8fcffffffa13859ac0083c4106a0239c719c025b7ada6ff2d04030300506a00680000b0"
    "41566800009543ff7594e8fcffffffddd86a0168fcfcfcffd90500000000d8256088000050d91c24680000484253680080b04368"
    "0000c842e8fc47000083c438d9052457ac00d8c0d95d98f30f2c4598a801753468fcfcfcffd90564880000d8c168fcfcfcff6800"
    "80be4350d91c24d80568880000680080a24350d91c24e8fcffffff83c418eb02ddd88a459c32857bffffffd90550880000d95d98"
    "3c0119c089857cffffff83a57cfffffffc8365880083857cffffff208b458831d2ff45880fb698ec8700008b45880fb680ec8700"
    "00898574ffffff89d88b8d74ffffff39c8730c0fb688f48700004001caebea89559cd90500000000d8256c8800008365a000df6d"
    "9cdef9d99d6cffffffd90558880000d95d9cd94598d8058c8800008b8574ffffff39c3d95d8c0f836d0200000fb683f487000083"
    "fb1cd9856cffffff894594da4d94d95d90750cd94598d80570880000d95d8cc74584010000008b8570ffffff39c3741883fb1c0f"
    "94c083bd70ffffff290f94c220d00fb6c089458483fb1d751080bd7bffffff00c7458001000000752683fb2a7518d9050055ac00"
    "31c0d9eed9c9dff1ddd80f97c0894580eb098365800083fb3577178b049d1487000083fb298945940f84c001000085c075426bc3"
    "288b8d7cffffff8bb8744eac008d8408584eac008b00894594e8c84700009685f6753b89f8e8c847000085c00f447d94897d94bf"
    "000000006a01580f44f0eb2231f683fb358b7d947518b89c860000e8c847000085c00f94c00fb6f0eb0431ff31f6837d8400b8fa"
    "fafaff75306bc328d980704eac00b86b6159ffd9eed9c9dff1ddd8771885f6b8191614ff750f83ff0119c02512100f002ddee1e4"
    "0050d90574880000680000c040d9458cd8e183ec10d95c240cd9459cd8e1d84590d95c2408d94598d8c1d95c2404d8459cd91c24"
    "e8fcffffff83c418ba0048000085ffb8000000000f45d085f67412837d840119c025c0bfbfff2d6a707500eb1a837d8400b8100e"
    "0eff750f83ff0119c025353d43002d39404600d9459085ffd82578880000d90554880000740cddd8d90534880000d9c9eb02d9c9"
    "6a03505656d95c2404d91c24d9458cd84598ff7594d9057c880000dcc9d9c95757d95c2404d84d90d8459cd91c24ffd2ddd883c4"
    "1c837d80007447680000ccffd94598d80580880000680000ccff83ec10d95c240cd90584880000d9459cd8e1d84590d95c2408d9"
    "4598d80588880000d95c2404d8459cd91c24e8fcffffff83c418d9459c43d84590d95d9ce979fdffff837d8804740ff30f10458c"
    "f30f114598e906fdffff680e0d0dff68272524ff6800007044ff35000000006800805e446a00e8fcffffff68d2ccc86068d2ccc8"
    "606800005f44ff35000000006800805e446a00e8fcffffff83c430baa0860000680000c8426a0758e8a0480000baaa86000050d9"
    "1c246a0858e8a048000052bab8860000d91c246a0c58e8a0480000bac486000051d91c246a0958e8a0480000bad286000053d91c"
    "246a0a58e8a0480000ddd8e8fcffffff83c4148d65f45b5e5f5dc3905589e55389d38b923801000085d274198b93380100005250"
    "e8fcffffff92c702200000008d42025a598b930401000085d2740f8b93040100005250e8fcffffff5a598b5dfcc9c3905589e557"
    "56965389cb81ec8800000031c06a22598dbd6cfffffff3abc74594c48b0000c7459804000000895d9cff750cff75086890880000"
    "5256e8fcffffffff7518ff7514ff7510ff750ce8fcffffff83c42083fb04740d8d856cffffff50e8fcffffff58c746200000c842"
    "8d65f4965b5e5f5dc3669090559289e557565331db81ec500100008b3d24f6c80083ff03760e6a0689fb58c1eb024b39c30f47d8"
    "8d349d0000000089f8c1e0048b889c11ae00894df031c98b809811ae006a00506800000c448d85e4feffff5068a88800008d85b4"
    "feffffe8644f00008d460c83c4148985a4feffff83a5acfeffff0089f0d905d88b000083e0038985b0feffff89f0da8db0feffff"
    "c1e80229d839f78985a8feffffd99db0feffffdfada8feffffd80ddc8b0000d995a8feffff0f85a1000000d805e08b000068fafa"
    "faff680000204183ec10d95c240cd985b0feffffd805e48b0000d95c2408d985a8feffffd805e88b0000d95c2404d985b0feffff"
    "d805ec8b0000d91c24e8fcffffff68201d1bff680000c04083ec10d985a8feffffd805f48b0000d95c240cd985b0feffffd805f8"
    "8b0000d95c2408d905fc8b0000d885a8feffffd95c2404d985b0feffffd805008c0000d91c24e8fcffffff83c430eb02ddd8d985"
    "a8feffff89f046d805048c0000c1e0048b809c11ae006aff68000038435252d95c2404d985b0feffffd805088c0000d91c2450e8"
    "fcffffff83c41483fe22740e8b85a4feffff39c60f85c2feffff6a065829d850538d85b4feffff50e8fcffffff83c40c8d65f45b"
    "5e5f5dc357928d7c240883e4f0ff77fcd9ee5589e5578dbd70ffffff81ec64010000c785d0feffff90880000a1ecf7c800d995e8"
    "feffffd99decfeffff83a5d8feffff0083a5dcfeffff0083a5e0feffff008985d4feffff31c0c785e4feffffc48800006a2259f3"
    "ab8d8dd0feffffc74598c48b00008d8598feffffc7459c040000008dbdf0feffffc745a001000000c745d801000000515250e8fc"
    "ffffffa1ecf7c8008b800c0100006aff680000a8426800004442680000064350e8fcffffff8d8570ffffff50e8fcffffff8b15ec"
    "f7c80083c4206683a5f0feffff0089f8e81c4f00006a0168fcfcfcffd9050c8c0000d82d0000000050d91c246800003842576800"
    "004e43680000c842e8fcffffffddd88b7dfc83c41cc98d67f85fc390a150f6c80085c00f84230100005589e55756be0000000053"
    "8d7db483ec446a04d905108c0000598d45b4f3a58d5dd383e3f0d945b4d8c1d95db4d945b8d8c1d95db8d945bcd8e1d95dbcd86d"
    "c0d95dc0680000803f680000803f6800d03645506890fdcb00e8fcffffff8d431089dac7431c0000803fb990fdcb00c743080000"
    "8243c7430c0000803fd9eed95310d95318d945b8d845c0d80d148c0000d82d188c0000d80d1c8c0000d905208c0000d8e9d95b14"
    "d9c9d91bd825248c0000d95b0450b8f0bd0200ffd0c7054c00cc009a99993ea150f6c80083c414487516b9a48a0000b8c0db0f00"
    "ffd0c70550f6c800020000008b1de8f7c800be60230f00b9a48a00008a430d8845b38a45b30cf088430dffd6b8c0b93500ffd0b9"
    "907b4e00ffd68a45b388430d8d65f45b5e5f5dc3c36690905589e557565331db83ec108365ec00834df0ffa11829b70031ff8b55"
    "ec8b401c01d08945e80fb6801c0100008945e48b45e439c773318b45e88d04b88b3085f67406807e350374078b45f089deeb1031"
    "d289f1b8906d2400ffd03945f07de98945f04789f3ebc88145ecf4010000817dec803e0000759c85db750e83c410b820a431005b"
    "5e5f5dffe0891de8f7c80089d956689a5400005668b8a43100c35e83c4105b5e5f5dc3905589e5575689d653baa03d0f0081ec14"
    "010000898d04ffffff8b81000100008d04c18b18b8f0400f0081fb3c1757000f45c281fb901f5700898500ffffff750731ff83fe"
    "06744083fe0875766a08b810d3140059ffd0e9b60800006a0089fa8b8d04ffffffb880370f00ffd00fb60dffa9310092a1f0f7c8"
    "00f7c20000000375174783ff04744031d289f9b8b0090700ffd085c075c5ebe90fbae219730340eb048d4408ff31d2f7f1b8e092"
    "31008915f0f7c800ffd0c70544f6c80001000000ebbf83fe07740789f2e9000800006a07b810d3140059ffd081fb3c1757000f85"
    "130400008b8d04ffffffb8d0e20600ffd08bb0000700008b801807000089b5f4feffff8985fcfeffff91b810000c006a015affd0"
    "6a0893583985fcfeffff0f4385fcfeffff8985e8feffff83e80885db8985f0feffff742a0fb6831c0100008db544ffffff5056e8"
    "fcffffff684c89000050e8fcffffff8b830401000083c410eb0431f631c056506800000c4453685e8900006a048b9504ffffff8d"
    "8514ffffff59e8644f00006a0168b3aaa3ff6a00680000a04168748900006800000a43680000c842e8fcffffffddd883c4306a02"
    "68b3aaa3ff6a00680000a041687e8900006800000a436800007444e8fcffffffddd868000024436800007a446800009042e8fcff"
    "ffff83c42885db7569d90500000000d80508000000d80d148c0000d99500ffffff6a0368fcfcfcff6800000744680000684268c4"
    "880000680000dc4353d91c24e8fcffffffddd86a0368c7bfb9ff6800000744680000c041688e8900006800000244ffb500ffffff"
    "e8fcffffffddd883c4388bbdf0feffffd905288c0000d99d00ffffff8b85e8feffff8d50028b85f4feffff39c70f830502000039"
    "d70f83fd0100006a0189f95ab810000c00ffd08d9508ffffffd98500ffffffd8052c8c0000938b85fcfeffff39c7d995e4feffff"
    "0f94c00fb6c05031c085db0f94c05051d91c24ffb500ffffff6800007a44680000904252e8fcffffff8b85fcfeffff83c41839c7"
    "752ed98500ffffffd805308c00005050d95c2404d98500ffffffd805348c0000d91c24680000aa42e8fcffffff83c40cd98500ff"
    "ffff8d4701d805388c00008985e0feffff8bb50cffffffd995f8feffff6a0256680000c0415050d91c246800000843e8fcffffff"
    "ddd88b8508ffffff83c41885db8985ecfeffff751f6a01506a00680000e04168c4880000ffb5f8feffff6800006843e9db000000"
    "8d8574ffffff89dae81c4f00008b85fcfeffff39c7753c681b1816ff6800008040d98500ffffffd8053c8c000050d91c24680000"
    "5643d98500ffffffd805f08b000050d91c246800001c43e8fcffffff83c4188b830c0100006aff6800005042ffb5f8feffff6800"
    "00394350e8fcffffff8d8574ffffff6a01ffb5ecfeffff680000dc43680000e04150ffb5f8feffff6800006843e8fcffffffddd8"
    "8b831401000083c43085c0743c8b85fcfeffff39c7b8c7bfb9ff0f45f08b83140100008b40106a02566800008743680000a04150"
    "ffb5f8feffff6800007444e8fcffffffddd883c41cf30f1085e4feffff8bbde0fefffff30f118500ffffffe9e4fdffff8bb5f4fe"
    "ffff31c039f2730c968bb5f0feffff83e80a29f050ffb5f0feffff8d8514ffffff50e8fcffffff8b8d04ffffffb8d0e20600ffd0"
    "8b8818070000b810000c006a015affd083c40c85c00f851a04000068fe8900006a07e8fcffffff680c8a00006a08e8fcffffff83"
    "c410e9fa03000081fbd81b570075108b8504ffffffe8a8510000e9e203000081fbb01a570075108b8504ffffffe8dc4f0000e9bc"
    "03000081fb901f57000f8598030000a1f0f7c800bbb0913100898500ffffff0fb605ffa931008985f8feffff8b8500ffffffffd3"
    "6a049358398500ffffff0f438500ffffff83e80485db8985fcfeffff74788b7b0431c081ffe70300007666b9e803000089f831d2"
    "f7f1508d8574ffffff50e8fcffffff31d29189f866c7012c0083c1086a645ef7f65a31d25e6a0a5ef7f683c23097668951fa31d2"
    "f7f689d731d2f7f683c730668979fe83c230668951fc68c889000051e8fcffffff5f588d8574ffffff8b5308eb0431c031d28b35"
    "ecf7c8008b0decf7c8008b89040100005052680000dc4356516a028b9504ffffff8d8544ffffff59e8644f00008b85f8feffff8b"
    "b5fcfeffff83e8093985fcfeffff8985f4feffff0f47f083c41485db0f84570100008b7b188b43106a0168fcfcfcff6800801844"
    "6800003042506800004e43680000c842e8fcffffffddd883c41c85ff8b431c740e85c0bad8880000b8f2880000eb0c85c0ba0a89"
    "0000b82c8900006a020f45c268c7bfb9ff83c3286800007043680000a841506800004e436800007444e8fcffffffddd883c41c85"
    "ff742c6a0168b3aaa3ff6a00680000a84168d68900006800008543680000c842e8fcffffffddd883c41ce99700000089bdfcfeff"
    "ffd905408c000083c304da8dfcfeffffd99dfcfeffff6a01d905d48b000068b3aaa3ff6a006800009041ff34bd888a0000476800"
    "008543d885fcfeffff50d91c24e8fcffffff6a0168c7bfb9ff680000c041d905148c0000d843fcd99df8fefffff30f2c85f8feff"
    "ffd805448c0000506800008543d885fcfeffff50d91c24e8fcffffffddd883c43483ff070f8569ffffff68000094436800007a44"
    "6800009042e8fcffffff83c40cc785f8feffff3001000089f3bfb091310089d8ffd7db85f8feffff8d9514ffffff9731c0399d00"
    "ffffff0f94c0d995fcfeffff50d905488c0000d8c16a005050d95c2404d91c246800007a44680000904252e8fcffffff83c41839"
    "9d00ffffff752ed985fcfeffffd8054c8c00005050d95c2404d985fcfeffffd805348c0000d91c24680000aa42e8fcffffff83c4"
    "0c85ff7463d985fcfeffffd805208c00008b4710d995fcfeffff6a01ffb514ffffff6800000744680000d0415050d91c24680000"
    "c842e8fcffffffddd88b47086a02ffb518ffffff6800009643680000a04150ffb5fcfeffff6800007444e8fcffffffddd883c438"
    "8385f8feffff3b4381bdf8feffff430300000f85fdfeffff8b85f4feffff29f050568d8544ffffff50e8fcffffff83c40ceb186a"
    "075a8b8d04ffffff8b8500ffffff8d65f45b5e5f5dffe068188a00006a07e8fcffffff585a680e8a00006a0ae8fcffffffe8fcff"
    "ffff8b8d04ffffffb8702f0f00ffd0595b6a01588d65f45b5e5f5dc3c36690908b90000100008b04d0c366900fb60a84c9740a83"
    "c00242668948feebef66832000c366905791565389d383ec0c85d2790a66c7012d00f7db83c1026a0a31f65f89d831d246f7f783"
    "c230885434ff89da9383fa0977ea89f089ca660fbe5c04ff4883c20266895afe85c075ee01f68d04316683200083c40c5b5e5fc3"
    "83ea0172098a084084c975f9ebf2c3905631c95389d601ce7423668b1c0a6685db741a83f95074158d739f6683fe19770383eb20"
    "66891c0883c102ebd701c8668320005b5ec366908b0d148bcb0031d2e88c6d2400c366906b0504000000480500000000c3669090"
    "e8945e00000fb64001030508000000c1e0050500000000c331d2803db9f50800e9752f8b0dbaf5080080b9bef50800e98d81bef5"
    "0800751a8b89bff508008d44080580780c83750a80780df875040fb6500e92c356538b3089c389f084c0790ce8bc5e00009231c0"
    "85d2742c83e6407412a1000000000fb61031c03b150400000074158b530c6a015885d2740b8a431038020f95c00fb6c05b5ec390"
    "5696a11000000053bb2c9200008a1385c0741983c31480fa0183d800ebef89d8e8f85e000085c0750a83c314803b0075edeb0a8d"
    "46ff85f6740596ebec31db935b5ec39056538b35148bcb008a5e0d83e30fe8bc5e000085c0740e0fb64609c1e00825001f000009"
    "c385db75068a5e1883e30131c00fb794007495000039da74084083f81d75ee31c05b5ec331c0803d62f00800e90f94c0c3669090"
    "8b15148bcb0031c0f6420c40741ae8cc5f00006a01915885c9740d8a420fc0e805f6d819c083c002c366909031c0803dea670e00"
    "e97505a104000000c36690905557975631f65351e80860000089042431c08b1c2439d8745489c2c1ea030fb68a0000000089c283"
    "e2070fa3d1723b31d28b2c952000000085ed741f0fb68a209200000fb79c00000000004dd3fb0fb68a1c92000021d939e9750f42"
    "83fa0475d08d560139fe740c89d640eba56aff47580f44c65a5b5e5f5dc36690b8c0320400ffe0905393b810a404005189d98914"
    "245468a893e7006a205affd089d9e87cce0e005b5bc3669057565383ec408b3d148bcb00833d18000000000fb777068b5f188b47"
    "20750731c0e90e010000c1e310d1e881e300008003250000070009c309f381cb00000080391d3c0000000f84af000000e8986000"
    "0085c00f84a200000089f289e0e8a060000085c075298b47188b5720c1e807c1ea1183e00783e2076bc0648db4102923000089e0"
    "89f2e8a060000085c07490891d3c000000393538000000745e8b0d4400000083f101890d44000000c1e10481c1fc900000e8ec32"
    "0400c7054000000001000000b8b08f0300893538000000ffd08b15440000006a006a00506bc22c89d1c1e10481c1fc9000000548"
    "00000050b8503f04008d542410ffd0833d4000000000741ae89860000085c07411c7052088cb00010000008325400000000031c0"
    "391d3c000000750c31c0833d40000000000f94c083c4405b5e5fc390a10000000085c075106bd04880ba00000000ff740340ebf1"
    "c348750be8945e00000fb6400240c36a0558c390565381ecd0020000e8c4600000833d2088cb000093742485db7512833d180000"
    "00007409833d3800000000750e83252088cb0000b820130900ffd0a1148bcb008364240c00ba0000400083642408008904248364"
    "240400a1b08bcb00c1e01b85db75238b151800000085d274198b153800000085d2740f31d2833d40000000000f95c2c1e21609d0"
    "89e10dff3f000589442410a12c88cb0089442414e8fc1709009685f6743b8d4c242789cb83e3f089d9e87cad0200b96088cb00e8"
    "7cac0200e81c323400b8b0130900ffd0b8f0160900ffd0b800361c00ffd089d9e87cac020081c4d00200005b5ec366905389c3ff"
    "b004010000b8d0313400ffd0d9052c88cb00d88304010000a1100000000fb68024920000d91d2c88cb00e82c333400a12888cb00"
    "d94014d9052c88cb00dff1ddd8720783252c88cb0000ba4088cb00b96088cb00b8f0bd0200d90534000000d9fbd9055088cb00d9"
    "054088cb00d8e1d9054888cb00d8255888cb00d9c3d8cadec3d9c4d8c9dec3d9cad91d4088cb00d9cadec9d8055888cb00d9cade"
    "c9dee9d91d4888cb00685088cb00ffd05bc3669083ec088b44240ce81c600000030500000000b928ceea0089e26689442406e86c"
    "710e0083c408c39085d27505ba888c00005250e8fcffffff585ac3906bd24853930fb6820000000050e8fcffffff9258935be94c"
    "5e000090e9cc5d00006690905557565381ec00100000830c240081ecd802000089442420e80062000089442414e8945e000095a1"
    "148bcb008944241831c083648424004083f82275f58d8424940700008dbc24ac00000031db894424048d84242004000089fe8944"
    "24088b4424048904248b4c2414a10000000039cb0f834f01000083fb100f87460100008b0c24668321008b4c24086683210081e9"
    "74030000894c240c85c0750d89da91e808640000e9dc000000480f85900000000fb6450239c3736b0fb6450101d8c1e0050fb780"
    "1e000000050000000089442410928b44240ce8246400008b0424ba148e0000e8cc5d00008944241c6a015a8b442410e83c5e0000"
    "928b44241ce8cc5d0000ba568c0000e8cc5d00008944241c6a025a8b442410e83c5e0000928b44241ceb168b44240cba8c8c0000"
    "e8246400008b0424ba1a8e0000e824640000eb45ba8c8c000083fb03770e8d141bb8f0970000e83c5e0000928b44240ce8246400"
    "008b149d249000008b0424e82464000083fb0377100fb693ec9700008b442408e8e45d00008b44240c8986841000008b44240889"
    "868810000031c0833d00000000000f45042483a690100000004383c6108304247889867c1000008344240834e9a0feffff85c074"
    "148b15040000008d84248c0f0000e808640000eb11ba348e00008d84248c0f0000e8cc5d00000fb6450231f63905080000007306"
    "e8a45e000096a1108bcb008d9424301100008b4c2414c7442424e08d00008954245c894424488d84248c0f000089442428a10000"
    "0000c744244cec9000008b148504000000c74424500400000089442454894c24608954246485c00f84e200000085f60f84da0000"
    "0083f802750d833d0c000000030f87b30100000fb6461cb30cf6f30fb6d08d8424cc100000e8e45d000066c7002d008d48020fb6"
    "461cf6f30fb6c40fb6d091e8e45d0000ba3f8e0000e8cc5d00000fb6561b81c296000000e8e45d0000ba438e0000e82464000031"
    "c00fb65405088b5c24188b0c9500000000898f941100000fb68a000000000fbe0c0b898f981100008a14166a015980fa047f0a31"
    "c980fafc0f9cc1f7d940898f9c11000083c70c83f80875b58d842440120000c7442470080000008944246ce8845e000089442474"
    "8d8424cc100000894424308b1d0000000085db0f849300000085f60f84f1000000e9d000000083fb070f84890000000fb6450101"
    "d8c1e0050fb7b01e0000008d8600000000890424928b442404e8246400008b442404ba148e00008db0c003000089849ca0120000"
    "89f0e8cc5d00006a015a978b0424e83c5e00009297e8cc5d0000ba568c0000e8cc5d00006a025a978b0424e83c5e00009297e824"
    "640000834424047889b49cbc120000430fb6450239c30f826effffff8d8424a0120000895c247c8b15040000008d9c24fc100000"
    "894424788d8424bc1200008984248400000089d8c7842480000000fc8d0000e808640000eb180fb7561e8d9c24fc10000089d881"
    "c200000000e824640000895c24408b150000000031c085d2740e4ab8788d0000babe8d00000f44c28944242c8d44242450ff7424"
    "24e8fcffffff81c4e01200005b5e5f5dc3669090565389c30fb6c20fb654240c83e30f80fb0375075b5ee9845f000080fb067507"
    "5b5ee9dc5f00008b35148bcb000fb60406d3f821d080fb05750b83f8040f94c00fb6c0eb1a80fb04751583f805740d83f8060f94"
    "c00fb6c001c0eb036a01585b5ec366905557565381ec00100000830c240081ecbc0200008b3d148bcb008944240431c083648408"
    "004083f82275f58b57108d9c24700f000089d885d2740ee84c5e00009266c70220008d42028b571485d27405e84c5e0000668320"
    "000fb6473550e8fcffffff89442428a1100000005980b824920000007522e8845e00008db424b01000009289f0e8e45d0000ba48"
    "8e0000e82464000089742428a1108bcb008b2d14000000895c240c8d9c2490000000c7442408748e00008944242ca110000000c7"
    "442430cc9000008944243848c744243408000000c744243c01000000896c24480f85f7000000e80860000085c00f84ea00000089"
    "d931f689f2b804920000890c24e83c5e00009289d8e8246400008b14b5200000008b04b51c91000046e83c5e0000928d83740300"
    "00e8246400008b0c248d837403000089998410000083c33483c11089817810000083fe0475a98d8424141100008b35300000008d"
    "9c2424100000c744247c0400000089442478a11c00000089f289b424840000008984248800000089d889ac2480000000c784248c"
    "000000d0630000e8e45d00004eb95c8c0000ba628c00000f44d1e8cc5d00008b153800000085d2741b833d400000000075120fb7"
    "4f0639ca740aba4d8e0000e824640000895c2410e9d400000089df31ed89e8e8405f00009685f60f84880000008d837403000089"
    "04248a0683e00ffec8751b8b760889d88b5670e84c5e0000ff5608928b0424e84c5e0000eb2e8b560489d8e8246400008a46038a"
    "4e028a5601508a06e8ac6800005a928b4608e83c5e0000928b0424e8246400008b042445899f8410000083c33483a78c10000000"
    "83c71089877810000083a7801000000083fd110f8568ffffff8d842414110000833d1000000000896c2444894424407509833d14"
    "00000001760ac744244c01000000eb0dc74424108c8e00008364244c008d44240850ff742408e8fcffffff81c4c41200005b5e5f"
    "5dc3669057565389cb89d189d8e8c05d000083f906960f94c081fe00000000751d84c07419833d08000000000f846e0100008325"
    "0800000000e94901000083f9070f8502010000e80cd3140089d881fe000000007511e810690000a11000000083f801751eeb0ce8"
    "2c640000bac68e0000eb2d833d1400000003bab88e0000761febe9bab88e000085c07514833d1400000002bad48e0000b8b88e00"
    "000f43d06a0758e8f463000068388f00006a0ae8fcffffff5881fe000000005ab8000000006a01bade8e00000f45d058e8f46300"
    "0031d281fe000000007514833d1800000000baec8e0000b8028f00000f45d06a085831ffe8f46300006a0cba168f00005881fe00"
    "0000000f45d7e8f46300006a03ba208f00005881fe000000000f45d7e8f46300006a09ba2a8f00005881fe000000000f45d7e8f4"
    "630000e8fcffffff89d9e86c2f0f00eb6381fe00000000743e84c0743a6a0689d95ae8fcffffff833d148bcb00007444d9056899"
    "0000d88b0401000083251000000000d80534000000d91d3400000093e818630000eb1d83f908750ce8fcffffffe82c620000eb0c"
    "89ca89d95b5e5fe9fcffffff6a01585b5e5fc390a10000000085c07420813d08000000000000007514c7050800000000000000c7"
    "050800000000000000c36690666f7220006690900000000000000c4400c0a0440040d54400004e43004061440040d54400007044"
    "6c006f0067006f005f00730000006c006f0067006f005f000000460052004d0049004e00490000004c004f0047004f0053000000"
    "6c006f0067006f005f007300330031005f00300000005f003000000048004f004d0045000000410057004100590000006c006f00"
    "67006f000000669033003100000066906c006f0067006f005f00330031005f00300000002000420045004c004f00570000002000"
    "410042004f005600450000000701080c0e0d0f111004050b020306090a66909000060b0b1000050e001e004afd5af5644d794e46"
    "4c004d79436172656572004d79506c617965720000616476616e6365006f666665720066696e616c697a65007369676e2d696e00"
    "73636f7574007461726765747300726567756c617220736561736f6e00616464202f20656469740065646974006d6f6469667900"
    "696e6a7572656420726573657276650072656164790064656372656173650073656c65637400636f6e74696e756500696e637265"
    "617365006c65617665202f2064656c6574650064656c657465006f7074696f6e00706c6179657220636172640068656c70006690"
    "b06e0000b66e0000bf6e00003c3730ff2b2722ff191714ff141210ff191714ff322d28ff1e1b18fff1d88c00860130025c033804"
    "f6040f274200410043004b00000041004400560041004e00430045000000530045004e00440020004f0046004600450052000000"
    "460049004e0049005300480000005300490047004e00200049004e000000530043004f0055005400000054004100520047004500"
    "54005300000053005400410052005400200053004500410053004f004e00000041004400440020002f0020004500440049005400"
    "00004500440049005400000050004c0041004300450020004f004e0020004900520000005200450041004400590000004c004500"
    "530053000000530045004c0045004300540000004d004f005200450000004c00450041005600450020002f002000440045004c00"
    "4500540045000000440045004c0045005400450000004f005000540049004f004e005300000050004c0041005900450052002000"
    "43004100520044000000480045004c00500000000a000000c86e0000bc6f000009000000c96e0000c66f000009000000d16e0000"
    "d66f000009000000d76e0000ec6f000009000000e06e0000fa6f000009000000e86e00000a70000009000000ee6e000016700000"
    "09000000f66e00002670000007000000056f00004070000007000000106f00005670000007000000156f00005670000007000000"
    "1c6f000060700000070000002c6f00007870000007000000326f000084700000070000003b6f00008e70000007000000426f0000"
    "8e700000080000004b6f00009c70000008000000546f0000a670000008000000636f0000c4700000080000006a6f0000d2700000"
    "00000000716f0000e2700000000000007d6f0000fa7000000026475c646690900000a0410000204100008040000000400000f041"
    "000060410000c040000040400040d5447f56ffff6444caffffffffff787878ff593effff462ccbffd2cac3ff847b74ffff476cff"
    "c93352ff19ace0ff1d6d89ffff6628ffd05413ff5830feff4626c9ffffb323ffcc8916ffd2cac3ff847b74ff3667ffff1b4ce2ff"
    "ee8c56ffbc6f44ff376affff2756e9ffffffffff787878ffe47226ffad5d11ff939480ff747565ffe07833ffad6020ff215ce9ff"
    "1a49b8ffe29d1effb27c17ffd2cac3ff847b74ff5d802eff496524ff12b6ffff1a6b8effe67227ffb55e0bffd2cac3ff847b74ff"
    "d6bc28ff978715ff2ca9e0ff286c8aff613dffff4a29e9ff12b6ffff1a6b8effbbb116ff938b11ff215ce9ff1a49b8ffff59a4ff"
    "c6427aff2fc6ffff266d88ffe47626ffad5d12ff5830feff4626c9ffa4ebffff72a1b6ff72a1b6ff5a7f90ffef5b31ffc54b1eff"
    "5f41f6ff4b33c2ff678f1cff517116ffffffffff787878ffffffffff787878ffd2cac3ff847b74ff837600ff675d00ffd2cac3ff"
    "847b74ff4ddaffff787878ffd2cac3ff847b74ffff6e2fffd45612ff00d1ffff0f6f85ffffae21ffc68615ff0ec2ffff176d8aff"
    "342cffff1c13d0ff74bfe0ff496f80fff78d22ffc26f1bff7eda30ff64ac26ff5f40ffff472bcbffffffffff787878ffd29d56ff"
    "a57b43ff2e2effff2424c9ff4240d6ff322fa9ff12b6ffff1a6b8eff255bffff1d48d2ffffffffff787878ff0000000000000000"
    "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000462fffff3725eeffd7992cffaa7923ff"
    "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "74db33ff42801bff0000000000000000db9622ff805610ff0000000000000000db5d36ff80331cff0000000000000000dbbca1ff"
    "806d5dff00000000000000005594dbff2f5480ff0000000000000000db5f57ff803530ff000000000000000074db33ff42801bff"
    "00000000000000002c8cdbff165080ff000000000000000035db7bff1c8046ff0000000000000000583ddbff312180ff00000000"
    "00000000db30cbff801976ff0000000000000000db3d2aff802015ff0000000000000000db8e65ff805138ff0000000000000000"
    "223ddbff102080ff0000000000000000dbd42fff807b18ff0000000000000000dba148ff805d27ff0000000000000000dba432ff"
    "805e1aff00000000000000001f57dbff0e3080ff0000000000000000db6f33ff803f1aff00000000000000002382dbff114a80ff"
    "00000000000000002c2cdbff161680ff000000000000000000000000000000000000000000000000db5d58ff803431ff00000000"
    "00000000412cdbff231680ff0000000000000000dbc184ff80704bff0000000000000000db7856ff80442fff0000000000000000"
    "3939dbff1e1e80ff000000000000000087db44ff4d8025ff0000000000000000db7d51ff80472cff000000000000000059db2cff"
    "318017ff0000000000000000db7a44ff804525ff0000000000000000db9475ff805542ff000000000000000023b7dbff116a80ff"
    "0000000000000000db40d0ff802279ff00000000000000003d84dbff214b80ff00000000000000002a04f4010504dd00ec06dd00"
    "ec06dd002a04f4012a04f4010907f401ec06dd004c07f4017b07e1017b07e1017b07e1017b07e1017b07e1019e07c401ec06dd00"
    "ba079e01d0076601d0076601d0076601d0076601d0076601d7072501ec06dd00ce07dd00ce07dd00bc03de00bc03de00bc03de00"
    "c6031a012303de00c2035601b7038601b7038601b7038601b70386012303de009f03b6017603dc017603dc017603dc017603dc01"
    "7603dc014503f3012303de00e6fcf401dffcde00a8fcdb0173fcb70173fcb7011ffc1b011ffc1b012efc5801dffcde004cfc8c01"
    "73fcb70173fcb7011ffc1b011ffc1b0119fcde00dffcde00dffcde0010fcf1ff10fcf1ff10fcf1ff23fcceff9cfc74003ffcb0ff"
    "61fc9dff61fc9dff10fcf1ff10fcf1ff07fc1a009cfc740008fc47000dfc74000dfc740061fc9dff61fc9dff61fc9dff9cfc7400"
    "88fc91ffe8fe74006cfe91ff25ff71005cff62005cff62005cff62005cff62005cff62007eff47006cfe91ff98ff2c00abff0a00"
    "abff0a00abff0a00abff0a00abff0a00b2ffdfff6cfe91ffb5ff91ffabff1dffabff1dff6cfe91ff6cfe91ff6cfe91ffabff1dff"
    "62fe1dffa3ffd8fea3ffd8fe92ff9efe92ff9efe92ff9efea3ffd8fe62fe1dff62fe1dff92ff9efe92ff9efe71ff6afe62fe1dff"
    "45ff40fe11ff20fe11ff20fe11ff20fe11ff20fe11ff20fed2fe13fe62fe1dffd1fb13fef2fb1dfff2fb1dffc8fb7100c8fb7100"
    "74f8710097f98bff29f80cfe89f91dff7dfb0cfe98fb1dff98fb1dff97f98bff97f98bff97f98bffa8fb8bffc8fb7100c8fb7100"
    "5903a1ff5903a1ff5903a1ff8203caffca026e009c03fbffab033100ab033100ca026e00ca026e00ca026e00ab033100b4036e00"
    "b4036e0040018fff40018fff40018fffaf028fffca026e0020038fff5903a1ff5903a1ffca026e00ca026e00ca026e0018006e00"
    "40018fff40018fff18006e0018006e0018006e00cbff0cfe40018fff0f010cfe0f010cfe20060cfe20060cfe20060cfe75067100"
    "6b070cfebe077100be077100f6fbf401f6fbf401d6fbde00a0f8f4017ff8de007ff8de00a5030cfea5030cfefa037100f0040cfe"
    "430571003f2397ff3019a7ff8c283effa84000ff9e6600ff522812ff0c3cbcff843a0aff083ebcffa06600ff3c521eff843e00ff"
    "786700ff2e16c4ff787200ff882a52ff60300eff2c404aff843008ff425c12ff464240ff544c00ff322e2cff963a00ffa46600ff"
    "0c08a8ff562e10ff2e18c4ff945e24ff241c6cff0834beff0000000000000000000000000000000000000000000000002a14b0ff"
    "3513c03eefeeee3ecdcc0c3f6666e63e0ad7233c00008043000000430000804100000c44000060420000a042a10eea3a00c0a044"
    "c1091c3b00005042000090420000803e866118400000003f3d0ad73ecdcc0c4000000041000000400000c0400040d5440000a040"
    "0000e040000030416f12833a00007a4570cb4d3f1485203f00004041000088418c25bf3c9a992a4077be1f3d0000a0410000c041"
    "9a99593f0000704400002a4300805e440000c0420000c044008053440040cc443493664434136e440000484300003e430040c944"
    "0000b94434936344000020410000b042000090410000dc4200004842000010420000b0410000d0410000b841000068420000f041"
    "000061440000204200008c420000184200405a4400c06444000080400040bd440000504100001041000070420000824300000042"
    "00008042000058426c006f0067006f005f0000005f003000000066904f0056004500520041004c004c00000000007e440000dc42"
    "0040cc4400005c440000003f00002044efeeee3e00005c44000002440000c04100003842000070420000d0410000484200003042"
    "0000844400007a440000a842000098410000b04100007844000074440000c84200006944000040420000a0420000e0410000bc42"
    "000022430000904100009442008070440000a04000006042000058420000a8410000ce42000030430000a1430080134400009c42"
    "00003c420000f04100007842000000410000c04000006244000084420000c442000008420000a4422b3db53bcdcc344366668443"
    "cdcc2e43666681430000b4420000164400009042000010410000aa42000000420000504200006041000088410000a04100001e44"
    "f5285c40000068420000804250004f005700450052002000520055004e004e0049004e0047000000000045004400490054002000"
    "50004c0041005900450052000000430052004500410054004500200050004c00410059004500520000004e004500570020005000"
    "4c0041005900450052000000540059005000450000004300480041004e004700450000004d004f005200450000004c0045005300"
    "53000000460049004e0049005300480000004e00450058005400000020004f005600520000004c00200041004e00440020005200"
    "3a00200041004e004f005400480045005200200054005900500045002c0020005300450054005300200041004c004c0020005200"
    "4100540049004e00470053000000480045004c00500000004200410043004b000000669045004400490054000000430052004500"
    "410054004500000059004f0055005200200050004c004100590045005200530000004e0041004d0045002c00200042004f004400"
    "59002c002000450051005500490050004d0045004e0054002c00200052004100540049004e0047005300000050004c0041005900"
    "45005200000050004f0053004900540049004f004e0000004f0056005200000042004f0044005900000045005100550049005000"
    "4d0045004e005400000052004100540049004e0047005300000051005500410052005400450052004200410043004b0000004b00"
    "490043004b00450052000000500055004e0054004500520000005700490044004500200052004500430045004900560045005200"
    "000043004f0052004e00450052004200410043004b00000046005200450045002000530041004600450054005900000053005400"
    "52004f004e00470020005300410046004500540059000000520055004e004e0049004e00470020004200410043004b0000004600"
    "55004c004c004200410043004b00000054004900470048005400200045004e00440000004c0049004e0045004200410043004b00"
    "450052000000430045004e0054004500520000004700550041005200440000005400410043004b004c0045000000440045004600"
    "45004e00530049005600450020005400410043004b004c0045000000450044004700450020005200550053004800450052000000"
    "5300500045004500440000004100470049004c004900540059000000410043004300550052004100430059000000410052004d00"
    "200053005400520045004e0047005400480000005200450041004400200043004f00560045005200410047004500000042005200"
    "450041004b0020005400410043004b004c0045000000420041004c004c0020005300450043005500520049005400590000004300"
    "41005400430048000000520055004e00200042004c004f0043004b0000005000410053005300200042004c004f0043004b000000"
    "52004f005500540045002000520055004e004e0049004e0047000000520055004e00200044004500460045004e00530045000000"
    "500041005300530020005200550053004800000043004f0056004500520041004700450000004b00490043004b00200050004f00"
    "57004500520000004b00490043004b0020004100430043005500520041004300590000005300540041004d0049004e0041000000"
    "4400550052004100420049004c0049005400590000004c0045004100440045005200530048004900500000005300430052004100"
    "4d0042004c004500000043004f004d0050004f005300550052004500000053005400520045004e0047005400480000004a005500"
    "4d00500049004e004700000043004f004e00530049005300540045004e0043005900000041004700470052004500530053004900"
    "560045004e004500530053000000410020004f00500045004e005300200054004800450020004b004500590042004f0041005200"
    "44000000410020004e0041004d0045002000540048004500200041004e004e004f0055004e00430045005200530020004b004e00"
    "4f00570020004900530020005300410049004400200049004e0020005400480045002000470041004d0045000000440045004300"
    "4900440045005300200054004800450020004f00520044004500520020004f004600200048004900530020005200410054004900"
    "4e0047005300000048004f004c00440020004c0045004600540020004f005200200052004900470048005400200054004f002000"
    "47004f00200046004100530054004500520000005400480045002000480041004e00440020004800450020005400480052004f00"
    "5700530020005700490054004800000053004b0049004e004e0059002c0020004e004f0052004d0041004c002c0020004c004100"
    "52004700450020004f00520020004500580054005200410020004c00410052004700450000005400480045002000470041004d00"
    "45002700530020004f0057004e0020004600410043004500530000004f004c0044004500520020004f00520020004d004f004400"
    "450052004e0020005300480045004c004c0000003000200047004f00450053002000410052004f0055004e004400200054004100"
    "43004b004c004500520053002c00200039003900200047004f004500530020005400480052004f00550047004800200054004800"
    "45004d0000006690547f00007c7f0000867f00009a7f0000aa7f0000c27f0000d07f0000de7f0000fa7f00001080000028800000"
    "448000005e8000007080000084800000848000009a800000a8800000b4800000c2800000e4800000fc8000000881000018810000"
    "2a81000044810000608100007a81000096810000a2810000b6810000cc810000e881000000820000b48000001482000026820000"
    "3c82000058820000688200007e82000094820000a6820000ba820000cc820000dc820000f4820000030000001283000004000000"
    "3c830000050000009a83000008000000dc830000090000001c8400000d0000004c84000011000000968400000e000000c0840000"
    "02000000ec8400000000003f0000c04100007842000000428988883a000000400000404200003043000080410000204200000c43"
    "000084420000644200001041000004424e0041004d004500000020004f0046002000000020000000540059005000450000004400"
    "45004c004500540045000000530048004900460054000000460049004e004900530048000000430041004e00430045004c000000"
    "43004c00450041005200200041004c004c000000430041005000530020004c004f0043004b000000530050004100430045000000"
    "d2860000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "00000000aa860000e086000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "0000000000000000c4860000f4860000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000b8860000000000000000000000000000000000000000000000000000000000000000000000000000"
    "0000000008870000000f1d2a36669090030202020202020202020202020203040202020202020202020202020406020202020202"
    "020202020204060202020202020202020206669000002044efeeee3e0000a0418c25bf3cdbb68544cdcccc3a00008c4200001842"
    "000020420000ce4300000042000090420000c84200005c430000e0420000d8420000104300006a4300004040000080410000003f"
    "0000da42000060410000d2420000ea4243005200450041005400450020005400450041004d000000430048004f004f0053004500"
    "2000410020004c004f0047004f0000004e004500570020005400450041004d000000669044004f004d0045002000200020004700"
    "5200410053005300000044004f004d004500200020002000540055005200460000004f00500045004e0020004100490052002000"
    "200020004700520041005300530000004f00500045004e0020004100490052002000200020005400550052004600000020005000"
    "4c0041005900450052005300000059004f005500520020005400450041004d00530000005400450041004d000000530054004100"
    "4400490055004d0000004c004f0047004f002c0020004e0041004d0045002c0020005300540041004400490055004d002c002000"
    "50004c00410059004500520053000000200053004500410054005300000049004e0044004f004f00520053002c0020004e004f00"
    "200057004500410054004800450052000000430052004500410054004500000000004200410043004b000000430048004f004f00"
    "5300450000006690410055004700000053004500500000004f004300540000004e004f005600000044004500430000004a004100"
    "4e00000046004500420000004c004f0047004f0000004e0041004d0045005300000050004c004100590045005200530000006690"
    "288a0000308a0000388a0000408a0000488a0000508a0000588a00000000803f8fc2753f6666663f0000803f3d0ad73e04000000"
    "00000000000000000000803fec51783f1f856b3f0000803f9a99993e3333333f6666263f0000000052b81e3f0000000000000000"
    "00000000000000000000000000000000000000000000803f0000803f0000803f0000803fcdcc4cbfcdcc4c3ecdcc0c3f00000000"
    "cdcccc3d000000000000000000000000000000000000000000000000000000000000803f0000803f0000803f0000803f2db25d3f"
    "9a99193f000000bf000000009a99993e000000000000000000000000000000000000000000000000000000000000803f0000803f"
    "0000803f0000803f2db25dbf9a99193f000000bf000000009a99993e000000000000000000000000000000000000000000000000"
    "00000000608a00006a8a00007e890000768a00000000c8420000644300005a430000c24300009843000032430000a8420000c040"
    "0000bf4300009543000038430000b44200808d430000424300004843000000400000003f00805844610bb63d0000f0410000c041"
    "0000304300008442000064420000104100000442000070422549fa420000e04200006c420000484220616e6420002c2000612000"
    "204641434500204641434553002020204845414420494e205448452047414d453a20534841524544006690900000669043555354"
    "4f4d495a4500413a204e4558542c20484953204c4f4f4b53202020423a204241434b00413a2043484f4f534520544845204c4556"
    "454c202020423a204241434b00413a204f50454e2054484520454449544f52202020423a204241434b0052554e4e494e47204241"
    "434b004152434845545950455300413a2043484f4f5345205448495320504f534954494f4e202020423a204241434b0053657420"
    "657665727920726174696e6720796f757273656c662c206c696b6520696e2043726561746520506c617965722e00204c4253004f"
    "564552414c4c2000504c415953204c494b453a200066909048004f005700200047004f004f004400200048004500200049005300"
    "200049004e002000480049005300200046004900520053005400200053004500410053004f004e00000053005400520045004e00"
    "4700540048005300200049004e0020005200450044000000430052004500410054004500200050004c0041005900450052000000"
    "4100520043004800450054005900500045005300000066904c494b45200053455420455645525920524154494e4720594f555253"
    "454c46004e455720504c415945520020202000204c420090204f5652002c2054484953204f4e4520534841524553204120484541"
    "4420494e205448452047414d4500669050004c00410059004500520020004c004f004f004b000000410020004f00500045004e00"
    "5300200054004800450020004b004500590042004f00410052004400000066904300480041004e00470045000000530045004c00"
    "450043005400000054005900500045000000520041004e0044004f004d000000480045004c004d004500540020004f0046004600"
    "0000480045004c004d004500540020004f004e000000500041004700450000005400550052004e000000460049004e0049005300"
    "480000004200410043004b000000669041204241434b55502057484f2048415320544f204541524e20455645525920534e415000"
    "474f4f4420454e4f55474820544f20464947485420464f522041204a4f420048452043414e20535441525420494e204849532046"
    "4952535420534541534f4e004120535441522046524f4d20544845204649525354204441590048414952004845414442414e442c"
    "2048454c4d4554204f464600444f2d5241472c2048454c4d4554204f46460048454c4d455400475541524449414e20434150004c"
    "4546542041524d0052494748542041524d00534c4545564520434f4c4f520090448f0000688f0000878f0000a88f00001a8e0000"
    "4e0041004d00450000004600410043004500000048004100490052000000480045004c004d00450054000000410052004d005300"
    "0000480041004e004400530000004c00450047005300000042004f0044005900000050004f0053004900540049004f004e000000"
    "41005200430048004500540059005000450000004c004500560045004c0000004c004f004f004b00000066903890000042900000"
    "4c90000056900000649000006e9000007a900000849000008e900000a0900000b4900000c09000006d0063004800650061006400"
    "410000006d006300480065006100640042000000f0910000bc910000449100002c910000414e590032312d32320032332d323400"
    "32352b0000669090414e590042414c440042555a5a204355540053484f5254004d454449554d004c4f4e47004355524c5920544f"
    "50004849474820544f50004146524f0054574953545300434f524e524f575300424f5820425241494453004c4f43530054494544"
    "205550004d554c4c4554005448494e4e494e470000669090414e59004e4f4e450053545542424c45004d5553544143484500474f"
    "415445450053484f52540046554c4c004c4f4e4700006690414e590031003200330034003500360000669090534b494e00424541"
    "5244004841495200414745000066909007070f030005080c00030303010105000100000000000000b02656000000000000000000"
    "01000000000000006027560000000000000000000100000000000000c028560000000000000000000100000000000000202a5600"
    "00000000000000000100000000000000d02a56000000000000000000010000000000000070295600000000000000000000000000"
    "000000000000000000000000000000000100000000000000e02c5600000000000000000001000000000000005030560000000000"
    "00000000000000000000000000000000000000000000000003000000c28f0000b0950000000000000000000084090507c78f0000"
    "7497000000000000000000008509001fdc8f0000e497000000000000000000000000000000000000000000000000000000000000"
    "06000000ef8f000054970000000000000000000002530501f68f0000e49700002ef008008b0000000100000000000000f02e5600"
    "00000000000000000100000000000000a02f56000000000000000000010000000000000000315600000000000000000001000000"
    "00000000b03156000000000000000000000000000000000000000000000000000000000001000000000000008036560000000000"
    "00000000420e000303900000b89700000000000000000000420e02030c900000b89700000000000000000000420e040716900000"
    "88970000000000000000000001000000000000002035560000000000000000000100000000000000d03556000000000000000000"
    "00000000000000000000000000000000000000000100000000000000603256000000000000000000010000000000000010335600"
    "00000000000000000100000000000000c03356000000000000000000010000000000000070345600000000000000000000000000"
    "0000000000000000000000000000000001000000000000003037560000000000000000000100000000000000e037560000000000"
    "0000000000000000000000000000000000000000000000000100000000000000902d560000000000000000000100000000000000"
    "302c560000000000000000000100000000000000802b560000000000000000000100000000000000903856000000000000000000"
    "01000000000000004039560000000000000000000000000000000000000000000000000000000000000001000200030007000600"
    "08000b000c000500040009000a000301020c0b0d030306020609030a0307090b0a06090e090f03100e000e080f00669053484f52"
    "54204f52204e4f4e4500445245414453004c4f4e47204c4f43530053484f52542054574953545300425241494453004146524f20"
    "505546460042554e004c4f4e47204c4f43532c204c4947485420454e4453004c4f4e472c20424c41434b004c4f4e472c2042524f"
    "574e004c4f4e472c20424c4f4e44004d554c4c45542c2042524f574e004d554c4c45542c20424c4f4e44004d454449554d204c4f"
    "43530053484f554c444552204c4f43530053484f554c444552204c4f43532c204c4947485420454e4453005354414e44494e4720"
    "5457495354530057494445204146524f0053484f5254204146524f0048494748204355524c532c20424c41434b00484947482043"
    "55524c532c2042524f574e005357455054204241434b2c2042524f574e005357455054204241434b2c20424c4f4e44004c4f4f53"
    "45204355524c532c2042524f574e004c4f4f5345204355524c532c204441524b0052494e474c4554532c20424c41434b004c4f4e"
    "4720574156592c20424c4f4e44004c4f4e4720574156592c2042524f574e004c4f4e472053545241494748542c20524544000090"
    "5354414e44415244005245564f4c5554494f4e005350454544464c45580000904e4f4e4500424c41434b00574849544500006690"
    "5748495445204f52205445414d00574849544500424c41434b005445414d005748495445204f5220424c41434b00009041532053"
    "4c45455645530046554c4c20534c4545564500464f524541524d0055505045522041524d000066904e4f0059455300003d434a50"
    "4c41544520524f554e440041206261636b75702077686f2068617320746f206561726e20657665727920736e61702e004d49442d"
    "524f554e44205049434b00476f6f6420656e6f75676820746f20666967687420666f722061206a6f6220696e2068697320666972"
    "73742063616d702e00464952535420524f554e4445520048652063616e20737461727420696e2068697320666972737420736561"
    "736f6e2e0047454e45524154494f4e414c004120737461722066726f6d20746865206669727374206461792c207769746820636c"
    "656172207765616b6e65737365732e00435553544f4d495a450053657420657665727920726174696e6720796f757273656c662c"
    "207374617274696e672066726f6d207468697320706c617965722e00006690900000003f00006146102b264a40f44b480000c847"
    "a29de54a9a99993f00000943cdcccc3e00b10547cdcccc3d55555544f0eeee3e0000a0430ad7a33b5ef1d53f14ae473f0000803e"
    "000080be9a991940000080403333b33e8fc2753d3333b33f6666e63e8fc2f53d0ad7a33c3333333fcdcc8c3f00007042cdcc4c3f"
    "9a99993e6666a63f"
)
