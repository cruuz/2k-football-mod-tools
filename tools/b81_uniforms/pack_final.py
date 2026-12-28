#!/usr/bin/env python3
"""b81-uniform-detail: turn the painters' finished pictures into the build's data (differences only, see nfl2k5_uniform_art_2026).

  python3 tools/b81_uniforms/pack_final.py FINAL_FOLDER PACKAGES_FOLDER [KIT ...]

FINAL_FOLDER/<KIT>/<part>.png are the finished pictures, PACKAGES_FOLDER/<KIT>.IFF the kit packages of the build they were
painted on. Every file must have a known name, its size, and no transparency where the game has none; anything else stops the
run with the file's name. Without KIT names the whole document is written new; with names only those kits are replaced.
--replace FINAL_FOLDER PACKAGES_FOLDER [KIT ...] changes only the pictures that lie in the folder and leaves every other row as it is.
"""
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib, io, json, os, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import numpy as np
from PIL import Image
import nfl_txtr as T
from mod_editor.core import nfl2k5_uniform_art_2026 as U
from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
from mod_editor.core.nfl2k5_uniform_slots import FRANCHISES

SHARE_LIMIT = 24           # gloves, pads, shoes: merging colours to share one plane may move a texel this far
SLEEVE_LIMIT = 12          # a sleeve256 with more than 256 colours is reduced; no texel may move further than this


GLYPHS = "'-ABCDEFGHIJKLMNOPQRSTUVWXYZc"                   # the strip's 29 characters; number n starts at column 32 n
PLATE = 224    # the long plate of both player models shows columns 16.4 to 243.4 of 256, so 227; three are kept free
#: the widest surnames of the 2026 build's roster (12/10) under any kit's widths, and the longest ones with a suffix
LONG_NAMES = ("Abrams-Draine", "Anderson Jr.", "Anudike-Uzomah", "Aumavae-Laulu", "Brownlee Jr.", "Croskey-Merritt",
               "Cushenberry III", "Edwards-Helaire", "Ford-Wheaton", "Franklin Jr.", "Franklin-Myers", "Gardner-Johnson",
               "Harrison Jr.", "Harrison-Hunte", "Hawkins III", "Houston-Carson", "Ingram-Dawkins", "Jamison-Travis",
               "Jean-Baptiste", "Johnson Jr.", "Lambert-Smith", "Maddox-Williams", "Marshall Jr.", "Martin-Robinson",
               "McClendon Jr.", "McNeil-Warren", "Metchie III", "Murphy-Bunting", "Owusu-Koramoah", "Peoples-Jones",
               "Phillips III", "Powell-Ryland", "Powers-Johnson", "Rakestraw Jr.", "Reeves-Maybin", "Rodriguez Jr.",
               "Roland-Wallace", "Simpkins III", "Smith-Njigba", "Smith-Schuster", "Smith-Williams", "Spears-Jennings",
               "St. Brown", "Stingley Jr.", "Taylor-Demerson", "Tega Wanogho", "Thomas-Oliver", "Thompson Jr.",
               "VanValkenburg", "Washington Jr.", "Williams Jr.", "Winfield Jr.", "Winston Jr.")


def name_width(name, widths):
    """Columns a surname takes: every letter's width and one free column between two (0x1C20F0); a space counts as the hyphen, a period is not drawn."""
    w = dict(zip(GLYPHS, widths)); each = [w['-' if c == ' ' else c] for c in name.upper() if c == ' ' or c in w]; return sum(each) + max(0, len(each) - 1)


def club_surnames(kit):
    """Surnames of the club that wears the kit; the league's longest ones for a kit of no 2026 club."""
    return json.loads(Path(__file__).with_name('club_surnames.json').read_text(encoding='utf-8')).get(FRANCHISES.get(kit[:2]), LONG_NAMES)


def check_names(where, strip, widths, club=LONG_NAMES):
    """Every letter sits in its own place, inside its width, and the club's own surnames fit the plate. (widest of them, name, league names that do not fit)."""
    ink = (strip[..., 3] >= kf.NAME_ATLAS_ALPHA).any(0); some = strip[..., 3].any(0); allowed = np.zeros(1024, bool)
    for n, (c, w) in enumerate(zip(GLYPHS, widths), 1):
        cols = np.flatnonzero(ink[32 * n:32 * n + 32]); allowed[32 * n:32 * n + w + 1] = True
        kf.require(len(cols), f'{where}: the letter {c} is empty'); kf.require(cols[0] <= 1, f'{where}: the letter {c} starts at column {cols[0]} of its place')
        kf.require(cols[-1] - cols[0] + 1 == len(cols), f'{where}: the letter {c} has an empty column inside')
        kf.require(cols[-1] <= w, f'{where}: the letter {c} is {cols[-1] + 1} columns wide, its width is {w}')
    kf.require(not (some & ~allowed).any(), f'{where}: something is drawn outside the letters, column {np.flatnonzero(some & ~allowed)[:1]}')
    size, name = max((name_width(n, widths), n) for n in club)
    kf.require(size <= PLATE, f'{where}: {name} needs {size} of {PLATE} columns'); return size, name, [n for n in LONG_NAMES if name_width(n, widths) > PLATE]


