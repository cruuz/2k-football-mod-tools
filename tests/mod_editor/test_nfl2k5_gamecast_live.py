"""GameCast Live: off or 4:3 = untouched bytes; on = four words of the two pages and exactly the sources' program."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools/menu_look")]
from mod_editor.core import nfl2k5_gamecast_live as look, nfl2k5_menu_look as menus, nfl2k5_xbe_space as space  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402

XBE = Path(os.getenv("MENU_LOOK_XBE", "/media/user/Storage/2K5-project/beta81-feedback-1222/roster6/work/disc/rosterv6_disc.xbe"))


@pytest.fixture(scope="module")
def disc():
    if not XBE.exists():
        pytest.skip("needs a 128 MB executable (MENU_LOOK_XBE)")
    return XBE.read_bytes()


@pytest.fixture(scope="module")
def built(disc):
    return look.apply(disc, enabled=True)[0]


def test_off_and_4_3_are_untouched(disc):
    assert look.status(disc) == "retail"
    assert look.apply(disc)[0] is disc and look.apply(disc, enabled=True, widescreen=False)[0] is disc


def test_on_reads_back_and_changes_only_its_five_places(disc, built):
    assert look.status(built) == "applied" and look.apply(built, enabled=True)[0] is built
    old, new = XbeImage(disc), XbeImage(built)
    ours = {va + i for _n, va, _b, now in look.hooks(0) for i in range(len(now))}
    for s in old.sections:
        if s.start < space.CODE_VA:
            a, b = (im.read(s.start, s.raw_size) for im in (old, new))
            assert {s.start + i for i in range(len(a)) if a[i] != b[i]} <= ours, hex(s.start)


def test_nothing_of_the_old_play_by_play_is_drawn(built):
    """The dispatcher 0x6E4E0 runs a page's own list for an event BEFORE its handler, whatever the handler answers."""
    im = XbeImage(built)
    word = lambda va: struct.unpack("<I", im.read(va, 4))[0]
    at, drawn = word(0x54D7B8 + 4), []
    while word(at):
        if word(at) in (7, 8, 9):
            step = word(at + 4)
            while word(step):
                drawn.append(word(step + 4 * word(step)))
                step += 0x24
        at += 8
    assert 0x279E00 not in drawn
    # 0x27A3E0 (camera) stays, as in Team Stats and Player Stats
    assert [va for va in drawn if va < space.CODE_VA] == [0x27A3E0]


def test_stands_behind_the_menus(disc):
    both = look.apply(menus.apply(disc, enabled=True)[0], enabled=True)[0]
    assert (menus.status(both), look.status(both)) == ("applied", "applied")


@pytest.fixture(scope="module")
def compiler():
    from tests.i386_toolchain import gnu_as_elf32, gnu_ld_elf_i386
    if gnu_ld_elf_i386("-Oz") or gnu_as_elf32() or not all(shutil.which(t) for t in ("objcopy", "nm")):
        pytest.skip("no 32 bit compiler")


def test_sources_give_the_built_program(compiler):
    if not shutil.which("readelf"):
        pytest.skip("needs readelf")
    subprocess.run([sys.executable, str(ROOT / "tools/gamecast_live/make.py"), "--check"], check=True)


def test_page_is_the_games_own_and_console_code(built):
    """The two words stand in the page visualsimulatormenu, and the program has no instruction a Pentium III lacks."""
    im = XbeImage(built)
    name = im.read(struct.unpack("<I", im.read(0x51C478, 4))[0], 40).decode("utf-16le")
    assert name.startswith("visualsimulatormenu")
    capstone = pytest.importorskip("capstone")
    body = look.program(0x4000000, 0x5000000)[:look.PROGRAM_SIZE]
    code = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    code.detail = True
    bad = {capstone.x86.X86_GRP_SSE2, capstone.x86.X86_GRP_SSE3, capstone.x86.X86_GRP_SSE41, capstone.x86.X86_GRP_AVX}
    end = look.LABELS["gamecast_draw"]
    assert not [hex(i.address) for i in code.disasm(body[:end], 0) if bad & set(i.groups)]


@pytest.fixture(scope="module")
def page_module(compiler):
    pytest.importorskip("unicorn")
    sys.path.insert(0, str(ROOT / "tools/gamecast_live"))
    import draw_page
    preview = draw_page.preview
    if not all(path.is_file() for path in (preview.XBE, preview.ROSTER, preview.FONTS)):
        pytest.skip("needs an executable, a roster body and the menus' fonts")
    return draw_page


@pytest.fixture(scope="module")
def draw_page(page_module):
    if not page_module.preview.GAMES.is_file():
        pytest.skip("needs the season schedule")
    return page_module


