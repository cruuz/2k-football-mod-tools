#!/usr/bin/env python3
"""SOFTDRINK defense generator v2 (beta 77, job p48d).

DESIGN on PROVED OFFLINE inputs:
  * fronts: every lineman on a real technique (design.py), one-gap rush lanes per technique, never two defenders within
    1.7 yd, no standing defender inside the tackles near the ball except the named Mug pressure look;
  * coverages: whole retail 2K5 coverage scripts (with their native 0x1B pre-snap alignment nodes), classified by
    structure (library.py) and renamed with the modern vocabulary; authored only where retail has no such structure;
  * situation: formation ratings (bits 21-29, 0x207EF0) per role and per-play CPU score bands (bits 9-11, 0x203F20)
    fitted to each coordinator's sourced 2025 coverage/blitz rates (pb/research/defense_tendencies_2025.json);
  * the pack pins the exact offense compile it is applied after (Build order: offense, then defense).

Run (job worktree only; it writes data/playbooks/softdrink_<team>_defense.2k5book and pb/v2/defense/out/*):
  python3 pb/v2/defense/build.py [--team KC] [--offense-dir data/playbooks] [--workers 4]
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import copy
from dataclasses import dataclass, field
import hashlib
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(HERE), str(ROOT), str(ROOT / 'tools')):
    if p not in sys.path:
        sys.path.insert(0, p)
sys.dont_write_bytecode = True

import library as L  # noqa: E402
import design as D  # noqa: E402
import okie  # noqa: E402
from mod_editor.core import nfl2k5_playbook_pack as pk  # noqa: E402
from mod_editor.core import nfl2k5_play_library as lib  # noqa: E402
from mod_editor.core import nfl2k5_playbook_inspector as ip  # noqa: E402
from mod_editor.core import nfl2k5_play_codec as codec  # noqa: E402
from mod_editor.core import nfl2k5_defense_lint as dlint  # noqa: E402

OUT = HERE / 'out'
VERSION = '2.0.1'
AUTHOR = 'SOFTDRINK / Claude Opus 5.5 (p48d)'
NEUTRAL_START = (0x1B, [0, 0, 0, 0, 0, 0])
PRESSURE_BIT = 0x10000
BAND_CURVE = (2.0, 1.4, 1.0, 0.5, 0.1, 0.1, 0.1, 0.1)
# 0x203F20 multiplies a pressure-tagged (0x10000) pair by 1.6 - 0.15 * m, m = the native player matchup 0x205660
# (1.525 at m = 0.5, PROVED OFFLINE test_inherited_header_curve).  m depends on the players and the play; the native
# call-mix fixture showed effective multipliers of about 0.6 to 1.2.  DESIGN: the fit assumes 1.0 (m = 4, the middle
# of the scale), so blitz frequency is neither tuned to an optimistic nor a pessimistic matchup.
MATCHUP_MULT = 1.0


def weight(band: int, pressure: bool) -> float:
    return (BAND_CURVE[band] * (MATCHUP_MULT if pressure else 1.0)) ** 3


# ---------------------------------------------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------------------------------------------
def offense_pack_path(team: str, offense_dir: Path) -> Path:
    name = 'giants' if team == 'NYG' else team.lower()
    return offense_dir / f'softdrink_{name}_modern.2k5book'


def compiled_source(team: str, offense_dir: Path, image: Path = L.RETAIL_IMAGE) -> tuple[bytes, Path]:
    from nfl2k5_playbook_position_recode import OuterImage, BOOK_ENTRIES
    path = offense_pack_path(team, offense_dir)
    with OuterImage(image) as img:
        raw = img.read_entry(BOOK_ENTRIES[team])
        source = pk.apply_pack_to_resource(raw, pk.load_pack(path), xbe=img.path).replacement
    return source, path


# ---------------------------------------------------------------------------------------------------------------
# Roles: which native formation plays which part
# ---------------------------------------------------------------------------------------------------------------
@dataclass
class Role:
    key: str                    # base, base2, bear, nickel, dime, nickel_odd, dime_odd, mug
    fi: int | None              # source formation index (None until an appended clone is compiled)
    source_name: str
    name: str                   # display name
    type_code: int
    codes: tuple
    kinds: list
    category_index: int
    category_code: int
    positions: dict = field(default_factory=dict)
    situation: tuple | None = None
    family: str = ''
    donor_fi: int | None = None  # for appended formations, and for the Bear merged into the base personnel group
    keep_geometry: bool = False
    merged: bool = False         # Bear moved into the 4-3 personnel group (same personnel), so ratings choose it


def detect_roles(book, body, team: str, scheme: D.Scheme) -> dict[str, Role]:
    roles = {}
    by_name = {}
    for f in book.formations:
        rec = lib.formation_record(body, f.index)
        if not 4 <= rec.type_code <= 7:
            continue
        info = lib.defense_personnel(book, body, f.index)
        by_name[f.name] = Role('', f.index, f.name, f.name, rec.type_code, tuple(info['codes']),
                               [c & 31 for c in info['codes']], info['category_index'], info['category_code'])
    odd_book = '3-4' in by_name and '4-3' not in by_name
    both = '3-4' in by_name and '4-3' in by_name

    def take(key, src, name):
        if src in by_name:
            r = copy.copy(by_name[src])
            r.key, r.name = key, name
            roles[key] = r

    if odd_book:
        take('base', '3-4', '3-4 Okie')
    elif both:
        if scheme.family == 'odd':
            take('base', '3-4', '3-4 Okie')
            take('base2', '4-3', '4-3 Wide')
        else:
            take('base', '4-3', '4-3 Over')
            take('base2', '3-4', '3-4 Okie')
    else:
        take('base', '4-3', '4-3 Wide' if scheme.family == 'odd' else '4-3 Over')
    nk = by_name.get('Nickel')
    if nk is not None:
        odd = nk.type_code == 4
        take('nickel', 'Nickel', 'Nickel Okie' if odd else ('Nickel Wide' if scheme.family == 'odd' else 'Nickel Over'))
    dm = by_name.get('Dime')
    if dm is not None:
        take('dime', 'Dime', 'Dime Okie' if dm.type_code == 4 else ('Dime Wide' if scheme.family == 'odd' else 'Dime Over'))
    take('bear', 'Bear', 'Bear 46')
    take('nickel_odd', '3-3', 'Nickel 3-3 Okie')
    take('dime_odd', '3-2', 'Dime 3-2 Okie')
    take('dime_odd', 'Dime Odd', 'Dime 3-2 Okie')
    # The 5-2 (OAK) and Goalline/Prevent stay retail.
    return roles


def role_family(role: Role, scheme: D.Scheme) -> D.LineFamily:
    if role.type_code == 4:
        # b779 dp1: Okie / Tite / Eagle per coordinator.  Tite and Eagle pull the strong end inside the tackle, so a
        # three-down layout without a strong standing edge (the 3-2 dime's lone OLB is the weak edge) keeps the Okie's
        # strong 5-technique, or nobody would be on the line outside the strong tackle (lint DEF_NO_EDGE).
        if not any(role.kinds[s] == D.OLB for s in range(4, 7)):
            return D.ODD
        return D.THREE_DOWN.get(scheme.line3) or D.ODD
    if role.key == 'bear':
        return D.BEAR
    if role.key == 'mug':
        return D.MUG
    fam = D.FOUR_DOWN.get(scheme.line4) if scheme.line4 else None   # b779 dp1: Over / Under / Wide 9 / Tite / Wide
    return fam or (D.WIDE if scheme.family == 'odd' else D.OVER)


def family_name(role: Role) -> str:
    """b779 dp1: the role's display name with its front family (4-3 Over -> 4-3 Wide 9, 3-4 Okie -> 3-4 Tite)."""
    for old in (' Over', ' Wide', ' Okie'):
        if role.name.endswith(old) and role.family and role.family not in ('Bear', 'Mug', 'retail'):
            return role.name[:-len(old)] + ' ' + role.family
    return role.name


def role_positions(role: Role, scheme: D.Scheme, retail_xy) -> dict:
    fam = role_family(role, scheme)
    role.family = fam.name
    k = role.kinds
    if role.type_code == 4:
        moved = D.odd_front(k, base=role.key in ('base', 'base2'), family=fam)
    elif role.key in ('base', 'base2'):
        moved = D.base_43(fam, k)
    elif role.key == 'bear':
        moved = D.bear(fam, k)
    elif role.key == 'nickel':
        moved = D.nickel_even(fam, k)
    elif role.key == 'dime':
        moved = D.dime_even(fam, k)
    elif role.key == 'mug':
        moved = D.mug(k)
    else:
        moved = {}
    xy = list(retail_xy)
    for s, p in moved.items():
        xy[s] = (int(p[0]), int(p[1]))
    return xy


ROLE_SITUATION = {'base': 'base', 'base2': 'base', 'bear': 'bear', 'nickel': 'nickel', 'dime': 'dime',
                  'nickel_odd': 'odd_nickel', 'dime_odd': 'odd_dime', 'mug': 'mug'}


# ---------------------------------------------------------------------------------------------------------------
# Coverage targets (DESIGN mapping of sourced 2025 FTN coverage families onto the structure labels)
# ---------------------------------------------------------------------------------------------------------------
FAMILY_OF = {
    'Cover 0 Blitz': 'C0', 'Cover 0 Pressure': 'C0', 'Zero Zone': 'C0',
    'Cover 1': 'C1', 'Cover 1 Robber': 'C1', 'Cover 1 Hole': 'C1', 'Cover 1 Blitz': 'C1', 'Cover 1 Zone': 'C1',
    '2-Man Under': '2M', '2-Man Blitz': '2M',
    'Cover 2': 'C2', 'Cover 2 Hard': 'C2', 'Cover 2 Sim': 'C2', 'Cover 2 Fire': 'C2', 'Tampa 2': 'C2',
    'Cover 3 Sky': 'C3', 'Cover 3 Buzz': 'C3', 'Cover 3 Cloud': 'C3', 'Cover 3 Match': 'C3', 'Fire Zone 3': 'C3',
    'Sim Pressure 3': 'C3',
    'Cover 4 Quarters': 'C4', 'Cover 4 Match': 'C4', 'Quarters Pressure': 'C4',
    'Cover 6': 'C6', 'Cover 6 Pressure': 'C6',
}
BLITZ = {'Cover 0 Blitz', 'Cover 0 Pressure', 'Cover 1 Blitz', '2-Man Blitz', 'Cover 2 Fire', 'Fire Zone 3',
         'Quarters Pressure', 'Cover 6 Pressure', 'Zero Zone', 'Cover 1 Zone'}
SPLIT_IN = {
    'C0': {'Cover 0 Blitz': 1.0},
    'C1': {'Cover 1 Robber': .30, 'Cover 1': .15, 'Cover 1 Blitz': .55},
    '2M': {'2-Man Under': .8, '2-Man Blitz': .2},
    'C2': {'Cover 2': .45, 'Cover 2 Hard': .30, 'Cover 2 Sim': .15, 'Cover 2 Fire': .10},
    'C3': {'Cover 3 Sky': .28, 'Cover 3 Buzz': .22, 'Cover 3 Cloud': .18, 'Cover 3 Match': .07, 'Fire Zone 3': .15,
           'Sim Pressure 3': .10},
    'C4': {'Cover 4 Quarters': .75, 'Cover 4 Match': .25},
    'C6': {'Cover 6': 1.0},
}
ROLE_TILT = {   # multipliers on the FTN family shares, then the blitz share multiplier
    'base': ({'C0': .8, 'C1': 1.1, '2M': .5, 'C2': .9, 'C3': 1.3, 'C4': 1.0, 'C6': .8}, .85),
    'nickel': ({}, 1.0),
    'dime': ({'C0': 1.1, 'C1': .9, '2M': 1.8, 'C2': 1.3, 'C3': .6, 'C4': 1.3, 'C6': 1.3}, 1.1),
    'bear': ({'C0': 2.5, 'C1': 1.6, '2M': .4, 'C2': .5, 'C3': 1.0, 'C4': .4, 'C6': .1}, 1.9),
    'mug': ({'C0': 2.0, 'C1': 1.4, '2M': .6, 'C2': .9, 'C3': 1.2, 'C4': .5, 'C6': .5}, 2.0),
}


