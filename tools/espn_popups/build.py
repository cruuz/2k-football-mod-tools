"""Assemble texts.s and write it into mod_editor/core/nfl2k5_espn_cards.py (needs GNU as)."""
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
MODULE = HERE.parents[1] / "mod_editor/core/nfl2k5_espn_cards.py"

with tempfile.TemporaryDirectory() as folder:
    subprocess.run(["as", "--32", HERE / "texts.s", "-o", f"{folder}/t.o"], check=True)
    subprocess.run(["objcopy", "-O", "binary", "-j", ".text", f"{folder}/t.o", f"{folder}/t.bin"], check=True)
    symbols = subprocess.run(["nm", f"{folder}/t.o"], check=True, capture_output=True, text=True).stdout.split("\n")
    code = Path(folder, "t.bin").read_bytes()
places = {row.split()[2]: int(row.split()[0], 16) for row in symbols if len(row.split()) == 3}
rows = [code[i:i + 48].hex() for i in range(0, len(code), 48)]
new = f"TEXT_AT, SOURCE_AT, LAYER_AT = 0x{places['BASE']:X}, {places['source']}, {places['layer']}\nTEXT_CODE = bytes.fromhex(\n" + "".join(
    f'    "{row}"\n' for row in rows) + ")\n"
text = MODULE.read_text()
text, count = re.subn(r"TEXT_AT, SOURCE_AT.*?\n\)\n", lambda _match: new, text, flags=re.S)
assert count == 1
MODULE.write_text(text)
print(len(code), "bytes")
