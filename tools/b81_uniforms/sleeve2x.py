#!/usr/bin/env python3
"""b81-uniform-detail: give one kit package a 256x256 sleeve texture without changing the package's size.

The TSET wrapper (+8 system, +0xC video bytes) and the texture descriptor's format word carry the sleeve's size; the game
allocates, reads and binds from those (0x451D0 / 0x45280 / 0x45100, descriptor bind 0x31FA0) and its vertex UVs are
normalized, so the bigger texture needs no code change. The room comes from the torso and pants chunks before it, whose
streams are padded to their stored size: they are encoded tightly, and chunks 1..3 keep their combined length, so
chunk 4 onwards and the package size stay where they were.
"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import numpy as np
import nfl_txtr as T
from mod_editor.core import nfl2k5_kit_fixes_2026 as kf


from mod_editor.core.nfl2k5_uniform_art_2026 import (mips, quantize, build_tset, encode, build_digit, JERSEY_DIGITS, ARM_DIGITS)  # noqa: E402,F401


def rebuild(package, sleeve=None, torso=None, levels=6, digits=None):
    """The package with new sleeve art (128 or 256 square RGB) and optionally new torso art and digits ({chunk number: RGBA}), same total size."""
    digits = digits or {}
    cs = T.parse_chunks(package); span = lambda i: package[cs[i].offset:cs[i].end_offset]
    kf.require([c.kind for c in cs[:5]] == ['Unif'] + ['TSET'] * 4, 'not a kit package')
    last = max([3, *digits]) + 1; total = cs[last].offset - cs[1].offset      # everything from chunk `last` on stays where it is
    d1, i1 = T.decode_chunk(package, cs[1]); c1 = cs[1]
    if torso is not None: d1, i1, c1 = build_tset(span(1), torso, 6)
    d2, i2 = T.decode_chunk(package, cs[2])
    if sleeve is not None: d3, i3, c3 = build_tset(span(3), sleeve, levels)
    else: (d3, i3), c3 = T.decode_chunk(package, cs[3]), cs[3]
    a, b, c = encode(d1, i1, c1), encode(d2, i2, cs[2]), encode(d3, i3, c3)
    rest = b''.join(encode(*build_digit(span(i), digits[i])) if i in digits else span(i) for i in range(4, last))
    room = total - len(a) - len(b) - len(c) - len(rest); kf.require(room >= 0, f'short by {-room} bytes')
    a = encode(d1, i1, c1, len(a) - 32 + room) if room else a      # the spare room stays behind the torso stream
    out = package[:cs[1].offset] + a + b + c + rest + package[cs[last].offset:]
    kf.require(len(out) == len(package) and [x.kind for x in T.parse_chunks(out)] == [x.kind for x in cs], 'package layout changed')
    return out, dict(torso=len(a) - 32, pants=len(b) - 32, sleeve=len(c) - 32, spare=room, scratch=[x.overlap_scratch_bytes for x in T.parse_chunks(out)[1:4]])


def load_art(folder):
    """(sleeve, torso) RGB arrays from one kit folder: sleeve256.png wins over sleeve.png; a missing file is None."""
    from PIL import Image
    folder = Path(folder); out = []
    for names, sizes in ((('sleeve256.png', 'sleeve.png'), ((256, 256), (128, 128))), (('torso.png',), ((512, 256),))):
        path = next((folder / n for n in names if (folder / n).is_file()), None); art = None
        if path is not None:
            with Image.open(path) as im:
                kf.require(im.size in sizes, f'{path}: size {im.size}')
                kf.require('A' not in im.getbands() or im.getchannel('A').getextrema()[0] == 255, f'{path}: has transparency')
                art = np.asarray(im.convert('RGB'))
        out.append(art)
    return out


def load_digits(folder):
    """{chunk number: RGBA} from digit2x_jersey_0..9.png and digit2x_arm_0..9.png in a kit folder; none is fine, a part set is not."""
    from PIL import Image
    out = {}
    for part, chunks in (('jersey', JERSEY_DIGITS), ('arm', ARM_DIGITS)):
        paths = [Path(folder) / f'digit2x_{part}_{n}.png' for n in range(10)]; have = [p for p in paths if p.is_file()]
        kf.require(len(have) in (0, 10), f'{folder}: {len(have)} of 10 {part} digits')
        for chunk, path in zip(chunks, have):
            with Image.open(path) as im: out[chunk] = np.asarray(im.convert('RGBA'))
    return out


def unread_files(folder):
    """Pictures in a kit folder that this writer does not put on the disc (gloves, helmets, pants, today's-size digits and so on)."""
    known = {'sleeve256.png', 'sleeve.png', 'torso.png'} | {f'digit2x_{p}_{n}.png' for p in ('jersey', 'arm') for n in range(10)}
    return sorted(p.name for p in Path(folder).glob('*.png') if p.name not in known)


def native_sizes(package):
    """Sleeve and torso picture sizes in a package, to spot art a Hi-res pack put there."""
    cs = T.parse_chunks(package); size = lambda i: [(t['width'], t['height']) for t in kf._tset_textures(T.decode_chunk(package, cs[i])[0])][0]
    return dict(torso=size(1), sleeve=size(3))


def apply(disc, folder, progress=print):
    """Write FOLDER/<KIT>/{sleeve256,sleeve,torso,digit2x_*}.png into a disc image, in place. Every package keeps its size and is read back."""
    import zlib
    from mod_editor.core import nfl2k5_music_archive as A
    rows = []; edits = []
    with A.Disc(disc, descriptors=()) as d:
        by = {e.name_id: e for e in d.archive_entries}
        for kit in sorted(p.name for p in Path(folder).iterdir() if p.is_dir()):
            sleeve, torso = load_art(Path(folder) / kit); digits = load_digits(Path(folder) / kit)
            unread = unread_files(Path(folder) / kit)
            if unread: progress(f'{kit}: NOT WRITTEN, this tool does not handle: {", ".join(unread)}')
            if sleeve is None and torso is None and not digits: continue
            e = by[zlib.crc32((kit + '.IFF').encode('utf-16le')) & 0xffffffff]; old = d.read_entry_range(e, 0, e.size)
            if native_sizes(old)['torso'] != (512, 256) or native_sizes(old)['sleeve'] not in ((128, 128), (256, 256)):
                rows.append(dict(kit=kit, state='kept: not the native sizes')); progress(rows[-1]); continue
            new, info = rebuild(old, sleeve, torso, digits=digits)
            spans = []; at = 0                                  # a package can lie across two archive files (24A10 does)
            for p in d.packs:
                lo, hi = max(e.virtual_offset, p.virtual_start), min(e.virtual_offset + e.size, p.virtual_start + p.size)
                if lo < hi: spans.append((d.pack_extents[p.name].byte_offset + lo - p.virtual_start, lo - e.virtual_offset, hi - e.virtual_offset)); at += hi - lo
            kf.require(at == e.size, f'{kit}: package is not fully inside the archive')
            edits.append((spans, old, new, e.table_index))
            rows.append(dict(kit=kit, state='written', not_written=unread, **info)); progress(rows[-1])
    with open(disc, 'r+b') as f:
        for spans, old, new, _ in edits:
            for at, lo, hi in spans:
                f.seek(at); kf.require(f.read(hi - lo) == old[lo:hi], 'the disc changed underneath'); f.seek(at); f.write(new[lo:hi])
    with A.Disc(disc, descriptors=()) as d:
        for _, _, new, index in edits: kf.require(d.read_entry_range(d.archive_entries[index], 0, len(new)) == new, 'read-back differs')
    return rows


if __name__ == '__main__':
    kf.require(len(sys.argv) == 3, 'usage: sleeve2x.py DISC FOLDER'); apply(sys.argv[1], sys.argv[2])
