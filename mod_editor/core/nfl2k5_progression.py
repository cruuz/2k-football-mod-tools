"""NFL-shaped player development for franchise: aging-table data plus an in-place NFL career layer (b778 pg1).

How retail NFL 2K5 develops a player (all found in ``default.xbe``; nothing here is random once a player
exists):

* Every offseason the Postseason step ``FUN_00247b40`` adds one to each active player's **years pro**
  (player+0x24 bits 8-12) and the Preseason step (``FUN_002480b0`` stage 7) runs the aging routine
  ``FUN_000e63f0(player, old_years, new_years)`` on every player.  For each of the 29 rating bytes it
  looks up the player's hidden **development archetype** (player+0x24 bit 7 = profile, bits 4-6 =
  sub-type, drawn once at generation) in the 162-row table at 0x4F27B0 (position, profile, sub ->
  ten curve indices) and applies ``rating += curve[new_years] - curve[old_years]`` (``FUN_000e5890``),
  clamped 0..100.  A curve is 21 signed bytes (years pro 0..20).  The ten curve tables sit at
  0x4F31D0..0x4F4CB0 (.rdata), one per rating family: speed/agility; strength/jumping/arm/kick power;
  stamina/durability; a hidden byte; consistency; read coverage + aggression; leadership/composure;
  pass accuracy/catch/kick accuracy; secure ball/break tackle/blocking/tackle; routes/pass rush/coverage.
* Rookies are rolled uniformly between a low and a high template per position (68 templates in the
  roster pack, ``FUN_000e6780``), then ``curve[0]`` is applied.  The archetype is drawn with the
  per-position weights at 0x521680 (162 rows of ``{position, profile, sub, weight}``; ``FUN_002be5b0``).

So the game already makes busts and gems: the same draft-day rating leads to different careers only
through the hidden archetype.  Retail curves are flat, though (about +2..+3 from rookie year to the
prime, then a slow slide), so nobody really develops and the draft-day rating is the career.

This patch keeps the mechanism and re-shapes the data:

* **growth**: every curve gains a ramp over years 1..5 (per family: physical +1..+3, technique and
  mental +5..+6), so a prime-age player sits well above his rookie self;
* **decline**: after a per-family age (years 9..12) each extra year subtracts more (speed fastest);
* **spread**: per position the archetypes with the most and the least growth get more weight and the
  middle ones less (``SPREAD`` = 35 %), so more prospects turn into stars or busts.  Per-position weight
  totals are preserved exactly (the draw is ``rand % total``).

Year 0 is never changed: draft-day ratings, the draft and the scouting screens are identical.
Everything is pattern-checked against the retail tables; the section digests are recomputed. The two original tables are not
part of this module: they are read from the user's own disc (``original_tables``) and checked by SHA-256.

b778 pg1 adds the native career layer described above ``PERF_VA`` below (position aging, quarterback form,
retirement ages); a beta-77 executable with only the data tables reads ``legacy`` and is upgraded in place.

b780 b4-economy rewrites the retirement decision ``RETIRE_VA`` in place (see the comment above it): retirement by age,
and a player who starts or played most of the season never retires before his position's age. A beta-78/79
executable with the b778 layer but the retail decision also reads ``legacy`` and is upgraded in place.

b81 league-aging: ten simulated seasons aged
and inflated the league (CPU starters aged 30+ 19.7 -> 49.6 %, halfback starters +12 overall, first-round rookies
starting a quarter as often as real ones). In place, same sites: the growth years are shared-curve growth cut
(``SHAPE`` ramps halved, the retail curves' own change kept at 0.6), the position tables run on the real age clock
(``AGE_AT_YEAR`` 21) with per-class growth caps from 25 and quarterbacks growing into starters, the running-back
production shift is for real outliers (1,800 / 2,100 scrimmage yards), and the retirement decision follows real
starters' career ends (``NFL_RETIRE_BASE``, ``RETIRE_OVERALL_STEP``, ``RETIRE_PRODUCING_STEP``, ``RETIRE_FLOOR``,
``RETIRE_P`` at 0xACEDB0, no franchise-year damping) with an age rule for unsigned kickers and punters. Every
earlier executable (the b780 constants, ``PREVIOUS``) reads ``legacy`` and is upgraded in place; ``apply`` also moves
the class generator's rookie birth base forward a year (nfl2k5_season_length.upgrade_rookie_birth) on an image built
before it.

hf812: a man who played fewer than 14 games last season drops by one form level at most. The form rule compares whole-season
totals, so a star who was hurt for most of the year fell from level 2 or 3 to 0 and came back 6 to 7 points worse, on top of
his age (``ABSENT_GAMES``). Same 1,216 bytes; the code of beta 81 and 81.1 (version ``b811``) reads ``legacy`` and is
upgraded in place.
"""

from __future__ import annotations

import base64
import hashlib
import struct
from functools import lru_cache
from typing import Mapping

from . import build_choices
from .nfl2k5_bump_strength import _sections, _section_for_offset, section_digest

IMAGE_BASE = 0x10000
CURVES_VA = 0x004F31D0
CURVES_SIZE = 0x004F4CB0 - CURVES_VA        # 6880
WEIGHTS_VA = 0x00521680
WEIGHT_ROWS = 162
WEIGHTS_SIZE = WEIGHT_ROWS * 8               # 1296
PROFILES_VA = 0x004F27B0                     # 162 rows x 16: position, profile, sub, 10 curve indices (read only)
CURVE_LEN = 21                               # years pro 0..20
YEARS_CAP = 20

# (family, table VA, curve count) -- the tables abut with a little padding each; the aging routine
# indexes them with row.byte[6 + family]*21.  The families below name the ratings each table drives.
TABLES = (
    ("speed_agility", 0x004F31D0, 42),
    ("strength_jumping_arm_kickpower", 0x004F3548, 41),
    ("stamina_durability", 0x004F38A8, 20),
    ("hidden_4f", 0x004F3A50, 14),
    ("consistency", 0x004F3B78, 16),
    ("read_coverage_aggression", 0x004F3CC8, 39),
    ("leadership_composure", 0x004F4000, 35),
    ("pass_accuracy_catch_kick_accuracy", 0x004F42E0, 42),
    ("secure_breaktackle_blocking_tackle", 0x004F4658, 42),
    ("routes_passrush_coverage", 0x004F49D0, 35),
)
# family -> (growth by year 5, extra decline per year after DECLINE_AFTER, decline starts after this year[, share of the
# retail curve's own change kept])
# b779-rf3 (10/28):
# with b778's ramps (1 / 3 / 1 / 0 / 6 / 6 / 5 / 6 / 5 / 6) nearly every rookie
# became a starter: first-rounders gained about 13 OVR in four offseasons and only 12 % stayed below the starter line,
# against 23 % of real first-rounders who never started 3 seasons (nflverse draft_picks.csv, drafts 2010-2018,
# seasons_started < 3; rounds 2..7: 44 / 59 / 75 / 77 / 89 / 92 %).  With rf3's realistic rookie templates (lower
# draft-day ratings, like the real rookies on the 2026 roster) the ramps are 0.9 of b778's, so the game's own
# archetype spread decides who develops: in a 3 x 450 class simulation (four offseasons), rounds 1..7 end 21 / 53 /
# 43 / 48 / 66 / 80 / 82 % below the starter line (b778: 16 / 21 / 33 / 43 / 43 / 47 / 48), about 15 % fewer busts
# than real over rounds 1-7, and late-round starters remain (18-20 % of rounds 6-7).
# Consistency: the retail curves add +20 to +40 by year 4 to most archetypes (10.7 % of players at 90+ after four
# seasons, a wall the community saw inflate sim stats); half of the retail change is kept, plus a 2-point ramp
# (2.2 % at 90+ after four seasons; the 2026 roster: 0.5 % of 2-4-year players, 3.6 % of 5-8-year players).
PREVIOUS_SHAPE = {   # b779-rf3 .. b81 integration (v0.9): read as legacy and upgraded in place
    "speed_agility": (0.9, 2.0, 9),
    "strength_jumping_arm_kickpower": (2.7, 1.0, 10),
    "stamina_durability": (0.9, 1.5, 9),
    "hidden_4f": (0.0, 0.0, 20),
    "consistency": (2.0, 0.5, 12, 0.5),
    "read_coverage_aggression": (5.4, 0.5, 12),
    "leadership_composure": (4.5, 0.0, 20),
    "pass_accuracy_catch_kick_accuracy": (5.4, 0.5, 11),
    "secure_breaktackle_blocking_tackle": (4.5, 1.0, 10),
    "routes_passrush_coverage": (5.4, 1.0, 10),
}
# b81 league-aging: generated men gained +7 (QB, CB) to +14 (ILB) overall from the rookie season to years pro 6 and the
# league's 22-24-year-olds rose about 5.8 points a season more than the 2026 roster's profile can hold (ten simulated
# seasons, four roots, two executables). Years pro 1-3 have no per-position table (dd starts at year 4), so the growth
# years are cut on the shared curves: every ramp halved and 0.6 of the retail curves' own change kept (consistency keeps
# its 0.5). Modelled on the installed templates, the curve-only gain from years pro 1 to 4 falls WR 10.0 -> 6.1, ILB
# 7.6 -> 4.2, CB 9.0 -> 5.4, OL 6-7 -> 4-5, QB 4.9 -> 2.9 (quarterbacks get theirs back from the table at 25-28).
SHAPE = {
    "speed_agility": (0.45, 2.0, 9, 0.6),
    "strength_jumping_arm_kickpower": (1.35, 1.0, 10, 0.6),
    "stamina_durability": (0.45, 1.5, 9, 0.6),
    "hidden_4f": (0.0, 0.0, 20),                 # drives the scramble style byte, not a rating: unchanged
    "consistency": (1.0, 0.5, 12, 0.5),
    "read_coverage_aggression": (2.7, 0.5, 12, 0.6),
    "leadership_composure": (2.25, 0.0, 20, 0.6),
    "pass_accuracy_catch_kick_accuracy": (2.7, 0.5, 11, 0.6),
    "secure_breaktackle_blocking_tackle": (2.25, 1.0, 10, 0.6),
    "routes_passrush_coverage": (2.7, 1.0, 10, 0.6),
}
GROWTH_YEARS = 5
SPREAD = 0.35
POSITIONS = ("QB", "K", "P", "WR", "CB", "FS", "SS", "RB", "FB", "TE", "OLB", "ILB", "C", "G", "T", "DT", "DE")

RETAIL_CURVES_SHA256 = "18a4e12ff50afebd2cd2d59c69e4fe3bbdc62ab17c77f23a1ab6eff39f30b7e2"
RETAIL_WEIGHTS_SHA256 = "948aabb60b82c837c423e786ea56ea032dfcd5b3f02e3e548953666bba7a736f"
UNKNOWN_TABLES = ("The player development tables on this disc are neither the original game's nor ones this editor wrote. "
                  "Start from your original game disc.")
