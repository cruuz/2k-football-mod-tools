"""Beta 81 line play (nfl2k5_line_play): a person's charged rusher gets the rating roll, and a lineman in his pass set
starts the block once his man is within reach.

Native (Unicorn) on the retail executable with the owner installed. Fail first: the same calls on the retail bytes give
the share, the 0.6 bonus and no block. The contact check itself (0x1DA980) is replaced by a recorder here; games on the
computer-only panel run it for real (F/games, the project's evidence folder).
"""
from __future__ import annotations

import struct
import unittest

from mod_editor.core import nfl2k5_line_play as lp
from tests.nfl2k5_retail_fixtures import read_nfl_retail_xbe

try:
    import unicorn  # noqa: F401
    HAVE_UC = True
except ImportError:          # pragma: no cover
    HAVE_UC = False

_IMAGES = {}


def images():
    if not _IMAGES:
        retail = read_nfl_retail_xbe()
        patched, receipt = lp.apply(retail)
        _IMAGES.update(retail=retail, patched=patched, receipt=receipt)
    return _IMAGES


class Layout(unittest.TestCase):
    def test_each_option_switches_alone_and_off_gives_the_retail_bytes_back(self):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        im = images()
        self.assertEqual(lp.read_settings(im["retail"]), {"status": "read", "charged_rush": False, "line_reach": False})
        for charged in (False, True):
            for reach in (False, True):
                got, _ = lp.apply(im["patched"], charged_rush=charged, line_reach=reach)
                with self.subTest(charged=charged, reach=reach):
                    self.assertEqual(lp.read_settings(got), {"status": "read", "charged_rush": charged, "line_reach": reach})
                    for key, on in (("charged_rush", charged), ("line_reach", reach)):
                        for name, va, old, new in lp.sites(lp.allocation(got)["va"], key):
                            self.assertEqual(XbeImage(got).read(va, len(old)), new if on else old, name)
        again, receipt = lp.apply(im["patched"])
        self.assertEqual((again, receipt["status"]), (im["patched"], "already_applied"))

    def test_a_mixed_or_foreign_site_is_refused(self):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        im = images()
        buf = bytearray(im["patched"])
        off = XbeImage(im["patched"]).offset(0x00232D45, 1)
        buf[off] = 0x74
        self.assertEqual(lp.status(bytes(buf)), "foreign")
        with self.assertRaises(lp.LinePlayError):
            lp.apply(bytes(buf))

    def test_neighbours_that_check_the_same_routines_accept_it(self):
        from mod_editor.core import (nfl2k5_pass_protection as protection, nfl2k5_run_blocking as run,
                                     nfl2k5_screen_hooks as hooks)
        im = images()
        for module in (run, protection, hooks):
            self.assertEqual(module.status(im["patched"]), "retail", module.__name__)
        first = im["retail"]
        for module in (run, protection):
            first, _ = module.apply(first)
        first, _ = lp.apply(first)
        self.assertEqual((run.status(first), protection.status(first), lp.status(first)), ("applied",) * 3)
        self.assertNotEqual(hooks.status(first), "foreign")

    def test_only_the_owners_added_after_it_follow_in_the_pool(self):
        from mod_editor.core import nfl2k5_xbe_space as space
        pool = tuple(r for r in space.dormant_union() if r[0] not in space.FIXED_PAGE_OWNERS)
        self.assertEqual(lp.REQUESTS, (space.LINE_PLAY_REQUEST,))
        later = ("nfl2k5_guardian_cap_nxt", "nfl2k5_equipment_pieces", "nfl2k5_hair_pieces", "nfl2k5_helmet_types", "nfl2k5_super_bowl_patch",
                 space.PLAY_CALLING_STATE_OWNER, space.COACH_PICK_OWNER, space.COACH_PICK_STATE_OWNER, space.ROOKIE_CAPS_OWNER, "nfl2k5_super_bowl_sites",
                 "nfl2k5_rain_snow", "nfl2k5_rain_snow_tables", "nfl2k5_rain_snow_state", "nfl2k5_snow_ground", "nfl2k5_majestic13_rig")
        late = [o for o in space.LATE_OWNERS if o not in space.FIXED_PAGE_OWNERS]
        look = ("playcall_look", "nfl2k5_last_play_look", "pause_look", "nfl2k5_field_route_look", "nfl2k5_menu_look",      # the broadcast look, each piece a switch
                "nfl2k5_gamecast_live", "nfl2k5_roster_table", "nfl2k5_mynfl_pages", "nfl2k5_create_pages", "nfl2k5_player_card", "nfl2k5_moments_look",
                "nfl2k5_moments_look_state", "nfl2k5_game_ticker", "nfl2k5_loading_show", "nfl2k5_rest_pages", "nfl2k5_profile_pages", "nfl2k5_controller_assign", "nfl2k5_fantasy_leaders", "nfl2k5_team_select", "audible_look", "nfl2k5_new_league", "nfl2k5_new_league_state", "nfl2k5_open_catch", "nfl2k5_qb_break",
                "nfl2k5_overturn_log", "nfl2k5_suggested_call", "nfl2k5_career_starter", "nfl2k5_fantasy_pool")      # b82: the menus, the new league settings always last; hotfix 81.1: the overturn log, 81.2: the suggested call last of all; b82: the menus, the new league settings always last; hotfix 81.1: the overturn log, 81.2: the career starter last of all
        self.assertEqual(tuple(late[-len(later + look) - 1:]), (lp.OWNER, *later, *look))
        behind = pool[pool.index(space.LINE_PLAY_REQUEST) + 1:]
        self.assertEqual(tuple(dict.fromkeys(r[0] for r in behind)), later + look)

    def test_the_presets(self):
        from mod_editor.core import mod_build
        for key in lp.FEATURES:
            self.assertEqual([mod_build.PRESETS["softdrink_" + name][key] for name in ("basic", "advanced", "experimental")],
                             [False, True, True])


