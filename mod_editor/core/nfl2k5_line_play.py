"""Line play in played games (beta 81): the charged pass rush and the tackles' reach, USA retail.

Two options share this owner's code; each has its own switch and its own sites.

``charged_rush``. Testers: on Pro a star rusher whose move is fully charged ALWAYS beats the block. The contact
roll 0x232CE0 answers for a defender steered by a person in three steps, each enough to settle it:

* 0x232D45: with the average of the offense's Blocking and Passing sliders at 0.25 or less, 90 % of the contacts are won
  outright;
* 0x232F15: the charge minus that slider average is a share of contacts won without a roll (75 % on Pro);
* 0x2303D4: what is left is rolled rating against rating with 0.6 x the charge on top.

With the option on, a person's charged rusher always gets the rating roll, with ``CHARGE_BONUS`` x the charge on top.
Computer rushers and a person's charged blocker keep the retail path.

``line_reach``. Testers: tackles drift and never engage their man. Film of 360 computer pass plays: the lineman knows his
man, but the retail game starts a block only when limb meets limb, and the pass set moves a free lineman at 36 % throttle
(0x23E663, 0x23E68F and the first steps at 0x23E9F6), about 2 yards a second against a rusher's 4.5. One rusher in eleven
pass plays ran past untouched. With the option on, a free lineman in his pass set (pass plays only) whose assigned man is
within ``REACH_YARDS`` and has not passed him asks the game's own contact check 0x1DA980, the one two touching men get:
it still looks at the facing, cooldown and state of both men and the same rating roll decides who wins. ``SET_THROTTLE``
replaces the 36 %.

Build-time only. A person's team and a computer's team get the same line.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_line_play"
CODE_SIZE = 320
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
FEATURES = ("charged_rush", "line_reach")
CHARGE_BONUS = 0.25          # retail 0.6
RETAIL_CHARGE = 0.6
REACH_YARDS = 1.8
YARD = 91.44
SET_THROTTLE = 0.36          # retail 0.36
BUILD_CAPTIONS = {
    "charged_rush": "Charged pass rush: ratings decide",
    "line_reach": "Tackles reach their rusher on pass plays",
}
HELP_TEXTS = {
    "charged_rush": ("A fully charged pass rusher you control no longer beats every block. The game now rolls the two "
                     "players' ratings each time, with a smaller bonus for the charge, so a star still wins most "
                     "blocks against a weak lineman and about half against a very good one."),
    "line_reach": ("On pass plays a lineman starts his block as soon as his man is within arm's reach. Before, a "
                   "rusher often ran past a tackle who never touched him. Ratings still decide who wins the block."),
}
SYMBOLS = dict(charge_share_retail=0x0022F940, charge_retail=0x002D4250, block_check=0x001DA980, set_done=0x0023ECA4,
               set_resume=0x0023EBA0)
CALLS = {                    # feature -> (name, va, retail bytes, entry label, opcode)
    "charged_rush": (("charged_share", 0x00232F15, bytes.fromhex("e826caffff"), "charge_share", 0xE8),
                     ("charged_bonus", 0x002303D4, bytes.fromhex("e8773e0a00"), "charge_add", 0xE8)),
    "line_reach": (("pass_set_reach", 0x0023EB9A, bytes.fromhex("8b54242485d2"), "set_reach", 0xE9),),
}
SET_SITES = (                # the 36 % throttle: two immediates and one constant's address
    ("set_throttle_far", 0x0023E663, bytes.fromhex("ec51b83e")),
    ("set_throttle_near", 0x0023E68F, bytes.fromhex("ec51b83e")),
    ("set_throttle_steps", 0x0023E9F8, bytes.fromhex("34a55000")),
)
GUARDS = {                   # retail bytes each option relies on, its own sites masked
    "charged_rush": (
        (0x00232CE0, 0x260, "42767dcdc685fe5b824899afa9474dc7a29ed8fe12f3c18a7802cc187256178c"),   # special contact rules
        (0x002303B8, 0x3C, "1193174e8ae0e280507ebc614cf7f38c26a58fe61e95498245c291ac5be979fc"),                                                                   # the charge's bonus
        (0x0022F940, 0x60, "80eeef4a23f877a951fda6bbb0883a8ae78eb6f783b1488130f4c80c99dd0343"),
        (0x002D4250, 0x30, "8f80d84ce32360712aeb162ae9e27300e043cc3e2563b0fd227efd8cb32c407e"),
    ),
    "line_reach": (
        (0x0023E640, 0x60, "c19b70f3fe199c63acdd2f59d439847d58441ca7f78804464aa50a4466563187"),
        (0x0023E9F0, 0x10, "b718f4f48791d3094257790ae90c96735bc5477ae9ed855d1c11d5bf0251da9d"),
        (0x0023EB80, 0x30, "804a2cc2637a22751ae3233fe778d8e46d47c25b1b920d59a5d245f5a2f0f94b"),
        (0x0023ECA4, 0x2C, "324594465c3ef78704a1e868b678845400c089ef2bb559b8b600d1940ccd5888"),                                                                   # the step's common end
        (0x001DA980, 0x1B0, "6868015bae82922e87882db34f1306181000fcea26a3c59d7185224c76e0e5f4"),   # the contact check
    ),
}
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class LinePlayError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise LinePlayError(message)


def _rows(payload):
    from . import nfl2k5_xbe_space as space
    return [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]


def allocation(payload):
    rows = _rows(payload)
    require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"], rows[0]["align"]) == ("code", CODE_SIZE, 16),
            "Missing or foreign line play allocation")
    return rows[0]


def code_for(code_va):
    from . import nfl2k5_line_play_code as assembly
    symbols = dict(SYMBOLS, code=code_va)
    out = bytearray(assembly.CODE)
    for off, kind, symbol, value in assembly.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", out, off)[0]
        if kind == 2:
            target -= code_va + off
        struct.pack_into("<I", out, off, target & 0xFFFFFFFF)
    for label, value in (("k_charge", CHARGE_BONUS / RETAIL_CHARGE), ("k_reach", (REACH_YARDS * YARD) ** 2),
                         ("k_set", SET_THROTTLE)):
        struct.pack_into("<f", out, assembly.LABELS[label], value)
    require(len(out) <= CODE_SIZE, "Line play code exceeds its allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va=0, feature=None):
    """[(name, va, retail bytes, applied bytes)] of one option, or of both."""
    from . import nfl2k5_line_play_code as assembly
    result = []
    for key in FEATURES if feature is None else (feature,):
        for name, va, before, label, opcode in CALLS[key]:
            after = bytes((opcode,)) + struct.pack("<i", code_va + assembly.LABELS[label] - va - 5)
            result.append((name, va, before, after.ljust(len(before), b"\x90")))
        if key == "charged_rush":
            result.append(("no_ninety_percent", 0x00232D45, b"\x74", b"\xeb"))
        elif SET_THROTTLE != 0.36:
            value = struct.pack("<f", SET_THROTTLE)
            address = struct.pack("<I", code_va + assembly.LABELS["k_set"])
            result.extend((name, va, before, address if name == "set_throttle_steps" else value)
                          for name, va, before in SET_SITES)
    return result


def installed_sites(payload):
    """The sites this owner holds in ``payload``; neighbours whose checks cover them read these as retail. Verified."""
    if not _rows(payload):
        return []
    states = _recognize(payload)
    code_va = allocation(payload)["va"]
    return [site for key in FEATURES if states[key] == "applied" for site in sites(code_va, key)]


def _recognize(payload):
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    owned = allocation(payload)["va"] if _rows(payload) else None
    code = image.read(owned, CODE_SIZE) if owned else None
    installed = owned is not None and code == code_for(owned)
    require(owned is None or installed or code == b"\xcc" * CODE_SIZE, "Foreign line play code")
    states = {}
    for key in FEATURES:
        edits = sites(owned or 0, key)
        found = {"retail" if image.read(va, len(old)) == old else
                 "applied" if installed and image.read(va, len(old)) == new else "foreign" for _, va, old, new in edits}
        require(found in ({"retail"}, {"applied"}), f"Foreign or mixed {key} sites")
        states[key] = found.pop()
        for va, size, digest in GUARDS[key]:
            content = bytearray(image.read(va, size))
            for _, at, before, _new in edits:
                if va <= at and at + len(before) <= va + size:
                    content[at - va:at - va + len(before)] = before
            require(hashlib.sha256(content).hexdigest() == digest, f"Foreign {key} prerequisite at {va:#x}")
    return states


def status(payload, feature=None):
    """One option's state, or for both: "applied" when either is in."""
    try:
        states = _recognize(payload)
    except _ERRORS:
        return "foreign"
    if feature is not None:
        return states[feature]
    return "applied" if "applied" in states.values() else "retail"


