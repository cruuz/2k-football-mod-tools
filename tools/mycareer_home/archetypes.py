"""MyCareer archetypes: ratings per position, type and level, all measured on real players (no hand-set rating).

    python3 tools/mycareer_home/archetypes.py DISC_OR_ROSTER OUT.json

For one position every rating is fitted against the game's own unboosted overall over all club players: that line says
what a real late-round, mid-round, first-round or 80-overall man of the position looks like. A type is defined only by
WHICH ratings make it (TYPES below); the players of the position who fit that best give its shape, body and weight: their
average distance from the line. Level = line + shape, then the overall is brought to the level's number on the ratings
the overall counts, without touching the others. The comps are names under the choice; they set no number.
"""
import json, statistics as st, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_roster_records as rr
from mod_editor.core import nfl2k5_my_career_prospects as prospects

POS = "QB K P WR CB FS SS RB FB TE OLB LB C G T DT EDGE".split()
FIELDS = [k for k in rr.RATING_BYTE_ORDER if k != "kicking_style"]               # 27: also scramble and power run style
LEVELS = (("LATE ROUND", 61), ("MID-ROUND PICK", 67), ("FIRST ROUNDER", 74), ("GENERATIONAL", 80))
ARM, ACC, READ, SCR, SPD, AGI, STR, JMP = "pass_arm_strength pass_accuracy pass_read_coverage scramble speed agility strength jumping".split()
HOLD, CATCH, ROUTE, BRK, RBK, PBK = "hold_onto_ball catch run_route break_tackle run_blocking pass_blocking".split()
RUSH, RCOV, TKL, COV, LEAD, COMP, CONS, AGG, STAM = "pass_rush run_coverage tackle coverage leadership composure consistency aggressiveness stamina".split()
KP, KA, WT, HT, PRS = "kick_power", "kick_accuracy", "wt", "ht", "power_run_style"
# position: (name, comp, comp, {rating: weight})
TYPES = {
 "QB": (("POCKET PASSER", "TOM BRADY", "DREW BLEDSOE", {ACC: 1, ARM: .5, SCR: -1, SPD: -1}),
        ("FIELD GENERAL", "PEYTON MANNING", "JOE MONTANA", {READ: 1.2, COMP: 1, LEAD: 1, ARM: -.3}),
        ("GUNSLINGER", "BRETT FAVRE", "DAN MARINO", {ARM: 1.5, CONS: -.7, ACC: -.4, SCR: -.3}),
        ("DUAL THREAT", "STEVE YOUNG", "DONOVAN MCNABB", {SCR: 1, ACC: .8, SPD: .5, READ: .4}),
        ("SCRAMBLER", "MICHAEL VICK", "RANDALL CUNNINGHAM", {SPD: 1.2, SCR: 1, AGI: .8, ACC: -.6, READ: -.6}),
        ("GAME MANAGER", "ALEX SMITH", "TRENT DILFER", {HOLD: 1, CONS: 1, ARM: -1, SCR: -.2}),
        ("BIG BODY", "JOSH ALLEN", "DAUNTE CULPEPPER", {WT: 1.2, ARM: .8, SCR: .5, BRK: .5})),
 "RB": (("POWER BACK", "JEROME BETTIS", "DERRICK HENRY", {WT: 1.2, STR: 1, BRK: .8, SPD: -.3, PRS: .5}),
        ("SPEED BACK", "CHRIS JOHNSON", "DE'VON ACHANE", {SPD: 1.6, WT: -.4, STR: -.3}),
        ("ELUSIVE BACK", "BARRY SANDERS", "LESEAN MCCOY", {AGI: 1.5, SPD: .4, STR: -.4, PRS: -.4}),
        ("RECEIVING BACK", "MARSHALL FAULK", "ALVIN KAMARA", {CATCH: 1.3, ROUTE: 1.1}),
        ("WORKHORSE", "EMMITT SMITH", "LADAINIAN TOMLINSON", {STAM: 1.3, HOLD: .8, CONS: .7}),
        ("BRUISER", "EARL CAMPBELL", "MARSHAWN LYNCH", {BRK: 1.2, WT: 1, AGI: -.7, CATCH: -.5}),
        ("3RD DOWN BACK", "DARREN SPROLES", "JAMES WHITE", {PBK: 1, CATCH: .9, BRK: -.6})),
 "FB": (("LEAD BLOCKER", "LORENZO NEAL", "VONTA LEACH", {RBK: 1.2, PBK: .5, CATCH: -.4}),
        ("PASS CATCHER", "LARRY CENTERS", "KYLE JUSZCZYK", {CATCH: 1.2, ROUTE: 1, RBK: -.3}),
        ("SHORT YARDAGE", "MIKE ALSTOTT", "JOHN KUHN", {BRK: 1.2, STR: .8, WT: .5})),
 "WR": (("DEEP THREAT", "RANDY MOSS", "DESEAN JACKSON", {SPD: 1.6, JMP: .4, STR: -.3}),
        ("ROUTE RUNNER", "JERRY RICE", "DAVANTE ADAMS", {ROUTE: 1.5, CATCH: .6, SPD: -.4}),
        ("POSSESSION", "CRIS CARTER", "KEENAN ALLEN", {CATCH: 1.4, HOLD: .7, SPD: -.8}),
        ("SLOT", "WES WELKER", "JULIAN EDELMAN", {AGI: 1.2, ROUTE: .5, HT: -1, WT: -.5}),
        ("JUMP BALL", "MIKE EVANS", "PLAXICO BURRESS", {HT: 1, JMP: 1.3, AGI: -.4, BRK: -.4}),
        ("YAC", "DEEBO SAMUEL", "STEVE SMITH", {BRK: 1.4, STR: .6, ROUTE: -.4}),
        ("PHYSICAL", "TERRELL OWENS", "ANDRE JOHNSON", {STR: 1.2, WT: .8, RBK: 1, JMP: -.4})),
 "TE": (("RECEIVING", "TONY GONZALEZ", "TRAVIS KELCE", {CATCH: 1.2, ROUTE: 1, RBK: -.6}),
        ("INLINE BLOCKER", "MARCEDES LEWIS", "MARK BRUENER", {RBK: 1.3, PBK: .8, WT: .6, SPD: -.4}),
        ("SEAM THREAT", "VERNON DAVIS", "KYLE PITTS", {SPD: 1.5, JMP: .5}),
        ("POSSESSION", "JASON WITTEN", "ZACH ERTZ", {CATCH: 1, HOLD: .8, SPD: -.9}),
        ("ALL AROUND", "GEORGE KITTLE", "ROB GRONKOWSKI", {RBK: .8, CATCH: .8, BRK: .7}),
        ("MOVE TIGHT END", "SHANNON SHARPE", "DELANIE WALKER", {AGI: 1.2, SPD: .6, WT: -.9})),
 "T": (("PASS PROTECTOR", "JOE THOMAS", "WALTER JONES", {PBK: 1.4, RBK: -1, AGI: .3}),
       ("ROAD GRADER", "JASON PETERS", "WILLIE ROAF", {RBK: 1.4, PBK: -.6, STR: .5}),
       ("ATHLETIC", "LANE JOHNSON", "TYRON SMITH", {SPD: 1, AGI: 1.2, WT: -.3}),
       ("TECHNICIAN", "ANDREW WHITWORTH", "ANTHONY MUNOZ", {CONS: 1.2, COMP: .8, AGI: -.3}),
       ("MAULER", "JON RUNYAN", "ORLANDO BROWN", {STR: 1.2, WT: 1.2, AGI: -.6}),
       ("ALL AROUND", "JONATHAN OGDEN", "TRENT WILLIAMS", {RBK: 1.1, PBK: .8, HT: .5, CONS: -.4})),
 "G": (("ROAD GRADER", "LARRY ALLEN", "QUENTON NELSON", {RBK: 1.4, STR: .6, PBK: -.5}),
       ("PASS PROTECTOR", "ZACK MARTIN", "STEVE HUTCHINSON", {PBK: 1.4, RBK: -.5}),
       ("PULLING GUARD", "ALAN FANECA", "JOEL BITONIO", {AGI: 1.2, SPD: 1, WT: -.3}),
       ("MAULER", "RICHIE INCOGNITO", "NATE NEWTON", {WT: 1.3, STR: 1, AGI: -.6}),
       ("TECHNICIAN", "WILL SHIELDS", "MARSHAL YANDA", {CONS: 1.2, COMP: .8})),
 "C": (("TECHNICIAN", "DERMONTTI DAWSON", "JEFF SATURDAY", {CONS: 1, COMP: 1, PBK: .5}),
       ("MAULER", "KEVIN MAWAE", "CREED HUMPHREY", {STR: 1.1, RBK: .8, WT: .8}),
       ("ATHLETIC", "JASON KELCE", "NICK MANGOLD", {SPD: 1, AGI: 1.2, WT: -.5})),
 "EDGE": (("SPEED RUSHER", "DWIGHT FREENEY", "VON MILLER", {SPD: 1.6, RUSH: .4, STR: -.6, RCOV: -.4}),
          ("POWER RUSHER", "REGGIE WHITE", "KHALIL MACK", {STR: 1.4, RUSH: .6, SPD: -.4}),
          ("COMPLETE", "MYLES GARRETT", "BRUCE SMITH", {RUSH: .9, RCOV: .9, TKL: .7}),
          ("RUN STOPPER", "CAMERON JORDAN", "MICHAEL STRAHAN", {RCOV: 1.2, TKL: 1, RUSH: -.9}),
          ("DROP END", "JASON TAYLOR", "TERRELL SUGGS", {COV: 1.4, AGI: .5}),
          ("FINESSE RUSHER", "JARED ALLEN", "BRIAN BURNS", {RUSH: 1.4, AGI: 1, SPD: -.6, TKL: -.4})),
 "DT": (("NOSE TACKLE", "VINCE WILFORK", "CASEY HAMPTON", {WT: 1.6, STR: .7, SPD: -.4}),
        ("RUN STUFFER", "PAT WILLIAMS", "DAMON HARRISON", {RCOV: 1.2, TKL: .9, RUSH: -.8}),
        ("PENETRATOR", "AARON DONALD", "JOHN RANDLE", {RUSH: 1.5, WT: -.6, RCOV: -.5}),
        ("POWER RUSHER", "WARREN SAPP", "NDAMUKONG SUH", {RUSH: 1, STR: 1.1}),
        ("COMPLETE", "CORTEZ KENNEDY", "FLETCHER COX", {RUSH: .8, RCOV: .8, TKL: .8}),
        ("ATHLETIC", "CHRIS JONES", "LA'ROI GLOVER", {AGI: 1.3, SPD: 1.2, STR: -.4, RUSH: -.3})),
 "LB": (("RUN STOPPER", "ZACH THOMAS", "BOBBY WAGNER", {RCOV: 1.2, TKL: 1, COV: -.7}),
        ("FIELD GENERAL", "RAY LEWIS", "LUKE KUECHLY", {LEAD: 1.2, COMP: .8, CONS: .6}),
        ("COVERAGE", "DERRICK BROOKS", "FRED WARNER", {COV: 1.5, AGI: .4, RCOV: -.4}),
        ("BLITZER", "LAWRENCE TAYLOR", "KEVIN GREENE", {RUSH: 1.5, COV: -.4}),
        ("SIDE TO SIDE", "BRIAN URLACHER", "ROQUAN SMITH", {SPD: 1.4, STAM: .4, TKL: .3}),
        ("THUMPER", "DICK BUTKUS", "LEVON KIRKLAND", {STR: 1.1, WT: 1.1, SPD: -.6})),
 "CB": (("MAN COVER", "DEION SANDERS", "DARRELLE REVIS", {COV: 1.3, SPD: .5, TKL: -.6}),
        ("BALL HAWK", "ASANTE SAMUEL", "TREVON DIGGS", {CATCH: 1.5, JMP: .4, TKL: -.4}),
        ("PHYSICAL", "CHARLES WOODSON", "JALEN RAMSEY", {TKL: 1.1, STR: .8, WT: .6}),
        ("SLOT", "RONDE BARBER", "MIKE HILTON", {AGI: 1.2, HT: -.6, RCOV: .9, JMP: -.4}),
        ("ZONE", "RICHARD SHERMAN", "JOSH NORMAN", {HT: .8, CONS: 1, JMP: .6, SPD: -1, AGI: -.6}),
        ("SPEED", "DARRELL GREEN", "CHAMP BAILEY", {SPD: 1.6, STR: -.3})),
 "FS": (("BALL HAWK", "ED REED", "KEVIN BYARD", {CATCH: 1.6, JMP: .5, COV: -.3}),
        ("CENTER FIELDER", "EARL THOMAS", "JUSTIN SIMMONS", {SPD: 1.5, COV: .4}),
        ("HARD HITTER", "BRIAN DAWKINS", "RONNIE LOTT", {TKL: 1.1, STR: .9, WT: .5}),
        ("COVERAGE", "JESSIE BATES", "EUGENE ROBINSON", {COV: 1.4, TKL: -.5}),
        ("HYBRID", "MINKAH FITZPATRICK", "TYRANN MATHIEU", {AGI: 1.1, RCOV: .8, HT: -.5})),
 "SS": (("BOX SAFETY", "KAM CHANCELLOR", "RODNEY HARRISON", {WT: 1, RCOV: 1.1, COV: -.5}),
        ("ENFORCER", "JOHN LYNCH", "STEVE ATWATER", {TKL: 1.1, STR: 1, SPD: -.4}),
        ("BALL HAWK", "TROY POLAMALU", "KENNY EASLEY", {CATCH: 1.5, SPD: .3}),
        ("HYBRID", "DERWIN JAMES", "KYLE HAMILTON", {HT: 1, AGI: .5, COV: .8}),
        ("COVERAGE", "BUDDA BAKER", "CARNELL LAKE", {COV: 1.4, SPD: .4, WT: -.4})),
 "K": (("BIG LEG", "SEBASTIAN JANIKOWSKI", "BRANDON AUBREY", {KP: 1.5, KA: -.5}),
       ("ACCURATE", "ADAM VINATIERI", "JASON HANSON", {KA: 1.3, KP: -.7}),
       ("ALL AROUND", "JUSTIN TUCKER", "MORTEN ANDERSEN", {KP: 1, KA: 1, COMP: .3})),
 "P": (("BIG LEG", "SHANE LECHLER", "RAY GUY", {KP: 1.5, KA: -.5}),
       ("DIRECTIONAL", "JEFF FEAGLES", "JOHNNY HEKKER", {KA: 1.3, KP: -.7}),
       ("ALL AROUND", "SAM KOCH", "ANDY LEE", {KP: 1, KA: 1})),
}

