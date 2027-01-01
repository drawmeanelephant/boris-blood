#!/usr/bin/env python3
"""Verify a transferred rehearsal archive on an independent host."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import tempfile

from benchmark_verdict import canonical_sha256, verify_qualification_verdict

RUNTIME_PATH = '/usr/bin:/bin'
RELEASE_PLATFORMS = {('darwin', 'arm64'): 'macos-arm64', ('linux', 'x86_64'): 'linux-x86_64'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_embedded_qualification_verdict(stage, provenance, expected_verdict=None, require_embedded=False):
    tagged = require_embedded or 'release_tag' in provenance
    verdict_file = stage / 'qualification-verdict.json'
    has_embedded = 'qualification_verdict_sha256' in provenance or verdict_file.exists()
    if (expected_verdict is not None or tagged) and not has_embedded:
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
    try:
        data = verify_qualification_verdict(json.loads(raw))
    except ValueError as exc:
        raise RuntimeError(str(exc)) from exc
    if provenance.get('qualification_payload_sha256') != data['payload_sha256']:
        raise RuntimeError('qualification verdict payload_sha256 mismatch against provenance')
    if data['candidate_sha'] != provenance.get('source_sha'):
        raise RuntimeError('qualification verdict candidate_sha does not match package source_sha')
    platforms = data['platforms']
    platform_key = RELEASE_PLATFORMS.get((platform.system().lower(), platform.machine().lower()))
    if not platform_key:
        raise RuntimeError('unsupported qualification host')
    measured_digest = platforms[platform_key].get('blood_binary_sha256')
    if provenance.get('qualified_blood_binary_sha256') != measured_digest:
        raise RuntimeError('qualification verdict blood_binary_sha256 mismatch against provenance')
    if tagged and digest((stage / 'boris').read_bytes()) != measured_digest:
        raise RuntimeError('packaged boris binary digest does not match qualification verdict')


def verify_release_tag(provenance, expected_tag):
    if expected_tag is None and 'release_tag' not in provenance:
        return
    if expected_tag is not None and provenance.get('release_tag') != expected_tag:
        raise RuntimeError(f"release tag mismatch: expected {expected_tag!r}, got {provenance.get('release_tag')!r}")
    if provenance.get('dirty_worktree') is not False:
        raise RuntimeError('release-tag archive must come from a clean worktree')


def inventory(root):
    return {str(p.relative_to(root)): digest(p.read_bytes()) for p in sorted(root.rglob('*')) if p.is_file()}


def run(binary, cwd, env, *args):
    print('+', binary, *args, flush=True)
    subprocess.run([str(binary), *args], cwd=cwd, env=env, check=True)


def check_zig_paths():
    if shutil.which('zig'):
        raise RuntimeError('zig detected on native PATH')
    if shutil.which('zig', path=RUNTIME_PATH):
        raise RuntimeError('zig detected on restricted PATH')


def verify(archive, expected_digest, baseline, qualification_verdict=None, expected_tag=None):
    check_zig_paths()
    print('host:', platform.platform(), 'Zig absent from native and restricted PATH', flush=True)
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
        env['PATH'] = RUNTIME_PATH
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
