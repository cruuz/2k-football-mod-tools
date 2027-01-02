"""The arrowhead star at tagged players' feet, in white and the player's team colour (USA Xbox executable).

Beta 58 changed only FUN_00075d40. That is insufficient: FUN_000f9030
encodes ordinary CPU bodies as controller 8; FUN_000f9320 passes (user == 8)
in eax; FUN_000f8880 skips the controller model when eax is nonzero. Its
normal controller model is a circular ring, regardless of the resource name.

The fixed pass wraps the frame call at 0x64F21, keeps the retail circles and
their predicate unchanged, then draws the star of every tagged active entity.

Beta 81: five arms at 72 degrees, each a white-to-silver arrowhead with a
smaller team-colour arrowhead nested behind it, near-black edges, a team-colour pentagon in the middle and a soft
team-colour glow that fades to nothing (tools/player_star/shape.py). All stars of a frame are one quad list with a
colour per vertex: every glow first, then every star, painted in order without depth writes. Where a star covers few
pixels (from the line of scrimmage outwards in the standard camera) every point moves towards a simpler shape: thick
white points around one solid star in the club's colour, no glow. The outline star
(outline_star_v5, both variants), badge C and every earlier revision are recognised legacy that apply() upgrades.

The team is the side the entity plays for (entity+0x38, stamped by the game for every play), so a trade or a
signing needs nothing here. The side's staged team record (0xB30864 home, 0xB30A58 away) gives the club by its
two-digit art code (+0x10C); historic teams (kind 4 at +0x128) wear their club's colours. Created teams, all-star
teams and anything unknown get the green picked for the design. star_colours holds the three shades of each club.

The tag is read from entity+0x3C -> record+0x53 bit 0 directly, independently of controller assignment
and the nine-entry replay/controller queue. The 22-entity bound is the physical
array capacity.

FUN_00061730 -> FUN_000c3c60 copies all 21 dwords of each roster record into
0xB30C4C/0xB321A0. FUN_001d2620/001d27a0 installs these pointers at entity+0x3C.
The ROST relocator 0xE5E70 changes pointers only; the padding tag survives.

All mutable draw state is stack-local. Ten small, pinned, unreferenced code
spans hold original instructions and immutable data. The controller
material is copied, whitened/untextured, uncullable and without depth writes; the shared material
is never modified. See tools/player_star/runtime.S and tools/player_star/AUDIT.md.
"""
from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from .nfl2k5_bump_strength import _sections, _section_for_offset, section_digest

IMAGE_BASE = 0x10000
GATE_VA = 0x75D40
GATE_SIZE = 0x50
RETAIL_GATE = bytes.fromhex(
    "a150fce50085c0568bf17509a190fce50085c074378b460c8338ff75288bcee86c8e100085c0751d833e00741f"
    "a180ffe50085c0740f833db802e6000e7406807e2c067407b8010000005ec333c05ec3")
# Exact beta-58..60 predicate: recognized for explicit upgrade, never called applied.
LEGACY_GATE = bytes.fromhex("a150fce5000b0590fce5007442a180ffe5008b510c833aff7533833900741385c0742a833db802e6000e742180792c06751b8b513c85d2740ff64253017409803d2128ba00097205e9438e1000b001c3")
TAG_RECORD_OFFSET = 0x53
TAG_BIT = 1
PLAYER_RECORD_SIZE = 0x54
ENTITY_RECORD_OFFSET = 0x3C
ENTITY_LIST_VA = 0xE60268
ENTITY_LIMIT = 22
# Compatibility receipt key used by the roster writer; this is now the physical
# on-field bound, not a quota on tags or on the retail controller queue.
STAR_LIST_LIMIT = ENTITY_LIMIT
STAR_COUNT_VA = 0xBA2821
STAR_LIST_VA = 0xBA2824
RETAIL_STAR_LIST_LIMIT = 9
DRAW_CALL_VA = 0x64F21
RETAIL_DRAW_CALL = bytes.fromhex("e8fa430900")
RETAIL_DRAW_VA = 0xF9320
DRAW_READY_VA = 0xBA2818
DRAW_VISIBLE_VA = 0xBA281C
MATERIAL_VA = 0xBA28AC
CALL_SITES = ((0x7604A, bytes.fromhex("e8f1fcffff")),
              (0xF90AA, bytes.fromhex("e891ccf7ff85c0")))

