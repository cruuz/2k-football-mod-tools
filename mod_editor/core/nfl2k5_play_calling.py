"""Play calling (b81-playbooks, owner nfl2k5_play_calling), USA retail: the repeat brake and the pistol exchange. EXPERIMENTAL.

The computer called too few different plays, and its pistol handoffs did not meet the back.

The repeat brake. In full simulated games with the December lists the CPU called its favourite play about seven times a
game and its five favourites made up a third of all calls. The automatic 2026 coaches (``nfl2k5_coach_ai``) hold eight
offense calls per situation, often with one to four runs, and the game's own choice (third downs, the end of a half) has its
favourites too. Now a play of the CPU's last six offense calls (a run: four), or one it called five times this game (a run:
six), rests; plays that share a name count as one. The caps are ours, not a league number. Longer rests cost the CPU half a
yard to a yard per run, because its best run had to rest most.
* A coach's call (the draw at 0x17F1D0) that rests is drawn from the same list again, then taken from the coach's lists for
  the same situation at another score (for passes also from his third down lists), never from the late, short yardage or goal
  line lists, and no goal line personnel for a call that had other men.
* The game's own call (0x20B7C0) that rests is chosen once more while the resting plays are out of the choice.
* A run stays a run, a pass a pass, a toss a toss. When nothing else fits, the play called longest ago comes back: the CPU
  never runs out of calls.
Goal to go, third and fourth down with two yards or less, the last two minutes of a half and special calls (kneel, spike,
Hail Mary) are left alone, and so are the calls of a person and the CPU's defense.

Ask Coach. The books of this build mark the runs that gained less than three yards in full games (bit 29 of the play flags,
unused by the game; ``pb/v2/run_order.py``). When the game would suggest one of them to a person, it chooses once more without
them; if nothing else fits, the first one stands. The plays stay in the menus.

Rows. The call screen put every formation with the quarterback back in one row, 17 of them on average. Pistol, empty
backfield, balanced shotgun sets and shotgun sets with more men on one side are now four rows. Rows under centre are as
before.

Motion. The books our packs write give every man the same spot before and after motion, so nobody could be sent. The last
book step of a build with playbooks, 64 MB or 128 MB (``add_motion_to_image``), gives the formations where nobody can move
the spots the original's formations would have (``nfl2k5_play_codec.motion_spots``). A person sends whom he likes. The
computer would send every man who can go, one after the other, and run out of play clock; so these formations carry a mark
(the center's unused second spot, one centimetre off), and the computer's list (``nfl2k5_run_lane.MOTION_SITES``) is empty
there: it plays as in the builds before. The page's own switch ``own_motion`` stays off; it is only still recognised.

Linebackers. The same two spots of a defensive record tell the game who shifts with the left trigger and the right stick, and
where to. Our fronts had none, so the linebackers stood still. The same book step gives them the spots of the 2004 fronts
(``nfl2k5_play_codec.shift_spots``); fronts that have their own keep them. The computer's defense uses the same shift when a
person keeps running to one side, as in the 2004 game.

Kick returns. Left, Middle and Right were one play under three names: every man had the same job in all three. Now each has a
lane, 9 yards left of the middle, in the middle, or 9 yards right, stored in the play itself (``nfl2k5_kickoff_returns``).
A computer returner runs into it first; a person runs where he likes. The blockers take men on the far side of them from the
lane and meet them on the lane's side, and the other deep man takes the first man in the lane. The return plays of the 25th
Anniversary moments are the original's and are left alone.

Pistol. A back lined up straight behind a pistol quarterback starts for the exchange at the snap and gets there before
the quarterback has the ball, so he backs up almost two yards and the handoff comes at 1.6 seconds (1.0 under centre).
On a plain handoff to an inside hole he now waits half a second (0x2E44C9, where his task stores the authored delay; a
longer authored delay stays). Where the men stand decides, not the formation's name: a giver 3.2 to 4.7 yards behind the ball and a taker 2 to 4.1 yards
behind him and at most 1.2 yards to the side. Shotgun, under centre, offset backs, counters, tosses,
power, draws and play action are untouched: in 100 to 170 runs each the same wait cost them yards.
"""
from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = space.PLAY_CALLING_OWNER
STATE_OWNER = space.PLAY_CALLING_STATE_OWNER
CODE_VA, CODE_SIZE = space.PLAY_CALLING_VA, space.PLAY_CALLING_SIZE
STATE_SIZE = space.PLAY_CALLING_STATE_SIZE            # its address comes from the build's own layout
REQUESTS = (space.PLAY_CALLING_REQUEST, space.PLAY_CALLING_STATE_REQUEST)
BUILD_CAPTION = "CPU repeats a play less often"
HELP_TEXT = ("A pass the CPU just called rests for six calls and a run for four, and no pass comes more than five times or run more than "
             "six times a game while something else fits. In full lab games the CPU's most called play came five times instead of "
             "seven, but its runs were worth 0.2 yards less because its best ones rested too. Third and short, goal to go and the last two minutes are left alone. "
             "Off by default. Needs the 2026 CPU coaches and 128 MB.")
