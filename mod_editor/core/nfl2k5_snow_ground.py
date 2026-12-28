"""Snow that builds up on the field over the whole game (beta 81).

The stock game keeps a picture of the snow's depth over the field (snow_layer, 512 x 256, 16 levels).  It starts it at one
depth, shovels the lines, hashes and numbers clear, wears it down under the players, and adds flakes by running time until
the field is one white sheet without lines.  This owner keeps all of that but steers the flakes by the share of the game
that has been played, whatever the quarter length: a dusting at kickoff, a white field at the end of the fourth quarter.

* The depth follows the game's own strength of snow; light snow ends lower.  It never reaches the solid white levels.
* The lines are shovelled again when a new quarter starts, in strips half as wide as the stock game's, and what is bare there stays bare
  in between.  Overtime stays at the last depth.
* The ground outside the sidelines gets the same snow, from the clean edge of the same picture.
* The flakes on the ground use a walk of their own, no longer the game's random numbers (0xE5FCA0).
* Nothing is allocated; the four words of state are the ones the stock code keeps for the same work.
* Only games in snow get here: rain, dry and indoor games run the stock code.

Source: tools/rain_snow/ground.c (build.py writes nfl2k5_snow_ground_code.py).
"""
from __future__ import annotations

import hashlib
import struct

from . import nfl2k5_rdata_sites as sites, nfl2k5_snow_ground_code as blob, nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_snow_ground"
CODE_SIZE = 2048
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
BUILD_CAPTION = "Snow builds up on the field"
HELP_TEXT = (
    "In a snow game the field starts with a dusting and turns white by the end of the fourth quarter, with any quarter "
    "length. Yard lines and numbers are kept clear all game, players leave tracks, and the ground beside "
    "the field gets snow too. Games without snow do not change.")
# (label, address, stock bytes, hook, bytes before the call, bytes after it)
HOOKS = (("snow_ground_fill", 0x9C590, bytes.fromhex("e85b313300"), "snow_fill", b"", b""),
         # The stock loop goes on: it draws random numbers that plays use too, so every play stays what it was.
         ("snow_ground_grow", 0x9CB16, bytes.fromhex("e8c5d9ffff"), "snow_grow", b"", b""),
         ("snow_ground_flake", 0x9CB74, bytes.fromhex("e857e4ffff"), "snow_flake", b"", b""),
         ("snow_ground_around", 0x9CD7E, bytes.fromhex("e8ede9ffff"), "snow_around", b"", b""))
# The table of what is swept (middle, half width, in cm), read only by the stock sweeping code 0x9BE70: 21 yard lines, four rows
# of hash marks and side lines, nine rows of numbers.  Stock strips are two to three times as wide as in a 2025 broadcast.
SWEEP_VA, LINES, NUMBERS = 0x4F01C8, 25, 9
SWEEP_SHA = "c61531c46d8aef5c948434805d82890696f01046581f5029e1935532e6df5345"
SWEEP_NEW_SHA = "792a9673d582b4fb7b723bd6eaf4a155a5d2de0e44a0c3892812070316197d0e"
CONTEXT = (
    (0x9c443, 0x19b, "005b4f11f41e63b491c248cb5fa12d8ee495b7d5c9279cf535c90b22b60d6e55"),
    (0x9caf0, 0xe0, "e191c0622d237c60bf1278814153f7173d435bc13f7429b24d79deb6612f1591"),
    (0x9cca0, 0x100, "3cba96f1973645c39d35afbabfb1eea04dcc4e8e931f07550abd51ad025b60ff"),
    (0x9b780, 0x90, "270f649d2dae974ace1e3d95c6e4a632149390dabb033bfeeabc0562d295a140"),
    (0x9be70, 0x160, "707c5ae8fd3e876c70f8e5a219dd76b9015f61db88dccf2880bf3726e81ceb74"),
    (0x9afd0, 0x380, "bf27c285fa784b2801bfcd1fa8744914b5aaaa348cbe5a4b9b31953496b43eb7"),
    (0x21860, 0x70, "04006216f7848e1c09ccf1c26776df47f504d489d9cb507f6373a363e1c72084"),
    (0x2cb50, 0x60, "daa790ae130468714092c268307ae7c92a5d42401ffa82896a41ae7b27b9b895"),
    (0x2ca00, 0x40, "cb655544b99ba3a4dc8e4949a875eea055024f46f659ecce888c56f0efd1d003"),
    (0x2d2a0, 0x60, "e499b375307833c25bf3b8f4ad6c57446a087579137a7172393e0c70974bdbc6"),
    (0x3cf6f0, 0x2d, "a7b41cb29f31cb4cc142466673d623b2e7b83b6ad32f536ec490fd4e0a045100"),
)


