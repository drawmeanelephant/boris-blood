#!/usr/bin/env python3
"""Run a bounded surrogate rollback rehearsal; never performs publication."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

SOURCE = 'a453f399a752ad99a8e1da6d83b1acc419c73310'
DIGESTS = {'linux': 'a447873e5b5195b01b4571f6a35b5080f45783d66c3556112d649628c4af4e4a',
           'macos': 'da3f5c3744db6a5dfcb6d5a3ad9d726a28092c8a29d75bebb5c25b9cfd23742b'}
ROOT = Path(__file__).resolve().parent.parent
CASES = 'repo-content,proof-verify-report,proof-verify-missing,proof-verify-tampered'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unpack(archive, platform, dest):
    if sha(archive) != DIGESTS[platform]:
        raise ValueError('archive checksum mismatch')
    with tarfile.open(archive, 'r:gz') as tar:
        members = tar.getmembers()
        names = [x.name for x in members]
        roots = {x.split('/')[0] for x in names}
        if len(roots) != 1 or len(set(names)) != len(names) or any(
            x.name.startswith('/') or '..' in Path(x.name).parts or not (x.isfile() or x.isdir()) for x in members
        ):
            raise ValueError('unsafe package')
        tar.extractall(dest)
    stage = dest / roots.pop()
    provenance = json.loads((stage / 'provenance.json').read_text())
    if provenance['source_sha'] != SOURCE or provenance['dirty_worktree'] is not False:
        raise ValueError('candidate provenance mismatch')
    expected = provenance['files_sha256']
    files = {str(p.relative_to(stage)): sha(p) for p in stage.rglob('*') if p.is_file() and p.name != 'provenance.json'}
    if files != expected:
        raise ValueError('candidate inventory mismatch')
    return stage / 'boris'


def run(argv, log):
    process = subprocess.run([str(x) for x in argv], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log.write_bytes(process.stdout)
    if process.returncode:
        raise RuntimeError(f'{log.name} failed with exit {process.returncode}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive', type=Path, required=True)
    p.add_argument('--platform', choices=DIGESTS, required=True)
    p.add_argument('--oracle-root', type=Path, required=True)
    p.add_argument('--evidence', type=Path, required=True)
    a = p.parse_args()
    oracle = a.oracle_root.resolve()
    evidence = a.evidence.resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='boris-rollback-') as tmp:
        root = Path(tmp)
        candidate = unpack(a.archive.resolve(), a.platform, root)
        binary = oracle / 'zig-out/bin/boris'
        (evidence / 'inputs.json').write_text(json.dumps({'candidate_source': SOURCE, 'archive_sha256': sha(a.archive),
            'oracle_revision': 'b19bccc3b3acb8be20692d6c7c32750affc982be', 'surrogate_sha256': sha(binary),
            'status': 'surrogate; not actual deployed rollback'}, indent=2) + '\n')
        base = [ROOT / 'scripts/parity.py', '--corpus', oracle, '--cases', CASES]
        run(['python3', *base, '--oracle', binary, '--candidate', candidate], evidence / 'candidate.log')
        run(['python3', ROOT / 'scripts/restore_probe.py', '--oracle-root', oracle, '--candidate', candidate, '--parity-log', evidence / 'restored-parity.log'], evidence / 'restore.log')
        run(['python3', ROOT / 'scripts/pages_rehearsal.py', '--oracle-root', oracle, '--oracle', binary, '--candidate', candidate, '--evidence', evidence / 'pages'], evidence / 'pages.log')
        print('Partial surrogate rehearsal passed; see', evidence)


if __name__ == '__main__':
    main()
