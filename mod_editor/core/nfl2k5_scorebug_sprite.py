"""Compile one PNG + JSON into the scorebug's atlas and native quad table.

The layout is the presentation source of truth. No font files or FONT chunks
are required. Native CPU execution and the shared software raster provide the
preview; actual NV2A rasterization and played-game behavior remain unwitnessed.
"""
from __future__ import annotations
from dataclasses import dataclass
import functools
import hashlib
import json
import math
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FOLDER = ROOT / 'data/nfl2k5_scorebug_sprite'
VERSION = 'scorebug-sprite-v1'
# Native preview imports these through the projection tool on demand.
LAZY_RUNTIME_IMPORTS = ('unicorn', 'capstone')
MAGIC, MARKER_OFFSET, TABLE_OFFSET = 0x35525053, 0x60, 16512
MAX_APPEND = 400_000
# Raw SCNE material records stay in place: the owner binds them by name/index.
# The SHAP descriptors, not the material array, determine submission order.
SUBMESH_TABLE = 0x1cb0
ATLAS_MATERIALS = (3, 4, 6, 7, 9)
# Display model, measured on the emulator at both aspects (reports/b71_s8): the game
# presents its 640x448 HUD target scaled to the whole picture. At 4:3 a HUD pixel is
# 640/1440 of the width for 448/1080 of the height; with the widescreen patch HUD x is
# contracted by 27/32 about 320 and the 640 columns fill a 16:9 picture. Layout boxes
# are 1920x1080 broadcast pixels: rows map through the 448-line viewport (16 + y*448/1080)
# and columns use the horizontal scale that makes one source pixel one display pixel for
# the display the disc is built for, so the bar keeps the broadcast proportions.
WIDE_CONTRACTION = 27 / 32
DISPLAY = {False: dict(name='4:3', size=(1440, 1080), contraction=1.0),
           True: dict(name='16:9', size=(1920, 1080), contraction=WIDE_CONTRACTION)}
PIN_MARGIN = 12  # source pixels between a pinned layer and the last drawable column

def x_scale(widescreen=False):
    """HUD pixels per source pixel horizontally for the display the disc targets."""
    d=DISPLAY[bool(widescreen)];return 640/d['size'][0]/d['contraction']

def hud_box(box,widescreen=False):
    x0,y0,x1,y1=box;k=x_scale(widescreen)
    return (320+(x0-960)*k,16+y0*448/1080,320+(x1-960)*k,16+y1*448/1080)

def scene_box(box,widescreen=False):
    a,b,c,d=hud_box(box,widescreen);return (a-320,424-d,c-320,424-b)

def drawable_right(widescreen=False):
    """Largest source x the HUD can draw (HUD column 640) on the display."""
    return 960+320/x_scale(widescreen)

def contracted(hud,widescreen=False):
    """What the game's widescreen patch does to an authored HUD box."""
    if not widescreen:return tuple(hud)
    x0,y0,x1,y1=hud;return (320+(x0-320)*WIDE_CONTRACTION,y0,320+(x1-320)*WIDE_CONTRACTION,y1)

def display_box(hud,widescreen=False):
    """A contracted HUD box in display pixels of the modelled picture."""
    d=DISPLAY[bool(widescreen)];sx=d['size'][0]/640;sy=d['size'][1]/448;x0,y0,x1,y1=hud
    return (x0*sx,(y0-16)*sy,x1*sx,(y1-16)*sy)

def placed_box(row,widescreen=False):
    """Pin to the picture edge using the authored fractional right margin.

    The sprite owner gives its camera the full picture clip at 16:9. The
    ordinary contracted HUD edge is not the picture edge (N26).
    """
    box=list(row['box'])
    if row.get('pin')=='top-right':
        width=box[2]-box[0]
        display_width=DISPLAY[bool(widescreen)]['size'][0]
        right=960+display_width/2-(1920-box[2])*display_width/1920
        box[0],box[2]=right-width,right
    return box
SOURCES = ('home score', 'away score', 'home timeouts', 'away timeouts', 'quarter', 'clock', 'play clock', 'down and distance',
           # Beta 76 s15: the Franchise records the owner counts at setup, their navy tabs (one token per text
           # length), and the possession arrow, whose field carries the home position as an alternate anchor.
           'home record', 'away record', 'home record tab', 'away record tab', 'possession',
           # Beta 76 sb: ESPN's TIMEOUT tab over the calling team's wing (away at the anchor, home at the alternate).
           'timeout tab')
# Beta 76 sb: the play-clock cell is white, ESPN red (213,0,54) at 5 seconds and under.
TINTS = ('none', 'home team', 'away team', 'possessing team', 'home rim', 'away rim', 'play clock cell')
FIELD = struct.Struct('<8I6i')  # source, first vertex, capacity, glyph offset/count, colour, flags, visibility, anchor x/y/z, width, align, alternate x (possession: home side)
GLYPH = struct.Struct('<4H4i8h')  # UTF16 token (up to four units), width/height/advance/raise, four packed UV pairs
STATIC = struct.Struct('<4I')  # first vertex, tint source, material, optional brand-table offset
BRAND = struct.Struct('<I16h')  # policy, NFL UVs, MNF UVs
WATERMARK_MODES = ('auto', 'mnf', 'off')
HEADER = struct.Struct('<8I')

class SpriteError(ValueError):
    pass

def require(value, message):
    if not value:
        raise SpriteError(message)

def _number(value):
    return type(value) in (int, float) and math.isfinite(value)

def _box(value, limit):
    return (isinstance(value, list) and len(value)==4 and all(_number(v) for v in value)
            and 0<=value[0]<value[2]<=limit[0] and 0<=value[1]<value[3]<=limit[1])

