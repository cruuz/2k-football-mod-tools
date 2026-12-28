"""Keep the halftime and postgame shows and the replay system from using the show block at the same time.

Report (b81 played wild card witness, 2026-11-24): NYG at GB, CPU against CPU, 1-minute quarters, modern overtime.
After Green Bay's overtime touchdown the game stopped (bugcheck 0x1E, access violation at EIP 0x4865C writing
address 4): a NULL write inside the retail heap creator 0x48640.

The trigger (traced with breakpoints, b81 ot-crash w9j): with the 2025 overtime rules (nfl2k5_overtime,
``postseason_no_ties``) a playoff overtime period that ends with the trailing team on its first possession goes on into
another period. The retail period-end presentation does not know that rule: with the scores different in overtime it
runs the presentation command 0x1F7DF0 case 9 and loads the POSTGAME show, which then stays loaded (holding the block)
while the game plays the extra period. When the game really ends the postgame show is loaded a second time, 0xF6070
finds the block taken, and the loader builds its heap at address 0.

The show block (retail code throughout)
---------------------------------------
At boot 0xF5FE0 allocates one 0x148000-byte block ([0xB9E230]) and registers it as a free zone ([0xB9E234] = 1).
Two users take it with 0xF6070 and give it back with 0xF60A0:

* the show loader 0xDA4D0 (``halftime.iff`` from 0x9F8FC; ``postgame.iff`` from the presentation command 0x1F7DF0,
  case 9) builds a heap on the block (0xDA52D calls 0x48640) and loads two contexts into it; the show task
  (0xDB0F0, then 0xDA5D0 every frame) waits for both contexts (0xB73B04 = 2), starts the show and runs it to its end;
  the release 0xDA5A0 unloads them and gives the block back;
* the replay system 0x83F10 splits the block into two zones (0x83330 registers each with 0x12EF00); its release 0x83F70
  gives it back.

0xF6070 returns 0 when the block is taken (or missing). Neither user checks:

* the show loader then builds its heap at address 0: the crash above;
* the replay system registers a zone at address 0xA4000 (half the block's size), inside the game's code.

What this owner changes (in place: each routine within its own extent and alignment padding; no cave, no allocation)
---------------------------------------------------------------------------------------------------------------------
* 0xDA4D0: without a block the loader returns before the heap and the contexts; with one it records it first
  (0xB72ED0, which retail writes only here and never reads). So 0xB72ED0 says whether a show holds the block, also when
  a second load is skipped while the first show is still loaded (it keeps that show's block). The "show under way"
  flag 0xB72E80 is set before the take (retail sets it at the end), so a skipped show still counts as under way: the
  postgame presentation waits for it (script command 35, 0xDAD20; w10d stood on the stadium shot without it), and the
  release clears it.
* 0xDA5D0: the show task is done at once when the show holds no block, and it sets the halftime-done flag 0xB72C30
  (which the halftime show itself sets at its end through 0xCED30, and which game state 9 waits on at 0x158D33; the
  next game's setup clears it, 0xCE820). Without this a skipped show's task ran on whatever the previous show left
  (forced-flag witness w10a: the postgame presentation stood nine minutes before the end-of-game menu), and a skipped
  halftime show left halftime waiting for good (w10b, first guard: the referee shot until a button press did nothing).
  Room: the three identical exits share one (retail repeats ``mov eax, 1 / pop esi / ret``) and three ``mov [x], imm``
  stores go through EAX, which is free there.
* 0xDA5A0: the show is marked over first, then the contexts are unloaded and the block given back only when this show
  holds it, and 0xB72ED0 is cleared; a skipped or repeated release never gives away a block someone else holds.
  Then every pop-up is removed at once (0x8A480), because the show's own pop-ups lie in the file that just went: the
  release of the pregame show (0x125CD0) ends the same way in the game of 2004. There the show's pop-ups had no way out
  of their own and were gone the moment they were closed; the ESPN pop-ups fade for a quarter of a second, and one that
  was still fading was drawn from freed memory (test game Chiefs at Bills, 2026-12-24: bugcheck 0x1E, EIP 0x1BC7DD, at
  the third quarter's kickoff). Every way out of the show comes through here: halftime over, skipped or simulated
  (0x9F8C0), the end of the game (0x6E8D0), quitting (0xDAD00) and a further overtime period (0x9F940). Room: the jump to
  0x8A480 takes the five bytes of padding between the loader and the release, and the second name's address is made
  from the first's (they differ in one byte).
* Not changed: presentation command 14's case 9 still loads the postgame show at a continued overtime period end, as
  retail does, so the show plays between the overtime periods. Suppressing it there left the presentation without a
  show at the continued period end or at the real end (b81 ot-crash w10i, w10l: still screens of five to six minutes).
* 0x9F940 (start period ECX; 0xB8B30 jumps here for each further overtime period): when a show still holds the block
  (0xB72ED0, set only by the loader above), it is released first through 0xDA5A0, so play never runs with the block
  taken. Retail never starts a period with a show loaded (the halftime show ends before the third quarter); a
  continued overtime period end's postgame show stayed loaded into play, and over several continued periods the
  game crashed at a later period end (b81 ot-crash w12b: bugcheck 0x1E at 0x30C43 at the end of the third overtime
  period, after a second postgame load had found the block taken). Every continued period end and the real end now
  load their postgame show into a free block. Room: ``cmp esi, 1`` before the ``pop esi`` becomes ``dec esi`` and
  ``mov ecx, 0x100`` becomes ``xor ecx, ecx / mov ch, 1``; the routine fills its extent and padding exactly.
* 0xB8B30 (the event 0x16, "quarter over", b82 LIST 1616): it counts only while the game state is 0x15, the one that
  0xB8A00 enters at the end of a quarter and that waits for it. The event has three senders: the limit of 100.2 game
  seconds that 0xB8A00 sets, the referee scene's script (command 2, 0x1F7E09) and the skip check 0x158CE0, and only the
  last one asks for the state. When the limit ran out first, the scene sent its own event into the next quarter: in the
  second it began the halftime show in the middle of a play call (kind of play and clock 0, state still 0xB: an empty
  field for good), in the fourth, with the scores equal, overtime. Seen in a MyCareer game at 8x, 2026-12-26; a slow
  disc drive can do the same at normal speed. The old second-quarter branch asked for state 9 (halftime) and did the
  rest for any other; nothing enters 0x15 in the second quarter, so its entry is the plain way out now. Room: that
  branch's 14 bytes. nfl2k5_overtime's part of the routine (0xB8B68) is not touched.
* 0x83F10: the replay system marks itself active (0xB60A90, read only by its two releases) only once it got the
  block; without it, it registers no zone, and its release (0x83F70) gives nothing back. With no free block it also
  leaves replay channel 0 alone (b81 review D5): retail stops the channel and clears bit 0 of 0xB607F0 before the
  take, and only the release sets the bit again, which a setup without the block never reaches. Room: ``mov
  [0xB60A90], 1`` becomes ``inc [0xB60A90]`` (it is 0 there; the release writes 0); the routine fills its extent.

A sixth site, for a second retail crash path (b81 test games, 2026-12-23: one halt in about 1,300 full computer games, a
fumble at 30 updates a second; bugcheck 0x0A, access violation at EIP 0x2DF660). 0x2DFE10 starts a man for a loose ball.
When the ball cannot be played it asks for another state and returns without setting his state's +0xD0, which still holds
what the state before left there (a float or a count). In the same frame a team mate who asks who is nearer (0x1B0320)
gets his time to the ball from 0x2DF640, which reads through that field.

* 0x2DFE4B: that exit points the field at an address whose +0xC is infinity (the constant in 0x2DF640's own "no" answer),
  so the man counts as never at the ball. Room: the 0x50 zero bytes of the request are written by one ``rep stosd``.

A seventh site, for a third retail crash path (b82, MyCareer test games of 2026-12-26: MyPlayer on the bench at the end of the
first quarter; bugcheck 0x1E, access violation at EIP 0x899B4 reading address 0x38). Script command 82 (0x89930) gives the
eyes to a team mate of the man a controller steers and does not ask whether there is one.

* 0x899B4: without such a man the scene's command leaves by its own way out (0x89A83), as it does for a side without men. Room:
  the walk to the first man who takes part was written out twice; it is one loop now.

With the block free, every path makes the same writes and calls as retail (Unicorn-checked).
"""
from __future__ import annotations

