"""Report release qualification status; rehearsal archives cannot qualify."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path
import sys

from benchmark_budget import evaluate_attempts
from benchmark_build import verify
import benchmark_proc_diag
from benchmark_release import RUNTIME_SETTINGS, build_command, digest, manifest, screen_host, trees_equal, validate_fixture_pin, verify_proof_inventory

TRUSTED_FIXTURE_PINS = {
    'pinned': '90caeb0aa842c07b4a009bf32522d845b7b1d336101426a19b8b96730c3a7194',
    'generated': 'c56b67fc75b22fe27b6d5de5962b7ef4a303716a8601e9bba14837c883ee1b32',
}
PINNED_ORACLE = 'b19bccc3b3acb8be20692d6c7c32750affc982be'


def read_json(path):
    return json.loads(path.read_text())


def archive_error(path, exc):
    try:
        status = read_json(Path(path) / 'collection-status.json')
        if status.get('status') in ('failed', 'incomplete'):
            return f'{exc}; collection {status["status"]}: {status.get("reason", "no reason recorded")}'
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return str(exc)


def validate_archived_edits(path, metadata):
    edits = {}
    for scenario in ('leaf', 'shared'):
        entry = metadata['edits'][scenario]
        name = entry['path']
        if not isinstance(name, str) or not name or Path(name).is_absolute() or '..' in Path(name).parts or Path(name).as_posix() != name:
            raise ValueError('invalid edit path')
        if name not in metadata['fixture_manifest']:
            raise ValueError('edit target missing from input manifest')
        data = (path / 'edit-bytes' / scenario).read_bytes()
        if hashlib.sha256(data).hexdigest() != entry['sha256']:
            raise ValueError('archived edit differs from digest')
        if data == (path / 'input-bytes' / name).read_bytes():
            raise ValueError('edit does not change input')
        edits[scenario] = (name, data)
    if edits['leaf'][0] == edits['shared'][0]:
        raise ValueError('leaf and shared edits must be distinct')
    return edits


def validate_archive(path, metadata, bound_proof=False, require_proc_diagnostics=False):
    """Validate rehearsal evidence integrity, without asserting provenance."""
    if metadata['mode'] != 'rehearsal' or metadata['qualification'] != 'pending' or metadata['collection_status'] != 'complete':
        raise ValueError('unsupported archive mode')
    if metadata['limits'] != {'wall_seconds_ratio': 2.0, 'peak_rss_bytes_ratio': 2.0} or metadata['timeout_seconds'] != 120:
        raise ValueError('limits or timeout changed')
    for field in ('candidate_sha', 'oracle_revision', 'blood_toolchain', 'zig_toolchain', 'host_details', 'platform', 'machine'):
        if not isinstance(metadata[field], str) or not metadata[field].strip():
            raise ValueError('missing metadata: ' + field)
    if not metadata['fixture_manifest'] or set(metadata['edits']) != {'leaf', 'shared'} or set(metadata['binaries']) != {'zig', 'blood'}:
        raise ValueError('incomplete input metadata')
    if manifest(path / 'input-bytes') != metadata['fixture_manifest']:
        raise ValueError('archived fixture differs from input manifest')
    edits = validate_archived_edits(path, metadata)
    if metadata.get('fixture_pin_sha256'):
        pin = path / 'fixture-pin.json'
        if digest(pin) != metadata['fixture_pin_sha256']:
            raise ValueError('fixture pin changed')
        validate_fixture_pin(read_json(pin), metadata['fixture_manifest'], edits)
    if metadata.get('build_records'):
        for engine, revision in (('zig', metadata['oracle_revision']), ('blood', metadata['candidate_sha'])):
            build_dir = path / 'builds' / engine
            if digest(build_dir / 'build.json') != metadata['build_record_sha256'][engine]:
                raise ValueError('build record changed')
            record = verify(build_dir, revision, build_dir / 'artifact')
            if record['artifact_sha256'] != metadata['binaries'][engine]['sha256']:
                raise ValueError('measured executable does not match build')
    if metadata.get('require_boris_proof') and metadata.get('proof_path') != 'dist/_boris/proof':
        raise ValueError('invalid Boris proof path')
    if bound_proof and metadata.get('runtime_environment') != RUNTIME_SETTINGS:
        raise ValueError('missing or divergent runtime environment')
    proc_diag = metadata.get('process_diagnostics')
    if proc_diag is not None and type(proc_diag) is not bool:
        raise ValueError('invalid process_diagnostics metadata')
    if require_proc_diagnostics and proc_diag is not True:
        raise ValueError('missing required process-event diagnostics')
    if proc_diag is True:
        benchmark_proc_diag.validate_archive_diagnostics(path, metadata, build_command)
    scenarios = {}
    for scenario in ('cold', 'leaf', 'shared'):
        directory = path / scenario
        recorded = read_json(directory / 'verdict.json')
        sets = recorded['sets']
        if not isinstance(sets, list) or not 1 <= len(sets) <= 2:
            raise ValueError('invalid attempt count')
        attempts = []
        for number in range(1, len(sets) + 1):
            set_dir = directory / f'set-{number:02d}'
            samples = read_json(set_dir / 'samples.json')
            attempts.append(samples)
            for i in range(-1, 10):
                pair = set_dir / ('warmup' if i < 0 else f'pair-{i+1:02d}')
                output, proof = {}, {}
                for engine in ('zig', 'blood'):
                    log = pair / engine
                    output[engine] = read_json(log / 'output-manifest.json')
                    if not isinstance(output[engine], dict) or not output[engine] or manifest(log / 'output-bytes') != output[engine]:
                        raise ValueError('missing or changed output bytes')
                    if metadata.get('proof_path'):
                        proof[engine] = read_json(log / 'proof-manifest.json')
                        if metadata.get('require_boris_proof'):
                            verify_proof_inventory(proof[engine])
                        if not proof[engine] or manifest(log / 'proof-bytes') != proof[engine]: raise ValueError('missing or changed proof bytes')
                        if bound_proof and not trees_equal(log / 'proof-bytes', log / 'output-bytes/_boris/proof'):
                            raise ValueError('proof bytes detached from output')
                    for stage in (('measured',) if scenario == 'cold' else ('prime', 'measured', 'clean')):
                        process = read_json(log / stage / 'process.json')
                        if bound_proof and process.get('environment') != RUNTIME_SETTINGS:
                            raise ValueError(f'{scenario} {stage}: runtime environment mismatch')
                        if bound_proof:
                            expected_cmd = build_command(metadata['binaries'][engine]['path'], scenario != 'cold')
                            if process.get('command') != expected_cmd:
                                raise ValueError(f'{scenario} {stage}: process command mismatch')
                            wall = process.get('wall_seconds')
                            rss = process.get('peak_rss_bytes')
                            if isinstance(wall, bool) or not isinstance(wall, (int, float)) or not math.isfinite(wall) or wall <= 0 or wall > metadata['timeout_seconds']:
                                raise ValueError(f'{scenario} {stage}: invalid process wall_seconds')
                            if isinstance(rss, bool) or not isinstance(rss, int) or rss <= 0:
                                raise ValueError(f'{scenario} {stage}: invalid process peak_rss_bytes')
                        if process['success'] is not True or process['exit_code'] != 0 or process['timed_out'] is not False:
                            raise ValueError('failed process')
                        for file in ('stdout', 'stderr'):
                            if not (log / stage / file).is_file(): raise ValueError('missing process log')
                        if stage == 'measured' and i >= 0:
                            sample = next(m for m in samples[i] if m['engine'] == engine)
                            if any(sample[k] != process[k] for k in ('wall_seconds', 'peak_rss_bytes')):
                                raise ValueError('sample differs from process')
                    if scenario != 'cold':
                        if read_json(log / 'clean-manifest.json') != output[engine] or not trees_equal(log / 'clean-output-bytes', log / 'output-bytes'):
                            raise ValueError('clean output mismatch')
                        if metadata.get('proof_path') and (read_json(log / 'clean-proof-manifest.json') != proof[engine] or not trees_equal(log / 'clean-proof-bytes', log / 'proof-bytes')):
                            raise ValueError('clean proof mismatch')
                        if bound_proof and not trees_equal(log / 'clean-proof-bytes', log / 'clean-output-bytes/_boris/proof'):
                            raise ValueError('clean proof bytes detached from output')
                if not trees_equal(pair / 'zig/output-bytes', pair / 'blood/output-bytes') or (metadata.get('proof_path') and not trees_equal(pair / 'zig/proof-bytes', pair / 'blood/proof-bytes')):
                    raise ValueError('engine output mismatch')
        if evaluate_attempts(attempts, recorded.get('retry_reason')) != recorded:
            raise ValueError('recorded verdict mismatch')
        scenarios[scenario] = recorded
    return scenarios


def validate_platform(metadata, expected):
    observed = metadata['observed_host']
    valid = {'macos-arm64': ('Darwin', ('arm64',)),
             'linux-x86_64': ('Linux', ('x86_64', 'amd64'))}
    system, machines = valid[expected]
    if observed['system'] != system or observed['machine'] not in machines or metadata['machine'] != observed['machine']:
        raise ValueError('archive platform does not match requested platform')


def suite_build_records(path, metadata):
    if metadata.get('build_records') is not True:
        raise ValueError('suite requires both build records')
    records = {}
    commands = {'blood': ['build', 'boris.main', '--release'],
                'zig': ['build', '-Doptimize=ReleaseSafe']}
    for engine, revision in (('blood', metadata['candidate_sha']), ('zig', metadata['oracle_revision'])):
        build_dir = path / 'builds' / engine
        if digest(build_dir / 'build.json') != metadata['build_record_sha256'][engine]:
            raise ValueError(f'{engine} build record changed')
        record = verify(build_dir, revision, build_dir / 'artifact')
        argv = record.get('argv')
        env = record.get('environment')
        allowed = [commands[engine]]
        if engine == 'blood':
            allowed.append([*commands[engine], '-o', record.get('artifact_path')])
        if (not isinstance(argv, list) or not argv or not isinstance(argv[0], str)
                or not Path(argv[0]).is_absolute() or Path(argv[0]).name != engine
                or argv[1:] not in allowed):
            raise ValueError(f'{engine} release build command mismatch')
        if (not re.fullmatch(r'[0-9a-f]{40}', record.get('source_revision', ''))
                or not re.fullmatch(r'[0-9a-f]{40}', record.get('source_tree', ''))
                or not re.fullmatch(r'[0-9a-f]{64}', record.get('source_tar_sha256', ''))
                or not re.fullmatch(r'[0-9a-f]{64}', record.get('artifact_sha256', ''))
                or not re.fullmatch(r'[0-9a-f]{64}', record.get('build_tool_sha256', ''))
                or not isinstance(record.get('tool_version'), str) or not record['tool_version'].strip()
                or record['tool_version'] != metadata[engine + '_toolchain']
                or not isinstance(env, dict) or not isinstance(env.get('PATH'), str) or not env['PATH']
                or env.get('LC_ALL') != 'C' or env.get('HOME') != 'temporary empty directory'
                or env.get('TMPDIR') != 'temporary directory'):
            raise ValueError(f'{engine} build record schema or toolchain mismatch')
        artifact = record.get('artifact_path')
        if not isinstance(artifact, str) or not artifact or artifact == '.' or Path(artifact).is_absolute() or '..' in Path(artifact).parts:
            raise ValueError(f'{engine} invalid build artifact path')
        if record['artifact_sha256'] != metadata['binaries'][engine]['sha256']:
            raise ValueError(f'{engine} executable mismatch')
        records[engine] = record
    return records


def validate_suite(archives, candidate_sha, platform_name, require_proc_diagnostics=False):
    """Check both approved fixture archives; this does not qualify a release."""
    if set(archives) != set(TRUSTED_FIXTURE_PINS) or any(archives[k] is None for k in TRUSTED_FIXTURE_PINS):
        raise ValueError('both approved fixture archives are required')
    paths = {k: Path(v).resolve(strict=True) for k, v in archives.items()}
    if len(set(paths.values())) != 2:
        raise ValueError('fixture archives must be distinct')
    records = {}
    builds = {}
    fixtures = {}
    for role, path in paths.items():
        metadata = read_json(path / 'metadata.json')
        if metadata['candidate_sha'] != candidate_sha or metadata['oracle_revision'] != PINNED_ORACLE:
            raise ValueError('candidate or oracle revision mismatch')
        if metadata.get('fixture_pin_sha256') != TRUSTED_FIXTURE_PINS[role] or digest(path / 'fixture-pin.json') != TRUSTED_FIXTURE_PINS[role]:
            raise ValueError('untrusted or swapped fixture pin')
        if metadata.get('require_boris_proof') is not True or metadata.get('proof_path') != 'dist/_boris/proof':
            raise ValueError('suite requires complete Boris proof evidence')
        validate_platform(metadata, platform_name)
        builds[role] = suite_build_records(path, metadata)
        try:
            fixtures[role] = validate_archive(
                path, metadata, bound_proof=True, require_proc_diagnostics=require_proc_diagnostics,
            )
        except (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration) as exc:
            raise ValueError(f'{role}: {archive_error(path, exc)}') from exc
        for scenario in ('cold', 'leaf', 'shared'):
            expected_input = dict(metadata['fixture_manifest'])
            if scenario != 'cold':
                entry = metadata['edits'][scenario]
                edited = (path / 'edit-bytes' / scenario).read_bytes()
                expected_input[entry['path']] = {'bytes': len(edited), 'sha256': entry['sha256']}
            verdict_data = read_json(path / scenario / 'verdict.json')
            for number in range(1, len(verdict_data['sets']) + 1):
                set_dir = path / scenario / f'set-{number:02d}'
                for pair in ('warmup', *(f'pair-{i:02d}' for i in range(1, 11))):
                    for engine in ('zig', 'blood'):
                        log = set_dir / pair / engine
                        if read_json(log / 'input-manifest.json') != expected_input:
                            raise ValueError('scenario input does not match its approved edit')
                        checks = [('measured', expected_input)]
                        if scenario != 'cold':
                            checks += [('prime', metadata['fixture_manifest']), ('clean', expected_input)]
                        for stage, expected_stage in checks:
                            if read_json(log / stage / 'post-input-manifest.json') != expected_stage:
                                raise ValueError(f'{scenario} {stage}: post-build input mismatch')
        records[role] = metadata
    first, second = records['pinned'], records['generated']
    for field in ('candidate_sha', 'oracle_revision', 'blood_toolchain', 'zig_toolchain', 'host_details', 'observed_host', 'platform', 'machine', 'runtime_environment'):
        if first[field] != second[field]:
            raise ValueError('fixture archives disagree on ' + field)
    for engine in ('zig', 'blood'):
        if first['binaries'][engine]['sha256'] != second['binaries'][engine]['sha256']:
            raise ValueError('fixture archives use different binaries')
        fields = ('source_revision', 'source_tree', 'source_tar_sha256', 'argv', 'build_tool_sha256', 'tool_version', 'environment', 'artifact_path', 'artifact_sha256')
        if any(builds['pinned'][engine][key] != builds['generated'][engine][key] for key in fields):
            raise ValueError(f'{engine} fixture build records differ')
    if bool(first.get('process_diagnostics')) != bool(second.get('process_diagnostics')):
        raise ValueError('fixture archives disagree on process_diagnostics')
    if first.get('process_diagnostics') is True:
        if first.get('process_diagnostics_source_sha256') != second.get('process_diagnostics_source_sha256'):
            raise ValueError('fixture archives disagree on process_diagnostics_source_sha256')
        proc_diag_summary = {'status': 'observed-no-child', 'qualification': 'pending'}
    else:
        proc_diag_summary = {'status': 'missing', 'qualification': 'pending'}
    return {'fixtures': fixtures, 'host_screen': screen_host(first['observed_host']),
            'process_diagnostics': proc_diag_summary}


def aggregate(states):
    if 'fail' in states:
        return 'fail'
    if 'inconclusive' in states:
        return 'inconclusive'
    return 'pending'


def suite_verdict(archives, candidate_sha, require_proc_diagnostics=False):
    result = {'candidate_sha': candidate_sha, 'qualification': 'pending', 'platforms': {}}
    for platform_name in ('linux-x86_64', 'macos-arm64'):
        supplied = archives.get(platform_name)
        if supplied is None or supplied == {} or (isinstance(supplied, dict) and set(supplied) == {'pinned', 'generated'} and all(value is None for value in supplied.values())):
            result['platforms'][platform_name] = {'verdict': 'pending', 'reason': 'missing platform suite'}
            continue
        try:
            suite = validate_suite(
                supplied, candidate_sha, platform_name, require_proc_diagnostics=require_proc_diagnostics,
            )
            fixtures = suite['fixtures']
            states = [row['verdict'] for fixture in fixtures.values() for row in fixture.values()]
            if suite['host_screen']['status'] == 'ineligible':
                states.append('fail')
            platform_entry = {'verdict': aggregate(states), 'fixtures': fixtures, 'host_screen': suite['host_screen'], 'reason': 'rehearsal cannot qualify'}
            if 'process_diagnostics' in suite:
                platform_entry['process_diagnostics'] = suite['process_diagnostics']
            result['platforms'][platform_name] = platform_entry
        except (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration) as exc:
            result['platforms'][platform_name] = {'verdict': 'fail', 'reason': f'invalid or incomplete fixture suite: {exc}'}
    result['verdict'] = aggregate([p['verdict'] for p in result['platforms'].values()])
    return result


def verdict(archives, candidate_sha, require_proc_diagnostics=False):
    result = {'candidate_sha': candidate_sha, 'qualification': 'pending', 'platforms': {}}
    for name in ('linux-x86_64', 'macos-arm64'):
        path = archives.get(name)
        if path is None:
            result['platforms'][name] = {'verdict': 'pending', 'reason': 'missing archive'}
            continue
        try:
            metadata = json.loads((Path(path) / 'metadata.json').read_text())
            if metadata['candidate_sha'] != candidate_sha:
                result['platforms'][name] = {'verdict': 'fail', 'reason': 'candidate SHA mismatch'}
            else:
                validate_platform(metadata, name)
                scenarios = validate_archive(Path(path), metadata, require_proc_diagnostics=require_proc_diagnostics)
                # No current collector verifies all approved host, input,
                # toolchain, child-RSS and proof requirements. Fail closed.
                result['platforms'][name] = {'verdict': aggregate([v['verdict'] for v in scenarios.values()]), 'scenarios': scenarios, 'reason': 'rehearsal cannot qualify'}
        except (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration) as exc:
            result['platforms'][name] = {'verdict': 'fail', 'reason': f'invalid archive metadata: {archive_error(path, exc)}'}
    states = [p['verdict'] for p in result['platforms'].values()]
    result['verdict'] = aggregate(states)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate-sha', required=True)
    parser.add_argument('--linux', type=Path)
    parser.add_argument('--macos', type=Path)
    parser.add_argument('--require-proc-diagnostics', action='store_true',
                        help='require validated untimed process-event diagnostics in archives')
    for platform_name in ('linux', 'macos'):
        for fixture in ('pinned', 'generated'):
            parser.add_argument('--' + platform_name + '-' + fixture, type=Path)
    args = parser.parse_args()
    suite_args = (args.linux_pinned, args.linux_generated, args.macos_pinned, args.macos_generated)
    if any(suite_args):
        if args.linux or args.macos:
            parser.error('single-archive and suite modes cannot be combined')
        result = suite_verdict({'linux-x86_64': {'pinned': args.linux_pinned, 'generated': args.linux_generated},
                                'macos-arm64': {'pinned': args.macos_pinned, 'generated': args.macos_generated}},
                               args.candidate_sha, require_proc_diagnostics=args.require_proc_diagnostics)
    else:
        result = verdict({'linux-x86_64': args.linux, 'macos-arm64': args.macos}, args.candidate_sha,
                         require_proc_diagnostics=args.require_proc_diagnostics)
    print(json.dumps(result, indent=2))
    return 1  # No qualification-capable collection is implemented yet.


if __name__ == '__main__':
    sys.exit(main())