REST_CALLS, MOST_CALLS = 6, 5         # a pass rests for this many calls, and after this many calls of it in a game
REST_RUNS, MOST_RUNS = 4, 6           # the same for a run
PISTOL_WAIT_SECONDS = 0.5

SYMBOLS = dict(random_native=0x48B50, offense_draw_continue=0x17F1D6,
               pistol_continue=0x2E44D0, publish_continue=0x20B7C6, choose_again=0x20B67B,
               native_motion_list=0x2D31E0, agility_native=0x2E14E0, block_point_native=0x23BE60)
# (label, va, retail bytes, entry in the page); each becomes a jump, the row test a call
HOOKS = (
    ("offense_draw", 0x17F1D0, bytes.fromhex("81ec8c000000"), "ring_offense"),
    ("pistol_wait", 0x2E44C9, bytes.fromhex("8b542438895060"), "pistol_wait"),
    ("shotgun_rows", 0x1642A4, bytes.fromhex("b801000000"), "same_row"),
    ("offense_publish", 0x20B7C0, bytes.fromhex("8b44241085c0"), "publish_call"),
    ("cpu_motion", 0x2D3CA5, bytes.fromhex("e836f5ffff"), "motion_list"),
    ("return_runner", 0x2E309B, bytes.fromhex("e840e4ffff"), "lane_lean"),
    ("return_blocker", 0x23CF16, bytes.fromhex("e845efffff"), "lane_block"),
)
CALLS = ("shotgun_rows", "cpu_motion", "return_runner", "return_blocker")
GUARDS: tuple = (
    ("offense_draw", 0x17F1D6, 0x60, "1108527629072fc8536004d0553ae6bd7baac7b9b1bf3fcdf77ceee37784efee"),
    ("handoff_start", 0x2E44D0, 0x20, "3e9f0e465d5dc58510a9e83989f29bebf0d54af392307944ed83dc8c4609aa89"),
    ("formation_rows", 0x164230, 0x74, "77582e35e756b4a4155eb297df44beb75bb138f4710475ecaf6e869f3c883dd4"),
    ("motion_list", 0x2D31E0, 0x78, "b7d57342b276b50fe4c0d5be6b61ba691c568264f61b7b965dc88c8e3801cac1"),
    ("motion_next", 0x2D36A0, 0x72, "871deedc62f5eac61ee71aac8ad32361a0d903560d78dbbb9107fa16d54f7268"),
    ("runner_push", 0x2E3077, 0x24, "e6dee899d2cfa6d3c1b1540ebd2e15e984ac45742e2da52700a382bd8767c2df"),
    ("runner_after", 0x2E30A0, 0x60, "be92a85e2056bf78e14c8f7c778d791cc9aa8e39e69421c3dd8285e285df83f8"),
    ("block_tick", 0x23CEBA, 0x5C, "73d3fc8e231c311a4d66e1d4f159aa5fb50784acf83dc6c3e427b37e616b0939"),
    ("block_after", 0x23CF1B, 0x60, "923d25e4df264be622e941b692b32092bcf97ec675e223a06817808167aaf064"),
    ("block_point", 0x23BE60, 0x180, "d651bfc29d9f8a74c9d0a60907f7f296e2832a411d9504787ffd8e67a211d18d"),
    ("random", 0x48B50, 0x38, "ae1c4cc23c4e420827a6ff5ab07a6aebab8b3258db105893eec4af4d12bc8673"),
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, AttributeError)


