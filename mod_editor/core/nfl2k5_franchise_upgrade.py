"""Conservative migration of an existing 2026 SOFTDRINK franchise.

Identity pins distinguish imported players from records reused by the game's
draft generator. All changes are planned in memory and carry field receipts.
No input file is ever modified by this module.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib
from typing import Mapping

from . import nfl2k5_career_stats as cs
from . import nfl2k5_franchise_save as fs
from . import nfl2k5_save_rost as sr

SCHEMA = "nfl2k5_franchise_upgrade/v1"
BASE_YEAR = 2026
SLOT_MASK = 0x1F << 23


class UpgradeRefused(ValueError):
    """Input cannot be migrated safely without further evidence."""


def require(ok: bool, message: str) -> None:
    if not ok:
        raise UpgradeRefused(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


TEAM_EVIDENCE_SCHEMA = "nfl2k5_franchise_team_evidence/v1"


def season_stats_sha256(words, slot: int) -> str:
    """Pin regular-season counters independently of the stream's location/terminator.

    Slot bits are excluded so the experience migration does not invalidate a
    season's evidence. Duplicate counters remain part of the fingerprint.
    """
    counters = sorted(raw & 0x7FFFFF for raw in words
                      if not raw & 0x70000000 and cs.Word(raw).slot == slot
                      and cs.Word(raw).field != 87)
    return sha(b"".join(struct.pack("<I", raw) for raw in counters))


def upgrade_team_history(payload: bytes, disc_body: bytes, evidence: Mapping | None = None) -> tuple[bytes, dict]:
    """Restore missing TEAM entries without guessing from current membership.

    Pre-franchise seasons may use the current disc's identity-matched history.
    Seasons played inside this franchise require explicit, counter-pinned
    evidence. Existing teams and every stat word are preserved. Replacement
    entries use native-style insertion in the bounded pool; shared streams
    are cloned so other owners retain their exact history. Insufficient capacity refuses the entire operation.
    """
    save, roster = franchise(payload)
    disc = sr.decode(disc_body, preamble=0, reference_year=BASE_YEAR)
    by_identity = defaultdict(list)
    disc_identity = defaultdict(list)
    for player in roster.players:
        if player.pool == "primary":
            by_identity[identity(player)].append(player)
    for player in disc.players:
        if player.pool == "primary":
            disc_identity[identity(player)].append(player)
    clubs = {team.abbreviation: team.index for team in roster.teams[:32]}
    require(len(clubs) == 32 and all(clubs), "requires unique NFL club abbreviations")
    # These events can identify a club at an event, but cannot prove the
    # absence of intervening moves. The native writer wraps at 600 entries,
    # clears kinds independently, and stores event arguments rather than a
    # season/date. A draft or signing plus today's membership is insufficient.
    native_events = save.ledger_in_write_order()
    events_by_player = defaultdict(list)
    for event in native_events:
        events_by_player[event["player_index"]].append(event["index"])
    # The shipped retail history covers the seasons the retail roster already carries. It is the
    # only source for an old save whose roster is not the disc's main roster (and for a save made
    # before the TEAM fields were baked): the disc lookup below cannot match those identities.
    from . import nfl2k5_team_history as team_history
    retail_rows: dict[tuple[str, str, str], dict[int, str]] = {}
    try:
        csv_rows, _provenance = team_history.load_rows(None)
    except (OSError, ValueError):
        csv_rows = []
    for row in csv_rows:
        if row.birth is None:
            continue
        key = (team_history.normalise_name(row.first), team_history.normalise_name(row.last), str(row.birth))
        retail_rows.setdefault(key, {})[row.season] = row.team
    native_evidence = {
        "ledger_write_cursor": save.u32(save.front_office_block + fs.F_LEDGER_CURSOR),
        "ledger_boundary_cursors": list(struct.unpack_from(
            "<II", payload, save.front_office_block + fs.F_LEDGER_BOUNDARIES)),
        "ledger_capacity": fs.F_LEDGER_CAPACITY,
        "retained_events": len(native_events),
        "retained_event_kinds": dict(sorted(Counter(e["kind"] for e in native_events).items())),
        "retained_slots_full": len(native_events) == fs.F_LEDGER_CAPACITY,
        "ordered_events": native_events,
        "event_dates_available": False,
        "news_log_entries": len(save.transactions()),
        "full_season_coverage_proved": False,
        "limitation": "Native event slots can wrap or be cleared and carry no season coverage marker. "
                      "Current membership, contracts, draft events and partial highlights do not prove a whole season.",
    }

    def entries(words, field, slot):
        return [raw for raw in words if not raw & 0x70000000
                and cs.Word(raw).field == field and cs.Word(raw).slot == slot]

    explicit = {}
    if evidence is not None:
        require(isinstance(evidence, Mapping), "TEAM evidence must be an object")
        require(evidence.get("schema") == TEAM_EVIDENCE_SCHEMA, "unknown TEAM evidence schema")
        sources = evidence.get("sources", {})
        rows = evidence.get("rows")
        require(isinstance(sources, Mapping) and isinstance(rows, list), "TEAM evidence needs sources and rows")
        for row in rows:
            require(isinstance(row, Mapping) and all(isinstance(row.get(key), str) for key in
                    ("first", "last", "birth_date", "team", "source", "stats_sha256")),
                    "TEAM evidence row has missing or invalid identity/source fields")
            require(bool(row["birth_date"]), "TEAM evidence needs a birth date")
            key = row["first"], row["last"], row["birth_date"]
            matches = by_identity[key]
            require(len(matches) == 1, "TEAM evidence identity missing or ambiguous")
            player = matches[0]
            year = row.get("season")
            require(type(year) is int and BASE_YEAR <= year < roster.reference_year,
                    "TEAM evidence must describe a completed franchise season")
            slot = player.record.values["years_pro"] - (roster.reference_year - year)
            require(1 <= slot <= 31, "TEAM evidence season outside player career")
            words = roster.history_words[player.key]
            games = entries(words, 0, slot)
            require(len(games) == 1 and games[0] & 65535, "TEAM evidence needs a positive games row")
            require(row.get("stats_sha256") == season_stats_sha256(words, slot),
                    "TEAM evidence counters changed")
            require(row["team"] in clubs, "TEAM evidence club is not in this franchise")
            source = sources.get(row.get("source"), {})
            require(isinstance(source, Mapping)
                    and isinstance(source.get("description"), str) and bool(source["description"].strip())
                    and isinstance(source.get("sha256"), str)
                    and re.fullmatch("[0-9a-f]{64}", source["sha256"]) is not None,
                    "TEAM evidence needs a described, hashed source")
            target = player.key, slot
            require(target not in explicit, "duplicate TEAM evidence season")
            existing = entries(words, 87, slot)
            value = clubs[row["team"]] + 1
            require(not existing or (len(existing) == 1 and existing[0] & 65535 == value),
                    "TEAM evidence conflicts with recorded history")
            explicit[target] = value, {"kind": "supplied_evidence", "source": row["source"],
                                       "description": source["description"], "sha256": source["sha256"]}

    # Opening membership is useful as a labelled candidate for a missing
    # 2026 row, never as a played-season fact. Retained native events are
    # undated and cannot assign a trade/signing to a season or a week.
    opening_clubs = defaultdict(set)
    disc_by_offset = {p.offset: p for p in disc.players}
    for team in disc.teams[:32]:
        for offset in team.player_offsets:
            source_player = disc_by_offset.get(offset)
            if source_player is not None:
                opening_clubs[identity(source_player)].add(team.abbreviation)
    additions = defaultdict(list)
    changes, unresolved = [], []
    for player in roster.players:
        words = roster.history_words[player.key]
        slots = sorted({cs.Word(raw).slot for raw in words if not raw & 0x70000000
                        and cs.Word(raw).field == 0 and raw & 65535})
        for slot in slots:
            if entries(words, 87, slot):
                continue
            year = roster.reference_year - player.record.values["years_pro"] + slot
            # Current rows use runtime membership. Never bake today's club into
            # an unknown old season or manufacture a folded "pre" season.
            if year >= roster.reference_year or slot < 1:
                continue
            found = explicit.get((player.key, slot))
            if found is None and year < BASE_YEAR and player.pool == "primary":
                key = identity(player)
                candidates = disc_identity[key]
                if key[2] and len(by_identity[key]) == 1 and len(candidates) == 1:
                    source_player = candidates[0]
                    source_slot = source_player.record.values["years_pro"] - (BASE_YEAR - year)
                    source_words = disc.history_words[source_player.key]
                    teams = entries(source_words, 87, source_slot)
                    games = entries(source_words, 0, source_slot)
                    if (1 <= source_slot <= 31 and len(teams) == 1 and len(games) == 1 and games[0] & 65535
                            and season_stats_sha256(source_words, source_slot) == season_stats_sha256(words, slot)):
                        index = (teams[0] & 65535) - 1
                        if 0 <= index < min(32, len(disc.teams)) and disc.teams[index].abbreviation in clubs:
                            found = (clubs[disc.teams[index].abbreviation] + 1,
                                     {"kind": "disc_history", "disc_body_sha256": sha(disc_body),
                                      "source_player_index": source_player.index, "source_slot": source_slot})
                if found is None:
                    key = (team_history.normalise_name(player.first), team_history.normalise_name(player.last),
                           identity(player)[2])
                    csv_team = retail_rows.get(key, {}).get(year)
                    if csv_team:
                        try:
                            abbreviation, _note = team_history.resolve_team(csv_team, year)
                        except ValueError:
                            abbreviation = None
                        if abbreviation in clubs:
                            found = (clubs[abbreviation] + 1,
                                     {"kind": "retail_csv", "source": "nflverse retail team history",
                                      "csv_sha256": team_history.SHIPPED_CSV_SHA256})
            common = {"pool": player.pool, "index": player.index, "player": f"{player.first} {player.last}",
                      "birth_date": identity(player)[2], "season": year, "slot": slot}
            if found is None:
                event_slots = events_by_player[player.index] if player.pool == "primary" else []
                reason = ("pre_franchise_source_missing_or_mismatched" if year < BASE_YEAR else
                          "retained_events_without_season_coverage" if event_slots else
                          "no_retained_player_event_or_season_coverage")
                row = {**common, "reason": reason, "native_event_slots": event_slots}
                if year >= BASE_YEAR:
                    row["inferred"] = True
                    row["week_by_week_coverage"] = False
                    row["undated_event_clubs"] = sorted({e["team_name"] for e in native_events
                        if player.pool == "primary" and e["player_index"] == player.index and e["team_name"]})
                    key = identity(player)
                    if (year == BASE_YEAR and key[2] and len(by_identity[key]) == 1
                            and len(disc_identity[key]) == 1):
                        row["inferred_opening_clubs"] = sorted(opening_clubs[key])
                    row["note"] = "Candidates are not a dated season history; no TEAM word was written."
                unresolved.append(row)
                continue
            value, basis = found
            additions[player.key].append((slot << 23) | (87 << 16) | value)
            changes.append({**common, "field": "team_history", "before": None,
                            "after": roster.teams[value - 1].abbreviation, "basis": basis})

    out = bytearray(payload)
    masks = {}
    spans = []
    used = roster.pool_used
    pool = roster.pool
    require(pool is not None, "missing history pool")
    # Native FUN_0014e8b0 inserts a word into the used pool with memmove,
    # adjusts later player pointers, and increments +0x40. Unused native slots
    # can contain stale words after compaction; zero bytes are not required.
    # The capacity arena moves the pool by the inserted 0x54-byte records, so
    # accept the codec's own pool wherever the arena places it instead of only
    # the retail root+0x41A34 span.
    from . import nfl2k5_roster_arena as arena
    require(not additions or (pool is not None and pool >= roster.layout.root + 0x70),
            "unsupported history pool location")
    intervals = {key: (start, start + 4 * len(roster.history_words[key]))
                 for key, start in roster.history_offsets.items() if start is not None}
    insertions, clones = {}, {}
    for key, new in additions.items():
        start, stop = intervals[key]
        shared = any(other != key and left < stop and right > start
                     for other, (left, right) in intervals.items())
        if shared:
            clones[key] = tuple(new) + roster.history_words[key]
        else:
            insertions[start] = (key, tuple(new))
    needed = sum(len(new) for _, new in insertions.values()) + sum(map(len, clones.values()))
    require(used + needed <= roster.pool_capacity, "insufficient history capacity for TEAM repair")
    end = pool + (used + needed) * 4
    require(end <= arena.data_end(roster.layout), "TEAM repair exceeds roster arena")
    for table in roster.tables.values():
        if table.offset is not None and table.count and needed:
            require(end <= table.offset or pool >= table.offset + table.count * table.stride,
                    "TEAM repair would overlap a roster table")
    block = bytearray()
    cursor = pool
    targets = {}
    for start, (key, new) in sorted(insertions.items()):
        block.extend(payload[cursor:start])
        targets[key] = pool + len(block)
        block.extend(b"".join(struct.pack("<I", word) for word in new))
        cursor = start
    block.extend(payload[cursor:pool + used * 4])
    for key, words in sorted(clones.items()):
        targets[key] = pool + len(block)
        block.extend(b"".join(struct.pack("<I", word) for word in words))
    require(len(block) == (used + needed) * 4, "TEAM pool size mismatch")
    if needed:
        out[pool:end] = block
        spans.append({"field": "history_pool", "offset": pool, "size": end - pool})
        masks.update({offset: 255 for offset in range(pool, end)})
        for key, (start, _stop) in intervals.items():
            target = targets.get(key, start + sum(len(new) * 4 for at, (_, new) in insertions.items() if at <= start))
            if target != start:
                pointer = roster.by_key[key].offset + 0x2C
                struct.pack_into("<i", out, pointer, target - pointer + 1)
                masks.update({pointer + i: 255 for i in range(4)})
                spans.append({"field": "history_pointer", "pool": key[0], "index": key[1],
                              "offset": pointer, "size": 4})
        pointer = roster.layout.root + 0x40
        struct.pack_into("<I", out, pointer, used + needed)
        masks.update({pointer + i: 255 for i in range(4)})
        spans.append({"field": "history_used_count", "offset": pointer, "size": 4})
    result = bytes(out)
    proof = prove_scope(payload, result, masks)
    checked = sr.decode(result, base_year=BASE_YEAR)
    for player in roster.players:
        require(identity(checked.by_key[player.key]) == identity(player), "TEAM repair changed a player identity")
        require(checked.history_words[player.key] == tuple(additions.get(player.key, ()))
                + roster.history_words[player.key], "TEAM history read-back differs")
    require([t.abbreviation for t in checked.teams] == [t.abbreviation for t in roster.teams],
            "TEAM repair changed a club label")
    return result, {"operation": "team_history", "changes": changes, "unresolved": unresolved,
                    "unresolved_by_reason": dict(sorted(Counter(r["reason"] for r in unresolved).items())),
                    "native_evidence": native_evidence,
                    "unresolved_rows": len(unresolved), "used_before": used, "used_after": used + needed,
                    "capacity": roster.pool_capacity, "source_savegame_sha256": sha(payload),
                    "output_savegame_sha256": sha(result), "existing_history_words_preserved": True,
                    "storage_spans": spans,
                    **proof}


def identity(player: sr.Player) -> tuple[str, str, str]:
    return player.first, player.last, str(player.record.birth_date or "")


def franchise(payload: bytes) -> tuple[fs.FranchiseSave, sr.SaveRost]:
    try:
        save = fs.FranchiseSave(payload, base_year=BASE_YEAR)
        roster = sr.decode(payload, base_year=BASE_YEAR)
    except ValueError as exc:
        raise UpgradeRefused(str(exc)) from exc
    require(save.header.mode == 2 and save.header.substate != 3,
            "requires a populated native franchise, not a roster/settings/empty save")
    require(save.header.team_count == 32, "requires the 32-team NFL franchise")
    require(0 <= save.header.year_field <= 29, "unsupported franchise season index")
    return save, roster


def prove_scope(before: bytes, after: bytes, masks: Mapping[int, int]) -> dict:
    require(len(before) == len(after), "save size changed")
    changed = 0
    for offset, (a, b) in enumerate(zip(before, after)):
        if a != b:
            require((a ^ b) & ~masks.get(offset, 0) == 0,
                    f"write escaped declared field bits at {offset:#x}")
            changed += 1
    return {"outside_declared_fields_identical": True, "changed_bytes": changed}


def _club_lock_conflicts(document) -> dict[tuple, frozenset]:
    """{(club, role, position, row): its players} where two men of one of the 32 clubs hold the same depth chart lock."""
    return {(team.index, c["role"], c["position"], c["row"]):
            frozenset((document.by_offset[at].pool, document.by_offset[at].index) for at in c["players"])
            for team in document.teams if team.index < 32 for c in document.depth_lock_conflicts(team.index)}


def _added_lock_conflicts(before: Mapping[tuple, frozenset], after: Mapping[tuple, frozenset]) -> list[tuple]:
    """The locks that hold a man in ``after`` who did not share them in ``before``."""
    return [key for key, players in after.items() if not players <= before.get(key, frozenset())]


def _headless_players(document) -> dict[tuple, str]:
    """{(pool, index): name} of the men whose appearance carries the "no head" mark."""
    return {(p.pool, p.index): p.display for p in document.players if p.record.values["headless"]}


def validate_save(payload: bytes, loaded: bytes | None = None) -> dict:
    """Apply Studio's structural, ownership and depth checks without rewriting.

    Cosmetic/rating warnings remain visible. Retired position codes on inactive
    secondary templates are preserved; active NFL and reserve players must use
    the current one-pool positions. Unknown depth values are never normalized.

    ``loaded``: the save the payload was made from. Only a depth lock conflict or a headless man that it did not have is an
    error."""
    from . import nfl2k5_practice_squad as ps
    from . import nfl2k5_roster_records as rr
    save, roster = franchise(payload)
    document = rr.RosterDocument(payload, base=roster.layout.preamble,
                                 scheme="one_pool", base_year=BASE_YEAR)
    findings = rr.validate(document)
    errors = [row for row in findings if row["level"] == "error"]
    # hf812: the 2004 disc has one free agent with the "no head" mark (Carlos Joseph), so every league begun on it, or on one of
    # our discs before we cleared it, was refused for him. The mark is looks only and the update doesn't touch it: a man who
    # came with it is kept and counted, one who would get it from the update is still refused.
    headless = _headless_players(document)
    came_with = headless if loaded in (None, payload) else _headless_players(rr.RosterDocument(
        loaded, base=franchise(loaded)[1].layout.preamble, scheme="one_pool", base_year=BASE_YEAR))
    errors = [row for row in errors if row["check"] != "headless"] + [
        {"player": name, "detail": "the update would take his head away"} for key, name in headless.items() if key not in came_with]
    require(not errors, "This league was not updated, and nothing in it was changed. The Studio found a fault that the update "
                        "can't work around: " + "; ".join(f"{row['player'] or 'the roster'}: {row['detail']}" for row in errors[:3])
                        + (f"; and {len(errors) - 3} more" if len(errors) > 3 else ""))
    # b779 up2: a save the released v0.7 game wrote carries depth-lock conflicts on its exhibition squads (the v0.7
    # roster has them); the 32 clubs are still enforced, the exhibition ones are counted in the receipt.
    exhibition_conflicts = sum(len(document.depth_lock_conflicts(team.index)) for team in document.teams if team.index >= 32)
    # hf812: the game itself writes such conflicts into the 32 clubs as well. A free agent keeps his mark as kick or punt
    # returner, and a club that signs him then has two (4 of 13 leagues played by the computer). The game loads and plays them
    # fine, and the person cannot do anything about them here, so a league that came with them is updated; a conflict the
    # update itself would add is still refused.
    club_conflicts = _club_lock_conflicts(document)
    if loaded is not None:
        before = club_conflicts if loaded == payload else _club_lock_conflicts(rr.RosterDocument(
            loaded, base=franchise(loaded)[1].layout.preamble, scheme="one_pool", base_year=BASE_YEAR))
        added = _added_lock_conflicts(before, club_conflicts)
        require(not added, "conflicting depth locks would be added: "
                + ", ".join(f"{team.display} ({key[1]})" for key in added[:4] for team in document.teams if team.index == key[0]))
    reserves = ps.validate_save(payload)
    positions = Counter()
    for player in document.players:
        position = player.record.values["position"]
        require(0 <= position <= 16, f"{player.display}: position outside native range")
        positions[position] += 1
        active = any(team < 32 for team in player.teams)
        reserved = (player.pool, player.index) in document.reserve_owner
        if active or reserved:
            require(not rr.is_retired_position(position, document.scheme),
                    f"This league was not updated, and nothing in it was changed. {player.display} plays a linebacker position that "
                    "only the original 2004 game has, so the league was started on that game or on a very early SOFTDRINK disc. "
                    "The update is for leagues started on SOFTDRINK 2K28.")
    coaches = roster.tables["coaches"]
    labels = roster.tables["team_labels"]
    special_roles = []
    for team in roster.teams:
        for relative, table, field in ((0x14C, coaches, "coach"), (0x110, labels, "playbook")):
            pointer = roster.rel(team.offset + relative, size=table.stride, label=field)
            if pointer is None:
                require(team.index >= 32, f"{team.abbreviation}: null {field} reference")
                continue
            # b779 up2: the released v0.7 roster gives the two user slots (32, 33) their own book records outside
            # the label table; the pointer is already bounds-checked inside the arena by roster.rel. Clubs and
            # every other team must still point at a table record.
            if team.index in (32, 33) and field == "playbook":
                continue
            require(table.offset is not None and pointer >= table.offset
                    and (pointer - table.offset) % table.stride == 0
                    and (pointer - table.offset) // table.stride < table.count,
                    f"{team.abbreviation}: {field} reference is not a table record")
        if team.index < 32:
            roles = {name: payload[team.offset + offset]
                     for name, offset in rr.SPECIAL_TEAM_OFFSETS.items()}
            require(all(slot == 255 or slot < len(team.player_offsets) for slot in roles.values()),
                    f"{team.abbreviation}: special-teams role outside active roster")
            special_roles.append({"team": team.abbreviation, "active": len(team.player_offsets),
                                  "roles": roles})
    games = save.games()
    for game in games:
        require(0 <= game.home < fs.LEAGUE_SLOTS and 0 <= game.away < fs.LEAGUE_SLOTS,
                f"schedule ({game.row}, {game.slot}): team outside native range")
    ir = save.injured_reserve()
    require(all(0 <= entry.player_index < roster.tables["primary"].count for entry in ir),
            "injured reserve player outside primary table")
    require(document.to_body() == payload, "read-only Studio round trip changed the save")
    return {"operation": "validation", "savegame_sha256": sha(payload),
            "players": len(roster.players), "teams": len(roster.teams),
            "schedule_games": len(games), "injured_reserve_entries": len(ir),
            "position_counts": dict(sorted(positions.items())),
            "reserve_counts": {str(team): len(rows) for team, rows in reserves.items()},
            "special_roles": special_roles,
            "checks": {name: "pass" for name in (
                "arena tables and relative pointers", "player history bounds and termination",
                "team and free agent membership", "practice squad and IR ownership",
                "position range and active LB/EDGE pools", "depth lock consistency",
                "holder, returner, kicker and snapper slot bounds",
                "team coach and book record references", "schedule team references",
                "byte-identical Studio round trip")},
            "exhibition_depth_lock_conflicts_not_enforced": exhibition_conflicts,
            "club_depth_lock_conflicts_kept": len(club_conflicts),
            "headless_players_kept": sorted(headless.values()),
            "findings": findings, "changes": []}


def upgrade_years(payload: bytes, cohort: Mapping) -> tuple[bytes, dict]:
    """Repair surviving f12 identities and all their existing history slot bits.

    The cohort records the old 2026 count, before the native annual rollover.
    Require a uniform old or corrected cohort; mixed/customized experience is
    deliberately refused. A generated record at a recycled index never matches
    on index alone. Existing current-season, deleted, postseason and folded
    words keep every non-slot bit, including their terminators.
    """
    save, roster = franchise(payload)
    require(cohort.get("schema") == "nfl2k5_b77_f12_cohort/v1", "unknown experience cohort")
    require(cohort.get("columns") ==
            ["index", "first", "last", "birth_date", "old_years_pro", "basis"],
            "unknown cohort columns")
    pins = {}
    for index, first, last, birth, old, basis in cohort["records"]:
        key = first, last, birth
        require(key not in pins and type(old) is int and 0 <= old <= 30,
                "duplicate/invalid imported identity pin")
        require(basis in cohort["basis_codes"], "unknown identity source basis")
        pins[key] = (index, old, basis)
    require(len(pins) == cohort["counts"]["records"], "incomplete cohort")
    found = defaultdict(list)
    for player in roster.players:
        if player.pool == "primary" and identity(player) in pins:
            found[identity(player)].append(player)
    require(bool(found), "This league was not updated, and nothing in it was changed. It has none of SOFTDRINK 2K28's players, so it "
                         "was started on the original 2004 game. The update is for leagues started on SOFTDRINK 2K28.")
    require(all(len(players) == 1 for players in found.values()),
            "duplicate imported identity in save")
    matches = []
    states = set()
    for key, players in found.items():
        player = players[0]
        _index, old_start, basis = pins[key]
        old = old_start + save.header.year_field
        new = old + 1
        require(new <= 31, f"{player.first} {player.last}: experience exceeds supported range")
        actual = player.record.values["years_pro"]
        require(actual in (old, new),
                f"{player.first} {player.last}: years pro {actual}, expected {old} or {new}; "
                "customized/unsupported experience is not overwritten")
        states.add("old" if actual == old else "current")
        matches.append((player, old, new, basis))
    require(len(states) == 1, "mixed old/current experience: review before migrating")
    state = next(iter(states))
    match_keys = {p.key for p, *_ in matches}
    streams = sorted((start, start + len(roster.history_words[key]) * 4, key)
                     for key, start in roster.history_offsets.items() if start is not None)
    # The native game may retain shared tails after saving. No ownership proof
    # is needed for a current cohort because no history bytes will be written.
    # Keep the strict boundary for any migration that actually shifts slots.
    if state == "old":
        for left, right in zip(streams, streams[1:]):
            require(left[1] <= right[0], "shared/overlapping history ownership is unsupported")
    out = bytearray(payload)
    masks: dict[int, int] = {}
    changes = []
    word_count = honor_count = 0
    for player, old, new, basis in sorted(matches, key=lambda row: row[0].index):
        common = {"pool": player.pool, "index": player.index,
                  "player": f"{player.first} {player.last}", "birth_date": identity(player)[2]}
        words = roster.history_words[player.key]
        for word in words:
            slot = cs.Word(word).slot
            require(slot < 31 if state == "old" else slot >= 1,
                    f"{common['player']}: history slot inconsistent with experience state")
        if state == "current":
            continue
        at = player.offset + 0x25
        out[at] = (out[at] & 0xE0) | new
        masks[at] = 0x1F
        changes.append({**common, "field": "years_pro", "offset": at,
                        "mask": "0x1f", "before": old, "after": new, "basis": basis})
        start = roster.history_offsets[player.key]
        for ordinal, word in enumerate(words):
            decoded = cs.Word(word)
            after_word = word + (1 << 23)
            at = start + 4 * ordinal
            struct.pack_into("<I", out, at, after_word)
            masks[at + 2] = 0x80
            masks[at + 3] = 0x0F
            honor_count += 96 <= decoded.field <= 105
            word_count += 1
            changes.append({**common, "field": f"history[{ordinal}].slot", "offset": at,
                            "mask": "0x0f800000", "before": decoded.slot,
                            "after": decoded.slot + 1, "history_field": decoded.field,
                            "before_word": f"0x{word:08x}", "after_word": f"0x{after_word:08x}"})
    if state == "old":
        # fx1 (review r2-franchise MAJOR 1): "old" is read from years_pro against the cohort plus the header year,
        # and the Franchise page can edit that year. An old-convention save always carries slot-0 history words
        # (last season); an upgraded or new-build save has none. Without them the experience already moved, so
        # refuse (nothing is written: `out` is a private copy) rather than bump it a second time.
        require(any(cs.Word(word).slot == 0 for player, *_ in matches for word in roster.history_words[player.key]),
                "experience looks one year behind but no player has an old-convention (slot 0) history season: "
                "the franchise year was probably edited after an upgrade; nothing was changed")
    result = bytes(out)
    scope = prove_scope(payload, result, masks)
    checked = sr.decode(result, base_year=BASE_YEAR)
    for player in roster.players:
        after_player = checked.by_key[player.key]
        expected = dict(player.record.values)
        if state == "old" and player.key in match_keys:
            expected["years_pro"] += 1
            expected_words = tuple(w + (1 << 23) for w in roster.history_words[player.key])
        else:
            expected_words = roster.history_words[player.key]
        require(after_player.record.values == expected, "unexpected player-field write")
        require(checked.history_words[player.key] == expected_words, "history read-back differs")
    return result, {"schema": SCHEMA, "operation": "years", "state": state,
                    "season": save.header.display_year, "matched_players": len(matches),
                    "excluded_records": len(roster.players) - len(matches),
                    "changed_players": len(matches) if state == "old" else 0,
                    "shifted_history_words": word_count, "shifted_honors_words": honor_count,
                    "before_sha256": sha(payload), "after_sha256": sha(result),
                    **scope, "changes": changes}


def sync_playbooks(payload: bytes, disc_body: bytes,
                   resources: Mapping[int, bytes]) -> tuple[bytes, dict]:
    """Set each NFL team's combined book reference and defensive scheme.

    A native franchise stores team+110 -> an eight-byte label row; row+4 is
    the engine key for ``%s-pb.iff``. The combined resource supplies offense,
    defense and personnel packages. Per-game split-book choices are transient
    native/patch state, not fields in this franchise container. Keep the label
    row ordinal aligned with the disc as coach_ai also checks that ordinal.
    """
    from . import nfl2k5_playbook_inspector as inspector
    _save, roster = franchise(payload)
    target = sr.decode(disc_body, preamble=0, reference_year=BASE_YEAR)
    require(target.layout.version in (17, 18), "current source must be a disc ROST")
    require(len(roster.teams) >= 32 and len(target.teams) >= 32, "missing NFL teams")
    by_asset = {team.asset_id: team for team in target.teams[:32]}
    require(len(by_asset) == 32 and set(by_asset) == {t.asset_id for t in roster.teams[:32]},
            "save and current disc do not contain the same 32 NFL identities")
    saved_labels = roster.tables["team_labels"]
    source_labels = target.tables["team_labels"]
    out = bytearray(payload)
    masks: dict[int, int] = {}
    changes, teams = [], []
    for team in roster.teams[:32]:
        current = by_asset[team.asset_id]
        require(roster.u32(team.offset + 0x128) == target.u32(current.offset + 0x128) == 0,
                "custom/historic team in NFL franchise is unsupported")
        source_label = target.rel(current.offset + 0x110, size=8, label="disc playbook")
        require(source_label is not None and source_labels.offset is not None,
                "null current playbook reference")
        ordinal, remainder = divmod(source_label - source_labels.offset, 8)
        require(remainder == 0 and 0 <= ordinal < source_labels.count,
                "disc book reference is not a label record")
        require(saved_labels.offset is not None and ordinal < saved_labels.count,
                "save is missing the current playbook label")
        saved_label = saved_labels.offset + ordinal * 8
        key = target.string(source_label + 4)
        require(key and roster.string(saved_label + 4) == key,
                f"{team.abbreviation}: unknown/custom label table; cannot rewrite strings safely")
        filename = f"{key}-pb.iff"
        name_id = zlib.crc32(filename.upper().encode("utf-16-le")) & 0xFFFFFFFF
        require(name_id in resources, f"{team.abbreviation}: current disc is missing {filename}")
        raw = resources[name_id]
        book = inspector.parse_playbook_resource(raw, asset_id=filename)
        require(book.book_name == key, f"{filename}: compiled book identity differs")
        old_label = roster.rel(team.offset + 0x110, size=8, label="save playbook")
        old_key = roster.string(old_label + 4) if old_label is not None else None
        field = team.offset + 0x110
        pointer = saved_label - field + 1
        if old_label != saved_label:
            struct.pack_into("<i", out, field, pointer)
            masks.update({field + i: 0xFF for i in range(4)})
            changes.append({"team": team.abbreviation, "field": "combined_playbook_label",
                            "offset": field, "before": old_key, "after": key,
                            "before_word": roster.u32(field), "after_word": pointer & 0xFFFFFFFF})
        old_scheme = roster.u32(team.offset + 0x150)
        scheme = target.u32(current.offset + 0x150)
        require(scheme in (0, 1, 2), "current disc has an invalid defensive scheme")
        if old_scheme != scheme:
            field = team.offset + 0x150
            struct.pack_into("<I", out, field, scheme)
            masks.update({field + i: 0xFF for i in range(4)})
            changes.append({"team": team.abbreviation, "field": "defensive_scheme",
                            "offset": field, "before": old_scheme, "after": scheme})
        teams.append({"team": team.abbreviation, "asset_id": team.asset_id,
                      "book_label_index": ordinal, "offense": key, "defense": key,
                      "resource": filename, "resource_name_id": name_id,
                      "resource_sha256": sha(raw), "formations": len(book.formations),
                      "plays": len(book.plays), "scheme": scheme})
    result = bytes(out)
    scope = prove_scope(payload, result, masks)
    sr.decode(result, base_year=BASE_YEAR)
    return result, {"operation": "playbooks", "before_sha256": sha(payload),
                    "after_sha256": sha(result), "disc_roster_sha256": sha(disc_body),
                    "teams": teams, "changes": changes, **scope,
                    "storage": "combined book label and scheme; PLAY/packages come from disc",
                    "split_book_choices": "per game only; no persistent franchise field"}


#: The coach table's placeholder names: the two Create Team records and the unused one.
UNNAMED_COACHES = (("xxxxxxxxxx", "xxxxxxxxxx"), ("************************", "************************"))


def coach_rows(document) -> tuple[dict, list]:
    """The named coaches of a decoded roster: {(first, last): (table index, record offset)}, and the unnamed indexes.

    Full name is the identity (team and table order are not: a franchise may move coaches or add its own), so a repeated
    name refuses."""
    table = document.tables["coaches"]
    rows: dict = {}
    unnamed: list = []
    for index in range(table.count):
        at = table.offset + index * table.stride
        key = document.string(at), document.string(at + 4)
        if not all(key) or key in UNNAMED_COACHES:
            unnamed.append(index)
            continue
        require(key not in rows, f"duplicate coach identity {' '.join(key)}")
        rows[key] = (index, at)
    return rows, unnamed


def sync_coaches(payload: bytes, disc_body: bytes) -> tuple[bytes, dict]:
    """Copy exactly coach+18 u16 body id and coach+40 u16 portrait by full name.

    Team assignment and coach-table order are deliberately not identity keys:
    an ongoing franchise may move coaches or add its own. Unmatched coaches
    are retained and reported; duplicate named identities fail closed.

    b780-b10: the body id is the low half of the word Finn's map calls ``body``; the byte after it (+0x1A) holds the
    coach record's flags (announcer line, free Create Team record). Those belong to ``sync_coach_records``, which
    replaces them only where the franchise still has the old disc's value, so this step never writes them.
    """
    _save, roster = franchise(payload)
    target = sr.decode(disc_body, preamble=0, reference_year=BASE_YEAR)
    require(target.layout.version in (17, 18), "coach source must be a disc ROST")
    saved, unnamed = coach_rows(roster)
    current, _ = coach_rows(target)
    out = bytearray(payload)
    masks: dict[int, int] = {}
    changes, matched, unmatched = [], [], []
    for key, (index, at) in saved.items():
        if key not in current:
            unmatched.append({"index": index, "coach": " ".join(key)})
            continue
        source_index, source_at = current[key]
        matched.append({"index": index, "source_index": source_index, "coach": " ".join(key)})
        for field, relative, fmt in (("body_id", 0x18, "<H"), ("portrait_id", 0x40, "<H")):
            before = struct.unpack_from(fmt, payload, at + relative)[0]
            after = struct.unpack_from(fmt, disc_body, source_at + relative)[0]
            if before == after:
                continue
            struct.pack_into(fmt, out, at + relative, after)
            masks.update({at + relative + i: 0xFF for i in range(struct.calcsize(fmt))})
            changes.append({"coach": " ".join(key), "index": index, "source_index": source_index,
                            "field": field, "offset": at + relative, "before": before, "after": after})
    require(bool(matched), "no matching coach identities")
    result = bytes(out)
    scope = prove_scope(payload, result, masks)
    sr.decode(result, base_year=BASE_YEAR)
    return result, {"operation": "coach_sync", "before_sha256": sha(payload),
                    "after_sha256": sha(result), "disc_roster_sha256": sha(disc_body),
                    "matched": matched, "unmatched_preserved": unmatched,
                    "unnamed_preserved": unnamed, "changes": changes, **scope}


def sync_coach_pool(payload: bytes, disc_body: bytes) -> tuple[bytes, dict]:
    """b780-c6: give a franchise started before the coaching carousel the disc's hiring pool.

    The carousel hires from a checked block in the free tail of the roster's coach strings
    (``nfl2k5_coach_carousel``); a franchise keeps the roster it started with, so an older save has none and its CPU
    clubs never change coach. This copies the disc's block, byte for byte, into the same tail of the save's roster.
    A save that already has a pool keeps it (hired coaches point at its strings), and a disc without one changes
    nothing. Only the block's bytes change.
    """
    from . import nfl2k5_coach_carousel as carousel

    save_roster = franchise(payload)[1]
    disc_pool = carousel.find_pool(disc_body, carousel.OBJ_OFF)
    common = {"operation": "coach_pool", "before_sha256": sha(payload), "disc_roster_sha256": sha(disc_body)}
    if disc_pool is None:
        return payload, {**common, "after_sha256": sha(payload), "changes": [],
                         "note": "the disc has no coaching carousel hiring pool"}
    base, end = save_roster.layout.preamble, save_roster.layout.end
    root = save_roster.layout.root - base                  # 0x20 in a franchise save's roster (version 0/1)
    body = payload[base:end]
    if carousel.find_pool(body, root) is not None:
        return payload, {**common, "after_sha256": sha(payload), "changes": [],
                         "note": "the franchise already has a hiring pool; kept (its hired coaches point at it)"}
    at = disc_pool[0]
    block = disc_body[at:at + struct.unpack_from("<H", disc_body, at + 10)[0]]
    region = carousel.coach_region(body, root)
    require(region["tail_is_zero"], "the free tail of the save's coach strings holds other bytes")
    offset = root + ((region["used_end"] - root + 3) & ~3)
    require(offset + len(block) + carousel.POOL_MARGIN <= region["next_string"],
            f"the save's coach string region has {region['free']} free bytes; the pool needs {len(block)}")
    out = bytearray(payload)
    out[base + offset:base + offset + len(block)] = block
    result = bytes(out)
    found = carousel.find_pool(result[base:end], root)
    require(found is not None and found[0] == offset and len(found[1]) == len(disc_pool[1]),
            "the hiring pool does not read back from the save")
    masks = {base + offset + i: 0xFF for i in range(len(block))}
    scope = prove_scope(payload, result, masks)
    sr.decode(result, base_year=BASE_YEAR)
    return result, {**common, "after_sha256": sha(result), "pool_entries": len(disc_pool[1]),
                    "changes": [{"field": "coach_pool", "offset": base + offset, "bytes": len(block),
                                 "entries": len(disc_pool[1])}], **scope}


#: b778-hr3: the hair style is the low nibble of player record +0x0D (nfl2k5_hair_styles; Studio field hair_style)
HAIR_STYLE_OFFSET, HAIR_STYLE_MASK = 0x0D, 0x0F


def sync_hair_styles(payload: bytes, disc_body: bytes) -> tuple[bytes, dict]:
    """Copy the disc roster's hair style (record +0x0D bits 0-3) into the franchise's own players by identity.

    b778-hr3: a franchise keeps its whole roster in the save, so a franchise started before a disc had hair styles
    (every record +0x0D zero) shows stock hair on every later disc. Only players whose (first, last, birth date) is
    unique in both rosters are touched, only when the save still has style 0 and the disc has one; a style the user
    set in the franchise is kept. Bits 4-7 and every other byte stay as they are.
    """
    _save, roster = franchise(payload)
    target = sr.decode(disc_body, preamble=0, reference_year=BASE_YEAR)
    require(target.layout.version in (17, 18), "hair style source must be a disc ROST")

    def by_identity(document):
        rows: dict[tuple[str, str, str], list[sr.Player]] = defaultdict(list)
        for player in document.players:
            if player.first or player.last:
                rows[identity(player)].append(player)
        return rows

    saved, current = by_identity(roster), by_identity(target)
    out = bytearray(payload)
    masks: dict[int, int] = {}
    changes, kept, ambiguous = [], [], []
    for key, sources in current.items():
        styles = {disc_body[p.offset + HAIR_STYLE_OFFSET] & HAIR_STYLE_MASK for p in sources}
        if styles == {0} or key not in saved:
            continue
        players = saved[key]
        if len(sources) != 1 or len(players) != 1:
            ambiguous.append(" ".join(key[:2]))
            continue
        style = styles.pop()
        player = players[0]
        at = player.offset + HAIR_STYLE_OFFSET
        before = payload[at] & HAIR_STYLE_MASK
        if before == style:
            continue
        if before:
            kept.append({"player": f"{player.first} {player.last}", "kept": before, "disc": style})
            continue
        out[at] = (payload[at] & ~HAIR_STYLE_MASK & 0xFF) | style
        masks[at] = HAIR_STYLE_MASK
        changes.append({"player": f"{player.first} {player.last}", "pool": player.pool, "index": player.index,
                        "field": "hair_style", "offset": at, "before": before, "after": style})
    result = bytes(out)
    scope = prove_scope(payload, result, masks)
    sr.decode(result, base_year=BASE_YEAR)
    return result, {"operation": "hair_styles", "before_sha256": sha(payload), "after_sha256": sha(result),
                    "disc_roster_sha256": sha(disc_body), "disc_players_with_style": sum(
                        1 for p in target.players if disc_body[p.offset + HAIR_STYLE_OFFSET] & HAIR_STYLE_MASK),
                    "kept_user_styles": kept, "ambiguous_identities_skipped": sorted(set(ambiguous)),
                    "changes": changes, **scope}


# --- b778-pc2: award history for a franchise created before the honors page -------------------------------------
#: fields the retail history fold (FUN_0014EFE0, rule table 0xAA26C0) merges by MAX; every other field sums. Past
#: field 86 the retail lookup reads unrelated variables: TEAM (87) is a nonzero read (sums, and the folded row shows
#: "--" anyway) and the honors owner pins fields 96..105 to sum.
FOLD_MAX_FIELDS = frozenset((16, 17, 30, 36, 43, 44, 45, 46, 56, 73))
HONOR_FIELD_FIRST, HONOR_FIELD_LAST = 96, 105
DEAD_WORD = 0x30000000                     # deleted (bit 28) or postseason (bit 29): never live regular-season data
FOLD_BIT, END_BIT = 0x40000000, 0x80000000
TEAM_FIELD = 87
HISTORY_RESERVE = 64                       # dwords kept free after the sync (the game folds again by itself when full)
SYNC_FOLD_DEPTHS = range(15, 1, -1)        # the card shows 15 season rows, so fold the oldest seasons first


def _signed16(raw: int) -> int:
    return (raw & 0xFFFF) - (0x10000 if raw & 0x8000 else 0)


def _with_end(words) -> list[int]:
    words = [w & ~END_BIT & 0xFFFFFFFF for w in words]
    if words:
        words[-1] |= END_BIT
    return words


def fold_words(words, years_pro: int, depth: int) -> tuple[int, ...]:
    """The game's own history fold for one stream: every live regular-season word at least ``depth`` seasons old is
    merged into the season ``depth - 1`` old (sum, or max for FOLD_MAX_FIELDS, 16-bit signed as the game stores it)
    and the receiving word is flagged folded (bit 30). Deleted and postseason words, and words newer than ``depth``,
    stay as they are; the end bit stays on the last word. A stream whose merged sum would overflow a signed 16-bit
    cell is returned unfolded (the game would wrap it into a negative career total). Differentially tested against the retail code under
    Unicorn (tests/mod_editor/test_nfl2k5_franchise_honors.py)."""
    require(depth >= 2, "fold depth must be at least 2")
    words_in = list(words)
    target_slot = years_pro - depth + 1
    keep, merged = [], {}
    for raw in words:
        raw &= ~END_BIT & 0xFFFFFFFF
        word = cs.Word(raw)
        if not raw & DEAD_WORD and years_pro - word.slot >= depth and target_slot >= 0:
            merged.setdefault(word.field, []).append(raw)
        else:
            keep.append(raw)
    for field, olds in sorted(merged.items()):
        index = next((i for i, raw in enumerate(keep)
                      if not raw & DEAD_WORD and (raw >> 16) & 127 == field and (raw >> 23) & 31 == target_slot), None)
        current = _signed16(keep[index]) if index is not None else None
        values = [_signed16(raw) for raw in olds]
        if field in FOLD_MAX_FIELDS:
            result = max([0 if current is None else current] + values)
        else:
            result = sum(values) + (0 if current is None else current)
        if not -0x8000 <= result <= 0x7FFF:        # a 16-bit signed cell cannot hold the sum: leave this stream alone
            return tuple(_with_end(words_in))
        if result & 0xFFFF == 0:                  # the game's writer treats 0 as "no entry"
            if index is not None:
                del keep[index]
        elif index is None:
            keep.append((result & 0xFFFF) | (field << 16) | (target_slot << 23) | FOLD_BIT)
        else:
            keep[index] = (keep[index] & ~0xFFFF & 0xFFFFFFFF) | (result & 0xFFFF) | FOLD_BIT
    return tuple(_with_end(keep))


def _live_regular(raw: int) -> bool:
    return not raw & DEAD_WORD


def _add_honors(words, years_pro: int, season_now: int, honors) -> tuple[tuple[int, ...], list, list]:
    """-> (stream with the honors added, added [(honor, season, slot, clamped)], skipped [(honor, season, reason)]).

    ``honors`` is [(honor, season)]. A season's slot is ``years_pro - (season_now - season)``. A word already
    present for that field and slot is kept (idempotent). When the stream has a fold floor (a folded word: older
    seasons are merged into that slot) the honors at or below it are counted together: what the disc has more than the
    stream already holds down there is added to the floor slot's folded word, so a second run changes nothing.

    hf812: the count is over every word at or below the floor. The game folds a free agent one season further than it folds his
    honors, so his stream has two folded slots, with the honors on the older one and on rows of their own in between. Asked
    for the newest slot only, they looked missing, and the update gave Tyreek Hill 16 Pro Bowls instead of 8."""
    from . import nfl2k5_honors_history as hh
    words = [w & ~END_BIT & 0xFFFFFFFF for w in words]
    folded_slots = [(w >> 23) & 31 for w in words if _live_regular(w) and w & FOLD_BIT]
    floor = max(folded_slots) if folded_slots else None
    live = {((w >> 16) & 127, (w >> 23) & 31): i for i, w in enumerate(words) if _live_regular(w)}
    new, added, skipped, below = [], [], [], {}
    for honor, season in sorted(honors, key=lambda h: (h[1], h[0])):
        field = hh.FIELDS[honor]
        slot = years_pro - (season_now - season)
        if not 1 <= slot < years_pro:
            skipped.append((honor, season, f"no completed season slot (years pro {years_pro})"))
            continue
        if floor is not None and slot <= floor:
            below[field] = below.get(field, 0) + 1
            continue
        if (field, slot) in live:
            continue
        live[(field, slot)] = None
        new.append(hh.word(field, slot))
        added.append((honor, season, slot, False))
    for field, count in sorted(below.items()):
        have = sum(w & 0xFFFF for w in words if _live_regular(w) and (w >> 16) & 127 == field and (w >> 23) & 31 <= floor)
        if have >= count:
            continue
        index = live.get((field, floor))
        if index is None:
            new.append(hh.word(field, floor, count - have) | FOLD_BIT)
        else:
            words[index] = (words[index] & ~0xFFFF & 0xFFFFFFFF) | ((words[index] & 0xFFFF) + count - have) | FOLD_BIT
        added.append((hh.HONORS[field - hh.FIELD0], None, floor, True))
    new.sort(key=lambda w: ((w >> 23) & 31, (w >> 16) & 127))
    return tuple(_with_end(new + words)), added, skipped


def _drop_doubled_honors(words, years_pro: int, season_now: int, honors) -> tuple[tuple[int, ...], list]:
    """-> (stream without the awards an earlier update gave twice, [(honor, how many)]).

    hf812: up to v0.10.1 the update counted a free agent's awards again onto his newest folded row (see ``_add_honors``). What he
    won before the franchise's first season is real history and the disc has all of it, so more than that is the doubled part. It
    sits on folded rows, and only those are lowered, the newest first. A row folded up into the franchise's own seasons mixes
    both and stays as it is; so does every award the disc knows nothing of."""
    from . import nfl2k5_honors_history as hh
    words = [w & ~END_BIT & 0xFFFFFFFF for w in words]
    own = years_pro - (season_now - BASE_YEAR)                 # the slot of the franchise's first season
    real = Counter(hh.FIELDS[honor] for honor, season in honors if season < BASE_YEAR)
    dropped = []
    for field, count in sorted(real.items()):
        rows = [i for i, w in enumerate(words) if _live_regular(w) and (w >> 16) & 127 == field and (w >> 23) & 31 < own]
        surplus = total = sum(words[i] & 0xFFFF for i in rows) - count
        for i in sorted((i for i in rows if words[i] & FOLD_BIT), key=lambda i: -((words[i] >> 23) & 31)):
            if surplus <= 0:
                break
            take = min(surplus, words[i] & 0xFFFF)
            words[i] -= take
            surplus -= take
        if total > 0 and total > surplus:
            dropped.append((hh.HONORS[field - hh.FIELD0], total - max(surplus, 0)))
    if not dropped:
        return tuple(_with_end(words)), []
    honor_fields = set(hh.FIELDS.values())
    return tuple(_with_end([w for w in words if w & 0xFFFF or (w >> 16) & 127 not in honor_fields])), dropped


def _history_streams(roster) -> tuple[list, set]:
    """-> (streams [(start, stop, key)] in pool order, the keys whose words another player shares).

    The game can leave one player's stream as the tail of another's. Those words belong to both players, so
    neither is edited; every other stream is rebuilt around them."""
    streams = sorted((start, start + len(roster.history_words[key]) * 4, key)
                     for key, start in roster.history_offsets.items() if start is not None)
    shared, cluster, cluster_end = set(), [], -1
    for start, stop, key in streams:
        if cluster and start < cluster_end:
            cluster.append(key)
            cluster_end = max(cluster_end, stop)
        else:
            if len(cluster) > 1:
                shared.update(cluster)
            cluster, cluster_end = [key], stop
    if len(cluster) > 1:
        shared.update(cluster)
    return streams, shared


def _rewrite_history(payload: bytes, roster, streams, shared, new_streams, used_after: int) -> tuple[bytes, dict]:
    """Write ``new_streams`` ({player key: words}) into the saved pool, keeping unowned words and shared tails as
    they are, fixing every +0x2C pointer and the used count, and proving that nothing else changed."""
    used, pool = roster.pool_used, roster.pool
    require(pool is not None, "history pool pointer is missing")
    # hf812: behind the used part stand old words in every league the game has played on (it folds and moves the pool and clears
    # nothing). They are free: no player points there (each stream is checked below), and the game writes its own new words over
    # them. This was refused ("nonzero history slack"), so no such league could be updated.
    end = pool + max(used_after, used) * 4
    require(end <= roster.layout.end, "history rewrite exceeds the roster arena")
    for table in roster.tables.values():
        if table.offset is not None and table.count and used_after > used:
            require(end <= table.offset or pool >= table.offset + table.count * table.stride,
                    "history rewrite would overlap a roster table")
    out = bytearray(payload)
    masks: dict[int, int] = {}
    out[pool:end] = bytes(end - pool)
    masks.update({offset: 255 for offset in range(pool, end)})
    cursor, old_end, new_start, anchor = pool, pool, {}, None
    for start, stop, key in streams:
        require(start >= pool and stop <= pool + used * 4, "history stream outside the pool")
        if start < old_end:                      # a shared tail: unedited, placed relative to its owner
            require(key in shared and anchor is not None and stop <= old_end, "unexpected history overlap")
            new_start[key] = anchor[1] + (start - anchor[0])
            continue
        if start > old_end:                      # words no player points at (left by the game): carried over as they are
            out[cursor:cursor + start - old_end] = payload[old_end:start]
            cursor += start - old_end
        words = new_streams[key]
        new_start[key] = cursor
        anchor = (start, cursor)
        for word in words:
            struct.pack_into("<I", out, cursor, word)
            cursor += 4
        old_end = stop
    if old_end < pool + used * 4:
        out[cursor:cursor + pool + used * 4 - old_end] = payload[old_end:pool + used * 4]
        cursor += pool + used * 4 - old_end
    for player in sorted(roster.players, key=lambda p: p.key):     # players with no stream yet get one at the end
        words = new_streams[player.key]
        if roster.history_offsets[player.key] is None and words:
            new_start[player.key] = cursor
            for word in words:
                struct.pack_into("<I", out, cursor, word)
                cursor += 4
    for player in roster.players:
        pointer = player.offset + 0x2C
        before = payload[pointer:pointer + 4]
        if player.key in new_start:
            struct.pack_into("<i", out, pointer, new_start[player.key] - pointer + 1)
        if bytes(out[pointer:pointer + 4]) != before:
            masks.update({pointer + i: 255 for i in range(4)})
    require(cursor == pool + used_after * 4, f"history pool size mismatch {(cursor - pool) // 4} vs {used_after}")
    struct.pack_into("<I", out, roster.layout.root + 0x40, used_after)
    masks.update({roster.layout.root + 0x40 + i: 255 for i in range(4)})
    result = bytes(out)
    scope = prove_scope(payload, result, masks)
    checked = sr.decode(result, base_year=BASE_YEAR)
    for player in roster.players:
        require(identity(checked.by_key[player.key]) == identity(player), "history rewrite changed a player identity")
        require(checked.history_words[player.key] == new_streams[player.key], "history read-back differs")
    require(checked.pool_used == used_after, "history used count differs")
    return result, scope


def sync_honors(payload: bytes, disc_body: bytes) -> tuple[bytes, dict]:
    """Copy the disc roster's award history (Player Card honors page) into the franchise's own players by identity.

    b778-pc2: a franchise keeps its whole roster, career-stat pool included, in the save, so a franchise started
    before a disc carried the honors page shows "HONORS: NONE YET" for every player. The disc's honor words
    (history fields 96..105, one per honor and season) are re-slotted for the franchise's current season and added
    to the players whose (first, last, birth date) is unique in both rosters. A word the save already has is kept.
    The saved pool is usually full (the game folds old seasons whenever it runs out), so when the honors do not
    fit the oldest seasons are folded the way the game does it (``fold_words``), 15 seasons back first, only as
    deep as needed; the card's career totals do not change, and the receipt lists every folded player.
    """
    from . import nfl2k5_honors_history as hh
    save, roster = franchise(payload)
    season_now = save.header.display_year
    try:
        target = sr.decode(disc_body, preamble=0, reference_year=BASE_YEAR)
    except sr.SaveRostError as exc:
        raise UpgradeRefused(f"honors source must be a disc ROST: {exc}") from exc
    require(target.layout.version in (17, 18), "honors source must be a disc ROST")
    honor_names = {field: name for name, field in hh.FIELDS.items()}
    rows = []                      # the disc's live regular-season honor words, as (player, honor, season)
    for source in target.players:
        for raw in target.history_words[source.key]:
            field = (raw >> 16) & 127
            if field in honor_names and _live_regular(raw) and not raw & FOLD_BIT and raw & 0xFFFF:
                season = BASE_YEAR - source.record.values["years_pro"] + ((raw >> 23) & 31)
                rows.append({"first": source.first, "last": source.last,
                             "birth_date": str(source.record.birth_date or ""),
                             "honor": honor_names[field], "season": season, "value": raw & 0xFFFF, "folded": False})
    streams, shared = _history_streams(roster)
    disc_ids = Counter(identity(p) for p in target.players if p.first or p.last)
    saved = defaultdict(list)
    for player in roster.players:
        if player.first or player.last:
            saved[identity(player)].append(player)
    wanted = defaultdict(list)                # save player key -> [(honor, season)]
    ambiguous, unmatched, shared_skipped = set(), set(), set()
    for row in rows:
        if row["folded"] or not row["value"]:
            continue
        key = (row["first"], row["last"], row["birth_date"])
        players = saved.get(key, [])
        if disc_ids[key] != 1 or len(players) != 1:
            (ambiguous if players or disc_ids[key] > 1 else unmatched).add(" ".join(key[:2]))
            continue
        if players[0].key in shared:
            shared_skipped.add(f"{players[0].first} {players[0].last}")
            continue
        wanted[players[0].key].append((row["honor"], row["season"]))
    by_key = roster.by_key

    def years_pro(player):
        return player.record.values["years_pro"]

    def build(depth):
        out, folded = {}, []
        for key, words in roster.history_words.items():
            player = by_key[key]
            if depth and words and key not in shared:
                after = fold_words(words, years_pro(player), depth)
                if after != words:
                    folded.append(key)
                words = after
            out[key] = tuple(words)
        added, skipped, doubled = {}, [], {}
        for key, honors in wanted.items():
            player = by_key[key]
            words, dropped = _drop_doubled_honors(out[key], years_pro(player), season_now, honors)
            if dropped:
                out[key], doubled[key] = words, dropped
            out[key], got, skip = _add_honors(out[key], years_pro(player), season_now, honors)
            added[key] = got
            skipped += [(key, *item) for item in skip]
        return out, folded, added, skipped, doubled, roster.pool_used + sum(
            len(words) - len(roster.history_words[key]) for key, words in out.items())

    capacity = roster.pool_capacity
    chosen = None
    for depth in (0, *SYNC_FOLD_DEPTHS):
        built = build(depth)
        if built[5] <= capacity - HISTORY_RESERVE:
            chosen = (depth, built)
            break
    require(chosen is not None, "the award history does not fit the history pool even after folding old seasons")
    depth, (new_streams, folded, added, skipped, doubled, used_after) = chosen
    pool, used = roster.pool, roster.pool_used
    if not any(added.values()) and not folded and not doubled:
        return payload, {"operation": "honors", "before_sha256": sha(payload), "after_sha256": sha(payload),
                         "disc_roster_sha256": sha(disc_body), "disc_honor_rows": len(rows), "matched_players": len(wanted),
                         "ambiguous_identities_skipped": sorted(ambiguous), "unmatched_identities": len(unmatched),
                         "shared_history_skipped": sorted(shared_skipped),
                         "skipped": [], "fold_depth": 0, "folded_players": [], "changes": [], "doubled_removed": [],
                         "used_before": used, "used_after": used, "capacity": capacity,
                         "outside_declared_fields_identical": True, "changed_bytes": 0}
    result, scope = _rewrite_history(payload, roster, streams, shared, new_streams, used_after)
    changes = []
    for key, rows_added in sorted(added.items()):
        player = by_key[key]
        for honor, season, slot, clamped in rows_added:
            changes.append({"pool": player.pool, "index": player.index, "player": f"{player.first} {player.last}",
                            "field": f"honor.{honor}", "history_field": hh.FIELDS[honor], "season": season,
                            "slot": slot, "folded_floor": clamped})
    return result, {"operation": "honors", "before_sha256": sha(payload), "after_sha256": sha(result),
                    "disc_roster_sha256": sha(disc_body), "disc_honor_rows": len(rows),
                    "matched_players": len(wanted), "ambiguous_identities_skipped": sorted(ambiguous),
                    "unmatched_identities": len(unmatched), "shared_history_skipped": sorted(shared_skipped),
                    "skipped": [{"player": f"{by_key[k].first} {by_key[k].last}", "honor": h, "season": s, "reason": r}
                                for k, h, s, r in skipped],
                    "fold_depth": depth,
                    "folded_players": [f"{by_key[k].first} {by_key[k].last}" for k in folded],
                    "doubled_removed": [{"player": f"{by_key[k].first} {by_key[k].last}", "honor": honor, "count": count}
                                        for k, rows_ in sorted(doubled.items()) for honor, count in rows_],
                    "used_before": used, "used_after": used_after, "capacity": capacity, "changes": changes, **scope}


def infer_played_clubs(payload: bytes, disc_body: bytes, evidence: Mapping | None = None) -> tuple[bytes, dict]:
    """Compatibility command for the verified club step used by Upgrade.

    Older releases guessed 2026 from opening membership and wrote that guess
    as a fact into field 87. Native transactions cannot date those guesses:
    their bounded ring can wrap or be cleared and contains no season/week.
    Keep candidates in the receipt, restore only counter-pinned evidence,
    and leave missing clubs blank. Existing TEAM words are preserved.
    """
    result, receipt = upgrade_team_history(payload, disc_body, evidence)
    return result, {**receipt, "operation": "played_clubs", "season": BASE_YEAR,
                    "before_sha256": sha(payload), "after_sha256": sha(result),
                    "disc_roster_sha256": sha(disc_body), "fold_depth": 0,
                    "folded_players": [], "shared_history_skipped": []}


# --- b780-b10: a MyCareer save's inline block follows the strings it points at ----------------------------------------
def career_block_at(payload: bytes) -> int | None:
    """Offset of the 128-byte inline MyCareer block of a franchise save, or None when the save has none."""
    from . import nfl2k5_my_career_save as career
    from . import nfl2k5_player_progression as progress
    try:
        base = career.native_size(payload)
    except (career.CareerSaveError, ValueError):
        return None
    footer = progress.footer_start(payload)
    return base if (len(payload) if footer is None else footer) == base + career.SIZE else None


def rebase_career_block(before: bytes, after: bytes) -> tuple[bytes, dict]:
    """Re-point the MyCareer block of ``after`` at the strings its player's record now uses.

    The block keeps three roster-arena offsets (the player's college, first name and last name) and the game refuses the
    career when they differ from the record's own pointers (tools/mycareer_mode/runtime.c ``inline_stage``; Studio's
    ``nfl2k5_my_career_save.read``).  The arena growth and the in-place fill insert records ahead of those strings, so every
    offset past the primary table moves.  A block that read cleanly in ``before`` is rewritten with the record's new
    offsets and re-sealed; one that did not read, or a save without a block, is returned as it is, with the reason.
    """
    from . import nfl2k5_my_career_save as career
    receipt = {"career_block": False, "reason": "this save has no inline MyCareer block"}
    at_before = career_block_at(before)
    if at_before is None:
        return after, receipt
    try:
        block = career.read(before)
    except career.CareerSaveError as exc:
        return after, {"career_block": True, "rebased": False, "reason": f"the block did not read before the upgrade: {exc}"}
    at_after = career_block_at(after)
    require(at_after is not None, "the MyCareer block was lost while the roster arena changed")
    document = sr.decode(after, base_year=BASE_YEAR)
    player = document.by_key.get(("primary", career.word(block, 32)))
    require(player is not None, "the MyPlayer record is missing after the upgrade")
    root = document.layout.root
    fixed = bytearray(block)
    moved = []
    for field, stored in ((0, 44), (16, 48), (20, 52)):
        target = document.rel(player.offset + field)
        require(target is not None, "the MyPlayer record lost a name or college reference")
        value = target - root
        if value != career.word(block, stored):
            moved.append({"offset": stored, "before": career.word(block, stored), "after": value})
        struct.pack_into("<I", fixed, stored, value)
    out = bytearray(after)
    out[at_after:at_after + career.SIZE] = career.seal(bytes(fixed))
    result = bytes(out)
    career.read(result)                                        # identity included: the game's own test
    return result, {"career_block": True, "rebased": bool(moved), "references": moved, "reason": ""}


def check_career_block(before: bytes, after: bytes) -> None:
    """A MyCareer block that read cleanly before the upgrade must still read cleanly after it."""
    from . import nfl2k5_my_career_save as career
    if career_block_at(before) is None:
        return
    try:
        career.read(before)
    except career.CareerSaveError:
        return
    try:
        career.read(after)
    except career.CareerSaveError as exc:
        raise UpgradeRefused(f"the upgrade would leave the MyCareer block unreadable ({exc}); nothing was written") from exc


# b778-fa3: the 2026-10-22 free-agent depth (Kaepernick and the other verified unsigned, unretired veterans the dated
# refresh adds to the disc's free agents). A franchise keeps its own roster, so an existing franchise only gains them
# here. Nothing grows: each one fills a vacant create-player record of the save, inside the save's own arena.
FREE_AGENT_DEPTH = Path(__file__).resolve().parents[1] / "data" / "nfl2k5_free_agent_depth_2026.v1.json"
SAVE_KEEP_VACANCIES = 4          # vacant records left for Create Player / MyCareer in the franchise
DRAFT_WINDOW_END = 2324          # the native class generator's records end at 2323; never fill one
BLANK_NAME = "****************"


def free_agent_cohort(path=FREE_AGENT_DEPTH) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    require(data.get("schema") == "nfl2k5.free_agent_depth.v1", "unknown free-agent depth data")
    return [{"name": p["name"], "identity": (p["first"], p["last"], p["birth_date"])} for p in data["players"]]


DEPTH_SEASONS = 8          # a grown franchise with none of the depth players left: until here it never had them, later they retired


def _depth_retired_here(year: int, present: int, cohort: int, grown: bool) -> bool:
    """hf812: are the depth players this franchise lacks men who retired in it?

    ``grown``: the save had the larger roster arena before this update. The depth players came with that arena, so a save of
    the original size never had them, in any year. Of the others, a franchise started with them keeps all 533 until its first
    offseason; real leagues still had 425 and 427 after one completed season, 323 after two and 233 after three, a quarter
    fewer each year, which reaches a twentieth after about ten. More than that present means it had them and the rest retired.
    Fewer means a save the game itself enlarged without adding them, or a very long league: the years decide."""
    if not grown or year <= 0:
        return False
    return present * 20 > cohort or year > DEPTH_SEASONS


def _save_vacancies(document, payload) -> list:
    """Vacant create records the native importer/creator would take (flags & 5 == 1, unowned, unlisted), outside the
    draft generator's window, with their own two blank name buffers."""
    listed = set(document.free_agents)
    rows = []
    for player in document.by_pool("primary"):
        if (payload[player.offset + 8] & 5 != 1 or player.group != "pool" or player.teams
                or player.offset in listed or (player.pool, player.index) in document.reserve_owner
                or player.index < DRAFT_WINDOW_END or not player.first == player.last == BLANK_NAME):
            continue
        targets = [document._pointer_target(player.offset, key) for key in ("first_name_pointer", "last_name_pointer")]
        if all(document.name_refs.get(t) == 1 for t in targets) and targets[0] != targets[1]:
            rows.append(player)
    return rows


