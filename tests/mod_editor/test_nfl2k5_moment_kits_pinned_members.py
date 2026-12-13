"""b81 kits-1210: the Anniversary moment kits' card members read back against their pins (Gemini 12/10 review, item 1).

Integrator round 3 (a94518f3e) let the build's read-back after the intro passes accept the card members the stage wrote
(its receipt's ``member_rows``), because stream-art I29 (washington_alt_logos) repaints Washington's styles 1..9 after the
stage, and style 2 is the donor of the historic style-10 kit K3 (logo_29_10, mini_h29_10, ... rename *_29_2 cards). Two
gaps were left, with no test for either:

* ``image_status`` fell back to the shipped pins for the PACKAGES only, never for the card MEMBERS, so a read without a
  receipt (``image-status`` on a finished disc, a receipt from before member rows) compared K3's cards with a fresh
  rename of the repainted donors and read 'foreign';
* ``_apply_to_image`` on a copy that already carries the kits (a finished SOFTDRINK disc as a build's source) returned
  ``{"state": "applied", "written": 0}`` with no rows, so that build's read-back had neither, I29 repainted the donors
  in the same build and the build stopped: "the Anniversary moment kits did not survive the intro video pass".

The disc here is synthetic (an in-memory world standing in for the archive, the aggregates and the composition): the
behaviour under test is which bytes the status accepts, not the art. Real data: the pins' member names are exactly the
shipped document's new card members.
"""
import hashlib
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_historic_styles as hs  # noqa: E402
from mod_editor.core import nfl2k5_moment_kits as mk  # noqa: E402
from mod_editor.core import nfl2k5_music_archive as archive  # noqa: E402


def sha(data):
    return hashlib.sha256(data).hexdigest()


DOC = mk.document()
K3 = next(k for k in DOC["kits"] if k["id"] == "K3")
K3_CARDS = mk.card_sources(K3)                 # {new *_29_10 member: (aggregate, Washington *_29_2 donor card)}
NEW_PACKAGES = sorted(mk.package_name(k["code"], l, k["style"]) for k in DOC["kits"] for l in "HA")


class World:
    """A disc copy, as the moment kits stage reads it: donor kits, card aggregates, new packages, the moment sides."""

    def __init__(self):
        self.donors = {s: b"donor kit " + s.encode() for s in mk.donors(DOC)}
        self.cards = {}
        for kit in DOC["kits"]:
            for _new, (aggregate, old) in mk.card_sources(kit).items():
                self.cards.setdefault(aggregate, {})[old] = b"retail card " + old.encode()
        self.packages = {}
        self.installed = False
        self.pins = None

    # --- the composition (stands in for mk.expected: new kits from the donors, new cards renamed from donor cards)
    def expected(self, doc, inputs):
        donors = hashlib.sha256(b"".join(v for _k, v in sorted(self.donors.items()))).digest()
        packages = {n: b"new kit " + n.encode() + donors for n in NEW_PACKAGES}
        members = {}
        for kit in doc["kits"]:
            for new, (aggregate, old) in mk.card_sources(kit).items():
                members.setdefault(aggregate, {})[new] = b"renamed " + new.encode() + b" | " + self.cards[aggregate][old]
        return packages, members, {}, inputs["situ"]

    def install(self):
        """The stage on a retail copy; the pins are what it composed from these (the shipped) donors."""
        packages, members, _files, _situ = self.expected(DOC, self.inputs())
        self.packages.update(packages)
        for aggregate, wanted in members.items():
            self.cards[aggregate].update(wanted)
        self.installed = True
        self.pins = dict(packages={n: sha(d) for n, d in packages.items()},
                         members={a: {n: sha(d) for n, d in w.items()} for a, w in members.items()})

    # --- later passes of a build
    def repaint_washington_donor_cards(self):
        """stream-art I29 (keep_washington_redskins off): the Commanders mark on Washington's styles 1..9."""
        for _new, (aggregate, old) in K3_CARDS.items():
            self.cards[aggregate][old] = b"Commanders card " + old.encode()

    def repaint_donor_kits(self):
        """the team-coloured sleeves (and b779-vk2's sideline pass): every donor kit's bytes change."""
        self.donors = {s: d + b" sleeves" for s, d in self.donors.items()}

    # --- reads
    def situ_fields(self, _situ):
        fields = {(row, side): (0, 0) for row in range(1, mk.MOMENT_ROWS + 1) for side in ("home", "away")}
        for s in DOC["selections"]:
            fields[(s["row"], s["side"])] = (s["style"] if self.installed else s["before"], 0)
        return fields

    def inputs(self):
        return dict(packages=dict(self.donors), files={}, retail=None, report=[], unchanged=[], kept=[],
                    dropped_defaults=[], skipped={}, allow_skip=True, situ=b"situ", main=b"rost",
                    members={a: (dict(cards), None) for a, cards in self.cards.items()},
                    new_present={n: n in self.packages for n in NEW_PACKAGES})

    def target(self):
        world = self

        class Target:
            def has(self, name):
                return name in world.packages

            def get(self, name=None, *, identity=None):
                return b"situ" if identity == hs.SITU_OUTER_ID else world.packages.get(name)
        return Target()

    def patches(self):
        class Disc:
            def __init__(self, *_a, **_k):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False
        return [mock.patch.object(archive, "Disc", Disc),
                mock.patch.object(hs, "Target", lambda _disc: self.target()),
                mock.patch.object(hs, "parse_record", lambda record: (None, None, [hs.member_hash(n) for n in record])),
                mock.patch.object(hs, "member_slot", lambda record, _cdf, name: record[name]),
                mock.patch.object(mk, "read_inputs", lambda *_a, **_k: self.inputs()),
                mock.patch.object(mk, "expected", self.expected),
                mock.patch.object(mk, "_situ_fields", self.situ_fields),
                mock.patch.object(mk, "pins", lambda: self.pins)]


