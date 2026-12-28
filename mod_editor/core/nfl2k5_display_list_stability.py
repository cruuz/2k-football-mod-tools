"""xemu display-list stability fix: the frame list's release callback runs from the D3D ring.

Why (job b76-z2, 2026-09-22)
----------------------------
xemu 0.8.136 aborts in the pregame intro with ``pfifo.c:426 Reserved pb command`` (or
``pfifo.c:299 Dma value is out of range``), on the retail disc as well as on SOFTDRINK builds.
An instrumented xemu captured the bad word: the last word of the frame's display list, the JMP
back into the D3D ring (published as ``0x010f6695``), had been overwritten by the first float of
the next frame's list (``0x3ed9d9db``) before xemu's DMA pusher fetched it.

How the retail engine submits a frame (all Xbox virtual addresses)
------------------------------------------------------------------
``0x28DE0`` (frame submit) waits for the other list set (``0x33660`` spins on ``[set+8]``),
closes the current set's chain with ``0x334E0`` and links it into the ring with ``0x34130``:

* ``0x334E0`` appends ``[0x81d8c][0x33410][set]`` (the callback and its context in the two
  clear-value registers), ``[0x40110][0]`` (WAIT_FOR_IDLE) and ``[0x40100][7]`` (a NOP with a
  parameter: a PGRAPH software method).
* ``0x34130`` reserves eight ring dwords (``0x33D10``), writes ``[JMP list]`` into the ring,
  ``[JMP ring+4]`` into the list's end slot, then ``[0x41d8c][0xe60690]`` (the retail clear value
  back) and kicks the ring (``0x33D30``).
* D3D's software-method handler (``0x42D900``, case 7) calls ``0x33410``, which clears
  ``[set+8]``; the game records the next frame into that set's buffer at once.

On the NV2A the DMA pusher runs ahead of the puller into CACHE1 and executes JMPs itself, so
the list's return JMP has been fetched long before the software-method interrupt is serviced.
xemu's pusher and puller share one thread: the pusher stops at the NOP and reads the return JMP
only after the guest acknowledged the interrupt and the FIFO thread ran again (2.5 ms later in
the captured run). If the game has re-recorded the buffer by then, the pusher executes list data
as commands.

The patch
---------
It moves the software-method NOP from the end of the list into the ring, right after the list's
return point::

    retail   list: ... [cb ctx][WAIT_FOR_IDLE][NOP 7][JMP ring+4]   ring: [JMP list][clear value]
    patched  list: ... [cb ctx][WAIT_FOR_IDLE][JMP ring+4]          ring: [JMP list][NOP 7][clear value]

The GPU receives the same methods in the same order (a JMP is not a method), so a console
behaves as before. The pusher now waits for the callback inside the ring, which D3D only
reuses after its fences pass, instead of inside a list buffer the callback hands back to the
game. Two pinned .text spans: the two NOP stores in ``0x334E0`` are jumped over, and
``0x34130`` is re-encoded in its own 80 bytes (72 bytes of code plus 8 bytes of padding, one
caller, no cave). The ring reservation stays eight dwords; the runner now uses five.
The capture and the probe runs are in the job report ``B76_Z2_REPORT.md``.

The overfull frame (beta 81, 2026-12-23)
----------------------------------------
Nothing measures the room while a frame is recorded; ``0x334E0`` looks at every piece of the chain
once, at the end. If one has a dword or less left behind its jump to the next (the "opaque" piece
holds 0x2A0000 bytes), the frame is meant to be dropped: the branch at ``0x33582`` wants to hand an
empty list to the runner. It copies the caller's list end into the list start before anybody has
written that end, so the runner gets whatever the stack held and writes to it. Seen in a scene after
a play with 21 players at the closest detail: a frame of 2,755,984 bytes, the pointer was 0x246, an
access violation at ``0x34150``. An xemu abort in the command puller in the same kind of scene of an
earlier run probably has the same cause (the pieces behind the full one were overwritten).

The third span makes the branch do what it was written for. The chain end has just appended the
callback registers and WAIT_FOR_IDLE, five dwords; the frame is submitted as that tail alone, with
the busy flag set, through the normal exit. The picture stands for that frame and the game goes on.
Forced in the running game by lowering the piece's end word: five seconds of overfull frames three
times over with the span, a crash in the first such frame without it, at the same address with the
same value. It needs the first two spans: with the release NOP in the ring, a dropped frame has to
load the callback registers too.

Frozen vertices (beta 81, 2026-12-27)
------------------------------------
xemu keeps a copy of the vertices on the graphics card and brings a 4 KB page over again only when it
is marked as changed. The first write after a draw sets the mark and then takes the page's "tell me"
flag out of the processor's page table (``accel/tcg/cputlb.c``, ``notdirty_write``). When the graphics
thread clears the mark between the two, the page has neither mark nor flag, and no later write is noticed
until the page is looked up again. How soon that is depends on the size of xemu's page table, which is
set by its last flushes during the start and differs from run to run: a tenth of a second or minutes.
The scorebar's places lie in one such page and its letters and colours in the next. New letters
then stand in old places ("1:42" as "1=42") and the arrow stands over the wrong club. The bar writes its
places again for every picture; that does not help.

The chain end runs once for every picture, and the first span leaves 16 bytes free in it. ``apply_page_reload``
writes CR3 there with its own value. It is only for a disc that needs 128 MB (the K128 entry calls it beside
``apply_room``), so the LITE program stays as it is. xemu then looks every page up again and sets the flags anew, so a lost mark lasts for about
one picture, for every page of the game. On a console the processor only reads its page entries again; the
game runs with full rights (it uses WBINVD itself). Seen with a test build of xemu that forces the loss: without these
bytes the bar stayed broken for three minutes, with them each forced loss was over within 0.13 seconds. Not run on a console.

More room on a 128 MB disc (beta 81)
------------------------------------
A frame that is skipped stands still, and a scene that stays overfull stands still for as long. The
game asks for the "opaque" piece once at boot, at ``0x73EC0`` (``mov edx, 0x2A0000``), twice, one for
each of the two sets, taken from the top of its memory. ``apply_room`` asks for 0x340000 bytes
(3.25 MB) instead. That costs 1.25 MB of the main heap, which a disc that needs 128 MB has to spare; the
128 MB memory option calls it, only when its entry stops the game on a 64 MB console and only with its
early form: the late form leaves the main heap at the size it has on 64 MB, without room for this.

Test discs of 2026-12-23 asked for 0x400000. That left 6.41 MB of the main heap free in the fullest
place (the space stadium by day). The fullest frame read in running games was 94 percent of the
original piece, about 2,587,000 bytes; 0x340000 keeps 31 percent over that. It also holds the frame of
2,755,984 bytes above. ``apply_room`` turns such a disc into the new size.
"""