REVISION_SHAPES = {"b81": SHAPE, "b780": PREVIOUS_SHAPE}
# What it takes to undo our own change on a disc that already has it: where our rounding made two or three values equal, which
# one it was (one base-3 digit each), and how far our spread moved each of the 162 weights. This is not the original data and
# gives nothing without the disc; rounding_notes makes it, and the result must have the original's SHA-256.
ROUNDING_NOTES: dict[str, tuple[str, str]] = {
    "b81": (
        "JwugwGAVgbuXMALe+bTpytvalYbBgCpI78JUxh0two9WUis2OEdBPjpFsc5viKLO5ZLleMp33QRfR/Qu7ll3fwIFL0faIxYe7t/49pxVZlof+D"
        "2ORh/AYFPSI0hLK2OnCc87ABSnvxYzT2BRVYO9ziplF5te1uaGrL55ZS3CKEKaF6Ko8uQhnPACOpPZQXwYRJoyHWjtmvR9Xy4AJ+Ypz+kDAPab"
        "DuIQ+WciBXC5Ok9NNgJk+vgT9OecLlHwbHmRXl4K69r6r8b6NEyMnylJNXDgUBT/7W1d3lek7S9tXC6MQJe5E9lqAE9YRvxwyIXWnaAUovG9Ql"
        "GogW49Iayz4lNuf4pj5NLnVqg8uvy+eKbSSmV/Yo45RogKGaTt75J127IzfjVb43Sy0UMbCnW7n9X3wVRu/xtbM0xRsemFHSumlmw7jtm5w0Jw"
        "z2+UuLdJVFvenp6kaAm0GEqXP+46oFSbnb1oo83UIAhhMC74c5fU1obPw0qP/Cyl54Tluew7FUadcT7he/M27eBuPQOtkTJ23KgpISSLAJ76B7"
        "6TDNui/3l/yLGLaNQej3Jmi5xmdI4DpK0fawewjmAOYAFz5kl/wOFZWBmyfduLnUIl4K1eJbTu+Oowpyj0u7HMfN2G7Z8XbgJMJ9zDG+7apH9g"
        "+M2i7i3L0GwNbU0fr2B3+ugA8l1cUpd0TWEM9+33X1krVsPGE1YHM7nvXHwgpwa2FMasC1KeX87DmlCJp5o5fqvo2ktFvwPyg/zIX3MdMTjZdj"
        "vlzJPWI2DHVocDre30ZvgK5QpCenzlOVfeMQSaFOzwtOYJof/8Oc78uh3cd2aXlkBpCwwM+e20E9cOkDF2sbJoZuBFBlhLz6W63Vxs5unSundN"
        "ouvjVNN/DzLXLnXNqTy/uj84NZKT0hk0IO+rX5BHdZVQbsIeKgS0NvswghM6Jm1xSlQrKSJ0NS87kAcBRf9imb+v3401eZQ1w/TQUc3mzr5a6Y"
        "sCGMxPy4WQJv9D21EEfJbmZp1O4WtygtndazF+tBb2eU+nwMfaV6fPkTFas7RFcSzo7758azieNfCuq+IuFcuOK+Kux6nSO96L4z9Lv9QsXMUc"
        "G1miBDvsrvOFQt87L1PapKGRdOePOebQpJZCxRMEbRIeAcw5zBNn9JilaeAakIKqckHcsQt4F4oEC0w+8YoCIeuJ6R8VHu9LxakdZE5N1vGh8k"
        "1Vg5+wEJE7QWzBgXZxf3RrTqxRAQpKnjNJaazEUpYNfWGltxj0I4NIPtcwHg6YC84LZGXPK5dKYvBOidC5YXhhUNUMxtSewtt8YYt/mtDb59Ou"
        "kFsGAol0CfoTBgA=",
        "Af7///3+Av4A/wQFA/kB+QgCBPgB/gMCBP4A/wACBP0A//7//wAB/v3+/v0B/wsBBAH++AMCBPgB/gMCAQAB/gQF//4AAP39//0A/wUDAv4B//"
        "7//wMB/wf//f0AAf7/BAAB/gQC/v4A//3/A/4AAP7//v3//wYDBAkBAfb7BAT/AfYCBPgBAQf7/gD//v3/BP4B/wUC/v4A//39BP4B/wQF"),
    "b780": (
        "Rnlq/+BfMURKM3kPBFxbsR+zL1OEAw00+yIEvLmT6qtzf452FoCSGlnN0j7PDojsUvoCTdIzP7tCsrPX5bK1k9SMNzF7Tfe+Tv99qCQJ91TRq2"
        "V4c1RiSiqH0GTVdknBDuekm34XzTRNfbjt9+YRIlsI/qKVeOpsjAi1fEWlDG+1RNkr/XNski9wafIROJ/k/Z0hFI+TSLyUurMinTxs17pXBP25"
        "wcQk2Zf1ScXdUlrEeTSMYPSR8m7wfkrx/mksEPDPRq21HMp+BT+GPz1usyTXW8JVwSr5ec90X43vm4ig988xyVzq59wAf22xNfaqdhQuSbeizh"
        "8uvjqygWHFaFgQKPGvEfi9emiK2AV1FgCjuaENtY3DdHqPOqMRm5SrjwQg2QlZpF4A",
        "Af7///3+Av4A/wQFA/kB+QgCBPgB/gMCBP4A/wACBP0A//7//wAB/v3+/v0B/wsBBAH++AMCBPgB/gMCAQABBAb9//4AAP39//0A/wUDAv4B//"
        "7//wMB/wf//f0AAf7/BAAB/gQC/v4A//3/A/4AAP7//v3//wYDBAQB/v77BAT/AfYCBPgBAQf7/gD//v3/BP4B/wUC/v4A//39BP4B/wQF"),
}


class ProgressionError(ValueError):
    """The progression patch cannot be applied to this executable."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ProgressionError(message)


# ---------------------------------------------------------------- the original tables
def _changed(year: int, first: int, value: int, family: str, shape: Mapping[str, tuple],
             growth_scale: float = 1.0, decline_scale: float = 1.0) -> int:
    """One curve value after the reshape: year 0 untouched, a growth ramp over years 1..GROWTH_YEARS, a steeper decline
    after the family's age."""
    if not year:
        return value
    growth, decline, after, *rest = shape[family]
    keep = rest[0] if rest else 1.0               # b779-rf3: share of the retail curve's own change that is kept
    ramp = growth * growth_scale * min(year, GROWTH_YEARS) / GROWTH_YEARS
    slide = decline * decline_scale * max(0, year - after)
    return _clamp8(first + (value - first) * keep + ramp - slide)


def _undo_curves(blob: bytes, revision: str, choices: list[int] | None = None) -> tuple[bytes, list[list[int]]]:
    """The curves before the reshape. Where rounding made up to three values equal, ``choices`` says which one it was, in
    order (None: always the first); also returns the possible values of each such place."""
    shape = REVISION_SHAPES[revision]
    out, open_places = bytearray(blob), []
    for family, va, count in TABLES:
        for at in range(va - CURVES_VA, va - CURVES_VA + count * CURVE_LEN, CURVE_LEN):
            curve = struct.unpack("<21b", blob[at:at + CURVE_LEN])
            for year in range(1, CURVE_LEN):
                found = [v for v in range(-128, 128) if _changed(year, curve[0], v, family, shape) == curve[year]]
                _require(bool(found), "a curve value this editor did not write")
                pick = 0
                if len(found) > 1:
                    pick = choices[len(open_places)] if choices is not None else 0
                    open_places.append(found)
                _require(pick < len(found), "a curve value this editor did not write")
                out[at + year] = found[pick] & 0xFF
    return bytes(out), open_places


def rounding_notes(curves: bytes, weights: bytes, profiles: bytes, revision: str) -> tuple[str, str]:
    """How the two entries of ROUNDING_NOTES for a revision are made, from the original tables."""
    shape = REVISION_SHAPES[revision]
    new_curves, new_weights = patched_tables((curves, weights), profiles, shape=shape)
    _blob, places = _undo_curves(new_curves, revision)
    values = [v for family, va, count in TABLES for at in range(va - CURVES_VA, va - CURVES_VA + count * CURVE_LEN, CURVE_LEN)
              for year in range(1, CURVE_LEN)
              for v in [struct.unpack_from("<b", curves, at + year)[0]]
              if len([x for x in range(-128, 128) if _changed(year, struct.unpack_from("<b", curves, at)[0], x, family, shape)
                      == struct.unpack_from("<b", new_curves, at + year)[0]]) > 1]
    number = 0
    for found, value in reversed(list(zip(places, values, strict=True))):
        number = number * 3 + found.index(value)
    size = (3 ** len(places) - 1).bit_length() // 8 + 1
    steps = bytes((new_weights[i * 8 + 6] - weights[i * 8 + 6]) & 0xFF for i in range(WEIGHT_ROWS))
    return base64.b64encode(number.to_bytes(size, "little")).decode(), base64.b64encode(steps).decode()


@lru_cache(maxsize=8)
def _original_curves(blob: bytes) -> bytes:
    if hashlib.sha256(blob).hexdigest() == RETAIL_CURVES_SHA256:
        return blob
    for revision, (notes, _steps) in ROUNDING_NOTES.items():
        number = int.from_bytes(base64.b64decode(notes), "little")
        choices = []
        for _ in range(CURVES_SIZE):
            number, pick = divmod(number, 3)
            choices.append(pick)
        try:
            found, _places = _undo_curves(blob, revision, choices)
        except ProgressionError:
            continue
        if hashlib.sha256(found).hexdigest() == RETAIL_CURVES_SHA256:
            return found
    raise ProgressionError(UNKNOWN_TABLES)


@lru_cache(maxsize=8)
def _original_weights(blob: bytes) -> bytes:
    if hashlib.sha256(blob).hexdigest() == RETAIL_WEIGHTS_SHA256:
        return blob
    for _notes, steps in ROUNDING_NOTES.values():
        found = bytearray(blob)
        for i, step in enumerate(base64.b64decode(steps)):
            found[i * 8 + 6] = (found[i * 8 + 6] - step) & 0xFF
        if hashlib.sha256(found).hexdigest() == RETAIL_WEIGHTS_SHA256:
            return bytes(found)
    raise ProgressionError(UNKNOWN_TABLES)


def original_tables(payload: bytes) -> tuple[bytes, bytes]:
    """The original game's curves and weights, from this executable: as they are on an untouched disc, or with our own change
    taken back on a disc an earlier or the current beta was built onto. Either way they must have the original's SHA-256;
    anything else raises, so nothing is ever calculated from tables somebody else changed."""
    curves, weights = _offset(payload, CURVES_VA), _offset(payload, WEIGHTS_VA)
    return _original_curves(payload[curves:curves + CURVES_SIZE]), _original_weights(payload[weights:weights + WEIGHTS_SIZE])


# ---------------------------------------------------------------- decoding
def decode_curves(blob: bytes) -> dict[str, list[list[int]]]:
    """family -> list of 21-entry signed curves."""

    out: dict[str, list[list[int]]] = {}
    for family, va, count in TABLES:
        base = va - CURVES_VA
        out[family] = [list(struct.unpack("<21b", blob[base + i * CURVE_LEN: base + (i + 1) * CURVE_LEN]))
                       for i in range(count)]
    return out


def decode_weights(blob: bytes) -> list[dict[str, int]]:
    rows = []
    for i in range(WEIGHT_ROWS):
        pos, profile, sub, weight, pad = struct.unpack_from("<IBBBB", blob, i * 8)
        rows.append({"position": pos, "profile": profile, "sub": sub, "weight": weight})
    return rows


def _encode_curves(tables: Mapping[str, list[list[int]]], retail: bytes) -> bytes:
    buf = bytearray(retail)                  # keeps the padding bytes between tables
    for family, va, count in TABLES:
        base = va - CURVES_VA
        for i, curve in enumerate(tables[family]):
            _require(len(curve) == CURVE_LEN, "curve length")
            buf[base + i * CURVE_LEN: base + (i + 1) * CURVE_LEN] = struct.pack("<21b", *curve)
    return bytes(buf)


def _encode_weights(rows: list[dict[str, int]], retail: bytes) -> bytes:
    buf = bytearray(retail)
    for i, row in enumerate(rows):
        buf[i * 8 + 6] = row["weight"]
    return bytes(buf)


# ---------------------------------------------------------------- the transform
def _clamp8(value: float) -> int:
    return max(-127, min(127, int(round(value))))


def reshape_curve(curve: list[int], family: str, growth_scale: float = 1.0, decline_scale: float = 1.0,
                  shape: Mapping[str, tuple] | None = None) -> list[int]:
    """Year 0 untouched; a growth ramp over years 1..GROWTH_YEARS; steeper decline after the family's age."""

    return [_changed(year, curve[0], value, family, shape or SHAPE, growth_scale, decline_scale)
            for year, value in enumerate(curve)]


def reshape_curves(tables: Mapping[str, list[list[int]]], growth_scale: float = 1.0,
                   decline_scale: float = 1.0, shape: Mapping[str, tuple] | None = None) -> dict[str, list[list[int]]]:
    return {family: [reshape_curve(c, family, growth_scale, decline_scale, shape) for c in curves]
            for family, curves in tables.items()}


def _row_growth(profile_row: bytes, tables: Mapping[str, list[list[int]]]) -> float:
    """How much this archetype gains from rookie year to year 6, summed over the ten families."""

    total = 0.0
    for family_index, (family, _va, count) in enumerate(TABLES):
        idx = profile_row[6 + family_index]
        if idx < count:
            curve = tables[family][idx]
            total += curve[6] - curve[0]
    return total


def spread_weights(rows: list[dict[str, int]], profiles: bytes, tables: Mapping[str, list[list[int]]],
                   spread: float = SPREAD) -> list[dict[str, int]]:
    """Move weight from the middle archetypes to the two best- and two worst-developing ones per
    position, keeping every position's total exactly (the game draws ``rand % total``)."""

    out = [dict(r) for r in rows]
    by_pos: dict[int, list[int]] = {}
    for i, row in enumerate(out):
        by_pos.setdefault(row["position"], []).append(i)
    profile_rows = {(struct.unpack_from("<I", profiles, k * 16)[0], profiles[k * 16 + 4], profiles[k * 16 + 5]):
                    profiles[k * 16: k * 16 + 16] for k in range(WEIGHT_ROWS)}
    for pos, idxs in by_pos.items():
        total = sum(out[i]["weight"] for i in idxs)
        growth = {}
        for i in idxs:
            key = (pos, out[i]["profile"], out[i]["sub"])
            growth[i] = _row_growth(profile_rows[key], tables) if key in profile_rows else 0.0
        order = sorted(idxs, key=lambda i: growth[i])
        n = len(order)
        extremes = set(order[:2]) | set(order[-2:]) if n >= 6 else set(order[:1]) | set(order[-1:])
        scaled = {}
        for i in idxs:
            factor = (1.0 + spread) if i in extremes else (1.0 - spread * len(extremes) / max(1, n - len(extremes)))
            scaled[i] = max(1.0, out[i]["weight"] * factor)
        weights = {i: max(1, int(round(scaled[i]))) for i in idxs}
        diff = total - sum(weights.values())
        biggest = max(idxs, key=lambda i: weights[i])
        weights[biggest] = max(1, weights[biggest] + diff)
        _require(sum(weights.values()) == total, "weight total drifted")
        for i in idxs:
            out[i]["weight"] = weights[i]
    return out


