"""b81 sim kickoff: the CPU kicker range helper (nfl2k5_cpu_kick_range).

Native (Unicorn) on the retail executable with the kick rules (70-yard ceiling, the CPU range pinned to retail copies, as
the standard build has it) and this owner installed through the project's allocator. Fail first: the same calls on the
retail sites give no uplift for a CPU kicker and the retail-copy range for a CPU team.

Identity (the ruling's (a), (b), (c)) at both sites: (a) a person's kick (controller word 0) and (b) a CPU-controlled kick
by a person's team (controller -1, team human flag 1) give exactly the retail result; (c) a CPU kicker of a CPU team
gets the uplift, and a CPU team's fourth-down range is the live full-meter range x DECIDE_FACTOR, capped.
"""
from __future__ import annotations

import struct
import unittest

from mod_editor.core import nfl2k5_cpu_kick_range as ck
from tests.nfl2k5_retail_fixtures import read_nfl_retail_xbe

try:
    import unicorn  # noqa: F401
    HAVE_UC = True
except ImportError:          # pragma: no cover
    HAVE_UC = False


def f32(v):
    return struct.unpack("<f", struct.pack("<f", v))[0]


_IMAGES = {}


def _images():
    if not _IMAGES:
        from mod_editor.core import nfl2k5_kick_rules as kr
        retail = read_nfl_retail_xbe()
        rules, _ = kr.apply(retail)                      # standard defaults: 70-yard ceiling, cpu_fg_range retail
        patched, receipt = ck.apply(rules)
        _IMAGES.update(retail=retail, rules=rules, patched=patched, receipt=receipt)
    return _IMAGES


