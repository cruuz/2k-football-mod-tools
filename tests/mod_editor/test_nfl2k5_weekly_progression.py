"""b778 pg1: franchise in-season weekly progression (nfl2k5_weekly_progression).

The installed cave runs in Unicorn on the patched retail executable with the per-player merge 0x1334B0 and the
current-season stat reader 0x14EE40 mocked (the merge adds one game's line); every player record must come out
exactly as the documented rule says. Also: exact hook bytes, foreign refusal, the plain path in other modes,
callee-saved registers and stack, presets and late-owner order. The pinned USA retail default.xbe is read from
NFL2K5_RETAIL_EXTRACTION (skipped when absent).
"""
from pathlib import Path
import random
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_build_settings as settings
from mod_editor.core import nfl2k5_progression as prog
from mod_editor.core import nfl2k5_weekly_progression as wp
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe, repin_edit

try:
    import unicorn as uc
    from unicorn import x86_const as x86
except ImportError:  # pragma: no cover
    uc = x86 = None

WORLD, STACK, SENTINEL = 0x03000000, 0x03800000, 0x03F00000
SAVED = ("EBX", "EBP", "ESI", "EDI")


def model(rec, ptr, week, line, played, *, league=2, stage=8):
    """The documented rule, in Python: returns the record after this game's weekly step."""
    out = bytearray(rec)
    pos = rec[0x35]
    if league != wp.LEAGUE_FRANCHISE or stage != wp.STAGE_REGULAR or pos > 16:
        return bytes(out)
    cls = prog.CLASS_OF[prog.POSITIONS[pos]]
    fields, kind, good, poor, young_max, old_from, keys = wp.RULES[cls]
    if kind == wp.KIND_NONE or rec[0x23] & 0x80:
        return bytes(out)
    d = [line.get(f, 0) for f in fields] + [0] * (4 - len(fields))
    verdict = 0
    if played <= 0:
        verdict = -1
    elif kind == wp.KIND_PLAYED:
        verdict = 1
    else:
        if kind == wp.KIND_QB:
            if d[0] < wp.QB_MIN_ATTEMPTS:
                value = None
            else:
                value = int((d[1] + 20 * d[2] - 45 * d[3]) * 10 / d[0])
        else:
            value = d[0] + d[1]
        if value is not None:
            verdict = 1 if value >= good else -1 if value <= poor else 0
    years = (struct.unpack_from("<I", rec, 0x24)[0] >> 8) & 31
    h = ((ptr >> 2) + week) & 0xFFFFFFFF
    if verdict == 1 and years <= young_max and not h & wp.GOOD_MASK:
        for k in keys:                       # b81 league-aging: YOUNG_STEP (2) a good game; #47c: never past 95
            if out[k] < wp.STEP_CEILING + 1 - wp.YOUNG_STEP:
                out[k] += wp.YOUNG_STEP
    elif verdict == -1 and years >= old_from and not h & wp.OLD_MASK:
        if out[wp.SPEED]:
            out[wp.SPEED] -= 1
        if pos != 0:
            other = wp.STAMINA if h & 4 else wp.AGILITY
            if out[other]:
                out[other] -= 1
    return bytes(out)


class StaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.applied, cls.receipt = wp.apply(cls.retail)

    def test_states_hook_and_replay(self):
        self.assertEqual(wp.status(self.retail), "retail")
        self.assertEqual(wp.status(self.applied), "applied")
        self.assertEqual(wp.apply(self.applied)[0], self.applied)
        code_va = int(self.receipt["code_va"], 16)
        image = XbeImage(self.applied)
        self.assertEqual(image.read(0x134E05, 5), b"\xe8" + struct.pack("<i", code_va - 0x134E0A))
        self.assertEqual(image.read(code_va, wp.CODE_SIZE), wp.code_for(code_va))
        self.assertEqual(self.receipt["file_growth"] % 0x1000, 0)
        self.assertEqual(len(wp.code_for(code_va).rstrip(b"\xcc")) <= wp.CODE_SIZE, True)

    def test_an_earlier_release_reads_legacy_and_upgrades_in_place(self):
        """b81 league-aging: an executable with the b778 body (+1 a good game) reads legacy, and (#47c) so does #47's
        body (+2, the earlier rules, never past 100); apply rewrites only the owner's allocation, same address, and the
        result equals a fresh install."""
        from mod_editor.core import nfl2k5_xbe_space as space
        code_va = int(self.receipt["code_va"], 16)
        for step, rules, top in wp.PREVIOUS_BODIES:
            with self.subTest(step=step, ceiling=top):
                old, _ = space.install_code(self.applied, wp.OWNER, wp.code_for(code_va, step, rules, top),
                                            previous=wp.code_for(code_va))
                self.assertEqual(wp.status(old), "legacy")
                new, receipt = wp.apply(old)
                self.assertTrue(receipt["upgraded_from_legacy"])
                self.assertEqual(wp.status(new), "applied")
                self.assertEqual(new, self.applied)
        self.assertEqual(wp.YOUNG_STEP, 2)

    def test_earlier_bodies_are_pinned(self):
        """Review 47e: each earlier release's body is a fixed byte string (at a fixed address), whatever later edits do
        to RULES, YOUNG_STEP or STEP_CEILING; a changed hash means discs of that release would read foreign."""
        import hashlib
        pins = {(1, 100): "1ff3ca386cc3658fb94d86c39be03deeb6db518d51654c28d847bae3aed0763c",    # b778 .. v0.9
                (2, 100): "5f396a749bdc5dd084ccd0e5249596015d76744a0adeebf4d3e08290f6a04add",    # #47 (07be9fc13, RC1)
                (2, 95): "037674ff1b0c256ef31c3123968e25b4e3d0910dbb3d3424ed40bce2544a3e1b"}     # #47c (841dddeb0)
        self.assertEqual(len(wp.PREVIOUS_BODIES), len(pins))
        for step, rules, top in wp.PREVIOUS_BODIES:
            with self.subTest(step=step, ceiling=top):
                self.assertEqual(hashlib.sha256(wp.code_for(0x1500000, step, rules, top)).hexdigest(), pins[(step, top)])
        self.assertEqual(hashlib.sha256(wp.code_for(0x1500000)).hexdigest(),
                         "e4eab04e54b333236941f8157d8ba607231fcb3d38c2f9031f371ab0364f895a")         # #47d / #47e

    def test_47c_rules_and_ceiling(self):
        """b81 #47c: the step stops at 95; a quarterback's good game is AY/A 10.5 through years pro 3; linemen and
        linebackers step through years pro 2 (#47d); every other class keeps #47's rule."""
        self.assertEqual((wp.STEP_CEILING, wp.PREVIOUS_STEP_CEILING), (95, 100))
        self.assertEqual(wp.RULES["QB"][2:5], (105, 45, 3))
        self.assertEqual((wp.RULES["OL"][4], wp.RULES["LB"][4]), (2, 2))                    # #47d
        for cls in set(wp.RULES) - {"QB", "OL", "LB"}:
            self.assertEqual(wp.RULES[cls], wp.RULES_47[cls], cls)
        body = wp.code_for(0x1500000)
        self.assertIn(bytes.fromhex("803c16%02x" % (wp.STEP_CEILING + 1 - wp.YOUNG_STEP)), body)
        self.assertNotIn(bytes.fromhex("803c16%02x" % (101 - wp.YOUNG_STEP)), body)

    def test_foreign_prerequisite_is_refused(self):
        bad = repin_edit(self.retail, 0x14EE45, b"\x90")
        self.assertEqual(wp.status(bad), "foreign")
        with self.assertRaises(wp.WeeklyProgressionError):
            wp.apply(bad)

    def test_presets_options_and_late_owner_order(self):
        # b778-int2: xs1's on-demand module loader is the last late owner; weekly progression sits before it.
        self.assertEqual(space.LATE_OWNERS[:space.LATE_OWNERS.index("nfl2k5_module_loader") + 1][-10:], (wp.OWNER, "nfl2k5_player_progress_screen", "nfl2k5_contract_college_guard", "nfl2k5_sim_cb_tackles", "nfl2k5_clock_led", "nfl2k5_cpu_third_down", "nfl2k5_return_coverage", "nfl2k5_pass_protection", "nfl2k5_pass_rush_stats", "nfl2k5_module_loader"))
        self.assertIs(mod_build.BuildPlan(Path("source.iso"), Path("target.iso")).weekly_progression, False)
        for name, preset in mod_build.PRESETS.items():
            self.assertIs(preset["weekly_progression"], False, name)    # off until the second scale-out lands
        self.assertIn("weekly_progression", settings.FEATURE_KEYS)
        self.assertIn((wp.OWNER, "Weekly player progression"),
                      [(owner, label) for owner, label, _ in mod_build._LATE_OWNER_OPTIONS])
        text = (ROOT / "mod_editor/core/nfl2k5_weekly_progression.py").read_text(encoding="utf-8")
        self.assertNotIn("/home/", text)
        self.assertNotIn("—", text)