def patched_tables(original: tuple[bytes, bytes], payload_profiles: bytes | None = None, growth_scale: float = 1.0,
                   decline_scale: float = 1.0, spread: float = SPREAD,
                   shape: Mapping[str, tuple] | None = None) -> tuple[bytes, bytes]:
    """The two replacement blobs (curves, weights) derived from the original ones (``original_tables``)."""

    retail_c, retail_w = original
    tables = reshape_curves(decode_curves(retail_c), growth_scale, decline_scale, shape)
    curves = _encode_curves(tables, retail_c)
    if payload_profiles is None:
        weights = retail_w
    else:
        weights = _encode_weights(spread_weights(decode_weights(retail_w), payload_profiles, tables, spread), retail_w)
    return curves, weights


# ---------------------------------------------------------------- b778 pg1: NFL career arcs (native layer)
# 10/22: running backs decline sooner unless they are generational, quarterbacks later; young quarterbacks
# swing more; every other position follows its NFL curve.
#
# Retail facts this layer builds on (static disassembly of the USA executable, b778 pg1):
# * Aging 0xE63F0 (Preseason, every allocated player, 0x2485C7) adds curve[new] - curve[old] per rating through
#   0xE5890; the curves are shared by every position (the profile table only picks which curve), so a position's
#   aging cannot be set by the curve data alone without changing draft-day ratings (curve[0]).
# * Right after the aging loop the Preseason calls 0x2BE0F0 (0x2485D6, ecx = 1 = last season). It rates every
#   team roster player's last season from one or two stat totals (0x14EF20) into a FORM level 0..3 (young players,
#   years pro < 3: 1..3; veterans 0..2, a level of 2+ never falls below the old one) and moves the ratings by
#   mini-curve[new] - mini-curve[old] through 0xE63B0 (0x4F27A4: mental -1/0/0/+1, skill -2/0/+1/+2, physical
#   -3/0/+1/+3). So retail already punishes a veteran quarterback's down year (< 1,000 yards: level 0, -2 on
#   every skill) and a rookie quarterback's level cannot drop.
# * Retirement 0x2BCF90: delta = years pro - base[position] (0xACEDE0) adjusted by overall, rand < P[delta] x Y.
#
# What this layer changes (everything in place; no allocator bytes):
# * base[position] for retirement: NFL career lengths (nflverse draft_picks 1994-2013, see b778_pg1 report).
# * 0x2BE0F0 is rewritten table-driven in its own 1,216 bytes. Every position except QB keeps the retail rule
#   exactly (same stat fields and thresholds, PERF_RULES). Quarterbacks are rated by adjusted yards per attempt
#   ((yards + 20 TD - 45 INT) / attempts, 150+ attempts) against the league's qualifying quarterbacks: young
#   quarterbacks (years pro <= 4) move freely 0..3, a veteran's level never drops (no regression after a down
#   year), and a quarterback's form moves his skills more (QB_MINI) but not his speed.
# * The aging call 0xE5890 inside 0xE63F0 (0xE6488) goes through AGING_EXT: after the curve it adds the position
#   class's yearly change dd[class][group][years pro] (D_TARGET minus the mean of the installed curves, so each
#   position's MEAN follows the NFL-shaped target while every archetype keeps its own deviation). A running back
#   who produced 1,200+ (1,600+) scrimmage yards last season ages on the curve of a back one (two) years
#   younger. The same routine runs for the Player Progress screen's "Previously" (0x365B94 un-ages with
#   (y, y-1)), and the adjustment is symmetric in old/new, so that screen stays exact.
# Weekly preparation boosts are per game (0x2AC4E0/0x2AB840) and gone by the Preseason, so nothing here captures
# them. Deterministic: no random numbers are drawn.

PERF_VA = 0x002BE0F0
PERF_SIZE = 0x4C0                 # the retail routine, its two jump tables and the 4 padding bytes up to 0x2BE5B0
RETAIL_PERF_SHA256 = "eecc32ae4cd9ec1f82a34f2d1e9e673c222f69fab4454680c0b3f8346727492b"
AGING_CALL_VA = 0x000E6488        # call 0xE5890 inside the aging routine 0xE63F0
RETAIL_AGING_CALL = bytes.fromhex("e803f4ffff")
MINI_LOAD_VA = 0x000E63C8         # mov ecx, [esi+4]; mov dl, al inside the form routine 0xE63B0
RETAIL_MINI_LOAD = bytes.fromhex("8b4e048ad0")
RETIRE_BASE_VA = 0x00ACEDE0       # .data: u32 per position, retirement base years
RETAIL_RETIRE_BASE = (13, 12, 10, 9, 8, 8, 8, 8, 8, 8, 8, 8, 11, 10, 10, 10, 10)
# QB K P WR CB FS SS RB FB TE OLB ILB C G T DT DE.  NFL: a typical starter (overall .7-.8, -2) retires around
# base + 2 years pro (rookie = 1), a star (.9+, -5) around base + 5; see the report for the nflverse numbers.
PREVIOUS_NFL_RETIRE_BASE = (14, 14, 14, 8, 7, 8, 8, 6, 7, 9, 8, 8, 11, 10, 10, 9, 9)
# b81 league-aging: position ages (base + 24) QB 36, K/P 37, HB 29, CB/S/G/T 30, WR/FB 31, TE/LB/C/DT/DE 32. Scored with
# the rest of the b81 rule on the CPU starters of ten stored seasons: 3 / 10 / 17 / 27 % a year at coming-season ages
# 29-30 / 31-32 / 33-34 / 35-36 (the installed rule 0 / 1 / 4 / 9; real NFL starters' career ends 8 / 14 / 22 / 28,
# cuts included), by group at 31-36 QB 0-5, WR 8-33, OL 11-31, DB 16-38 (real QB 0-8, WR 9-33, OL 18-36, DB 19-36).
NFL_RETIRE_BASE = (12, 13, 13, 7, 6, 6, 6, 5, 7, 8, 8, 8, 8, 6, 6, 8, 8)
FN_AGING_CURVE, FN_FORM, FN_STAT_AGO = 0x000E5890, 0x000E63B0, 0x0014EF20
FN_TEAM_COUNT, FN_TEAM = 0x000C4BE0, 0x000C4C50
GUARDS = (  # retail code this layer calls or hooks; own edits are masked back to retail before hashing
    (0x000E63F0, 0xD5, "1639496f8a03fed199f0f1498d1612ed2a14abdb4b3c1f26d33aa8d8835c0614"),   # aging
    (0x000E63B0, 0x3E, "e76263138ee17d2c920dc253548e39362febdeb003522d9326299be57b6570c3"),   # form
    (0x000E5890, 0x3F, "1e8df0bc09d2af3916e37414d97a1d6a01450665f935280143ec70cc4e05d1ef"),   # curve step
    (0x0014EF20, 0x2A, "53e747dc5d477f71877fd3aadb5ab58627b629c061d4c54696d6c2d3ec4b22d3"),   # stat, seasons ago
    (0x000C4BE0, 0x1C, "2ab6d0df54e0fe9f355845269a30ce1774673fec28ee026ab01af7c486deab2d"),   # team count
    (0x000C4C50, 0x40, "806522d001c6ac072bbb5a6f9ff61bd8e12f55eef0e4d213f5c31ed37c4f2360"),   # team pointer
    # b780 b4-economy: what the rewritten retirement decision calls
    (0x0013E3A0, 0x3F, "1fefda8af6b4c61a053374b9697746aabc23b358dcff4fea12541ef190740cba"),   # career-ending injury
    (0x000E5FE0, 0x0A, "b63535e79c6aa5d77d5db0683bfb5dcf73109d285105d2ed2330491364dd3614"),   # contract value
    (0x0014EF00, 0x1A, "2a00b2097c61a841e096fa227ec9ba5cfacaebcbfa4548f060a20284a4b880a2"),   # stat, this season
    (0x002485B6, 0x2A, "5c9e84140c1ac6e4bea4c6d493c6ed9d5f846f117316bf36df927fd94bca0631"),   # Preseason calls
)
POS = {name: i for i, name in enumerate(POSITIONS)}
# Retail form rule per position: (stat field, second field or None, young (high, low), veteran (high, low)).
# young: level = 1 + [v > high] + [v > low];  veteran: level = 1 + [v > high] - [v < low], and a level of 2 or 3
# keeps a higher old level.  Read from the jump tables 0x2BE524 (years pro < 3) and 0x2BE568.
PREVIOUS_PERF_RULES = {
    "QB": (8, None, (2500, 2000), (2500, 1000)), "K": (0x43, 0x41, (10, 7), (7, 3)), "P": (0x22, None, (25, 20), (21, 10)),
    "WR": (13, None, (800, 500), (600, 200)), "CB": (10, None, (3, 2), (2, 1)), "FS": (0x12, None, (78, 49), (69, 30)),
    "SS": (0x12, None, (78, 49), (69, 30)), "RB": (2, None, (800, 500), (700, 200)), "FB": (13, None, (99, 49), (79, 20)),
    "TE": (13, None, (450, 200), (300, 75)), "OLB": (0x12, None, (89, 49), (69, 30)), "ILB": (0x12, None, (89, 49), (69, 30)),
    "C": (0, None, (15, 11), (13, 6)), "G": (0, None, (15, 11), (13, 6)), "T": (0, None, (15, 11), (13, 6)),
    "DT": (0x13, None, (9, 5), (7, 2)), "DE": (0, None, (14, 7), (9, 3)),
}
# b81 #47i: veteran RB high threshold raised 700 -> 1300 (low 200 -> 400) so an average 30-year-old back (~850 rush yds)
# no longer receives a +2/+3 form skill upgrade that cancels his age-31 decline (L6/L7).
PERF_RULES = {**PREVIOUS_PERF_RULES, "RB": (2, None, (800, 500), (1300, 400))}
# hf812: the rule compares a season's totals, so a star who was hurt for most of it fell from level 2 or 3 to 0 at the next
# Preseason: 6 to 7 overall points on top of his aging (player report, 1/1: "drop off 10-15 overall points when coming back").
# Who played fewer than ABSENT_GAMES games now falls by one level at most (about 2 points), and a normal season brings it back.
# ``build_choices.ABSENT_FORM_RULE`` False leaves the rule out: the code of beta 81.1.
ABSENT_GAMES = 14
QB_MIN_ATTEMPTS = 150
CLUB_TEAMS = 32                   # the league average counts the 32 clubs (not the classic, Pro Bowl or NFL lists)
QB_YOUNG_MAX_YEARS = 4            # years pro after the rollover: seasons 1..3 just completed
QB_LEVEL_EDGES = (-8, 3, 12)      # adjusted yards per attempt x10 above the league: level 0 below -0.8, 3 from +1.2
# QB form mini-curves, laid out like the retail ones at 0x4F27A4 (mental-ish, skill, physical) for levels 0..3
QB_MINI = ((-3, 0, 1, 3), (-5, 0, 2, 5), (0, 0, 0, 0))
# b81 league-aging:
# 1,200 scrimmage yards was reached by half of the 28-30-year-old CPU halfback starters, so the "generational" exception
# had become the rule; halfback starters aged
# 29+ were 22 % of all (real 8-10 %). Now 1,800 (one year younger) and 2,100 (two).
PREVIOUS_RB_PRODUCTION_SHIFT = (1200, 1600)
RB_PRODUCTION_SHIFT = (1800, 2100)
# Quarterbacks' non-physical ratings (accuracy, reads, arm, consistency, composure...): the yearly change is at least
# -1 until years pro 12 (age about 33), -2 at 13-14 (ages 34-35) and -3 from 15 (age 36+; b81 #47i: previous (17, 18)
# clamped decline to -1 through age 37, stalling L5 QB 34-36 at -0.65 and L1 QB1 33+ at 51.6%). Physical ratings age by the table.
PREVIOUS_QB_CAP_STEP_YEARS = (17, 18)
QB_CAP_STEP_YEARS = (13, 15)

