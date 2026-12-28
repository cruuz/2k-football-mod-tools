"""Easier running for a person (USA retail XBE). EXPERIMENTAL / UNWITNESSED.

b81 (2026-12-22): running should be easier for the person who plays, the challenge should come from the computer's offense.
Measured on called runs replayed from the same snap, the original game gives a person's team far less than two computer teams
give each other, for three reasons: in every contest between two men (block, broken block, tackle) a man of the computer gets a
random charged move and the person's team gets nothing; the person's sliders (25 against the computer's 75 in the Custom
default) push every rating of his men down and those of the men against them up; and defenders free themselves from a
person's blockers sooner. ``tools/nfl2k5_person_runs.S`` helps
on called runs only, and only while a person controls a man of the team with the ball (any position, so also MyPlayer):

* contest: the computer's man counts as between two computer teams. The person's blocker or back may get a charged move of his
  own: HOLD_SHARE x Run Blocking at a block, BREAK_SHARE x Break Tackle at a tackle, so the best gain the most. A charged move
  a person makes himself still counts,
* ratings: the sliders that move the ratings count as at least RATING_FLOOR (0x17B940),
* blocking, running: the two sliders count as at least BLOCKING_FLOOR and RUNNING_FLOOR in blocks and in tackles,
* turned: a defender has to turn away from his blocker by 120 degrees to free himself (a person's own defenders always had to).

Ratings keep deciding: good blockers and backs stay ahead of weak ones, and tacklers keep their rules. Runs of the computer's
teams, passes and pass protection keep the original code. One late allocator owner, code only.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_person_runs"
CODE_SIZE = 384
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
BUILD_CAPTION = "Easier running for you (experimental)"
HELP_TEXT = ("Easier running for you: on runs you call, the defenders get no more extra strong moves than in a game between "
             "two computer teams, and your low sliders no longer pull your players down. It is its own choice in the Studio; "
             "leave it out when you build if you don't want it, because lowering the Blocking and Running sliders does not turn it off.")
BLOCKING_FLOOR = 0.75   # MEANT TO BE TUNED, slider units (0..1 on the menu); the computer's sliders in the Custom default
RUNNING_FLOOR = 1.25    # MEANT TO BE TUNED, likewise
RATING_FLOOR = 1.75     # MEANT TO BE TUNED, likewise, for the average that moves all ratings of a team
HOLD_SHARE = 0.0        # MEANT TO BE TUNED, chance of a blocker's own charged move = this times his Run Blocking (0..1)
BREAK_SHARE = 1.0       # MEANT TO BE TUNED, the back's own at a tackle = this times his Break Tackle (0..1)

HOOKS = (("contest", 0x002D42DE, bytes.fromhex("8b46383bc7"), "contest", 0xE9),
         ("block_strength", 0x00231877, bytes.fromhex("e874a0f4ff"), "blocking", 0xE8),
         ("block_push", 0x00232263, bytes.fromhex("e88896f4ff"), "blocking", 0xE8),
         ("broken_tackle", 0x001D91C5, bytes.fromhex("e82627faff"), "running", 0xE8),
         ("turned", 0x00230A19, bytes.fromhex("8b513085d2"), "turned", 0xE8),
         ("tackle", 0x001D9EF2, bytes.fromhex("e8f919faff"), "running", 0xE8),
         ("ratings", 0x0017B940, bytes.fromhex("8bc133c983ec08"), "ratings", 0xE9))
GUARDS = (
    (0x0017B8F0, 0x15, "69de4b0afd6ef65c3d6336cff7c41431b48c2bd6454f145642b04cf248bdfe20"),    # the direct read of a slider
    (0x0017B940, 0x072, "9492247e4119a8c678e9c3794513ea35fb5994b9a5e1ac0b0c3a82ab36ac25c3"),   # the average of sliders behind every rating
    (0x001D9199, 0x0D7, "437e52b6bcdc453bf4a4f30c38fc1d876388e156a48d923dab673f062e066e7b"),   # the chance of a broken tackle
    (0x00230A00, 0x08D, "28855aa990440faa06343d5b73591adb017079761ce766d9428a166cec864a47"),   # how far a defender has to turn
    (0x002316A0, 0x212, "8cd2d36d8f4b8f3c88aaa438134cf2dcebb3dcde2960c1a891f47906f1baffcf"),   # the strength of a block
    (0x00232200, 0x112, "a309ffb78348197f07e07624d514289a57e5d9f4abb45ae49f59c0bc23f02836"),   # the ratings in the push
    (0x001D9ED8, 0x030, "729521d41a3d8da7ffd0494ca7ba2ce956611dd2633ed012d5bb2085c01600a2"),   # the runner's slider against the tackler's in a tackle
    (0x002D4250, 0x19B, "b2339ead3c6e5ec1690a2ac011f43e03ab3d08bb347a3e88d0acb660f69668d4"),   # the contest of two men
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class PersonRunsError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise PersonRunsError(message)


def code_for(code_va):
    from . import nfl2k5_person_runs_code as assembly
    out = bytearray(assembly.CODE)
    for off, kind, symbol, value in assembly.RELOCATIONS:
        require(symbol == "code" and kind == 1, "Foreign person runs relocation")
        struct.pack_into("<I", out, off, (code_va + value + struct.unpack_from("<I", out, off)[0]) & 0xFFFFFFFF)
    for label, value in (("k_blocking", BLOCKING_FLOOR), ("k_running", RUNNING_FLOOR), ("k_rating", RATING_FLOOR),
                         ("k_hold", HOLD_SHARE), ("k_break", BREAK_SHARE)):
        struct.pack_into("<f", out, assembly.LABELS[label], value)
    require(len(out) <= CODE_SIZE, "Person runs code exceeds its allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va=0):
    from . import nfl2k5_person_runs_code as assembly
    return [(name, va, before, (bytes([opcode]) + struct.pack("<I", (code_va + assembly.LABELS[label] - va - 5) & 0xFFFFFFFF)).ljust(len(before), b"\x90"))
            for name, va, before, label, opcode in HOOKS]


def _neighbours(payload, layout):
    """The exact applied bytes of the two owners that share these routines count as retail in the hashes below."""
    from . import nfl2k5_pass_protection as pass_protection, nfl2k5_run_blocking as run_blocking
    edits = []
    for module in (run_blocking, pass_protection):
        rows = [r for r in layout["allocations"] if r["owner"] == module.OWNER]
        if rows:
            edits.extend(module.sites(rows[0]["va"]))
    return edits


def masked_sites(payload, layout=None):
    """This owner's sites when it is installed, else nothing (for the hashes of the two neighbours)."""
    from . import nfl2k5_xbe_space as space
    rows = [r for r in (layout or space.layout(payload))["allocations"] if r["owner"] == OWNER]
    return sites(rows[0]["va"]) if rows else []


