"""Check a SOFTDRINK 2K28 disc image against the released disc, file by file (b780 n4).

Why.  Smuzz's freezes ("the game freezes at this exact screen and commentators repeat lines", 9/20, 10/30, 11/02)
could not be reproduced on the released disc, and the game reads commentary and other resources from the disc all
through the post-play and play-call screens.  A copy that is damaged or cut short (an SD card, a partial transfer, a
full drive while installing) stalls or fails exactly there, and the stall looks like a game bug: the picture stops and
the sound card keeps repeating its last buffer.  This check tells the two apart in plain words: it hashes the files
of the user's image and compares them with the released disc's file list (``data/nfl2k5_released_discs.json``),
naming each file that differs and where in it (in MiB), or saying that the image matches the release byte for byte.

It reads only.  It accepts an ``.xiso`` and a raw (redump-style) dump alike, because files are found through the
disc's own directory.  A disc made with Customize SOFTDRINK or other Build options is a different disc on purpose;
the check says so instead of calling it damaged when most files differ.

b81 ED1: the same file also holds the retail ESPN NFL 2K5 (USA) disc's file list (key ``retail``, kept apart from the
``discs`` list of releases that other readers use to name a SOFTDRINK release).  A disc whose default.xbe is the retail
executable cannot be a SOFTDRINK release (the mod is native code in that file), so it is compared with the retail
disc instead: a clean retail disc is named as retail, and a damaged retail dump is reported against retail.

The Xbox Live update programs (update.xbe, dashupdate.xbe: ``nfl2k5_disc_identity.OPTIONAL_FILES``) are on every
pressed disc, but plenty of good dumps leave them out or carry a small stand-in, and Install accepts such images.
2K5 Mod Studio does not read them; the game uses them only in its Xbox Live code (retail: 0x1C1B2, reached only from
the XONLINE library at 0x4ABBF0, reads d:\\dashupdate.xbe's version, and when y:\\xboxdash.xbe or
y:\\XODash\\xonlinedash.xbe is missing or older it calls 0x1BDF9, which reboots the console into the updater through
0x1BC1D and HalReturnToFirmware; d:\\update.xbe is named only in XONLINE code, 0x4ABEA2).  So a MISSING or RESIZED
updater is listed under ``optional``, named in the text and never counted against the disc.  A same-size updater
with changed bytes (or one the image ends inside) is a difference like any other file, with a note on what the file
is (b81 ED1 review re-check R1).

Command line::

    python3 -m mod_editor.core.nfl2k5_disc_check "SOFTDRINK 2K28 v0.8.xiso.iso"

Making the file list for a new release (release step, from the published image)::

    python3 -m mod_editor.core.nfl2k5_disc_check --make-entry "SOFTDRINK 2K28 v0.9" IMAGE > entry.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
from pathlib import Path
from typing import Any, Callable, Iterable

from .nfl2k5_disc_identity import OPTIONAL_FILES  # the Xbox Live update programs: missing or resized is a note only

#: what each update program is, in the user's words (checked in the retail executable; see the module docstring)
UPDATER_ROLE = {
    "dashupdate.xbe": ("the Xbox dashboard updater",
                       "The game's Xbox Live code can restart the console into it when the console's own dashboard is "
                       "missing or older than it."),
    "update.xbe": ("an Xbox Live update program",
                   "Only the game's Xbox Live code refers to it."),
}

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "nfl2k5_released_discs.json"
SCHEMA = "nfl2k5_released_discs/v1"
CHUNK = 8 << 20            # bytes per chunk hash: small enough to say where a copy is damaged, few enough to ship
PREFIX = 16                # hex digits kept per chunk hash (64 bits: plenty to detect damage, not a security check)
MIB = 1 << 20

Progress = Callable[[str, int, int], None]


class DiscCheckError(ValueError):
    pass


def _xdvdfs():
    from . import modpack
    return modpack._xdvdfs_module()


def _read_exact(fd: int, offset: int, length: int) -> bytes:
    from .platform_compat import pread  # b780-int: os.pread is POSIX-only; the shared helper falls back on Windows
    out = bytearray()
    while len(out) < length:
        part = pread(fd, length - len(out), offset + len(out))
        if not part:
            break
        out += part
    return bytes(out)


def _document(path: Path) -> dict[str, Any]:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if document.get("schema") != SCHEMA:
        raise DiscCheckError(f"{Path(path).name} is not a released-disc list ({SCHEMA})")
    return document


def load_releases(path: Path = DATA) -> list[dict[str, Any]]:
    return list(_document(path)["discs"])


def load_retail(path: Path = DATA) -> list[dict[str, Any]]:
    """The retail disc records (b81 ED1). Never part of load_releases: they are not SOFTDRINK releases."""
    return list(_document(path).get("retail", []))


def _entries(fd: int, size: int, *, lenient: bool = False) -> tuple[int, dict[str, Any]]:
    xc = _xdvdfs()
    try:
        base = int(xc.locate_xdvdfs_base(fd, size))
        try:
            entries, _info = xc.parse_xdvdfs(fd, size, base)
        except Exception as exc:  # noqa: BLE001
            if not (lenient and "outside image" in str(exc)):
                raise
            # the directory is readable but files run past the end: an image cut short. Read the directory as if the
            # image were whole, so the comparison can say how much of each file is there.
            entries, _info = xc.parse_xdvdfs(fd, 1 << 40, base)
    except Exception as exc:  # noqa: BLE001 - any parse failure: not a readable Xbox disc image
        raise DiscCheckError(
            "This file is not a readable Xbox disc image (its disc directory could not be read). "
            f"It may be damaged, cut short, or not a disc image at all. Detail: {exc}") from exc
    return base, entries


#: the Anniversary fields live as 51 resource aliases inside the game archive, not as root files
FIELD_ART_EXPECTED = 51
HISTORY_GAMES = {"applied": 51, "retail": 25}   # the 26 more moments are on or off the disc


def _field_art(image: Path | str) -> dict[str, Any]:
    """Count the 51 Anniversary field aliases in the archive, read only.

    The aliases are named ``a<row><variant>.iff`` from the 51-row SITU table; a disc without those rows (retail or
    the 64 MB build) legitimately has none. Any archive this reader cannot understand is reported as unknown, not
    as missing art."""
    try:
        from . import nfl2k5_espn25_fields as fields
        from . import nfl2k5_espn25_more_moments as moments
        from . import nfl2k5_modern_venues_2026 as venues
        from . import nfl2k5_music_archive as archive
        with archive.Disc(Path(image), descriptors=()) as disc:
            ids = {entry.name_id for entry in disc.archive_entries}
            situ_entry = next((entry for entry in disc.archive_entries if entry.name_id == moments.SITU_ID), None)
            if situ_entry is None:
                return {"count": None, "expected": FIELD_ART_EXPECTED, "state": "unknown"}
            situ = disc.read_entry_range(situ_entry, 0, situ_entry.size)
            if len(situ) < 32 + 0x44 or struct.unpack_from("<I", situ, 32 + 0x40)[0] != FIELD_ART_EXPECTED:
                count = 0
            else:
                count = sum(
                    venues.name_id(f"a{row['row'] - 1:02d}{fields.variant(situ, row['row'] - 1)}.iff") in ids
                    for row in fields.catalog())
    except (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError, struct.error):
        return {"count": None, "expected": FIELD_ART_EXPECTED, "state": "unknown"}
    return {"count": count, "expected": FIELD_ART_EXPECTED,
            "state": "applied" if count >= FIELD_ART_EXPECTED else "retail" if count == 0 else "partial"}


def _identity_summary(fd: int, base: int, by_lower: dict[str, Any], image: Path | str) -> dict[str, Any]:
    """Two facts players cannot see from outside: how many NFL history games the image carries and whether the
    Anniversary field art is present. Read only; an unknown executable gives ``foreign``, never a guess."""
    entry = by_lower.get("default.xbe")
    history_state = None
    if entry is not None:
        try:
            raw = _read_exact(fd, base + entry.sector * 2048, int(entry.size))
            if len(raw) == entry.size:
                from . import nfl2k5_espn25_more_moments as moments
                history_state = moments.status(raw)
            else:
                history_state = "foreign"
        except (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError):
            history_state = "foreign"
    return {"history_games": HISTORY_GAMES.get(history_state), "history_state": history_state,
            "field_art": _field_art(image)}


def _file_hashes(fd: int, image_size: int, base: int, entry, progress: Progress | None, done: int, total: int):
    """(sha256 of the file, chunk hash prefixes, bytes actually readable)."""
    start = base + entry.sector * 2048
    whole = hashlib.sha256()
    chunks: list[str] = []
    readable = 0
    offset = 0
    while offset < entry.size:
        want = min(CHUNK, entry.size - offset)
        data = _read_exact(fd, start + offset, want)
        readable += len(data)
        whole.update(data)
        chunks.append(hashlib.sha256(data).hexdigest()[:PREFIX])
        offset += want
        if progress:
            progress(f"Hashing {entry.path}", done + offset, total)
        if len(data) < want:
            # the image ends inside this file: the rest cannot be compared
            break
    return whole.hexdigest(), chunks, readable


def make_entry(name: str, image: Path | str, progress: Progress | None = None) -> dict[str, Any]:
    """The released-disc record for a published image (run once per release)."""
    path = Path(image)
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    try:
        size = os.fstat(fd).st_size
        base, entries = _entries(fd, size)
        total = sum(e.size for e in entries.values())
        files, done = {}, 0
        image_hash = hashlib.sha256()
        for key in sorted(entries):
            e = entries[key]
            digest, chunks, readable = _file_hashes(fd, size, base, e, progress, done, total)
            if readable != e.size:
                raise DiscCheckError(f"{e.path} is cut short in the source image; refusing to record it")
            files[e.path] = dict(size=e.size, sha256=digest, chunks=chunks)
            if e.attributes & 0x10:
                files[e.path]["directory"] = True
            done += e.size
        os.lseek(fd, 0, os.SEEK_SET)
        while block := os.read(fd, 8 << 20):
            image_hash.update(block)
    finally:
        os.close(fd)
    return dict(name=name, image_size=size, image_sha256=image_hash.hexdigest(), partition_base=base, chunk=CHUNK,
                files=files)


def _closest(releases: list[dict[str, Any]], names: set[str]) -> dict[str, Any] | None:
    """The release sharing the most file names (kept for callers that have only names)."""
    best, score = None, -1
    for r in releases:
        common = len(names & set(f.lower() for f in r["files"]))
        if common > score:
            best, score = r, common
    return best if score > 0 else None


def _candidates(releases: list[dict[str, Any]], by_lower: dict[str, Any]) -> list[dict[str, Any]]:
    """The releases sharing at least one file name with the disc, in record order."""
    return [r for r in releases if set(f.lower() for f in r["files"]) & set(by_lower)]


def _rank(result: dict[str, Any], target: dict[str, Any], image_size: int, order: int) -> tuple:
    """Match the game contents first. Repacking or trimming padding can give a disc another release's size."""
    return (result["files_matching"], result["sizes_matching"], result["names_matching"],
            target.get("image_size") == image_size, -order)


