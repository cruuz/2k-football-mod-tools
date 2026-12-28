"""Economy revision pin (integration round 3, claude-sonnet-5.5, 12/5): a change to ANY byte the franchise economy writes
needs a new REVISION, a PREVIOUS_REVISION table for what changed and an in-place upgrade rule, or an image built before the
change reads "foreign" and its in-place upgrade fails. That happened once: stream-roster-logic (merged 82a9173a5) changed
one byte of roster_n (0x3C0920, depth_step[0][8]) without a bump, so the beta 81 PREVIEW's economy (revision 14 with the old
byte) read "foreign" and test_b81_no_code_page_writes failed on 'CPU team building needs the franchise economy'.

PIN is the first 20 hex digits of the sha256 of every site's patched bytes (windows, jumps, tables: nfl2k5_franchise_economy
.sites()) as revision PIN_REVISION writes them. The tests fail, naming the addresses, when those bytes differ while
economy.REVISION is still PIN_REVISION. A deliberate change is: bump REVISION, add the PREVIOUS_REVISION_<old> table and the
upgrade rule, then run this file as a script (`python3 tests/mod_editor/test_b81_economy_revision_pins.py --print`) and
paste the new PIN and PIN_REVISION. Pasting a new PIN without the bump leaves test_revision_matches_the_pin and
test_every_window_that_changed_since_the_last_revision_has_a_previous_table failing.
"""
from __future__ import annotations

import hashlib
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from mod_editor.core import nfl2k5_franchise_economy as economy
from mod_editor.core.nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

PIN_REVISION = 19
# roster_n as revision 14 left it (the 9ae8a19c9 preview): the one window revision 15 rewrote, and its one changed byte.
ROSTER_N, STEP_BYTE, STEP_REV14, STEP_REV15 = 0x3C0920, 440, 0x00, 0xFF
# integration round 3 (revision 16, the fullback on IR): the two windows revision 16 rewrote, as revisions 14 and 15 left them
ROSTER_A, SQ_C = 0x396F50, 0x179070
# integration round 3 (revision 17, the full club's fullback): roster_a as revision 16 wrote it (upkeep without the call to
# economy_fb17; checked against PREVIOUS_REVISION_16), and the new window (an unreferenced retail function, retail before 17)
R17_WINDOW = 0x386940
# 12/28 (revision 19, clubs short of fit men): r17_a and kp_pick as revisions 17 and 18 wrote them (the whole r17_a, kp_pick's one
# changed run); the third window is new, retail before 19.
R19_WINDOW, KP_PICK, KP_RUN = 0x97930, 0x256120, (41, bytes.fromhex("3a8892793500"))
R18_R17_A = bytes.fromhex(
    "5589e557565389cb83ec508955a4e89d11ecff833da476e500088945ac0f85d500000089d9e8c682dbff89c685c00f85c40000000fb6831c"
    "0100008b7dac39f80f82b20000008d45b06a005350e8ce27dfff83c40c837dd0000f899900000089d9e85ad5d3ff89d9e831d6f2ff6a00ba"
    "0100000089d989c7e81a6df3ff2b832401000083e80a85c07e6e39f80f46f8897da88b3d1829b7003b7738735b8b473c8b0cb08079350875"
    "4c89cae88a29060075436a0031d26a016a00e8416af3ff663b45a873308b45ac89d98d50ffe88e8ff3ff0fb6831c0100008b75ac39f07318"
    "89d9e8b7d5f2ffff75a4506a0853e87dc1f9ffeb0346eba08d65f45b5e5f5dc3").ljust(288, b"\xcc")
