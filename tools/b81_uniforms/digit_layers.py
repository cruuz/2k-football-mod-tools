"""digit_layers.py: is a club's new number at least as close to 2026 photos as the last release's? (project rule, 12/22)

    digit_layers.py PACKAGES FINAL RESULT.json SHEETS PHOTOS.json... [--clubs 05,23]

PHOTOS.json: {"05": [{"photo": path, "digit": "2", "corners": [4 points: top left, top right, bottom right, bottom left]}]}
(or a list file of one club with "club" and "digits", as in nfc/dm). Old digits come from the package of the last release,
new ones from FINAL/<kit>/digit_jersey_N.png. Neither the painter's values nor his scores are read.

Photo test: the digit is straightened from the photo by its corners. Old and new are then laid over it, each with its own
best shift, size, turn and lean. A picture explains the photo when the photo's colours can be told from where cloth, edge
and fill lie (one colour for each, plus one even change of light). The score is the share of the photo's differences that
is explained, 0 to 1. The new digit must reach the old one's score less NOISE. 'off' is the widest place where photo and
digit disagree about digit or cloth; red on the sheet.
Shape tests at game size (64 rows): 'same' no pixel of the shape differs; 'smoothed' no outline moves more than 1 pixel
and no hole or part appears or goes; for a set where only 3 and 8 are new, their stroke and corner must lie within the
other eight digits' range, plus or minus 1 pixel."""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS'):          # many small sums: threads only wait for each other
    os.environ[_k] = '1'
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage
from scipy.optimize import minimize

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[2] / 'tools')]
from mod_editor.core import nfl2k5_uniform_art_2026 as U  # noqa: E402
import nfl_txtr as T  # noqa: E402

cv2.setNumThreads(1)
N, PAD = 96, 20                 # digit height and border in the straightened photo
NOISE = 0.015                   # measured on 24 photos with corners set 2% off: the difference moves by 0.004, in nine of ten by less than 0.013
WIDE = 4                        # pixels at game size: a digit that differs this much from every photo of it does not confirm the font
CODES = {'ARI': '00', 'ATL': '01', 'BAL': '02', 'BUF': '03', 'CAR': '04', 'CHI': '05', 'CIN': '06', 'DAL': '07', 'DEN': '08', 'DET': '09', 'GB': '10',
         'IND': '11', 'JAX': '12', 'KC': '13', 'MIA': '14', 'MIN': '15', 'NE': '16', 'NO': '17', 'NYG': '18', 'NYJ': '19', 'LV': '20', 'PHI': '21',
         'PIT': '22', 'LAR': '23', 'LAC': '24', 'SF': '25', 'SEA': '26', 'TB': '27', 'TEN': '28', 'WAS': '29', 'WSH': '29', 'CLE': '30', 'HOU': '37'}
ALIKE = ({'6', '9'}, {'3', '8'})
#: clubs whose new outermost line lies outside the corners measured on the photos, with that line's colour: the Bills' corners sit on the red edge,
#: the last release had no dark line, and with it the new digit would be compared as the wider one
BEYOND = {'03': (23, 25, 34)}


