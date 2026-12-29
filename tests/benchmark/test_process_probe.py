from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import benchmark_process_probe


class ProcessProbeTests(unittest.TestCase):
    def test_canary_failure_cannot_qualify(self):
        outcomes = [subprocess.CompletedProcess([], 0, 'denied\n', ''),
                    subprocess.CompletedProcess([], 2, '', ''),
                    subprocess.CompletedProcess([], 0, 'thread-ok\n', '')]
        with mock.patch.object(benchmark_process_probe.platform, 'system', return_value='Darwin'), \
             mock.patch.object(benchmark_process_probe.subprocess, 'run', side_effect=outcomes):
            result = benchmark_process_probe.probe()
        self.assertTrue(result['canaries']['fork']['passed'])
        self.assertFalse(result['canaries']['spawn']['passed'])
        self.assertTrue(result['canaries']['thread']['passed'])
        self.assertEqual(result['qualification'], 'pending')

    def test_unsupported_platform_cannot_qualify(self):
        with mock.patch.object(benchmark_process_probe.platform, 'system', return_value='Linux'):
            result = benchmark_process_probe.probe()
        self.assertEqual(result['qualification'], 'pending')
        self.assertEqual(result['canaries'], {})


if __name__ == '__main__':
    unittest.main()
