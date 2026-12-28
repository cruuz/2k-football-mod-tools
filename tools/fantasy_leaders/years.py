"""The real fantasy leaders 1999 to 2025 as one table for the page FANTASY LEADERS: data/nfl2k5_fantasy_years.bin and .json.

Source: the public nflverse files stats_player_reg_<year>.csv (regular season, CC-BY-4.0), 27 files in one folder. Usage:
    years.py FOLDER            write both files; the .json keeps address, size and SHA-256 of every source and the day
    years.py FOLDER --check    compare only
Each year: the 40 best quarterbacks, backs (fullbacks included), receivers and tight ends and the 20 best kickers, best first.
Every skill player's points are compared with the source's own fantasy_points_ppr. The passer of a two-point try counts too, as
in real leagues; the game keeps only the scorer.
Table: {W years, newest, others}; 180 rows of 10 bytes a year; the others, 6 bytes {W row, yards, B TD, INT or catches}; the names.
"""
import csv
import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys

URL = "https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_reg_{}.csv"
FIRST, LAST = 1999, 2025
LISTS = (("QB", 40), ("RB", 40), ("WR", 40), ("TE", 40), ("K", 20))
CLUBS = "ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LA LAC LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS".split()
OUT = Path(__file__).resolve().parents[2] / "data/nfl2k5_fantasy_years.bin"
# columns and their bits, behind the 32 bits of name, club and points; negative = signed. fantasy.c reads the same three lists.
QB = (("games", 5), ("passing_yards", 13), ("passing_tds", 6), ("passing_interceptions", 5), ("rushing_yards_or_none", -13), ("rushing_tds", 5))
FLEX = (("games", 5), ("rushing_yards_or_none", -13), ("rushing_tds", 5), ("receptions", 8), ("receiving_yards", -12), ("receiving_tds", 5))
KICK = (("games", 5), ("fg_made", 6), ("fg_att", 6), ("fg_made_40_49", 5), ("fg_50", 5), ("pat_made", 7), ("pat_att", 7))


def number(row, key):
    if key == "rushing_yards_or_none":           # the smallest number the field can hold = never carried the ball
        return number(row, "rushing_yards") if number(row, "carries") or number(row, "rushing_yards") else -4096
    if key == "fg_50":
        return number(row, "fg_made_50_59") + number(row, "fg_made_60_")
    return int(float(row[key] or 0))


def points(row):
    """In fiftieths of a point."""
    n = lambda key: number(row, key)
    if row["position"] == "K":
        long, mid = n("fg_50"), n("fg_made_40_49")
        return 150 * (n("fg_made") - mid - long) + 200 * mid + 250 * long + 50 * n("pat_made")
    lost = sum(n(k + "_fumbles_lost") for k in ("sack", "rushing", "receiving"))
    two = sum(n(k + "_2pt_conversions") for k in ("passing", "rushing", "receiving"))
    scores = n("rushing_tds") + n("receiving_tds") + n("special_teams_tds")
    total = (2 * n("passing_yards") + 200 * n("passing_tds") - 100 * n("passing_interceptions") + 5 * (n("rushing_yards") + n("receiving_yards"))
             + 300 * scores + 50 * n("receptions") + 100 * two - 100 * lost)
    if abs(total / 50 - float(row["fantasy_points_ppr"])) > .005:
        raise SystemExit(f"{row['player_display_name']} {row['season']}: {total / 50} here, {row['fantasy_points_ppr']} in the source")
    return total


def table(folder):
    names, chosen, sources, others = {}, [], {}, b""
    for year in range(LAST, FIRST - 1, -1):
        path = Path(folder, f"reg_{year}.csv")
        raw = path.read_bytes()
        sources[year] = {"url": URL.format(year), "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        rows = list(csv.DictReader(raw.decode("utf-8").splitlines()))
        for group, count in LISTS:
            best = sorted((r for r in rows if (r["position"] if r["position"] != "FB" else "RB") == group), key=lambda r: (-points(r), r["player_display_name"]))
            chosen += [(group, r) for r in best[:count]]
    for _group, row in chosen:
        names.setdefault(row["player_display_name"], len(names))
    for i, (group, row) in enumerate(chosen):    # a quarterback's catches, everybody else's passes: rare, so apart
        if group == "QB" and any(number(row, k) for k in ("receptions", "receiving_yards", "receiving_tds")):   # also behind a lateral
            others += struct.pack("<HhBB", i, *(number(row, k) for k in ("receiving_yards", "receiving_tds", "receptions")))
        elif group not in ("QB", "K") and number(row, "attempts"):
            others += struct.pack("<HhBB", i, *(number(row, k) for k in ("passing_yards", "passing_tds", "passing_interceptions")))
    out = bytearray(struct.pack("<3H", LAST - FIRST + 1, LAST, len(others) // 6))
    for group, row in chosen:
        value, at = names[row["player_display_name"]] | CLUBS.index(row["recent_team"]) << 11 | points(row) << 16, 32
        for key, bits in {"QB": QB, "K": KICK}.get(group, FLEX):
            n, size = number(row, key), abs(bits)
            low, high = (-1 << size - 1, (1 << size - 1) - 1) if bits < 0 else (0, (1 << size) - 1)
            if not low <= n <= high:
                raise SystemExit(f"{row['player_display_name']}: {key} {n} needs more than {size} bits")
            value |= (n & (1 << size) - 1) << at
            at += size
        out += value.to_bytes(10, "little")
    assert len(names) < 2048
    out += others
    out += b"".join(name.encode("ascii") + b"\0" for name in names)
    return bytes(out), sources


if __name__ == "__main__":
    body, sources = table(sys.argv[1])
    if "--check" in sys.argv:
        sys.exit(0 if OUT.read_bytes() == body else "the table differs")
    OUT.write_bytes(body)
    OUT.with_suffix(".json").write_text(json.dumps({"what": "real fantasy leaders, full PPR, regular season", "made_by": "tools/fantasy_leaders/years.py",
        "licence": "nflverse, CC-BY-4.0", "fetched": datetime.date.today().isoformat(), "size": len(body), "sha256": hashlib.sha256(body).hexdigest(),
        "sources": sources}, indent=1) + "\n")
    print(len(body), "bytes")
