"""Pass protection: beaten pass blockers hold their rusher for a rating-based delay. EXPERIMENTAL.

holtbolt (b778, 2026-10-24): "the difficulty makes pass rush incredibly easy for the player and the CPU, even
when you have great guards." The retail engaged-block tick 0x233040 ends a PASS block on the first tick its
heading test passes: the threshold store at 0x233162 writes 0, and the branch at 0x233178 skips the 0.05 s run
constant at 0x23317A, so a rusher who gets a step is free in one simulation tick whatever the ratings. The
start roll 0x230320 already uses Pass Blocking against Pass Rush on passes; the zero shed delay is what turns
every first-contact win into immediate pressure and makes the line's ratings (guards included) disappear.

This owner replaces the zero store with a call that computes, on pass plays only,

    clamp(k_base + k_slope * (Pass Blocking(blocker) - Pass Rush(defender)), k_min, k_max) seconds

through the game's own rating accessor 0x17B010. On run plays it writes 0, exactly as retail, so the retail
0.05 s constant (or b777-ol1's run-blocking owner at 0x23317A, when that owner is installed) is untouched.
Nothing else is changed: the pass start roll, the paired-block animation share, the run latch and the shed
random draw keep every retail byte.

b779-pr1 adds the SIMULATED half of the same feature (Franchise sims, Game Cast, supersim): nine in-place edits
that need no cave and two calls into this owner.  In the sim's pass-play block ``0x108368..0x1084c0`` the
sack/scramble chance is ``1 - clamp(0.875 + o, 0.825, 0.925) - 0.005*QB``, where ``o`` was drawn UNIFORMLY from
``[min(x,-0.1), max(x,0.1)]`` and ``x = Pass Block(team +0x9c) - Pass Rush(team +0xa0)`` plus noise.  ``x`` has a
standard deviation of 0.04, so only the 3.5% of dropbacks with ``|x| > 0.1`` moved the chance.  The edit makes
``o = 0.75 * x`` (a deterministic function of the two lines; a gain below 1 limits how far a roster whose line
ratings differ from the shipped roster's moves the league total) around a centre of 0.866.  It also fixes the
sacker draw ``0x103760``: its candidate weights ``c^3 / (sum over the 14 defensive slots + 0.1)`` gave seven
defensive backs a combined 20% of all sacks (NFL: 5.6%).  The normaliser now sums the eight front slots only (loop
bound ``0x1c -> 0x16``, leftover constant 0.1 -> 0.25) and the candidate list puts the defensive backs last, so a
back gets only the leftover (about 5%, safeties first).  The pass-rusher composite (category 4) weighs Speed and
Agility up and Strength and Tackle down, which moves sacks from big tackles to ends and linebackers (NFL share of
sacks: ends 34%, linebackers 39%, tackles 18%).  Finally the cube ``c^3`` in the draw (``0x1037E0``) and in the
normaliser (``0x10404D``) becomes ``c^3 / (1 + 0.055 * max(0, season half-sacks - 8))`` through two calls into the
owner (``sack_draw`` / ``sack_norm``, season field 19 through the game's getter ``0x14EE40``), so a leader gets
fewer of the next sacks and the normaliser hands them to the rest of the line: the NFL's leaderboard top is flatter
than a pure rating draw gives (12+ sacks: 7 to 11 players a season).

b81 combined calibration (lever 1, the sack lever): the centre is this owner's own float, ``SIM_CENTRE``, a named
constant. v0.8, v0.9 and beta 80 pointed the operand at ``0x1083F8`` at the retail .rdata float ``0x4E73E4`` (0.866, no
other reader), which no owner may rewrite. The owner's 352-byte code allocation has no spare byte (code to offset 316,
its constants to 352), and growing it would move every later late owner and break the in-place upgrade, so the float
lives in the owner's own ``sim_event_chance`` site: that edit already writes 0x3E bytes of which only the first 22 are
code and the rest NOPs. Now a two-byte jump at ``0x1083AE`` steps over the float at ``0x1083B0`` and lands on the same
NOPs. No branch in the executable targets the site's interior (a scan of every retail rel8/rel32 branch and absolute
pointer), so the jump is the only way past the float. The lever was built at 0.866 (the float32 bits at ``0x4E73E4``, so
that install simulated bit for bit like the old one), beta 81 wrote 0.890, and it is fitted to 0.920 on the 2026 ratings
(12/24: 0.890 gave about 1,600 sacks a season and leaders of 20 and more; the NFL has 1,232 to 1,399 and 17.5 to 23). Both
earlier forms read "legacy" and ``apply`` updates them in place to this release's centre.

b81 I38 (2026-12-03). Broadcast clips show the tackle's pass set drifting away from a user edge rusher that is
never touched. The start roll at ``0x230320`` decides, on the snap, whether the rusher is already past his man: on a
pass play the defender wins when ``rand < curve(Pass Rush) + 0.25 - curve(Pass Blocking) + leverage``. The 0.25 at the
``fadd`` operand ``0x230398`` (the retail float ``0x4E696C``) is the head start a rusher needs to skip the engagement
altogether, and it is why a high-rated edge rusher is unblocked on a large share of snaps whatever the tackle's
Pass Blocking. For passes the operand now reads this owner's ``k_min`` float, ``START_BONUS = DELAY_MIN`` (0.10,
``assembly.LABELS["k_min"]``): a rusher must beat the tackle on the ratings and his leverage alone, so the blocker
engages first and the shed-delay above then decides how long he holds. The gauge is one in-place 4-byte operand, and
the owner needed no new constant because its 352-byte allocation has none to spare (see above); read with the same
criteria as the delay, ``START_BONUS`` is the knob. Run plays keep ``0x23034F`` and the run-blocking owner's own
constant; the retail float at ``0x4E696C`` is left as it is because the simulated-game normaliser reads it.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_pass_protection"
CODE_SIZE = 352
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
BUILD_CAPTION = "Pass rush and pass protection: ratings decide who wins"
HELP_TEXT = ("EXPERIMENTAL. Played games: on a pass play a beaten blocker holds his rusher for a moment instead of "
             "the retail instant shed, and how long depends on Pass Blocking against Pass Rush with some variance "
             "from play to play, so elite pass rushers get free and elite tackles hold up. Simulated games "
             "(franchise sims, Game Cast): the sack chance now follows the two lines' ratings instead of mostly a "
             "coin flip, and sacks go to the defensive line and linebackers by Pass Rush (defensive backs only "
             "rarely) as in the NFL. Run blocking keeps every byte of the existing run-blocking option.")
HOOK = ("pass_delay", 0x00233162, bytes.fromhex("c744241800000000"), "pass_delay")
SYMBOLS = dict(rating=0x0017B010, season=0x0014EE40)
# Tuning (seconds, rating units 0..1). The template holds the same values; code_for() writes these.
DELAY_BASE, DELAY_SLOPE, DELAY_MIN, DELAY_MAX = 0.60, 1.40, 0.10, 1.80
TAPER_K, TAPER_START = 0.055, 8   # simulated sacker weight / (1 + TAPER_K * max(0, season half-sacks - TAPER_START))
DELAY_SPREAD = 0.45      # each engagement draws its hold in mean * (1 - spread .. 1 + spread) from a per-play hash
RETAIL_DELAY = 0.0       # 0x233162 stores zero; the run constant at 0x23317A is skipped on passes
# b81 I38: the snap head start the pass start roll (0x230320) gives the rusher. Retail 0.25 at the float 0x4E696C, read
# by the fadd operand at 0x230398; borrowed from this owner's k_min so it costs no new cave byte (the allocation is full).
START_HOOK = ("pass_start_bonus", 0x00230398, struct.pack("<I", 0x004E696C), "k_min")
START_BONUS = DELAY_MIN
GUARDS = (
    (0x00233040, 0x206, "14efc366e02646094b8ff89a6138538fae51a4c6025b0675ec441cd9149b14ee"),  # shed decision
    # b81 I38: the start roll that holds the pass start bonus operand (0x230398). Same span and digest the run-blocking
    # owner guards, with this owner's own sites and the run-blocking sites masked back to retail.
    (0x00230320, 0x1C7, "33d3890db9f73eb2b9c12362d71e1506aa7dbe88ad0bba8a70601a6ac8300678"),  # start roll
)
# --- b779-pr1: simulated games (in place; 0 code, 0 writable, 0 read-only bytes requested) ---
SIM_LIST_VA = 0x004F6B0C
SIM_LIST_RETAIL = (15, 18, 19, 21, 17, 16, 27, 20, 23, 24, 25, 22, 26, 28, -1)   # sacker candidates (slot ids)
SIM_LIST_NEW = (15, 18, 19, 21, 17, 16, 20, 22, 27, 28, 23, 24, 25, 26, -1)      # DL, LB, then backs last
SIM_GAIN_VA = 0x004E6968         # float 0.75 in retail .rdata: the lines' effect on the sack chance (retail: none)
SIM_NORM_VA = 0x004E696C         # float 0.25 (retail 0x4E6D5C = 0.1)
# b81 combined calibration, lever 1: the simulated pass-pressure centre (see the module docstring). Raising it lowers the
# sack-or-scramble chance of every simulated dropback whose centre plus offset stays inside the clamp [0.825, 0.925].
# The combined calibration's 0.890 (2026-11-21) is refitted to 0.920 on the 2026 ratings. Earlier releases read 0.866 (float32
# 0x3F5DB22D, the retail .rdata float LEGACY_CENTRE_VA), which a legacy install keeps until apply() updates it.
SIM_CENTRE = 0.920
PREVIOUS_CENTRES = {"beta 81": 0.890}   # releases whose float sits in the same place; apply() updates it, Retail takes it out
SIM_CENTRE_RANGE = (0.825, 0.925)  # the clamp window around it (0x4F6BD0, 0x4F6BCC); a centre outside it is refused
SIM_CENTRE_VA = 0x001083B0       # the owner's float, inside its own sim_event_chance site
LEGACY_CENTRE_VA = 0x004E73E4    # what v0.8, v0.9 and beta 80 read (the shared 0.875 at 0x4F6BD4 stays for 0x23803E)
SIM_EVENT_VA = 0x00108398
SIM_EVENT_RETAIL = bytes.fromhex("d94424188b4c2418d81d5c6d4e00894c2428dfe0f6c4417408c7442428cdcccc3dd905d86b4f00d85c2418"
                                 "c7442418cdccccbddfe0f6c4057b04894c2418")
SIM_EVENT_CODE = bytes.fromhex("d9442418d80d68694e00d95c24188b4c2418894c2428")   # o = 0.75 * x, kept for the clamp
SIM_CENTRE_OPERAND_VA = 0x001083F8   # the fadd's operand (instruction at 0x1083F6)
SIM_RUSHER_EDITS = (
    ("sim_rusher_slots", 0x0010404C, bytes([0x1C]), bytes([0x16])),
    ("sim_rusher_leftover", 0x00104068, struct.pack("<I", 0x004E6D5C), struct.pack("<I", SIM_NORM_VA)),
    ("sim_rusher_list", SIM_LIST_VA, struct.pack("<15i", *SIM_LIST_RETAIL), struct.pack("<15i", *SIM_LIST_NEW)),
    # category 4 (the pass rusher composite): weights Pass Rush 0.4 stay; Speed 0.1 -> 0.2, Agility 0.1 -> 0.15,
    # Strength 0.2 -> 0.1, Tackle 0.2 -> 0.15, so ends and linebackers outweigh big tackles as in the NFL
    ("sim_rusher_speed", 0x00514E78, struct.pack("<f", 0.1), struct.pack("<f", 0.2)),
    ("sim_rusher_agility", 0x00514E80, struct.pack("<f", 0.1), struct.pack("<f", 0.15)),
    ("sim_rusher_strength", 0x00514E88, struct.pack("<f", 0.2), struct.pack("<f", 0.1)),
    ("sim_rusher_tackle", 0x00514E90, struct.pack("<f", 0.2), struct.pack("<f", 0.15)),
)


_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class PassProtectionError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise PassProtectionError(message)


def centre_bytes(centre=None):
    """The float32 the owner stores for ``centre`` (default: the module's SIM_CENTRE, read at call time)."""
    import math
    centre = SIM_CENTRE if centre is None else centre
    require(isinstance(centre, (int, float)) and not isinstance(centre, bool) and math.isfinite(centre)
            and SIM_CENTRE_RANGE[0] <= centre <= SIM_CENTRE_RANGE[1],
            f"The simulated pass-pressure centre must be from {SIM_CENTRE_RANGE[0]} to {SIM_CENTRE_RANGE[1]}")
    return struct.pack("<f", centre)


def _event_site(centre=None):
    """sim_event_chance's 0x3E bytes: the 22 bytes of code, a jump over the centre float, the float, NOP padding."""
    slot = SIM_CENTRE_VA - SIM_EVENT_VA
    jump = b"\xeb" + bytes([4])                       # jmp short over the four float bytes, onto the NOPs
    require(len(SIM_EVENT_CODE) + len(jump) == slot, "The centre float must follow the event code and its jump")
    return (SIM_EVENT_CODE + jump + centre_bytes(centre)).ljust(len(SIM_EVENT_RETAIL), b"\x90")


def sim_edits(centre=None):
    """The nine in-place simulated-game edits of this release, with the centre float (default SIM_CENTRE)."""
    return (("sim_event_chance", SIM_EVENT_VA, SIM_EVENT_RETAIL, _event_site(centre)),
            ("sim_event_centre", SIM_CENTRE_OPERAND_VA, struct.pack("<I", 0x004F6BD4), struct.pack("<I", SIM_CENTRE_VA)),
            *SIM_RUSHER_EDITS)


# The same nine edits as v0.8, v0.9 and beta 80 installed them ("legacy"): no float in the site, the operand at the
# retail .rdata float. Retail bytes are the same in both forms; only these two "after" values differ.
LEGACY_SIM_EDITS = (
    ("sim_event_chance", SIM_EVENT_VA, SIM_EVENT_RETAIL, SIM_EVENT_CODE.ljust(len(SIM_EVENT_RETAIL), b"\x90")),
    ("sim_event_centre", SIM_CENTRE_OPERAND_VA, struct.pack("<I", 0x004F6BD4), struct.pack("<I", LEGACY_CENTRE_VA)),
    *SIM_RUSHER_EDITS)
SIM_EDITS = sim_edits()   # at the module's SIM_CENTRE; the owner itself calls sim_edits(), so a changed constant applies
SIM_GUARDS = (          # (va, size, sha256 of the retail bytes): the pass-play block, the sacker draw, the normaliser
    (0x00108340, 0x180, "6dd48d900dd0e5db53e3da2f06fb5ed310bcce76dbdbeae68a7ca503f3e373f2"),
    (0x00103760, 0x0F2, "687d3b1ffbe23412b264c51348747fb8ba0a11ddfb49a25706429c5d60e27930"),
    (0x00103F61, 0x220, "962183d67eb47d7b99ff6152a4f2d95eb8454c4cea3c1b0b6d64f4ff33fc0c80"),
    (0x00514E50, 0x048, "9839d631c32d91bea828cfd8d86fe6f7d0916fbeef5771d979f4d404436b8313"),                  # the pass-rusher composite entry (count, weights, getters)
)
# 0x17B010 is not hash-guarded: the abilities runtime replaces its entry with a jump to its own copy of the
# accessor on the release disc, so its bytes are not a stable prerequisite. Every call still goes through
# the game's accessor and its own slider/fatigue terms.


def allocation(payload):
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"], rows[0]["align"]) == ("code", CODE_SIZE, 16),
            "Missing or foreign pass-protection allocation")
    return rows[0]


