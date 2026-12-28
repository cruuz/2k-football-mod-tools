"""What the new main menu needs on the disc: its title line and its film. EXPERIMENTAL; 128 MB builds only.

Title: one raw texture ``menutitle`` (256x64, one point per point of the 720x480 frame) at the end of the menus'
resource file, outer 8. It is found by name, so nothing in that file moves; an own copy is replaced in place.

Film: six shots, each a file of 24 raw DXT1 textures (512x1024) with four finished pictures of 512x256 in each:
96 pictures, 3.2 seconds at 30 a second (``tools/main_menu/shots.py`` makes them). The Crib movie cut leaves its 23 reels
as 2,048 byte stubs that keep their names; six of them, outers 4299 to 4304, take the shots. Nothing else on the disc
opens those names (the cut disables the only caller). Same archive writer, checks and read-back as ``nfl2k5_custom_intro``. ``restore`` puts the stubs back.

The page that shows them is ``main_page`` of the common menu program (``nfl2k5_menu_look``, ``main_menu_hooks``: one word).
The build option ``main_menu_film`` is the folder of the six shots, which comes with the SOFTDRINK pack;
``data/nfl2k5_main_menu/film.json`` lists them by SHA-256. Page and film go in together or not at all.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import zlib

from . import nfl2k5_crib_reclaim as crib
from . import nfl2k5_custom_intro as intro
from . import nfl2k5_music_archive as archive
from . import nfl2k5_music_banks as banks

OWNER = "nfl2k5_main_menu_film"
SCHEMA = "nfl2k5_main_menu_film/v2"
TITLE, TITLE_OUTER, TITLE_SIZE = "menutitle", 8, (256, 64)
OUTERS, SHEETS, SHEET_BYTES, SHOT_BYTES = crib.FILM_OUTERS, crib.FILM_SHEETS, crib.FILM_SHEET_BYTES, crib.FILM_BYTES
STILLS, EACH, ROW = ("menustill0", "menustill1"), 4, 256 // 4 * 1024      # one picture is 64 rows of DXT1 blocks
require = archive.require
DATA = Path(__file__).resolve().parents[2] / "data/nfl2k5_main_menu"


def read_shots(folder):
    """The six shots 0.bin to 5.bin, checked: {outer: bytes}"""
    from tools import nfl_txtr as tx
    out = {}
    for i, outer in enumerate(OUTERS):
        data = (Path(folder) / f"{i}.bin").read_bytes()
        require(is_shot(len(data), data[:32]), f"shot {i} of the menu film has the wrong size")
        chunks = tx.parse_chunks(data)
        require(len(chunks) == SHEETS, f"shot {i} of the menu film: {len(chunks)} pictures, not {SHEETS}")
        for n, chunk in enumerate(chunks):
            info = tx.parse_texture(tx.decode_chunk(data, chunk)[0], chunk)
            require((info.name, info.format_name, info.width, info.height, info.mip_levels) == (f"menushot{i}{n:02d}", "DXT1", 512, 1024, 1),
                    f"shot {i} of the menu film, picture {n}: {info}")
        out[outer] = data
    return out


is_shot = crib.is_film_shot
CAPTION = "Main menu over a film (experimental)"
HELP_TEXT = ("The main menu stands beside a film of six shots over the whole picture. Its rows and everything behind them are the "
             "game's own. Needs the 128 MB memory option, widescreen, the Crib movie cut and the film from the SOFTDRINK pack.")


def folder_problem(folder) -> str:
    """Why this folder cannot be the film, as one plain reason; "" = it is exactly the listed one."""
    for name, want in json.loads((DATA / "film.json").read_text(encoding="utf-8"))["files"].items():
        path = Path(folder) / name
        if not path.is_file():
            return f"the film folder has no {name}"
        if archive.file_hash(path) != want:
            return f"{name} in the film folder is not the one of this version"
    return ""


def page_state(payload) -> str:
    """retail / applied / foreign: the page's one word in the executable."""
    from . import nfl2k5_menu_look as menus
    return menus.status(payload, menus.main_menu_hooks)


