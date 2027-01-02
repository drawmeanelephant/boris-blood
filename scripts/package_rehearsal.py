#!/usr/bin/env python3
"""Build a rehearsal archive or a tagged candidate for manual review."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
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


def export_clean_source(repo_root, dest):
    dest.mkdir()
    archive = dest.parent / 'source.tar'
    run(['git', 'archive', '--format=tar', '-o', str(archive), 'HEAD'], cwd=repo_root)
    if not archive.is_file():
        return repo_root
    with tarfile.open(archive) as tar:
        tar.extractall(dest, filter='data')
    return dest


def resolve_release_tag(repo_root, tag, expected_sha):
    if not isinstance(tag, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', tag) or '..' in tag:
        raise ValueError(f'invalid release tag: {tag!r}')
    try:
        tag_sha = subprocess.check_output(
            ['git', 'rev-parse', '--verify', f'refs/tags/{tag}^{{commit}}'],
            cwd=repo_root,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
    except subprocess.CalledProcessError as exc:
        raise ValueError(f'release tag does not exist: {tag}') from exc
    if tag_sha != expected_sha:
        raise ValueError(f'release tag {tag} resolves to {tag_sha}, expected HEAD {expected_sha}')
    return tag


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--qualification-verdict', type=Path,
                        help='verifiable qualification verdict JSON from benchmark_gate.py --qualify --emit-verdict')
    parser.add_argument('--require-binary-digest-match', action='store_true',
                        help='require the built boris binary SHA-256 to match the measured digest in the qualification verdict')
    parser.add_argument('--release-tag',
                        help='reviewed Git tag pointing to HEAD (requires --qualification-verdict and clean worktree)')
    args = parser.parse_args()
    if args.require_binary_digest_match and not args.qualification_verdict:
        parser.error('--require-binary-digest-match requires --qualification-verdict')
    if args.release_tag is not None and not args.qualification_verdict:
        parser.error('--release-tag requires --qualification-verdict')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    dirty = bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT))
    if args.release_tag is not None:
        if dirty:
            raise SystemExit('release-tag packaging requires a clean worktree')
        try:
            release_tag = resolve_release_tag(ROOT, args.release_tag, sha)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        version = release_tag
    else:
        release_tag = None
        version = 'rehearsal-' + sha[:12] + ('-dirty' if dirty else '')
    machine = platform.machine().lower()
    system = platform.system().lower()
    platform_map = {('darwin', 'arm64'): 'macos-arm64', ('linux', 'x86_64'): 'linux-x86_64'}
    platform_key = platform_map.get((system, machine))
    if platform_key is None:
        raise SystemExit(f'unsupported host: {system} {machine}')
    verdict_data = None
    if args.qualification_verdict is not None:
        if dirty:
            raise SystemExit('qualification packaging requires a clean worktree')
        verdict_path = args.qualification_verdict
        if verdict_path.is_symlink() or not verdict_path.is_file():
            raise SystemExit('qualification verdict must be a regular file')
        from benchmark_verdict import verify_qualification_verdict
        verdict_bytes = verdict_path.read_bytes()
        verdict_data = verify_qualification_verdict(
            json.loads(verdict_bytes),
            expected_candidate_sha=sha,
            expected_platform=platform_key,
        )
    name = f'boris-{version}-{system}-{machine}'
    archive = output / (name + '.tar.gz')
    with tempfile.TemporaryDirectory(prefix='boris-package-') as tmp:
        root = Path(tmp)
        stage = root / name
        stage.mkdir()
        build_root = ROOT if dirty else export_clean_source(ROOT, root / 'source')
        run(['blood', 'pkg', 'fetch'], cwd=build_root)
        run(['blood', 'build', 'boris.main', '--release', '-o', str(stage / 'boris')], cwd=build_root)
        shutil.copy2(ROOT / 'LICENSE', stage / 'LICENSE')
        shutil.copy2(ROOT / 'package.lock', stage / 'package.lock')
        if verdict_data is not None:
            measured_digest = verdict_data['platforms'][platform_key]['blood_binary_sha256']
            if (release_tag is not None or args.require_binary_digest_match) and digest(stage / 'boris') != measured_digest:
                raise SystemExit('built boris binary digest does not match qualification verdict')
            (stage / 'qualification-verdict.json').write_bytes(verdict_bytes)
        starter_inventories = {}
        for kind in ('docs', 'garden', 'cookbook', 'blog', 'textile', 'photo-gallery'):
            starter_parent = root / ('inventory-' + kind)
            starter_parent.mkdir()
            run([str(stage / 'boris'), 'init', 'site', '--type', kind, '--quiet'], cwd=starter_parent)
            starter_inventories[kind] = inventory(starter_parent / 'site')
        status = (
            'qualified release candidate; manual publication pending approval'
            if release_tag is not None
            else 'rehearsal; not a reviewed release candidate'
        )
        provenance = {'status': status, 'source_sha': sha,
                      'dirty_worktree': dirty, 'version': version, 'host': platform.platform(),
                      'architecture': machine, 'blood_version': subprocess.check_output(['blood', '--version'], text=True).strip(),
                      'build_command': 'blood build boris.main --release',
                      'assets': 'Starter assets are embedded in boris; init writes them into the site.',
                      'embedded_starter_files_sha256': starter_inventories,
                      'files_sha256': inventory(stage)}
        if release_tag is not None:
            provenance['release_tag'] = release_tag
        if verdict_data is not None:
            provenance['qualification_verdict_sha256'] = digest(stage / 'qualification-verdict.json')
            provenance['qualification_payload_sha256'] = verdict_data['payload_sha256']
            provenance['qualified_blood_binary_sha256'] = verdict_data['platforms'][platform_key]['blood_binary_sha256']
        (stage / 'provenance.json').write_text(json.dumps(provenance, indent=2, sort_keys=True) + '\n')
        with tarfile.open(archive, 'w:gz') as tar:
            tar.add(stage, arcname=name)
        checksum = digest(archive)
        (output / (name + '.sha256')).write_text(f'{checksum}  {archive.name}\n')
        (output / (name + '.provenance.json')).write_text(json.dumps(provenance, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    main()
