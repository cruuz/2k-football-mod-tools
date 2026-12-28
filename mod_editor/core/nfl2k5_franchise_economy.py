"""DESIGN: opt-in 2026 franchise economy, with four real dollars per game dollar.

PROVED OFFLINE: byte guards and bounded native probes are in the economy tests.
The replacement code stays inside existing retail routines. No allocated
cave, persistent extension or new save field is required. Annual cap schedules
are approximations; contract cash and guarantees cannot be represented exactly.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import struct

from .nfl2k5_bump_strength import _sections, _section_for_offset, section_digest
from .nfl2k5_cave_oracle import XbeImage
from .nfl2k5_franchise_economy_code import WINDOWS, ROOKIE_TABLE, ROOKIE_TABLE_VA, SYMBOLS
from .nfl2k5_franchise_economy_code import MEMO_PIECES, MEMO_SYMBOLS

BUILD_CAPTION = "2026 franchise economy (experimental, real-dollar display)"
REAL_CAP_DOLLARS = 301_200_000
DOLLAR_SCALE = 4
GAME_CAP = REAL_CAP_DOLLARS // (1000 * DOLLAR_SCALE)
# DESIGN: repeat the observed change as a scenario, not an official forecast (revisions 1 to 9).
PREVIOUS_CAP_GROWTH = 301_200_000 / 279_200_000
# b81 economy revision 10: the real long-run growth, not one year's ratio. Official caps
# $120.0M (2011), $155.27M (2016), $301.2M (2026): compound 6.33% a year 2011-2026, 6.85% 2016-2026 (data file
# revision_10.cap_growth). A franchise keeps its stored cap and grows at this rate from its next rollover.
CAP_GROWTH = 1.065
SOURCE = "https://www.nfl.com/news/2026-nfl-free-agency-questions-answers"
PINS = {
    0x322eb0: "d73c5eb6d2ca06e132366d3b28297358d7d92b19330a75660c6a45b84379515d",
    0x322bb0: "2332cdddbc192c0bf4bdcee6d70815fda185dd02d17ce7c687f6677ee2eef572",
    0x323bb3: "18e4b926cc26c8485636850589cb49c6c4449300486ca07026052e0e8a97a56b",
    0x31e580: "2b3646f49553fc5f3a4a81ea5ac1385ab8bf3236f9437dd847a58b6ffd102af4",
    0x2bfbe0: "99c9612d45dda760560c05fd3567d3cae27bcc54c05b07677386c512dcd557f8",
    0x247bc6: "269a8b2e1242b18e7b98c7ea2251fe5c98cf7230b7fc87c7cc5f85b112f373d3",

    0x2BD440: "04c68607c55cfd54db5a8a94f522bc2f61b6914914dba84b05c511d8d8a4d39c",
    0x3228A0: "200a8f3dbfb2e8c8672e19c5c9b5c7a39d2f8cad55dcc32309d3c6467eec841e",
    0x322980: "0184657837ab7ad64c3f3a1cbb4397282f918899a8eacca2e82c8401d99152bf",
    0x2BAB20: "b710ddd55cffbc45a72d4b151e9fb9f753ac747eadd587eb26526c4b7990e790",
    ROOKIE_TABLE_VA: "fd43c8802c4fc4187dbd800c57dddb086f817e5a2b4bab00d98fbd5d14a26113",
    0x13EF17: "59d21dbfe2723882ccf08136295a2b573519daec780b40ccdda59bfa4ad17043",
    0x4FE7A0: "81e41c20b2c34089266941f30c4e125b0c964a92be301e966a3959a3b15cc792",
    0x2BACCA: "91046df2aa008410555df240b14243aa348b37cd16582c9d8a80ca305afccab2",
    0x13ED30: "a2cfdb5ce563576292af1eadeb02a14083ae709a037f6afb659e5a219d3d8796",
    0x13ECA0: "b38f0a0efc9ddd6e2a56e58581da229723090d2de23f9ee4d051a2e5f0a143ce",
}

# b778 fa1 (revision 2). PROVED OFFLINE: the retail stage-6 veteran cap cut 0x2BFAF0, called for
# every club from the offseason advance at 0x247FF5 (years pro >= 10, 210%), releases a veteran while
# payroll + 6000 >= cap when his base salary exceeds 2.1 x 0x2BD440(surplus, aging, remaining) and
# his dead money is below salary x remaining. The economy's 0x2BD440 answers surplus=1 with trade
# surplus, value + (value - salary) x min(remaining, 4) x 0.5, which clamps an overpaid player to
# one unit, so real contracts (Mahomes 48.53M vs 18.01M, Kittle 16.80M vs 1.84M, Stanley 16.45M vs
# 5.33M in 2027) were cut after free agency and the draft, when no club had room to sign them.
# Pass surplus=0 at this one call: the rule then compares salary with 2.1 x the player's modelled
# market value (Mahomes 38.35M, Kittle 12.09M, Stanley 9.04M), as retail compared it with its own
# bounded value. The cut still gives over-cap clubs relief from genuinely overpaid veterans; trades
# and every other 0x2BD440 caller are unchanged. A revision-1 image reads "legacy" and upgrades.
VETERAN_CUT_SURPLUS = 0x2BFB61              # push 1 (surplus) -> push 0, inside retail 0x2BFAF0
VETERAN_CUT_PATCHED = bytes.fromhex("6a00")
PINS[VETERAN_CUT_SURPLUS] = "5bbc5bfabfc3553dfedc9330b8318b2f152eb1da00cb08f894cc88b395a0b178"
# b778 fa1 (revision 2). PROVED OFFLINE: the rollover (0x247B40) lowers every rostered contract's years left
# with ((v - 1) ^ v) & 15 ^ v, so a player still on a club with 0 years left wraps to 15. Under the economy
# the renew gate refuses a renewal the club cannot afford and leaves him on the roster at 0 (the owner's MyNFL3,
# 2027: Humphrey, Chase Brown, Brisker, Togiai; native 2028 rollover: Chase Brown 15 of 1). Lower only a
# nonzero count; a player at 0 reaches the next re-signing stage as an expiring contract again.
ROLLOVER_DECREMENT = 0x247BA8
ROLLOVER_DECREMENT_PATCHED = bytes.fromhex("f642240f7403fe4a24") + b"\x90" * 7   # test; jz; dec byte [edx+0x24]
PINS[ROLLOVER_DECREMENT] = "4fbd4ad51bfce990b29a4f408fab5b2aad2c9f030cafebeb45c552d0c6a15cd8"
REVISION_2_SITES = frozenset({VETERAN_CUT_SURPLUS, ROLLOVER_DECREMENT})

# b778 fa2 (revision 3). 10/22: contract restructures; a club never has fewer than 50 players; lower players
# take the veteran minimum, or after a week or two unsigned the best one-year deal on the table.
# DESIGN (code in tools/franchise_economy/runtime.c, PROVED OFFLINE by the fa2 tests and Unicorn seasons):
# - CPU clubs restructure (the money still owed is re-papered over the years left as the back-loaded curve 6
#   with a 20% prorated bonus) before any cap release and before the stage-6 veteran cut;
# - a 50-player floor for CPU clubs at every weekly advance and after every stage action, filled with
#   lower-level depth (0x322BB0 with a capped budget); at the re-signing stage a club at the floor
#   re-signs an expiring player it can afford instead of releasing him; unsigned free agents no longer all
#   retire at the new league year (the zero-value shortcut in 0x2BCF90), so the pool never empties; the reconcile no longer releases below 50 except a
#   player paid twice the minimum; the user club's preseason gate and in-season trade check move from 42 to
#   50 players (the roster screen's release warning and 42-healthy-players check, inside the Contracts
#   editor's guarded span, are unchanged);
# - every free agent counts his unsigned weeks (player +0x25 bits 5-7, the retail offer-days field, whose
#   seed into new offers is cleared); after two weeks a free agent rated over 70 asks no more than the best
#   room on the table and the CPU club with that room signs him to a one-year prove-it deal.
# Code space: the retail weekly CPU fill 0x323870 (rebuilt in C) and five unreferenced retail library
# functions (WINDOWS "roster_a".."roster_e"; tools/franchise_economy/dead_code.py proves no encoding of any
# address inside them exists anywhere in the retail image). No allocator bytes.
AFTER_STAGE = 0x248628              # call 0x247AA0 (stage getter), common tail of the stage advance 0x2480B0
STAGE6_CASE = 0x24809C              # weekly-advance jump table entry for stage 6 (retail 0x247FD7)
USER_FLOOR = 0x2BF992               # cmp byte [ecx+0x11C], 42: the user club's preseason roster gate
USER_FLOOR_TEXT = 0xE8922A          # "42" in "The %s %s must have at least 42 players."
OFFER_DAYS_SEED = 0x32327E          # new offers copied player +0x25 bits 5-7 into their day count
FA_RETIREMENT = 0x2BDB74           # call 0x2BCF90 for each free agent in the retirement pass 0x2BDB00
# b779 vs1: the transaction list's "Signed ... (n/$...)" formats n from the live player record
# +0x27. 0x2BD900 clears both contract bytes when a signed player is released, so his old signing
# line reads "0 years". The formatter case at 0x369133 is replaced with a call to economy_txn_years,
# which keeps the live term while the player is under contract and otherwise reads the term the
# transaction log recorded (packed >> 5, low 16 bits). All signing log callers put 0 in the packed
# field's high part, so the shift is the recorded term. b779-int1: replayed onto revision 4 as a
# revision-4 site (the stub lives in the picks window's spare bytes, so the picks window changes too).
TXN_YEARS = 0x369133
TXN_YEARS_RETAIL = bytes.fromhex("8a512783e20f89542410")
PICKS_WINDOW = 0x2BAB20
EXPIRING_RELEASE = 0x3237AC        # call 0x322B60: the re-signing stage releases an expiring contract
USER_TRADE_FLOOR = 0x2BB13C         # cmp ebp, 42: an in-season trade may not leave the user club below it
USER_TRADE_TEXT = 0xE99FA4          # "42" in "You must keep 42 players on your team or you will not be able to ..."
FLOOR_PLAYERS = 50
for _va, _digest in ((0x323870, "7ff0b7859e73de1e317c60d8c9d3f405f5e5519767a0e1923583a29dd07174ee"),
                     (0x396F50, "9ef09938fc4ad15399b0f2d82b8cb69e9fb9dbb3ddccff0ddef0d8c8b06c358b"),
                     (0x3B9F60, "e11762e6b811b005ce4599cf3e5ad83dc308d7c60c267f13522ec0276b220eb1"),
                     (0x3D2890, "144d399994dc288d29b729f8172ecba63d4ce22a1e66427b0f4e70426dc95565"),
                     (0x3BA4B0, "ac9713c06a3ec301ddf29ec79afdc40699b72730df3ed8e17303809076ef8f97"),
                     (0x3975F0, "3bfc5caea3ae7fb715b36e87d20e2e45d00d8da5d244823709af655fcdadbe9a"),
                     (AFTER_STAGE, "616fba6e927995227a28dfaa4392af04117e12fa040eef3097a1b3e7a10a8d2a"),
                     (STAGE6_CASE, "9efa9ffce65d9200a058489aa95613df2cfe39ed542ba6ffd5212bc4d48b41f4"),
                     (USER_FLOOR, "55d6f7b48ba7c82a511e35fc6bc68a1504cbca1f9cb3cda3e91ca7c06f010eb4"),
                     (USER_FLOOR_TEXT, "e24460917716856724254344202653c566f02f7c2074430cd4b9b6884b39c5cd"),
                     (OFFER_DAYS_SEED, "b4296d8e851226474af9a26c93be4874e70e454e69e0dc4c52bf790ac1a806b1"),
                     (USER_TRADE_FLOOR, "490566c6a8181843df6c7111073ac94bc538a1bce677071bb93660193154107a"),
                     (EXPIRING_RELEASE, "df8ba409850ca02e7cb8d6609900617acc3c9a69c2b5b9860f9a953650ffb4e8"),
                     (TXN_YEARS, "26f69ea76f3ceabb519494c1f55f1a33e02bc06f27cd7a9c9873dc844f0016ec"),
                     (FA_RETIREMENT, "fe751a30c55501954375e0fd44439dc22498b7e447f069b7ad11817f220119d2"),
                     (USER_TRADE_TEXT, "e24460917716856724254344202653c566f02f7c2074430cd4b9b6884b39c5cd")):
    PINS[_va] = _digest
# Revision 1 and 2 bytes of every site whose revision-3 bytes differ (the windows and the jumps into code
# that moved), so an image built before revision 3 reads "legacy" and is upgraded in place.
PREVIOUS = {
    # b779 vs1: the picks window of revisions 1 to 3 (every beta-78 / v0.7 image), before the
    # transaction-years stub joined its spare bytes; it reads "previous" and is rewritten on upgrade.
    PICKS_WINDOW: "1329e11a30b5e42b215e27919b6331e37222f908828a3c12c44c98553f4dc484",
    0x13ECA0: "4ffed08531493e9a5b249be6eb693b41a725dd59b730397ed269bd67cf1a5bef",
    0x13ED30: "e6db715c203a5ad265ccc283cd7b1c10d07d04f1a5e1c034ffef0245703f19e0",
    0x247BC6: "93bcf088d60a02096f8e9e588f0e0897189d4d145f3f47edcde91f78312acf5b",
    0x2BD440: "2098009afa479031474985580d1f68117db5ee9a30bf2c279103e660056624d6",
    0x2BFBE0: "368e9c6e5bef2a33c8d76f7fa2ab3bfe9e6f1c7c2b7040ebb8e171a411713ae7",
    0x31E580: "d26d9f9f8d2ab7144de95395d1c3116cefc1c06be3883994df9635c6c1900dc0",
    0x3228A0: "57c1299559f569bdd29b5d4236e088d39c422aadfeaef22388c47dd6c7f29833",
    0x322980: "379c73f85730ba9bad62e9f7627b5dd40a6212ebd9623c26883b6aa71c1db0c6",
    0x322EB0: "0ffa41ad20216692b7381d437159d0533eda6d0a495ec06bfd9d14f30a7c830f",
    0x323BB3: "b4b95b9f37daf14470599da75ef463b6aeea0e35a8c3ba6579830ccd8c3e20f3",
}
REVISION_3_SITES = frozenset({0x323870, 0x396F50, 0x3B9F60, 0x3D2890, 0x3BA4B0, 0x3975F0, AFTER_STAGE, STAGE6_CASE,
                              USER_FLOOR, USER_FLOOR_TEXT, OFFER_DAYS_SEED, USER_TRADE_FLOOR, USER_TRADE_TEXT,
                              EXPIRING_RELEASE, FA_RETIREMENT})

# b779 rc1 (revision 4). PROVED OFFLINE (Unicorn, released v0.7 XBE + disc ROST, retirement pass 0x2BDB00 ->
# Combine cleanup 0x2BDA90 -> class generator 0x2BE940): revision 3 keeps unsigned free agents, so the pass
# retires only 236 and tops retirements up until free + retiring >= 380 counting the 144 create vacancies as
# free; the allocator 0x2BD390 takes the first 380 records with bit 2 clear (vacancies included) and each
# prospect keeps the reused record's old position. The second class was 144 FB, 4 QB, 0 K, 0 P, and no
# vacancy was left for Create Player, MyCareer or a moment/historic import (player reports 10/27-28).
# Revision 4 (code in the unreferenced retail library functions 0x382200 and 0x41E2A0, tools/franchise_economy/dead_code.py):
# - the allocator and the pass's free count skip create vacancies (flags & 5 != 0), so the top-up retires
#   enough of the lowest-rated free agents for a full class and every vacancy survives;
# - prospect k of a class takes the k-th slot of the disc class window's position mix (27 QB, 19 K, 23 P,
#   41 WR ... 23 DE), with OLB slots as LB when no rostered player carries OLB (the one-pool scheme).
CLASS_ALLOCATOR_TEST = 0x2BD3C0     # call 0x2BD380 in the class allocator 0x2BD390
CLASS_FREE_COUNT = 0x2BDCAE         # call 0x2BD380 in the retirement pass's free-record count
CLASS_POSITION = 0x2BE91D           # movzx edx, [eax+0x35]; mov ecx, eax in the class loop 0x2BE900
# b779 rc1: the stage-7 advance (0x24821A) asks 0x2BF950 (payroll <= cap, active <= the in-season limit) for each
# user club and refuses with "You must be under the salary cap and have a maximum of 53 players ..."; the Season
# screen's automatic advance asks again at once, so the notice never went away. economy_preseason_gate first cuts
# a club over the limit with the native cut-down 0x2BF9A0, as retail's Simulate Preseason path 0x2BFD60 does.
PRESEASON_GATE = 0x248241           # call 0x2BF950 in the stage-7 (preseason -> regular season) advance
# b779 rc1 (10/28, deep classes, retirement by age): generated classes ask for CLASS_SIZE prospects and the
# retirement pass makes room for that many; its top-up retires only free agents past their position's age (oldest
# first), then if still short the lowest-rated within two years of it; only to keep a class at MIN_CLASS (450 since
# b779 ag1's 4,096-record arena; 350 before) the floor (runtime.c MIN_CLASS, variant B: generated never-played only).
CLASS_SIZE = 450
MIN_CLASS = 450          # runtime.c MIN_CLASS (b779 ag1)
CLASS_COUNT = 0x2BF942              # mov ecx, 0x17C before the preseason -> regular season class (0x2BF8B0)
CLASS_TARGET_CMP = 0x2BDCC4         # cmp eax, 0x17C: free + retiring records the pass wants
CLASS_TARGET_NEED = 0x2BDCCB        # mov ecx, 0x17C: the same target for the top-up's count
CLASS_TOPUP = 0x2BDCD6              # call 0x2BD0E0: the lowest-rated free agents of any age
# Class floor mode (runtime.c economy_floor_protected). 2, the default (10/28): the floor takes only
# generated players with no career history, any age, lowest-rated first; real and created identities and anyone
# with history are never taken by it. 1: the same, 27 or older and rated 60 or less only. 0: the oldest free agents.
FLOOR_PROTECTED_VA = SYMBOLS["economy_floor_protected"]
# b779 rc1 (10/28): the native cut-down 0x2BF9A0 jumps to economy_smart_cut, which keeps
# modern 53-man position minimums and releases the lowest-rated player at a position above its minimum first.
SMART_CUT = 0x2BF9A0
for _va, _digest in ((0x382200, "dc79bd8fe3a5e4434acf93056e6e304d0cfd27e357e5f39f7cc8d0cb02395dfb"),
                     (CLASS_ALLOCATOR_TEST, "91c65bd8dfe375045d530c034260d1a544235a843998bff7e9829cac9ef2eb0d"),
                     (CLASS_FREE_COUNT, "7f03603229d3a06e2d02df062acf57d6a44497e3478eff1282674dd829334c10"),
                     (CLASS_POSITION, "a903b0c5b757d2cf70e654919af4145c3cf31d154b59e65d1789d2f3961b137d"),
                     (PRESEASON_GATE, "551b621b386d156f5f45bfae6b145c26bf3977a4dee94547f9bd9d9ecac98e17"),
                     (CLASS_COUNT, "f008c3fa909493263fd331107548176e582177a844cf24494a65a528282960fe"), (CLASS_TARGET_CMP, "075f6eb388d93fa575f9b33881521db17155f726719799a6277ccb13f317d9ba"), (CLASS_TARGET_NEED, "f008c3fa909493263fd331107548176e582177a844cf24494a65a528282960fe"),
                     (CLASS_TOPUP, "03bb89c27f1d99b2d64519869c63afbb1bf09143bfbeae0017d38785f312a4a5"), (0x3A5F20, "932cacdaee4ff7c5eab50c13fa7b179c41e50dde4fe9a91587a09dbf1eba8956"), (0x3BAB20, "64eede86bf0bcb5253985b1d803e8d72d59a173eb6b2067abab634eb72adcc4e"),
                     (0x3E2310, "13baf0ded46367e2a729f859d8138e99a03b870ec8083d8775afec21bcb29eaf"),
                     (0x3DBC10, "6f22f98b376a8bed14faf2552886a6b5396ca8347ea08e98ad8b1813c5ad2244"), (0x3E9740, "94bd3db8784a2160f517bbf77e925a896179d1cafe956e1b4b34a27f38553b8a"), (0x3E21D0, "30a0fdf7c568efef21be4aeaa4461f101cca85fd9a54263e904ac053531de2c2"), (SMART_CUT, "80de623189dff97009270660244c36ede5826af2767e09527ec4670d0cb14600"),
                     (0x41E2A0, "6380da53ed52f0ec42021477b15a441b2b0532da2189e902ea9c02225ff7aec7")):
    PINS[_va] = _digest
REVISION_4_SITES = frozenset({0x382200, 0x41E2A0, 0x3A5F20, 0x3BAB20, 0x3E2310, 0x3E9740, 0x3E21D0, 0x3DBC10, SMART_CUT, CLASS_ALLOCATOR_TEST, CLASS_FREE_COUNT,
                              CLASS_POSITION, PRESEASON_GATE, CLASS_COUNT, CLASS_TARGET_CMP, CLASS_TARGET_NEED,
                              CLASS_TOPUP, TXN_YEARS})  # b779 vs1: the transaction-years call
# b780 b4-economy (revision 5, row D10; v0.8 known issue "CPU clubs still sign and cut fringe players in camp").
# PROVED OFFLINE (Unicorn, released v0.8 XBE + disc ROST, every game played): (1) trim() held every CPU club at 54
# after every stage action all year, so right after the draft each club released about six players, many of them
# that day's picks; it now keeps the native camp limit (0x247AF0: 65) until the regular season, and the season
# gate's smart cut-down makes the one cut to 53. (2) In season every CPU club signed a long-unsigned 70+ free agent
# and cut a player for him every week (weeks 1-4 of the first season: 32 a week, median overall 74 in, 50 out); the
# prove-it pass now offers a free agent only to clubs with an open spot below 53, so its cut never runs. Code: the
# reconcile, roster_c and roster_m windows. A revision-4 image (beta-79 / v0.8, and the revision-3 v0.7, whose
# bytes at these three windows are the same) upgrades in place.
REVISION_5_SITES = frozenset({0x2BFBE0, 0x3D2890, 0x3DBC10})
PREVIOUS_REVISION_4 = {
    0x2BFBE0: "2799f37d8a03a2f2461bc433c91551d686d2470ac4799536a6333f7365a962cb",   # reconcile (trim at 54)
    0x3D2890: "54acdc781f3da60b581bd64136523c9ea28f32386333b84051f0157fa410cff3",   # roster_c (best room: any club)
    0x3DBC10: "00e9fe65190ac0bf28e38e740cd4f929f449b091f97a5ba6cdb4f75de1349d48",   # roster_m (no camp limit)
}
# b780 b1-draft (row B1; SharkMagick 11/01 on the original rosters: "kickers getting drafted in R3 again", "only one
# qb"): the class half of revision 4 (create vacancies kept, every class from the position mix) is a bug fix that
# every franchise draft needs, not an economy preference. The draft class owner (nfl2k5_draft_class) installs these
# four sites without the economy. They are the economy's own bytes: window "roster_f" is self-contained (it reads
# only the roster root 0xB72918, the class countdown 0xE41CDC and its own mix) and the three call sites reach only
# it. An image that carries only these four reads "retail" here, and the economy installs over them unchanged.
CLASS_WINDOW = 0x382200
CLASS_SITES = frozenset({CLASS_WINDOW, CLASS_ALLOCATOR_TEST, CLASS_FREE_COUNT, CLASS_POSITION})
# b780 hunt1 (revision 6). PROVED OFFLINE (the game's own franchise flow on the SOFTDRINK 2K28 v0.9 RC executable and
# roster, seed 2602, every K/P release and signing traced): the retail stage-6 veteran cap cut (0x2BFAF0, every club
# from 0x247FF5) released Chicago's and Kansas City's only kickers (Santos, Butker); the stage-6 fill that follows
# replaced neither (v0.8, whose trim held camps at 54, signed Jacoby Howell for Chicago in the same stage), so both
# clubs started the season, and played it, with no kicker while 30 kickers were free agents. The cut's own release call
# now goes through economy_vet_release (roster_m's spare bytes), which never releases a club's last healthy K or P and
# otherwise jumps to the native release 0x2BD900 with the same registers, arguments and return address. Every other
# release of the cut, and every other position, is unchanged. A revision-5 image (beta-80 RC) and a revision-4 image
# (beta-79 / v0.8: roster_m and these sites as revision 4 had them) read "legacy" and upgrade in place.
#
# The same revision lets a club with no K or P sign one in camp: the fill gate (economy_fill_gate, the money window's
# tail) refused every CPU fill signing for a club of 54 or more (a rule from the 54-man camps of revisions 3 and 4);
# with revision 5's native camp of up to 65 a club that lost its only kicker or punter to an expiring contract or a
# retirement could not sign one again before the season gate (seed 2602, year 4: Kansas City's Butker was not
# re-signed and the club opened the season with no kicker). A K or P signing now skips the count test below the
# native 65 and keeps the cap-room rule (economy_fill_room + 9, its body after the count test); every other signing
# keeps the gate as it was.
VETERAN_CUT_RELEASE = 0x2BFBBD      # call 0x2BD900 (the native release) inside the retail veteran cap cut 0x2BFAF0
PINS[VETERAN_CUT_RELEASE] = "3d18b8832025dceab76a172af5a2e1082b4c45ca0d57b922dae19d762e4e2414"
ROSTER_M_WINDOW = 0x3DBC10
MONEY_WINDOW = 0x31E580
# b780 hunt1 (revision 6, FIXWAVE #5): a played game can hurt a kicker or a punter (the collision injury chain 0x137520 /
# 0x137680 -> 0x1373C0 -> 0x136B10 tests no position), and the CPU fill never asked for a replacement (the native need
# 0x2BD880 counts injured players). In season the weekly upkeep (roster_a) now calls economy_cover (roster_h, after its
# read-only byte): a CPU club with no healthy K (or P) signs one, a club at 53 first making room with the smart cut.
# b81 #46 (revision 10): economy_cover moved to window kp_cover (0x2DCC10); a full club releases exactly one man (kp_pick:
# the lowest healthy rating among non-starters at a position above its keep target; never a QB, K or P), then the K or P
# signs past the cap gate at his league minimum (kp_min, kp_deal); it also runs in stage 9 after the week's games and
# releases a spare K or P; roster_h's tail holds the stage-9 call.
ROSTER_A_WINDOW = 0x396F50
ROSTER_H_WINDOW = 0x3A5F20
REVISION_6_WINDOWS = frozenset({ROSTER_M_WINDOW, MONEY_WINDOW, ROSTER_A_WINDOW, ROSTER_H_WINDOW})
REVISION_6_SITES = frozenset({VETERAN_CUT_RELEASE}) | REVISION_6_WINDOWS
PREVIOUS_REVISION_5 = {             # the windows as revision 5 (and, for money, revisions 3 and 4) installed them
    ROSTER_M_WINDOW: "8598a66655239f218e2976ca5265172b449bdeb5d7598e38288e03d4c216c934",   # roster_m before the release guard
    MONEY_WINDOW: "89f77f74f246f1457c67a46019e43d3715acd906e87c78f240852a8cb057aafe",      # the gate with the count test only
    ROSTER_A_WINDOW: "6be2398d8741253061b23f6b1f8771b01930b89afeb045ca1139244000331d73",   # upkeep without the K/P cover
    ROSTER_H_WINDOW: "7acc32405997a296298697ce845112c708b40887729aa8121cadcbac3e1eca77",   # the class top-up alone
}
# b780 econ3 (revision 7, BETA81_QUEUE Q33 and Q45). PROVED OFFLINE (the game's own franchise flow, hunt1 screener, seed
# 2602, four offseasons on the v0.9 RC executable and roster: run F against the revision-7 upgrade of the same image).
# Q33, CPU roster drift (HUNT6; QBs 2.72 to 3.72 a club, 22 clubs with 4 or more, DT 5.25 to 3.44, TE 3.56 to 3.00, 3 of
# 22 safeties drafted in year 1 against 35 of 44 tackles):
# - the smart cut-down (roster_l) cuts in tiers (roster_n's tables): a position above its modern maximum (QB 3, FB 2),
#   then a position above the 2024 53-man keep target, then above the minimum (as before), then any position with two
#   or more;
#   raw overalls are not comparable across positions, so the old "lowest overall above a minimum" cut 30 to 57 DTs at
#   every season gate and never a fourth QB;
# - a computer club at its modern maximum at a position (QB 3, K 1, P 1, FB 2) gets no prove-it signing (club_level,
#   called by economy_best_room) and makes no free-agent bid (economy_offer_both, behind the offer gate);
# - the native depth cells the economy reads move to modern values where it reads them (FS and SS minimum 2, TE minimum
#   3, QB wanted 3: economy_need for the CPU fill, club_level, and the draft need's minimum call at 0x31E02D in
#   0x31DEA0, so safeties and tight ends rank as needs in the CPU draft). The tables at 0x521C68 / 0x521C20 are not
#   written (nfl2k5_position_pools owns them; MyCareer's advisory reads them).
# Q45 (coordinator 11/03: "Cut only when a club is over the cap, or can't fit two league-minimum signings"): the stage-6
# restructures (economy_clubs) and the retail veteran cap cut's releases (economy_vet_release -> economy_vet_pick) act
# only while payroll + two rookie minimums exceeds the cap (was payroll + 6000, $24M, >= cap), and the cut releases the
# player above his position's minimum whose charge clears the shortfall with the least value lost, charted starters
# last (coordinator 11/04), never the last healthy K or P. Code: two more unreferenced retail library functions (roster_n 0x3C0920, roster_o 0x264AC0; dead_code.py),
# and the contracts, week, roster_a, roster_c, roster_d, roster_l and roster_m windows. A revision-6 image (and every
# older one) reads "legacy" and upgrades in place.
DRAFT_NEED_MINIMUM = 0x31E02D       # call 0x2BD410 (native minimum) in the draft need 0x31DEA0
ROSTER_N_WINDOW = 0x3C0920
ROSTER_O_WINDOW = 0x264AC0
PINS[DRAFT_NEED_MINIMUM] = "7d81075f5e933d4985cb09d7bc121431f2e58bd80b0c370ea54894a7beb443fe"
PINS[ROSTER_N_WINDOW] = "0acdd04030bf3c49cc3377ba0638a24e3148e5b06e6641c8583206105ccc387b"
PINS[ROSTER_O_WINDOW] = "5a6643fac404521c9f37c72989ea8b406cd04040ba31add1a83c2da6e2d5a938"
REVISION_7_NEW = frozenset({DRAFT_NEED_MINIMUM, ROSTER_N_WINDOW, ROSTER_O_WINDOW})
PREVIOUS_REVISION_6 = {             # the windows revision 7 rewrites, as revision 6 installed them
    0x3228A0: "54ed4fb62c422d2319d9c29c0a3cd0564a1b95641f71dcc4a6647c496451be8d",   # contracts (offer gate: room only)
    0x323870: "8272fdbcca8a0f2015d99f13c4e7220cc4a826adc236dc8321854379b828c4a1",   # week (fill's revision-6 address)
    ROSTER_A_WINDOW: "ffa79836c601541f4a7b30d9acbfe66a1a14fe8977a2ce68da01d0232bfbdcfc",   # fill on the native need
    0x3D2890: "f381cf526373970fdbfd76a1186e8b5e7bb9f20d5c0535505d8cd018f788af23",   # roster_c (best room, native depth)
    0x3BA4B0: "d88fa0bb64477da24f4e8c7faa875de0be6f0947a395ef8c8d871b4e16922fc5",   # roster_d (restructure within 6000)
    0x3E21D0: "f89f1e04149d31cb0ebb1dfc0ac5736b2cc8fa83588a5225890e17183c910a3f",   # roster_l (minimum-only smart cut)
    ROSTER_M_WINDOW: "47b7240b14bb22604529c6e495f16926db5c972b2472ff67c61813a33b777abb",   # roster_m (K/P guard only)
}
REVISION_7_SITES = REVISION_7_NEW | frozenset(PREVIOUS_REVISION_6)
# The smart cut's modern maxima (runtime.c cut_rows row 0) by position code, for readers that predict the cut (MyCareer's
# draft advisory reads the native maximum table, whose QB 4 the cut no longer keeps when the economy is installed).
CUT_MAXIMUM = {0: 3, 8: 2}
# b81 practice squads (revision 8, REMAINING R60). In every recorded ten-season franchise (2 organic dynasties and the 8
# qb34 P5 roots, 65 season transitions) no player ever joined a practice squad: beta 76.5 retired the automatic demotion
# at final cuts and nothing else adds a reserve, so the shipped 128 reserves only retired away (9 left by 2035). In the
# stage-7 action, right after the preseason -> regular season gate (0x2485DB, unchanged), its call of the next draft class
# (0x2485E0, retail call 0x2BF8B0) goes to economy_squad_gate (tools/franchise_economy/runtime.c): every club no person
# manages tops its practice squad up to 12 from the free-agent list, then the class is made. Round by round over a
# 12-slot position mix without a QB, the clubs in an order that turns with the slot and the season (review 11/20: no club
# favoured by its index), each slot a hash-chosen healthy free agent with years pro <= 3 (not the best-rated); the native
# free-agent removal, the squad's append and its own ps_demote; a one-year minimum deal; no RNG, no transaction row. Code:
# six more unreferenced retail functions (dead_code.py WINDOWS roster_p..roster_u). A revision-7 image (released v0.9,
# every beta 81 disc so far) reads "legacy" and upgrades in place. (The gate's own call 0x2485DB lies in
# nfl2k5_progression's guarded "Preseason calls" span 0x2485B6 + 0x2A; 0x2485E0 is outside every guard and span.)
SQUAD_GATE = 0x2485E0               # call 0x2BF8B0 (the next draft class) right after the gate in the stage-7 action
PINS[SQUAD_GATE] = "e9493963a6cb9526a85b7b338e4fc98da1f30f0ff845cdc77c6d2566d96caa64"
SQUAD_WINDOWS = {                   # retail sha256 of each window's bytes (dead_code.py WINDOWS)
    0x38D3E0: "56f4e445ce5f93581e0676bc3308fd7c203a05e8fddee8c76ee6a0120522daeb",   # roster_p: the hash pick of a young free agent
    0x1C62E0: "b062e461131d35405759a1b89f6b58e0c8390f8532a73526113350ebb480c992",   # roster_q: the three rounds' position mix
    0x343040: "cdf33bb1c95a330336a8dc9b1f8b1f324fa382da4bab96c5b20e06692cb86acc",   # roster_r: one squad signing
    0x3E9A90: "04343c196ca45460668f254456e50e0e97f8950c728aa6c52384a47339c1cb4f",   # roster_s: economy_squad_expire (the rollover call)
    0x3E9CD0: "5d5df93f0747d8134d1c4c2502c4350caea4f033b513626ad5d08f2325f90a84",   # roster_t: economy_squad_gate (the gate call)
    0x3220B0: "91cf637d17206732620e7706abdb4f7fab2b0b4269de74921a0f05ae3eacde72",   # roster_u: the squad storage test
}
for _va, _digest in SQUAD_WINDOWS.items():
    PINS[_va] = _digest
# The same revision lets the squad's one-year deals expire at the rollover: the rollover's call of the injured-reserve
# return (0x247B79, retail call 0x246F90, after the retirements, while each club holds its 53 and its reserves) goes to
# economy_squad_expire, which first returns the reserves of every club the CPU runs to the free-agent list (no contract),
# so camps keep the full offseason roster and squads re-form every year.
SQUAD_EXPIRE = 0x247B79
PINS[SQUAD_EXPIRE] = "9fc06df982b634efc45adf0d757738512d523c30cbabb7f2c067cbcd01b75ad0"
REVISION_8_NEW = frozenset({SQUAD_GATE, SQUAD_EXPIRE}) | frozenset(SQUAD_WINDOWS)
# b81 team building (revision 9): economy_room_for_signing, the cap room a CPU club may spend on a
# free-agent signing (cap room less 10), in one more unreferenced retail function (dead_code.py WINDOWS "roster_v", from
# the team-building lane's proof). The team-building wishes (nfl2k5_team_building) call it at its pinned entry 0x2D82F0;
# the economy lane's revision 10 changes only its body. No other site changes: a revision-8 image reads "legacy" and
# upgrades in place by writing that window.
ROOM_FOR_SIGNING_WINDOW = 0x2D82F0
PINS[ROOM_FOR_SIGNING_WINDOW] = "58e11dd15a15fd5c794376c38955800f8a89a1f94d53811c4f3b4aef314055a3"
REVISION_9_NEW = frozenset({ROOM_FOR_SIGNING_WINDOW})
# b81 economy revision 10 (economy lane DESIGN.txt; project rules 2026-11-25). The ten-season panel 68001-68004
# (8b180ed5): from 2031 every CPU club sat at 96-100% of the cap (real median room 2.9%), up to 17 starter-grade free
# agents a league were unsigned at week 18, 5-6 year deals were 22% of the active book (real 0.8%). Code in
# tools/franchise_economy/runtime.c (revision-10 block): a price by rank on the real market curve, falling free-agent
# asks, the prove-it ask over the clubs that can sign him, lengths from the real mix of age and price, a cap reserve,
# cap casualties before re-signing, restructures once, over-cap releases by value lost, kickers and punters compete in
# camp, cap growth 1.065. New sites: the retail "years wanted" routine 0x322690 (rewritten; its four callers keep its
# entry), the unreferenced retail functions in R10_WINDOW_PINS (dead_code.py), the CPU offer's random -1..+2 years at
# 0x3241A3 (now 0; the
# RNG call stays), the re-signing stage's call at 0x248426 (cap casualties first). Rewritten: the windows below and the
# rollover's reconcile call (0x247BC6: the cap by value first). A revision-8 image (and every older one) reads "legacy"
# and upgrades in place. Revision 9 (team building) is merged under it: its economy_room_for_signing window (roster_v)
# is rewritten too (its body now leaves the reserve).
YEARS_WINDOW = 0x322690
OFFER_JITTER = 0x3241A3             # mov esi, eax; and esi, 3; dec esi (the offer's years jitter) in 0x324180
OFFER_JITTER_PATCHED = bytes.fromhex("31f690909090")   # xor esi, esi (jitter 0; the RNG call before it still runs)
RESIGN_STAGE = 0x248426             # call 0x323720 (the re-signing stage) in the stage action 0x2480B0
ROLLOVER_RECONCILE = 0x247BC6       # the rollover's call of the reconcile (revision 1 on)
# b81 #46 (the combined judge's RR1, 11/27): the weekly advance's stage-9 path (0x247E6E) jumps past its weekly CPU pass
# (0x248010 -> economy_week), so the in-season K/P cover never ran in the playoffs. Stage 9's sim call (0x247E77: call
# 0xC7CB0, the week's games) now calls economy_stage9, which sims the week, then covers every computer club of the 32 and
# returns to 0x247E7C: stage 8's order (review F1; the first version covered before the games from the jump-table entry
# 0x2480A8, which is retail again). The cover itself is in unreferenced retail functions (kp_* windows below).
STAGE9_SIM = 0x247E77
R10_WINDOW_PINS = {                 # retail sha256 of each window the revision takes
    0x322690: "6c05c4b9b81c9daa33f857035a8a548b1124bd3d94c4b73a35adf01ab65476b5",   # years: the years-wanted routine
    0x5DE10: "a416917f31c92569edf3815ddf7ca6b45072b946cb4fc26c6350573d715c6b77",
    0x87DC0: "45a9bbfd6e95ec93b537a9c1e244b67a37563d649d1e5a2510bc3101874a16fc",
    0x8E150: "3529c20c04a95443cf43885f8996b4c98e743f642d4ef162bf01e29fdc26c4d5",
    0x975A0: "96b6ae806f961c2bf4d3e028933f2e52f0ae8fa13df76861eea06a45ea968d47",
    0xC4930: "127819bc6f1abd7c225adec557875003abed239718d54d48942591d34aecd995",
    0xF3300: "c3ee5ae4a10a7911e72f7d66bbe50a29f1a4cd31b765e7b7bde390abb3e5c580",
    0x10D210: "3b2184a737175e41cb2d84d2cf477cc00f3c4267fb63585136ab44c319d3dae8",
    0x118A40: "d92be35b5891db2d12dff50f25dd9917e60fb56f910ce0d1bd32e5052992f5cc",
    0x12E110: "3b2184a737175e41cb2d84d2cf477cc00f3c4267fb63585136ab44c319d3dae8",
    0x1B6CB0: "d35f07fdd5baddf5f04e3f4c10749daf1dbf575710e0605cd0ab16a654af3994",
    0x224420: "7e7909c8240985deaa3d49bc783f54a950ff50c52cdf541678b9a8bb23172f27",
    0x25DEE0: "9996390e48cfdec438cba431c2d1d4e398acb6ff8e1286c558c950f385de7e65",
    0x2B3F40: "b26ec31dcc429c0e710a078ebaa0ace0ec593dcac4e0e67e4df2c6c756a39817",
    0x31EFA0: "dbcf86c6d0030d21b618b3efa31718932ab0acda6e5f24407a7710c053f35fd9",
    0x328CE0: "204c8f57ec690b184b44a1fab8a088a3ff6ec34b0b287a35949470c76a9364f1",
    0x332940: "3b2184a737175e41cb2d84d2cf477cc00f3c4267fb63585136ab44c319d3dae8",
    0x347F40: "3b2184a737175e41cb2d84d2cf477cc00f3c4267fb63585136ab44c319d3dae8",
    0x351D60: "3b2184a737175e41cb2d84d2cf477cc00f3c4267fb63585136ab44c319d3dae8",
    0x39C3F0: "aef02c320b3b1e737e0f3faa0e0ce41f3865c77d8b33da34f467f5d46f154917",
    0x3C8E00: "584184aca675af2dde2bfaf929b08597ffc0baba86dcea8864daf7a8d5eceb8f",
    0x3C98C0: "704783e70d8408dea647fbe7a4263b62990516b5aa6287e5a1297886b136f9d4",
    0x3D3390: "ef8bfbaf8b64e1013530787507f9869e3a56deabe6b8cdf9a1c7462d4cfae140",
    0x121900: "620b4d0a07b0b475b62112680a330be15cedca91e299e04259496609d67192e3",   # the prove-it hole priority
    0x17A480: "e71b40560481d14dbbcac0bef95159c3b3c82c239a10be6f5607305e3efab317",   # the prove-it hole priority
    0x256230: "7e3e4d4ef768950751781e7d6d63d8d5cd5575cb4c732cb4597f9aa8486f5999",   # the prove-it hole priority
    0x26CB60: "a416917f31c92569edf3815ddf7ca6b45072b946cb4fc26c6350573d715c6b77",   # the prove-it hole priority
    0x2EC530: "30a455cfe830fe4df653d6caa045e11678ac1110fb2e8151320a4f510b3a93ed",   # the prove-it hole priority
    0x2EE400: "156528052eb0fae5ea043bb10762a9115728e51758c77004a6c981f794137247",   # the prove-it hole priority
    0x3D62D0: "d6dfaf369d58832c4c1da8418eca627611b2fc7d39696725075a14ac9fd2b86c",   # the prove-it hole priority
    0x3E1030: "48b4ba8ad1e9a274bd48ee6a33f75102dada6b2aaea72cc1ba3724f2b80067a1",   # the prove-it hole priority
    0xECCE0: "092083c0c58dc5b42a6d95061454d491fc4b13a54eb5bd32a837c25ceea3f85d",   # the prove-it hole priority (team_need.h mid-rank ruling)
    0x9AB90: "9a80ce598a961cfcafea31f99e3c87f2450a8329f51d6c8891a33888e6e325f0",   # the prove-it hole priority (team_need.h mid-rank ruling)
    0x35B2F0: "041631f61249f34975cf1985aefd7f7f0ecb3b283325b0ee2ed538c2d96c5409",   # the prove-it hole priority (team_need.h mid-rank ruling)
    0x65380: "03b6f083b6e429bc9f815643fb668887d33154b97bc77e11c07a53ab1e451e25",   # the prove-it hole priority (team_need.h mid-rank ruling)
    0x65940: "20dcb7de3fb8abad5909d06f7de4b1fdccdda7087c1d0bbb6c2a0ec0e9ae2871",   # economy_prove_club (keeps the week stubs at their addresses)
    0x6F420: "e5c4bd553d6342316f547b146c89c20c4877e936d6500c8d6ec4624799ae3600",   # restructure_best + economy_release
    0x15E9D0: "20f03f798baf9489d32685f6bc3115606680117bdb9729e6745a760bfa50b228",   # restructured: a club's restructured deals
    0xFAA20: "ae55f3d068724ec9a0ec7c73e18f546c1895fa21bf9c0c0ae26e6736f4f8abbf",   # camp_ahead
    0x25CC20: "b4f18b6672a0602cc9a693e1b3b6dba1e1504117c12667d83560666f30f5fd88",   # camp_keep: the better of the two stays
    0x28D4A0: "ae55f3d068724ec9a0ec7c73e18f546c1895fa21bf9c0c0ae26e6736f4f8abbf",   # camp_one: one position's camp competition
    0x329C50: "ae55f3d068724ec9a0ec7c73e18f546c1895fa21bf9c0c0ae26e6736f4f8abbf",   # years_hash: the length draw 0..254
    0x31B000: "584bae975e91b245a9408bc69c535c992412054a17f2dfbd0ac046bccd599a43",   # hole_room
    0x36F380: "3c1a3a86a0640a529e9bca2792f886b899de12bf7251ef54261e2f7e0c1bd8c0",   # camp_cut
    0x250B70: "700bd9881c81e5c6a617190012d20015931fb89a07552a265abfd94b1a9ddce6",   # camp_cuttable + camp_fits (G6, M1)
    0x1646E0: "82d666317a88531f6c7bf8b94d162473ed2091efe1ecc2f1386f7c035e2d700f",   # camp_cover
    0x1D12C0: "08c504bdc413e29bf4740d34454c18fa1da12af8b6434f0639846876f7030546",   # camp_one
    0x28C2F0: "14a0da4fcd58c1191ae3d9d6bad14469b2968e942e865dfa8f92051d3e76b4a8",   # b81 #46 kp_sign: make room, sign a K or P
    0x2DCC10: "2652df3f03643ef9692d17b3900a68c430f71c54dc22dfc0f51c229f73f52e25",   # b81 #46 kp_cover: economy_cover
    0x2F7D00: "15663e4f66d6ed8c00ac5ab0bda92977a0168a3fe80a7131ed904a26b7629b30",   # b81 #46 kp_spare + kp_free_agent
    0x256120: "c419dd535afc52556e039486fe8550086d9336f55fbbad17665311120e0e7902",   # b81 #46 review: kp_pick (one release)
    0x97930: "454f51642006a186e2e23abe4086b769a1b97e093280f531f56bc2aa4b9881d2",   # revision 19: economy_short's counts (r19_a)
    0x28DC10: "82fe6e8994f32d3141bc93b0123e8e900d895958e0c10a5efe6ae75c1ebb3d57",   # b81 #46 review: kp_min (past the cap gate)
    0x357960: "20f03f798baf9489d32685f6bc3115606680117bdb9729e6745a760bfa50b228",   # b81 #46 review: kp_deal + kp_keep
}
PINS.update(R10_WINDOW_PINS)
PINS[OFFER_JITTER] = "fa53102234cdfb47e76212cf24faf309c148be7f525d793ad1ee97a9052f9e49"
PINS[RESIGN_STAGE] = "618dd3590e6d39655c05657a34d3e9158ff05eda2240f73b70f81e07de18746f"
PINS[STAGE9_SIM] = "3dfb6639d0bf2de7a301976dbae6099d310291e8b716ebbbaac35b30f97e6681"   # retail call 0xC7CB0
R10_WINDOWS = frozenset(R10_WINDOW_PINS)
REVISION_10_NEW = R10_WINDOWS | frozenset({OFFER_JITTER, RESIGN_STAGE, STAGE9_SIM})
PREVIOUS_REVISION_9 = {             # the sites revision 10 rewrites, as revisions 8 and 9 installed them (sha256)
    0x264AC0: "419c4e81aba466572026513a360f881beea64cc5e80d2644a10d9583dc76c8a6",   # roster_o
    0x2BD440: "9b65660baaaaeaa82a1c1c3163c4f67759ce3251e1465a26540282fff305a0ac",   # value
    0x2BFBE0: "0a4b68da7e3ba0f3eae9cec5e43c983b22f5975d76606be5b965f8b60a21df9d",   # reconcile
    0x3228A0: "f64823e1bc2b7976a307d1fa7103e3b448edcc6ea9c0e3b849bc02330b8881e8",   # contracts
    0x322980: "397efccab209199156ef3a880a298dc8b452625a5db250298a36640beb35239b",   # rookie
    0x323870: "d5aa27422755cdfb03be6b2def6083ad9f063c5a70a9f404df6d050ab7564b69",   # week
    0x396F50: "78088dfad28c4c33e6f5932d97b3a2b6e0d9b214453798731aac6824614996ff",   # roster_a
    0x3B9F60: "d8db30b3c38a8a5b7e93c9533e5fa249be222da60a4133ad0e4fc9cf6d33dc11",   # roster_b
    0x3BA4B0: "67db7d4fcec3ba0a73e3c33cf34d0b2b50058cddcff3526fb87ddd1027149930",   # roster_d
    0x3C0920: "b02dc9268ebbd9dde22520cd2e80a8ad089f52717643c4ddb48f6f235fe0fe23",   # roster_n
    0x3D2890: "747220b79cf18345d7d75d1dec3c3a8a37d8ae4417783a5fea99f4b52e29b181",   # roster_c
    0x3E21D0: "2d46d0c4db3ec3835afc5e911d2e99c1b3970eeccf2852893a2d97a4a919128b",   # roster_l
    0x4FE7A0: "04cfe59789ad7c9171644dfdd638696a6400fc67ec07633830e89ffe75d6c28a",   # cap growth 1.0788
    ROLLOVER_RECONCILE: "93bcf088d60a02096f8e9e588f0e0897189d4d145f3f47edcde91f78312acf5b",   # call economy_reconcile
    0x323BB3: "f8c0693c7061677d6267125e0be1a8f4304d7d675cac935604dfbed77edf511d",   # the offer gate's jump (economy_offer_gate moved with economy_contract)
    ROOM_FOR_SIGNING_WINDOW: "64db62a40e3106e8cff3ce66159dd8a3dfdb039c4dacfd0ea272378a63da34aa",   # roster_v (revision 9)
    0x3DBC10: "fc3a5ea47bb4cc2fef2fa431b9085d0ae71d3b7e1970b3e9998a1c9b6f6947c7",   # roster_m (the veteran cut's release stub now prunes the trade board)
    ROSTER_H_WINDOW: "7a37c3efb19257e41b61060804e5fb11c2d58c41050791fa86de9de73a7f3e66",   # roster_h with revisions 6-9's naked cover (b81 #46: its tail now holds the stage-9 cover)
    0x3E9740: "569b2f5f0a7f1525246dd3aa3c8acb121fe1398affde306eac2bb68bfd370bb6",   # roster_k, the smart cut's pick as revisions 4-9 installed it (b81 #46c: healthy rating, no hurt starter)
    0x3E9A90: "0ccb3d08078a4b6f3959263383d321c3077c0ac1420e0d9b25c1e75d84722ff4",   # roster_s, squad expiry as revisions 8-9 installed it (b81 #46: its club walk now calls the economy's n_teams)
}
REVISION = 19
# b81 #49 (the quarterback floor's F1), revision 12: no CPU signing takes, or
# is stopped by, a man who is not fully healthy (no injured bit, no weeks out, none of +0x24's bits 28-30).
# - The native CPU signing 0x322BB0 (every CPU caller: the weekly fill, upkeep and camp fills, the K/P cover, the
#   prove-it deal, the native fill 0x322F50, the quarterback room's E1/E2 and floor) passes such men by: two of its own
#   calls, 0x322BE4 and 0x322C59, point into the new window r12_picker (0x3E9340..0x3E939C: three small unreferenced
#   retail routines, two adjustor thunks and a getter, each wholly inside the window).
# - The offer gate (CPU offers on free-agency days, the wishes) asks economy_offer_fit first (window contracts).
# - The prove-it deal in economy_week (window week) skips such a man by the same test: it names its man only through the
#   budget (his ask + 1), so the signing would otherwise take another man at his position (76004, 2034, week 17: the
#   Rams re-signed hurt 1255 under revision 11).
# - The wishes' targets (the re-check): the retail wish routine 0x3242C0's scan for the best free agent at each position,
#   best[17], which retail's passes, the draft AI's cave and team building's wishes all take, keeps the best fully
#   healthy man (its call 0x324321 points into the new window r12_best, 0x324730..0x324784, one unreferenced retail
#   function, a 3-vector cross product: economy_best_at), so a hurt man rated
#   best no longer takes a club's wish at his position (the gate refused him, and the club bid on no one there).
# An image with the two windows as revision 11 wrote them and the new windows and calls retail reads as the same image
# with revision 12's, but "legacy" where that reads "applied", so apply() rewrites them in place.
PICKER_WINDOW, PICKER_LIST_SITE, PICKER_OFFER_SITE = 0x3E9340, 0x322BE4, 0x322C59
PINS[PICKER_WINDOW] = "5540b2be42df0157ef5f330777f89d4af3db1abdd01fa61c220bf132e4278b77"     # retail (unreferenced)
PINS[PICKER_LIST_SITE] = hashlib.sha256(bytes.fromhex("e817f9f1ff")).hexdigest()        # call 0x242500
PINS[PICKER_OFFER_SITE] = hashlib.sha256(bytes.fromhex("e842ffffff")).hexdigest()       # call 0x322BA0
BEST_WINDOW, BEST_SITE = 0x324730, 0x324321
PINS[BEST_WINDOW] = "a416917f31c92569edf3815ddf7ca6b45072b946cb4fc26c6350573d715c6b77"       # retail (unreferenced)
PINS[BEST_SITE] = hashlib.sha256(bytes.fromhex("e8fae1f1ff")).hexdigest()         # call 0x242520
REVISION_12_NEW = frozenset({PICKER_WINDOW, PICKER_LIST_SITE, PICKER_OFFER_SITE, BEST_WINDOW, BEST_SITE})
PICKER_PARTS = REVISION_12_NEW                                     # tests install these on fixtures built before them
PREVIOUS_REVISION_11 = {
    0x323870: "0a15880d0c068c969899d601b617cc4c48233815263b6d530f5846dcc8aa594c",   # week (the prove-it deal took hurt men)
    0x3228A0: "5753bccf16eb1fa6a6527153e3ebfa2c0fb76fefaedd8601ac216493d96f619e",   # contracts (the gate asked offer_both)
}
# b81 #45 (sim speed), revision 11: the price's rank (price_of, value window) is counted through economy_rank_any (in window
# r10_15e9d0's spare bytes), which is rank_twice unless the team-building owner's pace page is installed (the day call at
# 0x24849A reads `call 0x1535010`, in every stage); then every price goes to the page, which calls rank_twice back outside
# a free-agency day and inside one counts the same rank from its memo of the day's ratings (tools/team_building/pace.c). Only those two windows change. An image with them as revision 10 wrote them reads as the
# same image with the current windows, but "legacy" where that reads "applied", so apply() rewrites them in place.
PREVIOUS_REVISION_10 = {
    0x2BD440: "b430e4776aa9076929d3d150cb284c550b63138a810d61850e8b41a838d7d6bd",   # value (price_of called rank_twice)
    0x15E9D0: "9af603bf4b0e2ac2d45742bdac997cb97c3d0589ca37e8525dbd44ce612c15be",   # r10_15e9d0 (no economy_rank_any yet)
}
# b81 economy revision 10, part 1: the draft class position mix (window roster_f's
# class_counts) moves from K 9 / P 9 to K 4 / P 4 per 450, the ten slots two each to WR, CB, T, DT and DE (runtime.c).
# Every image built since b779 ag1 (beta 79 / v0.8, beta 80 / v0.9, every beta 81 disc so far) carries the 9/9 window,
# whether the economy or only the draft class owner (nfl2k5_draft_class) installed it. Such an image reads as the same
# image with the new window, but "legacy" where that reads "applied" or "legacy", so apply() rewrites the window in
# place. sha256 of the whole 192-byte window as revisions 4 to 9 installed it:
PREVIOUS_CLASS_WINDOW = "9f5f9e856f8e57d304273a4ecdc8211bf41df14715d3d65cde8a8b49198e65cb"


def with_current_rank_windows(payload: bytes, previous: dict | None = None) -> bytes | None:
    """b81 #45: the image with its two revision-10 rank windows replaced by revision 11's, or None when it does not carry
    both of them as revision 10 wrote them. ``previous`` names other windows the same way (b81 #49: revision 11's week
    window, PREVIOUS_REVISION_11)."""
    image = XbeImage(payload)
    out = bytearray(payload)
    touched = []
    for va, digest in (PREVIOUS_REVISION_10 if previous is None else previous).items():
        window = WINDOWS[va]
        at = image.offset(va, len(window))
        if hashlib.sha256(payload[at:at + len(window)]).hexdigest() != digest:
            return None
        out[at:at + len(window)] = window
        touched.append(at)
    if previous is PREVIOUS_REVISION_11:                   # b81 #49: revision 12's new window and calls, retail there
        for site in sites():
            if site.va in REVISION_12_NEW:
                at = image.offset(site.va, len(site.patched))
                if hashlib.sha256(payload[at:at + len(site.patched)]).hexdigest() != site.digest:
                    return None
                out[at:at + len(site.patched)] = site.patched
                touched.append(at)
    sections = _sections(payload)
    for index in {_section_for_offset(sections, at).index for at in touched}:
        section = next(x for x in sections if x.index == index)
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


# b81 squads (revision 13). tools/franchise_economy/runtime.c:
# - the squad fill tops a club no person manages up to 16 when the arena's reserve block has its reserves on (the capacity
#   layout, nfl2k5_roster_arena.capacity_layout; the arena runtime turns them on when an earlier save loads), else to 12 as
#   revision 12 did over the same first 12 slots of the mix and the same club order; reserves past the 65 physical slots are
#   read and written through the block's overflow rows (sealed after each change), in the fill's storage test, the
#   rollover's expiry and the promotion;
# - the native CPU signing 0x322BB0, once its scans have chosen the man it would sign, comes to economy_promote_first at
#   0x322CD6 (`cmp ebx, -1; je 0x322DE2`, 9 bytes): the club's best fully healthy squad man at the position is promoted
#   instead when he rates within 3 points (0.03 of 0x246D80) of that man (or nobody was found) and the budget covers his league minimum; a
#   young free agent at his position takes his squad place first.
# Code: the six squad windows rewritten, and new unreferenced retail functions (dead_code.py WINDOWS). An image with the
# squad windows as revision 12 left them (roster_s as revisions 10-12, or 8-9, which the revision-10 rules read) and the
# new windows and hook retail reads as the same image with revision 13's, but "legacy" where that reads "applied", so
# apply() upgrades it in place.
PROMOTE_SITE = 0x322CD6
PROMOTE_RETAIL = bytes.fromhex("83fbff0f8403010000")              # cmp ebx, -1; je 0x322DE2
PINS[PROMOTE_SITE] = hashlib.sha256(PROMOTE_RETAIL).hexdigest()
R13_WINDOW_PINS = {                # retail sha256 of each new window (dead_code.py WINDOWS)
    0x3F59D0: "4aab5e9d80784923f89929283070fbd5b38256a7fd306950bdc35eb9f8a20ad2",   # sq_a: the promotion
    0x2B7D90: "77a58dc1ef94603559ff40d980f1edb123687e9843c4a85ac0a5b4b0b7a84f13",   # sq_b: squad storage test, block check
    0x179070: "09d8c4065034ebe646672f8b2573b0226ae31bcf76c705dc80873b95a3e69e52",   # sq_c: overflow-row reader, the seal
    0x3B9840: "4b62c06bb9e5e53f59df0b9ffef79b684cf2870f4bdcef62dbbbc5947b95db3f",   # sq_d: the expiry's release
}
PINS.update(R13_WINDOW_PINS)
REVISION_13_NEW = frozenset(R13_WINDOW_PINS) | frozenset({PROMOTE_SITE})
PREVIOUS_REVISION_12 = {           # sha256 of each window revision 13 rewrites, as revision 12 left it (roster_q, t, u as
    0x1C62E0: "af77b452c9e448c4c99895c4aafaf8d63465607baa75c9d058774c3cdb51c633",   # revisions 8-12; roster_s as 10-12)
    0x3E9A90: "e02e03d6507cd332fd542fb04138c7bb0ac5ee7ee7fcfa4abc6a6c878b97a515",
    0x3E9CD0: "a36b3dc99b1206570396968f352b31371c8fe97ae64e4d2d185a48489fa09263",
    0x3220B0: "e06ca649c607d0af577106c57edebf0c5509b4d281fbb87269ab4ca45fccc63b",
}


def with_current_squad_windows(payload: bytes) -> bytes | str | None:
    """b81 squads: the image with its squad windows as revision 12 (or earlier) left them replaced by revision 13's and the
    new windows and hook installed, when those are all retail; "foreign" for a mix (new sites partly applied, or a squad
    window current while they are retail); None otherwise (the new sites applied, or an image of revision 7 or older or
    retail: the revision-6 rules leave revision 13's sites out). roster_s as revisions 8-9 left it stays (the
    revision-10 rules read it)."""
    image = XbeImage(payload)
    new = [site for site in sites() if site.va in REVISION_13_NEW]
    states = {_site_state(image, site) for site in new}
    if states != {"retail"}:
        return None if states == {"applied"} else "foreign"
    out, touched = bytearray(payload), []
    for va, digest in PREVIOUS_REVISION_12.items():
        window = WINDOWS[va]
        at = image.offset(va, len(window))
        current = hashlib.sha256(payload[at:at + len(window)]).hexdigest()
        if current == digest:
            out[at:at + len(window)] = window
            touched.append(at)
        elif current == hashlib.sha256(window).hexdigest():
            return "foreign"
        elif not (va == 0x3E9A90 and current == PREVIOUS_REVISION_9.get(va)) and current != PINS[va]:
            return None
    if not touched:
        return None          # revision 7 or older, or retail: no squad windows; the rules below leave revision 13's out
    for site in new:
        at = image.offset(site.va, len(site.patched))
        out[at:at + len(site.patched)] = site.patched
        touched.append(at)
    sections = _sections(payload)
    for index in {_section_for_offset(sections, at).index for at in touched}:
        section = next(x for x in sections if x.index == index)
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


# b81 economy2 (revision 14). tools/franchise_economy/runtime.c, revision-14 block:
# - KP1: the native release 0x2BD900 calls the active-list remove 0xC3EB0 at 0x2BD906 and ignored its result, so a refused
#   remove (the roster arena's or practice squad's slot remove refuses a roster without the squad marker, the Pro Bowl
#   rosters, or an unreadable reserve block) still put the man in free agency while his club listed him. The call now goes
#   to economy_remove_guard: a man still listed after the remove is not released (the release returns 0, nothing changed);
#   a man the remove did not find keeps the retail path (the ownership guard's detached injured-reserve or squad man).
# - QB1: no economy pick names a club's last quarterback fit to play (economy_last: the trim, the smart cut's pick, the
#   veteran and cap releases); its K/P rule (the last healthy K or P) moved there from economy_vet_pick unchanged.
# - QB5: in the offseason and preseason the fill gate lets a club with no quarterback fit to play sign one up to the native
#   65 (as a K or P since revision 6); a camp full to 65 with none releases one non-starter first (economy_cover14).
# - EC1: in season the prove-it pass may take a full club the man would start for, once per club every four weeks, which
#   cuts to 52 and signs him (economy_make_room).
# - KN4: each playoff week, after its games, every computer club gets stage 8's upkeep (cover, cap pass, trim, 50-man floor).
# - MN2: a practice-squad signing calls the jersey routine 0x2BD260(p, club, 1) before its append (economy_join).
# - EC4: decline_age (the price's aging and the cap casualties' "past his age") follows the league-aging lane's turning
#   ages (data/nfl2k5_franchise_economy.json revision_10.aging).
# - LA8: the economy's halfback minimum is 3 (fills, the draft need, club_level; the native 2 + depth_step), for the 3.2
#   halfbacks a club the 2026 rosters carry (the cut's keep target stays 3); the simulated carry split is
#   nfl2k5_sim_rb_injuries' (its rotation, 8% since this change).
# An image with revision 13's windows and the new windows and site retail reads as the same image with revision 14's, but
# "legacy" where that reads "applied", so apply() upgrades it in place.
KP1_SITE = 0x2BD906
KP1_RETAIL = bytes.fromhex("e8a565e0ff")                           # call 0xC3EB0 (the active-list remove)
PINS[KP1_SITE] = hashlib.sha256(KP1_RETAIL).hexdigest()
R14_WINDOW_PINS = {                # retail sha256 of each new window (dead_code.py WINDOWS)
    0x3DC980: "60b8b7c4043f041753fa8416382ffdc892568a2e72b4dae68a8d6814f6cdd060",   # r14_a: economy_other (QB1, QB5)
    0x3CA060: "c1ebc7918a1af799da022ddf7454c7a34872bcfd43f7225abf4752ed89911c7d",   # r14_b: economy_make_room (EC1)
    0x08DFE0: "1326d97cafb99b03ee572eb606c2c18337cf08ff08593fdaf07f0a799941d106",   # r14_c: economy_fill_gate14 (QB5)
    0x0DEA70: "6433273572edc295465f354eed54fa7435e6151f14663ea38abf55a7dd5d0d54",   # r14_d: economy_room_full (EC1)
    0x156B30: "6433273572edc295465f354eed54fa7435e6151f14663ea38abf55a7dd5d0d54",   # r14_e: economy_camp_qb (QB5)
    0x28F2A0: "9c3a6ee230a319baa5eb39de57752eb58a347e33da201a0eb0a72e864a775c4a",   # r14_f: economy_room_take (EC1)
}
PINS.update(R14_WINDOW_PINS)
REVISION_14_NEW = frozenset(R14_WINDOW_PINS) | frozenset({KP1_SITE})
PREVIOUS_REVISION_13 = {           # sha256 of each window revision 14 rewrites, as revisions 13 (and earlier) left it
    0x2bd440: "1d74e55ba390453c7de2fedccb92afc44adf52288a2d1ac2438d24cfb82004d1",   # value (compiler constants 2.0f and 0.01f swap places)
    0x31e580: "a110de4745e10966db49199ffe2b46a386b1d16fbb74e817bd2882eb1cc863ad",   # money (economy_fill_gate is a jmp to r14_c; economy_room_level after it)
    0x2bfbe0: "1ef46fefa7f912baf4610c4473a8cc7198408bbbdcf584925145f37682b45b57",   # reconcile (the trim asks economy_last)
    0x323870: "da90b3ba9d33fe37a7808a9e2e8be415374a3e776c47b40355a297efb130faf5",   # week (upkeep is a fastcall function of its own)
    0x396f50: "a62fe1c564b6d5a443cf067cdc0ff00c44192a44d5499483ede958c48c9b0be7",   # roster_a (upkeep: economy_cover14; a function of its own for stage 9)
    0x3d2890: "e4005016e999c30fff1ad732bce3af5771ef64bb1206fe0defaf484246757e4b",   # roster_c (economy_remove_guard after economy_need)
    0x3ba4b0: "4a0878042f6c29fd8d5157835f04a1230c538c67f02cf344bd8dd2112b686624",   # roster_d (upkeep's fastcall from economy_clubs)
    0x3975f0: "e26eaba7cf3299492980d7429e9b6888f638f7bb6057abf6bdd8a49a1b95a38d",   # roster_e (economy_join after the renewal gate)
    0x3a5f20: "f6047bdea660ee68ff1c17fdc5f282bf6646b83aeb4200732b75b087b0f63567",   # roster_h (economy_cover_all calls upkeep)
    0x3e9740: "bfd13902c41adef11adc8789a465fb1be2a62512ad83b3d7e036aa1953dc33d1",   # roster_k (cut_pick asks economy_cut_skip)
    0x3c0920: "e8e4988b22db4a5358fd12ce095acd28c1655041a8cedf3e52b59f52d21dbaf1",   # roster_n (economy_vet_pick asks economy_last; economy_gate_any after it; depth_step: HB minimum 3)
    0x343040: "71ef14740144bf797b80bbf7c018257629164a9a7d66c2f063881feb5fe73fe7",   # roster_r (squad_sign joins through economy_join)
    0x8e150: "b5bed29dc553cbe440fa7c2be297c100100bc4562cae050441c9f46e264d0b8a",   # r10_8e150 (decline_age: the turning ages)
    0x65940: "bc1c594b6dcc88b9c7b672f22206fea1f16655c6ce32e436a6f5a39cc3acc5e3",   # r10_65940 (economy_prove_club: economy_room_take when no club below 53 can sign)
    0xfaa20: "c3148b01cf894be20fe8e799d79eeebc95a9734484a65bae076cd07c19c5fe48",   # r10_faa20 (camp_ahead reads 0.01f at its new place)
    0x25cc20: "9a84a6216ec6d194ffd5a7405326c7290da3c1c8e1359524de8366a48c17e99e",   # r10_25cc20 (economy_cover14 after camp_keep)
    0x31b000: "0ad191c9e008703cf29aff17a45986055faa90e7bcaab46f5c50502ce14b5e6d",   # r10_31b000 (economy_cut_skip after hole_room)
    0x324730: "44315873b26f9bc9ce9ded643847b426ac2dce5dc83fbc466bc707b0c3b7a731",   # r12_best (economy_last after economy_best_at)
}

def with_current_r14_windows(payload: bytes) -> bytes | str | None:
    """b81 economy2: the image with each window revision 14 rewrites, as revision 13 left it, replaced by revision 14's and
    the new windows and site installed, when those are all retail; "foreign" for a mix of the new sites; None when the new
    sites are applied, or when no window carries revision 13's bytes (retail, or none of them installed). A window with
    an older revision's bytes (or already current: an older step's upgrade wrote it) stays as it is: the older rules read
    it by their own previous tables, exactly as they did before revision 14 (most of these windows are older than revision
    13 and unchanged since, so a v0.8, v0.9 or beta 81 image carries them with revision 13's bytes)."""
    image = XbeImage(payload)
    new = [site for site in sites() if site.va in REVISION_14_NEW]
    states = {_site_state(image, site) for site in new}
    if states != {"retail"}:
        return None if states == {"applied"} else "foreign"
    out, touched = bytearray(payload), []
    patched = {site.va: site.patched for site in sites()}
    for va, digest in PREVIOUS_REVISION_13.items():
        window = WINDOWS[va] if va in WINDOWS else patched[va]
        at = image.offset(va, len(window))
        current = hashlib.sha256(payload[at:at + len(window)]).hexdigest()
        if current == digest:
            out[at:at + len(window)] = window
            touched.append(at)
    if not touched:
        return None
    for site in new:
        at = image.offset(site.va, len(site.patched))
        out[at:at + len(site.patched)] = site.patched
        touched.append(at)
    sections = _sections(payload)
    for index in {_section_for_offset(sections, at).index for at in touched}:
        section = next(x for x in sections if x.index == index)
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


# b81 integration round 3 (revision 15; stream-roster-logic, merged 82a9173a5): depth_step[0][8] 0 -> -1 in tools/franchise_economy/runtime.c
# (the fullback's keep step: the retail minimum is 1 and cut_min is 0, so a computer club with no fullback signs none; with the
# +1 the fill loop took two a club, twelve FB-less clubs and an empty market). That is one byte of the roster_n window (0x3C0920,
# offset 440), and the lane changed it without a revision bump, so the beta 81 PREVIEW (9ae8a19c9, revision 14 with the old byte)
# read "foreign" and its in-place upgrade failed with "CPU team building needs the franchise economy". Revision 15 names that
# window. No site is new: an image with roster_n as revision 14 wrote it (every revision-14 image built before the change: the
# PREVIEW) reads as the same image with revision 15's window, "legacy" where that reads "applied", so apply() upgrades it in
# place (one window, 1 changed byte). Older images (v0.8, v0.9 and the revision-13 ones) are untouched by this rule: they read
# through the revision-14 rule, which already writes the current window.
# A change to ANY window or site byte needs a new revision and a previous table; tests/mod_editor/test_b81_economy_revision_pins.py
# fails when the current code template differs from the one pinned at the last revision.
PREVIOUS_REVISION_14 = {           # sha256 of each window revision 15 rewrites, as revision 14 left it
    0x3C0920: "eefdd6f55789c93219f59059e32f7111a7a57b92e3937aa88694d3c67ffde4d2",   # roster_n (depth_step: fullback step +1)
}


def with_current_r15_windows(payload: bytes) -> bytes | None:
    """b81 integration round 3: the image with each window revision 15 rewrites, as revision 14 left it, replaced by
    revision 15's, or None when no window carries revision 14's bytes (an older revision, retail, or already current).
    There is no new site, so there is nothing to mix: the window either matches revision 14's digest or it does not."""
    image = XbeImage(payload)
    out, touched = bytearray(payload), []
    for va, digest in PREVIOUS_REVISION_14.items():
        window = WINDOWS[va]
        at = image.offset(va, len(window))
        if hashlib.sha256(payload[at:at + len(window)]).hexdigest() == digest:
            out[at:at + len(window)] = window
            touched.append(at)
    if not touched:
        return None
    sections = _sections(payload)
    for index in {_section_for_offset(sections, at).index for at in touched}:
        section = next(x for x in sections if x.index == index)
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


# b81 integration round 3 (revision 16; witness row G, 12/10): revision 15's fullback step also stopped a club whose only
# fullback went on injured reserve from signing one (the Dolphins put FB Omar Larson on IR and the Front Office signed a
# guard, leaving the FB row empty; the PREVIEW, revision 14, signed FB Keith Smith). The fill's need is economy_need16 now
# (economy_need, then FB -1 when the club has no active fullback and one on injured reserve; a club with no fullback at all
# still signs none). Two windows change: roster_a (fill's call, 4 bytes) and sq_c (economy_need16 in its spare bytes). No
# site is new. An image with both windows as revision 15 (and 14: neither changed between them) wrote them reads as the same
# image with revision 16's, "legacy" where that reads "applied", so apply() upgrades it in place; a revision-14 image (the
# PREVIEW) then also takes revision 15's roster_n through the rule below. Older images read through the revision-14 and
# squad rules, which already write the current windows.
PREVIOUS_REVISION_15 = {           # sha256 of each window revision 16 rewrites, as revisions 14 and 15 left it
    0x396F50: "fa50fc96539054c099242a83b3ae6a70de3e2159ee61af35159909e87d4c96cb",   # roster_a (fill calls economy_need)
    0x179070: "31251ce615623ca0eb3a8071f57a6a9ac84f27deb02d540780bae0af3967b9b5",   # sq_c (no economy_need16)
}


def with_current_r16_windows(payload: bytes) -> bytes | None:
    """b81 integration round 3: the image with each window revision 16 rewrites, as revision 15 left it, replaced by
    revision 16's, or None when no window carries revision 15's bytes (an older revision, retail, or already current)."""
    image = XbeImage(payload)
    out, touched = bytearray(payload), []
    for va, digest in PREVIOUS_REVISION_15.items():
        window = WINDOWS[va]
        at = image.offset(va, len(window))
        if hashlib.sha256(payload[at:at + len(window)]).hexdigest() == digest:
            out[at:at + len(window)] = window
            touched.append(at)
    if not touched:
        return None
    sections = _sections(payload)
    for index in {_section_for_offset(sections, at).index for at in touched}:
        section = next(x for x in sections if x.index == index)
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


# b81 integration round 3, revision 17 (the r16 probe, 12/10): revision 16's fullback need was met only below the
# in-season limit (the weekly fill runs for a club under 53 and the native signing refuses at 53), so a club at 53 with its
# only fullback on injured reserve never signed one: CLE and KC on the release roster's opening day, and mid-season a club
# whose earlier position took the last open spot in the same pass (SF). After the weekly fill, economy_fb17 (a new window,
# r17_a: an unreferenced retail function, dead_code.py WINDOWS) gives each computer club at the limit with that need one
# smart cut and one fullback signing, only when a fully healthy fullback the signing could take is on the market; upkeep
# (roster_a), which economy_week runs for each computer club after the fill, calls it first. roster_a changes. An image
# with the new window retail and roster_a as revision 16 wrote it reads as the same image with revision 17's, "legacy" where
# that reads "applied", so apply() upgrades it in place; with roster_a as revisions 14 and 15 wrote it, the new window is
# written and the revision-16 rule (which writes the current roster_a and sq_c) and the revision-15 rule (roster_n) do the
# rest. An image whose roster_a is already revision 17's with the new window retail is foreign.
R17_WINDOW = 0x386940
R17_WINDOW_PINS = {R17_WINDOW: "a51549fc9091505c140a6e15071ab058bce8780d91e83f26504dc194a5911218"}        # retail sha256 of the new window (dead_code.py WINDOWS)
PINS.update(R17_WINDOW_PINS)
REVISION_17_NEW = frozenset(R17_WINDOW_PINS)
PREVIOUS_REVISION_16 = {           # sha256 of each window revision 17 rewrites, as revision 16 left it
    0x396F50: "6af815bb69ad187a8a5cd5790b758de1fd182bd88193efb69f0b8e442aebf5d5",   # roster_a (upkeep does not call economy_fb17)
}


def with_current_r17_windows(payload: bytes) -> bytes | str | None:
    """b81 revision 17: None when the new window is not retail (it is current, or foreign: the other rules read it);
    "foreign" when it is retail but roster_a already calls it; else the image with the new window written and, when
    roster_a carries revision 16's bytes, that window replaced by revision 17's."""
    image = XbeImage(payload)
    new = [site for site in sites() if site.va in REVISION_17_NEW]
    states = {_site_state(image, site) for site in new}
    if states != {"retail"}:
        return None if states == {"applied"} else "foreign"
    out, touched = bytearray(payload), []
    for va, digest in PREVIOUS_REVISION_16.items():
        window = WINDOWS[va]
        at = image.offset(va, len(window))
        current = payload[at:at + len(window)]
        if current == window:
            return "foreign"
        if hashlib.sha256(current).hexdigest() == digest:
            out[at:at + len(window)] = window
            touched.append(at)
    for site in new:
        at = image.offset(site.va, len(site.patched))
        out[at:at + len(site.patched)] = site.patched
        touched.append(at)
    sections = _sections(payload)
    for index in {_section_for_offset(sections, at).index for at in touched}:
        section = next(x for x in sections if x.index == index)
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


# Revision 18: the automatic cut to 53 looked at rating and position only, so a first round pick could be released in his
# first August (the original game's cut does the same). cut_pick (roster_k) now asks economy_cut_rating, which lets a first
# year man on a first round deal go only when nobody else at a position above its number may; its three pieces stand in the
# spare bytes of the windows "years", r10_329c50 and kp_deal, whose own code keeps its bytes. The same revision carries three
# stops of the league review: the signing search ends at any salary cap, and neither the forced cut nor the camp's cut for a
# kicker or punter releases a man when there is nobody to sign; and economy_cap's later years, shown on Cap Management, are
# those the game's own turn of the year makes. No new window. An image with the windows below as revision 17 wrote them reads
# as the same image with revision 18's, "legacy" where that reads "applied", so apply() upgrades it in place; one with some of
# them written and others not is foreign.
PREVIOUS_REVISION_17 = {           # sha256 of each window revision 18 rewrites, as revision 17 left it
    0x3E9740: "f495ec2d1da5c89ab3638004d5e0ece8bd54e08820844c8268f4e5dbe5b5fbe2",   # roster_k (cut_pick calls 0x246D80)
    0x322690: "ea4358bed4beaad163c40371673dec22decc2549f4f1fc25eb4f980de0a17137",   # years (no economy_cut_rating after it)
    0x329C50: "4477dacb21f87bbf6720f4589d0e0c6a456e5df3045faadf3288080614c84d3c",   # r10_329c50
    0x357960: "7a0ff96c3247d04ebafe10706e99829d1a96662ee64c3c2ef14138b9cff229c8",   # kp_deal
    # the league review's three stops, in the same revision
    0x396F50: "550c9f804bf12a77d365434a3a940ae9a28cb3a2dbd104b9c8e6735a856c2182",   # roster_a (the doubling search ends; the forced cut asks for a market)
    0x323870: "1a2e86e2832eca3c47a6de48728fa8eaf2ff3764fa0fac1d8bbe91d27a76a295",   # week, and the next two: one call each to roster_a's upkeep, a byte further on
    0x3BA4B0: "e43d06b4f8c437223bc11e9b3931830fb7b6737e78e30cdec14828c3bdfd8a08",
    0x3A5F20: "621da1ace0b48eb225adf8db7641e5d1f71b66131e33939c725ffccf94a02f70",   # roster_h
    0x0F3300: "fa0dc20a8fb8c7c07e6674bafcbf4bfeae2bbaea7391d1067c85ad21c0088ec3",   # r10_f3300 (no forced cut in an empty market)
    0x2EC530: "739b99d4fcad96bd72d73909eb32eb91c3014d01a5a7b51ce6cae50229f1cb71",   # r10_2ec530 (no camp cut without a kicker or punter to sign)
    0x1646E0: "fa744cc693894b780fa4692f8f5954853e157e118f3c8178eabc06b966530290",   # r10_1646e0 (camp_cover asks it)
    0x2BD440: "463d7c7cc01c2db1d731c6be34264c733e2276f2bcec160b77a22e8670fc82af",   # value (economy_cap: a later year's cap grows before the released players' amount comes off)
}


def with_current_r18_windows(payload: bytes, previous: dict | None = None) -> bytes | str | None:
    """Revision 18: the image with each window it rewrites, as revision 17 left it, replaced by revision 18's; None when no
    window carries revision 17's bytes (retail, older, or current); "foreign" when some do and others are current. ``previous``:
    another revision's table instead (revision 19's)."""
    image = XbeImage(payload)
    out, touched, current = bytearray(payload), [], 0
    for va, digest in (previous or PREVIOUS_REVISION_17).items():
        window = WINDOWS[va]
        at = image.offset(va, len(window))
        now = payload[at:at + len(window)]
        current += now == window
        if hashlib.sha256(now).hexdigest() == digest:
            out[at:at + len(window)] = window
            touched.append(at)
    if not touched:
        return None
    if current:
        return "foreign"
    sections = _sections(payload)
    for index in {_section_for_offset(sections, at).index for at in touched}:
        section = next(x for x in sections if x.index == index)
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


# Revision 19 (12/28: a receiver led his club in carries in a simulated playoff game): revision 17's window signed for one case only, a full
# club whose only fullback is on injured reserve. economy_short, in the same window and called from the same place, asks at
# every position but quarterback, kicker and punter (they have their own rules) whether a computer club has enough men FIT to
# play, and calls up its own practice squad's man or signs one, at most two a pass; a club at 53 first releases a surplus backup
# (kp_pick, with short_keep's extra tests). Its counts live in one more run of unreferenced retail functions (r19_a, 0x97930).
# From the preseason's last pass through the playoffs; never a club a person runs. No state.
R19_WINDOW, KP_PICK = 0x97930, 0x256120
PREVIOUS_REVISION_18 = {           # sha256 of each window revision 19 writes, as revision 18 left it
    0x386940: "01b7431325aacb77045ce81cb69688be1cd8565cd30bb0c66288bae4f2844741",   # r17_a (economy_fb17)
    KP_PICK: "3eae5e9673ea0778875525826225476f225270c1e34ea46454ccfee5109f7ca8",
    R19_WINDOW: R10_WINDOW_PINS[R19_WINDOW],   # retail
}


def with_current_r19_windows(payload: bytes) -> bytes | str | None:
    """Revision 19: the same for the windows it writes, as revision 18 left them. None when kp_pick is not as revisions 10 to
    18 wrote it: retail, or an economy before revision 10, which gets the new window with revision 10's (R10_WINDOWS)."""
    image = XbeImage(payload)
    size = len(WINDOWS[KP_PICK])
    if hashlib.sha256(image.read(KP_PICK, size)).hexdigest() != PREVIOUS_REVISION_18[KP_PICK]:
        return None
    return with_current_r18_windows(payload, PREVIOUS_REVISION_18)


def with_current_class_window(payload: bytes) -> bytes | None:
    """The image with its 9/9 class window replaced by the current one, or None when it does not carry that window."""
    image = XbeImage(payload)
    window = WINDOWS[CLASS_WINDOW]
    at = image.offset(CLASS_WINDOW, len(window))
    if hashlib.sha256(payload[at:at + len(window)]).hexdigest() != PREVIOUS_CLASS_WINDOW:
        return None
    out = bytearray(payload)
    out[at:at + len(window)] = window
    section = _section_for_offset(_sections(payload), at)          # the window's section digest follows its bytes
    out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


class EconomyError(ValueError):
    """PROVED OFFLINE: mismatched or mixed economy bytes are refused atomically."""


@dataclass(frozen=True)
class Site:
    va: int
    patched: bytes
    digest: str


def sites(revision: int = REVISION) -> tuple[Site, ...]:
    if revision not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19):
        raise EconomyError("unknown economy revision")
    windows = {va: code for va, code in WINDOWS.items()
               if (revision >= 3 or va not in REVISION_3_SITES) and (revision >= 4 or va not in REVISION_4_SITES)
               and (revision >= 7 or va not in REVISION_7_NEW) and (revision >= 8 or va not in REVISION_8_NEW)
               and (revision >= 9 or va not in REVISION_9_NEW) and (revision >= 10 or va not in R10_WINDOWS)
               and (revision >= 12 or va not in REVISION_12_NEW) and (revision >= 13 or va not in REVISION_13_NEW)
               and (revision >= 14 or va not in REVISION_14_NEW) and (revision >= 17 or va not in REVISION_17_NEW)}
    replacements = {**windows, ROOKIE_TABLE_VA: ROOKIE_TABLE,
                    0x13EF17: bytes.fromhex("c70578c2e300") + struct.pack("<I", GAME_CAP),
                    0x4FE7A0: struct.pack("<f", CAP_GROWTH if revision >= 10 else PREVIOUS_CAP_GROWTH),
                    # Apply surplus to both sides of a trade, keeping legality checks.
                    0x2BACCA: bytes.fromhex("6a01")}
    reconcile = SYMBOLS["economy_rollover_reconcile" if revision >= 10 else "economy_reconcile"]
    replacements[ROLLOVER_RECONCILE] = b"\xe8" + struct.pack("<i", reconcile - ROLLOVER_RECONCILE - 5)
    for address, symbol in ((0x322BB0, "economy_fill_gate"), (0x323BB3, "economy_offer_gate")):
        replacements[address] = b"\xe9" + struct.pack("<i", SYMBOLS[symbol] - address - 5) + b"\x90"
    replacements[0x322EB0] = b"\xe9" + struct.pack("<i", SYMBOLS["economy_renew_gate"] - 0x322EB0 - 5) + b"\x90\x90"
    for address, symbol in ((0x13ED30, "economy_penalty"), (0x13ECA0, "economy_cap")):
        replacements[address] = b"\xe9" + struct.pack("<i", SYMBOLS[symbol] - address - 5)
    if revision >= 2:
        replacements[VETERAN_CUT_SURPLUS] = VETERAN_CUT_PATCHED
        replacements[ROLLOVER_DECREMENT] = ROLLOVER_DECREMENT_PATCHED
    if revision >= 3:
        replacements[AFTER_STAGE] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_after"] - AFTER_STAGE - 5)
        replacements[STAGE6_CASE] = struct.pack("<I", SYMBOLS["economy_stage6"])
        replacements[USER_FLOOR] = bytes.fromhex("80b91c010000") + bytes((FLOOR_PLAYERS,))
        replacements[USER_FLOOR_TEXT] = str(FLOOR_PLAYERS).encode("utf-16-le")
        replacements[OFFER_DAYS_SEED] = bytes.fromhex("5fc6460900") + b"\x90" * 8   # pop edi; mov byte [esi+9], 0
        replacements[USER_TRADE_FLOOR] = bytes.fromhex("83fd") + bytes((FLOOR_PLAYERS,))
        replacements[USER_TRADE_TEXT] = str(FLOOR_PLAYERS).encode("utf-16-le")
        replacements[EXPIRING_RELEASE] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_expire"] - EXPIRING_RELEASE - 5)
        replacements[FA_RETIREMENT] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_fa_retire"] - FA_RETIREMENT - 5)
    if revision >= 4:
        for address in (CLASS_ALLOCATOR_TEST, CLASS_FREE_COUNT):
            replacements[address] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_class_free"] - address - 5)
        replacements[CLASS_POSITION] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_class_slot"] - CLASS_POSITION - 5) + b"\x90"
        replacements[PRESEASON_GATE] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_preseason_gate"] - PRESEASON_GATE - 5)
        replacements[CLASS_COUNT] = b"\xb9" + struct.pack("<I", CLASS_SIZE)
        replacements[CLASS_TARGET_CMP] = b"\x3d" + struct.pack("<I", CLASS_SIZE)
        replacements[CLASS_TARGET_NEED] = b"\xb9" + struct.pack("<I", CLASS_SIZE)
        replacements[CLASS_TOPUP] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_class_topup"] - CLASS_TOPUP - 5)
        replacements[TXN_YEARS] = (b"\xe8" + struct.pack("<i", SYMBOLS["economy_txn_years"] - TXN_YEARS - 5)
                                   + b"\x90" * (len(TXN_YEARS_RETAIL) - 5))  # b779 vs1
        replacements[SMART_CUT] = b"\xe9" + struct.pack("<i", SYMBOLS["economy_smart_cut"] - SMART_CUT - 5)
    if revision >= 6:
        replacements[VETERAN_CUT_RELEASE] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_vet_release"] - VETERAN_CUT_RELEASE - 5)
    if revision >= 7:
        replacements[DRAFT_NEED_MINIMUM] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_draft_min"] - DRAFT_NEED_MINIMUM - 5)
    if revision >= 10:
        replacements[OFFER_JITTER] = OFFER_JITTER_PATCHED
        replacements[RESIGN_STAGE] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_resign_stage"] - RESIGN_STAGE - 5)
        replacements[STAGE9_SIM] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_stage9"] - STAGE9_SIM - 5)   # b81 #46
    if revision >= 12:                                     # b81 #49: the native signing's two scan calls, the wish scan's
        for address, symbol in ((PICKER_LIST_SITE, "economy_picker_list"), (PICKER_OFFER_SITE, "economy_picker_offer"),
                                (BEST_SITE, "economy_best_at")):
            replacements[address] = b"\xe8" + struct.pack("<i", SYMBOLS[symbol] - address - 5)
    if revision >= 13:                                     # b81 squads: the signing's decision, promotion first
        replacements[PROMOTE_SITE] = (b"\xe9" + struct.pack("<i", SYMBOLS["economy_promote_first"] - PROMOTE_SITE - 5)
                                      + b"\x90" * (len(PROMOTE_RETAIL) - 5))
    if revision >= 14:                                     # b81 economy2 (KP1): the release's remove call
        replacements[KP1_SITE] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_remove_guard"] - KP1_SITE - 5)
    if revision >= 8:
        replacements[SQUAD_GATE] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_squad_gate"] - SQUAD_GATE - 5)
        replacements[SQUAD_EXPIRE] = b"\xe8" + struct.pack("<i", SYMBOLS["economy_squad_expire"] - SQUAD_EXPIRE - 5)
    return tuple(Site(a, b, PINS[a]) for a, b in sorted(replacements.items()))


