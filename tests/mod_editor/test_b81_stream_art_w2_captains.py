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
# The RELEASE roster: the main ROST of the beta 81 preview disc (the frozen 11/25 roster the release ships; private, read
# only; override with NFL2K5_B81_RELEASE_ROSTER = a disc image or a roster save).  The captains are resolved against it.
RELEASE_ROSTER = Path(os.environ.get(
    "NFL2K5_B81_RELEASE_ROSTER", "/media/noah/b81comb/full-20261130-010210/full.xiso.iso"))
HAVE_RELEASE_ROSTER = RELEASE_ROSTER.is_file()
# The older 11/17 franchise save the lane first cited (private; it lacks four captains the release roster has).
ROSTER_SAVE = Path("/media/noah/Storage/2K5-project/beta81/isolated-data/FC3-native-roster.zip")
HAVE_ROSTER = ROSTER_SAVE.is_file()
CAPTAINS_NOT_ON_CITED_SAVE = {("Myles", "Garrett"), ("Micah", "Parsons"), ("Kerby", "Joseph"), ("Derek", "Carr")}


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
        self.assertEqual(by_hash[key("Patrick", "Mahomes")], 5)
        self.assertEqual(by_hash[key("Josh", "Allen")], 5)
        self.assertEqual(by_hash[key("Malik", "Willis")], 1)
        self.assertEqual(by_hash[key("Justin", "Jefferson")], 4)
        self.assertEqual(by_hash[key("Brock", "Purdy")], 3)
        self.assertEqual(by_hash[key("Ja'Marr", "Chase")], 2)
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
        for ins in md.disasm(page[:cap.NAME_PTRS_OFFSET], cap.PAGE_VA):
            if ins.mnemonic == "int3":
                break
            self.assertNotIn("0x1545", ins.op_str.split(",")[0] if "," in ins.op_str else "",
                             f"unexpected write into code page at {ins.address:#x}: {ins.mnemonic} {ins.op_str}")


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
            self.assertEqual(self.table[h], want["tier"])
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
            **{f"captain_c_{t}": 0x9000 + t for t in cap.TEXTURE_TIERS},
        }

        def run_case(xbe_bytes: bytes, stack_top: int, first: str, last: str,
                     row: int, mat_count: int, last_mat_name: str,
                     hair_style: int = 0, cap_override: int = 0, birth: int | None = None) -> tuple[list[tuple[int, int]], int]:
            mu = Uc(UC_ARCH_X86, UC_MODE_32)
            _map_xbe(mu, xbe_bytes)
            for at in (REC, INST, MATS, STRS):
                mu.mem_map(at, 0x40000)
            mu.mem_map(FRAME, 0x10000)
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
                struct.pack_into("<I", mats, 0x80 * i + 0, mn_va if i == mat_count - 1 else other_va)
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

        # Fail-first: on retail XBE, Patrick Mahomes shows NO captain patch
        shown_ret, _ = run_case(self.retail_xbe, 0x03400000, "Patrick", "Mahomes", 1, 176, "CAPTAIN_patch")
        self.assertEqual(shown_ret, [])

        # On patched XBE, test both normal Unicorn stack AND Xbox 0xD0080000 console stack!
        for stack_top in (0x03400000, 0xD0080000):
            # 5+ yr captain Patrick Mahomes on hi_body (row 1) -> gold C (captain_c_5)
            shown, writes = run_case(self.both_xbe, stack_top, "Patrick", "Mahomes", 1, 176, "CAPTAIN_patch")
            self.assertEqual(shown, [(175, 0x9005)])
            self.assertEqual(writes, 0)

            # 1-yr captain Malik Willis on hi_body (row 1) -> 1-star C (captain_c_1)
            shown, writes = run_case(self.both_xbe, stack_top, "Malik", "Willis", 1, 176, "CAPTAIN_patch")
            self.assertEqual(shown, [(175, 0x9001)])
            self.assertEqual(writes, 0)

            # Namesakes (12/3 review): same first/last name as a captain but another birth date -> HIDDEN, on both bodies.
            # The Browns linebacker Justin Jefferson (not the Vikings star, tier 4) and a free-agent Lamar Jackson.
            for first, last, other_birth in (("Justin", "Jefferson", 0x09A8D000 & cap.BIRTH_MASK),
                                             ("Lamar", "Jackson", 0x0B123000 & cap.BIRTH_MASK),
                                             ("Patrick", "Mahomes", 0)):
                self.assertNotEqual(other_birth, _birth(first, last))
                for row, mats in ((1, 176), (0, 214)):
                    shown, writes = run_case(self.both_xbe, stack_top, first, last, row, mats, "CAPTAIN_patch",
                                             birth=other_birth)
                    self.assertEqual(shown, [], f"{first} {last} row {row} with a different birth date got a patch")
                    self.assertEqual(writes, 0)
            # ... and the real Vikings Justin Jefferson / Ravens Lamar Jackson still get their tier
            shown, _ = run_case(self.both_xbe, stack_top, "Justin", "Jefferson", 1, 176, "CAPTAIN_patch")
            self.assertEqual(shown, [(175, 0x9004)])
            shown, _ = run_case(self.both_xbe, stack_top, "Lamar", "Jackson", 0, 214, "CAPTAIN_patch")
            self.assertEqual(shown, [(213, 0x9005)])

            # Non-captain on hi_body (row 1) -> HIDDEN! (strictly per-player, NOT team-wide)
            shown, writes = run_case(self.both_xbe, stack_top, "John", "Backup", 1, 176, "CAPTAIN_patch")
            self.assertEqual(shown, [])
            self.assertEqual(writes, 0)

            # Roster override (+0x0D bits 4..7): non-captain forced to 3-star, captain forced OFF (15)
            shown, _ = run_case(self.both_xbe, stack_top, "John", "Backup", 1, 176, "CAPTAIN_patch", cap_override=3)
            self.assertEqual(shown, [(175, 0x9003)])
            shown, _ = run_case(self.both_xbe, stack_top, "Patrick", "Mahomes", 1, 176, "CAPTAIN_patch", cap_override=15)
            self.assertEqual(shown, [])

            # lo_body (row 0, 214 mats) with BOTH custom hair style=4 (long_flow_blond) AND captain patch (Trevor Lawrence, tier 5)!
            shown, writes = run_case(self.both_xbe, stack_top, "Trevor", "Lawrence", 0, 214, "CAPTAIN_patch", hair_style=4)
            self.assertEqual(shown, [(203 + hair.MESHES.index("long_flow"), textures["hair_strands_blond"]), (213, 0x9005)])
            self.assertEqual(writes, 0)

            # hi_head (row 2) never shows captain patch
            shown, _ = run_case(self.both_xbe, stack_top, "Patrick", "Mahomes", 2, 70, "CAPTAIN_patch")
            self.assertEqual(shown, [])

            # Non-grown scene (last mat != CAPTAIN_patch) never touches any material
            shown, _ = run_case(self.both_xbe, stack_top, "Patrick", "Mahomes", 1, 175, "PLAYERNAME_long")
            self.assertEqual(shown, [])



