# Lane stream-gameplay (beta 81, 12/3) — REPORT

Branch `fix/b81-stream-gameplay`, worktree `/media/noah/b81work2/wt-stream-gameplay`, base `61f7f7008`.
Items: I37 (CPU offense / QBs too weak in played games), I38 (OL does not engage the user's pass rusher), I46
(backwards juke / wrong route at 2:09:05 / clean-pocket QB scramble), I31 (left-handed QB in SportsCenter
highlights). Timebox 10 h, started 01:51 EST.

## What changed

| item | owner (module) | change | commit |
|---|---|---|---|
| I37 | `nfl2k5_cpu_qb_reads.py` | zone windows `ZONE_Y = (0.05, 0, -0.05, -0.28, -0.45)` (retail `-0.10, -0.20`), tier thresholds `TIER_THRESHOLD_Y = (0.58, 0.62, 0.68, 0.70)`: a receiver further downfield still counts as the read, so the QB stops checking down to the flat on every snap | `c78642450` |
| I37 | `nfl2k5_cpu_passer_iq.py` | dwell curve `DWELL_Y = (1.0, 0.6, 0.4, 0.25, 0.16)` s (retail `2.0, 1.0, 0.5, 0.4, 0.2`): a starter commits to a read instead of holding the ball | `c78642450` |
| I37 | `nfl2k5_db_ball_play.py` (+ `.S`) | coverage throttle `0x3f800000` -> `0x3f6b851f` (1.0 -> 0.92), so defenders' ball reaction is not instant | `c78642450` |
| I37/I46 | all of the above plus `nfl2k5_cpu_scrambles.py`, `nfl2k5_pass_protection.py` | **in-place upgrade** of installs made by earlier releases (beta 80 / preview discs) instead of refusing: `apply()` recognizes the older revision and rewrites only the moved bytes | `7b6c9d490`, `4e5830f8b` |
| I38 | `nfl2k5_pass_protection.py` | the pass start roll at `0x230320` gave the rusher a **0.25 s head start** (`fadd dword ptr [0x4E696C]`, operand at `0x230398`); it now points at the owner's own `k_min` float **0.10**, so the rusher has to beat the tackle on ratings and leverage and the existing shed delay (0.10..1.80 s) then decides how long the block holds. Retail `0x4E696C` untouched (the sim normaliser reads it); run plays keep `0x23034F` | `868fae740`, `5ef77c0f7` |
| I46 juke | `nfl2k5_runner_vision.py` | `DEFENDER_BEARING` front weight 1.1 -> 0.0 (the "push from a man dead ahead" that produced the backwards juke), 45-degree weight keeps the full sidestep | `c78642450` |
| I46 scramble | `nfl2k5_cpu_scrambles.py` (+ `.S`) | `clean_late` 0.50 after 2.5 s of clean pocket: a QB who has time and an open lane runs instead of standing in | `c78642450` |
| I31 | — | **RETAIL_LIMIT**, no code: the highlight is one of 97 pre-recorded streams, no handedness check exists in the playback path | `measure/I31_LIMIT.md` |

The reason I38 needed this and not a roster change: the earlier verdict's own warning — cutting DL agility/speed on
the roster also changes the simulated seasons (SIM_RUSHER_EDITS at `0x514E78/0x514E80`), which would invalidate the
80-season sim proof panels. This fix is played-game only.

## How it is verified

1. **Unit tests.** `57 passed, 13 subtests passed` over the touched owners:
   `test_nfl2k5_cpu_qb_reads.py test_nfl2k5_cpu_passer_iq.py test_nfl2k5_db_ball_play.py
   test_nfl2k5_runner_vision.py test_nfl2k5_cpu_scrambles.py test_nfl2k5_pass_protection.py`
   (+2 new pass-protection tests for the I38 operand and the in-place upgrade).
2. **Source integrity pins.** `python3 packaging/repin.py --check` exits 0 after `--apply` (9 pins for the changed
   modules in `providers.py`).
3. **A disc built from the branch boots.** `measure/build_after.py` copies the beta 81 disc
   (`e6f47aa0…`, the Nov-30 full build) and installs the branch's played-game owners with the repository's own
   installers, verifying each reads back:
   `sim_realism applied, cpu_qb_reads applied (zone_windows/recheck/tiers), cpu_passer_iq applied, db_ball_play
   applied, pass_protection applied, pass_start_bonus applied, cpu_scrambles applied`.
   Disc `b9f51fa3…`, XBE `9bfdfb1f…` (`measure/build_after_receipt.json`). It boots to the main menu on a private
   Xvfb with the 2K5 Edition xemu (`measure/build_witness.json`, `measure/witness/boot_main_menu.png`).
   It is **not** a Studio build: the Studio has no step that installs these played-game owners (its five in-place
   steps install only their own narrow owners), so this is the repository's installers run directly, and the
   receipt says which one wrote which bytes.
4. **`measure/verify_constants.py`** reads the owner state and the I38 operand back out of the image, so the
   constants above are checked on the disc that was played, not just in the source.
5. **Played-game measurement** — `measure/summarize.py` over drv `gs` polls (play-log ring `0xE53874`), see the
   next section.

## Played-game measurement (headless CPU vs CPU)

Method: private Xvfb, native 2K5 Edition xemu, one Play Now game per run through `measure/route_measure.py`,
polling the play log every ~5 s; `measure/summarize.py` decodes kinds 1 rush / 2 completion / 3 incompletion /
4 interception / 6 sack and per-side player codes. Pass attempts include sacks, so `sack_rate` is sacks per
dropback.

**Limit, stated up front:** the host was heavily loaded all night (load average 42-49 on 32 cores) and the
emulator keeps the game's own clock, so a run covers ~15-25 plays in 30 minutes of wall time. Every run is a
*truncated* game — the score shown is the score at the cutoff, not a final score (three before runs were still
0-0 when they ended, two after runs had scored) — and the samples below are
small. They are reported with their n, and they are directional evidence, not proof; the deterministic evidence
for these items is items 1-4 above.

| | before (3 runs, 90 min) | after (4 runs, 120 min) |
|---|---|---|
| plays run (both sides) | 26 | 61 |
| dropbacks (`att`) | 18 | 35 |
| completions / att | 8 / 18 (44.4%) | 18 / 35 (51.4%) |
| sacks | 2 (10.0% of 20 dropbacks) | 5 (12.5% of 40) |
| interceptions | 2 | 2 |
| pass yards / ypa | 83 / 4.61 | 282 / 8.06 |
| pass yards per play | 3.2 | 4.6 |
| rush plays / yards per rush | 8 / 1.75 | 26 / 4.46 |
| points on the board at the cutoff | none (0-0 in all three) | after3 7-0, after4 3-7, after1-2 0-0 |

Per side in the after arm: the home QB went 10/19 for 169 yards (8.9 ypa) and was sacked once; the away QB
8/16 for 113 (7.1 ypa) and was sacked four times. In the before arm no side passed for more than 46 yards and
neither reached 2.0 yards a carry.

Read it honestly:

* **I37 (CPU offense weak):** the direction is what the fix predicts — completions 44% -> 51%, ypa 4.6 -> 8.1, pass
  yards per play 3.2 -> 4.6, rushes 1.75 -> 4.5 yards a carry, and points only appear in the after arm — but at 35
  dropbacks nothing is statistically separable. Fisher exact: completions 8/18 vs 18/35 p = 0.773 (in
  `I37_games.json`). This is support, not proof; the deterministic evidence is the constant read-back (item 3).
* **I38 (sacks too easy):** the played-game sack counts do **not** separate the arms — 2/20 vs 5/40 dropbacks,
  Fisher exact p = 1.0 (in `I38_engage.json`), and the after arm's rate is if anything slightly higher, which fits
  a QB who now holds the ball for a deeper read. That is not a null result for the fix, it is the wrong instrument:
  the report is about a **user** rushing the passer and never being engaged. A CPU-vs-CPU harness has no user, so it
  can only show the CPU-side analogue (a rusher given 0.10 s instead of 0.25 s of free run before the block starts),
  which is what the deterministic checks pin down: `measure/build_after_receipt.json` shows every owner applied on
  the disc and `verify_constants` shows operand `0x230398` repointed at the owner's `k_min`. The in-game proof is
  W1 in `REVIEW_ME.txt` — Noah plays the fixed disc and rushes.
* **Load caveat:** these runs ran at load average 40-49 on 32 cores, so the emulated CPU is slow and the arms are
  not equal-length (the after runs happened to get through more game clock). Every figure above is a rate for that
  reason, and a quiet-machine rerun with the same two discs is the way to get a real sample. The scripts are
  `measure/build_after.py` and the runtime harness under `/tmp/w2` (`go_par.sh`, `route_measure.py`).

## What is not done, and why

* **I46 route (wrong route at 2:09:05)** — `measure/I46_route_2h0905.md`: no clip of that moment exists in the
  verified set (`I46_0.json` is 2:02:34, `I46_1.json` is 1:57:41), the bug list records only the timestamp, and
  there is no video copy on the machine. A route is playbook data; nothing can be fixed blind. The note lists the
  three things needed to close it.
* **I46 juke is code-complete but not shipped by beta 81.** The fix lives in `nfl2k5_runner_vision`, and the
  beta 81 recipe does not enable that owner (receipt: `cpu_runner_vision = False`, result `retail`), so the
  backwards juke Noah saw in beta 81 comes from the retail push table, not from this owner. Turning the owner on
  is a recipe change (`v10-sources-128/SOFTDRINK-build-recipe.json`: `cpu_runner_vision = True`) and a full
  rebuild — the Nov-30 full build took 6 h. It also cannot be appended to an existing disc:
  `nfl2k5_xbe_space.extend_scaleout` refuses because the owner's canonical slot would move four owners the Nov-30
  build already placed (`audible_legend`, `lineup_roles`, `injured_reserve`, `rookie_faces_hair`). Written up in
  `REVIEW_ME.txt` as a request for the next build.
* The I37/I38 measurement is small-n, as described above.

## Reviewer quick path

```
cd /media/noah/b81work2/wt-stream-gameplay
python3 -m pytest tests/mod_editor/test_nfl2k5_pass_protection.py tests/mod_editor/test_nfl2k5_cpu_qb_reads.py \
    tests/mod_editor/test_nfl2k5_cpu_passer_iq.py tests/mod_editor/test_nfl2k5_db_ball_play.py \
    tests/mod_editor/test_nfl2k5_runner_vision.py tests/mod_editor/test_nfl2k5_cpu_scrambles.py -q
python3 packaging/repin.py --check
cat measure/build_after_receipt.json measure/build_witness.json measure/I37_games.json measure/I38_engage.json
```

## Where the evidence lives

| file | what it is |
|---|---|
| `measure/I37_games.json` | every played-game run, per-side and combined pass/rush totals, no significance claim |
| `measure/I38_engage.json` | the same runs cut for sacks, with the Fisher exact p (1.0 at this n) and why the arms do not separate |
| `measure/I46_juke.json` | the juke fix, the allocation refusal that keeps it off a beta-81 disc, and the recipe change it needs |
| `measure/build_after_receipt.json` | what is on the measured disc, owner by owner, read back from the built image |
| `measure/build_witness.json` | boot witness of that disc (menu screenshot in `measure/witness/boot_main_menu.png`) |
| `measure/verify_constants.log` | constants read out of the disc: zone/tier/dwell tables, and `0x230398 -> 0x14F1A88 = 0.100` |
| `measure/repin_check.log` | `repin.py --check` after the pin commit: 0 updates |