def _site_state(image: XbeImage, site: Site) -> str:
    current = image.read(site.va, len(site.patched))
    return ("applied" if current == site.patched else
            "retail" if hashlib.sha256(current).hexdigest() == site.digest else "foreign")


def _standalone_status(payload: bytes) -> str:
    """retail | applied | legacy | foreign (the rule chain below), with revision 17's window checked on the input itself
    (The r17 review, defect 1): foreign bytes there are foreign; and an image that already carries economy_fb17 must
    read "applied" as it stands, so a corrupted revision-17 image, a retail image with the window written, or an older
    image (revision 16 or before) with the window written all read foreign. The chain's own upgrade steps write the window
    and recurse into _standalone_chain, which this check does not touch. b81 triage T: an executable with the rank memo
    reads as it does without it (a partial memo is foreign)."""
    if rank_memo_status(payload) == "foreign":
        return "foreign"
    payload = _without_rank_memo(without_career_pick(payload))
    try:                                                    # revision 19: the clubs short of men
        swapped = with_current_r19_windows(payload)
    except (ValueError, struct.error, IndexError, KeyError):
        return "foreign"
    if swapped == "foreign":
        return "foreign"
    if swapped is not None:
        state = _standalone_status(swapped)
        return "legacy" if state == "applied" else state
    try:                                                    # revision 18: the cut's rating (roster_k and three tails)
        swapped = with_current_r18_windows(payload)
    except (ValueError, struct.error, IndexError, KeyError):
        return "foreign"
    if swapped == "foreign":
        return "foreign"
    if swapped is not None:
        state = _standalone_status(swapped)
        return "legacy" if state == "applied" else state
    try:
        image = XbeImage(payload)
        window = {_site_state(image, site) for site in sites() if site.va in REVISION_17_NEW}
    except (ValueError, struct.error, IndexError, KeyError):
        return "foreign"
    if window not in ({"retail"}, {"applied"}):
        return "foreign"
    state = _standalone_chain(payload)
    if window == {"applied"} and state != "applied":
        return "foreign"
    return state


