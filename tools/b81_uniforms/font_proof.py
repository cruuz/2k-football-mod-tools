#!/usr/bin/env python3
"""b81-uniform-detail: one proof per club font instead of one per number picture.

  font_proof.py template OUT.json PACKAGES FINAL KIT...     one row per club, filled with what the build knows; never over an existing file
  font_proof.py check PACKAGES FINAL RESULT.json FONTS.json...

A row names the font's source, the script that draws all ten digits, and one sheet 0 to 9 next to photos per kit. The check runs the
script itself (``command``, with {out} and {kit}; it must write {out}/{kit}/digit_jersey_0.png and so on) without network, on a read-only
machine, and notes every file it opens. The proof holds only when
- every digit of every set in FINAL is drawn, pixel for pixel the picture in FINAL;
- the script opened no number or name picture of the game, under whatever name, and no file the row does not name;
- the photos, the measurements (own shapes) and the sheets exist;
- FONT_HOLDS.json beside RESULT ({kit: {numbers or names: {state: partly or over_old, digits, why}}}) does not hold it back, for what only a person can see.
"""
import json, re, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import numpy as np
from PIL import Image
import nfl_txtr as T
from mod_editor.core import nfl2k5_uniform_art_2026 as U
from mod_editor.core.nfl2k5_uniform_slots import FRANCHISES

SETS = ('digit_jersey', 'digit_arm', 'digit_helmet')
SYSTEM = ('/usr/', '/etc/', '/lib', '/bin/', '/proc/', '/sys/', '/dev/', '/opt/', '/var/', '/run/')
CODE = ('.py', '.pyc', '.so', '.pth', '.typed')
PICTURES = ('.png', '.jpg', '.jpeg', '.bmp', '.tga', '.dds', '.webp', '.tif', '.tiff', '.gif')
STATES = {'partly': 'partly measured', 'over_old': 'laid over old shapes'}          # beside proven, open and rule
OLD_NAME = re.compile(r'(digit(2x)?_(jersey|arm|helmet)_\d|names)\.\w+$')
many = lambda v: v if isinstance(v, list) else [v] if v else []


def rgba(path):
    with Image.open(path) as im: return np.asarray(im.convert('RGBA'))


def game_pictures(package):
    """{part: picture} of the numbers and names in one kit package."""
    cs = T.parse_chunks(package); out = {}
    for part, (i, name) in U.PARTS.items():
        if part.startswith('digit') or part == 'names': out[part] = U.picture(T.decode_chunk(package, cs[i])[0], cs[i], name)
    return out


def values(pictures, kind):
    """Tile, the rows the 8 fills, and the kit's own number colours: what a script needs so that it never opens the game's picture."""
    a = pictures[f'{kind}_8']; y = np.nonzero(a[..., 3].max(1) > 127)[0]
    if not len(y): return None
    c, n = np.unique(a[a[..., 3] > 240][:, :3], axis=0, return_counts=True); top = [i for i in n.argsort()[::-1] if n[i] >= .035 * n.sum()][:6]
    return dict(tile=[int(a.shape[1]), int(a.shape[0])], top=int(y.min()), bottom=int(y.max()) + 1, colours=['%02x%02x%02x' % tuple(int(v) for v in c[i]) for i in top])


def digit_sets(folder):
    return [s for s in SETS if any((Path(folder) / f'{s}_{n}.png').is_file() for n in range(10))]


def template(packages, final, kits):
    out = {}
    for kit in kits:
        row = out.setdefault(kit[:2], dict(club=FRANCHISES.get(kit[:2], ''), method='', source=[], command=[], folder='', reference=[], measured=[], kits={}, names=dict(method='', source=[], command=[], folder='', reference=[], measured=[])))
        pics = game_pictures((Path(packages) / f'{kit}.IFF').read_bytes()); here = Path(final) / kit
        row['kits'][kit] = dict(jersey='', compare='', names_compare='', values={s: v for s in SETS if (v := values(pics, s))}, in_final=digit_sets(here) + (['names'] if (here / 'names.png').is_file() else []))
    return out


