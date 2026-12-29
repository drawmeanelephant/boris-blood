import argparse
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import benchmark_gate
import benchmark_release


class CollectionTests(unittest.TestCase):
    def test_rehearsal_archives_and_never_qualifies(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixture = root / 'fixture'
            (fixture / 'content/includes').mkdir(parents=True)
            (fixture / 'content/leaf.md').write_text('leaf')
            (fixture / 'content/includes/shared.md').write_text('shared')
            leaf = root / 'leaf'
            shared = root / 'shared'
            leaf.write_text('edited leaf')
            shared.write_text('edited shared')
            binary = root / 'fake'
            binary.write_text('#!/usr/bin/env python3\nfrom pathlib import Path\nimport shutil\np=Path("dist")\nshutil.rmtree(p, ignore_errors=True)\nshutil.copytree("content", p)\n')
            binary.chmod(0o755)
            args = argparse.Namespace(fixture=fixture, zig=binary, blood=binary,
                archive=root / 'archive', leaf='content/leaf.md', shared='content/includes/shared.md',
                leaf_bytes=leaf, shared_bytes=shared, candidate_sha='candidate', oracle_revision='oracle',
                blood_toolchain='test', zig_toolchain='test', host_details='synthetic')
            results = benchmark_release.collect(args)
            self.assertEqual(set(results), {'cold', 'leaf', 'shared'})
            samples = json.loads((args.archive / 'shared/samples.json').read_text())
            self.assertEqual(len(samples), 10)
            self.assertEqual([m['engine'] for m in samples[1]], ['blood', 'zig'])
            self.assertTrue((args.archive / 'shared/pair-01/zig/clean-manifest.json').exists())
            self.assertEqual(json.loads((args.archive / 'metadata.json').read_text())['mode'], 'rehearsal')
            gate = benchmark_gate.verdict({'macos-arm64': args.archive}, 'candidate')
            self.assertEqual(gate['verdict'], 'pending')
            self.assertEqual(benchmark_gate.verdict({'macos-arm64': args.archive}, 'wrong')['verdict'], 'fail')

    def test_missing_archive_is_pending_and_invalid_archive_fails(self):
        self.assertEqual(benchmark_gate.verdict({}, 'sha')['verdict'], 'pending')
        self.assertEqual(benchmark_gate.verdict({'linux-x86_64': '/no/such/archive'}, 'sha')['verdict'], 'fail')


if __name__ == '__main__':
    unittest.main()
