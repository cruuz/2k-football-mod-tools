"""b81 ratings: THE1WAM's level per position, our order and spread; his linemen exactly (2026-12-22).

--season adds what 2026 (weeks 1-15) changes (b81_season_2026_20261222.json, made by b81_season_2026.py from two runs of
tools/ratings_v2); --xbe is a game executable for the game's own overall.

usage: b81_wam_ratings.py DOCUMENT BUILT_BODY GLOBAL.json LINEMEN.json OUT_DOCUMENT [--csv FILE] [--report FILE]
GLOBAL.json: position -> {rating: Wam's value}. LINEMEN.json: [{first,last,position,ratings{}}].
Adds the document's ``final_ratings`` section (every player and the 68 rookie templates), written last by the build.
The build writes it after the QB Throw Power curve, so the arm values here already stand for the curve (which stays
in the document for the moment and historic rosters)."""
import argparse, collections, csv, json, re, statistics, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "ratings_v2"))
from mod_editor.core import nfl2k5_roster_records as rr

STARTERS = {"QB": 1, "HB": 1, "FB": 1, "WR": 3, "TE": 1, "T": 2, "G": 2, "C": 1, "EDGE": 2, "DT": 2, "LB": 3,
            "CB": 3, "FS": 1, "SS": 1}
MENTAL = ("composure", "consistency")
TOP = 95
# v2: the top ten's average game overall at these positions, reached through the stars' Consistency.
STAR_TARGET = {"HB": 94.5, "EDGE": 91.0, "LB": 91.0, "CB": 94.0, "DT": 90.0, "FS": 90.0, "SS": 90.0}
# A smooth slope by rank at those positions: (share of the starters' count, share of the way from Wam's level up to the
# best man's value). Halfbacks, best 68: rank 16 = 50, 32 = 38, 48 = 25, then Wam's 10.
SLOPE = ((0.0, 1.0), (0.5, 40 / 58), (1.0, 28 / 58), (1.5, 15 / 58), (2.0, 0.0))
# Quarterbacks who run keep their own speed, and their agility is at least equal to it.
RUNNERS = ("Lamar Jackson", "Jayden Daniels", "Josh Allen", "Drake Maye", "Jalen Hurts")


def game_overall(emulator, body, player, values=None):
    record = bytearray(body[player.offset:player.offset + 0x54])
    for key, value in {**player.record.values, **(values or {})}.items():
        if key in rr.RATING_OFFSETS:
            record[rr.RATING_OFFSETS[key]] = value
    return emulator.display(bytes(record))
# Wam's Consistency scale (star_tiers.txt), for QB, T, CB, WR only: starters by overall fill these from the top.
TIERED = {"QB": (3, 5, 5, 6), "WR": (5, 12, 16, 20), "CB": (5, 12, 16, 20), "T": (4, 9, 12, 14)}
BANDS = ((95, 90), (89, 80), (79, 70), (69, 60))
STEP = 15  # the other positions: the most a star stands above Wam's level


def tiered(pos, level, starter_men, others, listed):
    """Consistency for a tiered position: {record: value}. Wam's own linemen are written over it afterwards."""
    out = {}
    ranked = sorted((p for p in starter_men if p.index not in listed), key=lambda p: (-p.record.overall(), p.index))
    counts = TIERED[pos] if pos != "T" else (0, 0, 0, 0)  # his 35 tackles are the stars; the rest stay ordinary
    at = 0
    for count, (high, low) in zip(counts, BANDS):
        band = ranked[at:at + count]
        for n, p in enumerate(band):
            out[p.index] = round(high - (high - low) * n / max(1, len(band) - 1))
        at += count
    rest = ranked[at:]
    for n, p in enumerate(rest):
        out[p.index] = round(59 - 9 * n / max(1, len(rest) - 1))
    mid = statistics.median(p.record.overall() for p in others)
    for p in others:
        out[p.index] = max(30, min(48, round(level + (p.record.overall() - mid) * 0.5)))
    return out


def load(body):
    return rr.RosterDocument(body, scheme="one_pool", reference_year=2026, modern_ir=True)


def group(position):
    return "LB" if position in ("OLB", "ILB") else position


def norm(name):
    return re.sub(r"[^a-z]", "", re.sub(r"\b(jr|sr|ii|iii|iv|v)\b\.?", "", name.lower())).replace("wattenburg", "wattenberg")


def interpolate(points, x):
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= x <= x1:
            return max(x, round(y0 + (y1 - y0) * (x - x0) / (x1 - x0)))
    return x


