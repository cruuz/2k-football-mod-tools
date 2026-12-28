"""Short running-back injuries in simulated franchise games (b779 sim2). EXPERIMENTAL, native owner.

Report (b779, released v0.7): two simulated seasons of the released modern roster at Sim. Quarter Length 5
produced no injury for any club player (two full seasons, 512 games), while the NFL 2021-2025 injury reports
show 1.57 one-to-two-week running-back injuries a team season and 0.22 of three weeks or longer (nflverse
``injuries_2021..2025``, regular season, position RB, runs of consecutive weeks with report status Out or
Doubtful; 1.48 and 0.21 in the 16-game season this game plays).

This owner has two entries in one 640-byte code cave.

The weekly roll (``code_for`` entry, ``WEEKLY_SITE``) runs at the tail of the franchise week's own injury
tick (``FUN_00133c50``, called once per advance; it walks every club's players and clears the injury status
the week countdown gives back). The hook replaces the tick's ``pop edi; pop esi; pop ebx; ret`` with a jump
to the cave; the cave replays the three pops, adds the roll and returns. For each club it finds the first
healthy halfback in the team's depth-ordered pointer list and draws one 16-bit value from the game's own
league RNG (``FUN_00048bc0``, the state the retail draft/league code seeds): 810/65536 (0.21 a season) set a
4-5 week injury, the next 5706/65536 (1.48 a season) a 2-3 week one, and the rest leave the club alone. The
weeks land in ``+0x20`` bits 22..29 with the injured bit 31, and ``+0x24`` gets status 4 (out). Those are the
same fields the game itself uses (``0xE6680`` clears them, ``0x13E3A0`` reads the weeks): nothing new is
invented and no roster record outside the injury fields changes. The roll is in the weekly advance only, so
played games are never touched.

b780 hunt1: the roll skips every club a person controls (the game's own human flag per club index, ``0xE5775C``, the
array the game's setter ``0xC4D30`` writes and the weekly depth sort reads to leave user clubs alone; MyCareer's resolve
marks its club there too). The first version asked ``0x13EC30`` (-> ``0xC4D50``); MyCareer hooks that getter and answers
0 to every caller outside the game launch and the menu team enumerators, so while a career was loaded the MyCareer club
was still rolled (REV1). The roll now reads the array itself. Before, the weekly advance rolled for all clubs, so the
halfback a player's own Franchise or MyCareer club lists first was put out for 2 to 5 weeks about 1.7 times a season
(about one advance in ten, preseason and playoff weeks included) even when the player played every game and nobody
got hurt on the field: those games already have the game's own injuries. Measured on the SOFTDRINK 2K28 v0.9 RC
executable with the game's own franchise start and weekly tick (400 ticks): 33 injuries on the user club's first
healthy back, 39 on a computer club's (the published 9.9 % a tick); with this revision 0 on the user club. Clubs
the computer runs are unchanged.

b780 hunt1, the carry guard's backup: beta-79 looked for it in the club's roster list, in list order after the
selected back. Two defects: (1) it kept the club's player count in EBP and loaded each candidate into EBP, so the scan
never wrapped and, when no healthy halfback followed the selected one, ran past the list into the club record (the
count word at +0x11C, 0x2E4D6441 on a 65-man preseason roster, is no pointer: the SOFTDRINK 2K28 v0.9 RC franchise,
seed 2602, year 2 preseason, stopped there, a freeze on the console); (2) list order is not depth order, so the carry
often went to a deep back the sim had not dressed: rushing yards with 0 games (a v0.9 RC season: NYG's HB3 Devin
Singletary 2 carries, 11 yards, 0 games while HB1 and HB2 played all 17; MIA's HB4 Kaytron Allen 1 carry, 0 games).
The guard now takes the other halfback of this game's lineup instead: the sim team's HB1 and HB2 slots (``+0xC`` and
``+0x14``, the two halfbacks the retail lottery draws from), so the carry always goes to a back who is in the game, and
it never reads the club's list. An injured pick (either slot) passes the carry to the other slot when he is a healthy
halfback; otherwise the pick keeps it (retail). The 2% rotation draws on every healthy pick as before but moves only a
lead back's (HB1 slot) carry to HB2.

A beta-79 / SOFTDRINK 2K28 v0.8 install (same cave, same hooks) reads ``previous`` and is upgraded in place
(``nfl2k5_sim_rb_injuries_b779`` is that frozen revision).

Fullback carries (b780 db2, built on hunt1). Report (beta-80 cycle, v0.8): fullbacks running for 150 yards and 3
touchdowns in simulated games. The retail lottery ``0x103360`` draws the carrier from four lineup slots, ``0x4F6A6C`` =
1, 3, 2, 0 (HB1, HB2, FB1, QB1 in the lineup table ``0xA96828``), each weighted by its rating composite to the fourth
power. That is the retail design and it suited 2004 (fullbacks had 8.0% of NFL carries); the modern NFL gives them 0.3%
(nflverse 2021-2025, 1.4 carries a team-season), and the modern roster's fullbacks rate close enough to the backs that
the lottery gave them 9.3-9.9% of simulated carries (44-47 a team-season, up to 172 for one fullback). The guard keeps a
fullback's carry (position byte 8) 1 time in 16 (``FULLBACK_KEEP_THRESHOLD``); otherwise it runs the game's own lottery
again for the same team (up to ``FULLBACK_REDRAWS`` times), so the other candidates share the carry by their own
weights, and a halfback drawn this way takes the halfback path above (an injured back passes it to the other
halfback of the lineup). If the lottery returns the fullback every time (a club whose first two backs are hurt, so weak backs fill the
HB slots), the HB1 lineup slot takes the carry. A halfback the depth chart puts in the FB slot keeps the retail carries;
only the position-8 fullback is thinned. Two v0.8-executable seasons with beta-80's sim owners and this guard (seeds
2502/2501, against the same seeds without it): fullbacks 46.7/44.9 -> 3.3/3.1 carries a team-season (9.9/9.6% -> 0.7%),
top fullback 167/741/5 and 172/682/6 -> 19/72/0 and 12/52/0, no fullback game of 100 yards or 2 TDs; lead backs 234/237
carries and 949/972 yards (NFL 218 and 958), 15/15 backs over 1,000 (NFL 13.4). (A first version gave every such carry to HB1: lead backs 1,075 yards and 20
backs over 1,000 against the NFL's 958 and 13.4. A second kept the fullback after three fullback draws: 4.1-4.2
carries a team-season, but on hunt1's guard one club with its first two backs out gave its fullback 12-14 carries in
three games, 64 for the season.) The guard grew from 350 to 427 bytes, so it moved from offset 256 to 208 (hunt1's
weekly roll is 197 bytes); the carrier call at ``0x106CFA`` points there. (b780 hunt1's lineup backup: the guard is
216 bytes and the weekly roll 196; both keep their offsets.) A beta-79 install reads "previous" from both
its cave and its carrier call, and the in-place upgrade rewrites both. The Simulated season realism QB hook at
``0x106CFF`` takes the guard's EAX: on every path it is a carrier of the same team (the lottery's pick, a re-drawn pick,
the HB1 slot or the lineup's other halfback), and EBX, EBP and ESI come back unchanged (``CarrierSiteChainTests`` runs
``0x106CFA`` to the store at ``0x106D0A`` with both owners installed).

The scheduled-sim carry guard (``SUB_OFFSET``, ``CARRIER_SITE``) is the part that makes an injured back miss
the simulated game. Retail's weekly tick clears the out status while the weeks run down, and the scheduled
simulator's lineup picker then seats the player anyway (b779 inj1 patches that picker). The assist here hooks
the simulator's own ball-carrier selection (``0x106CFA``, the call whose EAX is stored in the current-player
global ``0xA971A4``): if the selected match copy is an injured halfback (``+0x35`` position 7 and the injury
mask), the cave returns the lineup's other halfback (HB1 <-> HB2 slot) when he is healthy (b780 hunt1; beta-79
walked the club's roster list to the next healthy halfback and returned that player's match copy). A healthy
halfback keeps retail most of the time, but 2% of a lead back's selections go to HB2 as well (b779-int1: 6% before the integration rebalance, which with every sim owner installed left too few
1,000-yard backs); with the injury weeks the lead back keeps a little over half of the club's carries. It is a scheduled-sim
path only and writes no roster field; every other selection returns retail's own pointer. The game's own
lineup guard remains the first line; this covers the weeks-only cases that guard and the sim's status clear
leave standing.

b81 sportscenter (news row): the roll writes the roster record directly, so the game's own end-of-game merge never sees
the injury and never posts its news-ledger row (kind 10, 0x247160 at 0x1335C4). SportsCenter, the injury pages and the
game's injury notes read only that ledger, so a rolled back (in the week-7 save of 11/20, every out-player without a row
was a halfback: Bijan Robinson, Saquon Barkley, Jahmyr Gibbs and five more) was never mentioned. After the write the roll
now jumps to a small stub at ``POST_OFFSET`` that, in a franchise (``0xC4B80`` returns 2, the merge's own test), calls
``0x247160`` with the player and his club: the game's own poster, which builds exactly the merge's row. The roll only
picks a healthy back, so each row marks one onset, as the merge's healthy-to-injured test does. An install of the
beta-80 / v0.9 cave (frozen ``nfl2k5_sim_rb_injuries_b780``), the beta 81 one with the 2% rotation (frozen
``nfl2k5_sim_rb_injuries_b81``, b81 economy2) or the beta-79 one reads "previous" and is upgraded in place.

0 writable and 0 read-only bytes are requested. The allocator code request is 640 bytes: the weekly roll,
the carry guard, the news-row stub and their shared constants. The cave is placed as the last late owner (see
``nfl2k5_xbe_space.LATE_OWNERS``).
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_sim_rb_injuries"
CODE_SIZE = 640
SUB_OFFSET = 208                  # b780 db2: the guard (416 bytes with the fullback rule) starts here; beta-79 used 256
POST_OFFSET = 432                 # b81 sportscenter: diagnosis + news-row stub, after the guard (roll 0..202, guard 208..423)
DIAG_TABLE_OFFSET = 512           # b81 sn2: 8 x u16 diagnosis table (4 short 2-3w + 4 long 4-5w)
FN_LEAGUE_TYPE = 0x000C4B80       # [0xE576A0]: 2 = franchise (the merge 0x1335A2 asks the same before it posts)
FN_POST_INJURY = 0x00247160       # ecx = player, edx = club: posts the kind-10 news row (0x2BFDF0), as the merge does
UPGRADES_PREVIOUS = True          # status() may read "previous" (b81_news, b780, b779); apply() upgrades it in place
# b81 sn2: realistic HB diagnosis-table entries (bits 0..4 body part, bits 5..9 diagnosis type; all wk_flag=1,
# status 4 across weeks 1..5, non-career-ending, with recorded SportsCenter diagnosis narration lines).
SHORT_DIAGNOSES = (
    0x1D2,                        # (18, 14) hyperextended knee  (Knee,  retail 1-3w)
    0x252,                        # (18, 18) twisted knee        (Knee,  retail 2-6w)
    0x148,                        # ( 8, 10) back spasms         (Back,  retail 1-3w)
    0x0C2,                        # ( 2,  6) concussion          (Head,  retail 1-16w)
)
LONG_DIAGNOSES = (
    0x191,                        # (17, 12) pulled hamstring    (Thigh, retail 4-8w)
    0x193,                        # (19, 12) pulled calf muscle  (Leg,   retail 4-8w)
    0x2E5,                        # ( 5, 23) broken ribs         (Rib,   retail 2-6w)
    0x2F5,                        # (21, 23) broken foot         (Foot,  retail 4-6w)
)
DIAG_TABLE = SHORT_DIAGNOSES + LONG_DIAGNOSES
SHORT_OFFSET = 528                # 12/28: who carries when the club has no halfback in the game (after the table, 528..639)
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
BUILD_CAPTION = "Simulated RB short injuries"
HELP_TEXT = ("EXPERIMENTAL. Simulated franchise games give running backs the short injuries the NFL sees: about 1.5 "
             "one-to-two-week injuries a team season and 0.2 of three weeks or longer. The injured back sits out "
             "the simulated game and the other back in that game's lineup takes his carries; the injury is stored in the "
             "franchise roster and counted down by the game's own weekly tick. Clubs you control (your Franchise "
             "or MyCareer club) are left alone: their backs get hurt only on the field. A fullback keeps about 1 in "
             "16 of the simulated carries the original game gives him, close to the handful modern fullbacks get; the "
             "others are drawn again among the halfbacks and the quarterback. Played games and every rating are "
             "unchanged. With Simulated injuries on Realistic or Custom, the weekly roll is replaced by a per-carry "
             "chance in simulated games.")

# The franchise week injury tick FUN_00133c50 ends with pop edi; pop esi; pop ebx; ret. It runs once per
# advance and walks every club player, so its tail is the once-a-week point after the game's own clear.
WEEKLY_SITE = 0x00133CC9
WEEKLY_BEFORE = bytes.fromhex("5f5e5bc390")
# The scheduled simulator's ball-carrier selection: the call whose return value 0x106D0A stores at 0xA971A4.
CARRIER_SITE = 0x00106CFA
CARRIER_BEFORE = bytes.fromhex("e861c6ffff")

FN_RAND = 0x00048BC0              # mov ecx, 0xB12680; jmp 0x48B50: the league RNG, returns a dword in EAX
FN_HUMAN_CLUB = 0x0013EC30        # ecx = club object -> eax = the club's human flag ([0xE5775C + 4 * index]); b780 hunt1
HUMAN_FLAGS = 0x00E5775C          # the native human flag per club index (setter 0xC4D30; MyCareer's resolve sets its club)
LEAGUE_ROOT = 0xB72918            # franchise root; +0x1C is the club array
TEAM_COUNT = 32
TEAM_STRIDE = 500
PLAYER_COUNT = 0x11C              # club record: player count byte, pointer list from +0
PLAYER_POSITION = 0x35            # 7 = HB
INJURY_WORD = 0x20
STATUS_WORD = 0x24
INJURED = 0x80000000
DIAGNOSED = 0x40000000           # +0x20 bit 30, "evaluated": the Injuries screen names the injury (b81 I06)
WEEKS_MASK = 0x3FC00000
STATUS_MASK = 0x70000000
STATUS_OUT = 0x40000000
INJURY_MASK = INJURED | WEEKS_MASK   # 0xBFC00000

# 1.48 and 0.21 events a team-season over the 17 weekly advances, as 16-bit cumulative thresholds.
LONG_THRESHOLD = 810              # 0.21 / 17 * 65536
SHORT_END = 6516                  # (0.21 + 1.48) / 17 * 65536
HEALTHY_HB_MASK = INJURY_MASK
# b779-sim2 carry concentration: the scheduled sim gives the lead back about 0.60 of the club's carries (the
# retail roster gives 0.57 and still produces the right 2004 count because its backs are less efficient). The
# modern room's depth-2 halfback is about 20 OVR below the starter, so the reviewed depth-gradient target (5.7)
# would need implausible backup boosts. Instead the carrier guard hands 6% of every healthy halfback selection
# to the next healthy back. With the injuries above the measured season share lands near 0.48-0.49.
# b779-int1 rebalance: 2% (1311/65536 = 0.02); with all sim owners together 6% left 8-10 backs over 1,000 yards.
# b81 economy2 (LA8; coord/LATER_TRIAGE.md: "CPU clubs carry 2.8 HBs vs 3.2 in 2026; lead back takes 63.4% of carries
# (band 53-61)"): 8% (5243/65536). With beta 81's league aging the second back rates about 16 below the lead back (the
# rating composite to the fourth power gives the lead back about 70% of the two backs' lottery draws), so the lead back
# took 63-64% of the club's backfield carries in every ten-season panel (league-aging #47g: 62.9 pooled, 59.3-67.1 by
# season; second back 26.9). A first-order replay of that panel's backfield lines (the economy2 lane's la8_shares.py) puts
# 6 more points of rotation at a lead share of about 59.8 and a second share of about 29.2, both inside the bands
# (53-61, 23-31); the halfback depth the economy now keeps (minimum 3, keep target 3) gives the third back more of the
# carries an injury frees.
ROTATION_THRESHOLD = 5243
# b780 db2: a fullback (position byte 8) picked by the retail lottery keeps the carry when the 16-bit league draw is
# below this (4096/65536 = 1 in 16); otherwise the lottery draws again (its candidates: sim team offense summary +8 QB1,
# +0xC HB1, +0x10 FB1, +0x14 HB2, from 0x4F6A6C over the lineup table 0xA96828).
FULLBACK_POSITION = 8
FULLBACK_KEEP_THRESHOLD = 4096
FULLBACK_REDRAWS = 3              # fresh lottery draws for a fullback's carry; then the HB1 slot takes it
LEAD_BACK_SLOT = 0x0C             # sim team offense summary: the HB1 slot
FULLBACK_SLOT = 0x10              # sim team offense summary: the FB1 slot
SECOND_BACK_SLOT = 0x14           # sim team offense summary: the HB2 slot (b780 hunt1: the other back)


class SimRbInjuriesError(ValueError):
    """The weekly tick, the carrier site or the patched cave does not read back."""


def require(ok, message):
    if not ok:
        raise SimRbInjuriesError(message)


def _weekly(a, post_va, *, mix_diag=True, diagnosed=False):
    """The once-a-week roll. Entry replays the three pops the hook displaced; a roll injury goes on to the diagnosis +
    news stub. ``diagnosed`` (b81 stream-franchise I06): the roll also sets +0x20 bit 30, the "evaluated" bit retail's
    own injuries get (0xE6680, 0x1027F0). Without it the Injuries screen's name line (0xE66F0) said "Being looked at by
    the training staff" for every rolled back although _news_row writes his diagnosis."""
    a.b("5f")                                          # pop edi
    a.b("5e")                                          # pop esi
    a.b("5b")                                          # pop ebx
    a.b("60")                                          # pushad
    a.b("33db")                                        # xor ebx, ebx
    a.call(0x000C6430)                                 # club count
    a.b("8be8")                                        # mov ebp, eax
    a.label("team_loop")
    a.b("8bcb")                                        # mov ecx, ebx
    a.call(0x000C4C50)                                 # club object
    a.b("8bf8")                                        # mov edi, eax
    # b780 hunt1: a club a person controls gets no roll. The test reads the native human array the game's setter
    # 0xC4D30 writes (MyCareer's resolve marks its club there too), indexed by this loop's club index. Asking
    # 0xC4D50 (through 0x13EC30) instead answered 0 for the MyCareer club: MyCareer's cpu_management hook there
    # tells every caller outside the game launch and the menu enumerators that a CPU owns the career club (REV1 #1).
    a.b("833c9d" + struct.pack("<I", HUMAN_FLAGS).hex() + "00")  # cmp dword [HUMAN_FLAGS + ebx*4], 0
    a.j32("0f85", "next_team")
    a.b("8bcf")                                        # mov ecx, edi
    a.call(0x000C3E70)                                 # first player
    a.b("8bf0")                                        # mov esi, eax
    a.label("player_loop")
    a.b("85f6")                                        # test esi, esi
    a.j32("0f84", "next_team")
    a.b("807e3507")                                    # cmp byte [esi+0x35], 7
    a.j32("0f85", "player_next")
    a.b("f74620" + struct.pack("<I", INJURY_MASK).hex())  # test dword [esi+0x20], injured | weeks
    a.j32("0f84", "healthy")
    a.label("player_next")
    a.b("8bd6")                                        # mov edx, esi
    a.b("8bcf")                                        # mov ecx, edi
    a.call(0x000C3E80)                                 # next player
    a.b("8bf0")                                        # mov esi, eax
    a.j32("e9", "player_loop")
    a.label("healthy")
    a.call(FN_RAND)
    if mix_diag:
        a.b("31c2")                                    # xor edx, eax  (b81 sn2: mix RNG low/high bits for diagnosis)
    a.b("0fb7c0")                                      # movzx eax, ax
    a.b("3d" + struct.pack("<I", LONG_THRESHOLD).hex())  # cmp eax, LONG_THRESHOLD
    a.j32("0f82", "long_injury")
    a.b("3d" + struct.pack("<I", SHORT_END).hex())     # cmp eax, SHORT_END
    a.j32("0f82", "short_injury")
    a.j32("e9", "next_team")
    a.label("long_injury")
    a.b("83e001")                                      # and eax, 1
    a.b("83c004")                                      # add eax, 4        4 or 5 weeks
    a.j32("e9", "set_injury")
    a.label("short_injury")
    a.b("83e001")                                      # and eax, 1
    a.b("83c002")                                      # add eax, 2        2 or 3 weeks
    a.label("set_injury")
    a.b("8b4e20")                                      # mov ecx, [esi+0x20]
    a.b("81e1" + struct.pack("<I", 0x003FFFFF).hex())  # and ecx, 0x003fffff
    a.b("81c9" + struct.pack("<I", INJURED | (DIAGNOSED if diagnosed else 0)).hex())  # or ecx, 0x80000000 (| bit 30)
    a.b("c1e016")                                      # shl eax, 0x16
    a.b("09c1")                                        # or ecx, eax
    a.b("894e20")                                      # mov [esi+0x20], ecx
    a.b("8b4e24")                                      # mov ecx, [esi+0x24]
    a.b("81e1" + struct.pack("<I", 0x8FFFFFFF).hex())  # and ecx, 0x8fffffff
    a.b("81c9" + struct.pack("<I", STATUS_OUT).hex())  # or ecx, 0x40000000
    a.b("894e24")                                      # mov [esi+0x24], ecx
    a.jmp_abs(post_va)                                 # b81 sportscenter: the news row, then the next club
    a.label("next_team")
    a.b("43")                                          # inc ebx
    a.b("3bdd")                                        # cmp ebx, ebp
    a.j32("0f8c", "team_loop")
    a.b("61")                                          # popad
    a.b("c3")                                          # ret