def sync_free_agents(payload: bytes, disc_body: bytes, *, keep: int = SAVE_KEEP_VACANCIES,
                     cohort: list | None = None, strict: bool = False) -> tuple[bytes, dict]:
    """Add the disc's free-agent depth players that this franchise lacks to its free agents.

    Each player's record is the disc's own record for him (ratings, physicals, appearance, commentary), his
    names and college placed through the save's pools, no history, an unsigned contract, and years pro advanced by
    the franchise's completed seasons. Only players on the disc's free-agent list whose (first, last, birth date) is
    nowhere in the save are added, in the data's priority order, and only while ``keep`` vacant records remain.
    A franchise that had them from its start and has completed a season gets none: the ones it lacks retired there.
    ``strict`` (the free-agents command) refuses when none can be added for lack of room.
    """
    from . import nfl2k5_college_check as college_check
    from . import nfl2k5_roster_arena as arena
    from . import nfl2k5_roster_records as rr
    original_payload = payload
    save, roster = franchise(payload)
    was_grown = arena.is_capacity_size(roster.layout.arena_size)
    require(type(keep) is int and keep >= 0, "keep must be a non-negative record count")
    cohort = free_agent_cohort() if cohort is None else cohort
    disc = rr.RosterDocument(disc_body, scheme="one_pool", reference_year=BASE_YEAR)
    disc_layout = sr.decode(disc_body, preamble=0, reference_year=BASE_YEAR).layout
    capacity_request = arena.capacity_descriptor(disc_body, disc_layout)
    growth = None
    growth_state = ("already the disc's arena size" if capacity_request and roster.layout.arena_size >= disc_layout.arena_size
                    else "the disc has no larger arena")
    if capacity_request and roster.layout.arena_size < disc_layout.arena_size:
        # b779 ag1: the disc's appended records are create vacancies (the dated free agents went into them) and free
        # draft-class records (flags 0); a retail save takes as many vacancies as the disc made and the class records
        # that fit, a beta-78 capacity save (0xB0000, with its descriptor) keeps its vacancies and gains class records.
        # A grown save the game itself migrated (no descriptor) and a 16-reserve save are left at their size.
        legacy_capacity = arena.is_capacity_size(roster.layout.arena_size)
        grow = ((roster.overflow is None and not legacy_capacity)
                or (legacy_capacity and arena.capacity_descriptor(payload, roster.layout) is not None))
        require(grow or legacy_capacity, "capacity migration does not compose with a 16-reserve save")
        growth_state = ("kept its size: this save was migrated by the game and has no growth descriptor"
                        if not grow else growth_state)
        if grow:
            growth_state = "grown"
            vacancies = capacity_request[0] - arena.capacity_class_count(disc_body, disc_layout)
            migrated, migration = arena.migrate(payload, reserves_16=False, capacity_records=vacancies,
                                                class_records=None)
            growth = {"arena_size_before": roster.layout.arena_size, "arena_size_after": disc_layout.arena_size,
                      "records": migration["capacity_records"], "vacancy_records": migration.get("vacancy_records"),
                      "class_records": migration.get("class_records"),
                      "file_growth": len(migrated) - len(payload), "migration": migration}
            payload, career_receipt = rebase_career_block(original_payload, migrated)
            growth["career"] = career_receipt
            save, roster = franchise(payload)
    elif (capacity_request and arena.is_capacity_size(roster.layout.arena_size)
          and roster.layout.arena_size == disc_layout.arena_size):
        # b780 b10 ("Upgrade before the first save" trap): the v0.8 game moves a v0.7 save to this arena the first time
        # it saves it but adds none of the draft-class records. They go into the arena's own spare bytes; the file
        # keeps its size. A save that already has them, or has no free class record to copy, is left as it is.
        filled, migration = arena.fill_class_records(payload)
        if migration.get("already_applied"):
            growth_state = ("already the disc's arena size" if not migration.get("reason") else
                            "already the disc's arena size; no records added: " + migration["reason"])
        else:
            growth_state = "filled in place"
            growth = {"arena_size_before": roster.layout.arena_size, "arena_size_after": disc_layout.arena_size,
                      "records": migration["capacity_records"], "vacancy_records": 0,
                      "class_records": migration.get("class_records"), "file_growth": len(filled) - len(payload),
                      "in_place": True, "migration": migration}
            payload, career_receipt = rebase_career_block(original_payload, filled)
            growth["career"] = career_receipt
            save, roster = franchise(payload)
    document = rr.RosterDocument(payload, base=roster.layout.preamble, scheme="one_pool", base_year=BASE_YEAR)
    require(document.free_agent_list is not None, "the franchise has no free-agent list")
    base_payload = payload

    def key(player):
        return player.first, player.last, str(player.record.birth_date)
    in_save = {key(p) for p in document.players if p.first != BLANK_NAME}
    disc_free = defaultdict(list)
    for offset in disc.free_agents:
        disc_free[key(disc.by_offset[offset])].append(disc.by_offset[offset])
    wanted, already, absent = [], [], []
    for row in cohort:
        identity = tuple(row["identity"])
        if identity in in_save:
            already.append(row["name"])
        elif len(disc_free.get(identity, ())) != 1:
            absent.append(row["name"])
        else:
            wanted.append((row["name"], disc_free[identity][0]))
    # hf812: a league that turned a year got the men who had retired in it back (105 of them, as free agents with the disc's
    # ratings and no history), and they filled the records kept for Create Player
    retired = []
    if _depth_retired_here(save.header.year_field, len(already), len(cohort), was_grown):
        retired, wanted = [name for name, _ in wanted], []
    vacant = _save_vacancies(document, payload)
    room = max(0, len(vacant) - keep)
    room = min(room, document.free_agent_capacity - len(document.free_agents))
    chosen, left = wanted[:room], [name for name, _ in wanted[room:]]
    require(not (strict and wanted and not chosen),
            f"this franchise has {len(vacant)} vacant player records and keeps {keep} for Create Player; "
            f"no room for the {len(wanted)} new free agents")
    year = save.header.year_field
    pointer_bytes = {rr.FIELD_BY_NAME[name].offset for name in rr.POINTER_FIELDS}
    changes, spans = [], []
    for (name, source), target in zip(chosen, sorted(vacant, key=lambda p: -p.index)):
        raw = bytearray(disc_body[source.offset:source.offset + rr.PLAYER_SIZE])
        for at in pointer_bytes:
            raw[at:at + 4] = bytes(4)
        record = rr.PlayerRecord.decode(bytes(raw), scheme="one_pool", reference_year=BASE_YEAR)
        require(all(record.values[f] == 0 for f in ("contract_value", "contract_length", "contract_remaining")),
                f"{name}: the disc record is not an unsigned free agent")
        for field in ("first_name_pointer", "last_name_pointer"):
            record.values[field] = target.record.values[field]
        before_years = record.values["years_pro"]
        record.set("years_pro", min(31, before_years + year))
        target.record = record
        document.set_name(target, "first", source.first)
        document.set_name(target, "last", source.last)
        document.set_college(target, college_check.resolve_index(document.colleges, source.college))
        document.free_agents.append(target.offset)
        spans.append((target.offset, target.offset + rr.PLAYER_SIZE))
        changes.append({"player": name, "pool": target.pool, "index": target.index, "field": "new_free_agent",
                        "disc_index": source.index, "years_pro": [before_years, record.values["years_pro"]],
                        "college": document.colleges[target.college_index] if target.college_index is not None else ""})
    document._reindex_membership()
    result = document.to_body(normalise_commentary=False) if chosen else bytes(base_payload)
    require(len(result) == len(base_payload), "save size changed after the arena migration")
    # Scope: the filled records, the player-name pool, the free-agent pointers and their count; nothing else.
    lo, hi = document.names.start, document.names.end
    fa_start = document.free_agent_list
    fa_end = fa_start + 4 * document.free_agent_capacity
    count_at = document.obj_base + rr.FREE_AGENT_COUNT_FIELD
    for offset, (a, b) in enumerate(zip(base_payload, result)):
        if a != b:
            require(lo <= offset < hi or fa_start <= offset < fa_end or count_at <= offset < count_at + 4
                    or any(s <= offset < e for s, e in spans), f"free-agent write escaped its scope at {offset:#x}")
    check = rr.RosterDocument(result, base=roster.layout.preamble, scheme="one_pool", base_year=BASE_YEAR)
    listed = {key(check.by_offset[o]) for o in check.free_agents}
    require(all(key(source) in listed for _name, source in chosen), "a new free agent is missing after read-back")
    sr.decode(result, base_year=BASE_YEAR)
    after_vacant = len(_save_vacancies(check, result)) if chosen else len(vacant)
    return result, {"operation": "free_agents", "before_sha256": sha(original_payload), "after_sha256": sha(result),
                    "disc_roster_sha256": sha(disc_body), "franchise_year_field": year,
                    "vacant_records_before": len(vacant), "vacant_records_after": after_vacant, "kept_for_create": keep,
                    "free_agents_before": len(document.original_free_agents), "free_agents_after": len(check.free_agents),
                    "already_in_franchise": already, "not_on_disc": absent, "no_room": left, "retired_in_this_franchise": retired,
                    "changes": changes, "outside_declared_fields_identical": True,
                    "save_arena_growth": growth, "arena_growth": growth_state,
                    "changed_bytes": sum(a != b for a, b in zip(base_payload, result))}


