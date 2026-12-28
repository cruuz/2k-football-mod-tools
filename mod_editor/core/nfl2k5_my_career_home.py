"""MyCareer Career Home (job ui1; 2026-10-17). EXPERIMENTAL / UNWITNESSED.

A menu of its own for MyCareer.

What it is
----------
* The MyCareer Apartment's descriptor becomes **Career Home**: six section rows (Play next game, Schedule, Practice,
  MyPlayer, Upgrades, Settings + Save) plus Quit to Menu, all inside the native seven-row window, and a live panel
  on the right drawn after the native list: MyPlayer's name, position and club; three chips (overall from the
  game's own unboosted overall, XP, depth chart spot with starter/backup); the next game and its date; this
  season's stat line (the Player Card's season bank).
* Club colours: the header card is a gradient from the club's primary to its secondary colour and every card has
  an accent bar, from the retail colour accessors (0x68D70 / 0x68DC0).
* Full-colour art: the MyPlayer position photo (FRONTEND ``position_photos_*``) and the helmet silhouette
  (FRONTEND_SYNC ``ghostlogo_h``), textures the front end already holds, found by name each frame and drawn as
  textured quads. Nothing is loaded or allocated; if a texture or the font is absent that piece is skipped.
* Panels and art use the retail immediate path the text itself uses (2D2A0 begin, 2CBE0 colour, 2CB90 UV,
  2CA70 vertex, 2CA00 end) with an aligned stack copy of a loaded font's material, like the player star.
* **Schedule** (job mcs; 2026-10-18) opens a native
  list of the season's weeks (Week 1 .. the image's last regular week, then Wild Card, Divisional, Conference and
  Super Bowl). The cursor starts on this week and the native list scrolls; beside each visible week a card shows the
  club's game from the league grid MyCareer plays from: "vs"/"@" opponent, date and kickoff, and for a played game
  the result and score (W 27-20) from the game's own cell scores; bye weeks and unset playoff rounds say so. This
  week's card takes the club gradient, a scroll bar shows the position, the footer gives the club's regular-season
  record. A does nothing, B goes back. Everything is read only; nothing is stored.
* **Settings + Save** opens a native sub-list: Settings, Save, Sim to next appearance, Start MyPlayer,
  **Change His Look** (b81: the player creator's look pages for the player he already is), Around the League (Team
  Rosters, League Leaders and the **Classic Apartment**, the old nine-row Apartment, unchanged, with its two info lines)
  and Quit to Menu.
* Every row except the two screen openers is an existing MyCareer row action. B on Career Home is MyCareer's own
  quit question (the descriptor is still the Apartment); B on the sub-list, the Classic Apartment and (with Career
  Home) Upgrades goes back. The controller port rule is MyCareer's (the pad that pressed A owns MyPlayer).
* Native rows draw the first word heavy and the rest light with no space (retail ESPN style, PLAY|NEXTGAME), so
  the new labels are chosen to read that way.

Where it lives
--------------
The complete allocator union has no free code or writable bytes (job ui1 ledger, 10/17). Career Home is one
preloaded writable+executable section (flags 0x07, like retail ``.data``) in the scale-out image's single
optional extra section slot: the music section's descriptor slot, name and already-zero file gap
(``VA 0x14BC000``, raw ``nfl2k5_xbe_space.FILE_SIZE``). The jukebox music library uses the same slot, so the two
are mutually exclusive. An image without Career Home keeps exactly its bytes and 28 sections. The MyCareer code
is not changed; only its Apartment descriptor (template data) names this owner's title, rows and handler.

Section block: 128-byte header (magic, content length, content SHA-256, zeros), then the content (the title and
the Career Home row table at fixed offsets, machine code, UTF-16 strings, three descriptors and two more row tables,
the schedule's rows and week labels last), then zero padding to ``SIZE``. Resident cost: ``SIZE`` bytes
of preloaded executable memory; no disc resource, no heap allocation.
"""
from __future__ import annotations

import hashlib
import struct

from . import nfl2k5_my_career as legacy
from . import nfl2k5_my_career_creator as creator
from . import nfl2k5_my_career_home_code as assembly
from . import nfl2k5_my_career_home_code_b780 as released_assembly
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_my_career_home"
EVIDENCE = "EXPERIMENTAL"
VA = space.DATA_VA + space.PAGE          # the music section's address (an unmapped hole in every scale-out image)
RAW = space.FILE_SIZE                    # its zero file gap
# 0x3000 since job mcs (the Schedule screen; ui1 used 0x2000). The music slot's file gap and VA hole hold 0x10000.
RELEASED_SIZE = 0x3000                   # beta 79, beta 80 and the beta 81 test builds before Request Trade
# 0xD000 since Request Trade, Request Release and the player creator (12/22): code, texts, archetypes, the label of
# every bank face, run-time tables.
SIZE = 0xD000
# The b775 UI1 writer predates Schedule. Its complete relocated and padded section is pinned here
# so the allocator can preserve it when another owner appends, without treating any short section as UI1.
UI1_SIZE = 0x2000
UI1_BLOCK_SHA256 = "44bf7a78075578fe65ff67bb7952906be84e48fc1890b3d35565179bc3b4a673"
FLAGS = 0x07                             # writable | preload | executable (retail .data uses the same flags)
HEADER = 128
MAGIC = space.HOME_SECTION_MAGIC
CONTENT_VA = VA + HEADER

