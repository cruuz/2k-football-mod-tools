"""Season award vote and a 24-man All-Pro team (job b81-awards). EXPERIMENTAL.

Owner, 2026-11-25 (simmed franchise, 2029): "award logic needs work. in 2029 in my sim, arvell reese wins mvp with an
insane 4.5 sack, 104 tackle, 15 int, 2ff, 2 td season. but thats DPOY numbers... jayden daniels should be mvp, qb, plus
40td passing, PLUS 1000 yards rushing... plus team success, easy pick. non qbs can win mvp, but not when a qb plays like
that... reese would need more sacks probably, but 15 int is insane... perhaps too insane?" Earlier (2026-10-28): "always
leave exceptions where if someone puts up insane stats at literally any position ... that player could win MVP".

Why it happened (lane DESIGN.txt, measured on the 40-season combined panel 68001-68004)
--------------------------------------------------------------------------------------
* The champions owner's vote (``champions_modern_awards``, beta 79) names any man with 15 interceptions (or 30 sacks, 300
  tackles, ...) MVP before any score is compared ("otherworldly"); a 15-INT linebacker or corner beats a 40-TD quarterback.
* The simulator credits defenders by three retail lotteries that favour linebackers: coverage 0x1035E0 (4 of 10 candidates
  are linebackers, the targeted receiver is not read, the club's best coverage man takes a further 0.2 of every draw), pass
  rush 0x103760 (4 linebacker slots of 14, rated 40% on Tackle and Strength; its DE/DT bonus compares the table index with
  the slot number at 0x10379B and never fires) and tackler 0x1036A0 (its running total passes 1 after about ten men, so the
  list order decides). Linebackers took 23-42% of interceptions (real off-ball LBs 15-16%), 40-44% of sacks (real 15-21%),
  36% of tackles (real 27%) and 32 of 40 DPOYs; the season interception leader averaged 10.9 (real 8.0), with 1.6 men a
  season at 10+ (real 0.18).

What this owner does (one fixed page, ``nfl2k5_xbe_space.AWARDS_VA``, code only)
-------------------------------------------------------------------------------
* The vote, at 0x116E5A (``pop esi; pop ebp; add esp,0x1c`` of FUN_00116920's last-week award block: after the retail
  pass and the champions owner's vote at 0x116E55, before the honors owner's tail at 0x116E5F records the slots). It
  writes the five player awards and the best-at-position slots again (rule: ``choose_awards`` and ``all_pro`` below, the
  plain-data twin of ``tools/nfl2k5_awards/runtime.c``):
    MVP: a quarterback's offence points x team factor (40% at .500 or worse to 100% at .750, +10 for one of the league's
    two best records) x fatigue (-15% for last season's MVP, -8% for each other MVP in the four seasons before, cap -30%;
    from the man's own MVP honors, history field 96). Backs, receivers and tight ends only with a historic season (2,000
    rushing yards, 2,400 scrimmage yards, 26 touchdowns or 1,950 receiving yards); defenders only at a record (24 sacks
    or 14 interceptions), worth 280 offence points x the larger fraction of the record. That exception never beats a
    quarterback with an MVP-calibre season (``MVP_CALIBRE``, 36,000 offence points) on a club at .500 or better.
    OPOY / OROY: offence points against each position's award season, x 80-100% for the club's record.
    DPOY / DROY: 10 a sack, 2 a QB hit (field 107), 20 an interception, 6 a forced fumble, 0.3 a tackle, divided by
    that season's position-group peer mean (defenders on clubs 0..31 with >= 12 games and > 0 points, shrunk with weight
    4 toward ``PEER_PRIOR``) and multiplied by ``ROLE_WEIGHT`` (revision 6: invariant to gradual stat drift across
    franchise seasons).
    All-Pro: QB, HB, FB, three WR, TE, two T, two G, C, two DE, two DT, two LB, two CB, two S, K, P (24). Defensive
    All-Pro categories compare raw ``defense_points`` directly. The first of each retail category takes its
    best-at-position slot (the honors owner records those); the other fifteen get history field 104 here (Franchise
    only, regular class). The return-man slot is cleared.
* The defensive credit (job b81-defcredit; site 0x1356F4, the simulator's commit ``FUN_001356D0`` calling the game merge
  0x135310; only simulated games reach it: the scheduled quick sim 0x10B9E0 and Game Cast 0xEC65A). A simulated game keeps
  no per-player defensive counters (the design R1 re-drew live counters that are null there: [s+0x20], [s+0x28], [s+0x30]
  in all 521 probed records); its box score, the merge and the season line all count the play log (0xE53800: 20-byte
  records; +5 the tackler, +6 the assist or the sack's second man, +0xD the interceptor of a type-4 record and the sacker
  of a type-6 record) through the walkers 0x1EBB20 / 0x1EBCA0 / 0x1EBDB0, for men whose stats object marks the four
  defensive kinds present (+0x1C, +0x24, +0x2C, +0x34 = 1.0, set by the engine when a man is first named). Before the
  commit every interception, sack (and its second man) and tackle (and assist) by a defender is drawn again among the
  defending club's fourteen defensive lineup slots (15-28) credited with the game, by the real share of each role
  (``CREDIT_SHARES``, nflverse 2021-2025 under the release roster's positions: corner, safety, linebacker, end, tackle)
  and within a role by the game's own derived ratings (0x246A80 coverage, pass rush, tackling) raised to a power per
  role and stat (``CREDIT_POWERS``) mixed with a strictly within-role top-man bonus (``CREDIT_TOP_BONUS``: revision 6b
  gives 20% of CB INT to the top coverage CB, 20% of S INT to the top coverage S, and 20% of LB tackles to the top
  tackling LB while lowering LB tackle power from 8 to 2 so widening generated LB rating spreads do not produce 200+
  tackle outliers and CB/S interception shares remain invariant across franchise years). A man named this way is marked
  present like the engine marks him. With the cornerback tackle owner installed (its season-only corner bonus at
  0x1334C3) corners take a smaller share of the drawn tackles (``CREDIT_SHARES_CB``). Counts, yards, flags, scores and
  every other player's line are unchanged; the draw has its own generator seeded from the game (week, game cell, season
  count, record count, first record), never the game's 0x48B90 stream, so the games themselves are the same as without
  it. The box score, the season line and the career agree because all three are counted from the same rewritten records.

Installed with the honors owner (one toggle; ``nfl2k5_honors.apply``). Revision 1 (the vote and All-Pro only, frozen in
``nfl2k5_awards_code_b81v1``), revision 2 (the credit with one rating power per stat, ``nfl2k5_awards_code_b81v2``),
revision 3 (its first power per role and stat, ``nfl2k5_awards_code_b81v3``), revision 4 (game-position shares,
``nfl2k5_awards_code_b81v4``), revision 5 (cross-role INT bonus and rev 5 DPOY weights, ``nfl2k5_awards_code_b81v5``)
and revision 6 (within-role top_bonus 25/25/18 and LB tackle power 2, ``nfl2k5_awards_code_b81v6``) and revision 7
(rev 6b: within-role top_bonus 20/20/20, ``nfl2k5_awards_code_b81v7``) and revision 8 (DPOY role weights DE 172 / DT
140 / LB 80 / CB 96 / S 96, zero stat-credit change, ``nfl2k5_awards_code_b81v8``) read "previous" and are upgraded in
place to revision 9 (I41a: a rookie quarterback with more interceptions than touchdown passes is no OROY candidate).
"""
from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from . import nfl2k5_awards_code as runtime
from . import nfl2k5_awards_code_b81v1 as runtime_v1
from . import nfl2k5_awards_code_b81v2 as runtime_v2
from . import nfl2k5_awards_code_b81v3 as runtime_v3
from . import nfl2k5_awards_code_b81v4 as runtime_v4
from . import nfl2k5_awards_code_b81v5 as runtime_v5
from . import nfl2k5_awards_code_b81v6 as runtime_v6
from . import nfl2k5_awards_code_b81v7 as runtime_v7
from . import nfl2k5_awards_code_b81v8 as runtime_v8
from . import nfl2k5_rdata_sites as rdata
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = space.AWARDS_OWNER
EVIDENCE = "EXPERIMENTAL"
CODE_SIZE = space.AWARDS_SIZE
CODE_VA = space.AWARDS_VA
REQUESTS = (space.AWARDS_REQUEST,)
HELP_TEXT = (
    "Season awards are voted the way they have gone in the modern NFL: the MVP is a quarterback on a winning club unless "
    "a back or receiver has a historic season (2,000 rushing yards, 26 touchdowns...) or a defender reaches a record (24 "
    "sacks or 14 interceptions) in a year without a great quarterback on a .500 club; repeat winners face some voter "
    "fatigue. Defensive Player of the Year weighs sacks, QB hits and interceptions above tackles, and the All-Pro team "
    "has 24 men in the AP shape. In simulated games interceptions, sacks and tackles are credited to corners, safeties, "
    "linebackers and linemen in the real NFL proportions, so linebackers no longer pile up interceptions and sacks.")

