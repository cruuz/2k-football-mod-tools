"""b779-pt1: real official-headshot Player Card portraits for the created real free agents."""
from __future__ import annotations

import io
import json
import struct
import sys
from types import SimpleNamespace
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_real_portraits as rp  # noqa: E402
from mod_editor.core import nfl2k5_rookie_faces as rf  # noqa: E402
from tests.mod_editor.test_b778_rh1_rookie_faces import Portraits  # noqa: E402


class Manifest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = rp.load_manifest()

    def test_ids_are_in_their_own_window(self):
        ids = rp.portrait_ids(self.doc)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(min(ids), rp.ID_BASE)                          # gaps and any order are fine (b81)
        self.assertLess(max(ids), rp.ID_LIMIT)
        self.assertLess(max(ids), 65536)

    def test_window_cannot_collide_with_other_portrait_users(self):
        """Retail 0..9507, coaches 7000..7037, the rookie bank (1000..21695), the alien (1947) and every no-photo
        selector (7100, 21696..23086) all sit below the window; the u16 holds it."""
        self.assertGreater(rp.ID_BASE, rf.ID_END)
        self.assertGreater(rp.ID_BASE, 23086)
        bank = rf.bank_ids(rf.load_bank())
        self.assertFalse(set(bank) & set(rp.portrait_ids(self.doc)))

    def test_every_player_is_identified_and_sourced(self):
        gsis = set()
        for r in self.doc["portraits"]:
            self.assertRegex(r["gsis_id"], r"^00-\d{7}$")
            self.assertNotIn(r["gsis_id"], gsis)
            gsis.add(r["gsis_id"])
            self.assertTrue(r["first"] and r["last"] and 1 <= r["birth_month"] <= 12 and 1 <= r["birth_day"] <= 31)
            self.assertTrue(r["source_url"].startswith(("https://static.www.nfl.com/", "https://a.espncdn.com/")))
            self.assertEqual(len(r["source_sha256"]), 64)
            self.assertIn(r["group"], ("free_agent", "refresh_created", "created_player", "roster_player", "classic_player"))
            self.assertIn(r["review"], ("ok", "ok_flagged"))
        self.assertEqual(len(gsis), len(self.doc["portraits"]))

    def test_no_reference_photo_ships(self):
        """Only the 128x128 P8 atlases and the manifest are in the data folder."""
        names = sorted(p.name for p in rp.DATA_DIR.iterdir())
        self.assertEqual(names[0], "faces_00.png")
        self.assertTrue(all(n == "portraits.json" or n.startswith("faces_") for n in names), names)
        for sheet in self.doc["atlases"]:
            self.assertEqual(rp.sha((rp.DATA_DIR / sheet["file"]).read_bytes()), sheet["sha256"])

    def test_kaepernick_is_the_facing_camera_espn_headshot(self):
        rows = [r for r in self.doc["portraits"] if r["gsis_id"] == "00-0027974"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["source_url"], "https://a.espncdn.com/i/headshots/nfl/players/full/14001.png")