UI_LABEL = "MyCareer Hub (test)"
BUILD_CAPTION = UI_LABEL
HELP_TEXT = (
    "EXPERIMENTAL / UNWITNESSED. MyCareer's Apartment becomes the MyCareer Hub: Play next game, Schedule, Practice, "
    "MyPlayer, Upgrades, Settings and save, and Quit, with no scrolling, and a live panel with MyPlayer's club, "
    "overall, XP, depth chart spot, next game and this season's stats. Trade + Release asks for a trade to a club "
    "where MyPlayer would start, or for a release and a contract with any of the 32 clubs. Schedule lists the club's season week by week "
    "with opponents, dates and results. As a receiver, your CPU quarterback now sees where you really are, and B before the "
    "throw calls for the ball. When the pass is on its way to you, let go of the stick and your player runs to the ball "
    "and catches it by himself. Settings, Save + League holds career settings, including played and "
    "simulated quarter lengths, save, Change His Look (face, hair, helmet and equipment at any time), Team Rosters, "
    "League Leaders and the Classic Apartment. Uses the optional extra "
    "executable section, so it cannot be combined with a jukebox music library.")

# Native list descriptor fields shared with every MyCareer screen: the retail 'navigation' layout name, its
# standard binding table, the standard content rectangle, and flags 0x13 (0x10 lets B reach the handler).
LAYOUT, BINDINGS, FRAME = 0xE7F928, 0xAA281C, (0x02400044, 0x018D0052)
PRACTICE_LABEL = 0xE9C3BC  # the retail "Practice" literal MyCareer's Apartment already uses

HOME_TITLE, RELEASED_HOME_TITLE = "MyCareer Hub", "Career Home"   # the page's name since beta 82; beta 80's section keeps its own
STRINGS = (
    # Native rows draw the first word heavy and the rest light, with no space
    # (retail ESPN style: PLAY|NEXTGAME), so labels are chosen to read that way.
    ("home_text_more", "Settings + Save"),
    ("home_text_quit", "Quit to Menu"),
    ("home_text_classic", "Classic Apartment"),
    ("home_text_next", "NEXT GAME"),
    ("home_text_season", "THIS SEASON"),
    ("home_text_overall", "OVERALL"),
    ("home_text_xp", "XP"),
    ("home_text_starter", "STARTER"),
    ("home_text_backup", "BACKUP"),
    ("home_text_none", "No game scheduled"),
    ("home_text_options_note", "B: back to Career Home"),
    ("home_fmt_matchup", "%s at %s"),
    # Full-colour art already resident in the front end (no load): the FRONTEND
    # position photos (outer 9) and the FRONTEND_SYNC helmet silhouette (outer 8).
    ("home_tex_ghost", "ghostlogo_h"),
    ("home_tex_qb", "position_photos_qb"), ("home_tex_k", "position_photos_k"),
    ("home_tex_wr", "position_photos_wr"), ("home_tex_rb", "position_photos_rb"),
    ("home_tex_te", "position_photos_te"), ("home_tex_def", "position_photos_def"),
    # Schedule (job mcs). Row labels follow the native heavy/light style (WEEK|1, WILD|CARD).
    ("home_text_schedule", "Schedule"),
    ("home_title_schedule", "Season Schedule"),
    ("home_text_bye", "BYE WEEK"),
    ("home_text_tbd", "TBD"),
    ("home_text_nogame", "NO GAME"),
    ("home_text_now", "THIS WEEK"),
    ("home_text_pre", "PRESEASON"),
    ("home_fmt_home", "vs %s"),
    ("home_fmt_away", "@ %s"),
    ("home_fmt_date", "%u/%u/%u at %u:%02u"),
)
# Request Trade and Request Release (tools/mycareer_home/moves.c). Plain sentences, what happened and what to do.
MOVE_STRINGS = (
    ("home_text_moves", "Trade + Release"),
    ("home_text_trade", "Request Trade"),
    ("home_text_release", "Request Release"),
    ("home_text_back", "Back"),
    ("home_title_offers", "Trade Offers"),
    ("home_title_clubs", "Choose Your Team"),
    ("home_text_moves_note", "Nothing changes until you say Yes to a team."),
    ("home_text_offers_note", "A: ask for this trade   B: back"),
    ("home_text_clubs_note", "A: sign with this team   B: stay where you are"),
    ("home_text_no_club", "You have no team, so nobody can trade you. Choose Request Release to sign with any team."),
    ("home_text_reserve", "You are on a reserve list. You can move again when you are back on the active roster."),
    ("home_text_prospect", "You have no team yet. You can move after the draft."),
    ("home_text_deadline", "The trade deadline has passed. You can ask for a trade again after the season."),
    ("home_text_none_fit", "No team fits right now. A team needs a starting spot for you, room on its roster and "
                           "under the cap, and a fair return for your team. Try again another week."),
    ("home_text_injured", "You are injured. No team will trade for you until you are healthy."),
    ("home_text_week", "Your team has already played this week. Finish the other games of this week first?"),
    ("home_text_failed", "The teams could not complete this trade. Nothing has changed."),
    ("home_text_full", "This team could not make room for you. You are still where you were. Choose another team."),
    ("home_text_release_ask", "Ask your team to release you? You then choose any team. You stay with your team until "
                              "you sign."),
)
# Retail position codes 0..16: QB K P WR CB FS SS HB FB TE OLB ILB C G T DT DE. Linemen have no photo.
PHOTOS = ("qb", "k", "k", "wr", "def", "def", "def", "rb", "rb", "te", "def", "def", None, None, None, "def", "def")
# (label, MyCareer or own action). Six sections and Quit: the native window shows seven rows.
HOME_ROWS = (("play_text", "home_play_open"), ("home_text_schedule", "home_schedule_open"),
             (PRACTICE_LABEL, "home_practice_open"), ("card_text", "mode_card"),
             ("m3_upgrade_text", "m3_upgrade_open"), ("home_text_moves", "home_moves_open"),
             ("home_text_more", "home_options_open"))