CLASSES = ("QB", "KP", "WR", "CB", "S", "RB", "FB", "TE", "LB", "OL", "DL")
CLASS_OF = {"QB": "QB", "K": "KP", "P": "KP", "WR": "WR", "CB": "CB", "FS": "S", "SS": "S", "RB": "RB", "FB": "FB",
            "TE": "TE", "OLB": "LB", "ILB": "LB", "C": "OL", "G": "OL", "T": "OL", "DT": "DL", "DE": "DL"}
GROUPS = ("physical", "skill")   # speed/agility/stamina/durability; strength/jump/arm/kick power and the skills
GROUP_OF_FAMILY = (0, 1, 0, 2, 2, 2, 2, 1, 1, 1)   # family byte 0..9 of a rating entry; 2 = untouched (mental)
DD_FIRST_YEAR = 4                 # dd is zero before years pro 4 (age 25 on the b81 clock) for every class; stored from here
DD_BYTES = (CURVE_LEN - DD_FIRST_YEAR + 1) // 2   # 17 nibbles per class/group curve
# The NFL-shaped MEAN change per year (rating points) by age a (the change from the season at age a to the next),
# per class and group; before the first age the installed curves alone decide (growth years).  Age of the season
# at years pro y is about 21 + y, so the change applied at the rollover to years pro y is the one at age 20 + y.
# Shapes from nflverse snap counts 2013-2025 and stats 2000-2025 (delta method; report b778_pg1).
PREVIOUS_D_TARGET = {
    "QB": ({27: -1, 30: -2}, {27: 0, 36: -1, 37: -2, 38: -3}),
    "KP": ({29: -1}, {27: 0, 35: -0.5, 37: -1.5}),
    "RB": ({24: -1, 26: -1.5, 27: -2, 28: -2.5, 29: -3, 31: -4}, {26: -0.5, 27: -1, 28: -1.5, 29: -2}),
    "FB": ({27: -1, 29: -2, 31: -3}, {29: -1}),
    "WR": ({26: -0.5, 27: -1.5, 29: -2, 31: -3}, {28: -0.5, 30: -1.5, 32: -2}),
    "CB": ({26: -1, 27: -1.5, 28: -2.5, 29: -3, 30: -4}, {28: -1, 30: -2}),
    "S": ({27: -1, 28: -1.5, 29: -2.5, 30: -3}, {29: -1, 31: -2}),
    "TE": ({27: -1, 29: -1.5, 31: -2.5}, {29: -0.5, 31: -1.5, 33: -2}),
    "LB": ({26: -1, 28: -2, 30: -3}, {28: -1, 30: -1.5, 31: -2}),
    "OL": ({28: -1, 31: -2}, {29: 0, 31: -1, 33: -2}),
    "DL": ({27: -1, 29: -1.5, 31: -2.5}, {29: -0.5, 31: -1.5, 33: -2}),
}
PREVIOUS_AGE_AT_YEAR = 20
# b81 league-aging: the real 2026 rookies are 22.76 on 1 September of their rookie season (years pro 1), so a season at
# years pro y is about age 21.8 + y and the change applied at the rollover to years pro y is the NFL change at age
# 21 + y (it was 20 + y: every position aged a year late, generated men nearly two). On that clock: skill growth is
# capped from 25 (0 or +0.5 for a year, then 0) where the shared curves still added +1 to +2 a season; quarterbacks
# grow +1.5 a season at 25-28 (generated QBs gained +7 in five seasons and never reached the QB1 line) and slide gently
# from 34 (NFL: about -0.2 ANY/A a year 29-35, a cliff from 37); backs turn a year earlier (real backs' scrimmage per
# game peaks at 22-23 and falls every year from 24).
# Retune r1 (the paired ten-season calibration, roots 68001-68004 against the stored 8b180ed5 arm, league-aging
# out/paired-r0): starters' means by 2035 against 2026 moved HB -7.6, DB -4.7, TE -3.8 (declining a year too early twice:
# the clock and the table), OL +4.6 (a five-year plateau). Backs keep b780's years-pro placement (labels a year later on
# the new clock), corners, safeties and tight ends slide a year later on the physical side; linemen slide from 29.
# b81 #47 (combined judge RR7): kickers' and punters' physical group (speed, agility, stamina, Durability) holds from 25
# to 34 and slides with their skills from 35 (was: the shared curves' -1.1 a year from 26, then -1 a year from 29). In
# ten seasons the CPU starting kickers' Durability fell 86 -> 81 (real ids 86 -> 77), and with it kicker injury onsets
# rose 1.4 -> 1.8 per 100 starter-games (band 0.95-1.55, real NFL 1.52): K and P sit outside the stability factor, and
# a kicker's injury weight follows his Durability. PREVIOUS_B81_D_TARGET is the table before #47 (read as legacy).
# b81 #47b (the #47 ten-season check, 8 roots): late seasons still had 12.3 4,000-yard passers a year (band 6-10.5) and
# 253 opening QB yards (232-248), with the league's top-32 QBs +1.7 by 2035 and +1.9 already by 2030, when only 4.6 of
# them were generated: real quarterbacks' growth. Quarterbacks now grow +1.0 a season at 25-28 (was +1.5) and slide from
# 33 (was 34). Offensive linemen still drifted +3.5 (sacks 2.18 against 2.23-2.53; centres and guards 28 of the 63 men
# at 100 a league): their skills hold at 25-27 (was +0.5) and slide half a point a year earlier at every step (-0.5 from
# 28, -1 from 30, -1.5 from 32, -2 from 33). Linebackers drifted +5.4 (ILB 8 of the men at 100): their skills slide from
# 25 (-0.5, -1 from 27; was 0, then -1 from 28). Growth in years pro 1-3 is the shared curves' (dd starts at years pro 4).
# PREVIOUS_B81_47_D_TARGET is #47's table (07be9fc13, the RC1 executables), read as legacy.
PREVIOUS_B81_D_TARGET = {
    "QB": ({27: -1, 30: -2}, {25: 1.5, 29: 0, 34: -0.5, 36: -1, 37: -2, 38: -3}),
    "KP": ({29: -1}, {27: 0, 35: -0.5, 37: -1.5}),
}
PREVIOUS_B81_47_D_TARGET = {
    "QB": ({27: -1, 30: -2}, {25: 1.5, 29: 0, 34: -0.5, 36: -1, 37: -2, 38: -3}),
    "LB": ({26: -1, 28: -2, 30: -3}, {25: 0, 28: -1, 30: -1.5, 31: -2}),
    "OL": ({28: -1, 30: -1.5, 31: -2}, {25: 0.5, 27: 0, 29: -0.5, 31: -1, 33: -2}),
}
PREVIOUS_B81_47B_D_TARGET = {
    "QB": ({27: -1, 30: -2}, {25: 1.0, 29: 0, 33: -0.5, 36: -1, 37: -2, 38: -3}),
    "KP": ({25: 0, 35: -0.5, 37: -1.5}, {27: 0, 35: -0.5, 37: -1.5}),
    "RB": ({25: -1, 27: -1.5, 28: -2, 29: -2.5, 30: -3, 32: -4}, {27: -0.5, 28: -1, 29: -1.5, 30: -2}),
    "FB": ({27: -1, 29: -2, 31: -3}, {29: -1}),
    "WR": ({26: -0.5, 27: -1.5, 29: -2, 31: -3}, {25: 0, 28: -0.5, 30: -1.5, 32: -2}),
    "CB": ({27: -1, 28: -1.5, 29: -2.5, 30: -3, 31: -4}, {25: 0.5, 27: 0, 29: -1, 31: -2}),
    "S": ({28: -1, 29: -1.5, 30: -2.5, 31: -3}, {25: 0.5, 27: 0, 30: -1, 32: -2}),
    "TE": ({28: -1, 30: -1.5, 32: -2.5}, {25: 0.5, 27: 0, 30: -0.5, 32: -1.5, 34: -2}),
    "LB": ({26: -1, 28: -2, 30: -3}, {25: -0.5, 27: -1, 30: -1.5, 31: -2}),
    "OL": ({28: -1, 30: -1.5, 31: -2}, {25: 0, 28: -0.5, 30: -1, 32: -1.5, 33: -2}),
    "DL": ({27: -1, 29: -1.5, 31: -2.5}, {25: 0.5, 26: 0, 29: -0.5, 31: -1.5, 33: -2}),
}
# b81 #47i: QB skill trimmed (+0.5 at 25-27, flat 28-29, -0.5 at 30, -1.0 at 33, -1.5 at 34, -2.5 at 36) and RB steepened
# from age 26 through 31+ (with PERF_RULES RB vet high=1300). Pinned as b81_47i so e11e739ea images upgrade in place.
PREVIOUS_B81_47I_D_TARGET = {
    **PREVIOUS_B81_47B_D_TARGET,
    "QB": ({27: -1, 30: -2}, {25: 0.5, 28: 0, 30: -0.5, 33: -1.0, 34: -1.5, 36: -2.5, 37: -3.5}),
    "RB": ({25: -1.0, 26: -1.5, 27: -2.0, 28: -3.0, 29: -4.0, 30: -5.0, 31: -6.0},
           {25: -0.5, 26: -0.5, 27: -1.0, 28: -1.5, 29: -2.5, 30: -3.5, 31: -4.5}),
}
# b81 #47j (pilot47i calibration): pinned as b81_47j so 76732e422 images upgrade in place.
PREVIOUS_B81_47J_D_TARGET = {
    **PREVIOUS_B81_47B_D_TARGET,
    "QB": ({27: -1, 30: -2}, {25: 0.75, 29: 0, 32: -0.5, 33: -1.0, 34: -1.5, 36: -2.5, 37: -3.5}),
    "RB": ({25: -0.5, 26: -1.0, 27: -1.5, 28: -2.5, 29: -3.5, 30: -4.5, 31: -5.5},
           {27: -0.5, 28: -1.0, 29: -2.0, 30: -3.0, 31: -4.0}),
}
# b81 #47k (pilot47j review fixes): pinned as b81_47k so a7b6cf51c images upgrade in place.
PREVIOUS_B81_47K_D_TARGET = {
    **PREVIOUS_B81_47B_D_TARGET,
    "QB": ({27: -1, 30: -2}, {25: 0.5, 29: 0, 31: -0.5, 32: -1.0, 34: -1.5, 36: -2.5, 37: -3.5}),
    "TE": ({28: -1, 30: -1.5, 32: -2.5}, {25: 0, 27: -0.5, 29: -1.0, 31: -1.5, 33: -2.0}),
    "RB": ({25: -0.75, 26: -1.5, 27: -1.75, 28: -2.75, 29: -3.75, 30: -4.75, 31: -5.75},
           {25: 0.0, 26: -0.5, 27: -1.0, 28: -1.5, 29: -2.5, 30: -3.5, 31: -4.5}),
}
# b81 #47k2 (c37860714): pinned as b81_47k2 so c37860714 images upgrade in place.
PREVIOUS_B81_47K2_D_TARGET = {
    **PREVIOUS_B81_47B_D_TARGET,
    "QB": ({27: -1, 30: -2}, {25: 0.5, 28: 0, 31: 0, 33: -0.5, 34: -1.5, 36: -2.5, 37: -3.5}),
    "TE": ({28: -1, 30: -1.5, 32: -2.5}, {25: 0.5, 27: 0, 29: -0.5, 31: -1.0, 32: -1.5, 34: -2.0}),
    "RB": ({25: -1.0, 26: -1.5, 27: -1.5, 28: -2.5, 29: -3.5, 30: -5.0, 31: -6.0},
           {25: -0.5, 26: -0.5, 27: -0.5, 28: -1.0, 29: -2.0, 30: -3.5, 31: -4.5}),
}
# b81 #47k3 (final #47k retune on top of c37860714): remove QB yp=11/12 (+1 dd) bumps that drove 2029-2030
# L2 QB +2.2/+2.6 (8x10) while keeping 2033-2035 steady; shift -1 RB skill from yp=9 to yp=6 (age 26->27)
# so L6 passes 5/5 (ypg@25 <= 0) while keeping L2 HB 9/9 inside +-2.0.
D_TARGET = {
    **PREVIOUS_B81_47B_D_TARGET,
    "QB": ({27: -1, 30: -2}, {25: 0.5, 28: 0, 31: -0.5, 32: -1.0, 34: -1.5, 36: -2.5, 37: -3.5}),
    "TE": ({28: -1, 30: -1.5, 32: -2.5}, {25: 0.5, 27: 0, 29: -0.5, 31: -1.0, 32: -1.5, 34: -2.0}),
    "RB": ({25: -1.0, 26: -1.5, 27: -1.5, 28: -2.5, 29: -3.5, 30: -5.0, 31: -6.0},
           {25: -0.5, 26: -1.0, 27: -0.5, 28: -1.0, 29: -2.0, 30: -3.5, 31: -4.5}),
}
AGE_AT_YEAR = 21                  # the change applied at years pro y is the NFL change at age 21 + y
PREVIOUS_B81_D_TARGET = {**PREVIOUS_B81_47B_D_TARGET, **PREVIOUS_B81_47_D_TARGET, **PREVIOUS_B81_D_TARGET}
PREVIOUS_B81_47_D_TARGET = {**PREVIOUS_B81_47B_D_TARGET, **PREVIOUS_B81_47_D_TARGET}
PREVIOUS_B81_TARGETS = {"b81_47k3": D_TARGET, "b81_47k2": PREVIOUS_B81_47K2_D_TARGET, "b81_47k": PREVIOUS_B81_47K_D_TARGET,
                        "b81_47j": PREVIOUS_B81_47J_D_TARGET, "b81_47i": PREVIOUS_B81_47I_D_TARGET,
                        "b81_47b": PREVIOUS_B81_47B_D_TARGET, "b81_47": PREVIOUS_B81_47_D_TARGET,
                        "b81_r2": PREVIOUS_B81_D_TARGET}