def after_intro_read_back(receipt_steps, path):
    """mod_build's moments_after_intro read-back (mod_build.py, b779-int1 + integrator round 3), as it is written there."""
    installed = {row["file"]: row["sha256"] for step in receipt_steps if step.get("step") == "moment_kits"
                 for row in step.get("kits", ())}
    installed_members = {f'{row["aggregate"]}/{row["name"]}': row["sha256"] for step in receipt_steps
                         if step.get("step") == "moment_kits" for row in step.get("member_rows", ())}
    return mk.image_status(path, retail=lambda: "retail.iso", installed=installed or None,
                           installed_members=installed_members or None)


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.world = World()
        self.world.install()
        for p in self.world.patches():
            p.start()
            self.addCleanup(p.stop)
        self.path = Path("/nonexistent/finished.xiso.iso")

    def state(self, **pinned):
        return mk.state_of(DOC, self.world.inputs(), self.world.target(), **pinned)

    def receipt_members(self):
        return {f"{a}/{n}": h for a, rows in self.world.pins["members"].items() for n, h in rows.items()}

    def test_the_installed_copy_reads_applied(self):
        self.assertEqual(self.state(), "applied")
        self.assertEqual(mk.image_status(self.path), "applied")

    def test_state_of_after_a_donor_card_repaint_needs_the_written_members(self):
        self.world.repaint_washington_donor_cards()
        self.assertEqual(self.state(), "foreign")                       # a fresh rename of the Commanders cards
        self.assertEqual(self.state(pinned_members=self.receipt_members()), "applied")

    def test_image_status_falls_back_to_the_pinned_members(self):
        self.world.repaint_washington_donor_cards()
        self.assertEqual(mk.image_status(self.path), "applied")
        # independent of the packages: a receipt with kit rows but none for members (before integrator round 3)
        self.assertEqual(mk.image_status(self.path, installed=self.world.pins["packages"]), "applied")
        # the receipt's members still stand in when given
        self.assertEqual(mk.image_status(self.path, installed_members=self.receipt_members()), "applied")

    def test_image_status_after_both_repaints_on_a_finished_disc(self):
        self.world.repaint_donor_kits()
        self.world.repaint_washington_donor_cards()
        self.assertEqual(mk.image_status(self.path), "applied")

    def test_a_document_of_the_callers_own_takes_no_shipped_pins(self):
        # the classic teams pass their own document: the shipped pins do not describe it
        self.world.repaint_washington_donor_cards()
        self.assertEqual(mk.image_status(self.path, DOC), "foreign")

    def test_a_changed_card_member_is_still_foreign(self):
        self.world.repaint_washington_donor_cards()
        aggregate = K3_CARDS["logo_29_10"][0]
        self.world.cards[aggregate]["logo_29_10"] = b"neither the pinned nor the installed bytes"
        self.assertEqual(mk.image_status(self.path), "foreign")
        self.assertEqual(self.state(pinned_members=self.receipt_members()), "foreign")
        receipt = dict(self.receipt_members(), **{f"{aggregate}/logo_29_10": sha(b"the bytes some build wrote")})
        self.assertEqual(mk.image_status(self.path, installed_members=receipt), "foreign")

    def test_a_changed_member_of_an_unrepainted_kit_is_still_foreign(self):
        kit = next(k for k in DOC["kits"] if k["code"] != "29")
        new, (aggregate, _old) = next(iter(mk.card_sources(kit).items()))
        self.world.cards[aggregate][new] = b"corrupt"
        self.assertEqual(mk.image_status(self.path), "foreign")

    def test_a_changed_package_is_still_foreign(self):
        self.world.repaint_donor_kits()
        self.world.packages[NEW_PACKAGES[0]] = b"corrupt"
        self.assertEqual(mk.image_status(self.path), "foreign")

    def test_the_pin_fallback_needs_every_member_present(self):
        aggregate = K3_CARDS["logo_29_10"][0]
        del self.world.cards[aggregate]["logo_29_10"]
        self.assertEqual(mk.image_status(self.path), "foreign")

    def test_an_installed_copy_reports_its_rows(self):
        receipt = mk.apply_to_image(self.path)
        self.assertEqual((receipt["state"], receipt["written"]), ("applied", 0))
        self.assertEqual({r["file"]: r["sha256"] for r in receipt["kits"]}, self.world.pins["packages"])
        self.assertEqual({f'{r["aggregate"]}/{r["name"]}': r["sha256"] for r in receipt["member_rows"]},
                         self.receipt_members())

    def test_a_finished_disc_as_the_source_keeps_its_kits(self):
        # a finished SOFTDRINK disc: the sleeves repainted the donor kits after the stage, and I29 the donor cards
        self.world.repaint_donor_kits()
        self.world.repaint_washington_donor_cards()
        receipt = mk.apply_to_image(self.path)
        self.assertEqual(receipt["state"], "applied")
        self.assertEqual(after_intro_read_back([{"step": "moment_kits", **receipt}], self.path), "applied")

    def test_the_build_on_a_disc_that_already_has_the_kits_survives_i29(self):
        # Gemini 12/10 item 1 (a): the source already carries the kits (donors as the stage left them), the build's
        # stage replays as applied, then I29 repaints Washington's style-2 donor cards in this build, then the read-back
        # after the intro pass. It stopped the build: "the Anniversary moment kits did not survive the intro video pass".
        receipt = mk.apply_to_image(self.path)
        self.assertEqual(receipt["state"], "applied")
        steps = [{"step": "moment_kits", **receipt}]
        self.world.repaint_washington_donor_cards()
        self.assertEqual(after_intro_read_back(steps, self.path), "applied")
        # and still not with a corrupted K3 card
        aggregate = K3_CARDS["mini_h29_10"][0]
        self.world.cards[aggregate]["mini_h29_10"] = b"corrupt"
        self.assertEqual(after_intro_read_back(steps, self.path), "foreign")


