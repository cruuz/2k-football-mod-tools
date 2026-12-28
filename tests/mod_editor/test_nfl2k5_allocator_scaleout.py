"""Standalone scale-out capacity, loader geometry, transactional and CPU proofs."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core import nfl2k5_music_storage as music
from mod_editor.core import nfl2k5_depth_chart_storage as storage
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from mod_editor.core.nfl2k5_cave_manifest import Recorder
from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
from tests.mod_editor.test_nfl2k5_xbe_space import synthetic, PublicTests, RETAIL, repin
from tests.nfl2k5_allocator_stack import LEGACY_REQUESTS, REQUESTS, compose
from mod_editor.core import nfl2k5_team_logo_swap as team_logo_swap

# e2: the complete live union left 192 RX and 648 RO bytes; b77-v1b: the period goalposts owner (176 RX, 32 RO) takes most of
# that, leaving 16 RX and 552 RO. Fill the RX reservation exactly and leave enough RO for a sealed synthetic constant.
# Page-sized alignment remains covered independently by the capacity tests.
# b77-f4: the letter grades owner takes 160 RX and 240 RO of that; the complete union now leaves 32 RX and 336 RO bytes.
# b77-f4b: the progression row takes 16 more RX bytes: the complete union leaves 16 RX and 336 RO bytes.
# b77-v1b + i1: the period goalposts owner (176 RX, 32 RO) is a TAIL_OWNER: its code sits at the top of the legacy RX tail; 16 RX and 304 RO remain in the run.
# b775-ct1: the classic teams' helpers take 240 of those RO bytes (a late owner, executable read-only page); 64 remain.
# b776-sm1: the chronological entry helper takes 48 more (288): 16 remain, so the synthetic constant is 16 bytes.
# b777-ci2: the allocator directory holds 96 entries, the boot logo included, so 95 caller requests at most. The dormant union
# is 94 requests since b775 (moment context, classic teams), which leaves ONE free entry: the synthetic owner is therefore a
# single code request (it was a code + read_only pair, 97 entries with the logo, 'allocation request count exceeds 96').
# The read-only replay/foreign checks it carried now use the union's 64-byte team-logo table (a reservation-only owner here),
# and the 16 read-only bytes the pair used to fill stay free, as the documented-union table below already says.
LARGE = (("synthetic_scaleout", "code", 16, 16),)
RO_OWNER, RO_SIZE = team_logo_swap.OWNER, team_logo_swap.REQUESTS[0][2]


class PlannerTests(unittest.TestCase):
    def test_large_owner_fits_and_legacy_owner_addresses_stay_exact(self):
        before = space._legacy_allocations(LEGACY_REQUESTS)
        report = space.plan(REQUESTS + LARGE)
        stable = lambda a: a['owner'] in space.LEGACY_OWNERS and not (a['owner'] == 'nfl2k5_scorebug_runtime' and a['kind'] == 'code')
        self.assertEqual([a for a in report['allocations'] if stable(a)], [a for a in before if stable(a)])
        sprite = next(a for a in report['allocations'] if a['owner'] == 'nfl2k5_scorebug_runtime' and a['kind'] == 'code')
        self.assertEqual(sprite['size'], 6336)  # b780 pres2: +416 for the pause-screen bar (the planner spills it whole to the pool: it no longer fits the v3 run's tail); b780 p2: +544 for the ball spot and the page strip fit; was 5376 - beta 76 s15: the sprite owner grew by 512 for records and the arrow; b76-sb: 768 more for the broadcast states
        self.assertGreater(sprite['va'], max(a['va'] for a in before))
        self.assertEqual([report['capacity'][k]['capacity_bytes'] for k in ('code', 'data', 'read_only')],
                         [109024, 86016, 17952])  # 2528 directory bytes hold code; 464 hold the read-only rating table.
        self.assertEqual([report['capacity'][k]['available_bytes'] for k in ('code', 'data', 'read_only')],
                         [4320, 0, 16])  # b780 pres2: the 6,336-byte sprite leaves the v3 run for the pool (measured with space.plan: its 5,920 B tail slot now holds the late owners that were spilling, 128 -> 4,320 B free); b780-p2: the scorebug owner's code request grew 5376 -> 5920 bytes (+544) and ai8's 192-byte third-down owner no longer fits the legacy tail (it moves whole to the v4 pool), so 480 - 544 + 192 = 128 bytes remain; b779-cm2: the camera's code request grew 512 -> 864 bytes (+352) inside the legacy code run, so 832 - 352 = 480 bytes remain; b779-km1: K128's 1,536-byte code request moves it whole to the v4 pool, leaving 832 bytes in the legacy code run (before cm2); b777-ci2: the synthetic owner is one 16-byte code request; b776-sm1: none after the classic teams' 288 and a 16-byte synthetic constant; b775-ct1: 16 after the classic teams' 240 and a 48-byte synthetic constant; b76-pf P1: the team-logo table takes 64 RO bytes; b77-f4: 80 left after the grades owner and the 256-byte synthetic constant; b77-v1b: 48
        self.assertEqual(len(report['pages']), 56)  # b780 pres2: + the sprite scorebug's pool page; b778-ai8: + the third-down owner and its v4 pool page; b779-hn1: + the champions owner's pool page
        for a in report['allocations']:
            self.assertEqual(a['va'] % a['align'], 0)
        self.assertEqual(space.plan(reversed(REQUESTS + LARGE)), report)

    def test_documented_beta62_owner_budget_table_fits(self):
        path = ROOT / 'tests/fixtures/nfl2k5_allocator_beta62_requests.json'
        requests = json.loads(path.read_text(encoding='utf-8'))
        for request in REQUESTS:
            self.assertIn(list(request), requests)
        report = space.plan(requests)
        self.assertEqual({tuple(row) for row in requests}, set(space.dormant_union()))
        self.assertEqual([report['capacity'][k]['available_bytes'] for k in ('code', 'data', 'read_only')],
                         [64, 0, 16])  # b81: the practice places (384) and the club lock (160), both late owners, go first-fit into the legacy run's 608 free bytes, leaving 64; the 2-Minute Drill and all later owners live in the v4 pool; b81 R3-1..R3-3: 288-byte sim_outcomes_r3 helper goes first-fit into the legacy run's 896 free bytes, leaving 608 (zero pool growth); b81 sim kickoff (SC3b): the union's 320-byte CPU long field goals helper (a late owner) goes first-fit into the legacy run's 1,216 free bytes, so 896 remain (on a sealed image extend_scaleout appends it where it finds room); b81 sim kickoff (SC3): the union's 192-byte CPU kicker range helper (a late owner) goes first-fit into the legacy run's 1,408 free bytes, so 1,216 remain (on a sealed image it is appended where extend_scaleout finds room: a pool page on panel T's executable); b780 pres2: the fixture's sprite row is 6,336 bytes and goes to the pool, so the v3 run keeps 1,408 B free (measured with space.plan, 144 before); b780-p2: the fixture's scorebug code row grew 5376 -> 5920 bytes (+544); the 192-byte third-down owner and the 400-byte money-downs late code no longer fit the legacy run and move whole to the v4 pool, so 96 - 544 + 192 + 400 = 144 bytes remain; b779-cm2: the fixture's camera code row grew 512 -> 864 bytes (+352) in the legacy run, so 448 - 352 = 96 bytes remain (the 864 matches nfl2k5_camera.CODE_SIZE); b779-fixD: the fixture and dormant_union() also carry return coverage (192 B code) and the module loader (256 B code, 32 B data), the owners build_manifest's all_requests lists after third_down; they are late owners placed in the v4 pool, so they take nothing from the legacy run (still 96 code, 0 data, 16 read-only); b779-km1: the fixture's K128 request is 1,536 bytes and lives in the v4 pool, so its run keeps 448 bytes (before cm2) (the fixture also carries the four star-career/money-downs rows); b776-sm1: the classic teams' 288 RO; b775-ct1: the classic teams' 240 RO; b76-pf P1: the team-logo table, 64 RO; b77-f4: letter grades, 160 RX and 240 RO; b77-f4b: progression row, 16 RX; b77-v1b: period goalposts 32 RO (its 176 RX in the legacy tail)
        # e2 adds 3,584 RX, 16 RW and 2,176 RO bytes. The old fixture also
        # reserved the nonexistent nfl2k5_guardian_cap_overlay (2,048 RX,
        # 336 RW), in addition to the real nfl2k5_guardian_overlay owner.
        # Match the live union exactly so a stale name cannot mask capacity.

    def test_every_kind_exact_capacity_alignment_and_overflow(self):
        # b778-xs1: what the v3 run cannot hold whole now lands whole in the v4 pool (it used to refuse).
        for kind, capacity in [('code', 98304), ('data', 81920), ('read_only', 16384)]:
            self.assertEqual(space.plan([('owner', kind, capacity, 4096)])['version'], 3)
            with self.subTest(kind=kind):
                report = space.plan([('owner', kind, capacity + 1, 4096)])
                self.assertEqual(report['version'], 4)
                row = next(a for a in report['allocations'] if a['owner'] == 'owner')
                self.assertEqual((row['va'], row['size']), (space.POOL_VA + space.PAGE, capacity + 1))
            with self.subTest(kind=kind):
                report = space.plan([('alpha', kind, 1, 1), ('beta', kind, capacity - 1, 4096)])
                beta = next(a for a in report['allocations'] if a['owner'] == 'beta')
                self.assertEqual(beta['va'], space.POOL_VA + space.PAGE)
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, 'capacity'):
                space.plan([('owner', kind, space.MAX_REQUEST_BYTES + 1, 4096)])
        for request in [('a', 'code', True, 1), ('a', 'data', 1, 3), ('a', 'read_only', -1, 1),
                        ('a', 'rw', 1, 1), (space.DIRECTORY_OWNER, 'read_only', 1, 1)]:
            with self.assertRaises(ValueError):
                space.plan([request])
        with self.assertRaises(ValueError):
            space.plan([('owner', 'code', 1, 1)] * 2)
        with self.assertRaisesRegex(ValueError, 'count'):
            space.plan([(f'owner_{i}', 'code', 1, 1) for i in range(space.MAX_REQUESTS)])

    def test_directory_capacity_does_not_depend_on_content_hash_entropy(self):
        requests = [("owner_" + hashlib.sha256(str(i).encode()).hexdigest()[:58], "code", 1, 1)
                    for i in range(95)]
        report = space.plan(requests)
        self.assertEqual(len(report['requests']), 96)
        plain = space._scale_directory(requests, dict(code_sha256='0' * 64, read_only_sha256='0' * 64))
        sealed = space._scale_directory(requests, dict(code_sha256=hashlib.sha256(b'code').hexdigest(),
                                                      read_only_sha256=hashlib.sha256(b'ro').hexdigest()))
        self.assertEqual(plain[:12], sealed[:12])
        self.assertEqual(plain[76:], sealed[76:])

    def test_tap_and_moment_coaches_fit_without_moving_existing_features(self):
        requests = space.dormant_union()
        before = space.plan(r for r in requests if r[0] != space.DIRECTORY_CODE_OWNER)
        after = space.plan(requests)
        self.assertEqual(before['file_size'], after['file_size'])
        for row in before['allocations']:
            if row['owner'] != space.DIRECTORY_OWNER:
                self.assertIn(row, after['allocations'])
        directory = next(r for r in after['allocations'] if r['owner'] == space.DIRECTORY_OWNER)
        code = next(r for r in after['allocations'] if r['owner'] == space.DIRECTORY_CODE_OWNER)
        self.assertEqual((directory['size'], code['size']), (1104, 512))
        for coordinate in ('raw', 'va'):
            self.assertEqual(directory[coordinate] + 3584, code[coordinate])
            self.assertEqual(code[coordinate] + code['size'], directory[coordinate] + space.PAGE)
        region = next(r for r in after['regions'] if r['raw'] <= code['raw'] < r['raw'] + r['size'])
        self.assertEqual(region['flags'], 0x36)
        self.assertFalse(region['flags'] & 1)  # Still not writable.

    def test_directory_spill_contract_and_compressed_capacity_are_bounded(self):
        for kind, size, align in [('data', 512, 16), ('code', 513, 16), ('code', 512, 32)]:
            with self.subTest(kind=kind, size=size, align=align), self.assertRaisesRegex(ValueError, 'directory code'):
                space.plan([(space.DIRECTORY_CODE_OWNER, kind, size, align)])
        seals = dict(code_sha256='0'*64, read_only_sha256='0'*64)
        with patch.object(space.zlib, 'compress', return_value=b'x'*3508):
            block = space._scale_directory([space.DIRECTORY_CODE_REQUEST], seals)
            self.assertEqual(len(block), space.PAGE)
            self.assertEqual(block[-512:], b'\xcc'*512)
        with patch.object(space.zlib, 'compress', return_value=b'x'*3509):
            # b778-xs1: a list the v3 page cannot hold moves to the v4 pool's document page
            block = space._scale_directory([space.DIRECTORY_CODE_REQUEST], seals)
            self.assertEqual((len(block), block[:8]), (space.PAGE, space.POOL_BLOCK_MAGIC))
            self.assertEqual(block[-512:], b'\xcc'*512)
            self.assertEqual(len(space._scale_directory([], seals)), space.PAGE)
        with patch.object(space.zlib, 'compress', return_value=b'x'*(space.PAGE - 11)):
            with self.assertRaisesRegex(ValueError, 'document capacity'):
                space._scale_directory([space.DIRECTORY_CODE_REQUEST], seals)

    def test_cli_text_json_and_refusal_without_build_or_output(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'requests.json'
            path.write_text(json.dumps(REQUESTS + LARGE), encoding='utf-8')
            cmd = [sys.executable, str(ROOT / 'tools/nfl2k5_xbe_space.py'), 'plan', '--requests', str(path)]
            run = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn('No build performed', run.stdout)
            self.assertIn('0 available', run.stdout)
            run = subprocess.run(cmd + ['--json'], capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(len(json.loads(run.stdout)['pages']), 56)  # b780 pres2: the sprite scorebug's pool page; b779-hn1: the champions owner's pool page
            # b778-xs1: 81,921 RW bytes now land in the v4 pool; one request above MAX_REQUEST_BYTES still refuses.
            path.write_text(json.dumps([['owner', 'data', space.MAX_REQUEST_BYTES + 1, 1]]), encoding='utf-8')
            run = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 2)
            self.assertIn('capacity', run.stderr)
            self.assertEqual(run.stdout, '')
            self.assertEqual(list(Path(temp).iterdir()), [path])


class SyntheticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = bytearray(synthetic())
        for at, va in space.DEBUG_POINTERS:
            struct.pack_into('<I', cls.retail, at, va)
        struct.pack_into("<II", cls.retail, 0x178, 0x10994, 1)
        cls.retail = bytes(cls.retail)
        pins = ExitStack()
        cls.addClassCleanup(pins.close)
        for module, name, value in (
            (space, 'METADATA_SHA256', space._sha(cls.retail[space.META_START:space.META_END])),
            (space, 'GEOMETRY_SHA256', space._sha(b''.join(cls.retail[space.TABLE + i*56:space.TABLE + i*56 + 36] for i in range(22)))),
            (space, 'LIB_SHA256', space._sha(cls.retail[space.LIB_START:space.LIB_END])),
            (space, 'DEBUG_SHA256', space._sha(cls.retail[space.DEBUG_START:space.DEBUG_END])),
            (storage, 'RETAIL_CONTENT_SHA256', space._sha(bytes(storage.RETAIL_SIZE))),
        ):
            pins.enter_context(patch.object(module, name, value))
        cls.grown, cls.receipt = space.apply(cls.retail, REQUESTS + LARGE)

    def test_scaleout_keeps_the_boot_logo_inside_the_header_page(self):
        """Static proof for the boot bugcheck fix on the scale-out v3 layout."""
        self.assertEqual(space.status(self.grown), "applied")
        headers = struct.unpack_from("<I", self.grown, 0x108)[0]
        va, size = struct.unpack_from("<II", self.grown, 0x170)
        self.assertEqual((va, size), space.HEADER_LOGO)
        self.assertLessEqual(size, 0x1000)
        self.assertLessEqual(va + size, 0x10000 + headers)
        # the blank logo sits in the free run after the relocated debug strings, before the library copy
        self.assertGreaterEqual(va - 0x10000, space.DEBUG_COPY + space.DEBUG_END - space.DEBUG_START)
        self.assertLessEqual(va - 0x10000 + size, space.LIB_COPY)
        self.assertEqual(space.logo.decode_pixels(self.grown[va - 0x10000:va - 0x10000 + size]), (1700, 0))
        owned = next(a for a in space.layout(self.grown)["allocations"] if a["owner"] == space.LOGO_REQUEST[0])
        self.assertEqual(owned["va"], space.CODE_VA)
        self.assertEqual(self.grown[owned["raw"]:owned["raw"] + owned["size"]], space.logo.RETAIL_LOGO)
        bad = bytearray(self.grown)
        bad[va - 0x10000 + 1] ^= 1
        self.assertEqual(space.status(bytes(bad)), "foreign")

    def test_legacy_directory_decodes_its_original_request_packing(self):
        # Such a request now selects v3 for a fresh build, but an existing v1
        # image must still decode and replay at its original VAs.
        requests = (("alpha", "code", 16, 16), ("nfl2k5_dynamic_kickoff_relocated", "data", 10, 4))
        with patch.object(space, "_needs_scaleout", return_value=False):
            legacy = space.apply(self.retail, requests)[0]
        self.assertEqual(space.status(legacy), "applied")
        self.assertEqual(space.layout(legacy)["allocations"], space._legacy_allocations(requests))
        self.assertEqual(space.apply(legacy, requests)[0], legacy)
        projected = space.plan(requests)
        fresh = space.apply(self.retail, requests, scaleout=True)[0]
        self.assertEqual(space.layout(fresh)["allocations"], projected["allocations"])

    def test_header_accounting_all_descriptors_and_runtime_permissions(self):
        image = XbeImage(self.grown)
        self.assertEqual(len(image.sections), space.SCALE_COUNT + 1)  # b778-ai8: the current union crosses into the v4 pool section
        feature = struct.unpack_from('<I', self.grown, 0x178)[0]
        self.assertEqual(image.read(feature, 16), self.retail[0x994:0x9A4])
        self.assertEqual(feature, 0x10FF0)
        self.assertEqual(self.grown[0xA10:space.META_COPY], self.retail[0xA10:space.META_COPY])
        self.assertLessEqual(space.META_START + (space.SCALE_COUNT + 1 - space.COUNT) * 56, 0xA10)
        self.assertLessEqual(space.DEBUG_COPY + space.DEBUG_END - space.DEBUG_START, space.LIB_COPY)
        self.assertEqual(self.grown[space.DEBUG_COPY:space.DEBUG_COPY + space.DEBUG_END-space.DEBUG_START],
                         self.retail[space.DEBUG_START:space.DEBUG_END])
        for old in XbeImage(self.retail).sections:
            new = image.section(old.start)
            self.assertEqual((old.start, old.size, old.raw, old.raw_size, old.flags, old.header),
                             (new.start, new.size, new.raw, new.raw_size, new.flags, new.header))
            for field in (20, 28, 32):
                old_pointer = struct.unpack_from('<I', self.retail, old.header + field)[0]
                new_pointer = struct.unpack_from('<I', self.grown, new.header + field)[0]
                self.assertEqual(new_pointer - old_pointer, space.META_DELTA)
                self.assertEqual(image.read(new_pointer, 2), XbeImage(self.retail).read(old_pointer, 2))
        for region in space.layout(self.grown)['regions']:
            section = image.section(region['va'], region['size'])
            self.assertEqual(section.writable, region['kind'] in ('data', 'pool'))  # b778-ai8: the v4 pool is writable+executable
            self.assertEqual(section.executable, bool(region['flags'] & 4))
            head, tail = struct.unpack_from('<II', self.grown, section.header + 28)
            self.assertEqual(tail-head, 2 if region['size'] > 4096 else 0)
            self.assertEqual(image.read(head, 2), bytes(2))
            self.assertEqual(image.read(tail, 2), bytes(2))
        for section in _sections(self.grown):
            self.assertEqual(section_digest(self.grown, section), section.stored_digest)

    def test_sealed_code_ro_replay_and_changed_request_refusal(self):
        code = b'\x90' * LARGE[0][2]
        grown, _ = space.install_code(self.grown, 'synthetic_scaleout', code)
        grown, _ = space.install_read_only(grown, RO_OWNER, b'R' * RO_SIZE)
        self.assertEqual(space.status(grown), 'applied')
        self.assertEqual(space.install_code(grown, 'synthetic_scaleout', code)[0], grown)
        self.assertEqual(space.install_read_only(grown, RO_OWNER, b'R' * RO_SIZE)[0], grown)
        self.assertEqual(space.apply(grown, reversed(REQUESTS + LARGE))[0], grown)
        self.assertEqual(space.apply(grown)[0], grown)
        with self.assertRaisesRegex(ValueError, 'differ'):
            space.apply(grown, REQUESTS)
        legacy, _ = space.apply(self.retail, LEGACY_REQUESTS)
        with self.assertRaisesRegex(ValueError, 'rebuild'):
            space.apply(legacy, LEGACY_REQUESTS, scaleout=True)
        with self.assertRaisesRegex(ValueError, 'foreign'):
            space.install_read_only(grown, RO_OWNER, b'Z' * RO_SIZE)
        with self.assertRaisesRegex(ValueError, 'exact'):
            space.install_code(grown, 'synthetic_scaleout', code[:-1])

    def test_directory_code_survives_other_owner_writes_and_detects_corruption(self):
        code = b'\x90'*511 + b'\xc3'
        grown, _ = space.install_code(self.grown, space.DIRECTORY_CODE_OWNER, code)
        grown, _ = space.install_read_only(grown, RO_OWNER, b'R'*RO_SIZE)
        grown, _ = space.install_code(grown, 'synthetic_scaleout', b'\x90'*LARGE[0][2])
        self.assertEqual(space.status(grown), 'applied')
        row = next(a for a in space.layout(grown)['allocations'] if a['owner'] == space.DIRECTORY_CODE_OWNER)
        image = XbeImage(grown)
        self.assertEqual(image.read(row['va'], 512), code)
        self.assertTrue(image.section(row['va']).executable)
        self.assertFalse(image.runtime_writable(row['va'], 512))
        for offset in (row['raw']-1, row['raw'], row['raw']+511):
            broken = bytearray(grown)
            broken[offset] ^= 1
            self.assertEqual(space.status(bytes(broken)), 'foreign')

    def test_directory_code_extension_preserves_features_and_executable_extent(self):
        requests = tuple(r for r in REQUESTS + LARGE if r[0] != space.DIRECTORY_CODE_OWNER)
        before, _ = space.apply(self.retail, requests)
        after, receipt = space.extend_scaleout(before, (space.DIRECTORY_CODE_REQUEST,))
        self.assertEqual(len(after), len(before))
        self.assertTrue(receipt['existing_feature_allocations_unchanged'])
        self.assertFalse(receipt['existing_allocations_unchanged'])
        self.assertEqual(receipt['directory_tail_reassigned_bytes'], 512)
        self.assertEqual(space.status(after), 'applied')
        for row in space.layout(before)['allocations']:
            if row['owner'] != space.DIRECTORY_OWNER:
                self.assertIn(row, space.layout(after)['allocations'])
                at, size = row['raw'], row['size']
                self.assertEqual(before[at:at+size], after[at:at+size])
    def test_corruption_and_resealed_unknown_bytes_refuse_before_mutation(self):
        offsets = [0x104, 0x108, 0x10C, 0x11C, 0x120, 0x14C, 0x150, 0x154,
                   0x178, 0x17C, space.META_COPY, space.SCALE_NAMES, space.DEBUG_COPY, space.LIB_COPY,
                   space.DIRECTORY + 12, space.SCALE_DIRECTORY, space.SCALE_DIRECTORY + 4095,
                   space.SCALE_DIRECTORY + 4096, space.SCALE3_FILE_SIZE - 1,  # b778-xs1: the v3 extent
                   space.DATA_RAW, space.EXT_FILE_SIZE]
        offsets += [space.META_START + i * 56 + field for i in range(space.SCALE_COUNT - space.COUNT)
                    for field in (0, 4, 8, 12, 16, 20, 24, 28, 32, 36)]
        for offset in offsets:
            bad = bytearray(self.grown)
            bad[offset] ^= 1
            original = bytes(bad)
            with self.subTest(offset=hex(offset)):
                self.assertEqual(space.status(bad), 'foreign')
                with self.assertRaises(ValueError):
                    space.apply(bad, REQUESTS + LARGE)
                self.assertEqual(bytes(bad), original)
        # Repinning the section SHA1 cannot bless a foreign owner byte.
        bad = bytearray(self.grown)
        bad[space.EXT_FILE_SIZE] ^= 1
        for section in XbeImage(bad).sections:
            bad[section.header+36:section.header+56] = space._digest(bad[section.raw:section.raw+section.raw_size])
        self.assertEqual(space.status(bad), 'foreign')
        for payload in (self.grown[:-1], self.grown + b'\0', self.grown[:4096]):
            self.assertEqual(space.status(payload), 'foreign')

    def test_every_page_and_child_is_recorded_in_manifest(self):
        recorder = Recorder(self.retail)
        recorder.observe(space, 'apply', self.retail, self.grown, self.receipt)
        spans = recorder.finish(self.grown)
        for reservation in space.reservations(self.grown):
            self.assertTrue(any(all(s[k] == reservation[k] for k in ('start', 'end', 'owner')) for s in spans), reservation)
        self.assertEqual(len([r for r in space.reservations(self.grown) if r['owner'] == space.OWNER]), 56)  # b780 pres2: the sprite scorebug's pool page; b779-hn1

    def test_music_both_orders_and_all_legacy_bytes_stay_identical(self):
        data = b'synthetic music metadata'
        first, _ = music.install(self.grown, data)
        first, _ = space.install_code(first, 'synthetic_scaleout', b'\x90' * LARGE[0][2])
        second, _ = space.install_code(self.grown, 'synthetic_scaleout', b'\x90' * LARGE[0][2])
        second, _ = music.install(second, data)
        self.assertEqual(first, second)
        self.assertEqual(music.unwrap(first)[1], data)
        self.assertEqual(space.status(music.unwrap(first)[0]), 'applied')
        self.assertEqual(music.install(first, data)[0], first)
        self.assertEqual(space.layout(first)['regions'][-1]['va'], music.VA)
        bad = bytearray(first); bad[music.RAW] ^= 1
        self.assertEqual(space.status(bad), 'foreign')
        for field in (0, 4, 8, 12, 16, 20, 24, 28, 32, 36):
            bad = bytearray(first)
            bad[space.scale_music_slots(first)[0] + field] ^= 1  # b778-ai8: v4 music slot (index 7)
            with self.subTest(field=field), self.assertRaises(ValueError):
                music.install(bad, data)
            with self.subTest(field=field), self.assertRaises(ValueError):
                music.unwrap(bad)

    def test_writer_growth_replay_and_rollback_on_both_write_stages(self):
        helper = PublicTests()
        legacy, _ = space.apply(self.retail, LEGACY_REQUESTS)
        helper._writer(self.retail, self.grown)
        helper._writer(legacy, self.grown)
        helper._writer(self.grown, legacy)
        helper._writer(self.retail, self.grown, 'payload')
        helper._writer(self.retail, self.grown, 'directory')
        helper._writer(self.grown, self.grown, 'payload')

    @unittest.skipUnless(importlib.util.find_spec('unicorn'), 'Unicorn absent: bounded x86 page execution requires unicorn')
    def test_synthetic_rx_pages_execute_and_write_rw(self):
        import unicorn as uc
        from unicorn import x86_const as x86
        layout = space.layout(self.grown)
        pages = [p for p in layout['pages'] if p['kind'] == 'code']
        # The beta-63 union fills every RW page (MyCareer M3 owns the last one), so the synthetic owner has no
        # writable request of its own; the emulated write lands in the M3 state page instead (emulated memory only).
        target = next(a['va'] for a in layout['allocations'] if a['owner'] == space.MYCAREER_M3_STATE_OWNER and a['kind'] == 'data')
        owner = next(a for a in layout['allocations'] if a['owner'] == 'synthetic_scaleout' and a['kind'] == 'code')
        # Execute the first and last eleven bytes of the remaining RX reservation.
        # Derive both addresses from the owner; neither assumes page alignment.
        owned_pages = [p for p in pages if p['va'] <= owner['va'] < p['va'] + 4096
                       or owner['va'] <= p['va'] < owner['va'] + owner['size']]
        self.assertGreaterEqual(len(owned_pages), 1)
        entries = [({'va': owner['va']}, 0x33333333), ({'va': owner['va'] + owner['size'] - 6}, 0xAAAAAAAA)]
        self.assertGreaterEqual(owned_pages[0]['va'], space.SCALE_RUNS[0][1])
        self.assertEqual(owned_pages[-1]['va'] - owned_pages[0]['va'], (len(owned_pages) - 1) * 4096)
        code = bytearray(b'\xcc' * owner['size'])
        for page, value in entries:
            at = page['va'] - owner['va']
            self.assertTrue(0 <= at <= owner['size'] - 6)
            code[at:at+6] = b'\xa3' + struct.pack('<I', target) + b'\xc3'     # mov [target], eax ; ret (b77-f4b: the owner is 16 bytes, two 11 byte stores no longer fit)
        grown, _ = space.install_code(self.grown, 'synthetic_scaleout', bytes(code))
        for page, value in entries:
            machine = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
            for p in layout['pages']:
                machine.mem_map(p['va'], 4096)
                machine.mem_write(p['va'], grown[p['raw']:p['raw']+4096])
                flags = XbeImage(grown).section(p['va']).flags
                perms = uc.UC_PROT_READ | (uc.UC_PROT_WRITE if flags & 1 else 0) | (uc.UC_PROT_EXEC if flags & 4 else 0)
                machine.mem_protect(p['va'], 4096, perms)
            stack, stop = 0x3000000, 0x3010000
            machine.mem_map(stack, 4096)
            machine.mem_map(stop, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            machine.mem_write(stack, struct.pack('<I', stop))
            machine.reg_write(x86.UC_X86_REG_ESP, stack)
            machine.reg_write(x86.UC_X86_REG_EBX, 0x12345678)
            machine.reg_write(x86.UC_X86_REG_EAX, value)
            writes = []
            machine.hook_add(uc.UC_HOOK_MEM_WRITE, lambda _m, _a, va, size, val, _d: writes.append((va, size, val)))
            machine.emu_start(page['va'], stop, count=4)
            self.assertEqual(machine.reg_read(x86.UC_X86_REG_EIP), stop)
            self.assertEqual(machine.reg_read(x86.UC_X86_REG_ESP), stack + 4)
            self.assertEqual(machine.reg_read(x86.UC_X86_REG_EBX), 0x12345678)
            self.assertEqual(writes, [(target, 4, value)])
            self.assertEqual(bytes(machine.mem_read(target, 4)), struct.pack('<I', value))


@unittest.skipUnless(RETAIL.is_file(), f'private USA retail XBE absent: {RETAIL}')
class RetailTests(unittest.TestCase):
    def test_runtime_scorebug_reader_accepts_scaleout_and_still_validates_xbe(self):
        from types import SimpleNamespace
        from mod_editor.core import nfl2k5_scorebug_ingame as scene, nfl2k5_scorebug_resources as art
        full = compose(RETAIL.read_bytes(), scaleout=True)[0]
        # Isolate the XBE-size boundary from the unrelated 128 MiB art compiler.
        # The real runtime XBE validator and descriptor-backed file reads run.
        blob = b"resource fixture"
        entries = {"default.xbe": SimpleNamespace(size=len(full), byte_offset=0),
                   "vc_53450030/0": SimpleNamespace(size=len(blob), byte_offset=len(full))}
        with tempfile.TemporaryDirectory() as temp:
            path = (Path(temp) / "fixture.iso").resolve()
            path.write_bytes(full + blob)
            with patch.object(scene.layout.xc, "parse_xdvdfs", return_value=(entries, None)), \
                 patch.object(scene, "PACK_SIZE", len(blob)), \
                 patch.object(art, "runtime_pack_status", return_value="applied") as resources:
                self.assertEqual(scene.runtime_image_status(path), "applied")
                # The reader receives a bounded PackView over the pack extent, probed with the
                # runtime's default profile: the S5 sprite collection.
                self.assertTrue(resources.called)
                self.assertEqual(resources.call_args.kwargs.get('probe'), scene.runtime_image_status.__kwdefaults__['probe'])
                self.assertEqual(resources.call_args.kwargs.get('probe'), 'sprite')
                bad = bytearray(full); bad[space.EXT_FILE_SIZE] ^= 1
                path.write_bytes(bad + blob)
                self.assertEqual(scene.runtime_image_status(path), "foreign")

    def test_special_before_after_scaleout_and_both_allocator_inputs(self):
        from mod_editor.core import nfl2k5_edge_rename as edge, nfl2k5_modern_positions as modern
        from mod_editor.core import nfl2k5_position_pools as pools, nfl2k5_depth_chart_rows as rows
        retail = RETAIL.read_bytes()
        prepared = retail
        for module in (edge, modern, pools):
            prepared = module.apply(prepared)[0]
        special_only = rows.apply(prepared)[0]
        first = rows.apply(space.apply(prepared, REQUESTS, scaleout=True)[0])[0]
        second = space.apply(special_only, REQUESTS, scaleout=True)[0]
        self.assertEqual(first, second)
        self.assertEqual(rows.status(first), 'applied')
        self.assertEqual(first[storage.RETAIL_RAW:storage.FILE_SIZE],
                         special_only[storage.RETAIL_RAW:storage.FILE_SIZE])

    def test_full_legacy_owner_union_large_owner_both_orders_and_retained_hooks(self):
        retail = RETAIL.read_bytes()
        legacy, _ = compose(retail)
        first, _ = compose(retail, scaleout=True, extra_requests=LARGE)
        second, _ = compose(retail, reverse=True, scaleout=True, extra_requests=LARGE)
        self.assertEqual(first, second)
        old = {(a['owner'], a['kind']): a for a in space.layout(legacy)['allocations']}
        for a in space.layout(first)['allocations']:
            if (a['owner'],a['kind']) == ('nfl2k5_scorebug_runtime','code'):
                from mod_editor.core import nfl2k5_scorebug_runtime as runtime
                # S5 is a terminal scale owner: a different request union moves
                # its RX allocation. Verify its regenerated code at that VA.
                # b780 pres2: the 6,336-byte sprite lands whole in the pool (first, behind the directory page) in both
                # unions, so the larger union no longer moves it; its code is still regenerated at that VA.
                self.assertGreaterEqual(a['va'],space.POOL_VA)
                state=old[a['owner'],'data']['va']
                self.assertEqual(first[a['raw']:a['raw']+a['size']],runtime.code_for(a['va'],state)[0])
            elif a['owner'] in space.LEGACY_OWNERS:
                self.assertEqual(a, old[a['owner'], a['kind']])
                self.assertEqual(first[a['raw']:a['raw']+a['size']], legacy[a['raw']:a['raw']+a['size']])
        self.assertEqual(first[0xA10:space.META_COPY], legacy[0xA10:space.META_COPY])
        from mod_editor.core import nfl2k5_dynamic_kickoff_relocated as kickoff
        self.assertEqual(kickoff.status(first), 'applied')
        self.assertEqual(kickoff.apply(first)[0], first)


if __name__ == '__main__':
    unittest.main()
