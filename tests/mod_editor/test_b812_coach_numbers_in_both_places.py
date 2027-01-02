"""81.2: a head coach's tendencies stand in two places, and both must say the same.

The roster's coach record (nfl2k5_roster_records.COACH_TENDENCY_GROUPS) is what the game starts with; the coach profile in
the club's playbook (nfl2k5_coach_ai) then overwrites the run shares and the hurry-up share of every club the computer
plays. Beta 81.2 corrected the hurry-up numbers (Washington 23 to 2, Tennessee 1 to 10); a disc whose playbooks were not
compiled again kept the old ones and Washington went on hurrying. These tests read both places for all 32 clubs, in the
shipped data and on finished discs (NFL2K5_B812_BUILT_DISCS: paths separated by os.pathsep)."""
from __future__ import annotations

import json
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_coach_ai as ai  # noqa: E402
from mod_editor.core import nfl2k5_coach_staff as staff  # noqa: E402
from mod_editor.core import nfl2k5_playbook_pack as packs  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402

DISCS = [Path(p) for p in os.environ.get("NFL2K5_B812_BUILT_DISCS", "").split(os.pathsep) if p]
PRIOR = 20                          # nfl2k5_coach_2026_data.CELL_PRIOR_CALLS: a cell of the record is pulled toward the coach's own share
RUNS = ("run_share", "run_by_score", "run_redzone", "run_by_down_distance")      # the groups the profile holds too
STATS = 32 + ai.PROFILE_OFFSET + ai.HEADER_SIZE + 668            # context 0x20B8: overall pass and run calls, then 23 pairs
HURRY = 32 + ai.PROFILE_OFFSET + ai.HEADER_SIZE + 764            # context 0x2186: the hurry-up roll


def percent(numerator, denominator, share):
    return 100 * (numerator + PRIOR * share) / (denominator + PRIOR)


def from_data(value):
    """The record's numbers worked out from a club's play-calling file (data/vip/coaches)."""
    s = value["native_statistics"]
    share = s["run_calls"] / (s["run_calls"] + s["pass_calls"])
    cell = lambda r: percent(r["numerator"], r["denominator"], share)
    rate = value["native_decision_projections"]["no_huddle"]["rate"]
    return dict(run_share=[100 * share], run_by_score=[cell(r) for r in s["score"]], run_redzone=[cell(s["redzone"])],
                run_by_down_distance=[cell(r) for r in s["down_distance"]], no_huddle=[100 * rate / (4 - 3 * rate)])


def from_book(resource):
    """The same numbers from the profile in a playbook; None for a book without one (LITE, somebody's own book)."""
    at = 32 + ai.PROFILE_OFFSET
    if resource[at:at + 8] != ai.MAGIC:
        return None
    passes, runs = struct.unpack_from("<HH", resource, STATS)
    pairs = [struct.unpack_from("<HH", resource, STATS + 4 + 4 * i) for i in range(23)]
    share = runs / (passes + runs)
    cells = [percent(n, d, share) for d, n in pairs]
    hurry, calls = struct.unpack_from("<HH", resource, HURRY)[::-1]
    return dict(run_share=[100 * share], run_by_score=cells[:6], run_redzone=cells[6:7], run_by_down_distance=cells[7:],
                no_huddle=[100 * hurry / (calls + 1)])


def from_record(body, coach):
    out = {}
    for name in RUNS + ("no_huddle",):
        offset, count, _kind = rr.COACH_TENDENCY_GROUPS[name]
        out[name] = list(body[coach + offset:coach + offset + count])
    return out


def differences(record, profile):
    """Groups that do not say the same: a record holds whole percents, so up to one point is rounding."""
    return {name: (record[name], [round(x, 1) for x in profile[name]]) for name in record
            if any(abs(a - b) > 1 for a, b in zip(record[name], profile[name]))}


def compare(disc):
    """{club: (record, profile or None)} of a finished disc, for all 32 clubs."""
    module, out = packs._outer_image(), {}
    with module.OuterImage(disc) as archive:
        roster = rr.RosterDocument(archive.read_entry(5)[32:])
        for index, club in enumerate(staff.clubs()[:32]):
            out[club.team] = (from_record(roster.body, roster.teams[index].coach_offset),
                              from_book(archive.read_entry(module.BOOK_ENTRIES[club.book])))
    return out


class BothPlaces(unittest.TestCase):
    def test_the_shipped_data_agree_for_every_club(self):
        records = json.loads((ROOT / "data/nfl2k5_coaches_2026.json").read_text(encoding="utf-8"))["coaches"]
        self.assertEqual(len(records), 32)
        for team, entry in sorted(records.items()):
            value = json.loads((ROOT / "data/vip/coaches" / f"{team}.json").read_text(encoding="utf-8"))
            self.assertEqual(value["coach"], entry["coach"], team)
            t = entry["tendencies"]
            record = {n: t[n] if isinstance(t[n], list) else [t[n]] for n in RUNS + ("no_huddle",)}
            self.assertEqual(differences(record, from_data(value)), {}, team)

    def test_one_old_number_is_found(self):
        value = json.loads((ROOT / "data/vip/coaches/WAS.json").read_text(encoding="utf-8"))
        profile = from_data(value)
        record = {n: [round(x) for x in v] for n, v in profile.items()}
        self.assertEqual(differences(record, profile), {})
        record["no_huddle"] = [23]                  # v0.10.1's number for Washington
        self.assertEqual(list(differences(record, profile)), ["no_huddle"])

    @unittest.skipUnless(DISCS, "no finished disc named (NFL2K5_B812_BUILT_DISCS)")
    def test_finished_discs_agree_for_every_club(self):
        for disc in DISCS:
            clubs = compare(disc)
            self.assertEqual(len(clubs), 32)
            with self.subTest(disc=disc.name):
                wrong = {team: differences(a, b) for team, (a, b) in clubs.items() if b is not None}
                self.assertEqual({t: d for t, d in wrong.items() if d}, {})


if __name__ == "__main__":
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_file():
        for name in sys.argv[1:]:
            clubs = compare(Path(name))
            print(name, "| clubs", len(clubs), "| with a profile", sum(b is not None for _, b in clubs.values()))
            for team, (a, b) in clubs.items():
                d = differences(a, b) if b else {}
                print(f"  {team:4} hurry-up: roster {a['no_huddle'][0]:3}  playbook", f"{b['no_huddle'][0]:5.1f}" if b else "none",
                      "| DIFFERENT: " + "; ".join(f"{k} {v}" for k, v in d.items()) if d else "| same")
    else:
        unittest.main()
