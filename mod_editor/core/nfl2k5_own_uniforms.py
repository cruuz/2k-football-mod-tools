"""The user's own uniform pictures on top of the SOFTDRINK league artwork: the user's own change always comes last.

A build with the league artwork takes one recipe, and every uniform step after it is pinned to the pictures of that recipe.
So the open project is split (``split``):

* what belongs to a kit package (jersey, sleeves, pants, helmets, digits, name letters, socks to wristbands, the small menu
  pictures and the facemask and turtleneck colours) stays out of the recipe. ``apply_to_image`` writes it as the last kit step, after
  the finished 2026 uniforms, so all of our own steps see exactly the pictures they were made for;
* everything else (Team Select cards, portraits, faces, stadiums, text, sound) joins the recipe (``merge``); where both
  change the same thing, only the user's change is in it.

Each kit is written whole and in its old place and size. A muddy twin follows its picture by the chunk's own rule. What was made
for our picture and not for the user's goes back to the game's own: the fabric map under a jersey, sleeve or pair of pants, the
letter widths under a name strip, the distance of a digit, the arm number's place. The players at the bench are drawn again
from the kit's pictures. A picture that does not fit is tried with fewer colours, then left out and named; it never stops a build.

A build without the league artwork writes the whole project first, as it always did. There ``as_built`` remembers the user's pictures, and
the last step puts back only those a later step of ours has painted over; when none was, it writes nothing.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import io
from pathlib import Path
import re
import struct
import zlib

import numpy as np

import nfl_txtr as T
from . import build_steps
from . import nfl2k5_glyph_fixes_2026 as glyphs
from . import nfl2k5_kit_fixes_2026 as kf
from . import nfl2k5_uniform_art_2026 as art

STEP = "own_uniform_pictures"
BODY = {"torso": 1, "pants": 2, "sleeve": 3}
KIT_KINDS = frozenset({*BODY, "live_helmet", "live_number_nameplate", "uniform_equipment_texture", "p8_texture", "unif_color"})
SMALL = {"splayer": 51, "logo": 49, "chiclet": 50, "flipchip": 52}
RELIEF = {1: 45, 2: 47, 3: 46, 4: 48}                          # picture chunk -> its fabric map
COLOURS = (256, 192, 128, 96, 64, 48, 32, 24, 16)              # given up in turn when a kit has no room
UNIF, NAME, NAMES = 0, 44, 43
COLOUR_AT = 0x50                                               # facemask word, then the turtleneck word (nfl2k5_unif_color_writer)
#: What a project edit says besides naming its target.
PAYLOAD = frozenset({"clean_png", "mud_png", "mud_mode", "png", "wav", "recipe", "facemask", "turtleneck"})
SKIPPED = "left out"


def _kit_of(edit, outers=None):
    """(kit selector, chunk, texture name) of an edit that lives in a kit package, else None. ``outers``: outer index -> selector."""
    kind = edit.get("kind")
    if kind == "unif_color":
        return str(edit["selector"]).upper(), UNIF, "colours"
    if kind in BODY or kind in ("live_helmet", "live_number_nameplate"):
        side = str(edit["side"]).upper()[:1]
        kit = f"{edit['asset_code']}{side}{edit['variant']}"
        if kind in BODY: return kit, BODY[kind], kind + "00" if kind != "torso" else "jersey00"
        if kind == "live_helmet": return kit, *art.PARTS["helmet_" + edit["family"]]
        family = str(edit["family"]).replace("_digit", "").replace("_atlas", "")
        return (kit, NAMES, "names") if family == "nameplate" else (kit, *art.PARTS[f"digit_{family}_{int(edit['digit'])}"])
    asset = str(edit.get("asset_id", ""))
    if kind == "uniform_equipment_texture":
        found = re.fullmatch(r"tset:(\d+):(\d+):\d+:(\w+)", asset, re.ASCII); outers = _outers() if outers is None else outers
        return (outers[int(found[1])], int(found[2]), found[3]) if found and int(found[1]) in outers else None
    if kind == "p8_texture":
        found = re.fullmatch(r"p8:(\d+):(\w+)", asset, re.ASCII)
        if not found or found[2] not in SMALL: return None
        outers = _outers() if outers is None else outers
        return (outers[int(found[1])], SMALL[found[2]], found[2]) if int(found[1]) in outers else None
    return None


def _outers():
    from .nfl2k5_uniform_equipment_writer import load_targets
    return {t.outer_index: t.set_selector.upper() for t in load_targets()[0].values()}


def split(document):
    """(the edits of the kit packages, all others) of a project recipe, each in its old order."""
    edits = list(document["edits"]); outers = None
    if any(e.get("kind") in ("uniform_equipment_texture", "p8_texture") for e in edits): outers = _outers()
    own, rest = [], []
    for edit in edits: (own if edit.get("kind") in KIT_KINDS and _kit_of(edit, outers) else rest).append(edit)
    return own, rest


def target_of(edit):
    """What an edit changes, whatever it changes it to."""
    if edit.get("kind") == "live_number_nameplate":
        from tools.nfl_live_numbers_nameplate_targets import normalize_selector
        return ("live_number_nameplate", *normalize_selector(edit["asset_code"], edit["side"], edit["variant"], edit["family"], edit["digit"]))
    return tuple(sorted((k, repr(v)) for k, v in edit.items() if k not in PAYLOAD))


def merge(league, others):
    """(the league recipe with the user's ``others`` in place of ours, how many of ours they replace)."""
    taken = {target_of(e) for e in others}; ours = [e for e in league["edits"] if target_of(e) not in taken]
    return dict(league, edits=[*ours, *others]), len(league["edits"]) - len(ours)


def words(kit, chunk, name=""):
    """'Kansas City Chiefs, home 0: jersey digit 7' for a message."""
    from .nfl2k5_project_check import KIT_PIECES
    piece = "facemask and turtleneck colours" if chunk == UNIF else KIT_PIECES.get(chunk, f"piece {chunk}")
    if chunk in range(4, 11) and name: piece += f" ({name})"
    return f"{_team(kit)} {'home' if kit[2:3] == 'H' else 'away'} uniform {kit[3:]} ({kit}): {piece}"


_TEAMS: dict = {}


def _team(kit):
    if not _TEAMS:
        try:
            from .nfl2k5_uniform_catalog import load_nfl2k5_uniform_catalog as load
            for s in load().uniform_sets: _TEAMS.setdefault(s.asset_code, " / ".join(s.team_names) or f"Team {s.asset_code}")
        except Exception:  # noqa: BLE001 - a message without the club's name is still a message
            _TEAMS.setdefault("", "")
    return _TEAMS.get(kit[:2], f"Team {kit[:2]}")


class Own(dict):
    """What goes on last: {kit: {chunk: {texture name: RGBA or colour words}}}, and ``menu``: {(list, member): the user's finished slot}
    of the Team Select cards and menu logos (``read_menu``). ``built``: None, or what ``as_built`` read: then only what changed since is written."""
    def __init__(self): super().__init__(); self.menu = {}; self.built = None
    def __bool__(self): return bool(len(self) or self.menu)


def _pixels(data):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as image: return np.array(image.convert("RGBA"), np.uint8)


def load(edits, *, packed=False):
    """The kit pictures as ``Own``, with every picture read now, before anything is built. ``packed``: as the bytes of their files, for a
    build that needs few of them (a whole project of pictures takes gigabytes otherwise)."""
    from .nfl2k5_unif_color_writer import parse_color
    kits, outers = Own(), _outers() if any(e["kind"] in ("uniform_equipment_texture", "p8_texture") for e in edits) else {}
    for edit in edits:
        kit, chunk, name = _kit_of(edit, outers)
        if chunk == UNIF: value = [parse_color(edit["facemask"]), parse_color(edit["turtleneck"])]
        else:
            path = Path(edit.get("clean_png") or edit.get("png"))
            try:
                value = path.read_bytes() if packed else _pixels(path.read_bytes())
            except (OSError, ValueError) as exc:
                raise ValueError(f"Your picture for {words(kit, chunk, name)} cannot be read ({exc}). Import it again on the Uniforms page.") from exc
        kits.setdefault(kit, {}).setdefault(chunk, {})[name] = value
    return kits


# The four lists of menu pictures with one fixed slot per team and style, by the CRC names of their record and file (historic_styles.AGGREGATES).
MENU = {"logos": (0x89ACDBBE, 0x823E3053), "logos128": (0x3E59669F, 0x35CB8D72), "mini": (0x436A7B61, 0x48F8908C), "flipchip": (0xFE99F1DC, 0xF50B1A31)}
MENU_OUTERS = {"3102": "logos", "3103": "mini", "3096": "flipchip"}


def _menu_place(edit):
    """(list, member) of a Team Select card or menu logo; None for every other edit."""
    if edit.get("kind") == "team_select":
        return "logos128" if int(edit["resolution"]) == 128 else "logos", f"{edit['family']}_{str(edit['side']).lower()[0]}{edit['asset_code']}_{int(edit['style'])}"
    _, _, place = str(edit.get("asset_id", "")).partition("p8:"); outer, _, member = place.partition(":")
    return (MENU_OUTERS[outer], member) if edit.get("kind") == "p8_texture" and outer in MENU_OUTERS else None


def is_menu_picture(edit):
    return _menu_place(edit) is not None


def menu_words(member):
    """'Jacksonville Jaguars home helmet card, style 0' for a message."""
    found = re.fullmatch(r"(helm|unif|mini)_([ha])(\d\d)_(\d+)", member, re.ASCII)
    if found: return f"{_team(found[3])} {'home' if found[2] == 'h' else 'away'} {dict(helm='helmet card', unif='uniform card', mini='small helmet')[found[1]]}, style {found[4]}"
    found = re.search(r"\d\d", member); return f"{_team(found[0])} menu logo ({member})" if found else f"menu picture {member}"


def _menu_slot(disc, by, name, member):
    """(entry, place in it, size) of one slot; None when this disc has none. Found by name: another step may have made the list longer."""
    from . import nfl2k5_historic_styles as hs
    record, cdf = (by.get(n) for n in MENU[name])
    if record is None or cdf is None: return None
    _count, size, hashes = hs.parse_record(disc.read_entry_range(record, 0, record.size)); want = hs.member_hash(member)
    return (cdf, hashes.index(want) * size, size) if want in hashes else None


def read_menu(image, edits):
    """{(list, member): slot} of the user's menu pictures, read right after the project was written: a slot is not compressed and has one
    size, so putting it back later gives exactly this picture."""
    from . import nfl2k5_music_archive as A
    places, out = [p for p in map(_menu_place, edits) if p], {}
    if places:
        with A.Disc(str(Path(image).resolve()), descriptors=()) as disc:
            by = _entries(disc)
            for name, member in places:
                found = _menu_slot(disc, by, name, member)
                if found: out[name, member] = disc.read_entry_range(*found)
    return out


def _write_menu(image, menu):
    """Put back every slot a later step went over. (those put back, those without a place)"""
    from . import nfl2k5_music_archive as A
    back, gone, todo = [], [], []
    with A.Disc(image, descriptors=()) as disc:
        by = _entries(disc)
        for (name, member), slot in sorted(menu.items()):
            found = _menu_slot(disc, by, name, member)
            if not found or found[2] != len(slot): gone.append(menu_words(member)); continue
            old = disc.read_entry_range(*found)
            if old != slot: todo.append((_part(art._spans(disc, found[0]), found[1], found[2]), old, slot)); back.append(menu_words(member))
    for spans, old, slot in todo: art._write_spans(image, spans, hashlib.sha256(old).hexdigest(), slot)
    return back, gone


def _part(spans, start, size):
    """The spans of ``size`` bytes from ``start`` of an archive entry whose own spans are ``spans``."""
    return [(at + max(lo, start) - lo, max(lo, start) - start, min(hi, start + size) - start) for at, lo, hi in spans if max(lo, start) < min(hi, start + size)]


def _reduced(rgba, colours):
    """The picture with at most ``colours`` colours; as it is when it has no more."""
    if len(np.unique(rgba.reshape(-1, 4), axis=0)) <= colours: return rgba
    import nfl_tset_png_import as P
    h, w = rgba.shape[:2]; palette, planes, _ = P.quantize_levels([P.MipLevel(0, w, h, np.ascontiguousarray(rgba).tobytes())], colours)
    return np.array(palette, np.uint8)[np.frombuffer(planes[0], np.uint8)].reshape(h, w, 4)


def _bled(rgba):
    """Clear texels take the colour of the nearest drawn one, so a digit's smaller levels get no dark rim. Nothing visible changes."""
    out = rgba.copy(); known = out[..., 3] > 0
    if not known.any(): return out
    for _ in range(max(out.shape[:2])):
        if known.all(): break
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            near, colour = np.roll(known, step, axis), np.roll(out, step, axis)
            edge = [slice(None)] * 2; edge[axis] = 0 if step == 1 else -1; near[tuple(edge)] = False
            take = near & ~known; out[take, :3] = colour[take, :3]; known |= take
    return out


def _digit(rgba, colours):
    """A digit picture ready for its chunk: the clear texels keep the colour beside them, in at most 16 of its ``colours``, and stay clear."""
    out = _bled(rgba); clear = out[..., 3] == 0
    if len(np.unique(out.reshape(-1, 4), axis=0)) <= colours: return out
    if clear.any(): out[clear] = _reduced(out[clear][None], 16)[0] & np.array([255, 255, 255, 0], np.uint8)
    if not clear.all(): out[~clear] = _reduced(out[~clear][None], max(colours - 16, 8))[0]
    return out


def _chunk(span, index, pictures, colours):
    """(decoded, info, chunk) of one chunk with the user's pictures, at the user's own size."""
    chunk = T.parse_chunks(span)[0]; decoded, _ = T.decode_chunk(span, chunk); new = {}
    if index == NAMES:
        for fewer in (c for c in COLOURS if c <= colours):      # its smaller levels share the palette, so the strip may need fewer than the kit
            try: return art.names_decoded(span, _reduced(pictures["names"], fewer))
            except StopIteration: continue
        raise ValueError("the name letters have too many colours")
    for name, rgba in pictures.items():
        if index in art.OPAQUE: rgba = np.dstack([rgba[..., :3], np.full(rgba.shape[:2], 255, np.uint8)])
        new[name] = _digit(rgba, colours) if index in art.DIGITS else _reduced(rgba, colours)
    if index in (3, *art.DIGITS):                                  # our own may be larger or smaller than the game's
        (name, rgba), = new.items() if len(new) == 1 else ((None, None),); now = art.picture(decoded, chunk, name)
        if rgba.shape != now.shape:
            if index == 3: return art.build_tset(span, rgba[..., :3], next(t for t in art.textures(decoded, chunk) if t["name"] == name)["mips"] - (now.shape[0] // rgba.shape[0] >> 1))
            made = art.build_digit(span, rgba); return art.clear_digit_border(made[0], made[2]) or made[0], *made[1:]
    muddy = {n: new.pop(n) for n in list(new) if n.endswith("_mud") and n[:-4] in new}
    made = list(art.replace(span, new)[:3])
    if muddy: made = list(art.replace(art.encode(*made), muddy)[:3])   # his own muddy picture goes over the one made from his clean one
    if index in art.DIGITS: made[0] = art.clear_digit_border(made[0], made[2]) or made[0]
    return tuple(made)


def _span(package, chunks, index):
    return package[chunks[index].offset:chunks[index].end_offset]


def _game_parts(package, game, pictures):
    """The package with the game's own fabric maps, letter widths and arm number place where the user's pictures need them."""
    if game is None: return package
    cs, gs = T.parse_chunks(package), T.parse_chunks(game); out = bytearray(package)
    for index, bump in RELIEF.items():
        if index in pictures and (index != 4 or "socks00" in pictures[4]) and bump < min(len(cs), len(gs)):
            a, b = cs[bump], gs[bump]
            if a.kind == b.kind and a.end_offset - a.offset == b.end_offset - b.offset: out[a.offset:a.end_offset] = game[b.offset:b.end_offset]
    if NAMES in pictures:
        now, want = _span(bytes(out), cs, NAME), [int(w) for _, w in glyphs.name_widths(_span(game, gs, NAME))]
        if [int(w) for _, w in glyphs.name_widths(now)] != want: out[cs[NAME].offset:cs[NAME].end_offset] = glyphs.compile_name_widths(now, want)[0]
    if {1, 3} & set(pictures): out[art.PLACE_AT:art.PLACE_AT + 4] = game[art.PLACE_AT:art.PLACE_AT + 4]
    return bytes(out)


def _sizes(package, chunks, changed, sizes):
    """{chunk: encoded bytes, quickly packed} of what moves when ``changed`` is written: the jersey and pants always do."""
    for i in {1, 2, *changed}:
        if i not in sizes:
            made = changed.get(i) or (*T.decode_chunk(package, chunks[i])[:2], chunks[i]); raw = art.encode(*made); sizes[i] = len(raw), art.width(raw)
    return sizes


def _plain(index, pictures, exc):
    """Why a picture could not be made, in words a player can act on; the exact reason stands behind it."""
    if index in art.DIGITS and all((a[..., 3] > 0).all() for a in pictures.values()): return "a number needs a clear background, and this picture has none"
    if index == NAMES: return "the letters have too many colours"
    return f"it cannot be stored in the game's format ({exc})"


def _fitted(package, pictures, left):
    """(package with the pictures, {chunk: (decoded, info, chunk)}, {chunk: colours}). What fits where it lies is changed there. For the
    rest the biggest picture gives up colours first, until the kit has room; one that is too big with the fewest is dropped into ``left``."""
    cs = T.parse_chunks(package); todo = {i: v for i, v in pictures.items() if i not in (UNIF, SMALL["splayer"])}
    step, made, own = dict.fromkeys(todo, 0), {}, {}
    def make(i):
        made[i] = _chunk(_span(package, cs, i), i, todo[i], COLOURS[step[i]])
        if i in art.JERSEY_DIGITS and art.shift_of(made[i][0], made[i][2]) != (0, 0): made[i] = (art.with_shift(made[i][0], made[i][2], (0, 0)), *made[i][1:])
        raw = art.encode(*made[i]); own[i] = len(raw), art.width(raw)
    def drop(i, why):
        left.extend((i, name, why) for name in todo.pop(i)); made.pop(i, None); pictures.pop(i)
    def tried(i):                                                # one picture that cannot be made never takes the others with it
        try: make(i)
        except (ValueError, T.TxtrError) as exc: drop(i, _plain(i, todo[i], exc))
    for i in sorted(todo): tried(i)
    kept = {}                                                    # the sizes of chunks nobody changed
    while todo:
        out = bytearray(package); moving = {}
        for i in sorted(todo):
            room = cs[i].end_offset - cs[i].offset
            if i not in (1, 2) and own[i][0] <= room: out[cs[i].offset:cs[i].end_offset] = art.encode(*made[i], room - 32, bits=own[i][1])
            else: moving[i] = made[i]
        if not moving: return bytes(out), made, {i: COLOURS[step[i]] for i in todo}
        now = bytes(out); last = max(3, *moving); end = cs[last].end_offset
        kept = _sizes(package, cs, {}, kept); size = {i: own[i][0] if i in moving else kept[i][0] if i in (1, 2) else cs[i].end_offset - cs[i].offset for i in range(1, last + 1)}
        short = sum(size.values()) - (end - cs[1].offset)
        if short <= sum(size.values()) // 25:                    # the slow packing saves a few percent at the most
            widths = {str(i): own[i][1] if i in moving else kept[i][1] for i in {1, 2, *moving}}
            try: return art.rebuild_chunks(now, moving, widths)[0], made, {i: COLOURS[step[i]] for i in todo}
            except ValueError: pass
        big = [i for i in moving if step[i] + 1 < len(COLOURS)]
        if big: i = max(big, key=lambda i: own[i][0]); step[i] += 1; tried(i); continue
        drop(max(moving, key=lambda i: own[i][0]), "there is no room for it in this uniform's file, even with 16 colours")
    return package, {}, {}


def rebuild(kit, package, pictures, game=None):
    """(the kit package with the user's pictures, note). ``game``: the same kit on the user's original disc."""
    pictures = {i: dict(v) for i, v in pictures.items()}; left, cs = [], T.parse_chunks(package)
    kf.require([c.kind for c in cs[:5]] == ["Unif"] + ["TSET"] * 4, f"{kit}: not a kit package")
    for index in sorted(set(pictures) - {UNIF}):                # a picture of another size or for a place this kit does not have
        for name, rgba in list(pictures[index].items()):
            why = None
            if index >= len(cs) or cs[index].kind not in ("TSET", "TXTR"): why = "this uniform has no such picture"
            else:
                try: now = art.picture(T.decode_chunk(package, cs[index])[0], cs[index], name).shape
                except ValueError: now = None; why = "this uniform has no such picture"
                if now and now != rgba.shape and not (index in (3, *art.DIGITS) and rgba.shape[0] == rgba.shape[1] in (32, 64, 128, 256)):
                    why = f"it is {rgba.shape[1]}x{rgba.shape[0]}, the game's is {now[1]}x{now[0]}"
            if why: left.append((index, name, why)); del pictures[index][name]
        if not pictures[index]: del pictures[index]
    base = _game_parts(package, game, pictures) if pictures else package
    before = len(left); new, made, colours = _fitted(base, pictures, left)
    if not pictures: return package, dict(written=[], left_out=left)
    if set(pictures) != set(made) | {UNIF, SMALL["splayer"]} & set(pictures): raise ValueError(f"{kit}: a picture was lost on the way")
    base = _game_parts(package, game, pictures)                  # again: only for the pictures that stayed
    if len(left) > before: new, made, colours = _fitted(base, pictures, left)
    for i, (a, b) in enumerate(zip(cs, T.parse_chunks(new))):    # read back: the user's chunks as made, every other one as it was
        if new[b.offset:b.end_offset] == base[a.offset:a.end_offset]: continue
        kf.require(T.decode_chunk(new, b)[0] == (made[i][0] if i in made else T.decode_chunk(base, a)[0]), f"chunk {i}: read back differs")
    if UNIF in pictures: at = cs[UNIF].offset + COLOUR_AT; new = new[:at] + struct.pack("<2I", *pictures[UNIF]["colours"]) + new[at + 8:]
    splayer = pictures.get(SMALL["splayer"])
    note = dict(written=sorted((i, n) for i, v in pictures.items() for n in v), left_out=left)
    try:
        if splayer:
            c = T.parse_chunks(new)[SMALL["splayer"]]; new = new[:c.offset] + kf._sideline_compile(new[c.offset:c.end_offset], _reduced(splayer["splayer"], 256))[0] + new[c.end_offset:]
        elif {1, 2, 3, 4} & set(pictures): new = art.rebuild_far(new, art.far_sources(new))[0]
    except (ValueError, T.TxtrError) as exc:
        if splayer: note["written"].remove((SMALL["splayer"], "splayer")); note["left_out"].append((SMALL["splayer"], "splayer", f"it has no room in its place ({exc})"))
        else: note["bench_kept"] = str(exc)                      # a few old uniforms keep it in another format
    kf.require(len(new) == len(package), f"{kit}: the uniform's file changed its size")
    note["fewer_colours"] = [(i, n, c) for i, c in sorted(colours.items()) if c < 256 for n, a in sorted(pictures[i].items()) if len(np.unique(a.reshape(-1, 4), axis=0)) > c]
    note["pictures"] = shas(new, note["written"]); return new, note


def shas(package, places):
    """{"chunk name": checksum} of the pictures and colours a kit package holds at ``places``."""
    cs = T.parse_chunks(package); out = {}
    for index, name in places:
        if index == UNIF: at = cs[UNIF].offset + COLOUR_AT; got = hashlib.sha256(package[at:at + 8]).hexdigest()
        elif index == NAMES: got = art.sha_rgba(glyphs.names_level0(_span(package, cs, index)))
        else: got = art.sha_rgba(art.picture(T.decode_chunk(package, cs[index])[0], cs[index], name))
        out[f"{index} {name}"] = got
    return out


def _now(package, places):
    """``shas`` one by one: a picture that is not there any more is None."""
    out = {}
    for index, name in places:
        try: out.update(shas(package, [(index, name)]))
        except (ValueError, IndexError, T.TxtrError): out[f"{index} {name}"] = None
    return out


def as_built(image, kits):
    """{kit: {"chunk name": checksum}} of the user's pictures as the project build has just written them."""
    from . import nfl2k5_music_archive as A
    out = {}
    if len(kits):
        with A.Disc(str(Path(image).resolve()), descriptors=()) as disc:
            by = _entries(disc)
            for kit in sorted(kits):
                entry = _entry(by, kit)
                if entry is not None: out[kit] = _now(disc.read_entry_range(entry, 0, entry.size), [(i, n) for i, v in kits[kit].items() for n in v])
    return out


def _entries(disc):
    return {e.name_id: e for e in disc.archive_entries}


def _entry(by, kit):
    return by.get(zlib.crc32((kit + ".IFF").encode("utf-16le")) & 0xFFFFFFFF)


def apply_to_image(image, kits, original=None, progress=lambda *a: None):
    """Write the user's kit pictures (``load``) into a disc image, in place. ``original``: the user's own disc, for what goes back to the game's."""
    from . import nfl2k5_music_archive as A
    image = str(Path(image).resolve()); rows, places, games, built = {}, {}, {}, getattr(kits, "built", None)
    with A.Disc(image, descriptors=()) as disc:
        by = _entries(disc)
        for kit in sorted(kits):
            entry = _entry(by, kit)
            if entry is not None: places[kit] = art._spans(disc, entry)
    if original is not None:
        with A.Disc(str(Path(original).resolve()), descriptors=()) as disc:
            by = _entries(disc)
            for kit in places:
                entry = _entry(by, kit)
                if entry is not None: games[kit] = disc.read_entry_range(entry, 0, entry.size)
    for n, kit in enumerate(sorted(kits), 1):
        progress(f"Your own uniform pictures: {kit}", n, len(kits))
        everything = [(i, name) for i, v in kits[kit].items() for name in v]
        with build_steps.resource(kit + ".IFF"):
            if kit not in places: rows[kit] = dict(written=[], left_out=[(i, name, "this uniform is not on the disc") for i, name in everything]); continue
            old = art._read_spans(image, places[kit]); wanted, kept = kits[kit], {}
            if built is not None:                               # the project wrote them: only what a later step of ours changed is written again
                then, now = built.get(kit, {}), _now(old, everything); kept = {k: s for k, s in now.items() if s is not None and s == then.get(k)}
                wanted = {i: left for i, v in wanted.items() if (left := {n: _pixels(a) if isinstance(a, bytes) else a for n, a in v.items() if f"{i} {n}" not in kept})}
                if not wanted: rows[kit] = dict(written=[], left_out=[], kept=kept); continue
                everything = [(i, name) for i, v in wanted.items() for name in v]
            try: new, rows[kit] = rebuild(kit, old, wanted, games.get(kit))
            except (ValueError, T.TxtrError) as exc: new, rows[kit] = old, dict(written=[], left_out=[(i, name, str(exc)) for i, name in everything])
            if built is not None: rows[kit]["kept"] = kept
            if new != old: art._write_spans(image, places[kit], hashlib.sha256(old).hexdigest(), new)
    out = result(rows, sum(len(v) for k in kits.values() for v in k.values()), again=built is not None); menu = getattr(kits, "menu", {})
    if menu:
        back, gone = _write_menu(image, menu)
        out["menu"] = dict(total=len(menu), put_back=back, left_out=gone, slots=[dict(list=n, member=m, sha256=hashlib.sha256(v).hexdigest()) for (n, m), v in sorted(menu.items())])
        if gone: out["state"] = "partial"; out["user_notes"].append("Your own menu pictures without a place on this disc: " + ", ".join(gone) + ".")
    return out


def result(rows, total, again=False):
    written = sum(len(r["written"]) for r in rows.values())
    left = [dict(kit=k, chunk=i, picture=name, why=why, words=words(k, i, name)) for k, r in rows.items() for i, name, why in r["left_out"]]
    fewer = [f"{words(k, i, name)} ({colours})" for k, r in rows.items() for i, name, colours in r.get("fewer_colours", ())]
    out = dict(state="applied" if not left else "partial", total=total, written=written, left_out=left, fewer_colours=fewer, kits=rows, user_notes=[])
    if written and again: out["user_notes"].append(f"Your own uniform pictures: {written} of {total} had been changed by a later step and {'are' if written != 1 else 'is'} as you made {'them' if written != 1 else 'it'} again.")
    elif written: out["user_notes"].append(f"Your own uniform pictures: {written} of {total} are on top of the SOFTDRINK art.")
    if left: out["user_notes"].append("Left out of your own uniform pictures: " + "; ".join(f"{r['words']}, because {r['why']}" for r in left) + ".")
    bench = [f"{_team(k)} {'home' if k[2:3] == 'H' else 'away'} uniform {k[3:]}" for k, r in rows.items() if r.get("bench_kept")]
    if bench: out["user_notes"].append("The small picture of the players at the bench stays as it was for: " + ", ".join(bench) + ".")
    if fewer: out["user_notes"].append("Saved with fewer colours so that they fit: " + "; ".join(fewer) + ".")
    return out


def check_image(image, receipt):
    """Notes about pictures ``apply_to_image`` wrote that a finished disc does not hold any more; [] when all are there."""
    from . import nfl2k5_music_archive as A
    lost = []
    with A.Disc(str(Path(image).resolve()), descriptors=()) as disc:
        by = _entries(disc)
        for kit, row in receipt["kits"].items():
            want = {**row.get("kept", {}), **row.get("pictures", {})}; places = [(int(i), name) for i, _, name in (k.partition(" ") for k in want)]
            if not places: continue
            entry = _entry(by, kit); now = _now(disc.read_entry_range(entry, 0, entry.size), places) if entry is not None else {}
            lost += [words(kit, i, name) for i, name in places if now.get(f"{i} {name}") != want[f"{i} {name}"]]
        for row in receipt.get("menu", {}).get("slots", ()):
            found = _menu_slot(disc, by, row["list"], row["member"])
            if found and hashlib.sha256(disc.read_entry_range(*found)).hexdigest() != row["sha256"]: lost.append(menu_words(row["member"]))
    return lost


def hidden_faces(edits, bank):
    """The players of ``edits``' face pictures who wear a new 3D head of the folder ``bank``: their picture is on the disc but not shown."""
    own = {int(e["face_id"]) for e in edits if e.get("kind") == "live_face" and str(e.get("face_id", "")).isdigit()}
    if not own or not bank: return []
    from . import nfl2k5_player_heads as heads
    try: return sorted({p["name"] for p in heads.players(Path(bank)) if int(p["photo"]) in own})
    except (OSError, ValueError, KeyError): return []


def faces_words(names):
    """The sentence about ``hidden_faces``; "" when there are none."""
    if not names: return ""
    one = len(names) == 1
    return (f"Your own face picture{'' if one else 's'} of {', '.join(names[:6])}{f' and {len(names) - 6} more' if len(names) > 6 else ''} will not be seen in the game: "
            f"{'this player wears' if one else 'these players wear'} one of our new 3D heads.")


def counts(edits):
    """How many of a project's edits go on top as kit pictures, and whether a helmet or card is among them (for the Build page)."""
    own, rest = split(dict(edits=edits)); kinds = Counter(e["kind"] for e in own)
    helmets = [e for e in own if e["kind"] == "live_helmet"]
    cards = {(e["asset_code"], str(e["side"]).upper()[:1], int(e["style"])) for e in rest if e["kind"] == "team_select" and e.get("family") == "helm"}
    shown = {(e["asset_code"], str(e["side"]).upper()[:1], int(e["variant"])) for e in helmets}
    families = {}
    for e in helmets: families.setdefault((e["asset_code"], e["side"], e["variant"]), set()).add(e["family"])
    return dict(own=len(own), others=len(rest), kinds=dict(kinds), helmets_without_card=len(shown - cards),
                helmets_only_a=sum(f == {"helmet00"} for f in families.values()))
