"""Speed-scaled ordinary tap bursts, layered over the sp1 return fix.

Requested full-condition bonus: 4% at 65, 6% at 75, 10% at 90+, linear between.
Duration grows from 0.25s at 65 to 0.5s at 90. Each genuine human tap refreshes
expiry without resetting native elapsed time or removing native repeat extra.
The historical apply() preserves CPU behavior; Studio uses apply_shared()
to give genuine CPU sprint commands the same curve. Charged arithmetic stays
native. Max stores preserve existing star benefits. No rating, permission, charge or Speedster field changes.
The successful initializer tail and native throttle call are the only hooks.
New builds use the allocator's bounded directory-tail code reservation, leaving
the moment-coach gap available. The earlier gap owner remains readable and
replays without moving or rewriting its already installed code.

Beta 81.2 (hf812): the ring under the player shows a tap burst too. The game draws the ring from the charge meter alone
(0xF91C0, state +0x44), and since 81.1 that fills while A is held. Most people tap A, and a tap never touches the meter, so
they never saw the ring. The shared form (the one Studio installs) now reads the ring through its own code: for a person's
player inside the game's tap burst state the ring shows what is left of the burst, 0.5 seconds (a 90 Speed player's fresh tap)
being RING_TOP of the circle, never less than the charge meter. Every tap fills it again and it runs out with the burst. It is
a picture only: no meter, speed, timer, command or computer player changes. The form of beta 81.1 is recognised and upgraded.
"""
from __future__ import annotations

import hashlib
import struct
from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage
from .nfl2k5_draft_ai import _Asm

LEGACY_OWNER = "nfl2k5_human_tap_burst"
OWNER = space.DIRECTORY_CODE_OWNER
CODE_SIZE = 512
RING_CONSTANTS = CODE_SIZE - 8
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
HOOKS = (("initialize", 0x30EF48, bytes.fromhex("e98331d9ff")),
         ("update", 0x30EFBB, bytes.fromhex("e8d01fedff")))
# hf812: fld [eax+0x44]; fmul [255.0] (EAX = the player's state block, EDI = the player) -> ST0 = the ring, 0..255
RING_HOOK = ("ring", 0xF91C0, bytes.fromhex("d94044d80d94414e00"))
RING_GUARD = (0xF91AF, 0x26, "d1d9f66f4a5c587e72febe875999bbdc2d96fee68f1c1763b8aabb8d7f36e490")
RING_TOP = 0.75                     # a burst never looks like a full charge (1.0); the same cap as the held ring of 81.1
RING_SECONDS = 0.5                  # the longest burst of the curve above
TAP_BURST_STATE = 0x531914          # the state whose initializer and update are the two hooks
ABILITIES_OWNER = "nfl2k5_abilities_runtime"
GUARDS = ((0x30ED50, 0x440, "81db1fe74bc32c4884f4f34c4a1ca9e1553fc565000e69342e9b20acbaff8e0c"),
          (0x50CB54, 0x34, "7cdb3a90fc9948f3f9db5ab3f3b31885bd0323d596bb312e441f2415f4bbe275"))
# Authored x87 calculator: ECX=raw Speed, ST0=native condition curve.
# Clamp 65..90. Bonus numerator is 30*Speed-1350 through 75, else 40*Speed-2100,
# divided by 15000. Return ST0=.25+(clampedSpeed-65)/100, ST1=1+bonus*condition.
# This never writes the player's raw or effective Speed.
CALCULATOR = bytes.fromhex(
    "5083ec1083f9417705b94100000083f95a7605b95a00000089c883e84189042483f94b770b6bc91e"
    "81e946050000eb096bc92881e934080000894c2404c7442408983a0000db442404da742408dec9d9"
    "e8dec1db0424c744240864000000da742408c744240c0000803ed844240c83c41058c3"
)


