"""Paired ROST allocation and native consumer migration. EXPERIMENTAL / UNWITNESSED.

Reserve REQUESTS in the complete union first. Existing practice-squad entry
addresses remain stable ABI bridges into sealed allocator code. Their original
owner validates the exact delegated installation before accepting those bytes.

b780 modes2 (Q27): the runtime's practice staging (arena_stage, tools/roster_arena/lifecycle.h) tested league type
1, the Tournament, so Franchise Free Practice never included practice-squad reserves; it tests 2 (Franchise) now. A
runtime with the earlier test (beta-78 .. the v0.9 RC, both the reserve and the capacity form) reads "previous" and
apply() upgrades it in place: one byte of the owned code, the same hooks.
"""
from __future__ import annotations

import hashlib
import struct

from . import nfl2k5_roster_arena as arena
from . import nfl2k5_roster_arena_code as assembly
from . import nfl2k5_xbe_space as space
from . import nfl2k5_rdata_sites as rdata
from . import nfl2k5_practice_squad as ps
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = 'nfl2k5_roster_arena_growth'
CODE_SIZE = 8192
REQUESTS = ((OWNER, 'code', CODE_SIZE, 16),)
OPTION_OFFSET = (len(assembly.CODE) + 3) & ~3
CAPACITY_OPTION_OFFSET = (len(assembly.CAPACITY_CODE) + 3) & ~3
CAPACITY_FLAG = 0x200
# b779 ag1: an already built beta-78 executable carries the 0xB0000 capacity runtime (frozen in
# nfl2k5_roster_arena_code_b78). It is recognized (status, settings, the retail projection other owners validate
# against) but never installed; the flag below only marks it in _owned_state's answer, it is not an option word.
LEGACY_FLAG = 0x10000
# b780 modes2: marks the beta-78 .. v0.9 RC runtime (arena_stage compared league type 1) in _owned_state's answer only
PREVIOUS_FLAG = 0x20000
# b81 squads (PS5): marks the capacity runtime as beta 79 to the beta 81 previews installed it (frozen in
# nfl2k5_roster_arena_code_b81: reserves stayed off in the capacity arena, 12 a club) in _owned_state's answer only.
# apply() upgrades it in place to the current runtime (its code, the options word and every hook and bridge that names one
# of its labels), which turns the capacity layout's 16 reserves and the international 17th on when an arena loads.
PRE_SQUADS_FLAG = 0x40000
# The capacity runtime of the beta 81 previews (16 reserves on, before Practice capped a club count above 65): frozen in the same
# module, marked in _owned_state's answer only, upgraded in place the same way.
PREVIEW_FLAG = 0x80000
UPGRADES_PREVIOUS = True
_LEAGUE_TEST = bytes.fromhex('833da076e500')     # cmp dword ptr [0xE576A0], imm8 (arena_stage's league test is
                                                 # the only one against 2; the others test 0)
RESOURCE_BODY_LIMIT = arena.ARENA_SIZE + 0x40
CAPACITY_RESOURCE_BODY_LIMIT = arena.CAPACITY_ARENA_SIZE + 0x40
# The disc ROST handler C1EA0 reads the declared body size (resource header +4) into EDI and
# refuses a body that does not fit: retail `cmp [0xB72808], edi / jb refuse` (capacity 0x91000,
# retail body 0x90F60). A body is the 0x40-byte resource object followed by the arena, so the
# grown body is 0x92040, which the retail compare against the 0x92000 capacity would refuse.
# The edit compares EDI with 0x92040 and refuses only a LARGER body (`ja`): the grown main
# roster and every smaller ROST (the 75 historic rosters) are admitted as retail admits them,
# and C1E30, which copies the body after its 0x40-byte object (the layout of every disc ROST),
# puts at most ARENA_SIZE bytes in the arena. Before beta 76 the edit rewrote only the compare
# (`cmp edi, 0x92060`) and kept the retail `jb`, which refused every body below 0x92060, the
# grown roster included: the load never ran, the roster root stayed 0, and the first boot reader
# (C7530 -> 133B80 -> C4C50, `cmp ecx, [eax+0x18]` at C4C6A) faulted at the SEGA logo.
HELP_TEXT = ('EXPERIMENTAL / UNWITNESSED. Retail: 65 player slots and two created teams. '
             'Patch: a larger roster save supports 16 reserves, an explicitly eligible 17th, '
             'and two optional extra created teams. Requires a migrated save. The roster capacity layout '
             'always carries 16 reserves and the international 17th for every club.')