def load_layout(folder=None):
    from PIL import Image
    folder=Path(folder or DEFAULT_FOLDER)
    data=(folder/'layout.json').read_bytes()
    require(len(data)<=256*1024, 'The scorebug layout exceeds 256 KB.')
    spec=json.loads(data)
    require(spec.get('schema')=='nfl2k5_scorebug_sprite/v1' and spec.get('frame')==[1920,1080], 'Use a sprite v1 layout on a 1920×1080 frame.')
    require(spec.get('template')=='template.png', 'The scorebug image must be template.png in the layout folder.')
    require(spec.get('layer_order', 'decreasing-z') in ('increasing-z', 'decreasing-z'), 'Unknown scorebug layer order.')
    path=folder/'template.png'
    require(path.stat().st_size<=4*1024*1024, 'The scorebug PNG exceeds 4 MB.')
    with Image.open(path) as image:
        require(image.format=='PNG' and image.width<=2048 and image.height<=2048, 'Use a PNG no larger than 2048×2048.')
        image=image.convert('RGBA')
    require(spec.get('atlas') in ([256,512],[512,512]), 'The scorebug atlas must be 256×512 or 512×512.')
    # Beta 76 s15: nine sets (the records, their tabs and the possession chevron joined six); 12 bounds user layouts.
    require(0<len(spec.get('cells',{}))<=256 and 0<len(spec.get('glyph_sets',{}))<=12, 'The scorebug needs bounded cells and glyph sets.')
    for name,row in spec['cells'].items():
        require(_box(row.get('box'),image.size) and all(type(v)==int for v in row['box']), 'Invalid PNG cell: '+name)
    require(len(spec.get('static',[]))<=24 and len(spec.get('fields',[]))<=16, 'Too many scorebug layers or fields.')
    require(isinstance(spec.get('plate_tints', {}), dict), 'Possession plate tints must be an object.')
    require(isinstance(spec.get('wing_tints', {}), dict), 'Wing tints must be an object.')
    for team, colour in {**spec.get('plate_tints', {}), **spec.get('wing_tints', {})}.items():
        from .nfl2k5_scorebug_resources import TEAM_LOGOS
        require(team in TEAM_LOGOS and isinstance(colour, str) and len(colour)==7 and colour[0]=='#', 'Invalid possession plate tint.')
        int(colour[1:],16)
    fit=spec.get('logo_fit', {})
    require(isinstance(fit, dict) and set(fit)<= {'default','by_team'} and isinstance(fit.get('by_team', {}), dict), 'The logo fit must hold a default and per-team values.')
    for team, row in [('default', fit.get('default', {}))]+list(fit.get('by_team', {}).items()):
        from .nfl2k5_scorebug_resources import TEAM_LOGOS
        require(team=='default' or team in TEAM_LOGOS, 'Unknown logo fit team.')
        require(isinstance(row, dict) and set(row)<= {'fill_x','height','zoom','shift_x','shift_y'} and all(_number(v) for v in row.values())
                and 0.5<=row.get('fill_x',1.0)<=2.0 and 0.25<=row.get('height',1.0)<=1.0
                and 0.5<=row.get('zoom',1.0)<=2.0
                and all(-0.5<=row.get(k,0)<=0.5 for k in ('shift_x','shift_y')), 'Invalid logo fit for '+team)
    marks=spec.get('mark_fit')
    if marks is not None:
        # b81: the broadcast fits every team's mark into one ink box, cut by the bar's rails (tools/scorebug_sprite/espn2026.py)
        require(isinstance(marks,dict) and set(marks)=={'ink','centre_y'} and isinstance(marks['ink'],list) and len(marks['ink'])==2
                and all(_number(v) and 40<=v<=400 for v in marks['ink']) and _number(marks['centre_y']) and 900<=marks['centre_y']<=1080
                and any(r['name']=='home_logo' for r in spec.get('static',[])), 'The mark fit needs an ink box in frame pixels and a centre row.')
    require(len(spec.get('brand',[]))<=8, 'Too many brand layers.')
    names=set()
    for row in spec['static']+spec['fields']+spec.get('events',[])+spec.get('brand',[]):
        require(row['name'] not in names, 'Duplicate scorebug layer: '+row['name']);names.add(row['name'])
        require(_box(row.get('box'),spec['frame']), 'Invalid frame box: '+row['name'])
        require(_number(row.get('z',0)) and -20<=row.get('z',0)<=0, 'Use a layer depth from -20 to 0.')
        require(type(row.get('material'))==int and 0<=row['material']<11, 'Invalid scene material.')
    for row in spec['static']:
        require(row.get('tint') in TINTS, 'Unknown team tint.')
        require(row['cell']=='logo' or row['cell'] in spec['cells'], 'Unknown static atlas cell.')
        require(row.get('pin') in (None,'top-right'), 'Unknown layer pin.')
        require(_number(row.get('inset',0)) and 0<=row.get('inset',0)<=1, 'A layer inset is 0 to 1 texel.')
    shared={r['cell'] for r in spec['static']+spec.get('events',[])}
    for row in spec.get('brand',[]):
        # Brand layers are replicas lifted from broadcast stills: a coverage cell of their own,
        # drawn with the measured opacity and colour, with the source recorded in the row.
        require(row['cell'] in spec['cells'] and row['cell'] not in shared and row.get('tint','none')=='none', 'A brand layer needs its own untinted atlas cell.')
        require(row.get('pin') in (None,'top-right') and _number(row.get('opacity',1)) and 0<row.get('opacity',1)<=1, 'Invalid brand layer pin or opacity.')
        require(isinstance(row.get('source',{}),dict), 'Brand provenance must be an object.')
        shared.add(row['cell'])
    variants=[r for r in spec.get('brand',[]) if r.get('variant')]
    if variants:
        require(len(variants)==2 and {r['variant'] for r in variants}=={'nfl','mnf'}, 'The watermark needs NFL and MNF variants.')
        require(all(r.get(k)==variants[0].get(k) for r in variants for k in ('box','pin','opacity','material','z')), 'Watermark variants must share one quad and placement.')
    for row in spec['fields']:
        require(row['source'] in SOURCES and row['glyph_set'] in spec['glyph_sets'], 'Unknown scorebug data source or glyph set.')
        require(type(row['slots'])==int and 1<=row['slots']<=16, 'Each field needs 1-16 quads.')
        require(row['alignment'] in ('left','center','right'), 'Unknown field alignment.')
        require(len(row['anchor'])==2 and all(_number(v) and 0<=v<=limit for v,limit in zip(row['anchor'],(1920,1080))), 'Invalid field anchor.')
        # Only the possession arrow and the TIMEOUT tab (sb) move between two positions: away at the anchor, home at
        # the alternate anchor.
        require(('alt_anchor' in row)==(row['source'] in ('possession','timeout tab')), 'The possession and timeout-tab fields, and only they, need an alternate anchor.')
        if 'alt_anchor' in row:
            require(isinstance(row['alt_anchor'],list) and len(row['alt_anchor'])==2 and row['alt_anchor'][1]==row['anchor'][1]
                    and all(_number(v) and 0<=v<=limit for v,limit in zip(row['alt_anchor'],(1920,1080))), 'Invalid alternate anchor.')
        require(_number(row['size']) and 1<=row['size']<=110, 'Invalid glyph height.')
        require(isinstance(row['colour'],str) and len(row['colour'])==7 and row['colour'][0]=='#', 'Use #RRGGBB for glyph colour.')
        int(row['colour'][1:],16)
    for name,gset in spec['glyph_sets'].items():
        require(0<len(gset['glyphs'])<=128, 'Too many glyphs in '+name)
        require(_number(gset.get('cap_height')) and 1<=gset['cap_height']<=110, 'Invalid glyph set cap height.')
        for token,row in gset['glyphs'].items():
            require(1<=len(token)<=4 and all(0<ord(c)<128 for c in token), 'Glyph tokens must have 1-4 ASCII characters.')
            require(row['cell'] in spec['cells'] and len(row['size'])==2 and all(_number(v) and 0<=v<=256 for v in row['size']), 'Invalid glyph cell or size.')
            require(_number(row['advance']) and 0<row['advance']<=256 and _number(row.get('raise',0)), 'Invalid glyph advance.')
    if spec.get('team_accents'):
        from . import nfl2k5_scorebug_teams as teams
        from .nfl2k5_scorebug_resources import TEAM_LOGOS
        require(spec['team_accents']=='team_accents.json', 'Use the validated team accent dataset.')
        require(spec.get('onair') in (None,teams.ONAIR_FILE) and (not spec.get('onair') or teams.load_onair() is not None), 'Use the measured on-air colour table.')
        palette=teams.load()
        # Expose effective values to inspectors without duplicating source JSON.
        spec['plate_tints']={name:palette[name]['plate'] for name in TEAM_LOGOS}
        spec['wing_tints']={name:palette[name]['wing'] for name in TEAM_LOGOS}
    return spec,image

@dataclass
class Compiled:
    spec: dict
    atlas: object
    cells: dict
    quads: list
    table: bytes
    widescreen: bool = False
    material_order: tuple = tuple(range(11))


def _allocate_layers(layers, spec):
    """Fit atomic fields and static layers without reversing an overlap.

    Material numbers in JSON are preferences for the interchangeable, always
    visible atlas batches. Logos/events retain their native texture/visibility
    bindings. Reserve fields first so a full label batch displaces a plate,
    rather than splitting a field or stealing an event/logo material.
    """
    from . import nfl2k5_scorebug_ingame as scene
    capacities = [(words-4)//3 for _, words in scene.layout.SUBMESH_COMMANDS]
    direction = 1 if spec.get('layer_order') == 'increasing-z' else -1
    ordered = sorted(range(len(layers)), key=lambda i: (direction*layers[i].get('z', 0), i))
    def footprint(row):
        if 'slots' not in row:
            return row['box']
        # Runtime placement uses the anchor, not the declared box's origin.
        # Include raised glyphs and the full compressed field width so custom
        # anchors cannot introduce an overlap absent from the allocation graph.
        x,y = row['anchor']; width = row['box'][2]-row['box'][0]
        left = x-width*(0.5 if row['alignment']=='center' else 1 if row['alignment']=='right' else 0)
        glyphs = spec['glyph_sets'][row['glyph_set']]
        factor = row['size']/glyphs['cap_height']
        top = min(-g.get('raise',0)*factor for g in glyphs['glyphs'].values())
        bottom = max((g['size'][1]-g.get('raise',0))*factor for g in glyphs['glyphs'].values())
        # An alternate anchor draws the same quads elsewhere; the footprint is the union of both places.
        right = left+width+(row['alt_anchor'][0]-x if 'alt_anchor' in row else 0)
        return left,y+top,right,y+bottom
    boxes = [footprint(row) for row in layers]
    overlaps = []
    for at, i in enumerate(ordered):
        a = boxes[i]
        for j in ordered[at+1:]:
            b = boxes[j]
            if max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3]):
                overlaps.append((i, j))
    costs = [r.get('slots', 1) for r in layers]
    choices = [(r['material'],) if r['material'] not in ATLAS_MATERIALS or r.get('cell') == 'logo'
               else (r['material'],)+tuple(k for k in ATLAS_MATERIALS if k != r['material']) for r in layers]
    pending = sorted(range(len(layers)), key=lambda i: (len(choices[i]) != 1, 'slots' not in layers[i], -costs[i], ordered.index(i)))
    assigned = {}; used = [0]*11; attempts = 0

    def submission_order():
        edges = {k: set() for k in range(11)}
        for i, j in overlaps:
            if i in assigned and j in assigned and assigned[i] != assigned[j]:
                edges[assigned[j]].add(assigned[i])
        result = []
        while edges:
            ready = next((k for k in edges if not edges[k]), None)
            if ready is None:
                return None
            result.append(ready); del edges[ready]
            for parents in edges.values():
                parents.discard(ready)
        return tuple(result)

    def place(at):
        nonlocal attempts
        attempts += 1
        if attempts > 20000:
            return None
        if at == len(pending):
            return submission_order()
        i = pending[at]
        for material in choices[i]:
            if used[material]+costs[i] > capacities[material]:
                continue
            assigned[i] = material; used[material] += costs[i]
            result = place(at+1) if submission_order() is not None else None
            if result is not None:
                return result
            used[material] -= costs[i]; del assigned[i]
        return None

    order = place(0)
    require(order is not None, 'Scorebug layers cannot fit the material capacities in draw order; reduce or rearrange overlapping layers.')
    for rank, i in enumerate(ordered):
        layers[i]['material'] = assigned[i]
        layers[i]['layer_rank'] = rank
    return order