RELEASED_HOME_ROWS = (("play_text", "mode_play_row"), HOME_ROWS[1], (PRACTICE_LABEL, "mode_practice"), *HOME_ROWS[3:5],
                      ("home_text_more", "home_options_open"), ("home_text_quit", "mode_quit"))
OPTION_ROWS = (("m3_settings_text", "mode_settings_open"), ("save_text", "mode_save_menu"),
               ("sim_appearance_text", "mode_sim_appearance"), ("start_text", "mode_start"),
               ("home_text_classic", "home_classic_open"), ("m3_back_text", "m3_back"))
# Quit to Menu is this list's last row since Trade + Release took its place on the first screen (B on Career Home asks
# the same question, B here goes back).
QUIT_ROW = ("home_text_quit", "mode_quit")
# b81: the creator's look pages for MyPlayer; Classic Apartment moved to Around the League for it.
LOOK_ROW = ("home_text_look", "home_look_open")
MOVE_ROWS = (("home_text_trade", "home_trade_open"), ("home_text_release", "home_release_open"),
             ("home_text_back", "home_back"))
MOVE_DESCRIPTORS = (("home_moves", "home_text_moves", "home_moves_rows"),
                    ("home_offers", "home_title_offers", "home_offer_rows"),
                    ("home_clubs", "home_title_clubs", "home_club_rows"))
# Run-time memory inside this section (the only words its code writes outside the stack): the trade record handed to the
# native executor, up to three offers of six words, and the two row tables the code fills when their screen opens.
OFFERS, CLUBS = 3, 32
MOVE_RAM = (("home_record", 0x3C), ("home_offer", 24 * OFFERS), ("home_offer_count", 4),
            ("home_offer_rows", 52 * (OFFERS + 2)), ("home_club_rows", 52 * (CLUBS + 1)),
            ("home_practice", 28 + 2 * 80))  # home.c home_practice_open: the depth order to put back after a practice
# CPU quarterback to MyPlayer, and calling for the ball (tools/mycareer_home/target.c): 0x224CF0 hands the CPU passer's
# target grid (0x19B2F7) and the receiver code (0x228961) a receiver's planned route. The function is rewritten in place
# (its own 41 bytes and the 7 alignment NOPs after them): while a career is live (MyCareer phase 3, so this section is
# in memory, on-demand loader included) it continues in home_plan; otherwise it does the native search itself.
PLAN_VA = 0x00224CF0
PLAN_RETAIL = bytes.fromhex("33c0ba9065c1003b0a741281c2980000004081fa8868c1007ced33c0c369c098000000059c65c100c390909090909090")
CALL_RAM = ("home_call", 80)
# First Person Football (tools/mycareer_home/first.c): the eyes are MyPlayer's own. The places in the game's helmet view,
# which only runs with that setting on, ask for MyCareer's phase 3 first (this section is in memory then) and else
# go the native way.
#  - 0x7DB97, once a frame, calls the left stick's 0x7D9D0: now the 11 bytes at 0x7D982 (alignment NOPs behind a function),
#    which continue in home_first through the five NOPs in front of 0x7D9D0;
#  - 0x7D4AB, "is First Person on?" of the event that hands the eyes to the next man under the stick: now the 14 NOPs at
#    0x7D832, which answer no in a career.
FIRST_CALL, FIRST_FRAME, FIRST_JUMP, FIRST_STICK = 0x7DB97, 0x7D982, 0x7D9CB, 0x7D9D0
FIRST_EVENT, FIRST_ASKED, FIRST_ON = 0x7D4AB, 0x7D832, 0x627C0
# 0x260AA0, "First Person" among the game's criteria for its scenes, stays the game's own: halftime (0xA2360, 0x63810) asks the
# bare setting too, and with another answer here its scenes had no end while MyPlayer was on the bench (b82).
# The player creator (tools/mycareer_home/creator.c, nfl2k5_my_career_creator): two screens the code draws itself (no native
# rows); the look screen uses the native editor's layout, whose window shows the live player.
CREATOR_LAYOUT = 0xEAF344
CREATOR_SCREENS = (("home_build", "New Player", LAYOUT, BINDINGS), ("home_look", "Player Look", CREATOR_LAYOUT, 0))
CREATOR_FLAGS = 0x53
CREATOR_ENTRY = 5                        # home_handler + 5 opens it (mode_create)
DESCRIPTORS = (("home_classic", "apartment_text", "hub_rows"), ("home_options", "home_text_more", "home_options_rows"),
               ("home_schedule", "home_title_schedule", "home_schedule_rows"))
LEAGUE_TITLE = "Around the League"
# Rows and titles of three words or more (nfl2k5_my_career_mode.menu_label: the native style gives a space no width).
GAPPED = frozenset(("home_text_more", "home_text_quit", "home_text_league", "home_text_look", "home_title_clubs"))
MAX_VISIBLE_ROWS = 7
# Schedule rows: the image's regular weeks (the stage table's Season row byte +4, which the 18-week season owner
# raises from 17), then the four postseason rounds, in grid-row order. The runtime reads the same byte.
SEASON_WEEKS_VA = 0x005151C4
PLAYOFF_ROUNDS = ("Wild Card", "Divisional", "Conference", "Super Bowl")
GRID_ROWS = 22
# Front block (job mcs). MyCareer's LZ-compressed RW template stores three of this section's addresses: the
# Apartment's title, its row table and its handler. They sit at fixed offsets ahead of the code (the title in
# TITLE_ROOM bytes, then the Career Home row table with room for the native window's seven rows and the end marker,
# then the code, whose first byte is the handler), so no change to this section's code or tables moves them and
# MyCareer's code block keeps its size (11 spare bytes at the b775 VAs, 7 on the retail test image, as with ui1).
TITLE_ROOM = 32
FRONT = TITLE_ROOM + 52 * (MAX_VISIBLE_ROWS + 1)
CODE_VA = CONTENT_VA + FRONT