GUARDS = (
    (0xc0500, 0x227, 'eb0e521db60f858a2012e8bf17e648f6d8e58ebcbae0abe7e5fce385caeacf44'),
    (0xc0730, 0x225, 'a36864f678485ca058c4506c0829984abdff8afe38920f0d8d627828db2d77c6'),
    (0xc1e30, 0x4c, '379b8d859f833a1677e9166383ff1ba7f0af16c081727596636ff99cc17430e7'),
    (0xc1f00, 0x4f, '1ffd2c08ad85815ac48587bc51d1d7a2219c45c666e6e993ab90dbc47e6a119d'),
    (0xc1f90, 0xb0, '09b50a61bd32716f93d7e57a35235cbe85b1e4b911d9c4c6d15a554eeb711bb7'),
    (0xc2040, 0x13b, '2e1295f7287f5707b49f59df455eb22164804cac0cc8e50fee1d3d6dcee4f43c'),
    (0xc2180, 0x115, '2659d44266d6cfb39953d4bdba8eca2f5fa71c70a1c9b009723652e5b876dc04'),
)
BRIDGES = {
    **{name: name for name in ('ps_append', 'ps_fa_add', 'ps_clear', 'ps_rollover',
                               'ps_cut', 'ps_ir_append', 'ps_limit', 'ps_room',
                               'ps_trade_room', 'trade_insert', 'ps_demote', 'ps_promote', 'size_adapter')},
    'reserve_count': 'count_adapter', 'ps_export': 'arena_export', 'ps_import': 'arena_import',
}


class ArenaGrowthError(ValueError):
    """Mixed executable/resource state, unsupported configuration or missing allocation."""


def require(ok, message):
    if not ok:
        raise ArenaGrowthError(message)


def options(reserves_16=True, created_teams_extra=0, capacity=False):
    """The runtime's options word. b81 squads (PS5): the capacity layout always carries 16 reserves (and every club's
    international 17th), so capacity growth implies 0x100; it composes with the two extra created teams."""
    require(type(reserves_16) is bool and type(created_teams_extra) is int
            and created_teams_extra in (0, 2) and type(capacity) is bool,
            'select 16 reserves, zero or two extra teams, and/or capacity growth')
    require(reserves_16 or created_teams_extra or capacity, 'select at least one arena growth option')
    return (0x100 if reserves_16 or capacity else 0) | created_teams_extra | (CAPACITY_FLAG if capacity else 0)


def allocation(payload):
    matches = [a for a in space.layout(payload)['allocations'] if a['owner'] == OWNER]
    require(len(matches) == 1, 'reserve the complete arena growth allocator union first')
    result = matches[0]
    require((result['kind'], result['size'], result['align']) == ('code', CODE_SIZE, 16),
            'foreign arena growth allocation')
    return result


def _legacy():
    from . import nfl2k5_roster_arena_code_b78 as legacy
    return legacy


def _pre_squads():
    from . import nfl2k5_roster_arena_code_b81 as frozen
    return frozen


def _frozen(form):
    """(code, relocations, labels) of an earlier capacity runtime: True is the pre-squads one, "preview" the beta 81 previews'."""
    prefix = 'PREVIEW' if form == 'preview' else 'PRE_SQUADS'
    return tuple(getattr(_pre_squads(), f'{prefix}_CAPACITY_{part}') for part in ('CODE', 'RELOCATIONS', 'LABELS'))


def _form(flags):
    return 'preview' if flags & PREVIEW_FLAG else bool(flags & PRE_SQUADS_FLAG)


