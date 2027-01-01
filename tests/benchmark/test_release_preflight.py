import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import benchmark_filesystem
import benchmark_release
import release_preflight
import verify_package


class PreflightTests(unittest.TestCase):
    def report(self, role, expected_exit):
        with patch('sys.stdout', new_callable=io.StringIO) as output:
            self.assertEqual(release_preflight.main([role]), expected_exit)
        report = json.loads(output.getvalue())
        self.assertEqual(report['role'], role)
        self.assertEqual(report['qualification'], 'pending')
        self.assertEqual(report['host_screen']['status'], 'ineligible' if expected_exit else 'unverified')
        return report

    def test_linux_reports_unsuitable_allocation_and_disk_together(self):
        host = {'system': 'Linux', 'machine': 'x86_64', 'cpu': 'Intel Xeon',
                'physical_cores_allocated': 2}
        disk = {'filesystem': 'ext4', 'rotational': True}
        with patch.object(benchmark_release, 'host_observation', return_value=host), \
                patch.object(benchmark_filesystem, 'observe', return_value=disk):
            report = self.report('benchmark', 1)
        self.assertEqual(report['observed_host']['build_filesystem'], disk)
        self.assertCountEqual(report['host_screen']['reasons'],
                              ['Linux allocation is not four physical cores', 'build storage is rotational'])

    def test_ac_power_removes_blocker_but_does_not_verify_isolation(self):
        for source, code in [('battery', 1), ('ac', 0), (None, 0)]:
            host = {'system': 'Darwin', 'machine': 'arm64', 'cpu': 'Apple M4',
                    'ram_bytes': 16 * 1024 ** 3, 'power': {'power_source': source}}
            with self.subTest(source=source), patch.object(benchmark_release, 'host_observation', return_value=host), \
                    patch.object(benchmark_filesystem, 'observe', return_value={'filesystem': 'apfs'}):
                report = self.report('benchmark', code)
                self.assertTrue(report['host_screen']['unverified'])

    def test_package_checks_both_paths_without_disclosing_them(self):
        for native, restricted, reason in [
            ('/private/zig', None, 'zig detected on native PATH'),
            (None, '/private/zig', 'zig detected on restricted PATH'),
            (None, None, None),
        ]:
            with self.subTest(reason=reason), patch.object(verify_package.shutil, 'which', side_effect=[native, restricted]), \
                    patch.object(release_preflight.platform, 'system', return_value='Linux'), \
                    patch.object(release_preflight.platform, 'machine', return_value='x86_64'):
                report = self.report('package', int(reason is not None))
                self.assertEqual(report['host_screen']['reasons'], [reason] if reason else [])
                self.assertNotIn('/private/', json.dumps(report))

    def test_package_rejects_unsupported_platform(self):
        with patch.object(release_preflight.platform, 'system', return_value='Darwin'), \
                patch.object(release_preflight.platform, 'machine', return_value='x86_64'), \
                patch.object(verify_package.shutil, 'which', return_value=None):
            report = self.report('package', 1)
            self.assertIn('unsupported release platform', report['host_screen']['reasons'])
