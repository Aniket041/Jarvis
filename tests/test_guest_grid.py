from dataclasses import replace
import json
import subprocess
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from jarvis import guest_grid as grid


class GridTests(TestCase):
    def setUp(self):
        self.target = (123, 456, 'temporary')
        self.frame = SimpleNamespace(width=800, height=600, origin=(-500, 10), dpi=120)
        self.row = dict(window=[-500, 10, 800, 600], grid=[-490, 80, 770, 510],
                        cell=[-400, 120, 82, 24], gridId=[7, 456, 22], cellId=[7, 456, 44])

    def test_scaled_physical_coordinates_do_not_scale_twice(self):
        for dpi in (96, 120, 144, 192):
            self.frame.dpi = dpi
            sample = grid.evidence(self.target, self.frame, self.row)
            result = grid.preview_cell(sample, sample)
            self.assertEqual(result.steps[0].raw, 'click 141 122')
            self.assertEqual(len(result.posted_events), 3)

    def test_invalid_geometry_and_identity(self):
        for edit in (dict(window=[-498, 10, 800, 600]), dict(cell=[0, 0, 30, 30]),
                     dict(cell=[0, 90, 0, 4]), dict(gridId=[]), dict(cellId=[7, 456, 22]),
                     dict(cellId=[True]), dict(cellId=[2**40]), dict(grid=[0, 0, 0, 0])):
            with self.subTest(edit=edit), self.assertRaises(grid.GridError):
                grid.evidence(self.target, self.frame, {**self.row, **edit})

    @patch('jarvis.guest_grid.evaluate_dry_run_commands')
    def test_changed_evidence_never_reaches_simulation(self, simulate):
        first = grid.evidence(self.target, self.frame, self.row)
        for edit in (dict(target=(123, 457, 'temporary')), dict(cell_id=(999,)),
                     dict(grid_id=(11,)), dict(geometry=(800, 600, (-500, 10), 144)),
                     dict(geometry=(800, 600, (-501, 10), 120)), dict(cell=(-300, 120, 82, 24))):
            with self.assertRaises(grid.GridError):
                grid.preview_cell(first, replace(first, **edit))
        simulate.assert_not_called()

    @patch('jarvis.guest_grid.subprocess.run')
    def test_only_two_bounded_valid_records(self, run):
        line = json.dumps(self.row).encode() + b'\n'
        for code, output in ((0, line), (0, line*3), (0, line+b'bad'), (13, line*2),
                             (0, b' '*4097+line*2), (0, b'[]\n[]')):
            run.return_value = SimpleNamespace(returncode=code, stdout=output)
            with self.assertRaises(grid.GridError):
                grid.read_cell_pair(self.target, self.frame)
        run.return_value = SimpleNamespace(returncode=0, stdout=line*2)
        a, b = grid.read_cell_pair(self.target, self.frame)
        self.assertEqual(a, b)
        self.assertNotIn(self.target[2], run.call_args.args[0][-1])
        self.assertEqual(run.call_args.kwargs['timeout'], grid.QUERY_SECONDS)
        run.side_effect = subprocess.TimeoutExpired('powershell', grid.QUERY_SECONDS)
        with self.assertRaisesRegex(grid.GridError, grid.TIMED_OUT):
            grid.read_cell_pair(self.target, self.frame)

    @patch('jarvis.guest_grid.subprocess.run')
    def test_only_known_failure_labels_reach_monitor(self, run):
        for code, expected in {**grid.EXIT_ERRORS, 99: grid.UNAVAILABLE, 0: grid.INVALID_REPLY}.items():
            run.return_value = SimpleNamespace(returncode=code, stdout=b'private text')
            with self.assertRaises(grid.GridError) as raised:
                grid.read_cell_pair(self.target, self.frame)
            self.assertEqual(str(raised.exception), expected)
            self.assertIn(expected, grid.FAILURES)

    @patch('jarvis.guest_grid.subprocess.run')
    def test_calc_bridge_is_explicit_and_does_not_receive_document_names(self, run):
        line = json.dumps(self.row).encode() + b'\n'
        run.return_value = SimpleNamespace(returncode=0, stdout=line*2)
        grid.read_cell_pair(self.target, self.frame)
        self.assertNotIn('AccessibleObjectFromWindow', run.call_args.args[0][-1])
        grid.read_cell_pair(self.target, self.frame, calc_bridge=True)
        script = run.call_args.args[0][-1]
        self.assertIn('AccessibleObjectFromWindow', script)
        self.assertNotIn(self.target[2], script)
        self.assertIn('CellAt(1,1)', script)
        self.assertLess(len(script), 30000)

    @patch('jarvis.guest_grid.subprocess.run')
    def test_non_numeric_handles_refused(self, run):
        with self.assertRaises(grid.GridError):
            grid.read_cell_pair(('not a handle', 456, 'test'), self.frame)
        run.assert_not_called()
