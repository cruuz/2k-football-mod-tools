"""Native Anniversary filename isolation and bounded period-field compilation."""
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from mod_editor.core import nfl2k5_espn25_fields as fields
from mod_editor.core import nfl2k5_moment_venues as venues
from mod_editor.core import nfl2k5_super_bowl_fields as super_bowl_fields
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core import nfl2k5_espn25_rosters as rosters
from mod_editor.core import nfl2k5_historic_styles as historic
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

SOURCE=Path('/media/noah/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso')
HAVE_UNICORN=importlib.util.find_spec('unicorn') is not None


def donor_row(number):
    """The row as it is without end zone art of that day: then the club's own lettering strip of the game is used."""
    return {k:v for k,v in fields.catalog()[number-1].items() if k!='endzone_files'}


class BareTurf(unittest.TestCase):
    def test_removed_letters_leave_real_grass_and_no_smear(self):
        import numpy as np
        rng=np.random.default_rng(1)
        grass=[np.dstack([rng.integers(90,110,(128,256,3),dtype='uint8'),np.full((128,256),255,'uint8')]) for _ in range(3)]
        cleaned=[p.copy() for p in grass]
        for p in cleaned:p[40:90,100:180,:3]=60             # the dark smear where a letter was
        out=fields._bare_turf(grass,cleaned)
        for before,after in zip(grass,out):
            self.assertGreaterEqual(int(after[...,:3].min()),88)
            np.testing.assert_array_equal(after[:,:80],before[:,:80])   # untouched grass stays as it is
            self.assertGreater(after[45:85,105:175,0].std(),2)          # grain, not one flat colour

    def test_without_free_grass_the_cleaned_panels_stay(self):
        import numpy as np
        grass=[np.full((128,256,4),100,'uint8') for _ in range(3)];cleaned=[p.copy() for p in grass];cleaned[0][:,10:,0]=60
        self.assertIs(fields._bare_turf(grass,cleaned),cleaned)


class Catalog(unittest.TestCase):
    def test_all_51_have_bounded_art_and_honest_venue_notes(self):
        rows=fields.catalog()
        self.assertEqual(len(rows),51)
        self.assertEqual(rows[-1]['date'],'2025-10-16')
        self.assertEqual(rows[-1]['venue'],'Paycor Stadium')
        for row in rows:
            self.assertTrue(row['stadium_note'])
            self.assertTrue(row['art_status'])
            for key in ('endzone_N','endzone_S','center_logo','playoff_logo'):
                self.assertEqual(fields.art(row['row'],key).shape[2],4)
        for row in (16,17,19):
            self.assertEqual(rows[row-1]['center'],'DEN_old')
            self.assertIn('1968_1996',rows[row-1]['endzones'][0]['wordmark_file'])
        self.assertEqual(rows[20]['source_prefix'],'s24') # Qualcomm, not SoFi
        self.assertEqual(rows[25]['source_prefix'],'s15') # Metrodome, not U.S. Bank
        for n,name in ((15,'SB25'),(21,'SB32'),(22,'SB34'),(23,'SB36'),(46,'NFL100')):
            self.assertEqual(rows[n-1]['center'],name)
            self.assertTrue(rows[n-1]['center_file'].startswith('source/'))

    def test_situation_repair_changes_only_stadium_dwords(self):
        situ=bytearray(32+0x44+51*0x6c)
        struct.pack_into('<I',situ,32+0x40,51)
        for n in range(51):struct.pack_into('<I',situ,32+0x44+n*0x6c+0x10,81)
        after,receipt=fields.repair_situ(bytes(situ))
        restored=bytearray(after)
        for row in receipt['edits']:
            restored[row['offset']:row['offset']+4]=situ[row['offset']:row['offset']+4]
        self.assertEqual(restored,situ)
        self.assertEqual(fields.repair_situ(after)[0],after)
        self.assertEqual(len(receipt['edits']),51)

    def test_unc_whiteout_and_sourced_graphics_are_bounded(self):
        import numpy as np
        whiteout=fields.art(51,'endzone_N')
        opaque=whiteout[whiteout[:,:,3]>240,:3]
        self.assertGreater(np.count_nonzero(np.min(opaque,axis=1)>240),10000)
        for number in (1,8):                               # photographs of those days: bare grass behind the goal lines
            for end in 'NS':self.assertFalse(fields.art(number,'endzone_'+end)[:,:,3].any())
        center=fields.art(51,'center_logo')
        painted=np.argwhere(center[:,:,3]>240)
        self.assertGreater(painted[:,1].max()-painted[:,1].min(),235)
        opaque=center[center[:,:,3]>240,:3]
        self.assertGreater(np.count_nonzero(np.min(opaque,axis=1)>240),1000)
        self.assertFalse(np.any((opaque[:,0]>150)&(opaque[:,1]<150)&(opaque[:,2]<100)))
        manifest=json.loads((fields.ART/'source/manifest.json').read_text())
        for item in manifest['assets']:
            self.assertEqual(hashlib.sha256((fields.ART/'source'/item['file']).read_bytes()).hexdigest(),item['sha256'])


