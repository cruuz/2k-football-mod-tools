#!/usr/bin/env python3
"""Room for the original's smudges: a dry picture that uses (nearly) all 256 colours leaves none for the wet and dirty one, which shares its drawing, and the mud comes out in flat steps.
Where that happens the dry picture gives up colours: those nearest to each other become one, at most 8 of 255 steps away, which nobody sees.

  python3 tools/b81_uniforms/mud_room.py PACKAGES [--small PACKAGES64] [--write] [KIT ...]

Run it before wet_rows.py. PACKAGES as there. It rewrites the rows and paint sheets of the kits concerned; a finished picture that has room is left alone, so a second run changes nothing.
PACKAGES64: the same for the 64 MB version; needed for a kit whose row has a second starting state (``or``: only the big version finishes that picture once before)."""
from concurrent.futures import ProcessPoolExecutor
import hashlib, io, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'tools/b81_uniforms')]
import numpy as np
from PIL import Image
import nfl_txtr as T
import pack_final as P
import wet_rows as R
from mod_editor.core import nfl2k5_uniform_art_2026 as U

MOVE, MORE = 8, 12                                                              # the most a colour may move; and where that frees nothing, because a picture's colours were set in steps of 8 before
LADDER = (200, 180, 160)                                    # colours the dry picture keeps, tried in this order
PARTS = {'torso': 'jersey00', 'pants': 'pants00', 'sleeve': 'sleeve00', 'sleeve256': 'sleeve256', 'socks00': 'socks00'}


def merged(dry, keep, move=MOVE):
    """``dry`` in ``keep`` colours: again and again the two that lose least become the more frequent one. Whole numbers only."""
    q, own, n = np.unique(dry.reshape(-1, 4), axis=0, return_inverse=True, return_counts=True); own = own.reshape(-1); q, n = q.astype(np.int64), n.astype(np.int64)
    to = np.arange(len(q)); live = np.ones(len(q), bool); far = np.int64(1) << 50
    if len(q) <= keep: return dry
    apart = np.abs(q[:, None] - q[None]).max(2); loss = ((q[:, None] - q[None]) ** 2).sum(2); loss[(apart > move) | (q[:, None, 3] != q[None, :, 3])] = far; np.fill_diagonal(loss, far)
    while live.sum() > keep:
        cost = np.where(live[:, None] & live[None], loss * np.minimum(n[:, None], 60), far * 60); i, j = divmod(int(cost.argmin()), len(q))      # i goes into j
        if cost[i, j] >= far: break
        if n[i] > n[j]: i, j = j, i
        mine = to == i
        if np.abs(q[mine] - q[j]).max() > move: loss[i, j] = loss[j, i] = far; continue
        to[mine] = j; n[j] += n[i]; live[i] = False
    return q[to][own].reshape(dry.shape).astype(np.uint8)


def loss_of_mud(dry, mud):
    """(mean, share over 4 steps) between the smudges wanted and what the free colours can show."""
    want = U._muddy(dry, mud)[..., :3]; u, own = np.unique(dry.reshape(-1, 4), axis=0, return_inverse=True)
    if len(u) >= 232: return 99, 1
    off = np.abs(U.shades(own.reshape(-1), want.reshape(-1, 3), U.MUD_SHADES).reshape(want.shape).astype(int) - want).max(2); return float(off.mean()), float((off > 4).mean())


def steps_of_mud(had, dry):
    """The same for a kit's own smudges: the share of the picture with visible steps, noise included."""
    want = U.second_picture(*had, dry, 'mud'); u, own = np.unique(dry.reshape(-1, 4), axis=0, return_inverse=True)
    return R.steps(want, U.shades(own.reshape(-1), want[..., :3].reshape(-1, 3), 256 if len(u) > 200 else U.MUD_SHADES, want.shape[1], 1).reshape(*want.shape[:2], 3))


def room(kit, file, mud, d):
    """({part: new dry picture}, {part: the pictures now})"""
    rows = d['kits'].get(kit, {}); raw = Path(file).read_bytes(); cs = T.parse_chunks(raw); sheet = U.load_sheet(kit, d['sheets'].get(kit)) if kit in d['sheets'] else None; new = {}
    for part, name in PARTS.items():
        if part == 'sleeve256' and part not in rows: continue
        old = in_package(raw, cs, part); had = [U.picture(T.decode_chunk(raw, cs[U.PARTS[part][0]])[0], cs[U.PARTS[part][0]], n) for n in (U.PARTS[part][1], U.PARTS[part][1] + '_mud')]
        own = part != 'sleeve256' and R.smudged(*had)                    # it keeps its own mud, and needs room only where that is drawn anew
        if own and part not in rows: continue
        art = finished(old, rows.get(part), sheet, part)
        if art is None: continue
        if own:
            lost = lambda dry: steps_of_mud(had, dry)
            if lost(art) <= R.PART: continue
            best = art
            for keep in LADDER:
                if len(np.unique(art.reshape(-1, 4), axis=0)) > keep: best = merged(art, keep)
                if lost(best) <= R.PART: break
            off = np.abs(best.astype(int) - art).max(2)
            if (best != art).any(): new[part] = best, (len(np.unique(art.reshape(-1, 4), axis=0)), len(np.unique(best.reshape(-1, 4), axis=0)), round(100 * float((off > 0).mean()), 2), int(off.max()), 'own', round(lost(best), 3))
            continue
        best = art; was = loss_of_mud(art, mud[U.MUDDY[name]])
        if was[0] <= 1.5 and was[1] <= .04 or len(np.unique(art.reshape(-1, 4), axis=0)) <= LADDER[-1]: continue
        for keep in LADDER:
            best = merged(art, keep); best = merged(art, keep, MORE) if len(np.unique(best.reshape(-1, 4), axis=0)) >= 232 else best; mean, share = loss_of_mud(best, mud[U.MUDDY[name]])
            if mean <= 1.5 and share <= .04: break
        off = np.abs(best.astype(int) - art).max(2)
        if (best != art).any(): new[part] = best, (len(np.unique(art.reshape(-1, 4), axis=0)), len(np.unique(best.reshape(-1, 4), axis=0)), round(100 * float((off > 0).mean()), 2), int(off.max()), round(mean, 1), round(share, 2))
    return raw, cs, sheet, new