def _league_at(blob):
    """Offset of arena_stage's league imm8 (the runtime holds exactly one test of [0xE576A0] against an imm8)."""
    test = _LEAGUE_TEST + b'\x02'
    require(blob.count(test) == 1, 'arena runtime league test moved')
    return blob.index(test) + len(_LEAGUE_TEST)


def code_for(va, flags, legacy=False, previous=False, pre_squads=False):
    capacity = bool(flags & CAPACITY_FLAG)
    options(bool(flags & 0x100), flags & 255, capacity)
    require(flags & ~0x302 == 0, 'unknown arena executable options')
    require(not (legacy or pre_squads) or capacity, 'only the capacity runtime has a beta-78 or pre-squads form')
    require(not (legacy and pre_squads), 'one earlier form at a time')
    if legacy:
        old = _legacy()
        blob, relocations = old.LEGACY_CAPACITY_CODE, old.LEGACY_CAPACITY_RELOCATIONS
        option_offset = (len(blob) + 3) & ~3
    elif pre_squads:
        blob, relocations, _labels = _frozen(pre_squads)
        option_offset = (len(blob) + 3) & ~3
    else:
        blob = assembly.CAPACITY_CODE if capacity else assembly.CODE
        relocations = assembly.CAPACITY_RELOCATIONS if capacity else assembly.RELOCATIONS
        option_offset = CAPACITY_OPTION_OFFSET if capacity else OPTION_OFFSET
    out = bytearray(blob)
    if previous:
        require(not legacy, 'the beta-78 capacity runtime has no previous form')
        at = _league_at(out)
        require(out[at] == 2, 'arena runtime league test')
        out[at] = 1             # beta-78 .. v0.9 RC: compared the Tournament's type
    out.extend(b'\xcc' * (option_offset - len(out)))
    out.extend(struct.pack('<I', flags))
    symbols = {'code': va, 'arena_options': va + option_offset, '': 0}
    for off, kind, symbol, value in relocations:
        addend = struct.unpack_from('<I', out, off)[0]
        target = symbols[symbol] + value + addend
        if kind == 2:
            target -= va + off
        struct.pack_into('<I', out, off, target & 0xFFFFFFFF)
    require(len(out) <= CODE_SIZE, 'arena growth exceeds its RX request')
    return bytes(out).ljust(CODE_SIZE, b'\xcc')


def _jump(va, target, size):
    return b'\xe9' + struct.pack('<i', target - va - 5) + b'\x90' * (size - 5)


def _my_career_present(payload):
    """Whether the generic MyCareer owner is reserved in this build.

    ``my_career_mode.status`` validates companion owners, one of which asks this owner's
    ``project`` for the practice-squad status; calling it here would recurse. The reserved
    allocation is the stable fact: with MyCareer present its updated runtime owns the two save
    sites and this owner's capacity shims are optional (they are absent in a real build and
    already restored in MyCareer's own validation copy). Without it, the shims are required."""
    try:
        from . import nfl2k5_my_career_mode as my_career
        return any(a['owner'] == my_career.OWNER for a in space.layout(payload)['allocations'])
    except (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError):
        return False


