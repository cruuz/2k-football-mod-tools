"""Optional native Franchise Auto Save, USA Xbox. EXPERIMENTAL / UNWITNESSED.

The native serializer and signed transaction own every save byte. A successful
manual save/load chooses the slot; no default name or destination is invented.
Reserve the complete selected REQUESTS union before installing any owner.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from . import nfl2k5_franchise_autosave_code as assembly
from . import nfl2k5_franchise_autosave_code_b81_pre_sf as previous_assembly   # v0.9 .. 9ae8a19c9 (before I19)
from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_franchise_autosave"
CODE_SIZE, DATA_SIZE, RO_SIZE = 1536, 128, 512
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", DATA_SIZE, 16),
            (OWNER, "read_only", RO_SIZE, 16))
HELP_TEXT = (
    "EXPERIMENTAL. Retail: save Franchise manually. "
    "Patch: replace First Person Football in Franchise settings with Auto Save, Off or On. "
    "Save once to choose a slot. With Auto Save on, the franchise is saved to that slot when you are back at the Coach's Desk, "
    "after a game or after simulated weeks. Go back to the Coach's Desk before you switch off. "
    "Manual saves still ask. A disc with an earlier Auto Save needs a build from your retail disc."
)
ROW_VAS = (0x500B24, 0x52BB68)
DESK_VA, DESK_UPDATE_POINTER = 0x522190, 0x521DCC
SAVE_WORD_OFFSET = 0x64
FRANCHISE_MODE, FRANCHISE_TYPE = 2, 9
SYMBOLS = {
    "desk_native": 0x142DD0, "mark_played_native": 0xC4BC0,
    "mark_sim_native": 0x1C1C80, "copy_settings_native": 0xE2E10,
    "camera_size_native": 0xA5460, "league_native": 0xC4B80,
    "mode_nonzero": 0xC758B, "mode_zero": 0xC7576, "load_continue": 0x16E548,
    "dialog_native": 0x14E440, "notice_native": 0x14E520,
    "init_devices_native": 0x16BB20, "select_device_native": 0x16B740,
    "save_native": 0x16E3F0, "close_devices_native": 0x16A640,
    "allocate_native": 0x48700,
}
# Whole instructions, including the two original branch destinations.
HOOKS = (
    ("played", 0xC5DA9, "e912eeffff", 0xE9),
    ("simulated", 0xC7B61, "e81aa10f00", 0xE8),
    ("serialize", 0x16E4B6, "e85549f7ff", 0xE8),
    ("allocate", 0x16E4A9, "e852a2edff", 0xE8),
    ("load_settings", 0x16E7C5, "e8966cf3ff", 0xE8),
    ("load_slot", 0x16E81A, "e86163f5ff", 0xE8),
    ("load_begin", 0x16E540, "83ec14a1b8bdbd00", 0xE9),
    ("mode_change", 0xC7570, "8bc185c07515", 0xE9),
    ("overwrite_dialog", 0x16C03E, "e8fd23feff", 0xE8),
    ("success_dialog", 0x16C50D, "e82e1ffeff", 0xE8),
    ("auto_dialog_1", 0x16C11D, "e81e23feff", 0xE8),
    ("auto_dialog_2", 0x16C36B, "e8d020feff", 0xE8),
    ("auto_dialog_3", 0x16C3D6, "e86520feff", 0xE8),
    ("auto_dialog_4", 0x16C421, "e81a20feff", 0xE8),
)
# b81 stream-franchise (FIX-FIRST): v0.9 and every beta 81 build before I19 installed the runtime in
# nfl2k5_franchise_autosave_code_b81_pre_sf with these hooks (no quiet week-save dialogs). Such an executable reads
# "previous": recognised, not foreign, so the v0.9 update and the owners that validate Auto Save as a companion keep
# working. Its MyCareer runtime links the old completion entry, so apply() does not upgrade it in place: a new Auto
# Save comes with a build from retail (PREVIOUS_REFUSAL). Integration round 3 (project rule): the three notices are
# DATA in the owner's own read-only span (the code only passes their offsets), so upgrade_notices() rewrites that span
# beside the earlier code, which stays byte for byte as it was; the v0.9 update calls it.
PREVIOUS_HOOKS = tuple(h for h in HOOKS if not h[0].startswith("auto_dialog_"))
PREVIOUS_REFUSAL = ("This executable has the earlier Franchise Auto Save (v0.9 .. beta 81 previews). Its MyCareer code "
                    "links that version, so the new Auto Save cannot replace it in place: build from your retail disc.")
ROW_ORIGINALS = (
    (0xE7D5C4, 0x147EB0, 0x147E60, 0x147E80, 0x148960),
    (0xE9CB68, 0x2C6EC0, 0x2C6E80, 0x2C6EA0, 0x2C74D0),
)
# Generated once from the pinned retail executable, not on the user's input.
GUARDS = (
    (0x6e4e0, 336, "3e109f7f4227757237edf45f505e63087b702cdd94ae43d98272d9f04c796208"),
    (0x645d0, 76, "e87079308f01b5c107eea1da1d4eedd1383ee220ece52a4e16bb982f992fb5dd"),
    (0x507ec8, 44, "71af3a6aaefd42d6ed2660c84e53d410d1b4464fe0e34017902fa6a7269b11c7"),
    (0x508e20, 52, "bb333e7b42561a5b6b0f2869dd4df61328a2b645bd6ec2daf5248534a51f2b1c"),
    (0x504c30, 80, "f2ca73c6233f7b6cbb90120c5ce0039b43ef967d1f36ec02de259d004ff7e5d6"),
    (0x16b060, 101, "664119de59c8761ae38dc1f4b18b879acba54f2a0d9a7361171528bf3ec5d41d"),
    (0x16bd70, 272, "c7e12ac610f1308cc6a1eaab2dede36a5d43c4083dfa1329b099cf0bbdfbb1d6"),
    (0x16e984, 84, "ad5da342a9ac4e2666cbce51f63ebb5cf2fba70b5c45b778ac08eb978599fc8a"),
    (0x147ee0, 15, "a14b61c0152df43f5f2cc62a93e2811f6ba596dd44a73167039d993884504273"),
    (0x2c6ef0, 15, "2949095979bed076aba6c2255ce1673df45e13d15b5f2ca64447515706dabd52"),
    (0xc5d60, 79, "c5419e1a079da777588f9197e82673fbfc0fd81bb156cd871cdb77377a56eeba"),
    (0xc7b25, 65, "8d92f168176dfcb1c7df90e07063ad52fc83bf0cd291416521aef53331d1b81d"),
    (0xc7570, 45, "0f7322e60aaed22d188f82058a93dbfdbfe62bb2241165bb4710171a5ac64f73"),
    (0x16e3f0, 336, "fbafb374865bf17a8d3716f468de28eb31c3119bbccd4282e7a8454dd630fd79"),
    (0x16e540, 66, "3fae05e6ebeeeab6f3444b89051944a7cdadeeb3e25e42800f482a936fe747f3"),
    (0x16e7c5, 97, "6cd2212afb80b81fae0441d5598288988f33feac5d4c6c6e90f0bf7466b9a859"),
    (0x16be80, 1748, "712a01aeb624be5421184bc2eef0a10a9a0b2b393e66f3e89c9f4b0f4a7f6cf4"),
    (0x16bb20, 159, "572df8b294019f1dd6f2afa37b4795c053c4e527f759874bbfc98087bd05c68c"),
    (0x16b740, 156, "74655e9c4578c4b3cfdcb10c22d308bbe32b220c9cd7f7fa7ec998a9f76adf5e"),
    (0x16a640, 65, "a4abb5af36509f9889e934ee44649993c664f473af56d2d614efed39902250a0"),
    (0xe2e10, 16, "c59ecca590b4a7dfcbf880dfb50dc824169302ebf969ddd6a2cdeed8ce4a23bd"),
    (0xa5460, 6, "11443e93ea387ed107c62ae3147347e38323113552ce6e1ff1842ce12c7f0316"),
    (0x142dd0, 480, "c1d24be993f511c21ca440c302829a5229416b6ee7d3947c4a5f2725e7bb9fb3"),
    (0x1427a0, 113, "c62c12ab847d198256acc99f4fd19a5ee8930b353c6f72b5c89612f0c7c53075"),
    (0x521dc8, 72, "f4abdf3f0d32e7da044ccd54f0869b4c712e9470f4091056fe479a1023adffa2"),
    (0x500b24, 52, "9e7ff0531fda6217550ff709cf03ac524b8b83e87c07b0be740f8caa4e6cfe9e"),
    (0x52bb68, 52, "5bb96ff84ea5d93b7235478be5feb79f88b05bcb93f80e51d30c90a5b6f83a25"),
    (0x4ed994, 8, "9b2756c8bf5c8853bb5a5c059dca323c92f4d993eebfe7c72fc118953772580b"),
    (0x3b340, 357, "e9f37641128addd1c414f2d2406560305b58477ab882917d5f315c1becd68cb4"),
    # b777-st1: the old 416-byte pin also covered the disc loader worker (0x4D810..0x4D8C0), which the loader
    # wake-up fix re-encodes. The pin now ends at the worker; the worker span is checked in _recognize below
    # (retail or the wake-up fix, the same operations and states either way).
    (0x4d720, 0xf0, "95bab4ac1dcb926523dde8bd5a3beb4caaa74845ddd6d785349d78be1bde9174"),
    (0x4b2a0, 81, "b5d4bbcdfba146e16697d982421dfaaadc743fd0e4e24e2fd855cff34b0a0af4"),
    (0x4d520, 268, "1134911b43c8abf692b1890fcfe05136d6a506526eeb52d9e63a447d769f1162"),
    (0x4c880, 95, "1903039f9287fe5d892a217833205f3dbb72425d4b9b3a2628413c2447f41247"),
)


class FranchiseAutosaveError(ValueError):
    pass


def require(value, message):
    if not value:
        raise FranchiseAutosaveError(message)


#: b81 I26: the notices name MyNFL. A released install (beta 80 / v0.9) still says "Franchise" and reads "previous";
#: apply() rewrites only its read-only text span, so a v0.9 disc updates in place.
UPGRADES_PREVIOUS = True


def read_only_bytes(previous=False):
    result = bytearray(RO_SIZE)
    franchise = "Franchise" if previous else "MyNFL"
    for offset, text, limit in (
        (0, "Auto Save", 32),
        (128, f"Auto Save needs a slot. Save {franchise} manually once.", 128),
        (256, f"Auto Save could not find this {franchise} save. Save manually.", 128),
        (384, f"Auto Save failed. Save {franchise} manually.", 128),
    ):
        encoded = (text + "\0").encode("utf-16le")
        require(len(encoded) <= limit, "Auto Save text exceeds its fixed span")
        result[offset:offset+len(encoded)] = encoded
    return bytes(result)


def code_for(code_va, data_va, ro_va, *, revision=assembly):
    symbols = {"code": code_va, "state": data_va, "strings": ro_va, **SYMBOLS}
    result = bytearray(revision.CODE)
    for offset, kind, symbol, value in revision.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", result, offset)[0]
        if kind == 2:
            target -= code_va + offset
        struct.pack_into("<I", result, offset, target & 0xFFFFFFFF)
    require(len(result) <= CODE_SIZE, "Auto Save exceeds its RX budget")
    return bytes(result).ljust(CODE_SIZE, b"\xcc")


def allocations(payload):
    rows = [a for a in space.layout(payload)["allocations"] if a["owner"] == OWNER]
    require({(a["kind"], a["size"], a["align"]) for a in rows} ==
            {(kind, size, align) for _, kind, size, align in REQUESTS} and len(rows) == 3,
            "reserve Auto Save with the complete owner union on a clean base")
    return {a["kind"]: a for a in rows}


def sites(code_va=0, ro_va=0, *, revision=assembly):
    result = []
    labels = revision.LABELS
    for name, va, pin, opcode in (HOOKS if revision is assembly else PREVIOUS_HOOKS):
        before = bytes.fromhex(pin)
        target = code_va + labels[name]
        after = bytes([opcode]) + struct.pack("<i", target-va-5) + b"\x90"*(len(before)-5)
        result.append((name, va, before, after))
    result.append(("desk_update", DESK_UPDATE_POINTER, struct.pack("<I", SYMBOLS["desk_native"]),
                   struct.pack("<I", code_va + labels["desk"])))
    for n, (row, originals) in enumerate(zip(ROW_VAS, ROW_ORIGINALS)):
        targets = (ro_va, *(code_va + labels[name]
                           for name in ("getter", "toggle", "toggle", "value_text")))
        for offset, before, after in zip((4, 20, 24, 28, 32), originals, targets):
            result.append((f"row_{n}_{offset}", row+offset, struct.pack("<I", before), struct.pack("<I", after)))
    return result


def installed_revision(payload):
    """The runtime module of the Auto Save in this executable's allocation (this one or previous_assembly)."""
    owned = allocations(payload)
    body = XbeImage(payload).read(owned["code"]["va"], CODE_SIZE)
    for revision in (assembly, previous_assembly):
        if body == code_for(owned["code"]["va"], owned["data"]["va"], owned["read_only"]["va"], revision=revision):
            return revision
    return assembly


