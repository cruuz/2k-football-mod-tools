"""CPU quarterbacks 2026: they hold the ball like real ones, miss like real ones and throw to spots receivers can reach.
EXPERIMENTAL / UNWITNESSED.

b81 (2026-12-22), measured in full CPU against CPU games on the real play code (15-minute quarters, real rosters). Unless
a rule says so they only act for a CPU offense; ``tools/nfl2k5_cpu_passer_rules.S`` has the details:

* **Hot read** (0x19BF19, 0x19BB2C): when a rusher will reach him within RUSH_TIME seconds and the receiver he picked
  cannot catch yet, he throws to the best receiver he has already looked at who can, instead of waiting for the sack.
* **Pass Accuracy counts** (0x2D9F75): retail quarterbacks who stand still are exact to about 35 yards whatever their
  rating. A CPU throw now misses by a random share of distance x (MISS_TYPICAL + MISS_SLOPE x
  (TYPICAL_ACCURACY - Pass Accuracy)), at most MISS_LIMIT x distance, half of them long and high, half short or behind.
  With nobody about to reach him only the distance past MISS_FREE yards counts, and no quarterback misses a man within
  MISS_SHORT yards of the line who has no defender within MISS_OPEN yards. A person's aim is unchanged.
* **Hands** (0x1C7DB1): a CPU pass gets through a CPU defender's hands with chance (260 - Coverage) / 256; retail knocks
  down every ball a defender's hands touch, a third of all throws. A person's pass does so only at the line of
  scrimmage (batted balls).
* **Catches** (0x1C7DB1): in retail a ball that touches a receiver's arm or body, or his hands before the catch moment,
  goes dead although his hands are about to meet it; that lost about a fifth of the short throws to open men. While an
  offensive player is in a catch motion such contacts now let the ball go on. The hands still have to meet it in time.
* **Interceptions** (0x1C831C): one decision per defender and pass, chance P x Interception slider x PICK_CPU or
  PICK_PERSON. Retail rolls on every tick, so the frame rate decided how many there were.

* **Time to throw** (inside the hot read's hook): on HOLD_SHARE of his dropbacks he passes up his windows until a moment between
  HOLD_FIRST and HOLD_LAST seconds, unless a rusher is about to reach him or the throw goes behind the line.
* **He stays in his spot** (0x19B9BB, 2 bytes): while he has nobody to throw to (he waits, or his reads are not open) the
  game let him jog away from a danger of 0.7 on, with the nearest rusher about six yards off, and some of those jogs
  turned him through his back. The pocket movement 0x198860 already has a stricter bar, a danger of 0.925, for a
  quarterback who is about to throw; since 12/28 it counts for the one without a receiver too. Escape runs (0x2E36F0)
  keep their own rule.
* **Aim limit** (0x2DAED8, the end of the lead solver 0x2DA8E0): retail aims by the route's timetable, also at a spot the
  receiver cannot reach any more. A CPU throw comes down no farther than he can run by then (RUN_TOP, RUN_ACC).
* **Reach** (0x1E5CBB, 0x1E691C): retail gives a computer team's players 6 inches of extra catch reach and a person's
  team none. An offense now gets CATCH_REACH (a person's CATCH_REACH_PERSON) centimeters while its own pass is in flight,
  so receivers catch a throw that misses by a little instead of letting it go by.

A person's pass is one with a controller on the quarterback who throws it. When the computer throws for a person's club
(coach mode, a career receiver) all of these rules treat it like any computer pass.
A person's aim and ball flight are not changed. With this owner the build leaves the read curve 0x50C548 of ``CPU
quarterbacks throw on time`` retail (``nfl2k5_cpu_passer_iq.apply(faster_reads=False)``): CPU quarterbacks threw after 2.2 to
2.35 seconds, the league's take 2.7. A late allocator owner appended behind every other one (it moves nobody), in the
scale-out pool: 128 MB builds only, a 64 MB build keeps the beta 80 quarterback. Composes with the CPU passer, CPU QB
reads, CPU scrambles, QB accuracy, read option and catch snap limit owners, whose verified hooks in the shared routines
it normalizes, and they normalize its sites. Settings are build-time only; turning it off needs a rebuild from a clean base.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_cpu_passer_rules"
CODE_SIZE, DATA_SIZE = 1600, 16
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", DATA_SIZE, 16))
BUILD_CAPTION = "CPU quarterbacks 2026: hold, read and miss (experimental)"
HELP_TEXT = ("EXPERIMENTAL / UNWITNESSED. Needs 128 MB. CPU quarterbacks hold the ball longer on about a third of their "
             "dropbacks, so more routes develop. When a rusher is about to reach him he throws to a receiver who is ready "
             "instead of waiting for the one he picked. His Pass Accuracy decides how far his throws miss, more so on "
             "long throws, and he no longer leads receivers to spots they cannot reach. Defenders no longer knock down "
             "almost every CPU pass they get a hand near, and one chance per defender and pass decides an interception. "
             "For your own passes: receivers catch balls that arrive a little early or off their hands, reach as far as the "
             "CPU's, and an interception is decided once per defender. Your aim does not change.")

# Tuning. The template holds the same values; code_for() writes these.
RUSH_TIME = 1.1      # b81 hot read: seconds until the rusher reaches him
HOT_SCORE = 0.75     # b81 hot read: the lowest read score he settles for
HOT_WINDOW = 0.6     # b81 hot read: how far from now, in seconds, that receiver's window may be
# b81, how far CPU throws miss. Widest miss = distance x (MISS_TYPICAL + MISS_SLOPE x (TYPICAL_ACCURACY - Pass Accuracy)).
# Read in the running game with our sliders: a stored 91 is 0.955 here, 85 0.94, 80 0.85, 72 0.81.
# The share runs from about 0.02 at a stored 91 to 0.21 at 72. Measured in 64 computer-played games: 60.2% of 4,395 throws complete.
# When the roster's ratings move, TYPICAL_ACCURACY is the one number to change: the typical starter's effective Pass
# Accuracy as 0x17B010 returns it (0..1; a stored 98 reads 1.0, a stored 48 about 0.56).
TYPICAL_ACCURACY = 0.86
MISS_TYPICAL = 0.14
MISS_SLOPE = 1.3
MISS_FREE = 12.0      # yards: with nobody about to reach him he is exact this far, and only the rest counts
CATCH_REACH = 60.0   # b81: extra catch reach, in cm, of a computer offense on its own pass (retail 15.24)
CATCH_REACH_PERSON = 60.0   # b81: the same for a person's offense (retail 0: open receivers let near balls go by)
PICK_CPU = 1.7       # b81: interception chance = P x Interception slider x this, once per defender and CPU pass
PICK_PERSON = 1.6    # b81: the same for a person's pass
MISS_SHORT, MISS_OPEN = 15.0, 3.0  # yards: nobody about to reach him and the receiver open this close to the line = no added miss
MISS_LIMIT = 0.30     # b81: the widest miss is at most this share of the distance. Retail takes 0.5 off a man's accuracy for a whole
# play when he fails his Consistency roll (0x17AB6F); without a limit such a throw missed by up to 0.7 of the distance.
MISS_HIGH = 0.25     # b81: a long miss also flies this share of the miss too high
# b81, time to throw. Retail (and beta 80) CPU quarterbacks take the first window that is good enough: 7% of their throws came
# after 3 seconds, in the league it is 28% (nflverse participation 2025; mean 2.69 s, Next Gen Stats 2026 2.85 s). On this share
# of dropbacks he passes up his windows until a moment drawn between HOLD_FIRST and HOLD_LAST, unless a rusher is about to
# reach him (RUSH_TIME) or the throw goes behind the line of scrimmage.
HOLD_SHARE, HOLD_FIRST, HOLD_LAST = 0.36, 2.4, 4.0
RUN_TOP, RUN_ACC = 8.4, 12.0         # b81: a CPU quarterback aims no farther than his receiver can run by then (yd/s, yd/s2)

# (label, va, retail bytes, entry); each is a call, NOPs to the end of the replaced instructions (no branch enters them)
CALLS = (
    ("hot_read", 0x0019BF19, bytes.fromhex("8b742418" "85f6"), "read_hot"),        # mov esi, [esp+0x18]; test esi, esi
    ("hot_throw", 0x0019BB2C, bytes.fromhex("e8cffcffff"), "wait_hot"),            # call 0x19B800
    ("pass_miss", 0x002D9F75, bytes.fromhex("a18002e600"), "miss"),                # mov eax, [0xE60280]
    ("defender_hands", 0x001C7DB1, bytes.fromhex("85f6" "8bf8" "7406" "81e7ffaff7ff"), "hands"),
    ("defender_pick", 0x001C831C, bytes.fromhex("d85c2414" "dfe0"), "pick"),       # fcomp [esp+0x14]; fnstsw ax
    ("aim_limit", 0x002DAED8, bytes.fromhex("6848e13643"), "lead"),               # push 182.88 (end of the lead solver)
    ("reach_near", 0x001E5CBB, bytes.fromhex("c744242c0ad77341"), "reach1"),       # mov [esp+0x2c], 15.24
    ("reach_catch", 0x001E691C, bytes.fromhex("c74424080ad77341"), "reach2"),      # mov [esp+8], 15.24
)
SYMBOLS = dict(ready=0x0019B800, flight=0x001995A0, rng=0x00048B90, rng_word=0x00048B50,
               allowed=0x001C6610, window=0x001E6360, until=0x001E6310)
EDITS = (
    ("reach_near_person", 0x001E5CB9, b"\x75\x08", b"\x90\x90"),      # b81: a person's team reaches the two reach calls too
    ("reach_catch_person", 0x001E691A, b"\x75\x08", b"\x90\x90"),
    ("wait_in_place", 0x0019B9BB, b"\x6a\x00", b"\x56\x90"),        # push 0 -> push esi (the quarterback, never 0); nop
)
# The CPU scramble owner's hook inside the QB tick (normalized when that owner is verified applied).
CPU_SCRAMBLES_HOOK = (0x0019C36C, bytes.fromhex("d80d6c694e00"))
# Everything entered or relied on, retail; the QB tick's neighbor hooks (CPU QB reads, CPU scrambles) and this owner's
# own sites are normalized before hashing.
GUARDS = (
    (0x0019BB60, 2510, "fdc6a3131d3475c3583cbbc91857d24c02599ef3b29772f8b3e9dedd15cb7aef"),  # QB tick
    (0x001995A0, 128, "eaa2a4622c7aa2829565a7b1eac55e1dbebb734b465a58d62995c0d7b55f7cff"),   # ball flight time (b81 hot read)
    (0x0019B8A0, 564, "4216278cabd0f28837be22735df134c12d0248f84e4f350351e68f162a6051f9"),   # the tick without a receiver: calls the pocket movement
    (0x00198860, 957, "76ed9a2ee44fb3a2a5138b63073f824ebe0bd19ae2bbcb3b49456d0d001e15a5"),   # pocket movement: its fourth argument asks for a danger of 0.925
    (0x0019B800, 64, "9384a76f7bc436e06cbc3f33b06975bbaeefd4fc1fa247cde1bfd80b46354d37"),    # is the receiver ready (b81)
    (0x0019BAE0, 128, "5850cdeb4b6d6e3cd8274289163077cb7a5369b7dad434de1fa5849b18bbbd3b"),   # throw press (b81)
    (0x002D9700, 2970, "280d1b3ea95293545b304cea962c13058060f4fc170146918a140860383c3243"),  # pass accuracy (b81)
    (0x001C7D5A, 130, "d11b0db6065dcc5adbe131167ef41dd25b8ee599e2f99bfd806c0c182d6050c0"),   # hand contact (b81)
    (0x00048B50, 105, "27476b10d12effcb7ebcdc155d01e15fdaf28b0d4a566b6e1c5bf1ac3f64959a"),   # native RNG (b81)
    (0x002DA8E0, 1580, "2fa96051127785d54f6c44946bd3e12e0081c9cfd5a8a00a401423bedbb68c93"),  # lead solver (b81)
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)

class CpuPasserRulesError(ValueError):
    pass

def require(ok, message):
    if not ok:
        raise CpuPasserRulesError(message)

def allocations(payload):
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    require(len(rows) == 2 and {(r["kind"], r["size"], r["align"]) for r in rows} ==
            {(k, n, a) for _, k, n, a in REQUESTS}, "Missing or foreign CPU quarterback rules allocation")
    return {r["kind"]: r for r in rows}

def code_for(code_va, data_va):
    from . import nfl2k5_cpu_passer_rules_code as assembly
    symbols = dict(SYMBOLS, code=code_va, state=data_va)
    out = bytearray(assembly.CODE)
    for off, kind, symbol, value in assembly.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", out, off)[0]
        if kind == 2:
            target -= code_va + off
        struct.pack_into("<I", out, off, target & 0xFFFFFFFF)
    for label, value in (("k_time", RUSH_TIME), ("k_good", HOT_SCORE),
                         ("k_near", HOT_WINDOW), ("k_top", TYPICAL_ACCURACY + MISS_TYPICAL / MISS_SLOPE), ("k_scale", MISS_SLOPE), ("k_pick", PICK_CPU), ("k_pick_h", PICK_PERSON), ("k_high", MISS_HIGH), ("k_cap", MISS_LIMIT), ("k_free", MISS_FREE * 91.44), ("k_short", MISS_SHORT * 91.44), ("k_open2", (MISS_OPEN * 91.44) ** 2),
                         ("k_reach_o", CATCH_REACH), ("k_reach_h", CATCH_REACH_PERSON),
                         ("k_first", HOLD_FIRST), ("k_step", (HOLD_LAST - HOLD_FIRST) / max(1, round(HOLD_SHARE * 256))),
                         ("k_top_speed", RUN_TOP * 91.44), ("k_acc", RUN_ACC * 91.44), ("k_half_acc", RUN_ACC * 45.72)):
        struct.pack_into("<f", out, assembly.LABELS[label], value)
    struct.pack_into("<I", out, assembly.LABELS["k_share"], round(HOLD_SHARE * 256))
    require(len(out) <= CODE_SIZE, "CPU quarterback rules code exceeds its RX allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")

def sites(code_va=0):
    """Every edit (label, va, retail bytes, installed bytes): the hooks, then the two in-place jumps."""
    from . import nfl2k5_cpu_passer_rules_code as assembly
    calls = [(name, va, before, (b"\xe8" + struct.pack("<i", code_va + assembly.LABELS[label] - va - 5)).ljust(
        len(before), b"\x90")) for name, va, before, label in CALLS]
    return calls + list(EDITS)

def _owned(payload):
    """(applied, edits) from this owner's own bytes, without its neighbors or prerequisites."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    present = any(r["owner"] == OWNER for r in space.layout(payload)["allocations"])
    owned = allocations(payload) if present else None
    edits = sites(owned["code"]["va"] if owned else 0)
    states = set()
    for _name, va, before, after in edits:
        raw = image.read(va, len(before))
        states.add("retail" if raw == before else "applied" if owned and raw == after else "foreign")
    if owned:
        c, d = owned["code"]["va"], owned["data"]["va"]
        require(image.read(d, DATA_SIZE) == bytes(DATA_SIZE), "Foreign initialized CPU quarterback rules state")
        raw = image.read(c, CODE_SIZE)
        states.add("retail" if raw == b"\xcc" * CODE_SIZE else "applied" if raw == code_for(c, d) else "foreign")
    require(states in ({"retail"}, {"applied"}), "Foreign or mixed CPU quarterback rules sites/code")
    applied = states == {"applied"}
    return applied, (edits if applied else [])

