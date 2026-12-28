"""b81: author the sprite scorebar from the measured 2026 ESPN Monday Night Football bar.

The inputs in data/nfl2k5_scorebug_espn_2026 are measurements of seven 2026 ESPN games at 1920x1080 (temporal
medians over thousands of bar frames). Every bar pixel was fitted across the teams as

    colour = neutral + tint * team colour

so the neutral layer (rails, plate outline, pill, shadow) and the team layer (glow, lit rail, plate) are the
broadcast's own, and the runtime's tinted quads rebuild them for all 32 teams. Glyph masters are per-character
medians with bearings solved from the measured gaps.

What changes against b778 sb5, inside the same quad budget, atlas size and owner code:

* cells are stored at two texels per HUD pixel. The old one-texel cells filled 54 percent of the 256x512 sheet and
  xemu's internal scale magnified them into soft text. A 2:1 cell is still an even box
  filter at 1x, so the console and 1x look does not alias.
* the bar grows from 1041x110 to the broadcast's 1053x113 px, with its double rail, lower shadow and corner.
* the capsule, its ring and the plate's outline are one neutral centre cell; the plate is the measured team layer.
* the two half-width rim quads become the bar's two end caps.
* team marks come from the 128 px originals at the broadcast's placement (ink inside 186x139 px, centred on 547.5 and 1372.4).

python3 tools/scorebug_sprite/espn2026.py [--folder FOLDER] [--inputs DIR]
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]
FOLDER = ROOT/'data/nfl2k5_scorebug_sprite'
INPUTS = ROOT/'data/nfl2k5_scorebug_espn_2026'
RECORD = 'b81_espn2026'
OX, OY = 425, 934                       # frame origin of the layer inputs
TX, TY = 2/3, 2*448/1080                # texels per broadcast pixel: twice the 16:9 HUD footprint
TOP, BOTTOM, LEFT, RIGHT = 941, 1054, 434, 1487
CAP_L, CAP_R = 457, 1456                # end caps: LEFT..CAP_L and CAP_R..RIGHT
CENTRE = (820, TOP, 1100, BOTTOM)
PLATE = (820, TOP, 1100, 992)
RED = (1021, 997, 1087, 1041)
PILL = (838.2, 998.6, 1083.8, 1040.0)      # the white capsule's outline
TICKS = (901, 1020)
NOTCH = (140, 21)
TAB = (438, 1013, 542, 1047)            # the record tab, away side
CORNER = 20.0
LIFT = 1.27                             # the tab's light is stored brighter and its colour dimmer, so 324 fits in 255
# ESPN lights a team by its vivid colour (Chicago orange, Houston red), so the two unseen teams whose sourced shade came from a
# near-neutral dark use these: Cleveland's official orange, and the green ESPN's own team data gives Green Bay.
PARENTS = {'CLE': '#FF3C00', 'GB': '#204E32'}
KEEP_AT_1X = ('timeout_tab', 'espn_mnf', 'espn_nfl')


class Inputs:
    def __init__(self, folder=INPUTS):
        self.folder = Path(folder)
        self.glyphs = json.loads((self.folder/'glyphs.json').read_text(encoding='utf-8'))
        self.sheet = self.gray('glyphs')/255

    def gray(self, name):
        return np.asarray(Image.open(self.folder/(name+'.png')).convert('L'), float)

    def layer(self, name, box):
        x0, y0, x1, y1 = box
        return self.gray(name)[y0-OY:y1-OY, x0-OX:x1-OX]

    def glyph(self, name):
        row = self.glyphs[name]
        x0, y0, x1, y1 = row['box']
        return self.sheet[y0:y1, x0:x1], row


def area(field, size):
    """Exact area filter of a float field to ``size`` (w, h) texels."""
    return np.asarray(Image.fromarray(np.asarray(field, 'float32'), 'F').resize(size, Image.Resampling.BOX), float)


def rgba(rgb, alpha):
    rgb = np.asarray(rgb, float)
    if rgb.ndim == 0:
        rgb = np.full(np.shape(alpha)+(3,), float(rgb))
    elif rgb.ndim == 2:
        rgb = np.repeat(rgb[..., None], 3, 2)
    return Image.fromarray(np.rint(np.clip(np.dstack([rgb, np.asarray(alpha, float)]), 0, 255)).astype('uint8'), 'RGBA')


def white(alpha):
    return rgba(255., alpha)


def capsule(shape, box, scale=8):
    """Coverage of a capsule outline inside ``box``."""
    x0, y0, x1, y1 = box
    im = Image.new('L', ((x1-x0)*scale, (y1-y0)*scale), 0)
    a, b, c, d = shape
    ImageDraw.Draw(im).rounded_rectangle([(a-x0)*scale, (b-y0)*scale, (c-x0)*scale-1, (d-y0)*scale-1], radius=(d-b)*scale/2, fill=255)
    return np.asarray(im.resize((x1-x0, y1-y0), Image.Resampling.BOX), float)/255


def silhouette(box, scale=8):
    """Coverage of the bar's rounded top-right corner inside ``box``."""
    x0, y0, x1, y1 = box
    im = Image.new('L', ((x1-x0)*scale, (y1-y0)*scale), 0)
    d = ImageDraw.Draw(im)
    r = CORNER*scale
    X = (RIGHT-.7-x0)*scale
    d.rectangle((0, r, X, im.height), fill=255)
    d.rectangle((0, 0, X-r, r), fill=255)
    d.ellipse((X-2*r, 0, X, 2*r), fill=255)
    return np.asarray(im.resize((x1-x0, y1-y0), Image.Resampling.BOX), float)/255


