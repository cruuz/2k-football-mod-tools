"""Hotfix 81.2: owners whose pinned surroundings another owner of 81.2 writes into still read as installed.

Two of them had not been told: the coach's kernel (the playbook loader 0xE0D90 now also holds the starter's call and the limit of 50
saved substitutions) and the player star (the ring code 0xF9030 now asks our code for a tapped sprint). On a finished disc both would
have read "foreign". The pinned USA retail default.xbe is patched here; skipped when absent.
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_coach_ai as coach, nfl2k5_human_tap_burst as burst, nfl2k5_player_star as star
from mod_editor.core import nfl2k5_rdata_sites as rdata, nfl2k5_substitution_limit as limit
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe


class Neighbours(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()

    def test_the_coach_reads_beneath_the_substitution_limit_and_nothing_else(self):
        self.assertEqual(coach.status(self.retail), "retail")
        limited, _ = limit.apply(self.retail)
        self.assertEqual(coach.status(limited), "retail")
        strange = bytearray(limited)
        strange[rdata.offset_of(limited, limit.SITE_VA)] ^= 1
        self.assertEqual(limit.status(bytes(strange)), "foreign")
        self.assertEqual(coach.status(bytes(strange)), "foreign")

    def test_the_star_refuses_a_strange_ring(self):
        _, hook, before = burst.RING_HOOK
        starred, _ = star.apply(self.retail)
        self.assertEqual(star.status(starred), "applied")
        at = rdata.offset_of(starred, hook)
        self.assertEqual(starred[at:at + len(before)], before)
        strange = bytearray(starred)
        strange[at:at + 5] = b"\xe8\x00\x00\x00\x00"
        self.assertEqual(star.status(bytes(strange)), "foreign")


if __name__ == "__main__":
    unittest.main()