def run(command, folder, kit, out, seconds=600):
    """Runs one command read-only without network; the files it opened."""
    log = Path(out) / 'opened.log'; todo = [str(c).replace('{out}', str(out)).replace('{kit}', kit) for c in command]
    box = ['bwrap', '--ro-bind', '/', '/', '--dev', '/dev', '--proc', '/proc', '--unshare-net', '--die-with-parent', '--bind', str(out), str(out), '--chdir', str(folder)]
    p = subprocess.run([*box, 'strace', '-f', '-y', '-qq', '-e', 'trace=open,openat', '-e', 'signal=none', '-o', str(log), *todo], capture_output=True, text=True, timeout=seconds, env={'PATH': '/usr/bin:/bin', 'HOME': str(Path.home()), 'PYTHONDONTWRITEBYTECODE': '1', 'LANG': 'C.UTF-8'})
    if p.returncode: raise ValueError('the script stops: ' + (p.stderr.strip().splitlines() or ['no message'])[-1][:200])
    return sorted({m[1] for m in re.finditer(r'= \d+<(/[^>]*)>', log.read_text(errors='replace'))})


def judge_files(opened, allowed, out, old):
    """What is wrong with the files a script opened."""
    bad = []; allowed = {str(Path(a).resolve()) for a in allowed}
    for f in opened:
        p = Path(f)
        if f.startswith((*SYSTEM, str(out))) or '/site-packages/' in f or '/dist-packages/' in f or p.suffix in CODE or not p.is_file(): continue
        if OLD_NAME.search(p.name): bad.append(f'opens an old picture: {f}'); continue
        if p.suffix.lower() in PICTURES and U.sha_rgba(rgba(p)) in old: bad.append(f'opens a number of the game under another name: {f}'); continue
        if str(p.resolve()) not in allowed: bad.append(f'opens a file the row does not name: {f}')
    return bad


def check_part(row, kit, parts, final, compare, old, fonts):
    """[] or what is missing for these pictures of one kit."""
    miss = [k for k in ('method', 'source', 'command', 'folder', 'reference') if not row.get(k)]
    if row.get('method') and row['method'] not in ('font', 'shapes'): return ['method is font or shapes']
    if row.get('method') == 'shapes' and not row.get('measured'): miss.append('measured')
    if not compare: miss.append('compare')
    if miss: return ['empty: ' + ', '.join(miss)]
    measured = [m for m in many(row.get('measured')) if m.startswith('/')]          # a file, or the values as text when they stand in the script
    gone = [f for f in [*many(row['source']), *many(row['reference']), *measured, *many(compare)] if not Path(f).is_file()]
    if gone: return [f'does not exist: {f}' for f in gone]
    with tempfile.TemporaryDirectory(prefix='fontproof') as out:
        try: opened = run(row['command'], row['folder'], kit, out)
        except (ValueError, OSError, subprocess.TimeoutExpired) as e: return [str(e)[:260]]
        bad = judge_files(opened, [*many(row['source']), *many(row['reference']), *measured, fonts], out, old)
        for part in parts:
            made, want = Path(out) / kit / f'{part}.png', Path(final) / kit / f'{part}.png'
            if not want.is_file(): bad.append(f'{part} is not in final')
            elif not made.is_file(): bad.append(f'the script does not draw {part}')
            else:
                a, b = rgba(made), rgba(want)
                if a.shape != b.shape or (a != b).any(): bad.append(f'{part}: the script draws another picture than final')
    return bad


