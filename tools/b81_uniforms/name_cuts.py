#!/usr/bin/env python3
"""b81-uniform-detail: no kit may cut a surname at the edge of the name plate that the last release's letters showed whole.

  name_cuts.py PACKAGES FINAL       every kit, every surname of the roster (club_surnames.json); one line per kit that got worse
"""
import json, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[2] / 'tools'), str(Path(__file__).resolve().parent)]
import nfl_txtr as T
import pack_final as P


def every_surname():
    d = json.loads(Path(P.__file__).with_name('club_surnames.json').read_text(encoding='utf-8')); return sorted({n for k, v in d.items() if k != 'about' for n in v} | set(P.LONG_NAMES))


def worse(old, new, names):
    """[(name, columns before, columns now)] for names that are cut now and are wider than before."""
    return [(n, a, b) for n in names if (b := P.name_width(n, new)) > P.PLATE and b > (a := P.name_width(n, old))]


def old_widths(package):
    c = T.parse_chunks(package)[44]; return [int(w) for _, w in P.U.glyphs.name_widths(package[c.offset:c.end_offset])]


def check(packages, final):
    names = every_surname(); out = {}
    for f in sorted(Path(packages).glob('*.IFF')):
        new = Path(final) / f.stem / 'names_widths.json'
        if new.is_file() and (w := worse(old_widths(f.read_bytes()), P.load_widths(new), names)): out[f.stem] = w
    return out


if __name__ == '__main__':
    P.kf.require(len(sys.argv) == 3, __doc__); r = check(sys.argv[1], sys.argv[2])
    for kit, w in r.items(): print(kit, ', '.join(f'{n} {a} -> {b}' for n, a, b in w))
    print(len(r), 'kits cut a name more than before'); sys.exit(bool(r))
