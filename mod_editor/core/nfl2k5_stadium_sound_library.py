"""The shipped stadium sounds and the disc step (beta 81; the runtime is nfl2k5_stadium_sound). EXPERIMENTAL.

``data/nfl2k5_stadium_sound/clips.json`` lists every clip: club, moment, what it is, kind, source, date, length, SHA-256,
and where it lies in its club's file (``club_NN.xadpcm``: mono 22,050 Hz Xbox ADPCM, clips back to back). Real recordings
only, a few seconds each. Song openings are a group of their own (``kind`` "song opening") with one switch; that group,
or a single clip (``"off": true``), can be left out without touching anything else.

The disc step appends one new file per club with sounds and never changes an existing one.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Mapping

from . import nfl2k5_stadium_sound as sound

DATA = Path(__file__).resolve().parents[2] / "data" / "nfl2k5_stadium_sound"
SCHEMA = "nfl2k5_stadium_sound/v1"
SONG = "song opening"
KINDS = ("sound effect", "crowd", "chant", SONG)
FIELDS = ("id", "row", "club", "moment", "what", "kind", "source", "date", "seconds", "start", "blocks", "sha256")
BUILD_CAPTION = "Real stadium sounds (experimental)"
HELP_TEXT = ("Each club's own stadium sounds at the right moment: third down with the visitors on offense, touchdowns, "
             "sacks, turnovers and more. Short real recordings: sound effects, crowds, chants and song openings. A moment "
             "without a clip keeps the game's own music. Your own stadium music always comes first: while it is on, "
             "these sounds stay silent. When a club's touchdown clip plays, the stadium announcer's line is skipped. The "
             "Super Bowl and the Pro Bowl use neutral sounds. Off leaves the game exactly as it was. "
             "Needs a full disc and the 128 MB memory option.")
SONGS_CAPTION = "Stadium sounds: song openings"
SONGS_HELP_TEXT = ("A few seconds of the songs clubs really play. Turn this off to keep the sound effects, crowds and "
                   "chants without any song. Needs Real stadium sounds.")
MAX_CLIP_SECONDS, MAX_SONG_SECONDS = 20.0, 12.0

_require = sound._require
StadiumSoundError = sound.StadiumSoundError


def club_file(row: int) -> str:
    return f"club_{row:02d}.xadpcm"


def manifest(folder: Path | None = None) -> dict[str, Any]:
    """The checked manifest."""
    document = json.loads((Path(folder or DATA) / "clips.json").read_text(encoding="utf-8"))
    _require(document.get("schema") == SCHEMA and isinstance(document.get("clips"), list), "unknown stadium sound manifest")
    seen = set()
    for clip in document["clips"]:
        _require(all(field in clip for field in FIELDS), f"stadium sound {clip.get('id')}: a field is missing")
        _require(clip["id"] not in seen, f"stadium sound {clip['id']} is listed twice")
        seen.add(clip["id"])
        limit = MAX_SONG_SECONDS if clip["kind"] == SONG else MAX_CLIP_SECONDS
        _require(clip["kind"] in KINDS and clip["moment"] in sound.MOMENTS and 0 <= clip["row"] < sound.ROWS
                 and str(clip["source"]).startswith("https://") and 0 < clip["seconds"] <= limit,
                 f"stadium sound {clip['id']}: a field is out of range")
    return document


#: The song that sings the club's present name. A build that keeps the Redskins plays the older recording instead.
COMMANDERS_SONG = "was-td-hail25"


def clips(*, songs: bool = True, folder: Path | None = None, redskins: bool = False) -> list[sound.Clip]:
    """The clips to install, each checked against its SHA-256. ``redskins`` (Keep Washington Redskins, modern form)
    changes only Washington's song: the build's own list names the recording, or it is left out."""
    folder = Path(folder or DATA)
    files: dict[int, bytes] = {}
    out = []
    for item in manifest(folder)["clips"]:
        if item.get("off") or (item["kind"] == SONG and not songs):
            continue
        if redskins and item["id"] == COMMANDERS_SONG:
            from . import nfl2k5_keep_redskins as keep
            song = keep.manifest().get("song")
            if song:
                out.append(sound.Clip(item["row"], sound.MOMENTS.index(item["moment"]), keep.picture_bytes(song["file"]),
                                      bool(item.get("lead"))))
            continue
        row = item["row"]
        if row not in files:
            files[row] = (folder / club_file(row)).read_bytes()
        data = files[row][item["start"] * sound.BLOCK:(item["start"] + item["blocks"]) * sound.BLOCK]
        _require(len(data) == item["blocks"] * sound.BLOCK and hashlib.sha256(data).hexdigest() == item["sha256"],
                 f"stadium sound {item['id']}: the club file does not match the manifest")
        out.append(sound.Clip(row, sound.MOMENTS.index(item["moment"]), data, bool(item.get("lead"))))
    return out


def available() -> bool:
    try:
        return bool(clips())
    except (OSError, ValueError, KeyError):
        return False


def appended(files: Mapping[int, bytes]) -> list[tuple[str, bytes]]:
    return list(sound.appended_files(files))


def _present(path: Path) -> dict[str, bytes]:
    from . import nfl2k5_historic_styles as styles
    from . import nfl2k5_music_archive as archive
    names = {styles.name_id(sound.file_name(row)): sound.file_name(row) for row in range(sound.ROWS)}
    out = {}
    with archive.Disc(path, descriptors=()) as disc:
        for entry in disc.archive_entries:
            if entry.name_id in names:
                out[names[entry.name_id]] = disc.read_entry_range(entry, 0, entry.size)
    return out


def _executable(path: Path) -> bytes:
    from . import nfl2k5_music_archive as archive
    from . import nfl2k5_music_banks as banks
    with archive.Disc(path, descriptors=()) as disc:
        return banks._xbe(disc)


def image_status(path: Path | str, executable: bytes | None = None) -> str:
    """'retail' (no file, no runtime), 'applied' (every clip of the installed table lies in a file on the disc) or
    'foreign'."""
    path = Path(path)
    payload = _executable(path) if executable is None else executable
    state = sound.status(payload)
    present = _present(path)
    if state == "retail":
        return "foreign" if present else "retail"
    if state != "applied":
        return "foreign"
    rows = sound.table_rows(sound.installed_table(payload))
    if set(present) != {sound.file_name(row) for row in rows}:
        return "foreign"
    fits = all(max(start + count for _moment, start, count in items) * sound.BLOCK <= len(present[sound.file_name(row)])
               for row, items in rows.items())
    return "applied" if fits else "foreign"


def apply_to_image(path: Path | str, *, executable: bytes, songs: bool = True, folder: Path | None = None,
                   progress: Callable[..., None] | None = None, redskins: bool = False) -> dict[str, Any]:
    """Append the club files to a disposable output image. The patched executable comes back under ``executable``; the
    caller writes it. Everything that can be refused is refused before the first byte is written."""
    from . import nfl2k5_historic_styles as styles
    path = Path(path)
    chosen = clips(songs=songs, folder=folder, redskins=redskins)
    _require(bool(chosen), "there are no stadium sounds to install")
    table, files = sound.layout(chosen)
    patched, receipt = sound.apply(executable, table)
    present = _present(path)
    wanted = dict(appended(files))
    if receipt["status"] == "already_applied":
        _require(present == wanted, "the disc's stadium sounds are not the ones in this Studio")
        return dict(receipt, state="applied", files=len(wanted), songs=songs)
    _require(not present, "the disc already has stadium sound files without their code")
    if progress:
        progress(f"Real stadium sounds: {len(chosen)} clips for {len(files)} sets")
    archive_receipt = styles.rewrite_archive(path, {}, appended(files))
    _require(_present(path) == wanted, "the stadium sound files do not read back")
    return dict(receipt, state="applied", files=len(files), songs=songs, seconds=round(sum(
        len(c.data) for c in chosen) / sound.BLOCK * sound.BLOCK_SAMPLES / sound.RATE, 1), archive=archive_receipt,
        executable=patched)


def verify(path: Path | str, executable: bytes) -> None:
    _require(image_status(path, executable) == "applied", "the stadium sounds are not whole on the finished disc")
