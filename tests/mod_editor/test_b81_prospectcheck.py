"""The prospect bank's content check accepts exactly the listed lookalike tiles (tools/b81_prospects)."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[2] / "tools" / "b81_prospects"
spec = importlib.util.spec_from_file_location("prospectcheck", HERE / "prospectcheck.py")
pc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pc)


class ProspectCheck(unittest.TestCase):
    def test_the_list(self):
        rows = [tuple(r) for r in json.loads((HERE / "known_tiles.json").read_text(encoding="utf-8"))["tiles"]]
        self.assertEqual((len(rows), len(set(rows)), len({r[0] for r in rows})), (82, 82, 76))
        self.assertTrue(all(13569 <= r[0] <= 17817 and r[1] in "hn" and 0 <= r[2] < 256 for r in rows))
        self.assertEqual(pc.compare(rows, rows), [])
        self.assertEqual(len(pc.compare(rows[1:], rows)), 1)
        self.assertEqual(len(pc.compare([*rows, (13569, "h", 0, "0003")], rows)), 1)
        self.assertEqual(len(pc.compare([(*rows[0][:3], "9999"), *rows[1:]], rows)), 2, "the same place, another head")

    def test_another_bank_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "index.json").write_text("{}", encoding="utf-8")
            checker = Path(tmp) / "bankcheck.py"
            checker.write_text("", encoding="utf-8")
            self.assertEqual(pc.main([tmp, "--retail", tmp, "--checker", str(checker)]), 1)


if __name__ == "__main__":
    unittest.main()