def coverage_targets(rates: dict, role_key: str, scheme: D.Scheme) -> dict[str, float]:
    counts = dict(rates['coverage_counts'])
    counts['COVER_6'] = counts.get('COVER_6', 0) + counts.pop('COVER_9', 0)
    counts.pop('COMBO', None)
    fam = {'C0': counts.get('COVER_0', 0), 'C1': counts.get('COVER_1', 0), '2M': counts.get('2_MAN', 0),
           'C2': counts.get('COVER_2', 0), 'C3': counts.get('COVER_3', 0), 'C4': counts.get('COVER_4', 0),
           'C6': counts.get('COVER_6', 0)}
    tilt, blitz_mult = ROLE_TILT.get({'base2': 'base', 'nickel_odd': 'nickel', 'dime_odd': 'dime'}.get(role_key, role_key),
                                     ({}, 1.0))
    fam = {k: v * tilt.get(k, 1.0) for k, v in fam.items()}
    total = sum(fam.values())
    out: dict[str, float] = {}
    for f, v in fam.items():
        for c, share in SPLIT_IN[f].items():
            out[c] = out.get(c, 0) + v / total * share
    # Package emphasis (P6): the coordinator's signature calls.
    for c in scheme.package:
        for k in list(out):
            if k == c or k.startswith(c):
                out[k] *= 1.35
    if 'Tampa 2' in scheme.package:
        out['Tampa 2'] = out.get('Cover 2', 0) * .5
    # Blitz share (5+ rushers) to the sourced rate, tilted by role.
    want = min(.75, rates['rates']['blitz'] / 100 * blitz_mult)
    cur = sum(v for k, v in out.items() if k in BLITZ)
    rest = sum(v for k, v in out.items() if k not in BLITZ)
    if cur > 0 and rest > 0:
        out = {k: (v * want / cur if k in BLITZ else v * (1 - want) / rest) for k, v in out.items()}
    s = sum(out.values())
    return {k: v / s for k, v in sorted(out.items(), key=lambda kv: -kv[1]) if v / s >= .004}


# ---------------------------------------------------------------------------------------------------------------
# Team plan
# ---------------------------------------------------------------------------------------------------------------
ROLE_PRIORITY = ('nickel', 'base', 'dime', 'mug', 'nickel_odd', 'dime_odd', 'base2', 'bear')
SPY_PIN = {'KC': (21,)}      # v0.5 QB-spy runtime intent: book KC, play 21, slot 5


@dataclass
class Slot:
    """One play record the pack rewrites."""
    index: int                      # play index (source book)
    component: str                  # 'front' | 'coverage'
    roles: set
    content: object = None          # FrontCall or Choice
    name: str = ''
    band: int = 2
    pressure: bool = False
    extra_links: set = field(default_factory=set)   # roles this record is newly linked into
    note: str = ''
    appended: bool = False
    designed: tuple = ()            # odd roles on which an edge covers by design (a zone blitz or sim pressure)


@dataclass
class Choice:
    concept: str
    script: L.Script | None = None   # retail script (chains + its own retail header)
    chains: list | None = None       # authored chains (when not a whole retail script)
    donor_index: int | None = None   # local donor record supplying header/signature
    spy_slots: tuple = ()
    note: str = ''
    base_flags: int | None = None
    designed: tuple = ()
    source: L.Script | None = None   # the retail script authored chains were derived from (odd variants)


def membership(book, body, roles: dict[str, Role]) -> dict[int, Slot]:
    slots: dict[int, Slot] = {}
    for key, role in roles.items():
        if role.fi is None:
            continue
        for p in book.plays_for_formation(role.fi):
            if p.family_id != 1 or (p.flags_or_id & 63) not in (role.type_code, 14):
                continue
            comp = lib.defense_component(lib.decoded_chains(body, p.index))
            if comp not in ('front', 'coverage'):
                continue
            s = slots.setdefault(p.index, Slot(p.index, comp, set()))
            s.roles.add(key)
    return slots


def home_role(roles: set) -> str:
    return next(r for r in ROLE_PRIORITY if r in roles)


def assign_fronts(slots: dict[int, Slot], roles: dict[str, Role], scheme: D.Scheme, team: str, pool: 'RecordPool'):
    """Fronts by sharing group; Bear/Dime/Mug get extra dedicated fronts (appended or spare records)."""
    groups: dict[frozenset, list[int]] = defaultdict(list)
    for s in slots.values():
        if s.component == 'front':
            groups[frozenset(s.roles)].append(s.index)
    plan = []
    for grp, idx in groups.items():
        idx.sort()
        types = {roles[r].type_code for r in grp}
        if types == {4}:
            calls = D.styled_odd_fronts(team)                          # b779 dp1: team front style
        elif grp == frozenset({'bear'}):
            calls = D.bear_fronts(full=True)
        else:
            primary = next(r for r in ROLE_PRIORITY if r in grp and r != 'bear')
            calls = D.styled_fronts(D.four_down_fronts(role_family_obj(roles[primary], scheme)), team)
        if len(idx) > len(calls):
            raise ValueError(f'{team}: front group {sorted(grp)} has {len(idx)} records for {len(calls)} calls')
        for i, call in zip(idx, calls):
            set_front(slots[i], call)
        plan.append((sorted(grp), [(i, slots[i].name) for i in idx]))
    # Dedicated fronts: Bear (when it shares the four-down group), Dime and Mug.
    four_group = next((g for g in groups if 'bear' in g and len(g) > 1), None)
    if four_group is not None:
        for call in D.shared_bear_fronts():
            i = pool.take('bear', 'front')
            if i is None:
                break
            set_front(slots[i], call)
    if 'dime' in roles and roles['dime'].type_code == 5:
        for call in D.dime_fronts():
            i = pool.take('dime', 'front')
            if i is None:
                break
            set_front(slots[i], call)
    if 'mug' in roles:
        for call in D.mug_fronts():
            i = pool.take('mug', 'front')
            if i is None:
                break
            set_front(slots[i], call)
    return plan


def set_front(slot: Slot, call: D.FrontCall) -> None:
    slot.component = 'front'
    slot.content = call
    slot.name = call.name
    slot.band = call.band


class RecordPool:
    """Where extra calls live: appended records while the book has play capacity, otherwise spare records that
    only one formation lists (a spare Bear-only record keeps its Bear link as well)."""

    def __init__(self, slots: dict[int, Slot], book, roles: dict[str, Role]):
        self.slots = slots
        self.roles = roles
        self.capacity = pk.PLAY_CAPACITY - len(book.plays)
        self.next_index = len(book.plays)
        only = lambda key: sorted(i for i, s in slots.items() if s.roles == {key} and s.component == 'coverage')
        self.spare = {'bear': only('bear'), 'dime': only('dime')}
        self.keep = {'bear': 10, 'dime': 3}
        self.appended: list[int] = []

    def can_append(self) -> bool:
        return self.capacity > 0

    def take(self, target: str, component: str) -> int | None:
        if target == 'bear':
            return self._spare('bear')
        if self.capacity > 0:
            i = self.next_index
            self.next_index += 1
            self.capacity -= 1
            self.slots[i] = Slot(i, component, {target}, extra_links={target})
            self.slots[i].appended = True
            self.appended.append(i)
            return i
        if target == 'dime':
            return self._spare('dime', link='dime')
        if target == 'mug' and component == 'coverage':
            return self._spare('bear', link='mug')
        return None

    def _spare(self, key: str, link: str | None = None) -> int | None:
        if len(self.spare[key]) <= self.keep[key]:
            return None
        i = self.spare[key].pop(0)
        if link and link != key:
            self.slots[i].roles.add(link)
            self.slots[i].extra_links.add(link)
        return i


def add_relief_records(slots: dict[int, Slot], roles: dict[str, Role], book, pool: RecordPool) -> dict:
    """b776 de2.  One play record is listed on every formation menu that lists it, so a record shared by two odd
    formations that disagree about which slots are the edge rushers cannot make both formations' edges rush (the 3-4
    base's strong edge is slot 6, the nickel's is slot 5, and slot 6 there is the nickel back).  Those records are
    throttled to band 3; a menu that is mostly such records (New England's whole book) is given exclusive calls so its
    edges can rush on the calls the CPU actually makes: appended records while the book has play capacity and the
    formation's menu table has room.  {role key: records added}."""
    odd = {k: r for k, r in roles.items() if r.type_code == 4 and r.fi is not None}
    if len(odd) < 2 or pool.capacity <= 0:
        return {}
    edges = {k: L.edge_slots(r.kinds, 'odd:') for k, r in odd.items()}
    shared, exclusive = Counter(), Counter()
    for sl in slots.values():
        if sl.component != 'coverage' or not sl.roles or not all(r in odd for r in sl.roles):
            continue
        conflict = len({edges[r] for r in sl.roles}) > 1
        for r in sl.roles:
            (shared if conflict else exclusive)[r] += 1
    need = {r: math.ceil(RELIEF_RATIO * shared[r]) - exclusive[r] for r in odd if shared[r]}
    room = {r: pk.FORMATION_PLAY_LINKS - len(book.formations[odd[r].fi].play_links) for r in need}
    want = {r: max(0, min(need[r], room[r])) for r in need}
    added: dict[str, int] = {}
    while pool.capacity > 0 and any(want.values()):
        for r in sorted(want, key=lambda r: (-want[r], r)):
            if want[r] <= 0 or pool.capacity <= 0:
                continue
            i = pool.take(r, 'coverage')
            if i is None:
                want[r] = 0
                continue
            want[r] -= 1
            added[r] = added.get(r, 0) + 1
    return added


# Exclusive records a role wants per conflict record: with conflict records at band 3 (a weight of .125 against ~1.9 for
# a free record) this keeps the conflict records at or under about 15 percent of the menu's calls.
RELIEF_RATIO = 0.37


def role_family_obj(role: Role, scheme: D.Scheme) -> D.LineFamily:
    return role_family(role, scheme)


def allocate_counts(targets: dict[str, float], n: int) -> dict[str, int]:
    """Plays per concept for one formation menu: every concept worth >= 2.5% gets one, the rest by largest remainder."""
    keep = {c: v for c, v in targets.items() if v >= .025}
    if len(keep) > n:
        keep = dict(sorted(keep.items(), key=lambda kv: -kv[1])[:n])
    counts = {c: 1 for c in keep}
    left = n - len(counts)
    if left > 0:
        tot = sum(keep.values())
        raw = {c: v / tot * left for c, v in keep.items()}
        add = {c: int(math.floor(x)) for c, x in raw.items()}
        rem = left - sum(add.values())
        for c, _ in sorted(raw.items(), key=lambda kv: -(kv[1] - math.floor(kv[1])))[:rem]:
            add[c] += 1
        for c, k in add.items():
            counts[c] += k
    return counts