from __future__ import annotations

import struct
from typing import Mapping

from . import nfl2k5_rdata_sites as rdata

# --- the engine, pinned for the report and the tests (never written) ----------------------------
FRAME_SUBMIT_VA = 0x00028DE0         # the only caller of both spans below
LIST_WAIT_VA = 0x00033660            # spins while [set+8] != 0
CHAIN_END_VA = 0x000334E0            # appends the callback registers, WAIT_FOR_IDLE and NOP 7
CALLBACK_VA = 0x00033410             # mov eax,[esp+4]; mov dword [eax+8], 0; ret
RING_RESERVE_VA = 0x00033D10         # D3D push reservation of 8 dwords
RING_COMMIT_VA = 0x00033D30          # D3D push commit + kick
SOFTWARE_METHOD_DISPATCH_VA = 0x0042D900
RING_RESERVED_DWORDS = 8
CALLBACK_METHOD = 0x00081D8C         # SET_ZSTENCIL_CLEAR_VALUE, count 2 (+ SET_COLOR_CLEAR_VALUE)
WAIT_FOR_IDLE = 0x00040110
NOP_HEADER = 0x00040100
LIST_RELEASE_METHOD = 7              # the NOP parameter D3D dispatches to the callback
CLEAR_VALUE_HEADER = 0x00041D8C
RETAIL_CLEAR_VALUE = 0x00E60690

# --- span 1: the two NOP stores at the end of the chain end ----------------------------------
CHAIN_SITE_VA = 0x0003352A
RETAIL_CHAIN = bytes.fromhex(
    "c70000010400"                   # mov dword ptr [eax], 0x40100
    "83c004"                         # add eax, 4
    "c70007000000"                   # mov dword ptr [eax], 7
    "83c004")                        # add eax, 4
PATCHED_CHAIN = bytes.fromhex("eb10") + b"\x90" * 16   # jmp 0x3353c (the write-pointer store)
assert len(RETAIL_CHAIN) == len(PATCHED_CHAIN) == 18
assert CHAIN_SITE_VA + 2 + PATCHED_CHAIN[1] == CHAIN_SITE_VA + len(RETAIL_CHAIN)
RELOAD_CHAIN = bytes.fromhex(
    "0f20d9" "0f22d9"                # mov ecx,cr3; mov cr3,ecx: every page is looked up again (see "Frozen vertices")
    "eb0a") + b"\x90" * 10           # jmp 0x3353c; ECX is loaded again before anybody reads it (0x3355a or 0x3359f)