def _retail_reference(retail: list[dict[str, Any]], releases: list[dict[str, Any]], fd: int, size: int, base: int,
                      by_lower: dict[str, Any], hashed: dict[str, tuple], progress: Progress | None):
    """The retail record whose default.xbe this disc carries byte for byte, or None (b81 ED1). Only default.xbe is
    hashed here (the comparison reuses it). A record whose executable a release also lists is never used."""
    entry = by_lower.get("default.xbe")
    if entry is None:
        return None
    released = {r.get("files", {}).get("default.xbe", {}).get("sha256") for r in releases}
    for record in retail:
        want = record.get("files", {}).get("default.xbe")
        if not want or want.get("sha256") in released or int(entry.size) != want.get("size"):
            continue
        if "default.xbe" not in hashed:
            hashed["default.xbe"] = _file_hashes(fd, size, base, entry, progress, 0, int(entry.size))
        digest, _chunks, readable = hashed["default.xbe"]
        if readable == entry.size and digest == want.get("sha256"):
            return record
    return None


def check(image: Path | str, *, releases: Iterable[dict[str, Any]] | None = None,
          retail: Iterable[dict[str, Any]] | None = None, progress: Progress | None = None) -> dict[str, Any]:
    """Compare an image with the released discs. Returns a result dict; ``describe(result)`` says it in plain words.

    The existing "damaged" state includes both localized mismatches and truncated files. A nonempty
    "cut_short" list proves that the image ends inside a listed file. Otherwise the differing bytes
    can also come from a custom build. "matches" compares game-file contents, "different" indicates
    broader changes, and "unreadable" means the disc directory could not be read.

    b81 ED1: "reference" says what the image was compared with: "release" (a SOFTDRINK release, named by "release")
    or "retail" (the retail disc record named by "release", taken when the image's default.xbe is that disc's)."""
    path = Path(image)
    rel = list(releases) if releases is not None else load_releases()
    stock = list(retail) if retail is not None else load_retail()
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    try:
        size = os.fstat(fd).st_size
        try:
            base, entries = _entries(fd, size, lenient=True)
        except DiscCheckError as exc:
            return dict(state="unreadable", image=str(path), image_size=size, detail=str(exc))
        by_lower = {k.lower(): e for k, e in entries.items()}
        identity = _identity_summary(fd, base, by_lower, path)
        hashed: dict[str, tuple] = {}
        original = _retail_reference(stock, rel, fd, size, base, by_lower, hashed, progress)
        if original is not None:
            result = _compare(original, fd, size, base, by_lower, hashed, progress)
            return dict(result, reference="retail", image=str(path), image_size=size, partition_base=base, **identity)
        candidates = _candidates(rel, by_lower)
        if not candidates:
            return dict(state="different", image=str(path), image_size=size, release=None, reference="release",
                        detail="none of this disc's files are on a released SOFTDRINK disc", **identity)
        # every candidate is compared, but each file is hashed at most once; a release that matches fully wins,
        # otherwise the best-ranked comparison (_rank) is the one reported
        compared = [(_compare(target, fd, size, base, by_lower, hashed, progress), target, order)
                    for order, target in enumerate(candidates)]
    finally:
        os.close(fd)
    full = [item for item in compared if item[0]["state"] == "matches"]
    best = max(full or compared, key=lambda item: _rank(item[0], item[1], size, item[2]))[0]
    return dict(best, reference="release", image=str(path), image_size=size, partition_base=base, **identity)


