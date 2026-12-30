import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import benchmark_gate as gate


def scenarios(cold='pass', leaf='pass', shared='pass'):
    return {name: {'verdict': value, 'sets': [], 'retry_reason': None}
            for name, value in [('cold', cold), ('leaf', leaf), ('shared', shared)]}


SUPPLIED = {name: {'pinned': 'a', 'generated': 'b'} for name in ('linux-x86_64', 'macos-arm64')}


class GateReportingTests(unittest.TestCase):
    def test_single_fail_and_inconclusive_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / 'metadata.json').write_text(json.dumps({'candidate_sha': 'sha'}))
            for state in ('fail', 'inconclusive', 'pass'):
                with self.subTest(state=state), mock.patch.object(gate, 'validate_platform'), mock.patch.object(gate, 'validate_archive', return_value=scenarios(leaf=state)):
                    result = gate.verdict({'linux-x86_64': p}, 'sha')
                    self.assertEqual(result['verdict'], state if state != 'pass' else 'pending')
                    self.assertEqual(result['qualification'], 'pending')
                    self.assertEqual(result['platforms']['linux-x86_64']['scenarios']['leaf']['verdict'], state)

    def test_suite_fail_dominates_inconclusive_and_pending(self):
        outputs = [{'fixtures': {'pinned': scenarios(cold='inconclusive'), 'generated': scenarios(shared='fail')}, 'host_screen': {'status': 'unverified'}},
                   {'fixtures': {'pinned': scenarios(), 'generated': scenarios()}, 'host_screen': {'status': 'unverified'}}]
        with mock.patch.object(gate, 'validate_suite', side_effect=outputs):
            result = gate.suite_verdict(SUPPLIED, 'sha')
        self.assertEqual(result['verdict'], 'fail')
        self.assertEqual(result['qualification'], 'pending')
        self.assertEqual(result['platforms']['linux-x86_64']['fixtures']['generated']['shared']['verdict'], 'fail')

    def test_invalid_dominates_noisy(self):
        with mock.patch.object(gate, 'validate_suite', side_effect=[{'fixtures': {'pinned': scenarios(cold='inconclusive'), 'generated': scenarios()}, 'host_screen': {'status': 'unverified'}}, ValueError('broken')]):
            result = gate.suite_verdict(SUPPLIED, 'sha')
        self.assertEqual(result['verdict'], 'fail')
        self.assertIn('broken', result['platforms']['macos-arm64']['reason'])

    def test_absent_platform_pending_partial_fails_and_failure_dominates(self):
        complete = {'fixtures': {'pinned': scenarios(), 'generated': scenarios()}, 'host_screen': {'status': 'unverified'}}
        with mock.patch.object(gate, 'validate_suite', return_value=complete):
            report = gate.suite_verdict({'linux-x86_64': SUPPLIED['linux-x86_64']}, 'sha')
        self.assertEqual(report['platforms']['macos-arm64']['verdict'], 'pending')
        self.assertEqual(report['verdict'], 'pending')
        report = gate.suite_verdict({'linux-x86_64': {'pinned': 'a', 'generated': None}}, 'sha')
        self.assertEqual(report['platforms']['linux-x86_64']['verdict'], 'fail')
        self.assertEqual(report['platforms']['macos-arm64']['verdict'], 'pending')
        self.assertEqual(report['verdict'], 'fail')

if __name__ == '__main__':
    unittest.main()
