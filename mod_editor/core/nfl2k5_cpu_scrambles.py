"""One CPU pocket escape lottery threshold. EXPERIMENTAL / UNWITNESSED.

At 0x19C36C in the passing AI 0x19BB60, the timer-gated pressure branch
uses 0.25 * effective Scramble as its escape probability. The game reaches that lottery only when its own threat
value is between 0.8125 and 0.925 and an earlier lottery passed (0x19C09D, 0x19C12F, 0x19C352). Modern then reads the
game's smoothed pocket pressure (0xBE47C0): below 0.70 in the first 2.5 seconds after the snap, while that reading is
still building, there is no escape lottery; at 0.70 or more the factor is 0.3125; below 0.70 after 2.5 seconds the
pocket is clean and the factor is 0.50 (b81 I46: after the reads are exhausted, take the open lane instead of standing
in a clean pocket). The clean-pocket factor therefore only matters on snaps where the game's own threat value has already
entered the window above; whether that happens in a truly clean pocket has to be witnessed in a played game. This is
not calibrated to NFL game averages.
Neither the roster parity bit nor the slow-QB acceleration owner is changed.
"""
from __future__ import annotations
import struct
import sys
from types import SimpleNamespace
from . import nfl2k5_rules_patch as patch
from . import nfl2k5_cpu_scrambles_code as assembly

OWNER = "nfl2k5_cpu_scrambles"
REQUESTS = ((OWNER, "code", 128, 16), (OWNER, "read_only", 4, 4))
DEFAULTS = {}
RETAIL_FACTOR, MODERN_FACTOR = 0.25, 0.3125
# b81 I46: the escape factor after 2.5 s in a clean pocket; the float lives in the code (``clean_factor`` in the .S)
CLEAN_FACTOR = struct.unpack_from("<f", assembly.CODE, assembly.LABELS["clean_factor"])[0]
BETA80_FACTOR = struct.pack("<f", 0.50)
# b81 I46: the revision that shipped on the beta 81 preview disc and in v0.8 (0.3125 under pressure, 0.25 late clean).
_PRE_I46 = SimpleNamespace(
    CODE=bytes.fromhex("9c50833db802e6000e7555833db402e60004754c8b470c85c074458338ff75408b473c85c0743980"
                       "7835007533a1c047be003d0000807f73273d3333333f7318a19c02e60085c0741781781000002040"
                       "730eddd8d9eeeb0ed80d00000000eb06d80d6c694e00589dc3"),
    RELOCATIONS=((90, 1, "factor", 0),),
)
BUILD_CAPTION = "CPU QB scrambles: retail / modern (experimental)"
HELP_TEXT = ("EXPERIMENTAL / UNWITNESSED. Changes only the CPU quarterback's escape chance when the game already "
             "judges the rush dangerous. In the first 2.5 seconds after the snap, while the game's own pressure reading "
             "is still building, there is no escape lottery. Once that reading is high the chance rises from 0.25 to 0.3125 "
             "times effective Scramble; after 2.5 seconds in a clean pocket the chance is 0.50 times effective Scramble. "
             "Human quarterbacks are unchanged. NFL-average scrambles per game are not established.")
HOOKS = (("threshold", 0x19C36C, bytes.fromhex("d80d6c694e00"), b"\xe8"),)
GUARDS = (
    (0x19bb60, 2510, "fdc6a3131d3475c3583cbbc91857d24c02599ef3b29772f8b3e9dedd15cb7aef"),
    (0x197de0, 34, "52a717fa87327f72b042ad47877fc27d7778ed08b64b811fa9e07b69c56508ee"),
    (0x48b90, 41, "093cf53c774b31825b84db51c0e070a603606c6f6b4cce2ee7a9381e9e9f004e"),
    (0x198530, 14, "0bea881549322f1a27f9d2797abb2ab06773a3121c0aa00186e0975c94a7d693"),
    (0x198540, 154, "19a02acb3a9aa11f62959327dba672e681420dfcb8bf91ca66f34d39f1a9f87b"),
    # Defensive try owns the intervening five-byte call at 0x2E3786.
    (0x2e36f0, 150, "25c860230ce2276fd5d8eefb18d6e2959f057e013c69305d179d3714499b7371"),
    (0x2e378b, 79, "62a564fd710e1dfbf70828c3bf68b17ee4bcf8d63e73b2194fdd4ce0764e4fd2"),
    (0x4e696c, 4, "75e253f50979177eba47b2d0805ad36038789108924514d2a761a70de057d16f"),
)


def validate_neighbors(payload, image):
    # The five-byte call excluded from GUARDS must be retail or the complete
    # verified defensive-try owner; a plausible branch alone is insufficient.
    if image.read(0x2E3786, 5) != bytes.fromhex("e805f3ffff"):
        from . import nfl2k5_defensive_try as defensive_try
        if not defensive_try.installed(payload):
            raise ValueError("Foreign defensive-try neighbor at 0x2E3786")


def neighbor_sites(payload):
    # b776-ai2: the CPU QB reads owner hooks 0x19B7D3 (outside), 0x19BC72 and 0x19BD8C (inside
    # the guarded QB tick). Only its own completely verified installation is normalized.
    # b780 a-passer: so are the CPU passer owner's pump operands (0x19BFD1, 0x19C1C2, 0x19C194).
    from . import nfl2k5_cpu_qb_reads as reads
    from . import nfl2k5_cpu_passer_iq as passer
    from . import nfl2k5_cpu_passer_rules as rules  # b81: its hot read and throw hooks (0x19BF19, 0x19BB2C)
    return reads.normalized_sites(payload) + passer.normalized_sites(payload) + rules.normalized_sites(payload)


