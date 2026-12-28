"""The 32 player trophies belong to 32 of today's players (beta 82).

A trophy of the kind Player asks for a feat of one certain man. The game finds him by a number in his career statistics: field
0x49 holds 1 to 32, and the test after a play and after the game (0x110320, 0x110230) compares his day with the rule of that
number. The roster of 2004 carries the numbers; today's roster carried none, so nobody could win these trophies any more.

What changes, data only:
* 32 rules at 0x4F77F8 (three pairs of statistic and least value, -1 = none at all; the last word 1 = only counted at the end),
* the 32 lines of text and the pointers to them (inside the room the old lines had),
* one word in the career statistics of 32 men of the main roster. It is the man's own, so it goes with him through trades and is
  saved with MyNFL. A league saved earlier has its own copy of the roster and stays without the numbers, as it was.

A profile keeps the numbers of the trophies it has won. The new trophy of a number is close to the old one, so an old profile shows
the trophy of today in the same place.

Every word of a line is asked by its rule. "Turnovers" (0x42) is only counted for a club: for a player the game answers 0, so the
original's "no turnovers" asked nothing; here it is no interception thrown (0x16) and no fumble lost (0x10). "In first half" is not in
the table: the game's own test lets rule 30 through only in the first and second quarter (0x110398, the quarter at 0xE602C4).

Either all of it goes in or none: a disc whose roster lacks one of the men keeps the original rules and lines.
"""
from __future__ import annotations

import struct
from typing import NamedTuple

from . import nfl2k5_franchise_history as history
from . import nfl2k5_honors_history as honors
from . import nfl2k5_roster_records as records
from .nfl2k5_cave_oracle import XbeImage

OWNER = "player_trophies"
FIELD = 0x49
RULES, RULE = 0x004F77F8, 0x1C
FIRST_HALF = 30                                # the one rule with a condition of its own in the program
LINES = 0x004F8198                             # 32 pointers
POOL, POOL_END = 0x00E6EBB8, 0x00E6F6E0        # the 32 lines
ORIGINAL_SHA256 = dict(rules="b7af42aa8bc3ea7b1dda1d9274b85bd1301bdc07a119572024808de553fe77c0",
                       lines="f41e1fe1d619947152157617346f76a6dd7f6cd970771a6e2c72d8f0a42d5f81",
                       pool="29e1d9f45adb2cb8bfed5663cdf18fc28c17783986a8a7a2f4260b1be89f3f63")
SLOT = 1                                       # his first season's row, as in 2004; every man here has one
NONE = -1.0

YARDS_RECEIVING, YARDS_RUSHING, YARDS_PASSING, AFTER_CATCH = 0x4F, 0x50, 0x4C, 0x44
SPECIAL_TD, RECEIVING_TD, RUSHING_TD, PASSING_TD, TOUCHDOWNS, DEFENSIVE_TD, INTERCEPTION_TD, PUNT_TD = 0xD3, 0x3E, 0x3F, 0x40, 0xD6, 0x0A, 0x3B, 0x41
SACKS, INTERCEPTIONS, FORCED, FOR_LOSS, TACKLES, TAKEAWAYS = 0xB8, 0x17, 0x11, 0x34, 0x32, 0xDB
ATTEMPTS, THROWN_AWAY, FUMBLES_LOST, SACKED, COMPLETION, DROPS, FUMBLES, CATCHES, FIELD_GOAL = 0x23, 0x16, 0x10, 0x30, 0xBD, 0x0B, 0x0F, 0x2E, 0x1C


class TrophyError(ValueError):
    pass


def _require(ok, message):
    if not ok:
        raise TrophyError(message)


class Trophy(NamedTuple):
    first: str
    last: str
    born: str
    words: str
    rule: tuple
    at_end: bool = False


