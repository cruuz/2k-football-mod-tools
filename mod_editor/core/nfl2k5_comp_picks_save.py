"""Compensatory draft picks franchise save codec & migration (WISH W1). EXPERIMENTAL.

The native runtime is ``tools/nfl2k5_comp_picks/runtime.c`` (owner ``nfl2k5_comp_picks``);
keep the two in step.

Where it lives
--------------
Inside the unused upper 3 bytes (bytes 1..3) of the 448 u32 entries of ``F_ORDERS``
(``FRONT_OFFICE_BLOCK + 0x0000..0x06FF``):

* Byte 0 of every cell ``0..447`` is the retail draft pick owner byte (0..31), untouched.
  Retail, v0.8, v0.9, and beta 81 builds without W1 read ONLY byte 0 (``0x2D0DF0..0x2D0E85``).
* Bytes 1..3 of cells ``0..447`` form a 1,344-byte packed stream:
  - Bytes 0..15 header: ``<4sBBHBBHI`` =
    ``(magic=b"CPK1", version=1, flags, award_year, pick_count, ufa_lo, ufa_hi, adler32)``
  - Bytes ``16 .. 16 + pick_count*4 - 1``: comp pick entries ``<HBB`` = ``(year, round_0based, owner)``
    where ``round_0based`` is ``2..6`` (display Rounds 3..7) and ``owner`` is ``0..31``.
  - Next ``ufa_count * 4`` bytes: in-flight departing UFA entries ``<HBB`` =
    ``(player_idx, former_club, rating_q)``.
  - ``adler32`` = standard Adler-32 over header bytes ``0..11`` followed by payload bytes.

A save without the ``CPK1`` magic, with ``COMP_FLAG_ENABLED`` clear, or with a bad checksum
is a legacy save: W1 treats it as having zero compensatory picks and leaves draft behaviour
byte-identical to retail.
"""
from __future__ import annotations

from dataclasses import dataclass
import struct
import zlib
from typing import Iterable

from . import nfl2k5_franchise_save as fs

F_ORDERS_CELLS = fs.F_ORDER_TABLES * fs.NFL_TEAMS  # 14 * 32 = 448
F_ORDERS_BYTES = F_ORDERS_CELLS * 4                # 1,792
STREAM_CAPACITY = F_ORDERS_CELLS * 3               # 1,344

MAGIC = b"CPK1"
VERSION = 1
FLAG_ENABLED = 1
FLAG_FA_TRACKING = 2
FLAG_AWARDED = 4

MAX_COMP_PICKS = 36
MAX_PER_CLUB = 4
MAX_PER_ROUND = 10
MAX_UFAS = 256
COMP_MIN_ROUND = 2  # 0-based round 2 = Round 3
ROUNDS = 7
CLUBS = 32


class CompPicksSaveError(ValueError):
    """Invalid compensatory-pick table or franchise save block."""


@dataclass(frozen=True)
class CompPick:
    year: int        # franchise year index ([0xE576B8])
    round: int       # 0-based round 2..6 (display Rounds 3..7)
    owner: int       # club index 0..31 (non-tradable)

    @property
    def display_round(self) -> int:
        return self.round + 1


@dataclass(frozen=True)
class UfaOrigin:
    player_idx: int
    former_club: int
    rating_q: int = 0


@dataclass(frozen=True)
class CompPicksState:
    extension: bool                # True iff valid CPK1 header + checksum + FLAG_ENABLED
    flags: int
    award_year: int
    picks: tuple[CompPick, ...]
    ufas: tuple[UfaOrigin, ...]

    @property
    def legacy(self) -> bool:
        return not self.extension

    def for_year(self, year: int) -> list[CompPick]:
        return [p for p in self.picks if p.year == year]


def _adler32_stream(stream: bytes) -> int:
    """Adler-32 over header bytes 0..11 followed by payload bytes 16..end."""
    return zlib.adler32(stream[16:], zlib.adler32(stream[:12])) & 0xFFFFFFFF