assert len(RELOAD_CHAIN) == 18 and CHAIN_SITE_VA + 8 + RELOAD_CHAIN[7] == CHAIN_SITE_VA + 18

# --- span 2: the runner, re-encoded in its own 80 bytes --------------------------------------
RUNNER_VA = 0x00034130
RUNNER_SIZE = 0x50
RETAIL_RUNNER = bytes.fromhex(
    "56" "57" "6a01" "8bfa" "8bf1"   # push esi; push edi; push 1; mov edi,edx; mov esi,ecx
    "e8d3fbffff"                     # call 0x33d10 (reserve 8 dwords)
    "81e6feffff03" "83c004" "83ce01" "8970fc"   # ring[0] = JMP list
    "8bc8" "81e1feffff03" "83c901" "890f"       # end slot = JMP ring+4
    "c7008c1d0400" "83c004" "c7009006e600"      # ring[1..2] = clear value back
    "6a01" "83c004" "e8befbffff"     # push 1; add eax,4; call 0x33d30 (commit)
    "8d4704" "5f" "5e" "c3"          # lea eax,[edi+4]; pop edi; pop esi; ret
    "9090909090909090")              # padding up to 0x34180
assert len(RETAIL_RUNNER) == RUNNER_SIZE


# --- span 3: the branch for an overfull frame, re-encoded in its own 29 bytes ----------------
OVERFULL_VA = 0x00033582
NORMAL_EXIT_VA = 0x000335AD          # edx = list start: stores start and end, restores, ret 4
LIST_TAIL_BYTES = 5 * 4              # [0x81d8c][callback][set][0x40110][0], what span 1 leaves
RETAIL_OVERFULL = bytes.fromhex(
    "8b442410" "8b4814"              # mov eax,[esp+0x10] (first piece); mov ecx,[eax+0x14] (its start)
    "8b54241c" "894d00"              # mov edx,[esp+0x1c] (&end); mov [ebp],ecx (start)
    "8b02" "5f" "5e" "894500"        # mov eax,[edx] (never written); pop; pop; mov [ebp],eax
    "5d" "5b" "83c408" "c20400")     # pop; pop; add esp,8; ret 4
PATCHED_OVERFULL = (bytes.fromhex(
    "8b570c" "83ea14"                # mov edx,[edi+0xc] (list end); sub edx,0x14 (the tail)
    "c7460801000000" "eb1c")         # mov dword ptr [esi+8],1 (busy); jmp 0x335ad
    + b"\x90" * 14)
assert len(RETAIL_OVERFULL) == len(PATCHED_OVERFULL) == 29
assert OVERFULL_VA + 15 + PATCHED_OVERFULL[14] == NORMAL_EXIT_VA
assert PATCHED_OVERFULL[5] == LIST_TAIL_BYTES


# --- the room of the "opaque" piece, only on a disc that needs 128 MB ------------------------
ROOM_VA = 0x00073EC0                 # mov edx, size ; mov ecx, u"opaque" ; call 0x278a0
RETAIL_ROOM_BYTES, LARGE_ROOM_BYTES = 0x2A0000, 0x340000
TEST_DISC_ROOM_BYTES = 0x400000      # the test discs of 2026-12-23, never published
RETAIL_ROOM = b"\xba" + struct.pack("<I", RETAIL_ROOM_BYTES)
LARGE_ROOM = b"\xba" + struct.pack("<I", LARGE_ROOM_BYTES)
TEST_DISC_ROOM = b"\xba" + struct.pack("<I", TEST_DISC_ROOM_BYTES)


def _rel32(source_end: int, target: int) -> str:
    return struct.pack("<i", target - source_end).hex()


