"""Majestic 13's executable owner composes with the generic in-game MyCareer (beta 82).

Found on the route B trial disc (2026-12-10): with the venue installed, the Studio read MyCareer "foreign". The venue's
owner (``nfl2k5_majestic13_xbe``) redirects the per-frame update list's call to the cloud-shadow update at 0x64D86
(call 0x9D580 becomes call 0x9E0C0), and the generic MyCareer owner hashes that routine as one of its native contexts
(``nfl2k5_my_career_mode.GUARDS``: 0x64CD0, 0x1A4 bytes). The game's bytes were right; the Studio's readback, and
with it every build step and companion that validates MyCareer, refused the executable ("foreign native career
context at 0x64cd0"). ``check_context`` now accepts that call only after the Majestic 13 owner's complete status reads
applied, and restores the retail call in its private hash view: the same pattern as the lineman rating, the defensive
try, the dynamic kickoff and the other companions (test_b76_lineman_with_mycareer).

The retail-backed class skips without the private USA default.xbe; no retail bytes here.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for entry in (REPO, REPO / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from mod_editor.core import nfl2k5_majestic13_xbe as owner  # noqa: E402
from mod_editor.core import nfl2k5_my_career_mode as mode  # noqa: E402
from tests.nfl2k5_my_career_fixture import XBE  # noqa: E402

CALL = next(site for site in owner.SITES if site[0] == "majestic13_call")
SPANS = [(va, va + len(retail), label) for label, va, retail, _applied, _section in owner.SITES]
SPANS.append((owner.FRANCHISE_VA, owner.FRANCHISE_VA + 8, owner.FRANCHISE_SITE[0]))


def _poke(payload, va, data):
    """``payload`` with ``data`` at ``va`` and the touched section's digest re-pinned (a consistent executable)."""
    from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
    from mod_editor.core.nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    out = bytearray(payload)
    at = image.offset(va, len(data))
    out[at:at + len(data)] = data
    header = image.section(va, len(data)).header
    for section in _sections(payload):
        if section.header_offset == header:
            out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


class ShapeTests(unittest.TestCase):
    """No game files: where the owner's sites lie against MyCareer's pinned contexts and its own edits."""

    def test_the_call_site_lies_wholly_inside_exactly_one_mycareer_guard(self):
        _label, va, retail, _applied, _section = CALL
        covering = [(start, size) for start, size, _digest in mode.GUARDS if start <= va and va + len(retail) <= start + size]
        self.assertEqual(covering, [(0x64CD0, 0x1A4)])
        straddling = [(start, size) for start, size, _digest in mode.GUARDS
                      if start < va + len(retail) and va < start + size and (start, size) not in covering]
        self.assertEqual(straddling, [])

    def test_every_other_site_lies_outside_every_mycareer_guard(self):
        for start, end, label in SPANS:
            if label == CALL[0]:
                continue
            hits = [(g, size) for g, size, _digest in mode.GUARDS if g < end and start < g + size]
            self.assertEqual(hits, [], label)

    def test_the_owner_keeps_the_site_tuple_mycareer_reads(self):
        # check_context takes the call site as the LAST row of SITES: (label, va, retail, applied, section)
        self.assertEqual(owner.SITES[-1], CALL)
        self.assertEqual((CALL[1], CALL[2].hex(), CALL[3].hex()), (0x64D86, "e8f5870300", "e835930300"))


@unittest.skipUnless(XBE.is_file(), "the private USA default.xbe is not on this machine")
class CompositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = XBE.read_bytes()
        cls.majestic_only = owner.apply(cls.retail)[0]
        cls.career_only = mode.apply(cls.retail)[0]
        cls.career_first = owner.apply(cls.career_only)[0]          # the build's order: MyCareer, then the venue
        cls.majestic_first = mode.apply(cls.majestic_only)[0]

    def test_no_mycareer_edit_touches_a_majestic_13_site(self):
        diff = [i for i, (a, b) in enumerate(zip(self.retail, self.career_only)) if a != b]
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(self.retail)
        for start, end, label in SPANS:
            at = image.offset(start, end - start)
            self.assertFalse([i for i in diff if at <= i < at + end - start], label)

    def test_both_orders_build_the_same_bytes_and_both_owners_read_applied(self):
        self.assertEqual(self.career_first, self.majestic_first)
        for payload in (self.career_first, self.majestic_first):
            self.assertEqual(mode.status(payload), "applied")
            self.assertEqual(owner.status(payload), "applied")
        self.assertEqual(mode.status(self.career_only), "applied")
        self.assertEqual(mode.status(self.majestic_only), "retail")
        self.assertEqual(owner.status(self.career_only), "retail")

    def test_replaying_either_owner_is_a_no_op(self):
        again, _receipt = mode.apply(self.career_first)
        self.assertEqual(again, self.career_first)
        again, _receipt = owner.apply(self.career_first)
        self.assertEqual(again, self.career_first)

    def test_the_franchise_switch_composes_too(self):
        switched = owner.apply(self.career_only, franchise_super_bowl=True)[0]
        self.assertEqual(mode.status(switched), "applied")
        self.assertEqual((owner.status(switched), owner.franchise_status(switched)), ("applied", "applied"))

    def test_reverting_majestic_13_is_exact_and_leaves_mycareer_applied(self):
        reverted, _receipt = owner.revert(self.career_first)
        self.assertEqual(reverted, self.career_only)
        self.assertEqual(mode.status(reverted), "applied")

    def test_the_call_is_accepted_only_from_a_complete_majestic_13_install(self):
        _label, va, retail, applied, _section = CALL
        # the redirected call alone (its target function is still retail's dead code): not this owner's install
        call_only = _poke(self.career_only, va, applied)
        self.assertEqual(owner.status(call_only), "foreign")
        self.assertEqual(mode.status(call_only), "foreign")
        # a call somewhere else from a complete install is not the owner's call
        aimed = _poke(self.career_first, va, bytes.fromhex("e8f6870300"))
        self.assertEqual(owner.status(aimed), "foreign")
        self.assertEqual(mode.status(aimed), "foreign")
        # the five other sites without the call: MyCareer's context is retail's again, so it reads applied; the venue's
        # owner itself calls that partial state foreign
        no_call = _poke(self.career_first, va, retail)
        self.assertEqual(mode.status(no_call), "applied")
        self.assertEqual(owner.status(no_call), "foreign")


if __name__ == "__main__":
    unittest.main()