import hashlib

from . import nfl2k5_rdata_sites as rdata

OWNER = "nfl2k5_show_block_guard"
BUILD_CAPTION = "Halftime and postgame show memory guard"
HELP_TEXT = ("Load the halftime or postgame show only when its memory is free, release a show still loaded when a "
             "period starts, and keep instant replays out of the show's memory. Prevents the crash at the end of a "
             "playoff game whose overtime went on into further periods, and a rare crash while players chase a "
             "loose ball or while nobody is steered by a controller at the end of a quarter; a quarter ends once. Retail crash paths: no allocation.")

SHOW_BLOCK, SHOW_BLOCK_FREE = 0x00B9E230, 0x00B9E234
SHOW_HELD = 0x00B72ED0          # the block the show holds (0 = none); retail writes it only in the loader
SHOW_ACTIVE = 0x00B72E80        # 1 while a show is loaded
REPLAY_ACTIVE = 0x00B60A90      # 1 while the replay system holds the block
LOADER_VA, RELEASE_VA, TASK_VA, REPLAY_VA = 0x000DA4D0, 0x000DA5A0, 0x000DA5D0, 0x00083F10
LOOSE_BALL_VA = 0x002DFE4B      # in 0x2DFE10 (a man starts for a loose ball): the exit when it cannot be played
TIME_TO_BALL_VA = 0x002DF640    # reads [state+0xD0]+0xC for every man in that state
POPUPS_END_VA = 0x0008A480      # removes both pop-ups at once; the pregame show's release ends with it (0x125D01)
QUARTER_OVER_VA = 0x000B8B30    # called only from the clock tick (0x55C13) for the event 0x16, "quarter over"
QUARTER_OVER_TABLE_VA = 0x000B8B84
SCENE_EYES_VA = 0x000899B4      # in 0x89930 (script command 82): from the man a controller steers to his side's first man
PERIOD_VA = 0x0009F940          # start period ECX (0xB8B30 jumps here for each further overtime period)
TAKE_VA, GIVE_VA, SIZE_VA = 0x000F6070, 0x000F60A0, 0x000F6060