def statics(src):
    """The bar's cells: name -> (image, layout box, tint, z, material)."""
    out = {}
    # neutral body: long, flat columns; the end caps and centre carry the detail
    box = (LEFT, TOP, 1462, BOTTOM)
    s = src.layer('wing_tint', box)/255
    n = src.layer('wing_neutral', box)
    under = np.where(s < .8, n/np.maximum(1-s, .2), np.nan)
    x = np.arange(under.shape[1])
    frame = x+LEFT
    for row in under:
        bad = np.isnan(row) | ((frame > 800) & (frame < 1120)) | (frame < 520) | (frame > 1400)
        if (~bad).any():
            row[bad] = np.interp(x[bad], x[~bad], row[~bad])
        else:
            row[bad] = 38
    out['body'] = (rgba(area(np.clip(under, 0, 110), (32, 94)), np.full((94, 32), 255.)), box, 'none', -20)
    # right end cap: neutral with the rounded silhouette, then the team light
    box = (CAP_R, TOP, RIGHT, BOTTOM)
    mask = silhouette(box)
    s = src.layer('wing_tint', box)/255
    n = src.layer('wing_neutral', box)
    size = (31, 94)
    a = area(mask, size)
    safe = np.maximum(a, 1e-3)
    out['cap_right'] = (rgba(area(np.clip(n/np.maximum(1-s, .25), 0, 255)*mask, size)/safe, a*255), box, 'none', -19.6)
    out['light_right'] = (white(area(s*mask, size)*255), box, 'home team', -19)
    box = (LEFT, TOP, CAP_L, BOTTOM)
    s = src.layer('wing_tint', box)/255
    out['cap_left'] = (rgba(area(np.clip(src.layer('wing_neutral', box)/np.maximum(1-s, .25), 0, 255), (23, 94)), np.full((94, 23), 255.)), box, 'none', -19.6)
    # the team light, one cell a side: the away cell runs over the left cap, the home cell stops at the rounded one
    box = (LEFT, TOP, 822, BOTTOM)
    out['away_wing'] = (white(area(src.layer('wing_tint', box), (86, 94))), box, 'away team', -19)
    box = (1098, TOP, CAP_R, BOTTOM)
    out['home_wing'] = (white(area(src.layer('wing_tint', box), (72, 94))), box, 'home team', -19)
    centre = src.gray('centre_neutral')[TOP-OY:BOTTOM-OY].copy()
    # the two ends of the centre cell take the body's own columns, so no seam shows
    side = np.clip(under, 0, 110)
    ramp = np.clip(1-np.arange(280)/26, 0, 1)
    for left, column in ((True, side[:, 820-LEFT-6:820-LEFT].mean(1)), (False, side[:, 1100-LEFT:1106-LEFT].mean(1))):
        r = ramp if left else ramp[::-1]
        edge = centre[:, :3].mean(1) if left else centre[:, -3:].mean(1)
        centre += np.clip(column-edge, -30, 30)[:, None]*r[None]
    # the white pill: a true capsule with ESPN's four divider ticks
    pill = capsule(PILL, CENTRE)
    ink = np.full(centre.shape, 248.)
    for x_ in TICKS:
        for y0_, y1_ in ((999, 1006), (1033, 1040)):
            ink[y0_-TOP:y1_-TOP, x_-820:x_-820+2] = 128
    centre = centre*(1-pill)+ink*pill
    lit = np.minimum(src.gray('centre_tint')[TOP-OY:PLATE[3]-OY]*LIFT, 250)
    centre[:lit.shape[0]] = np.clip(centre[:lit.shape[0]]/np.maximum(1-lit/255, .3), 0, 255)
    feather = np.ones(280)
    feather[:6] = feather[-6:][::-1] = np.linspace(.1, 1, 6)
    out['centre'] = (rgba(area(centre, (150, 94)), np.full((94, 150), 255.)), CENTRE, 'none', -17.6)
    tint = lit*feather[None]
    out['plate'] = (white(area(tint, (150, 42))), PLATE, 'possessing team', -17)
    out['red'] = (white(area(capsule(PILL, RED)*255, (44, 36))), RED, 'play clock cell', -16.9)
    return out