def _standalone_chain(payload: bytes) -> str:
    """retail | applied | legacy | foreign. b81 revision 10: an image with every revision-10 site applied (the new sites,
    and the rewritten ones as revision 10 writes them) reads as the revision-9 rules read the rest of it; an image with the
    new sites retail and the rewritten ones as revision 8 or 9 left them reads "legacy" where those rules read "applied"
    or "legacy" (it upgrades in place); a mix is foreign. b81 revision 10 part 1: an image with the 9/9 class window reads
    as it would with the current window, "legacy" where that reads "applied" (a draft-class-only image reads "retail")."""
    try:                                                    # b81 integration round 3: revision 17's week and new window
        swapped = with_current_r17_windows(payload)
    except (ValueError, struct.error, IndexError, KeyError):
        return "foreign"
    if swapped == "foreign":
        return "foreign"
    if swapped is not None:
        state = _standalone_chain(swapped)
        return "legacy" if state == "applied" else state
    try:                                                    # b81 integration round 3: revision 15's roster_a and sq_c
        swapped = with_current_r16_windows(payload)
    except (ValueError, struct.error, IndexError, KeyError):
        return "foreign"
    if swapped is not None:
        state = _standalone_chain(swapped)
        return "legacy" if state == "applied" else state
    try:                                                    # b81 integration round 3: revision 14's roster_n
        swapped = with_current_r15_windows(payload)
    except (ValueError, struct.error, IndexError, KeyError):
        return "foreign"
    if swapped is not None:
        state = _standalone_chain(swapped)
        return "legacy" if state == "applied" else state
    try:                                                    # b81 economy2: revision 13's windows
        swapped = with_current_r14_windows(payload)
    except (ValueError, struct.error, IndexError, KeyError):
        return "foreign"
    if swapped == "foreign":
        return "foreign"
    if swapped is not None:
        state = _standalone_chain(swapped)
        return "legacy" if state == "applied" else state
    try:                                                    # b81 squads: revision 12's squad windows
        swapped = with_current_squad_windows(payload)
    except (ValueError, struct.error, IndexError, KeyError):
        return "foreign"
    if swapped == "foreign":
        return "foreign"
    if swapped is not None:
        state = _standalone_chain(swapped)
        return "legacy" if state == "applied" else state
    try:
        swapped = with_current_class_window(payload)
    except (ValueError, struct.error, IndexError):
        return "foreign"
    if swapped is not None:
        state = _standalone_chain(swapped)
        return "legacy" if state == "applied" else state
    try:                                                    # b81 #45: revision 10's rank windows
        swapped = with_current_rank_windows(payload)
    except (ValueError, struct.error, IndexError):
        return "foreign"
    if swapped is not None:
        state = _standalone_chain(swapped)
        return "legacy" if state == "applied" else state
    try:                                                    # b81 #49: revision 11's week and contracts windows
        swapped = with_current_rank_windows(payload, PREVIOUS_REVISION_11)
    except (ValueError, struct.error, IndexError):
        return "foreign"
    if swapped is not None:
        state = _standalone_chain(swapped)
        return "legacy" if state == "applied" else state
    try:                                                    # b81 #49: an image before revision 10 or 11 (8, 9, 10)
        image = XbeImage(payload)
        parts = [site for site in sites() if site.va in REVISION_12_NEW]
        if all(_site_state(image, site) == "retail" for site in parts):
            # Revision 12's new window and calls are retail there: read the rest as the earlier rules do (with them in
            # place, as an upgrade leaves them); "legacy" where that reads applied or legacy, else the rules below.
            out, sections, touched = bytearray(payload), _sections(payload), set()
            for site in parts:
                at = image.offset(site.va, len(site.patched))
                out[at:at + len(site.patched)] = site.patched
                touched.add(_section_for_offset(sections, at).index)
            for section in sections:
                if section.index in touched:
                    out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
            if _standalone_chain(bytes(out)) in ("applied", "legacy"):
                return "legacy"
    except (ValueError, struct.error, IndexError):
        return "foreign"
    try:
        image = XbeImage(payload)
        new = {_site_state(image, site) for site in sites() if site.va in REVISION_10_NEW}
        rewritten = {}
        for site in sites():
            if site.va in PREVIOUS_REVISION_9:
                state = _site_state(image, site)
                if state != "applied" and hashlib.sha256(image.read(site.va, len(site.patched))).hexdigest() == \
                        PREVIOUS_REVISION_9[site.va]:
                    state = "revision9"
                rewritten[site.va] = state
        if new == {"applied"} and set(rewritten.values()) == {"applied"}:
            return _status_before_10(payload, frozenset(rewritten))
        if new == {"retail"} and "applied" not in rewritten.values():
            state = _status_before_10(payload, frozenset(va for va, st in rewritten.items() if st == "revision9"))
            return "legacy" if state in ("applied", "legacy") else state
        return "foreign"
    except (ValueError, struct.error, IndexError):
        return "foreign"


