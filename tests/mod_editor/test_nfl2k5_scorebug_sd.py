"""SD atlas footprints, worst field compression, and tiny colour preservation."""
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from mod_editor.core import nfl2k5_scorebug_sprite as s,nfl2k5_scorebug_assets as assets


def sampling_receipt():
 spec,image=s.load_layout();records=[]
 # Maximum supported formatted widths, including native ordinal suffixes and
 # Inches. Every digit and ordinal in each set is then tested at that bound.
 longest={'score':list('888'),'clock':list('60:00'),'small':['4','0'],'quarter':['4TH'],
          # b76 sbfix: the widest plate is "2nd & INCHES" ('nd' is the widest suffix; Inches draws in capitals).
          'label':['2','nd',' ','&',' ','Inch','es'],'ticks':['3'],
          # b76 s15: the widest regular-season record, the widest record tab and the possession chevron.
          # b778 sb2: the band's tokens are the record lengths 3..6 (at most 17 games), one set per side.
          'record':['10','-6','-1'],'record_tab':['6'],'record_tab_home':['6'],'chevron':['^'],
          # b76 sb: the TIMEOUT tab is one token.
          'timeout_tab':['T']}
 for wide in (False,True):
  sx=s.x_scale(wide)*(s.WIDE_CONTRACTION if wide else 1);sy=448/1080
  for row in spec['static']+spec['brand']+spec['events']:
   if row['cell']=='logo':continue
   x,y,r,b=spec['cells'][row['cell']]['box'];a,c,d,e=row['box']
   w,h=(d-a)*sx,(e-c)*sy
   records.append(dict(aspect='16:9' if wide else '4:3',cell=row['cell'],field=row['name'],texels=[r-x,b-y],minimum_footprint=[w,h]))
  for field in spec['fields']:
   gs=spec['glyph_sets'][field['glyph_set']];glyphs=gs['glyphs'];f=field['size']/gs['cap_height']
   tokens=longest[field['glyph_set']]
   total=sum(glyphs[t]['advance'] for t in tokens)-glyphs[tokens[-1]]['advance']+glyphs[tokens[-1]]['size'][0]
   compression=min(1,(field['box'][2]-field['box'][0])/(total*f))
   for token,g in glyphs.items():
    if not all(g['size']):continue
    x,y,r,b=spec['cells'][g['cell']]['box'];w,h=g['size']
    records.append(dict(aspect='16:9' if wide else '4:3',cell=g['cell'],field=field['name'],texels=[r-x,b-y],minimum_footprint=[w*sx*f*compression,h*sy*f]))
 return records

class SDTests(unittest.TestCase):
 def test_every_atlas_cell_fits_both_aspects_even_at_worst_field_compression(self):
  for row in sampling_receipt():
   # b81 espn: cells hold two texels per HUD pixel, because players run xemu at 2x to 4x. At the console raster that is an even
   # 2:1 reduction, which bilinear sampling averages exactly. The two bar ends keep one texel per broadcast pixel (3:1, a
   # rounded corner a few pixels wide). The slack is a cell rounded up to whole texels; a squeezed down line or a
   # score of 100 and up is narrower still.
   across=3.05 if row['cell'] in ('cap_left','cap_right','light_right') else 2*(1.35 if row['field'] in ('down','away_score','home_score') else 1)
   for t,p,limit in zip(row['texels'],row['minimum_footprint'],(across,2)):self.assertLessEqual(t,p*limit+1.6,row)
 def test_rare_dark_feather_pixels_survive_p8_palette(self):
  from PIL import Image
  import numpy as np
  # b81 espn: the record tab is the atlas's rare dark feathered cell (a near-black plate, its fade and one lit line).
  c=s.compile_folder();palette,indices=assets.quantize_alpha_aware(c.atlas)
  decoded=np.asarray(palette,dtype=np.uint8)[np.frombuffer(indices,dtype=np.uint8)].reshape(c.atlas.height,c.atlas.width,4)
  x,y,r,b=c.cells['record_tab']
  over=lambda v,k:v[...,:3].astype(float)*v[...,3:]/255+k*(1-v[...,3:]/255.)      # what the screen shows: the tab lies on the bar's dark body (37)
  for k in (0,37):self.assertLessEqual(np.abs(over(decoded[y:b,x:r],k)-over(np.asarray(c.atlas)[y:b,x:r],k)).max(),12)
  self.assertLessEqual(len(palette),256)
  self.assertGreater(len(set(c.atlas.getchannel('A').getdata())),64)
 def test_template_cells_and_glyph_metrics_are_distinct_coordinate_spaces(self):
  spec,_=s.load_layout();g=spec['glyph_sets']['label']['glyphs']['0'];x,y,r,b=spec['cells'][g['cell']]['box']
  # b81 espn: metrics are broadcast pixels at the field's own size; the cell holds two texels per HUD pixel.
  self.assertEqual(spec['glyph_sets']['label']['cap_height'],24)
  self.assertEqual([r-x,b-y],[round(g['size'][0]*2/3),round(g['size'][1]*2*448/1080)])

if __name__=='__main__':unittest.main()
