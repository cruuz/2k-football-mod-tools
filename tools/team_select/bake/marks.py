"""marks.py --check DISC: which helmets of a finished disc are not the ones their marks were laid on, and whether they still get them.
marks.py DISC SHEETS PLAIN SAME.json [REDSKINS]: the official marks of the large helmets as pieces, data/nfl2k5_team_select/marks.bin and .json.

SHEETS  1024 x 1024 textures of the helmets with the clubs' official files laid in, KIT.png
SAME    {kit: kit whose sheet it uses}. A piece holds only what was laid in: nothing of the disc's texture.
PLAIN   the 256 x 256 textures the sheets were painted on, KIT.png
REDSKINS folder with 29H0.IFF and so on, the uniform files the option Keep Washington Redskins makes; their sheets are 29H0r.png
"""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_historic_styles as hs  # noqa: E402
from mod_editor.core import nfl2k5_moment_kits as kits  # noqa: E402
from mod_editor.core import nfl2k5_team_select_draw as draw  # noqa: E402


def ground(path):
    """The enlarged texture exactly as it was under the sheet's marks."""
    from scipy import ndimage as nd
    a = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)
    out = np.empty((1024, 1024, 3), np.uint8)
    for c in range(3):
        u = nd.zoom(np.pad(a[..., c], 4, "edge"), 4, order=3, mode="nearest", grid_mode=True)[16:1040, 16:1040]
        s = nd.gaussian_filter(u, 2.1)
        s = s + .6 * (s - nd.gaussian_filter(s, 3.))
        out[..., c] = np.clip(np.clip(s, nd.minimum_filter(u, 7), nd.maximum_filter(u, 7)), 0, 255)
    return out


def piece(sheet, plain):
    """Where something was laid in: more than 3 of 255, without single points."""
    m = np.abs(sheet.astype(int) - plain).max(-1) > 3
    around = sum(np.roll(m, (y, x), (0, 1)).astype(int) for y in (-1, 0, 1) for x in (-1, 0, 1))
    return m & (around > 3)


def gone(plain, now):
    """Dark slots of the shell the sheet was painted on that the disc's helmet no longer has: what was blended round them stays out."""
    dark = Image.fromarray(((plain.max(-1) < 90) & (now.max(-1) > plain.max(-1).astype(int) + 60)).astype(np.uint8) * 255)
    for small in (ImageFilter.MinFilter(5), ImageFilter.MaxFilter(5), ImageFilter.MaxFilter(23)):
        dark = dark.filter(small)
    return np.asarray(dark) > 0


def gray(rgb):
    """No color, no white and no solid black (a tiger's stripe): what a black slot leaves when it is blended into the shell."""
    black = Image.fromarray(((rgb.max(-1) <= 40) * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(13)).filter(ImageFilter.MaxFilter(15))
    return (rgb.max(-1).astype(int) - rgb.min(-1) < 45) & (rgb.max(-1) < 215) & (np.asarray(black) == 0)


# A stray block of 4 x 4 points in the horn of these Rams helmets on the disc; the official horn covers it.
BLOCK = {kit for side in "HA" for kit in (f"23{side}1", f"23{side}2", f"23{side}4", f"23{side}5", f"23{side}6")}


def main(disc, sheets, plain, same, redskins=None):
    same = json.loads(Path(same).read_text())
    raw, rows, of, known, changed = bytearray(), [], {}, {}, []
    for f in Path(sheets).glob("*.png"):
        if f.stem not in same and int(f.stem[:2]) >= 30 and not f.stem.endswith("r"):
            same[f.stem] = f.stem
    with hs.Source(disc) as source:
        work = [(kit, sheet, lambda kit=kit: source.get(kits.selector_name(kit))) for kit, sheet in sorted(same.items())]
        work += [(f.stem, f.stem + "r", f.read_bytes) for f in sorted(Path(redskins).glob("*.IFF"))] if redskins else []
        for n, (kit, sheet, package) in enumerate(work):
            texture = draw.Uniform(package()).texture(draw.HELMET)[..., :3]
            key = (hashlib.sha256(texture.tobytes()).hexdigest(), hashlib.sha256((Path(sheets) / f"{sheet}.png").read_bytes()).hexdigest())
            if key not in known:
                was = np.asarray(Image.open(Path(plain) / f"{sheet}.png").convert("RGB"))
                if (was != texture).any():
                    changed.append((kit, sheet, round(float(np.abs(was.astype(int) - texture).mean()), 2)))
                rgb = np.asarray(Image.open(Path(sheets) / f"{sheet}.png").convert("RGB"))
                under = ground(Path(plain) / f"{sheet}.png")
                where = piece(rgb, under)
                off = where & gone(under, draw.smooth(texture)) & gray(rgb) if kit[:2] != "06" else where & False   # the Bengals' stripes are black
                if off.any():
                    print(kit, "left out at old slots:", int(off.sum()), "of", int(where.sum()), flush=True)
                where &= ~off
                if kit[:2] == "06":                                         # orange points of the disc inside a black stripe by the ear hole
                    speck = (rgb.max(-1) < 40) & (draw.smooth(texture).max(-1) > 45)
                    for strip in (slice(840, 940), slice(84, 184)):
                        where[strip, 320:420] |= speck[strip, 320:420]
                if kit in BLOCK:
                    where[209 * 4:219 * 4, 89 * 4:99 * 4] = where[37 * 4:47 * 4, 89 * 4:99 * 4] = True
                known[key] = None
                if where.sum() > 60:
                    box, data = draw.pack_mark(where, rgb)
                    digest = hashlib.sha256(data).hexdigest()
                    at = next((i for i, r in enumerate(rows) if r["sha256"] == digest), None)
                    if at is None:
                        at = len(rows)
                        rows.append(dict(box=box, offset=len(raw), size=len(data), sha256=digest, share=round(float(where.mean()), 4)))
                        raw += data
                    known[key] = at
            if known[key] is not None:
                of.setdefault(kit, []).append([key[0][:16], known[key]])
            if n % 50 == 0:
                print(n, len(work), len(rows), len(raw), flush=True)
    print("texture on the disc is not the one under the sheet:", changed)
    draw.DATA.mkdir(exist_ok=True)
    (draw.DATA / "marks.bin").write_bytes(raw)
    doc = dict(schema="nfl2k5-team-select-marks/1", sha256=hashlib.sha256(raw).hexdigest(), size=len(raw), kits=of, marks=rows)
    (draw.DATA / "marks.json").write_text(json.dumps(doc, indent=0) + "\n", encoding="utf-8", newline="\n")
    print(len(same), "kits,", len(rows), "pieces,", len(raw), "bytes")


def check(disc):
    bad = 0
    with hs.Source(disc) as source:
        for kit, listed in sorted(draw.marks()[0]["kits"].items()):
            if not source.has(kits.selector_name(kit)):
                print(kit, "is not on the disc")
                continue
            texture = draw.Uniform(source.get(kits.selector_name(kit))).texture(draw.HELMET)[..., :3]
            if not hashlib.sha256(texture.tobytes()).hexdigest().startswith(tuple(known for known, _ in listed)):
                large = draw.smooth(texture)
                kept = any(draw.with_mark(large, n) is not None for _, n in listed)
                print(kit, "changed helmet,", "still gets its mark" if kept else "shows the disc's own texture")
                bad += 1
    print(bad, "helmets changed")
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(check(sys.argv[2]) if sys.argv[1] == "--check" else main(*sys.argv[1:]))