def _pack(images, size):
    """Deterministic nonrotating MaxRects with a transparent sampling gutter."""
    from PIL import Image
    from .nfl2k5_scorebug_assets import alpha_bleed
    atlas=Image.new('RGBA',tuple(size),(255,255,255,0));free=[(0,0,*size)];placed={}
    for name,image in sorted(images.items(),key=lambda kv:(-max(kv[1].size),-kv[1].width*kv[1].height,kv[0])):
        image=alpha_bleed(image)
        w,h=image.width+2,image.height+2
        fits=[(min(fw-w,fh-h),max(fw-w,fh-h),y,x,i) for i,(x,y,fw,fh) in enumerate(free) if w<=fw and h<=fh]
        require(fits, 'The cells do not fit the atlas; reduce unused art or choose 512×512.')
        _,_,y,x,_=min(fits);placed[name]=(x+1,y+1,x+1+image.width,y+1+image.height)
        atlas.paste(image,(x+1,y+1))
        # Repeat edge RGB into transparent gutters to avoid dark logo/glyph fringes.
        p=atlas.load();src=image.load()
        for xx in range(-1,image.width+1):
            for yy in (-1,image.height):p[x+1+xx,y+1+yy]=(*src[min(image.width-1,max(0,xx)),min(image.height-1,max(0,yy))][:3],0)
        for yy in range(image.height):
            for xx in (-1,image.width):p[x+1+xx,y+1+yy]=(*src[min(image.width-1,max(0,xx)),yy][:3],0)
        split=[]
        for fx,fy,fw,fh in free:
            if x>=fx+fw or x+w<=fx or y>=fy+fh or y+h<=fy:split.append((fx,fy,fw,fh));continue
            if fx<x:split.append((fx,fy,x-fx,fh))
            if x+w<fx+fw:split.append((x+w,fy,fx+fw-x-w,fh))
            if fy<y:split.append((fx,fy,fw,y-fy))
            if y+h<fy+fh:split.append((fx,y+h,fw,fy+fh-y-h))
        free=[a for i,a in enumerate(split) if not any(i!=j and b[0]<=a[0] and b[1]<=a[1] and b[0]+b[2]>=a[0]+a[2] and b[1]+b[3]>=a[1]+a[3] and (a!=b or j<i) for j,b in enumerate(split))]
    return atlas,placed


def quantized_position(px,py,z=-4,widescreen=False):
    x,y,_,_=scene_box([px,py,px,py],widescreen)
    return tuple(round((c-o)/420*(32768 if c<o else 32767)) for c,o in zip((x,y,z),(-20,100,-29.5)))

def quantized_uv(box,size,flip=False):
    x0,y0,x1,y1=box
    # A stretched one-texel strip must sample its centre. Sampling its edges
    # blends the transparent packing gutter across the whole body quad.
    if x1-x0==1:x0=x1=x0+.5
    if y1-y0==1:y0=y1=y0+.5
    if flip:x0,x1=x1,x0
    return tuple(round(v*32767) for x,y in ((x0,y0),(x1,y0),(x0,y1),(x1,y1)) for v in (2*x/size[0]-1,2*y/size[1]-1))

def compile_folder(folder=None,widescreen=False,watermark="auto"):
    require(watermark in WATERMARK_MODES, "Choose watermark auto, mnf or off.")
    spec,image=load_layout(folder);scale_x=x_scale(widescreen)
    brand=[dict(r,tint='none',brand=True) for r in spec.get('brand',[])]
    used={r['cell'] for r in spec['static']+spec.get('events',[]) if r['cell']!='logo'}
    used.update(g['cell'] for s in spec['glyph_sets'].values() for g in s['glyphs'].values())
    images={n:image.crop(spec['cells'][n]['box']) for n in used}
    for row in brand:
        cell=image.crop(spec['cells'][row['cell']]['box']);opacity=row.get('opacity',1)
        cell.putalpha(cell.getchannel('A').point(lambda v:round(v*opacity)));images[row['cell']]=cell
    atlas,cells=_pack(images,spec['atlas'])
    visible_brand=[r for r in brand if r.get('variant')!='nfl']
    variants={r.get('variant'):r for r in brand if r.get('variant')}
    for row in visible_brand:
        if row.get('variant')=='mnf':
            row['initial_cell']=variants['mnf' if watermark=='mnf' else 'nfl']['cell']
            row['initial_colour']=0 if watermark=='off' else 0xffffffff
    statics=[dict(r,box=placed_box(r,widescreen),layout_box=r['box']) for r in spec['static']+visible_brand]
    fields=[dict(r) for r in spec['fields']]
    events=[dict(r) for r in spec.get('events',[])]
    material_order=_allocate_layers(statics+fields+events,spec)
    quads=[];groups={i:[] for i in range(11)}
    def add(row,dynamic=False):
        row=dict(row,vertex=len(quads)*4,dynamic=dynamic);quads.append(row);groups[row['material']].append(row['vertex']);return row
    statics=[add(r) for r in statics]
    for row in fields:
        first=len(quads)*4
        for i in range(row['slots']):add(dict(row,name=row['name']+':'+str(i)),True)
        row['vertex']=first
    for row in events:add(row)
    from . import nfl2k5_scorebug_ingame as scene
    require(len(quads)*4<=scene.layout.VCOUNT, 'The scene allows at most 71 quads.')
    for k,rows in groups.items():
        require(not rows or 3*len(rows)+4<=scene.layout.SUBMESH_COMMANDS[k][1], 'Too many quads for material '+str(k))
    # All tables are offsets from the scene base, deliberately not relocatable pointers.
    table=bytearray(HEADER.size+len(fields)*FIELD.size+len(statics)*STATIC.size)
    glyph_sets={}
    for name,cap in sorted({(r['glyph_set'],r['size']) for r in fields}):
        gset=spec['glyph_sets'][name]
        factor=cap/gset['cap_height']
        offset=TABLE_OFFSET+len(table)
        for token,glyph in sorted(gset['glyphs'].items(),key=lambda kv:(-len(kv[0]),kv[0])):
            w,h=(v*factor for v in glyph['size']);adv=glyph['advance']*factor;rise=glyph.get('raise',0)*factor
            units=(token+'\0'*4)[:4]
            table+=GLYPH.pack(*map(ord,units),round(w*scale_x/420*32767),round(h*448/1080/420*32767),round(adv*scale_x/420*32767),round(rise*448/1080/420*32767),*quantized_uv(cells[glyph['cell']],spec['atlas']))
        glyph_sets[(name,cap)]=(offset,len(gset['glyphs']))
    for i,row in enumerate(fields):
        # Logical z controls submission only. Equal GPU depth makes the retail
        # LEQUAL state agree with painter order even when a depth buffer is bound.
        source=SOURCES.index(row['source']);x,y,z=quantized_position(*row['anchor'],0,widescreen)
        width=round((row['box'][2]-row['box'][0])*scale_x/420*32767)
        align=('left','center','right').index(row['alignment'])
        # Bit 0: "04" -> "4" (play clock); bit 1 (sb): "0:54" -> ":54" (game clock), as ESPN prints it.
        flags=int(row.get('strip_zero',False))|(2 if row.get('strip_minute') else 0)
        # Down follows FC360's binding/slide gate inside the owner (sb: the ESPN-plate mode draws without it).
        visibility=0xa95a70 if source==6 else 0
        alt=quantized_position(*row['alt_anchor'],0,widescreen)[0] if 'alt_anchor' in row else 0
        FIELD.pack_into(table,HEADER.size+i*FIELD.size,source,row['vertex'],row['slots'],*glyph_sets[(row['glyph_set'],row['size'])],0xff000000|int(row['colour'][1:],16),flags,visibility,x,y,z,width,align,alt)
    for i,row in enumerate(statics):
        brand_offset=0
        if row.get('variant')=='mnf':
            variants={r['variant']:r for r in brand if r.get('variant')}
            brand_offset=TABLE_OFFSET+len(table)
            table+=BRAND.pack(WATERMARK_MODES.index(watermark),*(u for v in ('nfl','mnf') for u in quantized_uv(cells[variants[v]['cell']],spec['atlas'])))
        STATIC.pack_into(table,HEADER.size+len(fields)*FIELD.size+i*STATIC.size,row['vertex'],TINTS.index(row['tint']),row['material'],brand_offset)
    revision=1
    if spec.get('team_accents'):
        from . import nfl2k5_scorebug_teams as teams
        require(spec['team_accents']=='team_accents.json', 'Use the validated team accent dataset.')
        table+=teams.table(teams.load(),TABLE_OFFSET+len(table),teams.load_onair() if spec.get('onair') else None)
        revision=2
    HEADER.pack_into(table,0,MAGIC,revision,len(fields),TABLE_OFFSET+HEADER.size,len(statics),TABLE_OFFSET+HEADER.size+len(fields)*FIELD.size,len(table),len(quads))
    return Compiled(spec,atlas,cells,quads,bytes(table),bool(widescreen),material_order)