@unittest.skipIf(uc is None, "unicorn is not installed")
class RuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.applied, receipt = wp.apply(cls.retail)
        cls.code_va = int(receipt["code_va"], 16)
        cls.profiles = prog._profiles(cls.retail)

    def emu(self):
        m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
        image = XbeImage(self.applied)
        pages = sorted({va for s in image.sections for va in range(s.start & -4096, (s.start + s.size + 4095) & -4096, 4096)})
        start = prev = None
        for va in pages + [None]:
            if va is not None and prev is not None and va == prev + 4096:
                prev = va
                continue
            if start is not None:
                m.mem_map(start, prev + 4096 - start)
            start = prev = va
        for s in image.sections:
            if s.raw_size:
                m.mem_write(s.start, image.read(s.start, s.raw_size))
        for base, size in ((WORLD, 0x100000), (STACK, 0x100000), (SENTINEL, 0x1000)):
            m.mem_map(base, size)
        m.mem_write(SENTINEL, b"\xf4")
        self.now, self.line, self.merges = {}, {}, []

        def merge(mu, _a, _s, _d):           # 0x1334B0: add this game's line to the season totals; ret 8
            esp = mu.reg_read(x86.UC_X86_REG_ESP)
            ret, copy, club = struct.unpack("<III", mu.mem_read(esp, 12))
            player = mu.reg_read(x86.UC_X86_REG_EAX)
            self.merges.append((player, copy, club))
            for field, value in self.line.get(player, {}).items():
                self.now[(player, field)] = self.now.get((player, field), 0) + value
            mu.reg_write(x86.UC_X86_REG_ESP, esp + 12)
            mu.reg_write(x86.UC_X86_REG_EIP, ret)

        def stat(mu, _a, _s, _d):            # 0x14EE40(ecx = player, edx = field) -> this season's total
            esp = mu.reg_read(x86.UC_X86_REG_ESP)
            ret = struct.unpack("<I", mu.mem_read(esp, 4))[0]
            key = (mu.reg_read(x86.UC_X86_REG_ECX), mu.reg_read(x86.UC_X86_REG_EDX))
            mu.reg_write(x86.UC_X86_REG_EAX, self.now.get(key, 0) & 0xFFFFFFFF)
            mu.reg_write(x86.UC_X86_REG_ESP, esp + 4)
            mu.reg_write(x86.UC_X86_REG_EIP, ret)
            mu.reg_write(x86.UC_X86_REG_EDX, 0xDEAD)
        m.hook_add(uc.UC_HOOK_CODE, merge, begin=wp.FN_MERGE, end=wp.FN_MERGE)
        m.hook_add(uc.UC_HOOK_CODE, stat, begin=wp.FN_STAT_NOW, end=wp.FN_STAT_NOW)
        return m

    def run_merge(self, m, player, copy=0x11112222, club=0x33334444):
        esp = STACK + 0xFFF00 - 8
        m.mem_write(esp, struct.pack("<II", copy, club))         # the merge loop pushed esi (club) and ebx (copy)
        m.reg_write(x86.UC_X86_REG_ESP, esp)
        for i, name in enumerate(SAVED):
            m.reg_write(getattr(x86, f"UC_X86_REG_{name}"), 0x5A5A0000 + i)
        m.reg_write(x86.UC_X86_REG_EAX, player)
        m.emu_start(0x00134E05, 0x00134E0A, count=200000)    # the hooked call, back to the loop's next instruction
        self.assertEqual(m.reg_read(x86.UC_X86_REG_ESP), esp + 8)           # ret 8, as the retail merge
        self.assertEqual([m.reg_read(getattr(x86, f"UC_X86_REG_{n}")) for n in SAVED], [0x5A5A0000 + i for i in range(4)])

    def test_every_rule_against_the_model(self):
        rng = random.Random(9)
        lines = {"QB": lambda: {0: 1, 6: rng.choice((0, 10, 15, 30, 40)), 8: rng.randrange(0, 450), 9: rng.randrange(0, 5),
                                10: rng.randrange(0, 4)},
                 "default": lambda: {0: 1, 2: rng.randrange(0, 160), 13: rng.randrange(0, 140), 18: rng.randrange(0, 14),
                                     19: rng.randrange(0, 6), 20: rng.randrange(0, 2)}}
        checked = changed = 0
        for trial in range(1200):
            m = self.emu()
            league = rng.choice((2, 2, 2, 1, 0))
            stage = rng.choice((8, 8, 8, 7, 9))
            week = rng.randrange(0, 18)
            m.mem_write(0x00E576A0, struct.pack("<I", league))
            m.mem_write(0x00E576A4, struct.pack("<I", stage))
            m.mem_write(0x00E576B4, struct.pack("<I", week))
            from tests.mod_editor.test_nfl2k5_progression_careers import synthetic_player
            pos = rng.randrange(17)
            rec = bytearray(synthetic_player(rng, pos, self.profiles))
            if rng.random() < 0.1:
                rec[0x23] |= 0x80                                  # injured
            for off in (0x36, 0x37, 0x39, 0x42, 0x44):
                if rng.random() < 0.05:
                    rec[off] = rng.choice((0, 100))
            ptr = WORLD + 0x1000 + 0x54 * rng.randrange(0, 2000)
            m.mem_write(ptr, bytes(rec))
            line = (lines["QB"] if pos == 0 else lines["default"])()
            if rng.random() < 0.25:
                line[0] = 0                                        # dressed, did not play
            base = {f: rng.randrange(0, 900) for f in (0, 2, 6, 8, 9, 10, 13, 18, 19, 20)}
            self.now = {(ptr, f): v for f, v in base.items()}
            self.line = {ptr: line}
            self.run_merge(m, ptr)
            got = bytes(m.mem_read(ptr, 0x54))
            want = model(bytes(rec), ptr, week, line, line.get(0, 0), league=league, stage=stage)
            self.assertEqual(got, want, f"trial {trial} pos {pos} league {league} stage {stage} week {week} line {line}")
            self.assertEqual(len(self.merges), 1)                   # the retail merge runs exactly once, same args
            self.assertEqual(self.merges[0], (ptr, 0x11112222, 0x33334444))
            checked += 1
            changed += got != bytes(rec)
        self.assertGreater(changed, 15)

    def boundary(self, pos, years, rating, line, body=None):
        """One good game for a healthy player of position ``pos`` at ``years`` pro whose key ratings all sit at
        ``rating``, through the native body (``body``: another body in the same allocation). Returns the key ratings."""
        from tests.mod_editor.test_nfl2k5_progression_careers import synthetic_player
        m = self.emu()
        if body is not None:
            m.mem_write(self.code_va, body)
        for va, value in ((0x00E576A0, wp.LEAGUE_FRANCHISE), (0x00E576A4, wp.STAGE_REGULAR), (0x00E576B4, 5)):
            m.mem_write(va, struct.pack("<I", value))
        rec = bytearray(synthetic_player(random.Random(pos * 100 + years), pos, self.profiles))
        rec[0x23] &= 0x7F                                          # healthy
        word = struct.unpack_from("<I", rec, 0x24)[0] & ~(31 << 8) | (years << 8)
        struct.pack_into("<I", rec, 0x24, word)
        keys = wp.RULES_47[prog.CLASS_OF[prog.POSITIONS[pos]]][6]
        for k in keys:
            rec[k] = rating
        ptr = WORLD + 0x2000
        m.mem_write(ptr, bytes(rec))
        self.now = {(ptr, f): 0 for f in (0, 2, 6, 8, 9, 10, 13, 18, 19, 20)}
        self.line = {ptr: line}
        self.run_merge(m, ptr)
        got = bytes(m.mem_read(ptr, 0x54))
        return [got[k] for k in keys]

    def boundary_trials(self, body=None):
        """b81 #47c/#47d boundaries, with the expected values written out (not read from RULES): linemen and linebackers
        step through years pro 2, quarterbacks through 3 and only at AY/A 10.5; the step stops at 95 (93 -> 95, 94 and 95
        hold, 99 holds). Returns the list of mismatches."""
        bad = []
        good = {12: {0: 1}, 11: {0: 1, 18: 8}, 0: {0: 1, 6: 20, 8: 210}}        # C played, ILB 8 tackles, QB AY/A 10.5
        last = {12: 2, 11: 2, 0: 3}
        for pos, line in good.items():
            for years in range(1, 6):
                for rating in (50, 93, 94, 95, 99):
                    steps = years <= last[pos] and rating <= 93
                    want = rating + 2 if steps else rating
                    got = self.boundary(pos, years, rating, line, body)
                    if any(v != want for v in got):
                        bad.append((pos, years, rating, got, want))
        for yards, steps in ((210, True), (208, False), (170, False)):           # AY/A 10.5 / 10.4 / 8.5, years pro 1
            got = self.boundary(0, 1, 50, {0: 1, 6: 20, 8: yards}, body)
            if any(v != (52 if steps else 50) for v in got):
                bad.append(("QB", yards, got))
        return bad

    def test_boundaries_of_the_47c_47d_rules(self):
        """Review 47d finding 5: the rule test draws years pro 1-22 at random and rarely meets the moved boundaries. 78
        fixed trials through the native body; #47's body (step 2, its rules, ceiling 100) in the same allocation fails
        them."""
        self.assertEqual(self.boundary_trials(), [])
        self.assertEqual(wp.code_for(self.code_va)[-len(wp.rows()) - 64:].count(wp.rows()), 1)   # the body carries rows()
        earlier = wp.code_for(self.code_va, wp.YOUNG_STEP, wp.RULES_47, wp.PREVIOUS_STEP_CEILING)
        self.assertGreater(len(self.boundary_trials(earlier)), 10)


if __name__ == "__main__":
    unittest.main()
