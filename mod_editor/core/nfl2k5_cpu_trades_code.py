"""Relocatable pages of the CPU trades owner (beta 81, owner nfl2k5_cpu_trades): trades between computer clubs at every
position but QB, K and P, a player for a draft pick (tools/cpu_trades/trades.c says exactly which).

Two pages: code at 0x0000 (0xCC after the last byte of code up to 0x1C80), the CPUTRDv1 settings record at +0x1C80, the
counters at +0x1CA0 (u32 each, COUNTER_NAMES, at most 40), the ring cursor at +0x1D40 (events ever written; slot = n % 39),
six words at +0x1D44 (our records during a pending scan), the clubs in our records or a trade this call at +0x1D5C, the
phase record at +0x1D60 (b81 trades-ledger: PHASE, the trade groups per club this phase; RAM only) and the ring at
+0x1D90 (39 events of RING_EVENT, 16 bytes). Only the settings record is non-zero in the file. The revisions before
trades-ledger (code to 0x1C00, 48 events, no phase record) are frozen in nfl2k5_cpu_trades_code_b81_36 and _b81_46b. Two whole 5-byte calls enter the code: 0x2BC96C, the native trade pass 0x2BC960's
call of its pending scan 0x2BC900, and 0x2BB296, the trade story writer's value line (HOOKS). The template,
relocations and labels are generated from tools/cpu_trades by build.py; the pick word is in nfl2k5_trade_picks.
"""
from __future__ import annotations

import struct

PAGE_SIZE = 0x2000
CODE_LIMIT = 0x1C80
SETTINGS_OFFSET = 0x1C80
SETTINGS = struct.Struct("<8sIIIIII")            # magic, mode, stages, flags, p8_ppm, p7_ppm, reserved
MAGIC = b"CPUTRDv1"
COUNTERS_OFFSET = 0x1CA0
COUNTERS_LIMIT = 40
RING_CURSOR = 0x1D40
CURRENT = 0x1D44                                 # six words: the records of ours during a pending scan (RAM only)
ROUND_MASK = 0x1D5C                              # clubs in a record of ours or a trade this call: out of round 2 (S8)
PHASE = 0x1D60                                   # trades-ledger: key, seen cursor, last row's two words, 32 group counts
PHASE_SIZE = 0x30
RING_OFFSET = 0x1D90
RING_COUNT = 39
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


def page_bytes(va: int, settings: bytes) -> bytes:
    """The whole 0x2000-byte image linked for `va` with the 32-byte settings record in place."""
    _whole(va, 0x1000, 0xFFFFFFFF - PAGE_SIZE + 1, "page address")
    if va % 0x1000:
        raise ValueError("The CPU trades page address must be on a page boundary")
    parse_settings(settings)
    page = bytearray(_TEMPLATE)
    for offset, relative, family, addend in _RELOCATIONS:
        target = {"page": va, "stock": 0}[family] + addend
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
CODE_BYTES = 0x1c59
COUNTER_NAMES = ('calls', 'bad_settings', 'inactive', 'past_deadline', 'opening_preseason', 'rounds', 'buyers', 'out_load', 'out_phase', 'out_race', 'out_picks', 'out_quarterbacks', 'no_need', 'no_package', 'rej_health', 'rej_contract', 'rej_protected', 'rej_starter', 'rej_depth', 'rej_floor', 'rej_cap', 'rej_ledger', 'rebuild_packages', 'depth_packages', 'no_release', 'releases', 'no_pick', 'kept', 'capped', 'refused', 'no_slot', 'shadow', 'posted', 'executed', 'cancelled', 'gone', 'events_logged', 'second_rounds', 'rows_repaired', 'stories_forced')