def _status_before_10(payload: bytes, assume: frozenset) -> str:
    """The revision-9 rules (b81 team building): an image with its new window applied reads as the revision-8 rules read the
    rest of it; with that window retail it reads "legacy" where those rules read "applied" or "legacy" (a revision-8 or
    older economy); a mix is foreign. Revision 10's new sites are left out; the sites in `assume` (revision 10's
    rewritten sites, applied or as revision 8 or 9 left them) count as applied."""
    try:
        image = XbeImage(payload)
        nine = {"applied" if site.va in assume else _site_state(image, site)
                for site in sites() if site.va in REVISION_9_NEW}
        rest = _status_before_9(payload, assume)
        if nine == {"applied"}:
            return rest if rest == "applied" else "foreign"
        if nine == {"retail"}:
            return "legacy" if rest in ("applied", "legacy") else rest
        return "foreign"
    except (ValueError, struct.error, IndexError):
        return "foreign"


def _status_before_9(payload: bytes, assume: frozenset = frozenset()) -> str:
    """The revision-8 rules (revision 9's and 10's new sites left out; `assume` as above). b81 (revision 8): an image with
    every revision-8 site applied reads as the revision-7 rules read the rest of it; an image with none of them (the four
    squad windows and the gate call retail) reads "legacy" where those rules read "applied" or "legacy" (it upgrades in
    place); a mix of the two is foreign."""
    try:
        image = XbeImage(payload)
        # b81 #46: a revision-8 window revision 10 rewrites (roster_s, squad expiry's club walk) counts as applied when its
        # bytes are revision 8's or 9's (`assume`), as the revision-9 and revision-7 rules already read theirs.
        eight = {"applied" if site.va in assume else _site_state(image, site) for site in sites() if site.va in REVISION_8_NEW}
        rest = _status_before_8(payload, assume)
        if eight == {"applied"}:
            return rest if rest == "applied" else "foreign"
        if eight == {"retail"}:
            return "legacy" if rest in ("applied", "legacy") else rest
        return "foreign"
    except (ValueError, struct.error, IndexError):
        return "foreign"


