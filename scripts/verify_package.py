#!/usr/bin/env python3
"""Verify a transferred rehearsal archive on an independent host."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical_sha256(obj):
    return digest(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode('utf-8'))


def verify_embedded_qualification_verdict(stage, provenance, expected_verdict=None, require_embedded=False):
    verdict_file = stage / 'qualification-verdict.json'
    has_embedded = 'qualification_verdict_sha256' in provenance or verdict_file.exists()
    if (expected_verdict is not None or require_embedded) and not has_embedded:
        raise RuntimeError('archive does not contain a qualification verdict')
    if not has_embedded:
        return
    if not verdict_file.is_file() or verdict_file.is_symlink():
        raise RuntimeError('missing or invalid qualification-verdict.json in archive')
    raw = verdict_file.read_bytes()
    actual_sha = digest(raw)
    if provenance.get('qualification_verdict_sha256') != actual_sha:
        raise RuntimeError('qualification verdict SHA-256 mismatch against provenance')
    if expected_verdict is not None:
        if expected_verdict.is_symlink() or not expected_verdict.is_file():
            raise RuntimeError('expected qualification verdict must be a regular file')
        if digest(expected_verdict.read_bytes()) != actual_sha:
            raise RuntimeError('packaged qualification verdict differs from expected verdict')
    data = json.loads(raw.decode('utf-8'))
    if not isinstance(data, dict):
        raise RuntimeError('qualification verdict must be a JSON object')
    payload_sha = data.get('payload_sha256')
    if not isinstance(payload_sha, str) or not re.fullmatch(r'[0-9a-f]{64}', payload_sha):
        raise RuntimeError('qualification verdict missing valid payload_sha256')
    body = {k: v for k, v in data.items() if k != 'payload_sha256'}
    if canonical_sha256(body) != payload_sha:
        raise RuntimeError('qualification verdict payload_sha256 tampered')
    if provenance.get('qualification_payload_sha256') != payload_sha:
        raise RuntimeError('qualification verdict payload_sha256 mismatch against provenance')
    if (data.get('format') != 'boris-benchmark-qualification-verdict'
            or data.get('schema_version') != 1
            or data.get('qualification') != 'qualified'
            or data.get('verdict') != 'pass'):
        raise RuntimeError('qualification verdict is not qualified/pass')
    if data.get('candidate_sha') != provenance.get('source_sha'):
        raise RuntimeError('qualification verdict candidate_sha does not match package source_sha')
    platforms = data.get('platforms')
    if not isinstance(platforms, dict) or set(platforms) != {'linux-x86_64', 'macos-arm64'}:
        raise RuntimeError('qualification verdict must cover linux-x86_64 and macos-arm64')
    for pname, entry in platforms.items():
        if not isinstance(entry, dict) or entry.get('verdict') != 'pass':
            raise RuntimeError(f'qualification verdict {pname} is not pass')
    platform_map = {('darwin', 'arm64'): 'macos-arm64', ('linux', 'x86_64'): 'linux-x86_64'}
    platform_key = platform_map.get((platform.system().lower(), platform.machine().lower()))
    if platform_key and provenance.get('qualified_blood_binary_sha256') != platforms[platform_key].get('blood_binary_sha256'):
        raise RuntimeError('qualification verdict blood_binary_sha256 mismatch against provenance')


def verify_release_tag(provenance, expected_tag):
    if expected_tag is None:
        return
    if provenance.get('release_tag') != expected_tag:
        raise RuntimeError(f"release tag mismatch: expected {expected_tag!r}, got {provenance.get('release_tag')!r}")
    if provenance.get('dirty_worktree') is not False:
        raise RuntimeError('release-tag archive must come from a clean worktree')


def inventory(root):
    return {str(p.relative_to(root)): digest(p.read_bytes()) for p in sorted(root.rglob('*')) if p.is_file()}


def run(binary, cwd, env, *args):
    print('+', binary, *args, flush=True)
    subprocess.run([str(binary), *args], cwd=cwd, env=env, check=True)


def verify(archive, expected_digest, baseline, qualification_verdict=None, expected_tag=None):
    if shutil.which('zig'):
        raise RuntimeError('zig detected on native PATH')
    print('host:', platform.platform(), 'native PATH:', os.environ.get('PATH', ''), flush=True)
    data = archive.read_bytes()
    if digest(data) != expected_digest:
        raise RuntimeError('transferred archive checksum mismatch')
    if digest(data + b'tampered') == expected_digest:
        raise RuntimeError('modified archive passed checksum verification')
    print('checksum verified; modified archive rejected', flush=True)
    with tempfile.TemporaryDirectory(prefix='boris-verify-') as tmp:
        root = Path(tmp)
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as tar:
            members = tar.getmembers()
            names = [m.name for m in members]
            top = {n.split('/')[0] for n in names}
            if len(top) != 1 or len(names) != len(set(names)) or any(
                m.name.startswith('/') or '..' in Path(m.name).parts or not (m.isfile() or m.isdir()) for m in members
            ):
                raise RuntimeError('unsafe archive inventory')
            tar.extractall(root)
        stage = root / top.pop()
        provenance = json.loads((stage / 'provenance.json').read_text())
        expected_files = provenance['files_sha256']
        if inventory(stage) != {**expected_files, 'provenance.json': digest((stage / 'provenance.json').read_bytes())}:
            raise RuntimeError('packaged inventory mismatch')
        verify_release_tag(provenance, expected_tag)
        verify_embedded_qualification_verdict(
            stage,
            provenance,
            expected_verdict=qualification_verdict,
            require_embedded=(expected_tag is not None),
        )
        env = os.environ.copy()
        env.pop('BORIS_ZIG_ROOT', None)
        env['PATH'] = '/usr/bin:/bin'
        if shutil.which('zig', path=env['PATH']):
            raise RuntimeError('zig detected on restricted PATH')
        binary = stage / 'boris'
        for kind, expected in provenance['embedded_starter_files_sha256'].items():
            parent = root / ('starter-' + kind)
            parent.mkdir()
            run(binary, parent, env, 'init', 'site', '--type', kind, '--quiet')
            if inventory(parent / 'site') != expected:
                raise RuntimeError(f'{kind}: embedded starter inventory mismatch')
        if set(provenance['embedded_starter_files_sha256']) != {'docs','garden','cookbook','blog','textile','photo-gallery'}:
            raise RuntimeError('starter inventory incomplete')
        site = root / 'starter-docs' / 'site'
        run(binary, site, env, 'validate', '--profile', 'boris.json')
        run(binary, site, env, 'build', '--profile', 'boris.json')
        if inventory(site / 'dist') != json.loads(baseline.read_text()):
            raise RuntimeError('output differs from oracle baseline')
        (site / 'content' / 'index.md').write_text('---\nid: broken\nparent: missing\n---\n# Broken\n')
        result = subprocess.run([str(binary), 'validate', '--profile', 'boris.json'], cwd=site, env=env, capture_output=True)
        if result.returncode != 1:
            raise RuntimeError(f'invalid validation returned {result.returncode}')
        print('inventories, baseline and invalid validation verified', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    parser.add_argument('digest')
    parser.add_argument('baseline', type=Path)
    parser.add_argument('--qualification-verdict', type=Path,
                        help='require and match a verifiable qualification verdict JSON inside the archive')
    parser.add_argument('--expected-tag',
                        help='require a clean release-tag archive matching this reviewed tag and carrying a verified qualification verdict')
    args = parser.parse_args()
    verify(
        args.archive,
        args.digest,
        args.baseline,
        qualification_verdict=args.qualification_verdict,
        expected_tag=args.expected_tag,
    )


if __name__ == '__main__':
    main()
