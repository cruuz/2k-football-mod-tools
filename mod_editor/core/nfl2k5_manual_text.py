"""The Game Manual in Extras says what this disc has today (beta 82). Belongs to the option ``profile_pages``.

The manual's words are one file of pack 0 (name id 0x87408605): fifteen chapters, each a block ``MANU``, size, a header, the
chapter's key ("xb-1".."xb-15"), the number of its paragraphs, a table of (kind, character offset, 0) and the paragraphs, each
ended by a zero. The program reads the table, so a paragraph may be shorter, longer, new or gone as long as its chapter keeps
its size. Nothing outside a changed chapter moves, and the file keeps its length.

What is corrected: names of pages and options that are different today, places that are closed, things that no longer exist, and
buttons that do something else. Which corrections apply is read from the disc's own program (``facts``), so the manual never
describes something this disc does not have. A paragraph somebody has rewritten is left alone.
"""
from __future__ import annotations

import re
import struct
from typing import NamedTuple

from .nfl2k5_cave_oracle import XbeImage

OWNER = "manual_text"
FILE_ID = 0x87408605
CHAPTERS = 15
_HEAD, _KEY, _COUNT, _TABLE = 0x2C, 0x40, 0x4C, 0x50


class ManualError(ValueError):
    pass


def _require(ok, message):
    if not ok:
        raise ManualError(message)


class Chapter(NamedTuple):
    key: str
    at: int                                    # where the block starts in the file
    size: int                                  # of the whole block
    rows: tuple[tuple[str, str], ...]          # (kind, words)


def _string(data, at, end):
    stop = at
    while stop + 2 <= end and data[stop:stop + 2] != b"\0\0":
        stop += 2
    _require(stop + 2 <= end, "a paragraph of the manual has no end")
    return bytes(data[at:stop]).decode("utf-16le")


def read(data):
    """The fifteen chapters of the file."""
    out, at = [], 0
    for _ in range(CHAPTERS):
        _require(data[at:at + 4] == b"MANU" and at + _TABLE <= len(data), "this is not the manual")
        size = struct.unpack_from("<I", data, at + 4)[0] + 0x20
        count, end = struct.unpack_from("<I", data, at + _COUNT)[0], at + size
        text = at + _TABLE + 12 * count
        _require(0 < count < 1000 and text < end <= len(data), "a chapter of the manual is damaged")
        rows = []
        for i in range(count):
            kind, offset, zero = struct.unpack_from("<3I", data, at + _TABLE + 12 * i)
            _require(kind in b"tpbhn" and zero == 0, "a chapter of the manual is damaged")
            rows.append((chr(kind), _string(data, text + 2 * offset, end)))
        out.append(Chapter(_string(data, at + _KEY, at + _COUNT), at, size, tuple(rows)))
        at = end
    return out


