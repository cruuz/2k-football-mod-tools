"""Simulated-game outcomes (beta 81): home field, game-day form, the simulator's two-point chart and its tie roll.

EXPERIMENTAL / UNWITNESSED.  Part of the Studio option "Simulated season realism" (``sim_realism``; it is installed
and removed with ``nfl2k5_sim_realism``).  Everything here acts inside the native scheduled simulator (``0x10B280``
and its state handlers), so it changes games the console simulates: franchise weeks, Gamecast, other simulations, and
the rest of a played game when the player picks "simulate the rest of the game" from the pause menu (``0x6EFE0`` ->
``0x10B980``, which copies the simulator's period ``[0xA971F0]`` back into the played game's ``[0xE602C4]``).  It never
changes ratings, rosters or a save's format.

What the simulator did (retail bytes, unchanged in the beta 81 standard edition; the lane's measurements are in
b81/game-outcomes/DESIGN.txt, 40 stored seasons):

* **No home field.**  The week simulator passes the home club (schedule cell byte +1, ``0xC4E00``) as side 0 and the
  away club as side 1 (``0xC7A89``..``0xC7B53`` -> ``0x10B280``); every later reference to the two sides is symmetric
  and the opening possession is a 0.5 draw (``0x10726E``).  Home clubs won 49.4% of 10,880 games (NFL 2021-25: 54.0%,
  +2.06 points).
* **No game-to-game form.**  Every play draws from fixed ratings, so a club's yards and points vary less from one game
  to the next than in the NFL (club-game yards SD 79.0 vs 83.9; residual margin SD 11.3 vs 12.2).
* **A 2004 two-point chart.**  ``0x103260`` (one caller, ``0x107874``) went for two only in the fourth quarter at six
  margins and otherwise on a 0.5% draw: 0.080 tries a club-game against the NFL's 0.244.
* **No ties after a franchise's first season.**  ``0x10B2E9`` rolls the game's tie allowance only when the caller's
  argument ``[0xE576C8]`` is set; franchise creation sets it (``0x13EE28``) and building the first playoff bracket clears
  it (``0x2A8154``), and no later season sets it again.  So from season two every simulated regular-season overtime
  repeated until someone scored (0 ties in 10,880 games; NFL about 0.8 a season), and the overtime owner's 10-minute
  regular-season period never applied.

The changes:

* **Commit hook** (``0x106480``, the one routine every scrimmage gain goes through, called from 0x107D0D, 0x1085BD,
  0x10921A, 0x1094E4 and 0x10A6AC; season realism and the QB bank wrap the last three): on a scrimmage play
  (``[0xA971C0]`` == 0), a positive gain the commit would credit short of the goal line is multiplied by the offense's
  game factor ``m``, and the result is kept short of the line (at most the last yard).  "Credit" is the commit's own
  rounding: ``0x1064AE`` adds 0.5 (subtracts for a loss) and ``0x100F00`` truncates, and the line test follows; the
  page decides on that same rounded value.  So the factor never makes or removes a touchdown: gains that reach the goal
  line (breakaways included), losses and try plays are unchanged.  ``m`` is set once per fixture and side:
  ``m = (1 + HOME_EDGE) x (1 + FORM_SIGMA x z)`` for the home side and ``(1 - HOME_EDGE) x (1 + FORM_SIGMA x z)`` for the
  away side, clamped to ``[M_LOW, M_HIGH]``; ``z`` is a standard-normal draw (the sum of four bytes of a hash, Irwin-Hall)
  from a private hash of the fixture (season, week, both clubs) and the two match-generator words read once when the
  fixture is first seen.  Nothing is drawn from or written to the match generator.
* **Two-point chart** (``0x103260`` jumps to the page): the played game's Modern 2 chart
  (``nfl2k5_cpu_money_downs.two_point_decision``): go for two when the threshold for the margin after the touchdown is
  "always", or when the game time left is at most the threshold; in overtime at -2 or -1 (with the overtime owner's
  both-possessions rule a -1 margin only arises after both clubs have had the ball).  No draw.  Retail's chooser drew
  from the match generator (``0x1032AC``: ``call 0x48B90``, the 0.5% go), so leaving that draw out shifts the match
  streams, as the tie roll's extra draw does the other way; both by design.
* **Tie roll** (``0x10B2E9`` calls the page): the roll also happens in a franchise's regular season (mode word
  ``[0xE576A0]`` 2, stage ``[0xE576A4]`` 8), whatever the stale flag says.  The roll feeds the overtime owner's
  unchanged simulator rules (``nfl2k5_overtime``: sim_roll ``0x10B2FA``, sim_tie ``0x106409``, sim_period
  ``0x10720C``): with that owner's simulator group installed, every regular season gets its 10-minute overtime that can
  end tied; without it, the roll is retail's 1-in-40 allowance and a 15-minute overtime.  The postseason never ties.
  One extra match-generator draw per such game (the roll itself).  Measured: 1 tie in 4,352 confirmation games (NFL
  about 0.3%); simulated overtimes nearly always end with a score.

* **End of regulation after the last play** (``0x106400`` and ``0x10B251`` call the page): a play's commit
  (``0x106480``) runs the clock routine ``0x1061F0`` before the handler has finished the play; when the clock ran out it
  ended regulation on the scores from before the play (state ``0x12``), and the handler then went on (an interception
  at ``0x108AC0`` writes state ``0xB``, a last kick credits its points), so the game continued into a phantom overtime
  and last-play points landed in the overtime column (85 of 10,880 stored games; some results flipped).  Now a
  regulation end reached from the commit (return address ``0x106A14``) is tentative: the period index goes back to the
  fourth quarter for the rest of the play and, before the next state handler, the result is decided on the scores after
  the play: different -> the game is over with the period index at 4, as retail leaves it (the pause menu copies it
  into a played game), level -> overtime (period 4, its kickoff, as ``0x106450``).  A regulation end before a play
  keeps the retail branch.  Known limit: the decision runs before the next state handler, so a turnover on the last
  play of regulation is not returned (``0x102AD0`` -> ``0x108AC0`` sets state ``0xB``; ``0x104AF0`` would pick the
  recoverer): a pick-six on that play cannot count, and a tie it would create goes to overtime without its try.  Rare;
  retail's phantom overtime was worse.  The tie roll's setup clears the flag for every game.  The hook takes only
  ``0x106400``'s ``cmp eax, 4 ; jle``: ``0x106427`` (game over) is also where an expired overtime goes (a first
  version replaced it and an overtime that ended tied jumped into the middle of the page's call: calibration root
  tdA/2502 stopped with an emulation error in week 2).

* **Goal-line runs** (the same ``0x106480`` entry): a run (the run handler's call ``0x107D0D``, returning to
  ``0x107D12``; season realism leaves that call direct) snapped inside the 5 whose gain the commit would credit as
  reaching the goal line (the rounding above, after the factor) scores only with probability ``GOAL_LINE_KEEP`` for its
  distance (the 1, the 2, the 3, the 4-5; a two-point run from the 2 too).  Otherwise the ball stops at the 1 (from the
  1: no gain).  The other gain calls (``0x1085BD``, the dropback without a throw, and the two completions, ``0x10921A``
  through season realism's pass-yard cave and ``0x1094E4``, the QB bank's) are never filtered. The draw is a private hash of the fixture's seed
  and a play counter (from revision 2 the counter starts at 0 with each fixture), never the game's
  generators. Measured before (40 stored seasons): 84/76/67% of runs scored from the 1/2/3 against the NFL's
  58/45/36%, and two-point tries converted 72% (47.5%).

* **Kickoff after a two-point try** (revision 2, b81 strict totals; the three ``call 0x105800`` of the try paths:
  ``0x107F8A`` in the run handler, ``0x109011`` and ``0x109788`` in the pass handler): after a PAT kick the simulator
  moves the ball to the kickoff spot (``mov [line to goal], 70.0`` and the down, to-go and ``[0xA971CC]`` cleared at
  ``0x109E56``/``0x10A09E``) before it picks the kickoff (``0x105800``: an onside kick, state 8, when the kicking club
  trails in the fourth quarter) and sets the kickoff state; after a two-point try it did not, so the kickoff started
  from the try spot, the 2. An onside kick (``0x1072C0``: ``line -= 8..15``) that the kicking club recovered gave it a
  first down at -6 to -13, inside the other end zone, and the next snap scored 6 with no player credited; a regular
  kickoff from the 2 went out the back more often (the receiving club started at its 20 on a median kickoff, against
  its 23 after a PAT). The page does the PAT path's spot setup, then calls ``0x105800``: the kickoff after a try is the
  same as after a PAT. In 190 simulated seasons (beta 81 panels) this scored 1.81 touchdowns a season that no player
  made (0.93 a season in games the scoring club won by 1-6).
* **Blocked punt behind the punter's goal line** (revision 2; ``0x10A2C7``, the block branch's ``pop ebx ; mov [next
  state], 3``, and ``0x10A674``, the return handler's ``mov [next state], 2``): the punt routine's 5% block
  (``0x10A1B3``: the ball goes back up to 20 yards) from inside the punter's own 20 can put the ball behind his goal
  line; the change of possession then gave the blocking club a first down inside that end zone, with no score, and the
  next snap scored 6. Now a block that leaves the ball behind the punter's goal line is a touchdown for the blocking
  club or a safety, by a private draw (the fixture's seed and a counter, as the goal-line runs): touchdown with chance
  ``BLOCKED_PUNT_TD_SHARE`` (NFL 2010-2025: below). The touchdown runs the simulator's return state (14) with the
  defender the block branch picked second (the recoverer) as the returner, from the goal line with no gain: the return
  handler scores it (6 points, the try to follow), and the postgame merge credits it to him through the block's own
  record (type 0xC) as a blocked-punt return touchdown (the defensive touchdown field, 23, and his 6 points), with no
  return yards. The team-line punt return and punt-return touchdown the return handler books (+0x83, +0x1AC, +0x85)
  are taken back, so no team punt return appears that nobody made. The safety is the commit's own safety block
  (``0x106852``..``0x1068CD``, the same writes: 2 points to the blocking club, the drive marked as a safety, a free kick
  from the punting club's 20), with the punt's record (not the block's) flagged as the scoring play, so no player is
  credited a touchdown. 2.14 such touchdowns a season in the same panels (0.39 in games won by 1-6).

* **Onside kick recovered by the kicking club** (revision 2; ``0x1074D4``, the ``call 0x102120`` in the next play's
  setup after an onside kick, the post-play handler's case for state 8): the play log (``0xE53800``: [+0] the open
  drive's index, [+4] the records, a 128-entry drive summary at +0x3C74 whose bits 8-20 give each drive's first record)
  gets a drive at the kick (``0x1072E2``, first record = the kick's) and the kick's record is tagged with it
  (``0x102230``, bits 7-13). When the kicking club recovers, the handler opens the recovering club's drive at the next
  record (``0x1073A7``/``0x1073B1``), and the next play's setup (``0x1074D4``, ``0x102120`` with records - 1) moved that
  drive's first record back onto the kick's record: the kick's drive was left empty with its record tagged to it outside
  its range. The postgame merge's stat walker (``0x1EB7E0``) skips the other club's drives by jumping to their end and
  stops for good when that end is not past the record (``0x1EB87B``): for the club that did not recover, none of its
  later plays in that game counted in its players' stats (box score and season), though the scoreboard had them. Found
  from the harness's strict totals (a club's season touchdowns or punts one short of the plays it made: all 15 such
  club-seasons in the beta 81 panels had a recovered onside kick before the missing play). The setup still
  makes the original call, so the drive table is the original game's byte for byte; when the open drive is the one
  the recovery opened, it first retags the kick's record with that drive (the review's option (c)), so the record lies
  inside the drive it names. A kick the receiving club recovers is left as it is.

* **A punt or kick dead in the receiving end zone** (revision 2, the review's F3; ``0x10778D``, the post-punt fair
  catch's ``mov ecx, [line to goal]``, and ``0x1068D0``, the commit's branch for a play that starts and ends behind the
  goal line): a punt can come down up to 7 yards deep (the coffin-corner spread at ``0x10A3E0``..``0x10A449``); after
  the change of possession the post-punt case (``0x107615``) rules a touchback only with chance line x 0.1 - 10 (0 to
  70% at 100..107), and otherwise a fair catch (``0x10778D``) gave the receiving club a first down inside its own end
  zone, or a return started there; kickoffs and free kicks landing 0 to 4 yards deep are always returned
  (``0x1074E8``). A return that started and ended behind the goal line went to the commit's rule for such plays: the
  ball at the 1 (line 99). Now a fair catch behind the goal line goes to the retail touchback block itself
  (``0x107657``: the punt's net distance and touchback flag, ``0x1032F0``, the new drive), and a return (states 13-16:
  kickoffs and free kicks, punts, turnovers) that starts and ends behind the goal line is a touchback at the 20, the
  spot every touchback in the simulator used (``0x1032F0``: line 80; from revision 3 a kickoff from the kick rules'
  spot goes to their touchback line, below), with no return yards; for a kick or punt it books no return and marks the touchback as the native paths do (the record's
  touchback flag, a punt's net distance to the 20, no returner: the kicker's or punter's touchback counts); any other
  play keeps the commit's rule. An onside kick (8 to 15 yards from the 30) cannot reach an
  end zone.

* **The played game's kick rules in the simulator** (revision 3, b81 sim kickoff; six sites: ``0x1047E0`` the kickoff
  state's entry, ``0x1072C0`` the onside kick's, ``0x10487A`` the kick distance, ``0x1074E8`` the post-play case after a
  kick, ``0x10753A`` its touchback's ``call 0x1032F0``, ``0x109A8A`` the kick routine's adjusted yards). The modern kick
  rules (``nfl2k5_kick_rules``: kickoff from the 35, a kickoff touchback to the 35, the extra point from the 15) and
  the Experimental dynamic kickoff (``nfl2k5_dynamic_kickoff``) changed played games only: the simulator kicked off
  from the 30 (line 70), put every touchback at the 20, returned about 96% of kickoffs to about the own 23.5 and kicked
  every extra point from the 2 (97.5% made). The page reads the running executable, so every build route agrees:
  the kick rules are on when their touchback site ``0xB63AB`` no longer holds retail's ``fmul`` (0xD8), and their
  spots are their own floats at ``0x1AFCC0`` (cm from midfield: kickoff, touchback, extra point); the dynamic kickoff
  is on when its launch hook ``0x222CA0`` no longer holds retail's ``sub esp`` (0x83). With the kick rules off
  (Retail kicking, power-only options), the page is revision 2 byte for byte in effect.

  - Kick rules on: a kickoff or onside kick from the retail spot (line 70: every kickoff setter, the PAT and try paths,
    the opening, half and overtime kickoffs) leaves from their spot (the 35, line 65); a free kick after a safety (line
    80) is left alone. A kickoff's touchback goes to their touchback line (the 35), a free kick's to the 20; a kickoff
    return held in the end zone (the revision 2 rule above) to the same line. The extra point is kicked from their PAT
    line (the 15, a 32-yard kick; a two-point try stays at the 2), and the kick routine's rating-adjusted yards get
    ``PAT_TERM / 0.015`` fewer (the chance falls 0.015 a yard): the stock chance from the 15 made 81.2% of the 37,869
    simulated extra points of panels F and T, the term makes it 95.77%, the NFL 2025 rate (1268 of 1324); the 0.98
    cap stays. Without the dynamic kickoff (Advanced) the kick itself is retail's distance model from the new spot.
  - With the dynamic kickoff (Experimental) a kickoff from their spot follows nflverse 2025 (``KICKOFFS_2025``, 2830
    kickoffs from the 35, onside kicks left out), drawn from the fixture's private stream (tag KICK; never the match
    generator): the kicker aims at the landing zone (71.8%) or into the end zone; a kick into the end zone is a
    touchback to the 35 when the returner takes it (65.1%) or a return from where it came down (``END_ZONE_LANDING``);
    a landing-zone kick rolls into the end zone (4.2%: touchback at the 20), falls short or goes out (3.5%: the
    receiving 40) or is returned from where it came down (``FIELD_LANDING``). A return is drawn by the simulator's own
    return (its returner and tackler, its touchdown rule) from where retail's kick from the 30 would have come down (at
    most 4 yards deep), and a rank-preserving map (``START_MAP``: the simulator's starts against 2025's, never past the
    1; a touchdown stays one) moves its start to the 2025 starts (mean own 30.15); the ball then goes back to where the
    kick came down, so the return yards are the start less the landing.
  - Kickoff-return touchdowns (both, with the kick rules on): the simulator's return handler scores a kickoff return
    when its gain passes 50 yards with a fast returner, or on its breakaway branch; revision 2's simulator scored
    0.97% of kickoff returns (26 a season; nflverse 2025: 0.32%). Such a touchdown now stands with chance
    ``KR_TD_KEEP`` (a private draw), so the returner's own rule still decides who gets the chances; otherwise he is
    stopped on a long return between his 50 and the other club's 20 (``0x10A674``'s ``block_gain``: the dynamic map's
    touchdown branch, or ``kr_adv`` for a return without the map). Punt returns keep their rule (1.46% of punt
    returns, inside 2025's interval).

The Retail setting of Simulated season realism leaves the simulator as the original game has it, these four bugs
included.

One fixed page at ``SIM_OUTCOMES_VA`` (``nfl2k5_xbe_space``), placed like the quarterback pages; every site is pinned
to its retail bytes; Retail (``remove``) restores the sites and empties the page. A page and sites revision 1 wrote
(frozen in ``nfl2k5_sim_outcomes_b81_r1``), revision 2 wrote (``nfl2k5_sim_outcomes_b81_r2``) or revision 3 wrote
(``nfl2k5_sim_outcomes_b81_r3``) read "previous" and are upgraded in place.

Revision 4 (b81 scoring2, SC1 red-zone realism, third downs; the sites of revision 3, re-pointed at the packed page):

* **A stopped goal-line run keeps a non-scoring result from its own snap spot.**  Revisions 1-3 put every run the
  goal-line rule stopped at the 1 (from the 1: no gain).  Per play the touchdown rates matched the NFL, but every failed
  try from the 2 to the 5 moved to the 1, so simulated clubs snapped 1.14 plays a game at the 1 against the NFL's 0.645
  (2025; at the 2 and from the 3 to the 5 the counts matched: 0.46 / 0.44 and 1.31 / 1.34), and the extra tries there
  made about 0.19 rushing touchdowns a club-game too many (pilot c3 of the scoring2 lane).  A stopped run now gains
  ``g`` yards, ``g`` drawn from the NFL 2025 regular season's non-scoring runs snapped at the same distance (the 1, the
  2, the 3, the 4-5; ``GOAL_LINE_MISS``: from the 1 mostly no gain or a loss, from the 3 mostly one or two yards),
  lowered a yard at a time until it is short of the line (a whole gain is credited as itself).  The keep draw now reads
  the high 16 bits of the same private hash (revisions 1-3: the low 16; the same chance, another draw per play) and the
  stopped run's gain its low byte; the match generators are untouched.  No drive,
  record or stat path changes: the stopped run is an ordinary short gain or loss, which the commit credits as before
  (revision 1 chose "line - 1" for simplicity; its design gives no accounting reason, and the strict-totals observer
  stays exact on the scoring2 pilot).
* **The game factor never piles gains up at the 1.**  A positive short gain that the factor would carry across the goal
  line was set to the last yard (line - 1), from anywhere on the field; it now keeps its unscaled gain (the factor never
  makes or removes a touchdown, as before).
* **Third downs convert at the NFL's rate for their distance** (the commit, after the factor, before the goal-line filter).
   Simulated third downs converted 42.6% (pilot c9) against the NFL's 39.8%
  on the same number of third downs, so drives ran 6.7 plays against 5.95; the excess is third and long (10+: 0.302
  against 0.203) and a little at 2-3.  A third-down run or completion the commit would credit as reaching the line to
  gain (its own rounded gain at least the distance), short of the goal line, keeps its gain with chance
  ``THIRD_DOWN_KEEP`` for its distance band (1, 2-3, 4-6, 7-9, 10+); otherwise it gains ``g`` from the NFL 2025 regular
  season's failed third-down completions and runs at that distance (``THIRD_DOWN_MISS``), lowered a yard at a time until
  it is short of the line to gain, so the next play is a fourth down.  Touchdowns, losses, returns (the return
  handler's call), tries and other downs are untouched.  The draw is the fixture's private stream (tag ``TD_TAG``,
  counter reset per fixture: the high 16 bits keep, the low byte picks the gain); the match generators are untouched.
  The goal-line, blocked-punt and kick streams now draw through one shared routine (the same values), and the code
  blocks are packed from the start of the page (revisions 1-3 left fixed gaps between them); the red-zone block, data
  and state keep their places (state 8 bytes lower for the two third-down counters).
"""
from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from .nfl2k5_draft_ai import _Asm