CAVE_PINS = {
    0x372D40: '09f95f5f7227f5cc7ba846861bbd763a001b858ad10411298f5ed517758a4ad8',
    0x3DDD50: 'f6984ec8423041706c60868d6a059d2544c5e318b59af52a36d93080ebc71642',
    0x38B0D0: '00967d119728b8827fe63a07f631bffb62f14881b7b5c7be4beffa1c7962f168',
    0x2C9110: '7931044340b34b9b5424a04e511ced65e483e36a690061be7625c960c73801b8',
    0x31E650: '27ee7af3ecd76e1ceace682009c4fb62fef554159bbb90f52d5fdc1353c641c4',
    0x3F4640: '4dcc041c0c42f744bd7940291ba1cdcbc70c97f5c2438ed0d8047821a47df032',
    0x397E50: '32e52b4e5cb31c5c542f293a4dd2d88cd95a73e27eee77beeee083082a940fbc',
    0x387BD0: 'fe9cb680d97922cea7e0fc61ea3ee4503cef65ca097039cf591aad83e605a8ce',
    0x3DE4B0: '679ab3d6a238524c547ccf076a3fcf99b637e6edbc9bc10ffe7b74abce82e5f3',
    0x3E2070: '811ab5b1745f5a666f9395b1edf80742e39910976caa42b1391435df179aa960',
}
# beta 81's arrowhead star added five spans; every earlier revision left them retail.
ADDED_CAVES = (0x3F4640, 0x397E50, 0x387BD0, 0x3DE4B0, 0x3E2070)

# Exact first working outline, including every padding byte in all five spans.
# This is upgradeable legacy, never a current installation. Mixed revisions
# still fail closed. These hashes must not be regenerated with the runtime.
LEGACY_OUTLINE_PINS = {
    0x372D40: 'cdaa9cdf8012971b6b593dab7402d7977d11d5b8c86fd5f803bbf73d4eaa035f',
    0x3DDD50: '6a6dc9e7bce122045d45644fd533d4a9aecf6771f1258321686374834c39c1ad',
    0x38B0D0: 'b561ed25a4e6559ac950c490b2e3512ffbb90a3f486ff97a3db5630b3de30712',
    0x2C9110: '38a66c817ae8dc5c52a794cee68539b52287b8ce9b503f2daa98e5078420dc0a',
    0x31E650: 'b4f9425772ae0095aad09c5b881c807ec661138f5e90d29c64b2b3c25ec58632',
}

# Exact beta-61..64 bold hollow renderer, including all span padding. Keep
# historical hashes separate from generated bytes so rebuilding cannot bless
# an unknown revision as upgradeable.
LEGACY_BOLD_OUTLINE_PINS = {
    0x372D40: '9928529a3ec0b62472b0ea0990e1b6c2f66c3c98684e0dbc4cfdcf1d6623a493',
    0x3DDD50: '37d433059204343a117c07200d2b5a5fbdd952c089bd2282d334915be9c8fa30',
    0x38B0D0: 'b561ed25a4e6559ac950c490b2e3512ffbb90a3f486ff97a3db5630b3de30712',
    0x2C9110: '59d64fae0f69755fcd3eeb8e382cd698e955dacc5e39bc130b89160e3ed32791',
    0x31E650: 'a4c2876d6f9e8245c99ad61750f81765498ca33e1dbce279e68051defb0ad6f6',
}

# Exact beta-65..76 filled white star with the near-black edge (filled_contrast_v3), all span padding
# included: upgradeable legacy since job r1's gold badge. Never regenerated with the runtime.
LEGACY_FILLED_PINS = {
    0x372D40: '9928529a3ec0b62472b0ea0990e1b6c2f66c3c98684e0dbc4cfdcf1d6623a493',
    0x3DDD50: '37d433059204343a117c07200d2b5a5fbdd952c089bd2282d334915be9c8fa30',
    0x38B0D0: 'b561ed25a4e6559ac950c490b2e3512ffbb90a3f486ff97a3db5630b3de30712',
    0x2C9110: '59d64fae0f69755fcd3eeb8e382cd698e955dacc5e39bc130b89160e3ed32791',
    0x31E650: '048139c681671049ccf4802cdef45fe1eac19a2e22225214c59c96e053116130',
}

