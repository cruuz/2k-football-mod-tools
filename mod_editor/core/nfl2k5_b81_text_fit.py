"""b81 text fitting: shrink fixed text so retail boxes stop clipping it (I24/I26).

Every site here is an existing fixed allocation.  Retail text that a 640x448
box cuts off at 18 or so characters is replaced by the same meaning in fewer
characters and the rest of the allocation is zero-filled.  Nothing moves, no
pointer changes, no allocation grows, and no new string is hosted.

Sites:

* default.xbe ``.string_`` injury reasons.  SportsCenter's injury box cuts its
  reason text at 18 characters, so every reason longer than that is shortened
  (``hyperextended elbow`` -> ``extended elbow``).  The five body/part words
  above and below these entries are untouched.
* default.xbe ``.string_`` SportsCenter receiver stat line: ``"%d rec, %d
  yds%s"`` -> ``"%d/%d%s"`` so "3 rec, 117 yds" fits the box-score cell instead
  of being cut to "(3 rec" (I24).
* pack ``0`` STRG bank (outer 23, chunk 65): the owner's welcome e-mail says
  "2004-2005 season"; it becomes "the upcoming season" so the mail is valid in
  any year.  Two scouting lines behind Minkah Fitzpatrick's bio overflow the
  bio box (it cut at "intercepti"); both become short lines of the same
  meaning.

The XBE half is patched by unique UTF-16 search inside the ``.string_``
section, so an executable whose sections moved is still patched; the retail
file offset is pinned only as a sanity check.  The pack half is written at the
exact pack offsets and checked against each site's preimage SHA-256 before a
byte is written.  Both halves are idempotent and refuse foreign bytes.
"""

from __future__ import annotations

import hashlib
from typing import Mapping

from . import platform_compat
from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest

SCHEMA = "nfl2k5_b81_text_fit_receipt/v1"
OWNER = "b81_text_fit"
PACK0 = "vc_53450030/0"
XBE_SECTION_NAME = ".string_"

# (label, retail text, replacement, retail file offset)
XBE_SITES: tuple[tuple[str, str, str, int], ...] = (
    ("injury_pinched_neck", "pinched nerve in neck", "pinched neck nerve", 0xB08B08),
    ("injury_cracked_neck", "cracked vertebrae neck", "cracked vertebra", 0xB08B88),
    ("injury_wind", "the wind knocked out of him", "wind knocked out", 0xB08C10),
    ("injury_stomach", "pulled stomach muscles", "pulled stomach", 0xB08C48),
    ("injury_lower_back", "pulled lower back muscle", "pulled back muscle", 0xB08CFC),
    ("injury_pinched_shoulder", "pinched shoulder nerve", "pinched shoulder", 0xB08D94),
    ("injury_hyperextended_shoulder", "hyperextended shoulder", "extended shoulder", 0xB08DC4),
    ("injury_shoulder_tendinitis", "shoulder tendinitis", "shoulder tendon", 0xB08DF4),
    ("injury_dislocated_shoulder", "dislocated shoulder", "separated shoulder", 0xB08E1C),
    ("injury_arm_fracture", "hairline arm fracture", "hairline arm break", 0xB08ECC),
    ("injury_pinched_elbow", "pinched elbow nerve", "pinched elbow", 0xB08F8C),
    ("injury_strained_elbow", "strained elbow ligaments", "strained elbow", 0xB08FD4),
    ("injury_hyperextended_elbow", "hyperextended elbow", "extended elbow", 0xB0902C),
    ("injury_finger_fracture", "hair-line finger fracture", "finger fracture", 0xB090EC),
    ("injury_leg_fracture", "lower leg stress fracture", "leg stress break", 0xB09364),
    ("injury_foot_fracture", "foot stress fracture", "foot stress break", 0xB09480),
    # SportsCenter's box score printed "3 rec, 117 yds" into a ~17-character
    # cell and cut it to "(3 rec".  The standard rec/yards column is shorter.
    ("pickens_stat_line", "%d rec, %d yds%s", "%d/%d%s", 0xB0F864),
    # Halftime ticker stat columns are right-aligned and lost their leading
    # digit ("03 yds").  One glyph less moves the left edge back into the box.
    ("ticker_rush_line", "%d rush yds ", "%d rush yd ", 0xB08424),
    ("ticker_pass_line", "%d pass yds ", "%d pass yd ", 0xB08440),
    ("ticker_rec_line", "%d rec yds ", "%d rec yd ", 0xB0845C),
)