def check(packages, final, files, holds=None, kept=None, only=()):
    """{kit: {'numbers'|'names': {state, missing, pictures: {part: digest}, row}}} for every kit in final that has numbers or a name strip.
    kept: {club code: digits that keep the last release's shape}, they may be missing in final; only: these club codes."""
    rows = {}; result = {}
    for f in files:
        for key, row in json.loads(Path(f).read_text(encoding='utf-8')).items():
            for kit, k in row.get('kits', {}).items():
                U.kf.require(kit not in rows, f'{kit}: named twice in the font lists'); rows[kit] = (key, row, k, f)
    for folder in sorted(Path(final).iterdir()):
        kit = folder.name; sets = digit_sets(folder); jobs = {}
        if only and kit[:2] not in only: continue
        if sets: jobs['numbers'] = [f'{s}_{n}' for s in sets for n in range(10) if (folder / f'{s}_{n}.png').is_file() or str(n) not in (kept or {}).get(kit[:2], '')]
        if (folder / 'names.png').is_file(): jobs['names'] = ['names']
        if not jobs: continue
        key, row, k, f = rows.get(kit, ('', {}, {}, '')); out = result[kit] = {}
        old = {U.sha_rgba(a) for p in Path(packages).glob(f'{kit[:2]}*.IFF') for a in game_pictures(p.read_bytes()).values()} if row.get('command') or row.get('names', {}).get('command') else set()
        for job, parts in jobs.items():
            r, compare = (row, k.get('compare')) if job == 'numbers' else (row.get('names', {}), k.get('names_compare')); rule = r.get('method') == 'rule'
            miss = ['no row'] if not row else [] if rule else check_part(r, kit, parts, final, compare, old, f)
            hold = (holds or {}).get(kit, {}).get(job)          # how the shapes were found: a person says so, this check can not see it
            if hold and not rule: miss = [f"{STATES[hold['state']]}: {hold['why']}"] + miss
            out[job] = dict(state='rule' if rule else 'proven' if not miss else hold['state'] if hold else 'open', row=key, missing=miss, digits=hold.get('digits') if hold else None, pictures={p: U.sha_rgba(rgba(folder / f'{p}.png')) for p in parts if (folder / f'{p}.png').is_file()})
    return result


def count(result):
    """Lines for the project rule: proven, open, by club."""
    clubs = {}
    for kit, jobs in result.items():
        for job, r in jobs.items(): clubs.setdefault(FRANCHISES.get(kit[:2], kit[:2]), {}).setdefault((job, r['state']), []).append(kit)
    states = ('proven', 'partly', 'over_old', 'open', 'rule'); word = {**STATES, 'open': 'not checked', 'rule': 'by rule'}
    total = {s: sum(r['state'] == s for j in result.values() for r in j.values()) for s in states}
    digits = lambda job, state, kits: ' (' + ', '.join(sorted({str(result[k][job]['digits']) for k in kits if result[k][job].get('digits') is not None})) + ' digits)' if state == 'partly' and any(result[k][job].get('digits') is not None for k in kits) else ''
    return [', '.join(f'{total[s]} {word.get(s, s)}' for s in states)] + [f'{club}: ' + '; '.join(f'{job} {word.get(state, state)}{digits(job, state, k)} {" ".join(k)}' for (job, state), k in sorted(v.items())) for club, v in sorted(clubs.items())]


if __name__ == '__main__':
    U.kf.require(len(sys.argv) > 5 and sys.argv[1] in ('template', 'check'), __doc__)
    if sys.argv[1] == 'template':
        out = Path(sys.argv[2]); U.kf.require(not out.exists(), f'{out} exists already'); d = template(sys.argv[3], sys.argv[4], sys.argv[5:]); out.write_text(json.dumps(d, indent=1) + '\n', encoding='utf-8'); print(len(d), 'rows', sum(len(r['kits']) for r in d.values()), 'kits')
    else:
        only = [a.split('=')[1].split(',') for a in sys.argv[5:] if a.startswith('--only=')]; files = [a for a in sys.argv[5:] if not a.startswith('--only=')]; only = only[0] if only else []
        beside = lambda n: json.loads(p.read_text(encoding='utf-8')) if (p := Path(sys.argv[4]).parent / n).is_file() else {}
        kept = {c: ''.join(r['kinds']['same']) for c, r in beside('DIGIT_LAYERS.json').items() if not r['open']}
        r = check(sys.argv[2], sys.argv[3], files, beside('FONT_HOLDS.json'), kept, only)
        if only: r = dict(sorted({**{k: v for k, v in beside(Path(sys.argv[4]).name).items() if k[:2] not in only}, **r}.items()))
        Path(sys.argv[4]).write_text(json.dumps(r, indent=1) + '\n', encoding='utf-8'); print('\n'.join(count(r)))