def code_for(code_va):
    from . import nfl2k5_pass_protection_code as assembly
    symbols = dict(SYMBOLS, code=code_va)
    out = bytearray(assembly.CODE)
    for off, kind, symbol, value in assembly.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", out, off)[0]
        if kind == 2:
            target -= code_va + off
        struct.pack_into("<I", out, off, target & 0xFFFFFFFF)
    for label, value in (("k_base", DELAY_BASE), ("k_slope", DELAY_SLOPE),
                         ("k_min", DELAY_MIN), ("k_max", DELAY_MAX),
                         ("k_floor", 1.0 - DELAY_SPREAD), ("k_scale", 2.0 * DELAY_SPREAD / 65535.0)):
        struct.pack_into("<f", out, assembly.LABELS[label], value)
    struct.pack_into("<f", out, assembly.LABELS["k_taper"], TAPER_K)
    struct.pack_into("<i", out, assembly.LABELS["k_start_i"], TAPER_START)
    require(len(out) <= CODE_SIZE, "Pass-protection code exceeds its RX allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va=0, *, start_bonus=True):
    """The played-game sites: the pass delay hook and (``start_bonus``) the b81 I38 start-roll operand."""
    from . import nfl2k5_pass_protection_code as assembly
    name, va, before, label = HOOK
    call = b"\xe8" + struct.pack("<i", code_va + assembly.LABELS[label] - va - 5)
    start, start_va, start_before, start_label = START_HOOK
    out = [(name, va, before, call.ljust(len(before), b"\x90"))]
    if start_bonus:
        out.append((start, start_va, start_before, struct.pack("<I", (code_va + assembly.LABELS[start_label]) & 0xFFFFFFFF)))
    return out


def _recognize_owner(payload):
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    present = any(r["owner"] == OWNER for r in space.layout(payload)["allocations"])
    owned = allocation(payload) if present else None
    edits = sites(owned["va"] if owned else 0)
    states = set()
    for name, va, before, after in edits:
        raw = image.read(va, len(before))
        state = "retail" if raw == before else "applied" if owned and raw == after else "foreign"
        # b81 I38: the pass start bonus is a site of its own, so a disc does not have to have been built from this
        # release to read as applied; a retail start site on an applied owner is the form apply() upgrades in place.
        if name == START_HOOK[0] and state == "retail" and owned:
            continue
        states.add(state)
    if owned:
        raw = image.read(owned["va"], CODE_SIZE)
        states.add("retail" if raw == b"\xcc" * CODE_SIZE else "applied" if raw == code_for(owned["va"]) else "foreign")
    require(states in ({"retail"}, {"applied"}), "Foreign or mixed pass-protection sites/code")
    # The b777-ol1 run-blocking owner hooks two bytes inside 0x233040 (its run delay at 0x23317A and its
    # shed draw at 0x2331C5). When that owner is present, treat its exact applied bytes as retail for this
    # guard, exactly as its own recognizer masks its edits. Pass protection composes with it by design.
    masked = list(edits)
    from . import nfl2k5_run_blocking as run_blocking
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == run_blocking.OWNER]
    if rows:
        masked.extend(run_blocking.sites(rows[0]["va"]))
    from . import nfl2k5_person_runs as person_runs
    masked.extend(person_runs.masked_sites(payload))      # b81: likewise its calls in these routines
    from . import nfl2k5_line_play as line_play     # b81: its charged-rusher call sits inside the start roll
    masked.extend(line_play.installed_sites(payload))
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for _, at, before, _ in masked:
            if va <= at and at + len(before) <= va + size:
                content[at - va:at - va + len(before)] = before
        require(hashlib.sha256(content).hexdigest() == digest, f"Foreign pass-protection prerequisite at {va:#x}")
    return next(iter(states))