def runner_code(runner_va: int = RUNNER_VA) -> bytes:
    """The runner with the list-release NOP written into the ring after the return point.

        push esi ; push edi ; push 1 ; mov edi,edx ; mov esi,ecx
        call 0x33d10                       ; eax = ring, 8 dwords reserved
        and esi,0x3fffffe ; inc esi        ; JMP form of the list address (bit 0 was cleared)
        mov [eax],esi                      ; ring[0] = JMP list
        lea ecx,[eax+4] ; and ecx,0x3fffffe ; inc ecx
        mov [edi],ecx                      ; list end slot = JMP ring+4
        mov [eax+4],0x40100 ; mov [eax+8],7          ; ring[1..2] = NOP 7 (the release callback)
        mov [eax+12],0x41d8c ; mov [eax+16],0xe60690 ; ring[3..4] = the retail clear value back
        add eax,20 ; push 1 ; call 0x33d30 ; lea eax,[edi+4] ; pop edi ; pop esi ; ret
    """

    parts = ["56", "57", "6a01", "8bfa", "8bf1"]
    code = bytes.fromhex("".join(parts))
    code += bytes.fromhex("e8" + _rel32(runner_va + len(code) + 5, RING_RESERVE_VA))
    code += bytes.fromhex(
        "81e6feffff03" "46" "8930"
        "8d4804" "81e1feffff03" "41" "890f"
        "c74004" + struct.pack("<I", NOP_HEADER).hex()
        + "c74008" + struct.pack("<I", LIST_RELEASE_METHOD).hex()
        + "c7400c" + struct.pack("<I", CLEAR_VALUE_HEADER).hex()
        + "c74010" + struct.pack("<I", RETAIL_CLEAR_VALUE).hex()
        + "83c014" "6a01")
    code += bytes.fromhex("e8" + _rel32(runner_va + len(code) + 5, RING_COMMIT_VA))
    code += bytes.fromhex("8d4704" "5f" "5e" "c3")
    if len(code) > RUNNER_SIZE:
        raise DisplayListStabilityError(f"runner is {len(code)} bytes, over {RUNNER_SIZE}")
    return code + b"\x90" * (RUNNER_SIZE - len(code))


class DisplayListStabilityError(ValueError):
    """The executable does not carry the retail chain end or the retail runner."""


PATCHED_RUNNER = runner_code()
RUNNER_CODE_BYTES = len(PATCHED_RUNNER.rstrip(b"\x90"))
RING_DWORDS_WRITTEN = 5

# The retail runner's calls really target the reservation and the commit, and the re-encoding
# keeps both targets, the prologue and the epilogue.
assert 0x34138 + 5 + struct.unpack_from("<i", RETAIL_RUNNER, 9)[0] == RING_RESERVE_VA
assert 0x3416D + 5 + struct.unpack_from("<i", RETAIL_RUNNER, 0x3E)[0] == RING_COMMIT_VA
assert PATCHED_RUNNER[:13] == RETAIL_RUNNER[:13]
assert RING_DWORDS_WRITTEN <= RING_RESERVED_DWORDS

UI_LABEL = "xemu display-list stability fix"
HELP_TEXT = ("Stops the pregame-intro crash in xemu (\"Reserved pb command\", the emulator window "
             "closes), which the retail game has too. The game frees each frame's command list with "
             "a GPU interrupt at the end of the list and starts writing the next frame into it at "
             "once; a real Xbox has already read the list's last word by then, but xemu reads it "
             "after the interrupt and can find the next frame there. The patch raises that "
             "interrupt from the D3D ring, one step later, where nothing is rewritten early. The "
             "GPU runs the same commands in the same order, so it changes nothing on a console. "
             "Root-caused with an instrumented xemu; not witnessed on a console. It also keeps the game "
             "running when a scene holds more than the frame's command list can take: the game meant to "
             "skip such a frame, but crashed on it.")
BUILD_CAPTION = UI_LABEL


def sites() -> list[tuple[str, int, bytes, bytes]]:
    return [("chain_end_release_nop", CHAIN_SITE_VA, RETAIL_CHAIN, PATCHED_CHAIN),
            ("list_runner", RUNNER_VA, RETAIL_RUNNER, PATCHED_RUNNER),
            ("overfull_frame", OVERFULL_VA, RETAIL_OVERFULL, PATCHED_OVERFULL)]


def revert_sites() -> list[tuple[str, int, bytes, bytes]]:
    """The exact inverse: patched bytes back to retail, same three spans."""

    return [(label, va, after, before) for label, va, before, after in sites()]


def page_reload_status(payload: bytes) -> str:
    """``absent``: the chain end is not ours, there is nothing to add to."""

    state = rdata.status(payload, [("page_reload", CHAIN_SITE_VA, PATCHED_CHAIN, RELOAD_CHAIN)])
    return state if state in ("retail", "applied") else "absent"


