"""A drafted career plays its first preseason (12/28: it was simulated right after the draft).

Enter the Draft turns the league's own Preseason Games (0xE60120) off for the hidden season before his. It stayed off, and the game's step
into the preseason (0x248670) then plays all five weeks in one go (0x2BFD60). It is on again once that season is over, and in a career
that was saved while it was off."""
import unittest

from mod_editor.core import nfl2k5_my_career_home as home
from tests.mod_editor import test_b82_prior_season_page as pages

MENU, OPTION, STAGE, WEEK, WEEKS, YEAR = pages.MENU, 0xE60120, 0xE576A4, 0xE576B4, 0xE576B0, 0xE576B8
Base = pages.PriorSeason
Base.__test__ = False


class Preseason(Base):
    __test__ = True

    def league(self, playing=0, stage=8, week=6, year=1, option=0, live=True, phase=3):
        uc = self.machine(playing=playing, stage=stage, week=week, year=year)
        self.n = n = home.career_labels(self.on)
        s = n["state"]
        if live:
            uc.put(s, 0x4251434D, 0x31303030, 1280)
            uc.put(0xE576A0, 2)
            uc.put(s + 24, phase)
            uc.put(s + 2580, 2)
        uc.put(s + 2672, MENU)
        uc.put(OPTION, option)
        return uc

    def test_on_again_when_the_season_before_is_over(self):
        for stage, week, year, after in ((8, 6, 0, 0), (9, 21, 0, 0), (1, 0, 1, 0), (3, 0, 1, 0), (4, 0, 1, 1)):
            uc = self.league(playing=1, stage=stage, week=week, year=year, live=False)
            uc.put(WEEKS, 17)
            opened = []
            for at in (0x6E450, 0x247D40, 0xC4D30, self.n["mode_create"], 0x14E520):
                uc.hook(at, lambda at=at: (opened.append(at), uc.leave()))
            uc.hook(0x2480B0, lambda: (uc.put(STAGE, stage + 1), uc.leave()))
            uc.call(self.n["m3_boot_tick"], MENU)
            self.assertEqual(after, uc.get(OPTION), (stage, year))
            self.assertEqual(bool(after), self.n["mode_create"] in opened)       # and only then his own page opens

    def step_into(self, option):
        """The end of the game's own step 0x2480B0 with the preseason (stage 7) as the new stage: how often it plays the five weeks itself."""
        uc = self.league(stage=7, week=0, option=option)
        played = []
        uc.hook(0x2BFD60, lambda: (played.append(uc.get(OPTION)), uc.leave()))
        uc.call(0x248646, EBX=MENU, stop=0x248682)
        return len(played)

    def test_the_games_own_step_reads_that_word(self):
        self.assertEqual((1, 0), (self.step_into(0), self.step_into(1)))

    def test_a_career_saved_while_it_was_off(self):
        for stage, week, year in ((7, 2, 1), (8, 9, 1), (9, 19, 2), (1, 0, 2), (4, 0, 2), (6, 0, 2)):
            for phase in (3, 4, 5):
                uc = self.league(stage=stage, week=week, year=year, phase=phase)
                uc.put(WEEKS, 17)
                before = bytes(uc.mem_read(0xE57000, 0x3000)), bytes(uc.mem_read(0xE5FF00, 0x220)), bytes(uc.mem_read(OPTION + 4, 0x400))
                for at in (0x69E60, 0x13EC90):
                    uc.hook(at, uc.leave)
                uc.hook(self.n["primary"], uc.leave)
                uc.call(self.n["mode_loaded"], MENU, 0x522190)
                self.assertEqual(1, uc.get(OPTION))
                # where the league stands, its table of games and its other options are untouched
                self.assertEqual(before, (bytes(uc.mem_read(0xE57000, 0x3000)), bytes(uc.mem_read(0xE5FF00, 0x220)), bytes(uc.mem_read(OPTION + 4, 0x400))))

    def test_a_mynfl_league_keeps_its_own_choice(self):
        for option in (0, 1):
            uc = self.league(option=option, live=False)
            uc.put(0xE576A0, 2)
            uc.call(self.n["mode_loaded"], MENU, 0x522190)
            self.assertEqual(option, uc.get(OPTION))


for name in [n for n in dir(Base) if n.startswith("test")]:         # they run in their own file
    setattr(Preseason, name, None)
del Base

if __name__ == "__main__":
    unittest.main()