def assign_concepts(slots: dict[int, Slot], targets: dict[str, dict[str, float]]) -> dict[str, dict[str, int]]:
    cov = [s for s in slots.values() if s.component == 'coverage' and s.content is None]
    need = {}
    for role, tgt in targets.items():
        n = sum(1 for s in cov if role in s.roles)
        need[role] = allocate_counts(tgt, n) if n else {}
    # Most-shared records first: a shared record must serve every menu that lists it.
    for s in sorted(cov, key=lambda s: (-len(s.roles), s.index)):
        best, score = None, -1e9
        for c in set().union(*(set(targets[r]) for r in s.roles if r in targets)):
            sc = sum(need[r].get(c, 0) * 10 + targets[r].get(c, 0) for r in s.roles if r in targets)
            if any(c not in targets.get(r, {}) for r in s.roles):
                sc -= 50
            if sc > score:
                best, score = c, sc
        s.content = Choice(best)
        for r in s.roles:
            if r in need and need[r].get(best, 0) > 0:
                need[r][best] -= 1
    return need


class Library:
    """League library of retail scripts by formation layout and structure label."""

    def __init__(self, scripts: list[L.Script]):
        self.by_layout: dict[tuple, dict[str, list[L.Script]]] = defaultdict(lambda: defaultdict(list))
        self.own: dict[str, list[L.Script]] = defaultdict(list)
        self.odd_sources: dict[str, L.Script] = {}      # unique retail three-down scripts (b776 de2: the Okie variants)
        for sc in scripts:
            if sc.type_code == 4 and sc.formation not in ('Prevent', 'Goalline'):
                self.odd_sources.setdefault(sc.key, sc)
        self.popularity: Counter = Counter()
        books_with = defaultdict(set)
        for sc in scripts:
            books_with[sc.key].add(sc.book)
            self.own[sc.book].append(sc)
        self.popularity.update({k: len(v) for k, v in books_with.items()})
        # One entry per (layout, chainset) per book, so a team's own copy can be preferred.
        seen = set()
        for sc in scripts:
            key = (sc.formation, sc.codes)
            if (key, sc.key, sc.book) in seen:
                continue
            seen.add((key, sc.key, sc.book))
            self.by_layout[key][sc.struct.label].append(sc)

    def candidates(self, formation: str, codes: tuple, label: str) -> list[L.Script]:
        return list(self.by_layout.get((formation, codes), {}).get(label, []))

    def any_layout(self, codes: tuple, label: str) -> list[L.Script]:
        out = []
        for (fname, c), labels in self.by_layout.items():
            if c == codes:
                out.extend(labels.get(label, []))
        return out

    def same_type(self, type_code: int, label: str) -> list[L.Script]:
        out = []
        for (fname, c), labels in self.by_layout.items():
            for sc in labels.get(label, []):
                if sc.type_code == type_code:
                    out.append(sc)
        return out


PRESET_FOR = {
    'Cover 6': ('lib', 'Cover 6 Split Field'), 'Cover 4 Quarters': ('lib', 'Cover 4 Quarters (spot)'),
    'Tampa 2': ('lib', 'Tampa 2 Drop EXPERIMENTAL'), 'Cover 3 Match': ('match', 'Cover 3 Rip exchange EXPERIMENTAL'),
    'Cover 4 Match': ('match', 'Quarters exchange EXPERIMENTAL'), 'Cover 1 Robber': ('match', 'Cover 1 Robber EXPERIMENTAL'),
    'Cover 2': ('lib', 'Cover 2 Soft'), 'Cover 2 Hard': ('lib', 'Cover 2 Hard'), 'Cover 1': ('lib', 'Cover 1'),
    '2-Man Under': ('lib', 'Cover 2 Man'), 'Cover 0 Blitz': ('lib', 'Cover 0'),
    'Fire Zone 3': ('lib', 'Fire 3 Replacement (5 rush)'), 'Sim Pressure 3': ('lib', 'Replacement 3 (4 rush)'),
    'Cover 3 Sky': ('lib', 'Cover 3'), 'Cover 3 Buzz': ('lib', 'Cover 3'), 'Cover 3 Cloud': ('lib', 'Cover 3'),
}


def preset_choice(concept: str, role: Role, book, body):
    kind_name = PRESET_FOR.get(concept)
    if kind_name is None:
        return None
    from mod_editor.core import nfl2k5_match_coverage as match
    kind, preset = kind_name
    try:
        d = (match.make_match_design if kind == 'match' else lib.make_defense_design)(book, body, role.fi, preset)
    except Exception:
        return None
    chains = [[(n[0], list(n[1])) for n in c] if c else c for c in d.chains]
    return Choice(concept, chains=chains, base_flags=book.plays[d.donor_play_index].flags_or_id,
                  note=f'authored preset {preset} on {role.source_name}')


FALLBACK_LABELS = {
    'Cover 1': ('Cover 1 Robber', 'Cover 1 Hole'), 'Cover 1 Robber': ('Cover 1', 'Cover 1 Hole'),
    'Cover 1 Hole': ('Cover 1 Robber', 'Cover 1'),
    'Cover 3 Match': ('Cover 3 Buzz', 'Cover 3 Cloud'), 'Cover 4 Match': ('Cover 4 Quarters', 'Cover 6'),
    'Cover 2 Hard': ('Cover 2',), 'Cover 2': ('Cover 2 Hard',), 'Cover 2 Sim': ('Sim Pressure 3', 'Cover 2'),
    'Sim Pressure 3': ('Cover 2 Sim', 'Fire Zone 3'), 'Cover 2 Fire': ('Fire Zone 3', 'Cover 1 Blitz'),
    'Cover 6': ('Cover 4 Quarters',), 'Cover 4 Quarters': ('Cover 6', 'Cover 3 Cloud'),
    'Cover 3 Sky': ('Cover 3 Cloud', 'Cover 3 Buzz'), 'Cover 3 Buzz': ('Cover 3 Sky', 'Cover 3 Cloud'),
    'Cover 3 Cloud': ('Cover 3 Sky', 'Cover 3 Buzz'), '2-Man Blitz': ('2-Man Under', 'Cover 1 Blitz'),
    '2-Man Under': ('2-Man Blitz', 'Cover 1'), 'Cover 0 Blitz': ('Cover 0 Pressure', 'Cover 1 Blitz'),
    'Fire Zone 3': ('Cover 2 Fire', 'Sim Pressure 3'), 'Cover 1 Blitz': ('Cover 0 Blitz', '2-Man Blitz'),
    'Tampa 2': ('Cover 2',), 'Quarters Pressure': ('Fire Zone 3',), 'Cover 6 Pressure': ('Quarters Pressure',),
}


def front_slots_of(role: Role) -> set[int]:
    return {1, 2, 3} if role.type_code == 4 else {0, 1, 2, 3}


def valid_in_roles(script: L.Script, roles_in: set, roles: dict[str, Role]) -> bool:
    fam = FAMILY_OF.get(script.struct.label)
    for r in roles_in:
        role = roles[r]
        if role.type_code != script.type_code:
            return False
        st = L.structure(script.chains, role.kinds, front_slots_of(role), ('odd:' if role.type_code == 4 else 'even:') + role.source_name)
        if FAMILY_OF.get(st.label) != fam:
            return False
        if (st.n_rush >= 5) != (script.struct.n_rush >= 5):
            return False
    return True


class OddState:
    """Bookkeeping for the odd-front picks: DESIGNED calls (an edge covers while a back blitzes) per role against each
    menu's budget, and one variant per retail script per book."""

    def __init__(self, slots: dict[int, Slot], roles: dict[str, Role]):
        count: Counter = Counter()
        for sl in slots.values():
            if sl.component == 'coverage':
                for r in sl.roles:
                    count[r] += 1
        # A zone blitz on an exclusive record (an edge covers, a back blitzes) is a rare call: at most
        # okie.DESIGNED_SHARE of a menu's records, each at band 2 or 3 (never the heavily called band 1).
        self.budget = {r: max(1, round(okie.DESIGNED_SHARE * n)) for r, n in count.items()}
        self.designed: Counter = Counter()
        self.sources: set[str] = set()
        self.cache: dict = {}
        self.deferred: list = []


def spread(team: str, key: str) -> int:
    """b779 dp1: a per-team order over equally valid retail scripts.  The v2 picker took the most POPULAR retail script
    first, so every club drew the same few scripts for each concept (one reason every book felt generic); hashing the
    team with the script spreads the clubs over the whole library while every pick still passes the same checks."""
    return int(hashlib.sha1(f'{team}|{key}'.encode()).hexdigest()[:8], 16)


def _role_cost(r: str) -> float:
    return ROLE_WEIGHT.get(r, .3)


def _rank_variant(v: okie.Variant, designed_roles, blitz: bool, home: Role, team: str, library: Library, slot_index: int):
    # What a DESIGNED verdict costs: the edge covers on those formations, weighted by how much each formation is called.
    cost = sum(_role_cost(r) for r in designed_roles)
    sc = v.source
    return (0 if (blitz and designed_roles) else 1 if (not designed_roles) else 2,   # blitz calls: DESIGNED first
            cost,
            0 if sc.formation == home.source_name and sc.codes == home.codes else 1,
            0 if (sc.book == team and sc.play_index == slot_index) else 1 if sc.book == team else 2,
            len(v.converted), spread(team, sc.key), sc.book, sc.play_index, v.key)


def odd_variants_for(s: Slot, roles: dict[str, Role], library: Library, state: OddState, extra_sources=()):
    """(variant, per-role verdicts) for every variant of every retail odd script on the formations that list ``s``."""
    rin = [roles[r] for r in sorted(s.roles)]
    sig = tuple((r.key, r.source_name, tuple(r.kinds)) for r in rin)
    for sc in [*library.odd_sources.values(), *extra_sources]:
        for v in okie.variants(sc):
            hit = state.cache.get((v.key, sig))
            if hit is None:
                hit = state.cache[(v.key, sig)] = okie.judge(v.chains, rin, front_slots_of)
            yield v, hit