def flag_cell(src):
    im = np.asarray(Image.open(src.folder/'flag.png').convert('RGB'), float)[:49, 6:274]
    cover = np.clip((src.gray('centre_tint')[TOP-OY:TOP-OY+49, 6:274])/110, 0, 1)
    a = area(cover, (178, 41))
    rgb = np.dstack([area(im[..., k]*cover, (178, 41))/np.maximum(a, 1e-3) for k in range(3)])
    return rgba(rgb, a*255), [826, TOP, 1094, TOP+49]


# ------------------------------------------------------------------------------------------------ glyphs
def compose(src, kind, parts):
    """Join masters into one cell image; returns alpha, top, width metrics."""
    rows = [src.glyph(kind+'|'+p) for p in parts]
    pen, places = 0., []
    for alpha, row in rows:
        places.append(pen+row['l']-1)
        pen += row['l']+alpha.shape[1]-2+row['r']
    top = min(r['top'] for _, r in rows)
    bottom = max(r['top']+a.shape[0] for a, r in rows)
    x0 = min(places)
    width = int(np.ceil(max(p+a.shape[1] for p, (a, _) in zip(places, rows))-x0))
    out = np.zeros((int(bottom-top), width))
    for p, (a, r) in zip(places, rows):
        x = int(round(p-x0)); y = int(r['top']-top)
        out[y:y+a.shape[0], x:x+a.shape[1]] = np.maximum(out[y:y+a.shape[0], x:x+a.shape[1]], a)
    return out, top, x0, pen


def capitals(src):
    """I N C H E S for the retail "Inches" distance, cut from the measured capitals' own strokes."""
    L, row = src.glyph('label|L')
    O, _ = src.glyph('label|O')
    h, stem = 25, 6
    pad = lambda w: np.zeros((h, w+2))
    bar = lambda a, x0, x1, y0, y1: a.__setitem__((slice(y0, y1), slice(x0, x1)), 1)
    I = pad(stem-1); bar(I, 1, 1+stem-1, 1, 24)
    H = pad(19); bar(H, 1, 6, 1, 24); bar(H, 15, 20, 1, 24); bar(H, 1, 20, 10, 15)
    E = pad(15); bar(E, 1, 6, 1, 24); bar(E, 1, 16, 1, 6); bar(E, 1, 16, 19, 24); bar(E, 1, 15, 10, 15)
    N = Image.new('L', (22*8, h*8), 0); d = ImageDraw.Draw(N)
    d.rectangle((8, 8, 46, 191), fill=255); d.rectangle((8*15.4, 8, 8*20-1, 191), fill=255)
    d.polygon([(8, 8), (54, 8), (159, 191), (113, 191)], fill=255)
    N = np.asarray(N.resize((22, h), Image.Resampling.BOX), float)/255
    C = O[1:26].copy()
    C[9:16, 12:] = 0
    s, _ = src.glyph('label|s')
    S = np.asarray(Image.fromarray(np.rint(s*255).astype('uint8')).resize((18, 25), Image.Resampling.BICUBIC), float)/255
    return dict(I=I, N=N, C=C, H=H, E=E, S=S)