def _carrier(a, *, rotation=None, short=None):
    """The scheduled-sim ball-carrier guard: replace an injured HB match copy with the next healthy one.

    b780 db2: a fullback pick keeps the carry 1 time in 16; otherwise the retail lottery draws again (see FULLBACK_*)."""
    threshold = ROTATION_THRESHOLD if rotation is None else rotation
    a.b("60")                                          # pushad
    a.call(0x00103360)
    a.b("89c6")                                        # mov esi, eax
    a.b("8944241c")                                    # mov [esp+0x1c], eax   default return
    a.b("85f6")                                        # test esi, esi
    a.j32("0f84", "done")
    a.b("807e3507")                                    # cmp byte [esi+0x35], 7
    a.j32("0f85", "fullback")                          # b780 db2: not a halfback (was: done)
    a.label("halfback")
    # b780 hunt1: the other back is the other halfback of THIS game's lineup (the sim team's HB1 and HB2 slots, the
    # two halfbacks the lottery draws from), never the next halfback in the club's roster list. The list-order scan
    # handed carries to a deep back the sim had not dressed (rushing yards with 0 games: a v0.9 RC season had NYG's
    # HB3 Devin Singletary at 2 carries for 11 yards in 0 games while HB1 and HB2 played all 17).
    a.b("f74620" + struct.pack("<I", INJURY_MASK).hex())  # test dword [esi+0x20], injured | weeks
    a.j32("0f85", "other_back")                        # injured: the other halfback of the lineup
    a.call(FN_RAND)                                    # healthy: the rotation draw (every healthy pick draws, as before)
    a.b("0fb7c0")                                      # movzx eax, ax
    a.b("3d" + struct.pack("<I", threshold).hex())     # cmp eax, ROTATION_THRESHOLD
    a.j32("0f83", "done")
    a.b("8b442404")                                    # mov eax, [esp+4]      the team (saved ESI)
    a.b("3b70" + bytes([LEAD_BACK_SLOT]).hex())        # cmp esi, [eax+0xc]    only the lead back (HB1 slot) rotates
    a.j32("0f85", "done")
    a.label("other_back")
    a.b("8b442404")                                    # mov eax, [esp+4]      the team (saved ESI)
    a.b("8b48" + bytes([LEAD_BACK_SLOT]).hex())        # mov ecx, [eax+0xc]    HB1 slot
    a.b("3bce")                                        # cmp ecx, esi
    a.j8("75", "candidate")                            # the pick is not HB1: HB1 is the other back
    a.b("8b48" + bytes([SECOND_BACK_SLOT]).hex())      # mov ecx, [eax+0x14]   HB2 slot
    a.label("candidate")
    a.b("85c9")                                        # test ecx, ecx
    a.j32("0f84", "done")                              # no other back: the pick keeps the carry (retail)
    a.b("3bce")                                        # cmp ecx, esi
    a.j32("0f84", "done")
    a.b("80793507")                                    # cmp byte [ecx+0x35], 7
    a.j32("0f85", "done")
    a.b("f74120" + struct.pack("<I", INJURY_MASK).hex())  # test dword [ecx+0x20], injured | weeks
    a.j32("0f85", "done")                              # the other back is hurt too: retail
    a.b("894c241c")                                    # mov [esp+0x1c], ecx   the carry goes to him
    a.j32("e9", "done")
    # b780 db2: a fullback keeps 1 in 16 of his retail carries; for the rest the game's own lottery draws again (up to
    # FULLBACK_REDRAWS times) among the other candidates, so HB1, HB2 and the QB share them by rating
    a.label("fullback")
    a.b("807e35" + bytes([FULLBACK_POSITION]).hex())  # cmp byte [esi+0x35], 8
    if short is None:
        a.j8("75", "done")                             # neither a halfback nor a fullback: retail
    else:
        a.jmp_abs(short)                               # 12/28: who runs when the club has no halfback in the game
        a.label("rotate")
    a.call(FN_RAND)
    a.b("663d" + struct.pack("<H", FULLBACK_KEEP_THRESHOLD).hex())  # cmp ax, 4096   the 16-bit league draw
    a.j8("72", "done")                                 # below: the fullback keeps this carry
    a.b("bb" + struct.pack("<I", FULLBACK_REDRAWS).hex())  # mov ebx, 3   (0x103360 preserves ebx)
    a.label("redraw")
    a.b("8b742404")                                    # mov esi, [esp+4]      saved ESI: the team the lottery drew for
    a.call(0x00103360)                                 # the retail lottery again (reads only; esi = team)
    a.b("85c0")                                        # test eax, eax
    a.j8("74", "done")                                 # nothing drawn: keep the fullback
    a.b("807835" + bytes([FULLBACK_POSITION]).hex())  # cmp byte [eax+0x35], 8
    a.j8("75", "redrawn")
    a.b("4b")                                          # dec ebx
    a.j8("75", "redraw")
    # the lottery drew the fullback every time (a room of hurt or weak backs): the HB1 lineup slot takes the carry
    a.b("8b442404")                                    # mov eax, [esp+4]      the team
    a.b("8b40" + bytes([LEAD_BACK_SLOT]).hex())        # mov eax, [eax+0xc]    its HB1 slot (HB rank 0 at the lineup)
    a.b("85c0")                                        # test eax, eax
    a.j8("74", "done")
    a.b("807835" + bytes([7]).hex())                   # cmp byte [eax+0x35], 7
    a.j8("75", "done")                                 # no halfback there: the fullback keeps it
    a.label("redrawn")
    a.b("8bf0")                                        # mov esi, eax
    a.b("8944241c")                                    # mov [esp+0x1c], eax   the new pick
    a.b("807e3507")                                    # cmp byte [esi+0x35], 7
    a.j32("0f84", "halfback")                          # a halfback: his own injury check and the 2% rotation
    a.label("done")
    a.b("61")                                          # popad
    a.b("c3")                                          # ret