def in_package(raw, cs, part): i, name = U.PARTS[part]; return U.picture(T.decode_chunk(raw, cs[i])[0], cs[i], name)
def form(row, part, old): size = 256 if part == 'sleeve256' else row.get('size', old.shape[1]); return size if size != old.shape[1] else old.shape[0], size, 4
def finished(old, row, sheet, part):
    if row is None: return old
    if U.sha_rgba(old) != row['before']: return None
    s = form(row, part, old); return U.unpack_picture(old, row.get('recolour'), U._paint(sheet, row, s), s[1])


def one(job):
    kit, file, mud, small = job; d = U.document(); raw, cs, sheet, new = room(kit, file, mud, d)
    if not new: return kit, None, {}
    rows = dict(d['kits'].get(kit, {})); two = next((p for p, r in rows.items() if 'or' in r), None); P.kf.require(two is None or small and two not in new, f'{kit}: two starting states'); paints = {}; said = {p: s for p, (_, s) in new.items()}
    first = (Path(small) / f'{kit}.IFF').read_bytes() if two else raw; fs = T.parse_chunks(first)
    if two and 'paint' in rows[two]['or']: paints['second'] = U._paint(sheet, rows[two]['or'], form(rows[two], two, in_package(raw, cs, two)))
    for part, row in rows.items():
        if part in ('splayer', 'names_widths') or part in new or 'paint' not in row: continue
        paints[part] = U._paint(sheet, row, form(row, part, in_package(raw, cs, part)))
    for part, (art, _) in new.items():
        old = in_package(raw, cs, part); recolour, paint = U.pack_picture(old, art); size = {k: v for k, v in rows.get(part, {}).items() if k == 'size'}
        rows[part] = {**size, 'before': U.sha_rgba(old), 'after': U.sha_rgba(art), **({'recolour': recolour} if recolour else {})}
        if paint is not None: paints[part] = paint
    data = s2 = None
    if paints:
        boxes, s2 = P.sheet_of(paints); b = io.BytesIO(); Image.fromarray(s2).save(b, 'PNG', optimize=True); data = b.getvalue()
        for part, box in boxes.items():
            if part == 'second': rows[two] = {**rows[two], 'or': {**rows[two]['or'], 'paint': box}}
            else: rows[part] = {**rows[part], 'paint': box}
    done = {p: finished(in_package(first, fs, p), rows[p], s2, p) for p in (*P.FAR, 'sleeve256') if p in rows}
    for p, a in done.items(): P.kf.require(a is not None and U.sha_rgba(a) == rows[p]['after'], f'{kit}/{p}: the difference does not give the picture back')
    if 'splayer' in rows:
        far = lambda package: P.pack_far(package, {P.FAR[p]: a for p, a in done.items() if p in P.FAR}, done.get('sleeve256')); rows['splayer'] = {'small': far(first)['small'], 'big': far(raw)['big']}
    rows = dict(sorted(rows.items(), key=lambda r: (r[0] == 'splayer', r[0]))); widths = {}
    for size, package in (('big', raw), ('small', first)):               # builds the kit in both sizes; a second run changes nothing
        out, info = U.rebuild_kit(package, rows, s2, size == 'big'); P.kf.require(out is not None and not info['kept'], f'{kit}: not every picture was written {info}'); again, note = U.rebuild_kit(out, rows, s2, size == 'big')
        P.kf.require(again is None and not note['kept'], f'{kit}: a second run changes something')
        if 'widths' in info: widths[size] = info['widths']
    return kit, (rows, data, widths), said


def main(packages, only=(), write=False, small=None):
    d = U.document(); mud = U.mud_maps(lambda k: (Path(packages) / f'{k}.IFF').read_bytes(), d['mud'], True); jobs = [(k, Path(packages) / f'{k}.IFF', mud, small) for k in only or sorted(d['kits']) if (Path(packages) / f'{k}.IFF').is_file()]; n = 0
    with ProcessPoolExecutor(int(os.environ.get('WORKERS', 4))) as pool:
        for kit, made, said in pool.map(one, jobs):
            if not made: continue
            n += 1; print(kit, *(f'{p} {a} to {b} colours, {c}% of it moves, most {m}; mud off {e}, over 4 steps {s}' for p, (a, b, c, m, e, s) in said.items()), sep=' | ', flush=True)
            rows, data, widths = made; d['kits'][kit] = rows
            if write and data: (U.ART / f'{kit}.png').write_bytes(data)
            if data: d['sheets'][kit] = hashlib.sha256(data).hexdigest()
            else: d['sheets'].pop(kit, None)
            d['widths'][kit] = {**widths, **({'names': d['widths'][kit]['names']} if 'names' in d['widths'].get(kit, {}) else {})}
    if write: P.write_document(d, U.DATA)
    return n


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--write']; small = None
    if '--small' in args: i = args.index('--small'); small = args[i + 1]; del args[i:i + 2]
    P.kf.require(args, __doc__); print(main(args[0], args[1:], '--write' in sys.argv, small), 'uniforms made room')