# Exact job r1 badge C (gold_badge_v4: gold star, white rim, beta 76 cfa188ab7), all span padding included:
# upgradeable legacy since the km2 outline star. Never regenerated with the runtime.
LEGACY_BADGE_C_PINS = {
    0x372D40: '4c07f605f09d141eb9c5197390a3d14dce9fa10612e6bb3681edbcff7b58ed9c',
    0x3DDD50: '37d433059204343a117c07200d2b5a5fbdd952c089bd2282d334915be9c8fa30',
    0x38B0D0: 'b561ed25a4e6559ac950c490b2e3512ffbb90a3f486ff97a3db5630b3de30712',
    0x2C9110: '59d64fae0f69755fcd3eeb8e382cd698e955dacc5e39bc130b89160e3ed32791',
    0x31E650: 'b0ce7c90dd47aa82ab3ffcdfdd47f29ec65774782e0b4ecb752ec614c11fe718',
}

# Exact job km2 outline star (outline_star_v5, betas 76 to 81 candidates), all span padding included, in its two
# variants: upgradeable legacy since the arrowhead star. Never regenerated with the runtime.
LEGACY_OUTLINE_STAR_PINS = {
    0x372D40: 'aaede1626ad46dc5331961402276cb209eeda00c19dbfcb72c14523b5d999073',
    0x3DDD50: 'ec4565ba63bbdddade3dd27734f63546e215860de93404804eb9fc72f2ecee83',
    0x38B0D0: '9993a6589f360afe15b17201aef9f7a30d694dfe41d95a12837340451d9574db',
    0x2C9110: '6c8c3edddcce2cd31818ee85b72d883dabd86a3a4553141ca289866ebb1290e6',
    0x31E650: '5da793b34f9755e65d679989beb269298db9672963a6a7c5d7b4e83eaa288ade',
}
LEGACY_OUTLINE_STAR_PLAIN_PINS = {**LEGACY_OUTLINE_STAR_PINS,
    0x31E650: '6cbe5b16f3fd01410a68314245114b1c3e9fcc637f9522d4a30426f324ab1f0d'}

# Exact arrowhead star of the beta 81 test discs of 12/22 and 12/23, all ten spans: it kept one value 64 KB behind its
# frame ([ebp+0xff06]) and stopped the game where nothing is mapped there. Upgradeable. Never regenerated.
LEGACY_STRAY_STORE_PINS = {
    0x372D40: 'f75ffb4837470a78c1a88714a703f993f00ca1b6efc679adf287d6538443d25a',
    0x3DDD50: '04b2acf0b3322986fd60b46b94f10d5fb886401e465ad45a544c70988589a04a',
    0x38B0D0: '8a9f7eb7c8e25c90ad6bd3190a66fa9f2e702d98c3db94962a280e6d48cb900a',
    0x2C9110: '65434382f647f3054de907a04df762d0c948c4b533d2a673164ed11aa3bd7e2e',
    0x31E650: '7e1c0914b131d876bb4c9fe1c19466e439e392df3722b5cf7cde69e62cd84c7c',
    0x3F4640: 'bf5b53d987d23131cecb8e412a140bc1e88026dce345fedaf3c9bf1e2c7939fc',
    0x397E50: 'a19da04a7f0b7ec6137b64ef401a75043089c52ea01a49eba8c1c1efb5bf2d9e',
    0x387BD0: '7028d4976b56f277d0a1d2caf7c394a018208725dee64bc6533093535767616e',
    0x3DE4B0: '986daaa3668e8a67ed8e69a38c25499aaa9335c5befc8e76e31796815a1dcee9',
    0x3E2070: 'bb20ac41d6532664b4bbfab80bd79b21717945aa41f0850c75e69bc49682c34f',
}