def _short(a, guard_va, labels):
    """12/28 (a receiver led his club in carries in a simulated playoff game): the lottery draws from the lineup's HB1, HB2, FB1 and QB1
    places. With no healthy halfback in the club the game seats a fullback and then a receiver in the halfback places, and
    the guard above took the fullback's carries away, so the receiver ran. Now a man who is no halfback, fullback or
    quarterback gives the carry to the first healthy halfback or fullback of the three back places, and a fullback keeps his
    carries when neither halfback place holds a halfback. Only when no back is left does the man out of position run.

    Entry: ``entry`` with the flags of cmp [esi+0x35], 8; esi = the pick, [esp+4] = the team. Returns through the guard."""
    a.label("back")                                    # ecx = a man of the lineup or 0: ZF set when he is a healthy HB or FB
    a.b("85c9")                                        # test ecx, ecx
    a.j8("74", "none")
    a.b("8a5135")                                      # mov dl, [ecx+0x35]
    a.b("80ea07")                                      # sub dl, 7
    a.b("80fa01")                                      # cmp dl, 1
    a.j8("77", "no")                                   # flags: not equal
    a.b("f74120" + struct.pack("<I", INJURY_MASK).hex())  # test dword [ecx+0x20], injured | weeks
    a.label("no")
    a.b("c3")                                          # ret
    a.label("none")
    a.b("41")                                          # inc ecx          1: ZF clear
    a.b("c3")
    a.label("entry")
    a.b("8b442404")                                    # mov eax, [esp+4]      the team
    a.j8("74", "fullback")
    a.b("807e3500")                                    # cmp byte [esi+0x35], 0
    a.j8("74", "done")                                 # the quarterback keeps his run
    for slot in (LEAD_BACK_SLOT, SECOND_BACK_SLOT, FULLBACK_SLOT):
        a.b("8b48" + bytes([slot]).hex())              # mov ecx, [eax+slot]
        a.call(a.base)                                 # back
        a.j8("74", "take")
    a.j8("eb", "done")                                 # nobody left: he runs
    a.label("take")
    a.b("894c241c")                                    # mov [esp+0x1c], ecx   the carry goes to him
    a.label("done")
    a.jmp_abs(guard_va + labels["done"])
    a.label("fullback")
    for slot in (LEAD_BACK_SLOT, SECOND_BACK_SLOT):
        a.b("8b48" + bytes([slot]).hex())              # mov ecx, [eax+slot]
        a.b("85c9")
        a.j8("74", f"next{slot}")
        a.b("80793507")                                # cmp byte [ecx+0x35], 7
        a.j8("74", "rotate")                           # a halfback is in the game: the 1 in 16 rule
        a.label(f"next{slot}")
    a.j8("eb", "done")                                 # none: the fullback keeps the carry
    a.label("rotate")
    a.jmp_abs(guard_va + labels["rotate"])