POSITIONS = ("QB", "K", "P", "WR", "CB", "FS", "SS", "HB", "FB", "TE", "OLB", "ILB", "C", "G", "T", "DT", "DE")
P = {name: i for i, name in enumerate(POSITIONS)}

# (label, VA, retail bytes, entry label, opcode, length): each site becomes a jmp rel32 to the entry, NOP-padded.
SITE_TABLE = (
    ("vote", 0x00116E5A, bytes.fromhex("5e5d83c41c"), "awards_vote_entry", 0xE9, 5),
    # b81 def-credit: FUN_001356D0 (the simulated game's commit) "call 0x135310", the game merge (callers 0x10B9E0, 0xEC65A)
    ("credit", 0x001356F4, bytes.fromhex("e817fcffff"), "awards_credit_entry", 0xE8, 5),
)
CREDIT_SITE = 0x001356F4
REVISION_1_SITES = ("vote",)          # the frozen vote-only page (nfl2k5_awards_code_b81v1)
CURRENT_REVISION = 9                  # rev 9 (I41a): no OROY for a rookie QB with more interceptions than TD passes
PREVIOUS_REVISIONS = (1, 2, 3, 4, 5, 6, 7, 8)  # frozen earlier pages, upgraded in place
_RUNTIMES = {1: runtime_v1, 2: runtime_v2, 3: runtime_v3, 4: runtime_v4, 5: runtime_v5, 6: runtime_v6, 7: runtime_v7,
             8: runtime_v8, CURRENT_REVISION: runtime}