def pick_odd(s: Slot, ch: Choice, home: Role, roles: dict[str, Role], library: Library, team: str, book, body,
             used: set, state: OddState, *, conflict: bool = False, any_family: bool = False) -> bool:
    """Fill one odd-formation coverage record.  The record is listed on every formation menu that lists it, so its
    chains are judged on each: BASE (no edge covers) everywhere is the goal.  Pass 1 (conflict=False) accepts only a
    variant that is BASE on every formation with the same blitz-or-not shape on all of them, plus a budgeted zone blitz
    on an exclusive record.  Pass 2 (conflict=True) takes what the sharing leaves: the cheapest variant of the same
    coverage family by edge covers and forced blitzes, throttled to band 3.  Returns False when the record has to wait
    for pass 2 (or has no candidate at all)."""
    shared = len(s.roles) > 1
    labels = [ch.concept, *FALLBACK_LABELS.get(ch.concept, ())]
    families = {FAMILY_OF.get(lab) for lab in labels}
    blitz_concept = ch.concept in BLITZ
    for lab in (labels if not conflict else [None]):
        blitz = (lab in BLITZ) if lab else blitz_concept
        extras = []

        def collect(extra_sources=()):
            out = []
            for v, hit in odd_variants_for(s, roles, library, state, extra_sources):
                if v.key in used or (v.source.key in state.sources and not any(v.source is e for e in extra_sources)):
                    continue
                if hit is None:
                    continue
                vs = hit['verdicts']
                if lab is not None:
                    if vs[home.key][1].label != lab:
                        continue
                elif not any_family and FAMILY_OF.get(vs[home.key][1].label) not in families:
                    continue
                out.append((v, hit))
            return out

        cands = collect()
        if not cands:
            presets = [lab] if lab else labels
            for pl in presets:
                pre = preset_choice(pl, home, book, body)
                if pre is None:
                    continue
                chains = pre.chains
                st = L.structure(chains, home.kinds, front_slots_of(home), okie.role_layout(home))
                extras = [L.Script(team, -1, pre.note, pre.base_flags or 0x00900445, home.source_name, home.codes, 4,
                                   chains, st, L.chains_key(chains))]
                cands = [(v, h) for v, h in collect(extras) if v.source is extras[0]]
                if cands:
                    break
        if not cands:
            continue
        keep = []
        for v, hit in cands:
            verdicts = hit['verdicts']
            designed_roles = tuple(r for r, (vd, _) in verdicts.items() if vd == 'designed')
            bad_roles = tuple(r for r, (vd, _) in verdicts.items() if vd == 'bad')
            if not conflict:
                if bad_roles or (designed_roles and shared):
                    continue
                if designed_roles and (not blitz or any(state.designed[r] >= state.budget[r] for r in designed_roles)):
                    continue
                if not designed_roles and len({st.n_rush >= 5 for _, st in verdicts.values()}) > 1:
                    continue     # a role would see a blitz where the others see a four-man rush: wait for pass 2
            keep.append((v, hit, designed_roles, bad_roles))
        if not keep:
            continue
        if conflict:
            def cost(item):
                v, hit, d, bad = item
                total = 0.0
                exact = False
                for r, (vd, st) in hit['verdicts'].items():
                    covers = len(st.edge_drops)
                    total += _role_cost(r) * (4.0 * (covers if vd == 'bad' else .35 * covers)
                                              + (1.0 if st.n_rush >= 5 and not blitz_concept else 0.0))
                    exact = exact or st.label in labels
                return (total, 0 if exact else 1, len(v.converted), spread(team, v.source.key),
                        v.source.book, v.source.play_index, v.key)
            v, hit, designed, bad = min(keep, key=cost)
            throttled = tuple(sorted(set(designed) | set(bad) |
                                     {r for r, (_, st) in hit['verdicts'].items() if st.n_rush >= 5 and not blitz_concept}))
            lab = hit['verdicts'][home.key][1].label
        else:
            v, hit, designed, bad = min(keep, key=lambda it: _rank_variant(it[0], it[2], blitz, home, team, library, s.index))
            throttled = designed
        used.add(v.key)
        if not any(v.source is e for e in extras):
            state.sources.add(v.source.key)
        if not conflict:
            for r in designed:
                state.designed[r] += 1
        if lab != ch.concept:
            ch.note = f'fallback {ch.concept} -> {lab}'
        s.content = Choice(lab, chains=v.chains, base_flags=v.flags, designed=throttled, source=v.source,
                           note=(ch.note + '; ' if ch.note else '') +
                           f'odd variant of {v.source.book} {v.source.name}, edges rush {sorted(v.pattern)}'
                           + (f', zone blitz on {sorted(designed)}' if designed else '')
                           + (f', edge covers on {sorted(bad)} (shared record)' if bad else ''))
        s.designed = throttled
        return True
    return False


def pick_scripts(slots, roles, library: Library, team: str, book, body, targets_of=None):
    targets_of = targets_of or {}
    used: set[str] = set()
    # Own-book scripts at their own record first (zero node cost, no relocation).
    own_by_index = {}
    for sc in library.own.get(team, []):
        own_by_index.setdefault(sc.play_index, sc)
    order = sorted((s for s in slots.values() if s.component == 'coverage' and isinstance(s.content, Choice)),
                   key=lambda s: (-len(s.roles), s.index))
    misses = []
    odd_state = OddState(slots, roles)
    for s in order:
        ch: Choice = s.content
        if ch.note.startswith('mug:'):
            continue
        home = roles[home_role(s.roles)]
        if home.type_code == 4 and all(roles[r].type_code == 4 for r in s.roles):
            if not pick_odd(s, ch, home, roles, library, team, book, body, used, odd_state):
                odd_state.deferred.append(s)
            continue
        labels = [ch.concept, *FALLBACK_LABELS.get(ch.concept, ())]
        pick = None
        authored = None
        for lab in labels:
            home_layout = [c for c in library.candidates(home.source_name, home.codes, lab)]
            other = [c for c in library.same_type(home.type_code, lab) if c not in home_layout]
            for tier, pool in enumerate((home_layout, other)):
                cands = [c for c in pool if c.key not in used and valid_in_roles(c, s.roles, roles)]
                if not cands:
                    continue
                def rank(c):
                    return (0 if (c.book == team and c.play_index == s.index) else 1 if c.book == team else 2,
                            spread(team, c.key), c.book, c.play_index)
                pick = min(cands, key=rank)
                break
            if pick is None and ('preset', lab) not in used:
                cand = preset_choice(lab, home, book, body)
                if cand is not None:
                    st = L.structure(cand.chains, home.kinds, front_slots_of(home),
                                     ('odd:' if home.type_code == 4 else 'even:') + home.source_name)
                    if FAMILY_OF.get(st.label) == FAMILY_OF.get(lab):
                        authored = cand
            if pick is not None or authored is not None:
                if lab != ch.concept:
                    ch.note = f'fallback {ch.concept} -> {lab}'
                    ch.concept = lab
                break
        if authored is not None:
            used.add(('preset', ch.concept))
            authored.note = (ch.note + '; ' if ch.note else '') + authored.note
            s.content = authored
            continue
        if pick is None:
            # Last resort: the most wanted concept of these menus that still has an unused, valid retail script.
            wanted = Counter()
            for r in s.roles:
                for c, v in targets_of.get(r, {}).items():
                    wanted[c] += v
            for c, _ in wanted.most_common():
                cands = [x for x in library.candidates(home.source_name, home.codes, c) + library.same_type(home.type_code, c)
                         if x.key not in used and valid_in_roles(x, s.roles, roles)]
                if cands:
                    pick = min(cands, key=lambda x: (x.book != team, spread(team, x.key), x.book, x.play_index))
                    ch.note = f'fallback {ch.concept} -> {c} (last resort)'
                    ch.concept = c
                    break
        if pick is None:
            misses.append((s.index, ch.concept, sorted(s.roles)))
            continue
        used.add(pick.key)
        ch.script = pick
    # Pass 2 (b776 de2): odd records whose formations disagree about which slots are the edges.
    for s in odd_state.deferred:
        ch = s.content
        home = roles[home_role(s.roles)]
        if not (pick_odd(s, ch, home, roles, library, team, book, body, used, odd_state, conflict=True)
                or pick_odd(s, ch, home, roles, library, team, book, body, used, odd_state, conflict=True, any_family=True)):
            misses.append((s.index, ch.concept, sorted(s.roles)))
    return misses


# ---------------------------------------------------------------------------------------------------------------
# Names (DESIGN): concept + who brings the pressure / which way the safeties rotate.  Unique per book.
# ---------------------------------------------------------------------------------------------------------------
def who(kinds, slot, x_cm) -> str:
    k = kinds[slot]
    if k == D.CB:
        return 'Nickel' if slot == 6 else ('Dime' if slot == 4 else 'Corner')
    if k in (D.FS, D.SS):
        return 'Safety'
    if k == D.MLB:
        return 'Mike'
    if k == D.OLB:
        return 'Will' if x_cm > 0 else 'Sam'
    if k in (D.DE, D.DT):
        return 'Line'
    return '?'


def _press(chains, kinds) -> str:
    """Corner technique from the corners' native man alignment (0x1B a=2 depth): Press at 1 yd or less."""
    depths = []
    for s in range(11):
        if kinds[s] == D.CB and chains[s] and chains[s][0][0] == 0x1B and chains[s][0][1][0] == 2:
            depths.append(chains[s][0][1][3])
    if not depths:
        return ''
    return 'Press' if max(depths) <= YD_ + 1 else 'Off'


def _bail(chains, kinds) -> str:
    """Zone corners' pre-snap depth from their native 0x1B offset: Press (1 yd or less) or Bail (5 yd or more)."""
    if not chains:
        return ''
    ys = [chains[s][0][1][3] for s in range(11) if kinds[s] == D.CB and chains[s] and chains[s][0][0] == 0x1B
          and chains[s][0][1][0] == 0]
    if not ys:
        return ''
    y = max(ys)
    return 'Bail' if y >= 5 * YD_ - 1 else ('Press' if y <= YD_ + 1 else '')


def name_options(label: str, st: L.Structure, kinds, xy, chains) -> list[str]:
    """Most specific first; the namer takes the first one not used yet in this book."""
    extra = [s for s in st.rushers if (s >= 4 or (s == 0 and kinds[0] in (D.MLB, D.OLB))) and s not in st.edges]
    blitzers = [who(kinds, s, xy[s][0]) for s in extra]
    t = set(st.tags)
    press = _press(chains, kinds) if chains else ''
    if label in ('Cover 0 Blitz', 'Cover 0 Pressure', 'Zero Zone'):
        lb = sum(b in ('Mike', 'Will', 'Sam') for b in blitzers)
        tag = 'Double A' if lb >= 2 else ('Safety' if 'Safety' in blitzers else
                                         'Nickel' if 'Nickel' in blitzers else (blitzers[0] if blitzers else 'All'))
        return [f'Cover 0 {tag} Blitz', f'Cover 0 {tag} {press}'.strip(), 'Zero Blitz', 'Cover 0 Max']
    if label == 'Cover 1 Blitz':
        tag = blitzers[0] if len(set(blitzers)) == 1 and blitzers else ('Double' if len(blitzers) >= 2 else 'Line')
        return [f'Cover 1 {tag} Fire', f'Cover 1 {tag} Blitz', f'Cover 1 {tag} {press} Fire'.replace('  ', ' ')]
    if label in ('Cover 1', 'Cover 1 Robber', 'Cover 1 Hole'):
        robber = [u for u in st.under if abs(u[1]) <= 7 * YD_ and 5 * YD_ <= u[2] < L.DEEP_CM]
        rk = kinds[robber[0][0]] if robber else None
        if 'mike-hole' in t:    # everybody in man and the Mike in the hole: the slot man's distance names it, as before
            base, press = 'Cover 1 Man', _press([c if s < 9 else None for s, c in enumerate(chains)], kinds) if chains else ''
            return [f'{base} {press}'.strip(), base, f'{base} Lurk', 'Cover 1 Hole']
        base = 'Cover 1 Robber' if rk in (D.FS, D.SS) else ('Cover 1 Rat' if robber else 'Cover 1 Man')
        return [f'{base} {press}'.strip(), base, f'{base} Lurk', 'Cover 1 Hole']
    if label in ('2-Man Under', '2-Man Blitz'):
        if label == '2-Man Blitz':
            tag = blitzers[0] if blitzers else 'Line'
            return [f'2-Man {tag} Blitz', '2-Man Pressure']
        return [f'2-Man {press}'.strip(), '2-Man Under', '2-Man Trail']
    if label in ('Cover 2', 'Cover 2 Hard', 'Tampa 2', 'Cover 2 Sim', 'Cover 2 Fire'):
        if label == 'Tampa 2':
            return ['Tampa 2', 'Tampa 2 Sink']
        if label == 'Cover 2 Fire':
            tag = blitzers[0] if len(set(blitzers)) == 1 and blitzers else 'Double'
            return [f'Cover 2 {tag} Fire', f'2 Fire {tag}']
        if label == 'Cover 2 Sim':
            tag = blitzers[0] if blitzers else 'Line'
            return [f'Sim 2-Deep {tag}', f'Cover 2 Sim {tag}']
        if 'match' in t:
            return ['Cover 2 Match', '2 Read Match']
        return (['Cover 2 Hard', 'Cover 2 Cloud'] if 'hard' in t else ['Cover 2 Zone', 'Cover 2 Soft', 'Cover 2 Sink'])
    if label.startswith('Cover 3') or label in ('Fire Zone 3', 'Sim Pressure 3'):
        flats = [u for u in st.under if abs(u[1]) >= 9 * YD_]
        side = 'Strong' if any(u[1] < 0 and kinds[u[0]] in (D.FS, D.SS) for u in flats) else 'Weak'
        if label == 'Fire Zone 3':
            tag = blitzers[0] if len(set(blitzers)) == 1 and blitzers else 'Double'
            return [f'Fire Zone 3 {tag}', f'Fire 3 {tag} {side}', f'Fire Zone {tag} Seam']
        if label == 'Sim Pressure 3':
            tag = blitzers[0] if blitzers else 'Line'
            return [f'Sim Pressure {tag}', f'Creeper {tag}', f'Sim 3 {tag} {side}']
        if label == 'Cover 3 Match' or 'match' in t:
            return ['Cover 3 Match', 'Cover 3 Rip', 'Cover 3 Liz']
        if label == 'Cover 3 Cloud':
            side = 'Strong' if any(u[1] < 0 and kinds[u[0]] == D.CB for u in flats) else 'Weak'
        bail = _bail(chains, kinds)
        return [f'{label} {side}', f'{label} {side} {bail}'.strip(), label, f'{label} {bail}'.strip()]
    if label in ('Cover 4 Quarters', 'Cover 4 Match', 'Quarters Pressure'):
        if label == 'Quarters Pressure':
            return ['Quarters Pressure', 'Cover 4 Fire']
        if 'match' in t or label == 'Cover 4 Match':
            return ['Quarters Match', 'Cover 4 Palms']
        if st.n_rush <= 3:
            return ['Quarters Drop 8', 'Cover 4 Drop']
        return ['Cover 4 Quarters', 'Cover 4 Spot', 'Quarters']
    if label in ('Cover 6', 'Cover 6 Pressure'):
        half = [d for d in st.deep if d[3] == 11]
        flip = bool(half) and half[0][1] < 0
        if label == 'Cover 6 Pressure':
            return ['Cover 6 Pressure']
        return ['Cover 6 Flip', 'Cover 6 Split'] if flip else ['Cover 6 Split', 'Cover 6 Flip']
    return [label]


