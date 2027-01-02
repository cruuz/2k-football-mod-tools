"""Gameplay Patches tab: the executable patches that change how the game plays, in one place.

Each toggle explains what the retail game does, what the patch changes, and what to expect.
Writing goes through mod_editor.core.mod_build so a copy carries exactly the ticked patches and
one receipt.  The throw curve tables keep their own richer editor (Throw Distance & Arc).
"""

from __future__ import annotations

from mod_editor.gui import option_texts
from mod_editor.gui.ux_text import SHUFFLE_BADGE, SHUFFLE_HELP, keep_shuffle_off, plain_error

from collections.abc import Callable
from pathlib import Path

from PyQt5.QtCore import QObject, QRunnable, Qt, QThreadPool, pyqtSignal
from mod_editor.gui.task_delivery import roomy_pool, writing  # b780 CI: 8 MiB worker stacks (macOS)
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mod_editor.gui import beta62_options as r62_ui
from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_throw_tuning as tt
from mod_editor.core import nfl2k5_depth_chart_rows as _special_rows
from mod_editor.gui.ux_text import NOT_RECOGNIZED_BADGE, NOT_RECOGNIZED_ROWS_TIP, NOT_RECOGNIZED_SUMMARY, NOT_RECOGNIZED_TIP  # b81 owner pass W1
from mod_editor.gui.ux_text import FINISHED_RELEASE_DISC, KEEP_REDSKINS_FOREIGN_TIP, NOT_TESTED, XEMU_LINE, Details, badge_words, plain_failure, show_operation_error, source_captions, suggest_copy_name, tab_title, write_caption

SOURCE_FILTER = "NFL 2K5 default.xbe or disc image (default.xbe *.xbe *.xiso *.iso *.img);;All files (*)"