class SignedAndUnattachedPlayers(unittest.TestCase):
    """b780-b9 (D12): the created real players that were neither free agents nor refresh-created when pt1 listed its targets
    (signed or unattached players: the v0.8 roster holds 49 of them with a no-photo selector) get the same real headshots."""

    @classmethod
    def setUpClass(cls):
        cls.doc = rp.load_manifest()
        cls.rows = [r for r in cls.doc["portraits"] if r["group"] == "created_player"]

    def test_the_forty_nine_extra_players_follow_pt1_in_the_same_window(self):
        self.assertEqual(len(self.rows), 49)
        self.assertEqual([r["id"] for r in self.rows], list(range(30946, 30946 + 49)))
        self.assertLess(self.rows[-1]["id"], rp.ID_LIMIT)
        self.assertEqual(len([r for r in self.doc["portraits"] if r["id"] < 30995]), 995)     # pt1 + b9; rst2 follows
        names = {(r["first"], r["last"]) for r in self.rows}
        for who in (("Andre", "James"), ("Eric", "Kendricks"), ("Jake", "Haener"), ("Marte", "Mapu"), ("Deuce", "Vaughn")):
            self.assertIn(who, names)
        # nobody is listed twice, in these rows or against the pt1 rows
        every = [(r["first"], r["last"], r["birth_month"], r["birth_day"]) for r in self.doc["portraits"]]
        self.assertEqual(len(every), len(set(every)))
        self.assertEqual(len({r["source_sha256"] for r in self.doc["portraits"]}), len(self.doc["portraits"]),
                         "no two players share a source image (a placeholder or the wrong person)")

    def test_sources_are_official_and_the_espn_rows_name_their_espn_id(self):
        for r in self.rows:
            self.assertIn(r["source_list"], ("roster_2026", "players.csv", "espn"))
            self.assertTrue(r["source_url"].startswith(("https://static.www.nfl.com/", "https://a.espncdn.com/")), r["source_url"])
            self.assertEqual(r["review"], "ok")
        espn = [r for r in self.rows if r["source_list"] == "espn"]
        self.assertEqual(len(espn), 8)
        for r in espn:
            self.assertRegex(r["source_url"], r"^https://a\.espncdn\.com/i/headshots/nfl/players/full/\d+\.png$")
        self.assertEqual(self.doc["additions"][0]["rows"], 49)

    def test_the_atlas_cells_are_distinct_and_decode(self):
        faces = dict(rp.faces(self.doc))
        cells = {(r["atlas"], tuple(r["cell"])) for r in self.doc["portraits"]}
        self.assertEqual(len(cells), len(self.doc["portraits"]), "two portraits share an atlas cell")
        for r in self.rows:
            idx, pal = faces[r["id"]]
            self.assertEqual((len(idx), len(pal)), (128 * 128, 1024))
            alpha = bytes(pal[4 * i + 3] for i in idx)
            self.assertGreater(sum(1 for a in alpha if a >= 200) / len(alpha), 0.25, r["id"])

    def test_a_player_who_is_on_a_team_or_on_no_list_still_gets_his_portrait(self):
        """The build matches by name and birth day, never by free-agent membership or slot (the v0.8 roster holds these 49
        with a 21701..22898 selector, off the free-agent list)."""
        P = Assignment.P
        doc = Assignment.Doc([P("primary", "Andre", "James", 21701, 5, 2, 0x1000),       # a signed C with a selector
                              P("primary", "Eric", "Kendricks", 22410, 2, 29, 0x2000),    # unattached ILB
                              P("primary", "Jake", "Haener", 1532, 3, 10, 0x3000)])        # already holds a real portrait id
        plan = rp.plan_assignments(doc, self.doc)
        by = {name: (off, pid) for off, pid, name in plan["writes"]}
        self.assertEqual(by["Andre James"][0], 0x1000 + rp.PHOTO_FIELD)
        self.assertEqual(by["Eric Kendricks"][0], 0x2000 + rp.PHOTO_FIELD)
        self.assertNotIn("Jake Haener", by)
        self.assertIn("Jake Haener", plan["kept"])