def join(images, gap=1.5):
    width = int(np.ceil(sum(a.shape[1]-2+gap for a in images)))+2
    out = np.zeros((max(a.shape[0] for a in images), width)); x = 0.
    for a in images:
        at = int(round(x)); out[:a.shape[0], at:at+a.shape[1]] = np.maximum(out[:a.shape[0], at:at+a.shape[1]], a[:, :width-at]); x += a.shape[1]-2+gap
    return out


class Glyphs:
    def __init__(self, src):
        self.src, self.cells, self.sets = src, {}, {}

    def cell(self, name, alpha, scale=(TX, TY)):
        h, w = alpha.shape
        size = (max(1, round(w*scale[0])), max(1, round(h*scale[1])))
        self.cells[name] = white(area(alpha, size)*255)
        return name

    def put(self, group, token, name, alpha, top, advance):
        """One glyph entry: size in layout px, top measured down from the line's anchor."""
        self.sets[group]['glyphs'][token] = dict(cell=name, size=[alpha.shape[1], alpha.shape[0]],
                                                 advance=round(float(advance), 3), **({'raise': round(-float(top), 3)} if top else {}))

    def simple(self, group, kind, token, name=None, parts=None):
        alpha, top, x0, pen = compose(self.src, kind, parts or token)
        if kind == 'record':
            alpha = np.clip(alpha*1.55, 0, 1)
        # the cell starts at the pen: its left bearing is transparent columns, so quads never need an offset
        lead = max(0, int(round(x0)))
        if lead:
            alpha = np.pad(alpha, ((0, 0), (lead, 0)))
        name = name or group+'_'+token
        if name not in self.cells:
            self.cell(name, alpha)
        self.put(group, token, name, alpha, top, pen)


