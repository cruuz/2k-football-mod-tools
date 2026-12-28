"""A test program of an older build, brought to this tree's state: the wide menus' camera and the injured reserve's rules and
pages. For tests and drawings only. The build never does this: a disc of another version is refused there, and stays so.
"""
import struct

from mod_editor.core import nfl2k5_injured_reserve as rules, nfl2k5_injured_reserve_screen as screen
from mod_editor.core import nfl2k5_widescreen_menus as wide, nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage


def _put(payload, rows):
    image, out = XbeImage(payload), bytearray(payload)
    for va, new in rows:
        at = image.offset(va, len(new))
        out[at:at + len(new)] = new
    rules._repin(out)
    return bytes(out)


def _camera(payload):
    place = wide._allocation(payload)
    if not place or wide.status(payload) != "foreign":
        return payload
    va, hook = place["va"], wide._widescreen().HOOK_VA
    old = XbeImage(payload).read(va, wide.CODE_SIZE)
    cave = struct.unpack_from("<I", old)[0]
    new, entry = wide.code_for(va, cave)
    payload, _ = space.install_code(payload, wide.OWNER, new, previous=old)
    return _put(payload, [(hook, b"\xe8" + struct.pack("<i", entry - hook - 5)), (wide.TRANSITION_HOOK_VA, wide._transition_call(va, cave))])


def _reserve(payload):
    found = rules.allocations(payload)
    if not found:
        return payload
    image, code, store = XbeImage(payload), found["code"]["va"], found["data"]["va"]
    new = rules.code_for(code, store, load_entry=rules.ownership.load_entry(payload), career=rules._career(payload))
    payload, _ = space.install_code(payload, rules.OWNER, new, previous=image.read(code, rules.CODE_SIZE))
    payload = _put(payload, [(va, after) for _name, va, _before, after in rules.sites(code)])
    found = screen.allocations(payload)
    if not found:
        return payload
    body, squad, rows = screen.content(found["data"]["va"], store, screen._item_rows(image))
    for owner, part, new in ((screen.OWNER, "code", body), (screen.SQUAD_OWNER, "squad", squad)):
        payload, _ = space.install_code(payload, owner, new, previous=image.read(found[part]["va"], found[part]["size"]))
    return _put(payload, [(va, after) for _name, va, _before, after in screen._sites(found["code"]["va"], rows)])


def current(payload):
    return _reserve(_camera(payload))