def contents(code_va: int) -> bytes:
    code = bytearray(blob.CODE)
    for at in blob.FIXUPS:
        struct.pack_into("<I", code, at, struct.unpack_from("<I", code, at)[0] - blob.BASE + code_va)
    if len(code) > CODE_SIZE:
        raise ValueError("The snow code exceeds its reserved space")
    return bytes(code).ljust(CODE_SIZE, b"\xcc")


def sweep_table(stock: bytes) -> bytes:
    """Yard lines and hash rows swept half as wide, the boxes around the numbers a little tighter."""
    rows = [struct.unpack_from("<2f", stock, 8 * i) for i in range(LINES + NUMBERS)]
    return b"".join(struct.pack("<2f", middle, half * (0.5 if i < LINES else 0.85)) for i, (middle, half) in enumerate(rows))


def _sweep_state(img) -> str:
    digest = hashlib.sha256(img.read(SWEEP_VA, 8 * (LINES + NUMBERS))).hexdigest()
    return {SWEEP_SHA: "retail", SWEEP_NEW_SHA: "applied"}.get(digest, "foreign")


def _allocation(payload):
    if space.status(payload) != "applied":
        return None
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    if not rows:
        return None
    if [(r["kind"], r["size"], r["align"]) for r in rows] != [("code", CODE_SIZE, 16)]:
        raise ValueError("Incompatible snow allocation")
    return rows[0]["va"]


def _sites(code_va):
    return [(label, va, stock, before + b"\xe8" + struct.pack("<i", code_va + blob.HOOKS[hook] - va - len(before) - 5) + after)
            for label, va, stock, hook, before, after in HOOKS]


def _context_ok(img):
    for start, size, digest in CONTEXT:
        data = bytearray(img.read(start, size))
        for _label, va, stock, *_ in HOOKS:
            if start <= va < start + size:
                data[va - start:va - start + len(stock)] = stock
        if hashlib.sha256(data).hexdigest() != digest:
            return False
    return True


def status(payload: bytes) -> str:
    try:
        img = XbeImage(payload)
        if not _context_ok(img):
            return "foreign"
        va = _allocation(payload)
        state = sites.status(payload, _sites(va or 0x1000000))
        if _sweep_state(img) != state:
            return "foreign"
        if va is None:
            return "retail" if state == "retail" else "foreign"
        have = img.read(va, CODE_SIZE)
        if state == "retail":
            return "retail" if have == b"\xcc" * CODE_SIZE else "foreign"
        return "applied" if state == "applied" and have == contents(va) else "foreign"
    except (ValueError, struct.error, KeyError, IndexError):
        return "foreign"


def apply(payload: bytes) -> tuple[bytes, dict]:
    state = status(payload)
    if state == "applied":
        return payload, {"owner": OWNER, "already_applied": True, "changed_bytes": 0}
    if state != "retail":
        raise ValueError("The game's field snow code has unrecognized bytes; rebuild from a supported base")
    before = payload
    if _allocation(payload) is None:
        if space.status(payload) == "retail":
            payload, _ = space.apply(payload, REQUESTS, scaleout=True)
        else:
            payload, _ = space.extend_scaleout(payload, REQUESTS)
    va = _allocation(payload)
    payload, _ = space.install_code(payload, OWNER, contents(va))
    stock = XbeImage(payload).read(SWEEP_VA, 8 * (LINES + NUMBERS))
    result, receipt = sites.apply(payload, _sites(va) + [("snow_ground_sweep", SWEEP_VA, stock, sweep_table(stock))], OWNER)
    if status(result) != "applied":
        raise ValueError("The field snow did not verify")
    return result, {**receipt, "owner": OWNER, "already_applied": False, "code_va": hex(va),
                    "changed_bytes": space.count_differing_bytes(before, result)}
