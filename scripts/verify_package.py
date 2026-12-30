#!/usr/bin/env python3
"""Verify a transferred rehearsal archive on an independent host."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inventory(root):
    return {str(p.relative_to(root)): digest(p.read_bytes()) for p in sorted(root.rglob('*')) if p.is_file()}


def run(binary, cwd, env, *args):
    print('+', binary, *args, flush=True)
    subprocess.run([str(binary), *args], cwd=cwd, env=env, check=True)


def verify(archive, expected_digest, baseline):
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
        with tarfile.open(archive, 'r:gz') as tar:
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
    args = parser.parse_args()
    verify(args.archive, args.digest, args.baseline)


if __name__ == '__main__':
    main()