def _news_row_b81_news(a, next_team_va):
    """b81 sportscenter (prior revision without diagnosis): post the rolled back's kind-10 news row."""
    a.call(FN_LEAGUE_TYPE)
    a.b("83f802")                                      # cmp eax, 2
    a.j8("75", "back")
    a.b("8bce")                                        # mov ecx, esi   the player
    a.b("8bd7")                                        # mov edx, edi   his club
    a.call(FN_POST_INJURY)
    a.label("back")
    a.jmp_abs(next_team_va)


def _news_row(a, next_team_va, table_va):
    """b81 sn2 + sportscenter: assign a realistic HB diagnosis entry by injury length (2-3w vs 4-5w) into bits 0..9 of
    [esi+0x28] (preserving bits 10..15), then post the kind-10 news row through the game's own poster in franchise mode.

    Entry: esi = player, edi = club, eax = weeks << 22, edx = mixed RNG draw from FN_RAND, ebx/ebp = club index/count."""
    a.b("d1ea")                                        # shr edx, 1       drop bit 0 (used for 2 vs 3 / 4 vs 5)
    a.b("83e203")                                      # and edx, 3       0..3
    a.b("3d" + struct.pack("<I", 4 << 22).hex())       # cmp eax, 4 << 22
    a.j8("72", "short_diag")                           # jb short_diag    2-3 weeks -> SHORT_DIAGNOSES[0..3]
    a.b("83c204")                                      # add edx, 4       4-5 weeks -> LONG_DIAGNOSES[0..3]
    a.label("short_diag")
    a.b("0fb70455" + struct.pack("<I", table_va).hex())  # movzx eax, word [edx*2 + table_va]
    a.b("0fb74e28")                                    # movzx ecx, word [esi+0x28]
    a.b("81e100fc0000")                                # and ecx, 0xfc00
    a.b("09c1")                                        # or ecx, eax
    a.b("66894e28")                                    # mov word [esi+0x28], cx
    a.call(FN_LEAGUE_TYPE)
    a.b("83f802")                                      # cmp eax, 2
    a.j8("75", "back")
    a.b("8bce")                                        # mov ecx, esi   the player
    a.b("8bd7")                                        # mov edx, edi   his club
    a.call(FN_POST_INJURY)
    a.label("back")
    a.jmp_abs(next_team_va)


