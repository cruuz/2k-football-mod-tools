"""b82: every button in a menu page's foot does something.

``fixtures/b82_menu_buttons.json`` holds what each button did when it was pressed offline through the game's own page step on
a finished 128 MB executable: page, button, its word, and whether it opened a page, asked a question or changed something.
Set MENU_BUTTONS_RESULT to a new run of the same press test to compare a later executable with it."""
import json
import os
from pathlib import Path
import unittest

TABLE = json.loads((Path(__file__).parent / "fixtures/b82_menu_buttons.json").read_text(encoding="utf-8"))
RESULT = os.environ.get("MENU_BUTTONS_RESULT")
#: acts: it starts, then waits for the disc or the console; stops: the processor stops, which only a page opened out of its place may do
KINDS = {"page", "question", "changes", "acts", "nothing", "stops"}
BAD = ("nothing", "stops")


def missing(table, result):
    """what the table's buttons no longer do in ``result`` (page -> button -> kind); a page the run could not open is named too"""
    out = []
    for page, row in table["pages"].items():
        now = result.get(page)
        if now is None:
            out.append(f"{row['title']} {page}: not opened")
            continue
        for button, entry in row["buttons"].items():
            if entry["does"] not in BAD and now.get(button, "gone") in (*BAD, "gone"):
                out.append(f"{row['title']} {page} {button}: {now.get(button, 'gone')}")
    for page, now in result.items():
        known = table["pages"].get(page, {}).get("buttons", {})
        out += [f"{page} {button}: {does}" for button, does in now.items() if does in BAD and known.get(button, {}).get("does") != does]
    return sorted(set(out))


class Buttons(unittest.TestCase):
    def test_every_button_does_something_or_the_table_says_why(self):
        self.assertGreater(len(TABLE["pages"]), 100)
        for page, row in TABLE["pages"].items():
            for button, entry in row["buttons"].items():
                with self.subTest(page=page, title=row["title"], button=button):
                    self.assertIn(entry["does"], KINDS)
                    self.assertEqual(entry["does"] in BAD, bool(entry.get("why")))

    def test_the_comparison_finds_a_dead_a_lost_and_a_new_dead_button(self):
        table = {"pages": {"0x1": {"title": "ONE", "buttons": {"A": {"does": "page"}, "B": {"does": "page"}, "Y": {"does": "nothing"}}},
                           "0x2": {"title": "TWO", "buttons": {}}}}
        self.assertEqual(missing(table, {"0x1": {"A": "nothing", "Y": "nothing", "X": "nothing"}}),
                         ["0x1 A: nothing", "0x1 X: nothing", "ONE 0x1 A: nothing", "ONE 0x1 B: gone", "TWO 0x2: not opened"])
        self.assertEqual(missing(table, {"0x1": {"A": "stops", "B": "page"}, "0x2": {}}), ["0x1 A: stops", "ONE 0x1 A: stops"])
        self.assertEqual(missing(table, {"0x1": {"A": "changes", "B": "page", "Y": "nothing"}, "0x2": {}}), [])

    @unittest.skipUnless(RESULT, "needs MENU_BUTTONS_RESULT, a new run of the press test")
    def test_a_later_executable_keeps_every_button(self):
        self.assertEqual(missing(TABLE, json.loads(Path(RESULT).read_text(encoding="utf-8"))), [])


if __name__ == "__main__":
    unittest.main()
