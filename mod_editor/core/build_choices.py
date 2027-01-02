"""The changes of hotfix 81.2 that can still be taken out of the release, each with one line here.

True: the 81.2 form. False: the change is not in the release and its writer makes the form of beta 81.1, byte for byte.
The release is made with one setting; nobody chooses this in the Studio. The address table (nfl2k5_cave_manifest) is made with
all of them on, so it knows every byte of both forms: an off change leaves its place reserved and unused, as any build option
that a player switches off. This file is therefore not one of the table's fingerprinted writers (``nfl2k5_*.py``).
"""

from __future__ import annotations

COIN_CARD_2026 = True        # the coin toss card's new layout (off: the released layout with the new rule and the new words)
CAREER_CAMERA = True         # MyCareer: MyPlayer stays in the picture at every position, before the snap and during the play
CAREER_WEATHER = True        # MyCareer and the Schedule page: a game has its schedule's kickoff hour and weather
SAVE_NAME_AGAIN = True       # the name of a save that was cut off can be used again
ABSENT_FORM_RULE = True      # franchise: a star who missed games falls one form level at most at the new season
LEADING_CLUB_CLOCK = True    # a leading computer offense uses the clock by lead and time left (off: as in 81.1, from 5:00 on, every snap)
