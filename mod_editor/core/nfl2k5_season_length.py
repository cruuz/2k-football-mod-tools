"""Franchise season year, postseason calendar and 18-week season length for ESPN NFL 2K5 (executable patch).

Everything below was read from the retail ``default.xbe`` (sha256 73105b17...) with Ghidra and capstone;
nothing has been witnessed in xemu yet. Independent groups have ``status``/``apply``:

``year`` -- the franchise calendar year is ``2004 + season index`` at five code sites (the sixth,
  the preseason generator's ``add al,4``, went away with the ``preseason`` group's in-place rewrite of
  that generator: it now takes its year from the template).  The group also carries the two sites
  that make **player ages** follow the year: the rookie generator FUN_002be6f0 seeds every drafted
  player's two-digit birth year as ``(season + 80..82) % 100`` (``add ebx,0x50`` / ``add edi,0x52`` at
  0x2BE815 / 0x2BE806, i.e. born 1980-82 in the first season -- 22 years too old in a 2026
  franchise), so the base moves with the year (2026: 102..104 -> 02..04), and the player card's
  DOB line (FUN_00145d20, "%d/%d/%d" with the raw two-digit year) is rewritten in place to print a
  four-digit year (two-digit years up to ``year + 4 - 2000`` are 2000s).  There is no age
  arithmetic in these card/creation paths: the roster spreadsheet shows HT/WT/YRS PRO/COLLEGE and
  the card shows DOB, so the 2004 roster's players keep their 2004 birth dates until the roster
  changes. Four ``imm32``
  sites format the year for the UI (FUN_00247ac0 ``add eax,0x7d4`` -> the "%d" year string,
  cb_001c1830 and FUN_0024c480 date lines ``lea edx,[eax+ecx+0x7d4]`` (+1 for months before June),
  FUN_0021b5f0 season history ``add edx,0x7d4``) and two ``imm8`` sites seed the schedule generators'
  two-digit year (``add al,4`` in the regular-season generator FUN_002bf270 at 0x2BF5C0 and in the
  preseason generator FUN_002bec20 at 0x2BEF6A: Thanksgiving of ``2000 + 4 + season`` anchors every
  generated calendar).  ``apply(year=2026)`` writes 2026 / 26 to all six.

``created_player_dates`` -- the shared Create Player initializer and Birth Year controls:
  January 1, year minus 22, and year minus 45 through year minus 18. The editor uses a seven-bit
  year-minus-1900 value (104 for 2004), not just year modulo 100. MyCareer keeps its next-season
  draft default and defers to these controls when this complete policy is installed. This group
  ships with the season option but is not a calendar-engine dependency: standalone MyCareer
  owns three legacy upper-limit edits, which must not make the calendar year group foreign.

``calendar`` -- the twelve postseason kickoff records live in ``.data`` at 0xACD6C8 (8 bytes each:
  ``[0][home][away][month][day][0][hour12][minute]``; the season-start routine FUN_002a7e50 copies them
  into grid rows WC/WC/WC/WC/DIV/DIV/DIV/DIV/CONF/CONF/SB/PB with the teams filled in).  Retail dates
  are the 2004-05 postseason (Jan 8/9, 15/16, 23, 30, Feb 6).  The 2026-27 preset uses the league's
  published dates (Wild Card Jan 16-17, Divisional Jan 23-24, Championship Jan 31, Super Bowl LXI
  Feb 14 2027) with the standard kickoff windows; the exact playoff kickoff times are announced in
  January and can be edited by hand.  The Super Bowl venue selector FUN_001332b0 picks the neutral
  stadium by season index through a five-entry jump table at 0x133354 (s40 Jacksonville, s42 Detroit,
  s43 Miami, s41 Glendale, s44 Los Angeles, then s45); the preset points season 0 at the Los Angeles
  entry as the original geographic stand-in for SoFi. When the SoFi model is installed, the builder keeps
  season 0 at s40, where that model supplies the neutral LXI field. Without SoFi the s44 default stays.

``season_length`` -- the schedule grid is 22 rows x 17 slots (``.data`` 0xE57C40, FUN_000c4f10).  Retail
  uses rows 0-16 for the 17 regular-season weeks and 17-21 for Wild Card, Divisional, Conference,
  Super Bowl and Pro Bowl.  Eighteen regular weeks need row 17, so the postseason moves to rows 18-21
  and the Pro Bowl (a placeholder game between teams 32/33) is dropped: the grid has no row 22.  The
  number of simulated weeks per stage is data (byte +4 of the Season row of the stage table at
  ``.rdata`` 0x515140: 0x11 -> 0x12); the Wild Card row is hard-coded once at the Postseason transition
  (FUN_002480b0 ``mov ecx,0x11`` -> 0x12) and read back from ``DAT_00e576b0`` by the season-start
  routine, so most row arithmetic follows.  What is left are literal comparisons against rows
  16/17/18/19/20/21 in 40 sites (round predicates FUN_00133a30..FUN_00133af0, the weekly tick, the
  schedule screen, standings/momentum, injuries, weekly prep, the two schedule-copy loops that stop at
  the address of row 17, and the generator's own week loops), every one listed in ``WEEK_SITES`` with
  the instruction it lives in.  The Pro Bowl record write in FUN_002a7e50 is jumped over and the row
  bound it leaves in ``DAT_00e576b0`` stays 22.

  2026-09-03 second pass: a capstone walk of every call to the week/row accessors found 94 more row
  literals the first sweep missed (``_MISSED_ROW_SITES``): the seven bracket-advance routines at
  0x2471B0..0x247690 (49 ``mov ecx,row`` immediates -- without them the 18-week postseason would read
  week 18 as the wild-card row and write the divisional round into the wild-card row), the bracket
  membership test FUN_002476c0, the champion lookup FUN_00247a20, the draft order FUN_0031e210, the
  Pro Bowl coaches, the Super Bowl presentation, the owner-goal callbacks at 0x2BA240.., three UI
  callbacks and the Playoff Picture's week thresholds.

``playoffs_14`` -- the 2020+ seven-seed / six-wild-card-game bracket, implemented in
  ``nfl2k5_playoffs14`` and exposed here as a fourth group so one ``apply`` builds the 2026 executable.

Pattern-checked against the retail bytes, touched section digests recomputed.  Unverified at runtime
(the bracket code has been executed under the unicorn emulator, see tests/nfl2k5_playoffs14_test.py).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Mapping, Sequence

from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest

IMAGE_BASE = 0x10000
RETAIL_YEAR = 2004
DEFAULT_YEAR = 2026
RETAIL_REGULAR_WEEKS = 17
PATCHED_REGULAR_WEEKS = 18
GRID_ROWS = 22
GRID_SLOTS = 17
GRID_VA = 0x00E57C40
GRID_ROW_BYTES = GRID_SLOTS * 8
STAGE_TABLE_VA = 0x00515140
SEASON_WEEKS_VA = STAGE_TABLE_VA + 8 * 16 + 4        # Season row, byte +4 = weeks to simulate
POSTSEASON_WEEKS_VA = STAGE_TABLE_VA + 9 * 16 + 4    # Postseason row, byte +4
POSTSEASON_TABLE_VA = 0x00ACD6C8
POSTSEASON_RECORDS = 12
SB_VENUE_TABLE_VA = 0x00133354
SB_VENUE_CASES = {"s40_jacksonville": 0x001332C5, "s42_detroit": 0x001332CC, "s43_miami": 0x001332D3,
                  "s41_glendale": 0x001332DA, "s44_los_angeles": 0x001332E1}
SOFI_SB_VENUE = "s40_jacksonville"  # key describes the retail slot, not the installed building


class SeasonLengthError(ValueError):
    """The season patch cannot be applied to this executable."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SeasonLengthError(message)


@dataclass(frozen=True)
class Site:
    label: str
    va: int                 # address of the first patched byte
    retail: bytes
    patched: bytes
    note: str
    legacy: bytes = b""     # earlier patched bytes still read as applied (b81 league-aging: the rookie birth base)

    @property
    def size(self) -> int:
        return len(self.retail)


def _u32(value: int) -> bytes:
    return struct.pack("<I", value)


# -- year -----------------------------------------------------------------------------------------

_YEAR_IMM32 = (
    ("ui_year_string", 0x00247AC7, "FUN_00247ac0: add eax,0x7d4 -> the franchise year '%d' string"),
    ("date_line_year", 0x001C1847, "cb_001c1830: lea edx,[eax+ecx+0x7d4] -> '<Month> <day>, <year>'"),
    ("history_year", 0x0021B6FE, "FUN_0021b5f0: add edx,0x7d4 -> season history / records year"),
    ("schedule_row_year", 0x0024C7C1, "FUN_0024c480: lea edx,[eax+ecx+0x7d4] (+1 when month < June)"),
)
_YEAR_IMM8 = (
    ("regular_season_generator_year", 0x002BF5C1, "FUN_002bf270: add al,4 -> Thanksgiving anchor year (2000+)"),
)
# The preseason generator's own ``add al,4`` (0x2BEF6B) is inside the region the ``preseason`` group
# rewrites; the rewritten generator anchors on the template's year byte instead.

