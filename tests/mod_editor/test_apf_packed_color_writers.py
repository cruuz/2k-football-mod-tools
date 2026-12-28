"""Jersey, pants, helmet and shoulder colours, written from the packed APF release folder.

The other tests start the writers from the source tree, where every module is present. A module that is missing in
the release list only shows in the packed folder, so this test packs it and runs the writers there, outside the tree.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
INDEX = next((p for p in (
    ROOT / "extracted/All-Pro Football 2K8 (USA)/0A",
    Path("/media/user/Storage/for codex 1.0/extracted/All-Pro Football 2K8 (USA)/0A"),
) if p.is_file()), None)
FAMILIES = ("jersey", "pants", "helmet", "shoulder")

CHILD = r'''
import json, sys
from contextlib import nullcontext
from pathlib import Path
pack, index, work = map(Path, sys.argv[1:4])
sys.path[:0] = [str(pack), str(pack / "tools")]
import numpy as np
from PIL import Image
import apf_helmet_color_transport, apf_inner, apf_outer, apf_texture_patch, apf_xenos_dxn_mip_layout
from mod_editor.apf_studio import uniform_targets
archive = apf_outer.parse_archive(index)
out = {}
for family in ("jersey", "pants", "helmet", "shoulder"):
    row = uniform_targets.target_record(family, 0)
    inner = row["inner_file"]
    entry = archive.entries[int(row["outer_table_index"])]

    def pixels(data=None):
        opened = apf_inner.ArchiveReader(archive) if data is None else nullcontext(apf_texture_patch.BytesReader(data))
        with opened as source:
            record = apf_inner.parse_iff(source, entry)
            blocks = [apf_inner.decode_block(source, record, i, 1 << 26) for i in range(record.block_count)]
        item = record.files[int(inner["index"])]
        head, body = item.parts[:2]
        meta = apf_inner.parse_txtr_metadata(blocks[head.block_index][head.offset:head.offset + head.length])
        data = blocks[body.block_index][body.offset:body.offset + body.length]
        if int(meta["format"]) == 49:  # the helmet's two-channel texture has its own layout
            place = apf_xenos_dxn_mip_layout.derive_layout(meta)[0]
            linear = apf_xenos_dxn_mip_layout.extract_linear_dxn(data, place)
            width, height, rgba = place.width, place.height, apf_helmet_color_transport.decode_linear_dxn(linear, place)
        else:
            width, height, rgba = apf_inner.decode_txtr_base_rgba(meta, data)
        return np.frombuffer(rgba, np.uint8).reshape(height, width, 4)

    before = pixels()
    height, width = before.shape[:2]
    picture = work / f"{family}.png"
    Image.new("RGBA", (width, height), (255, 0, 0, 255)).save(picture)
    result = uniform_targets.compile_uniform_patch(index, picture, family, 0)
    after = pixels(result.entry_bytes)
    out[family] = {"size": [width, height], "bytes": len(result.entry_bytes),
                   "red": float(np.abs(after[..., :3].astype(int) - (255, 0, 0)).mean()),
                   "before": float(np.abs(before[..., :3].astype(int) - (255, 0, 0)).mean())}
strays = sorted({str(getattr(m, "__file__", "")) for n, m in list(sys.modules.items())
                 if n.split(".")[0] == "mod_editor" or n.startswith("apf_")} - {"", "None"})
out["outside"] = [s for s in strays if not Path(s).is_relative_to(pack)]
print("RESULT " + json.dumps(out))
'''


@unittest.skipUnless(INDEX, "needs a private All-Pro Football 2K8 source")
class PackedColorWriterTests(unittest.TestCase):
    def test_each_color_writer_works_from_the_packed_release_folder(self) -> None:
        with tempfile.TemporaryDirectory(prefix="apf-packed-") as temporary:
            work = Path(temporary).resolve()
            pack = work / "release"
            staged = subprocess.run(
                (sys.executable, "-B", "packaging/stage_release.py", "packaging/apf2k8-release-allowlist.txt",
                 os.fspath(pack), os.fspath(ROOT)), cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(staged.returncode, 0, staged.stderr[-2000:])
            child = work / "child.py"
            child.write_text(CHILD, encoding="utf-8")
            environment = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
            ran = subprocess.run(
                (sys.executable, "-B", os.fspath(child), os.fspath(pack), os.fspath(INDEX), os.fspath(work)),
                cwd=work, env=environment, capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr[-3000:])
            report = json.loads(next(l for l in ran.stdout.splitlines() if l.startswith("RESULT "))[7:])
            self.assertEqual(report.pop("outside"), [])
            self.assertEqual(set(report), set(FAMILIES))
            for family in FAMILIES:
                with self.subTest(family=family):
                    self.assertLess(report[family]["red"], 3.0, report[family])
                    self.assertGreater(report[family]["before"], 20.0, report[family])


if __name__ == "__main__":
    unittest.main()