def sites(va, capacity=False, my_career=False, legacy=False, pre_squads=False):
    from . import nfl2k5_practice_reserves as pr
    table = (_legacy().LEGACY_CAPACITY_LABELS if legacy else
             _frozen(pre_squads)[2] if pre_squads else
             assembly.CAPACITY_LABELS if capacity else assembly.LABELS)
    labels = {name: va + offset for name, offset in table.items()}
    arena_size = (arena.LEGACY_CAPACITY_ARENA_SIZE if legacy else
                  arena.CAPACITY_ARENA_SIZE if capacity else arena.ARENA_SIZE)
    result = []
    for old_name, new_name in BRIDGES.items():
        if new_name not in labels:
            continue
        address = ps.SYMBOLS[old_name]
        cave = next(s for s in ps.sites() if s.name == 'runtime' and s.va <= address < s.va + s.size)
        before = cave.patched[address - cave.va:address - cave.va + 5]
        require(len(before) == 5, 'bridge crosses its original owner extent')
        result.append((old_name, address, before, _jump(address, labels[new_name], 5)))
    for name, address, pin, target in (
        ('remove', 0xC3A90, '0fb6901c010000', 'remove_adapter'),
        ('save', 0xC1F90, 'a11829b700', 'arena_save'),
        ('load', 0xC2040, '568bf185f6', 'arena_load'),
        ('roster_load', 0xC2180, '85c90f840c010000', 'arena_load'),
        ('single_team_export', 0xC0FA0, '81ec04010000', 'arena_export_one'),
        ('created_predicate', 0x319370, '668b8018010000', 'created_adapter'),
    ):
        before = bytes.fromhex(pin)
        result.append((name, address, before, _jump(address, labels[target], len(before))))
    result.extend((
        ('arena_capacity', 0xC1F2D, bytes.fromhex('c7050828b70000100900'),
         bytes.fromhex('c7050828b700') + struct.pack('<I', arena_size)),
        ('arena_allocation', 0xC1F3C, bytes.fromhex('ba00100900'),
         b'\xba' + struct.pack('<I', arena_size)),
        ('resource_admission', 0xC1EB3, bytes.fromhex('393d0828b7007233'),
         b'\x81\xff' + struct.pack('<I', arena_size + 0x40) + b'\x77\x33'),
        ('practice_projection', pr.STAGE_VA, pr.sites()[0][3], _jump(pr.STAGE_VA, labels['arena_stage'], pr.STAGE_SIZE)),
    ))
    if capacity and not my_career:
        # b778 fa6: the save-list admission compare and the franchise load's wrapper-size call.
        # A capacity build that also installs the generic MyCareer owner owns these two sites in
        # that owner's updated runtime (which accepts the capacity sizes itself); patch them here
        # only when MyCareer is absent.
        result.extend((
            ('capacity_admission', 0x16ABCF, bytes.fromhex('3986ccc1bd00'),
             _jump(0x16ABCF, labels['capacity_admission'], 6)),
            ('capacity_load_size', 0x16E7E5, bytes.fromhex('e86616f5ff'),
             _jump(0x16E7E5, labels['capacity_load_size'], 5)),
        ))
    return tuple(result)


def _check_guards(image, edits, payload=None, my_career=False):
    for address, size, digest in GUARDS:
        raw = bytearray(image.read(address, size))
        for _name, va, before, after in edits:
            if address <= va and va + len(before) <= address + size:
                at = va-address
                require(bytes(raw[at:at+len(before)]) in (before, after), 'foreign guarded arena instruction')
                raw[at:at+len(before)] = before
        # b76-k1: the roster heap (nfl2k5_k128) owns the roster block's heap call at 0xC1F37, inside
        # the guarded 0xC1F00. Only its exact installed call is normalized back to retail here.
        from . import nfl2k5_k128 as k128
        if payload is not None and address <= k128.ROSTER_SITE_VA < address + size \
                and k128.roster_site_state(payload) == 'k128':
            at = k128.ROSTER_SITE_VA - address
            raw[at:at + len(k128.RETAIL_ROSTER_SITE)] = k128.RETAIL_ROSTER_SITE
        # b778 fa6: the generic MyCareer owner edits 0x16ABB5 and 0x16E7E5 through its own complete
        # runtime. A capacity build that carries it skips this owner's save shims, so normalize the
        # companion's exact installed instructions before hashing the guarded span.
        if payload is not None and my_career:
            from . import nfl2k5_my_career_mode as mc
            for va, before in ((0x16ABB5, bytes.fromhex('e856feffffeb13')),
                               (0x16E7E5, bytes.fromhex('e86616f5ff'))):
                if address <= va and va + len(before) <= address + size:
                    at = va-address
                    raw[at:at+len(before)] = before
        require(hashlib.sha256(raw).hexdigest() == digest, 'foreign arena load/save/relocation consumer')