# -- player ages: the rookie birth-year seed and the DOB line ------------------------------------
ROOKIE_BIRTH_BASE_VA = 0x002BE817    # FUN_002be6f0: add ebx,0x50 -> low end of the two-digit birth year
ROOKIE_BIRTH_TOP_VA = 0x002BE808     # FUN_002be6f0: add edi,0x52 -> high end (rand % 3 spread)
RETAIL_ROOKIE_BIRTH_BASE = 0x50      # 2004 - 1924: rookies born 1980..1982
DOB_FORMATTER_VA = 0x00145D20        # FUN_00145d20: player card "DOB:" value, "%d/%d/%d" (month, day, yy)
DOB_FORMATTER_SIZE = 0x70            # up to FUN_00145d90 (15 nop bytes of slack in retail)
DOB_FORMAT_STRING_VA = 0x00E7CBEC    # "%d/%d/%d" (kept: the year argument becomes four digits)
DOB_LINE_BUFFER_INDEX_VA = 0x00BD7590
DOB_LINE_BUFFER_VA = 0x00BD7594
DOB_LINE_NEXT_FN = 0x00145840        # advances the rotating 0x200-byte text buffer
DOB_LINE_FORMAT_FN = 0x0004A410      # swprintf-like (ecx = buffer, edx = size, fmt, args)
RETAIL_DOB_FORMATTER = bytes.fromhex(
    "83ec0ce818fbffff8b41188bc88bd0c1e91583e17fc1e80c83e00f894c24088b0d9075bd00c1ea108944240083e21f8d44240050c1e1098954240868eccbe70081c19475bd00ba00010000e8a046f0ffa19075bd00c1e009059475bd0083c40cc3909090909090909090909090909090"
)


def rookie_birth_base(year: int) -> int:
    """Two-digit birth year base of a first-season draft class: ``year - 1923`` (2026 -> 103 -> '03').

    b81 league-aging: retail's ``year - 1924`` (born 1980-82 for the 2005 draft, kept
    by the 2026 port as born 2002-04 for the 2027 draft) made every generated rookie about a year older than real
    rookies (season-end saves of ten simulated seasons: 23.66 on 1 September in the rookie season, the real 2026
    rookies 22.76). One year later: born 2003-05 for the 2027 draft, about 22.7. Images written with the earlier base
    still read as applied (``Site.legacy``); ``upgrade_rookie_birth`` moves them in place."""
    base = year - 1923
    _require(0 < base and base + 2 < 0x80, "rookie birth-year base must fit a signed imm8 (year <= 2048)")
    return base


def previous_rookie_birth_base(year: int) -> int:
    """The base images built before b81 league-aging carry (``year - 1924``)."""
    return year - 1924


def dob_pivot(year: int) -> int:
    """Two-digit years up to this value print as 2000s on the DOB line (2004 -> 8, 2026 -> 30)."""
    return (year + 4 - 2000) % 100


def dob_formatter_bytes(year: int, *, birth_year_helper: int | None = None) -> bytes:
    """FUN_00145d20 rewritten to print a four-digit birth year (same buffer, format and calls)."""
    pivot = dob_pivot(year)
    code = bytearray()
    code += bytes.fromhex("83ec0c")                                                   # sub esp,0xc
    code += b"\xe8" + struct.pack("<i", DOB_LINE_NEXT_FN - (DOB_FORMATTER_VA + len(code) + 5))
    code += bytes.fromhex("8b4118")                                                   # mov eax,[ecx+0x18]
    code += bytes.fromhex("8bd0")                                                     # mov edx,eax
    code += bytes.fromhex("c1e815")                                                   # shr eax,0x15
    code += bytes.fromhex("83e07f")                                                   # and eax,0x7f
    if birth_year_helper is None:
        code += bytes.fromhex("83f8") + bytes([pivot])
        code += bytes.fromhex("8d88") + struct.pack("<I", 1900)
        code += bytes.fromhex("770383c164")
    else:
        code += b"\xe8" + struct.pack("<i", birth_year_helper - (DOB_FORMATTER_VA + len(code) + 5))
        code += bytes.fromhex("8bc8")  # ECX full birth year; EDX packed DOB preserved
    code += bytes.fromhex("894c2408")                                                 # mov [esp+8],ecx
    code += bytes.fromhex("8bc2")                                                     # mov eax,edx
    code += bytes.fromhex("c1e80c")                                                   # shr eax,0xc
    code += bytes.fromhex("83e00f")                                                   # and eax,0xf (month)
    code += bytes.fromhex("890424")                                                   # mov [esp],eax
    code += bytes.fromhex("c1ea10")                                                   # shr edx,0x10
    code += bytes.fromhex("83e21f")                                                   # and edx,0x1f (day)
    code += bytes.fromhex("89542404")                                                 # mov [esp+4],edx
    code += bytes.fromhex("8b0d") + struct.pack("<I", DOB_LINE_BUFFER_INDEX_VA)      # mov ecx,[index]
    code += bytes.fromhex("8d0424")                                                   # lea eax,[esp]
    code += bytes.fromhex("50")                                                       # push eax
    code += bytes.fromhex("c1e109")                                                   # shl ecx,9
    code += b"\x68" + struct.pack("<I", DOB_FORMAT_STRING_VA)                        # push fmt
    code += bytes.fromhex("81c1") + struct.pack("<I", DOB_LINE_BUFFER_VA)             # add ecx,buffer
    code += bytes.fromhex("ba00010000")                                               # mov edx,0x100
    code += b"\xe8" + struct.pack("<i", DOB_LINE_FORMAT_FN - (DOB_FORMATTER_VA + len(code) + 5))
    code += b"\xa1" + struct.pack("<I", DOB_LINE_BUFFER_INDEX_VA)                    # mov eax,[index]
    code += bytes.fromhex("c1e009")                                                   # shl eax,9
    code += b"\x05" + struct.pack("<I", DOB_LINE_BUFFER_VA)                          # add eax,buffer
    code += bytes.fromhex("83c40c")                                                   # add esp,0xc
    code += bytes.fromhex("c3")                                                       # ret
    _require(len(code) <= DOB_FORMATTER_SIZE, "DOB formatter rewrite does not fit")
    return bytes(code) + b"\x90" * (DOB_FORMATTER_SIZE - len(code))


def year_sites(year: int) -> tuple[Site, ...]:
    _require(2000 <= year <= 2098, "year must be 2000..2098 (two-digit generator years)")
    sites = [Site(label, va, _u32(RETAIL_YEAR), _u32(year), note) for label, va, note in _YEAR_IMM32]
    sites += [Site(label, va, bytes([RETAIL_YEAR - 2000]), bytes([year - 2000]), note)
              for label, va, note in _YEAR_IMM8]
    base = rookie_birth_base(year)
    sites += [
        Site("rookie_birth_base", ROOKIE_BIRTH_BASE_VA, bytes([RETAIL_ROOKIE_BIRTH_BASE]), bytes([base]),
             "FUN_002be6f0: add ebx,imm8 -> draft-class birth year = (season + base + 0..2) % 100",
             bytes([previous_rookie_birth_base(year)])),
        Site("rookie_birth_top", ROOKIE_BIRTH_TOP_VA, bytes([RETAIL_ROOKIE_BIRTH_BASE + 2]), bytes([base + 2]),
             "FUN_002be6f0: add edi,imm8 -> the top of the same three-year spread",
             bytes([previous_rookie_birth_base(year) + 2])),
        Site("dob_four_digit_year", DOB_FORMATTER_VA, RETAIL_DOB_FORMATTER, dob_formatter_bytes(year),
             f"FUN_00145d20 rewritten: player-card DOB prints a four-digit year (two-digit <= {dob_pivot(year)} -> 2000s)"),
    ]
    return tuple(sites)


CAP_YEAR_MASK = 0x0FE00000
CAP_SHARED_YEAR_LABELS = frozenset(("cap_year_up_limit", "cap_year_down_wrap_clear", "cap_year_down_wrap_set"))


