"""A build that is cancelled or fails leaves no helper processes behind while the Studio stays open."""

from __future__ import annotations

import multiprocessing
import os
import time
import traceback
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mod_editor.core import nfl2k5_late_steps as late
from mod_editor.core.nfl2k5_project_fit import BuildCancelled
from mod_editor.gui import build_panel_qt

JOBS = 8


def helpers() -> set[int]:
    return {child.pid for child in multiprocessing.active_children()}


def step(progress, at=lambda index: None):
    """Like broadcast_greens, coach_ai, kit_fixes_2026 and ten more steps: the running results have a name."""
    computed = late.ordered_map(time.sleep, [0.05] * JOBS, 2)
    for index, _result in zip(range(JOBS), computed):
        at(index)
        progress("Making the pictures", index, JOBS)
    return index


class HelpersEndWithTheBuild(unittest.TestCase):
    def setUp(self) -> None:
        self.before = helpers()
        self.seen: set[int] = set()

    def run_task(self, operation):
        """(task, what the page was told, the helpers alive in that moment); the task is held, as the page holds it."""
        task = build_panel_qt._Task(operation)
        self.current, told = task, []
        task.signals.failed.connect(lambda words: told.append(("failed", words, helpers() - self.before)))
        task.signals.finished.connect(lambda result: told.append(("finished", result, helpers() - self.before)))
        task.run()
        self.assertEqual(len(told), 1)
        return task, *told[0]

    def look(self, _index) -> None:
        self.seen |= helpers() - self.before

    def cancel_at_two(self, index) -> None:
        self.look(index)
        if index == 2:
            self.current.cancelled.set()

    def test_cancelled(self) -> None:
        task, end, words, left = self.run_task(lambda progress: step(progress, self.cancel_at_two))
        self.assertEqual(end, "failed")
        self.assertTrue(self.seen, "the step started no helpers")
        self.assertEqual(left, set(), "helpers stay in memory after Cancel")
        self.assertIsInstance(task.failure, BuildCancelled)
        self.assertIn("Build cancelled", words)

    def test_failed_also_when_the_error_was_wrapped(self) -> None:
        def fail(index):
            self.look(index)
            if index == 2:
                raise ValueError("no room for this picture")

        def operation(progress):
            try:
                step(progress, fail)
            except ValueError as error:
                raise RuntimeError("The pictures step stopped") from error

        task, end, _words, left = self.run_task(operation)
        self.assertEqual(end, "failed")
        self.assertTrue(self.seen, "the step started no helpers")
        self.assertEqual(left, set(), "helpers stay in memory after an error")
        report = "".join(traceback.format_exception(task.failure))      # still complete for the error report
        for words in ("no room for this picture", "The pictures step stopped", "in step", "in operation"):
            self.assertIn(words, report)

    def test_finished(self) -> None:
        _task, end, result, left = self.run_task(lambda progress: step(progress, self.look))
        self.assertEqual((end, result), ("finished", JOBS - 1))
        self.assertTrue(self.seen, "the step started no helpers")
        self.assertEqual(left, set())

    def test_the_next_build_keeps_its_helpers(self) -> None:
        """Everything is released before the page hears of the end, so nothing is left to do later."""
        first, *_ = self.run_task(lambda progress: step(progress, self.cancel_at_two))
        old, self.seen = self.seen, set()

        def next_build(progress):
            result = step(progress, self.look)
            build_panel_qt._release_stopped_work(first.failure)     # even a late second release only finds the old one
            return result, step(progress, self.look)

        _task, end, result, left = self.run_task(next_build)
        self.assertEqual((end, result), ("finished", (JOBS - 1, JOBS - 1)))
        self.assertTrue(self.seen and not self.seen & old)
        self.assertEqual(left, set())


if __name__ == "__main__":
    unittest.main()