# b82 (revision 18): what revision 17 had at the places revision 18 changed: window -> (offset, bytes) of each changed run
R17_BYTES = {
    0x2BD440: ((717, "81faffff000074d239c273ce29d083eb01722d8945ec31c08945f0df6decd80da0e74f00d97df6668b45f680cc"
                     "0c668945f4d96df4df7decd96df68b45ecebce"),),
    0x323870: ((227, "fe"),),
    0x396F50: ((38, "c9"),
               (135, "75"),
               (222, "4da889f08b55ac39f10f4ec139c27ccde92bffffff4783ff110f8521ffffff8d65f45b5e5f5dc35589e55789d7"
                     "565389cb50e8dbf8feff833da476e50005760989fa89d9e8dd5becff89d9e8227ff8ff89fa89d9e8b9cef1ffc7"
                     "45f00c0000006a0053e8598bf2ff6a016a00d9e850d91c245753e8a9feffff6a016a01d9e850d91c245753e898"
                     "feffff83c43080bb1c0100003177436a00e89165f2ffba0100000089d989c631c089042401f683c609e8f465f2"
                     "ff2b832401000039c67c1a53e82d83cdff5985c0750a6a0153e8ef8af2ff585aff4df075878d65f45b5e5f5dc3"
                     "cc"),),
    0x3BA4B0: ((277, "8c"),),
    0x3A5F20: ((153, "98"),),
    0x3E9740: ((120, "c4d5e5"),),
    0x322690: ((107, "cccccccccccccccccccccccccccccccccccccccccccc"),),
    0x0F3300: ((67, "cccccccccccccccccccccccccccccccc"),),
    0x2EC530: ((66, "cccccccccccccccccccccccccccccccc"),),
    0x329C50: ((72, "cccccccccccccccccccccccccccccc"),),
    0x1646E0: ((20, "88ac20"),),
    0x357960: ((67, "cccccccccccccccccccccccccccccccccccccccccccccc"),),
}
# roster_a as revision 16 wrote it
R16_ROSTER_A = bytes.fromhex(
    "5589e55731ff568d45b05383ec4c8b5d08ff75145350e8f521deff83c40c8b44bdb085c00f89c90000004089d98944bd"
    "b0e8aa7cdaff85c074166a00ba0100000089d9e83f67f2ff2b8324010000eb0789d9e837d0f1ff837d180089c67520b9"
    "a0fce500e8d71bcbffd94510dff1ddd876acff750c565753e8e3bbf8ffeb9f80bb1c0100003177756a00ba0100000089"
    "d9e8f166f2ff2b83240100006a008d70f6e86666f2ff833da476e500025a89f189c277078d0c850000000001d2894da8"
    "39d689d0ff750c0f46c68955ac505753e88bbbf8ff85c00f8541ffffff8b4da889f08b55ac39f10f4ec139c27ccde92b"
    "ffffff4783ff110f8521ffffff8d65f45b5e5f5dc35589e55789d7565389cb50833da476e500057605e8e65becff89d9"
    "e82b7ff8ff89fa89d9e8c2cef1ffc745f00c0000006a0053e8628bf2ff6a016a00d9e850d91c245753e8b2feffff6a01"
    "6a01d9e850d91c245753e8a1feffff83c43080bb1c0100003177436a00e89a65f2ffba0100000089d989c631c0890424"
    "01f683c609e8fd65f2ff2b832401000039c67c1a53e83683cdff5985c0750a6a0153e8f88af2ff585aff4df075878d65"
    "f45b5e5f5dc3cccccccccccccccccccc"
)
PIN = {
    0x05DE10: "6bb2e40f53ff7bdfa660",
    0x065380: "f6adddc7f0a1746f4ab1",
    0x065940: "c8d1c94e3b49aac1b537",
    0x06F420: "745864d0d82fdb1c5833",
    0x087DC0: "e36acdd6ffc14c6a11b4",
    0x08DFE0: "b2509af171f459004f8d",
    0x08E150: "f9e1c693bb05cc9465fd",
    0x0975A0: "a617513001a69f23e921",
    0x097930: "94049533db6aee64878c",
    0x09AB90: "3457370ab47e7b042066",
    0x0C4930: "be12d5953a454855055e",
    0x0DEA70: "70c5a6c797a9340b45d7",
    0x0ECCE0: "2adbbabf629fec9fcd61",
    0x0F3300: "7ddc6187a81d3b8f9905",
    0x0FAA20: "2e7a1280cd1f0f24dab7",
    0x10D210: "f3d1eb4751c49cb523c5",
    0x118A40: "d297fa6e7a26873cc6ca",
    0x121900: "aa7379db89c36049ed33",
    0x12E110: "872c425951545c262faa",
    0x13ECA0: "60b93e84c8f9d1f12744",
    0x13ED30: "e6cc8db886ba847f6cad",
    0x13EF17: "dc73b2ed7773ffde0e06",
    0x156B30: "b924d444093c6b9eb436",
    0x15E9D0: "83f7df7affb86ee8cfe6",
    0x1646E0: "05bdd97e1a18d8b0387c",
    0x179070: "9d22d1a5a2b77d752787",
    0x17A480: "6e80bcc8e64ea343982a",
    0x1B6CB0: "0b08ad4e3875daf6bc0a",
    0x1C62E0: "ae4987059b8d96062e2a",
    0x1D12C0: "db96f4c0131ae9d0a199",
    0x224420: "4a26cdfdf3772512f026",
    0x247B79: "4307b8aa859cfe87a997",
    0x247BA8: "932256b9eae65644be27",
    0x247BC6: "77c92eadf294667cede7",
    0x247E77: "04ff313ecb4d03ee71fc",
    0x24809C: "ffba3d1e8671bc9ead0f",
    0x248241: "4e59ae9c3c860e299b8f",
    0x248426: "3e5f5e1e88b0351a2a4b",
    0x2485E0: "ade335ab5eb5eb32e0fa",
    0x248628: "6583d740e2196efe9ca8",
    0x250B70: "b8554205ecb714c96f26",
    0x256120: "0f6860a3fd63ee2248f4",
    0x256230: "2948f42e420627411563",
    0x25CC20: "15c50993b138d3d7f518",
    0x25DEE0: "b793e346e18e6970206a",
    0x264AC0: "0f54cbf4c81a47001a6b",
    0x26CB60: "57781aca4e161d4b0721",
    0x28C2F0: "473d738ced66c3c26356",
    0x28D4A0: "8fe9db357979deff9ffc",
    0x28DC10: "b73fffc7fdcf89d63dda",
    0x28F2A0: "bc6eda5abe5bbae75f1a",
    0x2B3F40: "8231dee588f2d188d626",
    0x2B7D90: "975d72d1f80c4983f96f",
    0x2BAB20: "71f8f1f89ac3c4a19e54",
    0x2BACCA: "5bbc5bfabfc3553dfedc",
    0x2BB13C: "4c905af25a39f687b746",
    0x2BD3C0: "6338e210442cc56731a9",
    0x2BD440: "ca17b63d34e1588b1a86",
    0x2BD906: "573391b9f9a5ba9c1915",
    0x2BDB74: "6b6f590214f3dca97b91",
    0x2BDCAE: "642e0a4659f5592b62d2",
    0x2BDCC4: "4407cfa876339a8853a9",
    0x2BDCCB: "209bc37b63d809fbff3d",
    0x2BDCD6: "10b14bfd5d21ec17d5db",
    0x2BE91D: "ea47da07a2441153a69e",
    0x2BF942: "209bc37b63d809fbff3d",
    0x2BF992: "718316c1275a06af0a0b",
    0x2BF9A0: "53c3d7b03e71fd892c80",
    0x2BFB61: "91046df2aa008410555d",
    0x2BFBBD: "d1adf9921da124787ca8",
    0x2BFBE0: "6870f6232e21c6e9ffbb",
    0x2D82F0: "281a737e2a450ebe9726",
    0x2DCC10: "418de35ffe914482a427",
    0x2EC530: "56fdfb92063bcb2b6534",
    0x2EE400: "52dc969b739946c88659",
    0x2F7D00: "5c6d9ac3bc5d20afd582",
    0x31B000: "3c2fbf542597189e1749",
    0x31E02D: "1f2ceb83a5a2e007239f",
    0x31E580: "e9bdd1036a90519b11a8",
    0x31EFA0: "bc068a483aada821f35e",
    0x3220B0: "ad50ab5bfefd742a2663",
    0x322690: "cb13ea05048193853e91",
    0x3228A0: "7f292744b99cd7b30704",
    0x322980: "e861abaab68ae3d1e907",
    0x322BB0: "caec4bcba268c71dbd13",
    0x322BE4: "ee84203ae0b987659e43",
    0x322C59: "2fc8d413a60ff0c76666",
    0x322CD6: "eb6bd22f797260b29364",
    0x322EB0: "356e80b0bc021777c7d6",
    0x32327E: "05251ffe5c8d843e37b8",
    0x3237AC: "a034df089714c9e8b4d1",
    0x323870: "6172af9429798a9982cc",
    0x323BB3: "5069920a6bfeb6858e00",
    0x3241A3: "20b037f6c0f449813a25",
    0x324321: "d0dc11dbbace4ee91070",
    0x324730: "ebef752e13d8248ec4a4",
    0x328CE0: "fa673c5945af118eb198",
    0x329C50: "5569d545ac058f0d5f07",
    0x332940: "738b59279790703d58bd",
    0x343040: "675f648850b4e87fb68d",
    0x347F40: "2230c19aa37ccc646744",
    0x351D60: "f29f0ae5276e79a9ca2d",
    0x357960: "4938be17994d3303ca4a",
    0x35B2F0: "6e1084e048b5d6deae28",
    0x369133: "68f4c573b1a861f8ef25",
    0x36F380: "859f75fdda125e37b493",
    0x382200: "ac37501338f55249f22f",
    0x386940: "cdf6bd72b4adefa0f96c",
    0x38D3E0: "05f98b3b6e52a6814374",
    0x396F50: "a02f8672745fec63d677",
    0x3975F0: "74aff7af2a0b39f830f2",
    0x39C3F0: "6c6899110b0b37b8347a",
    0x3A5F20: "b6fec783930cf91e9ba6",
    0x3B9840: "c0d3aa6adfbad1f98138",
    0x3B9F60: "35f043a6e83bf5e0040f",
    0x3BA4B0: "e57f9c4f26d1281aaa90",
    0x3BAB20: "18729a5709bd6a48047e",
    0x3C0920: "68672f15dc1709baa5c2",
    0x3C8E00: "eca5cb657da764425b4d",
    0x3C98C0: "09511b110579e76c37a7",
    0x3CA060: "790d63ed0cbddc043676",
    0x3D2890: "879b022c4a80455f04d2",
    0x3D3390: "46ff9735ba95af6fb11d",
    0x3D62D0: "38b2f2dd5766adf8e958",
    0x3DBC10: "a9eb05c9cbf140a84612",
    0x3DC980: "60cc799555083abe99d3",
    0x3E1030: "9f122bd372c6d84d9ba1",
    0x3E21D0: "f01a82bf7ece309495ae",
    0x3E2310: "517e92d06f50ebf5d388",
    0x3E9340: "6d74bc40698f1d5a4df3",
    0x3E9740: "e656bd4547f91b863706",
    0x3E9A90: "90a8d2f71ad4c89ab8c3",
    0x3E9CD0: "25c5e480ab7bb3fc728a",
    0x3F59D0: "37698ba4cfa1fe0e67ee",
    0x41E2A0: "7e2cfd667ba3cfd745f5",
    0x4FE7A0: "4ae97a5bdbcfa2e55373",
    0x521598: "a9d26d181da5a7097262",
    0xE8922A: "bb3524fa8c809e675a20",
    0xE99FA4: "bb3524fa8c809e675a20",
}