OWNER = "nfl2k5_sim_outcomes"
LABEL = "EXPERIMENTAL / UNWITNESSED"
BUILD_CAPTION = "Simulated game outcomes"
HELP_TEXT = (
    "Part of Simulated season realism. In games the CPU simulates, home clubs get a home-field edge (they win about 54% "
    "of games, as in the modern NFL), clubs have better and worse days, CPU coaches use the same modern two-point chart "
    "in simulated games as in played ones, ties are possible in every season, not only the first (with the overtime "
    "option's 10-minute simulated overtime), a game decided on the last play of regulation ends there instead of going "
    "on into an overtime, runs from the goal line score about as often as in the NFL, third downs are converted about "
    "as often as in the NFL at each distance, a kickoff after a two-point try "
    "leaves from the usual spot, a punt blocked behind the goal line is a safety or a touchdown for the blocking "
    "club (the original game gave it the ball inside that end zone), after an onside kick the kicking club "
    "recovers, the other club's plays still count in its players' stats, and a punt or kickoff that ends dead in the "
    "receiving end zone is a touchback. With the modern kick rules, simulated games use them too: kickoffs from the "
    "35, touchbacks to the 35 and extra points from the 15, made about as often as in the NFL; with the Experimental "
    "dynamic kickoff, simulated kickoffs end in touchbacks, returns and starts about as often and as far as in the 2025 "
    "NFL. This also applies to the rest "
    "of a played game you choose to simulate from the pause menu. Ratings and rosters are unchanged.")
CODE_SIZE = 0x1000
PLACEHOLDER_VA = 0x1534000      # nfl2k5_xbe_space.SIM_OUTCOMES_VA (checked in apply)
STATE_OWNER = "nfl2k5_sim_outcomes_state"
STATE_VA = 0x153D000            # nfl2k5_xbe_space.SIM_OUTCOMES_STATE_VA (revision 5: pure data page, never writes 0x1534000)

# ---- calibration levers (game-outcomes DESIGN.txt; fitted on the calibration roots, frozen before the confirmation) --
HOME_EDGE = 0.027               # home gains x (1 + edge), away gains x (1 - edge); calibration round 1 (below)
FORM_SIGMA = 0.10               # SD of the per-game form factor; calibration round 1 (below)
M_LOW, M_HIGH = 0.70, 1.30      # clamp of the game factor
# Chance that a goal-line run's touchdown stands, by distance at the snap (the 1, the 2, the 3, the 4-5): real / sim per
# play rate (DESIGN problem 3: 57.7/84.0, 45.2/76.1, 36.3/66.9, 24.9/44.9). Calibration round 1 kept them: runs scored
# 58-59/44-46/37-41% from the 1/2/3 (NFL 58/45/36) and two-point tries converted 44-46% (47.5).
# Calibration round 1 (2501-2502 x 2 seasons; control fb-targets 0c2729b9, 51.2% home wins, +0.03 points): home edge
# 0.045 gave 60.0% and +3.04, 0.07 gave 61.5% and +4.2 (game-outcomes STATUS.txt). 0.027 aims at 54-55% and +1.7 from the
# 40-season baseline 49.4% / -0.15 (real 53.95% / +2.06). Form 0.08 and 0.12 bracket the real residual margin SD (12.2).
# 12/24, fitted again on four full seasons of the 2026 ratings: runs scored 0.676 / 0.487 / 0.395 / 0.341 with the first
# chances (0.69, 0.59, 0.54, 0.55), against 0.559 / 0.437 / 0.328 / 0.263 in the NFL's 2024 to 2026 seasons.
GOAL_LINE_KEEP = (0.57, 0.53, 0.45, 0.42)
# Revision 4: what a stopped goal-line run gains, by snap distance (the 1, the 2, the 3, the 4-5): the NFL 2025 regular
# season's non-scoring runs (nflverse play by play: 117, 74, 90 and 183 runs; losses of 3 or more counted as 3, the one
# 2-yard non-scoring run from the 2 as 1). Counts of gains -3, -2, -1, 0, 1, 2, 3, 4.
GOAL_LINE_MISS = ((6, 9, 26, 76, 0, 0, 0, 0), (3, 4, 12, 20, 35, 0, 0, 0), (8, 6, 8, 15, 20, 33, 0, 0),
                  (13, 7, 10, 20, 38, 37, 45, 13))
GOAL_LINE_MISS_FIRST = -3        # the gain of each row's first column
# Revision 4: red-zone completions. Season realism's flat 0.64 on every
# completion snapped inside the 20 is retired (its RZ_PASS_SCALE is 1.0 from b81 scoring2); instead a completion snapped
# inside the 20 scores with the NFL 2025 touchdown rate per completion for its distance (1-5, 6-10, 11-20: 0.898,
# 0.492, 0.231; nflverse, 2,072 red-zone completions) and otherwise gains u x (line - 0.5) yards, u uniform (NFL 2025
# non-touchdown red-zone completions end between none and about nine tenths of the distance, near uniformly). The
# completion block of nfl2k5_sim_scoring (revision 2) calls this through its gate; it answers eax = 1 when it set the gain.
RZ_BOUNDS = (5.5, 10.5)              # yards to goal at the snap: 1-5, 6-10, 11-20
RZ_TD_PER_COMPLETION = (0.898, 0.492, 0.231)
RZ_LINE = 20.0
FN_CHANCE = 0x00102030           # stdcall(float p) -> eax = a match-generator draw below p (the breakaway roll's)
FN_UNIFORM = 0x00048B90          # thiscall(ecx = generator) -> st0 = u in [0, 1)
MATCH_RNG = 0x00E5FCA0           # the match generator
TWENTY = 0x004E6970              # 20.0 (retail read-only float)
# Revision 4 (scoring2, the project's (3)): the catch extension. A completion outside the 20 that the completion block
# keeps (its breakaway roll fails) gains E = EXT_MIN + u x EXT_SPAN / EXT_CHANCE more yards when u < EXT_CHANCE (one
# uniform), unless that would reach the goal line. With the breakaway stop moved to the 30 (nfl2k5_sim_scoring) this
# shapes simulated completions toward the NFL 2025 length bins (0-9 / 10-19 / 20-29 / 30-39 / 40+: 0.566 / 0.296 / 0.088 /
# 0.030 / 0.020; offline on pilot c5's 18,500 catches: 0.538 / 0.302 / 0.097 / 0.042 / 0.022, from 0.606 / 0.300 / 0.019 /
# 0.033 / 0.042) and puts back the credited yards the realistic touchdown origins removed (+14 a club-game offline).
# 12/24, fitted again on six full seasons of the 2026 ratings: 11.94 yards a completion outside the 20 with 0.16, the NFL's
# 2024 and 2025 seasons 11.49 and 11.51.
EXT_CHANCE = 0.133               # beta 81: 0.16
EXT_MIN = 10.0
EXT_SPAN = 14.0
GOAL_LINE_BOUNDS = (1.5, 2.5, 3.5, 5.5)    # yards to goal at the snap: the 1, the 2, the 3, the 4-5
# Revision 4: third downs. Simulated third downs converted 42.6% (pilot c9;
# the integration control 45.0%) against the NFL's 39.8% (2025) on the same 12.5 third downs a club-game, so drives ran
# 6.7 plays (NFL 5.95). By distance to go (1, 2-3, 4-6, 7-9, 10+) c9 converted 0.617 / 0.566 / 0.417 / 0.305 / 0.302 and
# the NFL 0.672 / 0.546 / 0.434 / 0.314 / 0.203: the excess is third and long (and a little at 2-3); third and 1 is under
# (no keep can raise it). A third-down run or completion that the commit would credit as reaching the line to gain, short
# of the goal line, keeps its gain with chance THIRD_DOWN_KEEP[band] (NFL / c9 rate; ones where c9 is inside the NFL's
# interval); otherwise it gains g, drawn from the NFL 2025 regular season's failed third-down completions and runs at that
# distance (no penalty, sack, turnover or touchdown; THIRD_DOWN_MISS: counts x 2 on each band's grid of eight gains, first
# + step x column, a gain between two grid points split between them, gains past the ends at the ends), lowered a yard at
# a time until it is short of the line to gain. Touchdowns, losses, returns, tries and other downs are untouched; the draw
# is the fixture's private stream (tag TD_TAG), so the match generators are untouched and a fixture replays exactly.
# 12/24, fitted again: with completions back at the real level on the 2026 ratings (nfl2k5_sim_qb_injuries_code.COMPLETION_BASE)
# two full seasons converted 45.5% (0.718 / 0.604 / 0.470 / 0.336 / 0.221 by band, interceptions counted as failures;
# the NFL's 2024 to 2026: 40.2%, 0.690 / 0.535 / 0.444 / 0.329 / 0.204) and scored 24.1 points a club-game (NFL 21.8 to 23.0).
THIRD_DOWN_BOUNDS = (1.5, 3.5, 6.5, 9.5)   # yards to go at the snap: 1, 2-3, 4-6, 7-9, 10+
THIRD_DOWN_KEEP = (1.0, 0.84, 0.94, 1.0, 0.61)
# (third-down keeps, extension chance) an earlier build of this revision wrote: read as "previous", upgraded in place.
PREVIOUS_CHANCES = {"beta 81": ((1.0, 0.965, 1.0, 1.0, 0.672), 0.16)}
THIRD_DOWN_GRID = ((-3, 1), (-3, 1), (-2, 1), (0, 1), (-1, 2))     # (first gain, step) of each band's eight gains
THIRD_DOWN_MISS = ((20, 30, 60, 250, 0, 0, 0, 0), (34, 18, 54, 66, 156, 96, 0, 0), (32, 22, 42, 64, 70, 114, 96, 60),
                   (58, 50, 60, 58, 88, 82, 144, 100), (82, 110, 166, 242, 278, 306, 151, 151))
TD_TAG = 0x3352444E                        # "3RDN"
RETURN_COMMIT_RETURN = 0x0010A6B1          # the return handler's call of the commit (0x10A6AC): never a third down's gain
GOAL_LINE_RUN_RETURNS = (0x00107D12,)   # the run handler's call of 0x106480 (0x107D0D); under season realism
                                        # 0x1085BD (sack, quarterback's run) is direct too, 0x10921A its pass-yard cave
RUN_COMMIT_CALL = 0x00107D0D            # e8 -> 0x106480 (checked on built executables)
IRWIN_HALL_MEAN = 510.0         # four bytes: mean 4 x 127.5
IRWIN_HALL_SD = 147.80          # four bytes: sqrt(4 x (256^2 - 1) / 12)

# ---- simulator globals (all read in the retail executable; see DESIGN.txt) -------------------------------------------
SIM_OFFENSE = 0x00A9719C
SIM_DEFENSE = 0x00A971A0
SIM_KIND = 0x00A971C0           # 0 scrimmage, 1 kickoff, 4 try
SIM_LINE_TO_GOAL = 0x00A97200
SIM_PERIOD_INDEX = 0x00A971F0   # 0..3 quarters, 4 overtime
SIM_CLOCK_FRACTION = 0x00A971F8
SIM_RECORD = 0x00A97210         # the replayed first instruction of 0x106480 reads it
HOME_SIDE = 0x00A96B68          # side 0 summary; [HOME_SIDE] = the home club's team object
AWAY_SIDE = 0x00A96E80
SEASON, WEEK = 0x00E576B8, 0x00E576B4
MODE, STAGE = 0x00E576A0, 0x00E576A4
MATCH_WORDS = (0x00E5FCA8, 0x00E5FCB0)
FN_TEAM_SCORE = 0x00102200      # eax = side summary -> st0 = its score
FN_FLOAT_TO_INT = 0x00100F00    # stdcall(float) -> eax

# ---- sites ------------------------------------------------------------------------------------------------------------
COMMIT_SITE = 0x00106480
COMMIT_RETAIL = bytes.fromhex("8b0d1072a900")       # mov ecx, [0xA97210]
COMMIT_RESUME = COMMIT_SITE + len(COMMIT_RETAIL)
TRY_SITE = 0x00103260
TRY_RETAIL = bytes.fromhex("51a19c71a900")          # push ecx; mov eax, [0xA9719C]
TIES_SITE = 0x0010B2E9
TIES_RETAIL = bytes.fromhex("395d107421")           # cmp [ebp+0x10], ebx; je 0x10B30F
TIES_SKIP = 0x0010B30F
# The period-advance routine 0x1061F0, after the period index is stored (eax): 0x106400 `cmp eax, 4 ; jle 0x106423`
# selects the end of regulation. The hook replaces those 5 bytes only. 0x106423 (cmp edi,ebx ; je overtime) and 0x106427
# (mov [state], 0x12: the game is over) stay retail: 0x106427 is also the target of the overtime-expiry branches
# 0x106407 and 0x106410 (the overtime owner's sim_tie returns there), so it must stay an instruction boundary.
REG_SITE = 0x00106400
REG_RETAIL = bytes.fromhex("83f8047e1e")       # cmp eax, 4 ; jle 0x106423
REG_PREPLAY = 0x00106423         # retail: the end of regulation before a play (cmp edi,ebx ; je 0x106450 ; game over)
REG_GAME_OVER = 0x00106427       # retail: mov [state], 0x12, then the game-over tail (returns 5)
REG_OVERTIME = 0x00106450        # retail: tied at the end of regulation -> overtime kickoff (state 1), returns 4
COMMIT_CLOCK_RETURN = 0x00106A14  # 0x1061F0 called by the commit (mid-play)
# Revision 2 (b81 strict totals): the try paths' kickoff and the blocked punt.
FN_KICKOFF_CHOICE = 0x00105800   # returns 1 for an onside kick (state 8): fourth quarter, kicking club behind
TRY_KICKOFF_SITES = (0x00107F8A, 0x00109011, 0x00109788)   # `call 0x105800` in the try paths (run; pass; pass)
BLOCK_SITE = 0x0010A2C7
BLOCK_RETAIL = bytes.fromhex("5bc705b871a90003000000")      # pop ebx ; mov dword [next state], 3
BLOCK_GAIN_SITE = 0x0010A674
BLOCK_GAIN_RETAIL = bytes.fromhex("c705b871a90002000000")   # mov dword [next state], 2 (st0 = the return's gain)
FN_DRIVE_START = 0x00102120     # eax = first record: the open drive's summary (first record, side, field position)
FAIR_CATCH_SITE = 0x0010778D    # after a punt: the fair catch's first down (mov ecx, [line to goal])
FAIR_CATCH_RETAIL = bytes.fromhex("8b0d0072a900")
PUNT_TOUCHBACK = 0x00107657     # after a punt: the retail touchback block (net distance, record flag, 0x1032F0, drive)
FAIR_CATCH_RESUME = 0x00107793
END_ZONE_SITE = 0x001068D0      # the commit: a play that starts and ends behind the goal line (fld [line to goal])
END_ZONE_RETAIL = bytes.fromhex("d9050072a900")
COMMIT_DEEP_CONST = 0x004F6B8C  # the retail constant that branch subtracts (99.0's rule)
RETURN_STATES = (13, 16)        # kick, punt and other returns
ONSIDE_SETUP_SITE = 0x001074D4  # `call 0x102120` after an onside kick (eax = records - 1)
FN_POSSESSION = 0x001048D0       # state 3: the other club takes the ball (line flipped, down and to-go reset)
SIM_RETURNER, SIM_TACKLER, SIM_PUNT_DISTANCE = 0x00A971A4, 0x00A971A8, 0x00A971B0
SIM_DOWN, SIM_TO_GO, SIM_KICK_CLEAR = 0x00A971E8, 0x00A971FC, 0x00A971CC   # down 0-3 (dword), to go (float)
PUNT_RETURN_STATE = 14
KICKOFF_LINE = 70.0
# The NFL's split, from nflverse play-by-play 2010-2025 (16 seasons, regular season and postseason; plays with
# punt_blocked = 1): of the 39 blocked punts that ended in or behind the kicking club's end zone, the blocking club
# recovered in the end zone for a touchdown in 22 and the ball went out of the end zone for a safety in 17 (the 52
# other blocked-punt touchdowns were returns from the field of play, which the simulator's block never reaches).
BLOCKED_PUNT_TDS, BLOCKED_PUNT_SAFETIES = 22, 17
BLOCKED_PUNT_TD_SHARE = BLOCKED_PUNT_TDS / (BLOCKED_PUNT_TDS + BLOCKED_PUNT_SAFETIES)
STEP_SITE = 0x0010B251
STEP_RETAIL = bytes.fromhex("e8ca9dffff")                    # call 0x105020 (before every state handler)
FN_DISPATCH = 0x00105020
SIM_STATE = 0x00A971B8

# Revision 3 (b81 sim kickoff): the simulator follows the played game's kick rules (nfl2k5_kick_rules) and, with them,
# the dynamic kickoff (nfl2k5_dynamic_kickoff). Both are read from the running executable, so every build route agrees.
KR_TOUCHBACK_SITE = 0x000B63AB   # nfl2k5_kick_rules.TOUCHBACK_SITE_VA: retail `fmul dword [0x4F0F98]` (0xD8) until its
                                 # spots are installed (a call: kick_rules, or the 25th Anniversary owner's trampoline)