# --- b779-rf3: the class generator's templates (the save's own copy of the 68 secondary records) ---------------
#: For franchises that exist already (10/28). A franchise save carries its whole roster,
#: the 68 templates the draft-class generator rolls every rookie between included, so a franchise started before the
#: rf3 templates keeps the old ones. Only the template records' rating bytes are copied from the disc roster; no
#: player or generated prospect is touched, and the style channels (kicking style, power-run style, scramble) stay.
TEMPLATE_RATINGS_AT = 0x36
TEMPLATE_STYLE = ("kicking_style", "power_run_style", "scramble")


def sync_rookie_templates(payload: bytes, disc_body: bytes) -> tuple[bytes, dict]:
    """Copy the disc roster's 68 class-generator templates (rating bytes only) into the franchise's own templates."""
    from . import nfl2k5_roster_records as rr  # noqa: PLC0415
    _save, roster = franchise(payload)
    target = sr.decode(disc_body, preamble=0, reference_year=BASE_YEAR)
    require(target.layout.version in (17, 18), "template source must be a disc ROST")
    saved = [p for p in roster.players if p.pool == "secondary"]
    disc = [p for p in target.players if p.pool == "secondary"]
    require(len(saved) == len(disc) == 68, f"expected 68 templates, save {len(saved)} disc {len(disc)}")
    order = list(rr.RATING_BYTE_ORDER)
    rated = [i for i, name in enumerate(order) if name not in TEMPLATE_STYLE]
    out = bytearray(payload)
    masks: dict[int, int] = {}
    changes = []
    for index, (mine, theirs) in enumerate(zip(saved, disc)):
        position = payload[mine.offset + 0x35]
        require(position == disc_body[theirs.offset + 0x35] == index // 4,
                f"template {index}: position {position} does not match the generator's table")
        for i in rated:
            at, src = mine.offset + TEMPLATE_RATINGS_AT + i, theirs.offset + TEMPLATE_RATINGS_AT + i
            if payload[at] != disc_body[src]:
                changes.append({"template": index, "field": order[i], "offset": at, "before": payload[at],
                                "after": disc_body[src]})
                out[at] = disc_body[src]
                masks[at] = 0xFF
    result = bytes(out)
    scope = prove_scope(payload, result, masks)
    after = sr.decode(result, base_year=BASE_YEAR)
    require([(p.pool, p.index, p.offset) for p in after.players] == [(p.pool, p.index, p.offset) for p in roster.players],
            "the roster layout moved")
    return result, {"operation": "rookie_templates", "before_sha256": sha(payload), "after_sha256": sha(result),
                    "disc_roster_sha256": sha(disc_body), "templates": 68,
                    "templates_changed": len({c["template"] for c in changes}), "changes": changes, **scope}