def _extract_stream(f_orders: bytes) -> bytes:
    if len(f_orders) != F_ORDERS_BYTES:
        raise CompPicksSaveError(f"F_ORDERS block must be {F_ORDERS_BYTES} bytes")
    out = bytearray(STREAM_CAPACITY)
    for cell in range(F_ORDERS_CELLS):
        src = cell * 4
        dst = cell * 3
        out[dst] = f_orders[src + 1]
        out[dst + 1] = f_orders[src + 2]
        out[dst + 2] = f_orders[src + 3]
    return bytes(out)


def _inject_stream(f_orders: bytes, stream: bytes) -> bytes:
    if len(f_orders) != F_ORDERS_BYTES:
        raise CompPicksSaveError(f"F_ORDERS block must be {F_ORDERS_BYTES} bytes")
    if len(stream) > STREAM_CAPACITY:
        raise CompPicksSaveError("compensatory pick stream exceeds 1,344-byte F_ORDERS capacity")
    buf = bytearray(f_orders)
    padded = stream.ljust(STREAM_CAPACITY, b"\x00")
    for cell in range(F_ORDERS_CELLS):
        dst = cell * 4
        src = cell * 3
        # Preserve byte 0 (retail draft pick owner) untouched!
        buf[dst + 1] = padded[src]
        buf[dst + 2] = padded[src + 1]
        buf[dst + 3] = padded[src + 2]
    return bytes(buf)


def decode_f_orders(f_orders: bytes) -> CompPicksState:
    """Decode compensatory pick side table from a 1,792-byte F_ORDERS block."""
    stream = _extract_stream(f_orders)
    magic, ver, flags, award_year, pc, ufa_lo, ufa_hi, csum = struct.unpack_from("<4sBBHBBHI", stream, 0)
    uc = ufa_lo | (ufa_hi << 8)
    payload_len = (pc + uc) * 4
    if (magic != MAGIC or ver != VERSION or not (flags & FLAG_ENABLED)
            or pc > MAX_COMP_PICKS or uc > MAX_UFAS
            or 16 + payload_len > STREAM_CAPACITY):
        return CompPicksState(False, 0, 0, (), ())
    if _adler32_stream(stream[:16 + payload_len]) != csum:
        return CompPicksState(False, 0, 0, (), ())
    picks = []
    pos = 16
    for _ in range(pc):
        yr, rnd, owner = struct.unpack_from("<HBB", stream, pos)
        picks.append(CompPick(yr, rnd, owner))
        pos += 4
    ufas = []
    for _ in range(uc):
        pidx, club, rq = struct.unpack_from("<HBB", stream, pos)
        ufas.append(UfaOrigin(pidx, club, rq))
        pos += 4
    return CompPicksState(True, flags, award_year, tuple(picks), tuple(ufas))


