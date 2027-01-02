"""MyCareer's camera keeps MyPlayer in the picture on defense and on kicks (beta 81.2, lane careercam).

Measured in the running game on v0.10.1: with a safety the line-up showed him in 4 of 100 frames and he came into the
picture up to 2.4 seconds after the snap; during the play he slid out again and again. Two causes: the subject was the ball
until the snap, and after it the solver 0x5F760 aimed ahead with the ball's speed at his place.

Here the installed program runs as x86: the focus hook at 0xA5947 in every play phase, camera state, camera row, play kind and
side, the turn hook at 0x88480 and 0x88505, the hooks that were written shorter to make the room, and the update of a v0.10.1 program in
place. The picture itself (every position, stadium and edition) is measured in the running game: hotfix-812/CAREERCAM.md.
"""
from pathlib import Path
import collections
import hashlib
import itertools
import random
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import build_choices
from mod_editor.core import nfl2k5_my_career_home as home
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_my_career_mode_code as now
from mod_editor.core import nfl2k5_my_career_mode_code_b81 as released
from mod_editor.core.nfl2k5_cave_oracle import RETAIL_SHA256, XbeImage
from tests.nfl2k5_my_career_fixture import HAVE_UC, XBE

CAMERA, STATE, PHASE, KIND, OFFENSE, DEFENSE, SNAPS = 0xB665F0, 0xB616C0, 0xE602B8, 0xE602BC, 0xE60280, 0xE60284, 0xE60288
HOME, AWAY = 0xE5FC20, 0xE5FC60
SAFETY_KICK, KICKOFF, FIELD_GOAL, PASS, RUN, PUNT = range(1, 7)
LINE_UP = (8, 9, 10, 11, 12)
MOVED = {"camera", "camera_focus", "mode_camera_focus", "mode_camera_pick", "mode_camera_dir", "mode_roster_club",
         # the binding code, written shorter for the camera's aim on offense; only MyCareer's own code calls it
         "focus_begin", "rebind", "copy_second", "copy_valid", "copy_find", "copy_found", "copy_done", "bind_start", "bind_loop",
         "bind_controller", "bind_cpu", "bind_detach", "bind_next", "bind_complete", "bind_registered", "bind_bad", "bind_all_cpu", "bind_done"}
WIDE, INSIDE, LEFT_OVER = 1000, 900, 2752        # the aim moves for a man further than this to the side of the ball; the word in MyCareer's memory


def wanted(row, state, phase, kind, mine, snaps):
    """(subject is MyPlayer, his own speed too) for MyPlayer on the field, not more than 10 meters to the side of the ball."""
    if row == 6 or state == 7:
        return False, False
    new = mine != snaps or kind in (SAFETY_KICK, KICKOFF, PUNT)
    if phase == 14:
        return True, new or kind != FIELD_GOAL
    return (True, True) if new and state in LINE_UP else (False, False)