def created_player_date_sites(year: int) -> tuple[Site, ...]:
    """Pinned native instructions; no cave, save migration, or live-season dependency.

    CAP is also entered outside a Franchise, where the live season index can be stale.
    Use the same build year as the season owner. MyCareer's draft route already adjusts
    its default by one year. The creation range is fixed to the disc's starting season.
    """
    low, default, high = year - 1945, year - 1922, year - 1918
    _require(2000 <= year <= 2045 and 0 <= low < default < high <= 127,
             "Create Player years must fit year-minus-1900 in seven bits (year 2000..2045)")
    def instruction(label, va, before, after, note):
        return Site(label, va, bytes.fromhex(before), after, note)
    clear = bytes.fromhex("81e1") + _u32(~CAP_YEAR_MASK & 0xFFFFFFFF)
    return (
        instruction("cap_default_birth", 0xC0ADC, "81c90010e109",
                    b"\x81\xc9" + _u32((default << 21) | 0x11000),
                    "FUN_000c0a80: zeroed new record receives January 1, starting year minus 22"),
        instruction("cap_year_up_limit", 0x343D3A, "80fa54", b"\x80\xfa" + bytes([high]),
                    "Birth Year next: wrap after starting year minus 18"),
        instruction("cap_year_up_wrap_clear", 0x343D42, "81e1ffffdff6", clear,
                    "Birth Year next wrap: clear only the seven year bits"),
        instruction("cap_year_up_wrap_set", 0x343D48, "81c90000c006", b"\x81\xc9" + _u32(low << 21),
                    "Birth Year next wrap: starting year minus 45"),
        instruction("cap_year_down_limit", 0x343D8A, "80fa36", b"\x80\xfa" + bytes([low]),
                    "Birth Year previous: wrap below starting year minus 45"),
        instruction("cap_year_down_wrap_clear", 0x343D92, "81e1ffff9ffa", clear,
                    "Birth Year previous wrap: clear only the seven year bits"),
        instruction("cap_year_down_wrap_set", 0x343D98, "81c90000800a", b"\x81\xc9" + _u32(high << 21),
                    "Birth Year previous wrap: starting year minus 18"),
        instruction("cap_year_display_pivot", 0x346B56, "83f804", b"\x83\xf8" + bytes([year - 2000]),
                    "Birth Year display: recognize normalized 2000s through the starting year"),
        instruction("cap_birth_leap_2000", 0x34318D, "85d2740a", bytes.fromhex("85d29090"),
                    "CAP month length: allow Feb 29 in 2000; the supported range has no non-leap century"),
    )


# -- calendar -------------------------------------------------------------------------------------

def postseason_record(month: int, day: int, hour12: int, minute: int) -> bytes:
    _require(1 <= month <= 12 and 1 <= day <= 31, "postseason date out of range")
    _require(0 <= hour12 <= 12 and 0 <= minute <= 59, "postseason kickoff out of range")
    return bytes([0, 0, 0, month, day, 0, hour12 % 12, minute])


RETAIL_POSTSEASON = (
    (1, 8, 0, 30), (1, 8, 4, 5), (1, 9, 0, 35), (1, 9, 4, 15),        # wild card (2005)
    (1, 15, 0, 35), (1, 15, 4, 15), (1, 16, 0, 40), (1, 16, 4, 15),  # divisional
    (1, 23, 1, 35), (1, 23, 4, 15),                                  # conference championships
    (1, 30, 4, 0),                                                   # Super Bowl XXXIX
    (2, 6, 4, 0),                                                    # Pro Bowl placeholder
)
# 2026-27 dates: Wild Card Jan 16-18, Divisional Jan 23-24, Championship Jan 31, Super Bowl LXI
# Feb 14 2027 (NFL schedule release, May 14 2026).  2K5 plays four wild-card games (12-team bracket).
CALENDAR_2026 = (
    (1, 16, 4, 30), (1, 16, 8, 15), (1, 17, 1, 0), (1, 17, 4, 30),
    (1, 23, 4, 30), (1, 23, 8, 15), (1, 24, 3, 0), (1, 24, 6, 30),
    (1, 31, 3, 0), (1, 31, 6, 30),
    (2, 14, 6, 30),
    (2, 7, 3, 0),
)
POSTSEASON_LABELS = ("wild_card_1", "wild_card_2", "wild_card_3", "wild_card_4", "divisional_1",
                     "divisional_2", "divisional_3", "divisional_4", "conference_1", "conference_2",
                     "super_bowl", "pro_bowl")


def postseason_table(records: Sequence[tuple[int, int, int, int]]) -> bytes:
    _require(len(records) == POSTSEASON_RECORDS, f"exactly {POSTSEASON_RECORDS} postseason records")
    return b"".join(postseason_record(*r) for r in records)


def calendar_sites(records: Sequence[tuple[int, int, int, int]] = CALENDAR_2026,
                   super_bowl_venue: str = "s44_los_angeles") -> tuple[Site, ...]:
    _require(super_bowl_venue in SB_VENUE_CASES, f"unknown Super Bowl venue key {super_bowl_venue}")
    return (
        Site("postseason_dates", POSTSEASON_TABLE_VA, postseason_table(RETAIL_POSTSEASON),
             postseason_table(records), "12 kickoff records copied into the postseason rows by FUN_002a7e50"),
        Site("super_bowl_venue_season0", SB_VENUE_TABLE_VA, _u32(SB_VENUE_CASES["s40_jacksonville"]),
             _u32(SB_VENUE_CASES[super_bowl_venue]), "FUN_001332b0 jump table entry for season index 0"),
    )


# -- season length (17 -> 18 regular-season weeks, Pro Bowl row dropped) ----------------------------

def _cmp8(label: str, va: int, retail: int, patched: int, note: str) -> Site:
    return Site(label, va, bytes([retail]), bytes([patched]), note)


ROW17_END_VA = GRID_VA + 17 * GRID_ROW_BYTES      # 0xE58548: first byte after the 17 retail regular rows
ROW18_END_VA = GRID_VA + 18 * GRID_ROW_BYTES      # 0xE585D0

# v0.6 missed this independent comparison in the weekly awards dispatcher.
# Keep the repair separate from WEEK_SITES so existing calendar overlays still
# validate and can be upgraded without reinstalling their code or allocations.
AWARDS_WEEK_VA = 0x00116D6E


def repair_awards_timing(payload: bytes) -> tuple[bytes, dict]:
    """Compute annual awards after the last regular week, including old builds.

    0x135310 calls 0x116920 only when the week's last game is committed. Its
    ``cmp ebp,16`` was left behind when the regular season grew to 18 weeks.
    Validate the complete comparison/branch and the native season-week count;
    change only its immediate and the containing section's digest.
    """
    sections = _sections(payload)
    weeks_at = _offset(payload, SEASON_WEEKS_VA, sections)
    weeks = payload[weeks_at]
    _require(weeks in (17, 18), "foreign regular-season week count")
    at = _offset(payload, AWARDS_WEEK_VA, sections)
    _require(payload[at - 2:at] == b"\x83\xfd"
             and payload[at + 1:at + 7] == bytes.fromhex("0f85ef000000")
             and payload[at] in (16, 17), "foreign annual-awards week comparison")
    desired = weeks - 1
    receipt = {"award_week": weeks, "va": hex(AWARDS_WEEK_VA),
               "already_applied": payload[at] == desired}
    if receipt["already_applied"]:
        return payload, receipt
    out = bytearray(payload)
    out[at] = desired
    section = _section_for_offset(sections, at)
    digest_at = section.header_offset + 36
    out[digest_at:digest_at + 20] = section_digest(bytes(out), section)
    return bytes(out), receipt

# b81 sportscenter (review N3): FUN_0021da50, the injury duration class, calls a player back after the Super Bowl when
# his return week (weeks played + weeks out) reaches the regular weeks + 5: retail ``cmp edi,0x16`` (17 + 5) at
# 0x21DA97, then class 2 or 3 ("out for the playoffs / the season"); below it, a return in the postseason is class 1.
# The week sweep moved this function's four 17 -> 18 compares (WEEK_SITES "injury_beyond_regular_*") but left this
# one, so with 18 weeks a return in week 22 (the Super Bowl) read "out for the season" (SportsCenter's Injured Reserve
# page uses the class). Like repair_awards_timing: a repair outside WEEK_SITES, so existing installs still validate
# and are upgraded in place by the build (mod_build's 2026-season step) and the v0.9 update (its SportsCenter chain).
# Review N8, the same function's preseason path: in the Preseason stage (7) the weeks played count preseason rows
# (the stage change sets the row bound 0xE576B0 from the stage table, 0x247B2A), and ``lea edi,[eax+esi-5]`` at
# 0x21DA72 turns them into regular-season weeks by subtracting retail's 5 preseason weeks. The preseason group plays 4
# (stage table 0x5151B4: 5 -> 4), so a preseason injury's return week came out one week early: its displacement byte
# 0x21DA75 follows the native preseason week count (-5 or -4), in the same repair.
INJURY_SEASON_END_VA = 0x0021DA99   # the imm8 of cmp edi,imm8 at 0x21DA97 (then jge 0x21DACE: 7d 32)
INJURY_PRESEASON_OFFSET_VA = 0x0021DA75   # the disp8 of lea edi,[eax+esi+disp8] at 0x21DA72 (then jmp 0x21DA81: eb 09)
STAGE_PRESEASON_WEEKS_VA = 0x005151B4     # stage table row 7 (Preseason) byte +4 (nfl2k5_preseason: 5 -> 4)