SIM_HOOKS = (            # (label, va, retail bytes, entry label): two x87 multiply pairs become calls into the owner
    ("sim_sacker_taper_draw", 0x001037E0, bytes.fromhex("d84c2408d84c2408"), "sack_draw"),
    ("sim_sacker_taper_norm", 0x0010404D, bytes.fromhex("d84c2438d84c2438"), "sack_norm"),
)


def sim_hook_sites(code_va=0):
    from . import nfl2k5_pass_protection_code as assembly
    out = []
    for name, va, before, label in SIM_HOOKS:
        call = b"\xe8" + struct.pack("<i", code_va + assembly.LABELS[label] - va - 5)
        out.append((name, va, before, call.ljust(len(before), b"\x90")))
    return out


SIM_FORMS = ("applied", *PREVIOUS_CENTRES, "legacy")      # the installed forms, this release's first
OLDER_SIM_FORMS = SIM_FORMS[1:]                           # apply() updates these in place; the status calls them "legacy"


def sim_sites(code_va=0, *, form="applied"):
    """The simulated-game sites as (label, va, retail bytes, installed bytes): this release's form ("applied") or the
    one v0.8, v0.9 and beta 80 installed ("legacy"), or an earlier release's with its own centre (PREVIOUS_CENTRES)."""
    require(form in SIM_FORMS, f"Unknown simulated pass-rush form {form!r}")
    edits = (LEGACY_SIM_EDITS if form == "legacy" else sim_edits(PREVIOUS_CENTRES.get(form)))
    return list(edits) + sim_hook_sites(code_va)