def glyph_sets(src, old_spec, old_sheet):
    g = Glyphs(src)
    new = lambda group, cap: g.sets.__setitem__(group, dict(cap_height=cap, glyphs={}))
    blank = lambda group, adv: g.sets[group]['glyphs'].__setitem__(' ', dict(cell='event', size=[0, 0], advance=adv))
    new('score', 55)
    for d in '0123456789':
        if 'score|'+d in src.glyphs:
            g.simple('score', 'score', d, 'score_'+d)
    blank('score', 6.)
    new('clock', 27)
    for d in '0123456789':
        g.simple('clock', 'clock', d, 'clock_'+d)
    g.simple('clock', 'clock', ':', 'colon')
    blank('clock', 6.)
    new('small', 19)
    for d in '0123456789':
        g.simple('small', 'small', d, 'small_'+d)
    new('quarter', 19)
    for n, tail in zip('1234', ('ST', 'ND', 'RD', 'TH')):
        alpha, row = src.glyph('quarter|'+n)
        g.cell('quarter_'+n, alpha)
        for token in (n+tail, n+tail.lower()):
            g.put('quarter', token, 'quarter_'+n, alpha, row['top'], alpha.shape[1])
    # overtime: no 2026 ESPN game in the sample reached it, so the label's O and a T of the same stroke, at the quarter's height
    O, _ = src.glyph('label|O')
    O = np.asarray(Image.fromarray(np.rint(O*255).astype('uint8')).resize((18, 21), Image.Resampling.BICUBIC), float)/255
    OT = np.zeros((21, 35)); OT[:, :18] = O; OT[1:5, 19:34] = 1; OT[1:20, 24:29] = 1
    g.cell('quarter_OT', OT)
    for token in ['OT']+['OT'+str(i) for i in range(1, 10)]:
        g.put('quarter', token, 'quarter_OT', OT, -1, 34)
    new('label', 24)
    for d in '0123456789':
        g.simple('label', 'label', d, 'label_'+d)
    g.simple('label', 'label', '&', 'label_&')
    for a, b in ('st', 'nd', 'rd', 'th'):
        g.simple('label', 'label', a+b, 'label_'+a+b)
        g.put('label', (a+b).upper(), 'label_'+a+b, *_entry(g, 'label', a+b))
    g.simple('label', 'label', 'GOAL', 'label_GOAL')
    g.put('label', 'Goal', 'label_GOAL', *_entry(g, 'label', 'GOAL'))
    g.simple('label', 'label', 'Down', 'label_Down')
    caps = capitals(src)
    for token, letters in (('Inch', 'INCH'), ('es', 'ES'), ('OT', None)):
        alpha = join([caps[c] for c in letters]) if letters else OT
        name = 'label_'+token if letters else 'quarter_OT'
        if letters:
            g.cell(name, alpha)
        g.put('label', token, name, alpha, -1 if letters else 2, alpha.shape[1]-.5)
    blank('label', 7.6)
    mark = np.clip((src.gray('espn_mark')-30)/(236-30), 0, 1)[2:31, 12:118]
    g.cell('espn_plate_mark', mark)
    g.put('label', 'ESPN', 'espn_plate_mark', mark, -2, mark.shape[1])
    # the ball spot of the play-call screen keeps its own small cells and measured widths
    old = old_spec['glyph_sets']['label']
    k = 24/old['cap_height']
    for token, row in old['glyphs'].items():
        if ord(token[0]) < 32:
            name = row['cell'] if row['cell'].startswith('spot_') else 'event'      # a space draws nothing
            if name != 'event':
                g.cells[name] = old_sheet.crop(tuple(old_spec['cells'][row['cell']]['box']))
            g.sets['label']['glyphs'][token] = dict(cell=name, size=[round(v*k, 3) for v in row['size']], advance=round(row['advance']*k, 3),
                                                    **{'raise': round(row.get('raise', 0)*k-1, 3)})
    if 'and' in old['glyphs']:                                      # "2nd and Goal" in retail text variants
        g.put('label', 'and', 'label_&', *_entry(g, 'label', '&'))
    g.sets['label']['glyphs']['~'] = dict(cell='event', size=[0, 0], advance=1.)
    # timeouts: the measured dash, spent ones at the broadcast's dim level
    d = np.clip((src.gray('dashes')-45)/(250-45), 0, 1)
    ink = d[3:15]
    new('ticks', 12)
    for n in range(4):
        a = ink.copy()
        for k_, edge in enumerate(((0, 28), (28, 58), (58, 92))):
            if k_ >= n:
                a[:, edge[0]:edge[1]] *= .22
        g.cell('ticks_'+str(n), a)
        g.put('ticks', str(n), 'ticks_'+str(n), a, 0, a.shape[1])
    new('record', 14)
    for n in range(18):
        g.simple('record', 'record', str(n), 'record_'+str(n))
    for n in range(18):
        g.simple('record', 'record', '-'+str(n), 'record_-'+str(n))
    # the record tab: dark over the wing (and the mark's foot), under one lit line
    x0, y0, x1, y1 = TAB
    x = np.arange(x0, x1)+.5; y = np.arange(y0, y1)+.5
    fade = np.interp(x, (478, 508), (1, 0)); lit = np.interp(x, (450, 480, 512, 545), (1, .9, .5, 0))
    line = np.interp(y, (1017.5, 1019.5, 1022.5, 1024.5), (0, 1, 1, 0))[:, None]*lit[None]*.20
    dark = np.interp(y, (1022.5, 1025), (0, 1))[:, None]*fade[None]*.76*np.interp(y, (1043, 1047), (1, .2))[:, None]
    a = np.maximum(line, dark)
    size = (round((x1-x0)*TX*.6), round((y1-y0)*TY))
    rgb = area(np.where(line > dark, 255., 6.)*a, size)/np.maximum(area(a, size), 1e-4)
    cell = rgba(rgb, area(a, size)*255)
    for group, image in (('record_tab', cell), ('record_tab_home', cell.transpose(Image.Transpose.FLIP_LEFT_RIGHT))):
        new(group, y1-y0)
        g.cells[group] = image
        for n in '3456':
            wide = 1.0 if n in '34' else 1.12
            g.sets[group]['glyphs'][n] = dict(cell=group, size=[(x1-x0)*wide, y1-y0], advance=(x1-x0)*wide)
    new('chevron', NOTCH[1])
    n = src.gray('notch')/255
    g.cell('notch', n)
    g.put('chevron', '^', 'notch', n, 0, n.shape[1])
    g.sets['timeout_tab'] = old_spec['glyph_sets']['timeout_tab']
    return g