# Rating table 0x4F4CB4 (29 x 20 bytes): (rating byte, curve table VA or 0, family byte). Read only.
RATING_ENTRIES = (
    (0x36, 0x4F31D0, 0), (0x37, 0x4F31D0, 0), (0x3C, 0x4F3548, 1), (0x3D, 0x4F3548, 1), (0x39, 0x4F38A8, 2),
    (0x47, 0x4F4658, 8), (0x41, 0x4F4658, 8), (0x3B, 0x4F38A8, 2), (0x4C, 0x4F4000, 6), (0x42, 0x4F42E0, 7),
    (0x38, 0x4F3548, 1), (0x43, 0x4F3CC8, 3), (0x4D, 0, 5), (0x44, 0x4F42E0, 7), (0x3F, 0x4F49D0, 9),
    (0x45, 0x4F4658, 8), (0x46, 0x4F4658, 8), (0x40, 0x4F4658, 8), (0x48, 0x4F49D0, 9), (0x49, 0x4F49D0, 9),
    (0x3E, 0x4F49D0, 9), (0x3A, 0x4F3548, 1), (0x4A, 0x4F42E0, 7), (0x4B, 0, 0), (0x51, 0x4F3CC8, 5),
    (0x4F, 0x4F3A50, 3), (0x50, 0x4F3B78, 4), (0x51, 0x4F4000, 6), (0x4E, 0x4F4000, 6),
)


def _target(schedule: Mapping[int, float], age: int) -> float | None:
    value = None
    for start in sorted(schedule):
        if age >= start:
            value = schedule[start]
    return value


def _native_means(curves: bytes, weights: bytes, profiles: bytes) -> dict[tuple[int, int], list[float]]:
    """(class, group) -> mean yearly change of the installed curves at years pro 0..20, weighted by how often the
    game draws each archetype (the weight table) and counting every rating of the group."""

    weight = {(r["position"], r["profile"], r["sub"]): r["weight"] for r in decode_weights(weights)}
    sums: dict[tuple[int, int], list[float]] = {}
    totals: dict[tuple[int, int], float] = {}
    for k in range(WEIGHT_ROWS):
        pos, profile, sub = struct.unpack_from("<IBB", profiles, k * 16)
        if pos >= len(POSITIONS):
            continue
        cls = CLASSES.index(CLASS_OF[POSITIONS[pos]])
        w = weight.get((pos, profile, sub), 0)
        for _rating, table_va, family in RATING_ENTRIES:
            group = GROUP_OF_FAMILY[family]
            if not table_va or group >= len(GROUPS):
                continue
            base = table_va - CURVES_VA + profiles[k * 16 + 6 + family] * CURVE_LEN
            curve = struct.unpack("<21b", curves[base: base + CURVE_LEN])
            acc = sums.setdefault((cls, group), [0.0] * CURVE_LEN)
            for y in range(1, CURVE_LEN):
                acc[y] += w * (curve[y] - curve[y - 1])
            totals[(cls, group)] = totals.get((cls, group), 0.0) + w
    return {key: [v / totals[key] if totals[key] else 0.0 for v in acc] for key, acc in sums.items()}


def decline_tables(curves: bytes, weights: bytes, profiles: bytes, target: Mapping | None = None,
                   age_at_year: int | None = None) -> dict[tuple[str, str], tuple[int, ...]]:
    """(class, group) -> dd[0..20]: the integer change added at the rollover to years pro y, so that the class's
    mean change follows D_TARGET; error diffusion keeps the running total within half a point of the target."""

    target = D_TARGET if target is None else target
    age_at_year = AGE_AT_YEAR if age_at_year is None else age_at_year
    native = _native_means(curves, weights, profiles)
    out = {}
    for ci, cls in enumerate(CLASSES):
        for gi, group in enumerate(GROUPS):
            mean = native.get((ci, gi), [0.0] * CURVE_LEN)
            dd, carry = [0] * CURVE_LEN, 0.0
            for y in range(1, CURVE_LEN):
                want = _target(target[cls][gi], age_at_year + y)
                carry += 0.0 if want is None else want - mean[y]
                dd[y] = int(round(carry))
                carry -= dd[y]
            _require(all(-8 <= v <= 7 for v in dd), f"{cls} {group} decline step does not fit a nibble")
            _require(not any(dd[:DD_FIRST_YEAR]), f"{cls} {group} changes before years pro {DD_FIRST_YEAR}")
            out[(cls, group)] = tuple(dd)
    return out


class _Asm:
    """Two-pass assembler for hand-encoded x86: bytes, labels, rel8 jumps, rel32 calls, absolute label words."""

    def __init__(self, base: int) -> None:
        self.base, self.items, self.labels = base, [], {}

    def __call__(self, hexs: str) -> None:
        self.items.append(bytes.fromhex(hexs))

    def raw(self, data: bytes) -> None:
        self.items.append(bytes(data))

    def label(self, name: str) -> None:
        self.items.append(("label", name))

    def j8(self, opcode: str, label: str) -> None:
        self.items.append(("j8", bytes.fromhex(opcode), label))

    def j32(self, opcode: str, label: str) -> None:
        self.items.append(("j32", bytes.fromhex(opcode), label))

    def call(self, target) -> None:
        self.items.append(("call", target))

    def abs32(self, label: str, addend: int = 0) -> None:
        self.items.append(("abs", label, addend))

    @staticmethod
    def _size(item) -> int:
        if isinstance(item, bytes):
            return len(item)
        if item[0] == "j32":
            return len(item[1]) + 4
        return {"label": 0, "j8": 2, "call": 5, "abs": 4}[item[0]]

    def assemble(self) -> bytes:
        pos = 0
        for item in self.items:
            if isinstance(item, tuple) and item[0] == "label":
                _require(item[1] not in self.labels, f"duplicate label {item[1]}")
                self.labels[item[1]] = self.base + pos
            pos += self._size(item)
        out = bytearray()
        for item in self.items:
            here = self.base + len(out)
            if isinstance(item, bytes):
                out += item
            elif item[0] == "j8":
                rel = self.labels[item[2]] - (here + 2)
                _require(-128 <= rel <= 127, f"rel8 out of range to {item[2]}")
                out += item[1] + struct.pack("<b", rel)
            elif item[0] == "j32":
                out += item[1] + struct.pack("<i", self.labels[item[2]] - (here + len(item[1]) + 4))
            elif item[0] == "call":
                target = self.labels[item[1]] if isinstance(item[1], str) else item[1]
                out += b"\xe8" + struct.pack("<i", target - (here + 5))
            elif item[0] == "abs":
                out += struct.pack("<I", (self.labels[item[1]] + item[2]) & 0xFFFFFFFF)
        return bytes(out)


def _nibbles(values: tuple[int, ...]) -> bytes:
    padded = list(values) + [0] * (len(values) % 2)
    return bytes(((padded[i] & 15) | ((padded[i + 1] & 15) << 4)) for i in range(0, len(padded), 2))