KR_FLOATS = 0x001AFCC0           # nfl2k5_kick_rules.CAVE_VA: kickoff, -kickoff, touchback, PAT (cm from midfield)
KR_FLOAT_KICKOFF, KR_FLOAT_TOUCHBACK, KR_FLOAT_PAT = KR_FLOATS, KR_FLOATS + 8, KR_FLOATS + 12
DK_LAUNCH_SITE = 0x00222CA0      # nfl2k5_dynamic_kickoff.HOOKS["launch"]: retail `sub esp, 0x20` (0x83) until installed
KICKOFF_ENTRY_SITE = 0x001047E0  # state 7, the kickoff (and the free kick after a safety): push ecx ; mov eax, [log]
KICKOFF_ENTRY_RETAIL = bytes.fromhex("51a11072a900")
ONSIDE_ENTRY_SITE = 0x001072C0   # state 8, the onside kick: the same two instructions
KICKOFF_DISTANCE_SITE = 0x0010487A   # fstp [esp+8] (50 + 30 x rand x f(kicker)) ; fld [line to goal]
KICKOFF_DISTANCE_RETAIL = bytes.fromhex("d95c2408d9050072a900")
POST_KICK_SITE = 0x001074E8      # the post-play case after a kick (previous state 7): fld [line to goal]
POST_KICK_RETAIL = bytes.fromhex("d9050072a900")
KICKOFF_TOUCHBACK_BLOCK = 0x0010752A   # that case's touchback (record flag, 0x1032F0, the next play, the new drive)
KICKOFF_RETURN_BLOCK = 0x00107582      # that case's return (returner, tackler, the return state 13)
KICKOFF_TOUCHBACK_CALL = 0x0010753A    # call 0x1032F0 in that block (kickoffs and free kicks only; punts: 0x107689)
FN_TOUCHBACK = 0x001032F0        # first and 10 at the 20 (line 80), kind 0, next state 2
FN_SELECTOR = 0x00106A30         # the next play
PAT_DISTANCE_SITE = 0x00109A8A   # the kick routine: fadd [esp+0x10] (yards) ; fstp [esp+0x28] (the rating-adjusted yards)
PAT_DISTANCE_RETAIL = bytes.fromhex("d8442410d95c2428")
STOCK_SLOPE = 0.015              # the kick chance falls 0.015 per adjusted yard (0x4F6BDC; nfl2k5_sim_scoring)
# nflverse play-by-play 2025 (regular season and postseason), the 2830 kickoffs from the 35 that were not onside kicks:
# 520 touchbacks to the 35, 279 kicks into the end zone that were returned (or fielded there), 86 landing-zone kicks
# that went into the end zone (touchback to the 20), 72 short of the landing zone or out of bounds (the 40), and 1873
# returned from the field (1865 returns, 8 muffs and the like). As the CPU kicker's aim and the returner's choice: aim at
# the landing zone 2031 / 2830, take the touchback 520 / 799 of the kicks that reach the end zone; of the landing-zone
# kicks 86 / 2031 roll into the end zone and 72 / 2031 fall short or go out.
KICKOFFS_2025 = {"touchback_35": 520, "end_zone_returned": 279, "touchback_20": 86, "the_40": 72, "returned": 1873}
AIM_LANDING_ZONE = 2031 / 2830
TOUCHBACK_CHOICE = 520 / 799
ROLL_INTO_END_ZONE = 86 / 2031
SHORT_OR_OUT = 72 / 2031
SHORT_LANDING = 30.0             # where a short kick is spotted down (the 40 is given instead): its credited distance
# Where returned kicks came down (the receiving club's yard line; nflverse spots a ball fielded in the end zone at 0),
# as inverse-CDF knots (u, yard line), the same 2025 kicks: end zone (279) and field (1873).
END_ZONE_LANDING = ((0.0, -9.0), (0.1, -2.0), (0.25, -1.0), (0.5, 0.0), (1.0, 0.0))
FIELD_LANDING = ((0.0, 1.0), (0.1, 1.0), (0.25, 2.0), (0.5, 4.0), (0.75, 7.0), (0.9, 9.0), (0.95, 11.0), (0.99, 15.0),
                 (1.0, 20.0))
# The return start: the simulator's own return is drawn as for its own kickoff (the ball where retail's distance
# would put it from the 30, at most 4 yards deep: its returner and coverage draw and its touchdown rule, so kick-return
# touchdowns stay as frequent as today), and a rank-preserving map moves its start (own yard line) to the 2025 starts;
# the ball then goes back to where the kick came down, so the return yards are the start less the landing. Knots
# (simulator start, 2025 start) at the quantiles 0.01, 0.02, 0.05, 0.1, 0.2, ..., 0.9, 0.95, 0.975, 0.99, 0.995: the
# simulator's from #49 panel F (70,192 returns from the 30: mean own 23.6), the 2025 ones from 2143 returns (mean own
# 30.15); slope 1 outside them; never past the 1 (a touchdown stays the return rule's).
START_MAP = ((17.68, 15.0), (18.24, 18.0), (19.16, 21.0), (20.16, 23.0), (21.55, 25.0), (22.31, 27.0), (22.86, 28.0),
             (23.43, 29.0), (24.04, 30.0), (24.70, 32.0), (25.42, 34.0), (26.22, 37.0), (26.67, 42.0), (27.03, 49.0),
             (35.21, 60.0), (51.88, 85.0))
RETAIL_30, RETAIL_104 = 0x004E693C, 0x004F6BAC   # retail 30.0 and 104.0 (0x1074E8's touchback depth)
# The PAT from the 15 (32 yards): the stock extra-point chance there (base 0.90 + 0.375 - 0.015 x adjusted yards) made
# 81.2% of the 37,869 simulated PATs of panels F and T; nflverse 2025 made 1268 of 1324 (95.77%). One term, PAT_TERM
# (the same as PAT_TERM / 0.015 fewer adjusted yards), gives 95.77% on those kicks; the 0.98 cap stays.
PATS_2025 = (1268, 1324)
PAT_TERM = 0.1739
# Kick-return touchdowns. The simulator's return handler (0x10A4B0, state 13) scores a
# kickoff return when its gain (line - 88 + 5 x rand + the returner's draw 0x103860) passes 50 yards and the returner
# is fast (byte +0x36 at least 80), or on its breakaway branch (the whole line): measured on revision 2's simulator
# (lane pilot B0, panel T's executable, 76004/76001/47001, one season each), 79 touchdowns on 8,138 kickoff returns
# (0.97%, 95% interval 0.78-1.21%; 26 a season) against nflverse 2025's 7 on 2,171 (0.32%; 0.16-0.66%) and 0.49-0.73% in
# 2015-2024. With the kick rules on, such a touchdown stands with chance KR_TD_KEEP (0.32 / 0.97), drawn from the
# fixture's KICK stream, so the returner's own rule (his speed and his draw) still decides who gets the chances;
# otherwise he is stopped on a long return, at his 50 + 30 x u (KR_STOP_LOW, KR_STOP_SPAN: the other club's 50 to its
# 20). Punt returns are not changed (B0: 1.46%, 1.17-1.83%, inside 2025's 1.74%, 1.06-2.85%).
KR_TDS_B0 = (79, 8138)
KR_TDS_2025 = (7, 2171)
KR_TD_KEEP = 0.33
KR_STOP_LOW, KR_STOP_SPAN = 50.0, 30.0
RETAIL_50 = 0x004E72A4           # retail 50.0 (the return handler's touchdown threshold, 0x10A5C7)
KICK_RETURN_STATE = 13           # [PLAY_KIND_STATE] during a kickoff or free-kick return
PLAY_KIND_STATE = 0x00A971BC     # the play being resolved (13 kick return, 14 punt return; the commit's own test)
C_RETURN, C_TB35, C_TB20, C_SPOT40 = 1, 2, 3, 4
KICK_TAG = 0x4B49434B            # "KICK"

# ---- page layout --------------------------------------------------------------------------------------------------------
# Revision 4: the code blocks are packed from offset 0 in _BLOCK_ORDER (revisions 1-3 placed each at a fixed offset and
# left the slack between them; the third-down block needed it), the red-zone block stays at RZ_OFF (nfl2k5_sim_scoring
# jumps into it) and the data at DATA_OFF (the mark nfl2k5_sim_scoring checks).
RZ_OFF = 0xE00                  # revision 4 (scoring2): red-zone completions and the catch extension; data and state
DATA_OFF = 0xEC0                # moved up 0xC0 for them
MARK = b"SIMOUT4\0"
D_MARK, D_HOME_UP, D_HOME_DOWN, D_FORM_UNIT, D_LOW, D_HIGH, D_MEAN, D_C90 = 0x00, 0x08, 0x0C, 0x10, 0x14, 0x18, 0x1C, 0x20
D_THRESHOLDS = 0x24             # 33 bytes: margins -16..+16
D_GOAL_BOUNDS, D_GOAL_KEEP = 0x48, 0x58   # 4 floats; 4 dwords (the keep chance x 65536)
D_HALF = 0x68                   # 0.5: the commit's rounding (retail [0x4E4184])
D_BLOCK_TD, D_C100, D_C80 = 0x6C, 0x70, 0x74   # revision 2: the touchdown threshold (x 65536), 100.0 and 80.0
STATE_OFF = 0xF38               # revision 4: 8 bytes lower (the data's spare), for the third-down counters
S_KEY, S_FACTORS, S_SEED, S_FIXTURES, S_SCALED, S_TMP, S_PENDING = 0x00, 0x04, 0x0C, 0x10, 0x14, 0x18, 0x1C
S_DEFERRED, S_FINAL, S_OVERTIME = 0x20, 0x24, 0x28   # counters: deferred regulation ends, decided final, overtime
S_GOAL_SEEN, S_GOAL_STOPPED = 0x2C, 0x30            # goal-line runs drawn, and stopped short (revisions 1-3: at the 1)
# revision 2: the recovering defender, a pending block return, blocks drawn, safeties, touchdowns, try kickoffs
S_BLOCK_PLAYER, S_BLOCK_PENDING, S_BLOCK_SEEN, S_BLOCK_SAFETIES, S_BLOCK_TDS, S_TRY_KICKOFFS = 0x34, 0x38, 0x3C, 0x40, 0x44, 0x48
S_ONSIDE_KEPT = 0x4C            # onside recoveries whose drive start the setup kept
S_PUNT_TOUCHBACKS, S_RETURN_TOUCHBACKS = 0x50, 0x54   # punts dead behind the goal line, returns held there (F3)
S_TB_RECORD = 0x58              # a held kick or punt return's record, cleaned at the next state step (re-check R1)
# revision 3: this kick's class, its touchback line (0: the 20), the kick rules' lines, a kickoff from their spot, a
# return to map, the kick draws; counters: kickoffs and onside kicks moved, touchbacks to the 35 and the 20, kicks
# spotted at the 40, returns, returns mapped, touchbacks put at the kick rules' line, PATs spotted and adjusted
S_CLASS, S_TB_LINE, S_KO_LINE, S_KR_TB, S_PAT_LINE, S_FROM35, S_MAP, S_KO_SEEN = (
    0x5C, 0x60, 0x64, 0x68, 0x6C, 0x70, 0x74, 0x78)
S_KICKOFFS, S_ONSIDE_KICKS, S_TB35, S_TB20, S_SPOT40, S_RETURNS, S_MAPPED, S_TB_AT_LINE, S_PAT_SPOTTED, S_PAT_FROM = (
    0x7C, 0x80, 0x84, 0x88, 0x8C, 0x90, 0x94, 0x98, 0x9C, 0xA0)
S_REF_LINE, S_TRUE_LINE = 0xA4, 0xA8   # a dynamic return: where retail's kick would have come down; where this one did
S_KR_TD_KEPT, S_KR_TD_STOPPED = 0xAC, 0xB0   # kickoff-return touchdowns that stood / were stopped (KR_TD_KEEP)
S_RZ_SEEN, S_RZ_TD = 0xB4, 0xB8   # revision 4: red-zone completions decided here, and those that scored
S_EXTENDED = 0xBC                   # revision 4: catches outside the 20 given the catch extension
S_TD_SEEN, S_TD_DENIED = 0xC0, 0xC4  # revision 4: third-down conversions drawn (per fixture), and those denied
HOME_TAG, AWAY_TAG = 0x484F4D45, 0x41574159          # "HOME", "AWAY"
GOAL_TAG = 0x474F414C                                # "GOAL"
BLOCK_TAG = 0x424C4B50                               # "BLKP"
GOLDEN = 0x9E3779B1


class SimOutcomesError(ValueError):
    pass


def _require(ok, message):
    if not ok:
        raise SimOutcomesError(message)


def _u32(value: int) -> str:
    return struct.pack("<I", value & 0xFFFFFFFF).hex()


def _f32(value: float) -> bytes:
    return struct.pack("<f", value)


# Modern 2's two-point threshold bytes for margins -16..+16 (units of 10 s of game time left; 255 always, 0 never), as
# this page revision installs them. Frozen here rather than read live from nfl2k5_cpu_money_downs: an installed page is
# recognised by rebuilding its bytes, so a later change to the played game's chart must become a new page revision that
# keeps this one readable ("previous", upgraded in place), never a silent change that turns every built disc foreign.
# tests/mod_editor/test_b81_sim_outcomes.py checks that it still equals the played game's chart.
TWO_POINT_THRESHOLDS = bytes.fromhex("00b40000005a3600870000b43000ff0200b400001eb40000000000003c00000000")


def two_point_thresholds() -> bytes:
    """The simulator's two-point chart (TWO_POINT_THRESHOLDS: the played game's Modern 2 chart, frozen per revision)."""
    _require(len(TWO_POINT_THRESHOLDS) == 33, "the Modern 2 two-point table has 33 margins")
    return TWO_POINT_THRESHOLDS


# ------------------------------------------------------------------------------------------------ the page's code
def _commit_code(a: _Asm, page: int) -> None:
    data, state = page + DATA_OFF, STATE_VA
    a.label("commit")
    a.b("a1" + _u32(SIM_KIND))                      # mov eax, [kind]
    a.b("85c0")                                     # test eax, eax  (0: a scrimmage play)
    a.j8("74", "commit_scrimmage")
    a.b("83f804")                                   # cmp eax, 4  (a try: the goal-line filter only)
    a.j32("0f85", "commit_done")
    a.call(page + _LABELS["fixture"])
    a.b("89e2")                                     # mov edx, esp  ([edx] the call's return, [edx+4] the gain)
    a.call(page + _LABELS["goal_line"])
    a.j32("e9", "commit_done")
    a.label("commit_scrimmage")
    a.b("a1" + _u32(SIM_OFFENSE))                   # mov eax, [offense]
    a.b("31d2")                                     # xor edx, edx  (side 0, home)
    a.b("3d" + _u32(HOME_SIDE))
    a.j8("74", "commit_side")
    a.b("42")                                       # inc edx  (side 1, away)
    a.b("3d" + _u32(AWAY_SIDE))
    a.j32("0f85", "commit_done")
    a.label("commit_side")
    a.b("52")                                       # push edx
    a.call(page + _LABELS["fixture"])
    a.b("5a")                                       # pop edx  (the side)
    # The factor, on a positive gain the commit would credit short of the goal line, kept short of it.
    a.b("d9442404")                                 # fld dword [esp+4]  (the gain)
    a.b("d9ee")                                     # fldz
    a.b("dff1")                                     # fcomip st, st(1)   0 vs gain
    a.j8("73", "commit_unscaled")                   # jae: gain <= 0 (or NaN) -> unchanged
    a.b("d9c0")                                     # fld st(0)
    a.call(page + _LABELS["reach"])                 # eax = 1: credited as reaching the goal line
    a.b("85c0")
    a.j8("75", "commit_unscaled")                   # a touchdown already: the factor leaves it alone
    a.b("d80c95" + _u32(state + S_FACTORS))         # fmul dword [factors + edx*4]
    a.b("d9c0")                                     # fld st(0)
    a.call(page + _LABELS["reach"])
    a.b("85c0")
    a.j8("74", "commit_store")                      # still short of the line
    # Revision 4: across the line -> the unscaled gain stands (revisions 1-3: line - 1, the last yard)
    a.j8("eb", "commit_unscaled")
    a.label("commit_store")
    a.b("d95c2404")                                 # fstp dword [esp+4]
    a.b("ff05" + _u32(state + S_SCALED))            # inc dword [scaled]
    a.j8("eb", "commit_filter")
    a.label("commit_unscaled")
    a.b("ddd8")                                     # fstp st(0)
    a.label("commit_filter")
    a.b("89e2")                                     # mov edx, esp  ([edx] the call's return, [edx+4] the gain)
    a.call(page + _LABELS["third_down"])            # revision 4 (keeps edx; never a gain reaching the goal line)
    a.call(page + _LABELS["goal_line"])
    a.label("commit_done")
    a.b(COMMIT_RETAIL.hex())                        # the replayed mov ecx, [0xA97210]
    a.jmp_abs(COMMIT_RESUME)

    # fixture(): keep this fixture's two factors current. Clobbers eax, ecx, edx.
    a.label("fixture")
    a.b("a1" + _u32(SEASON))
    a.b("69c0" + _u32(GOLDEN))                      # imul eax, eax, golden
    a.b("3305" + _u32(WEEK))
    a.call(page + _LABELS["mix32"])
    a.b("3305" + _u32(HOME_SIDE))                   # xor eax, [home team object]
    a.call(page + _LABELS["mix32"])
    a.b("3305" + _u32(AWAY_SIDE))
    a.call(page + _LABELS["mix32"])
    a.b("3b05" + _u32(state + S_KEY))
    a.j8("75", "fx_new")
    a.b("c3")
    a.label("fx_new")
    a.b("a3" + _u32(state + S_KEY))
    # revision 2 (review I3): the private draws' counters start again with each fixture, so each game's goal-line
    # runs and blocks are a function of that game alone (revision 1 counted on across a whole run)
    a.b("c705" + _u32(state + S_GOAL_SEEN) + _u32(0))
    a.b("c705" + _u32(state + S_BLOCK_SEEN) + _u32(0))
    a.b("c705" + _u32(state + S_TB_RECORD) + _u32(0))   # re-check 2: no held record carries into a new game
    a.b("c705" + _u32(state + S_KO_SEEN) + _u32(0))     # revision 3: the kick draws, per fixture too
    a.b("c705" + _u32(state + S_TD_SEEN) + _u32(0))     # revision 4: the third-down draws, per fixture too
    a.b("3305" + _u32(MATCH_WORDS[0]))              # read, never draw
    a.call(page + _LABELS["mix32"])
    a.b("3305" + _u32(MATCH_WORDS[1]))
    a.call(page + _LABELS["mix32"])
    a.b("a3" + _u32(state + S_SEED))
    a.b("ff05" + _u32(state + S_FIXTURES))
    a.b("35" + _u32(HOME_TAG))
    a.call(page + _LABELS["mix32"])
    a.call(page + _LABELS["form"])
    a.b("d80d" + _u32(data + D_HOME_UP))
    a.call(page + _LABELS["clamp"])
    a.b("d91d" + _u32(state + S_FACTORS))
    a.b("a1" + _u32(state + S_SEED))
    a.b("35" + _u32(AWAY_TAG))
    a.call(page + _LABELS["mix32"])
    a.call(page + _LABELS["form"])
    a.b("d80d" + _u32(data + D_HOME_DOWN))
    a.call(page + _LABELS["clamp"])
    a.b("d91d" + _u32(state + S_FACTORS + 4))
    a.b("c3")

    # form(eax = hash): st0 = 1 + sigma x z, z = (sum of the hash's four bytes - 510) / 147.80
    a.label("form")
    a.b("0fb6d0")                                   # movzx edx, al
    a.b("0fb6cc")                                   # movzx ecx, ah
    a.b("01ca")                                     # add edx, ecx
    a.b("c1e810")                                   # shr eax, 16
    a.b("0fb6c8")                                   # movzx ecx, al
    a.b("01ca")
    a.b("0fb6cc")                                   # movzx ecx, ah
    a.b("01ca")
    a.b("52")                                       # push edx
    a.b("db0424")                                   # fild dword [esp]
    a.b("5a")                                       # pop edx
    a.b("d825" + _u32(data + D_MEAN))               # fsub dword [510.0]
    a.b("d80d" + _u32(data + D_FORM_UNIT))          # fmul dword [sigma / 147.80]
    a.b("d9e8")                                     # fld1
    a.b("dec1")                                     # faddp
    a.b("c3")

    # clamp(st0) to [low, high]
    a.label("clamp")
    a.b("d905" + _u32(data + D_LOW))                # fld low ; low, x
    a.b("dff1")                                     # fcomip: low vs x
    a.j8("72", "clamp_high")                        # jb: low < x
    a.b("ddd8")                                     # fstp st(0)
    a.b("d905" + _u32(data + D_LOW))
    a.label("clamp_high")
    a.b("d905" + _u32(data + D_HIGH))               # fld high ; high, x
    a.b("dff1")                                     # fcomip: high vs x
    a.j8("73", "clamp_ret")                         # jae: high >= x
    a.b("ddd8")
    a.b("d905" + _u32(data + D_HIGH))
    a.label("clamp_ret")
    a.b("c3")

    # draw(eax = a private stream's tag, edx -> its counter): eax = mix32(seed ^ tag + counter x golden), the counter + 1.
    # Revision 4: the goal-line, blocked-punt, kick and third-down streams share it (the values of revisions 1-3's inline
    # copies, byte for byte); clobbers eax, edx (keeps ecx). Falls through into mix32.
    a.label("draw")
    a.b("3305" + _u32(state + S_SEED))              # xor eax, [fixture seed]
    a.b("ff32")                                     # push dword [edx]
    a.b("ff02")                                     # inc dword [edx]
    a.b("5a")                                       # pop edx  (the counter before the draw)
    a.b("69d2" + _u32(GOLDEN))                      # imul edx, edx, golden
    a.b("01d0")                                     # add eax, edx
    # mix32: MurmurHash3's 32-bit finalizer (the same as tools/qb_sim_injuries/positions.S); clobbers eax, edx
    a.label("mix32")
    a.b("89c2" "c1ea10" "31d0")                     # mov edx,eax ; shr edx,16 ; xor eax,edx
    a.b("69c0" + _u32(0x85EBCA6B))
    a.b("89c2" "c1ea0d" "31d0")
    a.b("69c0" + _u32(0xC2B2AE35))
    a.b("89c2" "c1ea10" "31d0")
    a.b("c3")

    # Revision 4: a stopped goal-line run's gain thresholds (``miss_thresholds``; the goal-line block has no room)
    a.label("gl_miss")
    a.b(miss_thresholds().hex())