def _code_for_b81_news(code_va):
    """Frozen b81 sportscenter cave (posts kind-10 row, leaves diagnosis word at (0,0))."""
    from .nfl2k5_draft_ai import _Asm
    a = _Asm(code_va)
    _weekly(a, code_va + POST_OFFSET, mix_diag=False)
    body = a.assemble()
    b = _Asm(code_va + SUB_OFFSET)
    _carrier(b)
    guard = b.assemble()
    c = _Asm(code_va + POST_OFFSET)
    _news_row_b81_news(c, code_va + a.labels["next_team"])
    stub = c.assemble()
    return ((body.ljust(SUB_OFFSET, b"\xcc") + guard).ljust(POST_OFFSET, b"\xcc") + stub).ljust(CODE_SIZE, b"\xcc")


def _code_for_b81_final1228i(code_va):
    """Frozen: the cave until 12/28 (a receiver in a halfback place kept every carry the lottery gave him)."""
    return code_for(code_va, short=False)


def _code_for_b81_econ2(code_va):
    """Frozen b81 economy2 .. 9ae8a19c9 / 61f7f7008 cave (8% rotation, diagnosis word set, bit 30 left clear)."""
    return code_for(code_va, diagnosed=False, short=False)


def code_for(code_va, *, diagnosed=True, short=True):
    from .nfl2k5_draft_ai import _Asm
    a = _Asm(code_va)
    _weekly(a, code_va + POST_OFFSET, mix_diag=True, diagnosed=diagnosed)
    body = a.assemble()
    require(len(body) <= SUB_OFFSET, f"weekly RB injury cave is {len(body)} bytes, guard offset {SUB_OFFSET}")
    b = _Asm(code_va + SUB_OFFSET)
    entry = _Asm(code_va + SHORT_OFFSET)
    if short:                                          # its size and its entry first; the jumps back are filled in below
        _short(entry, 0, {"done": 0, "rotate": 0})
        entry.assemble()
    _carrier(b, short=code_va + SHORT_OFFSET + entry.labels["entry"] if short else None)
    guard = b.assemble()
    require(len(guard) <= POST_OFFSET - SUB_OFFSET,
            f"carrier guard is {len(guard)} bytes, limit {POST_OFFSET - SUB_OFFSET}")
    c = _Asm(code_va + POST_OFFSET)
    _news_row(c, code_va + a.labels["next_team"], code_va + DIAG_TABLE_OFFSET)
    stub = c.assemble()
    require(len(stub) <= DIAG_TABLE_OFFSET - POST_OFFSET,
            f"news-row stub is {len(stub)} bytes, limit {DIAG_TABLE_OFFSET - POST_OFFSET}")
    table = struct.pack("<8H", *DIAG_TABLE)
    require(DIAG_TABLE_OFFSET + len(table) <= CODE_SIZE, "diagnosis table exceeds cave size")
    cave = ((body.ljust(SUB_OFFSET, b"\xcc") + guard).ljust(POST_OFFSET, b"\xcc") + stub).ljust(DIAG_TABLE_OFFSET, b"\xcc") + table
    if short:
        d = _Asm(code_va + SHORT_OFFSET)
        _short(d, code_va + SUB_OFFSET, b.labels)
        cave = cave.ljust(SHORT_OFFSET, b"\xcc") + d.assemble()
        require(len(cave) <= CODE_SIZE, f"RB injury cave is {len(cave)} bytes, limit {CODE_SIZE}")
    return cave.ljust(CODE_SIZE, b"\xcc")

