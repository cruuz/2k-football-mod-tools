"""Team Select: installing, places, the stored program, the table and the archives of its pictures. No console."""
from pathlib import Path
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

from mod_editor.core import nfl2k5_team_select as select
from mod_editor.core import nfl2k5_team_select_draw as draw
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.i386_toolchain import gnu_as_elf32, gnu_ld_elf_i386

ROOT = Path(__file__).resolve().parents[2]
RETAIL = Path(os.getenv("NFL2K5_RETAIL_EXTRACTION", ROOT / "extracted")) / "ESPN NFL 2K5 (USA)/default.xbe"
RATINGS = (0x1506600, 0x1506620, 0x1506640)


def owners():
    """The place in the common list, also before the branch that adds it is in."""
    have = space.LATE_OWNERS
    return have if select.OWNER in have else have[:-2] + (select.OWNER,) + have[-2:]


class Cloth:
    """A uniform of plain colors: jersey 1, pants 2, sleeve 3, helmet 12, digits white with a clear rim."""
    def __init__(self, colors, mask=(200, 200, 200), arm=1):
        self.colors, self.mask, self.arm = colors, mask, arm

    def texture(self, index):
        n = 256 if index == draw.HELMET else 128
        out = np.zeros((n, n, 4), np.uint8)
        if index >= draw.CHEST_DIGIT:
            out[8:-8, 8:-8] = 255
        else:
            out[...] = (*self.colors[index], 255)
        return out


PLAIN = {draw.JERSEY: (200, 0, 0), draw.PANTS: (0, 160, 0), draw.SLEEVE: (0, 0, 200), draw.HELMET: (180, 90, 0)}


