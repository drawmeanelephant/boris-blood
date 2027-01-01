import base64
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('verify_package', ROOT / 'scripts/verify_package.py')
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

pkg_spec = importlib.util.spec_from_file_location('package_rehearsal', ROOT / 'scripts/package_rehearsal.py')
pkg = importlib.util.module_from_spec(pkg_spec)
pkg_spec.loader.exec_module(pkg)


class PackageVerificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.archive = self.root / 'package.tar.gz'
        self.baseline = self.root / 'baseline.json'
        self.baseline.write_text('{}')

    def tearDown(self):
        self.tmp.cleanup()

    def test_workflow_verdict_transfer(self):
        raw = b'{ "candidate_sha": "example" }\n'
        output = self.root / 'staged.json'
        cmd = [sys.executable, str(ROOT / 'scripts/stage_verdict.py'), str(output)]
        self.baseline.write_bytes(raw)
        encoded = base64.b64encode(raw).decode()
        for path, data, valid in [
            ('', encoded, True), ('baseline.json', '', True),
            ('baseline.json', encoded, False), ('', encoded + '!', False),
            (str(self.baseline), '', False),
        ]:
            with self.subTest(path=path, data=data):
                env = dict(os.environ, QUALIFICATION_VERDICT_BASE64=data, QUALIFICATION_VERDICT_PATH=path)
                result = subprocess.run(cmd, cwd=self.root, env=env, capture_output=True)
                self.assertEqual(result.returncode == 0, valid, result.stderr)
                if valid:
                    self.assertEqual(output.read_bytes(), raw)
                    output.unlink()
                else:
                    self.assertFalse(output.exists())

    def test_archive_includes_boris_and_blood_licenses_in_provenance(self):
        with patch.object(sys, 'argv', ['package_rehearsal.py', str(self.root)]), \
                patch.object(pkg, 'run'), \
                patch.object(pkg, 'subprocess') as commands:
            commands.check_output.side_effect = ['a' * 40, b'', 'blood 0.0.28']
            pkg.main()
        with tarfile.open(next(self.root.glob('*.tar.gz'))) as tar:
            top = tar.getnames()[0]
            notices = tar.extractfile(f'{top}/LICENSE').read()
            provenance = json.load(tar.extractfile(f'{top}/provenance.json'))
        self.assertEqual(provenance['files_sha256']['LICENSE'], v.digest(notices))
        self.assertIn(b'Copyright (c) 2026 draw me an elephant', notices)
        # Match the complete upstream LICENSE at the Blood revision in package.lock.
        self.assertIn(b'Copyright (c) 2026 Anomaly', notices)
        self.assertEqual(v.digest(notices[notices.rindex(b'MIT License'):]),
                         'b1fe69afe2f6fe0884efc8936dab69bbdf3a319b3828a965ee1304fbd6a60021')

    def test_tagged_packaging_requires_measured_binary_without_opt_in(self):
        gate = Mock()
        gate.verify_qualification_verdict.return_value = {
            'platforms': {'macos-arm64': {'blood_binary_sha256': v.digest(b'measured')}},
        }

        def build(args, **kwargs):
            if args[:2] == ['blood', 'build']:
                Path(args[-1]).write_bytes(b'unmeasured')

        args = ['package_rehearsal.py', str(self.root), '--release-tag', 'v1',
                '--qualification-verdict', str(self.baseline)]
        with patch.object(sys, 'argv', args), patch.dict(sys.modules, benchmark_verdict=gate), \
                patch.object(pkg, 'run', side_effect=build), \
                patch.object(pkg.platform, 'system', return_value='Darwin'), \
                patch.object(pkg.platform, 'machine', return_value='arm64'), \
                patch.object(pkg.subprocess, 'check_output', side_effect=['a' * 40, b'', 'a' * 40]):
            with self.assertRaisesRegex(SystemExit, 'binary digest'):
                pkg.main()
        self.assertFalse(list(self.root.glob('*.tar.gz')))

    def tar(self, name, content):
        with tarfile.open(self.archive, 'w:gz') as tar:
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
        return v.digest(self.archive.read_bytes())

    @patch.object(v.shutil, 'which', return_value='/opt/bin/zig')
    def test_native_zig_rejected_before_read(self, _):
        with self.assertRaisesRegex(RuntimeError, 'native PATH'):
            v.verify(self.archive, 'x', self.baseline)

    @patch.object(v.shutil, 'which', return_value=None)
    def test_modified_transfer_rejected(self, _):
        self.archive.write_bytes(b'changed')
        with self.assertRaisesRegex(RuntimeError, 'checksum mismatch'):
            v.verify(self.archive, v.digest(b'original'), self.baseline)

    @patch.object(v.shutil, 'which', return_value=None)
    def test_path_escape_rejected(self, _):
        checksum = self.tar('../escape', b'bad')
        with self.assertRaisesRegex(RuntimeError, 'unsafe archive'):
            v.verify(self.archive, checksum, self.baseline)

    @patch.object(v.shutil, 'which', return_value=None)
    def test_packaged_inventory_rejected(self, _):
        payload = json.dumps({'files_sha256': {'boris': 'incorrect'}}).encode()
        checksum = self.tar('package/provenance.json', payload)
        with self.assertRaisesRegex(RuntimeError, 'inventory mismatch'):
            v.verify(self.archive, checksum, self.baseline)

    @patch.object(v.shutil, 'which', return_value=None)
    def test_verified_bytes_survive_path_replacement(self, _):
        payload = json.dumps({'files_sha256': {'boris': 'incorrect'}}).encode()
        checksum = self.tar('package/provenance.json', payload)
        replacement = io.BytesIO()
        with tarfile.open(fileobj=replacement, mode='w:gz') as tar:
            info = tarfile.TarInfo('../escape')
            info.size = 3
            tar.addfile(info, io.BytesIO(b'bad'))
        real_open = tarfile.open

        def swap_then_open(*args, **kwargs):
            self.archive.write_bytes(replacement.getvalue())
            return real_open(*args, **kwargs)

        with patch.object(v.tarfile, 'open', side_effect=swap_then_open):
            with self.assertRaisesRegex(RuntimeError, 'inventory mismatch'):
                v.verify(self.archive, checksum, self.baseline)

    def test_release_tag_verification_checks(self):
        v.verify_release_tag({'release_tag': 'v1.0.0-rc1', 'dirty_worktree': False}, 'v1.0.0-rc1')
        with self.assertRaisesRegex(RuntimeError, 'release tag mismatch'):
            v.verify_release_tag({'release_tag': 'v1.0.0-rc2', 'dirty_worktree': False}, 'v1.0.0-rc1')
        with self.assertRaisesRegex(RuntimeError, 'clean worktree'):
            v.verify_release_tag({'release_tag': 'v1.0.0-rc1', 'dirty_worktree': True}, 'v1.0.0-rc1')
        stage = self.root / 'empty-stage'
        stage.mkdir()
        with self.assertRaisesRegex(RuntimeError, 'does not contain a qualification verdict'):
            v.verify_embedded_qualification_verdict(stage, {'source_sha': 'a' * 40}, require_embedded=True)

    def test_resolve_release_tag_in_git_repo(self):
        repo = self.root / 'repo'
        repo.mkdir()
        env = dict(os.environ, GIT_AUTHOR_NAME='Test', GIT_AUTHOR_EMAIL='t@example.com',
                   GIT_COMMITTER_NAME='Test', GIT_COMMITTER_EMAIL='t@example.com')
        subprocess.run(['git', 'init', '-q'], cwd=repo, check=True, env=env)
        (repo / 'f.txt').write_text('one\n')
        subprocess.run(['git', 'add', 'f.txt'], cwd=repo, check=True, env=env)
        subprocess.run(['git', 'commit', '-q', '-m', 'first'], cwd=repo, check=True, env=env)
        first_sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
        subprocess.run(['git', 'tag', 'v0.1.0'], cwd=repo, check=True, env=env)
        (repo / 'f.txt').write_text('two\n')
        subprocess.run(['git', 'commit', '-q', '-am', 'second'], cwd=repo, check=True, env=env)
        head_sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
        subprocess.run(['git', 'tag', '-a', 'v0.2.0-rc1', '-m', 'rc1'], cwd=repo, check=True, env=env)

        self.assertEqual(pkg.resolve_release_tag(repo, 'v0.2.0-rc1', head_sha), 'v0.2.0-rc1')
        with self.assertRaisesRegex(ValueError, 'does not exist'):
            pkg.resolve_release_tag(repo, 'v9.9.9', head_sha)
        with self.assertRaisesRegex(ValueError, first_sha):
            pkg.resolve_release_tag(repo, 'v0.1.0', head_sha)
        for bad in ('../escape', 'bad/tag', 'has space', ''):
            with self.assertRaisesRegex(ValueError, 'invalid release tag'):
                pkg.resolve_release_tag(repo, bad, head_sha)


if __name__ == '__main__':
    unittest.main()