# b779 dp1: the book's string pool ends at the coach-profile tag (body 0x13000): ``(0x13000 - 0x10840) / 2`` UTF-16
# units.  The offense fills most of it (pb7: TEN 5066 of 5088), so a defense whose names grow past it makes the Build's
# coach profile refuse the book ("Declared PLAY strings overlap coach profile storage").  run_team compiles with the
# full names first and retries with shorter ones (NAME_MODE 1: the shortest unused option; 2: also at most 20
# characters; 3: also the formations' pre-b779 names) until the pool fits.
NAME_MODE = 0
NAME_POOL_UNITS = (0x13000 - 0x10840) // 2


def pool_units(resource: bytes) -> int:
    import struct
    return struct.unpack_from('<I', resource, ip.RESOURCE_HEADER_SIZE + 0x1083C)[0]


def play_name(label: str, st: L.Structure, kinds, xy, chains=None, used=None) -> str:
    opts = name_options(label, st, kinds, xy, chains)
    if NAME_MODE:
        opts = sorted(opts, key=len)
    used = used if used is not None else set()
    for o in opts:
        if o not in used:
            return o
    return opts[0]


YD_ = 91.44


def unique(name: str, used: set) -> str:
    base = name[:20 if NAME_MODE >= 2 else 36].rstrip()
    n, out = 2, base
    while out in used:
        out = f'{base} {n}'
        n += 1
    used.add(out)
    return out


# ---------------------------------------------------------------------------------------------------------------
# Chains
# ---------------------------------------------------------------------------------------------------------------
PLACEHOLDER = [(0x01, [1, 3, 0, 0, 0, 0]), (0x01, [0, 0, 0, .1, 0, 0])]
CLASS_BITS = 0x0C914000 | 0x10000 | 0x80000 | 0x100000 | 0x800000


def front_chains(call: D.FrontCall, role: Role) -> list:
    if role.type_code == 4:
        mapping = {'WE': 1, 'SE': 2, 'N': 3}
    else:
        mapping = {'WE': 0, 'SE': 1, 'WT': 2, 'ST': 3}
    chains = [None] * 11
    for r, (mode, lane, delay) in call.lanes.items():
        chains[mapping[r]] = [(NEUTRAL_START[0], list(NEUTRAL_START[1])), (0x0B, [mode, max(0, min(16, lane)), delay])]
    return chains


def local_donor(book, body, type_code: int, component: str, want_flags: int, exclude=()) -> int:
    """A record of this book whose header matches the wanted class (outside the CPU band), same type code."""
    best, score = None, None
    for p in book.plays:
        if p.family_id != 1 or (p.flags_or_id & 63) != type_code or p.index in exclude:
            continue
        chains = lib.decoded_chains(body, p.index)
        if lib.defense_component(chains) != component:
            continue
        f = p.flags_or_id
        sc = (bin((f ^ want_flags) & ~0xE00 & 0xFFFFFFC0).count('1'), p.index)
        if score is None or sc < score:
            best, score = p.index, sc
    if best is None:
        raise ValueError(f'No local {component} donor of type {type_code}')
    return best


# b778 of1: a Defense Start (0x1B) in mode 0 moves its defender by (x, y) from HIS FORMATION SPOT before the snap, and
# a retail script's y was authored against the spot of the formation it came from.  pick_scripts also borrows scripts
# from other layouts of the same type, so a walk-up can be longer than the new spot is deep: v0.6.1's Bear 46 corner
# blitzes took the 4-3 crash corner's 3 yd step (365 cm spot) from the 1.7 yd Bear press spot and stood the corner
# 1.3 yd offside (CPU PIT #5 flagged before the snap, Noah's 10/21 stream).  Such a walk-up is shortened so the
# defender stops where the retail script put him in its own formation (never behind his new spot, never past the
# line); a script without a known source stops at MIN_WALKUP_CM.  A defender whose walk-up is cancelled outright stays
# on his spot (the script's sideways step goes too: the Bear 46 box safety would otherwise end 1.3 yd from the Mike).
# Walk-ups that stay onside are not touched.
MIN_WALKUP_CM = 61.0    # retail's shallowest spot-relative walk-up of a standing defender (Bear Double Crash 1 corners)


def onside_presnap(chains, target_spots: dict, source_spots=()) -> tuple[list, list]:
    """``chains`` with every spot-relative walk-up that would cross the line shortened (see above).

    ``target_spots``: slot -> formation depths (cm) of every formation the record is listed on; ``source_spots``: the
    retail script's own formation depths per slot (``L.Script.spots``), empty when unknown.  Returns the chains and a
    list of (slot, old y, new y, new shallowest pre-snap depth) for the slots it changed."""
    out, changed = list(chains), []
    for s, chain in enumerate(chains):
        off = dlint.presnap_offset(chain)
        depths = list(target_spots.get(s, ()))
        if off is None or not depths:
            continue
        spot = min(float(z) for z in depths)
        if spot + off[1] >= 0:
            continue
        want = (float(source_spots[s]) + off[1]) if source_spots else MIN_WALKUP_CM
        final = max(0.0, min(spot, want))
        y = math.ceil((final - spot) / codec.FT_CM - 1e-6) * codec.FT_CM
        x = chain[0][1][2] if y else 0.0
        first = (chain[0][0], [*chain[0][1][:2], x, y, *chain[0][1][4:]])
        out[s] = [first] + [(n[0], list(n[1])) for n in chain[1:]]
        changed.append((s, off[1], y, spot + y))
    return out, changed


def frozen(chains) -> tuple:
    return tuple(None if c is None else tuple((int(n[0]), tuple(float(v) for v in n[1])) for n in c) for c in chains)


def diff_against(chains, donor_chains) -> list:
    """Author only the slots whose chain differs from the donor's; placeholders where the donor is active but the
    script is not."""
    out = []
    d_active = lib.defense_active(donor_chains)
    s_active = lib.defense_active(chains)
    for s in range(11):
        mine = chains[s]
        if s not in s_active:
            out.append(None if s not in d_active else [list(n) for n in PLACEHOLDER])
            continue
        if frozen([mine]) == frozen([donor_chains[s]]):
            out.append(None)
        else:
            out.append([(n[0], list(n[1])) for n in mine])
    return out


def mug_variant(base_chains, kinds, role_kind: str, book, body, fi) -> list:
    """Mug pressure from a retail nickel script: the two mugged backers keep a neutral start (they stay in the A gaps
    until the snap) and either rush their A gap or drop to the hook."""
    chains = [[(n[0], list(n[1])) for n in c] if c else c for c in base_chains]
    lbs = [s for s in range(4, 7) if kinds[s] in (D.MLB, D.OLB)][:2]
    weak, strong = lbs[0], lbs[1]

    def rush(slot, lane):
        _, ch = lib.defense_slot_donor(book, body, fi, slot, 0x0B)
        ch = [(n[0], list(n[1])) for n in ch]
        ch[0] = (NEUTRAL_START[0], list(NEUTRAL_START[1]))
        ch[1][1][:3] = [2, lane, 0]
        return ch

    def hook(slot, x):
        _, ch = lib.defense_slot_donor(book, body, fi, slot, 0x0D)
        ch = [(n[0], list(n[1])) for n in ch]
        ch[0] = (NEUTRAL_START[0], list(NEUTRAL_START[1]))
        ch[1][1][:2] = [x * YD_, 8 * YD_]
        ch[1][1][4:] = [4, 0, 0]
        return ch

    if role_kind == 'zero':
        # Cover 0: the backers' man assignments go to the two safeties, the backers rush the A gaps.
        safeties = [s for s in range(7, 9) if kinds[s] in (D.FS, D.SS)]
        for back, saf in zip((weak, strong), safeties):
            if L.first_action(chains[back])[0] != 0x0E:
                raise ValueError('Mug zero needs a man script with both backers in man')
            chains[saf] = [(n[0], list(n[1])) for n in chains[back]]
        chains[weak] = rush(weak, 9)
        chains[strong] = rush(strong, 7)
    elif role_kind == 'sim':
        chains[weak] = rush(weak, 9)
        chains[strong] = rush(strong, 7)
    elif role_kind == 'fire':
        chains[strong] = rush(strong, 7)
        chains[weak] = hook(weak, 5)
    else:   # bail
        chains[weak] = hook(weak, 5)
        chains[strong] = hook(strong, -5)
    if role_kind == 'sim':
        # b776-int2 (Noah: an edge drops only on a designed call, never both): one end (slot 0) drops to its flat, the
        # other keeps its rush from the base script (five rush: two backers, two tackles and one end).
        for s, x in ((0, 14),):
            _, ch = lib.defense_slot_donor(book, body, fi, s, 0x0D) if _has_dl_drop(book, body, fi, s) else (None, None)
            if ch is None:
                _, z = lib.defense_slot_donor(book, body, fi, 5, 0x0D)
                ch = [(NEUTRAL_START[0], list(NEUTRAL_START[1])), (z[1][0], list(z[1][1]))]
            ch = [(n[0], list(n[1])) for n in ch]
            ch[0] = (NEUTRAL_START[0], list(NEUTRAL_START[1]))
            ch[1][1][:2] = [x * YD_, 6 * YD_]
            ch[1][1][4:] = [5 if x > 0 else 6, 0, 0]
            chains[s] = ch
    for c in chains:
        if c:
            codec.validate_defense_operands(c)
    return chains


def _has_dl_drop(book, body, fi, slot) -> bool:
    try:
        lib.defense_slot_donor(book, body, fi, slot, 0x0D)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------------------------------------------------------
# Bands (DESIGN fit to the per-role targets under the native cubed lottery; PROVED OFFLINE score model)
# ---------------------------------------------------------------------------------------------------------------
# b776 de2: weight of the share of a menu's calls on which an edge covers (squared), against the coverage-share terms.
EDGE_COVER_LOSS = 6.0
ROLE_WEIGHT = {'nickel': 1.0, 'base': .7, 'dime': .6, 'base2': .3, 'bear': .4, 'mug': .4, 'nickel_odd': .4,
               'dime_odd': .3}