def fingerprint() -> dict[int, str]:
    return {site.va: hashlib.sha256(site.patched).hexdigest()[:20] for site in economy.sites()}


def drift(current: dict[int, str]) -> list[str]:
    """The addresses whose written bytes differ from the pin (changed, new or gone)."""
    return [hex(va) for va in sorted(set(PIN) | set(current)) if PIN.get(va) != current.get(va)]


def repin_digests(image: bytes, touched_offsets) -> bytes:
    out = bytearray(image)
    sections = _sections(image)
    for index in {_section_for_offset(sections, at).index for at in touched_offsets}:
        section = next(x for x in sections if x.index == index)
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


FILL_CALL = 22          # roster_a + 22: fill's call (e8 rel32) of the need


def r15_windows() -> dict[int, bytes]:
    """roster_a and sq_c as revisions 14 and 15 wrote them: revision 16's roster_a with fill's call back on economy_need,
    sq_c's bytes from economy_need16 on back to the 0xCC fill; checked against PREVIOUS_REVISION_15."""
    import struct
    roster_a = bytearray(R16_ROSTER_A)
    assert roster_a[FILL_CALL] == 0xE8
    assert ROSTER_A + FILL_CALL + 5 + struct.unpack_from("<i", roster_a, FILL_CALL + 1)[0] == economy.SYMBOLS["economy_need16"]
    struct.pack_into("<i", roster_a, FILL_CALL + 1, economy.SYMBOLS["economy_need"] - (ROSTER_A + FILL_CALL + 5))
    need16 = economy.SYMBOLS["economy_need16"] - SQ_C
    sq_c = economy.WINDOWS[SQ_C][:need16].ljust(len(economy.WINDOWS[SQ_C]), b"\xcc")
    windows = {ROSTER_A: bytes(roster_a), SQ_C: sq_c}
    for va, code in windows.items():
        assert hashlib.sha256(code).hexdigest() == economy.PREVIOUS_REVISION_15[va], hex(va)
    return windows


