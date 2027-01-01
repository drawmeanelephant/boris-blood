import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('rollback_rehearsal', ROOT / 'scripts/rollback_rehearsal.py')
rb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rb)

v_spec = importlib.util.spec_from_file_location('verify_package', ROOT / 'scripts/verify_package.py')
vp = importlib.util.module_from_spec(v_spec)
v_spec.loader.exec_module(vp)

CANDIDATE_SHA = 'a' * 40
BINARY = b'#!/bin/sh\necho boris\n'


def make_verdict(candidate_sha=CANDIDATE_SHA):
    import benchmark_gate as gate

    def platform_result(suite_sha):
        return {
            'verdict': 'pass', 'host_id': 'test-host', 'suite_sha256': suite_sha,
            'blood_binary_sha256': vp.digest(BINARY), 'zig_binary_sha256': '3' * 64,
            'blood_toolchain': 'blood 0.0.28', 'zig_toolchain': '0.17.1',
            'observed_host_sha256': '4' * 64, 'process_diagnostics_source_sha256': '5' * 64,
            'fixture_pins': gate.TRUSTED_FIXTURE_PINS,
            'scenarios': {
                fixture: {
                    scenario: {'verdict': 'pass', 'wall_median_ratio': 1, 'rss_median_ratio': 1,
                               'wall_relative_mad': 0, 'rss_relative_mad': 0}
                    for scenario in ('cold', 'leaf', 'shared')
                } for fixture in ('pinned', 'generated')
            },
        }

    body = {
        'format': 'boris-benchmark-qualification-verdict',
        'schema_version': 1,
        'qualification': 'qualified',
        'verdict': 'pass',
        'candidate_sha': candidate_sha,
        'oracle_revision': rb.PINNED_ORACLE,
        'rss_protocol': 'single-process-rss-with-proc-diagnostics',
        'approver': 'test-operator', 'approved_at': '2026-12-31T00:00:00Z',
        'attestation_sha256': '6' * 64,
        'limits': {'wall_seconds_ratio': 2, 'peak_rss_bytes_ratio': 2, 'max_relative_mad': 0.15},
        'proof_inventory': {'proof_path': 'dist/_boris/proof', 'files': sorted(gate.PROOF_FILES)},
        'platforms': {
            'linux-x86_64': platform_result('1' * 64),
            'macos-arm64': platform_result('2' * 64),
        },
    }
    body['payload_sha256'] = vp.canonical_sha256(body)
    return body


def build_archive(archive_path, candidate_sha=CANDIDATE_SHA, release_tag=None, verdict_obj=None, dirty=False,
                  binary_bytes=BINARY):
    stage_name = f'boris-{release_tag or "rehearsal"}'
    files = {'boris': binary_bytes}
    provenance = {
        'source_sha': candidate_sha,
        'dirty_worktree': dirty,
    }
    if release_tag is not None:
        provenance['release_tag'] = release_tag
    if verdict_obj is not None:
        verdict_bytes = (json.dumps(verdict_obj, indent=2, sort_keys=True) + '\n').encode('utf-8')
        files['qualification-verdict.json'] = verdict_bytes
        provenance['qualification_verdict_sha256'] = hashlib.sha256(verdict_bytes).hexdigest()
        provenance['qualification_payload_sha256'] = verdict_obj['payload_sha256']
        plat_map = {('darwin', 'arm64'): 'macos-arm64', ('linux', 'x86_64'): 'linux-x86_64'}
        plat_key = plat_map.get((platform.system().lower(), platform.machine().lower()))
        if plat_key:
            provenance['qualified_blood_binary_sha256'] = verdict_obj['platforms'][plat_key]['blood_binary_sha256']
    provenance['files_sha256'] = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    prov_bytes = (json.dumps(provenance, indent=2, sort_keys=True) + '\n').encode('utf-8')
    with tarfile.open(archive_path, 'w:gz') as tar:
        for rel, data in [*files.items(), ('provenance.json', prov_bytes)]:
            info = tarfile.TarInfo(f'{stage_name}/{rel}')
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return hashlib.sha256(archive_path.read_bytes()).hexdigest()