# (revision, pins, renderer) of every earlier star this module upgrades.
LEGACY_REVISIONS = (
    ('thin_v1', LEGACY_OUTLINE_PINS, 'white_star_outline'),
    ('bold_contrast_v2', LEGACY_BOLD_OUTLINE_PINS, 'white_star_outline'),
    ('filled_contrast_v3', LEGACY_FILLED_PINS, 'white_star_filled'),
    ('gold_badge_v4', LEGACY_BADGE_C_PINS, 'gold_star_white_rim'),
    ('outline_star_v5', LEGACY_OUTLINE_STAR_PINS, 'white_outline_star_under_edge'),
    ('outline_star_v5', LEGACY_OUTLINE_STAR_PLAIN_PINS, 'white_outline_star'),
)
RENDERER, RENDERER_REVISION = 'team_arrowhead_star', 'team_arrowhead_v6'

# BEGIN GENERATED RUNTIME
SYMBOLS = {
    'frame_loop': 0x372D79,
    'frame_next': 0x372D9F,
    'frame_pass': 0x372D70,
    'frame_return': 0x372D69,
    'frame_visible': 0x372D6A,
    'star_arm': 0x38B107,
    'star_arm_done': 0x31E685,
    'star_arms': 0x38B0F1,
    'star_begin': 0x3F4769,
    'star_begin_copy': 0x3DDD50,
    'star_between': 0x3DE528,
    'star_clamp': 0x3DE53E,
    'star_colours': 0x3F4640,
    'star_draw': 0x397E50,
    'star_far': 0x31E690,
    'star_far_1': 0x3F477F,
    'star_far_2': 0x387C81,
    'star_far_end': 0x3DE534,
    'star_frame': 0x372D40,
    'star_glow': 0x31E650,
    'star_group': 0x31E668,
    'star_group_2': 0x3E20A6,
    'star_half': 0x3E20BA,
    'star_half_done': 0x3E20C5,
    'star_metre': 0x2C9110,
    'star_mix': 0x3E20D8,
    'star_open': 0x3DDD78,
    'star_open_2': 0x38B0D0,
    'star_palette': 0x397EC0,
    'star_pass_done': 0x38B0D9,
    'star_scale': 0x3F4797,
    'star_shade': 0x387C49,
    'star_size': 0x2C9114,
    'star_size_2': 0x3E2070,
    'star_solid': 0x3DE4B0,
    'star_step': 0x3F4793,
    'star_submit': 0x387C3A,
    'star_team': 0x397E73,
    'star_vertex': 0x387BD0,
}