def fit_bands(cov: list[Slot], targets: dict[str, dict[str, float]], concept_of, rushers_of=None, edge_of=None) -> float:
    """Coordinate descent over CPU score bands 1..3 (never 4: x0.001 after the cube would silently delete a call, and
    variety is half of the brief).  Loss per menu: concept shares + 3x coverage-family shares + 4x blitz (5+ rushers)
    share."""
    rushers_of = rushers_of or (lambda s, role=None: 0)
    edge_of = edge_of or (lambda s, role=None: 0.0)
    for s in cov:
        s.band = 3 if (s.pressure or s.designed) else 2
    members_of = {role: [s for s in cov if role in s.roles] for role in targets}
    fam_t = {role: Counter() for role in targets}
    blitz_t = {}
    for role, tgt in targets.items():
        for c, v in tgt.items():
            fam_t[role][FAMILY_OF.get(c, c)] += v
        blitz_t[role] = sum(v for c, v in tgt.items() if c in BLITZ)

    def loss():
        total = 0.0
        for role, tgt in targets.items():
            members = members_of[role]
            if not members:
                continue
            w = {s.index: weight(s.band, s.pressure) for s in members}
            z = sum(w.values())
            share, fam = Counter(), Counter()
            blitz = 0.0
            cover = 0.0
            for s in members:
                c = concept_of(s, role)
                share[c] += w[s.index] / z
                fam[FAMILY_OF.get(c, c)] += w[s.index] / z
                if rushers_of(s, role) >= 5:
                    blitz += w[s.index] / z
                cover += edge_of(s, role) * w[s.index] / z
            keys = set(tgt) | set(share)
            fk = set(fam_t[role]) | set(fam)
            total += ROLE_WEIGHT.get(role, .3) * (sum((share[k] - tgt.get(k, 0)) ** 2 for k in keys)
                                                  + 3 * sum((fam[k] - fam_t[role].get(k, 0)) ** 2 for k in fk)
                                                  + 4 * (blitz - blitz_t[role]) ** 2
                                                  + EDGE_COVER_LOSS * cover ** 2)
        return total

    cur = loss()
    for _ in range(20):
        improved = False
        for s in cov:
            best = (cur, s.band)
            for b in ((3,) if s.designed else (1, 2, 3)):     # band 4 (x0.001 after the cube) would silently delete a call; a zone blitz (an edge covers by design) is pinned at band 3
                if b == s.band:
                    continue
                old = s.band
                s.band = b
                v = loss()
                s.band = old
                if v < best[0] - 1e-12:
                    best = (v, b)
            if best[1] != s.band:
                s.band = best[1]
                cur = best[0]
                improved = True
        if not improved:
            break
    return cur


# ---------------------------------------------------------------------------------------------------------------
# Team build
# ---------------------------------------------------------------------------------------------------------------
def load_research():
    profiles = json.loads((ROOT / 'pb/research/defense_profiles.json').read_text())
    rates = json.loads((ROOT / 'pb/research/defense_tendencies_2025.json').read_text())['teams']
    return profiles, rates


MUG_SET = (('zero', 'Cover 0 Blitz', 'Mug Zero'), ('fire', 'Fire Zone 3', 'Mug Fire 3'),
           ('sim', 'Sim Pressure 3', 'Mug Sim 3'), ('bail', 'Cover 3 Sky', 'Mug Bail 3'))
MUG_BASES = {'zero': ('2-Man Under', 'Cover 1 Robber', 'Cover 1'), 'fire': ('Cover 3 Sky', 'Cover 3 Cloud', 'Cover 3 Buzz'),
             'sim': ('Cover 3 Sky', 'Cover 3 Cloud', 'Cover 3 Buzz'), 'bail': ('Cover 3 Sky', 'Cover 3 Cloud', 'Cover 3 Buzz')}


def plan_team(team: str, source: bytes, library: Library, profiles, rates_all) -> dict:
    scheme = D.SCHEMES[team]
    profile = profiles[team]
    rates = rates_all[profile['baseline_team'] or profile['design_fallback_team']]
    book = ip.parse_playbook_resource(source)
    body = source[ip.RESOURCE_HEADER_SIZE:]
    roles = detect_roles(book, body, team, scheme)
    nickel = roles.get('nickel')
    mug_note = ''
    if scheme.mug and nickel is not None and nickel.type_code == 5:
        if pk.PLAY_CAPACITY - len(book.plays) >= 2 and len(book.formations) < pk.FORMATION_CAPACITY:
            mug = copy.copy(nickel)
            mug.key, mug.name, mug.fi, mug.donor_fi = 'mug', 'Nickel Mug', None, nickel.fi
            roles['mug'] = mug
        elif 'nickel_odd' in roles:
            mug_note = 'no play capacity for a Mug clone: the 3-3 odd nickel is the passing-down pressure look'
            roles['nickel_odd'].key = 'nickel_odd'
            roles['nickel_odd'].name = 'Nickel 3-3 Pressure'
        else:
            mug_note = 'no play capacity for a Mug clone; double-A pressure stays a nickel call'
    elif scheme.mug:
        mug_note = 'odd nickel personnel: double-A pressure stays a nickel call'
    bear = roles.get('bear')
    if bear is not None:
        # PROVED OFFLINE (0x2093F0, defensive branch): same-code personnel groups are drawn with equal weight and no
        # formation rating, so a Bear in its own code-13 group is a coin flip on every base-personnel snap.  When the
        # 4-3 group fields the same personnel, the Bear joins it (donor = the 4-3 record: its personnel words) and the
        # formation ratings pick it on short yardage. The pack compiler MUST
        # retire the now-unreferenced Bear category and remap category indices;
        # leaving that root entry present causes the 0x17FEDB preview null read.
        host = next((roles[k] for k in ('base', 'base2') if k in roles and roles[k].type_code == 5
                     and roles[k].codes == bear.codes), None)
        if host is not None:
            bear.merged = True
            bear.donor_fi = host.fi
            bear.category_index = host.category_index
    for r in roles.values():
        donor = r.fi if r.fi is not None else r.donor_fi
        rec = lib.formation_record(body, donor)
        partners = [x.mirror_partner for x in rec.slots]
        r.keep_geometry = any(m != codec.NO_MIRROR and (m > 10 or partners[m] != k) for k, m in enumerate(partners))
        if r.keep_geometry:
            # Retail record with a one-way mirror pair (NE Nickel): the writer refuses to re-author it, and retail
            # geometry already passes the alignment linter, so it keeps its retail spots, name and ratings.
            r.name = r.source_name
            r.positions = [(x.x[0], x.z[0]) for x in rec.slots]
            r.situation = None
            r.family = 'retail'
            continue
        r.positions = role_positions(r, scheme, [(s.x[0], s.z[0]) for s in rec.slots])
        r.name = family_name(r) if NAME_MODE < 3 else r.name
        r.situation = D.SITUATION[ROLE_SITUATION[r.key]]
        if r.key == 'nickel_odd' and r.name.endswith('Pressure'):
            r.situation = D.SITUATION['mug']
    slots = membership(book, body, {k: v for k, v in roles.items() if v.fi is not None})
    if 'mug' in roles:
        for s in slots.values():
            if 'nickel' in s.roles:
                s.roles.add('mug')
    for s in slots.values():
        s.pressure = bool(book.plays[s.index].flags_or_id & PRESSURE_BIT)
    pool = RecordPool(slots, book, roles)
    front_plan = assign_fronts(slots, roles, scheme, team, pool)
    relief = add_relief_records(slots, roles, book, pool)
    # Mug pressure calls, carried by spare Bear-only records (also legal Bear calls: double-A pressure).
    mug_calls = []
    if 'mug' in roles:
        for kind, concept, name in MUG_SET:
            i = pool.take('mug', 'coverage')
            if i is None:
                break
            s = slots[i]
            s.content = Choice(concept, note=f'mug:{kind}')
            s.name = name
            mug_calls.append((i, kind))
    targets = {k: coverage_targets(rates, 'base' if (k == 'bear' and not roles[k].merged) else k, scheme)
               for k in roles if k != 'mug'}
    cov_targets = {k: v for k, v in targets.items()}
    # Concepts: Mug inherits the nickel menu, so it is fitted only through its own calls' bands.
    saved = {i: set(s.roles) for i, s in slots.items()}
    for s in slots.values():
        s.roles.discard('mug')
    need = assign_concepts(slots, cov_targets)
    for i, r in saved.items():
        slots[i].roles = r
    misses = pick_scripts(slots, roles, library, team, book, body, cov_targets)
    # Mug chains (need the nickel script library for the base).
    for i, kind in mug_calls:
        s = slots[i]
        base = None
        for lab in MUG_BASES[kind]:
            lbs2 = [k for k in range(4, 7) if nickel.kinds[k] in (D.MLB, D.OLB)][:2]
            cands = [c for c in library.candidates(nickel.source_name, nickel.codes, lab)
                     if c.struct.n_rush == 4 and (kind != 'zero' or all(L.first_action(c.chains[k])[0] == 0x0E for k in lbs2))]
            cands.sort(key=lambda c: (c.book != team, -library.popularity[c.key], c.book, c.play_index))
            if cands:
                base = cands[0]
                break
        if base is None:
            misses.append((i, f'mug {kind}', ['mug']))
            continue
        chains = mug_variant(base.chains, nickel.kinds, kind, book, body, nickel.fi)
        st = L.structure(chains, nickel.kinds, {0, 1, 2, 3}, 'even:Nickel')
        s.content = Choice(st.label, script=None, chains=chains, note=f'mug:{kind} from {base.book} {base.name}')
        s.content.base_flags = base.flags
    # KC: one situational QB spy (existing runtime intent; pb/research/SPY.md).  It stays on play 21, slot 5, the
    # record v0.5 already declares to the QB-spy runtime table, so the shipped default.xbe table stays valid.
    spy = None
    if 'QB Spy' in scheme.package and nickel is not None:
        pinned = [slots[i] for i in SPY_PIN.get(team, ()) if i in slots]
        for s in pinned + sorted(slots.values(), key=lambda s: s.index):
            ch = s.content
            mlb = next((k for k, c in enumerate(nickel.kinds) if c == D.MLB), None)
            if mlb is None:
                break
            if s.component == 'coverage' and isinstance(ch, Choice) and pinned and s is pinned[0] and ch.script is not None:
                # make the pinned record a Cover 3/Cover 1 call with an underneath MLB first
                home_r = roles[home_role(s.roles)]
                for lab in ('Cover 3 Sky', 'Cover 3 Buzz', 'Cover 3 Cloud', 'Cover 1 Robber'):
                    cands = [c for c in library.candidates(home_r.source_name, home_r.codes, lab)
                             if L.first_action(c.chains[mlb])[0] == 0x0D and L.first_action(c.chains[mlb])[1][1] < 10 * YD_
                             and valid_in_roles(c, s.roles, roles)]
                    if cands:
                        ch.script = min(cands, key=lambda c: (c.book != team, -library.popularity[c.key], c.book, c.play_index))
                        ch.concept = lab
                        break
            if (s.component == 'coverage' and isinstance(ch, Choice) and ch.script is not None
                    and ('nickel' in s.roles or s in pinned)
                    and ch.concept in ('Cover 3 Sky', 'Cover 3 Buzz', 'Cover 3 Cloud', 'Cover 1', 'Cover 1 Robber')
                    and all(roles[r].kinds[mlb] == D.MLB for r in s.roles)
                    and L.first_action(ch.script.chains[mlb])[0] == 0x0D
                    and L.first_action(ch.script.chains[mlb])[1][1] < 10 * YD_):
                _, spy_chain = lib.spy_fallback(book, body, nickel.fi, mlb, 4)
                chains = [[(n[0], list(n[1])) for n in c] if c else c for c in ch.script.chains]
                chains[mlb] = [(n[0], list(n[1])) for n in spy_chain]
                s.content = Choice(ch.concept, chains=chains, spy_slots=(mlb,), note='QB spy (MLB) on ' + ch.script.name)
                s.content.base_flags = ch.script.flags
                spy = s.index
                break
    return dict(team=team, scheme=scheme, profile=profile, rates=rates, book=book, body=body, roles=roles,
                slots=slots, targets=targets, front_plan=front_plan, misses=misses, need=need, spy=spy,
                mug_note=mug_note, appended=list(pool.appended), relief=relief)