# --- b780-b10: the champions history of an upgraded franchise -----------------------------------------------------
#: hn1 (beta 79) keeps the last 22 Super Bowls in 270 spare bytes right after the arena's reserve block, so a franchise
#: started on the v0.8 disc shows who won the real Super Bowls before it began. A franchise saved by an earlier game has
#: no block ("CHAMPIONS: NONE YET" until its next Super Bowl). The seeds come from the chosen disc, so a pack with other
#: data seeds its own; what the game recorded itself is never replaced.
FIRST_SUPER_BOWL_YEAR = 1966       # Super Bowl n is played in the year n + 1966 (the season n + 1965)


def sync_champions(payload: bytes, disc_body: bytes) -> tuple[bytes, dict]:
    """Copy the disc roster's Super Bowl history (the Player Card champions page) into the franchise's own arena.

    Writes only the 270-byte history block in the 306 spare bytes behind the arena's reserve block. A save that
    never recorded a Super Bowl takes the disc's block as it is (limited to Super Bowls that were played before this
    franchise's current season); a save the game already added seasons to keeps them and gains the older disc seasons
    that still fit the 22-season ring and whose slot is empty. A save with no reserve block (no room), a disc without
    the history, spare bytes that hold anything else, or an auxiliary tail longer than the game's own 366 bytes is
    returned unchanged with the reason in the receipt.
    """
    from . import nfl2k5_champions_history as hist
    save, roster = franchise(payload)
    block_at = save.arena_end - hist.FROM_END
    gap_at = block_at + hist.RESERVE_BLOCK
    newest_allowed = save.header.display_year - FIRST_SUPER_BOWL_YEAR
    base = {"operation": "champions", "before_sha256": sha(payload), "after_sha256": sha(payload),
            "disc_roster_sha256": sha(disc_body), "offset": gap_at, "spare_bytes": hist.FREE,
            "franchise_season": save.header.display_year, "newest_super_bowl_played": newest_allowed,
            "added": [], "kept": [], "skipped": [], "seeded": False, "changes": [],
            "outside_declared_fields_identical": True, "changed_bytes": 0, "reason": ""}

    def unchanged(reason: str) -> tuple[bytes, dict]:
        return payload, {**base, "reason": reason}

    if not hist.has_room(disc_body):
        return unchanged("the disc's roster keeps the game's own roster size, which has no room for a champions history")
    seed = disc_body[hist.gap_offset(disc_body):hist.gap_offset(disc_body) + hist.MAX_USED]
    if not hist.block_ok(seed) or not hist.read_block(seed):
        return unchanged("the disc's champions history is empty")
    if payload[block_at:block_at + 8] != hist.RESERVE_MAGIC:
        return unchanged("this save's roster file has no reserve block, so it has no room for a champions history")
    auxiliary = struct.unpack_from("<I", payload, fs.ARENA_WRAPPER + 8)[0]
    if auxiliary > hist.AUX_TAIL:
        return unchanged(f"the save's auxiliary tail is {auxiliary} bytes, longer than the {hist.AUX_TAIL} the history leaves")
    spare = payload[gap_at:gap_at + hist.FREE]
    own_size = hist.MAX_USED if spare[8] == 3 else hist.USED
    if any(spare[own_size:]):
        return unchanged("the spare bytes behind the champions history hold something else")
    own = spare[:own_size]
    try:
        merged, info = hist.merge_blocks(own if any(own) else None, seed, newest_allowed)
    except hist.ChampionsHistoryError as exc:
        return unchanged(str(exc))
    base.update({"added": info["added"], "kept": info["kept"], "skipped": [list(row) for row in info["skipped"]],
                 "seeded": info["seeded"]})
    if merged == own:
        return unchanged("the save already holds these seasons" if info["kept"] else "nothing to add")
    out = bytearray(payload)
    out[gap_at:gap_at + len(merged)] = merged
    masks = {offset: 255 for offset in range(gap_at, gap_at + len(merged))}
    result = bytes(out)
    scope = prove_scope(payload, result, masks)
    check = hist.read_block(result[gap_at:gap_at + len(merged)])
    require([row["super_bowl"] for row in check] == sorted(set(info["added"]) | set(info["kept"]), reverse=True)[:hist.RING],
            "the champions history does not read back as written")
    sr.decode(result, base_year=BASE_YEAR)
    rows = {row["super_bowl"]: row for row in check}
    changes = [{"field": "champions.season", "super_bowl": n, "season": n + 1965, "champion": rows[n]["champion"],
                "runner_up": rows[n]["runner_up"], "champion_points": rows[n]["champion_points"],
                "runner_up_points": rows[n]["runner_up_points"]} for n in info["added"] if n in rows]
    return result, {**base, "after_sha256": sha(result), "reason": "", "changes": changes,
                    "seasons_in_history": len(check), "newest_super_bowl": check[0]["super_bowl"] if check else None,
                    "storage_spans": [{"field": "champions_history", "offset": gap_at, "size": len(merged)}], **scope}


