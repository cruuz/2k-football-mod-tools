"""Draw the main menu offline with the real code: draw_menu.py OUT.png SHOT PICTURE ROW BUNDLE (a folder with 0.bin to 5.bin)."""
from pathlib import Path
import struct, sys, tempfile
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "menu_look"), str(HERE.parents[1])]
import preview
from PIL import Image
from tools import nfl_txtr as tx

out, shot, frame, focus, bundle = sys.argv[1], *map(int, sys.argv[2:5]), Path(sys.argv[5])
WORDS = "PLAY NOW", "GAME MODES", "TROPHY ROOM", "FEATURES", "OPTIONS", "ONLINE", "EXTRAS"


class Main(preview.Page):
    def picture(self):
        name = self.text_at(self.get(self.reg("ESP") + 4))
        if name == "menutitle":
            path = HERE.parents[1] / "data/nfl2k5_main_menu/title.png"
        elif name.startswith("menushot"):
            i, n = int(name[8]), int(name[9:])
            path = Path(tempfile.gettempdir(), f"mm_sheet_{i}_{n:02d}.png")
            if not path.exists():
                data = (bundle / f"{i}.bin").read_bytes()
                c = tx.parse_chunks(data)[n]
                d = tx.decode_chunk(data, c)[0]
                t = tx.parse_texture(d, c)
                Image.frombytes("RGBA", (t.width, t.height), tx.texture_to_rgba(d, c, t)).save(path)
        else:
            return super().picture()
        key = 0x7200000 + 64 * len(self.pictures)
        self.pictures[key] = path
        return key


m = Main(sources=("core", "../main_menu/page", "../main_menu/film"))
m.logos = {}
m.put(m.menu + 4, focus)
m.uc.mem_write(m.menu + 0x104, struct.pack("<f", 1 / 30))
m.put(m.live + 8, len(WORDS))
for i, s in enumerate(WORDS):
    m.uc.mem_write(m.live + 16 + 44 * i, struct.pack("<11I", 0, 0x5154c0 + 52 * i, *[0] * 8, m.string(s)))
m.trap(0x43f50, lambda: 1, 16)
m.trap(0x432c0, lambda: 1)
m.trap(0xf3e90, lambda: 1)
m.put(0xb04eac, 32 << 20)
m.put(m.labels["film"], 0)
def event(n):
    return m.call(m.labels["main_page"], ecx=m.menu, edx=n, budget=20_000_000)
event(3)
f = m.labels["film"]
m.put(f + 2 * 156 + 4, (shot + 5) % 6)  # the one before
m.put(f + 148, 0)                       # nothing there yet
event(6); event(6)
m.uc.mem_write(f + 152, struct.pack("<f", 6 * frame / 72))
m.uc.mem_write(f + 2 * 156 + 16, struct.pack("<f", 2))
m.log.clear()
event(7)
print("code", m.size, "drawings", sum(i[0] in ("shape", "glyphs") for i in m.log))
m.paint(out)