def _owner_va(payload):
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    return rows[0]["va"] if rows else None


def _sim_state(payload):
    """'retail', 'applied', an earlier release's name from PREVIOUS_CENTRES ('beta 81') or 'legacy' (v0.8, v0.9, beta 80)
    for the simulated-game edits; raises on anything else.

    Every site must be in the same form: all retail bytes, or all of one form's bytes."""
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    owned = _owner_va(payload)
    forms = {form: sim_sites(owned or 0, form=form) for form in SIM_FORMS}
    raws = [image.read(va, len(before)) for _name, va, before, _after in forms["applied"]]
    if all(raw == before for raw, (_n, _va, before, _a) in zip(raws, forms["applied"])):
        state = "retail"
    else:
        state = next((form for form, edits in forms.items()
                      if owned and all(raw == after for raw, (_n, _va, _b, after) in zip(raws, edits))), None)
        require(state is not None, "Foreign or mixed simulated pass-rush sites")
    for va, size, digest in SIM_GUARDS:
        content = bytearray(image.read(va, size))
        for _name, at, before, _after in forms["applied"]:
            if va <= at and at + len(before) <= va + size:
                content[at - va:at - va + len(before)] = before
        require(hashlib.sha256(content).hexdigest() == digest, f"Foreign simulated pass-rush prerequisite at {va:#x}")
    return state