_UPGRADED_FROM = {1: "revision 1 (vote only)", 2: "revision 2 (credit, one power per stat)",
                  3: "revision 3 (credit, first power per role)", 4: "revision 4 (credit, game-position shares)",
                  5: "revision 5 (credit, cross-role INT bonus and rev 5 DPOY weights)",
                  6: "revision 6 (credit, within-role top_bonus 25/25/18, LB tackle power 2, peer-ratio DPOY/DROY)",
                  7: "revision 7 (credit, rev 6b within-role top_bonus 20/20/20, rev 6 DPOY weights)",
                  8: "revision 8 (DPOY role weights DE 172 / DT 140 / LB 80 / CB 96 / S 96, before the OROY interception rule)"}
# real role shares of the drawn credit, thousandths: corner, safety, linebacker, end, tackle (the runtime's share table)
# (revision 6: exact release-roster INT reference because top_bonus is strictly within-role)
CREDIT_SHARES = {"int": (402, 382, 157, 39, 20), "sacks": (30, 41, 140, 521, 268), "tackles": (210, 225, 286, 136, 143)}
# within-role top-man share in hundredths (the runtime's top_bonus table): role -> (interceptions, sacks, tackles)
# revision 6b: CB/S INT 25 -> 20 (gentler top-back INT concentration, the DB seat-starter drift root lever) and LB
# tackles 18 -> 20 (the 2026 top-LB club share 0.382 was under the 0.39 floor; 20 lands ~0.42, leader mean ~146).
CREDIT_TOP_BONUS = {"CB": (20, 0, 0), "S": (20, 0, 0), "LB": (0, 0, 20), "DE": (0, 0, 0), "DT": (0, 0, 0)}
CREDIT_SHARES_CB = (115, 260, 328, 139, 158)    # tackles beside the cornerback tackle owner's season-only corner bonus
# within a role, weight = rating ** power (the runtime's power table): role -> (interceptions, sacks, tackles)
CREDIT_POWERS = {"CB": (2, 2, 2), "S": (2, 2, 2), "LB": (2, 8, 2), "DE": (2, 1, 1), "DT": (2, 2, 1)}
AWARD_CALL, AWARD_TAIL = 0x00116E55, 0x00116E5F     # the champions owner's call site and the honors owner's tail

# Retail routines the runtime calls or reads, pinned by SHA-256 of their retail bytes (own sites masked; the two
# neighbouring award sites are masked to retail whatever another owner put there, and checked by opcode instead).
GUARDS = (
    ("history get", 0x0014EE40, 0x1F, "fc126037b6c785bd0575f57a96d322c442e7e6786cab43d75368c4d3a4a4ccd3"),
    ("history ago", 0x0014EF20, 0x2A, "53e747dc5d477f71877fd3aadb5ab58627b629c061d4c54696d6c2d3ec4b22d3"),
    ("history set", 0x0014F430, 0x17, "c50c4461b01c36f097954be45394d9aaec9804b89a26d32584689153ecd02151"),
    ("class set", 0x0014EDB0, 0x07, "d865ebcc76568491ae0bd0c5d7759826052fed67e74abe915e831d299326bef6"),
    ("team first", 0x000C3E70, 0x10, "d2dca284a4b79a29764b40ba0a6b4917a7f7efa2a22033e1cc8f89bcc193143b"),
    ("team next", 0x000C3E80, 0x10, "5215f6bb8c45e4866d42661900f17be8b21674bcb0b5ca1c940816a6fab10319"),
    ("team count", 0x000C6430, 0x1D, "580846043b88c68576012ac8f9e52c3814120dbe5a03ab5888b16ee66f7c396f"),
    ("team by index", 0x000C4C50, 0x35, "0a2bf8745446926481a11c536ad91ebc1b719721dd961762064905f0d6901a26"),
    ("club index", 0x000C4CA0, 0x0E, "9f3b8071de1f12c085a482262b097225705a9d4b28c67c7a20a412d66c5b9ac5"),
    ("team wins", 0x000C7720, 0x30, "83c4b626588be7c7e5da821f5c997519a879a1363edf84c23e2859e5c17a3d90"),
    ("team losses", 0x000C7750, 0x30, "405d309f1add61c7e134c95d1ec455b83848e24c1c882cdb42bfacf43cffc714"),
    ("team ties", 0x000C7780, 0x30, "2481cd7485cb21874604d2e063c8f2897c951ae7efa349ec2cd4dcf181494dab"),
    ("overall", 0x00246D80, 0x0B, "b1d398b4daafb19cfa40d3752616c907d3a2b5210446b6fa137e8d034bcbeee9"),
    ("award block", 0x00116E55, 0x0F, "80b8b0b7def41097d6b4d39eb6cde77b31dec53990a3b5be583a1ada1dd559e0"),
    # b81 def-credit: the simulated commit up to the history owner's site 0x1356FF (this owner's site masked), the three
    # stat walkers whose record bytes the credit rewrites, the derived rating it weighs by and the stats-object kind getter
    ("sim commit", 0x001356D0, 0x2F, "5c92936e8dc76fae962f22fe1c77c6b36f10aa1056a6b9dc40672421e5526acd"),
    ("interception walker", 0x001EBB20, 0x17C, "b38519415e57d4e5b9a823b4b67a8243456b49e9fa388b34d86855448a9bd12b"),
    ("sack walker", 0x001EBCA0, 0x102, "8378e2fbf29f6a55f51086bc2ddc3d4b18d210c103f4e6cd0efcf50009ee6e87"),
    ("tackle walker", 0x001EBDB0, 0x149, "d49e760955862bbba714b6c9da8cdf135c6690170caf347b14e7f7150d700912"),
    ("derived rating", 0x00246A80, 0x17B, "bbad6e6c790874a3f2942f84d924f8469577b79575ee22507bd1c4470016694b"),
    ("kind values", 0x001EC8F0, 0x6C, "a0b5becb85b783f62d5c3cf0bcb9049cab25cb9a340e9bad62577c09d9594ca6"),
)
ALWAYS_RETAIL = ((AWARD_CALL, bytes.fromhex("e856f1ffff")), (AWARD_TAIL, bytes.fromhex("e95cf2ffff")))


