"""Assemble words.s: prints the code and the jump table for nfl2k5_b81_text_fit (GNU as and ld, 32 bit)."""
from pathlib import Path
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
START, END = 0x360044, 0x3601B7                  # behind it the game's own: print, go on behind the words
CASES = ("own_name own_city own_other first_name first_city second_name second_city man_first man_last man_place week year integer plural "
         "unknown").split()


def build():
    with tempfile.TemporaryDirectory() as tmp:
        run = lambda *args: subprocess.run(args, cwd=tmp, check=True, stdout=subprocess.PIPE, text=True).stdout
        run("as", "--32", "-o", "w.o", str(HERE / "words.s"))
        run("ld", "-melf_i386", "-Ttext", hex(START), "-e", hex(START), "--no-warn-rwx-segments", "-o", "w.elf", "w.o")
        run("objcopy", "-O", "binary", "-j", ".text", "w.elf", "w.bin")
        labels = {name: int(value, 16) for value, _kind, name in map(str.split, run("nm", "w.elf").splitlines())}
        code = Path(tmp, "w.bin").read_bytes()
    if len(code) > END - START:
        raise SystemExit(f"{len(code) - (END - START)} bytes too long")
    return code.ljust(END - START, b"\x90"), struct.pack("<15I", *(labels[name] for name in CASES))


if __name__ == "__main__":
    for piece in build():
        print(piece.hex())