def _try_code(a: _Asm, page: int) -> None:
    data, state = page + DATA_OFF, STATE_VA
    a.label("try")
    a.b("51")                                       # push ecx  (scratch at [esp])
    a.b("a1" + _u32(SIM_OFFENSE))
    a.call(FN_TEAM_SCORE)
    a.b("d91c24")                                   # fstp dword [esp]
    a.b("a1" + _u32(SIM_DEFENSE))
    a.call(FN_TEAM_SCORE)
    a.b("d82c24")                                   # fsubr dword [esp]   offense - defense
    a.b("51" "d91c24")                              # push ecx ; fstp dword [esp]
    a.call(FN_FLOAT_TO_INT)                         # eax = margin (callee pops)
    a.b("8b0d" + _u32(SIM_PERIOD_INDEX))
    a.b("83f904")                                   # cmp ecx, 4
    a.j8("7d", "try_ot")
    a.b("83c010")                                   # add eax, 16
    a.b("83f820")                                   # cmp eax, 32
    a.j8("77", "try_kick")
    a.b("0fb690" + _u32(data + D_THRESHOLDS))       # movzx edx, byte [thresholds + eax]
    a.b("85d2")
    a.j8("74", "try_kick")
    a.b("81faff000000")                             # cmp edx, 255
    a.j8("74", "try_go")
    a.b("b803000000")                               # mov eax, 3
    a.b("29c8")                                     # sub eax, ecx
    a.b("890424")                                   # mov [esp], eax
    a.b("db0424")                                   # fild dword [esp]
    a.b("d805" + _u32(SIM_CLOCK_FRACTION))          # fadd dword [clock fraction]
    a.b("d80d" + _u32(data + D_C90))                # fmul dword [90.0]  -> game time left in 10 s units
    a.b("891424")                                   # mov [esp], edx
    a.b("db0424")                                   # fild dword [esp] ; threshold, time
    a.b("dff1")                                     # fcomip: threshold vs time
    a.b("ddd8")                                     # fstp st(0) (flags kept)
    a.j8("72", "try_kick")                          # jb: threshold < time -> too early
    a.label("try_go")
    a.b("b801000000" "59" "c3")
    a.label("try_kick")
    # revision 3: with the kick rules' spots the PAT is kicked from their PAT line (the 15); a two-point try stays at
    # the 2, where the setup (0x10786A) put the ball
    a.call(page + _LABELS["kick_spots"])
    a.b("85c0")
    a.j8("74", "try_kick_ret")
    a.call(page + _LABELS["kr_lines"])
    a.b("a1" + _u32(state + S_PAT_LINE))
    a.b("a3" + _u32(SIM_LINE_TO_GOAL))
    a.b("ff05" + _u32(state + S_PAT_SPOTTED))
    a.label("try_kick_ret")
    a.b("31c0" "59" "c3")
    a.label("try_ot")
    a.b("83f8fe")                                   # cmp eax, -2
    a.j8("74", "try_go")
    a.b("83f8ff")                                   # cmp eax, -1
    a.j8("74", "try_go")
    a.j8("eb", "try_kick")


def _ties_code(a: _Asm, page: int) -> None:
    a.label("ties")
    a.b("c605" + _u32(STATE_VA + S_PENDING) + "00")   # a new game: no regulation end pending (R8)
    a.b("837d1000")                                 # cmp dword [ebp+0x10], 0  (the caller's own allowance)
    a.j8("75", "ties_roll")
    a.b("833d" + _u32(MODE) + "02")                 # franchise
    a.j8("75", "ties_skip")
    a.b("833d" + _u32(STAGE) + "08")                # regular season
    a.j8("74", "ties_roll")
    a.label("ties_skip")
    a.b("83c404")                                   # add esp, 4 (drop the return address)
    a.jmp_abs(TIES_SKIP)
    a.label("ties_roll")
    a.b("c3")                                       # back to 0x10B2EE, the roll


def _regulation_code(a: _Asm, page: int) -> None:
    state = STATE_VA
    # Called at 0x106400 in place of `cmp eax, 4 ; jle 0x106423` (eax = the period index just stored). [esp+0x14] is
    # 0x1061F0's return address (it pushed ecx, ebx, esi, edi).
    a.label("regulation")
    a.b("83f804")                                   # cmp eax, 4
    a.j8("7f", "reg_overtime_end")                  # jg: the end of an overtime period -> retail 0x106405
    a.b("817c2414" + _u32(COMMIT_CLOCK_RETURN))     # cmp dword [esp+0x14], 0x106A14  (mid-play, from the commit)
    a.j8("74", "reg_mid_play")
    a.b("83c404")                                   # add esp, 4
    a.jmp_abs(REG_PREPLAY)                          # before a play the scores are final: retail decides
    a.label("reg_mid_play")
    a.b("c705" + _u32(SIM_PERIOD_INDEX) + "03000000")   # the rest of this play is the fourth quarter's
    a.b("c605" + _u32(state + S_PENDING) + "01")    # decided before the next handler, on the scores after the play
    a.b("ff05" + _u32(state + S_DEFERRED))
    a.b("83c404")                                   # add esp, 4
    a.jmp_abs(REG_GAME_OVER)                        # tentative: retail's game over (state 0x12) and its tail
    a.label("reg_overtime_end")
    a.b("c3")                                       # back to 0x106405 (retail)

    # Called at 0x10B251 in place of `call 0x105020`, before every state handler.
    a.label("step")
    # revision 2 (re-check R1): a kick or punt return held in the end zone and ruled a touchback (end_zone) leaves its
    # record with the returner (+0xD) and the return bits (+0xC bits 22-29) the return case wrote after the commit;
    # the touchback has no returner, as the native touchback paths leave it
    a.b("a1" + _u32(state + S_TB_RECORD))           # mov eax, [held record]
    a.b("85c0")                                     # test eax, eax
    a.j8("74", "step_clean")
    a.b("c6400d00")                                 # mov byte [eax+0xD], 0
    a.b("81600cffff3fc0")                           # and dword [eax+0xC], 0xC03FFFFF
    a.b("c705" + _u32(state + S_TB_RECORD) + _u32(0))
    a.label("step_clean")
    a.b("803d" + _u32(state + S_PENDING) + "00")    # cmp byte [pending], 0
    a.j8("75", "step_decide")
    a.jmp_abs(FN_DISPATCH)
    a.label("step_decide")
    a.b("c605" + _u32(state + S_PENDING) + "00")
    a.b("b8" + _u32(HOME_SIDE))
    a.call(FN_TEAM_SCORE)
    a.b("b8" + _u32(AWAY_SIDE))
    a.call(FN_TEAM_SCORE)                           # st0 away, st1 home
    a.b("dfe9")                                     # fucomip st, st(1)
    a.b("ddd8")                                     # fstp st(0)
    a.j8("7a", "step_final")                        # unordered: treat as decided
    a.j8("75", "step_final")
    a.b("c705" + _u32(SIM_PERIOD_INDEX) + "04000000")   # level after the play: overtime
    a.b("c705" + _u32(SIM_STATE) + "01000000")          # its kickoff, as retail 0x106450
    a.b("ff05" + _u32(state + S_OVERTIME))
    a.jmp_abs(FN_DISPATCH)
    a.label("step_final")
    a.b("c705" + _u32(SIM_PERIOD_INDEX) + "04000000")   # retail's end-of-regulation index (0x1063D5), kept by 0x106427
    a.b("c705" + _u32(SIM_STATE) + "12000000")      # the game is over (whatever the play's handler wrote)
    a.b("ff05" + _u32(state + S_FINAL))
    a.jmp_abs(FN_DISPATCH)


def _rz_code(a: _Asm, page: int) -> None:
    """Revision 4: rz_model (entered by a jump from nfl2k5_sim_scoring's gate, so [esp] = the return into the completion
    block 0x109446 and [esp+0x14] = the completion's gain). eax = 1 when the completion was snapped inside the 20 and its
    gain is now set (a touchdown: line + 20, which the commit credits as the distance to goal; otherwise u x (line - 0.5),
    which the commit's rounding credits short of the line); eax = 0 otherwise (nothing changed). Draws from the match
    generator, as the breakaway roll it replaces inside the 20 did."""
    data, state = page + DATA_OFF, STATE_VA
    a.label("rz_model")
    a.b("a1" + _u32(SIM_LINE_TO_GOAL))              # mov eax, [line to goal]  (positive float bits order as numbers)
    a.b("3d" + _f32(RZ_LINE).hex())                 # cmp eax, 20.0
    a.j8("77", "rz_none")                           # ja: outside the red zone
    a.b("31d2")                                     # xor edx, edx  (the distance band)
    for bound in RZ_BOUNDS:
        a.b("3d" + _f32(bound).hex())               # cmp eax, bound
        a.j8("76", "rz_band")
        a.b("42")                                   # inc edx
    a.label("rz_band")
    a.b("ff05" + _u32(state + S_RZ_SEEN))
    a.b("ff3495" + _u32(page + _LABELS["rz_td"]))   # push dword [touchdown rate + edx*4]
    a.call(FN_CHANCE)                               # stdcall: eax = (draw < rate), the argument popped
    a.b("d905" + _u32(SIM_LINE_TO_GOAL))            # fld dword [line to goal]
    a.b("85c0")                                     # test eax, eax
    a.j8("74", "rz_short")
    a.b("ff05" + _u32(state + S_RZ_TD))
    a.b("d805" + _u32(TWENTY))                      # fadd 20.0  (line + 20: a touchdown whatever scales follow)
    a.j8("eb", "rz_store")
    a.label("rz_short")
    a.b("d825" + _u32(data + D_HALF))               # fsub 0.5   (line - 0.5)
    a.b("b9" + _u32(MATCH_RNG))                     # mov ecx, the match generator
    a.call(FN_UNIFORM)                              # thiscall: st0 = u in [0, 1)
    a.b("dec9")                                     # fmulp: u x (line - 0.5)
    a.label("rz_store")
    a.b("d95c2414")                                 # fstp dword [esp+0x14]  (the completion's gain)
    a.b("31c040")                                   # eax = 1
    a.b("c3")
    a.label("rz_none")
    a.b("31c0")
    a.b("c3")
    a.label("rz_td")
    for rate in RZ_TD_PER_COMPLETION:
        a.b(_f32(rate).hex())
    # catch_extend (called by nfl2k5_sim_scoring's catch gate; [esp+0x1C] = the kept catch's gain, short of the line)
    a.label("catch_extend")
    a.b("b9" + _u32(MATCH_RNG))                     # mov ecx, the match generator
    a.call(FN_UNIFORM)                              # st0 = u
    a.b("d905" + _u32(page + _LABELS["ext_k"]))     # fld dword [chance]
    a.b("dff1")                                     # fcomip: chance vs u
    a.j8("76", "ext_none")                          # jbe: chance <= u, no extension
    a.b("d80d" + _u32(page + _LABELS["ext_k"] + 4)) # fmul dword [span / chance]
    a.b("d805" + _u32(page + _LABELS["ext_k"] + 8)) # fadd dword [minimum]          st0 = E
    a.b("d844241c")                                 # fadd dword [esp+0x1C]         gain + E
    a.b("d905" + _u32(SIM_LINE_TO_GOAL))            # fld dword [line to goal]
    a.b("dff1")                                     # fcomip: line vs gain + E
    a.j8("76", "ext_none")                          # jbe: it would reach the line, no extension
    a.b("d95c241c")                                 # fstp dword [esp+0x1C]
    a.b("ff05" + _u32(state + S_EXTENDED))
    a.b("c3")
    a.label("ext_none")
    a.b("ddd8")                                     # fstp st(0)
    a.b("c3")
    a.label("ext_k")
    a.b(extension_bytes(EXT_CHANCE).hex())


def _goal_line_code(a: _Asm, page: int) -> None:
    data, state = page + DATA_OFF, STATE_VA
    # goal_line(edx -> [the gain call's return, the gain]): eax = 1 when it stopped a touchdown at the 1, else 0.
    # Keeps edx; clobbers ecx; the x87 stack is left as found.
    a.label("goal_line")
    a.b("52")                                       # push edx  (the frame)
    a.b("31c0")                                     # xor eax, eax
    a.b("813a" + _u32(GOAL_LINE_RUN_RETURNS[0]))   # cmp dword [edx], 0x107D12  (the run handler's call)
    a.j32("0f85", "gl_ret")
    a.b("d94204")                                   # fld dword [edx+4]  (the gain)
    a.b("d9ee")                                     # fldz
    a.b("dff1")                                     # fcomip: 0 vs gain
    a.j8("73", "gl_pop")                            # jae: no gain (or NaN) -> unchanged
    a.call(page + _LABELS["reach"])                 # pops the gain; eax = 1: credited as reaching the goal line
    a.b("85c0")
    a.j32("0f84", "gl_ret")                         # short of the line -> unchanged (eax 0)
    a.b("d905" + _u32(SIM_LINE_TO_GOAL))            # fld dword [line to goal]
    a.b("31c9")                                     # xor ecx, ecx
    a.label("gl_bucket")
    a.b("d9048d" + _u32(data + D_GOAL_BOUNDS))      # fld dword [bounds + ecx*4]
    a.b("dff1")                                     # fcomip: bound vs line
    a.j8("73", "gl_found")                          # jae: line <= bound
    a.b("41")                                       # inc ecx
    a.b("83f904")                                   # cmp ecx, 4
    a.j8("72", "gl_bucket")
    a.j8("eb", "gl_pop")                            # beyond the 5: unchanged
    a.label("gl_found")
    a.b("b8" + _u32(GOAL_TAG))                      # mov eax, the stream's tag
    a.b("ba" + _u32(state + S_GOAL_SEEN))           # mov edx, its counter
    a.call(page + _LABELS["draw"])                  # (revision 4: the shared draw; keeps ecx)
    a.b("89c2")                                     # mov edx, eax  (revision 4: the low byte picks a stopped run's gain)
    a.b("c1e810")                                   # shr eax, 16  (revision 4: the keep draw is the high 16 bits)
    a.b("3b048d" + _u32(data + D_GOAL_KEEP))        # cmp eax, [keep + ecx*4]
    a.j8("73", "gl_stopped")                        # jae: stopped (revision 4: the stopped path follows the exits)
    a.label("gl_keep")                              # the touchdown stands
    a.b("31c0")
    a.label("gl_pop")
    a.b("ddd8")                                     # fstp st(0)  (the line)
    a.label("gl_ret")
    a.b("5a")
    a.b("c3")
    # Revision 4: the stopped run gains g from the NFL's non-scoring runs at this distance (never a jump to the 1).
    a.label("gl_stopped")
    a.b("ddd8")                                     # fstp st(0)  (the line)
    a.b("31c0")                                     # xor eax, eax
    a.label("gl_pick")
    a.b("3a94c8" + _u32(page + _LABELS["gl_miss"])) # cmp dl, [eax + ecx*8 + thresholds]  (row = the distance)
    a.j8("76", "gl_picked")                         # jbe: this gain (the row's last threshold is 255)
    a.b("40")                                       # inc eax
    a.j8("eb", "gl_pick")
    a.label("gl_picked")
    a.b("83c0" + f"{GOAL_LINE_MISS_FIRST & 0xFF:02x}")   # add eax, -3: the gain in whole yards
    a.b("50")                                       # push eax
    a.b("db0424")                                   # fild dword [esp]
    a.b("58")                                       # pop eax
    a.label("gl_short")                             # a whole gain g is credited as g: a yard less until g < line
    a.b("d905" + _u32(SIM_LINE_TO_GOAL))            # fld dword [line to goal]
    a.b("dff1")                                     # fcomip: line vs g (pops the line)
    a.j8("77", "gl_store")                          # ja: line > g, short of the goal line
    a.b("d9e8")                                     # fld1
    a.b("dee9")                                     # fsubp: g - 1
    a.j8("eb", "gl_short")
    a.label("gl_store")
    a.b("8b1424")                                   # mov edx, [esp]  (the frame)
    a.b("d95a04")                                   # fstp dword [edx+4]
    a.b("ff05" + _u32(state + S_GOAL_STOPPED))
    a.b("31c040")                                   # xor eax, eax ; inc eax  (eax = 1; revision 4: shorter, for room)
    a.b("5a")                                       # pop edx
    a.b("c3")

    # reach(st0 = a gain >= 0, popped): eax = 1 when the commit would credit it as reaching the goal line: the commit
    # adds 0.5 (0x1064AE..0x1064E1), truncates (0x100F00) and then compares with [line to goal]. Keeps ecx and edx.
    a.label("reach")
    a.b("d805" + _u32(data + D_HALF))               # fadd dword [0.5]
    a.b("50")                                       # push eax  (room for the argument)
    a.b("d91c24")                                   # fstp dword [esp]
    a.call(FN_FLOAT_TO_INT)                         # stdcall: eax = trunc(gain + 0.5), the argument popped
    a.b("a3" + _u32(state + S_TMP))                 # mov [tmp], eax
    a.b("db05" + _u32(state + S_TMP))               # fild dword [tmp]
    a.b("d905" + _u32(SIM_LINE_TO_GOAL))            # fld dword [line to goal]
    a.b("dff1")                                     # fcomip: line vs the credited gain
    a.b("ddd8")                                     # fstp st(0)  (flags kept)
    a.b("0f96c0")                                   # setbe al: line <= credited gain (or unordered)
    a.b("0fb6c0")                                   # movzx eax, al
    a.b("c3")