class Faces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = rp.load_manifest()
        cls.faces = rp.faces(cls.doc)

    def test_every_face_is_p8_with_soft_alpha(self):
        self.assertEqual(len(self.faces), len(self.doc["portraits"]))
        for pid, (idx, pal) in self.faces:
            self.assertEqual((len(idx), len(pal)), (128 * 128, 1024))
            self.assertLess(max(idx) if idx else 0, 256)
        pid, (idx, pal) = self.faces[0]
        alphas = {pal[4 * i + 3] for i in set(idx)}
        self.assertIn(0, alphas, "the cutout background is transparent like the retail portraits")
        self.assertGreater(len(alphas), 2, "soft edge alpha is kept")

    def test_faces_look_like_portraits(self):
        """Each cutout has a transparent border and an opaque face area (not blank, not a full-frame fill)."""
        for pid, (idx, pal) in self.faces:
            alpha = bytes(pal[4 * i + 3] for i in idx)
            opaque = sum(1 for a in alpha if a >= 200) / len(alpha)
            self.assertGreater(opaque, 0.25, pid)
            self.assertLess(opaque, 0.995, pid)
            self.assertGreater(len({idx[i] for i in range(0, len(idx), 7)}), 30, pid)

    def test_record_growth_with_p8_faces(self):
        """The portrait record takes already-P8 faces next to the bank and keeps every slot byte-exact: the slot
        decodes back to the very indices and palette that shipped (decode round trip)."""
        from tools import nfl_txtr as tx
        names = ["0001", "0102", "8000"]
        record = bytearray(b"CACR" + bytes(0x1C) + "portrait.cdf".encode("utf-16-le").ljust(0x40, b"\0"))
        hashes = sorted(rf.member_hash(n) for n in names)
        record += struct.pack("<II", 3, rf.SLOT) + struct.pack("<3I", *hashes) + bytes(20)
        struct.pack_into("<I", record, 4, len(record) - 32)
        by_hash = {rf.member_hash(n): Portraits._slot(n, tx) for n in names}
        cdf = b"".join(by_hash[h] for h in hashes)
        take = self.faces[:3]
        new_record, new_cdf, added = rf.build_portraits(bytes(record), cdf, take)
        self.assertEqual(added, 3)
        count, slot, new_hashes = rf.parse_record(new_record)
        self.assertEqual(count, 6)
        index = {h: i for i, h in enumerate(new_hashes)}
        for pid, (idx, pal) in take:
            i = index[rf.member_hash(f"{pid:04d}")]
            s = new_cdf[i * rf.SLOT:(i + 1) * rf.SLOT]
            self.assertEqual(rf.slot_name(s), str(pid))
            chunk = tx.parse_chunks(s[:rf.SPAN], allow_trailing=True)[0]
            decoded, _ = tx.decode_chunk(s[:rf.SPAN], chunk)
            tex = tx.parse_texture(decoded, chunk)
            video = decoded[chunk.system_bytes:]
            self.assertEqual(tx.unswizzle_2d(video[tex.pixel_offset:tex.pixel_offset + 16384], 128, 128, 1), idx)
            pal_bgra = video[tex.palette_offset:tex.palette_offset + 1024]
            self.assertEqual(b"".join(pal_bgra[4 * k + 2:4 * k + 3] + pal_bgra[4 * k + 1:4 * k + 2] + pal_bgra[4 * k:4 * k + 1]
                                      + pal_bgra[4 * k + 3:4 * k + 4] for k in range(256)), pal)
        for h, s in by_hash.items():
            i = index[h]
            self.assertEqual(new_cdf[i * rf.SLOT:(i + 1) * rf.SLOT], s)


class Assignment(unittest.TestCase):
    """plan_assignments on a fake roster document: match by first name, surname and birth day, never by slot."""

    class Rec:
        def __init__(self, photo, month, day):
            self.values = {"photo_id": photo}
            self._f = {"birth_month": month, "birth_day": day}

        def get(self, name):
            return self._f.get(name)

    class P:
        def __init__(self, pool, first, last, photo, month, day, offset):
            self.pool, self.first, self.last, self.offset = pool, first, last, offset
            self.record = Assignment.Rec(photo, month, day)

    class Doc:
        def __init__(self, players):
            self.players = players

    def manifest(self):
        return {"portraits": [
            {"id": 30000, "first": "Colin", "last": "Kaepernick", "birth_month": 11, "birth_day": 3},
            {"id": 30001, "first": "Jimmy", "last": "Garoppolo", "birth_month": 11, "birth_day": 2},
            {"id": 30002, "first": "Gone", "last": "Player", "birth_month": 1, "birth_day": 1},
            {"id": 30003, "first": "Same", "last": "Name", "birth_month": 5, "birth_day": 5},
        ]}

    def test_plan(self):
        P = self.P
        doc = self.Doc([P("primary", "Colin", "Kaepernick", 22554, 11, 3, 0x1000),       # no-photo selector: written
                        P("primary", "Jimmy", "Garoppolo", 1532, 11, 2, 0x2000),          # already a real portrait: kept
                        P("primary", "Same", "Name", 7100, 5, 5, 0x3000),
                        P("primary", "Same", "Name", 7100, 5, 5, 0x4000),                 # two matches: ambiguous
                        P("secondary", "Gone", "Player", 22000, 1, 1, 0x5000)])           # secondary pool: ignored
        plan = rp.plan_assignments(doc, self.manifest())
        self.assertEqual(plan["writes"], [(0x1000 + rp.PHOTO_FIELD, 30000, "Colin Kaepernick")])
        self.assertEqual(plan["kept"], ["Jimmy Garoppolo"])
        self.assertEqual(plan["ambiguous"], ["Same Name"])
        self.assertEqual(plan["missing"], ["Gone Player"])

    def test_index_shift_does_not_matter(self):
        P = self.P
        for offset in (0x1000, 0x9000):
            doc = self.Doc([P("primary", "Colin", "Kaepernick", 22554, 11, 3, offset)])
            plan = rp.plan_assignments(doc, self.manifest())
            self.assertEqual(plan["writes"][0][0], offset + rp.PHOTO_FIELD)

    def test_selector_ranges(self):
        for photo, expect in ((7100, True), (21696, True), (23086, True), (7099, False), (8000, False),
                              (10000, False), (21695, False), (0, False)):
            self.assertEqual(rp._selector(photo), expect, photo)