def repair_injury_season_end(payload: bytes) -> tuple[bytes, dict]:
    """Move FUN_0021da50's calendar constants to the native calendar: the after-the-Super-Bowl return boundary to the
    regular-season length + 5 (N3), and the preseason path's offset to minus the preseason week count (N8).

    Validates each whole instruction and its neighbour, the stage table's season week count (17 or 18) and preseason
    week count (5 or 4); changes only the two bytes and the containing section's digest. Idempotent; the retail
    calendar keeps 22 and -5."""
    sections = _sections(payload)
    weeks = payload[_offset(payload, SEASON_WEEKS_VA, sections)]
    _require(weeks in (17, 18), "foreign regular-season week count")
    preseason = payload[_offset(payload, STAGE_PRESEASON_WEEKS_VA, sections)]
    _require(preseason in (4, 5), "foreign preseason week count")
    at = _offset(payload, INJURY_SEASON_END_VA, sections)
    _require(payload[at - 2:at] == b"\x83\xff" and payload[at + 1:at + 3] == b"\x7d\x32"
             and payload[at] in (22, 23), "foreign injury return-week comparison")
    pre_at = _offset(payload, INJURY_PRESEASON_OFFSET_VA, sections)
    _require(payload[pre_at - 3:pre_at] == b"\x8d\x7c\x30" and payload[pre_at + 1:pre_at + 3] == b"\xeb\x09"
             and payload[pre_at] in (0xFB, 0xFC), "foreign preseason injury offset")
    desired, desired_pre = weeks + 5, (-preseason) & 0xFF
    receipt = {"return_week": desired, "va": hex(INJURY_SEASON_END_VA), "before": payload[at],
               "preseason_weeks": preseason, "preseason_va": hex(INJURY_PRESEASON_OFFSET_VA),
               "preseason_before": payload[pre_at] - 0x100,
               "already_applied": payload[at] == desired and payload[pre_at] == desired_pre}
    if receipt["already_applied"]:
        return payload, receipt
    out = bytearray(payload)
    out[at] = desired
    out[pre_at] = desired_pre
    section = _section_for_offset(sections, at)
    _require(_section_for_offset(sections, pre_at).header_offset == section.header_offset, "split injury class")
    digest_at = section.header_offset + 36
    out[digest_at:digest_at + 20] = section_digest(bytes(out), section)
    return bytes(out), receipt



# The owner's goal at the end of a season (0x2BA620 -> 0x2BA230; the club's goal is +0x134). Goal 6, "two playoff wins",
# adds the club's wins in five rows of the schedule through 0xC75A0, retail 21 (Pro Bowl), 20, 19, 18 and 17. The week
# sweep made that 22, 21, 20, 19 and 18, but the schedule ends with row 21: "row 22" is the table of quarter scores behind
# it (0xE587F0), and the reader 0xC4FD0 jumps through a table of eight entries with whatever stands there: 17 of the first
# week's quarter scores, and one of 8 or more is nearly always among them. A coach with that goal got a freeze after the
# Super Bowl (12/28, a league's fourth season, 10 points); 3 there read as a game played. No club wins a Pro Bowl, so its
# call gives 0 now. The other use of row 22 (0x2BA302) asks 0xC6920, which stops at the 22 rows.
# Like the two repairs above: outside WEEK_SITES, so existing installs still validate and are upgraded in place.
OWNER_GOAL_ROW_VA = 0x002BA257       # push edi; mov edx,row; mov ecx,esi; call 0xC75A0; mov edx,20 or 21
_OWNER_GOAL_CALL, _OWNER_GOAL_NONE = bytes.fromhex("e83cd3e0ff"), bytes.fromhex("31c0909090")     # xor eax,eax; nop x 3


def repair_owner_goal_row(payload: bytes) -> tuple[bytes, dict]:
    """With 18 weeks, count no wins in the dropped Pro Bowl's row, which does not exist (0x2BA25F). Idempotent; the retail
    calendar keeps its call; refuses anything else there."""
    sections = _sections(payload)
    weeks = payload[_offset(payload, SEASON_WEEKS_VA, sections)]
    _require(weeks in (17, 18), "foreign regular-season week count")
    at = _offset(payload, OWNER_GOAL_ROW_VA, sections)
    head, tail = bytes((0x57, 0xBA, weeks + 4, 0, 0, 0, 0x8B, 0xCE)), bytes((0xBA, weeks + 3, 0, 0, 0))
    call = payload[at + 8:at + 13]
    _require(payload[at:at + 8] == head and payload[at + 13:at + 18] == tail
             and call in ((_OWNER_GOAL_CALL, _OWNER_GOAL_NONE) if weeks == 18 else (_OWNER_GOAL_CALL,)),
             "foreign owner's goal rows")
    receipt = {"va": hex(OWNER_GOAL_ROW_VA + 8), "before": call.hex(),
               "already_applied": weeks == 17 or call == _OWNER_GOAL_NONE}
    if receipt["already_applied"]:
        return payload, receipt
    out = bytearray(payload)
    out[at + 8:at + 13] = _OWNER_GOAL_NONE
    section = _section_for_offset(sections, at)
    digest_at = section.header_offset + 36
    out[digest_at:digest_at + 20] = section_digest(bytes(out), section)
    return bytes(out), receipt