def installed_sites(payload):
    """Every Auto Save edit of the installed revision, for companions that normalize its hooks (MyCareer)."""
    owned = allocations(payload)
    return sites(owned["code"]["va"], owned["read_only"]["va"], revision=installed_revision(payload))


def _save_companions_without_career(payload):
    """What the Player Progress screen and the larger roster write at the save places MyCareer has in the full build: the exact
    edits of a complete installation, and only in a build without MyCareer (with it these places are MyCareer's)."""
    from . import nfl2k5_my_career_mode as career
    from . import nfl2k5_player_progress_screen as progress
    from . import nfl2k5_roster_arena_growth as growth
    owners = {a["owner"] for a in space.layout(payload)["allocations"]}
    if career.OWNER in owners:
        return []
    edits = []
    if progress.OWNER in owners:
        chained = progress.chained_footer_sites(payload)        # empty unless the whole installation is exactly its own
        native = {progress.SITE_TOTAL_SIZE[0]: 0x2D0780, progress.SITE_SAVE_FRONT_OFFICE[0]: 0x2D0790,
                  progress.SITE_LOAD_END[0]: 0x2D0780, progress.SITE_ADMISSION[0]: None}
        require(all(native[va] == target for va, (_, target) in chained.items()), "foreign Player Progress save chain")
        edits += [("player_progress_save", va, before, chained[va][0]) for va, before in (
            progress.SITE_TOTAL_SIZE, progress.SITE_SAVE_FRONT_OFFICE, progress.SITE_LOAD_END, progress.SITE_ADMISSION)
            if va in chained]
    if growth.OWNER in owners and growth.status(payload) in ("applied", "previous"):
        _, site, flags = growth._owned_state(payload)
        edits += [row for row in growth.sites(site["va"], bool(flags & growth.CAPACITY_FLAG), False,
                                              bool(flags & growth.LEGACY_FLAG), growth._form(flags))
                  if row[0] in ("capacity_admission", "capacity_load_size")]
    return edits