def _compare(target, fd, size, base, by_lower, hashed, progress) -> dict[str, Any]:
    files = {k.lower(): (k, v) for k, v in target["files"].items()}
    # Older records include the sector tables as entries without a directory flag.
    parents = {name.rpartition("/")[0] for name in files if "/" in name}
    checked_directories = set()
    total = sum(v["size"] for _k, v in files.values())
    done = changed_bytes = 0
    chunk = target.get("chunk", CHUNK)
    compared_bytes = 0
    differing, missing, extra, cut, optional = [], [], [], [], []
    for low in sorted(files):
        name, want = files[low]
        entry = by_lower.get(low)
        if low in OPTIONAL_FILES and (entry is None or entry.size != want["size"]):
            # an update program left out or replaced by a stand-in (as many good dumps are): named, never counted.
            # The same size with other bytes falls through: that is damage or a deliberate change (review re-check R1).
            if entry is None:
                optional.append(dict(file=name, reason="missing"))
            else:
                optional.append(dict(file=name, reason="size", expected=want["size"], found=entry.size))
            done += want["size"]
            continue
        if entry is None:
            missing.append(name)
            changed_bytes += want["size"]
            compared_bytes += want["size"]
            done += want["size"]
            continue
        if low in parents or want.get("directory"):
            # The parser already read this table and validated its tree. Its sector offsets and
            # padding can change during a repack. Every child is checked by path and contents.
            if entry.attributes & 0x10:
                checked_directories.add(low)
            else:
                differing.append(dict(file=name, reason="directory", mib=[]))
                changed_bytes += max(entry.size, want["size"])
                compared_bytes += max(entry.size, want["size"])
            done += want["size"]
            continue
        span = max(entry.size, want["size"])
        compared_bytes += span
        if low not in hashed:
            hashed[low] = _file_hashes(fd, size, base, entry, progress, done, total)
        digest, chunks, readable = hashed[low]
        done += want["size"]
        if readable < entry.size:
            cut.append(dict(file=name, readable_mib=round(readable / MIB, 1), size_mib=round(entry.size / MIB, 1)))
        if digest != want["sha256"] or entry.size != want["size"]:
            bad = [i for i, (a, b) in enumerate(zip(chunks, want["chunks"])) if a != b]
            bad.extend(range(min(len(chunks), len(want["chunks"])), max(len(chunks), len(want["chunks"]))))
            changed_bytes += sum(min(chunk, span - index * chunk) for index in bad)
            difference = dict(file=name, reason="content", chunks=len(bad), mib=_ranges(bad, chunk, span))
            if entry.size != want["size"]:
                difference.update(reason="size", expected=want["size"], found=entry.size)
            differing.append(difference)
    for low, e in by_lower.items():
        if low not in files:
            extra.append(e.path)
            compared_bytes += e.size
            changed_bytes += e.size
    names = [low for low in files if low in by_lower and not any(o["file"].lower() == low for o in optional)]
    same_size = {low for low in names if low in checked_directories or by_lower[low].size == files[low][1]["size"]}
    sizes_matching = len(same_size)
    differing_names = {d["file"].lower() for d in differing} | {c["file"].lower() for c in cut}
    files_matching = len(same_size - differing_names)
    ranges = sum(len(d["mib"]) for d in differing)
    share = changed_bytes / max(1, compared_bytes)
    if not differing and not missing and not cut and not extra:
        state = "matches"
    elif cut or (share < 0.25 and sizes_matching and not missing and not extra):
        state = "damaged"
    else:
        state = "different"
    return dict(state=state, release=target["name"], release_sha256=target.get("image_sha256"),
                release_size=target.get("image_size"), differing=differing, missing=missing, extra=extra,
                cut_short=cut, optional=optional, updater_notes=_updater_notes(differing, cut),
                differing_share=round(share, 4), ranges=ranges,
                names_matching=len(names), sizes_matching=sizes_matching, files_matching=files_matching)


