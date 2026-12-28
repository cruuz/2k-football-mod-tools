"""Job b81-defcredit: defensive credit in simulated games (the award page's revision 2).

The MVP vote was fixed in beta 81; the stat source was not: simulated games credited
linebackers with far too many interceptions and sacks.

EXPERIMENTAL / UNWITNESSED in game. Static checks run everywhere. Install checks need the pinned retail USA XBE. The
native checks need a real memory image of a simulated game at its commit (``B81_DEFCREDIT_SNAPSHOT``, a B81MEM dump taken
by the season harness at a club's postgame merge, and ``B81_DEFCREDIT_SNAPSHOT_XBE``, the executable it ran: the beta 81
integration candidate 841dddeb0 with the vote-only award page). On that image the real credit code runs under Unicorn,
then the real merges:

* failing first: the commit's call at 0x1356F4 leaves every record as the engine wrote it on the vote-only page;
* only the credited-player bytes (+5, +6, +0xD) of the play log change, the club's interceptions and sacks are the same,
  every other stat line is byte for byte the same;
* the box score (the game's own per-game stat, bank 0: tackles 50, half sacks 47, interceptions 23) equals what the
  merge adds to the season line (fields 18, 19, 20) for every player of both clubs; tackles get the two existing
  season-only corrections on top, exactly: the realism owner's tenth (rounded half up, not corners) and the cornerback
  tackle owner's corner bonus;
* over 300 re-seeded draws the credit goes to corners, safeties, linebackers, ends and tackles in the real shares.
"""
from __future__ import annotations

import collections
import hashlib
import os
import re
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_awards as awards  # noqa: E402
from mod_editor.core import nfl2k5_awards_code as runtime  # noqa: E402
from mod_editor.core import nfl2k5_awards_code_b81v1 as runtime_v1  # noqa: E402
from mod_editor.core import nfl2k5_honors as honors  # noqa: E402
from mod_editor.core import nfl2k5_rdata_sites as rdata  # noqa: E402
from mod_editor.core import nfl2k5_xbe_space as space  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402
from tests.mod_editor.test_nfl2k5_honors import _retail  # noqa: E402

SOURCE = ROOT / "tools/nfl2k5_awards/runtime.c"
# the vote-only page every beta 81 integration build before this job carries (frozen: never regenerate)
REVISION_1_PAGE_SHA256 = "b29afa97e8f670c9641c87c5702172724b2763b07160b2d3c9ffb5e8df9c0c81"
# the credit with one rating power per stat (0b23355e1), carried by this job's pilot and panel builds (frozen)
REVISION_2_PAGE_SHA256 = "e0ca37eec143c9f4ab178d62e8dc9739b06b495d13d623aa70e3f0f171439a49"
# its first power per role and stat (3ddb20287), carried by pilot 4's build (frozen)
REVISION_3_PAGE_SHA256 = "c3b7ee841ae31c2ef3608c5b08d7b2904f6f1d6965469404ac240fe165c43bd8"
# game-position shares (14840e10c), carried by the #47h + credit scout panel's build (frozen)
REVISION_4_PAGE_SHA256 = "a1d3eb910fd3b2e084f847411a1ac1914e536d766e169b3e292e053c38618395"
# cross-role INT bonus + rev 5 DPOY weights (5b88e1915), carried by the preview panel (frozen)
REVISION_5_PAGE_SHA256 = "93b49ba307617e700be9fe2d92138df1bcad40265c300fd72cead7ecd0bc51f8"
# within-role top_bonus 25/25/18 + LB tackle power 2 + peer-ratio DPOY/DROY (a07b6f7c9), the rev 6 slot C pilot (frozen)
REVISION_6_PAGE_SHA256 = "1993d9317d70fdc0a1071f0950f68ca4a98b2fa39e2c23aaa1e6a9f98fb1f918"
# rev 6b within-role top_bonus 20/20/20 + rev 6 DPOY weights (4a28a2640), the combined 8x10 panel (frozen)
REVISION_7_PAGE_SHA256 = "28cabdde7f24f0630a036054be824c9be7f22a26e502ac36c10dc8f278be39d1"
# DPOY role weights DE 172 / DT 140 / LB 80 / CB 96 / S 96 (82551e65f), every build of 12/02-12/06 incl. the 9ae8a19c9
# preview (frozen 12/10 after 3b3cb2710 replaced the page without a revision bump and those discs read "foreign")
REVISION_8_PAGE_SHA256 = "53df837ae2c22650b53296be19207784aba03ef61fa3f4cb8ce04ee3af27234a"
PREVIEW_9AE8A19C9_XBE_SHA256 = "88c0e05912db19d2"     # first 16 hex digits of the 12/02 preview's default.xbe
ROLES = ("CB", "S", "LB", "DE", "DT")
SLOT_ROLE = ("DE", "DE", "DT", "DT", "LB", "LB", "LB", "LB", "S", "CB", "CB", "CB", "S", "S")   # lineup slots 15..28
LOG = 0xE53800
LIVE = (0xB30C4C, 0xB321A0)
BOX_ID = {"tackles": 50, "sacks2": 47, "def_int": 23}          # game stat ids the merge reads (table 0x4FC528)
SEASON_FIELD = {"tackles": 18, "sacks2": 19, "def_int": 20}
CONSOLE_STACK_PAGE = 0xD0000000                                   # where the console's stacks live