def encode_options():
    return struct.pack("<f", MODERN_FACTOR)


def decode_options(content):
    if content not in (encode_options(), BETA80_FACTOR):
        raise ValueError("Foreign CPU scramble threshold")
    return {}


def code_for(places):
    return patch.relocate(assembly, places, dict(factor=places["read_only"]["va"]))


def sites(places):
    return patch.hook_sites(HOOKS, assembly, places)


def previous(places):
    legacy = SimpleNamespace(CODE=assembly.CODE_BETA80, RELOCATIONS=assembly.RELOCATIONS_BETA80)
    return [(patch.relocate(legacy, places, dict(factor=places["read_only"]["va"])), sites(places))]


def _legacy_code_for(places, body):
    return patch.relocate(body, places, dict(factor=places["read_only"]["va"]))


def _revision(payload):
    """'current', 'pre_i46' (beta 81 preview / v0.8) or 'previous' (beta 80); None when not installed.

    Same checks the shared rules inspector makes for this owner, and they run whether or not the owner is allocated: its
    own hook is exactly the installed call (or exactly retail), the code and factor are one revision's, every guarded
    prerequisite byte is identical once its own hook and the verified neighbour hooks are normalized, and the
    defensive-try call neighbour is retail or that owner's complete install. An executable that is not retail and not
    this owner's therefore reads foreign, never retail.
    """
    import hashlib
    from .nfl2k5_cave_oracle import XbeImage
    from . import nfl2k5_era_rules as era
    payload = era.underlying_view(payload)
    if not (isinstance(payload, bytes) and len(payload) <= patch.space.SCALE_FILE_SIZE):
        raise ValueError("Expected bounded default.xbe bytes")
    image = XbeImage(payload)
    installed = any(a["owner"] == OWNER for a in patch.space.layout(payload)["allocations"])
    places = patch.allocations(payload, sys.modules[__name__]) if installed else None
    revision = None
    if places:
        code = image.read(places["code"]["va"], places["code"]["size"])
        factor = image.read(places["read_only"]["va"], 4)
        if code == b"\xcc" * places["code"]["size"]:
            if factor != bytes(4):
                raise ValueError("Mixed CPU scramble options/code")
        else:
            beta80 = previous(places)[0][0]
            for name, expected_code, expected_factor in (
                    ("current", code_for(places), encode_options()),
                    ("pre_i46", _legacy_code_for(places, _PRE_I46), encode_options()),
                    ("previous", beta80, BETA80_FACTOR)):
                if code == expected_code:
                    revision = name
                    break
            if revision is None:
                raise ValueError("Foreign rules code, relocation or padding")
            if factor != expected_factor:
                raise ValueError("Mixed CPU scramble revision and threshold")
    own = sites(places)
    for _name, va, before, after in own:
        if image.read(va, len(before)) != (after if revision else before):
            raise ValueError("Mixed/foreign CPU scramble hook")
    neighbors = neighbor_sites(payload)
    for va, size, digest in GUARDS:
        blob = bytearray(image.read(va, size))
        for _n, hook, before, _a in list(own) + neighbors:
            if va <= hook and hook + len(before) <= va + size:
                blob[hook - va:hook - va + len(before)] = before
        if hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError(f"Foreign CPU scramble prerequisite at {va:#x}")
    validate_neighbors(payload, image)
    return revision


def status(payload):
    from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus change words in our places; read beneath them
    payload = menu_areas.underlying_view(payload)
    try:
        return "applied" if _revision(payload) else "retail"
    except (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError):
        return "foreign"


def verify(payload):
    revision = _revision(payload)
    # modern_factor: the escape factor when the pocket is under pressure (the read-only float); clean_factor: after
    # 2.5 s in a clean pocket. beta 80 used one factor (0.50) for both, the beta 81 preview 0.3125 / retail 0.25.
    modern = {"previous": 0.50}.get(revision, MODERN_FACTOR)
    clean = {"previous": 0.50, "pre_i46": RETAIL_FACTOR}.get(revision, CLEAN_FACTOR)
    return dict(status="applied" if revision else "retail", settings={} if revision else None,
                experimental=True, runtime_witnessed=False, option_source="build_time",
                retail_factor=RETAIL_FACTOR, modern_factor=modern, clean_factor=clean,
                nfl_average_calibrated=False)


def apply(payload):
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    module = sys.modules[__name__]
    revision = _revision(payload)
    if revision == "pre_i46":
        places = patch.allocations(payload, module)
        result, code = space.install_code(payload, OWNER, code_for(places),
                                          previous=_legacy_code_for(places, _PRE_I46))
        return result, dict(**verify(result), owner=OWNER, upgraded=True, edits=code["edits"],
                            changed_bytes=space.count_differing_bytes(payload, result))
    if revision == "previous":
        places = patch.allocations(payload, module)
        old_code = XbeImage(payload).read(places["code"]["va"], places["code"]["size"])
        result, code = space.install_code(payload, OWNER, code_for(places), previous=old_code)
        result, factor = space._install_scaleout(result, OWNER, encode_options(), "read_only", previous=BETA80_FACTOR)
        return result, dict(**verify(result), owner=OWNER, upgraded=True, edits=code["edits"] + factor["edits"],
                            changed_bytes=space.count_differing_bytes(payload, result))
    return patch.apply(payload, module)
