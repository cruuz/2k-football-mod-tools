"""The mark of its own time for seven teams of earlier years (beta 82).

The original disc gives some uniforms of earlier years a mark the club did not have yet: the eagle's head of 1996 for the
Eagles of 1980, the tiger of 1997 for the Bengals of 1981 and 1988, today's bear and lion, the GIANTS word of 1976 for 1956,
the elf for the Browns of 1986, and the Broncos' D in red instead of orange. The years come from sportslogos.net
(tools/old_team_marks/sources.json); the other historic teams were compared with it too and keep their mark.

Two of them are on the disc already, on another uniform of the club; the others are the published files, made by
tools/old_team_marks/make.py. A mark stands in three places, each a picture of its own and of unchanged size:

* ``logos.cdf`` ``logo_<club>_<uniform>`` 256 x 256: Team Select, Coach Matchup, the ratings card while loading
* ``mini.cdf`` ``logo_s<club>_<uniform>`` 64 x 64
* the uniform's own file, chunk 49 ``logo`` 128 x 128: board before the game, scorebar, call screen, pop-ups

Only the pictures of the original disc are replaced (by SHA-256), so a user's own ones stay. Runs behind the finished uniforms.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from . import nfl2k5_historic_styles as hs
from . import nfl2k5_jaguars_logo_2026 as jax
from . import nfl2k5_menu_helmet_w2026 as slots

SCHEMA = "nfl2k5_old_team_marks/v1"
DATA = Path(__file__).resolve().parents[2] / "data" / "nfl2k5_old_team_marks"
KIT_CHUNK = 49
#: (club, uniform) -> a file of DATA, or the uniform of the same club that has the right mark
MARKS: dict[tuple[str, int], str | int] = {
    ("21", 5): 8,                       # Eagles 1979-1980: the eagle of 1948 to 1988
    ("30", 5): 1,                       # Browns 1986: the helmet
    ("06", 1): "bengals_1981",
    ("18", 6): "giants_1956",
    ("05", 1): "bears_1955",            # 1974-1982, the Bears of 1985
    ("05", 2): "bears_1955",            # 1962-1973, the Bears of 1963
    ("09", 6): "lions_1948",
    ("08", 1): "broncos_1970",          # 1985-1996
    ("08", 2): "broncos_1970",          # 1969-1973
    ("08", 8): "broncos_1970",          # 1986-1994, orange at home and on the road, with 25 more NFL Moments
}
#: SHA-256 of the RGBA of the pictures that are replaced: (club, uniform) -> (logos, mini, kit)
KNOWN: dict[tuple[str, int], tuple[str, str, str]] = {
    ("21", 5): ("d51bc1dc92118955966d7b747cf44af47451277954b0f452ab293a0d911cdccd",
                "4cdb110a6e586c7de28cee3b1a972dbe2573b1a3b89c8321dcb17638700b3e92",
                "778fd9c9bfacb7aa47312a7da0dbcc7b9d4980ecdb67b5509215774af9ec1dcc"),
    ("30", 5): ("17544a066e737736606a49ba3e3c99c14f3fa4a89179bc7777b96a83093188f9",
                "74233a88933d71cc27b45acbe5e9e8c6ac58882501482c272c72cb6a5164907b",
                "4ad3141018adca966cc3cc701f2d3ac8fda90a2ee9c2629a6b07303d649cb544"),
    ("06", 1): ("6b484242d548d42911c59806e77c68d266eb022b59c5514f6302c5f42951e9bd",
                "cef137608467ef8e055d484d955a7b11db3977519c98d44bb02d98aacb750c4e",
                "af8d9560c8bbab1a78c335cc109ae3875b1fdbbfd747225144bba2c5ba72950c"),
    ("18", 6): ("d3a6218961224b5f3f82169eb50f05d52c2b325fd5cdf71c2d16abab3248b8d2",
                "19c50711ad5b85a89778429e87536ac26f1c52c1e94cbc64d7ea2fdd49f9e9ad",
                "e81e791584053f97fca74bd62701e9e04c3123277d10f1d3c596a63a40eeae1d"),
    ("05", 1): ("c2f6cdcbfc38d768c904bb3c843862f038512713badf842645912f4e0591ef78",
                "4ec213e437f834ab285c691244dfd1ff8cc952e6e942ca7a81de181a866bf035",
                "5387ebace50cfaa383c45a3ff805a19e637489b3f45ff9de4b1768661b163e3e"),
    ("05", 2): ("c2f6cdcbfc38d768c904bb3c843862f038512713badf842645912f4e0591ef78",
                "4ec213e437f834ab285c691244dfd1ff8cc952e6e942ca7a81de181a866bf035",
                "5387ebace50cfaa383c45a3ff805a19e637489b3f45ff9de4b1768661b163e3e"),
    ("09", 6): ("029af981d8ccc2c87b770513953ad2ffdb623edc949e808166c5dad28abcc04f",
                "9ddc4c3bf493d886d5915f708fb6b5cd02616f85254164a6d773ca3eac23fa4f",
                "326859e59e8328292d0e24ea691680a1a09058e0897404a522d27e3a392276a8"),
    ("08", 1): ("54bfc3cb840c5103b3e2b3d650e00ac381cd3631ac510b69e03461b787f491ea",
                "9a2332974926551956e45df3c3fa480c1eec777b04f055e598da0f869097b68f",
                "06f379dc5dcd94d492185345d60265a084509ce88acb373cf74e96d893477b6d"),
    ("08", 2): ("54bfc3cb840c5103b3e2b3d650e00ac381cd3631ac510b69e03461b787f491ea",
                "9a2332974926551956e45df3c3fa480c1eec777b04f055e598da0f869097b68f",
                "06f379dc5dcd94d492185345d60265a084509ce88acb373cf74e96d893477b6d"),
    ("08", 8): ("54bfc3cb840c5103b3e2b3d650e00ac381cd3631ac510b69e03461b787f491ea",
                "9a2332974926551956e45df3c3fa480c1eec777b04f055e598da0f869097b68f",
                "06f379dc5dcd94d492185345d60265a084509ce88acb373cf74e96d893477b6d"),
}


def sha(picture: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(picture).tobytes()).hexdigest()


def slot_picture(span: bytes) -> np.ndarray:
    indices, palette, _base = slots.read_slot(span)
    return palette[indices].astype(np.uint8)


def kit_picture(span: bytes) -> np.ndarray:
    tx, _fill, _palette = jax._tools()
    chunk = tx.parse_chunks(span)[0]
    decoded, _ = tx.decode_chunk(span, chunk)
    texture = tx.parse_texture(decoded, chunk)
    hs.require(texture.name == "logo", f"chunk {KIT_CHUNK} is {texture.name}, not the mark")
    return np.frombuffer(tx.texture_to_rgba(decoded, chunk, texture), np.uint8).reshape(texture.height, texture.width, 4)


def _fewer(picture: np.ndarray, colours: int) -> np.ndarray:
    """The picture in ``colours`` colours. Each different colour counts by the root of its frequency, so a small red or blue part
    keeps its own; starts at the colours that lie farthest apart and settles in a few rounds, the same on every computer."""
    a = picture.astype(np.float64)
    a[a[..., 3] < 12] = 0
    a[..., :3] *= a[..., 3:] / 255
    seen, back, count = np.unique(np.round(a).astype(np.int64).reshape(-1, 4), axis=0, return_inverse=True, return_counts=True)
    weight, back = np.sqrt(count)[:, None], back.reshape(-1)
    chosen = [int(count.argmax())]
    far = ((seen - seen[chosen[0]]) ** 2).sum(1)
    while len(chosen) < min(colours, len(seen)):
        chosen.append(int(far.argmax()))
        far = np.minimum(far, ((seen - seen[chosen[-1]]) ** 2).sum(1))
    centre = seen[chosen].astype(np.float64)
    for _ in range(12):
        near = ((seen[:, None] - centre) ** 2).sum(2).argmin(1)
        for i in range(len(centre)):
            mine = near == i
            if mine.any():
                centre[i] = (seen[mine] * weight[mine]).sum(0) / weight[mine].sum()
    near = ((seen[:, None] - centre) ** 2).sum(2).argmin(1)
    centre[near[seen.sum(1) == 0]] = 0                          # the ground around the mark stays clear
    centre[centre[:, 3] > 249, 3] = 255
    centre[:, :3] *= 255 / np.maximum(centre[:, 3:], 1)
    return (centre.clip(0, 255) + 0.5).astype(np.uint8)[near[back]].reshape(picture.shape)


def kit_span(before: bytes, picture: np.ndarray) -> bytes:
    """The mark packed into the space the old one had; a picture that does not fit gets fewer colours."""
    for colours in (256, 96, 64, 48, 40, 32, 28, 24, 20, 16, 12):
        try:
            return jax.update_compressed_txtr(before, picture if colours == 256 else _fewer(picture, colours), max_colors=256)
        except ValueError:
            continue
    raise ValueError("the mark does not fit in the uniform's file")


def drawing(name: str, size: int) -> np.ndarray:
    """The file at ``size``: colours weighed with their opacity, so no dark or light seam appears at the edge."""
    from PIL import Image
    with Image.open(DATA / f"{name}.png") as opened:
        a = np.asarray(opened.convert("RGBA")).astype(np.float32) / 255
    if a.shape[0] != size:
        a[..., :3] *= a[..., 3:]
        a = np.dstack([np.asarray(Image.fromarray(a[..., i]).resize((size, size), Image.LANCZOS)) for i in range(4)])
        a[..., :3] /= np.maximum(a[..., 3:], 1e-4)
    return (a.clip(0, 1) * 255 + 0.5).astype(np.uint8)


def _kit(archive, entries, club, side, style):
    """(offset on the disc, bytes) of the mark in a uniform's file, None when the disc has no such uniform."""
    entry = entries.get(hs.name_id(f"{club}{side}{style}.IFF"))
    if entry is None:
        return None
    tx, _fill, _palette = jax._tools()
    raw = archive.read(entry.virtual_offset, entry.size)
    chunk = tx.parse_chunks(raw, allow_trailing=True)[KIT_CHUNK]
    return entry.virtual_offset + chunk.offset, raw[chunk.offset:chunk.end_offset]


