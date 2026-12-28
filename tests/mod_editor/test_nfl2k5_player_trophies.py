"""The 32 player trophies: today's men, rules a good day can reach, and one number each on the roster; all of it or nothing."""
import datetime as dt
import os
import struct

import pytest

from mod_editor.core import nfl2k5_career_stats as cs, nfl2k5_player_trophies as trophies
from tests.mod_editor.test_nfl2k5_honors_history import body_with
from tests.mod_editor.test_nfl2k5_team_history import entry, games

RETAIL = os.environ.get("NFL2K5_RETAIL_XBE")


def league(leave_out=(), twice=()):
    men = [t for n, t in enumerate(trophies.TROPHIES) if n not in leave_out] + [trophies.TROPHIES[n] for n in twice]
    rows = [dict(first=t.first, last=t.last, birth=dt.date.fromisoformat(t.born), count=3, stream=None if n == 4 else games(range(3)))
            for n, t in enumerate(men)]
    return body_with([dict(first="Some", last="Body", birth=dt.date(1999, 1, 1), count=4, stream=games([1, 2], extra=(entry(2, 87, 5),))), *rows])


def words(body):
    return cs.decode_body(body).history_words


def test_the_list_is_whole():
    assert len(trophies.TROPHIES) == 32 == len({(t.first, t.last) for t in trophies.TROPHIES}) == len({t.rule for t in trophies.TROPHIES})
    for t in trophies.TROPHIES:
        assert 1 <= len(t.rule) <= 3 and all(v == trophies.NONE or v > 0 for _f, v in t.rule)
        # "none at all" and a share of completions are true at kickoff too, so they may only count at the end
        assert t.at_end == any(v == trophies.NONE or v < 1 for _f, v in t.rule), t.last
        assert ("%%" in t.words) == any(0 < v < 1 for _f, v in t.rule) and "%" not in t.words.replace("%%", "")
        for field, value in t.rule:
            if value > 1:
                assert str(int(value)) in t.words, t.last
    pool = trophies._program()["pool"][1]
    assert len(pool) == trophies.POOL_END - trophies.POOL


def test_every_word_of_a_line_is_asked():
    """Each phrase of a line stands for one statistic, and each statistic of the rule for one phrase."""
    say = {"receiving yards": "YARDS_RECEIVING", "receiving TD": "RECEIVING_TD", "kick/punt return TD": "SPECIAL_TD", "sack": "SACKS",
           "interception": "INTERCEPTIONS", "forced fumble": "FORCED", "passing yards": "YARDS_PASSING", "pass yds": "YARDS_PASSING",
           "rush yds": "YARDS_RUSHING", "rushing yards": "YARDS_RUSHING", "interception TD": "INTERCEPTION_TD", "TD": "TOUCHDOWNS",
           "rushing TD": "RUSHING_TD", "passing TD": "PASSING_TD", "tkls for loss": "FOR_LOSS", "tackle": "TACKLES", "defensive TD": "DEFENSIVE_TD",
           "catche": "CATCHES", "reception": "CATCHES", "yard field goal": "FIELD_GOAL", "punt return TD": "PUNT_TD",
           "yds after catch": "AFTER_CATCH", "interceptions/forced fumble": "TAKEAWAYS", "completion": "COMPLETION",
           "no turnovers": "THROWN_AWAY FUMBLES_LOST", "no fumbles": "FUMBLES", "no drops": "DROPS", "never sacked": "SACKED"}
    for number, t in enumerate(trophies.TROPHIES, 1):
        words, asked = t.words, {}
        assert words.endswith(" in first half") == (number == trophies.FIRST_HALF)
        words = words.removesuffix(" in first half")
        if words.endswith(" (25 attempts min)"):
            asked[trophies.ATTEMPTS], words = 25, words.removesuffix(" (25 attempts min)")
        for part in words.split(", "):
            if part in say:                                                    # "no ...", "never ..."
                asked |= {getattr(trophies, name): trophies.NONE for name in say[part].split()}
                continue
            value, what = part.split(" ", 1)
            what = what if what in say else what.removesuffix("s")
            asked[getattr(trophies, say[what])] = float(value[:-2]) / 100 if value.endswith("%%") else int(value)
        assert asked == dict(t.rule), (number, t.words)