def _owned_state(payload):
    layout = space.layout(payload)
    found = [a for a in layout['allocations'] if a['owner'] == OWNER]
    image = XbeImage(payload)
    my_career = _my_career_present(payload)
    if not found:
        _check_guards(image, sites(0), payload, my_career)
        # Only our new hook sites are relevant before the base PS prerequisites
        # exist; their runtime caves remain the original owner's responsibility.
        for _name, address, before, _after in sites(0):
            if _name in ('remove', 'save', 'load', 'roster_load', 'single_team_export', 'created_predicate', 'arena_capacity',
                         'arena_allocation', 'resource_admission'):
                require(image.read(address, len(before)) == before, 'arena hook without allocation')
        require(ps._base_status(payload) != 'foreign', 'foreign unallocated reserve bridges')
        return 'retail', None, None
    site = allocation(payload)
    blob = image.read(site['va'], CODE_SIZE)
    if blob == b'\xcc' * CODE_SIZE:
        _check_guards(image, sites(site['va'], False), payload, my_career)
        edits = sites(site['va'])
        for name, address, before, _after in edits:
            if name not in BRIDGES and name != 'practice_projection':
                require(image.read(address, len(before)) == before, 'arena hook with empty allocation')
        require(ps._base_status(payload) != 'foreign', 'reserve bridge installed with empty arena allocation')
        return 'retail', site, None
    legacy_offset = (len(_legacy().LEGACY_CAPACITY_CODE) + 3) & ~3
    pre_offset, preview_offset = ((len(_frozen(form)[0]) + 3) & ~3 for form in (True, 'preview'))
    for capacity, offset, legacy, pre_squads in ((False, OPTION_OFFSET, False, False),
                                                 (True, CAPACITY_OPTION_OFFSET, False, False),
                                                 (True, legacy_offset, True, False), (True, pre_offset, False, True),
                                                 (True, preview_offset, False, 'preview')):
        if offset + 4 > CODE_SIZE:
            continue
        flags = struct.unpack_from('<I', blob, offset)[0]
        if flags & ~0x302 or bool(flags & CAPACITY_FLAG) != capacity:
            continue
        for previous in ((False,) if legacy or pre_squads == 'preview' else (False, True)):
            try:
                candidate = code_for(site['va'], flags, legacy, previous, pre_squads)
            except ValueError:
                continue
            if blob == candidate:
                all_edits = sites(site['va'], capacity, False, legacy, pre_squads)
                status_edits = sites(site['va'], capacity, my_career, legacy, pre_squads)
                _check_guards(image, all_edits, payload, my_career)
                require(rdata.status(payload, status_edits) == 'applied', 'mixed arena runtime bridges/hooks')
                return ('previous' if previous or pre_squads else 'applied'), site, \
                    flags | (LEGACY_FLAG if legacy else 0) | (PREVIOUS_FLAG if previous else 0) | \
                    (PREVIEW_FLAG if pre_squads == 'preview' else PRE_SQUADS_FLAG if pre_squads else 0)
    require(False, 'foreign arena runtime code/options')


def project(payload):
    """Restore only exactly verified delegated bytes for prerequisite status.

    Never normalize a partial/foreign installation or bypass the allocator seals.
    """
    state, site, flags = _owned_state(payload)
    if state == 'retail':
        return payload
    out = bytearray(payload)
    capacity = bool(flags & CAPACITY_FLAG)
    for _, address, before, _after in sites(site['va'], capacity, False, bool(flags & LEGACY_FLAG),
                                            _form(flags)):
        at = rdata.offset_of(payload, address)
        out[at:at + len(before)] = before
    for section in _sections(out):
        at = section.header_offset + 36
        out[at:at + 20] = section_digest(out, section)
    return bytes(out)


def status(payload):
    try:
        state = _owned_state(payload)[0]
        if state in ('applied', 'previous'):
            require(ps._base_status(project(payload)) == 'applied', 'missing practice-squad runtime')
        return state
    except (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError, StopIteration):
        return 'foreign'


