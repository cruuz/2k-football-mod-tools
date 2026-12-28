"""Fail-first and verification tests for b81 W2 per-player NFL Captain patches."""
from __future__ import annotations

import json
import os
import struct
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_captain_patch as cap
from mod_editor.core import nfl2k5_hair_styles as hair
from mod_editor.core import nfl2k5_music_archive as archive
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

try:
    import unicorn  # noqa: F401
    HAVE_UC = True
except ImportError:
    HAVE_UC = False

RETAIL_XISO = Path(os.environ.get("NFL2K5_RETAIL_XISO", ""))
HAVE_RETAIL = RETAIL_XISO.is_file()
# The RELEASE roster: the main ROST of the beta 81 candidate disc of 12/10 (private, read
# only; override with NFL2K5_B81_RELEASE_ROSTER = a disc image or a roster save).  The captains are resolved against it.
RELEASE_ROSTER = Path(os.environ.get(
    "NFL2K5_B81_RELEASE_ROSTER", ""))
HAVE_RELEASE_ROSTER = RELEASE_ROSTER.is_file()
# The older 11/17 franchise save (private): one captain and 21 former captains of the release roster are not on it.
ROSTER_SAVE = Path(os.environ.get("NFL2K5_SOFTDRINK_ROSTER_SAVE", "/media/user/Storage/2K5-project/beta81/isolated-data/FC3-native-roster.zip"))
HAVE_ROSTER = ROSTER_SAVE.is_file()
NOT_ON_CITED_SAVE = {
    ("Myles", "Garrett"), ("Derek", "Carr"), ("James", "Conner"), ("Justin", "Houston"), ("Charley", "Hughlett"),
    ("Melvin", "Ingram"), ("Marvin", "Jones"), ("Jayron", "Kearse"), ("Denzel", "Perryman"), ("Taylor", "Moton"),
    ("Jerry", "Hughes"), ("Riley", "Reiff"), ("Taiwan", "Jones"), ("Laremy", "Tunsil"), ("Teddy", "Bridgewater"),
    ("Harold", "Landry"), ("Matthias", "Farley"), ("Jimmie", "Ward"), ("Linval", "Joseph"), ("Cam", "Newton"),
    ("Craig", "James"), ("Dylan", "Cole")}


def _load_roster(path: Path):
    from mod_editor.core import nfl2k5_roster_records as rr
    return rr.load_image(path, detect=True) if path.suffix.lower() == ".iso" else rr.load_save(path, detect=True)


def _captain(first: str, last: str) -> dict:
    """The captain table entry for a name (the table carries the record's birth date and club)."""
    rows = [c for c in json.loads(cap.CAPTAINS_PATH.read_text(encoding="utf-8"))["captains"]
            if (c["first"], c["last"]) == (first, last)]
    assert len(rows) == 1, (first, last, rows)
    return rows[0]


def _birth(first: str, last: str) -> int:
    return int(_captain(first, last)["birth"], 0)


def _has_captain(first: str, last: str) -> bool:
    return any((c["first"], c["last"]) == (first, last)
               for c in json.loads(cap.CAPTAINS_PATH.read_text(encoding="utf-8"))["captains"])


TXTR_AT = 0x02F00000             # test memory: the ten captain textures, each a loaded file chunk
TXTR_STRIDE = 0x2000
RESOURCE_GROUPS_VA = 0xB09578    # the game's list of loaded resource groups; the lookup 0x449E0 searches it
TXTR_LOAD_VA = 0x44FC0           # the game's TXTR loader (ecx = the chunk): turns file offsets into addresses


def _texture_object(name: str) -> int:
    """A stand-in descriptor for the tests that only ask who wears which patch; the colour tests load the real textures."""
    return TXTR_AT + 0x800 * cap.TEXTURE_NAMES.index(name)


def _map_textures(mu) -> dict[str, int]:
    """What the game's lookup 0x449E0 returns (it ends with ``mov eax, [eax+0x14]``): the texture's descriptor, whose
    +4 is the picture and +8 the palette.  Checked in a running game on 12/22; +0x14 of it is not a pointer."""
    mu.mem_map(TXTR_AT, 0x10000)
    out = {}
    for name in cap.TEXTURE_NAMES:
        at = out[name] = _texture_object(name)
        mu.mem_write(at, struct.pack("<5I", 0, at + 0x600, at + 0x100, 0x06640B29, 0))
        mu.mem_write(at + 0x100, bytes(1024))
    return out


def _captain_chunks() -> dict[str, bytes]:
    """The ten textures exactly as the build puts them on the disc."""
    outer3 = _retail_outer3()
    template = hair._chunk_span(outer3, hair._chunks(outer3)[hair.DREAD_CHUNK])
    return {name: cap.compile_texture(name, template) for name in cap.TEXTURE_NAMES}


def _load_textures(mu, chunks: dict[str, bytes], stack: int) -> dict[str, int]:
    """Load the disc's textures with the game's own loader and hang them into the game's own resource list.

    A list entry, as read in a running game on 12/22 (the chunk body itself): +0 next, +4 previous, +0xC 'TXTR',
    +0x10 name, +0x14 descriptor.  Descriptor: +4 picture, +8 palette, +0xC format.  Returns the entries."""
    from unicorn import x86_const as x
    mu.mem_map(TXTR_AT, 0x20000)
    done, group = TXTR_AT + 0x1F000, TXTR_AT + 0x1F100
    entries = {}
    for i, (name, chunk) in enumerate(chunks.items()):
        at = TXTR_AT + TXTR_STRIDE * i + 0x60                      # the body starts on a 128-byte line, as in the game
        mu.mem_write(at, chunk)
        mu.mem_write(stack - 0x100, struct.pack("<I", done))
        mu.reg_write(x.UC_X86_REG_ESP, stack - 0x100)
        mu.reg_write(x.UC_X86_REG_ECX, at)
        mu.emu_start(TXTR_LOAD_VA, done, count=10_000)
        entries[name] = mu.reg_read(x.UC_X86_REG_EAX)
        assert entries[name] == at + 32
    order = list(entries.values())
    for i, at in enumerate(order):
        mu.mem_write(at, struct.pack("<4I", (order + [0])[i + 1], ([0] + order)[i], 0, cap.TXTR_TAG))
    mu.mem_write(group, struct.pack("<6I", 0, 0, 0, order[0], 0, 0))
    mu.mem_write(RESOURCE_GROUPS_VA, struct.pack("<I", group))
    return entries


def _bound_texture(mu, material: int) -> dict:
    """What the graphics chip would draw: follow the material's texture binding to the picture and its palette."""
    word = lambda at: struct.unpack("<I", mu.mem_read(at, 4))[0]
    descriptor = word(material + 0x30)
    if not descriptor:
        return dict(descriptor=0)
    from tools import nfl_txtr as tx
    palette = bytes(mu.mem_read(word(descriptor + 8), 1024))
    top = tx.unswizzle_2d(bytes(mu.mem_read(word(descriptor + 4), 64 * 64)), 64, 64, 1)
    return dict(descriptor=descriptor, palette=palette, top=top,
                rgba=[(palette[4 * i + 2], palette[4 * i + 1], palette[4 * i], palette[4 * i + 3]) for i in top])


def _retail_xbe() -> bytes:
    with archive.Disc(RETAIL_XISO, descriptors=()) as disc:
        e = disc.entries["default.xbe"]
        return disc.read(e.size, e.byte_offset)


def _retail_outer3() -> bytes:
    from tools.nfl2k5_playbook_position_recode import OuterImage
    with OuterImage(RETAIL_XISO, writable=False) as oi:
        e = oi.entries[cap.OUTER]
        return oi.read(e.virtual_offset, e.size)