def encode_f_orders(
    f_orders: bytes,
    picks: Iterable[CompPick] = (),
    ufas: Iterable[UfaOrigin] = (),
    *,
    award_year: int = 0,
    flags: int | None = None,
    extension: bool = True,
) -> bytes:
    """Encode compensatory pick side table into F_ORDERS bytes 1..3, preserving byte 0 untouched."""
    if not extension:
        return _inject_stream(f_orders, b"")
    pick_list = list(picks)
    ufa_list = list(ufas)
    if len(pick_list) > MAX_COMP_PICKS:
        raise CompPicksSaveError(f"at most {MAX_COMP_PICKS} compensatory picks supported")
    if len(ufa_list) > MAX_UFAS:
        raise CompPicksSaveError(f"at most {MAX_UFAS} tracked UFAs supported")
    per_year_club: dict[tuple[int, int], int] = {}
    for pk in pick_list:
        if not (0 <= pk.year <= 0xFFFF):
            raise CompPicksSaveError(f"invalid comp pick year {pk.year}")
        if not (COMP_MIN_ROUND <= pk.round < ROUNDS):
            raise CompPicksSaveError(f"comp pick round must be 2..6 (display 3..7), got {pk.round}")
        if not (0 <= pk.owner < CLUBS):
            raise CompPicksSaveError(f"comp pick owner must be 0..31, got {pk.owner}")
        key = (pk.year, pk.owner)
        per_year_club[key] = per_year_club.get(key, 0) + 1
        if per_year_club[key] > MAX_PER_CLUB:
            raise CompPicksSaveError(f"club {pk.owner} exceeds NFL cap of {MAX_PER_CLUB} comp picks in year {pk.year}")
    for u in ufa_list:
        if not (0 <= u.player_idx <= 0xFFFF) or not (0 <= u.former_club < CLUBS) or not (0 <= u.rating_q <= 255):
            raise CompPicksSaveError(f"invalid UFA origin entry {u}")
    if flags is None:
        flags = FLAG_ENABLED | (FLAG_AWARDED if pick_list else 0) | (FLAG_FA_TRACKING if ufa_list else 0)
    else:
        flags = int(flags) & 0xFF
    uc = len(ufa_list)
    buf = bytearray(16 + (len(pick_list) + uc) * 4)
    struct.pack_into("<4sBBHBBHI", buf, 0, MAGIC, VERSION, flags, award_year & 0xFFFF,
                     len(pick_list), uc & 0xFF, uc >> 8, 0)
    pos = 16
    for pk in pick_list:
        struct.pack_into("<HBB", buf, pos, pk.year, pk.round, pk.owner)
        pos += 4
    for u in ufa_list:
        struct.pack_into("<HBB", buf, pos, u.player_idx, u.former_club, u.rating_q)
        pos += 4
    struct.pack_into("<I", buf, 12, _adler32_stream(bytes(buf)))
    return _inject_stream(f_orders, bytes(buf))


def _save(save) -> fs.FranchiseSave:
    return save if isinstance(save, fs.FranchiseSave) else fs.FranchiseSave(bytes(save))


def read_state(save) -> CompPicksState:
    """Read compensatory pick state from a franchise save (``FranchiseSave`` or raw bytes)."""
    s = _save(save)
    off = s.front_office_block + fs.F_ORDERS
    return decode_f_orders(bytes(s.buffer[off:off + F_ORDERS_BYTES]))


def write_state(
    save,
    picks: Iterable[CompPick] = (),
    ufas: Iterable[UfaOrigin] = (),
    *,
    award_year: int = 0,
    flags: int | None = None,
    extension: bool = True,
) -> bytes:
    """Return new franchise save bytes with updated compensatory pick state (save size unchanged)."""
    s = _save(save)
    buf = bytearray(s.to_bytes())
    off = s.front_office_block + fs.F_ORDERS
    buf[off:off + F_ORDERS_BYTES] = encode_f_orders(
        bytes(buf[off:off + F_ORDERS_BYTES]),
        picks,
        ufas,
        award_year=award_year,
        flags=flags,
        extension=extension,
    )
    return bytes(buf)


def migrate_save(save) -> bytes:
    """Idempotent v0.9 / preview save migration: enables the CPK1 side-table header flag with
    zero compensatory picks if not already present, preserving every retail pick byte and file size."""
    s = _save(save)
    current = read_state(s)
    if current.extension:
        return s.to_bytes()
    return write_state(s, (), (), award_year=0, flags=FLAG_ENABLED, extension=True)


__all__ = [
    "MAGIC", "VERSION", "FLAG_ENABLED", "FLAG_FA_TRACKING", "FLAG_AWARDED",
    "MAX_COMP_PICKS", "MAX_PER_CLUB", "MAX_PER_ROUND", "MAX_UFAS", "COMP_MIN_ROUND",
    "CompPicksSaveError", "CompPick", "UfaOrigin", "CompPicksState",
    "decode_f_orders", "encode_f_orders", "read_state", "write_state", "migrate_save",
]
