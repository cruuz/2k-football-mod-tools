"""Restore matrix for projects opened without a recognized disc."""
import unittest

from tests.mod_editor import test_b81_keep_washington_build_path as build_path


class RestoreWithoutDiscTests(build_path.RestoreMatrixTests):
    CONTEXTS = [("none", 128), ("none", 64), ("xbe", 128), ("xbe", 64), ("foreign", 128), ("foreign", 64)]


if __name__ == "__main__":
    unittest.main()
