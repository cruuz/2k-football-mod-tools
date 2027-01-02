"""The new main menu: off = untouched bytes, its switch changes one pointer, and it goes with or without the other new pages."""
import os
from pathlib import Path
import struct
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]
from mod_editor.core import nfl2k5_main_menu_film as film, nfl2k5_menu_look as look  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402
from tools import nfl_txtr as tx  # noqa: E402

XBE = Path(os.getenv("MENU_LOOK_XBE", "/media/user/Storage/2K5-project/beta81-feedback-1222/roster6/work/disc/rosterv6_disc.xbe"))
SHOTS = Path(os.getenv("MENU_FILM_SHOTS", "/media/user/Storage/2K5-project/b81-mainmenu/film/bundle3"))


@pytest.fixture(scope="module")
def disc():
    if not XBE.exists():
        pytest.skip("needs a 128 MB executable (MENU_LOOK_XBE)")
    return XBE.read_bytes()


def test_off_is_untouched(disc):
    assert look.apply(disc, hooks=look.main_menu_hooks)[0] is disc


def test_the_menu_alone(disc):
    out = film.install_page(disc)
    assert look.status(out, look.main_menu_hooks) == "applied" and look.status(out) == "retail"
    base, _state = look._places(out)
    assert struct.unpack("<I", XbeImage(out).read(0x515668, 4))[0] == base + look.LABELS["main_page"]
    assert look.apply(out, enabled=True, hooks=look.main_menu_hooks)[0] == out


def test_both_switches_in_either_order(disc):
    a = look.apply(look.apply(disc, enabled=True)[0], enabled=True, hooks=look.main_menu_hooks)[0]
    b = look.apply(look.apply(disc, enabled=True, hooks=look.main_menu_hooks)[0], enabled=True)[0]
    assert a == b and look.status(a) == look.status(a, look.main_menu_hooks) == "applied"


@pytest.fixture(scope="module")
def shots():
    if not (SHOTS / "5.bin").exists():
        pytest.skip("needs the six shots (MENU_FILM_SHOTS)")
    return film.read_shots(SHOTS)


def test_only_our_textures_are_taken_off(shots):
    raw = film.title_texture(film.title_picture())
    other = raw.replace("menutitle".encode("utf-16-le"), "menuother".encode("utf-16-le"))
    assert film.without_ours(other + raw + film.stills(shots)) == other


def test_stills_are_the_first_pictures(shots):
    raw = film.stills(shots)
    chunks = tx.parse_chunks(raw)
    assert len(chunks) == 2
    for n, outer in enumerate(film.OUTERS):
        picture = tx.decode_chunk(raw, chunks[n // film.EACH])[0][128 + n % film.EACH * film.ROW:][:film.ROW]
        assert picture == shots[outer][160:160 + film.ROW]


def test_every_picture_of_a_shot_moves_on(shots):
    """No picture stands: that was seen on 12/28 as stutter and as a stop before the change. 96 pictures, 30 a second."""
    import re
    import numpy as np
    source = (ROOT / "tools/main_menu/film.c").read_text()
    number = {name: int(value) for name, value in re.findall(r"#define (PICTURES|EACH|TEXTURES|SHOTS) (\d+)", source)}
    assert number == dict(PICTURES=96, EACH=film.EACH, TEXTURES=film.SHEETS, SHOTS=len(film.OUTERS)) and "#define RATE 30.f" in source
    for data in shots.values():
        sheets = np.frombuffer(data, np.uint8).reshape(film.SHEETS, -1)[:, 160:]
        colour = sheets.reshape(number["PICTURES"], -1, 8)[:, :, :4].copy().view("<u2").astype(int)       # the two colours of every block
        green = (colour >> 5 & 63).mean(2)
        change = np.abs(np.diff(green, axis=0)).mean(1)
        assert change.min() > max(.8, .3 * np.median(change)), change.round(1).tolist()


def test_a_wrong_shot_is_refused(shots, tmp_path):
    for i, outer in enumerate(film.OUTERS):
        (tmp_path / f"{i}.bin").write_bytes(shots[outer])
    (tmp_path / "4.bin").write_bytes(shots[film.OUTERS[4]][:-16])
    with pytest.raises(ValueError):
        film.read_shots(tmp_path)


# --- the build option --------------------------------------------------------------------------------
def test_the_folder_must_be_exactly_the_listed_film(shots, tmp_path):
    assert film.folder_problem(SHOTS) == ""
    for i in range(6):
        (tmp_path / f"{i}.bin").symlink_to(SHOTS / f"{i}.bin")
    (tmp_path / "3.bin").unlink()
    assert "no 3.bin" in film.folder_problem(tmp_path)
    (tmp_path / "3.bin").symlink_to(SHOTS / "2.bin")
    assert "3.bin" in film.folder_problem(tmp_path)


def test_off_in_every_preset_and_at_64_mb():
    from mod_editor.core import mod_build as build, nfl2k5_build_settings as settings
    assert build.BuildPlan(source="a", target="b").main_menu_film == ""
    assert {values["main_menu_film"] for values in build.PRESETS.values()} == {""}
    assert "main_menu_film" in settings.FEATURE_KEYS


def test_every_missing_condition_is_one_plain_sentence(monkeypatch):
    from types import SimpleNamespace
    from mod_editor.core import mod_build as build
    monkeypatch.setattr(build.tt, "is_disc_image", lambda _source: True)
    monkeypatch.setattr(build, "_xbe_bytes", lambda _source: b"")
    good = dict(main_menu_film="nowhere", console_memory=128, crib_reclaim=True)
    for change, word in ((dict(console_memory=64), "128 MB"), (dict(crib_reclaim=False), "Crib movie cut"), ({}, "no 0.bin")):
        with pytest.raises(ValueError, match=word) as fault:
            build._main_menu_film_preflight(SimpleNamespace(**{**good, **change}), Path("disc.iso"), lambda *_: None)
        assert "No disc was made" in str(fault.value)


def test_the_crib_cut_knows_the_film(shots):
    from mod_editor.core import nfl2k5_crib_reclaim as crib
    first = shots[film.OUTERS[0]]
    assert crib.is_film_shot(len(first), first[:32]) and not crib.is_film_shot(len(first) - 16, first[:32])
    assert not crib.is_film_shot(len(crib.TOMBSTONE), crib.TOMBSTONE[:32])


def test_the_film_lies_as_near_as_the_ground():
    """The console tests depth: a picture farther away than the page's ground is never seen (31 behind 30, found 12/24)."""
    import re
    ground = float(re.search(r"surface_at\[\] = \{(\d+)", (ROOT / "tools/menu_look/core.c").read_text())[1])
    picture = float(re.search(r"picture_part\(tex,.*,(\d+)\);", (ROOT / "tools/main_menu/film.c").read_text())[1])
    assert picture == ground


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-rs"]))
