"""APF Studio: a damaged or wrong project file is named as one (beta 82)."""

from pathlib import Path
import tempfile
import unittest

from mod_editor.apf_studio import project


class DamagedProjectTests(unittest.TestCase):
    def test_other_files_cut_and_damaged_projects(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            good = project.save_project(root / "good.apf2k8mod", source_sha256="a" * 64, modifications=())
            whole = good.read_bytes()
            middle = bytearray(whole)
            start = whole.index(b"project.json") + len(b"project.json")
            middle[start:start + 40] = bytes(40)
            for name, data in (("text", b"no project"), ("empty", b""), ("cut", whole[:-30]), ("damaged", bytes(middle))):
                path = root / f"{name}.apf2k8mod"
                path.write_bytes(data)
                with self.subTest(name), self.assertRaises(project.ProjectError) as caught:
                    project.load_project(path, expected_source_sha256="a" * 64, destination_dir=root / "x")
                self.assertIn(f"{name}.apf2k8mod is not an APF 2K8 Mod Studio project, or the file is damaged", str(caught.exception))
            project.load_project(good, expected_source_sha256="a" * 64, destination_dir=root / "y")


if __name__ == "__main__":
    unittest.main()