def _status_before_8(payload: bytes, assume: frozenset = frozenset()) -> str:
    """The revision-7 rules (revision 8's new sites left out). b780 econ3 (revision 7): an image with every revision-7 site applied reads
    as the rules below read the rest of it; an image with none of them (the new windows and the draft-need call
    retail, the rewritten windows as revision 6 or an older revision left them) reads "legacy" where those rules read
    "applied" or "legacy" (it upgrades in place); a mix of the two is foreign."""
    try:
        image = XbeImage(payload)
        seven = {}
        for site in sites():
            if site.va in REVISION_7_SITES and site.va not in REVISION_8_NEW | REVISION_9_NEW:
                state = "applied" if site.va in assume else _site_state(image, site)
                if state == "foreign" and site.va in PREVIOUS_REVISION_6 and hashlib.sha256(
                        image.read(site.va, len(site.patched))).hexdigest() == PREVIOUS_REVISION_6[site.va]:
                    state = "revision6"
                seven[site.va] = state
        new = {seven[va] for va in REVISION_7_NEW}
        rewritten = {seven[va] for va in PREVIOUS_REVISION_6}
        if new == {"applied"} and rewritten == {"applied"}:
            return _status_before_7(image, assume)
        if new == {"retail"} and "applied" not in rewritten:
            state = _status_before_7(image, assume | frozenset(va for va, st in seven.items() if st == "revision6"))
            return "legacy" if state in ("applied", "legacy") else state
        return "foreign"
    except (ValueError, struct.error, IndexError):
        return "foreign"


