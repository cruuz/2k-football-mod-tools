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


def model(rec, ptr, week, line, played, *, league=2, stage=8, mode=4):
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
            if kind == wp.KIND_TACKLES:          # b82: eighths, the week's 0 to 7, and the share of a played game
                value = 8 * value + (((ptr >> 2) + week) * 159 & 0xFF) // 32
                more = (0, 0) if mode == 4 else wp.PLAYED_SHARE[cls]
                good, poor = good - more[0], poor - more[1]
        if value is not None:
            verdict = 1 if value >= good else -1 if value <= poor else 0
    years = (struct.unpack_from("<I", rec, 0x24)[0] >> 8) & 31
    h = ((ptr >> 2) + week) & 0xFFFFFFFF
    if verdict == 1 and years <= young_max and (h * 159) & 0xFF >= wp.CADENCE_SKIP.get(cls, 0):
        top = wp.CLASS_CEILING.get(cls, wp.STEP_CEILING)   # b81 #47h: linemen 3 good weeks in 4; OL 88, LB/S 90, else 95
        for k in keys:                       # b81 league-aging: YOUNG_STEP (2) a good game
            if out[k] < top + 1 - wp.YOUNG_STEP:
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
        for rules, skips, ceilings in wp.PREVIOUS_H47_BODIES:
            with self.subTest(h47_legacy=True, ceilings=ceilings):
                old, _ = space.install_code(
                    self.applied, wp.OWNER,
                    wp.code_for(code_va, rules=rules, cadence_skip=skips, class_ceiling=ceilings),
                    previous=wp.code_for(code_va),
                )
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
        pins = ("1ff3ca386cc3658fb94d86c39be03deeb6db518d51654c28d847bae3aed0763c",     # b778 .. v0.9
                "5f396a749bdc5dd084ccd0e5249596015d76744a0adeebf4d3e08290f6a04add",     # #47 (07be9fc13, RC1)
                "037674ff1b0c256ef31c3123968e25b4e3d0910dbb3d3424ed40bce2544a3e1b",     # #47c (841dddeb0)
                "e4eab04e54b333236941f8157d8ba607231fcb3d38c2f9031f371ab0364f895a")     # #47d .. #47g, cb688cea9
        self.assertEqual(len(wp.PREVIOUS_BODIES), len(pins))
        for (step, rules, top), pin in zip(wp.PREVIOUS_BODIES, pins):
            with self.subTest(step=step, ceiling=top, pin=pin[:8]):
                self.assertEqual(hashlib.sha256(wp.code_for(0x1500000, step, rules, top)).hexdigest(), pin)
        h47_pins = ("556b30741fdcc443918f89531e070c2975763beaedeb3ecc98793aa720393bbb",  # #47h (2b0759ebe)
                    "65999e42f7d942bafe17bc30805a6ef3920440101bd1664828dcc01eee2d0feb",  # #47i (e11e739ea)
                    "b4a55a4620b56956ebcc94af60c0bdfab5fc87a1f4df25b3063e31ca279668f1",  # #47j (76732e422)
                    "252953ee11d56b8a39d98948f28852258f1e3ccab36409800517da0b3fec79a2",  # #47k (a7b6cf51c)
                    "b95e1e001d2095845cab677aad1d098ebdcaea340dc6bf365594749f9e21c160")  # #47k2 (beta 81)
        self.assertEqual(len(wp.PREVIOUS_H47_BODIES), len(h47_pins))
        for (rules, skips, ceilings), pin in zip(wp.PREVIOUS_H47_BODIES, h47_pins):
            self.assertEqual(
                hashlib.sha256(wp.code_for(0x1500000, rules=rules, cadence_skip=skips, class_ceiling=ceilings)).hexdigest(),
                pin,
            )
        self.assertEqual(hashlib.sha256(wp.code_for(0x1500000)).hexdigest(),
                         "c6a40f0f7e7d28a150dd9c3fef57824639560781ed14dbb9b937509f965a6a6f")   # b82: both men of a tackle

    def test_47c_rules_and_ceiling(self):
        """b81 #47c: the step stops at 95; a quarterback's good game is AY/A 10.5 through years pro 3; linemen and
        linebackers step through years pro 2 (#47d); WR good moves to 86 (#47j) and TE good to 68 (#47k); every other
        class keeps #47's rule."""
        self.assertEqual((wp.STEP_CEILING, wp.PREVIOUS_STEP_CEILING), (95, 100))
        self.assertEqual(wp.RULES["QB"][2:5], (105, 45, 3))
        self.assertEqual((wp.RULES["OL"][4], wp.RULES["LB"][4]), (2, 2))                    # #47d
        for cls in set(wp.RULES) - {"QB", "WR", "TE", "OL", "LB", "CB", "S", "DL"}:        # credit + #47i/#47k
            self.assertEqual(wp.RULES[cls], wp.RULES_47[cls], cls)
        for cls in set(wp.RULES) - {"WR", "TE", "CB", "S", "LB", "DL"}:
            self.assertEqual(wp.RULES[cls], wp.RULES_47D[cls], cls)                        # #47h/#47k keep the others
        earlier = wp.code_for(0x1500000, *wp.PREVIOUS_BODIES[-1])                          # #47d's body: one ceiling
        self.assertIn(bytes.fromhex("803c16%02x" % (wp.STEP_CEILING + 1 - wp.YOUNG_STEP)), earlier)
        self.assertNotIn(bytes.fromhex("803c16%02x" % (101 - wp.YOUNG_STEP)), earlier)

    def test_defensive_limits_count_both_men_of_a_tackle(self):
        """b82: a simulated game counts both men of a tackle, a played one the first man only. The limits are eighths of a
        point, fitted so that the shares of good and poor weeks stay where beta 81 had them (regulars and backups apart).
        beta 81's own limits stay in RULES_47K2; fields, ages and keys are unchanged."""
        want = {"CB": (65, 21, (1, -2)), "S": (54, 36, (-2, 5)), "LB": (45, 17, (-3, 2)), "DL": (53, 21, (5, 6))}
        old = {"CB": (8, 2), "S": (7, 3), "LB": (6, 1), "DL": (6, 1)}
        table = wp.rows()
        for cls, (good, poor, share) in want.items():
            self.assertEqual(wp.RULES[cls][1:4], (wp.KIND_TACKLES, good, poor), cls)
            self.assertEqual(wp.PLAYED_SHARE[cls], share, cls)
            self.assertEqual(wp.RULES_47K2[cls][2:4], old[cls], cls)
            for rules in (wp.RULES, wp.RULES_47K2):
                self.assertEqual(rules[cls][:1] + rules[cls][4:], wp.RULES_47D[cls][:1] + wp.RULES_47D[cls][4:], cls)
            row = table[prog.CLASSES.index(cls) * wp.ROW:]
            self.assertEqual(struct.unpack("2b", row[2:4]), (-share[0], -share[1]), cls)
            for line in range(16):                                            # a played game: beta 81's verdict, any week
                for eighth in range(8):
                    value = 8 * line + eighth
                    self.assertEqual((value + share[0] >= good, value + share[1] <= poor),
                                     (line >= old[cls][0], line <= old[cls][1]), (cls, line, eighth))
        self.assertEqual({c for c in prog.CLASSES if wp.RULES[c][1] == wp.KIND_TACKLES}, set(want))
        # written out by hand: line x 8 + the week's eighths (0 to 7), simulated (word 4) and played (7)
        cases = (("CB", {18: 8}, 4, 1, 2), ("CB", {18: 8}, 4, 0, 0), ("CB", {18: 7, 20: 1}, 4, 1, 2),     # 65 = 8 and 1
                 ("CB", {18: 8}, 7, 0, 2), ("CB", {18: 7}, 7, 7, 0),                                      # played: 8, as before
                 ("S", {18: 6}, 4, 6, 2), ("S", {18: 6}, 4, 5, 0), ("S", {18: 6}, 7, 7, 0), ("S", {18: 7}, 7, 0, 2),
                 ("LB", {18: 4, 19: 1}, 4, 5, 2), ("LB", {18: 4, 19: 1}, 4, 4, 0), ("LB", {18: 5}, 7, 7, 0), ("LB", {18: 6}, 7, 0, 2),
                 ("DL", {18: 6}, 4, 5, 2), ("DL", {18: 6}, 4, 4, 0), ("DL", {18: 7}, 4, 0, 0), ("DL", {18: 7}, 4, 1, 2))  # skip
        role = {"CB": "CB", "S": "SS", "LB": "OLB", "DL": "DE"}
        for cls, line, mode, eighth, step in cases:
            with self.subTest(cls=cls, line=line, mode=mode, eighth=eighth):
                rec = bytearray(0x60); rec[0x35] = prog.POSITIONS.index(role[cls])
                struct.pack_into("<I", rec, 0x24, 1 << 8)
                for k in wp.RULES[cls][6]:
                    rec[k] = 60
                ptr = next(p for p in range(0x2000000, 0x2001000, 4) if (((p >> 2) + 3) * 159 & 0xFF) >> 5 == eighth)
                self.assertEqual(model(bytes(rec), ptr, 3, line, 1, mode=mode)[wp.RULES[cls][6][0]], 60 + step)
        old_cb = bytearray(0x60); old_cb[0x35] = prog.POSITIONS.index("CB"); old_cb[wp.SPEED] = old_cb[wp.AGILITY] = 80
        struct.pack_into("<I", old_cb, 0x24, 12 << 8)
        for line, mode, low, speed in ((2, 4, True, 79), (2, 4, False, 80), (2, 7, False, 79), (3, 7, True, 80)):
            ptr = next(p for p in range(0x2000000, 0x2004000, 4) if not (p >> 2) + 3 & wp.OLD_MASK
                       and ((((p >> 2) + 3) * 159 & 0xFF) >> 5 <= 5) == low)
            self.assertEqual(model(bytes(old_cb), ptr, 3, {18: line}, 1, mode=mode)[wp.SPEED], speed, (line, mode, low))

    def test_47h_cadence_and_class_ceilings(self):
        """b81 #47h/#47i/#47j/#47k/#47k2 (LA10 + OL/DL symmetry + QB/WR/TE caps): DL good weeks step seven in eight
        (skip byte 32), OL and QB stop at 91, DL/LB/S stop at 90, TE stops at 92, WR stops at 93; every other class
        keeps every good game and 95. The rows carry both bytes; the body reads them."""
        self.assertEqual(wp.CADENCE_SKIP, {"DL": 32})
        self.assertEqual(wp.CLASS_CEILING, {"OL": 91, "DL": 90, "LB": 90, "S": 90, "TE": 92, "WR": 93, "QB": 91})
        table = wp.rows()
        want = {"QB": (0, 90), "KP": (0, 94), "WR": (0, 92), "CB": (0, 94), "S": (0, 89), "RB": (0, 94), "FB": (0, 94),
                "TE": (0, 91), "LB": (0, 89), "OL": (0, 90), "DL": (32, 89)}                 # (skip, stop), written out
        for i, cls in enumerate(prog.CLASSES):
            row = table[i * wp.ROW:(i + 1) * wp.ROW]
            self.assertEqual((row[6], row[8]), want[cls], cls)
            good, poor = wp.RULES[cls][2:4]
            self.assertEqual((struct.unpack("b", row[5:6])[0], struct.unpack("b", row[7:8])[0]), (good, poor), cls)
        body = wp.code_for(0x1500000)
        self.assertIn(bytes.fromhex("6bc39f" "3a4706"), body)
        self.assertIn(bytes.fromhex("8a4f08"), body)
        self.assertNotIn(bytes.fromhex("803c16%02x" % (wp.STEP_CEILING + 1 - wp.YOUNG_STEP)), body)   # one fixed stop
        self.assertLessEqual(len(body.rstrip(b"\xcc")), wp.CODE_SIZE)
        # the documented hash: a fixed record keeps 192 of any 256 consecutive weeks, and 11 to 15 of a 17-week season
        for ptr in range(0x03001000, 0x03001000 + 0x54 * 300, 0x54):
            kept = [((ptr >> 2) + w) * 159 & 0xFF >= 64 for w in range(1, 18)]
            self.assertTrue(11 <= sum(kept) <= 15, hex(ptr))
            self.assertEqual(sum(((ptr >> 2) + w) * 159 & 0xFF >= 64 for w in range(256)), 192)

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
            mode = rng.choice((4, 4, 7, 6))
            m.mem_write(wp.GAME_MODE, struct.pack("<I", mode))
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
            want = model(bytes(rec), ptr, week, line, line.get(0, 0), league=league, stage=stage, mode=mode)
            self.assertEqual(got, want, f"trial {trial} mode {mode} pos {pos} league {league} stage {stage} week {week} line {line}")
            self.assertEqual(len(self.merges), 1)                   # the retail merge runs exactly once, same args
            self.assertEqual(self.merges[0], (ptr, 0x11112222, 0x33334444))
            checked += 1
            changed += got != bytes(rec)
        self.assertGreater(changed, 15)

    def boundary(self, pos, years, rating, line, body=None, week=5):
        """One good game for a healthy player of position ``pos`` at ``years`` pro whose key ratings all sit at
        ``rating``, through the native body (``body``: another body in the same allocation). Returns the key ratings."""
        from tests.mod_editor.test_nfl2k5_progression_careers import synthetic_player
        m = self.emu()
        if body is not None:
            m.mem_write(self.code_va, body)
        for va, value in ((0x00E576A0, wp.LEAGUE_FRANCHISE), (0x00E576A4, wp.STAGE_REGULAR), (0x00E576B4, week),
                          (wp.GAME_MODE, wp.SIMULATED)):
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
        fixed trials, run on #47d's body (the last before #47h) in the same allocation; #47's body (step 2, its rules,
        ceiling 100) fails them, and so does #47h's (the cadence skips week 5 for this record; the stops moved)."""
        d47 = wp.code_for(self.code_va, *wp.PREVIOUS_BODIES[-1])
        self.assertEqual(self.boundary_trials(d47), [])
        earlier = wp.code_for(self.code_va, wp.YOUNG_STEP, wp.RULES_47, wp.PREVIOUS_STEP_CEILING)
        self.assertGreater(len(self.boundary_trials(earlier)), 10)
        self.assertEqual(len(self.boundary_trials()), 7)    # #47i: C 93 (91) x2, ILB 93 (90) x2, QB 93 (90) x3

    def boundary_trials_47h(self, body=None):
        """b81 #47h boundaries, the expected values written out (not read from the module). This record's hash
        h = 0x03002000 / 4 + week has low byte = week, so the cadence keeps weeks with week x 159 mod 256 >= 64:
        week 4 (124) steps, week 5 (27) does not. Returns the mismatches."""
        bad = []
        cases = (  # (position, years pro, week, line, [(rating, expected)])
            (12, 1, 4, {0: 1}, [(50, 52), (86, 88), (87, 87), (88, 88), (93, 93)]),        # C: OL stops at 88
            (12, 2, 4, {0: 1}, [(50, 52)]),
            (12, 1, 5, {0: 1}, [(50, 50), (86, 86)]),                                      # C: week 5 skipped
            (12, 3, 4, {0: 1}, [(50, 50)]),                                                # C: years pro 3, none
            (16, 1, 4, {0: 1, 19: 6}, [(50, 52), (93, 95), (94, 94)]),                     # DE: 95, cadence
            (16, 1, 5, {0: 1, 19: 6}, [(50, 50)]),
            (16, 3, 1, {0: 1, 18: 6}, [(70, 72)]),                                         # DT years pro 3, week 1 kept
            (11, 1, 5, {0: 1, 18: 8}, [(50, 52), (88, 90), (89, 89), (90, 90), (93, 93)]), # ILB: 90, every good game
            (11, 3, 5, {0: 1, 18: 8}, [(50, 50)]),
            (6, 3, 5, {0: 1, 18: 8}, [(88, 90), (89, 89), (93, 93)]),                      # SS: 90, through years pro 3
            (5, 1, 5, {0: 1, 18: 7, 20: 1}, [(88, 90), (89, 89)]),                         # FS
            (3, 1, 5, {0: 1, 13: 80}, [(50, 52), (93, 95), (94, 94)]),                     # WR: 95, every good game
            (0, 1, 5, {0: 1, 6: 20, 8: 210}, [(50, 52), (93, 95), (94, 94)]),              # QB: AY/A 10.5, 95
            (0, 1, 5, {0: 1, 6: 20, 8: 208}, [(50, 50)]),                                  # QB: AY/A 10.4, none
        )
        for pos, years, week, line, pairs in cases:
            for rating, want in pairs:
                got = self.boundary(pos, years, rating, line, body, week)
                if any(v != want for v in got):
                    bad.append((pos, years, week, rating, got, want))
        return bad

    def test_boundaries_of_the_47h_rules(self):
        """b81 #47h: 30 fixed trials through the pinned #47h body (cadence weeks, the 88 / 90 / 95 stops, years pro
        limits, the QB AY/A line). #47d's body in the same allocation fails them (fail-first inside the test)."""
        rules, skips, ceilings = wp.PREVIOUS_H47_BODIES[0]
        h47_body = wp.code_for(self.code_va, rules=rules, cadence_skip=skips, class_ceiling=ceilings)
        self.assertEqual(self.boundary_trials_47h(h47_body), [])
        self.assertEqual(wp.code_for(self.code_va)[-len(wp.rows()) - 64:].count(wp.rows()), 1)   # current body carries rows()
        self.assertEqual(len(self.boundary_trials_47h(wp.code_for(self.code_va, *wp.PREVIOUS_BODIES[-1]))), 12)

    def test_47h_cadence_weeks_native(self):
        """A young defensive end with a good game every week of a 17-week season steps exactly in the weeks the hash
        keeps under #47j skip 32 (written out for this record: 15 of weeks 1-17), never in weeks 5 or 13; a young
        centre (OL) steps every week."""
        kept = {1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17}
        for week in range(1, 18):
            got_dl = self.boundary(16, 1, 60, {0: 1, 19: 7}, None, week)   # 7: good in any week (b82: 6 only from the 5th eighth)
            self.assertEqual(got_dl, [62, 62] if week in kept else [60, 60], week)
            got_ol = self.boundary(12, 1, 60, {0: 1}, None, week)
            self.assertEqual(got_ol, [62, 62], week)

    def test_47i_ol_dl_symmetry_qb_ceiling_and_wr_threshold(self):
        """b81 #47i legacy body (e11e739ea, pinned in PREVIOUS_H47_BODIES[1]): OL skip 0 / ceiling 91, DL skip 64 /
        ceiling 90, QB ceiling 90, WR good 92 rec yds."""
        rules, skips, ceilings = wp.PREVIOUS_H47_BODIES[1]
        h47i_body = wp.code_for(self.code_va, rules=rules, cadence_skip=skips, class_ceiling=ceilings)
        cases = (
            (12, 1, 5, {0: 1}, [(50, 52), (89, 91), (90, 90), (93, 93)]),           # C (OL): no skip on wk 5, stops at 91
            (16, 1, 4, {0: 1, 19: 6}, [(50, 52), (88, 90), (89, 89), (93, 93)]),    # DE (DL): wk 4 kept, stops at 90
            (16, 1, 5, {0: 1, 19: 6}, [(50, 50)]),                                  # DE (DL): wk 5 skipped by cadence
            (0, 1, 5, {0: 1, 6: 20, 8: 210}, [(50, 52), (88, 90), (89, 89)]),       # QB: AY/A 10.5 stops at 90
            (3, 1, 5, {0: 1, 13: 80}, [(50, 50)]),                                  # WR: 80 yds no longer steps
            (3, 1, 5, {0: 1, 13: 91}, [(50, 50)]),                                  # WR: 91 yds holds
            (3, 1, 5, {0: 1, 13: 92}, [(50, 52), (93, 95), (94, 94)]),              # WR: 92 yds steps up to 95
        )
        for pos, years, week, line, pairs in cases:
            for rating, want in pairs:
                with self.subTest(pos=pos, years=years, week=week, rating=rating):
                    got = self.boundary(pos, years, rating, line, h47i_body, week)
                    self.assertEqual(got, [want] * len(got))

    def test_47j_dl_cadence_qb_ceiling_and_wr_threshold(self):
        """b81 #47j legacy body (76732e422, pinned in PREVIOUS_H47_BODIES[2]): DL uses 7-in-8 cadence (skip 32),
        QB weekly ceiling is 93, WR good is 86 rec yds, and #47h/#47i/#47j stay pinned for legacy upgrade."""
        self.assertGreaterEqual(len(wp.PREVIOUS_H47_BODIES), 3)
        rules, skips, ceilings = wp.PREVIOUS_H47_BODIES[2]
        self.assertEqual(skips, {"DL": 32})
        self.assertEqual(ceilings["QB"], 93)
        self.assertEqual(rules["WR"][2:4], (86, 15))
        h47j_body = wp.code_for(self.code_va, rules=rules, cadence_skip=skips, class_ceiling=ceilings)
        cases = (
            (12, 1, 5, {0: 1}, [(50, 52), (89, 91), (90, 90), (93, 93)]),           # C (OL): no skip on wk 5, stops at 91
            (16, 1, 2, {0: 1, 19: 6}, [(50, 52), (88, 90), (89, 89), (93, 93)]),    # DE (DL): wk 2 kept under skip 32
            (16, 1, 5, {0: 1, 19: 6}, [(50, 50)]),                                  # DE (DL): wk 5 still skipped under skip 32
            (0, 1, 5, {0: 1, 6: 20, 8: 210}, [(50, 52), (91, 93), (92, 92)]),       # QB: AY/A 10.5 stops at 93
            (3, 1, 5, {0: 1, 13: 85}, [(50, 50)]),                                  # WR: 85 yds holds
            (3, 1, 5, {0: 1, 13: 86}, [(50, 52), (93, 95), (94, 94)]),              # WR: 86 yds steps up to 95
        )
        for pos, years, week, line, pairs in cases:
            for rating, want in pairs:
                with self.subTest(pos=pos, years=years, week=week, rating=rating):
                    got = self.boundary(pos, years, rating, line, h47j_body, week)
                    self.assertEqual(got, [want] * len(got))

    def test_47k_te_ceiling_good_threshold_and_help_text(self):
        """b81 #47k/#47k2: cap TE weekly ceiling at 92 (good 60), WR at 93 (good 89), QB at 91 (good 105),
        keep #47j and #47k bodies pinned for legacy upgrade, and keep HELP_TEXT/docstring aligned with CLASS_CEILING."""
        self.assertEqual(wp.CLASS_CEILING.get("TE"), 92)
        self.assertEqual(wp.CLASS_CEILING.get("WR"), 93)
        self.assertEqual(wp.CLASS_CEILING.get("QB"), 91)
        self.assertEqual(wp.RULES["TE"][2:4], (60, 10))
        self.assertEqual(wp.RULES["WR"][2:4], (89, 15))
        self.assertGreaterEqual(len(wp.PREVIOUS_H47_BODIES), 4)
        self.assertIn(f"quarterbacks {wp.CLASS_CEILING['QB']}", wp.HELP_TEXT)
        self.assertIn(f"quarterbacks {wp.CLASS_CEILING['QB']}", wp.__doc__)
        self.assertIn(f"tight ends {wp.CLASS_CEILING['TE']}", wp.HELP_TEXT)
        self.assertIn(f"receivers {wp.CLASS_CEILING['WR']}", wp.HELP_TEXT)
        # Native TE trials: 59 yds holds, 60 yds steps up to 92 (90->92, 91 holds)
        for pos, years, week, line, pairs in (
            (9, 1, 5, {0: 1, 13: 59}, [(50, 50)]),
            (9, 1, 5, {0: 1, 13: 60}, [(50, 52), (90, 92), (91, 91), (93, 93)]),
        ):
            for rating, want in pairs:
                with self.subTest(pos=pos, line=line, rating=rating):
                    got = self.boundary(pos, years, rating, line, None, week)
                    self.assertEqual(got, [want] * len(got))


if __name__ == "__main__":
    unittest.main()