def _scene_from_outer3(outer3: bytes, chunk_idx: int) -> bytes:
    chunks = hair._chunks(outer3)
    return hair.decode_span(hair._chunk_span(outer3, chunks[chunk_idx]))


def _map_xbe(mu, data: bytes) -> None:
    base = struct.unpack_from("<I", data, 0x104)[0]
    count = struct.unpack_from("<I", data, 0x11C)[0]
    table = struct.unpack_from("<I", data, 0x120)[0] - base
    headers = struct.unpack_from("<I", data, 0x108)[0]
    pages = set(range(base >> 12, (base + headers + 0xFFF) >> 12))
    sections = []
    for i in range(count):
        _flags, va, vsize, raw, rsize = struct.unpack_from("<IIIII", data, table + 56 * i)
        pages |= set(range(va >> 12, (va + max(vsize, rsize) + 0xFFF) >> 12))
        sections.append((va, raw, min(rsize, vsize)))
    runs = []
    for page in sorted(pages):
        if runs and runs[-1][1] == page:
            runs[-1][1] = page + 1
        else:
            runs.append([page, page + 1])
    for lo, hi in runs:
        mu.mem_map(lo << 12, (hi - lo) << 12)
    mu.mem_write(base, data[:headers])
    for va, raw, size in sections:
        mu.mem_write(va, data[raw:raw + size])


def _relocate_scene_unicorn(xbe: bytes, decoded: bytes) -> tuple[bytes, int]:
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
    from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_ESP
    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    _map_xbe(mu, xbe)
    scene_va = 0x03000000
    block = struct.pack("<4s7I", b"SCNE", 0, len(decoded), 0, 0, 0, 0, 0) + decoded
    mu.mem_map(scene_va, (len(block) + 0xFFFF) & ~0xFFFF)
    mu.mem_write(scene_va, block)
    mu.mem_map(0x02E00000, 0x1000)
    mu.mem_map(0x02EF0000, 0x20000)
    mu.mem_write(0x02F00000 - 4, struct.pack("<I", 0x02E00000))
    mu.reg_write(UC_X86_REG_ESP, 0x02F00000 - 4)
    mu.reg_write(UC_X86_REG_ECX, scene_va)
    mu.emu_start(0x45BC0, 0x02E00000, count=50_000_000)
    return bytes(mu.mem_read(scene_va + 32, len(decoded))), scene_va + 32