def _status_before_7(image: XbeImage, revision_6: frozenset) -> str:
    """The revision-6 rules: retail | applied | legacy (revision 1 or 2: the revision-1 sites with their revision-1/2
    bytes, the revision-2 sites retail or applied, the revision-3 and -4 sites retail; or revision 3: every site applied
    but the revision-4 sites, which are retail; or revision 4: every site applied but the revision-5 sites, which carry
    their revision-4 bytes) | foreign. The windows in `revision_6` carry their revision-6 bytes and count as applied;
    revision 7's new sites are left out."""
    try:
        states = {}
        for site in sites():
            if site.va in REVISION_7_NEW or site.va in REVISION_8_NEW or site.va in REVISION_9_NEW or \
                    site.va in REVISION_10_NEW or site.va in REVISION_13_NEW or \
                    site.va in REVISION_14_NEW or site.va in REVISION_17_NEW:   # b81 squads, economy2, r17: read by their own steps
                continue
            state = "applied" if site.va in revision_6 else _site_state(image, site)
            if state == "foreign" and site.va in PREVIOUS and \
                    hashlib.sha256(image.read(site.va, len(site.patched))).hexdigest() == PREVIOUS[site.va]:
                state = "previous"
            if state == "foreign" and site.va in PREVIOUS_REVISION_4 and \
                    hashlib.sha256(image.read(site.va, len(site.patched))).hexdigest() == PREVIOUS_REVISION_4[site.va]:
                state = "revision4"
            states[site.va] = state
        # b780 hunt1 (revision 6): an image from before revision 6 has the cut's native release call, and roster_m and
        # money as the revision it came with (revision 5, 4 or 3: money's bytes are the same in all three; roster_m is
        # retail before revision 4). Read those windows as that revision; the image is then "legacy".
        before_6 = False
        if states[VETERAN_CUT_RELEASE] == "retail":
            del states[VETERAN_CUT_RELEASE]
            for va in REVISION_6_WINDOWS:
                if states[va] in ("applied", "retail"):
                    continue
                digest = hashlib.sha256(image.read(va, len(WINDOWS[va]))).hexdigest()
                if digest == PREVIOUS_REVISION_5[va]:
                    states[va] = "applied"
                    before_6 = True
                elif states[va] not in ("revision4", "previous"):
                    return "foreign"
                else:
                    before_6 = True
        unique = set(states.values())
        if len(unique) == 1 and unique <= {"applied", "retail"}:
            if before_6:
                return "legacy" if unique == {"applied"} else "foreign"
            if unique == {"applied"} and VETERAN_CUT_RELEASE not in states:
                return "foreign"     # the windows of revision 6 without its cut call
            return next(iter(unique))
        if "revision4" in unique:
            # b780 b4-economy: a revision-4 image (beta-79 / v0.8) upgrades in place to revision 5. A revision-3
            # image carries the same bytes at these sites, so they count as applied for the older rules below.
            if {states[va] for va in REVISION_5_SITES} == {"revision4"} and \
                    {state for va, state in states.items() if va not in REVISION_5_SITES} == {"applied"}:
                return "legacy"
            states = {va: "applied" if state == "revision4" else state for va, state in states.items()}
        if {states[va] for va in CLASS_SITES} == {"applied"}:
            # b780 b1-draft: the draft class owner's four sites (the class half of revision 4) without the economy
            # read as no economy; on a revision-3 image they read as its retail class sites, which still upgrades.
            if {state for va, state in states.items() if va not in CLASS_SITES} == {"retail"}:
                return "retail"
            states = {**states, **{va: "retail" for va in CLASS_SITES}}
        # b779 rc1: a revision-3 image (beta-78 / v0.7) upgrades in place to revision 4. b779 vs1: its picks
        # window is the revision-3 one (no transaction-years stub yet), which reads "previous".
        if {states[va] for va in REVISION_4_SITES} == {"retail"} and states[PICKS_WINDOW] in ("applied", "previous") and \
                {state for va, state in states.items() if va not in REVISION_4_SITES | {PICKS_WINDOW}} == {"applied"}:
            return "legacy"
        core = {state for va, state in states.items()
                if va not in REVISION_2_SITES | REVISION_3_SITES | REVISION_4_SITES}
        if core <= {"applied", "previous"} and "previous" in core and \
                {states[va] for va in REVISION_3_SITES | REVISION_4_SITES} == {"retail"} and \
                len({states[va] for va in REVISION_2_SITES}) == 1 and states[VETERAN_CUT_SURPLUS] in ("retail", "applied"):
            return "legacy"
        return "foreign"
    except (ValueError, struct.error, IndexError):
        return "foreign"


