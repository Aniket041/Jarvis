from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, PropertyMock

from jarvis import sandbox_metrics as metrics
from jarvis.sandbox_monitor import failure_alert


class ResourceTests(unittest.TestCase):
    def test_busiest_gpu_engine_only_for_this_pid(self):
        rows = [SimpleNamespace(Name=f'pid_{pid}_luid_0_eng_{i}', UtilizationPercentage=value)
                for i, (pid, value) in enumerate([(42, 24), (42, 55), (420, 90)])]
        wmi = Mock(ExecQuery=Mock(return_value=rows))
        self.assertEqual(metrics.gpu_peak(wmi, 42), 55)
        self.assertIsNone(metrics.gpu_peak(wmi, 1))

    def test_missing_gpu_provider_preserves_cpu_and_ram(self):
        wmi = Mock(ExecQuery=Mock(side_effect=[[self.row], RuntimeError()]))
        sample = metrics.sample(SimpleNamespace(Id=metrics.VM, SessionPID=42), wmi, gpu=True)
        self.assertIsNone(sample.gpu_percent)
        self.assertEqual(sample.resident_mb, 100)

    def setUp(self):
        self.row = SimpleNamespace(
            Name='VirtualBoxVM.exe',
            ProcessId=42, CreationDate='today', WorkingSetSize='104857600',
            UserModeTime='25000000', KernelModeTime='5000000')

    def read(self, *rows):
        return metrics.sample(SimpleNamespace(Id=metrics.VM, SessionPID=42),
                              Mock(ExecQuery=Mock(return_value=rows)))

    def test_cpu_and_ram(self):
        start = self.read(self.row)
        self.assertEqual((start.cpu_seconds, start.resident_mb), (3, 100))
        end = replace(start, timestamp=start.timestamp+2, cpu_seconds=5)
        self.assertEqual(metrics.cpu_percent(start, end, 4), 25)
        for other in (start, None, replace(end, identity=(42, 'later')),
                      replace(end, cpu_seconds=1)):
            self.assertIsNone(metrics.cpu_percent(start, other, 4))

    def test_ambiguous_or_wrong_target(self):
        self.assertIsNone(self.read(self.row, self.row))
        self.row.Name = 'VBoxHeadless.exe'
        self.assertIsNotNone(self.read(self.row))
        self.row.Name = 'other.exe'
        self.assertIsNone(self.read(self.row))
        self.row.Name = 'VirtualBoxVM.exe'
        self.row.ProcessId = 12
        self.assertIsNone(self.read(self.row))

    def test_session_change_and_wrong_vm(self):
        machine = Mock(Id='other', SessionPID=42)
        wmi = Mock(ExecQuery=Mock(return_value=[self.row]))
        self.assertIsNone(metrics.sample(machine, wmi))
        machine.Id = metrics.VM
        machine.SessionPID = 0
        self.assertIsNone(metrics.sample(machine, wmi))
        wmi.ExecQuery.assert_not_called()
        type(machine).SessionPID = PropertyMock(side_effect=[42, 99])
        self.assertIsNone(metrics.sample(machine, wmi))

    def test_failure_banner(self):
        for result in ('Cancelled and reset', 'Simulation passed and guest reset'):
            self.assertEqual(failure_alert(result, 'test'), '')
        self.assertIn('Guest time limit', failure_alert('Simulation failed and guest reset',
                                                       'Guest time limit reached'))
        self.assertEqual(failure_alert('Recovery required', ''), 'Recovery required')
