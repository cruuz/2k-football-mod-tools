#!/usr/bin/env python3
"""Before/after review cards for the stream-roster-logic art/rating items.

These are review cards, not in-engine captures: the portrait and the retail
face textures that already exist in the league project, with the record values
the lane writes.  The visual is approved before any art is shipped.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from b81_stream_roster_logic_paths import ASSETS  # noqa: E402

OUT = ROOT / "B81" / "stream-roster-logic" / "sheets"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

spec = importlib.util.spec_from_file_location("lane_check", ROOT / "tools/b81/b81_stream_roster_logic_check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

PORTRAITS = {
    "mendoza": next(ASSETS.glob("*_portrait_1782.png")),
    "mahomes": next(ASSETS.glob("*_portrait_0214.png")),
    "bowman": next(ASSETS.glob("*_portrait_2110.png")),
}
FACES = {name: next(ASSETS.glob(f"*_{name}.png")) for name in ("f0214", "h0214", "n0214")}


def font(size: int, bold: bool = False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def card(name: str, title: str, before: dict, before_ovr: int, after: dict, after_ovr: int,
         faces: bool = False) -> tuple[Path, Path]:
    for side, values, ovr in (("before", before, before_ovr), ("after", after, after_ovr)):
        img = Image.new("RGB", (1000, 640), (18, 22, 30))
        draw = ImageDraw.Draw(img)
        accent = (220, 70, 60) if side == "before" else (60, 190, 120)
        draw.rectangle((0, 0, 1000, 76), fill=(28, 34, 46))
        draw.text((28, 20), f"{title}  ·  {side.upper()}", font=font(30, True), fill=accent)
        portrait = Image.open(PORTRAITS[name]).convert("RGBA").resize((300, 300))
        img.paste(portrait, (34, 110), portrait)
        if faces:
            x = 360
            for key in ("f0214", "h0214", "n0214"):
                tile = Image.open(FACES[key]).convert("RGBA").resize((150, 150))
                img.paste(tile, (x, 110), tile)
                draw.text((x + 6, 264), key, font=font(18), fill=(200, 205, 215))
                x += 160
        lines = values if isinstance(values, list) else []
        y = 330 if faces else 160
        x = 360
        for label, value in lines:
            draw.text((x, y), f"{label}: {value}", font=font(21), fill=(225, 228, 235))
            y += 31
            if y > 590:
                y = 160
                x += 330
        draw.rectangle((34, 440, 334, 520), outline=accent, width=3)
        draw.text((54, 456), f"OVR {ovr}", font=font(38, True), fill=accent)
        draw.text((34, 566), "retail OVR via FUN_00246d80 (Unicorn)" if not faces else
                  "0214 f/h/n face triplet already in project", font=font(15), fill=(150, 158, 170))
        draw.text((34, 592), "REVIEW CARD — not an in-engine render; no art ships without approval", font=font(15),
                  fill=(150, 158, 170))
        out = OUT / f"{name}-{side}.png"
        img.save(out)
    return OUT / f"{name}-before.png", OUT / f"{name}-after.png"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    base = check.load(check.BASE_128)
    staged = check.doc()
    m_before = check.final_fields(base, 1094)
    m_after = check.final_fields(staged, 1094)
    card("mendoza", "Fernando Mendoza · W9/I23", [
        ("pass accuracy", m_before.get("pass_accuracy")), ("read coverage", m_before.get("pass_read_coverage")),
        ("composure", m_before.get("composure")), ("consistency", m_before.get("consistency")),
        ("speed / agility", f"{m_before.get('speed')} / {m_before.get('agility')}"),
        ("skin byte", m_before.get("skin_low")), ("growth nibble", m_before.get("unknown_24_high")),
        ("portrait", m_before.get("photo_id")),
    ], check.ovr(1094, base), [
        ("pass accuracy", m_after.get("pass_accuracy")), ("read coverage", m_after.get("pass_read_coverage")),
        ("composure", m_after.get("composure")), ("consistency", m_after.get("consistency")),
        ("speed / agility", f"{m_after.get('speed')} / {m_after.get('agility')}"),
        ("skin byte", m_after.get("skin_low")), ("growth nibble", m_after.get("unknown_24_high")),
        ("portrait", m_after.get("photo_id")),
    ], check.ovr(1094))
    k_before = check.final_fields(base, 722)
    k_after = check.final_fields(staged, 722)
    card("mahomes", "Patrick Mahomes · I23 gear", [
        ("sleeves", k_before.get("sleeves")), ("face mask", k_before.get("face_mask")),
        ("helmet", k_before.get("helmet")), ("portrait", k_before.get("photo_id")),
        ("face triplet", "0214"), ("pass arm", k_before.get("pass_arm_strength")),
        ("read coverage", k_before.get("pass_read_coverage")), ("consistency", k_before.get("consistency")),
    ], check.ovr(722, base), [
        ("sleeves", k_after.get("sleeves")), ("face mask", k_after.get("face_mask")),
        ("helmet", k_after.get("helmet")), ("portrait", k_after.get("photo_id")),
        ("face triplet", "0214"), ("pass arm", k_after.get("pass_arm_strength")),
        ("read coverage", k_after.get("pass_read_coverage")), ("consistency", k_after.get("consistency")),
    ], check.ovr(722), faces=True)
    b_before = check.final_fields(base, 71)
    b_after = check.final_fields(staged, 71)
    card("bowman", "Billy Bowman · I35 hair", [
        ("hair style", b_before.get("hair_style")), ("dreads", b_before.get("dreads")),
        ("hair high bits", b_before.get("unknown_0d_high")), ("portrait", b_before.get("photo_id")),
        ("coverage", b_before.get("coverage")), ("tackle", b_before.get("tackle")),
        ("speed", b_before.get("speed")), ("position", b_before.get("position")),
    ], check.ovr(71, base), [
        ("hair style", b_after.get("hair_style")), ("dreads", b_after.get("dreads")),
        ("hair high bits", b_after.get("unknown_0d_high")), ("portrait", b_after.get("photo_id")),
        ("coverage", b_after.get("coverage")), ("tackle", b_after.get("tackle")),
        ("speed", b_after.get("speed")), ("position", b_after.get("position")),
    ], check.ovr(71))
    print("wrote", *sorted(p.name for p in OUT.glob("*.png")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
