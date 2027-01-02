"""Accelerated clock, revision 2 (hotfix 81.2): a wind-down you can see, with a switch in the game.

After a huddled play call the play clock and the running game clock count down fast, every second shown, to the chosen
minimum; then both go on at normal speed. Every rule is asked again on every frame, so a snap, a timeout or a pause ends the
wind-down where it stands. It never runs: in no huddle or while the game itself says the team must hurry; in the last two
minutes of a half (nor within 15 s of them or of a quarter's end) or in overtime; for a team with the ball that trails in the
last five minutes; while a call screen is open; with the game clock stopped; on kicks, a knee or a spike.

The game's own Game Options page gets a row "Accelerated Clock" (Off, 10, 15, 20, 25 seconds). It is the saved settings word
0xE60038 (+0xB8 of a Settings save and of a franchise save), which the original sets to 1, saves and never reads: 1 therefore
means On with this build's minimum, so older saves keep the clock on. Off also turns off nfl2k5_decided_clock.

Build-time choice: in the build or not (then there is no row either), and the minimum a fresh profile starts with. Code,
state word and option words use the same owned allocations as revision 1, whose installs read "previous" and upgrade in place.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib

from . import nfl2k5_accelerated_clock_code as assembly
from . import nfl2k5_accelerated_clock_code_b811 as assembly_b811
from . import nfl2k5_rdata_sites as rdata
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_accelerated_clock"
CODE_SIZE, DATA_SIZE, OPTIONS_SIZE = 1024, 4, 8
MINIMUM_SECONDS = (25, 20, 15, 10)
OLD_MINIMUM_SECONDS = (5,)        # older projects and discs may hold it; it plays as 10, which still leaves time for a normal snap
DEFAULT_ENABLED, DEFAULT_MINIMUM = False, 20
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", DATA_SIZE, 4),
            (OWNER, "read_only", OPTIONS_SIZE, 4))
BUILD_CAPTION = "Accelerated clock (Madden style)"
SETTING_VA = 0xE60038              # the saved settings word behind the row: 0 Off, 10 to 25 seconds, 1 = On with the build's minimum
HELP_TEXT = (
    "Retail: the play clock runs down at normal speed before every snap. Patch: after your play call the play clock and a running "
    "game clock count down quickly to the minimum you choose (never below 15 seconds when the computer takes the snap, which needs "
    "that time), never in no huddle, in the last two minutes of a half, in overtime, "
    "or for a team that trails late, and you can change it or turn it off in the game under Options > Game Options.")
UPGRADES_PREVIOUS = True      # status() reads "previous" for a beta 65 to 81.1 install; apply() upgrades it in place
HOOKS = {
    "tick": (0x158F87, bytes.fromhex("e8b4edffff")),          # the per-frame clock check, call 0x157D40
    "more_rows": (0x27C536, bytes.fromhex("83c634418bc1")),   # the next row of an options page
}
HOOKS_B811 = {
    "complete": (0xB86E0, bytes.fromhex("e8eb95feff")),
    "stop_clock": (0xB6EB0, bytes.fromhex("8b0d9402e600")),
    "period_reset": (0xB6DC0, bytes.fromhex("a1b002e600")),
    "no_huddle": (0xA24B0, bytes.fromhex("538b1d8402e600")),
}
# Complete native routines this owner hooks, calls or relies on, hashed with its own two hooks put back.
GUARDS = (
    (0x158F87, 15, "b4d93eb90b5db17b4407b7fea7bde9eccda588a016d0760f1b3f3b2a4ddc2532"),
    (0x27C4B0, 166, "57463dd6e33e55675410f3ba9db93a77762e6f237284ed0304e6cfcb0963466a"),
    (0x205F40, 13, "d54bba762b7c388fc96c30a8e018f448d84dc37dceb3a521af61cf475d9fe425"),
    (0x205F50, 40, "179b4e2b4ca7e06fa347e00405f9caa421da67099e275334030dc29be699928c"),
    (0x205F80, 85, "f13f49dd43be5f9600a610544ea03a4a8871df044aed2e2e23754c05804e6365"),
    (0x1AB6B0, 229, "a8699d2fd196251eb5742b4ff1cb5edaa8d967c9f6b7fd4fc3a7a1dedf536765"),
    (0x2077C0, 145, "7f057578e4e74a54884cee3738f0194ba5ab28e6f199bbe3a4aa57e4c2585030"),
    (0x771A0, 67, "17b97effc87f387627d31ab33af389de09735c0ef81b8751afaa270c334cc8ed"),
    (0xAF490, 84, "23796fb1055859f25dd6321b856a1d3d6a5eef161b3db88b549d7df145cd92cb"),
)


def _settings(enabled, minimum_seconds):
    space._require(type(enabled) is bool, "Accelerated clock must be Off or On")
    space._require(type(minimum_seconds) is int and minimum_seconds in MINIMUM_SECONDS + OLD_MINIMUM_SECONDS,
                   "Minimum play clock must be 25, 20, 15 or 10 seconds")
    return dict(enabled=enabled, minimum_seconds=minimum_seconds)


def offered_minimum(seconds):
    """The choice a Studio list shows for a stored minimum (an old project's 5 is the 10 it plays as)."""
    return max(int(seconds), min(MINIMUM_SECONDS))


def encode_options(*, enabled=DEFAULT_ENABLED, minimum_seconds=DEFAULT_MINIMUM):
    _settings(enabled, minimum_seconds)
    return struct.pack("<II", enabled, minimum_seconds)


def code_for(code_va, data_va, options_va, source=assembly):
    symbols = dict(code=code_va, options=options_va, state=data_va,
                   native_check=0x157D40, margin_fn=0x205F40, must_hurry=0x2077C0, text_widths=0x771A0,
                   passer=0x1AB6B0,      # the first man at position 0 on the field, as the computer's own snap asks for him
                   off_text=0xE63230, rows_tail=0x27C53C,
                   latch=data_va, native_restart=0xA1CD0, stop_tail=0xB6EB6,      # revision 1
                   period_tail=0xB6DC5, no_huddle_tail=0xA24B7)
    content = bytearray(source.CODE)
    for offset, kind, symbol, value in source.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", content, offset)[0]
        if kind == 2:
            target -= code_va + offset
        struct.pack_into("<I", content, offset, target & 0xFFFFFFFF)
    space._require(len(content) <= CODE_SIZE, "Accelerated clock code exceeds its reservation")
    return bytes(content).ljust(CODE_SIZE, b"\xcc")


def _hook_sites(hooks, source, code_va):
    return [(name, va, before, (b"\xe8" if before[0] == 0xE8 else b"\xe9")      # a call stays a call
             + struct.pack("<i", code_va + source.LABELS[name] - va - 5) + b"\x90" * (len(before)-5))
            for name, (va, before) in hooks.items()]


def sites(code_va):
    return _hook_sites(HOOKS, assembly, code_va)


def sites_b811(code_va):
    return _hook_sites(HOOKS_B811, assembly_b811, code_va)


def allocations(payload):
    rows = [a for a in space.layout(payload)["allocations"] if a["owner"] == OWNER]
    found = {a["kind"]: a for a in rows}
    space._require(len(rows) == 3 and set(found) == {"code", "data", "read_only"},
                   "Reserve the complete accelerated-clock owner union on a clean base")
    for _, kind, size, align in REQUESTS:
        space._require((found[kind]["size"], found[kind]["align"]) == (size, align),
                       "Foreign accelerated-clock allocation geometry")
    return found


def _inspect(payload):
    """-> (settings or None, "current" | "previous" | None)."""
    space._require(isinstance(payload, bytes) and len(payload) <= space.SCALE_FILE_SIZE,
                   "Expected bounded default.xbe bytes")
    try:
        layout = space.layout(payload)  # verifies allocator seals and section digests
    except zlib.error as exc:
        raise ValueError("Foreign accelerated-clock allocator directory") from exc
    image = XbeImage(payload)
    settings, revision, code_va = None, None, 0
    if any(a["owner"] == OWNER for a in layout["allocations"]):
        places = allocations(payload)
        code_va = places["code"]["va"]
        where = (code_va, places["data"]["va"], places["read_only"]["va"])
        content = image.read(code_va, CODE_SIZE)
        options = image.read(places["read_only"]["va"], OPTIONS_SIZE)
        space._require(image.read(places["data"]["va"], DATA_SIZE) == bytes(DATA_SIZE),
                       "Offline accelerated-clock state must be zero")
        if content == b"\xcc" * CODE_SIZE:
            space._require(options == bytes(OPTIONS_SIZE), "Mixed accelerated-clock options/code")
        else:
            enabled, minimum = struct.unpack("<II", options)
            space._require(enabled in (0, 1), "Foreign accelerated-clock enable word")
            settings = _settings(bool(enabled), minimum)
            revision = ("current" if content == code_for(*where) else
                        "previous" if content == code_for(*where, assembly_b811) else None)
            space._require(revision is not None, "Foreign accelerated-clock code, relocation or padding")
    # Exactly this revision's hooks are in; the other revision's places are the original's.
    for rows, rev in ((sites(code_va), "current"), (sites_b811(code_va), "previous")):
        for name, va, before, after in rows:
            if rev == "previous" and revision != "previous" and name == "no_huddle":
                continue    # free again since revision 2: not this owner's place any more
            space._require(image.read(va, len(before)) == (after if revision == rev else before),
                           f"Mixed/foreign accelerated-clock {name} hook")
    for va, size, digest in GUARDS:
        blob = bytearray(image.read(va, size))
        for _, hook, before, _ in sites(code_va):
            if va <= hook and hook + len(before) <= va + size:
                blob[hook-va:hook-va+len(before)] = before
        space._require(hashlib.sha256(blob).hexdigest() == digest,
                       f"Foreign accelerated-clock prerequisite at {va:#x}")
    return settings, revision


def status(payload):
    """'retail', 'applied', 'previous' (revision 1, up to beta 81.1; apply() upgrades it) or 'foreign'."""
    try:
        return {"current": "applied", "previous": "previous", None: "retail"}[_inspect(payload)[1]]
    except (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError):
        return "foreign"


def verify(payload, *, enabled=None, minimum_seconds=None):
    """Reparse all written bytes, native pins, options, padding and allocator seals.

    Optional expected settings turn this into a build postcondition. A pristine
    image reports retail/Off; asking it to verify an installed setting refuses.
    """
    settings, revision = _inspect(payload)
    if enabled is not None or minimum_seconds is not None:
        space._require(settings is not None, "Accelerated clock is not installed")
        expected = _settings(settings["enabled"] if enabled is None else enabled,
                             settings["minimum_seconds"] if minimum_seconds is None else minimum_seconds)
        space._require(expected == settings, "Accelerated-clock options differ from requested build")
    return dict(status={"current": "applied", "previous": "previous", None: "retail"}[revision],
                **(settings or _settings(DEFAULT_ENABLED, DEFAULT_MINIMUM)),
                option_source="build_time_and_game_options", runtime_witnessed=True)


def describe(payload):
    settings = verify(payload)
    choice = (f"On, {offered_minimum(settings['minimum_seconds'])} s minimum, until you change it under Game Options"
              if settings["enabled"] else "Off (native clocks)")
    return f"Accelerated clock: {choice}."


def reservations(payload):
    code_va = allocations(payload)["code"]["va"]
    return [r for r in space.reservations(payload) if r["owner"] == OWNER] + [
        dict(owner=OWNER, start=hex(va), end=hex(va+len(before)), size=len(before),
             basis=f"pinned live accelerated-clock {name} hook; not a cave")
        for name, va, before, _ in (sites_b811 if _inspect(payload)[1] == "previous" else sites)(code_va)]


def apply(payload, *, enabled=None, minimum_seconds=None):
    """Install Off/20 by default; omitted settings preserve a verified installation.

    The Studio skips this writer when Off for byte-identical native output. An explicit disabled installation keeps both
    clocks the original's and shows no row. Changing an installed choice requires a rebuild from the clean base.
    """
    previous, revision = _inspect(payload)
    settings = _settings(
        (previous["enabled"] if previous else DEFAULT_ENABLED) if enabled is None else enabled,
        (previous["minimum_seconds"] if previous else DEFAULT_MINIMUM) if minimum_seconds is None else minimum_seconds)
    if previous is not None:
        space._require(settings["enabled"] == previous["enabled"] and offered_minimum(settings["minimum_seconds"])
                       == offered_minimum(previous["minimum_seconds"]), "Different accelerated-clock options; rebuild from base")
        settings = previous
        if revision == "current":
            return payload, {**verify(payload), "status": "already_applied", "owner": OWNER,
                             "changed_bytes": 0, "edits": []}
    allocated, receipt = (space.apply(payload, REQUESTS, scaleout=True)
                          if space.status(payload) == "retail" else (payload, {}))
    places = allocations(allocated)
    code, data, options = (places[k] for k in ("code", "data", "read_only"))
    where = (code["va"], data["va"], options["va"])
    hooks = sites(code["va"])
    if revision == "previous":      # in place: the code, the old four hooks back to the original, then the new ones
        installed, _ = space.install_code(allocated, OWNER, code_for(*where), previous=code_for(*where, assembly_b811))
        hooks = [(name, va, after, before) for name, va, before, after in sites_b811(code["va"])] + hooks
    else:
        installed, _ = space.install_code(allocated, OWNER, code_for(*where))
        installed, _ = space.install_read_only(installed, OWNER, encode_options(**settings))
    result, patch = rdata.apply(installed, hooks, OWNER)
    verified = verify(result, **settings)
    edits = [dict(label=name, va=hex(va), size=len(before), before=before.hex(), after=after.hex())
             for name, va, before, after in hooks]
    edits += [dict(label="owned_accelerated_clock_" + k, va=hex(places[k]["va"]), size=places[k]["size"])
              for k in ("code", "read_only")]
    return result, dict(**verified, owner=OWNER, allocation=receipt, edits=edits,
                        sections_repinned=patch["sections_repinned"], reservations=reservations(result),
                        changed_bytes=sum(a != b for a, b in zip(payload, result)) + len(result)-len(payload),
                        file_growth=len(result)-len(payload), before_sha256=hashlib.sha256(payload).hexdigest(),
                        after_sha256=hashlib.sha256(result).hexdigest())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "apply"))
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--output", type=Path, help="new file only")
    parser.add_argument("--enabled", choices=("off", "on"))
    parser.add_argument("--minimum-seconds", type=int, choices=MINIMUM_SECONDS)
    args = parser.parse_args(argv)
    if (args.action == "apply") != (args.output is not None):
        parser.error("apply requires --output; status accepts no output")
    if args.action == "status" and (args.enabled is not None or args.minimum_seconds is not None):
        parser.error("status accepts only the XBE")
    try:
        with args.xbe.open("rb") as stream:
            payload = stream.read(space.SCALE_FILE_SIZE + 1)
        if args.action == "status":
            receipt = verify(payload)
        else:
            result, receipt = apply(payload, enabled=None if args.enabled is None else args.enabled == "on",
                                    minimum_seconds=args.minimum_seconds)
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
        print(f"Accelerated clock refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
