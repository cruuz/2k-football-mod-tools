"""The VIP and Coach Profile pages: the installer, and the compiled code on made-up VIPs (Unicorn)."""
import importlib.util
import os
import struct
import sys
import unittest
from pathlib import Path

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools/profile_pages"
sys.path[:0] = [str(ROOT)]
from mod_editor.core import nfl2k5_franchise_save as fs          # noqa: E402
from mod_editor.core import nfl2k5_profile_pages as pages        # noqa: E402
from mod_editor.core import nfl2k5_xbe_space as space            # noqa: E402

RETAIL = os.environ.get("NFL2K5_RETAIL_XBE")
needs_retail = unittest.skipUnless(RETAIL and os.path.exists(RETAIL), "needs the original executable")


def load(name):
    """A file of tools/profile_pages under a name of its own (several tools have a build.py or a view.py)."""
    key = f"profile_pages_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, TOOLS / f"{name}.py")
        module = sys.modules[key] = importlib.util.module_from_spec(spec)
        keep = {n: sys.modules.pop(n, None) for n in ("view", "made_up", "check", "build", "preview")}
        sys.path.insert(0, str(TOOLS))
        try:
            spec.loader.exec_module(module)
        finally:
            sys.path.remove(str(TOOLS))
            for n, old in keep.items():
                sys.modules.pop(n, None)
                if old is not None:
                    sys.modules[n] = old
    return sys.modules[key]


@needs_elf32
class Written(unittest.TestCase):
    def test_code_file_is_what_the_sources_give(self):
        build = load("build")
        self.assertEqual(build.TARGET.read_text(), build.module())

    def test_moved_code_is_the_code_linked_there(self):
        body = load("build").code(0x1564320, 0x14FEBE0)[0]
        self.assertEqual(pages.code_for(0x1564320, 0x14FEBE0)[:len(body)], body)


class Pages(unittest.TestCase):
    def test_every_page_that_is_drawn_is_also_registered(self):
        import re
        text = (TOOLS / "profile.c").read_text()
        named = [int(v, 16) for line in text.splitlines() if re.match(r"static const U (vip|coach)_pages", line) for v in re.findall(r"0x57[0-9a-f]{4}", line)]
        self.assertEqual(tuple(named), pages.VIP + pages.COACH)
        way = {int(v, 16) for v in re.findall(r"#define (?:VIP_MENU|MANAGE|CHOOSE|BOOK) (0x57[0-9a-f]{4})", (TOOLS / "vip.h").read_text())}
        self.assertEqual(way, set(pages.WAY))
        more = {int(v, 16) for name in ("extras.h", "online.h", "manual.h")
                for v in re.findall(r"#define (?:CELEBRATE|SOUND_TEST|ONLINE|REGISTRATION|MANUAL) (0x5[0-9a-f]{5})", (TOOLS / name).read_text())}
        self.assertEqual(more, set(pages.MORE))
        self.assertEqual(set(pages.PAGES), {p + 8 for p in named} | {p + 8 for p in way | more} | {pages.CREDITS_ROW + 8})
        self.assertIn(f"#define OLD_CREDITS {pages.OLD_CREDITS:#x}", (TOOLS / "credits.h").read_text())