def code_for(base, *, shared=False, ring=None):
    """``ring`` None: the current form of each kind (the shared code has it, the historical human-only code never had)."""
    ring = shared if ring is None else ring
    a=_Asm(base)
    a.label('initialize')
    a.b('9c6089cf31d2') # flags/registers; entity=ECX; initial
    a.j32('e8','boost')
    a.b('619d')
    a.jmp_abs(0xa20d0)
    a.label('update')
    a.call(0x1e0f90) # displaced native throttle call
    a.b('9c60ba01000000') # EDI already entity; repeated tap
    a.j32('e8','boost')
    a.b('619dc3')
    a.label('boost')
    a.b('833db802e6000e') # live phase
    a.j32('0f85','done')
    a.b('8b470c')
    a.b('833803') # unsigned human controller 0..3
    if shared:
        a.j8('76', 'controller_ok')
        a.b('8338ff') # the native CPU sentinel is -1
        a.j32('0f85', 'done')
        a.label('controller_ok')
    else:
        a.j32('0f87','done')
    a.b('83781c16') # genuine decoded tap, not synthesized EBX
    a.j32('0f85','done')
    a.b('8b77108b869000000083e00383f801') # charged selector
    a.j32('0f84','done')
    a.b('8b5f3c0fb64b3683f941') # raw Speed <=65 stays native
    a.j32('0f86','done')
    a.b('89d58b43308b4004ff7004') # EBP=refresh; condition argument
    a.b('8b1554cb5000b958cb5000')
    a.call(0x1b0ae0) # native condition curve
    a.b('0fb64b36')
    a.j32('e8','calculate') # ST0 duration, ST1 requested multiplier
    a.b('83ec08d91c24d95c2404')
    a.b('8b4424043b86e0000000') # never reduce a preexisting multiplier
    a.j8('76','duration')
    a.b('8986e0000000')
    a.label('duration')
    a.b('85ed')
    a.j8('74','duration_compare')
    a.b('d90424d84608d91c24') # refresh expiry; keep native elapsed/extra
    a.label('duration_compare')
    a.b('8b04243b86d8000000')
    a.j8('76','release')
    a.b('8986d8000000')
    a.label('release')
    a.b('83c408')
    a.label('done')
    a.b('c3')
    a.label('calculate')
    a.b(CALCULATOR.hex())
    if ring:
        a.label('ring')
        a.b('d94044')                                   # fld [eax+0x44]: the charge meter, as the game
        a.b('817804' + struct.pack('<I', TAP_BURST_STATE).hex())   # cmp [eax+4], the tap burst state
        a.j8('75', 'ring_done')
        a.b('508b470c83380358')                         # push eax; mov eax,[edi+0xC]; cmp dword [eax],3; pop eax
        a.j8('77', 'ring_done')                         # the computer's (-1)
        a.b('d980d8000000d86008')                       # seconds left = [state+0xD8] - [state+8]
        a.b('d80d' + struct.pack('<I', base + RING_CONSTANTS).hex())        # of RING_TOP
        a.b('d815' + struct.pack('<I', base + RING_CONSTANTS + 4).hex() + 'dfe09e')
        a.j8('76', 'ring_most')
        a.b('ddd8d905' + struct.pack('<I', base + RING_CONSTANTS + 4).hex())
        a.label('ring_most')
        a.b('d8d1dfe09e')                               # the larger of the two (an unordered value keeps the meter)
        a.j8('76', 'ring_meter')
        a.b('d9c9')
        a.label('ring_meter')
        a.b('ddd8')
        a.label('ring_done')
        a.b('d80d94414e00c3')                           # fmul [255.0]; ret
    code=a.assemble()
    if ring:
        space._require(len(code) <= RING_CONSTANTS, "the ring code reaches its constants")
        code = code.ljust(RING_CONSTANTS, b'\xcc') + struct.pack('<2f', RING_TOP / RING_SECONDS, RING_TOP)
    space._require(len(code)<=CODE_SIZE, "human tap code exceeds reservation")
    return code.ljust(CODE_SIZE,b'\xcc'),{k:base+v for k,v in a.labels.items()},len(code)


def sites(labels):
    rows = [(name, va, before, before[:1] + struct.pack("<i", labels[name] - va - 5))
            for name, va, before in HOOKS]
    if "ring" in labels:
        name, va, before = RING_HOOK
        rows.append((name, va, before, b"\xe8" + struct.pack("<i", labels[name] - va - 5) + b"\x90" * (len(before) - 5)))
    return rows


#: every form ever released: the historical human-only code, the shared code up to beta 81.1, and the current one with the ring
FORMS = ((False, False), (True, False), (True, True))


def _inspect(payload):
    layout = space.layout(payload)
    image = XbeImage(payload)
    rows = [a for a in layout["allocations"] if a["owner"] in (OWNER, LEGACY_OWNER)]
    state, labels = "retail", None
    if rows:
        space._require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"], rows[0]["align"])
                       == ("code", CODE_SIZE, 16), "foreign human tap allocation")
        a = rows[0]
        actual = image.read(a["va"], CODE_SIZE)
        forms = [code_for(a["va"], shared=shared, ring=ring)[:2] for shared, ring in FORMS]
        space._require(actual == b"\xcc" * CODE_SIZE or any(actual == code for code, _ in forms), "foreign human tap owner code")
        labels = next((found for code, found in forms if actual == code), None)
        state = "applied" if labels is not None else "retail"
    installed = {name: after for name, _, _, after in sites(labels)} if state == "applied" else {}
    for name, va, before in (*HOOKS, RING_HOOK):
        space._require(image.read(va, len(before)) == installed.get(name, before), "foreign or partial human tap hook")
    for va, size, digest in (*GUARDS, RING_GUARD):
        data = bytearray(image.read(va, size))
        for _, hook, before in (*HOOKS, RING_HOOK):
            if va <= hook and hook + len(before) <= va + size:
                data[hook-va:hook-va+len(before)] = before
        space._require(hashlib.sha256(data).hexdigest() == digest, "foreign human tap dependency")
    return state, rows


def status(payload):
    try:
        return _inspect(payload)[0]
    except (ValueError, KeyError, TypeError, IndexError, struct.error):
        return "foreign"


