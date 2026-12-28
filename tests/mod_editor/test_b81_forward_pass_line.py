"""Illegal forward pass ruling (nfl2k5_forward_pass_line): bytes, build wiring and the game's own release check in Unicorn.

The native tests run FUN_000B2950 (called when the ball leaves the hand) with a passer, a ball and a line of scrimmage
placed by hand.  Only the four calls that report the answer are replaced.  No game boot is claimed.
"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_build_settings as build_settings
from mod_editor.core import nfl2k5_forward_pass_line as fp
from mod_editor.core import nfl2k5_throw_tuning as tt
from mod_editor.core.nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

try:
    import unicorn  # noqa: F401
    HAVE_UNICORN = True
except ImportError:  # pragma: no cover
    HAVE_UNICORN = False

YARD = 91.44


def retail_bytes():
    from tests.nfl2k5_supersim_draft_fixture import retail_bytes as _retail
    return _retail()


class BytesTests(unittest.TestCase):
    def test_apply_replay_digest_and_scope(self):
        retail = retail_bytes()
        self.assertEqual(fp.status(retail), "retail")
        patched, receipt = fp.apply(retail)
        self.assertEqual((fp.status(patched), receipt["code_bytes"]), ("applied", 0))
        off = XbeImage(retail).offset(fp.SITE, fp.SITE_SIZE)
        section = _section_for_offset(_sections(patched), off)
        self.assertEqual(section_digest(patched, section), section.stored_digest)
        allowed = set(range(off, off + fp.SITE_SIZE)) | set(range(section.header_offset + 36, section.header_offset + 56))
        self.assertLessEqual({i for i, (a, b) in enumerate(zip(retail, patched)) if a != b}, allowed)
        self.assertEqual(fp.apply(patched)[0], patched)
        self.assertNotIn("\u2014", fp.BUILD_CAPTION + fp.HELP_TEXT)
        self.assertLessEqual(len(fp.BUILD_CAPTION), 60)

    def test_foreign_refuses(self):
        for base in (retail_bytes(), fp.apply(retail_bytes())[0]):
            for va in (fp.SITE, fp.SITE + fp.SITE_SIZE - 1, fp.CALLER, fp.CALLER + fp.CALLER_SIZE - 1):
                bad = bytearray(base)
                bad[XbeImage(base).offset(va, 1)] ^= 0xFF
                self.assertEqual(fp.status(bytes(bad)), "foreign", hex(va))
                with self.assertRaises(fp.ForwardPassLineError):
                    fp.apply(bytes(bad))

    def test_composes_with_the_lateral_ruling(self):
        retail = retail_bytes()
        both = tt.apply_forward_pass_ruling(fp.apply(retail)[0])[0]
        self.assertEqual(both, fp.apply(tt.apply_forward_pass_ruling(retail)[0])[0])
        self.assertEqual((fp.status(both), tt.forward_pass_ruling_status(both)), ("applied", "applied"))

    def test_other_challengeable_calls_are_untouched(self):
        """Catch, fumble, spot and lateral rulings live in the same block of code.  Every byte around this one ruling stays,
        nothing else calls it, and the shared error gate and error size (0x235EA0, 0x235E30) are the retail ones."""
        retail = retail_bytes()
        before, after = XbeImage(retail), XbeImage(fp.apply(retail)[0])
        for start, end in ((0x234C00, fp.SITE), (fp.SITE + fp.SITE_SIZE, 0x237000), (0xB0000, 0xB8000), (0x157400, 0x159000)):
            self.assertEqual(before.read(start, end - start), after.read(start, end - start))
        text = _sections(retail)[0]
        code = retail[text.raw_offset:text.raw_offset + text.raw_size]
        callers, at = [], -1
        while (at := code.find(b"\xe8", at + 1)) >= 0 and at + 5 <= len(code):
            va = text.virtual_address + at
            if va + 5 + struct.unpack_from("<i", code, at + 1)[0] == fp.SITE:
                callers.append(va)
        self.assertEqual(callers, [0xB29D3])
        self.assertEqual(retail.count(struct.pack("<I", fp.SITE)), 0)      # and no pointer to it

    def test_build_option(self):
        self.assertIs(mod_build.BuildPlan(Path("s"), Path("t")).forward_pass_line, False)
        for name, preset in mod_build.PRESETS.items():
            self.assertIs(preset["forward_pass_line"], name in ("softdrink_advanced", "softdrink_experimental"), name)
        self.assertIn("forward_pass_line", build_settings.FEATURE_KEYS)
        self.assertIs(mod_build.availability()["forward_pass_line"], True)
        on = mod_build.BuildPlan(Path("s"), Path("t"), forward_pass_line=True)
        self.assertTrue(on.wants_xbe_patch())
        self.assertIs(build_settings.to_plan(build_settings.from_plan(on), "s", "t").forward_pass_line, True)


@unittest.skipUnless(HAVE_UNICORN, "unicorn is not installed")
class NativeTests(unittest.TestCase):
    FLAG, FLAG_WRONG, MISSED = "flag", "flag, wrong on purpose", "past the line, not called"

    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.patched = fp.apply(cls.retail)[0]
        cls.machines = {}

    def rule(self, payload, *, ball, feet=(0.0, 0.0), hips=None, direction=1, challenges=True, roll=0.0, may_err=None,
             snapped=True, line=1234.0):
        """The answer for a release; every distance is in yards past the line for the offence."""
        from tests.nfl2k5_supersim_draft_fixture import Machine
        if payload not in self.machines:
            m = self.machines[payload] = Machine(payload, trace_writes=False)
            m.answers = []
            # 0xB2060 throws the flag (EDX the passer); 0x2351D0 / 0x235150 file the play for a coach's challenge
            m.leaf(0xB2060, lambda: (m.answers.append("flag"), m.ret())[1], reason="the flag itself")
            m.leaf(0x2351D0, lambda: (m.answers.append("wrong"), m.ret(pop=4))[1], reason="challenge record")
            m.leaf(0x235150, lambda: (m.answers.append("missed"), m.ret(pop=4))[1], reason="challenge record")
            m.may_err = None
            m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: m.ret(m.may_err) if m.may_err is not None else None,
                          begin=fp.MAY_ERR, end=fp.MAY_ERR)
            m.uc.ctl_flush_tb()
        m = self.machines[payload]
        base = m.ARENA + 0x100000
        m.uc.mem_write(base, bytes(0x2000))
        live, team, other, passer, bones, body, held, phys, play, side, goal = (base + 0x100 * i for i in range(11))
        bones = base + 0x1000
        at = lambda yards: line + direction * yards * YARD
        vec = lambda va, yards: m.uc.mem_write(va, struct.pack("<4f", 100.0, 90.0, at(yards), 1.0))
        m.put(0xE5FC00, held); m.put(held + 0x14, phys); vec(phys, ball)
        m.put(0xE602EC, play); vec(play + 0x10, 0.0)
        m.put(0xE60280, team); m.put(0xE60288, team if snapped else other)
        m.put(team + 8, side); m.put(side + 0xC, goal); m.f32(goal + 4, 5000.0 * direction)
        m.put(passer + 0x38, team); m.put(passer + 4, bones); m.put(passer + 0x18, body)
        vec(body + 0x30, sum(feet) / 2 if hips is None else hips)
        for bone, yards in zip(fp.FOOT_BONES, feet):
            vec(bones + 0x40 * bone + 0x30, yards)
        m.put(0xA8A3B0, 1)                       # Penalty Settings > Illegal Forward Pass
        m.put(0xE6003C, int(challenges)); m.f32(0xBE5048, roll); m.put(0xBE4FA0, 0); m.f32(0xBE5034, 0.0)
        m.may_err = may_err
        m.answers.clear()
        m.call(0xB2950, esi=passer, budget=100_000)
        self.assertEqual(m.reg("ESI"), passer)   # the caller still needs the passer
        return {(): None, ("flag",): self.FLAG, ("flag", "wrong"): self.FLAG_WRONG, ("missed",): self.MISSED}[tuple(m.answers)]

    def test_the_flag_in_the_video(self):
        """A yard behind the line, body and ball, with Challenges on: retail can flag it, this build never does."""
        play = dict(ball=-0.9, feet=(-1.5, -1.0))
        for direction in (1, -1):
            wrong = [r for r in (-1.0, -0.99, -0.9, -0.5) if
                     self.rule(self.retail, **play, direction=direction, roll=r, may_err=1) == self.FLAG_WRONG]
            self.assertTrue(wrong, "retail did not reproduce the wrong flag")
            for roll in (-1.0, -0.99, -0.9, -0.5, 0.0, 0.5, 1.0):
                self.assertIsNone(self.rule(self.patched, **play, direction=direction, roll=roll, may_err=1))

    def test_behind_on_and_past_the_line(self):
        cases = (  # ball, feet, hips, this build, retail (no referee error)
            (-1.0, (-2.0, -1.5), None, None, None),                 # behind
            (-0.05, (-0.6, -0.1), None, None, None),                # the ball just short of it
            (0.0, (-0.6, -0.1), None, None, self.FLAG),             # exactly on it: retail already flags that
            (0.3, (-0.6, -0.1), None, None, self.FLAG),             # only the arm and ball past it
            (0.9, (-0.1, 0.8), None, None, self.FLAG),              # one foot still behind
            (0.9, (0.05, 0.8), None, None, self.FLAG),              # the back foot still on it
            (1.2, (0.4, 0.9), 0.1, None, self.FLAG),                # hips still on it
            (0.1, (0.5, 0.9), None, None, self.FLAG),               # the ball itself still on it
            (0.9, (0.3, 0.8), None, self.FLAG, self.FLAG),          # everything past it
            (3.0, (2.0, 2.6), None, self.FLAG, self.FLAG),          # well past
        )
        for direction in (1, -1):
            for line in (1234.0, -3000.0, 0.0):
                for ball, feet, hips, ours, theirs in cases:
                    for challenges in (False, True):
                        with self.subTest(ball=ball, feet=feet, direction=direction, line=line, challenges=challenges):
                            facts = dict(ball=ball, feet=feet, hips=hips, direction=direction, line=line,
                                         challenges=challenges, may_err=0)
                            self.assertEqual(self.rule(self.patched, **facts), ours)
                            self.assertEqual(self.rule(self.retail, **facts), theirs)

    def test_no_referee_error_ever_flags_a_legal_pass_and_real_ones_match_retail(self):
        for direction in (1, -1):
            for step in range(-8, 13):
                ball = step * 0.25 + 0.01            # off the exact ties, which float rounding decides
                for back in (-0.8, -0.3):
                    feet = (ball + back, ball)
                    past = min(ball, *feet, sum(feet) / 2) * YARD > fp.MARGIN_CM
                    for roll in (-1.0, -0.7, -0.2, 0.2, 0.7, 1.0):
                        facts = dict(ball=ball, feet=feet, direction=direction, roll=roll, may_err=1)
                        ours, theirs = self.rule(self.patched, **facts), self.rule(self.retail, **facts)
                        with self.subTest(**facts):
                            if past:
                                self.assertEqual(ours, theirs)     # the flag, or the challengeable miss, as before
                                self.assertIn(ours, (self.FLAG, self.MISSED))
                            else:
                                self.assertIsNone(ours)

    def test_a_clear_one_is_always_flagged(self):
        """From two yards past the line on, no referee error (at most 1.2 yards) can hide it."""
        for direction in (1, -1):
            for past in (2.0, 3.0, 8.0):
                for roll in (-1.0, -0.6, 0.0, 0.6, 0.9, 1.0):
                    for may_err in (0, 1, None):
                        self.assertEqual(self.rule(self.patched, ball=past + 0.6, feet=(past, past + 0.5), direction=direction,
                                                   roll=roll, may_err=may_err), self.FLAG)

    def test_a_scrambler_with_the_back_foot_behind_the_line_is_not(self):
        for direction in (1, -1):
            for bones in ((-0.1, 0.8), (0.8, -0.1)):               # either foot can be the back one
                for roll in (-1.0, 0.0, 1.0):
                    for may_err in (0, 1):
                        self.assertIsNone(self.rule(self.patched, ball=1.1, feet=bones, hips=0.4, direction=direction,
                                                    roll=roll, may_err=may_err))

    def test_a_pass_after_a_change_of_possession_is_still_illegal(self):
        for ball in (-3.0, 3.0):
            for payload in (self.retail, self.patched):
                self.assertEqual(self.rule(payload, ball=ball, feet=(ball, ball), snapped=False), self.FLAG)

    def test_the_games_own_error_gate_runs(self):
        """Without the stand-in: Challenges off can never err, and no roll flags the video's pass."""
        for roll in [i / 20 for i in range(-20, 21)]:
            self.assertEqual(self.rule(self.patched, ball=3.0, feet=(2.0, 2.6), challenges=False, roll=roll), self.FLAG)
            self.assertIsNone(self.rule(self.patched, ball=-0.9, feet=(-1.5, -1.0), roll=roll))


if __name__ == "__main__":
    unittest.main()
