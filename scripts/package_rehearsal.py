#!/usr/bin/env python3
"""Create a non-release Boris archive on the current host."""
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


if __name__ == '__main__':
    main()