def scene_bytes(retail, compiled=None):
    from . import nfl2k5_scorebug_ingame as scene
    from . import nfl2k5_scorebug_exact as exact
    c=compiled or compile_folder();m=exact.mesh_mnf(retail)
    for v in range(scene.layout.VCOUNT):
        m.pos[v]=[0,0,-5];m.uv_edit[v]=(0,0)
        struct.pack_into('<I',m.buf,scene.layout.S1+v*10,0)
        struct.pack_into('<h',m.buf,scene.layout.S1+v*10+8,0)
    for row in c.quads:
        if row['dynamic']:continue
        x0,y0,x1,y1=row['box'];v=row['vertex'];mat=row['material']
        z=0
        cell=(0,0,64,64) if row['cell']=='logo' else c.cells[row.get('initial_cell',row['cell'])]
        inset=row.get('inset',0)   # b81: half a texel, so a quad that meets its neighbour never samples the packing gutter
        if inset:cell=(cell[0]+inset,cell[1]+inset,cell[2]-inset,cell[3]-inset)
        uv=quantized_uv(cell,(64,64) if row['cell']=='logo' else c.spec['atlas'],row.get('flip_x',False))
        a,b,cc,d=scene_box(row['box'],c.widescreen)
        for j,(x,y) in enumerate(((a,d),(cc,d),(a,b),(cc,b))):
            # scene_box is y-up: d is the top, b is the bottom.
            m.pos[v+j]=[x,y,z];m.uv_edit[v+j]=tuple(u/32767 for u in uv[j*2:j*2+2])
            struct.pack_into('<I',m.buf,scene.layout.S1+(v+j)*10,row.get('initial_colour',0xffffffff))
    groups={i:[] for i in range(11)}
    for row in sorted(c.quads,key=lambda r:r['layer_rank']):groups[row['material']].append(row['vertex'])
    for k,vertices in groups.items():
        indices=[]
        for v in vertices:
            if indices:indices.extend((indices[-1],v+2))
            indices.extend((v+2,v+3,v,v+1))
        words=[0x417fc,6,0x40001800|((len(indices)//2)<<18)] if indices else []
        words += [indices[i]|indices[i+1]<<16 for i in range(0,len(indices),2)]
        words += [0x417fc,0]
        at,capacity=scene.layout.SUBMESH_COMMANDS[k]
        require(len(words)<=capacity,'Sprite push-buffer overflow')
        struct.pack_into('<'+str(capacity)+'I',m.buf,at,*(words+[0]*(capacity-len(words))))
    descriptors=[bytes(m.buf[SUBMESH_TABLE+k*128:SUBMESH_TABLE+(k+1)*128]) for k in range(11)]
    for slot,k in enumerate(c.material_order):
        at=SUBMESH_TABLE+slot*128
        m.buf[at:at+128]=descriptors[k]
        # +78 is a one-based, field-relative pointer. Moving its descriptor
        # requires rebasing it; command storage and all other fields stay put.
        struct.pack_into('<i',m.buf,at+0x78,scene.layout.SUBMESH_COMMANDS[k][0]-(at+0x78)+1)
    for k in range(11):struct.pack_into('<I',m.buf,0x1c0+k*128+0x18,0xffffffff)
    result=bytearray(scene.serialize(m));require(result[MARKER_OFFSET:MARKER_OFFSET+8]==bytes(8),'Scene metadata header is not spare')
    struct.pack_into('<II',result,MARKER_OFFSET,MAGIC,TABLE_OFFSET)
    result+=c.table
    result+=bytes((-len(result))%128)
    return bytes(result)


def scene_span(retail,compiled=None):
    data=scene_bytes(retail,compiled)
    return struct.pack('<4s7I',b'SCNE',len(data),len(data),0,0,0,0,0)+data


def reserved_colours(compiled):
    """Keep the tiny pointer and plate's gloss bands out of median-cut merging."""
    from collections import Counter
    result=[]
    for name,limit in (('pointer',12),('plate',20)):
        if name not in compiled.cells:continue
        cell=compiled.atlas.crop(compiled.cells[name])
        colours=(list(cell.getdata()) if name=='pointer' else
                 [cell.getpixel((cell.width//2,y)) for y in range(cell.height)])
        result.extend(colour for colour,_count in Counter(colours).most_common(limit))
    # Retain the centre wash and thin lower rim when palette pressure changes.
    # These occupy only a few texels; otherwise median cut can merge their hue
    # with a much larger neighbouring region. Bound custom designs to 32 pins.
    result=list(dict.fromkeys(result))
    for name in ('away_rim','home_rim'):
        if name not in compiled.cells:continue
        cell=compiled.atlas.crop(compiled.cells[name]);w,h=cell.size
        points=([(min(w-1,int(w*.975)),y) for y in range(min(3,h))] if name=='away_rim' else
                [(min(w-1,int(w*.86)+x),max(0,h-2+y)) for x in range(2) for y in range(2)])
        for point in points:
            colour=cell.getpixel(point)
            if colour not in result and len(result)<32:result.append(colour)
    return tuple(result)


MARKS = ROOT/'data/nfl2k5_scorebug_sprite/marks'


def _classic_mark(key):
    from PIL import Image
    from . import nfl2k5_scorebug_resources as art
    with Image.open(ROOT/'data/nfl2k5_scorebug_mnf/logos'/(art.CLASSIC_PANELS[key]['logo'].lower()+'.png')) as image:return image.convert('RGBA')


def _expand(texels, pixels):
    """The GPU's bilinear magnification of ``texels`` samples over ``pixels`` display pixels, as a matrix."""
    import numpy as np
    at=(np.arange(pixels)+.5)*texels/pixels-.5;low=np.floor(at).astype(int);frac=at-low;out=np.zeros((pixels,texels))
    for column,weight in ((low,1-frac),(low+1,frac)):np.add.at(out,(np.arange(pixels),np.clip(column,0,texels-1)),weight)
    return out


def mark_panel(spec, team, image=None):
    """The 64x64 team mark cell for a ``mark_fit`` layout (b81).

    The mark is laid out at three samples per frame pixel, its ink inside the broadcast's box, cut by the logo quad. The texels are the least-squares
    solution whose bilinear magnification reproduces it, so a 64 px cell keeps its edges at xemu's internal scales. ``image`` replaces
    the shipped mark (the kept Washington mark, the Seamen anchor)."""
    from PIL import Image
    fit=spec['mark_fit'];quad=next(r['box'] for r in spec['static'] if r['name']=='home_logo')
    if image is None:
        with Image.open(MARKS/({'WAS':'wsh'}.get(team,team.lower())+'.png')) as source:mark=source.convert('RGBA')
    else:
        mark=image.convert('RGBA');mark=mark.crop(mark.getchannel('A').getbbox())
    # every status check rebuilds all panels, up to eight times; the same mark and layout give the same cell
    return _mark_cell(mark.size,mark.tobytes(),tuple(quad),tuple(fit['ink']),fit['centre_y']).copy()


@functools.lru_cache(maxsize=8)
def _least_squares(cells,samples):
    import numpy as np
    matrix=_expand(cells,samples)
    # a small ridge keeps the solution from ringing
    return np.linalg.solve(matrix.T@matrix+np.eye(matrix.shape[1])*.02*np.trace(matrix.T@matrix)/matrix.shape[1],matrix.T)


@functools.lru_cache(maxsize=128)
def _mark_cell(mark_size,mark_bytes,quad,ink_box,centre_y):
    from PIL import Image
    import numpy as np
    mark=Image.frombytes('RGBA',mark_size,mark_bytes);scale=3
    x0,y0,x1,y1=quad;w,h=round((x1-x0)*scale),round((y1-y0)*scale)
    ink=mark.getchannel('A').point(lambda v:255*(v>40)).getbbox()
    k=scale*min(ink_box[0]/(ink[2]-ink[0]),ink_box[1]/(ink[3]-ink[1]));size=(max(1,round(mark.width*k)),max(1,round(mark.height*k)))
    rgba=np.asarray(mark,dtype=float)/255;rgba[...,:3]*=rgba[...,3:]
    planes=[Image.fromarray(rgba[...,k].astype('float32'),'F').resize(size,Image.Resampling.BICUBIC) for k in range(4)]
    at=(round((w-size[0])/2),round((centre_y-y0)*scale-size[1]/2));target=np.zeros((h,w,4))
    for k,plane in enumerate(planes):
        canvas=Image.new('F',(w,h),0.);canvas.paste(plane,at);target[...,k]=np.clip(np.asarray(canvas),0,1)
    left,right=_least_squares(64,h),_least_squares(64,w)
    texels=np.stack([left@target[...,k]@right.T for k in range(4)],-1);alpha=np.clip(texels[...,3:],0,1)
    rgb=np.where(alpha>.02,texels[...,:3]/np.maximum(alpha,.02),0);alpha[alpha<.02]=0
    alpha[0]=alpha[-1]=0;alpha[:,0]=alpha[:,-1]=0   # a bilinear sample at the quad edge never wraps ink
    pixels=np.rint(np.clip(np.concatenate([rgb,alpha],-1),0,1)*255).astype('uint8')
    from .nfl2k5_scorebug_assets import alpha_bleed
    return alpha_bleed(Image.fromarray(pixels,'RGBA'))


def appendix(pack,folder=None,widescreen=False,watermark="auto",keep_washington=False):
    """The appended scorebug resources. ``keep_washington`` (b81 W4) draws Washington's panel from the disc's own
    retail Redskins logo instead of the shipped Commanders W; the pack must then carry that logo at retail."""
    from . import nfl2k5_scorebug_resources as art, nfl2k5_scorebug_ingame as scene
    from .nfl2k5_scorebug_assets import texture_chunk
    c=compile_folder(folder,widescreen,watermark)
    sources={n:pack[r['pack_offset']:r['pack_offset']+r['span_size']] for n,r in art.RESOURCES.items()}
    template=sources['score_buga'];scene.pinned(template,art.RESOURCES['score_buga'])
    chunks=[('TXTR','sb--h0',art.mnf_panel_span(template,None,'home'))]
    plate_tints=c.spec.get('plate_tints');wing_tints=c.spec.get('wing_tints')
    if c.spec.get('team_accents'):
        from . import nfl2k5_scorebug_teams as teams
        palette=teams.load()
        plate_tints={name:t['plate'] for name,t in palette.items()}
        wing_tints={name:t['wing'] for name,t in palette.items()}
    kept=None
    if keep_washington:
        try:kept=art.retail_team_mark(pack,KEPT_TEAM)
        except ValueError as exc:raise SpriteError("Keep Washington Redskins needs Washington's retail team logo on the disc ("+str(exc)+").") from exc
    fitted=c.spec.get('mark_fit') is not None
    for team,rec in sorted(art.TEAM_LOGOS.items()):
        logo=kept if team==KEPT_TEAM else None
        chunks.append(('TXTR','sb'+rec['asset_code']+'h0',art.mnf_panel_span(template,team,'home',plate_tints=plate_tints,logo_fit=c.spec.get('logo_fit'),wing_tints=wing_tints,logo_image=logo,
            panel_image=mark_panel(c.spec,team,logo) if fitted else None)))
    # b81-seamen: the classic teams' own panels, which the engine names by identity (the Seamen: sbSEh0)
    for key in sorted(art.CLASSIC_PANELS):chunks.append(('TXTR','sb'+key+'h0',art.classic_panel_span(template,key,plate_tints=plate_tints,logo_fit=c.spec.get('logo_fit'),wing_tints=wing_tints,
        panel_image=mark_panel(c.spec,art.CLASSIC_PANELS[key]['logo'],_classic_mark(key)) if fitted else None)))
    chunks.append(('TXTR','score_buga',texture_chunk('score_buga',c.atlas,template,alpha_aware=True,
        reserved_colours=reserved_colours(c))[0]))
    chunks.append(('SCNE','score_bug',scene_span(scene.pinned(sources['score_bug'],art.RESOURCES['score_bug']),c)))
    receipts=[dict(kind=k,name=n,size=len(b),sha256=hashlib.sha256(b).hexdigest()) for k,n,b in chunks]
    data=b''.join(b for _,_,b in chunks)
    require(len(data)<MAX_APPEND,'The scorebug exceeds the 0.4 MB resource limit; reduce the atlas or scene.')
    return data,dict(version=VERSION,watermark=watermark,display=DISPLAY[bool(widescreen)]['name'],components=receipts,appended_bytes=len(data),font_count=0,texture_count=sum(k=='TXTR' for k,_,_ in chunks),scene_count=1,quads=len(c.quads),native_heap_bytes=sum((len(b)+127)//128*128 for _,_,b in chunks))


def probe_sizes(folder=None):
    from . import nfl2k5_scorebug_resources as art
    # Inspection needs dimensions and table lengths, never compiled pixels.
    spec, _image = load_layout(folder)
    fields = spec['fields']
    table_size = HEADER.size + len(fields)*FIELD.size + (len(spec['static'])+sum(r.get('variant')!='nfl' for r in spec.get('brand', [])))*STATIC.size
    table_size += BRAND.size if any(r.get('variant')=='mnf' for r in spec.get('brand', [])) else 0
    table_size += sum(len(spec['glyph_sets'][name]['glyphs'])*GLYPH.size
                      for name, _cap in {(r['glyph_set'], r['size']) for r in fields})
    if spec.get('team_accents'):
        from . import nfl2k5_scorebug_teams as teams
        table_size += len(teams.load())*teams.ENTRY.size+teams.FOOTER.size
    scene_size=(TABLE_OFFSET+table_size+127)//128*128+32
    panels=len(art.TEAM_LOGOS)+len(art.CLASSIC_PANELS)   # b81-seamen: 32 club panels and the classic teams' own
    appended=panels*5280+2208+math.prod(spec['atlas'])+1184+scene_size
    require(appended<MAX_APPEND,'The scorebug exceeds the 0.4 MB resource limit.')
    growth=((art.HUD_SIZE+appended+2047)//2048-(art.HUD_SIZE+2047)//2048)*2048
    return panels+2,appended,growth


#: the club whose panel keeps its retail mark when the build keeps Washington (b81 W4)
KEPT_TEAM='WAS'


def pack_status(pack,folder=None,widescreen=None,watermark=None,keep_washington=None):
    """'retail', 'applied' or 'foreign'; widescreen=None accepts a collection built for either display.

    ``keep_washington`` None accepts the Commanders panel or the kept retail Redskins panel; True or False
    requires exactly that one, so a build never mistakes the other for its own."""
    from . import nfl2k5_scorebug_resources as art,nfl2k5_scorebug_ingame as scene
    import nfl_outer as outer
    try:
        _,added,growth=probe_sizes(folder);grown=len(pack)==scene.PACK_SIZE+growth
        if len(pack) not in (scene.PACK_SIZE,scene.PACK_SIZE+growth):return 'foreign'
        # The old HUD, including its fonts, remains byte-for-byte retail (b76 c1: apart from the four ESPN
        # presentation marks, and b76 km the three kick meter scenes, each at its retail or applied pin; see
        # hud_espn_marks).
        if hud_espn_marks(pack[art.HUD_START:art.HUD_START+art.HUD_SIZE]) is None:return 'foreign'
        count,reserved,packs=struct.unpack('<3I',pack[:12])
        if count!=4323 or reserved or not 1<=packs<=36:return 'foreign'
        table=bytearray(pack[:outer.HEADER_SIZE+count*12])
        if struct.unpack_from('<I',table,12)[0]*2048!=len(pack):return 'foreign'
        at=outer.HEADER_SIZE+art.HUD_OUTER_INDEX*12
        if struct.unpack_from('<3I',table,at)!=(11965036,art.HUD_SIZE+(added if grown else 0),art.HUD_START//2048):return 'foreign'
        if grown:
            struct.pack_into('<I',table,12,scene.PACK_SIZE//2048);struct.pack_into('<I',table,at+4,art.HUD_SIZE)
            for i in range(art.HUD_OUTER_INDEX+1,count):
                pos=outer.HEADER_SIZE+i*12+8;struct.pack_into('<I',table,pos,struct.unpack_from('<I',table,pos)[0]-growth//2048)
        if scene.digest(table)!=art.RUNTIME_PINS['index']:return 'foreign'
        if grown:
            start=art.HUD_START+art.HUD_SIZE;have=bytes(pack[start:start+added])
            from .nfl2k5_indicator_names import canonical_hud
            have=canonical_hud(have)
            modes=(False,True) if widescreen is None else (bool(widescreen),)
            keeps=(False,True) if keep_washington is None else (bool(keep_washington),)
            if not any(have==appendix(pack,folder,w,mark,keep)[0] for keep in keeps for w in modes for mark in (WATERMARK_MODES if watermark is None else (watermark,))) or any(pack[start+added:outer.align_up(start+added)]):return 'foreign'
        return 'applied' if grown else 'retail'
    except (ValueError,KeyError,IndexError,struct.error,OSError):return 'foreign'


# b76 c1: the sprite composes with "ESPN presentation marks (2026)" (nfl2k5_espn_marks). That option rewrites four
# fixed spans inside this HUD (gamedata.iff chunks 24, 26, 33 and 57) in place and never grows it. The HUD is still
# the supported base when every byte outside those spans is retail (this SHA-256 of the retail HUD with the four spans
# cut out, in offset order; no game bytes are distributed) and each span holds its retail or its applied pin from the
# option's shipped pins. Anything else reads as foreign, as before.
ESPN_MARKS_PINS = ROOT/'data/nfl2k5_espn_marks_pins.json'
HUD_OUTSIDE_ESPN_MARKS = 'd098c42d20338e069c88d06dd50d873fccf39861512b524d0d9d04da6d1a8415'
_SHIPPED_MARKS = []


def espn_mark_spans(pins=None):
    """(size, ((texture, offset, size, retail SHA-256, applied SHA-256), ...)) of the ESPN presentation marks inside
    the HUD outer, in offset order, from ``pins`` (default: the shipped pins). None when absent or malformed; then only
    the byte-exact retail HUD is supported."""
    if pins is None:
        if not _SHIPPED_MARKS:
            try:document=json.loads(ESPN_MARKS_PINS.read_text(encoding='utf-8'))
            except (OSError,ValueError):document=None
            _SHIPPED_MARKS.append(espn_mark_spans(document) if isinstance(document,dict) else None)
        return _SHIPPED_MARKS[0]
    try:
        outer=pins['outer'];size=outer['size'];hexed=lambda v:isinstance(v,str) and len(v)==64 and set(v)<=set('0123456789abcdef')
        rows=tuple(sorted(((m['texture'],m['chunk_offset'],m['span_size'],m['retail_sha256'],m['applied_sha256'])
                           for m in pins['marks']),key=lambda r:r[1]))
        ok=(pins.get('schema')=='nfl2k5_espn_marks_pins/v1' and (outer['index'],outer['name_id'])==(346,11965036)
            and type(size) is int and len(rows)==4 and all(type(at) is int and type(n) is int and 0<=at and 0<n
            and hexed(a) and hexed(b) and a!=b for _,at,n,a,b in rows)
            and all(p[1]+p[2]<=q[1] for p,q in zip(rows,rows[1:])) and rows[-1][1]+rows[-1][2]<=size)
        return (size,rows) if ok else None
    except (KeyError,TypeError,ValueError):return None


# b76 km: the 2026 kick meter (nfl2k5_kick_meter_2026) refits three more fixed spans of this HUD in place (chunks 75,
# 76 and 77: KickArrow, KickMeter, windmeter) and never grows it either. With the shipped pins the HUD is also the
# supported base when every byte outside the four marks and those three spans is retail (this SHA-256 of the retail
# HUD with the seven spans cut out, in offset order) and each span holds its retail or applied pin.
KICK_METER_PINS = ROOT/'data/nfl2k5_kick_meter_2026_pins.json'
HUD_OUTSIDE_IN_PLACE = '7ece10a15a53c2bf11ffe56506451e928916b4a5b21677b380b1d8f51934881b'
_SHIPPED_KICK_METER = []


def kick_meter_spans(pins=None):
    """((scene, offset, size, retail SHA-256, applied SHA-256), ...) of the 2026 kick meter inside the HUD outer, in
    offset order, from ``pins`` (default: the shipped pins). None when absent or malformed."""
    if pins is None:
        if not _SHIPPED_KICK_METER:
            try:document=json.loads(KICK_METER_PINS.read_text(encoding='utf-8'))
            except (OSError,ValueError):document=None
            _SHIPPED_KICK_METER.append(kick_meter_spans(document) if isinstance(document,dict) else None)
        return _SHIPPED_KICK_METER[0]
    try:
        outer=pins['outer'];hexed=lambda v:isinstance(v,str) and len(v)==64 and set(v)<=set('0123456789abcdef')
        rows=tuple(sorted(((r['scene'],r['chunk_offset'],r['span_size'],r['retail_sha256'],r['applied_sha256'])
                           for r in pins['resources']),key=lambda r:r[1]))
        ok=(pins.get('schema')=='nfl2k5_kick_meter_2026_pins/v1' and (outer['index'],outer['name_id'])==(346,11965036)
            and [r[0] for r in rows]==['KickArrow','KickMeter','windmeter'] and all(type(at) is int and type(n) is int
            and 0<=at and 0<n and hexed(a) and hexed(b) and a!=b for _,at,n,a,b in rows)
            and all(p[1]+p[2]<=q[1] for p,q in zip(rows,rows[1:])) and rows[-1][1]+rows[-1][2]<=outer['size'])
        return rows if ok else None
    except (KeyError,TypeError,ValueError):return None


def kick_meter_font_tail(pins=None):
    """(size, SHA-256) of the 2026 kick meter's wind digits FONT chunk appended to gamedata.iff, from ``pins``
    (default: the shipped pins), or None."""
    if pins is None:
        if not _SHIPPED_KICK_FONT:
            try:document=json.loads(KICK_METER_PINS.read_text(encoding='utf-8'))
            except (OSError,ValueError):document=None
            _SHIPPED_KICK_FONT.append(kick_meter_font_tail(document) if isinstance(document,dict) else None)
        return _SHIPPED_KICK_FONT[0]
    try:
        font=pins['font'];size,digest=font['chunk_size'],font['chunk_sha256']
        ok=(pins.get('schema')=='nfl2k5_kick_meter_2026_pins/v1' and type(size) is int and 0<size and size%16==0
            and isinstance(digest,str) and len(digest)==64 and set(digest)<=set('0123456789abcdef'))
        return (size,digest) if ok else None
    except (KeyError,TypeError,ValueError):return None


_SHIPPED_KICK_FONT = []


# b77 v1: the modern goalposts (nfl2k5_modern_goalposts) refit two more fixed spans of this outer in place (chunks 71
# and 88: goalpost_shadow and goalpost, the shared goalpost every venue draws) and never grow it either. With the
# shipped pins the HUD is also the supported base when every byte outside the four marks, the three kick meter spans
# and those two is retail (this SHA-256 of the retail HUD with the nine spans cut out, in offset order) and each span
# holds its retail or applied pin. Tried only after the rule above, which it extends, so every state that rule accepts
# reads exactly as before.
GOALPOSTS_PINS = ROOT/'data/nfl2k5_modern_goalposts_pins.json'
HUD_OUTSIDE_WITH_GOALPOSTS = 'a8b80ebaa1fc65bf0452358785f773d3faff37afd1d809ade29692f3cee40da3'
_SHIPPED_GOALPOSTS = []


def goalpost_spans(pins=None):
    """((scene, offset, size, retail SHA-256, applied SHA-256), ...) of the modern goalposts inside the HUD outer, in
    offset order, from ``pins`` (default: the shipped pins). None when absent or malformed."""
    if pins is None:
        if not _SHIPPED_GOALPOSTS:
            try:document=json.loads(GOALPOSTS_PINS.read_text(encoding='utf-8'))
            except (OSError,ValueError):document=None
            _SHIPPED_GOALPOSTS.append(goalpost_spans(document) if isinstance(document,dict) else None)
        return _SHIPPED_GOALPOSTS[0]
    try:
        outer=pins['outer'];hexed=lambda v:isinstance(v,str) and len(v)==64 and set(v)<=set('0123456789abcdef')
        rows=tuple(sorted(((r['scene'],r['chunk_offset'],r['span_size'],r['retail_sha256'],r['applied_sha256'])
                           for r in pins['resources']),key=lambda r:r[1]))
        ok=(pins.get('schema')=='nfl2k5_modern_goalposts_pins/v1' and (outer['index'],outer['name_id'])==(346,11965036)
            and [r[0] for r in rows]==['goalpost_shadow','goalpost'] and all(type(at) is int and type(n) is int
            and 0<=at and 0<n and hexed(a) and hexed(b) and a!=b for _,at,n,a,b in rows)
            and all(p[1]+p[2]<=q[1] for p,q in zip(rows,rows[1:])) and rows[-1][1]+rows[-1][2]<=outer['size'])
        return rows if ok else None
    except (KeyError,TypeError,ValueError):return None


def _hud_cut(hud,rows,outside):
    """{name: state} when every row of ``rows`` holds its retail or applied pin and the rest of ``hud`` hashes to
    ``outside``; else None."""
    rows=sorted(rows,key=lambda r:r[1])
    if not all(p[1]+p[2]<=q[1] for p,q in zip(rows,rows[1:])):return None
    digest=hashlib.sha256();cursor=0;states={}
    for name,at,size,retail,*applied in rows:
        digest.update(hud[cursor:at]);have=hashlib.sha256(hud[at:at+size]).hexdigest()
        if have not in (retail,*applied):return None
        states[name]='retail' if have==retail else 'applied';cursor=at+size
    digest.update(hud[cursor:])
    return states if digest.hexdigest()==outside else None


# b81, b82: the pop-ups (nfl2k5_espn_panels) restyle six more fixed spans of this outer in place: coin toss, passing and running chart, replay bar.
# Their places, sizes and digests (retail, restyled, restyled on a 4:3 disc where it differs) are written out here: the sealed provider bundle does
# not carry the pop-up module (test_nfl2k5_espn_panels keeps the two in step, and fails when a new scene of this file is missing).
# The coin toss is known in both of its layouts, so build_choices.COIN_CARD_2026 changes nothing here (hotfix 81.2).
POP_UP_SPANS = (
    ("replay icons", 0x35c00, 3856,
     "6aca65c0323378f6c7845842a9f099efea856e7a3d5da90b05b5ac6080066398",
     "9f617f91cbb1af9f6e585b4cbb7b440a433d63233b7c535f863c2076f223e244"),
    ("coin toss", 0x56050, 7968,
     "ef8fcf84791f9f613b63b59442af99a998f48664b2070c4689e3e96456d27f59",
     "93e16a91d6ae4921bbf9e71e26b458f8277ea1f00313372e916a5f9ebe700749",
     "3ebc0241e9b764dba9625f60f7562541edc19f7f5b1fc8d3083fe66b291b011e",
     "adaeb596430811213753c1df36795ecafd48d4e264463dc4e4ba865d3b88fb5a",      # the layout of v0.10 and v0.10.1, for both shapes
     "6b78ae6ab4d883972b8d37642155b2d4a94ebc19887a99003cb22257d102c1ae"),
    ("pass chart", 0x59b10, 54560,
     "1b65941f390216c204cb1a87f24823d60478db6521b3eab3e1ac2504d366de34",
     "d91e029810889227d8ae74897d1d9e1971091d6220741b6149db1f77e0672a83"),
    ("run chart", 0x67030, 29600,
     "7b85c2af29d5d1d49f9be8650d7306af625009f1eb5189b4d81c03f2b2afeebe",
     "654473ccc0ca3ae83dc0b4d3ff7cc5b528b82a5feadb2be907241d3a03bed587"),
    ("replay", 0x828c0, 2784,
     "799b21daef85713e2fa402585134cdf78aa8ccee3af899b00c42ce9a5ff678d2",
     "6146c7fed8d3fbecd7c2e66ef318f29ff1251399b2dcc97c2f29f09370bf72f0"),
    ("replay without rewind", 0x833a0, 2592,
     "ca48daea06eccf4794ff9151e35d1b5f6cb731bc8b2c2d15f913bcd3aac67a9a",
     "e4037dcba6f8b3d1afa17842c17492f6531660979158cbc9b1ab7c02a0831516"),
)
HUD_OUTSIDE_WITH_POP_UPS = '8250beee61c4ae0c974c0f082b07a634f624c07c10f31768133312a553c9f6d0'


def _hud_in_place(hud):
    """The shipped-pins rule with the kick meter: {name: state} for the four marks and the three kick scenes, or None.
    b77 v1: failing that, the same rule with the two modern goalpost spans cut out as well (their states included)."""
    marks,kick=espn_mark_spans(),kick_meter_spans()
    if marks is None or kick is None or len(hud)!=marks[0]:return None
    states=_hud_cut(hud,marks[1]+kick,HUD_OUTSIDE_IN_PLACE)
    if states is None:
        goals=goalpost_spans()
        if goals is not None:
            states=_hud_cut(hud,marks[1]+kick+goals,HUD_OUTSIDE_WITH_GOALPOSTS)
            if states is None:
                states=_hud_cut(hud,marks[1]+kick+goals+POP_UP_SPANS,HUD_OUTSIDE_WITH_POP_UPS)
    return states


def hud_espn_marks(hud,*,pins=None,outside=None,before=None):
    """{texture: 'retail' | 'applied'} when ``hud`` (the HUD outer's original bytes) is the supported base: the retail
    HUD with each ESPN presentation mark at its retail or applied pin. None for anything else. ``pins``, ``outside``
    and ``before`` default to the shipped pins, HUD_OUTSIDE_ESPN_MARKS and RUNTIME_PINS['hud_before']. With all three
    defaults, a HUD whose 2026 kick meter spans (b76 km) are at their retail or applied pins is supported too; its
    states then also name KickArrow, KickMeter and windmeter."""
    states=_hud_marks_only(hud,pins=pins,outside=outside,before=before)
    if states is None and pins is None and outside is None and before is None:
        states=_hud_in_place(bytes(hud))
    return states


def _hud_marks_only(hud,*,pins=None,outside=None,before=None):
    from . import nfl2k5_scorebug_resources as art
    marks=espn_mark_spans(pins);hud=bytes(hud)
    outside=HUD_OUTSIDE_ESPN_MARKS if outside is None else outside
    before=art.RUNTIME_PINS['hud_before'] if before is None else before
    if hashlib.sha256(hud).hexdigest()==before:
        return {} if marks is None else {row[0]:'retail' for row in marks[1]}
    if marks is None or len(hud)!=marks[0]:return None
    digest=hashlib.sha256();cursor=0;states={}
    for texture,at,size,retail,applied in marks[1]:
        digest.update(hud[cursor:at]);have=hashlib.sha256(hud[at:at+size]).hexdigest()
        if have not in (retail,applied):return None
        states[texture]='retail' if have==retail else 'applied';cursor=at+size
    digest.update(hud[cursor:])
    return states if digest.hexdigest()==outside else None


def gamedata_status(read,size,folder=None,widescreen=None,watermark=None):
    """The sprite's state read from gamedata.iff (outer 346) alone, wherever the archive keeps it now.

    ``read(count, offset)`` reads the outer and ``size`` is its current length. 'retail' for the supported HUD,
    'applied' when exactly this layout's appended resources follow it, else 'foreign'. pack_status adds the pack-0
    size and index checks; this form serves readers that resolve the outer through the archive table, such as the
    ESPN presentation marks and the inspector after another owner has grown pack 0 (the Guardian overlay).
    b76 km: the 2026 kick meter's wind digits FONT, when it is the outer's last chunk (its exact pinned bytes),
    is not part of the sprite and is set aside first."""
    from . import nfl2k5_scorebug_resources as art
    try:
        _,added,_=probe_sizes(folder)
        tail=kick_meter_font_tail()
        if tail is not None and size>=art.HUD_SIZE+tail[0] and hashlib.sha256(bytes(read(tail[0],size-tail[0]))).hexdigest()==tail[1]:
            size-=tail[0]
        if size not in (art.HUD_SIZE,art.HUD_SIZE+added) or hud_espn_marks(read(art.HUD_SIZE,0)) is None:return 'foreign'
        if size==art.HUD_SIZE:return 'retail'
        def shifted(count,at):
            # appendix reads only its retail HUD sources (score_bug, score_buga) by their pack-0 offsets
            require(at>=art.HUD_START,'Sprite sources lie inside the HUD outer.')
            return read(count,at-art.HUD_START)
        view=art.PackView(art.HUD_START+size,shifted);have=bytes(read(added,art.HUD_SIZE))
        # nm1 owns the private indicator FONT packed into the last scene's
        # existing span. Compare the losslessly recovered scene for this owner.
        from .nfl2k5_indicator_names import canonical_hud
        have=canonical_hud(have)
        modes=(False,True) if widescreen is None else (bool(widescreen),)
        marks=WATERMARK_MODES if watermark is None else (watermark,)
        built={}
        for w in modes:
            for m in marks:
                built[w,m]=appendix(view,folder,w,m)
                if have==built[w,m][0]:return 'applied'
        # b81 W4: a kept Washington differs from the default only in its own panel's pixels. This reader sees the
        # HUD outer alone (not the team-logo outer), so it cannot rebuild the Redskins mark; it accepts the layout
        # whose every other resource is exact and whose Washington panel keeps its name, size and plate/wing words.
        return 'applied' if any(_only_kept_panel_differs(have,data,receipt) for data,receipt in built.values()) else 'foreign'
    except (ValueError,KeyError,IndexError,struct.error,OSError):return 'foreign'


def _only_kept_panel_differs(have,expected,receipt):
    """True when ``have`` is ``expected`` except for the pixels of the KEPT_TEAM panel (its first 96 bytes agree)."""
    from . import nfl2k5_scorebug_resources as art
    if len(have)!=len(expected):return False
    name='sb'+art.TEAM_LOGOS[KEPT_TEAM]['asset_code']+'h0';at=0;seen=False
    for row in receipt['components']:
        size=row['size'];a=have[at:at+size];b=expected[at:at+size];at+=size
        if row['name']==name and row['kind']=='TXTR':
            if a[:96]!=b[:96] or a==b:return False
            seen=True
        elif a!=b:return False
    return seen


def compile_collection(pack,folder=None,widescreen=False,watermark="auto",keep_washington=False):
    from . import nfl2k5_scorebug_resources as art,nfl2k5_scorebug_assets as assets
    keep=bool(keep_washington)
    state=pack_status(pack,folder,widescreen,watermark,keep)
    require(state!='foreign','Foreign or mixed sprite scorebug resources; rebuild from the supported base.')
    if state=='applied':return pack,dict(status='already_applied',changed_bytes=0,growth=0)
    data,receipt=appendix(pack,folder,widescreen,watermark,keep)
    read=lambda count,offset:bytes(pack[offset:offset+count])
    parts,growth=assets.grow_pack(read,len(pack),{art.HUD_OUTER_INDEX:[data]})
    result=art.join_views([(source if isinstance(source,bytes) else pack,offset,size) for source,offset,size in parts])
    require(pack_status(result,folder,widescreen,watermark,keep)=='applied','Sprite collection read-back failed.')
    return result,dict(receipt,resources=receipt['components'],probe='sprite',fonts=[],outer_index=art.HUD_OUTER_INDEX,outer_size_before=art.HUD_SIZE,outer_size_after=art.HUD_SIZE+len(data),status='applied',growth=len(result)-len(pack),sha256_before=art.pack_digest(pack),sha256_after=art.pack_digest(result),hud_espn_marks=hud_espn_marks(pack[art.HUD_START:art.HUD_START+art.HUD_SIZE]),runtime_witnessed=False,experimental=True,keep_washington=keep)


STANDARD_STATE = dict(away='DEN', home='KC', away_score=7, home_score=7,
                      away_timeouts=3, home_timeouts=3, quarter=2,
                      clock=273, play_clock=4, down=3, distance=10,
                      possession='home', event='standard', goal_to_go=False, broadcast='play_now',
                      home_record=None, away_record=None, season='regular', phase=4,
                      previous_down=None, timeout_called=None, playcall=False, ball_yards=50)
SEASONS = ('regular', 'playoffs', 'preseason', 'quick_game', 'tournament')
PHASES = {0: 'pregame, coin toss or the half', 1: 'safety kick', 2: 'kickoff', 3: 'point after', 4: 'scrimmage'}


def normalize_state(state=None):
    state=dict(STANDARD_STATE,**(state or {}))
    from .nfl2k5_scorebug_resources import TEAM_LOGOS
    from . import nfl2k5_scorebug_teams as teams
    known=teams.load()
    require(state['away'] in known and state['home'] in known,'Choose two known roster teams.')
    for key,low,high in (('home_score',0,999),('away_score',0,999),('home_timeouts',0,3),('away_timeouts',0,3),('quarter',1,9),('down',1,4),('clock',0,3600),('play_clock',0,99),('distance',0,99)):
        require(type(state[key])==int and low<=state[key]<=high,'Invalid preview state: '+key)
    require(type(state['goal_to_go'])==bool,'Goal to go must be true or false.')
    require(state['possession'] in ('home','away'),'Possession must be home or away.')
    require(state['event'] in ('standard','FLAG','FUMBLE','hang time','ball on','score slabs','hidden play clock'),'Unknown retail event state.')
    require(state['broadcast'] in ('play_now','monday_night','sunday_night','monday_afternoon'),'Unknown broadcast slot.')
    # Both retail and modern-season previews feed the game's schedule reader.
    for key in ('home_record','away_record'):
        record=state[key]
        require(record is None or (isinstance(record,(list,tuple)) and len(record)==3 and all(type(v)==int and v>=0 for v in record)
                and sum(record)<=17),'A preview record is null or [wins, losses, ties] with at most 17 games.')
    require(state['season'] in SEASONS,'Unknown season stage.')
    require(type(state['phase'])==int and state['phase'] in PHASES,'The play phase is 0 to 4.')
    # Beta 76 sb: a previous down one lower shows the interim label; a timeout called by one side shows its tab.
    require(state['previous_down'] is None or (type(state['previous_down'])==int and 1<=state['previous_down']<=4),'The previous down is null or 1 to 4.')
    require(state['timeout_called'] in (None,'home','away'),'A timeout is called by home, away or nobody.')
    # b780 p2: the play-call screen adds the ball spot after the down and distance; the yard line counts from the offense's own goal.
    require(type(state['playcall'])==bool,'The play-call screen is on or off.')
    require(type(state['ball_yards'])==int and 1<=state['ball_yards']<=99,'The ball is 1 to 99 yards from the offense\'s own goal line.')
    require(state['timeout_called'] is None or state[state['timeout_called']+'_timeouts']<3,'The side that called a timeout has fewer than three left.')
    return state


class NativePreview:
    """Read-only native execution using the user's pinned game resources."""
    def __init__(self, pack=None, xbe=None, folder=None, source=None, watermark="auto"):
        self.watermark=watermark
        from . import nfl2k5_scorebug_resources as art,nfl2k5_scorebug_ingame as scene
        import sys
        tools=str(ROOT/'tools')
        if tools not in sys.path:sys.path.insert(0,tools)
        import nfl2k5_scorebug_projection as projection
        self.compiled=compile_folder(folder)
        if source:
            from . import platform_compat as io
            with Path(source).open('rb') as stream:
                entries,_=scene.layout.xc.parse_xdvdfs(stream.fileno(),Path(source).stat().st_size)
                require('vc_53450030/0' in entries and 'default.xbe' in entries,'The selected game source has no pack 0 or default.xbe.')
                p,x=entries['vc_53450030/0'],entries['default.xbe']
                require(x.size<16*1024*1024,'The selected executable exceeds the supported size.')
                self.payload=io.pread(stream.fileno(),x.size,x.byte_offset)
                view=art.PackView.from_fd(stream.fileno(),p.byte_offset,p.size)
                self._read_resources(view,folder)
        else:
            self.pack_path=Path(pack or ROOT/'extracted/ESPN NFL 2K5 (USA)/vc_53450030/0')
            self.xbe_path=Path(xbe or self.pack_path.parents[1]/'default.xbe')
            require(self.pack_path.is_file() and self.xbe_path.is_file(),'Preview needs the game source; select an ISO or an extracted pack 0 and default.xbe.')
            self.payload=self.xbe_path.read_bytes()
            with self.pack_path.open('rb') as stream:
                view=art.PackView.from_fd(stream.fileno(),0,self.pack_path.stat().st_size)
                self._read_resources(view,folder)
        self.scene=scene.decode(self.chunks[-1])[1];self.atlas=self.chunks[-2]
        self.textures=self.chunks[:-1]

    def _read_resources(self,view,folder):
        from . import nfl2k5_scorebug_ingame as scene
        from nfl_main_menu_font import FONT_NAMES, EXPECTED_FONTS, parse_font
        from nfl_scene_probe import ResourceRecord
        self.modes={}
        for wide in (False,True):
            mode_data,volume=appendix(view,folder,wide,self.watermark)
            chunks=[mode_data[c.offset:c.end_offset] for c in scene.tx.parse_chunks(mode_data)]
            if not wide:
                self.chunks,self.volume=chunks,volume
            self.modes[wide]=dict(compiled=compile_folder(folder,wide,self.watermark),scene=scene.decode(chunks[-1])[1],atlas=chunks[-2],textures=chunks[:-1],volume=volume)
        # Read only the native global font outer for retained retail events.
        # The outer header has a fixed volume-table size, exposed by its parser.
        from nfl_outer import HEADER_SIZE
        at=HEADER_SIZE+3*12
        identity,size,sector=struct.unpack('<3I',view[at:at+12])
        require((identity,size)==(0x8ee9eeed,2387424),'The retail font collection identity changed.')
        blob=view[sector*2048:sector*2048+size];chunks=scene.tx.parse_chunks(blob);self.fonts=[]
        for slot,name in enumerate(FONT_NAMES[:9]):
            chunk=chunks[slot];decoded,_=scene.tx.decode_chunk(blob,chunk);sha=scene.digest(decoded)
            require(sha==EXPECTED_FONTS[name][4],'The retail event font changed: '+name)
            record=ResourceRecord(3,f'{identity:08x}',size,slot,chunk.offset,'FONT',chunk.stored_size,chunk.system_bytes,chunk.video_bytes,chunk.compression_magic,chunk.overlap_scratch_bytes)
            self.fonts.append(parse_font(slot,name,record,decoded,sha))

    def capture(self,state=None,widescreen=False):
        import nfl2k5_scorebug_projection as projection
        s=normalize_state(state);capture={};mode=self.modes[bool(widescreen)]
        # b778 sb2: ball on keeps the down element (0) up; xemu on the released disc showed both visible from the end
        # of a play through play calling.
        events={'standard':(0,1),'FLAG':(1,3),'FUMBLE':(1,5),'hang time':(1,2),'ball on':(0,1,4),'score slabs':(0,1),'hidden play clock':(0,)}
        visibility='flag' if s['event']=='FLAG' else 'fumble' if s['event']=='FUMBLE' else None
        from . import nfl2k5_scorebug_teams as teams
        palette=teams.load()
        identity={side:s[side] for side in ('home','away')}
        for side in ('home','away'):
            identity[side+'_code']=palette[s[side]]['asset_code']
            identity[side+'_kind']=palette[s[side]]['kind']
        geometry=projection.native_geometry(self.payload,mode['scene'],fonts=self.fonts,texture_span=mode['atlas'],
            runtime_textures=mode['textures'],capture=capture,widescreen=widescreen,
            identity=identity,score_values=(s['home_score'],s['away_score']),
            previous_scores=(0,0) if s['event']=='score slabs' else (s['home_score'],s['away_score']),
            score_phase=.2 if s['event']=='score slabs' else 0,
            timeouts=(s['home_timeouts'],s['away_timeouts']),quarter=s['quarter'],
            game_seconds=s['clock'],play_seconds=s['play_clock'],down=s['down'],distance_yards=s['distance'],goal_to_go=s['goal_to_go'],
            broadcast=s['broadcast'],possession=s['possession'],visible_elements=events[s['event']],visibility_state=visibility,
            records=(None if s['home_record'] is None and s['away_record'] is None else dict(home=s['home_record'],away=s['away_record'])),
            ball_yards=s['ball_yards'],playcall=s['playcall'],
            season=s['season'],phase=s['phase'],trace=capture.setdefault('trace',{}),previous_down=s['previous_down'],
            previous_timeouts=None if s['timeout_called'] is None else (s['home_timeouts']+(s['timeout_called']=='home'),s['away_timeouts']+(s['timeout_called']=='away')))
        # Retail text remains only for event overlays; the bar callbacks are blank.
        # The down formatter's field query is the same explicit boundary used
        # by the existing text raster audit.
        geometry=projection.native_text_draw(capture)|geometry
        def bounds(names):
            points=[v for q in mode['compiled'].quads if q['name'] in names
                    for v in geometry['positions'][q['vertex']:q['vertex']+4]]
            return [min(v[0] for v in points),min(v[1] for v in points),max(v[0] for v in points),max(v[1] for v in points)]
        geometry.update(frame=bounds(('body_left','body','body_right','cap_right')),down=bounds(('plate',)),clock=bounds(('capsule','centre')))
        return geometry,capture

    def render(self,path,*,screenshot,state=None,widescreen=False):
        from PIL import Image
        import nfl2k5_scorebug_projection as projection
        geometry,capture=self.capture(state,widescreen);mode=self.modes[bool(widescreen)]
        try:
            source=Image.open(screenshot).convert('RGB')
            if source.width/source.height>1.65:
                background=Image.new('RGB',(640,480))
                background.paste(source.resize((640,448),Image.Resampling.LANCZOS),(0,16))
            else:background=source.resize((640,480),Image.Resampling.LANCZOS)
            raster=projection.render_native(capture['live_decoded'],mode['atlas'],self.fonts,geometry,Path(path),texture_spans=capture['texture_spans'],background=background)
            display=self._display_image(capture,geometry,mode,source,widescreen,Path(path))
            boxes={}
            for q in mode['compiled'].quads:
                vertices=geometry['positions'][q['vertex']:q['vertex']+4]
                if q['dynamic'] and struct.unpack_from('<I',capture['live_decoded'],0x2d20+q['vertex']*10)[0]==0:continue
                boxes[q['name']]=[min(v[0] for v in vertices),min(v[1] for v in vertices),max(v[0] for v in vertices),max(v[1] for v in vertices)]
            result=dict(state=normalize_state(state),widescreen=widescreen,quads=boxes,volume=mode['volume'],display=display,
                        draws=[dict(text=r['text'],glyph_quads=len(r['vertices'])//4) for r in geometry['draws']],
                        raster=raster,runtime_witnessed=False)
            Path(path).with_suffix('.json').write_text(json.dumps(result,indent=2)+'\n', newline="\n")
            return result
        finally:capture['machine'].close()


    def _display_image(self,capture,geometry,mode,source,widescreen,path):
        """The raster in display pixels: the 640x448 viewport scaled to the modelled picture over the screenshot."""
        from PIL import Image
        import tempfile
        from .runtime_dependencies import require_numpy
        np = require_numpy("Sprite scorebug preview")
        import nfl2k5_scorebug_projection as projection
        d=DISPLAY[bool(widescreen)]
        with tempfile.TemporaryDirectory() as directory:
            layers=[]
            for name in ('black','white'):
                projection.render_native(capture['live_decoded'],mode['atlas'],self.fonts,geometry,Path(directory)/(name+'.png'),texture_spans=capture['texture_spans'],background=Image.new('RGB',(640,480),name))
                layers.append(np.asarray(Image.open(Path(directory)/(name+'.png')).convert('RGB')).astype(np.int16))
        black,white=layers
        alpha=1-np.clip((white-black).mean(-1)/255,0,1)
        rgb=np.clip(black/np.maximum(alpha[...,None],1e-6),0,255)
        layer=Image.fromarray(np.dstack([rgb.astype(np.uint8),(alpha*255).round().astype(np.uint8)]),'RGBA').crop((0,16,640,464)).resize(d['size'],Image.Resampling.LANCZOS)
        canvas=source.resize(d['size'],Image.Resampling.LANCZOS).convert('RGBA');canvas.alpha_composite(layer)
        out=path.with_name(path.stem+'_display'+path.suffix);canvas.convert('RGB').save(out)
        return dict(aspect=d['name'],size=list(d['size']),path=str(out),
                    quads={q['name']:list(display_box(contracted(hud_box(q['box'],widescreen),widescreen),widescreen)) for q in mode['compiled'].quads if not q['dynamic']})


def main(argv=None):
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    preview=sub.add_parser('preview');preview.add_argument('--screenshot',type=Path,required=True)
    preview.add_argument('--state',default='{}');preview.add_argument('--aspect',choices=('4:3','16:9','both'),default='both')
    preview.add_argument('--output',type=Path,default=Path('scorebug_sprite_preview.png'))
    preview.add_argument('--source',type=Path);preview.add_argument('--folder',type=Path);preview.add_argument('--pack',type=Path);preview.add_argument('--xbe',type=Path)
    preview.add_argument('--watermark',choices=WATERMARK_MODES,default='auto')
    args=parser.parse_args(argv)
    engine=NativePreview(args.pack,args.xbe,args.folder,args.source,args.watermark);state=json.loads(args.state)
    for wide in ((False,True) if args.aspect=='both' else (args.aspect=='16:9',)):
        path=args.output.with_name(args.output.stem+('_169' if wide else '_43')+args.output.suffix) if args.aspect=='both' else args.output
        result=engine.render(path,screenshot=args.screenshot,state=state,widescreen=wide)
        print(path);print(result['display']['path'])
    return 0

if __name__=='__main__':raise SystemExit(main())
