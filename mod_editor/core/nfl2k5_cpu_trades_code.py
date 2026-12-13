"""Relocatable pages of the CPU trades owner (beta 81, owner nfl2k5_cpu_trades): trades between computer clubs at every
position but QB, K and P, a player for a draft pick (tools/cpu_trades/trades.c says exactly which).

Two pages: code at 0x0000 (0xCC after the last byte of code up to 0x1CD0), the CPUTRDv1 settings record at +0x1CD0, the
counters at +0x1CF0 (u32 each, COUNTER_NAMES, at most 44), the ring cursor at +0x1DA0 (events ever written; slot = n % 32),
the ring rows the current call wrote at +0x1DA4 (at most 32 a call; more are counted as events_dropped, never written),
six words at +0x1DA8 (our records during a pending scan), the clubs in our records or a trade this call at +0x1DC0, the
phase record at +0x1DC4 (b81 trades-ledger: PHASE, the trade groups per club this phase; RAM only) and the ring at
+0x1E00 (32 events of RING_EVENT, 16 bytes). Only the settings record is non-zero in the file. The revisions before
trades-ledger (code to 0x1C00, 48 events, no phase record) are frozen in nfl2k5_cpu_trades_code_b81_36 and _b81_46b.
Two whole 5-byte calls enter the code: 0x2BC96C, the native trade pass 0x2BC960's call of its pending scan 0x2BC900,
and 0x2BB296, the trade story writer's value line (HOOKS). The template, relocations and labels are generated from
tools/cpu_trades by build.py; the pick word is in nfl2k5_trade_picks.

The trades-ledger revision's rules that readers of the pages mirror (the season observer, the image tests): the
package seats a seller keeps at FS and HB (PACKAGE_SEAT_POOLS, TR4), a losing club's seated WR below q75 sold at any
age (REBUILD_SELLS_WR_BELOW_Q75, TR1 A), make-room releases that never take a star-tagged man (RELEASE_KEEPS_STAR_TAG,
TR11) or a man out 1 or 2 weeks (RELEASE_KEEPS_SHORT_INJURED, TR15), and the draw hash started from the game's generator word (DRAW_RNG, TR9: the word
of 0x48B50's state at its current index, read at a round's start), so the draws are per franchise and session as the
native trades are, and the same as each other from the same state.
"""
from __future__ import annotations

import struct

PAGE_SIZE = 0x2000
STATE_VA = 0x153E000
CODE_LIMIT = 0x1CD0
SETTINGS_OFFSET = 0x1CD0
SETTINGS = struct.Struct("<8sIIIIII")            # magic, mode, stages, flags, p8_ppm, p7_ppm, reserved
MAGIC = b"CPUTRDv1"
COUNTERS_OFFSET = 0x000                          # on pure-data page STATE_VA (0x153E000)
COUNTERS_LIMIT = 44
RING_CURSOR = 0x0B0
CALL_EVENTS = 0x0B4                              # ring rows the current call wrote (at most RING_COUNT)
CURRENT = 0x0B8                                  # six words: the records of ours during a pending scan (RAM only)
ROUND_MASK = 0x0D0                               # clubs in a record of ours or a trade this call: out of round 2 (S8)
PHASE = 0x0D4                                    # trades-ledger: key, seen cursor, last row's two words, 32 group counts
PHASE_SIZE = 0x30
RING_OFFSET = 0x110
RING_COUNT = 32
# year, stage, week, buyer, seller, pool, result, player index, pick word, rating, buyer's percentile, q25, flags
RING_EVENT = struct.Struct("<HBBBBBBHHBBBB")
STAGE_SEASON, STAGE_PRESEASON, STAGE_REBUILD = 1, 2, 4
STAGE_MASK = 7
FLAG_SHADOW = 1
MODE_REALISTIC = 1
# (site, retail bytes, label): the pending-scan call of the native trade pass, and the story writer's value line (S7)
HOOKS = ((0x2BC96C, bytes.fromhex("e88fffffff"), "trade_entry"),         # call 0x2BC900 (retail and every b81 build)
         (0x2BB296, bytes.fromhex("3de8030000"), "story_entry"))         # cmp eax, 0x3e8 in 0x2BB200
HOOK = HOOKS[0]
PENDING_SCAN = 0x2BC900
DECISION = 9
RESULT_KEPT, RESULT_POSTED, RESULT_WOULD, RESULT_NO_PICK = 0, 1, 2, 3
RESULT_REFUSED, RESULT_NO_SLOT, RESULT_CAPPED, RESULT_CANCELLED, RESULT_NO_RELEASE = 4, 5, 6, 7, 8
RESULT_EXECUTED, RESULT_GONE = 1, 0                # rows written after the pending scan (flag F_AFTER)
F_REBUILD, F_RELEASE, F_DEPTH, F_ROUND2, F_AFTER = 1, 2, 4, 8, 0x40
MAX_POSTS = 6
LOAD_LIMIT = 3
PICKS_PAID_LIMIT = 3
POSITION_NAMES = ("QB", "K", "P", "WR", "CB", "FS", "SS", "HB", "FB", "TE", "OLB", "ILB", "C", "G", "T", "DT", "DE")
PACKAGE_SEAT_POOLS = (5, 7)                      # TR4: FS and HB keep one more seat (the dime, the two-back set)
RELEASE_KEEPS_STAR_TAG = True                    # TR11
RELEASE_KEEPS_SHORT_INJURED = True               # TR15: never a man out 1 or 2 weeks; the lowest healthy rating
REBUILD_SELLS_WR_BELOW_Q75 = True                # TR1 A: a losing club's seated WR below q75, at any age
DRAW_RNG = 0xE5FCA0                              # TR9: 0x48B50's state (index, lag index, 55 x 8 bytes)


