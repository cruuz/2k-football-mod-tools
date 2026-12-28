"""b81: the working image is compacted before the intro steps copy it whole; the finished disc stays the same, and any
failure leaves the image as it was."""
from pathlib import Path
import inspect
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "mod_editor")]
from mod_editor.core import build_steps, mod_build
from mod_editor.core import nfl2k5_music_archive as archive
from mod_editor.core import xdvdfs_compact as xc
from test_xdvdfs_compact import image, payloads

FILES = {"default.xbe": b"XBEH" * 1500, "middle": b"middle", "tail": b"tail" * 1200}


def grown(path, times=3):
    """A build image whose ``middle`` was written again and again at the end, as the archive writers do."""
    image(path, FILES)
    for turn in range(times):
        data = bytes([65 + turn]) * (9000 + 2048 * turn)
        with path.open("r+b", buffering=0) as stream:
            archive.write_named(stream.fileno(), lambda n, at: xc.read_at(stream, at, n), 0, "middle",
                                lambda n, at: data[at:at + n], len(data))
    return path


@pytest.fixture(autouse=True)
def small_threshold(monkeypatch):
    monkeypatch.setattr(mod_build, "COMPACT_FIRST_DEAD", 4096)


def run(target, messages=None):
    receipt = {"steps": [], "result": {}}
    row = mod_build._compact_before_copy(target, receipt, lambda label, done, total: (messages or []).append(label))
    assert receipt["steps"] == [row]
    return row


def test_the_working_image_shrinks_and_keeps_every_file(tmp_path):
    target = grown(tmp_path / "work.iso")
    before, size = payloads(target), target.stat().st_size
    row = run(target)
    assert row["state"] == "applied" and row["input_bytes"] == size
    assert target.stat().st_size == row["output_bytes"] < size and row["bytes_saved"] == size - row["output_bytes"]
    assert payloads(target) == before
    assert [p.name for p in tmp_path.iterdir()] == ["work.iso"], "nothing is left beside the image"


def test_the_finished_disc_is_the_same_byte_for_byte(tmp_path):
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    plain, first = grown(tmp_path / "a" / "work.iso"), grown(tmp_path / "b" / "work.iso")
    assert run(first)["state"] == "applied"
    for path in (plain, first):   # a later step writes one more file, then the last compaction runs
        with path.open("r+b", buffering=0) as stream:
            archive.write_named(stream.fileno(), lambda n, at: xc.read_at(stream, at, n), 0, "tail",
                                lambda n, at: (b"intro" * 4000)[at:at + n], 20000)
        xc.finish_private(path)
    assert payloads(plain) == payloads(first)
    # The synthetic files have no retail order, so only the content is compared here; a 2K5 disc always takes it.
    assert set(xc.NFL_ORDER) and "nfl2k5-retail" in inspect.getsource(xc.file_order)


@pytest.mark.parametrize("error", [OSError(28, "No space left on device"), ValueError("compacted file SHA-256 differs")])
def test_a_failure_leaves_the_image_and_the_build_goes_on(tmp_path, monkeypatch, error):
    target = grown(tmp_path / "work.iso")
    before = target.read_bytes()

    def broken(source, output, **_kwargs):
        Path(output).write_bytes(b"half a disc")
        raise error
    monkeypatch.setattr(xc, "compact_copy", broken)
    row = run(target)
    assert row["state"] == "left out" and str(error) in row["reason"]
    assert target.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["work.iso"]


def test_a_copy_that_reads_back_wrong_is_never_put_in_place(tmp_path, monkeypatch):
    target = grown(tmp_path / "work.iso")
    before, real = target.read_bytes(), xc._hash_files
    monkeypatch.setattr(xc, "_hash_files", lambda *a, **k: dict(real(*a, **k), middle="0" * 64))
    assert run(target)["state"] == "left out"
    assert target.read_bytes() == before


def test_an_image_without_much_dead_space_is_left_alone(tmp_path, monkeypatch):
    target = grown(tmp_path / "work.iso")
    monkeypatch.setattr(mod_build, "COMPACT_FIRST_DEAD", 1024 ** 3)
    before = target.read_bytes()
    assert run(target)["state"] == "not needed"
    assert target.read_bytes() == before


def test_it_runs_right_before_the_intro_steps_and_has_a_name():
    source = inspect.getsource(mod_build._build)
    at = source.index("_compact_before_copy(target, receipt, progress)")
    assert source.index("_apply_player_faces_b81(plan, target, receipt, progress)") < at
    assert at < source.index('_step("trim_intro_videos")') < source.index('_step("custom_intro")')
    assert "compact_before_copy" in build_steps.STEP_LABELS


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