def retail_r17_window() -> bytes:
    from tests.nfl2k5_supersim_draft_fixture import retail_bytes
    window = XbeImage(retail_bytes()).read(R17_WINDOW, 288)
    assert hashlib.sha256(window).hexdigest() == economy.R17_WINDOW_PINS[R17_WINDOW]
    return window


def r18_windows() -> dict[int, bytes]:
    """The windows revision 19 writes, as revision 18 left them; checked against PREVIOUS_REVISION_18."""
    from tests.nfl2k5_supersim_draft_fixture import retail_bytes
    at, old = KP_RUN
    pick = bytearray(economy.WINDOWS[KP_PICK])
    pick[at:at + len(old)] = old
    windows = {R17_WINDOW: R18_R17_A, KP_PICK: bytes(pick), R19_WINDOW: XbeImage(retail_bytes()).read(R19_WINDOW, 153)}
    for va, code in windows.items():
        assert hashlib.sha256(code).hexdigest() == economy.PREVIOUS_REVISION_18[va], hex(va)
    return windows


def lay(applied: bytes, windows: dict[int, bytes], *known: dict[int, bytes]) -> bytes:
    """``windows`` over an image, section digests repinned. A byte that no ``known`` revision wrote there belongs to another
    feature (the practice squad's call inside kp_pick on an updated v0.9 program) and stays."""
    image, out, touched = XbeImage(applied), bytearray(applied), []
    for va, code in windows.items():
        at = image.offset(va, len(code))
        for i, byte in enumerate(code):
            if out[at + i] in {revision[va][i] for revision in known if va in revision}:
                out[at + i] = byte
        touched.append(at)
    return repin_digests(bytes(out), touched)


