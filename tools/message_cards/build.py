"""Print the three pieces of cards.s, as MESSAGES in mod_editor/core/nfl2k5_espn_panels.py holds them."""
from pathlib import Path
import subprocess
import tempfile
import textwrap

BASE = 0x117310
PIECES = {"challenge_message": (0x117310, 0x11741E), "ruling_message": (0x117430, 0x11757F), "injury_message": (0x117830, 0x117900)}


def build():
    here = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["gcc", "-m32", "-c", here / "cards.s", "-o", "cards.o"], cwd=folder, check=True)
        subprocess.run(["ld", "-m", "elf_i386", "-Ttext", hex(BASE), "-o", "cards", "cards.o"], cwd=folder, check=True)
        subprocess.run(["objcopy", "-O", "binary", "-j", ".text", "cards", "body"], cwd=folder, check=True)
        body = Path(folder, "body").read_bytes()
    return {name: body[start - BASE:end - BASE].ljust(end - start, b"\x90") for name, (start, end) in PIECES.items()}


if __name__ == "__main__":
    for name, data in build().items():
        print(f'    "{name}": bytes.fromhex(\n' + "\n".join(f'        "{line}"' for line in textwrap.wrap(data.hex(), 104)) + "),")
