"""Build from a clean committed Git export and archive rehearsal provenance."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

from benchmark_release import clean_revision, digest


def build(repo, revision, artifact, archive, command):
    repo = repo.resolve()
    archive = archive.resolve()
    artifact = Path(artifact)
    if artifact.is_absolute() or '..' in artifact.parts or not command:
        raise ValueError('artifact must be a relative path and command must be nonempty')
    clean_revision(repo, revision)
    if archive == repo or repo in archive.parents:
        raise ValueError('build archive must be outside source checkout')
    executable = shutil.which(command[0])
    if not executable:
        raise ValueError('build executable not found')
    executable = str(Path(executable).resolve())
    tool_sha = digest(Path(executable))
    tool_name = Path(executable).name
    version_args = {'blood': ['--version'], 'zig': ['version']}.get(tool_name)
    tool_version = None
    if version_args:
        tool_version = subprocess.check_output([executable, *version_args], text=True, stderr=subprocess.STDOUT, timeout=30).strip()
    source_tar = subprocess.check_output(['git', '-C', str(repo), 'archive', '--format=tar', revision])
    tree = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', revision + '^{tree}'], text=True).strip()
    archive.mkdir(parents=True, exist_ok=False)
    (archive / 'source.tar').write_bytes(source_tar)
    with tempfile.TemporaryDirectory(prefix='boris-build-') as tmp:
        root = Path(tmp).resolve()
        source = root / 'source'
        source.mkdir()
        home = root / 'home'
        home.mkdir()
        with tarfile.open(fileobj=io.BytesIO(source_tar)) as tar:
            tar.extractall(source, filter='data')
        env = {'PATH': os.environ.get('PATH', ''), 'HOME': str(home), 'LC_ALL': 'C', 'TMPDIR': str(root)}
        if tool_name == 'blood' and command[1:3] == ['build', 'boris.main']:
            lock = source / 'package.lock'
            locked = digest(lock)
            fetch = subprocess.run([executable, 'pkg', 'fetch'], cwd=source, env=env,
                                   capture_output=True, timeout=600)
            (archive / 'fetch.stdout').write_bytes(fetch.stdout)
            (archive / 'fetch.stderr').write_bytes(fetch.stderr)
            if fetch.returncode or digest(lock) != locked:
                raise ValueError('Blood dependency fetch failed or changed package.lock')
        process = subprocess.run([executable, *command[1:]], cwd=source, env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
        (archive / 'stdout').write_bytes(process.stdout)
        (archive / 'stderr').write_bytes(process.stderr)
        (archive / 'exit-code').write_text(str(process.returncode) + '\n')
        if process.returncode != 0:
            raise ValueError('build command failed')
        binary = source / artifact
        if binary.is_symlink() or not binary.is_file() or source not in binary.resolve().parents:
            raise ValueError('build artifact must be a regular file inside export')
        shutil.copy2(binary, archive / 'artifact')
        record = {'mode': 'rehearsal', 'source_revision': revision, 'source_tree': tree,
                  'source_tar_sha256': hashlib.sha256(source_tar).hexdigest(),
                  'argv': [executable, *command[1:]], 'build_tool_sha256': tool_sha,
                  'tool_version': tool_version,
                  'environment': {'PATH': env['PATH'], 'LC_ALL': env['LC_ALL'],
                                  'HOME': 'temporary empty directory', 'TMPDIR': 'temporary directory'},
                  'artifact_path': str(artifact), 'artifact_sha256': digest(archive / 'artifact'),
                  'exit_code': process.returncode}
        clean_revision(repo, revision)
        if digest(Path(executable)) != tool_sha:
            raise ValueError('build tool changed during execution')
        (archive / 'build.json').write_text(json.dumps(record, indent=2, sort_keys=True) + '\n')
        return record


def verify(archive, expected_revision, binary, repo=None):
    record = json.loads((archive / 'build.json').read_text())
    if (record['mode'] != 'rehearsal' or record['source_revision'] != expected_revision
            or record['exit_code'] != 0 or not record['argv']
            or digest(archive / 'source.tar') != record['source_tar_sha256']
            or digest(archive / 'artifact') != record['artifact_sha256']
            or digest(binary) != record['artifact_sha256']
            or (archive / 'exit-code').read_text().strip() != '0'):
        raise ValueError('build provenance mismatch')
    if repo is not None:
        clean_revision(repo, expected_revision)
        source_tar = subprocess.check_output(['git', '-C', str(repo), 'archive', '--format=tar', expected_revision])
        tree = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', expected_revision + '^{tree}'], text=True).strip()
        if hashlib.sha256(source_tar).hexdigest() != record['source_tar_sha256'] or tree != record['source_tree']:
            raise ValueError('source export does not match checkout')
    for name in ('stdout', 'stderr'):
        if not (archive / name).is_file():
            raise ValueError('missing build log')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--artifact', required=True)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    build(args.repo, args.revision, args.artifact, args.archive, command)


if __name__ == '__main__':
    main()
