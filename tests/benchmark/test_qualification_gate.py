"""Tests for qualification-mode benchmark gate, over-budget rejection, and verdict packaging."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import benchmark_gate as gate
import benchmark_release as release
import verify_package

CANDIDATE_SHA = 'a' * 40
PROC_DIAG_SRC_SHA = 'b' * 64
LINUX_BLOOD_SHA = '1' * 64
LINUX_ZIG_SHA = '2' * 64
MACOS_BLOOD_SHA = '3' * 64
MACOS_ZIG_SHA = '4' * 64

LINUX_HOST = {
    'system': 'Linux',
    'machine': 'x86_64',
    'kernel': '6.8.0',
    'cpu': 'Intel(R) Xeon(R) CPU',
    'ram_bytes': 16 * 1024 ** 3,
    'logical_cpu_ids': [0, 1, 2, 3],
    'physical_cores_allocated': 4,
    'build_filesystem': {'filesystem': 'ext4', 'local': True, 'rotational': False},
    'power': {'power_source': 'ac', 'low_power_mode': None, 'cpu_governors': ['performance'] * 4},
    'approved_host_verified': False,
}
MACOS_HOST = {
    'system': 'Darwin',
    'machine': 'arm64',
    'kernel': '27.4.0',
    'cpu': 'Apple M4',
    'ram_bytes': 16 * 1024 ** 3,
    'logical_cpu_ids': None,
    'physical_cores_allocated': 10,
    'build_filesystem': {'filesystem': 'apfs', 'local': True, 'rotational': False},
    'power': {'power_source': 'ac', 'low_power_mode': False, 'cpu_governors': None},
    'approved_host_verified': False,
}


def make_scenario(wall_ratio=1.05, wall_mad=0.01, rss_ratio=1.10, rss_mad=0.005):
    verdict = (
        'fail' if wall_ratio > 2.0 or rss_ratio > 2.0 else
        'inconclusive' if wall_mad > 0.15 or rss_mad > 0.15 else
        'pass'
    )
    return {
        'verdict': verdict,
        'retry_reason': None,
        'sets': [{
            'verdict': verdict,
            'metrics': {
                'wall_seconds': {'ratios': [wall_ratio] * 10, 'median': wall_ratio, 'mad': wall_ratio * wall_mad, 'relative_mad': wall_mad},
                'peak_rss_bytes': {'ratios': [rss_ratio] * 10, 'median': rss_ratio, 'mad': rss_ratio * rss_mad, 'relative_mad': rss_mad},
            },
        }],
    }


def make_suite(platform_name, overrides=None, host_screen_status='unverified'):
    host = LINUX_HOST if platform_name == 'linux-x86_64' else MACOS_HOST
    blood_sha = LINUX_BLOOD_SHA if platform_name == 'linux-x86_64' else MACOS_BLOOD_SHA
    zig_sha = LINUX_ZIG_SHA if platform_name == 'linux-x86_64' else MACOS_ZIG_SHA
    fixtures = {
        fixture: {sc: make_scenario() for sc in ('cold', 'leaf', 'shared')}
        for fixture in ('pinned', 'generated')
    }
    for (fixture, sc), row in (overrides or {}).items():
        fixtures[fixture][sc] = row
    return {
        'fixtures': fixtures,
        'host_screen': {'status': host_screen_status, 'reasons': ['bad host'] if host_screen_status == 'ineligible' else []},
        'process_diagnostics': {'status': 'observed-no-child', 'qualification': 'pending'},
        'provenance': {
            'candidate_sha': CANDIDATE_SHA,
            'oracle_revision': gate.PINNED_ORACLE,
            'blood_binary_sha256': blood_sha,
            'zig_binary_sha256': zig_sha,
            'blood_toolchain': 'blood 0.0.28',
            'zig_toolchain': '0.17.1',
            'observed_host': host,
            'observed_host_sha256': gate.canonical_sha256(host),
            'suite_sha256': '5' * 64 if platform_name == 'linux-x86_64' else '6' * 64,
            'fixture_pins': dict(gate.TRUSTED_FIXTURE_PINS),
            'process_diagnostics_source_sha256': PROC_DIAG_SRC_SHA,
        },
    }


def make_attestation():
    return {
        'format': gate.QUALIFICATION_ATTESTATION_FORMAT,
        'schema_version': gate.QUALIFICATION_SCHEMA_VERSION,
        'candidate_sha': CANDIDATE_SHA,
        'oracle_revision': gate.PINNED_ORACLE,
        'approver': 'release-maintainer',
        'approved_at': '2026-12-30T22:45:00Z',
        'proof_inventory': {
            'complete': True,
            'proof_path': 'dist/_boris/proof',
            'files': sorted(release.PROOF_FILES),
        },
        'rss_protocol': {
            'approved': True,
            'method': 'single-process-rss-with-proc-diagnostics',
        },
        'platforms': {
            'linux-x86_64': {
                'host_id': 'xeon-4c-dedicated-01',
                'host_identity_verified': True,
                'dedicated_isolation_verified': True,
                'local_ssd_verified': True,
                'power_thermal_verified': True,
                'clean_no_zig_verified': True,
                'blood_binary_sha256': LINUX_BLOOD_SHA,
                'zig_binary_sha256': LINUX_ZIG_SHA,
                'observed_host_sha256': gate.canonical_sha256(LINUX_HOST),
                'suite_sha256': '5' * 64,
            },
            'macos-arm64': {
                'host_id': 'm4-16g-dedicated-01',
                'host_identity_verified': True,
                'dedicated_isolation_verified': True,
                'local_ssd_verified': True,
                'power_thermal_verified': True,
                'clean_no_zig_verified': True,
                'blood_binary_sha256': MACOS_BLOOD_SHA,
                'zig_binary_sha256': MACOS_ZIG_SHA,
                'observed_host_sha256': gate.canonical_sha256(MACOS_HOST),
                'suite_sha256': '6' * 64,
            },
        },
    }


SUPPLIED = {
    'linux-x86_64': {'pinned': Path('lp'), 'generated': Path('lg')},
    'macos-arm64': {'pinned': Path('mp'), 'generated': Path('mg')},
}


def run_cli(argv):
    stdout = io.StringIO()
    with mock.patch.object(sys, 'argv', ['benchmark_gate.py', *argv]), mock.patch('sys.stdout', stdout):
        code = gate.main()
    return code, json.loads(stdout.getvalue())


class QualificationGateTests(unittest.TestCase):
    def test_gate_outputs_cannot_change_an_attested_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp)
            output = archive / 'nested' / 'output.json'
            for options in (['--draft-attestation', str(output)],
                            ['--qualify', '--attestation', 'att.json', '--emit-verdict', str(output)]):
                with self.subTest(options=options), mock.patch('sys.stderr', io.StringIO()) as stderr:
                    with self.assertRaises(SystemExit):
                        run_cli(['--candidate-sha', CANDIDATE_SHA, '--linux-pinned', tmp, *options])
                    self.assertIn('outside fixture archives', stderr.getvalue())
                    self.assertFalse(output.exists())

    def test_default_rehearsal_mode_remains_fail_closed(self):
        suites = [make_suite('linux-x86_64'), make_suite('macos-arm64')]
        with mock.patch.object(gate, 'validate_suite', side_effect=suites):
            code, output = run_cli([
                '--candidate-sha', CANDIDATE_SHA,
                '--linux-pinned', 'lp', '--linux-generated', 'lg',
                '--macos-pinned', 'mp', '--macos-generated', 'mg',
            ])
        self.assertEqual(code, 1)
        self.assertEqual(output['qualification'], 'pending')
        self.assertEqual(output['verdict'], 'pending')

    def test_cli_rejects_attestation_or_emit_without_qualify(self):
        for extra in (['--attestation', 'att.json'], ['--emit-verdict', 'out.json']):
            with self.subTest(extra=extra):
                with mock.patch.object(sys, 'argv', ['benchmark_gate.py', '--candidate-sha', CANDIDATE_SHA, *extra]):
                    with mock.patch('sys.stderr', io.StringIO()):
                        with self.assertRaises(SystemExit) as ctx:
                            gate.main()
                self.assertEqual(ctx.exception.code, 2)

    def test_qualify_passes_and_emits_verifiable_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            att = root / 'attestation.json'
            att.write_text(json.dumps(make_attestation()))
            verdict_out = root / 'verdict.json'
            suites = [make_suite('linux-x86_64'), make_suite('macos-arm64')]
            with mock.patch.object(gate, 'validate_suite', side_effect=suites) as mocked:
                code, output = run_cli([
                    '--candidate-sha', CANDIDATE_SHA,
                    '--linux-pinned', 'lp', '--linux-generated', 'lg',
                    '--macos-pinned', 'mp', '--macos-generated', 'mg',
                    '--qualify', '--attestation', str(att), '--emit-verdict', str(verdict_out),
                ])
            self.assertEqual(code, 0)
            self.assertEqual(output['qualification'], 'qualified')
            self.assertEqual(output['verdict'], 'pass')
            self.assertEqual(mocked.call_count, 2)
            for call in mocked.call_args_list:
                self.assertTrue(call.kwargs.get('require_proc_diagnostics'))
            self.assertTrue(verdict_out.is_file())
            verdict_data = json.loads(verdict_out.read_text())
            verified = gate.verify_qualification_verdict(
                verdict_data,
                expected_candidate_sha=CANDIDATE_SHA,
                expected_platform='macos-arm64',
                expected_blood_binary_sha256=MACOS_BLOOD_SHA,
            )
            self.assertEqual(verified['platforms']['linux-x86_64']['blood_binary_sha256'], LINUX_BLOOD_SHA)
            self.assertEqual(verified['platforms']['macos-arm64']['blood_binary_sha256'], MACOS_BLOOD_SHA)
            self.assertEqual(verified['platforms']['linux-x86_64']['suite_sha256'], '5' * 64)
            for field in ('suite_sha256', 'rss_protocol'):
                invalid = json.loads(verdict_out.read_text())
                del invalid['payload_sha256']
                if field == 'suite_sha256':
                    del invalid['platforms']['macos-arm64'][field]
                else:
                    invalid[field] = 'process-tree-rss'
                invalid['payload_sha256'] = gate.canonical_sha256(invalid)
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                    gate.verify_qualification_verdict(invalid)

            # Tampering with emitted verdict must fail closed.
            tampered = dict(verdict_data)
            tampered['candidate_sha'] = 'f' * 40
            with self.assertRaises(ValueError):
                gate.verify_qualification_verdict(tampered)

    def test_deliberately_over_budget_candidate_fails_qualification_gate(self):
        cases = [
            ('wall_over_budget', {('generated', 'leaf'): make_scenario(wall_ratio=2.05)}, {}),
            ('rss_over_budget', {}, {('pinned', 'shared'): make_scenario(rss_ratio=2.05)}),
        ]
        for label, linux_overrides, macos_overrides in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                att = root / 'attestation.json'
                att.write_text(json.dumps(make_attestation()))
                verdict_out = root / 'verdict.json'
                suites = [
                    make_suite('linux-x86_64', overrides=linux_overrides),
                    make_suite('macos-arm64', overrides=macos_overrides),
                ]
                with mock.patch.object(gate, 'validate_suite', side_effect=suites):
                    code, output = run_cli([
                        '--candidate-sha', CANDIDATE_SHA,
                        '--linux-pinned', 'lp', '--linux-generated', 'lg',
                        '--macos-pinned', 'mp', '--macos-generated', 'mg',
                        '--qualify', '--attestation', str(att), '--emit-verdict', str(verdict_out),
                    ])
                self.assertEqual(code, 1)
                self.assertEqual(output['qualification'], 'rejected')
                self.assertEqual(output['verdict'], 'fail')
                self.assertFalse(verdict_out.exists())

    def test_qualify_rejects_missing_platform_noisy_and_ineligible_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            att = Path(tmp) / 'attestation.json'
            att.write_text(json.dumps(make_attestation()))
            # Missing macOS suite
            with mock.patch.object(gate, 'validate_suite', return_value=make_suite('linux-x86_64')):
                result, artifact = gate.qualify_suites({'linux-x86_64': SUPPLIED['linux-x86_64']}, CANDIDATE_SHA, att)
            self.assertEqual(result['qualification'], 'rejected')
            self.assertEqual(result['verdict'], 'fail')
            self.assertIsNone(artifact)
            # Noisy scenario
            suites = [make_suite('linux-x86_64', overrides={('pinned', 'cold'): make_scenario(wall_mad=0.20)}),
                      make_suite('macos-arm64')]
            with mock.patch.object(gate, 'validate_suite', side_effect=suites):
                result, artifact = gate.qualify_suites(SUPPLIED, CANDIDATE_SHA, att)
            self.assertEqual(result['qualification'], 'rejected')
            self.assertEqual(result['verdict'], 'inconclusive')
            self.assertIsNone(artifact)
            # Ineligible host screen
            suites = [make_suite('linux-x86_64', host_screen_status='ineligible'),
                      make_suite('macos-arm64')]
            with mock.patch.object(gate, 'validate_suite', side_effect=suites):
                result, artifact = gate.qualify_suites(SUPPLIED, CANDIDATE_SHA, att)
            self.assertEqual(result['qualification'], 'rejected')
            self.assertEqual(result['verdict'], 'fail')
            self.assertIsNone(artifact)

    def test_qualify_rejects_invalid_or_mismatched_attestation(self):
        mutations = [
            ('wrong_candidate', lambda a: a.__setitem__('candidate_sha', 'f' * 40)),
            ('wrong_oracle', lambda a: a.__setitem__('oracle_revision', '0' * 40)),
            ('unapproved_rss', lambda a: a['rss_protocol'].__setitem__('approved', False)),
            ('unsupported_tree_rss', lambda a: a['rss_protocol'].__setitem__('method', 'process-tree-rss')),
            ('different_run', lambda a: a['platforms']['macos-arm64'].__setitem__('suite_sha256', '9' * 64)),
            ('missing_suite', lambda a: a['platforms']['linux-x86_64'].pop('suite_sha256')),
            ('incomplete_proof', lambda a: a['proof_inventory'].__setitem__('complete', False)),
            ('unverified_isolation', lambda a: a['platforms']['linux-x86_64'].__setitem__('dedicated_isolation_verified', False)),
            ('unverified_no_zig', lambda a: a['platforms']['macos-arm64'].__setitem__('clean_no_zig_verified', False)),
            ('mismatched_host_sha', lambda a: a['platforms']['macos-arm64'].__setitem__('observed_host_sha256', '9' * 64)),
            ('mismatched_binary_sha', lambda a: a['platforms']['linux-x86_64'].__setitem__('blood_binary_sha256', '9' * 64)),
        ]
        for label, mutate in mutations:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                att_data = make_attestation()
                mutate(att_data)
                att = Path(tmp) / 'attestation.json'
                att.write_text(json.dumps(att_data))
                suites = [make_suite('linux-x86_64'), make_suite('macos-arm64')]
                with mock.patch.object(gate, 'validate_suite', side_effect=suites):
                    result, artifact = gate.qualify_suites(SUPPLIED, CANDIDATE_SHA, att)
                self.assertEqual(result['qualification'], 'rejected')
                self.assertEqual(result['verdict'], 'fail')
                self.assertIsNone(artifact)

    def test_verify_package_validates_embedded_qualification_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            att = root / 'attestation.json'
            att.write_text(json.dumps(make_attestation()))
            suites = [make_suite('linux-x86_64'), make_suite('macos-arm64')]
            with mock.patch.object(gate, 'validate_suite', side_effect=suites):
                result, verdict_artifact = gate.qualify_suites(SUPPLIED, CANDIDATE_SHA, att)
            self.assertEqual(result['qualification'], 'qualified')
            stage = root / 'stage'
            stage.mkdir()
            verdict_path = stage / 'qualification-verdict.json'
            verdict_path.write_text(json.dumps(verdict_artifact, indent=2, sort_keys=True) + '\n')
            expected_copy = root / 'expected-verdict.json'
            expected_copy.write_bytes(verdict_path.read_bytes())
            plat_key = {'darwin': 'macos-arm64', 'linux': 'linux-x86_64'}.get(sys.platform, 'macos-arm64')
            measured_sha = MACOS_BLOOD_SHA if plat_key == 'macos-arm64' else LINUX_BLOOD_SHA
            provenance = {
                'source_sha': CANDIDATE_SHA,
                'qualification_verdict_sha256': verify_package.digest(verdict_path.read_bytes()),
                'qualification_payload_sha256': verdict_artifact['payload_sha256'],
                'qualified_blood_binary_sha256': measured_sha,
            }
            verify_package.verify_embedded_qualification_verdict(stage, provenance, expected_verdict=expected_copy)

            # Wrong source_sha fails closed.
            bad_prov = dict(provenance, source_sha='f' * 40)
            with self.assertRaises(RuntimeError):
                verify_package.verify_embedded_qualification_verdict(stage, bad_prov)

            # Missing verdict when expected_verdict is supplied fails closed.
            empty_stage = root / 'empty-stage'
            empty_stage.mkdir()
            with self.assertRaises(RuntimeError):
                verify_package.verify_embedded_qualification_verdict(empty_stage, {'source_sha': CANDIDATE_SHA}, expected_verdict=expected_copy)

    def test_draft_attestation_fails_closed_until_operator_signs_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            draft_path = root / 'attestation-draft.json'
            verdict_path = root / 'verdict.json'
            suites = [make_suite('linux-x86_64'), make_suite('macos-arm64')]
            with mock.patch.object(gate, 'validate_suite', side_effect=suites):
                code, output = run_cli([
                    '--candidate-sha', CANDIDATE_SHA,
                    '--linux-pinned', 'lp', '--linux-generated', 'lg',
                    '--macos-pinned', 'mp', '--macos-generated', 'mg',
                    '--draft-attestation', str(draft_path),
                ])
            self.assertEqual(code, 0)
            self.assertEqual(output['qualification'], 'pending')
            self.assertTrue(draft_path.is_file())
            draft = json.loads(draft_path.read_text())
            self.assertEqual(draft['candidate_sha'], CANDIDATE_SHA)
            self.assertEqual(draft['oracle_revision'], gate.PINNED_ORACLE)
            self.assertEqual(draft['platforms']['linux-x86_64']['blood_binary_sha256'], LINUX_BLOOD_SHA)
            self.assertEqual(draft['platforms']['macos-arm64']['blood_binary_sha256'], MACOS_BLOOD_SHA)
            self.assertFalse(draft['proof_inventory']['complete'])
            self.assertFalse(draft['rss_protocol']['approved'])
            self.assertFalse(draft['platforms']['macos-arm64']['dedicated_isolation_verified'])

            # Unmodified draft must fail --qualify closed.
            suites = [make_suite('linux-x86_64'), make_suite('macos-arm64')]
            with mock.patch.object(gate, 'validate_suite', side_effect=suites):
                code, output = run_cli([
                    '--candidate-sha', CANDIDATE_SHA,
                    '--linux-pinned', 'lp', '--linux-generated', 'lg',
                    '--macos-pinned', 'mp', '--macos-generated', 'mg',
                    '--qualify', '--attestation', str(draft_path), '--emit-verdict', str(verdict_path),
                ])
            self.assertEqual(code, 1)
            self.assertEqual(output['qualification'], 'rejected')
            self.assertFalse(verdict_path.exists())

            # Once operator signs off all fields, --qualify passes and emits a verifiable verdict.
            draft['approver'] = 'maintainer@example.com'
            draft['approved_at'] = '2026-12-31T09:00:00Z'
            draft['proof_inventory']['complete'] = True
            draft['rss_protocol'] = {'approved': True, 'method': 'single-process-rss-with-proc-diagnostics'}
            for pname, hid in (('linux-x86_64', 'xeon-host-01'), ('macos-arm64', 'm4-host-01')):
                draft['platforms'][pname]['host_id'] = hid
                for flag in (
                    'host_identity_verified',
                    'dedicated_isolation_verified',
                    'local_ssd_verified',
                    'power_thermal_verified',
                    'clean_no_zig_verified',
                ):
                    draft['platforms'][pname][flag] = True
            signed_path = root / 'attestation-signed.json'
            signed_path.write_text(json.dumps(draft, indent=2, sort_keys=True) + '\n')
            suites = [make_suite('linux-x86_64'), make_suite('macos-arm64')]
            with mock.patch.object(gate, 'validate_suite', side_effect=suites):
                code, output = run_cli([
                    '--candidate-sha', CANDIDATE_SHA,
                    '--linux-pinned', 'lp', '--linux-generated', 'lg',
                    '--macos-pinned', 'mp', '--macos-generated', 'mg',
                    '--qualify', '--attestation', str(signed_path), '--emit-verdict', str(verdict_path),
                ])
            self.assertEqual(code, 0)
            self.assertEqual(output['qualification'], 'qualified')
            self.assertTrue(verdict_path.is_file())
            gate.verify_qualification_verdict(json.loads(verdict_path.read_text()), expected_candidate_sha=CANDIDATE_SHA)

    def test_draft_attestation_rejects_missing_or_failing_suite(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft_path = Path(tmp) / 'draft.json'
            suites = [
                make_suite('linux-x86_64', overrides={('generated', 'cold'): make_scenario(wall_ratio=2.25)}),
                make_suite('macos-arm64'),
            ]
            with mock.patch.object(gate, 'validate_suite', side_effect=suites):
                code, output = run_cli([
                    '--candidate-sha', CANDIDATE_SHA,
                    '--linux-pinned', 'lp', '--linux-generated', 'lg',
                    '--macos-pinned', 'mp', '--macos-generated', 'mg',
                    '--draft-attestation', str(draft_path),
                ])
            self.assertEqual(code, 1)
            self.assertEqual(output['qualification'], 'rejected')
            self.assertFalse(draft_path.exists())


if __name__ == '__main__':
    unittest.main()
