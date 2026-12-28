"""Persistent, independent depth-chain and returner locks (experimental XBE patch).

Byte +0x52 bits 0..4 of a 0x54 player record own rank/side/KR1/KR2/PR.
The native weekly ratings sort is retained. Its rank stage and the shared
compactor allocate unlocked rows around reserved locked rows, capped at 7.
The existing screen swap and confirmed KR/PR arms set the relevant locks;
bench promotions are recognized by pinned return addresses in the compactor.

All rewrites stay inside their original function/block allocations.
There are NO code caves or absolute runtime variables (revision 3 reads one
retail .rdata float constant).

Revision 2 (b777, job mc5; 10/20: a blank RB1 on TEN's depth chart in
MyCareer, and selecting it froze the game). The 2026 roster refresh locks the
rank and side of every club player, and a locked row was reserved even after
every player above it had left, so a departed starter left a permanent hole
(the depth chart getter 0x242AE0 returns no player for that row). The shared
compactor now seats each position's locked players in row order: a lock keeps
its row while unlocked players can fill the rows above it, otherwise it moves
up (close_holes, in the weekly rank stage's spare bytes). Nothing changes when
no hole exists. The screen compactor runs at every depth-chart entry and the
weekly rank stage for CPU clubs, so old saves repair themselves. Separately,
the detail list's ratings bars (0x242E00) divided by the top row's ratings,
which were never stored when that row was empty: STATUS_INTEGER_DIVIDE_BY_ZERO
at 0x242E53, the freeze. Its empty-row branch now stores the native floor (1)
first (a 6-byte branch; the stub is in the swap block's spare bytes). And
the weekly auto-depth, which skips user-controlled clubs (a MyCareer club is
one, though the league still moves its players), now gives such a club the
screen compactor's pass (order kept, holes closed) before skipping it (a
6-byte branch in the pinned sort frame; stub in the swap block). On the
side chain, a lock who also starts the rank chain is never seated in side row
0 or 1, so one player never fills two starting slots (MIKE+WILL, both EDGEs:
the screen's exit check 0x243B50 refuses that; Discord 10/18). Bytes for this
come from shorter encodings elsewhere in the compactor. Revision-1 images
report ``legacy`` and upgrade in place. Scratch is on the
stack; persistent bits are in writable roster records, separate from stars.
The annotated GNU assembler source is docs/mod_editor/nfl2k5_depth_locks.S;
embedded code makes application independent of an assembler on Windows.

Revision 3 (b777, job dl3; 10/20: a better free-agent signing must
start for a CPU club). Locks pin the real 2026 depth charts but must not keep
a clearly better player on the bench. The native weekly pointer sort of
CPU-run clubs (0x2BDD31..0x2BDDE0) is rewritten in place: the same exchange
sort (same compares and 0xC3D70 stores, so the same order) plus a release
rule. When a roster index is final it holds the best remaining player of its
position under the native sort rating 0x246D80 (edx=1; 0..1, overall/100), so
the first unlocked player seen is the position's best unlocked player. A
rank-locked player whose rating plus MARGIN (0.03 = 3 overall points, the
retail .rdata constant at 0x4F0F48) is not above that rating loses his rank
and side locks (bits 0..1; KR/PR bits stay), permanently, and the rank stage
that follows seats everyone by the native order. Three points keeps the real
depth chart against week-to-week noise and near ties (a 1-point-better
signing does not start) while a clearly better signing, trade or draft pick
does. User clubs never reach the sort (the native user-club skip, revision
2's compactor pass is unchanged), so a user's Franchise club and the
MyCareer club keep their depth charts. Players who change team already lose
all locks in the native roster removal (membership_remove). Separately, the
weekly side chain of paired positions now maps the rank row just assigned
(not the sorted ordinal) to retail's side rows 2/0/1, meant to keep an
unlocked rank starter out of the side starters (the owner's save: BUF Rousseau EDGE+EDGE,
BAL Wagner MIKE+WILL behind a better locked player at rank 3); identical to
retail when there are no locks; revision 4 closes the case it missed.
Revision-2 and revision-1 images report ``legacy`` and upgrade in place.

Revision 4 (b777, job dl4; review ur1). Revision 3's mapping only ordered
the unlocked players, and a side row 0 or 1 that a lock left behind was
still kept for "an unlocked player", who could be the rank starter himself:
one player in two starting slots again (a signing that was the only
unlocked player at a position whose locked starter left, or the only one
next to the starter the release rule just freed). On the weekly side chain
of paired positions the unlocked rank starter is now seated like a side lock
at retail's row 2: he is not counted among the unlocked players who fill
rows above the locks, he keeps row 2 when rows 0 and 1 are filled, and
otherwise he is seated last (the revision-2 starter rule). So with three or
more players at the position he never takes side row 0 or 1, and no row is
left blank. Without locks the rows are revision 3's (his retail-mapped side
row 2, or row 1/0 when only two/one players share the position). close_holes now
writes each seat into its 3-bit field directly (the bytes come from a
shorter side-priority mapping). Revision-3, -2 and -1 images report
``legacy`` and upgrade in place.

Revision 5 (b780, job hunt6). The weekly auto-depth skips the all-star
teams (team +0x128 kind 1: AFC, NFC, NFL and the all-time squads). The
postseason schedule (0x2A8261..0x2A827E, retail) puts the AFC and NFC Pro
Bowl teams in league slots 32 and 33 until the next rollover takes them out
again (0x247B51..0x247B6A), so the weekly pass (TEAM_COUNT/TEAM_AT) sorted
them after the 32 clubs, before every playoff game. Rank and side live in
the player record (+0x28), which a Pro Bowler shares with his club, so each
one took his Pro Bowl row on his own club's depth chart: an AFC QB2 became
his club's QB2 next to the club's own backup (no QB1), a third Pro Bowl QB
sat behind his club's backups, and with locks the clubs could not repair it
for the rest of the postseason (the locks kept the Pro Bowl rows). A
user's Pro Bowlers moved the same way (the Pro Bowl teams are not his). The
loop head's call to the user-club test (0x2BDD1B, ``call 0x13EC30``) now
calls a 17-byte check in the swap block's own spare bytes (0x242CFE): a
kind-1 team leaves through revision 2's ``jmp 0x2BDFD4`` to the loop tail
(no sort, no compactor, no returner pass); every other team goes to
0x13EC30 as before. The Pro Bowl teams keep their members' club rows (the
Play Now AFC and NFC teams play the same way). Revision-4, -3, -2 and -1
images report ``legacy`` and upgrade in place.

b780 st1: the returner fix (on in every preset, applied before depth locks)
owns the loop head's call and sends it to the same skip in its own site, so
Basic and Advanced (no depth locks) skip the Pro Bowl teams too. A loop head
already pointing at the returner fix's skip counts as this revision's site in
every state and is left alone; the 0x242CFE skip stays for builds without the
returner fix.

Conflicting imported locks are preserved (and reported by the roster API),
not silently reassigned. Valid records have unique locked rows 0..6 per
position/chain and at most one owner of each returner role per team. Row 7
is the shared overflow row. Locks are preferences, not an injury or personnel
eligibility override. Full game/UI/save lifecycles remain unwitnessed.

Revision 6 (b780, job sub1; queue Q64). The confirmed KR selection arm
copied the current KR1 into KR2 before marking the chosen player, so
choosing the current KR1 again made him KR2 as well and the second kick
returner was lost. The arm (still its own 65 bytes) now leaves both
returners and every lock alone when the chosen player is already KR1.
Revision-5 and older images report ``legacy`` and upgrade in place.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import struct
from typing import Mapping

from .nfl2k5_bump_strength import _sections, _section_for_offset, section_digest
from .nfl2k5_cave_oracle import XbeImage
from . import nfl2k5_modern_positions as modern
from . import nfl2k5_returner_fix as returners

LOCK_OFFSET = 0x52
LOCK_BITS = {"rank": 1, "side": 2, "kr1": 4, "kr2": 8, "pr": 16}
LOCK_MASK = 0x1F
PLAYER_SIZE = 0x54
TEAM_CAPACITY = 65
PAIRED_POSITIONS = (3, 4, 7, 10, 11, 13, 14, 15, 16)
CAVES = ()
RUNTIME_GLOBALS = ()
COMPACT_VA = 0x243790
WEEKLY_ENTRY_VA = COMPACT_VA + 4
SWAP_VA = 0x242CA0
KR_SET_VA = 0x244360
PR_SET_VA = 0x2443D4
REMOVE_VA = 0xC3A9E
RANK_STAGE_VA = 0x2BDDE0
RETAIL_SHA256 = "73105b17a3161c546fea792a1c84ce37f9966a67c416f474cdbfab74b911a4a9"


class DepthLockError(ValueError):
    """Unrecognized executable or invalid lock selection."""


def lock_bit(role: str) -> int:
    try:
        return LOCK_BITS[role]
    except (KeyError, TypeError) as exc:
        raise DepthLockError(f"unknown depth lock {role!r}; choose {tuple(LOCK_BITS)}") from exc


def read_locks(record: bytes) -> dict[str, bool]:
    if len(record) != PLAYER_SIZE:
        raise DepthLockError("expected one complete 0x54 player record")
    return {role: bool(record[LOCK_OFFSET] & bit) for role, bit in LOCK_BITS.items()}


def set_lock(record: bytes, role: str, enabled: bool = True) -> bytes:
    """Pure record API; preserves all other bits, including +0x52 high bits/star.

    Use RosterDocument.set_depth_lock for team-level uniqueness validation.
    """
    read_locks(record)
    bit = lock_bit(role)
    if not isinstance(enabled, bool):
        raise DepthLockError("enabled must be a boolean")
    out = bytearray(record)
    out[LOCK_OFFSET] = out[LOCK_OFFSET] | bit if enabled else out[LOCK_OFFSET] & ~bit
    return bytes(out)

RETAIL_COMPACT = bytes.fromhex(
    "558bec83e4f881ec2002000053555633f657894c2414897424188d9b00000000b863000000b9410000008d7c2420f3ab"
    "8b4c24148bd6e8e504e8ff8bd833ed85db895c241c7e738b4c2414568bd5e84d05e8ff33d2668b5028c1ea0a83e20733"
    "ff3b54bc207c084783ff417cf4eb4683ff407d36bb4000000033c92bdf8d49008bb40c1c01000089b40c200100008bb4"
    "0c2402000089b40c2802000083e9044b75de8b7424188b5c241c8954bc208984bc28010000453beb7c8d33d285db7e28"
    "83fa078bc27c05b8070000008b8c9428010000c1e00a6633412825001c000066314128423bd37cd84683fe1189742418"
    "0f8c2affffff33f6897424188d642400b863000000b9410000008d7c2420f3ab8b4c24148bd6e80504e8ff8bf833ed85"
    "ff897c241c7e738b4c2414568bd5e86d04e8ff0fb75828c1eb0d33d28d6424003b5c94207c084283fa417cf4eb4783fa"
    "407d37bf4000000033c92bfa8d6424008bb40c1c01000089b40c200100008bb40c2402000089b40c2802000083e9044f"
    "75de8b7c241c8b742418895c942089849428010000453bef7c8d33c085ff7e2d83f8078bc87c05b9070000008b948428"
    "01000033db668b5a28c1e10d81e3ff1f00000bd9403bc766895a287cd34683fe11897424180f8c25ffffff8b74241433"
    "c0b9fe000000e835f2ffff888695010000b801000000b9fe000000e820f2ffff88869601000033c0b9fd000000e80ef2"
    "ffff5f8886990100005e5d5b8be55dc3"
)

V1_PATCHED_COMPACT = bytes.fromhex(
    "31d2eb036a015a6083ec6c89cdc7442468000000008b84248c0000006a025a3d57442400741a4a3d7644240074123d64"
    "44240075188b94248800000083e20142895424688b742470f7d22056528b942480000000895424440fb6851c01000083"
    "f8410f87a10100008944245431ffc744244c0a000000c744245001000000c744245800000000c74424640000000031db"
    "3b5c24547373c6041cff8b749d0089f838463575618b4c244c0fb74628d3e883e0078b54245084565274070fab442458"
    "eb40837c24440074368b44246483f90d7525ba98ec01000fa3fa720b0fb74628d3e883e007eb1883f803730b83c00283"
    "f803720383e80383f80776036a075888041cff44246443eb87c744246000000000c744245c0000000031db3b5c245473"
    "478b44246038041c753b8b44245c83f80772056a0758eb0a0fa3442458730340ebec8944245cff44245c8b749d008b4c"
    "244cd3e0ba07000000d3e26633462821d06631462843ebb3ff442460837c24600872a6837c244c0d7415c744244c0d00"
    "0000c744245002000000e9effeffff4783ff110f82d5feffff837c244400756989ee31c0b9fe000000e872f2ffff8886"
    "95010000b801000000b9fe000000e85df2ffff88869601000031c0b9fd000000e84bf2ffff8886990100008b5c24544b"
    "78278b749d008a4652a8047406889d95010000a8087406889d96010000a81074de889d99010000ebd68b44246885c074"
    "078b74247008465283c46c61c3"
)

RETAIL_RANK_STAGE = bytes.fromhex(
    "33db8bd38bcf33f6e8c35ee0ff4885c07e748d6bfd538bd68bcfe8315fe0ff8bcec1e10a6633482881e1001c00006631"
    "482883fd0d668b4828773c0fb695f8df2b00ff2495f0df2b008bd681e1ff1f000083ea0074174a741a4a74098bd6c1e2"
    "0d0bcaeb0e81c900200000eb0681c900400000668948288bd38bcf46e84f5ee0ff483bf07c8f4383fb110f8c72ffffff"
)

V1_PATCHED_RANK_STAGE = bytes.fromhex(
    "89f9e8ad59f8ffe984000000"
)

RETAIL_SWAP = bytes.fromhex(
    "5733ff85c0668b79287434668b56286633fa0fb7c233d2c1e80dc1e00d81e7ff1f00006633792866897e28668b51285f"
    "81e2ff1f00000bd066895128c2040033d2668b56286633fa8bc2c1e80a83e00781e7001c000033fa66897e28c1e00a66"
    "3341285f25001c000066314128c20400"
)

V1_PATCHED_SWAP = bytes.fromhex(
    "5731ffa801ba001c0000b801000000740aba00e00000b8020000000841520846520fb7792866337e2821d766317e2866"
    "3179285fc20400"
)

# Revision 2 (b777 mc5): hole-free seating of locked rows and the ratings-panel guard.
V2_PATCHED_COMPACT = bytes.fromhex(
    "31d2eb036a015a6083ec6c89cd83642468008b84248c0000006a025a3d57442400741a4a3d7644240074123d64442400"
    "75188b94248800000083e20142895424688b742470f7d22056528b942480000000895424440fb6851c01000083f8410f"
    "87880100008944245431ff6a0a8f44244c6a018f44245031c0894424608944246431db3b5c24547377c6041cff8b749d"
    "0089f838463575658b4c244c0fb74628d3e883e0078b542450845652740b0c4088041cff442460eb40837c2444007436"
    "8b44246483f90d7525ba98ec01000fa3fa720b0fb74628d3e883e007eb1883f803730b83c00283f803720383e80383f8"
    "0776036a075888041cff44246443eb83e857a5070031db3b5c245473478b44246038041c753b8b44245c83f80772056a"
    "0758eb0a0fa3442458730340ebec8944245cff44245c8b749d008b4c244cd3e0ba07000000d3e26633462821d0663146"
    "2843ebb3ff442460837c24600872a6837c244c0d740fc644244c0dc644245002e902ffffff4783ff110f82ecfeffff83"
    "7c244400756789ee31c0b9fe000000e88cf2ffff8886950100006a0158b9fe000000e879f2ffff88869601000031c0b9"
    "fd000000e867f2ffff8886990100008b5c24544b78278b749d008a4652a8047406889d95010000a8087406889d960100"
    "00a81074de889d99010000ebd68b44246885c074078b74247008465283c46c61c383fa02731783fe077412807f4c0d75"
    "0c8b449d00f640291c7502f9c3f8c3"
)

# Revision 3 (b777 dl3): the weekly side chain of paired positions maps the
# assigned rank row (not the sorted ordinal) to retail's side rows 2/0/1.
V3_PATCHED_COMPACT = bytes.fromhex(
    "31d2eb036a015a6083ec6c89cd83642468008b84248c0000006a025a3d57442400741a4a3d7644240074123d64442400"
    "75188b94248800000083e20142895424688b742470f7d22056528b942480000000895424440fb6851c01000083f8410f"
    "87880100008944245431ff6a0a8f44244c6a018f44245031c0894424608944246431db3b5c24547378c6041cff8b749d"
    "0089f838463575668b4c244c0fb74628d3e883e0078b542450845652740b0c4088041cff442460eb41837c2444007437"
    "83f90d7515ba98ec01000fa3fa73288b4628c1e80a83e007eb068b442464eb1083f803730b83c00283f803720383e803"
    "83f8077602b00788041cff44246443eb82e856a5070031db3b5c245473468b44246038041c753a8b44245c83f8077204"
    "b007eb0a0fa3442458730340ebed8944245cff44245c8b749d008b4c244cd3e0ba07000000d3e26633462821d0663146"
    "2843ebb4ff442460837c24600872a7837c244c0d740fc644244c0dc644245002e902ffffff4783ff110f82ecfeffff83"
    "7c244400756789ee31c0b9fe000000e88cf2ffff8886950100006a0158b9fe000000e879f2ffff88869601000031c0b9"
    "fd000000e867f2ffff8886990100008b5c24544b78278b749d008a4652a8047406889d95010000a8087406889d960100"
    "00a81074de889d99010000ebd68b44246885c074078b74247008465283c46c61c383fa02731783fe077412807f4c0d75"
    "0c8b449d00f640291c7502f9c3f8c3"
)

V3_PATCHED_RANK_STAGE = bytes.fromhex(
    "89f9e8ad59f8ffe984000000608d7c24248b47642b476089476431c089475c89475831f631db3b5f5473528d56403814"
    "1f75478b575c39d6760e837f64007408ff4f64ff475cebebe8645bf8ff730ac6041f47804829e0eb2183fa077602b207"
    "0fab5758ff475cc6041ffe8b449d0031f28b4f4cd3e26631502843eba94683fe0872a131c089475c89476061c3"
)

# Revision 4..6 (b777 dl4 .. b780 sub1): preserved so revision-4/-5/-6 discs read legacy and upgrade in place.
V6_PATCHED_COMPACT = bytes.fromhex(
    "31d2eb036a015a6083ec6c89cd83642468008b84248c0000006a025a3d57442400741a4a3d7644240074123d64442400"
    "75188b94248800000083e20142895424688b742470f7d22056528b942480000000895424440fb6851c01000083f8410f"
    "87810100008944245431ff6a0a8f44244c6a018f44245031c0894424608944246431db3b5c24547371c6041cff8b749d"
    "0089f8384635755f8b4c244c0fb74628d3e883e0078b542450845652740b0c4088041cff442460eb3a837c2444007430"
    "83f90d7520ba98ec01000fa3fa73218b4628c1e80a83e00774073c03731248eb0fb042ebcb8b44246483f8077602b007"
    "88041cff44246443eb89e85da5070031db3b5c245473468b44246038041c753a8b44245c83f8077204b007eb0a0fa344"
    "2458730340ebed8944245cff44245c8b749d008b4c244cd3e0ba07000000d3e26633462821d06631462843ebb4ff4424"
    "60837c24600872a7837c244c0d740fc644244c0dc644245002e909ffffff4783ff110f82f3feffff837c244400756789"
    "ee31c0b9fe000000e893f2ffff8886950100006a0158b9fe000000e880f2ffff88869601000031c0b9fd000000e86ef2"
    "ffff8886990100008b5c24544b78278b749d008a4652a8047406889d95010000a8087406889d96010000a81074de889d"
    "99010000ebd68b44246885c074078b74247008465283c46c61c383fa02731783fe087412807f4c0d750c8b449d00f640"
    "291c7502f9c3f8c3"
)

V6_PATCHED_RANK_STAGE = bytes.fromhex(
    "89f9e8ad59f8ffe984000000608d7c24248b47642b476089476431c089475c89475831f631db3b5f5473558d56403814"
    "1f754a8b575c39d6760e837f64007408ff4f64ff475cebebe85d5bf8ff7306c6041f48eb2883fa077602b2070fab5758"
    "ff475cc6041ffe8b449d008b4f4c66d34828806028f808502866d3402843eba64683fe09729e31c089475c89476061c3"
)

# Revision 7 (b81 #47k): CPU weekly sort discounts veteran halfbacks (pos 7, years pro >= 8) by
# 0.08 * min(years_pro - 7, 3) via hb_sort_rate in the compactor's reclaimed tail (retail .rdata 0.08f).
PATCHED_COMPACT = bytes.fromhex(
    "31d2eb036a015a6083ec6c89cd83642468008b84248c0000006a025a3d57442400741a4a3d7644240074123d64442400"
    "75188b94248800000083e20142895424688b742470f7d22056528b942480000000895424440fb6851c0100003c410f87"
    "5e0100008944245431ff6a0a8f44244c6a018f44245031c0894424608944246431db3b5c2454736ec6041cff8b749d00"
    "89f8384635755c8b4c244c0fb74628d3e824078b542450845652740b0c4088041cff442460eb38837c244400742e83f9"
    "0d751fba98ec01000fa3fa731f8b4628c1e80a240774073c03731148eb0eb042ebcc8b4424643c077602b00788041cff"
    "44246443eb8ce861a5070031db3b5c245473408b44246038041c75348b44245c3c077204b007eb0a0fa3442458730340"
    "ebee8d50018954245c8b749d008b4c244c66d34e28806628f808462866d3462843ebbaff442460837c24600872ad837c"
    "244c0d740e8044244c03fe442450e913ffffff4783ff110f82fdfeffff837c244400754e89ee8dbd9501000031db89d8"
    "2401b9fe00000080fb0275044980c302e88bf2ffff88041f4380fb0376e08b5c24544b781d8b749d008a4652a8047402"
    "881fa8087403885f01a81074e5885f04ebe08b44246885c074078b74247008465283c46c61c380fa02731783fe087412"
    "807f4c0d750c8b449d00f640291c7502f9c3f8c3516a015ae8f3330000598079350775198a4125241f2c077e103c0376"
    "02b003d8253cb65000fec875f6c3"
)

PATCHED_RANK_STAGE = bytes.fromhex(
    "89f9e8ad59f8ffe984000000608d7c24248b47642b476089476431c089475c89475831f631db3b5f5473558d56403814"
    "1f754a8b575c39d6760e837f64007408ff4f64ff475cebebe8395bf8ff7306c6041f48eb2883fa077602b2070fab5758"
    "ff475cc6041ffe8b449d008b4f4c66d34828806028f808502866d3402843eba64683fe09729e31c089475c89476061c3"
)

V4_PATCHED_SWAP = bytes.fromhex(
    "5731ffa801ba001c0000b801000000740aba00e00000b8020000000841520846520fb7792866337e2821d766317e2866"
    "3179285fc2040085f675126a0158a3c474c100a3c874c100a3cc74c100e91e02000089f9e8970a0000e9d6b20700"
)
# Revision 5 (b780 hunt6): the all-star skip, right after revision 2's user-club stub (which ends with
# ``jmp 0x2BDFD4`` at 0x242CF9), in the swap block's own spare bytes:
#   0x242CFE  cmp dword ptr [ecx+0x128], 1   ; ecx = the team (loop head: mov ecx, edi)
#   0x242D05  jne 0x242D0A
#   0x242D07  pop eax                        ; drop the loop head's return address
#   0x242D08  jmp 0x242CF9                   ; -> jmp 0x2BDFD4, the loop tail (next team)
#   0x242D0A  jmp 0x13EC30                   ; the user-club test, unchanged
ALL_STAR_SKIP_VA = 0x242CFE
ALL_STAR_KIND = 1
ALL_STAR_SKIP = bytes.fromhex("83b92801000001" "7503" "58" "ebef" "e921bfefff")
PATCHED_SWAP = V4_PATCHED_SWAP + ALL_STAR_SKIP
assert SWAP_VA + len(V4_PATCHED_SWAP) == ALL_STAR_SKIP_VA and len(PATCHED_SWAP) <= len(RETAIL_SWAP)
ALL_STAR_VA = 0x2BDD1B  # the weekly loop head's user-club test, inside the pinned sort frame
RETAIL_ALL_STAR = bytes.fromhex("e8100fe8ff")      # call 0x13EC30
PATCHED_ALL_STAR = bytes.fromhex("e8de4ff8ff")     # call 0x242CFE

PANEL_VA = 0x242E40  # FUN_00242E00's empty-row branch
RETAIL_PANEL = bytes.fromhex("0f84ca000000")
PATCHED_PANEL = bytes.fromhex(
    "0f8491feffff"
)
SORT_VA = 0x2BDD31  # the native weekly pointer sort of CPU-run clubs, after the user-club skip
RETAIL_SORT = bytes.fromhex(
    "0fb6871c01000033ed4885c0896c24180f8e99000000897c241ceb038d49000fb68f1c0100003be97d65eb038d49008b"
    "54241c8b328b1caf8a46353a4335753fba010000008bcee80390f8ffd95c2430ba010000008bcbe8f38ff8ffd85c2430"
    "dfe0f6c4417518558bd68bcfe8ce5fe0ff8b4c2418518bd38bcfe8c05fe0ff0fb6971c010000453bea7ca48b6c24188b"
    "74241c0fb6871c0100004583c604483be8896c24188974241c0f8c70ffffff"
)
# Revision 3..6 (b777 dl3 .. b780 sub1): exchange sort plus release rule (preserved for legacy upgrade).
V6_PATCHED_SORT = bytes.fromhex(
    "6a13596a00e2fc31db389f1c01000076438b4424488b34878b2c9f8a46353a4535752e89f1e87a000000d91c2489e9e8"
    "70000000d81c24dfe09e761589f95389f2e8f95fe0ffff74244889eae8ee5fe0ff43ebb58b44244839d874508b34870f"
    "b646353c1077308d6c840489f1e832000000f6465201750d837d00007503d95500ddd8eb12d805480f4f00d85d00dfe0"
    "9e7704806652fcff4424488b5c2448e965ffffff6a015ae9a38ff8ff83c44c"
)
# Revision 7 (b81 #47k): sort_rate jumps to hb_sort_rate in the compactor's tail (veteran HB discount).
PATCHED_SORT = bytes.fromhex(
    "6a13596a00e2fc31db389f1c01000076438b4424488b34878b2c9f8a46353a4535752e89f1e87a000000d91c2489e9e8"
    "70000000d81c24dfe09e761589f95389f2e8f95fe0ffff74244889eae8ee5fe0ff43ebb58b44244839d8744d8b34870f"
    "b646353c1077308d6c840489f1e832000000f6465201750d837d00007503d95500ddd8eb12d805480f4f00d85d00dfe0"
    "9e7704806652fcff4424488b5c2448e965ffffffe9aa5bf8ff83c44c"
)
MARGIN_VA = 0x4F0F48  # retail .rdata float constant 0.03f, the release margin
MARGIN = 0.03
HB_AGE_STEP_VA = 0x50B63C  # retail .rdata float constant 0.08f, veteran HB sort discount per year past yp 7
HB_AGE_STEP = 0.08
HUMAN_VA = 0x2BDD2B  # the weekly auto-depth's user-club skip, inside the pinned sort frame
RETAIL_HUMAN = bytes.fromhex("0f84a3020000")
PATCHED_HUMAN = bytes.fromhex(
    "0f84c14ff8ff"
)

RETAIL_KR_SET = bytes.fromhex(
    "8a8f95010000888f960100008a8f1c01000033c084c90f861d0100008d64240039348774110fb6971c010000403bc27c"
    "efe903010000888795010000e9f8000000"
)

# Revision 6 (b780 sub1, Q64): choosing the current KR1 again leaves both returners and their locks alone. Before
# it (revisions 1..5, V5_PATCHED_KR_SET) the arm first copied KR1 into KR2, so the re-selected KR1 also became KR2
# and the second returner was lost. EBP addresses the returner bytes, which pays for the check in the 65 bytes.
PATCHED_KR_SET = bytes.fromhex(
    "608daf9501000031c08a450084c078053b348774268845010fb64d8749781c8b1c8f806352f339c17504804b520839f3"
    "75ea884d00804b5204ebe161e9f8000000"
)
V5_PATCHED_KR_SET = bytes.fromhex(
    "600fb6979501000088979601000031c03a871c01000073208b1c87806352f339d07504804b520839f3750a8887950100"
    "00804b520440ebd861e9fb000000"
)

RETAIL_PR_SET = bytes.fromhex(
    "8a8f1c01000033c084c90f86b500000039348774110fb6971c010000403bc27cefe99f000000888799010000e9940000"
    "00"
)

PATCHED_PR_SET = bytes.fromhex(
    "6031c03a871c01000073188b1487806252ef39f2750a888799010000804a521040ebe061e99c000000"
)

RETAIL_REMOVE = bytes.fromhex(
    "8b148856816224ff1fffff8a901c010000feca88901c0100000fb6d2"
)

PATCHED_REMOVE = bytes.fromhex(
    "8b1488568062251f806252e0fe881c0100000fb6901c010000"
)

# Context gates cover the native pointer-sort frame and returner/UI call ABI.
# The whole bench block is pinned by the retail/SPECIAL layout owner.
SORT_PREFIX_SHA256 = "55a6689d6bccfea9d6aadbf39c3261ae7af8614e8adf309ebff78fca3427a40e"
FALLBACK_SHA256 = "ab0cf0d699372e7996efaaf7edf988dec7ced0cfd211fcacdf7438e3923934d5"



def seat_rows(locked_rows, unlocked: int, starter: int | None = None) -> list[int]:
    """Reference model of revision 2's close_holes for one position and chain.

    ``locked_rows`` are the stored rows (0..7) of the locked players in roster
    order; ``unlocked`` is how many unlocked players share the chain. Returns
    each locked player's seated row: in row order, then roster order, a lock
    keeps its row while unlocked players can still fill the rows above it,
    otherwise it moves up. Row 7 is the shared overflow row. On the side chain
    pass ``starter``, the index of the locked player who starts the rank chain:
    he is never seated in side row 0 or 1 (he would fill two starting slots)
    and is seated after the others instead (revision 4: after every lock of
    row 7 too, so only a position of two or fewer players seats him there).

    Revision 4: on the weekly side chain of a paired position an unlocked
    rank starter is seated as a side lock at row 2. Pass him in
    ``locked_rows`` (row 2, at his roster position) and as ``starter``, and
    do not count him in ``unlocked``.
    """
    tags = [int(r) for r in locked_rows]
    if any(not 0 <= r <= 7 for r in tags) or unlocked < 0:
        raise DepthLockError("rows are 0..7 and the unlocked count is not negative")
    seated, row, left = [None] * len(tags), 0, int(unlocked)
    for a in range(9):
        for index, tag in enumerate(tags):
            if tag != a or seated[index] is not None:
                continue
            while a > row and left:
                left -= 1
                row += 1
            if index == starter and row < 2 and a < 8:
                tags[index] = 8   # revision 4: after every lock of row 7
                continue
            seated[index] = min(row, 7)
            row += 1
    return seated


@dataclass(frozen=True)
class Site:
    label: str
    va: int
    before: bytes
    after: bytes


REVISION = 7


def sites(layout: str = "retail", revision: int = REVISION) -> tuple[Site, ...]:
    """Both layouts use stride 11; SPECIAL alone uses encoded swap chains.

    Revision 1 (before b777) had six sites; revision 2 rewrites the compactor,
    rank stage and swap block in their same spans and adds the ratings-panel
    branch, which stays retail in a revision-1 image. Revision 3 (b777 dl3)
    adds the weekly sort with the release rule; it stays retail before.
    Revision 4 (b777 dl4) rewrites the compactor and rank stage again.
    Revision 5 (b780 hunt6) adds the all-star skip to the swap block's spare
    bytes and points the weekly loop head's user-club test at it; before it
    the call is retail and those bytes are the swap block's 0x90 padding.
    Revision 6 (b780 sub1) rewrites only the KR arm: re-selecting the current
    KR1 no longer copies him into KR2.
    Revision 7 (b81 #47k) adds hb_sort_rate in the compactor's reclaimed tail
    so the CPU weekly sort discounts veteran halfbacks (years pro >= 8) by
    0.08 * min(years_pro - 7, 3)."""
    if layout not in ("retail", "special"):
        raise DepthLockError("unknown depth-chart layout")
    if revision not in (1, 2, 3, 4, 5, 6, 7):
        raise DepthLockError("unknown depth-lock revision")
    v1 = revision == 1
    swap_before = bytearray(RETAIL_SWAP)
    swap_after = bytearray(V1_PATCHED_SWAP if v1 else V4_PATCHED_SWAP if revision < 5 else PATCHED_SWAP)
    swap_before[3:5] = swap_after[3:5] = bytes.fromhex("85c0" if layout == "retail" else "a801")
    values = (
        ("compactor", COMPACT_VA, RETAIL_COMPACT, V1_PATCHED_COMPACT if v1 else
         V2_PATCHED_COMPACT if revision == 2 else V3_PATCHED_COMPACT if revision == 3
         else V6_PATCHED_COMPACT if revision < 7 else PATCHED_COMPACT),
        ("weekly_rank_stage", RANK_STAGE_VA, RETAIL_RANK_STAGE,
         V1_PATCHED_RANK_STAGE if v1 else V3_PATCHED_RANK_STAGE if revision < 4
         else V6_PATCHED_RANK_STAGE if revision < 7 else PATCHED_RANK_STAGE),
        ("screen_swap", SWAP_VA, bytes(swap_before), bytes(swap_after)),
        ("screen_kr", KR_SET_VA, RETAIL_KR_SET, PATCHED_KR_SET if revision >= 6 else V5_PATCHED_KR_SET),
        ("screen_pr", PR_SET_VA, RETAIL_PR_SET, PATCHED_PR_SET),
        ("membership_remove", REMOVE_VA, RETAIL_REMOVE, PATCHED_REMOVE),
        ("ratings_panel_guard", PANEL_VA, RETAIL_PANEL, RETAIL_PANEL if v1 else PATCHED_PANEL),
        ("user_club_compact", HUMAN_VA, RETAIL_HUMAN, RETAIL_HUMAN if v1 else PATCHED_HUMAN),
        ("weekly_sort_release", SORT_VA, RETAIL_SORT,
         PATCHED_SORT if revision >= 7 else V6_PATCHED_SORT if revision >= 3 else RETAIL_SORT),
        ("weekly_all_star_skip", ALL_STAR_VA, RETAIL_ALL_STAR,
         PATCHED_ALL_STAR if revision >= 5 else RETAIL_ALL_STAR),
    )
    return tuple(Site(label, va, before, after + b"\x90" * (len(before) - len(after)))
                 for label, va, before, after in values)


def _context(payload: bytes) -> tuple[XbeImage, str]:
    from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus change words in our places; read beneath them
    payload = menu_areas.underlying_view(payload)
    from . import nfl2k5_depth_chart_rows as rows
    image = XbeImage(payload)
    # Check the complete coordinated layout, including stride, table/storage,
    # reader pointers, counts, swap test and bench arm. Accepting either bench
    # arm in isolation would silently accept a partial SPECIAL install.
    rows_state = rows.status(payload)
    if rows_state == "foreign":
        raise DepthLockError("unknown or mixed retail/SPECIAL depth-chart layout")
    layout = "special" if rows_state in ("applied", "previous") else "retail"  # previous: an older SPECIAL role table
    frame = bytearray(image.read(0x2BDCF0, 0xF0))
    # b81 stream-franchise I07: the Front Office owner's exact jump at the auto-depth's first instruction (its
    # locked-starter pre-pass, which then runs these six retail bytes) is judged as the retail bytes it displaced.
    from . import nfl2k5_front_office_delegation as front_office
    entry = front_office.depth_site(payload)
    if entry is not None and bytes(frame[:len(entry[2])]) == entry[2]:
        frame[:len(entry[1])] = entry[1]
    at = HUMAN_VA - 0x2BDCF0
    if frame[at:at + len(PATCHED_HUMAN)] == PATCHED_HUMAN:
        frame[at:at + len(RETAIL_HUMAN)] = RETAIL_HUMAN  # revision 2 owns this one branch
    at = SORT_VA - 0x2BDCF0
    padded_sort = PATCHED_SORT + b"\x90" * (len(RETAIL_SORT) - len(PATCHED_SORT))
    if bytes(frame[at:at + len(RETAIL_SORT)]) in (padded_sort, V6_PATCHED_SORT):
        frame[at:at + len(RETAIL_SORT)] = RETAIL_SORT  # revision 3..7 owns the sort body
    at = ALL_STAR_VA - 0x2BDCF0
    if frame[at:at + len(PATCHED_ALL_STAR)] in (PATCHED_ALL_STAR, returners.all_star_call_bytes()):
        # revision 5 points the loop head's user-club call at its skip, or the returner fix (b780 st1, applied
        # first in every build) already points it at the same skip in its own site
        frame[at:at + len(RETAIL_ALL_STAR)] = RETAIL_ALL_STAR
    if image.read(MARGIN_VA, 4) != struct.pack("<f", MARGIN):
        raise DepthLockError("unknown release margin constant")
    msec = image.section(MARGIN_VA, 4)
    if msec is None or msec.name != ".rdata":
        raise DepthLockError("expected the retail .rdata margin constant")
    if image.read(HB_AGE_STEP_VA, 4) != struct.pack("<f", HB_AGE_STEP):
        raise DepthLockError("unknown veteran halfback sort step constant")
    hsec = image.section(HB_AGE_STEP_VA, 4)
    if hsec is None or hsec.name != ".rdata":
        raise DepthLockError("expected the retail .rdata veteran halfback sort step constant")
    if hashlib.sha256(bytes(frame)).hexdigest() != SORT_PREFIX_SHA256:
        raise DepthLockError("unknown native weekly pointer-sort frame")
    if hashlib.sha256(image.read(0x242BB0, 0x4A)).hexdigest() != FALLBACK_SHA256:
        raise DepthLockError("unknown returner fallback ABI")
    if image.read(returners.SITE_VA, returners.SITE_SIZE) not in (
            returners.RETAIL_SITE, returners.site_bytes(), returners.site_bytes(v2=True)):  # b780 st1: v2 = no injury test
        raise DepthLockError("unknown returner selection loop")
    for site in sites(layout):
        section = image.section(site.va, len(site.before))
        if section is None or section.name != ".text" or section.flags != 0x16:
            raise DepthLockError("expected retail read-only text mapping")
    return image, layout


def read_any(payload: bytes) -> dict[str, object]:
    """Describe complete retail/applied/foreign states; partial installs refuse."""
    try:
        image, layout = _context(payload)
        states = {}
        for site in sites(layout):
            got = image.read(site.va, len(site.before))
            states[site.label] = ("retail" if got == site.before else
                                  "applied" if got == site.after else
                                  "returner_fix" if _returner_all_star(site, got) else "foreign")
        # b780 st1: a loop head already sent to the returner fix's all-star skip counts as this site in every state
        unique = {v for v in states.values() if v != "returner_fix"}
        state = next(iter(unique)) if len(unique) == 1 else "foreign"
        legacy = None
        if state == "foreign":
            for old in (6, 5, 4, 3, 2, 1):
                if all(image.read(site.va, len(site.after)) == site.after
                       or _returner_all_star(site, image.read(site.va, len(site.after)))
                       for site in sites(layout, old)):
                    # A complete revision-6 (cb688cea9 / b81), revision-4/-5 (v0.6..v0.9),
                    # revision-3/-2 (b777 release candidates) or revision-1 (b775/b776)
                    # install: upgrade in place.
                    state, legacy = "legacy", old
                    break
        return {"status": state, "sites": states, "stride": modern.SLOTS_PER_UNIT,
                "layout": layout, "revision": REVISION if state == "applied" else legacy}
    except (ValueError, struct.error, IndexError) as exc:
        return {"status": "foreign", "reason": str(exc)}


def _returner_all_star(site: Site, got: bytes) -> bool:
    """b780 st1: the returner fix owns the weekly loop head's call (0x2BDD1B) and sends it to the same all-star
    skip from its own site; depth locks then leaves the call alone (its 0x242CFE skip stays for builds without
    the returner fix)."""
    return site.label == "weekly_all_star_skip" and got == returners.all_star_call_bytes()


def status(payload: bytes) -> str:
    return str(read_any(payload)["status"])


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Pure and idempotent; caller writes an output copy using binary I/O."""
    state = read_any(payload)
    if state["status"] == "foreign":
        raise DepthLockError(f"depth locks are foreign; refusing: {state}")
    if state["status"] == "applied":
        return payload, {"status": "applied", "already_applied": True,
                         "changed_bytes": 0, "edits": [], "sections_repinned": []}
    image, layout = _context(payload)
    buf = bytearray(payload)
    sections = _sections(payload)
    touched, edits = set(), []
    for site in sites(layout):
        off = image.offset(site.va, len(site.before))
        if buf[off:off + len(site.after)] == site.after:
            continue  # a revision-1 upgrade keeps its unchanged sites
        if _returner_all_star(site, bytes(buf[off:off + len(site.after)])):
            continue  # b780 st1: the returner fix's call already reaches the all-star skip
        buf[off:off + len(site.after)] = site.after
        touched.add(_section_for_offset(sections, off).index)
        edits.append({"label": site.label, "va": hex(site.va),
                      "file_offset": hex(off), "size": len(site.after)})
    for section in sections:
        if section.index in touched:
            off = section.header_offset + 36
            buf[off:off + 20] = section_digest(bytes(buf), section)
    patched = bytes(buf)
    if status(patched) != "applied":
        raise DepthLockError("depth locks post-apply verification failed")
    return patched, {"status": "applied", "already_applied": False, "edits": edits,
                     "revision": REVISION, "upgraded_from": state["revision"] if state["status"] == "legacy" else None,
                     "changed_bytes": sum(a != b for a, b in zip(payload, patched)),
                     "sections_repinned": sorted(touched), "stride": modern.SLOTS_PER_UNIT,
                     "layout": layout,
                     "lock_offset": hex(LOCK_OFFSET), "lock_bits": dict(LOCK_BITS),
                     "new_caves": [], "runtime_globals": [], "runtime_witnessed": False}