def allocation(payload):
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"], rows[0]["align"]) == ("code", CODE_SIZE, 16),
            "Missing or foreign person runs allocation")
    return rows[0]


def _recognize(payload):
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image, layout = XbeImage(payload), space.layout(payload)
    owned = allocation(payload) if any(r["owner"] == OWNER for r in layout["allocations"]) else None
    edits, states = sites(owned["va"] if owned else 0), set()
    for _name, va, before, after in edits:
        raw = image.read(va, len(before))
        states.add("retail" if raw == before else "applied" if owned and raw == after else "foreign")
    if owned:
        raw = image.read(owned["va"], CODE_SIZE)
        states.add("retail" if raw == b"\xcc" * CODE_SIZE else "applied" if raw == code_for(owned["va"]) else "foreign")
    require(states in ({"retail"}, {"applied"}), "Foreign or mixed person runs sites/code")
    masked = edits + _neighbours(payload, layout)
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for _, at, before, after in masked:
            if va <= at and at + len(before) <= va + size:
                require(bytes(content[at - va:at - va + len(before)]) in (before, after), f"Foreign person runs neighbour at {at:#x}")
                content[at - va:at - va + len(before)] = before
        require(hashlib.sha256(content).hexdigest() == digest, f"Foreign person runs prerequisite at {va:#x}")
    return next(iter(states))


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload):
    """Install, or replay an identical installation."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise PersonRunsError(f"foreign/mixed person runs input: {exc}") from exc
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False, blocking_floor=BLOCKING_FLOOR, running_floor=RUNNING_FLOOR,
                  rating_floor=RATING_FLOOR, hold_share=HOLD_SHARE, break_share=BREAK_SHARE)
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before = payload
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "easier running needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"person runs site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == "applied" and space.status(result) == "applied", "person runs postcondition failed")
    return result, dict(common, status="applied", code_va=hex(code_va),
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "HOOKS", "GUARDS", "BUILD_CAPTION", "HELP_TEXT", "BLOCKING_FLOOR", "RUNNING_FLOOR", "RATING_FLOOR",
           "HOLD_SHARE", "BREAK_SHARE",
           "code_for", "sites", "masked_sites", "allocation", "status", "apply"]
