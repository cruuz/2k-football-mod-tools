"""Two faults seen in the running game on 12/25: the side fields drew while no picture was open (Trophy Room, stop at 0x2D2E6), and
the combine's old bars ran through our table. Checked on the compiled program itself."""
import struct
from pathlib import Path

from mod_editor.core import nfl2k5_menu_look as look

ROOT = Path(__file__).resolve().parents[2]


def test_the_combines_three_bars_go_through_our_test():
    base = 0x1600000
    bars = [h for h in look.hooks(base) if h[0] == "combine bars"]
    assert [h[1] for h in bars] == [0x35E8C5, 0x35E981, 0x35EDCA]
    for _name, at, before, after in bars:
        assert at + 5 + struct.unpack("<i", before[1:])[0] == 0x6BBE0
        assert at + 5 + struct.unpack("<i", after[1:])[0] == base + look.LABELS["old_bar"]


def test_side_fields_ask_for_an_open_picture_first():
    source = (ROOT / "tools/menu_look/core.c").read_text()
    body = source.split("void FAST side_fields(U from, U menu) {", 1)[1]
    code = [line.strip() for line in body.splitlines() if line.strip() and not line.strip().startswith("//")]
    assert code[0] == "if (!V(0xa6aa6c)) return;"


def test_the_schedule_offers_the_show_only_when_one_waits():
    source = (ROOT / "tools/menu_look/schedule.c").read_text()
    assert 'if (((U (*)(void))0x1345e0)()) prompt(B_RIGHT_CLICK, u"SPORTSCENTER");' in source


def test_field_goals_of_the_week_are_rounded_like_the_season_statistics(tmp_path):
    """big_play() itself, compiled for this computer, with the game's text routine replaced by a buffer."""
    import re
    import shutil
    import subprocess

    import pytest
    if not shutil.which("gcc"):
        pytest.skip("no compiler")
    header = (ROOT / "tools/menu_look/week.h").read_text()
    body = re.search(r"WEEK_USE Text big_play.*?\n}\n", header, re.S).group(0)
    body = body.replace("(W *)((U (__attribute__((fastcall)) *)(U, U))0x1341a0)(g, k)", "text").replace("(const U *)(0xe5968c + (g * 5 + k) * 28)", "play_")
    (tmp_path / "t.c").write_text("""#include <stdio.h>
#include <string.h>
typedef unsigned U; typedef unsigned short W; typedef const W *Text;
#define WEEK_USE static
static W text[40]; static U play_[7];
""" + body + """
static void one(U type, float yards) {
  char s[40]; sprintf(s, "%d yard FG", (int)yards); for (int i = 0; i < 40; i++) text[i] = i <= (int)strlen(s) ? s[i] : 0;
  play_[0] = type; memcpy(play_ + 3, &yards, 4); Text t = big_play(0, 0); while (*t) putchar(*t++); putchar('\\n');
}
int main(void) { one(6, 53.61f); one(6, 53.4f); one(6, 49.5f); one(6, 39.99f); one(5, 48.66f); return 0; }
""")
    subprocess.run(["gcc", "-w", "-o", str(tmp_path / "t"), str(tmp_path / "t.c")], check=True)
    out = subprocess.run([str(tmp_path / "t")], capture_output=True, text=True, check=True).stdout.split("\n")[:5]
    assert out == ["54 yard FG", "53 yard FG", "50 yard FG", "40 yard FG", "48 yard FG"]


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q", "-rs"]))
