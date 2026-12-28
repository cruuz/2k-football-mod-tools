"""B BACK stands in the foot of a plain list wherever the game's page step takes B, and nowhere else."""
from pathlib import Path
import sys

import pytest

from tests.mod_editor._elf32 import ELF32_REASON, HAVE_ELF32

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools/menu_look")]
MAIN, FEATURES, DESK = 0x515660, 0x525830, 0x522190


def page():
    if not HAVE_ELF32:
        pytest.skip(ELF32_REASON)
    try:
        import preview
        return preview.Page()
    except (ImportError, OSError) as why:
        pytest.skip(f"needs the private program, roster and fonts: {why}")


def test_back_follows_the_games_own_rule():
    """0xF3A53 takes B with bit 0x10 at +0x28 and goes one page back, from every page but the bottom one (0x6E400 asks depth > 0).
    The main menu stands at depth 1 after the boot and at 0 after MyCareer or a league was left: FEATURES had no BACK then."""
    m = page()
    m.logos = {}
    for bottom, at, d, want in ((MAIN, 0, MAIN, False), (0x50FE48, 1, MAIN, False), (MAIN, 1, FEATURES, True), (0x50FE48, 2, FEATURES, True),
                                (DESK, 1, FEATURES, True), (FEATURES, 0, FEATURES, False)):
        assert bool(m.get(d + 0x28) & 0x10) == (d == FEATURES)
        m.put(m.menu, bottom)
        m.put(m.menu + 8 * at, d)
        m.put(m.menu + 0x100, at)
        m.put(m.live + 8, 0)
        m.log.clear()
        m.call(m.labels["menu_step"], ecx=m.menu)
        words = [e[1] for e in m.log if e[0] == "word"]
        assert d == MAIN or "SELECT" in words, (hex(d), at)          # the main menu has its own page over the film
        assert ("BACK" in words) == want, (hex(bottom), at, hex(d))


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-rs"]))
