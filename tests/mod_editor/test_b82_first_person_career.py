"""First Person Football in MyCareer (tools/mycareer_home/first.c): the eyes are MyPlayer's own, or the normal camera.

Seen in the running game on 12/26: with the setting on, the first plays had the normal camera (MyCareer's camera hook wrote its
own choice over camera 6), and after the left stick the helmet belonged to the running back or to the other team's returner.
Here the installed program runs as x86: the camera hook, the focus hook, the once-a-frame step in front of the helmet view and
the event that hands the eyes to the next man under the stick. The picture itself is proven in the running game.
"""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import build_choices
from mod_editor.core import nfl2k5_my_career_home as home
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_my_career_fixture import HAVE_UC, XBE
from tests.nfl2k5_my_career_mode_fixture import Machine
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

SETTING, NORMAL, EYES, CAMERA, PHASE = 0xE5FFE4, 0xB5F484, 0xB5EAC0, 0xB665F0, 0xE602B8
REPLAY_ACTIVE = 0xB60A90                      # nfl2k5_show_block_guard: 1 from the entry of the replay system to its release
# What camera 6 clears and gives back (0xA5B20), with the words it keeps them in.
OPTIONS = (0xE601B4, 0xE601B8, 0xE601C0, 0xE601BC, 0xE601C4, 0xE5FF94, 0xE5FF98)
FIRST_PERSON = 6


