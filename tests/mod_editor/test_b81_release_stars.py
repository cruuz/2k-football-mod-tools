"""The release's star list belongs to the release's roster.

The recipes name the star players by record number. The list of beta 80 was carried from roster to roster: in the end
83 of its 250 men were no longer among the best third at their position, and the best end in the league had no star. So
the list of every recipe is worked out again here from the roster edits that recipe builds (tools/b81/b81_release_stars.py).
A new roster needs: python3 tools/b81/b81_release_stars.py FOLDER_128 FOLDER_64 --write --gates
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "b81")]
SOURCES = Path(os.environ.get("NFL2K5_B81_STANDARD_SOURCES", "/media/user/Storage/2K5-project/beta81/v10-sources-128"))
for name, path in (("NFL2K5_RETAIL_EXTRACTION", ROOT / "extracted"), ("NFL2K5_RETAIL_XISO", ROOT / "ESPN NFL 2K5 (USA).xiso.iso")):
    if path.exists():
        os.environ.setdefault(name, str(path))
import b81_release_stars as stars  # noqa: E402

READY = (SOURCES / "recipe.json").is_file() and (stars.retail_folder() / "default.xbe").is_file() \
    and Path(os.environ.get("NFL2K5_RETAIL_XISO", "")).is_file() and importlib.util.find_spec("unicorn") is not None


class GateLists(unittest.TestCase):
    def test_every_release_gate_names_the_same_men_once(self):
        lists = stars.gate_lists()
        self.assertEqual(sorted(lists), ["softdrink", "softdrink_redskins_kept", "softdrink_trimmed_intro"])
        first = lists["softdrink"]
        self.assertEqual(len(first), len(set(first)))
        self.assertGreaterEqual(len(first), 250)
        self.assertTrue(all(tags == first for tags in lists.values()))


@unittest.skipUnless(READY, "private release sources (NFL2K5_B81_STANDARD_SOURCES) or the original disc absent")
class ListFollowsRoster(unittest.TestCase):
    def test_the_star_list_is_the_rule_on_the_recipes_own_roster(self):
        for memory in (128, 64):
            folder = SOURCES.parent / f"v10-sources-{memory}"
            if not (folder / "recipe.json").is_file():
                continue
            tags, rows, roster = stars.stars_of(folder)
            self.assertGreaterEqual(len(tags), 250)
            self.assertEqual([r["label"] for r in rows if r["shown"] >= 90 and not r["star"]], [])
            for name in stars.DOCUMENTS:
                with self.subTest(memory=memory, document=name, roster=roster):
                    self.assertEqual(stars.saved(folder / name), tags, "run tools/b81/b81_release_stars.py --write --gates")
            if memory == 128:
                self.assertEqual(stars.gate_lists()["softdrink"], tags)


FINAL_BUILD = os.environ.get("NFL2K5_B81_FINAL_BUILD")


@unittest.skipUnless(FINAL_BUILD and Path(FINAL_BUILD).is_file() and FINAL_BUILD.lower().endswith(".iso")
                     and importlib.util.find_spec("unicorn") is not None,
                     "set NFL2K5_B81_FINAL_BUILD to the finished disc")
class FinishedDisc(unittest.TestCase):
    def test_the_stars_on_the_disc_are_the_rule_on_the_discs_own_roster(self):
        count, missing, extra = stars.disc_misses(Path(FINAL_BUILD))
        self.assertGreaterEqual(count, 250)
        self.assertEqual((missing, extra), ([], []), "the disc was built with the star list of another roster")


if __name__ == "__main__":
    unittest.main()