class CreditsText(unittest.TestCase):
    """The one file with the words: what it takes and what it refuses."""

    def read(self, change=lambda text: text):
        import tempfile
        credits = load("credits_text")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "credits.txt")
            path.write_text(change(credits.FILE.read_text(encoding="utf-8")), encoding="utf-8")
            return credits.read(path), credits.source(path)

    def test_order_and_many_names(self):
        parts, _ = self.read()
        self.assertEqual(list(parts), ["CREATOR", "PAVING THE WAY", "SPECIAL THANKS", "TOOLS AND RESEARCH", "THANKS TO", "AI MODELS", "ORIGINAL GAME"])
        self.assertEqual(parts["THANKS TO"], sorted(parts["THANKS TO"], key=lambda n: n[0].casefold()))
        many, source = self.read(lambda t: t.replace("[THANKS TO]\n", "[THANKS TO]\n" + "".join(f"helper_{i:03}\n" for i in range(150))))
        self.assertEqual(len(many["THANKS TO"]), len(parts["THANKS TO"]) + 150)
        self.assertIn(f"#define N_THANKS {len(many['THANKS TO'])}\n", source)

    def test_refuses(self):
        for change in (lambda t: t.replace("[THANKS TO]\n", "[THANKS TO]\nna\u00efve\n"), lambda t: t.replace("[THANKS TO]\n", "[THANKS TO]\nXEVAN\n"),
                       lambda t: t.replace("[AI MODELS]", "[MODELS]"), lambda t: t.replace("  Grok 4.7\n", "  a\n  b\n  c\n"), lambda t: "one\n" + t,
                       lambda t: t.replace("NFL2K5Tool / ", ""),
                       lambda t: t.replace("\nnemo\n", "\nnemo: a very long idea about the ring\n"), lambda t: t.replace("[THANKS TO]\n", "[THANKS TO]\nNemo\n")):
            with self.assertRaises(ValueError):
                self.read(change)