def load_widths(path):
    d = json.loads(Path(path).read_text()); kf.require(isinstance(d, dict) and set(d) == set(GLYPHS), f'{path}: needs exactly the characters {GLYPHS}')
    kf.require(all(type(w) is int and 1 <= w <= 32 for w in d.values()), f'{path}: widths are whole numbers from 1 to 32'); return [d[c] for c in GLYPHS]


def reduce_colours(rgb, colours=256):
    """The picture with at most ``colours`` colours: greedy picks where the error is largest, then a few averaging rounds."""
    flat = rgb.reshape(-1, 3); u, inv, n = np.unique(flat, axis=0, return_inverse=True, return_counts=True); u = u.astype(np.int64)
    pick = [int(n.argmax())]; best = ((u - u[pick[0]]) ** 2).sum(1)
    while len(pick) < colours: pick.append(int((best * np.sqrt(np.minimum(n, 16))).argmax())); best = np.minimum(best, ((u - u[pick[-1]]) ** 2).sum(1))
    pal = u[pick].astype(float)
    for _ in range(6):
        near = ((u[:, None] - pal[None]) ** 2).sum(-1).argmin(1)
        for c in range(colours):
            m = near == c
            if m.any(): pal[c] = u[m][n[m].argmax()] if n[m].max() > 64 else np.average(u[m], axis=0, weights=n[m])    # flat fabric stays exact
    pal = np.round(pal).astype(np.int64); near = ((u[:, None] - pal[None]) ** 2).sum(-1).argmin(1)
    return pal[near][inv.reshape(-1)].reshape(rgb.shape).astype(np.uint8)


def share_plane(span, arts):
    """Pictures of one chunk share an index plane of 256 entries. When they need a few more, near-identical colours of the
    painted ones are merged (the pictures nobody painted stay exact). Returns ({name: art}, largest move, entries needed
    before). Pictures that would move further than SHARE_LIMIT stay as painted; the build then gives them their own plane."""
    chunk = T.parse_chunks(span)[0]; decoded, _ = T.decode_chunk(span, chunk); video = decoded[chunk.system_bytes:]; ts = U.textures(decoded, chunk)
    lead = next(t for t in ts if t['name'] in arts); names = [t['name'] for t in ts if t['pixel'] == lead['pixel'] and t['name'] in arts]
    stay = [t for t in ts if t['pixel'] == lead['pixel'] and t['name'] not in arts and t['name'].removesuffix('_mud') not in arts]
    old = U.planes(video, lead)[0].reshape(-1); fixed = np.concatenate([U.palette(video, t) for t in stay], 1) if stay else np.zeros((256, 1), np.int64)
    same = np.unique(fixed, axis=0, return_inverse=True)[1].reshape(-1)[old]          # texels every unpainted picture shows alike
    e, inv, n = np.unique(np.concatenate([same[:, None], *[arts[k].reshape(-1, 4).astype(np.int64) for k in names]], 1), axis=0, return_inverse=True, return_counts=True)
    need = len(e); to = np.arange(need); alive = np.ones(need, bool); worst = 0
    if need <= 256: return arts, 0, need
    d = np.abs(e[:, None, 1:] - e[None, :, 1:]).max(-1) + np.where(e[:, None, 0] == e[None, :, 0], 0, 9999); np.fill_diagonal(d, 9999)
    d = d * 65536 + np.minimum(n, 65535)[:, None]                                     # the smallest move first, then the rarest colour
    while alive.sum() > 256:
        i, j = divmod(int(np.where(alive[:, None] & alive[None], d, 1 << 40).argmin()), need); move = int(np.abs(e[to == i][:, 1:] - e[j, 1:]).max())
        if move > SHARE_LIMIT: return arts, 0, need
        to[to == i] = j; alive[i] = False; worst = max(worst, move)
    flat = e[to][inv.reshape(-1), 1:]
    return {**arts, **{k: flat[:, 4 * a:4 * a + 4].reshape(arts[k].shape).astype(np.uint8) for a, k in enumerate(names)}}, worst, need


