#!/usr/bin/env python3
"""Create and exercise a non-release Boris archive on the current host."""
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

ROOT = Path(__file__).resolve().parent.parent
EXPECTED = ROOT / 'tests' / 'packaging-docs-sha256.json'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args, **kwargs):
    print('+', ' '.join(map(str, args)), flush=True)
    return subprocess.run(args, check=True, **kwargs)


def inventory(root):
    return {str(p.relative_to(root)): digest(p) for p in sorted(root.rglob('*')) if p.is_file()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    dirty = bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT))
    version = 'rehearsal-' + sha[:12] + ('-dirty' if dirty else '')
    machine = platform.machine().lower()
    system = platform.system().lower()
    if (system, machine) not in {('darwin', 'arm64'), ('linux', 'x86_64')}:
        raise SystemExit(f'unsupported host: {system} {machine}')
    name = f'boris-{version}-{system}-{machine}'
    archive = output / (name + '.tar.gz')
    with tempfile.TemporaryDirectory(prefix='boris-package-') as tmp:
        root = Path(tmp)
        stage = root / name
        stage.mkdir()
        run(['blood', 'pkg', 'fetch'], cwd=ROOT)
        run(['blood', 'build', 'boris.main', '--release', '-o', str(stage / 'boris')], cwd=ROOT)
        shutil.copy2(ROOT / 'LICENSE', stage / 'LICENSE')
        shutil.copy2(ROOT / 'package.lock', stage / 'package.lock')
        starter_inventories = {}
        for kind in ('docs', 'garden', 'cookbook', 'blog', 'textile', 'photo-gallery'):
            starter_parent = root / ('inventory-' + kind)
            starter_parent.mkdir()
            run([str(stage / 'boris'), 'init', 'site', '--type', kind, '--quiet'], cwd=starter_parent)
            starter_inventories[kind] = inventory(starter_parent / 'site')
        provenance = {'status': 'rehearsal; not a reviewed release candidate', 'source_sha': sha,
                      'dirty_worktree': dirty, 'version': version, 'host': platform.platform(),
                      'architecture': machine, 'blood_version': subprocess.check_output(['blood', '--version'], text=True).strip(),
                      'build_command': 'blood build boris.main --release',
                      'assets': 'Starter assets are embedded in boris; init writes them into the site.',
                      'embedded_starter_files_sha256': starter_inventories,
                      'files_sha256': inventory(stage)}
        (stage / 'provenance.json').write_text(json.dumps(provenance, indent=2, sort_keys=True) + '\n')
        with tarfile.open(archive, 'w:gz') as tar:
            tar.add(stage, arcname=name)
        checksum = digest(archive)
        (output / (name + '.sha256')).write_text(f'{checksum}  {archive.name}\n')
        (output / (name + '.provenance.json')).write_text(json.dumps(provenance, indent=2, sort_keys=True) + '\n')
        transferred = root / 'transfer.tar.gz'
        shutil.copyfile(archive, transferred)
        if digest(transferred) != checksum:
            raise RuntimeError('transferred archive checksum mismatch')
        modified = root / 'modified.tar.gz'
        shutil.copyfile(transferred, modified)
        with modified.open('ab') as f:
            f.write(b'tampered')
        if digest(modified) == checksum:
            raise RuntimeError('modified archive passed checksum verification')
        print('checksum: transferred archive matches; modified archive rejected', flush=True)
        install = root / 'install'
        install.mkdir()
        with tarfile.open(transferred, 'r:gz') as tar:
            tar.extractall(install)
        binary = install / name / 'boris'
        site_parent = root / 'outside-checkout'
        site_parent.mkdir()
        env = os.environ.copy()
        env.pop('BORIS_ZIG_ROOT', None)
        env['PATH'] = '/usr/bin:/bin'
        if shutil.which('zig', path=env['PATH']):
            raise RuntimeError('zig is present on the standalone PATH')
        run([str(binary), 'init', 'site', '--type', 'docs'], cwd=site_parent, env=env)
        site = site_parent / 'site'
        run([str(binary), 'validate', '--profile', 'boris.json'], cwd=site, env=env)
        run([str(binary), 'build', '--profile', 'boris.json'], cwd=site, env=env)
        expected = json.loads(EXPECTED.read_text())
        actual = inventory(site / 'dist')
        if actual != expected:
            raise RuntimeError(f'output differs from oracle baseline: {sorted(k for k in actual.keys() | expected.keys() if actual.get(k) != expected.get(k))}')
        print(f'complete output matches oracle baseline: {len(actual)} files', flush=True)
        (site / 'content' / 'index.md').write_text('---\nid: broken\nparent: missing\n---\n# Broken\n')
        result = subprocess.run([str(binary), 'validate', '--profile', 'boris.json'], cwd=site, env=env, capture_output=True, text=True)
        if result.returncode != 1:
            raise RuntimeError(f'invalid validation returned {result.returncode}: {result.stderr}')
        print('invalid validation rejected (exit 1)', flush=True)
        print(f'archive sha256: {checksum}  {archive.name}', flush=True)


if __name__ == '__main__':
    main()
