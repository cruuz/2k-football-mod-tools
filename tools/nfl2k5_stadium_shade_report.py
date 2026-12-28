#!/usr/bin/env python3
"""How much of every playing field lies in shade, by stadium and time of day, read from a finished disc.

Lists each dry bundle's shadow texture over the field (goal line to goal line and the end zones): the mean darkening the
game draws and the share of the field in deep shade. Marks a stadium whose field is mostly shade, the fault the 12/10 disc
had at Buffalo, Levi's, Arizona and Miami, where a shadow was cast with another building's sun.

  python3 tools/nfl2k5_stadium_shade_report.py DISC [--before OTHER_DISC] [--limit .60]
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]


def measure(disc):
    """{bundle: (mean darkening, share in deep shade)} of the dry day, afternoon and night bundles."""
    from mod_editor.core import nfl2k5_modern_metlife as ml, nfl2k5_music_archive as music
    from mod_editor.core import nfl2k5_stadium_light as light, nfl2k5_stadium_shadow as shadow, nfl2k5_stadium_sun as sun
    with music.Disc(Path(disc).resolve(), descriptors=()) as d:
        x = d.entries["default.xbe"]
        new = sun.turf_status(d.read(x.size, x.byte_offset)) == "applied"
    out = {}
    with ml._outer_image()(str(disc)) as archive:
        ids = {e.name_id: e for e in archive.entries}
        for name in (n for n in light.field_bundles() if n[0] == "s" and n[4] == "d"):
            e = ids.get(ml.name_id(name))
            data = archive.read(e.virtual_offset, e.size) if e else None
            if data is None or shadow.shadow_chunk(data) is None:
                continue
            alpha = shadow.read_alpha(data)[128 - 77:128 + 77, 128 - 33:128 + 33] / 255
            dark = 1 - light.shadow_left(alpha * 255) if new else alpha * light.RETAIL_SHADOW   # what each shader makes of the same alpha
            out[name[:5]] = float(dark.mean()), float((dark > .75 * max(dark.max(), .2)).mean())
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("disc")
    ap.add_argument("--before")
    ap.add_argument("--limit", type=float, default=.60, help="share of the field in deep shade that is reported")
    args = ap.parse_args(argv)
    now, old = measure(args.disc), measure(args.before) if args.before else {}
    bad = []
    for name, (mean, share) in now.items():
        flag = share > args.limit
        bad += [name] * flag
        was = f"   before {old[name][0]:.2f} {old[name][1]:.2f}" if name in old else ""
        print(f"{name}  darkening {mean:.2f}  deep shade {share:.2f}{was}{'   <-- mostly shade' if flag else ''}")
    print(f"SHADEDONE {len(now)} fields, {len(bad)} mostly in shade: {' '.join(bad) or 'none'}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