@needs_retail
class Install(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = Path(RETAIL).read_bytes()
        cls.base = space.apply(cls.retail, (space.COMP_PICKS_REQUEST,), scaleout=True)[0]
        cls.new, cls.receipt = pages.apply(cls.base)

    def test_on_and_read_back(self):
        self.assertEqual((pages.status(self.retail), pages.status(self.base), pages.status(self.new), space.status(self.new)),
                         ("retail", "retail", "applied", "applied"))
        self.assertEqual(len(pages.registered(self.new)), 25)
        self.assertTrue(all(pages.registered(self.new).values()))
        self.assertFalse(any(pages.registered(self.base).values()))
        again, receipt = pages.apply(self.new)
        self.assertEqual((again, receipt["changed_bytes"]), (self.new, 0))

    def test_only_its_own_places_are_changed(self):
        """In the original's part of the program: 24 page functions, 15 messages of an old title, the drawing of the old manual, 15 of a covered wallpaper, the four actions of the sign-in and what else stood there, the words about the online service, the box and the call, seven places of the Trophy Room, nothing else."""
        rows = pages.reservations(self.new)
        self.assertEqual(len(rows), 90)
        places = {va for r in rows for va in range(int(r["start"], 16), int(r["end"], 16))}
        old, new = pages.XbeImage(self.base), pages.XbeImage(self.new)
        for va, size in ((0x11000, 0x40F000), (0x4E3AE0, 0x585E00), (0xA69980, 0x8F900), (0xE60320, 0x5D3A0)):
            a, b = old.read(va, size), new.read(va, size)
            changed = {va + i for i in range(size) if a[i] != b[i]} if a != b else set()
            self.assertLessEqual(changed, places)
        self.assertEqual(pages.reservations(self.base), [])
        back = pages.XbeImage(pages.underlying_view(self.new))
        for va in places:
            self.assertEqual(back.read(va, 1), old.read(va, 1))
        listed = pages.places(self.base, int(self.receipt["code_va"], 16))
        self.assertEqual(len(listed), 90)
        for va, before, after in listed:                       # the list for the other owners says the same
            self.assertEqual((old.read(va, len(before)), new.read(va, len(after))), (before, after))

    def test_the_call_of_the_crib_ends_only_with_the_crib(self):
        from mod_editor.core import nfl2k5_crib_trophy_room as crib
        self.assertEqual(pages.XbeImage(self.new).read(pages.CALL, 6), pages.CALL_BEFORE)
        trimmed = pages.apply(crib.apply(self.base)[0])[0]
        self.assertEqual((pages.status(trimmed), crib.status(trimmed)), ("applied", "applied"))
        self.assertEqual(pages.XbeImage(trimmed).read(pages.CALL, 6), pages.CALL_NEVER)
        jump = lambda raw, at: at + len(raw) + struct.unpack("<i", raw[-4:])[0]
        self.assertEqual(jump(pages.CALL_NEVER, pages.CALL), jump(pages.CALL_BEFORE, pages.CALL))

    def test_the_trophy_room_is_ours_only_where_the_crib_is_cut(self):
        from mod_editor.core import nfl2k5_crib_trophy_room as crib
        places = {pages.ROOM: 5, **dict.fromkeys(pages.OLD_TITLE, 5), pages.ROOM_LIST: 4, pages.ROOM_PAGE: 4, **dict.fromkeys(pages.ROOM_CAMERAS, 5)}
        read = lambda payload: [pages.XbeImage(payload).read(va, n) for va, n in places.items()]
        self.assertEqual(read(self.new), read(self.retail))
        first = pages.apply(crib.apply(self.base)[0])[0]
        self.assertEqual((pages.status(first), crib.status(first)), ("applied", "applied"))
        va = int(pages.apply(self.base)[1]["code_va"], 16)
        call, title, frame, rows, page, *cameras = read(first)
        self.assertEqual(pages.ROOM + 5 + struct.unpack("<i", call[1:])[0], va + pages.built.LABELS["crib"])
        self.assertEqual((title, frame), (b"\x90" * 5,) * 2)
        wide = va + pages.built.LABELS["crib_wide"]
        for at, camera in zip(pages.ROOM_CAMERAS, cameras):
            self.assertEqual((camera[:1], at + 5 + struct.unpack("<i", camera[1:])[0]), (b"\xe8", wide))
        # a game counts as loaded only during the game's own camera switch
        self.assertEqual(pages.XbeImage(first).read(wide, 18), b"\xff\x05\x10\x3a\xa8\x00\xe8" + struct.pack("<i", 0x2AC80 - wide - 11) + b"\xff\x0d\x10\x3a\xa8\x00\xc3")
        self.assertEqual(struct.unpack("<I", rows)[0], va + pages.built.LABELS["crib_list"])
        self.assertEqual(struct.unpack("<I", page)[0], va + pages.built.LABELS["profile_page"])
        self.assertEqual(read(pages.underlying_view(first)), read(self.retail))

    def test_nothing_goes_online_any_more(self):
        """The words "signed in" and "online" are written 1 at one place each. Who leads there is cut, on every way."""
        image = pages.XbeImage(self.new)
        code = image.read(0x11000, 0x40F000)
        word = lambda va: struct.unpack("<I", image.read(va, 4))[0]

        def callers(target):
            out, at = [], -1
            for op in (b"\xe8", b"\xe9"):
                at = -1
                while (at := code.find(op, at + 1)) >= 0:
                    if at + 5 <= len(code) and (0x11000 + at + 5 + struct.unpack_from("<i", code, at + 1)[0]) & 0xFFFFFFFF == target:
                        out.append(0x11000 + at)
            return out
        self.assertEqual(callers(0x146790), [])                               # the silent sign-in when the main menu opens
        self.assertEqual(callers(0x146730), [])                               # an invitation that waits at the start
        signs_in = callers(0x12B9D0)
        self.assertTrue(signs_in)
        for at in signs_in:                                                   # in the silent sign-in and in the sign-in page's own functions
            self.assertTrue(0x146790 <= at < 0x1467F0 or 0x146DD0 <= at < 0x146EB0, hex(at))
        self.assertEqual(callers(0x146DD0) + callers(0x1462F0), [])
        actions = word(pages.ONLINE + 4)                                      # its list calls none of them
        self.assertEqual([word(actions + 8 * i) for i in range(5)], [pages.NOBODY] * 4 + [0])
        for va in (0x146DD0, 0x1462F0):                                       # and no other list names them
            self.assertEqual(self.new.count(struct.pack("<I", va)), 1)
        self.assertEqual((image.read(0x371487, 2), image.read(0x371633, 2), image.read(0x3717D0, 6)), (b"\x81\xfe", b"\x81\xfb", b"\xb8\x0e\0\0\0\xc3"))      # the manual: 14 chapters
        self.assertEqual((word(0x371489) - 0x58D93C, word(0x371635) - 0xCC3B8C), (14 * 4, 14 * 0x14))
        self.assertEqual((word(0x555200 + 0x10), word(0x555164 + 8), word(0x555164 + 0x2C)), (0x5550C8, 0x578530, 0x14CBA0))      # Downloaded Rosters
        for va, (old, new) in pages.TEXTS.items():
            self.assertEqual(image.read(va, 2 * len(new) + 2).decode("utf-16le"), new + "\0")
            self.assertEqual(pages.XbeImage(self.retail).read(va, 2 * len(old) + 2).decode("utf-16le"), old + "\0")
        for va, row in ((0xEA483C, 0x54070C), (0xEA4864, 0x540740), (0xEA488C, 0x540774), (0xE6FCC8, 0x4F826C)):      # the old films' names are used by their rows alone, the trophy's by its table
            self.assertEqual((word(row), self.new.count(struct.pack("<I", va))), (va, 1))

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "Unicorn absent")
    def test_the_online_rows_stay_hidden(self):
        """Players/Friends, Online Options: the game's own question for each row, nobody signed in."""
        import unicorn as uc
        from unicorn import x86_const as x86
        image = pages.XbeImage(self.new)
        for ask in (0x14CC00, 0x14CBA0):
            m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
            m.mem_map(0x11000 & ~0xFFF, 0x410000); m.mem_map(0xA60000, 0x400000); m.mem_map(0x3000000, 0x10000)
            m.mem_write(0x11000, image.read(0x11000, 0x40F000))
            m.mem_write(0x3008000, struct.pack("<I", 0x3000000)); m.reg_write(x86.UC_X86_REG_ESP, 0x3008000)
            m.reg_write(x86.UC_X86_REG_EDX, 0x3001000); m.reg_write(x86.UC_X86_REG_ECX, 0x3002000)
            m.emu_start(ask, 0x3000000, count=2000)
            self.assertEqual(struct.unpack("<I", m.mem_read(0x3001008, 4))[0], 1)

    def test_the_two_pages_nobody_opens_are_left_alone(self):
        """No word of the program names them, so no list and no row leads there."""
        for page in (0x574D70, 0x574EE8):
            self.assertEqual(self.retail.count(struct.pack("<I", page)), 0)

    def test_refuses(self):
        with self.assertRaises(pages.ProfilePagesError):
            pages.apply(self.retail)                  # no extended space: the 64 MB game
        for va in (pages.VIP[3] + 8, pages.COACH[0] + 8, 0x34E7B0):
            for payload in (self.base, self.new):
                other = bytearray(payload)
                struct.pack_into("<I", other, pages.XbeImage(payload).offset(va, 4), 0x326254)
                self.assertEqual(pages.status(bytes(other)), "foreign")