# --- b780-b10: the new build's default game settings in the franchise's own copy of the options -------------------
def sync_game_settings(payload: bytes, targets: Mapping | None) -> tuple[bytes, dict]:
    """Set Quarter Length, Sim. Quarter Length and Chop Block to what the chosen disc starts new profiles with.

    A franchise keeps its own copy of the game options (the first 0x2E0 bytes of the save) and the game copies all of it
    over the live options when it loads the franchise, so the disc's new defaults never reach a franchise saved earlier.
    Only an option that still holds the old retail value is changed; a value the player set is kept (and listed). Nothing
    outside those dwords changes. ``targets`` is ``nfl2k5_profile_defaults.build_targets`` of the disc's default.xbe.
    """
    from . import nfl2k5_profile_defaults as profile
    franchise(payload)
    state = (targets or {}).get("state", "unreadable")
    base = {"operation": "game_settings", "build_state": state, "before_sha256": sha(payload),
            "after_sha256": sha(payload), "rows": [], "changes": [], "kept": [], "reason": "",
            "outside_declared_fields_identical": True, "changed_bytes": 0}
    if state not in ("applied", "retail"):
        why = (targets or {}).get("error") or "its default.xbe is not a build this tool recognises"
        return payload, {**base, "reason": f"the disc's default game settings could not be read ({why}); nothing was changed"}
    report = profile.plan(payload, targets)
    base.update(rows=report["rows"], kept=report["kept"])
    values = profile.values_from_plan(report)
    if not values:
        return payload, {**base, "reason": ("this disc starts new profiles with the retail settings" if state == "retail"
                                            else "the franchise already has this disc's settings or its own choices")}
    result, rows = profile.edit(payload, values)
    masks = {int(row["offset"], 16) + i: 255 for row in rows for i in range(4)}
    scope = prove_scope(payload, result, masks)
    sr.decode(result, base_year=BASE_YEAR)
    return result, {**base, "after_sha256": sha(result), "changes": rows, **scope}


