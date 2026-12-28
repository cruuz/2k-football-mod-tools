"""The goal post pads of the Commanders' stadium (b82): no REDSKINS and no old mark on the default disc."""
from __future__ import annotations

import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for place in (str(ROOT), str(ROOT / "tools")):
    if place not in sys.path:
        sys.path.insert(0, place)

import numpy as np  # noqa: E402
import nfl_txtr as tx  # noqa: E402

from mod_editor.core import mod_build  # noqa: E402
from mod_editor.core import nfl2k5_historic_styles as hs  # noqa: E402
from mod_editor.core import nfl2k5_washington_alt_logos as wa  # noqa: E402

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/media/user/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso"))
FILES = ("s29dd.iff", "s29nr.iff", "s29as.iff")                  # dry, rain and snow


def pads(bundle):
    out = {}
    for chunk in tx.parse_chunks(bundle, allow_trailing=True):
        if chunk.kind == "TXTR":
            decoded, _ = tx.decode_chunk(bundle, chunk)
            info = tx.parse_texture(decoded, chunk)
            if info.name.startswith("pad_"):
                picture = np.frombuffer(bytes(tx.texture_to_rgba(decoded, chunk, info)), np.uint8).reshape(info.height, info.width, 4)
                out[info.name] = (chunk.offset, chunk.offset + 32 + chunk.stored_size, picture)
    return out


class Archive:
    files: dict = {}

    def __init__(self, _path, writable=False):
        self.entries = [SimpleNamespace(name_id=key, virtual_offset=n << 24, size=len(body)) for n, (key, body) in enumerate(self.files.items())]

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        pass

    def read(self, at, size):
        return bytes(list(self.files.values())[at >> 24][(at & 0xFFFFFF):(at & 0xFFFFFF) + size])

    def write(self, at, data):
        body = list(self.files.values())[at >> 24]
        body[at & 0xFFFFFF:(at & 0xFFFFFF) + len(data)] = data
        return len(data)


@unittest.skipUnless(RETAIL.is_file(), "the original disc is absent")
class PadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = hs.Source(RETAIL)
        cls.raw = {name: source.get(name) for name in (*FILES, "29H0.IFF")}
        cls.roster = source.get(identity=hs.ROSTER_OUTER_ID)

    def run_step(self, club, change=None):
        Archive.files = {hs.ROSTER_OUTER_ID: bytearray(self.roster), **{hs.name_id(k): bytearray(v) for k, v in self.raw.items()}}
        if change:
            change(Archive.files)
        followed = {}
        with mock.patch("tools.nfl2k5_playbook_position_recode.OuterImage", Archive), mock.patch.object(wa, "CLUB", club), \
                mock.patch("mod_editor.core.nfl2k5_modern_surfaces.follow_receipts", side_effect=lambda _t, w: followed.update(w) or sorted(w)):
            return wa.dress_goal_posts("disc"), followed

    def test_only_the_pads_change_in_every_weather(self):
        done, followed = self.run_step("Redskins")                    # the original's name stands in for today's
        self.assertEqual((done["state"], done["written"], done["kept_art"], done["receipts"]), ("applied", sorted(FILES), [], sorted(FILES)))
        for name in FILES:
            before, after = self.raw[name], bytes(Archive.files[hs.name_id(name)])
            self.assertEqual(followed[name], (before, after))
            old, new, rest, was = pads(before), pads(after), bytearray(after), bytearray(before)
            self.assertEqual(sorted(new), ["pad_north", "pad_south"])
            for pad, (start, end, picture) in new.items():
                self.assertEqual((start, end), old[pad][:2])
                rest[start:end] = was[start:end] = bytes(end - start)
                gold = lambda p: ((p[..., 0].astype(int) - p[..., 2] > 100) & (p[..., 1].astype(int) - p[..., 2] > 70)).sum(1)
                if not name.endswith("s.iff"):                          # under snow the colours are too pale to count
                    self.assertGreater(gold(old[pad][2])[4:60].sum(), 150)
                    self.assertEqual(gold(picture)[:64].sum() + gold(picture)[82:].sum(), 0)      # no letters, no old mark
                    self.assertGreater(gold(picture)[66:80].sum(), 10)                              # the mark of the disc's own 29H0
                    self.assertGreater(int(picture[10, 30, 2]), int(picture[10, 30, 0]))            # the league's collar
            self.assertEqual(rest, was)

    def test_another_club_and_a_users_own_pads_stay(self):
        done, followed = self.run_step("Commanders")                  # the original disc still says Redskins
        self.assertEqual((done["state"], followed), ("other_club", {}))
        with mock.patch.object(wa, "PADS", {}):
            done, followed = self.run_step("Redskins")
        self.assertEqual((done["written"], len(done["kept_art"]), followed), ([], 6, {}))

    def test_the_build_leaves_the_pads_with_keep_washington_redskins(self):
        for options, wanted in ((dict(), 1), (dict(keep_washington_redskins=True), 0)):
            plan = mod_build.BuildPlan("/never/in.iso", "/never/out.iso", season_2026=True, **options)
            module = mock.Mock(**{"finish.return_value": dict(state="applied"), "dress_goal_posts.return_value": dict(state="applied")})
            receipt = dict(steps=[], result={})
            with mock.patch.object(mod_build, "_core_module", return_value=module), mock.patch.object(mod_build.tt, "is_disc_image", return_value=True):
                mod_build._apply_commanders_uniforms(plan, Path("/never/out.iso"), receipt, lambda *_a: None)
            self.assertEqual((module.finish.call_count, module.dress_goal_posts.call_count), (wanted, wanted))


if __name__ == "__main__":
    unittest.main()