PATCHES = (
    ("catch_slider", "Catching and Interception sliders decide the outcome",
     "Retail: the Catching slider barely reaches play and the Interception slider is scaled by difficulty "
     "and floored at a 10 % pick chance, which is why the forums call it broken. Patch: the catch roll is "
     "multiplied by 2 x (Human Catching + CPU Catching), the same for human and CPU receivers (goes to 200), and "
     "a defender's roll is divided by twice the "
     "Interception slider (0 = no picks, 50 = retail, 100 = double)."),
    ("accel_ramp", "Legacy acceleration ramp",
     "Retail: native movement already accelerates. Patch: adds a rating-based speed envelope "
     "to controller-driven players. This legacy profile does not apply equally to CPU players."),
    ("momentum", "Player momentum",
     "Retail: stock turning and stopping. Patch: wider turns at speed and more room to stop "
     "during ordinary running. Experimental / Unwitnessed."),
    ("momentum_contact", "Running start in contact",
     "Retail: speed and weight already affect contact. Patch: a sustained running start can give "
     "the ball carrier a small extra boost through contact. Experimental / Unwitnessed. Requires player momentum."),
    ("team_names_2026", "2026 team names and colours",
     "Retail: 2004 team names and menu colours. Patch: the 2026 names on every screen of new disc rosters "
     "(Los Angeles Chargers LAC, Las Vegas Raiders LV, Los Angeles Rams LAR, Arizona Cardinals ARI, "
     "Washington Commanders) and every team's 2026 menu colours; the game's team lookups are patched to keep "
     "finding every team, and playbook files and team art keep their names. Existing saves keep their names. "
     "EXPERIMENTAL / UNWITNESSED."),
    ("keep_washington_redskins", "Keep Washington Redskins",
     "Retail: a SOFTDRINK build renames Washington to the Commanders on the team-select and history screens, the "
     "menu colours, the field and stadium boards, the crowd, the menu helmet card, the scorebug and the booth and PA "
     "lines. Patch: this box leaves all of that at retail, so the disc keeps Washington's Redskins name, colours, "
     "logos, stadium art and commentary while every other change still applies. In a 128 MB build with the 2026 season "
     "only the name, the logos and the commentary stay old: uniforms, field art, stadium boards and menu colours are "
     "the modern ones. Needs a full disc image."),
    ("coverage_slider", "Coverage slider response (experimental)", tt.coverage_slider_patch.HELP_TEXT),
    ("scramble_tuning", "Slow-QB acceleration (experimental)", tt.scramble_tuning_patch.HELP_TEXT),
    ("chop_block_toggle", "Repair Chop Block toggle (experimental)", tt.penalties_patch.CHOP_BLOCK_HELP),
    ("flatter_deep_ball", "Flatter deep flight (experimental)",
     "EXPERIMENTAL / UNWITNESSED. Retail deep lobs use 20 yards per second. "
     "Patch: deep lobs use 25, keeping speeds through 35 yards and the selected "
     "distance curve. At 80 yards the equal-height preview is 3.20 seconds and "
     "a 13.7-yard apex. Choose one flight option and start from the original source."),
    ("all_stadiums", "All 82 Create a Team stadiums (experimental)",
     "Retail: Create a Team offers 67 stadiums. Patch: Offers all 82 existing "
     "stadiums. EXPERIMENTAL / UNWITNESSED. Added previews and game loading need "
     "testing. Team and reserve limits stay the same."),
    ("music_shuffle", "Shared music shuffle (experimental)", "Retail: Uses the original music selections. Patch: " + SHUFFLE_HELP),
    ("practice_squad_screen", "Remove incomplete Practice Squad screen", tt.practice_squad_screen_patch.HELP_TEXT),
    ("abilities", "Player abilities rules v2 (experimental)", tt.abilities_patch.HELP_TEXT),
    ("qb_spy", "QB spy for zone, man and rush (experimental)", tt.qb_spy_patch.HELP_TEXT),
    ("defensive_try", "Defensive two-point returns (experimental)", tt.defensive_try_patch.UI_TEXT),
    ("zone_drop_cap", "Initial deep-zone corner drop (experimental)", r62_ui.ZONE_HELP),
    ("draft_ai", "Realistic, unpredictable CPU drafts and free agency in franchise",
     "Retail: on the clock a CPU team takes the best raw overall among its neediest positions, and raw "
     "overall is compared across positions, so the positions whose rookies roll the highest overalls (HB, DE, "
     "T, QB) fill round 1 and the 11th-best HB goes as soon as HB is a top-three need. Patch: the pick is the "
     "prospect with the best edge over his own position's class average, times real positional value, plus "
     "the team's need order and a little noise; CPU free-agent targets are scored the same way. Kickers and "
     "punters go from round 5 on (at most one rare standout earlier in a draft), and every draft class gets a real "
     "position mix instead of the positions of the players who left, so later classes keep their quarterbacks and "
     "Create Player keeps its records."),
    ("returner_fix", "Real kick and punt returners on CPU depth charts",
     "Retail: the franchise auto depth chart never records which player had the best punt-return score; it "
     "stores the score itself as the roster slot, so the punt returner is whoever sits in slot 0 (often a QB), "
     "and the second kick returner is chosen on a stale score. Patch: returners are tracked by player over "
     "the whole roster, starters stay off the units unless nobody else is eligible, and only WR, CB, S, RB and "
     "FB can return."),
    ("progression", "NFL-shaped player development",
     "Retail: development is a hidden archetype per player driving flat aging curves (+2 or +3 from rookie "
     "year to the prime), every position ages alike, and a veteran quarterback loses skill after any season "
     "under 1,000 yards. Patch: the aging curves grow over years 1-5 by rating family and each position's "
     "archetype mix is widened so more prospects become stars or busts; each position then ages on its own "
     "NFL curve (running backs first, quarterbacks, kickers and punters last; a back with 1,200+ scrimmage "
     "yards ages a year slower); quarterbacks in their first three seasons rise or fall with their passing "
     "efficiency against the league while a veteran never drops for a down year; retirement ages follow NFL "
     "career lengths. Every other position's season-form rule is the original. Draft-day ratings are "
     "unchanged."),
    ("team_column", "TEAM column on the franchise Player Card",
     "Retail: the Player Card lists a player's stats season by season (Yr, Games, ...) but never which team a "
     "season was played for; only the card's colours show the current team, so a traded veteran's history reads "
     "as one club. Patch: a TEAM column sits next to Yr (frozen, the stats still scroll). The season in progress "
     "shows the club the player is on now; every game he plays records his club for that season, so a finished "
     "season shows the club of his last game (a trade, signing or release shows from the next game on, and a "
     "released player keeps the club he left). On the original 2004 rosters the Studio also writes the real club "
     "of every past season the roster has stats for (built-in nflverse data; a season it does not cover shows the "
     "player's own 2004 club), so this one option fills the whole column in a franchise started from the disc; the "
     "2026 SOFTDRINK roster brings its own history. Seasons played before this patch was in an older save, the folded "
     "\"pre\" row and the Total row read \"--\". Offensive linemen have no stats table in the game and stay without "
     "it. Franchise saves stay loadable either way."),
    ("kick_rules", "Modern kicking: kickoff from the 35, touchbacks to the 35, PAT from the 15, ~70-yard legs",
     "Retail kicks off from the 30 with touchbacks at the 20, snaps the extra point from the 2, and its "
     "field-goal tables top out near 60 yards for a 99 kicker on a perfect meter. Patch: kickoff spot 35, "
     "touchback 35 (2026 rule), PAT snapped from the 15 (two-point tries stay at the 2), and the meter and kicker "
     "curves re-spaced as a scale so a 99 leg reaches 65-69 yards while mid-power kickers gain 2-3. "
     "Kickoff and return formations follow the ball; onside and safety kicks are untouched. In games you play, "
     "the CPU reads its kicker's real range for fourth-down decisions (up to about 60 yards) and tries long field "
     "goals instead of punting from 50 to 61 yards. CPU kickers aim with two thirds of their original "
     "error, so they make modern extra points and mid-range field goals about as often as NFL kickers; your own "
     "kicks are unchanged. With Simulated season realism, simulated games use the same kickoff spot, touchback "
     "and extra point spot."),
    ("dynamic_kickoff", "Dynamic kickoff: nobody moves until the ball comes down, landing zone, CPU kicks and touchbacks (disc images only, experimental)",
     "Retail: on a kickoff everyone sprints at the kick, the ball is kicked wherever the CPU meter lands and a returner brings "
     "most kicks out. Patch: the 2024/2025 rule. The ten coverage men and nine setup blockers hold still until the ball touches the "
     "ground or a player (the kicker and the two returners are free); first contact in the landing zone (goal line to the 20) then "
     "downed in the end zone puts the ball on the 20, a kick straight into the end zone is a touchback to the 35 (30 for the 2024 "
     "spot), short of the landing zone or out of bounds is the 40; the CPU kicker aims for the landing zone 72 % of the time and the "
     "CPU returner takes the touchback 65 % of the time (the 2025 NFL's rates). Your own kicks and returns stay in your hands; onside and safety kicks are "
     "untouched. Switches on the modern kick spots and the dynamic line-up with it. Held players keep an idle "
     "pose facing the kick and release on contact, a ball fielded inside the landing zone is never a touchback, and the "
     "return blockers take close assignments (drive blocks in the setup zone, a lead block from the deep non-carrier). "
     "The original 2024 rule has an in-game report; the stance and blocking corrections remain unwitnessed. Rebuild from retail."),
    ("overtime", "Modern overtime: both teams get a possession, 10 minutes with ties, playoffs to a winner",
     "Retail overtime is sudden death for the quarter length: any score ends it, even a first-possession "
     "touchdown, and the regular season ties after one period. Patch (the 2025 NFL rule): each team is "
     "guaranteed a possession unless the kicking team scores a safety; after both have possessed the leader "
     "wins or the next score wins; regular-season overtime is one 10-minute period (scaled with the quarter "
     "length) and can tie; the postseason keeps playing, including through an unfinished second possession. "
     "The franchise sim engine gets the 10-minute clock and the one-period tie; its own sudden-death rule is "
     "left as is."),
    ("camera", "Standard, Far and Broadcast cameras (experimental)",
     "Retail: Camera offers Standard, Far, Side, Iso, Blimp and Custom with the original framing and pass zoom. "
     "Patch: games and practice start with the new Standard, a closer view at the raised "
     "angle above the scorebar; Far keeps the raised, far view; both pull back less during passes. "
     "Broadcast, a new row in the game's Camera options, adds a following sideline view without changing "
     "Coach Mode. Choices last for the session. Broadcast adapts the native sideline mount; the exact "
     "coach-mode TV shots are not reproduced. EXPERIMENTAL / UNWITNESSED."),
    ("position_row", "Position on the first page of Edit Player (roster and Franchise)",
     "Retail: Create Player lets you pick a position, but Edit Player never lists it, in roster mode or in "
     "Franchise, so a position change means a new player. Patch: the Position row (the game's own picker, "
     "17 positions, ratings kept, overall recomputed from the new position) sits after Last Name on the first "
     "page of both Edit Player screens; Franchise opens the same screens. Run Depth Chart -> Auto afterwards. "
     "Unwitnessed in game."),
    ("probowl_order", "Pro Bowl Votes in football order",
     "Retail: the Pro Bowl Votes tabs run QB, HB, FB, WR, TE, C, G, T, then K and P before the defence. Patch: "
     "the tab list runs offence, defence, then K and P (one pointer list; the vote scanner reads each tab's "
     "own position, and no other screen uses the list). Unwitnessed in game."),
    ("penalties", "Penalties at NFL rates + a working Chop Block toggle",
     "Retail: every penalty slider drives a hidden curve table (a probability per block, a hazard while the ball "
     "is in flight, a grace window after the release), tuned so the default 50 flags far more holding, face masks "
     "and clipping than an NFL Sunday, the incidental face mask is still the 2004 five-yard call, and the Chop "
     "Block On/Off toggle does nothing (chop blocks follow the Clipping slider). Patch: seven curve tables are "
     "re-knotted in place so the default 50 lands near NFL 2024 per-game rates (0 still means none, 100 keeps the "
     "retail extreme), the incidental face mask becomes 15 yards, and the Chop Block toggle is wired through a "
     "10-byte stub so it really silences chop blocks (retail profiles have it Off: switch it On in Penalty "
     "Settings). The rates are ESTIMATED pending a calibration playtest; illegal formation, illegal contact and "
     "12 men do not exist in the engine. Unwitnessed in game."),
    ("uniform_choice", "Jersey choice: choice form (Controller Assign / exhibition Team Select)",
     r62_ui.UNIFORM_CHOICE_HELP),
    ("kick_laces", "Laces to the posts on field goals and PATs",
     "Retail: the holder's animation decides which way the ball faces on a place kick, and the hold clip "
     "leaves the laces toward the kicker (the kickoff tee is a code constant and already faces the posts). "
     "Patch: at the one point where every held-ball orientation path joins, a 143-byte cave in a dead routine "
     "checks that the play is live and the offence's formation is the Field Goal formation (PAT and FG; punts, "
     "kickoffs and scrimmage carries are not), then turns the ball 180 degrees about its own long axis with "
     "the game's quaternion product, so the laces face the posts through the hold and the kick. A fake field "
     "goal carries the rolled ball for that play only. Unwitnessed in game."),
    ("punter_holder", "Use the punter as the default holder",
     "Retail reads the club's saved holder for field goals, extra points and fakes. This option fills empty "
     "or inherited assignments with the first punter when building a disc roster. A player chosen in "
     "Special Teams keeps the job and appears in the build summary. Patching an older executable restores "
     "the saved holder rule. A complete disc is needed to set roster defaults."),
    ("prospect_names", "Modern draft-prospect names (disc images only)",
     "Retail: rookies and free agents are named from the 1990 US Census lists (James, Harold, Walter... Smith, "
     "Garcia, Martinez), drawn independently, so a fifth of every draft class carries a Hispanic-origin name and no "
     "class ever reads like a 2020s roster. Patch: the 485 first names and 485 surnames in the roster template's "
     "name pool become the most common names of 2015-2025 NFL players (nflverse-data, CC-BY-4.0), rewritten inside "
     "the pool's own 13,238 bytes; the 433 surnames the announcer has recorded keep their slot and their call-out, "
     "the 52 replacements (Diggs, Chubb, Kamara...) and every first name are new, and a 27-byte cave on the "
     "generator announces players with a replacement surname by jersey number instead of a wrong name. Only "
     "franchises created from the copy see it. Unwitnessed in game."),
    ("franchise_practice", "Free Practice inside Franchise", r62_ui.PRACTICE_HELP),
    ("seven_on_seven", "7-on-7 practice (experimental)",
     "Retail: Practice offers Special Move, Full Scrimmage, Offense Only and Kickoff. Patch: Practice > Scrimmage > "
     "Practice Type gains 7-On-7. Both teams use the practice book, with Trips, Spread and Ace passing sets, nine pass "
     "plays and six coverages. Eleven players still appear on each side. The offensive line uses normal pass blocks; "
     "three defensive linemen wait at normal line positions. One defensive end is assigned a four-second delay before "
     "rushing. Power Pocket stays your choice; turn it Off to test the delayed rush. Needs a disc image. "
     "EXPERIMENTAL / UNWITNESSED: huddle break, repeated snaps and the actual delay still need a play test."),
    ("player_star", "Team-colour star under the players you tag",
     "Retail: the game draws a coloured circle under the player a controller is driving and nothing under anyone else. "
     "Patch: every player you tag under Names, Numbers & Faces (Star) gets a five-point arrowhead star in white and his team's colour at his feet "
     "whenever he is on the field, whoever is controlling him, in games, practice and franchise, following the same HUD and "
     "coach-camera visibility as the ordinary circle, which is untouched. The tag is one bit of the roster record; existing "
     "franchise saves need tags in their own roster. A disc patched with the beta-58 version of this (which never drew) "
     "is upgraded when rebuilt. Unwitnessed in game."),
    ("position_pools", "Merged positions with one Linebackers group (experimental)",
     "Retail: separate outside and inside linebacker groups. Patch: merges the "
     "defensive position pools and removes the Outside Linebackers group when "
     "all disc rosters contain no outside linebackers. Fullbacks remains. "
     "Custom players keep their group. For existing saves, enable Keep Outside "
     "Linebackers in Build. EXPERIMENTAL / UNWITNESSED."),
    ("depth_roles", "X / Z / SLWR receivers and nickel / dime corners (disc images only)",
     "Retail playbooks have no slot receiver: the inside man of a three-wide set is the #1 receiver in 196 formations, "
     "the #2 in 115, the #3 in 100. Patch: every personnel group is rewritten so the innermost receiver is the third "
     "receiver on your depth chart (SLWR) with X and Z outside, and nickel / dime sets use your third and fourth "
     "corners inside (retail already did for 66 of 71 and 36 of 38 sets). Twelve shared groups whose formations "
     "disagree by more than two yards, bunch sets and special teams keep their retail assignments and are listed in "
     "the build report. Changes who lines up, not how they play: Advanced. No new depth-chart rows yet. Unwitnessed in game."),
    ("depth_chart_rows", "SPECIAL: 13 rows and complete player names (experimental)",
     _special_rows.HELP_TEXT),  # b780 hunt5: what each SPECIAL row does, row by row
    ("practice_squad", "Reserve save compatibility: 53 active + 12 existing reserves",
     "Retail: franchise rosters have no practice-squad phase. Patch: preserves existing reserves, contracts and save "
     "storage, with reserve moves available in Studio's save tools. Final cuts release players to free agency. "
     "This is the save layer under the practice squads: 12 reserves on the game's own roster size, 16 plus an "
     "eligible international 17th on the SOFTDRINK roster capacity (128 MB). The computer's squads are filled by "
     "the 2026 franchise economy; your club's squad is never filled for you. Not yet confirmed in the running game."),
    ("xbe_space", "Extra patch space (experimental, unwitnessed)",
     "Retail: patches have no spare room for larger changes. Patch: adds room for "
     "experimental features. Needs a disc boot check before regular use."),
    ("kickoff_relocated", "Kickoff in extra space (experimental, unwitnessed)",
     "Retail: the extra patch space is unused. Patch: moves the dynamic kickoff "
     "there with the same settings. Check that both teams still line up, hold "
     "until contact and return normally. Unwitnessed in game."),
    ("helmet_finish", "Helmet finish",
     "Retail: every helmet shell takes one shared reflection weight from the native material refresh (xevan: "
     "all helmets share the same reflection texture), so every helmet is glossy. Patch: Matte redirects the "
     "three shell branches of that refresh to its zero-reflection store in both LODs; no cave, texture or "
     "package refit, and Glossy on a Matte input restores the retail bytes. ADVANCED / UNWITNESSED: rebuild "
     "and compare at noon, night, rain and snow."),
    ("screen_timing", "Screen pass timing (EXPERIMENTAL / UNWITNESSED)",
     "Retail: some screens already tell linemen to hold, release and block. "
     "Patch: A changes half-second holds to 0.8 seconds; B changes nominal "
     "ten-yard QB drops to seven; C sets an explicit 0.6-second pass delay; "
     "D combines them. Screens without the full release sequence are listed "
     "and left alone. These are experiments, not measured improvements. "
     "Requires a disc image and paired play tests."),
    ('music_policy', 'Use jukebox songs in menus (experimental)', "Retail: menus use the menu bank. Patch: menus use the 59 jukebox recordings in the game's random order. The 7 menu tracks are not included yet. Twelve jukebox tracks are spoken outtakes."),
    ('music_unlock', 'Make every music collection available (experimental)', 'Retail: collections need Crib purchases. Patch: every collection is available without spending credits or setting purchase bits.'),
    ('music_userlist', 'Use jukebox songs instead of user playlists (experimental)', "Retail: UserList follows the user's disc or HDD playlist. Patch: UserList uses the 59-song jukebox bank instead. Requires jukebox menus."),
    ("scorebug", "Experimental ESPN scorebar", r62_ui.SCOREBUG_HELP),
    ("scorebug_runtime", "ESPN Monday Night Football 2026 scorebug (experimental)",
     r62_ui.SCOREBUG_RUNTIME_HELP),
    ("guardian_cap", "Guardian caps on helmet C (experimental)",
     "Retail: Helmet C has its normal hard-shell look. Patch: Every player wearing "
     "helmet C shows a guardian cap. Helmet C's normal look is replaced while this is on. "
     "Only Detroit's current away uniform gets the neutral gray cap artwork. "
     "Other uniforms keep their current artwork. This affects C wearers in practice "
     "and games alike. It does not add a separate player choice or put caps on everyone "
     "in practice. Appearance and shine still need an in-game check. EXPERIMENTAL / UNWITNESSED."),
    ("season_cap", "128-season franchise (experimental)",
     "Retail: Franchise dates and birth dates use a fixed century. Patch: Repairs "
     "dates, weekdays, live player birth years and season labels through index 127, "
     "with the final postseason in the following year. EXPERIMENTAL / UNWITNESSED. "
     "Natural rollovers and save reloads still need testing. History keeps its existing limits."),
    ("depth_locks", "Depth chart locks: tackles, guards and returners stay where you put them (experimental)",
     "Retail: the weekly auto-depth ranks tackles and guards by rating, so the better RT slides over to LT, and it rewrites "
     "KR and PR every week. Patch: moving a player on the depth chart, or confirming a returner, locks that choice in the "
     "player's record and the weekly sort keeps it. Unlock from the Rosters tab. No new screen or button. Unwitnessed in game."),
    ("espn25_plan", "NFL Moments setup and rosters (experimental)",
     "Retail uses 25 moments and shared historic teams. Patch applies your saved NFL Moments setup and roster edits. "
     "Extra moments remain unavailable. Experimental and unwitnessed."),
    ("espn25_rosters", "Historic moments: real rosters", tt.espn25_rosters_patch.HELP_TEXT),
)
# Rows that are informational here: their page action opens the page that authors the content, and they
# never pass a Boolean through the BuildPlan (the field is a plan path chosen on Rosters / Build).
from mod_editor.core import nfl2k5_weather as weather
from mod_editor.core import nfl2k5_weather_haze as haze
PATCHES += (("load_user_team_guard", tt.load_user_team_guard_patch.BUILD_CAPTION, tt.load_user_team_guard_patch.HELP_TEXT),
            ("weather_plan", weather.BUILD_CAPTION, weather.HELP_TEXT),
            ("weather_haze", haze.BUILD_CAPTION, haze.HELP_TEXT),
            ("cpu_scrambles", tt.cpu_scrambles_patch.BUILD_CAPTION, tt.cpu_scrambles_patch.HELP_TEXT))
