"""Unit and integration tests for Darwin/Linux process-event diagnostic archiving."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import benchmark_gate
import benchmark_proc_diag
import benchmark_release

PLATFORM = 'macos-arm64' if platform.system() == 'Darwin' else 'linux-x86_64'

CLEAN_COMPILER_C = r'''
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
int main(void) {
  mkdir("dist", 0755);
  FILE *f = fopen("dist/index.html", "wb");
  if (!f) return 1;
  fputs("ok\n", f);
  fclose(f);
  return 0;
}
'''

FORKING_COMPILER_C = r'''
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
int main(void) {
  pid_t child = fork();
  if (child < 0) return 2;
  if (child == 0) _exit(0);
  if (waitpid(child, NULL, 0) < 0) return 3;
  mkdir("dist", 0755);
  FILE *f = fopen("dist/index.html", "wb");
  if (!f) return 1;
  fputs("ok\n", f);
  fclose(f);
  return 0;
}
'''


def sample_record(system='Darwin', command=None):
    return {
        'qualification': 'pending',
        'diagnostic': 'observed-no-child',
        'reason': 'no fork or exec observed; diagnostic only',
        'system': system,
        'kernel': '27.4.0' if system == 'Darwin' else '6.8.0',
        'kernel_version': 'test-kernel',
        'failure_stage': 'complete',
        'command': command or ['/abs/boris', 'build', '--quiet', '--input', 'content', '--html-dir', 'dist'],
        'timeout_seconds': 120,
        'flags': 0x80000000 if system == 'Darwin' else 64,
        'exit_observed': True,
        'reaped': True,
        'cleanup_attempted': False,
        'group_kill_errno': -1,
        'cleanup_seconds': -1.0,
        'wait_status': 0,
        'maxrss_bytes': 12345678,
        'spawn_begin_to_exit_event_seconds': 0.01,
        'suspended_setup_seconds': 0.001,
        'delay_ms': 0,
    }


class ProcDiagValidationTests(unittest.TestCase):
    def test_validate_record_accepts_darwin_and_linux_and_fails_closed(self):
        for system in ('Darwin', 'Linux'):
            rec = sample_record(system=system)
            summary = benchmark_proc_diag.validate_record(
                rec, expected_system=system, expected_command=rec['command'], timeout_seconds=120,
            )
            self.assertEqual(summary['diagnostic'], 'observed-no-child')
            self.assertEqual(summary['maxrss_bytes'], rec['maxrss_bytes'])

        mutations = [
            ('qualification', 'qualified'),
            ('diagnostic', 'rejected'),
            ('diagnostic', 'unsupported'),
            ('failure_stage', 'event wait'),
            ('system', 'Linux'),
            ('kernel', ''),
            ('kernel_version', '   '),
            ('reason', ''),
            ('command', ['/abs/other']),
            ('exit_observed', False),
            ('reaped', False),
            ('cleanup_attempted', True),
            ('wait_status', 256),
            ('timeout_seconds', 60),
            ('timeout_seconds', True),
            ('flags', 0),
            ('flags', True),
            ('maxrss_bytes', 0),
            ('maxrss_bytes', True),
            ('delay_ms', -1),
            ('delay_ms', 1001),
            ('spawn_begin_to_exit_event_seconds', -0.1),
            ('spawn_begin_to_exit_event_seconds', float('nan')),
            ('suspended_setup_seconds', -1.0),
        ]
        base = sample_record(system='Darwin')
        for key, bad_value in mutations:
            broken = copy.deepcopy(base)
            broken[key] = bad_value
            with self.subTest(key=key, bad_value=bad_value), self.assertRaises(ValueError):
                benchmark_proc_diag.validate_record(
                    broken, expected_system='Darwin', expected_command=base['command'], timeout_seconds=120,
                )

    def test_validate_archive_diagnostics_rejects_missing_tampered_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp)
            metadata = {
                'observed_host': {'system': 'Linux'},
                'timeout_seconds': 120,
                'binaries': {'zig': {'path': '/abs/zig'}, 'blood': {'path': '/abs/blood'}},
                'process_diagnostics': True,
                'process_diagnostics_source_sha256': 'a' * 64,
                'process_diagnostics_sha256': {},
            }
            for scenario in ('cold', 'leaf', 'shared'):
                metadata['process_diagnostics_sha256'][scenario] = {}
                for engine in ('zig', 'blood'):
                    cmd = benchmark_release.build_command(metadata['binaries'][engine]['path'], scenario != 'cold')
                    path = archive / 'process-diagnostics' / scenario / f'{engine}.json'
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(json.dumps(sample_record(system='Linux', command=cmd)) + '\n')
                    metadata['process_diagnostics_sha256'][scenario][engine] = hashlib.sha256(path.read_bytes()).hexdigest()

            summary = benchmark_proc_diag.validate_archive_diagnostics(
                archive, metadata, benchmark_release.build_command,
            )
            self.assertEqual(summary['cold']['blood']['diagnostic'], 'observed-no-child')

            # Tamper with one record without updating its digest.
            target = archive / 'process-diagnostics/leaf/blood.json'
            original = target.read_bytes()
            target.write_bytes(original + b' ')
            with self.assertRaisesRegex(ValueError, 'record changed'):
                benchmark_proc_diag.validate_archive_diagnostics(archive, metadata, benchmark_release.build_command)
            target.write_bytes(original)

            # Replace record with a symlink.
            real_copy = archive / 'external.json'
            real_copy.write_bytes(original)
            target.unlink()
            target.symlink_to(real_copy)
            with self.assertRaisesRegex(ValueError, 'missing process diagnostic'):
                benchmark_proc_diag.validate_archive_diagnostics(archive, metadata, benchmark_release.build_command)
            target.unlink()
            target.write_bytes(original)

            # Reject bad source hash.
            bad_meta = copy.deepcopy(metadata)
            bad_meta['process_diagnostics_source_sha256'] = 'not-a-sha'
            with self.assertRaisesRegex(ValueError, 'source_sha256'):
                benchmark_proc_diag.validate_archive_diagnostics(archive, bad_meta, benchmark_release.build_command)

    def test_suite_verdict_forwards_require_proc_diagnostics_and_reports_status(self):
        scenarios = {name: {'verdict': 'pass', 'sets': [], 'retry_reason': None} for name in ('cold', 'leaf', 'shared')}
        suite_ok = {
            'fixtures': {'pinned': scenarios, 'generated': scenarios},
            'host_screen': {'status': 'unverified'},
            'process_diagnostics': {'status': 'observed-no-child', 'qualification': 'pending'},
        }
        with mock.patch.object(benchmark_gate, 'validate_suite', return_value=suite_ok) as mocked:
            report = benchmark_gate.suite_verdict(
                {'macos-arm64': {'pinned': 'a', 'generated': 'b'}}, 'a' * 40, require_proc_diagnostics=True,
            )
        mocked.assert_called_once_with(
            {'pinned': 'a', 'generated': 'b'}, 'a' * 40, 'macos-arm64', require_proc_diagnostics=True,
        )
        self.assertEqual(report['platforms']['macos-arm64']['process_diagnostics']['status'], 'observed-no-child')
        self.assertEqual(report['qualification'], 'pending')


@unittest.skipUnless(platform.system() in ('Darwin', 'Linux'), 'Darwin/Linux process-event diagnostics')
class ProcDiagCollectorIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='boris-proc-diag-int-')
        cls.tmp = Path(cls.temp.name)
        cls.clean_bin = cls.tmp / 'clean-boris'
        cls.forking_bin = cls.tmp / 'forking-boris'
        clean_src = cls.tmp / 'clean.c'
        forking_src = cls.tmp / 'forking.c'
        clean_src.write_text(CLEAN_COMPILER_C)
        forking_src.write_text(FORKING_COMPILER_C)
        subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', str(clean_src), '-o', str(cls.clean_bin)], check=True)
        subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', str(forking_src), '-o', str(cls.forking_bin)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def _make_args(self, root, zig_bin, blood_bin, collect_proc_diagnostics):
        fixture = root / 'fixture'
        (fixture / 'content').mkdir(parents=True)
        (fixture / 'content/leaf.md').write_text('leaf')
        (fixture / 'content/shared.md').write_text('shared')
        leaf = root / 'leaf.md'
        shared = root / 'shared.md'
        leaf.write_text('edited leaf')
        shared.write_text('edited shared')
        return argparse.Namespace(
            fixture=fixture, zig=zig_bin, blood=blood_bin, archive=root / 'archive',
            leaf='content/leaf.md', shared='content/shared.md',
            leaf_bytes=leaf, shared_bytes=shared,
            candidate_sha='a' * 40, oracle_revision='b' * 40,
            blood_toolchain='test', zig_toolchain='test', host_details='synthetic',
            collect_proc_diagnostics=collect_proc_diagnostics,
        )

    def _fast_fake_run(self, binary, site, incremental, log, runtime):
        (site / 'dist').mkdir(exist_ok=True)
        (site / 'dist/index.html').write_text('ok\n')
        log.mkdir(parents=True)
        (log / 'stdout').write_text('')
        (log / 'stderr').write_text('')
        result = {
            'command': benchmark_release.build_command(binary, incremental),
            'exit_code': 0, 'wall_seconds': 0.1, 'peak_rss_bytes': 1024,
            'success': True, 'timed_out': False,
            'environment': dict(benchmark_release.RUNTIME_SETTINGS),
        }
        (log / 'process.json').write_text(json.dumps(result) + '\n')
        return result

    def test_collect_and_gate_validate_real_proc_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = self._make_args(root, self.clean_bin, self.clean_bin, collect_proc_diagnostics=True)
            with mock.patch.object(benchmark_release, 'run', side_effect=self._fast_fake_run):
                benchmark_release.collect(args)
            meta = json.loads((args.archive / 'metadata.json').read_text())
            self.assertTrue(meta['process_diagnostics'])
            self.assertEqual(len(meta['process_diagnostics_source_sha256']), 64)

            report = benchmark_gate.verdict({PLATFORM: args.archive}, 'a' * 40, require_proc_diagnostics=True)
            self.assertEqual(report['qualification'], 'pending')
            self.assertEqual(report['platforms'][PLATFORM]['verdict'], 'pending')

            # Tampering with an archived diagnostic causes gate failure even without --require-proc-diagnostics.
            diag_file = args.archive / 'process-diagnostics/cold/blood.json'
            diag_file.write_text(diag_file.read_text() + '\n')
            tampered = benchmark_gate.verdict({PLATFORM: args.archive}, 'a' * 40, require_proc_diagnostics=False)
            self.assertEqual(tampered['platforms'][PLATFORM]['verdict'], 'fail')
            self.assertIn('record changed', tampered['platforms'][PLATFORM]['reason'])

    def test_gate_rejects_missing_proc_diagnostics_when_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = self._make_args(root, self.clean_bin, self.clean_bin, collect_proc_diagnostics=False)
            with mock.patch.object(benchmark_release, 'run', side_effect=self._fast_fake_run):
                benchmark_release.collect(args)
            report = benchmark_gate.verdict({PLATFORM: args.archive}, 'a' * 40, require_proc_diagnostics=True)
            self.assertEqual(report['platforms'][PLATFORM]['verdict'], 'fail')
            self.assertIn('missing required process-event diagnostics', report['platforms'][PLATFORM]['reason'])

    def test_collector_rejects_forking_binary_and_retains_diagnostic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = self._make_args(root, self.clean_bin, self.forking_bin, collect_proc_diagnostics=True)
            with mock.patch.object(benchmark_release, 'run', side_effect=self._fast_fake_run):
                with self.assertRaisesRegex(ValueError, 'fork or exec observed'):
                    benchmark_release.collect(args)
            retained = json.loads((args.archive / 'process-diagnostics/cold/blood.json').read_text())
            self.assertEqual(retained['diagnostic'], 'rejected')
            self.assertEqual(retained['reason'], 'fork or exec observed')
            status = json.loads((args.archive / 'collection-status.json').read_text())
            self.assertEqual(status['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