def _recognize(payload):
    """'retail', 'applied', 'legacy' (the v0.8 to beta 81 simulated edits: apply updates them in place), or
    'partial' (the played-game owner installed, the simulated edits not).

    A disc built by the b778 owner (160 bytes) is not recognised: the owner grew to 240 bytes, so such an image is
    'foreign' and is rebuilt from the retail dump like every other owner."""
    owner = _recognize_owner(payload)
    sim = _sim_state(payload)
    if sim in OLDER_SIM_FORMS:
        return "legacy"
    return owner if owner == sim else "partial"


def sim_centre(payload):
    """The centre the installed simulated edits add (this release's float, or the legacy .rdata float); None if retail."""
    from .nfl2k5_cave_oracle import XbeImage
    state = _sim_state(payload)
    if state == "retail":
        return None
    return struct.unpack("<f", XbeImage(payload).read(LEGACY_CENTRE_VA if state == "legacy" else SIM_CENTRE_VA, 4))[0]


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def read_settings(payload):
    state = status(payload)
    out = {"status": state}
    if state in ("applied", "legacy"):
        out["sim_centre"] = sim_centre(payload)
    return out


def start_bonus_state(payload):
    """'retail', 'applied' or 'foreign' for the b81 I38 pass start bonus operand (0x230398)."""
    from . import nfl2k5_pass_protection_code as assembly
    from .nfl2k5_cave_oracle import XbeImage
    name, va, before, label = START_HOOK
    raw = XbeImage(payload).read(va, len(before))
    owned = _owner_va(payload)
    if owned is None:       # the owner is not installed: the operand can only be retail (or foreign), never applied
        return "retail" if raw == before else "foreign"
    after = struct.pack("<I", (owned + assembly.LABELS[label]) & 0xFFFFFFFF)
    return "retail" if raw == before else "applied" if raw == after else "foreign"


