"""Experimental franchise practice squads: 53 active plus up to 12 reserves.

Beta 76.5 retires automatic reserve creation at final cuts. The saved-list
codec and transactions remain for existing saves and Studio reserve tools.

The brief's 16-entry side-list was disproved: +19C..+1A9 is future cap
accounting, +1AA..+1F1 contains live season statistics. The permitted fallback
uses the existing 65-pointer array, with active pointers followed immediately
by up to 12 reserve pointers, then explicit NULL sentinels. All 65 participate
in the unmodified retail loader/serializer. Metadata uses padding only:
+19B = version 1, +1F2 = count, +1F3 = marker A5. Legacy metadata is all zero.

reserve_list/set_reserve_list take a serialized 500-byte team record. Without
pool coordinates, identities are byte offsets relative to the team record;
with team_offset and player_pool_offset they are primary player indices.
They validate storage, not complete ownership. validate_roster validates the
whole ROST after a transaction. Engine promote/demote also enforce ownership.

All runtime state is in writable roster memory. Generated original C/assembly
is reproducible with tools/practice_squad/build_runtime.py. No in-game UI is
added. See ASTRA_PRACTICE_SQUAD_REPORT.md for proof boundaries and simplifications.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import struct
from typing import Iterable, Mapping

from .nfl2k5_bump_strength import _sections, _section_for_offset, section_digest
from .nfl2k5_practice_squad_runtime import CAVES, SYMBOLS

TEAM_SIZE = 0x1F4
ACTIVE_LIMIT = 53
RESERVE_LIMIT = 12
VERSION = 1
VERSION_OFFSET = 0x19B
COUNT = 0x1F2
MARKER_OFFSET = 0x1F3
MARKER = 0xA5
EMPTY = 0
ACTIVE_COUNT = 0x11C
RETAIL_SHA256 = '73105b17a3161c546fea792a1c84ce37f9966a67c416f474cdbfab74b911a4a9'
# Historical P1 retirement is scoped to the released XBE, its cut-only intermediate,
# and its final two-edit image. None of these implies the current reserve hooks.
V04_CUTS_RETIRED_SHA256 = '806186c38f153c6873fadb85a755bee3ff703227b5d92a9eb9cdbb7d953e9d84'
V04_RETIRED_SHA256 = '16f312e4a5de98ea5be0c7bb9e909f2a10e5794c714bfdfbfd771f7aa9b6d00f'
# the final image with the room for long texts every build adds (nfl2k5_b81_text_fit)
V04_RETIRED_FIT_SHA256 = '96e99f4ac783d9dae55e6544f9668923725a02f07c768b492881f0e09a9c693c'
#: the same before the words the game puts together itself (December 27, 2026)
V04_RETIRED_FIXED_WORDS_SHA256 = 'c43b40811bb8c2b859b1dbe90e38cfc8c4d8f2a19ee5ddd34315468a5955dd35'
#: the same with the words of these texts before December 26, 2026
V04_RETIRED_OLDER_WORDS_SHA256 = 'fd2b2d35861c0f5aa58e1165e58c8b0821250554efbeeb2e7a459a9af1789fe6'
#: the same with the smaller room of the beta 81 previews before the ESPN pop-ups (December 23, 2026)
V04_RETIRED_SMALL_FIT_SHA256 = '4279cd2625dc683a35efc18bd666c7418a5245b91b94ceff4f704a7690872e46'
_V04_RETIREMENT_HASHES = frozenset((
    '5a9dc534b50c7f13b5124bfff9e39c99f96f62be4cc1de33309895c330c75f29',
    V04_CUTS_RETIRED_SHA256, V04_RETIRED_SHA256,
    # the shipped image and the one with its cut restored, both with that room (a changed room needs new values here:
    # test_b765_p2_practice_compatibility.py, "same bytes the second time")
    'b4e4cd96aff1af0a707f00b4ffcf0655a95a944415c3bb86d89bdbd4eaeee612',
    '017103636daec361e3d4b70d7d8dffbd9c5359dfb3173064f4ba469a297f314c',
    V04_RETIRED_FIT_SHA256,
    # both before the words the game puts together itself
    'c886aaa5b9c104e464e7e94cb230892a570e787511265b90d53f2e13ceebb353',
    '0234aed9f15b81377a6ca08b9f713bd6940290ece14fbe3f8c60f9690ff7532f',
    V04_RETIRED_FIXED_WORDS_SHA256,
    # both with the older words
    '9ed03d3f5350fe7cd4b4954d27eeec0eef8d31b29649fd374dca41398b849109',
    '4262dbe723ccd3bc1d7b2b691c2033c9ade9f646484b0d676c7afad80fd703f7',
    V04_RETIRED_OLDER_WORDS_SHA256,
    # both with the smaller room
    'a54f2e9de111752e9e276a4fc9cd6ef86b5d595710ce1c34cbf903d11dc3c707',
    '4efb50e8731edf6ad7bebc312cb93e4abe689f59151bdccf8adda1cf4bd35048',
    V04_RETIRED_SMALL_FIT_SHA256,
))
CAVE_PINS = {
    0x374111: '17750d4dd2974aaa113b8be392dae37f3829e6b1d62c63331335fb26fedb7325',
    0x3BA610: '61574f4d1e18a37f9f14d2860cf8068cb958986bd16dd6f227686d6cf23ae1ac',
    0x3DCB20: 'cbfbc602761355d62e013dd99a172ee94d32c1930f718ad4acf968668670276c',
    0x3BABE0: '3618380916966b2e4b00ffe433e604ff54dc7dd724aa0ba5e969ffce360f3a41',
    0x3D1E20: 'c9679f0a501810dd16cdd5dec5bd1d50aa4b45c8861a357d75c997a042398e03',
    0x3E1600: 'dd57bd505fb9c011367df66de970f7a36439606f9aff3a987efafdb0c2f433f0',
    0x3E81B0: '3331e4d46bf069569197ea5a9e9b5df408ffa0c7a2d6a75b6e7b89e867cb6a78',
    0x3EE0D0: 'b31438428c4cf0ef1e8ece87a0ae62da67521501fb12bf4a16bcb0b233bc324c',
    0x2EAEE0: 'fbe47b9ca9b5eab39cdd3fe3f44bef1628c56b17dd96623f539c87129e703e19',
    0x3D1610: '515c12a4e6f69edaa3d8b461cfb02e2684310a06e90cf47801ac450e0d153ee2',
    0x2952B0: '54a22018feff00113ab406137df13fdce3e78ec7d7ef1aac9e30f5ff8d5e4834',
}


class PracticeSquadError(ValueError):
    """Foreign storage, conflicting ownership, or unsupported executable."""


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise PracticeSquadError(reason)


def _record(team_record: bytes | bytearray | memoryview, *, overflow=None,
            team_index: int | None = None) -> tuple[bytes, int, int, tuple[int | None, ...]]:
    data = bytes(team_record)
    _require(len(data) == TEAM_SIZE, 'expected one 500-byte team record')
    active = data[ACTIVE_COUNT]
    version, count, marker = data[VERSION_OFFSET], data[COUNT], data[MARKER_OFFSET]
    grown = version == 2 and overflow is not None and team_index is not None and 0 <= team_index < 32
    _require((version, count, marker) == (0, 0, 0) or
             ((version == VERSION or grown) and marker == MARKER), 'unsupported reserve metadata')
    limit = overflow.limit(team_index) if grown else RESERVE_LIMIT
    _require(active <= 65 and count <= limit and active + count <= (70 if grown else 65),
             'reserve/physical roster capacity exceeded')
    occupied = min(65, active + count)
    refs = tuple(i*4 + value - 1 if value else None
                 for i, value in enumerate(struct.unpack_from('<65i', data)))
    _require(all(x is not None for x in refs[:occupied]), 'null occupied player reference')
    _require(all(x is None for x in refs[occupied:]), 'nonempty unused player slot')
    _require(len(set(refs[:occupied])) == occupied, 'duplicate active/reserve player identity')
    return data, active, count, refs


def reserve_list(team_record: bytes | bytearray | memoryview, *, team_offset: int = 0,
                 player_pool_offset: int | None = None, overflow=None,
                 team_index: int | None = None) -> tuple[int, ...]:
    """Return reserve identities; optionally resolve to primary pool indices."""
    _data, active, count, refs = _record(team_record, overflow=overflow, team_index=team_index)
    targets = refs[active:active+count]
    extra = ()
    if overflow is not None and team_index is not None and 0 <= team_index < 32:
        extra = tuple(i for i in overflow.rows[team_index] if i != 0xFFFF)
        _require(len(extra) == max(0, active + count - 65), 'reserve overflow/count mismatch')
        _require(not extra or _data[VERSION_OFFSET] == 2, 'overflow has legacy team metadata')
        _require(player_pool_offset is not None, 'overflow identities require primary pool coordinates')
    if player_pool_offset is None:
        return tuple(int(x) for x in targets)
    offsets = tuple(int(x) + team_offset - player_pool_offset for x in targets)
    _require(all(x >= 0 and x % 84 == 0 for x in offsets), 'reserve reference outside/alignment of primary pool')
    result = tuple(x // 84 for x in offsets) + extra
    active_ids = {int(x) + team_offset for x in refs[:active]}
    _require(len(set(result)) == len(result) and not any(
        player_pool_offset + 84 * i in active_ids for i in result), 'duplicate active/reserve player identity')
    return result


def set_reserve_list(team_record: bytes | bytearray | memoryview, identities: Iterable[int], *,
                     team_offset: int = 0, player_pool_offset: int | None = None,
                     player_count: int | None = None) -> bytes:
    """Copy-only storage edit; keep every cap/stat field and all active slots.

    Supply both pool coordinates to use indices. Otherwise identities are
    team-relative byte offsets, exactly as returned by reserve_list(record).
    Existing ownership must be transferred before this low-level storage edit.
    """
    data, active, _count, refs = _record(team_record)
    values = tuple(identities)
    _require(len(values) <= RESERVE_LIMIT, 'practice squad is full (12 players)')
    _require(active + len(values) <= 65, 'physical roster is full (65 players)')
    _require(all(type(x) is int for x in values), 'expected integer player identities')
    if player_pool_offset is not None:
        _require(all(x >= 0 for x in values), 'negative primary index')
        if player_count is not None:
            _require(type(player_count) is int and player_count >= 0, 'invalid primary pool size')
            _require(all(x < player_count for x in values), 'reserve index outside primary pool')
        values = tuple(player_pool_offset + 84*x - team_offset for x in values)
    else:
        _require(player_count is None, 'player_count requires player_pool_offset')
    _require(len(set(values)) == len(values), 'duplicate reserve identity')
    _require(not set(values).intersection(refs[:active]), 'reserve player is still active')
    out = bytearray(data)
    out[active*4:260] = bytes(260-active*4)
    for i, target in enumerate(values, active):
        relative = target - 4*i + 1
        _require(-(1<<31) <= relative < (1<<31) and relative != 0, 'unrepresentable player reference')
        struct.pack_into('<i', out, 4*i, relative)
    out[VERSION_OFFSET], out[COUNT], out[MARKER_OFFSET] = VERSION, len(values), MARKER
    _record(out)
    return bytes(out)


def remap_reserve_list(team_record: bytes, identity_map: Mapping[int, int | None], *,
                      old_team_offset: int | None = None,
                      old_player_pool_offset: int | None = None,
                      new_team_record: bytes | None = None, **coordinates) -> bytes:
    """Explicit complete remap for import/compaction; None retires an identity.

    Decode the original record at old_* coordinates. For a relocated team with
    active players, supply new_team_record with its active pointers already
    remapped; the original tail is read before that candidate is interpreted.
    The containing writer must also remap FA and IR references. No absent map
    entry is silently retained after a pool move.
    """
    read_coordinates = {k:v for k,v in coordinates.items() if k != 'player_count'}
    if old_team_offset is not None:
        read_coordinates['team_offset'] = old_team_offset
    if old_player_pool_offset is not None:
        read_coordinates['player_pool_offset'] = old_player_pool_offset
    values = reserve_list(team_record, **read_coordinates)
    _require(all(x in identity_map for x in values), 'incomplete reserve identity remap')
    # The containing writer has already remapped active references. Clear the old
    # tail before interpreting the record in its new coordinate system.
    relocating = (old_team_offset is not None and old_team_offset != coordinates.get('team_offset', 0)
                  or old_player_pool_offset is not None and old_player_pool_offset != coordinates.get('player_pool_offset'))
    _require(not relocating or team_record[ACTIVE_COUNT] == 0 or new_team_record is not None,
             'relocation requires a new team record with remapped active references')
    empty = bytearray(team_record if new_team_record is None else new_team_record)
    _require(len(empty) == TEAM_SIZE and empty[ACTIVE_COUNT] <= 65, 'invalid remapped team record')
    empty[empty[ACTIVE_COUNT]*4:260] = bytes(260-empty[ACTIVE_COUNT]*4)
    empty[COUNT] = 0
    return set_reserve_list(empty, (identity_map[x] for x in values if identity_map[x] is not None),
                            **coordinates)


def validate_roster(payload: bytes, *, ir_player_indices: Iterable[int] = (),
                    strict_owners: bool = False, allow_legacy_tail: bool = False) -> dict[int, tuple[int, ...]]:
    """Check ownership in a complete disc/v0-save ROST using the shared codec.

    IR belongs to the franchise container, not its ROST resource. The caller
    supplies its primary indices if validating that container's IR ownership.
    All-star aliases are excluded from active ownership (retail convention).
    """
    from .nfl2k5_save_rost import decode
    document = decode(payload)
    owners: dict[int, str] = {}
    def claim(index: int, owner: str) -> None:
        _require(not strict_owners or index not in owners,
                 f'player {index}: duplicate owner {owners.get(index)} / {owner}')
        owners.setdefault(index, owner)
    primary = document.tables['primary']
    by_offset = {p.offset: p.index for p in document.players if p.pool == 'primary'}
    for team in document.teams:
        kind = struct.unpack_from('<I', payload, team.offset + 0x128)[0]
        if team.index < 32 or kind in (2, 4):
            for off in team.player_offsets:
                _require(not strict_owners or off in by_offset, 'active owner references a non-primary player')
                if off in by_offset:
                    claim(by_offset[off], f'active team {team.index}')
    agents = document.tables['free_agents']
    if agents.offset is not None:
        for i in range(agents.count):
            off = document.rel(agents.offset + i * 4)
            _require(not strict_owners or off in by_offset, 'free agent owner references a non-primary player')
            if off in by_offset:
                claim(by_offset[off], 'free agent')
    for index in ir_player_indices:
        _require(type(index) is int and 0 <= index < primary.count, 'invalid IR player index')
        claim(index, 'injured reserve')
    squads = {}
    for team in document.teams:
        raw = payload[team.offset:team.offset + TEAM_SIZE]
        legacy = (raw[VERSION_OFFSET], raw[COUNT], raw[MARKER_OFFSET]) == (0, 0, 0)
        values = (() if allow_legacy_tail and legacy else reserve_list(
            raw, team_offset=team.offset, player_pool_offset=primary.offset,
            overflow=document.overflow, team_index=team.index))
        squads[team.index] = values
        for index in values:
            _require(index < primary.count, f'team {team.index}: reserve index outside primary pool')
            _require(index not in owners, f'team {team.index}: reserve {index} is already {owners.get(index)}')
            player = document.by_key['primary', index]
            flags = payload[player.offset + 8]
            _require(bool(flags & 4) and not flags & 0x18,
                     f'team {team.index}: reserve {index} is inactive, retired, or a draft prospect')
            owners[index] = f'reserve team {team.index}'
    return squads

def repack_team(team_record: bytes, active_indices: Iterable[int], reserve_indices: Iterable[int], *,
                team_offset: int, player_pool_offset: int, player_count: int,
                mark: bool = True) -> bytes:
    """Rebuild the combined array without decoding an invalid intermediate tail."""
    active = tuple(active_indices)
    reserves = tuple(reserve_indices)
    _require(len(active) <= 65 and len(active) + len(reserves) <= 65, 'physical roster is full (65 players)')
    _require(len(set(active)) == len(active), 'duplicate active identity')
    _require(all(type(i) is int and 0 <= i < player_count for i in active), 'invalid active primary index')
    out = bytearray(team_record)
    _require(len(out) == TEAM_SIZE, 'expected one 500-byte team record')
    out[:260] = bytes(260)
    out[ACTIVE_COUNT] = len(active)
    out[VERSION_OFFSET] = out[COUNT] = out[MARKER_OFFSET] = 0
    for slot, index in enumerate(active):
        struct.pack_into('<i', out, slot*4, player_pool_offset + 84*index - team_offset - slot*4 + 1)
    result = set_reserve_list(out, reserves, team_offset=team_offset,
                              player_pool_offset=player_pool_offset, player_count=player_count)
    if not mark and not reserves:
        out = bytearray(result)
        out[VERSION_OFFSET] = out[COUNT] = out[MARKER_OFFSET] = 0
        return bytes(out)
    return result


def _f32(value: float) -> float:
    return struct.unpack('<f', struct.pack('<f', value))[0]


def contract_bonus_salary(value: int, bonus: int, length: int) -> int:
    """Retail E6020/E5FF0: annual bonus in $1000, signed integer division."""
    _require(0 <= value <= 65535 and 0 <= bonus <= 15 and 1 <= length <= 15,
             'invalid contract value, bonus, or length for salary recomputation')
    return value * bonus // length


def contract_base_salary(value: int, kind: int, bonus: int, year: int, length: int) -> int:
    """Port of E6040's eight curves, including float32 stores and truncation.

    E6380 supplies year = length - remaining. Do not use display dollars or
    Python round(): E3F10 is cvttss2si, and half salaries use arithmetic shift.
    """
    _require(0 <= kind <= 7 and 0 <= year <= length, 'unsupported contract type or remaining years')
    annual_bonus = contract_bonus_salary(value, bonus, length)
    if year >= length:
        return 0
    base = int(_f32(value * 10 / length)) - annual_bonus
    half = base >> 1
    at = year + 0.5
    middle = length * 0.5
    factor = _f32(2 * at / length - 1)
    if kind == 2 or (length == 1 and kind in (3, 4, 5)):
        return base
    if kind in (0, 7):
        scale = (12 if kind == 0 else 8) if at < middle else (8 if kind == 0 else 12)
        return base if at == middle else int(base * scale / 10)
    if kind == 5:
        return int(base * (8 if year % 2 else 12) / 10)
    if kind in (3, 4):
        factor = _f32(2 * (at if at <= middle else at - middle) / middle - 1)
        sign = 1 if (kind == 3) == (at <= middle) else -1
    else:
        sign = -1 if kind == 1 else 1
    return int(_f32(base + sign * half * factor))


def player_salary(record: bytes, *, active: bool = True) -> int:
    """C3F00 active charge / 246F20 IR charge; contracts are retained on reserves."""
    _require(len(record) == 84, 'expected one player record')
    word = struct.unpack_from('<I', record, 0x24)[0]
    remaining, length = word & 15, (word >> 24) & 15
    if active and remaining == 0:
        return 0
    value = struct.unpack_from('<H', record, 0x0a)[0]
    bonus, kind = (word >> 20) & 15, (word >> 16) & 15
    return (contract_base_salary(value, kind, bonus, length - remaining, length)
            + contract_bonus_salary(value, bonus, length))


def validate_save(payload: bytes, *, strict_owners: bool = True, strict_storage: bool = False) -> dict[int, tuple[int, ...]]:
    """Validate final composed bytes, including the complete franchise IR list."""
    from .nfl2k5_franchise_save import FranchiseSave, is_franchise_save
    ir = (FranchiseSave(payload).injured_reserve() if is_franchise_save(payload) else ())
    return validate_roster(payload, ir_player_indices=[e.player_index for e in ir],
                           strict_owners=strict_owners, allow_legacy_tail=not strict_storage)


def validate_save_edit(before: bytes, after: bytes, **options) -> dict[int, tuple[int, ...]] | None:
    """validate_save(after) unless the edit touched neither the roster arena nor the injured-reserve table.

    A franchise schedule / year / cap / user-control edit writes the season block or the front office
    only; ownership cannot change, so the roster codec is not consulted and a save the game wrote and
    plays is not refused over a record the codec cannot read (#2k5-bugs 2026-09-08, beta-63.1).  Any
    edit that changes a byte of the ROST resource or of the IR table is validated exactly as before.
    Returns None when the validation was skipped.
    """
    from . import nfl2k5_franchise_save as fs
    if len(before) == len(after):
        try:
            save = fs.FranchiseSave(after)
        except fs.FranchiseSaveError:
            save = None
        if save is not None:
            ir = save.front_office_block + fs.F_INJURED_RESERVE
            ir_end = ir + fs.NFL_TEAMS * fs.IR_SLOTS * fs.IR_ENTRY
            if (before[fs.ARENA_WRAPPER:save.arena_end] == after[fs.ARENA_WRAPPER:save.arena_end]
                    and before[ir:ir_end] == after[ir:ir_end]):
                return None
    return validate_save(after, **options)


def recompute_salary(payload: bytes, team_index: int) -> bytes:
    from .nfl2k5_save_rost import decode
    from .nfl2k5_franchise_save import FranchiseSave, is_franchise_save
    doc = decode(payload)
    team = doc.teams[team_index]
    total = sum(player_salary(payload[o:o+84]) for o in team.player_offsets)
    if is_franchise_save(payload):
        save = FranchiseSave(payload)
        if save.header.mode == 2:
            for entry in save.injured_reserve():
                if entry.team == team_index:
                    off = save.player_offset(entry.player_index)
                    total += player_salary(payload[off:off+84], active=False)
    _require(0 <= total <= 0x7fffffff, 'team salary is outside the supported integer range')
    out = bytearray(payload)
    struct.pack_into('<I', out, team.offset + 0x124, total)
    return bytes(out)


def reserve_transaction(payload: bytes, team_index: int, primary_index: int, *, promote: bool,
                        check_only: bool = False) -> tuple[bytes, dict[str, object]]:
    """One copy-only host transaction. A refusal cannot publish partial bytes.

    Caller supplies the fully composed save, then publishes the returned bytes
    as a single undo/journal entry. Primary identities never change.
    """
    from .nfl2k5_save_rost import decode
    doc = decode(payload)
    _require(doc.layout.version in (0, 1), 'reserve moves require a signed-save copy')
    squads = validate_save(payload, strict_storage=True)
    _require(type(team_index) is int and 0 <= team_index < min(32, len(doc.teams)), 'select an NFL team')
    player = doc.by_key.get(('primary', primary_index))
    _require(player is not None, 'invalid primary player identity')
    team = doc.teams[team_index]
    by_offset = {p.offset: p for p in doc.players}
    active = [by_offset[o].index for o in team.player_offsets]
    reserves = list(squads[team_index])
    flags = payload[player.offset + 8]
    _require(bool(flags & 4) and not flags & 0x18, 'player is inactive, retired, or a draft prospect')
    # the game's own practice-squad screen makes this test (``cmp byte [ebx+0x28],0xee``); it also catches an injury
    # whose id ends in that byte, such as 750, so the words say what is true for both (b81 finn-r2)
    _require(payload[player.offset + 0x28] != 0xee, "the game's practice squad screen will not move him: his injury code ends in the byte the game also uses to mark injured reserve (0xEE). Activate him from injured reserve, or heal him, first")
    if promote:
        _require(primary_index in reserves, 'player is not a reserve owned by this team')
        _require(len(active) < ACTIVE_LIMIT, 'promotion requires fewer than 53 active players')
        reserves.remove(primary_index)
        active.append(primary_index)
    else:
        _require(active.count(primary_index) == 1, 'player is not active on this team')
        limit = doc.overflow.limit(team_index) if doc.overflow is not None else RESERVE_LIMIT
        _require(len(reserves) < limit, f'practice squad is full ({limit} players)')
        removed_slot = active.index(primary_index)
        active.remove(primary_index)
        reserves.append(primary_index)
    out = bytearray(payload)
    from . import nfl2k5_roster_arena as arena
    try:
        arena.repack(out, doc, team_index, active, reserves)
    except arena.ArenaError as exc:
        raise PracticeSquadError(str(exc)) from exc
    if not promote:
        out[player.offset + 0x25] &= 0x1f       # C3A90 removal flags 0xE000
        out[player.offset + 0x52] &= ~0x1f     # composed persistent-lock removal
        out[player.offset + 8] = (flags | 4) & ~0x10
        for field in range(team.offset+0x194, team.offset+0x19a):
            value = out[field]
            if value == removed_slot:
                out[field] = 0xff
            elif removed_slot < value < 0x80:  # retail signed-byte comparison
                out[field] -= 1
    candidate = recompute_salary(bytes(out), team_index)
    validate_save(candidate)
    decode(candidate)
    receipt = {'operation': 'promote_reserve' if promote else 'demote_active',
               'team_index': team_index, 'pool': 'primary', 'index': primary_index,
               'active': len(active), 'reserve': len(reserves),
               'salary': struct.unpack_from('<I', candidate, team.offset+0x124)[0]}
    return (payload if check_only else candidate), receipt


@dataclass(frozen=True)
class Site:
    name: str
    va: int
    patched: bytes
    retail: bytes | None = None
    digest: str | None = None

    @property
    def size(self) -> int:
        return len(self.patched)


# hf811 sign cap (reported 12/31: after a release the roster still counted as full). FUN_002B8310, the
# main game's Roster Management move/sign, checks the team's room at 0x2B8338 and then takes the player from his old
# team or the free-agent list before it appends him through 0xC3EE0, whose answer it ignores. Retail checks
# active + 1 <= 54; v0.10 made that a flat 53, which outside a league (a Full club's list still holds its injured reserve
# men, 55 to 65) and in a league's off-season (IR men back, rookies in) refused every sign, also after a release. The
# check now asks the owner's own ps_room (the rule ps_append enforces: 53 in a league's regular season, stage 8 on, else
# the physical room of 65 slots less the practice-squad reserves), so it refuses exactly what the append would refuse and
# in-season franchise signing stays as it was. The Fantasy Draft's limits (0x36ED17, 0x36F844, 0x36F9AC, 0x36FC15,
# 0x36FC39, 0x36FD53) stay at 53: a fantasy draft still fills a club to 53.
MOVE_ROOM_VA = 0x2B8338
MOVE_ROOM_RETAIL = bytes.fromhex('0fb6961c010000' '42' '83fa36' '7e26')   # movzx edx,[esi+0x11c] / inc edx / cmp edx,54 / jle
MOVE_ROOM_V010 = bytes.fromhex('0fb6961c010000' '42' '83fa35' '7e26')     # the same with 53 (v0.10 and its previews)
MOVE_ROOM_OK = 0x2B836B


def _move_room_code() -> bytes:
    at = MOVE_ROOM_VA
    code = bytes.fromhex('8bce')                                                          # mov ecx, esi (the team)
    code += b'\xe8' + struct.pack('<i', SYMBOLS['ps_room'] - (at + len(code) + 5))       # call ps_room
    code += bytes.fromhex('85c0')                                                         # test eax, eax
    code += b'\x75' + struct.pack('<b', MOVE_ROOM_OK - (at + len(code) + 2))             # jne the move
    code += b'\x90' * (len(MOVE_ROOM_RETAIL) - len(code))                                 # the refusal follows
    return code


def _branch(va: int, target: str, retail: str, *, call: bool = False) -> Site:
    pin = bytes.fromhex(retail)
    code = bytes((0xE8 if call else 0xE9,)) + struct.pack('<i', SYMBOLS[target] - va - 5)
    return Site(target, va, code + b'\x90' * (len(pin) - 5), pin)


def sites() -> tuple[Site, ...]:
    hooks = (
        _branch(0xC3EE0, 'ps_append', '8a811c010000'),
        _branch(0x242560, 'ps_fa_add', '8b013dc4090000'),
        _branch(0xE64D0, 'ps_clear', '53568bf10fb65e35'),
        _branch(0x247B40, 'ps_rollover', '53555657e867d3e7ff'),
        _branch(0xBFC30, 'size_adapter', '83ec0885c9'),
        _branch(0xC0B90, 'ps_export', '83ec1c8bc1'),
        _branch(0xC1030, 'ps_import', '81ec30010000'),
        _branch(0x2BFA6E, 'ps_cut', 'e88ddeffff', call=True),
        _branch(0x246FB6, 'ir_restore', 'e825cfe7ffc70600000000', call=True),
        _branch(0x323DD4, 'offer_limit', 'e8173df2ff', call=True),
        _branch(0x325B9E, 'capacity_flags', '80b81c01000041', call=True),
        _branch(0x3269DF, 'draft_limit', 'e89ce1d9ff0fb68e1c01000083e802f7d81bc083e0f583c0413bc8', call=True),
        _branch(0x322BB0, 'cpu_sign_guard', '81ec14010000'),
        _branch(0x323B30, 'pending_sign_guard', '51578bf86a01'),
        _branch(0x325B50, 'draft_sign_guard', '56578bfa8b54240c'),
        _branch(0x2BC670, 'trade_guard', '83ec088b44240c'),
        # b778-tr2: the trade apply removes the outgoing player before each append, but the
        # receiving club can be at the 53-man limit. ps_trade_room proves the final counts fit;
        # these two appends may use the native temporary 54th slot that retail 2K5 expects.
        _branch(0x2BC74B, 'trade_insert', 'e89077e0ff', call=True),
        _branch(0x2BC79A, 'trade_insert', 'e84177e0ff', call=True),
        Site('remove_shift_start', 0xC3ABE, bytes.fromhex('9090'), bytes.fromhex('7d13')),
        Site('remove_shift_bound', 0xC3AC7, bytes.fromhex('4683fe407cf3') + b'\x90'*6,
             bytes.fromhex('0fb6901c010000463bf27ced')),
        Site('remove_null_last', 0xC3AD3, bytes.fromhex('c7800001000000000000') + b'\x90'*4,
             bytes.fromhex('0fb6901c010000c7049000000000')),

        Site('cpu_season_limit', 0x2BFACD, bytes.fromhex('ba35000000'), bytes.fromhex('ba36000000')),
        Site('human_season_limit', 0x2BF977, bytes.fromhex('b035'), bytes.fromhex('b036')),
        Site('season_limit_message', 0xE892B6, '53'.encode('utf-16-le'), '54'.encode('utf-16-le')),
        Site('phase_season_limit', 0x247AFE, bytes.fromhex('83e1f4'), bytes.fromhex('83e1f5')),
        Site('human_auto_cut_limit', 0x2BFD8C, bytes.fromhex('ba35000000'), bytes.fromhex('ba36000000')),
        Site('move_team_room', MOVE_ROOM_VA, _move_room_code(), MOVE_ROOM_RETAIL),
        Site('sign_limit_a', 0x36F844, bytes.fromhex('80bf1c01000035'), bytes.fromhex('80bf1c01000036')),
        Site('sign_limit_b', 0x36F9AC, bytes.fromhex('80bf1c01000035'), bytes.fromhex('80bf1c01000036')),
        Site('sign_limit_c', 0x36FC15, bytes.fromhex('80b81c01000035'), bytes.fromhex('80b81c01000036')),
        Site('sign_limit_d', 0x36FC39, bytes.fromhex('80b81c01000035'), bytes.fromhex('80b81c01000036')),
        Site('sign_screen_limit', 0x36ED17, bytes.fromhex('80b81c01000035'), bytes.fromhex('80b81c01000036')),
        Site('sign_limit_text', 0x36FD53, bytes.fromhex('c744240835000000'), bytes.fromhex('c744240836000000')),
        Site('trade_limit', 0x352A51, bytes.fromhex('83fe35'), bytes.fromhex('83fe36')),
        Site('trade_limit_text', 0x352A76, bytes.fromhex('c744243035000000'), bytes.fromhex('c744243036000000')),

    )
    caves = tuple(Site('runtime', va, code + b'\x90' * (size-len(code)), digest=CAVE_PINS[va])
                  for va, size, code in CAVES)
    return hooks + caves


def _offset(payload: bytes, va: int, sections) -> int:
    for section in sections:
        if section.virtual_address <= va < section.virtual_address + section.raw_size:
            return section.raw_offset + va - section.virtual_address
    raise PracticeSquadError(f'VA 0x{va:X} is outside file-backed XBE sections')


def _state(payload: bytes, site: Site, sections) -> str:
    off = _offset(payload, site.va, sections)
    got = payload[off:off + site.size]
    if len(got) != site.size:
        return 'foreign'
    if got == site.patched:
        return 'applied'
    if site.retail is not None:
        return 'retail' if got == site.retail else 'foreign'
    return 'retail' if hashlib.sha256(got).hexdigest() == site.digest else 'foreign'


def _move_room_is_v010(xbe: bytes, sections) -> bool:
    off = _offset(xbe, MOVE_ROOM_VA, sections)
    return xbe[off:off + len(MOVE_ROOM_V010)] == MOVE_ROOM_V010


def _standalone_status(xbe: bytes) -> str:
    """retail/applied/foreign; partial patches and malformed images fail closed."""
    try:
        sections = _sections(xbe)
        # b765-p1: retain storage/transactions for existing saves, but final
        # cuts must release players instead of silently creating reserves.
        # Accept the complete legacy owner as an upgrade source. A lone cut
        # detour on an otherwise retail executable is still a partial patch.
        cut = next(site for site in sites() if site.va == 0x2BFA6E)
        cut_state = _state(xbe, cut, sections)
        # hf811: a v0.10 executable's flat 53 move check is the applied owner of before the room check (apply upgrades it)
        states = {'applied' if site.va == MOVE_ROOM_VA and _move_room_is_v010(xbe, sections) else
                  _state(xbe, site, sections) for site in sites() if site.va != cut.va}
        if len(states) != 1 or cut_state == 'foreign':
            return 'foreign'
        state = states.pop()
        return state if state == 'applied' or cut_state == state else 'foreign'
    except (ValueError, struct.error, IndexError):
        return 'foreign'


def _base_status(xbe: bytes) -> str:
    from . import nfl2k5_roster_fill_composition as composition
    try:
        return _standalone_status(composition.project(xbe, "squad"))
    except (ValueError, KeyError, TypeError, struct.error, IndexError, StopIteration):
        return 'foreign'


def revert(xbe: bytes, retail: bytes) -> tuple[bytes, dict]:
    from . import nfl2k5_roster_fill_composition as composition
    return composition.revert(xbe, retail, "squad")


def status(xbe: bytes) -> str:
    from . import nfl2k5_roster_arena_growth as growth
    try:
        return _base_status(growth.project(xbe))
    except (ValueError, KeyError, TypeError, struct.error, IndexError, StopIteration):
        return 'foreign'


def is_v04_retirement(xbe: bytes) -> bool:
    return len(xbe) == 12_300_288 and hashlib.sha256(xbe).hexdigest() in _V04_RETIREMENT_HASHES


def retirement_status(xbe: bytes) -> str:
    return 'applied' if is_v04_retirement(xbe) else status(xbe)


def apply(xbe: bytes) -> tuple[bytes, dict[str, object]]:
    """Apply atomically to a copy and repair each changed XBE section digest."""
    state = retirement_status(xbe)
    _require(state != 'foreign', 'practice-squad sites are foreign or partially patched')
    receipt: dict[str, object] = {'status': 'applied', 'active_limit': ACTIVE_LIMIT,
        'reserve_limit': RESERVE_LIMIT, 'storage_version': VERSION,
        'preset_tier': 'EXPERIMENTAL', 'runtime_verified': False,
        'reserve_salary': 'zero cap cost; existing contract retained for promotion',
        'in_game_ui': False, 'automatic_preseason_reserves': False,
        'changed_bytes': 0, 'sections_repinned': []}
    if state == 'applied':
        cut = next(site for site in sites() if site.va == 0x2BFA6E)
        move = next(site for site in sites() if site.va == MOVE_ROOM_VA)
        sections = _sections(xbe)
        out = bytearray(xbe)
        touched = []
        # a hash-pinned v0.4 retirement image keeps its bytes but for the cut (its hash is what recognizes it)
        normalize = ((cut, cut.retail),) if is_v04_retirement(xbe) else ((cut, cut.retail), (move, move.patched))
        for site, wanted in normalize:
            off = _offset(xbe, site.va, sections)
            if xbe[off:off + site.size] != wanted:
                out[off:off + site.size] = wanted
                touched.append(_section_for_offset(sections, off))
        if not touched:
            return bytes(xbe), receipt
        for section in {section.index: section for section in touched}.values():
            at = section.header_offset + 36
            out[at:at + 20] = section_digest(out, section)
        result = bytes(out)
        _require(retirement_status(result) == 'applied', 'reserve compatibility postcondition failed')
        receipt['changed_bytes'] = sum(a != b for a, b in zip(xbe, result))
        receipt['sections_repinned'] = sorted({section.index for section in touched})
        return result, receipt
    from . import nfl2k5_roster_fill_composition as composition
    shared = composition.installation_edits(xbe, "squad")
    sections = _sections(xbe)
    out = bytearray(xbe)
    touched = set()
    for site in sites():
        off = _offset(xbe, site.va, sections)
        section = _section_for_offset(sections, off)
        _require(off + site.size <= section.raw_offset + section.raw_size, 'patch straddles XBE sections')
        out[off:off + site.size] = site.retail if site.va == 0x2BFA6E else site.patched
        touched.add(section.index)
    for address, code in shared:
        off = _offset(xbe, address, sections)
        out[off:off + len(code)] = code
        touched.add(_section_for_offset(sections, off).index)
    for section in sections:
        if section.index in touched:
            at = section.header_offset + 36
            out[at:at+20] = section_digest(bytes(out), section)
    patched = bytes(out)
    _require(status(patched) == 'applied', 'practice-squad post-apply verification failed')
    receipt['changed_bytes'] = sum(a != b for a,b in zip(xbe, patched))
    receipt['sections_repinned'] = sorted(touched)
    return patched, receipt