STRONGER = 1.3                             # a type is a little more itself than the average of the real men who fit it
LIGHTEST = {"C": 285, "G": 295, "T": 295, "DT": 275}      # the roster holds a few linemen below any real playing weight


class Raw:
    def __init__(self, b): self.b = bytes(b)
    def encode(self): return self.b


def overall(raw):
    return prospects.native_overall(Raw(raw))


def players(path):
    doc = rr.load_image(path)
    out = []
    for x in doc.by_offset.values():
        rec = x.record if isinstance(x.record, (bytes, bytearray)) else doc.body[x.offset:x.offset + 84]
        if x.teams:
            y = {k: rec[rr.RATING_OFFSETS[k]] for k in FIELDS}
            y.update(pos=POS[rec[0x35]], name=f"{x.first} {x.last}", ht=rec[0x2B], wt=rec[0x2A] + 150, raw=bytes(rec), ovr=overall(rec))
            out.append(y)
    return out


def line(xs, ys):
    mx, my = st.mean(xs), st.mean(ys); v = sum((x - mx) ** 2 for x in xs) or 1
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / v
    return my - b * mx, b


def build(men):
    result, positions = [], {}
    for pos, types in TYPES.items():
        group = [m for m in men if m["pos"] == pos]
        ov = [m["ovr"] for m in group]
        fit = {k: line(ov, [m[k] for m in group]) for k in FIELDS + [WT, HT]}
        rest = {k: [m[k] - fit[k][0] - fit[k][1] * m["ovr"] for m in group] for k in fit}
        sd = {k: st.pstdev(v) or 1 for k, v in rest.items()}
        floor = sorted(ov)[len(ov) // 5]
        union = set()
        for name, comp1, comp2, spec in types:
            unknown = [k for k in spec if k not in fit]
            assert not unknown, unknown
            score = [sum(w * rest[k][i] / sd[k] for k, w in spec.items()) if group[i]["ovr"] >= floor else -99 for i in range(len(group))]
            best = sorted(range(len(group)), key=lambda i: -score[i])[:max(4, len(group) // 14)]
            shape = {k: STRONGER * st.mean(rest[k][i] for i in best) for k in fit}
            wt, ht = (round(st.mean(group[i][k] for i in best)) for k in (WT, HT))
            wt = max(LIGHTEST.get(pos, 0), wt)
            levels = []
            for _, goal in LEVELS:
                v = {k: fit[k][0] + fit[k][1] * goal + shape[k] for k in FIELDS}
                raw = bytearray(group[best[0]]["raw"]); raw[0x2A], raw[0x2B] = wt - 150, ht
                def write(add):
                    for k in FIELDS:
                        raw[rr.RATING_OFFSETS[k]] = max(5, min(97, round(v[k] + (add if k in counted else 0))))
                counted = set(FIELDS); write(0); base = overall(raw); counted = set()
                for k in FIELDS:                       # what the overall counts here
                    old = raw[rr.RATING_OFFSETS[k]]; raw[rr.RATING_OFFSETS[k]] = max(0, old - 25)
                    if overall(raw) != base: counted.add(k)
                    raw[rr.RATING_OFFSETS[k]] = old
                add = min((a / 2 for a in range(-60, 61)), key=lambda a: (write(a), abs(overall(raw) - goal), abs(a))[1:])
                write(add); levels.append(dict(goal=goal, overall=overall(raw), ratings={k: raw[rr.RATING_OFFSETS[k]] for k in FIELDS}))
            union |= counted
            result.append(dict(position=pos, delta={k: max(-90, min(90, round(shape[k]))) for k in FIELDS}, name=name, comps=[comp1, comp2], height=ht, weight=wt, levels=levels, counted=sorted(counted),
                               shape={k: round(v / sd[k], 2) for k, v in shape.items()}, from_players=[group[i]["name"] for i in best[:6]]))
        positions[pos] = dict(low={k: round(fit[k][0] + fit[k][1] * LEVELS[0][1]) for k in FIELDS},
                              high={k: round(fit[k][0] + fit[k][1] * LEVELS[-1][1]) for k in FIELDS}, counted=sorted(union))
    return positions, result


def document(men):
    """What the build needs (data/nfl2k5_my_career_archetypes.json)."""
    positions, types = build(men)
    return dict(schema="nfl2k5_my_career_archetypes/v1", levels=[goal for _, goal in LEVELS], positions=positions,
                archetypes=[{k: a[k] for k in ("position", "name", "comps", "height", "weight", "delta")} for a in types])


def text(data):
    """One position, one archetype per line: the release check refuses a text file without spaces and line breaks."""
    def value(v):
        if isinstance(v, dict):
            return "{\n" + ",\n".join(f"  {json.dumps(k)}: {json.dumps(x)}" for k, x in v.items()) + "\n }"
        if isinstance(v, list) and v and isinstance(v[0], dict):
            return "[\n" + ",\n".join("  " + json.dumps(x) for x in v) + "\n ]"
        return json.dumps(v)
    return "{\n" + ",\n".join(f" {json.dumps(k)}: {value(v)}" for k, v in data.items()) + "\n}\n"


if __name__ == "__main__":
    men = players(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(text(document(men)))
    if len(sys.argv) > 3:                               # the full table with the levels, for a look by eye
        Path(sys.argv[3]).write_text(json.dumps(dict(levels=LEVELS, archetypes=build(men)[1]), indent=1) + "\n")
