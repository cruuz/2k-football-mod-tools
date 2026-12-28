"""The strip of a league game without a console: the real code over a real picture of the running game.
python3 game_preview.py STILL.png OUT.png. The camera of the scorebar is moved by the real code too; how far is printed."""
import os
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ticker_preview as P
import game_build

CODE, STATE = 0x4100000, 0x410F000
P.WEEK, P.CLUB = 16, "KC"                         # the still: Chiefs at Chargers, week 17 of the real 2026 schedule
m, club, pick = P.example()
body, labels = game_build.code(CODE, STATE)
m.uc.mem_write(CODE, body)
m.uc.mem_write(STATE, bytes(game_build.STATE_SIZE + game_build.TICKER_BYTES + game_build.CORE_BYTES))
m.labels.update({"g_" + k: labels[k] for k in game_build.ENTRIES})
flag = {"between": 1, "call": 0, "card": 0, "replay": 0}
m.put(0xE576B4, P.WEEK)
own = club[P.CLUB]
game = next(g for g in range(17) if own in m.uc.mem_read(0xE57C40 + (P.WEEK * 17 + g) * 8 + 1, 2))
m.uc.mem_write(0xE57C40 + (P.WEEK * 17 + game) * 8, b"\0")
m.put(0xE576BC, game)                                # the game on the field
for at, name in ((0x100370, "between"), (0xBACE0, "replay"), (0xABE90, "call"), (0x8AA10, "card")):
    m.trap(at, lambda n=name: flag[n])
m.trap(0xFF340, lambda: 0)
for at, v in ((0xE5FF80, 6), (0xA95520, 1), (0xA95524, 1), (0xA83A14, 0), (0xB641B4, 0), (0xB641B0, 0), (0xBA3808, 12), (0xE602C4, 3), (0xE602B8, 12)):
    m.put(at, v)
F = lambda at, *v: m.uc.mem_write(at, struct.pack(f"<{len(v)}f", *v))
m.put(0xA6A9D0, 640); m.put(0xA6A9D4, 480)
m.trap(0x2AD80, lambda: None)
m.call(0x2BC60, ecx=0xA95530)
G = lambda i: m.get(STATE + 4 * i)
S = lambda: (round(m.f(STATE)[0], 3), G(3), G(7) >> 24, G(8), G(9), G(10), round(m.f(STATE + 44)[0], 1))      # lift, on, rounds, kind, at, shown, x


def play():                                          # a snap and its whistle, then the teams walk to the line again
    for at in (14, 18, 12):
        m.put(0xE602B8, at)
        tick(.001)


def tick(dt=1 / 60):
    m.call(labels["game_update"], args=(struct.unpack("<I", struct.pack("<f", dt))[0],))


if __name__ == "__main__":
    rect = lambda: [round(x, 3) for x in m.f(0xA95530 + 0x230, 8)]
    print("window", rect())
    tick()
    [play() for _ in range(8)]
    m.uc.mem_write(STATE, bytes(4))
    from PIL import Image
    still = Image.open(sys.argv[1]).convert("RGB") if len(sys.argv) > 1 else None
    for n in range(21):
        tick()
        if n % 5 == 0 or n == 20:
            m.draw("g_game_draw")
            print(n, S(), "window", rect()[1], rect()[5], "steps", m.steps)
            m.draw("g_game_after"); assert not n or rect()[1] == 240.0, rect()
    strips, last, most = [], None, 0
    for n in range(6000):                         # three rounds: each kind once as the strip shows it
        tick(1 / 60 * 6)
        m.draw("g_game_draw")
        most = max(most, m.steps)
        kind = (G(7) >> 24, G(8), G(9)) if G(8) == 0 else (G(7) >> 24, G(8))
        if G(7) >> 8 & 255:                       # the round is told: the next play ends
            play()
        if m.f(STATE)[0] == 1 and kind != last and m.f(STATE + 44)[0] < 620:
            last = kind
            print(n, S(), m.steps, " ".join(str(x[1]) for x in m.log if x[0] == "word")[:260], flush=True)
            m.paint(sys.argv[2])
            strips.append(Image.open(sys.argv[2]).convert("RGB").crop((0, 900, 1706, 960)))
        if m.f(STATE)[0] == 0:
            print("gone after", n, S(), "most steps", most, flush=True)
            if G(7) >> 24 >= 4:
                break
            [play() for _ in range(8)]
    sheet = Image.new("RGB", (1706, 64 * len(strips)), (90, 90, 90))
    for i, strip in enumerate(strips):
        sheet.paste(strip, (0, 64 * i))
    sheet.save(sys.argv[2])
    if still:
        for i, strip in enumerate(strips):
            still.paste(strip, (0, 900))
            still.save(sys.argv[2].replace(".png", f"_{i}.png"))