@unittest.skipUnless(HAVE_RELEASE_ROSTER, "the release roster (preview disc) is required")
class CaptainReleaseRosterAuditTests(_CaptainRosterAudit, unittest.TestCase):
    """The roster that SHIPS: every one of the 242 captains resolves to exactly one record, on the club the table names."""
    ROSTER = RELEASE_ROSTER
    ABSENT: set = set()
    EXPECTED = 242
    BARE_NAMESAKES = [("Aaron", "Brewer"), ("Justin", "Jefferson"), ("Lamar", "Jackson")]

    def test_all_242_captains_are_on_the_release_roster(self):
        self.assertEqual(len(self.entries), 242)
        names = {(c["first"], c["last"]) for c in self.entries.values()}
        on = {(p.first, p.last) for p, _h in self._matches()}
        self.assertEqual(names - on, set())
        # the four the 11/17 save lacked are on the release roster: Garrett LAR, Parsons GB, Joseph DET, Carr a free agent
        clubs = {(c["first"], c["last"]): c["club"] for c in self.entries.values()}
        for name, club in ((("Myles", "Garrett"), "LAR"), (("Micah", "Parsons"), "GB"),
                           (("Kerby", "Joseph"), "DET"), (("Derek", "Carr"), "FA")):
            self.assertEqual(clubs[name], club)
        # the informational clubs follow the release roster (they were stale in the 11/17 save)
        for name, club in ((("Jessie", "Bates"), "JAX"), (("Daniel", "Jones"), "FA"),
                           (("Kirk", "Cousins"), "MIN"), (("Amani", "Hooker"), "BUF"), (("Aaron", "Brewer"), "MIA")):
            self.assertEqual(clubs[name], club)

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
    """The 11/17 franchise save the first fix round cited: four captains are not on it, everything else resolves."""
    ROSTER = ROSTER_SAVE
    ABSENT = CAPTAINS_NOT_ON_CITED_SAVE
    EXPECTED = 238
    BARE_NAMESAKES = [("Justin", "Jefferson"), ("Lamar", "Jackson")]
    # the table's informational clubs follow the RELEASE roster; the older save had these four players elsewhere
    OTHER_CLUB = {("Jessie", "Bates"), ("Daniel", "Jones"), ("Kirk", "Cousins"), ("Amani", "Hooker"), ("Aaron", "Brewer")}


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
        mu.mem_map(FRAME, 0x10000)
        mu.mem_map(STACK - 0x20000, 0x30000)
        textures = {**{hair.texture_name(k): 0x7000 + i for i, k in enumerate(hair.TEXTURES)},
                    **{f"captain_c_{t}": 0x9000 + t for t in cap.TEXTURE_TIERS}}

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
            if shown != (want is not None) or (shown and tex != 0x9000 + want["tier"]):
                wrong.append((player.first, player.last, shown, hex(tex)))
        self.assertEqual(len(doc.players), 4164)
        self.assertEqual(wrong, [])
        self.assertEqual(len(shown_names), self.EXPECTED)
        self.assertEqual(set(shown_names),
                         {(c["first"], c["last"]) for c in entries.values()} - self.ABSENT)



@unittest.skipUnless(HAVE_RETAIL and HAVE_RELEASE_ROSTER and HAVE_UC, "retail XISO, the release roster and unicorn required")
class CaveReleaseRosterAuditTests(_CaveRosterAudit, unittest.TestCase):
    ROSTER = RELEASE_ROSTER
    ABSENT: set = set()
    EXPECTED = 242


@unittest.skipUnless(HAVE_RETAIL and HAVE_ROSTER and HAVE_UC, "retail XISO, the private roster save and unicorn required")
class CaveCitedSaveAuditTests(_CaveRosterAudit, unittest.TestCase):
    ROSTER = ROSTER_SAVE
    ABSENT = CAPTAINS_NOT_ON_CITED_SAVE
    EXPECTED = 238


if __name__ == "__main__":
    unittest.main()