RETAIL_XBE = Path('/media/noah/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe')


def source_front_index(book, body, fi: int) -> int:
    for p in book.plays_for_formation(fi):
        if p.family_id == 1 and lib.defense_component(lib.decoded_chains(body, p.index)) == 'front':
            return p.index
    raise ValueError(f'formation {fi} has no source front')


SAFETY_KINDS = (D.FS, D.SS)
SINGLE_HIGH_FAMILIES = ('C0', 'C1', 'C3', 'ZONE1')


def _shells(full, positions, kinds):
    from mod_editor.core import nfl2k5_defense_calls as dcalls
    safeties = [k for k in range(11) if kinds[k] in SAFETY_KINDS]
    return dcalls.shell([dcalls.presnap_point(positions[k], full[k]) for k in safeties]), safeties


def rotators(full, positions, kinds) -> list[int]:
    """Safety slots that walk to their single-high spot BEFORE the snap (a spot-relative Defense Start of more than a
    yard) and then play a zone: the slots a disguise turns into a post-snap rotation.  A safety in man (or aligned on
    a receiver) is never one: starting him deep would leave his man uncovered."""
    out = []
    for k in range(11):
        if kinds[k] not in SAFETY_KINDS or not full[k]:
            continue
        first = full[k][0]
        if first[0] != 0x1B or int(round(float(first[1][0]))) != 0:
            continue
        if math.hypot(float(first[1][2]), float(first[1][3])) < YD_:
            continue
        if L.first_action(full[k])[0] != 0x0D:
            return []
        out.append(k)
    for k in range(11):
        if kinds[k] in SAFETY_KINDS and full[k] and L.first_action(full[k])[0] == 0x0E:
            return []
    return out


def rotate_name(base: str) -> str:
    """'Cover 3 Cloud Strong' -> 'Rotate 3 Cloud Strong', 'Sim Pressure Mike' -> 'Sim Pressure Mike Rotate': the call a
    two-high shell rotates into at the snap."""
    return 'Rotate ' + base[len('Cover '):] if base.startswith('Cover ') else base + ' Rotate'


def apply_disguise(rows: dict, roles: dict, scheme: D.Scheme, team: str, body) -> dict:
    """b779 dp1.  Coordinators who disguise show two high safeties before the snap and rotate to one high after it.
    Retail scripts already do that on part of their single-high calls (no pre-snap walk-down); this pass converts more
    of them (only the rotating safeties' leading Defense Start becomes neutral: their post-snap zones are unchanged)
    until the share of single-high calls shown two-high reaches ``scheme.disguise``.  Bear and Mug calls (one-high
    formations) and records whose safeties play man are never touched.  Returns a receipt."""
    pool = []
    shown = single = 0
    for i, r in sorted(rows.items()):
        sl = r['slot']
        if sl.component != 'coverage' or r['st'] is None or r.get('full') is None:
            continue
        listed = sl.roles | sl.extra_links
        if listed & {'bear', 'mug'}:
            continue
        home = r['home']
        if r['st'].family not in SINGLE_HIGH_FAMILIES:
            continue
        single += 1
        pre, _ = _shells(r['full'], home.positions, home.kinds)
        if pre == 'two':
            shown += 1
            continue
        rot = rotators(r['full'], home.positions, home.kinds)
        if rot:
            pool.append((spread(team, f'disguise|{i}'), i, rot))
    want = math.ceil(scheme.disguise * single - 1e-9) - shown
    converted = []
    for _, i, rot in sorted(pool):
        if want <= 0:
            break
        r = rows[i]
        full = [[(n[0], list(n[1])) for n in c] if c else c for c in r['full']]
        for k in rot:
            full[k][0] = (NEUTRAL_START[0], list(NEUTRAL_START[1]))
        ok = all(_shells(full, roles[x].positions, roles[x].kinds)[0] == 'two'
                 for x in (r['slot'].roles | r['slot'].extra_links) if x in roles)
        if not ok:
            continue
        for c in full:
            if c:
                codec.validate_defense_operands(c)
        r['full'] = full
        r['chains'] = diff_against(full, lib.decoded_chains(body, r['donor']))
        r['disguise'] = dict(rotating_slots=rot, presnap='two', postsnap=r['st'].family)
        converted.append(i)
        want -= 1
    return dict(target=scheme.disguise, single_high_calls=single, shown_two_high_before=shown,
                converted=converted, shown_two_high_after=shown + len(converted),
                share_after=round((shown + len(converted)) / single, 3) if single else None)


def make_pack(plan: dict) -> tuple[pk.PlaybookPack, list[dict], dict]:
    team, book, body, roles, slots = plan['team'], plan['book'], plan['body'], plan['roles'], plan['slots']
    scheme = plan['scheme']
    # 1. donors and final chains per record
    rows = {}
    for s in sorted(slots.values(), key=lambda s: s.index):
        if s.content is None:
            continue
        moved = []
        src_roles = [r for r in ROLE_PRIORITY if r in s.roles and r not in s.extra_links and roles[r].fi is not None]
        if src_roles:
            home = roles[src_roles[0]]
        else:   # appended record: validated against the formation it is cloned from
            key = next(iter(s.extra_links))
            home = roles['nickel'] if key == 'mug' else roles[key]
        if s.component == 'front':
            call = s.content
            if s.extra_links:
                target_key = next(iter(s.extra_links))
            elif call.family == 'bear' or s.roles == {'bear'}:
                target_key = 'bear'
            else:
                target_key = next(r for r in ROLE_PRIORITY if r in s.roles and r != 'bear')
            target = roles[target_key]
            chains = front_chains(call, target)
            src_is_front = (not s.appended) and lib.defense_component(lib.decoded_chains(body, s.index)) == 'front'
            donor = s.index if src_is_front else local_donor(book, body, home.type_code, 'front',
                                                              book.plays[source_front_index(book, body, home.fi)].flags_or_id)
            donor_chains = lib.decoded_chains(body, donor)
            chains = [None if c is None or frozen([c]) == frozen([donor_chains[k]]) else c for k, c in enumerate(chains)]
            if s.index == 0 and chains[0] is not None:
                # The pool's node zero is play 0 slot 0 (repack order); the native parser needs it referenced.
                chains[0] = None
                s.note = 'slot 0 keeps the source chain (node zero)' 
            label, concept = call.name, 'Front: ' + call.name
            st = None
        else:
            ch: Choice = s.content
            if ch.script is not None and ch.chains is None:
                sc = ch.script
                if sc.book == team and not sc.corrected:
                    donor, chains = sc.play_index, [None] * 11
                else:
                    donor = local_donor(book, body, home.type_code, 'coverage', sc.flags)
                    chains = diff_against(sc.chains, lib.decoded_chains(body, donor))
                full = sc.chains
            elif ch.chains is not None:
                donor = local_donor(book, body, home.type_code, 'coverage', getattr(ch, 'base_flags', 0x00900445))
                chains = diff_against(ch.chains, lib.decoded_chains(body, donor))
                full = ch.chains
            else:
                continue
            listed = [roles[r] for r in sorted(s.roles | s.extra_links) if r in roles]
            src = ch.script if ch.script is not None else ch.source
            onside, moved = onside_presnap(full, {k: [r.positions[k][1] for r in listed] for k in range(11)},
                                           src.spots if src is not None else ())
            if moved:
                chains = diff_against(onside, lib.decoded_chains(body, donor))
            st = L.structure(full, home.kinds, front_slots_of(home), ('odd:' if home.type_code == 4 else 'even:') + home.source_name)
            label, concept = st.label, st.label
        rows[s.index] = dict(slot=s, donor=donor, chains=chains, home=home, label=label, concept=concept, st=st,
                             donor_flags=book.plays[donor].flags_or_id,
                             full=(onside if s.component == 'coverage' and moved else
                                   (full if s.component == 'coverage' else None)))
        if moved:
            rows[s.index]['onside'] = [dict(slot=k, walkup_yd=round(-a / codec.YD_CM, 2), now_yd=round(-b / codec.YD_CM, 2),
                                            presnap_depth_yd=round(d / codec.YD_CM, 2)) for k, a, b, d in moved]
        if s.component == 'coverage' and home.type_code == 4:
            rows[s.index]['sts'] = {r: L.structure(full, roles[r].kinds, front_slots_of(roles[r]), okie.role_layout(roles[r]))
                                    for r in s.roles if roles[r].type_code == 4}
        s.pressure = bool(rows[s.index]['donor_flags'] & PRESSURE_BIT)
    # 1b. b779 dp1: disguise (single-high calls shown from a two-high shell) up to the coordinator's share.
    disguised = apply_disguise(rows, roles, scheme, team, body)
    # 2. bands (coverages; fronts keep their call band)
    cov = [r['slot'] for r in rows.values() if r['slot'].component == 'coverage']
    def concept_of(s, role=None):
        # An odd record is listed on several formations; whether its edges rush decides its label there (b776 de2).
        sts = rows[s.index].get('sts')
        return sts[role].label if sts and role in sts else rows[s.index]['concept']

    def edge_of(x, role=None):
        sts = rows[x.index].get('sts')
        return 1.0 if sts and role in sts and sts[role].edge_drops else 0.0

    def rushers_of(x, role=None):
        sts = rows[x.index].get('sts')
        st = sts[role] if sts and role in sts else rows[x.index]['st']
        return st.n_rush if st is not None else 0
    fit_targets = dict(plan['targets'])
    if 'mug' in roles:
        fit_targets['mug'] = coverage_targets(plan['rates'], 'mug', scheme)
    mug_calls = [x for x in cov if isinstance(x.content, Choice) and x.content.note.startswith('mug:')]
    loss = fit_bands([x for x in cov if x not in mug_calls], {k: v for k, v in fit_targets.items() if k != 'mug'},
                     concept_of, rushers_of, edge_of)
    for x in mug_calls:
        # DESIGN: the Mug look exists to run these four calls; band 0 makes them about two thirds of the calls made
        # from the Mug formation (the nickel menu it inherits keeps the rest), and the formation itself is chosen
        # only on long yardage.
        x.band = 0
    modeled = {}
    for role, tgt in fit_targets.items():
        members = [x for x in cov if role in x.roles]
        if not members:
            continue
        w = {x.index: weight(x.band, x.pressure) for x in members}
        z = sum(w.values())
        fam_m, fam_t = Counter(), Counter()
        blitz = 0.0
        for x in members:
            c = concept_of(x, role)
            fam_m[FAMILY_OF.get(c, c)] += w[x.index] / z
            if rushers_of(x, role) >= 5:
                blitz += w[x.index] / z
        for c, v in tgt.items():
            fam_t[FAMILY_OF.get(c, c)] += v
        modeled[role] = dict(model={k: round(v, 3) for k, v in sorted(fam_m.items())},
                             target={k: round(v, 3) for k, v in sorted(fam_t.items())},
                             blitz_model=round(blitz, 3),
                             blitz_target=round(sum(v for c, v in tgt.items() if c in BLITZ), 3),
                             calls=len(members))
    # 3. names and plays
    used = {f.name for f in book.formations}
    plays, catalog = [], []
    for i, r in sorted(rows.items()):
        s = r['slot']
        home = r['home']
        if s.component == 'front':
            name = unique(s.name, used)
        elif s.name:
            name = unique(s.name, used)
        else:
            full = (s.content.chains if isinstance(s.content, Choice) and s.content.chains is not None else
                    (s.content.script.chains if isinstance(s.content, Choice) and s.content.script else None))
            if isinstance(s.content, Choice) and s.content.spy_slots:
                name = unique(r['label'].replace('Sky', '').replace('Buzz', '').replace('Cloud', '').strip() + ' Spy', used)
            elif r.get('disguise'):
                opts = [rotate_name(o) for o in name_options(r['label'], r['st'], home.kinds, home.positions, full)]
                if NAME_MODE:
                    opts.sort(key=len)
                name = unique(next((o for o in opts if o not in used), opts[0]), used)
            else:
                name = unique(play_name(r['label'], r['st'], home.kinds, home.positions, full, used), used)
        flags = (r['donor_flags'] & ~0xE00) | (s.band << 9)
        link = None
        if s.extra_links:
            key = next(iter(s.extra_links))
            link = 'mug' if key == 'mug' else roles[key].fi
        ch = s.content if s.component == 'coverage' else None
        spy = tuple(ch.spy_slots) if ch is not None else ()
        donor = book.plays[r['donor']]
        play = pk.PackPlay(
            (f'n{i}' if s.appended else f'd{i}'), name, 'defense',
            frozen(r['chains']) if any(c is not None for c in r['chains']) else tuple([None] * 11),
            pk.PackDonor(donor.index, donor.name, donor.flags_or_id, lib.defense_signature(body, donor.index)),
            flags, None if s.appended else i, '' if s.appended else book.plays[i].name, concept=r['concept'],
            link_formation=link, link_group=None,
            defense_formation=home.source_name, front_index=source_front_index(book, body, home.fi),
            component=s.component, spy_slots=spy)
        plays.append(play)
        catalog.append(dict(play=i, appended=s.appended, name=name, component=s.component, concept=r['concept'], band=s.band,
                            pressure=s.pressure, roles=sorted(s.roles), new_links=sorted(s.extra_links),
                            donor=donor.index, donor_name=donor.name,
                            source=(None if s.component == 'front' else
                                    (dict(book=ch.script.book, play=ch.script.play_index, name=ch.script.name)
                                     if ch is not None and ch.script is not None else dict(authored=ch.note if ch else ''))),
                            rushers=(r['st'].n_rush if r['st'] else None), spy_slots=list(spy),
                            authored_nodes=sum(len(c) for c in r['chains'] if c)))
        if r.get('onside'):
            catalog[-1]['presnap_kept_onside'] = r['onside']   # b778 of1
        if r.get('disguise'):
            catalog[-1]['disguise'] = r['disguise']            # b779 dp1
    formations = []
    for key in ('base', 'base2', 'bear', 'nickel', 'dime', 'nickel_odd', 'dime_odd'):
        r = roles.get(key)
        if r is None or getattr(r, 'keep_geometry', False):
            continue
        donor_fi = r.donor_fi if r.merged else r.fi
        formations.append(pk.PackFormation(f'f{r.fi}', r.name, tuple(tuple(p) for p in r.positions), tuple(r.codes),
                                           pk.PackDonor(donor_fi, plan['book'].formations[donor_fi].name), r.fi,
                                           r.source_name, r.category_index, None, tuple(r.situation)))
    if 'mug' in roles:
        r = roles['mug']
        formations.append(pk.PackFormation('mug', r.name, tuple(tuple(p) for p in r.positions), tuple(r.codes),
                                           pk.PackDonor(r.donor_fi, roles['nickel'].source_name), None, '',
                                           r.category_index, None, tuple(r.situation)))
    prof = plan['profile']
    notes = (f'DESIGN: {prof["dc"]} ({prof["family"]}); 2025 baseline {prof["baseline_team"] or prof["design_fallback_team"]}. '
             'Clean technique fronts (pb/v2/defense/design.py), retail 2K5 coverage scripts with native pre-snap '
             'alignment, situational formation ratings and CPU score bands fitted to the sourced 2025 coverage and '
             'blitz rates. Exact offense source required. Gameplay unwitnessed.')
    pack = pk.PlaybookPack(pk.PackBook(team, f'NFL 2K28 {team} Defense v2', AUTHOR, VERSION, 'CC0-1.0', (), notes),
                           pk.PackBase(pk.book_fingerprint(body), len(book.formations), len(book.plays), book.node_count),
                           tuple(formations), tuple(plays), pk.DEFENSE_SCHEMA)
    return pack, catalog, dict(band_loss=loss, modeled=modeled, disguise=disguised)