def _ranges(chunks: list[int], chunk: int, size: int) -> list[list[float]]:
    out: list[list[int]] = []
    for c in sorted(set(chunks)):
        if out and out[-1][1] == c:
            out[-1][1] = c + 1
        else:
            out.append([c, c + 1])
    return [[round(a * chunk / MIB, 1), round(min(b * chunk, size) / MIB, 1)] for a, b in out]


def _role(names: list[str]) -> str:
    roles = [UPDATER_ROLE.get(n.lower(), ("an Xbox Live update program", ""))[0] for n in names]
    return " and ".join(roles)


def _optional_note(optional: list[dict[str, Any]], *, retail: bool) -> str:
    """Plain sentences naming the update programs that are missing or not their recorded size (b81 ED1 review F2 and
    re-check R1: what the code shows, nothing more)."""
    missing = [o["file"] for o in optional if o["reason"] == "missing"]
    resized = [o["file"] for o in optional if o["reason"] != "missing"]
    parts = []
    if missing:
        parts.append(f"{' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} missing")
    if resized:
        parts.append(f"{' and '.join(resized)} {'is' if len(resized) == 1 else 'are'} not the "
                     f"{'retail' if retail else 'released'} size")
    names = [o["file"] for o in optional]
    plural = len(names) > 1
    it = "them" if plural else "it"
    return (f"{' and '.join(parts)}. {'They are' if plural else 'That is'} {_role(names)} on the disc: 2K5 Mod Studio "
            f"does not read {it}, and the game uses {it} only in its Xbox Live code. Many good dumps leave {it} out or "
            "carry a small stand-in, so "
            + ("Install SOFTDRINK 2K28 works with this image." if retail else "the game files are not affected."))