def sites(code_va):
    return [("weekly_injury_tick", WEEKLY_SITE, WEEKLY_BEFORE,
             b"\xe9" + struct.pack("<i", code_va - WEEKLY_SITE - 5)),
            ("sim_carrier_guard", CARRIER_SITE, CARRIER_BEFORE,
             b"\xe8" + struct.pack("<i", code_va + SUB_OFFSET - CARRIER_SITE - 5))]


def allocation(payload):
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    require(len(rows) == 1 and rows[0]["kind"] == "code" and rows[0]["size"] == CODE_SIZE
            and rows[0]["align"] == 16, "Missing or foreign RB injury allocation")
    return rows[0]


def _code_for_b81_sn2(code_va):
    """Frozen b81 round-1 cave (sn25 diagnosis table + 2% rotation, before economy2 raised rotation to 8%)."""
    from .nfl2k5_draft_ai import _Asm
    a = _Asm(code_va)
    _weekly(a, code_va + POST_OFFSET, mix_diag=True)
    body = a.assemble()
    b = _Asm(code_va + SUB_OFFSET)
    _carrier(b, rotation=1311)
    guard = b.assemble()
    c = _Asm(code_va + POST_OFFSET)
    _news_row(c, code_va + a.labels["next_team"], code_va + DIAG_TABLE_OFFSET)
    stub = c.assemble()
    table = struct.pack("<8H", *DIAG_TABLE)
    return (((body.ljust(SUB_OFFSET, b"\xcc") + guard).ljust(POST_OFFSET, b"\xcc") + stub)
            .ljust(DIAG_TABLE_OFFSET, b"\xcc") + table).ljust(CODE_SIZE, b"\xcc")


