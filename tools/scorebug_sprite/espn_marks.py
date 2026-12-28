"""b81: the scorebar's 256 px team marks from ESPN's own 500 px logo files.

ESPN keeps a file for light and one for dark backgrounds. The 2026 bar draws the dark-background one, except Denver, whose bar mark
keeps its navy outline (light file), and the Rams, drawn in yellow (same shape). Two flat colours are moved to what 2026 broadcasts
show: Washington's burgundy (file 105,14,14; on air and official 5A1414 are darker) and the Ravens' gold.

python3 tools/scorebug_sprite/espn_marks.py FOLDER   (FOLDER holds dark/xxx.png and std/xxx.png)
"""
from pathlib import Path
import sys
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'data/nfl2k5_scorebug_sprite/marks'
LIGHT_FILE = ('den',)
MOVES = {'wsh': ((105, 14, 14), (88, 15, 18), 60), 'bal': ((165, 118, 3), (153, 126, 40), 60)}
SOLID = {'lar': (255, 209, 40)}


def mark(folder, code):
    with Image.open(Path(folder)/('std' if code in LIGHT_FILE else 'dark')/(code+'.png')) as im:
        a = np.asarray(im.convert('RGBA'), float)
    if code in SOLID:
        a = a.copy(); a[..., :3] = SOLID[code]
    if code in MOVES:
        old, new, reach = MOVES[code]
        near = np.clip(1-np.abs(a[..., :3]-old).max(-1)/reach, 0, 1)[..., None]
        a = np.concatenate([a[..., :3]+near*(np.array(new, float)-old), a[..., 3:]], -1)
    a[..., :3] *= a[..., 3:]/255
    small = np.stack([np.asarray(Image.fromarray(a[..., k].astype('float32'), 'F').resize((256, 256), Image.Resampling.LANCZOS)) for k in range(4)], -1)
    alpha = np.clip(small[..., 3:], 0, 255)
    rgb = np.where(alpha > .5, small[..., :3]*255/np.maximum(alpha, .5), 0)
    return Image.fromarray(np.rint(np.clip(np.concatenate([rgb, alpha], -1), 0, 255)).astype('uint8'), 'RGBA')


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    for path in sorted((Path(sys.argv[1])/'dark').glob('*.png')):
        mark(sys.argv[1], path.stem).save(OUT/path.name, optimize=True)
    print(len(list(OUT.glob('*.png'))), 'marks')
