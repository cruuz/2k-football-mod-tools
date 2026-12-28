"""The Game Manual's corrections: only what this disc has, nothing of a user's own words, every chapter as long as before."""
import re
import struct

import pytest

from mod_editor.core import nfl2k5_manual_text as manual, nfl2k5_moments_name as moments

ALL = frozenset(("autosave", "broadcast", "cheats", "contracts_page", "custom_sliders", "draft_clock", "gamecast", "get_the_mod", "line_slide", "milestones",
                 "mycareer", "mynfl", "mynfl_pages", "myplayer", "no_downloads", "no_shop", "old_films", "play_now", "progress_all_year", "room_music", "seven_minutes",
                 "six_items", "trophy_room", "new_kickoff", "two_minute_drill"))


def chapter(key, rows, room=1200):
    table, words = b"", b""
    for kind, text in rows:
        table += struct.pack("<3I", ord(kind), len(words) // 2, 0)
        words += text.encode("utf-16le") + b"\0\0"
    body = (table + words + bytes(room)).ljust(-(-len(table + words + bytes(room)) // 16) * 16, b"\0")
    size = 0x50 + len(body)
    head = bytearray(0x50)
    head[:4] = head[0x2C:0x30] = b"MANU"
    struct.pack_into("<I", head, 4, size - 0x20)
    head[0x40:0x4C] = key.encode("utf-16le").ljust(12, b"\0")
    struct.pack_into("<I", head, 0x4C, len(rows))
    return bytes(head) + body


def book(**rows):
    return b"".join(chapter(f"xb-{i}", rows.get(f"c{i}", [("t", "A TITLE"), ("p", "A line.")])) for i in range(1, 16)) + b"\x11" * 64


def rows_of(data, number):
    return [text for _kind, text in next(c for c in manual.read(data) if c.key == f"xb-{number}").rows]


def test_corrections_keep_the_length_and_can_be_repeated():
    data = book(c14=[("p", "|B|Game Registration|/B|"), ("p", "Register your game at |B|www.example.com|/B| now."), ("b", "")],
                c5=[("p", "|B|Franchise Options|/B|"), ("p", "your franchise (See page 7 under Franchise)")],
                c12=[("p", "one"), ("b", ""), ("p", "|B|=> Downloaded Rosters|/B|"), ("p", "Load it."), ("b", ""), ("p", "two")],
                c6=[("p", "|BULLET| To have the assistant coach automatically handle the draft for you, press |START|."), ("b", "")])
    new = manual.correct(data, ALL)
    assert len(new) == len(data) and new[-64:] == data[-64:]
    assert rows_of(new, 14) == ["|B|Get the Mod|/B|", manual.MOD_LINE, ""]
    assert rows_of(new, 5) == ["|B|MyNFL Options|/B|", "your franchise (See MyNFL)"]
    assert rows_of(new, 12) == ["one", "", "two"]
    assert len(rows_of(new, 6)) == 4
    assert manual.correct(new, ALL) == new
    assert (manual.status(data, ALL), manual.status(new, ALL)) == ("retail", "applied")
    assert [(c.at, c.size) for c in manual.read(new)] == [(c.at, c.size) for c in manual.read(data)]


def test_only_what_the_disc_has():
    data = book(c14=[("p", "|B|Game Registration|/B|"), ("p", "Register your game at |B|www.example.com|/B| now.")], c5=[("p", "|B|Franchise Options|/B|")])
    assert manual.correct(data, frozenset()) == data
    assert rows_of(manual.correct(data, frozenset({"mynfl"})), 14)[0] == "|B|Game Registration|/B|"


def test_auto_save_kickoff_practice_and_the_sound_test():
    save = "|BULLET| |B|First Person Football|TM||/B|: |U|Off|/U| / On : Play it so."
    kick = "deep in the endzone, the CPU will automatically down the ball if you do not take control of the player and run it out. Near the goal line, the CPU will automatically run it out."
    kinds = "|U|Special Move|/U| / Full Scrimmage / Offense Only / Kickoff : Choose Full Scrimmage for all, or Kickoff to test your Special Teams."
    data = book(c1=[("p", kick)], c5=[("p", save)], c9=[("p", kinds)], c13=[("p", "as indicated by the orange circular cursor")])
    new = manual.correct(data, ALL)
    text, = rows_of(new, 5)
    assert "saved for you when you are back at the Coach's Desk, after a game or after simulated weeks" in text and "every" not in text
    assert "|U|" not in text                      # which one a new MyNFL starts with is decided by a step behind this one
    assert rows_of(new, 1) == [kick.replace("automatically down", "usually down")]
    assert rows_of(new, 9) == ["|U|Special Move|/U| / Full Scrimmage / Offense Only / Kickoff / 2-Minute Drill : Choose Full Scrimmage for all, Kickoff to test your Special Teams, "
                               "or 2-Minute Drill to play a drive from the 25 with 2:00 on the clock, over and over."]
    assert rows_of(new, 13) == ["as indicated by the circular cursor"]
    assert manual.correct(new, ALL) == new
    without = manual.correct(data, ALL - {"autosave", "new_kickoff", "two_minute_drill"})
    assert rows_of(without, 1) == [kick] and rows_of(without, 9) == [kinds] and "Auto Save" not in rows_of(without, 5)[0]


def test_the_old_films_say_2004_only_where_their_rows_do():
    data = book(c14=[("p", "|B|Offensive Training|/B|"), ("p", "Sit back, and watch this video highlighting ESPN NFL 2K5's offensive gameplay."), ("p", "|B|Defensive Training|/B|"),
                     ("p", "Need some help with your D line? Select this option to watch the fundamentals in action.")])
    earlier = manual.correct(data, frozenset())
    assert rows_of(earlier, 14)[::2] == ["|B|Offensive Training|/B|", "|B|Defensive Training|/B|"]
    new = manual.correct(data, frozenset({"old_films"}))
    assert rows_of(new, 14) == ["|B|2004 Offense Video|/B|", "Sit back, and watch this video from 2004 highlighting the game's offensive gameplay.", "|B|2004 Defense Video|/B|",
                                "Need some help with your D line? Select this option to watch the fundamentals in a video from 2004."]
    assert manual.correct(earlier, frozenset({"old_films"})) == new == manual.correct(new, frozenset({"old_films"}))


def test_words_of_a_user_stay():
    own = [("t", "MY OWN ROOM"), ("p", "Only my words here.")]
    data = book(c4=own, c14=[("p", "Ask your friends for the mod.")])
    assert manual.correct(data, ALL) == data


def test_signs_of_a_typewriter_go_and_the_arrow_of_a_heading_stays():
    data = book(c12=[("p", "|B|=> => Manage Audibles|/B|")], c5=[("p", "|B|=> Stats => Team Stats|/B|"), ("p", "|B|=> Statistics|/B| (Preseason -- Pro Bowl)")],
                c1=[("p", "|B|ESPN Tip -- Hot Blitz|/B|"), ("p", "|R1| Intercept pass"), ("p", "|R2| Linebacker strafe")], c7=[("p", "First Person Football|TM| is fun.")])
    new = manual.correct(data, frozenset())
    assert rows_of(new, 12) == ["|B|=> Manage Audibles|/B|"]
    assert rows_of(new, 5) == ["|B|=> Statistics: Team Stats|/B|", "|B|=> Statistics|/B| (Preseason to Pro Bowl)"]
    assert rows_of(new, 1) == ["|B|ESPN Tip: Hot Blitz|/B|", "|R2| Intercept pass", "|R1| Linebacker strafe"]
    assert rows_of(new, 7) == ["First Person Football is fun."]
    assert manual.correct(new, frozenset()) == new


def test_damaged_and_too_long():
    data = book()
    assert manual.status(b"XXXX" + data[4:], ALL) == "foreign"
    assert manual.status(data[:200], ALL) == "foreign"
    long = book(c14=[("p", "|B|Game Registration|/B|"), ("p", "Register your game at once")])
    first = next(c for c in manual.read(long) if c.key == "xb-14")
    with pytest.raises(manual.ManualError):
        manual._write(long, first, first.rows + (("p", "x" * 9000),))


@pytest.fixture(scope="module")
def original():
    from tests.mod_editor.test_nfl2k5_espn25_more_moments import outer_image
    try:
        with outer_image() as archive:
            return manual._entry(archive)[1]
    except (OSError, FileNotFoundError):
        pytest.skip("needs the original disc's files")


def test_the_whole_book(original):
    data = original
    for _label, old, new in moments.MANUAL:
        data = data.replace(old.encode("utf-16le"), new.encode("utf-16le"))
    new = manual.correct(data, ALL)
    assert manual.correct(new, ALL) == new and len(new) == len(data)
    assert all(new.count(words.encode("utf-16le")) == 1 for _l, _o, words in moments.MANUAL)      # that step still knows its words
    # no word of the corrections looks for something this book never said
    before = "\n".join(t for c in manual.read(data) for _k, t in c.rows)
    assert [start for _n, _c, start, _w in manual.PARAGRAPHS if start not in before] == []
    assert [t for c in manual.read(new) if c.key != "xb-15" for _k, t in c.rows if re.search(r"--|\|TM\||=> ", t.removeprefix("|B|=> "))] == []
    old = re.compile(r"Coach's Desk to|Player Contracts|Primetime highlights|What is this|PDA|\|U\|User|orange circle|25 scenarios|Franchise|FRANCHISE|Crib|CRIB|Xbox Live|page \d|Quick Game|This year|this year|espnvideogames|Registration|regiment|Downloaded|2K5|Offensive Training|Defensive Training")
    assert [t for c in manual.read(new) if c.key != "xb-15" for _k, t in c.rows if old.search(t)] == []
    tags = {t for c in manual.read(data) for _k, line in c.rows for t in re.findall(r"\|/?[A-Z]+\d?\|", line)}
    for c in manual.read(new):
        for _kind, line in c.rows:
            assert set(re.findall(r"\|/?[A-Z]+\d?\|", line)) <= tags, line
            assert line.count("|B|") == line.count("|/B|") and line.count("|U|") == line.count("|/U|"), line
    assert sum(len(c.rows) for c in manual.read(new)) <= sum(len(c.rows) for c in manual.read(data))


def test_the_original_program_has_none_of_it():
    import os
    from pathlib import Path
    program = Path(os.environ.get("NFL2K5_RETAIL_XBE", "/nowhere"))
    if not program.is_file():
        pytest.skip("needs the original program")
    assert manual.facts(program.read_bytes()) == frozenset()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-rs"]))
