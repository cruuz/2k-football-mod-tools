"""sizes.py DISC: how much of its picture each club's mark fills, and the row ``sizes`` of cards.s that makes them equally large."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
WIDE, HIGH, STEPS = 59, 40, 95                                 # the room in the bar in units; the scene's steps in a unit


def main(disc):
    from PIL import Image
    from mod_editor.core import nfl2k5_historic_styles as styles
    import nfl_txtr as txtr
    row = [128] * 38
    with styles.Source(disc) as source:
        for club in (*range(31), 37):
            data = source.get(f"{club:02d}h0.iff")
            for chunk in txtr.parse_chunks(data, allow_trailing=True):
                if chunk.kind != "TXTR":
                    continue
                raw = txtr.decode_chunk(data, chunk)[0]
                texture = txtr.parse_texture(raw, chunk)
                if texture.name == "logo":
                    size = texture.width, texture.height
                    alpha = Image.frombytes("RGBA", size, bytes(txtr.texture_to_rgba(raw, chunk, texture))[:4 * size[0] * size[1]]).getchannel("A")
                    x0, y0, x1, y1 = alpha.point(lambda a: 255 * (a > 40)).getbbox()
                    side = min(WIDE * size[0] / (x1 - x0), HIGH * size[1] / (y1 - y0))
                    row[club] = round(side * STEPS / 2 / 16)
                    print(club, f"{(x1 - x0) / size[0]:.2f} by {(y1 - y0) / size[1]:.2f}: {side:.0f} units")
    print(".byte " + ",".join(map(str, row)))


if __name__ == "__main__":
    main(sys.argv[1])