def season_weeks(payload):
    weeks = XbeImage(payload).read(SEASON_WEEKS_VA, 1)[0]
    _require(weeks in (17, 18), f"Career Home schedule: unexpected regular season length {weeks}")
    return weeks


def legacy_mode():
    from . import nfl2k5_my_career_mode as mode
    return mode


def schedule_labels(weeks):
    _require(weeks in (17, 18), f"Career Home schedule: unexpected regular season length {weeks}")
    return tuple(f"Week {i}" for i in range(1, weeks + 1)) + PLAYOFF_ROUNDS


def _require(ok, message):
    if not ok:
        raise ValueError(message)


# b780 n6: beside the beta-79 MyCareer this section reads "previous" (it links to that runtime's labels)
PREVIOUS_REFUSAL = ("Career Home on this disc belongs to a beta 79 or beta 80 MyCareer, so this release cannot update it in "
                    "place. Rebuild from your retail game to get this release's MyCareer and Career Home.")


def career_labels(payload):
    """MyCareer's label addresses for this image (independent of the Career Home variant), plus the image's regular
    season length for the schedule rows (``season_weeks``; not an address)."""
    from . import nfl2k5_my_career_mode as mode
    code, data = legacy.allocations(payload)
    # b780 n6: the installed MyCareer revision's labels (beta-79's on a v0.8 executable)
    return {**mode.installed_labels(payload), "state": data["va"], "m3": mode.EXTRA_VA,
            "season_weeks": season_weeks(payload)}


def code_for(career):
    """Section content and labels. ``career`` is MyCareer's label map for the same image.

    Only the schedule's row table contents and week labels depend on ``career["season_weeks"]`` (default 18); they
    are the last bytes of the content, so every label address (the Apartment fields MyCareer's template names
    included) is the same for either season length."""
    weeks = career.get("season_weeks", 18)
    released = career.get("career_beta", 81) < 81
    runtime = released_assembly if released else assembly
    limit = RELEASED_SIZE if released else SIZE
    out = bytearray(FRONT) + runtime.CODE
    labels = {name: CODE_VA + offset for name, offset in runtime.LABELS.items()}
    title = ((RELEASED_HOME_TITLE if released else HOME_TITLE) + "\0").encode("utf-16le")
    _require(len(title) <= TITLE_ROOM, "Career Home title does not fit its fixed room")
    out[:len(title)] = title
    labels["home_title"], labels["home_rows"] = CONTENT_VA, CONTENT_VA + TITLE_ROOM

    def reserve(name, size):
        out.extend(bytes((-len(out)) % 4))
        labels[name] = CONTENT_VA + len(out)
        out.extend(bytes(size))
        return labels[name] - CONTENT_VA

    strings = STRINGS if released else (*STRINGS, ("home_text_league", LEAGUE_TITLE), ("home_text_look", "Change His Look"), *MOVE_STRINGS)
    for name, value in strings:
        if name == "home_text_more" and not released:
            value = "Settings, Save + League"
        if name == "home_text_options_note" and not released:
            value = "B: back to MyCareer Hub"
        if not released and name in GAPPED:
            value = legacy_mode().menu_label(value)
        content = (value + "\0").encode("utf-16le")
        at = reserve(name, len(content))
        out[at:at + len(content)] = content
    at = reserve("home_photo_names", 4 * len(PHOTOS))
    struct.pack_into("<17I", out, at, *(labels["home_tex_" + key] if key else 0 for key in PHOTOS))
    names = {**career, **labels}

    def rows(name, content, limit=MAX_VISIBLE_ROWS):
        _require(len(content) <= limit, f"{name}: more rows than the native window shows")
        at = labels[name] - CONTENT_VA if name == "home_rows" else reserve(name, 52 * (len(content) + 1))
        for i, (label, action) in enumerate(content):
            label = names[label] if isinstance(label, str) else label
            if isinstance(action, int) or action == "home_league":
                dest = action if isinstance(action, int) else labels[action]
                struct.pack_into("<3I", out, at + 52 * i, 0, label, dest)
            else:
                struct.pack_into("<13I", out, at + 52 * i, 9, label, *([0] * 8), names[action], 0, 0)
        struct.pack_into("<I", out, at + 52 * len(content), 3)

    rows("home_rows", RELEASED_HOME_ROWS if released else HOME_ROWS)
    descriptors = DESCRIPTORS
    if released:
        rows("home_options_rows", OPTION_ROWS)
    else:
        from . import nfl2k5_my_career_mode as mode
        reserve("home_league", 44)
        rows("home_options_rows", (*OPTION_ROWS[:4], LOOK_ROW, ("home_text_league", "home_league"), QUIT_ROW))
        rows("home_league_rows", (*((label, target) for _, label, target in mode.LEAGUE_ROWS), *OPTION_ROWS[4:]))
        rows("home_moves_rows", MOVE_ROWS)
        for name, _title, _table in MOVE_DESCRIPTORS:
            reserve(name, 44)
        # Constant tables first: the variables must not share a 4 KB page with code. xemu retranslates a page of code
        # that is written to in the middle of the instruction and drops an x87 result on the way.
        for name, table in creator.tables():
            at = reserve(name, len(table))
            out[at:at + len(table)] = table
        first = len(out)
        for name, size in (*MOVE_RAM, CALL_RAM, *creator.RAM):
            if name in ("home_offer_rows", "home_face_worn"):
                # The offers' rows and the creator's marks lie in the club list's rows: each is filled anew when its
                # screen opens, and none of the three screens can be on top of another.
                _require(size <= dict(MOVE_RAM)["home_club_rows"], f"{name} does not fit the club list's rows")
            else:
                reserve(name, size)
        labels["home_offer_rows"] = labels["home_face_worn"] = labels["home_club_rows"]
        _require((CONTENT_VA + first) >> 12 > (CODE_VA + len(runtime.CODE) - 1) >> 12, "variables share a page with code")
        for name, title, layout, binding in CREATOR_SCREENS:
            title = (title + "\0").encode("utf-16le")
            at = reserve(name + "_title", len(title))
            out[at:at + len(title)] = title
            at = reserve(name, 44)
            struct.pack_into("<11I", out, at, labels[name + "_title"], 0, labels["creator_handler"], 0, 0, 0, layout, binding,
                             *FRAME, CREATOR_FLAGS)
        descriptors = (*DESCRIPTORS, ("home_league", "home_text_league", "home_league_rows"), *MOVE_DESCRIPTORS)
    # The schedule table goes last (its length and labels depend on the season length): reserve its address now,
    # after the descriptors, so nothing before it moves.
    for name, title, table in DESCRIPTORS:
        reserve(name, 44)
    weekly = schedule_labels(weeks)
    labels["home_schedule_rows"] = CONTENT_VA + len(out)
    week_names = []
    out.extend(bytes(52 * (GRID_ROWS + 1)))  # room for the longest season; the unused tail stays zero
    for i, text in enumerate(weekly):
        week_names.append("home_week_%d" % i)
        content = (text + "\0").encode("utf-16le")
        at = reserve(week_names[-1], len(content))
        out[at:at + len(content)] = content
    names = {**career, **labels}
    at = labels["home_schedule_rows"] - CONTENT_VA
    for i, name in enumerate(week_names):
        struct.pack_into("<13I", out, at + 52 * i, 9, names[name], *([0] * 8), names["home_schedule_row"], 0, 0)
    struct.pack_into("<I", out, at + 52 * len(week_names), 3)
    for name, title, table in descriptors:
        struct.pack_into("<11I", out, labels[name] - CONTENT_VA, names[title], 0, labels["home_handler"], 0,
                         names[table], 0, LAYOUT, BINDINGS, *FRAME, 0x13)
    symbols = {"code": CODE_VA, "": 0, **career, **labels}
    for off, kind, symbol, value in runtime.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", out, FRONT + off)[0]
        if kind == 2:
            target -= CODE_VA + off
        struct.pack_into("<I", out, FRONT + off, target & 0xFFFFFFFF)
    _require(HEADER + len(out) <= limit, f"Career Home needs {HEADER + len(out)} bytes; its section has {limit}")
    # The section's size is read back from the sealed content length (section_size).
    _require(released or HEADER + len(out) > RELEASED_SIZE, "Career Home would read as the released section")
    labels["content_end"] = CONTENT_VA + len(out)
    return bytes(out), labels