class AwardsError(ValueError):
    """Unsupported executable, foreign or mixed installation."""


def _require(condition, message):
    if not condition:
        raise AwardsError(message)


def _runtime(revision: int):
    _require(revision in _RUNTIMES, f"unknown award page revision {revision}")
    return _RUNTIMES[revision]


def code_for(code_va: int = CODE_VA, *, revision: int = CURRENT_REVISION) -> bytes:
    """The page: the current runtime (revision 9: revision 8's peer-ratio DPOY/DROY at DE 172 / DT 140 / LB 80 / CB 96 /
    S 96, raw defensive All-Pro, within-role top-man bonuses 20/20/20 and LB tackle power 2, plus I41a's OROY rule) or a frozen earlier
    revision (1..8). Revision 9 (I41a) adds the OROY rule for rookie quarterbacks."""
    module = _runtime(revision)
    result = bytearray(module.CODE)
    for offset, kind, symbol, value in module.RELOCATIONS:
        _require(symbol == "code", "unexpected awards relocation")
        target = code_va + value + struct.unpack_from("<i", result, offset)[0]
        if kind == 2:
            target -= code_va + offset
        struct.pack_into("<I", result, offset, target & 0xFFFFFFFF)
    _require(len(result) <= CODE_SIZE, "the awards runtime exceeds its page")
    return bytes(result).ljust(CODE_SIZE, b"\xcc")


def labels(code_va: int = CODE_VA, *, revision: int = CURRENT_REVISION) -> dict[str, int]:
    module = _runtime(revision)
    return {name: code_va + offset for name, offset in module.LABELS.items()}


def sites(code_va: int = CODE_VA, *, revision: int = CURRENT_REVISION) -> list[tuple[str, int, bytes, bytes]]:
    at = labels(code_va, revision=revision)
    return [(label, va, before, bytes([opcode]) + struct.pack("<i", at[entry] - (va + 5)) + b"\x90" * (length - 5))
            for label, va, before, entry, opcode, length in SITE_TABLE
            if revision >= 2 or label in REVISION_1_SITES]


def previous_revision(payload: bytes) -> int | None:
    """1 to 8 while the page holds that frozen earlier revision exactly, else None (no state check; see owned_state)."""
    try:
        page = XbeImage(payload).read(CODE_VA, CODE_SIZE)
    except Exception:  # noqa: BLE001 - an image without the page has no earlier revision
        return None
    return next((r for r in PREVIOUS_REVISIONS if page == code_for(revision=r)), None)


def credit_site_edit(payload: bytes) -> list[tuple[int, bytes, bytes]]:
    """[(VA, retail, patched)] of the credit site while this owner reads exactly applied, else []: the history owner's
    "simulated commit tail" guard (0x1356F3) spans it and masks it back to retail."""

    try:
        state = status(payload)
        live = state == "applied" or (state == "previous" and (previous_revision(payload) or 1) >= 2)
        return [(va, before, after) for label, va, before, after in sites() if label == "credit"] if live else []
    except Exception:  # noqa: BLE001 - a foreign image simply has no credit edit to mask
        return []


