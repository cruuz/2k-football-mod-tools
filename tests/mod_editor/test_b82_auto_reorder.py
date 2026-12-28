"""AUTO REORDER of the depth chart (tools/roster_table/reorder.c) on the real roster, all 32 clubs, by the game's own ratings, swap and
row tidying, offline. Nothing here was seen in the running game."""
import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import unittest

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
HAVE = importlib.util.find_spec("unicorn")
CODE, STATE, OUT = 0x4000000, 0x4010000, 0x4020000
QB, K, P, WR, CB, FS, SS, HB, FB, TE, OLB, LB, C, G, T, DT, DE = range(17)
HIGHER_RATING, BETTER_FIT, STARTER_HURT, RESTS_STARTER, FILLS_GAP = range(5)
MIN = 31
SPEED, AGILITY, COVERAGE, ROUTE, BREAK, HOLD = 0x36, 0x37, 0x3e, 0x3f, 0x41, 0x47
SLOT, COVER, GADGET = ((AGILITY, 40), (ROUTE, 40), (0, 20)), ((COVERAGE, 45), (AGILITY, 35), (0, 20)), ((SPEED, 40), (AGILITY, 30), (HOLD, 20), (BREAK, 10))
# Personnel groups of the disc's own playbooks, by how many formations use them: eleven bytes, kind | place << 5. The game fills them
# from left to right. Receivers are kind 9 (0 X, 1 Z, 2 slot), corners 18 (0 LCB, 1 RCB, 2 nickel, 3 dime).
THREE_WR = ("000525060727082949090a", "000525060727080929490a", "0005250607274909290b0a", "000525060727084929090a", "000525060727080949290a",
            "000525060727082909490a", "000525060727084909290a")
