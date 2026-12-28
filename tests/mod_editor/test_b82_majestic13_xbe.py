"""beta-82 Majestic 13 executable owner (nfl2k5_majestic13_xbe): six fixed-address, same-length edits.

Sites: the slow-clock padding at 0x2F0E5, the helper padding at 0x9E102, the dead function at 0x9E0C0, the update list's
call at 0x64D86 (written last), and the open-roof rule's two name-test routines at 0x63FB0 / 0x9A1E0, which accept the
name Majestic 13 IN ADDITION to Texas Stadium and Reliant Stadium. The rule's name strings, light tables and weather tests are NOT
edited. Bytes are mapped from virtual address to file offset through the XBE section table
(``XbeImage``); section digests are verified with the same helper the owners use (``section_digest``).
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from capstone import CS_ARCH_X86, CS_MODE_32, Cs
except Exception:  # noqa: BLE001
    Cs = None

RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE", ""))
ANIM_REFERENCE = Path(os.environ.get("NFL2K5_MAJESTIC13_STUDY", "")) / "sc"      # the author's generator folder
MANIFEST = ROOT / "data/nfl2k5_cave_reservations.json"

# (va, retail bytes, applied bytes), exactly as specified for the lane.
EXPECTED = {
    0x2F0E5: (bytes([0x90] * 11), bytes.fromhex("8d86000000fe" "e914f00600")),
    0x9E102: (bytes([0x90] * 14), bytes.fromhex("8bc6" "85c9" "7406" "50" "e8220ff9ff" "c3" "90")),
    0x9E0C0: (bytes.fromhex("558beca1507ba80085c074108b0d547ba80085c974065de9540ff9ff5dc20400"),
              bytes.fromhex("8b0d8462b600" "e837000000" "85f6" "740b" "8b0d547ba800" "e80b10f9ff" "e9a1f4ffff" "90")),
    0x64D86: (bytes.fromhex("e8f5870300"), bytes.fromhex("e835930300")),
    0x63FB0: (bytes.fromhex("e8ab3401008b00ba6419e6008bc8e82dcdfcff85c07406b801000000c3"
                            "e88e3401008b00ba8019e6008bc8e810cdfcfff7d81bc0f7d8c3" + "90" * 9),
              bytes.fromhex("53e8aa3401008b18ba6419e6008bcbe82ccdfcff85c0751cba8019e6008bcbe81ccdfcff85c0750c"
                            "bae8a109008bcbe80ccdfcff5bc3" + "90" * 10)),
    0x9A1E0: (bytes.fromhex("e87bd2fdff8b00ba1463e6008bc8e8fd6af9ff85c07406b801000000c3"
                            "e85ed2fdff8b00ba3063e6008bc8e8e06af9fff7d81bc0f7d8c3" + "90" * 9),
              bytes.fromhex("e9cb9dfcff909090") + "Majestic 13".encode("utf-16le") + bytes(2) + bytes.fromhex("90" * 32)),
}
# the rule's retail names, read by the new test and never written
RULE_NAMES = ((0xE61964, "Texas Stadium"), (0xE66314, "Texas Stadium"), (0xE61980, "Reliant Stadium"),
              (0xE66330, "Reliant Stadium"))
NOT_EDITED = ((0x4E75F0, 0x120), (0x4E7710, 0x120), (0x61B00, 3), (0x61B30, 3))


def _module():
    from mod_editor.core import nfl2k5_majestic13_xbe as module
    return module


def _sections(payload):
    from mod_editor.core import nfl2k5_bump_strength as strength
    return strength._sections(payload)


def section_digest(payload, section):
    from mod_editor.core import nfl2k5_bump_strength as strength
    return strength.section_digest(payload, section)


def _image(payload):
    from mod_editor.core.nfl2k5_cave_oracle import XbeImage
    return XbeImage(payload)


def _poke(payload, va, data):
    out = bytearray(payload)
    at = _image(payload).offset(va, len(data))
    out[at:at + len(data)] = data
    return bytes(out)


@unittest.skipUnless(RETAIL_XBE.is_file(), "needs the retail default.xbe: set NFL2K5_RETAIL_XBE")
class Majestic13XbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = RETAIL_XBE.read_bytes()
        cls.module = _module()
        cls.applied, cls.receipt = cls.module.apply(cls.retail)

    # --- the bytes -------------------------------------------------------------------------------------------
    def test_retail_holds_the_retail_bytes_and_status_is_retail(self):
        image = _image(self.retail)
        for va, (retail, _applied) in EXPECTED.items():
            self.assertEqual(image.read(va, len(retail)), retail, hex(va))
        self.assertEqual(self.module.status(self.retail), "retail")

    def test_apply_writes_exactly_the_specified_bytes_at_every_site(self):
        image = _image(self.applied)
        for va, (_retail, applied) in EXPECTED.items():
            self.assertEqual(image.read(va, len(applied)), applied, hex(va))
        self.assertEqual(self.module.status(self.applied), "applied")
        self.assertEqual(self.module.verify(self.applied)["state"], "applied")

    def test_the_rule_names_in_string_are_not_edited(self):
        self.assertEqual(self.module.NAME, "Majestic 13")
        for payload in (self.retail, self.applied):
            image = _image(payload)
            for va, name in RULE_NAMES:
                self.assertEqual(image.read(va, 2 * len(name) + 2), (name + "\0").encode("utf-16le"), hex(va))

    def _rule(self, payload, name, entry):
        """Run one of the two name-test routines in Unicorn over a stadium row named ``name``: (result, ebx and esi kept,
        stack balanced)."""
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_ESP
        image = _image(payload)
        mu = Uc(UC_ARCH_X86, UC_MODE_32)
        mu.mem_map(0x10000, 0x00FF0000)
        for va, size in ((0x30000, 0x80000), (0x9A000, 0x1000), (0xE61000, 0x6000)):
            mu.mem_write(va, image.read(va, size))
        row, stack, stop = 0x00F00000, 0x00F80000, 0x00F70000
        mu.mem_write(row, struct.pack("<I", row + 0x100))
        mu.mem_write(row + 0x100, name.encode("utf-16le") + bytes(2))
        mu.mem_write(0xE5FE64, struct.pack("<I", row))                 # 0x77460 returns [0xE5FE64]
        mu.mem_write(stop, b"\xf4")
        mu.mem_write(stack, struct.pack("<I", stop))
        mu.reg_write(UC_X86_REG_ESP, stack)
        mu.reg_write(UC_X86_REG_EBX, 0x1234)
        mu.reg_write(UC_X86_REG_ESI, 0x5678)
        mu.emu_start(entry, stop, count=20000)
        kept = mu.reg_read(UC_X86_REG_EBX) == 0x1234 and mu.reg_read(UC_X86_REG_ESI) == 0x5678
        return mu.reg_read(UC_X86_REG_EAX), kept, mu.reg_read(UC_X86_REG_ESP) == stack + 4

    def test_the_rule_accepts_majestic_13_and_keeps_texas_and_reliant(self):
        """F1 (fails on the string-swap form): with the venue on, a row still named Texas Stadium (the Cowboys' row
        whenever AT&T Stadium is off) keeps the open-roof rule, and so does Reliant Stadium."""
        try:
            import unicorn  # noqa: F401
        except ImportError as exc:
            self.skipTest(str(exc))
        wanted = {"Texas Stadium": 1, "Reliant Stadium": 1, "Majestic 13": 1, "AT&T Stadium": 0, "Alien Arena": 0,
                  "Majestic 1": 0, "NRG Stadium": 0}
        for entry in (0x63FB0, 0x9A1E0):
            for name, result in wanted.items():
                self.assertEqual(self._rule(self.applied, name, entry), (result, True, True), (hex(entry), name))
            for name in ("Texas Stadium", "Reliant Stadium", "Majestic 13", "AT&T Stadium"):   # retail: two names
                self.assertEqual(self._rule(self.retail, name, entry)[0], int(name != "Majestic 13" and name != "AT&T Stadium"),
                                 (hex(entry), name, "retail"))

    def test_only_the_six_sites_and_two_section_digests_changed(self):
        image = _image(self.retail)
        allowed = set()
        for va, (retail, _applied) in EXPECTED.items():
            at = image.offset(va, len(retail))
            allowed.update(range(at, at + len(retail)))
        digest_fields = {}
        from mod_editor.core.nfl2k5_bump_strength import _sections
        for section in _sections(self.retail):
            digest_fields[section.index] = range(section.header_offset + 36, section.header_offset + 56)
        changed = [i for i, (a, b) in enumerate(zip(self.retail, self.applied)) if a != b]
        self.assertEqual(len(self.retail), len(self.applied))
        stray = [i for i in changed if i not in allowed and not any(i in r for r in digest_fields.values())]
        self.assertEqual(stray, [])
        names = {image.section(va).name for va in EXPECTED}
        self.assertEqual(names, {".text"})
        repinned = [i for i, r in digest_fields.items() if any(i2 in r for i2 in changed)]
        self.assertEqual(len(repinned), 1)
        self.assertEqual(self.receipt["sections_repinned"].__len__(), 1)

    def test_the_light_tables_and_weather_tests_are_not_edited(self):
        before, after = _image(self.retail), _image(self.applied)
        for va, size in NOT_EDITED:
            self.assertEqual(after.read(va, size), before.read(va, size), hex(va))
        self.assertEqual(tuple((va, size) for _n, va, size in self.module.NOT_EDITED), NOT_EDITED)

    # --- status, idempotence, refusal -----------------------------------------------------------------------
    def test_apply_is_idempotent_and_revert_restores_retail(self):
        again, receipt = self.module.apply(self.applied)
        self.assertEqual(again, self.applied)
        self.assertTrue(receipt["already_applied"])
        self.assertEqual(receipt["changed_bytes"], 0)
        self.assertEqual(self.module.apply(self.retail)[0], self.applied)
        back, back_receipt = self.module.revert(self.applied)
        self.assertEqual(back, self.retail)
        self.assertEqual(self.module.status(back), "retail")
        self.assertEqual(back_receipt["state"], "retail")
        self.assertEqual(self.module.revert(self.retail)[0], self.retail)

    def test_the_call_site_is_written_last_and_restored_first(self):
        self.assertEqual(self.module.SITES[-1][1], 0x64D86)
        self.assertEqual([va for _l, va, *_r in self.module.SITES][:-1],
                         [0x2F0E5, 0x9E102, 0x9E0C0, 0x63FB0, 0x9A1E0])

    def test_a_flipped_byte_at_any_site_is_foreign_and_nothing_is_written(self):
        for state, base in (("retail", self.retail), ("applied", self.applied)):
            for va, (retail, applied) in EXPECTED.items():
                for at in (0, len(retail) - 1):
                    raw = bytearray(_image(base).read(va + at, 1))
                    raw[0] ^= 0xFF if state == "retail" else 0x01
                    damaged = _poke(base, va + at, bytes(raw))
                    snapshot = bytes(damaged)
                    label = f"{state} {va:#x}+{at}"
                    self.assertEqual(self.module.status(damaged), "foreign", label)
                    with self.assertRaises(self.module.Majestic13Error, msg=label):
                        self.module.apply(damaged)
                    with self.assertRaises(ValueError):
                        self.module.verify(damaged)
                    self.assertEqual(damaged, snapshot, label)

    def test_a_flipped_guard_byte_or_missing_reliant_name_is_foreign(self):
        for va, size, _digest in self.module.GUARDS:
            raw = bytearray(_image(self.retail).read(va, 1))
            raw[0] ^= 0x40
            damaged = _poke(self.retail, va, bytes(raw))
            self.assertEqual(self.module.status(damaged), "foreign", hex(va))
            with self.assertRaises(self.module.Majestic13Error):
                self.module.apply(damaged)
        for va, text in ((0xE61964, "Texas Stadiun"), (0xE61980, "Reliant Stadiun")):   # the names the new test reads
            damaged = _poke(self.retail, va, text.encode("utf-16le"))
            self.assertEqual(self.module.status(damaged), "foreign", hex(va))

    def test_a_partly_applied_image_is_foreign(self):
        for va, (_retail, applied) in EXPECTED.items():
            partial = _poke(self.retail, va, applied)
            self.assertEqual(self.module.status(partial), "foreign", hex(va))
            with self.assertRaises(self.module.Majestic13Error):
                self.module.apply(partial)
        self.assertEqual(self.module.status(b"not an xbe"), "foreign")

    def test_the_guards_cover_the_rule_names_callees_and_the_whole_dead_function(self):
        spans = {(va, size) for va, size, _d in self.module.GUARDS}
        self.assertIn((0xE61964, 28), spans)          # L"Texas Stadium" the new test reads
        self.assertIn((0xE61980, 32), spans)          # L"Reliant Stadium"
        self.assertIn((0x77460, 6), spans)            # the row getter
        self.assertIn((0x30CF0, 0x49), spans)         # the name compare
        self.assertEqual(hashlib.sha256(EXPECTED[0x9E0C0][0]).hexdigest(), self.module.FUNCTION_RETAIL_SHA256)
        for va, size, digest in self.module.GUARDS:
            self.assertEqual(hashlib.sha256(_image(self.retail).read(va, size)).hexdigest(), digest, hex(va))
            for site_va, (retail, _a) in EXPECTED.items():          # beside the sites, never on them
                self.assertFalse(va < site_va + len(retail) and site_va < va + size, (hex(va), hex(site_va)))

    # --- section digests ---------------------------------------------------------------------------------------
    def test_every_section_digest_verifies(self):
        from mod_editor.core import nfl2k5_bump_strength as strength
        for payload in (self.retail, self.applied, self.module.revert(self.applied)[0]):
            for section in strength._sections(payload):
                self.assertEqual(section.stored_digest, strength.section_digest(payload, section), section.index)

    def test_untouched_sections_keep_their_stored_digests(self):
        from mod_editor.core import nfl2k5_bump_strength as strength
        before = {s.index: s.stored_digest for s in strength._sections(self.retail)}
        after = {s.index: s.stored_digest for s in strength._sections(self.applied)}
        changed = {i for i in before if before[i] != after[i]}
        image = _image(self.retail)
        expected = {s.index for s in strength._sections(self.retail)
                    if s.header_offset in {image.section(va).header for va in EXPECTED}}
        self.assertEqual(changed, expected)
        self.assertEqual(len(changed), 1)

    # --- receipt and reservations ---------------------------------------------------------------------------------
    def test_receipt_carries_va_and_size_for_all_six_sites(self):
        edits = {int(e["va"], 16): e["size"] for e in self.receipt["edits"]}
        self.assertEqual(edits, {va: len(r) for va, (r, _a) in EXPECTED.items()})
        self.assertEqual(self.receipt["owner"], "nfl2k5_majestic13_xbe")
        self.assertEqual(self.receipt["changed_bytes"], sum(a != b for a, b in zip(self.retail, self.applied)))
        self.assertEqual(self.module.apply(self.applied)[1]["edits"], self.receipt["edits"])

    def test_module_shape_matches_the_minimal_owner_pattern(self):
        m = self.module
        self.assertEqual((m.OWNER, m.REQUESTS, m.CAVES, m.RUNTIME_GLOBALS), ("nfl2k5_majestic13_xbe", (), (), ()))
        self.assertTrue(m.BUILD_CAPTION and m.HELP_TEXT)

    def test_reservations_are_the_six_spans(self):
        rows = self.module.reservations(self.applied)
        self.assertEqual(len(rows), 6)
        self.assertEqual({r["owner"] for r in rows}, {"nfl2k5_majestic13_xbe"})
        self.assertEqual({int(r["start"], 16): (int(r["end"], 16) - int(r["start"], 16), r["size"]) for r in rows},
                         {va: (len(r), len(r)) for va, (r, _a) in EXPECTED.items()})
        self.assertTrue(all(r["basis"] for r in rows))
        with self.assertRaises(ValueError):
            self.module.reservations(self.retail)

    def test_every_site_is_free_in_the_cave_reservation_manifest(self):
        """No other owner holds a byte of the six sites (before the manifest lists this owner the sites are free; after
        its regeneration they are this owner's own spans)."""
        spans = json.loads(MANIFEST.read_text())["spans"]
        self.assertGreater(len(spans), 1000)
        for va, (retail, _a) in EXPECTED.items():
            hits = [(s["start"], s["end"], s["owner"]) for s in spans
                    if int(s["start"], 16) < va + len(retail) and va < int(s["end"], 16)
                    and s["owner"] != self.module.OWNER]
            if va in (0x63FB0, 0x9A1E0):   # b81: with the stadium light on, its table carries the venue's rule in these two routines
                hits = [row for row in hits if row[2] not in ("nfl2k5_stadium_sun", "nfl2k5_majestic13_rig")]   # (test_b81_light_with_majestic13)
            self.assertEqual(hits, [], hex(va))

    # --- the dead function really is dead; the rewritten code goes where it says ------------------------------
    def test_nothing_in_retail_references_the_dead_function(self):
        image = _image(self.retail)
        text = image.section(0x9E0C0)
        lo, hi = 0x9E0C0, 0x9E0E0
        base = image.base
        references = []
        for off in range(text.start - base, text.end - base - 5):
            op = self.retail[off]
            va = base + off
            if op in (0xE8, 0xE9):
                target = (va + 5 + struct.unpack_from("<i", self.retail, off + 1)[0]) & 0xFFFFFFFF
            elif op == 0x0F and 0x80 <= self.retail[off + 1] <= 0x8F:
                target = (va + 6 + struct.unpack_from("<i", self.retail, off + 2)[0]) & 0xFFFFFFFF
            else:
                continue
            if lo <= target < hi and not (lo <= va < hi):      # a transfer from inside the function is its own
                references.append((hex(va), hex(target)))
        for name in (".text", ".rdata", ".data"):             # absolute pointers: any aligned dword in data, immediates in code
            section = next(s for s in image.sections if s.name == name)
            step = 1 if name == ".text" else 4
            for off in range(section.raw, section.raw + section.raw_size - 4, step):
                value = struct.unpack_from("<I", self.retail, off)[0]
                if not lo <= value < hi:
                    continue
                if name == ".text":
                    prev = self.retail[off - 1]
                    if not (prev == 0x68 or 0xB8 <= prev <= 0xBF or self.retail[off - 2:off] == b"\xc7\x05"
                            or self.retail[off - 6:off - 4] == b"\xc7\x05"):
                        continue
                references.append((name, hex(off), hex(value)))
        self.assertEqual(references, [])

    @unittest.skipUnless(Cs is not None, "capstone not present")
    def test_the_patched_code_calls_and_jumps_where_it_should(self):
        image = _image(self.applied)
        md = Cs(CS_ARCH_X86, CS_MODE_32)
        md.detail = False

        def decode(va, size):
            rows = list(md.disasm(image.read(va, size), va))
            self.assertEqual(sum(i.size for i in rows), size, hex(va))
            return [(i.address, i.mnemonic, i.op_str) for i in rows]

        self.assertEqual(decode(0x64D86, 5), [(0x64D86, "call", "0x9e0c0")])
        self.assertEqual(decode(0x2F0E5, 11), [(0x2F0E5, "lea", "eax, [esi - 0x2000000]"), (0x2F0EB, "jmp", "0x9e104")])
        self.assertEqual(decode(0x9E102, 14), [(0x9E102, "mov", "eax, esi"), (0x9E104, "test", "ecx, ecx"),
                                               (0x9E106, "je", "0x9e10e"), (0x9E108, "push", "eax"),
                                               (0x9E109, "call", "0x2f030"), (0x9E10E, "ret", ""), (0x9E10F, "nop", "")])
        self.assertEqual(decode(0x9E0C0, 32),
                         [(0x9E0C0, "mov", "ecx, dword ptr [0xb66284]"), (0x9E0C6, "call", "0x9e102"),
                          (0x9E0CB, "test", "esi, esi"), (0x9E0CD, "je", "0x9e0da"),
                          (0x9E0CF, "mov", "ecx, dword ptr [0xa87b54]"), (0x9E0D5, "call", "0x2f0e5"),
                          (0x9E0DA, "jmp", "0x9d580"), (0x9E0DF, "nop", "")])
        # the retail call this replaces went to the cloud update, which the dead function now reaches by its jmp
        self.assertEqual(list(md.disasm(_image(self.retail).read(0x64D86, 5), 0x64D86))[0].op_str, "0x9d580")

    def test_rewrites_of_sixteen_or_more_text_bytes_cover_no_retail_referenced_address(self):
        """The rule of test_xbe_patch_cave_references: 0x9E0C0 (32 bytes) is a cave nothing may enter; the two rule
        routines (64 bytes each) are rewritten in place and keep their entry, so callers may land on their first byte
        only: no call or jump from outside a routine reaches any other byte of it."""
        image = _image(self.retail)
        rewrites = [(va, va + len(r)) for va, (r, _a) in EXPECTED.items()
                    if len(r) >= 16 and image.section(va).name == ".text"]
        self.assertEqual(rewrites, [(0x9E0C0, 0x9E0E0), (0x63FB0, 0x63FF0), (0x9A1E0, 0x9A220)])
        self.test_nothing_in_retail_references_the_dead_function()
        text = image.section(0x63FB0)
        base = image.base
        inner = []
        entries = {0x63FB0: [], 0x9A1E0: []}
        for off in range(text.start - base, text.end - base - 5):
            op = self.retail[off]
            va = base + off
            if op in (0xE8, 0xE9):
                target = (va + 5 + struct.unpack_from("<i", self.retail, off + 1)[0]) & 0xFFFFFFFF
            elif op == 0x0F and 0x80 <= self.retail[off + 1] <= 0x8F:
                target = (va + 6 + struct.unpack_from("<i", self.retail, off + 2)[0]) & 0xFFFFFFFF
            else:
                continue
            for lo in (0x63FB0, 0x9A1E0):
                if lo <= target < lo + 64 and not lo <= va < lo + 64:
                    (entries[lo] if target == lo else inner).append((hex(va), hex(target)))
        self.assertEqual(inner, [])
        self.assertIn(("0x641c5", "0x63fb0"), entries[0x63FB0])     # the light selector's call
        self.assertIn(("0x9a223", "0x9a1e0"), entries[0x9A1E0])     # the shadow's call

    @unittest.skipUnless((ANIM_REFERENCE / "anim.py").is_file(), "needs the reference test-disc scripts: set NFL2K5_MAJESTIC13_STUDY")
    def test_bytes_equal_the_reference_implementation(self):
        sys.path.insert(0, str(ANIM_REFERENCE))
        try:
            import anim
        finally:
            sys.path.remove(str(ANIM_REFERENCE))
        self.assertEqual(
            {(va, new, old) for va, new, old in anim.pokes(3)},
            {(va, applied, retail) for va, (retail, applied) in EXPECTED.items() if va in
             (0x2F0E5, 0x9E102, 0x9E0C0, 0x64D86)})


@unittest.skipUnless(RETAIL_XBE.is_file(), "needs the retail default.xbe: set NFL2K5_RETAIL_XBE")
class FranchiseSuperBowlSiteTests(unittest.TestCase):
    """The optional seventh site: the season-index-4 venue code (0xE79548, L"s44" -> L"s49")."""

    @classmethod
    def setUpClass(cls):
        cls.module = _module()
        cls.retail = RETAIL_XBE.read_bytes()
        cls.applied, cls.receipt = cls.module.apply(cls.retail)
        cls.switched, cls.switched_receipt = cls.module.apply(cls.retail, franchise_super_bowl=True)

    def test_retail_holds_the_six_season_codes(self):
        image = _image(self.retail)
        codes = [image.read(0xE79528 + 8 * i, 8).decode("utf-16le").rstrip("\0") for i in range(6)]
        self.assertEqual(codes, ["s40", "s42", "s43", "s41", "s44", "s45"])
        self.assertEqual(self.module.franchise_status(self.retail), "retail")
        self.assertEqual(self.module.FRANCHISE_VA, 0xE79528 + 8 * 4)

    def test_the_switch_is_off_unless_asked_for(self):
        self.assertEqual(self.module.franchise_status(self.applied), "retail")
        self.assertEqual(self.receipt["franchise_super_bowl"], "retail")
        self.assertEqual(len(self.receipt["edits"]), 6)
        self.assertEqual(len(self.module.reservations(self.applied)), 6)
        self.assertEqual(_image(self.applied).read(0xE79528, 48), _image(self.retail).read(0xE79528, 48))

    def test_the_switch_changes_one_byte_beyond_the_six_sites(self):
        self.assertEqual(self.module.status(self.switched), "applied")
        self.assertEqual(self.module.franchise_status(self.switched), "applied")
        image = _image(self.switched)
        codes = [image.read(0xE79528 + 8 * i, 8).decode("utf-16le").rstrip("\0") for i in range(6)]
        self.assertEqual(codes, ["s40", "s42", "s43", "s41", "s49", "s45"])
        at = _image(self.applied).offset(0xE79548, 8)
        headers = {s.header_offset for s in _sections(self.applied)}
        digest_bytes = {i for h in headers for i in range(h + 36, h + 56)}
        differing = [i for i, (a, b) in enumerate(zip(self.applied, self.switched)) if a != b and i not in digest_bytes]
        self.assertEqual(differing, [at + 4])                  # the third character: '4' -> '9'
        self.assertEqual((self.applied[at + 4], self.switched[at + 4]), (ord("4"), ord("9")))

    def test_the_whole_code_is_reserved_and_listed_when_on(self):
        rows = self.module.reservations(self.switched)
        self.assertEqual(len(rows), 7)
        self.assertEqual((rows[-1]["start"], rows[-1]["size"], rows[-1]["owner"]), ("0xe79548", 8, self.module.OWNER))
        self.assertEqual(self.switched_receipt["franchise_super_bowl"], "applied")
        self.assertEqual(self.switched_receipt["edits"][-1],
                         dict(label="majestic13_franchise_super_bowl", va="0xe79548", size=8))

    def test_every_section_digest_verifies_with_the_switch_on(self):
        for section in _sections(self.switched):
            self.assertEqual(section_digest(self.switched, section), section.stored_digest, section.index)

    def test_apply_is_idempotent_and_can_add_the_switch_later(self):
        again, receipt = self.module.apply(self.switched, franchise_super_bowl=True)
        self.assertEqual(again, self.switched)
        self.assertEqual(receipt["changed_bytes"], 0)
        later, _receipt = self.module.apply(self.applied, franchise_super_bowl=True)
        self.assertEqual(later, self.switched)
        kept, _receipt = self.module.apply(self.switched)      # off does not put the code back; revert does
        self.assertEqual(kept, self.switched)

    def test_revert_restores_retail_with_the_switch_on(self):
        back, receipt = self.module.revert(self.switched)
        self.assertEqual(back, self.retail)
        self.assertEqual(receipt["franchise_super_bowl"], "retail")

    def test_verify_checks_the_switch_only_when_asked(self):
        self.module.verify(self.switched)
        self.module.verify(self.switched, franchise_super_bowl=True)
        self.module.verify(self.applied, franchise_super_bowl=False)
        with self.assertRaises(self.module.Majestic13Error):
            self.module.verify(self.applied, franchise_super_bowl=True)
        with self.assertRaises(self.module.Majestic13Error):
            self.module.verify(self.switched, franchise_super_bowl=False)

    def test_a_foreign_code_or_neighbour_refuses_the_switch_and_writes_nothing(self):
        for va, data in ((0xE79548, "x44".encode("utf-16le")), (0xE79528, "x40".encode("utf-16le")),
                         (0xE79550, "s46".encode("utf-16le"))):
            poked = _poke(self.retail, va, data)
            self.assertEqual(self.module.franchise_status(poked), "foreign", hex(va))
            with self.assertRaises(self.module.Majestic13Error):
                self.module.apply(poked, franchise_super_bowl=True)
            plain, _receipt = self.module.apply(poked)          # without the switch the code is not this owner's business
            self.assertEqual(self.module.status(plain), "applied")
            self.assertEqual(_image(plain).read(va, len(data)), data)

    def test_the_hosts_codes_are_left_alone(self):
        from mod_editor.core import nfl2k5_super_bowl_hosts as hosts
        hosted, _receipt = hosts.apply_xbe(self.retail, hosts.HOSTS)
        both, _receipt = self.module.apply(hosted, franchise_super_bowl=True)
        # Super Bowl LXV has a host of its own (h44). The switch, when the user sets it, takes that one place; the other
        # three hosts stay.
        others = [h for h in hosts.HOSTS if h["slot"] != "s44"]
        self.assertEqual(set(hosts.xbe_status(both, others).values()), {"applied"})

        def codes(payload):
            image = _image(payload)
            return [image.read(0xE79528 + 8 * i, 8).decode("utf-16le").rstrip("\0") for i in range(6)]
        self.assertEqual(codes(both), ["s40", "h42", "h43", "h41", "s49", "s45"])
        plain, _receipt = self.module.apply(hosted)              # without the switch Dallas keeps Super Bowl LXV
        self.assertEqual(codes(plain), ["s40", "h42", "h43", "h41", "h44", "s45"])
        self.assertEqual(set(hosts.xbe_status(plain).values()), {"applied"})
        again, _receipt = hosts.apply_xbe(both, others)          # and the hosts step is happy after it
        self.assertEqual(again, both)

    def test_the_site_is_free_in_the_cave_reservation_manifest_or_this_owners(self):
        rows = json.loads(MANIFEST.read_text(encoding="utf-8"))["spans"]
        self.assertGreater(len(rows), 1000)
        for row in rows:
            start, end = int(row["start"], 0), int(row["end"], 0)
            if start < 0xE79550 and end > 0xE79548:
                self.assertEqual(row["owner"], self.module.OWNER, row)


if __name__ == "__main__":
    unittest.main()