def career_code(dd: Mapping[tuple[str, str], tuple[int, ...]],
                rb_shift: tuple[int, int] | None = None,
                perf_rules: Mapping | None = None,
                qb_cap_steps: tuple[int, int] | None = None, absent: bool = True) -> tuple[bytes, dict[str, int]]:
    """The PERF_SIZE bytes placed over 0x2BE0F0 (form routine, two hook bodies and their tables) and the labels.
    ``absent`` False: the code up to beta 81.1, without the rule for a man who missed games (ABSENT_GAMES)."""

    perf_rules = PERF_RULES if perf_rules is None else perf_rules
    qb_cap_steps = QB_CAP_STEP_YEARS if qb_cap_steps is None else qb_cap_steps
    a = _Asm(PERF_VA)
    # ---- form routine (entry 0x2BE0F0, ecx = seasons ago; the one caller passes 1). Preserves ebx ebp esi edi.
    a.label("perf")
    a("53555657")                          # push ebx; push ebp; push esi; push edi
    a("33db33ff")                          # xor ebx, ebx; xor edi, edi  (league: N sum, attempts sum)
    a("ba"); a.abs32("h_league")           # mov edx, h_league
    a.call("iter")
    if absent:                             # EDI 0: no qualifying quarterback (the league's average is never 0)
        a("85ff"); a.j8("74", "noq")       # test edi, edi; jz
        a("8bc36bc00a99f7ff" "8bf8")       # mov eax, ebx; imul eax, eax, 10; cdq; idiv edi; mov edi, eax (kept for h_main)
        a.label("noq")
    else:
        a("b800000080")                    # mov eax, 0x80000000 (no qualifying quarterback)
        a("85ff"); a.j8("74", "noq")       # test edi, edi; jz
        a("8bc36bc00a99f7ff")              # mov eax, ebx; imul eax, eax, 10; cdq; idiv edi
        a.label("noq")
        a("8bf8")                          # mov edi, eax  (league x10, kept for h_main)
    a("ba"); a.abs32("h_main")             # mov edx, h_main
    a.call("iter")
    a("5f5e5d5b")                          # pop edi; pop esi; pop ebp; pop ebx
    a("c3")
    # ---- iter: edx = handler; calls it with esi = each team roster player (retail's team/roster walk)
    a.label("iter")
    a("558bea6a00")                        # push ebp; mov ebp, edx; push 0  ([esp] = team)
    a.label("team")
    a.call(FN_TEAM_COUNT)
    a("390424"); a.j8("7d", "done")        # cmp [esp], eax; jge done
    a("8b0c24")                            # mov ecx, [esp]
    a.call(FN_TEAM)
    a("506a00")                            # push eax (team); push 0 ([esp] = roster slot)
    a.label("player")
    a("8b442404")                          # mov eax, [esp+4]
    a("85c0"); a.j8("74", "next")          # test eax, eax; jz next
    a("0fb6881c010000")                    # movzx ecx, byte [eax+0x11C]  (roster count)
    a("390c24"); a.j8("7d", "next")        # cmp [esp], ecx; jge next
    a("8b0c24" "8b3488")                   # mov ecx, [esp]; mov esi, [eax+ecx*4]
    a("ffd5")                              # call ebp
    a("ff0424"); a.j8("eb", "player")      # inc dword [esp]; jmp player
    a.label("next")
    a("83c408" "ff0424"); a.j8("eb", "team")   # add esp, 8; inc dword [esp]; jmp team
    a.label("done")
    a("585dc3")                            # pop eax; pop ebp; ret
    # ---- stat: edx = field -> eax = last season's value for esi
    a.label("stat")
    a("8bce6a01"); a.call(FN_STAT_AGO); a("c3")
    # ---- qbn: esi -> eax = yards + 20 TD - 45 INT, edx = attempts (last season)
    a.label("qbn")
    a("53" "6a085a"); a.call("stat")
    a("8bd8" "6a095a"); a.call("stat")
    a("6bc014" "03d8" "6a0a5a"); a.call("stat")
    a("6bc02d" "2bd8" "6a065a"); a.call("stat")
    a("8bd0" "8bc3" "5b" "c3")
    # ---- h_league: qualifying quarterbacks add to ebx (N) and edi (attempts)
    a.label("h_league")
    a("837c240c%02x" % CLUB_TEAMS); a.j8("73", "hl_r")   # club teams only ([esp+0xC] = iter's team index)
    a("807e3500"); a.j8("75", "hl_r")      # cmp byte [esi+0x35], 0 (QB); jne
    a.call("qbn")
    a("81fa" + struct.pack("<I", QB_MIN_ATTEMPTS).hex()); a.j8("7c", "hl_r")
    a("03d8" "03fa")                       # add ebx, eax; add edi, edx
    a.label("hl_r")
    a("c3")
    # ---- h_main: one roster player (esi); edi = league x10 or the value for "none"
    a.label("h_main")
    a("53" "57")                           # push ebx; push edi
    a("8b5e1c" "c1eb1e")                   # ebx = old level ([esi+0x1C] >> 30)
    a("0fb64635" "83f810"); a.j32("0f87", "out")   # eax = position; > 16: leave the player alone
    a("0fb64e25" "83e11f" if absent else "8b4e24" "c1e908" "83e11f")          # ecx = years pro
    a("85c0"); a.j32("0f84", "qb")
    a("83f903" "1bc9" + ("" if absent else "f7d9") + "51")   # ecx = young (years pro < 3: -1, before hf812 1); push
    a("0fb680"); a.abs32("rule_tab")       # movzx eax, byte [eax + rule_tab]
    if absent:
        a("8d0441" "8dbc80"); a.abs32("perf_tab", 5)   # edi = perf_tab + 5 * (2 * rule + 1 - young): rows {field, high, low}
    else:
        a("8d0441" "8d3c80" "81c7"); a.abs32("perf_tab")   # edi = perf_tab + 5 * (2 * rule + young)
    a("0fb617"); a.call("stat"); a("50")   # v = stat(field); push
    a("807e35%02x" % POS["K"]); a.j8("75", "one")
    a("6a%02x5a" % PERF_RULES["K"][1]); a.call("stat"); a("010424")   # kickers: v += the second field
    a.label("one")
    a("58" "59" "6a015a")                  # pop eax (v); pop ecx (young); edx = 1
    a("663b4701"); a.j8("7e", "nh"); a("42")    # v > high: +1
    a.label("nh")
    a("663b4703"); a.j8("e3", "vet")       # cmp ax, low; jecxz vet
    a.j8("7e", "store"); a("42"); a.j8("eb", "store")   # young: v > low: +1
    a.label("vet")
    a.j8("7d", "max"); a("4a")             # veteran: v < low: -1
    a.label("max")
    a("83fa01"); a.j8("7e", "store")
    a("3bda"); a.j8("7e", "store")         # level 2+ keeps a higher old level
    if not absent:
        a.j8("eb", "keep")
    a.label("keep")
    a("8bd3")
    a.label("store")                       # edx = new level, ebx = old level (retail tail from here)
    if absent:                             # hf812: with fewer than ABSENT_GAMES games one level down at most
        a("4b" "3bd3"); a.j8("7d", "st")   # dec ebx; cmp edx, ebx
        a("52" "33d2"); a.call("stat"); a("5a")   # eax = games
        a("83f8%02x" % ABSENT_GAMES); a.j8("7d", "st")
        a("8bd3")
        a.label("st")
        a("43")                            # inc ebx
    a("52" "52" "8bd3" "8bce"); a.call(FN_FORM); a("5a")
    a("8b461c" "8b4e18" "8bf8" "d1ef" "33f9" "81e700000060" "33cf"
      + ("c1e002" "0facd002" if absent else "25ffffff3f" "c1e21e" "0bc2") + "894e18" "89461c")   # the level in bits 30-31
    a.label("out")
    a("5f" "5b" "c3")
    a.label("qb")
    a("51"); a.call("qbn"); a("59")        # eax = N, edx = attempts
    a("81fa" + struct.pack("<I", QB_MIN_ATTEMPTS).hex()); a.j8("7c", "keep")
    a("85ff" if absent else "81ff00000080"); a.j8("74", "keep")
    a("51" "8bca" "6bc00a" "99" "f7f9" "59" "2bc7")   # eax = 10 N / attempts - league
    a("33d2")
    for edge in QB_LEVEL_EDGES:
        a("83f8" + struct.pack("<b", edge).hex()); a.j8("7c", "qv"); a("42")
    a.label("qv")
    if absent:                             # the same two rules, with one long jump
        a("83f9" + struct.pack("<b", QB_YOUNG_MAX_YEARS + 1).hex()); a.j8("72", "qs_")
        a("3bd3"); a.j8("7d", "qs_")
        a("8bd3")
        a.label("qs_")
        a.j32("e9", "store")
    else:
        a("83f9" + struct.pack("<b", QB_YOUNG_MAX_YEARS + 1).hex()); a.j8("72", "store")   # young: as rated
        a("3bd3"); a.j8("7d", "store")     # veteran: never below the old level
        a.j8("eb", "keep")
    # ---- aging_ext: replaces call 0xE5890 at 0xE6488 (al = new years, bl = old, dl = value, ecx = curve;
    #      ebp = player, esi = rating entry). Returns al = value, as 0xE5890 does.
    a.label("aging_ext")
    a("52" "50"); a.call(FN_AGING_CURVE); a("59" "5a")   # cl = new years, dl = the rating before the curve step
    a("80fbff"); a.j8("74", "a_ret0")      # generation (old = 0xFF): untouched
    a("3acb"); a.j8("75", "a_go")          # same year (both clamped at 20): untouched
    a.label("a_ret0")
    a("c3")
    a.label("a_go")
    a("57" "56" "52" "51" "50")            # [esp] = value, [esp+4] = new, [esp+8] = value before, [esp+0xC] = entry
    a("8b560c" "83fa09"); a.j32("0f87", "a_done")
    a("0fb692"); a.abs32("group_tab")      # movzx edx, byte [edx + group_tab]
    a("83fa%02x" % len(GROUPS)); a.j32("0f83", "a_qb")    # mental ratings: no table step (QB cap below)
    a("0fb67d35" "83ff10"); a.j32("0f87", "a_done")
    if absent:
        a("0fb6bc7a"); a.abs32("cid_tab")  # movzx edi, byte [edx + edi*2 + cid_tab]: by position and group
    else:
        a("0fb6bf"); a.abs32("class_tab")  # movzx edi, byte [edi + class_tab]
        a("8d3c7a")                        # edi = 2 * class + group
        a("0fb6bf"); a.abs32("cid_tab")    # movzx edi, byte [edi + cid_tab]
    a("6bff%02x81c7" % DD_BYTES); a.abs32("dd_tab")   # edi = dd_tab + DD_BYTES * id
    a("33f6" "807d35" + "%02x" % POS["RB"]); a.j8("75", "ns")
    a("6a025a" "8bcd" "6a01"); a.call(FN_STAT_AGO); a("50")
    a("6a0d5a" "8bcd" "6a01"); a.call(FN_STAT_AGO); a("5a" "03c2")
    for yards in (RB_PRODUCTION_SHIFT if rb_shift is None else rb_shift):
        a("3d" + struct.pack("<I", yards).hex()); a.j8("7c", "ns"); a("46")
    a.label("ns")
    a("0fb6442404" "0fb6cb" "3bc1"); a.j8("73", "m"); a("8bc1")   # eax = max(new, old)
    a.label("m")
    a("2bc6" "83e8%02x" % DD_FIRST_YEAR); a.j32("0f88", "a_qb")     # minus the shift; nothing before year 4
    a("8bc8" "d1e8" "0fbe1407" "f6c101"); a.j8("74", "lo")
    a("c1fa04"); a.j8("eb", "sx")
    a.label("lo")
    a("c1e21c" "c1fa1c")
    a.label("sx")
    a("0fb6442404" "3ac3"); a.j8("77", "add"); a("f7da")         # backwards (un-aging): subtract
    a.label("add")
    a("0fbe0424" "03c2" "83f880"); a.j8("7d", "c1"); a("b080")
    a.label("c1")
    a("83f87f"); a.j8("7e", "c2"); a("b07f")
    a.label("c2")
    a("880424")
    # quarterbacks: a non-physical rating moves at most QB_CAP per year (curve + table together), symmetric so the
    # Player Progress un-aging restores it exactly
    a.label("a_qb")
    a("807d3500"); a.j8("75", "a_done")
    a("8b44240c" "8b400c" "83f809"); a.j8("77", "a_done")
    a("80b8"); a.abs32("group_tab"); a("00"); a.j8("74", "a_done")    # physical: declines as the table says
    a("0fb6542404" "0fb6cb" "3bd1"); a.j8("73", "q1"); a("8bd1")      # edx = max(new, old)
    a.label("q1")
    a("33c941")                            # cap 1
    for year in qb_cap_steps:
        a("83fa%02x" % year); a.j8("72", "q2"); a("41")
    a.label("q2")
    a("0fbe0424" "0fbe542408" "2bc2")      # eax = this year's change
    a("8a542404" "3ad3"); a.j8("77", "qf")
    a("3bc1"); a.j8("7e", "a_done"); a("8bc1"); a.j8("eb", "qs")       # un-aging: at most +cap
    a.label("qf")
    a("f7d9" "3bc1"); a.j8("7d", "a_done"); a("8bc1")                 # aging: at least -cap
    a.label("qs")
    a("02442408" "880424")
    a.label("a_done")
    a("58" "59" "59" "5e" "5f" "c3")
    # ---- qb_mini: replaces mov ecx, [esi+4]; mov dl, al at 0xE63C8 (edi = player)
    a.label("qb_mini")
    a("8ad0" "8b4e04" "807f3500"); a.j8("75", "qm_r")
    a("81c1"); a.abs32("qb_mini_tab", -0x004F27A4)
    a.label("qm_r")
    a("c3")
    # ---- tables
    rules = []                                        # unique (field, young, veteran) rules
    for name in POSITIONS:
        rule = (perf_rules[name][0],) + perf_rules[name][2:]
        if rule not in rules:
            rules.append(rule)
    a.label("perf_tab")
    for field, young, veteran in rules:
        for high, low in ((young, veteran) if absent else (veteran, young)):
            a.raw(struct.pack("<Bhh", field, high, low))
    a.label("rule_tab")
    a.raw(bytes(rules.index((perf_rules[name][0],) + perf_rules[name][2:]) for name in POSITIONS))
    if not absent:
        a.label("class_tab")
        a.raw(bytes(CLASSES.index(CLASS_OF[name]) for name in POSITIONS))
    a.label("group_tab")
    a.raw(bytes(GROUP_OF_FAMILY))
    curves = sorted(set(dd.values()))
    a.label("cid_tab")
    a.raw(bytes(curves.index(dd[(cls, group)]) for cls in ((CLASS_OF[name] for name in POSITIONS) if absent else CLASSES)
                for group in GROUPS))
    a.label("qb_mini_tab")
    a.raw(b"".join(struct.pack("<4b", *row) for row in QB_MINI))
    a.label("dd_tab")
    for curve in curves:
        a.raw(_nibbles(curve[DD_FIRST_YEAR:]))
    body = a.assemble()
    _require(len(body) <= PERF_SIZE, f"career code is {len(body)} bytes, the routine has {PERF_SIZE}")
    labels = {k: v for k, v in a.labels.items() if k in ("perf", "aging_ext", "qb_mini", "perf_tab", "dd_tab")}
    labels["used"] = len(body)
    return body.ljust(PERF_SIZE, b"\xcc"), labels