def _third_down_code(a: _Asm, page: int) -> None:
    """Revision 4: third_down(edx -> [the gain call's return, the gain]), called by the commit before goal_line. A third
    down's run or completion that the commit would credit as reaching the line to gain, short of the goal line, keeps its
    gain with chance THIRD_DOWN_KEEP[band]; otherwise it gains g from that band's failed third downs (THIRD_DOWN_MISS),
    a yard less until g is short of the line to gain. Keeps edx; clobbers eax and ecx; the x87 stack is left as found."""
    state = STATE_VA
    a.label("third_down")
    a.b("833d" + _u32(SIM_DOWN) + "02")             # cmp dword [down], 2  (0-based: the third)
    a.j8("74", "td_third")
    a.label("td_ret")
    a.b("c3")
    a.label("td_third")
    a.b("813a" + _u32(RETURN_COMMIT_RETURN))        # cmp dword [edx], the return handler's call
    a.j8("74", "td_ret")
    a.b("d94204")                                   # fld dword [edx+4]  (the gain)
    a.call(page + _LABELS["reach"])                 # pops it; eax = 1: credited as reaching the goal line; [tmp] = credit
    a.b("85c0")
    a.j8("75", "td_ret")                            # a touchdown: untouched
    a.b("d905" + _u32(SIM_TO_GO))                   # fld dword [to go]
    a.b("db05" + _u32(state + S_TMP))               # fild dword [tmp]  (the credited gain; a loss credits below 1)
    a.b("dff1")                                     # fcomip: credited vs to go (pops it)
    a.j8("72", "td_pop")                            # jb: short of the line to gain: untouched
    a.b("a1" + _u32(SIM_TO_GO))                     # mov eax, [to go]  (positive float bits order as numbers)
    a.b("31c9")                                     # xor ecx, ecx  (the band)
    a.label("td_band")
    a.b("3b048d" + _u32(page + _LABELS["td_bounds"]))   # cmp eax, [bounds + ecx*4]
    a.j8("76", "td_found")                          # jbe: to go <= bound
    a.b("41")                                       # inc ecx
    a.b("83f904")                                   # cmp ecx, 4
    a.j8("72", "td_band")
    a.label("td_found")
    a.b("52")                                       # push edx  (the frame)
    a.b("b8" + _u32(TD_TAG))                        # mov eax, the stream's tag
    a.b("ba" + _u32(state + S_TD_SEEN))             # mov edx, its counter
    a.call(page + _LABELS["draw"])                  # keeps ecx
    a.b("89c2")                                     # mov edx, eax  (the low byte picks a denied play's gain)
    a.b("c1e810")                                   # shr eax, 16  (the keep draw is the high 16 bits)
    a.b("663b044d" + _u32(page + _LABELS["td_keep"]))   # cmp ax, [keep + ecx*2]
    a.j8("76", "td_kept")                           # jbe: the conversion stands
    a.b("31c0")                                     # xor eax, eax  (the column)
    a.label("td_pick")
    a.b("3a94c8" + _u32(page + _LABELS["td_miss"]))     # cmp dl, [eax + ecx*8 + thresholds]  (row = the band)
    a.j8("76", "td_picked")                         # jbe: this column (each row's last threshold is 255)
    a.b("40")                                       # inc eax
    a.j8("eb", "td_pick")
    a.label("td_picked")
    a.b("0fb6144d" + _u32(page + _LABELS["td_grid"] + 1))   # movzx edx, byte [grid + ecx*2 + 1]  (the band's step)
    a.b("0fafc2")                                   # imul eax, edx
    a.b("0fbe144d" + _u32(page + _LABELS["td_grid"]))       # movsx edx, byte [grid + ecx*2]  (its first gain)
    a.b("01d0")                                     # add eax, edx: g, whole yards
    a.b("50")                                       # push eax
    a.b("db0424")                                   # fild dword [esp]  ; g, to go
    a.b("58")                                       # pop eax
    a.label("td_short")                             # a whole gain g is credited as g: a yard less until g < to go
    a.b("dbf1")                                     # fcomi st, st(1)  (g vs to go)
    a.j8("72", "td_store")                          # jb: g < to go
    a.b("d9e8")                                     # fld1
    a.b("dee9")                                     # fsubp: g - 1
    a.j8("eb", "td_short")
    a.label("td_store")
    a.b("8b1424")                                   # mov edx, [esp]  (the frame)
    a.b("d95a04")                                   # fstp dword [edx+4]  (the gain)
    a.b("ff05" + _u32(state + S_TD_DENIED))
    a.label("td_kept")
    a.b("5a")                                       # pop edx
    a.label("td_pop")
    a.b("ddd8")                                     # fstp st(0)  (to go)
    a.b("c3")
    a.label("td_bounds")
    a.b(struct.pack("<4f", *THIRD_DOWN_BOUNDS).hex())
    a.label("td_keep")
    a.b(struct.pack("<5H", *third_down_keep_units()).hex())
    a.label("td_miss")
    a.b(third_down_thresholds().hex())
    a.label("td_grid")
    a.b(third_down_grid().hex())


def _kick_code(a: _Asm, page: int) -> None:
    state = STATE_VA
    # try_kickoff: called in place of the try paths' `call 0x105800`. The PAT path's setup first (0x109E3E..0x109E56:
    # [0xA971C8] is already 0 on these paths), then 0x105800 itself (tail jump: it returns to the try path).
    a.label("try_kickoff")
    # the count: once per kickoff (review I2: after a failed pass try both 0x109011 and 0x109788 run; the second finds
    # the ball already at the kickoff spot)
    a.b("813d" + _u32(SIM_LINE_TO_GOAL) + _f32(KICKOFF_LINE).hex())   # cmp dword [line to goal], 70.0
    a.j8("74", "tk_counted")
    a.b("ff05" + _u32(state + S_TRY_KICKOFFS))
    a.label("tk_counted")
    a.b("c705" + _u32(SIM_KICK_CLEAR) + _u32(0))
    a.b("c705" + _u32(SIM_DOWN) + _u32(0))
    a.b("c705" + _u32(SIM_TO_GO) + _u32(0))
    a.b("c705" + _u32(SIM_LINE_TO_GOAL) + _f32(KICKOFF_LINE).hex())
    a.jmp_abs(FN_KICKOFF_CHOICE)


def _block_code(a: _Asm, page: int) -> None:
    data, state = page + DATA_OFF, STATE_VA
    # block_exit: called at 0x10A2C7 in place of `pop ebx ; mov [next state], 3`, the block branch's exit. ebx = the
    # second defender the branch picked (0x1035E0 on the defending side), [esp+4] = the routine's saved ebx. The line to
    # goal is still the punting club's: above 100 the ball is behind its goal line.
    a.label("block_exit")
    a.b("891d" + _u32(state + S_BLOCK_PLAYER))      # mov [player], ebx
    a.b("58")                                       # pop eax  (our return address)
    a.b("5b")                                       # pop ebx  (the retail pop)
    a.b("50")                                       # push eax
    a.b("d905" + _u32(SIM_LINE_TO_GOAL))            # fld dword [line to goal]
    a.b("d81d" + _u32(data + D_C100))               # fcomp dword [100.0]
    a.b("dfe0")                                     # fnstsw ax
    a.b("f6c441")                                   # test ah, 0x41: line <= 100 (or unordered)
    a.j32("0f85", "bk_retail")
    a.b("b8" + _u32(BLOCK_TAG))                     # mov eax, the stream's tag
    a.b("ba" + _u32(state + S_BLOCK_SEEN))          # mov edx, [blocks drawn]'s address
    a.call(page + _LABELS["draw"])                  # (revision 4: the shared draw, the same value)
    a.b("25ffff0000")                               # and eax, 0xFFFF
    a.b("3b05" + _u32(data + D_BLOCK_TD))           # cmp eax, [touchdown threshold]
    a.j32("0f82", "bk_td")                          # jb: the blocking club recovers in the end zone
    # The safety: the writes of the commit's own safety block (0x106852..0x1068CD; calling the commit would also run
    # its scramble and pressure branches on this state): the play's record flagged as scoring, the drive's summary word
    # (log + 0x3C74 + 4 x (drive mod 128)) marked as a safety, 2 points to the defending club in this period's column,
    # and the punting club's free kick from its 20 (line 80, down and to-go 0, next state 7, the kickoff). The flagged
    # record is the punt's (records - 2, type 7; the block's own record, type 0xC, is the last): the postgame defensive
    # walker (0x1EC043..0x1EC0C1) credits a touchdown to the player of a flagged block record whatever the drive's
    # result (review F1), while the punt walkers credit one only on a touchdown drive.
    a.b("56")                                       # push esi
    a.b("57")                                       # push edi
    a.b("8b0d" + _u32(SIM_RECORD))                  # mov ecx, [play log]
    a.b("8b4104")                                   # mov eax, [ecx+4]  (records)
    a.b("83e802")                                   # sub eax, 2  (the punt's record)
    a.b("99")                                       # cdq
    a.b("be00030000")                               # mov esi, 0x300
    a.b("f7fe")                                     # idiv esi
    a.b("8d0492")                                   # lea eax, [edx+edx*4]
    a.b("8d748174")                                 # lea esi, [ecx+eax*4+0x74]
    a.b("8b11")                                     # mov edx, [ecx]  (plays)
    a.b("83e27f")                                   # and edx, 0x7F
    a.b("8dbc91743c0000")                           # lea edi, [ecx+edx*4+0x3C74]
    a.b("8b06")                                     # mov eax, [esi]
    a.b("240f")                                     # and al, 0x0F
    a.b("3c07")                                     # cmp al, 7  (a punt record)
    a.j8("75", "bk_flagged")
    a.b("810e00000010")                             # or dword [esi], 0x10000000
    a.label("bk_flagged")
    a.b("8b17")                                     # mov edx, [edi]
    a.b("81e2ffffbffe")                             # and edx, 0xFEBFFFFF
    a.b("81ca0000801e")                             # or edx, 0x1E800000
    a.b("8917")                                     # mov [edi], edx
    a.b("a1" + _u32(SIM_DEFENSE))                   # mov eax, [defending side]
    a.b("8b8814030000")                             # mov ecx, [eax+0x314]  (its score columns)
    a.b("8b15" + _u32(SIM_PERIOD_INDEX))            # mov edx, [period]
    a.b("8384915402000002")                         # add dword [ecx+edx*4+0x254], 2
    a.b("5f")                                       # pop edi
    a.b("5e")                                       # pop esi
    a.b("c705" + _u32(SIM_DOWN) + _u32(0))
    a.b("c705" + _u32(SIM_TO_GO) + _u32(0))
    a.b("c705" + _u32(SIM_LINE_TO_GOAL) + _f32(80.0).hex())
    a.b("c705" + _u32(SIM_STATE) + _u32(7))
    a.b("c705" + _u32(SIM_KIND) + _u32(1))
    a.b("ff05" + _u32(state + S_BLOCK_SAFETIES))
    a.b("c3")
    # The touchdown: the blocking club takes the ball (0x1048D0: the line flipped, <= 0) and the return state (14) runs
    # with the recovering defender as the returner from the goal line (line 0: the return yards are 0, review F4; the
    # block_gain stub keeps the gain at 0 or more, so the commit scores it). The postgame walkers credit him through the
    # block record (type 0xC: his blocked-punt touchdown and its 6 points). The return handler also books a punt return
    # and a punt-return touchdown on the club's team line (+0x83 at 0x10A7F5, +0x1AC and +0x85 at 0x10AB83/0x10AB95,
    # byte counters): they are taken back here first, so the team line has no punt return that never happened (review
    # F2). Its tackler slot gets the punting club's first player (the regular path draws one; no draw here).
    a.label("bk_td")
    a.call(FN_POSSESSION)
    a.b("c705" + _u32(SIM_LINE_TO_GOAL) + _u32(0))  # the goal line
    a.b("a1" + _u32(SIM_OFFENSE))                   # mov eax, [offense]  (the blocking club, after the flip)
    a.b("8b8014030000")                             # mov eax, [eax+0x314]  (its team line)
    a.b("fe8883000000")                             # dec byte [eax+0x83]
    a.b("fe88ac010000")                             # dec byte [eax+0x1AC]
    a.b("fe8885000000")                             # dec byte [eax+0x85]
    a.b("a1" + _u32(state + S_BLOCK_PLAYER))
    a.b("a3" + _u32(SIM_RETURNER))                  # mov [returner], eax
    a.b("a1" + _u32(SIM_DEFENSE))                   # mov eax, [defending side]
    a.b("8b4008")                                   # mov eax, [eax+8]  (its first listed player)
    a.b("a3" + _u32(SIM_TACKLER))
    a.b("c705" + _u32(SIM_PUNT_DISTANCE) + _u32(0))
    a.b("c705" + _u32(SIM_STATE) + _u32(PUNT_RETURN_STATE))
    a.b("c705" + _u32(state + S_BLOCK_PENDING) + _u32(1))
    a.b("ff05" + _u32(state + S_BLOCK_TDS))
    a.b("c3")
    a.label("bk_retail")
    a.b("c705" + _u32(SIM_STATE) + _u32(3))         # retail: mov dword [next state], 3
    a.b("c3")


def _block_gain_code(a: _Asm, page: int) -> None:
    state = STATE_VA
    # block_gain: called at 0x10A674 in place of `mov [next state], 2` in the return handler, with st0 = the return's
    # gain (0x10A670) and the caller's [esp+0x10] the same gain (the commit's argument at 0x10A6A7). For a block return
    # (pending) the gain becomes 0: the ball is recovered on the goal line (line 0), so the commit scores it and credits
    # no return yards (the block record's return bits, the team line's +0x28: review F4).
    a.label("block_gain")
    a.b("c705" + _u32(SIM_STATE) + _u32(2))         # retail: mov dword [next state], 2
    a.b("833d" + _u32(state + S_BLOCK_PENDING) + "00")   # cmp dword [pending], 0
    a.j8("74", "bg_map")
    a.b("c705" + _u32(state + S_BLOCK_PENDING) + _u32(0))
    a.b("ddd8")                                     # fstp st(0)
    a.b("d9ee")                                     # fldz
    a.b("c744241400000000")                         # mov dword [esp+0x14], 0  (the caller's [esp+0x10])
    a.b("c3")
    # revision 3: a dynamic kickoff's return gets the 2025 start (ko_map, which returns to the handler)
    a.label("bg_map")
    a.b("833d" + _u32(state + S_MAP) + "00")
    a.j8("74", "bg_kr")
    a.jmp_abs(page + _LABELS["ko_map"])
    a.label("bg_kr")                                # revision 3: a kickoff return's touchdown (kr_adv, which returns)
    a.jmp_abs(page + _LABELS["kr_adv"])
    a.label("bg_ret")
    a.b("c3")


def _onside_code(a: _Asm, page: int) -> None:
    state = STATE_VA
    # onside_setup: called at 0x1074D4 in place of `call 0x102120` (eax = records - 1, the kick's record; esi = that
    # record, 0x1074A3). It always makes the original call, so the drive table is the original game's byte for byte (the
    # recovering club's drive starts at the kick's record, the kick's own drive is left empty). When the open drive is
    # the one the recovery opened (its first record equals the record count: 0x1073B1), it first retags the kick's
    # record (word0 bits 7-13) with that drive, so the record lies inside the drive it names and the stat walkers stop
    # nowhere (the re-check's option (c)). A kick the receiving club recovers keeps its tag (its drive holds it).
    a.label("onside_setup")
    a.b("8b0d" + _u32(SIM_RECORD))                  # mov ecx, [play log]
    a.b("8b11")                                     # mov edx, [ecx]  (the open drive)
    a.b("83e27f")                                   # and edx, 0x7F
    a.b("52")                                       # push edx
    a.b("8b9491743c0000")                           # mov edx, [ecx+edx*4+0x3C74]  (its summary)
    a.b("c1ea08")                                   # shr edx, 8
    a.b("81e2ff1f0000")                             # and edx, 0x1FFF  (its first record)
    a.b("3b5104")                                   # cmp edx, [ecx+4]  (the records)
    a.b("5a")                                       # pop edx  (flags kept)
    a.j8("75", "os_call")
    a.b("c1e207")                                   # shl edx, 7
    a.b("8b0e")                                     # mov ecx, [esi]
    a.b("81e17fc0ffff")                             # and ecx, 0xFFFFC07F
    a.b("09d1")                                     # or ecx, edx
    a.b("890e")                                     # mov [esi], ecx
    a.b("ff05" + _u32(state + S_ONSIDE_KEPT))
    a.label("os_call")
    a.jmp_abs(FN_DRIVE_START)