# Exact retail bytes over each routine's whole extent, its alignment padding included; the new bytes are assembled at
# the same address (GNU as --32, linked there) and padded with the same 0x90.
SITES = (
    ("show loader: no heap and no contexts without the show block", LOADER_VA,
        bytes.fromhex(
            "5733ff3bcf893df03ab700893de82eb700890dec3ab700893df43ab700893db03bb700750fe846be0300e8f18ffaffe81c95fa"
            "ff56e856bb01008bf0e85fbb01008d480383e1fca3d02eb7008d919c0000002bc203c650890dd42eb700e80ee1f6ff393dec3a"
            "b700893d043bb7005eba348de6007505ba508de600a1d42eb7005768409c0d005068882eb700b9208de600e8ea99f6ff8b0dd4"
            "2eb7008b1574bea8005768409c0d005168ac2eb700b96c8de600e8c899f6ffc705802eb700010000005fc39090909090909090"
            "90909090"),
        bytes.fromhex(
            "5731ff39f9893df03ab700893de82eb700890dec3ab700893df43ab700893db03bb700c705802eb70001000000750fe83cbe0300"
            "e8e78ffaffe81295faff56e84cbb010089c6e855bb010085c07479a3d02eb7008d480383e1fc8d919c00000029d001f050890dd4"
            "2eb700e800e1f6ff393dec3ab700893d043bb7005eba348de6007505ba508de600a1d42eb7005768409c0d005068882eb700b920"
            "8de600e8dc99f6ff8b0dd42eb7008b1574bea8005768409c0d005168ac2eb700b96c8de600e8ba99f6ff5fc35e5fc3e9e0fefaff")),
    ("show release: unload and give back only a block the show holds, and end every pop-up with it", RELEASE_VA,
        bytes.fromhex(
            "b96c8de600e8468df6ffb9208de600e83c8df6ffe8e7ba0100e8a29cfaffc705802eb70000000000c390909090909090"),
        bytes.fromhex(
            "31c0a3802eb7008705d02eb70085c07418b96c8de60051e8348df6ff59b120e82c8df6ffe8d7ba0100e8929cfaffebcb")),
    ("show task: done at once when no show was loaded (and the halftime with it)", TASK_VA,
        bytes.fromhex(
            "a1f03ab7005633f683f8028935e42eb7000f8425010000833d043bb700020f850b0100002bc60f84df000000480f85d100000033"
            "c9e84663f9ff85c00f84c200000068888de600ba4d524b5333c9c705f03ab70002000000c705842eb70001000000e8a9a3f6ff3b"
            "c6a3d03ab70074248bc8e8e96e07008bc8e8d245f5ff518b0dd03ab700d91c24e8d36e07008bc8e8ac49f5ff68b48de600ba4d52"
            "4b5333c9e86ba3f6ff3bc6a3083bb70074338bc8e8ab6e0700834808018b0d083bb700e89c6e07008bc8e88545f5ff518b0d083b"
            "b700d91c24e8866e07008bc8e85f49f5ffe8ea17180068fc3ab70068f83ab700b8003bb700e816f5ffffb904000000e8dcb0f8ff"
            "b8010000005ec333c9c705f03ab70001000000e83462f9ff8935d03ab7008935083bb700b8010000005ec38935d03ab700b80100"
            "00005ec3e81f02f8ff518b0dd03ab700d91c24e8106e07008bc8e80949f5ff85c075a95ec3909090"),
        bytes.fromhex(
            "833dd02eb70000750dc705302cb7000100000031c0c3a1f03ab7005631f683f8028935e42eb7000f8411010000833d043bb70002"
            "0f85fc00000029f00f84d9000000480f85cb00000031c9e83063f9ff85c00f84bc00000068888de600ba4d524b5331c96a0258a3"
            "f03ab70048a3842eb700e899a3f6ff39f0a3d03ab700742489c1e8d96e070089c1e8c245f5ff518b0dd03ab700d91c24e8c36e07"
            "0089c1e89c49f5ff68b48de600ba4d524b5331c9e85ba3f6ff39f0a3083bb700743389c1e89b6e0700834808018b0d083bb700e8"
            "8c6e070089c1e87545f5ff518b0d083bb700d91c24e8766e070089c1e84f49f5ffe8da17180068fc3ab70068f83ab700b8003bb7"
            "00e806f5ffffb904000000e8ccb0f8ffb8010000005ec331c940a3f03ab700e82862f9ff8935d03ab7008935083bb700ebde8935"
            "d03ab700ebd6e81d02f8ff518b0dd03ab700d91c24e80e6e070089c1e80749f5ff85c075b75ec390")),
    ("period start: release a show still loaded (a continued overtime period end's postgame show)", PERIOD_VA,
        bytes.fromhex(
            "568bf1e8f8d9feffe8a33bfeff8bcee8bc8f01008bcee875f512008bcee8de9afeff8bcee8a738130083fe015e7405e80c0e0600"
            "b900010000e80226130033c9e94bf302009090909090909090909090"),
        bytes.fromhex(
            "5689cee8f8d9feffe8a33bfeff833dd02eb700007405e845ac030089f1e8ae8f010089f1e867f5120089f1e8d09afeff89f1e899"
            "3813004e5e7405e8000e060031c9b501e8f725130031c9e940f30200")),
    ("replay system: no zones and no later give-back without the show block", REPLAY_VA,
        bytes.fromhex(
            "f605f008b60001754d56c705900ab60001000000e8372107008bf032c9d1fee86cf5ffff8325f007b600fee830210700568bd0"
            "32c9a3b807b600e8e1f3ffffa1b807b6008d143056b1018915bc07b600e8cbf3ffff5ec3909090909090909090"),
        bytes.fromhex(
            "f605f008b60001755656833d34e2b90000744be83821070089c630c9d1fee86df5ffff8325f007b600fee83121070085c0742bff"
            "05900ab6005689c230c9a3b807b600e8d8f3ffffa1b807b6008d143056b1018915bc07b600e8c2f3ffff5ec3")),
    ("loose ball: a man who cannot play it counts as never there", LOOSE_BALL_VA,
        bytes.fromhex("8974245089742454b9120000008d7424508d7c24588d442450f3a5"),
        bytes.fromhex("8d7c24506a1459f3ab8b4310c780d000000061f62d008d44245090")),
    ("quarter over: counts once, in the state that waits for it", QUARTER_OVER_VA,
        bytes.fromhex("a1c402e6008d48ff83f903772bff248d848b0b00833db802e600097435e99e6dfeff"),
        bytes.fromhex("833db802e600157549a1c402e6008d48ff83f9037722ff248d848b0b009090909090")),
    ("scene eyes: a scene leaves when no man is steered by a controller", SCENE_EYES_VA,
        bytes.fromhex(
            "8b76388b560485d20f84c10000008b424885c074198b523485d20f84af0000008b424885c074078b523485d275f285d20f84"
            "990000008d9b00000000"),
        bytes.fromhex(
            "85f60f84c70000008b76388b560485d20f84b90000008b424885c0741f8b5234ebec90909090909090909090909090909090"
            "90909090909090909090")),
    ("quarter over: the second quarter's entry of its table is the way out", QUARTER_OVER_TABLE_VA + 4,
        bytes.fromhex("448b0b00"), bytes.fromhex("828b0b00")),
)

