#!/usr/bin/env python3
"""b82 numbers: a copy of a released v0.10.1 disc brought up to the centred numbers in place, by the owners' own paths
(the owner-path shortcut of the hotfix lane's update_owners.py), for the in-game proof.

    update_disc.py RELEASED.xiso.iso OUT.xiso.iso [WORKERS [KIT,KIT,...]]

default.xbe: nfl2k5_number_kerning.apply_spacing (the routine of v0.10.1, "both", becomes the centre routine) and
nfl2k5_team_number_scale.apply (the cave of v0.10.1, "previous", is upgraded in place with the same table). Kit packages:
every finished kit gets the measurements of its own digits (nfl2k5_uniform_art_2026.rebuild_kit with the gap, no picture rows,
so every picture stays), and the Titans' 28H0 / 28A0 get the redrawn digits of data/nfl2k5_uniform_art_2026 (chest / back and shoulder:
the pictures that change; the released disc holds the old finished ones). Each package is written back in its own place and read back.
Player bodies: the straight number decals (nfl2k5_player_scenes, the same composition as the build's).
"""
import hashlib
import os
import shutil
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import nfl_txtr as T  # noqa: E402
from mod_editor.core import mod_build as m  # noqa: E402
from mod_editor.core import nfl2k5_music_archive as A  # noqa: E402
from mod_editor.core import nfl2k5_number_kerning as nk  # noqa: E402
from mod_editor.core import nfl2k5_player_scenes as PS  # noqa: E402
from mod_editor.core import nfl2k5_team_number_scale as ns  # noqa: E402
from mod_editor.core import nfl2k5_uniform_art_2026 as U  # noqa: E402

TITANS = ("28H0", "28A0")
REDRAWN = tuple(f"digit_{where}_{n}" for where in ("jersey", "arm") for n in (0, 1, 2, 4, 6, 7, 8, 9))


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def job(args):
    kit, image, spans = args
    d = U.document()
    package = U._read_spans(image, spans)
    rows, sheet = {}, None
    if kit in TITANS:                                  # the new digits over the released finished ones (each picture is its whole paint)
        before_pkg = (Path(os.environ["B82_BEFORE_ART"]) / f"{kit}.IFF").read_bytes(); bcs, cs = T.parse_chunks(before_pkg), T.parse_chunks(package)
        sheets, size = [], 0
        for part in REDRAWN:
            row = d["kits"][kit][part]; i, name = U.PARTS[part]
            before = U.picture(T.decode_chunk(before_pkg, bcs[i])[0], bcs[i], name)
            art = U.unpack_picture(before, row.get("recolour"), U._paint(U.load_sheet(kit, d["sheets"].get(kit)), row, before.shape))
            now = U.picture(T.decode_chunk(package, cs[i])[0], cs[i], name)
            rows[part] = dict(before=U.sha_rgba(now), after=row["after"], paint=[size, 0, art.shape[1], art.shape[0], 0, 0])
            sheets.append(art); size += art.shape[1]
        sheet = __import__("numpy").zeros((max(a.shape[0] for a in sheets), size, 4), "uint8")
        at = 0
        for art in sheets:
            sheet[:art.shape[0], at:at + art.shape[1]] = art; at += art.shape[1]
    try:
        new, note = U.rebuild_kit(package, rows, sheet, True, d["widths"].get(kit), nk.gap_of(kit), None, None)
    except ValueError as e:
        if "short by" not in str(e):
            raise ValueError(f"{kit}: {e}") from e
        return kit, None, dict(kept=[], short=str(e)), None      # a finished package packed too tightly to take the measurements in place: it stays
    return kit, new, note, hashlib.sha256(package).hexdigest()


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2]); workers = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    only = set(sys.argv[4].split(",")) if len(sys.argv) > 4 else None     # a second run for the kits the first one kept
    if out.exists():                                   # a second run goes on where the first stopped (each step changes nothing twice)
        say("going on with", out)
    else:
        t = time.time(); shutil.copyfile(src, str(out) + ".part"); os.replace(str(out) + ".part", out); say("copied", int(time.time() - t), "s")
    x = m._xbe_bytes(out)
    say("number routine", nk.state(x)); x, r = nk.apply_spacing(x); say("  ->", nk.state(x), r["changed_bytes"], "bytes")
    say("number sizes", ns.status(x)); x, r = ns.apply(x, ns.read_settings(x)["scales"]); say("  ->", ns.status(x), r.get("changed_bytes"), "bytes", r.get("upgraded_from_previous", False))
    m._write_xbe_bytes(out, x)
    d = U.document()
    with A.Disc(out, descriptors=()) as disc:
        by = {e.name_id: e for e in disc.archive_entries}
        jobs = [(k, str(out), U._spans(disc, by[zlib.crc32((k + ".IFF").encode("utf-16le")) & 0xFFFFFFFF]))
                for k in sorted(d["kits"]) if (only is None or k in only) and zlib.crc32((k + ".IFF").encode("utf-16le")) & 0xFFFFFFFF in by]
    places = {k: spans for k, _i, spans in jobs}
    written = kept = 0
    with ProcessPoolExecutor(workers) as ex:
        for kit, new, note, before in ex.map(job, jobs):
            if note.get("kept") or note.get("short"):
                kept += 1; say(kit, "KEPT", note.get("kept") or note["short"]); continue
            if new is not None:
                U._write_spans(str(out), places[kit], before, new); written += 1
    say("kits written", written, "kept", kept, "of", len(jobs))
    using, _ = PS.owners(); r = PS.apply_to_image(out, using, captains=True, decals=True); say("player bodies", r["status"], r.get("number_decals"))
    say("UPDATED", out, "xbe", hashlib.sha256(m._xbe_bytes(out)).hexdigest())


if __name__ == "__main__":
    main()
