#!/usr/bin/env python3
"""b81-uniform-detail: new Team Select cards for the kits with finished 2026 art (nfl2k5_uniform_art_2026), and only for those.

  1  cards_final.py job     PACKAGES RETAIL_DISC JOB KIT... the kits as the build writes them, with the jersey fabric -> pictures and Blender job (render it with render.sh there)
  2  cards_final.py compose JOB CARDS OUT KIT...           garment into today's card CARDS/<file>; the helmet in front keeps every pixel
                                                         that the kit's own new helmet picture does not change
  3  cards_final.py pins    OUT DISC INDEX INVENTORY PACKAGES   the Studio's normal import of each new card, and its row in data/nfl2k5_b81_uniform_cards.json

Camera, light and materials are those of cards_unif.py. The helmet (with its two texel fringe) is the same area in all 178 cards; it is
kept in card_helmet_mask.png beside this file, recovered from the masters of the November run. card_helmet_cloth.png says how much of each
pixel in that area is really the jersey behind it (the fringe, the gaps of the facemask), worked out from home and road cards of one club:
there the new jersey goes in too, or the edge would keep pieces of the old numbers.
"""
import hashlib, json, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'tools/b77'), str(ROOT / 'tools/b81_uniforms')]
import numpy as np
from PIL import Image
from scipy import ndimage
import cards_unif as K
import nfl_txtr as T
from mod_editor.core import nfl2k5_relief_2026 as relief, nfl2k5_uniform_art_2026 as U

MASK, PINS = Path(__file__).with_name('card_helmet_mask.png'), ROOT / 'data/nfl2k5_b81_uniform_cards.json'
PARTS = ('torso', 'sleeve', 'pants', 'digit_jersey_3', 'digit_jersey_0', 'digit_arm_3', 'digit_arm_0')
BUMPS = {'bump_jersey': 45, 'bump_sleeve': 46, 'bump_pants': 47}
SHELL = Path(os.environ.get('B81_HELMET_POINTS', 'helmet_points.json'))      # the helmet's points, read from a finished disc; name the file in B81_HELMET_POINTS
CLOTH = [MASK.with_name(f'card_helmet_cloth_{t}.png') for t in 'ab']      # the cards show two types of face mask; the Browns have one at home and the other on the road
BAR = MASK.with_name('card_front_bar_b.png')
SEEN_A = ('22H5', '22A5')                            # black and gold stripes behind the bars mislead the comparison; the old cards show the first type
OTHER = 60                                          # a helmet pixel of the old card this far from the kit's own helmet shows something else
PATCH = 120                                         # and only in one piece of at least so many pixels
SHADES = 10                                         # a helmet shade in 256 colours may not cost the garment more than this, mean per channel