WEEK_SITES: tuple[Site, ...] = (
    _cmp8("stage_table_season_weeks", SEASON_WEEKS_VA, 0x11, 0x12,
          ".rdata stage table row 8 (+4): weeks simulated by the Season stage (FUN_00247b20 / FUN_002480b0)"),
    _cmp8("stage_table_postseason_weeks", POSTSEASON_WEEKS_VA, 0x05, 0x04,
          ".rdata stage table row 9 (+4): postseason rows without the Pro Bowl"),
    Site("postseason_first_row", 0x00248665, _u32(0x11), _u32(0x12),
         "FUN_002480b0 stage 9: mov ecx,0x11 -> set_week(wild card row)"),
    _cmp8("is_last_regular_week", 0x00133B01, 0x10, 0x11, "FUN_00133af0: stage 8 and week == 16"),
    _cmp8("is_wild_card_week", 0x00133AC1, 0x11, 0x12, "FUN_00133ab0: stage 9 and week == 17"),
    _cmp8("is_divisional_week", 0x00133AA1, 0x12, 0x13, "FUN_00133a90"),
    _cmp8("is_conference_week", 0x00133A81, 0x13, 0x14, "FUN_00133a70"),
    _cmp8("is_super_bowl_week", 0x00133A41, 0x14, 0x15, "FUN_00133a30 (also the Super Bowl stadium classifier)"),
    _cmp8("is_pro_bowl_week", 0x00133A61, 0x15, 0x16, "FUN_00133a50: never true once the Pro Bowl row is gone"),
    _cmp8("is_pro_bowl_week_param", 0x00133ADF, 0x15, 0x16, "FUN_00133ad0"),
    _cmp8("pro_bowl_ui_cb", 0x000EBA69, 0x15, 0x16, "cb_000eba62: week == 21 Pro Bowl presentation"),
    _cmp8("weekly_tick_conference_guard", 0x00247E8F, 0x13, 0x14, "FUN_00247d40 stage 9: week != conference"),
    _cmp8("weekly_tick_champion", 0x00247E99, 0x14, 0x15, "FUN_00247d40 stage 9: week == Super Bowl -> FUN_00247a20"),
    _cmp8("weekly_tick_eliminated_wc", 0x00247EFD, 0x11, 0x12, "FUN_00247d40: 'eliminated in the Wildcard Round'"),
    _cmp8("weekly_tick_eliminated_div", 0x00247F31, 0x12, 0x13, "FUN_00247d40: 'Division Championships'"),
    _cmp8("weekly_tick_eliminated_conf", 0x00247F65, 0x13, 0x14, "FUN_00247d40: 'Conference Championships'"),
    _cmp8("schedule_round_switch_base", 0x0024C836, 0xEF, 0xEE,
          "FUN_0024c480: add eax,-0x11 -> round-name jump table base (Wild Card row)"),
    _cmp8("super_bowl_week_cb_2c01fd", 0x002C0204, 0x14, 0x15, "cb_002c01fd: week != Super Bowl"),
    _cmp8("late_postseason_cb_2c28dd", 0x002C28E4, 0x14, 0x15, "cb_002c28dd: week > conference"),
    _cmp8("next_round_not_super_bowl", 0x00134652, 0x14, 0x15, "FUN_001345e0"),
    _cmp8("next_round_not_pro_bowl", 0x00134657, 0x15, 0x16, "FUN_001345e0"),
    _cmp8("momentum_regular_a", 0x0027D8D2, 0x11, 0x12, "FUN_0027d7d0: row == 17 / row < 17 (regular-season game)"),
    _cmp8("momentum_regular_b", 0x0027D941, 0x11, 0x12, "FUN_0027d7d0"),
    _cmp8("momentum_regular_c", 0x0027D983, 0x11, 0x12, "FUN_0027d7d0"),
    _cmp8("headline_regular_a", 0x0015E81D, 0x11, 0x12, "cb_0015e060: 6 < week < 17 headlines"),
    _cmp8("headline_regular_b", 0x0015E853, 0x11, 0x12, "cb_0015e060: 11 < week < 17 headlines"),
    _cmp8("headline_last_regular", 0x0015E887, 0x10, 0x11, "cb_0015e060: week == 16"),
    _cmp8("headline_conference", 0x0015E896, 0x13, 0x14, "cb_0015e060: week == 19"),
    _cmp8("injury_beyond_regular_a", 0x0021DAA9, 0x11, 0x12, "FUN_0021da50: injury weeks > 17"),
    _cmp8("injury_beyond_regular_b", 0x0021DAB3, 0x11, 0x12, "FUN_0021da50: displayed week > 17"),
    _cmp8("injury_beyond_regular_c", 0x0021DAB8, 0x11, 0x12, "FUN_0021da50: return row < 17"),
    _cmp8("injury_beyond_regular_d", 0x0021DAD7, 0x11, 0x12, "FUN_0021da50: displayed week <= 17"),
    _cmp8("weekly_prep_window_a", 0x002CEEB8, 0x10, 0x11, "FUN_002ceea0: displayed week < 16"),
    _cmp8("weekly_prep_window_b", 0x002CEE1B, 0x10, 0x11, "FUN_002cee10: displayed week < 16"),
    _cmp8("weekly_prep_stage_bound", 0x002CF6E1, 0x13, 0x14, "cb_002cf680: week < 19"),
    _cmp8("weekly_prep_week16_event", 0x002CF627, 0x10, 0x11, "FUN_002cf620: displayed week == 16 flavour event"),
    _cmp8("theme_by_week", 0x003607F8, 0x12, 0x13, "FUN_00360790: week < 18 presentation theme"),
    _cmp8("pregame_standings_a", 0x00132F4F, 0x10, 0x11, "FUN_00132ed0: week < 16 standings refresh"),
    _cmp8("pregame_regular_rows", 0x00132F92, 0x11, 0x12, "FUN_00132ed0: week < 17 regular-row copy"),
    Site("pregame_row_bound", 0x0013315C, _u32(ROW17_END_VA), _u32(ROW18_END_VA),
         "FUN_00132ed0: cmp eax,0xe58548 -> end of the regular-season rows"),
    _cmp8("pregame_standings_b", 0x001331F4, 0x10, 0x11, "FUN_00132ed0: week < 16"),
    _cmp8("sim_regular_rows", 0x00133D76, 0x11, 0x12, "FUN_00133cf0: week < 17 regular-row copy"),
    Site("sim_row_bound", 0x00133EE4, _u32(ROW17_END_VA), _u32(ROW18_END_VA),
         "FUN_00133cf0: cmp eax,0xe58548"),
    _cmp8("generator_thanksgiving_search", 0x002BF4CA, 0x11, 0x12, "FUN_002bf270: weeks 12..16 searched for the DAL/DET swap"),
    _cmp8("generator_marquee_weeks", 0x002BF5A7, 0x11, 0x12, "FUN_002bf270: prime-time pick per week"),
    _cmp8("generator_date_weeks", 0x002BF744, 0x11, 0x12, "FUN_002bf270: re-dating loop (seasons after the first)"),
    _cmp8("generator_saturday_from", 0x002BF6CB, 0x0F, 0x10, "FUN_002bf270: Saturday games from week index 16"),
    Site("pro_bowl_record_skip", 0x002A82AE, bytes.fromhex("6820d7ac00"), bytes.fromhex("eb22909090"),
         "FUN_002a7e50: jump over the Pro Bowl record/flag writes (row 22 does not exist)"),
    Site("pro_bowl_row_bound", 0x002A82D2, bytes.fromhex("8d4e01"), bytes.fromhex("8bce90"),
         "FUN_002a7e50: DAT_00e576b0 = 22 instead of 23"),
)


