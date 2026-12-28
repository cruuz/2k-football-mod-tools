"""Offline pictures for reading every title and text: python3 sheet.py OUT_DIR list|page. List: five windows hold all 51 titles."""
import sys
import make
import show
from PIL import Image
out, kind = sys.argv[1:3]
m = show.Moments(); m.won = {0, 8, 10}
page = f"moments_{kind}"
m.prompts(s7="to select" if kind == "list" else "to play", s10="for Game Modes")
rows = [make.ORDER[k] + 1 for k in (5, 17, 29, 41, 50)] if kind == "list" else list(range(1, 52))
for n in range(0, len(rows), 9):
    o = Image.new("RGB", (853 * 3, 480 * 3))
    for i, row in enumerate(rows[n:n + 9]):
        m.at(row); m.draw(page); m.paint(f"{out}/x_{kind}.png")
        o.paste(Image.open(f"{out}/x_{kind}.png").resize((853, 480)), (i % 3 * 853, i // 3 * 480))
    o.save(f"{out}/{kind}_{n // 9}.png")
print("done")