class Module(unittest.TestCase):
    def test_off_is_the_same_file(self):
        self.assertEqual((b"anything", {"state": "off", "changed": False}), select.apply(b"anything"))

    def test_stored_program_is_the_source(self):
        if gnu_ld_elf_i386("-Oz") or gnu_as_elf32() or not all(shutil.which(t) for t in ("nm", "objcopy", "readelf")):
            self.skipTest("needs gcc and ld")
        run = subprocess.run([sys.executable, str(ROOT / "tools/team_select/make.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(0, run.returncode, run.stderr[-600:])

    def test_program_moves_and_holds_ratings_and_table(self):
        a, b = select.program(0x1564000, 0x14FE000, RATINGS), select.program(0x1574000, 0x14FF000, RATINGS)
        self.assertEqual((select.CODE_SIZE,) * 2, (len(a), len(b)))
        self.assertNotEqual(a, b)
        self.assertEqual(RATINGS, struct.unpack_from("<3I", a, select.LABELS["rating_calls"]))
        table = struct.pack("<1280H", *range(1280))
        c = select.program(0x1564000, 0x14FE000, RATINGS, table)
        at, size = select._table_place()
        self.assertEqual((bytes(4), bytes(size)), (a[select.LABELS["big_there"]:][:4], a[at:at + size]))
        self.assertEqual((b"\1\0\0\0", table), (c[select.LABELS["big_there"]:][:4], c[at:at + size]))
        self.assertLessEqual({i // 4 for i in range(len(a)) if a[i] != c[i]},
                             {select.LABELS["big_there"] // 4, *range(at // 4, (at + size) // 4)})


    def test_table_and_program_mean_the_same_picture(self):
        """The table says number + 1, so 0 can mean none; the program has to take the 1 off again. Seen in the game: every club wore
        the helmet of its next kit."""
        table = struct.unpack("<1280H", select.helmet_table({"03H0": 57, "00A0": 0}))
        self.assertEqual({(3 * 2 + 1) * 16: 58, 0: 1}, {i: n for i, n in enumerate(table) if n})
        self.assertIn('put_number(put(name, u"big_"), (int)n - 1)', (ROOT / "tools/team_select/select.c").read_text())


class Pictures(unittest.TestCase):
    def test_a_disc_that_is_not_this_games(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "small.iso"
            path.write_bytes(bytes(4096))
            self.assertEqual("foreign", select.image_status(path))

    def test_archives_and_table_name_the_same_pictures(self):
        from mod_editor.core import nfl2k5_historic_styles as hs
        clubs = {"03H0": 0, "29A9": 1, "29H15": 0}
        pictures = {"helmets": {f"big_{i}": bytes([i + 1]) * 131072 for i in range(2)}, "kits": {f"unif_h{i:02d}_0": bytes([i + 1]) * 65536 for i in range(5)}}
        files = dict(select.archives(pictures))
        self.assertEqual({"helmets.iff", "bigkits.iff", "bighelmets.cdf", "bigkits.cdf"}, set(files))
        for archive, (_record, name, *_, size, room, _word) in select.ARCHIVES.items():
            body, out = files[name], {}
            self.assertEqual(0, len(body) % room)
            for at in range(0, len(body), room):
                word = body[at + 0x40:body.index(b"\0\0\0", at + 0x40) + 1].decode("utf-16le")
                out[word] = body[at + 0xA0:at + 0xA0 + size]
            self.assertEqual(pictures[archive], out)
            self.assertEqual(sorted(out, key=hs.member_hash), list(out))
        table = struct.unpack("<1280H", select.helmet_table(clubs))
        self.assertEqual({(3 * 2 + 1) * 16: 1, (29 * 2 + 0) * 16 + 9: 2, (29 * 2 + 1) * 16 + 15: 1}, {i: v for i, v in enumerate(table) if v})


class Drawing(unittest.TestCase):
    """The pictures drawn from a uniform's own textures."""
    def test_every_part_has_its_color_and_the_number_is_there(self):
        for side in "HA":
            for number in (7, 88):
                got = draw.uniform(Cloth(PLAIN), side, number).astype(int)
                self.assertEqual((256, 256, 4), got.shape)
                self.assertEqual(0, got[5, 5, 3])                               # beside the player nothing
                pants, chest = got[190, 128], got[90, 128 if number < 10 else 110]
                self.assertTrue(pants[1] > 100 > max(pants[0], pants[2]), pants)
                self.assertGreater(chest[:3].min(), 150)
                belly = got[125, 128]
                self.assertTrue(belly[0] > 100 > max(belly[1], belly[2]), belly)

    def test_only_the_changed_part_of_a_uniform_changes(self):
        one, two = (draw.uniform(Cloth({**PLAIN, draw.PANTS: c}), "H", 7).astype(int) for c in ((0, 160, 0), (240, 240, 240)))
        rows = np.flatnonzero(np.abs(one - two).max((1, 2)) > 12)
        self.assertGreater(rows.min(), 120)

    def test_the_mask_and_the_shell_of_a_helmet(self):
        for side in "HA":
            texture = draw.smooth(Cloth(PLAIN).texture(draw.HELMET))
            one, two = (draw.helmet(texture, mask, side, 512, 256).astype(int) for mask in ((0, 0, 0), (255, 255, 255)))
            self.assertEqual((256, 512, 4), one.shape)
            self.assertTrue((one[..., 3] == two[..., 3]).all())
            self.assertGreater((np.abs(one - two).max(-1) > 40).sum(), 1000)
            shell = one[60, 256]
            self.assertTrue(shell[0] > shell[1] > shell[2], shell)

    def test_the_official_mark_only_where_the_disc_has_it(self):
        large = np.full((1024, 1024, 3), 60, np.uint8)
        where = np.zeros((1024, 1024), bool)
        where[100:260, 300:500] = True
        rgb = np.zeros_like(large)
        rgb[..., 0] = 200
        box, data = draw.pack_mark(where, rgb)
        self.assertEqual([300, 100, 500, 260], box)
        doc = dict(marks=[dict(box=box, offset=0, size=len(data))], kits={"03H0": [0]})
        near, other = large.copy(), large.copy()
        near[90:270, 290:510] = (190, 20, 10)                                   # the same mark, soft
        other[90:270, 290:510] = (10, 200, 10)                                  # somebody's own
        with mock.patch.object(draw, "marks", return_value=(doc, data)):
            got = draw.with_mark(near, 0)
            self.assertTrue((np.abs(got[where].astype(int) - (200, 0, 0)) <= 4).all())
            self.assertTrue((got[~where] == near[~where]).all())
            self.assertIsNone(draw.with_mark(other, 0))
            self.assertEqual(200, draw.with_mark(other, 0, sure=True)[150, 400, 0] & 0xF8)

    def test_blocks(self):
        image = np.zeros((64, 128, 4), np.uint8)
        image[16:48, 20:100] = (200, 100, 50, 255)
        blocks = np.frombuffer(draw.dxt5(image), np.uint8).reshape(16, 32, 16)
        self.assertFalse(blocks[:3].any())                                      # nothing there: nothing stored
        self.assertEqual((255, 255), tuple(blocks[8, 12, :2]))
        color = draw._palette(*(np.frombuffer(blocks[8, 12, 8 + i:10 + i].tobytes(), "<u2").astype(np.int32) for i in (0, 2)))[0, 0]
        self.assertLessEqual(np.abs(color - (200, 100, 50)).max(), 5)

    def test_equal_helmets_once_and_a_broken_file_by_name(self):
        files = {"03h0.iff": Cloth(PLAIN), "03h1.iff": Cloth(PLAIN), "03a0.iff": Cloth(PLAIN), "44h0.iff": Cloth(PLAIN), "05h0.iff": None}
        source = mock.Mock(has=files.__contains__, get=lambda name: name)

        def read(name):
            if files[name] is None:
                raise ValueError("no such chunk")
            return files[name]
        with mock.patch.object(draw, "marks", return_value=(dict(kits={}), b"")), mock.patch.object(draw, "Uniform", side_effect=read), mock.patch.object(draw, "uniform", side_effect=lambda *a: np.zeros((256, 256, 4), np.uint8)), \
                mock.patch.object(draw, "helmet", side_effect=lambda t, m, side, w, h: np.zeros((h, w, 4), np.uint8)) as helmet:
            clubs, pictures, bad = draw.draw_all(source)
        self.assertEqual({"05H0": "no such chunk"}, bad)
        self.assertEqual({"03A0", "03H0", "03H1"}, set(clubs))
        self.assertEqual(clubs["03H0"], clubs["03H1"])
        self.assertNotEqual(clubs["03H0"], clubs["03A0"])                       # seen from the other side
        self.assertEqual(({"big_0", "big_1"}, {"unif_a03_0", "unif_h03_0", "unif_h03_1", "helm_h44_0"}), (set(pictures["helmets"]), set(pictures["kits"])))
        self.assertEqual(3, helmet.call_count)

    def test_the_page_draws_and_asks_no_more_than_it_needs(self):
        """Speed: a glow is one drawing call, ratings are worked out one a picture, a name is looked up once a picture on Team Select only."""
        text = (ROOT / "tools/team_select/select.c").read_text()
        for name in ("soft", "ground"):
            body = text[text.index(f"static void {name}("):]
            body = body[:body.index("\n}\n")]
            self.assertEqual(body.count("strip(m);"), 1)
            self.assertLess(body.index("strip(m);"), body.index("for ("))
        page = text[text.index("static void team_select("):text.index("static void club_list(")]
        self.assertLess(page.index("s.once = once;"), page.index("s.once = 0;"))
        self.assertLess(page.index("s.once = 0;"), page.index("neighbours(i"))
        self.assertNotIn("return", page)
        self.assertNotIn("s.once", text[text.index("static void club_list("):])

    def test_historic_teams_have_one_mark_on_every_page_before_a_game(self):
        """Team Select, Coach Matchup and the picture after loading ask the same file for a historic team's mark."""
        for page, group in (("team_select/select.c", "LOGOS"), ("rest_pages/coach.c", "LOGOS"), ("rest_pages/versus.c", "LOADINGLOGOS")):
            text = (ROOT / "tools" / page).read_text()
            self.assertIn("old_mark.h", text)
            self.assertIn(f'own_mark(u"{group}", team, &', text)
        rule = (ROOT / "tools/team_select/old_mark.h").read_text()
        self.assertIn("club == 29 ? 10", rule)                                  # the classic Redskins' mark, not today's W

    def test_what_ships(self):
        """The tables and the marks are whole; the four uniforms of Washington have the marks of both names."""
        doc, raw = draw.tables()
        self.assertEqual({"helmet_H", "helmet_A", "body_H", "body_A"} | {f"number_{s}_{a}_{n}" for s in "HA" for a in range(5) for n in (1, 2)}, set(doc["tables"]))
        marks, pieces = draw.marks()
        self.assertEqual(marks["size"], len(pieces))
        self.assertEqual([2] * 4, [len(marks["kits"][kit]) for kit in ("29A0", "29A9", "29H0", "29H9")])
        for number in (0, len(marks["marks"]) - 1):
            box, where, rgb = draw.mark(number)
            self.assertEqual((box[3] - box[1], box[2] - box[0], 3), rgb.shape)
            self.assertTrue(where.any())


class Build(unittest.TestCase):
    """The step of the build: behind every step that changes a uniform, and never a reason to lose the build."""

    def test_the_step_reads_the_finished_uniforms(self):
        text = (ROOT / "mod_editor/core/mod_build.py").read_text(encoding="utf-8")
        call = lambda name: text.index("\n    " + name)                       # the call, not the function itself
        start = call("_apply_menu_areas(plan, target, ")
        here = text.index("    _apply_team_select_pictures(target, ", start)
        self.assertLess(here, call("_apply_new_league(plan, target, "))
        for name in ("_apply_own_uniforms(target, ", "_apply_menu_helmet_fixes(plan, target, ", "_apply_redskins"):
            for at in (m.start() for m in re.finditer(r"(?<!def )" + re.escape(name), text)):
                self.assertLess(at, here, f"{name} must run before Team Select's pictures are drawn")

    def step(self, state, **add):
        from mod_editor.core import mod_build as build
        receipt, said = {"steps": []}, []
        with mock.patch.object(select, "add_pictures", **add), mock.patch.object(select, "image_status", return_value=state), \
                mock.patch.object(select, "show_pictures", side_effect=lambda payload, table: payload), \
                mock.patch.object(select, "pictures_on", return_value=b"table"), \
                mock.patch.object(build, "_xbe_bytes", return_value=b""), mock.patch.object(build, "_write_xbe_bytes") as wrote:
            build._apply_team_select_pictures(Path("copy.iso"), receipt, lambda *words: said.append(words[0]))
        return receipt, said, wrote.called

    def test_a_failed_drawing_leaves_the_page_with_the_games_cards(self):
        for problem in (ValueError("no room"), KeyError("x"), MemoryError(), RuntimeError("thread")):
            receipt, said, wrote = self.step("retail", side_effect=problem)
            self.assertEqual("left out", receipt["steps"][0]["status"])
            self.assertIn("game's own helmet cards", receipt["user_notes"][0])
            self.assertIn(receipt["user_notes"][0], said)
            self.assertFalse(wrote)

    def test_a_damaged_copy_stops_the_build(self):
        with self.assertRaisesRegex(ValueError, "No disc was made"):
            self.step("foreign", side_effect=ValueError("no room"))
        with self.assertRaisesRegex(ValueError, "No disc was made"):
            self.step("retail", side_effect=ValueError("x; rollback failed: y; discard the copy"))

    def test_uniforms_that_cannot_be_drawn_are_named(self):
        receipt, _, wrote = self.step("applied", return_value=(b"table", {"status": "applied", "kits_with_the_games_card": {"12H0": "broken"}}))
        self.assertTrue(wrote)
        self.assertEqual("applied", receipt["steps"][0]["status"])
        self.assertIn("12H0", receipt["user_notes"][0])


@unittest.skipUnless(RETAIL.is_file(), "the game's own files are absent")
class Game(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_widescreen as widescreen
        cls.plain = RETAIL.read_bytes()
        cls.wide, _ = widescreen.apply(cls.plain, widescreen.DEFAULT_ASPECT)

    def setUp(self):
        for patch in (mock.patch.object(space, "LATE_OWNERS", owners()),
                      mock.patch.object(select.team_ratings, "allocations", return_value={"code": 1}),
                      mock.patch.object(select.team_ratings, "entrypoints", return_value=RATINGS)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_games_places(self):
        image = XbeImage(self.plain)
        rows = select.hooks(0x1577000, image)
        for name, va, old, new in rows:
            self.assertEqual((old, 4), (image.read(va, 4), len(new)), name)
        self.assertEqual(len(rows), len({row[1] for row in rows}))
        for page in select.PAGES:                             # every page draws with 8 and has one of the other two
            self.assertTrue({7, 8} <= set(select._actions(image, page)) or {8, 9} <= set(select._actions(image, page)))

    def test_without_the_modern_ratings_the_page_prints_the_games_own(self):
        """Modern team ratings are an option (and go off with the one-pool positions): the page then asks the game's own three
        functions. It used to stop the build at its end, "Display ratings are not allocated" (a2468, 12/25)."""
        self.doCleanups()
        with mock.patch.object(space, "LATE_OWNERS", owners()):
            room, _ = space.apply(self.wide, select.REQUESTS, scaleout=True)
            self.assertEqual({}, select.team_ratings.allocations(room))
            on, _ = select.apply(room, enabled=True)
            self.assertEqual("applied", select.status(on))
            self.assertEqual((0xC4830, 0xC4860, 0xC48A0),
                             struct.unpack("<3I", XbeImage(on).read(select._where(on)[0] + select.LABELS["rating_calls"], 12)))

    def test_only_128_mb_and_wide(self):
        self.assertEqual("retail", select.status(self.plain))
        for payload, memory, reason in ((self.plain, 128, "128 MB"), (self.wide, 64, "128 MB"),
                                        (space.apply(self.plain, select.REQUESTS, scaleout=True)[0], 128, "16:9")):
            with self.assertRaisesRegex(ValueError, reason):
                select.apply(payload, enabled=True, memory_mb=memory)

    def test_on_again_pictures_and_broken(self):
        room, _ = space.apply(self.wide, select.REQUESTS, scaleout=True)
        on, _ = select.apply(room, enabled=True)
        self.assertEqual("applied", select.status(on))
        self.assertEqual(on, select.apply(on, enabled=True)[0])
        self.assertIsNone(select.pictures_on(on))
        image, base = XbeImage(on), select._where(on)[0]
        for page in select.PAGES:
            self.assertEqual(base + select.LABELS["select_page"], struct.unpack("<I", image.read(page + 8, 4))[0])
        table = select.helmet_table({"03H0": 0, "03A0": 1, "29H15": 0})
        full = select.show_pictures(on, table)
        self.assertEqual(("applied", table), (select.status(full), select.pictures_on(full)))
        self.assertEqual(full, select.show_pictures(full, table))
        self.assertEqual(full, select.apply(full, enabled=True)[0])
        with self.assertRaisesRegex(ValueError, "need the new Team Select"):
            select.show_pictures(self.wide, table)
        for at in (5000, select.LABELS["big_helmet"] + 1):    # a changed program; a helmet that does not exist
            broken = bytearray(full)
            broken[image.offset(base + at, 1)] ^= 0x80
            self.assertEqual("foreign", select.status(bytes(broken)))
        with mock.patch.object(select.team_ratings, "entrypoints", return_value=(1, 2, 3)):       # other numbers than the disc prints
            self.assertEqual("foreign", select.status(on))

    def test_with_its_neighbours(self):
        from mod_editor.core import nfl2k5_rest_pages as rest
        both, _ = space.apply(self.wide, rest.REQUESTS + select.REQUESTS, scaleout=True)
        for order in ((rest, select), (select, rest)):
            out = both
            for module in order:
                out, _ = module.apply(out, enabled=True)
            self.assertEqual(("applied", "applied"), (rest.status(out), select.status(out)))

    def test_the_two_minute_drills_own_page(self):
        """The drill opens a copy of Practice's page. It kept the old handler while its drawing was emptied: a page without teams
        (seen on the discs of 12/27)."""
        from mod_editor.core import nfl2k5_menu_areas as areas
        from mod_editor.core import nfl2k5_two_minute_drill as drill
        room, _ = space.apply(self.wide, drill.REQUESTS + select.REQUESTS, scaleout=True)
        with_drill, _ = drill.apply(room)
        self.assertEqual("retail", select.status(with_drill))
        on, _ = select.apply(with_drill, enabled=True)
        self.assertEqual(("applied", "applied", "applied"), (select.status(on), drill.status(on), space.status(on)))
        self.assertEqual(on, select.apply(on, enabled=True)[0])
        self.assertEqual(on, drill.apply(on)[0])
        image, ours = XbeImage(on), select._where(on)[0] + select.LABELS["select_page"]
        rows = struct.unpack("<I", image.read(select.ROWS_AT, 4))[0]
        opened = {struct.unpack("<I", image.read(rows + drill.ROW * n + 8, 4))[0] for n in range(drill.ROW_COUNT + 1)}
        extra = set(select.pages(image)) - set(select.PAGES)
        self.assertEqual(1, len(extra))
        self.assertLessEqual(extra, opened)
        title = image.read(select.PAGES[0], 4)
        for page in (opened | set(select.PAGES)) - {0}:       # every row of Game Modes that leads to a Team Select draws ours
            if image.read(page, 4) == title:
                self.assertEqual(ours, struct.unpack("<I", image.read(page + 8, 4))[0], hex(page))
        below = areas.underlying_view(on)                     # taken off again: the drill's page as the drill made it
        self.assertEqual(("retail", "applied"), (select.status(below), drill.status(below)))
        code = next(row for row in space.layout(on)["allocations"] if (row["owner"], row["kind"]) == (drill.OWNER, "code"))
        self.assertEqual(XbeImage(with_drill).read(code["va"], code["size"]), XbeImage(below).read(code["va"], code["size"]))
        self.assertEqual(select.PAGES, select.pages(XbeImage(self.wide)))
        # the inventory of places: the seven records are Team Select's, the word in the drill's page stays the drill's
        held = [int(row["start"], 0) for row in areas.reservations(on) if row["owner"] == select.OWNER]
        self.assertEqual([], [hex(va) for va in held if code["va"] <= va < code["va"] + code["size"]])
        self.assertLessEqual({page + 8 for page in select.PAGES}, set(held))
        self.assertIn(extra.pop() + 8, {va for va, _before, _after in areas.places(on, "team_select")})


if __name__ == "__main__":
    unittest.main()
