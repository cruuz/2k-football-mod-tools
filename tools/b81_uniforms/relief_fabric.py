#!/usr/bin/env python3
"""The fabric relief (bump_fabric.py, levels D and E) for every 2026 kit, as a document of its own beside level B's.

  relief_fabric.py draw LEVEL OUT CONFIG.json [KIT...]       every kit's jersey and sleeve map -> OUT/maps, OUT/composed.json
  relief_fabric.py document LEVEL OUT CONFIG.json [KIT...]   data/nfl2k5_relief_2026_<level>.json and its picture folder

CONFIG names what is on the authoring machine: "masks" (folders with marks.json and masks/, first hit counts), "final"
and "resources" (kit pictures), "before_disc" (the disc the relief step's input is pinned on), "retail_disc", "earlier"
(older level B documents, so that a disc that already wears one is still recognised). The pants keep level B's maps,
patches and pins. The jersey and sleeve maps are stored as in level B: our drawing as the difference to the base that
the Studio derives from the user's own disc.
"""
import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / 'tools')]

# kits whose real 2026 game jersey is the old cut with open mesh (photographs of weeks 5 to 14): Packers home and road.
# Their two alternates are cut like every other club's.
MESH = {'10H0', '10A0'}
# kits with a wide printed collar band instead of the usual narrow collar (the Bills' grey alternate): the raised collar
# follows the band in the finished torso picture (CONFIG "final")
WIDE_COLLAR = {'03H8', '03A8'}
PARTS = ('bump_jersey', 'bump_sleeve')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def cut(kit):
    return 'mesh' if kit in MESH else 'nike'


def masks(config, kit):
    import relief_rollout as rr
    folder = next(Path(d) for d in config['masks'] if (Path(d) / 'masks' / f'{kit}.npz').is_file())
    return rr.kit_masks(folder, kit, json.loads((folder / 'marks.json').read_text())[kit])


def collar_band(config, kit, opening, shield):
    """The printed band: everything in the torso picture that is not the jersey's own colour and hangs together with
    the opening; the league shield lies on the band."""
    from scipy import ndimage as ndi
    a = np.asarray(Image.open(Path(config['final']) / kit / 'torso.png').convert('RGB')).astype(int)
    a = np.asarray(Image.fromarray(a.astype(np.uint8)).resize((512, 256), Image.LANCZOS)).astype(int) if a.shape[:2] != (256, 512) else a
    words, count = np.unique(a.reshape(-1, 3), axis=0, return_counts=True)
    label, _n = ndi.label((np.abs(a - words[count.argmax()]).sum(-1) > 90) | opening | shield, np.ones((3, 3)))
    touching = np.unique(label[opening])
    band = ndi.binary_fill_holes(np.isin(label, touching[touching > 0]))
    assert band[opening].all() and band.sum() < 0.12 * band.size, (kit, 'collar band')
    return band


def _draw(job):
    import bump_fabric as bf
    import relief_rollout as rr
    level, part, style, m, out = job
    if part == 'bump_jersey':
        im = bf.jersey(level, style, rr.RETAIL / 'bump_jersey.png', None, m[0], m[1], m[2], *m[3:])
    else:
        im = bf.sleeve(level, style, rr.RETAIL / 'bump_sleeve.png', m[0])
    im = np.ascontiguousarray(im, np.uint8)
    im[..., 3] = 255
    digest = sha(im.tobytes())
    path = Path(out) / f'{digest[:20]}.png'
    if not path.exists():
        Image.fromarray(im, 'RGBA').save(path)
    return digest


def kits_of(chosen):
    from mod_editor.core import nfl2k5_relief_2026 as rl
    return [k for k in rl.selectors(rl.spec(rl.DATA_B81U)) if not chosen or k in chosen]


