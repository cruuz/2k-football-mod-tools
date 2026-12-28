"""b81: the list of code owners in default.xbe has three written forms, and every reader has to know all of them.

* short: plain text, one code page (every small build so far)
* long: compressed, one code page (new: such a set used to be refused, "allocation directory capacity exceeded")
* two pages: compressed, two code pages (the 64 MB edition of beta 80 and v0.9)

The big 128 MB builds keep their list elsewhere (the scale-out layout) and are not touched by this.
Synthetic executable, no game bytes."""
from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tests", ROOT / "tests/mod_editor"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

import test_nfl2k5_xbe_space as fixture  # noqa: E402
from mod_editor.core import mod_build, nfl2k5_depth_chart_storage as storage, nfl2k5_xbe_space as space  # noqa: E402
from mod_editor.core.nfl2k5_cave_manifest import Recorder  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402

SETS = {
    "short": (("alpha", "code", 32, 16), ("alpha", "data", 16, 16)),
    "long": tuple((f"nfl2k5_long_owner_name_{i:02}", "code", 32, 16) for i in range(20)) + (("nfl2k5_words", "data", 16, 16),),
    "two pages": (("alpha", "code", 4000, 16), ("beta", "code", 512, 16), ("beta", "data", 16, 16)),
}


class OwnerListForms(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = fixture.synthetic()
        cls.pins = ExitStack()
        cls.addClassCleanup(cls.pins.close)
        rows = b"".join(cls.retail[space.TABLE + i * 56:space.TABLE + i * 56 + 36] for i in range(22))
        for module, name, value in ((space, "LIB_SHA256", space._sha(cls.retail[space.LIB_START:space.LIB_END])),
                                    (space, "METADATA_SHA256", space._sha(cls.retail[space.META_START:space.META_END])),
                                    (space, "GEOMETRY_SHA256", space._sha(rows)),
                                    (storage, "RETAIL_CONTENT_SHA256", space._sha(bytes(storage.RETAIL_SIZE)))):
            cls.pins.enter_context(mock.patch.object(module, name, value))
        cls.discs = {name: space.apply(cls.retail, wanted) for name, wanted in SETS.items()}

    def each(self):
        for name, (payload, receipt) in self.discs.items():
            with self.subTest(name):
                yield name, payload, receipt

    def test_the_three_forms_are_what_they_say(self):
        first = space.DIRECTORY + 12
        plain = {name: payload[first:first + 1] == b"{" for name, (payload, _receipt) in self.discs.items()}
        self.assertEqual(plain, {"short": True, "long": False, "two pages": False})
        self.assertEqual({name: len(payload) for name, (payload, _receipt) in self.discs.items()},
                         {"short": space.FILE_SIZE, "long": space.FILE_SIZE, "two pages": space.EXT_FILE_SIZE})

    def test_allocator_reads_installs_and_refuses_damage(self):
        for name, payload, _receipt in self.each():
            wanted = {(owner, kind) for owner, kind, _size, _align in SETS[name]}
            self.assertEqual(space.status(payload), "applied")
            self.assertLessEqual(wanted, {(r["owner"], r["kind"]) for r in space.layout(payload)["allocations"]})
            self.assertLessEqual({owner for owner, _kind in wanted}, {r["owner"] for r in space.reservations(payload)})
            self.assertEqual(space.apply(payload, SETS[name]), (payload, mock.ANY))
            owner, _kind, size, _align = SETS[name][0]
            changed, _ = space.install_code(payload, owner, b"\xc3" + b"\x90" * (size - 1))
            self.assertEqual(space.status(changed), "applied")
            damaged = bytearray(payload)
            damaged[space.DIRECTORY + 20] ^= 1
            self.assertEqual(space.status(bytes(damaged)), "foreign")
            with self.assertRaises(ValueError):
                space.layout(bytes(damaged))

    def test_disc_identity_knows_the_executable(self):
        for _name, payload, _receipt in self.each():
            self.assertIn(len(payload), space.accepted_file_sizes())
            self.assertTrue(storage.recognized_grown_xbe(payload))

    def test_the_build_and_the_update_check_read_an_existing_disc(self):
        for _name, payload, _receipt in self.each():
            with tempfile.TemporaryDirectory() as folder:
                source = Path(folder) / "default.xbe"
                source.write_bytes(payload)
                for preset in ("softdrink_advanced", "softdrink_experimental"):
                    plan = mod_build.apply_preset(mod_build.BuildPlan(str(source), str(source) + ".new"), preset)
                    mod_build._rebuild_refusals(plan, source, False, lambda *_args: None)
                    mod_build._refuse_to_convert_a_kept_disc(source)

    def test_the_address_manifest_records_it(self):
        for name, payload, receipt in self.each():
            recorder = Recorder(self.retail)
            recorder.observe(space, "apply", self.retail, payload, receipt)
            self.assertGreaterEqual(recorder.mapping_end, max(r["va"] + r["size"] for r in space.layout(payload)["allocations"]))

    def test_a_writer_that_returns_the_program_alone_is_recorded(self):
        """Two areas of the menus have no receipt; their calls stood in the program without an owner (12/25)."""
        from types import ModuleType
        after = bytearray(self.retail)
        at = XbeImage(self.retail).offset(XbeImage(self.retail).sections[0].start, 4)
        after[at:at + 4] = bytes(b ^ 0xFF for b in after[at:at + 4])
        for result in (bytes(after), (bytes(after), {"state": "applied"})):
            writer = ModuleType("mod_editor.core.nfl2k5_example_writer")
            writer.apply = lambda _payload, _result=result: _result
            recorder = Recorder(self.retail)
            self.assertEqual(recorder.wrapper(writer, "apply")(self.retail), result)
            self.assertEqual([(s["owner"], int(s["end"], 0) - int(s["start"], 0)) for s in recorder.spans], [("nfl2k5_example_writer", 4)])
            self.assertTrue(all(recorder.covered[at:at + 4]))

    def test_receipts_list_the_same_owners_as_the_disc(self):
        for _name, payload, receipt in self.each():
            saved = json.loads(json.dumps(receipt))
            self.assertEqual(saved["allocations"], json.loads(json.dumps(space.layout(payload)["allocations"])))

    def test_the_check_of_code_pages_reads_it(self):
        try:
            import test_b81_no_code_page_writes as gate
        except ImportError as exc:                                              # capstone is optional
            self.skipTest(str(exc))
        for name, payload, _receipt in self.each():
            row = next(r for r in space.layout(payload)["allocations"] if r["owner"] == SETS[name][0][0] and r["kind"] == "code")
            self.assertEqual(gate.scan_xbe(payload), {})
            # mov [the owner's own page], eax; ret
            bad = b"\xa3" + (row["va"] & -4096).to_bytes(4, "little") + b"\xc3"
            broken, _ = space.install_code(payload, row["owner"], bad + b"\xcc" * (row["size"] - len(bad)))
            self.assertEqual(list(gate.scan_xbe(broken)), [row["owner"]])
            self.assertEqual(gate.branch_targets_into(broken, set()), [])
            self.assertEqual(XbeImage(broken).read(row["va"], len(bad)), bad)


class MainMenuPage(unittest.TestCase):
    def test_the_main_menus_page_is_recorded(self):
        """Its one word at 0x515668 stood without an owner at the end of the table's run (12/25)."""
        from unittest.mock import patch
        from mod_editor.core import nfl2k5_cave_manifest as manifest, nfl2k5_main_menu_film as film, nfl2k5_menu_look as look
        self.assertIn("install_page", manifest.writer_names(film))
        path = ROOT / "extracted" / "ESPN NFL 2K5 (USA)" / "default.xbe"
        if not path.is_file():
            self.skipTest("needs the original game's program file in extracted/")
        retail = path.read_bytes()
        recorder = Recorder(retail)
        room = recorder.wrapper(space, "apply")(retail, look.REQUESTS, scaleout=True)[0]
        with patch.object(film, "install_page", recorder.wrapper(film, "install_page")):
            film.install_page(room)
        self.assertEqual({s["owner"] for s in recorder.spans if 0x515668 <= int(s["start"], 0) < 0x51566C}, {"nfl2k5_main_menu_film"})


class ProbePlan(unittest.TestCase):
    def test_the_second_build_of_the_table_passes_the_checks_before_a_build(self):
        """The table builds twice: the preset, then the preset without every option that takes owned space. An option that stays
        on there while the one it needs is off stops the run after the whole first build (trades without the player tables,
        12/25, 51 minutes in). Here the first build is left out and the second one only runs its checks."""
        disc = os.environ.get("NFL2K5_RETAIL_XISO", "")
        path = ROOT / "extracted" / "ESPN NFL 2K5 (USA)" / "default.xbe"
        if not Path(disc).is_file() or not path.is_file():
            self.skipTest("needs the original disc (NFL2K5_RETAIL_XISO) and its program file in extracted/")
        from mod_editor.core import nfl2k5_cave_manifest as manifest
        plans, real = [], mod_build._build

        class Enough(Exception):
            pass

        def build(plan, progress=None, **_):
            plans.append(plan)
            if len(plans) == 1:
                Path(plan.target).write_bytes(b"")
                return {}
            real(plan, progress, _preflight_only=True)
            raise Enough

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(mod_build, "build", build), \
                mock.patch.object(mod_build, "_xbe_bytes", lambda target, _real=mod_build._xbe_bytes: path.read_bytes() if not Path(target).stat().st_size else _real(target)):
            with self.assertRaises(Enough):
                manifest.build_manifest(path.read_bytes(), Path(disc), work_dir=Path(folder))
        first, second = plans
        self.assertTrue(first.trade_slots and first.roster_table)
        self.assertFalse(second.trade_slots or second.roster_table)


if __name__ == "__main__":
    unittest.main()
