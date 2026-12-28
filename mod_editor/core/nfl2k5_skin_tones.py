"""b81 faces: arms, hands and far faces in the skin colors of the new heads.

The game draws every arm and hand from one shared set per skin tone (six tones, palettes only differ) and every far face
from one shared texture per tone. The new heads follow the headshots, so the shared arms of tones 1 to 5 get the same
color: the palettes of arm_0T_0V and hand_0T_0V, and the palettes of the far faces sf2 to sf5. Tone 0 stays as it is.

Every resource keeps its stored size. The stream is filled up to the stored body (nfl2k5_modern_officials._refit): the
game unpacks in place, and a stream with a long empty tail overwrites its own end. The last thing in these resources is
the palette of tone 5, so that mistake shows as bright specks on the darkest arms (seen in the game on a test disc,
12/22/2026)."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Callable

import numpy as np

LABEL = "Arms and hands in the skin colors of the new faces"
# tone: (lightness factor, red and yellow added to an arm, to a hand), CIE Lab units, measured on 40 finished heads a tone
TONES = {1: (1.0205, (1.52, -6.08), (1.67, -6.68)), 2: (1.11, (5.0, 0.0), (5.0, 0.0)), 3: (1.12, (5.0, 0.0), (5.0, 0.0)),
         4: (1.10, (4.0, 0.0), (4.0, 0.0)), 5: (1.10, (4.0, 0.0), (4.0, 0.0))}
RESOURCE = 0x8EE9EEED       # the shared player parts, outer 3 on every disc
FAR = {"sf2": 1.11, "sf3": 1.12, "sf4": 1.10, "sf5": 1.10}
STEP = {"sf3": 2}      # color steps of a far palette that would not pack into its stored size
PARTS: dict[str, tuple[str, str]] = {
    "arm_00": ("ab623ce301cb00e928c0ed55", "25547deee6c01aaffa93e3a1"),
    "arm_01": ("15f4152d440cdd93ab9167e8", "a63fbee6311ee0c7a1dcbed0"),
    "arm_02": ("673eef1421af301426b5311e", "eb2b7ce75b3125f9730df9fc"),
    "hand_01": ("d35ceaa1328f3127f2e1b01f", "d058dd1df8932838a4e9c292"),
    "hand_03": ("7ea44321af5c9aae497a2057", "4784005cfec85310c82e7d05"),
    "sf2": ("514cacbe0daeafa356de1534", "977a50c8410ae95ae7b9d7f6"),
    "sf3": ("dd49d35f36f72974b721088a", "1cfe9af913d1a22900507811"),
    "sf4": ("44aa7ea3c5764ec8ddf7f39c", "8d37552250404253478eeddb"),
    "sf5": ("e57423eceae5e76a79e142d1", "0b65f1c3be313e51210911ea"),
}      # name: (sha256 of the retail content, of ours), first 24 digits
_M = np.array([[0.412453, 0.357580, 0.180423], [0.212671, 0.715160, 0.072169], [0.019334, 0.119193, 0.950227]])
_W = _M.sum(1)


class SkinTonesError(ValueError):
    """The disc's arm or face textures are not the ones this step knows."""


def _lab(rgb) -> np.ndarray:
    c = np.asarray(rgb, np.float64) / 255
    c = np.where(c > .04045, ((c + .055) / 1.055) ** 2.4, c / 12.92) @ _M.T / _W
    f = np.where(c > .008856, np.cbrt(c), 7.787 * c + 16 / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], 1)


def _rgb(lab) -> np.ndarray:
    y = (lab[:, 0] + 16) / 116
    f = np.stack([y + lab[:, 1] / 500, y, y - lab[:, 2] / 200], 1)
    c = np.where(f > .206893, f ** 3, (f - 16 / 116) / 7.787) * _W @ np.linalg.inv(_M).T
    c = np.clip(c, 0, 1)
    return np.clip(np.rint(np.where(c > .0031308, 1.055 * c ** (1 / 2.4) - .055, 12.92 * c) * 255), 0, 255).astype(np.uint8)


def shift(palette: bytes, middle: float | None, light: float, color=(0.0, 0.0), step: int = 1) -> bytes:
    """A 256-entry BGRA palette in the new color. The color shift follows the lightness (``middle`` = the median)."""
    p = np.frombuffer(palette, np.uint8).reshape(-1, 4).copy()
    lab = _lab(p[:, 2::-1])
    if middle:
        lab[:, 1:] += np.asarray(color) * np.clip(lab[:, :1] / middle, 0, 1.3)
    lab[:, 0] *= light
    p[:, 2::-1] = np.minimum(_rgb(lab) // step * step + step // 2, 255)
    return p.tobytes()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:24]