def _updater_note(name: str) -> str:
    """The note under a same-size update program whose bytes differ (review re-check R1)."""
    role, what = UPDATER_ROLE.get(name.lower(), ("an Xbox Live update program", ""))
    return (f"{name} is {role}. {what} If you did not change it yourself, make a new copy of your disc.").replace(
        "  ", " ")


def _updater_notes(differing: list[dict[str, Any]], cut: list[dict[str, Any]]) -> list[dict[str, str]]:
    """One note per update program that differs or that the image ends inside. A same-size updater the image ends
    inside is in both lists; it is named once (b81 ED1 re-check 2)."""
    names: list[str] = []
    for item in [*differing, *cut]:
        if item["file"].lower() in OPTIONAL_FILES and item["file"] not in names:
            names.append(item["file"])
    return [dict(file=name, note=_updater_note(name)) for name in names]


def _identity_lines(result: dict[str, Any]) -> list[str]:
    """The history and field-art lines every readable-disc report ends with (empty for an unreadable image)."""
    state = result.get("history_state")
    games = result.get("history_games")
    if state == "applied" or games == 51:
        history = "NFL history games: 51 (the 26 extra moments are on this disc)."
    elif state == "retail" or games == 25:
        history = "NFL history games: 25 (the original set; the extra moments are not on this disc)."
    elif state == "foreign":
        history = ("NFL history games: could not be told (default.xbe is not a recognized SOFTDRINK or retail "
                   "build; that is not a fault by itself).")
    else:
        history = "NFL history games: not checked (the disc has no readable default.xbe)."
    art = result.get("field_art") or {}
    count, expected = art.get("count"), art.get("expected", FIELD_ART_EXPECTED)
    if art.get("state") == "applied" or (count is not None and count >= expected):
        fields = f"NFL Moments field art: present ({count} field files)."
    elif art.get("state") == "retail" or count == 0:
        fields = "NFL Moments field art: not present (only the original fields are on this disc)."
    elif count is None:
        fields = "NFL Moments field art: not checked."
    else:
        fields = f"NFL Moments field art: partial ({count} of {expected} field files)."
    return [f"- {history}", f"- {fields}"]