def layers(rgba):
    """(whole digit, its main colour) as 0..1 masks of a digit picture."""
    a = rgba[..., 3].astype(np.float32) / 255
    solid = rgba[a > .9][:, :3].astype(np.int32)
    keys, n = np.unique(solid // 24, axis=0, return_counts=True)
    main = solid[(solid // 24 == keys[n.argmax()]).all(1)].mean(0)
    far = np.linalg.norm(rgba[..., :3].astype(np.float32) - main, axis=2)
    others = keys[n > .06 * n.sum()] * 24 + 12
    gap = max(60., min([np.linalg.norm(o - main) for o in others if np.linalg.norm(o - main) > 60] or [120.]))
    return a, a * np.clip(1.5 - 2 * far / gap, 0, 1)


def without_line(rgba, colour):
    """The digit without its outermost line of this colour; mixed edge pixels keep their share of the other colour."""
    far = np.linalg.norm(rgba[..., :3].astype(np.float32) - np.float32(colour), axis=2)
    out = rgba.copy()
    out[..., 3] = (rgba[..., 3] * np.clip((far - 15) / 90, 0, 1)).astype(np.uint8)
    return out


def old_digits(package):
    data = Path(package).read_bytes()
    cs = T.parse_chunks(data)
    out = {}
    for d in range(10):
        i, name = U.PARTS[f'digit_jersey_{d}']
        out[str(d)] = U.picture(T.decode_chunk(data, cs[i])[0], cs[i], name)
    return out


def new_digits(folder, old):
    out = {}
    for d in old:
        p = Path(folder) / f'digit_jersey_{d}.png'
        out[d] = np.asarray(Image.open(p).convert('RGBA')) if p.is_file() else old[d]
    return out


def straighten(row):
    im = cv2.imread(row['photo'])
    if im is None:
        raise ValueError(f"cannot read {row['photo']}")
    q = np.float32(row['corners'])
    h = (np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])) / 2
    w = (np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])) / 2
    W = max(24, int(round(N * w / h)))
    m = cv2.getPerspectiveTransform(q, np.float32([[PAD, PAD], [PAD + W, PAD], [PAD + W, PAD + N], [PAD, PAD + N]]))
    if h > 1.5 * N:
        im = cv2.GaussianBlur(im, (0, 0), h / N / 2.5)
    return cv2.warpPerspective(im, m, (W + 2 * PAD, N + 2 * PAD), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[..., ::-1].astype(np.float32), W


def fit(photo, W, picture):
    """(score, the digit's two layers in the photo's place)."""
    whole, main = layers(picture)
    ys, xs = np.nonzero(whole > .5)
    box = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    H = photo.shape[0]
    src = np.dstack([whole, main]).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:photo.shape[1]].astype(np.float32)
    # only the digit's surroundings count: other digits and folds further out say nothing about the shape
    near = (xx > PAD - 7) & (xx < PAD + W + 7) & (yy > PAD - 9) & (yy < PAD + N + 9)
    y = photo[near]
    y = y - y.mean(0)
    total = float((y ** 2).sum())
    base = np.c_[np.ones(near.sum()), xx[near] / H - .5, yy[near] / H - .5]

    def put(v):
        dx, dy, sx, sy, turn, lean, soft = v
        bw, bh = box[2] - box[0], box[3] - box[1]
        c, s = np.cos(turn), np.sin(turn)
        A = np.array([[c, -s], [s, c]]) @ np.array([[W / bw * np.exp(sx), lean * N / bh], [0, N / bh * np.exp(sy)]])
        t = np.array([PAD + W / 2 + dx, PAD + N / 2 + dy]) - A @ np.array([(box[0] + box[2]) / 2, (box[1] + box[3]) / 2])
        m = cv2.warpAffine(src, np.c_[A, t], (photo.shape[1], H), flags=cv2.INTER_LINEAR)
        return cv2.GaussianBlur(m, (0, 0), .4 + abs(soft))

    def score(v):
        m = put(v)[near]
        X = np.c_[base, m]
        G = X.T @ X + 1e-3 * np.eye(5)
        r = y - X @ np.linalg.solve(G, X.T @ y)
        return 1 - float((r ** 2).sum()) / total

    unit = np.array([3, 3, .06, .06, .05, .06, .6])
    def cost(u):
        v = u * unit
        return -score(v) + .5 * max(0, abs(v[2]) - .22) + .5 * max(0, abs(v[3]) - .15) + .5 * max(0, abs(v[4]) - .2) + .5 * max(0, abs(v[5]) - .3) + .1 * max(0, abs(v[6]) - 2.5)
    best = None
    for start in ((0, 0, 0, 0), (0, 0, -.1, 0), (0, 0, .1, 0), (-4, 0, 0, 0), (4, 0, 0, 0), (0, 0, 0, -.06), (0, 0, 0, .06)):
        s = np.array([start[0], start[1], start[2], start[3], 0, 0, .3]) / unit
        r = minimize(cost, s, method='Nelder-Mead', options=dict(maxiter=130, xatol=.02, fatol=1e-4, initial_simplex=np.vstack([s] + [s + np.eye(7)[k] for k in range(7)])))
        if best is None or r.fun < best.fun:
            best = r
    r = minimize(cost, best.x, method='Nelder-Mead', options=dict(maxiter=400, xatol=.005, fatol=1e-5))
    v = (r if r.fun < best.fun else best).x * unit
    return score(v), put(v)


def misfit(photo, W, m):
    """(widest place, in pixels at game size, where photo and digit disagree about "digit or cloth"; the disagreeing places)."""
    H = photo.shape[0]
    yy, xx = np.mgrid[0:H, 0:photo.shape[1]].astype(np.float32)
    near = (xx > PAD - 5) & (xx < PAD + W + 5) & (yy > PAD - 7) & (yy < PAD + N + 7)
    whole, main = m[..., 0], m[..., 1]
    cloth, fill = photo[near & (whole < .05)], photo[near & (main >= min(.95, .9 * float(main[near].max())))]          # a narrow stroke between two lines never gets to 1
    if len(cloth) < 50 or len(fill) < 50:
        return 99., np.zeros(near.shape, bool)
    a, b = np.median(cloth, 0), np.median(fill, 0)
    t = (photo - a) @ (b - a) / max(1., float((b - a) @ (b - a)))
    edge = (whole > .3) & (main < .7)                                # the outline has its own colour: either answer is fine there
    bad = near & (((t > .62) & (whole < .5)) | ((t < .38) & (main > .5))) & ~edge
    wide = 2 * float(ndimage.distance_transform_edt(np.pad(bad, 1)).max())
    return wide * 62 / N, bad