TROPHIES = (
    Trophy("Ja'Marr", "Chase", "2000-03-01", "200 receiving yards", ((YARDS_RECEIVING, 200),)),
    Trophy("Rashid", "Shaheed", "1998-08-31", "1 kick/punt return TD, 1 receiving TD", ((SPECIAL_TD, 1), (RECEIVING_TD, 1))),
    Trophy("Demario", "Davis", "1989-01-11", "1 sack, 1 interception, 1 forced fumble", ((SACKS, 1), (INTERCEPTIONS, 1), (FORCED, 1))),
    Trophy("Justin", "Herbert", "1998-03-10", "no turnovers (25 attempts min)", ((ATTEMPTS, 25), (THROWN_AWAY, NONE), (FUMBLES_LOST, NONE)), True),
    Trophy("C.J.", "Stroud", "2001-10-03", "400 passing yards, 70.0%% completion", ((YARDS_PASSING, 400), (COMPLETION, .7)), True),
    Trophy("Pat", "Surtain", "2000-04-14", "2 interceptions, 1 interception TD", ((INTERCEPTIONS, 2), (INTERCEPTION_TD, 1))),
    Trophy("Tetairoa", "McMillan", "2003-04-05", "150 receiving yards, no drops", ((YARDS_RECEIVING, 150), (DROPS, NONE)), True),
    Trophy("Jahmyr", "Gibbs", "2002-03-20", "150 rushing yards, 3 TDs", ((YARDS_RUSHING, 150), (TOUCHDOWNS, 3))),
    Trophy("Derrick", "Henry", "1994-01-04", "225 rushing yards", ((YARDS_RUSHING, 225),)),
    Trophy("Jared", "Verse", "2000-11-04", "3 tkls for loss, 2 sacks, 1 forced fumble", ((FOR_LOSS, 3), (SACKS, 2), (FORCED, 1))),
    Trophy("Jayden", "Daniels", "2000-12-18", "250 pass yds, 100 rush yds, no fumbles", ((YARDS_PASSING, 250), (YARDS_RUSHING, 100), (FUMBLES, NONE)), True),
    Trophy("KaVontae", "Turpin", "1996-08-02", "2 kick/punt return TDs", ((SPECIAL_TD, 2),)),
    Trophy("Caleb", "Williams", "2001-11-18", "never sacked (25 attempts min)", ((ATTEMPTS, 25), (SACKED, NONE)), True),
    Trophy("Cooper", "DeJean", "2003-02-09", "2 defensive TDs", ((DEFENSIVE_TD, 2),)),
    Trophy("Travis", "Etienne", "1999-01-26", "175 rushing yards, 2 TDs", ((YARDS_RUSHING, 175), (TOUCHDOWNS, 2))),
    Trophy("Josh", "Allen", "1996-05-21", "3 passing TDs, 2 rushing TDs", ((PASSING_TD, 3), (RUSHING_TD, 2))),
    Trophy("Justin", "Jefferson", "1999-06-16", "10 catches, 150 receiving yards, 2 TDs", ((CATCHES, 10), (YARDS_RECEIVING, 150), (TOUCHDOWNS, 2))),
    Trophy("Cam", "Little", "2003-08-17", "60 yard field goal", ((FIELD_GOAL, 60),)),
    Trophy("T.J.", "Watt", "1994-10-11", "3 sacks, 2 forced fumbles", ((SACKS, 3), (FORCED, 2))),
    Trophy("Trey", "McBride", "1999-11-22", "10 receptions, no drops", ((CATCHES, 10), (DROPS, NONE)), True),
    Trophy("Micah", "Parsons", "1999-05-26", "4 sacks, 1 forced fumble", ((SACKS, 4), (FORCED, 1))),
    Trophy("Myles", "Garrett", "1995-12-29", "5 sacks", ((SACKS, 5),)),
    Trophy("Christian", "McCaffrey", "1996-06-07", "2 receiving TDs, 2 rushing TDs", ((RECEIVING_TD, 2), (RUSHING_TD, 2))),
    Trophy("Bijan", "Robinson", "2002-01-30", "150 rushing yards, 100 receiving yards", ((YARDS_RUSHING, 150), (YARDS_RECEIVING, 100))),
    Trophy("Ashton", "Jeanty", "2003-12-02", "200 rushing yards", ((YARDS_RUSHING, 200),)),
    Trophy("Patrick", "Mahomes", "1995-09-17", "5 passing TDs", ((PASSING_TD, 5),)),
    Trophy("Marcus", "Jones", "1998-10-22", "1 interception, 1 punt return TD", ((INTERCEPTIONS, 1), (PUNT_TD, 1))),
    Trophy("Jordyn", "Brooks", "1997-10-21", "12 tackles, 1 sack, 1 forced fumble", ((TACKLES, 12), (SACKS, 1), (FORCED, 1))),
    Trophy("Antoine", "Winfield", "1998-08-16", "3 interceptions/forced fumbles", ((TAKEAWAYS, 3),)),
    Trophy("Jonathan", "Taylor", "1999-01-19", "3 TDs in first half", ((TOUCHDOWNS, 3),)),
    Trophy("Malik", "Nabers", "2003-07-28", "100 yds after catch, no fumbles, no drops", ((AFTER_CATCH, 100), (FUMBLES, NONE), (DROPS, NONE)), True),
    Trophy("Cam", "Ward", "2002-05-25", "80.0%% completion (25 attempts min)", ((ATTEMPTS, 25), (COMPLETION, .8)), True),
)


