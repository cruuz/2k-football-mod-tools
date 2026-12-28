"""Offscreen drive of the Create a Play wizard against the real facade (private cache + retail XISO required)."""
import os
import sys
from pathlib import Path as _Path
for _entry in (_Path(__file__).resolve().parents[2], _Path(__file__).resolve().parents[2] / "tools"):
    if str(_entry) not in sys.path:
        sys.path.insert(0, str(_entry))

import pathlib
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SRC = pathlib.Path("/media/noah/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso")
# Only the disc is a precondition: load_source creates the private cache entry itself (in default_cache_root()) when it is
# absent, so requiring that folder made the class skip on every machine that had not opened the disc yet (triage-1211 S).


@unittest.skipUnless(SRC.exists(), "retail XISO missing")
class CreatePlayWizardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core.nfl2k5_uniform_catalog import DEFAULT_REPORT
        if not DEFAULT_REPORT.is_file():
            raise unittest.SkipTest("private uniform catalog report missing; facade requires it")
        from PyQt5.QtWidgets import QApplication, QMessageBox
        cls.app = QApplication.instance() or QApplication([])
        cls.warnings: list[str] = []
        QMessageBox.information = staticmethod(lambda *a, **k: None)
        QMessageBox.warning = staticmethod(lambda _p, _t, text, *a, **k: cls.warnings.append(str(text)))
        QMessageBox.critical = staticmethod(lambda _p, _t, text, *a, **k: cls.warnings.append(str(text)))
        from mod_editor.studio.facade import Nfl2k5StudioFacade
        from mod_editor.studio.session import StudioSession
        from mod_editor.core.nfl2k5_source_cache import Nfl2k5SourceCache
        from dataclasses import replace
        from functools import partial
        import shutil
        import tempfile
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        root = pathlib.Path(temporary.name)

        class FixtureCache(Nfl2k5SourceCache):
            def index(self, source_xiso, progress=None):
                cache = super().index(source_xiso, progress)
                # Preserve the recognized cache identity and confinement checks.
                # Copy only pack 0 and metadata; other game packs stay read-only.
                cache_root = root / cache.root.name
                cache_root.mkdir(mode=0o700)
                originals = cache_root / "originals"
                originals.mkdir(parents=True, mode=0o700)
                inventory = cache_root / cache.inventory.relative_to(cache.root)
                inventory.parent.mkdir(parents=True, mode=0o700)
                shutil.copyfile(cache.inventory, inventory)
                pack0 = cache_root / cache.pack0.relative_to(cache.root)
                pack0.parent.mkdir(parents=True, mode=0o700)
                shutil.copyfile(cache.pack0, pack0)
                for name in "123456789ABCDEF":
                    (pack0.parent / name).symlink_to(cache.pack0.parent / name)
                shutil.copyfile(cache.root / "cache.json", cache_root / "cache.json")
                for path in (inventory, pack0, cache_root / "cache.json"):
                    path.chmod(0o600)
                return replace(cache, root=cache_root, pack0=pack0,
                               inventory=inventory, originals=originals)

        cls.facade = Nfl2k5StudioFacade(
            source_cache=FixtureCache(),
            session_factory=partial(StudioSession, root=root))
        cls.facade.load_source(SRC, lambda *a: None)

    def test_full_flow_stages_replacements(self):
        from PyQt5.QtCore import Qt
        from mod_editor.gui.create_play_wizard_qt import CreatePlayWizard
        import mod_editor.core.nfl2k5_play_library as lib
        w = CreatePlayWizard(self.facade)
        w.show()
        tp = w.page_team
        for i in range(tp.list.count()):
            if tp.list.item(i).text().startswith("ATL"):
                tp.list.setCurrentRow(i)
                tp.list.item(i).setSelected(True)
        self.assertTrue(tp.isComplete())
        w.next()
        fp = w.page_formation
        fp._use_template("Pistol Ace")
        self.assertEqual(fp._issues, [])
        w.next()
        tpg = w.page_type
        tpg.radios["pass"].setChecked(True)
        for i in range(tpg.concepts.count()):
            if tpg.concepts.item(i).data(Qt.UserRole) == "Smash":
                tpg.concepts.setCurrentRow(i)
        w.next()
        ap = w.page_assign
        self.assertIsNone(ap._error)
        ap._set(6, lib.PlayerAssignment("route", route="Corner"))
        self.assertIsNone(ap._error)
        ap.name_edit.setText("Pistol Smash")
        w.next()
        fz = w.page_finalize
        self.assertEqual(fz.table.rowCount(), 2)
        # the two cheap wins: the QB read order and the audible slot live on the play row
        from mod_editor.gui.create_play_wizard_qt import AUDIBLE_GROUPS, read_order_of
        self.assertEqual(fz.table.horizontalHeaderItem(4).text(), "QB read order")
        self.assertEqual(fz.table.horizontalHeaderItem(5).text(), "Audible slot")
        self.assertIsNone(fz.table.cellWidget(0, 4), "a formation row has no read order")
        spins = fz._read_orders[1][1]
        self.assertEqual([s.value() for s in spins], [1, 4, 2, 3])
        for spin, value in zip(spins, (2, 1, 3, 4)):
            spin.setValue(value)
        group_combo = fz._groups[1][1]
        self.assertEqual(group_combo.count(), len(AUDIBLE_GROUPS))
        group_combo.setCurrentIndex(2)          # "Audible 2 (group 1)"
        self.assertEqual(group_combo.currentData(), 1)
        fz._apply()
        self.assertIn("Staged 2", fz.status.text())
        session = self.facade._session
        designed_play = w.designed[0].plays[0]
        self.assertEqual(read_order_of(designed_play.chains[0]), (2, 1, 3, 4))
        self.assertEqual([r.custom_name for r in session.formation_creates], ["Pistol Ace"])
        self.assertIsNotNone(session.formation_creates[0].replace_index)
        self.assertEqual([r.custom_name for r in session.play_creates], ["Pistol Smash"])
        staged_play = session.play_creates[0]
        self.assertEqual(lib.play_class_label(staged_play.play_flags), "pass",
                         "a wizard pass must be staged under a pass-class header, not the first offensive play's run header")
        self.assertEqual(lib.qb_signature(lib.play_chains(w.body, staged_play.donor_play_index)[1][0][1]), "pass")
        self.assertTrue(session.formation_links)
        self.assertEqual([l.group for l in session.formation_links], [1],
                         "the audible slot chosen on the link step reaches the link request")
        staged_qb = staged_play.assignments[0]
        self.assertEqual([int(v) for v in next(n for n in staged_qb if n[0] == 0x06)[1][1:5]],
                         [2, 1, 3, 4], "the read order reaches the staged chain")

    def test_position_swap_and_drawn_routes(self):
        from PyQt5.QtCore import Qt
        from mod_editor.gui.create_play_wizard_qt import CreatePlayWizard
        import mod_editor.core.nfl2k5_play_library as lib
        YD = lib.YD
        w = CreatePlayWizard(self.facade)
        w.show()
        tp = w.page_team
        for i in range(tp.list.count()):
            if tp.list.item(i).text().startswith("ATL"):
                tp.list.setCurrentRow(i)
                tp.list.item(i).setSelected(True)
        w.next()
        fp = w.page_formation
        fp._use_template("I-Form Pro")
        self.assertIsNone(fp.category_positions, "I-Form Pro is stock 'Pro' personnel")
        fb = next(s for s in range(11) if fp.kinds[s] == lib.FB)
        fp._select(fb)
        self.assertTrue(fp.pos_combo.isEnabled())
        hb_row = next(k for k in range(fp.pos_combo.count()) if fp.pos_combo.itemData(k) == lib.HB)
        fp.pos_combo.setCurrentIndex(hb_row)
        fp._position_changed(hb_row)
        self.assertIsNotNone(fp.category_positions, "HB + HB2 is not a stock mix, so a group gets written")
        self.assertIn("Jacks", fp.note)
        self.assertEqual(sorted(fp.labels[6:]), sorted(["TE", "WR", "WR2", "HB", "HB2"]))
        self.assertEqual(fp._issues, [])
        fp.name_edit.setText("I Two RB")
        w.next()
        tpg = w.page_type
        tpg.radios["pass"].setChecked(True)
        for i in range(tpg.concepts.count()):
            if tpg.concepts.item(i).data(Qt.UserRole) == "Mesh":
                tpg.concepts.setCurrentRow(i)
        w.next()
        ap = w.page_assign
        self.assertIsNone(ap._error)
        wr = next(s for s in range(11) if ap.spec.kinds[s] == lib.WR)
        x0, z0 = ap.spec.positions[wr]
        side = 1 if x0 >= 0 else -1
        ap.scene.finish_drawing(wr, [(x0, z0), (x0, z0 + 10 * YD), (x0 - side * 6 * YD, z0 + 16 * YD)])
        a = ap.spec.assignments[wr]
        self.assertEqual(a.kind, "custom")
        self.assertIn("post", a.route)
        self.assertIsNone(ap._error, "a drawn post must pass the game validator")
        self.assertIn("drawn", ap.jobs.item(wr).text())
        ap._clear_drawn(wr)
        self.assertNotEqual(ap.spec.assignments[wr].kind, "custom")
        ap.scene.finish_drawing(wr, [(x0, z0), (x0, z0 + 8 * YD), (x0 + side * 8 * YD, z0 + 8 * YD)])
        self.assertEqual(ap.spec.assignments[wr].kind, "custom")
        self.assertIsNone(ap._error)
        ap.name_edit.setText("Mesh Drawn")
        w.next()
        fz = w.page_finalize
        fz._apply()
        self.assertEqual(self.warnings, [])
        self.assertIn("Staged 2", fz.status.text())
        session = self.facade._session
        mine = next(r for r in session.formation_creates if r.custom_name == "I Two RB")
        self.assertEqual(mine.category_index, 0)
        self.assertIsNotNone(mine.category_positions)
        self.assertEqual(sorted(mine.category_positions), sorted(fp.codes))

    def test_two_added_plays_stay_in_their_formations_and_undo_leads_back(self):
        from mod_editor.core.nfl2k5_formation_play_writer import FormationCreateRequest
        import mod_editor.core.nfl2k5_play_library as lib
        facade = self.facade
        book = next(b for b in facade.browse_playbooks("", lambda *a: None) if b.book_name == "ATL")
        body = facade.playbook_raw_body(book.asset_id)
        quiet = lambda *a: None
        session = facade._session
        def picture():
            plays = {session.staged_play_index(r.selector, len(book.plays)): r.custom_name
                     for r in session.play_creates if r.asset_id == book.asset_id}
            forms = {session.staged_formation_index(r.selector, len(book.formations)): r.custom_name
                     for r in session.formation_creates if r.asset_id == book.asset_id}
            return sorted((forms.get(l.formation_index, l.formation_index), plays.get(l.play_index, l.play_index))
                          for l in session.formation_links if l.asset_id == book.asset_id)
        start = picture()
        states = [start]
        offense = lib.offense_formations(book, body)
        made = []
        for n in range(3):                       # the later ones come first in the build's order
            donor = offense[2 - n]
            facade.create_formation(book.asset_id, donor, f"Own F{n}", quiet)
            states.append(picture())
            play = lib.suggest_plays_to_replace(book, donor)[0][0]
            assignments = [None] * 11
            facade.create_authored_play(book.asset_id, play, f"Own P{n}", assignments, None,
                                        FormationCreateRequest(book.asset_id, donor, f"Own F{n}").selector, quiet)
            made.append((f"Own F{n}", f"Own P{n}"))
            states.append(picture())
            self.assertEqual([row for row in states[-1] if str(row[0]).startswith("Own F")], made)
        middle = next(r for r in session.play_creates if r.custom_name == "Own P1")
        session.revert_play_create(middle.selector)
        self.assertEqual([row for row in picture() if str(row[0]).startswith("Own F")], [made[0], made[2]])
        session.undo()
        self.assertEqual(picture(), states[-1])
        while len(states) > 1:
            if picture() == states[-1]:
                states.pop()
            session.undo()
        self.assertEqual(picture(), start)


if __name__ == "__main__":
    unittest.main()
