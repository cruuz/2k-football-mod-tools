"""The menus' look: off = untouched bytes, on = exactly the program the sources give, at the place it got."""
import os
from pathlib import Path
import struct
import sys

import pytest

from tests.mod_editor._elf32 import ELF32_REASON, HAVE_ELF32

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools/menu_look")]
from mod_editor.core import nfl2k5_menu_look as look, nfl2k5_xbe_space as space  # noqa: E402

XBE = Path(os.getenv("MENU_LOOK_XBE", "/media/user/Storage/2K5-project/beta81-feedback-1222/roster6/work/disc/rosterv6_disc.xbe"))


@pytest.fixture(scope="module")
def disc():
    if not XBE.exists():
        pytest.skip("needs a 128 MB executable (MENU_LOOK_XBE)")
    return XBE.read_bytes()


@pytest.fixture(scope="module")
def built(disc):
    return look.apply(disc, enabled=True)


def test_off_is_untouched(disc):
    assert look.status(disc) == "retail"
    out, receipt = look.apply(disc)
    assert out is disc and receipt["state"] == "off"


def test_on_reads_back_and_is_stable(built):
    out, receipt = built
    assert look.status(out) == "applied" and receipt["changed"]
    assert look.apply(out, enabled=True) == (out, {"state": "applied", "changed": False})


def test_only_our_places_change(disc, built):
    """Every retail byte outside our hooks stays; everything else of ours lies in our own allocation."""
    from mod_editor.core.nfl2k5_cave_oracle import XbeImage
    old, new = XbeImage(disc), XbeImage(built[0])
    ours = {va + i for _n, va, before, _a in look.hooks(0) for i in range(len(before))}
    for s in old.sections:
        if s.start >= space.CODE_VA:
            continue
        a, b = (bytearray(im.read(s.start, s.raw_size)) for im in (old, new))
        for va in ours:
            if s.start <= va < s.start + s.raw_size:
                a[va - s.start] = b[va - s.start] = 0
        assert a == b, hex(s.start)


def test_same_program_as_the_compiler_gives_for_this_place(built):
    import importlib.util
    spec = importlib.util.spec_from_file_location("menu_look_make", ROOT / "tools/menu_look/make.py")     # by its path: every area has a make.py
    sys.modules.pop("build", None)
    sys.path.insert(0, str(ROOT / "tools/menu_look"))
    make = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(make)
    build = make.build
    if not HAVE_ELF32:
        pytest.skip(ELF32_REASON)
    base, state = look._places(built[0])
    code, _labels = build.code(base, state, make.SOURCES, look._ratings(built[0]), entries=make.LABELS)
    assert look.program(base, state, look._ratings(built[0])).rstrip(b"\xcc") == code.rstrip(b"\xcc")


def test_a_changed_byte_is_noticed(built):
    base, _state = look._places(built[0])
    row = next(r for r in space.layout(built[0])["allocations"] if r["owner"] == look.OWNER and r["kind"] == "code")
    bad = bytearray(built[0])
    bad[row["raw"] + 100] ^= 1
    assert look.status(bytes(bad)) == "foreign"


def test_the_program_fits():
    assert look.PROGRAM_SIZE <= look.CODE_SIZE and look.STATE_USED <= look.STATE_SIZE
    assert len(look.program(0x4000000, 0x5000000, (1, 2, 3))) == look.CODE_SIZE
    assert struct.unpack_from("<3I", look.program(0, 0, (1, 2, 3)), look.LABELS["rating_calls"]) == (1, 2, 3)


def _sentence(program, label):
    """What the box beside a list says about the row `label`: the table holds pairs of places, the row's name and its sentence."""
    name = program.index(b"\0" + label + b"\0") + 1
    pairs = [at for at in range(0, len(program) - 7, 4) if struct.unpack_from("<I", program, at)[0] == name]
    assert len(pairs) == 1, label
    at = struct.unpack_from("<I", program, pairs[0] + 4)[0]
    return program[at:program.index(b"\0", at)].decode()


def test_the_first_row_of_scrimmage_settings_has_its_sentence():
    """Practice Type was the lit row of the page, and the box beside it had only the shield. The two sentences that made room for
    it still say the same."""
    program = look.program(0, 0, (1, 2, 3))
    assert _sentence(program, b"PRACTICE TYPE") == "What you work on in practice."
    assert _sentence(program, b"SCRIMMAGE LINE") == "Where the ball lies when you start."
    assert _sentence(program, b"AUTO SAVE") == "On: MyNFL saves itself after your first save."
    assert _sentence(program, b"PLAY CALLING") == "How you pick a play: package, formation or the coach's pick."


