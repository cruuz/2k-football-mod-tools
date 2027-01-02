"""Beta 81.1 (hf811 D1): the CPU deferral's notice says who gets the ball after halftime (option A of 12/30).

Since hotfix 81.2 the person is not asked any more when the computer defers (test_hf812_coin_toss.py), so this notice is no
longer shown; its 128 bytes stay, because the discs of 81.1 are recognized by them. What follows is the story of 81.1.
In 81.1 a CPU that won the opening toss and deferred received the second-half kickoff, whatever the loser chose. Players who chose Kick took the second kickoff for a fault, because the notice only said "CPU deferred. Choose for the
first half." Only the owner's 128-byte notice changes; code, hooks, data and their places stay. A disc with the old
notice (v0.9 with its update, v0.10) reads "previous" and apply() writes the new notice into the same bytes, so the
result equals a fresh build byte for byte. Native menu runs: tests/mod_editor/test_nfl2k5_b69_rules.py (CoinTests and
CoinWithTheCardTests read the line the game copies, 0xC38334, against coin.NOTICE)."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe
from mod_editor.core import nfl2k5_coin_defer as coin
from mod_editor.core import nfl2k5_rules_patch as common
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

OLD = "CPU deferred. Choose for the first half."


class NoticeTextTests(unittest.TestCase):
    def test_the_notice_names_the_second_half_and_fits_the_copy(self):
        self.assertIn("after halftime", coin.NOTICE)
        self.assertTrue(coin.NOTICE.startswith("CPU deferred."))
        self.assertLessEqual(len(coin.NOTICE), 63)          # the question and the card copy 63 letters, then the 0
        self.assertEqual(len(coin.encode_options()), 128)
        self.assertEqual(coin.encode_options()[:2 * len(coin.NOTICE) + 2], (coin.NOTICE + "\0").encode("utf-16le"))
        self.assertEqual(coin.PREVIOUS_NOTICES, (OLD,))
        self.assertEqual(coin.decode_options(coin.encode_options()), {})
        self.assertEqual(coin.decode_options(coin._notice_bytes(OLD)), {})
        with self.assertRaises(ValueError):
            coin.decode_options(coin._notice_bytes("CPU deferred."))


class PreviousNoticeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.current = coin.apply(cls.retail)[0]
        cls.old = space.install_read_only(cls.current, coin.OWNER, coin._notice_bytes(OLD),
                                          previous=coin.encode_options())[0]

    def notice(self, payload):
        places = common.allocations(payload, coin)
        return XbeImage(payload).read(places["read_only"]["va"], 128)

    def test_a_fresh_build_writes_the_new_notice(self):
        self.assertEqual(coin.status(self.current), "applied")
        self.assertEqual(self.notice(self.current), coin.encode_options())
        self.assertEqual(coin.apply(self.current)[1]["changed_bytes"], 0)

    def test_the_old_notice_reads_previous_and_becomes_a_fresh_build(self):
        self.assertEqual(coin.status(self.old), "previous")
        self.assertEqual(coin.verify(self.old)["status"], "previous")
        up, receipt = coin.apply(self.old)
        self.assertEqual(up, self.current)
        self.assertTrue(receipt["notice_upgraded"])
        self.assertEqual(receipt["status"], "applied")
        self.assertGreater(receipt["changed_bytes"], 0)
        self.assertEqual(coin.apply(up)[1]["changed_bytes"], 0)

    def test_only_the_notice_and_the_seals_differ(self):
        places = common.allocations(self.current, coin)
        image = XbeImage(self.current)
        start = image.offset(places["read_only"]["va"])
        changed = [i for i, (a, b) in enumerate(zip(self.old, self.current)) if a != b]
        inside = [i for i in changed if start <= i < start + 128]
        self.assertEqual(len(self.old), len(self.current))
        self.assertTrue(inside)
        # outside the notice only digests: the section's 20-byte digest and two 32-byte seals of the scale-out space
        outside = [i for i in changed if not start <= i < start + 128]
        runs = [1]
        for a, b in zip(outside, outside[1:]):
            runs[-1:] = [runs[-1] + 1] if b == a + 1 else [runs[-1], 1]
        self.assertEqual(sorted(runs), [20, 32, 32], outside)

    def test_the_beta80_code_with_the_old_notice_upgrades_both(self):
        places = common.allocations(self.current, coin)
        code, _sites = coin.previous(places)[1]
        beta80 = space.install_code(self.old, coin.OWNER, code, previous=coin.code_for(places))[0]
        self.assertEqual(coin.status(beta80), "previous")
        up, receipt = coin.apply(beta80)
        self.assertEqual(up, self.current)
        self.assertTrue(receipt["upgraded"] and receipt["notice_upgraded"])

    def test_any_other_notice_is_foreign(self):
        other = space.install_read_only(self.current, coin.OWNER, coin._notice_bytes("CPU deferred."),
                                        previous=coin.encode_options())[0]
        self.assertEqual(coin.status(other), "foreign")
        with self.assertRaises(ValueError):
            coin.apply(other)

    def test_retail_stays_retail(self):
        self.assertEqual(coin.status(self.retail), "retail")
        self.assertIsNone(coin._previous_notice(self.retail))


if __name__ == "__main__":
    unittest.main()
