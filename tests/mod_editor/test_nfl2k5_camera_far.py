"""Far selection: public fail-closed fixture and bounded private USA CPU proofs."""
from __future__ import annotations

from contextlib import ExitStack
from unittest.mock import patch
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_camera as c
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core import nfl2k5_bump_strength as strength
from tests.mod_editor.test_nfl2k5_xbe_space import synthetic as space_fixture
from tests.mod_editor import test_nfl2k5_widescreen_polish as wide_fixture

XBE = Path(os.environ.get('NFL2K5_RETAIL_EXTRACTION',
    '/media/noah/Storage/for codex 1.0/extracted')) / 'ESPN NFL 2K5 (USA)/default.xbe'
try:
    import unicorn as u
    from unicorn import x86_const as r
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32
except ImportError:
    u = r = Cs = None


def repin(buf):
    for s in strength._sections(buf):
        buf[s.header_offset+36:s.header_offset+56] = strength.section_digest(buf, s)
    return bytes(buf)


def fixture():
    """12 MB maximum: allocator header fixture with invented mapped spans."""
    buf = bytearray(space_fixture())
    for at, va in space.DEBUG_POINTERS:
        struct.pack_into('<I', buf, at, va)
    struct.pack_into('<II', buf, 0x178, 0x10994, 1)
    for index in range(21):
        off = space.TABLE + index * 56
        if index == 0:
            flags, va, raw, size = 0x16, 0x11000, 0x1000, 0x300000
        elif index == 1:
            flags, va, raw, size = 3, 0x4E3AE0, 0x301000, 0x60000
        elif index == 3:
            flags, va, raw, size = 3, 0xA69980, 0x361000, 0x20000
        elif index == 4:
            flags, va, raw, size = 2, 0xE60320, 0x381000, 0x10000
        else:
            flags, va, raw, size = 3, 0xC00000 + index*0x1000, 0x400000+index*0x1000, 4
        struct.pack_into('<5I', buf, off, flags, va, size, raw, size)
    spans = [(va, before) for va, before in c.HOOKS.values()] + list(c.CONTEXT_PINS)
    # The fresh-profile default site is retail Standard and no longer a hook; keep it in the fixture.
    spans.append((c.OPTION_DEFAULT_SITE_VA, c.RETAIL_OPTION_DEFAULT))
    spans += [(va, c.RETAIL_DESCRIPTORS[s]) for s, va in c.STANDARD_DESCRIPTORS.items()]
    spans += [(va, c.FAR_RETAIL_DESCRIPTORS[s]) for s, va in c.FAR_DESCRIPTORS.items()]
    document = json.loads((ROOT / 'tests/fixtures/nfl2k5_camera_context.v2.json').read_text())
    spans += [(int(row['va'], 0), bytes.fromhex(row['bytes'])) for row in document['spans']]
    document = json.loads((ROOT / 'tests/fixtures/nfl2k5_camera_context.v5.json').read_text())
    spans += [(int(row['va'], 0), bytes.fromhex(row['bytes'])) for row in document['spans']]
    for va, raw in spans:
        off = c._offset(buf, va)
        buf[off:off+len(raw)] = raw
    return repin(buf)


class CameraPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = fixture()
        from mod_editor.core import nfl2k5_depth_chart_storage as special
        cls.pins = ExitStack()
        cls.addClassCleanup(cls.pins.close)
        for module, name, value in (
            (space, "DEBUG_SHA256", space._sha(cls.retail[space.DEBUG_START:space.DEBUG_END])),
            (space, "LIB_SHA256", space._sha(cls.retail[space.LIB_START:space.LIB_END])),
            (space, "METADATA_SHA256", space._sha(cls.retail[space.META_START:space.META_END])),
            (space, "GEOMETRY_SHA256", space._sha(b"".join(cls.retail[space.TABLE+i*56:space.TABLE+i*56+36] for i in range(22)))),
            (special, "RETAIL_CONTENT_SHA256", space._sha(bytes(special.RETAIL_SIZE))),
        ):
            cls.pins.enter_context(patch.object(module, name, value))
        cls.patched, cls.receipt = c.apply(cls.retail)

    def test_replay_exact_receipts_and_paired_recipients(self):
        self.assertEqual(c.status(self.retail), 'retail')
        self.assertEqual(c.status(self.patched), 'applied')
        self.assertEqual(c.detect_preset(self.patched), 'far_look')
        again, receipt = c.apply(self.patched)
        self.assertEqual(again, self.patched)
        self.assertEqual(receipt['changed_bytes'], 0)
        self.assertTrue(receipt['experimental'])
        self.assertFalse(receipt['runtime_witnessed'])
        self.assertEqual(c.option_default_status(again), 'standard')
        self.assertNotEqual(c.read_standard(again), c.read_standard(self.retail))
        self.assertEqual(c.read_preset_table(again)[:7], c.read_preset_table(self.retail)[:7])
        self.assertEqual(len(self.receipt['edits']), 52)   # b82: five places for games without a person
        for edit in self.receipt['edits']:
            off, size = int(edit['file_offset'], 0), edit['size']
            self.assertEqual(again[off:off+size], bytes.fromhex(edit['after']))
            self.assertEqual(hashlib.sha256(again[off:off+size]).hexdigest(), edit['after_sha256'])
        for addresses, templates, values in (
                (c.STANDARD_DESCRIPTORS,c.RETAIL_DESCRIPTORS,c.STANDARD_VALUES),
                (c.STANDARD_SPECIAL_DESCRIPTORS,c.STANDARD_SPECIAL_BYTES,c.STANDARD_SPECIAL_VALUES),
                (c.FAR_DESCRIPTORS,c.FAR_RETAIL_DESCRIPTORS,c.PRESETS[c.DEFAULT_PRESET])):
            for state, va in addresses.items():
                before, after = templates[state], c._read(again,va,80)
                row = c.decode_descriptor(after)
                self.assertEqual((row['target'], row['fov'], row['offset']), values[state])
                for start, end in ((0,16),(28,32),(36,48),(60,80)):
                    self.assertEqual(before[start:end], after[start:end])
        for s in strength._sections(again):
            self.assertEqual(again[s.header_offset+36:s.header_offset+56], strength.section_digest(again,s))

    def test_standard_keeps_retail_far_eye_with_raised_pitch_and_far_presnap_exact(self):
        from tools.nfl2k5_camera_far_proof import PRIOR_FAR_VALUES
        for state, (target,lens,offset) in c.STANDARD_VALUES.items():
            old_target, _, old_offset = c.FAR_RETAIL_VALUES[state]
            for a,b in zip((t+o for t,o in zip(target,offset)),
                           (t+o for t,o in zip(old_target,old_offset))):
                self.assertAlmostEqual(a,b,places=3)
            far_offset = c.PRESETS['far_look'][state][2]
            self.assertAlmostEqual(offset[1]/-offset[2],far_offset[1]/-far_offset[2],places=6)
            self.assertEqual(lens,28)
        for state in set(c.FAR_DESCRIPTORS)-{15}:
            self.assertEqual(c._read(self.patched,c.FAR_DESCRIPTORS[state],80),
                c.descriptor_bytes(c.FAR_RETAIL_DESCRIPTORS[state],PRIOR_FAR_VALUES[state]))

    def test_all_58_recipients_and_other_six_rows_preserve_declared_boundaries(self):
        table=c.read_preset_table(self.retail)
        modified=set(c.STANDARD_DESCRIPTORS.values())|set(c.STANDARD_SPECIAL_DESCRIPTORS.values())|set(c.FAR_DESCRIPTORS.values())
        for row in range(8):
            for state, (_,va) in enumerate(table[row]):
                with self.subTest(row=row,state=state):
                    before=c._read(self.retail,va,80);after=c._read(self.patched,va,80)
                    self.assertEqual(before!=after,va in modified)
                    if row>1: self.assertEqual(before,after)

    def test_every_partial_install_foreign_context_and_old_version_refuses(self):
        # Allocate first so only this owner's sites vary, with valid digests.
        allocated = space.apply(self.retail, c.REQUESTS, scaleout=True)[0]
        for label, off, before, after in c._sites(allocated, c.DEFAULT_PRESET):
            for base, value in ((allocated, after), (self.patched, before)):
                with self.subTest(label=label, base_applied=base is self.patched):
                    buf = bytearray(base); buf[off:off+len(value)] = value
                    mixed = repin(buf)
                    self.assertEqual(c.status(mixed), 'foreign')
                    with self.assertRaises(c.CameraPatchError): c.apply(mixed)
        for va, pin in c.CONTEXT_PINS:
            buf = bytearray(self.retail); buf[c._offset(buf,va)] ^= 1
            with self.assertRaises(c.CameraPatchError): c.apply(repin(buf))
        buf = bytearray(self.retail)
        for state, va in c.STANDARD_DESCRIPTORS.items():
            off = c._offset(buf,va)
            buf[off:off+80] = c.descriptor_bytes(c.RETAIL_DESCRIPTORS[state],c.FAR_RETAIL_VALUES[state])
        with self.assertRaises(c.CameraPatchError): c.apply(repin(buf))
        # r63-camera-far had these same selection wrappers but retail Standard,
        # native pass stores/caps and the wider state-15 descriptor.
        from tools.nfl2k5_camera_far_proof import PRIOR_FAR_VALUES
        buf=bytearray(self.patched)
        for label,off,before,_after in c._sites(self.patched,c.DEFAULT_PRESET):
            if label.startswith('standard_state_') or label in (
                    'standard_pass_zoom','far_pass_zoom','standard_live_cap','far_live_cap'):
                buf[off:off+len(before)]=before
        off=c._offset(buf,c.FAR_DESCRIPTORS[15])
        buf[off:off+80]=c.descriptor_bytes(c.FAR_RETAIL_DESCRIPTORS[15],PRIOR_FAR_VALUES[15])
        with self.assertRaisesRegex(c.CameraPatchError,'rebuild from retail'): c.apply(repin(buf))
        self.assertEqual(c.status(b'bad'), 'foreign')

    def test_named_variant_is_exact_and_cannot_mix(self):
        p, _ = c.apply(self.retail, 'broadcast_wide')
        self.assertEqual(c.detect_preset(p), 'broadcast_wide')
        self.assertEqual(c.apply(p,'broadcast_wide')[0],p)
        with self.assertRaises(c.CameraPatchError): c.apply(p)

    def test_sealed_union_without_camera_refuses(self):
        allocated = space.apply(self.retail,(('other','code',16,16),),scaleout=True)[0]
        with self.assertRaisesRegex(c.CameraPatchError,'sealed owner union'): c.apply(allocated)


