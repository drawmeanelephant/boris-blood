import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import benchmark_power as power
import benchmark_release as release
import benchmark_gate as gate


class PowerTests(unittest.TestCase):
    def test_darwin_pmset_parsing_and_redaction(self):
        batt_ac = ("Now drawing from 'AC Power'\n"
                   " -InternalBattery-0 (id=37159011)\t100%; charged; 0:00 remaining present: true\n")
        batt_dis = ("Now drawing from 'Battery Power'\n"
                    " -InternalBattery-0 (id=37159011)\t98%; discharging; 8:11 remaining present: true\n")
        settings_off = "System-wide power settings:\nCurrently in use:\n lowpowermode         0\n"
        settings_on = "System-wide power settings:\nCurrently in use:\n lowpowermode         1\n"

        with mock.patch.object(power.subprocess, 'check_output', side_effect=[batt_ac, settings_off]):
            result = power.observe('Darwin')
        self.assertEqual(result, {'power_source': 'ac', 'low_power_mode': False, 'cpu_governors': None})
        serialized = json.dumps(result)
        self.assertNotIn('37159011', serialized)
        self.assertNotIn('100%', serialized)

        with mock.patch.object(power.subprocess, 'check_output', side_effect=[batt_dis, settings_on]):
            self.assertEqual(
                power.observe('Darwin'),
                {'power_source': 'battery', 'low_power_mode': True, 'cpu_governors': None},
            )

        self.assertIsNone(power.darwin_power_source("Now drawing from 'UPS Power'\n"))
        self.assertIsNone(power.darwin_power_source('unexpected output'))
        self.assertIsNone(power.darwin_low_power_mode(' sleep 1\n'))

        # Failure in one pmset call does not discard the other observation.
        with mock.patch.object(power.subprocess, 'check_output',
                               side_effect=[subprocess.CalledProcessError(1, 'pmset'), settings_on]):
            self.assertEqual(
                power.observe('Darwin'),
                {'power_source': None, 'low_power_mode': True, 'cpu_governors': None},
            )

    def test_linux_governors_and_power_supply(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sys_cpu = root / 'cpu'
            for cpu_id, gov in ((0, 'performance'), (1, 'performance'), (2, 'powersave')):
                d = sys_cpu / f'cpu{cpu_id}' / 'cpufreq'
                d.mkdir(parents=True)
                (d / 'scaling_governor').write_text(gov + '\n')
            ps = root / 'power_supply'
            ps.mkdir()

            # Allocated CPUs [0, 1] ignore unallocated cpu2; empty power_supply stays None.
            self.assertEqual(
                power.observe('Linux', [0, 1], sys_cpu=sys_cpu, sys_power_supply=ps),
                {'power_source': None, 'low_power_mode': None, 'cpu_governors': ['performance']},
            )
            # Including cpu2 exposes mixed governors.
            self.assertEqual(
                power.observe('Linux', [0, 2], sys_cpu=sys_cpu, sys_power_supply=ps)['cpu_governors'],
                ['performance', 'powersave'],
            )
            # Missing scaling_governor on an allocated CPU stays None (fail-safe unknown).
            self.assertIsNone(power.linux_cpu_governors([0, 3], sys_cpu=sys_cpu))
            # Unspecified logical_cpu_ids scans all cpuN directories.
            self.assertEqual(power.linux_cpu_governors(None, sys_cpu=sys_cpu), ['performance', 'powersave'])

            # Mains online -> ac.
            ac = ps / 'AC0'; ac.mkdir()
            (ac / 'type').write_text('Mains\n')
            (ac / 'online').write_text('1\n')
            self.assertEqual(power.linux_power_source(sys_power_supply=ps), 'ac')

            # Discharging battery overrides mains -> battery.
            bat = ps / 'BAT0'; bat.mkdir()
            (bat / 'type').write_text('Battery\n')
            (bat / 'status').write_text('Discharging\n')
            self.assertEqual(power.linux_power_source(sys_power_supply=ps), 'battery')

            # Non-discharging battery with online mains -> ac.
            (bat / 'status').write_text('Full\n')
            self.assertEqual(power.linux_power_source(sys_power_supply=ps), 'ac')

            # Mains offline with no online mains -> battery.
            (ac / 'online').write_text('0\n')
            self.assertEqual(power.linux_power_source(sys_power_supply=ps), 'battery')

    def test_screen_power_contradictions_and_unknown(self):
        for system in ('Darwin', 'Linux'):
            self.assertEqual(release.screen_host({'system': system, 'power': {}})['status'], 'unverified')
            self.assertEqual(release.screen_host({'system': system, 'power': {'power_source': None, 'low_power_mode': None, 'cpu_governors': None}})['status'], 'unverified')
            self.assertEqual(release.screen_host({'system': system, 'power': 'invalid'})['status'], 'ineligible')
            self.assertEqual(release.screen_host({'system': system, 'power': {'power_source': 'battery'}})['status'], 'ineligible')
            self.assertEqual(release.screen_host({'system': system, 'power': {'power_source': 'solar'}})['status'], 'ineligible')
            self.assertEqual(release.screen_host({'system': system, 'power': {'low_power_mode': True}})['status'], 'ineligible')
            self.assertEqual(release.screen_host({'system': system, 'power': {'low_power_mode': 1}})['status'], 'ineligible')
            self.assertEqual(release.screen_host({'system': system, 'power': {'cpu_governors': []}})['status'], 'ineligible')
            self.assertEqual(release.screen_host({'system': system, 'power': {'cpu_governors': ['performance', 'powersave']}})['status'], 'ineligible')

        self.assertEqual(
            release.screen_host({'system': 'Darwin', 'power': {'power_source': 'ac', 'low_power_mode': False, 'cpu_governors': None}})['status'],
            'unverified',
        )
        self.assertEqual(
            release.screen_host({'system': 'Linux', 'power': {'power_source': 'ac', 'low_power_mode': None, 'cpu_governors': ['performance']}})['status'],
            'unverified',
        )
        self.assertEqual(
            release.screen_host({'system': 'Linux', 'power': {'power_source': 'ac', 'low_power_mode': None, 'cpu_governors': ['powersave']}})['status'],
            'ineligible',
        )
        self.assertEqual(
            release.screen_host({'system': 'Linux', 'power': {'power_source': 'ac', 'low_power_mode': None, 'cpu_governors': ['schedutil']}})['status'],
            'ineligible',
        )

    def test_suite_screen_rejects_battery_power(self):
        data = {'fixtures': {'pinned': {'cold': {'verdict': 'pass'}}},
                'host_screen': release.screen_host({'system': 'Darwin', 'power': {'power_source': 'battery'}})}
        with mock.patch.object(gate, 'validate_suite', return_value=data):
            result = gate.suite_verdict({'macos-arm64': {'pinned': 'a', 'generated': 'b'}}, 'sha')
        self.assertEqual(result['verdict'], 'fail')
        self.assertEqual(result['platforms']['macos-arm64']['host_screen']['status'], 'ineligible')
        self.assertEqual(result['qualification'], 'pending')


if __name__ == '__main__':
    unittest.main()
