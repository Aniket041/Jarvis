from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    from check_state_feedback import CALIBRATION, CASES, correction, errors, execute, question


class StateFeedbackTests(unittest.TestCase):
    def test_preorder_and_unchanged_siblings(self):
        for case, tree, parent in zip((CALIBRATION, *CASES),
                                      ([1, 2, 8, 3], [10, 20, 30, 55], [7, 5, 6, 9], [12, 14, 14, 19]),
                                      (2, 30, 5, 14)):
            self.assertEqual(execute(case), dict(missing_child=True, missing_parent=True,
                parent_value=parent, updated_child=case[-1], original_child=case[-2], full_root=tree))

    def test_feedback_only_discloses_previous_failure(self):
        previous = execute(CALIBRATION) | {'full_root': [1, 2, 4, 8]}
        feedback = correction(previous)
        self.assertIn('execution result [1, 2, 8, 3]', feedback)
        self.assertEqual(feedback.count('execution result'), 1)
        for case in CASES:
            self.assertNotIn(str(execute(case)['full_root']), feedback + question(case))

    def test_rejects_missing_keys_and_numeric_booleans(self):
        expected = execute(CALIBRATION)
        self.assertEqual(errors(expected, expected), [])
        self.assertEqual(errors(expected | {'missing_child': 1}, expected), ['missing_child'])
        self.assertEqual(len(errors({}, expected)), 6)