def _write_start_bonus(payload):
    """Point the pass start roll's fadd operand at this owner's k_min float; only that operand's bytes change."""
    from . import nfl2k5_pass_protection_code as assembly
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    name, va, before, label = START_HOOK
    after = struct.pack("<I", (allocation(payload)["va"] + assembly.LABELS[label]) & 0xFFFFFFFF)
    image = XbeImage(payload)
    off = image.offset(va, len(before))
    buf = bytearray(payload)
    require(bytes(buf[off:off + len(before)]) == before, f"Pass-protection start site {va:#x} is not retail")
    buf[off:off + len(before)] = after
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    return bytes(buf), [(name, va, before, after)]


def _clear_start_bonus(payload):
    """The exact inverse of _write_start_bonus: the pass start roll's operand back to the retail float (0x4E696C).
    The operand must read as this owner's applied form; only its four bytes (and the section digests) change."""
    from . import nfl2k5_pass_protection_code as assembly
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    name, va, before, label = START_HOOK
    after = struct.pack("<I", (_owner_va(payload) + assembly.LABELS[label]) & 0xFFFFFFFF)
    image = XbeImage(payload)
    off = image.offset(va, len(before))
    buf = bytearray(payload)
    require(bytes(buf[off:off + len(before)]) == after, f"Pass-protection start site {va:#x} is not applied")
    buf[off:off + len(before)] = before
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    return bytes(buf), [(name, va, after, before)]