# Sites the first sweep missed (found 2026-09-03 by walking every call to the week/row accessors with
# capstone; each is a row literal 0x11..0x15 or a displayed-week literal fed to them).  All +1.
_MISSED_ROW_SITES: tuple[Site, ...] = (
    _cmp8("bracket_row_2471b2", 0x002471B3, 0x13, 0x14, "FUN_002471b0 (Super Bowl from the conference winners)"),
    _cmp8("bracket_row_2471ca", 0x002471CB, 0x13, 0x14, "FUN_002471b0 (Super Bowl from the conference winners)"),
    _cmp8("bracket_row_2471e4", 0x002471E5, 0x14, 0x15, "FUN_002471b0 (Super Bowl from the conference winners)"),
    _cmp8("bracket_row_2471f2", 0x002471F3, 0x14, 0x15, "FUN_002471b0 (Super Bowl from the conference winners)"),
    _cmp8("bracket_row_2471fe", 0x002471FF, 0x14, 0x15, "FUN_002471b0 (Super Bowl from the conference winners)"),
    _cmp8("bracket_row_24720a", 0x0024720B, 0x13, 0x14, "FUN_002471b0 (Super Bowl from the conference winners)"),
    _cmp8("bracket_row_24721b", 0x0024721C, 0x13, 0x14, "FUN_002471b0 (Super Bowl from the conference winners)"),
    _cmp8("bracket_row_247272", 0x00247273, 0x12, 0x13, "FUN_00247270 (AFC conference game from the divisional winners)"),
    _cmp8("bracket_row_24728a", 0x0024728B, 0x12, 0x13, "FUN_00247270 (AFC conference game from the divisional winners)"),
    _cmp8("bracket_row_2472a1", 0x002472A2, 0x13, 0x14, "FUN_00247270 (AFC conference game from the divisional winners)"),
    _cmp8("bracket_row_2472af", 0x002472B0, 0x13, 0x14, "FUN_00247270 (AFC conference game from the divisional winners)"),
    _cmp8("bracket_row_2472bb", 0x002472BC, 0x13, 0x14, "FUN_00247270 (AFC conference game from the divisional winners)"),
    _cmp8("bracket_row_2472c7", 0x002472C8, 0x12, 0x13, "FUN_00247270 (AFC conference game from the divisional winners)"),
    _cmp8("bracket_row_2472d8", 0x002472D9, 0x12, 0x13, "FUN_00247270 (AFC conference game from the divisional winners)"),
    _cmp8("bracket_row_247325", 0x00247326, 0x12, 0x13, "FUN_00247320 (NFC conference game)"),
    _cmp8("bracket_row_24733a", 0x0024733B, 0x12, 0x13, "FUN_00247320 (NFC conference game)"),
    _cmp8("bracket_row_247358", 0x00247359, 0x13, 0x14, "FUN_00247320 (NFC conference game)"),
    _cmp8("bracket_row_247369", 0x0024736A, 0x13, 0x14, "FUN_00247320 (NFC conference game)"),
    _cmp8("bracket_row_247378", 0x00247379, 0x13, 0x14, "FUN_00247320 (NFC conference game)"),
    _cmp8("bracket_row_247387", 0x00247388, 0x12, 0x13, "FUN_00247320 (NFC conference game)"),
    _cmp8("bracket_row_247398", 0x00247399, 0x12, 0x13, "FUN_00247320 (NFC conference game)"),
    _cmp8("bracket_row_2473e2", 0x002473E3, 0x11, 0x12, "FUN_002473e0 (AFC divisional game 0 away = lowest wild-card winner)"),
    _cmp8("bracket_row_2473fa", 0x002473FB, 0x11, 0x12, "FUN_002473e0 (AFC divisional game 0 away = lowest wild-card winner)"),
    _cmp8("bracket_row_247411", 0x00247412, 0x12, 0x13, "FUN_002473e0 (AFC divisional game 0 away = lowest wild-card winner)"),
    _cmp8("bracket_row_24741f", 0x00247420, 0x12, 0x13, "FUN_002473e0 (AFC divisional game 0 away = lowest wild-card winner)"),
    _cmp8("bracket_row_24742b", 0x0024742C, 0x12, 0x13, "FUN_002473e0 (AFC divisional game 0 away = lowest wild-card winner)"),
    _cmp8("bracket_row_247437", 0x00247438, 0x11, 0x12, "FUN_002473e0 (AFC divisional game 0 away = lowest wild-card winner)"),
    _cmp8("bracket_row_247448", 0x00247449, 0x11, 0x12, "FUN_002473e0 (AFC divisional game 0 away = lowest wild-card winner)"),
    _cmp8("bracket_row_247482", 0x00247483, 0x11, 0x12, "FUN_00247480 (AFC divisional game 1 away)"),
    _cmp8("bracket_row_24749a", 0x0024749B, 0x11, 0x12, "FUN_00247480 (AFC divisional game 1 away)"),
    _cmp8("bracket_row_2474b4", 0x002474B5, 0x12, 0x13, "FUN_00247480 (AFC divisional game 1 away)"),
    _cmp8("bracket_row_2474c5", 0x002474C6, 0x12, 0x13, "FUN_00247480 (AFC divisional game 1 away)"),
    _cmp8("bracket_row_2474d4", 0x002474D5, 0x12, 0x13, "FUN_00247480 (AFC divisional game 1 away)"),
    _cmp8("bracket_row_2474e0", 0x002474E1, 0x11, 0x12, "FUN_00247480 (AFC divisional game 1 away)"),
    _cmp8("bracket_row_2474f1", 0x002474F2, 0x11, 0x12, "FUN_00247480 (AFC divisional game 1 away)"),
    _cmp8("bracket_row_247535", 0x00247536, 0x11, 0x12, "FUN_00247530 (NFC divisional game 2 away)"),
    _cmp8("bracket_row_24754a", 0x0024754B, 0x11, 0x12, "FUN_00247530 (NFC divisional game 2 away)"),
    _cmp8("bracket_row_247564", 0x00247565, 0x12, 0x13, "FUN_00247530 (NFC divisional game 2 away)"),
    _cmp8("bracket_row_247575", 0x00247576, 0x12, 0x13, "FUN_00247530 (NFC divisional game 2 away)"),
    _cmp8("bracket_row_247584", 0x00247585, 0x12, 0x13, "FUN_00247530 (NFC divisional game 2 away)"),
    _cmp8("bracket_row_247593", 0x00247594, 0x11, 0x12, "FUN_00247530 (NFC divisional game 2 away)"),
    _cmp8("bracket_row_2475a4", 0x002475A5, 0x11, 0x12, "FUN_00247530 (NFC divisional game 2 away)"),
    _cmp8("bracket_row_2475e5", 0x002475E6, 0x11, 0x12, "FUN_002475e0 (NFC divisional game 3 away)"),
    _cmp8("bracket_row_2475fa", 0x002475FB, 0x11, 0x12, "FUN_002475e0 (NFC divisional game 3 away)"),
    _cmp8("bracket_row_247611", 0x00247612, 0x12, 0x13, "FUN_002475e0 (NFC divisional game 3 away)"),
    _cmp8("bracket_row_247622", 0x00247623, 0x12, 0x13, "FUN_002475e0 (NFC divisional game 3 away)"),
    _cmp8("bracket_row_247631", 0x00247632, 0x12, 0x13, "FUN_002475e0 (NFC divisional game 3 away)"),
    _cmp8("bracket_row_247640", 0x00247641, 0x11, 0x12, "FUN_002475e0 (NFC divisional game 3 away)"),
    _cmp8("bracket_row_247651", 0x00247652, 0x11, 0x12, "FUN_002475e0 (NFC divisional game 3 away)"),
    _cmp8("in_bracket_row_2476c5", 0x002476C6, 0x11, 0x12, "FUN_002476c0: team appears in a wild-card game or hosts a divisional game"),
    _cmp8("in_bracket_row_2476dc", 0x002476DD, 0x11, 0x12, "FUN_002476c0: team appears in a wild-card game or hosts a divisional game"),
    _cmp8("in_bracket_row_2476ef", 0x002476F0, 0x11, 0x12, "FUN_002476c0: team appears in a wild-card game or hosts a divisional game"),
    _cmp8("in_bracket_row_247702", 0x00247703, 0x11, 0x12, "FUN_002476c0: team appears in a wild-card game or hosts a divisional game"),
    _cmp8("in_bracket_row_247715", 0x00247716, 0x11, 0x12, "FUN_002476c0: team appears in a wild-card game or hosts a divisional game"),
    _cmp8("in_bracket_row_247728", 0x00247729, 0x11, 0x12, "FUN_002476c0: team appears in a wild-card game or hosts a divisional game"),
    _cmp8("in_bracket_row_24773b", 0x0024773C, 0x11, 0x12, "FUN_002476c0: team appears in a wild-card game or hosts a divisional game"),
    _cmp8("in_bracket_row_24774e", 0x0024774F, 0x11, 0x12, "FUN_002476c0: team appears in a wild-card game or hosts a divisional game"),
    _cmp8("in_bracket_row_247762", 0x00247763, 0x12, 0x13, "FUN_002476c0: team appears in a wild-card game or hosts a divisional game"),
    _cmp8("in_bracket_row_247779", 0x0024777A, 0x12, 0x13, "FUN_002476c0: team appears in a wild-card game or hosts a divisional game"),
    _cmp8("in_bracket_row_247790", 0x00247791, 0x12, 0x13, "FUN_002476c0: team appears in a wild-card game or hosts a divisional game"),
    _cmp8("in_bracket_row_2477a7", 0x002477A8, 0x12, 0x13, "FUN_002476c0: team appears in a wild-card game or hosts a divisional game"),
    _cmp8("champion_row_247a29", 0x00247A2A, 0x14, 0x15, "FUN_00247a20: Super Bowl winner/loser"),
    _cmp8("champion_row_247a35", 0x00247A36, 0x14, 0x15, "FUN_00247a20: Super Bowl winner/loser"),
    _cmp8("draft_order_row_31e241", 0x0031E242, 0x14, 0x15, "FUN_0031e210: draft order from the Super Bowl / conference results"),
    _cmp8("draft_order_row_31e254", 0x0031E255, 0x14, 0x15, "FUN_0031e210: draft order from the Super Bowl / conference results"),
    _cmp8("draft_order_row_31e267", 0x0031E268, 0x13, 0x14, "FUN_0031e210: draft order from the Super Bowl / conference results"),
    _cmp8("draft_order_row_31e276", 0x0031E277, 0x13, 0x14, "FUN_0031e210: draft order from the Super Bowl / conference results"),
    _cmp8("pro_bowl_coach_row_1340bd", 0x001340BE, 0x13, 0x14, "FUN_00134040: Pro Bowl coaches = conference-championship losers (dead once the Pro Bowl row is gone)"),
    _cmp8("pro_bowl_coach_row_1340d7", 0x001340D8, 0x13, 0x14, "FUN_00134040: Pro Bowl coaches = conference-championship losers (dead once the Pro Bowl row is gone)"),
    _cmp8("super_bowl_teams_row_2cda25", 0x002CDA26, 0x14, 0x15, "cb_002cda25: Super Bowl teams for the presentation"),
    _cmp8("super_bowl_teams_row_2cda4a", 0x002CDA4B, 0x14, 0x15, "cb_002cda25: Super Bowl teams for the presentation"),
    _cmp8("super_bowl_teams_row_2cda56", 0x002CDA57, 0x14, 0x15, "cb_002cda25: Super Bowl teams for the presentation"),
    _cmp8("owner_goal_row_2ba240", 0x002BA241, 0x14, 0x15, "cb_002ba240..: owner/crib goals ('make the playoffs', 'win a playoff game') by postseason row"),
    _cmp8("owner_goal_row_2ba258", 0x002BA259, 0x15, 0x16, "cb_002ba240..: owner/crib goals ('make the playoffs', 'win a playoff game') by postseason row"),
    _cmp8("owner_goal_row_2ba264", 0x002BA265, 0x14, 0x15, "cb_002ba240..: owner/crib goals ('make the playoffs', 'win a playoff game') by postseason row"),
    _cmp8("owner_goal_row_2ba272", 0x002BA273, 0x13, 0x14, "cb_002ba240..: owner/crib goals ('make the playoffs', 'win a playoff game') by postseason row"),
    _cmp8("owner_goal_row_2ba280", 0x002BA281, 0x12, 0x13, "cb_002ba240..: owner/crib goals ('make the playoffs', 'win a playoff game') by postseason row"),
    _cmp8("owner_goal_row_2ba28e", 0x002BA28F, 0x11, 0x12, "cb_002ba240..: owner/crib goals ('make the playoffs', 'win a playoff game') by postseason row"),
    _cmp8("owner_goal_row_2ba2c9", 0x002BA2CA, 0x11, 0x12, "cb_002ba240..: owner/crib goals ('make the playoffs', 'win a playoff game') by postseason row"),
    _cmp8("owner_goal_row_2ba2dc", 0x002BA2DD, 0x12, 0x13, "cb_002ba240..: owner/crib goals ('make the playoffs', 'win a playoff game') by postseason row"),
    _cmp8("owner_goal_row_2ba2ef", 0x002BA2F0, 0x13, 0x14, "cb_002ba240..: owner/crib goals ('make the playoffs', 'win a playoff game') by postseason row"),
    _cmp8("owner_goal_row_2ba302", 0x002BA303, 0x15, 0x16, "cb_002ba240..: owner/crib goals ('make the playoffs', 'win a playoff game') by postseason row"),
    _cmp8("owner_goal_row_2ba31c", 0x002BA31D, 0x14, 0x15, "cb_002ba240..: owner/crib goals ('make the playoffs', 'win a playoff game') by postseason row"),
    _cmp8("schedule_helper_sb_row", 0x0024CB9A, 0x14, 0x15, "cb_0024cb90: schedule-screen text for the Super Bowl row"),
    _cmp8("schedule_helper_pb_row", 0x0024CBA8, 0x15, 0x16, "cb_0024cb90: Pro Bowl row"),
    _cmp8("stage9_sb_week_cb", 0x002C0234, 0x14, 0x15, "cb_002c0220: stage 9 and week == Super Bowl"),
    _cmp8("results_text_sb_row", 0x003614F0, 0x14, 0x15, "cb_00361430: 'Week %d Results' vs Super Bowl format"),
    _cmp8("playoff_text_last_week_a", 0x0022038B, 0x10, 0x11, "FUN_00220350: displayed week == last regular week"),
    _cmp8("playoff_text_week15", 0x0022039D, 0x0F, 0x10, "FUN_00220350: week == second-to-last regular week"),
    _cmp8("playoff_text_last_week_row", 0x002203A3, 0x10, 0x11, "FUN_00220350: games of the last regular row"),
    _cmp8("playoff_text_last_week_b", 0x002203FA, 0x10, 0x11, "FUN_00220350: week < last regular week"),
    _cmp8("playoff_picture_final_field", 0x00368489, 0x11, 0x12, "cb_00368395: week > last regular week -> the playoff field only"),
    _cmp8("playoff_picture_hunt_4", 0x0036849A, 0x0D, 0x0E, "cb_00368395: week > 13 -> four teams in the hunt"),
    _cmp8("playoff_picture_hunt_5", 0x003684AD, 0x0B, 0x0C, "cb_00368395: week > 11 -> five teams in the hunt"),
)
WEEK_SITES = WEEK_SITES + _MISSED_ROW_SITES