class PlayCallingError(ValueError):
    """Unsupported executable, foreign or mixed installation."""


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise PlayCallingError(message)


def _coach_span(payload: bytes) -> tuple[int, int]:
    """The automatic coaches' own code (start, end), or an empty span when they are not installed: then the
    brake only judges the game's own choices."""
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == "nfl2k5_coach_ai" and r["kind"] == "code"]
    return (rows[0]["va"], rows[0]["va"] + rows[0]["size"]) if rows else (0, 0)


def code_for(coach: tuple[int, int], state_va: int, code_va: int = CODE_VA, brake: bool = False, motion: bool = False) -> bytes:
    from . import nfl2k5_play_calling_code as assembly
    symbols = dict(SYMBOLS, code=code_va, data=state_va, coach_code=coach[0], coach_code_end=coach[1])
    out = bytearray(assembly.CODE)
    out[assembly.LABELS["brake_on"]], out[assembly.LABELS["own_motion"]] = brake, motion
    for off, kind, symbol, value in assembly.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", out, off)[0]
        if kind == 2:
            target -= code_va + off
        struct.pack_into("<I", out, off, target & 0xFFFFFFFF)
    _require(len(out) <= CODE_SIZE, f"play calling code exceeds its page ({len(out)} > {CODE_SIZE})")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def labels() -> dict:
    from . import nfl2k5_play_calling_code as assembly
    return dict(assembly.LABELS)


def sites(code_va: int = CODE_VA, hooks=HOOKS) -> list[tuple[str, int, bytes, bytes]]:
    at = labels()
    return [(name, va, old, ((b"\xe8" if name in CALLS else b"\xe9") + struct.pack("<i", code_va + at[entry] - va - 5)).ljust(len(old), b"\x90"))
            for name, va, old, entry in hooks]


def allocations(payload: bytes) -> dict[str, dict]:
    if space.status(payload) != "applied":
        return {}
    rows = {r["owner"]: r for r in space.layout(payload)["allocations"] if r["owner"] in (OWNER, STATE_OWNER)}
    if not rows:
        return {}
    _require(set(rows) == {OWNER, STATE_OWNER}
             and (rows[OWNER]["kind"], rows[OWNER]["va"], rows[OWNER]["size"]) == ("code", CODE_VA, CODE_SIZE)
             and (rows[STATE_OWNER]["kind"], rows[STATE_OWNER]["size"])
             == ("data", STATE_SIZE), "foreign play calling allocation")
    return {"code": rows[OWNER], "data": rows[STATE_OWNER]}


def _recognize(payload: bytes) -> str:
    _require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
    image = XbeImage(payload)
    from . import nfl2k5_run_lane as lane
    marked = lane.motion_status(payload) == "applied"   # hf812: the computer's motion list leaves out our formations
    for name, va, size, digest in GUARDS:
        code = lane.MOTION_RETAIL[:size] if marked and va == lane.MOTION_VA else image.read(va, size)
        _require(hashlib.sha256(code).hexdigest() == digest, f"foreign {name} code ({va:#x})")
    found = allocations(payload)
    states = {"retail" if image.read(va, len(old)) == old else "applied" if found and image.read(va, len(old)) == new
              else "foreign" for _name, va, old, new in sites()}
    if found:
        page = image.read(CODE_VA, CODE_SIZE)
        states.add("retail" if page == b"\xcc" * CODE_SIZE else "applied" if page in [
            code_for(_coach_span(payload), found["data"]["va"], brake=b, motion=m) for b in (False, True) for m in (False, True)]
            else "foreign")
        _require(image.read(found["data"]["va"], STATE_SIZE) == bytes(STATE_SIZE), "foreign initial play calling state")
    _require(states in ({"retail"}, {"applied"}), "foreign or mixed play calling site or page")
    return next(iter(states))