class DonorBounds(unittest.TestCase):
    def test_full_strip_retains_outer_decals_without_recolouring_them(self):
        from unittest.mock import patch
        import numpy as np
        for team, number in (('MIA',8),('WAS',10),('SF',7)):
            donor=np.zeros((104,768,4),dtype='uint8')
            # Asymmetric landmarks outside both old crop edges. Their exact
            # positions and colours detect clipping, shifting and recolouring.
            donor[20:35,30:45]=(21,42,111,255)
            donor[40:55,720:735]=(111,42,21,255)
            donor[60:70,320:330]=(230,230,230,255)
            base=np.zeros((128,768,4),dtype='uint8')
            blank=np.zeros((104,768,4),dtype='uint8')
            with patch.object(fields,'art',side_effect=lambda row,key:blank if key=='lettering' else base):
                out=fields._endzone(donor_row(number),'N',{team:donor})
            self.assertTrue(np.array_equal(out[32:47,30:45],donor[20:35,30:45]))
            self.assertTrue(np.array_equal(out[52:67,720:735],donor[40:55,720:735]))
            self.assertEqual(out.shape,(128,768,4))

    def test_authored_lettering_replaces_donor_text_and_keeps_side_decals(self):
        import numpy as np
        for team,number in (('WAS',10),('OAK',2),('OAK',5)):
            row=donor_row(number)
            self.assertEqual({e['lettering'] for e in row['endzones']},{'lettering'})
            donor=np.zeros((104,768 if team=='WAS' else 560,4),dtype='uint8')
            donor[20:35,30:45]=(21,42,111,255)
            donor[:,200:500]=(9,9,9,255)
            for end in 'NS':
                out=fields._endzone(row,end,{team:donor})
                letters=fields.art(number,'lettering')
                ink=letters[:,:,3]==255
                self.assertGreater(np.count_nonzero(ink),9000)
                self.assertTrue(np.array_equal(out[12:116][ink][:,:3],letters[ink][:,:3]))
                self.assertFalse(np.any(np.all(out[12:116,200:500,:3]==9,axis=2)))
                if team=='WAS':
                    self.assertTrue(np.array_equal(out[32:47,30:45],donor[20:35,30:45]))
                # Separated capitals: each letter, outline included, is its own run of columns.
                inked=np.flatnonzero(letters[:,:,3].max(axis=0)>0)
                runs=1+np.count_nonzero(np.diff(inked)>1)
                self.assertEqual(runs,len(row['endzones'][0]['text']))

    def test_art_override_bypasses_retail_donors(self):
        from unittest.mock import patch
        import numpy as np
        row=fields.catalog()[44]
        expected=np.full((128,768,4),73,dtype='uint8')
        with patch.object(fields,'art',return_value=expected):
            self.assertIs(fields._endzone(row,'N',{'PHI':object()}),expected)

    def test_text_only_repairs_keep_authored_side_logos(self):
        from unittest.mock import patch
        import numpy as np
        for team,number in (('SEA',37),('MIN',49),('STL',13)):
            donor=np.full((104,560,4),255,dtype='uint8')
            base=np.zeros((128,768,4),dtype='uint8')
            base[20:80,8:90]=(13,27,99,255)
            base[20:80,680:760]=(99,27,13,255)
            with patch.object(fields,'art',return_value=base):
                out=fields._endzone(donor_row(number),'N',{team:donor})
            self.assertTrue(np.array_equal(out[:,:104],base[:,:104]))
            self.assertTrue(np.array_equal(out[:,664:],base[:,664:]))

    def test_malformed_donor_dimensions_are_rejected(self):
        import numpy as np
        with self.assertRaisesRegex(ValueError,'donor strip dimensions'):
            fields._endzone(donor_row(8),'N',{'MIA':np.zeros((104,767,4),dtype='uint8')})