class StaticTests(unittest.TestCase):
    def test_the_page_holds_the_vote_and_the_credit(self):
        self.assertLessEqual(len(runtime.CODE), awards.CODE_SIZE)
        for entry in ("awards_vote_entry", "awards_vote", "awards_credit_entry", "awards_credit"):
            self.assertIn(entry, runtime.LABELS)
        self.assertEqual(runtime.LABELS["awards_vote_entry"], runtime_v1.LABELS["awards_vote_entry"])

    def test_the_credit_site_calls_the_entry_over_the_merge_call(self):
        rows = {label: (va, before, after) for label, va, before, after in awards.sites()}
        self.assertEqual(list(rows), ["vote", "credit"])
        va, before, after = rows["credit"]
        self.assertEqual((va, before), (0x1356F4, bytes.fromhex("e817fcffff")))          # call 0x135310
        self.assertEqual(0x1356F4 + 5 + struct.unpack_from("<i", before, 1)[0], 0x135310)
        self.assertEqual((after[0], len(after)), (0xE8, 5))
        self.assertEqual(va + 5 + struct.unpack_from("<i", after, 1)[0], awards.labels()["awards_credit_entry"])
        # the entry keeps every register and enters the merge with the caller's return address and argument
        text = (ROOT / "tools/nfl2k5_awards/stubs.S").read_text(encoding="utf-8")
        body = text[text.index("awards_credit_entry:"):]
        self.assertEqual([l.strip() for l in body.splitlines()[1:6]],
                         ["pushad", "call awards_credit", "popad", "push 0x00135310", "ret"])

    def test_the_twin_shares_are_the_native_tables(self):
        text = SOURCE.read_text(encoding="utf-8")
        found = re.search(r"static const u16 share\[4\]\[R_N\] = \{(.*?)\};", text, re.S)
        self.assertIsNotNone(found)
        rows = [tuple(int(x) for x in r.split(",")) for r in re.findall(r"\{([^{}]*)\}", found.group(1))]
        self.assertEqual(rows, [awards.CREDIT_SHARES["int"], awards.CREDIT_SHARES["sacks"],
                                awards.CREDIT_SHARES["tackles"], awards.CREDIT_SHARES_CB])
        for row in rows:
            self.assertAlmostEqual(sum(row), 1000, delta=1)
        # real shares (nflverse 2021-2025, the lane's ref.json): the drawn credit keeps linebackers to their real part
        self.assertLess(awards.CREDIT_SHARES["int"][2], 200)
        self.assertLess(awards.CREDIT_SHARES["sacks"][2], 250)
        self.assertGreater(awards.CREDIT_SHARES["sacks"][3], 450)

    def test_revision_1_is_frozen(self):
        self.assertEqual(hashlib.sha256(awards.code_for(revision=1)).hexdigest(), REVISION_1_PAGE_SHA256)
        self.assertEqual([label for label, *_ in awards.sites(revision=1)], ["vote"])
        self.assertEqual(awards.sites(revision=1)[0], awards.sites()[0])       # the vote site bytes do not move

    def test_revision_2_is_frozen_and_its_sites_are_the_current_ones(self):
        self.assertEqual(hashlib.sha256(awards.code_for(revision=2)).hexdigest(), REVISION_2_PAGE_SHA256)
        self.assertEqual(awards.sites(revision=2), awards.sites())
        self.assertNotEqual(awards.code_for(revision=2), awards.code_for())
        self.assertEqual(awards.CURRENT_REVISION, 9)

    def test_revision_3_is_frozen_and_its_sites_are_the_current_ones(self):
        self.assertEqual(hashlib.sha256(awards.code_for(revision=3)).hexdigest(), REVISION_3_PAGE_SHA256)
        self.assertEqual(awards.sites(revision=3), awards.sites())
        self.assertNotEqual(awards.code_for(revision=3), awards.code_for())
        self.assertEqual(awards.PREVIOUS_REVISIONS, (1, 2, 3, 4, 5, 6, 7, 8))

    def test_revision_4_is_frozen_and_its_sites_are_the_current_ones(self):
        self.assertEqual(hashlib.sha256(awards.code_for(revision=4)).hexdigest(), REVISION_4_PAGE_SHA256)
        self.assertEqual(awards.sites(revision=4), awards.sites())
        self.assertNotEqual(awards.code_for(revision=4), awards.code_for())

    def test_revision_5_is_frozen_and_its_sites_are_the_current_ones(self):
        self.assertEqual(hashlib.sha256(awards.code_for(revision=5)).hexdigest(), REVISION_5_PAGE_SHA256)
        self.assertEqual(awards.sites(revision=5), awards.sites())
        self.assertNotEqual(awards.code_for(revision=5), awards.code_for())

    def test_revision_6_is_frozen_and_its_sites_are_the_current_ones(self):
        self.assertEqual(hashlib.sha256(awards.code_for(revision=6)).hexdigest(), REVISION_6_PAGE_SHA256)
        self.assertEqual(awards.sites(revision=6), awards.sites())
        self.assertNotEqual(awards.code_for(revision=6), awards.code_for())

    def test_revision_7_is_frozen_and_its_sites_are_the_current_ones(self):
        self.assertEqual(hashlib.sha256(awards.code_for(revision=7)).hexdigest(), REVISION_7_PAGE_SHA256)
        self.assertEqual(awards.sites(revision=7), awards.sites())
        self.assertNotEqual(awards.code_for(revision=7), awards.code_for())

    def test_revision_6b_retunes_the_top_bonus_for_g7b_and_the_db_drift(self):
        # Rev 6b lands LB tackles 20 (the 2026 G7b floor) and CB/S INT 20 (the gentler top-back INT concentration
        # that feeds the DB seat-starter good-week drift), preserved unchanged in revision 8.
        self.assertGreaterEqual(awards.CURRENT_REVISION, 7)
        self.assertEqual(awards.CREDIT_TOP_BONUS,
                         {"CB": (20, 0, 0), "S": (20, 0, 0), "LB": (0, 0, 20), "DE": (0, 0, 0), "DT": (0, 0, 0)})
        at_tb = runtime.LABELS["top_bonus"]
        self.assertEqual(runtime.CODE[at_tb:at_tb + 15], bytes(v for r in ROLES for v in awards.CREDIT_TOP_BONUS[r]))
        # the retune keeps the rev 6 LB tackle power 2 (no return to the rev 5 power 8 tackle-leader explosion)
        self.assertEqual(awards.CREDIT_POWERS["LB"], (2, 8, 2))
        # the INT role shares are unchanged (G2): the retune is strictly within-role
        self.assertEqual(awards.CREDIT_SHARES["int"], (402, 382, 157, 39, 20))

    def test_revision_8_retunes_dpoy_role_weights_with_zero_credit_change(self):
        # failing first on rev 7 (4a28a2640): CURRENT_REVISION is 7 and role_weight is DE 175 / DT 130 / LB 80 / CB 88 /
        # S 92. Revision 8 rebalances DPOY role_weight to DE 172 / DT 140 / LB 80 / CB 96 / S 96 with ZERO byte changes
        # anywhere else on the 4 KiB page (identical awards_credit instructions and tables). Revision 8 is frozen since
        # revision 9 (I41a); runtime_v8 carries its labels.
        self.assertIn(8, awards.PREVIOUS_REVISIONS)
        at_rw = awards.labels(revision=8)["role_weight"] - awards.CODE_VA
        p7 = awards.code_for(revision=7)
        p8 = awards.code_for(revision=8)
        diffs = [(i - at_rw, p7[i], p8[i]) for i in range(len(p7)) if p7[i] != p8[i]]
        self.assertEqual(diffs, [(4, 88, 96), (5, 92, 96), (6, 92, 96), (15, 130, 140), (16, 175, 172)])
        self.assertEqual(awards.labels(revision=7), awards.labels(revision=8))

    def test_revision_8_is_frozen_and_its_sites_are_the_current_ones(self):
        # failing first at d916e8a11: 3b3cb2710 regenerated the page as "revision 8", so code_for(revision=8) was the
        # I41a page and the 12/02-12/06 builds' real revision-8 page read foreign
        self.assertEqual(hashlib.sha256(awards.code_for(revision=8)).hexdigest(), REVISION_8_PAGE_SHA256)
        self.assertEqual(awards.sites(revision=8), awards.sites())
        self.assertNotEqual(awards.code_for(revision=8), awards.code_for())

    def test_revision_9_adds_the_oroy_rule_with_the_entries_and_sites_in_place(self):
        # I41a (3b3cb2710): a rookie QB with more interceptions than touchdown passes is no OROY candidate. The vote
        # and credit entries stay at their revision 8 offsets, so the in-place upgrade keeps both site bytes.
        self.assertEqual(awards.CURRENT_REVISION, 9)
        for name in ("awards_vote_entry", "awards_credit_entry"):
            self.assertEqual(awards.labels(revision=8)[name], awards.labels()[name])
        self.assertEqual(awards.sites(revision=8), awards.sites())
        self.assertNotEqual(awards.code_for(revision=8), awards.code_for())
        self.assertIn("oroy_award(", (Path(__file__).resolve().parents[2] / "tools/nfl2k5_awards/runtime.c").read_text())

    def test_the_dpoy_weights_peer_prior_and_top_bonus_are_the_native_tables(self):
        # revision 8: peer-ratio DPOY/DROY weights + peer_prior[5] + strictly within-role top_bonus[R_N][K_N]
        text = SOURCE.read_text(encoding="utf-8")
        found = re.search(r"static const u8 role_weight\[17\] = \{([^}]*)\};", text)
        self.assertEqual(tuple(int(x) for x in found.group(1).split(",")),
                         tuple(awards.ROLE_WEIGHT.get(i, 0) for i in range(17)))
        w = awards.ROLE_WEIGHT
        P = {name: i for i, name in enumerate(("QB", "K", "P", "WR", "CB", "FS", "SS", "HB", "FB", "TE", "OLB", "ILB", "C",
                                               "G", "T", "DT", "DE"))}
        self.assertEqual((w[P["DE"]], w[P["DT"]], w[P["ILB"]], w[P["CB"]], w[P["FS"]]), (172, 140, 80, 96, 96))
        self.assertEqual((w[P["FS"]], w[P["OLB"]]), (w[P["SS"]], w[P["ILB"]]))
        found_pr = re.search(r"static const u16 peer_prior\[5\] = \{([^}]*)\};", text)
        self.assertIsNotNone(found_pr)
        self.assertEqual(tuple(int(x) for x in found_pr.group(1).split(",")),
                         tuple(awards.PEER_PRIOR[g] for g in awards.PEER_GROUPS))
        at_pr = runtime.LABELS["peer_prior"]
        self.assertEqual(struct.unpack_from("<5H", runtime.CODE, at_pr),
                         tuple(awards.PEER_PRIOR[g] for g in awards.PEER_GROUPS))
        found_tb = re.search(r"static const u8 top_bonus\[R_N\]\[K_N\] = \{(.*?)\};", text, re.S)
        self.assertIsNotNone(found_tb)
        tb_rows = [tuple(int(x) for x in r.split(",")) for r in re.findall(r"\{([^{}]*)\}", found_tb.group(1))]
        self.assertEqual(tb_rows, [awards.CREDIT_TOP_BONUS[r] for r in ROLES])
        at_tb = runtime.LABELS["top_bonus"]
        self.assertEqual(runtime.CODE[at_tb:at_tb + 15], bytes(v for r in ROLES for v in awards.CREDIT_TOP_BONUS[r]))
        self.assertEqual(awards.CREDIT_TOP_BONUS,
                         {"CB": (20, 0, 0), "S": (20, 0, 0), "LB": (0, 0, 20), "DE": (0, 0, 0), "DT": (0, 0, 0)})

    def test_the_twin_powers_are_the_native_table(self):
        # revision 6: LB tackle power lowered 8 -> 2 with an 18% within-role top_bonus so widening generated LB rating
        # spreads do not produce 200+ tackle outliers; LB sacks stay 8 > DE 1
        text = SOURCE.read_text(encoding="utf-8")
        found = re.search(r"static const u8 power\[R_N\]\[K_N\] = \{(.*?)\};", text, re.S)
        self.assertIsNotNone(found)
        rows = [tuple(int(x) for x in r.split(",")) for r in re.findall(r"\{([^{}]*)\}", found.group(1))]
        self.assertEqual(rows, [awards.CREDIT_POWERS[r] for r in ROLES])
        at = runtime.LABELS["power"]
        self.assertEqual(runtime.CODE[at:at + 15], bytes(v for r in ROLES for v in awards.CREDIT_POWERS[r]))
        self.assertEqual(awards.CREDIT_POWERS["LB"], (2, 8, 2))
        self.assertGreater(awards.CREDIT_TOP_BONUS["LB"][2], 0)
        self.assertGreater(awards.CREDIT_POWERS["LB"][1], awards.CREDIT_POWERS["DE"][1])

    def test_the_credit_never_compares_pointers_signed(self):
        # console stacks and objects sit at 0xD0xxxxxx; the pool test is an unsigned offset range check
        text = SOURCE.read_text(encoding="utf-8")
        credit = text[text.index("the defensive credit (b81-defcredit)"):]
        self.assertIn("p - lo < LIVE_ROWS * 84", credit)
        self.assertNotRegex(credit, r"\bi32\b")


