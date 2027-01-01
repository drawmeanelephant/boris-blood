import hashlib
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import benchmark_build
import benchmark_fixture
import benchmark_gate
import benchmark_pinned_fixture
import benchmark_release


class ProvenanceTests(unittest.TestCase):
    def test_pinned_fixture_preparation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            export = root / 'export'
            for name in ('content/includes', 'content/guides', 'themes/boris', 'static'):
                (export / name).mkdir(parents=True)
            (export / 'content/includes/identity.md').write_text('shared\n')
            (export / 'content/guides/publishing.md').write_text('{{include includes/identity.md}}\n')
            (export / 'content/other.md').write_text('{{include includes/identity.md}}\n')
            with mock.patch.object(benchmark_pinned_fixture.parity, 'verify_pin') as verify:
                first = benchmark_pinned_fixture.prepare(export, root / 'site', root / 'evidence')
                second = benchmark_pinned_fixture.prepare(export, root / 'site2', root / 'evidence2')
                self.assertEqual(first, second)
                verify.assert_called()
                edits = {n: (first['edits'][n]['path'], (root / 'evidence' / (n + '.md')).read_bytes()) for n in ('leaf', 'shared')}
                benchmark_release.validate_fixture_pin(first, benchmark_release.manifest(root / 'site'), edits)
                with self.assertRaises(ValueError):
                    benchmark_pinned_fixture.prepare(export, root / 'site', root / 'other-evidence')
                with self.assertRaises(ValueError):
                    benchmark_pinned_fixture.prepare(export, export / 'site', root / 'evidence3')
                (export / 'content/other.md').write_text('not a reference')
                with self.assertRaisesRegex(ValueError, 'not shared'):
                    benchmark_pinned_fixture.prepare(export, root / 'site3', root / 'evidence3')

    def test_exact_bytes_and_directory_structure(self):
        with tempfile.TemporaryDirectory() as tmp:
            left, right = Path(tmp) / 'left', Path(tmp) / 'right'
            left.mkdir()
            right.mkdir()
            (left / 'x').write_bytes(b'aaa')
            (right / 'x').write_bytes(b'bbb')
            with mock.patch.object(benchmark_release, 'digest', return_value='same'):
                self.assertFalse(benchmark_release.trees_equal(left, right))
            (right / 'x').write_bytes(b'aaa')
            self.assertTrue(benchmark_release.trees_equal(left, right))
            (left / 'empty').mkdir()
            self.assertFalse(benchmark_release.trees_equal(left, right))
            (right / 'link').symlink_to(right / 'x')
            with self.assertRaises(ValueError):
                benchmark_release.trees_equal(left, right)

    def test_git_revision_and_dirty_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            def git(*args):
                return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.PIPE, text=True).strip()
            git('init', '-q')
            git('config', 'user.email', 'test@example.invalid')
            git('config', 'user.name', 'Test')
            (root / 'file').write_text('original')
            git('add', 'file')
            git('commit', '-qm', 'fixture')
            revision = git('rev-parse', 'HEAD')
            self.assertEqual(benchmark_release.clean_revision(root, revision), revision)
            with self.assertRaisesRegex(ValueError, 'revision mismatch'):
                benchmark_release.clean_revision(root, '0' * 40)
            (root / 'file').write_text('changed')
            with self.assertRaisesRegex(ValueError, 'not clean'):
                benchmark_release.clean_revision(root, revision)

    def test_checkout_with_gitlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            revision = 'a' * 40
            results = [str(root), revision, '', '160000 commit ' + 'b' * 40 + '\tmodule']
            with mock.patch.object(benchmark_release.subprocess, 'check_output', side_effect=results):
                with self.assertRaisesRegex(ValueError, 'submodules'):
                    benchmark_release.clean_revision(root, revision)

    def test_boris_proof_inventory_rejects_missing_files(self):
        inventory = {name: {'bytes': 1} for name in benchmark_release.PROOF_FILES}
        benchmark_release.verify_proof_inventory(inventory)
        del inventory['proof-pack.json']
        with self.assertRaisesRegex(ValueError, 'proof-pack.json'):
            benchmark_release.verify_proof_inventory(inventory)

    def test_boris_proof_inventory_rejects_empty_files(self):
        for name in benchmark_release.PROOF_FILES:
            inventory = {key: {'bytes': 1} for key in benchmark_release.PROOF_FILES}
            for entry in ({'bytes': 0}, {'bytes': True}, {}, None):
                inventory[name] = entry
                with self.subTest(name=name, entry=entry), self.assertRaisesRegex(ValueError, name):
                    benchmark_release.verify_proof_inventory(inventory)

    def test_host_screen_never_approves_unverified_host(self):
        m2 = {'system': 'Darwin', 'machine': 'arm64', 'cpu': 'Apple M2', 'ram_bytes': 16 * 1024 ** 3}
        self.assertEqual(benchmark_release.screen_host(m2)['status'], 'unverified')
        self.assertEqual(benchmark_release.screen_host({**m2, 'cpu': 'Apple M4'})['status'], 'unverified')
        self.assertEqual(benchmark_release.screen_host({**m2, 'cpu': 'Apple M3'})['status'], 'unverified')
        self.assertEqual(benchmark_release.screen_host({**m2, 'cpu': 'Apple M4', 'ram_bytes': 8 * 1024 ** 3})['status'], 'unverified')
        linux = {'system': 'Linux', 'machine': 'x86_64', 'cpu': 'Intel Xeon', 'ram_bytes': None}
        self.assertEqual(benchmark_release.screen_host(linux)['status'], 'unverified')
        self.assertEqual(benchmark_release.screen_host({**linux, 'cpu': 'AMD Ryzen'})['status'], 'unverified')
        self.assertEqual(benchmark_release.screen_host({**linux, 'physical_cores_allocated': 3})['status'], 'unverified')
        self.assertEqual(benchmark_release.screen_host({**linux, 'physical_cores_allocated': 4})['status'], 'unverified')
        self.assertEqual(benchmark_release.screen_host({**linux, 'machine': 'arm64'})['status'], 'ineligible')
        self.assertEqual(benchmark_release.screen_host({**m2, 'machine': 'x86_64'})['status'], 'ineligible')

    def test_build_record_binds_source_command_and_binary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo = root / 'repo'
            repo.mkdir()
            def git(*args):
                return subprocess.check_output(['git', '-C', str(repo), *args], stderr=subprocess.PIPE, text=True).strip()
            git('init', '-q')
            git('config', 'user.email', 'test@example.invalid')
            git('config', 'user.name', 'Test')
            (repo / 'source').write_text('source data')
            git('add', 'source')
            git('commit', '-qm', 'fixture')
            revision = git('rev-parse', 'HEAD')
            archive = root / 'build'
            command = [sys.executable, '-c', 'from pathlib import Path; Path("built").write_bytes(Path("source").read_bytes())']
            record = benchmark_build.build(repo, revision, 'built', archive, command)
            self.assertEqual(record['argv'][1:], command[1:])
            self.assertEqual(benchmark_build.verify(archive, revision, archive / 'artifact', repo), record)
            self.assertFalse((repo / 'built').exists())
            (archive / 'artifact').write_bytes(b'tampered')
            with self.assertRaisesRegex(ValueError, 'provenance mismatch'):
                benchmark_build.verify(archive, revision, archive / 'artifact')

    def test_fixture_is_deterministic_and_has_shared_include(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = benchmark_fixture.generate(root / 'a', root / 'ae')
            second = benchmark_fixture.generate(root / 'b', root / 'be')
            self.assertEqual(benchmark_release.digest(root / 'ae/fixture.json'), benchmark_gate.TRUSTED_FIXTURE_PINS['generated'])
            self.assertEqual(first, second)
            self.assertEqual(hashlib.sha256((root / 'ae/fixture.json').read_bytes()).hexdigest(),
                'c56b67fc75b22fe27b6d5de5962b7ef4a303716a8601e9bba14837c883ee1b32')
            edits = {'leaf': ('content/p0001.md', (root / 'ae/leaf.md').read_bytes()),
                     'shared': ('content/includes/shared.md', (root / 'ae/shared.md').read_bytes())}
            benchmark_release.validate_fixture_pin(first, benchmark_release.manifest(root / 'a'), edits)
            edits['leaf'] = (edits['leaf'][0], b'tampered')
            with self.assertRaisesRegex(ValueError, 'edits do not match'):
                benchmark_release.validate_fixture_pin(first, benchmark_release.manifest(root / 'a'), edits)
            self.assertEqual(first['pages'], 1999)
            self.assertEqual(len(list((root / 'a/content').glob('*.md'))), 1999)
            self.assertIn(b'{{include includes/shared.md}}', (root / 'a/content/p0001.md').read_bytes())
            self.assertIn(b'{{include includes/shared.md}}', (root / 'a/content/p1999.md').read_bytes())
            with self.assertRaises(ValueError):
                benchmark_fixture.generate(root / 'a', root / 'ae')


if __name__ == '__main__':
    unittest.main()