def clear_edge(path, art):
    """The digit with a clear outer ring. The game stretches the last row over the cloth beside the number, so an outline that ends there becomes a bar."""
    ring = U._ring(art.shape[:2]); worst = int(art[..., 3][ring].max()); kf.require(worst <= U.EDGE_TRACE, f'{path}: the drawing touches the edge of its picture (alpha {worst}), it needs a clear row on all four sides')
    if not worst: return art
    out = art.copy(); hit = ring & (art[..., 3] > 0); clear = np.unique(art[art[..., 3] == 0].reshape(-1, 4), axis=0).astype(int)
    for y, x in np.argwhere(hit): out[y, x] = clear[np.abs(clear[:, :3] - art[y, x, :3]).max(1).argmin()] if len(clear) else (*art[y, x, :3], 0)
    return out


def load(path, part, shape):
    kf.require(part in U.PARTS, f'{path}: this name is not a uniform part')
    with Image.open(path) as im: art = np.asarray(im.convert('RGBA'))
    want = (256, 256) if part == 'sleeve256' else (64, 64) if part.startswith('digit_arm') and shape == (32, 32) and art.shape[0] == 64 else shape
    kf.require(art.shape[:2] == want, f'{path}: size {art.shape[1]}x{art.shape[0]}, must be {want[1]}x{want[0]}')
    kf.require(U.PARTS[part][0] not in U.OPAQUE or art[..., 3].min() == 255, f'{path}: has transparency')
    if part.startswith('digit_'): art = clear_edge(path, art)
    colours, moved = len(np.unique(U._keys(art))), 0
    if colours > 256:
        kf.require(part == 'sleeve256', f'{path}: {colours} colours, at most 256')
        new = np.dstack([reduce_colours(art[..., :3]), art[..., 3]]); moved = int(np.abs(new.astype(int) - art).max()); art = new
        kf.require(moved <= SLEEVE_LIMIT, f'{path}: {colours} colours; reducing them to 256 moves a texel by {moved} levels')
    return art, colours, moved


OPEN_RIGHT = 'AFKLPTVWXY'          # letters whose own shape leaves air on the right


def close_gaps(strip, widths):
    """The game has no letter pairs: it moves on by a letter's width and one column (0x1C20F0). Letters that are open on the right give up the columns inside their width that hold nothing but a faint edge."""
    ink = (strip[..., 3] >= kf.NAME_ATLAS_ALPHA).any(0); return [min(w, int(np.flatnonzero(ink[32 * n:32 * n + 32])[-1]) + 1) if c in OPEN_RIGHT else w for n, (c, w) in enumerate(zip(GLYPHS, widths), 1)]


