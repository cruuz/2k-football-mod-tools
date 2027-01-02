"""What the option rows say to a player, in one table for the Build page and the feature pages.

The options themselves live in the core modules, whose help texts were written while each part was being made. Those
texts stay there. This table decides what a row shows: a plain name, at most two sentences, one quiet label when nobody
has seen the option in the running game yet, and everything else behind Details. It changes words only; no option, no
default and no build reads it.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from mod_editor.core import build_choices
from mod_editor.gui.ux_text import NOT_TESTED as NOT_SEEN, SHUFFLE_BADGE, badge_words as plain_badge

SEEN = ""

CPU_SCRAMBLES_LABEL = "CPU quarterbacks run"
CPU_SCRAMBLES_HELP = ("Modern: when the rush gets close, computer quarterbacks who can run do it more often. "
                      "They wait a moment after the snap first.")
COLOR_PREVIEW_NOTE = "The preview is an estimate. Wear, bumps and stripes look different in the game."


class RowText(NamedTuple):
    label: str
    badge: str
    help: str
    details: str


# key: (label, seen, help, extra sentences that open Details). A label or help of "" keeps the option's own words.
# ``seen`` is SEEN when it was watched in the running game, NOT_SEEN when it was not, or a short word of its own.
_ROWS: dict[str, tuple[str, str, str, str]] = {
    # -- how the game plays
    "accel_ramp": ("", SEEN, "The player you control builds up speed by his ratings. An older option; most people leave it off.", ""),
    "momentum": ("", NOT_SEEN, "Players take wider turns at speed and need more room to stop.", ""),
    "momentum_contact": ("", NOT_SEEN,
                         "A running start counts when two players meet. Needs Player momentum.", ""),
    "momentum_collisions": ("", NOT_SEEN,
                            "A heavy, fast ball carrier gets a small bonus when a defender meets him. Ratings still matter most.", ""),
    "defensive_try": ("", NOT_SEEN,
                      "The defense can run back a turnover on an extra point or two-point try for 2 points. "
                      "The box score and season stats count it.",
                      "A safety on a try is worth 1 point. A game you save in the middle does not keep these counts."),
    "zone_drop_cap": ("", NOT_SEEN,
                      "Corners in a deep zone drop back first instead of turning and running at the snap.", ""),
    "coverage_slider": ("", NOT_SEEN,
                        "At 0 the Coverage slider gives defenders no help reacting to the ball, at 50 as much as in the "
                        "original game and at 100 twice as much. It does not change interception chances.", ""),
    "scramble_tuning": ("", NOT_SEEN,
                        "Quarterbacks with a Speed of 60 or lower pick up speed more slowly when they run; their top speed stays the same. "
                        "Your own quarterback can break one tackle past the line when he runs on a pass play.", ""),
    "flatter_deep_ball": ("", NOT_SEEN,
                          "Throws beyond 35 yards fly lower and arrive sooner. Shorter throws do not change.", ""),
    "chop_block_toggle": ("", NOT_SEEN,
                          "Turning Chop Block off in the penalty settings really turns the penalty off. "
                          "The original game ignored that setting.", ""),
    "abilities": ("", NOT_SEEN,
                  "Star players can have special moves and charge-ups that others don't. "
                  "Choose who has what on Rosters, Abilities.",
                  "A star running back charging up was seen in the game. The extra points for each ability level were not."),
    "qb_spy": ("", NOT_SEEN,
               "A defender told to spy stays with the quarterback and goes after him when he runs. "
               "It works with the Spy command and with spy plays.", ""),
    "read_option_runtime": ("Read option controls", NOT_SEEN,
                            "On a read option, do nothing to hand off, press Black to pull and pitch, or press A again to "
                            "pull the ball and run. Needs a playbook with read option plays.",
                            "An early version was played. Today's buttons and the moving hand-off were not seen yet."),
    "screen_hooks": ("Screen pass timing, second version", NOT_SEEN,
                     "On screen passes the line holds its blocks a little longer and the quarterback throws sooner.", ""),
    "screen_timing": ("", NOT_SEEN,
                      "Changes the timing of screen passes. A holds blocks longer, B shortens the drop, C delays the throw, "
                      "D does all three.", ""),
    "coverage_trail": ("", SEEN,
                       "Computer defenders next to a receiver or runner turn back or stop instead of running in circles around him.", ""),
    "coverage_hitch_brake": ("", NOT_SEEN,
                             "A man defender brakes when his receiver stops on a curl or hitch, instead of running past him. "
                             "Needs Close pursuit recovery.", ""),
    "cpu_money_downs": ("", SEEN,
                        "The computer goes for it on fourth down and for two about as often as NFL teams do now. "
                        "Choose how bold it is beside the box.", ""),
    "accelerated_clock": ("", SEEN,
                          "After your play call both clocks count down quickly to your minimum, except in a no huddle, late in a half "
                          "and in overtime. Players can change it or turn it off in the game under Options, Game Options.",
                          "Less waiting between plays, and you see every second go by. This choice is what a new player starts with."),
    "coach_ai": ("", NOT_SEEN,
                 "Each computer team calls plays the way its 2026 head coach does. A coach you pick yourself in Coach Matchup comes first.", ""),
    "playbook_pair": ("", NOT_SEEN,
                      "Pick one playbook for offense and another for defense in the game's Options. The choice lasts for one game.", ""),
    "deep_zone_facing": ("", NOT_SEEN,
                         "Corners in a deep zone drop back facing the quarterback until the ball is thrown or a receiver gets past them.", ""),
    "deep_zone_bail": ("", NOT_SEEN,
                       "On some three-deep calls the corners start close to the receiver and then drop back.", ""),
    "coin_defer": ("Coin toss: CPU can defer", NOT_SEEN,
                   "When the computer wins the toss, it often takes the ball after halftime, as NFL teams do. "
                   "You then get the ball first.", ""),
    "coin_toss": ("", NOT_SEEN,
                  "The coin toss says what you get: Defer or Receive, and who has the ball after halftime. "
                  "Nobody ever kicks off in both halves.", ""),
    "decided_clock": ("", NOT_SEEN,
                      "Late in the fourth quarter the clock counts down quickly to 0:00 when the leading team has the ball. "
                      "You choose how big the lead must be and how little time is left.",
                      "With the accelerated clock in the build you see the time run out, and turning that clock off in the game "
                      "turns this off too."),
    "kickoff_return_blocking": ("", SEEN,
                                "On kickoff returns every blocker takes his own man, so no two block the same one. "
                                "For the dynamic kickoff.", ""),
    "cpu_qb_zone_windows": ("", NOT_SEEN,
                            "The computer's quarterback no longer throws to a receiver when a defender will get to the ball first. "
                            "Expect more short throws and a few more sacks.", ""),
    "cpu_qb_recheck": ("", NOT_SEEN,
                       "The computer's quarterback holds the ball when his receiver is covered at the last moment. "
                       "Under heavy pressure he plays as before.", ""),
    "cpu_qb_tiers": ("", NOT_SEEN,
                     "Top quarterbacks wait for an open receiver, weak ones still throw into coverage. "
                     "It also turns on CPU QB respects zone defenders.", ""),
    "cpu_passer_iq": ("", NOT_SEEN,
                      "The computer's quarterback throws to an open back or tight end when nobody is free downfield, "
                      "instead of holding the ball and taking a sack.", ""),
    "cpu_passer_rules": ("", NOT_SEEN,
                         "The computer's quarterback lets more routes develop, throws in time when a rusher is near, and misses "
                         "by his Pass Accuracy. Needs the 128 MB memory option.", ""),
    "cpu_return_burst": ("", NOT_SEEN,
                         "After a turnover the computer's ball carrier no longer sprints the whole way, so you can catch him.", ""),
    "cpu_catch_burst": ("", NOT_SEEN,
                        "After a catch the computer's receiver can't sprint without a pause, so fewer long catches end in the end zone.", ""),
    "cpu_run_burst": ("", NOT_SEEN,
                      "On a run the computer's ball carrier can't sprint without a pause, so fewer long runs end in the end zone.", ""),
    "easier_running": ("", NOT_SEEN,
                       "When you run the ball, your blockers and your back do a little better against the defense. "
                       "The Blocking and Running sliders don't turn it off; uncheck it here if you don't want it.", ""),
    "db_ball_play": ("", NOT_SEEN,
                     "After the throw, defenders run faster to where the ball comes down. Expect more broken-up passes and a few more interceptions.", ""),
    "db_dive_window": ("", NOT_SEEN,
                       "Computer defenders no longer dive or jump at a ball that is too far away. They keep running and tackle the receiver.", ""),
    "cpu_play_brake": ("", NOT_SEEN,
                       "The computer waits a few calls before it uses the same play again. Its runs get a little worse, so this is off by default.", ""),
    "qb_accuracy": ("", SEEN,
                    "Quarterbacks stop overthrowing short routes, above all on the run. Better passers miss by less.", ""),
    "cpu_clock2": ("", SEEN,
                   "The computer hurries when it trails by two scores, runs the clock down with a lead, and uses its timeouts and "
                   "kneel-downs like NFL teams do now.", ""),
    "cpu_clock2_overtime": ("", NOT_SEEN,
                            "The computer also uses its late-game clock rules at the end of overtime. Needs Modern CPU clock management.", ""),
    "run_blocking": ("", SEEN,
                     "Your line and the computer's hold their blocks longer on runs, so there are more open lanes. Ratings still decide.", ""),
    "pass_protection": ("", SEEN,
                        "Great pass rushers get free and great tackles hold them, by their ratings. Simulated games count sacks the same way.", ""),
    "line_reach": ("", NOT_SEEN,
                   "On passes a lineman blocks his man as soon as he is within arm's reach, so rushers no longer run past untouched.", ""),
    "charged_rush": ("", NOT_SEEN,
                     "A fully charged pass rusher you control no longer beats every block. A star still wins most of them.", ""),
    "scramble_blocking": ("", NOT_SEEN,
                          "When the quarterback runs past the line, his receivers and backs stop their routes and block for him.", ""),
    "protection_calls": ("", SEEN,
                         "At the line press Y, then L or R to slide your pass protection to that side. Press the same button again to take it back.", ""),
    "audible_legend": ("", NOT_SEEN,
                       "The audible panel at the line shows what its other buttons do.", ""),
    "modern_force_out": ("", SEEN,
                         "A receiver pushed out before both feet are down is ruled incomplete, as in the NFL since 2008. "
                         "Older NFL Moments games keep the old rule.", ""),
    "forward_pass_line": ("", NOT_SEEN,
                          "The flag comes only when the ball and the passer's whole body are past the line. "
                          "The original game sometimes flagged a legal pass.", ""),
    "quick_long_release": ("", NOT_SEEN,
                           "Quarterbacks let go of the ball sooner on very long throws and on throws while running.", ""),
    "cpu_ball_carriers": ("", NOT_SEEN,
                          "Computer runners fight for yards instead of stepping out, and a running quarterback slides after the first down.", ""),
    "cpu_runner_vision": ("", NOT_SEEN,
                          "Computer runners see where a defender is going and cut back behind him. Needs CPU carriers in bounds.", ""),
    "return_coverage": ("", NOT_SEEN,
                        "Computer coverage players run to where the returner will be, not to where he is.", ""),
    "catch_snap_limit": ("", NOT_SEEN,
                         "A computer defender is no longer pulled almost a yard sideways to the ball. He gets half a yard at most.", ""),
    "gadget_play": ("", SEEN,
                    "On an end around, reverse or receiver sweep your GAD player from the SPECIAL depth chart carries the ball. "
                    "The next snap your normal receiver is back.", ""),
    "overtime": ("", SEEN, "Both teams get a possession, as in the NFL now. Regular-season games can still end in a tie.", ""),
    "team_column": ("", SEEN, "The Player Card shows each season's team next to the year. On the 2004 rosters past seasons are filled in too.",
                    "For franchises started from this disc."),
    "season_2026": ("", SEEN, "The real 2026 schedule with 17 games and 14 playoff teams. It does not change the players on the rosters.", ""),
    "keep_washington_redskins": ("", SEEN, "Washington keeps the Redskins name and logo. A 128 MB build puts them on today's uniforms and field.",
                                 "Every other team still changes to 2026."),
    "edge_rename": ("", SEEN, "Rosters, depth charts, the draft and the game say EDGE instead of defensive end.", ""),
    "scheme_labels": ("", SEEN, "The depth chart names linebackers by the defense: SAM, MIKE and WILL in a 4-3, EDGE, MIKE, WILL and NT in a 3-4.", ""),
    "guardian_everyone_practice": ("", SEEN, "Everyone wears a padded cap in practice. The players you chose for games stay the same.", ""),
    "cpu_scrambles": (CPU_SCRAMBLES_LABEL, NOT_SEEN, CPU_SCRAMBLES_HELP, ""),
    "kick_rules": ("", SEEN, "Kickoffs from the 35, touchbacks at the 35 and extra points from the 15.", ""),
    "kick_power": ("", SEEN,
                   "The best kickers reach about 65 to 69 yards, and the computer also tries long field goals. Kick spots stay as in 2004.", ""),
    "kickoff_alignment": ("", SEEN,
                          "The kicking team lines up on the return team's 40 and the return team between its 30 and 35, as in the NFL now.", ""),
    "dynamic_kickoff": ("", SEEN,
                        "Nobody moves until the ball comes down, as in the NFL now. It turns on the modern kick spots and the new lineup.", ""),
    "xbe_space": ("", SEEN, "Makes room in the game's program that many other options need.", ""),
    "kickoff_relocated": ("", NOT_SEEN,
                          "The same dynamic kickoff, stored in another place so other options fit.", ""),
    "penalties": ("", NOT_SEEN,
                  "Penalties come about as often as in real games. The Chop Block setting works too.", "The rates are estimates."),
    "kick_laces": ("", NOT_SEEN,
                   "On field goals and extra points the holder turns the laces toward the posts.", ""),
    "punter_holder": ("", SEEN,
                      "Your punter holds the ball on field goals and extra points when the depth chart has no holder. "
                      "A holder you choose stays.", ""),
    "seven_on_seven": ("7-on-7 practice (not available)", SEEN, "Left out until it works.", ""),
    # -- screens, picture and sound
    "play_art_routes": ("", NOT_SEEN,
                        "The call screen draws the last part of every route at its real length. How plays run does not change.", ""),
    "play_call_look": ("", SEEN,
                       "Formations and plays stand in one wide panel in your team's color, with the field still visible above. "
                       "Needs the 128 MB memory option.", ""),
    "last_play_look": ("", SEEN,
                       "A small card shows what happened on the last play while you call the next one. Needs the 128 MB memory option.", ""),
    "pause_menu_look": ("", SEEN,
                        "The pause menu looks like the new play call screen and shows the team stats. Needs the 128 MB memory option.", ""),
    "field_art_look": ("", SEEN,
                       "Routes on the field are thin lines with clear arrows; your first read is yellow. Needs the 128 MB memory option.", ""),
    "scorebug": ("ESPN scorebar", SEEN,
                 "A new scorebar in the teams' colors, with timeouts and both clocks always in view.", ""),
    "scorebug_runtime": ("", SEEN,
                         "Draws the scorebar from the design you pick in Scorebar Studio. Needs ESPN scorebar and a full disc.", ""),
    "camera": ("", SEEN,
               "Games you play start with a new Standard camera, closer and higher than before; games you only watch use the original TV camera. Far and a TV-like Broadcast view are in the game's Camera options.",
               "The choice lasts until you turn the game off."),
    "widescreen": ("", SEEN,
                   "Shows more of the field on a 16:9 screen; the new menus fill it too, the original menus (LITE or new menus off) keep black bars at the sides. "
                   "In xemu open Machine > Settings > Display and set the aspect ratio to 16:9.",
                   ""),
    "full_picture": ("", SEEN, "Takes away the black border around the game in xemu.", ""),
    "first_person_helmet": ("", SEEN,
                            "The view from inside the helmet has dark pads, thinner bars and a clearer visor, so you see more of the field.", ""),
    "modern_naming": ("", SEEN,
                      "Franchise is called MyNFL, Create Player is MyPlayer and Quick Game is Play Now.", ""),
    "start_screen_2028": ("", SEEN,
                          "A new start screen over the whole picture, with PRESS ANY BUTTON. It also turns on Any button starts the game.",
                          "The boot page also thanks the mod's helpers."),
    "title_any_button": ("", NOT_SEEN, "Every button on the start screen opens the main menu, not only START.", ""),
    "trim_intro_videos": ("", NOT_SEEN,
                          "The game starts without its four opening movies, and the disc is about 60 MB smaller.", ""),
    "custom_intro": ("", SEEN, "Plays your own movie when the game starts. Can't be used with Trim intro videos.", ""),
    "intro_autoskip": ("", SEEN,
                       "At some stadiums the flyover repeated until you pressed A. Now the game goes on to the coin toss by itself.", ""),
    "kick_meter_2026": ("", SEEN, "The kick meter and the wind display look like the new scorebar. How it works does not change.", ""),
    "espn_marks_2026": ("", NOT_SEEN,
                        "Puts today's ESPN logos on the replay and weather graphics. Needs a separate logo pack; leave it off without one.", ""),
    "espn_wipes_boards_2026": ("", NOT_SEEN,
                               "The replay wipe and the pause scoreboard look like Monday Night Football 2026. "
                               "Needs a separate logo pack; leave it off without one.", ""),
    "title_shield_2026": ("", NOT_SEEN,
                          "Today's NFL shield replaces the 2004 one in the menus, the stadiums and the crowd. "
                          "Games of seasons before 2008 keep the old one.", ""),
    "stadium_sounds": ("", SEEN,
                       "Every team has its own sounds for third downs, touchdowns, sacks and turnovers. "
                       "Your own stadium music comes first; needs the 128 MB memory option.", ""),
    "stadium_sound_songs": ("", SEEN,
                            "The first seconds of songs teams really play. Uncheck it to keep only the effects, crowds and chants.", ""),
    "music_shuffle": ("", SHUFFLE_BADGE,                          # off and grayed out: the row says why
                      "With this on, the game's menus stay silent, so this version does not offer it. "
                      "Projects saved with it on open with it off.", ""),
    "music_policy": ("", NOT_SEEN,
                     "The menus play the 59 songs of the jukebox in random order. Twelve of them are spoken outtakes.", ""),
    "music_unlock": ("", NOT_SEEN, "All music collections are open without spending credits.", ""),
    "music_userlist": ("", NOT_SEEN,
                       "Where the game would play your own playlist, it plays the jukebox. Needs Use jukebox songs in menus.", ""),
    "music_project": ("", NOT_SEEN,
                      "Puts the songs you replaced on the Music tab into the disc. You can also pick a saved .2k5music file.", ""),
    "music_library": ("", NOT_SEEN,
                      "Puts your own songs into the disc. Make a new playlist in the game after a rebuild.", ""),
    # -- modes, menus and saves
    "all_stadiums": ("", NOT_SEEN, "Create a Team offers 82 stadiums instead of 67.", ""),
    "my_career": ("", SEEN,
                  "Play one player's career: the draft or an undrafted start, practice, games and upgrades. "
                  "It takes the place of First Person Football.", ""),
    "module_loader": ("On-demand MyCareer Hub", NOT_SEEN,
                      "The MyCareer home page is read from the disc when you open it, which saves memory. Nothing should look different.", ""),
    "franchise_autosave": ("", SEEN,
                           "Saves your franchise when you are back at the Coach's Desk, after a game or after simulated weeks. "
                           "Save once by hand to choose the slot, and go back to the Coach's Desk before you switch off.",
                           "With the New MyNFL settings option Auto Save is already On in a new MyNFL. Otherwise turn it on in the franchise settings."),
    "franchise_edit_player": ("", SEEN,
                              "Player Contracts gets an Edit Player entry for your team. Check the depth chart after you change a position.", ""),
    "franchise_practice": ("", SEEN,
                           "Practice stands below Schedule on the Coach's Desk and uses your franchise roster. "
                           "Quitting brings you back to the desk.", ""),
    "practice_injuries": ("", SEEN,
                          "In a franchise, injured players miss practice and the next player takes their place.", ""),
    "practice_places": ("", SEEN,
                        "About half of all practices are outdoors, sometimes in rain, the rest in a new indoor hall. "
                        "Needs the 128 MB memory option.", ""),
    "two_minute_drill": ("", SEEN,
                         "A new mode in the Game Modes menu and on the Coach's Desk of MyNFL: two minutes, three timeouts, first down at your own 25. "
                         "Needs the 128 MB memory option.", ""),
    "weekly_prep": ("", NOT_SEEN, "Safeties take part in the same weekly drills as corners.", ""),
    "weekly_prep_cpu": ("", NOT_SEEN,
                        "Computer teams also practice before their games. Weekly Preparation must be on.", ""),
    "weekly_prep_remember": ("", NOT_SEEN,
                             "Your saved practice plan is used every week until you change it. Weekly Preparation must be on.", ""),
    "franchise_2026_rules": ("", SEEN, "Not finished, so it can't be chosen.", ""),
    "senior_bowl": ("Senior Bowl (not available)", SEEN, "Only shows the squads and kits here. There is no game to play yet.", ""),
    "crib_reclaim": ("", NOT_SEEN,
                     "Removes the 23 movies of The Crib for a smaller disc. The rooms, trophies and games stay.", ""),
    "crib_trophy_room": ("", NOT_SEEN,
                         "Removes the shops, arcade games, movies and phone from The Crib. "
                         "Your trophies, your card and everything you unlocked stay.", ""),
    "trophy_room": ("", NOT_SEEN, "The Crib and its menu entries read Trophy Room.", ""),
    "reserves_16": ("", SEEN,
                    "Teams can keep 16 reserve players. Keep a copy of your old save, and use the new save only with a disc built this way.",
                    "The game starts and plays with it. A whole franchise was not tried."),
    "created_teams_extra": ("", SEEN,
                            "Room for four created teams instead of two. The franchise league stays at 32 teams.",
                            "The game starts and plays with it. Not every created-team screen was checked."),
    "historic_teams_quick_game": ("", SEEN,
                                  "Go past the last team in Team Select to reach the 75 historic teams of the original game.", ""),
    "classic_teams": ("", SEEN,
                      "After the historic teams come every team of the NFL Moments games, 24 more NFL teams from 2005 to 2025 and the 2006 Seamen. "
                      "Needs Historic teams in Quick Game.", ""),
    "classic_crowd": ("", NOT_SEEN,
                      "When the 2006 Seamen play, fans, cheerleaders and end zones wear their colors. Needs Classic teams in Quick Game.", ""),
    "historic_rosters_2026": ("", SEEN,
                              "All 75 historic teams get the players of their real season. Needs Historic teams in Quick Game.",
                              "Some ratings are estimates."),
    "historic_stock_books": ("", NOT_SEEN,
                             "Historic teams and NFL Moments games keep the playbooks of the original game. "
                             "Can't be used with Separate offensive and defensive playbooks.", ""),
    "espn25_more_moments": ("", SEEN,
                            "Adds 26 famous games to the 25 of the original, each with its real teams, uniforms and situation.", ""),
    "espn25_named_previews": ("", SEEN,
                              "The previews name the players and Super Bowls, and games use the field of their time.",
                              "Some old lettering still has to be compared with photos."),
    "espn25_rosters": ("", SEEN,
                       "Players in the NFL Moments games have their real names and numbers.",
                       "Teams that appear in several games share one roster, so not every game matches exactly."),
    "espn25_era_rules": ("", NOT_SEEN,
                         "Each NFL Moments game uses the rules of its year. "
                         "Needs the real players, the dynamic kickoff, defensive two-point returns and modern overtime.", ""),
    "espn25_plan": ("", NOT_SEEN,
                    "Save your changes on Rosters, NFL Moments, then choose that file here.", ""),
    "majestic13": ("", SEEN,
                   "A new stadium on a space station with a glass field, by day, at dusk and at night. "
                   "It takes the place of Alien Arena in every stadium list.", ""),
    "majestic13_super_bowl": ("", NOT_SEEN,
                              "The fifth Super Bowl of a franchise is played at Majestic 13. Needs Majestic 13.", ""),
    # -- franchise
    "letter_grades": ("", SEEN,
                      "Rosters, trades and player cards show ratings as grades from A+ to F-. Screens where you edit a rating keep the number.", ""),
    "team_ratings": ("", NOT_SEEN,
                     "Team ratings count slot receivers and nickel corners. Needs Use EDGE and LB throughout position pickers.", ""),
    "honors_page": ("", SEEN,
                    "Press the bumpers or triggers on a Player Card to see his awards and Super Bowls. They are saved with your franchise.", ""),
    "pass_rush_stats": ("", SEEN,
                        "Player Cards and League Leaders show pressures, quarterback hits, sacks allowed and targets.", ""),
    "history_screen": ("", SEEN,
                       "ESPN.com gets a TEAM HISTORY page with records, awards and past seasons since 1966. Your own seasons are added.", ""),
    "franchise_history": ("", SEEN,
                          "Standings, records, awards and box scores are kept in your franchise save. Old saves load and start an empty history.", ""),
    "history_pool": ("Career history: whole totals", NOT_SEEN,
                     "After many seasons the original game showed wrong career totals and got slow. This keeps the totals right.", ""),
    "standings_records": ("", NOT_SEEN,
                          "On ESPN.com, Team Standings, press White or Black (LB or RB in xemu) to see these records.", ""),
    "front_office_delegation": ("", SEEN,
                                "Auto Sign goes back to your setting after the Front Office helped you, and the Transactions list keeps all trades of the season. "
                                "Needs the 128 MB memory option.", ""),
    "rookie_faces": ("", SEEN, "Draft prospects get new faces that fit them, instead of the 2004 photos.", ""),
    "rookie_caps": ("", NOT_SEEN,
                    "Draft prospects at 13 positions get ratings inside set limits. The next draft class follows them.",
                    "The limits were set by the1wam."),
    "alien_prospect": ("", SEEN,
                       "Very rarely, a draft class has a 7'11\" gray alien. Needs Rookie faces.", ""),
    "star_retention": ("", NOT_SEEN, "Computer teams no longer release their best players to save money.", ""),
    "team_building": ("", NOT_SEEN,
                      "Computer teams look at their weakest position first in the draft and in free agency.", ""),
    "star_career": ("", NOT_SEEN,
                    "A few top rookies start as stars, and players earn or lose their star after each season.", ""),
    "backfield_cards": ("", NOT_SEEN,
                        "The Player Lineup in Coach Matchup shows today's quarterback, running back and fullback.", ""),
    "sportscenter_lineup": ("", NOT_SEEN,
                            "SportsCenter highlights show the right players at each position.", ""),
    "inbox_standings": ("", NOT_SEEN,
                        "The inbox story about the last unbeaten team shows the right table instead of an empty one.", ""),
    "franchise_draft_clock": ("", SEEN,
                              "Computer teams use the draft clock. Press Y for the next pick or X to go to your own pick.", ""),
    "weekly_progression": ("", SEEN,
                           "A good game can raise a young player's ratings, and older players who don't play can slow down.", ""),
    "player_progress": ("", SEEN,
                        "Player Progress shows how each player changed since the season began. Press Black to go back week by week.", ""),
    "player_progress_visible": ("", SEEN, "The Player Progress page is there in every week, not only in the offseason.", ""),
    "contract_college_guard": ("", SEEN,
                               "Player Contracts no longer freezes on a player without a college; it shows N/A.", ""),
    "load_user_team_guard": ("", NOT_SEEN,
                             "Every human team gets its own saved coaching plan back, also in a shared franchise.", ""),
    "save_list_type_guard": ("", NOT_SEEN,
                             "One save with a wrong name no longer freezes the start screen. It is shown as damaged and the others load.", ""),
    "substitution_limit": ("", NOT_SEEN,
                           "In a long franchise, changes on the Substitutions screen no longer write over a playbook's first formation. "
                           "The newest 50 for each playbook count.", ""),
    "show_block_guard": ("", NOT_SEEN,
                         "Prevents a crash at the end of a long playoff game and a rare one on loose balls.", ""),
    "edition_save_notes": ("", NOT_SEEN,
                           "The 64 MB game calls a save from the 128 MB game damaged. It now says that the save is fine, so nobody deletes it.", ""),
    "overturn_log": ("", NOT_SEEN,
                     "When a challenge or replay review overturns a call, the play counts for the team that ran it. "
                     "Before, a reversed fourth-down stop or turnover could give its points to the other team.", ""),
    "suggested_call": ("", NOT_SEEN,
                       "Coach's Pick on defense opens the page of the call it suggests. With some playbooks it opened an empty page "
                       "and the game stopped.", ""),
    "fantasy_pool": ("", NOT_SEEN,
                     "A fantasy draft for a new league keeps every player. Before, the draft had no room for more than 2,500, and the "
                     "players of the last teams in the alphabet disappeared.", ""),
    "coach_career_fix": ("", NOT_SEEN,
                         "Coaches' regular-season, playoff and Super Bowl records are counted apart, and with Owner Firing off you can't be fired by an old warning."
                         + (" MyCareer games have the schedule's kickoff time and the home club's weather." if build_choices.CAREER_WEATHER else ""), ""),
    "modern_numbers": ("", NOT_SEEN,
                       "New players get numbers by today's NFL rules, such as single digits for receivers and backs. "
                       "Needs the 128 MB memory option.", ""),
    "sim_stats": ("", NOT_SEEN,
                  "Simulated games end with NFL-like points and yards. Substitutes with stats get a game on their Player Card.", ""),
    "sim_cb_tackles": ("", NOT_SEEN,
                       "Cornerbacks end the season with a real number of tackles. Hurt players stay out of simulated games.", ""),
    "sim_rb_injuries": ("", NOT_SEEN,
                        "In simulated games running backs miss a week or two about as often as in the NFL, and the other back takes over.", ""),
    "sim_realism": ("", NOT_SEEN,
                    "Simulated games have about as many passes, runs and targets as NFL games. Games you play don't change.", ""),
    "coach_carousel": ("", NOT_SEEN,
                       "After each season about 7 computer teams change their head coach. Whether you can be fired is up to Owner Firing in the game.", ""),
    "modern_injured_reserve": ("", SEEN,
                               "Players on injured reserve free a roster spot, miss at least 4 games and can come back. "
                               "Each team can bring back 8 a season.", ""),
    "injured_reserve_guard": ("", NOT_SEEN,
                              "Prevents damage to a franchise save when Pro Bowl players are hurt in the playoffs.", ""),
    "draft_ai": ("", SEEN,
                 "Computer teams draft and sign better in a franchise. Fantasy Draft does not change.", ""),
    "returner_fix": ("", SEEN, "Computer teams put fast players back to return kicks.", ""),
    "progression": ("", SEEN,
                    "Running backs fade early and quarterbacks last. Young quarterbacks rise or fall with their play.", ""),
    "franchise_economy": ("2026 franchise economy (real dollars)", SEEN,
                          "Contracts and the cap use 2026 dollars. For new franchises with the matching roster.", ""),
    "season_cap": ("", NOT_SEEN, "Dates and ages stay right for up to 128 seasons.", ""),
    "practice_squad_screen": ("", NOT_SEEN,
                              "Takes out a page that did not work and puts The Crib back on the Coach's Desk.", ""),
    "practice_squad": ("", NOT_SEEN,
                       "Reserves already in your save stay. Final cuts go to free agency.", ""),
    "probowl_order": ("", NOT_SEEN, "The Pro Bowl tabs run offense, defense, then kickers.", ""),
    # -- options that set the start values
    "option_defaults": ("", SEEN,
                        "A new profile starts with 7-minute quarters. Saved profiles and franchises keep their settings.",
                        "Simulated games use 15-minute quarters, and the Chop Block penalty is on."),
    "custom_slider_default": ("", SEEN,
                              "A new profile starts on Custom difficulty with our sliders. For a saved profile, go to Options, Difficulty and pick Custom.", ""),
    # -- rosters and depth charts
    "team_names_2026": ("", SEEN,
                        "The Chargers, Raiders, Rams, Cardinals and Commanders have today's names, and all teams today's colors. "
                        "Existing saves keep the old names.", ""),
    "position_row": ("", NOT_SEEN, "Edit Player lets you change the position. Then open the depth chart and choose Auto.", ""),
    "elbow_options": ("", NOT_SEEN, "Edit Player offers all 16 elbow pads instead of 10.", ""),
    "name_keyboard": ("", NOT_SEEN,
                      "You can type a space, period, apostrophe and hyphen in player names.", ""),
    "the1wam_lineman_rating": ("", NOT_SEEN, "Heavy linemen no longer get a higher overall just for their weight.", ""),
    "rb_rename": ("", SEEN, "Every screen says Running Back and RB.", ""),
    "position_pools": ("", SEEN,
                       "Pass rushers are EDGE and all other linebackers are LB, in every list. Needs a roster made for it.", ""),
    "position_pools_keep_olb": ("", SEEN,
                                "Check this if you will load an older or custom roster or franchise, so its outside linebackers stay visible.", ""),
    "depth_roles": ("", SEEN,
                    "The depth chart has X, Z and slot receivers and nickel and dime corners.", ""),
    "depth_chart_rows": ("", NOT_SEEN,
                         "The SPECIAL depth chart shows all 13 roles with full names.", ""),
    "depth_locks": ("", SEEN, "Your depth chart moves and returners stay in place when the game sorts the chart each week.", ""),
    "roster_edits": ("", SEEN, "Save your changes on the Rosters page, then choose that file here.", ""),
    # -- players, uniforms and art
    "uniform_choice": ("", NOT_SEEN,
                       "Pick home or away colors with up and down where you choose the uniform. One tester said it did not work.", ""),
    "helmet_finish": ("", NOT_SEEN, "All helmets lose their shine. Uncheck it to keep them glossy.", ""),
    "team_sleeves": ("", NOT_SEEN,
                     "Black undershirts take the team's color; white ones stay white. Can't be used with double-size jerseys.", ""),
    "smooth_names": ("", SEEN, "Last names on the back stay readable from far away and stand in the middle.", ""),
    "name_small_c": ("", SEEN, "Jerseys read McCAFFREY and McMILLAN with a small c.", ""),
    "number_kerning": ("", NOT_SEEN, "Two-digit numbers like 19, 11 or 81 stand centred as one unit, as on real jerseys.", ""),
    "heavy_neck": ("", NOT_SEEN, "Linemen and other heavy players get a wider neck.", ""),
    "modern_helmets": ("", SEEN,
                       "Helmets get modern details and 15 of today's face masks. Historic teams keep the old ones.", ""),
    "helmet_side_numbers": ("", SEEN, "Teams that wear numbers on their helmets show them. Needs Hair styles.", ""),
    "hair_styles": ("", SEEN, "New kinds of hair, such as long locs, twists, braids and a bun. Set them per player on Rosters.", ""),
    "guardian_caps_2026": ("", SEEN,
                           "Players who wear the padded cap in real games wear it here, and everyone wears one in practice. Needs Hair styles.", ""),
    "guardian_overlay": ("Guardian caps (older version)", NOT_SEEN, "Players you choose wear a padded cover over the helmet.", ""),
    "guardian_cap": ("", NOT_SEEN,
                     "Everyone who wears helmet C gets a gray padded cap. It fits only Detroit's away uniform.", ""),
    "super_bowl_patches": ("", SEEN,
                           "In a Super Bowl both teams wear that game's patch. Needs Hair styles.", ""),
    "player_star": ("", SEEN,
                    "The star under a marked player has five white arrowheads with the team's color behind them. On in "
                    "SOFTDRINK 2K28; turning it off needs a new disc from your original game file.",
                    "Replays show no star. Night games were not looked at yet. A disc that already has SOFTDRINK 2K28 v0.10 on "
                    "it keeps it on."),
    "modern_coaches": ("", SEEN, "Every head coach has his real face and wears his team's clothes of today.", ""),
    "modern_officials": ("", SEEN, "The officials wear today's NFL uniform.", ""),
    "modern_fans": ("", SEEN, "Fans in the crowd close-ups wear today's colors and logos.", ""),
    "hires_pack": ("", SEEN,
                   "Uses pictures of twice the size from your folder. In a test, a game between two teams with such uniforms ran out of memory and stopped.", ""),
    "hires_helmets": ("", SEEN, "", ""),
    "hires_field_logos": ("", SEEN, "", ""),
    "hires_stock_fields": ("", NOT_SEEN, "", ""),
    "hires_scorebug": ("", NOT_SEEN, "", ""),
    "hires_numbers": ("", SEEN, "", ""),
    "hires_jerseys": ("", SEEN, "", ""),
    # -- stadiums, fields and weather
    "modern_metlife": ("", SEEN,
                       "The Giants' and Jets' stadium gets today's seats, walls, boards and fields.", ""),
    "modern_metlife_model": ("", SEEN, "MetLife Stadium built new for the Giants and Jets. Needs Modern MetLife Stadium.", ""),
    "modern_arrowhead": ("", SEEN, "The Chiefs' stadium gets today's red seats, walls, boards and field.", ""),
    "modern_venues_2026": ("", SEEN,
                           "Every team's end zones, midfield, walls and signs are from 2026. It uses the folder of team art you choose.", ""),
    "modern_sofi": ("", SEEN, "A new model for the Rams and Chargers, with the clear roof and the round board.", ""),
    "modern_highmark": ("", SEEN, "The Bills' new stadium, opened in 2026.", ""),
    "modern_att": ("", SEEN, "A new model for the Cowboys, with the hanging board and the glass ends.", ""),
    "modern_levis": ("", SEEN, "A new model for the 49ers, with the suite tower and both boards.", ""),
    "modern_allegiant": ("", SEEN, "A new model for the Raiders, with the glass wall, the torch and the Strip outside.", ""),
    "modern_mercedes_benz": ("", SEEN, "A new model for the Falcons, with the ring board and the city window.", ""),
    "modern_usbank": ("", SEEN, "A new model for the Vikings, with the glass roof and doors.", ""),
    "modern_lucas_oil": ("", SEEN, "A new model for the Colts, with the roof closed and the big end window.", ""),
    "modern_state_farm": ("", SEEN, "A new model for the Cardinals, with the roof open.", ""),
    "modern_hard_rock": ("", SEEN, "A new model for the Dolphins, with the white roof and the four spires.", ""),
    "modern_gillette": ("", SEEN, "A new model for the Patriots, with the big north board and the lighthouse.", ""),
    "modern_lambeau": ("", SEEN, "A new model for the Packers, with both end zone boards.", ""),
    "modern_everbank": ("", SEEN, "A new model for the Jaguars, with both long boards and the pool deck.", ""),
    "modern_everbank_construction": ("", SEEN,
                                     "Shows the stadium during its 2026 rebuild, with cranes and 42,507 seats. Uncheck it for the 2025 stadium.", ""),
    "modern_board_kit": ("", SEEN, "Stadiums that kept the 2004 building get the video boards they have now, with a live picture.", ""),
    "modern_practice_field": ("", SEEN, "All practice modes use a modern NFL practice site.", ""),
    "modern_practice_field_team_logo": ("", NOT_SEEN, "Midfield shows a team's logo instead of the NFL shield. Needs Modern practice facility.", ""),
    "modern_surfaces": ("", SEEN, "Every home field has the surface it has in 2026, real grass or turf. The game plays the same.", ""),
    "modern_goalposts": ("", NOT_SEEN,
                         "The posts rise 35 feet above the crossbar, as in the NFL since 2014, instead of 30. The ball can hit the new part.", ""),
    "modern_clock_led": ("", SEEN, "Stadium clocks and play clocks have solid digits you can read from far away.", ""),
    "modern_color": ("", NOT_SEEN, "Changes the light, the grass and the end zones with the controls below.", ""),
    "rain_snow": ("", SEEN,
                  "Rain falls in fine streaks and snow in small flakes; the game plays the same. Needs the 128 MB memory option.", ""),
    "snow_ground": ("", SEEN, "In a snow game the field turns white by the fourth quarter. Lines and numbers stay clear.", ""),
    "weather_plan": ("", NOT_SEEN,
                     "Uses the temperature, rain and wind you set for each stadium. Start a new franchise for it.", ""),
    "weather_haze": ("More haze on dry days", NOT_SEEN, "Dry, hazy days look a little hazier. Clear days, rain and snow stay the same.", ""),
    # -- memory and stability
    "k128_memory": ("128 MB memory", SEEN,
                    "Gives the game twice the memory, which many new features need. "
                    "In xemu open Machine > Settings > System and set System Memory to 128 MB.", ""),
    "k128_roster_heap": ("", SEEN, "Makes room for bigger rosters. Needs 128 MB memory.", ""),
    "k128_early": ("Bigger graphics memory", SEEN, "Gives the game room for sharper pictures and new stadiums. Needs 128 MB memory.", ""),
    "xemu_display_list_fix": ("xemu crash fix for crowded scenes", SEEN, "Stops a crash in xemu during the pregame show and in crowded scenes.", ""),
    "resource_load_guard": ("Skip a scene that does not fit in memory", SEEN, "If a pregame scene does not fit into memory, the game skips it and goes on.", ""),
    "loader_wakeup_fix": ("No endless loading screen", NOT_SEEN, "Fixes a rare loading screen that never ended.", ""),
    # -- the menus in the look of the scorebar (b82): two sentences here, the option's own longer text stays in the details
    "menu_look": ("", SEEN,
        "Menus, lists and questions fill the whole picture in the look of the scorebar. Needs the 128 MB memory option and widescreen.", ""),
    "field_message_look": ("", SEEN,
        "Two Minute Warning and the other short messages over the field stand on a dark plate. Needs the 128 MB memory option and widescreen.", ""),
    "player_marker_look": ("", SEEN,
        "The name, the ring and the arrows of your player, the energy bars and the kick meter look like the scorebar and work as before. Needs the 128 MB memory option and widescreen.", ""),
    "audible_panel_look": ("", SEEN,
        "The audible panel shows the play, its routes and its button like the play call screen. Needs the 128 MB memory option and widescreen.", ""),
    "gamecast_live": ("", SEEN,
        "GameCast Live and Play By Play fill the whole picture, with the field, the drive and the team colors. Needs the 128 MB memory option and widescreen.", ""),
    "roster_table": ("", SEEN,
        "Player lists show ratings, age, contract and needs side by side across the whole picture. Needs the 128 MB memory option and widescreen.", ""),
    "mynfl_pages": ("", SEEN,
        "MyNFL's own pages fill the picture, from the desk and the front office to the draft. Needs the 128 MB memory option and widescreen.", ""),
    "create_pages": ("", SEEN,
        "The pages for a new player or team fill the picture, with the player or the logo beside the rows. Needs the 128 MB memory option and widescreen.", ""),
    "player_card_look": ("", SEEN,
        "A player's card opens as a full page with his photo, ratings, season and career. Needs the 128 MB memory option and widescreen.", ""),
    "moments_look": ("", SEEN,
        "NFL Moments shows every moment with a large real photo, both teams, the score and what you have to do. Needs the 128 MB memory option and widescreen.", ""),
    "league_scores_look": ("", SEEN,
        "In MyNFL games a strip below the scorebar shows other scores, your division and injuries between plays. Needs the 128 MB memory option and widescreen.", ""),
    "loading_show": ("", SEEN,
        "The way into a game shows both teams, their records and leaders over the whole picture. Needs the 128 MB memory option and widescreen.", ""),
    "sportscenter_look": ("", SEEN,
        "SportsCenter gets new cards, tables and a new studio in the look of the scorebar. Needs the 128 MB memory option and widescreen.", ""),
    "rest_pages": ("", SEEN,
        "The Playoff Tree, awards, player lineup, fantasy draft and other plain pages fill the whole picture. Needs the 128 MB memory option and widescreen.", ""),
    "profile_pages": ("", SEEN,
        "VIP and Coach Profile open as full pages, with habits as charts and passing on a field. Needs the 128 MB memory option and widescreen.", ""),
    "controller_assign": ("", SEEN,
        "The page where controllers pick a side shows both teams, all four controllers and every button. Needs the 128 MB memory option and widescreen.", ""),
    "fantasy_leaders": ("", SEEN,
        "ESPN.com lists the best fantasy players of your MyNFL season beside the real seasons 1999 to 2025. Needs the 128 MB memory option and widescreen.", ""),
    "team_select": ("", SEEN,
        "Team Select fills the whole picture with large helmets, ratings and every controller that is connected. Needs the 128 MB memory option and widescreen.", ""),
    "new_league_settings": ("", SEEN,
        "A new MyNFL can start with every player healthy instead of the real injuries. Existing saves and MyCareer stay as they are.", ""),
    "trade_slots": ("", SEEN,
        "In a trade you offer, each side can hold three players and three draft picks at once. Needs the new player tables.", ""),
}

_HIRES_HELP = "Uses your own pictures at twice the size. Memory may not be enough for every game."
for _key in ("hires_helmets", "hires_field_logos", "hires_stock_fields", "hires_scorebug", "hires_numbers", "hires_jerseys"):
    _label, _seen, _help, _more = _ROWS[_key]
    _ROWS[_key] = (_label, _seen, _HIRES_HELP, _more)

#: Details for rows whose own long text explains the program instead of the option.
_DETAILS = {
    "accel_ramp": "The original game already has its own acceleration, and this adds to it. Computer players feel it less.",
    "coach_ai": "Works in Play Now, Season, Franchise and playoffs. A team that changes its coach in a franchise calls plays "
                "like the new one, as long as he is a 2026 head coach.",
    "weekly_prep_cpu": "Starters and backups practice the same short time, then rest for two days.",
    "k128_memory": "Without the setting in xemu the game stops at the start and tells you what is missing, when an option "
                   "you chose needs the memory. xemu also needs the Complex 4627 BIOS. A real Xbox has 64 MB. The disc also "
                   "starts in xbased set to 128 MB (debug kit).",
    "k128_roster_heap": "The menus and the game itself also get more room.",
    "k128_early": "Room for pictures grows from 46.7 MB to 61.6 MB. For xemu only.",
    "uniform_choice": "Go past the last uniform of a team and its other color comes up. The small picture shows only the "
                      "uniform, so check the colors on the field. Not in Practice and Xbox Live. On the Build page you can "
                      "also choose the fixed rule: home team dark, away team white.",
    "helmet_finish": "Choose Glossy on a matte disc to get the original look back.",
    "helmet_side_numbers": "The numbers have their own pictures, so jersey numbers don't change.",
    "weather_haze": "It adds no fog and no new sky.",
    "xemu_display_list_fix": "The game itself plays and looks the same.",
    "widescreen": "During a game the picture fills the screen, players keep their true shape and the scorebar keeps its "
                  "size. The original game uses a 4:3 picture.",
}

#: Words that tell a player nothing. A sentence of an option's own text that holds one is not shown.
_STATUS = re.compile(r"unwitness|witness|not (?:yet )?(?:been )?(?:tested|seen|run|played)|unverified|unproved|unproven|untested"
                     r"|\blab\b|offline|release draft|candidate [A-E]\b|no Xbox|verify the|remains? unresolved|bounded"
                     r"|needs a witness|in-game verification|not mathematical", re.I)
_PLAIN = (
    (re.compile(r"\bEXPERIMENTAL(?: / UNWITNESSED)?(?: prototype)?\b[.:,]?\s*", re.I), ""),
    (re.compile(r"\bRetail:\s*"), "Original game: "),
    (re.compile(r"\bPatch:\s*"), "With this on: "),
    (re.compile(r"\bPatch (uses|adds)\b"), r"This \1"),
    (re.compile(r"\bretail (?=(?:selects|shows|has|uses|keeps|draws|did|does|only|never|already)\b)"), "the original game "),
    (re.compile(r"\bRetail(?= (?:already|has|had|keeps|sets|shows|ignores|uses|draws|only|does|did|still|accepts|selects|plays|needs|can|cannot|never|reads|puts|gives|lets|loads|stores|starts|makes|adds|cuts|heals|permanently|picks)\b|[.,;:])"), "The original game"),
    (re.compile(r"\bRetail\b"), "The original"),
    (re.compile(r"\b(than|like|as|by) retail\b"), r"\1 the original game"),
    (re.compile(r"\bretail\b"), "original"),
    (re.compile(r"\bHUD\b"), "scorebar"),
    (re.compile(r"\bcolour"), "color"),
    (re.compile(r"\bColour"), "Color"),
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9'\"(])")


def plain_details(text: str) -> str:
    """An option's own long text without its status words, for the Details section."""
    kept = [part for part in _SENTENCE.split(text.replace("\n", " ").strip()) if not _STATUS.search(
        re.sub(r"EXPERIMENTAL / UNWITNESSED", "", part))]
    out = " ".join(kept)
    for pattern, word in _PLAIN:
        out = pattern.sub(word, out)
    out = re.sub(r"\s{2,}", " ", out).strip()
    out = re.sub(r"\s+([.,;:])", r"\1", out)
    return out[:1].upper() + out[1:]