def test_a_played_game_never_shows_the_last_simulation(draw_page):
    """The simulation keeps its clock, down and points after its end; Play By Play in a game on the field reads the game's own."""
    page = draw_page.Live()
    page.played(draw_page.GAME, tab=1, row=2, score=(3, 48), clock=77, quarter=3, down=0, go=10., ball=61., offense=0)
    page.field_game(quarter=2, clock=341., side=1, down=3, to_go=6, goal=19, points=(17, 21))
    out = page.head_moment()
    assert out == dict(quarter=1, seconds=341, down=2, go=6, inches=0, ball=19, points=(17, 21), offense=1, kick=0, extra=0, over=0)
    page.field_game(over=1, points=(17, 24))
    assert (page.head_moment()["over"], page.head_moment()["points"]) == (1, (17, 24))


def test_the_empty_sheets_and_rows_of_a_finished_game(draw_page):
    """Overtime that never came is not "not played yet", and the gap below a score is never the lit row."""
    words = lambda page: [w[1].strip() for w in page.log if w[0] == "word"]
    for final, said in ((0, "NOT PLAYED YET"), (1, "NO OVERTIME")):
        page = draw_page.Live()
        page.scene(tab=5, final=final, quarter=3, drives=draw_page.DRIVES)
        page.draw("gamecast")
        assert [w for w in words(page) if w in ("NOT PLAYED YET", "NO OVERTIME")] == [said]
    drawn = []
    for row in (2, 3):                                                     # the last line of the first score, the gap below it
        page = draw_page.Live()
        page.scene(tab=6, row=row, final=1, drives=draw_page.DRIVES,
                   rows=[(a, b or " ") for a, b in draw_page.SCORING])      # the game writes one space there
        page.draw("gamecast")
        drawn.append([(w[0], w[1], list(w[2])) if len(w) > 2 else tuple(w) for w in page.log])
    assert drawn[0] == drawn[1]


def test_a_simulated_drive_adds_up_whatever_the_men_are_credited_with(draw_page):
    """A completed pass of 16 yards is credited as 14 and a sack of 8 as 7 (Simulated season realism); spot, yards, distance and
    board come from where the ball really was. Without the note the page says what the log says."""
    f32 = lambda v: struct.unpack("<I", struct.pack("<f", v))[0]
    # kind, down, ball, to go, credited yards, the log's sentence
    drive = [(2, 1, 74., 10., 14, "1-10 at SF 26. Mac Jones (SF) pass right side complete to Keenan Allen (SF) for 14 yards (Wilkins)"),
             (6, 1, 58., 10., -7, "1-10 at SF 40. Mac Jones (SF) sacked for a loss of 7 yards (Wilkins)"),
             (1, 2, 66., 18., 8, "2-18 at SF 33. Christian McCaffrey (SF) ran up middle for 8 yards (Brooks)"),
             (2, 3, 58., 10., 9, "3-10 at SF 41. Mac Jones (SF) pass right side complete to Keenan Allen (SF) for 9 yards (Wilkins)")]
    now = (48.4, .4)                                                       # a third of a yard short

    def words(noted):
        page = draw_page.Live()
        page.scene(rows=[("1:00", p[5]) for p in drive], row=3, plays=[(0, 0, 0)] * 4, drives=[(1, 74., 40., 0, 0, 0)], offense=1,
                   ball=now[0], go=now[1], down=3, man=None, last=drive[-1][5])
        page.put(0xE53804, 4)
        page.trap(0xBCD50, lambda: (74, 60, 67, 59)[page.reg("ECX")])      # where the log's own sum puts them
        for i, (kind, down, ball, go, credit, _) in enumerate(drive):
            at = draw_page.LOG + 20 * i
            page.uc.mem_write(at, struct.pack("<Ib", (i + 1) << 14 | down << 4 | kind, credit).ljust(20, b"\0"))
            if noted:
                page.put(0xA97200, f32(ball)), page.put(0xA971FC, f32(go))
                page.call(page.labels["gamecast_keep"], ecx=at)
        page.draw("gamecast")
        return [w[1].strip() for w in page.log if w[0] == "word"]
    new, old = " | ".join(words(True)), " | ".join(words(False))
    assert "1ST & 10 | SF 26 | " in new and "FOR 16 YARDS" in new
    assert "1ST & 10 | SF 42 | " in new and "FOR A LOSS OF 8 YARDS" in new
    assert "2ND & 18 | SF 34 | " in new and "FOR 8 YARDS" in new
    assert "3RD & 10 | SF 42 | " in new and "FOR 10 YARDS" in new
    assert "4TH & INCHES" in new and "BALL ON MIA 48" in new
    assert "3RD & 10 | SF 41 | " in old and "FOR 14 YARDS" in old and "FOR 9 YARDS" in old