def _with_revision_1(patched: bytes) -> bytes:
    """The honors install as the beta 81 integration builds before this job carried it: the award page holds revision 1
    (the vote only) and the commit's merge call is retail. Made from a fresh install with the Studio's own primitives (the
    in-place page swap and the site writer), so every digest is the one an install computes."""
    page, _ = space.install_code(patched, awards.OWNER, awards.code_for(revision=1), previous=awards.code_for())
    label, va, retail_bytes, call = [e for e in awards.sites() if e[0] == "credit"][0]
    older, _ = rdata.apply(page, [(label, va, call, retail_bytes)], "test fixture")
    return older


class InstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = _retail()
        if cls.retail is None:   # hosted runners carry no retail executable
            raise unittest.SkipTest("pinned USA XBE required")
        cls.patched, cls.receipt = honors.apply(cls.retail)
        cls.older = _with_revision_1(cls.patched)
        cls.rev2, _ = space.install_code(cls.patched, awards.OWNER, awards.code_for(revision=2),
                                         previous=awards.code_for())
        cls.rev3, _ = space.install_code(cls.patched, awards.OWNER, awards.code_for(revision=3),
                                         previous=awards.code_for())
        cls.rev4, _ = space.install_code(cls.patched, awards.OWNER, awards.code_for(revision=4),
                                         previous=awards.code_for())
        cls.rev5, _ = space.install_code(cls.patched, awards.OWNER, awards.code_for(revision=5),
                                         previous=awards.code_for())
        cls.rev6, _ = space.install_code(cls.patched, awards.OWNER, awards.code_for(revision=6),
                                         previous=awards.code_for())
        cls.rev7, _ = space.install_code(cls.patched, awards.OWNER, awards.code_for(revision=7),
                                         previous=awards.code_for())
        cls.rev8, _ = space.install_code(cls.patched, awards.OWNER, awards.code_for(revision=8),
                                         previous=awards.code_for())

    def test_honors_installs_both_sites_and_the_guards_hold(self):
        self.assertEqual((honors.status(self.patched), awards.status(self.patched)), ("applied", "applied"))
        self.assertEqual(rdata.status(self.patched, awards.sites()), "applied")
        self.assertTrue(awards.read_settings(self.patched)["defensive_credit"])
        self.assertEqual(awards.guard_digests(self.patched), awards.guard_digests(self.retail))

    def test_revision_1_reads_previous_and_is_upgraded_in_place(self):
        self.assertEqual((awards.status(self.older), honors.status(self.older)), ("previous", "previous"))
        self.assertEqual(rdata.status(self.older, [e for e in awards.sites() if e[0] == "credit"]), "retail")
        upgraded, receipt = honors.apply(self.older)
        self.assertEqual((awards.status(upgraded), honors.status(upgraded)), ("applied", "applied"))
        self.assertEqual(receipt["awards"]["upgraded_from"], "revision 1 (vote only)")
        self.assertEqual(upgraded, self.patched)                     # the same bytes as a fresh install
        self.assertEqual(honors.apply(upgraded)[0], upgraded)
        before = [r for r in space.layout(self.older)["allocations"]]
        self.assertEqual(space.layout(upgraded)["allocations"], before)  # nothing moves

    def _upgrade_problems(self, older, upgraded):
        """Project rule 11/30 (route b): an in-place upgrade must leave the page byte for byte a fresh build's page
        at this commit (code_for()), and change no byte outside the award owner's reservations (the page and its two
        sites) but the derived seals: the XBE headers (per-section SHA-1 digests) and the allocator's directory page
        (its code SHA-256). -> list of problems, empty when the upgrade is right."""
        problems = []
        if XbeImage(upgraded).read(awards.CODE_VA, awards.CODE_SIZE) != awards.code_for():
            problems.append("page differs from a fresh build's page")
        image = XbeImage(upgraded)
        owned = [(int(r["start"], 16), int(r["end"], 16)) for r in awards.reservations(older)]   # the same ranges
        headers = struct.unpack_from("<I", upgraded, 0x108)[0]
        directory = range(space.SCALE_DIRECTORY, space.SCALE_DIRECTORY + space.PAGE)
        for i, (a, b) in enumerate(zip(older, upgraded)):
            if a == b or i < headers or i in directory:
                continue
            va = image.va_for_offset(i)
            if va is None or not any(lo <= va < hi for lo, hi in owned):
                problems.append(f"byte {i:#x} outside the award reservations changed")
                break
        if len(older) != len(upgraded):
            problems.append("size changed")
        return problems

    def test_upgrades_give_a_fresh_page_and_touch_only_the_award_bytes(self):
        for older in (self.older, self.rev2, self.rev3, self.rev4, self.rev5, self.rev6, self.rev7, self.rev8):
            upgraded, _ = honors.apply(older)
            self.assertEqual(self._upgrade_problems(older, upgraded), [])
        # failing first: a deliberately wrong page, and a byte changed outside the reservations, are both caught
        upgraded, _ = honors.apply(self.rev2)
        wrong = bytearray(upgraded)
        wrong[XbeImage(upgraded).offset(awards.CODE_VA + 0x800)] ^= 0x01
        self.assertIn("page differs from a fresh build's page", self._upgrade_problems(self.rev2, bytes(wrong)))
        stray = bytearray(upgraded)
        stray[XbeImage(upgraded).offset(0x1356F4 + 0x40)] ^= 0x01
        self.assertTrue(any("outside the award reservations" in p for p in self._upgrade_problems(self.rev2, bytes(stray))))

    def test_revision_2_reads_previous_and_is_upgraded_in_place(self):
        self.assertEqual((awards.status(self.rev2), honors.status(self.rev2)), ("previous", "previous"))
        self.assertEqual(awards.previous_revision(self.rev2), 2)
        self.assertTrue(awards.read_settings(self.rev2)["defensive_credit"])
        self.assertEqual(awards.applied_sites(self.rev2), awards.sites())
        upgraded, receipt = honors.apply(self.rev2)
        self.assertEqual((awards.status(upgraded), honors.status(upgraded)), ("applied", "applied"))
        self.assertEqual(receipt["awards"]["upgraded_from"], "revision 2 (credit, one power per stat)")
        self.assertEqual(upgraded, self.patched)                     # the same bytes as a fresh install
        self.assertEqual(space.layout(upgraded)["allocations"], space.layout(self.rev2)["allocations"])

    def test_revision_3_reads_previous_and_is_upgraded_in_place(self):
        self.assertEqual((awards.status(self.rev3), honors.status(self.rev3)), ("previous", "previous"))
        self.assertEqual(awards.previous_revision(self.rev3), 3)
        self.assertTrue(awards.read_settings(self.rev3)["defensive_credit"])
        upgraded, receipt = honors.apply(self.rev3)
        self.assertEqual(receipt["awards"]["upgraded_from"], "revision 3 (credit, first power per role)")
        self.assertEqual(upgraded, self.patched)                     # the same bytes as a fresh install

    def test_revision_4_reads_previous_and_is_upgraded_in_place(self):
        self.assertEqual((awards.status(self.rev4), honors.status(self.rev4)), ("previous", "previous"))
        self.assertEqual(awards.previous_revision(self.rev4), 4)
        upgraded, receipt = honors.apply(self.rev4)
        self.assertEqual(receipt["awards"]["upgraded_from"], "revision 4 (credit, game-position shares)")
        self.assertEqual(upgraded, self.patched)                     # the same bytes as a fresh install

    def test_revision_5_reads_previous_and_is_upgraded_in_place(self):
        self.assertEqual((awards.status(self.rev5), honors.status(self.rev5)), ("previous", "previous"))
        self.assertEqual(awards.previous_revision(self.rev5), 5)
        self.assertTrue(awards.read_settings(self.rev5)["defensive_credit"])
        upgraded, receipt = honors.apply(self.rev5)
        self.assertEqual(receipt["awards"]["upgraded_from"],
                         "revision 5 (credit, cross-role INT bonus and rev 5 DPOY weights)")
        self.assertEqual(upgraded, self.patched)                     # the same bytes as a fresh install

    def test_revision_6_reads_previous_and_is_upgraded_in_place(self):
        self.assertEqual((awards.status(self.rev6), honors.status(self.rev6)), ("previous", "previous"))
        self.assertEqual(awards.previous_revision(self.rev6), 6)
        self.assertTrue(awards.read_settings(self.rev6)["defensive_credit"])
        upgraded, receipt = honors.apply(self.rev6)
        self.assertEqual(receipt["awards"]["upgraded_from"],
                         "revision 6 (credit, within-role top_bonus 25/25/18, LB tackle power 2, peer-ratio DPOY/DROY)")
        self.assertEqual(upgraded, self.patched)                     # the same bytes as a fresh install

    def test_revision_7_reads_previous_and_is_upgraded_in_place(self):
        self.assertEqual((awards.status(self.rev7), honors.status(self.rev7)), ("previous", "previous"))
        self.assertEqual(awards.previous_revision(self.rev7), 7)
        self.assertTrue(awards.read_settings(self.rev7)["defensive_credit"])
        upgraded, receipt = honors.apply(self.rev7)
        self.assertEqual(receipt["awards"]["upgraded_from"],
                         "revision 7 (credit, rev 6b within-role top_bonus 20/20/20, rev 6 DPOY weights)")
        self.assertEqual(upgraded, self.patched)                     # the same bytes as a fresh install

    def test_revision_8_reads_previous_and_is_upgraded_in_place(self):
        self.assertEqual((awards.status(self.rev8), honors.status(self.rev8)), ("previous", "previous"))
        self.assertEqual(awards.previous_revision(self.rev8), 8)
        self.assertTrue(awards.read_settings(self.rev8)["defensive_credit"])
        upgraded, receipt = honors.apply(self.rev8)
        self.assertEqual(receipt["awards"]["upgraded_from"],
                         "revision 8 (DPOY role weights DE 172 / DT 140 / LB 80 / CB 96 / S 96, before the OROY interception rule)")
        self.assertEqual(upgraded, self.patched)                     # the same bytes as a fresh install

    def test_reapplying_revision_8_is_a_noop(self):
        from mod_editor.core import mod_build
        # failing first: a revision-7 page must read as an EARLIER revision here. On a rev-7-as-current tree it is the
        # current page (reads applied, previous_revision None), so this assertion fails there.
        rev7, _ = space.install_code(self.patched, awards.OWNER, awards.code_for(revision=7),
                                     previous=awards.code_for())
        self.assertEqual(awards.previous_revision(rev7), 7)
        images = [self.patched] + [honors.apply(older)[0] for older in
                                   (self.older, self.rev2, self.rev3, self.rev4, self.rev5, self.rev6, self.rev7,
                                    self.rev8)]
        for img in images:
            self.assertEqual(awards.status(img), "applied")
            again, receipt = awards.install(img)
            self.assertEqual(again, img)                             # re-apply changes no byte
            self.assertTrue(receipt["already_applied"])
            self.assertEqual(receipt["changed_bytes"], 0)
            self.assertEqual(honors.apply(img)[0], img)              # the honors route is a no-op too
            patched, step = mod_build._season_awards_upgrade(img)
            self.assertEqual(patched, img)                           # the Studio in-place route writes nothing
            self.assertIsNone(step)
        # the rev-7 page upgrades to the current page, and re-applying THAT is a no-op
        up, _ = honors.apply(rev7)
        self.assertEqual(up, self.patched)
        self.assertEqual(awards.install(up)[0], up)

    def test_the_history_owner_reads_applied_beside_a_revision_2_page(self):
        from mod_editor.core import nfl2k5_franchise_footer as footer
        from mod_editor.core import nfl2k5_history as history
        base, _ = footer.apply(self.patched, static_body=True)
        both = history.apply(base)[0]
        older, _ = space.install_code(both, awards.OWNER, awards.code_for(revision=2), previous=awards.code_for())
        self.assertEqual((history.status(older), awards.status(older), honors.status(older)),
                         ("applied", "previous", "previous"))
        upgraded, _ = honors.apply(older)
        self.assertEqual(upgraded, both)
        self.assertEqual(history.status(upgraded), "applied")

    def test_the_history_owner_still_reads_applied_beside_the_credit(self):
        # the history owner's "simulated commit tail" pin (0x1356F3, 17 bytes) spans the credit's call
        from mod_editor.core import nfl2k5_franchise_footer as footer
        from mod_editor.core import nfl2k5_history as history
        base, _ = footer.apply(self.patched, static_body=True)
        both = history.apply(base)[0]
        self.assertEqual((history.status(both), awards.status(both), honors.status(both)), ("applied", "applied", "applied"))
        self.assertEqual(XbeImage(both).read(0x1356F4, 5), awards.sites()[1][3])
        self.assertEqual(XbeImage(both).read(0x1356FF, 1), b"\xe9")            # its own simulated-commit site
        self.assertEqual(history.guard_digests(both), history.guard_digests(self.retail))

    def test_a_foreign_credit_site_is_refused(self):
        buf = bytearray(self.patched)
        off = 0x1356F4 - 0x10000
        buf[off + 1] ^= 0xFF
        self.assertEqual(awards.status(bytes(buf)), "foreign")