# (VA, capacity, original generated code or immutable geometry)
CAVES = (
    (0x372D40, 118, bytes.fromhex(
        "e8db65d8ff833d1828ba0000741b833d1c28ba00007412e864faceff85c0740ae8cbabd0ff85c07501c360e808b00600"
        "8b356802e6006a165f85f60f8458830100837e480075188b463c85c07411f6405301740b837e04007405e8b15002008b"
        "76304f75d4e92f830100"
    )),
    (0x3DDD50, 83, bytes.fromhex(
        "6a20596a00576a08f3a5834d98ff8365b0008165e0ffffeff0ff450cba01000000e82af5c4ff61c35a89e081ec000100"
        "0083e4f08dac248000000089453c31db895d0ce938d3faff"
    )),
    (0x38B0D0, 83, bytes.fromhex(
        "c745040000b040ffe283f3010f858e7cfeff395d0c7405e81419caff8b653c61c3b850e6310085db7405b8b0e43d0089"
        "45386a048f45348b7538db4534d80d93473f00d9fbd95d18d95d1ce94835f9ff"
    )),
    (0x2C9110, 106, bytes.fromhex(
        "0000c842d98238010000d88238020000d80d84414e00d95d1456578d7d4031f6d9451083fe017506d80510912c00d95d"
        "00d9451483fe027506d80510912c00d95d08e8591cd6ff89c18d550057e8de19d6ffddd883c7104683fe0372c3e9fe8e"
        "1100"
    )),
    (0x31E650, 84, bytes.fromhex(
        "600000040000000081afc45000fa006e7faf3c5000000000ad85c074180fb6f801ef89c181e100ff0000894d28c1e810"
        "e9213a0c00ff4d340f8979ca060061c3f646070174038b4606894704e9de600d00"
    )),
    (0x3F4640, 350, bytes.fromhex(
        "7f62db4526a62a1a716e56e6331bb1221279df5e7aaa224077162cff833dcc4a008c3200ffbb40cf8500885a005787ff"
        "0041e6002c9c82a2fd144ffb0030b5ff833dcc49008c3200709afe024cfc0034abffbb3dcc84008b5b0082d9ff12b6ff"
        "0080bafd9a3fca6202894201ffe43dccaf008f77008c7af13718e320109afff33dccc0008e8300d369989e2e5f6d1e41"
        "6e4ef4300cc6210887d3e5ee8dbcd3408aadec7850b83e147d2a0e9ad1295573173a4e0fbcbcbd8383865b585b7e8a20"
        "675d1147400b82d9ff12b6ff0080baff833dcc49008c3200ffba3dcc8400895b003d3dff0000cc00008b74e2a428be69"
        "1880476e56e6331bb1221279e8c89ed295449866256060dc2525a71b18717092ff003cff0028ad785cff2800eb1800a0"
        "dfff7da4e00078a200837d0c00750f608b35ac28ba008d7d80e9d295feffc30fb6460683e007c1e005e84ad9feffe9ee"
        "34f9ff7cd9a03f0c9fc53a"
    )),
    (0x397E50, 217, bytes.fromhex(
        "60e813c905008b5604d98230010000d88230020000d80d84414e00d95d10e8a112f3ff6a2058b96408b300817e3820fc"
        "e5007405b9580ab300f78128010000fbffffff752b8b910c01000085d274210fb74a020fb7126bd20a8d940af0fdffff"
        "83fa257504b21feb0583fa1f730289d08db4c040463f008d7d40b9000000ffb8100b09ffabab8b460309c8abab89c283"
        "c8ffabb8cbbca9ffabafaf80ee207302b6008d8200000081ab80ee287302b6008d8200000001ab8d7d688b460389078b"
        "06e97a67f8ff"
    )),
    (0x387BD0, 208, bytes.fromhex(
        "0fbe060fbe5602e84c6905000faf45748945200fb646010fb65603e83869050089452483c604db4520db4524d9c1d84d"
        "18d9c1d84d1cdec1d80d97473f00d84510d95d00d84d18d9c9d84d1cdee1d9c0d80d97473f00d84514d95d088b07a3ac"
        "b2a6003b47047511ddd889e9e82f4ecaff4b758ce97ca405008b452c85c0741edb4528d84d18dec1da4d2cdb5d308b45"
        "30c1f80e83e880e8d2680500eb0cddd8837d240119c040c1e008e859a40500ebb98947048b06e8a96805008945588b46"
        "06e89e68050089455ce953340000"
    )),
    (0x3DE4B0, 173, bytes.fromhex(
        "4000000400000000e328dd31002800311d2823314000008800f800ff43a955812874151f00b4007d00a40096316f374e"
        "1e48fb00007200004800000400000000e920dd31002000311720233150b17e8400f200f43ea848802a80253a00c0009c"
        "5872ba84009e00862c6e384c1e520200007b00000000000029c20faf5570c1e00801d0c389078b4570e99a3b000099f7"
        "d221d03d000100007605b800010000c3"
    )),
    (0x3E2070, 168, bytes.fromhex(
        "d94550d86540d94564d86544dec9d94560d86540d94554d86544dec9dee9d9e1db5d70b8800200002b4570e89ec4ffff"
        "8945705f5ec30fb6c8894d2c0fb6cc894d7889757c6a018f45748b5d7883e37fe90b5bfaff0fba7578070f8398c5f3ff"
        "8b757cf75d74ebe28945306a03590fb6040f0fb6540f0429c20faf5530c1fa0801d08881acb2a6004979e3a1acb2a600"
        "0d000000ffc3"
    )),
)
# END GENERATED RUNTIME

