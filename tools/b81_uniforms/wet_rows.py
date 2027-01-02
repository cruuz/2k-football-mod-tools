#!/usr/bin/env python3
"""The wet and dirty pictures (one and the same in this game): finds the wrong ones and writes the list ``wet`` of nfl2k5_uniform_art_2026.json.

  python3 tools/b81_uniforms/wet_rows.py PACKAGES [--write] [KIT ...]

PACKAGES/<KIT>.IFF are the kit packages of the build as they reach the step with the finished art. Every picture is compared with the wanted one: a kit with
real smudges keeps them wherever the cloth has the same colour, any other shows the wet share the original disc gives that piece. What is more than 24 steps
off on more than 2 percent of a picture gets a row, and so do a jersey, trousers, sleeve or sock whose own smudges end in visible steps. Kits without a name in the list stay as they are; with KIT names only those are looked at again.
"""
from concurrent.futures import ProcessPoolExecutor
import os, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'tools/b81_uniforms')]
import numpy as np
import nfl_txtr as T
import pack_final as P
from mod_editor.core import nfl2k5_uniform_art_2026 as U

#: percent of the dry picture, measured on the original disc (the sock: darker toward the shoe); a piece not named was never flat
SHARE = dict(jersey00=93, pants00=93, sleeve00=93, socks00='sock', elbowpad05=88, elbowpad06=100, elbowpad07=94, longsleeve02=92, longsleeve03=92, shoes09=92, shoes10=93)
OFF, PART = 24, .02
#: tried in this order where the package is short of room: (smudges in single texels or in blocks, shades); at the very end the jersey is wet only and the mud stays on trousers, socks and sleeves, or only on the last two
SHADES = (('disc', ()), ('disc2', ()), ('disc2', (200,)), ('disc2', (176,)), ('disc2', (144,)), ('disc2', (112,)), ('disc2', (80,)), ('disc2', (48,)), ('no jersey', (128,)), ('no jersey', (96,)), ('no jersey', (64,)), ('no jersey', (32,)), ('no jersey', (1,)), ('small pieces', ()), ('none', ()))
BARE = {'no jersey': ('jersey00',), 'small pieces': ('jersey00', 'pants00'), 'none': tuple(U.MUDDY)}                 # wet without mud there