# The calendar repairs its own dependencies at either supported epoch. It must
# neither require nor install the optional creation policy over legacy MyCareer.
CALENDAR_GROUPS = ("year", "calendar", "season_length", "playoffs_14", "preseason")
GROUPS = ("year", "created_player_dates", *CALENDAR_GROUPS[1:])
XBE_GROUPS = ("year", "created_player_dates", "calendar", "season_length")


def _header_size(payload: bytes) -> int:
    return struct.unpack_from("<I", payload, 0x108)[0]


def _offset(payload: bytes, va: int, sections=None) -> int:
    if IMAGE_BASE <= va < IMAGE_BASE + _header_size(payload):
        return va - IMAGE_BASE
    for section in sections or _sections(payload):
        if section.virtual_address <= va < section.virtual_address + section.raw_size:
            return section.raw_offset + (va - section.virtual_address)
    raise SeasonLengthError(f"VA 0x{va:x} is in no section")


def group_sites(group: str, *, year: int = DEFAULT_YEAR,
                calendar: Sequence[tuple[int, int, int, int]] = CALENDAR_2026,
                super_bowl_venue: str = "s44_los_angeles",
                calendar14: Sequence[tuple[int, int, int, int]] | None = None) -> tuple[Site, ...]:
    if calendar14 is None:
        from . import nfl2k5_playoffs14 as p14
        calendar14 = p14.CALENDAR_2026_14
    if group == "year":
        return year_sites(year)
    if group == "created_player_dates":
        return created_player_date_sites(year)
    if group == "calendar":
        return calendar_sites(calendar, super_bowl_venue)
    if group == "season_length":
        return WEEK_SITES
    if group == "playoffs_14":
        from . import nfl2k5_playoffs14 as p14
        return tuple(Site(s.label, s.va, s.retail, s.patched, s.note, s.legacy) for s in p14.sites(calendar14))
    if group == "preseason":
        from . import nfl2k5_preseason as pre
        return tuple(Site(s.label, s.va, s.retail, s.patched, s.note) for s in pre.sites())
    raise SeasonLengthError(f"unknown group {group}")


def _site_state(payload: bytes, site: Site, sections) -> str:
    off = _offset(payload, site.va, sections)
    got = payload[off: off + site.size]
    return ("retail" if got == site.retail else "applied" if got == site.patched or (site.legacy and got == site.legacy)
            else "foreign")


def earlier_birth_site(site: Site, got: bytes) -> bool:
    """b81 league-aging (review S1): a rookie birth site still holding the bytes a release before this one wrote, where
    those bytes equal retail (the 2004 base: year - 1924 = 80 = retail). Alone they cannot say retail or installed, so
    group readers give such a site the state of the rest of its group (an earlier 2004 calendar reads applied, as it did
    at 624ebc2c6; a retail executable reads retail)."""
    return bool(site.legacy) and site.legacy == site.retail and got == site.legacy


def _year_group_rest(payload: bytes, year: int, sections) -> str:
    """The year group's state without its two rookie birth sites (retail | applied | foreign)."""
    states = set()
    for site in year_sites(year):
        if site.va in (ROOKIE_BIRTH_BASE_VA, ROOKIE_BIRTH_TOP_VA):
            continue
        state = _site_state(payload, site, sections)
        if site.retail != site.patched or state == "foreign":
            states.add(state)
    return next(iter(states)) if len(states) == 1 else "foreign" if states else "retail"


def rookie_birth_state(payload: bytes) -> str:
    """'retail' (the year group is not installed), 'legacy' (the base before b81 league-aging), 'applied', or 'other'
    (no single year, or bytes this module did not write). At a base year where the earlier base equals retail (2004),
    the retail bytes read 'legacy' when the rest of the year group is installed (review S1)."""
    try:   # the calendar engine never rewrites these two bytes; read_year sees through its overlay itself
        sections = _sections(payload)
        got = bytes(payload[_offset(payload, va, sections)] for va in (ROOKIE_BIRTH_BASE_VA, ROOKIE_BIRTH_TOP_VA))
        if got == bytes([RETAIL_ROOKIE_BIRTH_BASE, RETAIL_ROOKIE_BIRTH_BASE + 2]):
            year = read_year(payload)
            if (year is not None and previous_rookie_birth_base(year) == RETAIL_ROOKIE_BIRTH_BASE
                    and rookie_birth_base(year) != RETAIL_ROOKIE_BIRTH_BASE):
                from . import nfl2k5_calendar_engine as engine
                view = engine.predecessor(payload) if engine.MAGIC in payload else payload
                if _year_group_rest(view, year, _sections(view)) == "applied":
                    return "legacy"
            return "retail"
        year = read_year(payload)
        if year is None:
            return "other"
        if got == bytes([rookie_birth_base(year), rookie_birth_base(year) + 2]):
            return "applied"
        if got == bytes([previous_rookie_birth_base(year), previous_rookie_birth_base(year) + 2]):
            return "legacy"
    except (SeasonLengthError, ValueError, struct.error, IndexError, TypeError):   # TypeError: review N3
        pass
    return "other"


def upgrade_rookie_birth(payload: bytes) -> tuple[bytes, dict]:
    """Move a legacy rookie birth base (``year - 1924``) to the current one in place; anything else is returned as is."""
    state = rookie_birth_state(payload)
    if state != "legacy":
        return payload, {"rookie_birth": state, "changed_bytes": 0}
    year = read_year(payload)
    sections = _sections(payload)
    buf = bytearray(payload)
    touched = set()
    for va, value in ((ROOKIE_BIRTH_BASE_VA, rookie_birth_base(year)), (ROOKIE_BIRTH_TOP_VA, rookie_birth_base(year) + 2)):
        off = _offset(payload, va, sections)
        buf[off] = value
        touched.add(_section_for_offset(sections, off).index)
    for section in sections:
        if section.index in touched:
            d = section.header_offset + 36
            buf[d: d + 20] = section_digest(bytes(buf), section)
    out = bytes(buf)
    _require(rookie_birth_state(out) == "applied", "rookie birth upgrade did not verify")
    return out, {"rookie_birth": "upgraded", "year": year, "base": rookie_birth_base(year), "changed_bytes": 2}