def shifted(x, d, lo, hi, level, ceiling):
    """x + d, the two ends squeezed (order kept) so nothing passes the ceiling or falls under 3."""
    y = x + d
    if hi + d > ceiling:
        knee = max(min(max(level + 5, 85), ceiling - 4), min(level, ceiling - 1))
        if y > knee:
            y = knee + (y - knee) * (ceiling - knee) / (hi + d - knee)
    if d < 0 and lo + d < 3:
        knee = max(min(15, level - 5), 6)
        if y < knee:
            y = knee - (knee - y) * (knee - 3) / (knee - (lo + d))
    return max(0, min(99, round(y)))


def mental(level, overall, starter, backup_overall, star_overall, top):
    if overall < backup_overall:
        return max(5, round(level - min(12, (backup_overall - overall) * 0.6)))
    z = min(1.0, (overall - backup_overall) / max(1, star_overall - backup_overall))
    room = max(0, top - level)
    return round(level + (min(5, room) + z * (room - min(5, room)) if starter else z * room * 0.4))


def compute(document, body, levels, linemen, emulator, season):
    deltas, rush = season["deltas"], season["rush"]
    yards, games, rookies = season.get("rush_yards", {}), season.get("games", {}), set(season.get("rookies", []))
    catches = season.get("rec_yards", {})
    roster = load(body)
    primary = [p for p in roster.by_pool("primary") if p.first or p.last]
    club = {}
    for team in roster.teams[:32]:
        for player in roster.team_players(team.index):
            club[player.index] = team.abbreviation
    curve = (document.get("qb_throw_power") or {}).get("curve")

    # The arm values the game ships are the curve's; the season's change (2026 stats) comes on top of them.
    original = {(p.pool, p.index): dict(p.record.values) for p in roster.players}
    if curve:
        for p in roster.players:
            if p.record.position_name == "QB":
                p.record.values["pass_arm_strength"] = interpolate(curve, p.record.values["pass_arm_strength"])
    started = {(p.pool, p.index): dict(p.record.values) for p in roster.players}
    for p in primary:
        row = deltas.get(str(p.index))
        if row:
            if (row["first"], row["last"]) != (p.first, p.last):
                raise ValueError(f"season deltas: record {p.index} is not {row['first']} {row['last']}")
            for key, change in row["ratings"].items():
                p.record.values[key] = max(0, min(99, p.record.values[key] + change))

    def now(player, key):
        return player.record.values[key]

    merit = {p.index: (game_overall(emulator, body, p, {"consistency": 60, "composure": 60}), p.record.overall())
             for p in primary}

    listed = {}
    for row in linemen:
        key = norm(row["first"] + row["last"])
        found = [p for p in primary if norm(p.first + p.last) == key and p.record.position_name == row["position"]]
        found = sorted(found, key=lambda p: p.index not in club) or \
            [p for p in primary if norm(p.first + p.last) == key]
        if not found:
            raise ValueError(f"lineman not on the roster: {row['first']} {row['last']}")
        listed[found[0].index] = row

    starters = set()
    for abbr in set(club.values()):
        for pos, count in STARTERS.items():
            men = [p for p in primary if club.get(p.index) == abbr and group(p.record.position_name) == pos]
            starters.update(p.index for p in sorted(men, key=lambda p: merit[p.index], reverse=True)[:count])

    result, stats = {}, {}
    for pos in STARTERS:
        men = [p for p in primary if group(p.record.position_name) == pos]
        rostered = [p for p in men if p.index in club]
        backups = statistics.median(p.record.overall() for p in rostered if p.index not in starters)
        star = max(p.record.overall() for p in rostered)
        tiers = tiered(pos, levels[pos]["consistency"], [p for p in rostered if p.index in starters],
                       [p for p in rostered if p.index not in starters], listed) if pos in TIERED else {}
        free = [p for p in men if p.index not in club]
        mid = statistics.median(p.record.overall() for p in rostered if p.index not in starters)
        for p in free:
            if pos in TIERED:
                tiers[p.index] = max(30, min(48, round(levels[pos]["consistency"] + (p.record.overall() - mid) * 0.5)))
        for key, level in levels[pos].items():
            values = [now(p, key) for p in men]
            median = statistics.median(now(p, key) for p in rostered)
            d = level - median
            d = 2 * round(d / 2) if key == "scramble" else round(d)
            ceiling = 99
            if pos in ("T", "G", "C"):
                theirs = [row["ratings"][key] for row in listed.values() if row["position"] == pos and key in row["ratings"]]
                if theirs:
                    ceiling = max(level + 1, round(statistics.median(theirs)))
            stats[pos, key] = (level, median)
            for p in men:
                if key == "consistency" and pos in TIERED:
                    y = tiers.get(p.index, level)  # his linemen are written over this below
                elif key == "consistency":
                    y = mental(level, p.record.overall(), p.index in starters, backups, star,
                               level + (10 if pos in ("G", "C") else STEP))
                elif key in MENTAL:
                    y = mental(level, p.record.overall(), p.index in starters, backups, star,
                               min(TOP, ceiling) if ceiling < 99 else TOP)
                else:
                    x = now(p, key)
                    y = shifted(x, d, min(values), max(values), level, ceiling)
                    if key == "scramble" and y % 2 != x % 2:
                        y = y - 1 if y > 0 else y + 1
                result.setdefault(("primary", p.index), {})[key] = y
    for index, row in listed.items():
        result.setdefault(("primary", index), {}).update(row["ratings"])
    # The rookie generator rolls each rating between two template records of the position (pos*4+v, pos*4+v+2):
    # the class moves by the same step as the veterans' typical man.
    for p in roster.by_pool("secondary"):
        pos = group(p.record.position_name)
        for key, level in levels.get(pos, {}).items():
            x = now(p, key)
            d = level - stats[pos, key][1]
            d = 2 * round(d / 2) if key == "scramble" else round(d)
            result.setdefault(("secondary", p.index), {})[key] = max(0, min(99, x + d))
    runners = []
    for p in primary:
        if p.record.position_name != "QB":
            continue
        name, speed = p.first + " " + p.last, started["primary", p.index]["speed"]
        if name in RUNNERS or speed >= 80 or rush.get(str(p.index), 0) >= 20:
            result["primary", p.index].update(speed=speed, agility=max(speed, started["primary", p.index]["agility"]))
            runners.append(p.display)

    stars = {}
    for pos, target in STAR_TARGET.items():
        every = [p for p in primary if group(p.record.position_name) == pos]
        men = [p for p in every if p.index in club]
        final = {p.index: {**p.record.values, **result["primary", p.index]} for p in every}
        ranked = sorted(every, key=lambda p: (game_overall(emulator, body, p, {**final[p.index], "consistency": 60}),
                                              merit[p.index]), reverse=True)
        starters_count = 32 * STARTERS[pos]
        above, rank = 0, {}
        for p in ranked:
            rank[p.index] = above  # a free agent stands where the club players around him do
            above += p.index in club
        level = levels[pos]["consistency"]

        def value(top, index):
            x = rank[index] / starters_count
            for (x0, f0), (x1, f1) in zip(SLOPE, SLOPE[1:]):
                if x <= x1:
                    return max(0, min(99, round(level + (top - level) * (f0 + (f1 - f0) * (x - x0) / (x1 - x0)))))
            return level

        def average(top):
            ovr = [game_overall(emulator, body, p, {**final[p.index], "consistency": value(top, p.index)}) for p in men]
            return sum(sorted(ovr, reverse=True)[:10]) / 10

        low, high = level, 111
        while low < high:
            middle = (low + high) // 2
            if average(middle) < target:
                low = middle + 1
            else:
                high = middle
        for p in every:
            result["primary", p.index]["consistency"] = value(low, p.index)
        stars[pos] = (value(low, ranked[0].index), round(average(low), 1))

    # A man with a real role this season (halfback: 200 rushing yards; receiver or tight end: 400 receiving yards) loses
    # at most 8 overall through the level: first through his Consistency, then by going less far to Wam's values.
    held = []
    for p in primary:
        pos = p.record.position_name
        if not ((pos == "HB" and yards.get(str(p.index), 0) >= 200)
                or (pos in ("WR", "TE") and catches.get(str(p.index), 0) >= 400)):
            continue
        floor = game_overall(emulator, body, p) - 8  # p's values here: today's plus his season
        row = result["primary", p.index]
        lost = floor + 8 - game_overall(emulator, body, p, {**p.record.values, **row})
        while row["consistency"] < 99 and game_overall(emulator, body, p, {**p.record.values, **row}) < floor:
            row["consistency"] += 1
        wam, share = dict(row), 1.0
        while share > 0 and game_overall(emulator, body, p, {**p.record.values, **row}) < floor:
            share = round(share - 0.05, 2)
            for key, value in wam.items():
                row[key] = round(p.record.values[key] + (value - p.record.values[key]) * share)
        if lost > 8:
            held.append(f"{p.display} -{lost}")

    # A rookie with fewer than 10 games rises at most 10 overall in total.
    capped = []
    for p in primary:
        if str(p.index) not in rookies or games.get(str(p.index), 0) >= 10:
            continue
        was = {**started["primary", p.index]}
        old_overall = game_overall(emulator, body, p, was)
        row = {**p.record.values, **result.get(("primary", p.index), {})}
        share = 1.0
        while share > 0 and game_overall(emulator, body, p, {k: round(was[k] + (row[k] - was[k]) * share)
                                                             for k in rr.RATING_BYTE_ORDER}) > old_overall + 10:
            share = round(share - 0.05, 2)
        if share < 1:
            result["primary", p.index] = {k: round(was[k] + (row[k] - was[k]) * share) for k in rr.RATING_BYTE_ORDER}
            p.record.values.update(result["primary", p.index])
            capped.append(p.display)
    for key, row in result.items():
        if key[0] == "primary":
            player = next(p for p in primary if p.index == key[1])
            for name in rr.RATING_BYTE_ORDER:
                if player.record.values[name] != original[key][name]:
                    row.setdefault(name, player.record.values[name])
    for p in primary:  # a player the Wam pass does not touch (K, P) still takes his season change
        if ("primary", p.index) not in result:
            changed = {n: p.record.values[n] for n in rr.RATING_BYTE_ORDER
                       if p.record.values[n] != original["primary", p.index][n]}
            if changed:
                result["primary", p.index] = changed
    for p in roster.players:  # hand back the records as they were, for the report
        p.record.values.update(original[p.pool, p.index])
    return roster, result, club, starters, listed, stats, stars, runners, started, held, capped