def compile_and_check(source: bytes, pack: pk.PlaybookPack, xbe: bytes):
    book = ip.parse_playbook_resource(source)
    check = pk.check_pack(pack, book=book, body=source[ip.RESOURCE_HEADER_SIZE:], xbe=xbe)
    if not check.ok:
        raise ValueError(check.text())
    result = pk.apply_pack_to_resource(source, pack, xbe=xbe)
    if ip.category_menu_problems(result.replacement):
        raise ValueError('; '.join(ip.category_menu_problems(result.replacement)))
    lint = [f for f in dlint.lint_resource(result.replacement) if f.severity == 'error']
    return check, result, lint


def semantic(pack) -> str:
    return hashlib.sha256(json.dumps(dict(forms=[(f.slot_positions, f.position_codes, f.situation) for f in pack.formations],
                                          plays=[(p.replace_index, p.assignments, p.play_flags, p.custom_name)
                                                 for p in pack.plays]), sort_keys=True).encode()).hexdigest()


def run_team(team: str, offense_dir: Path, library: Library, *, write: bool = True, xbe: bytes | None = None) -> dict:
    profiles, rates = load_research()
    source, offense_path = compiled_source(team, offense_dir)
    global NAME_MODE
    xbe = xbe or RETAIL_XBE.read_bytes()
    try:
        for NAME_MODE in range(4):
            plan = plan_team(team, source, library, profiles, rates)
            pack, catalog, fit = make_pack(plan)
            check, result, lint = compile_and_check(source, pack, xbe)
            if pool_units(result.replacement) <= NAME_POOL_UNITS:
                break
        else:
            raise ValueError(f'{team}: play names need {pool_units(result.replacement)} of {NAME_POOL_UNITS} string units '
                             'even with the shortest names')
        name_mode = NAME_MODE
    finally:
        NAME_MODE = 0
    if lint:
        raise ValueError(f'{team} lint: ' + '; '.join(f.message for f in lint))
    receipt = dict(team=team, offense_pack=str(offense_path.relative_to(ROOT)) if offense_path.is_relative_to(ROOT) else str(offense_path),
                   offense_pack_sha256=hashlib.sha256(offense_path.read_bytes()).hexdigest(),
                   source_fingerprint=pk.book_fingerprint(source[ip.RESOURCE_HEADER_SIZE:]),
                   replacement_sha256=hashlib.sha256(result.replacement).hexdigest(),
                   semantic_sha256=semantic(pack), plays=len(pack.plays), formations=len(pack.formations),
                   nodes=result.report['new_node_count'], node_capacity=pk.NODE_CAPACITY,
                   formation_count=result.report['new_formation_count'], play_count=result.report['new_play_count'],
                   misses=plan['misses'], band_loss=round(fit['band_loss'], 5), spy_play=plan['spy'],
                   native_scoring_faults=result.report.get('native_scoring', {}).get('fault_count'),
                   name_pool_units=pool_units(result.replacement), name_pool_capacity=NAME_POOL_UNITS, name_mode=name_mode)
    if write:
        dest = ROOT / f'data/playbooks/softdrink_{team.lower()}_defense.2k5book'
        pk.save_pack(pack, dest)
        receipt['pack'] = str(dest.relative_to(ROOT))
        receipt['pack_sha256'] = hashlib.sha256(dest.read_bytes()).hexdigest()
        OUT.mkdir(exist_ok=True)
        roles = {k: dict(name=r.name, source=r.source_name, index=r.fi, family=r.family, situation=r.situation,
                         merged_into_category=r.category_index if r.merged else None,
                         positions=r.positions, codes=list(r.codes))
                 for k, r in plan['roles'].items()}
        (OUT / f'{team}.json').write_text(json.dumps(dict(team=team, dc=plan['profile']['dc'], roles=roles,
                                                          targets=plan['targets'], modeled=fit['modeled'],
                                                          mug_note=plan['mug_note'], plays=catalog, receipt=receipt),
                                                     indent=1) + '\n', newline='\n')
    receipt['_resource'] = result.replacement
    return receipt


def build_library() -> Library:
    return Library(L.retail_library())


_WORKER = {}


def _work(job):
    team, offense_dir, write = job
    try:
        r = run_team(team, offense_dir, _WORKER['library'], write=write, xbe=_WORKER['xbe'])
    except Exception as exc:  # reported per team, the run continues
        import traceback
        return dict(team=team, error=f'{type(exc).__name__}: {str(exc)[-600:]}', trace=traceback.format_exc()[-1500:])
    resource = r.pop('_resource')
    if _WORKER.get('compiled_dir'):
        Path(_WORKER['compiled_dir'], f'{team}.bin').write_bytes(resource)
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--team', default='', help='comma-separated teams (default all 32)')
    ap.add_argument('--offense-dir', type=Path, default=ROOT / 'data/playbooks')
    ap.add_argument('--no-write', action='store_true')
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--compiled-dir', type=Path, help='also write each compiled PLAY resource here (scratch)')
    args = ap.parse_args(argv)
    _WORKER['library'] = build_library()
    _WORKER['xbe'] = RETAIL_XBE.read_bytes()
    if args.compiled_dir:
        args.compiled_dir.mkdir(parents=True, exist_ok=True)
        _WORKER['compiled_dir'] = str(args.compiled_dir)
    teams = args.team.split(',') if args.team else list(L.TEAM_BOOKS)
    jobs = [(t, args.offense_dir, not args.no_write) for t in teams]
    receipts = []
    if args.workers > 1 and len(jobs) > 1:
        import multiprocessing as mp
        with mp.get_context('fork').Pool(min(args.workers, len(jobs))) as pool:
            results = pool.map(_work, jobs, chunksize=1)
    else:
        results = [_work(j) for j in jobs]
    for r in results:
        receipts.append(r)
        if 'error' in r:
            print(r['team'], 'ERROR', r['error'].replace('\n', ' | ')[-400:], flush=True)
            continue
        print(r['team'], 'plays', r['plays'], 'nodes', r['nodes'], 'forms', r['formation_count'], 'misses',
              len(r['misses']), 'loss', r['band_loss'], flush=True)
    if args.team and not args.no_write and (OUT / 'manifest.json').is_file():
        # merge single-team rebuilds into the league manifest
        manifest = json.loads((OUT / 'manifest.json').read_text())
        fresh = {r['team']: r for r in receipts if 'error' not in r}
        manifest['teams'] = [fresh.get(r['team'], r) for r in manifest['teams']]
        (OUT / 'manifest.json').write_text(json.dumps(manifest, indent=1) + '\n', newline='\n')
    if not args.team and not args.no_write:
        OUT.mkdir(exist_ok=True)
        (OUT / 'manifest.json').write_text(json.dumps(dict(status='PROVED OFFLINE (compile, checks, lint); DESIGN (football)',
                                                           generator='pb/v2/defense/build.py', version=VERSION,
                                                           teams=receipts), indent=1) + '\n', newline='\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