def describe(result: dict[str, Any]) -> str:
    state = result["state"]
    name = result.get("release") or "a released SOFTDRINK disc"
    if state == "unreadable":
        return result["detail"]
    retail = result.get("reference") == "retail"
    optional = result.get("optional") or []
    note = " " + _optional_note(optional, retail=retail) if optional else ""
    tail = "\n" + "\n".join(_identity_lines(result))
    if retail and state == "matches":
        return ("This image is the retail ESPN NFL 2K5 disc (USA), not a SOFTDRINK 2K28 disc. "
                + ("Every game file matches the retail disc" if optional else
                   "Its game files match the retail disc file for file")
                + f", so it is a clean copy.{note} To play SOFTDRINK 2K28, use Install SOFTDRINK 2K28 with this image, "
                "then check the new image." + tail)
    if state == "matches":
        return (f"This image matches {name} {'file for file' if not optional else 'in every game file'}. The game files "
                f"are intact.{note} For a freeze, report the steps leading up to it, your console or emulator setup and "
                "a capture if available." + tail)
    lines = []
    if retail and result.get("cut_short"):
        lines.append("This image has the retail ESPN NFL 2K5 game file (default.xbe), but it ends inside another file "
                     "of the retail ESPN NFL 2K5 disc (USA). Make a new copy of your disc, then check it again before "
                     "you use Install SOFTDRINK 2K28.")
    elif retail:
        lines.append("This image has the retail ESPN NFL 2K5 game file (default.xbe), but other files differ from the "
                     "retail ESPN NFL 2K5 disc (USA) in the places listed below. It may be a damaged copy or a disc "
                     "changed by another tool. Make a new copy of your disc, then check it again before you use "
                     "Install SOFTDRINK 2K28.")
    elif result.get("cut_short"):
        lines.append(f"This image ends inside a game file from {name}. Install the game again from your clean disc "
                     "with Install SOFTDRINK 2K28, then check the new image.")
    elif state == "damaged":
        lines.append(f"This image differs from {name} in the places listed below. "
                     "If you expected the official release, this may be a damaged or incomplete copy. "
                     "Use Install SOFTDRINK 2K28 with your clean disc and check the new image. "
                     "If you customized this disc, compare the listed files with your Build summary.")
    else:
        lines.append(f"This disc’s game files differ from {name}. Customize SOFTDRINK and other Build options "
                     "can change the files or their contents. To check the official release, use Install "
                     "SOFTDRINK 2K28 with your clean disc and check the new image.")
    for c in result.get("cut_short", []):
        lines.append(f"- {c['file']} is cut short: only {c['readable_mib']} of {c['size_mib']} MiB can be read "
                     "(the image file ends early).")
    for d in result.get("differing", [])[:12]:
        if d["reason"] == "directory":
            lines.append(f"- {d['file']} is a file where the {'retail disc' if retail else 'release'} has a folder.")
        elif d["reason"] == "size":
            lines.append(f"- {d['file']} is {d['found']:,} bytes. The {'retail disc' if retail else 'release'} has "
                         f"{d['expected']:,}.")
        else:
            where = ", ".join(f"{a}-{b} MiB" for a, b in d["mib"][:6]) + (" and more" if len(d["mib"]) > 6 else "")
            lines.append(f"- {d['file']} differs at {where}.")
    if len(result.get("differing", [])) > 12:
        lines.append(f"- and {len(result['differing']) - 12} more files differ.")
    for m in result.get("missing", []):
        lines.append(f"- {m} is missing.")
    for e in result.get("extra", [])[:6]:
        lines.append(f"- {e} is not on the {'retail' if retail else 'released'} disc.")
    notes = result.get("updater_notes")
    if notes is None:
        notes = _updater_notes(result.get("differing", []), result.get("cut_short", []))
    for item in notes:
        lines.append(f"- {item['note']}")
    if optional:
        lines.append(f"- Not a problem: {_optional_note(optional, retail=retail)}")
    lines.extend(_identity_lines(result))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a SOFTDRINK 2K28 disc image against the released disc.")
    parser.add_argument("image", help="the .xiso.iso (or raw dump) to check")
    parser.add_argument("--make-entry", metavar="NAME", help="print the released-disc record for this image instead")
    parser.add_argument("--json", action="store_true", help="print the full result as JSON")
    args = parser.parse_args(argv)
    last = [None]

    def progress(stage: str, done: int, total: int) -> None:
        pct = int(100 * done / max(1, total))
        if (stage, pct // 5) != last[0]:
            last[0] = (stage, pct // 5)
            print(f"  {pct:3d}%  {stage}", file=sys.stderr, flush=True)

    if args.make_entry:
        print(json.dumps(make_entry(args.make_entry, args.image, progress), indent=1))
        return 0
    result = check(args.image, progress=progress)
    print(json.dumps(result, indent=1) if args.json else describe(result))
    return 0 if result["state"] == "matches" else 1


if __name__ == "__main__":
    sys.exit(main())