@unittest.skipUnless(XBE.is_file() and u is not None, 'private USA XBE, Capstone or Unicorn absent')
class SelectionProofTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if XBE.stat().st_size != 11948032:
            raise unittest.SkipTest('expected the 11,948,032-byte pinned USA XBE')
        cls.retail = XBE.read_bytes()
        if hashlib.sha256(cls.retail).hexdigest() != '73105b17a3161c546fea792a1c84ce37f9966a67c416f474cdbfab74b911a4a9':
            raise unittest.SkipTest('private XBE is not the pinned USA executable')
        cls.patched, cls.receipt = c.apply(cls.retail)
        cls.alloc = c.allocation(cls.patched)

    def machine(self, payload=None):
        helper = wide_fixture.RetailExecutionTests()
        payload = self.patched if payload is None else payload
        uc = helper.load(payload)
        # The existing renderer fixture maps retail only; add the owned pages.
        if space.status(payload) == 'applied':
            from tools.nfl2k5_camera_broadcast_proof import map_owned
            map_owned(uc, payload)
        return helper, uc

    @staticmethod
    def put(uc,va,*values): uc.mem_write(va,struct.pack('<'+'I'*len(values),*values))
    @staticmethod
    def get(uc,va): return struct.unpack('<I',uc.mem_read(va,4))[0]

    def stub(self, uc, mapping):
        """Only declared peripheral calls are stubbed; wrappers/setters run native."""
        def intercept(machine, address, size, _):
            if address not in mapping: return
            value, pop = mapping[address]
            sp = machine.reg_read(r.UC_X86_REG_ESP)
            self.put(machine,wide_fixture.RetailExecutionTests.AUX,address)
            machine.reg_write(r.UC_X86_REG_EAX,value)
            machine.reg_write(r.UC_X86_REG_EIP,self.get(machine,sp))
            machine.reg_write(r.UC_X86_REG_ESP,sp+4+pop)
        return uc.hook_add(u.UC_HOOK_CODE,intercept)

    def test_fresh_default_preserves_other_settings(self):
        for payload, expected in ((self.retail,0),(self.patched,0)):
            h,uc = self.machine(payload)
            # Execute the full initializer; stub unrelated settings/audio helpers.
            targets = {}
            for i in Cs(CS_ARCH_X86,CS_MODE_32).disasm(c._read(payload,0xE3B90,0x228),0xE3B90):
                if i.mnemonic == 'call': targets[int(i.op_str,0)] = (0,4 if int(i.op_str,0)==0xE3120 else 0)
            self.stub(uc,targets)
            h.execute(uc,0xE3B90)
            self.assertEqual(self.get(uc,c.OPTION_GLOBAL_VA),expected)
            self.assertEqual(tuple(self.get(uc,c.OPTION_GLOBAL_VA+n) for n in (4,8,12,16,20,24)),
                             (1,0,0,0x3F800000,0x3F000000,0x42C80000))

    def test_saved_settings_import_overrides_only_index_and_preserves_source(self):
        h,uc = self.machine()
        for selected in (0,1,2,3,4,5,6,7,0xFFFFFFFF):
            original = bytearray((i*13+7)%256 for i in range(0x2e0))
            struct.pack_into('<I',original,0x70,selected)
            uc.mem_write(h.SRC,bytes(original))
            expected = bytearray(original); struct.pack_into('<I',expected,0x70,c.STANDARD_ROW)
            for call in (0x16D1D4,0x16E7B1,0x16E864):
                h.execute(uc,call,ecx=h.SRC,at_call=True,stop=call+5)
                self.assertEqual(bytes(uc.mem_read(0xE5FF80,0x2e0)),bytes(expected))
                self.assertEqual(bytes(uc.mem_read(h.SRC,0x2e0)),bytes(original))
                self.assertEqual(uc.reg_read(r.UC_X86_REG_EAX),0xE5FF80)
                self.assertEqual(uc.reg_read(r.UC_X86_REG_ESP),h.STACK)
            # Replay/temporary settings restores must retain the session choice.
            h.execute(uc,0xE2E20,ecx=h.SRC)
            self.assertEqual(bytes(uc.mem_read(0xE5FF80,0x2e0)),bytes(original))

    def test_game_entry_resets_all_modes_then_options_and_frames_keep_session_choice(self):
        h,uc = self.machine()
        stubs = {0x771F0:(1,0),0xE3B20:(0,0),0x626A0:(0,0),0x5E1B0:(0,0),
                 0x5F460:(0,0),0x91390:(0,0),0xAC420:(0,0),0xABF60:(0,0),
                 0xA5620:(0,4),0x2C6800:(0,0),0x5F710:(0,0),0x627C0:(0,0),
                 0xA54F0:(0,0)}
        self.stub(uc,stubs)
        for mode in range(10):
            for old in range(8):
                self.put(uc,0xE5FF80,mode);self.put(uc,c.OPTION_GLOBAL_VA,old)
                self.put(uc,0xB665F0,old);self.put(uc,0xB665E0,1)
                # Actual common game-entry call, through the full camera init.
                # Only its peripheral reset/random-camera helpers are stubbed.
                h.execute(uc,0x64991,at_call=True,stop=0x64996)
                self.assertEqual((self.get(uc,c.OPTION_GLOBAL_VA),self.get(uc,0xB665F0)),(0,0))
            for choice in c.MENU_ROWS:
                self.put(uc,0xB616C0,0)
                h.execute(uc,0x2C6960,ecx=choice,edx=1)
                h.execute(uc,0xA5490)
                self.assertEqual((self.get(uc,c.OPTION_GLOBAL_VA),self.get(uc,0xB665F0)),(choice,choice))
            # Next new game discards the previous session choice.
            h.execute(uc,0xA55EB)
            self.assertEqual(self.get(uc,0xB665F0),0)
        stubs[0x771F0] = (0,0)
        self.put(uc,0xB665F0,7);self.put(uc,c.OPTION_GLOBAL_VA,1)
        h.execute(uc,0xA5490)
        self.assertEqual(self.get(uc,0xB665F0),1)

    def test_native_active_row_indexes_all_87_recipients_in_each_aspect(self):
        from mod_editor.core import nfl2k5_widescreen as wide
        table=c.read_preset_table(self.patched)
        for aspect in ('4:3',*wide.ASPECTS):
            payload=self.patched if aspect=='4:3' else wide.apply(self.patched,aspect)[0]
            h,uc = self.machine(payload)
            self.put(uc,0xE5FFF4,1,0,0)
            for row in (c.STANDARD_ROW,c.FAR_ROW,c.BROADCAST_ROW):
                for state in range(29):
                    self.put(uc,0xB665F0,row)
                    self.put(uc,c.OPTION_GLOBAL_VA,row)   # b82: row 7 is Broadcast while it is the choice
                    uc.reg_write(r.UC_X86_REG_EAX,self.get(uc,0xB665F0))
                    uc.reg_write(r.UC_X86_REG_ESI,state)
                    uc.reg_write(r.UC_X86_REG_EBX,0x3F800000)
                    # All states reach their declared descriptor. Presentation
                    # scene callbacks require real scene objects, so this full
                    # table census stops at the copier's call boundary.
                    h.execute(uc,0xA572D,stop=0xA573C)
                    self.assertEqual(uc.reg_read(r.UC_X86_REG_EDX),table[row][state][1])
                    if state in (c.BROADCAST_STATES if row == c.BROADCAST_ROW else c.FAR_DESCRIPTORS):
                        h.execute(uc,0xA573C,at_call=True,stop=0xA5741)
                        copied=bytes(uc.mem_read(0xA82D30,80))
                        self.assertEqual(copied,c._read(payload,table[row][state][1],80))

    def test_native_geometry_clearance_and_widescreen_y_invariance(self):
        from tools.nfl2k5_camera_far_proof import prove
        proof = prove(self.retail)
        self.assertEqual(len(proof['rows']),480)
        self.assertEqual(len(proof['descriptor_inventory']),58)
        reference = {}
        for row in proof['rows']:
            if row['build']=='new' and row['state']==9:
                self.assertGreater(row['focus_clearance_px'],90 if row['preset_row']==0 else 159)
            key=(row['build'],row['preset_row'],row['state'],row['direction'],row['pass_zoom'],row['live_updates'])
            y=[point[1] for point in row['points_640x480'].values()]
            if row['aspect']=='4:3': reference[key]=y
            else:
                for before,after in zip(reference[key],y): self.assertAlmostEqual(before,after,places=3)
            if row['build']=='new' and row['state']==15:
                self.assertEqual(row['metrics']['lens_word'],28)
                for sample in row['receiver_samples']:
                    x,y=sample['screen_640x480']
                    self.assertTrue(0<x<640 and 0<y<381,(key,sample))
        lookup={(v['build'],v['preset_row'],v['aspect'],v['direction'],v['state'],v['pass_zoom'],v['live_updates']):v
                for v in proof['rows']}
        for row in proof['rows']:
            if row['build']!='new': continue
            aspect,direction=row['aspect'],row['direction']
            def get(build,preset,state,zoom=0,updates=0):
                return lookup[build,preset,aspect,direction,state,zoom,updates]['metrics']['focus_distance_cm']
            if row['state'] in (15,16):
                retail_delta=max(0,get('retail',1,row['state'],row['pass_zoom'],row['live_updates'])-get('retail',1,9))
                new_delta=row['metrics']['focus_distance_cm']-get('new',row['preset_row'],9)
                self.assertLessEqual(new_delta,retail_delta+0.002)
                self.assertLessEqual(new_delta,125.0)  # tighter product bound, including native growth overshoot
            if row['state'] in c.FAR_DESCRIPTORS and not(row['pass_zoom'] or row['live_updates']):
                expected=(c.STANDARD_VALUES if row['preset_row']==0 else c.PRESETS['far_look'])[row['state']]
                decoded=row['descriptor_after_setup']
                self.assertEqual((decoded['target'],decoded['fov'],decoded['offset']),expected)

    def test_native_pass_zoom_human_gates_and_live_lag_reset_paths(self):
        from tools.nfl2k5_camera_far_proof import Projection, GAME_CAMERA
        for preset, descriptors, callback in ((0,c.STANDARD_DESCRIPTORS,0xA4A50),(1,c.FAR_DESCRIPTORS,0xA4C30)):
            p=Projection(self.patched)
            h,uc=p.h,p.uc
            for controlled in (False,True):
                for zoom in (0,1):
                    decoded=p.setup(descriptors[15],zoom=zoom,controlled=controlled)
                    override=zoom and (controlled or preset==1)
                    expected=c.PASS_ZOOM_VALUES[preset] if override else (
                        (c.STANDARD_VALUES if preset==0 else c.PRESETS['far_look'])[15][2][1],
                        (c.STANDARD_VALUES if preset==0 else c.PRESETS['far_look'])[15][2][2],
                        (c.STANDARD_VALUES if preset==0 else c.PRESETS['far_look'])[15][0][2])
                    self.assertEqual((*decoded['offset'][1:],decoded['target'][2]),expected)
            for direction in (1,-1):
                p.setup(descriptors[16],direction=direction)
                initial=bytes(uc.mem_read(GAME_CAMERA+0x3F0,80))
                # Each native blocking predicate prevents growth.
                for blocked in (0x64BE0,0x887D0):
                    p.predicates[blocked]=1
                    h.execute(uc,callback,ecx=GAME_CAMERA)
                    self.assertEqual(bytes(uc.mem_read(GAME_CAMERA+0x3F0,80)),initial)
                    p.predicates[blocked]=0
                self.put(uc,0xE5FC00,0)
                h.execute(uc,callback,ecx=GAME_CAMERA)
                self.assertEqual(bytes(uc.mem_read(GAME_CAMERA+0x3F0,80)),initial)
                p.actors(direction=direction)
                self.put(uc,0xB6176C,1)
                uc.mem_write(0xB61738,struct.pack('<f',0.2))
                h.execute(uc,callback,ecx=GAME_CAMERA)
                self.assertEqual(self.get(uc,GAME_CAMERA+0x3F8),0x4F03E4)
                uc.mem_write(0xB61738,struct.pack('<f',0.4))
                h.execute(uc,callback,ecx=GAME_CAMERA)
                self.assertEqual(self.get(uc,GAME_CAMERA+0x3F8),0x4F0380)
                self.assertEqual(self.get(uc,0xB6176C),0)
                # Crossing native reset threshold restores the revised live
                # record, then throw -> catch reinstalls the correct recipient.
                p.actors(direction=direction,actor_z=5000*direction)
                h.execute(uc,callback,ecx=GAME_CAMERA)
                self.assertEqual(bytes(uc.mem_read(GAME_CAMERA+0x3F0,80)),
                                 c._read(self.patched,descriptors[16],80))
                for state in (15,13,17,18,19,9):
                    p.setup(descriptors[state],direction=direction)

    def test_release_transition_selects_pass_state_before_native_camera_lookup(self):
        h,uc=self.machine()
        for kind, expected in ((3,13),(6,14),(0,15),(1,15),(2,15),(4,15)):
            self.put(uc,0xE602BC,kind)
            h.execute(uc,0x9FFB6,stop=0x9FFD6)
            self.assertEqual(uc.reg_read(r.UC_X86_REG_ECX),expected)
            self.put(uc,0xB61704,0)
            self.put(uc,0xB616C0,9)
            h.execute(uc,0x89260,ecx=expected,stop=0x892A6)
            self.assertEqual(self.get(uc,0xB616C0),expected)

    def test_camera_manifest_tracks_final_allocation_and_recognizes_only_recorded_preset(self):
        from mod_editor.core.nfl2k5_cave_manifest import Recorder
        from mod_editor.core.nfl2k5_cave_oracle import DEFAULT_MANIFEST, ReservationManifest, XbeImage
        from tests import nfl2k5_allocator_stack as stack
        manifest=ReservationManifest.load(Path(os.environ.get('NFL2K5_CAVE_MANIFEST', DEFAULT_MANIFEST)),
                                         XbeImage(self.retail))
        seed=space.apply(self.retail,stack.REQUESTS,scaleout=True)[0]
        seed=stack.music.apply(seed,song_records=stack.SONGS)[0]
        projected=stack.manifest_for_allocated_union(manifest,self.retail,seed)
        current=c.allocation(seed)
        for span in projected.document['spans']:
            if span['owner']==c.OWNER and int(span['start'],0)>=space.CODE_VA:
                allocations = (c.allocation(seed), c.allocation(seed, 'read_only'))
                self.assertTrue(any(a['va']<=int(span['start'],0)<int(span['end'],0)<=a['va']+a['size']
                                    for a in allocations))
        obsolete=[s for s in manifest.document['spans'] if s['owner']==c.OWNER and
                  s['basis']=='declared edit: owned_camera_wrappers' and
                  not any(a['owner']==c.OWNER and a['va']==int(s['start'],0)
                          for a in manifest.document['allocator_layout']['allocations'])]
        for span in obsolete:
            for change in (dict(start=hex(int(span['start'],0)+1)),dict(size=63),dict(owner='foreign_camera')):
                document={**manifest.document,'spans':[{**span,**change}]}
                with self.assertRaisesRegex(AssertionError,'unrecognized'):
                    stack.manifest_for_allocated_union(ReservationManifest(document,XbeImage(self.retail)),self.retail,seed)
        recorder=Recorder(self.retail)
        recorder.wrapper(c,'apply')(self.retail)
        # Simulate the recorder's second, larger owner union without disc I/O.
        seed=recorder.wrapper(space,'apply')(self.retail,stack.REQUESTS,scaleout=True)[0]
        seed=recorder.wrapper(stack.music,'apply')(seed,song_records=stack.SONGS)[0]
        result=recorder.wrapper(c,'apply')(seed)[0]
        self.assertFalse([s for s in recorder.spans if s['owner']==c.OWNER and
                          int(s['start'],0)>=space.CODE_VA])
        named=[s for s in recorder.finish(result) if s['owner']==c.OWNER and
               int(s['start'],0)>=space.CODE_VA]
        self.assertEqual(len(named),2)
        self.assertEqual({(int(s['start'],0),s['size']) for s in named},
                         {(a['va'],a['size']) for a in (current,c.allocation(seed,'read_only'))})
        self.assertEqual(c.status(result),'applied')

    def test_mycareer_uses_options_for_the_session_when_camera_patch_is_selected(self):
        from mod_editor.core import nfl2k5_my_career as career
        from tests.nfl2k5_my_career_fixture import Machine, prepared
        save,setup,_=prepared()
        seed=space.apply(self.retail,c.REQUESTS+career.REQUESTS,scaleout=True)[0]
        first=c.apply(career.apply(seed,setup=setup)[0])[0]
        second=career.apply(c.apply(seed)[0],setup=setup)[0]
        self.assertEqual(first,second)
        machine=Machine(first,save,career.read_setup(setup))
        machine.activate()
        machine.stub(0x771F0,lambda:machine.ret(1))
        machine.stub(0xA5620,lambda:machine.ret(pop=4))
        machine.stub(0x2C6800,lambda:machine.ret())
        machine.put(0xB665F0,7)
        machine.call(0xA55EB)
        self.assertEqual(machine.get(0xB665F0),0)
        for choice in c.MENU_ROWS:
            machine.put(0xB616C0,0)
            machine.call(0x2C6960,ecx=choice,edx=1)
            machine.call(0xA5490)
            self.assertEqual(machine.get(0xB665F0),choice)

    def test_buildplan_existing_camera_flag_produces_the_same_xbe(self):
        from mod_editor.core import mod_build
        with tempfile.TemporaryDirectory(prefix='camera-far-') as temp:
            directory=Path(temp).resolve()
            source=directory/'default.xbe';target=directory/'camera.xbe'
            source.write_bytes(self.retail)
            receipt=mod_build.build(mod_build.BuildPlan(str(source),str(target),camera=True,
                name='Far selection',notes='EXPERIMENTAL / UNWITNESSED'))
            # Since eba400864 (12/03) every build also applies the b81 text fit (fixed clipped-text strings in .string_,
            # no option; TextFitWiringTests in test_b81_ui_text_stream pins it in throw_tuning._apply_all). So a
            # camera-only plan is exactly the direct camera patch plus that fit and, without SportsCenter news, the trade
            # story's repair (nfl2k5_trade_story_guard), and nothing else.
            from mod_editor.core import nfl2k5_b81_text_fit as b81_text_fit, nfl2k5_trade_story_guard as trade_story
            self.assertEqual(target.read_bytes(),trade_story.apply(b81_text_fit.apply(self.patched)[0])[0])
            fit=next(step['b81_text_fit_patch'] for step in receipt['steps'] if 'b81_text_fit_patch' in step)
            self.assertEqual((fit['status'],fit['upgraded_from']),('applied','retail'))
            self.assertGreater(fit['changed_bytes'],0)
            self.assertEqual(source.read_bytes(),self.retail)
            # camera rides the final grown pass with the allocator, so its receipt is on that step
            self.assertEqual(next(step['camera'] for step in receipt['steps'] if 'camera' in step),'applied')
            self.assertEqual(mod_build.inspect(target)['camera'],'applied')



if __name__ == '__main__': unittest.main()