def status(payload: bytes) -> str:
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def read_settings(payload: bytes) -> dict:
    """{"status", "brake", "motion"}: is the repeat brake of an installed page on, and does it know our motion spots?"""
    state = status(payload)
    on = lambda name: state == "applied" and bool(XbeImage(payload).read(CODE_VA + labels()[name], 1)[0])
    return dict(status=state, brake=on("brake_on"), motion=on("own_motion"))


def reservations(payload: bytes | None = None) -> list[dict]:
    rows = [r for r in space.reservations(payload) if r["owner"] in (OWNER, STATE_OWNER)] if payload is not None else []
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + len(old)), size=len(old),
                        basis=f"pinned live {name}; not a cave") for name, va, old, _new in sites()]


def _write_sites(payload: bytes, edits) -> bytes:
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _label, va, _old, new in edits:
        off = image.offset(va, len(new))
        buf[off:off + len(new)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    return bytes(buf)


def apply(payload: bytes, *, brake: bool = False, motion: bool | None = None) -> tuple[bytes, Mapping[str, object]]:
    """Install, or replay an identical installation; an installed page only changes its two settings (``motion`` None: as it is). The automatic coaches must be in place first (their code's address
    is written into the page)."""
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise PlayCallingError(f"foreign/mixed play calling input: {exc}") from exc
    if motion is None:                                  # (its books keep their spots, so the page keeps knowing them)
        motion = read_settings(payload)["motion"]
    common = dict(owner=OWNER, code_va=hex(CODE_VA), rest_calls=REST_CALLS, most_calls=MOST_CALLS, rest_runs=REST_RUNS, most_runs=MOST_RUNS, brake=brake, motion=motion,
                  pistol_wait=PISTOL_WAIT_SECONDS)
    if state == "applied" and read_settings(payload) != dict(status="applied", brake=brake, motion=motion):
        payload, _ = remove(payload)
    elif state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before, receipt = payload, {}
    if not allocations(payload):
        if space.status(payload) == "retail":
            payload, receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            _require(space.is_scaleout(payload), "play calling needs the scale-out allocator")
            payload, receipt = space.extend_scaleout(payload, REQUESTS)
    coach, state_va = _coach_span(payload), allocations(payload)["data"]["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(coach, state_va, brake=brake, motion=motion))
    edits = sites()
    result = _write_sites(payload, edits)
    _require(read_settings(result) == dict(status="applied", brake=brake, motion=motion) and space.status(result) == "applied", "play calling postcondition failed")
    return result, dict(
        common, status="applied", cpu_calls=brake and bool(coach[1]), state_va=hex(state_va),
        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
        allocation=receipt,
        edits=[dict(label=lbl, va=hex(va), before=old.hex(), after=new.hex()) for lbl, va, old, new in edits],
        reservations=reservations(result))


def with_motion(resource: bytes) -> tuple[bytes, int]:
    """(the PLAY resource with motion spots in every offensive formation where nobody can move, and shift spots for the
    linebackers of every defensive formation where the shift before the snap moves nobody; how many formations those are). The
    coach's call list on it, if there is one, is sealed again for the changed book."""
    from . import nfl2k5_coach_ai as coach_ai, nfl2k5_play_codec as codec, nfl2k5_run_lane as lane
    head, size = 32, 0xB4
    out, count = bytearray(resource), 0
    word = lambda at: struct.unpack_from("<I", resource, head + at)[0]
    for index in range(word(0x34)):
        at = head + 0x134 + index * size
        record = codec.FormationRecord.from_bytes(bytes(out[at:at + size]))
        group = head + 0x993C + 16 * (word(0x245C + index * 0x50 + 0x48) & 0x3F)
        codes = resource[group + 5:group + 16]
        if 4 <= record.type_code <= 7:
            name = at + word(at - head) - 1
            if record.shifts() or resource[name:name + 2] == b"*\0":
                continue                                # a front of 2004, or a drill of the tutorial
            record.set_shift_spots(codes)
            new = record.to_bytes()
            count += new != out[at:at + size]
            out[at:at + size] = new
            continue
        if record.type_code > 3 or any(len(set(s.x)) > 1 or len(set(s.z)) > 1 for s in record.slots):
            continue                                    # a kick, or a formation with motion of its own
        record.set_motion_spots(codes)
        if any(len(set(s.x)) > 1 or len(set(s.z)) > 1 for s in record.slots):
            center = record.slots[lane.MOTION_MARK_SLOT]
            center.x[1] = center.x[0] + lane.MOTION_MARK_CM     # the computer leaves its men alone here
        new = record.to_bytes()
        count += new != out[at:at + size]
        out[at:at + size] = new
    lo = head + coach_ai.PROFILE_OFFSET
    if resource[lo:lo + coach_ai.PROFILE_SIZE] != bytes(coach_ai.PROFILE_SIZE):
        coach_ai._tag_header(resource)                  # only a list that fits this very book moves to the changed one
        tag = bytearray(resource[lo:lo + coach_ai.PROFILE_SIZE])
        blank = out[:lo] + bytes(coach_ai.PROFILE_SIZE) + out[lo + coach_ai.PROFILE_SIZE:]
        struct.pack_into("<I", tag, 16, coach_ai.fnv(out[head + 0x30:lo]))
        tag[32:64] = hashlib.sha256(blank).digest()
        struct.pack_into("<I", tag, 20, coach_ai.tag_checksum(tag))
        out[lo:lo + coach_ai.PROFILE_SIZE] = tag
        coach_ai._tag_header(bytes(out))
    return bytes(out), count


def formations_without_motion(image) -> int:
    """How many formations of the 32 club books the last step would still fill (0 on a disc that has them all)."""
    from . import nfl2k5_playbook_pack as packs
    module = packs._outer_image()
    with module.OuterImage(image) as archive:
        return sum(with_motion(archive.read_entry(entry))[1] for entry in module.BOOK_ENTRIES.values())


def add_motion_to_image(image) -> dict:
    """Motion spots in the 32 club books of a disc. Its program must have the computer's shorter list first
    (``nfl2k5_run_lane.motion_status``); the build step checks that."""
    from . import nfl2k5_playbook_pack as packs
    module, books, formations = packs._outer_image(), 0, 0
    with module.OuterImage(image, writable=True) as archive:
        for entry in sorted(module.BOOK_ENTRIES.values()):
            before = archive.read_entry(entry)
            after, count = with_motion(before)
            if after != before:
                archive.write(archive.entries[entry].virtual_offset, after)
                _require(archive.read_entry(entry) == after, f"book {entry}: read-back of the motion spots differs")
                books, formations = books + 1, formations + count
    return dict(books=books, formations=formations)


def remove(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Restore the sites and fill the code page with 0xCC (the reservations stay)."""
    if _recognize(payload) == "retail":
        return payload, dict(owner=OWNER, status="retail", changed_bytes=0)
    out, _ = space.install_code(payload, OWNER, b"\xcc" * CODE_SIZE, previous=XbeImage(payload).read(CODE_VA, CODE_SIZE))
    result = _write_sites(out, [(n, va, new, old) for n, va, old, new in sites()])
    _require(status(result) == "retail", "play calling removal postcondition failed")
    return result, dict(owner=OWNER, status="retail", changed_bytes=space.count_differing_bytes(payload, result))


__all__ = ["OWNER", "STATE_OWNER", "CODE_VA", "CODE_SIZE", "STATE_SIZE", "REQUESTS", "BUILD_CAPTION", "HOOKS",
           "GUARDS", "SYMBOLS", "REST_CALLS", "MOST_CALLS", "PISTOL_WAIT_SECONDS", "PlayCallingError", "code_for", "labels", "sites",
           "allocations", "status", "read_settings", "reservations", "apply", "with_motion", "formations_without_motion", "add_motion_to_image", "remove"]