# b81 triage T (12/12): the rank memo. From revision 10
# every price ranks the player among every rostered man of his position group (rank_twice -> rank_club), rating the whole
# group again with 0x246D80 for every price; only team building's pace page (#45, rank_any above) memoized those ratings,
# so an executable with this economy and without team building ran the offseason's free agency (stage 3 -> 4, 45 days in
# one call) in 21.4e9 emulated instructions (released v0.9 + this economy; about 80 s in the emulator; v0.9 itself 1.8e9,
# with team building 8.9e9). tools/franchise_economy/rank_memo.c: the day routine's entry 0x324600 jumps to memo_day,
# which keeps a direct-mapped memo (1,024 entries) of each player's native rating for the day on its own 6,152-byte stack
# frame (emptied when the day starts, dead when it ends; the pointer is retail .bss 0xCC3850, inside the text buffer of
# the unreferenced retail function the economy took as window r10_36f380), and the two rating calls of the economy's
# rank (rank_twice's, rank_club's) go to memo_rate. The same ratings, ranks and prices come out (pace.c and REVIEW_45:
# nothing inside a day writes a rating's inputs; the rank is still counted over the live active lists). Every memo byte
# lies in this economy's own spare bytes (the 0xCC tails of its windows), the day routine's own padding, its first six
# bytes or the two rating calls, so its absent form is known without retail code: without_rank_memo restores it exactly.
# Installed ONLY on an executable with this economy and without team building (with_rank_memo; mod_build calls it where
# team building is left out, and takes it off before installing team building, so every executable with team building,
# the v0.10 release disc included, keeps its bytes). _standalone_status() reads an executable with the memo as it reads the
# same executable without it; a partial memo is foreign. No revision change: revisions 7 to 17 read and upgrade as before.
MEMO_DAY_VA = 0x324600                                   # the free-agency day routine (one day; ECX = the menu)
MEMO_DAY_RETAIL = bytes.fromhex("51e85afaffff")          # push ecx; call 0x324060 (the day's signings)
MEMO_DAY_HOOK = b"\xe9" + struct.pack("<i", MEMO_SYMBOLS["memo_day"] - MEMO_DAY_VA - 5) + b"\x90"
MEMO_BODY_VA = 0x324615                                  # the day routine's padding after its tail jump: 11 retail nops
MEMO_STATE_VA = 0xCC3850                                 # the day's memo pointer (runtime only; retail .bss)
MEMO_FRAME_BYTES = 6152                                  # memo_day's frame: magic, 1,024 u16 tags, 1,024 floats
MEMO_RATING = 0x246D80                                   # the native rating the two calls below make without the memo
MEMO_RATING_CALLS = (0x87DE1, 0x3C98F6)                  # rank_twice's call (window r10_87dc0), rank_club's (r10_3c98c0)


def _call_bytes(va: int, target: int) -> bytes:
    return b"\xe8" + struct.pack("<i", target - va - 5)


def _memo_absent_bytes(va: int, size: int) -> bytes:
    return b"\x90" * size if va == MEMO_BODY_VA else b"\xcc" * size


def rank_memo_sites() -> tuple[tuple[int, bytes], ...]:
    """(VA, bytes) of every write the rank memo makes over a current economy: the day hook, the two rating calls (inside
    the economy's own rank windows), the body stub (the day routine's padding) and the pieces (the 0xCC tails of the
    economy's own windows)."""
    out = [(MEMO_DAY_VA, MEMO_DAY_HOOK)]
    out += [(va, _call_bytes(va, MEMO_SYMBOLS["memo_rate"])) for va in MEMO_RATING_CALLS]
    out += sorted(MEMO_PIECES.items())
    return tuple(sorted(out))


def _memo_absent_sites() -> tuple[tuple[int, bytes], ...]:
    """The same sites as an executable without the memo has them (the retail entry, the native calls, the retail
    padding and the economy's 0xCC)."""
    out = [(MEMO_DAY_VA, MEMO_DAY_RETAIL)] + [(va, _call_bytes(va, MEMO_RATING)) for va in MEMO_RATING_CALLS]
    out += [(va, _memo_absent_bytes(va, len(code))) for va, code in MEMO_PIECES.items()]
    return tuple(sorted(out))


def rank_memo_status(payload: bytes) -> str:
    """applied (every memo site as with_rank_memo writes it) | absent (the day entry and the day routine's padding
    retail, and no other memo site as the memo writes it) | foreign (anything else: a partial memo, foreign entry bytes)."""
    try:
        image = XbeImage(payload)
        memo = [image.read(va, len(data)) == data for va, data in rank_memo_sites()]
        entry = image.read(MEMO_DAY_VA, len(MEMO_DAY_RETAIL))
        body = image.read(MEMO_BODY_VA, len(MEMO_PIECES[MEMO_BODY_VA]))
    except (ValueError, struct.error, IndexError, KeyError):
        return "foreign"
    if all(memo):
        return "applied"
    if not any(memo) and entry == MEMO_DAY_RETAIL and body == _memo_absent_bytes(MEMO_BODY_VA, len(body)):
        return "absent"
    return "foreign"


def _rewrite(payload: bytes, pieces) -> bytes:
    image, out = XbeImage(payload), bytearray(payload)
    sections, touched = _sections(payload), set()
    for va, data in pieces:
        offset = image.offset(va, len(data))
        out[offset:offset + len(data)] = data
        touched.add(_section_for_offset(sections, offset).index)
    for section in sections:
        if section.index in touched:
            offset = section.header_offset + 36
            out[offset:offset + 20] = section_digest(bytes(out), section)
    return bytes(out)


def without_rank_memo(payload: bytes) -> bytes:
    """The executable with the rank memo taken off (every memo byte back to its form without the memo, section digests
    repinned): byte for byte the executable before with_rank_memo. Unchanged when the memo is absent; a partial memo is
    refused."""
    state = rank_memo_status(payload)
    if state == "absent":
        return payload
    if state != "applied":
        raise EconomyError("the economy's rank memo sites are foreign; refusing to patch")
    return _rewrite(payload, _memo_absent_sites())


def _without_rank_memo(payload: bytes) -> bytes:
    """without_rank_memo for the readers: an executable without the memo (or a foreign one) unchanged."""
    return without_rank_memo(payload) if rank_memo_status(payload) == "applied" else payload


def with_rank_memo(payload: bytes) -> tuple[bytes, dict]:
    """The rank memo on an executable whose economy reads applied and which has no CPU team building (whose pace page
    does the same job); unchanged with already_applied when the memo is there."""
    memo = rank_memo_status(payload)
    if memo == "applied":
        return payload, {"already_applied": True, "changed_bytes": 0}
    if memo != "absent":
        raise EconomyError("the economy's rank memo sites are foreign; refusing to patch")
    if status(payload) != "applied":
        raise EconomyError("the rank memo needs this release's franchise economy")
    from . import nfl2k5_team_building as team_building
    if team_building.status(payload) in ("applied", "previous"):
        raise EconomyError("CPU team building's pace page already memoizes the ratings; the rank memo is not needed")
    image = XbeImage(payload)
    if any(image.read(va, len(data)) != data for va, data in _memo_absent_sites()):
        raise EconomyError("the rank memo's spare bytes are not free; refusing to patch")
    result = _rewrite(payload, rank_memo_sites())
    if rank_memo_status(result) != "applied" or status(result) != "applied" or without_rank_memo(result) != payload:
        raise EconomyError("rank memo post-apply verification failed")
    return result, {"evidence": "PROVED OFFLINE", "changed_bytes": sum(a != b for a, b in zip(payload, result)),
                    "edits": [{"va": hex(va), "bytes": len(data)} for va, data in rank_memo_sites()],
                    "memo_frame_bytes": MEMO_FRAME_BYTES, "resident_bytes": 0}