# Pins for the unchanged routines the three sites rely on: the block's size, take and give, the zone registry, the
# heap creator, the replay zone setup and release, and the halftime zone release the show release calls.
GUARDS = (
    (SIZE_VA, 0x0F, "the block's size: 0x148000 while it exists"),
    (TAKE_VA, 0x2F, "take: 0 when the block is missing or taken"),
    (GIVE_VA, 0x23, "give back: registers the block again only when it is taken"),
    (0x12EF00, 0x121, "zone registry: register"),
    (0x12F030, 0x33, "zone registry: unregister by id"),
    (0x48640, 0x59, "heap creator (head; nfl2k5_resource_load_guard owns its tail)"),
    (0x83330, 0x2C, "replay zone setup"),
    (0x83F70, 0x3F, "replay release: only while 0xB60A90 is set"),
    (0x84260, 0x0F, "halftime zone release"),
    (0x89930, 0x84, "a scene takes the eyes (head: the search for the steered man)"),
    (0x899F0, 0x9A, "a scene takes the eyes (the choice and the way out)"),
    (POPUPS_END_VA, 0x29, "remove every pop-up at once"),
    (0x2DFE10, 0x3B, "start for a loose ball (head)"),
    (0x2DFE66, 0x1E, "start for a loose ball: the request and the way out"),
    (TIME_TO_BALL_VA, 0x37, "time to the ball: reads through the state's +0xD0; holds the infinity"),
)
GUARD_SHA256 = {
    SIZE_VA: "c7a01fefe37c4a768170b153f6a8deb7f22863cd879f93a72ba98033bd01987d",
    TAKE_VA: "8e9f1cbebbda53091fa676ff4cc4cff9e29589d8699334f2ca198fcbcf58b4a6",
    GIVE_VA: "c91cf77c7211c13aba9126b552d0e0abd4798e937eba8d91b3b7d4dba2a8067f",
    0x12EF00: "71467359aac02f5866d520c9a59f14118f720b1261a1777f2700f42093dd2509",
    0x12F030: "9bd2ea5c15daa9e1b1021a5b6e69a280a807371cbbfb03c22fce41bed77f512f",
    0x48640: "e95c30014d731a42503447ffef9393f01c078727b825a5681e515e0f7b89351a",
    0x83330: "17592f38dff0ce66b14ec0542e60a82cd89a2e692f2afe4b907667d4cfd97cd5",
    0x83F70: "a6e87732dca7080e5bf051aee93290cd87e208e1b101c9474b63337ae5ce5d43",
    0x84260: "1d96c9335eb683bf2c052774afcd3bd163d70dbb4a39547cf2f58b3aeb4f8229",
    0x89930: "47b9cccc69a1c67ddbcaa3842d7a5293ccb8c117acd7e8e5609120e0ea0773ae",
    0x899F0: "7ea41002f505a9d219bf5510e369843a8d44251f91a17c7ed6053bd17e051bd0",
    POPUPS_END_VA: "ed196651271a48b06d7c98817b42182f28c43c06a26d1e3b645e5b54d110a158",
    0x2DFE10: "8961286e707d1680fc4e789c0e3cf9c64cf63563a882ff44c55c6541acc6e9a9",
    0x2DFE66: "139619152fec2670731d073971742dff0924ac17393adba733a201588b5ba253",
    TIME_TO_BALL_VA: "a7f299b4534a78c17e06a61d10e91288ffe1f3ed929f17d36d5d4112590d5254",
}