# --- b780-b10: the 2026 coach ratings, play-calling habits and announcer line in an upgraded franchise -----------------
#: c1-coachdata gives every head coach his own ratings, play-calling tendencies and the generic announcer line in the
#: disc's coach records. A franchise keeps its own copy of those records, so it would keep the old ones (a 2004 coach's
#: numbers under a 2026 name). This step copies them by full name, field by field, and only where the franchise still
#: holds the value the older discs had, so a value changed in the Studio or the game stays. The byte map is c1's, read from
#: the retail default.xbe and run in Unicorn (COACH_* in nfl2k5_roster_records.py on job/b780-c1-coachdata):
#: +0x1A bit 0x02 is the "no recorded name" announcer line, +0x42..+0x58 the 23 ratings, +0x59..+0xA5 the tendencies.
#: +0x83..+0x87 are the formation class weights of RUN calls and +0x88..+0x8C those of PASS calls (Finn's labels alternate
#: run and pass, which is wrong). Bytes c1 does not author (pass zones, motion, defense flag shares, height, weight) are
#: never read or written here.
COACH_FLAGS_AT, COACH_FLAG_GENERIC = 0x1A, 0x02
COACH_RATINGS_AT = 0x42
COACH_RATING_NAMES = ("overall", "offense", "rush_for", "pass_for", "defense", "pass_rush", "pass_coverage",
                      "qb", "rb", "te", "wr", "ol", "dl", "lb", "db", "special_teams", "professionalism",
                      "preparation", "conditioning", "motivation", "leadership", "discipline", "respect")