INFORMATIONAL = {"espn25_plan", "weather_plan", "cpu_scrambles"}


class _Signals(QObject):
    progress = pyqtSignal(str)
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)


class _Task(QRunnable):
    def __init__(self, operation: Callable[[Callable[[str, int, int], None]], object]) -> None:
        super().__init__()
        self.signals = _Signals()
        self._operation = operation
        self.setAutoDelete(False)

    def run(self) -> None:
        try:
            result = self._operation(lambda msg, _a, _b: self.signals.progress.emit(msg))
        except Exception as exc:  # noqa: BLE001
            self.signals.failed.emit(plain_error(exc))
        else:
            self.signals.finished.emit(result)


if not mod_build.SEVEN_ON_SEVEN_RELEASED:
    PATCHES = tuple(entry for entry in PATCHES if entry[0] != "seven_on_seven")

# What each toggle is called on screen (the same words as the Build tab), a one-line helper, and
# the qualifier badge that must stay visible outside Details (E4 / M12).
LABELS: dict[str, tuple[str, str, str]] = {
    "helmet_finish": ("Helmet finish", "Both helmet LODs; game appearance needs a witness.", "ADVANCED / UNWITNESSED"),
    "screen_timing": ("Screen pass timing (experimental)",
                      "A: longer holds; B: shorter QB drops; C: explicit pass delay; D: all three. UNWITNESSED.", NOT_TESTED),
    "guardian_cap": ("Guardian caps on helmet C (experimental)",
                     "Every player wearing helmet C shows a guardian cap. "
                     "Helmet C's normal look is replaced while this is on. "
                     "Neutral gray artwork is for Detroit current away only.", NOT_TESTED),
    "xbe_space": ("Extra patch space (experimental)", "Needs a disc boot check before regular use.", NOT_TESTED),
    "kickoff_relocated": ("Kickoff in extra space (experimental)", "Check lineup, hold until contact and returns.", NOT_TESTED),
    "season_cap": ("128-season franchise (experimental)",
                   "Dates, weekdays, birth years and labels repaired through index 127; untested in game.", NOT_TESTED),
    "catch_slider": ("Fix Catching & Interception sliders", "Catching controls drops; Interception controls picks.", ""),
    "accel_ramp": ("Legacy acceleration ramp", "A separate rating-based envelope for controller-driven players.", ""),
    "draft_ai": ("Smarter Franchise drafts & free agency", "Changes CPU decisions; Fantasy Draft is separate.", ""),
    "returner_fix": ("Fix CPU kick & punt returners", "Changes automatic depth-chart selection.", ""),
    "progression": ("Change player growth & decline", "NFL career arcs by position: backs fade early, quarterbacks last; young QBs rise or fall on their play.", ""),
    "team_column": ("Show each season's team on the Player Card", "TEAM column; fills past seasons with real teams on the original rosters.", ""),
    "kick_rules": ("Modern kick spots & kicking power", "Kickoff: 35 · touchback: 35 · PAT snap: 15.", ""),
    "dynamic_kickoff": ("Dynamic kickoff: ready stance and close blocks", "Nobody moves until the ball comes down; landing zone; the CPU kicks to it. "
                        "Held players keep an idle pose facing the kick; return blockers take close assignments.", NOT_TESTED),
    "overtime": ("Modern overtime rules", "Both teams get a possession; regular-season ties remain.", ""),
    "camera": ("Standard, Far and Broadcast cameras", "The new Standard (closer, raised angle) starts each game; Far keeps the far view; Broadcast is a new Camera row with a following sideline view; choices last for the session.", NOT_TESTED),
    "position_row": ("Change position in Edit Player", "In-game: use Depth Chart → Auto afterward.", NOT_TESTED),
    "probowl_order": ("Pro Bowl Votes: offense, defense, kickers", "The tabs run offence, defence, then K and P.", NOT_TESTED),
    "penalties": ("Adjusted penalty rates (experimental)", "Estimated rates; includes the Chop Block toggle fix.", NOT_TESTED),
    "uniform_choice": (
        "Jersey choice: choice form (Controller Assign / exhibition Team Select)",
        "Choice form only here. Build also offers a fixed rule. Preview art shows era only.",
        "Not seen in the game yet"),
    "kick_laces": ("Laces face the posts on kicks", "On field goals and PATs the held ball is turned so the laces face the posts.", NOT_TESTED),
    "punter_holder": ("Use the punter as the default holder", "Fills empty and inherited assignments in the disc roster. The player you choose in Special Teams holds the ball.", ""),
    "prospect_names": ("Modern draft-prospect names", "New franchises only; some new surnames are announced by number.", "New franchises only"),
    "franchise_practice": ("Practice below Schedule in Franchise", r62_ui.PRACTICE_HELP, NOT_TESTED),
    "seven_on_seven": ("7-on-7 practice (experimental)", "Retail line positions with passing sets and a delayed end rush. UNWITNESSED.", NOT_TESTED),
    "player_star": ("Show a star under selected players", "Select players under Names, Numbers & Faces; every tagged player on the field gets a star in white and his team's colour.", NOT_TESTED),
    "depth_roles": ("X / Z / SLWR receivers and nickel / dime corners", "Changes who lines up in every playbook, not how they play.", NOT_TESTED),
    "depth_chart_rows": ("SPECIAL: 13 rows and complete player names (experimental)",
                         "All 13 SPECIAL roles on one screen, with complete player names; offense and defense keep eleven rows.", NOT_TESTED),
    "edge_rename": ("Call defensive ends EDGE", "Rosters, depth charts, the draft, the formation editor, the scorebug legend and the position badge say EDGE.", ""),
    "scheme_labels": ("Use scheme-specific depth-chart names", "4-3: SAM, MIKE, WILL; 3-4: EDGE, MIKE, WILL, NT.", ""),
    "weather_plan": (weather.BUILD_CAPTION, weather.HELP_TEXT, "EXPERIMENTAL / UNWITNESSED"),
    "weather_haze": (haze.BUILD_CAPTION, haze.HELP_TEXT, "EXPERIMENTAL / UNWITNESSED"),
    "cpu_scrambles": (tt.cpu_scrambles_patch.BUILD_CAPTION, tt.cpu_scrambles_patch.HELP_TEXT, "EXPERIMENTAL / UNWITNESSED"),
    "espn25_plan": ("NFL Moments setup and rosters (experimental)",
                    "Author and save the plan on Rosters > NFL Moments; tick it on Build. This row only opens that page.", NOT_TESTED),
}