@unittest.skipUnless(SOURCE.is_file(),'private retail source required')
class RetailField(unittest.TestCase):
    def test_native_side_art_survives_the_actual_donor_extraction(self):
        import numpy as np
        with historic.Source(SOURCE) as source:
            for team,number in (('MIA',8),('WAS',10),('SF',7)):
                bundle=source.get(fields.WORDMARKS[team]+'dd.iff')
                donor=fields._wordmark(bundle,team)
                self.assertEqual(donor.shape,(104,768,4))
                self.assertGreater(np.count_nonzero(donor[:,:104,3])+np.count_nonzero(donor[:,664:,3]),0,team)
                out=fields._endzone(donor_row(number),'N',{team:donor})
                # Strongly opaque side pixels preserve the donor's colours.
                for lo,hi in fields.DONOR_SIDE_REGIONS[team]:
                    mask=donor[:,lo:hi,3]==255
                    self.assertTrue(np.array_equal(out[12:116,lo:hi,:3][mask],donor[:,lo:hi,:3][mask]))

    def test_retail_playoff_donor_clears_only_championship_stamps(self):
        from mod_editor.core import nfl2k5_modern_metlife as metlife
        from mod_editor.core import nfl2k5_modern_venues_2026 as modern
        import numpy as np
        with historic.Source(SOURCE) as source:template=source.get('s25dd.iff')
        compiled,receipt=fields._retail_playoff_field(template)
        self.assertTrue(receipt['retail_field_reused_except_championship_stamps'])
        # b777 ar1: the retail s25 midfield quad sat 3 texels off the 50 and the centre line; the only geometry that moves is
        # that quad's eight floats (x and z of four vertices)
        self.assertEqual(receipt['midfield_centre']['state'],'moved')
        self.assertFalse(receipt['geometry_and_descriptors_preserved'])
        self.assertEqual(len(receipt['flank_ranges']),8)
        tx=metlife._tools()[0];rec,decoded=metlife._scene(compiled,tx.parse_chunks(compiled)[0])
        _,old_rec,old=fields._field_chunk(template)
        materials=modern.rows_by_material(rec);rows=modern.p8_rows(rec)
        for key in ('center_logo','playoff_logo','endzone_N_M','endzone_S_M'):
            r=rows[materials[key]]
            self.assertTrue(np.array_equal(modern.read_texture(decoded,rec,r),modern.read_texture(old,old_rec,r)))
        for key in ('AFC_shield','NFC_shield'):
            self.assertEqual(np.count_nonzero(modern.read_texture(decoded,rec,rows[materials[key]])[:,:,3]),0)

    def test_actual_unc_compiler_retains_geometry_and_complete_wordmark(self):
        from mod_editor.core import nfl2k5_modern_metlife as metlife
        from mod_editor.core import nfl2k5_modern_venues_2026 as modern
        import numpy as np
        with historic.Source(SOURCE) as source:
            donor=fields._wordmark(source.get('s06dd.iff'),'CIN')
            self.assertGreater(np.count_nonzero(donor[:,:,3]),10000)
            self.assertGreater(np.count_nonzero(donor[:,:35,3]),100)
            self.assertGreater(np.count_nonzero(donor[:,-35:,3]),100)
            template=source.get('s25nd.iff')
        # the club's own lettering, on a field whose marks nobody moved (no layout, no end zone art of that day)
        row=donor_row(51)
        with mock.patch.object(super_bowl_fields,'moment',lambda _row:None):
            compiled,receipt=fields._field(template,row,{'CIN':donor})
        self.assertTrue(receipt['geometry_and_descriptors_preserved'])
        self.assertNotEqual(receipt['template_field'],receipt['field'])
        tx=metlife._tools()[0];rec,decoded=metlife._scene(compiled,tx.parse_chunks(compiled)[0])
        materials=modern.rows_by_material(rec);rows=modern.p8_rows(rec)
        for key in ('AFC_shield','NFC_shield','playoff_logo'):
            self.assertEqual(np.count_nonzero(modern.read_texture(decoded,rec,rows[materials[key]])[:,:,3]),0)


@unittest.skipUnless(SOURCE.is_file() and HAVE_UNICORN,'private retail source and Unicorn required')
class NativeFilename(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from nfl2k5_sofi_dome_probe import M
        cls.M=M
        cls.retail=rosters.read_xbe(SOURCE)
        cls.reserved,_=space.apply(cls.retail,space.dormant_union())
        cls.payload,_=venues.apply(cls.reserved)

    def test_all_51_aliases_keep_weather_suffix_and_modern_modes(self):
        for mode in (8,0,1,4,5,6):
            m=self.M(self.payload);m.put(0xE5FF80,mode)
            for index in tuple(range(51))+(51,0xffffffff,0x80000000):
                m.put(0xBF1858,index)
                for suffix in ('dd','ar','ns'):
                    m.u.mem_write(0xB306D0,('s10'+suffix+'.iff\0').encode('utf-16le'))
                    m.run(0x62C96,0x62C9B,esi=0x69)
                    expected=(f'a{index:02d}' if mode==8 and index<51 else 's10')+suffix+'.iff'
                    self.assertEqual(m.wstr(0xB306D0),expected,(mode,index,suffix))

    def test_recognized_legacy_owner_migrates_without_moving_any_owner(self):
        owned=venues.allocation(self.reserved)
        old,edits=venues.code_for(owned['va'],owned['spans'],legacy=True)
        payload,_=space.install_code(self.reserved,venues.OWNER,old)
        legacy=bytearray(payload);image=XbeImage(payload)
        for site,before,after in edits:
            at=image.offset(site,len(before));self.assertEqual(legacy[at:at+len(before)],before)
            legacy[at:at+len(after)]=after
        legacy=venues.seal(legacy)
        self.assertEqual(venues.status(legacy),'legacy')
        repaired,_=venues.apply(legacy)
        self.assertEqual(repaired,self.payload)
        self.assertEqual(space.layout(repaired)['allocations'],space.layout(legacy)['allocations'])
        self.assertEqual(venues.apply(repaired)[0],repaired)
        bad=bytearray(legacy);bad[image.offset(owned['va']+venues.TABLE,1)]^=1
        bad=venues.seal(bad)
        self.assertEqual(venues.status(bad),'foreign')
        with self.assertRaises(ValueError):venues.apply(bad)


if __name__=='__main__':unittest.main()
