"""QB accuracy on short and on-the-run throws, USA retail. EXPERIMENTAL / UNWITNESSED.

The pass accuracy routine (0x2D9700, shared by human and CPU passers) turns its error sum into a miss distance D
(curve 0x50BE20 of throw distance plus error) and moves the target D along an error heading. Measured natively on
the b776 disc (b777 qb3 report): a set QB is exact to about 35 yd whatever his rating, but a QB on the move misses
drags, outs, slants and digs by 0.5-2.3 yd, nearly always AHEAD of the receiver along the QB's run (outs sail toward
the sideline), and that miss ignores Pass Accuracy (the rating only scales positive error sums; a human QB on the
run has a negative sum). CPU QBs on the run also throw knee-high, from the height error that rides with D.

This owner hooks the store of D (0x2D9F18). When the throw has a miss and is shorter than 40 yd it scales the miss
and its height error by the QB's own Pass Accuracy (k_acc curve in the cave: 0.55 -> 0.9, 0.7 -> 0.62,
0.8 -> 0.45, 0.9 -> 0.3, 1.0 -> 0.18), fully to 20 yd and fading to retail at 40 yd, and turns the error heading
180 degrees with probability 0.5 x that weight, so misses land behind the receiver as often as ahead. Ratings,
grades, ball flight, catching and interceptions are untouched; a throw with no miss (a set QB) is byte-for-byte
retail. Settings are build-time only.

b778 qa1: screen passes are retail again. b777 qb3 had changed one operand (0x226834, cmp edx,9 -> 0x20) so a screen
receiver (route kind 9) was led along his route to his screen spot. That rested on a fixture whose receiver never had
the moving animation flag, so retail looked like "aim at his release spot". In the game retail leads a MOVING screen
receiver: the kind-9 shortcut returns 0 for a moving player and the target routine 0x2F43E0 then extrapolates his
root-motion velocity (0x2F4350) over the flight time. With the operand changed, a back or bubble receiver who keeps
running at or past his spot was thrown to the spot itself, behind him (native: 5.3 yd behind a back running 7 yd/s
through his spot, 7.7 yd when 2 yd past it; on the released v0.6.1 disc a live CPU screen release was aimed at the
back's release x where retail led him 1.24 yd along his run). The operand is no longer touched; the predictor span
stays a guarded prerequisite.

b778 qa1 (follow-up) adds two pieces, both inside the solver/predictor spans already guarded here:
- BACK (0x2DAE12): for a target at or behind the line of scrimmage retail moves a moving receiver's aim 1 yd downfield,
  so a back on a swing or flat is thrown a yard upfield of his path and reaches back for it. For a halfback or fullback
  (field role byte [player+0x2C] 10 or 11) the yard is dropped; every other receiver, and every target past the line,
  keeps retail's offset. The receiver comes from the release frame ([ebp+0x34] inside the solver; both solver calls in
  the release 0x2DAF10 leave it there; the release span is a guard).
- SCREEN (the route-kind-9 "je" at 0x226837): a MOVING screen back whose downfield velocity is below -0.5 yd/s (drifting
  back toward the QB: the b776 "HB screen, he starts running backwards") is aimed at his screen spot (the predictor's
  route path); a back running out, through or past his spot, or standing, keeps retail (velocity lead / his spot).

b777 qb4 adds quick-throw placement (LEAD hook, same cave): when a moving receiver runs within 45 degrees of the throw
line (quick outs, flats, bubbles), the lead solver 0x2DA8E0 moves the target 1.5 yd sideways off his path toward the
QB (constant 0x4F0F74, 137.16 cm), so quick outs and flats arrive underneath him and he reaches back (10/20). None of the game's
68 side-catch running catch records reaches 1.5 yd sideways. The offset is now scaled by the target's depth past the
line: none up to 8 yd (and behind the line), fading back to retail by 10 yd, so intermediate and deep placement is
byte-for-byte retail. The shared constant is not touched.

b81 final (bullets to posts and deep crossers just missed their man): deeper than 8 yd a PERSON's bullet gets neither
that sideways offset nor the solver's second one (up to 0.33 yd further along the receiver's run); the ball goes to the
point the solver predicts for him. Lobs and touch passes (hold below 0.5) keep both. The test sits in the spare bytes of
the LEAD hook place itself (PERSON_VA, behind the jump), so the code size stays. A computer's throw takes the old path.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_qb_accuracy"
CODE_SIZE = 448                     # b778 qa1: +64 (back offset, screen drift; was 384)
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
BUILD_CAPTION = "Accurate short throws and throws on the run (experimental)"
HELP_TEXT = ("EXPERIMENTAL. Quarterbacks stop overthrowing drags, outs, slants and digs, above all on the run: a miss "
             "on a throw under 40 yards now shrinks with the passer's own Pass Accuracy (a 90 passer misses by about a "
             "third of what he did, a 55 passer about as before) and lands behind the receiver as often as ahead of "
             "him. Quick outs, flats and bubbles are thrown on the receiver's path instead of a yard and a half "
             "underneath him, so he can catch them in stride. Swings and flats to backs behind the line arrive on "
             "his path, and a screen back drifting back toward the quarterback is thrown his screen spot. Ratings and "
             "grades are unchanged. Your own bullet passes deeper than 8 yards go to the receiver's path instead of a yard "
             "and a half beside it; lobs and the computer's deep balls keep their native placement.")
HOOK = ("miss_store", 0x002D9F18, bytes.fromhex("d95c24148b5d08"), "place")
# b777 qb3 changed the screen-route shortcut operand at 0x226834 (09 -> 20); b778 qa1 dropped that edit (see the module
# docstring). A disc built with it reads as foreign here; rebuild from a supported source.
# b777 qb4: the lead solver's placement tail (fld sin; fmul [0x4F0F74]; fadd x; fstp x; fld cos; ...; fstp z) at
# 0x2DAD97..0x2DADBB becomes a jmp to the cave's depth-scaled copy, which returns to 0x2DADBB.
LEAD = ("quick_lead", 0x002DAD97, bytes.fromhex("d9442434d80d740f4f00d8442450d95c2450d9442430d80d740f4f00d8442458d95c2458"),
        "lead")
PERSON_VA = LEAD[1] + 5             # b81 final: the rest of the replaced placement tail, 31 bytes
AIM_DONE = 0x002DAED8               # the solver's end (its final clamp; the CPU passer rules' aim limit hooks it)
# b778 qa1: swings and flats to backs at or behind the line meet the back on his path (BACK), and a screen back drifting
# back toward the QB is aimed at his screen spot (SCREEN). See tools/nfl2k5_qb_accuracy.S for both.
BACK = ("back_offset", 0x002DAE12, bytes.fromhex("c744241c48e1b642eb40"), "back")
SCREEN = ("screen_drift", 0x00226837, bytes.fromhex("0f8425020000"), "screen")
SYMBOLS = dict(resume=0x002D9F1F, person_lead=PERSON_VA, curve=0x001B0AE0, rng=0x00048B90, lead_resume=0x002DADBB,
               back_resume=0x002DAE5C, screen_route=0x0022683D, screen_shortcut=0x00226A62)
GUARDS = (
    (0x002DA8E0, 1580, "2fa96051127785d54f6c44946bd3e12e0081c9cfd5a8a00a401423bedbb68c93"),   # lead solver (qb4)
    (0x002DAF10, 0x190, "753df0b4caf2b63bd882e33f59e285689590c151cf65b476458ed1e016410b58"),                                               # release: receiver slot (qa1)
    (0x004E4180, 4, "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119"),                                                    # retail 0.0 (qa1)
    (0x004E419C, 4, "e00e5eb9444182f352323374ef4e08ebcb784725fdd4fd612d7730540b3e0c8c"),                                                    # retail 1.0 (qa1)
    (0x002266A0, 1065, "e2801e152a366ce1276175628d2c40b801d0195a600ed16df846c32f3d10bc87"),   # route predictor
    (0x002D9700, 2970, "280d1b3ea95293545b304cea962c13058060f4fc170146918a140860383c3243"),   # accuracy routine
    (0x001B0AE0, 122, "11b02ee0ad143dd1a8ad979ef069c120ce71498014efd893b68a40aca8a7f6c5"),    # curve interpolator
    (0x00048B50, 105, "27476b10d12effcb7ebcdc155d01e15fdaf28b0d4a566b6e1c5bf1ac3f64959a"),    # native RNG
    (0x0050BDEC, 52, "d63a8f3b9f7e6221fb2dc1d5a21d8890a07328eabb93009a49665f433076d2d5"),     # Pass Accuracy factor curve
    (0x0050BE20, 44, "6e9d21819979887a38c05a833a09de5061c7255b1d0bed1bbdd0d5b65a10e525"),     # miss curve
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class QbAccuracyError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise QbAccuracyError(message)


def allocation(payload):
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"], rows[0]["align"]) == ("code", CODE_SIZE, 16),
            "Missing or foreign QB accuracy allocation")
    return rows[0]


def code_for(code_va):
    from . import nfl2k5_qb_accuracy_code as assembly
    symbols = dict(SYMBOLS, code=code_va)
    out = bytearray(assembly.CODE)
    for off, kind, symbol, value in assembly.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", out, off)[0]
        if kind == 2:
            target -= code_va + off
        struct.pack_into("<I", out, off, target & 0xFFFFFFFF)
    require(len(out) <= CODE_SIZE, "QB accuracy code exceeds its RX allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def person_code(code_va):
    """At PERSON_VA (31 bytes), target deeper than 8 yd: a bullet by a person's passer skips both placement offsets."""
    from . import nfl2k5_qb_accuracy_code as assembly
    out = bytes.fromhex("8b4424048b400c8338ff740d")   # eax = [[passer+0xC]]; -1 = a computer's passer: je cpu
    out += bytes.fromhex("807d1f3f7207")               # cmp byte ptr [ebp+0x1f], 0x3f (hold < 0.5: lob, touch): jb cpu
    out += b"\xdd\xd8\xe9" + struct.pack("<i", AIM_DONE - (PERSON_VA + len(out) + 7))     # fstp st(0); jmp AIM_DONE
    return out + b"\xe9" + struct.pack("<i", code_va + assembly.LABELS["lead_cpu"] - (PERSON_VA + len(out) + 5))