# BuildPlan fields that are profile names rather than booleans: the value a ticked box writes
STRING_TOGGLES = {"music_policy": "jukebox_menus", "penalties": "nfl", "prospect_names": "modern", "uniform_choice": "choice"}
# toggles whose other half lives in pack 0: a bare default.xbe cannot take them
NEEDS_IMAGE = {"camera", "seven_on_seven", "music_shuffle", "practice_squad_screen", "abilities", "qb_spy", "season_cap", "calendar_engine", "coverage_slider", "scramble_tuning", "team_names_2026", "all_stadiums", "momentum", "momentum_contact", "defensive_try", "zone_drop_cap", "scorebug", "scorebug_runtime", "screen_timing", "guardian_cap", "xbe_space", "kickoff_relocated", "prospect_names", "depth_roles", "dynamic_kickoff", "depth_chart_rows"}

PATCHES = (*PATCHES, *r62_ui.OPTIONS)
NEEDS_IMAGE.update(r62_ui.KEYS)
NEEDS_IMAGE.add("position_pools")
NEEDS_IMAGE.add("keep_washington_redskins")  # b81 W4: the keep-Redskins box reads team names and XBE pointers from the image
NEEDS_IMAGE.update(("espn25_plan", "weather_plan", "cpu_scrambles"))
NEEDS_IMAGE.add("espn25_rosters")

TEXT_PATCHES = (
    ("edge_rename", "Rename DE to EDGE everywhere",
     "Retail calls the position DE / Defensive End in rosters, depth charts, the draft, the formation "
     "editor and the scorebug legend. Patch: every one of those strings reads EDGE (the executable's six "
     "position tables plus the disc's own text spans), so the game speaks modern NFL. Formation slots "
     "LDE/RDE show EDGE; abbreviation fields keep four letters."),
    ("scheme_labels", "Depth-chart positions by scheme (MIKE / SAM / WILL, EDGE, NT)",
     "Retail labels every linebacker slot ILB / ROLB / LOLB and every 3-4 lineman DT / DE. Patch: the 4-3 depth "
     "chart reads SAM, MIKE, WILL; the 3-4 chart reads EDGE for the outside backers, MIKE and WILL inside, NT in "
     "the middle. Labels only (each scheme has its own slot records); who fills a slot is unchanged."),
)


# BuildPlan fields that are strings: the value a ticked box writes


