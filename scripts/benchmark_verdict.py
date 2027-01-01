"""Release verdict checks shared by the benchmark gate and fresh-host verifier."""
import hashlib
import json
import math
import re

from benchmark_budget import LIMIT, MAX_NOISE

PROOF_FILES = frozenset(("artifacts.json", "checks.json", "claims.json", "touches.json", "proof-pack.json", "index.html"))
TRUSTED_FIXTURE_PINS = {
    'pinned': '90caeb0aa842c07b4a009bf32522d845b7b1d336101426a19b8b96730c3a7194',
    'generated': 'c56b67fc75b22fe27b6d5de5962b7ef4a303716a8601e9bba14837c883ee1b32',
}
PINNED_ORACLE = 'b19bccc3b3acb8be20692d6c7c32750affc982be'
REQUIRED_PLATFORMS = ('linux-x86_64', 'macos-arm64')
QUALIFICATION_VERDICT_FORMAT = 'boris-benchmark-qualification-verdict'
QUALIFICATION_SCHEMA_VERSION = 1
SUPPORTED_RSS_PROTOCOL = 'single-process-rss-with-proc-diagnostics'


def canonical_sha256(obj):
    encoded = json.dumps(obj, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def is_hex(value, length):
    return isinstance(value, str) and bool(re.fullmatch(rf'[0-9a-f]{{{length}}}', value))


def is_nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def verify_qualification_verdict(verdict_data, expected_candidate_sha=None, expected_platform=None, expected_blood_binary_sha256=None):
    """Fail-closed verification of an emitted qualification verdict artifact."""
    if not isinstance(verdict_data, dict):
        raise ValueError('qualification verdict must be a JSON object')
    recorded_sha = verdict_data.get('payload_sha256')
    if not is_hex(recorded_sha, 64):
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
    if not is_hex(candidate_sha, 40):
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
    if not is_hex(verdict_data.get('attestation_sha256'), 64):
        raise ValueError('qualification verdict invalid attestation_sha256')
    for field in ('approver', 'approved_at'):
        if not is_nonempty_str(verdict_data.get(field)):
            raise ValueError(f'qualification verdict missing {field}')
    if verdict_data.get('rss_protocol') != SUPPORTED_RSS_PROTOCOL:
        raise ValueError('qualification verdict unsupported rss_protocol')
    proof = verdict_data.get('proof_inventory')
    if (not isinstance(proof, dict) or proof.get('proof_path') != 'dist/_boris/proof'
            or not isinstance(proof.get('files'), list)
            or not all(isinstance(name, str) for name in proof['files'])
            or sorted(proof['files']) != sorted(PROOF_FILES)):
        raise ValueError('qualification verdict invalid proof_inventory')
    platforms = verdict_data.get('platforms')
    if not isinstance(platforms, dict) or set(platforms) != set(REQUIRED_PLATFORMS):
        raise ValueError('qualification verdict must cover both required platforms')
    for platform_name in REQUIRED_PLATFORMS:
        entry = platforms[platform_name]
        if not isinstance(entry, dict) or entry.get('verdict') != 'pass':
            raise ValueError(f'qualification verdict {platform_name}: not pass')
        if not is_nonempty_str(entry.get('host_id')):
            raise ValueError(f'qualification verdict {platform_name}: missing host_id')
        for key in ('suite_sha256', 'observed_host_sha256', 'blood_binary_sha256', 'zig_binary_sha256', 'process_diagnostics_source_sha256'):
            if not is_hex(entry.get(key), 64):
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