@unittest.skipUnless(HAVE_UC, "unicorn is required")
class Native(unittest.TestCase):
    OUT, TRAMP = 0x2000F00, 0x3200000
    MAN, CTL, ANIM, RUSHER, AT, RAT, BALLS, BALL, STATE = (0x2002000 + 0x400 * k for k in range(9))

    def machine(self, image):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        m = Machine(image, trace_writes=False)
        m.uc.mem_map(self.TRAMP, 0x1000)
        m.put(self.MAN + 0x0C, self.CTL)
        m.put(self.MAN + 0x10, self.ANIM)
        return m

    def target(self, image, va):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        return va + 5 + struct.unpack("<i", XbeImage(image).read(va + 1, 4))[0]

    def share(self, image, controller):
        """The call at 0x232F15 with the defender where the routine keeps him; the retail target answers 0x77."""
        m = self.machine(image)
        m.put(self.CTL, controller)
        m.uc.mem_protect(0x22F000, 0x1000, 7)
        m.uc.mem_write(lp.SYMBOLS["charge_share_retail"], bytes.fromhex("b877000000c20400"))
        target = self.target(image, 0x00232F15)
        # push the frame ([esp+0x1C] at the entry = the defender), the argument, then the call
        code = bytes.fromhex("68") + struct.pack("<I", self.MAN) + b"\x6a\x00" * 5 + b"\x6a\x05"
        code += b"\xe8" + struct.pack("<i", target - (self.TRAMP + len(code) + 5)) + bytes.fromhex("83c418c3")
        m.uc.mem_write(self.TRAMP, code)
        m.call(self.TRAMP, budget=1000)
        return m.reg("EAX")

    def test_a_person_gets_no_free_share_and_the_computer_keeps_his(self):
        im = images()
        self.assertEqual([self.share(im["retail"], c) for c in (0, 3, 0xFFFFFFFF)], [0x77] * 3)
        self.assertEqual([self.share(im["patched"], c) for c in (0, 3, 0xFFFFFFFF)], [0, 0, 0x77])

    def bonus(self, image, controller):
        """The call at 0x2303D4 (the charge, stubbed to 1.0) followed by the retail x 0.6."""
        m = self.machine(image)
        m.put(self.CTL, controller)
        m.uc.mem_protect(0x2D4000, 0x1000, 7)
        m.uc.mem_write(lp.SYMBOLS["charge_retail"], bytes.fromhex("d9e8c3"))
        target = self.target(image, 0x002303D4)
        code = b"\xe8" + struct.pack("<i", target - (self.TRAMP + 5)) + bytes.fromhex("d80d14fe4e00d91d") \
            + struct.pack("<I", self.OUT) + b"\xc3"
        m.uc.mem_write(self.TRAMP, code)
        m.call(self.TRAMP, ecx=self.MAN, budget=1000)
        return m.f32(self.OUT)

    def test_the_charge_is_worth_a_quarter_for_a_person_only(self):
        im = images()
        self.assertAlmostEqual(self.bonus(im["retail"], 0), 0.6, places=5)
        self.assertAlmostEqual(self.bonus(im["patched"], 0), lp.CHARGE_BONUS, places=5)
        self.assertAlmostEqual(self.bonus(im["patched"], 0xFFFFFFFF), 0.6, places=5)

    def reach(self, image, man, rusher, *, ball=(0.0, -5.0), kind=5, answer=1, assigned=True):
        """One pass-set step from 0x23EB9A. Positions in yards. Returns (where it ended, was the contact check asked)."""
        m = self.machine(image)
        m.uc.mem_protect(0x1DA000, 0x1000, 7)
        m.uc.mem_write(lp.SYMBOLS["block_check"], b"\xb8" + struct.pack("<I", answer) + b"\xc3")
        m.put(0x00E602BC, kind)
        m.put(0x00E5FC00, self.BALLS)
        m.put(self.BALLS + 0x14, self.BALL)
        for base, (x, z) in ((self.BALL, ball), (self.AT + 0x30, man), (self.RAT + 0x30, rusher)):
            m.f32(base, x * lp.YARD)
            m.f32(base + 8, z * lp.YARD)
        m.put(self.MAN + 0x18, self.AT)
        m.put(self.RUSHER + 0x18, self.RAT)
        frame = 0x3004000
        m.put(frame + 0x24, self.RUSHER if assigned else 0)
        m.put(frame + 0x34, 0x34343434)
        m.put(frame + 0x2C, 0x2C2C2C2C)
        m.reg("EBX", self.MAN)
        m.reg("ESP", frame)
        asked = []

        def step(uc, address, size, _):
            if address == lp.SYMBOLS["block_check"]:
                asked.append((m.reg("ECX"), m.reg("EAX")))
            if address in (0x0023ECA4, 0x0023EBA0):
                uc.emu_stop()

        m.uc.hook_add(m.u.UC_HOOK_CODE, step)
        m.uc.emu_start(0x0023EB9A, 0, count=400)
        end = m.reg("EIP")
        if end == 0x0023ECA4:
            self.assertEqual((m.reg("EDI"), m.reg("ESI")), (0x34343434, 0x2C2C2C2C))
        else:
            self.assertEqual(m.reg("EDX"), self.RUSHER if assigned else 0)
            self.assertEqual(bool(m.reg("EFLAGS") & 0x40), not assigned, "the retail je reads the flags")
        self.assertEqual((m.reg("EBX"), m.reg("ESP")), (self.MAN, frame))
        return end, asked

    def test_the_reach(self):
        im = images()
        near, far = lp.REACH_YARDS - 0.05, lp.REACH_YARDS + 0.05
        asks = [(self.MAN, self.RUSHER)]
        self.assertEqual(self.reach(im["retail"], (3, 0), (3, near)), (0x0023EBA0, []), "retail waits for the touch")
        self.assertEqual(self.reach(im["patched"], (3, 0), (3, near)), (0x0023ECA4, asks))
        self.assertEqual(self.reach(im["patched"], (3, 0), (3, near), answer=0), (0x0023EBA0, asks),
                         "the game's own check still says no: facing, cooldown, state")
        self.assertEqual(self.reach(im["patched"], (3, 0), (3, far)), (0x0023EBA0, []), "too far")
        self.assertEqual(self.reach(im["patched"], (3, 0), (3, -near)), (0x0023EBA0, []), "already past him")
        self.assertEqual(self.reach(im["patched"], (3, 0), (3, near), kind=4), (0x0023EBA0, []), "a run")
        self.assertEqual(self.reach(im["patched"], (3, 0), (3, near), assigned=False), (0x0023EBA0, []), "no man")


if __name__ == "__main__":
    unittest.main()