def calm(relief):
    """The Seahawks' relief has a mesh ten times as strong as any other kit's, four texels wide: on a 256 pixel card it turns into coarse dots.
    Such a mesh is taken out for the card, folds and seams stay; every other relief is left as it is."""
    slope = relief[..., :3].astype(float) / 127.5 - 1; h, w = slope.shape[:2]; front = slope[h * 5 // 16:h * 7 // 8, w // 8:w * 3 // 8, :2]
    if (front - ndimage.uniform_filter(front, (4, 4, 1))).std() < .06: return relief
    soft = ndimage.gaussian_filter(slope, (2, 2, 0)); soft /= np.maximum(np.linalg.norm(soft, axis=2, keepdims=True), 1e-6); inside = np.linalg.norm(slope, axis=2) > .5
    out = relief.copy(); out[inside, :3] = np.round((soft[inside] + 1) * 127.5); return out


def fabric(raw, new, kit, document, retail):
    """{bump part: RGBA} as the Studio's jersey fabric step writes them on this kit (it runs before the uniform art step); every map is checked
    against its pin. RAW is the last release's package, NEW the finished one: the collar opening comes from the torso the fabric was drawn for."""
    out = {}
    for row in document['slots']:
        if row['selector'] != kit: continue
        part = row['slot']; before = package_map(raw, part)
        if U.sha_rgba(before) == row['composed_sha256']: out[part] = before; continue         # the last release already wears it (pants)
        for package in (raw, new):
            try: out[part] = relief.authored_map(document, row, retail, before, relief.torso_rgba(package)); break
            except ValueError as wrong: problem = wrong
        else: raise problem
    U.kf.require(set(out) == set(BUMPS), f'{kit}: fabric maps missing: {sorted(set(BUMPS) - set(out))}'); return out


def package_map(package, part):
    c = T.parse_chunks(package)[BUMPS[part]]; decoded = T.decode_chunk(package, c)[0]; t = T.parse_texture(decoded, c); U.kf.require(t.name == part and t.format_name == 'A8R8G8B8', f'{part}: {t.name} {t.format_name}')
    return np.frombuffer(T.texture_to_rgba(decoded, c, t), np.uint8).reshape(t.height, t.width, 4)      # relief: 32 bit pictures, not 256 colours


def closer(picture, part, shift):
    """A digit as the game shows it when its kit carries a spacing: the 3 (tens) goes right, the 0 (ones) goes left. The game moves the picture on the jersey, the card the picture itself."""
    by = shift[0] if part.endswith('_3') else -shift[1]
    return picture if not by else np.rint(np.clip(ndimage.shift(picture.astype(float), (0, by * picture.shape[1] / 64, 0), order=1, mode='nearest'), 0, 255)).astype(np.uint8)


def material_files(package, folder, maps):
    """The pictures a card needs, read back out of a finished package; the relief as the fabric step leaves it."""
    folder.mkdir(parents=True, exist_ok=True); cs = T.parse_chunks(package); out = {}
    for part in (*PARTS, *BUMPS):
        if part in BUMPS: a = calm(maps[part]) if part == 'bump_jersey' else maps[part]
        else: index, name = U.PARTS[part]; raw = T.decode_chunk(package, cs[index])[0]; a = closer(U.picture(raw, cs[index], name), part, U.shift_of(raw, cs[index]) if 'digit_jersey' in part else (0, 0))
        path = folder / f'{part}.png'
        Image.fromarray(np.ascontiguousarray(a), 'RGBA').save(path); out[part] = {'new': str(path), 'new_rgba': K.sha(a.tobytes())}
    return out


def helmet_items(raw, new, kit, folder):
    """Last release's helmet and the new one, in the card's own view; compose() takes over only what differs between the two."""
    items = []; index, name = U.PARTS['helmet_helmet02']
    for phase, package in (('old', raw), ('new', new)):
        chunk = T.parse_chunks(package)[index]; file = folder / 'art' / kit / f'helmet02_{phase}.png'; Image.fromarray(U.picture(T.decode_chunk(package, chunk)[0], chunk, name), 'RGBA').save(file)
        items.append({'tex': {k: str(file) for k in ('HI_HELMET_C', 'HELMET_C_accessories', 'LOGO_helmet_C')}, 'hide': K.U.BODY_HIDE + K.U.HEAD_HIDE, 'uv_scale': K.U.UV_SCALE, 'shell': 'C', 'facemask': 'FACEMASK12',
                      'facemask_rgb': [128, 128, 128], 'views': [K.U.view('helmet', 'H', folder / 'layers' / f'{kit}_helmet_{phase}.png')]})
    return items


def job(packages, retail_disc, folder, kits):
    folder = Path(folder).resolve(); d = U.document(); items = []; cloth = relief.relief_b81u(); retail = relief.retail_maps(cloth, retail_disc); U.kf.require(retail is not None, 'not the retail disc the fabric starts from'); (folder / 'layers').mkdir(parents=True, exist_ok=True); (folder / 'cache').mkdir(exist_ok=True)
    for kit in kits:
        raw = (Path(packages) / f'{kit}.IFF').read_bytes(); key = hashlib.sha256(raw + json.dumps(d['kits'].get(kit, {}), sort_keys=True).encode() + (str(d['sheets'].get(kit)) + json.dumps(d.get('digit_shift', {}).get(kit) or '')).encode()).hexdigest()[:16]; done = folder / 'packages' / f'{kit}_{key}.IFF'
        if done.is_file(): new = done.read_bytes()          # built by an earlier run from the same pictures
        elif kit not in d['kits']: new = raw; done.parent.mkdir(exist_ok=True); done.write_bytes(raw)      # this release changes only its fabric
        else:
            new, note = U.rebuild_kit(raw, d['kits'][kit], U.load_sheet(kit, d['sheets'].get(kit)), True, d.get('widths', {}).get(kit), d.get('digit_shift', {}).get(kit)); U.kf.require(new is not None and not note['kept'], f'{kit}: {note}')
            done.parent.mkdir(exist_ok=True); part = done.with_suffix('.part'); part.write_bytes(new); part.replace(done)
        maps = fabric(raw, new, kit, cloth, retail); drawn = {p: U.sha_rgba(a) for p, a in maps.items()}; (folder / 'cache' / f'{kit}_fabric.json').write_text(json.dumps(drawn)); m = material_files(new, folder / 'art' / kit, maps)
        items += [K.item(m, 'new', view, folder / 'layers' / f'{kit}_{view}.png', folder / 'cache') for view in K.CAMERA_INPUTS]
        if 'helmet_helmet02' in d['kits'].get(kit, {}): items += helmet_items(raw, new, kit, folder)
        print(kit, flush=True)
    shell = {}
    if any('HI_HELMET_C' in i['tex'] for i in items): (folder / 'shellc.json').write_bytes(SHELL.read_bytes()); shell = dict(replace_parts=K.U.native_shellc(folder / 'shellc.json'))
    (folder / 'job.json').write_text(json.dumps(dict(**shell, head='@MODELS@/hi_head_o3c115.gltf', body='@MODELS@/hi_body_o3c114.gltf', arms_down=K.U.LAYOUT['arms_down'], morphs=K.U.LAYOUT['morphs'], items=items)).replace(str(folder), '@JOB@'))


SEEN = ('torso', 'sleeve', 'sleeve256', 'pants', 'digit_jersey_3', 'digit_jersey_0', 'digit_arm_3', 'digit_arm_0', 'helmet_helmet02', 'bump_jersey', 'bump_sleeve', 'bump_pants')


def pictures(package):
    """{part: SHA-256} of every picture a menu card shows, read from a kit package."""
    cs = T.parse_chunks(package); out = {}
    for part in SEEN:
        if part not in U.PARTS: continue
        index, name = U.PARTS[part]; raw = T.decode_chunk(package, cs[index])[0]; pic = U.picture(raw, cs[index], name)
        if part in ('digit_jersey_3', 'digit_jersey_0') and any(s := U.shift_of(raw, cs[index])): out['spacing' + part[-2:]] = f'{s[part[-1] == "0"]:.2f}'
        if part.startswith('sleeve') and (pic.shape[0] == 256) != (part == 'sleeve256'): continue
        out[part] = U.sha_rgba(pic)
    return out


def stale(kit, drawn, packages, rows):
    """The parts that the card shows otherwise than the packed kit: the card must show what ships."""
    first = pictures((Path(packages) / f'{kit}.IFF').read_bytes()); first.update({r['slot']: r['composed_sha256'] for r in relief.relief_b81u()['slots'] if r['selector'] == kit})
    want = {p: rows[p]['after'] if p in rows else first[p] for p in drawn if p in rows or p in first}; close = U.document().get('digit_shift', {}).get(kit)
    want.update({'spacing_3': f'{close[3][0]:.2f}', 'spacing_0': f'{close[0][1]:.2f}'} if close else {})
    return sorted([p for p, v in want.items() if v != drawn.get(p)] + [p for p in ('sleeve256', 'helmet_helmet02') if p in rows and p not in drawn] + [p for p in drawn if p not in want])


def new_helmet(layers, kit, now, want, inside):
    """The changed parts of the helmet (a new logo, a smudge gone) from the two helmet renders, and every part where the old card shows another
    helmet than the kit really wears (12/22: the Jaguars' card still had an older logo); the rest keeps its pixels."""
    files = [layers / f'{kit}_helmet_{p}.png' for p in ('old', 'new')]
    if not all(f.is_file() for f in files): return want, np.zeros(inside.shape, bool)
    old, new = (np.asarray(K.U.box_reduce(K.U.saturate(Image.open(f)), 256)).astype(float) for f in files); solid = (old[..., 3] > 250) & (new[..., 3] > 250) & inside
    apart = now[..., :3] - new[..., :3]; usual = np.median(apart[solid], 0) if solid.any() else 0; apart = np.where(solid, np.abs(apart - usual).max(-1), 0); square = np.ones((3, 3))
    clear = ndimage.binary_closing(ndimage.binary_opening(apart > OTHER, np.ones((2, 2))), square); parts, _ = ndimage.label(clear); large = np.bincount(parts.ravel()) >= PATCH; large[0] = False; seed = large[parts]     # a whole logo or stripe, not an air hole or an edge
    parts, _ = ndimage.label(ndimage.binary_closing(apart > OTHER * 0.4, square) | seed, square); whole = np.isin(parts, np.unique(parts[seed])) & (parts > 0); other = ndimage.binary_closing(np.pad(whole, 12), square, 8)[12:-12, 12:-12] & solid if seed.any() else seed      # and then all of it, faint rests too
    differs = solid & ((np.abs(new - old)[..., :3].max(-1) > 14) | other); area = ndimage.binary_dilation(ndimage.binary_closing(differs, np.ones((3, 3)), 2), np.ones((3, 3))) & solid; out = want.copy()
    calm = solid & ~ndimage.binary_dilation(area, np.ones((3, 3)), 2); shift = now[..., :3].astype(float) - old[..., :3]                     # this rig against the card's own rig, smooth over the shell
    weight = ndimage.gaussian_filter(calm.astype(float), 12); level = np.dstack([ndimage.gaussian_filter(np.where(calm, shift[..., c], 0), 12) / np.maximum(weight, 1e-6) for c in range(3)])
    out[area, :3] = np.clip(new[area, :3] + level[area] + .5, 0, 255).astype(np.uint8); print(kit, 'helmet pixels', int(area.sum()), 'this rig against the card', np.abs(shift[calm]).mean().round(1), flush=True)
    return out, area


def shades(want, now, edit, rounds=16):
    """The card's 256 colours. K.native_palette seeds them; the free ones then move to the middle of the shades they stand for, so a dark
    garment keeps its folds (the project's sheet, 12/22: grey and pink patches on the Browns' brown pants). The helmet's own colours stay."""
    card = K.native_palette(want, now, edit); solid = edit & (now[..., 3] == 255)
    if not solid.any(): return card
    fixed = np.unique(now[~edit & (now[..., 3] == 255)][:, :3], axis=0).astype(float); held = {tuple(c) for c in fixed.astype(int)}; seen = np.unique(card[solid][:, :3], axis=0)
    free = np.array([c for c in seen if tuple(int(v) for v in c) not in held], float).reshape(-1, 3)
    if not len(free): return card
    # a see-through pixel inside the picture only takes a colour of its own alpha; the seed leaves it white where none is near: the worst twelve at most get one from the solid shades
    inside = ndimage.distance_transform_edt(now[..., 3] > 0) > 3; odd = edit & inside & (now[..., 3] > 32) & (now[..., 3] < 255); off = np.abs(card[..., :3].astype(int) - want[..., :3]).max(-1); odd &= off > 12; groups = {}
    for y, x in np.argwhere(odd): groups.setdefault((now[y, x, 3], *(want[y, x, :3] // 24)), []).append((y, x))
    worst = sorted(groups.values(), key=lambda g: -sum(off[p] for p in g))[:min(12, len(free) // 4)]; spent = len(worst)
    for g in worst: ys, xs = np.transpose(g); card[ys, xs, :3] = want[ys, xs, :3].astype(float).mean(0).round().astype(np.uint8)
    colours, back, count = np.unique(want[solid][:, :3], axis=0, return_inverse=True, return_counts=True); back = back.reshape(-1); colours = colours.astype(float)
    group = np.unique(colours // 8, axis=0, return_inverse=True)[1].reshape(-1); weight = count / np.sqrt(np.bincount(group, weights=count)[group]); best = None      # small marks (shield, swoosh) keep their say
    for _ in range(spent):                          # room for them: the colour that is missed least goes, never a small mark's only red
        every = np.vstack([fixed, free]); far = ((colours[:, None] - every[None]) ** 2).sum(-1); two = np.partition(far, 1, axis=1); loss = np.bincount(far.argmin(1), weights=weight * (two[:, 1] - two[:, 0]), minlength=len(every))[len(fixed):]; free = np.delete(free, loss.argmin(), 0)
    for _ in range(rounds):
        every = np.vstack([fixed, free]); far = ((colours[:, None] - every[None]) ** 2).sum(-1); pick = far.argmin(1); miss = far[np.arange(len(colours)), pick]; total = (miss * weight).sum()
        if best is None or total < best[0]: best = total, every[pick]
        mass = np.bincount(pick, weights=weight, minlength=len(every))[len(fixed):]; middle = np.stack([np.bincount(pick, weights=weight * colours[:, c], minlength=len(every))[len(fixed):] for c in range(3)], 1)
        free = np.where(mass[:, None] > 0, np.round(middle / np.maximum(mass, 1e-9)[:, None]), free)
        idle = np.flatnonzero(mass == 0); worst = np.argsort(-miss * weight)[:len(idle)]; free[idle[:len(worst)]] = colours[worst]
    card[solid, :3] = best[1][back].astype(np.uint8)
    return card


def face_mask(shares, now, body):
    """Which type of face mask is on this card: where only one type leaves cloth free, the old card shows cloth or a bar."""
    a, b = (s[..., 0] for s in shares); solid = now[..., 3] == 255; far = np.abs(body - now[..., :3]).max(-1); free = [np.median(far[solid & (x == 1) & (y == 0)]) for x, y in ((a, b), (b, a))]
    U.kf.require(abs(free[0] - free[1]) >= 3, f'face mask type is not clear: {free}'); return shares[int(free[1] < free[0])], [round(float(v)) for v in free]


def front_bar(want, now, share, edit):
    """Type b: the bar in front of the chin, whole. On most old cards only loose dots of it were left. Shape and light are taken from the cards that still show it, the colour from the mask's other bars."""
    bar = np.asarray(Image.open(BAR)).astype(float); alpha = bar[..., 3:] / 255 * (now[..., 3:] > 200); rows, cols = np.mgrid[:256, :256]
    ref = np.median(now[(share[..., 0] == 0) & (rows >= 230) & (rows <= 250) & (cols >= 118) & (cols <= 127)][:, :3], 0); there = alpha[..., 0] > 0
    want[there, :3] = np.clip(want[..., :3] * (1 - alpha) + ref * bar[..., :1] / 128 * alpha + .5, 0, 255)[there].astype(np.uint8); edit |= there


SEAMS = (392, 487, 551, 769)      # rows of the 1024 render where two parts of the body model meet; body and camera are the same for every kit


def without_seams(path, clean):
    """A copy of the render without hairlines: one or two pixels high, at least twelve long, only in the rows of SEAMS, elsewhere it is drawn."""
    a = np.asarray(Image.open(path).convert('RGBA')).astype(int)
    for high in (2, 1):
        up, down = a[:-high - 1], a[high + 1:]; between = (up + down) // 2; rows = [a[1 + i:len(a) - high + i] for i in range(high)]; far = np.max([np.abs(r - between).max(-1) for r in rows], 0)
        line = (far > 2) & (np.abs(up - down).max(-1) * 2 < far) & np.all([r[..., 3] == 255 for r in rows], 0); line[[y for y in range(len(line)) if min(abs(y + 1 - r) for r in SEAMS) > 1]] = False; line = ndimage.binary_opening(line, np.ones((1, 12))); fill = between[line]
        for r in rows: r[line] = fill
    clean.mkdir(exist_ok=True); Image.fromarray(a.astype(np.uint8), 'RGBA').save(clean / path.name); return clean / path.name


def compose(folder, cards, out, kits):
    keep = np.asarray(Image.open(MASK)) > 0; pins = json.loads(PINS.read_text(encoding='utf-8'))['cards']; out = Path(out); (out / 'files').mkdir(parents=True, exist_ok=True); report = {}
    shares = [np.asarray(Image.open(f)).astype(float)[..., None] / 255 for f in CLOTH]
    for kit in kits:
        name = K.card_name(kit); pin = pins[name]; now = K.rgba(Path(cards) / (pin['file'] or f'b81unif_{name}.png')); U.kf.require(K.sha(now.tobytes()) == pin['new_rgba_sha256'], f'{name}: not the card of the build')
        new = K.garment({v: without_seams(Path(folder) / 'layers' / f'{kit}_{v}.png', Path(folder) / 'clean') for v in K.CAMERA_INPUTS}); edit = (now[..., 3] > 0) & (new[..., 3] > 0) & ~keep; want = now.copy()
        want[edit, :3] = np.clip(np.floor(new[edit, :3] / (new[edit, 3:4] / 255.0) + 0.5), 0, 255).astype(np.uint8); 
        body = np.clip(new[..., :3] / np.maximum(new[..., 3:4] / 255.0, 1e-6), 0, 255); share, sure = (shares[0], ['seen: type a']) if kit in SEEN_A else face_mask(shares, now, body); print(kit, 'face mask', 'ab'[share is shares[1]], sure, flush=True); typeb = share is shares[1]
        if typeb: share = np.maximum(share, np.asarray(Image.open(BAR)).astype(float)[..., 1:2] / 255)      # the loose dots of the front bar become cloth first
        near = ndimage.distance_transform_edt(~(keep & (share[..., 0] == 0)), return_distances=False, return_indices=True); rim = (now[..., 3] > 0) & (new[..., 3] > 0) & (share[..., 0] > 0); mixed = np.floor(share * body + (1 - share) * now[near[0], near[1], :3] + .5); mixed = np.clip(mixed, np.minimum(body, now[..., :3]), np.maximum(body, now[..., :3]))      # never brighter or darker than both the old pixel and the new cloth
        short = (now[..., 3] > 0) & (new[..., 3] == 0) & ~keep; away, where = ndimage.distance_transform_edt(new[..., 3] == 0, return_indices=True); short &= away <= 2.9     # outline pixels just outside the new cloth took the old cloth's colour
        want[short, :3] = body[where[0], where[1], :3][short]; edit |= short
        want, helmet = new_helmet(Path(folder) / 'layers', kit, now, want, keep & (share[..., 0] == 0)); edit |= helmet
        rim &= (np.abs(mixed - now[..., :3]).max(-1) > 16) & (np.abs(body - now[..., :3]).max(-1) > 16); want[rim, :3] = mixed[rim]; edit |= rim
        if typeb: front_bar(want, now, share, edit)
        solid = edit & (new[..., 3] >= 250) & (ndimage.distance_transform_edt(now[..., 3] > 0) > 3); first = now; now = now.copy(); now[solid, 3] = want[solid, 3] = 255      # the old card was a little see-through in the middle of the cloth
        card = shades(want, now, edit)
        U.kf.require(len(np.unique(card.reshape(-1, 4), axis=0)) <= 256 and (card[~edit] == now[~edit]).all() and (card[..., 3] == now[..., 3]).all(), f'{name}: helmet or outline changed'); off = float(np.abs(card[edit, :3].astype(int) - want[edit, :3]).mean())
        U.kf.require(off <= SHADES, f'{name}: 256 colours are not enough ({off:.1f})'); path = out / 'files' / f'b81unif_{name}.png'; Image.fromarray(card, 'RGBA').save(path)
        report[name] = dict(selector=kit, file=path.name, new_file_sha256=K.sha(path.read_bytes()), new_rgba_sha256=K.sha(card.tobytes()), stored_rgba_sha256=K.sha(card.tobytes()), master_rgba_sha256=K.sha(want.tobytes()), changed_pixels=int((card != first).any(-1).sum()), colour_error=round(off, 2))
        source = sorted((Path(folder) / 'packages').glob(f'{kit}_*.IFF'), key=lambda p: p.stat().st_mtime); report[name]['drawn'] = dict(pictures(source[-1].read_bytes()), **json.loads((Path(folder) / 'cache' / f'{kit}_fabric.json').read_text())) if source else {}
        print(name, report[name]['changed_pixels'], off, flush=True)
    lines = [f"{r['file']}, {pins[n]['new_file_sha256'] or pins[n]['source_file_sha256']}, {r['new_file_sha256']}" for n, r in sorted(report.items())]     # for the release copy of the private art
    (out / 'LIST.txt').write_text('file name, old SHA-256, new SHA-256\n' + '\n'.join(lines) + '\n')
    (out / 'cards.json').write_text(json.dumps(report, indent=1) + '\n')


def with_club_mark(name, slot, row, before):
    """Is ``slot`` the pinned card plus the mark the Jaguars logo step paints on it later in a build? Checked by painting the pinned card again (its file is in ``before``)."""
    from mod_editor.core import nfl2k5_jaguars_logo_2026 as J, nfl2k5_menu_helmet_w2026 as H
    spot = J.HELMET_CARDS.get(('logos', name.removesuffix('_256')))
    if spot is None or before is None: return False
    old = np.asarray(Image.open(Path(before) / row['file']).convert('RGBA'))
    if K.sha(np.ascontiguousarray(old).tobytes()) != row['stored_rgba_sha256']: return False
    return H.requantise(slot, J.paint_helmet_card_rgba(old, spot).astype(np.int64), H.read_slot(slot)[2]) == slot


def pins(out, disc, index, inventory, packages, before=None):
    """The normal import; only the rows of the new cards change, the chain to the incoming card stays."""
    import card_payload as P, apply_cards
    out = Path(out); doc = json.loads(PINS.read_text(encoding='utf-8')); report = json.loads((out / 'cards.json').read_text()); native = out / 'native'; native.mkdir(exist_ok=True); rows = U.document()['kits']
    for name, r in report.items(): old = stale(r['selector'], r.get('drawn') or {}, packages, rows.get(r['selector'], {})) if r.get('drawn') else ['not recorded']; U.kf.require(not old, f'{name}: drawn from other pictures than the packed kit: {old}')
    with K.OuterImage(Path(disc), writable=False) as archive:
        for name, r in report.items():
            _, digest, size = P.compile_one((name, out / 'files' / r['file'], r['new_file_sha256'], r['stored_rgba_sha256'], Path(index), Path(inventory), native))
            row = doc['cards'][name]; _, old = K.slots.locate(archive, 'logos', name.removesuffix('_256')); blob = (native / f'{name}.txtr.bin').read_bytes(); after = blob + old[len(blob):]
            U.kf.require((K.sha(old) in (row['reviewed_slot_sha256'], row['new_slot_sha256']) or with_club_mark(name, old, row, before)) and apply_cards.stored(after)[0] == r['stored_rgba_sha256'], f'{name}: another card on this disc, or read-back differs')
            row.update({k: r[k] for k in ('file', 'new_file_sha256', 'new_rgba_sha256', 'stored_rgba_sha256', 'master_rgba_sha256', 'changed_pixels')}, replacement_sha256=digest, replacement_size=size, new_slot_sha256=K.sha(after)); print(name, flush=True)
    PINS.write_text(json.dumps(doc, indent=1, sort_keys=True) + '\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    step, *a = sys.argv[1:]
    if step == 'job': job(a[0], a[1], a[2], a[3:])
    elif step == 'compose': compose(a[0], a[1], a[2], a[3:])
    elif step == 'pins': pins(*a)
    elif step == 'fresh':                          # cards_final.py fresh OUT PACKAGES: is every card drawn from the kit as packed now?
        rows = U.document()['kits']; bad = 0
        for n, r in json.loads((Path(a[0]) / 'cards.json').read_text()).items(): old = stale(r['selector'], r.get('drawn') or {}, a[1], rows.get(r['selector'], {})) if r.get('drawn') else ['not recorded']; bad += bool(old); print(r['selector'], 'as packed' if not old else 'OLD: ' + ' '.join(old), flush=True)
        sys.exit(bool(bad))
    else: sys.exit(__doc__)
