"""The player creator's tables (12/22): archetypes, look rows' switches and the face labels.

tools/mycareer_home/creator.c reads them; nfl2k5_my_career_home places them in the Career Home section. The numbers are
data/nfl2k5_my_career_archetypes.json, made by tools/mycareer_home/archetypes.py from the club players of our roster.
"""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import struct

from . import nfl2k5_roster_records as records

ARCHETYPES = Path(__file__).resolve().parents[2] / "data/nfl2k5_my_career_archetypes.json"
#: Hook address and its retail first byte of the module that draws record +0x0E (one-arm sleeves: equipment pieces). The
#: rows show only on a disc whose hook is changed. The hair pieces (+0x09) are found through the hair styles' own hook
#: (creator.c, pieces). The equipment helper proved both bytes for created players (12/22); the game clears them when it
#: makes the record, and the creator writes them after that.
GEAR = (0x8F641, 0x8B)
POSITIONS = {"QB": (0, 12), "RB": (7, 22), "FB": (8, 44), "WR": (3, 11), "TE": (9, 87), "T": (14, 72), "G": (13, 66),
             "C": (12, 55), "EDGE": (16, 91), "DT": (15, 98), "LB": (11, 52), "CB": (4, 24), "FS": (5, 29), "SS": (6, 33),
             "K": (1, 3), "P": (2, 6)}                    # screen order: retail position code, first jersey number
#: The 26 native rating rows in their own order (0x5639F0, step 0xB0), then the power run style.
FIELDS = ("speed", "agility", "pass_accuracy", "pass_arm_strength", "pass_read_coverage", "break_tackle", "hold_onto_ball",
          "catch", "run_blocking", "pass_blocking", "run_route", "run_coverage", "pass_rush", "tackle", "coverage",
          "kick_power", "kick_accuracy", "stamina", "durability", "leadership", "scramble", "composure", "strength",
          "jumping", "consistency", "aggressiveness", "power_run_style")
#: The eight ratings a position's page shows.
SHOWN = {
    "QB": "pass_arm_strength pass_accuracy pass_read_coverage scramble speed agility composure hold_onto_ball",
    "RB": "speed agility break_tackle strength hold_onto_ball catch run_route pass_blocking",
    "FB": "run_blocking pass_blocking strength break_tackle hold_onto_ball catch run_route speed",
    "WR": "speed agility catch run_route jumping strength break_tackle run_blocking",
    "TE": "catch run_route speed strength run_blocking pass_blocking break_tackle jumping",
    "LINE": "pass_blocking run_blocking strength agility speed composure consistency stamina",
    "FRONT": "pass_rush run_coverage tackle strength speed agility coverage stamina",
    "BACK": "coverage speed agility catch jumping tackle run_coverage strength",
    "KICK": "kick_power kick_accuracy composure consistency leadership strength speed agility"}
GROUP = {"T": "LINE", "G": "LINE", "C": "LINE", "EDGE": "FRONT", "DT": "FRONT", "LB": "FRONT", "CB": "BACK", "FS": "BACK",
         "SS": "BACK", "K": "KICK", "P": "KICK"}
LEVELS = (61, 67, 74, 80)
BIAS = 20                                              # low/high are stored 20 higher, so a line may end below zero
FACES = 4249                                           # room for the bank's worn flags in the section's own memory


def _require(ok, message):
    if not ok:
        raise ValueError(message)


@lru_cache(maxsize=2)
def _document(path=ARCHETYPES):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    _require(doc["schema"] == "nfl2k5_my_career_archetypes/v1" and tuple(doc["levels"]) == LEVELS, "unknown archetype document")
    _require(set(doc["positions"]) == set(POSITIONS), "the archetypes do not cover every position")
    return doc


@lru_cache(maxsize=1)
def tables():
    """((label, bytes), ...) in section order."""
    doc, position, kinds, text = _document(), bytearray(), bytearray(), bytearray()
    for name, (code, jersey) in POSITIONS.items():
        line, own = doc["positions"][name], [a for a in doc["archetypes"] if a["position"] == name]
        _require(3 <= len(own) <= 7 and len({c for a in own for c in a["comps"]}) == 2 * len(own), f"{name}: archetype list")
        keys = [FIELDS.index(k) for k in SHOWN[GROUP.get(name, name)].split()]
        position += struct.pack("<4BI8B", code, len(kinds) // 32, len(own), jersey,
                                sum(1 << FIELDS.index(k) for k in line["counted"]), *keys)
        for end in ("low", "high"):
            position += bytes(max(0, min(255, line[end][k] + BIAS)) for k in FIELDS)
        position += bytes(2)
        for a in own:
            kinds += struct.pack("<27b3BH", *(a["delta"][k] for k in FIELDS), a["weight"] - 150, a["height"], 0, len(text))
            for word in (a["name"], *a["comps"]):
                _require(word.isascii() and word == word.upper() and len(word) <= 24, f"{name}: name {word!r}")
                text += word.encode("ascii") + b"\0"
    position += b"\xff" + bytes(3)
    first, count, words = 0, 0, b""
    from . import nfl2k5_rookie_faces as faces
    if hasattr(faces, "look_table"):
        first, words = faces.look_table()
        count = len(words) // 2
    _require(count <= FACES, "the face bank outgrew the creator's memory")
    return (("home_build_pos", bytes(position)), ("home_build_type", bytes(kinds)),
            ("home_build_fields", bytes(records.RATING_OFFSETS[k] for k in FIELDS)), ("home_build_text", bytes(text)),
            ("home_face_span", struct.pack("<2I", first, count)), ("home_gear", struct.pack("<2I", *GEAR)),
            ("home_faces", words))


RAM = (("home_creator", 164), ("home_face_worn", (FACES + 7) // 8))