def _apply_owner(payload, *, start_bonus=True):
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "Pass protection needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va))
    edits = sites(code_va, start_bonus=start_bonus)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"Pass-protection site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    return bytes(buf), allocation_receipt, code_va, edits


def _write_sim(payload, current, wanted):
    """Move every simulated-game site from form ``current`` to form ``wanted`` ('retail' or one of SIM_FORMS),
    authenticating each site's present bytes first; returns (payload, the sites whose bytes changed)."""
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    buf = bytearray(payload)
    owned = _owner_va(payload)
    require(owned is not None, "The simulated sacker taper calls into the pass-protection owner, which is not installed")
    def installed(form):
        return [(name, va, before if form == "retail" else after)
                for name, va, before, after in sim_sites(owned, form="applied" if form == "retail" else form)]
    changed = []
    for (name, va, old), (_n, _va, new) in zip(installed(current), installed(wanted)):
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"Simulated pass-rush site {va:#x} is not {current}")
        if old != new:
            buf[off:off + len(old)] = new
            changed.append((name, va, old, new))
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    return bytes(buf), changed


def _apply_sim(payload):
    return _write_sim(payload, "retail", "applied")[0]


def restore_sim(payload):
    """Retail for everything ``apply`` adds beyond the played-game hook: the nine simulated-game edits and the two taper
    calls back to their retail bytes, from this release's form or the legacy one, and the b81 I38 pass start bonus
    operand (0x230398) back to the retail float, so this is the exact inverse of ``apply``'s later steps (no
    pass_start_bonus bytes remain). The played delay hook and the owner's code stay installed, so the result reads
    'partial' (which apply completes, start bonus included). A payload that is already retail in every one of those
    sites is returned unchanged."""
    try:
        state = _sim_state(payload)
        bonus = start_bonus_state(payload)
    except _ERRORS as exc:
        raise PassProtectionError(f"foreign/mixed pass-protection input: {exc}") from exc
    require(bonus in ("retail", "applied"), "Foreign pass-protection start site: not restoring it")
    if state == "retail" and bonus == "retail":
        return payload, dict(owner=OWNER, status="retail", changed_bytes=0, edits=[])
    result, changed = payload, []
    if state != "retail":
        result, changed = _write_sim(result, state, "retail")
        require(_sim_state(result) == "retail", "Simulated pass-rush restore postcondition failed")
    if bonus == "applied":
        result, cleared = _clear_start_bonus(result)
        changed = changed + cleared
    require(start_bonus_state(result) == "retail", "Pass start bonus restore postcondition failed")
    from . import nfl2k5_xbe_space as space
    return result, dict(owner=OWNER, status="retail", restored_from=state,
                        changed_bytes=space.count_differing_bytes(payload, result),
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex())
                               for name, va, old, new in changed])


