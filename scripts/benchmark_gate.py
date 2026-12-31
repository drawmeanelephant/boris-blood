"""Report release qualification status; rehearsal archives cannot qualify without --qualify."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path
import sys

from benchmark_budget import LIMIT, MAX_NOISE, evaluate_attempts
from benchmark_build import verify
import benchmark_proc_diag
from benchmark_release import PROOF_FILES, RUNTIME_SETTINGS, build_command, digest, manifest, screen_host, trees_equal, validate_fixture_pin, verify_proof_inventory

TRUSTED_FIXTURE_PINS = {
    'pinned': '90caeb0aa842c07b4a009bf32522d845b7b1d336101426a19b8b96730c3a7194',
    'generated': 'c56b67fc75b22fe27b6d5de5962b7ef4a303716a8601e9bba14837c883ee1b32',
}
PINNED_ORACLE = 'b19bccc3b3acb8be20692d6c7c32750affc982be'
REQUIRED_PLATFORMS = ('linux-x86_64', 'macos-arm64')
QUALIFICATION_ATTESTATION_FORMAT = 'boris-benchmark-qualification-attestation'
QUALIFICATION_VERDICT_FORMAT = 'boris-benchmark-qualification-verdict'
QUALIFICATION_SCHEMA_VERSION = 1
APPROVED_RSS_PROTOCOLS = frozenset((
    'single-process-rss-with-proc-diagnostics',
    'process-tree-rss',
))


def canonical_sha256(obj):
    encoded = json.dumps(obj, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def _is_hex(value, length):
    return isinstance(value, str) and bool(re.fullmatch(rf'[0-9a-f]{{{length}}}', value))


def _is_nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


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
    provenance = {
        'candidate_sha': first['candidate_sha'],
        'oracle_revision': first['oracle_revision'],
        'blood_binary_sha256': first['binaries']['blood']['sha256'],
        'zig_binary_sha256': first['binaries']['zig']['sha256'],
        'blood_toolchain': first['blood_toolchain'],
        'zig_toolchain': first['zig_toolchain'],
        'observed_host': first['observed_host'],
        'observed_host_sha256': canonical_sha256(first['observed_host']),
        'fixture_pins': dict(TRUSTED_FIXTURE_PINS),
        'process_diagnostics_source_sha256': first.get('process_diagnostics_source_sha256'),
    }
    return {'fixtures': fixtures, 'host_screen': screen_host(first['observed_host']),
            'process_diagnostics': proc_diag_summary, 'provenance': provenance}


def validate_attestation(attestation, candidate_sha, platform_provenance):
    """Fail-closed validation of operator qualification attestation against measured suites."""
    if not isinstance(attestation, dict):
        raise ValueError('attestation must be a JSON object')
    if attestation.get('format') != QUALIFICATION_ATTESTATION_FORMAT:
        raise ValueError('invalid attestation format')
    if attestation.get('schema_version') != QUALIFICATION_SCHEMA_VERSION:
        raise ValueError('unsupported attestation schema_version')
    if not _is_hex(candidate_sha, 40) or attestation.get('candidate_sha') != candidate_sha:
        raise ValueError('attestation candidate_sha mismatch')
    if attestation.get('oracle_revision') != PINNED_ORACLE:
        raise ValueError('attestation oracle_revision mismatch')
    for field in ('approver', 'approved_at'):
        if not _is_nonempty_str(attestation.get(field)):
            raise ValueError(f'attestation missing {field}')
    proof = attestation.get('proof_inventory')
    if (not isinstance(proof, dict) or proof.get('complete') is not True
            or proof.get('proof_path') != 'dist/_boris/proof'
            or not isinstance(proof.get('files'), list)
            or sorted(proof['files']) != sorted(PROOF_FILES)
            or len(proof['files']) != len(PROOF_FILES)):
        raise ValueError('attestation proof_inventory incomplete or invalid')
    rss = attestation.get('rss_protocol')
    if (not isinstance(rss, dict) or rss.get('approved') is not True
            or rss.get('method') not in APPROVED_RSS_PROTOCOLS):
        raise ValueError('attestation rss_protocol unapproved or invalid')
    platforms = attestation.get('platforms')
    if not isinstance(platforms, dict) or set(platforms) != set(REQUIRED_PLATFORMS):
        raise ValueError('attestation must cover both linux-x86_64 and macos-arm64')
    verified_flags = (
        'host_identity_verified',
        'dedicated_isolation_verified',
        'local_ssd_verified',
        'power_thermal_verified',
        'clean_no_zig_verified',
    )
    for platform_name in REQUIRED_PLATFORMS:
        entry = platforms.get(platform_name)
        prov = platform_provenance.get(platform_name)
        if not isinstance(entry, dict) or not isinstance(prov, dict):
            raise ValueError(f'attestation missing platform entry for {platform_name}')
        if not _is_nonempty_str(entry.get('host_id')):
            raise ValueError(f'attestation {platform_name}: missing host_id')
        for flag in verified_flags:
            if entry.get(flag) is not True:
                raise ValueError(f'attestation {platform_name}: {flag} is not true')
        for digest_key in ('blood_binary_sha256', 'zig_binary_sha256', 'observed_host_sha256'):
            expected = prov.get(digest_key)
            if not _is_hex(entry.get(digest_key), 64) or entry[digest_key] != expected:
                raise ValueError(f'attestation {platform_name}: {digest_key} mismatch')
    return {
        'approver': attestation['approver'],
        'approved_at': attestation['approved_at'],
        'rss_protocol': rss['method'],
        'proof_inventory': {'proof_path': proof['proof_path'], 'files': sorted(proof['files'])},
        'host_ids': {p: platforms[p]['host_id'] for p in REQUIRED_PLATFORMS},
    }


def _summarize_scenarios(fixtures):
    summary = {}
    for fixture_name in ('pinned', 'generated'):
        summary[fixture_name] = {}
        for scenario in ('cold', 'leaf', 'shared'):
            row = fixtures[fixture_name][scenario]
            final_set = row['sets'][-1] if row.get('sets') else None
            metrics = final_set.get('metrics', {}) if isinstance(final_set, dict) else {}
            wall = metrics.get('wall_seconds', {})
            rss = metrics.get('peak_rss_bytes', {})
            summary[fixture_name][scenario] = {
                'verdict': row['verdict'],
                'wall_median_ratio': wall.get('median'),
                'wall_relative_mad': wall.get('relative_mad'),
                'rss_median_ratio': rss.get('median'),
                'rss_relative_mad': rss.get('relative_mad'),
            }
    return summary


def build_qualification_verdict(result, attestation_sha256, attestation_summary, platform_provenance):
    """Build a self-verifying qualification verdict artifact for release packaging."""
    if result.get('qualification') != 'qualified' or result.get('verdict') != 'pass':
        raise ValueError('cannot build qualification verdict from non-passing result')
    platforms = {}
    for platform_name in REQUIRED_PLATFORMS:
        prov = platform_provenance[platform_name]
        platforms[platform_name] = {
            'verdict': 'pass',
            'host_id': attestation_summary['host_ids'][platform_name],
            'observed_host_sha256': prov['observed_host_sha256'],
            'blood_binary_sha256': prov['blood_binary_sha256'],
            'zig_binary_sha256': prov['zig_binary_sha256'],
            'blood_toolchain': prov['blood_toolchain'],
            'zig_toolchain': prov['zig_toolchain'],
            'fixture_pins': dict(prov['fixture_pins']),
            'process_diagnostics_source_sha256': prov['process_diagnostics_source_sha256'],
            'scenarios': _summarize_scenarios(result['platforms'][platform_name]['fixtures']),
        }
    payload = {
        'format': QUALIFICATION_VERDICT_FORMAT,
        'schema_version': QUALIFICATION_SCHEMA_VERSION,
        'qualification': 'qualified',
        'verdict': 'pass',
        'candidate_sha': result['candidate_sha'],
        'oracle_revision': PINNED_ORACLE,
        'limits': {
            'wall_seconds_ratio': LIMIT,
            'peak_rss_bytes_ratio': LIMIT,
            'max_relative_mad': MAX_NOISE,
        },
        'attestation_sha256': attestation_sha256,
        'approver': attestation_summary['approver'],
        'approved_at': attestation_summary['approved_at'],
        'rss_protocol': attestation_summary['rss_protocol'],
        'proof_inventory': attestation_summary['proof_inventory'],
        'platforms': platforms,
    }
    payload['payload_sha256'] = canonical_sha256(payload)
    return payload


def verify_qualification_verdict(verdict_data, expected_candidate_sha=None, expected_platform=None, expected_blood_binary_sha256=None):
    """Fail-closed verification of an emitted qualification verdict artifact."""
    if not isinstance(verdict_data, dict):
        raise ValueError('qualification verdict must be a JSON object')
    recorded_sha = verdict_data.get('payload_sha256')
    if not _is_hex(recorded_sha, 64):
        raise ValueError('qualification verdict missing valid payload_sha256')
    body = {k: v for k, v in verdict_data.items() if k != 'payload_sha256'}
    if canonical_sha256(body) != recorded_sha:
        raise ValueError('qualification verdict payload_sha256 mismatch')
    if verdict_data.get('format') != QUALIFICATION_VERDICT_FORMAT:
        raise ValueError('invalid qualification verdict format')
    if verdict_data.get('schema_version') != QUALIFICATION_SCHEMA_VERSION:
        raise ValueError('unsupported qualification verdict schema_version')
    if verdict_data.get('qualification') != 'qualified' or verdict_data.get('verdict') != 'pass':
        raise ValueError('qualification verdict is not qualified/pass')
    candidate_sha = verdict_data.get('candidate_sha')
    if not _is_hex(candidate_sha, 40):
        raise ValueError('qualification verdict invalid candidate_sha')
    if expected_candidate_sha is not None and candidate_sha != expected_candidate_sha:
        raise ValueError('qualification verdict candidate_sha mismatch')
    if verdict_data.get('oracle_revision') != PINNED_ORACLE:
        raise ValueError('qualification verdict oracle_revision mismatch')
    if verdict_data.get('limits') != {
        'wall_seconds_ratio': LIMIT,
        'peak_rss_bytes_ratio': LIMIT,
        'max_relative_mad': MAX_NOISE,
    }:
        raise ValueError('qualification verdict limits mismatch')
    if not _is_hex(verdict_data.get('attestation_sha256'), 64):
        raise ValueError('qualification verdict invalid attestation_sha256')
    for field in ('approver', 'approved_at'):
        if not _is_nonempty_str(verdict_data.get(field)):
            raise ValueError(f'qualification verdict missing {field}')
    if verdict_data.get('rss_protocol') not in APPROVED_RSS_PROTOCOLS:
        raise ValueError('qualification verdict unapproved rss_protocol')
    proof = verdict_data.get('proof_inventory')
    if (not isinstance(proof, dict) or proof.get('proof_path') != 'dist/_boris/proof'
            or sorted(proof.get('files', [])) != sorted(PROOF_FILES)):
        raise ValueError('qualification verdict invalid proof_inventory')
    platforms = verdict_data.get('platforms')
    if not isinstance(platforms, dict) or set(platforms) != set(REQUIRED_PLATFORMS):
        raise ValueError('qualification verdict must cover both required platforms')
    for platform_name in REQUIRED_PLATFORMS:
        entry = platforms[platform_name]
        if not isinstance(entry, dict) or entry.get('verdict') != 'pass':
            raise ValueError(f'qualification verdict {platform_name}: not pass')
        if not _is_nonempty_str(entry.get('host_id')):
            raise ValueError(f'qualification verdict {platform_name}: missing host_id')
        for key in ('observed_host_sha256', 'blood_binary_sha256', 'zig_binary_sha256', 'process_diagnostics_source_sha256'):
            if not _is_hex(entry.get(key), 64):
                raise ValueError(f'qualification verdict {platform_name}: invalid {key}')
        if entry.get('fixture_pins') != TRUSTED_FIXTURE_PINS:
            raise ValueError(f'qualification verdict {platform_name}: fixture_pins mismatch')
        scenarios = entry.get('scenarios')
        if not isinstance(scenarios, dict) or set(scenarios) != set(TRUSTED_FIXTURE_PINS):
            raise ValueError(f'qualification verdict {platform_name}: incomplete scenarios')
        for fixture_name in TRUSTED_FIXTURE_PINS:
            sc_map = scenarios.get(fixture_name)
            if not isinstance(sc_map, dict) or set(sc_map) != {'cold', 'leaf', 'shared'}:
                raise ValueError(f'qualification verdict {platform_name}/{fixture_name}: incomplete scenarios')
            for sc_name, row in sc_map.items():
                if not isinstance(row, dict) or row.get('verdict') != 'pass':
                    raise ValueError(f'qualification verdict {platform_name}/{fixture_name}/{sc_name}: not pass')
                for ratio_key in ('wall_median_ratio', 'rss_median_ratio'):
                    val = row.get(ratio_key)
                    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or val <= 0 or val > LIMIT:
                        raise ValueError(f'qualification verdict {platform_name}/{fixture_name}/{sc_name}: invalid {ratio_key}')
                for mad_key in ('wall_relative_mad', 'rss_relative_mad'):
                    val = row.get(mad_key)
                    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or val < 0 or val > MAX_NOISE:
                        raise ValueError(f'qualification verdict {platform_name}/{fixture_name}/{sc_name}: invalid {mad_key}')
    if expected_platform is not None:
        if expected_platform not in platforms:
            raise ValueError(f'qualification verdict missing platform: {expected_platform}')
        if expected_blood_binary_sha256 is not None:
            if platforms[expected_platform]['blood_binary_sha256'] != expected_blood_binary_sha256:
                raise ValueError(f'qualification verdict {expected_platform} blood_binary_sha256 mismatch')
    return verdict_data


def qualify_suites(archives, candidate_sha, attestation_path):
    """Evaluate dual-platform suites with attestation for release qualification."""
    result = {'candidate_sha': candidate_sha, 'qualification': 'rejected', 'platforms': {}}
    if not _is_hex(candidate_sha, 40):
        result['verdict'] = 'fail'
        result['reason'] = 'qualification requires a full 40-hex candidate_sha'
        return result, None
    platform_provenance = {}
    platform_states = []
    for platform_name in REQUIRED_PLATFORMS:
        supplied = archives.get(platform_name)
        if supplied is None or supplied == {} or (isinstance(supplied, dict) and set(supplied) == {'pinned', 'generated'} and all(value is None for value in supplied.values())):
            result['platforms'][platform_name] = {'verdict': 'fail', 'reason': 'missing required platform suite'}
            platform_states.append('fail')
            continue
        try:
            suite = validate_suite(
                supplied, candidate_sha, platform_name, require_proc_diagnostics=True,
            )
            fixtures = suite['fixtures']
            states = [row['verdict'] for fixture in fixtures.values() for row in fixture.values()]
            if suite['host_screen']['status'] == 'ineligible':
                states.append('fail')
            prov = suite.get('provenance')
            if not isinstance(prov, dict):
                raise ValueError('missing suite provenance')
            platform_provenance[platform_name] = prov
            if 'fail' in states:
                p_verdict, p_reason = 'fail', 'resource budget or host screen failed'
            elif 'inconclusive' in states:
                p_verdict, p_reason = 'inconclusive', 'noisy scenario cannot qualify'
            else:
                p_verdict, p_reason = 'pass', 'suite checks passed'
            platform_states.append(p_verdict)
            platform_entry = {
                'verdict': p_verdict,
                'fixtures': fixtures,
                'host_screen': suite['host_screen'],
                'process_diagnostics': suite['process_diagnostics'],
                'reason': p_reason,
            }
            result['platforms'][platform_name] = platform_entry
        except (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration) as exc:
            result['platforms'][platform_name] = {'verdict': 'fail', 'reason': f'invalid or incomplete fixture suite: {exc}'}
            platform_states.append('fail')
    if 'fail' in platform_states:
        result['verdict'] = 'fail'
        result['reason'] = 'one or more required platform suites failed'
        return result, None
    if 'inconclusive' in platform_states:
        result['verdict'] = 'inconclusive'
        result['reason'] = 'one or more required platform suites are inconclusive'
        return result, None
    if attestation_path is None:
        result['verdict'] = 'fail'
        result['reason'] = 'qualification requires --attestation'
        return result, None
    att_path = Path(attestation_path)
    try:
        if att_path.is_symlink() or not att_path.is_file():
            raise ValueError('attestation must be a regular file')
        attestation_sha256 = digest(att_path)
        attestation_data = read_json(att_path)
        attestation_summary = validate_attestation(attestation_data, candidate_sha, platform_provenance)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result['verdict'] = 'fail'
        result['reason'] = f'invalid qualification attestation: {exc}'
        return result, None
    result['qualification'] = 'qualified'
    result['verdict'] = 'pass'
    result['attestation_sha256'] = attestation_sha256
    for platform_name in REQUIRED_PLATFORMS:
        result['platforms'][platform_name]['reason'] = 'qualified'
    verdict_artifact = build_qualification_verdict(
        result, attestation_sha256, attestation_summary, platform_provenance,
    )
    return result, verdict_artifact


def draft_attestation(archives, candidate_sha):
    """Build an unsigned operator attestation template bound to validated dual-platform suites."""
    result = {'candidate_sha': candidate_sha, 'qualification': 'rejected', 'platforms': {}}
    if not _is_hex(candidate_sha, 40):
        result['verdict'] = 'fail'
        result['reason'] = 'attestation drafting requires a full 40-hex candidate_sha'
        return result, None
    platform_provenance = {}
    platform_states = []
    for platform_name in REQUIRED_PLATFORMS:
        supplied = archives.get(platform_name)
        if supplied is None or supplied == {} or (isinstance(supplied, dict) and set(supplied) == {'pinned', 'generated'} and all(value is None for value in supplied.values())):
            result['platforms'][platform_name] = {'verdict': 'fail', 'reason': 'missing required platform suite'}
            platform_states.append('fail')
            continue
        try:
            suite = validate_suite(
                supplied, candidate_sha, platform_name, require_proc_diagnostics=True,
            )
            fixtures = suite['fixtures']
            states = [row['verdict'] for fixture in fixtures.values() for row in fixture.values()]
            if suite['host_screen']['status'] == 'ineligible':
                states.append('fail')
            prov = suite.get('provenance')
            if not isinstance(prov, dict):
                raise ValueError('missing suite provenance')
            platform_provenance[platform_name] = prov
            if 'fail' in states:
                p_verdict, p_reason = 'fail', 'resource budget or host screen failed'
            elif 'inconclusive' in states:
                p_verdict, p_reason = 'inconclusive', 'noisy scenario cannot qualify'
            else:
                p_verdict, p_reason = 'pass', 'suite checks passed; awaiting operator sign-off'
            platform_states.append(p_verdict)
            result['platforms'][platform_name] = {
                'verdict': p_verdict,
                'fixtures': fixtures,
                'host_screen': suite['host_screen'],
                'process_diagnostics': suite['process_diagnostics'],
                'reason': p_reason,
            }
        except (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration) as exc:
            result['platforms'][platform_name] = {'verdict': 'fail', 'reason': f'invalid or incomplete fixture suite: {exc}'}
            platform_states.append('fail')
    if 'fail' in platform_states:
        result['verdict'] = 'fail'
        result['reason'] = 'one or more required platform suites failed'
        return result, None
    if 'inconclusive' in platform_states:
        result['verdict'] = 'inconclusive'
        result['reason'] = 'one or more required platform suites are inconclusive'
        return result, None
    draft = {
        'format': QUALIFICATION_ATTESTATION_FORMAT,
        'schema_version': QUALIFICATION_SCHEMA_VERSION,
        'candidate_sha': candidate_sha,
        'oracle_revision': PINNED_ORACLE,
        'approver': '',
        'approved_at': '',
        'proof_inventory': {
            'complete': False,
            'proof_path': 'dist/_boris/proof',
            'files': sorted(PROOF_FILES),
        },
        'rss_protocol': {
            'approved': False,
            'method': '',
        },
        'platforms': {
            platform_name: {
                'host_id': '',
                'host_identity_verified': False,
                'dedicated_isolation_verified': False,
                'local_ssd_verified': False,
                'power_thermal_verified': False,
                'clean_no_zig_verified': False,
                'observed_host_sha256': platform_provenance[platform_name]['observed_host_sha256'],
                'blood_binary_sha256': platform_provenance[platform_name]['blood_binary_sha256'],
                'zig_binary_sha256': platform_provenance[platform_name]['zig_binary_sha256'],
            }
            for platform_name in REQUIRED_PLATFORMS
        },
    }
    result['qualification'] = 'pending'
    result['verdict'] = 'pending'
    result['reason'] = 'draft attestation generated; operator review and sign-off required'
    return result, draft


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
    parser.add_argument('--qualify', action='store_true',
                        help='run fail-closed dual-platform qualification gate (requires --attestation)')
    parser.add_argument('--attestation', type=Path,
                        help='operator qualification attestation JSON (valid only with --qualify)')
    parser.add_argument('--emit-verdict', type=Path,
                        help='write verifiable qualification verdict JSON on pass (valid only with --qualify)')
    parser.add_argument('--draft-attestation', type=Path,
                        help='write an unsigned operator attestation template from validated dual-platform suites')
    for platform_name in ('linux', 'macos'):
        for fixture in ('pinned', 'generated'):
            parser.add_argument('--' + platform_name + '-' + fixture, type=Path)
    args = parser.parse_args()
    suite_args = (args.linux_pinned, args.linux_generated, args.macos_pinned, args.macos_generated)
    if args.draft_attestation and (args.qualify or args.attestation or args.emit_verdict):
        parser.error('--draft-attestation cannot be combined with --qualify, --attestation, or --emit-verdict')
    if args.draft_attestation:
        if args.linux or args.macos:
            parser.error('--draft-attestation requires suite mode and cannot be combined with --linux/--macos')
        if args.draft_attestation.exists() or args.draft_attestation.is_symlink():
            parser.error('--draft-attestation target must not already exist')
        result, draft = draft_attestation(
            {'linux-x86_64': {'pinned': args.linux_pinned, 'generated': args.linux_generated},
             'macos-arm64': {'pinned': args.macos_pinned, 'generated': args.macos_generated}},
            args.candidate_sha,
        )
        if draft is not None:
            args.draft_attestation.parent.mkdir(parents=True, exist_ok=True)
            args.draft_attestation.write_text(json.dumps(draft, indent=2, sort_keys=True) + '\n')
            result['draft_attestation'] = str(args.draft_attestation)
            print(json.dumps(result, indent=2))
            return 0
        print(json.dumps(result, indent=2))
        return 1
    if not args.qualify and (args.attestation or args.emit_verdict):
        parser.error('--attestation and --emit-verdict require --qualify')
    if args.qualify:
        if args.linux or args.macos:
            parser.error('--qualify requires suite mode and cannot be combined with --linux/--macos')
        if not args.attestation:
            parser.error('--qualify requires --attestation')
        if args.emit_verdict and (args.emit_verdict.exists() or args.emit_verdict.is_symlink()):
            parser.error('--emit-verdict target must not already exist')
        result, verdict_artifact = qualify_suites(
            {'linux-x86_64': {'pinned': args.linux_pinned, 'generated': args.linux_generated},
             'macos-arm64': {'pinned': args.macos_pinned, 'generated': args.macos_generated}},
            args.candidate_sha,
            args.attestation,
        )
        if result.get('qualification') == 'qualified' and result.get('verdict') == 'pass' and verdict_artifact is not None:
            if args.emit_verdict:
                args.emit_verdict.parent.mkdir(parents=True, exist_ok=True)
                args.emit_verdict.write_text(json.dumps(verdict_artifact, indent=2, sort_keys=True) + '\n')
            print(json.dumps(result, indent=2))
            return 0
        print(json.dumps(result, indent=2))
        return 1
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
    return 1  # Rehearsal mode never qualifies.


if __name__ == '__main__':
    sys.exit(main())