def sites(code_va=0):
    from . import nfl2k5_qb_accuracy_code as assembly
    edits = []
    for name, va, before, label in (HOOK, LEAD, BACK):
        jump = b"\xe9" + struct.pack("<i", code_va + assembly.LABELS[label] - va - 5)
        if label == "lead":
            jump += person_code(code_va)
        edits.append((name, va, before, jump.ljust(len(before), b"\x90")))
    name, va, before, label = SCREEN                      # keep the conditional: je rel32 into the cave
    edits.append((name, va, before, b"\x0f\x84" + struct.pack("<i", code_va + assembly.LABELS[label] - va - 6)))
    return edits


def _owned(payload):
    """(state, edits) from this owner's own bytes, without its neighbors or prerequisites."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    present = any(r["owner"] == OWNER for r in space.layout(payload)["allocations"])
    owned = allocation(payload) if present else None
    edits = sites(owned["va"] if owned else 0)
    states = set()
    for _name, va, before, after in edits:
        raw = image.read(va, len(before))
        states.add("retail" if raw == before else "applied" if owned and raw == after else "foreign")
    if owned:
        raw = image.read(owned["va"], CODE_SIZE)
        states.add("retail" if raw == b"\xcc" * CODE_SIZE else "applied" if raw == code_for(owned["va"]) else "foreign")
    require(states in ({"retail"}, {"applied"}), "Foreign or mixed QB accuracy site/code")
    return next(iter(states)), edits


def normalized_sites(payload):
    """For neighbor recognizers: this owner's verified sites, or [] when every one of them is retail."""
    state, edits = _owned(payload)
    return edits if state == "applied" else []


def _recognize(payload):
    from . import nfl2k5_cpu_passer_rules as passer
    from .nfl2k5_cave_oracle import XbeImage
    state, edits = _owned(payload)
    image = XbeImage(payload)
    neighbors = passer.normalized_sites(payload)  # b81: the CPU quarterback rules' miss hook 0x2D9F75 and aim limit 0x2DAED8
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for _, at, before, _ in edits + neighbors:
            if va <= at and at + len(before) <= va + size:
                content[at - va:at - va + len(before)] = before
        require(hashlib.sha256(content).hexdigest() == digest, f"Foreign QB accuracy prerequisite at {va:#x}")
    return state


def status(payload):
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
        raise QbAccuracyError(f"foreign/mixed QB accuracy input: {exc}") from exc
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before = payload
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "QB accuracy needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"QB accuracy site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == "applied" and space.status(result) == "applied",
            "QB accuracy postcondition failed")
    return result, dict(common, status="applied",
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "GUARDS", "HOOK", "LEAD", "BACK", "SCREEN", "person_code", "apply", "status", "read_settings", "allocation", "code_for", "sites"]