#: group -> (record offset, byte count). A distribution (the lanes, formation classes and personnel shares add up to 100)
#: is replaced whole or not at all, so a franchise never ends with half of one habit and half of another.
COACH_TENDENCY_GROUPS: dict[str, tuple[int, int]] = {
    "run_share": (0x59, 1), "run_by_score": (0x5A, 6), "run_redzone": (0x60, 1), "run_by_down_distance": (0x61, 16),
    "run_lane": (0x7E, 5), "formation_run": (0x83, 5), "formation_pass": (0x88, 5), "personnel_run": (0x8D, 11),
    "personnel_pass": (0x98, 11), "no_huddle": (0xA5, 1),
}
COACH_ANNOUNCER = ("named", "generic")
#: What the 32 head coaches' records held on every disc before the 2026 coach data (v0.8 and earlier): the values a
#: franchise started on those discs still has. Read from the released v0.8 disc's roster; its authored fields equal the
#: v0.7 disc's and a real v0.7 franchise save's (tests/mod_editor/test_b780_b10_coach_records.py).
COACH_RECORD_BASELINE = Path(__file__).resolve().parents[1] / "data" / "nfl2k5_coach_records_old_disc.v1.json"
COACH_BASELINE_SCHEMA = "nfl2k5_coach_records_old_disc/v1"


