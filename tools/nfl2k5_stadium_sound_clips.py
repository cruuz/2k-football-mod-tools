#!/usr/bin/env python3
"""Cut, clean, level and encode the stadium sounds; development use only (needs ffmpeg).

Input: ``tools/nfl2k5_stadium_sound/clips_spec.json`` (one row per clip: the raw recording, in and out points, filters,
source) and a folder with the raw recordings. Output: ``data/nfl2k5_stadium_sound`` (clips.json and one file per club),
and, with --listen, a WAV per clip as the game will play it.

Every clip: mono, 22,050 Hz, a high-pass at 45 Hz, the row's own filters, a soft start and a fade at the end (never a
hard cut), then one gain with a limiter at CEILING_DB. The level is the RMS between 200 and 5000 Hz, the range the stadium
loudspeakers carry: TARGET_DB for every clip, LOUD_DB for touchdowns, which stand out in a real stadium. A row with
"speech" (the bell, chants) is levelled between 300 and 3400 Hz instead: they have to be recognised over the crowd, and
-13.6 dB there is 3 dB below the booth in a recorded game (12/22); Ahoo is 2 dB louder, the bell has the same strike as at
-13.6 dB but a brighter one and a ring that dies away sooner. What lies outside that range may be louder.
The game's own 94 stadium instrumentals lie between -23.7 and -13.7 dB there (median -17.1). Those found in a recorded
game (12/22) were -15.1 dB pieces and came out as loud as our clips do at the same level. Real recordings
only: nothing here makes a sound.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_stadium_sound as sound  # noqa: E402
from mod_editor.core import nfl2k5_stadium_sound_library as library  # noqa: E402
from tools import xbox_ima_encoder as ima  # noqa: E402

SPEC = Path(__file__).resolve().parent / "nfl2k5_stadium_sound" / "clips_spec.json"
TARGET_DB, LOUD_DB, CEILING_DB, MAX_GAIN_DB = -16.0, -14.0, -1.5, 30.0
FADE_IN, FADE_OUT = 0.15, 1.0


def ffmpeg(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *args], capture_output=True, check=True)


def level(pcm: bytes, fade_in: float, fade_out: float, low: int = 200, high: int = 5000) -> float:
    """RMS in dB between two frequencies, without the fades."""
    wave_form = np.frombuffer(pcm, "<i2").astype(float) / 32768
    wave_form = wave_form[int(fade_in * sound.RATE):max(int(fade_in * sound.RATE) + 2048, len(wave_form) - int(fade_out * sound.RATE))]
    power = np.abs(np.fft.rfft(wave_form)) ** 2
    hertz = np.fft.rfftfreq(len(wave_form), 1 / sound.RATE)
    return 10 * float(np.log10(2 * power[(hertz >= low) & (hertz <= high)].sum() / len(wave_form) ** 2 + 1e-12))


def cut(raw: Path, row: dict) -> tuple[bytes, dict]:
    """(PCM16 mono, measurements)."""
    start, end = float(row["in"]), float(row["out"])
    seconds = end - start
    fade_in, fade_out = float(row.get("fade_in", FADE_IN)), float(row.get("fade_out", FADE_OUT))
    if not 0.3 <= seconds or fade_in + fade_out >= seconds:
        raise ValueError(f"{row['id']}: too short for its fades")
    chain = ["highpass=f=45", *row.get("filters", []), f"afade=t=in:d={fade_in}",
             f"afade=t=out:st={seconds - fade_out}:d={fade_out}"]
    base = ["-ss", str(start), "-t", str(seconds), "-i", str(raw), "-map", "0:a:0", "-ac", "1", "-ar", str(sound.RATE)]
    plain = ffmpeg(*base, "-af", ",".join(chain), "-f", "s16le", "-").stdout
    speech = "speech" in row
    fades = (fade_in, fade_out, *((300, 3400) if speech else (200, 5000)))
    before = level(plain, *fades)
    target = float(row["speech"] if speech else row.get("level", LOUD_DB if row["moment"] == "TD" else TARGET_DB))
    gain, reached = min(MAX_GAIN_DB, target - before), before
    for _ in range(6):                          # the limiter takes a little away: ask for that much more
        limited = [f"volume={gain:.2f}dB", f"alimiter=limit={10 ** (CEILING_DB / 20):.4f}:level=false" + (":attack=1:release=40" if speech else "")]
        pcm = ffmpeg(*base, "-af", ",".join(chain + limited), "-f", "s16le", "-").stdout
        reached = level(pcm, *fades)
        if abs(reached - target) < 0.1 or gain >= MAX_GAIN_DB:
            break
        gain = min(MAX_GAIN_DB, gain + target - reached)
    pcm += bytes(-len(pcm) % (sound.BLOCK_SAMPLES * 2))
    return pcm, dict(before=round(before, 1), gain_db=round(gain, 1), target=target, level=round(reached, 1))


def register() -> None:
    """After a reviewed change: the release checker's pin of the list, the allowlist and the install manifest."""
    checker = ROOT / "packaging" / "check_2k5_mod_studio_release.py"
    digest = hashlib.sha256((library.DATA / "clips.json").read_bytes()).hexdigest()
    text, count = re.subn(r'(?m)^STADIUM_SOUND_LIST_SHA256 = "[0-9a-f]{64}"$', f'STADIUM_SOUND_LIST_SHA256 = "{digest}"',
                          checker.read_text(encoding="utf-8"))
    if count != 1:
        raise SystemExit("the release checker's pin was not found")
    checker.write_text(text, encoding="utf-8", newline="\n")
    allowlist = ROOT / "packaging" / "release-allowlist.txt"
    lines = [line for line in allowlist.read_text(encoding="utf-8").splitlines() if "nfl2k5_stadium_sound" not in line]
    shipped = ["mod_editor/core/nfl2k5_stadium_sound.py", "mod_editor/core/nfl2k5_stadium_sound_code.py",
               "mod_editor/core/nfl2k5_stadium_sound_library.py", "data/nfl2k5_stadium_sound/clips.json",
               *(f"data/nfl2k5_stadium_sound/{path.name}" for path in sorted(library.DATA.glob("club_*.xadpcm"))),
               "tests/mod_editor/test_nfl2k5_stadium_sound.py"]
    allowlist.write_text("\n".join([*lines, *shipped]) + "\n", encoding="utf-8", newline="\n")
    subprocess.run([sys.executable, str(ROOT / "packaging" / "write_install_manifest.py")], check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path, nargs="?", help="folder with the raw recordings")
    parser.add_argument("--register", action="store_true", help="update the release lists after a reviewed change")
    parser.add_argument("--spec", type=Path, default=SPEC)
    parser.add_argument("--out", type=Path, default=library.DATA)
    parser.add_argument("--listen", type=Path, help="also write each clip as a WAV, decoded from the game format")
    args = parser.parse_args()
    if args.register:
        return register()
    files: dict[int, bytearray] = {}
    rows = []
    for row in json.loads(args.spec.read_text(encoding="utf-8"))["clips"]:
        pcm, measured = cut(args.raw / row["raw"], row)
        data = ima.encode_stream(pcm, 1)
        body = files.setdefault(row["row"], bytearray())
        rows.append(dict(id=row["id"], row=row["row"], club=row["club"], moment=row["moment"], what=row["what"],
                         kind=row["kind"], source=row["source"], date=row["date"],
                         seconds=round(len(pcm) / 2 / sound.RATE, 2), start=len(body) // sound.BLOCK,
                         blocks=len(data) // sound.BLOCK, sha256=hashlib.sha256(data).hexdigest(),
                         **({"off": True} if row.get("off") else {}),
                         **({"lead": True} if row.get("lead") else {})))
        body += data
        print(f"{row['id']:28} {row['moment']:4} {rows[-1]['seconds']:5.1f} s  {measured}")
        if args.listen:
            args.listen.mkdir(parents=True, exist_ok=True)
            with wave.open(str(args.listen / f"{row['id']}.wav"), "wb") as stream:
                stream.setnchannels(1), stream.setsampwidth(2), stream.setframerate(sound.RATE)
                stream.writeframes(ima.decode_stream(data, 1))
    args.out.mkdir(parents=True, exist_ok=True)
    for row, body in files.items():
        (args.out / library.club_file(row)).write_bytes(bytes(body))
    (args.out / "clips.json").write_text(json.dumps(dict(schema=library.SCHEMA, clips=rows), indent=1, ensure_ascii=False)
                                         + "\n", encoding="utf-8", newline="\n")
    library.manifest(args.out)
    print(f"{len(rows)} clips, {sum(map(len, files.values())):,} bytes")


if __name__ == "__main__":
    main()