def normalized_sites(payload):
    """For neighbor recognizers: this owner's verified sites, or [] when every one of them is retail."""
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    if all(image.read(va, len(before)) == before for _, va, before, _ in sites(0)):
        return []
    applied, edits = _owned(payload)
    require(applied, "Foreign CPU quarterback rules neighbor")
    return edits

def _recognize(payload):
    from . import nfl2k5_cpu_qb_reads as reads
    from . import nfl2k5_cpu_scrambles as scrambles
    from .nfl2k5_cave_oracle import XbeImage
    applied, edits = _owned(payload)
    image = XbeImage(payload)
    from . import nfl2k5_cpu_passer_iq as checkdown  # its pump operands sit in the QB tick
    neighbors = [(name, va, before, None) for owner in (reads, checkdown)
                 for name, va, before, _after in owner.normalized_sites(payload)]
    from . import nfl2k5_qb_accuracy as accuracy  # b81: its hooks share the pass accuracy routine
    neighbors += [(name, va, before, None) for name, va, before, _after in accuracy.normalized_sites(payload)]
    va, before = CPU_SCRAMBLES_HOOK
    if image.read(va, len(before)) != before:
        require(scrambles.status(payload) == "applied", "Foreign CPU scramble neighbor in the QB tick")
        neighbors.append(("cpu_scrambles_threshold", va, before, None))
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for _, at, before, _ in edits + neighbors:
            if va <= at and at + len(before) <= va + size:
                content[at - va:at - va + len(before)] = before
        require(hashlib.sha256(content).hexdigest() == digest, f"Foreign CPU quarterback rules prerequisite at {va:#x}")
    return "applied" if applied else "retail"