def group_status(payload: bytes, group: str, **kwargs) -> str:
    try:
        from . import nfl2k5_calendar_engine as engine
        if engine.MAGIC in payload:
            payload = engine.predecessor(payload)
        sections = _sections(payload)
        if group == "calendar" and "super_bowl_venue" not in kwargs:
            kwargs["super_bowl_venue"] = read_super_bowl_venue(payload)
        states = set()
        for site in group_sites(group, **kwargs):
            off = _offset(payload, site.va, sections)
            if earlier_birth_site(site, payload[off: off + site.size]):
                continue                    # review S1: takes the rest of the group's state
            state = _site_state(payload, site, sections)
            # An unchanged s40 entry still has to match its expected bytes.
            if site.retail != site.patched or state == "foreign":
                states.add(state)
    except (SeasonLengthError, ValueError, struct.error):
        return "foreign"
    if states == {"retail"}:
        return "retail"
    if states == {"applied"}:
        return "applied"
    return "foreign"


def read_super_bowl_venue(payload: bytes) -> str | None:
    """Read the season-zero slot; recognize the two supported default build routes only."""
    try:
        off = _offset(payload, SB_VENUE_TABLE_VA, _sections(payload))
        got = payload[off:off + 4]
        return next((key for key in (SOFI_SB_VENUE, "s44_los_angeles")
                     if got == _u32(SB_VENUE_CASES[key])), None)
    except (SeasonLengthError, ValueError, struct.error):
        return None


def route_sofi_super_bowl(payload: bytes) -> tuple[bytes, dict]:
    """Keep SoFi's neutral s40 route, including an already patched s44 calendar.

    The builder calls this only when installing SoFi. No later table entry, selector
    instruction or schedule byte changes. Unknown season-zero targets refuse.
    """
    previous = read_super_bowl_venue(payload)
    _require(previous is not None, "foreign Super Bowl season-zero route")
    receipt = dict(venue="s40", previous=previous[:3], va=f"0x{SB_VENUE_TABLE_VA:08x}", size=4)
    if previous == SOFI_SB_VENUE:
        return payload, dict(receipt, already_applied=True)
    sections = _sections(payload)
    off = _offset(payload, SB_VENUE_TABLE_VA, sections)
    buf = bytearray(payload)
    buf[off:off + 4] = _u32(SB_VENUE_CASES[SOFI_SB_VENUE])
    section = _section_for_offset(sections, off)
    at = section.header_offset + 36
    buf[at:at + 20] = section_digest(bytes(buf), section)
    return bytes(buf), dict(receipt, already_applied=False)


def read_year(payload: bytes) -> int | None:
    """The year the six sites agree on, or None when they disagree."""
    try:
        from . import nfl2k5_calendar_engine as engine
        if engine.MAGIC in payload:
            payload = engine.predecessor(payload)
        sections = _sections(payload)
        years = set()
        for label, va, _note in _YEAR_IMM32:
            years.add(struct.unpack_from("<I", payload, _offset(payload, va, sections))[0])
        for label, va, _note in _YEAR_IMM8:
            years.add(2000 + payload[_offset(payload, va, sections)])
    except (SeasonLengthError, ValueError, struct.error):
        return None
    return years.pop() if len(years) == 1 else None


def status(payload: bytes, **kwargs) -> dict[str, object]:
    year = read_year(payload)
    report: dict[str, object] = {"year": read_year(payload)}
    venue = read_super_bowl_venue(payload)
    report["super_bowl_venue"] = venue[:3] if venue else None
    for group in GROUPS:
        report[group] = group_status(payload, group, **kwargs)
    if report["year"] == "foreign" and year not in (None, RETAIL_YEAR):
        report["year"] = f"applied:{year}"
    report["regular_weeks"] = (PATCHED_REGULAR_WEEKS if report["season_length"] == "applied"
                               else RETAIL_REGULAR_WEEKS if report["season_length"] == "retail" else None)
    report["playoff_teams"] = (14 if report["playoffs_14"] == "applied"
                               else 12 if report["playoffs_14"] == "retail" else None)
    report["preseason_games"] = (3 if report["preseason"] == "applied"
                                 else 4 if report["preseason"] == "retail" else None)
    return report


def apply(payload: bytes, *, groups: Sequence[str] = GROUPS, year: int = DEFAULT_YEAR,
          calendar: Sequence[tuple[int, int, int, int]] = CALENDAR_2026,
          super_bowl_venue: str = "s44_los_angeles",
          calendar14: Sequence[tuple[int, int, int, int]] | None = None) -> tuple[bytes, Mapping[str, object]]:
    """Patch the selected groups into a copy of ``payload`` (refuses anything not retail)."""
    for group in groups:
        _require(group in GROUPS, f"unknown group {group}")
    kwargs = {"year": year, "calendar": calendar, "super_bowl_venue": super_bowl_venue, "calendar14": calendar14}
    sections = _sections(payload)
    buf = bytearray(payload)
    touched: set[int] = set()
    edits: list[dict[str, object]] = []
    for group in groups:
        state = group_status(payload, group, **kwargs)
        _require(state == "retail", f"{group} sites are {state}, not retail")
        for site in group_sites(group, **kwargs):
            off = _offset(payload, site.va, sections)
            buf[off: off + site.size] = site.patched
            touched.add(_section_for_offset(sections, off).index)
            edits.append({"group": group, "label": site.label, "va": f"0x{site.va:08x}", "file_offset": f"0x{off:x}",
                          "before": site.retail.hex() if site.size <= 16 else f"<{site.size} bytes>",
                          "after": site.patched.hex() if site.size <= 16 else f"<{site.size} bytes>"})
    for section in sections:
        if section.index in touched:
            d = section.header_offset + 36
            buf[d: d + 20] = section_digest(bytes(buf), section)
    patched = bytes(buf)
    awards_receipt = None
    if "season_length" in groups:
        patched, awards_receipt = repair_awards_timing(patched)
    for group in groups:
        _require(group_status(patched, group, **kwargs) == "applied", f"post-apply verification failed for {group}")
    changed = sum(1 for a, b in zip(payload, patched) if a != b)
    if awards_receipt is not None and not awards_receipt["already_applied"]:
        edits.append({"group": "season_length", "label": "annual_awards_final_week",
                      "va": hex(AWARDS_WEEK_VA), "file_offset": hex(_offset(payload, AWARDS_WEEK_VA, sections)),
                      "before": payload[_offset(payload, AWARDS_WEEK_VA, sections):
                                        _offset(payload, AWARDS_WEEK_VA, sections) + 1].hex(),
                      "after": bytes([PATCHED_REGULAR_WEEKS - 1]).hex()})
    return patched, {"groups": list(groups), "year": year, "edits": edits, "changed_bytes": changed,
                     "sections_repinned": sorted(touched), "regular_weeks":
                     PATCHED_REGULAR_WEEKS if "season_length" in groups else RETAIL_REGULAR_WEEKS,
                     "playoff_teams": 14 if "playoffs_14" in groups else 12,
                     "preseason_games": 3 if "preseason" in groups else 4,
                     "preseason_weeks": 4 if "preseason" in groups else 5,
                     "runtime_verified": False}


def site_table(**kwargs) -> list[dict[str, object]]:
    rows = []
    for group in GROUPS:
        for site in group_sites(group, **kwargs):
            rows.append({"group": group, "label": site.label, "va": f"0x{site.va:08x}", "size": site.size,
                         "retail": site.retail.hex() if site.size <= 16 else f"<{site.size} bytes>",
                         "patched": site.patched.hex() if site.size <= 16 else f"<{site.size} bytes>",
                         "note": site.note})
    return rows


__all__ = ["AWARDS_WEEK_VA", "CALENDAR_2026", "CALENDAR_GROUPS", "DEFAULT_YEAR", "DOB_FORMATTER_VA", "GROUPS", "XBE_GROUPS", "GRID_ROWS", "GRID_SLOTS", "GRID_VA",
           "POSTSEASON_LABELS", "POSTSEASON_TABLE_VA", "RETAIL_POSTSEASON", "RETAIL_YEAR", "SB_VENUE_CASES",
           "SB_VENUE_TABLE_VA", "SEASON_WEEKS_VA", "STAGE_TABLE_VA", "SeasonLengthError", "Site", "WEEK_SITES",
           "apply", "calendar_sites", "created_player_date_sites", "group_sites", "group_status", "postseason_record", "postseason_table",
           "dob_formatter_bytes", "dob_pivot", "previous_rookie_birth_base", "read_year", "repair_awards_timing",
           "repair_injury_season_end", "repair_owner_goal_row", "INJURY_SEASON_END_VA", "INJURY_PRESEASON_OFFSET_VA", "rookie_birth_base",
           "rookie_birth_state", "earlier_birth_site", "site_table", "status", "upgrade_rookie_birth", "year_sites"]


def simple_status(payload: bytes) -> str:
    """'retail' when every group is retail, 'applied' when every group is applied, else 'foreign'."""

    report = status(payload)
    states = {str(report[group]) for group in GROUPS}
    if states == {"retail"}:
        return "retail"
    if states == {"applied"}:
        return "applied"
    return "foreign"