class AfterIntro(unittest.TestCase):
    """mod_build's moments_after_intro check (``_moment_kits_after_intro``) after the intro pass, on the same world: the
    team-coloured sleeves repainted the donor kits and stream-art I29 Washington's donor cards in the same build."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import mod_build
        cls.check = staticmethod(mod_build._moment_kits_after_intro)
        assert mod_build._core_module("nfl2k5_moment_kits") is mk

    def setUp(self):
        self.world = World()
        self.world.install()
        for p in self.world.patches():
            p.start()
            self.addCleanup(p.stop)
        self.path = Path("/nonexistent/build-copy.xiso.iso")
        self.world.repaint_donor_kits()
        self.world.repaint_washington_donor_cards()

    def receipt(self, step, result="applied", left_out=()):
        return dict(steps=[] if step is None else [dict(step="moment_kits", **step)], result=dict(moment_kits=result),
                    left_out=list(left_out))

    def rows(self, members=True):
        step = dict(state="applied", kits=[dict(file=n, sha256=h) for n, h in sorted(self.world.pins["packages"].items())])
        if members:
            step["member_rows"] = [dict(aggregate=a, name=n, sha256=h) for a, rows in sorted(self.world.pins["members"].items())
                                   for n, h in sorted(rows.items())]
        return step

    def run_check(self, receipt):
        return self.check(self.path, receipt, lambda: "retail.iso")

    def test_with_the_builds_rows(self):
        self.assertEqual(self.run_check(self.receipt(self.rows())), "applied")

    def test_with_kit_rows_and_the_pinned_members(self):
        # installed_members None: a receipt from before member rows (integrator round 3)
        self.assertEqual(self.run_check(self.receipt(self.rows(members=False))), "applied")

    def test_with_no_rows_at_all_and_the_pins(self):
        # the stage replayed on a source that already had the kits, as d916e8a11 reported it: {"state": "applied", "written": 0}
        self.assertEqual(self.run_check(self.receipt(dict(state="applied", written=0))), "applied")

    def test_with_the_rows_a_replay_now_reports(self):
        self.world = World()                           # the source already carries the kits, donors as the stage left them
        self.world.install()
        for p in self.world.patches():
            p.start()
            self.addCleanup(p.stop)
        step = mk.apply_to_image(self.path)            # the build's moment_kits stage on that copy
        self.world.repaint_washington_donor_cards()    # then I29 in the same build
        self.assertEqual(self.run_check(self.receipt(step)), "applied")

    def test_an_altered_member_stops_the_build(self):
        aggregate = K3_CARDS["logo_s29_10"][0]
        self.world.cards[aggregate]["logo_s29_10"] = b"neither pinned, written nor renamed"
        for step in (self.rows(), self.rows(members=False), dict(state="applied", written=0)):
            with self.subTest(rows=sorted(step)):
                with self.assertRaisesRegex(ValueError, "did not survive the intro video pass"):
                    self.run_check(self.receipt(step))

    def test_a_missing_member_stops_the_build(self):
        aggregate = K3_CARDS["29_flipchip_00_h10"][0]
        del self.world.cards[aggregate]["29_flipchip_00_h10"]
        for step in (self.rows(), dict(state="applied", written=0)):
            with self.subTest(rows=sorted(step)):
                with self.assertRaisesRegex(ValueError, "did not survive the intro video pass"):
                    self.run_check(self.receipt(step))

    def test_an_altered_package_stops_the_build(self):
        self.world.packages[NEW_PACKAGES[-1]] = b"corrupt"
        for step in (self.rows(), self.rows(members=False)):
            with self.subTest(rows=sorted(step)):
                with self.assertRaisesRegex(ValueError, "did not survive the intro video pass"):
                    self.run_check(self.receipt(step))

    def test_a_left_out_stage_has_nothing_to_keep(self):
        self.world.packages[NEW_PACKAGES[-1]] = b"corrupt"
        self.assertEqual(self.run_check(self.receipt(None, result="foreign", left_out=[dict(step="moment_kits")])),
                         "foreign")


class Pins(unittest.TestCase):
    def test_pinned_members_are_the_documents_new_card_members(self):
        pinned = mk.pinned_members()
        self.assertEqual(set(pinned), {f"{a}/{new}" for k in DOC["kits"] for new, (a, _old) in mk.card_sources(k).items()})
        self.assertTrue(all(len(h) == 64 for h in pinned.values()))
        for new, (aggregate, _old) in K3_CARDS.items():
            self.assertIn(f"{aggregate}/{new}", pinned)

    def test_unreadable_pins_give_no_member_pins(self):
        with mock.patch.object(mk, "pins", side_effect=ValueError("moment kit data changed after the pins")):
            self.assertIsNone(mk.pinned_members())


if __name__ == "__main__":
    unittest.main()