class CaptainPatchDataTests(unittest.TestCase):
    def test_data_files_present_and_valid(self):
        self.assertTrue(cap.available())
        rows = cap.load_captains()
        self.assertGreaterEqual(len(rows), 200)
        # Strictly ascending unique hashes
        hashes = [h for h, _t in rows]
        self.assertEqual(hashes, sorted(set(hashes)))
        # Key 2026 captains present (the key is name + birth date of the intended record)
        by_hash = dict(rows)

        def key(first, last):
            return cap.name_hash(first, last, _birth(first, last))
        self.assertEqual(by_hash[key("Fred", "Warner")], 5)
        self.assertEqual(by_hash[key("Josh", "Allen")], 5)
        self.assertEqual(by_hash[key("Malik", "Willis")], 1)
        self.assertEqual(by_hash[key("Justin", "Jefferson")], 4)
        self.assertEqual(by_hash[key("Brock", "Purdy")], 4)
        self.assertEqual(by_hash[key("Ja'Marr", "Chase")], 2)
        # The Chiefs name captains week by week: Mahomes keeps his years but wears no patch (code 9 = four or more earlier)
        self.assertEqual(by_hash[key("Patrick", "Mahomes")], cap.former_code(5))
        # Traded during the season: this season counts, the patch is gone
        self.assertEqual(by_hash[key("DeForest", "Buckner")], cap.left_club_code(5))
        # Case-insensitive
        self.assertEqual(cap.name_hash("PATRICK", "mahomes", _birth("Patrick", "Mahomes")), key("Patrick", "Mahomes"))
        # The bare name no longer identifies a captain: no table key equals a name-only hash
        for first, last in (("Patrick", "Mahomes"), ("Justin", "Jefferson"), ("Lamar", "Jackson")):
            self.assertNotIn(cap.name_hash(first, last), by_hash)
            self.assertNotEqual(cap.name_hash(first, last), key(first, last))

    def test_every_captain_has_a_birth_date_and_a_club(self):
        doc = json.loads(cap.CAPTAINS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(doc["schema"], cap.CAPTAINS_SCHEMA)
        self.assertEqual(doc["count"], len(doc["captains"]))
        for c in doc["captains"]:
            birth = int(c["birth"], 0)
            self.assertTrue(birth and birth & ~cap.BIRTH_MASK == 0, c)
            self.assertTrue(c["club"], c)
            self.assertEqual(int(c["hash"], 0), cap.name_hash(c["first"], c["last"], birth), c)
        # the two names two roster records share are pinned to their clubs
        self.assertEqual(_captain("Justin", "Jefferson")["club"], "MIN")
        self.assertEqual(_captain("Lamar", "Jackson")["club"], "BAL")

    def test_code_page_fits_and_has_no_self_writes_statically(self):
        page = cap.code_for(cap.PAGE_VA)
        self.assertEqual(len(page), cap.CODE_SIZE)
        # Disassemble body and assert ZERO memory-write instructions target 0x1545000..0x1545FFF
        from capstone import Cs, CS_ARCH_X86, CS_MODE_32
        md = Cs(CS_ARCH_X86, CS_MODE_32)
        for ins in md.disasm(page[:cap.CODE_LIMIT], cap.PAGE_VA):
            if ins.mnemonic == "int3":
                break
            self.assertNotIn("0x1545", ins.op_str.split(",")[0] if "," in ins.op_str else "",
                             f"unexpected write into code page at {ins.address:#x}: {ins.mnemonic} {ins.op_str}")


    def test_every_kit_has_a_colour_and_the_rules_are_reachable(self):
        doc = cap.load_colours()
        # one kit per rule (style 13 for a whole side, 14 at home for the rest): each rule must win somewhere
        won = set()
        for club in range(100):
            for side in "ha":
                for style in range(15):
                    name = cap.scheme_for_kit(f"{club:02d}{side}{style}.iff")
                    self.assertIn(name, doc["schemes"])
        for at, (club, kit, _scheme) in enumerate(doc["rules"][:-1]):
            for style in range(15):
                for side in (0, 0x10):
                    key = side | style
                    first = next(i for i, r in enumerate(doc["rules"])
                                 if r[0] == 0xFF or (r[0] == club and r[1] in (0xFF, 0x80 | side, key)))
                    won.add(first)
        self.assertEqual(won, set(range(len(doc["rules"]) - 1)))
        self.assertEqual(cap.scheme_for_kit("00a0.iff"), "cards_white")
        self.assertEqual(cap.scheme_for_kit("00h6.iff"), "cards_black")
        self.assertEqual(cap.scheme_for_kit("24h11.iff"), "chargers_navy")
        self.assertEqual(cap.scheme_for_kit("24h1.iff"), "chargers_powder")
        self.assertEqual(cap.scheme_for_kit("nonsense"), cap.DEFAULT_SCHEME)
        # Five or more seasons is not a gold letter everywhere: Sutton and Baker, photos of the 2026 season.
        rows = {name: [doc["names"][i] for i in row] for name, row in zip(doc["schemes"], doc["rows"])}
        self.assertEqual(rows["broncos_orange"][3:], ["broncos_navy", "dark"])
        self.assertEqual(rows["cards_white"][3:], ["gold", "gold_star"])
        self.assertEqual(rows["cards_black"][3:], ["texans_red", "texans_red"])
        self.assertEqual(rows["lions_white"][3:], ["gold", "gold_star"])


@unittest.skipUnless(HAVE_RETAIL and HAVE_UC, "retail XISO and unicorn required")
class CaptainPatchColourTests(unittest.TestCase):
    """The cave's colours, run on the game's own code: right palette for the kit each side wears, nothing else written."""

    @classmethod
    def setUpClass(cls):
        cls.both, _ = cap.apply_xbe(hair.apply(_retail_xbe())[0])
        cls.chunks = _captain_chunks()

    def dress(self, side: int, tier: int, home: str, away: str, broken: str = "", xbe: bytes | None = None,
              kind: int | None = None, skin: int | None = None) -> dict:
        """Dress one player.  Nothing of the game is replaced: the start of its player builder (0x8EFA0) reads side and
        scene from the player, its lookup finds the texture, its binder binds it.  ``kind`` is the pool kind of the
        record (2 = away club), ``skin`` the variant the builder passes along; by default the opposite of the side."""
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_MEM_WRITE
        from unicorn import x86_const as x
        REC, INST, MATS, STRS, PLAYER, STACK = 0x03000000, 0x03100000, 0x03200000, 0x03300000, 0x03380000, 0xD0080000
        mu = Uc(UC_ARCH_X86, UC_MODE_32)
        _map_xbe(mu, xbe or self.both)
        for at in (REC, INST, MATS, STRS):
            mu.mem_map(at, 0x10000)
        mu.mem_map(PLAYER, 0x10000)
        mu.mem_map(STACK - 0x20000, 0x30000)
        mu.mem_map(0x80000000, 0x1000)                 # the console's window on physical memory; its first page reads 0
        entries = _load_textures(mu, self.chunks, STACK)
        word = lambda at: struct.unpack("<I", mu.mem_read(at, 4))[0]
        self.names = {word(at + 0x14): name for name, at in entries.items()}         # descriptor -> texture
        if broken == "texture":
            mu.mem_write(RESOURCE_GROUPS_VA, bytes(4))
        elif broken == "palette":
            for descriptor in self.names:
                mu.mem_write(descriptor + 8, bytes(4))
        for i, name in enumerate((home, away)):
            mu.mem_write(cap.KIT_NAME_VA + cap.KIT_NAME_STRIDE * i, (name + "\0").encode("utf-16le"))
        loaded = bytes(mu.mem_read(TXTR_AT, 0x20000))
        wrote = []
        mu.hook_add(UC_HOOK_MEM_WRITE, lambda _u, _a, at, size, _v, _d: wrote.append((at, size)))
        rec = bytearray(0x54)
        rec[0x0D] = tier << 4
        rec[0x34] = (2 if side else 1) if kind is None else kind
        skin = 1 - side if skin is None else skin
        mu.mem_write(REC, bytes(rec))
        mu.mem_write(PLAYER, struct.pack("<I", REC) + bytes(16) + struct.pack("<3I", 0, INST, 0))
        mu.mem_write(STRS, "CAPTAIN_patch\0".encode("utf-16le"))
        mu.mem_write(MATS, struct.pack("<III", STRS, 0, 0xFFFF0001))
        mu.mem_write(INST + 0x1C, struct.pack("<II", 1, MATS))
        # the builder's own start: (eax = player; row 1 = hi_body, a flag, the skin variant)
        mu.mem_write(STACK - 0x10, struct.pack("<4I", 0, 1, 0, skin))
        mu.reg_write(x.UC_X86_REG_ESP, STACK - 0x10)
        mu.reg_write(x.UC_X86_REG_EAX, PLAYER)
        mu.emu_start(0x8EFA0, 0x8EFDF, count=100)
        frame, esp = mu.reg_read(x.UC_X86_REG_EBP), mu.reg_read(x.UC_X86_REG_ESP)
        self.assertEqual((mu.reg_read(x.UC_X86_REG_EBX), mu.reg_read(x.UC_X86_REG_EDI)), (REC, INST))
        self.assertEqual((word(frame + 8), word(frame - 0x14), word(frame + 0x10)), (1, side, skin))
        before = [(x.UC_X86_REG_EDX, 0x1000), (x.UC_X86_REG_ESI, side)]
        for reg, val in before:
            mu.reg_write(reg, val)
        mu.emu_start(cap.HOOK_VA, cap.RESUME_VA, count=200_000)
        self.assertEqual(mu.reg_read(x.UC_X86_REG_EIP), cap.RESUME_VA)
        for reg, val in before + [(x.UC_X86_REG_EBX, REC), (x.UC_X86_REG_EDI, INST), (x.UC_X86_REG_EBP, frame),
                                  (x.UC_X86_REG_ESP, esp), (x.UC_X86_REG_ECX, skin)]:
            self.assertEqual(mu.reg_read(reg), val)
        shown = _bound_texture(mu, MATS) if broken != "palette" else dict(descriptor=word(MATS + 0x30))
        shown["name"] = self.names.get(shown["descriptor"])
        # the only writes: stack, material, and the palette of the bound texture (its entry 0 stays clear)
        palette = word(shown["descriptor"] + 8) if shown["name"] else 0
        for where, size in wrote:
            self.assertTrue(STACK - 0x400 <= where < STACK or MATS <= where < MATS + 0x80
                            or palette and palette + 4 <= where and where + size <= palette + 1024, hex(where))
        if broken:
            self.assertEqual(bytes(mu.mem_read(TXTR_AT, 0x20000)), loaded)
        return shown

    def assert_club_colours(self, shown: dict, kit: str, tier: int):
        """The cloth, letter and star pixels of the bound picture against the club's colours in the data file.  Each
        pixel's shade comes from the art (128 = the club's colour itself, more on a fold, less in a shadow)."""
        doc = cap.load_colours()
        row = doc["rows"][doc["schemes"].index(cap.scheme_for_kit(kit))]
        club = [tuple(doc["colours"][i]) for i in (row[0], *(row[3:5] if tier == 5 else row[1:3]))]
        weights = [(0, 0, 0)] + [tuple(w) for w in cap.load_layers()["weights"]]
        for part, name in enumerate(("cloth", "letter", "star")):
            spots = [n for n, i in enumerate(shown["top"]) if weights[i][part] > 90 and weights[i][part] == sum(weights[i])]
            self.assertGreater(len(spots), 2, (kit, tier, name))
            for n in spots:
                shade = weights[shown["top"][n]][part]
                self.assertEqual(shown["rgba"][n], (*(min(255, shade * c >> 7) for c in club[part]), 255), (kit, tier, name))

    def test_each_side_gets_its_own_texture_and_its_own_kit_colours(self):
        for side, letter, kit in ((0, "c", "10h0.iff"), (1, "a", "00a0.iff")):
            for tier in cap.TEXTURE_TIERS:
                shown = self.dress(side, tier, "10h0.iff", "00a0.iff")
                self.assertEqual(shown["name"], f"captain_{letter}_{tier}")
                self.assertEqual(shown["palette"], cap.palette_for(cap.scheme_for_kit(kit), tier), (kit, tier))
                self.assert_club_colours(shown, kit, tier)

    def test_the_side_comes_from_the_club_not_from_the_skin(self):
        """Seen in the game on 12/22: Lawrence at Buffalo wore the Bills' royal cloth, because the code took the builder's
        skin variant ([ebp+0x10]) for the side."""
        for side, kit in ((0, "03h0.iff"), (1, "24a0.iff")):
            for skin in (0, 1):
                for kind in ((2,) if side else (0, 1)):
                    shown = self.dress(side, 4, "03h0.iff", "24a0.iff", kind=kind, skin=skin)
                    self.assertEqual(shown["name"], f"captain_{'ca'[side]}_4")
                    self.assert_club_colours(shown, kit, 4)

    def test_the_cloth_is_the_clubs_colour_not_the_default_black(self):
        """Seen in the game on 12/22: Herbert's cloth stayed black.  The old code read +0x14 of the descriptor, where the
        loader leaves 0x80000000, found no palette there and kept the disc's.  It must fail here in the same way."""
        self.assert_club_colours(self.dress(1, 4, "13h0.iff", "24a0.iff"), "24a0.iff", 4)
        self.assert_club_colours(self.dress(0, 4, "03h0.iff", "27a0.iff"), "03h0.iff", 4)
        fixed = cap.code_for(cap.PAGE_VA)
        at = fixed.index(bytes.fromhex("50 8b7808 85ff 0f84")) + 1
        # the old code was 11 bytes longer; the same reads fit in a detour on the page's free end
        detour = cap.CODE_LIMIT - 0x20
        self.assertEqual(fixed[detour:detour + 0x20], b"\xcc" * 0x20)
        old = bytearray(fixed)
        old[at:at + 5] = b"\xe9" + struct.pack("<i", detour - at - 5)                                 # jmp detour
        body = bytes.fromhex("8b4814 85c9 7504 31ff eb03 8b7908 85ff")   # mov ecx,[eax+14]; if 0: edi=0; edi=[ecx+8]
        old[detour:detour + len(body)] = body
        old[detour + len(body):detour + len(body) + 5] = b"\xe9" + struct.pack("<i", at - detour - len(body))
        broken = self.both.replace(fixed, bytes(old))
        self.assertNotEqual(broken, self.both)
        shown = self.dress(1, 4, "13h0.iff", "24a0.iff", xbe=broken)
        self.assertEqual(shown["palette"], cap.palette_for(cap.DEFAULT_SCHEME, 4))
        with self.assertRaises(AssertionError):
            self.assert_club_colours(shown, "24a0.iff", 4)

    def test_every_rule_and_odd_names_match_the_offline_colours(self):
        doc = cap.load_colours()
        kits = {f"{club:02d}{'a' if kit & 0x10 else 'h'}{kit & 15 if kit < 0x80 else 1}.iff"
                for club, kit, _s in doc["rules"][:-1]}
        for kit in sorted(kits | {"34h0.iff", "24h12.iff", "24a11.iff", "24H11.IFF", "x4h0.iff", "", "00q0.iff", "00h.iff"}):
            shown = self.dress(0, 4, kit, "05a0.iff")
            self.assertEqual(shown["palette"], cap.palette_for(cap.scheme_for_kit(kit), 4), kit)
            self.assert_club_colours(shown, kit, 4)

    def test_a_missing_texture_or_palette_is_left_alone(self):
        self.assertEqual(self.dress(0, 3, "10h0.iff", "00a0.iff", broken="texture")["descriptor"], 0)
        self.assertEqual(self.dress(0, 3, "10h0.iff", "00a0.iff", broken="palette")["name"], "captain_c_3")


class _CaptainRosterAudit:
    OTHER_CLUB: set = set()
    """The 12/3 review: name-only keys gave a Browns linebacker named Justin Jefferson the Vikings star's 4-star C and a
    free agent named Lamar Jackson the Ravens star's gold C.  Every roster record the cave would give a patch must be
    the intended captain, not merely a matching name."""

    @classmethod
    def setUpClass(cls):
        cls.doc = _load_roster(cls.ROSTER)
        cls.table = dict(cap.load_captains())
        cls.entries = {int(c["hash"], 0): c for c in json.loads(cap.CAPTAINS_PATH.read_text(encoding="utf-8"))["captains"]}

    def _matches(self):
        out = []
        for p in self.doc.players:
            h = cap.name_hash(p.first, p.last, cap.birth_bits(p.record.encode()))
            if h in self.table:
                out.append((p, h))
        return out

    def test_roster_size_is_the_cited_audit_population(self):
        self.assertEqual(len(self.doc.players), 4164)

    def test_every_match_is_the_intended_captain(self):
        matches = self._matches()
        for p, h in matches:
            want = self.entries[h]
            club = self.doc.club_of(p)
            code = self.doc.teams[club].abbreviation.upper() if club is not None else "FA"
            self.assertEqual((p.first, p.last), (want["first"], want["last"]))
            if (p.first, p.last) not in self.OTHER_CLUB:
                self.assertEqual(code, want["club"], f"{p.first} {p.last} is on {code}, the captain is on {want['club']}")
            self.assertEqual(self.table[h], want["code"])
        # one record per captain, no record twice
        self.assertEqual(len({h for _p, h in matches}), len(matches))
        self.assertEqual(len(matches), len(self.entries) - len(self.ABSENT))
        self.assertEqual(len(matches), self.EXPECTED)
        self.assertEqual({(p.first, p.last) for p, _h in matches},
                         {(c["first"], c["last"]) for c in self.entries.values()} - self.ABSENT)

    def test_namesakes_of_captains_get_no_patch(self):
        matched = {(p.first, p.last, self.doc.club_of(p)) for p, _h in self._matches()}
        jeffersons = [p for p in self.doc.players if (p.first, p.last) == ("Justin", "Jefferson")]
        jacksons = [p for p in self.doc.players if (p.first, p.last) == ("Lamar", "Jackson")]
        self.assertEqual(len(jeffersons), 2)
        self.assertEqual(len(jacksons), 2)
        for p in jeffersons + jacksons:
            club = self.doc.club_of(p)
            is_star = club is not None and self.doc.teams[club].abbreviation.upper() in ("MIN", "BAL")
            self.assertEqual((p.first, p.last, club) in matched, is_star,
                             f"{p.first} {p.last} club={club}")

    def test_no_non_captain_name_collides_with_a_captain_name(self):
        """Every roster record whose NAME is a captain's name but who is not that captain is left bare."""
        names = {(c["first"].lower(), c["last"].lower()) for c in self.entries.values()}
        matched = {p.offset for p, _h in self._matches()}
        bare_namesakes = [p for p in self.doc.players
                          if (p.first.lower(), p.last.lower()) in names and p.offset not in matched]
        self.assertEqual(sorted((p.first, p.last) for p in bare_namesakes), self.BARE_NAMESAKES)


@unittest.skipUnless(HAVE_RETAIL, "USA retail XISO required")
class CaptainPatchSceneAndXbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail_xbe = _retail_xbe()
        cls.retail_o3 = _retail_outer3()
        cls.hair_xbe, _ = hair.apply(cls.retail_xbe)
        cls.both_xbe, cls.cap_rec = cap.apply_xbe(cls.hair_xbe)

    def test_fail_first_retail_baseline(self):
        self.assertEqual(cap.status(self.retail_xbe), "retail")
        self.assertEqual(cap.collection_status(self.retail_o3), "base")
        hi = _scene_from_outer3(self.retail_o3, 114)
        lo = _scene_from_outer3(self.retail_o3, 113)
        self.assertFalse(cap.has_patch_material(cap.HI_BODY, hi))
        self.assertFalse(cap.has_patch_material(cap.LO_BODY, lo))

    def test_xbe_idempotent_and_fixed_page_no_moves(self):
        self.assertEqual(cap.status(self.both_xbe), "applied")
        self.assertEqual(cap.apply_xbe(self.both_xbe)[0], self.both_xbe)
        self.assertEqual(cap.allocation(self.both_xbe)["va"], cap.PAGE_VA)
        # Adding captain_patch never moves any existing owner (including hair_styles)
        before = {(r["owner"], r["kind"]): r["va"] for r in space.layout(self.hair_xbe)["allocations"]}
        after = {(r["owner"], r["kind"]): r["va"] for r in space.layout(self.both_xbe)["allocations"]}
        self.assertEqual({k: after[k] for k in before}, before)
        self.assertEqual(hair.status(self.both_xbe), "applied")

    def test_scene_growth_round_trip_and_commutation(self):
        # 1. o3c114 (hi_body)
        hi = _scene_from_outer3(self.retail_o3, 114)
        hi_g, hi_r = cap.grow_scene(cap.HI_BODY, hi)
        self.assertEqual(hi_r["material_index"], 175)
        self.assertEqual(cap.strip_scene(cap.HI_BODY, hi_g), hi)
        # 2. o3c113 (lo_body) both retail and hair-grown
        lo = _scene_from_outer3(self.retail_o3, 113)
        lo_g, lo_r = cap.grow_scene(cap.LO_BODY, lo)
        self.assertEqual(lo_r["material_index"], 203)
        self.assertEqual(cap.strip_scene(cap.LO_BODY, lo_g), lo)
        lo_hair, _ = hair.grow_scene(cap.LO_BODY, lo)
        lo_both, lo_br = cap.grow_scene(cap.LO_BODY, lo_hair)
        self.assertEqual(lo_br["material_index"], 213)
        self.assertEqual(cap.strip_scene(cap.LO_BODY, lo_both), lo_hair)
        # 3. Full outer-3 collection: hair_styles then captain_patch -> BOTH report applied!
        o3_hair, _ = hair.compile_collection(self.retail_o3)
        o3_both, col_r = cap.compile_collection(o3_hair)
        self.assertEqual(col_r["status"], "applied")
        self.assertEqual(cap.collection_status(o3_both), "applied")
        self.assertEqual(hair.collection_status(o3_both), "applied")
        # Idempotent replay
        self.assertEqual(cap.compile_collection(o3_both)[0], o3_both)

    def test_patch_moves_with_every_body_shape_of_the_jersey(self):
        shapes = {"jersey_shoulderpad_big", "jersey_gut_big", "jersey_shoulderpad_small"}
        for key, index in ((cap.HI_BODY, 114), (cap.LO_BODY, 113)):
            orig = _scene_from_outer3(self.retail_o3, index)
            grown, _r = cap.grow_scene(key, orig)
            first = hair.layout(key, orig).vertex_count
            before, after = cap.shape_lists(key, orig), cap.shape_lists(key, grown)
            self.assertEqual([s.name for s in before], [s.name for s in after])
            for a, b in zip(before, after):
                own = 254 if a.name in shapes else 0            # one run: 4 bytes and 25 points of 10
                self.assertEqual(b.runs, a.runs + (1 if own else 0), a.name)
                # the game's own movements (chest number, jersey, arms, pants) are the same bytes in the same order
                self.assertEqual(grown[b.start:b.end - own], orig[a.start:a.end], a.name)
                self.assertEqual(b.last[1:] == (25, first), bool(own), a.name)
            # a patch from before the body shapes still comes off cleanly
            old = json.loads(json.dumps(cap.load_geometry()))
            old["scenes"][key]["shape"] = {}
            self.assertEqual(cap.strip_scene(key, cap.grow_scene(key, orig, old)[0]), orig)

    @unittest.skipUnless(HAVE_UC, "unicorn required")
    def test_patch_stays_on_the_cloth_of_every_body(self):
        """The game's own shaping (0x24120) with the strengths of its bodies (Skinny and Normal, Large, Extra Large) and
        with each jersey shape in full: no point of the patch goes under the jersey or off it."""
        import numpy as np
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        from unicorn.x86_const import UC_X86_REG_CR4, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESP
        from tools.nfl2k5_hair_styles_generate import Scene

        def shaped(key, scene, weights):
            mem, base = _relocate_scene_unicorn(self.retail_xbe, scene)
            lay = hair.layout(key, scene)
            mu = Uc(UC_ARCH_X86, UC_MODE_32)
            _map_xbe(mu, self.retail_xbe)
            mu.mem_map(base & ~0xFFFF, (len(mem) + 0x2FFFF) & ~0xFFFF)
            mu.mem_write(base, mem)
            mu.mem_map(0x02E00000, 0x1000)
            mu.mem_map(0x02EF0000, 0x20000)
            mu.reg_write(UC_X86_REG_CR4, mu.reg_read(UC_X86_REG_CR4) | 0x600)
            values = [weights.get(s.name, 0.0) for s in cap.shape_lists(key, scene, lay)]
            mu.mem_write(0x02EF1000, struct.pack(f"<{len(values)}f", *values))
            mu.mem_write(0x02EFFFFC, struct.pack("<I", 0x02E00000))
            for reg, value in ((UC_X86_REG_ESP, 0x02EFFFFC), (UC_X86_REG_ECX, base + lay.shape), (UC_X86_REG_EDX, 0x02EF1000)):
                mu.reg_write(reg, value)
            mu.emu_start(0x24120, 0x02E00000, count=80_000_000)
            at, stride = lay.streams[0]
            out = bytearray(scene)
            out[at:at + stride * lay.vertex_count] = mu.mem_read(base + at, stride * lay.vertex_count)
            return Scene(key, bytes(out))

        def heights(sc):
            cloth, out = sc.pos[sc.tris({"UNIF_jersey"})], []
            a, e1, e2 = cloth[:, 0], cloth[:, 1] - cloth[:, 0], cloth[:, 2] - cloth[:, 0]
            for tri in sc.pos[sc.tris({"CAPTAIN_patch"})]:
                n = np.cross(tri[1] - tri[0], tri[2] - tri[0])
                n /= np.linalg.norm(n)
                h = np.cross(n, e2)
                det = (e1 * h).sum(1)
                inv = np.where(abs(det) > 1e-9, 1 / np.where(abs(det) > 1e-9, det, 1), 0)
                for p in (*tri, tri.mean(0)):
                    u = inv * ((p - a) * h).sum(1)
                    q = np.cross(p - a, e1)
                    v, t = inv * (q @ n), inv * (e2 * q).sum(1)
                    hit = (inv != 0) & (u > -1e-3) & (v > -1e-3) & (u + v < 1.002) & (abs(t) < 9)
                    self.assertTrue(hit.any())
                    out.append(-t[hit][abs(t[hit]).argmin()])
            return min(out), max(out)

        bodies = ({"jersey_shoulderpad_small": 0.8}, {}, {"jersey_gut_big": 0.35, "jersey_gut_small": 0.05},
                  {"jersey_gut_big": 1.0}, {"jersey_shoulderpad_big": 1.0}, {"jersey_shoulderpad_small": 1.0})
        for key, index in ((cap.HI_BODY, 114), (cap.LO_BODY, 113)):
            grown, _r = cap.grow_scene(key, _scene_from_outer3(self.retail_o3, index))
            for weights in bodies:
                low, high = heights(shaped(key, grown, weights))
                self.assertGreater(low, 0.0, (key, weights))
                self.assertLess(high, 0.7, (key, weights))

    @unittest.skipUnless(HAVE_UC, "unicorn required")
    def test_game_loader_relocates_hi_body_and_hair_grown_lo_body(self):
        # Verify retail Xbox loader 0x45BC0 relocates EVERY pointer identically on both grown scenes!
        for key, orig in (
            (cap.HI_BODY, _scene_from_outer3(self.retail_o3, 114)),
            (cap.LO_BODY, _scene_from_outer3(self.retail_o3, 113)),
            (cap.LO_BODY, hair.grow_scene(cap.LO_BODY, _scene_from_outer3(self.retail_o3, 113))[0]),
        ):
            grown, rec = cap.grow_scene(key, orig)
            a, base_a = _relocate_scene_unicorn(self.retail_xbe, orig)
            b, base_b = _relocate_scene_unicorn(self.retail_xbe, grown)
            inserts = [(r["at"], r["bytes"]) for r in rec["inserts"]]
            shift = lambda o: o + sum(n for at, n in inserts if at <= o)  # noqa: E731
            lay = hair.layout(key, orig)
            counts = {lay.descriptor + 0x1C, lay.shape + 0x4C, lay.shape + 0x54, lay.shape + 0x58}
            for row in cap.shape_lists(key, orig, lay):            # number of runs, offset of the first
                counts |= {row.record + 4, row.record + 8}
            straddle = {at - at % 4 for at, _n in inserts if at % 4}
            mismatched = 0
            for o in range(0, len(orig) - 3, 4):
                if o in counts or o in straddle:
                    continue
                va = struct.unpack_from("<I", a, o)[0]
                vb = struct.unpack_from("<I", b, shift(o))[0]
                if base_a <= va <= base_a + len(orig) and va != struct.unpack_from("<I", orig, o)[0]:
                    want = base_b + shift(va - base_a)
                else:
                    want = va
                if vb != want:
                    mismatched += 1
            self.assertEqual(mismatched, 0, f"{key} (orig mats={lay.material_count}) had {mismatched} reloc mismatches")

    @unittest.skipUnless(HAVE_UC, "unicorn required")
    def test_runtime_per_player_selectivity_and_wx_on_console_stack(self):
        """Execute 0x8F5B9 -> 0x8F5EC (hair_styles + captain_patch) under Unicorn on BOTH 0x03400000 and 0xD0080000."""
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
        from unicorn.x86_const import (
            UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX,
            UC_X86_REG_EDI, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP,
        )

        REC, INST, MATS, STRS = 0x03000000, 0x03100000, 0x03200000, 0x03300000
        FRAME = 0x03380000
        textures = {
            **{hair.texture_name(k): 0x7000 + i for i, k in enumerate(hair.TEXTURES)},
            **{n: _texture_object(n) for n in cap.TEXTURE_NAMES},
        }

        def run_case(xbe_bytes: bytes, stack_top: int, first: str, last: str,
                     row: int, mat_count: int, last_mat_name: str,
                     hair_style: int = 0, cap_override: int = 0, birth: int | None = None,
                     extra: int = 0) -> tuple[list[tuple[int, int]], int]:
            mu = Uc(UC_ARCH_X86, UC_MODE_32)
            _map_xbe(mu, xbe_bytes)
            for at in (REC, INST, MATS, STRS):
                mu.mem_map(at, 0x40000)
            mu.mem_map(FRAME - 0x1000, 0x11000)
            _map_textures(mu)
            mu.mem_map(stack_top - 0x20000, 0x30000)

            code_page_writes = []
            def on_write(_uc, _access, addr, size, _val, _user):
                if cap.PAGE_VA <= addr < cap.PAGE_VA + cap.CODE_SIZE:
                    code_page_writes.append((addr, size))
            mu.hook_add(UC_HOOK_MEM_WRITE, on_write, begin=cap.PAGE_VA, end=cap.PAGE_VA + cap.CODE_SIZE - 1)

            def lookup(uc, _address, _size, _user):
                esp = uc.reg_read(UC_X86_REG_ESP)
                ret, name_va = struct.unpack("<II", uc.mem_read(esp, 8))
                text = bytes(uc.mem_read(name_va, 80)).decode("utf-16le").split("\0")[0]
                uc.reg_write(UC_X86_REG_EAX, textures.get(text, 0))
                uc.reg_write(UC_X86_REG_ESP, esp + 8)
                uc.reg_write(UC_X86_REG_EIP, ret)
            mu.hook_add(UC_HOOK_CODE, lookup, begin=cap.FIND_RESOURCE_VA, end=cap.FIND_RESOURCE_VA)

            # Write UTF-16 first/last name + material name
            fn_va, ln_va, mn_va, other_va = STRS, STRS + 0x100, STRS + 0x200, STRS + 0x300
            mu.mem_write(fn_va, (first + "\0").encode("utf-16le"))
            mu.mem_write(ln_va, (last + "\0").encode("utf-16le"))
            mu.mem_write(mn_va, (last_mat_name + "\0").encode("utf-16le"))
            mu.mem_write(other_va, ("UNIF_jersey\0").encode("utf-16le"))

            rec = bytearray(0x54)
            rec[0x0D] = (hair_style & 0x0F) | ((cap_override & 0x0F) << 4)
            struct.pack_into("<II", rec, 0x10, fn_va, ln_va)
            struct.pack_into("<I", rec, 0x1C, 0x12345678)
            if birth is None:
                birth = _birth(first, last) if _has_captain(first, last) else 0
            # the dword at +0x18 also holds unrelated bits (skin and neighbours, not the dreads bit): they must not matter
            struct.pack_into("<I", rec, 0x18, birth | 0x80 | 0x0F00)
            mu.mem_write(REC, bytes(rec))

            mats = bytearray(0x80 * mat_count)
            for i in range(mat_count):
                struct.pack_into("<I", mats, 0x80 * i + 0, mn_va if i == mat_count - 1 - extra else other_va)
                struct.pack_into("<I", mats, 0x80 * i + 8, 0xFFFF0001)
                struct.pack_into("<I", mats, 0x80 * i + 0x30, 0x1111)
            mu.mem_write(MATS, bytes(mats))
            mu.mem_write(INST + 0x1C, struct.pack("<II", mat_count, MATS))
            mu.mem_write(FRAME + 8, struct.pack("<I", row))
            mu.mem_write(FRAME + 0x10, struct.pack("<I", 0xCAFEBABE))
            for reg, val in ((UC_X86_REG_EBX, REC), (UC_X86_REG_EDI, INST),
                             (UC_X86_REG_EBP, FRAME), (UC_X86_REG_ESI, 0), (UC_X86_REG_ESP, stack_top)):
                mu.reg_write(reg, val)

            mu.emu_start(hair.HOOK_VA, cap.RESUME_VA, count=200_000)
            self.assertEqual(mu.reg_read(UC_X86_REG_EIP), cap.RESUME_VA)
            self.assertEqual(mu.reg_read(UC_X86_REG_ESP), stack_top)
            # Displaced instructions ran properly
            self.assertEqual(mu.reg_read(UC_X86_REG_ECX), 0xCAFEBABE)
            self.assertEqual(mu.reg_read(UC_X86_REG_EAX), 0x12345678)
            after = bytes(mu.mem_read(MATS, 0x80 * mat_count))
            shown = []
            for i in range(mat_count):
                fl, tx = struct.unpack_from("<I", after, 0x80 * i + 8)[0], struct.unpack_from("<I", after, 0x80 * i + 0x30)[0]
                if (fl, tx) != (0xFFFF0001, 0x1111):
                    self.assertEqual(fl, 0xFFFF0000)
                    shown.append((i, tx))
            return shown, len(code_page_writes)

        # Fail-first: on retail XBE, Josh Allen shows NO captain patch
        shown_ret, _ = run_case(self.retail_xbe, 0x03400000, "Josh", "Allen", 1, 176, "CAPTAIN_patch")
        self.assertEqual(shown_ret, [])

        # On patched XBE, test both normal Unicorn stack AND Xbox 0xD0080000 console stack!
        for stack_top in (0x03400000, 0xD0080000):
            # 5+ yr captain Josh Allen on hi_body (row 1) -> gold C (captain_c_5)
            shown, writes = run_case(self.both_xbe, stack_top, "Josh", "Allen", 1, 176, "CAPTAIN_patch")
            self.assertEqual(shown, [(175, _texture_object("captain_c_5"))])
            self.assertEqual(writes, 0)

            # Pieces that other owners add after the patch (nfl2k5_player_parts) must not hide it
            for row, mats, extra in ((1, 180, 4), (0, 220, 6), (0, 254, 40)):
                shown, writes = run_case(self.both_xbe, stack_top, "Josh", "Allen", row, mats, "CAPTAIN_patch", extra=extra)
                self.assertEqual((shown, writes), ([(mats - 1 - extra, _texture_object("captain_c_5"))], 0))

            # 1-yr captain Malik Willis on hi_body (row 1) -> 1-star C (captain_c_1)
            shown, writes = run_case(self.both_xbe, stack_top, "Malik", "Willis", 1, 176, "CAPTAIN_patch")
            self.assertEqual(shown, [(175, _texture_object("captain_c_1"))])
            self.assertEqual(writes, 0)

            # Namesakes (12/3 review): same first/last name as a captain but another birth date -> HIDDEN, on both bodies.
            # The Browns linebacker Justin Jefferson (not the Vikings star, tier 4) and a free-agent Lamar Jackson.
            for first, last, other_birth in (("Justin", "Jefferson", 0x09A8D000 & cap.BIRTH_MASK),
                                             ("Lamar", "Jackson", 0x0B123000 & cap.BIRTH_MASK),
                                             ("Josh", "Allen", 0)):
                self.assertNotEqual(other_birth, _birth(first, last))
                for row, mats in ((1, 176), (0, 214)):
                    shown, writes = run_case(self.both_xbe, stack_top, first, last, row, mats, "CAPTAIN_patch",
                                             birth=other_birth)
                    self.assertEqual(shown, [], f"{first} {last} row {row} with a different birth date got a patch")
                    self.assertEqual(writes, 0)
            # ... and the real Vikings Justin Jefferson / Ravens Lamar Jackson still get their tier
            shown, _ = run_case(self.both_xbe, stack_top, "Justin", "Jefferson", 1, 176, "CAPTAIN_patch")
            self.assertEqual(shown, [(175, _texture_object("captain_c_4"))])
            shown, _ = run_case(self.both_xbe, stack_top, "Lamar", "Jackson", 0, 214, "CAPTAIN_patch")
            self.assertEqual(shown, [(213, _texture_object("captain_c_1"))])

            # Non-captain on hi_body (row 1) -> HIDDEN! (strictly per-player, NOT team-wide)
            shown, writes = run_case(self.both_xbe, stack_top, "John", "Backup", 1, 176, "CAPTAIN_patch")
            self.assertEqual(shown, [])
            self.assertEqual(writes, 0)

            # Roster override (+0x0D bits 4..7): non-captain forced to 3-star, captain forced OFF (15)
            shown, _ = run_case(self.both_xbe, stack_top, "John", "Backup", 1, 176, "CAPTAIN_patch", cap_override=3)
            self.assertEqual(shown, [(175, _texture_object("captain_c_3"))])
            shown, _ = run_case(self.both_xbe, stack_top, "Josh", "Allen", 1, 176, "CAPTAIN_patch", cap_override=15)
            self.assertEqual(shown, [])
            # Former captains and men who left their club this season (codes 6 to 14) wear nothing, stored or from the table
            for code in range(6, 15):
                shown, _ = run_case(self.both_xbe, stack_top, "Josh", "Allen", 1, 176, "CAPTAIN_patch", cap_override=code)
                self.assertEqual(shown, [], code)
            # every man of the table, from an untouched record: the 166 captains wear their patch, nobody else does
            worn = 0
            for row in json.loads(cap.CAPTAINS_PATH.read_text())["captains"]:
                shown, writes = run_case(self.both_xbe, stack_top, row["first"], row["last"], 1, 176, "CAPTAIN_patch",
                                         birth=int(row["birth"], 16))
                expected = [(175, _texture_object(f"captain_c_{row['code']}"))] if 1 <= row["code"] <= 5 else []
                self.assertEqual((shown, writes), (expected, 0), (row["first"], row["last"], row["status"]))
                worn += bool(shown)
            self.assertEqual(worn, 166)
            for first, last in (("Patrick", "Mahomes"), ("DeForest", "Buckner"), ("Amani", "Hooker")):
                shown, _ = run_case(self.both_xbe, stack_top, first, last, 1, 176, "CAPTAIN_patch")
                self.assertEqual(shown, [], last)

            # lo_body (row 0, 214 mats) with BOTH custom hair style=4 (long_flow_blond) AND captain patch (Trevor Lawrence, tier 5)!
            shown, writes = run_case(self.both_xbe, stack_top, "Trevor", "Lawrence", 0, 214, "CAPTAIN_patch", hair_style=4)
            self.assertEqual(shown, [(203 + hair.MESHES.index("long_flow"), textures["hair_strands_blond"]), (213, _texture_object("captain_c_5"))])
            self.assertEqual(writes, 0)

            # hi_head (row 2) never shows captain patch
            shown, _ = run_case(self.both_xbe, stack_top, "Josh", "Allen", 2, 70, "CAPTAIN_patch")
            self.assertEqual(shown, [])

            # A scene without the material never touches any material
            shown, _ = run_case(self.both_xbe, stack_top, "Josh", "Allen", 1, 175, "PLAYERNAME_long")
            self.assertEqual(shown, [])



@unittest.skipUnless(HAVE_RELEASE_ROSTER, "the release roster (preview disc) is required")
class CaptainReleaseRosterAuditTests(_CaptainRosterAudit, unittest.TestCase):
    """The roster that SHIPS: every man in the table resolves to exactly one record, on the club the table names."""
    ROSTER = RELEASE_ROSTER
    ABSENT: set = set()
    EXPECTED = 377
    BARE_NAMESAKES = [("Aaron", "Brewer"), ("Justin", "Jefferson"), ("Lamar", "Jackson")]

    def test_the_table_is_on_the_release_roster(self):
        self.assertEqual(len(self.entries), 377)
        names = {(c["first"], c["last"]) for c in self.entries.values()}
        on = {(p.first, p.last) for p, _h in self._matches()}
        self.assertEqual(names - on, set())

    def test_captains_per_club_are_the_2026_ones(self):
        import collections
        clubs = collections.Counter(c["club"] for c in self.entries.values() if c["status"] == "captain")
        self.assertEqual(sum(clubs.values()), 166)
        self.assertEqual(clubs, {"ARI": 5, "ATL": 3, "BAL": 5, "BUF": 6, "CAR": 5, "CHI": 5, "CIN": 7, "DAL": 4, "DEN": 9,
                                 "DET": 7, "GB": 5, "HOU": 4, "IND": 2, "JAX": 8, "LAC": 10, "LAR": 11, "MIA": 6, "MIN": 8,
                                 "NE": 6, "NO": 8, "NYG": 8, "NYJ": 6, "PHI": 6, "SF": 8, "TB": 6, "TEN": 2, "WAS": 6})
        # these five name captains week by week and wear no patch
        for club in ("CLE", "KC", "LV", "PIT", "SEA"):
            self.assertNotIn(club, clubs)
        left = {(c["first"], c["last"]): c["club"] for c in self.entries.values() if c["status"] == "left_club_this_season"}
        self.assertEqual(left, {("Jacoby", "Brissett"): "BAL", ("Jessie", "Bates"): "JAX", ("Nick", "Folk"): "FA",
                                ("Daniel", "Jones"): "FA", ("DeForest", "Buckner"): "SF", ("Justin", "Reid"): "FA",
                                ("Jordan", "Davis"): "JAX", ("Amani", "Hooker"): "BUF", ("Quenton", "Nelson"): "SEA",
                                ("Jeffery", "Simmons"): "CHI"})

    def test_namesakes_of_the_three_duplicated_captain_names_are_bare(self):
        matched = {p.offset for p, _h in self._matches()}
        for name, star_club in ((("Justin", "Jefferson"), "MIN"), (("Lamar", "Jackson"), "BAL"), (("Aaron", "Brewer"), "MIA")):
            same = [p for p in self.doc.players if (p.first, p.last) == name]
            self.assertEqual(len(same), 2)
            for p in same:
                club = self.doc.club_of(p)
                code = self.doc.teams[club].abbreviation.upper() if club is not None else "FA"
                self.assertEqual(p.offset in matched, code == star_club, f"{name} on {code}")


@unittest.skipUnless(HAVE_ROSTER, "private 4,164-player roster save required")
class CaptainCitedSaveAuditTests(_CaptainRosterAudit, unittest.TestCase):
    """The 11/17 franchise save the first fix round cited: 22 of the table's men are not on it, everything else resolves."""
    ROSTER = ROSTER_SAVE
    ABSENT = NOT_ON_CITED_SAVE
    EXPECTED = 355
    BARE_NAMESAKES = [("Justin", "Jefferson"), ("Lamar", "Jackson")]
    # the table's informational clubs follow the RELEASE roster; the older save has these men elsewhere
    OTHER_CLUB = {("Amani", "Hooker"), ("Brandin", "Cooks"), ("Daniel", "Carlson"), ("Daniel", "Jones"),
                  ("Jacoby", "Brissett"), ("Jessie", "Bates"), ("Jordan", "Davis"), ("Justin", "Reid"),
                  ("Keenan", "Allen"), ("Kirk", "Cousins"), ("Nick", "Folk")}


class _CaveRosterAudit:
    """The cave ITSELF (retail 0x8F5B9 hair hook then 0x8F5E6 captain hook, under Unicorn) on every one of the 4,164
    real roster records: it must show a patch on exactly the intended captains on that roster and on nobody else."""

    def test_cave_shows_a_patch_on_exactly_the_intended_captains(self):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
        from unicorn.x86_const import (
            UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_EDI,
            UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP,
        )

        both, _ = cap.apply_xbe(hair.apply(_retail_xbe())[0])
        doc = _load_roster(self.ROSTER)
        entries = {int(c["hash"], 0): c
                   for c in json.loads(cap.CAPTAINS_PATH.read_text(encoding="utf-8"))["captains"]}
        REC, INST, MATS, STRS, FRAME, STACK = 0x03000000, 0x03100000, 0x03200000, 0x03300000, 0x03380000, 0x03400000
        mu = Uc(UC_ARCH_X86, UC_MODE_32)
        _map_xbe(mu, both)
        for at in (REC, INST, MATS, STRS):
            mu.mem_map(at, 0x40000)
        mu.mem_map(FRAME - 0x1000, 0x11000)
        mu.mem_map(STACK - 0x20000, 0x30000)
        textures = {**{hair.texture_name(k): 0x7000 + i for i, k in enumerate(hair.TEXTURES)},
                    **_map_textures(mu)}

        def lookup(uc, _address, _size, _user):
            esp = uc.reg_read(UC_X86_REG_ESP)
            ret, name_va = struct.unpack("<II", uc.mem_read(esp, 8))
            text = bytes(uc.mem_read(name_va, 80)).decode("utf-16le").split("\0")[0]
            uc.reg_write(UC_X86_REG_EAX, textures.get(text, 0))
            uc.reg_write(UC_X86_REG_ESP, esp + 8)
            uc.reg_write(UC_X86_REG_EIP, ret)
        mu.hook_add(UC_HOOK_CODE, lookup, begin=cap.FIND_RESOURCE_VA, end=cap.FIND_RESOURCE_VA)

        fn_va, ln_va, mn_va, other_va = STRS, STRS + 0x100, STRS + 0x200, STRS + 0x300
        mu.mem_write(mn_va, "CAPTAIN_patch\0".encode("utf-16le"))
        mu.mem_write(other_va, "UNIF_jersey\0".encode("utf-16le"))
        count = 176
        mats = bytearray(0x80 * count)
        for i in range(count):
            struct.pack_into("<I", mats, 0x80 * i, mn_va if i == count - 1 else other_va)
            struct.pack_into("<I", mats, 0x80 * i + 8, 0xFFFF0001)
            struct.pack_into("<I", mats, 0x80 * i + 0x30, 0x1111)
        mu.mem_write(MATS, bytes(mats))
        mu.mem_write(INST + 0x1C, struct.pack("<II", count, MATS))
        mu.mem_write(FRAME + 8, struct.pack("<I", 1))
        mu.mem_write(FRAME + 0x10, struct.pack("<I", 0xCAFEBABE))

        shown_names = []
        wrong = []
        for player in doc.players:
            mu.mem_write(fn_va, (player.first + "\0").encode("utf-16le"))
            mu.mem_write(ln_va, (player.last + "\0").encode("utf-16le"))
            raw = bytearray(player.record.encode())
            struct.pack_into("<II", raw, 0x10, fn_va, ln_va)
            raw[0x0D] = 0                      # no hair style and no roster captain override
            raw[0x18] &= 0xFE                  # not the dreads bit (it sends the hair hook down another path)
            raw[0x1C:0x20] = bytes.fromhex("78563412")
            mu.mem_write(REC, bytes(raw))
            mu.mem_write(MATS + 0x80 * (count - 1) + 8, struct.pack("<I", 0xFFFF0001))
            mu.mem_write(MATS + 0x80 * (count - 1) + 0x30, struct.pack("<I", 0x1111))
            for reg, val in ((UC_X86_REG_EBX, REC), (UC_X86_REG_EDI, INST), (UC_X86_REG_EBP, FRAME),
                             (UC_X86_REG_ESI, 0), (UC_X86_REG_ESP, STACK)):
                mu.reg_write(reg, val)
            mu.emu_start(hair.HOOK_VA, cap.RESUME_VA, count=200_000)
            self.assertEqual(mu.reg_read(UC_X86_REG_ESP), STACK)
            flags, tex = struct.unpack("<II", bytes(mu.mem_read(MATS + 0x80 * (count - 1) + 8, 4))
                                       + bytes(mu.mem_read(MATS + 0x80 * (count - 1) + 0x30, 4)))
            shown = (flags, tex) != (0xFFFF0001, 0x1111)
            want = entries.get(cap.name_hash(player.first, player.last, cap.birth_bits(player.record.encode())))
            if shown:
                shown_names.append((player.first, player.last))
            wears = want is not None and want["status"] == "captain"
            if shown != wears or (shown and tex != _texture_object(f"captain_c_{want['seasons']}")):
                wrong.append((player.first, player.last, shown, hex(tex)))
        self.assertEqual(len(doc.players), 4164)
        self.assertEqual(wrong, [])
        self.assertEqual(len(shown_names), self.EXPECTED)
        self.assertEqual(set(shown_names),
                         {(c["first"], c["last"]) for c in entries.values() if c["status"] == "captain"} - self.ABSENT)



@unittest.skipUnless(HAVE_RETAIL and HAVE_RELEASE_ROSTER and HAVE_UC, "retail XISO, the release roster and unicorn required")
class CaveReleaseRosterAuditTests(_CaveRosterAudit, unittest.TestCase):
    ROSTER = RELEASE_ROSTER
    ABSENT: set = set()
    EXPECTED = 166


@unittest.skipUnless(HAVE_RETAIL and HAVE_ROSTER and HAVE_UC, "retail XISO, the private roster save and unicorn required")
class CaveCitedSaveAuditTests(_CaveRosterAudit, unittest.TestCase):
    ROSTER = ROSTER_SAVE
    ABSENT = NOT_ON_CITED_SAVE
    EXPECTED = 165


if __name__ == "__main__":
    unittest.main()