def born(player):
    v = player.record.values
    return [player.record.birth_year, v["birth_month"], v["birth_day"]]


def lists(path, emulator, body, roster, result, club, started, season, stars, runners, listed):
    result = {k: {n: max(0, min(rr.RATING_MAX, v)) for n, v in row.items()} for k, row in result.items()}
    """Old (the roster as built today) against new, by the game's own overall."""
    rows = []
    for p in roster.by_pool("primary"):
        if p.index not in club:
            continue
        key = ("primary", p.index)
        old = game_overall(emulator, body, p, started[key])
        row = season["deltas"].get(str(p.index))
        mid = game_overall(emulator, body, p, {**started[key], **{k: max(0, min(99, started[key][k] + c))
                           for k, c in (row or {}).get("ratings", {}).items()}})
        new = game_overall(emulator, body, p, {**started[key], **result.get(key, {})})
        rows.append((group(p.record.position_name), p, old, mid, new, row))
    out = ["TOP TEN PER POSITION, game overall. OLD = today's roster before any change; NEW = v2."]
    for pos in (*STARTERS, "K", "P"):
        at = [r for r in rows if r[0] == pos]
        a_ = sorted(at, key=lambda r: (-r[2], r[1].display))[:10]
        b_ = sorted(at, key=lambda r: (-r[4], r[1].display))[:10]
        out.append(f"{pos}  (top-ten average {sum(r[2] for r in a_) / len(a_):.1f} -> {sum(r[4] for r in b_) / len(b_):.1f})")
        for n, (x, y) in enumerate(zip(a_, b_), 1):
            out.append(f"  {n:>2}  {x[1].display:24} {x[2]:>3}    {y[1].display:24} {y[4]:>3} (was {y[2]})")

    def why(r):
        pos, p, old, mid, new, row = r
        key = ("primary", p.index)
        parts = []
        if row:
            parts.append(f"2026 season {mid - old:+d} ({row['why']})")
        moved = {k: result.get(key, {}).get(k, started[key][k]) for k in rr.RATING_BYTE_ORDER}
        # what each rating alone does to the overall, from the old roster
        effect = sorted(((game_overall(emulator, body, p, {**started[key], k: v}) - old, k, v)
                         for k, v in moved.items() if v != started[key][k]), key=lambda e: -abs(e[0]))[:3]
        parts.append(("Wam's own lineman rating: " if p.index in listed else "Wam level: ") +
                     ", ".join(f"{k} {started[key][k]}->{v} ({d:+d})" for d, k, v in effect))
        return "; ".join(parts)

    for title, pick in (("20 BIGGEST RISES", sorted(rows, key=lambda r: (r[2] - r[4], r[1].display))[:20]),
                        ("20 BIGGEST FALLS", sorted(rows, key=lambda r: (r[4] - r[2], r[1].display))[:20])):
        out.append(title)
        out += [f"  {r[1].display:24} {r[0]:4} {r[2]:>3} -> {r[4]:>3}  {why(r)}" for r in pick]
    out.append("Consistency of the best star at HB, EDGE, LB, CB and the top-ten average reached: " +
               ", ".join(f"{p} {top} -> {avg}" for p, (top, avg) in stars.items()))
    out.append("Quarterbacks who keep their own legs: " + ", ".join(runners))
    Path(path).write_text("\n".join(out) + "\n")