def _whole(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"The CPU trades {name} must be a whole number from {low} to {high}")
    return value


def settings_record(stages: int, *, shadow: bool = False, p8_ppm: int, p7_ppm: int) -> bytes:
    """The 32-byte settings record (mode 1 = realistic)."""
    _whole(stages, 1, STAGE_MASK, "stage set")
    _whole(p8_ppm, 0, 1_000_000, "in-season chance")
    _whole(p7_ppm, 0, 1_000_000, "preseason chance")
    if type(shadow) is not bool:
        raise ValueError("The CPU trades shadow flag must be True or False")
    return SETTINGS.pack(MAGIC, MODE_REALISTIC, stages, FLAG_SHADOW if shadow else 0, p8_ppm, p7_ppm, 0)


def parse_settings(record: bytes) -> dict:
    magic, mode, stages, flags, p8, p7, reserved = SETTINGS.unpack(bytes(record[:SETTINGS.size]))
    if magic != MAGIC or mode != MODE_REALISTIC or not 1 <= stages <= STAGE_MASK or flags not in (0, FLAG_SHADOW) \
            or reserved or p8 > 1_000_000 or p7 > 1_000_000:
        raise ValueError("Unknown CPU trades settings record")
    return {"stages": stages, "shadow": bool(flags & FLAG_SHADOW), "p8_ppm": p8, "p7_ppm": p7}


def counters(page: bytes) -> dict:
    """The counters of a page image (RAM or file) by name."""
    return {name: struct.unpack_from("<I", page, COUNTERS_OFFSET + 4 * k)[0] for k, name in enumerate(COUNTER_NAMES)}


def events(page: bytes, since: int = 0) -> list:
    """Ring rows written from event number `since` to the cursor (at most the last RING_COUNT), as dicts."""
    cursor = struct.unpack_from("<I", page, RING_CURSOR)[0]
    names = ("year", "stage", "week", "buyer", "seller", "position", "result", "player", "word", "rating", "pct",
             "q25", "flags")
    return [dict(zip(names, RING_EVENT.unpack_from(page, RING_OFFSET + RING_EVENT.size * (n % RING_COUNT))), n=n)
            for n in range(max(since, cursor - RING_COUNT), cursor)]


def phase(page: bytes) -> dict:
    """The phase record of a page image (RAM): the (year index, stage) counted (None: none yet), the ledger cursor its
    count reaches, the last counted row's first two words and the trade groups per club this phase."""
    key, seen, word, player = struct.unpack_from("<4I", page, PHASE)
    return {"phase": None if not key else ((key - 1) >> 4, (key - 1) & 15), "seen": seen, "last": (word, player),
            "groups": list(page[PHASE + 16:PHASE + 48])}


def _set32(page, offset, value):
    struct.pack_into("<I", page, offset, value & 0xFFFFFFFF)


def page_bytes(va: int, settings: bytes, *, state_va: int = STATE_VA) -> bytes:
    """The whole 0x2000-byte image linked for `va` (with mutable state on `state_va`) and the 32-byte settings record."""
    _whole(va, 0x1000, 0xFFFFFFFF - PAGE_SIZE + 1, "page address")
    if va % 0x1000:
        raise ValueError("The CPU trades page address must be on a page boundary")
    parse_settings(settings)
    page = bytearray(_TEMPLATE)
    for offset, relative, family, addend in _RELOCATIONS:
        target = {"page": va, "state": state_va, "stock": 0}[family] + addend
        _set32(page, offset, target - (va + offset) if relative else target)
    page[SETTINGS_OFFSET:SETTINGS_OFFSET + SETTINGS.size] = settings
    return bytes(page)


def sites(va: int) -> list[tuple[int, bytes, bytes]]:
    """[(site, retail bytes, installed call)] for both entries."""
    return [(at, original, b"\xe8" + struct.pack("<I", (va + LABELS[label] - at - 5) & 0xFFFFFFFF))
            for at, original, label in HOOKS]


def site(va: int) -> tuple[int, bytes, bytes]:
    """(site, retail call, installed call) of the trade pass entry."""
    return sites(va)[0]


# Generated from tools/cpu_trades by build.py.
CODE_BYTES = 0x1cb4
COUNTER_NAMES = ('calls', 'bad_settings', 'inactive', 'past_deadline', 'opening_preseason', 'rounds', 'buyers', 'out_load', 'out_phase', 'out_race', 'out_picks', 'out_quarterbacks', 'no_need', 'no_package', 'rej_health', 'rej_contract', 'rej_protected', 'rej_starter', 'rej_depth', 'rej_floor', 'rej_cap', 'rej_ledger', 'rebuild_packages', 'depth_packages', 'releases', 'kept', 'posted', 'shadow', 'no_pick', 'refused', 'no_slot', 'capped', 'cancelled', 'no_release', 'executed', 'gone', 'events_logged', 'second_rounds', 'rows_repaired', 'stories_forced', 'events_dropped')