def apply(payload):
    """Install, or replay an identical installation.  Completes a 'partial' build (played half only) in place, and
    updates an older install in place, including the b81 I38 pass start bonus (``restore_sim`` takes it back out)."""
    from . import nfl2k5_xbe_space as space
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise PassProtectionError(f"foreign/mixed pass-protection input: {exc}") from exc
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state == "applied" and start_bonus_state(payload) == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before = payload
    allocation_receipt, code_va, labels = {}, None, []
    if state == "retail":
        payload, allocation_receipt, code_va, edits = _apply_owner(payload)
        labels += [dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits]
    elif start_bonus_state(payload) == "retail":
        # b81 I38: an install from before this release (beta 80 and the preview discs) already carries the
        # played-game hook and the owner's code; only the pass start roll's operand is still retail, so it is
        # rewritten in place and the rest of the owner keeps its bytes.
        payload, edits = _write_start_bonus(payload)
        labels += [dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits]
    upgraded_from = None
    sim = _sim_state(payload)
    if sim != "applied":
        # b81 combined calibration: a legacy install keeps its seven shared edits and two calls; only the event site
        # (now carrying the centre float) and the centre operand are rewritten, in place; from beta 81 only the float.
        payload, changed = _write_sim(payload, sim, "applied")
        labels += [dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in changed]
        upgraded_from = None if sim == "retail" else sim
    result = payload
    require(_recognize(result) == "applied" and space.status(result) == "applied",
            "Pass-protection postcondition failed")
    code_va = code_va if code_va is not None else allocation(result)["va"]
    return result, dict(common, status="applied",
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt, code_va=hex(code_va), edits=labels,
                        simulated_sacks=True, sim_centre=sim_centre(result),
                        **({"upgraded_from": upgraded_from} if upgraded_from else {}),
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "GUARDS", "HOOK", "START_HOOK", "START_BONUS", "apply", "status", "read_settings",
           "start_bonus_state", "restore_sim", "sim_centre",
           "allocation", "code_for", "sites", "sim_sites", "sim_hook_sites", "sim_edits", "SIM_HOOKS", "SIM_EDITS",
           "LEGACY_SIM_EDITS", "SIM_CENTRE", "SIM_CENTRE_VA", "LEGACY_CENTRE_VA", "SIM_GUARDS", "DELAY_BASE", "DELAY_SLOPE", "DELAY_MIN", "DELAY_MAX"]