def _previous_revisions(code_va):
    """Earlier installs this release upgrades in place, newest first: (name, cave bytes, site list).

    b81_final1228i: beta 81 until 12/28 (a receiver in a halfback place kept every carry).
    b81_econ2: beta 81 from economy2 to 9ae8a19c9 (the 12/02 preview) and 61f7f7008 (before I06's diagnosed bit).
    b81_sn2: beta-81 round-1 integration (diagnosis table + 2% carry rotation, before economy2).
    b81_news: beta-81 SportsCenter preview with 8% rotation (posts kind-10 row, leaves diagnosis word at (0,0)).
    b81: beta 81 from the news row to cb688cea9 (2% carry rotation, leaves diagnosis word at (0,0)).
    b780: beta-80 / v0.9 and beta 81 before the news row (same hooks as now, its roll posts no row).
    b779: beta-79 / v0.8 (its roll also hit clubs a person controls; its guard at offset 256)."""
    from . import nfl2k5_sim_rb_injuries_b779 as b779
    from . import nfl2k5_sim_rb_injuries_b780 as b780
    from . import nfl2k5_sim_rb_injuries_b81 as b81
    return (("b81_final1228i", _code_for_b81_final1228i(code_va), sites(code_va)),
            ("b81_econ2", _code_for_b81_econ2(code_va), sites(code_va)),
            ("b81_sn2", _code_for_b81_sn2(code_va), sites(code_va)),
            ("b81_news", _code_for_b81_news(code_va), sites(code_va)),
            ("b81", b81.code_for(code_va), b81.sites(code_va)),
            ("b780", b780.code_for(code_va), b780.sites(code_va)),
            ("b779", b779.code_for(code_va), b779.sites(code_va)))