def _masked(image: XbeImage, va: int, size: int) -> bytes:
    from . import nfl2k5_history_pool as history_pool
    content = bytearray(image.read(va, size))
    for _label, address, before, _after in sites():
        if va <= address and address + len(before) <= va + size:
            content[address - va:address - va + len(before)] = before
    for address, before in ALWAYS_RETAIL:
        if va <= address and address + len(before) <= va + size:
            content[address - va:address - va + len(before)] = before
    for _label, address, before, _after in history_pool.applied_sites(image):
        lo, hi = max(va, address), min(va + size, address + len(before))
        if lo < hi:
            content[lo - va:hi - va] = before[lo - address:hi - address]
    return bytes(content)


def guard_digests(payload: bytes) -> dict[str, str]:
    image = XbeImage(payload)
    return {name: hashlib.sha256(_masked(image, va, size)).hexdigest() for name, va, size, _d in GUARDS}


def _check_guards(image: XbeImage) -> None:
    for name, va, size, digest in GUARDS:
        _require(hashlib.sha256(_masked(image, va, size)).hexdigest() == digest,
                 f"foreign awards dependency: {name} ({va:#x})")
    _require(image.read(AWARD_CALL, 1)[0] == 0xE8 and image.read(AWARD_TAIL, 1)[0] == 0xE9,
             "foreign award block call or tail")


def allocations(payload: bytes) -> dict[str, dict]:
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER] if space.status(payload) == "applied" else []
    if not rows:
        return {}
    _require(len(rows) == 1 and rows[0]["kind"] == "code" and (rows[0]["va"], rows[0]["size"]) == (CODE_VA, CODE_SIZE),
             "foreign awards allocation")
    return {"code": rows[0]}


def owned_state(payload: bytes):
    """-> ("retail" | "previous" | "applied", allocations | None); anything else raises. "previous" is revision 1 (the
    vote-only page of the beta 81 integration builds before job b81-defcredit), revision 2 (that job's first credit, one
    rating power per stat, in its pilot and panel builds), revision 3 (its first power per role, pilot 4), revision 4
    (game-position shares, the scout panel) or revision 5 (cross-role INT bonus and rev 5 DPOY weights, the preview
    panel); ``install`` upgrades any of them in place."""

    _require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
    image = XbeImage(payload)
    _check_guards(image)
    found = allocations(payload)
    edits = sites()
    if not found or image.read(CODE_VA, CODE_SIZE) == b"\xcc" * CODE_SIZE:
        _require(rdata.status(payload, edits) == "retail", "awards sites changed without the owner's code")
        return "retail", (found or None)
    page = image.read(CODE_VA, CODE_SIZE)
    if page == code_for(revision=1):
        _require(rdata.status(payload, sites(revision=1)) == "applied", "mixed awards sites (revision 1)")
        _require(rdata.status(payload, [e for e in edits if e[0] == "credit"]) == "retail",
                 "the credit site is changed beside a revision 1 page")
        return "previous", found
    for revision in PREVIOUS_REVISIONS[1:]:
        if page == code_for(revision=revision):
            _require(rdata.status(payload, sites(revision=revision)) == "applied", f"mixed awards sites (revision {revision})")
            return "previous", found
    _require(page == code_for(), "foreign awards code")
    _require(rdata.status(payload, edits) == "applied", "mixed awards sites")
    return "applied", found


def status(payload: bytes) -> str:
    try:
        return owned_state(payload)[0]
    except (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError):
        return "foreign"


def applied_sites(image) -> list[tuple[str, int, bytes, bytes]]:
    """This owner's site edits while it reads exactly applied (or those of the earlier revision it reads as previous),
    else []: the honors owner (its 'season awards' guard spans 0x116E5A) masks them back to retail."""

    data = image.data if isinstance(image, XbeImage) else image
    try:
        state = status(data)
        if state == "previous":
            return sites(revision=previous_revision(data))
        return sites() if state == "applied" else []
    except Exception:  # noqa: BLE001 - a foreign image simply has no awards edits to mask
        return []


def read_settings(payload: bytes) -> dict:
    state = status(payload)
    voted = state in ("applied", "previous")
    return {"status": state, "awards_vote": voted, "all_pro_size": ALL_PRO_SIZE if voted else None,
            "defensive_credit": state == "applied" or (state == "previous" and (previous_revision(payload) or 1) >= 2),
            **({"needs_update": True} if state == "previous" else {})}


def reservations(payload: bytes) -> list[dict]:
    rows = [r for r in space.reservations(payload) if r["owner"] == OWNER]
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + len(before)), size=len(before),
                        basis="pinned live " + label + "; not a cave") for label, va, before, _after in sites()]