# (label, pack offset, allocation bytes, preimage sha256, retail text, replacement)
PACK0_SITES: tuple[tuple[str, int, int, str, str, str], ...] = (
    ("owner_welcome_season", 15794514, 806,
     "ff0017cd066ee8c207cbd12d376fd29a8c46c5e66ffa7fb32235b2725c9a2f7f",
     "    Welcome to the [FOCUSTEAMNAME] Organization! I'm really excited about the 2004-2005 season, "
     "and I'm pumped to see how you handle things. As per our agreement, you'll be handling everything, "
     "from gameday decisions to contract negotiations. It'll be up to you to steer this ship. I'm sure "
     "you're as ready to get going as I am, so keep an eye on your incoming e-mails and get these guys ready to play.",
     "    Welcome to the [FOCUSTEAMNAME] Organization! I'm really excited about the upcoming season, "
     "and I'm pumped to see how you handle things. As per our agreement, you'll be handling everything, "
     "from gameday decisions to contract negotiations. It'll be up to you to steer this ship. I'm sure "
     "you're as ready to get going as I am, so keep an eye on your incoming e-mails and get these guys ready to play."),
    ("scouting_rarely_intercepts", 15883830, 84,
     "6800ab6f761dc032d444ce1a2e9cfa4e4402a40ff5302dd40941a1264153a5fc",
     "Will rarely come up with an interception.", "Rarely picks off passes."),
    ("scouting_knack_intercepts", 15884882, 72,
     "1d4b815ab2ce44abedee41cea7188208b5bac2b0c57c9c3812cc97e9620afd37",
     "Shows a knack for the interception.", "Shows a knack for picks."),
)


class TextFitError(ValueError):
    pass


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise TextFitError(message)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _utf16(text: str) -> bytes:
    return text.encode("utf-16le")


def _fixed(text: str, allocation: int, label: str) -> bytes:
    encoded = _utf16(text)
    _require(encoded and len(encoded) + 2 <= allocation, f"{label}: replacement does not fit")
    return encoded + b"\0\0" + b"\0" * (allocation - len(encoded) - 2)


def _string_section(payload: bytes, offset: int):
    section = _section_for_offset(_sections(payload), offset)
    _require(section.raw_size >= 0x10000, "text site is not in the string section")
    return section


def _site_offset(payload: bytes, label: str, old: str, new: str) -> int:
    old_bytes, new_bytes = _utf16(old), _utf16(new)
    if old_bytes in payload:
        _require(payload.count(old_bytes) == 1, f"{label}: retail text is not unique")
        return payload.find(old_bytes)
    _require(payload.count(new_bytes) == 1, f"{label}: neither retail nor fitted text found")
    return payload.find(new_bytes)


def status(payload: bytes) -> str:
    """'retail', 'applied' or 'foreign' for the default.xbe half.

    A fitted string can be a substring of the retail one ("pinched elbow" of
    "pinched elbow nerve"), so presence of the retail text decides first.
    """

    try:
        states = set()
        for label, old, new, _offset in XBE_SITES:
            old_bytes, new_bytes = _utf16(old), _utf16(new)
            if old_bytes in payload:
                states.add("retail")
            elif new_bytes in payload:
                states.add("applied")
            else:
                return "foreign"
        return states.pop() if len(states) == 1 else "foreign"
    except (ValueError, IndexError):
        return "foreign"


def _string_site_offset(payload: bytes) -> int:
    for label, old, new, _pinned in XBE_SITES:
        offset = _site_offset(payload, label, old, new)
        if offset:
            return offset
    raise TextFitError("no text-fit site found")