def _recognize(payload):
    from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus change words in our places; read beneath them
    payload = menu_areas.underlying_view(payload)
    layout = space.layout(payload)  # geometry, allocation directory and section seals
    image = XbeImage(payload)
    present = any(a["owner"] == OWNER for a in layout["allocations"])
    owned = allocations(payload) if present else None
    # merge round 3: stream-franchise's code revisions (this one, then previous_assembly = v0.9 .. 9ae8a19c9, before
    # I19) and stream-ui-text's notices (I26: the current text, or the released "Franchise" wording read "previous").
    revision = assembly
    for revision in (assembly, previous_assembly):
        edits = (sites(owned["code"]["va"], owned["read_only"]["va"], revision=revision) if owned
                 else sites(revision=revision))
        states = set()
        for name, va, before, after in edits:
            actual = image.read(va, len(before))
            states.add("retail" if actual == before else "applied" if owned and actual == after else "foreign")
        if owned:
            code = owned["code"]
            data = owned["data"]
            ro = owned["read_only"]
            require(image.read(data["va"], DATA_SIZE) == bytes(DATA_SIZE), "foreign initialized Auto Save RW state")
            body = image.read(code["va"], CODE_SIZE)
            text = image.read(ro["va"], RO_SIZE)
            states.add("retail" if body == b"\xcc"*CODE_SIZE else
                       "applied" if body == code_for(code["va"], data["va"], ro["va"], revision=revision) else "foreign")
            states.add("retail" if text == bytes(RO_SIZE) else "applied" if text == read_only_bytes() else
                       "previous" if text == read_only_bytes(previous=True) else "foreign")
        if states in ({"retail"}, {"applied"}, {"applied", "previous"}) or not owned:
            break
    if revision is previous_assembly:
        # the quiet week-save dialog sites the earlier revision never took stay retail
        for name, va, pin, _opcode in HOOKS:
            if name.startswith("auto_dialog_"):
                require(image.read(va, len(bytes.fromhex(pin))) == bytes.fromhex(pin), "foreign Auto Save dialog site")
    require(states in ({"retail"}, {"applied"}, {"applied", "previous"}), "foreign/mixed Auto Save hooks or owned spans")
    # Franchise Practice relocates this list to make room for its extra row.
    # Accept only its complete recognized installation and exact event list.
    from . import nfl2k5_franchise_practice as practice
    hooks = struct.unpack("<I", image.read(DESK_VA+4, 4))[0]
    if hooks == practice.COACH_DESK_HOOKS_VA:
        require(hashlib.sha256(image.read(hooks, 56)).hexdigest() ==
                "6d43ba61cdcf283e87a2761fd1fa0d9cec3c25c7cc83bb5886b124c142bf65cb",
                "foreign retail Coach's Desk event list")
    else:
        require(hooks == practice.CAVE_HOOKS_VA and practice.status(payload) == "applied"
                and image.read(hooks, practice.HOOKS_SIZE) == practice.cave_hooks(),
                "foreign relocated Coach's Desk event list")
    # MyCareer settles immediately after the native season/stat commit; our
    # following dirty-marker tail only queues a save. Inline persistence also
    # wraps separate calls in these same functions. Validate its complete
    # installation before normalizing any of those exact companion edits.
    from . import nfl2k5_my_career_mode as career
    companion_edits = []
    # Weekly prep wraps a separate pre-simulation call inside our pinned
    # completion context. Recognize its entire installation before projecting
    # that exact companion hook back to retail for this prerequisite hash.
    from . import nfl2k5_weekly_prep as weekly_prep
    if image.read(0xC7B47, 5) != bytes.fromhex("e8d4d6ffff"):
        # b780 mc1: weekly prep revision 2 (modes2 Q29) reads a beta-79 / v0.8 install (revision 1) as "previous"; its
        # hooks are the same in both revisions, so the companion edits below are exact for either.
        require(weekly_prep.status(payload) in ("applied", "previous"), "foreign weekly prep simulation companion")
        companion_edits.extend(weekly_prep.sites(weekly_prep.allocation(payload)["va"]))
    # The game mode word around a simulated game (nfl2k5_sim_stats revision 3) goes through the two places right before
    # our completion hook: ours still runs after it, with the word already back. Read them as retail only while that
    # whole installation is recognised.
    from . import nfl2k5_sim_stats as sim_stats
    if image.read(0xC7B53, 5) != bytes.fromhex("e8683e0400"):
        require(sim_stats.status(payload) == "applied", "foreign simulated-game mode word companion")
        companion_edits.extend((label, va, before, after) for label, va, before, after in sim_stats.WORD_EDITS)
    # b780 j23: the franchise footer host holds four of MyCareer's save sites (chained to MyCareer's handlers or to the
    # retail calls); read them as the bytes they displaced before deciding whether MyCareer is a companion.
    from . import nfl2k5_franchise_footer as footer
    beneath = XbeImage(footer.underlying_view(payload))
    # b82: a build without MyCareer has the larger roster's or the Player Progress screen's own edits at these places.
    alone = _save_companions_without_career(payload)
    companion_edits.extend(alone)
    known = {va: after for _, va, _, after in alone}
    if any(beneath.read(va, len(bytes.fromhex(pin))) not in (bytes.fromhex(pin), known.get(va))
           for _, va, pin, _ in (*career.SAVE_HOOKS, career.MODE_HOOKS[0])):
        # b780 n6: the beta-79 MyCareer ("previous") with its own sites
        require(career._recognize(payload) in ("applied", "previous"),
                "foreign MyCareer completion/save companion")
        companion_edits.extend(career.installed_sites(payload))
    # b82: a build without the footer has the room check before a league is saved over an older one (nfl2k5_save_room).
    from . import nfl2k5_save_room as save_room
    companion_edits.extend(save_room.installed_sites(payload))
    # b778 bd3: beside the Player Progress screen, MyCareer's footer hooks read through MyCareer's own view of that
    # exact composition (my_career_mode.player_progress_view); anything else stays foreign below.
    guarded = XbeImage(career.player_progress_view(payload))
    for va, size, digest in GUARDS:
        raw = bytearray(guarded.read(va, size))
        from . import nfl2k5_module_loader as module_loader
        raw = bytearray(module_loader.canonical_context(payload, va, bytes(raw)))
        if va == 0x6E4E0 and raw[:5] != bytes.fromhex("5155578bf9"):
            from . import nfl2k5_music_playlist as playlist
            require(playlist.installed(payload), "foreign playlist event dispatcher")
            raw[:5] = bytes.fromhex("5155578bf9")
        for _, at, before, after in [*edits, *companion_edits]:
            if va <= at and at + len(before) <= va + size:
                require(bytes(raw[at-va:at-va+len(before)]) in (before, after),
                        "foreign Auto Save completion/save boundary")
                raw[at-va:at-va+len(before)] = before
        require(hashlib.sha256(raw).hexdigest() == digest, f"foreign Auto Save prerequisite at {va:#x}")
    from . import nfl2k5_loader_wakeup as loader_wakeup
    require(loader_wakeup.status(payload) in ("retail", "applied"), "foreign disc loader worker (0x4D810)")
    if "previous" in states or (states == {"applied"} and revision is previous_assembly):
        return "previous"
    return next(iter(states))