def _snapshot():
    path, xbe = os.environ.get("B81_DEFCREDIT_SNAPSHOT"), os.environ.get("B81_DEFCREDIT_SNAPSHOT_XBE")
    if not path or not xbe or not Path(path).is_file() or not Path(xbe).is_file():
        raise unittest.SkipTest("B81_DEFCREDIT_SNAPSHOT / B81_DEFCREDIT_SNAPSHOT_XBE (a simulated game at its commit) not set")
    return Path(path), Path(xbe).read_bytes()


class SnapshotMachine:
    """The executable mapped under Unicorn with a simulated game's memory at its first club merge (0x134DD0)."""

    def __init__(self, path, payload, page: bytes | None, credit_site: bytes | None):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        from tools import franchise_invariants as fi
        self.m = m = Machine(payload, trace_writes=False)
        for lo, data in fi.load_memory(path).regions:
            if lo < 0x3000000:
                m.uc.mem_write(lo, data)
        if page is not None:
            m.uc.mem_write(awards.CODE_VA, page)
        if credit_site is not None:
            m.uc.mem_write(awards.CREDIT_SITE, credit_site)
        self.stub = m.STOP + 0x100                       # inside the fixture's executable return page
        m.uc.mem_write(self.stub, bytes.fromhex("6a00e8") + struct.pack("<i", 0xCB240 - (self.stub + 7))
                       + bytes.fromhex("d91d00500003c3"))     # push 0; call 0xCB240; fstp dword [0x3005000]; ret
        m.uc.ctl_flush_tb()
        self.saved = [(lo, bytes(m.uc.mem_read(lo, hi - lo + 1))) for lo, hi, _p in m.uc.mem_regions()]
        root = m.get(0xB72918)
        self.team_base = m.get(root + 0x1C)

    def restore(self):
        for lo, data in self.saved:
            self.m.uc.mem_write(lo, data)
        self.m.uc.ctl_flush_tb()

    def records(self):
        n = self.m.get(LOG + 4)
        return [bytes(self.m.uc.mem_read(LOG + 0x74 + 20 * i, 20)) for i in range(n)]

    def row(self, index):
        return LIVE[index & 1] + 84 * ((index - 2) >> 1)

    def game_stat(self, live, stat):
        self.m.call(self.stub, ecx=live, edx=stat, budget=50_000_000)
        return struct.unpack("<f", self.m.uc.mem_read(0x3005000, 4))[0]

    def rating(self, live, category):
        """The derived rating the credit weighs by: 0x246A80 (ecx live row, edx 1, [esp] category)."""
        m, stub = self.m, self.m.STOP + 0x140
        m.uc.mem_write(stub, bytes([0x6A, category, 0xE8]) + struct.pack("<i", 0x246A80 - (stub + 7))
                       + bytes.fromhex("d91d04500003c3"))      # push category; call 0x246A80; fstp dword [0x3005004]; ret
        m.uc.ctl_flush_tb()
        m.call(stub, ecx=live, edx=1, budget=50_000_000)
        return struct.unpack("<f", m.uc.mem_read(0x3005004, 4))[0]

    def season(self, player, field):
        m = self.m
        old = m.get(0xBD7F98)
        m.put(0xBD7F98, 0)
        value = m.call(0x14EE40, ecx=player, edx=field, budget=5_000_000) & 0xFFFF
        m.put(0xBD7F98, old)
        return value

    def clubs(self):
        """(club, side) of the game: the two clubs whose rosters hold the two sides' live rows (by signature)."""
        m, found = self.m, {}
        sigs = {bytes(m.uc.mem_read(self.row(i) + 0x10, 8)): i & 1 for i in range(2, 132)}
        for club in range(32):
            base = self.team_base + 500 * club
            players = [m.get(base + 4 * s) for s in range(m.uc.mem_read(base + 0x11C, 1)[0])]
            sides = collections.Counter(sigs.get(bytes(m.uc.mem_read(p + 0x10, 8))) for p in players if p)
            for side in (0, 1):
                if sides[side] >= 30:
                    found[side] = club
        return found[0], found[1]

    def merge_both(self):
        """Run the two clubs' merges; -> {roster player: (club, position, live row, {field: season delta})}."""
        m, out = self.m, {}
        sigrow = {bytes(m.uc.mem_read(self.row(i) + 0x10, 8)): self.row(i) for i in range(2, 132)}
        for side, club in enumerate(self.clubs()):
            base = self.team_base + 500 * club
            players = [p for p in (m.get(base + 4 * s) for s in range(m.uc.mem_read(base + 0x11C, 1)[0])) if p]
            before = {p: {f: self.season(p, f) for f in SEASON_FIELD.values()} for p in players}
            boxes = {p: {k: self.game_stat(sigrow[bytes(m.uc.mem_read(p + 0x10, 8))], i) for k, i in BOX_ID.items()}
                     for p in players if bytes(m.uc.mem_read(p + 0x10, 8)) in sigrow}
            m.call(0x134DD0, eax=base, ecx=club, args=(side, 0), budget=2_000_000_000)
            for p in players:
                out[p] = (club, m.uc.mem_read(p + 0x35, 1)[0], boxes.get(p),
                          {k: self.season(p, f) - before[p][f] for k, f in SEASON_FIELD.items()})
        return out

    def pool_roles(self):
        """{play-log byte: role} of both sides' defensive lineup slots 15..28 (the credit's pool)."""
        m, roles = self.m, {}
        for obj in (m.get(0xA9719C), m.get(0xA971A0)):
            for s in range(15, 29):
                p = m.get(obj + 8 + 4 * s)
                for side, lo in enumerate(LIVE):
                    if p and 0 <= p - lo < 65 * 84 and (p - lo) % 84 == 0:
                        roles[2 + 2 * ((p - lo) // 84) + side] = SLOT_ROLE[s - 15]
        return roles


def _credits(records):
    """[(kind, play-log byte)] of the defensive credits the walkers count: interceptions, sacks (and the second man),
    solo tackles."""
    out = []
    for r in records:
        t = r[0] & 15
        if t == 4 and r[13] >= 2:
            out.append(("int", r[13]))
        elif t == 6 and r[13] >= 2:
            out.append(("sacks", r[13]))
            if r[6] >= 2:
                out.append(("sacks", r[6]))
        elif t in (1, 2) and r[5] >= 2 and r[13] >= 2 and (r[5] & 1) != (r[13] & 1):
            out.append(("tackles", r[5]))
    return out


class PreviewDiscTests(unittest.TestCase):
    """The 12/02 preview 9ae8a19c9 (default.xbe 88c0e059) carries the revision 8 page. Its default.xbe when
    NFL2K5_B81_PREVIEW_9AE8A19C9_XBE names one, else read from the preview disc B81/env.sh names
    (NFL2K5_B81_PREVIEW_DISC), as test_b81_sim_int_tail does. Failing first at d916e8a11: the page read "foreign"
    (3b3cb2710 replaced the generated page without a revision bump) and honors.apply refused "foreign awards owner"."""

    @classmethod
    def setUpClass(cls):
        path = os.environ.get("NFL2K5_B81_PREVIEW_9AE8A19C9_XBE")
        if path and Path(path).is_file():
            cls.payload = Path(path).read_bytes()
        else:
            disc = os.environ.get("NFL2K5_B81_PREVIEW_DISC")
            if not disc or not Path(disc).is_file():
                raise unittest.SkipTest("neither NFL2K5_B81_PREVIEW_9AE8A19C9_XBE nor NFL2K5_B81_PREVIEW_DISC is loaded "
                                        "(the 9ae8a19c9 preview, default.xbe 88c0e059)")
            from mod_editor.core import mod_build
            cls.payload = mod_build._xbe_bytes(Path(disc))

    def test_the_preview_page_is_revision_8_and_upgrades_in_place(self):
        self.assertEqual(hashlib.sha256(self.payload).hexdigest()[:16], PREVIEW_9AE8A19C9_XBE_SHA256)
        page = XbeImage(self.payload).read(awards.CODE_VA, awards.CODE_SIZE)
        self.assertEqual(hashlib.sha256(page).hexdigest(), REVISION_8_PAGE_SHA256)
        self.assertEqual((awards.status(self.payload), awards.previous_revision(self.payload)), ("previous", 8))
        self.assertEqual(honors.status(self.payload), "previous")
        upgraded, receipt = honors.apply(self.payload)
        self.assertEqual(receipt["awards"]["upgraded_from"],
                         "revision 8 (DPOY role weights DE 172 / DT 140 / LB 80 / CB 96 / S 96, before the OROY interception rule)")
        self.assertEqual((awards.status(upgraded), honors.status(upgraded)), ("applied", "applied"))
        self.assertEqual(XbeImage(upgraded).read(awards.CODE_VA, awards.CODE_SIZE), awards.code_for())
        self.assertEqual(rdata.status(upgraded, awards.sites()), "applied")
        self.assertEqual(honors.apply(upgraded)[0], upgraded)        # a second pass writes nothing


class NativeSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path, payload = _snapshot()
        if awards.status(payload) != "previous":
            raise unittest.SkipTest("the snapshot executable must carry the vote-only award page")
        cls.payload = payload
        cls.upgraded = honors.apply(payload)[0]
        site = awards.sites()[1][3]
        cls.old = SnapshotMachine(path, payload, None, None)
        cls.new = SnapshotMachine(path, payload, awards.code_for(), site)

    def _commit_call(self, machine, stack=None):
        """Execute the simulator commit's call at 0x1356F4 up to the merge's first instruction (0x135310)."""
        m = machine.m
        stack = m.STACK if stack is None else stack
        m.reg("ESP", stack)
        m.uc.mem_write(stack, struct.pack("<II", 0x1356F9, 0))
        m.reg("EIP", 0x1356F4)
        m.uc.emu_start(0x1356F4, 0x135310, count=400_000_000)
        self.assertEqual(m.reg("EIP"), 0x135310)
        self.assertEqual(m.get(m.reg("ESP")), 0x1356F9)        # the merge returns to the commit

    def test_the_upgraded_executable_carries_this_page_and_site(self):
        image = XbeImage(self.upgraded)
        self.assertEqual(image.read(awards.CODE_VA, awards.CODE_SIZE), awards.code_for())
        self.assertEqual(image.read(awards.CREDIT_SITE, 5), awards.sites()[1][3])

    def test_failing_first_the_vote_only_commit_leaves_the_engine_credit(self):
        for machine, changes in ((self.old, False), (self.new, True)):
            machine.restore()
            before = machine.records()
            self._commit_call(machine)
            self.assertEqual(machine.records() != before, changes)

    def test_only_the_credited_bytes_change_and_club_totals_hold(self):
        self.new.restore()
        before = self.new.records()
        self._commit_call(self.new)
        after = self.new.records()
        for a, b in zip(before, after):
            self.assertEqual([i for i in range(20) if a[i] != b[i] and i not in (5, 6, 13)], [])
        count = lambda recs: collections.Counter((k, side & 1) for k, side in _credits(recs) if k != "tackles")
        self.assertEqual(count(before), count(after))           # interceptions and sacks per club
        tackles = lambda recs: collections.Counter(b & 1 for k, b in _credits(recs) if k == "tackles")
        self.assertEqual(tackles(before), tackles(after))       # solo tackles per club (records)
        roles = self.new.pool_roles()
        self.assertTrue(all(b in roles for k, b in _credits(after) if (k, b) not in _credits(before)))

    def _pool_native(self, machine, side, cb, revision=awards.CURRENT_REVISION):
        """build_pool on the snapshot under Unicorn (local call: EAX side, EDX the pool, ECX the corner owner's flag):
        [(play-log byte, role, (INT, sack, tackle weight))] in pool order."""
        m, buf = machine.m, 0x3006000
        machine.restore()
        m.uc.mem_write(buf, bytes(4 + 16 * 14))
        m.call(awards.labels(revision=revision)["build_pool"], eax=side, edx=buf, ecx=cb, budget=50_000_000)
        return [(m.uc.mem_read(buf + 4 + 16 * i, 1)[0], m.uc.mem_read(buf + 5 + 16 * i, 1)[0],
                 struct.unpack("<3f", m.uc.mem_read(buf + 8 + 16 * i, 12))) for i in range(m.get(buf))]

    def _pool_model(self, machine, side, cb):
        """The C of build_pool on plain data with the owner's twin tables (CREDIT_SHARES, CREDIT_SHARES_CB, CREDIT_POWERS,
        CREDIT_TOP_BONUS): the lineup slots 15..28 credited with the game, role by the slot, rating ** power normalized
        within each role, mixed with top_bonus[role][stat] for that role's top-rated man, then scaled by role share over
        the roles present."""
        m = machine.m
        machine.restore()
        lo = LIVE[side]
        obj = next(o for o in (m.get(0xA9719C), m.get(0xA971A0)) if o and 0 <= m.get(o + 8 + 4 * 19) - lo < 65 * 84)
        rows = []
        for s in range(15, 29):
            p = m.get(obj + 8 + 4 * s)
            if not p or not 0 <= p - lo < 65 * 84 or machine.game_stat(p, 99) < 0.5:
                continue
            role = ROLES.index(SLOT_ROLE[s - 15])
            w = [max(machine.rating(p, cat), 0.05) ** awards.CREDIT_POWERS[ROLES[role]][k]
                 for k, cat in enumerate((9, 4, 11))]
            rows.append((2 + 2 * ((p - lo) // 84) + side, role, w))
        present = {r for _i, r, _w in rows}
        top = {}
        for k in range(3):
            for r in present:
                members = [i for i, (_b, rr, _w) in enumerate(rows) if rr == r]
                top[(k, r)] = max(members, key=lambda i: rows[i][2][k])     # first of the highest, like the C's ">"
        tables = (awards.CREDIT_SHARES["int"], awards.CREDIT_SHARES["sacks"],
                  awards.CREDIT_SHARES_CB if cb else awards.CREDIT_SHARES["tackles"])
        out = []
        for i, (b, role, w) in enumerate(rows):
            ww = []
            for k in range(3):
                row = tables[k]
                v = w[k] / sum(x[2][k] for x in rows if x[1] == role)
                tb = awards.CREDIT_TOP_BONUS[ROLES[role]][k]
                if tb:
                    bonus = tb * 0.01
                    v = v * (1.0 - bonus) + (bonus if i == top[(k, role)] else 0.0)
                ww.append(row[role] / sum(row[r] for r in present) * v)
            out.append((b, role, tuple(ww)))
        return out

    def test_every_pool_weight_is_the_twin_model_of_the_c(self):
        # Every man's three weights match the Python model to 1e-6 on both sides, with and without the corner bonus, and
        # each present role's total weight equals its exact share table proportion (strictly invariant within-role bonus).
        for side in (0, 1):
            for cb in (0, 1):
                native, model = self._pool_native(self.new, side, cb), self._pool_model(self.new, side, cb)
                self.assertEqual([(b, r) for b, r, _w in native], [(b, r) for b, r, _w in model], (side, cb))
                self.assertGreaterEqual(len(native), 10)
                for (b, _r, wn), (_b, _r2, wm) in zip(native, model):
                    for k in range(3):
                        self.assertAlmostEqual(wn[k], wm[k], delta=1e-6, msg=(side, cb, b, k))
                present = {r for _b, r, _w in native}
                tables = (awards.CREDIT_SHARES["int"], awards.CREDIT_SHARES["sacks"],
                          awards.CREDIT_SHARES_CB if cb else awards.CREDIT_SHARES["tackles"])
                for k, row in enumerate(tables):
                    denom = sum(row[r] for r in present)
                    for r in present:
                        role_sum = sum(wn[k] for _b, rr, wn in native if rr == r)
                        self.assertAlmostEqual(role_sum, row[r] / denom, delta=1e-6, msg=(side, cb, k, ROLES[r]))
        # failing first: the revision 5 page (cross-role 15% INT bonus and LB tackle power 8) misses both INT and LB
        # tackle weights against revision 6's model
        path, payload = _snapshot()
        older = SnapshotMachine(path, payload, awards.code_for(revision=5), awards.sites()[1][3])
        native, model = self._pool_native(older, 0, 1, revision=5), self._pool_model(self.new, 0, 1)
        self.assertEqual([(b, r) for b, r, _w in native], [(b, r) for b, r, _w in model])
        self.assertGreater(max(abs(wn[0] - wm[0]) for (_b, _r, wn), (_b2, _r2, wm) in zip(native, model)), 1e-3)
        lb_tkl_diff = max(abs(wn[2] - wm[2]) for (_b, r, wn), (_b2, _r2, wm) in zip(native, model) if ROLES[r] == "LB")
        self.assertGreater(lb_tkl_diff, 1e-2)

    def test_on_a_console_stack_at_0xd0_the_credit_is_the_same(self):
        # the console and xemu put the stack at 0xD00xxxxx (negative as a signed 32-bit value) where this harness uses
        # 0x3008000; the credit compares pointers (the pool's live-row range test), so the commit's call runs on such a
        # stack too and must leave exactly the records it leaves on the harness stack
        m = self.new.m
        if not any(lo <= CONSOLE_STACK_PAGE <= hi for lo, hi, _p in m.uc.mem_regions()):
            m.uc.mem_map(CONSOLE_STACK_PAGE, 0x10000)
        runs = []
        for stack in (m.STACK, CONSOLE_STACK_PAGE + 0xF000):
            self.new.restore()
            before = self.new.records()
            self._commit_call(self.new, stack)
            runs.append(self.new.records())
        self.assertNotEqual(runs[0], before)
        self.assertEqual(runs[1], runs[0])

    def test_box_score_equals_the_season_line_and_nothing_else_moves(self):
        self.old.restore()
        control = self.old.merge_both()
        self.new.restore()
        self._commit_call(self.new)
        candidate = self.new.merge_both()
        cb_bonus = XbeImage(self.payload).read(0x1334C3, 1) != b"\x8b"
        # the realism owner's season tackle bonus, up to beta 81 (b82: 0, revision "current")
        from mod_editor.core import nfl2k5_sim_realism as sim
        realism = XbeImage(self.payload).read(0x1334D3, 1) != b"\x8d" and sim.revision(self.payload) != "current"
        checked = 0
        for p, (club, pos, box, season) in candidate.items():
            if box is None:
                continue
            for k in SEASON_FIELD:
                boxed = int(box[k] + 0.5)                     # the merge rounds the game value half up (0x133400)
                if k == "tackles" and pos == 4 and cb_bonus:
                    self.assertGreaterEqual(season[k], boxed, (hex(p), k))     # + the corner owner's season bonus
                elif k == "tackles" and realism:
                    # + the realism owner's season-only correction: a tenth of the game's tackles, rounded half up
                    self.assertEqual(season[k], boxed + (boxed * 10 + 50) // 100, (hex(p), k))
                else:
                    self.assertEqual(season[k], boxed, (hex(p), k))
                checked += 1
        self.assertGreater(checked, 150)
        totals = lambda run, k: collections.Counter(c for c, _pos, _b, s in run.values() for _ in range(s[k]))
        self.assertEqual(totals(candidate, "def_int"), totals(control, "def_int"))
        self.assertEqual(totals(candidate, "sacks2"), totals(control, "sacks2"))

    def test_the_draws_follow_the_real_role_shares(self):
        machine, m = self.new, self.new.m
        machine.restore()
        roles = machine.pool_roles()
        cb_bonus = XbeImage(self.payload).read(0x1334C3, 1) != b"\x8b"
        drawn = collections.defaultdict(collections.Counter)
        runs = 300
        for week in range(runs):
            machine.restore()
            m.put(0xE576B4, week)                               # the week word seeds the private generator
            m.call(awards.labels()["awards_credit"], budget=300_000_000)
            for k, b in _credits(machine.records()):
                drawn[k][roles.get(b, "other")] += 1
        expect = {"int": awards.CREDIT_SHARES["int"], "sacks": awards.CREDIT_SHARES["sacks"],
                  "tackles": awards.CREDIT_SHARES_CB if cb_bonus else awards.CREDIT_SHARES["tackles"]}
        for k, table in expect.items():
            n = sum(drawn[k].values())
            if n < 200:
                continue
            self.assertEqual(drawn[k]["other"], 0, k)
            for role, share in zip(ROLES, table):
                got = drawn[k][role] / n
                want = share / 1000
                tol = max(0.02, 4 * (want * (1 - want) / n) ** 0.5)
                self.assertAlmostEqual(got, want, delta=tol, msg=f"{k} {role} {dict(drawn[k])}")
        self.assertLess(drawn["sacks"]["LB"] / max(1, sum(drawn["sacks"].values())), 0.25)


    def _within_role_deviations(self, machine, runs=300, revision=awards.CURRENT_REVISION):
        """[(stat, side, role, worst |drawn share - within-role model share|, tolerance)] over re-seeded draws: solo
        tacklers (+5 of a run or catch) and sackers (+0xD of a sack), each man's draws within his role against the rev 6
        within-role model (rating ** CREDIT_POWERS[role] mixed with CREDIT_TOP_BONUS[role]), for lineup slots 15..28."""
        m = machine.m
        machine.restore()
        roles = machine.pool_roles()
        column, category = {"sacks": 1, "tackles": 2}, {"sacks": 4, "tackles": 11}
        weight = {}
        for b, role in roles.items():
            live = machine.row(b)
            if machine.game_stat(live, 99) < 0.5:
                continue
            for k in column:
                x = max(machine.rating(live, category[k]), 0.05)
                weight[(k, b)] = x ** awards.CREDIT_POWERS[role][column[k]]
        drawn = collections.Counter()
        for week in range(runs):
            machine.restore()
            m.put(0xE576B4, week)
            m.call(awards.labels(revision=revision)["awards_credit"], budget=300_000_000)
            for r in machine.records():
                t = r[0] & 15
                if t == 6 and r[13] >= 2:
                    drawn[("sacks", r[13])] += 1
                elif t in (1, 2) and r[5] >= 2 and r[13] >= 2 and (r[5] & 1) != (r[13] & 1):
                    drawn[("tackles", r[5])] += 1
        out = []
        for k in column:
            for side in (0, 1):
                for role in ROLES:
                    men = [b for b, rl in roles.items() if rl == role and b & 1 == side and (k, b) in weight]
                    n = sum(drawn[(k, b)] for b in men)
                    if len(men) < 2 or n < 150:
                        continue
                    total = sum(weight[(k, b)] for b in men)
                    top_b = max(men, key=lambda b: weight[(k, b)])
                    bonus = awards.CREDIT_TOP_BONUS[role][column[k]] * 0.01
                    worst, tol = 0.0, 0.0
                    for b in men:
                        want = weight[(k, b)] / total
                        if bonus:
                            want = want * (1.0 - bonus) + (bonus if b == top_b else 0.0)
                        got = drawn[(k, b)] / n
                        if abs(got - want) > worst:
                            worst, tol = abs(got - want), max(0.03, 4 * (want * (1 - want) / n) ** 0.5)
                    out.append((k, side, role, round(worst, 4), round(tol, 4)))
        return out

    def test_within_a_role_the_draws_follow_rating_to_the_role_power(self):
        rows = self._within_role_deviations(self.new)
        self.assertGreaterEqual(len({(k, role) for k, _s, role, _w, _t in rows}), 4, rows)
        for k, side, role, worst, tol in rows:
            self.assertLessEqual(worst, tol, (k, side, role, rows))
        # failing first: the revision 2 page (one power per stat) misses the same check somewhere
        path, payload = _snapshot()
        older = SnapshotMachine(path, payload, awards.code_for(revision=2), awards.sites()[1][3])
        self.assertTrue(any(worst > tol for *_k, worst, tol in self._within_role_deviations(older, revision=2)))


# ---- AW8: the pass rush owner's view of simulated sacks ---------------------------------------------------------------
class PassRushReadTests(unittest.TestCase):
    """LATER_TRIAGE AW8 said the pass rush owner (nfl2k5_pass_rush_stats, commit hook 0x134E1F) reads the same null counter
    as design R1 (probed at 0x134DF1, before the club's player merges). At 0x134E1F the merges have run: each credited
    man's stats object links the walked slot ([s+0x24] nonzero, [s+0x28] -> slot, half sacks at +4), so the owner's read
    equals the game's own per-game value (game stat 47) for every man, the re-credited ones included."""

    def test_after_the_merges_each_mans_sack_counter_is_linked_and_right(self):
        path, payload = _snapshot()
        machine = SnapshotMachine(path, payload, awards.code_for(), awards.sites()[1][3])
        m = machine.m
        m.call(awards.labels()["awards_credit"], budget=300_000_000)
        half = collections.Counter()
        for r in machine.records():
            if (r[0] & 15) == 6 and r[13] >= 2:
                half[r[13]] += 1 if r[6] >= 2 else 2
                if r[6] >= 2:
                    half[r[6]] += 1
        self.assertTrue(half)
        clubs = machine.clubs()
        for side, club in enumerate(clubs):
            base = machine.team_base + 500 * club
            m.reg("ESP", m.STACK)
            m.uc.mem_write(m.STACK, struct.pack("<III", m.STOP, side, 0))
            m.reg("EAX", base)
            m.reg("ECX", club)
            m.uc.emu_start(0x134DD0, 0x134E1F, count=2_000_000_000)   # up to the pass rush owner's commit hook
            self.assertEqual(m.reg("EIP"), 0x134E1F)
            for index, value in half.items():
                if index & 1 != side:
                    continue
                st = m.get(m.get(machine.row(index) + 0x30))
                slot = m.get(st + 0x28)
                self.assertGreater(struct.unpack("<f", m.uc.mem_read(st + 0x24, 4))[0], 0.0)
                self.assertNotEqual(slot, 0, index)
                self.assertEqual(m.uc.mem_read(slot + 4, 1)[0], value, index)      # what game_half_sacks reads


if __name__ == "__main__":
    unittest.main()