# b82 career: MyPlayer is never released by his own club. In a career that club counts as a computer club, so everything the
# computer does with its players reaches him: the cut to the roster limit, a return from injured reserve, the trim at the change
# of year, room under the cap, and every week from the preseason on the cover of the kickers (the best kicker and punter stay,
# the others go). A created kicker behind a better one was a free agent after the first week of his first preseason.
# 1. The release (0x2BD900) of the man of the open career does nothing, whoever asks for it. What stays as it was: a trade or
#    his own wish (they do not send him to free agency themselves), and a contract that has ended (0x322B60).
# 2. An offer between two computer clubs that names him is taken off the board instead of being carried out (0x2BC943). His own
#    wish for a trade does not come this way.
# 3. The picks of the smart cut, the trim and the cap room pass him by at once: economy_last, which each of them asks whether a
#    man has to stay, says yes for him. And economy_other, which looks for somebody who can stand in for a quarterback, kicker
#    or punter, passes him by, so the club does not let its first kicker go because it has him.
# 4. The other picks of one man pass him by too, so they take somebody else (or nobody, where that is allowed) instead of asking
#    for a release that does not happen: the cover's room for a kicker (kp_pick), the camp's (camp_cut), the cap casualties.
# The word they compare with is MyCareer's own (its data + 2560: the record of MyPlayer, 0 while no career is open). All of it
# stands in the economy's own windows, only where MyCareer has its place in the executable; without MyCareer the economy stays
# as it is, byte for byte.
CAREER_LAST_VA, CAREER_OTHER_VA = SYMBOLS["economy_last"], SYMBOLS["economy_other"]
CAREER_PLAYER = 2560                                     # MyCareer's word: the record of MyPlayer
REMOVE, REMOVE_CALL = 0xC3EB0, SYMBOLS["economy_remove_guard"]        # the list's own remove, and the guard's call of it
CONTRACT_ENDS = 0x322B97                                 # where 0x322B60 (an expiring contract is not renewed) releases him
CAREER_PIECES = (0x8E18F, 0x25628D, 0x28F2D9)            # free ends of the economy's own windows
CUTTABLE, CUTTABLE_CALL = 0x975A0, 0x2B3F8A              # a cap casualty? (the club, the man) on the stack
CAMP_OK, CAMP_OK_CALL = 0x250B70, 0x36F3A9               # a cut for a missing specialist in camp? likewise
KP_RATING_CALL, KP_NEXT = 0x256155, 0x256131             # kp_pick rates ECX with 0x246D80; its next man
RATING = 0x246D80
CAREER_PICK_PIECES = (0x3DBC9B, 0x9ABCD, 0x156B71, 0x2B4008, 0x332986)          # more of them
TRADE_CALL, TRADE_RETAIL = 0x2BC943, bytes.fromhex("e828fdffff")      # the pending scan 0x2BC900: call 0x2BC670 (ECX = the offer)
TRADE, TRADE_CANCEL = 0x2BC670, 0x2BB660
CAREER_TRADE_PIECES = (0x3E23B0, 0x351DA2, 0x1D1309, 0x28D4EF)         # more of them


def _rel(end: int, target: int) -> bytes:
    return struct.pack("<i", target - end)


def _jump(va: int, target: int) -> bytes:
    return b"\xe9" + _rel(va + 5, target)


def _career_state(payload: bytes) -> int | None:
    """Address of MyCareer's own words: 0 in an executable without it, None where the list of owners cannot be read (the
    inspection views of the neighbours, whose seals are not made again)."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_my_career import OWNER as career
    try:
        return next((r["va"] for r in space.layout(payload)["allocations"] if (r["owner"], r["kind"]) == (career, "data")), 0)
    except (ValueError, KeyError, TypeError, struct.error, IndexError):
        return None


def career_pick_sites(state: int) -> tuple[tuple[int, bytes, bytes], ...]:
    """(VA, the economy's own bytes, the bytes beside MyCareer): the two routines, the five calls and their pieces."""
    who, unfit = struct.pack("<I", state + CAREER_PLAYER), SYMBOLS["economy_unfit"]
    last, other = bytearray(), bytearray()
    # economy_last: ECX = the club, EDX = the man -> 1 when he has to stay
    last += b"\x3b\x15" + who + b"\x74\x1f"                                     # cmp edx,[MyPlayer]; je stays
    last += bytes.fromhex("0fb642353c02" "7714" "84c0" "7507")                    # al = position; over 2: no; not a QB: L
    last += _call_bytes(CAREER_LAST_VA + len(last), unfit) + b"\x75\x09"          # a quarterback not fit to play: no
    last += _call_bytes(CAREER_LAST_VA + len(last), CAREER_OTHER_VA)              # L: can somebody stand in for him?
    last += bytes.fromhex("83f001" "c3" "31c0" "c3" "0c01" "c3")            # not eax; ret / no: 0 / stays: al |= 1
    # economy_other: ECX = the club, EDX = the man (0: a quarterback) -> 1 when another man can stand in
    other += bytes.fromhex("535657" "89d0" "89cb" "31f6" "85d2" "7404" "0fb67235" "31c9"
                           "3a8b1c010000" "7334" "8b148b" "41" "39d0" "74f0"      # next man of the club, not q himself
                           "85c0" "7408" "3b15") + who + b"\x74\xe4"              # asked for a man: MyPlayer is nobody's stand-in
    other += bytes.fromhex("0fb67a35" "39f7" "75dc" "85f6" "740b" "807a2300" "78d2"      # his position; K or P: no injury
                           "6a01" "58" "eb0b")
    other += _call_bytes(CAREER_OTHER_VA + len(other), unfit) + bytes.fromhex("75c6" "ebf2" "31c0" "5f5e5b" "c3")
    # The release itself. economy_remove_guard (every 0x2BD900 passes it: EDI = the club, ESI = the man, on the stack the
    # caller's return address and whether he goes to free agency) asks these pieces instead of the list's own remove 0xC3EB0.
    asked, listed, ends = CAREER_PIECES
    first = b"\x3b\x35" + who + b"\x0f\x84" + _rel(asked + 12, listed) + _jump(asked + 12, REMOVE)         # not him: as ever
    second = bytes.fromhex("807c241400") + b"\x0f\x84" + _rel(listed + 11, REMOVE) + _jump(listed + 11, ends)    # a trade
    third = bytes.fromhex("817c2410") + struct.pack("<I", CONTRACT_ENDS) + b"\x0f\x84" + _rel(ends + 14, REMOVE)      # his contract ended
    third += bytes.fromhex("31c0" "c3")                                                                    # he stays
    # The other picks: the man they ask about is MyPlayer -> no (kp_pick: on to the next man).
    casualty, camp, camp_no, cover, cover_next = CAREER_PICK_PIECES
    asks = bytes.fromhex("8b442408" "3b05") + who                                                          # the man on the stack
    fourth = asks + b"\x0f\x85" + _rel(casualty + 16, CUTTABLE) + bytes.fromhex("31c0" "c3")
    fifth = asks + _jump(camp + 10, camp_no)
    fifth_no = b"\x0f\x85" + _rel(camp_no + 6, CAMP_OK) + bytes.fromhex("31c0" "c3")
    kicker = b"\x3b\x0d" + who + _jump(cover + 6, cover_next)
    kicker_next = b"\x0f\x85" + _rel(cover_next + 6, RATING) + b"\x58" + _jump(cover_next + 7, KP_NEXT)
    # The computer's trades: EDI = ECX = the offer (60 bytes, three men a side), EDX = 0, one argument (the menu).
    look, found, open_, cancel = CAREER_TRADE_PIECES
    sixth = bytes.fromhex("5157" "a1") + who + bytes.fromhex("6a0c" "59") + _jump(look + 10, found)
    seventh = bytes.fromhex("f2af" "5f59" "0f85") + _rel(found + 10, TRADE) + _jump(found + 10, open_)      # not named: as ever
    eighth = bytes.fromhex("85c0" "0f84") + _rel(open_ + 8, TRADE) + _jump(open_ + 8, cancel)              # no open career: as ever
    ninth = bytes.fromhex("6a01" "6a01") + _call_bytes(cancel + 4, TRADE_CANCEL) + bytes.fromhex("c20400")
    out = []
    calls = {REMOVE_CALL: asked, CUTTABLE_CALL: casualty, CAMP_OK_CALL: camp, KP_RATING_CALL: cover}
    for va, code in ((CAREER_LAST_VA, last), (CAREER_OTHER_VA, other), *((va, _call_bytes(va, to)) for va, to in calls.items()),
                     *zip(CAREER_PIECES, (first, second, third)),
                     *zip(CAREER_PICK_PIECES, (fourth, fifth, fifth_no, kicker, kicker_next)),
                     *zip(CAREER_TRADE_PIECES, (sixth, seventh, eighth, ninth))):
        window = next(w for w in WINDOWS if w <= va < w + len(WINDOWS[w]))
        before = WINDOWS[window][va - window:][:5 if va in calls else None]
        if len(code) > len(before):
            raise EconomyError("MyPlayer's place in the cut does not fit the economy's window")
        out.append((va, before, bytes(code).ljust(len(before), b"\xcc")))
    out.append((TRADE_CALL, TRADE_RETAIL, _call_bytes(TRADE_CALL, look)))
    return tuple(out)


def _career_named(image: XbeImage) -> int:
    """The address of MyCareer's words the installed places name."""
    return struct.unpack("<I", image.read(CAREER_LAST_VA + 2, 4))[0] - CAREER_PLAYER


def career_pick_status(payload: bytes) -> str:
    """applied (every place as with_career_pick writes it for this executable's MyCareer) | absent (none) | foreign (some)."""
    try:
        image = XbeImage(payload)
        if (image.read(REMOVE_CALL, 5) != _call_bytes(REMOVE_CALL, CAREER_PIECES[0])
                and image.read(TRADE_CALL, 5) != _call_bytes(TRADE_CALL, CAREER_TRADE_PIECES[0])
                and image.read(CAREER_LAST_VA, 2) != b"\x3b\x15" and image.read(CAREER_OTHER_VA, 3) != b"\x53\x56\x57"):
            return "absent"
        state = _career_named(image)
        found = all(image.read(va, len(after)) == after for va, _before, after in career_pick_sites(state))
    except (ValueError, struct.error, IndexError, KeyError):
        return "foreign"
    return "applied" if found and _career_state(payload) in (state, None) else "foreign"


def without_career_pick(payload: bytes) -> bytes:
    """The executable with the economy's own bytes in these places, byte for byte the one before with_career_pick;
    unchanged where they are its own (or not known: the readers judge those)."""
    if career_pick_status(payload) != "applied":
        return payload
    return _rewrite(payload, [(va, before) for va, before, _after in career_pick_sites(_career_named(XbeImage(payload)))])


def with_career_pick(payload: bytes) -> bytes:
    """These places beside MyCareer. Unchanged without MyCareer, without this release's economy, or when they are there."""
    state = _career_state(payload)
    if not state or career_pick_status(payload) != "absent" or status(payload) != "applied":
        return payload
    result = _rewrite(payload, [(va, after) for va, _before, after in career_pick_sites(state)])
    if career_pick_status(result) != "applied" or status(result) != "applied" or without_career_pick(result) != payload:
        raise EconomyError("MyPlayer's place in the cut failed its check after writing")
    return result


def status(payload: bytes) -> str:
    from . import nfl2k5_roster_fill_composition as composition
    try:                                      # b81 triage T: an executable with the memo reads as it does without it
        if rank_memo_status(payload) == "foreign":
            return "foreign"
        payload = without_career_pick(payload)          # b82: beside MyCareer it reads as it does without it
        return _standalone_status(composition.project(_without_rank_memo(payload), "economy"))
    except (ValueError, KeyError, TypeError, struct.error, IndexError, StopIteration):
        return "foreign"


def revert(payload: bytes, retail: bytes) -> tuple[bytes, dict]:
    from . import nfl2k5_roster_fill_composition as composition
    payload = _without_rank_memo(without_career_pick(payload))        # b81 triage T: the memo goes first
    return composition.revert(payload, retail, "economy")


def apply(payload: bytes) -> tuple[bytes, dict]:
    state = status(payload)
    if state == "applied":
        return payload, {"already_applied": True, "changed_bytes": 0}
    if state not in ("retail", "legacy"):
        raise EconomyError(f"economy sites are {state}; refusing to patch")
    if _career_state(payload):                   # b82: beside MyCareer the picks pass MyPlayer by
        plain = without_career_pick(payload)
        result, receipt = _apply(plain)
        result = with_career_pick(result)
        return result, {**receipt, "changed_bytes": sum(a != b for a, b in zip(payload, result)),
                        "beside_mycareer": [{"va": hex(va), "bytes": len(after)}         # "edits" stays the economy's own sites
                                            for va, _before, after in career_pick_sites(_career_state(payload))]}
    return _apply(payload)


def _apply(payload: bytes) -> tuple[bytes, dict]:
    state = status(payload)
    if rank_memo_status(payload) == "applied":   # its pieces lie in windows an upgrade rewrites: off first, back on after
        result, receipt = _apply(without_rank_memo(payload))
        result = with_rank_memo(result)[0]
        return result, {**receipt, "changed_bytes": sum(a != b for a, b in zip(payload, result))}
    from . import nfl2k5_roster_fill_composition as composition
    # A legacy (revision-1) image already carries every other site and the shared chain.
    shared = composition.installation_edits(payload, "economy") if state == "retail" else []
    todo = sites()
    if state == "legacy":
        # A revision-1/2 image: rewrite only the sites that differ in its owner view; the CPU fill entry
        # 0x322BB0 may belong to the shared practice-squad chain and is already correct.
        from . import nfl2k5_roster_fill_composition as composition
        view = XbeImage(composition.project(payload, "economy"))
        todo = tuple(s for s in todo if _site_state(view, s) != "applied")
    image, out = XbeImage(payload), bytearray(payload)
    sections, touched, edits = _sections(payload), set(), []
    for site in todo:
        offset = image.offset(site.va, len(site.patched))
        out[offset:offset + len(site.patched)] = site.patched
        touched.add(_section_for_offset(sections, offset).index)
        edits.append({"va": hex(site.va), "bytes": len(site.patched), "retail_sha256": site.digest})
    for address, code in shared:
        offset = image.offset(address, len(code))
        out[offset:offset + len(code)] = code
        touched.add(_section_for_offset(sections, offset).index)
        edits.append({"va": hex(address), "bytes": len(code), "composition": "squad_then_economy"})
    for section in sections:
        if section.index in touched:
            offset = section.header_offset + 36
            out[offset:offset + 20] = section_digest(bytes(out), section)
    result = bytes(out)
    if status(result) != "applied":
        raise EconomyError("economy post-apply verification failed")
    return result, {"evidence": "PROVED OFFLINE", "changed_bytes": sum(a != b for a, b in zip(payload, result)),
                    "edits": edits, "sections_repinned": sorted(touched), "game_cap_thousands": GAME_CAP,
                    "revision": REVISION, **({"upgraded_from": "legacy"} if state == "legacy" else {}),
                    "real_dollars_per_game_dollar": DOLLAR_SCALE, "source": SOURCE,
                    "limitations": "DESIGN: fitted cap curves, experience-based aging, estimated rookie pool; no exact cash/guarantee accounting"}


def main(argv=None):
    """DESIGN: guarded copy-only CLI; the source executable is never changed."""
    import argparse
    import json
    from pathlib import Path
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("target", type=Path)
    args = ap.parse_args(argv)
    if args.source.resolve() == args.target.resolve() or args.target.exists():
        ap.error("choose a new output path")
    if args.source.stat().st_size > 16 * 1024 * 1024:
        ap.error("expected a bounded USA XBE")
    result, receipt = apply(args.source.read_bytes())
    with args.target.open("xb") as stream:
        stream.write(result)
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
