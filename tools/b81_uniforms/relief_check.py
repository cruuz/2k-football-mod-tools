"""relief_check.py PACKAGES FINAL MASKS OUT.csv [KIT...]: does every raised mark (swoosh on sleeve and shoulder, shield at the collar) lie on the printed one?

PACKAGES has the last release's packages, FINAL the new pictures, MASKS the folders with <KIT>.npz the relief was drawn from, joined with ":" (the first that has the kit
counts; the last three belong to the last release and say where its shield was). A mark
of the relief is wrong when its centre is more than 1 pixel off the printed one, its size differs by more than 2 pixels, or only one of the two exists. Exit 1 then."""
import csv
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = Path(__file__).resolve()
sys.path[:0] = [str(HERE.parents[2]), str(HERE.parents[1])]
FULL = np.ones((3, 3))
# kits whose swoosh lies on the body picture: boxes (left, top, right, bottom) round its pieces
ON_BODY = {'37A0': ((50, 8, 72, 28), (252, 8, 276, 28), (290, 15, 297, 23), (482, 15, 489, 23))}
ON_BODY |= {k: ((54, 10, 72, 30), (256, 10, 272, 30), (286, 15, 296, 25), (482, 15, 494, 25)) for k in ('27H2', '27A2')}
# kits whose swoosh is cut over several seams or stands in a pattern: it stays flat
FLAT = {'07H7', '07A7', '07H9', '07A9', '23H11', '23A11', '26H3', '26A3', '29H0', '29A0', '29H9', '29A9'}
# kits with a shield or a chest letter the last release did not have: both are taken from the new picture (shield, letters; x0, y0, x1, y1)
CHEST = {'11H4': ((155, 80, 167, 96), [(191, 76, 211, 98)]), '11A4': ((155, 80, 167, 96), [(191, 76, 211, 98)])}
LAST = 3          # the last three folders of MASKS hold the last release's marks, the ones before them newer ones


def art(packages, final, kit, part):
    """The picture the player wears: the new one, or the last release's where nothing was redrawn. (RGB, new or not)"""
    f = Path(final) / kit / f'{part}.png'
    if f.is_file():
        return np.asarray(Image.open(f).convert('RGB')).astype(int), True
    import nfl_txtr as T
    from mod_editor.core import nfl2k5_uniform_art_2026 as U
    data = (Path(packages) / f'{kit}.IFF').read_bytes()
    chunks = T.parse_chunks(data)
    i, name = U.PARTS[part]
    return U.picture(T.decode_chunk(data, chunks[i])[0], chunks[i], name)[..., :3].astype(int), False


