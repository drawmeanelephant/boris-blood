#!/usr/bin/env python3
"""Run a bounded rollback rehearsal; never performs publication."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

SOURCE = 'fced6ab5713befd6994288ad9303d4c533f771d2'
DIGESTS = {'linux': '458706daef58a4d19fd2de7e1a16986300ce15cf28ecda004f5e7ba42864f4d1',
           'macos': '9bf7019d827b4e3810602ceaf8487a5cc01e834f85e20ddabd42456ec65b7d45'}
PINNED_ORACLE = 'b19bccc3b3acb8be20692d6c7c32750affc982be'
ROOT = Path(__file__).resolve().parent.parent
CASES = 'repo-content,proof-verify-report,proof-verify-missing,proof-verify-tampered'

if str(ROOT / 'scripts') not in sys.path:
    sys.path.insert(0, str(ROOT / 'scripts'))
import verify_package


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_oracle_revision(oracle_root):
    if (oracle_root / '.git').exists():
        rev = subprocess.check_output(['git', '-C', str(oracle_root), 'rev-parse', 'HEAD'], text=True).strip()
        if rev != PINNED_ORACLE:
            raise ValueError(f'oracle revision mismatch: {rev} != {PINNED_ORACLE}')


def unpack(archive, platform, dest, expected_source_sha=None, expected_archive_sha256=None,
           qualification_verdict=None, expected_tag=None):
    source_sha = expected_source_sha or SOURCE
    archive_sha = expected_archive_sha256 or DIGESTS[platform]
    if not re.fullmatch(r'[0-9a-f]{40}', source_sha):
        raise ValueError('expected_source_sha must be a 40-hex commit SHA')
    if not re.fullmatch(r'[0-9a-f]{64}', archive_sha):
        raise ValueError('expected_archive_sha256 must be a 64-hex SHA-256 digest')
    data = archive.read_bytes()
    if hashlib.sha256(data).hexdigest() != archive_sha:
        raise ValueError('archive checksum mismatch')
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as tar:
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
    if provenance['source_sha'] != source_sha or provenance['dirty_worktree'] is not False:
        raise ValueError('candidate provenance mismatch')
    expected = provenance['files_sha256']
    files = {str(p.relative_to(stage)): sha(p) for p in stage.rglob('*') if p.is_file() and p.name != 'provenance.json'}
    if files != expected:
        raise ValueError('candidate inventory mismatch')
    verify_package.verify_release_tag(provenance, expected_tag)
    verify_package.verify_embedded_qualification_verdict(
        stage,
        provenance,
        expected_verdict=qualification_verdict,
        require_embedded=(expected_tag is not None),
    )
    return stage / 'boris', provenance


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
    p.add_argument('--expected-source-sha',
                   help='full 40-hex candidate source SHA (must be paired with --expected-archive-sha256)')
    p.add_argument('--expected-archive-sha256',
                   help='full 64-hex candidate archive SHA-256 (must be paired with --expected-source-sha)')
    p.add_argument('--qualification-verdict', type=Path,
                   help='require and verify an embedded qualification verdict matching this file')
    p.add_argument('--expected-tag',
                   help='require a clean release-tag archive matching this reviewed tag')
    a = p.parse_args()
    if bool(a.expected_source_sha) != bool(a.expected_archive_sha256):
        p.error('--expected-source-sha and --expected-archive-sha256 must be provided together')
    oracle = a.oracle_root.resolve()
    verify_oracle_revision(oracle)
    evidence = a.evidence.resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='boris-rollback-') as tmp:
        root = Path(tmp)
        candidate, provenance = unpack(
            a.archive.resolve(),
            a.platform,
            root,
            expected_source_sha=a.expected_source_sha,
            expected_archive_sha256=a.expected_archive_sha256,
            qualification_verdict=a.qualification_verdict.resolve() if a.qualification_verdict else None,
            expected_tag=a.expected_tag,
        )
        binary = oracle / 'zig-out/bin/boris'
        inputs = {
            'candidate_source': provenance['source_sha'],
            'archive_sha256': sha(a.archive),
            'oracle_revision': PINNED_ORACLE,
            'surrogate_sha256': sha(binary),
            'status': 'surrogate; not actual deployed rollback',
        }
        if 'release_tag' in provenance:
            inputs['release_tag'] = provenance['release_tag']
        if 'qualification_verdict_sha256' in provenance:
            inputs['qualification_verdict_sha256'] = provenance['qualification_verdict_sha256']
            inputs['qualification_payload_sha256'] = provenance['qualification_payload_sha256']
        (evidence / 'inputs.json').write_text(json.dumps(inputs, indent=2) + '\n')
        base = [ROOT / 'scripts/parity.py', '--corpus', oracle, '--cases', CASES]
        run(['python3', *base, '--oracle', binary, '--candidate', candidate], evidence / 'candidate.log')
        run(['python3', ROOT / 'scripts/restore_probe.py', '--oracle-root', oracle, '--candidate', candidate, '--parity-log', evidence / 'restored-parity.log'], evidence / 'restore.log')
        run(['python3', ROOT / 'scripts/pages_rehearsal.py', '--oracle-root', oracle, '--oracle', binary, '--candidate', candidate, '--evidence', evidence / 'pages'], evidence / 'pages.log')
        print('Partial surrogate rehearsal passed; see', evidence)


if __name__ == '__main__':
    main()