def plain_label(label: str) -> str:
    """The option's name without a status in brackets."""
    return re.sub(r"\s*\((?:experimental|experimental, unwitnessed|test|advanced|second experiment)\)", "", label).replace("olour", "olor")


def row_text(key: str, label: str, help_text: str, badge: str = "", details: str = "") -> RowText:
    """What the row of ``key`` shows; the option's own words go in and fill what the table leaves open."""
    long_text = " ".join(dict.fromkeys(part for part in (plain_details(help_text), plain_details(details)) if part))
    row = _ROWS.get(key)
    if row is None:
        return RowText(plain_label(label), plain_badge(badge), plain_details(help_text), plain_details(details))
    own_label, seen, own_help, more = row
    shown = own_help or plain_details(help_text)
    if badge and plain_badge(badge) == badge and badge not in ("EXPERIMENTAL", NOT_SEEN):
        seen = badge                                     # a condition, such as "New franchises only"
    rest = _DETAILS.get(key) or " ".join(part for part in (more, "" if long_text == shown else long_text) if part)
    return RowText(own_label or plain_label(label), seen, shown, rest)


def shown_badge(key: str, badge: str) -> str:
    """The label of ``key`` when the page asks for ``badge``: seen options lose the quiet label, nothing else changes."""
    plain = plain_badge(badge)
    row = _ROWS.get(key)
    return row[1] if plain == NOT_SEEN and row is not None else plain


def helper_of(key: str, fallback: str) -> str:
    row = _ROWS.get(key)
    return (row[2] if row is not None else "") or plain_details(fallback)


def label_of(key: str, fallback: str) -> str:
    row = _ROWS.get(key)
    return (row[0] if row is not None else "") or plain_label(fallback)


def seen_keys() -> frozenset[str]:
    return frozenset(key for key, row in _ROWS.items() if row[1] == SEEN)