class GameplayPatchesPanel(QWidget):
    """A page of executable/text toggles written through mod_build.

    ``patches`` chooses which toggles the page shows (``PATCHES`` for gameplay, ``TEXT_PATCHES`` for
    the EDGE rename); each key must be a BuildPlan field and an ``inspect`` state key.
    """

    open_weather = pyqtSignal()
    open_anniversary = pyqtSignal()   # the ESPN Anniversary row's page action: open Rosters > ESPN Anniversary

    def __init__(self, facade: object | None = None, parent: QWidget | None = None, *,
                 patches: tuple[tuple[str, str, str], ...] = PATCHES,
                 title: str = "Game Fixes",
                 intro: str = "Select fixes and write one copy. For presets and other changes, use Build & Share.",
                 target_suffix: str = "gameplay patched") -> None:
        super().__init__(parent)
        self._facade = facade
        self._pool = roomy_pool(QThreadPool(self))
        self._task: _Task | None = None
        self._state: dict[str, object] | None = None
        # b780 studio1: the 64 MB target locks options on Build; the link hands this page the same lock (key -> tooltip, badge)
        self.memory_lock_for = None
        self._memory_mirror: dict[str, tuple] = {}
        self.checks: dict[str, QCheckBox] = {}
        self._patches = tuple(patches)
        self._title = title
        self._intro = intro
        self._target_suffix = target_suffix
        self._reading = False
        self._target_generated = False
        self._build_ui()
        self._refresh()

    # ------------------------------------------------------------- the open-disc hook
    def begin_reading(self, source: Path | str) -> None:
        self._reading = True
        self.source_field.setText(str(source))
        self.source_status.setText("Reading disc…")
        self._refresh()

    def reading_failed(self, message: str) -> None:
        self._reading = False
        self.source_status.setText(plain_failure("read this disc", message))
        self._refresh()

    def suggest_target(self) -> None:
        source = self.source_field.text().strip()
        if not source or not tt.is_disc_image(source):
            return
        if self.target_field.text().strip() and not self._target_generated:
            return
        self.target_field.setText(suggest_copy_name(source, suffix=self._target_suffix))
        self._target_generated = True

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(12)
        title = QLabel(self._title)
        title.setObjectName("throwTitle")
        root.addWidget(title)
        intro = QLabel(self._intro + " The source is never changed. " + XEMU_LINE)
        intro.setObjectName("throwMuted")
        intro.setWordWrap(True)
        root.addWidget(intro)
        src = QHBoxLayout()
        self.source_caption = QLabel("Game disc (.iso)")
        src.addWidget(self.source_caption)
        self.source_field = QLineEdit()
        self.source_field.setReadOnly(True)
        self.source_field.setPlaceholderText("Filled in when you open a disc (top right), or choose a disc / default.xbe here")
        src.addWidget(self.source_field, 1)
        self.source_button = QPushButton("Choose…")
        self.source_button.clicked.connect(self._choose_source)
        src.addWidget(self.source_button)
        root.addLayout(src)
        self.source_status = QLabel("Open your game disc (top right), or choose a disc / default.xbe here, to read which changes it already carries.")
        self.source_status.setObjectName("throwMuted")
        self.source_status.setWordWrap(True)
        root.addWidget(self.source_status)
        self.badges: dict[str, QLabel] = {}
        self._helpers: dict[str, QLabel] = {}
        self._static_badges: dict[str, str] = {}
        list_box = QGroupBox("Changes")
        lb = QVBoxLayout(list_box)
        lb.setSpacing(8)
        for key, label, explanation in self._patches:
            short, helper, badge = LABELS.get(key, (label, "", ""))
            if key in ("momentum", "momentum_contact", "defensive_try", "zone_drop_cap"):
                badge = "EXPERIMENTAL / UNWITNESSED"
                helper = explanation if key == "defensive_try" else "Select a level in Build or here; rebuild from the supported source." if key == "momentum" else ""
            short, badge, helper, explanation = option_texts.row_text(key, short, helper or explanation, badge, explanation)
            row = QWidget()
            rl = QVBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 2)
            rl.setSpacing(1)
            head = QHBoxLayout()
            head.setSpacing(8)
            check: QCheckBox | None = None
            if key in INFORMATIONAL:
                caption = QLabel(tab_title(short))
                caption.setAccessibleDescription(helper or label)
                head.addWidget(caption)
                if key == "cpu_scrambles":
                    self.cpu_scrambles_level = QComboBox()
                    self.cpu_scrambles_level.addItem("Original game", "retail")
                    self.cpu_scrambles_level.addItem("Modern", "modern")
                    self.cpu_scrambles_level.setAccessibleName(option_texts.CPU_SCRAMBLES_LABEL)
                    self.cpu_scrambles_level.setToolTip(option_texts.CPU_SCRAMBLES_HELP)
                    self.cpu_scrambles_level.currentIndexChanged.connect(lambda _i: self._refresh())
                    head.addWidget(self.cpu_scrambles_level)
                elif key == "weather_plan":
                    self.weather_editor_button = QPushButton("Weather editor…")
                    self.weather_editor_button.setToolTip(helper)
                    self.weather_editor_button.clicked.connect(self._open_weather_editor)
                    head.addWidget(self.weather_editor_button)
                else:
                    self.anniversary_button = QPushButton("Open Rosters > NFL Moments")
                    self.anniversary_button.setToolTip(helper)
                    self.anniversary_button.clicked.connect(self.open_anniversary.emit)
                    head.addWidget(self.anniversary_button)
            else:
                check = QCheckBox(tab_title(short))
                check.setAccessibleDescription(helper or label)
                check.setToolTip(helper or label)
                check.toggled.connect(lambda _c: self._refresh())
                head.addWidget(check)
            if key == "cpu_money_downs":
                self.cpu_money_downs_level = QComboBox()
                for text, value in r62_ui.LEVELS["cpu_money_downs"]:
                    self.cpu_money_downs_level.addItem(text, value)
                self.cpu_money_downs_level.setAccessibleName("CPU fourth downs, two-point tries and overtime level")
                self.cpu_money_downs_level.currentIndexChanged.connect(self._money_downs_changed)
                check.toggled.connect(self._money_downs_toggled)
                head.addWidget(self.cpu_money_downs_level)
            if key == "decided_clock":
                self.decided_clock_margin = QComboBox()
                self.decided_clock_seconds = QComboBox()
                for value in tt.decided_clock_patch.MARGINS:
                    self.decided_clock_margin.addItem(f"{value} points", value)
                for value in tt.decided_clock_patch.SECONDS:
                    self.decided_clock_seconds.addItem(f"{value} seconds", value)
                for widget, title, default in (
                    (self.decided_clock_margin, "Leading possession: minimum lead", 17),
                    (self.decided_clock_seconds, "Remaining game time: at most", 60),
                ):
                    head.addWidget(QLabel(title))
                    head.addWidget(widget)
                    widget.setAccessibleName(title)
                    widget.setToolTip(option_texts.helper_of("decided_clock", tt.decided_clock_patch.HELP_TEXT))
                    widget.setCurrentIndex(widget.findData(default))
                    widget.currentIndexChanged.connect(lambda _index: self._refresh())
            if key == "accelerated_clock":
                self.accelerated_clock_minimum = QComboBox()
                for seconds in tt.accelerated_clock_patch.MINIMUM_SECONDS:
                    self.accelerated_clock_minimum.addItem(f"{seconds} s", seconds)
                self.accelerated_clock_minimum.setCurrentIndex(self.accelerated_clock_minimum.findData(20))
                self.accelerated_clock_minimum.setAccessibleName("Minimum Play Clock Time")
                self.accelerated_clock_minimum.setToolTip("The play clock counts down quickly to this value after the play call. When the "
                                                          "computer takes the snap it stops at 15 or higher, because it needs that time.")
                self.accelerated_clock_minimum.currentIndexChanged.connect(lambda _i: self._refresh())
                head.addWidget(QLabel("Minimum Play Clock Time"))
                head.addWidget(self.accelerated_clock_minimum)
            if key == "momentum_collisions":
                self.momentum_collision_level = QComboBox()
                for text, value in (("Retail (0)", 0), ("Light (25)", 25), ("Medium (50)", 50), ("Heavy (100)", 100)):
                    self.momentum_collision_level.addItem(text, value)
                self._collision_last_positive = 50
                self.momentum_collision_level.currentIndexChanged.connect(self._collision_changed)
                check.toggled.connect(self._momentum_toggled)
                head.addWidget(self.momentum_collision_level)
            if key == "guardian_overlay":
                self.guardian_everyone_practice_check = QCheckBox("Caps for everyone in practice")
                self.guardian_everyone_practice_check.setChecked(True)
                self.guardian_everyone_practice_check.toggled.connect(self._refresh)
                head.addWidget(self.guardian_everyone_practice_check)
            if key == "my_career":
                self.my_career_setup_field = QLineEdit()
                self.my_career_setup_field.setPlaceholderText("Optional: legacy MyCareer.json (leave empty to create MyPlayer in the game)")
                self.my_career_setup_field.textChanged.connect(self._refresh)
                head.addWidget(self.my_career_setup_field)
                button = QPushButton("Choose setup...")
                button.clicked.connect(self._choose_my_career_setup)
                head.addWidget(button)
            if key == "momentum":
                self.momentum_level = QComboBox()
                for text, value in (("Retail (0)", 0), ("Light (25)", 25), ("Medium (50)", 50), ("Heavy (100)", 100)):
                    self.momentum_level.addItem(text, value)
                self._momentum_last_positive = 50
                self.momentum_level.setCurrentIndex(0)
                self.momentum_level.setAccessibleName("Player momentum level")
                self.momentum_level.currentIndexChanged.connect(self._momentum_changed)
                check.toggled.connect(self._momentum_toggled)
                head.addWidget(self.momentum_level)
            if key == "helmet_finish":
                self.helmet_finish_combo = QComboBox()
                self.helmet_finish_combo.setAccessibleName("Helmet finish")
                self.helmet_finish_combo.addItem("Glossy (retail)", "glossy")
                self.helmet_finish_combo.addItem("Matte", "matte")
                self.helmet_finish_combo.currentIndexChanged.connect(
                    lambda index, box=check: box.setChecked(index == 1))
                check.toggled.connect(
                    lambda on, combo=self.helmet_finish_combo: combo.setCurrentIndex(1 if on else 0))
                head.addWidget(self.helmet_finish_combo)
            if key == "screen_timing":
                self.screen_timing_combo = QComboBox()
                self.screen_timing_combo.setAccessibleName("Screen timing experiment")
                self.screen_timing_combo.addItems(("A", "B", "C", "D"))
                self.screen_timing_combo.setCurrentText("D")
                self.screen_timing_combo.currentTextChanged.connect(self._screen_level_changed)
                head.addWidget(self.screen_timing_combo)
            badge_label = QLabel(badge_words(badge))
            badge_label.setObjectName("optionBadge")
            # Only hidden here, never shown: a label without a parent would open as a window of its own for a moment.
            if not badge:
                badge_label.hide()
            head.addWidget(badge_label)
            head.addStretch(1)
            rl.addLayout(head)
            helper_label = QLabel(helper)
            helper_label.setObjectName("throwMuted")
            helper_label.setWordWrap(True)
            helper_label.setIndent(30)
            if not helper:
                helper_label.hide()
            rl.addWidget(helper_label)
            self._helpers[key] = helper_label
            if explanation:
                more = Details("Details")
                more.add_text(explanation)
                more.setContentsMargins(30, 0, 0, 0)
                rl.addWidget(more)
            lb.addWidget(row)
            if check is not None:
                self.checks[key] = check
            self.badges[key] = badge_label
            self._static_badges[key] = badge_words(badge)
        root.addWidget(list_box)
        # b780 studio1 (Q60): the same rule table Build reads (beta62_options.REQUIRES), for the boxes this page has
        r62_ui.connect_requirements(self.checks.get, self._requirement_child_toggled, self._requirement_parent_toggled,
                                   self._requirement_parent_clicked)
        out = QHBoxLayout()
        self.target_caption = QLabel("Save disc copy as")
        out.addWidget(self.target_caption)
        self.target_field = QLineEdit()
        out.addWidget(self.target_field, 1)
        self.target_button = QPushButton("Choose…")
        self.target_button.clicked.connect(self._choose_target)
        out.addWidget(self.target_button)
        self.target_field.textEdited.connect(lambda _t: self._user_target())
        root.addLayout(out)
        actions = QHBoxLayout()
        self.write_button = QPushButton("Make disc with these changes")
        self.write_button.clicked.connect(self._write)
        actions.addWidget(self.write_button)
        actions.addStretch(1)
        root.addLayout(actions)
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)
        root.addStretch(1)

    def _user_target(self) -> None:
        self._target_generated = False
        self._refresh()

    def apply_state(self, state: dict[str, object]) -> None:
        combo = getattr(self, "screen_timing_combo", None)
        if combo is not None and state.get("container") == "xiso" and (
                state.get("screen_timing_details", {}).get("level", "D") != combo.currentText()):
            details = mod_build.inspect_screen_timing(state["path"], combo.currentText())
            state = {**state, "screen_timing": details["status"], "screen_timing_details": details}
        self._state = state
        if hasattr(self, "cpu_scrambles_level"):
            self.cpu_scrambles_level.blockSignals(True)
            self.cpu_scrambles_level.setCurrentIndex(self.cpu_scrambles_level.findData(
                "modern" if state.get("cpu_scrambles") == "applied" else "retail"))
            self.cpu_scrambles_level.blockSignals(False)
        self._reading = False
        self.source_field.setText(str(state.get("path", "")))
        is_image = state.get("container") == "xiso"
        if combo is not None:
            combo.setEnabled(is_image)
        source_caption, target_caption = source_captions(is_image)
        self.source_caption.setText(source_caption)
        self.target_caption.setText(target_caption)
        self.write_button.setText(write_caption(is_image))
        for key, _label, _e in self._patches:
            value = str(state.get(key))
            needs_image = key in NEEDS_IMAGE and not is_image
            if key in INFORMATIONAL:
                # no toggle here: the badge says whether this source can take the saved plan at all
                badge = ("Full disc required" if needs_image else NOT_RECOGNIZED_BADGE if value == "foreign"
                         else self._static_badges.get(key, ""))
                self.badges[key].setText(badge)
                self.badges[key].setVisible(bool(badge))
                continue
            check = self.checks[key]
            if key == "keep_washington_redskins":
                # b81 W4: like the Build tab's box, a disc that already keeps the Redskins shows it ticked and locked.
                enabled = value == "retail"
                check.setEnabled(enabled)
                check.setChecked(value == "applied")
                check.setToolTip("This disc already keeps Washington as the Redskins; a rebuild from it keeps them."
                                 if value == "applied" else
                                 (check.accessibleDescription() if enabled else
                                  NOT_RECOGNIZED_TIP if value != "foreign" else KEEP_REDSKINS_FOREIGN_TIP))
                self.badges[key].setText("Already installed" if value == "applied"
                                         else NOT_RECOGNIZED_BADGE if not enabled else "")
                self.badges[key].setVisible(value != "retail")
                continue
            if key == "weather_haze":
                enabled = value in ("retail", "applied")
                check.setEnabled(enabled)
                check.setChecked(value == "applied")
                check.setToolTip(option_texts.helper_of("weather_haze", haze.HELP_TEXT) if enabled else "Haze reader unavailable; choose a supported USA source")
                self.badges[key].setText(option_texts.shown_badge(key, NOT_TESTED) if enabled else NOT_RECOGNIZED_BADGE)
                continue
            if key == "helmet_finish":
                enabled = value in ("retail", "applied")
                check.setEnabled(enabled)
                self.helmet_finish_combo.setEnabled(enabled)
                check.setChecked(value == "applied")
                self.helmet_finish_combo.setCurrentIndex(1 if value == "applied" else 0)
                check.setToolTip(check.accessibleDescription() if enabled else NOT_RECOGNIZED_TIP)
                self.badges[key].setText(NOT_TESTED if enabled else NOT_RECOGNIZED_BADGE)
                self.badges[key].setVisible(True)
                continue
            upgrade = key == "position_pools" and value == "needs_fix"
            # b780 studio1: the Build tab's Needs update treatment, which this page lacked: on the released v0.8 disc these
            # read "Unknown state." or, for a legacy draft AI, a tooltip about the beta 58-60 star, and no badge.
            from mod_editor.gui.build_panel_qt import (
                KEPT_PREVIOUS, LEGACY_UPGRADE_KEYS, PREVIOUS_REBUILD_KEYS, PREVIOUS_MULTIPLE_RELEASES,
                PREVIOUS_UPGRADE_KEYS, rebuild_only_reason)
            locked_on = key in KEPT_PREVIOUS
            update = ((value == "previous" and key in PREVIOUS_UPGRADE_KEYS)
                      or (value == "legacy" and (key in LEGACY_UPGRADE_KEYS or key in ("draft_ai", "depth_locks"))))
            previous_label = "Earlier" if key in PREVIOUS_MULTIPLE_RELEASES else "Beta 79"
            rebuild = value == "previous" and key in PREVIOUS_REBUILD_KEYS
            # b780 studio1 (Q69): on a disc this release cannot build on, an in-place update is not an offer (same rule as Build)
            declined_reason = rebuild_only_reason(state) if (update or upgrade) else ""
            check.setEnabled((value == "retail" or (not declined_reason and (upgrade or (update and not locked_on))))
                             and not needs_image and key not in r62_ui.UNAVAILABLE)
            check.setChecked(locked_on and value == "previous")
            tip = {"applied": "Already installed on this source.",
                   "needs_fix": "Position pools are installed, but the CPU lineup exhaustion repair is missing. Select to upgrade.",
                   "foreign": NOT_RECOGNIZED_TIP,
                   "partial": "Only one half of this change is on the source (executable or name pool), so it can't be added here.",
                   "legacy": "An earlier version of this change is on the source (beta 58-60, which never drew the star); build from the retail disc to upgrade it.",
                   "retail": ""}.get(value, "Unknown state.")
            # a known non-retail state is the more useful message; an unreadable one (a bare XBE cannot
            # carry a playbook patch, so inspect says n/a) should say what the user needs instead
            full_disc = needs_image and value not in ("applied", "foreign", "partial", "previous", "legacy")
            if declined_reason:
                tip = "An older revision of this change is installed. " + declined_reason
            elif update:
                tip = ("An older revision of this change is installed. "
                       + ("This build brings it up to date in place, so it stays ticked." if locked_on else
                          "Select to update it to this release's revision (in place)."))
            elif rebuild:
                tip = (f"The {previous_label.lower()} version of this change is installed. This release cannot update it in place; build from "
                       "your retail game to get this release's version.")
            check.setToolTip("Full disc required (not a bare default.xbe)." if full_disc else tip)
            badge = ("Full disc required" if full_disc else
                     "Older revision: rebuild from retail" if declined_reason else
                     "Needs update" if update else
                     previous_label + " version: rebuild from retail" if rebuild else
                     {"applied": "Already installed", "foreign": NOT_RECOGNIZED_BADGE,
                      "needs_fix": "Needs CPU lineup fix",
                      "partial": "Half installed"}.get(value, self._static_badges.get(key, "")))
            self.badges[key].setText(badge)
            self.badges[key].setVisible(bool(badge))
        row_check = self.checks.get("depth_chart_rows")
        # J 12/11 (as on the Build page): a foreign dependency explains why the rows cannot be ADDED; rows the disc
        # already carries keep their own "Already installed"
        if row_check is not None and state.get("depth_chart_rows") != "applied" and any(
                state.get(k) == "foreign" for k in ("position_pools", "scheme_labels", "depth_roles")):
            row_check.setEnabled(False)
            row_check.setToolTip(NOT_RECOGNIZED_ROWS_TIP)
            self.badges["depth_chart_rows"].setText(NOT_RECOGNIZED_BADGE)
            self.badges["depth_chart_rows"].setVisible(True)
        descriptions = []
        for states, prefix in ((("applied",), "Installed changes include "),
                               (("previous", "legacy", "needs_fix"), "Earlier revisions are installed for "),
                               (("foreign", "partial"), NOT_RECOGNIZED_SUMMARY)):
            names = [option_texts.label_of(key, label) for key, label, _help in self._patches if state.get(key) in states
                     and not (state.get(key) == "foreign" and key in (state.get("own_build_parts") or ()))]   # b81: this build's own
            if names:
                descriptions.append(prefix + ", ".join(names) + ".")
        from mod_editor.gui.build_panel_qt import rebuild_only_reason
        if rebuild_only_reason(state) == FINISHED_RELEASE_DISC:      # hotfix 81.2: said first, as Build says it
            descriptions.insert(0, FINISHED_RELEASE_DISC)
        self.source_status.setText(" ".join(descriptions) or "No installed changes were identified on this source.")
        self.source_status.setToolTip("Read: " + "; ".join(f"{k}: {state.get(k)}" for k, _l, _e in self._patches))
        self.suggest_target()
        self._refresh()

    def _screen_level_changed(self, level: str) -> None:
        if self._state is not None and self._state.get("container") == "xiso":
            choices = {key: box.isChecked() for key, box in self.checks.items()}
            details = mod_build.inspect_screen_timing(self._state["path"], level)
            self.apply_state({**self._state, "screen_timing": details["status"],
                              "screen_timing_details": details})
            for key, box in self.checks.items():
                if box.isEnabled():
                    box.setChecked(choices.get(key, False))
        self._refresh()

    def plan(self) -> mod_build.BuildPlan:
        plan = mod_build.BuildPlan(
            source=self.source_field.text(), target=self.target_field.text(),
            overwrite=Path(self.target_field.text()).exists() if self.target_field.text() else False,
        )
        for key, check in self.checks.items():
            on = check.isChecked()
            if key == "helmet_finish":
                plan.helmet_finish = "matte" if on else "glossy"
            elif key == "screen_timing":
                plan.screen_timing = self.screen_timing_combo.currentText() if on else None
            elif key == "created_teams_extra":
                plan.created_teams_extra = 2 if on else 0
            elif key == "momentum_collisions":
                plan.momentum_collisions = on
                plan.momentum_collision_level = int(self.momentum_collision_level.currentData() or 50) if on else 0
            elif key == "cpu_money_downs":
                level = str(self.cpu_money_downs_level.currentData() or "modern2")
                plan.cpu_money_downs = ("modern2" if level == "retail" else level) if on else "retail"
            elif key == "accelerated_clock":
                plan.accelerated_clock = on
                plan.accelerated_clock_minimum_seconds = int(self.accelerated_clock_minimum.currentData() or 20)
            elif key == "momentum":
                plan.momentum = int(self.momentum_level.currentData() or 50) if on else 0
            elif key == "music_policy":
                plan.music_policy = "jukebox_menus" if on else "retail"
            else:
                setattr(plan, key, (STRING_TOGGLES[key] if on else "") if key in STRING_TOGGLES else on)
        if hasattr(self, "cpu_scrambles_level"):
            plan.cpu_scrambles = str(self.cpu_scrambles_level.currentData())
        if hasattr(self, "decided_clock_margin"):
            plan.decided_clock_margin = int(self.decided_clock_margin.currentData())
            plan.decided_clock_seconds = int(self.decided_clock_seconds.currentData())
        if "guardian_overlay" in self.checks:
            plan.guardian_everyone_practice = self.guardian_everyone_practice_check.isChecked()
        if "my_career" in self.checks:
            plan.my_career_setup = self.my_career_setup_field.text().strip() or None if plan.my_career else None
        if plan.flatter_deep_ball:
            plan.throw, plan.max_deep_yards = True, 80.0
            plan.arc, plan.realistic_flight, plan.arc_by_distance = 0.0, False, False
        if plan.scorebug_runtime:
            plan.scorebug = plan.xbe_space = True
        if plan.music_userlist:
            plan.music_policy = "jukebox_menus"
        if plan.depth_chart_rows:
            # the rows build on the pools, the scheme labels and the playbook roles: switch on whatever the source lacks
            state = self._state or {}
            plan.position_pools = plan.position_pools or state.get("position_pools") != "applied"
            plan.scheme_labels = plan.scheme_labels or state.get("scheme_labels") != "applied"
            plan.depth_roles = plan.depth_roles or state.get("depth_roles") != "applied"
        if getattr(self, "_momentum_legacy_disabled", False):
            plan.notes = (plan.notes + "\nlegacy_accel_ramp_disabled_by_momentum_profile=true").strip()
        return plan

    def _choose_my_career_setup(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose paired MyCareer setup", "", "MyCareer setup (*.json)")
        if path:
            self.my_career_setup_field.setText(path)

    def _apply_memory_locks(self) -> None:
        """Grey out here what Build's 64 MB target has greyed out, with Build's reason, and give it back at 128 MB exactly as it
        was. Without it a click here was recorded on the locked Build box and came back on at 128 MB."""
        provider = self.memory_lock_for
        for key, box in self.checks.items():
            info = provider(key) if provider is not None else None
            badge = self.badges.get(key)
            if info is not None:
                if key not in self._memory_mirror:
                    self._memory_mirror[key] = (box.isEnabled(), box.toolTip(),
                                                badge.text() if badge is not None else None,
                                                not badge.isHidden() if badge is not None else False)
                box.setEnabled(False)
                box.setToolTip(info[0])
                if badge is not None:
                    badge.setText(info[1])
                    badge.setVisible(bool(info[1]))
            elif key in self._memory_mirror:
                enabled, tip, text, shown = self._memory_mirror.pop(key)
                box.setEnabled(enabled)
                box.setToolTip(tip)
                if badge is not None and text is not None:
                    badge.setText(text)
                    badge.setVisible(shown)

    def _requirement_child_toggled(self, child, on):
        """Q60: a ticked child ticks the parents it needs that this page has."""
        if on:
            r62_ui.tick_parents(child, self.checks.get)
        self._refresh()

    def _requirement_parent_toggled(self, parent, on):
        """Q60: an unticked parent unticks the children that need it."""
        if not on:
            r62_ui.untick_children(parent, self.checks.get)
        self._refresh()

    def _requirement_parent_clicked(self, parent, on):
        """b780-mem1: a parent the user ticked brings its default children along."""
        if on:
            r62_ui.tick_default_children(parent, self.checks.get)

    def _money_downs_changed(self):
        level = str(self.cpu_money_downs_level.currentData() or "retail")
        check = self.checks["cpu_money_downs"]
        check.setChecked(level != "retail" and check.isEnabled())
        self._refresh()

    def _money_downs_toggled(self, on):
        combo = self.cpu_money_downs_level
        combo.blockSignals(True)
        if on and str(combo.currentData()) == "retail":
            combo.setCurrentIndex(max(0, combo.findData("modern2")))
        elif not on:
            combo.setCurrentIndex(max(0, combo.findData("retail")))
        combo.blockSignals(False)
        self._refresh()

    def _collision_changed(self):
        value = int(self.momentum_collision_level.currentData() or 0)
        if value:
            self._collision_last_positive = value
        self.checks["momentum_collisions"].setChecked(value > 0 and self.checks["momentum_collisions"].isEnabled())
        self._momentum_toggled(value > 0)

    def _momentum_toggled(self, on):
        if on and "accel_ramp" in self.checks:
            if self.checks["accel_ramp"].isChecked():
                self._momentum_legacy_disabled = True
            self.checks["accel_ramp"].setChecked(False)
        self._refresh()

    def _momentum_changed(self):
        if self.momentum_level.currentData() > 0:
            self._momentum_last_positive = int(self.momentum_level.currentData())
        legacy = self.checks.get("accel_ramp")
        if legacy is not None and legacy.isChecked():
            self._momentum_legacy_disabled = True
        level = int(self.momentum_level.currentData())
        self.checks["momentum"].setChecked(level > 0 and self.checks["momentum"].isEnabled())
        if "accel_ramp" in self.checks:
            self.checks["accel_ramp"].setChecked(False)
        self._refresh()

    def _refresh(self) -> None:
        uniform = self.checks.get("uniform_choice")
        if uniform is not None:
            source_state = (self._state or {}).get("uniform_choice")
            mode = ((self._state or {}).get("uniform_choice_mode")
                    if source_state == "applied" else "choice" if uniform.isChecked() else "")
            uniform.setText(r62_ui.uniform_choice_caption(mode))
            if source_state != "foreign":
                uniform.setToolTip(option_texts.helper_of("uniform_choice", r62_ui.UNIFORM_CHOICE_HELP))
            if source_state == "applied":
                self.badges["uniform_choice"].setText(
                    "Installed " + str(mode or "unknown form") + "; not seen in the game yet")
        if "momentum_contact" in self.checks:
            enabled = self.checks["momentum"].isChecked()
            self.checks["momentum_contact"].setEnabled(enabled and (self._state or {}).get("momentum_contact") == "retail")
            if not enabled:
                self.checks["momentum_contact"].setChecked(False)
            installed = ((self._state or {}).get("momentum_settings") or {}).get("status") == "applied"
            level = (self._state or {}).get("momentum_settings", {})
            level = level.get("momentum", 0) if isinstance(level, dict) else 0
            selected = level if installed else self._momentum_last_positive if enabled else 0
            self.momentum_level.blockSignals(True)
            if installed and self.momentum_level.findData(selected) < 0:
                self.momentum_level.addItem(f"Installed ({selected})", selected)
            self.momentum_level.setCurrentIndex(self.momentum_level.findData(selected))
            self.momentum_level.blockSignals(False)
            self.momentum_level.setEnabled(self.checks["momentum"].isEnabled())
        if "music_shuffle" in self.checks and (self._state or {}).get("music_shuffle") in (None, "retail"):
            keep_shuffle_off(self.checks["music_shuffle"])      # b81: not offered, the menus would stay silent
            self.checks["music_shuffle"].setToolTip(SHUFFLE_HELP)
            self.badges["music_shuffle"].setText(SHUFFLE_BADGE)
            self.badges["music_shuffle"].setVisible(True)
        if "music_userlist" in self.checks:
            enabled = self.checks["music_policy"].isChecked() or (self._state or {}).get("music_policy") == "applied"
            self.checks["music_userlist"].setEnabled(enabled and (self._state or {}).get("music_userlist") == "retail")
            if not enabled:
                self.checks["music_userlist"].setChecked(False)
        settings = (self._state or {}).get("momentum_settings") or {}
        if settings.get("status") in ("applied", "foreign") and getattr(self, "momentum_level", None) is not None:
            self.momentum_level.setEnabled(False)
        if settings.get("status") in ("applied", "foreign"):
            for key in ("momentum", "momentum_contact", "momentum_collisions"):
                if key in self.checks:
                    self.checks[key].setEnabled(False)
        if "cpu_money_downs" in self.checks:
            money = self.checks["cpu_money_downs"]
            installed_money = (self._state or {}).get("cpu_money_downs_settings") or None
            combo = self.cpu_money_downs_level
            combo.blockSignals(True)
            if installed_money and installed_money.get("level"):
                level = str(installed_money["level"])
                if combo.findData(level) < 0:
                    combo.addItem(f"Installed ({level})", level)
                combo.setCurrentIndex(combo.findData(level))
            elif not money.isChecked():
                combo.setCurrentIndex(max(0, combo.findData("retail")))
            combo.blockSignals(False)
            combo.setEnabled(money.isEnabled())
        if "accelerated_clock" in self.checks:
            clock = self.checks["accelerated_clock"]
            installed_clock = (self._state or {}).get("accelerated_clock_settings") or None
            combo = self.accelerated_clock_minimum
            if installed_clock and installed_clock.get("status") in ("applied", "previous"):
                clock.blockSignals(True)
                clock.setChecked(bool(installed_clock["enabled"]))
                clock.blockSignals(False)
                combo.blockSignals(True)
                combo.setCurrentIndex(combo.findData(tt.accelerated_clock_patch.offered_minimum(installed_clock["minimum_seconds"])))
                combo.blockSignals(False)
                clock.setEnabled(False)
                combo.setEnabled(False)
            else:
                combo.setEnabled(clock.isEnabled() and clock.isChecked())
        if "momentum_collisions" in self.checks:
            check = self.checks["momentum_collisions"]
            installed = settings.get("status") == "applied"
            value = settings.get("momentum_collision_level", 0) if installed else self._collision_last_positive if check.isChecked() else 0
            combo = self.momentum_collision_level
            combo.blockSignals(True)
            if combo.findData(value) < 0:
                combo.addItem(f"Installed ({value})", value)
            combo.setCurrentIndex(combo.findData(value))
            combo.blockSignals(False)
            combo.setEnabled(check.isEnabled())
        for key, reason in r62_ui.UNAVAILABLE.items():
            if key in self.checks:
                self.checks[key].setEnabled(False)
                self.checks[key].setToolTip(option_texts.helper_of(key, reason))
        if "guardian_overlay" in self.checks:
            on = self.checks["guardian_overlay"].isChecked()
            self.guardian_everyone_practice_check.setEnabled(on and self.checks["guardian_overlay"].isEnabled())
            if on and "guardian_cap" in self.checks:
                self.checks["guardian_cap"].setChecked(False)
        for key in ("coin_defer", "decided_clock", "historic_teams_quick_game", "kickoff_return_blocking", "espn25_more_moments", "k128_memory", "k128_roster_heap", "k128_early", "letter_grades", "honors_page",
                    "keep_washington_redskins"):
            if key in self.checks and (self._state or {}).get(key) == "applied":
                box = self.checks[key]
                box.blockSignals(True)
                box.setChecked(True)
                box.blockSignals(False)
                box.setEnabled(False)
        state = self._state or {}
        if "decided_clock" in self.checks:
            installed = state.get("decided_clock_settings") or {}
            cutoff = installed.get("settings") or {}
            for widget, key in ((self.decided_clock_margin, "margin"),
                                (self.decided_clock_seconds, "seconds")):
                if installed.get("status") in ("applied", "previous"):
                    widget.blockSignals(True)
                    widget.setCurrentIndex(widget.findData(cutoff[key]))
                    widget.blockSignals(False)
                widget.setEnabled(self.checks["decided_clock"].isEnabled()
                                  and self.checks["decided_clock"].isChecked()
                                  and installed.get("status") not in ("applied", "previous"))
        if hasattr(self, "cpu_scrambles_level"):
            mode = state.get("cpu_scrambles", "unknown")
            if mode == "applied":
                self.cpu_scrambles_level.blockSignals(True)
                self.cpu_scrambles_level.setCurrentIndex(self.cpu_scrambles_level.findData("modern"))
                self.cpu_scrambles_level.blockSignals(False)
            self.cpu_scrambles_level.setEnabled(state.get("container") == "xiso" and mode == "retail")
            if mode in ("applied", "foreign"):
                self.cpu_scrambles_level.setToolTip(
                    "This executable already has the patch or has incompatible instructions. "
                    "Choose a verified base disc to change CPU QB scrambles.")
            else:
                self.cpu_scrambles_level.setToolTip(option_texts.CPU_SCRAMBLES_HELP)
        if hasattr(self, "weather_editor_button"):
            self.weather_editor_button.setEnabled((self._state or {}).get("weather_plan") == "available")
        from mod_editor.studio.plan_controls import refresh_playbook_controls
        self._playbook_blockers = refresh_playbook_controls(
            self.checks, self._helpers, self._state)
        any_on = any(c.isChecked() for key, c in self.checks.items() if key not in ("helmet_finish", "weather_haze")) or self._helmet_finish_changed() or self._weather_haze_changed() or self._modern_scrambles_selected()
        configured = True   # MyCareer no longer needs a setup file: an empty field selects in-game creation
        from mod_editor.gui.build_panel_qt import rebuild_only_reason
        rebuild_only = rebuild_only_reason(self._state or {})    # b780 studio1 (Q69): said here, as Build says it, not by the engine
        self.write_button.setEnabled(configured and any_on and bool(self.source_field.text()) and bool(self.target_field.text())
                                     and self._task is None and not self._reading
                                     and not self._playbook_blockers and not rebuild_only)
        self.write_button.setToolTip(rebuild_only or " ".join(self._playbook_blockers))
        self._apply_memory_locks()

    def _choose_source(self) -> None:
        chosen, _f = QFileDialog.getOpenFileName(self, "Choose your game disc (.iso) or default.xbe", str(Path.home()), SOURCE_FILTER)
        if not chosen:
            return
        try:
            self.apply_state(mod_build.inspect(Path(chosen)))
        except Exception as exc:  # noqa: BLE001
            show_operation_error(self, "read that file", str(exc))

    def _choose_target(self) -> None:
        is_image = bool(self.source_field.text()) and tt.is_disc_image(self.source_field.text())
        chosen, _f = QFileDialog.getSaveFileName(self, "Where should the new disc go?" if is_image else "Save the patched executable as",
                                                 "ESPN NFL 2K5 (gameplay patched).xiso.iso" if is_image else "default_patched.xbe")
        if chosen:
            self.target_field.setText(chosen)
            self._target_generated = False
            self._refresh()

    def _modern_scrambles_selected(self):
        return hasattr(self, "cpu_scrambles_level") and self.cpu_scrambles_level.currentData() == "modern"

    def _weather_haze_changed(self):
        box = self.checks.get("weather_haze")
        state = (self._state or {}).get("weather_haze")
        return bool(box is not None and box.isEnabled() and state in ("retail", "applied")
                    and box.isChecked() != (state == "applied"))

    def _open_weather_editor(self):
        if self.receivers(self.open_weather):
            self.open_weather.emit()
            return
        from tools.nfl2k5_weather_editor import WeatherDialog
        dialog = WeatherDialog(self.source_field.text().strip(), self)
        dialog.saved.connect(lambda name: self.status_label.setText(
            f"Saved climate plan: {Path(name).name}. Select it on Build to include it in your disc."))
        dialog.exec()

    def _helmet_finish_changed(self) -> bool:
        """True when the chosen finish differs from what the source carries (Glossy restoration counts)."""
        combo = getattr(self, "helmet_finish_combo", None)
        state = (self._state or {}).get("helmet_finish")
        return bool(combo is not None and combo.isEnabled() and state in ("retail", "applied")
                    and combo.currentData() != ("matte" if state == "applied" else "glossy"))

    def _write(self) -> None:
        self._refresh()
        if self._playbook_blockers:
            return
        plan = self.plan()
        if not (any(check.isChecked() for key, check in self.checks.items() if key not in ("helmet_finish", "weather_haze")) or self._helmet_finish_changed() or self._weather_haze_changed() or self._modern_scrambles_selected()):
            return
        is_image = tt.is_disc_image(plan.source)
        chosen = [option_texts.label_of(key, LABELS.get(key, (label, "", ""))[0]) for key, label, _e in self._patches if key in self.checks and key not in ("helmet_finish", "weather_haze") and self.checks[key].isChecked()]
        if self._modern_scrambles_selected():
            chosen.append(option_texts.CPU_SCRAMBLES_LABEL + ": Modern")
        if self._weather_haze_changed():
            chosen.append(option_texts.label_of("weather_haze", haze.BUILD_CAPTION) if self.checks["weather_haze"].isChecked()
                          else "Original haze on dry days")
        if plan.decided_clock:
            chosen.append(f"Leading possession: {plan.decided_clock_margin} points; at most {plan.decided_clock_seconds} seconds")
        if self._helmet_finish_changed():
            chosen.append("Helmet finish: " + self.helmet_finish_combo.currentText())
        answer = QMessageBox.question(self, "Make disc with these changes?" if is_image else "Save a patched executable?",
                                      f"Source (unchanged): {plan.source}\n"
                                      + (f"Replace existing copy: {plan.target}" if plan.overwrite
                                         else f"New {'disc' if is_image else 'executable'}: {plan.target}")
                                      + "\n\nChanges: " + ", ".join(chosen)
                                      + "\n\n" + XEMU_LINE,
                                      QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer != QMessageBox.Ok:
            return
        task = _Task(writing(self, "The Game Fixes copy", lambda progress: mod_build.build(plan, progress), self._pool))
        task.signals.progress.connect(self.status_label.setText)
        task.signals.finished.connect(self._done)
        task.signals.failed.connect(self._failed)
        self._task = task
        self._refresh()
        self._pool.start(task)

    def _done(self, receipt: object) -> None:
        self._task = None
        assert isinstance(receipt, dict)
        target = Path(str(receipt.get("target")))
        from mod_editor.core.build_feedback import completion
        title, message = completion(receipt)
        self.status_label.setText(f"{title}: {target.name}. {message}")
        try:
            self.apply_state(mod_build.inspect(Path(str(receipt.get("target")))))
        except Exception:  # noqa: BLE001
            pass
        self._refresh()

    def _failed(self, message: str) -> None:
        self._task = None
        self.status_label.setText(plain_failure("write the copy", message))
        show_operation_error(self, "write the copy", message)
        self._refresh()


__all__ = ["PATCHES", "TEXT_PATCHES", "GameplayPatchesPanel"]