def read_settings(payload):
    try:
        return dict(status="read", **{key: state == "applied" for key, state in _recognize(payload).items()})
    except _ERRORS:
        return {"status": "foreign"}


def apply(payload, *, charged_rush=True, line_reach=True):
    """Set the two options. Installing again gives the same bytes; an option that is off gets its retail bytes back."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    wanted = dict(charged_rush=charged_rush, line_reach=line_reach)
    require(all(type(v) is bool for v in wanted.values()), "Line play options must be on or off")
    try:
        states = _recognize(payload)
    except _ERRORS as exc:
        raise LinePlayError(f"foreign/mixed line play input: {exc}") from exc
    common = dict(owner=OWNER, runtime_witnessed=False, settings=wanted, charge_bonus=CHARGE_BONUS,
                  reach_yards=REACH_YARDS, set_throttle=SET_THROTTLE)
    if all((states[key] == "applied") == wanted[key] for key in FEATURES):
        return payload, dict(common, status="already_applied" if any(wanted.values()) else "retail", changed_bytes=0, edits=[])
    before = payload
    allocation_receipt = {}
    if not _rows(payload):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "Line play needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    if XbeImage(payload).read(code_va, CODE_SIZE) != code_for(code_va):
        payload, _ = space.install_code(payload, OWNER, code_for(code_va))
    image = XbeImage(payload)
    buf = bytearray(payload)
    edits = []
    for key in FEATURES:
        for name, va, old, new in sites(code_va, key):
            off = image.offset(va, len(old))
            value = new if wanted[key] else old
            if bytes(buf[off:off + len(old)]) != value:
                edits.append(dict(label=name, va=hex(va), before=bytes(buf[off:off + len(old)]).hex(), after=value.hex()))
                buf[off:off + len(old)] = value
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(all((state == "applied") == wanted[key] for key, state in _recognize(result).items())
            and space.status(result) == "applied", "Line play postcondition failed")
    return result, dict(common, status="applied" if any(wanted.values()) else "retail",
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt, code_va=hex(code_va), edits=edits,
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "FEATURES", "GUARDS", "BUILD_CAPTIONS", "HELP_TEXTS", "apply", "status", "read_settings",
           "allocation", "code_for", "sites", "installed_sites"]