def as_revision_18(applied: bytes) -> bytes:
    """A current image as revision 18 wrote it, section digests repinned."""
    return lay(applied, r18_windows(), economy.WINDOWS)


def r17_windows() -> dict[int, bytes]:
    """The windows revision 18 rewrote, as revision 17 wrote them; checked against PREVIOUS_REVISION_17."""
    windows = {}
    for va, runs in R17_BYTES.items():
        code = bytearray(economy.WINDOWS[va])
        for at, old in runs:
            code[at:at + len(old) // 2] = bytes.fromhex(old)
        windows[va] = bytes(code)
        assert hashlib.sha256(windows[va]).hexdigest() == economy.PREVIOUS_REVISION_17[va], hex(va)
    return windows


def as_revision_17(applied: bytes) -> bytes:
    """A current image as revision 17 wrote it, section digests repinned."""
    return lay(as_revision_18(applied), r17_windows(), economy.WINDOWS, r18_windows())


def as_revision_16(applied: bytes) -> bytes:
    """A current image as revision 16 wrote it: revision 16's roster_a, the new window retail, section digests repinned."""
    applied = as_revision_17(applied)
    assert hashlib.sha256(R16_ROSTER_A).hexdigest() == economy.PREVIOUS_REVISION_16[ROSTER_A]
    image, out, touched = XbeImage(applied), bytearray(applied), []
    for va, code in ((ROSTER_A, R16_ROSTER_A), (R17_WINDOW, retail_r17_window())):
        at = image.offset(va, len(code))
        out[at:at + len(code)] = code
        touched.append(at)
    return repin_digests(bytes(out), touched)


def as_revision_15(applied: bytes) -> bytes:
    """A current image with roster_a and sq_c as revision 15 wrote them and the new window retail, digests repinned."""
    applied = as_revision_16(applied)
    image, out, touched = XbeImage(applied), bytearray(applied), []
    for va, code in r15_windows().items():
        at = image.offset(va, len(code))
        out[at:at + len(code)] = code
        touched.append(at)
    return repin_digests(bytes(out), touched)


def as_revision_14(applied: bytes) -> bytes:
    """A current image as revision 14 wrote it: revision 15's roster_a and sq_c, and roster_n with depth_step[0][8] 0,
    section digests repinned."""
    applied = as_revision_15(applied)
    at = XbeImage(applied).offset(ROSTER_N, 537) + STEP_BYTE
    assert applied[at] == STEP_REV15
    out = bytearray(applied)
    out[at] = STEP_REV14
    return repin_digests(bytes(out), [at])


class RevisionPin(unittest.TestCase):
    def test_revision_matches_the_pin(self):
        """A bump without a re-pin, or a re-pin without a bump, fails here."""
        self.assertEqual(economy.REVISION, PIN_REVISION,
                         "economy.REVISION and PIN_REVISION differ: a revision bump needs the pin regenerated "
                         "(`python3 tests/mod_editor/test_b81_economy_revision_pins.py --print`)")

    def test_economy_bytes_unchanged_since_the_pinned_revision(self):
        """A one-byte economy change without a REVISION bump fails loudly."""
        changed = drift(fingerprint())
        self.assertEqual(changed, [], f"the franchise economy writes different bytes at {changed} but REVISION is still "
                                      f"{economy.REVISION}: bump REVISION, add a PREVIOUS_REVISION table + upgrade rule "
                                      "(an image built before this change reads 'foreign'), then re-pin")

    def test_a_one_byte_change_is_caught(self):
        """Fail-first witness: flipping one byte of one window (what the roster-logic lane did) is reported at that window."""
        for va in (ROSTER_N, 0x2BD440):
            window = bytearray(economy.WINDOWS[va])
            window[STEP_BYTE if va == ROSTER_N else 3] ^= 0x01
            with mock.patch.dict(economy.WINDOWS, {va: bytes(window)}):
                self.assertEqual(drift(fingerprint()), [hex(va)])
        self.assertEqual(drift(fingerprint()), [])

    def test_every_window_that_changed_since_the_last_revision_has_a_previous_table(self):
        """Revision 16 rewrote exactly roster_a and sq_c: the previous table names both with revision 15's digests (the
        revision-15 template's windows), which differ from revision 16's."""
        self.assertEqual(set(economy.PREVIOUS_REVISION_15), {ROSTER_A, SQ_C})
        old = r15_windows()
        self.assertNotEqual(old[ROSTER_A], R16_ROSTER_A)
        self.assertNotEqual(old[SQ_C], economy.WINDOWS[SQ_C])
        # r15_windows() asserts the digests: revision 16's roster_a differs only in fill's call target, sq_c only from
        # economy_need16 on (revision 17 left sq_c as revision 16 wrote it)
        changed = {i for i, (a, b) in enumerate(zip(old[ROSTER_A], R16_ROSTER_A)) if a != b}
        self.assertTrue(changed)
        self.assertLessEqual(changed, set(range(FILL_CALL + 1, FILL_CALL + 5)))

    def test_revision_17_rewrote_roster_a_only_and_added_one_window(self):
        """Revision 17 rewrote roster_a (upkeep calls economy_fb17 first) and took one new window; the previous table names
        roster_a with revision 16's digest, and the new window is a site only from revision 17 on."""
        self.assertEqual(set(economy.PREVIOUS_REVISION_16), {ROSTER_A})
        self.assertEqual(hashlib.sha256(R16_ROSTER_A).hexdigest(), economy.PREVIOUS_REVISION_16[ROSTER_A])
        self.assertNotEqual(R16_ROSTER_A, economy.WINDOWS[ROSTER_A])
        self.assertEqual(economy.REVISION_17_NEW, {R17_WINDOW})
        self.assertIn(R17_WINDOW, {s.va for s in economy.sites(17)})
        self.assertNotIn(R17_WINDOW, {s.va for s in economy.sites(16)})
        self.assertEqual(economy.SYMBOLS["economy_short"], R17_WINDOW)         # revision 19: economy_fb17's place

    def test_revision_18_took_no_new_window(self):
        """Outside roster_a and economy_cap only calls changed their target, or spare 0xCC bytes were taken."""
        old = r17_windows()                                          # asserts revision 17's digests
        self.assertEqual(set(economy.PREVIOUS_REVISION_17), set(R17_BYTES))
        for va, runs in R17_BYTES.items():
            if va not in (ROSTER_A, 0x2BD440):
                spare = len(old[va].rstrip(b"\xcc"))
                self.assertTrue(all(at >= spare or old[va][at - 1] in (0xE8, 0xE9) for at, _ in runs), hex(va))
        self.assertEqual({s.va for s in economy.sites(17)}, {s.va for s in economy.sites(18)})

    def test_revision_15_previous_table_is_unchanged(self):
        """Revision 15 rewrote exactly roster_n: the previous table names it with revision 14's digest, which is the current
        window with the one step byte back at 0."""
        self.assertEqual(set(economy.PREVIOUS_REVISION_14), {ROSTER_N})
        window = bytearray(economy.WINDOWS[ROSTER_N])
        self.assertEqual(window[STEP_BYTE], STEP_REV15)
        window[STEP_BYTE] = STEP_REV14
        self.assertEqual(hashlib.sha256(bytes(window)).hexdigest(), economy.PREVIOUS_REVISION_14[ROSTER_N])
        self.assertNotEqual(economy.PREVIOUS_REVISION_14[ROSTER_N], hashlib.sha256(economy.WINDOWS[ROSTER_N]).hexdigest())


class InPlaceUpgrade(unittest.TestCase):
    @staticmethod
    def window_offsets(image: bytes) -> set[int]:
        x = XbeImage(image)
        return {x.offset(va, len(economy.WINDOWS[va])) + i for va in {SQ_C, R17_WINDOW, KP_PICK, R19_WINDOW, *R17_BYTES}
                for i in range(len(economy.WINDOWS[va]))}

    def test_a_revision_15_image_reads_legacy_and_upgrades_two_windows(self):
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        applied, _ = economy.apply(retail_bytes())
        old = as_revision_15(applied)
        self.assertEqual(economy.status(old), "legacy")
        upgraded, receipt = economy.apply(old)
        self.assertEqual(upgraded, applied)                         # byte for byte the fresh current image
        self.assertEqual((receipt["revision"], receipt["upgraded_from"]), (economy.REVISION, "legacy"))
        sections = _sections(applied)
        digests = {h + i for h in (x.header_offset + 36 for x in sections) for i in range(20)}
        changed = [i for i, (a, b) in enumerate(zip(old, upgraded)) if a != b]
        self.assertTrue(changed)
        self.assertEqual([i for i in changed if i not in digests and i not in self.window_offsets(applied)], [])

    def test_a_revision_17_image_reads_legacy_and_upgrades_in_place(self):
        """The Saturday discs before this change upgrade byte for byte; a mix of the two revisions is refused."""
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        applied, _ = economy.apply(retail_bytes())
        old = as_revision_17(applied)
        self.assertEqual(economy.status(old), "legacy")
        upgraded, receipt = economy.apply(old)
        self.assertEqual(upgraded, applied)
        self.assertEqual((receipt["revision"], receipt["upgraded_from"]), (economy.REVISION, "legacy"))
        self.assertEqual({int(e["va"], 16) for e in receipt["edits"]}, set(R17_BYTES) | {R17_WINDOW, KP_PICK, R19_WINDOW})
        for va, code in r17_windows().items():
            at = XbeImage(applied).offset(va, len(code))
            mixed = repin_digests(applied[:at] + code + applied[at + len(code):], [at])
            self.assertEqual(economy.status(mixed), "foreign", hex(va))
            with self.assertRaises(economy.EconomyError):
                economy.apply(mixed)

    def test_a_revision_18_image_reads_legacy_and_upgrades_in_place(self):
        """The discs of 12/28 before this change upgrade byte for byte; a mix of the two revisions is refused."""
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        applied, _ = economy.apply(retail_bytes())
        old = as_revision_18(applied)
        self.assertEqual(economy.status(old), "legacy")
        upgraded, receipt = economy.apply(old)
        self.assertEqual(upgraded, applied)
        self.assertEqual({int(e["va"], 16) for e in receipt["edits"]}, {R17_WINDOW, KP_PICK, R19_WINDOW})
        for va, code in r18_windows().items():
            at = XbeImage(applied).offset(va, len(code))
            mixed = repin_digests(applied[:at] + code + applied[at + len(code):], [at])
            self.assertEqual(economy.status(mixed), "foreign", hex(va))
            with self.assertRaises(economy.EconomyError):
                economy.apply(mixed)

    def test_a_revision_16_image_reads_legacy_and_upgrades_in_place(self):
        """Tonight's revision-16 images (the r16 candidate) upgrade to revision 17 byte for byte."""
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        applied, _ = economy.apply(retail_bytes())
        old = as_revision_16(applied)
        self.assertEqual(economy.status(old), "legacy")
        upgraded, receipt = economy.apply(old)
        self.assertEqual(upgraded, applied)
        self.assertEqual((receipt["revision"], receipt["upgraded_from"]), (economy.REVISION, "legacy"))
        self.assertEqual(economy.apply(upgraded)[0], upgraded)

    def test_foreign_or_misplaced_revision_17_window_bytes_are_refused(self):
        """The r17 review, defect 1: the new window is checked on the input itself. One flipped byte in it on an
        applied image, on a retail image, or on a revision-15 image reads foreign; so does the current window written into
        a retail or a revision-15 image (no build ever wrote either). The clean images keep their states."""
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        retail = retail_bytes()
        applied, _ = economy.apply(retail)
        r15 = as_revision_15(applied)
        self.assertEqual([economy.status(x) for x in (retail, applied, r15)], ["retail", "applied", "legacy"])

        def with_window(image, data):
            at = XbeImage(image).offset(R17_WINDOW, len(data))
            out = bytearray(image)
            out[at:at + len(data)] = data
            return repin_digests(bytes(out), [at])

        for label, base in (("applied", applied), ("retail", retail), ("revision 15", r15)):
            window = bytearray(XbeImage(base).read(R17_WINDOW, 288))
            window[17] ^= 0x01
            flipped = with_window(base, bytes(window))
            self.assertEqual(economy.status(flipped), "foreign", f"{label} with one byte of the window flipped")
            with self.assertRaises(economy.EconomyError):
                economy.apply(flipped)
        for label, base in (("retail", retail), ("revision 15", r15)):
            mixed = with_window(base, economy.WINDOWS[R17_WINDOW])
            self.assertEqual(economy.status(mixed), "foreign", f"{label} with revision 17's window written")
            with self.assertRaises(economy.EconomyError):
                economy.apply(mixed)

    def test_mixed_revision_16_and_17_images_are_refused(self):
        """roster_a calling economy_fb17 with the window still retail, or revision 16's roster_a with the new window
        written: neither is an image any build wrote, and both read foreign (apply refuses them)."""
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        applied, _ = economy.apply(retail_bytes())
        image = XbeImage(applied)
        for va, code in ((R17_WINDOW, retail_r17_window()), (ROSTER_A, R16_ROSTER_A)):
            out = bytearray(applied)
            at = image.offset(va, len(code))
            out[at:at + len(code)] = code
            mixed = repin_digests(bytes(out), [at])
            self.assertEqual(economy.status(mixed), "foreign", hex(va))
            with self.assertRaises(economy.EconomyError):
                economy.apply(mixed)

    def test_a_revision_14_image_reads_legacy_and_upgrades_in_place(self):
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        retail = retail_bytes()
        applied, _ = economy.apply(retail)
        old = as_revision_14(applied)
        self.assertEqual(economy.status(applied), "applied")
        self.assertEqual(economy.status(old), "legacy")
        upgraded, receipt = economy.apply(old)
        self.assertEqual(economy.status(upgraded), "applied")
        self.assertEqual(upgraded, applied)                         # byte for byte the fresh current image
        self.assertEqual(receipt["revision"], economy.REVISION)
        self.assertEqual(receipt["upgraded_from"], "legacy")
        at = XbeImage(applied).offset(ROSTER_N, 537) + STEP_BYTE
        sections = _sections(applied)
        digests = {h + i for h in (x.header_offset + 36 for x in sections) for i in range(20)}
        changed = [i for i, (a, b) in enumerate(zip(old, upgraded)) if a != b]
        self.assertIn(at, changed)
        self.assertEqual([i for i in changed if i != at and i not in digests and i not in self.window_offsets(applied)], [])

    def test_a_revision_14_image_with_another_window_edited_stays_foreign(self):
        """Only the exact revision-14 roster_n upgrades: a second changed byte in it (or in another window) is refused."""
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        applied, _ = economy.apply(retail_bytes())
        old = bytearray(as_revision_14(applied))
        at = XbeImage(applied).offset(ROSTER_N, 537) + STEP_BYTE + 1
        old[at] ^= 0x01
        self.assertEqual(economy.status(repin_digests(bytes(old), [at])), "foreign")

    def test_the_beta_81_preview_executable_upgrades_in_place(self):
        path = os.environ.get("NFL2K5_B81_PREVIEW_9AE8A19C9_XBE")
        if not path or not Path(path).is_file():
            self.skipTest("NFL2K5_B81_PREVIEW_9AE8A19C9_XBE not loaded (the 9ae8a19c9 preview default.xbe, 88c0e059)")
        preview = Path(path).read_bytes()
        self.assertEqual(economy.status(preview), "legacy")
        upgraded, receipt = economy.apply(preview)
        self.assertEqual(economy.status(upgraded), "applied")
        self.assertEqual(receipt["revision"], economy.REVISION)
        at = XbeImage(preview).offset(ROSTER_N, 537) + STEP_BYTE
        self.assertEqual((preview[at], upgraded[at]), (STEP_REV14, STEP_REV15))
        # the revision-14 window digest in the preview is the pinned one
        self.assertEqual(hashlib.sha256(XbeImage(preview).read(ROSTER_N, 537)).hexdigest(),
                         economy.PREVIOUS_REVISION_14[ROSTER_N])

    def test_the_released_v09_executable_still_upgrades(self):
        path = os.environ.get("NFL2K5_V09_RELEASED_XBE")
        if not path or not Path(path).is_file():
            self.skipTest("NFL2K5_V09_RELEASED_XBE not loaded (source b81/env.sh)")
        v09 = Path(path).read_bytes()
        self.assertEqual(economy.status(v09), "legacy")
        upgraded, receipt = economy.apply(v09)
        self.assertEqual(economy.status(upgraded), "applied")
        self.assertEqual(receipt["upgraded_from"], "legacy")
        # v0.9's roster_n is an older revision's: the revision-14 rule writes the current window, revision 15's included
        self.assertEqual(XbeImage(upgraded).read(ROSTER_N, 537), economy.WINDOWS[ROSTER_N])
        self.assertEqual(economy.apply(upgraded)[0], upgraded)


if __name__ == "__main__":
    if "--print" in sys.argv:
        print(f"PIN_REVISION = {economy.REVISION}")
        print("PIN = {")
        for va, digest in fingerprint().items():
            print(f'    0x{va:06X}: "{digest}",')
        print("}")
    else:
        unittest.main()