def draw(level, out, config, chosen):
    (out / 'maps').mkdir(parents=True, exist_ok=True)
    jobs, want = {}, {}
    for kit in kits_of(chosen):
        m = masks(config, kit)
        band = (collar_band(config, kit, m['opening'], m['shield']),) if kit in WIDE_COLLAR else ()
        for part, layers in (('bump_jersey', (m['opening'], m['shield'], m['torso']) + band), ('bump_sleeve', (m['sleeve'],))):
            key = sha(b''.join(np.packbits(x).tobytes() for x in layers) + part.encode() + cut(kit).encode())
            jobs.setdefault(key, (level, part, cut(kit), layers, str(out / 'maps')))
            want[(kit, part)] = key
    with ProcessPoolExecutor(int(os.environ.get('FABRIC_WORKERS', 1))) as pool:
        done = dict(zip(jobs, pool.map(_draw, jobs.values())))
    known = out / 'composed.json'                    # a run for single kits adds to the full set
    rows = json.loads(known.read_text()) if known.is_file() else {}
    for (kit, part), key in want.items():
        rows.setdefault(kit, {})[part] = done[key]
    known.write_text(json.dumps(rows, indent=1))
    print(len({k for k, _p in want}), 'kits,', len(jobs), 'different maps drawn')


def common(maps):
    """each texel's most frequent value over the maps"""
    words = maps.view('<u4')[..., 0].reshape(len(maps), -1)
    order = np.sort(words, axis=0)
    best, count, run = order[0].copy(), np.ones(words.shape[1], int), np.ones(words.shape[1], int)
    for i in range(1, len(order)):
        run = np.where(order[i] == order[i - 1], run + 1, 1)
        take = run > count
        best[take], count[take] = order[i][take], run[take]
    return best.view(np.uint8).reshape(maps.shape[1:]).copy()


