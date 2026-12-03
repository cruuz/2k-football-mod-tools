LANE stream-gameplay — what Noah should look at (and what is left)

Read this first, then measure/REPORT.md. Everything is committed on fix/b81-stream-gameplay
(worktree /media/noah/b81work2/wt-stream-gameplay); nothing is pushed.

1. I38 sacks too easy — THE FIX.  The pass start roll at 0x230320 used to hand the pass rusher a 0.25 s
   head start before the blocker could engage him. It now gives him 0.10 s (the owner's own k_min float), so
   your edge rusher has to beat the tackle with his ratings and his angle first, and only then does the block's
   shed delay decide how long the tackle holds. Played-game only: no roster rating was cut, so the simulated
   seasons (and the 80-season panels) are untouched. Please check it in a played game with your best edge
   rusher against a good tackle.
   
2. I37 CPU QBs weak — THE TUNING.  The CPU QB now treats a receiver 0.28 / 0.45 downfield as a real read
   (was 0.10 / 0.20, so he checked down to the flat on almost every snap), and the starter's dwell curve is
   1.0 / 0.6 / 0.4 / 0.25 / 0.16 s instead of 2.0 / 1.0 / 0.5 / 0.4 / 0.2, so he commits to a read instead of
   holding the ball. DB ball reaction is throttled from 1.0 to 0.92 so coverage is not instant. These are
   numbers you can feel; if it is too much, the curves are one tuple each in the two modules.

3. I46 backwards juke — CODE READY, NOT SHIPPED.  The fix is in nfl2k5_runner_vision (no push from a man dead
   ahead — that was the backwards juke). beta 81 does NOT install that owner: the build recipe has
   cpu_runner_vision = False, so the juke you saw is retail behaviour. To ship it, the recipe needs
   cpu_runner_vision = True (v10-sources-128/SOFTDRINK-build-recipe.json, the Studio's "CPU carriers" +
   runner vision toggles) and a full rebuild — the Nov-30 full build took about 6 hours. It cannot be added to
   an existing disc: its allocation slot would move four owners the build already placed, and the installer
   refuses that on purpose. This is the one item that needs a decision from you: turn it on for beta 82?
   I did not edit the shared recipe (other lanes build from it).

4. I46 clean-pocket scramble — DONE.  A CPU QB with 2.5 s of clean pocket and an open lane now runs (0.50
   chance) instead of standing in.

5. I46 wrong route at 2:09:05 — NEEDS YOU.  I could not identify the play: the verified clips for I46 are
   2:02:34 (juke) and 1:57:41 (Pistol), neither is 2:09:05, the bug list records only the timestamp, and there
   is no video copy on the machine. Routes are playbook data, so a fix blind would be guessing. Send the
   playbook + play name + the receiver, and a still of the play-call diagram, and I will close it.
   measure/I46_route_2h0905.md has the details.

6. I31 left-handed QB in SportsCenter highlights — RETAIL LIMIT.  The highlight is one of 97 pre-recorded
   canned streams; there is no handedness check and no mirror flag anywhere in the playback path. Fixing it
   means mirrored replay assets for every left-handed passer (35 sets) or rewriting the playback transform
   stack. measure/I31_LIMIT.md has the exact addresses and the reproduce script.

7. The measurement caveat.  The machine was under load average 42-49 all night, so a 30-minute headless
   played game only covers 15-25 plays. The before/after numbers in measure/I37_games.json and
   measure/I38_engage.json are small-n and directional; the hard evidence is the byte-level state read back
   from the disc (measure/build_after_receipt.json, measure/build_witness.json) and the unit tests. If you want
   real numbers, run the same two discs on a quiet machine.

8. What is in the tree.  Code commits c78642450, 4e5830f8b, 7b6c9d490, 868fae740, 5ef77c0f7, then the
   measurement/REPORT commit, the AGENT_COMMON compliance commit, and the audit commits (db_ball_play
   docstring corrected to the 0.92 throttle it actually ships, providers pin regenerated; battery re-run
   57 passed / 13 subtests in measure/battery_final.log; repin --check 0 updates in measure/repin_final.log).
   Touched owners: cpu_qb_reads, cpu_passer_iq, db_ball_play (+.S), runner_vision, cpu_scrambles
   (+.S), pass_protection, mod_build.py, providers.py pins, and the three tests. repin.py --check exits 0.

8b. AUDIT (2026-12-03 09:12).  The JSONs under measure/ were regenerated from the raw `*-gs.jsonl` into a temp
   directory and diff clean, so the published numbers are the raw runs and not a transcription;
   runner_vision on the measured disc reads `retail` and `apply` still answers "appending the owner would move
   an existing allocation"; the I38 operand is read back off the disc as 0x14F1A88 = 0.100; the touched battery
   and repin were both re-run on the final tree. The one thing the audit changed is item 8's docstring fix.

9. WITNESSES FOR THE COORDINATOR (per the 05:53 note: FIZZ cannot start xemu reliably; these are the screens,
   steps and expected results to run on the merged build).

   W1 — I38, the one that matters.
   Screen: Play Now, user controls the defence, CPU offence.
   Teams: user MIAMI (edge #44 Chop Robinson) at CPU CINCINNATI (T #71 Amarius Mims, T #73 Javon Foster) —
   the exact matchup from the 12/2 stream.
   Steps: call a four-man rush with no blitz, hold sprint and use the swim/rip move off the edge on at least
   8 CPU dropbacks. Do not switch defenders.
   Expected on beta 81 (before): the tackle drifts back without ever locking on, the rusher reaches the QB
   almost untouched, a sack on most dropbacks.
   Expected now: at the snap the tackle sets and the rusher is engaged for roughly 0.1-0.6 s before any shed;
   with an elite rusher you should still get home sometimes, but not on every dropback, and never before the
   tackle has touched you. If it still feels free, the next knob is START_BONUS (0.10) in
   nfl2k5_pass_protection.py — lower it to 0.05 for even less head start.

   W2 — I37, CPU offence.
   Screen: Play Now, user controls the defence, CPU offence (any two even teams; the stream used Bengals).
   Steps: play one half of CPU offence with a normal four-man rush and cover-2/man. Count: check-downs to the
   flat on first and second down, throws past the sticks, and the CPU's completion percentage.
   Expected now: the CPU QB looks 0.28-0.45 downfield instead of dumping to the flat, commits to the read in
   about 1 s, and completes intermediate throws; on beta 81 he dumped off or held the ball and took sacks.
   If he now throws too many interceptions, raise DWELL_Y in nfl2k5_cpu_passer_iq.py (the first element) or
   raise the db_ball_play throttle back towards 1.0.

   W3 — I46 clean-pocket scramble.
   Screen: same game as W2, user defence.
   Steps: rush four and keep the QB's first read covered for 3 s on several dropbacks.
   Expected now: a CPU QB with a clean pocket and an open lane takes off running at least once or twice a game
   (clean_late 0.50 after 2.5 s). On beta 81 he stands in and takes the sack.

   W4 — I46 backwards juke (only after cpu_runner_vision is turned on in the recipe and a disc is built).
   Screen: Play Now, user defence, CPU offence, a Pistol or singleback outside run.
   Steps: let the CPU run outside with a defender closing from dead ahead.
   Expected: the carrier cuts away from the defender instead of juking backwards into him (the retail
   0x50C7CC front weight 1.1 is what produces the backwards juke). Without that owner on, nothing changes —
   see item 3 above.

   W5 — I31. Nothing to witness; RETAIL_LIMIT, no code in this lane.