def _match(payload):
    """(state, revision): state is retail / applied / previous / foreign; revision names the previous install."""
    from . import nfl2k5_xbe_space as space
    from . import nfl2k5_sim_qb_injuries as quarterback
    from .nfl2k5_cave_oracle import XbeImage
    # b81 slice 2: Simulated injuries on Realistic or Custom parks the weekly jump (the game's own tail is back at
    # WEEKLY_SITE). Judge this owner on the executable with that option restored; when the quarterback option itself
    # does not read back, judge the raw bytes as before.
    try:
        payload = quarterback.physical_view(payload)
    except quarterback.ERRORS:
        pass
    image = XbeImage(payload)
    present = any(r["owner"] == OWNER for r in space.layout(payload)["allocations"])
    owned = allocation(payload) if present else None
    code_va = owned["va"] if owned else 0
    raw_sites = [image.read(va, len(before)) for _name, va, before, _after in sites(code_va)]
    if all(raw == before for raw, (_n, _va, before, _a) in zip(raw_sites, sites(code_va))):
        if not owned or image.read(code_va, CODE_SIZE) == b"\xcc" * CODE_SIZE:
            return "retail", None
        require(False, "Foreign or mixed RB injury site/code")
    require(owned is not None, "Foreign or mixed RB injury site/code")
    cave = image.read(code_va, CODE_SIZE)
    if cave == code_for(code_va) and raw_sites == [after for _n, _va, _b, after in sites(code_va)]:
        return "applied", None
    # b780 db2: the guard moved (256 -> 208), so each revision is judged on its own cave AND its own hooks together;
    # this release's cave behind a beta-79 carrier call, or the reverse, is no install of ours
    for name, prior_code, prior_sites in _previous_revisions(code_va):
        if cave == prior_code and raw_sites == [after for _n, _va, _b, after in prior_sites]:
            return "previous", name
    require(False, "Foreign or mixed RB injury site/code")


def _recognize(payload):
    return _match(payload)[0]


def previous_revision(payload):
    """Which earlier install an executable that reads "previous" carries ("b81", "b780" or "b779"), else None."""
    try:
        state, name = _match(payload)
    except (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError, OSError):
        return None
    return name if state == "previous" else None


def status(payload):
    try:
        return _recognize(payload)
    except (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError, OSError):
        return "foreign"


def apply(payload):
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    state = status(payload)
    if state == "foreign":
        raise SimRbInjuriesError("the source executable is not retail or Simulated RB short injuries")
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    if state == "previous":
        # b780 hunt1: a beta-79 / v0.8 install (same cave and hooks) is upgraded in place to the roll that leaves
        # clubs a person controls alone. b780 db2: the guard moved, so the carrier call is re-pointed as well; the
        # weekly hook keeps its bytes. b81 sportscenter: a beta-80 / v0.9 install (this release's hooks) gets the cave
        # with the news-row stub. Same allocation and address; the result equals a fresh install.
        code_va = allocation(payload)["va"]
        revision = previous_revision(payload)
        prior_code, prior_sites = next((c, t) for n, c, t in _previous_revisions(code_va) if n == revision)
        # b81 sportscenter: Simulated injuries on Realistic or Custom park the weekly jump (the game's own tail at
        # WEEKLY_SITE; the quarterback option restores the jump in its physical view, which status() reads). A parked
        # site stays parked: the upgrade changes the cave only, and the jump the option restores is the same bytes.
        from . import nfl2k5_sim_qb_injuries as quarterback
        try:
            physical = quarterback.physical_view(payload)
        except quarterback.ERRORS:
            physical = payload
        result, _ = space.install_code(payload, OWNER, code_for(code_va), previous=prior_code)
        image = XbeImage(result)
        physical_image = XbeImage(physical)
        buf = bytearray(result)
        edits = []
        for (name, va, retail, after), prior in zip(sites(code_va), prior_sites):
            off = image.offset(va, len(after))
            if bytes(buf[off:off + len(after)]) == after:
                continue
            if (va == WEEKLY_SITE and bytes(buf[off:off + len(after)]) == retail and physical != payload
                    and physical_image.read(va, len(after)) in (prior[3], after)):
                edits.append(dict(label=name, va=hex(va), parked_by="nfl2k5_sim_qb_injuries", unchanged=retail.hex()))
                continue
            require(bytes(buf[off:off + len(after)]) == prior[3], f"RB injury site {va:#x} is not the {revision} hook")
            buf[off:off + len(after)] = after
            edits.append(dict(label=name, va=hex(va), before=prior[3].hex(), after=after.hex()))
        for section in _sections(buf):
            buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
        result = bytes(buf)
        require(status(result) == "applied" and space.status(result) == "applied", "RB injury upgrade postcondition failed")
        return result, dict(common, status="applied", upgraded_from="previous", previous_revision=revision,
                            changed_bytes=space.count_differing_bytes(payload, result), edits=edits)
    before = payload
    receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "Simulated RB short injuries need the scale-out allocator")
            payload, receipt = space.extend_scaleout(payload, REQUESTS)
    owned = allocation(payload)
    code_va = owned["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _name, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"RB injury site {va:#x} is not retail")
        buf[off:off + len(new)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == "applied" and space.status(result) == "applied",
            "RB injury postcondition failed")
    return result, dict(common, status="applied", code_va=hex(code_va),
                        before_sha256=hashlib.sha256(before).hexdigest(),
                        after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result),
                        file_growth=len(result) - len(before), allocation=receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex())
                               for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "SUB_OFFSET", "WEEKLY_SITE", "WEEKLY_BEFORE",
           "CARRIER_SITE", "CARRIER_BEFORE", "BUILD_CAPTION", "HELP_TEXT", "code_for", "sites", "allocation",
           "status", "apply", "SimRbInjuriesError", "FULLBACK_POSITION", "FULLBACK_KEEP_THRESHOLD", "FULLBACK_REDRAWS",
           "UPGRADES_PREVIOUS", "POST_OFFSET", "DIAG_TABLE_OFFSET", "SHORT_DIAGNOSES", "LONG_DIAGNOSES", "DIAG_TABLE",
           "FN_POST_INJURY", "previous_revision"]