def _card(archive, aggregate, member):
    try:
        return jax._locate_agg(archive, aggregate, member)[:2]
    except (ValueError, KeyError, hs.HistoricStylesError):
        return None


def plan(archive) -> tuple[list[tuple[int, bytes, bytes, str]], list[str], list[str]]:
    """([(offset, before, after, label)], places that have it already, places with other art, left alone)."""
    entries = {e.name_id: e for e in archive.entries}
    rows, done, kept = [], [], []
    for (club, style), source in MARKS.items():
        places = [("logos", 0, lambda s: _card(archive, "logos", f"logo_{club}_{s}"), slot_picture),
                  ("mini", 1, lambda s: _card(archive, "mini", f"logo_s{club}_{s}"), slot_picture)]
        places += [(f"{club}{side}{style}", 2, lambda s, side=side: _kit(archive, entries, club, side, s), kit_picture) for side in "HA"]
        for where, column, find, read in places:
            found = find(style)
            if found is None:
                continue
            at, before = found
            old, label = read(before), f"{where} mark of {club} uniform {style}"
            if isinstance(source, int):
                other = find(source)
                if other is None:
                    continue
                new = read(other[1])
            else:
                new = drawing(source, old.shape[0])
            after = slots.requantise(before, new.astype("int64"), slots.read_slot(before)[2]) if column < 2 else kit_span(before, new)
            if after == before or sha(read(after)) == sha(old):
                done.append(label)
            elif sha(old) != KNOWN[club, style][column]:
                kept.append(label)
            else:
                rows.append((at, before, after, label))
    return rows, done, kept


def apply_to_image(image: Path | str) -> dict:
    """Writes the marks; every place is read back, and a fault puts all of them back."""
    from tools.nfl2k5_playbook_position_recode import OuterImage
    try:
        opened = OuterImage(Path(image), writable=True)
        archive = opened.__enter__()
    except (ValueError, OSError):
        return dict(schema=SCHEMA, state="other_image", written=[], kept_art=[])
    written = []
    try:
        rows, done, kept = plan(archive)
        try:
            for at, before, after, label in rows:
                hs.require(len(after) == len(before) and archive.read(at, len(before)) == before, f"{label}: changed after preflight")
                written.append((at, before))
                hs.require(archive.write(at, after) == len(after) and archive.read(at, len(after)) == after, f"{label}: read-back differs")
        except BaseException:
            for at, before in reversed(written):
                archive.write(at, before)
            raise
    finally:
        opened.__exit__(None, None, None)
    return dict(schema=SCHEMA, state="applied", written=[row[3] for row in rows], already=done, kept_art=kept)


__all__ = ["KNOWN", "MARKS", "SCHEMA", "apply_to_image", "drawing", "plan"]
