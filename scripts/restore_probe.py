#!/usr/bin/env python3
"""Exercise a surrogate local restore; this is not release qualification."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(root):
    return {str(path.relative_to(root)): digest(path)
            for path in sorted(root.rglob('*')) if path.is_file()}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--oracle-root', type=Path, required=True)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--parity-log', type=Path)
    args = parser.parse_args()
    source = args.oracle_root.resolve()
    candidate = args.candidate.resolve()
    with tempfile.TemporaryDirectory(prefix='boris-restore-probe-') as tmp:
        pair, active = Path(tmp) / 'pair', Path(tmp) / 'active'
        pair.mkdir()
        shutil.copy2(source / 'zig-out/bin/boris', pair / 'boris')
        for name in ('content', 'themes', 'static'):
            shutil.copytree(source / name, pair / name)

        def install():
            if active.exists():
                shutil.rmtree(active)
            shutil.copytree(pair, active)

        def inventory():
            return (digest(active / 'boris'), snapshot(active / 'themes'),
                    snapshot(active / 'static'))

        def build():
            process = subprocess.run([str(active / 'boris')], cwd=active,
                                     capture_output=True, timeout=120, check=True)
            return process.stdout, process.stderr, snapshot(active / 'dist')

        install()
        baseline, before = build(), inventory()
        shutil.copy2(candidate, active / 'boris')
        asset = next(path for path in (active / 'themes').rglob('*') if path.is_file())
        asset.write_bytes(asset.read_bytes() + b'\nrehearsal mutation\n')
        output = next(path for path in (active / 'dist').rglob('*') if path.is_file())
        output.write_bytes(output.read_bytes() + b'\nrehearsal mismatch\n')
        require(snapshot(active / 'dist') != baseline[2], 'output mismatch not detected')
        require(inventory() != before, 'pair mismatch not detected')
        print('injected output mismatch and substituted executable plus mutated theme: detected')
        install()
        require(inventory() == before, 'pair restore differs')
        require(build() == baseline, 'clean rebuild differs')
        print('restored oracle binary, themes and static together; clean build stdout/stderr and dist file hashes match baseline')
        print('oracle binary sha256', before[0])
        print('dist files', len(baseline[2]))
        if args.parity_log:
            repository = Path(__file__).resolve().parent.parent
            result = subprocess.run(['python3', str(repository / 'scripts/parity.py'),
                '--oracle', str(source / 'zig-out/bin/boris'), '--candidate', str(active / 'boris'),
                '--corpus', str(source), '--cases',
                'repo-content,proof-verify-report,proof-verify-missing,proof-verify-tampered'],
                cwd=repository, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            args.parity_log.write_bytes(result.stdout)
            require(result.returncode == 0, 'restored binary parity failed')


if __name__ == '__main__':
    main()