def _rewrite_notices(payload):
    """The owner's read-only span with this release's notices, the allocator's seals and the section digests redone;
    every other byte stays. Returns (payload, read-only va)."""
    ro_va = allocations(payload)["read_only"]["va"]
    cleared, _ = space.uninstall_read_only(payload, OWNER)
    result, _ = space.install_read_only(cleared, OWNER, read_only_bytes())
    buffer = bytearray(result)
    for s in _sections(buffer):
        buffer[s.header_offset+36:s.header_offset+56] = section_digest(buffer, s)
    return bytes(buffer), ro_va


def notices_are_previous(payload):
    """True when the installed Auto Save carries the released "Franchise" notices (the allocation is complete)."""
    try:
        owned = allocations(payload)
    except (FranchiseAutosaveError, ValueError, KeyError, IndexError, struct.error):
        return False
    return XbeImage(payload).read(owned["read_only"]["va"], RO_SIZE) == read_only_bytes(previous=True)


def _structurally_previous(payload):
    """True when the Auto Save is exactly the earlier revision as released: the owner's allocations, its code body, zero data
    and every hook as that revision writes them. One pass over the owner's own bytes (about 0.1 s), not the companion check."""
    try:
        owned = allocations(payload)
        image = XbeImage(payload)
        code, data, ro = owned["code"], owned["data"], owned["read_only"]
        return (space.status(payload) == "applied"
                and image.read(code["va"], CODE_SIZE) == code_for(code["va"], data["va"], ro["va"], revision=previous_assembly)
                and image.read(data["va"], DATA_SIZE) == bytes(DATA_SIZE)
                and all(image.read(va, len(after)) == after
                        for _name, va, _before, after in sites(code["va"], ro["va"], revision=previous_assembly)))
    except (FranchiseAutosaveError, ValueError, KeyError, IndexError, struct.error):
        return False