class RollbackRehearsalTests(unittest.TestCase):
    def test_rejects_rehashed_verdict_without_supported_measurement_evidence(self):
        for field in ('suite_sha256', 'rss_protocol', 'wall_median_ratio', 'attestation_sha256'):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                archive = root / 'candidate.tar.gz'
                verdict = make_verdict()
                del verdict['payload_sha256']
                if field == 'suite_sha256':
                    del verdict['platforms']['linux-x86_64'][field]
                elif field == 'rss_protocol':
                    verdict[field] = 'process-tree-rss'
                elif field == 'wall_median_ratio':
                    verdict['platforms']['macos-arm64']['scenarios']['generated']['shared'][field] = 2.01
                else:
                    del verdict[field]
                verdict['payload_sha256'] = vp.canonical_sha256(verdict)
                digest = build_archive(archive, release_tag='v1', verdict_obj=verdict)
                with self.assertRaisesRegex(RuntimeError, field):
                    rb.unpack(archive, 'macos', root, CANDIDATE_SHA, digest, expected_tag='v1')

    @patch.object(vp.shutil, 'which', return_value=None)
    def test_repackaged_unmeasured_binary_rejected_before_execution(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / 'candidate.tar.gz'
            digest = build_archive(archive, release_tag='v1', verdict_obj=make_verdict(),
                                   binary_bytes=b'different build')
            with self.assertRaisesRegex(RuntimeError, 'binary digest'):
                vp.verify(archive, digest, root / 'baseline.json', expected_tag='v1')
            with self.assertRaisesRegex(RuntimeError, 'binary digest'):
                rb.unpack(archive, 'macos', root, CANDIDATE_SHA, digest)

    def test_unpack_qualified_release_tag_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / 'candidate.tar.gz'
            verdict_obj = make_verdict()
            verdict_file = root / 'verdict.json'
            verdict_file.write_text(json.dumps(verdict_obj, indent=2, sort_keys=True) + '\n')
            digest = build_archive(archive, release_tag='v1.0.0-rc1', verdict_obj=verdict_obj)

            dest = root / 'unpack'
            dest.mkdir()
            binary, provenance = rb.unpack(
                archive,
                'macos',
                dest,
                expected_source_sha=CANDIDATE_SHA,
                expected_archive_sha256=digest,
                qualification_verdict=verdict_file,
                expected_tag='v1.0.0-rc1',
            )
            self.assertTrue(binary.is_file())
            self.assertEqual(provenance['release_tag'], 'v1.0.0-rc1')
            self.assertEqual(provenance['qualification_payload_sha256'], verdict_obj['payload_sha256'])

    def test_unpack_rejects_mismatched_tag_missing_verdict_and_bad_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / 'no-verdict.tar.gz'
            digest = build_archive(archive, release_tag='v1.0.0-rc1', verdict_obj=None)
            dest = root / 'unpack'
            dest.mkdir()

            with self.assertRaisesRegex(RuntimeError, 'does not contain a qualification verdict'):
                rb.unpack(
                    archive, 'macos', dest,
                    expected_source_sha=CANDIDATE_SHA,
                    expected_archive_sha256=digest,
                    expected_tag='v1.0.0-rc1',
                )
            with self.assertRaisesRegex(ValueError, '40-hex'):
                rb.unpack(archive, 'macos', dest, expected_source_sha='short', expected_archive_sha256=digest)
            with self.assertRaisesRegex(ValueError, '64-hex'):
                rb.unpack(archive, 'macos', dest, expected_source_sha=CANDIDATE_SHA, expected_archive_sha256='short')
            with self.assertRaisesRegex(ValueError, 'archive checksum mismatch'):
                rb.unpack(archive, 'macos', dest, expected_source_sha=CANDIDATE_SHA, expected_archive_sha256='0' * 64)

    def test_unpack_uses_verified_bytes_after_path_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / 'candidate.tar.gz'
            digest = build_archive(archive)
            replacement = root / 'replacement.tar.gz'
            with tarfile.open(replacement, 'w:gz') as tar:
                info = tarfile.TarInfo('../escape')
                info.size = 3
                tar.addfile(info, io.BytesIO(b'bad'))
            replacement_bytes = replacement.read_bytes()
            real_open = tarfile.open

            def swap_then_open(*args, **kwargs):
                archive.write_bytes(replacement_bytes)
                return real_open(*args, **kwargs)

            dest = root / 'unpack'
            dest.mkdir()
            with patch.object(rb.tarfile, 'open', side_effect=swap_then_open):
                binary, _ = rb.unpack(
                    archive, 'macos', dest,
                    expected_source_sha=CANDIDATE_SHA,
                    expected_archive_sha256=digest,
                )
            self.assertEqual(archive.read_bytes(), replacement_bytes)
            self.assertEqual(binary.read_bytes(), b'#!/bin/sh\necho boris\n')

    def test_verify_oracle_revision_rejects_wrong_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'oracle'
            repo.mkdir()
            env = dict(os.environ, GIT_AUTHOR_NAME='Test', GIT_AUTHOR_EMAIL='t@example.com',
                       GIT_COMMITTER_NAME='Test', GIT_COMMITTER_EMAIL='t@example.com')
            subprocess.run(['git', 'init', '-q'], cwd=repo, check=True, env=env)
            (repo / 'README.md').write_text('oracle\n')
            subprocess.run(['git', 'add', 'README.md'], cwd=repo, check=True, env=env)
            subprocess.run(['git', 'commit', '-q', '-m', 'init'], cwd=repo, check=True, env=env)
            with self.assertRaisesRegex(ValueError, 'oracle revision mismatch'):
                rb.verify_oracle_revision(repo)


class RollbackWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = (ROOT / '.github/workflows/rollback-rehearsal.yml').read_text()

    def input_block(self, name):
        match = re.search(
            rf'(?ms)^      {re.escape(name)}:\n(.*?)(?=^      \S|\Z)',
            self.workflow,
        )
        self.assertIsNotNone(match, name)
        return match.group(1)

    def test_candidate_and_artifact_inputs_are_required_without_defaults(self):
        for name in (
            'linux_artifact_id', 'linux_artifact_sha256',
            'macos_artifact_id', 'macos_artifact_sha256',
            'expected_source_sha', 'linux_archive_sha256', 'macos_archive_sha256',
        ):
            with self.subTest(input=name):
                block = self.input_block(name)
                self.assertIn('        required: true\n', block)
                self.assertNotIn('        default:', block)

    def test_artifact_shell_has_no_embedded_fallbacks(self):
        self.assertNotRegex(self.workflow, r'ARTIFACT_(ID|SHA)="\$\{[A-Z_]+:-')
        for assignment in (
            'ARTIFACT_ID="$LINUX_ARTIFACT_ID"',
            'ARTIFACT_SHA="$LINUX_ARTIFACT_SHA256"',
            'ARTIFACT_ID="$MACOS_ARTIFACT_ID"',
            'ARTIFACT_SHA="$MACOS_ARTIFACT_SHA256"',
        ):
            self.assertIn(assignment, self.workflow)

    def test_rehearsal_cli_requires_candidate_binding(self):
        result = subprocess.run(
            ['python3', str(ROOT / 'scripts/rollback_rehearsal.py')],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn('--expected-source-sha', result.stderr)
        self.assertIn('--expected-archive-sha256', result.stderr)

    def test_unpack_requires_explicit_candidate_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TypeError):
                rb.unpack(Path(tmp) / 'missing.tar.gz', 'macos', Path(tmp))


if __name__ == '__main__':
    unittest.main()