@needs_elf32
@needs_retail
class Drawn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.check, cls.compare = load("check"), load("compare")
            cls.view, cls.made_up = cls.check.view, cls.check.made_up
            cls.m = cls.view.Profile()
        except (ImportError, OSError) as exc:
            raise unittest.SkipTest(f"the viewer's files are missing: {exc}") from exc
        cls.m.frames = 1

    def words(self, page):
        self.m.show(page)
        return [r[1] for r in self.m.log if r[0] == "word"]

    def test_old_against_new_value_by_value(self):
        m = self.m
        for seed in (1, 2):
            m.profile(self.made_up.record("CARTER", seed=seed), self.made_up.history("CARTER", seed=seed))
            book = self.compare.book(m)
            self.assertEqual(self.compare.places(m, book), [])
            m.open(self.view.VIP[0])
            for page, want in self.compare.expected(m, book).items():
                have = self.words(self.view.VIP[page - 1])
                self.assertEqual([w for w in want if w not in have], [], f"page {page}")

    def test_the_way_to_the_profiles(self):
        """VIP, Manage VIP, Select Profile and all three books of the Stat Book: no overlap, and the books say what the game says."""
        m, view = self.m, self.view
        for kind in self.check.KINDS:
            self.check.two(m, kind)
            for page, cursors in ((0x574BF8, (0, 2)), (0x574AF8, (0, 6)), (view.CHOOSE, (0, 1, 2, 33))):
                for cursor in cursors:
                    m.way(page, cursor)
                    self.assertEqual(self.check.faults(m), [], f"{kind} {page:x} {cursor}")
            for sheet in range(3):
                self.assertEqual(self.check.stat_book(m, sheet), [])
        m.put(view.SLOT, 3)
        m.way(0x574AF8, 4)
        self.assertIn("EMPTY SLOT: CREATE OR LOAD A VIP", [r[1] for r in m.log if r[0] == "word"])
        m.put(view.SLOT, 0)                              # SELECT A PROFILE TO MANAGE: Manage already stands there, the rows are still VIP's
        m.way(0x574BF8, 2)
        before = [r for r in m.log if r[0] == "word"]
        m.put(m.menu, 0x574AF8)
        m.put(m.menu + 4, 0)
        m.log.clear()
        m.call(m.labels["vip_rows"], ecx=m.menu, edx=7, budget=30_000_000)
        self.assertEqual([r for r in m.log if r[0] == "word"], before)

    def says(self):
        self.assertEqual(self.check.faults(self.m), [])
        return [r[1] for r in self.m.log if r[0] == "word"]

    def test_celebrations_sound_registration_and_sign_in(self):
        m = self.m
        self.check.two(m, self.made_up.PLAYED)
        for row, dances in ((0, False), (4, False), (2, True)):
            m.celebrate(row, 20 if dances else 0, dances)
            self.assertIn("CELEBRATIONS", self.says())
        for args in ((), (3, .35, .2, 2, 1), (0, 0., 0., 1, 0), (2, -.5, .5, 1, 1)):
            m.sound(*args)
            self.says()
        m.register()
        self.assertEqual(self.says()[:9], ["GET THE MOD", "SOFTDRINK 2K28", "THE FREE MOD FOR ESPN NFL 2K5", "GITHUB.COM/CRUUZ/", "2K-FOOTBALL-MOD-TOOLS",
                                           "NEW VERSIONS", "THE EDITOR", "HELP", "SCAN WITH YOUR PHONE"])
        m.online()
        self.assertEqual(self.says()[:3], ["ONLINE", "COMING SOON", "|M_BACK|"])

    def test_credits_name_everybody_in_the_file_and_the_triggers_go_round(self):
        text = load("credits_text").read()
        m, names, seen = self.m, text["THANKS TO"], []
        sheets = 4 + (len(names) + 38) // 39
        for sheet in range(sheets):
            m.credits(sheet)
            page = self.says()
            self.assertIn(f"PAGE {sheet + 1} OF {sheets}", page)
            seen += page
        for name in (*(n[0] for n in names), text["CREATOR"][0], text["PAVING THE WAY"][0], *text["PAVING THE WAY"][3:], text["SPECIAL THANKS"][0], *(t[0] for t in text["TOOLS AND RESEARCH"])):
            self.assertIn(name, seen)                                       # letter for letter
        for maker, what, models in text["AI MODELS"]:
            for line in (maker, *what.split(" / "), *models):
                self.assertIn(line.upper(), seen)
        for line in (*text["CREATOR"][1:], *text["PAVING THE WAY"][1:3], *text["SPECIAL THANKS"][1:], *(w for t in text["TOOLS AND RESEARCH"] for w in t[1:]), *text["ORIGINAL GAME"]):
            self.assertIn(line.upper(), seen)
        for idea in (n[1] for n in names if n[1:]):
            self.assertIn(idea.upper(), seen)
        m.credits(sheets)                                                    # one more than there are: the first again
        self.assertIn(f"PAGE 1 OF {sheets}", self.says())

    @unittest.skipUnless(importlib.util.find_spec("cv2"), "needs OpenCV")
    def test_a_phone_reads_the_address_from_the_picture(self):
        import cv2
        import tempfile
        self.m.register()
        with tempfile.TemporaryDirectory() as tmp:
            self.m.paint(Path(tmp, "page.png"))
            whole = cv2.imread(str(Path(tmp, "page.png")))
        self.assertEqual(whole.shape, (960, 1706, 3))
        for size in ((1706, 960), (853, 480), (640, 448)):                # the last one: as many points as the game draws
            picture = cv2.resize(whole, size, interpolation=cv2.INTER_AREA)
            self.assertEqual(cv2.QRCodeDetector().detectAndDecode(picture)[0], load("qr").ADDRESS, size)

    @unittest.skipUnless(importlib.util.find_spec("qrcode"), "needs qrcode")
    def test_the_square_is_what_its_library_gives(self):
        self.assertEqual(load("qr").TARGET.read_text(), load("qr").header())

    def test_the_trophy_room_says_what_the_game_says(self):
        m = self.m
        kinds = (28, 44, 40, 35, 35, 32, 20, 1, 19)
        for done in (0, 1, 3):
            for kind in range(9):
                if kind == 7:
                    continue
                m.room(10, done=done, kind=kind)
                seen, start, total = self.says(), 0, 0
                for k, n in enumerate(kinds):
                    won = sum(1 for i in range(start, start + n) if done and i % done == 0)
                    start += n
                    if k != 7:
                        self.assertIn(f"{won} OF {n}", seen)
                        total += won
                self.assertIn(str(total), seen)
                for at in () if done != 3 else range(0, kinds[kind] - (8 if kind < 3 else 10) + 1, 8 if kind < 3 else 10):
                    m.room(11, done=done, kind=kind, at=at)
                    self.says()
        for state in (1, 2, 3, 6, 7, 17):
            for done in (0, 1):
                m.room(state, done=done, cabinet=1, shelf=1, place=2, text="Reach them in one game. " * 30)
                self.assertFalse([w for w in self.says() if "CRIB" in w.upper()])
        m.room(3, rows=("User Card", "Milestone Info", "Exit"), at=2)
        self.assertIn("EXIT", self.says())
        m.log.clear()
        m.put(0xAC7448, 16)                         # a part of the room that is not ours stays the game's
        self.assertEqual(m.call(m.labels["crib"], edi=m.menu, budget=30_000_000), 16)
        self.assertEqual(m.log, [])

    def test_the_trailers_trophy_has_the_rows_name_and_stays_won(self):
        """List, User Card, the trophy up close and the pop-up take one text; what is won hangs on the milestone's number."""
        m, (old, new), at = self.m, pages.TEXTS[0xE6FCC8], 0xE6FCC8
        before = bytes(m.uc.mem_read(at, 2 * len(old) + 2))
        self.assertEqual(before.decode("utf-16le"), old + "\0")
        seen = {}
        try:
            for words in (old, new):
                m.uc.mem_write(at, words.encode("utf-16le").ljust(len(before), b"\0"))
                m.room(11, done=5, kind=8)                                   # every fifth is won, this one (235) too
                rows = self.says()
                seen[words] = [w for w in rows if w != words.upper()]
                self.assertEqual(rows.index(words.upper()) + 1, next(i for i, w in enumerate(rows) if ", 2026" in w))      # the day it was won
                m.room(7, done=5, cabinet=0, shelf=6, place=5)
                self.assertIn(words.upper(), self.says())
                m.room(10, done=0, kind=8)
                self.assertTrue([w for w in self.says() if w.startswith("WATCHED THE") and words.upper().startswith(w)])
                room = m.string(" " * 100)
                m.call(0x10F290, edx=235, args=(room, 1))                    # the words the pop-up is made of
                self.assertEqual(m.text_at(room), words)
        finally:
            m.uc.mem_write(at, before)
        self.assertEqual(*seen.values())

    def test_an_empty_vip_after_a_full_one_shows_dashes_and_no_foreign_numbers(self):
        """The game keeps the last VIP's shares when the next one has no moves; 0 games must not divide by zero."""
        m = self.m
        self.check.dress(m, "played")
        m.show(self.view.VIP[1])
        self.check.dress(m, "empty")
        for i, page in enumerate(self.view.VIP):
            body = [w for w in self.words(page) if w not in (f"PAGE {i + 1} OF 11",)]
            foot = body.index("PAGES OF THIS PROFILE")
            self.assertEqual([w for w in body[:foot] if any(c.isdigit() for c in w)], [], f"page {i + 1}")
            self.assertTrue({"-", "NONE YET"} & set(body), f"page {i + 1}")

    def test_plays_without_a_move_are_no_taps(self):
        """A game left early: plays are counted, no move was made. The original's 1 - 0 would say TAP 100%."""
        import struct
        def share(page, *extra):
            h = bytearray(0x3E78)
            for at, value in ((0xDF6, 10), (0xDFA, 10), *extra):
                struct.pack_into("<H", h, at, value)
            self.m.profile(bytes(0x1278), h)
            words = self.words(page)
            return words[words.index("TAP OR CHARGE"):words.index("CHARGE = BUTTON HELD FOR A BIGGER MOVE")]
        ball, line = self.view.VIP[1:3]
        for page in (ball, line):
            self.assertIn("NONE YET", share(page))
            self.assertNotIn("100%", share(page))
        for page, extra in ((ball, (0x10C2, 1)), (line, (0xE0A, 1)), (line, (0xE18, 1)), (line, (0xE1A, 1)), (line, (0xE1C, 1))):
            self.assertIn("100%", share(page, extra), hex(extra[0]))
        self.assertIn("30%", share(ball, (0xE22, 3)))
        self.assertIn("30%", share(line, (0xE20, 3)))

    def test_every_kind_on_every_page_without_overlap(self):
        for kind in self.check.KINDS:
            self.check.dress(self.m, kind)
            for page in self.view.VIP:
                self.m.show(page)
                self.assertEqual(self.check.faults(self.m), [], f"{kind} {page:x}")
            self.check.guest(self.m, kind)
            for i, page in enumerate(self.view.VIP[:5]):
                self.assertIn(f"PAGE {i + 1} OF 5", self.words(page))
                self.assertEqual(self.check.faults(self.m), [], f"guest {kind} {page:x}")

    def test_every_rating_of_a_coach_is_the_one_in_his_record(self):
        """Against the editor's own table of a coach's bytes."""
        m, label = self.m, {"qb": "QUARTERBACK", "rb": "RUNNING BACK", "te": "TIGHT END", "wr": "RECEIVER", "ol": "O-LINE", "dl": "D-LINE", "lb": "LINEBACKER",
                            "db": "SECONDARY", "special_teams": "SPECIAL TEAMS", "professionalism": "PROFESSIONAL"}
        self.assertEqual(len(fs.COACH_RATINGS), 23)
        for team in (0, 11, 31):
            self.check.coach(m, team)
            man = m.get(self.view.MAN)
            byte = lambda at: m.uc.mem_read(man + at, 1)[0]
            rows = [self.words(page) for page in self.view.COACH]
            for i, name in enumerate(fs.COACH_RATINGS):
                value, page = str(byte(fs.COACH_RATINGS_OFFSET + i)), rows[0 if i < 7 else 1 if i < 16 else 2]
                if i >= 7:
                    self.assertEqual(page[page.index(label.get(name, name.upper())) + 1], value, name)
                else:
                    self.assertIn(value, page, name)
            shares = [f"{byte(fs.COACH_TENDENCIES_OFFSET + fs.COACH_TENDENCIES.index(n))}%" for n in fs.COACH_TENDENCIES if n.startswith(("run_", "pass_"))]
            self.assertEqual([w for w in rows[3] if w.endswith("%")], shares)

    def test_the_game_manual_keeps_every_word(self):
        """The game's own reader splits a made-up manual; every word stands on the page it belongs to, none runs over the edge."""
        from tests.mod_editor.test_nfl2k5_manual_text import book
        import re
        long = "Hold |R1| and press |CROSS| to call the play again before the clock runs down and the other team can change. " * 6
        rows = [("t", "PLAY NOW"), ("h", "|U|PLAY NOW|/U|"), ("p", "|B|A bold heading|/B|"), ("p", long), ("b", ""), ("p", "|BULLET| |B|Side|/B|: |U|Home|/U| / Away : " + long),
                ("n", ""), ("p", "|L1|+|RANALOG| The next page.")] + [("p", f"Line {i} of many.") for i in range(60)]
        m = self.view.Profile()
        m.frames = 1
        clean = lambda s: re.sub(r"\s+|\|BULLET\||\|/?[BU]\|", "", s)
        file = book(c2=rows)
        m.manual(file)
        leaves, at, seen = m.get(0xCC3CB4), m.get(0xCC3CB8), ""
        self.assertGreater(leaves, 17)
        for leaf in range(1, leaves):
            m.manual(file, leaf)
            words = [r[1] for r in m.log if r[0] == "word"]
            self.assertIn(f"PAGE {leaf} OF {leaves - 1}", words)
            self.assertEqual([f for f in self.check.faults(m) if "off the picture" in f], [], leaf)
            self.assertGreaterEqual(m.get(at + 12 * 600 + 8), 20)                 # the letters
            self.assertLess(m.get(at + 12 * 600 + 4), 40)                         # the lines
            if m.get(at + 12 * leaf) == 1:
                body = words[words.index("CHAPTERS") + 15:]                       # behind the fourteen chapters of the list
                body = body[:next(i for i, w in enumerate(body) if w.startswith("|M_") or w == "TURN PAGE")]
                seen += "".join(map(clean, body))
        want = "".join(clean(s) for k, s in rows if k in "tp")
        self.assertEqual(seen, want)

    def test_a_coach_has_his_team_outside_a_franchise(self):
        """Seen in the running game (12/25): the table of the clubs at 0xE5786C is empty at the main menu, his logo was missing."""
        m = self.m
        men, table = [m.get(m.team(t) + 0x14C) for t in range(32)], bytes(m.uc.mem_read(0xE5786C, 128))
        logos = lambda: [r[1] for r in m.log if r[0] == "shape" and r[1] is not None]
        try:
            m.uc.mem_write(0xE5786C, bytes(128))
            for man in men:
                m.put(self.view.SLOT, 0xFFFFFFFF)
                m.put(self.view.MAN, man)
                for page in self.view.COACH:
                    self.words(page)
                    self.assertEqual((len(logos()), self.check.faults(m)), (2, []), f"{man:x} {page:x}")      # in the head and in the box
        finally:
            m.uc.mem_write(0xE5786C, table)

    def test_the_box_of_something_reached(self):
        m = self.m
        self.check.dress(m, "played")
        want = (["NFL", "+50", "CREDITS"], ["NFL", "+1000", "CREDITS"], ["CREDITS", "AFTER THE GAME"], ["+120", "+1045", "+60"],
                ["VIP1 WON A PRO"], ["3", "NEW TROPHIES", "NEW TROPHY", "12"])
        for words, seen in zip(self.view.POPS, want):
            m.log.clear()
            m.pop(words)
            have = [r[1] for r in m.log if r[0] == "word"]
            self.assertEqual([w for w in seen if not any(w in h for h in have)], [], words)
            self.assertFalse(any("Crib" in h or "Bankroll" in h for h in have), have)
            self.assertEqual(self.check.faults(m), [])
        m.log.clear()
        m.pop(self.view.POPS[0], 0)                 # slid out: nothing is drawn
        self.assertEqual(m.log, [])

    def test_only_the_drawing_is_ours_and_nothing_is_written(self):
        m = self.m
        self.check.dress(m, "played")
        asked = []
        m.trap(self.view.PROFILE, lambda: asked.append(m.reg("EDX")) or 1)
        m.open(self.view.VIP[0])
        before = bytes(m.uc.mem_read(self.view.U, 0x1278)) + bytes(m.uc.mem_read(self.view.H, 0x3E78))
        for message in (1, 3, 4, 6, 9, 0xA, 7):
            m.call(m.labels["profile_page"], ecx=m.menu, edx=message, budget=30_000_000)
        self.assertEqual(asked, [1, 3, 4, 6, 9, 0xA])
        self.assertEqual(bytes(m.uc.mem_read(self.view.U, 0x1278)) + bytes(m.uc.mem_read(self.view.H, 0x3E78)), before)
        m.put(m.menu, 0x574BF8)                      # any other page keeps the old drawing
        m.call(m.labels["profile_page"], ecx=m.menu, edx=7, budget=30_000_000)
        self.assertEqual(asked[-1], 7)


if __name__ == "__main__":
    unittest.main()