def read_settings(payload):
    state = status(payload)
    if state not in ('applied', 'previous'):
        return {'status': state, 'reserves_16': False, 'created_teams_extra': 0, 'capacity': False}
    flags = _owned_state(payload)[2]
    legacy = bool(flags & LEGACY_FLAG)
    return {'status': state, 'reserves_16': bool(flags & 0x100), 'created_teams_extra': flags & 255,
            'capacity': bool(flags & CAPACITY_FLAG), 'legacy_capacity': legacy,
            'pre_squads': bool(_form(flags)),
            'arena_size': (arena.LEGACY_CAPACITY_ARENA_SIZE if legacy else
                           arena.CAPACITY_ARENA_SIZE if flags & CAPACITY_FLAG else arena.ARENA_SIZE)}


def _rewrite_sites(payload, old_sites, new_sites):
    """Every hook and bridge from its earlier form to the current one (same names, addresses and retail bytes); a
    bridge added by the current form is installed from its before bytes; the touched sections' digests are repinned."""
    from .nfl2k5_bump_strength import _section_for_offset
    old = {name: (address, before, after) for name, address, before, after in old_sites}
    require(set(old) <= {name for name, *_ in new_sites}, 'arena hook set differs between the two runtime forms')
    out, sections, touched = bytearray(payload), _sections(payload), set()
    for name, address, before, after in new_sites:
        at = rdata.offset_of(payload, address)
        if name in old:
            o_address, o_before, o_after = old[name]
            require((o_address, o_before) == (address, before) and len(o_after) == len(after), 'arena hook moved')
            require(bytes(out[at:at + len(after)]) == o_after, f'arena hook {name} is not the earlier runtime\'s')
        else:
            require(bytes(out[at:at + len(before)]) == before, f'new arena hook {name} is not at its before bytes')
        out[at:at + len(after)] = after
        touched.add(_section_for_offset(sections, at).index)
    for section in sections:
        if section.index in touched:
            at = section.header_offset + 36
            out[at:at + 20] = section_digest(bytes(out), section)
    return bytes(out)