def upgrade_notices(payload, *, released_previous=False):
    """Integration round 3: an Auto Save that reads "previous" (v0.9 .. beta 81 previews) gets this release's notices
    ("MyNFL" for "Franchise") by rewriting only its read-only text span. Its code, data, hooks and the MyCareer runtime
    that links it are untouched, so it still reads "previous" (the new Auto Save with the quiet week-save dialogs comes
    only with a build from retail, PREVIOUS_REFUSAL). Returns (payload, receipt); any other executable (retail, no
    Auto Save, notices already current) comes back unchanged with receipt None. A foreign Auto Save raises."""
    # ``released_previous``: the caller has already proved by hash that this is the released v0.9 executable, whose Auto Save
    # reads "previous" (the v0.9 update, which would otherwise pay the whole companion check, about 100 s, twice); it is
    # then enough that the owner's own bytes are exactly the earlier revision, and anything else takes the full check.
    if released_previous and _structurally_previous(payload):
        state = "previous"
    else:
        state = _recognize(payload)   # complete refusal BEFORE any edit
    if state != "previous" or not notices_are_previous(payload):
        return payload, None
    result, ro_va = _rewrite_notices(payload)
    require(space.status(result) == "applied" and not notices_are_previous(result)
            and installed_revision(result) is installed_revision(payload), "Auto Save notice upgrade postcondition failed")
    return result, dict(owner=OWNER, status="notices_current", code_revision=installed_revision(payload).__name__,
                        upgraded_from="previous", changed_bytes=sum(a != b for a, b in zip(payload, result)),
                        file_growth=0, edits=[dict(label="owned_text", va=hex(ro_va), size=RO_SIZE)])