def apply_page_reload(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """The scorebar's cure (see "Frozen vertices"). The caller has made sure that the disc runs with 128 MB only."""

    try:
        return rdata.apply(payload, [("page_reload", CHAIN_SITE_VA, PATCHED_CHAIN, RELOAD_CHAIN)], "page reload")
    except rdata.RdataSiteError as exc:
        raise DisplayListStabilityError(str(exc)) from exc


def _without_reload(payload: bytes) -> bytes:
    if page_reload_status(payload) != "applied":
        return payload
    return rdata.apply(payload, [("page_reload", CHAIN_SITE_VA, RELOAD_CHAIN, PATCHED_CHAIN)], "page reload")[0]


def _first_two_only(payload: bytes) -> bool:
    """A build from before beta 81: the release NOP is moved, the overfull branch is still retail."""

    return (rdata.status(payload, sites()[:2]) == "applied"
            and rdata.status(payload, sites()[2:]) == "retail")


def status(payload: bytes) -> str:
    """``retail`` also stands for an earlier build with only the first two spans: there is work to do."""

    payload = _without_reload(payload)
    return "retail" if _first_two_only(payload) else rdata.status(payload, sites())


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    todo = sites()[2:] if _first_two_only(payload) else sites()
    try:
        if page_reload_status(payload) == "applied":      # the chain end is there and carries the page reload: it stays
            todo = [site for site in todo if site[1] != CHAIN_SITE_VA]
        patched, receipt = rdata.apply(payload, todo, "display-list stability")
    except rdata.RdataSiteError as exc:
        raise DisplayListStabilityError(str(exc)) from exc
    return patched, {**receipt, "label": UI_LABEL, "witnessed_on_console": False,
                     "frame_submit": f"0x{FRAME_SUBMIT_VA:x}", "chain_end": f"0x{CHAIN_END_VA:x}",
                     "runner": f"0x{RUNNER_VA:x}", "release_callback": f"0x{CALLBACK_VA:x}",
                     "ring_dwords": f"{RING_DWORDS_WRITTEN} of {RING_RESERVED_DWORDS} reserved",
                     "methods_changed": "none: same methods, same order; the NOP 7 follows the return JMP",
                     "overfull_frame": "submitted as its closing tail instead of a list with an unset end"}


def revert(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Put the retail chain end and the retail runner back byte for byte."""

    payload = _without_reload(payload)
    todo = revert_sites()[:2] if _first_two_only(payload) else revert_sites()
    if rdata.status(payload, sites()) == "retail":
        return bytes(payload), {"already_applied": True, "edits": [], "changed_bytes": 0}
    try:
        reverted, receipt = rdata.apply(payload, todo, "display-list stability revert")
    except rdata.RdataSiteError as exc:
        raise DisplayListStabilityError(str(exc)) from exc
    if status(reverted) != "retail":
        raise DisplayListStabilityError("display-list stability revert did not restore retail")
    return reverted, {**receipt, "reverted": True}


def room_status(payload: bytes) -> str:
    state = rdata.status(payload, [("opaque_room", ROOM_VA, RETAIL_ROOM, LARGE_ROOM)])
    if state == "foreign" and rdata.status(payload, [("opaque_room", ROOM_VA, TEST_DISC_ROOM, LARGE_ROOM)]) == "retail":
        return "previous"
    return state


def apply_room(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """The larger command list. The caller has made sure that the disc runs with 128 MB only."""

    before = TEST_DISC_ROOM if room_status(payload) == "previous" else RETAIL_ROOM
    try:
        return rdata.apply(payload, [("opaque_room", ROOM_VA, before, LARGE_ROOM)], "command list room")
    except rdata.RdataSiteError as exc:
        raise DisplayListStabilityError(str(exc)) from exc


__all__ = ["BUILD_CAPTION", "CALLBACK_METHOD", "CALLBACK_VA", "CHAIN_END_VA", "CHAIN_SITE_VA",
           "CLEAR_VALUE_HEADER", "DisplayListStabilityError", "FRAME_SUBMIT_VA", "HELP_TEXT", "LARGE_ROOM_BYTES",
           "LIST_RELEASE_METHOD", "LIST_TAIL_BYTES", "LIST_WAIT_VA", "NOP_HEADER", "NORMAL_EXIT_VA", "OVERFULL_VA",
           "PATCHED_CHAIN", "RELOAD_CHAIN", "PATCHED_OVERFULL", "PATCHED_RUNNER", "RETAIL_CHAIN", "RETAIL_CLEAR_VALUE",
           "RETAIL_OVERFULL", "RETAIL_ROOM_BYTES", "RETAIL_RUNNER", "RING_COMMIT_VA", "ROOM_VA",
           "RING_DWORDS_WRITTEN", "RING_RESERVED_DWORDS", "RING_RESERVE_VA", "RUNNER_CODE_BYTES",
           "RUNNER_SIZE", "RUNNER_VA", "SOFTWARE_METHOD_DISPATCH_VA", "TEST_DISC_ROOM_BYTES", "UI_LABEL", "WAIT_FOR_IDLE",
           "apply", "apply_page_reload", "apply_room", "page_reload_status", "revert", "revert_sites", "room_status", "runner_code", "sites", "status"]