def outline_move(a, b):
    """Largest distance, in pixels, from a point of one shape to the other, for shape and surroundings alike."""
    worst = 0.
    for p, q in ((a, b), (b, a), (~a, ~b), (~b, ~a)):
        if p.any():
            worst = max(worst, float(ndimage.distance_transform_edt(~q)[p].max()) if q.any() else 99.)
    return worst


def parts(mask):
    return ndimage.label(mask, np.ones((3, 3)))[1], ndimage.label(np.pad(~mask, 1, constant_values=True))[1]


def compare_shape(old, new):
    """same, smoothed or changed, with the largest move of outline (whole digit) and fill."""
    (ao, mo), (an, mn) = layers(old), layers(new)
    if old.shape != new.shape:
        return 'changed', 99.
    pairs = [(ao > .5, an > .5), (mo > .5, mn > .5)]
    if all((p == q).all() for p, q in pairs):
        return 'same', 0.
    move = max(outline_move(p, q) for p, q in pairs)
    return ('smoothed' if move <= 1.0 and parts(pairs[0][0]) == parts(pairs[0][1]) else 'changed'), move


def body(rgba):
    """(stroke, corner) in pixels: twice the middle depth of the digit's core line, and the cut at its outer corners."""
    m = np.pad(layers(rgba)[0] > .5, 1)
    d = ndimage.distance_transform_edt(m)
    core = (d >= ndimage.maximum_filter(d, 3)) & (d > 1.5)
    ys, xs = np.nonzero(m)
    k = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    cuts = [int(np.argmax(e)) for e in (k[0], k[0][::-1], k[-1], k[-1][::-1])]
    return float(2 * np.median(d[core]) - 1), float(np.median(cuts))


def three_eight(old, new):
    """What does not fit when only 3 and 8 are new: [text]."""
    rest = [body(old[d]) for d in '0269']
    miss = []
    for d in '38':
        for name, now, them in zip(('stroke', 'corner'), body(new[d]), zip(*rest)):
            if not min(them) - 1 <= now <= max(them) + 1:
                miss.append(f'{d}: {name} {now:.1f}, the other digits have {min(them):.1f} to {max(them):.1f}')
    return miss


def one(job):
    row, old, new = job
    photo, W = straighten(row)
    same = compare_shape(old, new)[0] == 'same'
    so, lo = fit(photo, W, old)
    sn, ln = (so, lo) if same else fit(photo, W, new)
    (go, bo), (gn, bn) = misfit(photo, W, lo), misfit(photo, W, ln)
    return dict(digit=row['digit'], photo=row['photo'], old=round(so, 4), new=round(sn, 4), old_off=round(go, 1), new_off=round(gn, 1)), (photo, lo, ln, bo, bn)


def tile(photo, lo, ln, bo, bn, r):
    z = 3
    big = lambda a: cv2.resize(a, None, fx=z, fy=z, interpolation=cv2.INTER_CUBIC)
    base = big(photo).clip(0, 255).astype(np.uint8)
    out = [base]
    for l, colour, bad in ((lo, (255, 230, 0), bo), (ln, (255, 0, 255), bn)):
        im = base.copy()
        im[np.kron(ndimage.binary_opening(bad, np.ones((3, 3))), np.ones((z, z), bool))] = (255, 40, 40)
        for k, wide in ((0, 2), (1, 1)):
            c, _ = cv2.findContours((big(l[..., k]) > .5).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
            cv2.drawContours(im, c, -1, colour, wide, cv2.LINE_AA)
        out.append(im)
    im = Image.fromarray(np.hstack(out))
    c = Image.new('RGB', (im.width, im.height + 26), (20, 20, 24))
    c.paste(im, (0, 26))
    ImageDraw.Draw(c).text((4, 3), f"{r['digit']}  last {r['old']:.3f} off {r['old_off']:.0f}  new {r['new']:.3f} off {r['new_off']:.0f}", font=FONT, fill=(255, 120, 120) if r['new'] < r['old'] - NOISE else (200, 255, 200))
    return c


FONT = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 17)


def enough(digits):
    """The five-digit rule: five different ones, a 1 or 7 among them and a round one; 6/9 and 3/8 may stand for each other."""
    return len(digits) >= 5 and bool(digits & {'1', '7'}) and bool(digits & set('0368925'))