class RosterPlayersRst2(unittest.TestCase):
    """b780 rst2 (Q41, Q46): the real players the 11/03 refresh creates for the clubs' 53-man rosters, and the two players
    (Thorson, Masses) whose records showed another man's stock portrait."""

    @classmethod
    def setUpClass(cls):
        cls.doc = rp.load_manifest()
        cls.rows = [r for r in cls.doc["portraits"] if r["group"] in ("roster_player", rp.CLASSIC_GROUP)]

    def test_ids_follow_b9_in_a_wider_window_and_fill_a_fifth_atlas(self):
        self.assertEqual([r["id"] for r in self.rows], [*range(30995, 31411), *range(31500, 31505), *range(31411, 31449),
                                                        *range(31449, 31470)])
        # b780 rst2's 121 (ids 30995..31115), b81 roster-1125's 47 (31116..31162), the 9 named free agents
        # (31163..31171), 28 round-2 long-tail free agents (31172..31199), and 142 RO3/RO8 long-tail free agents
        # (31200..31341) in the expanded 30000..31999 window; then the 69 cards of the 12/22 rosters (31342..31410) and
        # b81 #64's five Seamen photographs (31500..31504), the 38 men of the 12/24 lists (31411..31448) and the 21 men of the
        # 12/31 lists (31449..31469)
        self.assertEqual(len(self.rows), 121 + 47 + 9 + 28 + 142 + 69 + 5 + 38 + 21)
        self.assertLess(max(r["id"] for r in self.rows), rp.ID_LIMIT)
        self.assertEqual(rp.ID_LIMIT, 32000)
        self.assertEqual({r["atlas"] for r in self.rows}, {"faces_03.png", "faces_04.png", "faces_05.png", "faces_06.png"})
        self.assertIn("faces_04.png", {a["file"] for a in self.doc["atlases"]})
        self.assertIn("faces_05.png", {a["file"] for a in self.doc["atlases"]})
        self.assertEqual([a["job"] for a in self.doc["additions"]][-10:],
                         ["b780-rst2", "b81-roster-1125", "b81-roster-1125-named", "b81-roster-1125-long",
                          "b81-roster-portraits-long", "b81-rosters", "b81-rosters-fa", "b81-seamen-photos",
                          "b82-roster-v7", "hf811-rosters"])
        every = [(r["first"], r["last"], r["birth_month"], r["birth_day"]) for r in self.doc["portraits"]]
        self.assertEqual(len(every), len(set(every)))

    def test_the_11_25_refresh_adds_the_47_players_it_creates(self):
        """b81 roster-1125: the players the 11/25 refresh creates (nflverse 53-man players the plan had no record for, among
        them Micah Parsons, Myles Garrett and Kerby Joseph, back from injured reserve) get their official headshots,
        under the record's own name (Nick Westbrook-Ikhine's surname is Westbrook: the 15-character buffer)."""
        added = self.rows[121:168]
        addition = next(a for a in self.doc["additions"] if a["job"] == "b81-roster-1125")
        self.assertEqual({k: v for k, v in addition.items() if k != "note"},
                         dict(job="b81-roster-1125", fetched="2026-11-25", rows=47, moved_from_wrong_faces=0))
        # each batch describes itself (review N1: the 11/25 batches had inherited the rst2 note)
        self.assertTrue(addition["note"].startswith("Real players on 2026 club rosters (nflverse 11/25)"))
        notes = [a["note"] for a in self.doc["additions"][-8:]]
        self.assertEqual(len(set(notes)), 7)             # the two 12/22 roster batches share one
        self.assertEqual([r["id"] for r in added], list(range(31116, 31163)))
        self.assertEqual({r["atlas"] for r in added}, {"faces_04.png"})
        names = {(r["first"], r["last"]) for r in added}
        for name in (("Micah", "Parsons"), ("Myles", "Garrett"), ("Kerby", "Joseph"), ("Nick", "Westbrook")):
            self.assertIn(name, names)

    def test_the_named_free_agents_have_their_official_headshots(self):
        """b81 roster-1125: nine named free
        agents. Manziel's NFL.com picture is the league's placeholder helmet, so his is the ESPN headshot of his espn_id."""
        named = self.rows[168:177]
        addition = next(a for a in self.doc["additions"] if a["job"] == "b81-roster-1125-named")
        self.assertTrue(addition["note"].startswith("Free agents named for the default pool"))
        self.assertEqual([r["id"] for r in named], list(range(31163, 31172)))
        self.assertEqual({r["last"] for r in named}, {"Manziel", "Griffin", "Carr", "Bridgewater", "Bortles", "Tebow", "Hurns",
                                                      "Walker", "Butler"})
        manziel = next(r for r in named if r["last"] == "Manziel")
        self.assertEqual((manziel["source_list"], manziel["source_url"]),
                         ("espn", "https://a.espncdn.com/i/headshots/nfl/players/full/16736.png"))
        self.assertLess(named[-1]["id"], rp.ID_LIMIT)

    def test_the_long_tail_free_agents_fill_the_rest_of_the_id_window(self):
        """b81 roster-1125 + RO3/RO8: the first 28 long-tail free agents hold ids 31172..31199; the remaining 142
        hand-checked non-retired long-tail free agents hold ids 31200..31341 in the expanded 30000..31999 window."""
        tail_r2 = self.rows[177:205]
        tail_ro3 = self.rows[205:347]
        add_r2 = next(a for a in self.doc["additions"] if a["job"] == "b81-roster-1125-long")
        self.assertTrue(add_r2["note"].startswith("Long-tail free agents"))
        add_ro3 = next(a for a in self.doc["additions"] if a["job"] == "b81-roster-portraits-long")
        self.assertEqual(add_ro3["rows"], 142)
        self.assertTrue(add_ro3["note"].startswith("Long-tail free agents (RO3/RO8)"))
        names = {(r["first"], r["last"]) for r in tail_r2 + tail_ro3}
        self.assertIn(("Reddy", "Steward"), names)            # 2026 snaps, now unsigned
        self.assertIn(("Sal", "Cannella"), names)             # 2025 snaps, ESPN college cutout
        self.assertIn(("Brad", "Wing"), names)                # ESPN combiner headshot (NFL.com was silhouette)
        self.assertIn(("Chase", "Claypool"), names)
        self.assertIn(("David", "Bakhtiari"), names)
        # Round 2 + RO8 dropped retirees / coaches must hold no portrait
        for retired in (("J.J.", "Watt"), ("Alejandro", "Villanueva"), ("Patrick", "Peterson"), ("Lawrence", "Guy"),
                        ("Troy", "Hill"), ("Denico", "Autry"), ("Shane", "Lemieux"), ("Raekwon", "McMillan"),
                        ("Austin", "Seibert"), ("William", "Gholston"), ("Marcus", "Peters"), ("Melvin", "Gordon"),
                        ("Brian", "Hoyer"), ("AJ", "McCarron"), ("Mason", "Cole"), ("Logan", "Thomas"),
                        ("Randy", "Gregory"), ("Jaylon", "Smith"), ("Kerry", "Hyder"), ("Richie", "James"),
                        ("Willie", "Snead"), ("Amari", "Rodgers"), ("Bradley", "Roby"), ("Cody", "Davis"),
                        ("Tyler", "Shatley"), ("Brett", "Maher"), ("Randy", "Bullock"), ("Carson", "Tinker")):
            self.assertNotIn(retired, names)
        self.assertEqual({r["id"]: (r["first"], r["last"]) for r in tail_r2 if r["last"] in ("Gipson", "Eifler")},
                         {31179: ("Tashaun", "Gipson"), 31199: ("Milo", "Eifler")})
        self.assertEqual([r["id"] for r in tail_r2], list(range(31172, 31200)))
        self.assertEqual([r["id"] for r in tail_ro3], list(range(31200, 31342)))
        self.assertTrue(all(r["source_url"].startswith("https://static.www.nfl.com/") for r in tail_r2))
        wing = next(r for r in tail_ro3 if (r["first"], r["last"]) == ("Brad", "Wing"))
        self.assertEqual(wing["source_list"], "espn")
        cannella = next(r for r in tail_ro3 if (r["first"], r["last"]) == ("Sal", "Cannella"))
        self.assertEqual(cannella["source_list"], "espn")
        # Plan assignments assigns portraits >= 31200 cleanly
        P = Assignment.P
        doc = Assignment.Doc([P("primary", "Sal", "Cannella", rp.NO_PHOTO_REFRESH,
                                cannella["birth_month"], cannella["birth_day"], 0x4000)])
        plan = rp.plan_assignments(doc, self.doc)
        self.assertEqual(plan["writes"], [(0x4000 + rp.PHOTO_FIELD, cannella["id"], "Sal Cannella")])
        self.assertGreaterEqual(cannella["id"], 31200)

    def test_the_seamen_photographs_follow_and_their_appearance_rows_name_them(self):
        """b81 #64: AJ McCarron (a free agent of the 12/02 roster, matched by name wherever he is) and four 2006 rookies
        of the Seamen classic team, whose appearance rows carry the portrait id themselves."""
        rows = [r for r in self.rows if 31500 <= r["id"] <= 31504]
        self.assertEqual([(r["id"], r["last"]) for r in rows],
                         [(31500, "McCarron"), (31501, "Gostkowski"), (31502, "Watkins"), (31503, "Anderson"), (31504, "Smith")])
        looks = json.loads((rp.ROOT / "data/nfl2k5_classic_teams/appearance.json").read_text(encoding="utf-8"))
        named = {look["name"]: look.get("photo_id") for look in looks["teams"]["seamen_2006"]}
        for r in rows[1:]:
            self.assertEqual(named[f"{r['first']} {r['last']}"], r["id"])
        self.assertEqual({r["group"] for r in rows[1:]}, {rp.CLASSIC_GROUP})
        plan = rp.plan_assignments(SimpleNamespace(players=[]), self.doc)
        self.assertIn("AJ McCarron", plan["missing"])
        self.assertNotIn("Stephen Gostkowski", plan["missing"])          # never expected on the main roster

    def test_a_picture_goes_on_the_disc_when_any_roster_names_its_id(self):
        """b81 #64: the faces used to follow the main roster's writes only, so a card whose roster already named its id
        (the Seamen, a roster shipped with its ids set) had no picture on the disc."""
        from unittest import mock
        from mod_editor.core import nfl2k5_rookie_faces as rookies, nfl2k5_roster_records as rr
        entry = SimpleNamespace(virtual_offset=0, size=0x40)

        class Archive:
            def __init__(self, *_a, **_k): pass
            def __enter__(self): return self
            def __exit__(self, *_a): return False
            def read(self, _at, size): return bytes(size)
        for named, expected in (({7100, 304}, []), ({7100, 31501, 31504, 30000, 31499}, [30000, 31501, 31504])):
            with mock.patch.object(rr, "_outer_image", return_value=Archive), \
                    mock.patch.object(rr, "_entry", return_value=entry), \
                    mock.patch.object(rr, "RosterDocument", return_value=SimpleNamespace(players=[])), \
                    mock.patch.object(rookies, "roster_photo_ids", return_value=named):
                self.assertEqual([i for i, _face in rp.prepare("any.iso")], expected)

    def test_thorson_and_masses_have_their_own_pictures_and_are_no_longer_wrong_faces(self):
        names = {(r["first"], r["last"]) for r in self.rows}
        self.assertIn(("Brett", "Thorson"), names)
        self.assertIn(("Hezekiah", "Masses"), names)
        wrong = {(w["first"], w["last"]) for w in self.doc["wrong_faces"]}
        self.assertNotIn(("Brett", "Thorson"), wrong)
        self.assertNotIn(("Hezekiah", "Masses"), wrong)
        self.assertIn(("Kage", "Casey"), wrong)               # his stock id must be cleared before his own card lands
        self.assertIn(("Kage", "Casey"), names)

    def test_the_12_22_rosters_players_without_a_picture_have_one(self):
        """b81 12/22: the men the dated roster gave their own number (31342..31404) are listed under that number, and
        the others it left without a picture follow them."""
        added = [r for r in self.rows if 31342 <= r["id"] < 31411]
        self.assertEqual([r["id"] for r in added], list(range(31342, 31411)))
        by_name = {(r["first"], r["last"]): r["id"] for r in added}
        self.assertEqual(by_name[("Laremy", "Tunsil")], 31342)
        self.assertEqual(by_name[("Mike", "Onwenu")], 31353)

    def test_the_12_24_lists_men_without_a_record_have_a_picture(self):
        """b82: 12 men of the 53-man lists, 22 of injured reserve and 4 of the practice squads who get a record with the next roster."""
        added = [r for r in self.rows if 31411 <= r["id"] < 31449]
        self.assertEqual([r["id"] for r in added], list(range(31411, 31449)))
        names = {(r["first"], r["last"]) for r in added}
        self.assertLessEqual({("Mazi", "Smith"), ("Nick", "Mullens"), ("Ricky", "Pearsall"), ("Jayden", "Higgins")}, names)

    def test_the_12_31_lists_men_without_a_record_have_a_picture(self):
        """hotfix 81.1: the 21 men of the 53-man lists of 12/31 who get a new record (Daniel Ekuale keeps his own record and picture)."""
        added = [r for r in self.rows if 31449 <= r["id"] < 31500]
        self.assertEqual([r["id"] for r in added], list(range(31449, 31470)))
        names = {(r["first"], r["last"]) for r in added}
        self.assertLessEqual({("Emmanuel", "Henderson"), ("Junior", "Colson"), ("Will", "Putnam"), ("Lake", "McRee")}, names)
        self.assertNotIn(("Daniel", "Ekuale"), names)

    def test_every_source_is_an_official_headshot(self):
        for r in self.rows:
            self.assertIn(r["source_list"], ("roster_2026", "espn"))
            self.assertTrue(r["source_url"].startswith(("https://static.www.nfl.com/", "https://a.espncdn.com/")), r["source_url"])
            self.assertIn(r["review"], ("ok", "ok_flagged"))

    def test_a_wrong_face_record_takes_the_new_picture(self):
        thorson = next(r for r in self.rows if r["last"] == "Thorson")

        class Rec:
            def __init__(self, photo):
                self.values = {"photo_id": photo}

            def get(self, key):
                return {"birth_month": thorson["birth_month"], "birth_day": thorson["birth_day"]}[key]

        class Player:
            pool, offset, first, last = "primary", 0x2000, "Brett", "Thorson"

            def __init__(self):
                self.record = Rec(1488)                           # Darren Bennett's retail portrait

        class Doc:
            players = [Player()]

        plan = rp.plan_assignments(Doc(), {"portraits": [thorson], "wrong_faces": [
            {"first": "Brett", "last": "Thorson", "birth_month": thorson["birth_month"], "birth_day": thorson["birth_day"],
             "photo_id": 1488}]})
        self.assertEqual(plan["writes"], [(0x2000 + rp.PHOTO_FIELD, thorson["id"], "Brett Thorson")])


if __name__ == "__main__":
    unittest.main()