def onair(src, accents):
    """All 32 teams' bar colours, in the lifted light's units.

    A team seen on ESPN uses its solved on-air colour. The others take their sourced display shade times the on-air/display ratio
    of the measured teams, weighted by closeness of hue and lightness (OKLab)."""
    from mod_editor.core import nfl2k5_scorebug_teams as teams
    seen = json.loads((src.folder/'onair.json').read_text(encoding='utf-8'))['teams']
    value = lambda h: np.array([int(h[i:i+2], 16) for i in (1, 3, 5)], float)
    text = lambda c, k=1.: '#'+''.join('%02X' % int(round(min(255, max(0, v/k)))) for v in c)
    lab = lambda h: np.array(teams.oklab(value(h)))
    display = teams.load_display()
    ratio = {t: min(1.2, np.sum(np.array(r['wing']))/value(accents[t]['wing']).sum()) for t, r in seen.items()}
    out = {}
    for name in sorted(t for t, r in accents.items() if r['slot'] < 32):
        shade = teams.broadcast_shade(PARENTS[name], display['transfer']) if name in PARENTS else accents[name]['wing']
        if name in seen:
            wing = seen[name]['wing']
            row = dict(wing=text(wing), tab=text(seen[name].get('tab', wing), LIFT), source='measured', games=seen[name]['games'])
        else:
            near = {t: np.exp(-np.sum((lab(accents[t]['wing'])-lab(shade))**2)/(2*.07**2)) for t in ratio}
            total = sum(near.values())
            gain = sum(ratio[t]*w for t, w in near.items())/total if total > 1e-6 else 1.1
            wing = value(shade)*gain
            # a white wing would drown the white label: the measured neutral tab
            row = dict(wing=text(wing), tab=text(seen['PIT']['tab'] if min(wing) > 190 else wing, LIFT), source='fitted', gain=round(float(gain), 3))
        out[name] = row
    return dict(schema='scorebug-onair-colours/v1', lift=LIFT, author='tools/scorebug_sprite/espn2026.py', teams=out)


def _entry(g, group, token):
    row = g.sets[group]['glyphs'][token]
    return np.zeros((row['size'][1], row['size'][0])), -row.get('raise', 0), row['advance']


def pack(cells, width=1024):
    """Shelf-pack the template; the build packs the game atlas itself."""
    x = y = shelf = 0; at = {}
    for name, im in sorted(cells.items(), key=lambda kv: (-kv[1].height, kv[0])):
        if x+im.width > width:
            x, y, shelf = 0, y+shelf+2, 0
        at[name] = [x, y, x+im.width, y+im.height]; x += im.width+2; shelf = max(shelf, im.height)
    sheet = Image.new('RGBA', (width, y+shelf), (255, 255, 255, 0))
    for name, im in cells.items():
        sheet.paste(im, tuple(at[name][:2]))
    return sheet, at


