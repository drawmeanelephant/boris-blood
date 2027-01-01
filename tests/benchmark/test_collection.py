import argparse
import hashlib
import importlib.util
import json
import platform
import shutil
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import benchmark_gate
import benchmark_release

PLATFORM = 'macos-arm64' if platform.system() == 'Darwin' else 'linux-x86_64'
OTHER_PLATFORM = 'linux-x86_64' if PLATFORM == 'macos-arm64' else 'macos-arm64'


class CollectionTests(unittest.TestCase):
    def test_rejects_input_mutations_after_each_build_stage(self):
        for target_stage, filename in (('prime', 'content/leaf'), ('measured', 'stray.txt'), ('clean', 'content/shared')):
            with self.subTest(stage=target_stage), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                fixture = root / 'fixture'
                (fixture / 'content').mkdir(parents=True)
                (fixture / 'content/leaf').write_text('leaf')
                (fixture / 'content/shared').write_text('shared')
                replacement = root / 'edit'; replacement.write_text('edit')
                binary = root / 'fake'; binary.write_text('binary')
                args = argparse.Namespace(fixture=fixture, zig=binary, blood=binary, archive=root / 'archive',
                    leaf='content/leaf', shared='content/shared', leaf_bytes=replacement, shared_bytes=replacement,
                    candidate_sha='candidate', oracle_revision='oracle', blood_toolchain='test', zig_toolchain='test', host_details='test')
                def fake_run(binary, site, incremental, log, runtime):
                    (site / 'dist').mkdir(exist_ok=True)
                    (site / 'dist/index').write_text('same')
                    log.mkdir(parents=True)
                    (log / 'stdout').write_text('')
                    (log / 'stderr').write_text('raw diagnostic')
                    result = {'command': [], 'exit_code': 0, 'wall_seconds': 1.0, 'peak_rss_bytes': 100, 'success': True, 'timed_out': False}
                    (log / 'process.json').write_text(json.dumps(result))
                    if log.name == target_stage and ('leaf' in log.parts or target_stage == 'measured'):
                        (site / filename).write_text('mutated')
                    return result
                with mock.patch.object(benchmark_release, 'run', side_effect=fake_run), self.assertRaisesRegex(ValueError, target_stage + ': input tree changed'):
                    benchmark_release.collect(args)
                logs = list((args.archive / 'cold').rglob('input-differences.json')) if target_stage == 'measured' else list((args.archive / 'leaf').rglob('input-differences.json'))
                self.assertEqual(len(logs), 1)
                self.assertIn(filename, json.loads(logs[0].read_text()))
                self.assertEqual((logs[0].parent / 'stderr').read_text(), 'raw diagnostic')
                self.assertEqual(json.loads((args.archive / 'collection-status.json').read_text())['status'], 'failed')

    def test_external_proof_cannot_hide_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = root / 'fixture'; (fixture / 'content').mkdir(parents=True)
            (fixture / 'content/leaf').write_text('leaf'); (fixture / 'content/shared').write_text('shared')
            replacement = root / 'edit'; replacement.write_text('edit')
            binary = root / 'fake'; binary.write_text('binary')
            args = argparse.Namespace(fixture=fixture, zig=binary, blood=binary, archive=root / 'archive',
                leaf='content/leaf', shared='content/shared', leaf_bytes=replacement, shared_bytes=replacement,
                candidate_sha='candidate', oracle_revision='oracle', blood_toolchain='test', zig_toolchain='test',
                host_details='test', proof_path='content')
            with self.assertRaisesRegex(ValueError, 'overlaps fixture input'):
                benchmark_release.collect(args)
            self.assertFalse(args.archive.exists())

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
            binary.write_text('#!/usr/bin/env python3\nfrom pathlib import Path\nimport shutil\np=Path("dist")\nshutil.rmtree(p, ignore_errors=True)\nshutil.copytree("content", p)\nproof=p / "_boris/proof"\nproof.mkdir(parents=True)\nfor name in ("artifacts.json", "checks.json", "claims.json", "touches.json", "proof-pack.json", "index.html"): (proof / name).write_text(name)\n')
            binary.chmod(0o755)
            args = argparse.Namespace(fixture=fixture, zig=binary, blood=binary,
                archive=root / 'archive', leaf='content/leaf.md', shared='content/includes/shared.md',
                leaf_bytes=leaf, shared_bytes=shared, candidate_sha='candidate', oracle_revision='oracle',
                blood_toolchain='test', zig_toolchain='test', host_details='synthetic', proof_path='dist/_boris/proof', require_boris_proof=True)
            expected = root / 'expected.json'
            expected.write_text('{}')
            args.expected_input_manifest = expected
            with self.assertRaisesRegex(ValueError, 'pinned input manifest'):
                benchmark_release.collect(args)
            args.expected_input_manifest = None
            pin = root / 'fixture-pin.json'
            pin.write_text(json.dumps({'input_manifest': benchmark_release.manifest(fixture), 'edits': {
                'leaf': {'path': args.leaf, 'sha256': hashlib.sha256(leaf.read_bytes()).hexdigest()},
                'shared': {'path': args.shared, 'sha256': hashlib.sha256(shared.read_bytes()).hexdigest()}}}))
            args.expected_fixture = pin
            scratch = root / 'alternate scratch'
            scratch.mkdir()
            # Exercise the real process and RSS parser, but keep host noise out
            # of the synthetic baseline. Explicit ratio cases follow below.
            run_process = benchmark_release.run

            def stable_run(binary, root, incremental, log, runtime):
                result = run_process(binary, root, incremental, log, runtime)
                self.assertGreater(result['wall_seconds'], 0)
                self.assertGreater(result['peak_rss_bytes'], 0)
                result.update(wall_seconds=1.0, peak_rss_bytes=1024)
                (log / 'process.json').write_text(json.dumps(result, indent=2) + '\n')
                return result

            with mock.patch.object(benchmark_release, 'run', stable_run), mock.patch.object(
                    tempfile, 'tempdir', str(scratch)), mock.patch.object(
                    benchmark_release.benchmark_filesystem, 'observe', wraps=benchmark_release.benchmark_filesystem.observe) as observe:
                results = benchmark_release.collect(args)
            self.assertEqual(observe.call_args.args[0].parent, scratch)
            self.assertNotIn(str(scratch), (args.archive / 'metadata.json').read_text())
            self.assertEqual(set(results), {'cold', 'leaf', 'shared'})
            samples = json.loads((args.archive / 'shared/set-01/samples.json').read_text())
            self.assertEqual(len(samples), 10)
            self.assertEqual([m['engine'] for m in samples[1]], ['blood', 'zig'])
            self.assertTrue((args.archive / 'shared/set-01/pair-01/zig/clean-manifest.json').exists())
            self.assertEqual(json.loads((args.archive / 'metadata.json').read_text())['mode'], 'rehearsal')
            gate = benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')
            self.assertEqual(gate['verdict'], 'pending')
            scenario = args.archive / 'leaf'
            sample_path = scenario / 'set-01/samples.json'
            verdict_path = scenario / 'verdict.json'
            originals = {p: p.read_bytes() for p in [sample_path, verdict_path]}
            processes = [scenario / f'set-01/pair-{i:02d}/{engine}/measured/process.json'
                         for i in range(1, 11) for engine in ('zig', 'blood')]
            originals.update({p: p.read_bytes() for p in processes})
            from benchmark_budget import evaluate_attempts
            for metric, ratios, expected_state in (
                ('wall_seconds', [2.1] * 10, 'fail'),
                ('peak_rss_bytes', [2.1] * 10, 'fail'),
                ('wall_seconds', [1.0, 1.8] * 5, 'inconclusive'),
            ):
                samples = json.loads(originals[sample_path])
                for i, pair in enumerate(samples):
                    for item in pair:
                        value = (1.0 if item['engine'] == 'zig' else ratios[i]) if metric == 'wall_seconds' else (100 if item['engine'] == 'zig' else int(100 * ratios[i]))
                        item['wall_seconds'] = value if metric == 'wall_seconds' else 1.0
                        item['peak_rss_bytes'] = value if metric == 'peak_rss_bytes' else 100
                        process_path = scenario / f'set-01/pair-{i+1:02d}/{item["engine"]}/measured/process.json'
                        process = json.loads(originals[process_path])
                        process['wall_seconds'] = item['wall_seconds']
                        process['peak_rss_bytes'] = item['peak_rss_bytes']
                        process_path.write_text(json.dumps(process))
                sample_path.write_text(json.dumps(samples))
                verdict_path.write_text(json.dumps(evaluate_attempts([samples])))
                report = benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')
                self.assertEqual(report['verdict'], expected_state)
                self.assertEqual(report['platforms'][PLATFORM]['scenarios']['leaf']['verdict'], expected_state)
                self.assertEqual(report['qualification'], 'pending')
                for p, data in originals.items(): p.write_bytes(data)
            samples = json.loads(originals[sample_path])
            samples[0][0]['wall_seconds'] = 0
            sample_path.write_text(json.dumps(samples))
            process_path = scenario / 'set-01/pair-01/zig/measured/process.json'
            process = json.loads(originals[process_path])
            process['wall_seconds'] = 0
            process_path.write_text(json.dumps(process))
            self.assertEqual(benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')['verdict'], 'fail')
            for p, data in originals.items(): p.write_bytes(data)
            second = root / 'generated-archive'
            shutil.copytree(args.archive, second)
            second_pin = second / 'fixture-pin.json'
            second_pin.write_text(second_pin.read_text() + '\n')
            metadata_file = second / 'metadata.json'
            metadata = json.loads(metadata_file.read_text())
            metadata['fixture_pin_sha256'] = benchmark_release.digest(second_pin)
            metadata_file.write_text(json.dumps(metadata))
            trusted = {'pinned': benchmark_release.digest(args.archive / 'fixture-pin.json'),
                       'generated': benchmark_release.digest(second_pin)}
            suite = {'pinned': args.archive, 'generated': second}
            build = {engine: {key: 'same' for key in ('source_revision', 'source_tree', 'source_tar_sha256', 'argv', 'build_tool_sha256', 'tool_version', 'environment', 'artifact_path', 'artifact_sha256')} for engine in ('zig', 'blood')}
            with mock.patch.object(benchmark_gate, 'TRUSTED_FIXTURE_PINS', trusted), mock.patch.object(benchmark_gate, 'PINNED_ORACLE', 'oracle'), mock.patch.object(benchmark_gate, 'suite_build_records', return_value=build):
                def suite_digest():
                    return benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)['provenance']['suite_sha256']

                original_digest = suite_digest()
                log = second / 'cold/set-01/pair-01/blood/measured/stdout'
                original_log = log.read_bytes()
                log.write_bytes(original_log + b'changed')
                self.assertNotEqual(suite_digest(), original_digest)
                log.write_bytes(original_log)
                self.assertEqual(suite_digest(), original_digest)
                original_env_meta = metadata_file.read_text()
                metadata_file.write_text(json.dumps(dict(metadata, rss_method='process-tree-rss')))
                with self.assertRaisesRegex(ValueError, 'RSS method'):
                    benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                metadata_file.write_text(original_env_meta)
                for env in (None, {'LC_ALL': 'not-C'}):
                    altered = json.loads(original_env_meta)
                    if env is None: altered.pop('runtime_environment')
                    else: altered['runtime_environment'] = env
                    metadata_file.write_text(json.dumps(altered))
                    with self.assertRaisesRegex(ValueError, 'runtime environment'):
                        benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                metadata_file.write_text(original_env_meta)
                process_file = second / 'leaf/set-01/warmup/zig/prime/process.json'
                original_process = process_file.read_text()
                for missing in (True, False):
                    altered_process = json.loads(original_process)
                    if missing: altered_process.pop('environment')
                    else: altered_process['environment']['TZ'] = 'different'
                    process_file.write_text(json.dumps(altered_process))
                    with self.assertRaisesRegex(ValueError, 'runtime environment mismatch'):
                        benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                for bad_cmd in (
                    [metadata['binaries']['zig']['path'], 'build', '--quiet', '--input', 'content', '--html-dir', 'dist'],
                    ['/wrong/binary', 'build', '--quiet', '--input', 'content', '--html-dir', 'dist', '--incremental'],
                    None,
                ):
                    altered_process = json.loads(original_process)
                    if bad_cmd is None: altered_process.pop('command')
                    else: altered_process['command'] = bad_cmd
                    process_file.write_text(json.dumps(altered_process))
                    with self.assertRaisesRegex(ValueError, 'process command mismatch'):
                        benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                for field, bad_val, msg in (
                    ('wall_seconds', 0, 'invalid process wall_seconds'),
                    ('wall_seconds', 121.0, 'invalid process wall_seconds'),
                    ('wall_seconds', True, 'invalid process wall_seconds'),
                    ('peak_rss_bytes', 0, 'invalid process peak_rss_bytes'),
                    ('peak_rss_bytes', 1024.5, 'invalid process peak_rss_bytes'),
                    ('peak_rss_bytes', None, 'invalid process peak_rss_bytes'),
                ):
                    altered_process = json.loads(original_process)
                    altered_process[field] = bad_val
                    process_file.write_text(json.dumps(altered_process))
                    with self.assertRaisesRegex(ValueError, msg):
                        benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                process_file.write_text(original_process)
                cold_process = second / 'cold/set-01/warmup/blood/measured/process.json'
                original_cold = cold_process.read_text()
                altered_cold = json.loads(original_cold)
                altered_cold['command'].append('--incremental')
                cold_process.write_text(json.dumps(altered_cold))
                with self.assertRaisesRegex(ValueError, 'process command mismatch'):
                    benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                cold_process.write_text(original_cold)
                changed_build = {engine: dict(row) for engine, row in build.items()}
                changed_build['zig']['source_tree'] = 'different'
                with mock.patch.object(benchmark_gate, 'suite_build_records', side_effect=[build, changed_build]), self.assertRaisesRegex(ValueError, 'build records differ'):
                    benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                self.assertEqual(benchmark_gate.suite_verdict({PLATFORM: suite, OTHER_PLATFORM: suite}, 'candidate')['verdict'], 'fail')
                with mock.patch.object(benchmark_gate, 'validate_platform'), mock.patch.object(benchmark_gate, 'screen_host', return_value={'status': 'unverified', 'reasons': []}):
                    self.assertEqual(benchmark_gate.suite_verdict({PLATFORM: suite, OTHER_PLATFORM: suite}, 'candidate')['verdict'], 'pending')
                post = second / 'leaf/set-01/warmup/zig/prime/post-input-manifest.json'
                post_original = post.read_bytes()
                post.write_text('{}')
                with self.assertRaisesRegex(ValueError, 'post-build input mismatch'):
                    benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                post.write_bytes(post_original)
                meta_files = [args.archive / 'metadata.json', metadata_file]
                saved_metadata = [p.read_text() for p in meta_files]
                for p, raw in zip(meta_files, saved_metadata):
                    altered = json.loads(raw)
                    altered['observed_host']['build_filesystem'] = {'filesystem': None, 'local': None, 'rotational': True}
                    altered['observed_host']['power'] = {'power_source': 'ac', 'low_power_mode': False, 'cpu_governors': None}
                    altered['host_screen'] = {'status': 'unverified', 'reasons': []}
                    p.write_text(json.dumps(altered))
                self.assertEqual(benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)['host_screen']['status'], 'unverified')
                altered['observed_host']['build_filesystem']['rotational'] = False
                metadata_file.write_text(json.dumps(altered))
                with self.assertRaisesRegex(ValueError, 'fixture archives disagree on observed_host'):
                    benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                for p, raw in zip(meta_files, saved_metadata):
                    altered = json.loads(raw)
                    altered['observed_host']['power'] = {'power_source': 'battery', 'low_power_mode': False, 'cpu_governors': None}
                    altered['host_screen'] = {'status': 'unverified', 'reasons': []}
                    p.write_text(json.dumps(altered))
                with mock.patch.object(benchmark_gate, 'validate_platform'):
                    report = benchmark_gate.suite_verdict({PLATFORM: suite, OTHER_PLATFORM: suite}, 'candidate')
                self.assertEqual(report['verdict'], 'fail')
                self.assertEqual(report['platforms'][PLATFORM]['host_screen']['status'], 'ineligible')
                for p, raw in zip(meta_files, saved_metadata): p.write_text(raw)
                original_meta = metadata_file.read_text()
                for change in ({'require_boris_proof': False}, {'proof_path': None}):
                    altered = json.loads(original_meta)
                    altered.update(change)
                    metadata_file.write_text(json.dumps(altered))
                    with self.assertRaisesRegex(ValueError, 'requires complete Boris proof'):
                        benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                generic = json.loads(original_meta)
                generic.update(require_boris_proof=False, proof_path=None)
                metadata_file.write_text(json.dumps(generic))
                self.assertEqual(benchmark_gate.verdict({PLATFORM: second}, 'candidate')['verdict'], 'pending')
                metadata_file.write_text(original_meta)
                for scenario, pair in (('cold', 'warmup'), ('leaf', 'pair-01')):
                    logs = [second / scenario / 'set-01' / pair / engine for engine in ('zig', 'blood')]
                    saved = {}
                    for log in logs:
                        proof_file = log / 'proof-bytes/checks.json'
                        proof_manifest = log / 'proof-manifest.json'
                        saved[proof_file], saved[proof_manifest] = proof_file.read_bytes(), proof_manifest.read_bytes()
                        proof_file.write_text('detached but matching')
                        proof_manifest.write_text(json.dumps(benchmark_release.manifest(log / 'proof-bytes')))
                    with self.assertRaisesRegex(ValueError, 'detached from output'):
                        benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                    for path, data in saved.items(): path.write_bytes(data)
                logs = [second / 'shared/set-01/warmup' / engine for engine in ('zig', 'blood')]
                saved = {}
                for log in logs:
                    proof_file = log / 'clean-proof-bytes/checks.json'
                    proof_manifest = log / 'clean-proof-manifest.json'
                    saved[proof_file], saved[proof_manifest] = proof_file.read_bytes(), proof_manifest.read_bytes()
                    proof_file.write_text('detached clean proof')
                    proof_manifest.write_text(json.dumps(benchmark_release.manifest(log / 'clean-proof-bytes')))
                with self.assertRaisesRegex(ValueError, 'clean proof mismatch'):
                    benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                for path, data in saved.items(): path.write_bytes(data)
                proof_dir = second / 'shared/set-01/warmup/zig/proof-bytes'
                shutil.rmtree(proof_dir)
                with self.assertRaises((ValueError, OSError)):
                    benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                proof_dir.mkdir()
                with self.assertRaises(ValueError):
                    benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                shutil.copytree(args.archive / 'shared/set-01/warmup/zig/proof-bytes', proof_dir, dirs_exist_ok=True)
                for invalid in ({'pinned': args.archive}, {'pinned': second, 'generated': args.archive},
                                {'pinned': args.archive, 'generated': args.archive},
                                {**suite, 'extra': second}):
                    with self.assertRaises((ValueError, OSError)):
                        benchmark_gate.validate_suite(invalid, 'candidate', PLATFORM)
                with self.assertRaises(ValueError):
                    benchmark_gate.validate_suite(suite, 'different', PLATFORM)
                original = metadata_file.read_text()
                for mutate in (lambda m: m['binaries']['blood'].update(sha256='different'),
                               lambda m: m.update(host_details='different'),
                               lambda m: m.update(oracle_revision='different')):
                    changed = json.loads(original)
                    mutate(changed)
                    metadata_file.write_text(json.dumps(changed))
                    with self.assertRaises(ValueError):
                        benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                metadata_file.write_text(original)
                edit = second / 'edit-bytes/shared'
                edit.write_text('substituted')
                with self.assertRaises(ValueError):
                    benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                edit.write_text('edited shared')
                (second / 'leaf').rename(second / 'swap')
                (second / 'shared').rename(second / 'leaf')
                (second / 'swap').rename(second / 'shared')
                with self.assertRaisesRegex(ValueError, 'scenario input'):
                    benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
                (second / 'leaf').rename(second / 'swap')
                (second / 'shared').rename(second / 'leaf')
                (second / 'swap').rename(second / 'shared')
                shutil.rmtree(second / 'shared')
                with self.assertRaises((ValueError, OSError)):
                    benchmark_gate.validate_suite(suite, 'candidate', PLATFORM)
            self.assertEqual(benchmark_gate.verdict({OTHER_PLATFORM: args.archive}, 'candidate')['verdict'], 'fail')
            self.assertEqual(benchmark_gate.verdict({PLATFORM: args.archive}, 'wrong')['verdict'], 'fail')
            archived_pin = args.archive / 'fixture-pin.json'
            saved_pin = archived_pin.read_bytes()
            archived_pin.write_bytes(b'tampered')
            self.assertEqual(benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')['verdict'], 'fail')
            archived_pin.write_bytes(saved_pin)
            archived_input = args.archive / 'input-bytes/content/leaf.md'
            saved_input = archived_input.read_bytes()
            archived_input.write_bytes(b'tampered')
            self.assertEqual(benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')['verdict'], 'fail')
            archived_input.write_bytes(saved_input)
            archived_edit = args.archive / 'edit-bytes/leaf'
            saved_edit = archived_edit.read_bytes()
            archived_edit.write_bytes(b'tampered')
            self.assertEqual(benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')['verdict'], 'fail')
            archived_edit.write_bytes(saved_edit)
            metadata_path = args.archive / 'metadata.json'
            metadata = json.loads(metadata_path.read_text())
            metadata['build_records'] = True
            metadata['build_record_sha256'] = {}
            for engine, revision in (('zig', 'oracle'), ('blood', 'candidate')):
                build = args.archive / 'builds' / engine
                build.mkdir(parents=True)
                (build / 'source.tar').write_bytes(b'synthetic source')
                (build / 'artifact').write_bytes(binary.read_bytes())
                for name in ('stdout', 'stderr'):
                    (build / name).write_text('')
                (build / 'exit-code').write_text('0\n')
                record = {'mode': 'rehearsal', 'source_revision': revision, 'exit_code': 0,
                    'argv': ['compiler', '--release'],
                    'source_tar_sha256': hashlib.sha256(b'synthetic source').hexdigest(),
                    'artifact_sha256': hashlib.sha256(binary.read_bytes()).hexdigest()}
                record_path = build / 'build.json'
                record_path.write_text(json.dumps(record))
                metadata['build_record_sha256'][engine] = hashlib.sha256(record_path.read_bytes()).hexdigest()
            metadata_path.write_text(json.dumps(metadata))
            self.assertEqual(benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')['verdict'], 'pending')
            record_path.write_text(record_path.read_text() + ' ')
            self.assertEqual(benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')['verdict'], 'fail')
            record_path.write_text(record_path.read_text().rstrip())
            proof = args.archive / 'cold/set-01/pair-01/zig/proof-bytes/claims.json'
            proof_data = proof.read_bytes()
            proof.write_bytes(b'tampered')
            self.assertEqual(benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')['verdict'], 'fail')
            proof.write_bytes(proof_data)
            archived = args.archive / 'cold/set-01/pair-01/zig/output-bytes/leaf.md'
            original = archived.read_bytes()
            archived.write_bytes(b'tampered')
            self.assertEqual(benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')['verdict'], 'fail')
            archived.write_bytes(original)
            (args.archive / 'cold/set-01/pair-01/zig/measured/stdout').unlink()
            self.assertEqual(benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')['verdict'], 'fail')

    def test_noisy_scenario_retries_entire_set(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixture = root / 'fixture'
            (fixture / 'content').mkdir(parents=True)
            (fixture / 'content/leaf').write_text('leaf')
            (fixture / 'content/shared').write_text('shared')
            replacement = root / 'replacement'
            replacement.write_text('changed')
            zig, blood = root / 'zig', root / 'blood'
            zig.write_text('zig')
            blood.write_text('blood')
            zig, blood = zig.resolve(), blood.resolve()
            reasons = []
            args = argparse.Namespace(fixture=fixture, zig=zig, blood=blood, archive=root / 'archive',
                leaf='content/leaf', shared='content/shared', leaf_bytes=replacement, shared_bytes=replacement,
                candidate_sha='candidate', oracle_revision='oracle', blood_toolchain='test', zig_toolchain='test',
                host_details='synthetic', retry=lambda scenario: reasons.append(scenario) or 'load investigated')

            def fake_run(binary, site, incremental, log, runtime):
                output = site / 'dist'
                output.mkdir(exist_ok=True)
                (output / 'index').write_text('same')
                pair = next((part for part in log.parts if part.startswith('pair-')), 'pair-01')
                odd = int(pair[5:]) % 2
                wall = (1.0 if odd else 1.8) if binary == blood and 'set-01' in log.parts else (1.2 if binary == blood else 1.0)
                result = {'command': [], 'exit_code': 0, 'wall_seconds': wall,
                          'peak_rss_bytes': 100, 'success': True, 'timed_out': False}
                log.mkdir(parents=True)
                (log / 'stdout').write_text('')
                (log / 'stderr').write_text('')
                (log / 'process.json').write_text(json.dumps(result))
                return result

            with mock.patch.object(benchmark_release, 'run', side_effect=fake_run):
                result = benchmark_release.collect(args)
            self.assertEqual(reasons, ['cold', 'leaf', 'shared'])
            self.assertEqual(result['cold']['verdict'], 'pass')
            self.assertEqual(len(result['cold']['sets']), 2)
            for attempt in ('set-01', 'set-02'):
                self.assertEqual(len(json.loads((args.archive / 'cold' / attempt / 'samples.json').read_text())), 10)
            self.assertEqual(benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')['verdict'], 'pending')

    def test_proof_mismatch_rejects_warmup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixture = root / 'fixture'
            (fixture / 'content').mkdir(parents=True)
            (fixture / 'content/leaf.md').write_text('leaf')
            (fixture / 'content/shared.md').write_text('shared')
            replacement = root / 'replacement'
            replacement.write_text('changed')
            binaries = []
            for name in ('zig', 'blood'):
                binary = root / name
                binary.write_text('#!/usr/bin/env python3\nfrom pathlib import Path\nPath("dist").mkdir(exist_ok=True)\nPath("dist/index").write_text("same")\nPath("proof").mkdir(exist_ok=True)\nPath("proof/data").write_text(' + repr(name) + ')\n')
                binary.chmod(0o755)
                binaries.append(binary)
            args = argparse.Namespace(fixture=fixture, zig=binaries[0], blood=binaries[1],
                archive=root / 'archive', leaf='content/leaf.md', shared='content/shared.md',
                leaf_bytes=replacement, shared_bytes=replacement, candidate_sha='candidate',
                oracle_revision='oracle', blood_toolchain='test', zig_toolchain='test',
                host_details='synthetic', proof_path='proof')
            with self.assertRaisesRegex(ValueError, 'output mismatch'):
                benchmark_release.collect(args)
            status = json.loads((args.archive / 'collection-status.json').read_text())
            self.assertEqual(status['status'], 'failed')
            self.assertIn('output mismatch', status['reason'])
            self.assertEqual(status['qualification'], 'pending')
            self.assertTrue((args.archive / 'cold/set-01/warmup/zig/measured/stderr').exists())
            self.assertEqual(benchmark_gate.verdict({PLATFORM: args.archive}, 'candidate')['verdict'], 'fail')
            args.archive = root / 'interrupted'
            with mock.patch.object(benchmark_release, 'run', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                benchmark_release.collect(args)
            interrupted = json.loads((args.archive / 'collection-status.json').read_text())
            self.assertEqual(interrupted['status'], 'failed')
            self.assertIn('KeyboardInterrupt', interrupted['reason'])

    def test_archive_edit_targets_are_distinct_and_change_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'input-bytes').mkdir()
            (root / 'edit-bytes').mkdir()
            for name in ('leaf', 'shared'):
                (root / 'input-bytes' / name).write_bytes(b'original')
                (root / 'edit-bytes' / name).write_bytes(b'changed')
            entry = lambda name: {'path': name, 'sha256': hashlib.sha256(b'changed').hexdigest()}
            metadata = {'fixture_manifest': {'leaf': {}, 'shared': {}},
                        'edits': {'leaf': entry('leaf'), 'shared': entry('shared')}}
            benchmark_gate.validate_archived_edits(root, metadata)
            metadata['edits']['shared']['path'] = 'leaf'
            with self.assertRaisesRegex(ValueError, 'distinct'):
                benchmark_gate.validate_archived_edits(root, metadata)
            metadata['edits']['shared']['path'] = '../outside'
            with self.assertRaisesRegex(ValueError, 'invalid edit path'):
                benchmark_gate.validate_archived_edits(root, metadata)
            metadata['edits']['shared']['path'] = 'shared'
            (root / 'edit-bytes' / 'leaf').write_bytes(b'original')
            metadata['edits']['leaf']['sha256'] = hashlib.sha256(b'original').hexdigest()
            with self.assertRaisesRegex(ValueError, 'does not change'):
                benchmark_gate.validate_archived_edits(root, metadata)

    def test_missing_archive_is_pending_and_invalid_archive_fails(self):
        self.assertEqual(benchmark_gate.verdict({}, 'sha')['verdict'], 'pending')
        self.assertEqual(benchmark_gate.verdict({'linux-x86_64': '/no/such/archive'}, 'sha')['verdict'], 'fail')


if __name__ == '__main__':
    unittest.main()