def status(payload):
    from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus change words in our places; read beneath them
    payload = menu_areas.underlying_view(payload)
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"

def read_settings(payload):
    return {"status": status(payload)}

def apply(payload):
    """Install, or replay an identical installation."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise CpuPasserRulesError(f"foreign/mixed CPU quarterback rules input: {exc}") from exc
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before = payload
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "CPU quarterbacks 2026 needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    owned = allocations(payload)
    c, d = owned["code"]["va"], owned["data"]["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(c, d))
    edits = sites(c)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for name, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"CPU quarterback rules site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == "applied", "CPU quarterback rules postcondition failed")
    require(space.status(result) == "applied", "CPU quarterback rules allocator postcondition failed")
    return result, dict(common, status="applied",
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt, code_va=hex(c), state_va=hex(d),
                        tuning=dict(hold_share=HOLD_SHARE, hold_first=HOLD_FIRST, hold_last=HOLD_LAST, run_top=RUN_TOP, run_acc=RUN_ACC,
                                    rush_time=RUSH_TIME, hot_score=HOT_SCORE, hot_window=HOT_WINDOW, typical_accuracy=TYPICAL_ACCURACY,
                                    miss_typical=MISS_TYPICAL, miss_slope=MISS_SLOPE, miss_free=MISS_FREE, miss_short=MISS_SHORT, miss_open=MISS_OPEN, pick_cpu=PICK_CPU, pick_person=PICK_PERSON, miss_high=MISS_HIGH,
                                    catch_reach=CATCH_REACH, catch_reach_person=CATCH_REACH_PERSON),
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])

def main(argv=None):
    """Status of a default.xbe, or write the owner to a NEW file (an existing path is never overwritten)."""
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=BUILD_CAPTION + ". " + HELP_TEXT)
    parser.add_argument("--xbe", required=True, type=Path)
    parser.add_argument("--apply", action="store_true", help="write the owner to a new XBE")
    parser.add_argument("--output", type=Path, help="new file only; never overwrite an existing path")
    args = parser.parse_args(argv)
    if args.apply != (args.output is not None):
        parser.error("--apply and --output must be provided together")
    try:
        with args.xbe.open("rb") as stream:
            payload = stream.read(16 * 1024**2 + 1)
        if len(payload) > 16 * 1024**2:
            raise ValueError("Expected a supported executable, not a disc or archive")
        state = status(payload)
        if state == "foreign":
            raise ValueError("Foreign or mixed CPU quarterback rules bytes")
        if args.apply:
            result, receipt = apply(payload)
            created = False
            try:
                with args.output.open("xb") as stream:
                    created = True
                    stream.write(result)
            except BaseException:
                if created:
                    args.output.unlink(missing_ok=True)
                raise
            print(json.dumps(receipt, indent=2))
            return 0
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")
    print(json.dumps({"status": state, "experimental": True, "runtime_witnessed": False, "requests": REQUESTS,
                      "edits": [dict(label=name, va=hex(va), retail=old.hex()) for name, va, old, _ in sites(0)]},
                     indent=2))
    return 0

__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "DATA_SIZE", "EDITS", "GUARDS", "SYMBOLS", "BUILD_CAPTION",
           "HELP_TEXT", "RUSH_TIME",
           "HOT_SCORE", "HOT_WINDOW", "TYPICAL_ACCURACY", "MISS_TYPICAL", "MISS_SLOPE", "MISS_FREE", "MISS_SHORT", "MISS_OPEN", "PICK_CPU", "PICK_PERSON", "MISS_HIGH", "CATCH_REACH", "CATCH_REACH_PERSON", "CALLS",
           "HOLD_SHARE", "HOLD_FIRST", "HOLD_LAST", "RUN_TOP", "RUN_ACC", "apply", "status", "read_settings", "normalized_sites", "allocations",
           "code_for", "sites", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