_TEMPLATE = b''.join((
    bytes.fromhex('fcff742404e8fcffffff83c404c2040050515255e8fcffffff83c40485c05a595875063de8030000'),
    bytes.fromhex('c33d00000080c3f7402400000070750f8b4020c1e8163c020f96c00fb6c0c331c0c35383ec1889c1'),
    bytes.fromhex('31d2b8806d2400ffd0d95c240c8b54240c89d3c1eb1785d2783d0fb6db83fb767635b8640000000f'),
    bytes.fromhex('bae21e722c81e2ffff7f0081ca000080006bd264b99500000029d9b801000000d3e001d0b9960000'),
    bytes.fromhex('0029d9d3e8eb0231c083c4185bc30fb6503580fa1077080fb682481c0000c3b8ff000000c353b97c'),
    bytes.fromhex('c2e300ba0c0000008b1983fa30741a85db74168d5ae883fb0b76098d1c0a8b1b39c3741483c204eb'),
    bytes.fromhex('df83c13c81f900c6e30075cf31c0eb05b8010000005bc3565389c3ba70f0e300be820000008b0a89'),
    bytes.fromhex('f0d3e883e00174078b4a0439d9740d83c20c81fa900ce40075e331c05b5ec35557565383ec0889c6'),
    bytes.fromhex('89d7894c240431db85ff747a6bc60c8ba870f0e3008b8878f0e3004681fe58020000750231f689e8'),
    bytes.fromhex('83e01f83f807740431dbeb4f8b44240429c1890c2489c8b9f401000031d2f7f185d27514813c247f'),
    bytes.fromhex('3e0000770bba0100000088c1d3e209d385ed791f8b44241c85db74c4f6c301740a8a1080faff7403'),
    bytes.fromhex('428810d1eb03442420ebe54feb8283c4085b5e5f5dc35557565383ec1089c789d189d0e8cefeffff'),
    bytes.fromhex('8a971c0100003dff0000000f84be00000089c689c8e835feffff85c00f84af0000000fb6c2894424'),
    bytes.fromhex('0831c0c74424044100000083f84174188b5c240839d873108d14878b1239ca75048944240440ebe3'),
    bytes.fromhex('668b412866c1e80a83e0078944240c31db31c08904248b44240839c3734f83fb41744a8d049f8b28'),
    bytes.fromhex('39e9743e85ed743a89e8e847feffff39f0752f89e8e8bdfdffff85c07424668b452866c1e80a83e0'),
    bytes.fromhex('078b54240c39d0720e8b54240439d373093944240c7503ff042443eba90fb686341c00003904240f'),
    bytes.fromhex('92c00fb6c0eb0231c083c4105b5e5f5dc3565389c18a5835668b402825ffe3000089d6c1e60a09f0'),
    bytes.fromhex('80fb107730be18ec01000fa3de732625ff1f0000bb0040000085d2741631db83fa01740fbb002000'),
    bytes.fromhex('0083fa02740589d3c1e30d09d8668941285b5ec35557565383ec2c89c68954241c894c24140fb680'),
    bytes.fromhex('1c0100008944241831db31c08944241031ff31d28954240c83fb4174738b44241839c3736b8d049e'),
    bytes.fromhex('8b2885ed745f89e8e859fdffff8b4c241c39c87550668b552866c1ea0a89d083e00783e207395424'),
    bytes.fromhex('1473106683f80774164a89e8e838ffffffeb2a6683f806741c6683f807751e89e8e8b4fcffff4039'),
    bytes.fromhex('44241073108944241089efeb08c744240c0100000043eb8885ff0f95c28a44240c83f00184c2741a'),
    bytes.fromhex('837c2414067713ba0600000089f883c42c5b5e5f5de9dffeffff83c42c5b5e5f5dc3555756535389'),
    bytes.fromhex('c689d38b3d00000000bd2700000089f831d2f7f58914248b2db876e50089d0c1e0048d9000000000'),
    bytes.fromhex('6689a80000000089f0884202a1b476e500884203885a04884a058b4424188842068b44241c884207'),
    bytes.fromhex('b8ffff0000837c2420007417a11829b7008b50048b44242029d0bb5400000031d2f7f38b1424c1e2'),
    bytes.fromhex('04668982080000008b4424246689820a0000008b44242888820c0000008b44242c88820d0000008b'),
    bytes.fromhex('44243088820e0000008b44243488820f0000008d4f01890d00000000ff0590000000585b5e5f5dc3'),
    bytes.fromhex('5557565381ecec0b00008984249400000089542408894c2464a11829b7008944241ca1b876e50089'),
    bytes.fromhex('442470a1b476e50089442430837c241c000f84ab110000ff05140000008b44241c8b401c89442420'),
    bytes.fromhex('8d9c246001000031ed89e9b8504c0c00ffd0894424048903c6430c00c6430b00c6430a00c6430900'),
    bytes.fromhex('c6430800c6430700c6430600c6430500c643040089d831d2c6404300c6402100c6401000424083fa'),
    bytes.fromhex('1175ed837c240400740e8b4424048a801c0100003c417609c6430401e94a0200008b4424040fb680'),
    bytes.fromhex('1c01000088430631d2c644134300c68414b7000000004283fa1175ed31c9894c2410894424286bc5'),
    bytes.fromhex('548944242c8b7c2428397c24100f83490100008b4424048b7c24108d04b88b3885ff0f842b010000'),
    bytes.fromhex('89f8e8dffaffff89c63dff0000000f841701000089f8e867faffff894424140fb643078b4c241439'),
    bytes.fromhex('c873078a44241488430785f67515f747200000c0bf750cf74724000000707503fe430c89f8e815fa'),
    bytes.fromhex('ffff85c00f84d10000008b44242c05e00b000001e0fe8406c3f5ffff668b472866c1e80a83e00766'),
    bytes.fromhex('894424180fb68434b70000008844240c894424248d04b5000000008944241c8dbc04c800000031c0'),
    bytes.fromhex('8b4c242439c8730e0fb614076639542418720340ebea83f80474700fb64c240c80f9037605b90300'),
    bytes.fromhex('00008b7c241c01f989cf8b54241c29d739f8731f8a940cc700000088940cc80000008a940c0b0100'),
    bytes.fromhex('0088940c0c01000049ebd58d94b4e00b000001c28a4424188882e8f4ffff8a44241488822cf5ffff'),
    bytes.fromhex('807c240c03770c8a44240c40888434b7000000ff442410e9a9feffff6bfd5431c08a9404b7000000'),
    bytes.fromhex('84d274180fb6b4840c01000031c9feca740e0fb68c840d010000eb0431f631c980b8201c00000176'),
    bytes.fromhex('0688ca39f1720289f288943c7001000088ca39f1730289f288943c81010000404783f81175ab8b04'),
    bytes.fromhex('ad5c77e50085c07539b87cc2e3008b1083fa0176128b50083954240474248b502039542404741b83'),
    bytes.fromhex('c03c3d00c6e30075dd837c246400740ea1000000000fa3e87304c64304018d95b4c0e3008d8d94c1'),
    bytes.fromhex('e3000fb60239e87403fe430b83c22039ca75ef4583c35483fd200f8541fdffffa16cf0e3003d5702'),
    bytes.fromhex('00007722a16cf0e30052526a548d942471010000528b4c2430ba58020000e844f9ffff83c4108d8c'),
    bytes.fromhex('24c80000008d8424600100008944240c31ed8b54240c31c0c64232004083c25483f82075f3c64103'),
    bytes.fromhex('00c6410200c6410100c601000fb685201c000084c00f84a4000000c1e005894424148b7c240c31c0'),
    bytes.fromhex('89442404e9d800000089d8c1e8028a84040c010000880189d8d1e88a84040c0100008841018d045b'),
    bytes.fromhex('c1e8028a84040c0100008841028d04dbbe0a00000031d2f7f68a84040c01000088410389ee0fb684'),
    bytes.fromhex('34700100008944241031c00fb694040c0100008b7c241039fa0f839d0000008d50013944240489d0'),
    bytes.fromhex('75e101d0c1e00731d2f7f38884349201000083c6548d85800a000039c675b64583c104ff44240c83'),
    bytes.fromhex('fd110f851affffff8d9c246001000031ffe9920000008a87a1f5ffff8b7424048d5e0185f6752688'),
    bytes.fromhex('84340c01000083c7548b44241439c30f832cffffff895c2404837c24041f77ce8a4710ebcf8d56ff'),
    bytes.fromhex('895424108a94340b01000038d073c88b7424108894340d010000ebb789c239da0f8364ffffff0fb6'),
    bytes.fromhex('bc140c010000397c24100f8552ffffff42ebe3807b05027624ff051c000000c64304014783c35483'),
    bytes.fromhex('ff200f84e10000008b7304f7c60100000074d8ebe68a87100000003c027608ff0520000000ebd083'),
    bytes.fromhex('7c24080875268b2b89e9b820770c00ffd088430889e9b850770c00ffd088430989e9b880770c00ff'),
    bytes.fromhex('d088430a807b0632763f89f083c804884304837c240808754fa10c000000a804742e0fb643080fb6'),
    bytes.fromhex('4b098d14080fb66b0a01ea83fa037e1883c00339c1721189f083c80c884304eb07837c2408087518'),
    bytes.fromhex('0fb64308400fb6530939d0730bff0524000000e943ffffff807b0b02760bff0528000000e932ffff'),
    bytes.fromhex('ff807b0c01770bff052c000000e921ffffff804b0402ff0518000000e912ffffff837c2408087522'),
    bytes.fromhex('a1140000008b54243083fa087605ba080000000fb69ac41b0000c1e8020fafd8eb068b1d18000000'),
    bytes.fromhex('837c2408070f94c10f94c20fb6d269442470830000006b7424300701f08b7c240801f88b742464f7'),
    bytes.fromhex('de81e6d103000001c689f0c1e81031f069c06bcaeb8589c6c1ee0d31f069c035aeb2c289c6c1ee10'),
    bytes.fromhex('31f089842490000000c1eb04899c248c00000031c083ff080f95c08944243cff4c243c8364243cf4'),
    bytes.fromhex('8344243c4189c8c1e01f89442468c17c24681f836424681131ff897c241c897c244c897c24446bc2'),
    bytes.fromhex('11898424980000008b8424900000008b7c244401f883e01f894424046bc0548a8404640100008844'),
    bytes.fromhex('247683e0123c020f850809000031c0c68404b7000000004083f81175f28b1578c2e3006b44240454'),
    bytes.fromhex('8944246c8b840460010000894424148b802401000029c28994248800000031db31c9898c24800000'),
    bytes.fromhex('00c7442410ff00000031f68974242089742428897424188974247c8b54246c31f689742448bdff00'),
    bytes.fromhex('0000be00010000b8010000008a88201c0000837c240807752084c974620fb6bc14a40100000fb688'),
    bytes.fromhex('341c00004139cf0f92c10fb6c989cfeb0684c9744231ff80bc04b70000000075368b4c246880bc01'),
    bytes.fromhex('a01b00000074288a8c149301000080f93f760485ff74180fb6f939f7731180f93f0f97c10fb6c989'),
    bytes.fromhex('4c244889fe89c5404283f811758681fdff0000000f84fd070000c6842cb7000000010fb684acc800'),
    bytes.fromhex('0000837c244800740f31d2895424243c08762983e808eb208b7c246c81c7e00b00008d143c0fb694'),
    bytes.fromhex('1590f5ffff8d72038974242439c67304894424248d84acc8000000894424788dbc246001000031c0'),
    bytes.fromhex('8944240c894424348b742434397424040f84ff0200008a47048844247783e0153c040f85ed020000'),
    bytes.fromhex('8b078944243831db31c08944245031f60fb6570639d3732d8b4424388d04988b0885c9741d89c8e8'),
    bytes.fromhex('8af3ffff39c575124689c8e81af3ffff3944245073048944245043ebcb0fb685f81b00004039c672'),
    bytes.fromhex('3b0fb64c2f430fb685341c00004039c1722a8b4424388d0490898424840000008b44243889442440'),
    bytes.fromhex('8b4424208944245c31c0894424608944242ceb3aff0548000000e9560200008b4424408b1885db75'),
    bytes.fromhex('378b442460894424588b74245c8b5c242c83442440048b442458894424608974245c895c242c8b74'),
    bytes.fromhex('244039b4248400000075c4e9da01000089d8e8d7f2ffff39c575be8a4325884424548a4324f74320'),
    bytes.fromhex('0000c0bf75168b4b2481e100000070750ba80f7407f64424541e7508ff0538000000eb8d837c2408'),
    bytes.fromhex('0775238b15b876e50085d274198a532731c280e20f750fa80e740bff053c000000e963ffffff894c'),
    bytes.fromhex('245889d8e809f2ffff89c68a4353a801753c0fb6470739c6733480bd0c1c0000008b4c245874088b'),
    bytes.fromhex('44245039c6731f8b4424780fb6400339c67313f64424541c75178b4424780fb6400139f0730bff05'),
    bytes.fromhex('40000000e908ffffff898c249c00000089da8b442438e82bf3ffff8944245885c08b8c249c000000'),
    bytes.fromhex('7410f6442477087412f6442454187516eb090fb6442f1039f0730bff0544000000e9c3feffff8b44'),
    bytes.fromhex('242439c672063974245c720bff054c000000e9aafeffff8d04198b0089840c0c01000083c10483f9'),
    bytes.fromhex('5475ec0fb74b0ab8f05f0e00ffd08944245489d9b800ed1300ffd081a42430010000ffff0fff8b4c'),
    bytes.fromhex('245429c1b800600e00ffd066898424160100008d8c240c010000b880630e00ffd08b942488000000'),
    bytes.fromhex('29c28b0db876e500b80400000083f9037705a1b876e5006bc02d0578030000c1e80201c039c27d0b'),
    bytes.fromhex('ff0550000000e916feffff89d8e83bf1ffff85c0740bff0554000000e900feffff89d8e867f1ffff'),
    bytes.fromhex('85c00f8401feffffebe4837c242c0074348b44242ce890f0ffff894424208b442448898424800000'),
    bytes.fromhex('00896c24108b442460894424288b442434894424188b44242c8944240cff44243483c754837c2434'),
    bytes.fromhex('200f85e1fcffffff44247cbb01000000837c247c03740d837c240c000f84c1fbffffeb0b837c240c'),
    bytes.fromhex('000f8470060000837c242800740eff0558000000c74424280100000083bc248000000000740bff05'),
    bytes.fromhex('5c000000834c2428048b442464f7d883e0088b7c242809c7897c24388b4424108d9484c80000000f'),
    bytes.fromhex('b64a02b803000000394c2420731d0fb64a01b804000000394c2420730e0fb6023944242019c0f7d0'),
    bytes.fromhex('83c0068b7c240c8a572583e21f80fa0983d8ff8a572483e20ffeca750140837c24080775014083f8'),
    bytes.fromhex('077605b8070000008b7424048d8e94c0e30089c2c1e20501ca0fb61239d674154889c2c1e20501ca'),
    bytes.fromhex('0fb61231c9894c242439d6750d8b542404c1e20609c289542424c784240c010000090000008b4424'),
    bytes.fromhex('04898424100100008b442410898424140100008b442470898424180100008b4424088984241c0100'),
    bytes.fromhex('008b44243089842420010000a11829b7008b50048b44240c29d0b95400000031d2f7f18984242401'),
    bytes.fromhex('00006b442404540fb6940468010000899424280100000fb68404690100008984242c010000c74424'),
    bytes.fromhex('405454504331d28b4c2440338c940c01000089c8c1e81031c869c06bcaeb8589c1c1e90d31c869c0'),
    bytes.fromhex('35aeb2c289c1c1e91031c8894424404283fa0975ca8b4424108bb424980000008a8430a01b000088'),
    bytes.fromhex('4424546b442404540fb684046601000031f68b7c243c39f80f828b0100008b4424140fb6801c0100'),
    bytes.fromhex('008944245031ed896c243431f689742428c74424480000000031ff897c242c31f6837c2428410f84'),
    bytes.fromhex('3d0100008b7c2450397c24280f832f0100008b4424148b5c24288d04988b3885ff0f84f600000089'),
    bytes.fromhex('f8e860eeffff89c13dff0000000f84e200000083f8020f86d900000031db31ed8b4424148d04a88b'),
    bytes.fromhex('0085c0740ae834eeffff39c17501434583fd4174088b44245039c572db394c2410750143837c2434'),
    bytes.fromhex('0075090fb681e41b0000eb17837c24340175090fb681d01b0000eb070fb681f81b000039d8737e89'),
    bytes.fromhex('fa8b442414e804efffff85c0756f89f8e8f0edffff85c0756489f8e827eeffff85c075598a47270f'),
    bytes.fromhex('b7570ab93c000000240f74060fb6c06bc83c39d10f93c30f93c00fb6c089c5ba0100000089f9b880'),
    bytes.fromhex('6d2400ffd085f67435f644242c01750484db75258b44242c39c5750fd9442448d8d9dfe09e7717dd'),
    bytes.fromhex('d8eb02ddd8d94424488b6c242c89f7eb05bd01000000ff442428d95c2448896c242c89fee9b8feff'),
    bytes.fromhex('ff85f6750fff442434837c2434030f858ffeffff834c243802837c2424007510ff0568000000b803'),
    bytes.fromhex('000000e93f010000b940420f008b44244031d2f7f10fb64424548b9c248c0000000fafc339c2720b'),
    bytes.fromhex('ff056c000000e9c2000000837c244c057610ff0570000000b806000000e9fd000000f64424380274'),
    bytes.fromhex('1485f67510ff0560000000b808000000e9e200000031c031db899c840c0100004083f80f75f1c784'),
    bytes.fromhex('240c010000020000006b442418548b840460010000898424140100008b44240c898424180100008b'),
    bytes.fromhex('4424148984242c0100008b4424248984243c010000bb010000006bc33c8b807cc2e30085c0744243'),
    bytes.fromhex('83fb0f75edff05780000008b8424000c0000c70001000000b805000000eb6085db0f8518020000ff'),
    bytes.fromhex('0530000000ff442444837c2444200f85bcf6ffffe9090200008b3d1000000083e7010f8485000000'),
    bytes.fromhex('6b442404548a54247683ca10889404640100006b44241854808c046401000010ff44244cff057c00'),
    bytes.fromhex('0000b802000000ff7424388b5c24140fb6949ccc000000526b54240c548dbae80b00008d143c8b5c'),
    bytes.fromhex('24180fb69413b2f5ffff52ff74242cff742434ff74242050ff74242c8b4c24388b5424248b442428'),
    bytes.fromhex('e8c5eeffff83c420e958ffffff85f6744989f0e87eebffff89c5668b462866c1e80a83e007894424'),
    bytes.fromhex('2850506a016a0189f28b4c2424b800d92b00ffd05a59b8a0b92b00ffd08b4c242889ea8b442414e8'),
    bytes.fromhex('a0edffffff05640000008db424ac0000008dac24b00000008d84240c0100006a005556b990ae2b00'),
    bytes.fromhex('ffd185c07510ff0574000000b804000000e929ffffff6bdb3c8d837cc2e3006b542404548a4c2476'),
    bytes.fromhex('83c910888c14640100006b54241854808c146401000010ff44244c8d8b80c2e3008d14398bb43c10'),
    bytes.fromhex('010000893283c70483ff3075ec66c783b0c2e3000000c7837cc2e300020000006b4c241c188b9c24'),
    bytes.fromhex('9400000001d989018b74240c8971048b7c24048979088b5c241889590c8b7424248971108b7c240c'),
    bytes.fromhex('668b5f2866895c241489da66c1ea0a83e207c1e2088b74241009f28951148b7c241c8904bd000000'),
    bytes.fromhex('008b1d00000000ba0100000089d08a4c2404d3e009d88a4c2418d3e209d0a300000000ff44241cff'),
    bytes.fromhex('0580000000b801000000e940feffffff0534000000e9e3fdffff8b44241c81c4ec0b00005b5e5f5d'),
    bytes.fromhex('c35557565381ecd800000089c68954242031ed896c24388b1d6cf0e3008b3d1829b70031c0a30000'),
    bytes.fromhex('0000a304000000a308000000a30c000000a310000000a3140000008d442438508b5424248d442440'),
    bytes.fromhex('e8b3edffff89442428893424b800c92b00ffd031c0a300000000a304000000a308000000a30c0000'),
    bytes.fromhex('00a310000000a31400000083c40c31f681fb57020000776d85ff7469a16cf0e30039d8746081fe58'),
    bytes.fromhex('02000074586bc30c8ba878f0e3008b571c8b8070f0e30083e01f83f807753029d589e8b9f4010000'),
    bytes.fromhex('31d2f7f185d2751f81fd7f3e000077178b2d00000000ba0100000088c1d3e209ea89150000000043'),
    bytes.fromhex('81fb58020000750231db46eb8b8d5c243031ff897c240c8b7c2418397c240c0f84c60100008b0b8b'),
    bytes.fromhex('018b6b0483f802752a8b410c39e8752352526a016a0131d2b860b62b00ffd0ff0588000000595ec7'),
    bytes.fromhex('042407000000e95d0100008b43088944240489c1b8504c0c00ffd089c131c00fb6911c01000083f8'),
    bytes.fromhex('41741039d0730c8d14818b1239ea740a40ebe431c0890424eb07c70424010000008b7314833c2400'),
    bytes.fromhex('0f840c010000ff0584000000bf504c0c008b4c2404ffd7894424048b4b0cffd789c789e8e84de8ff'),
    bytes.fromhex('ff8944240889e8e8dee7ffff8944241cc1ee0889f18b54240889f8e88ceaffff8b4424040fb6801c'),
    bytes.fromhex('0100008944241031f631ff8b44241039c6733f83fe41743a8b4424048d04b08b0839e9742a85c974'),
    bytes.fromhex('2689c8e8f6e7ffff3944240875198a4152a801740347eb0f89c8e87be7ffff8b4c241c39c873ee46'),
    bytes.fromhex('ebb989fe83ff077605be0700000031ff8b44241039c7734883ff4174438b4424048d04b88b0885c9'),
    bytes.fromhex('743339e9742f89c8e8a1e7ffff394424087522668b512866c1ea0a89d083e00783e20739f2720e66'),
    bytes.fromhex('83f80774084289c8e884e9ffff47ebb089f289e8e878e9ffff83059800000002eb06ff058c000000'),
    bytes.fromhex('8b4b0c8b53086a406a006a006a00ff731055ff7424180fb64314508b442434e86eeaffffff44242c'),
    bytes.fromhex('83c31883c420e92cfeffff8b44242c81c4cc0000005b5e5f5dc35557565383ec1c8b6c2430a1a476'),
    bytes.fromhex('e50089442408ff0500000000a1b876e5008b3da476e5008b1d6cf0e3008b0d1829b70081fb570200'),
    bytes.fromhex('000f87b800000085c90f84b00000008b3504000000ba840ce40085f674096bd60c81c264f0e300c1'),
    bytes.fromhex('e00409f8408b3d0000000039c7752781fe57020000771f8b3a897c240c8b3d08000000397c240c75'),
    bytes.fromhex('0d8b7a048b150c00000039d77416a30000000031c0c68010000000004083f82075f389de8b491c8d'),
    bytes.fromhex('835802000029f0bf5802000031d2f7f76a01681000000089f0e8d9e6ffff5a59b8840ce40085db74'),
    bytes.fromhex('086bc30c0564f0e300891d040000008b108915080000008b4004a30c000000a1000000003d435055'),
    bytes.fromhex('547514a1040000003d524476317508a108000000487408ff0504000000eb50837c2408087522a10c'),
    bytes.fromhex('000000a801743a8b15b476e5000fb605c551510039c2723fff050c000000eb27837c240807751aa1'),
    bytes.fromhex('0c000000a8027411a1b876e50085c0751eff0510000000eb06ff050800000083ec0c55b800c92b00'),
    bytes.fromhex('ffd083c40ceb3e31c0a30000000031c98b54240889e8e886fbffff85c07426a110000000a801751d'),
    bytes.fromhex('ff0594000000b9010000008b54240889e883c41c5b5e5f5de95cfbffff83c41c5b5e5f5dc38b5424'),
    bytes.fromhex('0431c08b0c850000000085c974178b0c850000000039d1750cff059c000000b801000000c34083f8'),
    bytes.fromhex('0675d831c0c36690669066906690669066906690669066906690669066906690000000100404040d'),
    bytes.fromhex('0004001002020206090000000c101010020003001010101010100000010102020404040c18000000'),
    bytes.fromhex('021e1e0606020203010300050203040404000000031e1e1e1e1e1e1e021e001e1e1e1e1e1e000000'),
    bytes.fromhex('02010105050202030003000502030303040000000100000101000000000000000000010101000000'),
    bytes.fromhex('01000002020101010001000201020202020000000101010303010101010100040102020202000000'),
    bytes.fromhex('000102030405060708090b0b0c0d0e0f10'),
    b'\xcc' * 39,
    bytes(896),
))