def _touchback_code(a: _Asm, page: int) -> None:
    data, state = page + DATA_OFF, STATE_VA
    # fair_catch: jumped to from 0x10778D, the post-play case after a punt choosing a fair catch (the receiving club's
    # first down where the ball lies). Behind the receiving goal line (line to goal above 100: the punt came down in
    # the end zone and the touchback draw at 0x107657 failed) it is a touchback: the retail touchback block itself
    # (the punt's net distance and touchback flag in its record, 0x1032F0: first and 10 at the 20, the new drive).
    a.label("fair_catch")
    a.b("d905" + _u32(SIM_LINE_TO_GOAL))            # fld dword [line to goal]
    a.b("d81d" + _u32(data + D_C100))               # fcomp dword [100.0]
    a.b("dfe0")                                     # fnstsw ax
    a.b("f6c441")                                   # test ah, 0x41: line <= 100 (or unordered)
    a.j8("75", "fc_retail")
    a.b("ff05" + _u32(state + S_PUNT_TOUCHBACKS))
    a.jmp_abs(PUNT_TOUCHBACK)
    a.label("fc_retail")
    a.b("8b0d" + _u32(SIM_LINE_TO_GOAL))            # retail: mov ecx, [line to goal]
    a.jmp_abs(FAIR_CATCH_RESUME)


def _end_zone_code(a: _Asm, page: int) -> None:
    state = STATE_VA
    # end_zone: jumped to from 0x1068D0, the commit's branch for a play that starts and ends behind the offense's goal
    # line (retail: the ball to the 1, line 99, and an early return). ecx = the current state (0x106816). For a return
    # (states 13-16: a kickoff or free kick, a punt, a turnover) the ball is dead in the receiving end zone: a
    # touchback, at the 20 the simulator's touchbacks use (0x1032F0: line 80); the return handler then gives the
    # first and 10 (0x10AD92) and the gain credited is 0. Anything else keeps retail's epilogue, instruction for
    # instruction (the commit's frame: edi, esi, ebx pushed, 8 bytes of locals, the gain argument).
    a.label("end_zone")
    a.b("83f9" + "%02x" % RETURN_STATES[0])         # cmp ecx, 13
    a.j32("0f8c", "ez_retail")
    a.b("83f9" + "%02x" % RETURN_STATES[1])         # cmp ecx, 16
    a.j32("0f8f", "ez_retail")
    a.b("ff05" + _u32(state + S_RETURN_TOUCHBACKS))
    # re-check R1, for a kick (13) or punt (14) return: book no return and mark the touchback as the native touchback
    # paths do (0x10755D for kicks, 0x107657 for punts): the kick or punt record (the current one) gets the touchback
    # flag 0x08000000; the team-line return count the return case adds after the commit (+0x80 kick returns at
    # 0x10A93B, +0x83 punt returns at 0x10A7F5, on [[offense]+0x314]) is taken back first; a punt's record gets its net
    # distance to the receiving 20 (+4: distance + 80 - the line it came down at, [esp+0x10], as 0x107657 computes); the
    # returner and the return bits the return case writes are cleared at the next state step (S_TB_RECORD)
    a.b("83f90e")                                   # cmp ecx, 14
    a.j32("0f87", "ez_touchback")                   # ja: 15, 16 (turnovers) - nothing to mark
    a.b("51")                                       # push ecx
    a.b("8b0d" + _u32(SIM_RECORD))                  # mov ecx, [play log]
    a.b("8b4104")                                   # mov eax, [ecx+4]  (records)
    a.b("48")                                       # dec eax
    a.b("99")                                       # cdq
    a.b("be00030000")                               # mov esi, 0x300  (esi is restored by the epilogue's pop)
    a.b("f7fe")                                     # idiv esi
    a.b("8d0492")                                   # lea eax, [edx+edx*4]
    a.b("8d448174")                                 # lea eax, [ecx+eax*4+0x74]  (the record)
    a.b("59")                                       # pop ecx
    a.b("810800000008")                             # or dword [eax], 0x08000000
    a.b("a3" + _u32(state + S_TB_RECORD))           # mov [held record], eax
    a.b("8b15" + _u32(SIM_OFFENSE))                 # mov edx, [offense]  (the receiving club)
    a.b("8b9214030000")                             # mov edx, [edx+0x314]
    a.b("83f90d")                                   # cmp ecx, 13
    a.j8("75", "ez_punt")
    a.b("fe8a80000000")                             # dec byte [edx+0x80]  (kick returns)
    # revision 3: a kickoff from the kick rules' spot has its touchback at their line (the 35); a free kick the 20
    a.b("a1" + _u32(state + S_TB_LINE))
    a.b("85c0")
    a.j32("0f85", "ez_touchback_at")
    a.j32("e9", "ez_touchback")
    a.label("ez_punt")
    a.b("fe8a83000000")                             # dec byte [edx+0x83]  (punt returns)
    # the net distance as 0x107657 computes it: 80 - the line + the distance, truncated (re-check 2, L1: 0x100F00)
    a.b("50")                                       # push eax  (the record)
    a.b("d905" + _u32(page + DATA_OFF + D_C80))     # fld dword [80.0]
    a.b("d8642414")                                 # fsub dword [esp+0x14]  (the commit's [esp+0x10]: the line)
    a.b("0fbe5004")                                 # movsx edx, byte [eax+4]  (the punt's distance)
    a.b("52")                                       # push edx
    a.b("da0424")                                   # fiadd dword [esp]
    a.b("d91c24")                                   # fstp dword [esp]  (the float argument)
    a.call(FN_FLOAT_TO_INT)                         # eax = truncated (cvttss2si; ret 4 pops the argument)
    a.b("89c2")                                     # mov edx, eax
    a.b("58")                                       # pop eax  (the record)
    a.b("885004")                                   # mov [eax+4], dl
    a.label("ez_touchback")
    a.b("b8" + _f32(80.0).hex())                    # mov eax, 80.0  (the 20)
    a.label("ez_touchback_at")                      # eax = the touchback line
    a.b("5f")                                       # pop edi
    a.b("5e")                                       # pop esi
    a.b("a3" + _u32(SIM_LINE_TO_GOAL))
    a.b("5b")                                       # pop ebx
    a.b("d9ee")                                     # fldz  (the gain credited)
    a.b("83c408")                                   # add esp, 8
    a.b("c20400")                                   # ret 4
    a.label("ez_retail")
    a.b("d905" + _u32(SIM_LINE_TO_GOAL))            # fld dword [line to goal]
    a.b("5f")                                       # pop edi
    a.b("d825" + _u32(COMMIT_DEEP_CONST))           # fsub dword [0x4F6B8C]
    a.b("5e")                                       # pop esi
    a.b("c705" + _u32(SIM_LINE_TO_GOAL) + _f32(99.0).hex())
    a.b("5b")                                       # pop ebx
    a.b("d844240c")                                 # fadd dword [esp+0xC]
    a.b("d95c240c")                                 # fstp dword [esp+0xC]
    a.b("d944240c")                                 # fld dword [esp+0xC]
    a.b("83c408")                                   # add esp, 8
    a.b("c20400")                                   # ret 4


def _interp_code(a: _Asm, page: int) -> None:
    # interp: st0 = x -> st0 = y on the knots at edx (ecx pairs of floats (x, y), x ascending), linear between them
    # and with slope 1 beyond the first and last. Clobbers ecx, edx.
    a.label("interp")
    a.b("d902")                                     # fld dword [edx]  (x0)
    a.b("dff1")                                     # fcomip: x0 vs x
    a.j8("73", "ip_below")                          # jae: x <= x0
    a.label("ip_next")
    a.b("83c208")                                   # add edx, 8
    a.b("49")                                       # dec ecx
    a.j8("74", "ip_above")
    a.b("d902")
    a.b("dff1")                                     # fcomip: xk vs x
    a.j8("72", "ip_next")                           # jb: xk < x
    a.b("d862f8")                                   # fsub dword [edx-8]  (x - x(k-1))
    a.b("d94204")                                   # fld dword [edx+4]
    a.b("d862fc")                                   # fsub dword [edx-4]  (y(k) - y(k-1))
    a.b("dec9")                                     # fmulp
    a.b("d902")                                     # fld dword [edx]
    a.b("d862f8")                                   # fsub dword [edx-8]  (x(k) - x(k-1))
    a.b("def9")                                     # fdivp
    a.b("d842fc")                                   # fadd dword [edx-4]
    a.b("c3")
    a.label("ip_below")
    a.b("d822")                                     # fsub dword [edx]
    a.b("d84204")                                   # fadd dword [edx+4]
    a.b("c3")
    a.label("ip_above")
    a.b("d862f8")                                   # fsub dword [edx-8]
    a.b("d842fc")                                   # fadd dword [edx-4]
    a.b("c3")


def _kick_small_code(a: _Asm, page: int) -> None:
    state = STATE_VA

    def lab(name):
        return page + _LABELS[name]
    # pat_adjust: called at 0x109A8A in place of `fadd dword [esp+0x10] ; fstp dword [esp+0x28]` (st0 = 50 x (defence
    # composite - kicker rating)). A PAT kicked from beyond the 2 (the kick rules' PAT line) gets the PAT term, as that
    # many fewer adjusted yards (the chance falls STOCK_SLOPE per yard). Then the replayed `cmp eax, edi` that the
    # next `je` reads (eax and edi are untouched).
    a.label("pat_adjust")
    a.b("d8442414")                                 # fadd dword [esp+0x14]  (the caller's [esp+0x10]: the yards)
    a.b("833d" + _u32(SIM_KIND) + "00")
    a.j8("74", "pa_store")                          # a field goal
    a.b("813d" + _u32(SIM_LINE_TO_GOAL) + _f32(2.0).hex())
    a.j8("74", "pa_store")                          # a PAT from the 2 (retail spots)
    a.b("d825" + _u32(lab("kt_pat_shift")))
    a.b("ff05" + _u32(state + S_PAT_FROM))
    a.label("pa_store")
    a.b("d95c242c")                                 # fstp dword [esp+0x2C]  (the caller's [esp+0x28])
    a.b("3bc7")                                     # cmp eax, edi
    a.b("c3")

    # ko_touchback: called at 0x10753A in place of `call 0x1032F0` (the kick touchback block: kickoffs and free kicks)
    a.label("ko_touchback")
    a.call(FN_TOUCHBACK)
    a.b("a1" + _u32(state + S_TB_LINE))
    a.b("85c0")
    a.j8("74", "kt_ret")
    a.b("a3" + _u32(SIM_LINE_TO_GOAL))
    a.b("ff05" + _u32(state + S_TB_AT_LINE))
    a.label("kt_ret")
    a.b("c3")


def _kick_rules_code(a: _Asm, page: int) -> None:
    data, state = page + DATA_OFF, STATE_VA

    def lab(name):
        return page + _LABELS[name]
    # kick_spots / dynamic_on: eax = 1 when the played game's kick rules (their spots) / dynamic kickoff are installed
    # in this executable (their hook sites hold something other than the retail instruction). Keep ecx and edx.
    a.label("kick_spots")
    a.b("31c0")
    a.b("803d" + _u32(KR_TOUCHBACK_SITE) + "d8")    # cmp byte [0xB63AB], 0xD8  (retail fmul)
    a.b("0f95c0")                                   # setne al
    a.b("c3")
    a.label("dynamic_on")
    a.b("31c0")
    a.b("803d" + _u32(DK_LAUNCH_SITE) + "83")       # cmp byte [0x222CA0], 0x83  (retail sub esp, 0x20)
    a.b("0f95c0")
    a.b("c3")
    # kr_lines: the kick rules' kickoff, touchback and PAT spots as simulator lines (yards to the goal the ball goes
    # toward, whole yards): 50 + kickoff / 91.44, 50 + touchback / 91.44, 50 - PAT / 91.44 (their floats are cm from
    # midfield). Clobbers eax, ecx, edx.
    a.label("kr_lines")
    a.b("d905" + _u32(KR_FLOAT_KICKOFF))
    a.j32("e8", "kr_line")
    a.b("a3" + _u32(state + S_KO_LINE))
    a.b("d905" + _u32(KR_FLOAT_TOUCHBACK))
    a.j32("e8", "kr_line")
    a.b("a3" + _u32(state + S_KR_TB))
    a.b("d905" + _u32(KR_FLOAT_PAT))
    a.b("d9e0")                                     # fchs
    a.j32("e8", "kr_line")
    a.b("a3" + _u32(state + S_PAT_LINE))
    a.b("c3")
    a.label("kr_line")                              # st0 = cm (popped) -> eax = the float bits of the whole line
    a.b("d835" + _u32(lab("kt_yard")))              # fdiv dword [91.44]
    a.b("d805" + _u32(lab("kt_c50")))               # fadd dword [50.0]
    a.b("d805" + _u32(data + D_HALF))               # fadd dword [0.5]
    a.b("50")                                       # push eax
    a.b("d91c24")                                   # fstp dword [esp]
    a.call(FN_FLOAT_TO_INT)                         # eax = truncated (the argument popped)
    a.b("50")                                       # push eax
    a.b("db0424")                                   # fild dword [esp]
    a.b("d91c24")                                   # fstp dword [esp]
    a.b("58")                                       # pop eax
    a.b("c3")

    # ko_entry: jumped to from 0x1047E0, the kickoff state (also the free kick after a safety). A kickoff from the
    # retail spot (line 70: every kickoff setter, the PAT and try paths, the opening, half and overtime kickoffs) is
    # moved to the kick rules' spot, and its touchback goes to their touchback line; a free kick (line 80) is left
    # alone. Then the two replayed instructions.
    a.label("ko_entry")
    for field in (S_TB_LINE, S_CLASS, S_MAP, S_FROM35):
        a.b("c705" + _u32(state + field) + _u32(0))
    a.j32("e8", "kick_spots")
    a.b("85c0")
    a.j8("74", "ke_retail")
    a.b("813d" + _u32(SIM_LINE_TO_GOAL) + _f32(KICKOFF_LINE).hex())   # cmp dword [line to goal], 70.0
    a.j8("75", "ke_retail")
    a.j32("e8", "kr_lines")
    a.b("a1" + _u32(state + S_KO_LINE))
    a.b("a3" + _u32(SIM_LINE_TO_GOAL))
    a.b("a1" + _u32(state + S_KR_TB))
    a.b("a3" + _u32(state + S_TB_LINE))
    a.b("c705" + _u32(state + S_FROM35) + _u32(1))
    a.b("ff05" + _u32(state + S_KICKOFFS))
    a.label("ke_retail")
    a.b(KICKOFF_ENTRY_RETAIL.hex())                 # push ecx ; mov eax, [0xA97210]
    a.jmp_abs(KICKOFF_ENTRY_SITE + len(KICKOFF_ENTRY_RETAIL))

    # onside_entry: jumped to from 0x1072C0; the onside kick from the kick rules' spot too
    a.label("onside_entry")
    a.j32("e8", "kick_spots")
    a.b("85c0")
    a.j8("74", "oe_retail")
    a.b("813d" + _u32(SIM_LINE_TO_GOAL) + _f32(KICKOFF_LINE).hex())
    a.j8("75", "oe_retail")
    a.j32("e8", "kr_lines")
    a.b("a1" + _u32(state + S_KO_LINE))
    a.b("a3" + _u32(SIM_LINE_TO_GOAL))
    a.b("ff05" + _u32(state + S_ONSIDE_KICKS))
    a.label("oe_retail")
    a.b(KICKOFF_ENTRY_RETAIL.hex())
    a.jmp_abs(ONSIDE_ENTRY_SITE + len(KICKOFF_ENTRY_RETAIL))

    # ko_distance: called at 0x10487A with st0 = retail's distance (50 + 30 x rand x f(kicker)); the caller's [esp+8]
    # is [esp+0xC]. For a kickoff from the kick rules' spot with the dynamic kickoff installed, the 2025 outcome model:
    # the CPU kicker aims at the landing zone (AIM_LANDING_ZONE) or kicks into the end zone; into the end zone the
    # returner takes the touchback (TOUCHBACK_CHOICE, to the kick rules' line) or returns it (an end-zone landing);
    # from the landing zone the ball rolls into the end zone (ROLL_INTO_END_ZONE: the 20), falls short or goes out
    # (SHORT_OR_OUT: the 40) or is returned (a field landing). The distance is the line less the landing yard line, so
    # the ball comes down where the class says; the post-kick case (post_kick) then rules the class. Draws: the
    # fixture's private stream (tag KICK), never the match generator.
    a.label("ko_distance")
    a.b("d95c240c")                                 # fstp dword [esp+0xC]  (retail's distance, kept by default)
    a.b("833d" + _u32(state + S_FROM35) + "00")
    a.j32("0f84", "kd_done")
    a.j32("e8", "dynamic_on")
    a.b("85c0")
    a.j32("0f84", "kd_done")
    # where retail's own kick from the 30 would come down (the receiving club's line 30 + distance), at most 4 yards
    # deep (beyond that retail rules a touchback): the line the return is drawn from (post_kick, ko_map)
    a.b("d944240c")                                 # fld dword [esp+0xC]
    a.b("d805" + _u32(RETAIL_30))                   # fadd dword [30.0]
    a.b("d905" + _u32(RETAIL_104))                  # 104, line
    a.b("dbf1")                                     # fcomi st, st(1)
    a.j8("72", "kd_deep_ref")                       # jb: 104 < line
    a.b("ddd8")                                     # fstp st(0): line
    a.j8("eb", "kd_ref")
    a.label("kd_deep_ref")
    a.b("ddd9")                                     # fstp st(1): 104
    a.label("kd_ref")
    a.b("d91d" + _u32(state + S_REF_LINE))
    a.call(lab("fixture"))                          # the fixture's seed (the opening kickoff comes before any commit)
    a.j32("e8", "ko_draw")
    a.b("d905" + _u32(lab("kt_aim")))               # aim, u
    a.b("dff1")                                     # fcomip: aim vs u
    a.b("ddd8")
    a.j8("76", "kd_deep")                           # jbe: aim <= u -> into the end zone
    a.j32("e8", "ko_draw")
    a.b("d905" + _u32(lab("kt_roll")))
    a.b("dff1")                                     # fcomip: roll vs u (u stays)
    a.j8("77", "kd_tb20_pop")                       # ja: roll > u
    a.b("d905" + _u32(lab("kt_roll_short")))
    a.b("dff1")
    a.b("ddd8")                                     # fstp st(0): u (flags kept)
    a.j8("77", "kd_spot40")
    a.j32("e8", "ko_draw")
    a.b("ba" + _u32(lab("kt_field")))
    a.b("b9" + _u32(len(FIELD_LANDING)))
    a.call(lab("interp"))                           # st0 = the landing yard line
    a.j8("eb", "kd_return")
    a.label("kd_deep")
    a.j32("e8", "ko_draw")
    a.b("d905" + _u32(lab("kt_choice")))
    a.b("dff1")
    a.b("ddd8")
    a.j8("77", "kd_tb35")                           # ja: choice > u -> the touchback
    a.j32("e8", "ko_draw")
    a.b("ba" + _u32(lab("kt_end_zone")))
    a.b("b9" + _u32(len(END_ZONE_LANDING)))
    a.call(lab("interp"))
    a.label("kd_return")
    a.b("b8" + _u32(C_RETURN))
    a.j8("eb", "kd_set")
    a.label("kd_tb35")
    a.b("d9ee")                                     # fldz: into the end zone
    a.b("b8" + _u32(C_TB35))
    a.j8("eb", "kd_set")
    a.label("kd_tb20_pop")
    a.b("ddd8")
    a.b("d9ee")
    a.b("b8" + _u32(C_TB20))
    a.j8("eb", "kd_set")
    a.label("kd_spot40")
    a.b("d905" + _u32(lab("kt_short_landing")))
    a.b("b8" + _u32(C_SPOT40))
    a.label("kd_set")
    a.b("a3" + _u32(state + S_CLASS))
    a.b("d82d" + _u32(state + S_KO_LINE))           # fsubr dword [kickoff line]: the line - the landing yard line
    a.b("d95c240c")                                 # fstp dword [esp+0xC]
    a.label("kd_done")
    a.b("d905" + _u32(SIM_LINE_TO_GOAL))            # the replayed fld dword [line to goal]
    a.b("c3")

    # ko_draw: st0 = u in [0, 1), the next draw of the fixture's KICK stream. Clobbers eax, edx.
    a.label("ko_draw")
    a.b("b8" + _u32(KICK_TAG))
    a.b("ba" + _u32(state + S_KO_SEEN))
    a.call(lab("draw"))                             # (revision 4: the shared draw, the same value)
    a.b("c1e808")                                   # shr eax, 8  (24 bits)
    a.b("50")                                       # push eax
    a.b("db0424")                                   # fild dword [esp]
    a.b("58")                                       # pop eax
    a.b("d80d" + _u32(lab("kt_unit")))              # fmul dword [2^-24]
    a.b("c3")

    # kr_keep: eax = 1 when a kickoff return's touchdown stands (chance KR_TD_KEEP), else 0; counted. The fixture's
    # KICK stream (the fixture first: an opening kickoff can come before any commit). Clobbers eax, ecx, edx.
    a.label("kr_keep")
    a.call(lab("fixture"))
    a.j32("e8", "ko_draw")
    a.b("d905" + _u32(lab("kt_keep")))              # keep, u
    a.b("dff1")                                     # fcomip: keep vs u
    a.b("ddd8")                                     # fstp st(0): u (flags kept)
    a.b("b801000000")                               # mov eax, 1
    a.j8("77", "kk_kept")                           # ja: keep > u
    a.b("48")                                       # dec eax
    a.b("ff05" + _u32(state + S_KR_TD_STOPPED))
    a.b("c3")
    a.label("kk_kept")
    a.b("ff05" + _u32(state + S_KR_TD_KEPT))
    a.b("c3")
    # kr_stop: st0 = the stopped return's start (own yard line 50 + 30 x u) less 100: added to the line the return
    # starts from, it is the gain to that start. Clobbers eax, edx.
    a.label("kr_stop")
    a.j32("e8", "ko_draw")
    a.b("d80d" + _u32(RETAIL_30))                   # fmul dword [30.0]  (KR_STOP_SPAN)
    a.b("d825" + _u32(RETAIL_50))                   # fsub dword [50.0]  (KR_STOP_LOW - 100)
    a.b("c3")


