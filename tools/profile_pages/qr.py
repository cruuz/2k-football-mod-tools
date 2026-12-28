"""The square on the page GET THE MOD: its address as a QR code, written to qr.h by the qrcode library (--check only compares).

Error correction Q: a quarter of it may be unreadable. A row is two words, the first module is the lowest bit.
"""
from pathlib import Path
import sys

ADDRESS = "https://github.com/cruuz/2k-football-mod-tools"
TARGET = Path(__file__).resolve().parent / "qr.h"


def modules():
    import qrcode
    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_Q, border=0)
    code.add_data(ADDRESS, optimize=0)
    code.make(fit=True)
    return code.get_matrix()


def header():
    rows = modules()
    out = [f"// Written by qr.py: {ADDRESS}", f"#define QR_SIDE {len(rows)}", "static const U qr_rows[QR_SIDE][2] = {"]
    for row in rows:
        bits = sum(1 << i for i, on in enumerate(row) if on)
        out.append(f"  {{{bits & 0xffffffff:#010x}, {bits >> 32:#x}}},")
    return "\n".join(out + ["};"]) + "\n"


if __name__ == "__main__":
    if "--check" in sys.argv:
        raise SystemExit(0 if TARGET.read_text() == header() else "qr.h is not what qr.py gives")
    TARGET.write_text(header())
    print(TARGET, len(modules()), "modules a side")