_TEMPLATE = b''.join((
    bytes.fromhex('fcff742404e8fcffffff83c404c2040050515255e8fcffffff83c40485c05a595875063de8030000'),
    bytes.fromhex('c33d00000080c3f7402400000070750f8b4020c1e8163c020f96c00fb6c0c331c0c353519131d2b8'),
    bytes.fromhex('806d2400ffd0d91c248b142489d3c1eb1785d278390fb6db83fb7676316a64580fbae21e722a81e2'),
    bytes.fromhex('ffff7f0081ca000080006bd264b99500000029d96a0158d3e001d0b99600000029d9d3e8eb0231c0'),
    bytes.fromhex('5a5bc30fb6503580fa1077080fb682a31c0000c3b8ff000000c353b97cc2e3006a0c5a8b1983fa30'),
    bytes.fromhex('741a85db74168d5ae883fb0b76098d1c0a8b1b39c3741483c204ebdf83c13c81f900c6e30075d131'),
    bytes.fromhex('c0eb036a01585bc3565393ba70f0e300be820000008b0a89f0d3e883e00174078b4a0439d9740d83'),
    bytes.fromhex('c20c81fa900ce40075e331c05b5ec389c2c1ea1031d069c06bcaeb8589c2c1ea0d31c269d235aeb2'),
    bytes.fromhex('c289d0c1e81031d0c35557565383ec089689d7894c240431db85ff74786bc60c8ba870f0e3008b88'),
    bytes.fromhex('78f0e3004681fe58020000750231f689e883e01f83f807740431dbeb4d8b44240429c1890c2491b9'),
    bytes.fromhex('f401000031d2f7f185d27513813c247f3e0000770a6a015a88c1d3e29209c385ed791f8b44241c85'),
    bytes.fromhex('db74c6f6c301740a8a1080faff7403428810d1eb03442420ebe54feb8483c4085b5e5f5dc3565389'),
    bytes.fromhex('c18a5835668b402825ffe3000089d6c1e60a09f080fb107730be18ec01000fa3de732625ff1f0000'),
    bytes.fromhex('bb0040000085d2741631db83fa01740fbb0020000083fa02740589d3c1e30d09d8668941285b5ec3'),
    bytes.fromhex('5557565383ec1489c689542410894c24080fb6801c0100008944240c31db836424040031ff832424'),
    bytes.fromhex('0083fb4174718b44240c39c373698d049e8b2885ed745d89e8e82dfeffff8b4c241039c8754e668b'),
    bytes.fromhex('552866c1ea0a89d083e00783e20739542408730f6683f80774154a95e83cffffffeb296683f80674'),
    bytes.fromhex('1c6683f807751d89e8e894fdffff4039442404730f8944240489efeb07c704240100000043eb8a85'),
    bytes.fromhex('ff0f95c28a042483f00184c27417837c24080677106a065a9783c4145b5e5f5de9e8feffff83c414'),
    bytes.fromhex('5b5e5f5dc3b80000000083200083c0043d1800000075f3c35557565389d689ca8b7c241c8b1d0000'),
    bytes.fromhex('000089d983e11fc1e10481c1000000008b2d0000000083fd1f760bff05a0000000e9810000004589'),
    bytes.fromhex('2d000000008b2db876e500668929884102a1b476e50088410389f08841048851058b442414884106'),
    bytes.fromhex('8b442418884107b8ffff000085ff7412a11829b7008b70049729f06a545e31d2f7f6668941088b44'),
    bytes.fromhex('24206689410a8b44242488410c8b44242888410d8b44242c88410e8b44243088410f43891d000000'),
    bytes.fromhex('00ff05900000005b5e5f5dc35557565383ec0c89d389ce8a921c01000085c90f9504242b14248893'),
    bytes.fromhex('1c0100008d7c24048d6c24086a005557b990ae2b00ffd1978a831c01000003042488831c01000085'),
    bytes.fromhex('ff7443803c2400743d89f0e883fcffff95668b462866c1e80a83e0078904246a016a0189f289d9b8'),
    bytes.fromhex('00d92b00ffd0b8a0b92b00ffd08b0c2489ea93e8e0fdffffff05600000009783c40c5b5e5f5dc355'),
    bytes.fromhex('57565381ecd000000093c6430c00c643070031c0c644442700c644442600c644034300c644041500'),
    bytes.fromhex('4083f81175e631ed0fb6430639c50f83670100008b038d04a88b3885ff0f845201000089f8e8f1fb'),
    bytes.fromhex('ffff9681feff0000000f843e01000089f8e884fbffff920fb6430739d0730388530785f67515f747'),
    bytes.fromhex('200000c0bf750cf74724000000707503fe430c89f8e83dfbffff85c07404fe4433438b4720c1e816'),
    bytes.fromhex('0fb6c04883f801772d01f68d4c34260fb63189f039d6730a8841018811e9db0000000fb6410139d0'),
    bytes.fromhex('0f83cf000000885101e9c700000089f8e8f2faffff85c00f84b8000000668b472866c1e80a89c783'),
    bytes.fromhex('e70766897c240e83e007894424100fb64434158844240d894424048d3cb5000000008d443c488944'),
    bytes.fromhex('2408832424008b44240439042473168b4424088b0c240fb60c08394c24107205ff0424ebe1833c24'),
    bytes.fromhex('04745a0fb64c240d80f90376036a035901f989c829f839042473198a440c4788440c488a840c8b00'),
    bytes.fromhex('000088840c8c00000049ebde8d8cb4d00000008b042401c18a44240e888178ffffff8851bc807c24'),
    bytes.fromhex('0d0377098a44240d408844341545e98dfeffff31d28a4c141584c974180fb6b4948c00000031c0fe'),
    bytes.fromhex('c9740e0fb684948d000000eb0431f631c00fb67c542680ba811c0000010f97c139f0730484c97508'),
    bytes.fromhex('39fe730989feeb0539f87301970fb67c542739f0730484c9750839fe730989feeb0539f873019739'),
    bytes.fromhex('f0730884c9740488c1eb0289f1884c131088c139f0730289f1884c13214283fa110f8576ffffff31'),
    bytes.fromhex('c0807c24180276078a84249a00000088430d81c4d00000005b5e5f5dc35557565383ec109789d392'),
    bytes.fromhex('e8e6f9ffff8a971c0100003dff0000000f84c80000009189d8e859f9ffff85c00f84ba0000000fb6'),
    bytes.fromhex('c28944240c31c0c7442404410000008b74240c39f0731583f84174108d14878b1239da7504894424'),
    bytes.fromhex('0440ebe3668b432866c1e80a83e0078944240831f6832424008b44240c39c6734f83fe41744a8d04'),
    bytes.fromhex('b78b2839eb743e85ed743a89e8e861f9ffff39c8752f89e8e8e2f8ffff85c07424668b452866c1e8'),
    bytes.fromhex('0a83e0078b54240839d0720e8b54240439d67309394424087503ff042446eba9b8a0000000d3e883'),
    bytes.fromhex('e0010fb691921c000001d03904240f92c00fb6c0eb0231c083c4105b5e5f5dc35557565383ec1c89'),
    bytes.fromhex('442408895424140fb6801c010000894424108364240400832424008364240c0031ed31ff833c2441'),
    bytes.fromhex('0f843e0100008b5c2410391c240f83310100008b4424088b1c248d04988b3085f60f848100000089'),
    bytes.fromhex('f0e8a5f8ffff9183f902767481f9ff000000746c31d231db8b4424088d04908b0085c07412895424'),
    bytes.fromhex('18e87df8ffff39c88b5424187501434283fa4174088b44241039c272d38b44241439c1750143837c'),
    bytes.fromhex('24040075090fb6814e1c0000eb17837c24040175090fb6813d1c0000eb070fb6815f1c000039d873'),
    bytes.fromhex('078a4653a801740b8b44240c89fee9830000008b4620c1e8160fb6c04883f80176e689f28b442408'),
    bytes.fromhex('e810feffff85c075d789f0e812f8ffff85c075cc89f0e845f8ffff85c075c18a46270fb7560a6a3c'),
    bytes.fromhex('59240f74060fb6c06bc83c39d10f934424180f93c30fb6db89f0e86bf7ffff85ff741c85ed750780'),
    bytes.fromhex('7c24180075158b4c240c39c8738239dd740ce979ffffff89ddeb036a015dff04248944240c89f7e9'),
    bytes.fromhex('b8feffff85ff750fff442404837c2404030f8598feffff9783c41c5b5e5f5dc35557565383ec7489'),
    bytes.fromhex('c58954241889cf8b0089042431db836424040031f60fb6450639c3732b8b04248d04988b0885c974'),
    bytes.fromhex('1c89c8e83bf7ffff39f875114691e8d7f6ffff3944240473048944240443ebcd0fb6875f1c000040'),
    bytes.fromhex('39c672200fb6543d43b8a000000089f9d3e883e0010fb68f921c00008d44080139c27310ff054800'),
    bytes.fromhex('00008364241000e929020000836424080083642410000fb64506394424080f83110200008b04248b'),
    bytes.fromhex('7424088d04b08b1885db0f84f401000089d8e8b4f6ffff39c70f85e50100008a43258844240c8a43'),
    bytes.fromhex('24f743200000c0bf75168b4b2481e100000070750bf644240c1e7404a80f750bff0538000000e9b1'),
    bytes.fromhex('010000837c24180775238b15b876e50085d274198a532731c280e20f750fa80e740bff053c000000'),
    bytes.fromhex('e987010000894c241489d8e8eaf5ffff968a4353a80175420fb6450739c6733a80bf701c0000008b'),
    bytes.fromhex('4c241474088b44240439c673258b8424940000000fb6400339c67316f644240c1c751a8b84249400'),
    bytes.fromhex('00000fb6400139f0730bff0540000000e927010000894c241c89da8b0424e8eafbffff8944241485'),
    bytes.fromhex('c08b4c241c7423f64504087426f644240c18752a83ff03751a8b8424940000000fb6400239c67216'),
    bytes.fromhex('eb090fb6443d1039f0730bff0544000000e9d600000039b4248c00000073093bb42488000000730b'),
    bytes.fromhex('ff054c000000e9b90000008d040b8b0089440c2083c10483f95475ef0fb74b0ab8f05f0e00ffd089'),
    bytes.fromhex('44240c89d9b800ed1300ffd081642444ffff0fff8b4c240c29c1b800600e00ffd0668944242a8d4c'),
    bytes.fromhex('2420b880630e00ffd08b94249000000029c28b0db876e5006a045883f9037705a1b876e5006bc02d'),
    bytes.fromhex('0578030000c1e80201c039c27d08ff0550000000eb3689d8e80df5ffff85c07408ff0554000000eb'),
    bytes.fromhex('2389d8e838f5ffff85c075ed8b8424980000008b542414891089b4248c000000895c2410ff442408'),
    bytes.fromhex('e9e1fdffff8b44241083c4745b5e5f5dc35557565381ec900b00008944246c89542404894c243ca1'),
    bytes.fromhex('1829b70089442414a1b876e50089442428a1b476e5008944241ca1a0fce50083e03f0595bf1c008b'),
    bytes.fromhex('04c50000000089442458837c2414000f84420b0000ff05140000008b4424148b781c8d9c24100100'),
    bytes.fromhex('0031f689f1b8504c0c00ffd0928913c6430c00c6430b00c6430a00c6430900c6430800c6430700c6'),
    bytes.fromhex('430600c6430500c643040089d831c9c6404300c6402100c6401000414083f91175ed85d2740a8a82'),
    bytes.fromhex('1c0100003c417606c6430401eb738a821c01000088430689d8e899f7ffff8b04b55c77e50085c075'),
    bytes.fromhex('378b13b87cc2e3008b0883f901760e8b480839ca74228b482039ca741b83c03c3d00c6e30075e183'),
    bytes.fromhex('7c243c00740ea1000000000fa3f07304c64304018d96b4c0e3008d8e94c1e3000fb60239f07403fe'),
    bytes.fromhex('430b83c22039ca75ef4683c35483fe200f8525ffffffa16cf0e3003d57020000771da16cf0e3006a'),
    bytes.fromhex('548d9424190100005289f9ba58020000e8ecf3ffff585a8d8c24cc0000008d842410010000894424'),
    bytes.fromhex('0831ed8b54240831c0c64232004083c25483f82075f3c6410300c6410200c6410100c601000fb685'),
    bytes.fromhex('811c000084c00f849f000000c1e005894424108b7c240883242400e9de00000089d8c1e8028a8404'),
    bytes.fromhex('8c000000880189d8d1e88a84048c0000008841018d045bc1e8028a84048c0000008841028d04db6a'),
    bytes.fromhex('0a5e31d2f7f68a84048c00000088410389ee0fb68434200100008944240c31c00fb694048c000000'),
    bytes.fromhex('8b7c240c39fa0f83a40000008d500139042489d075e201d0c1e00731d2f7f38884344201000083c6'),
    bytes.fromhex('548d85800a000039c675b74583c104ff44240883fd110f851fffffff8d8424900b0000894424548d'),
    bytes.fromhex('9c241001000031c0e99d0000008a87a1f5ffff8b34248d5e0185f675248884348c00000083c7548b'),
    bytes.fromhex('44241039c30f8325ffffff891c24833c241f77d18a4710ebd28d56ff8954240c8a94348b00000038'),
    bytes.fromhex('d073ca8b74240c8894348d000000ebb989c239da0f835cffffff0fb6bc148c000000397c240c0f85'),
    bytes.fromhex('4affffff42ebe38d70ff8a8c048b00000038ca730c888c348d0000009685c075e68894048c000000'),
    bytes.fromhex('9783c354395c2454740c8a530d8d780184d274edebdf85c0740cd1e80fb684048c000000eb080fb6'),
    bytes.fromhex('8424d80000008944244c8d9c241001000031ff8b7304f7c6010000000f85db000000807b05027712'),
    bytes.fromhex('8a87100000003c027617ff0520000000eb06ff051c000000c6430401e9b4000000837c2404087526'),
    bytes.fromhex('8b2b89e9b820770c00ffd088430889e9b850770c00ffd088430989e9b880770c00ffd088430a807b'),
    bytes.fromhex('0632763f89f083c804884304837c240408754ca10c000000a804742e0fb643080fb64b098d14080f'),
    bytes.fromhex('b66b0a01ea83fa037e1883c00339c1721189f083c80c884304eb07837c24040875150fb64308400f'),
    bytes.fromhex('b6530939d07308ff0524000000eb26807b0b027608ff0528000000eb18807b0c017708ff052c0000'),
    bytes.fromhex('00eb0a804b0402ff05180000004783c35483ff200f8509ffffff837c2404087520a1140000008b54'),
    bytes.fromhex('241c83fa0876036a085a0fb6b2341c0000c1e8020faff0eb068b3518000000837c2404070f94c30f'),
    bytes.fromhex('94c10fb6c969442428830000006b54241c0701d08b7c240401f88b54243cf7da81e2d103000001d0'),
    bytes.fromhex('e892f0ffff8944245cc1ee048974246831c083ff080f95c089442424ff4c242483642424f4834424'),
    bytes.fromhex('244193c1e01f89442440c17c24401f83642440118364241400836424380083642430006bc1118944'),
    bytes.fromhex('24708b44245c8b7c243001f883e01f8904246bc0548a8404140100008844242f83e0123c020f8538'),
    bytes.fromhex('05000031c0c644047b004083f81175f58b1578c2e3006b042454894424448b840410010000894424'),
    bytes.fromhex('208b802401000029c28954246031f68364245000c7442408ff000000836424100083642418008364'),
    bytes.fromhex('240c0083642448008b5424448364243400b9ff000000bf000100006a01588a98811c0000837c2404'),
    bytes.fromhex('07752084db745e0fb6ac14540100000fb698921c00004339dd0f92c30fb6db89ddeb0684db743e31'),
    bytes.fromhex('ed807c047b0075358b5c244080bc03121c00000074278a9c144301000080fb3f760485ed74170fb6'),
    bytes.fromhex('eb39fd731031c980fb3f0f97c1894c243489ef89c1404283f811758a81f9ff0000000f8480050000'),
    bytes.fromhex('c6440c7b018b44244c83f90374080fb6848ccc000000837c243400740d83f80873036a08588d58f8'),
    bytes.fromhex('eb1d8b7c244481c7900b00008d143c0fb69c1190f5ffff83c30339c37301938d848ccc0000008944'),
    bytes.fromhex('24648dbc241001000031ed31f683a4248c00000000393424746f8a470483e0153c0475658d84248c'),
    bytes.fromhex('00000050ff742468ff742468ff74241c53898c24880000008b54241889f8e89df6ffff9283c41485'),
    bytes.fromhex('d28b4c24747432894c24088b84248c0000008944241889d089542474e891edffff894424108b4424'),
    bytes.fromhex('34894424508b4c24088974240c8b6c24744683c75483fe200f8577ffffffff4424486a015e85ed75'),
    bytes.fromhex('13837c2448030f856cfeffff85ed0f8471040000837c241800740eff0558000000c7442418010000'),
    bytes.fromhex('00837c245000740bff055c000000834c2418048b44243cf7d883e0088b7c241809c7897c24188b44'),
    bytes.fromhex('24088d8484cc0000000fb650026a035b39542410731b0fb650016a045b39542410730e0fb6003944'),
    bytes.fromhex('241019dbf7d383c3068a452583e01f3c0983dbff8a452483e00ffec8750a43837c2404077409eb13'),
    bytes.fromhex('837c240407750343eb0983fb030f849000000083fb0776036a075ba1c77a24008b55188b7c242801'),
    bytes.fromhex('f8c1ea1583e27f29d06a645931d2f7f183fa1d77698dbc24100100008364244400836424340031f6'),
    bytes.fromhex('0fb6470639c673328b078d04b08b0885c9742489c8e8b1ecffff8b54240839d07515ff44243491e8'),
    bytes.fromhex('46ecffff8b4c241039c8835424440046ebc683c7548b44245439c775b96b7c24440a6b7424340939'),
    bytes.fromhex('f772036a035b8b04248d9094c0e30089d8c1e00501d00fb6008b342439f074114b89d8c1e00501d0'),
    bytes.fromhex('0fb60031ff39c675098b0424c1e00609d897a11829b7008b70046b0424548a8c0418010000884c24'),
    bytes.fromhex('348a8c0419010000884c24448b4c24088b5c24700fb69c19121c00000fb684041601000031c98b54'),
    bytes.fromhex('242439d072138b5424088b442420e8edf2ffff91834c2418026a035885ff0f84290100008b442468'),
    bytes.fromhex('0fafd88b442458355d545043e84eecffff8b142431d0e844ecffff8b54240831d0e839ecffff8b54'),
    bytes.fromhex('242831d0e82eecffff8b54240431d0e823ecffff8b54241c31d0e818ecffff8944244889e829f06a'),
    bytes.fromhex('545e31d2f7f68b74244831f0e8feebffff920fb644243431d0e8f1ebffff920fb644244431d0e8e4'),
    bytes.fromhex('ebffffbe40420f0031d2f7f631c039da0f83970000006a0658837c2438050f8789000000f6442418'),
    bytes.fromhex('0274076a085885c9747b31c083a4848c000000004083f80f75f2c784248c000000020000006b4424'),
    bytes.fromhex('0c548b8404100100008984249400000089ac24980000008b442420898424ac00000089bc24bc0000'),
    bytes.fromhex('006a01586bf03c8d9e7cc2e300895c24348b967cc2e30085d20f84800000004083f80f75df8b8424'),
    bytes.fromhex('a40b0000c700010000006a0558ff04856400000085c0744bff7424188b74240c0fb694b4d0000000'),
    bytes.fromhex('526b542408548db2980b00008d14348b4c24100fb69411b2f5ffff52ff74241c575550ff7424248b'),
    bytes.fromhex('4c242c8b5424208b442424e8d0ecffff83c420ff442430837c2430200f8590faffffe9300100008b'),
    bytes.fromhex('1d1000000083e301742b6b0424548a54242f83ca10889404140100006b44240c54808c0414010000'),
    bytes.fromhex('10ff4424386a0258e960ffffff8b5424208d84248c000000e82fedffff926a045885d20f8444ffff'),
    bytes.fromhex('ff6b0424548a54242f83ca10889404140100006b44240c54808c041401000010ff4424388d8e80c2'),
    bytes.fromhex('e3008d04198b941c90000000891083c30483fb3075ec6683a6b0c2e30000c7867cc2e30002000000'),
    bytes.fromhex('6b542414188b44246c01c28b4424348902896a048b04248942088b44240c89420c897a10668b4528'),
    bytes.fromhex('66c1e80a83e007c1e0088b74240809f08942148b4424148b742434893485000000006a015b89d88a'),
    bytes.fromhex('0c24d3e00b050000000092938a4c240cd3e009d0a300000000ff4424146a0158e980feffffff0534'),
    bytes.fromhex('000000e9cbfeffff85f675f1ff0530000000e9bcfeffff8b44241481c4900b00005b5e5f5dc35557'),
    bytes.fromhex('565381ecb4000000968954241483642420008b1d6cf0e3008b3d1829b700e842ebffff8d44242050'),
    bytes.fromhex('8b5424188d442428e824f4ffff8944241c56b800c92b00ffd0e81febffff5831f6bdf401000085ff'),
    bytes.fromhex('746281fb57020000775aa16cf0e30039d8745181fe5802000074496bc30c8b8878f0e3008b571c8b'),
    bytes.fromhex('8070f0e30083e01f83f807752129d189c831d2f7f585d2751581f97f3e0000770d6a015a88c1d3e2'),
    bytes.fromhex('0915000000004381fb58020000750231db46eb9a8d5c24248364240c008b7c2418397c240c0f84b6'),
    bytes.fromhex('0100008b0b8b018b6b0483f80275268b410c39e8751f6a016a0131d2b860b62b00ffd0ff05800000'),
    bytes.fromhex('00c7042407000000e9510100008b43088944240491b8504c0c00ffd09131c00fb6911c01000083f8'),
    bytes.fromhex('41741039d0730c8d14818b1239ea740940ebe483242400eb07c70424010000008b7314833c24000f'),
    bytes.fromhex('8403010000ff0588000000bf504c0c008b4c2404ffd7894424048b4b0cffd79789e8e8a4e7ffff89'),
    bytes.fromhex('44240889e8e840e7ffff8944241cc1ee0889f18b54240897e813e9ffff8b4424040fb6801c010000'),
    bytes.fromhex('8944241031f631ff83fe4174418b44241039c673398b4424048d04b08b0839e9742985c9742589c8'),
    bytes.fromhex('e84ee7ffff3944240875188a4152a801740347eb0e91e8dfe6ffff8b54241c39d073ef46ebba89fe'),
    bytes.fromhex('83ff0776036a075e31ff83ff4174478b44241039c7733f8b4424048d04b88b0839e9742f85c9742b'),
    bytes.fromhex('89c8e8fce6ffff39442408751e668b412866c1e80a89c283e207f7d0a807740b39f272074291e812'),
    bytes.fromhex('e8ffff47ebb489f289e8e806e8ffff83059800000002eb06ff058c0000008b4b0c8b53086a406a00'),
    bytes.fromhex('6a006a00ff731055ff7424180fb64314508b442434e806e9ffffff44242c83c31883c420e93cfeff'),
    bytes.fromhex('ff8b44242081c4b40000005b5e5f5dc35557565383ec088b6c241ca1a476e500890424ff05000000'),
    bytes.fromhex('0083250000000000a1b876e5008b3da476e5008b1d6cf0e3008b0d1829b70081fb570200000f87b7'),
    bytes.fromhex('00000085c90f84af0000008b3504000000ba840ce40085f674096bd60c81c264f0e300c1e00409f8'),
    bytes.fromhex('408b3d0000000039c7752781fe57020000771f8b3a897c24048b3d08000000397c2404750d8b7a04'),
    bytes.fromhex('8b150c00000039d77416a30000000031c0c68010000000004083f82075f389de8b491c8d83580200'),
    bytes.fromhex('0029f0bf5802000031d2f7f76a01681000000096e850e6ffff5f58b8840ce40085db74086bc30c05'),
    bytes.fromhex('64f0e300891d040000008b108915080000008b4004a30c000000a1000000003d435055547514a104'),
    bytes.fromhex('0000003d524476317508a108000000487408ff0504000000eb4e833c24087522a10c000000a80174'),
    bytes.fromhex('398b15b476e5000fb605c551510039c27238ff050c000000eb26833c2407751aa10c000000a80274'),
    bytes.fromhex('11a1b876e50085c07518ff0510000000eb06ff050800000055b800c92b00ffd0eb39832500000000'),
    bytes.fromhex('0031c98b142489e8e8e1fbffff85c07422a110000000a8017519ff05940000006a01598b14249583'),
    bytes.fromhex('c4085b5e5f5de9bbfbffff83c4085b5e5f5dc38b54240431c08b0c850000000085c974158b0c8500'),
    bytes.fromhex('00000039d1750aff059c0000006a0158c34083f80675da31c0c3000000100404040d000400100202'),
    bytes.fromhex('0206090000000c10101002000300101010101010010102020404040c18021e1e0606020203010300'),
    bytes.fromhex('050203040404031e1e1e1e1e1e1e021e001e1e1e1e1e1e0201010505020203000300050203030304'),
    bytes.fromhex('01000001010000000000000000000101010100000202010101000100020102020202010101030301'),
    bytes.fromhex('0101010100040102020202000102030405060708090b0b0c0d0e0f10'),
    b'\xcc' * 28,
    bytes(816),
))