def rng_choice(case):
    return (0xB30C4C, 0xB321A0, 0xB40000)[case // 4 % 3]


class CareerCameraStaticTests(unittest.TestCase):
    def test_only_the_camera_block_changed_and_every_shared_place_stays(self):
        self.assertEqual(len(now.CODE), len(released.CODE))
        gone = set(released.LABELS) - set(now.LABELS)
        self.assertEqual(gone, {"camera_focus", "camera_done", "camera_left", "camera_retail", "focus_done", "bind_clear", "bind_bad_done"})
        moved = {n for n, at in released.LABELS.items() if n in now.LABELS and now.LABELS[n] != at}
        self.assertLessEqual(moved, MOVED)
        L = released.LABELS
        places = ((L["copy"], L["attach"]), (L["cpu_retail"], L["fixture_key"]), (L["inline_load_begin"], L["mode_ff_dialog"]), (L["human_eax"], L["mode_art_input"]))
        rest = [i for i in range(len(now.CODE)) if not any(a <= i < b for a, b in places)]
        self.assertTrue(all(now.CODE[i] == released.CODE[i] for i in rest))
        # the references are the same too: to the same function, where one moved
        moves = {at: now.LABELS[n] for n, at in released.LABELS.items() if n in moved}
        keep = lambda module, to: [r if r[2] != "code" else (*r[:3], to.get(r[3], r[3])) for r in module.RELOCATIONS if not any(a <= r[0] < b for a, b in places)]
        self.assertEqual(keep(now, {}), keep(released, moves))

    def test_career_home_and_the_save_footer_link_to_nothing_that_moved(self):
        from mod_editor.core import nfl2k5_my_career_home_code as section
        self.assertFalse({r[2] for r in section.RELOCATIONS} & MOVED)
        for name in ("inline_size", "inline_save", "inline_load_end", "inline_admission"):
            self.assertEqual(now.LABELS[name], released.LABELS[name])

    def test_the_released_program_is_the_one_v0_10_1_shipped(self):
        self.assertEqual(hashlib.sha256(released.CODE).hexdigest(), "0df26e8db95273ebf1c915d3cf7ab3f8b5dc48a5003fa64ddb7f5f7a0eabb284")


@unittest.skipUnless(build_choices.CAREER_CAMERA, "the camera is out of this release (build_choices.CAREER_CAMERA)")
@unittest.skipUnless(HAVE_UC and XBE.is_file(), "pinned USA XBE and Unicorn required")
class CareerCameraNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = XBE.read_bytes()
        if hashlib.sha256(cls.retail).hexdigest() != RETAIL_SHA256:
            raise unittest.SkipTest("retail XBE pin differs")
        cls.payload = mode.apply(cls.retail)[0]
        cls.before = cls.as_released(cls.payload)

    @staticmethod
    def as_released(payload, with_home=False):
        """What v0.10.1 wrote: this program with the older runtime and its hooks."""
        code, data = mode.legacy.allocations(payload)
        fields = mode._home_fields_at(code["va"], data["va"], False) if with_home else None
        blob = mode.code_for(code["va"], data["va"], home=fields)[0]
        older = mode.code_for(code["va"], data["va"], home=fields, previous=mode.RELEASED_81)[0]
        out, _ = mode.space.install_code(payload, mode.OWNER, older, previous=blob)
        was = {(n, va): after for n, va, _b, after in mode.sites(code["va"], data["va"], previous=mode.RELEASED_81)}
        edits = [(n, va, after, was.get((n, va), before)) for n, va, before, after in mode.sites(code["va"], data["va"])]
        return mode.rdata.apply(out, [e for e in edits if e[2] != e[3]], "the released program")[0]

    def machine(self, position=5, away=False, payload=None):
        from tests.nfl2k5_my_career_mode_fixture import Machine
        from tests.mod_editor.test_nfl2k5_my_career_control import ControlTests
        m = Machine(payload or self.payload)
        if payload is not None:
            m.labels = mode.code_for(m.code["va"], m.state, previous=mode.previous_revision(payload))[1]
        m.me, m.side = ControlTests().load(m, position, away)
        self.assertEqual(m.call("mode_unit_present"), m.me)
        m.place = m.BODIES + 0x1C000
        m.put(m.me + 0x18, m.place); m.put(m.state + 2580, 2)
        return m

    def aim(self, m, me=(300.0, 90.0, -700.0), ball=(-50.0, 11.0, -400.0), **words):
        """The focus hook as the solver's caller makes it, MyPlayer and the ball at two places: (point, speed's address) the
        solver gets. The point is the caller's own copy of the ball's place, or MyPlayer's place; everything else untouched."""
        for va, value in words.items():
            m.put(globals()[va], value)
        at = m.BODIES + 0x1D000; args = (0x3C888889, at, at + 16, at + 32, at + 48, 0x3F800000)
        m.uc.mem_write(at, struct.pack("<16f", *ball, 1.0, *range(12))); m.uc.mem_write(m.place + 0x30, struct.pack("<8f", *me, 1.0, 3, 4, 5, 6))
        m.call("mode_camera_focus", args=args, stop=0x5F760, ecx=3, edx=4, ebx=5, esi=6)
        sp = m.reg("ESP"); got = [m.get(sp + 4 + 4 * i) for i in range(6)]
        self.assertEqual([m.reg(r) for r in ("ECX", "EDX", "EBX", "ESI", "EDI", "EBP")], [3, 4, 5, 6, 0x33333333, 0x44444444])
        self.assertEqual((got[0], got[3:]), (args[0], list(args[3:])))
        self.assertIn(got[1], (at, m.place + 0x30)); self.assertIn(got[2], (at + 16, m.place + 0x40))
        self.assertEqual(struct.unpack("<12f", m.uc.mem_read(at + 16, 48)), tuple(range(12)))
        self.assertEqual(struct.unpack("<8f", m.uc.mem_read(m.place + 0x30, 32)), (*me, 1.0, 3, 4, 5, 6))
        return struct.unpack("<3f", m.uc.mem_read(got[1], 12)), "me" if got[2] == m.place + 0x40 else "ball"

    def subject(self, m, **words):
        m.put(m.state + LEFT_OVER, 0)
        place, speed = self.aim(m, **words)
        return {(300.0, 90.0, -700.0): "me", (-50.0, 11.0, -400.0): "ball"}[place], speed

    def test_the_subject_in_every_phase_state_row_kind_and_side(self):
        for position, away in ((5, False), (0, True)):
            with self.machine(position, away) as m:
                other = AWAY if m.side == HOME else HOME
                for snaps, kind in itertools.product((m.side, other), range(0, 7)):
                    for row, state, phase in itertools.chain(
                            itertools.product((0, 6), range(29), (12, 14, 18)),
                            itertools.product((1, 2, 3, 4, 5, 7), (7, 8, 11, 12, 15, 16, 20), (11, 13, 14, 15)),
                            itertools.product((0,), (11, 16), range(22))):
                        place, speed = wanted(row, state, phase, kind, m.side, snaps) if kind else (None, None)
                        if kind == 0:
                            continue
                        got = self.subject(m, CAMERA=row, STATE=state, PHASE=phase, KIND=kind, SNAPS=snaps)
                        self.assertEqual(got, ("me" if place else "ball", "me" if speed else "ball"),
                                         dict(row=row, state=state, phase=phase, kind=kind, snaps=snaps == m.side))

    def test_the_team_that_snaps_keeps_its_line_up_picture_and_a_field_goal_is_as_released(self):
        """Pass, run and field goal: every row, state and phase, MyPlayer on the team that snaps, old and new side by side. Only his
        own speed while the ball is live is new, and not on a field goal."""
        for position in (0, 3, 7, 9, 14):
            with self.machine(position) as new, self.machine(position, payload=self.before) as old:
                for kind, row, state, phase in itertools.product((3, 4, 5), range(8), (5, 7, 8, 9, 11, 12, 13, 15, 16, 20), (5, 11, 12, 13, 14, 15, 18)):
                    words = dict(CAMERA=row, STATE=state, PHASE=phase, KIND=kind, SNAPS=new.side)
                    a, b = self.subject(new, **words), self.subject(old, **words)
                    if b[0] == "me" and kind != FIELD_GOAL:
                        self.assertEqual((a, b), (("me", "me"), ("me", "ball")), words)
                    else:
                        self.assertEqual(a, b, words)

    def test_a_man_outside_the_picture_before_the_snap(self):
        """Measured: the line-up picture shows a little more than 10 meters to each side of the ball. Within them the aim is the
        ball's own place to the byte; for a man further out it goes along, 9 meters inside of him, so he, the ball and the far
        tackle are in the picture."""
        line_up = dict(CAMERA=0, STATE=11, PHASE=12)
        with self.machine(3) as m:
            for kind, ball, side in itertools.product((PASS, RUN), (-285.0, 2.0, 285.0), (-1, 1)):
                for far in (0, 300, 700, 950, 999, 1000, *range(1002, 2002, 7), 1454, 1545):
                    place, speed = self.aim(m, me=(ball + side * far, 90.0, -430.0), ball=(ball, 11.0, -400.0), KIND=kind, SNAPS=m.side, **line_up)
                    left = struct.unpack("<f", m.uc.mem_read(m.state + LEFT_OVER, 4))[0]
                    self.assertEqual((place[1:], speed), ((11.0, -400.0), "ball"))
                    if far <= WIDE:
                        self.assertEqual((place[0], left), (ball, 0.0))
                        continue
                    self.assertAlmostEqual(place[0], ball + side * (far - INSIDE), delta=1.1)
                    self.assertAlmostEqual(left, place[0] - ball - side * far, delta=0.01)
                    if far < 1560:                                                        # the widest measured; the picture is 11.4 meters to each side there
                        self.assertLess(max(abs(place[0] - ball) + 310, abs(left)), 1000)  # the far tackle stands 3 meters from the ball
            # not for the other team, a kick or another camera state: there it is what it was
            for words in (dict(KIND=PUNT, SNAPS=m.side), dict(KIND=PASS, SNAPS=1)):
                place, speed = self.aim(m, me=(1500.0, 90.0, -430.0), **words, **line_up)
                self.assertEqual((place, speed), ((1500.0, 90.0, -430.0), "me"))
            for words in (dict(STATE=13, PHASE=12), dict(STATE=7, PHASE=12), dict(STATE=11, PHASE=12, CAMERA=6)):
                self.assertEqual(self.aim(m, me=(1500.0, 90.0, -430.0), **dict(dict(KIND=PASS, SNAPS=m.side, CAMERA=0), **words)), ((-50.0, 11.0, -400.0), "ball"))

    def test_the_hand_over_at_the_snap_has_no_step(self):
        """The distance between the aim and him goes away by a twentieth a frame; for a man who stood in the picture there is none."""
        with self.machine(3) as m:
            for side in (-1, 1):
                me = (side * 1545.0, 90.0, -430.0); words = dict(me=me, ball=(0.0, 11.0, -400.0), CAMERA=0, KIND=PASS, SNAPS=m.side)
                before = self.aim(m, STATE=11, PHASE=13, **words)[0][0]; self.assertAlmostEqual(before, side * (1545 - INSIDE), delta=1.1)
                gap = before - me[0]
                for frame in range(1, 400):
                    place, speed = self.aim(m, STATE=15, PHASE=14, **words)
                    gap *= 0.95
                    self.assertAlmostEqual(place[0] - me[0], gap, delta=0.2); self.assertEqual((place[1:], speed), (me[1:], "me"))
                self.assertEqual(place, me)                                           # and then it is his place to the byte
                self.aim(m, STATE=11, PHASE=13, **words)                              # a penalty before the snap, then he stands close
                close = dict(words, me=(side * 900.0, 90.0, -430.0))
                self.assertEqual(self.aim(m, STATE=11, PHASE=12, **close), ((0.0, 11.0, -400.0), "ball"))
                self.assertEqual(self.aim(m, STATE=15, PHASE=14, **close), (close["me"], "me"))

    def test_the_shorter_binding_code_does_what_it_did(self):
        """rebind and the match copy's hook were written shorter for the camera: 1,200 lists, good and broken, on both programs; every
        word of MyCareer's memory, the bodies, the controllers and the game's words the same, and every register."""
        rng = random.Random(812)
        def spans(m):
            return ((m.state, 4096), (m.BODIES + 0x8000, 0x3000), (0xBD8000, 0x1600), (0xE5FC00, 0x100), (0xBE4D00, 0x200), (0xB30C00, 0x3000))
        with self.machine(0) as new, self.machine(0, payload=self.before) as old:
            for m in (new, old):
                m.calls = []
                m.replace_stub(0x1565F0, lambda m=m: (m.calls.append((m.reg("ECX"), m.reg("EDX"))), m.ret()))
            base = [bytes(new.uc.mem_read(a, n)) for a, n in spans(new)]; B = new.BODIES + 0x8000
            self.assertEqual(new.state, old.state)
            ends = collections.Counter()
            for case in range(1200):
                n = rng.choice((0, 1, 2, 22, 22, 22, 40)); mine = rng.randrange(0, max(1, n)); edits = [(0xE60268, B if n else 0)]
                twice = rng.random() < .08
                for i in range(n):
                    body = B + 0x100 * i; controller = 0xBD8210 + 36 * i
                    if rng.random() < .01: controller = rng.choice((0, 0xBD8210 - 36, 0xBD8210 + 36 * 128, 0xBD8210 + 36 * 127, 0xBD8210 + 36 * i + 4, 4, 0xFFFFFFF0))
                    edits += [(body + 0xC, controller), (body + 0x30, body + 0x100 if i + 1 < n else B if rng.random() < .03 else 0),
                              (body + 0x3C, 0xB30C4C + 84 * (0 if i == mine or twice and i == 0 else 1 + i % 50)), (body + 0x48, int(rng.random() < .06)),
                              (body + 0x44, rng.randrange(1 << 32))]
                    if 0xBD8210 <= controller < 0xBD8210 + 36 * 128 and controller % 4 == 0:
                        edits += [(controller + 4 * j, rng.randrange(1 << 32)) for j in range(4, 9)] + [(controller, rng.choice((0, 1, 0xFFFFFFFF)))]
                edits += [(new.state + 2564, rng.choice((0xB30C4C, 0xB30C4C, 0xB30C4C, 0, 0xB30C4C + 84 * 3))), (new.state + 2584, rng.choice((0, B + 0x100 * mine, B))),
                          (new.state + 2708, int(rng.random() < .15)), (new.state + 32, rng.choice((0, 0, 1, 3))), (new.state, 0 if rng.random() < .05 else 0x4251434D)]
                got = []
                for m in (new, old):
                    for (a, _n), data in zip(spans(m), base): m.uc.mem_write(a, data)
                    for a, v in edits: m.put(a, v)
                    m.calls.clear()
                    if case % 4 == 3:                                                 # the match copy's hook: the team's list into one of two places
                        m.call("copy", ecx=m.team, edx=rng_choice(case))
                    else:
                        m.call("rebind")
                    got.append((list(m.calls), [m.reg(r) for r in ("EAX", "EBX", "ECX", "EDX", "ESI", "EDI", "EBP", "ESP", "EFLAGS")],
                                [bytes(m.uc.mem_read(a, n)) for a, n in spans(m)]))
                self.assertEqual(got[0], got[1], f"case {case}")
                ends["bound" if new.get(new.state + 2568) else "none"] += 1; ends["broken list"] += new.get(new.state + 2576) == 4
            self.assertGreater(min(ends["bound"], ends["none"], ends["broken list"]), 60, ends)

    def test_the_cpu_club_question_outside_his_menus_is_the_games_own(self):
        for payload in (self.payload, self.before):
            with self.machine(payload=payload) as m:
                seen = []
                m.replace_stub(0xC4CA0, lambda: (seen.append(m.reg("ECX")), m.ret(7)))
                m.replace_stub(0xC4D55, lambda: (seen.append([m.reg(r) for r in ("EAX", "ESP", "EDX")]), m.ret(8)))
                self.assertEqual((m.call("cpu_retail", ecx=5, edx=9), seen), (8, [5, [7, m.STACK, 9]]))

    def test_off_the_field_or_outside_his_career_it_is_the_games_own_camera(self):
        for case in ("unbound", "disabled", "quit", "no place"):
            with self.subTest(case=case), self.machine() as m:
                self.assertEqual(self.subject(m, CAMERA=0, STATE=11, PHASE=12, KIND=PASS, SNAPS=AWAY if m.side == HOME else HOME), ("me", "me"))
                m.put({"unbound": m.state + 2568, "disabled": 0xE576A0, "quit": m.state, "no place": m.me + 0x18}[case], 0)
                for state, phase, kind in itertools.product((8, 11, 15, 16), (12, 14), (2, 4, 6)):
                    self.assertEqual(self.subject(m, CAMERA=0, STATE=state, PHASE=phase, KIND=kind), ("ball", "ball"))

    def test_a_turnover_does_not_swing_his_camera(self):
        """0x88410 (an interception, a fumble) and 0x88490 (every frame: the catch of a kick) keep the offense's direction; the
        game's swing 0xA5AA0 follows only without MyPlayer on the field."""
        for bound, place in itertools.product((True, False), (0x88410, 0x88490)):
            with self.subTest(bound=bound, place=hex(place)), self.machine(4) as m:
                at = m.BODIES + 0x1E000
                for address, value in ((m.get(OFFENSE) + 8, at), (at + 0xC, at + 0x100), (at + 0x104, 0xBF800000), (0xB61760, 0x3F800000), (PHASE, 14)):
                    m.put(address, value)
                if not bound:
                    m.put(m.state + 2568, 0)
                swings = []; m.replace_stub(0xA5AA0, lambda: (swings.append(1), m.ret()))
                m.call(place, ebx=5, esi=6)
                self.assertEqual((m.get(0xB61760), len(swings)), (0xBF800000, 0 if bound else 1))
                self.assertEqual([m.reg(r) for r in ("EBX", "ESI", "EDI")], [5, 6, 0x33333333])
                m.call(0x88490); self.assertEqual(len(swings), 0 if bound else 1)            # the same direction: nothing

    def test_the_camera_choice_hook_answers_as_released(self):
        """0xA5490: every camera row, career option, and the spectator word of the camera owner."""
        for payload in (self.payload, self.before):
            with self.machine(payload=payload) as m:
                got = []
                for owner, choice, row, on in itertools.product((0, 1), (0, 1, 2), range(8), (1, 0)):
                    m.uc.mem_write(0xA54C3, b"\x90\x90" if owner else b"\x7e\x06")
                    m.put(m.state + 36, choice); m.put(CAMERA, row); m.put(0xB665F4, 0); m.put(0xE576A0, 2 if on else 0)
                    native = []
                    m.replace_stub(0xA5495, lambda: (native.append(m.reg("EDI")), m.uc.reg_write(m.u.x86_const.UC_X86_REG_ESP, m.reg("ESP") + 12), m.ret()))
                    m.call(0xA5490, ebx=5, esi=6)
                    got.append((owner, choice, row, on, m.get(CAMERA), m.get(0xB665F4), native))
                if payload is self.payload:
                    first = got
                    for owner, choice, row, on, camera, cut, native in got:
                        own = not owner and on and row != 6 and choice < 2 and choice != row
                        self.assertEqual((camera, cut), (choice, 1) if own else (row, 0))
                        self.assertEqual(native, [] if not owner and on else [0])
                else:
                    self.assertEqual(got, first)

    def test_the_shorter_hooks_answer_as_released(self):
        def run(payload):
            with self.machine(0, payload=payload) as m:
                out = []
                # 0x8970B: who is a person at the camera's first choice (ZF at the JNE 0x89712)
                for present, word in itertools.product((1, 0), (0, 3)):
                    m.put(m.state + 2568, m.me if present else 0); m.put(0xE5FC50, word)
                    seen = []
                    for va, name in ((0x89722, "person"), (0x89714, "else")):
                        m.replace_stub(va, lambda name=name: (seen.append(name), m.ret()))
                    m.call(0x8970B, ebx=5, esi=6); out.append((seen, [m.reg(r) for r in ("EBX", "ESI", "EDI")]))
                m.put(m.state + 2568, m.me)
                # the franchise roster's first club
                m.replace_stub(0x2B8020, lambda: m.ret())
                for inline, phase, club in itertools.product((2, 1), (3, 1), (0, 31, 32, 0xFFFFFFFF)):
                    m.put(m.state + 2580, inline); m.put(m.state + 24, phase); m.put(m.state + 56, club); m.put(0xACECD4, 77)
                    m.call("mode_roster_club"); out.append(m.get(0xACECD4))
                m.put(m.state + 2580, 2); m.put(m.state + 24, 3)
                # MOV/TEST adapters: answer in ECX, EAX kept, ZF with the answer
                for block in (0xE5FC20, 0xE5FC60):
                    for person in (0, 1):
                        m.put(block + 0x30, person); m.call("human_eax", eax=block, ecx=9, edx=8)
                        out.append((m.reg("EAX"), bool(m.reg("ECX")), m.reg("EDX"), bool(m.reg("EFLAGS") & 0x40)))
                # a load begins: the same ten words cleared, the others kept
                for i in range(0, 4096, 4):
                    m.put(m.state + i, 0x1000 + i)
                m.replace_stub(0x16AB70, lambda: m.ret(m.reg("EAX")))
                m.call("inline_load_begin", eax=1, ecx=2, edx=3)
                out.append(([i for i in range(0, 4096, 4) if m.get(m.state + i) != 0x1000 + i], [m.reg(r) for r in ("EAX", "ECX", "EDX")]))
                return out
        new, old = run(self.payload), run(self.before)
        self.assertEqual(new, old)
        self.assertEqual(new[-1], ([0, 2560, 2564, 2568, 2660, 2664, 2708, 2716, 2732, 2740], [1, 2, 3]))

    def test_a_v0_10_1_program_is_brought_up_to_this_release_in_place(self):
        self.assertEqual((mode.status(self.before), mode.previous_revision(self.before)), ("previous", "beta-81"))
        self.assertFalse(mode.installed_previous(self.before))           # the save footer may chain to it
        fixed, receipt = mode.apply(self.before)
        self.assertEqual(receipt["upgraded_from"], "beta-81")
        self.assertEqual(hashlib.sha256(fixed).hexdigest(), hashlib.sha256(self.payload).hexdigest())
        self.assertEqual(mode.status(fixed), "applied")
        self.assertTrue(mode.apply(fixed)[1]["already_applied"])

    def test_with_career_home_too(self):
        complete = home.apply(self.payload)[0]
        older = self.as_released(complete, with_home=True)
        self.assertEqual((mode.status(older), home.status(older)), ("previous", "previous"))
        fixed = mode.apply(older)[0]
        self.assertEqual(hashlib.sha256(fixed).hexdigest(), hashlib.sha256(complete).hexdigest())
        self.assertEqual((mode.status(fixed), home.status(fixed)), ("applied", "applied"))

    def test_beta_79_and_beta_80_stay_a_rebuild(self):
        code, data = mode.legacy.allocations(self.payload)
        blob = mode.code_for(code["va"], data["va"])[0]
        for revision in ("beta-79", "beta-80"):
            older = mode.code_for(code["va"], data["va"], previous=revision)[0]
            image, _ = mode.space.install_code(self.payload, mode.OWNER, older, previous=blob)
            self.assertEqual(mode.previous_revision(image), revision)
            self.assertTrue(mode.installed_previous(image))
            with self.assertRaises(ValueError):
                mode.apply(image)


if __name__ == "__main__":
    unittest.main()