def _kick_return_code(a: _Asm, page: int) -> None:
    state = STATE_VA

    def lab(name):
        return page + _LABELS[name]
    # kr_adv: jumped to from block_gain (st0 = the return's gain g; the caller's [esp+0x10] is [esp+0x14]) when no
    # dynamic map is armed: a kickoff return from the kick rules' spot (Advanced) whose gain reaches the line stands
    # with chance KR_TD_KEEP, else the gain stops at his 50 + 30 x u. Returns to the return handler.
    a.label("kr_adv")
    a.b("833d" + _u32(state + S_FROM35) + "00")
    a.j8("74", "ka_ret")
    a.b("833d" + _u32(PLAY_KIND_STATE) + "%02x" % KICK_RETURN_STATE)
    a.j8("75", "ka_ret")
    a.b("d905" + _u32(SIM_LINE_TO_GOAL))            # line, g
    a.b("dff1")                                     # fcomip: line vs g
    a.j8("77", "ka_ret")                            # ja: line > g, no touchdown
    a.call(lab("kr_keep"))
    a.b("85c0")
    a.j8("75", "ka_ret")
    a.b("ddd8")                                     # fstp st(0): g
    a.call(lab("kr_stop"))
    a.b("d805" + _u32(SIM_LINE_TO_GOAL))            # + line: the gain to that start
    a.b("d9542414")                                 # fst dword [esp+0x14]
    a.label("ka_ret")
    a.b("c3")


def _kick_result_code(a: _Asm, page: int) -> None:
    data, state = page + DATA_OFF, STATE_VA

    def lab(name):
        return page + _LABELS[name]
    # post_kick: jumped to from 0x1074E8, the post-play case after a kick (the receiving club has the ball: the line
    # is its yards to go, above 100 in its end zone). A classed kick: the touchbacks go to the case's own touchback
    # block (to the kick rules' line, or the 20 for a landing-zone kick that reached the end zone), a return to its
    # return block with the start map armed, the 40 is a first and 10 there with no touchback flag. Anything else
    # (Advanced: no dynamic kickoff; a free kick) runs retail's test (a touchback beyond 4 yards deep).
    a.label("post_kick")
    a.b("a1" + _u32(state + S_CLASS))
    a.b("c705" + _u32(state + S_CLASS) + _u32(0))
    a.b("85c0")
    a.j32("0f84", "pk_retail")
    a.b("83f8%02x" % C_RETURN)
    a.j8("74", "pk_return")
    a.b("83f8%02x" % C_SPOT40)
    a.j8("74", "pk_spot40")
    a.b("83f8%02x" % C_TB20)
    a.j8("75", "pk_tb35")
    a.b("c705" + _u32(state + S_TB_LINE) + _u32(0))
    a.b("ff05" + _u32(state + S_TB20))
    a.jmp_abs(KICKOFF_TOUCHBACK_BLOCK)
    a.label("pk_tb35")
    a.b("ff05" + _u32(state + S_TB35))
    a.jmp_abs(KICKOFF_TOUCHBACK_BLOCK)
    a.label("pk_return")                            # the return is drawn from retail's line (ko_map puts it back)
    a.b("c705" + _u32(state + S_MAP) + _u32(1))
    a.b("a1" + _u32(SIM_LINE_TO_GOAL))
    a.b("a3" + _u32(state + S_TRUE_LINE))
    a.b("a1" + _u32(state + S_REF_LINE))
    a.b("a3" + _u32(SIM_LINE_TO_GOAL))
    a.b("ff05" + _u32(state + S_RETURNS))
    a.jmp_abs(KICKOFF_RETURN_BLOCK)
    a.label("pk_spot40")                            # the case's frame: ecx, ebx (0), esi (the kick's record), edi
    a.b("ff05" + _u32(state + S_SPOT40))
    a.call(FN_TOUCHBACK)                            # first and 10, kind 0, next state 2
    a.b("c705" + _u32(SIM_LINE_TO_GOAL) + _f32(60.0).hex())   # the receiving 40
    a.b("891d" + _u32(SIM_KIND))                    # mov [kind], ebx  (as 0x10753F)
    a.call(FN_SELECTOR)
    a.b("a3" + _u32(SIM_STATE))
    a.b("a1" + _u32(SIM_RECORD))
    a.b("8b4004")                                   # mov eax, [eax+4]  (records)
    a.b("48")                                       # dec eax
    a.call(FN_DRIVE_START)                          # the receiving club's drive
    a.b("d905" + _u32(state + S_KO_LINE))           # the kick's net distance (+4): the kickoff line - 40
    a.b("d825" + _u32(lab("kt_c40")))
    a.b("50")
    a.b("d91c24")
    a.call(FN_FLOAT_TO_INT)
    a.b("884604")                                   # mov [esi+4], al
    a.b("bf01000000")                               # mov edi, 1
    a.b("89f8")                                     # mov eax, edi
    a.b("5f5e5b59c3")                               # pop edi ; pop esi ; pop ebx ; pop ecx ; ret
    a.label("pk_retail")
    a.b(POST_KICK_RETAIL.hex())                     # fld dword [line to goal]
    a.jmp_abs(POST_KICK_SITE + len(POST_KICK_RETAIL))

    # ko_map: jumped to from block_gain for a dynamic kickoff's return, st0 = the return's gain g (drawn from retail's
    # line, S_REF_LINE) and the caller's [esp+0x10] = [esp+0x14] the same. The start s = 100 - that line + g (own yard
    # line) goes to T(s) (START_MAP), never past the 1; then the ball goes back to where the kick came down (S_TRUE_LINE)
    # and the gain becomes that line - 100 + T(s). A touchdown (s >= 100) stays one: the gain is that line + 1.
    a.label("ko_map")
    a.b("c705" + _u32(state + S_MAP) + _u32(0))
    a.b("d905" + _u32(state + S_REF_LINE))          # line, g
    a.b("d82d" + _u32(data + D_C100))               # fsubr dword [100.0]: 100 - line
    a.b("d8c1")                                     # fadd st, st(1): s
    a.b("d905" + _u32(data + D_C100))
    a.b("dff1")                                     # fcomip: 100 vs s
    a.j8("76", "km_td")                             # jbe: s >= 100 (or unordered)
    a.b("d9c0")                                     # fld st(0): s, s, g
    a.b("ba" + _u32(lab("kt_start")))
    a.b("b9" + _u32(len(START_MAP)))
    a.call(lab("interp"))                           # T, s, g
    a.b("d905" + _u32(lab("kt_c99")))
    a.b("dff1")                                     # fcomip: 99 vs T
    a.j8("73", "km_keep")
    a.b("ddd8")
    a.b("d905" + _u32(lab("kt_c99")))
    a.label("km_keep")
    a.b("d805" + _u32(state + S_TRUE_LINE))         # fadd: the landing's line
    a.b("d825" + _u32(data + D_C100))               # fsub 100: the gain from there
    a.b("ddda")                                     # fstp st(2): s, gain
    a.b("ddd8")                                     # fstp st(0): gain
    a.j8("eb", "km_store")
    a.label("km_td")
    a.b("ddd8")                                     # s
    a.b("ddd8")                                     # g
    a.call(lab("kr_keep"))                          # the touchdown stands (KR_TD_KEEP)?
    a.b("85c0")
    a.j8("74", "km_stopped")
    a.b("d905" + _u32(state + S_TRUE_LINE))
    a.b("d9e8")                                     # fld1
    a.b("dec1")                                     # faddp: the landing's line + 1
    a.j8("eb", "km_store")
    a.label("km_stopped")                           # stopped on a long return: the gain to his 50 + 30 x u
    a.call(lab("kr_stop"))
    a.b("d805" + _u32(state + S_TRUE_LINE))
    a.label("km_store")
    a.b("d9542414")                                 # fst dword [esp+0x14]
    a.b("a1" + _u32(state + S_TRUE_LINE))
    a.b("a3" + _u32(SIM_LINE_TO_GOAL))
    a.b("ff05" + _u32(state + S_MAPPED))
    a.b("c3")


def _kick_tables(a: _Asm, page: int) -> None:
    for name, value in (("kt_yard", 91.44), ("kt_c50", 50.0), ("kt_c40", 40.0), ("kt_c99", 99.0),
                        ("kt_unit", 2.0 ** -24), ("kt_aim", AIM_LANDING_ZONE), ("kt_choice", TOUCHBACK_CHOICE),
                        ("kt_roll", ROLL_INTO_END_ZONE), ("kt_roll_short", ROLL_INTO_END_ZONE + SHORT_OR_OUT),
                        ("kt_short_landing", SHORT_LANDING), ("kt_pat_shift", PAT_TERM / STOCK_SLOPE),
                        ("kt_keep", KR_TD_KEEP)):
        a.label(name)
        a.b(_f32(value).hex())
    for name, knots in (("kt_end_zone", END_ZONE_LANDING), ("kt_field", FIELD_LANDING), ("kt_start", START_MAP)):
        _require(all(x1 < x2 for (x1, _y1), (x2, _y2) in zip(knots, knots[1:])), f"{name}: knots out of order")
        a.label(name)
        a.b(b"".join(struct.pack("<ff", x, y) for x, y in knots).hex())


_LABELS: dict[str, int] = {}


# Revision 4: the packed blocks, in page order (revisions 1-3's order of fixed offsets, then the third-down block)
_BLOCK_ORDER = (_commit_code, _try_code, _interp_code, _ties_code, _kick_small_code,
                lambda a, page: (_regulation_code(a, page), _kick_return_code(a, page)), _goal_line_code,
                _kick_rules_code, _kick_code, _block_code, _block_gain_code, _onside_code, _touchback_code,
                _end_zone_code, _kick_result_code, _kick_tables, _third_down_code)


def _assemble(page: int) -> tuple[bytes, dict[str, int]]:
    out = bytearray(b"\xcc" * DATA_OFF)
    labels = {}
    offset = 0
    for builder in _BLOCK_ORDER:            # block sizes never depend on addresses (explicit short/long jumps)
        a = _Asm(page + offset)
        builder(a, page)
        code = a.assemble()
        _require(offset + len(code) <= RZ_OFF, f"the packed page blocks overrun {RZ_OFF:#x}")
        out[offset:offset + len(code)] = code
        labels.update({name: offset + at for name, at in a.labels.items()})
        offset += len(code)
    a = _Asm(page + RZ_OFF)
    _rz_code(a, page)
    code = a.assemble()
    _require(RZ_OFF + len(code) <= DATA_OFF, f"the red-zone block overruns {DATA_OFF:#x}")
    out[RZ_OFF:RZ_OFF + len(code)] = code
    labels.update({name: RZ_OFF + at for name, at in a.labels.items()})
    return bytes(out), labels


def _labels() -> dict[str, int]:
    """Label offsets inside the page (they do not depend on the page address)."""
    if not _LABELS:
        _LABELS.update({"fixture": 0, "draw": 0, "third_down": 0, "td_bounds": 0, "td_keep": 0, "td_miss": 0,
                        "td_grid": 0, "mix32": 0, "form": 0, "clamp": 0, "goal_line": 0, "reach": 0, "gl_miss": 0, "rz_model": 0, "rz_td": 0, "catch_extend": 0, "ext_k": 0,
                        "try_kickoff": 0, "block_exit": 0, "block_gain": 0, "onside_setup": 0, "fair_catch": 0,
                        "end_zone": 0, "kick_spots": 0, "kr_lines": 0, "ko_map": 0, "ko_entry": 0,
                        "onside_entry": 0, "ko_distance": 0, "post_kick": 0, "ko_touchback": 0, "pat_adjust": 0,
                        "interp": 0, "kr_keep": 0, "kr_stop": 0, "kr_adv": 0,
                        **{name: 0 for name in ("kt_yard", "kt_c50", "kt_c40", "kt_c99", "kt_unit", "kt_aim",
                                                "kt_choice", "kt_roll", "kt_roll_short", "kt_short_landing",
                                                "kt_pat_shift", "kt_keep", "kt_end_zone", "kt_field",
                                                "kt_start")}})
        _LABELS.update(_assemble(PLACEHOLDER_VA)[1])    # pass 1: sizes and offsets
        _LABELS.update(_assemble(PLACEHOLDER_VA)[1])    # pass 2: the calls resolved
    return dict(_LABELS)


def _thresholds(rows) -> bytes:
    out = bytearray()
    for row in rows:
        total, run, last = sum(row), 0, None
        for i, count in enumerate(row):
            run += count
            value = 255 if run == total else (round(256 * run / total) - 1 if run else None)
            if value is None or value < 0:
                value = last if last is not None else 0
                _require(run == 0 or count == 0, "a goal-line miss column too small for a byte threshold")
            out.append(value)
            last = value
    return bytes(out)


def miss_thresholds() -> bytes:
    """Revision 4: per snap distance, eight cumulative thresholds of the stopped run's gain draw: a byte u gives the gain
    ``GOAL_LINE_MISS_FIRST + i`` for the first i with u <= threshold[i] (the last is 255: every draw ends there).
    A column with no runs before any run repeats the previous threshold, so it is never picked."""
    out = _thresholds(GOAL_LINE_MISS)
    _require(len(out) == 32 and all(out[8 * k + 7] == 255 for k in range(4)), "goal-line miss thresholds")
    return out


def third_down_thresholds() -> bytes:
    """Revision 4: per distance band, eight cumulative thresholds of a denied third down's gain draw (as
    ``miss_thresholds``): a byte u gives column i, the gain ``first + step x i`` of the band's THIRD_DOWN_GRID."""
    _require(len(THIRD_DOWN_MISS) == 5 and all(len(row) == 8 and sum(row) > 0 for row in THIRD_DOWN_MISS),
             "five third-down bands of eight gains")
    out = _thresholds(THIRD_DOWN_MISS)
    _require(len(out) == 40 and all(out[8 * k + 7] == 255 for k in range(5)), "third-down miss thresholds")
    return out


def third_down_grid() -> bytes:
    _require(len(THIRD_DOWN_GRID) == 5 and all(-10 <= first <= 10 and 1 <= step <= 3 for first, step in THIRD_DOWN_GRID),
             "five third-down gain grids")
    return b"".join(struct.pack("<bB", first, step) for first, step in THIRD_DOWN_GRID)


def extension_bytes(chance: float) -> bytes:
    """The catch extension's three floats: its chance, span / chance and minimum."""
    _require(0.0 < chance < 1.0, "a catch extension chance between 0 and 1")
    return _f32(chance) + _f32(EXT_SPAN / chance) + _f32(EXT_MIN)


def third_down_keep_units(keep=None) -> tuple[int, ...]:
    """Each third-down keep chance k as the highest 16-bit draw that keeps (round(k x 65536) - 1: 1.0 -> 65535, always;
    the chance is then (units + 1) / 65536, within 1/131072 of k). ``keep``: an earlier build's five chances."""
    keep = THIRD_DOWN_KEEP if keep is None else keep
    _require(len(keep) == 5 and all(isinstance(v, float) and 0.0 < v <= 1.0 for v in keep),
             "five third-down keep chances above 0, at most 1")
    _require(len(THIRD_DOWN_BOUNDS) == 4 and list(THIRD_DOWN_BOUNDS) == sorted(THIRD_DOWN_BOUNDS)
             and THIRD_DOWN_BOUNDS[0] > 0, "four increasing third-down bounds")
    return tuple(round(v * 65536) - 1 for v in keep)