# (field offset, PC-relative, address family, offset including ELF addend)
_RELOCATIONS = (
    (0x0006, True, 'page', 0x1a24),
    (0x0015, True, 'page', 0x1bdf),
    (0x00af, False, 'page', 0x1ca3),
    (0x02fe, False, 'state', 0xb8),
    (0x0309, False, 'state', 0xd0),
    (0x031e, False, 'state', 0xb0),
    (0x032c, False, 'state', 0x110),
    (0x0332, False, 'state', 0xb4),
    (0x033d, False, 'state', 0xa0),
    (0x0349, False, 'state', 0xb4),
    (0x03bd, False, 'state', 0xb0),
    (0x03c3, False, 'state', 0x90),
    (0x0452, False, 'state', 0x60),
    (0x0630, False, 'page', 0x1c81),
    (0x0785, False, 'page', 0x1c92),
    (0x0850, False, 'page', 0x1c4e),
    (0x0860, False, 'page', 0x1c3d),
    (0x0869, False, 'page', 0x1c5f),
    (0x0983, False, 'page', 0x1c5f),
    (0x09a0, False, 'page', 0x1c92),
    (0x09ae, False, 'state', 0x48),
    (0x0a22, False, 'state', 0x38),
    (0x0a4c, False, 'state', 0x3c),
    (0x0a72, False, 'page', 0x1c70),
    (0x0aac, False, 'state', 0x40),
    (0x0afd, False, 'state', 0x44),
    (0x0b1a, False, 'state', 0x4c),
    (0x0ba0, False, 'state', 0x50),
    (0x0bb3, False, 'state', 0x54),
    (0x0c47, False, 'state', 0x14),
    (0x0cff, False, 'state', 0xd0),
    (0x0d98, False, 'page', 0x1c81),
    (0x0f52, False, 'state', 0xe4),
    (0x0f5c, False, 'state', 0x20),
    (0x0f64, False, 'state', 0x1c),
    (0x0fb4, False, 'page', 0x1cdc),
    (0x0ff9, False, 'state', 0x24),
    (0x1007, False, 'state', 0x28),
    (0x1015, False, 'state', 0x2c),
    (0x1021, False, 'state', 0x18),
    (0x103a, False, 'page', 0x1ce4),
    (0x104d, False, 'page', 0x1c34),
    (0x105b, False, 'page', 0x1ce8),
    (0x1178, False, 'page', 0x1c81),
    (0x1192, False, 'page', 0x1c92),
    (0x11b7, False, 'page', 0x1c12),
    (0x1305, False, 'state', 0x58),
    (0x131a, False, 'state', 0x5c),
    (0x1490, False, 'page', 0x1c12),
    (0x15f0, False, 'state', 0x64),
    (0x1659, False, 'page', 0x1ce0),
    (0x173e, False, 'state', 0xb8),
    (0x174e, False, 'state', 0xd0),
    (0x175d, False, 'state', 0xd0),
    (0x176f, False, 'state', 0x34),
    (0x177e, False, 'state', 0x30),
    (0x183a, False, 'state', 0xd0),
    (0x1885, False, 'state', 0x80),
    (0x18df, False, 'state', 0x88),
    (0x19d9, False, 'state', 0x98),
    (0x19e2, False, 'state', 0x8c),
    (0x1a3d, False, 'state', 0x0),
    (0x1a43, False, 'state', 0xb4),
    (0x1a75, False, 'state', 0xd8),
    (0x1a93, False, 'state', 0xd4),
    (0x1aab, False, 'state', 0xdc),
    (0x1aba, False, 'state', 0xe0),
    (0x1ac3, False, 'state', 0xd4),
    (0x1acb, False, 'state', 0xe4),
    (0x1aef, False, 'state', 0xe4),
    (0x1b0e, False, 'state', 0xd8),
    (0x1b16, False, 'state', 0xdc),
    (0x1b1e, False, 'state', 0xe0),
    (0x1b23, False, 'page', 0x1cd0),
    (0x1b2f, False, 'page', 0x1cd4),
    (0x1b3b, False, 'page', 0x1cd8),
    (0x1b44, False, 'state', 0x4),
    (0x1b51, False, 'page', 0x1cdc),
    (0x1b6c, False, 'state', 0xc),
    (0x1b79, False, 'page', 0x1cdc),
    (0x1b8c, False, 'state', 0x10),
    (0x1b94, False, 'state', 0x8),
    (0x1ba4, False, 'state', 0xd0),
    (0x1bba, False, 'page', 0x1ce0),
    (0x1bc4, False, 'state', 0x94),
    (0x1bec, False, 'state', 0xb8),
    (0x1bf7, False, 'state', 0xb8),
    (0x1c01, False, 'state', 0x9c),
)

LABELS = {
    'story_entry': 0x10,
    'story_is_ours': 0x1be3,
    'trade_call': 0x1a28,
    'trade_entry': 0x0,
}