def plan_site(career, labels):
    """(VA, retail bytes, installed bytes) of the route-plan lookup."""
    body = b"\x83\x3d" + struct.pack("<I", career["state"] + 24) + b"\x03"                    # cmp [phase], 3
    body += b"\x0f\x84" + struct.pack("<i", labels["home_plan"] - (PLAN_VA + 13))               # je home_plan
    body += bytes.fromhex("ba9c65c100")                                                         # mov edx, first record + 0xC
    body += bytes.fromhex("394af4" "7410" "81c298000000" "81fa9468c100" "7ced" "31d2" "89d0" "c3")
    return PLAN_VA, PLAN_RETAIL, body.ljust(len(PLAN_RETAIL), b"\x90")


def first_sites(career, labels):
    """(VA, retail bytes, installed bytes) of the First Person places."""
    def near(op, at, to):
        return op + struct.pack("<i", to - at - len(op) - 4)
    phase = b"\xa1" + struct.pack("<I", career["state"] + 24) + b"\x34\x03"                       # eax 0 in a career's game
    frame = phase + bytes((0x74, FIRST_JUMP - FIRST_FRAME - 9, 0xEB, FIRST_STICK - FIRST_FRAME - 11))
    asked = phase + near(b"\x0f\x85", FIRST_ASKED + 7, FIRST_ON) + b"\xc3"
    return ((FIRST_CALL, near(b"\xe8", FIRST_CALL, FIRST_STICK), near(b"\xe8", FIRST_CALL, FIRST_FRAME)),
            (FIRST_FRAME, b"\x90" * 14, frame.ljust(14, b"\x90")),
            (FIRST_JUMP, b"\x90" * 5, near(b"\xe9", FIRST_JUMP, labels["home_first"])),
            (FIRST_EVENT, near(b"\xe8", FIRST_EVENT, FIRST_ON), near(b"\xe8", FIRST_EVENT, FIRST_ASKED)),
            (FIRST_ASKED, b"\x90" * 14, asked))


def code_sites(career, labels):
    """Every place in the game's own code that this owner rewrites: (VA, retail bytes, installed bytes)."""
    return (plan_site(career, labels), *first_sites(career, labels))


def apartment_fields(labels):
    """The three Apartment descriptor words MyCareer's template takes from this owner."""
    return {"title": labels["home_title"], "handler": labels["home_handler"], "rows": labels["home_rows"]}


def section_size(block):
    """Bytes of the section this block belongs to: the releases before Request Trade used RELEASED_SIZE."""
    return RELEASED_SIZE if struct.unpack_from("<I", block, 8)[0] <= RELEASED_SIZE - HEADER else SIZE