def _guards_hold(payload: bytes) -> bool:
    for va, size, _what in GUARDS:
        off = rdata.offset_of(payload, va)
        if hashlib.sha256(payload[off:off + size]).hexdigest() != GUARD_SHA256[va]:
            return False
    return True


def status(payload: bytes) -> str:
    """'retail', 'applied' or 'foreign' (the sites or the routines they rely on are not the expected bytes)."""
    try:
        if not _guards_hold(payload):
            return "foreign"
        return rdata.status(payload, SITES)
    except (ValueError, TypeError):
        return "foreign"


def verify(payload: bytes) -> dict:
    state = status(payload)
    if state != "applied":
        raise rdata.RdataSiteError(f"The show block guard is {state}, not applied")
    return dict(status=state, sites=[row[0] for row in SITES], file_growth=0, runtime_witnessed=False)


def apply(payload: bytes):
    state = status(payload)
    if state not in ("retail", "applied"):
        raise rdata.RdataSiteError("The show block guard's routines are foreign or mixed")
    result, receipt = rdata.apply(payload, SITES, BUILD_CAPTION)
    return result, {**receipt, **verify(result), "owner": OWNER,
                    "reservations": [dict(owner=OWNER, start=hex(va), end=hex(va + len(before)), size=len(before),
                                          basis="pinned live function extent; not a cave")
                                     for _, va, before, _ in SITES]}