def apply(payload, *, reserves_16=True, created_teams_extra=0, capacity=False):
    flags = options(reserves_16, created_teams_extra, capacity)
    state = status(payload)
    require(state != 'foreign', 'foreign/mixed arena growth executable; refusing')
    arena_size = arena.CAPACITY_ARENA_SIZE if capacity else arena.ARENA_SIZE
    block_offset = arena.CAPACITY_BLOCK_OFFSET if capacity else arena.BLOCK_OFFSET
    common = {'owner': OWNER, 'experimental': True, 'runtime_witnessed': False,
              'reserves_16': reserves_16, 'created_teams_extra': created_teams_extra,
              'capacity': capacity, 'arena_size': arena_size, 'overflow_offset': block_offset,
              'active_limit': 53, 'reserve_limit': 16 if reserves_16 else 12,
              'eligible_reserve_limit': 17 if reserves_16 else 12, 'code_bytes': len(assembly.CAPACITY_CODE if capacity else assembly.CODE),
              'code_capacity': CODE_SIZE, 'runtime_state_bytes': 0,
              'requires_paired_rost_resource': True, 'requires_save_migration': True}
    my_career = _my_career_present(payload)
    common['save_path_shims'] = bool(capacity and not my_career)
    common['my_career_companion'] = bool(capacity and my_career)
    if state == 'applied':
        owned = _owned_state(payload)[2]
        require(not owned & LEGACY_FLAG, 'a beta-78 capacity runtime (0xB0000) is installed; rebuild from the original')
        if owned != flags and owned & CAPACITY_FLAG and flags & CAPACITY_FLAG and owned | flags == flags:
            # b81 squads: the capacity runtime gains the two extra created teams' option (the arena itself carries them)
            site = allocation(payload)
            old = XbeImage(payload).read(site['va'], CODE_SIZE)
            result, _ = space.install_code(payload, OWNER, code_for(site['va'], flags), previous=old)
            require(status(result) == 'applied' and _owned_state(result)[2] == flags, 'arena options upgrade failed')
            return result, {**common, 'already_applied': False, 'upgraded': True, 'previous_options': owned,
                            'changed_bytes': sum(a != b for a, b in zip(payload, result))}
        require(owned == flags, 'arena options differ; rebuild from original')
        return payload, {**common, 'already_applied': True, 'changed_bytes': 0}
    if state == 'previous' and _form(_owned_state(payload)[2]):
        # b81 squads (PS5): the capacity runtime of beta 79 to the beta 81 previews (and its league-1 form) becomes the
        # current one in place: the owned code and options word, then every hook and bridge that names one of its labels.
        owned = _owned_state(payload)[2]
        base = owned & 0x3FF
        require(capacity and base & CAPACITY_FLAG and (base | 0x100) | flags == flags,
                'arena options differ; rebuild from original')
        site = allocation(payload)
        old = XbeImage(payload).read(site['va'], CODE_SIZE)
        result, _ = space.install_code(payload, OWNER, code_for(site['va'], flags), previous=old)
        result = _rewrite_sites(result, sites(site['va'], True, my_career, pre_squads=_form(owned)),
                                sites(site['va'], True, my_career))
        require(status(result) == 'applied' and _owned_state(result)[2] == flags, 'arena growth upgrade read-back failed')
        return result, {**common, 'already_applied': False, 'upgraded': True,
                        'previous_revision': ('capacity runtime of the beta 81 previews' if owned & PREVIEW_FLAG else
                                              'capacity runtime before the 16-reserve layout')
                                             + (' (league 1)' if owned & PREVIOUS_FLAG else ''),
                        'changed_bytes': sum(a != b for a, b in zip(payload, result))}
    if state == 'previous':
        # b780 modes2: the earlier runtime (league 1 in arena_stage) becomes this one in place: the owned code only
        owned = _owned_state(payload)[2]
        require(owned & ~PREVIOUS_FLAG == flags, 'arena options differ; rebuild from original')
        site = allocation(payload)
        old = XbeImage(payload).read(site['va'], CODE_SIZE)
        result, _ = space.install_code(payload, OWNER, code_for(site['va'], flags), previous=old)
        require(status(result) == 'applied', 'arena growth upgrade read-back failed')
        return result, {**common, 'already_applied': False, 'upgraded': True, 'previous_revision': 'league 1',
                        'changed_bytes': sum(a != b for a, b in zip(payload, result))}
    # Validate the full input before constructing any candidate. Each dependency
    # also pins complete foreign/mixed states, and all operations are copy-only.
    from . import nfl2k5_franchise_practice as fp
    from . import nfl2k5_practice_reserves as pr
    payload_before = payload
    if space.status(payload) == 'retail':
        payload, _ = space.apply(payload, REQUESTS, scaleout=True)
    site = allocation(payload)
    for prerequisite in (ps, fp, pr):
        # an already-installed prerequisite (or one delegated to the Practice Squad screen's
        # replaced Coach's Desk table) is kept as is; only a retail one is installed here (b780 modes2: and a
        # previous practice staging is upgraded first, since the projection's before-bytes are this revision's)
        if prerequisite.status(payload) in ('retail', 'previous'):
            payload, _ = prerequisite.apply(payload)
    require(rdata.status(payload, sites(site['va'], capacity, my_career)) == 'retail', 'foreign arena prerequisites')
    result, code_receipt = space.install_code(payload, OWNER, code_for(site['va'], flags))
    result, receipt = rdata.apply(result, sites(site['va'], capacity, my_career), OWNER)
    require(status(result) == 'applied', 'arena growth postcondition failed')
    return result, {**common, **receipt, 'already_applied': False, 'code_install': code_receipt,
                    'before_sha256': hashlib.sha256(payload_before).hexdigest(),
                    'after_sha256': hashlib.sha256(result).hexdigest(),
                    'file_growth': len(result) - len(payload_before),
                    'changed_bytes': sum(a != b for a, b in zip(payload_before, result)) + len(result) - len(payload_before),
                    'consumers': [{'name': name, 'address': hex(address)}
                                  for name, address, _, _ in sites(site['va'], capacity, my_career)]}