#: Hotfix 81.2: the hurry-up number (+0xA5) of every club follows the 2026 season now. These are the values the discs of beta 81
#: and 81.1 (v0.10, v0.10.1) gave, by the coach's full name as the rosters have it: a league started there still has
#: them, so they count as "the disc's own value" too. Washington's 23 made the computer hurry on every other snap.
COACH_NO_HUDDLE_81 = {
    "Mike LaFleur": 2,   # ARI: now 1
    "Dave Canales": 1,   # CAR: now 2
    "Todd Monken": 1,   # CLE: now 0
    "Matt LaFleur": 1,   # GB: now 2
    "Shane Steichen": 3,   # IND: now 0
    "Liam Coen": 2,   # JAX: now 1
    "Sean McVay": 3,   # LAR: now 1
    "Kevin O'Connell": 3,   # MIN: now 2
    "Mike Vrabel": 1,   # NE: now 0
    "Kellen Moore": 6,   # NO: now 3
    "Aaron Glenn": 1,   # NYJ: now 2
    "Nick Sirianni": 6,   # PHI: now 2
    "Mike Macdonald": 3,   # SEA: now 1
    "Robert Saleh": 1,   # TEN: now 10
    "Dan Quinn": 23,   # WAS: now 2
}


def _earlier_values(name: str, field: str) -> tuple[bytes, ...]:
    """The values a later disc than the baseline's gave this field of this coach."""
    return (bytes((COACH_NO_HUDDLE_81[name],)),) if field == "tendencies.no_huddle" and name in COACH_NO_HUDDLE_81 else ()


def coach_record_fields() -> list[tuple[str, int, int]]:
    """(field, record offset, byte count) of everything the step copies except the announcer line."""
    fields = [(f"ratings.{name}", COACH_RATINGS_AT + i, 1) for i, name in enumerate(COACH_RATING_NAMES)]
    return fields + [(f"tendencies.{name}", at, count) for name, (at, count) in COACH_TENDENCY_GROUPS.items()]


def _baseline_layout() -> dict:
    return {"ratings": list(COACH_RATING_NAMES), "tendencies": {name: count for name, (_at, count) in COACH_TENDENCY_GROUPS.items()}}


def coach_record_baseline(path=COACH_RECORD_BASELINE) -> dict:
    """The older discs' coach records by full name: {"sha256", "coaches": {(first, last): {"announcer", "fields"}}}."""
    raw = Path(path).read_bytes()
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError as exc:
        raise UpgradeRefused(f"the coach record baseline cannot be read: {exc}") from exc
    return parse_coach_record_baseline(data, sha(raw))


def parse_coach_record_baseline(data, digest: str = "") -> dict:
    """Check every shape of a baseline document and turn it into ``coach_record_baseline``'s form, so a damaged or foreign
    data file refuses instead of making the step guess."""
    require(isinstance(data, dict) and data.get("schema") == COACH_BASELINE_SCHEMA, "unknown coach record baseline data")
    require(data.get("layout") == _baseline_layout(), "the coach record baseline is for another byte layout")
    coaches: dict = {}
    for entry in data.get("coaches") or []:
        key = entry.get("first"), entry.get("last")
        require(all(isinstance(part, str) and part for part in key) and key not in coaches,
                f"coach record baseline: bad or repeated coach {key!r}")
        name = " ".join(key)
        require(entry.get("announcer") in COACH_ANNOUNCER, f"coach record baseline: {name} has an unknown announcer value")
        fields: dict[str, bytes] = {}
        ratings = entry.get("ratings")
        require(isinstance(ratings, list) and len(ratings) == len(COACH_RATING_NAMES)
                and all(type(v) is int and 0 <= v <= 255 for v in ratings), f"coach record baseline: {name} ratings are wrong")
        for rating, value in zip(COACH_RATING_NAMES, ratings):
            fields[f"ratings.{rating}"] = bytes((value,))
        tendencies = entry.get("tendencies")
        require(isinstance(tendencies, dict) and set(tendencies) == set(COACH_TENDENCY_GROUPS),
                f"coach record baseline: {name} tendencies are wrong")
        for group, (_at, count) in COACH_TENDENCY_GROUPS.items():
            values = tendencies[group]
            require(isinstance(values, list) and len(values) == count and all(type(v) is int and 0 <= v <= 255 for v in values),
                    f"coach record baseline: {name} {group} is wrong")
            fields[f"tendencies.{group}"] = bytes(values)
        coaches[key] = {"announcer": entry["announcer"], "fields": fields}
    require(bool(coaches), "the coach record baseline names no coaches")
    return {"sha256": digest, "coaches": coaches}


def coach_record_baseline_from_rost(disc_body: bytes) -> dict:
    """The data file's content for a disc roster (the released v0.8 disc's, for the committed file)."""
    target = sr.decode(disc_body, preamble=0, reference_year=BASE_YEAR)
    require(target.layout.version in (17, 18), "the coach record baseline needs a disc ROST")
    rows, _unnamed = coach_rows(target)
    coaches = []
    for (first, last), (_index, at) in sorted(rows.items(), key=lambda row: row[1][0]):
        record = disc_body[at:at + target.tables["coaches"].stride]
        fields = {name: list(record[rel:rel + size]) for name, rel, size in coach_record_fields()}
        coaches.append({"first": first, "last": last,
                        "announcer": "generic" if record[COACH_FLAGS_AT] & COACH_FLAG_GENERIC else "named",
                        "ratings": [fields[f"ratings.{name}"][0] for name in COACH_RATING_NAMES],
                        "tendencies": {name: fields[f"tendencies.{name}"] for name in COACH_TENDENCY_GROUPS}})
    return {"schema": COACH_BASELINE_SCHEMA,
            "about": ("The coach ratings, play-calling tendencies and announcer line the 32 head coaches' records held on "
                      "every disc before the 2026 coach data. Franchise > Upgrade replaces one of these values with the "
                      "new disc's only where a franchise still has exactly this value, so a change made in the Studio or "
                      "the game stays. Rebuild with coach_record_baseline_text(coach_record_baseline_from_rost(roster)) "
                      "from the roster of a disc built before the 2026 coach data."),
            "source": {"disc_roster_sha256": sha(disc_body)},
            "layout": _baseline_layout(), "coaches": coaches}


def coach_record_baseline_text(data: dict) -> str:
    """The committed file's exact text: a few header lines, then one coach per line."""
    lines = ["{"] + [f" {json.dumps(key)}: {json.dumps(data[key])}," for key in ("schema", "about", "source", "layout")]
    rows = [f"  {json.dumps(coach, separators=(', ', ': '))}" for coach in data["coaches"]]
    return "\n".join(lines + [' "coaches": [', ",\n".join(rows), " ]", "}"]) + "\n"


def sync_coach_records(payload: bytes, disc_body: bytes, baseline: Mapping | None = None) -> tuple[bytes, dict]:
    """Copy the disc's coach ratings, play-calling tendencies and announcer line into the franchise's own coach records.

    Coaches are matched by full name. Per rating, per tendency group and for the announcer line, the franchise's value is
    replaced with the disc's only when the franchise still holds the value the older discs had (the baseline); a value
    that is neither the old one nor the disc's was changed in this franchise and is kept and listed. A disc that has
    nothing new, a coach without a baseline entry, an unmatched coach and every byte outside the declared fields stay as
    they are. A second run changes nothing. ``baseline`` is ``coach_record_baseline()`` unless a test passes its own."""
    _save, roster = franchise(payload)
    target = sr.decode(disc_body, preamble=0, reference_year=BASE_YEAR)
    require(target.layout.version in (17, 18), "coach source must be a disc ROST")
    baseline = coach_record_baseline() if baseline is None else baseline
    saved, unnamed = coach_rows(roster)
    current, _ = coach_rows(target)
    fields = coach_record_fields()
    out = bytearray(payload)
    masks: dict[int, int] = {}
    changes, kept, matched, unmatched, no_baseline = [], [], [], [], []
    disc_differs = already = 0
    for key, (index, at) in saved.items():
        who = " ".join(key)
        if key not in current:
            unmatched.append({"index": index, "coach": who})
            continue
        source_index, source_at = current[key]
        matched.append({"index": index, "source_index": source_index, "coach": who})
        old = baseline["coaches"].get(key)
        if old is None:
            no_baseline.append({"index": index, "coach": who})
            continue
        for field, rel, size in fields:
            was = old["fields"][field]
            now = bytes(payload[at + rel:at + rel + size])
            new = bytes(disc_body[source_at + rel:source_at + rel + size])
            earlier = _earlier_values(who, field)
            if new == was and now not in earlier:
                continue                                # the disc has nothing new here
            disc_differs += 1
            if now == new:
                already += 1
                continue
            row = {"coach": who, "index": index, "source_index": source_index, "field": field, "offset": at + rel}
            if now == was or now in earlier:
                out[at + rel:at + rel + size] = new
                masks.update({at + rel + i: 0xFF for i in range(size)})
                changes.append({**row, "before": list(now) if size > 1 else now[0], "after": list(new) if size > 1 else new[0]})
            else:
                kept.append({**row, "franchise": list(now), "older_discs": list(was), "disc": list(new)})
        was_generic = old["announcer"] == "generic"
        now_generic = bool(payload[at + COACH_FLAGS_AT] & COACH_FLAG_GENERIC)
        new_generic = bool(disc_body[source_at + COACH_FLAGS_AT] & COACH_FLAG_GENERIC)
        if new_generic != was_generic:
            disc_differs += 1
            if now_generic == new_generic:
                already += 1
            elif now_generic == was_generic:
                out[at + COACH_FLAGS_AT] = (payload[at + COACH_FLAGS_AT] | COACH_FLAG_GENERIC if new_generic
                                            else payload[at + COACH_FLAGS_AT] & ~COACH_FLAG_GENERIC & 0xFF)
                masks[at + COACH_FLAGS_AT] = COACH_FLAG_GENERIC
                changes.append({"coach": who, "index": index, "source_index": source_index, "field": "announcer",
                                "offset": at + COACH_FLAGS_AT, "before": COACH_ANNOUNCER[now_generic],
                                "after": COACH_ANNOUNCER[new_generic]})
    require(bool(matched), "no matching coach identities")
    if changes:
        reason = ""
    elif kept:
        reason = "every value the disc would change differs from the older discs' defaults in this franchise, so all are kept"
    elif disc_differs:
        reason = "every coach already has this disc's values"
    else:
        reason = "this disc's coach records are the older discs' (it has no 2026 coach data)"
    result = bytes(out)
    scope = prove_scope(payload, result, masks)
    sr.decode(result, base_year=BASE_YEAR)
    return result, {"operation": "coach_records", "before_sha256": sha(payload), "after_sha256": sha(result),
                    "disc_roster_sha256": sha(disc_body), "baseline_sha256": baseline.get("sha256", ""),
                    "matched": matched, "unmatched_preserved": unmatched, "no_baseline_preserved": no_baseline,
                    "unnamed_preserved": unnamed, "coaches_changed": len({c["coach"] for c in changes}),
                    "fields_kept": len(kept), "already_current": already, "reason": reason,
                    "changes": changes, "kept": kept, **scope}