def installed_size(payload):
    return section_size(payload[RAW:RAW + HEADER])


def _block(content):
    block = bytearray(SIZE)
    block[:8] = MAGIC
    struct.pack_into("<I", block, 8, len(content))
    block[12:44] = hashlib.sha256(content).digest()
    block[HEADER:HEADER + len(content)] = content
    return bytes(block)


def _block_content(block):
    _require(len(block) >= HEADER and block[:8] == MAGIC, "foreign Career Home section magic")
    size, room = struct.unpack_from("<I", block, 8)[0], section_size(block)
    _require(0 < size <= room - HEADER and len(block) >= room, "foreign Career Home section size")
    content = block[HEADER:HEADER + size]
    _require(block[12:44] == hashlib.sha256(content).digest() and not any(block[44:HEADER])
             and not any(block[HEADER + size:]), "foreign Career Home section seal/padding")
    return content


def _descriptor(block, payload=None):
    _header, name, refs = space.scale_music_slots(payload)
    flags = FLAGS
    size = section_size(block)
    if hashlib.sha256(block[:UI1_SIZE]).hexdigest() == UI1_BLOCK_SHA256:
        size = UI1_SIZE  # UI1 used the original preload flags
    elif payload is not None and struct.unpack_from("<I", payload, _header)[0] == FLAGS & ~0x02:
        flags = FLAGS & ~0x02  # b778-xs1: loaded on demand by nfl2k5_module_loader (preload flag clear)
    return struct.pack("<9I20s", flags, VA, size, RAW, size, 0x10000 + name, 0, 0x10000 + refs,
                       0x10000 + refs + 2, space._digest(bytes(block[:size])))


def _career_state(payload):
    """(graded, home) of the installed MyCareer blob, or raise."""
    from . import nfl2k5_my_career_mode as mode
    from . import nfl2k5_letter_grades as grades
    code, data = legacy.allocations(payload)
    blob = XbeImage(payload).read(code["va"], legacy.CODE_SIZE)
    bands = None
    try:
        bands = grades._owned_state(payload)[2]
    except (ValueError, KeyError, IndexError, TypeError, struct.error):
        bands = None
    previous = mode.previous_revision(payload)
    for graded in (False, True):
        if graded and bands is None:
            continue
        for home in (None, "installed"):
            fields = None
            if home:
                fields = apartment_fields(code_for(career_labels(payload))[1])
            expected = mode.code_for(code["va"], data["va"], letter_grades=graded, grade_bands=bands,
                                     home=fields, previous=previous)[0]
            if blob == expected:
                return graded, bands, home is not None
    raise ValueError("foreign MyCareer code for Career Home")


def status(payload):
    try:
        if not space.is_scaleout(payload):
            return "retail" if not space.has_home_section(payload) else "foreign"
        if not space.has_home_section(payload):
            return "retail"
        from . import nfl2k5_my_career_mode as mode
        # b780 n6: beside the beta-79 MyCareer ("previous") the same Career Home is linked to its labels; it reads
        # "previous" too, and apply() leaves the update to a rebuild from retail with MyCareer
        career_state = mode.status(payload)
        _require(career_state in ("applied", "previous"), "Career Home needs the applied MyCareer owner")
        block = payload[RAW:RAW + installed_size(payload)]
        content = _block_content(block)
        career = career_labels(payload)
        expected, labels = code_for(career)
        _require(content == expected, "foreign Career Home content")
        if "home_first" in labels:
            for va, _before, after in code_sites(career, labels):
                _require(XbeImage(payload).read(va, len(after)) == after, f"foreign code at {va:#x}")
        else:                                 # beta 79 and 80
            _require(XbeImage(payload).read(PLAN_VA, len(PLAN_RETAIL)) == PLAN_RETAIL, "foreign route-plan lookup at 0x224CF0")
        _require(_career_state(payload)[2], "MyCareer Apartment does not name Career Home")
        header = space.scale_music_slots(payload)[0]
        if struct.unpack_from("<I", payload, header)[0] != FLAGS:  # on demand: only with the loader's gate
            _require(any(r["owner"] == "nfl2k5_module_loader" for r in space.layout(payload)["allocations"]),
                     "Career Home is not preloaded and no module loader opens it")
        return career_state
    except (ValueError, KeyError, IndexError, TypeError, struct.error, OverflowError):
        return "foreign"


