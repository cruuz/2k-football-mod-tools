"""Native decoder allocation checks and block-number handoff through Studio writers."""
from pathlib import Path
import hashlib
import importlib
import json
import os
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import nfl_txtr as tx
import nfl_vc_lz_fill as fill
from mod_editor.core import nfl2k5_modern_venues_2026 as mv
from mod_editor.core import nfl2k5_modern_metlife as ml
from mod_editor.core import nfl2k5_usbank_model as um
from mod_editor.core import nfl2k5_lucas_oil_model as lm
from mod_editor.core import nfl2k5_playoff_field_art as playoff


class NativeChecks(unittest.TestCase):
    def test_final_flag_read_fails_even_with_scratch(self):
        expected = b'abc' * 10
        stream = fill.serialize(30, 3, 10, [('L', b) for b in b'abc'] + [('M', 3, 3), ('M', 6, 6), ('M', 6, 6), ('M', 6, 6), ('M', 6, 6)])
        for scratch in (0, 16, 128):
            with self.subTest(scratch=scratch):
                self.assertLessEqual(tx.minimum_vc_lz_overlap_scratch(stream, len(stream), len(expected)), scratch)
                with self.assertRaisesRegex(tx.TxtrError, 'read outside'):
                    tx.check_vc_lz_native(stream, len(stream), scratch, expected)
                padded = stream + b'\0'
                tx.check_vc_lz_native(padded, len(padded), max(scratch, 16), expected)

    def test_last_match_also_fetches_flag(self):
        expected = b'abcdefgabc'
        stream = fill.serialize(10, 3, 10, [('L', b) for b in b'abcdefg'] + [('M', 7, 3)])
        with self.assertRaisesRegex(tx.TxtrError, 'read outside'):
            tx.check_vc_lz_native(stream, len(stream), 16, expected)
        tx.check_vc_lz_native(stream + b'\0', len(stream) + 1, 16, expected)

    def test_exact_output_and_alias_are_checked(self):
        expected = bytes(range(64)) * 16
        stream = tx.compress_vc_lz(expected)[0]
        padded = stream + bytes(17)
        tx.check_vc_lz_native(padded, len(padded), 32, expected)
        with self.assertRaises(tx.TxtrError):
            tx.check_vc_lz_native(padded, len(padded), 32, b'x' * len(expected))

    def test_grown_literal_scene_reserves_the_complete_input_allocation(self):
        from mod_editor.core import nfl2k5_scne_builder as sb
        expected=bytes(range(120))
        span,info=sb.compressed_chunk('SCNE',expected,0,len(expected),stream_tag=3,offset_bits=10,optimal=False)
        chunk=tx.parse_chunks(span)[0]
        tx.check_vc_lz_native(span[32:],chunk.stored_size,chunk.overlap_scratch_bytes,expected)
        self.assertGreaterEqual(chunk.system_bytes+chunk.video_bytes+chunk.overlap_scratch_bytes,chunk.stored_size)

    def test_fitters_reject_an_unsafe_first_candidate(self):
        from unittest.mock import patch
        from mod_editor.core import nfl2k5_modern_color as colour
        expected = bytes(range(64)) * 32
        stream = tx.compress_vc_lz(expected, offset_bits=10)[0]
        stored = (len(stream) + 1023) & ~15
        span = tx.HEADER.pack(b'SCNE', stored, 0, len(expected), tx.COMPRESSED_SENTINEL, 16, 0, 0) + stream + bytes(stored-len(stream))
        real = tx.check_vc_lz_native
        accepted = []
        def reject_once(*args):
            if not accepted:
                accepted.append(False)
                raise tx.TxtrError('native synthetic rejection')
            result = real(*args)
            accepted.append(True)
            return result
        for fitter in (colour.fit_fixed_span, ml.fit_span):
            accepted.clear()
            with patch.object(tx, 'check_vc_lz_native', side_effect=reject_once):
                result, _ = fitter(span, expected)
            self.assertGreater(len(accepted), 1)
            real(result[32:], stored, 16, expected)


def _team_field_models():
    """{module name: module} of every stadium model that takes a club's field pictures from the art folder"""
    out = {}
    for path in sorted((mv.ROOT/'mod_editor/core').glob('nfl2k5_*_model.py')):
        if '\nTEAM_FIELD = ' in path.read_text(encoding='utf-8'):
            out[path.stem] = importlib.import_module('mod_editor.core.'+path.stem)
    return out