@unittest.skipUnless(HAVE_UC, "unicorn is required")
class Helper(unittest.TestCase):
    OUT = 0x2000F00
    TRAMP = 0x3200000                                   # an executable page of its own (the arena is data only)
    ACTOR, CTL, TEAM = 0x2002000, 0x2002100, 0x2002200

    def machine(self, image):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        m = Machine(image, trace_writes=False)
        m.uc.mem_map(self.TRAMP, 0x1000)
        return m

    def actor(self, m, controller, human):
        m.put(self.ACTOR + ck.ACTOR_CONTROLLER, self.CTL)
        m.put(self.CTL, controller)
        m.put(self.ACTOR + ck.ACTOR_TEAM, self.TEAM)
        m.put(self.TEAM + ck.TEAM_HUMAN, human)

    def launch(self, image, x, controller, human):
        """The power lookup as 0x3148B9..0x3148C7 makes it (push x; ecx/edx = the live table; call the site's target),
        through the site's own call instruction copied into a trampoline; returns the stored factor."""
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        m = self.machine(image)
        self.actor(m, controller, human)
        site = XbeImage(image).read(ck.LAUNCH_SITE, 5)
        target = ck.LAUNCH_SITE + 5 + struct.unpack("<i", site[1:])[0]
        code = (bytes.fromhex("ff742404") + b"\xe8" + struct.pack("<i", target - (self.TRAMP + 4 + 5))
                + bytes.fromhex("d91d") + struct.pack("<I", self.OUT) + b"\xc3")
        m.uc.mem_write(self.TRAMP, code)
        m.call(self.TRAMP, args=(struct.unpack("<I", struct.pack("<f", x))[0],), esi=self.ACTOR,
               ecx=ck.FG_POWER_PAIRS, edx=m.get(ck.FG_POWER_COUNT), budget=100_000)
        return m.f32(self.OUT)

    def decide(self, image, copy_power, meter, b, a, human):
        """The range routine's tail as 0x18B1EE..0x18B1F6 runs it on the site's bytes: st0 = the retail-copy power
        factor, the frame's [esp+8] = meter(1.0), [esp+0xC] = B, [esp+0x10] = A; edi = the team. Returns [esp+8]."""
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        m = self.machine(image)
        m.put(self.TEAM + ck.TEAM_HUMAN, human)
        site = XbeImage(image).read(ck.RANGE_SITE, 8)
        consts = self.TRAMP + 0x80
        m.uc.mem_write(consts, struct.pack("<4f", copy_power, meter, b, a))
        code = bytes.fromhex("83ec20")                                          # sub esp, 0x20
        for at, slot in ((consts + 4, 0x08), (consts + 8, 0x0C), (consts + 12, 0x10)):
            code += bytes.fromhex("a1") + struct.pack("<I", at) + bytes.fromhex("894424") + bytes([slot])
        code += bytes.fromhex("d905") + struct.pack("<I", consts)               # fld copy_power
        tail_at = self.TRAMP + len(code)
        if site[0] == 0xE8:                                   # the patched call, retargeted from the trampoline
            target = ck.RANGE_SITE + 5 + struct.unpack("<i", site[1:5])[0]
            tail = b"\xe8" + struct.pack("<i", target - (tail_at + 5)) + site[5:]
        else:
            tail = site
        code += tail + bytes.fromhex("8b442408") + bytes.fromhex("a3") + struct.pack("<I", self.OUT) \
            + bytes.fromhex("83c420c3")
        m.uc.mem_write(self.TRAMP, code)
        m.call(self.TRAMP, edi=self.TEAM, budget=100_000)
        return m.f32(self.OUT)

    def test_the_layout_and_the_allocation(self):
        im = _images()
        self.assertEqual(ck.status(im["rules"]), "retail")
        self.assertEqual(ck.read_settings(im["patched"]),
                         {"status": "applied", "launch_uplift": f32(ck.LAUNCH_UPLIFT).__round__(6),
                          "decide_factor": round(f32(ck.DECIDE_FACTOR), 6), "cap_yards": 60.0})
        again, receipt = ck.apply(im["patched"])
        self.assertEqual((again, receipt["status"]), (im["patched"], "already_applied"))
        back, _ = ck.remove(im["patched"])
        self.assertEqual(ck.status(back), "retail")
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        for label, va, retail, _after in ck.sites(0):
            self.assertEqual(XbeImage(back).read(va, len(retail)), retail, label)
        from mod_editor.core import nfl2k5_xbe_space as space
        self.assertEqual(ck.REQUESTS, (space.CPU_KICK_RANGE_REQUEST,))
        self.assertIn(ck.OWNER, space.LATE_OWNERS)
        self.assertIn(space.CPU_KICK_RANGE_REQUEST, space.dormant_union())
        # b81 stream-yards (W^X): the five state/tail pages follow them in the union, but they are fixed pages (their
        # own addresses, never pool space), so the pool's last owners are still these three, in this order, then the
        # small written states of the injured reserve screen and the stadium sound (their code has pages of its own), the practice places, CPU
        # quarterbacks 2026, the sprint limit, easier running, line play, the player pieces, the weather, and last of all Majestic 13's light rig
        from mod_editor.core import nfl2k5_menu_areas as areas
        from mod_editor.core import nfl2k5_broadcast_look as look   # the four pieces of the broadcast look end the list
        from mod_editor.core import (nfl2k5_carrier_burst as burst, nfl2k5_cpu_passer_rules as passer,
                                     nfl2k5_equipment_pieces as gear, nfl2k5_guardian_cap_nxt as cap, nfl2k5_hair_styles as hair,
                                     nfl2k5_helmet_types as types,
                                     nfl2k5_person_runs as runs, nfl2k5_practice_places as places, nfl2k5_rain_snow as weather,
                                     nfl2k5_snow_ground as ground, nfl2k5_super_bowl_patch as patch)
        from mod_editor.core import nfl2k5_career_starter as starter, nfl2k5_fantasy_pool as fantasy, nfl2k5_overturn_log as overturn, nfl2k5_suggested_call as suggested
        pool = tuple(r for r in space.dormant_union() if r[0] not in space.FIXED_PAGE_OWNERS)
        last = (space.CPU_KICK_RANGE_REQUEST, space.CPU_LONG_FG_REQUEST, space.SIM_OUTCOMES_R3_REQUEST,
                space.IR_SCREEN_STATE_REQUEST, space.STADIUM_SOUND_STATE_REQUEST, *places.REQUESTS,
                ("nfl2k5_practice_club_lock", "code", 160, 16), ("nfl2k5_two_minute_drill", "code", 1680, 16), ("nfl2k5_two_minute_drill_state", "data", 64, 16), *passer.REQUESTS, *burst.REQUESTS,
                *runs.REQUESTS, space.LINE_PLAY_REQUEST, *cap.REQUESTS, *gear.REQUESTS, *hair.PIECES_REQUESTS, *types.REQUESTS, *patch.REQUESTS,
                space.PLAY_CALLING_STATE_REQUEST, space.COACH_PICK_REQUEST, space.COACH_PICK_STATE_REQUEST, space.ROOKIE_CAPS_REQUEST,
                ("nfl2k5_super_bowl_sites", "code", 1824, 16), *weather.REQUESTS, *ground.REQUESTS, ("nfl2k5_majestic13_rig", "code", 1120, 16), *(r for r in look.REQUESTS if r[0] != "audible_look"),
                *(r for area in areas.AREAS if area.program for r in area.module.REQUESTS),      # b82: the areas of the menus, in their own list's order
                *(r for r in look.REQUESTS if r[0] == "audible_look"),      # the audible panel came last and stands behind the menus, so that no older address moved
                ("nfl2k5_new_league", "code", 3328, 16), ("nfl2k5_new_league_state", "data", 32, 16),
                ("nfl2k5_open_catch", "code", 352, 16), ("nfl2k5_qb_break", "code", 224, 16), ("nfl2k5_qb_break", "data", 16, 16),
                *overturn.REQUESTS, *suggested.REQUESTS, *starter.REQUESTS, *fantasy.REQUESTS)            # hotfix 81.1: the overturn log of the score fix; 81.2: the suggested call, last of all; hotfix 81.1: the overturn log of the score fix; 81.2: the career starter, last of all
        self.assertEqual(pool[-len(last):], last)

    def test_a_retail_or_foreign_site_is_refused(self):
        im = _images()
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        buf = bytearray(im["patched"])
        off = XbeImage(im["patched"]).offset(ck.RANGE_SITE, 8)
        buf[off:off + 8] = ck.RANGE_RETAIL                   # one site back to retail, the other patched: mixed
        self.assertEqual(ck.status(bytes(buf)), "foreign")
        with self.assertRaises(ck.CpuKickRangeError):
            ck.apply(bytes(buf))

    def test_the_launch_power_identity_and_uplift(self):
        im = _images()
        for x in (0.62, 0.734, 0.9):
            plain = self.launch(im["rules"], x, 0xFFFFFFFF, 0)     # fail first: the retail site, a CPU kicker
            with self.subTest(x=x):
                self.assertEqual(self.launch(im["patched"], x, 0, 1), plain, "(a) a person's kick")
                self.assertEqual(self.launch(im["patched"], x, 0, 0), plain, "a person's kick for a CPU team")
                self.assertEqual(self.launch(im["patched"], x, 0xFFFFFFFF, 1), plain,
                                 "(b) a CPU-controlled kick by a person's team")
                self.assertEqual(self.launch(im["rules"], x, 0, 1), plain)
                self.assertAlmostEqual(self.launch(im["patched"], x, 0xFFFFFFFF, 0), plain * f32(ck.LAUNCH_UPLIFT),
                                       places=5, msg="(c) CPU v CPU")
                self.assertNotEqual(self.launch(im["patched"], x, 0xFFFFFFFF, 0), plain)

    def test_the_fourth_down_range_identity_and_the_cap(self):
        from mod_editor.core import nfl2k5_kick_rules as kr
        im = _images()
        tables = kr.fg_tables(70.0)
        for a, b in ((0.79, 0.72), (0.66, 0.80), (0.99, 0.91)):
            x = a - 0.2 * (1 - b)
            copy_power = f32(kr.interpolate(kr.RETAIL_FG_POWER, x))
            meter = f32(kr.interpolate(kr.RETAIL_FG_METER, 1.0) * ck.YARD_CM)
            retail = self.decide(im["rules"], copy_power, meter, b, a, 0)        # fail first: the retail tail
            live = kr.interpolate(tables["meter"], 1.0) * ck.YARD_CM * kr.interpolate(tables["power"], x)
            want = min(live * ck.DECIDE_FACTOR, ck.CAP_YARDS * ck.YARD_CM)
            with self.subTest(a=a, b=b):
                self.assertAlmostEqual(retail, copy_power * meter, delta=0.01)
                self.assertEqual(self.decide(im["patched"], copy_power, meter, b, a, 1), retail,
                                 "a person's team keeps the retail-copy range")
                got = self.decide(im["patched"], copy_power, meter, b, a, 0)
                self.assertAlmostEqual(got, want, delta=0.5, msg="a CPU team: the live range x DECIDE_FACTOR, capped")
                self.assertLessEqual(got, f32(ck.CAP_YARDS * ck.YARD_CM))
        # a 99 leg reaches the cap: its tries stop at CAP_YARDS
        self.assertEqual(round(self.decide(im["patched"], 1.0, 5486.4, 0.97, 0.98, 0) / ck.YARD_CM, 3), ck.CAP_YARDS)


if __name__ == "__main__":
    unittest.main()