def status(payload):
    try:
        return _recognize(payload)
    except (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError):
        return "foreign"


def apply(payload):
    state = _recognize(payload)  # complete refusal BEFORE allocation or any edit
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False,
                  code_bytes=len(assembly.CODE), rx_bytes=CODE_SIZE, rw_bytes=DATA_SIZE,
                  ro_bytes=RO_SIZE, saved_word_offset=SAVE_WORD_OFFSET, save_growth=0,
                  native_save=hex(SYMBOLS["save_native"]), in_game_default="Off")
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    if state == "previous":
        # stream-franchise: an earlier code revision (v0.9 .. beta 81 previews) is not replaced in place
        require(installed_revision(payload) is not previous_assembly, PREVIOUS_REFUSAL)
        # b81 I26 (stream-ui-text): the current code with the released notices: rewrite that span in place
        result, ro_va = _rewrite_notices(payload)
        require(status(result) == "applied", "Auto Save text upgrade postcondition failed")
        return result, dict(common, status="applied", upgraded_from="previous",
                            changed_bytes=sum(a != b for a, b in zip(payload, result)), file_growth=0,
                            edits=[dict(label="owned_text", va=hex(ro_va), size=RO_SIZE)])
    if space.status(payload) == "retail":
        allocated, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
    else:
        allocations(payload)
        allocated, allocation_receipt = payload, {}
    owned = allocations(allocated)
    code, data, ro = (owned[k]["va"] for k in ("code", "data", "read_only"))
    result, _ = space.install_code(allocated, OWNER, code_for(code, data, ro))
    result, _ = space.install_read_only(result, OWNER, read_only_bytes())
    image = XbeImage(result)
    buffer = bytearray(result)
    edits = sites(code, ro)
    for _, va, before, after in edits:
        at = image.offset(va, len(before))
        buffer[at:at+len(before)] = after
    for s in _sections(buffer):
        buffer[s.header_offset+36:s.header_offset+56] = section_digest(buffer, s)
    result = bytes(buffer)
    require(status(result) == "applied", "Auto Save postcondition failed")
    return result, dict(common, status="applied", allocation=allocation_receipt,
        changed_bytes=sum(a != b for a, b in zip(payload, result)) + len(result)-len(payload),
        file_growth=len(result)-len(payload), before_sha256=hashlib.sha256(payload).hexdigest(),
        after_sha256=hashlib.sha256(result).hexdigest(),
        edits=[dict(label=name, va=hex(va), size=len(before), before=before.hex(), after=after.hex())
               for name, va, before, after in edits] + [
            dict(label="owned_code", va=hex(code), size=CODE_SIZE),
            dict(label="owned_text", va=hex(ro), size=RO_SIZE)],
        reservations=space.reservations(result))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("status", "apply"):
        p = sub.add_parser(command)
        p.add_argument("source", type=Path)
        if command == "apply":
            p.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    require(args.source.stat().st_size <= 16*1024*1024, "choose default.xbe, at most 16 MiB")
    payload = args.source.read_bytes()
    if args.command == "status":
        print(json.dumps(dict(status=status(payload), owner=OWNER, experimental=True, runtime_witnessed=False)))
    else:
        result, receipt = apply(payload)
        # Explicit output-copy CLI; refuse an existing file, including source.
        with args.output.open("xb") as stream:
            stream.write(result)
        print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