def normalize_sp1_guard(payload, va, data):
    """Normalize only fully verified sp2 hooks, never arbitrary jump bytes."""
    space._require(_inspect(payload)[0] == "applied", "unverified human tap overlay")
    out = bytearray(data)
    for _, hook, before in HOOKS:
        if va <= hook and hook + len(before) <= va + len(out):
            out[hook-va:hook-va+len(before)] = before
    return bytes(out)


def reservations(payload):
    if status(payload) != "applied":
        return []
    out = [r for r in space.reservations(payload) if r["owner"] in (OWNER, LEGACY_OWNER)]
    owner = out[0]["owner"]
    rows = [dict(owner=owner, start=hex(va), end=hex(va+len(before)), size=len(before),
                 basis="human ordinary tap " + name + "; pinned native site")
            for name, va, before in HOOKS]
    name, va, before = RING_HOOK
    if XbeImage(payload).read(va, len(before)) != before:      # the abilities writer is its public owner, like the two above
        rows.append(dict(owner=ABILITIES_OWNER, start=hex(va), end=hex(va+len(before)), size=len(before),
                         basis="the ring of a tap burst; pinned native site"))
    return out + rows


def apply(payload):
    from . import nfl2k5_tap_burst as ordinary
    space._require(ordinary.status(payload) == "applied", "sp1 ordinary return burst is required")
    state, rows = _inspect(payload)
    if state == "applied":
        return payload, dict(status="already_applied", changed_bytes=0, edits=[])
    allocated, allocation = (payload, {}) if rows else space.extend_scaleout(payload, REQUESTS)
    a = next(r for r in space.layout(allocated)["allocations"] if r["owner"] in (OWNER, LEGACY_OWNER))
    code, labels, length = code_for(a["va"])
    installed, _ = space.install_code(allocated, a["owner"], code)
    image, buf, edits = XbeImage(installed), bytearray(installed), []
    for name, va, before, after in sites(labels):
        off = image.offset(va, len(before))
        buf[off:off+len(after)] = after
        edits.append(dict(label="human_tap_"+name, va=hex(va), file_offset=hex(off),
                          size=len(after), before=before.hex(), after=after.hex()))
    for section in _sections(buf):
        buf[section.header_offset+36:section.header_offset+56] = section_digest(buf, section)
    result = bytes(buf)
    space._require(status(result) == "applied" and ordinary.status(result) == "applied",
                   "human tap postcondition failed")
    return result, dict(status="applied", changed_bytes=space.count_differing_bytes(payload, result),
                        edits=edits, allocation=allocation, code_bytes=length,
                        reserved_bytes=CODE_SIZE, rating_and_speedster_rules_unchanged=True,
                        charge_rules_unchanged=True, human_only=True)


def apply_shared(payload):
    """Upgrade only a verified sp2 owner to the same curve for CPU commands, with the ring (hf812).

    The native AI chooses when to request command 22. Never synthesize a tap
    from throttle, position, a frame clock, or the burst state's held-input bit.
    This reuses the complete existing 512-byte allocation, the two hooks and
    the game's read of the ring.
    """
    space._require(status(payload) == "applied", "verified sp2 is required")
    a = next(r for r in space.layout(payload)["allocations"] if r["owner"] in (OWNER, LEGACY_OWNER))
    code, labels, length = code_for(a["va"], shared=True)
    image = XbeImage(payload)
    if image.read(a["va"], CODE_SIZE) == code:
        return payload, dict(status="already_applied", changed_bytes=0, edits=[])
    buf = bytearray(payload)
    buf[a["raw"]:a["raw"] + CODE_SIZE] = code
    edits = [dict(label="shared_tap_curve", va=hex(a["va"]), size=CODE_SIZE)]
    for name, va, before, after in sites(labels):
        off = image.offset(va, len(before))
        buf[off:off + len(after)] = after
        edits.append(dict(label="shared_tap_" + name, va=hex(va), size=len(after)))
    _seal_upgrade(payload, buf)
    result = bytes(buf)
    space._require(status(result) == "applied", "shared tap postcondition failed")
    return result, dict(status="applied", changed_bytes=space.count_differing_bytes(payload, result),
                        edits=edits, code_bytes=length, additional_code_bytes=0,
                        additional_data_bytes=0, additional_read_only_bytes=0,
                        cpu_decisions_unchanged=True, shared_speed_curve=True)


def _seal_upgrade(payload, buf):
    """Reseal a verified, same-size owner upgrade in either allocator format."""
    space._require(len(payload) == len(buf), "sprint upgrade must keep its extent")
    if space.is_scaleout(payload):
        space._seal_scaleout(buf, space._read_scale_directory(payload))
    else:
        requests = space._read_directory(payload)
        buf[space.DIRECTORY:space._directory_end(requests)] = space._directory(
            requests, space._code_bytes(buf, requests))
    for section in _sections(buf):
        buf[section.header_offset+36:section.header_offset+56] = section_digest(buf, section)