@unittest.skipUnless(HAVE_UC and XBE.is_file(), "pinned USA XBE and Unicorn required")
class FirstPersonCareerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.plain = mode.apply(cls.retail)[0]
        cls.payload = home.apply(cls.plain)[0]

    def machine(self, *, setting=1, position=0, away=False, payload=None):
        from tests.mod_editor.test_nfl2k5_my_career_control import ControlTests
        m = Machine(payload or self.payload)
        m.me, m.side = ControlTests().load(m, position, away)
        m.mate = m.me + 0x100
        self.assertEqual(m.call("mode_unit_present"), m.me)
        m.put(SETTING, setting); m.put(NORMAL, 0); m.put(CAMERA, 0); m.put(EYES, m.me)
        m.sticks = []
        m.replace_stub(0x7D9D0, lambda: (m.sticks.append((m.reg("ECX"), m.get(m.reg("ESP") + 4))), m.ret(pop=4)))
        for va in (0xE3B20, 0x91390, 0x5E1B0, 0x5F460, 0xAC420, 0xABF60):       # redraw and settle, nothing of the camera
            m.replace_stub(va, lambda: m.ret())
        return m

    def bench(self, m, away=True):
        """He leaves the field: no body in the game's list is his."""
        m.put(m.me + 0x3C, m.get(m.mate + 0x3C))
        m.call(0x1561C0, args=(0,))
        self.assertEqual(m.call("mode_unit_present"), 0)

    def frame(self, m, phase):
        """The call at 0x7DB97 as the game makes it."""
        m.put(PHASE, phase)
        before = m.sticks[:]
        m.call(home.FIRST_CALL + 5 + struct.unpack("<i", bytes(m.uc.mem_read(home.FIRST_CALL + 1, 4)))[0],
               ecx=0x1234, args=(0x3C888889,))
        return m.sticks[len(before):]

    def test_the_places_are_padding_and_calls_and_the_setting_guards_them(self):
        retail, image = XbeImage(self.retail), XbeImage(self.payload)
        career = home.career_labels(self.payload)
        sites = home.first_sites(career, home.code_for(career)[1])
        for va, before, after in sites:
            self.assertEqual(len(before), len(after))
            self.assertEqual(retail.read(va, len(before)), before, hex(va))
            self.assertEqual(XbeImage(self.plain).read(va, len(before)), before, hex(va))
            self.assertEqual(image.read(va, len(after)), after, hex(va))
        # 0x7DB80 has one caller, which asks the setting first; the event asks it through 0x627C0.
        self.assertEqual(retail.read(0xA582B, 18), bytes.fromhex("e8b0cffbff85c08b7d08740657e84383fdff"))
        broken = bytearray(self.payload)
        broken[image.offset(home.FIRST_ASKED, 1)] ^= 1
        self.assertEqual(home.status(bytes(broken)), "foreign")

    def test_the_camera_hook_leaves_first_person_alone(self):
        for choice in (0, 1):
            with self.machine() as m:
                m.put(m.state + 36, choice)
                m.put(CAMERA, FIRST_PERSON); m.call(0xA5490)
                self.assertEqual(m.get(CAMERA), FIRST_PERSON)
                m.put(CAMERA, 7); m.call(0xA5490)                          # every other camera: as before
                self.assertEqual(m.get(CAMERA), choice)

    def test_the_focus_is_his_eyes_in_first_person_and_his_body_else(self):
        with self.machine() as m:
            focus = m.BODIES + 0x1D000
            args = (0x3C888889, focus, focus + 16, focus + 32, focus + 48, 0x3F800000)
            m.put(m.me + 0x18, m.BODIES + 0x1C000)
            body = m.BODIES + 0x1C000 + 0x30
            # b81.2: his team did not snap the ball here, so his own speed comes with his place (test_b812_career_camera has the rest)
            for camera, phase, subject in ((6, 14, focus), (0, 14, body), (1, 14, body), (6, 12, focus), (0, 12, focus)):
                with self.subTest(camera=camera, phase=phase):
                    speed = focus + 16 if subject == focus or not build_choices.CAREER_CAMERA else body + 16
                    m.put(CAMERA, camera); m.put(PHASE, phase)
                    m.call("mode_camera_focus", args=args, stop=0x5F760, ecx=3, edx=4)
                    at = m.reg("ESP")
                    self.assertEqual([m.get(at + 4 + 4 * i) for i in range(6)], [args[0], subject, speed, *args[3:]])
                    self.assertEqual((m.reg("ECX"), m.reg("EDX")), (3, 4))

    def test_the_eyes_are_his_whoever_the_game_picked(self):
        for position in (0, 3, 7, 13, 4, 11, 16):
            for away in (False, True):
                with self.subTest(position=position, away=away), self.machine(position=position, away=away) as m:
                    m.put(CAMERA, FIRST_PERSON)
                    for phase in range(22):                                # after the play too (18, 0xB5EB20 or not), 21: a quarter's last scene
                        m.put(EYES, m.mate)
                        self.assertEqual(self.frame(m, phase), [(0x1234, 0x3C888889)])   # the left stick is asked as before
                        self.assertEqual((m.get(EYES), m.get(NORMAL), m.get(CAMERA)), (m.me, 0, FIRST_PERSON))
                    m.put(0xB5EB20, 1); m.put(EYES, m.mate); self.frame(m, 18)
                    self.assertEqual(m.get(EYES), m.me)
                    m.put(REPLAY_ACTIVE, 1)
                    for phase in (15, 16, 17, 18, 19, 20):                 # in a replay nothing is touched
                        m.put(EYES, m.mate); self.frame(m, phase)
                        self.assertEqual(m.get(EYES), m.mate)

    def test_an_open_play_call_outlives_the_change_of_view(self):
        """0xA5B20 makes the play call windows anew when 0xB665E0 is set (0xABF60): with one open nobody could call a play."""
        retail = XbeImage(self.retail)
        self.assertEqual(retail.read(0xA5BDB, 18), bytes.fromhex("392de065b6007415e838680000e873630000"))
        for offense, defense in ((0, 0), (1, 0), (0, 1), (1, 1)):
            for loaded in (0, 1):
                with self.subTest(offense=offense, defense=defense, loaded=loaded), self.machine() as m:
                    made = []
                    m.replace_stub(0xABF60, lambda: (made.append(1), m.ret()))
                    m.put(CAMERA, 0); m.put(NORMAL, 2); m.put(0xB665E0, loaded)
                    m.put(0xB70B2C, offense); m.put(0xB71840, defense)
                    self.frame(m, 11)                                      # back from the bench
                    self.assertEqual((m.get(CAMERA), m.get(NORMAL)), (FIRST_PERSON, 0))
                    self.assertEqual(len(made), int(loaded and not (offense or defense)))
                    self.bench(m); self.frame(m, 11)                       # and to it
                    self.assertEqual(m.get(NORMAL), 2)
                    self.assertEqual(len(made), 2 * int(loaded and not (offense or defense)))
                    self.assertEqual((m.get(0xB665E0), m.get(0xB70B2C), m.get(0xB71840)), (loaded, offense, defense))

    def test_on_the_bench_the_normal_camera_and_the_options_come_back(self):
        kept = [0x11 * (i + 1) for i in range(len(OPTIONS))]
        for choice in (0, 1):
            with self.subTest(choice=choice), self.machine() as m:
                m.put(m.state + 36, choice)
                for va, value in zip(OPTIONS, kept):
                    m.put(va, value)
                m.call(0xA5B20, ecx=FIRST_PERSON, edx=1)                   # the game's set-up
                inside = [m.get(va) for va in OPTIONS]
                self.assertNotEqual(inside, kept)
                m.call(0xA5490)                                            # and MyCareer's camera hook right after it
                mine = m.get(m.me + 0x3C)
                self.bench(m)
                self.assertEqual(self.frame(m, 14), [])                    # never while a play runs
                self.assertEqual(m.get(CAMERA), FIRST_PERSON)
                self.assertEqual(self.frame(m, 11), [])                    # and the left stick can't bring another man's helmet
                self.assertEqual((m.get(CAMERA), m.get(NORMAL)), (choice, 2))
                self.assertEqual([m.get(va) for va in OPTIONS], kept)
                for phase in (12, 13, 14, 15, 18, 21):
                    self.assertEqual(self.frame(m, phase), [])
                    self.assertEqual((m.get(CAMERA), m.get(NORMAL)), (choice, 2))
                m.put(m.me + 0x3C, mine); m.call(0x1561C0, args=(0,))      # back on the field
                self.frame(m, 14)
                self.assertEqual((m.get(CAMERA), m.get(NORMAL)), (choice, 2))
                self.frame(m, 12)
                self.assertEqual((m.get(CAMERA), m.get(NORMAL), m.get(EYES)), (FIRST_PERSON, 0, m.me))
                self.assertEqual([m.get(va) for va in OPTIONS], inside)
                m.call(0xA5B20, ecx=0, edx=1)                              # the end of the game
                self.assertEqual([m.get(va) for va in OPTIONS], kept)

    def test_scenes_and_halftime_get_the_same_answer(self):
        """0x260AA0 is the game's "First Person" among the criteria for its scenes. Halftime (0xA2360) asks the bare setting: when the
        two differed (MyPlayer on the bench), halftime never ended. The game's own bytes stay, with every view."""
        for payload in (self.payload, self.plain):
            with self.machine(payload=payload) as m:
                self.assertEqual(bytes(m.uc.mem_read(0x260AA0, 16)).hex(), "e83b1de0fff7d81bc0f7d8c390909090")
                for setting in (0, 1):
                    for normal in (0, 1, 2):
                        with self.subTest(installed=payload is self.payload, setting=setting, normal=normal):
                            m.put(SETTING, setting); m.put(NORMAL, normal)
                            self.assertEqual((m.call(0x260AA0), m.call(0x627E0)), (setting, setting))

    def test_his_own_choice_of_the_normal_view_stays(self):
        with self.machine() as m:
            mine = m.get(m.me + 0x3C)
            m.put(NORMAL, 1)
            for phase in (11, 12, 13, 14):
                self.assertEqual(len(self.frame(m, phase)), 1)
                self.assertEqual((m.get(NORMAL), m.get(CAMERA)), (1, 0))
            self.bench(m); self.frame(m, 12)
            m.put(m.me + 0x3C, mine); m.call(0x1561C0, args=(0,)); self.frame(m, 12)
            self.assertEqual((m.get(NORMAL), m.get(CAMERA)), (1, 0))

    def test_the_eyes_never_move_on_in_a_career(self):
        """0x7D4A0: a handoff or a catch puts another man under the stick, the native code blinks and takes his eyes."""
        for career in (True, False):
            with self.subTest(career=career), self.machine() as m:
                moved = []
                m.replace_stub(0x7B950, lambda: (moved.append("blink"), m.ret(pop=4)))
                m.replace_stub(0x7A230, lambda: (moved.append(m.reg("ECX")), m.ret()))
                for va, answer in ((0x88260, 1), (0x70870, 1)):
                    m.replace_stub(va, lambda a=answer: m.ret(a))
                m.put(PHASE, 14); m.put(CAMERA, FIRST_PERSON)
                if not career:
                    m.put(m.state + 24, 1)
                m.call(0x7D4A0, ecx=m.me, edx=m.mate, args=(0,))
                self.assertEqual(moved, [] if career else ["blink", m.mate])

    def test_outside_a_career_the_native_step_runs_alone(self):
        for phase in (11, 12, 14):
            with self.machine() as m:
                m.put(m.state + 24, 1); m.put(EYES, m.mate); m.put(CAMERA, FIRST_PERSON)
                self.assertEqual(self.frame(m, phase), [(0x1234, 0x3C888889)])
                self.assertEqual((m.get(EYES), m.get(CAMERA), m.get(NORMAL)), (m.mate, FIRST_PERSON, 0))

    def test_after_leaving_a_career_the_eyes_move_on_as_in_the_original(self):
        """The way out of a career clears its marks but not the phase word (+24 stays 3)."""
        with self.machine() as m:
            moved = []
            m.replace_stub(0x7B950, lambda: (moved.append("blink"), m.ret(pop=4)))
            m.replace_stub(0x7A230, lambda: (moved.append(m.reg("ECX")), m.ret()))
            for va in (0x88260, 0x70870):
                m.replace_stub(va, lambda: m.ret(1))
            for word in (0, 2580, 2568):
                m.put(m.state + word, 0)
            m.put(CAMERA, FIRST_PERSON)
            self.assertEqual((m.get(m.state + 24), m.call("inline_active")), (3, 0))
            self.assertEqual(self.frame(m, 14), [(0x1234, 0x3C888889)])
            m.call(0x7D4A0, ecx=m.me, edx=m.mate, args=(0,))
            self.assertEqual((moved, m.get(NORMAL)), (["blink", m.mate], 0))


if __name__ == "__main__":
    unittest.main()