def test_every_man_gets_his_number_and_nothing_else_changes():
    body = league()
    assert trophies.roster_status(body) == "retail"
    out = trophies.mark(body)
    assert trophies.roster_status(out) == "applied" and trophies.mark(out) == out and len(out) == len(body)
    before, after = words(body), words(out)
    marks = [w & 0xFFFF for key in sorted(after) for w in after[key] if w >> 16 & 0x7F == trophies.FIELD]
    assert marks == list(range(1, 33))
    last = 0x80000000
    for key in before:
        assert [w & ~last for w in after[key] if w >> 16 & 0x7F != trophies.FIELD] == [w & ~last for w in before[key]]
        assert not after[key] or after[key][-1] & last


@pytest.mark.parametrize("rows", (dict(leave_out=(7,)), dict(twice=(7,))))
def test_another_roster_is_left_alone(rows):
    body = league(**rows)
    assert trophies.roster_status(body) == "foreign"
    with pytest.raises(trophies.TrophyError):
        trophies.mark(body)


@pytest.mark.skipif(not RETAIL, reason="needs the original program")
def test_program():
    payload = open(RETAIL, "rb").read()
    built = trophies.apply(payload)
    assert (trophies.program_status(payload), trophies.program_status(built)) == ("retail", "applied") and trophies.apply(built) == built
    changed = [i for i, (a, b) in enumerate(zip(payload, built)) if a != b]
    image = trophies.XbeImage(payload)
    mine = {image.offset(va, len(ours)) + i for va, _old, ours in trophies.places(payload) for i in range(len(ours))}
    heads = {s.header_offset + i for s in __import__("mod_editor.core.nfl2k5_bump_strength", fromlist=["x"])._sections(payload) for i in range(36, 56)}
    assert set(changed) <= mine | heads
    # a statistic without a count for players answers 0 for ever ("turnovers", 0x42): none of ours, nor of the parts of a sum
    word = lambda va: struct.unpack("<I", image.read(va, 4))[0]
    counted = lambda field: word(0xA8A510 + 0x1C * field + 4) != 0
    assert not counted(0x42)
    parts = {0: 2, 1: 2, 2: 2, 3: 2, 4: 4, 5: 5, 6: 1}
    for field in {f for t in trophies.TROPHIES for f, _v in t.rule}:
        todo = [field]
        while todo:
            f = todo.pop()
            if f >= 0xB8:
                row = 0xA8B918 + 24 * (f - 0xB8)
                todo += [word(row + 4 + 4 * i) for i in range(parts[word(row)])]
            else:
                assert counted(f), hex(f)
    # rule 30 alone is let through by the quarter: cmp eax, 29; jne; mov ecx, [quarter]; cmp ecx, 1; je; cmp ecx, 2; jne
    assert image.read(0x110398, 21) == bytes.fromhex("83f81d7510 8b0dc402e600 83f9017405 83f902750d")
    # the original's own rules read the same way: number 26 asked for six passing touchdowns
    assert struct.unpack("<If", image.read(trophies.RULES + 25 * trophies.RULE, 8)) == (trophies.PASSING_TD, 6.0)


class Disc:
    """The one entry of the disc that matters, as the archive serves it."""
    def __init__(self, body):
        self.data = bytearray(b"ROST".ljust(trophies.records.RESOURCE_HEADER_SIZE, b"\0") + body)
        self.virtual_offset, self.size = 0, len(self.data)

    def __call__(self, _target, writable=False):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, at, size):
        return bytes(self.data[at:at + size])

    def write(self, at, data):
        self.data[at:at + len(data)] = data
        return len(data)


@pytest.mark.skipif(not RETAIL, reason="needs the original program")
@pytest.mark.parametrize("whole", (True, False))
def test_a_disc_gets_both_or_neither(monkeypatch, whole):
    payload, disc, written = open(RETAIL, "rb").read(), Disc(league(leave_out=() if whole else (3,))), []
    monkeypatch.setattr(trophies.records, "_outer_image", lambda: disc)
    monkeypatch.setattr(trophies.records, "_entry", lambda archive: archive)
    before = bytes(disc.data)
    assert trophies.status("disc", payload) == ("retail" if whole else "left_out")
    receipt = trophies.install("disc", payload, written.append)
    if not whole:
        assert receipt["status"] == "left_out" and not written and bytes(disc.data) == before
        return
    assert receipt["status"] == "applied" and trophies.status("disc", written[0]) == "applied"
    assert trophies.status("disc", payload) == "mixed"                        # stopped between the two: the next run finishes it
    assert trophies.install("disc", written[0], written.append)["changed"] is False and len(written) == 1
    trophies.install("disc", payload, written.append)
    assert trophies.status("disc", written[-1]) == "applied"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-rs"]))