def _keep_units(goal_line) -> tuple[int, ...]:
    """Each keep chance as the 16-bit draw's threshold (1.0 -> 65536: always). A chance given to four decimals reads
    back exactly (the threshold is within 1/131072 of it)."""
    values = tuple(goal_line)
    _require(len(values) == 4 and all(isinstance(v, (int, float)) and 0.0 <= v <= 1.0 for v in values),
             "four goal-line keep chances from 0 to 1")
    return tuple(round(v * 65536) for v in values)


def data_bytes(*, home_edge=HOME_EDGE, form_sigma=FORM_SIGMA, goal_line=GOAL_LINE_KEEP) -> bytes:
    _require(0.0 <= home_edge < 0.2 and 0.0 <= form_sigma < 0.3, "home edge or form spread out of range")
    out = bytearray(STATE_OFF - DATA_OFF)
    out[D_MARK:D_MARK + 8] = MARK
    for at, value in ((D_HOME_UP, 1.0 + home_edge), (D_HOME_DOWN, 1.0 - home_edge),
                      (D_FORM_UNIT, form_sigma / IRWIN_HALL_SD), (D_LOW, M_LOW), (D_HIGH, M_HIGH),
                      (D_MEAN, IRWIN_HALL_MEAN), (D_C90, 90.0)):
        out[at:at + 4] = _f32(value)
    out[D_THRESHOLDS:D_THRESHOLDS + 33] = two_point_thresholds()
    out[D_GOAL_BOUNDS:D_GOAL_BOUNDS + 16] = struct.pack("<4f", *GOAL_LINE_BOUNDS)
    out[D_GOAL_KEEP:D_GOAL_KEEP + 16] = struct.pack("<4I", *_keep_units(goal_line))
    out[D_HALF:D_HALF + 4] = _f32(0.5)
    out[D_BLOCK_TD:D_BLOCK_TD + 4] = struct.pack("<I", round(BLOCKED_PUNT_TD_SHARE * 65536))
    out[D_C100:D_C100 + 4] = _f32(100.0)
    out[D_C80:D_C80 + 4] = _f32(80.0)
    return bytes(out)


def code_for(page_va: int, **levers) -> bytes:
    """The whole page for ``page_va``: code, constants, then zero padding (revision 5 keeps mutable state on STATE_VA)."""
    _labels()
    code, _ = _assemble(page_va)
    state = bytes(CODE_SIZE - STATE_OFF)
    page = code + data_bytes(**levers) + state
    _require(len(page) == CODE_SIZE, "the outcomes page overflows")
    return page


def labels() -> dict[str, int]:
    return _labels()


def sites(page_va: int) -> list[tuple[str, int, bytes, bytes]]:
    lab = _labels()

    def rel(kind: int, at: int, target: int) -> bytes:
        return bytes([kind]) + struct.pack("<i", target - (at + 5))
    return [
        ("commit_entry", COMMIT_SITE, COMMIT_RETAIL, rel(0xE9, COMMIT_SITE, page_va + lab["commit"]) + b"\x90"),
        ("two_point_chooser", TRY_SITE, TRY_RETAIL, rel(0xE9, TRY_SITE, page_va + lab["try"]) + b"\xcc"),
        ("tie_roll_gate", TIES_SITE, TIES_RETAIL, rel(0xE8, TIES_SITE, page_va + lab["ties"])),
        ("regulation_end", REG_SITE, REG_RETAIL, rel(0xE8, REG_SITE, page_va + lab["regulation"])),
        ("state_step", STEP_SITE, STEP_RETAIL, rel(0xE8, STEP_SITE, page_va + lab["step"])),
        # revision 2
        *[(f"try_kickoff_{va:x}", va, rel(0xE8, va, FN_KICKOFF_CHOICE), rel(0xE8, va, page_va + lab["try_kickoff"]))
          for va in TRY_KICKOFF_SITES],
        ("blocked_punt", BLOCK_SITE, BLOCK_RETAIL, rel(0xE8, BLOCK_SITE, page_va + lab["block_exit"]) + b"\x90" * 6),
        ("blocked_punt_return", BLOCK_GAIN_SITE, BLOCK_GAIN_RETAIL,
         rel(0xE8, BLOCK_GAIN_SITE, page_va + lab["block_gain"]) + b"\x90" * 5),
        ("onside_recovery_drive", ONSIDE_SETUP_SITE, rel(0xE8, ONSIDE_SETUP_SITE, FN_DRIVE_START),
         rel(0xE8, ONSIDE_SETUP_SITE, page_va + lab["onside_setup"])),
        ("punt_fair_catch_end_zone", FAIR_CATCH_SITE, FAIR_CATCH_RETAIL,
         rel(0xE9, FAIR_CATCH_SITE, page_va + lab["fair_catch"]) + b"\x90"),
        ("return_held_in_end_zone", END_ZONE_SITE, END_ZONE_RETAIL,
         rel(0xE9, END_ZONE_SITE, page_va + lab["end_zone"]) + b"\x90"),
        # revision 3
        ("kickoff_spot", KICKOFF_ENTRY_SITE, KICKOFF_ENTRY_RETAIL,
         rel(0xE9, KICKOFF_ENTRY_SITE, page_va + lab["ko_entry"]) + b"\x90"),
        ("kickoff_outcome", KICKOFF_DISTANCE_SITE, KICKOFF_DISTANCE_RETAIL,
         rel(0xE8, KICKOFF_DISTANCE_SITE, page_va + lab["ko_distance"]) + b"\x90" * 5),
        ("kickoff_result", POST_KICK_SITE, POST_KICK_RETAIL,
         rel(0xE9, POST_KICK_SITE, page_va + lab["post_kick"]) + b"\x90"),
        ("kickoff_touchback", KICKOFF_TOUCHBACK_CALL, rel(0xE8, KICKOFF_TOUCHBACK_CALL, FN_TOUCHBACK),
         rel(0xE8, KICKOFF_TOUCHBACK_CALL, page_va + lab["ko_touchback"])),
        ("onside_spot", ONSIDE_ENTRY_SITE, KICKOFF_ENTRY_RETAIL,
         rel(0xE9, ONSIDE_ENTRY_SITE, page_va + lab["onside_entry"]) + b"\x90"),
        ("pat_distance", PAT_DISTANCE_SITE, PAT_DISTANCE_RETAIL,
         rel(0xE8, PAT_DISTANCE_SITE, page_va + lab["pat_adjust"]) + b"\x90" * 3),
    ]


# ------------------------------------------------------------------------------------------------ owner state
def _space():
    from . import nfl2k5_xbe_space as space
    return space


def allocation(payload: bytes) -> dict | None:
    space = _space()
    if not space.is_scaleout(payload) or space.status(payload) != "applied":
        return None
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    if not rows:
        return None
    _require(len(rows) == 1 and tuple(rows[0][k] for k in ("owner", "kind", "size", "align"))
             == space.SIM_OUTCOMES_REQUEST and rows[0]["va"] == space.SIM_OUTCOMES_VA
             and rows[0].get("owner_offset", 0) == 0, "foreign simulated outcomes allocation")
    return rows[0]


def state_allocation(payload: bytes) -> dict | None:
    space = _space()
    if not space.is_scaleout(payload) or space.status(payload) != "applied":
        return None
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == STATE_OWNER]
    if not rows:
        return None
    _require(len(rows) == 1 and tuple(rows[0][k] for k in ("owner", "kind", "size", "align"))
             == space.SIM_OUTCOMES_STATE_REQUEST and rows[0]["va"] == space.SIM_OUTCOMES_STATE_VA
             and rows[0].get("owner_offset", 0) == 0, "foreign simulated outcomes state allocation")
    return rows[0]


def _installed_levers(page: bytes) -> dict | None:
    """The levers a page carries, or None when its code or fixed constants are not this revision's."""
    data = page[DATA_OFF:STATE_OFF]
    if data[D_MARK:D_MARK + 8] != MARK:
        return None
    up = struct.unpack_from("<f", data, D_HOME_UP)[0]
    unit = struct.unpack_from("<f", data, D_FORM_UNIT)[0]
    levers = {"home_edge": round(up - 1.0, 6), "form_sigma": round(unit * IRWIN_HALL_SD, 6),
              "goal_line": tuple(round(v / 65536, 4) for v in struct.unpack_from("<4I", data, D_GOAL_KEEP))}
    try:
        expected = code_for(PLACEHOLDER_VA, **levers)
    except SimOutcomesError:
        return None
    if page != expected:
        return None
    return levers


def _with_chances(page: bytes, keep, extension) -> bytes:
    """``page`` with other third-down keep and catch extension chances (all that differs, next to the levers, between the
    page beta 81 wrote and this one)."""
    out = bytearray(page)
    for label, data in (("td_keep", struct.pack("<5H", *third_down_keep_units(keep))),
                        ("ext_k", extension_bytes(extension))):
        at = _labels()[label]
        out[at:at + len(data)] = data
    return bytes(out)


def _older_chances(page: bytes) -> dict | None:
    """The levers of a revision 5 page with an earlier build's chances (PREVIOUS_CHANCES), else None."""
    for chances in PREVIOUS_CHANCES.values():
        if page == _with_chances(page, *chances):
            return _installed_levers(_with_chances(page, THIRD_DOWN_KEEP, EXT_CHANCE))
    return None


def _previous_module():
    """Revision 4 (b81 scoring2 / 9ae8a19c9 preview), frozen: its page and its 19 sites. Chains r3 -> r2 -> r1."""
    from . import nfl2k5_sim_outcomes_b81_r4 as r4
    return r4


def _added_sites(page_va: int, written) -> list[tuple[str, int, bytes, bytes]]:
    """This revision's sites that an earlier revision did not write (retail in its image)."""
    shared = {va for _l, va, _r, _a in written}
    return [row for row in sites(page_va) if row[1] not in shared]


def _previous(payload: bytes, found: dict) -> tuple[int, dict, list] | None:
    """(revision, levers, its sites) of a revision 1, 2, 3 or 4 page with its own sites applied and the ones this
    revision adds still retail, else None (revision 5 adds no site: a revision 4 install keeps all of its sites)."""
    from . import nfl2k5_rdata_sites as rdata
    r4 = _previous_module()
    try:
        state, old, levers = r4._state(payload)
        if state == "applied":
            revision, written = 4, r4.sites(found["va"])
        elif state == "previous":
            revision, written = old["revision"], old["written"]
        else:
            return None
        added = _added_sites(found["va"], written)
        if added and rdata.status(payload, added) != "retail":         # revision 4 -> 5 adds none
            return None
        return revision, {k: levers[k] for k in ("home_edge", "form_sigma", "goal_line")}, written
    except (r4.SimOutcomesError, ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError):
        return None


def _state(payload: bytes) -> tuple[str, dict | None, dict | None]:
    from . import nfl2k5_rdata_sites as rdata
    from .nfl2k5_cave_oracle import XbeImage
    space = _space()
    _require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
    found = allocation(payload)
    s_found = state_allocation(payload)
    if found is None:
        _require(rdata.status(payload, sites(PLACEHOLDER_VA)) == "retail",
                 "a simulated outcomes site changed without its page")
        return "retail", None, None
    image = XbeImage(payload)
    section = image.section(found["va"], CODE_SIZE)
    _require(section is not None and section.flags & 1 and section.flags & 4,
             "the simulated outcomes page is not in a writable executable section")
    page = image.read(found["va"], CODE_SIZE)
    site = rdata.status(payload, sites(found["va"]))
    if page == b"\xcc" * CODE_SIZE:
        _require(site == "retail", "a simulated outcomes site changed with an empty page")
        return "retail", found, None
    if site != "applied":
        previous = _previous(payload, found)            # revision 1, 2, 3 or 4: upgraded in place
        if previous is not None:
            return "previous", {**found, "revision": previous[0], "written": previous[2]}, previous[1]
    _require(site == "applied", "mixed simulated outcomes sites and page")
    levers = _installed_levers(page)
    if levers is None:                                  # revision 4: same sites, old page (upgraded in place)
        previous = _previous(payload, found)
        if previous is not None:
            return "previous", {**found, "revision": previous[0], "written": previous[2]}, previous[1]
        levers = _older_chances(page)                   # beta 81: this revision with other chances
        if levers is not None and s_found is not None:
            return "previous", {**found, "revision": 5, "written": sites(found["va"])}, levers
    _require(levers is not None, "foreign simulated outcomes page")
    _require(s_found is not None, "simulated outcomes revision 5 requires its pure-data state page")
    return "applied", found, levers


def status(payload: bytes) -> str:
    """retail / applied / previous (revision 1-4 page and sites, or beta 81's chances: apply() upgrades them
    in place) / foreign."""
    try:
        return _state(bytes(payload))[0]
    except (SimOutcomesError, ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError):
        return "foreign"


def read_settings(payload: bytes) -> dict:
    try:
        state, found, levers = _state(bytes(payload))
    except (SimOutcomesError, ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError):
        return {"status": "foreign"}
    out = {"status": state}
    if state != "retail":
        out["revision"] = found["revision"] if state == "previous" else 5
    if found is not None:
        out["page_va"] = hex(found["va"])
    if state == "applied":
        out["state_va"] = hex(STATE_VA)
    if levers:
        out.update(levers)
    return out


def reservations(payload: bytes) -> list[dict]:
    rows = [r for r in _space().reservations(payload) if r["owner"] in (OWNER, STATE_OWNER)]
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + len(retail)), size=len(retail),
                        basis=f"pinned live site ({label}); not a cave")
                   for label, va, retail, _after in sites(PLACEHOLDER_VA)]


def apply(payload: bytes, *, home_edge=HOME_EDGE, form_sigma=FORM_SIGMA,
          goal_line=GOAL_LINE_KEEP) -> tuple[bytes, Mapping[str, object]]:
    """Install the owner (its fixed code page and pure-data state page, reserved now when the image lacks them) and the
    sites, or re-set the levers of an installed page, or upgrade revision 1-4 in place. Idempotent."""
    from . import nfl2k5_rdata_sites as rdata
    space = _space()
    _require(space.SIM_OUTCOMES_VA == PLACEHOLDER_VA, "the outcomes page address changed")
    _require(space.SIM_OUTCOMES_STATE_VA == STATE_VA, "the outcomes state page address changed")
    state, found, levers = _state(bytes(payload))
    wanted = {"home_edge": round(home_edge, 6), "form_sigma": round(form_sigma, 6),
              "goal_line": tuple(round(v / 65536, 4) for v in _keep_units(goal_line))}
    common = {"owner": OWNER, "label": LABEL, "experimental": True, "runtime_witnessed": False, **wanted}
    if state == "applied" and levers == wanted:
        return payload, {**common, "status": "applied", "already_applied": True, "changed_bytes": 0}
    before = payload
    missing = []
    if found is None:
        missing.append(space.SIM_OUTCOMES_REQUEST)
    if state_allocation(payload) is None:
        missing.append(space.SIM_OUTCOMES_STATE_REQUEST)
    if missing:
        if space.status(payload) == "retail":
            payload, _ = space.apply(payload, tuple(missing), scaleout=True)
        else:
            payload, _ = space.extend_scaleout(payload, tuple(missing))
        if found is None:
            found = allocation(payload)
    _require(found is not None and state_allocation(payload) is not None,
             "reserve the simulated outcomes pages first")
    page_va = found["va"]
    from .nfl2k5_cave_oracle import XbeImage
    previous = XbeImage(payload).read(page_va, CODE_SIZE)
    payload, code_receipt = space.install_code(payload, OWNER, code_for(page_va, home_edge=home_edge,
                                                                       form_sigma=form_sigma, goal_line=goal_line),
                                               previous=None if previous == b"\xcc" * CODE_SIZE else previous)
    if state == "previous":
        # Revision 4 packs the page, so an earlier revision's jumps into it are re-pointed (its own bytes -> this layout's),
        # and the sites it did not write go from retail to this revision's (revisions 1 and 2; none from revision 3).
        old = {va: after for _label, va, _retail, after in found["written"]}
        rows = [(label, va, old.get(va, retail), after) for label, va, retail, after in sites(page_va)
                if old.get(va, retail) != after]
        if rows:
            payload, _ = rdata.apply(payload, rows, OWNER)
    elif state != "applied":
        payload, _ = rdata.apply(payload, sites(page_va), OWNER)
    _require(status(payload) == "applied" and {k: read_settings(payload).get(k) for k in wanted} == wanted,
             "simulated outcomes postcondition failed")
    return payload, {**common, "status": "applied", "already_applied": False, "from": state,
                     **({"upgraded_from": f"revision {found['revision']}"} if state == "previous" else {}),
                     "page_va": hex(page_va), "sites": [hex(va) for _l, va, _r, _a in sites(page_va)],
                     "changed_bytes": space.count_differing_bytes(before, payload) + abs(len(payload) - len(before)),
                     "before_sha256": hashlib.sha256(before).hexdigest(),
                     "after_sha256": hashlib.sha256(payload).hexdigest()}


def remove(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Retail: the sites (those revision 1, 2, 3 or 4 wrote) back to their retail bytes and the page back to its int3
    fill (the reservation stays; nothing moves)."""
    from . import nfl2k5_rdata_sites as rdata
    from .nfl2k5_cave_oracle import XbeImage
    space = _space()
    state, found, _levers = _state(bytes(payload))
    if state == "retail":
        return payload, {"owner": OWNER, "status": "retail", "already_retail": True, "changed_bytes": 0}
    before = payload
    page_va = found["va"]
    installed = XbeImage(payload).read(page_va, CODE_SIZE)
    written = found["written"] if state == "previous" else sites(page_va)
    back = [(label, va, after, retail) for label, va, retail, after in written]
    payload, _ = rdata.apply(payload, back, OWNER + " removal")
    payload, _ = space.install_code(payload, OWNER, b"\xcc" * CODE_SIZE, previous=installed)
    _require(status(payload) == "retail", "the simulated outcomes did not come off cleanly")
    return payload, {"owner": OWNER, "status": "retail", "already_retail": False,
                     "changed_bytes": space.count_differing_bytes(before, payload)}


__all__ = ["OWNER", "BUILD_CAPTION", "HELP_TEXT", "CODE_SIZE", "HOME_EDGE", "FORM_SIGMA", "M_LOW", "M_HIGH",
           "GOAL_LINE_KEEP", "GOAL_LINE_BOUNDS", "GOAL_LINE_MISS", "miss_thresholds",
           "COMMIT_SITE", "TRY_SITE", "TIES_SITE", "REG_SITE", "STEP_SITE", "SimOutcomesError", "TWO_POINT_THRESHOLDS",
           "two_point_thresholds", "code_for", "labels",
           "sites", "allocation", "status", "read_settings", "reservations", "apply", "remove",
           "TRY_KICKOFF_SITES", "BLOCK_SITE", "BLOCK_GAIN_SITE", "ONSIDE_SETUP_SITE", "FAIR_CATCH_SITE",
           "END_ZONE_SITE", "BLOCKED_PUNT_TD_SHARE", "BLOCKED_PUNT_TDS",
           "BLOCKED_PUNT_SAFETIES"]