PATCHED_DRAW_CALL = b"\xe8" + struct.pack("<i", SYMBOLS['star_frame'] - DRAW_CALL_VA - 5)
# Pin both unchanged producer/consumer bodies, not just the former gate.
CONTEXT_HASHES = (
    (0xF9030, 735, 'dd1061ca291cf6defecbcbb80f1453051cbe6bfac056b06bb0aa90fd115db9fb'),
    (0xF9320, 420, '54ebe23ac6eb2065e3a40e36af05673f32e6e40fbd23ee4ba6db751fb50188f5'),
)
PINS = (*CALL_SITES,
        (0x64F18, bytes.fromhex("e823ea010085c07505")),  # replay camera branch before the hook
        (0x2CA70, bytes.fromhex("ff0584b2a6008b11a17cb2a6008910")),
        (0x2D2A0, bytes.fromhex("558bec5356578bf9e8b3eeffff")),
        (0x2CA00, bytes.fromhex("e87bffffff")),
        (0x61769, bytes.fromhex("e8f2240600")),
        (0x617A4, bytes.fromhex("e8b7240600")),
        (0xC3C70, bytes.fromhex("8d7a543bd78b34998bc2")))


class PlayerStarError(ValueError):
    """Foreign code or an incomplete star patch; no bytes are changed."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PlayerStarError(message)


def _offset(payload: bytes, va: int) -> int:
    for section in _sections(payload):
        if section.virtual_address <= va < section.virtual_address + section.raw_size:
            return section.raw_offset + va - section.virtual_address
    raise PlayerStarError(f"VA 0x{va:x} is in no file-backed section")


def _read(payload: bytes, va: int, size: int) -> bytes:
    off = _offset(payload, va)
    section = _section_for_offset(_sections(payload), off)
    _require(off + size <= section.raw_offset + section.raw_size, 'site crosses section boundary')
    result = payload[off:off + size]
    _require(len(result) == size, 'truncated site')
    return result


def sites() -> list[tuple[str, int, bytes]]:
    """Complete declared replacement spans, including unchanged cave padding."""
    return [('controller_gate', GATE_VA, RETAIL_GATE),
            ('star_frame_call', DRAW_CALL_VA, PATCHED_DRAW_CALL),
            *((f'star_runtime_{va:x}', va, code + b'\x90' * (size-len(code))) for va, size, code in CAVES)]


def _context(payload: bytes, va: int, size: int) -> bytes:
    """The game's own code beside the star. Beneath it: the one read our ring of a tapped sprint replaces (hf812)."""
    from . import nfl2k5_human_tap_burst as burst
    data = bytearray(_read(payload, va, size))
    _, hook, before = burst.RING_HOOK
    at = hook - va
    if 0 <= at and at + len(before) <= size and data[at:at + len(before)] != before and burst.status(payload) == 'applied':
        data[at:at + len(before)] = before
    return bytes(data)


def _installed(payload: bytes) -> bool:
    return all(_read(payload, va, len(code)) == code for _, va, code in sites())


def _legacy_revision(payload: bytes) -> tuple[str, str] | None:
    """(revision, renderer) of an exact earlier star; the spans it never used must still be retail."""
    hashes = {va: hashlib.sha256(_read(payload, va, size)).hexdigest()
              for va, size, _ in CAVES}
    if hashes == LEGACY_STRAY_STORE_PINS:
        return 'team_arrowhead_v6_stray_store', 'team_arrowhead_star'
    if any(hashes.pop(va) != CAVE_PINS[va] for va in ADDED_CAVES):
        return None
    return next(((revision, renderer) for revision, pins, renderer in LEGACY_REVISIONS if hashes == pins), None)