# -- the program -------------------------------------------------------------------------------------------------------------
def _program():
    """The three pieces as they shall stand: rules, pointers, lines."""
    rules, lines, pool = bytearray(), bytearray(), bytearray()
    for trophy in TROPHIES:
        pairs = [*trophy.rule, *((0, 0.0),) * (3 - len(trophy.rule))]
        rules += b"".join(struct.pack("<If", field, value) for field, value in pairs) + struct.pack("<I", trophy.at_end)
        lines += struct.pack("<I", POOL + len(pool))
        text = f"{trophy.first} {trophy.last.removesuffix(' Jr.').removesuffix(' III').removesuffix(' II')}: {trophy.words}"
        pool += (text.encode("utf-16le") + b"\0\0").ljust(-(-(2 * len(text) + 2) // 4) * 4, b"\0")
    _require(len(pool) <= POOL_END - POOL, "the lines of the player trophies are too long")
    return {"rules": (RULES, bytes(rules)), "lines": (LINES, bytes(lines)), "pool": (POOL, bytes(pool).ljust(POOL_END - POOL, b"\0"))}


def program_status(payload):
    import hashlib
    try:
        image, states = XbeImage(payload), set()
        for name, (va, ours) in _program().items():
            have = image.read(va, len(ours))
            states.add("applied" if have == ours else "retail" if hashlib.sha256(have).hexdigest() == ORIGINAL_SHA256[name] else "foreign")
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"
    return states.pop() if len(states) == 1 else "foreign"


def apply(payload):
    """The program with today's rules and lines. The marks on the roster belong to them: ``install`` does both."""
    from .nfl2k5_bump_strength import _sections, section_digest
    state = program_status(payload)
    _require(state != "foreign", "the player trophies of this program were changed by something else")
    if state == "applied":
        return payload
    image, out = XbeImage(payload), bytearray(payload)
    for va, ours in _program().values():
        at = image.offset(va, len(ours))
        out[at:at + len(ours)] = ours
    for section in _sections(payload):
        if any(section.virtual_address <= va < section.virtual_address + section.raw_size for va, _ in _program().values()):
            out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    _require(program_status(bytes(out)) == "applied", "the player trophies did not read back")
    return bytes(out)


# -- the roster --------------------------------------------------------------------------------------------------------------
def _name(first, last):
    return f"{first} {last}".casefold().split()


def _men(document):
    """The 32 players in the roster: [player], in the order of the trophies; and who is missing or not alone."""
    known = {}
    for player in document.players:
        if player.record.birth_date:
            known.setdefault((*_name(player.first, player.last), player.record.birth_date.isoformat()), []).append(player)
    men, missing = [], []
    for trophy in TROPHIES:
        found = known.get((*_name(trophy.first, trophy.last), trophy.born), [])
        men.append(found[0] if len(found) == 1 else None)
        if len(found) != 1:
            missing.append(f"{trophy.first} {trophy.last}")
    return men, missing


def _marks(document):
    return {player.key: [w & 0xFFFF for w in document.history_words[player.key] if w >> 16 & 0x7F == FIELD]
            for player in document.players if any(w >> 16 & 0x7F == FIELD for w in document.history_words[player.key])}


def roster_status(body, year=2026):
    """'applied', 'retail' (every man is there, nobody is marked), or 'foreign' (another roster, or other marks)."""
    try:
        document = honors._decode(body, year)
    except (ValueError, struct.error):
        return "foreign"
    men, missing = _men(document)
    if missing:
        return "foreign"
    marks = _marks(document)
    return "retail" if not marks else "applied" if marks == {man.key: [n] for n, man in enumerate(men, 1)} else "foreign"


def mark(body, year=2026):
    """The roster body with the 32 numbers. Everything else keeps its value; the statistics only move up in their own memory."""
    state = roster_status(body, year)
    _require(state != "foreign", "the roster of this disc is not the one the player trophies were made for")
    if state == "applied":
        return body
    document, new = honors._decode(body, year), {}
    for number, man in enumerate(_men(document)[0], 1):
        words = list(document.history_words[man.key])
        seasons = sorted({w >> 23 & 31 for w in words if not w & honors.LIVE_REGULAR})       # a season he has, so his card gets no new one
        word = honors.word(FIELD, seasons[0] if seasons else min(SLOT, honors._years_pro(body, man)), number)
        new[man.key] = [word, *words] if words else [word | 0x80000000]
    out, _receipt = history.repack(body, document, new)
    _require(roster_status(out, year) == "applied", "the marks of the player trophies did not read back")
    return out


# -- a disc ------------------------------------------------------------------------------------------------------------------
def _roster(archive):
    entry = records._entry(archive)
    data = archive.read(entry.virtual_offset, entry.size)
    _require(data[:4] == b"ROST", "the disc's roster was not found")
    return entry.virtual_offset, data[:records.RESOURCE_HEADER_SIZE], data[records.RESOURCE_HEADER_SIZE:]


def status(target, payload):
    """applied / retail / foreign of program and roster together; 'left_out' when the disc has another roster."""
    with records._outer_image()(target) as archive:
        roster = roster_status(_roster(archive)[2])
    program = program_status(payload)
    if program == "retail" and roster == "foreign":
        return "left_out"
    return program if program == roster else "mixed"


def install(target, payload, write_xbe):
    """Program and roster of a private build copy, or neither. ``write_xbe`` writes the program back. Replay is a no-op."""
    state = status(target, payload)
    if state in ("applied", "left_out"):
        return dict(owner=OWNER, status=state, changed=False)
    _require(state in ("retail", "mixed") and program_status(payload) != "foreign", "the player trophies of this disc were changed by something else")
    with records._outer_image()(target, writable=True) as archive:
        at, head, body = _roster(archive)
        new = head + mark(body)
        archive.write(at, new)
        _require(archive.read(at, len(new)) == new, "the roster did not read back")
    write_xbe(apply(payload))
    return dict(owner=OWNER, status="applied", changed=True, men=[f"{t.first} {t.last}" for t in TROPHIES])


def places(payload):
    """[(address, the original's bytes, ours)] for the lists of who owns what; the original's bytes only from an original program."""
    image = XbeImage(payload)
    return [(va, image.read(va, len(ours)), ours) for va, ours in _program().values()]


__all__ = ["OWNER", "FIELD", "TROPHIES", "TrophyError", "program_status", "apply", "roster_status", "mark", "status", "install", "places"]