class NumberContract(unittest.TestCase):
    def test_each_listed_home_has_its_own_pinned_real_numbers(self):
        doc = json.loads((mv.DATA_DIR/'numbers/manifest.json').read_text())
        self.assertEqual(doc['venues'], dict(s00='ARI', s06='CIN', s07='DAL', s11='IND', s12='JAX', s14='MIA', s15='MIN',
                                             s16='NE', s20='LV', s21='PHI', s22='PIT', s25='SF', s26='SEA', s28='TEN',
                                             s29='WAS', s30='CLE', s37='HOU'))
        self.assertEqual(sorted(i['venue'] for i in doc['items']), sorted(doc['venues']))
        seen = set()
        for prefix in doc['venues']:
            item, = mv.default_numbers(prefix)
            self.assertEqual((item['key'], item['layer'], item['size']), ('numbers','full',[256,256]))
            self.assertEqual(playoff.has_whole_zero(item['rgba'], prefix), prefix in ('s28','s37'))
            seen.add(item['sha256'])
        self.assertEqual(len(seen), len(doc['venues']) - 1)      # San Francisco and Miami paint one serif set
        for prefix in ('s13','s18','s19','a06','a48','s40'):
            self.assertEqual(mv.default_numbers(prefix), [])

    def test_only_a_home_listed_with_a_whole_zero_gets_one(self):
        # Many half 0 pictures (17 of the retail homes) run on past the half's cut edge; that is not a whole 0.
        bleeding = mv.default_numbers('s37')[0]['rgba'].copy()
        bleeding[:, 62:80, 3] = 0
        self.assertTrue((bleeding[14:114, 56:62, 3] > 128).any())
        for prefix in ('s01', 's09', 's28', 's37'):
            self.assertFalse(playoff.has_whole_zero(bleeding, prefix))
        self.assertFalse(playoff.has_whole_zero(mv.default_numbers('s37')[0]['rgba'], 's09'))

    def test_every_stadium_model_takes_every_kind_of_field_picture(self):
        # A model draws the whole field anew from the original disc: a picture missing in its list is lost in that home, with no word.
        # Up to 12/23 Arizona, Dallas, Jacksonville, Las Vegas, Miami and San Francisco lost their yard numbers this way.
        models = _team_field_models()
        self.assertGreaterEqual(len(models), 12)
        for name, model in models.items():
            with self.subTest(model=name):
                self.assertEqual(set(model.TEAM_FIELD), set(mv.FIELD_KEYS))

    def test_defaults_and_explicit_user_numbers_reach_every_model_loader(self):
        from PIL import Image
        for prefix, model in sorted((m.VENUE, m) for m in _team_field_models().values()):
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory)/'TEAM/venue';path.mkdir(parents=True)
                art = mv.DATA_DIR/'numbers/block.png'
                (path/'mark.png').write_bytes(art.read_bytes())
                item = dict(scene='field', material='endzone_N_M', layer='full', size=[256,256],
                            file='mark.png',sha256=hashlib.sha256(art.read_bytes()).hexdigest())
                doc = dict(schema=mv.ART_SCHEMA, venue_prefix=prefix, items=[item])
                manifest = path/'manifest.json'
                manifest.write_text(json.dumps(doc),newline='\n')
                first = mv.load_art(directory)['venues'][prefix]
                listed = len(mv.default_numbers(prefix))
                self.assertEqual('numbers' in model.team_field_art(directory), bool(listed), prefix)
                self.assertEqual(sum(i['key']=='numbers' for i in first['items']),listed)
                Image.new('RGBA',(256,256),(10,20,30,40)).save(path/'user.png')
                doc['items'].append(dict(item,material='numbers',file='user.png',sha256=hashlib.sha256((path/'user.png').read_bytes()).hexdigest()))
                manifest.write_text(json.dumps(doc),newline='\n')
                second=mv.load_art(directory)['venues'][prefix]
                self.assertNotEqual(first['digest'],second['digest'])
                self.assertEqual(tuple(model.team_field_art(directory)['numbers'][0,0]),(10,20,30,40))

    def test_numbers_reject_an_overlay_or_resized_atlas(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'TEAM/venue';path.mkdir(parents=True)
            (path/'numbers.png').write_bytes((mv.DATA_DIR/'numbers/block.png').read_bytes())
            item=dict(scene='field',material='numbers',layer='overlay',size=[256,256],file='numbers.png',
                      sha256=hashlib.sha256((path/'numbers.png').read_bytes()).hexdigest())
            for change in ({},dict(layer='full',size=[128,128])):
                doc=dict(schema=mv.ART_SCHEMA,venue_prefix='s28',items=[dict(item,**change)])
                (path/'manifest.json').write_text(json.dumps(doc),newline="\n")
                with self.assertRaisesRegex(mv.ModernVenuesError,'full 256x256'):
                    mv.load_art(directory)

    def test_numbers_keep_alpha_without_weather_or_turf_compositing(self):
        import numpy as np
        item, = mv.default_numbers('s28')
        art=item['rgba'];background=np.full_like(art,100)
        for weather in 'drs':
            result=mv.compose(item,background,background,art,weather)
            np.testing.assert_array_equal(result,art)
            self.assertTrue((result[...,3]==0).any())

    def test_model_painters_preserve_full_number_detail_on_low_rungs(self):
        import numpy as np
        from unittest.mock import patch
        atlas=mv.default_numbers('s11')[0]['rgba'];captured=[]
        rows={lm.GRASS_MATERIAL:dict(width=8,height=8),lm.OUTSIDE_MATERIAL:dict(width=8,height=8),'numbers':dict(width=256,height=256)}
        def read(*args):return np.full((8,8,4),100,dtype=np.uint8),None
        def write(_out,_sys,row,art,*args,**kwargs):
            if row is rows['numbers']:captured.append(art.copy())
        for name, model in _team_field_models().items():
            captured.clear()
            small=np.full((8,8,4),100,dtype=np.uint8)
            with patch.object(ml,'texture_rows',return_value=rows),patch.object(ml,'read_p8',side_effect=read),patch.object(ml,'write_p8',side_effect=write),\
                    patch.object(model,'_rgba',return_value=small,create=True),patch.object(model,'remap_grass_uv',create=True),\
                    patch.object(model,'scale_midfield',create=True):
                model.paint_field(b'abc',{},0,'s',team={'numbers':atlas},half=True,cap=64)
            self.assertEqual(len(captured),1,name)
            np.testing.assert_array_equal(captured[0],atlas)


if __name__ == '__main__':
    unittest.main()
