"""APF Studio: hints speak to the person at the screen, not about the program's own buttons (beta 82)."""

import ast
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


class PlainHintTests(unittest.TestCase):
    def test_no_note_to_ourselves_in_a_hint(self):
        found = []
        for path in sorted((ROOT / "mod_editor/apf_studio").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            docs = {id(node.body[0].value) for node in ast.walk(tree)
                    if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and node.body and isinstance(node.body[0], ast.Expr)}
            for node in ast.walk(tree):
                if (isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs
                        and re.search(r"[Cc]lick still|stays? clickable|walls? explain|silent no-op", node.value)):
                    found.append(f"{path.name}:{node.lineno} {node.value[-80:]!r}")
        self.assertEqual(found, [])

    def test_a_play_design_refusal_gets_no_advice_about_pictures(self):
        try:
            from mod_editor.apf_studio.gui import friendly_fix_hint
        except ImportError:
            self.skipTest("PyQt5 is not installed")
        self.assertIsNone(friendly_fix_hint("Assignment copies must stay on the same play type/side."))


if __name__ == "__main__":
    unittest.main()