def test_other_owners_see_the_games_bytes_at_our_places(disc, built):
    """Six other owners have checksums over our places: they must read as before, and a foreign byte must stay foreign."""
    from mod_editor.core import nfl2k5_audible_legend, nfl2k5_history_screen, nfl2k5_honors, nfl2k5_player_progress_screen
    from mod_editor.core.nfl2k5_cave_oracle import XbeImage
    built = built[0]
    old, new = XbeImage(disc), XbeImage(built)
    for va, size in ((0xF1C70, 0x10), (0xF3E90, 0xED), (0xF40F0, 0x139), (0xF40F0, 0x198)):
        raw = new.read(va, size)
        assert raw != old.read(va, size) and look.canonical_context(built, va, raw) == old.read(va, size)
        assert look.canonical_context(disc, va, raw) == raw                       # without our program the same bytes are nobody's
        spoiled = bytearray(raw)
        spoiled[next(i for i in range(size) if raw[i] != old.read(va, size)[i]) + 1] ^= 1
        assert look.canonical_context(built, va, bytes(spoiled)) != old.read(va, size)
    for owner in (nfl2k5_audible_legend, nfl2k5_player_progress_screen):
        assert owner.status(built) == owner.status(disc)
    # the other status() calls take minutes: here only the stretches that hold our places
    history = nfl2k5_history_screen
    for name, va, size in history.GUARDS:
        assert (history._guard_digest(new, va, size, history._retail_sites(), look.applied_sites(built))
                == history._guard_digest(old, va, size, history._retail_sites())), name
    honors = {name: nfl2k5_honors._guard_digest(new, va, size, look.applied_sites(built)) for name, va, size, _d in nfl2k5_honors.GUARDS}
    assert honors == {name: nfl2k5_honors._guard_digest(old, va, size, ()) for name, va, size, _d in nfl2k5_honors.GUARDS}


@pytest.fixture(scope="module")
def with_history():
    from mod_editor.core import nfl2k5_history_screen as history
    from tests.mod_editor import test_b780_n8_history_compose as compose
    try:
        disc = space.apply(compose.retail_xbe(), history.REQUESTS, scaleout=True)[0]
    except Exception as exc:                       # the retail program is not on this machine
        pytest.skip(str(exc))
    disc, _ = history.install(disc, seed=history.load_seed())
    return disc, look.apply(disc, enabled=True)[0]


def test_team_history_and_box_score_get_our_picture_and_nothing_else_of_them_changes(with_history):
    from mod_editor.core import nfl2k5_history_screen as history
    disc, out = with_history
    assert (look.status(disc), look.status(out), history.status(out)) == ("retail", "applied", "applied")
    assert look.apply(disc)[0] is disc
    assert look.apply(out, enabled=True)[0] == out
    (calls, block, words), (same, now, _words) = look._history(disc), look._history(out)
    assert calls == same and all(calls) and len(words) == 6
    base = look._places(out)[0]
    changed = {at + i for at, _before, _ours in words for i in range(4)}
    assert all(a == b for i, (a, b) in enumerate(zip(block, now)) if i not in changed)
    assert {struct.unpack_from("<I", now, at)[0] - base for at, _before, _ours in words} == {look.LABELS["history_step"], look.LABELS["nothing"]}
    program = look.program(*look._places(out), look._ratings(out), calls)
    assert struct.unpack_from("<4I", program, look.LABELS["history_calls"]) == calls


def test_a_foreign_word_in_team_history_is_noticed(with_history):
    from mod_editor.core import nfl2k5_history_screen as history
    _disc, out = with_history
    _calls, block, words = look._history(out)
    bad = bytearray(block)
    bad[words[0][0]] ^= 4
    broken, _ = space.install_read_only(out, history.OWNER, bytes(bad), previous=block)
    assert look.status(broken) == "foreign"


def test_without_team_history_its_addresses_are_zero():
    assert struct.unpack_from("<4I", look.program(0x4000000, 0x5000000, (1, 2, 3)), look.LABELS["history_calls"]) == (0, 0, 0, 0)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-rs"]))