# ---------------------------------------------------------------- b780 b4-economy: the retirement decision
# SWeaR 11/01 (v0.8): "Getting some strange retirements... Chuba Hubbard for example rushed for 1600 yrds and 8TDs yet
# retired the next year", "an 8 year DT Jordan Elliott put up career bests in all catagories and retire", "like 10% of
# the retirements are questionable". 10/28: retirement must be age-based, never because unsigned.
# Retail 0x2BCF90 is the decision behind every retirement. The end-of-playoffs pass 0x2BDB00 asks it about every free
# agent (0x2BDB74, through the economy's lent-value shim), every club player (0x2BDBC4, argument = the club) and every
# injured-reserve entry (0x2BDC65); the practice-squad rollover asks it about reserves. Retail: a prospect never; a
# career-ending injury (0x13E3A0) or no contract value (0xE5FE0) always; otherwise delta = years pro - base[position]
# (RETIRE_BASE_VA) -5/-4/-2/+1/+2/+3 for a (boosted, 0x246D80) overall above .9/.8/.7/.6/.5 or not, clamped to -5..5,
# retires when a draw (0x48B90) is below P[delta] x Y[min(year, 4)] (0xACEDB0: 0 .02 .05 .10 .15 .30 .40 .50 .60 .70 1;
# 0xACEE24: .6 .7 .8 .9 1). Nothing looks at the season the player just had, so an average starter in his late
# twenties retires 10-30% of the time every year (one simulated v0.8 season, every game played: 84 club retirees, 20 of
# them players who played 8+ games or started, before their position's age).
# The rewrite, in the routine's own bytes, same callers and arguments:
# * age in place of years pro: over = his age in the coming season (the economy top-up's age rule) - (base + 24), the
#   position's age (QB/K/P 38, HB 30, FB/CB 31, WR/S/LB 32, TE/DT/DE 33, G/T 34, C 35); delta = over + RETIRE_AGE_OFFSET
#   keeps the retail scale on average (at the pass a player's coming-season age is most often years pro + 23: one
#   simulated v0.8 season, 923 of 2,561 players; mean years pro + 23.0);
# * a contributor, a club player who starts at his position (record depth row below RETIRE_STARTERS) or played
#   RETIRE_GAMES regular-season games this season (field 0 of this season, 0x14EF00), never retires before his
#   position's age, and past it his delta is RETIRE_PRODUCING_STEP lower, so idle veterans go before producing ones;
# * the injury and contract checks, the overall steps, both tables and the draw stay retail.
RETIRE_VA = 0x002BCF90
RETIRE_SIZE = 0x150                   # the retail routine 0x2BCF90..0x2BD0D1 and its padding up to 0x2BD0E0
RETAIL_RETIRE_SHA256 = "e9e7517b9d1516b6e877bac8018edf7db613708de7ba88241eb49261f3d11fa4"
# Depth rows that start, by position code (QB K P WR CB FS SS HB FB TE OLB ILB C G T DT DE): three receivers and three
# corners (nickel), three linebackers (a 4-3; a 3-4's outside backers are edge rushers), two of each line spot.
RETIRE_STARTERS = (1, 1, 1, 3, 3, 1, 1, 1, 1, 1, 2, 3, 1, 2, 2, 2, 2)
RETIRE_GAMES = 8
RETIRE_AGE_OFFSET = 1          # delta = over + this (see above)
RETIRE_OVERALL_EDGES = (0.9, 0.8, 0.7, 0.6, 0.5)      # the retail .rdata constants, as float32
RETAIL_RETIRE_P = (0.0, 0.02, 0.05, 0.1, 0.15, 0.3, 0.4, 0.5, 0.6, 0.7, 1.0)   # retail 0xACEDB0, delta -5..5
RETIRE_Y = (0.6, 0.7, 0.8, 0.9, 1.0)                                       # retail 0xACEE24, franchise year 0..4+
PREVIOUS_RETIRE_PRODUCING_STEP = 2
PREVIOUS_RETIRE_OVERALL_STEP = (-5, -4, -2, 1, 2, 3)
# b81 league-aging (the lane's DESIGN 1.2, 3.4): the b780 constants kept a good starter at
# delta -3..-1 past his position's age (5-15 % a year, x0.6-0.9 in franchise years 1-4): CPU starters' careers ended
# 2.6 / 4.1 / 10.0 / 12.5 % a year at 29-30 / 31-32 / 33-34 / 35-36 against 7.9 / 13.5 / 22.0 / 27.6 for real starters.
# Now: a producer may retire from one year before his position's age (RETIRE_FLOOR), the producing step is 1, stars
# still last longest (-3 above .9, -2 above .8), the chance table is flatter (RETIRE_P, at 0xACEDB0, read by this
# routine only) and the franchise-year damping is gone. Unsigned kickers and punters (project rule R13) have their own age: from
# SPECIALIST_FREE_AGENT_AGE plus 0-3 years of their own (their birth day & 3), the same chances as everyone after it.
RETIRE_PRODUCING_STEP = 1
RETIRE_OVERALL_STEP = (-3, -2, 0, 1, 2, 3)
RETIRE_FLOOR = 0               # I42: a contributor never retires before his position's age (an age-29 B+ starter)
# b81 stream-franchise (FIX-FIRST): every earlier b81 release wrote floor -1, with the unsigned specialists' age counted
# from SPECIALIST_FREE_AGENT_AGE + 1 (the same age limit for them as now); those executables read "legacy".
PREVIOUS_RETIRE_FLOOR = -1
RETIRE_P = (0.0, 0.02, 0.04, 0.07, 0.10, 0.14, 0.19, 0.24, 0.30, 0.38, 0.50)  # 0xACEDB0, delta -5..5
SPECIALIST_FREE_AGENT_AGE = 29  # a free-agent K or P never retires before this + his 0-3 hold years
FN_INJURY_RETIRES, FN_CONTRACT_VALUE, FN_RATING, FN_STAT_NOW, FN_DRAW = 0x13E3A0, 0xE5FE0, 0x246D80, 0x14EF00, 0x48B90
SEASON_BASE_VA, FRANCHISE_YEAR_VA, RNG_VA = 0x247AC7, 0xE576B8, 0xE5FCA0
RETIRE_P_VA, RETIRE_Y_VA = 0xACEDB0, 0xACEE24


def _version(name: str) -> dict:
    """Every constant one release of this owner writes: 'b81' (current), 'b811' (beta 81 and 81.1, before hf812's
    ABSENT_GAMES), 'b81_47k3' (the #47k3 tables of 9ae8a19c9 and
    61f7f7008 with floor -1, before stream-franchise's I42 floor 0), 'b81_47k2' (c37860714 tables before #47k3),
    'b81_47k' (a7b6cf51c tables before #47k2), 'b81_47j' (76732e422 tables before #47k), 'b81_47i' (e11e739ea tables
    before #47j), 'b81_47b' (cb688cea9 preview / #47b tables before #47i), 'b81_47' (#47, 07be9fc13: the RC1 tables
    before #47b), 'b81_r2' (b81 league-aging before #47) or 'b780' (b780 .. v0.9)."""
    if name in ("b81", "b811") or name in PREVIOUS_B81_TARGETS:
        is_cur = name in ("b81", "b811")
        has_47i_career = name in ("b81", "b811", "b81_47k3", "b81_47k2", "b81_47k", "b81_47j", "b81_47i")
        return {"shape": SHAPE, "target": D_TARGET if is_cur else PREVIOUS_B81_TARGETS[name], "age_at_year": AGE_AT_YEAR,
                "rb_shift": RB_PRODUCTION_SHIFT, "absent": name == "b81" and build_choices.ABSENT_FORM_RULE,
                "perf_rules": PERF_RULES if has_47i_career else PREVIOUS_PERF_RULES,
                "qb_cap_steps": QB_CAP_STEP_YEARS if has_47i_career else PREVIOUS_QB_CAP_STEP_YEARS,
                "base": NFL_RETIRE_BASE, "steps": RETIRE_OVERALL_STEP, "producing": RETIRE_PRODUCING_STEP,
                "floor": RETIRE_FLOOR if is_cur else PREVIOUS_RETIRE_FLOOR, "damping": False, "specialists": True,
                "specialist_age": SPECIALIST_FREE_AGENT_AGE + (0 if is_cur else 1), "chances": RETIRE_P}
    if name == "b780":
        return {"shape": PREVIOUS_SHAPE, "target": PREVIOUS_D_TARGET, "age_at_year": PREVIOUS_AGE_AT_YEAR,
                "rb_shift": PREVIOUS_RB_PRODUCTION_SHIFT, "absent": False,
                "perf_rules": PREVIOUS_PERF_RULES,
                "qb_cap_steps": PREVIOUS_QB_CAP_STEP_YEARS,
                "base": PREVIOUS_NFL_RETIRE_BASE,
                "steps": PREVIOUS_RETIRE_OVERALL_STEP, "producing": PREVIOUS_RETIRE_PRODUCING_STEP, "floor": 0,
                "damping": True, "specialists": False, "chances": RETAIL_RETIRE_P}
    raise ProgressionError(f"unknown progression version {name}")


def retirement_code(version: str = "b81") -> tuple[bytes, dict[str, int]]:
    """The RETIRE_SIZE bytes placed over 0x2BCF90 (edi = player, one stack argument = the club or 0, ret 4)."""

    v = _version(version)
    a = _Asm(RETIRE_VA)
    a.label("retire")
    a("51")                                # push ecx (the float scratch, as retail)
    a("f6470810"); a.j32("0f85", "no0")    # a draft prospect: never
    a("8bcf"); a.call(FN_INJURY_RETIRES)
    a("85c0"); a.j32("0f85", "yes0")       # a career-ending injury: always
    a("8bcf"); a.call(FN_CONTRACT_VALUE)
    a("85c0"); a.j32("0f84", "yes0")       # no contract value: always (retail)
    a("5653")                              # push esi; push ebx
    a("a1" + struct.pack("<I", SEASON_BASE_VA).hex())       # eax = base season (the 2026 rules' immediate)
    a("0305" + struct.pack("<I", FRANCHISE_YEAR_VA).hex())  # + franchise year
    a("40")                                # + 1: the coming season
    a("8b5718" "c1ea15" "83e27f" "2bc2")   # - birth year bits (+0x18 >> 21 & 127)
    a("33d2" "6a6459" "f7f1")              # edx = (season - birth) % 100 = age
    a("0fb64735" "8bf2")                   # eax = position; esi = age
    a("83f810"); a.j32("0f87", "no2")      # not a position: never
    a("2b3485" + struct.pack("<I", RETIRE_BASE_VA).hex())   # esi -= base[position]
    a("83ee18")                            # esi = over (years past the position's age)
    if v["specialists"]:
        _require(v["base"][POS["K"]] == v["base"][POS["P"]], "kickers and punters share one base")
        a("33db" "395c2410"); a.j8("75", "club")   # ebx = 0; a club player: the contributor test
        # a free agent: a kicker or punter is over his own age (SPECIALIST_FREE_AGENT_AGE + his 0-3 hold years), with the
        # contributor's floor and step; everyone else as before
        a("8d48ff" "83f901"); a.j8("77", "rated")   # lea ecx, [eax-1]; cmp ecx, 1; ja rated (not K or P)
        a("8b5718" "c1ea10" "83e203" "2bf2")        # esi -= birth day & 3
        a("83c6%02x" % ((v["base"][POS["K"]] + 24 - v["specialist_age"]) & 0xFF))
        a.j8("eb", "contrib")
        a.label("club")
    else:
        a("33db" "395c2410"); a.j8("74", "rated")   # ebx = 0; not on a club: no contributor test
    a("0fb75728" "c1ea0a" "83e207")        # edx = depth row (+0x28 bits 10..12)
    a("3a90"); a.abs32("starters")         # cmp dl, starters[position]
    a.j8("72", "contrib")
    a("8bcf" "33d2"); a.call(FN_STAT_NOW)  # games this regular season (field 0, this season's slot)
    a("83f8%02x" % RETIRE_GAMES); a.j8("7c", "rated")
    a.label("contrib")
    if v["floor"] == 0:
        a("85f6"); a.j32("0f88", "no2")    # a contributor before his position's age: never
    else:
        a("83fe%02x" % (v["floor"] & 0xFF)); a.j32("0f8c", "no2")   # ... before his position's age + floor: never
    a("b3%02x" % v["producing"])
    a.label("rated")
    a("2bf3" "83c6%02x" % RETIRE_AGE_OFFSET)   # delta = over - producing step + RETIRE_AGE_OFFSET
    a("ba01000000" "8bcf"); a.call(FN_RATING)   # st0 = overall (boosted), as retail
    a("33c9")
    a.label("edge")
    a("d8148d"); a.abs32("edges")          # fcom dword [ecx*4 + edges]
    a("dfe0" "f6c441"); a.j8("74", "edge_done")  # overall above this edge
    a("41" "83f905"); a.j8("72", "edge")
    a.label("edge_done")
    a("ddd8")                              # fstp st(0)
    a("0fbe89"); a.abs32("steps")          # movsx ecx, byte [ecx + steps]
    a("03f1" "83fefb"); a.j8("7d", "c1"); a("6afb5e")
    a.label("c1")
    a("83fe05"); a.j8("7e", "c2"); a("6a055e")
    a.label("c2")
    a("d904b5" + struct.pack("<I", RETIRE_P_VA + 20).hex())   # fld P[delta]
    if v["damping"]:
        a("a1" + struct.pack("<I", FRANCHISE_YEAR_VA).hex())
        a("83f804"); a.j8("76", "y"); a("6a0458")
        a.label("y")
        a("d80c85" + struct.pack("<I", RETIRE_Y_VA).hex())    # fmul Y[min(year, 4)]
    a("d95c2408")                          # fstp [esp+8] (the pushed ecx)
    a("b9" + struct.pack("<I", RNG_VA).hex()); a.call(FN_DRAW)
    a("d85c2408" "dfe0" "f6c405"); a.j8("7a", "no2")   # draw >= chance: stays
    a("5b5e")
    a.label("yes0")
    a("b801000000" "59" "c20400")
    a.label("no2")
    a("5b5e")
    a.label("no0")
    a("33c0" "59" "c20400")
    a.label("starters")
    a.raw(bytes(RETIRE_STARTERS))
    a.label("edges")
    a.raw(struct.pack("<5f", *RETIRE_OVERALL_EDGES))
    a.label("steps")
    a.raw(struct.pack("<6b", *v["steps"]))
    body = a.assemble()
    _require(len(body) <= RETIRE_SIZE, f"retirement code is {len(body)} bytes, the routine has {RETIRE_SIZE}")
    labels = {k: v for k, v in a.labels.items() if k in ("retire", "starters", "edges", "steps")}
    labels["used"] = len(body)
    return body.ljust(RETIRE_SIZE, b"\xcc"), labels