NICKELS, DIMES = ("2e2c0c0d31523010113212", "2c0c2d0d2e0e5210113212"), ("2c0c2d0d722e5210113212", "2c0c2d0d720e5210113212")
# (position, side order, row): the places of one formation; no man may stand in two of them
OFFENSE = ((QB, 0, 0), (HB, 0, 0), (HB, 1, 0), (FB, 0, 0), (WR, 0, 0), (WR, 1, 0), (WR, 0, 1), (WR, 1, 1), (TE, 0, 0), (T, 0, 0), (T, 1, 0), (G, 0, 0), (G, 1, 0), (C, 0, 0))
DEFENSE = ((DE, 0, 0), (DE, 1, 0), (DT, 0, 0), (DT, 1, 0), (DT, 1, 1), (LB, 0, 0), (LB, 1, 0), (LB, 1, 1), (CB, 0, 0), (CB, 1, 0), (CB, 0, 1), (CB, 1, 1), (FS, 0, 0), (SS, 0, 0))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def machine():
    sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/b77")]
    menus = load("menu_preview", ROOT / "tools/menu_look/preview.py")
    for path in (menus.XBE, menus.ROSTER):
        if not path.exists():
            raise unittest.SkipTest(f"{path.name} is absent")

    class Clubs(menus.Ratings):
        def __init__(self):
            super().__init__(menus.XBE.read_bytes(), menus.ROSTER.read_bytes())
            self.uc.mem_protect(0x10000, 0x1500000, self.u.UC_PROT_ALL)
            self.uc.mem_map(CODE, 0x40000)
            with tempfile.TemporaryDirectory() as tmp:       # the build wants a piece of this name
                Path(tmp, "core.c").write_text("")
                body, self.labels = menus.build.code(CODE, STATE, ("../roster_table/reorder", f"{tmp}/core"),
                                                     entries=("reorder_plan", "reorder_apply", "reorder_undo", "reorder_can_undo"))
            self.uc.mem_write(CODE, body)
            for c in range(32):
                self.reserve(self.team(c))
                self.call(0x243790, ecx=self.team(c), budget=5_000_000)       # what the page does when it opens
            self.fresh = self.read(self.ARENA, 0x200000)

        def read(self, at, n):
            return bytes(self.uc.mem_read(at, n))

        def men(self, team):
            return [self.get(team + 4 * i) for i in range(self.read(team + 0x11c, 1)[0])]

        def keep(self, team, men):
            was, jobs = self.men(team), self.read(team + 0x194, 6)
            for i in range(len(was)):
                self.put(team + 4 * i, men[i] if i < len(men) else 0)
            self.uc.mem_write(team + 0x11c, bytes([len(men)]))
            self.uc.mem_write(team + 0x194, bytes(men.index(was[k]) if k < len(was) and was[k] in men else 255 for k in jobs))

        def reserve(self, team):
            """Men out four weeks or more start a MyNFL on the reserve list."""
            self.keep(team, [p for p in self.men(team) if (self.get(p + 0x20) >> 22 & 255) < 4])

        def run(self, name, *args):
            return self.call(self.labels[name], args=args, budget=30_000_000)

        def plan(self, team, room=90):
            n = self.run("reorder_plan", team, OUT, room)
            return [struct.unpack("<4B2I4B", self.read(OUT + 16 * i, 16)) for i in range(min(n, room))]

        def rate(self, p, now=1):
            at = self.STOP + 0x300
            self.uc.mem_write(at, b"\xb8" + struct.pack("<I", 0x246d80) + b"\xff\xd0\xd9\x1d" + struct.pack("<I", OUT + 0x3000) + b"\xc3")
            self.call(at, ecx=p, edx=now, budget=100_000)
            return self.f32(OUT + 0x3000) * 100

        def fit(self, p, want):
            """What the button's table says about a place, counted here again: ratings in percent, 0 = small (170 to 230 pounds)."""
            small = min(100, max(0, (80 - self.read(p + 0x2a, 1)[0]) * 100 // 60))
            return sum((self.read(p + at, 1)[0] if at else small) * share for at, share in want) / 100 * self.rate(p) / self.rate(p, 0)

        def field(self, team, group):
            """The eleven men the game's own line-up builder (0xE89F0) sends out for a personnel group, with its places."""
            sit, live, a, b, ctx, cat, out = (OUT + 0xa000 + 0x100 * i for i in range(7))
            self.uc.mem_write(sit, bytes(0x1000))
            for at, value in ((0xE5FF80, 6), (0xE602B4, 0), (sit + 4, 1), (0xE602EC, sit), (live + 0x1c, team), (live + 8, a), (a + 0xc, b), (0xE60280, live),
                              (0xE5775C + 4 * ((team - self.team(0)) // 500), 1), (self.STACK + 0xb4, 0x18AD4B)):
                self.put(at, value)
            self.uc.mem_write(sit + 0x28, struct.pack("<f", 914.4))
            self.uc.mem_write(b + 4, struct.pack("<f", 1))
            self.uc.mem_write(cat, bytes.fromhex("2b8d000004") + bytes.fromhex(group))
            ctx = OUT + 0xb000
            self.uc.mem_write(ctx, bytes(0x800))
            self.call(0xE80D0, ecx=team, edx=ctx, args=(0, 0), budget=50_000_000)
            self.call(0xE89F0, ecx=ctx, edx=0, args=(cat, 0, out, 0), budget=20_000_000)
            return list(zip(bytes.fromhex(group), struct.unpack("<11I", self.read(out, 44))))

        def position(self, p):
            return self.read(p + 0x35, 1)[0]

        def plays(self, p):
            return (self.get(p + 0x24) >> 28 & 7) < 3

        def hurt(self, p, weeks=3):
            """Out, as the game writes it after a game."""
            self.put(p + 0x20, self.get(p + 0x20) & ~0x3fc00000 | 0x80000000 | weeks << 22)
            self.put(p + 0x24, self.get(p + 0x24) & ~0x70000000 | 0x40000000)

        def chart(self, team):
            out = {}
            for p in self.men(team):
                w = struct.unpack("<H", self.read(p + 0x28, 2))[0]
                for side, row in ((0, w >> 10 & 7), (1, w >> 13)):
                    if row < 7:
                        out.setdefault((self.position(p), side, row), []).append(p)
            return out

        def at(self, team, *place):
            return self.chart(team).get(place, [0])[0]

    return Clubs()


@needs_elf32
@unittest.skipUnless(HAVE, "needs unicorn")
class AutoReorder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.m = machine()
        except ImportError as exc:
            raise unittest.SkipTest(str(exc))

    def setUp(self):
        self.m.uc.mem_write(self.m.ARENA, self.m.fresh)
        self.m.uc.mem_write(STATE, bytes(1024))

    def check(self, team, label=""):
        """Plan, apply, second press, undo: every promise of the button for one club. Returns the plan and the chart it made."""
        m = self.m
        before, state = m.read(m.ARENA, 0x200000), m.read(STATE, 1024)
        plan = m.plan(team)
        self.assertEqual(before, m.read(m.ARENA, 0x200000), f"{label}: the proposal wrote something")
        self.assertEqual(state, m.read(STATE, 1024), f"{label}: the proposal wrote state")
        self.assertEqual(plan[:3], m.plan(team, 3), f"{label}: a small window shows other lines")
        self.assertEqual(len(plan), m.run("reorder_plan", team, OUT, 0))
        m.run("reorder_apply", team)
        after = m.read(m.ARENA, 0x200000)
        men = m.men(team)
        for i, (a, b) in enumerate(zip(before, after)):
            if a == b:
                continue
            at, own = m.ARENA + i, [p for p in men if p <= m.ARENA + i < p + 84]
            if own:
                self.assertIn(at - own[0], (0x29, 0x52), f"{label}: a player's record at +{at - own[0]:#x}")
                if at - own[0] == 0x52:
                    self.assertEqual(a & 0xe0, b & 0xe0, label)
                else:
                    self.assertEqual(a & 3, b & 3, label)
            else:
                self.assertIn(at - team, (0x195, 0x196, 0x199), f"{label}: outside the club's returners")
        chart = m.chart(team)
        for place, who in chart.items():
            self.assertEqual(1, len(who), f"{label}: two men in {place}")
        by = {q: [p for p in men if m.position(p) == q] for q in range(17)}
        for formation in (OFFENSE, DEFENSE):
            seen = {}
            inside = {k: chart.get((k, 0, 1), [0])[0] for k in (WR, CB)}
            for place in formation:
                q, side, row = place
                p = chart.get(place, [0])[0]
                order = sum(1 for x in formation if x[0] == q)
                if not p:
                    self.assertLess(len(by[q]), order, f"{label}: hole at {place}")
                    continue
                if p in seen and place[1:] == (0, 1) and q in inside or q in inside and p == inside[q] and seen.get(p) == (q, 1, 0):
                    # The inside man may be one of the best two: the field goes on to the third man, who then has the next row of both.
                    self.assertEqual((q, 1, 0), seen[p], label)
                    if sum(map(m.plays, by[q])) > 2:
                        third = chart[q, 0, 2][0]
                        self.assertEqual(third, chart[q, 1, 1][0], label)
                        self.assertNotIn(third, (chart[q, 0, 0][0], p), label)
                        self.assertTrue(m.plays(third), label)
                    continue
                if p in seen and place == (q, 1, 1) and p == chart.get((q, 0, 2), [0])[0]:
                    continue
                if p in seen:                            # only when the position has fewer men than places
                    self.assertLess(sum(map(m.plays, by[q])), order, f"{label}: {place} and {seen[p]} are one man")
                seen.setdefault(p, place)
                if not m.plays(p):
                    self.assertFalse([x for x in by[q] if m.plays(x) and x not in [chart.get(y, [0])[0] for y in formation if y[0] == q]],
                                     f"{label}: a hurt man at {place} while a healthy one waits")
        self.assertEqual([], m.plan(team), f"{label}: the second press finds something")
        m.run("reorder_apply", team)
        m.call(0x243790, ecx=team, budget=5_000_000)     # the page opens again
        self.assertEqual(after, m.read(m.ARENA, 0x200000), f"{label}: the order does not stand")
        if plan:
            self.assertEqual(1, m.run("reorder_can_undo", team))
            m.run("reorder_undo", team)
            self.assertEqual(before, m.read(m.ARENA, 0x200000), f"{label}: undo is not exact")
            self.assertEqual(0, m.run("reorder_can_undo", team))
            m.run("reorder_undo", team)
            self.assertEqual(before, m.read(m.ARENA, 0x200000))
            m.run("reorder_apply", team)
            self.assertEqual(after, m.read(m.ARENA, 0x200000), label)
        else:
            self.assertEqual(before, after, label)
        return plan, chart

    def test_all_32_clubs(self):
        for c in range(32):
            plan, chart = self.check(self.m.team(c), self.m.doc.teams[c].abbreviation)
            self.assertTrue(plan)

    def test_the_vikings_better_quarterback_comes_forward(self):
        m, t = self.m, self.m.team(MIN)
        plan, chart = self.check(t, "MIN")
        first = plan[0]
        self.assertEqual((0, 0, 0, HIGHER_RATING), first[:4])
        self.assertEqual((round(m.rate(first[4])), round(m.rate(first[5])), 0), first[6:9])
        self.assertGreater(m.rate(first[5]), m.rate(first[4]) + 8)
        self.assertEqual(first[5], chart[QB, 0, 0][0])

    def test_starting_quarterback_out(self):
        m = self.m
        for c in range(32):
            t = m.team(c)
            m.run("reorder_apply", t)
            first = m.at(t, QB, 0, 0)
            m.hurt(first)
            plan, chart = self.check(t, f"QB out, club {c}")
            others = [p for p in m.men(t) if m.position(p) == QB and m.plays(p)]
            if others:
                self.assertEqual((0, 0, 0, STARTER_HURT, first), plan[0][:5])
                self.assertIn(chart[QB, 0, 0][0], others)

    def test_two_tackles_hurt(self):
        m = self.m
        for c in range(32):
            t = m.team(c)
            m.run("reorder_apply", t)
            for side in (0, 1):
                m.hurt(m.at(t, T, side, 0))
            plan, chart = self.check(t, f"tackles, club {c}")
            if sum(m.plays(p) for p in m.men(t) if m.position(p) == T) >= 2:
                self.assertTrue(m.plays(chart[T, 0, 0][0]) and m.plays(chart[T, 1, 0][0]))

    def test_one_healthy_center_snaps_everywhere(self):
        m = self.m
        for c in range(32):
            t = m.team(c)
            centers = [p for p in m.men(t) if m.position(p) == C]
            for p in centers[1:]:
                m.hurt(p)
            _, chart = self.check(t, f"one center, club {c}")
            self.assertEqual(centers[0], chart[C, 0, 0][0])

    def test_the_real_snapper_keeps_his_job(self):
        m = self.m
        for c in range(32):
            t = m.team(c)
            snapper = m.read(t + 0x198, 1)[0]
            if snapper == 255 or m.position(m.men(t)[snapper]) != C or not m.plays(m.men(t)[snapper]):
                continue
            _, chart = self.check(t, f"snapper, club {c}")
            if sum(m.position(p) == C and m.plays(p) for p in m.men(t)) > 1:
                self.assertEqual(m.men(t)[snapper], chart[C, 0, 1][0])

    def test_the_best_receivers_and_corners_are_on_the_field_and_the_best_inside_man_stands_inside(self):
        m = self.m
        doubles = 0
        for c in range(32):
            t, label = m.team(c), m.doc.teams[c].abbreviation
            m.run("reorder_apply", t)
            for groups, q, want in ((THREE_WR, WR, SLOT), (NICKELS, CB, COVER), (DIMES, CB, COVER)):
                healthy = sorted((p for p in m.men(t) if m.position(p) == q and m.plays(p)), key=m.rate, reverse=True)
                for group in groups:
                    eleven = m.field(t, group)
                    field = [(code >> 5, p) for code, p in eleven if code & 31 == (9 if q == WR else 18)]
                    men = [p for _, p in field]
                    self.assertEqual(len(men), len(set(men)), f"{label}: a man twice")
                    self.assertTrue(all(map(m.plays, men)) or len(healthy) < len(men), f"{label}: a hurt man on the field")
                    rest = [p for p in healthy if p not in [x for _, x in eleven]]     # a corner may help out at safety
                    if rest:                             # near ties under three points keep the present man
                        self.assertLess(m.rate(rest[0]) - min(map(m.rate, men)), 3.01, f"{label} {group}: a better man sits")
                    if len(men) > 3:
                        continue
                    places = dict(field)
                    man = m.at(t, q, 0, 1)
                    double = man == m.at(t, q, 1, 0)
                    doubles += double
                    if not double or group.find("49" if q == WR else "52") < group.find("29" if q == WR else "32"):
                        self.assertEqual(man, places[2], f"{label} {group}: the inside man is not inside")
                    for p in men:
                        gain = m.fit(p, want) - m.fit(man, want)
                        self.assertFalse(gain > 3.1 and gain - m.rate(p) + m.rate(man) > 3.1, f"{label}: a clearly better inside man stands outside")
        self.assertGreater(doubles, 20)

    def test_buffalos_slot_man_keeps_the_slot(self):
        m = self.m
        t = next(m.team(c) for c in range(32) if m.doc.teams[c].abbreviation == "BUF")
        man = m.at(t, WR, 0, 1)
        plan, chart = self.check(t, "BUF")
        self.assertEqual(man, chart[WR, 0, 1][0])
        self.assertFalse([x for x in plan if x[:3] == (3, 9, 0)])

    def test_the_gadget_man_stays_unless_another_is_clearly_better(self):
        m = self.m
        starters = 0
        for c in range(32):
            t, label = m.team(c), m.doc.teams[c].abbreviation
            was = m.at(t, WR, 1, 3)
            m.run("reorder_apply", t)
            now, busy = m.at(t, WR, 1, 3), (m.at(t, WR, 1, 0), m.at(t, WR, 1, 1))
            free = [p for p in m.men(t) if m.position(p) == WR and m.plays(p) and p not in busy]
            if was != now and was in free:
                self.assertGreater(m.fit(now, GADGET), m.fit(was, GADGET) + 5.9, label)
            if now in free:
                near = [p for p in free if m.rate(p) > m.rate(now) - 15]
                self.assertLess(max(m.fit(p, GADGET) for p in near) - m.fit(now, GADGET), 6.1, label)
            if was != now and m.plays(was):              # and never one 15 points worse, a starter would do it
                self.assertGreater(m.rate(now), m.rate(was) - 15, label)
            starters += now == m.at(t, WR, 0, 0)
        self.assertGreater(starters, 5)                  # a starter may hold it

    def test_the_two_best_linebackers_stay_in_nickel(self):
        m = self.m
        for c in range(32):
            t, label = m.team(c), m.doc.teams[c].abbreviation
            old = m.at(t, LB, 0, 0), m.at(t, LB, 1, 0)
            m.run("reorder_apply", t)
            two = m.at(t, LB, 0, 0), m.at(t, LB, 1, 0)
            rest = [p for p in m.men(t) if m.position(p) == LB and m.plays(p) and p not in two]
            if rest:
                self.assertLess(max(map(m.rate, rest)) - min(map(m.rate, two)), 2.01, label)
            if two == old[::-1]:                         # a mere swap of the two: only for a clear gain in fit
                line = {x[1]: x for x in m.plan(t)}
                self.assertFalse(line)
            for group in NICKELS:
                backers = [p for code, p in m.field(t, group) if m.position(p) == LB]
                self.assertLessEqual(set(backers), set(two), label)

    def test_linebackers_swap_only_for_a_clear_gain(self):
        m, t = self.m, self.m.team(MIN)
        m.run("reorder_apply", t)
        a, b = m.at(t, LB, 0, 0), m.at(t, LB, 1, 0)
        m.uc.mem_write(b + 0x36, m.read(a + 0x36, 28))
        self.assertEqual([], m.plan(t))
        for man, tackle, cover in ((a, -4, 2), (b, 2, -2)):  # a little better the other way round: nothing moves
            for at, more in ((0x40, tackle), (0x3e, cover)):
                m.uc.mem_write(man + at, bytes([min(99, max(1, m.read(man + at, 1)[0] + more))]))
        self.assertEqual([], [x for x in m.plan(t) if x[1] in (5, 6)])

    def test_every_line_explains_itself(self):
        m = self.m
        reasons = set()
        for c in range(32):
            t, label = m.team(c), m.doc.teams[c].abbreviation
            plan = m.plan(t)
            chart = m.chart(t)
            m.run("reorder_apply", t)
            for chart_, row, rank, why, was, now, a, b, fit, pad in plan:
                line = f"{label}: chart {chart_} row {row} rank {rank} why {why}: {a} to {b}"
                reasons.add(why)
                self.assertNotEqual(was, now, line)
                self.assertEqual(0, pad)
                self.assertTrue(m.plays(now) or not was, line)
                if (chart_, row) == (3, 4):              # the snapper: no numbers
                    self.assertEqual((0, 0), (a, b))
                    continue
                self.assertEqual(int(why == BETTER_FIT), fit, line)
                self.assertEqual(why == STARTER_HURT, bool(was) and not m.plays(was), line)
                if why in (HIGHER_RATING, BETTER_FIT):
                    self.assertGreaterEqual(b - a, 1 if why == BETTER_FIT else 2, line)
                if not fit:
                    self.assertAlmostEqual(m.rate(now), b, delta=.51, msg=line)
                    self.assertAlmostEqual(m.rate(was) if was and m.plays(was) else 0, a, delta=.51, msg=line)
                if (chart_, row) == (3, 9) and why == BETTER_FIT:
                    self.assertAlmostEqual(m.fit(now, SLOT), b, delta=1.1, msg=line)
                    self.assertAlmostEqual(m.fit(was, SLOT), a, delta=1.1, msg=line)
                if why == RESTS_STARTER:
                    q = m.position(was)
                    self.assertIn(was, [m.at(t, q, side, r) for side, r in ((0, 0), (1, 0), (0, 1), (1, 1), (0, 2))], line)
        self.assertEqual(set(range(5)), reasons)

    def test_nobody_far_worse_fills_a_gap_while_a_better_man_is_there(self):
        """15 points worse, and the man before him healthy: only when that man now has a better place in the same formation
        and every better man of the position has one too."""
        m = self.m
        jobs = {(3, 7): (CB, 1, 0), (3, 8): (CB, 1, 1), (3, 10): (WR, 1, 3), (3, 11): (HB, 1, 1), (3, 12): (HB, 1, 0), (3, 5): (WR, 0, 3), (3, 6): (CB, 0, 3), (1, 4): (LB, 1, 1)}
        far = 0
        for c in range(32):
            t, label = m.team(c), m.doc.teams[c].abbreviation
            plan = m.plan(t)
            m.run("reorder_apply", t)
            chart = m.chart(t)
            for chart_, row, rank, why, was, now, *_ in plan:
                if (chart_, row) not in jobs or not was or not m.plays(was) or m.rate(now) > m.rate(was) - 15 or why in (RESTS_STARTER, BETTER_FIT):
                    continue
                far += 1
                q = jobs[chart_, row][0]
                line = f"{label}: {m.rate(was):.0f} to {m.rate(now):.0f} at {jobs[chart_, row]}"
                self.assertEqual(FILLS_GAP, why, line)
                self.assertIn(was, [chart[k][0] for k in ((q, 0, 0), (q, 1, 0), (q, 0, 1)) if k in chart], line)
                placed = [chart[k][0] for k in OFFENSE + DEFENSE if k in chart and k[0] == q]
                idle = [p for p in m.men(t) if m.position(p) == q and m.plays(p) and p not in placed]
                self.assertLess(max(map(m.rate, idle), default=0), m.rate(now) + 3.01, line)
        self.assertGreater(far, 3)

    def test_the_two_jobs_of_the_backs_go_to_the_best_pair(self):
        m = self.m
        for c in range(32):
            t, label = m.team(c), m.doc.teams[c].abbreviation
            old = m.at(t, HB, 1, 0), m.at(t, HB, 1, 1)
            m.run("reorder_apply", t)
            first, power, third = m.at(t, HB, 0, 0), m.at(t, HB, 1, 0), m.at(t, HB, 1, 1)
            others = [p for p in m.men(t) if m.position(p) == HB and m.plays(p) and p != first]
            if len(others) > 1:
                self.assertTrue({power, third} <= set(others), label)
                if power not in old:                     # the far better of the two carries the ball in short yardage
                    self.assertGreater(m.rate(power), m.rate(third) - 15, label)
        t = m.team(MIN)                                  # Mason first; Jones keeps power, for no third man is within 15 points of him
        backs = sorted((p for p in m.men(t) if m.position(p) == HB and m.plays(p)), key=m.rate, reverse=True)
        self.assertEqual(backs[:2], [m.at(t, HB, 0, 0), m.at(t, HB, 1, 0)])

    def test_the_list_tells_starters_then_jobs_then_backups(self):
        m = self.m
        for c in range(32):
            t, label = m.team(c), m.doc.teams[c].abbreviation
            part = []
            for chart, row, rank, why, was, now, a, b, *_ in m.plan(t):
                job = chart == 3 or (chart, row, rank) == (0, 4, 1)
                part.append(1 if job else 2 if rank else 0)
                if rank == 2 and why == HIGHER_RATING:
                    self.assertGreaterEqual(b - a, 2.5, label)
            self.assertEqual(part, sorted(part), label)

    def test_no_fullback(self):
        m = self.m
        for c in range(32):
            t = m.team(c)
            m.keep(t, [p for p in m.men(t) if m.position(p) != FB])
            _, chart = self.check(t, f"no fullback, club {c}")
            self.assertNotIn((FB, 0, 0), chart)

    def test_the_field_goes_on_to_guards_and_tackles_behind_the_last_center(self):
        """A row holds only men of its position; behind it the game's own list (0xE8410) decides. It starts with our order."""
        m = self.m
        lists, play = OUT + 0x8000, OUT + 0x9000
        for c in range(32):
            t = m.team(c)
            m.run("reorder_apply", t)
            m.uc.mem_write(lists, bytes(0x400))
            m.call(0xE80D0, ecx=t, edx=lists, args=(0, 0), budget=5_000_000)
            kind = m.call(0x221EE0, ecx=C, budget=1000)
            m.uc.mem_write(play, bytes((0, 0, 0, 0, 11)) + bytes([kind] * 11))
            now, seen = m.at(t, C, 0, 0), []
            while now and now not in seen and len(seen) < 11:
                seen.append(now)
                now = m.call(0xE8410, ecx=lists, edx=play, args=(0, 2, now), budget=500_000)
            order = [m.position(p) for p in seen]
            behind = [q for i, q in enumerate(order) if q not in order[:i]]
            self.assertEqual([C, G, T], behind[:3], f"club {c}")
            self.assertEqual(m.at(t, G, 0, 0), next(p for p in seen if m.position(p) == G))

    def test_a_club_with_holes(self):
        import random
        m = self.m
        for seed in range(96):
            self.setUp()
            t, rnd = m.team(seed % 32), random.Random(seed)
            men = m.men(t)
            m.keep(t, [p for p in men if rnd.random() < (.85, .6, .35)[seed % 3]] or men[:1])
            for p in m.men(t):
                if rnd.random() < .2:
                    m.hurt(p, rnd.randrange(1, 17))
            for p in m.men(t):                           # and a chart somebody has thrown about
                if rnd.random() < .5:
                    w = struct.unpack("<H", m.read(p + 0x28, 2))[0]
                    m.uc.mem_write(p + 0x28, struct.pack("<H", w & 0x3ff | rnd.randrange(64) << 10))
                    m.uc.mem_write(p + 0x52, bytes([m.read(p + 0x52, 1)[0] & 0xe0 | rnd.randrange(4)]))
            m.call(0x243790, ecx=t, budget=5_000_000)
            self.check(t, f"holes {seed}")

    def test_one_man_left_for_the_kicks_never_stands_in_both_places(self):
        """The first returner is out (or his place is empty) and the second is the only man of the club who can catch a kick: he
        moves up to first, and the displaced man, never he himself again, stays as second."""
        m = self.m
        for c in range(32):
            for empty in (False, True):
                self.setUp()
                t = m.team(c)
                men = m.men(t)
                first, second = m.read(t + 0x195, 2)
                if first >= len(men) or second >= len(men) or first == second or not m.plays(men[second]) or not 3 <= m.position(men[second]) <= 8:
                    continue
                for p in men:
                    if p != men[second] and 3 <= m.position(p) <= 8:
                        m.hurt(p)
                if empty:
                    m.uc.mem_write(men[first] + 0x52, bytes([m.read(men[first] + 0x52, 1)[0] & ~4]))
                    m.uc.mem_write(t + 0x195, b"\xff")
                m.uc.mem_write(men[second] + 0x52, bytes([m.read(men[second] + 0x52, 1)[0] | 8]))        # locked, as the page does it
                with self.subTest(club=m.doc.teams[c].abbreviation, empty=empty):
                    m.run("reorder_apply", t)
                    now = m.read(t + 0x195, 2)
                    self.assertEqual(men[second], men[now[0]])
                    self.assertNotEqual(now[0], now[1])
                    self.assertNotEqual(0xc, m.read(men[second] + 0x52, 1)[0] & 0xc, "locked in both places")
                    self.assertEqual([], [x for x in m.plan(t) if x[0] == 3 and x[1] == 0], "the second press finds a returner")
                    m.run("reorder_undo", t)
                    self.assertEqual((255 if empty else first, second), tuple(m.read(t + 0x195, 2)))

    def test_near_ties_stay(self):
        m, t = self.m, self.m.team(MIN)
        m.run("reorder_apply", t)
        a, b = m.at(t, QB, 0, 0), m.at(t, QB, 0, 1)
        m.uc.mem_write(b + 0x36, m.read(a + 0x36, 28))
        self.assertEqual([], m.plan(t))
        accuracy = m.read(b + 0x42, 1)[0]
        for n in range(1, 13):
            m.uc.mem_write(b + 0x42, bytes([accuracy + n]))
            better = m.rate(b) - m.rate(a)
            self.assertEqual(better >= 2, bool(m.plan(t)), f"{better:.2f} points better")

    def test_a_man_who_plays_hurt_counts_less(self):
        m, t = self.m, self.m.team(MIN)
        m.run("reorder_apply", t)
        a = m.at(t, QB, 0, 0)
        m.uc.mem_write(a + 0x49, bytes([m.read(a + 0x49, 1)[0]]))
        for kind in range(32):                           # any injury the game itself lets him play with
            for part in range(32):
                word = struct.unpack("<H", m.read(a + 0x28, 2))[0]
                m.uc.mem_write(a + 0x28, struct.pack("<H", word & ~0x3ff | part << 5 | kind))
                if m.call(0x13E190, ecx=a, budget=200_000) < 3 and m.rate(a, 0) - m.rate(a) > 12:
                    plan, chart = self.check(t, "plays hurt")
                    self.assertNotEqual(a, chart[QB, 0, 0][0])
                    return
        self.skipTest("the game has no such injury")

    def test_undo_is_gone_after_a_roster_move_and_for_another_club(self):
        m, t = self.m, self.m.team(MIN)
        self.assertEqual(0, m.run("reorder_can_undo", t))
        m.run("reorder_apply", t)
        self.assertEqual(1, m.run("reorder_can_undo", t))
        self.assertEqual(0, m.run("reorder_can_undo", m.team(0)))
        m.keep(t, m.men(t)[1:])
        chart = m.read(m.ARENA, 0x200000)
        self.assertEqual(0, m.run("reorder_can_undo", t))
        m.run("reorder_undo", t)
        self.assertEqual(chart, m.read(m.ARENA, 0x200000))


if __name__ == "__main__":
    unittest.main()
