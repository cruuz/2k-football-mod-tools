"""Signing bonus shares for the contracts that have none (b82).

Releasing a man costs his club the bonus money that is still open (0x13ED00: value x share / length x years left). The
contract fit takes no bonus where two fits are equal, so 73 of the 117 men of 90 and up with two years or more could be
released for nothing; on the original disc it was 4 of 105, and no share there is over 6 (60 percent).

The wanted share comes from the public contract release the pay comes from: the prorated bonus of the seasons after 2026.
A man without such money, or without seasons in the source, keeps 0. A bonus makes the seasons more even, so the largest
share up to the wanted one is taken that keeps every later season within 10 percent (or 500,000 dollars) of today's pay.
This season moves at most 16,000 dollars for a man and 20,000 for a club. Of the fits left the club gets those with the
smallest change of the totals.

Usage: b82_bonus_shares.py FINISHED.json ITS.body CONTRACTS.json IN.json OUT.json
FINISHED/ITS.body: the document after the contract import and its 128 MB body; IN.json: the document the import runs on.
OUT.json is IN.json with ``bonus_shares``; run the import on it (release_contracts applies the shares).
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from tools.franchise_economy.contracts import FIELDS, SCALE, charges  # noqa: E402

SEASON = 2026
HIGHEST = 6                    # the original disc's highest share, in tenths of the value
LATER, LATER_DOLLARS = .10, 500_000
MAN, CLUB = 16_000, 20_000     # this season
UNIT = 1000 * SCALE


def open_bonus(history) -> float | None:
    """The prorated bonus of the seasons after this one in dollars; None without seasons in the source."""
    rows = [s for s in history or [] if str(s.get("year", "")).isdigit() and int(s["year"]) >= SEASON]
    if not rows:
        return None
    return 1e6 * sum(float(s.get("prorated_bonus") or 0) + float(s.get("option_bonus") or 0)
                     for s in rows if int(s["year"]) > SEASON)


def wanted(fields, dollars) -> int:
    """The share whose release charge next spring is nearest to the real money, 0..15."""
    n, left = fields["contract_length"], fields["contract_remaining"] - 1
    return min(range(16), key=lambda b: abs(fields["contract_value"] * b // n * left * UNIT - dollars))


def fits(fields, share) -> dict[int, tuple[int, int, int]]:
    """{difference this season: (change of the total, kind, value)} inside the limits, the smallest change for each."""
    now, out = charges(fields), {}
    for kind in range(8):
        test = {**fields, "contract_type": kind, "contract_bonus": share}
        first = charges({**test, "contract_value": 10000})[0]
        if first <= 0:
            continue
        near = int(now[0] * 10000 / first)
        for value in range(max(1, near - 3), min(65535, near + 5)):
            pay = charges({**test, "contract_value": value})
            off = pay[0] - now[0]
            if abs(off) * UNIT > MAN or any(abs(a - b) > max(LATER * b, LATER_DOLLARS / UNIT)
                                            for a, b in zip(pay[1:], now[1:])):
                continue
            way = (abs(sum(pay) - sum(now)), kind, value)
            if off not in out or way < out[off]:
                out[off] = way
    return out


def club_choice(options: list[dict[int, tuple]]) -> list[tuple]:
    """One fit for every man of a club: this season's sum within CLUB, then the smallest change of the totals."""
    best = {0: (0, ())}
    for ways in options:
        new = {}
        for total, (cost, chosen) in best.items():
            for off, way in ways.items():
                key = total + off
                if abs(key) <= 60 and (key not in new or cost + way[0] < new[key][0]):
                    new[key] = (cost + way[0], chosen + (way,))
        best = new
    return list(min((best[t] for t in best if abs(t) * UNIT <= CLUB), key=lambda x: x[0])[1])


def shares(document: dict, body: bytes, contracts: list[dict]) -> dict:
    gsis = {r["index"]: r.get("gsis_id") for r in document["roster_refresh"]["players"]}
    source = collections.defaultdict(list)
    for row in contracts:
        source[row.get("gsis_id")].append(row)
    view = rr.RosterDocument(body, scheme="one_pool", reference_year=SEASON, modern_ir=True)
    clubs = {offset: t.abbreviation for t in view.teams[:32] for offset in t.slots}
    men, left_out = collections.defaultdict(list), collections.Counter()
    for p in view.by_pool("primary"):
        fields = {k: p.record.values[k] for k in sorted(FIELDS)}
        if p.offset not in clubs or fields["contract_remaining"] < 2 or fields["contract_bonus"]:
            continue
        rows = source.get(gsis.get(p.index), []) if gsis.get(p.index) else []
        money = open_bonus(rows[0].get("season_history")) if len(rows) == 1 else None
        if money is None:
            left_out["no seasons in the source"] += 1
            continue
        want = wanted(fields, money)
        if not want:
            left_out["no bonus money after this season"] += 1
            continue
        share, ways = next(((b, w) for b in range(min(HIGHEST, want), 0, -1) if (w := fits(fields, b))), (0, {}))
        if not share:
            left_out["no fit inside the limits"] += 1
            continue
        men[clubs[p.offset]].append((p, fields, money, want, share, ways, rows[0].get("player_page")))
    out = []
    for club, rows in men.items():
        for (p, fields, money, want, share, _w, page), (_c, kind, value) in zip(rows, club_choice([r[5] for r in rows])):
            out.append({"index": p.index, "first": p.first, "last": p.last, "club": club, "was": fields,
                        "fields": {**fields, "contract_type": kind, "contract_value": value, "contract_bonus": share},
                        "open_bonus_dollars": round(money), "wanted_share": want, "source": page})
    return {"rule": "b82: signing bonus share from the prorated bonus after 2026, later seasons within 10 percent",
            "left_out": dict(left_out), "players": sorted(out, key=lambda e: e["index"])}


def main(argv) -> int:
    finished, body, contracts, given, target = map(Path, argv)
    document = json.loads(given.read_text(encoding="utf-8"))
    document["bonus_shares"] = found = shares(json.loads(finished.read_text(encoding="utf-8")), body.read_bytes(),
                                              json.loads(contracts.read_text(encoding="utf-8"))["rows"])
    target.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    print("bonus shares", len(found["players"]), sorted(collections.Counter(e["fields"]["contract_bonus"]
          for e in found["players"]).items()), found["left_out"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