def _write(data, chapter, rows):
    """``chapter`` with other paragraphs, as long as before."""
    if len(rows) == len(chapter.rows) and all(a == c and len(b) <= len(d) for (a, b), (c, d) in zip(rows, chapter.rows)):
        out = bytearray(data[chapter.at:chapter.at + chapter.size])        # every paragraph fits its own place: what lies between them stays,
        for i, (_kind, words) in enumerate(rows):                          # another step (nfl2k5_moments_name) knows its title by the tag before it
            at = _TABLE + 12 * len(rows) + 2 * struct.unpack_from("<I", out, _TABLE + 12 * i + 4)[0]
            words = words.encode("utf-16le") + b"\0\0"
            out[at:at + len(words)] = words
        return bytes(out)
    table, words = bytearray(), bytearray()
    for kind, text in rows:
        table += struct.pack("<3I", ord(kind), len(words) // 2, 0)
        words += text.encode("utf-16le") + b"\0\0"
    room = chapter.size - _TABLE
    _require(len(table) + len(words) <= room, f"chapter {chapter.key} of the manual would be {len(table) + len(words) - room} bytes too long")
    head = bytearray(data[chapter.at:chapter.at + _TABLE])
    struct.pack_into("<I", head, _COUNT, len(rows))
    return bytes(head) + bytes(table + words).ljust(room, b"\0")


# -- what the disc has -------------------------------------------------------------------------------------------------------
_TITLES = 0x0058D900                           # the program's fifteen chapter titles
_ROWS = dict(autosave=(0x00500B28, "Auto Save"), mycareer=(0x00501498, "MyCareer"), milestones=(0x0050365C, "Milestones"), cheats=(0x00503690, "Cheats"), room_music=(0x00502894, "Room Music"),
             myplayer=(0x00525764, "MyPlayer"), get_the_mod=(0x00540810, "Get the Mod"), old_films=(0x0054070C, "2004 Offense Video"))


def facts(payload):
    """The names and features this manual depends on, read from the program: {name}."""
    from . import (nfl2k5_camera as camera, nfl2k5_crib_trophy_room as room, nfl2k5_draft_clock as clock, nfl2k5_dynamic_kickoff as kickoff,
                   nfl2k5_option_defaults as defaults, nfl2k5_protection_calls as protection, nfl2k5_slider_default as sliders, nfl2k5_trade_slots as slots,
                   nfl2k5_two_minute_drill as drill)
    image = XbeImage(payload)

    def says(pointer):
        va = struct.unpack("<I", image.read(pointer, 4))[0]
        try:
            return image.read(va, 80).decode("utf-16le", "replace").split("\0")[0]
        except (ValueError, KeyError, IndexError, struct.error):
            return ""
    have = {name for name, (pointer, words) in _ROWS.items() if says(pointer) == words}
    have |= {name for name, at, words in (("play_now", 1, "Play Now"), ("trophy_room", 3, "Trophy Room"), ("mynfl", 4, "MyNFL")) if says(_TITLES + 4 * at) == words}
    have |= {name for name, module in (("no_shop", room), ("draft_clock", clock), ("line_slide", protection), ("broadcast", camera),
                                         ("seven_minutes", defaults), ("custom_sliders", sliders), ("six_items", slots), ("two_minute_drill", drill)) if module.status(payload) == "applied"}
    if kickoff.status(payload) in ("applied", "previous"):
        have.add("new_kickoff")
    if struct.unpack("<I", image.read(0x00555190, 4))[0] == 0x0014CBA0:
        have.add("no_downloads")
    # pages whose own drawing took the place of the original's, and a row that no longer hides
    have |= {name for name, at, old in (("mynfl_pages", 0x00522198, 0x000F3E90), ("contracts_page", 0x00540658, 0x000F40F0), ("progress_all_year", 0x002C26A0, 0xC7F28B56),
                                          ("gamecast", 0x0051C468, 0x000F40F0))
             if struct.unpack("<I", image.read(at, 4))[0] != old}
    return frozenset(have)


# -- the corrections ---------------------------------------------------------------------------------------------------------
# (what the disc must have, chapter or None, the old words, the new ones). Part of a paragraph.
WORDS = (
    # buttons, by the game's own table (0xA99EC0) and handlers
    ("", "xb-1", "|R1| Intercept pass", "|R2| Intercept pass"),
    ("", "xb-1", "|L1| Block pass", "|L2| Block pass"),
    ("", "xb-1", "|R2| Linebacker strafe", "|R1| Linebacker strafe"),
    ("", "xb-7", "|L2| On defense: Locate", "|L1| (Hold) On defense: Locate"),
    # today's playbooks
    ("", "xb-1", "Try \"All In\", which brings all the linemen in and clogs up the middle.", "Try a front like \"Tite\" or \"All In\", which brings the linemen in and clogs up the middle."),
    ("", "xb-1", "Use \"Fan\" to open up the line", "Use one like \"Wide\" or \"Fan\" to open up the line"),
    # the page numbers belong to a printed book
    ("", "xb-5", "see page 115 under Franchise", "see ESPN.com further on"),
    ("", "xb-5", "see page 106 under Franchise", "see Gameplan further on"),
    ("", None, re.compile(r"\((See) page \d+ under "), r"(\1 "),
    ("", None, re.compile(r"\b([Ss]ee) page \d+ under "), r"\1 "),
    # news of 2004
    ("", "xb-1", "This year the game of Football is taken to new heights with greatly enhanced gameplay, including an all new V.I.P. System|TM|", "It covers the V.I.P. System|TM|"),
    ("no_shop", "xb-1", "answering the call of a celebrity challenger in The Crib|TM|!", "filling the Trophy Room with what you do on the field!"),
    ("", "xb-1", "This year, you can individually", "You can individually"),
    ("", "xb-1", "This year, when a player", "When a player"),
    ("", "xb-12", "and, new to this year's game, customize", "and customize"),
    ("", "xb-12", "This year, you can fully customize your players celebration", "You can fully customize your player's celebration"),
    ("", "xb-3", "New to ESPN NFL 2K5! You can view", "You can view"),
    ("", "xb-5", "like Jerome Bettis, or a finesse back like Warrick Dunn?", "like Derrick Henry, or a finesse back like De'Von Achane?"),
    # MyNFL was the Franchise
    ("mynfl", "xb-1", "the Innovative Franchise Weekly Prep|TM|", "the innovative MyNFL Weekly Prep"),
    ("mynfl", "xb-6", "to your Franchise puzzle", "to your franchise puzzle"),
    ("mynfl", None, "Franchise modes", "MyNFL"),
    ("mynfl", None, "Franchise mode", "MyNFL"),
    ("mynfl", None, "the Franchise Menu", "the MyNFL menu"),
    ("mynfl", None, re.compile(r"\bFranchise\b"), "MyNFL"),
    ("mynfl", None, re.compile(r"\bFRANCHISE\b"), "MyNFL"),
    ("mynfl", "xb-5", re.compile(r"\|B\|Auto (Draft Players|Sign Draft Picks|Re-sign Players|Update Depth Chart)\|/B\|"), r"|B|\1|/B|"),
    ("mynfl", "xb-5", "|B|Auto Sign And Cut|/B|", "|B|Sign and Cut|/B|"),
    ("mynfl", "xb-5", "the five-week preseason", "the preseason"),
    ("mynfl", "xb-5", "(Offseason Free Agency -- Week 6)", "(Offseason Free Agency to Trade Deadline)"),
    ("mynfl", "xb-5", re.compile(r"\bregiment\b"), "regimen"),
    ("mynfl", "xb-5", re.compile(r"\bRegiment\b"), "Regimen"),
    ("mynfl", "xb-5", "it will be preformed", "it will be performed"),
    ("", "xb-5", "|U|User|/U| / Assistant Coach", "|U|Player|/U| / Assistant Coach"),
    ("", "xb-5", "Set to User if you", "Set to Player if you"),
    ("six_items", "xb-5", "up to three players or draft picks in one trade", "up to three players and three draft picks in one trade"),
    ("", "xb-5", "watch the week's NFL Primetime highlights", "watch the week's SportsCenter"),
    ("", "xb-5", "(Week 7 -- Pro Bowl)", "(Week 8 -- Pro Bowl)"),
    ("progress_all_year", "xb-5", re.compile(r"\|B\|=> Player Progress\|/B\| \(Week 1 -- Week 3\) ?"), "|B|=> Player Progress|/B|"),
    ("", "xb-5", "=> Stats => Players Awards", "=> Player Awards"),
    ("", "xb-5", re.compile(r"=> Stats => (Injury|Power|Playoff|Rookie Report|Mel)"), r"=> \1"),
    ("contracts_page", "xb-5", "|B|=> Contracts|/B|", "|B|=> Roster & Contracts|/B|"),
    ("contracts_page", None, "Player Contracts screen", "Roster & Contracts screen"),
    # the pages of MyNFL
    ("mynfl_pages", "xb-5", "COACH'S DESK MENU", "MyNFL MENU"),
    ("mynfl_pages", "xb-5", "|CROSS| to place or remove a check mark next to your games. The check mark means that you wish to play the game.", "|CROSS| to set your game to PLAY or to SIM."),
    ("mynfl_pages", "xb-5", "\"Opponent Match-Up\"", "\"Matchup\""),
    ("mynfl_pages", "xb-5", "\"Primetime Performers\"", "\"Playmakers\""),
    ("mynfl_pages", "xb-5", "\"Injury Reports\"", "\"Injury Report\""),
    ("mynfl_pages", "xb-5", "Team Meeting and Coaches Films", "Team Meeting and Coaches' Film"),
    ("mynfl_pages", "xb-5", "Alternate Methodology, Rehabilitations, and Give Day Off exercises", "Other Training, Rehabilitation, and Day Off"),
    ("mynfl_pages", "xb-5", "will be provided in the \"What is this?\" box to the upper left-hand of the screen", "is shown on the same screen"),
    ("mynfl_pages", "xb-5", "ratings will be listed at the bottom along with", "ratings will be listed along with"),
    ("mynfl_pages", "xb-5", "The numbers at the bottom of the screen show", "The numbers show"),
    ("mynfl_pages", "xb-6", "(which appears on the bottom left of the Free Agents screen)", "(which appears on the Free Agents screen)"),
    ("gamecast", "xb-5", ", and the play-by-play will be described at the bottom. A graphical representation of the team's drive will be displayed. Toggle left and right through the tabs to see drives from other quarters.",
     ". You will see the field with the team's drive, the last play, and the play-by-play. Use |ANALOG| or |DPAD| to see the plays of other quarters."),
    ("mynfl_pages", "xb-6", "Select Off-Season Schedule from the Coach's Desk to bring yourself to a check of the various tasks", "Select Offseason from the MyNFL menu to see the various tasks"),
    ("mynfl_pages", "xb-6", "If that task if unchecked, you can opt to simulate it.", "Press |CROSS| to do it yourself or to set it to SIM."),
    ("mynfl_pages", "xb-6", "the Off-Season Schedule screen", "the MyNFL Offseason screen"),
    ("mynfl_pages", "xb-6", "Using ESPN NFL 2K5's unique 3-D Draft system, all the info", "All the info"),
    ("mynfl_pages", "xb-6", "You'll find yourself surrounded by several monitors, as well as a special PDA. To instantly change focus, move |RANALOG| toward the screen you wish to view.", "To change from one to another, move |RANALOG|."),
    ("mynfl_pages", "xb-6", "Press Right for the Combine Targets screen. Press Down for the Suggested Picks screen.", "Press Right for the Scouted Players screen. Press Down for the Text Scouting screen."),
    ("mynfl_pages", "xb-6", "|B|=> Combine Targets|/B|", "|B|=> Scouted Players|/B|"),
    ("mynfl_pages", "xb-6", "To your right is a summary", "Here is a summary"),
    ("mynfl_pages", "xb-6", "|B|=> Suggested Picks|/B|", "|B|=> Text Scouting|/B|"),
    ("mynfl_pages", "xb-6", "the Front Office will send you messages via your PDA on the top players on their Draft Board", "your scouts text you the top players on their board"),
    # Play Now was the Quick Game
    ("play_now", None, "QUICK GAME", "PLAY NOW"),
    ("play_now", None, "in Quick Game.", "in Play Now."),
    ("play_now", None, "(Quick Game Only)", "(Play Now Only)"),
    ("myplayer", "xb-12", "|B|Player Create|/B|", "|B|MyPlayer|/B|"),
    # options
    ("seven_minutes", None, "1-15 (|U|15|/U|)", "1-15 (|U|7|/U|)"),
    ("", "xb-13", "Off / |U|Occasional|/U| / Frequent", "Off / Occasional / |U|Frequent|/U|"),
    ("", "xb-13", "The Options Menu features eight different options categories that give you total control over your game.", "The Options menu gives you total control over your game."),
    ("", None, "Rookie / |U|Pro|/U| / All Pro / Legend / Custom", "Rookie / Pro / All Pro / Legend / Custom"),
    ("custom_sliders", None, "Rookie / Pro / All Pro / Legend / Custom", "Rookie / Pro / All Pro / Legend / |U|Custom|/U|"),
    ("", "xb-13", "Controls the frequency of injuries. The fuller the slider is, the slower players tire.", "Controls the frequency of injuries. The fuller the slider is, the more often players get hurt."),
    ("", "xb-13", "On Field / Custom : When On, your control pad vibrates in your hands when the player you control absorbs a big hit.", "On Field / Custom : Choose where you hear the game from."),
    ("broadcast", "xb-3", "Iso / Blimp / Custom : Choose from five broadcast camera styles.", "Iso / Blimp / Broadcast / Custom : Choose how you see the field."),
    ("milestones", "xb-3", "|B|Crib Tally|/B|", "|B|Milestones|/B|"),
    ("cheats", "xb-3", "|B|Crib Cheats|/B|", "|B|Cheats|/B|"),
    ("", "xb-12", "The Statbook breaks", "The Stat Book breaks"),
    ("", "xb-8", "the 25 scenarios", "the scenarios"),
    ("", "xb-9", "select Practice from the Pause Menu to alter the Practice Settings", "select Scrimmage from the Pause Menu to alter the Scrimmage Settings"),
    ("", "xb-9", "Practice Mode now has two", "Practice Mode has two"),
    ("", "xb-10", "Highlight Simulation on the Pause Menu", "Highlight Situation on the Pause Menu"),
    ("", "xb-10", "Modify Simulation Settings", "Modify Situation Settings"),
    ("", "xb-1", "by an orange circle", "by a colored circle"),
    ("", "xb-13", "by the orange circular cursor", "by the circular cursor"),
    # a returner nobody controls downs two kicks of three in the end zone, not every one
    ("new_kickoff", "xb-1", "the CPU will automatically down the ball if you do not take control", "the CPU will usually down the ball if you do not take control"),
    ("two_minute_drill", "xb-9", " / Offense Only / Kickoff : ", " / Offense Only / Kickoff / 2-Minute Drill : "),
    ("two_minute_drill", "xb-9", ", or Kickoff to test your Special Teams.",
     ", Kickoff to test your Special Teams, or 2-Minute Drill to play a drive from the 25 with 2:00 on the clock, over and over."),
    # the name of the 2004 game
    ("", "xb-1", "Welcome to ESPN NFL 2K5's in-game instruction manual.", "Welcome to the in-game instruction manual."),
    ("", "xb-2", "any custom ESPN NFL 2K5 teams", "any custom teams"),
    ("", None, "from any team in ESPN NFL 2K5", "from any team in the game"),
    ("", "xb-6", "ESPN NFL 2K5's unique 3-D Draft system", "the unique 3-D Draft system"),
    ("", "xb-12", "added to the ESPN NFL 2K5 lineup", "added to the game's lineup"),
    ("", "xb-12", "to any ESPN NFL 2K5 team", "to any team"),
    ("", "xb-12", "that come with ESPN NFL 2K5", "that come with the game"),
    ("", "xb-13", "ESPN NFL 2K5 offers two alternate", "the game offers two alternate"),
    ("", "xb-13", "deleting ESPN NFL 2K5 files", "deleting files of this game"),
    ("", "xb-14", "Fun ESPN NFL 2K5 stuff.", "Fun stuff."),
    ("", "xb-14", "ESPN NFL 2K5's offensive gameplay", "the game's offensive gameplay"),
    ("old_films", "xb-14", "|B|Offensive Training|/B|", "|B|2004 Offense Video|/B|"),
    ("old_films", "xb-14", "|B|Defensive Training|/B|", "|B|2004 Defense Video|/B|"),
    ("old_films", "xb-14", "watch this video highlighting", "watch this video from 2004 highlighting"),
    ("old_films", "xb-14", "to watch the fundamentals in action", "to watch the fundamentals in a video from 2004"),
    ("", "xb-14", "ins and outs of ESPN NFL 2K5", "ins and outs of the game"),
    ("", "xb-14", "View ESPN NFL 2K5's credits", "View the credits"),
    # signs of a typewriter, and the small mark behind some names. Last: the words above still look for them.
    ("", "xb-7", "FIRST PERSON Football", "FIRST PERSON FOOTBALL"),
    ("", None, "|TM|", ""),
    ("", None, "=> => ", "=> "),
    ("", "xb-5", "=> Stats => ", "=> Statistics: "),
    ("", "xb-1", "|B|#1 - Personnel", "|B|#1: Personnel"),
    ("", "xb-5", "view the injuries -- it's like", "view the injuries: it's like"),
    ("", "xb-5", "(Week 11 - Pro Bowl)", "(Week 11 to Pro Bowl)"),
    ("", None, re.compile(r"(\([^()]*) -- ([^()]*\))"), r"\1 to \2"),
    ("", None, " -- ", ": "),
)
# (what the disc must have, chapter, the paragraph's first words, the paragraphs in its place). Whole paragraphs; () takes it away.
# no default is marked: Auto Save starts On in a new MyNFL where nfl2k5_new_league is on the disc, and that step comes after this one
_SAVE = ("|BULLET| |B|Auto Save|/B|: Off / On : With this On, MyNFL is saved for you when you are back at the Coach's Desk, after a game or after simulated weeks, "
         "to the slot you saved to last. Save once by hand to choose the slot. Go back to the Coach's Desk before you switch off.")
_MUSIC = "|BULLET| |B|Room Music|/B|: |U|Room Only|/U| / Room/Menus / Room/Menus/Game : Choose in which parts of the game the music of the Trophy Room goes on."
_CAREER = "To play this way, turn First Person Football On in the MyCareer settings."
PARAGRAPHS = (
    # what a play's name says: the team books of today, and the books of the historic teams
    ("", "xb-1", "The numbers or letters at the beginning of each play indicate", ("The beginning of a play's name can tell you what the quarterback will do before he passes.",)),
    ("", "xb-1", "The second part of the route refers to the primary receiver", (
        "The rest of the name refers to the primary receiver and the routes (X or Z = receiver, Y = Tight End, Slot = Slot Receiver, RB = Running Back).",)),
    ("", "xb-1", "|BULLET| 50 -- ", ("|BULLET| PA: A \"play action\" play. The QB will fake a handoff to the running back before passing. (Example: \"PA Z Deep Post\")",)),
    ("", "xb-1", "|BULLET| 90 -- ", ("|BULLET| Boot: The QB will fake a handoff and then roll out to one side before passing. (Example: \"PA Boot\")",)),
    ("", "xb-1", "|BULLET| PA -- ", ("|BULLET| Sprint: The QB will roll out to one side before passing. (Example: \"Sprint Y Sail\")",)),
    ("", "xb-1", "|BULLET| RO -- ", ("|BULLET| Screen: A short pass behind a wall of blockers. (Example: \"Y Screen\")",)),
    ("", "xb-1", "|BULLET| PA-RO -- ", ("|BULLET| Historic teams also have plays that begin with 50 (a 5-step drop), 90 (a 3-step drop), or RO (the QB will \"roll out\").",)),
    ("", "xb-6", "|BULLET| To sort the players by their original order, press |CIRCLE|", ()),
    ("mynfl_pages", "xb-5", "|BULLET| On this screen, the \"Cap Room\" figure shows", (
        "|BULLET| On this screen, \"He Asks For\" shows the player's salary demands, \"Cap Room After This\" the money you have left with your offer, and the \"His Interest\" bar how much he likes it.",)),
    ("mynfl_pages", "xb-5", "|BULLET| Adjust the Salary and Contract Years press", (
        "|BULLET| Use |ANALOG| or |DPAD| to highlight a line and change it, or pull |R1| to match his terms. When you think your offer is fair, press |CROSS| to officially make it.",)),
    ("get_the_mod", "xb-14", "|B|Game Registration|/B|", ("|B|Get the Mod|/B|",)),
    ("get_the_mod", "xb-14", "Register your game at ", ("Scan the code on this page with your phone to get the mod and its newest version.",)),
    ("no_downloads", "xb-12", "|B|=> Downloaded Rosters|/B|", None),
    ("autosave", "xb-5", "|BULLET| |B|First Person Football|TM||/B|:", (_SAVE,)),
    ("mycareer", "xb-7", "Before and after the snap:", (_CAREER, "Before and after the snap:")),
    ("", "xb-13", "|BULLET| |B|Sound|/B|: Mono / Stereo", ()),
    ("", "xb-13", "|BULLET| |B|Progressive Scan|/B|:", ()),
    ("room_music", "xb-13", "|BULLET| |B|Crib Music|/B|:", (_MUSIC,)),
    ("no_shop", "xb-3", "Track your Milestone and Fantasy point total.", ("Follow the milestones and the fantasy points you have earned in this game. Milestones put trophies into your Trophy Room.",)),
    ("no_shop", "xb-3", "If you've managed to unlock some game cheats", ("Switch the game's cheats on and off here. All of them are open. While a cheat is on, your VIP earns no stats and no milestones.",)),
    ("no_shop", "xb-11", "|B|The Crib|TM||/B|", ("|B|Trophy Room|/B|",)),
    ("no_shop", "xb-11", "Select this option to visit your personalized pad", ("Look at your trophies without leaving the mode.",)),
    ("no_shop", "xb-5", "|B|The Crib|TM||/B|", ("|B|Trophy Room|/B|",)),
    ("no_shop", "xb-5", "During Franchise mode, you will undoubtedly unlock", ("Milestones in MyNFL put trophies into your Trophy Room. Select this option to look at them. (See Trophy Room)",)),
    ("draft_clock", "xb-6", "|BULLET| Press |TRIANGLE| to sort by highlighted column. Press again to sort in reverse order.", ("|BULLET| Click |L3| to sort by highlighted column. Click again to sort in reverse order.",)),
    ("draft_clock", "xb-6", "|BULLET| To have the assistant coach automatically handle the draft for you", (
        "|BULLET| To have the assistant coach automatically handle the draft for you, press |START|.",
        "|BULLET| Every other team has a minute for its pick. Press |TRIANGLE| to see that pick now, or |SQUARE| to go on to your own next pick.",
        "|BULLET| When you are on the clock, press |TRIANGLE| to have your pick made for you.")),
    ("line_slide", "xb-1", "|R3| (Click) Flip routes", ("|R3| (Click) Flip routes ", "|L1| / |R1| Slide the pass protection to the left / to the right")),
)
_B = ("b", "")
_P = lambda *lines: tuple(("p", line) for line in lines)      # noqa: E731
ROOM = (("t", "TROPHY ROOM"), ("h", "|U|TROPHY ROOM|/U|"),
        *_P("Your VIP's own room. Every milestone you reach on the field puts a trophy into one of its five cabinets."), _B,
        *_P("|ANALOG| or |DPAD| Walk", "|RANALOG| Look around from where you stand", "|L1| Zoom in - Combine this with |RANALOG|",
            "|CROSS| Open the cabinet you stand at", "|START| Open the room's menu"), _B, ("n", ""),
        *_P("|B|Cabinets|/B|", "|BULLET| Player Trophies: for what a certain player does in a game.",
            "|BULLET| Team And User Trophies: for team feats and for your own plays, games and career. They fill two cabinets.",
            "|BULLET| Primetime Trophies: for the greatest games.", "|BULLET| MyNFL Trophies: for what your team and its players win in MyNFL.",
            "|BULLET| Use |ANALOG| or |DPAD| to choose a spot and press |CROSS| to look at the trophy."), _B,
        *_P("|B|A trophy up close|/B|", "|BULLET| Press |CROSS| to turn it and |TRIANGLE| to turn it back.",
            "|BULLET| Click |R3| to hide or show the words.", "|BULLET| Press |CIRCLE| to return to the cabinet."), _B, ("n", ""),
        *_P("|B|User Card|/B|", "Every category with the milestones you have reached and the ones still open.",
            "|BULLET| User Play: great plays made during a game.", "|BULLET| User Game: great numbers in one game.",
            "|BULLET| User Career: numbers from all of your games together.", "|BULLET| Primetime: phenomenal games.",
            "|BULLET| MyNFL: what your players and your team achieve in MyNFL.", "|BULLET| Player: feats of one certain player.",
            "|BULLET| Team: feats of one certain team.", "|BULLET| Menu: things to find and to try in the menus."), _B,
        *_P("|B|Milestone Info|/B|", "Which game settings count for each kind of milestone."), _B,
        *_P("|B|Exit|/B|", "Leave the room."))
ROOM_CHAPTER, ROOM_NEEDS = "xb-4", {"no_shop", "trophy_room", "mynfl"}
ROOM_ROWS = (115, "THE CRIB|TM|", "|B|Home Theater|/B|")      # the original chapter: paragraphs, its first, one near its end
MOD_LINE = next(new[0] for _needs, _key, start, new in PARAGRAPHS if start.startswith("Register your game"))


def _corrected(key, rows, have):
    out, skip, there = [], False, {text for _kind, text in rows}
    for kind, text in rows:
        if skip:                                              # the line under a heading that went away, and the space behind it
            if kind == "p" or kind == "b":
                skip = kind == "p"
                continue
            skip = False
        for needs, chapter, start, new in PARAGRAPHS:
            if chapter != key or needs and needs not in have or not text.startswith(start):
                continue
            if new and any(line in there for line in new if line != text):
                continue                                      # it is there already
            if new is None:
                skip = True
            else:
                out += [(kind, line) for line in new]
            break
        else:
            for needs, chapter, old, new in WORDS:
                if chapter in (None, key) and (not needs or needs in have):
                    text = old.sub(new, text) if isinstance(old, re.Pattern) else text.replace(old, new)
            out.append((kind, text))
    return tuple(out)


def _wanted(chapter, have):
    rows = chapter.rows
    if chapter.key == ROOM_CHAPTER and ROOM_NEEDS <= have and len(rows) == ROOM_ROWS[0] and rows[0][1] == ROOM_ROWS[1] and ("p", ROOM_ROWS[2]) in rows:
        return ROOM
    if chapter.key == "xb-15" or rows == ROOM:                # Xbox Live: the program does not list this chapter any more
        return rows
    return _corrected(chapter.key, rows, have)


def correct(data, have):
    """The file with every correction this disc needs; the same bytes when there is nothing (left) to correct."""
    out = bytearray(data)
    for chapter in read(data):
        rows = _wanted(chapter, have)
        if rows != chapter.rows:
            out[chapter.at:chapter.at + chapter.size] = _write(data, chapter, rows)
    return bytes(out)


def status(data, have):
    """'applied' (nothing left to correct), 'retail', or 'foreign'."""
    try:
        if correct(data, have) != data:
            return "retail"
        return "applied"
    except (ManualError, UnicodeDecodeError, struct.error):
        return "foreign"


def _entry(archive):
    found = [entry for entry in archive.entries if entry.name_id == FILE_ID]
    _require(len(found) == 1, "the disc has no Game Manual")
    return found[0].virtual_offset, archive.read(found[0].virtual_offset, found[0].size)


def _archive(target, writable=False):
    from .nfl2k5_espn_wipes_boards import _outer_image
    return _outer_image()(target, writable=writable)


def image_status(target, payload):
    with _archive(target) as archive:
        return status(_entry(archive)[1], facts(payload))


def apply_to_image(target, payload):
    """Correct the manual on a private build copy whose program is ``payload``; replay is a no-op."""
    have = facts(payload)
    with _archive(target, writable=True) as archive:
        at, data = _entry(archive)
        new = correct(data, have)
        if new != data:
            archive.write(at, new)
        _require(_entry(archive)[1] == new and correct(new, have) == new, "the Game Manual did not read back")
    return dict(owner=OWNER, status="applied", changed=new != data, chapters=[a.key for a, b in zip(read(data), read(new)) if a.rows != b.rows], facts=sorted(have))


__all__ = ["OWNER", "FILE_ID", "ManualError", "read", "facts", "correct", "status", "image_status", "apply_to_image"]