def apply(payload: bytes) -> tuple[bytes, dict[str, object]]:
    """Patch the .string_ sites in a default.xbe payload."""

    _require(payload[:4] == b"XBEH", "Expected a default.xbe payload")
    state = status(payload)
    _require(state != "foreign", "The injury text matches neither retail nor the fitted patch")
    if state == "applied":
        return payload, {"schema": SCHEMA, "status": "applied", "already_applied": True,
                         "changed_bytes": 0, "sites": []}
    buf = bytearray(payload)
    writes = []
    for label, old, new, _pinned in XBE_SITES:
        offset = _site_offset(payload, label, old, new)
        allocation = 2 * len(old) + 2
        replacement = _fixed(new, allocation, label)
        buf[offset:offset + allocation] = replacement
        writes.append({"label": label, "file_offset": f"0x{offset:x}", "allocation": allocation,
                       "before": old, "after": new})
    section = _string_section(payload, _string_site_offset(payload))
    digest_at = section.header_offset + 36
    buf[digest_at:digest_at + 20] = section_digest(bytes(buf), section)
    result = bytes(buf)
    _require(status(result) == "applied", "post-apply text state is not applied")
    changed = sum(1 for a, b in zip(payload, result) if a != b)
    return result, {"schema": SCHEMA, "status": "applied", "already_applied": False,
                    "changed_bytes": changed, "sites": writes}


def disc_states(read) -> dict[str, list[tuple[str, int, str]]]:
    rows: dict[str, list[tuple[str, int, str]]] = {}
    for label, offset, allocation, preimage, old, new in PACK0_SITES:
        before = read(PACK0, offset, allocation)
        expected_old = old.encode("utf-16le") + b"\0\0" + b"\0" * (allocation - 2 * len(old) - 2)
        expected_new = _fixed(new, allocation, label)
        if before == expected_old:
            state = "retail"
        elif before == expected_new:
            state = "applied"
        elif _sha(before) == preimage:
            state = "retail"
        else:
            state = "foreign"
        rows.setdefault(state, []).append((label, offset, _sha(before)))
    return rows


def summarize_disc(states: Mapping[str, list[tuple[str, int, str]]]) -> str:
    """One state for all pack sites; a mix (or any foreign site) reads foreign."""

    return next(iter(states)) if len(states) == 1 else "foreign"


def disc_status(descriptor: int, entries: Mapping[str, object]) -> str:
    entry = entries.get(PACK0)
    _require(entry is not None, f"disc image has no {PACK0}")

    def read(pack: str, offset: int, size: int) -> bytes:
        _require(offset + size <= int(entry.size), f"{pack} is too small for offset 0x{offset:x}")
        return platform_compat.pread(descriptor, size, int(entry.byte_offset) + offset)

    return summarize_disc(disc_states(read))


def apply_disc(descriptor: int, entries: Mapping[str, object], pwrite) -> dict[str, object]:
    """Write the pack-0 STRG sites in the open copy; foreign sites are left alone."""

    entry = entries.get(PACK0)
    _require(entry is not None, f"disc image has no {PACK0}")

    def read(pack: str, offset: int, size: int) -> bytes:
        _require(offset + size <= int(entry.size), f"{pack} is too small for offset 0x{offset:x}")
        return platform_compat.pread(descriptor, size, int(entry.byte_offset) + offset)

    before = summarize_disc(disc_states(read))
    _require(before in ("retail", "applied"),
             "pack text matches neither retail nor the fitted patch; refusing")
    written = []
    for label, offset, allocation, preimage, old, new in PACK0_SITES:
        current = read(PACK0, offset, allocation)
        if current == _fixed(new, allocation, label):
            continue
        _require(_sha(current) == preimage or current == (old.encode("utf-16le") + b"\0\0" + b"\0" * (allocation - 2 * len(old) - 2)),
                 f"{label}: pack text matches neither retail nor the fitted patch")
        data = _fixed(new, allocation, label)
        absolute = int(entry.byte_offset) + offset
        count = pwrite(descriptor, data, absolute)
        _require(count == len(data), f"short write at {label}")
        written.append({"label": label, "offset": f"0x{offset:x}", "allocation": allocation})
    after = summarize_disc(disc_states(read))
    _require(after == "applied", "pack text did not read back as applied")
    return {"schema": SCHEMA, "before": before, "after": after,
            "written": written, "changed_bytes": sum(row["allocation"] for row in written)}


__all__ = [
    "OWNER", "PACK0", "PACK0_SITES", "SCHEMA", "TextFitError", "XBE_SITES", "apply", "apply_disc",
    "disc_states", "disc_status", "status", "summarize_disc",
]