def document(level, out, config, chosen):
    import relief_rollout as rr
    from mod_editor.core import nfl2k5_bump_texture_writer as bw
    from mod_editor.core import nfl2k5_relief_2026 as rl
    composed = json.loads((out / 'composed.json').read_text())
    kits = [k for k in kits_of(chosen) if k in composed]
    doc = rl.spec(rl.DATA_B81U)
    old_art = rl.art_folder(doc)
    name = f'nfl2k5_relief_2026_{level.lower()}'
    art = ROOT / 'data' / name
    art.mkdir(exist_ok=True)
    for old in art.glob('*.png'):
        old.unlink()
    doc['job'] = (f'b81-jersey-fabric: level {level} of tools/b81_uniforms/bump_fabric.py on every SOFTDRINK 2026 kit '
                  'package (folds, seams and holes read from 2026 game photographs; Packers home and road with their own '
                  'mesh cut); stored retail-free like level B: the base is derived from the user\'s disc at build time, '
                  'only our own drawing ships')
    doc['level'], doc['art'] = level, name
    earlier = {}
    for path in [rl.DATA_B81U, *config.get('earlier', [])]:
        for r in json.loads(Path(path).read_text())['slots']:
            earlier.setdefault((r['selector'], r['slot']), []).append(r['after_sha256'])
    doc['slots'] = [r for r in doc['slots'] if r['selector'] in kits]
    keep = {r['patch'] for r in doc['slots'] if r['slot'] == 'bump_pants' and r['patch']}
    doc['patches'] = {k: v for k, v in doc['patches'].items() if k in keep}
    for v in doc['patches'].values():
        (art / v['png']).write_bytes((old_art / v['png']).read_bytes())
    doc['masters'] = {}
    problems = []
    retail = rl.retail_maps(doc, Path(config['retail_disc']), problems)
    assert retail is not None, problems
    gauss = rl.Kernels(doc['gauss_kernels'])
    sleeve_base = rl.sleeve_base(gauss, retail['bump_sleeve'])
    raws = {}
    with bw._Image.open(Path(config['before_disc']), writable=False) as image:
        index = bw._parsed_index(image)
        at = {bw.logical_name_for(e.name_id): e for e in index.entries}
        for kit in kits:
            e = at[kit + '.IFF']
            raws[kit] = image.read_segments(index.sub_extents(e, 0, e.size))
    bases = {}
    rows, spans, diffs = [], {}, {p: {} for p in PARTS}
    for row in doc['slots']:
        kit, part = row['selector'], row['slot']
        if part not in PARTS:
            continue
        chunk = rl._chunk_for(raws[kit], row['chunk'])
        span = raws[kit][chunk.offset:chunk.end_offset]
        assert sha(span) == row['before_sha256'], (kit, part, 'the input on this disc is not the pinned one')
        authored = np.asarray(Image.open(out / 'maps' / (composed[kit][part][:20] + '.png')).convert('RGBA'))
        assert sha(authored.tobytes()) == composed[kit][part]
        if part == 'bump_jersey':
            opening = masks(config, kit)['opening']
            assert rl.opening_sha256(opening) == row['opening_sha256'], (kit, 'collar opening')
            if row['opening_sha256'] not in bases:
                bases[row['opening_sha256']] = rl.jersey_base(gauss, retail['bump_jersey'], opening, retail['islands'])
            base = bases[row['opening_sha256']]
        else:
            base = sleeve_base
        diffs[part][kit] = rl.difference_of(authored, base)
        assert np.array_equal(rl.add_difference(base, diffs[part][kit]), authored)
        row['composed_sha256'] = composed[kit][part]
        row['earlier_sha256'] = sorted(set(earlier.get((kit, part), [])))
        rows.append(row)
        spans[(kit, part)] = span
    for part in PARTS:
        nike = [d for k, d in diffs[part].items() if cut(k) == 'nike'] or list(diffs[part].values())
        master = common(np.stack(nike))
        fname = f'difference_{part[5:]}.png'
        Image.fromarray(master, 'RGBA').save(art / fname, optimize=True)
        doc['masters'][part] = dict(png=fname, sha256=sha((art / fname).read_bytes()), width=master.shape[1],
                                    height=master.shape[0])
        for row in (r for r in rows if r['slot'] == part):
            mine = diffs[part][row['selector']]
            differs = (mine != master).any(-1)
            row['patch'] = None
            if not differs.any():
                continue
            x0, y0, x1, y1 = rr.bbox(differs)
            patch = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
            sub = differs[y0:y1, x0:x1]
            patch[sub] = mine[y0:y1, x0:x1][sub]
            patch[sub, 3] = 255
            key = sha(patch.tobytes() + bytes(f'{part}{x0},{y0}', 'ascii'))[:16]
            if key not in doc['patches']:
                fname = f'{part[5:]}_{key}.png'
                Image.fromarray(patch, 'RGBA').save(art / fname, optimize=True)
                doc['patches'][key] = dict(png=fname, sha256=sha((art / fname).read_bytes()), slot=part, x=x0, y=y0,
                                           width=x1 - x0, height=y1 - y0)
            row['patch'] = key
    # the document's own input may hold another collar opening than the one the build meets: the maps are drawn here from
    # the pinned masks, so compile from the composed maps themselves
    groups = {}
    for row in rows:
        groups.setdefault(row['composed_sha256'], []).append(((row['selector'], row['slot']), spans[(row['selector'], row['slot'])]))
    jobs = []
    for digest, slots in groups.items():
        a = np.asarray(Image.open(out / 'maps' / (digest[:20] + '.png')).convert('RGBA'))
        jobs.append((digest, (a.tobytes(), a.shape), slots))
    after, worst = {}, {}
    misfits = []
    for job in jobs:
        try:
            result = rl._job(job)
        except ValueError as problem:                # named one by one, so that every kit without room is known at once
            misfits += [f'{kit} {part}: {problem}' for (kit, part), _span in job[2]]
            continue
        for key, span, detail in result:
            after[key] = sha(span)
            room = detail['stored_size'] - detail['packed_bytes']
            if key[1] not in worst or room < worst[key[1]][0]:
                worst[key[1]] = (room, key[0], detail)
    if misfits:
        raise SystemExit('no room, nothing written:\n' + '\n'.join(misfits))
    for row in rows:
        row['after_sha256'] = after[(row['selector'], row['slot'])]
    path = ROOT / 'data' / f'{name}.json'
    path.write_text(json.dumps(doc, indent=1) + '\n', encoding='utf-8')
    rl.spec(path)
    print(len(kits), 'kits,', len(rows), 'maps,', len(doc['patches']), 'patches,',
          sum(f.stat().st_size for f in art.iterdir()), 'bytes; least room left', worst)


if __name__ == '__main__':
    command, level_, out_, config_ = sys.argv[1:5]
    dict(draw=draw, document=document)[command](level_, Path(out_), json.loads(Path(config_).read_text()), set(sys.argv[5:]))