def fit_names(art, span):
    """(strip, largest move): a letter strip whose colours and small levels fit the game's 256 entries; only soft edge texels are rounded, each step coarser."""
    count = U.glyphs._one_txtr(span)[3].mip_levels; flat = {tuple(c) for c in np.unique(art[art[..., 3] == 255], axis=0)[np.unique(art[art[..., 3] == 255], axis=0, return_counts=True)[1] > 64].tolist()}
    soft = (art[..., 3] > 0) & ~np.array([[tuple(t) in flat for t in row] for row in art.tolist()])
    for step in (1, 2, 4, 6, 8, 12, 16):
        new = art.copy(); q = np.clip((art[soft].astype(int) + step // 2) // step * step, 0, 255); q[:, 3] = np.where(art[soft][:, 3] == 255, 255, np.clip(q[:, 3], 1, 254)); new[soft] = q
        if next(iter(U.glyphs._names_palettes(U.glyphs._names_levels(new, count))), None) is not None: return new, int(np.abs(new.astype(int) - art).max())
    raise ValueError('the letters have too many colours for 256 entries')


def sheet_of(paints):
    """One picture holding every paint box (cut to what is painted), placed in shelves; ({part: box}, RGBA)."""
    cut = {}
    for part, a in paints.items():
        ys, xs = np.nonzero((a != np.array(U.PAINT_KEEP, np.uint8)).any(-1)); y, x = ys.min(), xs.min(); cut[part] = int(x), int(y), a[y:ys.max() + 1, x:xs.max() + 1]
    boxes = {}; x = y = high = wide = 0
    for part, (px, py, a) in sorted(cut.items(), key=lambda k: (-k[1][2].shape[0], k[0])):
        h, w = a.shape[:2]
        if x + w > 1024: x, y, high = 0, y + high, 0
        boxes[part] = [x, y, w, h, px, py]; x += w; high = max(high, h); wide = max(wide, x)
    sheet = np.zeros((y + high, wide, 4), np.uint8); sheet[:] = U.PAINT_KEEP
    for part, (sx, sy, w, h, _, _) in boxes.items(): sheet[sy:sy + h, sx:sx + w] = cut[part][2]
    return boxes, sheet


FAR = {'torso': 1, 'pants': 2, 'sleeve': 3, 'socks00': 4}


def pack_far(package, arts, sleeve256):
    """The pins of the bench picture, composed from the finished pictures; ``small`` is the 64 MB console with the 128 sleeve."""
    sources = {**U.far_sources(package), **arts}; before = U.sha_rgba(U.far_picture(package)); out = {}
    for size, change in (('small', {}), ('big', {} if sleeve256 is None else {3: U.halved(sleeve256)})):
        if size == 'big' and not change: out[size] = out['small']; continue
        out[size] = dict(before=before, sources=U.sources_sha({**sources, **change}), after=U.sha_rgba(U.rebuild_far(package, {**sources, **change})[1]))
    return out


KEEP_BENCH = {'02A1', '02H1', '08H9', '17A6', '17H6'}        # their bench picture is stored in 32 bit colours, which the bench writer does not take (project rule, 12/23: collar and trousers change all the same)
METHODS = {'font', 'logo', 'shapes', 'recolour', 'rule', 'partial'}       # partial: the last release's picture with one part changed; never counts as proven


def load_sources(folder):
    """sources.json of one kit: how each picture was made ({part: entry}); every named file must exist. {} when there is none."""
    path = Path(folder) / 'sources.json'
    if not path.is_file(): return {}
    d = json.loads(path.read_text(encoding='utf-8')); many = lambda v: v if isinstance(v, list) else [v]; out = {}
    for part, e in d.items():
        if part == 'splayer': continue                                               # composed from the others, not delivered
        at = f'{path}: {part}'; kf.require(part in U.PARTS and (Path(folder) / f'{part}.png').is_file(), f'{at}: no such picture in this kit'); kf.require(isinstance(e, dict), f'{at}: not an entry')
        how = set(str(e.get('method', '')).split('+')); kf.require(how and how <= METHODS, f'{at}: method must be one of {", ".join(sorted(METHODS))}')
        kf.require(type(e.get('cleared', False)) is bool, f'{at}: cleared is true or false'); kf.require(e.get('script'), f'{at}: names no script')
        files = many(e['script']) + many(e.get('reference', [])) + many(e.get('compare', [])) + (many(e['source']) if e.get('source') else [])
        kf.require(how == {'rule'} or e.get('source'), f'{at}: names no source')
        for f in files: kf.require(isinstance(f, str) and (Path(f).is_file() or how & {'partial', 'rule'} and f in many(e.get('source')) and f.startswith('last release')), f'{at}: {f} does not exist')   # the last release's own picture has no file
        out[part] = e
    return out


def proven(part, entry):
    """Is this picture proven to be new? A number in own shapes also needs its photo, measurements and comparison."""
    if not entry: return False
    if entry['method'] in ('rule', 'partial'): return False                      # colours only: it must hold as a rule, there is nothing to prove
    if entry.get('cleared') is not True: return False
    return not (part.startswith('digit') and 'font' not in entry['method']) or all(entry.get(k) for k in ('reference', 'measured', 'compare'))


def repack_bench(packages, data=U.DATA, art=U.ART):
    """Only the bench pictures of every packed kit again, from the document's own pictures."""
    d = U.document(data)
    for kit, rows in d['kits'].items():
        package = (Path(packages) / f'{kit}.IFF').read_bytes(); cs = T.parse_chunks(package); sheet = U.load_sheet(kit, d['sheets'].get(kit), art); done = {}
        for part in (*FAR, 'sleeve256'):
            if part not in rows: continue
            i, name = U.PARTS[part]; now = U.picture(T.decode_chunk(package, cs[i])[0], cs[i], name); size = 256 if part == 'sleeve256' else now.shape[1]
            done[part] = U.unpack_picture(now, rows[part].get('recolour'), U._paint(sheet, rows[part], (size if part == 'sleeve256' else now.shape[0], size, 4)), size)
            kf.require(U.sha_rgba(done[part]) == rows[part]['after'], f'{kit}/{part}: not the packed picture')
        rows.pop('splayer', None)
        if done and kit not in KEEP_BENCH: rows['splayer'] = pack_far(package, {FAR[p]: a for p, a in done.items() if p in FAR}, done.get('sleeve256'))
    write_document(d, data); return d


OPEN_NUMBERS = ('digit_jersey_', 'digit_arm_')     # what stays as in the last release while a club's font is not proven


# Old numbers that do not match the new kit: layer colours of the last release -> the real ones. Shapes stay as they are.
# Browns road: the club's brown; Chiefs shoulders: the red and gold the chest numbers of the same jersey have.
OLD_NUMBER_COLOURS = {('30A0', 'digit_jersey_'): ((0x3b3b3b, 0x311d00),), ('30A0', 'digit_arm_'): ((0x3b3b3b, 0x311d00),),
                      ('13H0', 'digit_arm_'): ((0xffffff, 0xffffff), (0xad8a2e, 0xf7c542)), ('13A0', 'digit_arm_'): ((0xa01c20, 0xe4282e), (0xad8a2e, 0xf7c542))}


def change_colours(art, pairs):
    """Every colour of the picture goes where its layer goes; a blend of two layers stays the same blend of the new ones. Transparency is untouched."""
    rgb = lambda v: np.array([v >> 16, v >> 8 & 255, v & 255], float); old, new = np.array([rgb(a) for a, _ in pairs]), np.array([rgb(b) for _, b in pairs]); out = art.copy()
    colours, where = np.unique(art[..., :3].reshape(-1, 3), axis=0, return_inverse=True); c = colours.astype(float)
    if len(pairs) == 1: made = c + (new[0] - old[0])
    else: d = old[1] - old[0]; t = np.clip(((c - old[0]) @ d) / (d @ d), 0, 1)[:, None]; made = c + (1 - t) * (new[0] - old[0]) + t * (new[1] - old[1])
    out[..., :3] = np.clip(np.round(made), 0, 255).astype(np.uint8)[where.reshape(-1)].reshape(art.shape[:2] + (3,)); return out


def open_numbers(path):
    """Kits whose number font is not proven, from font_proof.py's result."""
    return {kit for kit, jobs in json.loads(Path(path).read_text(encoding='utf-8')).items() if jobs.get('numbers', {}).get('state', 'proven') not in ('proven', 'rule')}


def approved_numbers(path, final, kits):
    """The kits of ``kits`` whose number pictures are approved ({kit: {picture: sha256 of the file}}). Their numbers are packed whatever the photo check says, and a
    picture that is not the approved one stops the packing. COORDINATOR_OK.json beside ``path`` holds later changes of colour only; its kits replace those of ``path``."""
    yes = json.loads(Path(path).read_text(encoding='utf-8')) if Path(path).is_file() else {}
    later = Path(path).with_name('COORDINATOR_OK.json'); yes |= json.loads(later.read_text(encoding='utf-8'))['kits'] if later.is_file() else {}
    for kit in set(yes) & set(kits):
        now = {p.stem: hashlib.sha256(p.read_bytes()).hexdigest() for p in (Path(final) / kit).glob('digit_*.png')}
        odd = sorted(n for n in set(now) | set(yes[kit]) if now.get(n) != yes[kit].get(n)); kf.require(not odd, f'{kit}: not the approved numbers: {", ".join(odd)}')
    return set(yes) & set(kits)


def pack_kit(folder, package, out, kit, keep=()):
    """({part: row}, digest of the kit's paint sheet or None, report lines); the sheet is written to ``out``; pictures whose name starts with one of ``keep`` stay as they are."""
    cs = T.parse_chunks(package); rows, report, groups, paints, done = {}, [], {}, {}, {}
    wide = Path(folder) / 'names_widths.json'; strip = Path(folder) / 'names.png'; c = cs[44]; widths = [int(w) for _, w in U.glyphs.name_widths(package[c.offset:c.end_offset])]
    if wide.is_file() or strip.is_file():
        now, widths = widths, load_widths(wide) if wide.is_file() else widths
        with Image.open(strip) if strip.is_file() else Image.fromarray(U.picture(T.decode_chunk(package, cs[43])[0], cs[43], 'names')) as im: letters = np.asarray(im.convert('RGBA'))
        widths = close_gaps(letters, widths); size, name, wide_ones = check_names(strip, letters, widths, club_surnames(kit))
        if now != widths: rows['names_widths'] = dict(before=now, after=widths)
        report.append((kit, 'names', f'widest surname {name}: {size} of {PLATE}' + (f'; cut at the edge if traded here: {", ".join(wide_ones)}' if wide_ones else '')))
    for path in sorted(Path(folder).iterdir()):
        if path == wide or path.name in ('sources.json', 'splayer.png'): continue                # the bench picture is composed from the others
        kf.require(path.suffix == '.png' and path.is_file(), f'{path}: not a picture'); part = path.stem
        kf.require(part in U.PARTS, f'{path}: this name is not a uniform part'); index, name = U.PARTS[part]
        old = U.picture(T.decode_chunk(package, cs[index])[0], cs[index], name)
        if keep and part.startswith(tuple(keep)):
            pairs = OLD_NUMBER_COLOURS.get((kit, part.rstrip('0123456789')))
            if not pairs: report.append((kit, part, 'same as today: font not proven')); continue
            art = change_colours(old, pairs); colours, moved = len(np.unique(U._keys(art))), 0; report.append((kit, part, 'same shape as today, real colours: font not proven'))
        else: art, colours, moved = load(path, part, old.shape[:2])
        if part == 'names': art, moved = fit_names(art, package[cs[index].offset:cs[index].end_offset]); colours = len(np.unique(U._keys(art)))
        if part == 'sleeve256' and old.shape[0] != 128: raise ValueError(f'{kit}: the package already has another sleeve size')
        if art.shape == old.shape and (art == old).all(): report.append((kit, part, 'same as today')); continue
        report.append((kit, part, f'{colours} colours' + (f', reduced, largest move {moved}' if moved else ''))); groups.setdefault((index, art.shape), {})[part] = (old, art)
    for (index, _), parts in groups.items():
        arts = {U.PARTS[p][1]: a for p, (_, a) in parts.items()}
        if index in range(4, 11): arts, moved, need = share_plane(package[cs[index].offset:cs[index].end_offset], arts)
        else: need = 0
        if need > 256: report.append((kit, ' '.join(parts), f'{need} shared entries, ' + (f'reduced, largest move {moved}' if moved else 'reduced not: own plane')))
        for part, (old, _) in parts.items():
            art = done[part] = arts[U.PARTS[part][1]]; recolour, paint = U.pack_picture(old, art); row = dict(before=U.sha_rgba(old), after=U.sha_rgba(art))
            if part.startswith('digit_') and art.shape != old.shape: row['size'] = art.shape[1]
            if recolour: row['recolour'] = recolour
            if paint is not None: paints[part] = paint
            kf.require((U.unpack_picture(old, recolour, paint, art.shape[1]) == art).all(), f'{kit}/{part}: the difference does not give the picture back')
            rows[part] = row
    if 'sleeve256' in rows and 'sleeve' not in rows and not (Path(folder) / 'sleeve.png').is_file(): raise ValueError(f'{kit}: sleeve256.png needs sleeve.png too (64 MB consoles)')
    if rows.keys() & FAR.keys() and kit in KEEP_BENCH: report.append((kit, 'splayer', 'bench picture stays as on the disc: not a 256 colour picture'))
    elif rows.keys() & FAR.keys(): rows['splayer'] = pack_far(package, {FAR[p]: a for p, a in done.items() if p in FAR}, done.get('sleeve256'))
    if not paints: return rows, None, report
    boxes, sheet = sheet_of(paints); b = io.BytesIO(); Image.fromarray(sheet).save(b, 'PNG', optimize=True); (Path(out) / f'{kit}.png').write_bytes(b.getvalue())
    for part, box in boxes.items(): rows[part]['paint'] = box
    return rows, hashlib.sha256(b.getvalue()).hexdigest(), report


def write_document(d, data):
    """One line per picture, one per kit's widths; each recolour list once, named by its number; the rows last."""
    kf.require(all(isinstance(r['recolour'], list) for v in d['kits'].values() for r in v.values() if 'recolour' in r), 'a recolour is a number, not its list: read the file with U.document')
    small = lambda v: json.dumps(v, separators=(',', ':')).replace('],[', '], ['); head = json.dumps({k: v for k, v in d.items() if k not in ('widths', 'wet', 'kits')}, indent=1)[:-2]
    widths = ',\n'.join(f'  {json.dumps(k)}: {small(v)}' for k, v in sorted(d.get('widths', {}).items()))
    wet = ',\n "wet": {\n' + ',\n'.join(f'  {json.dumps(k)}: {small(v)}' for k, v in sorted(d['wet'].items())) + '\n }' if d.get('wet') else ''
    place = {}; number = lambda r: {**r, 'recolour': place.setdefault(small(r['recolour']), len(place))} if 'recolour' in r else r
    rows = ',\n'.join(f'  {json.dumps(k)}: {{\n' + ',\n'.join(f'   {json.dumps(p)}: {small(number(r))}' for p, r in v.items()) + '\n  }' for k, v in d['kits'].items())
    text = head + wet + ',\n "widths": {\n' + widths + '\n },\n "recolours": [\n' + ',\n'.join('  ' + c for c in place) + '\n ],\n "kits": {\n' + rows + '\n }\n}\n'
    new = Path(str(data) + '.new'); new.write_text(text, encoding='utf-8')
    kf.require(U.document(new) == {**d, 'widths': d.get('widths', {})}, 'the document does not read back'); new.replace(data)


def widths_of(kit, package, rows, sheet):
    """Builds the kit in both sleeve sizes, proves that a second run changes nothing: ({size: widths}, [spare])."""
    found, spare = {}, []
    for size, big in (('big', True), ('small', False)):
        new, info = U.rebuild_kit(package, rows, sheet, big); kf.require(new is not None and not info['kept'], f'{kit}: not every picture was written {info}')
        again, note = U.rebuild_kit(new, rows, sheet, big); kf.require(again is None and not note['kept'], f'{kit}: a second run changes something')
        if 'widths' in info: found[size] = info['widths']; kf.require(U.rebuild_kit(package, rows, sheet, big, {size: info['widths']})[0] == new, f'{kit}: other bytes with the widths')
        spare.append(info.get('spare'))
    return found, spare


def record_widths(packages, data=U.DATA, art=U.ART, say=print, workers=2):
    """widths_of() for every kit that has none yet. The document is read again before each save, and a kit that was packed anew meanwhile is left for the next run."""
    d = U.document(data); todo = [k for k in d['kits'] if k not in d.get('widths', {})]
    if not todo: return d
    with ProcessPoolExecutor(workers) as pool:
        jobs = {pool.submit(widths_of, k, (Path(packages) / f'{k}.IFF').read_bytes(), d['kits'][k], U.load_sheet(k, d['sheets'].get(k), art)): k for k in todo}
        for job in as_completed(jobs):
            kit = jobs[job]; found, spare = job.result(); now = U.document(data)
            if now['kits'].get(kit) != d['kits'][kit] or now['sheets'].get(kit) != d['sheets'].get(kit): say(kit, 'packed anew meanwhile, run again', flush=True); continue
            now.setdefault('widths', {})[kit] = found; write_document(now, data); say(kit, 'spare', *spare, flush=True)
    return U.document(data)


def main(final, packages, only=(), data=U.DATA, art=U.ART, proofs=None, workers=4):
    art = Path(art); art.mkdir(parents=True, exist_ok=True); old = U.document(data) if only and Path(data).is_file() else {'kits': {}, 'sheets': {}}
    kits, sheets = dict(old['kits']), dict(old['sheets']); names = sorted(only) or sorted(p.name for p in Path(final).iterdir()); report = []
    unproven = open_numbers(proofs) - approved_numbers(Path(proofs).with_name('APPROVED_NUMBERS.json'), final, names) if proofs else set()
    for kit in names: load_sources(Path(final) / kit)
    jobs = [(Path(final) / kit, (Path(packages) / f'{kit}.IFF').read_bytes(), art, kit, OPEN_NUMBERS if kit in unproven else ()) for kit in names]
    with ProcessPoolExecutor(min(workers, len(jobs) or 1)) as pool: made = list(pool.map(pack_kit, *zip(*jobs))) if jobs else []
    for kit, (rows, sheet, r) in zip(names, made):
        kits[kit], sheets[kit] = rows, sheet; report += r
        if not kits[kit]: del kits[kit]
        if sheets[kit] is None: del sheets[kit]
    d = dict(schema=U.SCHEMA, about='Finished 2026 uniform pictures as differences to the pictures the build holds at its last kit step; written by tools/b81_uniforms/pack_final.py', sheets=dict(sorted(sheets.items())), kits=dict(sorted(kits.items())))
    d.update({k: old[k] for k in ('relief_from', 'digit_shift', 'number_place', 'optional', 'mud') if k in old})              # set by hand, not found by packing
    if old.get('wet'): d['wet'] = {k: v for k, v in old['wet'].items() if k in d['kits'] and k not in names}      # they belong to the old picture: tools/b81_uniforms/wet_rows.py finds new ones
    d['widths'] = {k: v for k, v in old.get('widths', {}).items() if k in d['kits'] and k not in names}; write_document(d, data)
    want = {f'{kit}.png' for kit in d['sheets']} | {'far_map.png'}
    for p in art.glob('*.png'):                  # this folder holds only what this tool writes
        if p.name not in want: p.unlink()
    return d, report


def replace_kit(folder, package, rows, sheet, out, kit):
    """Only the pictures in ``folder`` are new, every other one stays the document's: (rows, digest of the paint sheet, report lines)."""
    cs = T.parse_chunks(package); rows, report, paints, done = {p: dict(r) for p, r in rows.items()}, [], {}, {}; put = sorted(p.stem for p in Path(folder).glob('*.png'))
    kf.require(put and all(p in U.PARTS and rows.get(p) for p in put), f'{kit}: only a picture the document already holds can be replaced: {", ".join(put)}')
    kf.require(('sleeve' in put) == ('sleeve256' in put) or 'sleeve256' not in rows, f'{kit}: the sleeve needs both sizes')
    for part, row in rows.items():
        if part in ('splayer', 'names_widths'): continue
        index, name = U.PARTS[part]; old = U.picture(T.decode_chunk(package, cs[index])[0], cs[index], name); kf.require(U.sha_rgba(old) == row['before'], f'{kit}/{part}: another package')
        size = 256 if part == 'sleeve256' else row.get('size', old.shape[1]); paint = U._paint(sheet, row, (size if part == 'sleeve256' or 'size' in row else old.shape[0], size, 4)); art = U.unpack_picture(old, row.get('recolour'), paint, size)
        kf.require(U.sha_rgba(art) == row['after'], f'{kit}/{part}: not the packed picture')
        if part in put:
            art, colours, moved = load(Path(folder) / f'{part}.png', part, old.shape[:2]); recolour, paint = U.pack_picture(old, art); rows[part] = row = dict(before=row['before'], after=U.sha_rgba(art))
            if recolour: row['recolour'] = recolour
            kf.require((U.unpack_picture(old, recolour, paint, art.shape[1]) == art).all(), f'{kit}/{part}: the difference does not give the picture back'); report.append((kit, part, f'{colours} colours' + (f', reduced, largest move {moved}' if moved else '')))
        if paint is not None: paints[part] = paint
        if part in FAR or part == 'sleeve256': done[part] = art
    if 'splayer' in rows: rows['splayer'] = pack_far(package, {FAR[p]: a for p, a in done.items() if p in FAR}, done.get('sleeve256'))
    boxes, sheet = sheet_of(paints); b = io.BytesIO(); Image.fromarray(sheet).save(b, 'PNG', optimize=True); (Path(out) / f'{kit}.png').write_bytes(b.getvalue())
    for part, box in boxes.items(): rows[part]['paint'] = box
    return rows, hashlib.sha256(b.getvalue()).hexdigest(), report


def replace_pictures(final, packages, only=(), data=U.DATA, art=U.ART, workers=2):
    """FINAL_FOLDER/<KIT>/<part>.png take the place of the document's own pictures; all else stays. The kits' wet rows and widths go, wet_rows.py and --widths find them again."""
    d = U.document(data); names = sorted(only) or sorted(p.name for p in Path(final).iterdir()); report = []
    jobs = [(Path(final) / k, (Path(packages) / f'{k}.IFF').read_bytes(), d['kits'][k], U.load_sheet(k, d['sheets'].get(k), art), art, k) for k in names]
    with ProcessPoolExecutor(workers) as pool: made = list(pool.map(replace_kit, *zip(*jobs)))
    for k, (rows, sheet, r) in zip(names, made): d['kits'][k], d['sheets'][k] = rows, sheet; report += r; d.get('wet', {}).pop(k, None); d.get('widths', {}).pop(k, None)
    write_document(d, data); return d, report


def sync_allowlist(d, path=ROOT / 'packaging/release-allowlist.txt'):
    """The release ships the module, the document and exactly the sheets the document names."""
    text = Path(path).read_text(encoding='utf-8'); lines = [l for l in text.splitlines() if 'nfl2k5_uniform_art_2026' not in l and 'nfl2k5_uniform_far_2026' not in l]
    at = lines.index('mod_editor/core/nfl2k5_alt_fields.py') + 1; lines[at:at] = ['mod_editor/core/nfl2k5_uniform_art_2026.py', 'mod_editor/core/nfl2k5_uniform_far_2026.py']
    at = next(i for i, l in enumerate(lines) if l == 'data/nfl2k5_alt_fields/rules.json')
    lines[at:at] = ['data/nfl2k5_uniform_art_2026.json', 'data/nfl2k5_uniform_art_2026/far_map.png', *(f'data/nfl2k5_uniform_art_2026/{kit}.png' for kit in d['sheets'])]
    Path(path).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    if Path(path) == ROOT / 'packaging/release-allowlist.txt': subprocess.run([sys.executable, str(ROOT / 'packaging/write_install_manifest.py')], check=True, stdout=subprocess.DEVNULL)   # an install checks itself against this list


if __name__ == '__main__':
    if sys.argv[1:2] == ['--bench']: print(len(repack_bench(sys.argv[2])['kits']), 'kits'); sys.exit()
    if sys.argv[1:2] == ['--widths']: print(len(record_widths(sys.argv[2])['widths']), 'kits'); sys.exit()
    if sys.argv[1:2] == ['--replace']: [print(*r) for r in replace_pictures(sys.argv[2], sys.argv[3], sys.argv[4:])[1]]; sys.exit()
    proofs = sys.argv[2] if sys.argv[1:2] == ['--proven-numbers'] else None; args = sys.argv[3 if proofs else 1:]
    kf.require(len(args) >= 2, __doc__); d, report = main(args[0], args[1], args[2:], proofs=proofs); sync_allowlist(d)
    for r in report:
        if any(w in r[2] for w in ('reduced', 'same', 'widest')): print(*r)
    print(len(d['kits']), 'kits,', sum(len(p) for p in d['kits'].values()), 'pictures')