def install_page(payload) -> bytes:
    """Page and common program. The program's place is the one of the option menu_look and holds the same bytes with or without it."""
    from . import nfl2k5_broadcast_look as look, nfl2k5_menu_look as menus
    return menus.apply(look.reserve("menu_look", bytes(payload)), enabled=True, hooks=menus.main_menu_hooks)[0]


def disc_state(source) -> str:
    """retail (no film) / applied (film, title and first pictures) / mixed / foreign"""
    from tools import nfl_txtr as tx
    try:
        with archive.Disc(source, descriptors=()) as disc:
            if crib.status(banks._xbe(disc)) != "applied":
                return "retail"
            film, entry = _inspect(disc) == "film", disc.archive_entries[TITLE_OUTER]
            menus = disc.read_entry_range(entry, 0, entry.size)
        ours = menus[len(without_ours(menus)):]
        names = [tx.parse_texture(tx.decode_chunk(ours, chunk)[0], chunk).name for chunk in tx.parse_chunks(ours)] if ours else []
        return "applied" if film and names == [TITLE, *STILLS] else "mixed" if film or names else "retail"
    except (ValueError, OSError, IndexError, struct.error):
        return "foreign"


# --- the title line ------------------------------------------------------------------------------
def title_texture(rgba: bytes) -> bytes:
    """A raw 256 colour texture chunk of 256x64 RGBA bytes."""
    import numpy as np
    from PIL import Image
    from tools import nfl_txtr as tx
    w, h = TITLE_SIZE
    require(len(rgba) == w * h * 4, "the title line must be 256x64")
    im = np.frombuffer(rgba, np.uint8).reshape(-1, 4).astype(int)
    im[im[:, 3] < 3] = 0
    # 256 colours for colour and transparency together: colours count as much as they are seen
    pre = Image.fromarray(np.dstack([(im[:, :3] * im[:, 3:] // 255).reshape(h, w, 3), im[:, 3].reshape(h, w)]).astype(np.uint8), "RGBA")
    q = pre.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    index = np.asarray(q).reshape(-1)
    palette = np.zeros((256, 4), int)
    for i in range(256):
        rows = im[index == i]
        if len(rows):
            a = rows[:, 3].sum()
            palette[i] = [*(np.round((rows[:, :3] * rows[:, 3:]).sum(0) / a) if a else (0, 0, 0)), round(rows[:, 3].mean())]
    video = tx.swizzle_2d(index.astype(np.uint8).tobytes(), w, h, 1) + palette[:, [2, 1, 0, 3]].astype(np.uint8).tobytes()
    raw_name = (TITLE + "\0").encode("utf-16-le")
    system, at = bytearray(128), (32 + len(raw_name) + 3) & ~3
    system[12:20] = b"TXTR" + struct.pack("<I", 0x11)
    struct.pack_into("<I", system, 0x14, at - 0x13)
    system[32:32 + len(raw_name)] = raw_name
    struct.pack_into("<IIII", system, at, 0, 0, w * h, 0x06610B29 & ~0x0FF00000 | 8 << 20 | 6 << 24)     # 256 colours, one level, 2^8 x 2^6
    raw = struct.pack("<4s7I", b"TXTR", 128 + len(video), 128, len(video), 0, 0, 0, 0) + bytes(system) + video
    chunk = tx.parse_chunks(raw)[0]
    out, _ = tx.decode_chunk(raw, chunk)
    info = tx.parse_texture(out, chunk)
    require((info.name, info.format_name, info.width, info.height, info.mip_levels) == (TITLE, "P8", w, h, 1), f"the title texture does not read back: {info}")
    return raw


def title_picture(folder=None) -> bytes:
    from PIL import Image
    return Image.open(Path(folder or DATA) / "title.png").convert("RGBA").tobytes()


def stills(shots) -> bytes:
    """The first picture of every shot, four to a texture: they lie in the menus' own file and stand there at once."""
    from tools import nfl_txtr as tx
    out, at = b"", 32 + 128
    for n, name in enumerate(STILLS):
        video = b"".join(shots[outer][at:at + ROW] for outer in OUTERS[n * EACH:n * EACH + EACH])
        old = shots[OUTERS[0]][:at]                                         # head and system part of a shot's first texture, renamed
        raw_name = (name + "\0").encode("utf-16-le")
        chunk = old[:64] + raw_name.ljust(24, b"\0") + old[88:] + video + video[-1024:] * ((SHEET_BYTES - len(video)) // 1024)
        info = tx.parse_texture(tx.decode_chunk(chunk, tx.parse_chunks(chunk)[0])[0], tx.parse_chunks(chunk)[0])
        require((info.name, info.format_name, info.width, info.height) == (name, "DXT1", 512, 1024), f"the still does not read back: {info}")
        out += chunk
    return out


def without_ours(collection: bytes) -> bytes:
    """outer 8 without our textures at its end"""
    from tools import nfl_txtr as tx
    chunks = tx.parse_chunks(collection, allow_trailing=True)
    while chunks and chunks[-1].kind == "TXTR" and not chunks[-1].compressed and tx.parse_texture(
            tx.decode_chunk(collection, chunks[-1])[0], chunks[-1]).name in (TITLE, *STILLS):
        collection = collection[:chunks.pop().offset]
    return collection


def _inspect(disc):
    """stub (no film) or film"""
    require(len(disc.archive_entries) > OUTERS[-1], "Crib movie inventory is incomplete")
    require(crib.status(banks._xbe(disc)) == "applied", "the menu film needs the Crib movie cut")
    names, found = {i: name for i, name, *_ in crib.MOVIES}, set()
    for outer in OUTERS:
        entry = disc.archive_entries[outer]
        require(entry.name_id == zlib.crc32(names[outer].upper().encode("utf-16le")), "foreign resource ID in the menu film's place")
        if entry.size == len(crib.TOMBSTONE) and disc.outer_hash(outer) == hashlib.sha256(crib.TOMBSTONE).hexdigest():
            found.add("stub")
        else:
            require(is_shot(entry.size, disc.read_entry_range(entry, 0, min(entry.size, 32))), "foreign data in the menu film's place")
            found.add("film")
    require(len(found) == 1, "only a part of the menu film is there")
    return found.pop()


def _geometry(disc, changes):
    geometry = archive.layout(disc, {i: len(data) for i, data in changes.items()}, spill=True)
    run = intro._resized_run(disc, geometry)
    if run is not None:                                                     # the last packs grow where they are
        at = disc.pack_extents[run[0]["name"]].byte_offset
        for pack in run:
            pack["offset"], pack["sector"] = at, (at - disc.partition) // 2048
            at += pack["size"]
        extent = disc.pack_extents["F"]
        end = extent.byte_offset + extent.size
        geometry["tail"] = dict(source_offset=end, size=disc.image_size - end, offset=at)
        geometry["image_size"] = at + (disc.image_size - end)
    return geometry


def _verify(source, output, changes, size):
    with archive.Disc(source, descriptors=()) as old, archive.Disc(output, descriptors=()) as new:
        state = _inspect(new)
        for i, data in changes.items():
            require((new.archive_entries[i].size, new.outer_hash(i)) == (len(data), hashlib.sha256(data).hexdigest()),
                    f"outer {i} read-back differs")
        require(new.image_size == size, "output length differs from plan")
        require(banks._xbe(old) == banks._xbe(new), "executable changed")
        require(len(old.archive_entries) == len(new.archive_entries), "outer count changed")
        rows = []
        for a, b in zip(old.archive_entries, new.archive_entries):
            require(a.name_id == b.name_id, "retained outer ID changed")
            if a.table_index not in changes:
                digest_ = old.outer_hash(a.table_index)
                require(a.size == b.size and digest_ == new.outer_hash(b.table_index), f"retained outer {a.table_index} changed")
                rows.append((a.table_index, digest_))
        require(set(old.entries) == set(new.entries), "named file inventory changed")
        for name, a in old.entries.items():
            if a.attributes & 0x10 or name.startswith("vc_53450030/"):
                continue
            b = new.entries[name]
            require(a.size == b.size and archive.digest(lambda n, at: old.read(n, a.byte_offset + at), a.size)
                    == archive.digest(lambda n, at: new.read(n, b.byte_offset + at), b.size), f"unrelated named file changed: {name}")
        require(intro._table_padding(old) == intro._table_padding(new), "bytes after the outer table differ")
        return dict(state=state, changed={i: len(data) for i, data in changes.items()}, retained_outers=len(rows),
                    retained_inventory_sha256=hashlib.sha256(json.dumps(rows).encode()).hexdigest(),
                    output_sha256=archive.file_hash(output), output_bytes=new.image_size)


def rebuild(source, output, *, film=None, title=None, overwrite=False, progress=None):
    """A checked copy of ``source``. film: read_shots(), or the stubs ({outer: bytes}); title: True puts our textures in, False takes them
    out; None leaves that part as it is."""
    progress = progress or (lambda *_: None)
    source, output = Path(source).resolve(), Path(output).absolute()
    changes = {}
    with archive.Disc(source, descriptors=()) as disc:
        state = _inspect(disc)
        changes.update(film or {})
        if title is not None:
            entry = disc.archive_entries[TITLE_OUTER]
            clean = without_ours(disc.read_entry_range(entry, 0, entry.size))
            changes[TITLE_OUTER] = clean + (title_texture(title_picture()) + (stills(film) if film and len(film[OUTERS[0]]) == SHOT_BYTES else b"") if title else b"")
        changes = {i: data for i, data in changes.items() if disc.outer_hash(i) != hashlib.sha256(data).hexdigest()}
        geometry = _geometry(disc, changes)
        scratch = max(geometry["image_size"], disc.image_size) + 16 * archive.BLOCK

    def build(_directory, staged):
        if not changes:
            return {}
        with archive.Disc(source, descriptors=()) as disc:
            fd = os.open(staged, os.O_RDWR | getattr(os, "O_BINARY", 0))
            try:
                banks._write_archive(fd, disc, geometry, changes, {}, progress)
                at, fill = intro._table_padding(disc)
                if fill:
                    archive.write_virtual(fd, geometry["packs"], at, fill)
                tail = geometry.get("tail")
                if tail and tail["size"]:
                    archive.write_all(fd, disc.read(tail["size"], tail["source_offset"]), tail["offset"])
                os.ftruncate(fd, geometry["image_size"])
                os.fsync(fd)
            finally:
                os.close(fd)
        return dict(written={i: len(data) for i, data in changes.items()})

    built, checked = archive.transactional_copy(
        source, output, source_sha256=archive.file_hash(source), scratch_bytes=scratch, build=build,
        verify=lambda staged, _: _verify(source, staged, changes, geometry["image_size"] if changes else Path(source).stat().st_size),
        overwrite=overwrite, progress=progress)
    return dict(schema=SCHEMA, owner=OWNER, experimental=True, source_state=state,
                output=str(output), written=built, verification=checked)


def restore(source, output, *, overwrite=False, progress=None):
    return rebuild(source, output, film=dict.fromkeys(OUTERS, crib.TOMBSTONE), title=False, overwrite=overwrite, progress=progress)


def image_status(source):
    try:
        with archive.Disc(source, descriptors=()) as disc:
            return _inspect(disc)
    except (ValueError, OSError, IndexError, struct.error):
        return "foreign"


def finish_output(target, film_path=None, progress=None):
    """Called only on Build's disposable output, before its publication: the title line, and the film if there is one."""
    data, target = read_shots(film_path) if film_path else None, Path(target).resolve()
    with tempfile.TemporaryDirectory(prefix=".menu-film-", dir=target.parent) as temp:
        staged = Path(temp).resolve() / "film.iso"
        receipt = rebuild(target, staged, film=data, title=True, progress=progress)
        os.replace(staged, target)
    receipt["output"] = str(target)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status").add_argument("source")
    put = sub.add_parser("rebuild")
    for name in ("source", "output", "film"):
        put.add_argument(name)
    back = sub.add_parser("restore")
    for name in ("source", "output"):
        back.add_argument(name)
    a = parser.parse_args(argv)
    result = (image_status(a.source) if a.command == "status" else restore(a.source, a.output) if a.command == "restore"
              else rebuild(a.source, a.output, film=read_shots(a.film), title=True))
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