def test_a_loaded_league_brings_its_own_records(draw_page):
    """The same two clubs in the same week, but the visitors lost their first game in the other league. This week's own game never counts."""
    page = draw_page.Live()
    page.scene()
    abbr = [t.abbreviation for t in page.doc.teams[:32]]
    mia, sf, other = abbr.index("MIA"), abbr.index("SF"), abbr.index("BUF")
    page.uc.mem_write(0xE57C40, b"\7\0\0\0\0\0\0\0" * (22 * 17))
    page.uc.mem_write(0xE57C40, bytes([3, other, mia, 9, 10, 26, 1, 0]))
    page.uc.mem_write(0xE57C40 + 17 * 8, bytes([3, sf, mia, 9, 17, 26, 1, 0]))       # finished already
    page.uc.mem_write(0xE587F0 + 170, bytes([7, 0, 0, 0, 0, 0, 0, 0, 0, 0]))
    page.put(0xE576B4, 1)

    def record(home, away):
        page.uc.mem_write(0xE587F0, bytes([home, 0, 0, 0, 0, away, 0, 0, 0, 0]))
        page.draw("gamecast")
        return [w[1].strip() for w in page.log if w[0] == "word" and w[1].strip() in ("0-0", "0-1", "1-0", "1-1", "0-2", "2-0")]
    one, two = record(7, 14), record(14, 7)
    assert sorted(one) == ["0-0", "1-0"] and sorted(two) == ["0-0", "0-1"], (one, two)


PLAYED = Path(os.getenv("GAMECAST_LOG", "/media/user/Storage/2K5-project/b81-sportscenter/reallog.mem.zst"))


@pytest.mark.skipif(not PLAYED.is_file() or not shutil.which("zstd"),
                    reason="needs the memory picture of a played game (GAMECAST_LOG) and zstd")
def test_cards_of_a_really_played_game(tmp_path, page_module):
    """Cincinnati at New York, 148 plays: the man, the club, the spot and the end of a drive against the log."""
    image = tmp_path / "ram"
    subprocess.run(["zstd", "-dq", str(PLAYED), "-o", str(image)], check=True)
    page = page_module.Real(image)
    image.unlink()
    page.test_clock()

    def card(tab, row):
        page.at(tab, row)
        page.draw("play_by_play")
        words = [w[1].strip() for w in page.log if w[0] == "word"]
        return words[next(i for i, w in enumerate(words) if w.startswith("THIS ")) + 1:], words

    assert card(1, 1)[0][:2] == ["EVAN", "MCPHERSON"]                      # a kick nobody returned: the kicker, and it was a touchback
    assert "CINCINNATI KICKOFF, TOUCHBACK" in card(1, 1)[1]
    assert "CHANGE PAGE" in card(1, 1)[1]                                  # Team Stats and Player Stats stand beside it
    page.put(page.live + 0xa80, 0)
    assert "CHANGE PAGE" not in card(1, 1)[1]
    assert card(1, 3)[0][:6] == ["CAM", "SKATTEBO", "24", "ATT", "104", "YDS"]                                         # a run
    assert card(1, 5)[0][:2] == ["D.J.", "IVEY"] and card(1, 18)[0][:2] == ["J.J.", "MCCARTHY"]      # intercepted, incomplete
    assert card(1, 26)[0][:6] == ["SHELBY", "HARRIS", "2", "TKL", "0.5", "SACKS"]                                      # a sack
    assert card(1, 21)[0][:2] == ["JORDAN", "STOUT"] and card(1, 34)[0][:2] == ["XAVIER", "GIPSON"]  # a punt, a kick that came back
    assert card(2, 15)[0][:4] == ["BENGALS", "PENALTY", "7", "YARDS"]
    assert card(3, 19)[0][:12] == ["BENGALS", "TOUCHDOWN", "10", "PLAYS", "73", "YARDS", "4:08", "WITH THE BALL", "START", "3RD 9:47 AT CIN 26", "END", "3RD 5:39"]
    # The club of a drive is the log's word, never a guess. In this picture it is wrong for one drive, because the test bed it comes
    # from answered the coin toss itself at the half (0xB8200); a game that is played logs it right.
    assert card(3, 0)[0][0] == "GIANTS"
    assert card(2, 62)[0][1] == "END OF HALF" and card(3, 31)[0][1] == "ON DOWNS"
    assert card(4, 0)[0][8:12] == ["START", "3RD 1:52 AT NYG 16", "NOW", "4TH 12:31 AT CIN 11"]
    assert "DRIVE SPANS QUARTERS" in card(4, 0)[1] and "DRIVE SPANS QUARTERS" not in card(1, 3)[1]
    near = []
    for tab in range(1, 5):
        for row in range(4, page.call(0x27A870, ecx=tab), 5):
            page.at(tab, row)
            page.draw("play_by_play")
            words = [w[1].strip() for w in page.log if w[0] == "word"]
            near += [w for w in zip(words, words[1:]) if w[0][3:6] == " & " and w[1][-2:].strip().isdigit()]
    assert ("1ST & GOAL", "CIN 3") in near and ("1ST & 10", "CIN 26") in near            # inside the ten there is no "1ST & 2"
    assert not [w for w in near if w[0][:3] == "1ST" and int(w[1][-2:]) < 10 and w[0][6:].isdigit() and int(w[0][6:]) < 10]
    one = page.alloc(4)                                                    # every number of a man is 1: the word follows it
    page.put(one, 0x3F800000)
    page.uc.mem_write(0xCB240, b"\xd9\x05" + one.to_bytes(4, "little") + b"\xc2\x04\x00")
    assert card(1, 26)[0][:8] == ["SHELBY", "HARRIS", "1", "TKL", "1", "SACK", "1", "INT"]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-rs"]))