def apply(payload):
    """Install after MyCareer (and after letter grades, if used). Exact replay is a no-op."""
    from . import nfl2k5_my_career_mode as mode
    from .nfl2k5_bump_strength import _sections, section_digest
    state = status(payload)
    _require(state != "foreign", "foreign/mixed Career Home; rebuild from the original")
    _require(state != "previous", PREVIOUS_REFUSAL)
    if state == "applied":
        return payload, {"owner": OWNER, "already_applied": True, "changed_bytes": 0}
    _require(space.is_scaleout(payload), "Career Home needs the scale-out allocator")
    _require(not space.has_music(payload), "Career Home and the jukebox music library share one section slot")
    _require(struct.unpack_from("<I", payload, 0x11C)[0] == space.scale_base_count(payload)
             and not any(payload[RAW:RAW + SIZE]), "the extra section slot is not free")
    _require(mode.status(payload) == "applied", "install MyCareer before Career Home")
    graded, bands, home = _career_state(payload)
    _require(not home, "MyCareer already names Career Home without its section")
    career = career_labels(payload)
    content, labels = code_for(career)
    code, data = legacy.allocations(payload)
    blob = mode.code_for(code["va"], data["va"], letter_grades=graded, grade_bands=bands,
                         home=apartment_fields(labels))[0]
    requests = space._validate(payload)[2]
    buf = bytearray(payload)
    image = XbeImage(payload)
    at = image.offset(code["va"], legacy.CODE_SIZE)
    changed_career = sum(a != b for a, b in zip(buf[at:at + legacy.CODE_SIZE], blob))
    buf[at:at + legacy.CODE_SIZE] = blob
    for va, before, after in code_sites(career, labels):
        at = image.offset(va, len(before))
        _require(bytes(buf[at:at + len(before)]) == before, f"the code at {va:#x} is not retail")
        buf[at:at + len(before)] = after
    block = _block(content)
    buf[RAW:RAW + SIZE] = block
    header, name, refs = space.scale_music_slots(payload)
    buf[header:header + 56] = _descriptor(block, payload)
    struct.pack_into("<I", buf, 0x11C, space.scale_base_count(payload) + 1)
    space._seal_scaleout(buf, requests)
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    _require(space.status(result) == "applied", "Career Home section postcondition failed")
    _require(status(result) == "applied", "Career Home postcondition failed")
    return result, {"owner": OWNER, "already_applied": False, "experimental": True, "runtime_witnessed": False,
                    "section_va": hex(VA), "section_size": SIZE, "section_flags": FLAGS,
                    "content_bytes": len(content), "spare_bytes": SIZE - HEADER - len(content),
                    "mycareer_template_bytes_changed": changed_career,
                    "changed_bytes": sum(a != b for a, b in zip(payload, result)),
                    "labels": {k: hex(v) for k, v in labels.items()},
                    "before_sha256": hashlib.sha256(payload).hexdigest(),
                    "after_sha256": hashlib.sha256(result).hexdigest()}


def reservations():
    # The whole section in its largest form; the extra slot's file gap and address hole hold 0x10000.
    return [dict(owner=OWNER, start=hex(VA), end=hex(VA + SIZE), size=SIZE,
                 basis="owned optional preloaded writable+executable section in the extra section slot; "
                       "Career Home code, tables and padding"),
            dict(owner=OWNER, start=hex(PLAN_VA), end=hex(PLAN_VA + len(PLAN_RETAIL)), size=len(PLAN_RETAIL),
                 basis="receiver route-plan lookup and its alignment, rewritten in place: the CPU passer's view of MyPlayer"),
            *(dict(owner=OWNER, start=hex(va), end=hex(va + size), size=size, basis="First Person Football: " + basis)
              for va, size, basis in ((FIRST_CALL, 5, "the once-a-frame call"), (FIRST_FRAME, 14, "alignment behind 0x7D981"),
                                      (FIRST_JUMP, 5, "alignment behind 0x7D9CA"), (FIRST_EVENT, 5, "the next man under the stick"),
                                      (FIRST_ASKED, 14, "alignment behind 0x7D831")))]


# ---------------------------------------------------------------------------------------------------- static checker
# The native menu engine does not validate descriptors (a bad pointer faults the game, ledger v1f), so every
# descriptor, row table, layout and pointer this owner creates or re-points is checked here on the final image.
DESCRIPTOR_FLAGS = 0x13
NAVIGATION = "navigation"


def _unpack_template(blob):
    """MyCareer's bounded LZ template (nfl2k5_my_career_mode._encode_menu) back to its RW bytes."""
    out, i = bytearray(), 0
    while True:
        n = blob[i]
        i += 1
        if not n:
            return bytes(out)
        if n & 128:
            count, distance = (n & 127) + 3, struct.unpack_from("<H", blob, i)[0]
            i += 2
            _require(0 < distance <= len(out), "template back-reference outside its output")
            for _ in range(count):
                out.append(out[-distance])
        else:
            out.extend(blob[i:i + n])
            i += n