def retirement_chance(*, position: int, age: int, overall: float, year: int, club: bool, depth_row: int = 7,
                      games: int = 0, prospect: bool = False, injured: bool = False, value: int = 1,
                      base=None, birth_day: int = 1, version: str = "b81") -> float:
    """The rewritten decision as a probability (the tests compare the native code with it). ``overall`` is the
    0..1 value of 0x246D80; the edges are compared as the float32 constants the native code reads. ``age`` is the
    coming season's age; ``birth_day`` gives an unsigned kicker's or punter's hold years (day & 3)."""

    v = _version(version)
    base = v["base"] if base is None else base
    if prospect:
        return 0.0
    if injured or value == 0:
        return 1.0
    over = age - base[position] - 24
    step = 0
    contributor = club and (depth_row < RETIRE_STARTERS[position] or games >= RETIRE_GAMES)
    if v["specialists"] and not club and position in (POS["K"], POS["P"]):
        over = age - v["specialist_age"] - (birth_day & 3)
        contributor = True
    if contributor:
        if over < v["floor"]:
            return 0.0
        step = v["producing"]
    delta = over + RETIRE_AGE_OFFSET - step
    edges = struct.unpack("<5f", struct.pack("<5f", *RETIRE_OVERALL_EDGES))
    k = next((i for i, edge in enumerate(edges) if overall > edge), 5)
    delta = max(-5, min(5, delta + v["steps"][k]))
    chances = struct.unpack("<11f", struct.pack("<11f", *v["chances"]))
    return chances[delta + 5] * (RETIRE_Y[min(year, 4)] if v["damping"] else 1.0)


# ---------------------------------------------------------------- XBE plumbing
def _header_size(payload: bytes) -> int:
    return struct.unpack_from("<I", payload, 0x108)[0]


def _offset(payload: bytes, va: int) -> int:
    if IMAGE_BASE <= va < IMAGE_BASE + _header_size(payload):
        return va - IMAGE_BASE
    for section in _sections(payload):
        if section.virtual_address <= va < section.virtual_address + section.raw_size:
            return section.raw_offset + (va - section.virtual_address)
    raise ProgressionError(f"VA 0x{va:x} is in no section")


def _profiles(payload: bytes) -> bytes:
    off = _offset(payload, PROFILES_VA)
    return payload[off: off + WEIGHT_ROWS * 16]


def _data_sites(payload: bytes, version: str = "b81") -> list[tuple[str, int, bytes, bytes]]:
    """The curve and weight tables (the beta-77 data patch, reshaped again by b779-rf3 and b81 league-aging)."""

    original = original_tables(payload)
    curves, weights = patched_tables(original, _profiles(payload), shape=_version(version)["shape"])
    return [
        ("aging_curves", CURVES_VA, original[0], curves),
        ("archetype_weights", WEIGHTS_VA, original[1], weights),
    ]


def _call(at: int, target: int) -> bytes:
    return b"\xe8" + struct.pack("<i", target - (at + 5))


def career_layout(payload: bytes, version: str = "b81") -> tuple[bytes, dict[str, int], dict[tuple[str, str], tuple[int, ...]]]:
    """The routine bytes, their labels and the decline tables, derived from the installed (patched) curves."""

    v = _version(version)
    profiles = _profiles(payload)
    curves, weights = patched_tables(original_tables(payload), profiles, shape=v["shape"])
    dd = decline_tables(curves, weights, profiles, v["target"], v["age_at_year"])
    code, labels = career_code(dd, v["rb_shift"], v["perf_rules"], v["qb_cap_steps"], v["absent"])
    return code, labels, dd


def _career_sites(payload: bytes, version: str = "b81") -> list[tuple[str, int, bytes | None, bytes]]:
    code, labels, _dd = career_layout(payload, version)
    return [
        ("retirement_base_years", RETIRE_BASE_VA, struct.pack("<17I", *RETAIL_RETIRE_BASE),
         struct.pack("<17I", *_version(version)["base"])),
        ("form_routine_and_aging_tables", PERF_VA, None, code),       # retail checked by RETAIL_PERF_SHA256
        ("aging_curve_hook", AGING_CALL_VA, RETAIL_AGING_CALL, _call(AGING_CALL_VA, labels["aging_ext"])),
        ("form_mini_curve_hook", MINI_LOAD_VA, RETAIL_MINI_LOAD, _call(MINI_LOAD_VA, labels["qb_mini"])),
    ]


def _retirement_sites(version: str = "b81") -> list[tuple[str, int, str | bytes, bytes]]:
    """b780 b4-economy's rewritten retirement decision (retail checked by its sha256) and, from b81 league-aging, the
    decision's own chance table at 0xACEDB0 (.data, read by the routine only: a scan of the retail executable finds no
    other reference)."""

    code, _labels = retirement_code(version)
    sites = [("retirement_decision", RETIRE_VA, RETAIL_RETIRE_SHA256, code)]
    chances = _version(version)["chances"]
    if chances != RETAIL_RETIRE_P:
        sites.append(("retirement_chances", RETIRE_P_VA, struct.pack("<11f", *RETAIL_RETIRE_P), struct.pack("<11f", *chances)))
    return sites


def _site_state(payload: bytes, va: int, before: bytes | str | None, after: bytes) -> str:
    off = _offset(payload, va)
    got = payload[off: off + len(after)]
    if got == after:
        return "applied"
    if before is None or isinstance(before, str):
        digest = RETAIL_PERF_SHA256 if before is None else before
        return "retail" if hashlib.sha256(got).hexdigest() == digest else "foreign"
    return "retail" if got == before else "foreign"


def _guards_hold(payload: bytes) -> bool:
    from . import nfl2k5_history_pool as history_pool
    hooks = [(AGING_CALL_VA, RETAIL_AGING_CALL), (MINI_LOAD_VA, RETAIL_MINI_LOAD)] + history_pool.compatible_edits(payload)
    for va, size, digest in GUARDS:
        off = _offset(payload, va)
        content = bytearray(payload[off: off + size])
        for at, retail in hooks:
            lo, hi = max(va, at), min(va + size, at + len(retail))
            if lo < hi:
                content[lo - va: hi - va] = retail[lo - at: hi - at]
        if hashlib.sha256(content).hexdigest() != digest:
            return False
    return True


def _states(payload: bytes, version: str) -> tuple[set, set, set]:
    data = {_site_state(payload, va, before, after) for _l, va, before, after in _data_sites(payload, version)}
    career = {_site_state(payload, va, before, after) for _l, va, before, after in _career_sites(payload, version)}
    retire = {_site_state(payload, va, before, after) for _l, va, before, after in _retirement_sites(version)}
    return data, career, retire


def _rookie_birth_state(payload: bytes) -> str:
    from . import nfl2k5_season_length as season   # noqa: PLC0415 (the 2026 franchise group's rookie birth base)
    return season.rookie_birth_state(payload)


def status(payload: bytes) -> str:
    """retail | legacy (an earlier release of this owner: the beta-77 curves and weights only, b778's layer with the
    retail retirement decision, the b780 constants (v0.9 and the b81 integration), every b81 site with the class
    generator's earlier rookie birth base, or b81 league-aging before #47 / #47b ('b81_r2', 'b81_47')) | applied | foreign."""

    try:
        if not _guards_hold(payload):
            return "foreign"
        current = _states(payload, "b81")
        if current == ({"applied"}, {"applied"}, {"applied"}):
            return "legacy" if _rookie_birth_state(payload) == "legacy" else "applied"
        for earlier in ("b811", *PREVIOUS_B81_TARGETS):   # beta 81 and 81.1; b81 #47 / #47b: the league-aging tables before this one
            if _states(payload, earlier) == ({"applied"}, {"applied"}, {"applied"}):
                return "legacy"
        data, career, retire = _states(payload, "b780")
    except (ProgressionError, ValueError, struct.error, IndexError, KeyError):
        return "foreign"
    if len(data) != 1 or len(career) != 1 or len(retire) != 1 or "foreign" in data | career | retire:
        return "foreign"
    return {("retail", "retail", "retail"): "retail", ("applied", "retail", "retail"): "legacy",
            ("applied", "applied", "retail"): "legacy",
            ("applied", "applied", "applied"): "legacy"}.get((data.pop(), career.pop(), retire.pop()), "foreign")


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    state = status(payload)
    if state == "foreign":
        original_tables(payload)      # raises with a plain sentence when the tables are the reason
    _require(state in ("retail", "legacy"), f"progression sites are {state}, not retail")
    buf = bytearray(payload)
    sections = _sections(payload)
    touched = set()
    edits = []
    sites = _career_sites(payload) + _retirement_sites() + _data_sites(payload)
    for label, va, before, after in sites:
        off = _offset(payload, va)
        old = bytes(buf[off: off + len(after)])
        buf[off: off + len(after)] = after
        touched.add(_section_for_offset(sections, off).index)
        edits.append({"label": label, "va": f"0x{va:x}", "file_offset": f"0x{off:x}", "bytes": len(after),
                      "changed": sum(1 for a, b in zip(old, after) if a != b)})
    for section in sections:
        if section.index in touched:
            d = section.header_offset + 36
            buf[d: d + 20] = section_digest(bytes(buf), section)
    patched = bytes(buf)
    from . import nfl2k5_season_length as season   # noqa: PLC0415
    patched, rookie_receipt = season.upgrade_rookie_birth(patched)
    _require(status(patched) == "applied", "post-apply verification failed")
    changed = sum(1 for a, b in zip(payload, patched) if a != b)
    code, labels, dd = career_layout(patched)
    return patched, {"edits": edits, "changed_bytes": changed, "sections_repinned": sorted(touched),
                     "upgraded_from_legacy": state == "legacy", "rookie_birth": rookie_receipt,
                     "shape": {k: {"growth_by_year_5": v[0], "extra_decline_per_year": v[1], "decline_after_year": v[2],
                                   "retail_change_kept": v[3] if len(v) > 3 else 1.0}
                               for k, v in SHAPE.items()},
                     "spread": SPREAD, "age_at_year": AGE_AT_YEAR,
                     "retirement_base_years": dict(zip(POSITIONS, NFL_RETIRE_BASE)),
                     "retirement_rule": {"by": "age", "position_age": dict(zip(POSITIONS, (b + 24 for b in NFL_RETIRE_BASE))),
                                         "contributor_starting_rows": dict(zip(POSITIONS, RETIRE_STARTERS)),
                                         "contributor_games": RETIRE_GAMES, "contributor_floor": RETIRE_FLOOR,
                                         "producing_step": RETIRE_PRODUCING_STEP, "age_offset": RETIRE_AGE_OFFSET,
                                         "overall_steps": list(RETIRE_OVERALL_STEP), "chances": list(RETIRE_P),
                                         "franchise_year_damping": False,
                                         "unsigned_specialist_age": SPECIALIST_FREE_AGENT_AGE,
                                         "unsigned_specialist_hold_years": "birth day & 3",
                                         "code_bytes": retirement_code()[1]["used"], "code_capacity": RETIRE_SIZE},
                     "form_code_bytes": labels["used"], "form_code_capacity": PERF_SIZE,
                     "decline_tables": {f"{c}/{g}": list(v[DD_FIRST_YEAR:]) for (c, g), v in sorted(dd.items())},
                     "qb_rule": {"min_attempts": QB_MIN_ATTEMPTS, "young_max_years_pro": QB_YOUNG_MAX_YEARS,
                                 "level_edges_x10": list(QB_LEVEL_EDGES), "mini": [list(r) for r in QB_MINI]},
                     "rb_production_shift_yards": list(RB_PRODUCTION_SHIFT)}


__all__ = ["ProgressionError", "CURVES_VA", "CURVES_SIZE", "WEIGHTS_VA", "WEIGHTS_SIZE", "PROFILES_VA", "TABLES",
           "SHAPE", "SPREAD", "PERF_VA", "PERF_SIZE", "AGING_CALL_VA", "MINI_LOAD_VA", "RETIRE_BASE_VA",
           "RETAIL_RETIRE_BASE", "NFL_RETIRE_BASE", "PERF_RULES", "D_TARGET", "CLASSES", "GROUPS", "QB_MINI",
           "RETIRE_VA", "RETIRE_SIZE", "RETIRE_STARTERS", "RETIRE_GAMES", "RETIRE_PRODUCING_STEP", "RETIRE_AGE_OFFSET",
           "RETIRE_FLOOR", "RETIRE_OVERALL_STEP", "RETIRE_P", "RETAIL_RETIRE_P", "SPECIALIST_FREE_AGENT_AGE", "AGE_AT_YEAR",
           "RB_PRODUCTION_SHIFT", "PREVIOUS_SHAPE", "PREVIOUS_D_TARGET", "PREVIOUS_NFL_RETIRE_BASE",
           "apply", "career_code", "retirement_code", "retirement_chance", "career_layout", "decline_tables", "decode_curves", "decode_weights",
           "original_tables", "patched_tables", "reshape_curve", "rounding_notes", "spread_weights", "status"]
