#!/usr/bin/env python3
"""Write data/nfl2k5_player_parts/census.json: where the retail player scenes keep the loader's pointer fields.

Offline. Reads the user's own retail outer 3 and the two pinned pointer lists (hair styles, captain patch), which came
from running the game's scene loader. Usage: nfl2k5_player_parts_census.py OUTER3.bin [--check]"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_captain_patch as captain, nfl2k5_hair_styles as hair, nfl2k5_player_parts as parts  # noqa: E402

TAIL_POINTER = 0x74                 # shape field: the table that follows the vertex streams


def census(outer3: bytes) -> dict:
    pinned = {**hair.load_pointer_fields(), **captain.load_pointer_fields()}
    chunks = hair._chunks(outer3)
    scenes = {}
    for key in parts.KEYS:
        d = hair.decode_span(hair._chunk_span(outer3, chunks[int(key[3:])]))
        lay = hair.layout(key, d)
        material_end = lay.materials + 0x80 * lay.material_count
        submesh_end = lay.submeshes + 0x80 * lay.submesh_count
        stream_end = max(o + lay.vertex_count * s for o, s in lay.streams)
        fields = {"head": [], "middle": [], "after_submeshes": [], "tail": []}
        for f in pinned[key]:
            if lay.materials <= f < material_end:
                assert (f - lay.materials) % 0x80 in (0, 0x1C)
            elif lay.submeshes <= f < submesh_end:
                assert (f - lay.submeshes) % 0x80 == 0x78
            elif f < lay.materials:
                fields["head"].append(f)
            elif f < lay.submeshes:
                fields["middle"].append(f)
            elif f < min(r["command"] for r in lay.submesh_rows):
                fields["after_submeshes"].append(f)
            else:
                assert f >= stream_end, hex(f)
                fields["tail"].append(f)
        scenes[key] = dict(materials=lay.materials, material_count=lay.material_count, submeshes=lay.submeshes,
                           submesh_count=lay.submesh_count, tail_pointer=TAIL_POINTER,
                           tail_target=hair._rel(d, lay.shape + TAIL_POINTER), fields=fields)
        assert scenes[key]["tail_target"] >= stream_end
    return {"schema": parts.CENSUS_SCHEMA, "scenes": scenes}


if __name__ == "__main__":
    text = json.dumps(census(Path(sys.argv[1]).read_bytes()), separators=(",", ":")).replace('"o3c', '\n"o3c') + "\n"
    if "--check" in sys.argv:
        print("CENSUS_OK" if parts.CENSUS_PATH.read_text(encoding="utf-8") == text else "CENSUS_DIFFERS")
    else:
        parts.CENSUS_PATH.write_text(text, encoding="utf-8", newline="\n")
        print("wrote", parts.CENSUS_PATH)