def check_static(payload):
    """Validate every Career Home descriptor, row, string, handler and action pointer. Returns a receipt; raises."""
    from . import nfl2k5_my_career_mode as mode
    _require(status(payload) in ("applied", "previous"), "Career Home is not applied")
    image = XbeImage(payload)
    career = career_labels(payload)
    content, labels = code_for(career)
    code, data = legacy.allocations(payload)
    text_pool = {career[n] for n in career if n.endswith("_text")}

    def read(va, size):
        if VA <= va and va + size <= VA + SIZE:
            return payload[RAW + va - VA:RAW + va - VA + size]
        return image.read(va, size)

    # MyCareer's RW strings are expanded from ASCII templates by init_menus before any menu event; rebuild them.
    pool = {}
    blob = image.read(code["va"], legacy.CODE_SIZE)
    for name, base, template, count in (("text", data["va"] + 1408, "text_template", "text_bytes"),
                                        ("text2", career["text2_base"], "text2_template", "text2_bytes")):
        raw = blob[career[template] - code["va"]:career[template] - code["va"] + career[count]]
        for i, byte in enumerate(raw):
            pool[base + 2 * i] = byte

    def string(va, limit=64):
        if va in pool:
            out = []
            while pool.get(va, 0):
                out.append(chr(pool[va]))
                va += 2
                _require(len(out) <= limit, "unterminated MyCareer pool string")
            return "".join(out).replace(legacy_mode().GAP, " ")  # a gap reads as the space it draws
        size = 2 * (limit + 1)
        if VA <= va < VA + SIZE:                # the last label can stand closer to the section's end than the limit
            size = min(size, VA + SIZE - va)
        raw = read(va, size)
        end = next((i for i in range(0, len(raw), 2) if raw[i:i + 2] == b"\0\0"), None)
        _require(end is not None and end > 0, f"no UTF-16 label at {va:#x}")
        text = raw[:end].decode("utf-16le").replace(legacy_mode().GAP, " ")
        _require(all(0x20 <= ord(c) <= 0x7E for c in text), f"label at {va:#x} has glyphs the fonts lack")
        return text

    executable = [(s.start, s.start + s.raw_size) for s in image.sections if s.executable]

    def entry(va, name):
        _require(any(lo <= va < hi for lo, hi in executable), f"{name} {va:#x} is not in an executable section")
        known = {v for v in career.values()} | {v for v in labels.values()}
        _require(va in known, f"{name} {va:#x} is not a known function entry")

    # The Apartment descriptor in MyCareer's own RW template (state + 200).
    menu = _unpack_template(blob[career["menu_template"] - code["va"]:])
    at = career["apartment"] - data["va"] - 200
    descriptors = {"apartment": struct.unpack_from("<11I", menu, at)}
    for name in ("home_classic", "home_options", "home_schedule"):
        descriptors[name] = struct.unpack_from("<11I", read(labels[name], 44))
    released = "home_league" not in labels
    if not released:
        for name in ("home_league", *(row[0] for row in MOVE_DESCRIPTORS)):
            descriptors[name] = struct.unpack_from("<11I", read(labels[name], 44))
    receipt = {"descriptors": {}, "rows": {}}
    expected_rows = {"apartment": labels["home_rows"], "home_classic": career["hub_rows"],
                     "home_options": labels["home_options_rows"], "home_schedule": labels["home_schedule_rows"]}
    if not released:
        expected_rows["home_league"] = labels["home_league_rows"]
        expected_rows.update({name: labels[table] for name, _title, table in MOVE_DESCRIPTORS})
        for name, size in (*MOVE_RAM, CALL_RAM, *creator.RAM):
            _require(not any(read(labels[name], size)), f"{name}: run-time memory must be zero on the disc")
    screens = {target: label for _, label, target in mode.LEAGUE_ROWS}
    for name, fields in descriptors.items():
        title, events, handler, _c, rows, _14, layout, binding, frame0, frame1, flags = fields
        _require(events == 0 and _c == 0 and _14 == 0, f"{name}: unexpected event table or spare words")
        _require(handler == labels["home_handler"], f"{name}: handler is not Career Home's")
        _require(rows == expected_rows[name], f"{name}: foreign row table")
        _require(read(layout, 22) == (NAVIGATION + "\0").encode("utf-16le"), f"{name}: layout is not 'navigation'")
        _require((binding, frame0, frame1, flags) == (BINDINGS, *FRAME, DESCRIPTOR_FLAGS),
                 f"{name}: binding/frame/flags differ from every MyCareer list screen")
        receipt["descriptors"][name] = string(title)
        if name in ("home_offers", "home_clubs"):
            receipt["rows"][name] = []  # filled when the screen opens (home_trade_open, home_release_open)
            continue
        # Rows: kind 9 (call), a label, an executable action; kind 3 ends the table within the visible window.
        table = []
        if rows == career["hub_rows"]:
            raw = _unpack_template(blob[career["m3_menu_template"] - code["va"]:])
            source = lambda off, n: raw[rows - mode.EXTRA_VA - 256 + off:rows - mode.EXTRA_VA - 256 + off + n]
            limit = 11
        else:
            source = lambda off, n: read(rows + off, n)
            limit = GRID_ROWS if name == "home_schedule" else MAX_VISIBLE_ROWS
        for i in range(limit + 1):
            row = struct.unpack("<13I", source(52 * i, 52))
            if row[0] == 3:
                break
            _require(i < limit, f"{name}: no end marker within {limit} rows")
            if row[0] == 0:
                dest = row[2]
                _require((dest == labels.get("home_league") or screens.get(dest) == row[1]) and not any(row[3:]),
                         f"{name} row {i}: unknown screen")
                if dest in screens:
                    _require(struct.unpack("<I", read(dest, 4))[0] == row[1]
                             and struct.unpack("<I", read(dest + 8, 4))[0] == 0xF40F0,
                             f"{name} row {i}: foreign spreadsheet descriptor")
            else:
                _require(row[0] == 9 and not any(row[2:10]) and not any(row[11:]), f"{name} row {i}: not a call row")
                entry(row[10], f"{name} row {i} action")
            table.append(string(row[1]))
        receipt["rows"][name] = table
    _require(len(receipt["rows"]["apartment"]) == len(RELEASED_HOME_ROWS if released else HOME_ROWS) <= MAX_VISIBLE_ROWS, "Career Home must show every row")
    weeks = career["season_weeks"]
    _require(tuple(receipt["rows"]["home_schedule"]) == schedule_labels(weeks)
             and weeks + len(PLAYOFF_ROUNDS) <= GRID_ROWS, "Career Home schedule rows differ from the season")
    entry(labels["home_handler"], "handler")
    entry(labels["home_draw"], "draw")
    entry(labels["home_schedule_open"], "schedule opener")
    for key in [k for k in labels if k.startswith("home_tex_")]:
        string(labels[key])
    if not released:
        for name in ("home_trade_open", "home_release_open", "home_offer_take", "home_club_take"):
            entry(labels[name], name)
    size = installed_size(payload)
    receipt.update(section=hex(VA), size=size, content_bytes=len(content), spare_bytes=size - HEADER - len(content),
                   season_weeks=weeks,
                   mycareer_spare_bytes=mode.TAG_OFFSET - (mode.code_for(code["va"], data["va"], home=apartment_fields(labels),
                   previous=mode.previous_revision(payload))[1]["content_end"] - code["va"]))
    _require(receipt["mycareer_spare_bytes"] >= 0, "MyCareer code budget exceeded")
    return receipt