def main():
    ap = argparse.ArgumentParser()
    for name in ("document", "body", "levels", "linemen", "out"):
        ap.add_argument(name)
    ap.add_argument("--csv")
    ap.add_argument("--report")
    ap.add_argument("--season", help="b81_season_2026 json: {deltas, rush}")
    ap.add_argument("--xbe", required=True)
    ap.add_argument("--lists", help="top ten per position and the biggest changes, old and new")
    a = ap.parse_args()
    document = json.loads(Path(a.document).read_text())
    body = Path(a.body).read_bytes()
    levels = json.loads(Path(a.levels).read_text())
    linemen = json.loads(Path(a.linemen).read_text())
    import ovr
    emulator = ovr.OvrEmu(a.xbe)
    season = json.loads(Path(a.season).read_text()) if a.season else {"deltas": {}, "rush": {}}
    roster, result, club, starters, listed, stats, stars, runners, started, held, capped = compute(
        document, body, levels, linemen, emulator, season)
    for values in result.values():  # a rating stops at 99: Wam's 100s are 99, as for his guards on 12/6
        for key, value in values.items():
            values[key] = max(0, min(rr.RATING_MAX, value))
    names = {(p.pool, p.index): p for p in roster.players}
    old = {k: dict(names[k].record.values) for k in result}
    document["final_ratings"] = [{"pool": pool, "index": index, "first": names[pool, index].first,
                                  "last": names[pool, index].last, "born": born(names[pool, index]), "values": values}
                                 for (pool, index), values in sorted(result.items())]
    Path(a.out).write_text(json.dumps(document, indent=1) + "\n")
    print("held at -8 (what the level alone would have cost):", ", ".join(held), "| rookies held at +10:", ", ".join(capped))
    if a.lists:
        lists(a.lists, emulator, body, roster, result, club, started, season, stars, runners, listed)
    for key, values in result.items():
        names[key].record.values.update(values)
    if a.csv:
        with open(a.csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["team", "first", "last", "jersey", "position", "starter", *rr.RATING_BYTE_ORDER])
            for team in roster.teams[:32]:
                for q in roster.team_players(team.index):
                    p = names.get(("primary", q.index), q)
                    w.writerow([team.abbreviation, p.first, p.last, p.record.values["jersey"], p.record.position_name,
                                int(q.index in starters), *[p.record.values[k] for k in rr.RATING_BYTE_ORDER]])
    if a.report:
        lines = []
        for key in MENTAL:
            lines.append(f"{key}: rostered players, before -> after (min/quartile/median/quartile/max; starters median; backups max)")
            for pos in STARTERS:
                men = [i for i in club if group(names['primary', i].record.position_name) == pos]
                def dist(v):
                    q = statistics.quantiles(v, n=4)
                    return f"{min(v)}/{q[0]:.0f}/{q[1]:.0f}/{q[2]:.0f}/{max(v)}"
                before = [old['primary', i][key] for i in men]
                after = [names['primary', i].record.values[key] for i in men]
                st_b = statistics.median(old['primary', i][key] for i in men if i in starters)
                st_a = statistics.median(names['primary', i].record.values[key] for i in men if i in starters)
                bk_b = max(old['primary', i][key] for i in men if i not in starters and i not in listed)
                bk_a = max(names['primary', i].record.values[key] for i in men if i not in starters and i not in listed)
                lines.append(f"  {pos:4} {dist(before)} -> {dist(after)} ; starters {st_b:.0f} -> {st_a:.0f} ; unlisted backup max {bk_b} -> {bk_a}")
        lines.append("top five per position after (overall estimate after the change; * = Wam's lineman)")
        for pos in STARTERS:
            men = [names['primary', i] for i in club if group(names['primary', i].record.position_name) == pos]
            top = sorted(men, key=lambda p: -p.record.overall())[:5]
            lines.append(f"  {pos:4} " + ", ".join(f"{p.display}{'*' if p.index in listed else ''} {p.record.overall()}" for p in top))
        lines.append("level and old median per position: " + "; ".join(
            f"{pos} " + " ".join(f"{k}:{m:.0f}>{w}" for (p, k), (w, m) in stats.items() if p == pos and abs(w - m) >= 8)
            for pos in STARTERS))
        lines.append("odd scramble kept: " + ", ".join(f"{p.display} {p.record.values['scramble']}" for p in roster.by_pool('primary')
                     if p.first and p.record.position_name == 'QB' and p.record.values['scramble'] % 2))
        Path(a.report).write_text("\n".join(lines) + "\n")
    print("players", len(document["final_ratings"]), "linemen", len(listed))


main()