def status(payload: bytes) -> str:
    """retail / legacy (beta-58..64 gate or outlines, beta-65 white star, beta-76 badge C, the outline star,
    the first arrowhead star with the stray store) / applied / foreign.

    Mixed or modified sites are foreign. 'applied' always means the complete arrowhead star. The existing
    star-only legacy arm in the build dispatcher upgrades all recognized earlier revisions through apply().
    """
    from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus change words in our places; read beneath them
    payload = menu_areas.underlying_view(payload)
    try:
        if payload[:4] != b'XBEH' or struct.unpack_from('<I', payload, 0x104)[0] != IMAGE_BASE:
            return 'foreign'
        changed_pins = {va for va, pin in PINS if _read(payload, va, len(pin)) != pin}
        if changed_pins:
            # Practice reserves replaces the complete staging routine, including
            # these two retail call locations. Its exact body still invokes the
            # pinned full-record copier, preserving the tag at record +0x53.
            from . import nfl2k5_practice_reserves as reserves
            if (not changed_pins <= {0x61769, 0x617A4}
                    or reserves.status(payload) not in ('applied', 'previous')):   # b81: released discs without the table fix
                return 'foreign'
        if any(hashlib.sha256(_context(payload, va, size)).hexdigest() != pin
               for va, size, pin in CONTEXT_HASHES):
            return 'foreign'
        gate = _read(payload, GATE_VA, GATE_SIZE)
        call = _read(payload, DRAW_CALL_VA, 5)
        if gate == RETAIL_GATE and _installed(payload):
            return 'applied'
        if gate == RETAIL_GATE and call == PATCHED_DRAW_CALL and _legacy_revision(payload):
            return 'legacy'
        if call != RETAIL_DRAW_CALL or any(
                hashlib.sha256(_read(payload, va, size)).hexdigest() != CAVE_PINS[va]
                for va, size, _ in CAVES):
            return 'foreign'
        if gate == RETAIL_GATE:
            return 'retail'
        if gate == LEGACY_GATE:
            return 'legacy'
    except (PlayerStarError, ValueError, struct.error, IndexError):
        pass
    return 'foreign'


def read_settings(payload: bytes) -> dict[str, object]:
    state = status(payload)
    legacy = _legacy_revision(payload) if state == 'legacy' else None
    revision, renderer = ((RENDERER_REVISION, RENDERER) if state == 'applied' else
                          legacy or ('gate_only' if state == 'legacy' else 'none', 'none'))
    return {'status': state, 'renderer': renderer, 'renderer_revision': revision,
            'tag': 'roster record +0x53 bit 0' if state in ('applied', 'legacy') else 'none',
            'star_list_limit': ENTITY_LIMIT if state == 'applied' or legacy else 0,
            'retail_controller_capacity': RETAIL_STAR_LIST_LIMIT,
            'needs_upgrade': state == 'legacy'}


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    state = status(payload)
    if state == 'applied':
        return payload, {'already_applied': True, 'edits': [], 'changed_bytes': 0, **read_settings(payload)}
    _require(state in ('retail', 'legacy'), f'player-star sites are {state}; refusing')
    previous_renderer = read_settings(payload)['renderer_revision']
    buf = bytearray(payload)
    sections = _sections(payload)
    touched: set[int] = set()
    edits = []
    for label, va, after in sites():
        off = _offset(payload, va)
        before = payload[off:off+len(after)]
        if before == after:
            continue
        buf[off:off+len(after)] = after
        touched.add(_section_for_offset(sections, off).index)
        edits.append({'label': label, 'va': hex(va), 'file_offset': hex(off), 'bytes': len(after),
                      'before_sha256': hashlib.sha256(before).hexdigest(),
                      'after_sha256': hashlib.sha256(after).hexdigest()})
    for section in sections:
        if section.index in touched:
            d = section.header_offset + 36
            buf[d:d+20] = section_digest(bytes(buf), section)
    patched = bytes(buf)
    _require(status(patched) == 'applied', 'post-apply verification failed')
    return patched, {'edits': edits, 'changed_bytes': sum(a != b for a, b in zip(payload, patched)),
                     'sections_repinned': sorted(touched), 'upgraded_from': state,
                     'upgraded_renderer': previous_renderer,
                     'controller_gate_restored': _read(payload, GATE_VA, GATE_SIZE) == LEGACY_GATE,
                     'caves': [{'va': hex(va), 'bytes': size} for va, size, _ in CAVES],
                     'runtime_storage': 'stack only', **read_settings(patched)}