def swoosh(half):
    """Mask of the printed swoosh in one half (64x128) of the sleeve picture, or None. It stands alone in one colour on its cloth, thin at the outer end and thick at the
    inner one, in the middle of the arm. A club logo has more than one colour."""
    best = None
    keys, n = np.unique((half // 12).reshape(-1, 3), axis=0, return_counts=True)
    for key in keys[np.argsort(-n)][:8]:
        same = (half // 12 == key).all(2)
        if same.sum() < 120:
            continue
        away = half - np.median(half[same], axis=0)
        size = np.linalg.norm(away, axis=2)
        lab, count = ndimage.label(size > 40, FULL)
        for i, box in enumerate(ndimage.find_objects(lab), 1):
            m = lab == i
            h, w = box[0].stop - box[0].start, box[1].stop - box[1].start
            area = int(m.sum())
            y, x = np.nonzero(m)
            if not (9 <= w <= 28 and 3 <= h <= 17 and 16 <= area <= 190 and area < .75 * w * h and 40 <= x.mean() <= 88 and y.mean() < 44):
                continue
            ink = away[m][np.argmax(size[m])]                              # full colour of the mark; mixed edge pixels lie on the line to it
            ink = ink / np.linalg.norm(ink)
            rest = np.linalg.norm(away[m] - np.outer(away[m] @ ink, ink), axis=1)
            if rest.mean() > 16:
                continue
            score = -abs(x.mean() - 64) / 60 - y.mean() / 60 + min(area, 60) / 60
            if best is None or score > best[0]:
                best = (score, ndimage.binary_dilation(m, FULL) & (away @ ink > .5 * np.percentile(size[m], 90)))
    return None if best is None else best[1]


def middle(mask):
    if mask is None or not mask.any():
        return None
    y, x = np.nonzero(mask)
    return (x.min() + x.max() + 1) / 2, (y.min() + y.max() + 1) / 2, int(np.ptp(x) + 1), int(np.ptp(y) + 1)


def raised(folders, kit):
    """{'arm1', 'arm2', 'shoulder', 'shield'} -> mask the relief was drawn from"""
    z = np.load(next(Path(f) / f'{kit}.npz' for f in folders if (Path(f) / f'{kit}.npz').is_file()))
    sleeve = np.zeros((128, 128), bool)
    shoulder = np.zeros((256, 512), bool)
    for k in z.files:
        if k.startswith('sleeve'):
            sleeve |= z[k]
        elif k.startswith('torso'):
            shoulder |= z[k]
    return dict(arm1=sleeve[:64], arm2=sleeve[64:], shoulder=shoulder, shield=z['shield'])


def moved(old, new, mask, reach=14):
    """Where the patch of ``old`` under ``mask`` lies in ``new``: (rows, columns, mean colour difference), looked for up to ``reach`` pixels around."""
    y, x = np.nonzero(ndimage.binary_dilation(mask, FULL))
    best = None
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            v, u = y + dy, x + dx
            if v.min() < 0 or u.min() < 0 or v.max() >= new.shape[0] or u.max() >= new.shape[1]:
                continue
            d = float(np.abs(new[v, u] - old[y, x]).mean())
            if best is None or (round(d, 2), abs(dy) + abs(dx)) < (round(best[2], 2), abs(best[0]) + abs(best[1])):
                best = (dy, dx, d)
    return best


def printed(packages, final, kit, was):
    """The printed marks as masks like those of ``raised``; the shield is found by its own picture, a mark on the shoulder counts where the cloth still shows one."""
    s, _ = art(packages, final, kit, 'sleeve')
    t, new = art(packages, final, kit, 'torso')
    old = art(packages, '/nonexistent', kit, 'torso')[0]
    if s.shape[0] != 128:
        s = np.asarray(Image.fromarray(s.astype(np.uint8)).resize((128, 128), Image.BOX)).astype(int)
    cloth = np.median(t.reshape(-1, 3), axis=0)
    shoulder = was['shoulder'] & (np.abs(t - cloth).max(2) > 45)
    if kit in ON_BODY:
        boxes = np.zeros(t.shape[:2], bool)
        for x0, y0, x1, y1 in ON_BODY[kit]:
            boxes[y0:y1, x0:x1] = True
        shoulder = boxes & (np.abs(t - cloth).max(2) > 90)
    arms = [None if kit in FLAT or kit in ON_BODY else swoosh(half) for half in (s[:64], s[64:])]
    if kit in FLAT:
        shoulder = np.zeros_like(shoulder)
    shield = was['shield']
    if new and kit in CHEST:
        on = np.abs(t - cloth).max(2) > 45
        box = lambda b: np.pad(on[b[1]:b[3], b[0]:b[2]], ((b[1], on.shape[0] - b[3]), (b[0], on.shape[1] - b[2])))
        shield = ndimage.binary_fill_holes(box(CHEST[kit][0]))
        shoulder = shoulder | np.any([box(b) for b in CHEST[kit][1]], axis=0)
    elif new and shield.any():
        inside = ndimage.binary_erosion(shield, FULL, 2)                   # the rim takes the colour of the cloth round it
        dy, dx, d = moved(old, t, inside)
        shield = np.roll(shield, (dy, dx), (0, 1)) if d < 60 else np.zeros_like(shield)
    return dict(arm1=arms[0], arm2=arms[1], shoulder=shoulder, shield=shield, sleeve=s, torso=t)


def compare(kit, was, now):
    """[(mark, raised centre and size, printed centre and size, fault or '')]"""
    out = []
    for m in ('arm1', 'arm2', 'shoulder', 'shield'):
        a, b = middle(was[m]), middle(now[m])
        if a is None and b is None:
            continue
        fault = ('no relief' if a is None else 'relief without a mark' if b is None else
                 'off by %.1f' % np.hypot(a[0] - b[0], a[1] - b[1]) if np.hypot(a[0] - b[0], a[1] - b[1]) > 1 else
                 'size' if abs(a[2] - b[2]) > 2 or abs(a[3] - b[3]) > 2 else '')
        out.append((m, a, b, fault))
    if (middle(now['arm1']) is None) != (middle(now['arm2']) is None):
        out.append(('arms', None, None, 'printed on one arm only'))
    return out


def main(argv):
    packages, final, masks, table, *kits = argv
    folders = masks.split(':')
    rows = []
    for kit in kits:
        rows += [(kit, *r) for r in compare(kit, raised(folders, kit), printed(packages, final, kit, raised(folders[-LAST:], kit)))]
    with open(table, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(('kit', 'mark', 'raised x', 'raised y', 'raised width', 'raised height', 'printed x', 'printed y', 'printed width', 'printed height', 'fault'))
        for kit, mark, a, b, fault in rows:
            w.writerow((kit, mark, *(a or ('',) * 4), *(b or ('',) * 4), fault))
    bad = [r for r in rows if r[4]]
    for r in bad:
        print(r[0], r[1], r[4])
    print(len(kits), 'kits,', len(rows), 'marks,', len(bad), 'wrong on', len({r[0] for r in bad}), 'kits')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