def club(code, rows, packages, final, pool, sheets):
    kit = code + 'H0'
    old = old_digits(Path(packages) / f'{kit}.IFF')
    new = new_digits(Path(final) / kit, old)
    if code in BEYOND:
        new = {d: without_line(a, BEYOND[code]) for d, a in new.items()}
    shape = {d: compare_shape(old[d], new[d]) for d in old}
    got = list(pool.map(one, [(r, old[r['digit']], new[r['digit']]) for r in rows]))
    scores = {}
    for r, _ in got:
        scores.setdefault(r['digit'], []).append(r)
    mean = {d: (float(np.mean([r['old'] for r in v])), float(np.mean([r['new'] for r in v]))) for d, v in scores.items()}
    # a photo that neither digit explains (a fold, a hand, wrong corners) proves nothing
    off = {d: min(r['new_off'] for r in v) for d, v in scores.items()}
    judged = {d for d, (a, b) in mean.items() if max(a, b) >= .6}
    clear = {d for d in judged if off[d] <= WIDE}
    worse = sorted(d for d in judged if mean[d][1] < mean[d][0] - NOISE)
    kinds = {k: sorted(d for d in shape if shape[d][0] == k) for k in ('same', 'smoothed', 'changed')}
    group = 'unchanged' if len(kinds['same']) == 10 else 'smoothed' if not kinds['changed'] else '3 and 8 changed' if set(kinds['changed']) <= {'3', '8'} else 'redrawn'
    miss = [f'new {d} is further from the photo than the last release' for d in worse]
    note = [f'{d} differs from every photo of it, {off[d]:.0f} pixels at the widest place' for d in sorted(judged) if off[d] > WIDE]
    if not enough(clear):
        miss.append(f"photos confirm {len(clear)} digits ({' '.join(sorted(clear))})" + (', none of them a 1 or 7' if len(clear) >= 5 and not clear & {'1', '7'} else ', five are needed' if len(clear) < 5 else ', none of them round'))
    if group == '3 and 8 changed':
        miss += three_eight(old, new)
    if got:
        tiles = [tile(*p, r) for r, p in got]
        w = max(t.width for t in tiles)
        h = max(t.height for t in tiles)
        S = Image.new('RGB', (3 * w + 20, (len(tiles) + 2) // 3 * (h + 8)), (0, 0, 0))
        for i, t in enumerate(tiles):
            S.paste(t, (i % 3 * (w + 10), i // 3 * (h + 8)))
        S.save(Path(sheets) / f'{code}.jpg', quality=88)
    return dict(kit=kit, group=group, open=miss, note=note, clear=sorted(clear), kinds=kinds, moves={d: round(v[1], 2) for d, v in shape.items() if v[1]},
                scores={d: [round(a, 4), round(b, 4)] for d, (a, b) in sorted(mean.items())}, photos=[r for r, _ in got])


def read_photos(paths):
    out = {}
    for p in paths:
        d = json.loads(Path(p).read_text())
        def place(name, p=Path(p)):
            return next((str(f / name) for f in (p.parent, p.parent.parent) if (f / name).is_file()), name)
        for code, rows in ({CODES[d['club']]: d['digits']} if 'club' in d else d).items():
            seen = {(r['photo'], r['digit'], str(r['corners'])) for r in out.get(code, [])}
            out.setdefault(code, []).extend({**r, 'photo': place(r['photo'])} for r in rows if (place(r['photo']), str(r['digit']), str(r['corners'])) not in seen)
    return {c: [{**r, 'digit': str(r['digit'])} for r in v] for c, v in out.items()}


def main(argv):
    only = set(argv.pop(argv.index('--clubs') + 1).split(',')) if '--clubs' in argv else None
    argv = [a for a in argv if a != '--clubs']
    packages, final, result, sheets, *photos = argv
    Path(sheets).mkdir(parents=True, exist_ok=True)
    out = json.loads(Path(result).read_text()) if only and Path(result).is_file() else {}
    with ProcessPoolExecutor(6) as pool:
        for code, rows in sorted(read_photos(photos).items()):
            if only and code not in only:
                continue
            r = out[code] = club(code, rows, packages, final, pool, sheets)
            print(code, r['group'], 'OPEN' if r['open'] else 'proven', '|', '; '.join(r['open']), '| note:', '; '.join(r['note']), '|', ' '.join(f'{d}:{a:.2f}/{b:.2f}' for d, (a, b) in r['scores'].items()), '| off', ' '.join(f"{x['digit']}:{x['old_off']:.0f}/{x['new_off']:.0f}" for x in r['photos']), flush=True)
    Path(result).write_text(json.dumps(dict(sorted(out.items())), indent=1))


if __name__ == '__main__':
    main(sys.argv[1:])