def install(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Reserve the fixed page if needed, fill it and patch the vote site. Idempotent."""

    state, found = owned_state(payload)
    common = {"owner": OWNER, "experimental": True, "code_bytes": len(runtime.CODE), "owner_bytes": CODE_SIZE}
    if state == "applied":
        return payload, {**common, "already_applied": True, "changed_bytes": 0}
    before = payload
    if state == "previous":       # an earlier revision in place: same page, same site bytes (revision 1: the credit site is added)
        revision = previous_revision(payload)
        _require(revision in PREVIOUS_REVISIONS, "awards upgrade: unknown earlier revision")
        _require(all(a == b for a, b in zip(sites(revision=revision), sites())), "awards upgrade: site bytes moved")
        upgraded, code_receipt = space.install_code(payload, OWNER, code_for(), previous=code_for(revision=revision))
        if revision == 1:
            result, site_receipt = rdata.apply(upgraded, [e for e in sites() if e[0] == "credit"], OWNER)
        else:
            result, site_receipt = upgraded, {}
        _require(status(result) == "applied", "awards upgrade postcondition failed")
        return result, {**common, **site_receipt, "already_applied": False,
                        "upgraded_from": _UPGRADED_FROM[revision],
                        "code_install": code_receipt, "code_va": hex(CODE_VA),
                        "changed_bytes": sum(a != b for a, b in zip(before, result)) + abs(len(result) - len(before)),
                        "sites": [{"label": label, "va": hex(va), "size": len(b)} for label, va, b, _a in sites()],
                        "before_sha256": hashlib.sha256(before).hexdigest(),
                        "after_sha256": hashlib.sha256(result).hexdigest()}
    if not found:
        if space.status(payload) == "retail":
            payload, _ = space.apply(payload, REQUESTS, scaleout=True)
        else:
            payload, _ = space.extend_scaleout(payload, REQUESTS)
    _require(bool(allocations(payload)), "reserve the awards page first")
    installed, code_receipt = space.install_code(payload, OWNER, code_for())
    result, site_receipt = rdata.apply(installed, sites(), OWNER)
    _require(status(result) == "applied", "awards postcondition failed")
    return result, {**common, **site_receipt, "already_applied": False, "code_install": code_receipt,
                    "code_va": hex(CODE_VA), "changed_bytes": sum(a != b for a, b in zip(before, result))
                    + abs(len(result) - len(before)),
                    "sites": [{"label": label, "va": hex(va), "size": len(b)} for label, va, b, _a in sites()],
                    "before_sha256": hashlib.sha256(before).hexdigest(),
                    "after_sha256": hashlib.sha256(result).hexdigest()}


apply = install


# ---- the rule on plain data (the native runtime's twin) -------------------------------------------------------------
OPOY_REF = {P["QB"]: 460, P["WR"]: 315, P["HB"]: 355, P["TE"]: 310}          # offence points of an award season
OROY_REF = {P["QB"]: 250, P["WR"]: 300, P["HB"]: 355, P["TE"]: 300}
# revision 8: within-season peer-ratio DPOY/DROY weights and shrunk peer priors (runtime.c role_weight, peer_prior)
ROLE_WEIGHT = {P["CB"]: 96, P["FS"]: 96, P["SS"]: 96, P["OLB"]: 80, P["ILB"]: 80, P["DT"]: 140, P["DE"]: 172}
PEER_GROUPS = ("DE", "DT", "LB", "CB", "S")
PEER_PRIOR = {"DE": 1842, "DT": 1096, "LB": 599, "CB": 565, "S": 660}
PEER_PRIOR_WEIGHT = 4
PEER_MIN_GAMES = 12
OFFENSE = frozenset(P[n] for n in ("QB", "HB", "FB", "WR", "TE"))
DEFENSE = frozenset(ROLE_WEIGHT)
NOT_VOTED = frozenset(P[n] for n in ("K", "P", "C", "G", "T"))
HISTORIC = {"rush_yds": 2000, "scrimmage": 2400, "touchdowns": 26, "rec_yds": 1950}
RECORD = {"sacks2": 46, "def_int": 14}          # 23 sacks (2025), 14 interceptions (1952); the gate is 24 sacks / 14 INT
DEFENSIVE_MVP_POINTS = 28000                    # a record-level season counts as 280 offence points
# An MVP-calibre quarterback season (offence points, hundredths). No non-quarterback has won the MVP in a season with one
# since 1999: the best quarterbacks of the non-QB MVP seasons (2000, 2005, 2006, 2012) scored 26,784..35,010; the real QB
# MVPs 25,218..42,198 (median 35,614; nflverse). Owner: a non-QB can win "but not when a qb plays like that ... plus team
# success": with such a quarterback on a club at .500 or better, the backs' and defenders' exception cannot win.
MVP_CALIBRE = 36000
FATIGUE = (15, 8, 30)                           # last season's MVP, each other MVP in the four before, cap (percent)
ALL_PRO = (("QB", 1), ("HB", 1), ("FB", 1), ("WR", 3), ("TE", 1), ("T", 2), ("G", 2), ("C", 1), ("DE", 2), ("DT", 2),
           ("LB", 2), ("CB", 2), ("S", 2), ("K", 1), ("P", 1))
ALL_PRO_SIZE = sum(n for _c, n in ALL_PRO)
AP_CATEGORY = {P["QB"]: "QB", P["K"]: "K", P["P"]: "P", P["WR"]: "WR", P["CB"]: "CB", P["FS"]: "S", P["SS"]: "S",
               P["HB"]: "HB", P["FB"]: "FB", P["TE"]: "TE", P["OLB"]: "LB", P["ILB"]: "LB", P["C"]: "C", P["G"]: "G",
               P["T"]: "T", P["DT"]: "DT", P["DE"]: "DE"}
RETAIL_SLOTS = ("QB", "HB", "WR", "TE", "T", "DE", "LB", "CB", "K")     # +0x5830 + 8 * i: QB RB/FB WR TE OL DL LB DB K


def _pos0(v):
    return v if v > 0 else 0


def offense_points(s) -> int:
    return _pos0(s["pass_yds"] * 4 + s["pass_td"] * 400 - s["pass_int"] * 200 + s["rush_yds"] * 10
                 + s["rush_td"] * 600 + s["rec_yds"] * 10 + s["rec"] * 50 + s["rec_td"] * 600)


def defense_points(s) -> int:
    return _pos0(s["sacks2"] * 50 + s.get("qbh", 0) * 20 + s["def_int"] * 200 + s["ff"] * 60 + s["tackles"] * 3)


def win_pct1000(rec) -> int:
    w, l, t = rec
    g = w + l + t
    return (2 * w + t) * 500 // g if g else 0


def mvp_base(s) -> int:
    pos = s["pos"]
    if pos == P["QB"]:
        return offense_points(s)
    if pos in OFFENSE:
        historic = (s["rush_yds"] >= HISTORIC["rush_yds"] or s["rush_yds"] + s["rec_yds"] >= HISTORIC["scrimmage"]
                    or s["rush_td"] + s["rec_td"] >= HISTORIC["touchdowns"] or s["rec_yds"] >= HISTORIC["rec_yds"])
        return offense_points(s) if historic else 0
    if s["sacks2"] < 48 and s["def_int"] < 14:
        return 0
    frac = max(_pos0(s["sacks2"]) * 1000 // RECORD["sacks2"], _pos0(s["def_int"]) * 1000 // RECORD["def_int"])
    return DEFENSIVE_MVP_POINTS * frac // 1000


def fatigue(mvp_ago) -> int:
    """mvp_ago: the man's MVP honor value 1, 2, 3, 4 and 5 seasons ago."""
    ago = list(mvp_ago or ()) + [0] * 5
    cut = (FATIGUE[0] if ago[0] > 0 else 0) + FATIGUE[1] * sum(1 for v in ago[1:5] if v > 0)
    return 100 - min(cut, FATIGUE[2])


def mvp_team_factor(pct, second) -> int:
    tf = 40 if pct <= 500 else 100 if pct >= 750 else 40 + (pct - 500) * 60 // 250
    return tf + (10 if pct >= second else 0)


def offense_award(s, ref, pct) -> int:
    if not ref:
        return 0
    tf = 100 if pct >= 750 else 80 if pct <= 500 else 80 + (pct - 500) * 20 // 250
    return offense_points(s) * 10 // ref * tf // 100


def oroy_award(s, pct) -> int:
    """Revision 9: a rookie quarterback with more interceptions than touchdown passes is no OROY candidate (a 1-16
    rookie with 16 TD and 19 INT cleared the 250-point reference and beat three 1,000-yard backs; every OROY
    quarterback since 1999 threw at least as many touchdown passes as interceptions)."""
    if s["pos"] == P["QB"] and s["pass_int"] > s["pass_td"]:
        return 0
    return offense_award(s, OROY_REF.get(s["pos"], 0), pct)


def defense_peer_refs(players) -> dict[str, int]:
    """Within-season peer mean defense_points per defensive group (clubs 0..31, games >= 12, dp > 0), shrunk with
    PEER_PRIOR_WEIGHT toward PEER_PRIOR (matching runtime.c pass 0 -> pass 1)."""
    sums = {g: 0 for g in PEER_GROUPS}
    cnts = {g: 0 for g in PEER_GROUPS}
    for p in players:
        if p["team"] < 32 and p["pos"] in DEFENSE:
            dp = defense_points(p)
            if dp > 0 and p.get("games", 0) >= PEER_MIN_GAMES:
                g = AP_CATEGORY[p["pos"]]
                sums[g] += dp
                cnts[g] += 1
    refs = {}
    for g in PEER_GROUPS:
        r = (PEER_PRIOR_WEIGHT * PEER_PRIOR[g] + sums[g]) // (PEER_PRIOR_WEIGHT + cnts[g])
        refs[g] = r or 1
    return refs


def defense_award(s, peer_refs) -> int:
    pos = s["pos"]
    if pos not in DEFENSE:
        return 0
    return defense_points(s) * ROLE_WEIGHT[pos] * 10 // peer_refs[AP_CATEGORY[pos]]


def all_pro_score(s, pct) -> int:
    pos, cat = s["pos"], AP_CATEGORY[s["pos"]]
    if cat == "QB":
        return offense_points(s)
    if cat in ("HB", "WR", "TE"):
        return offense_award(s, OPOY_REF.get(pos, 0), pct)
    if cat == "FB":
        return offense_points(s) + 1
    if cat in ("T", "G", "C"):
        if s.get("games", 0) < 12:
            return 0
        return _pos0(int(s.get("overall", 0.0) * 1000.0) - 10 * s.get("sacks_allowed", 0))
    if cat == "K":
        fga, fgm = s.get("fga", 0), s.get("fgm", 0)
        return _pos0(fgm) * 1000 // fga * fgm if fga >= 10 else 0
    if cat == "P":
        punts = s.get("punts", 0)
        return _pos0(s.get("punt_yds", 0)) * 100 // punts if punts >= 40 else 0
    return defense_points(s)


def second_best(records) -> int:
    """records: the first 32 clubs' (w, l, t) in index order; the second-best win percentage (1 when it is 0)."""
    best = second = 0
    for rec in records:
        pct = win_pct1000(rec)
        if pct > best:
            second, best = best, pct
        elif pct > second:
            second = pct
    return second or 1


def choose_awards(players, record, clubs=None) -> dict:
    """The native vote on plain data. ``players``: the league in the game's iteration order (club by club, the active list
    then injured reserve), mappings with ``pos`` (code), ``team`` (club index), ``yrs``, the season stats (pass_yds, pass_td,
    pass_int, rush_yds, rush_td, rec, rec_yds, rec_td, tackles, sacks2, def_int, ff, qbh) and optionally ``mvp_ago``,
    ``games``, ``overall``, ``sacks_allowed``, ``fgm``, ``fga``, ``punts``, ``punt_yds``. ``record(team) -> (w, l, t)``;
    ``clubs``: club indices 0..31 present (default: those seen). Returns {award: player or None, "all_pro": {cat: [..]}}."""

    clubs = sorted(set(p["team"] for p in players)) if clubs is None else clubs
    second = second_best([record(c) for c in clubs if c < 32])

    def best(pairs):
        pick, top = None, 0
        for pl, sc in pairs:
            if sc > top:
                pick, top = pl, sc
        return pick

    rows = [p for p in players if p["pos"] <= 16]
    voters = [p for p in rows if p["pos"] not in NOT_VOTED]

    def mvp_score(p):
        return mvp_base(p) * mvp_team_factor(win_pct1000(record(p["team"])), second) * fatigue(p.get("mvp_ago")) // 10000

    mvp_qb = best((p, mvp_score(p)) for p in voters if p["pos"] == P["QB"])
    mvp_other = best((p, mvp_score(p)) for p in voters if p["pos"] != P["QB"])
    qb_guard = any(p["pos"] == P["QB"] and mvp_base(p) >= MVP_CALIBRE and win_pct1000(record(p["team"])) >= 500
                   for p in voters)
    if mvp_other is not None and mvp_score(mvp_other) > (mvp_score(mvp_qb) if mvp_qb is not None else 0) \
            and not qb_guard:
        mvp = mvp_other
    else:
        mvp = mvp_qb if mvp_qb is not None else mvp_other
    peer_refs = defense_peer_refs(rows)
    opoy = best((p, offense_award(p, OPOY_REF.get(p["pos"], 0), win_pct1000(record(p["team"]))))
                for p in rows if p["pos"] in OFFENSE and p is not mvp)
    dpoy = best((p, defense_award(p, peer_refs)) for p in rows if p["pos"] in DEFENSE and p is not mvp)
    rookies = [p for p in rows if p.get("yrs") == 1]
    oroy = best((p, oroy_award(p, win_pct1000(record(p["team"]))))
                for p in rookies if p["pos"] in OFFENSE)
    droy = best((p, defense_award(p, peer_refs)) for p in rookies if p["pos"] in DEFENSE)
    return {"mvp": mvp, "opoy": opoy, "dpoy": dpoy, "oroy": oroy, "droy": droy, "all_pro": all_pro(rows, record)}


def all_pro(players, record) -> dict:
    """{category: [players]} in the AP shape; the native keeps the first strictly higher score and never a man twice."""
    size = dict(ALL_PRO)
    table = {c: [] for c, _n in ALL_PRO}
    for p in players:
        if p["team"] >= 32:
            continue
        cat = AP_CATEGORY[p["pos"]]
        score = all_pro_score(p, win_pct1000(record(p["team"])))
        row = table[cat]
        if any(q is p for _s, q in row) or score <= 0:
            continue
        place = next((i for i, (s, _q) in enumerate(row) if score > s), len(row))
        if place < size[cat]:
            row.insert(place, (score, p))
            del row[size[cat]:]
    return {c: [q for _s, q in table[c]] for c, _n in ALL_PRO}


__all__ = ["OWNER", "REQUESTS", "HELP_TEXT", "CODE_SIZE", "CODE_VA", "AwardsError", "code_for", "labels", "sites", "status",
           "CURRENT_REVISION", "PREVIOUS_REVISIONS", "CREDIT_POWERS", "CREDIT_TOP_BONUS", "PEER_PRIOR",
           "PEER_PRIOR_WEIGHT", "PEER_MIN_GAMES", "previous_revision", "owned_state", "applied_sites", "read_settings",
           "reservations", "install", "apply", "guard_digests", "choose_awards", "all_pro", "offense_points",
           "defense_points", "defense_peer_refs", "defense_award"]