def smudged(dry, wet):
    """Real smudges: one and the same dry colour has many wet ones. A flat import has one or two. Counted under the most frequent dry colour (3 shades are
    enough) and under all of them together (15): on a black shoe or a dark sleeve the mud lies beside the most frequent one."""
    a, w = (x[..., :3].astype(np.int64).reshape(-1, 3) for x in (dry, wet)); u, n = np.unique(a, axis=0, return_counts=True); m = np.abs(a - u[n.argmax()]).max(1) <= 3
    v, c = np.unique(w[m] // 4, axis=0, return_counts=True)
    if ((c >= 4) & (np.abs(v - v[c.argmax()]).max(1) >= 3)).sum() >= 3: return True
    _, own = np.unique(a // 8, axis=0, return_inverse=True); p, n = np.unique(np.concatenate([own.reshape(-1, 1), w // 6], 1), axis=0, return_counts=True)
    order = np.lexsort((n, p[:, 0])); usual = np.zeros((p[-1, 0] + 1, 3), np.int64); usual[p[order, 0]] = p[order, 1:]                      # the last one of each group is its most frequent
    return bool(((np.abs(p[:, 1:] - usual[p[:, 0]]).max(1) >= 2) & (n >= 3)).sum() >= 15)


def steps(wanted, made):
    """Share of a picture where smooth mud ends in visible steps: the averages of 7 x 7 texels, in which noise disappears, lie more than 2 of 255 apart."""
    def soft(a): c = np.pad(a[..., :3].astype(np.int64), ((4, 3), (4, 3), (0, 0)), mode='edge').cumsum(0).cumsum(1); return c[7:, 7:] - c[:-7, 7:] - c[7:, :-7] + c[:-7, :-7]
    return float((np.abs(soft(wanted) - soft(made)).max(-1) > 2 * 49).mean())


def far_levels(decoded, chunk, name):
    """How far each small level of the dry picture lies from the true average of the picture itself."""
    video = decoded[chunk.system_bytes:]; t = next(t for t in U.textures(decoded, chunk) if t['name'] == name); colours = U.palette(video, t); first, *small = U.planes(video, t); true = colours[first].astype(float); out = []
    for plane in small:
        h, w = plane.shape; mean = true.reshape(h, true.shape[0] // h, w, true.shape[1] // w, 4).mean((1, 3)); out.append(float(np.abs(colours[plane] - mean)[..., :3].mean()) if h * w >= 64 else 0)
    return np.array(out)


def with_levels(old, o, at, name, how, few, muds):
    """U.with_wet with as many shades as leave the small levels of the dry picture as good as they were: (chunk, the shades to write down)."""
    for most in (few, (200,), (160,), (120,), (90,)):
        if few and most[0] > few[0]: continue
        new, _ = U.with_wet(old, o, at, {name: [how, None, *most]}, muds)
        if (far_levels(new[0], new[2], name) <= far_levels(at[0], at[2], name) + 2).all(): break
    return new, most


def rows_for(job):
    """(kit, its rows, shades used); ``job``: kit, package file, the arguments of the build step after the place on the disc, the original's smudges."""
    kit, file, args, muds = job; raw = Path(file).read_bytes(); muds = {n: muds[m] for n, m in U.MUDDY.items() if m in muds}; todo = []
    step = lambda wet=None, big=True, parts=args[0]: U._kit_job((kit, str(file), [(0, 0, len(raw))], parts, *args[1:3], big, *args[4:], wet, muds))
    near = {p: r for p, r in args[0].items() if p != 'splayer'}       # without the bench picture: a package of the other size would be left alone because of it
    done = step(parts=near)[0] or raw; light = step(big=False, parts=near)[0] or raw; both = lambda d, c, n: (U.picture(d, c, n), U.picture(d, c, n + '_mud'))
    for key, i in [*U.WET.items(), *([('sleeve256', 3)] if 'sleeve256' in args[0] else [])]:      # the sleeve in half size is shown only by the 64 MB version where there is a large one
        src = light if key == 'sleeve00' else done; name = 'sleeve00' if key == 'sleeve256' else key; c, o = T.parse_chunks(src)[i], T.parse_chunks(raw)[i]; new, old = T.decode_chunk(src, c)[0], T.decode_chunk(raw, o)[0]
        if not {name, name + '_mud'} <= {t['name'] for t in U.textures(new, c)}: continue
        (dry, wet), had = both(new, c, name), both(old, o, name); how = 'mud' if key != 'sleeve256' and smudged(*had) else 'disc' if key in muds else SHARE.get(name)
        if not how: continue
        want = U.second_picture(*had, dry, how, muds.get(key)); off = (np.abs(want[..., :3].astype(int) - wet[..., :3]).max(-1) > (4 if how == 'disc' else OFF)).mean()
        if off > PART or how == 'mud' and name in muds and steps(want, wet) > PART: todo.append((key, name, how, src, i))          # its own smudges must not end in steps either
    if not todo: return kit, {}, ()
    need = None                                                        # what the last try was short of, and its size: a step that saves less is not worth the slow packing
    for mud, most in SHADES:
        rows, made = {}, {}
        for key, name, how, src, i in todo:
            c = T.parse_chunks(src)[i]; at = made.get((i, key == 'sleeve256')) or (*T.decode_chunk(src, c), c); o = T.parse_chunks(raw)[i]; few = most if i < 3 else (); how = (SHARE[name] if name in BARE[mud] else 'disc2') if how == 'disc' and mud in BARE else mud if how == 'disc' else how
            if how == SHARE.get(name): few = ()
            before = T.decode_chunk(raw, o)[0]
            if how == 'mud' and (key in muds or key == 'sleeve256') and mud in U.DISC:          # its own smudges, in noise where too few shades would show as steps
                flat, _ = U.with_wet(before, o, at, {name: ['mud', None]}); want = U.second_picture(*both(before, o, name), U.picture(at[0], at[2], name), 'mud')
                if steps(want, U.picture(flat[0], flat[2], name + '_mud')) > PART: how = {'disc': 'mud1', 'disc2': 'mud2'}[mud]
            at, few = with_levels(before, o, at, name, how, few, {name: muds.get(key)}); made[i, key == 'sleeve256'] = at; rows[key] = [how, U.sha_rgba(U.picture(at[0], at[2], name + '_mud')), *few]
        size = sum(len(U.encode(*a, bits=12)) for (i, _), a in made.items())
        if need and (mud, most) != SHADES[-1] and size > need: continue
        try: step(rows); step(rows, big=False); return kit, rows, (mud, *most) if (mud, most) != SHADES[0] else ()
        except ValueError as e:
            short = re.search(r'short by (\d+)', str(e)); need = size - int(short[1]) * 9 // 10 if short else None
            if not short or (mud, most) == SHADES[-1]: raise


def main(packages, only=(), write=False, data=U.DATA):
    d = U.document(data); wet = {k: v for k, v in d.get('wet', {}).items() if only and k not in only}
    muds = U.mud_maps(lambda k: (Path(packages) / f'{k}.IFF').read_bytes(), d.get('mud', {}), True)
    jobs = [(k, Path(packages) / f'{k}.IFF', (d['kits'][k], d['sheets'].get(k), None, True, d.get('widths', {}).get(k), d.get('number_place', {}).get(k), None), muds)      # b82: the digits' measurements are the build's, not the wet rows'
            for k in only or sorted(d['kits']) if (Path(packages) / f'{k}.IFF').is_file()]
    with ProcessPoolExecutor(int(os.environ.get('WORKERS', 4))) as pool:
        for kit, rows, most in pool.map(rows_for, jobs):
            if rows: wet[kit] = rows
            if most: print(kit, 'is short of room:', *most)
    if write: P.write_document({**d, 'wet': dict(sorted(wet.items()))}, data)
    return wet


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--write']; P.kf.require(args, __doc__); made = main(args[0], args[1:], '--write' in sys.argv)
    print(len(made), 'uniforms,', sum(map(len, made.values())), 'pictures')
