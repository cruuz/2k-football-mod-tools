"""Write mod_editor/core/nfl2k5_espn_cards_b811.py: how the coin toss of v0.10 and v0.10.1 becomes this version's.

python3 tools/espn_popups/previous.py OLD_CARDS.py GAME
OLD_CARDS.py: nfl2k5_espn_cards.py as released (git show 5bcfd967c:mod_editor/core/nfl2k5_espn_cards.py); GAME: an original disc."""
import base64
import hashlib
import importlib.util
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import nfl2k5_playbook_position_recode as recode  # noqa: E402
from mod_editor.core import nfl2k5_espn_cards as new, nfl2k5_espn_panels as panels  # noqa: E402

spec = importlib.util.spec_from_file_location("mod_editor.core.cards_released", sys.argv[1])
old = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = old
spec.loader.exec_module(old)
sha = lambda data: hashlib.sha256(data).hexdigest()
with recode.OuterImage(sys.argv[2]) as archive:
    outer, at = panels._place(panels.CARD)
    span = archive.read(archive.entries[outer].virtual_offset + at, panels.PINS[panels.CARD][0])
rows = []
for wide in (True, False):
    before, after = (module.card_scene(span, span, lambda data: panels._scene(data, outer), wide) for module in (old, new))
    change = base64.b85encode(zlib.compress(bytes(a ^ b for a, b in zip(before, after)), 9)).decode()
    rows.append(f'    "{sha(before)}": (       # {"16:9" if wide else "4:3"}\n        "{sha(after)}",\n'
                + "".join(f'        "{change[i:i + 120]}"\n' for i in range(0, len(change), 120)) + "    ),\n")
before, after = old.program(), new.program()
programs = [name for name in after if before[name][2] != after[name][2]]
(ROOT / "mod_editor/core/nfl2k5_espn_cards_b811.py").write_text('''"""The coin toss card of v0.10 and v0.10.1, known so that such a disc is brought up to date in place.
Written by tools/espn_popups/previous.py."""
import base64
import hashlib
import zlib

# {the released scene: (this version's, what changes, as a mask)}
SCENES = {
''' + "".join(rows) + "}\n# the released bytes of the program's parts that changed\nPROGRAM = {\n"
    + "".join(f'    "{name}": "{sha(before[name][2])}",\n' for name in programs) + '''}


def renewed(scene):
    """A released coin toss scene as this version draws it."""
    change = zlib.decompress(base64.b85decode(SCENES[hashlib.sha256(scene).hexdigest()][1]))
    return bytes(a ^ b for a, b in zip(scene, change))
''')
print({name: sha(after[name][2]) for name in programs}, *rows[0].split("\n")[:2], *rows[1].split("\n")[:2])