def recolor(name: str, decoded: bytes, system: int) -> bytes:
    """The unpacked resource with the new palettes; textures and layout stay."""
    from . import nfl2k5_modern_officials as officials  # noqa: PLC0415
    new = bytearray(decoded)
    if name in FAR:
        new[-1024:] = shift(new[-1024:], None, FAR[name], step=STEP.get(name, 1))
        return bytes(new)
    for ref in officials.tset_refs(decoded):
        part, tone = ref["name"].split("_")[0], int(ref["name"].split("_")[1])
        if tone not in TONES:
            continue
        light, arm, hand = TONES[tone]
        at, px = system + ref["palette_offset"], system + ref["pixel_offset"]
        old = bytes(new[at:at + 1024])
        used = np.frombuffer(decoded, np.uint8, ref["width"] * ref["height"], px)
        middle = float(np.median(_lab(np.frombuffer(old, np.uint8).reshape(256, 4)[:, 2::-1])[used, 0]))
        new[at:at + 1024] = shift(old, middle, light, arm if part == "arm" else hand)
    return bytes(new)


def _parts(raw: bytes):
    """(name, chunk, stored bytes, unpacked bytes) of every resource this step owns."""
    from . import nfl2k5_modern_officials as officials  # noqa: PLC0415
    tx, _fill = officials._tools()
    for chunk in tx.parse_chunks(raw, allow_trailing=True):
        if chunk.kind == "TSET" and chunk.video_bytes in (28032, 17024) or chunk.kind == "TXTR" and chunk.video_bytes == 2048:
            span = raw[chunk.offset:chunk.offset + 32 + chunk.stored_size]
            decoded = bytes(tx.decode_chunk(raw, chunk)[0])
            name = (officials.tset_refs(decoded)[0]["name"] if chunk.kind == "TSET"
                    else tx.parse_texture(decoded, chunk).name)
            name = name[:-5] + name[-2:] if name.startswith(("arm_", "hand_")) else name
            if name in FAR or name.startswith(("arm_", "hand_")):
                yield name, chunk, span, decoded


def _outer(archive):
    for entry in archive.entries:
        if entry.name_id == RESOURCE:
            return entry, archive.read(entry.virtual_offset, entry.size)
    raise SkinTonesError("the shared player parts are not on this disc")


def _states(raw: bytes) -> dict[str, str]:
    known = {n: {_sha(d): 1} for n, _c, _s, d in _parts(raw)}
    return {n: "retail" if n in known and PARTS[n][0] in known[n] else
            "applied" if n in known and PARTS[n][1] in known[n] else "foreign" for n in PARTS}


def status(path: Path | str) -> str:
    """'retail', 'applied', 'mixed' or 'foreign'."""
    from . import nfl2k5_modern_officials as officials  # noqa: PLC0415
    with officials._outer_image()(path) as archive:
        found = set(_states(_outer(archive)[1]).values())
    return "foreign" if "foreign" in found else found.pop() if len(found) == 1 else "mixed"


def apply_to_image(path: Path | str, *, progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    """New palettes into a disc image COPY. Resources that already carry them are left; unknown ones stop the step."""
    from . import nfl2k5_modern_officials as officials  # noqa: PLC0415
    with officials._outer_image()(path, writable=True) as archive:
        entry, raw = _outer(archive)
        states = _states(raw)
        if "foreign" in states.values():
            raise SkinTonesError("the shared arms or far faces were changed by something else: "
                                 + ", ".join(n for n, s in states.items() if s == "foreign"))
        plan = []
        for name, chunk, span, decoded in _parts(raw):
            if states.get(name) != "retail":
                continue
            if progress:
                progress(LABEL)
            new = recolor(name, decoded, chunk.system_bytes)
            if _sha(new) != PARTS[name][1]:
                raise SkinTonesError(f"{name}: the new colors differ from the recorded ones")
            plan.append((entry.virtual_offset + chunk.offset, span, officials._refit(span, new)[0]))
        officials._write_all(archive, plan)
    state = status(path)
    if state != "applied":
        raise SkinTonesError(f"arms and far faces do not read back ({state})")
    return {"state": state, "written": len(plan), "resources": len(PARTS)}