# (field offset, PC-relative, address family, offset including ELF addend)
_RELOCATIONS = (
    (0x0006, True, 'page', 0x198e),
    (0x0015, True, 'page', 0x1b51),
    (0x00ba, False, 'page', 0x1c48),
    (0x02a0, False, 'page', 0x1c34),
    (0x03ed, False, 'page', 0x1d40),
    (0x040c, False, 'page', 0x1d90),
    (0x0413, False, 'page', 0x1d90),
    (0x0464, False, 'page', 0x1d98),
    (0x046f, False, 'page', 0x1d9a),
    (0x0479, False, 'page', 0x1d9c),
    (0x0483, False, 'page', 0x1d9d),
    (0x048d, False, 'page', 0x1d9e),
    (0x0497, False, 'page', 0x1d9f),
    (0x04a0, False, 'page', 0x1d40),
    (0x04a6, False, 'page', 0x1d30),
    (0x04f1, False, 'page', 0x1cb4),
    (0x072a, False, 'page', 0x1c20),
    (0x0791, False, 'page', 0x1d5c),
    (0x082f, False, 'page', 0x1c20),
    (0x097b, False, 'page', 0x1cbc),
    (0x099f, False, 'page', 0x1d70),
    (0x09a9, False, 'page', 0x1cc0),
    (0x09f2, False, 'page', 0x1c8c),
    (0x0a37, False, 'page', 0x1cc4),
    (0x0a48, False, 'page', 0x1cc8),
    (0x0a59, False, 'page', 0x1ccc),
    (0x0a68, False, 'page', 0x1cb8),
    (0x0a79, False, 'page', 0x1c94),
    (0x0a8e, False, 'page', 0x1bc4),
    (0x0a9c, False, 'page', 0x1c98),
    (0x0bee, False, 'page', 0x1c20),
    (0x0c08, False, 'page', 0x1c34),
    (0x0c30, False, 'page', 0x1ba0),
    (0x0d40, False, 'page', 0x1bf8),
    (0x0d51, False, 'page', 0x1c34),
    (0x0d86, False, 'page', 0x1ce8),
    (0x0e06, False, 'page', 0x1cd8),
    (0x0e2d, False, 'page', 0x1cdc),
    (0x0e54, False, 'page', 0x1c0c),
    (0x0e88, False, 'page', 0x1ce0),
    (0x0ecd, False, 'page', 0x1ce4),
    (0x0ee6, False, 'page', 0x1cec),
    (0x0f7a, False, 'page', 0x1cf0),
    (0x0f90, False, 'page', 0x1cf4),
    (0x1028, False, 'page', 0x1cf8),
    (0x1040, False, 'page', 0x1cfc),
    (0x11cb, False, 'page', 0x1ba0),
    (0x129e, False, 'page', 0x1be4),
    (0x12ae, False, 'page', 0x1bd0),
    (0x12b7, False, 'page', 0x1bf8),
    (0x1382, False, 'page', 0x1d08),
    (0x13b2, False, 'page', 0x1d0c),
    (0x13c4, False, 'page', 0x1d10),
    (0x13df, False, 'page', 0x1d00),
    (0x1457, False, 'page', 0x1d18),
    (0x1479, False, 'page', 0x1cd0),
    (0x1493, False, 'page', 0x1c90),
    (0x14c6, False, 'page', 0x1d1c),
    (0x156e, False, 'page', 0x1d04),
    (0x1598, False, 'page', 0x1d14),
    (0x1655, False, 'page', 0x1d44),
    (0x165b, False, 'page', 0x1d5c),
    (0x1677, False, 'page', 0x1d5c),
    (0x1681, False, 'page', 0x1d20),
    (0x1691, False, 'page', 0x1cd4),
    (0x16ce, False, 'page', 0x1d44),
    (0x16d3, False, 'page', 0x1d48),
    (0x16d8, False, 'page', 0x1d4c),
    (0x16dd, False, 'page', 0x1d50),
    (0x16e2, False, 'page', 0x1d54),
    (0x16e7, False, 'page', 0x1d58),
    (0x170e, False, 'page', 0x1d44),
    (0x1713, False, 'page', 0x1d48),
    (0x1718, False, 'page', 0x1d4c),
    (0x171d, False, 'page', 0x1d50),
    (0x1722, False, 'page', 0x1d54),
    (0x1727, False, 'page', 0x1d58),
    (0x1782, False, 'page', 0x1d5c),
    (0x1793, False, 'page', 0x1d5c),
    (0x17e1, False, 'page', 0x1d28),
    (0x1840, False, 'page', 0x1d24),
    (0x1943, False, 'page', 0x1d38),
    (0x194c, False, 'page', 0x1d2c),
    (0x19a8, False, 'page', 0x1ca0),
    (0x19d9, False, 'page', 0x1d64),
    (0x19f7, False, 'page', 0x1d60),
    (0x1a0f, False, 'page', 0x1d68),
    (0x1a1e, False, 'page', 0x1d6c),
    (0x1a27, False, 'page', 0x1d60),
    (0x1a2f, False, 'page', 0x1d70),
    (0x1a53, False, 'page', 0x1d70),
    (0x1a73, False, 'page', 0x1d64),
    (0x1a7b, False, 'page', 0x1d68),
    (0x1a83, False, 'page', 0x1d6c),
    (0x1a88, False, 'page', 0x1c80),
    (0x1a94, False, 'page', 0x1c84),
    (0x1aa0, False, 'page', 0x1c88),
    (0x1aa9, False, 'page', 0x1ca4),
    (0x1ab7, False, 'page', 0x1c8c),
    (0x1ad2, False, 'page', 0x1cac),
    (0x1ae0, False, 'page', 0x1c8c),
    (0x1af3, False, 'page', 0x1cb0),
    (0x1afb, False, 'page', 0x1ca8),
    (0x1b12, False, 'page', 0x1d5c),
    (0x1b28, False, 'page', 0x1c90),
    (0x1b32, False, 'page', 0x1d34),
    (0x1b5e, False, 'page', 0x1d44),
    (0x1b69, False, 'page', 0x1d44),
    (0x1b73, False, 'page', 0x1d3c),
)

LABELS = {
    'story_entry': 0x10,
    'story_is_ours': 0x1b55,
    'trade_call': 0x1992,
    'trade_entry': 0x0,
}