def author(folder=FOLDER, inputs=INPUTS, base=None):
    """Return (layout, template) from the measurements; ``base`` is the b778 design the kept cells come from."""
    src = Inputs(inputs)
    base = Path(base or src.folder/'base')
    spec = json.loads((base/'layout.json').read_text(encoding='utf-8'))
    with Image.open(base/'template.png') as im:
        sheet = im.convert('RGBA')
    g = glyph_sets(src, spec, sheet)
    cells = dict(g.cells)
    for name in KEEP_AT_1X:
        cells[name] = sheet.crop(tuple(spec['cells'][name]['box']))
    cells['event'] = Image.new('RGBA', (2, 2), (0, 0, 0, 0))
    bar = statics(src)
    for name, (im, *_rest) in bar.items():
        cells[name] = im
    flag, flag_box = flag_cell(src)
    cells['flag'] = flag
    row = lambda name, material, cell=None, **k: dict(name=name, box=list(map(float, k.pop('box', bar[cell or name][1]))), cell=cell or name,
                                                     material=material, tint=k.pop('tint', bar[cell or name][2]), z=bar[cell or name][3], inset=.5, **k)
    mark = lambda side, cx, material: dict(name=side+'_logo', box=[cx-MARK_W/2, MARK_TOP, cx+MARK_W/2, MARK_BOTTOM], cell='logo', material=material, tint='none', z=-18)
    spec['static'] = [row('body', 3), row('cap_right', 3), row('cap_left', 3), row('light_right', 9),
                      row('away_wing', 9), row('home_wing', 9),
                      row('centre', 3), row('plate', 4), row('red', 9),
                      mark('away', 547.55, 8), mark('home', 1372.4, 5)]
    spec['mark_fit'] = dict(ink=[185.0, 139.0], centre_y=998.5)     # 24 teams seen, 20 registered: err under 1 percent, box within 2 px
    spec['onair'] = 'onair_2026.json'
    fields = {r['name']: r for r in spec['fields']}
    put = lambda name, box, anchor, size, **k: fields[name].update(box=box, anchor=anchor, size=size, **k)
    put('away_score', [695.5, 964, 815.5, 1021], [755.5, 964], 55)
    put('home_score', [1098.5, 964, 1218.5, 1021], [1158.5, 964], 55)
    put('clock', [903.5, 1006, 1020.5, 1035], [961.5, 1006], 27, colour='#1A1A1A')
    put('play_clock', [1025, 1009, 1073, 1030], [1049.2, 1009], 19, colour='#1A1A1A')
    put('quarter', [847, 1009, 897, 1031], [871, 1009], 19, colour='#1A1A1A')
    dash = src.gray('dashes').shape[1]
    put('away_timeouts', [712, 1029, 712+dash, 1041], [712, 1029], 12)
    put('home_timeouts', [1115, 1029, 1115+dash, 1041], [1115, 1029], 12)
    put('down', [845, 954, 1077, 979], [960, 954], 24)
    x0, y0, x1, y1 = TAB
    wide = (x1-x0)*1.12
    put('away_record_tab', [x0, y0, x0+wide, y1], [x0, y0], y1-y0, z=-17.9)
    put('home_record_tab', [1920-x0-wide, y0, 1920-x0, y1], [1920-x0, y0], y1-y0, z=-17.9)
    put('away_record', [448.2, 1028, 548.2, 1042], [448.2, 1028], 14)
    put('home_record', [1376, 1028, 1476, 1042], [1476, 1028], 14)
    put('possession', [685.5, TOP, 825.5, TOP+NOTCH[1]], [755.5, TOP], NOTCH[1], alt_anchor=[1158.5, TOP], z=-18.5)
    for event in spec['events']:
        event['box'] = list(map(float, flag_box))
    spec['glyph_sets'] = g.sets
    sheet, at = pack(cells)
    spec['cells'] = {name: dict(box=box) for name, box in sorted(at.items())}
    spec['sampling'] = ('Cells hold two texels per 16:9 HUD pixel (one for the kept ball-spot, TIMEOUT and corner cells): an even 2:1 box at '
                        'the console raster, and sharp when the emulator renders the HUD at 2x to 4x. One mip.')
    spec['provenance'][RECORD] = dict(job='b81-espn 2026-12-22', author='tools/scorebug_sprite/espn2026.py', inputs='data/nfl2k5_scorebug_espn_2026',
        method='per-pixel fit neutral + tint*team colour across 2026 ESPN games; per-character medians with bearings solved from measured gaps',
        games=json.loads((src.folder/'games.json').read_text(encoding='utf-8')))
    return spec, sheet


MARK_W, MARK_TOP, MARK_BOTTOM = 194.0, 943.0, 1051.5


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--folder', type=Path, default=FOLDER)
    p.add_argument('--inputs', type=Path, default=INPUTS)
    a = p.parse_args(argv)
    spec, sheet = author(a.folder, a.inputs)
    a.folder.mkdir(parents=True, exist_ok=True)
    (a.folder/'layout.json').write_text(json.dumps(spec, indent=1)+'\n', encoding='utf-8', newline='\n')
    sheet.save(a.folder/'template.png', optimize=True)
    accents = json.loads((FOLDER/'team_accents.json').read_text(encoding='utf-8'))['teams']
    (a.folder/'onair_2026.json').write_text(json.dumps(onair(Inputs(a.inputs), accents), indent=1)+'\n', encoding='utf-8', newline='\n')
    print('authored', RECORD, sheet.size, len(spec['cells']), 'cells')


if __name__ == '__main__':
    main()
